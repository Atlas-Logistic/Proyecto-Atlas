"""Fixtures compartidas -- INFRAESTRUCTURA S2.1.

Aísla la suite de pruebas del entorno portable real (``ATLAS_DATA_DIR`` y
la autodetección de Google Drive) para que ningún test pueda escribir
accidentalmente en el Drive real de quien ejecuta `pytest`, sin importar
qué tenga configurado su PC.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import pytest

def _cargar_aislamiento():
    """P-023. Junto a este conftest o, si se copió solo (p. ej.
    test_aislamiento_perfil_atlas), en ``<entrada de sys.path>/tests``."""
    import importlib.util
    candidatos = [Path(__file__).resolve().parent]
    candidatos += [Path(p) / "tests" for p in sys.path if p]
    for carpeta in candidatos:
        ruta = carpeta / "aislamiento_entorno.py"
        if ruta.is_file():
            if "aislamiento_entorno" in sys.modules:
                return sys.modules["aislamiento_entorno"]
            spec = importlib.util.spec_from_file_location("aislamiento_entorno", ruta)
            modulo = importlib.util.module_from_spec(spec)
            sys.modules["aislamiento_entorno"] = modulo
            spec.loader.exec_module(modulo)
            return modulo
    raise ImportError("P-023: no se encuentra tests/aislamiento_entorno.py")


aislamiento = _cargar_aislamiento()


@pytest.fixture(autouse=True)
def _aislar_almacenamiento_portable(monkeypatch):
    """Nunca dejar que un test real toque ATLAS_DATA_DIR ni Drive real.

    - Elimina ATLAS_DATA_DIR del entorno para cada test (algunos tests
      lo definen explícitamente vía `monkeypatch.setenv`, lo cual sigue
      funcionando porque `monkeypatch` restaura el valor original al
      final del test, no lo que este fixture hizo).
    - Reemplaza `autodetectar_raiz_drive` por una versión que siempre
      devuelve `None`, salvo que un test la reemplace explícitamente
      (p. ej. para probar la propia autodetección con un `tmp_path`).
    """
    monkeypatch.delenv("ATLAS_DATA_DIR", raising=False)
    # desktop_operacion._ejecutar fija ATLAS_CATALOGOS_DIR en os.environ (es su
    # contrato en un proceso real); en la suite se filtraba a las pruebas
    # siguientes según el orden (test_procesamiento_masivo::test_cli_*).
    monkeypatch.delenv("ATLAS_CATALOGOS_DIR", raising=False)
    # Sin token Cloud ningún test puede tomar el lease real de escritor
    # (lo usa el PULL de producción en este mismo PC).
    monkeypatch.delenv("ATLAS_CLOUD_MOTOR_TOKEN", raising=False)
    monkeypatch.setattr(
        "atlas_core.almacenamiento_portable.autodetectar_raiz_drive",
        lambda: None,
    )


# Perfil separado antes de importar/coleccionar tests, ademas de uno por test.
# Los hijos Python heredan estas rutas aunque no carguen fixtures de pytest.
def _entorno_perfil(raiz):
    home = Path(raiz) / "usuario"
    local = home / "AppData" / "Local"
    roaming = home / "AppData" / "Roaming"
    local.mkdir(parents=True, exist_ok=True)
    roaming.mkdir(parents=True, exist_ok=True)
    return {
        "LOCALAPPDATA": str(local),
        "APPDATA": str(roaming),
        "USERPROFILE": str(home),
        "HOME": str(home),
        "HOMEDRIVE": home.drive,
        "HOMEPATH": str(home)[len(home.drive):],
        "ATLAS_CACHE_DIR": str(local / "Atlas" / "cache"),
        "ATLAS_DIAGNOSTICO_DIR": str(local / "Atlas" / "diagnostico"),
        "ATLAS_OPERACION_CONFIG": str(local / "Atlas" / "desktop_operacion.json"),
        "ATLAS_PADDLE_RUNTIME": str(local / "Atlas" / "runtime" / "paddleocr"),
        "ATLAS_PULL_LOG_DIR": str(local / "Atlas" / "logs" / "pull_ciclos"),
    }


def _guardia_escrituras_atlas(raices):
    """Defensa de tests ante rutas absolutas/overrides mal configurados.

    Protege el Atlas real y las operaciones sobre sus padres (rename/rmtree).
    No cambia funciones productivas, permisos, autorizacion ni exclusividad.
    """
    protegidas = tuple(Path(r).resolve() for r in raices)

    def auditar(evento, args):
        if evento == "open":
            ruta, modo, flags = args
            if not ((modo and any(c in modo for c in "wax+")) or
                    (flags and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))):
                return
            destinos = [ruta]
        elif evento in {"os.rename", "os.link", "os.symlink"}:
            destinos = args[:2]
        elif evento in {"os.remove", "os.rmdir", "os.mkdir", "os.chmod", "os.chown",
                        "os.utime", "os.truncate", "shutil.rmtree"}:
            destinos = args[:1]
        else:
            return
        for ruta in destinos:
            if isinstance(ruta, int) or ruta is None:
                continue
            real = Path(os.fsdecode(ruta)).resolve()
            if any(real.is_relative_to(p) or p.is_relative_to(real) for p in protegidas):
                raise PermissionError("Pytest: configuracion real de Atlas protegida: " + str(real))

    return auditar


def _raiz_temporal_corta(long_paths) -> Path:
    """Carpeta de la corrida. Con ``LongPathsEnabled=0`` se usa una raíz corta
    (P-023): el temporal por defecto de pytest más el perfil aislado más
    ``cache\\lotes_b1\\…\\respaldos\\…`` superaba los 260 caracteres
    (``WinError 3``) aunque en producción la misma ruta mide ~190."""
    elegida = os.environ.get("ATLAS_PRUEBAS_RAIZ_TEMPORAL")
    if elegida:
        return Path(elegida)
    if os.name == "nt" and long_paths is not True:
        return Path(os.environ.get("SystemDrive", "C:") + os.sep) / "t" / "apt"
    return Path(tempfile.gettempdir()) / "atlas-pytest"


MARCA_CORRIDA = "corrida_p023.json"
CORRIDAS_CONSERVADAS = 3


def _podar_corridas(base: Path, actual: Path) -> None:
    """Sólo carpetas creadas por este arnés (con su marca); conserva las
    últimas ``CORRIDAS_CONSERVADAS``. Nunca falla la sesión."""
    try:
        corridas = sorted((c for c in base.iterdir() if c.is_dir() and c != actual and (c / MARCA_CORRIDA).is_file()),
                          key=lambda c: c.name)
    except OSError:
        return
    for vieja in corridas[: max(0, len(corridas) - (CORRIDAS_CONSERVADAS - 1))]:
        # Nunca la carpeta de una sesión que sigue corriendo (otra pytest
        # concurrente): borrarla le quitaría su raíz, perfil y configuración.
        try:
            pid = json.loads((vieja / MARCA_CORRIDA).read_text(encoding="utf-8")).get("pid")
        except (OSError, ValueError):
            pid = None
        if aislamiento.proceso_vivo(pid):
            continue
        shutil.rmtree(vieja, ignore_errors=True)


def _lista_entorno(nombre: str) -> list[str]:
    return [p for p in os.environ.get(nombre, "").split(os.pathsep) if p.strip()]


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    # Capturar las rutas REALES antes de sustituir cualquier variable.
    home_real = Path.home()
    local_real = Path(os.environ.get("LOCALAPPDATA") or home_real / "AppData" / "Local")
    guardia = _guardia_escrituras_atlas({local_real / "Atlas",
                                               home_real / "AppData" / "Local" / "Atlas",
                                               home_real / ".local" / "Atlas"})
    sys.addaudithook(guardia)

    # --- P-023: sesión aislada (ver tests/aislamiento_entorno.py) ---------
    raices = aislamiento.detectar_raices_reales()
    raices["sin_escritura"] += aislamiento._unicas(_lista_entorno("ATLAS_PRUEBAS_SIN_ESCRITURA"))
    raices["sin_acceso"] += aislamiento._unicas(_lista_entorno("ATLAS_PRUEBAS_SIN_ACCESO"))
    long_paths = aislamiento.long_paths_habilitado()
    base = _raiz_temporal_corta(long_paths)
    corrida = base / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
    corrida.mkdir(parents=True, exist_ok=True)
    (corrida / MARCA_CORRIDA).write_text(json.dumps({"pid": os.getpid(), "inicio": time.time()}), encoding="utf-8")
    _podar_corridas(base, corrida)
    basetemp_forzado = False
    if config.option.basetemp is None and os.name == "nt" and long_paths is not True:
        config.option.basetemp = str(corrida / "bt")
        basetemp_forzado = True

    anteriores: dict[str, str | None] = {}

    def fijar(clave, valor):
        anteriores.setdefault(clave, os.environ.get(clave))
        os.environ[clave] = valor

    # Sólo los nombres: los valores no se conservan ni se restauran.
    retiradas = aislamiento.retirar_credenciales(os.environ)
    for clave, valor in aislamiento.ENTORNO_SIN_INSTALACION.items():
        fijar(clave, valor)
    perfil = corrida / "perfil"
    for clave, valor in _entorno_perfil(perfil).items():
        fijar(clave, valor)
    # Raíz de sesión vacía: al recolectar, `import atlas_core` pasa por la
    # puerta de identidad, que sin esto resolvía G:\Mi unidad\Atlas (registro
    # real con exigir_identidad) y cortaba la recolección con SystemExit 77.
    # Cada prueba sigue sin ATLAS_DATA_DIR (_aislar_almacenamiento_portable).
    raiz_sesion = corrida / "raiz_sesion"
    raiz_sesion.mkdir(exist_ok=True)
    fijar("ATLAS_DATA_DIR", str(raiz_sesion))
    registro = os.environ.get("ATLAS_PRUEBAS_REGISTRO") or str(corrida / "bloqueos.jsonl")
    Path(registro).parent.mkdir(parents=True, exist_ok=True)
    config_aislamiento = {
        "version": aislamiento.VERSION,
        "modulo": str(Path(aislamiento.__file__).resolve()),
        "sin_acceso": raices["sin_acceso"],
        "sin_escritura": raices["sin_escritura"],
        "registro": registro,
        "red_local_solamente": True,
        "bloquear_instalaciones": True,
        "neutralizar_autodetect": True,
    }
    ruta_config = corrida / "aislamiento.json"
    ruta_config.write_text(json.dumps(config_aislamiento, ensure_ascii=False, indent=1), encoding="utf-8")
    fijar(aislamiento.VARIABLE_CONFIG, str(ruta_config))
    # Hijos lanzados con un entorno propio (sin heredar os.environ): el
    # sitecustomize del venv de pruebas usa como respaldo el puntero de la
    # sesión, uno por pid, y sólo el de un proceso ANCESTRO del hijo. Así dos
    # sesiones concurrentes no se pisan ni un proceso ajeno adopta una sesión.
    # Una sesión pytest que corre ella misma como hijo aislado (pruebas que
    # lanzan otro pytest) no escribe puntero: sus hijos ya heredan la variable
    # o, si no, encuentran el de la sesión exterior, que también es ancestro.
    sitio = sys.modules.get("sitecustomize")
    venv_pruebas = bool(getattr(sitio, "P023_VENV_PRUEBAS", False))
    anidada = bool(anteriores.get(aislamiento.VARIABLE_HIJO) or os.environ.get(aislamiento.VARIABLE_HIJO))
    puntero = (Path(sys.prefix) / aislamiento.CARPETA_PUNTEROS / f"{os.getpid()}.json"
               if venv_pruebas and not anidada else None)
    if puntero is not None:
        puntero.parent.mkdir(exist_ok=True)
        puntero.write_text(json.dumps({"config": str(ruta_config), "pid": os.getpid()}), encoding="utf-8")
    aislamiento.instalar(config_aislamiento, hijo=False)
    # La puerta de empresa/identidad de `atlas_core` corre UNA vez por proceso,
    # al primer import. Se fuerza aquí, con la raíz de sesión vacía: si el
    # primer import ocurriera dentro de una prueba (sin ATLAS_DATA_DIR), la
    # autodetección real apuntaría a G: y la guardia lo rechazaría. La función
    # real de autodetección queda intacta para las pruebas que la ejercitan.
    error_import = None
    try:
        import atlas_core  # noqa: F401
    except BaseException as error:  # noqa: BLE001 - se informa en la cabecera
        error_import = f"{type(error).__name__}: {error}"
    config._atlas_perfil_aislado = (perfil, anteriores)
    config._p023 = {
        "corrida": corrida, "registro": registro, "long_paths": long_paths, "basetemp_forzado": basetemp_forzado,
        "credenciales_retiradas": sorted(retiradas), "venv_pruebas": venv_pruebas, "puntero": puntero,
        "sin_acceso": len(raices["sin_acceso"]), "sin_escritura": len(raices["sin_escritura"]),
        "error_import": error_import,
    }


def pytest_report_header(config):
    info = getattr(config, "_p023", None)
    if not info:
        return None
    lineas = [
        f"P-023 aislamiento: corrida {info['corrida']} · registro {info['registro']}",
        f"P-023 rutas protegidas: {info['sin_acceso']} sin acceso, {info['sin_escritura']} sin escritura · "
        f"red sólo local · instalaciones bloqueadas · credenciales retiradas: "
        f"{', '.join(info['credenciales_retiradas']) or 'ninguna'}",
        f"P-023 LongPathsEnabled={info['long_paths']} · basetemp corto forzado: {info['basetemp_forzado']} "
        f"({config.option.basetemp})",
    ]
    if info.get("error_import"):
        lineas.append(f"P-023 ATENCIÓN: import inicial de atlas_core falló: {info['error_import']}")
    if info["venv_pruebas"]:
        lineas.append("P-023 procesos hijo: aislados (venv de pruebas con sitecustomize)")
    else:
        lineas.append("P-023 ATENCIÓN: procesos hijo SIN aislar (no se usa el venv de pruebas); "
                      "ver scripts/pruebas_aisladas/README.md")
    return lineas


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    info = getattr(config, "_p023", None)
    if not info:
        return
    conteo: dict[str, int] = {}
    try:
        with open(info["registro"], encoding="utf-8") as archivo:
            for linea in archivo:
                try:
                    tipo = json.loads(linea).get("tipo", "?")
                except ValueError:
                    continue
                conteo[tipo] = conteo.get(tipo, 0) + 1
    except OSError:
        pass
    resumen = ", ".join(f"{k} {v}" for k, v in sorted(conteo.items())) or "ninguno"
    terminalreporter.write_line(f"P-023 accesos bloqueados por el arnés: {resumen} ({info['registro']})")


def pytest_unconfigure(config):
    perfil = getattr(config, "_atlas_perfil_aislado", None)
    if perfil is None:
        return
    carpeta, _anteriores = perfil
    info = getattr(config, "_p023", {}) or {}
    shutil.rmtree(carpeta, ignore_errors=True)
    puntero = info.get("puntero")
    if puntero is not None:
        try:
            Path(puntero).unlink()
        except OSError:
            pass
    # P-023: el entorno aislado NO se restaura. Restaurarlo devolvía el perfil
    # real (y el token Cloud) a os.environ antes de que corrieran finalizadores
    # y recolección de basura del cierre: en la línea base del 16/12 uno leyó
    # %LOCALAPPDATA%\Atlas\desktop_operacion.json real después de la última
    # prueba. El proceso termina igual; los ganchos siguen protegiendo.


@pytest.fixture(autouse=True)
def _aislar_perfil_atlas(tmp_path_factory, monkeypatch):
    # LOCALAPPDATA y home cubren consumidores que ignoran overrides de Atlas,
    # y continuan aislados si el test elimina esos overrides para probar fallbacks.
    for clave, valor in _entorno_perfil(tmp_path_factory.mktemp("perfil_atlas")).items():
        monkeypatch.setenv(clave, valor)
