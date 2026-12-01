"""Regresiones sintéticas para materiales largos de B1, sin datos productivos."""
import pytest

from atlas_core.b1_operador import ErrorContratoInterpretacion, interpretar_determinista
from atlas_core.campos_documentales import MAXIMO_MATERIAL, _material_documental_valido
from atlas_core.edicion_ficha_b1 import codificar_lote
from tests.test_b1_corregir_material import guia, _fila  # noqa: F401
from tests.test_b1_material_faltante import sin_material  # noqa: F401
from tests.test_acciones_operacionales import entorno  # noqa: F401

PARTES = [f"B HORMIGON {d}MM {l}M A630-420H (N)" for d, l in
          [(8, 6), (10, 12), (12, 6), (16, 12), (18, 9), (22, 12), (25, 8), (32, 12)]]

@pytest.mark.parametrize("separador", [", ", " | ", "\n"])
@pytest.mark.parametrize("entrada", ["natural", "ficha"])
def test_ocho_descripciones_completas_en_preview_y_confirmacion(guia, separador, entrada):
    material = separador.join(PARTES)
    esperado = " | ".join(PARTES) if separador == "\n" else material
    assert len(material) > 200
    b1 = guia["b1"]
    if entrada == "natural":
        texto = f"El material de la guía 500001 es {material}"
    else:
        texto = codificar_lote([{"archivo": "500001.jpeg", "numero_guia": "500001",
                                  "campo": "descripcion_material", "valor": material}])
    antes = guia["dataset"].read_bytes()
    preview = b1.atender("prueba", texto)
    assert preview["estado"] == "PREVIEW_PENDIENTE", preview
    assert esperado in str(preview)
    assert guia["dataset"].read_bytes() == antes
    resultado = b1.atender("prueba", "sí")
    assert resultado["estado"] == "EJECUTADA", resultado
    fila = _fila(guia)
    assert fila["descripcion_material"] == esperado
    assert fila["tipo_carga"] == "BARRAS"

@pytest.mark.parametrize("valor", ["sí", "NO", "OK", "12345", "BARRAS\x00", "BARRAS\t12MM"])
def test_valores_ambiguos_o_control_rechazados(guia, valor):
    assert not _material_documental_valido(valor)
    r = guia["b1"].atender("prueba", codificar_lote([{"archivo": "500001.jpeg", "numero_guia": "500001", "campo": "descripcion_material", "valor": valor}]))
    assert r["estado"] == "RECHAZADA", r
    assert guia["b1"].pendiente("prueba") is None

def test_limites_y_otros_campos_no_se_amplian(guia):
    assert not _material_documental_valido("BARRAS " + "A" * MAXIMO_MATERIAL)
    with pytest.raises(ErrorContratoInterpretacion):
        interpretar_determinista("El material de la guía 500001 es sí")
    capa = guia["b1"].capa
    r = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": "500001", "campo": "cliente", "valor": "A" * 201}, actor="B1", origen="B1")
    assert r["estado"] == "RECHAZADA", r

@pytest.mark.parametrize("valor", ["BARRAS | rm -rf /", "BARRAS | python.exe", "BARRAS\x00 12MM"])
def test_lenguaje_natural_rechaza_comandos_y_controles(guia, valor):
    r = guia["b1"].atender("prueba", f"El material de la guía 500001 es {valor}")
    assert r["estado"] == "RECHAZADA", r
    assert guia["b1"].pendiente("prueba") is None

def test_longitud_maxima_material_y_controles_ficha(guia):
    b1 = guia["b1"]
    for valor in ("BARRAS " + "A" * MAXIMO_MATERIAL, "BARRAS\x00 12MM"):
        r = b1.atender("prueba", codificar_lote([{"archivo": "500001.jpeg", "numero_guia": "500001", "campo": "descripcion_material", "valor": valor}]))
        assert r["estado"] == "RECHAZADA", r
        assert b1.pendiente("prueba") is None
