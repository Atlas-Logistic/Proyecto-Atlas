"""P-023: aislamiento del entorno de pruebas del Motor (sólo arnés).

Un mismo módulo protege al proceso ``pytest`` (vía ``tests/conftest.py``) y a
cada proceso Python hijo (vía el ``sitecustomize`` del venv de pruebas que crea
``scripts/pruebas_aisladas/preparar_entorno.py``). Nada de esto cambia código
de producto: sólo impide que una prueba toque lo real y deja constancia de
cada intento.

Garantías mientras está instalado:

- **Sin acceso** (ni lectura ni escritura) a las carpetas de Google Drive
  (``<letra>:\\Mi unidad``, ``My Drive``), a las raíces de trabajo
  ``<letra>:\\AtlasTrabajo`` ni a los perfiles reales de Atlas
  (``%LOCALAPPDATA%\\Atlas``, ``%APPDATA%\\atlas-viajes-desktop``).
- **Sin escritura** en las carpetas de código instalado que se declaren
  (Motor de producción y su venv, Desktop instalado).
- **Sin red** salvo la de bucle local (127.0.0.0/8, ::1, localhost).
- **Sin instalaciones**: ``pip``/``ensurepip``/``venv``/``uv``/``conda``
  lanzados como proceso se rechazan.
- En los hijos, ``almacenamiento_portable.autodetectar_raiz_drive`` devuelve
  ``None``, igual que lo que ``conftest`` ya hacía dentro de pytest.

Cada bloqueo levanta ``PermissionError("P-023 [...]")``: la prueba falla a la
vista, no se omite. Además se anota en el registro JSONL de la sesión con
``PYTEST_CURRENT_TEST`` (que los hijos heredan), para que la línea base pueda
atribuir el fallo al entorno.

Límite conocido: ``os.stat``/``Path.exists``/``is_dir`` no generan eventos de
auditoría en CPython, así que una comprobación de *existencia* no se puede
interceptar (p. ej. la prueba de la autodetección real). No leen contenido.
"""

from __future__ import annotations

import importlib.abc
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

VARIABLE_CONFIG = "ATLAS_PRUEBAS_AISLAMIENTO"
VARIABLE_HIJO = "ATLAS_PRUEBAS_AISLAMIENTO_HIJO"
VERSION = 1
CARPETA_PUNTEROS = "p023_sesiones"  # en sys.prefix del venv de pruebas, un <pid>.json por sesión

NOMBRES_DRIVE = ("Mi unidad", "My Drive")
NOMBRES_DRIVE_PERFIL = ("Google Drive", "GoogleDrive")
NOMBRE_RAIZ_TRABAJO = "AtlasTrabajo"
LETRAS = "CDEFGHIJKLMNOPQRSTUVWXYZ"

# Credenciales: nunca deben llegar a una prueba ni a sus hijos. Las pruebas
# que necesitan un valor lo fijan ellas mismas (p. ej. "tok" ficticio).
PATRON_CREDENCIAL = re.compile(
    r"(TOKEN|SECRET|SECRETO|PASSWORD|PASSWD|CONTRASENA|CONTRASEÑA|CLAVE|API_?KEY|CREDENCIAL|CREDENTIAL)",
    re.IGNORECASE,
)
PREFIJOS_CREDENCIAL = ("ATLAS_CLOUD_", "CLOUDFLARE_", "WRANGLER_", "CF_")
CREDENCIALES_EXACTAS = frozenset({"GOOGLE_APPLICATION_CREDENTIALS", "AWS_PROFILE", "AZURE_CLIENT_ID"})

# Pip/instaladores: el índice apunta a un puerto cerrado de bucle local y se
# prohíbe usar índice. Es una segunda barrera por si un instalador se lanza por
# un camino que el gancho de auditoría no ve (p. ej. un .bat).
ENTORNO_SIN_INSTALACION = {
    "PIP_NO_INDEX": "1",
    "PIP_INDEX_URL": "http://127.0.0.1:9/p023-sin-indice",
    "PIP_EXTRA_INDEX_URL": "",
    "PIP_FIND_LINKS": "",
    "PIP_DISABLE_PIP_VERSION_CHECK": "1",
    "PIP_NO_INPUT": "1",
    "UV_OFFLINE": "1",
    "UV_NO_INDEX": "1",
    "CONDA_OFFLINE": "true",
}

MODULOS_INSTALADORES = {"pip", "ensurepip", "venv", "virtualenv"}
EJECUTABLES_INSTALADORES = {"pip", "pip3", "uv", "conda", "mamba", "micromamba", "poetry", "pipx", "pdm"}
VERBOS_INSTALACION = {"install", "download", "wheel", "add", "sync", "create", "update", "upgrade"}

EVENTOS_LECTURA_RUTA = {
    "open": 1, "os.listdir": 1, "os.scandir": 1, "os.chdir": 1, "glob.glob": 1,
    "sqlite3.connect": 1, "os.startfile": 1,
}
EVENTOS_DOS_RUTAS = {"shutil.copyfile", "shutil.copytree", "shutil.move", "os.rename", "os.link", "os.symlink",
                     # Windows: desde Python 3.12 shutil.copy2 copia con CopyFile2 y
                     # NO emite "open" ni "shutil.copyfile" (hallado en la línea base
                     # del 16/12: dos pruebas copiaron el dataset real de G:).
                     "_winapi.CopyFile2", "_winapi.CreateJunction"}
EVENTOS_LECTURA_RUTA_WINAPI = {"_winapi.CreateFile": 1}
EVENTOS_ESCRITURA_RUTA = {
    "os.remove", "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.utime", "os.truncate",
    "shutil.rmtree", "os.makedirs",
}
EVENTOS_DESTRUCTIVOS_PADRE = {"os.rename", "os.remove", "os.rmdir", "shutil.rmtree", "shutil.move"}


# --------------------------------------------------------------- utilidades
def normalizar(ruta) -> str | None:
    """Ruta absoluta en minúsculas sin prefijo ``\\\\?\\``; ``None`` si no es ruta."""
    if ruta is None or isinstance(ruta, int):
        return None
    try:
        texto = os.fsdecode(ruta)
    except (TypeError, ValueError):
        return None
    if not texto:
        return None
    if texto.startswith("\\\\?\\UNC\\"):
        texto = "\\\\" + texto[8:]
    elif texto.startswith("\\\\?\\") or texto.startswith("\\\\.\\"):
        texto = texto[4:]
    try:
        texto = os.path.abspath(texto)
    except (OSError, ValueError):
        return None
    return os.path.normcase(os.path.normpath(texto))


def _dentro(ruta: str, raiz: str) -> bool:
    return ruta == raiz or ruta.startswith(raiz.rstrip("\\/") + os.sep)


def es_credencial(nombre: str) -> bool:
    mayus = nombre.upper()
    return (mayus in CREDENCIALES_EXACTAS or mayus.startswith(PREFIJOS_CREDENCIAL)
            or bool(PATRON_CREDENCIAL.search(mayus)))


def retirar_credenciales(entorno: dict | None = None) -> list[str]:
    """Quita del entorno las variables con forma de credencial. Devuelve sus
    nombres (nunca los valores)."""
    entorno = os.environ if entorno is None else entorno
    retiradas = sorted(n for n in list(entorno) if es_credencial(n))
    for nombre in retiradas:
        entorno.pop(nombre, None)
    return retiradas


def detectar_raices_reales(entorno: dict | None = None) -> dict[str, list[str]]:
    """Rutas reales a proteger, calculadas SIN importar ``atlas_core`` y sin
    leer contenido (sólo comprobaciones de existencia)."""
    entorno = os.environ if entorno is None else entorno
    sin_acceso: list[str] = []
    if os.name == "nt":
        for letra in LETRAS:
            base = Path(f"{letra}:/")
            try:
                if not base.exists():
                    continue
            except OSError:
                continue
            for nombre in NOMBRES_DRIVE:
                sin_acceso.append(str(base / nombre))
            sin_acceso.append(str(base / NOMBRE_RAIZ_TRABAJO))
    home = Path(entorno.get("USERPROFILE") or Path.home())
    for nombre in NOMBRES_DRIVE_PERFIL:
        sin_acceso.append(str(home / nombre))
    local = Path(entorno.get("LOCALAPPDATA") or home / "AppData" / "Local")
    roaming = Path(entorno.get("APPDATA") or home / "AppData" / "Roaming")
    sin_acceso += [
        str(local / "Atlas"),
        str(home / "AppData" / "Local" / "Atlas"),
        str(home / ".local" / "Atlas"),
        str(roaming / "atlas-viajes-desktop"),
    ]
    # Lo que el shell traiga configurado como raíz de datos también es real.
    for nombre in ("ATLAS_DATA_DIR", "ATLAS_CATALOGOS_DIR", "ATLAS_RAIZ_MBT"):
        valor = entorno.get(nombre)
        if valor:
            sin_acceso.append(valor)
    sin_escritura = [str(local / "Programs" / "Atlas Viajes")]
    return {"sin_acceso": _unicas(sin_acceso), "sin_escritura": _unicas(sin_escritura)}


def _unicas(rutas) -> list[str]:
    vistas, salida = set(), []
    for ruta in rutas:
        normal = normalizar(ruta)
        if normal and normal not in vistas:
            vistas.add(normal)
            salida.append(normal)
    return salida


def long_paths_habilitado() -> bool | None:
    """``LongPathsEnabled`` de Windows; ``None`` fuera de Windows o ilegible."""
    if os.name != "nt":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem") as clave:
            valor, _ = winreg.QueryValueEx(clave, "LongPathsEnabled")
        return bool(valor)
    except OSError:
        return None


def es_instalacion(argumentos) -> bool:
    """¿El comando lanza un instalador de dependencias?"""
    if argumentos is None:
        return False
    if isinstance(argumentos, (str, bytes, os.PathLike)):
        tokens = os.fsdecode(argumentos).replace('"', " ").split()
    else:
        tokens = []
        for arg in argumentos:
            try:
                tokens.append(os.fsdecode(arg))
            except TypeError:
                tokens.append(str(arg))
    bases = []
    for token in tokens:
        base = os.path.basename(token.strip("'\"")).lower()
        for sufijo in (".exe", ".bat", ".cmd"):
            if base.endswith(sufijo):
                base = base[: -len(sufijo)]
        bases.append(base)
    for i, base in enumerate(bases):
        modulo = None
        if base == "-m" and i + 1 < len(bases):
            modulo = bases[i + 1]
        elif base.startswith("-m") and len(base) > 2 and not base.startswith("--"):
            modulo = base[2:]
        if modulo in MODULOS_INSTALADORES:
            if modulo == "pip":
                return any(b in VERBOS_INSTALACION for b in bases[i + 1:])
            return True
        if base == "ensurepip":
            return True
    if any(b in EJECUTABLES_INSTALADORES for b in bases):
        return any(b in VERBOS_INSTALACION for b in bases)
    return False


def _host_local(host) -> bool:
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    host = str(host).strip().lower().strip("[]")
    return (host in ("", "localhost", "::1", "0.0.0.0", "::")
            or host.startswith("127.") or host.endswith(".localhost")
            or host.startswith("::ffff:127."))


# ------------------------------------------------------------------ guardia
class Guardia:
    def __init__(self, config: dict):
        self.sin_acceso = tuple(r for r in (normalizar(x) for x in config.get("sin_acceso", [])) if r)
        self.sin_escritura = tuple(r for r in (normalizar(x) for x in config.get("sin_escritura", [])) if r)
        self.registro = config.get("registro") or None
        self.red_local = bool(config.get("red_local_solamente", True))
        self.sin_instalar = bool(config.get("bloquear_instalaciones", True))
        self._local = threading.local()

    # El gancho NO puede retirarse (sys.addaudithook): todo lo que haga debe
    # ser barato y no recursivo.
    def __call__(self, evento: str, args) -> None:
        if getattr(self._local, "activo", False):
            return
        try:
            self._local.activo = True
            self._revisar(evento, args)
        finally:
            self._local.activo = False

    def _revisar(self, evento: str, args) -> None:
        if evento in EVENTOS_LECTURA_RUTA:
            ruta = args[0] if args else None
            escritura = evento == "open" and _es_escritura(args)
            self._ruta(evento, ruta, escritura=escritura)
        elif evento in EVENTOS_LECTURA_RUTA_WINAPI:
            # (file_name, desired_access, share_mode, creation_disposition, flags)
            acceso = args[1] if len(args) > 1 and isinstance(args[1], int) else 0
            self._ruta(evento, args[0] if args else None, escritura=bool(acceso & 0x40000000))  # GENERIC_WRITE
        elif evento in EVENTOS_DOS_RUTAS:
            for i, ruta in enumerate(args[:2]):
                self._ruta(evento, ruta, escritura=(i == 1 or evento in EVENTOS_DESTRUCTIVOS_PADRE),
                           destructivo=evento in EVENTOS_DESTRUCTIVOS_PADRE)
        elif evento in EVENTOS_ESCRITURA_RUTA:
            self._ruta(evento, args[0] if args else None, escritura=True,
                       destructivo=evento in EVENTOS_DESTRUCTIVOS_PADRE)
        elif self.red_local and evento in ("socket.connect", "socket.sendto"):
            direccion = args[1] if len(args) > 1 else None
            host = direccion[0] if isinstance(direccion, tuple) and direccion else direccion
            if isinstance(host, (str, bytes)) and not _host_local(host):
                self._bloquear("RED", evento, f"{host}")
        elif self.red_local and evento in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyname_ex",
                                           "socket.gethostbyaddr"):
            host = args[0] if args else None
            if not _host_local(host):
                self._bloquear("RED", evento, f"{host}")
        elif self.sin_instalar and evento == "subprocess.Popen":
            ejecutable, argumentos = (args + (None, None))[:2]
            if es_instalacion(argumentos) or (argumentos is None and es_instalacion(ejecutable)):
                self._bloquear("INSTALACION", evento, _resumen(argumentos or ejecutable))
        elif self.sin_instalar and evento in ("os.system", "os.spawn", "os.exec", "os.posix_spawn"):
            comando = args[0] if evento == "os.system" else (args[2] if evento == "os.spawn" else args[1])
            if es_instalacion(comando):
                self._bloquear("INSTALACION", evento, _resumen(comando))

    def _ruta(self, evento, ruta, *, escritura: bool, destructivo: bool = False) -> None:
        normal = normalizar(ruta)
        if normal is None:
            return
        for raiz in self.sin_acceso:
            if _dentro(normal, raiz) or (destructivo and _dentro(raiz, normal)):
                self._bloquear("ARCHIVO", evento, normal)
        if escritura:
            for raiz in self.sin_escritura:
                if _dentro(normal, raiz) or (destructivo and _dentro(raiz, normal)):
                    self._bloquear("ESCRITURA", evento, normal)

    def _bloquear(self, tipo: str, evento: str, detalle: str) -> None:
        self._anotar(tipo, evento, detalle)
        raise PermissionError(f"P-023 [{tipo}] bloqueado por el arnés de pruebas ({evento}): {detalle}")

    def _anotar(self, tipo, evento, detalle) -> None:
        if not self.registro:
            return
        linea = json.dumps({
            "t": round(time.time(), 3), "pid": os.getpid(), "tipo": tipo, "evento": evento,
            "detalle": str(detalle)[:400], "prueba": os.environ.get("PYTEST_CURRENT_TEST", ""),
            "hijo": bool(os.environ.get(VARIABLE_HIJO)),
        }, ensure_ascii=False)
        try:
            with open(self.registro, "a", encoding="utf-8") as archivo:
                archivo.write(linea + "\n")
        except OSError:
            pass


def _es_escritura(args) -> bool:
    _, modo, flags = (tuple(args) + (None, None, None))[:3]
    if isinstance(modo, str) and any(c in modo for c in "wax+"):
        return True
    if isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
        return True
    return False


def _resumen(argumentos) -> str:
    if isinstance(argumentos, (list, tuple)):
        return " ".join(os.fsdecode(a) if isinstance(a, (str, bytes, os.PathLike)) else str(a) for a in argumentos)[:300]
    return str(argumentos)[:300]


# ----------------------------------------------- autodetección en los hijos
class NeutralizadorAutodetect(importlib.abc.MetaPathFinder):
    """Al cargar ``atlas_core.almacenamiento_portable`` en un hijo, deja
    ``autodetectar_raiz_drive`` devolviendo ``None`` (la original queda en
    ``_autodetectar_raiz_drive_real``). Es lo mismo que ``conftest`` hace con
    ``monkeypatch`` dentro de pytest; sin esto, un hijo sin ``ATLAS_DATA_DIR``
    resuelve ``G:\\Mi unidad\\Atlas`` y choca con la puerta de identidad real."""

    MODULO = "atlas_core.almacenamiento_portable"

    def find_spec(self, fullname, path, target=None):
        if fullname != self.MODULO:
            return None
        for buscador in sys.meta_path:
            if buscador is self or not hasattr(buscador, "find_spec"):
                continue
            spec = buscador.find_spec(fullname, path, target)
            if spec is not None and spec.loader is not None:
                break
        else:
            return None
        ejecutar = spec.loader.exec_module

        def exec_module(modulo):
            ejecutar(modulo)
            neutralizar(modulo)

        spec.loader.exec_module = exec_module
        return spec


def neutralizar(modulo) -> None:
    real = getattr(modulo, "autodetectar_raiz_drive", None)
    if real is None or getattr(real, "_p023_neutral", False):
        return

    def autodetectar_raiz_drive():
        return None

    autodetectar_raiz_drive._p023_neutral = True
    modulo._autodetectar_raiz_drive_real = real
    modulo.autodetectar_raiz_drive = autodetectar_raiz_drive


# --------------------------------------------------------------- instalación
_instalada: Guardia | None = None


def instalar(config: dict, *, hijo: bool) -> Guardia:
    """Instala la guardia una sola vez por proceso (los ganchos de auditoría
    no se pueden quitar)."""
    global _instalada
    if _instalada is not None:
        return _instalada
    guardia = Guardia(config)
    sys.addaudithook(guardia)
    if hijo:
        os.environ[VARIABLE_HIJO] = "1"
        sys.dont_write_bytecode = True
        if config.get("neutralizar_autodetect", True):
            if NeutralizadorAutodetect.MODULO in sys.modules:
                neutralizar(sys.modules[NeutralizadorAutodetect.MODULO])
            else:
                sys.meta_path.insert(0, NeutralizadorAutodetect())
    _instalada = guardia
    return guardia


def instalada() -> Guardia | None:
    return _instalada


def instalar_desde_entorno() -> Guardia | None:
    """Usado por el ``sitecustomize`` del venv de pruebas. Si la variable
    existe pero la configuración no se puede aplicar, el hijo NO sigue sin
    protección: termina con código 70."""
    ruta = os.environ.get(VARIABLE_CONFIG)
    if not ruta:
        return None
    try:
        config = json.loads(Path(ruta).read_text(encoding="utf-8"))
        if config.get("version") != VERSION:
            raise ValueError(f"versión de configuración {config.get('version')!r} != {VERSION}")
        return instalar(config, hijo=True)
    except Exception as error:  # noqa: BLE001 - falla cerrado
        print(f"P-023: no se pudo aislar el proceso hijo ({type(error).__name__}: {error})",
              file=sys.stderr, flush=True)
        os._exit(70)  # SystemExit dentro de sitecustomize saldría con 1


def proceso_vivo(pid) -> bool:
    """¿Sigue corriendo el proceso ``pid``? (sin tocar rutas protegidas)."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        codigo = ctypes.c_ulong()
        return bool(k32.GetExitCodeProcess(h, ctypes.byref(codigo))) and codigo.value == 259  # STILL_ACTIVE
    finally:
        k32.CloseHandle(h)
