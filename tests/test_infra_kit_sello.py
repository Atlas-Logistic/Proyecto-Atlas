"""Guardia de kits sin cerrar y sello del par instalado por un kit (CASA, 18/12/2026).

Solo repositorios temporales y recursos de prueba; sin Cloud ni Desktop real."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from atlas_core import actualizacion_atlas as aa
from atlas_core import control_actualizacion as control
from tests import test_actualizacion_atlas as modelo

MOTOR = Path(__file__).resolve().parents[1]


@pytest.fixture
def par():
    c = modelo.Actualizacion()
    c.setUp()
    try:
        yield c
    finally:
        c.tearDown()


def manifiesto(c, ruta):
    datos = json.dumps({"version": "PRUEBA-KIT", "commit_motor": aa.commit_actual(c.motor),
                        "contenido": control.componentes(c.recursos)}).encode()
    ruta.write_bytes(datos)
    return aa._sha(datos)


@pytest.mark.parametrize("estado", sorted(control.KIT_CERRADO))
def test_kit_cerrado_permite(tmp_path, estado):
    (tmp_path / "actualizacion_kit_20261218.json").write_text(json.dumps({"estado": estado}), encoding="utf-8")
    (tmp_path / "actualizacion_otro.lock").write_text("", encoding="utf-8")
    (tmp_path / "actualizacion").mkdir()  # carpeta de estado del actualizador: no es un kit
    control.kits_cerrados(tmp_path)


@pytest.mark.parametrize("contenido", [
    json.dumps({"estado": "PREPARADA"}), json.dumps({"estado": "EN_CURSO"}),
    json.dumps({"estado": "MOTOR_VERIFICADO"}), json.dumps({"estado": "RECUPERACION_FALLIDA"}),
    json.dumps({"estado": "DESCONOCIDO"}), json.dumps({}), json.dumps([1]), "{ilegible",
])
def test_kit_sin_cerrar_bloquea(tmp_path, contenido):
    (tmp_path / "actualizacion_ok_20261209.json").write_text(json.dumps({"estado": "INSTALADA"}), encoding="utf-8")
    (tmp_path / "actualizacion_kit_20261218.json").write_text(contenido, encoding="utf-8")
    with pytest.raises(aa.ErrorActualizacion, match="actualizacion_kit_20261218.json"):
        control.kits_cerrados(tmp_path)


def _main(tmp_path, *argumentos):
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "TEMP", "TMP", "ATLAS_PRUEBAS_AISLAMIENTO"}}
    env.update(LOCALAPPDATA=str(tmp_path), USERPROFILE=str(tmp_path), HOME=str(tmp_path),
               ATLAS_DATA_DIR=str(tmp_path / "sintetico"), GIT_TERMINAL_PROMPT="0")
    return subprocess.run([sys.executable, "-B", str(MOTOR / "actualizar_atlas.py"), *argumentos],
                          cwd=MOTOR, env=env, capture_output=True, text=True, timeout=120)


def test_arranque_bloqueado_por_kit_sin_cerrar(tmp_path):
    """El lanzador recibe código 2 y el motivo: no abre Desktop sobre un kit a medias."""
    (tmp_path / "Atlas").mkdir()
    (tmp_path / "Atlas/actualizacion_kit_20261218.json").write_text(
        json.dumps({"estado": "RECUPERACION_FALLIDA"}), encoding="utf-8")
    r = _main(tmp_path, "--sin-desktop", "--estado", str(tmp_path / "estado"))
    assert r.returncode == 2, r.stderr[-400:]
    salida = json.loads(r.stdout.strip().splitlines()[-1])
    assert salida["estado"] == "ARRANQUE_BLOQUEADO" and "RECUPERACION_FALLIDA" in salida["detalle"]


def test_sello_bloquea_retroceso_local(par, tmp_path):
    """Sellado por el kit: un retroceso local de Motor o de Desktop impide abrir."""
    sha = manifiesto(par, tmp_path / "manifiesto.json")
    app = aa.Actualizador(motor=par.motor, recursos=par.recursos, estado=par.estado, cliente=None, proceso_desktop="")
    r = control.sellar(app, tmp_path / "manifiesto.json", sha)
    assert r["estado"] == "SELLADA"
    sello = json.loads((par.estado / "version_instalada.json").read_text(encoding="utf-8"))
    assert sello["par_verificado"] and sello["motor_commit"] == par.c1 and sello["instalado_por"] == "kit"
    assert sello["desktop_paquete_sha256"] == aa._sha(aa.empaquetar_desktop(par.recursos))
    assert app.actualizar()["estado"] == "SIN_VERIFICAR"  # par intacto: abre

    asar = (par.recursos / aa.ASAR).read_bytes()
    (par.recursos / aa.ASAR).write_bytes(modelo.asar({"main.js": b"anterior"}))
    with pytest.raises(aa.ErrorActualizacion, match="divergente"):
        app.actualizar()
    (par.recursos / aa.ASAR).write_bytes(asar)
    assert app.actualizar()["estado"] == "SIN_VERIFICAR"

    modelo.git(par.motor, "reset", "-q", "--hard", par.c2)
    with pytest.raises(aa.ErrorActualizacion, match="divergente"):
        app.actualizar()


def test_sello_exige_par_certificado(par, tmp_path):
    sha = manifiesto(par, tmp_path / "manifiesto.json")
    app = aa.Actualizador(motor=par.motor, recursos=par.recursos, estado=par.estado, cliente=None, proceso_desktop="")
    with pytest.raises(aa.ErrorActualizacion, match="certificado distinto"):
        control.sellar(app, tmp_path / "manifiesto.json", "0" * 64)
    (par.recursos / aa.PUENTE).write_text("otro", encoding="utf-8")
    with pytest.raises(aa.ErrorActualizacion, match="no certificado"):
        control.sellar(app, tmp_path / "manifiesto.json", sha)
    (par.recursos / aa.PUENTE).write_text("v1", encoding="utf-8")
    modelo.git(par.motor, "reset", "-q", "--hard", par.c2)
    with pytest.raises(aa.ErrorActualizacion, match="Motor distinto"):
        control.sellar(app, tmp_path / "manifiesto.json", sha)
    assert not (par.estado / "version_instalada.json").exists()


def test_sello_conserva_retiro_previo(par, tmp_path):
    sha = manifiesto(par, tmp_path / "manifiesto.json")
    app = aa.Actualizador(motor=par.motor, recursos=par.recursos, estado=par.estado, cliente=None, proceso_desktop="")
    app._escribir(app._instalado, {"retirado": "a" * 40, "rama_retirada": "rel", "par_verificado": True})
    control.sellar(app, tmp_path / "manifiesto.json", sha)
    sello = json.loads((par.estado / "version_instalada.json").read_text(encoding="utf-8"))
    assert (sello["retirado"], sello["rama_retirada"]) == ("a" * 40, "rel")
