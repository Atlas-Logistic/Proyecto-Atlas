"""P0 (02/12/2026): un 503 aislado de Cloud al renovar el lease no debe darlo
por perdido. Sin el reintento, una sesión Desktop pierde el escritor en mitad
de una corrección (latido, comprobar() o escritura sin contenido nuevo) y la
publicación queda interrumpida como en el caso 488781. Cloud simulada."""
from __future__ import annotations

import io
import urllib.error

import pytest

from atlas_core import escritor_operativo as eo
from atlas_core import estado_confirmado as ec
from tests.test_estado_confirmado import CloudFalsa, Equipo


def _http(codigo: int) -> eo.ErrorEscritorOperativo:
    causa = urllib.error.HTTPError("https://cloud.test/api/motor/escritor/renovar", codigo,
                                   {503: "Service Unavailable", 409: "Conflict"}.get(codigo, "x"), {},
                                   io.BytesIO(b'{"error":"SERVICIO_NO_DISPONIBLE"}'))
    error = eo.ErrorEscritorOperativo(f"Cloud escritor POST /api/motor/escritor/renovar: {causa}")
    error.__cause__ = causa
    return error


@pytest.fixture
def nube(monkeypatch):
    cloud = CloudFalsa()
    fallas = {"n": 0, "codigo": 503, "llamadas": 0}

    def json_(base, ruta, token, **kw):
        if ruta.endswith("/escritor/renovar"):
            fallas["llamadas"] += 1
            if fallas["n"] > 0:
                fallas["n"] -= 1
                raise _http(fallas["codigo"])
        return cloud.json(base, ruta, token, **kw)

    monkeypatch.setattr(eo, "_json", json_)
    monkeypatch.setattr(ec.ClienteEstado, "_crudo", lambda c, h, **kw: cloud.crudo(c, h, **kw))
    monkeypatch.setattr(eo.LeaseEscritorOperativo, "ESPERAS_RENOVACION", (0.0, 0.0, 0.0))
    yield cloud, fallas
    ec._activas.clear()


def test_un_503_al_renovar_no_pierde_el_lease_y_la_escritura_sigue(nube, tmp_path):
    cloud, fallas = nube
    equipo = Equipo(tmp_path, "casa", cloud)
    lease = equipo.lease()
    assert lease.adquirir(), lease.motivo
    equipo.escribir("operacion/actual/a.json", "v1")
    fallas["n"] = 1
    assert lease.renovar() and lease.vigente
    # Una escritura sin contenido nuevo consulta al servidor (renovar): sigue.
    equipo.escribir("operacion/actual/a.json", "v1")
    equipo.escribir("operacion/actual/a.json", "v2")
    lease.cerrar()
    assert equipo.leer("operacion/actual/a.json") == "v2"
    assert cloud._vigentes()["operacion/actual/a.json"][0] == ec.sha256_archivo(equipo.archivo("operacion/actual/a.json"))


def test_503_persistente_si_pierde_el_lease_y_no_se_escribe(nube, tmp_path):
    cloud, fallas = nube
    equipo = Equipo(tmp_path, "casa", cloud)
    lease = equipo.lease()
    assert lease.adquirir(), lease.motivo
    fallas["n"] = 99
    assert not lease.renovar() and not lease.vigente
    assert fallas["llamadas"] == len(eo.LeaseEscritorOperativo.ESPERAS_RENOVACION) + 1, "reintentos acotados"
    with pytest.raises(ec.EstadoNoVerificado):
        equipo.escribir("operacion/actual/a.json", "v1")
    lease.cerrar()


def test_respuesta_firme_al_renovar_no_se_reintenta(nube, tmp_path):
    cloud, fallas = nube
    equipo = Equipo(tmp_path, "casa", cloud)
    lease = equipo.lease()
    assert lease.adquirir(), lease.motivo
    fallas.update(n=1, codigo=409, llamadas=0)
    assert not lease.renovar() and not lease.vigente
    assert fallas["llamadas"] == 1
    lease.cerrar()
