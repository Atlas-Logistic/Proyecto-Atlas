r"""Mantenimiento de almacenamiento de Atlas (CASA / OFICINA).

Solo biblioteca estándar: no importa ``atlas_core`` (la puerta de identidad del
Motor no interviene) y puede correr en cualquier equipo con Python 3.10+.

    python -I mantenimiento_almacenamiento.py plan    --equipo CASA --salida plan.json [--md plan.md]
    python -I mantenimiento_almacenamiento.py discos  --equipo CASA
    python -I mantenimiento_almacenamiento.py aplicar --equipo CASA --plan plan.json --confirmo RETIRAR-<huella>
    python -I mantenimiento_almacenamiento.py periodico --equipo CASA            # mantenimiento periódico (tarea)
    python -I mantenimiento_almacenamiento.py cerrar-trabajo --equipo CASA --carpeta C:\Atlas\pruebas\<x> --agente "Claude Code" --salida cierre.json
    python -I mantenimiento_almacenamiento.py habilitar --equipo CASA --modo simulacion|aplicar --confirmo ...

``plan`` es una SIMULACIÓN: sólo lee (git con ``--no-optional-locks``, sin fetch).
``aplicar`` vuelve a calcular el plan, ejecuta únicamente los elementos que siguen
idénticos y con la misma acción, y exige la confirmación con la huella del plan.

Acciones del plan:
  ELIMINAR            regenerable o redundante (temporales, cachés, copias privadas
                      de pruebas, paquetes cuyo contenido existe en otro lugar conservado)
  RETIRAR_WORKTREE    worktree git limpio cuyo HEAD está en una rama remota: se retira
                      con ``git worktree remove`` (antes se quitan sus junctions)
  ARCHIVAR_Y_RETIRAR  contenido único: zip en el disco de archivo (identificado por
                      serie y GUID de volumen), verificación SHA-256 y sólo entonces retiro
  CONSERVAR           protegido; el motivo queda en el plan
  INFORMATIVO         fuera del alcance de esta herramienta (p. ej. Drive: lo poda el Motor
                      bajo turno; respaldos en el disco de archivo: decisión humana)

Todo retiro real queda en un diario persistente (``%LOCALAPPDATA%\Atlas\mantenimiento\diario.jsonl``)
ANTES de ocurrir: la carpeta se aparta con un renombre atómico (``.<nombre>.atlas_retiro-<id>``; si
algún proceso la tiene abierta, Windows lo impide y el elemento se omite) y después se borra. Una
interrupción se completa en la siguiente ejecución desde el diario. ``periodico`` sólo simula
mientras el equipo no esté habilitado (``habilitar --modo aplicar``) y nunca necesita el disco de
archivo: sin él, lo que exige archivo simplemente espera.
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import fnmatch
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time
import zipfile
from pathlib import Path

VERSION = 3
DIA = 86400
ELIMINAR, RETIRAR_WORKTREE, ARCHIVAR, CONSERVAR, INFORMATIVO = (
    "ELIMINAR", "RETIRAR_WORKTREE", "ARCHIVAR_Y_RETIRAR", "CONSERVAR", "INFORMATIVO")
EJECUTABLES = (ELIMINAR, RETIRAR_WORKTREE, ARCHIVAR)
# Nunca se archivan (ni se copian fuera del equipo) archivos con aspecto de credencial.
PATRONES_CREDENCIAL = ("*token*", "*secret*", "*credencial*", "*password*", "*contrasena*", "*.pem", "*.key",
                       ".env", "*.env", "cuentas_recordadas*", "*.dev.vars", "wrangler*.toml")
NOMBRES_PRIVADOS = {"datos_privados", "catalogos_privados"}
NOMBRES_TEMPORALES = re.compile(r"^(pt|pt\d*|pt[_-].*|pytest.*|basetemp.*|tmp.*|temp)$", re.I)
NOMBRES_PAQUETE = re.compile(r"(paquete|exe|candidato|desktop-base|desktop-final|desktop-instalado|electron|build|"
                             r"win-unpacked|release|instalado|asar)", re.I)
UMBRAL_PAQUETE_SUELTO = 5 * 2**20
MARCA_SINTETICA = "SOLO_DATOS_SINTETICOS"
SUFIJO_RETIRO = ".atlas_retiro-"
# Mantenimiento periódico: sólo estas clases se ejecutan sin intervención humana (el resto, p. ej. los
# respaldos de acciones de la raíz de trabajo, sigue exigiendo un plan confirmado con su huella).
CLASES_AUTOMATICAS = {"TEMPORAL", "CACHE", "WORKTREE", "CLON_GIT", "ENTORNO_SINTETICO", "COPIA_PRIVADA_PRUEBA",
                      "PAQUETE_DUPLICADO", "PAQUETE_UNICO", "EVIDENCIA_PRUEBA", "ARCHIVOS_SUELTOS",
                      "RESPALDO_INSTALACION", "RESPALDO_KIT", "RETIRO_INTERRUMPIDO", "CARPETA_VACIA"}
LIMITE_PERIODICO = 500
MINUTOS_QUIETUD_CIERRE = 10


# ---------------------------------------------------------------------------------------------- utilidades
def es_reparse(ruta: Path) -> bool:
    try:
        st = os.lstat(ruta)
    except OSError:
        return False
    return bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT) or stat.S_ISLNK(st.st_mode)


def largo(ruta) -> Path:
    """Ruta extendida de Windows (\\\\?\\): sin ella, os.walk omite en silencio y unlink falla más allá de 260 caracteres."""
    texto = os.path.abspath(str(ruta))
    if os.name != "nt" or texto.startswith("\\\\?\\"):
        return Path(texto)
    if texto.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + texto[2:])
    return Path("\\\\?\\" + texto)


def corto(texto: str) -> str:
    return texto[4:] if texto.startswith("\\\\?\\") else texto


def artefacto(nombre: str) -> bool:
    nombre = nombre.lower().split(SUFIJO_RETIRO.lower())[0]
    return (nombre.endswith((".asar", ".zip", ".msi", ".exe")) or ".asar.antes-" in nombre
            or nombre == "consulta_python.py" or (nombre.startswith("manifiesto") and nombre.endswith(".json")))


def medir(ruta: Path) -> dict:
    """Tamaño, archivos y modificación más reciente sin seguir junctions/symlinks."""
    total = archivos = 0
    reciente = 0.0
    protegido = False
    reparse: list[str] = []
    if es_reparse(ruta):
        return {"bytes": 0, "archivos": 0, "reciente": 0.0, "reparse": [str(ruta)]}
    if ruta.is_file():
        st = ruta.stat()
        return {"artefacto": artefacto(ruta.name), "bytes": st.st_size, "archivos": 1, "reciente": st.st_mtime, "reparse": []}
    pila = [largo(ruta)]
    while pila:
        actual = pila.pop()
        try:
            entradas = list(os.scandir(actual))
        except OSError:
            protegido = True
            continue
        for e in entradas:
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                protegido = True
                continue
            if getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or e.is_symlink():
                reparse.append(corto(e.path))
                continue
            if e.is_dir(follow_symlinks=False):
                pila.append(Path(e.path))
            else:
                protegido |= artefacto(e.name)
                total += st.st_size
                archivos += 1
                reciente = max(reciente, st.st_mtime)
    return {"artefacto": protegido, "bytes": total, "archivos": archivos, "reciente": reciente, "reparse": reparse}


def norm(ruta) -> str:
    return os.path.normcase(os.path.abspath(str(ruta))).rstrip("\\/")


def dentro(ruta, base) -> bool:
    r, b = norm(ruta), norm(base)
    return r == b or r.startswith(b + os.sep)


def sha256_archivo(ruta: Path, cache: dict) -> str:
    clave = (norm(ruta), ruta.stat().st_size, ruta.stat().st_mtime)
    if clave not in cache:
        h = hashlib.sha256()
        with open(ruta, "rb") as f:
            for bloque in iter(lambda: f.read(2**20), b""):
                h.update(bloque)
        cache[clave] = h.hexdigest()
    return cache[clave]


def es_credencial(nombre: str) -> bool:
    n = nombre.lower()
    return any(fnmatch.fnmatch(n, p) for p in PATRONES_CREDENCIAL)


def git(repo, *args, timeout=60) -> tuple[int, str]:
    try:
        p = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        return p.returncode, p.stdout
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def leer_json(ruta: Path):
    for cod in ("utf-8-sig", "cp1252"):
        try:
            return json.loads(Path(ruta).read_text(encoding=cod))
        except (OSError, ValueError, UnicodeDecodeError):
            continue
    return None


def leer_texto(ruta: Path) -> str:
    try:
        crudo = Path(ruta).read_bytes()
    except OSError:
        return ""
    try:
        return crudo.decode("utf-8")
    except UnicodeDecodeError:
        return crudo.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------------------------- contexto
def sintetico() -> bool:
    return os.environ.get("SOLO_DATOS_SINTETICOS") == "1"


def contexto(equipo: str, config_extra: dict | None = None) -> dict:
    equipos = leer_json(Path(__file__).with_name("equipos.json")) or {"equipos": {}}
    if equipo not in equipos["equipos"]:
        raise SystemExit(f"Equipo desconocido: {equipo}")
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    temp = Path(os.environ.get("TEMP", local / "Temp"))
    raiz = leer_json(local / "Atlas" / "raiz_publicada.json") or {}
    c = {
        "equipo": equipo,
        "identidad": equipos["equipos"][equipo],
        "pruebas": r"C:\Atlas\pruebas",
        "temporales": [r"C:\T", r"C:\tma", str(temp)],
        "temporales_patrones": ["pytest-of-*", "pip-unpack-*", "pip-install-*", "pip-build-*", "pip-ephem-*",
                                "pip-req-*", "tmp*", "empresa-desktop-*", "atlas-*", "_MEI*"],
        "temporales_excluir": [str(temp / "claude")],
        "temp_sistema": str(temp),
        "caches": [str(local / "pip" / "cache"), str(local / "npm-cache" / "_cacache")],
        "umbral_cache_bytes": 2**30,
        "desktop_resources": str(local / "Programs" / "Atlas Viajes" / "resources"),
        "local_atlas": str(local / "Atlas"),
        "raiz_trabajo": raiz.get("raiz_trabajo", r"C:\AtlasTrabajo\Atlas"),
        "raiz_publicada": raiz.get("raiz_publicada", r"G:\Mi unidad\Atlas"),
        "motor_instalado": r"C:\Atlas\Proyecto-Atlas",
        "repos": [r"C:\Atlas\Proyecto-Atlas", r"C:\Atlas\Atlas-Viajes-Desktop"],
        "coordinacion": r"C:\Atlas\preparacion-desarrollo-20261020\COORDINACION.md",
        "distribuciones": [r"C:\Atlas\distribucion-*", r"G:\Mi unidad\Atlas_plataforma\distribucion\desktop\*"],
        "excluir_pruebas": [],
        "dias_temporal": 2,
        "dias_actividad_prueba": 7,
        "dias_residuo_prueba": 30,
        "dias_respaldo_operacional": 30,
        "conservar_respaldos_operacionales": 20,
        "conservar_asar_antes": 3,
        "conservar_respaldos_kit": 3,
        "conservar_vigentes": 6,
        "minutos_quietud_cierre": MINUTOS_QUIETUD_CIERRE,
        # Sólo las carpetas de pruebas liberadas por estos agentes se limpian sin su intervención; las de otro
        # agente (Codex reutiliza sus entornos) o sin reserva se conservan íntegras: las cierra su dueño.
        "agentes_limpieza_automatica": ["Claude Code"],
        # Lo que por su nombre es de otro agente (p. ej. «respaldo-codex», «codex-avance.patch») nunca se toca.
        "nombres_ajenos": ["codex"],
        "limite_periodico": LIMITE_PERIODICO,
        "mantenimiento": str(local / "Atlas" / "mantenimiento"),
        "discos_simulados": [],
        "ahora": time.time(),
    }
    if config_extra:
        if not sintetico():
            raise SystemExit("--config sólo se admite con SOLO_DATOS_SINTETICOS=1")
        c.update(config_extra)
    if config_extra and "local_atlas" in config_extra and "mantenimiento" not in config_extra:
        c["mantenimiento"] = str(Path(c["local_atlas"]) / "mantenimiento")
    c["escritor_local"] = leer_texto(Path(c["local_atlas"]) / "escritor_operativo_id.txt").strip()
    return c


# ---------------------------------------------------------------------------------------------- discos
def discos_conectados(c: dict) -> list[dict]:
    if c.get("discos_simulados"):
        if not sintetico():
            raise SystemExit("discos_simulados sólo con SOLO_DATOS_SINTETICOS=1")
        return list(c["discos_simulados"])
    if os.name != "nt":
        return []
    k32 = ctypes.windll.kernel32
    resultado = []
    mascara = k32.GetLogicalDrives()
    for i in range(26):
        if not mascara & (1 << i):
            continue
        raiz = f"{chr(65 + i)}:\\"
        if k32.GetDriveTypeW(raiz) not in (2, 3):  # extraíble o fijo
            continue
        etiqueta = ctypes.create_unicode_buffer(261)
        fs = ctypes.create_unicode_buffer(261)
        serie = ctypes.c_uint32()
        if not k32.GetVolumeInformationW(raiz, etiqueta, 261, ctypes.byref(serie), None, None, fs, 261):
            continue
        guid = ctypes.create_unicode_buffer(100)
        k32.GetVolumeNameForVolumeMountPointW(raiz, guid, 100)
        m = re.search(r"\{[0-9a-fA-F-]+\}", guid.value)
        resultado.append({"raiz": raiz, "etiqueta": etiqueta.value, "serie_volumen": f"{serie.value:08X}",
                          "guid_volumen": m.group(0).lower() if m else "", "sistema": fs.value})
    return resultado


def disco_archivo(c: dict) -> dict | None:
    """El disco de archivo del equipo, sólo si coinciden serie Y GUID de volumen."""
    esperado = c["identidad"].get("disco_archivo")
    if not esperado:
        return None
    for d in discos_conectados(c):
        if (d["serie_volumen"].upper() == esperado["serie_volumen"].upper()
                and d["guid_volumen"].lower() == esperado["guid_volumen"].lower()):
            return d
    return None


# ---------------------------------------------------------------------------------------------- protecciones
def agente_de(e: str) -> str:
    """«14/12/2026 Claude Code: …» o con hora «14/12/2026 13:05 Claude Code: …»."""
    m = re.match(r"\d{2}/\d{2}/\d{4}(?:\s+\d{1,2}:\d{2})?[^:]*?\b(Claude Code|Codex)\b", e)
    return m.group(1) if m else ""


def menciones_ajenas(c: dict) -> str:
    """Texto (minúsculas, «/») de las entradas de COORDINACION.md de agentes sin limpieza automática."""
    texto = leer_texto(Path(c["coordinacion"]))
    partes = [e for e in re.split(r"(?m)^(?=\d{2}/\d{2}/\d{4} )", texto)
              if agente_de(e) not in c.get("agentes_limpieza_automatica", [])]
    return "\n".join(partes).lower().replace("\\", "/")


def nombre_ajeno(c: dict, nombre: str) -> bool:
    return any(x in nombre.lower() for x in c.get("nombres_ajenos", []))


def mencionada(ruta, texto: str) -> bool:
    clave = str(ruta).lower().replace("\\", "/").rstrip("/")
    return bool(re.search(re.escape(clave) + r"(?![\w.-])", texto))


_PALABRAS_COMUNES = {"RESERVA", "CLAUDE", "CODE", "CODEX", "CASA", "OFICINA", "MOTOR", "DESKTOP", "LIBERADA",
                     "LIBERADO", "INSTALADO", "INSTALAR", "ENCARGO", "JAVIER", "SOLO", "LECTURA", "CLOUD", "MOBILE"}


def reservas(c: dict) -> dict[str, dict]:
    """Carpetas de pruebas mencionadas en COORDINACION.md: activa si su última mención no es una liberación."""
    # Falla cerrado: sin el registro de reservas no se puede saber qué está en uso.
    try:
        crudo = Path(c["coordinacion"]).read_bytes()
    except OSError as error:
        raise SystemExit(f"No se puede leer COORDINACION.md ({error}): plan abortado") from None
    try:
        texto = crudo.decode("utf-8")
    except UnicodeDecodeError:
        texto = crudo.decode("utf-8", errors="replace")  # el archivo mezcla codificaciones; las rutas son ASCII
    entradas = re.split(r"(?m)^(?=\d{2}/\d{2}/\d{4} )", texto)
    if len(entradas) < 2:
        raise SystemExit("COORDINACION.md sin entradas fechadas: plan abortado")
    base = Path(c["pruebas"]).name.lower()
    patron = re.compile(r"" + re.escape(base) + r"[\\/]+([A-Za-z0-9._-]+)", re.I)

    def limpio(e: str) -> str:  # sin rutas: una carpeta puede llamarse «liberada-…»
        return re.sub(r"\S*[\\/]\S*", " ", e)

    def libera(e: str) -> bool:
        return bool(re.search(r"\bLIBERAD[AO]S?\b|\bLIBERA\b|\bliber[oó]\b", limpio(e)[:300], re.I))

    def abre(e: str) -> bool:
        return bool(re.search(r"\breservas?\b", limpio(e)[:300], re.I))

    agente = agente_de

    def titulo(e: str) -> set[str]:
        cabeza = limpio(e)[:160]
        return {w for w in re.findall(r"\b[A-ZÁÉÍÓÚÑ0-9+]{4,}\b", cabeza) if not w.isdigit()} - _PALABRAS_COMUNES

    # Estado por carpeta = la última entrada que la ABRE (reserva) o la LIBERA. Las que sólo la mencionan
    # (avisos, resúmenes) no cambian su estado; una carpeta sólo mencionada no tiene reserva.
    ultima: dict[str, dict] = {}
    for i, e in enumerate(entradas):
        tipo = "libera" if libera(e) else ("abre" if abre(e) else "menciona")
        for nombre in set(m.group(1).lower().rstrip(".") for m in patron.finditer(e)):
            previo = ultima.get(nombre)
            if tipo == "menciona" and previo and previo["tipo"] != "menciona":
                continue
            ultima[nombre] = {"indice": i, "tipo": tipo, "liberada": tipo != "abre", "extracto": e.strip()[:160],
                              "agente": agente(e)}
    # Una liberación posterior que no repite la ruta pero sí el título de la reserva (mismo agente).
    for nombre, r in ultima.items():
        if r["liberada"]:
            continue
        apertura = entradas[r["indice"]]
        palabras, quien = titulo(apertura), agente(apertura)
        for e in entradas[r["indice"] + 1:]:
            if libera(e) and agente(e) == quien and len(palabras & titulo(e)) >= 2:
                r.update(liberada=True, liberada_por=e.strip()[:160])
                break
    return ultima


def procesos_con_rutas() -> list[str]:
    if sintetico() or os.name != "nt":
        return []
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-CimInstance Win32_Process | ForEach-Object { $_.CommandLine }"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        return [l.lower() for l in p.stdout.splitlines() if l.strip()]
    except (OSError, subprocess.TimeoutExpired):
        return []


def repos_en_pruebas(c: dict, profundidad=4) -> tuple[set[str], set[str]]:
    """Repos dueños de worktrees y clones independientes que viven dentro de pruebas (por su `.git`)."""
    dueños, clones = set(), set()
    pila = [(Path(c["pruebas"]), 0)]
    while pila:
        actual, n = pila.pop()
        try:
            entradas = list(os.scandir(actual))
        except OSError:
            continue
        for e in entradas:
            p = Path(e.path)
            if e.name == ".git" and not es_reparse(p):
                if e.is_file():
                    m = re.search(r"gitdir:\s*(.+?)[\\/]\.git[\\/]worktrees[\\/]", leer_texto(p))
                    if m:
                        dueños.add(m.group(1).strip())
                elif e.is_dir():
                    clones.add(str(actual))
            elif e.is_dir(follow_symlinks=False) and not es_reparse(p) and n < profundidad \
                    and e.name.lower() not in ("node_modules", ".venv", ".git", "__pycache__"):
                pila.append((p, n + 1))
    return dueños, clones


def worktrees(c: dict) -> dict[str, dict]:
    res: dict[str, dict] = {}
    dueños, clones = repos_en_pruebas(c)
    c["_clones"] = sorted(clones)
    for repo in sorted({norm(r): r for r in list(c["repos"]) + list(dueños) + list(clones)}.values()):
        if not Path(repo).exists():
            continue
        cod, out = git(repo, "worktree", "list", "--porcelain")
        if cod:
            continue
        actual: dict = {}
        for linea in out.splitlines() + [""]:
            if not linea.strip():
                if actual.get("worktree"):
                    actual["repo"] = repo
                    actual["principal"] = norm(actual["worktree"]) == norm(repo) or bool(actual.get("bare"))
                    res.setdefault(norm(actual["worktree"]), actual)
                actual = {}
                continue
            clave, _, valor = linea.partition(" ")
            actual[clave] = valor or True
    return res


def estado_worktree(info: dict, cache_remoto: dict) -> tuple[str, str, list[str]]:
    """(accion, motivo, sin_seguimiento) para un worktree registrado."""
    ruta = info["worktree"]
    if info.get("locked"):
        return CONSERVAR, "worktree bloqueado (locked)", []
    if info.get("prunable") or not Path(ruta).exists():
        return ELIMINAR, "registro de worktree huérfano (git worktree prune)", []
    if info.get("bare"):
        return CONSERVAR, "repositorio bare", []
    cod, out = git(ruta, "status", "--porcelain=v1", "--untracked-files=normal")
    if cod:
        return CONSERVAR, "git status falló: se protege", []
    cambios = [l for l in out.splitlines() if l and not l.startswith("??")]
    # Un junction/symlink sin seguimiento (p. ej. .venv enlazado) no es contenido: se retira sin seguirlo.
    sin_seg = [l[3:].strip('"') for l in out.splitlines() if l.startswith("??")
               and not es_reparse(Path(ruta) / l[3:].strip('"').rstrip("/"))]
    if cambios:
        return CONSERVAR, f"cambios sin commit ({len(cambios)})", sin_seg
    head = info.get("HEAD", "")
    if head not in cache_remoto:
        cod, refs = git(info["repo"], "for-each-ref", "--contains", head, "--count=1", "--format=%(refname)",
                        "refs/remotes")
        cache_remoto[head] = (cod == 0 and bool(refs.strip()))
    if not cache_remoto[head]:
        return CONSERVAR, f"HEAD {head[:7]} sin respaldo en ninguna rama remota", sin_seg
    if info.get("principal"):
        # Clon independiente: se borra entero sólo si TODAS sus ramas, stash y worktrees están a salvo.
        cod, stash = git(ruta, "stash", "list")
        if cod or stash.strip():
            return CONSERVAR, "clon con stash", sin_seg
        cod, ramas = git(ruta, "for-each-ref", "--format=%(objectname)", "refs/heads")
        for sha in set(ramas.split()):
            cod2, refs = git(ruta, "for-each-ref", "--contains", sha, "--count=1", "--format=%(refname)", "refs/remotes")
            if cod2 or not refs.strip():
                return CONSERVAR, f"clon con rama local {sha[:7]} sin respaldo remoto", sin_seg
        cod, wl = git(ruta, "worktree", "list", "--porcelain")
        if cod or wl.count("worktree ") > 1:
            return CONSERVAR, "clon con worktrees enlazados", sin_seg
        if sin_seg:
            return ARCHIVAR, f"clon limpio y en remoto con {len(sin_seg)} entradas sin seguimiento", sin_seg
        return ELIMINAR, "clon independiente limpio; todas sus ramas en remoto", []
    if sin_seg:
        return ARCHIVAR, f"limpio y en remoto, pero con {len(sin_seg)} entradas sin seguimiento (se archivan)", sin_seg
    return RETIRAR_WORKTREE, f"limpio; HEAD {head[:7]} en rama remota", []


def kits(c: dict) -> list[dict]:
    res = []
    for f in sorted(Path(c["local_atlas"]).glob("actualizacion_*.json")):
        d = leer_json(f) or {}
        rutas = [v for k, v in d.items() if isinstance(v, str) and k in ("asar_original", "python_original",
                                                                          "asar_recuperacion", "python_recuperacion",
                                                                          "respaldo")]
        mtime = f.stat().st_mtime
        componentes = set()
        if any(k.startswith("asar_") for k in d):
            componentes.add("desktop")
        if any(k.startswith("python_") or k == "respaldo" for k in d):
            componentes.add("motor")
        res.append({"archivo": str(f), "estado": d.get("estado"), "mtime": mtime, "rutas": rutas,
                    "componentes": componentes,
                    "instalada_en": d.get("instalada_en") or dt.datetime.fromtimestamp(mtime).isoformat(timespec="seconds")})
    return res


def hashes_distribucion(c: dict, cache: dict) -> dict[str, str]:
    """SHA-256 de app.asar contenido en los paquetes de distribución -> paquete."""
    res: dict[str, str] = {}
    for patron in c["distribuciones"]:
        base = Path(patron)
        for carpeta in (base.parent.glob(base.name) if any(ch in base.name for ch in "*?") else [base]):
            for z in Path(carpeta).glob("*.zip") if Path(carpeta).is_dir() else []:
                try:
                    with zipfile.ZipFile(z) as zf:
                        for n in zf.namelist():
                            if n.replace("\\", "/").endswith("resources/app.asar"):
                                h = hashlib.sha256()
                                with zf.open(n) as f:
                                    for bloque in iter(lambda: f.read(2**20), b""):
                                        h.update(bloque)
                                res[h.hexdigest()] = str(z)
                except (OSError, zipfile.BadZipFile):
                    continue
    return res


# ---------------------------------------------------------------------------------------------- plan
class Plan:
    def __init__(self, c: dict):
        self.c = c
        self.elementos: list[dict] = []
        self.protecciones: list[dict] = []

    def agregar(self, ruta, clase, accion, motivo, **extra):
        m = extra.pop("medida", None) or medir(Path(ruta))
        if accion in EJECUTABLES and (m.get("artefacto") or any(
                medir(Path(ruta) / s).get("artefacto") for s in extra.get("solo_archivos") or [])):
            accion, motivo = CONSERVAR, "distribución: preservar artefactos o contenido no verificable"
        e = {"ruta": str(ruta), "clase": clase, "accion": accion, "motivo": motivo, "bytes": m["bytes"],
             "archivos": m["archivos"], "reciente": round(m["reciente"], 1), "reparse": m["reparse"][:20], **extra}
        e["id"] = hashlib.sha256(f"{norm(ruta)}|{accion}".encode()).hexdigest()[:16]
        self.elementos.append(e)
        return e

    def proteger(self, ruta, motivo):
        self.protecciones.append({"ruta": str(ruta), "motivo": motivo})


def rutas_vetadas(c: dict) -> list[str]:
    """Nunca candidatas ni contenedoras de candidatas (salvo las subcarpetas explícitamente gestionadas)."""
    la = Path(c["local_atlas"])
    return [c["raiz_publicada"], c["motor_instalado"], str(la / "runtime"), str(la / "cache"), str(la / "acceso"),
            str(la / "logs"), os.path.join(os.environ.get("APPDATA", ""), "atlas-viajes-desktop")]


def candidata_segura(c: dict, ruta) -> str | None:
    """Devuelve el motivo si la ruta NO puede tocarse."""
    for v in rutas_vetadas(c):
        if v and (dentro(ruta, v) or dentro(v, ruta)):
            return f"protegida: {v}"
    rt = c["raiz_trabajo"]
    if dentro(ruta, rt) and not dentro(ruta, os.path.join(rt, "respaldos", "acciones_operacionales")):
        return "protegida: raíz de trabajo operacional"
    if dentro(rt, ruta):
        return "protegida: contiene la raíz de trabajo"
    return None


def contiene_privados(ruta: Path, profundidad=5) -> bool:
    pila = [(ruta, 0)]
    while pila:
        actual, n = pila.pop()
        try:
            for e in os.scandir(actual):
                if e.is_dir(follow_symlinks=False) and not es_reparse(Path(e.path)):
                    if e.name.lower() in NOMBRES_PRIVADOS:
                        return True
                    if e.name.lower() == "envios" and Path(e.path).parent.name.lower() == "mobile":
                        return True
                    if n < profundidad:
                        pila.append((Path(e.path), n + 1))
        except OSError:
            continue
    return False


def contiene_marca_sintetica(ruta: Path, profundidad=4) -> bool:
    pila = [(ruta, 0)]
    while pila:
        actual, n = pila.pop()
        try:
            for e in os.scandir(actual):
                if e.name == MARCA_SINTETICA and e.is_file(follow_symlinks=False):
                    return True
                if (e.is_dir(follow_symlinks=False) and n < profundidad and not es_reparse(Path(e.path))
                        and e.name.lower() not in ("node_modules", ".venv", ".git", "__pycache__")):
                    pila.append((Path(e.path), n + 1))
        except OSError:
            continue
    return False


def es_entorno_sintetico(h: Path, wts: dict) -> bool:
    """Mundo sintético autocontenido: tiene la marca y ningún worktree de un repositorio de FUERA vive en él
    (sus clones apuntan a remotos bare propios; un worktree de un repo real se evalúa con las reglas de git)."""
    # La marca en la propia carpeta o un nivel por debajo (<mundo>/Atlas/SOLO_DATOS_SINTETICOS): una carpeta que
    # sólo la contiene más abajo (p. ej. «ev» con mundos y evidencia) se recorre y se clasifica por partes.
    if norm(h) in wts or not contiene_marca_sintetica(h, profundidad=1):
        return False
    for clave, info in wts.items():
        if dentro(clave, h) and not dentro(info["repo"], h):
            return False
    return True


def asar_de(ruta: Path) -> list[Path]:
    """Paquetes Desktop dentro de una carpeta: resources/app.asar y *.asar / *.zip grandes (profundidad 3)."""
    res = []
    pila = [(ruta, 0)]
    while pila:
        actual, n = pila.pop()
        try:
            for e in os.scandir(actual):
                p = Path(e.path)
                if es_reparse(p):
                    continue
                if e.is_file() and (p.suffix.lower() == ".asar" or ".asar." in p.name.lower()
                                    or (p.suffix.lower() == ".zip" and e.stat().st_size > UMBRAL_PAQUETE_SUELTO)):
                    res.append(p)
                elif e.is_dir() and n < 3 and p.name.lower() != "app.asar.unpacked":
                    pila.append((p, n + 1))
        except OSError:
            continue
    return res


def hash_paquete(p: Path, cache: dict) -> str | None:
    if p.suffix.lower() == ".zip":
        try:
            with zipfile.ZipFile(p) as zf:
                for n in zf.namelist():
                    if n.replace("\\", "/").endswith("resources/app.asar"):
                        h = hashlib.sha256()
                        with zf.open(n) as f:
                            for bloque in iter(lambda: f.read(2**20), b""):
                                h.update(bloque)
                        return h.hexdigest()
        except (OSError, zipfile.BadZipFile):
            return None
        return None
    try:
        return sha256_archivo(p, cache)
    except OSError:
        return None


def plan_pruebas(pl: Plan, wts: dict, procesos: list[str], conocidos: dict, cache: dict):
    c = pl.c
    base = Path(c["pruebas"])
    if not base.is_dir():
        return
    res = reservas(c)
    ahora = c["ahora"]
    cache_remoto: dict = {}
    for carpeta in sorted(p for p in base.iterdir() if p.is_dir() and not es_reparse(p)):
        nombre = carpeta.name.lower()
        if nombre in {x.lower() for x in c["excluir_pruebas"]}:
            pl.proteger(carpeta, "excluida por configuración")
            continue
        r = res.get(nombre)
        if r and not r["liberada"]:
            pl.agregar(carpeta, "ENTORNO_PRUEBA", CONSERVAR, "reserva ACTIVA en COORDINACION.md", reserva=r["extracto"])
            continue
        if any(norm(carpeta) in p for p in procesos):
            pl.agregar(carpeta, "ENTORNO_PRUEBA", CONSERVAR, "un proceso en ejecución usa esta carpeta")
            continue
        if SUFIJO_RETIRO in carpeta.name:
            pl.agregar(carpeta, "RETIRO_INTERRUMPIDO", ELIMINAR, "apartada para retiro por una ejecución interrumpida")
            continue
        if nombre_ajeno(c, carpeta.name):
            pl.agregar(carpeta, "ENTORNO_PRUEBA", CONSERVAR, "su nombre alude a otro agente: se conserva íntegra")
            continue
        if not r:
            pl.agregar(carpeta, "ENTORNO_PRUEBA", CONSERVAR,
                       "sin reserva registrada en COORDINACION.md: dueño desconocido, no se limpia sola")
            continue
        if r.get("agente") not in c["agentes_limpieza_automatica"]:
            pl.agregar(carpeta, "ENTORNO_PRUEBA", CONSERVAR,
                       f"entorno de {r.get('agente') or 'agente no identificado'}: se conserva íntegro; "
                       "sólo su agente lo limpia (cerrar-trabajo --agente)", reserva=r["extracto"])
            continue
        if carpeta_vacia(carpeta):
            edad = (ahora - carpeta.stat().st_mtime) / DIA
            if edad >= c["dias_actividad_prueba"]:
                pl.agregar(carpeta, "CARPETA_VACIA", ELIMINAR, f"carpeta vacía desde hace {edad:.0f} días")
            continue
        m = medir(carpeta)
        edad = (ahora - m["reciente"]) / DIA if m["reciente"] else 9999
        if edad < c["dias_actividad_prueba"]:
            pl.agregar(carpeta, "ENTORNO_PRUEBA", CONSERVAR,
                       f"actividad hace {edad:.1f} días (< {c['dias_actividad_prueba']}): retención mínima", medida=m)
            continue
        estado = "LIBERADA" if r else "sin reserva registrada"
        if norm(carpeta) in wts:
            agregar_worktree(pl, carpeta, wts[norm(carpeta)], cache_remoto, estado)
            continue
        clasificar(pl, carpeta, carpeta, wts, cache_remoto, conocidos, cache, edad, estado, 0)


def agregar_worktree(pl, ruta, info, cache_remoto, estado):
    accion, motivo, sin_seg = estado_worktree(info, cache_remoto)
    if accion in EJECUTABLES and any(nombre_ajeno(pl.c, s) for s in sin_seg):
        accion, motivo = CONSERVAR, "contiene archivos sin seguimiento cuyo nombre alude a otro agente"
    clase = "CLON_GIT" if info.get("principal") else "WORKTREE"
    pl.agregar(ruta, clase, accion, f"{motivo} [{estado}]", repo=info["repo"], head=info.get("HEAD", ""),
               rama=info.get("branch", ""), sin_seguimiento=sin_seg[:50],
               solo_archivos=[s.rstrip("/") for s in sin_seg] if accion == ARCHIVAR else None)


def clasificar(pl, raiz_prueba, carpeta, wts, cache_remoto, conocidos, cache, edad, estado, nivel):
    c = pl.c
    sueltos = []
    hijos = sorted(carpeta.iterdir()) if carpeta.is_dir() else []
    for h in hijos:
        if es_reparse(h):
            continue  # un junction se retira con su worktree o su carpeta, nunca se sigue
        if nombre_ajeno(c, h.name):
            if h.is_dir():
                pl.agregar(h, "ENTORNO_PRUEBA", CONSERVAR, "su nombre alude a otro agente: se conserva íntegra")
            continue  # un archivo así queda fuera de los archivos sueltos: no se archiva ni se retira
        if h.is_file():
            sueltos.append(h)
            continue
        clave = norm(h)
        if clave in wts:
            agregar_worktree(pl, h, wts[clave], cache_remoto, estado)
            continue
        if es_entorno_sintetico(h, wts):
            pl.agregar(h, "ENTORNO_SINTETICO", ELIMINAR,
                       f"entorno sintético autocontenido (marca {MARCA_SINTETICA}) [{estado}]; regenerable por su arnés")
            continue
        if any(k.startswith(clave + os.sep) for k in wts):
            if nivel < 3:
                clasificar(pl, raiz_prueba, h, wts, cache_remoto, conocidos, cache, edad, estado, nivel + 1)
            else:
                pl.agregar(h, "ENTORNO_PRUEBA", CONSERVAR, "contiene un repositorio git anidado demasiado profundo")
            continue
        if nivel < 3 and contiene_marca_sintetica(h, profundidad=3):
            clasificar(pl, raiz_prueba, h, wts, cache_remoto, conocidos, cache, edad, estado, nivel + 1)
            continue
        if SUFIJO_RETIRO in h.name:
            pl.agregar(h, "RETIRO_INTERRUMPIDO", ELIMINAR, "apartada para retiro por una ejecución interrumpida")
            continue
        if NOMBRES_TEMPORALES.match(h.name):
            pl.agregar(h, "TEMPORAL", ELIMINAR, f"temporal de pruebas [{estado}]")
            continue
        if contiene_privados(h):
            pl.agregar(h, "COPIA_PRIVADA_PRUEBA", ELIMINAR,
                       f"copia de datos privados en pruebas, inactiva {edad:.0f} días [{estado}]; "
                       "no se archiva (privacidad): el original vive en la raíz operacional")
            continue
        paquetes = asar_de(h)
        if paquetes and (NOMBRES_PAQUETE.search(h.name) or (h / "resources").is_dir()):
            hashes = [hash_paquete(p, cache) for p in paquetes]
            if hashes and all(x and x in conocidos for x in hashes):
                pl.agregar(h, "PAQUETE_DUPLICADO", ELIMINAR, "paquete cuyo app.asar existe en "
                           + ", ".join(sorted({Path(conocidos[x]).name for x in hashes})) + f" [{estado}]",
                           sha256=hashes)
            else:
                for x, p in zip(hashes, paquetes):
                    if x and x not in conocidos:
                        conocidos[x] = str(p)  # la primera copia única se archiva; las siguientes son duplicadas
                pl.agregar(h, "PAQUETE_UNICO", ARCHIVAR, f"paquete sin copia conocida [{estado}]", sha256=hashes)
            continue
        if edad >= c["dias_residuo_prueba"]:
            pl.agregar(h, "EVIDENCIA_PRUEBA", ARCHIVAR, f"evidencia/scripts inactivos {edad:.0f} días [{estado}]")
        else:
            pl.agregar(h, "EVIDENCIA_PRUEBA", CONSERVAR,
                       f"evidencia reciente ({edad:.0f} < {c['dias_residuo_prueba']} días) [{estado}]")
    if sueltos:
        total = {"bytes": 0, "archivos": 0, "reciente": 0.0, "reparse": []}
        for s in sueltos:
            m = medir(s)
            total["bytes"] += m["bytes"]; total["archivos"] += 1; total["reciente"] = max(total["reciente"], m["reciente"])
        accion = ARCHIVAR if edad >= c["dias_residuo_prueba"] else CONSERVAR
        pl.agregar(carpeta, "ARCHIVOS_SUELTOS", accion, f"{len(sueltos)} archivos en la raíz de la carpeta [{estado}]",
                   medida=total, solo_archivos=[s.name for s in sueltos])


def plan_temporales(pl: Plan, procesos):
    c = pl.c
    ajenas = menciones_ajenas(c)
    for base in map(Path, c["temporales"]):
        if not base.is_dir():
            continue
        es_temp_sistema = norm(base) == norm(c["temp_sistema"])
        for h in sorted(base.iterdir()):
            if es_reparse(h) or any(dentro(h, x) for x in c["temporales_excluir"]):
                continue
            if SUFIJO_RETIRO in h.name:
                pl.agregar(h, "RETIRO_INTERRUMPIDO", ELIMINAR, "apartada para retiro por una ejecución interrumpida")
                continue
            if es_temp_sistema and not any(fnmatch.fnmatch(h.name.lower(), p.lower()) for p in c["temporales_patrones"]):
                continue
            m = medir(h)
            try:  # una carpeta vacía no tiene archivos: cuenta la fecha de la propia carpeta
                propia = h.stat().st_mtime
            except OSError:
                propia = c["ahora"]
            edad = (c["ahora"] - max(m["reciente"] or 0, propia)) / DIA
            if any(norm(h) in p for p in procesos):
                pl.agregar(h, "TEMPORAL", CONSERVAR, "en uso por un proceso", medida=m)
            elif mencionada(h, ajenas):
                pl.agregar(h, "TEMPORAL", CONSERVAR, "citada por otro agente en COORDINACION.md: se conserva", medida=m)
            elif edad < c["dias_temporal"]:
                pl.agregar(h, "TEMPORAL", CONSERVAR, f"modificado hace {edad:.1f} días (< {c['dias_temporal']})", medida=m)
            else:
                pl.agregar(h, "TEMPORAL", ELIMINAR, f"temporal inactivo {edad:.0f} días", medida=m)


def plan_caches(pl: Plan):
    for ruta in map(Path, pl.c["caches"]):
        if ruta.is_dir():
            m = medir(ruta)
            if m["bytes"] >= pl.c["umbral_cache_bytes"]:
                pl.agregar(ruta, "CACHE", ELIMINAR, "caché regenerable sobre el umbral", medida=m)
            else:
                pl.agregar(ruta, "CACHE", CONSERVAR, "caché bajo el umbral", medida=m)


def plan_instalacion(pl: Plan, conocidos: dict, cache: dict):
    c = pl.c
    res = Path(c["desktop_resources"])
    if res.is_dir():
        for vigente in ("app.asar", "app.asar.unpacked"):
            if (res / vigente).exists():
                pl.proteger(res / vigente, "instalación Desktop vigente")
        antes = sorted((p for p in res.glob("app.asar.antes-*") if p.is_file()), key=lambda p: -p.stat().st_mtime)
        for i, p in enumerate(antes):
            if i < c["conservar_asar_antes"]:
                h = hash_paquete(p, cache)
                if h:
                    conocidos.setdefault(h, str(p))  # se conserva: cuenta como copia conocida
                pl.agregar(p, "RESPALDO_INSTALACION", CONSERVAR, f"uno de los {c['conservar_asar_antes']} asar previos más recientes")
                continue
            h = hash_paquete(p, cache)
            if h and h in conocidos:
                pl.agregar(p, "RESPALDO_INSTALACION", ELIMINAR, f"asar previo; idéntico a {Path(conocidos[h]).name}", sha256=[h])
            else:
                if h:
                    conocidos[h] = str(p)
                pl.agregar(p, "RESPALDO_INSTALACION", ARCHIVAR, "asar previo sin otra copia conocida", sha256=[h])
    ks = kits(c)
    protegidas = set()
    if ks:
        # La reversión de la instalación vigente de CADA componente: el último kit Desktop (asar) y el último
        # kit Motor (python_* o «respaldo» de los kits sólo-Motor) se protegen aunque otros sean más nuevos.
        vigentes = []
        for comp in ("desktop", "motor"):
            delcomp = [k for k in ks if comp in k["componentes"]]
            if delcomp:
                vigentes.append(max(delcomp, key=lambda k: (k["instalada_en"], k["mtime"])))
        if not vigentes:
            vigentes = [max(ks, key=lambda k: (k["instalada_en"], k["mtime"]))]
        for k in ks:
            if any(k is v for v in vigentes) or k["estado"] not in ("INSTALADA", "RECUPERADA", "ABORTADA_SIN_CAMBIOS"):
                for r in k["rutas"]:
                    protegidas.add(norm(Path(r).parent if Path(r).is_file() or (Path(r).suffix and not Path(r).is_dir()) else r))
                    pl.proteger(r, f"recuperación del kit {Path(k['archivo']).name} ({k['estado']})")
    respaldos = sorted((p for p in Path(c["local_atlas"]).glob("respaldo-*") if p.is_dir()),
                       key=lambda p: -p.stat().st_mtime)
    for i, p in enumerate(respaldos):
        if norm(p) in protegidas or any(dentro(x, p) for x in protegidas):
            pl.agregar(p, "RESPALDO_KIT", CONSERVAR, "respaldo de recuperación de la instalación vigente o en curso")
        elif i < c["conservar_respaldos_kit"]:
            pl.agregar(p, "RESPALDO_KIT", CONSERVAR, f"uno de los {c['conservar_respaldos_kit']} respaldos de kit más recientes")
        else:
            hs = [hash_paquete(a, cache) for a in p.rglob("*.asar")]
            if hs and all(h in conocidos for h in hs):
                pl.agregar(p, "RESPALDO_KIT", ELIMINAR, "respaldo de kit superado; su asar existe en "
                           + ", ".join(sorted({Path(conocidos[h]).name for h in hs})), sha256=hs)
            else:
                pl.agregar(p, "RESPALDO_KIT", ARCHIVAR, "respaldo de kit superado con contenido sin otra copia", sha256=hs)


def plan_respaldos_operacionales(pl: Plan):
    c = pl.c
    base = Path(c["raiz_trabajo"]) / "respaldos" / "acciones_operacionales"
    if not base.is_dir():
        return
    referencias = ""
    for f in (Path(c["raiz_trabajo"]) / "operacion" / "actual").glob("*.json"):
        referencias += leer_texto(f)
    # El PULL (estado_confirmado._traer_publicados) vuelve a copiar desde la raíz publicada toda carpeta de
    # respaldos/ que falte en la de trabajo: retirar aquí lo que sigue en G: no libera nada y reescribe la raíz.
    publicada = Path(c["raiz_publicada"]) / "respaldos" / "acciones_operacionales"
    carpetas = sorted((p for p in base.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)
    for i, p in enumerate(carpetas):
        m = re.match(r"(\d{8})_(\d{6})", p.name)
        fecha = dt.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S").timestamp() if m else p.stat().st_mtime
        edad = (c["ahora"] - fecha) / DIA
        if p.name in referencias:
            pl.agregar(p, "RESPALDO_OPERACIONAL", CONSERVAR, "referenciado por el registro operacional vigente")
        elif i < c["conservar_respaldos_operacionales"] or edad < c["dias_respaldo_operacional"]:
            continue  # retención normal: no se lista para no inflar el plan
        elif (publicada / p.name).exists():
            pl.agregar(p, "RESPALDO_OPERACIONAL", CONSERVAR,
                       "sigue en la raíz publicada: el PULL lo traería de vuelta; se poda con el Motor bajo turno")
        else:
            pl.agregar(p, "RESPALDO_OPERACIONAL", ARCHIVAR,
                       f"respaldo previo a acción de hace {edad:.0f} días, no referenciado; archivar antes de retirar")


def plan_informativo(pl: Plan, disco: dict | None):
    c = pl.c
    pub = Path(c["raiz_publicada"]) / "reportes" / "vigentes"
    loc = Path(c["raiz_trabajo"]) / "reportes" / "vigentes"
    if pub.is_dir() and loc.is_dir():
        locales = {p.name for p in loc.iterdir()}
        sobrantes = [p for p in pub.iterdir() if p.is_dir() and p.name not in locales]
        if sobrantes:
            total = {"bytes": 0, "archivos": 0, "reciente": 0.0, "reparse": []}
            for s in sobrantes:
                m = medir(s); total["bytes"] += m["bytes"]; total["archivos"] += m["archivos"]
            pl.agregar(pub, "DRIVE_REPORTES", INFORMATIVO,
                       f"{len(sobrantes)} publicaciones en G: ya podadas en la raíz de trabajo; las retira el Motor "
                       "bajo turno (estado_confirmado no propaga borrados de reportes/respaldos)", medida=total)
    if disco:
        snaps = [p for p in Path(disco["raiz"]).glob("Atlas-respaldo-*") if p.is_dir()]
        if snaps:
            total = {"bytes": 0, "archivos": 0, "reciente": 0.0, "reparse": []}
            for s in snaps:
                m = medir(s); total["bytes"] += m["bytes"]; total["archivos"] += m["archivos"]
                total["reciente"] = max(total["reciente"], m["reciente"])
            pl.agregar(Path(disco["raiz"]), "ARCHIVO_INSTANTANEAS", INFORMATIVO,
                       f"{len(snaps)} instantáneas completas Atlas-respaldo-*: retención (7 diarias, 8 semanales, "
                       "mensuales) requiere decisión humana", medida=total)


def construir_plan(c: dict) -> dict:
    t0 = time.time()
    pl = Plan(c)
    disco = disco_archivo(c)
    procesos = procesos_con_rutas()
    cache: dict = {}
    # Lo que se conserva y ya contiene paquetes: distribución, instalación vigente.
    conocidos = conocidos_iniciales(c, cache)
    wts = worktrees(c)
    plan_instalacion(pl, conocidos, cache)
    plan_pruebas(pl, wts, procesos, conocidos, cache)
    plan_temporales(pl, procesos)
    plan_caches(pl)
    plan_respaldos_operacionales(pl)
    plan_informativo(pl, disco)
    return cerrar_plan(pl, disco, t0, "general")


def conocidos_iniciales(c: dict, cache: dict) -> dict[str, str]:
    conocidos: dict[str, str] = {}
    conocidos.update(hashes_distribucion(c, cache))
    vigente = Path(c["desktop_resources"]) / "app.asar"
    if vigente.is_file():
        conocidos[sha256_archivo(vigente, cache)] = str(vigente)
    return conocidos


def cerrar_plan(pl: Plan, disco: dict | None, t0: float, tipo: str, **extra) -> dict:
    c = pl.c
    # Red de seguridad: ninguna acción sobre rutas vetadas.
    for e in pl.elementos:
        if e["accion"] in EJECUTABLES:
            veto = candidata_segura(c, e["ruta"])
            if veto:
                e["accion"], e["motivo"] = CONSERVAR, veto
        if e["accion"] == ARCHIVAR and not disco:
            e["bloqueo"] = "disco de archivo no conectado: no se archiva ni se retira; Atlas sigue operando"
    pl.proteger(c["raiz_trabajo"], "raíz de trabajo operacional (salvo respaldos de acciones archivados)")
    pl.proteger(c["raiz_publicada"], "raíz publicada (Drive): sólo la modifica el Motor bajo turno")
    pl.proteger(Path(c["local_atlas"]) / "cache", "custodia local y diarios pendientes (incluido 9145)")
    pl.proteger(Path(c["local_atlas"]) / "acceso", "credenciales y cuentas recordadas")
    pl.proteger(Path(c["local_atlas"]) / "runtime", "runtimes OCR (PaddleOCR es el proveedor por defecto)")
    pl.proteger(c["motor_instalado"], "Motor instalado")
    resumen: dict = {}
    for e in pl.elementos:
        r = resumen.setdefault(e["accion"], {"elementos": 0, "bytes": 0})
        r["elementos"] += 1
        r["bytes"] += e["bytes"]
    recuperable = sum(e["bytes"] for e in pl.elementos if e["accion"] in (ELIMINAR, RETIRAR_WORKTREE)) + \
        sum(e["bytes"] for e in pl.elementos if e["accion"] == ARCHIVAR and not e.get("bloqueo"))
    plan = {
        "version": VERSION, "tipo": tipo, **extra, "equipo": c["equipo"], "escritor": c["escritor_local"],
        "generado": dt.datetime.fromtimestamp(c["ahora"]).isoformat(timespec="seconds"),
        "sintetico": sintetico(), "segundos": round(time.time() - t0, 1),
        "disco_archivo": disco, "disco_archivo_esperado": c["identidad"].get("disco_archivo"),
        "resumen": resumen, "recuperable_bytes": recuperable,
        "recuperable_sin_disco_bytes": sum(e["bytes"] for e in pl.elementos if e["accion"] in (ELIMINAR, RETIRAR_WORKTREE)),
        "protecciones": pl.protecciones, "elementos": sorted(pl.elementos, key=lambda e: (-e["bytes"], e["ruta"])),
    }
    cuerpo = json.dumps({k: v for k, v in plan.items() if k != "huella"}, sort_keys=True, ensure_ascii=False)
    plan["huella"] = hashlib.sha256(cuerpo.encode()).hexdigest()[:12]
    return plan


def carpeta_vacia(p: Path) -> bool:
    try:
        return not any(os.scandir(p))
    except OSError:
        return False


def construir_plan_cierre(c: dict, carpeta, agente: str) -> dict:
    """Limpieza al terminar un trabajo técnico: una carpeta de pruebas cuya reserva ya se liberó.

    No espera los 7 días de inactividad, pero exige reserva LIBERADA por el MISMO agente que la pide
    (otro agente puede querer reutilizar su entorno), ningún proceso usándola y un período de quietud; git (limpio, en remoto, sin stash) protege igual que siempre y la evidencia
    se conserva."""
    t0 = time.time()
    carpeta = Path(carpeta)
    if not carpeta.is_dir() or norm(carpeta.parent) != norm(c["pruebas"]) or es_reparse(carpeta):
        raise SystemExit(f"--carpeta debe ser una carpeta directa de {c['pruebas']}: {carpeta}")
    pl = Plan(c)
    disco = disco_archivo(c)
    rechazos = []
    r = reservas(c).get(carpeta.name.lower())
    if not r:
        rechazos.append("sin reserva registrada en COORDINACION.md: no consta que el trabajo terminó")
    elif not r["liberada"]:
        rechazos.append("reserva ACTIVA en COORDINACION.md")
    elif r.get("agente") != agente:
        rechazos.append(f"la reserva es de «{r.get('agente') or 'agente no identificado'}», no de «{agente}»: "
                        "sólo su agente cierra el trabajo")
    if any(norm(carpeta) in p for p in procesos_con_rutas()):
        rechazos.append("un proceso en ejecución usa esta carpeta")
    m = medir(carpeta)
    minutos = (c["ahora"] - m["reciente"]) / 60 if m["reciente"] else 1e9
    if minutos < c["minutos_quietud_cierre"]:
        rechazos.append(f"modificada hace {minutos:.1f} min (< {c['minutos_quietud_cierre']}): trabajo aún en curso")
    if rechazos:
        pl.agregar(carpeta, "ENTORNO_PRUEBA", CONSERVAR, "; ".join(rechazos), medida=m)
    elif carpeta_vacia(carpeta):
        pl.agregar(carpeta, "CARPETA_VACIA", ELIMINAR, "carpeta de trabajo vacía", medida=m)
    else:
        cache: dict = {}
        conocidos = conocidos_iniciales(c, cache)
        wts = worktrees(c)
        if norm(carpeta) in wts:
            agregar_worktree(pl, carpeta, wts[norm(carpeta)], {}, "cierre de trabajo")
        else:
            # edad 0: evidencia y archivos sueltos se conservan; lo regenerable y lo respaldado en git se retira.
            clasificar(pl, carpeta, carpeta, wts, {}, conocidos, cache, 0, "cierre de trabajo", 0)
    return cerrar_plan(pl, disco, t0, "cierre", carpeta=str(carpeta), agente=agente, rechazos=rechazos)


# ---------------------------------------------------------------------------------------------- informe
def gb(n):
    return f"{n / 2**30:,.2f} GB".replace(",", "X").replace(".", ",").replace("X", ".")


def informe_md(plan: dict) -> str:
    titulo = "Cierre de trabajo " + Path(plan["carpeta"]).name if plan.get("tipo") == "cierre" else "Plan de mantenimiento de almacenamiento"
    l = [f"# {titulo} — {plan['equipo']} — {plan['generado']}", "",
         f"SIMULACIÓN. Huella `{plan['huella']}`. No se eliminó ni trasladó nada.", ""]
    if plan.get("rechazos"):
        l += ["**Cierre rechazado:** " + "; ".join(plan["rechazos"]) + ".", ""]
    d = plan["disco_archivo"]
    l.append(f"Disco de archivo: {'conectado en ' + d['raiz'] + ' (' + d['etiqueta'] + ', serie ' + d['serie_volumen'] + ')' if d else 'NO conectado o no configurado: las acciones de archivo quedan bloqueadas'}.")
    l += ["", f"**Recuperable:** {gb(plan['recuperable_bytes'])} (sin disco de archivo: {gb(plan['recuperable_sin_disco_bytes'])}).", "",
          "| Acción | Elementos | Tamaño |", "|---|---:|---:|"]
    for a in (ELIMINAR, RETIRAR_WORKTREE, ARCHIVAR, CONSERVAR, INFORMATIVO):
        r = plan["resumen"].get(a)
        if r:
            l.append(f"| {a} | {r['elementos']} | {gb(r['bytes'])} |")
    clases: dict = {}
    for e in plan["elementos"]:
        k = (e["clase"], e["accion"])
        clases.setdefault(k, [0, 0])
        clases[k][0] += 1
        clases[k][1] += e["bytes"]
    l += ["", "## Por clase", "", "| Clase | Acción | Elementos | Tamaño |", "|---|---|---:|---:|"]
    for (cl, a), (n, b) in sorted(clases.items(), key=lambda x: -x[1][1]):
        l.append(f"| {cl} | {a} | {n} | {gb(b)} |")
    l += ["", "## Protecciones fijas", ""] + [f"- `{p['ruta']}`: {p['motivo']}" for p in plan["protecciones"]]
    for a in (ELIMINAR, RETIRAR_WORKTREE, ARCHIVAR, INFORMATIVO, CONSERVAR):
        es = [e for e in plan["elementos"] if e["accion"] == a]
        if not es:
            continue
        l += ["", f"## {a} ({len(es)})", "", "| Tamaño | Clase | Ruta | Motivo |", "|---:|---|---|---|"]
        for e in es[:400]:
            motivo = e["motivo"] + (f" — {e['bloqueo']}" if e.get("bloqueo") else "")
            l.append(f"| {gb(e['bytes'])} | {e['clase']} | `{e['ruta']}` | {motivo.replace('|', '/')} |")
        if len(es) > 400:
            l.append(f"| | | … {len(es) - 400} más en el JSON | |")
    return "\n".join(l) + "\n"


# ---------------------------------------------------------------------------------------------- ejecución
class Interrupcion(BaseException):
    """Sólo pruebas: simula que el proceso muere en un punto concreto (no la atrapa ningún except Exception)."""


_PUNTO_INTERRUPCION: str | None = None


def punto(nombre: str):
    if _PUNTO_INTERRUPCION == nombre:
        raise Interrupcion(nombre)


class Omitido(Exception):
    pass


def escribir_atomico(ruta: Path, texto: str):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(texto)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, ruta)


def miembros_actuales(origen: Path, solo: set) -> dict[str, str]:
    res = {}
    raices = [origen] if origen.is_file() else ([origen / s for s in solo] if solo else [origen])
    for raiz in raices:
        fuentes = []
        if raiz.is_file() and not es_reparse(raiz):
            fuentes.append(raiz)
        else:
            for d, ds, fs in os.walk(raiz, followlinks=False):
                ds[:] = [x for x in ds if not es_reparse(Path(d) / x)]
                fuentes += [Path(d) / f for f in fs if not es_reparse(Path(d) / f)]
        for f in fuentes:
            if es_credencial(f.name):
                continue
            nombre = f.name if origen.is_file() else str(f.relative_to(origen))
            res[nombre.replace("\\", "/")] = sha256_archivo(f, {})
    return res


def archivo_coincide(origen: Path, solo: set, destino: Path) -> bool:
    man = leer_json(destino.with_suffix(".json"))
    if not man or norm(man.get("origen", "")) != norm(corto(str(origen))):
        return False
    try:
        if sha256_archivo(destino, {}) != man.get("zip_sha256"):
            return False
        return miembros_actuales(origen, solo) == man.get("miembros")
    except OSError:
        return False


class Diario:
    """Registro persistente de retiros (jsonl, fsync por línea): lo que empezó y no terminó se completa
    en la siguiente ejecución."""

    def __init__(self, c: dict):
        self.ruta = Path(c["mantenimiento"]) / "diario.jsonl"

    def anotar(self, evento: str, **datos):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        linea = json.dumps({"t": dt.datetime.now().isoformat(timespec="seconds"), "evento": evento, **datos},
                           ensure_ascii=False)
        with open(self.ruta, "a", encoding="utf-8") as f:
            f.write(linea + "\n")
            f.flush()
            os.fsync(f.fileno())

    def pendientes(self) -> list[dict]:
        estado: dict[str, dict] = {}
        for linea in leer_texto(self.ruta).splitlines():
            try:
                d = json.loads(linea)
            except ValueError:
                continue  # una línea cortada por la interrupción no invalida el resto
            clave = d.get("id")
            if not clave:
                continue
            if d["evento"] in ("hecho", "revertido", "fallo"):
                estado.pop(clave, None)
            else:
                estado.setdefault(clave, {}).update({k: v for k, v in d.items() if v is not None})
        return list(estado.values())

    def rotar(self, maximo=5 * 2**20):
        try:
            if self.ruta.stat().st_size > maximo and not self.pendientes():
                os.replace(self.ruta, self.ruta.with_name("diario.anterior.jsonl"))
        except OSError:
            pass


def proceso_vivo(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x100000, False, int(pid))  # SYNCHRONIZE
    if not h:
        return False
    try:
        return k32.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT: sigue vivo
    finally:
        k32.CloseHandle(h)


class Bloqueo:
    """Una sola ejecución que modifica a la vez; el bloqueo de un proceso muerto se recupera."""

    def __init__(self, c: dict):
        self.ruta = Path(c["mantenimiento"]) / "bloqueo.json"
        self.c = c

    def __enter__(self):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                d = leer_json(self.ruta) or {}
                edad = time.time() - float(d.get("t", 0))
                if d.get("pid") and proceso_vivo(int(d["pid"])) and edad < 12 * 3600:
                    raise SystemExit(f"Otra ejecución de mantenimiento en curso (pid {d['pid']})") from None
                try:
                    self.ruta.unlink()  # bloqueo abandonado por una ejecución interrumpida
                except FileNotFoundError:
                    pass
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "t": time.time(), "equipo": self.c["equipo"]}, f)
            return self
        raise SystemExit("No se pudo tomar el bloqueo de mantenimiento")

    def __exit__(self, *exc):
        try:
            self.ruta.unlink()
        except FileNotFoundError:
            pass
        return False


def lapida_de(ruta: Path, ident: str) -> Path:
    return ruta.with_name(f".{ruta.name}{SUFIJO_RETIRO}{re.sub(r'[^0-9A-Za-z]', '', ident)[:24]}")


def terminar_retiro(lapida: Path, repo: str | None, registro: list):
    if SUFIJO_RETIRO not in lapida.name:
        raise RuntimeError(f"no es una ruta apartada para retiro: {lapida}")
    if largo(lapida).exists() or es_reparse(largo(lapida)):
        if medir(lapida).get("artefacto"):
            raise Omitido("distribución: retiro suspendido, conservar artefactos")
        borrar_arbol(lapida, registro)
    if repo and Path(repo).exists():
        git(repo, "worktree", "prune", "--expire", "now")


def retirar(c: dict, e: dict, diario: Diario, registro: list, sub: str | None = None):
    """Aparta con un renombre atómico (falla sin tocar nada si algo la tiene abierta) y después borra."""
    ruta = Path(e["ruta"]) / sub if sub else Path(e["ruta"])
    ident = f"{e['id']}:{sub}" if sub else e["id"]
    if medir(ruta).get("artefacto"):
        raise Omitido("distribución: no retirar artefactos")
    lapida = lapida_de(ruta, ident)
    repo = e.get("repo") if e["clase"] == "WORKTREE" else None
    diario.anotar("inicio", id=ident, ruta=str(ruta), lapida=str(lapida), clase=e["clase"], accion=e["accion"],
                  repo=repo)
    punto("antes_apartar")
    try:
        os.rename(largo(ruta), largo(lapida))
    except OSError as error:
        diario.anotar("revertido", id=ident, motivo=f"no se pudo apartar: {error}")
        raise Omitido(f"en uso o inaccesible; no se tocó nada ({error.__class__.__name__}: {error.strerror or error})") from None
    diario.anotar("apartado", id=ident)
    punto("antes_borrar")
    terminar_retiro(lapida, repo, registro)
    diario.anotar("hecho", id=ident)
    registro.append(f"retirado: {ruta}")


def reanudar(c: dict, diario: Diario, registro: list) -> dict:
    """Completa lo que una ejecución interrumpida dejó a medias, según el diario."""
    res = {"completados": [], "revertidos": [], "errores": []}
    for p in diario.pendientes():
        ruta = Path(p.get("ruta", ""))
        lapida = Path(p["lapida"]) if p.get("lapida") else None
        try:
            veto = candidata_segura(c, ruta)
            if veto:
                diario.anotar("fallo", id=p["id"], motivo=veto)
                res["errores"].append({"ruta": str(ruta), "motivo": veto})
                continue
            if lapida and (largo(lapida).exists() or es_reparse(largo(lapida))):
                terminar_retiro(lapida, p.get("repo"), registro)
                diario.anotar("hecho", id=p["id"], reanudado=True)
                res["completados"].append(str(ruta))
            elif lapida and not largo(ruta).exists() and not es_reparse(largo(ruta)):
                if p.get("repo"):
                    git(p["repo"], "worktree", "prune", "--expire", "now")
                diario.anotar("hecho", id=p["id"], reanudado=True)
                res["completados"].append(str(ruta))
            else:
                # Nunca llegó a apartarse (o sólo se archivó): sigue intacto y el plan lo vuelve a evaluar.
                diario.anotar("revertido", id=p["id"], motivo="no llegó a apartarse; se reevalúa en el plan")
                res["revertidos"].append(str(ruta))
        except Exception as error:  # noqa: BLE001 - queda pendiente para la próxima ejecución
            res["errores"].append({"ruta": str(ruta), "motivo": f"error: {error}"})
    for repo in c["repos"]:
        if Path(repo).exists():
            git(repo, "worktree", "prune", "--expire", "now")
    return res


def ejecutar_elemento(c: dict, e: dict, disco, plan: dict, diario: Diario, registro: list):
    ruta = Path(e["ruta"])
    if e["accion"] == ELIMINAR and e["clase"] == "WORKTREE":  # registro huérfano
        git(e["repo"], "worktree", "prune", "--expire", "now")
        return
    if e["accion"] == ARCHIVAR:
        if not disco:
            raise Omitido("disco de archivo no conectado")
        diario.anotar("inicio", id=e["id"], ruta=str(ruta), clase=e["clase"], accion=e["accion"])
        destino = archivar(e, disco, plan, registro)
        diario.anotar("archivado", id=e["id"], destino=str(destino))
        punto("tras_archivo")
        if e.get("solo_archivos") and e["clase"] not in ("WORKTREE", "CLON_GIT"):
            for s in e["solo_archivos"]:
                retirar(c, e, diario, registro, sub=s)
            diario.anotar("hecho", id=e["id"])
            return
    retirar(c, e, diario, registro)


def revalidar_reserva(c: dict, ruta) -> str | None:
    base = Path(c["pruebas"])
    if not dentro(ruta, base):
        return None
    try:
        primera = Path(ruta).resolve().relative_to(base.resolve()).parts[0].lower()
    except (ValueError, IndexError):
        return None
    r = reservas(c).get(primera)
    if r and not r["liberada"]:
        return "reserva ACTIVA en COORDINACION.md (registrada después del plan)"
    return None


def ejecutar(c: dict, plan: dict, elementos: list[dict], disco, limite: int, diario: Diario) -> dict:
    registro, hechos, omitidos = [], [], []
    for e in elementos:
        if len(hechos) >= limite:
            omitidos.append({"ruta": e["ruta"], "motivo": "límite de elementos"})
            continue
        veto = candidata_segura(c, e["ruta"]) or revalidar_reserva(c, e["ruta"])
        if veto:
            omitidos.append({"ruta": e["ruta"], "motivo": veto})
            continue
        try:
            ejecutar_elemento(c, e, disco, plan, diario, registro)
            hechos.append({"ruta": e["ruta"], "accion": e["accion"], "clase": e["clase"], "bytes": e["bytes"]})
        except Omitido as motivo:
            omitidos.append({"ruta": e["ruta"], "motivo": str(motivo)})
        except Exception as error:  # noqa: BLE001 - se registra y se sigue con el resto
            omitidos.append({"ruta": e["ruta"], "motivo": f"error: {error}"})
    for repo in c["repos"]:
        if Path(repo).exists():
            git(repo, "worktree", "prune", "--expire", "now")
    return {"plan": plan["huella"], "hechos": hechos, "omitidos": omitidos, "registro": registro,
            "liberado_bytes": sum(h["bytes"] for h in hechos)}


# ---------------------------------------------------------------------------------------------- aplicar
def retirar_reparse(raiz: Path, registro: list):
    """Quita junctions/symlinks dentro de raiz SIN seguirlos (os.rmdir/unlink sobre el enlace)."""
    for d, ds, fs in os.walk(largo(raiz), topdown=True, followlinks=False):
        for nombre in list(ds) + fs:
            p = Path(d) / nombre
            if es_reparse(p):
                (os.rmdir if p.is_dir() else os.unlink)(p)
                registro.append(f"enlace retirado sin seguir: {corto(str(p))}")
                if nombre in ds:
                    ds.remove(nombre)


def borrar_arbol(ruta: Path, registro: list):
    ruta = largo(ruta)
    if es_reparse(ruta):
        (os.rmdir if ruta.is_dir() else os.unlink)(ruta)
        return
    if ruta.is_file():
        os.chmod(ruta, stat.S_IWRITE)
        ruta.unlink()
        return
    retirar_reparse(ruta, registro)
    def falla(error):
        raise error  # nada se omite en silencio
    for d, ds, fs in os.walk(ruta, topdown=False, followlinks=False, onerror=falla):
        for f in fs:
            p = Path(d) / f
            os.chmod(p, stat.S_IWRITE)
            p.unlink()
            punto("durante_borrado")
        for x in ds:
            os.rmdir(Path(d) / x)
    os.rmdir(ruta)


def archivar(e: dict, disco: dict, plan: dict, registro: list) -> Path:
    origen = largo(e["ruta"])
    relativa = re.sub(r"[:\\/]+", "__", corto(str(origen))).strip("_")
    destino = largo(Path(disco["raiz"]) / "Atlas-archivo" / plan["equipo"] / plan["generado"][:10] / f"{relativa}.zip")
    destino.parent.mkdir(parents=True, exist_ok=True)
    solo = set(e.get("solo_archivos") or [])
    n = 1
    while destino.exists():
        # Reanudación: un archivo previo del MISMO contenido (manifiesto verificado) se reutiliza.
        if archivo_coincide(origen, solo, destino):
            registro.append(f"archivo previo verificado y reutilizado: {corto(str(destino))}")
            return Path(corto(str(destino)))
        n += 1
        destino = destino.with_name(re.sub(r"(-\d+)?\.zip$", f"-{n}.zip", destino.name))
    miembros, omitidos = {}, []
    temporal = destino.with_suffix(".zip.parcial")
    if temporal.exists():
        temporal.unlink()  # resto de una ejecución interrumpida: nunca llegó a ser un archivo válido
    with zipfile.ZipFile(temporal, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        if origen.is_file():
            fuentes = [origen]
        else:
            fuentes = []
            for raiz in ([origen / s for s in solo] if solo else [origen]):
                if raiz.is_file() and not es_reparse(raiz):
                    fuentes.append(raiz)
                    continue
                def falla(error):
                    raise error  # un directorio ilegible aborta el archivo: no se retira nada
                for d, ds, fs in os.walk(raiz, followlinks=False, onerror=falla):
                    ds[:] = [x for x in ds if not es_reparse(Path(d) / x)]
                    fuentes += [Path(d) / f for f in fs if not es_reparse(Path(d) / f)]
        for f in fuentes:
            if es_credencial(f.name):
                omitidos.append(corto(str(f)))
                continue
            nombre = f.name if origen.is_file() else str(f.relative_to(origen))
            h = hashlib.sha256()
            with open(f, "rb") as src, zf.open(nombre, "w", force_zip64=True) as dst:
                for bloque in iter(lambda: src.read(2**20), b""):
                    h.update(bloque)
                    dst.write(bloque)
            miembros[nombre.replace("\\", "/")] = h.hexdigest()
            punto("durante_archivo")
    with zipfile.ZipFile(temporal) as zf:  # verificación independiente
        for nombre, esperado in miembros.items():
            h = hashlib.sha256()
            with zf.open(nombre) as f:
                for bloque in iter(lambda: f.read(2**20), b""):
                    h.update(bloque)
            if h.hexdigest() != esperado:
                raise RuntimeError(f"verificación SHA-256 fallida en {nombre}")
    if not solo and not origen.is_file():  # completitud: todo archivo medido está en el zip o es credencial omitida
        medidos = medir(origen)["archivos"]
        if len(miembros) + len(omitidos) != medidos:
            temporal.unlink()
            raise RuntimeError(f"archivo incompleto: {len(miembros)} + {len(omitidos)} credenciales != {medidos} archivos")
    os.replace(temporal, destino)
    manifiesto = {"origen": corto(str(origen)), "plan": plan["huella"], "equipo": plan["equipo"], "miembros": miembros,
                  "omitidos_credenciales": omitidos, "zip_sha256": sha256_archivo(destino, {})}
    escribir_atomico(destino.with_suffix(".json"), json.dumps(manifiesto, ensure_ascii=False, indent=1))
    registro.append(f"archivado y verificado: {corto(str(origen))} -> {corto(str(destino))} "
                    f"({len(miembros)} archivos, {len(omitidos)} credenciales omitidas)")
    return Path(corto(str(destino)))


def aplicar(c: dict, plan_guardado: dict, confirmo: str, limite: int) -> dict:
    if plan_guardado.get("equipo") != c["equipo"]:
        raise SystemExit("El plan es de otro equipo")
    if not sintetico() and plan_guardado.get("escritor") != c["identidad"]["escritor"]:
        raise SystemExit("El plan no corresponde al escritor de este equipo")
    if c["escritor_local"] != plan_guardado.get("escritor"):
        raise SystemExit("El escritor local cambió desde el plan")
    if confirmo != f"RETIRAR-{plan_guardado['huella']}":
        raise SystemExit(f"Confirmación incorrecta: se espera RETIRAR-{plan_guardado['huella']}")
    edad = time.time() - dt.datetime.fromisoformat(plan_guardado["generado"]).timestamp()
    if edad > DIA and not sintetico():
        raise SystemExit("El plan tiene más de 24 horas: generar uno nuevo")
    with Bloqueo(c):
        diario = Diario(c)
        reanudado = reanudar(c, diario, [])
        # Recalcula protecciones: reservas, procesos, git, discos (y, en un cierre, quietud y liberación).
        if plan_guardado.get("tipo") == "cierre":
            nuevo = construir_plan_cierre(c, plan_guardado["carpeta"], plan_guardado["agente"])
        else:
            nuevo = construir_plan(c)
        actuales = {e["id"]: e for e in nuevo["elementos"]}
        elegidos, omitidos = [], []
        for e in plan_guardado["elementos"]:
            if e["accion"] not in EJECUTABLES:
                continue
            a = actuales.get(e["id"])
            if not a or a["accion"] != e["accion"]:
                omitidos.append({"ruta": e["ruta"], "motivo": "cambió de acción o ya no existe al revalidar"})
            elif a["bytes"] > e["bytes"] * 1.05 + 2**20 or a["reciente"] > e["reciente"] + 1:
                omitidos.append({"ruta": e["ruta"], "motivo": "modificado desde el plan"})
            else:
                elegidos.append(e)
        r = ejecutar(c, plan_guardado, elegidos, nuevo["disco_archivo"], limite, diario)
        diario.rotar()
    r["omitidos"] = omitidos + r["omitidos"]
    r["reanudado"] = reanudado
    return r


# ---------------------------------------------------------------------------------------------- periódico
def habilitacion(c: dict) -> dict:
    """Habilitación humana del modo real, ligada a este equipo y a su escritor."""
    d = leer_json(Path(c["mantenimiento"]) / "habilitacion.json") or {}
    if d.get("equipo") != c["equipo"] or d.get("escritor") != c["escritor_local"]:
        return {"modo": "simulacion", "motivo": "sin habilitación para este equipo/escritor"}
    return d


def habilitar(c: dict, modo: str, confirmo: str, por: str) -> dict:
    if modo == "aplicar" and confirmo != f"HABILITAR-{c['equipo']}":
        raise SystemExit(f"Confirmación incorrecta: se espera HABILITAR-{c['equipo']}")
    d = {"modo": modo, "equipo": c["equipo"], "escritor": c["escritor_local"], "por": por,
         "fecha": dt.datetime.now().isoformat(timespec="seconds")}
    escribir_atomico(Path(c["mantenimiento"]) / "habilitacion.json", json.dumps(d, ensure_ascii=False, indent=1))
    return d


def seleccion_periodica(plan: dict) -> tuple[list, list]:
    elegidos, en_espera = [], []
    for e in plan["elementos"]:
        if e["accion"] not in EJECUTABLES:
            continue
        if e["clase"] not in CLASES_AUTOMATICAS:
            en_espera.append({**e, "espera": "requiere plan confirmado por una persona"})
        elif e.get("bloqueo"):
            en_espera.append({**e, "espera": e["bloqueo"]})
        else:
            elegidos.append(e)
    return elegidos, en_espera


def periodico(c: dict, pedir_aplicar: bool, salida: Path | None) -> dict:
    """Mantenimiento periódico: reanuda lo interrumpido y aplica el subconjunto automático del plan.

    Simula salvo que concurran --aplicar, ATLAS_ALMACENAMIENTO_APLICAR=1 y la habilitación del equipo."""
    hab = habilitacion(c)
    real = pedir_aplicar and hab.get("modo") == "aplicar" and (
        sintetico() or os.environ.get("ATLAS_ALMACENAMIENTO_APLICAR") == "1")
    motivo = "aplicación habilitada" if real else (
        "simulación pedida" if not pedir_aplicar else
        "equipo no habilitado (habilitar --modo aplicar)" if hab.get("modo") != "aplicar" else
        "falta ATLAS_ALMACENAMIENTO_APLICAR=1")
    salida = Path(salida) if salida else Path(c["mantenimiento"])
    resultado: dict = {"modo": "APLICAR" if real else "SIMULACION", "motivo_modo": motivo,
                       "inicio": dt.datetime.now().isoformat(timespec="seconds")}
    diario = Diario(c)
    if real:
        with Bloqueo(c):
            resultado["reanudado"] = reanudar(c, diario, [])
            plan = construir_plan(c)
            elegidos, en_espera = seleccion_periodica(plan)
            r = ejecutar(c, plan, elegidos, plan["disco_archivo"], c["limite_periodico"], diario)
            diario.rotar()
            resultado.update(hechos=r["hechos"], omitidos=r["omitidos"], liberado_bytes=r["liberado_bytes"])
    else:
        plan = construir_plan(c)
        elegidos, en_espera = seleccion_periodica(plan)
        resultado["reanudacion_pendiente"] = diario.pendientes()
    resultado.update(
        plan=plan["huella"], disco_archivo=bool(plan["disco_archivo"]),
        automatico={"elementos": len(elegidos), "bytes": sum(e["bytes"] for e in elegidos)},
        en_espera={"elementos": len(en_espera), "bytes": sum(e["bytes"] for e in en_espera)},
        protegidos={"elementos": sum(1 for e in plan["elementos"] if e["accion"] == CONSERVAR),
                    "bytes": sum(e["bytes"] for e in plan["elementos"] if e["accion"] == CONSERVAR),
                    "fijos": len(plan["protecciones"])},
        fin=dt.datetime.now().isoformat(timespec="seconds"))
    resultado["por_clase"] = {}
    for e in elegidos:
        k = resultado["por_clase"].setdefault(f"{e['clase']}/{e['accion']}", {"elementos": 0, "bytes": 0})
        k["elementos"] += 1
        k["bytes"] += e["bytes"]
    escribir_atomico(salida / "ultimo_plan.json", json.dumps(plan, ensure_ascii=False, indent=1))
    escribir_atomico(salida / "ultimo_plan.md", informe_md(plan))
    escribir_atomico(salida / "ultimo_periodico.json", json.dumps(
        {**resultado, "elegidos": [{k: e[k] for k in ("ruta", "clase", "accion", "bytes")} for e in elegidos],
         "en_espera_detalle": [{k: e[k] for k in ("ruta", "clase", "accion", "bytes", "espera")} for e in en_espera]},
        ensure_ascii=False, indent=1))
    with open(salida / "periodico.log", "a", encoding="utf-8") as f:
        f.write(json.dumps({k: resultado[k] for k in ("inicio", "modo", "motivo_modo", "plan", "automatico")}
                           | {"liberado_bytes": resultado.get("liberado_bytes", 0)}, ensure_ascii=False) + "\n")
    return resultado


# ---------------------------------------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="orden", required=True)
    for nombre in ("plan", "discos", "aplicar", "periodico", "cerrar-trabajo", "habilitar", "estado"):
        s = sub.add_parser(nombre)
        s.add_argument("--equipo", required=True, choices=["CASA", "OFICINA"])
        s.add_argument("--config", help="JSON con rutas alternativas (sólo SOLO_DATOS_SINTETICOS=1)")
        if nombre in ("plan", "cerrar-trabajo"):
            s.add_argument("--salida", required=True)
            s.add_argument("--md")
        if nombre == "cerrar-trabajo":
            s.add_argument("--carpeta", required=True)
            s.add_argument("--agente", required=True, choices=["Claude Code", "Codex"],
                           help="agente que terminó el trabajo (debe ser el de la reserva)")
        if nombre == "aplicar":
            s.add_argument("--plan", required=True)
            s.add_argument("--confirmo", required=True)
            s.add_argument("--registro", required=True)
            s.add_argument("--limite", type=int, default=100000)
        if nombre == "periodico":
            s.add_argument("--aplicar", action="store_true",
                           help="aplica si el equipo está habilitado y ATLAS_ALMACENAMIENTO_APLICAR=1")
            s.add_argument("--salida", help="carpeta del informe (por defecto %%LOCALAPPDATA%%\\Atlas\\mantenimiento)")
        if nombre == "habilitar":
            s.add_argument("--modo", required=True, choices=["simulacion", "aplicar"])
            s.add_argument("--confirmo", default="")
            s.add_argument("--por", required=True, help="persona que habilita")
    a = ap.parse_args(argv)
    extra = leer_json(Path(a.config)) if a.config else None
    c = contexto(a.equipo, extra)
    if a.orden == "discos":
        print(json.dumps({"conectados": discos_conectados(c), "archivo": disco_archivo(c),
                          "esperado": c["identidad"].get("disco_archivo")}, ensure_ascii=False, indent=1))
        return 0
    if a.orden == "estado":
        print(json.dumps({"habilitacion": habilitacion(c), "pendientes": Diario(c).pendientes(),
                          "bloqueo": leer_json(Path(c["mantenimiento"]) / "bloqueo.json"),
                          "ultimo": {k: v for k, v in (leer_json(Path(c["mantenimiento"]) / "ultimo_periodico.json") or {}).items()
                                     if k not in ("elegidos", "en_espera_detalle")}}, ensure_ascii=False, indent=1))
        return 0
    if a.orden in ("plan", "cerrar-trabajo"):
        plan = construir_plan(c) if a.orden == "plan" else construir_plan_cierre(c, a.carpeta, a.agente)
        Path(a.salida).write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        if a.md:
            Path(a.md).write_text(informe_md(plan), encoding="utf-8")
        print(json.dumps({"huella": plan["huella"], "resumen": plan["resumen"], "recuperable_bytes": plan["recuperable_bytes"],
                          "disco_archivo": bool(plan["disco_archivo"]), "rechazos": plan.get("rechazos"),
                          "segundos": plan["segundos"]}, ensure_ascii=False))
        return 0
    if a.orden == "periodico":
        r = periodico(c, a.aplicar, Path(a.salida) if a.salida else None)
        print(json.dumps({k: v for k, v in r.items() if k not in ("hechos", "omitidos")}
                         | {"hechos": len(r.get("hechos", [])), "omitidos": len(r.get("omitidos", []))}, ensure_ascii=False))
        return 0 if not any(o["motivo"].startswith("error") for o in r.get("omitidos", [])) else 1
    if a.orden == "habilitar":
        print(json.dumps(habilitar(c, a.modo, a.confirmo, a.por), ensure_ascii=False))
        return 0
    if not sintetico() and os.environ.get("ATLAS_ALMACENAMIENTO_APLICAR") != "1":
        print("Ejecución real no habilitada: requiere ATLAS_ALMACENAMIENTO_APLICAR=1 y autorización explícita.", file=sys.stderr)
        return 3
    resultado = aplicar(c, leer_json(Path(a.plan)), a.confirmo, a.limite)
    Path(a.registro).write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in resultado.items()}, ensure_ascii=False))
    return 0 if not any(o["motivo"].startswith("error") for o in resultado["omitidos"]) else 1


if __name__ == "__main__":
    sys.exit(main())
