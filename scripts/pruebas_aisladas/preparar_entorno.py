"""P-023 · Prepara el venv de pruebas aislado del Motor.

Crea con ``python -m venv --without-pip`` un venv vacío (NO instala nada ni
descarga nada) cuyo ``sitecustomize``:

1. agrega en sólo lectura el ``site-packages`` de un venv existente (el que ya
   tiene las dependencias del Motor), con ``site.addsitedir``;
2. desactiva la escritura de bytecode (no deja ``__pycache__`` en el venv de
   origen);
3. si la variable ``ATLAS_PRUEBAS_AISLAMIENTO`` (o el puntero de una sesión ancestro
   pytest activa) existe, instala la guardia de ``tests/aislamiento_entorno.py``
   en ese proceso. Si no puede instalarla, el proceso termina con código 70.

``sitecustomize`` se carga incluso con ``python -I`` (a diferencia de
PYTHONPATH), así que también cubre a los hijos que las pruebas lanzan aislados.

Uso::

    py -3.12 scripts/pruebas_aisladas/preparar_entorno.py --destino <venv-pruebas> \
        --venv-origen C:\\Atlas\\Proyecto-Atlas\\.venv

Idempotente: si el destino ya existe con el mismo origen y la misma plantilla,
no hace nada (``--rehacer`` lo vuelve a generar).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PLANTILLA = '''\
# Generado por scripts/pruebas_aisladas/preparar_entorno.py (P-023). No editar.
# Venv EXCLUSIVO de pruebas del Motor: no usar para operar Atlas.
import json as _json
import os as _os
import site as _site
import sys as _sys

P023_VENV_PRUEBAS = True
P023_ORIGEN = {origen!r}

_sys.dont_write_bytecode = True
for _ruta in P023_ORIGEN:
    _site.addsitedir(_ruta)


def _p023_vivo(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if _os.name != "nt":
        try:
            _os.kill(pid, 0)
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


def _p023_ancestros():
    """pids de los procesos ancestros (padre, abuelo, ...), sin el propio."""
    if _os.name != "nt":
        pid, vistos = _os.getppid(), []
        while pid > 1 and pid not in vistos and len(vistos) < 64:
            vistos.append(pid)
            try:
                with open("/proc/%d/stat" % pid) as _f:
                    pid = int(_f.read().rsplit(")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                break
        return vistos
    import ctypes
    from ctypes import wintypes as _w

    class _PE(ctypes.Structure):
        _fields_ = [("dwSize", _w.DWORD), ("cntUsage", _w.DWORD), ("th32ProcessID", _w.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", _w.DWORD),
                    ("cntThreads", _w.DWORD), ("th32ParentProcessID", _w.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", _w.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    k32 = ctypes.windll.kernel32
    k32.CreateToolhelp32Snapshot.restype = _w.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if not snap or snap == _w.HANDLE(-1).value:
        return []
    padres = dict()
    try:
        pe = _PE()
        pe.dwSize = ctypes.sizeof(_PE)
        ok = k32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            padres[pe.th32ProcessID] = pe.th32ParentProcessID
            ok = k32.Process32NextW(snap, ctypes.byref(pe))
    finally:
        k32.CloseHandle(snap)
    pid, vistos = padres.get(_os.getpid()), []
    while pid and pid not in vistos and len(vistos) < 64:
        vistos.append(pid)
        pid = padres.get(pid)
    return vistos


def _p023_config():
    ruta = _os.environ.get("ATLAS_PRUEBAS_AISLAMIENTO")
    if ruta:
        return ruta
    # Respaldo para hijos lanzados con un entorno propio: el puntero que la
    # sesión pytest deja en este venv (uno por pid; lo escribe y borra
    # tests/conftest.py). Sólo vale el de un proceso ANCESTRO vivo: una
    # sesión ajena o concurrente nunca se adopta.
    carpeta = _os.path.join(_sys.prefix, "p023_sesiones")
    if not _os.path.isdir(carpeta):
        return None
    for pid in _p023_ancestros():
        puntero = _os.path.join(carpeta, "%d.json" % pid)
        try:
            with open(puntero, encoding="utf-8") as _f:
                datos = _json.load(_f)
        except (OSError, ValueError):
            continue
        ruta = datos.get("config")
        if ruta and datos.get("pid") == pid and _p023_vivo(pid):
            _os.environ["ATLAS_PRUEBAS_AISLAMIENTO"] = ruta
            return ruta
    return None


def _p023_instalar():
    ruta = _p023_config()
    if not ruta:
        return
    try:
        with open(ruta, encoding="utf-8") as _f:
            modulo = _json.load(_f)["modulo"]
        import importlib.util as _u
        spec = _u.spec_from_file_location("atlas_pruebas_aislamiento", modulo)
        mod = _u.module_from_spec(spec)
        _sys.modules["atlas_pruebas_aislamiento"] = mod
        spec.loader.exec_module(mod)
    except Exception as error:  # falla cerrado: un hijo nunca corre sin guardia
        print("P-023: no se pudo cargar el aislamiento del proceso hijo (%s: %s)"
              % (type(error).__name__, error), file=_sys.stderr, flush=True)
        _os._exit(70)  # SystemExit dentro de sitecustomize saldría con 1
    mod.instalar_desde_entorno()


_p023_instalar()
'''


def _origen_site_packages(venv_origen: Path) -> list[str]:
    candidatos = [venv_origen / "Lib" / "site-packages"]
    candidatos += sorted((venv_origen / "lib").glob("python3*/site-packages"))
    encontrados = [str(c.resolve()) for c in candidatos if c.is_dir()]
    if not encontrados:
        raise SystemExit(f"No encuentro site-packages en {venv_origen}")
    return encontrados


def _python_base(venv_origen: Path) -> Path:
    cfg = venv_origen / "pyvenv.cfg"
    if not cfg.is_file():
        raise SystemExit(f"{venv_origen} no es un venv (falta pyvenv.cfg)")
    valores = {}
    for linea in cfg.read_text(encoding="utf-8").splitlines():
        if "=" in linea:
            clave, valor = linea.split("=", 1)
            valores[clave.strip()] = valor.strip()
    if valores.get("executable") and Path(valores["executable"]).is_file():
        return Path(valores["executable"])
    home = Path(valores.get("home", ""))
    for nombre in ("python.exe", "python3", "python"):
        if (home / nombre).is_file():
            return home / nombre
    raise SystemExit(f"No encuentro el Python base de {venv_origen}")


def _site_packages_destino(destino: Path) -> Path:
    if os.name == "nt":
        return destino / "Lib" / "site-packages"
    return next((destino / "lib").glob("python3*/site-packages"))


def _python_destino(destino: Path) -> Path:
    return destino / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def preparar(destino: Path, venv_origen: Path, rehacer: bool = False) -> dict:
    origen = _origen_site_packages(venv_origen)
    contenido = PLANTILLA.format(origen=origen)
    huella = hashlib.sha256(contenido.encode("utf-8")).hexdigest()
    meta_ruta = destino / "p023_entorno.json"
    if meta_ruta.is_file() and not rehacer:
        meta = json.loads(meta_ruta.read_text(encoding="utf-8"))
        if meta.get("huella_sitecustomize") == huella and _python_destino(destino).is_file():
            meta["estado"] = "SIN_CAMBIOS"
            return meta
    if destino.exists() and rehacer:
        if not meta_ruta.is_file():
            raise SystemExit(f"{destino} existe y no es un venv de pruebas P-023: no lo borro")
        shutil.rmtree(destino)
    base = _python_base(venv_origen)
    subprocess.run([str(base), "-m", "venv", "--without-pip", str(destino)], check=True)
    sitio = _site_packages_destino(destino)
    (sitio / "sitecustomize.py").write_text(contenido, encoding="utf-8")
    python = _python_destino(destino)
    verificacion = subprocess.run(
        [str(python), "-I", "-c",
         "import sys, sitecustomize, pytest; print(sys.version.split()[0], pytest.__version__, "
         "sitecustomize.P023_VENV_PRUEBAS)"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    meta = {
        "version": 1,
        "creado": datetime.now(timezone.utc).isoformat(),
        "python_base": str(base),
        "venv_origen": str(venv_origen.resolve()),
        "site_packages_origen": origen,
        "huella_sitecustomize": huella,
        "verificacion": verificacion,
        "estado": "CREADO",
    }
    meta_ruta.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--destino", required=True, type=Path)
    parser.add_argument("--venv-origen", type=Path,
                        default=Path(sys.prefix) if sys.prefix != sys.base_prefix else None,
                        help="venv con las dependencias del Motor (sólo lectura)")
    parser.add_argument("--rehacer", action="store_true")
    args = parser.parse_args(argv)
    if args.venv_origen is None:
        parser.error("--venv-origen es obligatorio si no se ejecuta desde un venv")
    meta = preparar(args.destino.resolve(), args.venv_origen.resolve(), args.rehacer)
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
