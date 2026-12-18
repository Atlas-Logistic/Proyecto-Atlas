import pytest
from scripts import unificada_20261218 as u
from tests.test_lector_drive import canal, leer, l, d  # noqa: F401


def borrador():
    m = u.certificado()
    m.update(fecha="2026-12-18", fecha_paquete="2026-12-18", commit_desktop=u.DESKTOP)
    return m


def test_ruta():
    assert u.contrato(borrador(), []) == "desktop/2026-12-18/manifiesto.json"


@pytest.mark.parametrize("fecha", ["2026-12-17", "2026-12-18", "20261219", "../19"])
def test_colision(fecha):
    with pytest.raises(ValueError):
        u.ruta(fecha, ["2026-12-18"])


@pytest.mark.parametrize("valor", [None, "", "0" * 40])
def test_kit(valor):
    m = borrador()
    m.pop("commit_kit_casa")
    if valor is not None:
        m["commit_kit_casa"] = valor
    with pytest.raises(ValueError, match="commit_kit_casa"):
        u.contrato(m, [])


@pytest.mark.parametrize("sede", u.SEDES)
def test_retorno(sede):
    m = borrador()
    m["equipos"][sede]["archivo_retorno"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match=sede):
        u.contrato(m, [])


@pytest.mark.parametrize("sede", u.SEDES)
def test_renovacion_sintetica(sede, canal, monkeypatch):
    original = l.obtener
    vigente = "primero"

    def transporte(token, *args):
        if token != vigente:
            raise d.aa.ErrorActualizacion("caducado")
        return original("sintetico", *args)

    monkeypatch.setattr(l, "obtener", transporte)
    monkeypatch.setenv("ATLAS_DRIVE_LECTOR_TOKEN", vigente)
    assert leer() == b"{}"
    vigente = "segundo-" + sede
    with pytest.raises(d.aa.ErrorActualizacion, match="caducado"):
        leer()
    monkeypatch.setenv("ATLAS_DRIVE_LECTOR_TOKEN", vigente)
    assert leer() == b"{}"
    assert "ATLAS_DRIVE_LECTOR_TOKEN" not in d._entorno_git()
