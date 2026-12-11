"""P0 11/12/2026 -- material ausente/incompleto en la guía Mobile 493386.

Imagen original (envío 69efdc62, EBEMA SA): "ALAMBRON 5,5MM AZA 1006 (N)".

1. Ingesta (Mobile y Desktop dan lo mismo, el canal no influye): RapidOCR
   leyó la fila completa como "ALAMBRON5,5MMAZA 1006(N)". La separación
   familia/diámetro de 41006f2 sólo admitía diámetro entero seguido de
   no-letra o SAE, así que la partida se descartaba -> MATERIAL_AUSENTE.
2. La recuperación automática releyó la imagen con el mismo resultado y
   pasó a la relectura focal: en el recorte, RapidOCR entregó la fila
   palabra por palabra ("ALAMBRON", "5,5MM", "AZA", "1006", "(N)") y las
   cuatro variantes coincidieron en "ALAMBRON" sola. Se publicó como
   RECUPERADO y la guía quedó OK con un material incompleto. Mismo defecto
   en las relecturas focales reales 482341/482342/482953/482995/483576/
   484945/488503: una lectura partida nunca se publica como material.

Las líneas OCR de este archivo son las reales de la traza del 11/12.
"""
from __future__ import annotations

import json

import pytest

from atlas_core.procesamiento_masivo import extraer_descripcion_material
from atlas_core.revalidacion_documental import (
    METODO_RELECTURA_FOCAL_DESCRIPCION,
    _lectura_focal_fragmentada,
    _material_focal_sin_detalle,
)
from tests.test_material_descripcion_focal_474993 import (
    COLADAS,
    GUIA,
    MATERIAL,
    _entorno,
    _leer,
    _Proveedor,
    _reprocesar,
    _trazas_focales,
)

# Fragmento real de la traza OCR completa de 493386 (encabezado truncado
# "CODI" incluido, tal como lo leyó RapidOCR).
LINEAS_493386 = [
    "Nro.TRANSPORTE", "0000375724", "EMPRESATRANSPORTE", "TRANSPORTES MBT SPA",
    "CANTIDAD", "CODI", "UNIDAD", "PRECIO", "VALOR", "DESCRIPCION",
    "28.058108000616", "KG", "0,63", "17.677",
    "ALAMBRON5,5MMAZA 1006(N)",
    "Coladas:2618144902,2618147602,2618148302",
    "DESPACHO", "ROMANA", "1", "DIC202", "—12-26", "EBEMA S.A",
    "Tara:14.750,000 PesoBruto:42.808,000",
    "TIPODEDOCUMENTO", "FOLIO", "FECHA", "MOTIVO", "VALORTOTAL:17.677",
]

# Lectura focal real (variante borde_0.05_original) de 493386.
FOCAL_FRAGMENTADA_493386 = [
    "08000616", "ALAMBRON", "5,5MM", "AZA", "1006", "(N)",
    "Coladas:", "2618144902,2618147602,2618148302",
]


# --- 1. extractor de la ingesta ---

def test_493386_alambron_pegado_a_diametro_decimal_y_marca_se_conserva():
    assert extraer_descripcion_material(LINEAS_493386) == "ALAMBRON 5,5MMAZA 1006(N)"


@pytest.mark.parametrize("linea,esperado", [
    ("ALAMBRON5,5MMAZA 1006(N)", "ALAMBRON 5,5MMAZA 1006(N)"),
    ("ALAMBRON11,5MMAZA1006(N)", "ALAMBRON 11,5MMAZA1006(N)"),
    ("ALAMBRON8MMAZA 1006(N)", "ALAMBRON 8MMAZA 1006(N)"),
    ("ALAMBRON5.5MM AZA 1006 (N)", "ALAMBRON 5.5MM AZA 1006 (N)"),
    # Formas ya cubiertas antes: el resultado no cambia.
    ("ALAMBRON 5,5MMAZA 1006(N)", "ALAMBRON 5,5MMAZA 1006(N)"),
    ("ALAMBRON 11,5MM AZA 1006 (N)", "ALAMBRON 11,5MM AZA 1006 (N)"),
    ("ALAMBRON6MMSAE1005（I)", "ALAMBRON 6MM SAE1005（I)"),
    ("B HORMIGON10MM 6M A630-420H (N)", "B HORMIGON 10MM 6M A630-420H (N)"),
])
def test_alambron_pegado_al_diametro(linea, esperado):
    assert extraer_descripcion_material(["DESCRIPCION", linea, "Coladas: 2618144902"]) == esperado


@pytest.mark.parametrize("linea", [
    "XALAMBRON5,5MMAZA",        # la familia no empieza la palabra
    "ALAMBRONAZA 1006",         # sin diámetro: no se inventa límite
    "DESPACHO ROMANA",
])
def test_sin_familia_ni_diametro_no_se_inventa_material(linea):
    assert extraer_descripcion_material(["DESCRIPCION", linea]) == ""


# --- 2. relectura focal: la familia sola no es un material ---

@pytest.mark.parametrize("material,sin_detalle", [
    ("ALAMBRON", True),
    ("HORMIGON", True),
    ("B HORMIGON", True),
    ("ROLLO HORMIGON", True),
    ("B HORMIGON 25MM 6M A630-420H (N) | HORMIGON", True),
    ("ALAMBRON 5,5MM AZA 1006 (N)", False),
    ("B HORMIGON 25MM", False),
    ("CHATARRA C PESADA PARA PROCESAR", False),
    ("SAFEROCK", False),
])
def test_material_focal_sin_detalle(material, sin_detalle):
    assert _material_focal_sin_detalle(material) is sin_detalle


# Lecturas focales reales (variante 0 de cada traza focal_material) que se
# publicaron como RECUPERADO con sólo un pedazo de la fila.
FOCALES_TRUNCADAS_REALES = {
    "482341": ["B", "HORMIGON", "8MM", "12M A630-420H", "(N)", "Coladas:", "2617986602"],
    "483576": ["B HORMIGON 25MM", "9MA630-420H", "(N)", "Coladas: 2617726702", "(N)", "2617989602,2617989702", "Coladas:"],
    "488503": ["HORMIGON", "16MM", "12M", "A630-420H", "(N)", "Coladas:", "2618042002"],
    "493386": FOCAL_FRAGMENTADA_493386,
}
# Lecturas focales reales de fila completa (con "(N)" suelto): no son fragmentos.
FOCALES_COMPLETAS_REALES = {
    "474993": [MATERIAL, COLADAS],
    "483552": ["HORMIGON 22MM12K A630-420H", "(N)", "coladas:", "2617812302.2617812402"],
    "484293": ["BHORMIG0N 18MM6MA630-420H", "（N)", "coladas:", "2618006302.2618006502"],
}


@pytest.mark.parametrize("guia", sorted(FOCALES_TRUNCADAS_REALES))
def test_lectura_focal_fragmentada_real(guia):
    assert _lectura_focal_fragmentada(FOCALES_TRUNCADAS_REALES[guia]) is True


@pytest.mark.parametrize("guia", sorted(FOCALES_COMPLETAS_REALES))
def test_lectura_focal_completa_no_es_fragmento(guia):
    assert _lectura_focal_fragmentada(FOCALES_COMPLETAS_REALES[guia]) is False


@pytest.mark.parametrize("guia", sorted(FOCALES_TRUNCADAS_REALES))
def test_focal_truncada_real_no_publica_material(tmp_path, guia):
    raiz = _entorno(tmp_path)
    resultado = _reprocesar(raiz, _Proveedor(lambda variante, ancho: list(FOCALES_TRUNCADAS_REALES[guia])))
    assert resultado["aplicado"] is False
    assert resultado["detalle_focal"] == "LECTURA_FOCAL_FRAGMENTADA"
    fila = _leer(raiz)[GUIA]
    assert fila["descripcion_material"] == ""
    assert fila["motivos_revision_documento"] == "MATERIAL_AUSENTE"


def test_484945_familia_sola_antes_de_coladas_se_abstiene(tmp_path):
    """484945: la familia aparece sola justo antes de Coladas (los restos van
    antes): no es fragmento por posición, pero la familia sola no basta."""
    lineas = ["8MM", "16MA630-420H", "(N)", "HORMIGON", "Coladas:", "2618081802.2618081902"]
    raiz = _entorno(tmp_path)
    resultado = _reprocesar(raiz, _Proveedor(lambda variante, ancho: list(lineas)))
    assert resultado["aplicado"] is False
    assert resultado["detalle_focal"] == "LECTURA_FOCAL_FAMILIA_SIN_DETALLE"
    assert _leer(raiz)[GUIA]["motivos_revision_documento"] == "MATERIAL_AUSENTE"


def test_493386_focal_fragmentada_se_abstiene_y_conserva_material_ausente(tmp_path):
    raiz = _entorno(tmp_path)
    proveedor = _Proveedor(lambda variante, ancho: list(FOCAL_FRAGMENTADA_493386))

    resultado = _reprocesar(raiz, proveedor)

    assert resultado["aplicado"] is False
    assert resultado["motivo"] == "MATERIAL_NO_RECUPERABLE_TRAS_REPROCESO"
    assert resultado["detalle_focal"] == "LECTURA_FOCAL_FRAGMENTADA"
    fila = _leer(raiz)[GUIA]
    assert fila["descripcion_material"] == ""
    assert fila["motivos_revision_documento"] == "MATERIAL_AUSENTE"
    assert METODO_RELECTURA_FOCAL_DESCRIPCION not in fila["metodos_recuperacion_documento"]
    (traza,) = _trazas_focales(raiz)
    contenido = json.loads(traza.read_text(encoding="utf-8"))
    assert contenido["resultado"] == "ABSTENCION"
    # La evidencia leída queda en la traza: cada variante extrajo sólo la familia.
    assert {l["material"] for l in contenido["lecturas"]} == {"ALAMBRON"}


def test_493386_relectura_completa_recupera_sin_focal(tmp_path):
    """Con el extractor corregido la relectura completa de la imagen ya trae
    la partida: no se llega a la lectura focal."""
    raiz = _entorno(tmp_path)
    proveedor = _Proveedor(completo=LINEAS_493386)

    resultado = _reprocesar(raiz, proveedor)

    assert resultado["aplicado"] is True
    assert resultado["descripcion_material"] == "ALAMBRON 5,5MMAZA 1006(N)"
    assert proveedor.recortes == []
    assert _trazas_focales(raiz) == []
    fila = _leer(raiz)[GUIA]
    assert "MATERIAL_AUSENTE" not in fila["motivos_revision_documento"]
    assert fila["tipo_carga"] != "NO DETERMINADO"


def test_focal_con_fila_completa_sigue_recuperando(tmp_path):
    raiz = _entorno(tmp_path)
    resultado = _reprocesar(raiz, _Proveedor(lambda variante, ancho: [MATERIAL, COLADAS]))
    assert resultado["aplicado"] is True
    assert resultado["descripcion_material"] == MATERIAL
