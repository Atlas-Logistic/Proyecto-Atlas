"""P-026 (guía 493836) -- una fecha de emisión truncada sin consenso focal ya
no aborta la lectura de toda la guía. La guía entra con su folio y demás
campos, la fecha queda vacía con FECHA_EMISION_ILEGIBLE, la evidencia focal
se persiste y Revisión publica una tarjeta FECHA_SOSPECHOSA (FECHA_NO_LEIDA)
que se resuelve con B1. Sólo datos sintéticos."""
from __future__ import annotations

import json
from unittest.mock import Mock

import pytest

from atlas_core import procesamiento_masivo
from atlas_core.alertas_fecha import MOTIVO_FECHA_NO_LEIDA, actualizar_alertas, alerta_fecha, fecha_no_leida
from atlas_core.b1_operador import OperadorB1, explicar_revision
from atlas_core.ocr import BloqueOCR
from atlas_core.ocr_manual import RapidOCRManualProvider
from atlas_core.procesamiento_masivo import MotivoRevisionDocumento, procesar_archivo
from tests.test_acciones_operacionales import _fila, entorno  # noqa: F401 -- fixture compartida
from tests.test_b1_fecha_emision import _bandeja, _escribir, _fila_guia, _filas, _ledger, _sha

GUIA = "493836"
ARCHIVO = f"{GUIA}.jpeg"


def bloque(texto, x=0, y=0, w=100, h=20):
    return BloqueOCR(texto, ((x, y), (x + w, y), (x + w, y + h), (x, y + h)), .95)


def lectura(texto, variante, confianza=.92):
    return {"texto": texto, "confianza": confianza, "variante": variante}


def _proveedor_sin_consenso(monkeypatch, extra=()):
    """Proveedor manual real; sólo el worker OCR está simulado (493836:
    las relecturas focales pierden el «6» y leen 1-12-2026)."""
    p = RapidOCRManualProvider()
    bloques = [bloque("FECHADEEMISION"), bloque("1-12-202", 150, 0, 70), *extra]

    def comando(**kw):
        if kw["op"] == "bloques":
            return [[b.bounding_box, b.texto, b.confianza] for b in bloques]
        assert kw["op"] == "focal_linea"
        return {"recorte": kw["caja"], "lecturas": [lectura("1-12-2026", "G"), lectura("1-12-2026", "B", .91)]}
    monkeypatch.setattr(p, "_comando", comando)
    return p


# ------------------------------------------------------------ proveedor


def test_sin_consenso_no_aborta_descarta_la_fecha_y_conserva_el_resto(monkeypatch):
    p = _proveedor_sin_consenso(monkeypatch, extra=[bloque("GUIA DE DESPACHO", 0, 60), bloque("493836", 150, 60)])
    textos = p.leer_texto("493836.jpeg")
    assert "1-12-202" not in textos and "1-12-2026" not in textos
    assert {"FECHA DE EMISION", "GUIA DE DESPACHO", "493836"} <= set(textos)
    evidencia = p.fecha_emision_sin_consenso("493836.jpeg")
    assert evidencia["estado"] == "SIN_CONSENSO" and evidencia["original"] == "1-12-202"
    assert [l["texto"] for l in evidencia["lecturas_focales"]] == ["1-12-2026", "1-12-2026"]
    assert "recorte" not in evidencia
    assert p.fecha_emision_sin_consenso("otra.jpeg") is None
    p.cerrar()
    assert p.fecha_emision_sin_consenso("493836.jpeg") is None


# ------------------------------------------------------------ procesar_archivo


def _datos_guia():
    return {
        "número de guía": GUIA, "número de transporte": "0000376565", "cliente": "COMERCIAL PRUEBA SPA",
        "obra destino": "OBRA DE PRUEBA", "chofer": "CHOFER DE PRUEBA", "RUT del cliente": "11.111.111-1",
        "RUT del chofer": "11.111.111-1", "patente del tracto": "AB1234", "patente del carro": "CD5678",
    }


def test_guia_entra_con_folio_y_fecha_en_revision_con_evidencia(tmp_path, monkeypatch):
    p = _proveedor_sin_consenso(monkeypatch, extra=[bloque("FECHA SALIDA", 0, 90), bloque("16-12-2026", 150, 90)])
    monkeypatch.setattr(procesamiento_masivo, "extraer_datos", Mock(return_value=_datos_guia()))
    imagen = tmp_path / ARCHIVO
    imagen.write_bytes(b"\xff\xd8 sintetica \xff\xd9")

    resultado = procesar_archivo(imagen, proveedor=p)

    assert resultado["numero_guia"] == GUIA and resultado["numero_transporte"] == "0000376565"
    # Nunca la fecha de salida ni una fecha adivinada por la relectura genérica.
    assert resultado["fecha"] == "No encontrado"
    assert MotivoRevisionDocumento.FECHA_EMISION_ILEGIBLE.value in resultado["motivos_revision_documento"]
    assert resultado["indicador_revision"] == "REVISAR"
    metricas = json.loads(resultado["metricas_procesamiento_json"])
    assert metricas["fecha_emision_sin_consenso"]["estado"] == "SIN_CONSENSO"
    assert metricas["fecha_emision_sin_consenso"]["lecturas_focales"]


def test_proveedor_sin_la_consulta_no_cambia_la_fecha(tmp_path, monkeypatch):
    """PULL y Mock: sólo el proveedor manual responde una evidencia."""
    monkeypatch.setattr(procesamiento_masivo, "leer_texto_imagen", Mock(return_value=["FECHA DE EMISION 11-08-2026"]))
    monkeypatch.setattr(procesamiento_masivo, "leer_bloques_imagen", Mock(return_value=[]))
    monkeypatch.setattr(procesamiento_masivo, "extraer_datos", Mock(return_value=_datos_guia()))
    resultado = procesar_archivo(tmp_path / "guia.jpg")
    assert resultado["fecha"] == "11-08-2026"
    assert "FECHA_EMISION_ILEGIBLE" not in resultado["motivos_revision_documento"]


# ------------------------------------------------------------ tarjeta


def _fila_sin_fecha(**extra):
    base = {"archivo": ARCHIVO, "numero_guia": GUIA, "numero_transporte": "0000376565", "fecha": "No encontrado",
            "estado_procesamiento": "OK", "motivos_revision_documento": "FECHA_EMISION_ILEGIBLE",
            "fecha_ingesta_utc": "2026-12-16T19:19:53+00:00",
            "metricas_procesamiento_json": json.dumps({"fecha_emision_sin_consenso": {
                "estado": "SIN_CONSENSO", "original": "1-12-202", "lecturas_focales": [{"texto": "1-12-2026"}]}})}
    base.update(extra)
    return base


def test_tarjeta_fecha_no_leida_con_evidencia_y_sin_valor_propuesto():
    decisiones = actualizar_alertas([_fila_sin_fecha()], [], [])
    assert len(decisiones) == 1
    d = decisiones[0]
    assert d["tipo"] == "FECHA_SOSPECHOSA" and d["motivos"] == [MOTIVO_FECHA_NO_LEIDA]
    assert d["campo"] == "fecha" and d["valor_normalizado"] == ""
    assert d["acciones_permitidas"] == ["POSPONER"]
    assert any(e.get("tipo") == "RELECTURA_FOCAL_SIN_CONSENSO" for e in d["evidencias"])
    assert "fecha de emisión" in explicar_revision(d)


@pytest.mark.parametrize("cambios", [
    {"fecha": "16-12-2026", "motivos_revision_documento": ""},               # ya corregida
    {"estado_procesamiento": "ERROR"},                                       # sin lectura: Fase 2
    {"numero_guia": "No encontrado"},                                        # sin folio: Fase 2
    {"motivos_revision_documento": "", "fecha_ingesta_utc": "2026-10-21"},  # histórica, antes del corte
])
def test_sin_tarjeta_de_fecha_no_leida(cambios):
    assert fecha_no_leida(_fila_sin_fecha(**cambios)) is None


def test_sin_motivo_pero_ingresada_desde_el_corte_tambien_pregunta():
    assert fecha_no_leida(_fila_sin_fecha(motivos_revision_documento="", fecha_ingesta_utc="2026-11-10"))


# ------------------------------------------------------------ B1 de punta a punta


@pytest.fixture
def con_fecha_ilegible(entorno):
    filas = [f for f in _filas(entorno) if f["numero_guia"] not in {"500001", "500002"}]
    filas.append(_fila(GUIA, fecha="No encontrado", indicador_revision="REVISAR",
                       motivos_revision_documento="FECHA_EMISION_ILEGIBLE",
                       fecha_ingesta_utc="2026-12-16T19:19:53+00:00",
                       metricas_procesamiento_json=_fila_sin_fecha()["metricas_procesamiento_json"]))
    _escribir(entorno, filas)
    original = entorno["raiz"] / ARCHIVO
    original.write_bytes(b"\xff\xd8 original sintetico \xff\xd9")
    entorno.update(original=original)
    return entorno


def test_b1_desde_la_tarjeta_escribe_la_fecha_y_la_tarjeta_se_retira(con_fecha_ilegible):
    from atlas_core.revalidacion_documental import reconciliar_bandeja_decisiones
    e = con_fecha_ilegible
    original = _sha(e["original"])
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"], guias_objetivo={GUIA})
    tarjetas = [d for d in _bandeja(e) if d.get("tipo") == "FECHA_SOSPECHOSA"]
    assert len(tarjetas) == 1 and tarjetas[0]["motivos"] == [MOTIVO_FECHA_NO_LEIDA]

    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    previo = b1.atender("p026", f"@revision:{tarjetas[0]['decision_id']} la fecha es 16-12-2026")
    assert previo["estado"] == "PREVIEW_PENDIENTE", previo
    assert _fila_guia(e, GUIA)["fecha"] == "No encontrado"  # la vista previa no escribe
    confirmado = b1.atender("p026", "si")
    assert confirmado["estado"] == "EJECUTADA", confirmado

    fila = _fila_guia(e, GUIA)
    assert fila["fecha"] == "16-12-2026"
    assert json.loads(fila["metricas_procesamiento_json"])["fecha_emision_sin_consenso"]  # evidencia conservada
    assert _sha(e["original"]) == original
    assert any(a.get("campo") == "fecha" and a.get("valor_corregido") == "16-12-2026" for a in _ledger(e))
    assert alerta_fecha(fila, _ledger(e)) is None
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"], guias_objetivo={GUIA})
    assert not any(d.get("tipo") == "FECHA_SOSPECHOSA" for d in _bandeja(e))


def test_tras_corregir_la_fecha_el_motivo_documental_se_retira(con_fecha_ilegible):
    from atlas_core.revalidacion_documental import reconciliar_bandeja_decisiones
    e = con_fecha_ilegible
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"], guias_objetivo={GUIA})
    tarjeta = next(d for d in _bandeja(e) if d.get("tipo") == "FECHA_SOSPECHOSA")
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    b1.atender("p026m", f"@revision:{tarjeta['decision_id']} la fecha es 16-12-2026")
    assert b1.atender("p026m", "si")["estado"] == "EJECUTADA"
    fila = _fila_guia(e, GUIA)
    assert "FECHA_EMISION_ILEGIBLE" not in fila["motivos_revision_documento"], fila["motivos_revision_documento"]
    assert fila["indicador_revision"] == "OK", fila
