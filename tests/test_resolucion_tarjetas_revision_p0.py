"""P0 10/12/2026 -- resolución de tarjetas desde Revisión (caso 493365).

Caso real: viaje 0000375707, guía 493365, tarjeta DESTINO_NO_RESUELTO
(MULTIPLES_UBICACIONES_DISPERSAS, sin ruta). En «Corregir con B1» la persona
escribió la dirección correcta, pulsó «Sí, aplicar» y Atlas respondió «Nada
pendiente de confirmar»; la tarjeta siguió ahí.

Causas cubiertas (sólo datos sintéticos, sin token ni red):
1. Con vista previa sin turno (Desktop real), la confirmación de una tarjeta
   llega como «@revision:<id> sí»: `importar_propuesta` no la reconocía como
   confirmación, descartaba la propuesta y el turno no encontraba nada.
2. La dirección escrita sola no generaba propuesta.
3. Desde la tarjeta, la corrección conservaba la ruta (PENDIENTE, sin km)
   aunque la guía no tuviera ruta: la tarjeta se retiraba sin resolver su causa.
4. Tras confirmar, la respuesta no decía qué pasó con la tarjeta.
"""
from __future__ import annotations

import json

import pytest

from atlas_core import vista_previa_b1 as vp
from atlas_core.b1_operador import direccion_escrita_sola, explicar_revision, instruccion_en_revision
from atlas_core.decisiones_pendientes import crear_decision, generar_artefacto
from tests.test_acciones_operacionales import _fila
from tests.test_vista_previa_b1_sin_turno import (  # noqa: F401 -- fixtures compartidas
    SESION, _confirmar_con_turno, _escribir, _filas, _huellas, _operador, _previa, entorno, mundo)

GUIA = "500001"
ARCHIVO = f"{GUIA}.jpeg"
LEIDO = "SANTA ISABEL SBS SANTIAGO LAMPA"


def _ruta_ok(*_a, **_k):
    return {"estado_ruta": "RUTA_CALCULADA", "distancia_km": "5.0564", "duracion_min": "8.8",
            "proveedor_ruta": "sintetico", "comuna": "LAMPA", "latitud_entrega": "-33.31",
            "longitud_entrega": "-70.73"}


def _tarjeta_destino(mundo, *, con_ruta=False):
    filas = _filas(mundo["dataset"])
    for fila in filas:
        if fila["archivo"] == ARCHIVO:
            fila.update(despachar_a_crudo=LEIDO, numero_transporte="0000375707",
                        estado_ruta="RUTA_CALCULADA" if con_ruta else "REQUIERE_REVISION",
                        motivo_ruta="" if con_ruta else "MULTIPLES_UBICACIONES_DISPERSAS(4)",
                        distancia_km="12" if con_ruta else "")
    _escribir(mundo["dataset"], filas)
    decision = crear_decision(
        tipo="DESTINO_NO_RESUELTO", entidad="DESTINO", archivo=ARCHIVO, numero_guia=GUIA,
        numero_transporte="0000375707", campo="despachar_a_crudo", valor_documental=LEIDO,
        valor_normalizado="", identidad_resuelta=None, candidatos=(),
        motivos=("MULTIPLES_UBICACIONES_DISPERSAS",), evidencias=(),
        acciones_permitidas=("REGISTRAR_DIRECCION", "NO_PUEDO_DETERMINAR", "POSPONER"),
        contexto={"comuna_sugerida": "Lampa"})
    generar_artefacto(ruta_dataset=mundo["dataset"], carpeta_catalogos=mundo["cat"], decisiones=[decision])
    mundo["confirmar"]()
    return decision["decision_id"]


def _pendientes(mundo):
    bandeja = json.loads((mundo["actual"] / "decisiones_pendientes.json").read_text(encoding="utf-8"))
    return [d for d in bandeja["decisiones"] if d.get("estado", "PENDIENTE") == "PENDIENTE"]


@pytest.fixture
def ruta(monkeypatch):
    import atlas_core.destino_operacional as destino_modulo
    llamadas = []

    def calcular(*a, **k):
        llamadas.append(a[1:3])
        return _ruta_ok()
    monkeypatch.setattr(destino_modulo, "calcular_ruta_operacional", calcular)
    return llamadas


@pytest.mark.parametrize("texto, esperado", [
    ("SANTA ISABEL 585, LAMPA", "SANTA ISABEL 585, LAMPA"),
    ("Santa Isabel 585 Lampa", "Santa Isabel 585, Lampa"),
    ("Av. Presidente Riesco 5903 Las Condes", "Av. Presidente Riesco 5903, Las Condes"),
    ("SANTA ISABEL", ""),                 # sin número
    ("SANTA ISABEL 585", ""),             # sin comuna
    ("Santa Isabel 585 Lampx", ""),       # comuna sólo parecida: nunca difusa
    ("el peso es 12450", ""),             # otro dato
    ("sí", ""),
])
def test_direccion_escrita_sola(texto, esperado):
    assert direccion_escrita_sola(texto) == esperado


def test_tarjeta_destino_acepta_direccion_sola_sin_repetir_guia_ni_campo():
    tarjeta = {"decision_id": "d", "tipo": "DESTINO_NO_RESUELTO", "campo": "despachar_a_crudo",
               "documento": {"archivo": ARCHIVO, "numero_guia": GUIA, "numero_transporte": "0000375707"}}
    assert instruccion_en_revision(tarjeta, "SANTA ISABEL 585, LAMPA") == \
        f"El destino de la guía {GUIA} es SANTA ISABEL 585, LAMPA"
    # En una tarjeta de peso la misma frase no se convierte en destino.
    peso = {**tarjeta, "tipo": "PESO_NO_DISPONIBLE", "campo": "peso_kg"}
    assert instruccion_en_revision(peso, "SANTA ISABEL 585, LAMPA") is None


def test_confirmar_tarjeta_por_el_canal_desktop_aplica_y_cierra_la_tarjeta(mundo, ruta):
    """El flujo real de Desktop bc804ce: vista previa sin turno + «@revision:<id> sí» con turno."""
    decision_id = _tarjeta_destino(mundo)
    conversacion = f"revision-{decision_id}"
    antes = _huellas(mundo["raiz"])
    previa = _previa(mundo, f"@revision:{decision_id} SANTA ISABEL 585, LAMPA", conversacion)
    assert previa["estado"] == "PREVIEW_PENDIENTE", previa
    assert previa["accion"] == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"
    assert "se recalcula" in previa["mensaje"] and "esta tarjeta se cierra" in previa["mensaje"]
    assert _huellas(mundo["raiz"]) == antes  # la vista previa no escribe
    # Antes: SIN_PREVIEW_PENDIENTE («Nada pendiente de confirmar») y nada aplicado.
    final = _confirmar_con_turno(mundo["raiz"], f"@revision:{decision_id} sí", conversacion=conversacion)
    assert final["estado"] == "EJECUTADA", final
    assert "Ruta recalculada" in final["mensaje"]
    assert final["revision_tarjeta"] == {"decision_id": decision_id, "resuelta": True, "pendientes": [],
                                         "ruta_pendiente": ""}
    assert "ruta_pendiente" not in final
    assert "quedó resuelta" in final["mensaje"]
    assert ruta == [("SANTA ISABEL 585", "LAMPA")]
    assert not [d for d in _pendientes(mundo) if d["decision_id"] == decision_id]
    ledger = json.loads((mundo["actual"] / "decisiones_aplicadas.json").read_text(encoding="utf-8"))
    asiento = ledger["aplicaciones"][-1]
    assert asiento["accion"] == "CORREGIR_DESTINO_OPERACIONAL"
    assert asiento["ruta_operacional"]["estado_ruta"] == "RUTA_CALCULADA"
    assert asiento["conservar_estado_operacional"] is False
    auditoria = json.loads((mundo["actual"] / "acciones_operacionales.json").read_text(encoding="utf-8"))["auditoria"]
    assert auditoria[-1]["accion"] == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"
    assert f"Revisión de Atlas, guía {GUIA}" in json.dumps(auditoria[-1], ensure_ascii=False)
    assert vp.leer_propuesta(mundo["raiz"], "JAVIER_DESKTOP", SESION, conversacion) is None


def test_cancelar_tarjeta_por_el_canal_desktop_descarta_la_propuesta(mundo, ruta):
    decision_id = _tarjeta_destino(mundo)
    conversacion = f"revision-{decision_id}"
    _previa(mundo, f"@revision:{decision_id} SANTA ISABEL 585, LAMPA", conversacion)
    antes = _huellas(mundo["raiz"])
    r = _previa(mundo, f"@revision:{decision_id} no", conversacion)
    assert r["estado"] == "CANCELADA", r
    assert vp.leer_propuesta(mundo["raiz"], "JAVIER_DESKTOP", SESION, conversacion) is None
    assert _huellas(mundo["raiz"]) == antes and ruta == []


def test_si_sin_propuesta_explica_que_falta_y_no_aplica_nada(mundo, ruta):
    decision_id = _tarjeta_destino(mundo)
    antes = _huellas(mundo["raiz"])
    r = _confirmar_con_turno(mundo["raiz"], f"@revision:{decision_id} sí", conversacion=f"revision-{decision_id}")
    assert r["estado"] == "SIN_PREVIEW_PENDIENTE" and r["aplicado"] is False
    assert r["mensaje"].startswith("No se aplicó ningún cambio")
    assert "varios lugares dispersos" in r["mensaje"] and "calle, número y comuna" in r["mensaje"]
    assert r["revision_tarjeta"]["resuelta"] is False
    assert _huellas(mundo["raiz"]) == antes and ruta == []


def test_ruta_que_sigue_sin_calcularse_explica_lo_que_falta(mundo, monkeypatch):
    import atlas_core.destino_operacional as destino_modulo
    monkeypatch.setattr(destino_modulo, "calcular_ruta_operacional", lambda *a, **k: {
        "estado_ruta": "PENDIENTE", "motivo": "GEOCODIFICACION_CONTRADICE_COMUNA_CONFIRMADA",
        "comuna_resuelta": "Santiago"})
    decision_id = _tarjeta_destino(mundo)
    b1 = _operador(mundo["raiz"])
    assert b1.atender("t", f"@revision:{decision_id} SANTA ISABEL 585 SANTIAGO LAMPA")["estado"] == "PREVIEW_PENDIENTE"
    final = b1.atender("t", f"@revision:{decision_id} sí")
    assert final["estado"] == "EJECUTADA", final
    # Nunca «ruta recalculada» ni «resuelta» a secas: la causa y qué hacer.
    assert "se ubicó en Santiago y no en LAMPA" in final["ruta_pendiente"]
    assert "la ruta no se pudo calcular" in final["mensaje"] and "sin km" in final["mensaje"]
    tarjeta = final["revision_tarjeta"]
    restantes = [d for d in _pendientes(mundo) if d["documento"]["archivo"] == ARCHIVO]
    # Política 2B: no se repregunta una dirección confirmada; la causa no se oculta.
    assert not restantes
    assert tarjeta["resuelta"] is True and tarjeta["ruta_pendiente"]
    assert "la ruta sigue pendiente" in final["mensaje"]


def test_lote_de_ficha_dice_si_la_ruta_no_se_calculo(mundo, monkeypatch):
    import atlas_core.destino_operacional as destino_modulo
    from atlas_core.edicion_ficha_b1 import codificar_lote
    monkeypatch.setattr(destino_modulo, "calcular_ruta_operacional", lambda *a, **k: {
        "estado_ruta": "PENDIENTE", "motivo": "MULTIPLES_UBICACIONES_DISPERSAS(2)"})
    _tarjeta_destino(mundo)
    b1 = _operador(mundo["raiz"])
    lote = codificar_lote([{"archivo": ARCHIVO, "numero_guia": GUIA, "campo": "direccion_entrega", "valor": "CAMINO A MELIPILLA 1O800"},
                           {"archivo": ARCHIVO, "numero_guia": GUIA, "campo": "localidad_entrega", "valor": "MAIPU"}])
    assert b1.atender("f", lote)["estado"] == "PREVIEW_PENDIENTE"
    final = b1.atender("f", "sí")
    assert final["estado"] == "EJECUTADA", final
    assert "se recalcularon el viaje, la ruta" not in final["mensaje"]
    assert f"la ruta de la guía {GUIA} no se pudo calcular" in final["mensaje"]
    assert final["resultado"]["rutas_pendientes"][0]["numero_guia"] == GUIA


def test_con_ruta_calculada_la_tarjeta_conserva_el_estado_como_antes(mundo, monkeypatch):
    import atlas_core.destino_operacional as destino_modulo
    monkeypatch.setattr(destino_modulo, "calcular_ruta_operacional", lambda *a, **k: pytest.fail("no recalcular"))
    decision_id = _tarjeta_destino(mundo, con_ruta=True)
    b1 = _operador(mundo["raiz"])
    previa = b1.atender("t", f"@revision:{decision_id} el destino es SANTA ISABEL 585, LAMPA")
    assert previa["preview"]["parametros"]["conservar_estado"] is True


def test_b1_principal_resuelve_la_tarjeta(mundo, ruta):
    decision_id = _tarjeta_destino(mundo)
    b1 = _operador(mundo["raiz"])
    assert b1.atender("p", f"el destino de la guía {GUIA} es SANTA ISABEL 585, LAMPA")["estado"] == "PREVIEW_PENDIENTE"
    final = b1.atender("p", "sí")
    assert final["estado"] == "EJECUTADA", final
    assert "revision_tarjeta" not in final  # fuera de una tarjeta, la respuesta no cambia
    assert not [d for d in _pendientes(mundo) if d["decision_id"] == decision_id]


def test_ficha_explica_cada_revision_pendiente(mundo):
    from atlas_core.ficha_consulta_b1 import construir_ficha
    decision_id = _tarjeta_destino(mundo)
    ficha = construir_ficha("GUIA", GUIA, filas=_filas(mundo["dataset"]), viajes=[], decisiones=_pendientes(mundo))
    guia = next(g for g in ficha["ficha"]["guias"] if g["documento"]["numero_guia"] == GUIA)
    assert guia["revisiones_pendientes"] == 1
    revision = guia["revisiones"][0]
    assert revision["decision_id"] == decision_id and revision["tipo"] == "DESTINO_NO_RESUELTO"
    assert revision["valor_documental"] == LEIDO
    assert "varios lugares dispersos" in revision["explicacion"]


def test_explicar_revision_sin_motivo_conocido_no_falla():
    assert "Guía 1" in explicar_revision({"tipo": "OTRA_COSA", "campo": "x", "documento": {"numero_guia": "1"}})
