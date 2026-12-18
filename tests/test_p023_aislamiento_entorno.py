"""P-023: pruebas del aislamiento del entorno de pruebas (arnés, no producto).

Comprueban que cada garantía de ``tests/aislamiento_entorno.py`` se cumple en
el proceso pytest y en procesos hijo (también los lanzados con ``python -I``).
Ningún caso toca datos reales: los ganchos de auditoría rechazan el acceso
ANTES de que el sistema operativo lo ejecute.

Si el venv de pruebas no está en uso, las pruebas de hijos FALLAN a propósito:
indican que los hijos de esta corrida no están aislados (no se omiten).
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import aislamiento_entorno as aislamiento

RAIZ_MOTOR = Path(__file__).resolve().parents[1]
CONFIG = os.environ.get(aislamiento.VARIABLE_CONFIG)


def _config() -> dict:
    assert CONFIG, "la sesión pytest no publicó la configuración de aislamiento"
    return json.loads(Path(CONFIG).read_text(encoding="utf-8"))


def _hijo(codigo: str, *, aislado: bool = True, env: dict | None = None, timeout: int = 60):
    argumentos = [sys.executable] + (["-I"] if aislado else []) + ["-c", textwrap.dedent(codigo)]
    return subprocess.run(argumentos, capture_output=True, text=True, timeout=timeout,
                          cwd=str(RAIZ_MOTOR), env=env)


def _exigir_venv_pruebas():
    sitio = sys.modules.get("sitecustomize")
    assert getattr(sitio, "P023_VENV_PRUEBAS", False), (
        "Los procesos hijo NO están aislados: ejecutar con el venv de pruebas "
        "(scripts/pruebas_aisladas/preparar_entorno.py y linea_base.py ejecutar)")


def _real_local_atlas() -> str:
    protegidas = _config()["sin_acceso"]
    candidatas = [r for r in protegidas if r.endswith(os.path.normcase(os.path.join("Local", "Atlas")))]
    assert candidatas, protegidas
    return candidatas[0]


# ----------------------------------------------------------- proceso pytest
def test_credenciales_retiradas_de_la_sesion():
    assert not [n for n in os.environ if aislamiento.es_credencial(n)]
    assert "ATLAS_CLOUD_MOTOR_TOKEN" not in os.environ


def test_pip_sin_indice_en_la_sesion():
    for clave, valor in aislamiento.ENTORNO_SIN_INSTALACION.items():
        assert os.environ.get(clave) == valor


def test_configuracion_protege_perfil_real_drive_y_raiz_de_trabajo():
    config = _config()
    assert config["version"] == aislamiento.VERSION
    assert config["bloquear_instalaciones"] and config["red_local_solamente"]
    protegidas = config["sin_acceso"]
    assert any(r.endswith(os.path.normcase(os.path.join("Local", "Atlas"))) for r in protegidas)
    if os.name == "nt":
        assert any(r.endswith(os.path.normcase(os.path.join(":", "Mi unidad")))
                   or os.path.normcase("\\mi unidad") in r for r in protegidas)
        assert any(r.endswith(os.path.normcase("\\AtlasTrabajo")) for r in protegidas)


def test_lectura_del_perfil_real_bloqueada_en_proceso():
    with pytest.raises(PermissionError, match=r"P-023 \[ARCHIVO\]"):
        open(os.path.join(_real_local_atlas(), "escritor_operativo_relevo.json"), encoding="utf-8")
    with pytest.raises(PermissionError, match=r"P-023 \[ARCHIVO\]"):
        os.listdir(_real_local_atlas())


def test_ruta_larga_con_prefijo_tambien_se_bloquea():
    ruta = "\\\\?\\" + os.path.join(_real_local_atlas(), "x.json")
    with pytest.raises(PermissionError, match="P-023"):
        open(ruta, "w")


def test_drive_bloqueado_en_proceso():
    drives = [r for r in _config()["sin_acceso"] if os.path.normcase("mi unidad") in r
              or os.path.normcase("my drive") in r]
    # Preferir la carpeta de Drive que existe de verdad (G: en CASA/OFICINA):
    # os.path.isdir no se audita ni lee contenido; el open se rechaza antes.
    drives.sort(key=lambda r: not os.path.isdir(r))
    if not drives:
        pytest.skip("sin letra de unidad candidata en este equipo")
    with pytest.raises(PermissionError, match=r"P-023 \[ARCHIVO\]"):
        open(os.path.join(drives[0], "Atlas", "operacion", "actual", "estado_operacion.json"), encoding="utf-8")


def test_copia_desde_ruta_protegida_bloqueada_tambien_con_copyfile2(tmp_path):
    """shutil.copy2 en Windows/3.12 usa _winapi.CopyFile2 (sin evento "open"):
    así se filtró una lectura del dataset real en la primera línea base."""
    origen = os.path.join(_real_local_atlas(), "escritor_operativo_id.txt")
    for copiar in (shutil.copy2, shutil.copyfile, shutil.copy):
        with pytest.raises(PermissionError, match=r"P-023 \[ARCHIVO\]"):
            copiar(origen, tmp_path / "copia.txt")
    assert not (tmp_path / "copia.txt").exists()


def test_instalacion_bloqueada_en_proceso():
    with pytest.raises(PermissionError, match=r"P-023 \[INSTALACION\]"):
        subprocess.run([sys.executable, "-m", "pip", "install", "paquete-inexistente-p023"], timeout=30)
    with pytest.raises(PermissionError, match=r"P-023 \[INSTALACION\]"):
        subprocess.run([sys.executable, "-m", "venv", "x"], timeout=30)


def test_red_externa_bloqueada_y_bucle_local_permitido():
    with pytest.raises(PermissionError, match=r"P-023 \[RED\]"):
        socket.getaddrinfo("atlas-p023.invalid", 443)
    with pytest.raises(PermissionError, match=r"P-023 \[RED\]"):
        socket.create_connection(("192.0.2.1", 9), timeout=1)
    servidor = socket.socket()
    servidor.bind(("127.0.0.1", 0))
    servidor.listen(1)
    try:
        cliente = socket.create_connection(servidor.getsockname(), timeout=5)
        cliente.close()
    finally:
        servidor.close()


def test_bloqueos_quedan_registrados_con_la_prueba():
    with pytest.raises(PermissionError):
        socket.getaddrinfo("registro-p023.invalid", 80)
    lineas = Path(_config()["registro"]).read_text(encoding="utf-8").splitlines()
    ultimas = [json.loads(l) for l in lineas[-20:]]
    assert any(e["tipo"] == "RED" and "test_bloqueos_quedan_registrados_con_la_prueba" in e["prueba"]
               for e in ultimas)


def test_basetemp_corto_si_las_rutas_largas_estan_deshabilitadas(tmp_path):
    if os.name != "nt" or aislamiento.long_paths_habilitado() is True:
        pytest.skip("rutas largas habilitadas: se usa el temporal normal")
    # Margen para ...\\cache\\lotes_b1\\<hash>\\<marca>\\raiz\\respaldos\\... (~170).
    assert len(str(tmp_path)) <= 80, tmp_path


def test_perfil_de_la_prueba_fuera_del_perfil_real():
    local = os.path.normcase(os.environ["LOCALAPPDATA"])
    assert not local.startswith(_real_local_atlas().rsplit(os.sep, 1)[0] + os.sep + "atlas")
    assert os.path.normcase(os.path.join("perfil_atlas")) in local or "perfil" in local


@pytest.mark.parametrize("argumentos,esperado", [
    (["python", "-m", "pip", "install", "x"], True),
    (["C:/rt/Scripts/python.exe", "-m", "pip", "install", "paddlepaddle==3.3.1"], True),
    (["python", "-mpip", "download", "x"], True),
    (["python", "-m", "pip", "list"], False),
    (["python", "-m", "venv", "rt"], True),
    (["python", "-Im", "ensurepip"], True),
    (["pip.exe", "install", "x"], True),
    ("uv pip sync req.txt", True),
    (["python", "script_install.py"], False),
    (["python", "-m", "pytest", "tests"], False),
])
def test_deteccion_de_instaladores(argumentos, esperado):
    assert aislamiento.es_instalacion(argumentos) is esperado


# ------------------------------------------------------------ procesos hijo
def test_hijo_aislado_carga_la_guardia():
    _exigir_venv_pruebas()
    r = _hijo("""
        import os, sys
        print(os.environ.get('ATLAS_PRUEBAS_AISLAMIENTO_HIJO'), 'atlas_pruebas_aislamiento' in sys.modules)
    """)
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["1", "True"]


def test_hijo_no_autodetecta_drive_y_pasa_la_puerta_de_identidad():
    """Clase A de la auditoría: sin esto el hijo resolvía G:\\Mi unidad\\Atlas,
    leía el registro real (exigir_identidad) y salía con 77."""
    _exigir_venv_pruebas()
    entorno = {k: v for k, v in os.environ.items() if k != "ATLAS_DATA_DIR"}
    r = _hijo(f"""
        import sys; sys.path.insert(0, r'{RAIZ_MOTOR}')
        from atlas_core import almacenamiento_portable as ap
        print(ap.autodetectar_raiz_drive(), hasattr(ap, '_autodetectar_raiz_drive_real'))
        print(ap.resolver_raiz_atlas())
    """, env=entorno)
    assert r.returncode == 0, (r.returncode, r.stderr)
    primera, segunda = r.stdout.splitlines()[:2]
    assert primera == "None True"
    assert "mi unidad" not in segunda.lower() and "my drive" not in segunda.lower()


def test_hijo_sin_aislar_python_tambien_cubierto():
    _exigir_venv_pruebas()
    r = _hijo("import os; print(os.environ.get('ATLAS_PRUEBAS_AISLAMIENTO_HIJO'))", aislado=False)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "1"


def test_hijo_con_entorno_propio_usa_el_puntero_de_la_sesion():
    _exigir_venv_pruebas()
    minimo = {k: os.environ[k] for k in ("SYSTEMROOT", "SystemRoot", "PATH", "TEMP", "TMP") if k in os.environ}
    r = _hijo("import os; print(os.environ.get('ATLAS_PRUEBAS_AISLAMIENTO_HIJO'))", env=minimo)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "1"


def test_hijo_no_adopta_el_puntero_de_una_sesion_que_no_es_su_ancestro():
    """Dos sesiones concurrentes en el mismo venv: un hijo sólo adopta el
    puntero de un proceso ancestro. Aquí el puntero ajeno apunta a una
    configuración inexistente: si se adoptara, el hijo saldría con 70."""
    _exigir_venv_pruebas()
    ajeno = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    puntero = Path(sys.prefix) / aislamiento.CARPETA_PUNTEROS / f"{ajeno.pid}.json"
    try:
        puntero.parent.mkdir(exist_ok=True)
        puntero.write_text(json.dumps({"config": str(Path(sys.prefix) / "no-existe.json"), "pid": ajeno.pid}),
                           encoding="utf-8")
        minimo = {k: os.environ[k] for k in ("SYSTEMROOT", "SystemRoot", "PATH", "TEMP", "TMP") if k in os.environ}
        r = _hijo("import os; print(os.environ.get('ATLAS_PRUEBAS_AISLAMIENTO'))", env=minimo)
        assert r.returncode == 0, r.stderr
        assert r.stdout.strip() == CONFIG  # el de su propia sesión, no el ajeno
    finally:
        ajeno.kill()
        ajeno.wait()
        puntero.unlink(missing_ok=True)


def test_poda_no_borra_la_carpeta_de_una_sesion_viva(tmp_path):
    conftest = sys.modules["conftest"]
    muerta = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"],
                            capture_output=True, text=True, check=True)
    pid_muerto = int(muerta.stdout)
    for nombre, pid in [("1-viva", os.getpid()), ("2-muerta", pid_muerto), ("3-muerta", pid_muerto),
                        ("4-muerta", pid_muerto)]:
        (tmp_path / nombre).mkdir()
        (tmp_path / nombre / conftest.MARCA_CORRIDA).write_text(json.dumps({"pid": pid}), encoding="utf-8")
    actual = tmp_path / "5-actual"
    actual.mkdir()
    conftest._podar_corridas(tmp_path, actual)
    quedan = sorted(c.name for c in tmp_path.iterdir())
    # Cupo: se podan las 2 más antiguas; la viva se salta (no se borra nunca).
    assert quedan == ["1-viva", "3-muerta", "4-muerta", "5-actual"]


def test_hijo_bloquea_perfil_real_red_e_instalacion():
    _exigir_venv_pruebas()
    r = _hijo(f"""
        import socket, subprocess, sys
        resultados = []
        for nombre, accion in [
            ('archivo', lambda: open(r'{os.path.join(_real_local_atlas(), "escritor_operativo_id.txt")}')),
            ('copia', lambda: __import__('shutil').copy2(r'{os.path.join(_real_local_atlas(), "escritor_operativo_id.txt")}', 'p023_no_debe_existir.txt')),
            ('red', lambda: socket.getaddrinfo('atlas-p023.invalid', 443)),
            ('pip', lambda: subprocess.run([sys.executable, '-m', 'pip', 'install', 'x'], timeout=20)),
        ]:
            try:
                accion()
                resultados.append(nombre + ':PERMITIDO')
            except PermissionError as e:
                resultados.append(nombre + (':BLOQUEADO' if 'P-023' in str(e) else ':OTRO'))
        print(' '.join(resultados))
    """)
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["archivo:BLOQUEADO", "copia:BLOQUEADO", "red:BLOQUEADO", "pip:BLOQUEADO"]
    assert not (RAIZ_MOTOR / "p023_no_debe_existir.txt").exists()


def test_hijo_con_configuracion_ilegible_falla_cerrado(tmp_path):
    _exigir_venv_pruebas()
    malo = tmp_path / "aislamiento.json"
    malo.write_text("{no es json", encoding="utf-8")
    entorno = dict(os.environ, **{aislamiento.VARIABLE_CONFIG: str(malo)})
    r = _hijo("print('no debió correr')", env=entorno)
    assert r.returncode == 70
    assert "P-023" in r.stderr and "no debió correr" not in r.stdout


def test_hijo_no_hereda_credenciales():
    _exigir_venv_pruebas()
    r = _hijo("import os; print(sorted(n for n in os.environ if 'TOKEN' in n.upper() or 'SECRET' in n.upper()))")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "[]"


# ------------------------------------------------------- clasificador de la línea base


def _linea_base():
    import importlib.util
    ruta = RAIZ_MOTOR / "scripts" / "pruebas_aisladas" / "linea_base.py"
    spec = importlib.util.spec_from_file_location("p023_linea_base", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_clasificador_cuenta_bloqueos_fuera_de_prueba_y_no_atribuye_por_registro(tmp_path):
    lb = _linea_base()
    registro = tmp_path / "bloqueos.jsonl"
    registro.write_text("\n".join(json.dumps(e) for e in [
        {"tipo": "ARCHIVO", "evento": "open", "detalle": "g:\\x", "prueba": ""},
        {"tipo": "RED", "evento": "socket.connect", "detalle": "h", "prueba": "tests/t.py::a (call)"},
    ]) + "\n", encoding="utf-8")
    bloqueos = lb.leer_bloqueos(registro)
    assert bloqueos[lb.SIN_PRUEBA] == {"ARCHIVO": 1}
    assert bloqueos["tests/t.py::a"] == {"RED": 1}
    # El registro no decide la categoría: sólo el texto del fallo.
    assert lb.clasificar_texto("AssertionError: assert 3 == 2")[0] == "NO_AMBIENTAL"
    assert lb.clasificar_texto("PermissionError: P-023 [RED] bloqueado")[0] == "BLOQUEO_P023_RED"
