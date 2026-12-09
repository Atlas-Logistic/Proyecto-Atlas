"""Alta de chofer desde Desktop con tracto y rampla existentes (datos sintéticos).

La asignación usa la acción oficial CHOFER_ASIGNAR_VEHICULO en el mismo turno
del alta; los vehículos se validan antes de escribir nada.
"""
from __future__ import annotations

import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone

import pytest

import alta_chofer_mobile as alta
from atlas_core.catalogo_vehiculos import cargar_catalogo_vehiculos, migrar_v0_a_v1
from atlas_core.exclusion_local import TurnoEscritura
from tests.test_alta_chofer_mobile import EscritorFalso, bytes_catalogos, ejecutar, leer, pedir_fijo, raiz  # noqa: F401

RUT = "116405008"


@pytest.fixture
def con_vehiculos(raiz):  # noqa: F811 - fixture importada
    catalogo = migrar_v0_a_v1({"TRAC11": {"tipo": "TRACTO", "alias": []}, "RAMP22": {"tipo": "CARRO", "alias": []},
                               "INAC33": {"tipo": "TRACTO", "alias": []}, "OBSV44": {"tipo": "CARRO", "alias": []}},
                              fecha=datetime(2026, 12, 1, tzinfo=timezone.utc))
    for v in catalogo["vehiculos"]:
        if v["patente_canonica"] == "INAC33":
            v["estado_vigencia"] = "INACTIVO"
        if v["patente_canonica"] == "OBSV44":
            v["estado_calidad"] = "OBSERVADO"
    with TurnoEscritura(raiz):
        (raiz / "catalogos_privados" / "vehiculos.json").write_text(json.dumps(catalogo, indent=2), encoding="utf-8")
    return raiz


def asociados(raiz, patente):  # noqa: F811
    catalogo = cargar_catalogo_vehiculos(raiz / "catalogos_privados" / "vehiculos.json")
    vehiculo = next(v for v in catalogo.vehiculos if v.patente_canonica == patente)
    return [(e.campos_observados.get("rut_chofer_asociado"), e.actor_proceso) for e in vehiculo.evidencias
            if e.tipo == "CONFIRMACION_HUMANA"]


def test_alta_asigna_tracto_y_rampla_con_la_accion_oficial(con_vehiculos):
    escritores = []
    r = ejecutar(con_vehiculos, escritores=escritores, usuario="", solo_chofer=True, tracto="trac-11", rampla="RAMP22",
                 actor="JAVIER_DESKTOP")
    assert r["resultado"] == "ALTA_APLICADA" and r["vehiculos"] == {"tracto": "TRAC11", "rampla": "RAMP22"}
    assert {k: v["estado"] for k, v in r["asignaciones"].items()} == {"tracto": "APLICADA", "rampla": "APLICADA"}
    assert asociados(con_vehiculos, "TRAC11") == [(RUT, "JAVIER_DESKTOP")]
    assert asociados(con_vehiculos, "RAMP22") == [(RUT, "JAVIER_DESKTOP")]
    assert len(escritores) == 1 and escritores[0].intentos == 1 and escritores[0].cerrado  # un solo turno
    auditoria = json.loads((con_vehiculos / "operacion" / "actual" / "acciones_operacionales.json").read_text(encoding="utf-8"))
    hechas = [(a["accion"], a.get("confirmado_por")) for a in auditoria["auditoria"]]
    assert hechas == [("CHOFER_ASIGNAR_VEHICULO", "JAVIER_DESKTOP")] * 2


def test_con_identidad_el_actor_es_la_persona_de_la_sesion(con_vehiculos, monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", {"empresa_id": "mbt", "usuario": "admin.mbt", "rol": "administrador_empresa"})
    r = ejecutar(con_vehiculos, usuario="", solo_chofer=True, tracto="TRAC11", actor="JAVIER_DESKTOP")
    assert r["actor"] == "mbt:admin.mbt"
    assert asociados(con_vehiculos, "TRAC11") == [(RUT, "mbt:admin.mbt")]


@pytest.mark.parametrize("vehiculos, codigo", [
    ({"tracto": "ZZZZ99"}, "VEHICULO_NO_DISPONIBLE"),
    ({"tracto": "INAC33"}, "VEHICULO_NO_DISPONIBLE"),
    ({"rampla": "OBSV44"}, "VEHICULO_NO_DISPONIBLE"),
    ({"tracto": "RAMP22"}, "TIPO_VEHICULO_INCORRECTO"),
    ({"rampla": "TRAC11"}, "TIPO_VEHICULO_INCORRECTO"),
    ({"tracto": "??"}, "PATENTE_INVALIDA"),
])
def test_vehiculo_no_asignable_rechaza_antes_de_escribir(con_vehiculos, vehiculos, codigo):
    antes, escritores = bytes_catalogos(con_vehiculos), []
    with pytest.raises(alta.ErrorAlta) as error:
        ejecutar(con_vehiculos, escritores=escritores, usuario="", solo_chofer=True, **vehiculos)
    assert error.value.codigo == codigo
    assert bytes_catalogos(con_vehiculos) == antes and escritores == []


def test_vehiculos_solo_con_chofer_nuevo(con_vehiculos):
    with pytest.raises(alta.ErrorAlta) as error:
        ejecutar(con_vehiculos, existente=True, tracto="TRAC11")
    assert error.value.codigo == "OPCIONES_INCOMPATIBLES"


def test_solo_validar_comprueba_vehiculos_sin_escribir(con_vehiculos):
    antes = bytes_catalogos(con_vehiculos)
    r = ejecutar(con_vehiculos, usuario="", solo_chofer=True, solo_validar=True, tracto="TRAC11", rampla="RAMP22")
    assert r["resultado"] == "VALIDO_SIN_ESCRIBIR" and r["vehiculos"] == {"tracto": "TRAC11", "rampla": "RAMP22"}
    assert bytes_catalogos(con_vehiculos) == antes


def test_fallo_de_asignacion_informa_chofer_creado(con_vehiculos, monkeypatch):
    from atlas_core.acciones_operacionales import CapaAccionesOperacionales
    monkeypatch.setattr(CapaAccionesOperacionales, "ejecutar",
                        lambda self, token, **_: {"estado": "RECHAZADA", "codigo": "SINTETICO", "mensaje": "falla"})
    with pytest.raises(alta.ErrorAlta) as error:
        ejecutar(con_vehiculos, usuario="", solo_chofer=True, tracto="TRAC11")
    assert error.value.codigo == "ASIGNACION_PENDIENTE" and "quedaron registrados" in error.value.detalle
    assert RUT in leer(con_vehiculos, "choferes.json") and asociados(con_vehiculos, "TRAC11") == []


def test_cli_tracto_rampla_y_actor(con_vehiculos, monkeypatch):
    import functools
    monkeypatch.setattr(alta, "ejecutar", functools.partial(alta.ejecutar, fabrica_escritor=lambda r: EscritorFalso(r)))
    texto = io.StringIO()
    with redirect_stdout(texto):
        codigo = alta.main(["--raiz-atlas", str(con_vehiculos), "--rut", "11.640.500-8", "--nombre", "Raimundo Pineda",
                            "--solo-chofer", "--tracto", "TRAC11", "--rampla", "RAMP22", "--actor", "JAVIER_DESKTOP"])
    salida = json.loads(texto.getvalue())
    assert codigo == 0 and salida["resultado"] == "ALTA_APLICADA" and salida["actor"] == "JAVIER_DESKTOP", salida
    assert set(salida["asignaciones"]) == {"tracto", "rampla"}


def test_sin_empresa_explicita_se_usa_la_de_la_raiz(tmp_path, monkeypatch):
    """Desktop no indica --empresa: MBT resuelve CLOUD_MBT y otra empresa su cloud_id, con las mismas comprobaciones."""
    from types import SimpleNamespace
    assert alta.validar_empresa(tmp_path / "Atlas") == alta.CLOUD_MBT
    assert alta.validar_empresa(tmp_path / "Atlas", alta.CLOUD_MBT) == alta.CLOUD_MBT
    andes = tmp_path / alta.CARPETA_EMPRESAS / "andes"
    andes.mkdir(parents=True)
    monkeypatch.setattr(alta, "contexto_desde_entorno",
                        lambda: SimpleNamespace(empresa_id="andes", raiz=str(andes), cloud_id="cloud-andes"))
    assert alta.validar_empresa(andes) == "cloud-andes"
    assert alta.validar_empresa(andes, "cloud-andes") == "cloud-andes"
    for ajena in ("otra", alta.CLOUD_MBT):
        with pytest.raises(alta.ErrorAlta) as error:
            alta.validar_empresa(andes, ajena)
        assert error.value.codigo == "EMPRESA_NO_SOPORTADA"
    otra = tmp_path / alta.CARPETA_EMPRESAS / "otra"
    otra.mkdir()
    with pytest.raises(alta.ErrorAlta) as error:  # el proceso es de Andes: la raíz de otra empresa no se acepta
        alta.validar_empresa(otra)
    assert error.value.codigo == "EMPRESA_NO_SOPORTADA"
