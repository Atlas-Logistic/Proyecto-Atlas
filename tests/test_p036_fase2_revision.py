"""P-036 fase 2 (18/12) -- Revisión y B1: una solución general, no parches.

Casos reales que estas pruebas reproducen con datos sintéticos:

- 482263/482264: la fecha incorrecta era la de 482264, pero «Corregir fecha de
  emisión» de la tarjeta dirigía B1 a 482263. Una discrepancia es UNA pregunta
  sobre VARIAS guías: se corrige o confirma cualquiera (requisitos 1 y 2).
- 472126/480728/484649: guías históricas sin viaje que se excluyen de la
  operación con una decisión explícita, justificada, auditable y reversible
  (requisito 3).
- 82187 (archivo 482187.png): folio mal leído, corregible desde la tarjeta
  (requisito 4).
- 484649/472126: transporte no impreso, pendiente de información externa sin
  inventar un transporte (requisito 5).
- 480728: el candidato 0000361074 encabezaba aunque la lectura OCR
  «000036042» lo descarta (requisito 6).
- Varios datos de una guía en una instrucción, una vista previa (requisito 10).

Sólo datos sintéticos."""
from __future__ import annotations

import json

import pytest

from atlas_core import visibilidad_documentos as vis
from atlas_core.b1_operador import OperadorB1, intencion_retencion, separar_guia_mencionada
from atlas_core.investigacion_documental import CLASE_EXCLUIDA, archivos_en_investigacion, registros_activos
from atlas_core.revalidacion_documental import reconciliar_bandeja_decisiones
from atlas_core.sugerencias_transporte import candidatos_viaje
from tests.test_acciones_operacionales import _fila, entorno  # noqa: F401 -- fixture compartida
from tests.test_b1_fecha_emision import _bandeja, _escribir, _filas, _ledger


def _de_tipo(decisiones, tipo, guia=None):
    return [d for d in decisiones if d.get("tipo") == tipo
            and (guia is None or (d.get("documento") or {}).get("numero_guia") == guia)]


def _fila_por_guia(e, guia):
    return next(f for f in _filas(e) if f["numero_guia"] == guia)


def _par_fechas(e):
    """482263 (14-10, correcta) y 482264 (15-10, mal leída), mismo tracto y viaje."""
    _escribir(e, [_fila("482263", fecha="14-10-2026", numero_transporte="0000364243"),
                  _fila("482264", fecha="15-10-2026", numero_transporte="0000364243")])
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"])
    [tarjeta] = _de_tipo(_bandeja(e), vis.TIPO_INCONSISTENCIA)
    return tarjeta


def _historica(guia="472126", **extra):
    fila = _fila(guia, numero_transporte="No encontrado", fecha="19-08-2026",
                 fecha_ingesta_utc="2026-08-20T12:00:00+00:00", patente_tracto="ZZ9999")
    fila.update(extra)
    return fila


# ------------------------------------------------------------- requisitos 1 y 2


def test_una_discrepancia_es_una_tarjeta_con_todas_sus_guias(entorno):
    tarjeta = _par_fechas(entorno)
    assert tarjeta["documento"]["numero_guia"] == "482263"
    assert [(d["numero_guia"], d["valor"]) for d in tarjeta["contexto"]["documentos_involucrados"]] == [
        ("482263", "14-10-2026"), ("482264", "15-10-2026")]
    assert tarjeta["contexto"]["contradicciones"] == [{"guias": ["482263", "482264"]}]


def test_la_tarjeta_corrige_la_otra_guia_sin_asumir_cual_tiene_el_error(entorno):
    e = entorno
    tarjeta = _par_fechas(e)
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    previo = b1.atender("rev", f"@revision:{tarjeta['decision_id']} la fecha de la guía 482264 es 14-10-2026")
    assert previo["estado"] == "PREVIEW_PENDIENTE", previo
    assert previo["preview"]["entidad"]["numero_guia"] == "482264"
    assert _fila_por_guia(e, "482264")["fecha"] == "15-10-2026"      # nada cambia antes del «sí»
    assert b1.atender("rev", f"@revision:{tarjeta['decision_id']} sí")["estado"] == "EJECUTADA"
    assert _fila_por_guia(e, "482264")["fecha"] == "14-10-2026"
    assert _fila_por_guia(e, "482263")["fecha"] == "14-10-2026"      # la correcta no se tocó
    # La discrepancia quedó resuelta: su tarjeta (anclada en 482263) se cierra.
    assert not _de_tipo(_bandeja(e), vis.TIPO_INCONSISTENCIA)


def test_la_tarjeta_confirma_una_guia_nombrada_o_ambas(entorno):
    e = entorno
    tarjeta = _par_fechas(e)
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    previo = b1.atender("rev", f"@revision:{tarjeta['decision_id']} ambas son correctas, la diferencia es legítima")
    assert previo["estado"] == "PREVIEW_PENDIENTE", previo
    assert "482263" in previo["mensaje"] and "482264" in previo["mensaje"]
    assert b1.atender("rev", f"@revision:{tarjeta['decision_id']} si")["estado"] == "EJECUTADA"
    confirmaciones = [a for a in _ledger(e) if a.get("tipo") == vis.TIPO_LEDGER_CONFIRMACION]
    assert sorted(a["documento"]["numero_guia"] for a in confirmaciones) == ["482263", "482264"]
    assert all(a["confirmacion_conjunta"] == ["482263", "482264"] and a["confirmado_por"] for a in confirmaciones)
    assert [_fila_por_guia(e, g)["fecha"] for g in ("482263", "482264")] == ["14-10-2026", "15-10-2026"]
    assert not _de_tipo(_bandeja(e), vis.TIPO_INCONSISTENCIA)


def test_corregir_una_guia_retira_la_tarjeta_anclada_en_la_otra_aun_con_alcance(entorno):
    e = entorno
    tarjeta = _par_fechas(e)
    filas = _filas(e)
    next(f for f in filas if f["numero_guia"] == "482264")["fecha"] = "14-10-2026"
    _escribir(e, filas)
    resultado = vis.completar_regeneracion([tarjeta], ruta_dataset=e["dataset"], guias=["482264"])
    assert not _de_tipo(resultado, vis.TIPO_INCONSISTENCIA)


def test_mencion_de_guia_no_involucrada_no_cambia_la_vista(entorno):
    tarjeta = _par_fechas(entorno)
    assert separar_guia_mencionada(tarjeta, "la guía 482264 es correcta") == ("482264", "es correcta")
    assert separar_guia_mencionada(tarjeta, "482264 es correcta") == ("482264", "es correcta")
    assert separar_guia_mencionada(tarjeta, "la guía 999999 es correcta")[0] == ""


# ------------------------------------------------------------------ requisito 3


def test_excluir_una_guia_historica_es_explicito_auditable_y_reversible(entorno):
    e = entorno
    _escribir(e, [_historica(), _fila("500001")])
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"])
    [tarjeta] = _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "472126")
    assert tarjeta["contexto"]["guia_historica"] is True
    antes = e["dataset"].read_bytes()
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    sin_motivo = b1.atender("rev", f"@revision:{tarjeta['decision_id']} excluir de la operación")
    assert sin_motivo["estado"] != "PREVIEW_PENDIENTE"
    previo = b1.atender("rev", f"@revision:{tarjeta['decision_id']} excluir de la operación porque es de "
                               "agosto y ya se facturó")
    assert previo["estado"] == "PREVIEW_PENDIENTE", previo
    assert "reincorpora la guía 472126" in previo["mensaje"]
    assert b1.atender("rev", "si")["estado"] == "EJECUTADA"
    # Nada se borra: dataset idéntico, la guía queda en el registro de retenidos.
    assert e["dataset"].read_bytes() == antes
    [registro] = registros_activos(e["raiz"], CLASE_EXCLUIDA)
    assert registro["numero_guia"] == "472126" and "facturó" in registro["motivo"]
    assert registro["actor"] and [d["decision_id"] for d in registro["decisiones_retenidas"]] == [tarjeta["decision_id"]]
    [auditoria] = [a for a in _ledger(e) if a.get("tipo") == "EXCLUSION_OPERACION_OPERADOR"]
    assert auditoria["accion"] == "EXCLUIR_DE_OPERACION" and auditoria["confirmado_por"]
    assert not _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "472126")
    # El invariante la cuenta como representada (registro auditable), no invisible.
    excluidos = archivos_en_investigacion(e["raiz"])
    assert vis.documentos_sin_representacion(_filas(e), _bandeja(e), excluidos) == []
    # Ninguna reconciliación la republica mientras siga excluida.
    vis.reconciliar_bandeja(raiz_atlas=e["raiz"])
    assert not _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "472126")
    # Listado y reversión desde B1 principal.
    listado = b1.atender("principal", "muestra las guías excluidas")
    assert listado["accion"] == "GUIAS_EXCLUIDAS" and listado["resultado"]["guias"] == ["472126"]
    assert b1.atender("principal", "reincorpora la guía 472126")["estado"] == "PREVIEW_PENDIENTE"
    assert b1.atender("principal", "si")["estado"] == "EJECUTADA"
    assert not registros_activos(e["raiz"], CLASE_EXCLUIDA)
    assert _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "472126")
    assert [a["accion"] for a in _ledger(e) if a.get("tipo") == "EXCLUSION_OPERACION_OPERADOR"] == [
        "EXCLUIR_DE_OPERACION", "REINCORPORAR_A_OPERACION"]


def test_no_se_excluye_una_guia_que_esta_en_un_viaje(entorno):
    e = entorno
    _escribir(e, [_fila("500001")])
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    respuesta = b1.atender("principal", "excluye la guía 500001 de la operación porque es una prueba")
    assert respuesta["estado"] != "PREVIEW_PENDIENTE"
    assert "viaje 0000900001" in respuesta["mensaje"]
    assert not registros_activos(e["raiz"])


# ------------------------------------------------------------------ requisito 4


def test_la_tarjeta_corrige_el_folio_mal_leido(entorno):
    e = entorno
    _escribir(e, [_fila("82187", archivo="482187.png", numero_transporte="No encontrado"), _fila("500001")])
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"])
    [tarjeta] = _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "82187")
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    previo = b1.atender("rev", f"@revision:{tarjeta['decision_id']} el folio es 482187")
    assert previo["estado"] == "PREVIEW_PENDIENTE", previo
    assert b1.atender("rev", "si")["estado"] == "EJECUTADA"
    assert next(f for f in _filas(e) if f["archivo"] == "482187.png")["numero_guia"] == "482187"
    # Sigue sin transporte: la tarjeta continúa, ahora con el folio correcto.
    assert _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "482187")


# ------------------------------------------------------------------ requisito 5


def test_transporte_no_impreso_queda_en_espera_de_informacion_externa(entorno):
    e = entorno
    _escribir(e, [_historica("484649"), _fila("500001")])
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"])
    [tarjeta] = _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "484649")
    assert tarjeta["contexto"]["transporte_no_impreso"] is True
    assert tarjeta["contexto"]["espera_informacion_externa"] is None
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    previo = b1.atender("rev", f"@revision:{tarjeta['decision_id']} no tiene transporte impreso, pendiente de "
                               "información externa")
    assert previo["estado"] == "PREVIEW_PENDIENTE", previo
    assert b1.atender("rev", "si")["estado"] == "EJECUTADA"
    assert _fila_por_guia(e, "484649")["numero_transporte"] == "No encontrado"   # no se inventa nada
    [espera] = _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "484649")
    assert espera["decision_id"] == tarjeta["decision_id"]                      # misma tarjeta, marcada
    assert espera["contexto"]["espera_informacion_externa"]["confirmado_por"]
    incidencias = json.loads((e["cat"] / "incidencias_documentales.json").read_text(encoding="utf-8"))
    texto = json.dumps(incidencias, ensure_ascii=False)
    assert "TRANSPORTE_AUSENTE_DOCUMENTAL" in texto and "484649" in texto
    # Retirar la espera la devuelve a los pendientes normales.
    assert b1.atender("rev", f"@revision:{tarjeta['decision_id']} ya no espera información externa")[
        "estado"] == "PREVIEW_PENDIENTE"
    assert b1.atender("rev", "si")["estado"] == "EJECUTADA"
    [normal] = _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "484649")
    assert normal["contexto"]["espera_informacion_externa"] is None


def test_una_lectura_ocr_parcial_no_es_transporte_no_impreso(entorno):
    e = entorno
    metricas = json.dumps({"transporte_leido_no_valido": "000037729"})
    _escribir(e, [_fila("494023", numero_transporte="No encontrado", metricas_procesamiento_json=metricas)])
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    respuesta = b1.atender("principal", "la guía 494023 queda pendiente de información externa")
    assert respuesta["estado"] != "PREVIEW_PENDIENTE"
    assert "000037729" in respuesta["mensaje"]


def test_frases_de_retencion():
    assert intencion_retencion("excluye la guía 472126 de la operación porque es de agosto").parametros == {
        "numero_guia": "472126", "motivo": "es de agosto",
        "referencia": "excluye la guía 472126 de la operación porque es de agosto"}
    assert intencion_retencion("reincorpora la guía 472126").accion == "DOCUMENTO_REINCORPORAR_OPERACION"
    assert intencion_retencion("sin transporte impreso", "484649").accion == "DOCUMENTO_ESPERA_INFORMACION_EXTERNA"
    assert intencion_retencion("excluir de la operación") is None            # fuera de una tarjeta, sin guía


# ------------------------------------------------------------------ requisito 6


def _base_480728():
    objetivo = _fila("480728", numero_transporte="000036042", fecha="03-10-2026", patente_tracto="AB1234",
                     chofer="PEDRO SOTO", rut_chofer="")
    # Viaje con señales fuertes pero INCOMPATIBLE con la lectura «000036042».
    incompatible = _fila("480729", numero_transporte="0000361074", fecha="03-10-2026", patente_tracto="AB1234",
                         chofer="PEDRO SOTO", rut_chofer="")
    # Viaje compatible con la lectura (un dígito perdido), mismo camión.
    compatible = _fila("480760", numero_transporte="0000360424", fecha="03-10-2026", patente_tracto="AB1234",
                       chofer="PEDRO SOTO", rut_chofer="")
    return objetivo, [objetivo, incompatible, compatible]


def test_lectura_ocr_incompatible_es_una_contradiccion_y_ordena_despues():
    objetivo, filas = _base_480728()
    candidatos = candidatos_viaje(objetivo, filas, lectura_ocr="000036042")
    assert [c["numero_transporte"] for c in candidatos] == ["0000360424", "0000361074"]
    compatible, incompatible = candidatos
    assert compatible["nivel"] == "PROBABLE" and not compatible["conflictos"]
    assert incompatible["nivel"] == "DUDOSO"
    assert incompatible["conflictos"] == ["NO_COINCIDE_CON_LECTURA_OCR"]
    assert any("000036042" in d for d in incompatible["contradicciones_detalle"])
    assert any("guía 480729" in d for d in incompatible["coincidencias_detalle"])


def test_solo_cliente_y_fecha_no_sugieren_un_viaje():
    objetivo = _fila("480728", numero_transporte="No encontrado", fecha="03-10-2026", patente_tracto="AB1234",
                     chofer="", rut_chofer="")
    otro = _fila("480790", numero_transporte="0000361111", fecha="03-10-2026", patente_tracto="",
                 chofer="", rut_chofer="")
    assert candidatos_viaje(objetivo, [objetivo, otro]) == []


# ------------------------------------------------------------------ requisito 10


def test_varios_datos_de_una_guia_en_una_instruccion_con_una_confirmacion(entorno):
    e = entorno
    tarjeta = _par_fechas(e)
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    previo = b1.atender("rev", f"@revision:{tarjeta['decision_id']} la fecha de la guía 482264 es 14-10-2026; "
                               "el peso de la guía 482264 es 12.450 kg")
    assert previo["estado"] == "PREVIEW_PENDIENTE", previo
    assert previo["accion"] == "FICHA_EDITAR" and len(previo["preview"]["cambios"]) == 2
    assert {c["numero_guia"] for c in previo["preview"]["cambios"]} == {"482264"}
    assert _fila_por_guia(e, "482264")["fecha"] == "15-10-2026"
    assert b1.atender("rev", "si")["estado"] == "EJECUTADA"
    fila = _fila_por_guia(e, "482264")
    assert (fila["fecha"], fila["peso_kg"]) == ("14-10-2026", "12450")
    assert not _de_tipo(_bandeja(e), vis.TIPO_INCONSISTENCIA)


def test_varios_datos_con_una_parte_no_entendida_no_prepara_nada(entorno):
    e = entorno
    tarjeta = _par_fechas(e)
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    respuesta = b1.atender("rev", f"@revision:{tarjeta['decision_id']} la fecha de la guía 482264 es 14-10-2026; algo raro")
    assert respuesta["estado"] == "ACLARACION_REQUERIDA" and "algo raro" in respuesta["mensaje"]
    assert b1.atender("rev", "si")["estado"] != "EJECUTADA"


# -------------------------------------------- hallazgos de la certificación


def test_dato_sin_guia_en_una_discrepancia_pregunta_a_cual_corresponde(entorno):
    """Certificación 18/12 (475723/475724): «la fecha de emisión es …» en una
    tarjeta de varias guías NO se aplica a la titular (era el defecto
    482263/482264 por texto libre): se pregunta, sola o en varios datos."""
    e = entorno
    tarjeta = _par_fechas(e)
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    for texto in ("la fecha de emisión es 14-10-2026", "el folio es 482265",
                  "la fecha de emisión es 14-10-2026; el peso es 12.450 kg"):
        respuesta = b1.atender("rev", f"@revision:{tarjeta['decision_id']} {texto}")
        assert respuesta["estado"] == "ACLARACION_REQUERIDA", (texto, respuesta)
        assert "482263, 482264" in respuesta["mensaje"] and "No se corrigió nada" in respuesta["mensaje"]
        assert b1.atender("rev", f"@revision:{tarjeta['decision_id']} sí")["estado"] != "EJECUTADA"
    assert [_fila_por_guia(e, g)["fecha"] for g in ("482263", "482264")] == ["14-10-2026", "15-10-2026"]


def test_espera_con_motivo_tras_punto_y_coma(entorno):
    """Certificación 18/12 (484649): el motivo después de «;» no convierte la
    espera en una lista de datos."""
    e = entorno
    _escribir(e, [_historica("484649"), _fila("500001")])
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"])
    [tarjeta] = _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "484649")
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    previo = b1.atender("rev", f"@revision:{tarjeta['decision_id']} no tiene transporte impreso, pendiente de "
                               "información externa; se consulta a la obra")
    assert previo["estado"] == "PREVIEW_PENDIENTE", previo
    assert b1.atender("rev", "si")["estado"] == "EJECUTADA"
    [espera] = _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "484649")
    assert "consulta a la obra" in espera["contexto"]["espera_informacion_externa"]["motivo"].lower()
