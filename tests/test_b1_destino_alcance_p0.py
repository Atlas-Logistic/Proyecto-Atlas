"""P0 02/12/2026: B1 corrige el DESTINO de varias guías, de un viaje o de un
transporte con la acción oficial (sintético, sin datos productivos).

Frases reales:
* «el destino de la guia 488742, 488744, 488745 es ALBERTO PEPPER 1610, RENCA»
  (identificaba las guías, pero no la acción);
* «el destino del viaje 0000373648 es ALBERTO PEPPER 1610, RENCA» (se leía
  como búsqueda de chofer).
"""
import csv
import json

import pytest

from atlas_core import destino_operacional
from atlas_core.b1_operador import OperadorB1, interpretar_determinista
from atlas_core.decisiones_pendientes import generar_artefacto
from atlas_core.destino_alcance_b1 import ErrorAlcanceDestino, interpretar
from atlas_core.procesamiento_masivo import COLUMNAS
from tests.test_acciones_operacionales import _fila, entorno  # noqa: F401 -- fixture

CONV = "destino-alcance"
FRASE_GUIAS = "el destino de la guia 488742, 488744, 488745 es ALBERTO PEPPER 1610, RENCA"
FRASE_VIAJE = "el destino del viaje 0000373648 es ALBERTO PEPPER 1610, RENCA"
VIAJE = "0000373648"


@pytest.fixture
def caso(entorno, monkeypatch):  # noqa: F811
    """Transporte real 0000373648 (variantes del mismo destino y una
    geocodificación errónea sin número) y un viaje con dos entregas reales."""
    filas = [
        _fila("488742", numero_transporte=VIAJE, despachar_a_crudo="ALBERTO PEPPER 1610 RENCA SANTIAGO",
              localidad_entrega="Renca"),
        _fila("488743", numero_transporte=VIAJE, despachar_a_crudo="Pasaje Alberto Villar, Renca, RM, Chile",
              localidad_entrega="Renca"),
        _fila("488744", numero_transporte=VIAJE, despachar_a_crudo="ALBERTO PEPPER 1610 RENCA SANTIAGO",
              localidad_entrega="Renca"),
        _fila("488745", numero_transporte=VIAJE, despachar_a_crudo="ALBERTO PEPPER 1610, RENCA, CHILE",
              localidad_entrega="RENCA"),
        _fila("500010", numero_transporte="0000900002", despachar_a_crudo="AV MATTA 100 SANTIAGO",
              localidad_entrega="SANTIAGO"),
        _fila("500011", numero_transporte="0000900002", despachar_a_crudo="CAMINO LO RUIZ 2901 RENCA",
              localidad_entrega="RENCA"),
    ]
    with entorno["dataset"].open("w", newline="", encoding="utf-8-sig") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";")
        escritor.writeheader()
        escritor.writerows(filas)
    generar_artefacto(ruta_dataset=entorno["dataset"], carpeta_catalogos=entorno["cat"], decisiones=[])
    monkeypatch.setattr(destino_operacional, "calcular_ruta_operacional", lambda fila, direccion, comuna, **_: {
        "estado_ruta": destino_operacional.RUTA_CALCULADA, "distancia_km": "6.8", "duracion_min": "11",
        "proveedor_ruta": "PRUEBA", "comuna": comuna})
    return {**entorno, "b1": OperadorB1(entorno["raiz"], usuario="JAVIER_DESKTOP")}


def _destinos(caso):
    ledger = json.loads((caso["actual"] / "decisiones_aplicadas.json").read_text(encoding="utf-8"))["aplicaciones"]
    return {a["documento"]["numero_guia"]: a["destino_operacional"] for a in ledger
            if a.get("tipo") == destino_operacional.TIPO}


def _auditoria(caso):
    ruta = caso["actual"] / "acciones_operacionales.json"
    return json.loads(ruta.read_text(encoding="utf-8")).get("auditoria", []) if ruta.exists() else []


def _guias_tabla(respuesta):
    return [fila[0] for fila in respuesta["tablas"][0]["filas"]]


# ------------------------------------------------------------ frases reales


def test_frase_real_varias_guias_preview_y_confirmacion(caso):
    alcance = interpretar(FRASE_GUIAS)
    assert (alcance.guias, alcance.transportes, alcance.direccion, alcance.comuna) == (
        ["488742", "488744", "488745"], [], "ALBERTO PEPPER 1610", "RENCA")
    b1 = caso["b1"]
    assert b1.consultar(FRASE_GUIAS) ["estado"] == "RECHAZADA"  # SOLO CONSULTA
    assert b1.consultar(FRASE_GUIAS, derivar_operacionales=True) == {"estado": "REQUIERE_OPERADOR"}
    antes = caso["dataset"].read_bytes()
    preview = b1.atender(CONV, FRASE_GUIAS)
    assert preview["estado"] == "PREVIEW_PENDIENTE", preview
    assert _guias_tabla(preview) == ["488742", "488744", "488745"]
    assert all(fila[3] == "ALBERTO PEPPER 1610 · RENCA" for fila in preview["tablas"][0]["filas"])
    assert "488743" in preview["mensaje"] and "No cambian" in preview["mensaje"]
    assert preview["preview"]["alcance"] == {"guias": ["488742", "488744", "488745"], "transportes": [VIAJE],
                                             "no_incluidas": ["488743"]}
    assert all(c["accion"] == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL" for c in preview["preview"]["cambios"])
    assert caso["dataset"].read_bytes() == antes and _destinos(caso) == {}
    hecho = b1.atender(CONV, "sí")
    assert hecho["estado"] == "EJECUTADA", hecho
    destinos = _destinos(caso)
    assert destinos == {g: {"direccion": "ALBERTO PEPPER 1610", "comuna": "RENCA"}
                        for g in ("488742", "488744", "488745")}
    auditoria = _auditoria(caso)
    assert len(auditoria) == 3 and {a["confirmado_por"] for a in auditoria} == {"JAVIER_DESKTOP"}
    assert {a["accion"] for a in auditoria} == {"DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"}
    # Reenviar la misma frase ya no propone nada.
    assert b1.atender(CONV, FRASE_GUIAS)["estado"] == "SIN_CAMBIOS"


def test_frase_real_viaje_no_es_chofer_y_previsualiza_las_cuatro_guias(caso):
    alcance = interpretar(FRASE_VIAJE)
    assert (alcance.guias, alcance.transportes, alcance.direccion, alcance.comuna) == (
        [], [VIAJE], "ALBERTO PEPPER 1610", "RENCA")
    intencion = interpretar_determinista(FRASE_VIAJE)
    assert intencion is None or intencion.accion != "CHOFER_ASIGNAR_VEHICULO"
    b1 = caso["b1"]
    assert b1.consultar(FRASE_VIAJE, derivar_operacionales=True) == {"estado": "REQUIERE_OPERADOR"}
    preview = b1.atender(CONV, FRASE_VIAJE)
    assert preview["estado"] == "PREVIEW_PENDIENTE", preview
    # 488743 (geocodificada sin número) es el mismo destino que se corrige.
    assert _guias_tabla(preview) == ["488742", "488743", "488744", "488745"]
    assert preview["tablas"][0]["filas"][1][2].startswith("Pasaje Alberto Villar")
    assert b1.atender(CONV, "no")["estado"] == "CANCELADA"
    assert _destinos(caso) == {} and _auditoria(caso) == []


def test_tras_corregir_tres_guias_el_viaje_solo_propone_la_restante(caso):
    b1 = caso["b1"]
    b1.atender(CONV, FRASE_GUIAS)
    assert b1.atender(CONV, "sí")["estado"] == "EJECUTADA"
    preview = b1.atender(CONV, FRASE_VIAJE)
    assert _guias_tabla(preview) == ["488743"]
    assert "Ya tienen ese destino: 488742, 488744, 488745" in preview["mensaje"]
    assert b1.atender(CONV, "sí")["estado"] == "EJECUTADA"
    assert set(_destinos(caso)) == {"488742", "488743", "488744", "488745"}


# ------------------------------------------------------------ destinos distintos


def test_viaje_con_destinos_distintos_no_une_entregas(caso):
    b1 = caso["b1"]
    r = b1.atender(CONV, "el destino del viaje 0000900002 es AV MATTA 100, SANTIAGO")
    assert r["estado"] == "RECHAZADA" and r["codigo"] == "DESTINOS_DISTINTOS_EN_VIAJE"
    assert "500011" in r["mensaje"] and "No se cambió nada" in r["mensaje"]
    filas = {f[0]: f for f in r["tablas"][0]["filas"]}
    assert filas["500011"][3] == "distinto" and filas["500010"][3] != "distinto"
    assert b1.atender(CONV, "sí")["estado"] == "SIN_PREVIEW_PENDIENTE"
    assert _destinos(caso) == {}


def test_guias_nombradas_son_alcance_humano_explicito(caso):
    r = caso["b1"].atender(CONV, "el destino de las guías 500010 y 500011 es AV MATTA 100, SANTIAGO")
    assert r["estado"] == "PREVIEW_PENDIENTE" and _guias_tabla(r) == ["500010", "500011"]


# ------------------------------------------------------------ alcance inválido


@pytest.mark.parametrize("texto, motivo", [
    ("el destino de la guia 488742, 499999 es ALBERTO PEPPER 1610, RENCA", "499999"),
    ("el destino del viaje 0000999999 es ALBERTO PEPPER 1610, RENCA", "0000999999"),
    ("el destino de las guías 488742 y 500010 del viaje 0000373648 es ALBERTO PEPPER 1610, RENCA", "500010"),
])
def test_alcance_invalido_no_deja_nada_pendiente(caso, texto, motivo):
    b1 = caso["b1"]
    b1.atender(CONV, FRASE_VIAJE)  # un preview previo no debe sobrevivir al rechazo
    r = b1.atender(CONV, texto)
    assert r["estado"] == "RECHAZADA" and motivo in r["mensaje"] and "No se cambió nada" in r["mensaje"]
    assert b1.atender(CONV, "sí")["estado"] == "SIN_PREVIEW_PENDIENTE"
    assert _destinos(caso) == {}


def test_transporte_sin_ceros_y_viaje_de_una_guia(caso):
    b1 = caso["b1"]
    r = b1.atender(CONV, "el destino del transporte 373648 es ALBERTO PEPPER 1610, RENCA")
    assert _guias_tabla(r) == ["488742", "488743", "488744", "488745"]
    r = b1.atender(CONV, "cambia la dirección de entrega del viaje de la guía 488744 a ALBERTO PEPPER 1610, RENCA")
    assert r["estado"] == "PREVIEW_PENDIENTE" and _guias_tabla(r) == ["488742", "488743", "488744", "488745"]


def test_guia_singular_sigue_el_camino_individual(caso):
    r = caso["b1"].atender(CONV, "el destino de la guia 488742 es ALBERTO PEPPER 1610, RENCA")
    assert r["estado"] == "PREVIEW_PENDIENTE" and r["accion"] == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"
    # Forma que el camino individual no entendía: va por el lote de una guía.
    r = caso["b1"].atender(CONV, "para la guía 488742 el destino es ALBERTO PEPPER 1610, RENCA")
    assert r["estado"] == "PREVIEW_PENDIENTE" and _guias_tabla(r) == ["488742"]


# ------------------------------------------------------------ interpretación


@pytest.mark.parametrize("texto, guias, transportes, de_viaje, direccion, comuna", [
    (FRASE_GUIAS, ["488742", "488744", "488745"], [], [], "ALBERTO PEPPER 1610", "RENCA"),
    (FRASE_VIAJE, [], [VIAJE], [], "ALBERTO PEPPER 1610", "RENCA"),
    ("corrige el destino de las guías 488742 y 488744 a ALBERTO PEPPER 1610, RENCA",
     ["488742", "488744"], [], [], "ALBERTO PEPPER 1610", "RENCA"),
    ("las guías 488742, 488744 y 488745 van a Alberto Pepper 1610, comuna de Renca",
     ["488742", "488744", "488745"], [], [], "ALBERTO PEPPER 1610", "RENCA"),
    ("el destino del transporte 0000373648 es ALBERTO PEPPER 1610, RENCA", [], [VIAJE], [],
     "ALBERTO PEPPER 1610", "RENCA"),
    ("para el viaje 0000373648 el destino es ALBERTO PEPPER 1610, RENCA", [], [VIAJE], [],
     "ALBERTO PEPPER 1610", "RENCA"),
    ("la dirección de entrega de las guías N° 488742 y la 488744: ALBERTO PEPPER 1610, RENCA",
     ["488742", "488744"], [], [], "ALBERTO PEPPER 1610", "RENCA"),
    ("destino guías 488742, 488744: ALBERTO PEPPER 1610", ["488742", "488744"], [], [], "ALBERTO PEPPER 1610", ""),
    ("cambia la dirección de entrega del viaje de la guía 488744 a ALBERTO PEPPER 1610, RENCA",
     [], [], ["488744"], "ALBERTO PEPPER 1610", "RENCA"),
    ("el destino de la guia 488742, 488744 es ALBERTO PEPPER 1610, RENCA por favor",
     ["488742", "488744"], [], [], "ALBERTO PEPPER 1610", "RENCA"),
])
def test_interpretacion_sin_sintaxis_rigida(texto, guias, transportes, de_viaje, direccion, comuna):
    alcance = interpretar(texto)
    assert (alcance.guias, alcance.transportes, alcance.guias_de_viaje, alcance.direccion, alcance.comuna) == (
        guias, transportes, de_viaje, direccion, comuna)


@pytest.mark.parametrize("texto", [
    "¿cuál es el destino del viaje 0000373648?",
    "cual es el destino de la guia 488742",
    "ficha del viaje 0000373648",
    "el chofer de la guía 488742 es LUIS REYES",
    "el peso de la guía 488742 es 12000",
    "guía 488742, transporte 0000373648: ALBERTO PEPPER 1610",
    "Luis Reyes usa la patente KN5439",
])
def test_no_es_destino_con_alcance(texto):
    assert interpretar(texto) is None


def test_sin_direccion_se_explica():
    with pytest.raises(ErrorAlcanceDestino):
        interpretar("el destino de las guías 488742 y 488744 es ,")
