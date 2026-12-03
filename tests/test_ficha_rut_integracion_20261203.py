"""Integración 03/12: edición de RUT de chofer y cliente desde la ficha B1
sobre la base operativa con atomicidad (230b6af). Sintético."""
from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from atlas_core.edicion_ficha_b1 import codificar_lote
from atlas_core.recuperacion_incremental import CONFIRMADO_HUMANO, cargar_protecciones, estado_grupo
from tests.test_edicion_ficha_b1 import entorno, b1, cambio, filas, ledger, CONV  # noqa: F401

CATALOGOS = ("choferes.json", "clientes.json")


def _catalogos(entorno):  # noqa: F811
    return {x: (entorno["cat"] / x).read_bytes() for x in CATALOGOS}


def test_lote_de_ambos_rut_es_todo_o_nada(entorno, b1, monkeypatch):  # noqa: F811
    antes, ledger_antes, cat_antes = filas(entorno)["500001"].copy(), ledger(entorno), _catalogos(entorno)
    texto = codificar_lote([cambio("500001", "rut_cliente", "9.876.543-3"),
                            cambio("500001", "rut_chofer", "76.111.111-6")])
    assert b1.atender(CONV, texto)["estado"] == "PREVIEW_PENDIENTE"
    ejecutar = CapaAccionesOperacionales.ejecutar
    llamadas = [0]

    def interrumpir(self, *args, **kwargs):
        llamadas[0] += 1
        if llamadas[0] == 2:
            return {"estado": "FALLIDA", "codigo": "CORTE_SIMULADO"}
        return ejecutar(self, *args, **kwargs)

    monkeypatch.setattr(CapaAccionesOperacionales, "ejecutar", interrumpir)
    resultado = b1.atender(CONV, "si")
    assert resultado["estado"] == "FALLIDA", resultado
    assert resultado["resultado"]["aplicados"] == 0
    assert filas(entorno)["500001"] == antes
    assert ledger(entorno) == ledger_antes
    assert _catalogos(entorno) == cat_antes


def test_ambos_rut_confirmados_quedan_como_correccion_humana(entorno, b1):  # noqa: F811
    cat_antes = _catalogos(entorno)
    texto = codificar_lote([cambio("500001", "rut_cliente", "9.876.543-3"),
                            cambio("500001", "rut_chofer", "76.111.111-6")])
    r = b1.atender(CONV, texto)
    assert r["estado"] == "PREVIEW_PENDIENTE", r
    assert {f[1] for f in r["tablas"][0]["filas"]} == {"RUT cliente", "RUT chofer"}
    assert filas(entorno)["500001"]["rut_chofer"] != "76.111.111-6"  # la vista previa no escribe
    r = b1.atender(CONV, "sí")
    assert r["estado"] == "EJECUTADA", r
    fila = filas(entorno)["500001"]
    assert (fila["rut_cliente"], fila["rut_chofer"]) == ("9.876.543-3", "76.111.111-6")
    asientos = {e.get("campo"): e for e in ledger(entorno)
                if e.get("campo") in {"rut_cliente", "rut_chofer"}}
    assert asientos["rut_cliente"]["valor_corregido"] == "9.876.543-3"
    assert asientos["rut_chofer"]["valor_corregido"] == "76.111.111-6"
    # La recuperación automática no vuelve a tocar el grupo chofer/RUT.
    protecciones = cargar_protecciones(entorno["actual"])
    assert estado_grupo(fila, "chofer", protecciones) == CONFIRMADO_HUMANO
    # El catálogo maestro no cambia por corregir el documento.
    assert _catalogos(entorno) == cat_antes


def test_reenviar_el_mismo_rut_no_cambia_nada(entorno, b1):  # noqa: F811
    actual = filas(entorno)["500001"]["rut_cliente"]
    antes = filas(entorno)["500001"].copy()
    r = b1.atender(CONV, codificar_lote([cambio("500001", "rut_cliente", actual)]))
    assert r["estado"] != "EJECUTADA", r
    assert filas(entorno)["500001"] == antes
