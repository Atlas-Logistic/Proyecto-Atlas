"""Solo repositorios temporales, Cloud en memoria y recursos de prueba."""
import json
from unittest.mock import patch

import pytest

from atlas_core import actualizacion_atlas as aa
from tests import test_actualizacion_atlas as modelo


@pytest.fixture(params=["CASA", "OFICINA"])
def par(request, monkeypatch):
    c = modelo.Actualizacion()
    c.setUp()
    monkeypatch.setattr(aa.control.platform, "node", lambda: request.param)
    c.sede = request.param
    c.original = aa.empaquetar_desktop(c.recursos)
    c.antes = c.instalado()
    c.cliente.publicar("vigente", c.c2, paquete=c.paquete)
    try:
        yield c
    finally:
        c.tearDown()


def descriptor(c):
    return aa.leer_descriptor(c.cliente.archivos, c.cliente.descargar)


def cambiar(c, d):
    bruto = aa._serializar(d)
    h = aa._sha(bruto)
    c.cliente.objetos[h] = bruto
    c.cliente.archivos[aa.RUTA_DESCRIPTOR] = h


def avanzar(c):
    assert c.actualizador().actualizar()["estado"] == "ACTUALIZADA"
    assert c.instalado() == (c.c2, c.asar_v2, "v2")


def test_antiguo_con_y_sin_desktop_y_reinicio(par):
    avanzar(par)
    for paquete in (par.original, None):
        par.cliente.publicar("anterior", par.c1, paquete=paquete)
        for _ in range(2):
            assert par.actualizador().actualizar()["estado"] == "NO_APLICADA"
            assert par.instalado() == (par.c2, par.asar_v2, "v2")


def test_alterado_ausente_sin_red(par):
    c = par.cliente
    c.objetos[c.archivos[aa.RUTA_DESCRIPTOR]] += b"x"
    assert par.actualizador().actualizar()["estado"] == "SIN_VERIFICAR"
    c.archivos.clear()
    assert par.actualizador().actualizar()["estado"] == "SIN_VERSION_PUBLICADA"
    with patch.object(c, "manifiesto", side_effect=OSError("red")):
        assert par.actualizador().actualizar()["estado"] == "SIN_VERIFICAR"
    assert par.instalado() == par.antes


@pytest.mark.parametrize("campo", ["certificado", "rama", "nivel", "desktop", "longitud", "sin_desktop"])
def test_incompatible(par, campo):
    d = descriptor(par)
    if campo == "certificado":
        d["distribucion"]["sha256"] = "0" * 64
    elif campo == "rama":
        d["motor"]["rama"] = "distinta"
    elif campo == "nivel":
        d["nivel_custodia_minimo"] = 99
    elif campo == "desktop":
        h = aa._sha(par.original)
        par.cliente.objetos[h] = par.original
        d["desktop"] = dict(paquete_sha256=h, bytes=len(par.original))
    elif campo == "longitud":
        d["desktop"]["bytes"] += 1
    else:
        d["desktop"] = None
    cambiar(par, d)
    assert par.actualizador().actualizar()["estado"] == "NO_APLICADA"
    assert par.instalado() == par.antes
    assert not par.actualizador()._diario.exists()


@pytest.mark.parametrize("fase", ["respaldo", "motor", "asar", "sin_puente", "desktop", "registro"])
def test_corte_sin_red_y_reintento(par, fase):
    app = par.actualizador()

    def cortar(f):
        if f == fase:
            raise SystemExit("corte")

    with patch.object(app, "_corte", cortar), pytest.raises(SystemExit):
        app.actualizar()
    assert app._diario.exists()
    nuevo = par.actualizador()
    nuevo.cliente = None
    assert nuevo.actualizar()["recuperacion"]["estado"] == "REVERTIDA_TRAS_CORTE"
    assert par.instalado() == par.antes
    assert not nuevo._diario.exists() and not nuevo._instalado.exists()
    avanzar(par)
    assert par.actualizador().actualizar()["estado"] == "AL_DIA"


def test_diario_ilegible_o_respaldo_invalido(par):
    app = par.actualizador()
    with patch.object(app, "_corte", side_effect=SystemExit), pytest.raises(SystemExit):
        app.actualizar()
    respaldo = par.recursos / "app.asar.unpacked.antes-vigente/src/consulta_python.py"
    respaldo.write_bytes(b"incorrecto")
    with pytest.raises(aa.ErrorActualizacion):
        par.actualizador().actualizar()
    assert app._diario.exists()
    app._diario.write_bytes(b"{")
    with pytest.raises(aa.ErrorActualizacion):
        par.actualizador().actualizar()
    assert app._diario.exists()


def test_retorno_y_no_reaplicacion(par):
    avanzar(par)
    par.cliente.publicar("anterior", par.c1, paquete=par.original)
    p = dict(origen=par.c2, rama_origen="rel", paquete_origen=aa._sha(par.paquete),
             descriptor=aa._sha(aa._serializar(descriptor(par))), aprobador="laboratorio",
             equipo=par.sede, expira="2099-01-01T00:00:00+00:00", motivo="ensayo")
    for invalido in (dict(equipo="otro"), dict(expira="2020-01-01T00:00:00+00:00"), dict(descriptor="0"*64)):
        h = modelo.anclar(par.motor, "retornos", p | invalido)
        assert par.actualizador().actualizar(retorno_autorizado=h)["estado"] == "NO_APLICADA"
    h = modelo.anclar(par.motor, "retornos", p)
    assert par.actualizador().actualizar()["estado"] == "NO_APLICADA"
    assert par.actualizador().actualizar(retorno_autorizado=h)["estado"] == "ACTUALIZADA"
    assert par.instalado() == par.antes
    auditoria = par.estado / ("retorno-" + h + ".json")
    assert json.loads(auditoria.read_text())["estado"] == "APLICADA"
    assert par.actualizador().actualizar(retorno_autorizado=h)["estado"] == "NO_APLICADA"
    par.cliente.publicar("vigente", par.c2, paquete=par.paquete)
    assert par.actualizador().actualizar()["estado"] == "NO_APLICADA"
    assert par.instalado() == par.antes


def test_sello_offline_y_exclusion(par):
    avanzar(par)
    app = par.actualizador()
    with aa.control.exclusivo(app.estado), pytest.raises(OSError):
        app.actualizar()
    app.cliente = None
    (par.recursos / aa.PUENTE).write_bytes(b"modificado")
    with pytest.raises(aa.ErrorActualizacion):
        app.actualizar()



@pytest.mark.parametrize("fase", ["asar", "sin_puente", "registro"])
def test_terminacion_real_del_proceso(par, fase):
    import os
    import subprocess
    import sys

    raiz = par.motor.parent
    (raiz / "descriptor.json").write_bytes(aa._serializar(descriptor(par)))
    (raiz / "recursos.zip").write_bytes(par.paquete)
    programa = """
import sys
from pathlib import Path
from atlas_core import actualizacion_atlas as aa
base = Path(sys.argv[1])
datos = (base / 'descriptor.json').read_bytes()
class Cliente:
    def manifiesto(self):
        return {'archivos': [[aa.RUTA_DESCRIPTOR, aa._sha(datos), 1]]}
    def descargar(self, sha):
        return datos if sha == aa._sha(datos) else (base / 'recursos.zip').read_bytes()
app = aa.Actualizador(motor=base/'motor', recursos=base/'resources',
                      estado=base/'estado', cliente=Cliente(), proceso_desktop='')
app._salud = lambda d: {'simulada': True}
app.actualizar()
"""
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "TEMP", "TMP"}}
    env.update(USERPROFILE=str(raiz), HOME=str(raiz), LOCALAPPDATA=str(raiz),
               ATLAS_DATA_DIR=str(raiz / "sintetico"), GIT_TERMINAL_PROMPT="0")
    env[aa.VARIABLE_CORTE] = fase
    r = subprocess.run([sys.executable, "-B", "-c", programa, str(raiz)],
                       env=env, capture_output=True, timeout=60)
    assert r.returncode == 9, r.stderr[-300:]
    app = par.actualizador()
    assert app._diario.exists()
    app.cliente = None
    assert app.actualizar()["recuperacion"]["estado"] == "REVERTIDA_TRAS_CORTE"
    assert par.instalado() == par.antes
    assert not app._diario.exists()


def test_cambio_tras_preparacion(par):
    def adulterar(fase):
        if fase == "respaldo":
            temporal = next(par.recursos.glob(".atlas_actualizar_*"))
            (temporal / aa.PUENTE).write_bytes(b"alterado")
    app = par.actualizador()
    with patch.object(app, "_corte", adulterar):
        assert app.actualizar()["estado"] == "REVERTIDA"
    assert par.instalado() == par.antes


def test_origen_no_certificado(par):
    (par.recursos / aa.PUENTE).write_bytes(b"otro origen")
    antes = par.instalado()
    assert par.actualizador().actualizar()["estado"] == "NO_APLICADA"
    assert par.instalado() == antes
