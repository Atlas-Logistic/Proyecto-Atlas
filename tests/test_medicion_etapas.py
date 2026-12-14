"""P0 07/12: medición de etapas de una confirmación con turno (sólo mide)."""
from __future__ import annotations

import types

import pytest

from atlas_core import desktop_operacion, medicion_etapas
from atlas_core.medicion_etapas import en_etapa, etapa, medir


@pytest.fixture
def reloj(monkeypatch):
    estado = {"t": 0.0}
    monkeypatch.setattr(medicion_etapas, "time", types.SimpleNamespace(perf_counter=lambda: estado["t"]))

    def avanzar(segundos):
        estado["t"] += segundos
    return avanzar


def test_etapas_exclusivas_suman_el_total(reloj):
    with medir() as m:
        reloj(1)                                   # otros
        with etapa("espera_turno"):
            reloj(4)
            with etapa("custodia_cloud.alinear"):
                reloj(2)
        with etapa("aplicacion"):
            reloj(3)
            with etapa("reporte"):
                reloj(5)
                with etapa("custodia_cloud.diario"):
                    reloj(1)
            with etapa("custodia_cloud.diario"):
                reloj(1)
        with etapa("custodia_cloud.confirmar"):
            reloj(6)
        with etapa("liberacion_turno"):
            reloj(0.5)
    r = m.resumen()
    assert r["total"] == 23.5
    assert r["etapas"] == {"espera_turno": 4, "aplicacion": 3, "reporte": 5, "custodia_cloud": 10,
                           "liberacion_turno": 0.5, "otros": 1}
    assert sum(r["etapas"].values()) == r["total"]
    assert r["detalle"] == {"custodia_cloud.alinear": 2, "custodia_cloud.confirmar": 6, "custodia_cloud.diario": 2}
    assert r["veces"]["custodia_cloud.diario"] == 2


def test_fuera_de_una_medicion_no_acumula(reloj):
    @en_etapa("reporte")
    def generar():
        reloj(3)
        return "ok"
    assert generar() == "ok"
    assert medicion_etapas.actual() is None
    with medir() as m:
        assert generar() == "ok"
    assert m.resumen()["etapas"]["reporte"] == 3


def test_una_excepcion_igual_cierra_la_etapa(reloj):
    with pytest.raises(RuntimeError):
        with medir() as m:
            with etapa("aplicacion"):
                reloj(2)
                raise RuntimeError("falla")
    assert m.resumen()["etapas"]["aplicacion"] == 2
    assert medicion_etapas.actual() is None


def test_canal_desktop_declara_tiempos_solo_con_turno(monkeypatch, reloj, tmp_path):
    @en_etapa("aplicacion")
    def aplicar():
        reloj(2)
        return {"ok": True, "salida": "{}"}
    monkeypatch.setattr(desktop_operacion, "_ejecutar_en_vista", lambda solicitud: aplicar())
    r = desktop_operacion.ejecutar({"accion": "script", "raiz": ".", "argumentos": ["b1_operador_cli.py"]})
    assert r["ok"] and r["tiempos"]["etapas"]["aplicacion"] == 2 and r["tiempos"]["total"] == 2
    # P0 14/12: el ingreso manual (también con turno) declara sus etapas.
    monkeypatch.setenv("ATLAS_DIAGNOSTICO_DIR", str(tmp_path))
    r = desktop_operacion.ejecutar({"accion": "ingresar", "raiz": "."})
    assert r["tiempos"]["total"] == 2
    r = desktop_operacion.ejecutar({"accion": "vista_previa_inexistente", "raiz": "."})
    assert "tiempos" not in r


def test_puntos_medidos_conservan_su_nombre():
    """Los envoltorios no cambian la identidad de lo medido."""
    from atlas_core.acciones_operacionales import CapaAccionesOperacionales
    from atlas_core.escritor_operativo import LeaseEscritorOperativo
    from atlas_core.estado_confirmado import CustodiaEstado
    assert CapaAccionesOperacionales._regenerar_reporte.__name__ == "_regenerar_reporte"
    assert LeaseEscritorOperativo._liberar_lease.__name__ == "_liberar_lease"
    assert {CustodiaEstado.alinear.__name__, CustodiaEstado.confirmar.__name__} == {"alinear", "confirmar"}
    assert desktop_operacion._adquirir_con_espera.__name__ == "_adquirir_con_espera"
