"""P0 04/12/2026: corrección de RUT confirmada sin resultado visible.

Caso real (transporte 0000373363, guías 492407/492408): la ficha B1 corrigió
chofer y RUT de la guía con «Chofer ausente»; la otra guía ya tenía ese
chofer y ese RUT (leído sin puntos), por lo que Desktop no la envió. El
dataset quedó bien, pero el viaje siguió mostrando los dos RUT y los motivos
CONFLICTO_RUT_CHOFER y documento en revisión: la acción de identidad de
chofer no regeneraba el reporte, y el viaje deduplicaba el RUT por texto
literal («15454297-3» y «15.454.297-3» eran dos). Sintético."""
import csv
import json

from atlas_core.edicion_ficha_b1 import codificar_lote
from atlas_core.gestor_viajes import _valores_unicos_rut
from tests.test_acciones_operacionales import _escribir_dataset, _fila
from tests.test_edicion_ficha_b1 import CONV, b1, cambio, entorno, filas  # noqa: F401

RUT_OCR = "12345678-5"         # como lo lee el OCR (sin puntos)
RUT_CATALOGO = "12.345.678-5"  # como lo entrega el catálogo / la ficha
RUT_ERRONEO = "1234568-8"


def _viaje_vigente(entorno, transporte="0000900001"):  # noqa: F811
    estado = json.loads((entorno["actual"] / "estado_operacion.json").read_text(encoding="utf-8"))
    ruta = entorno["raiz"] / estado["reporte_vigente"] / "viajes.csv"
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        return next(v for v in csv.DictReader(archivo, delimiter=";") if v["numero_transporte"] == transporte)


def _caso_373363(entorno):  # noqa: F811
    _escribir_dataset(entorno, [
        _fila("500001", rut_chofer=RUT_OCR, indicador_revision="OK"),
        _fila("500002", chofer="No encontrado", rut_chofer=RUT_ERRONEO, indicador_revision="REVISAR",
              motivos_revision_documento="CHOFER_AUSENTE"),
    ])


def test_rut_confirmado_desde_la_ficha_queda_visible_en_el_viaje(entorno, b1):  # noqa: F811
    _caso_373363(entorno)
    # «Aplicar a todas las guías»: Desktop sólo envía la guía que difiere
    # (la 500001 ya tiene ese chofer y ese RUT, sin formato).
    r = b1.atender(CONV, codificar_lote([cambio("500002", "chofer", "LUIS REYES"),
                                         cambio("500002", "rut_chofer", RUT_CATALOGO)]))
    assert r["estado"] == "PREVIEW_PENDIENTE", r
    assert [c["accion"] for c in r["preview"]["cambios"]] == ["DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER"]
    r = b1.atender(CONV, "sí")
    assert r["estado"] == "EJECUTADA", r

    guias = filas(entorno)
    assert {g: guias[g]["chofer"] for g in ("500001", "500002")} == {"500001": "LUIS REYES", "500002": "LUIS REYES"}
    assert guias["500002"]["rut_chofer"] == RUT_CATALOGO and guias["500001"]["rut_chofer"] == RUT_OCR
    assert guias["500002"]["indicador_revision"] == "OK"
    assert "CHOFER_AUSENTE" not in guias["500002"]["motivos_revision_documento"]

    # El reporte que lee Desktop se regeneró UNA vez, después del lote.
    registro = json.loads((entorno["actual"] / "acciones_operacionales.json").read_text(encoding="utf-8"))
    asiento = next(a for a in registro["auditoria"] if a["accion"] == "DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER")
    assert asiento["resultado_publico"]["derivados_lote"]["reporte"]["regenerado"] is True
    viaje = _viaje_vigente(entorno)
    assert viaje["ruts_chofer"] == RUT_CATALOGO
    assert viaje["choferes"] == "LUIS REYES"
    motivos = viaje["motivos_revision"]
    assert "CONFLICTO_RUT_CHOFER" not in motivos and "DOCUMENTO_REQUIERE_REVISION" not in motivos, motivos


def test_identidad_de_chofer_individual_tambien_regenera_el_reporte(entorno):  # noqa: F811
    from atlas_core.acciones_operacionales import CapaAccionesOperacionales
    _caso_373363(entorno)
    capa = CapaAccionesOperacionales(entorno["raiz"])
    p = capa.previsualizar("DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER",
                           {"numero_guia": "500002", "chofer": "LUIS REYES", "rut_chofer": RUT_OCR}, actor="JAVIER")
    assert p["estado"] == "PREVIEW", p
    r = capa.ejecutar(p["token"], actor="JAVIER", confirmado_por="JAVIER")
    assert r["estado"] == "APLICADA", r
    assert r["revalidacion"]["reporte"]["regenerado"] is True
    assert _viaje_vigente(entorno)["ruts_chofer"] == RUT_CATALOGO


def test_el_viaje_publica_un_rut_por_identidad_sin_importar_formato_ni_orden():
    assert _valores_unicos_rut(["15454297-3", "15.454.297-3"]) == ["15.454.297-3"]
    assert _valores_unicos_rut(["15.454.297-3", "15454297-3"]) == ["15.454.297-3"]
    assert _valores_unicos_rut(["7814310-k", "7.814.310-K"]) == ["7.814.310-K"]
    # RUT distintos siguen siendo dos; ausentes no cuentan; texto sin forma de RUT se compara literal.
    assert _valores_unicos_rut(["1545428-8", "15454297-3", "No encontrado", ""]) == ["1545428-8", "15454297-3"]
    assert _valores_unicos_rut(["sin rut", "SIN RUT", "otro"]) == ["otro", "sin rut"]
