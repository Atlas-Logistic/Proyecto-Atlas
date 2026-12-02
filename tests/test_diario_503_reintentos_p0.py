"""P0 02/12/2026 — guía 488781, viaje 0000374183, tarjeta de revisión de peso.

La corrección B1 de peso dejó su asiento y su dataset, y al publicar el
reporte el diario del turno no pudo subirse (Cloud estado PUT objeto: HTTP 503).
La marca `publicacion_iniciada` quedó y detuvo toda lectura B1; una tarjeta de
Revisión publicó después otro reporte y la recuperación de la propia acción
dejó de ser posible ("estado del reporte no verificable").

1) ClienteEstado reintenta, acotado e idempotente, las fallas transitorias.
2) Con asiento vigente, la corrección se completa aunque haya publicaciones
   legítimas posteriores, sin restaurar respaldos ni duplicar el asiento.
Datos sintéticos; nunca producción ni credenciales."""
from __future__ import annotations

import email.message
import json
import urllib.error

import pytest

import atlas_core.estado_confirmado as ec
from atlas_core.acciones_operacionales import CapaAccionesOperacionales, publicacion_documental_incompleta
from atlas_core.escritor_operativo import ErrorEscritorOperativo
from tests.test_acciones_operacionales import _escribir_dataset, _fila, _filas_dataset, entorno  # noqa: F401


# ------------------------------------------------------------------ cliente

def _http(code, correlacion="corr-1"):
    cabeceras = email.message.Message()
    cabeceras["x-atlas-correlation-id"] = correlacion
    causa = urllib.error.HTTPError("https://cloud.test/x", code, "Service Unavailable", cabeceras, None)
    try:
        raise ErrorEscritorOperativo(f"Cloud estado PUT objeto 5cd9629aae74: {causa}") from causa
    except ErrorEscritorOperativo as error:
        return error


def _red():
    causa = urllib.error.URLError(ConnectionResetError(10054, "reset"))
    try:
        raise ErrorEscritorOperativo(f"Cloud: {causa}") from causa
    except ErrorEscritorOperativo as error:
        return error


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setattr(ec, "ruta_local", lambda: tmp_path / "local")
    c = ec.ClienteEstado("https://cloud.test", "t", 5)
    c.esperas = []
    c._dormir = c.esperas.append
    return c


def _secuencia(*pasos):
    llamadas = []

    def llamar(*args, **kwargs):
        llamadas.append((args, kwargs))
        paso = pasos[min(len(llamadas), len(pasos)) - 1]
        if isinstance(paso, BaseException):
            raise paso
        return paso
    return llamar, llamadas


def test_put_objeto_503_se_reintenta_y_registra_correlacion(cliente, tmp_path, monkeypatch):
    llamar, llamadas = _secuencia(_http(503, "abc"), _http(503, "def"), b"{}")
    monkeypatch.setattr(cliente, "_crudo", llamar)
    cliente.subir("a" * 64, b"x", "lease")
    assert len(llamadas) == 3 and cliente.esperas == [0.5, 1.5]
    registro = [json.loads(x) for x in (tmp_path / "local" / "reintentos_cloud.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["correlacion_id"] for r in registro] == ["abc", "def"]
    assert all(r["http"] == 503 and r["operacion"] == "subir_objeto" and not r["agotado"] for r in registro)


@pytest.mark.parametrize("codigo", [400, 401, 404, 409, 413])
def test_respuestas_no_transitorias_no_se_reintentan(cliente, monkeypatch, codigo):
    llamar, llamadas = _secuencia(_http(codigo))
    monkeypatch.setattr(cliente, "_crudo", llamar)
    with pytest.raises(ErrorEscritorOperativo):
        cliente.subir("a" * 64, b"x", "lease")
    assert len(llamadas) == 1 and cliente.esperas == []


def test_reintentos_acotados_y_error_original(cliente, monkeypatch):
    llamar, llamadas = _secuencia(_http(503))
    monkeypatch.setattr(cliente, "_crudo", llamar)
    with pytest.raises(ErrorEscritorOperativo, match="503"):
        cliente.subir("a" * 64, b"x", "lease")
    assert len(llamadas) == 1 + len(ec.ClienteEstado.ESPERAS_REINTENTO)
    assert sum(cliente.esperas) < 10


def test_falla_de_red_en_lecturas_se_reintenta(cliente, monkeypatch):
    llamar, llamadas = _secuencia(_red(), {"faltantes": ["b" * 64]})
    monkeypatch.setattr(cliente, "_json", llamar)
    assert cliente.faltantes(["b" * 64]) == ["b" * 64] and len(llamadas) == 2


def test_confirmar_503_sin_efecto_reintenta(cliente, monkeypatch):
    llamar, llamadas = _secuencia(_http(503), {"estado": "CONFIRMADO", "version": 8})
    monkeypatch.setattr(cliente, "_json", llamar)
    monkeypatch.setattr(cliente, "manifiesto", lambda: {"version": 7, "archivos": []})
    assert cliente.confirmar("lease", 7, [["d/1.json", "c" * 64]]) == 8
    assert len(llamadas) == 2


def test_confirmar_503_con_efecto_no_reenvia(cliente, monkeypatch):
    llamar, llamadas = _secuencia(_http(503))
    monkeypatch.setattr(cliente, "_json", llamar)
    monkeypatch.setattr(cliente, "manifiesto", lambda: {"version": 8, "archivos": [["d/1.json", "c" * 64, 8], ["x", "e" * 64, 3]]})
    assert cliente.confirmar("lease", 7, [["d/1.json", "c" * 64]]) == 8
    assert len(llamadas) == 1


@pytest.mark.parametrize("marca", [{"version": 8, "archivos": [["d/1.json", "f" * 64, 8]]}, {"version": 9, "archivos": []}])
def test_confirmar_503_con_marca_ajena_no_escribe(cliente, monkeypatch, marca):
    llamar, _ = _secuencia(_http(503))
    monkeypatch.setattr(cliente, "_json", llamar)
    monkeypatch.setattr(cliente, "manifiesto", lambda: marca)
    with pytest.raises(ec.EstadoNoVerificado):
        cliente.confirmar("lease", 7, [["d/1.json", "c" * 64]])


def test_confirmar_rechazo_409_no_se_reintenta(cliente, monkeypatch):
    llamar, llamadas = _secuencia(_http(409))
    monkeypatch.setattr(cliente, "_json", llamar)
    monkeypatch.setattr(cliente, "manifiesto", lambda: pytest.fail("no debe leer la marca"))
    with pytest.raises(ErrorEscritorOperativo):
        cliente.confirmar("lease", 7, [["d/1.json", "c" * 64]])
    assert len(llamadas) == 1


# ------------------------------------------------- corte tras el asiento (488781)

ARCHIVO = "mobile/sintetico-488781/original.jpg"


def _corte_al_publicar_reporte(entorno, monkeypatch):
    """Corrección de peso por la tarjeta: el diario falla (503) al publicar el reporte."""
    import atlas_core.almacenamiento_portable as almacenamiento
    _escribir_dataset(entorno, [_fila("488781", archivo=ARCHIVO, numero_transporte="0000374183", peso_kg="No encontrado"),
                                _fila("492798", archivo="492798.jpeg", numero_transporte="0000374999")])
    capa = CapaAccionesOperacionales(entorno["raiz"])
    p = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": "488781", "campo": "PESO_KG", "valor": "17510",
                                                        "archivo": ARCHIVO}, actor="B1", origen="B1")
    assert p["estado"] == "PREVIEW", p
    escribir = almacenamiento.escribir_estado_operacion

    def diario_503(*args, **kwargs):
        # Producción: el reporte ya se publicó (carpeta 131605 conservada) y la
        # escritura final de la auditoría actualiza el diario -> PUT 503.
        raise ec.DiarioNoPersistido("diario de recuperación no persistido en Cloud; no se escribe: "
                                    "Cloud estado PUT objeto 5cd9629aae74: HTTP Error 503: Service Unavailable")
    monkeypatch.setattr(capa, "_auditar", diario_503)
    with pytest.raises(ec.DiarioNoPersistido, match="HTTP Error 503"):
        capa.ejecutar(p["token"], actor="B1", origen="B1", confirmado_por="JAVIER_DESKTOP")
    monkeypatch.undo()
    registro = json.loads((entorno["actual"] / "acciones_operacionales.json").read_text(encoding="utf-8"))
    assert registro["previews"][p["token"]]["publicacion_iniciada"]["reporte_intento"]["reporte"]
    assert publicacion_documental_incompleta(entorno["raiz"])
    return p, escribir


def _tarjeta_posterior(entorno, escribir):
    """Otra persona aplica una tarjeta (492798) y regenera el reporte: cambia el
    dataset en OTRA fila y estado_operacion (las tarjetas no se detienen)."""
    filas = _filas_dataset(entorno)
    filas["492798.jpeg"] = {**filas["492798.jpeg"], "despachar_a_crudo": "PANAMERICANA NORTE 18500 COLINA"}
    _escribir_dataset(entorno, list(filas.values()))
    (entorno["actual"] / "estado_operacion.json").write_text(json.dumps({"reporte_vigente": "reportes/vigentes/revalidacion"}),
                                                              encoding="utf-8")


def _asientos(entorno, token):
    ledger = json.loads((entorno["actual"] / "decisiones_aplicadas.json").read_text(encoding="utf-8"))
    return [a for a in ledger["aplicaciones"] if a.get("decision_id") == f"ACCION_OPERACIONAL:{token}"]


def test_reintento_del_mismo_token_completa_tras_reporte_posterior(entorno, monkeypatch):
    p, escribir = _corte_al_publicar_reporte(entorno, monkeypatch)
    assert len(_asientos(entorno, p["token"])) == 1
    _tarjeta_posterior(entorno, escribir)
    capa = CapaAccionesOperacionales(entorno["raiz"])
    r = capa.ejecutar(p["token"], actor="B1", origen="B1", confirmado_por="JAVIER_DESKTOP")
    assert r["estado"] == "APLICADA" and r["recuperada_tras_corte"], r
    assert not publicacion_documental_incompleta(entorno["raiz"])
    filas = _filas_dataset(entorno)
    assert filas[ARCHIVO]["peso_kg"] == "17510"
    assert filas["492798.jpeg"]["despachar_a_crudo"] == "PANAMERICANA NORTE 18500 COLINA"  # lo ajeno se conserva
    assert len(_asientos(entorno, p["token"])) == 1
    assert capa.ejecutar(p["token"], actor="B1", origen="B1", confirmado_por="JAVIER_DESKTOP")["idempotente"]


def test_completar_publicacion_previa_confirmacion_y_auditoria(entorno, monkeypatch):
    p, escribir = _corte_al_publicar_reporte(entorno, monkeypatch)
    _tarjeta_posterior(entorno, escribir)
    capa = CapaAccionesOperacionales(entorno["raiz"])
    antes = entorno["dataset"].read_bytes()
    previa = capa.completar_publicacion_asentada(p["token"])
    assert previa["estado"] == "COMPLECION_VERIFICABLE", previa
    assert previa["confirmacion_original"]["confirmado_por"] == "JAVIER_DESKTOP"
    assert entorno["dataset"].read_bytes() == antes and publicacion_documental_incompleta(entorno["raiz"])
    for tecnico in ("", "B1", "ATLAS_AUTOMATICO"):
        assert capa.completar_publicacion_asentada(p["token"], confirmado_por=tecnico, aplicar=True)["codigo"] == "CONFIRMACION_REQUERIDA"
    r = capa.completar_publicacion_asentada(p["token"], confirmado_por="JAVIER", aplicar=True)
    assert r["estado"] == "APLICADA" and r["completado_por"] == "JAVIER", r
    auditoria = [a for a in capa.auditoria() if a["token"] == p["token"]]
    assert len(auditoria) == 1 and auditoria[0]["confirmado_por"] == "JAVIER_DESKTOP"
    assert not publicacion_documental_incompleta(entorno["raiz"])
    assert capa.completar_publicacion_asentada(p["token"], confirmado_por="JAVIER", aplicar=True)["idempotente"]


@pytest.mark.parametrize("alteracion", ["valor_revertido", "asiento_ajeno"])
def test_sin_efecto_vigente_sigue_bloqueado(entorno, monkeypatch, alteracion):
    p, escribir = _corte_al_publicar_reporte(entorno, monkeypatch)
    _tarjeta_posterior(entorno, escribir)
    if alteracion == "valor_revertido":
        filas = _filas_dataset(entorno)
        filas[ARCHIVO] = {**filas[ARCHIVO], "peso_kg": "No encontrado"}
        _escribir_dataset(entorno, list(filas.values()))
    else:
        ruta = entorno["actual"] / "decisiones_aplicadas.json"
        ledger = json.loads(ruta.read_text(encoding="utf-8"))
        for a in ledger["aplicaciones"]:
            if a.get("decision_id") == f"ACCION_OPERACIONAL:{p['token']}":
                a["valor_corregido"] = "99999"
        ruta.write_text(json.dumps(ledger), encoding="utf-8")
    antes = entorno["dataset"].read_bytes()
    capa = CapaAccionesOperacionales(entorno["raiz"])
    assert capa.completar_publicacion_asentada(p["token"])["codigo"] == "EFECTO_NO_CONFIRMADO"
    r = capa.ejecutar(p["token"], actor="B1", origen="B1", confirmado_por="JAVIER_DESKTOP")
    assert r["codigo"] == "PUBLICACION_INCOMPLETA", r
    assert entorno["dataset"].read_bytes() == antes and publicacion_documental_incompleta(entorno["raiz"])
