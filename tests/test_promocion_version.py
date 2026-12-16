from types import SimpleNamespace

import pytest

from atlas_core import actualizacion_atlas as aa, promocion_version as pv, estado_confirmado as ec


@pytest.mark.parametrize("url,token", [
    ("", "firma"), ("http://firma.test", "firma"), ("https://cloud.test./firmar", "firma"),
    ("https://usr@firma.test", "firma"), ("https://firma.test?a=1", "firma"),
    ("https://firma.test", ""), ("https://firma.test", "motor"), ("https://firma.test", "drive"),
])
def test_autoridad_independiente(monkeypatch, url, token):
    monkeypatch.setenv("ATLAS_PROMOCION_EMPRESA_ID", "demo")
    monkeypatch.setenv("ATLAS_PROMOCION_URL", url)
    monkeypatch.setenv("ATLAS_PROMOCION_TOKEN", token)
    monkeypatch.setenv("ATLAS_DRIVE_TOKEN", "drive")
    with pytest.raises(aa.ErrorActualizacion):
        pv.configuracion(SimpleNamespace(base_url="https://cloud.test", token_motor="motor"))


@pytest.mark.parametrize("respuesta", [
    (302, None), (503, None), (200, {}), (200, {"firma": "A" * 86, "expira": 1}),
    (200, {"firma": "A" * 85 + "B"}), (200, {"firma": "A" * 86 + "=="}),
])
def test_respuesta_de_autoridad_invalida(monkeypatch, respuesta):
    monkeypatch.setattr(pv, "_post", lambda *a: respuesta)
    with pytest.raises(aa.ErrorActualizacion):
        pv._autorizar(("https://firma.test", "demo", "f"), b"descriptor", "token", 0, 1, 123)


@pytest.mark.parametrize("fallo", ["marca", "otra", "duplicado", "bytes", "sin_lectura", "fila"])
def test_conciliacion_no_infiere_exito(fallo):
    datos = b"descriptor"
    fila = [aa.RUTA_DESCRIPTOR, aa._sha(datos), 3]
    marca = {"version": 3, "archivos": [fila]}
    if fallo == "marca":
        marca["version"] = 4
    if fallo == "otra":
        fila[1] = aa._sha(b"otro")
    if fallo == "duplicado":
        marca["archivos"].append(fila)
    if fallo == "fila":
        fila[2] = 2

    def leer():
        if fallo == "sin_lectura":
            raise TimeoutError()
        return marca

    cliente = SimpleNamespace(manifiesto=leer, descargar=lambda h: b"divergente" if fallo == "bytes" else datos)
    with pytest.raises(pv.PromocionIncierta):
        pv._conciliar(cliente, 2, datos)


@pytest.mark.parametrize("fallo", ["renovacion", "caducidad", "epoca", "cambio_turno", "respuesta", "503"])
def test_no_reenvia_ni_acepta_acuses_incorrectos(monkeypatch, fallo):
    cliente = SimpleNamespace(timeout=5, manifiesto=lambda: {"version": 3, "archivos": []})
    custodia = SimpleNamespace(version=3, cliente=cliente)
    monkeypatch.setattr(ec, "_activas", [custodia])
    lease = SimpleNamespace(custodia=custodia, lease_token="turno", epoca=1, vigente=True,
                            renovar=lambda: fallo != "renovacion", token_motor="motor", base_url="https://cloud.test")
    envios = []

    def autorizar(*args):
        if fallo == "cambio_turno":
            lease.lease_token = "nuevo"
        if fallo == "caducidad":
            monkeypatch.setattr(pv.time, "time", lambda: args[-1])
        return "A" * 86

    def post(*args):
        envios.append(args[0])
        if fallo == "503":
            return 503, None
        return 200, dict(estado="CONFIRMADO", version=5 if fallo == "respuesta" else 4, epoca=2)

    monkeypatch.setattr(pv, "_autorizar", autorizar)
    monkeypatch.setattr(pv, "_post", post)
    sin_envio = fallo in ("renovacion", "caducidad", "cambio_turno")
    with pytest.raises(aa.ErrorActualizacion if sin_envio else pv.PromocionIncierta):
        pv.promover(lease, None, b"descriptor", 3)
    assert len(envios) == (0 if sin_envio else 1)
    assert custodia.version == 3
