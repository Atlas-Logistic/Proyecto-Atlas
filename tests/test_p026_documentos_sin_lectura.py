"""P-026 fase 2 -- un documento que Atlas no pudo leer (fila ERROR, sin
folio) nunca desaparece en silencio: queda en revisión, tiene su tarjeta
DOCUMENTO_SIN_LECTURA en cada regeneración de la bandeja y se resuelve desde
esa tarjeta con B1, con el folio que una persona lee en el original. Sin OCR.
Sólo datos sintéticos."""
from __future__ import annotations

import pytest

from atlas_core import documentos_sin_lectura as dsl
from atlas_core.b1_operador import OperadorB1
from atlas_core.decisiones_pendientes import regenerar_decisiones_persistidas
from atlas_core.gestor_viajes import agrupar_viajes
from atlas_core.revalidacion_documental import _escribir_filas_completas, reconciliar_bandeja_decisiones
from tests.test_acciones_operacionales import COLUMNAS, _fila, entorno  # noqa: F401 -- fixture compartida
from tests.test_b1_fecha_emision import _bandeja, _escribir, _filas, _ledger, _sha

ARCHIVO = "493836.jpeg"
ERROR = "RuntimeError: OCR: ValueError: Fecha de emisión truncada sin consenso focal"


def _fila_error(**extra):
    fila = {c: "" for c in COLUMNAS}
    fila.update({"archivo": ARCHIVO, "estado_procesamiento": "ERROR", "error": ERROR,
                 "indicador_revision": "OK", "estado_documental": "OK", "estado_operacional": "REQUIERE_REVISION"})
    fila.update(extra)
    return fila


@pytest.fixture
def con_error(entorno):
    filas = _filas(entorno) + [_fila_error()]
    _escribir(entorno, filas)
    original = entorno["raiz"] / "operacion" / "entradas" / "20261216_161953_ad010b64" / ARCHIVO
    original.parent.mkdir(parents=True)
    original.write_bytes(b"\xff\xd8 original sintetico \xff\xd9")
    entorno.update(original=original)
    return entorno


def _tarjetas(e):
    return [d for d in _bandeja(e) if d.get("tipo") == dsl.TIPO_DECISION]


def _fila_archivo(e, archivo=ARCHIVO):
    return next(f for f in _filas(e) if f["archivo"] == archivo)


# ------------------------------------------------------------ estados y detección


def test_una_fila_error_nunca_queda_ok_al_reescribir_el_dataset(con_error):
    filas = _filas(con_error)
    _escribir_filas_completas(con_error["dataset"], filas)
    fila = _fila_archivo(con_error)
    assert (fila["indicador_revision"], fila["estado_documental"], fila["estado_operacional"]) == (
        "REVISAR", "REQUIERE_REVISION", "REQUIERE_REVISION")
    assert fila["error"] == ERROR  # nada más cambia


@pytest.mark.parametrize("fila, motivo", [
    (_fila_error(), dsl.MOTIVO_NO_PROCESADO),
    ({"archivo": "x.jpeg", "estado_procesamiento": "OK", "numero_guia": "No encontrado"}, dsl.MOTIVO_SIN_FOLIO),
    ({"archivo": "x.jpeg", "estado_procesamiento": "OK", "numero_guia": "493836",
      "motivos_revision_documento": "DOCUMENTO_NO_PROCESADO"}, dsl.MOTIVO_NO_PROCESADO),
    ({"archivo": "x.jpeg", "estado_procesamiento": "OK", "numero_guia": "493836"}, None),
    ({"archivo": "x.jpeg", "estado_procesamiento": "SUPERADO", "numero_guia": ""}, None),
])
def test_motivo_sin_lectura(fila, motivo):
    assert dsl.motivo_sin_lectura(fila) == motivo


def test_la_regeneracion_canonica_publica_la_tarjeta_con_original_y_error(con_error):
    reconciliar_bandeja_decisiones(raiz_atlas=con_error["raiz"])
    tarjetas = _tarjetas(con_error)
    assert len(tarjetas) == 1
    t = tarjetas[0]
    assert t["documento"]["archivo"] == ARCHIVO and t["motivos"] == [dsl.MOTIVO_NO_PROCESADO]
    tipos = {e["tipo"] for e in t["evidencias"]}
    assert {"DOCUMENTO_ORIGINAL", "ERROR_PROCESAMIENTO"} <= tipos
    assert t["valor_normalizado"] == ""  # nunca propone un folio


def test_ninguna_regeneracion_posterior_pierde_la_tarjeta(con_error):
    """Requisito 9: la tarjeta no desaparece sin justificación, aunque otra
    reconciliación regenere la bandeja (con o sin alcance por guías)."""
    reconciliar_bandeja_decisiones(raiz_atlas=con_error["raiz"])
    ident = _tarjetas(con_error)[0]["decision_id"]
    reconciliar_bandeja_decisiones(raiz_atlas=con_error["raiz"], guias_objetivo={"500001"})
    assert [t["decision_id"] for t in _tarjetas(con_error)] == [ident]
    regeneradas = regenerar_decisiones_persistidas(
        decisiones=[], carpeta_catalogos=con_error["raiz"] / "catalogos_privados", ruta_dataset=con_error["dataset"])
    assert [d["decision_id"] for d in regeneradas if d.get("tipo") == dsl.TIPO_DECISION] == [ident]


# ------------------------------------------------------------ plan


def test_folio_ya_vigente_en_otro_documento_supera_sin_borrar(con_error):
    filas = _filas(con_error) + [_fila("493836", archivo="mobile/5008894b/original.jpg")]
    plan = dsl.planificar_identificacion(filas, archivo=ARCHIVO, folio="493836")
    assert plan["modo"] == dsl.MODO_SUPERAR
    assert plan["valores"]["estado_procesamiento"] == dsl.ESTADO_SUPERADO
    assert "SUPERADO_POR mobile/5008894b/original.jpg" in plan["valores"]["error"]
    assert ERROR in plan["valores"]["error"]  # el error original se conserva


def test_folio_libre_identifica_y_queda_en_revision(con_error):
    plan = dsl.planificar_identificacion(_filas(con_error), archivo=ARCHIVO, folio="493836")
    assert plan["modo"] == dsl.MODO_IDENTIFICAR
    assert plan["valores"]["numero_guia"] == "493836"
    assert plan["valores"]["motivos_revision_documento"] == dsl.MOTIVO_NO_PROCESADO


@pytest.mark.parametrize("folio", ["49383", "4938360", "0493836", "abc123"])
def test_folio_invalido_se_rechaza(con_error, folio):
    with pytest.raises(dsl.ErrorDocumentoSinLectura):
        dsl.planificar_identificacion(_filas(con_error), archivo=ARCHIVO, folio=folio)


def test_folio_ambiguo_no_elige(con_error):
    filas = _filas(con_error) + [_fila("493836", archivo="a.jpeg"), _fila("493836", archivo="b.jpeg")]
    with pytest.raises(dsl.ErrorDocumentoSinLectura):
        dsl.planificar_identificacion(filas, archivo=ARCHIVO, folio="493836")


def test_superado_no_es_viaje_ni_documento_sin_transporte():
    viajes, sin_transporte = agrupar_viajes([
        _fila("493836", archivo="mobile/x/original.jpg", numero_transporte="0000376565"),
        _fila_error(estado_procesamiento="SUPERADO"),
    ])
    assert [v.numero_transporte for v in viajes] == ["0000376565"]
    assert sin_transporte == []


# ------------------------------------------------------------ B1 desde la tarjeta


def _b1_desde_tarjeta(e, texto, conv="p026f2"):
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"])
    tarjeta = _tarjetas(e)[0]
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    previo = b1.atender(conv, f"@revision:{tarjeta['decision_id']} {texto}")
    return b1, tarjeta, previo


def test_b1_caso_493836_supera_la_fila_error_y_retira_la_tarjeta(con_error):
    e = con_error
    _escribir(e, _filas(e) + [_fila("493836", archivo="mobile/5008894b/original.jpg", numero_transporte="0000376565")])
    original = _sha(e["original"])
    b1, tarjeta, previo = _b1_desde_tarjeta(e, "es la guía 493836")
    assert previo["estado"] == "PREVIEW_PENDIENTE", previo
    assert "SUPERADO" in previo["mensaje"]
    assert _fila_archivo(e)["estado_procesamiento"] == "ERROR"  # la vista previa no escribe
    assert b1.atender("p026f2", "si")["estado"] == "EJECUTADA"

    fila = _fila_archivo(e)
    assert fila["estado_procesamiento"] == dsl.ESTADO_SUPERADO and ERROR in fila["error"]
    assert _sha(e["original"]) == original
    assert any(a.get("accion") == "SUPERAR_DOCUMENTO_SIN_LECTURA" and (a.get("documento") or {}).get("archivo") == ARCHIVO and a.get("confirmado_por") for a in _ledger(e))
    assert not _tarjetas(e)
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"])
    assert not _tarjetas(e)  # no vuelve


def test_b1_folio_libre_identifica_y_la_tarjeta_pide_completar_datos(con_error):
    e = con_error
    b1, _, previo = _b1_desde_tarjeta(e, "el folio es 493836")
    assert previo["estado"] == "PREVIEW_PENDIENTE", previo
    assert b1.atender("p026f2", "si")["estado"] == "EJECUTADA"
    fila = _fila_archivo(e)
    assert fila["numero_guia"] == "493836" and fila["estado_procesamiento"] == "OK"
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"])
    tarjetas = _tarjetas(e)
    assert len(tarjetas) == 1 and tarjetas[0]["motivos"] == [dsl.MOTIVO_NO_PROCESADO]
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    respuesta = b1.atender("p026f3", f"@revision:{tarjetas[0]['decision_id']} es la guía 493836")
    assert respuesta["estado"] == "ACLARACION_REQUERIDA" and "ficha de la guía 493836" in respuesta["mensaje"]


def test_b1_sin_folio_en_el_texto_pide_leerlo_del_original(con_error):
    _, _, previo = _b1_desde_tarjeta(con_error, "no sé")
    assert previo["estado"] == "ACLARACION_REQUERIDA"
    assert "original" in previo["mensaje"] and "No se corrigió nada" in previo["mensaje"]
    assert _fila_archivo(con_error)["estado_procesamiento"] == "ERROR"
