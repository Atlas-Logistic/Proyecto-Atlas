"""Mantenimiento de almacenamiento de Atlas (CASA / OFICINA).

Solo biblioteca estándar: no importa ``atlas_core`` (la puerta de identidad del
Motor no interviene) y puede correr en cualquier equipo con Python 3.10+.

    python -I mantenimiento_almacenamiento.py plan    --equipo CASA --salida plan.json [--md plan.md]
    python -I mantenimiento_almacenamiento.py discos  --equipo CASA
    python -I mantenimiento_almacenamiento.py aplicar --equipo CASA --plan plan.json --confirmo RETIRAR-<huella>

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

VERSION = 1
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


def medir(ruta: Path) -> dict:
    """Tamaño, archivos y modificación más reciente sin seguir junctions/symlinks."""
    total = archivos = 0
    reciente = 0.0
    reparse: list[str] = []
    if es_reparse(ruta):
        return {"bytes": 0, "archivos": 0, "reciente": 0.0, "reparse": [str(ruta)]}
    if ruta.is_file():
        st = ruta.stat()
        return {"bytes": st.st_size, "archivos": 1, "reciente": st.st_mtime, "reparse": []}
    pila = [largo(ruta)]
    while pila:
        actual = pila.pop()
        try:
            entradas = list(os.scandir(actual))
        except OSError:
            continue
        for e in entradas:
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            if getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or e.is_symlink():
                reparse.append(corto(e.path))
                continue
            if e.is_dir(follow_symlinks=False):
                pila.append(Path(e.path))
            else:
                total += st.st_size
                archivos += 1
                reciente = max(reciente, st.st_mtime)
    return {"bytes": total, "archivos": archivos, "reciente": reciente, "reparse": reparse}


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
        "discos_simulados": [],
        "ahora": time.time(),
    }
    if config_extra:
        if not sintetico():
            raise SystemExit("--config sólo se admite con SOLO_DATOS_SINTETICOS=1")
        c.update(config_extra)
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

    def agente(e: str) -> str:
        m = re.match(r"\d{2}/\d{2}/\d{4}[^:]*?\b(Claude Code|Codex)\b", e)
        return m.group(1) if m else ""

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
            ultima[nombre] = {"indice": i, "tipo": tipo, "liberada": tipo != "abre", "extracto": e.strip()[:160]}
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
                                                                          "asar_recuperacion", "python_recuperacion")]
        res.append({"archivo": str(f), "estado": d.get("estado"), "instalada_en": d.get("instalada_en") or "",
                    "mtime": f.stat().st_mtime, "rutas": rutas})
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
        if h.is_file():
            sueltos.append(h)
            continue
        clave = norm(h)
        if clave in wts:
            agregar_worktree(pl, h, wts[clave], cache_remoto, estado)
            continue
        if any(k.startswith(clave + os.sep) for k in wts):
            if nivel < 3:
                clasificar(pl, raiz_prueba, h, wts, cache_remoto, conocidos, cache, edad, estado, nivel + 1)
            else:
                pl.agregar(h, "ENTORNO_PRUEBA", CONSERVAR, "contiene un repositorio git anidado demasiado profundo")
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
    for base in map(Path, c["temporales"]):
        if not base.is_dir():
            continue
        es_temp_sistema = norm(base) == norm(c["temp_sistema"])
        for h in sorted(base.iterdir()):
            if es_reparse(h) or any(dentro(h, x) for x in c["temporales_excluir"]):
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
        vigente = max(ks, key=lambda k: (k["instalada_en"], k["mtime"]))
        for k in ks:
            if k is vigente or k["estado"] not in ("INSTALADA", "RECUPERADA", "ABORTADA_SIN_CAMBIOS"):
                for r in k["rutas"]:
                    protegidas.add(norm(Path(r).parent if Path(r).suffix else r))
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
    conocidos: dict[str, str] = {}
    # Lo que se conserva y ya contiene paquetes: distribución, instalación vigente.
    conocidos.update(hashes_distribucion(c, cache))
    vigente = Path(c["desktop_resources"]) / "app.asar"
    if vigente.is_file():
        conocidos[sha256_archivo(vigente, cache)] = str(vigente)
    wts = worktrees(c)
    plan_instalacion(pl, conocidos, cache)
    plan_pruebas(pl, wts, procesos, conocidos, cache)
    plan_temporales(pl, procesos)
    plan_caches(pl)
    plan_respaldos_operacionales(pl)
    plan_informativo(pl, disco)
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
        "version": VERSION, "equipo": c["equipo"], "escritor": c["escritor_local"],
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


# ---------------------------------------------------------------------------------------------- informe
def gb(n):
    return f"{n / 2**30:,.2f} GB".replace(",", "X").replace(".", ",").replace("X", ".")


def informe_md(plan: dict) -> str:
    l = [f"# Plan de mantenimiento de almacenamiento — {plan['equipo']} — {plan['generado']}", "",
         f"SIMULACIÓN. Huella `{plan['huella']}`. No se eliminó ni trasladó nada.", ""]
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
        for x in ds:
            os.rmdir(Path(d) / x)
    os.rmdir(ruta)


def archivar(e: dict, disco: dict, plan: dict, registro: list) -> Path:
    origen = largo(e["ruta"])
    relativa = re.sub(r"[:\\/]+", "__", corto(str(origen))).strip("_")
    destino = largo(Path(disco["raiz"]) / "Atlas-archivo" / plan["equipo"] / plan["generado"][:10] / f"{relativa}.zip")
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        raise RuntimeError(f"el archivo de destino ya existe: {destino}")
    solo = set(e.get("solo_archivos") or [])
    miembros, omitidos = {}, []
    temporal = destino.with_suffix(".zip.parcial")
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
    destino.with_suffix(".json").write_text(json.dumps(manifiesto, ensure_ascii=False, indent=1), encoding="utf-8")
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
    nuevo = construir_plan(c)  # recalcula protecciones: reservas, procesos, git, discos
    actuales = {e["id"]: e for e in nuevo["elementos"]}
    disco = nuevo["disco_archivo"]
    registro, hechos, omitidos = [], [], []
    for e in plan_guardado["elementos"]:
        if e["accion"] not in EJECUTABLES:
            continue
        if len(hechos) >= limite:
            omitidos.append({"ruta": e["ruta"], "motivo": "límite de elementos"})
            continue
        a = actuales.get(e["id"])
        if not a or a["accion"] != e["accion"]:
            omitidos.append({"ruta": e["ruta"], "motivo": "cambió de acción o ya no existe al revalidar"})
            continue
        if a["bytes"] > e["bytes"] * 1.05 + 2**20 or a["reciente"] > e["reciente"] + 1:
            omitidos.append({"ruta": e["ruta"], "motivo": "modificado desde el plan"})
            continue
        veto = candidata_segura(c, e["ruta"])
        if veto:
            omitidos.append({"ruta": e["ruta"], "motivo": veto})
            continue
        ruta = Path(e["ruta"])
        try:
            if e["accion"] == RETIRAR_WORKTREE:
                retirar_reparse(ruta, registro)
                cod, out = git(e["repo"], "worktree", "remove", "--force", str(ruta), timeout=600)
                if cod:
                    raise RuntimeError(f"git worktree remove falló: {out.strip()[:200]}")
                registro.append(f"worktree retirado con git: {ruta}")
            elif e["accion"] == ELIMINAR and e["clase"] == "WORKTREE":  # registro huérfano
                git(e["repo"], "worktree", "prune")
            elif e["accion"] == ARCHIVAR:
                if not disco:
                    omitidos.append({"ruta": e["ruta"], "motivo": "disco de archivo no conectado"})
                    continue
                archivar(e, disco, plan_guardado, registro)
                if e["clase"] == "WORKTREE":
                    retirar_reparse(ruta, registro)
                    cod, out = git(e["repo"], "worktree", "remove", "--force", str(ruta), timeout=600)
                    if cod:
                        raise RuntimeError(f"git worktree remove falló: {out.strip()[:200]}")
                elif e["clase"] == "CLON_GIT":
                    borrar_arbol(ruta, registro)
                elif e.get("solo_archivos"):
                    for s in e["solo_archivos"]:
                        borrar_arbol(ruta / s, registro)
                else:
                    borrar_arbol(ruta, registro)
            else:
                borrar_arbol(ruta, registro)
            hechos.append({"ruta": e["ruta"], "accion": e["accion"], "bytes": e["bytes"]})
        except Exception as error:  # noqa: BLE001 - se registra y se sigue con el resto
            omitidos.append({"ruta": e["ruta"], "motivo": f"error: {error}"})
    for repo in c["repos"]:
        if Path(repo).exists():
            git(repo, "worktree", "prune")
    return {"plan": plan_guardado["huella"], "hechos": hechos, "omitidos": omitidos, "registro": registro,
            "liberado_bytes": sum(h["bytes"] for h in hechos)}


# ---------------------------------------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="orden", required=True)
    for nombre in ("plan", "discos", "aplicar"):
        s = sub.add_parser(nombre)
        s.add_argument("--equipo", required=True, choices=["CASA", "OFICINA"])
        s.add_argument("--config", help="JSON con rutas alternativas (sólo SOLO_DATOS_SINTETICOS=1)")
        if nombre == "plan":
            s.add_argument("--salida", required=True)
            s.add_argument("--md")
        if nombre == "aplicar":
            s.add_argument("--plan", required=True)
            s.add_argument("--confirmo", required=True)
            s.add_argument("--registro", required=True)
            s.add_argument("--limite", type=int, default=100000)
    a = ap.parse_args(argv)
    extra = leer_json(Path(a.config)) if a.config else None
    c = contexto(a.equipo, extra)
    if a.orden == "discos":
        print(json.dumps({"conectados": discos_conectados(c), "archivo": disco_archivo(c),
                          "esperado": c["identidad"].get("disco_archivo")}, ensure_ascii=False, indent=1))
        return 0
    if a.orden == "plan":
        plan = construir_plan(c)
        Path(a.salida).write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        if a.md:
            Path(a.md).write_text(informe_md(plan), encoding="utf-8")
        print(json.dumps({"huella": plan["huella"], "resumen": plan["resumen"], "recuperable_bytes": plan["recuperable_bytes"],
                          "disco_archivo": bool(plan["disco_archivo"]), "segundos": plan["segundos"]}, ensure_ascii=False))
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
