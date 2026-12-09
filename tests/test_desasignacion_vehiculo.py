"""Desasignación autónoma de vehículos (datos sintéticos, 09/12/2026).

El administrador retira desde la ficha del chofer la asignación vigente de un
tracto, una rampla o un camión rígido: acción oficial CHOFER_DESASIGNAR_VEHICULO
(preview, confirmación, permiso de gestión, auditoría), evidencia append-only en
el vehículo. El vehículo sigue activo con su historial y queda disponible; el
chofer puede quedar sin vehículo; las guías del periodo asignado conservan su
equipo.
"""
from __future__ import annotations

import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone

import pytest

import alta_chofer_mobile
import asignar_vehiculo_chofer as asignar
from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from atlas_core.asignacion_vehiculos import (
    ErrorAsignacion, historial_asignacion, revisar_asignacion, revisar_desasignacion,
)
from atlas_core.catalogo_vehiculos import (
    ErrorCatalogoVehiculos, asociar_chofer_a_vehiculo_confirmado, desasignar_chofer_de_vehiculo,
)
from atlas_core.cloud_asignaciones_vehiculo import asignaciones_publicables_por_rol
from atlas_core.equipo_operacional import (
    asignaciones_liberadas_con_fecha, asignaciones_vigentes_con_fecha, equipo_por_asignacion_vigente,
)
from atlas_core.exclusion_local import TurnoEscritura
from tests.test_alta_chofer_mobile import EscritorFalso, bytes_catalogos, raiz  # noqa: F401
from tests.test_asignacion_camion_rigido import (  # noqa: F401
    ADMIN, FECHA, LUIS, PEDRO, RAIMUNDO, SUPERVISOR, auditoria, flota, vehiculo, vehiculos, vigentes,
)


def accion(raiz, nombre, parametros, *, actor="JAVIER_DESKTOP"):  # noqa: F811
    with TurnoEscritura(raiz):
        capa = CapaAccionesOperacionales(raiz)
        preview = capa.previsualizar(nombre, parametros, actor=actor)
        if preview.get("estado") != "PREVIEW":
            return preview, None
        return preview, capa.ejecutar(preview["token"], actor=actor, confirmado_por=actor, accion_esperada=nombre)


def retirar(raiz, chofer, patente):  # noqa: F811
    return accion(raiz, "CHOFER_DESASIGNAR_VEHICULO", {"chofer": chofer, "patente": patente})


def asignar_accion(raiz, chofer, patente, rol):  # noqa: F811
    return accion(raiz, "CHOFER_ASIGNAR_VEHICULO", {"chofer": chofer, "patente": patente, "rol": rol})


@pytest.fixture
def admin(monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", ADMIN)


# --- regla vigente con retiros (pura) -------------------------------------------

class _E:
    def __init__(self, fecha, rut="", liberado=""):
        self.tipo, self.fecha, self.resultado = "CONFIRMACION_HUMANA", fecha, "SOPORTA"
        self.campos_observados = ({"rut_chofer_asociado": rut} if rut else
                                  {"operacion": "DESASIGNACION_CHOFER", "rut_chofer_liberado": liberado})


def test_historial_sin_retiros_es_la_regla_de_siempre():
    assert historial_asignacion([]) == (None, [])
    assert historial_asignacion([_E("2026-01-01", "1"), _E("2026-02-01", "2")]) == (("2", "2026-02-01"), [])
    # empate de fecha: como siempre, el máximo por (fecha, rut)
    assert historial_asignacion([_E("2026-01-01", "2"), _E("2026-01-01", "1")])[0] == ("2", "2026-01-01")


def test_retiro_cierra_la_vigente_y_conserva_el_periodo():
    assert historial_asignacion([_E("2026-01-01", "1"), _E("2026-03-01", liberado="1")]) == (
        None, [("1", "2026-01-01", "2026-03-01")])
    # liberado y asignado de nuevo a otro chofer: vigente el nuevo, el periodo cerrado se conserva
    assert historial_asignacion([_E("2026-01-01", "1"), _E("2026-03-01", liberado="1"), _E("2026-04-01", "2")]) == (
        ("2", "2026-04-01"), [("1", "2026-01-01", "2026-03-01")])
    # un retiro sin asignación previa no hace nada; un segundo retiro tampoco
    assert historial_asignacion([_E("2026-01-01", liberado="1"), _E("2026-02-01", "1")]) == (("1", "2026-02-01"), [])
    assert historial_asignacion([_E("2026-01-01", "1"), _E("2026-02-01", liberado="1"), _E("2026-03-01", liberado="1")]) == (
        None, [("1", "2026-01-01", "2026-02-01")])


def test_revision_de_retiro(flota):
    assert revisar_desasignacion(vehiculos(flota), rut=PEDRO, patente="TR1111") == {
        "patente": "TR1111", "rol": "tracto", "tipo": "TRACTO", "quedan": ["RA2222"]}
    assert revisar_desasignacion(vehiculos(flota), rut=LUIS, patente="CR7777")["quedan"] == []
    for rut, patente, codigo in ((RAIMUNDO, "TR1111", "SIN_ASIGNACION_VIGENTE"),  # es de otro chofer
                                 (PEDRO, "TC8888", "SIN_ASIGNACION_VIGENTE"),      # sin chofer
                                 (PEDRO, "IN3333", "VEHICULO_NO_DISPONIBLE"),
                                 (PEDRO, "ZZ9999", "VEHICULO_NO_DISPONIBLE")):
        with pytest.raises(ErrorAsignacion) as error:
            revisar_desasignacion(vehiculos(flota), rut=rut, patente=patente)
        assert error.value.codigo == codigo


# --- acción oficial: cada tipo ---------------------------------------------------

@pytest.mark.parametrize("chofer, patente, rol, quedan", [
    (PEDRO, "TR1111", "tracto", {"rampla": "RA2222"}),
    (PEDRO, "RA2222", "rampla", {"tracto": "TR1111"}),
    (LUIS, "CR7777", "camion_rigido", {}),
])
def test_retira_cada_tipo_con_auditoria_y_vehiculo_activo(flota, admin, chofer, patente, rol, quedan):
    antes = vehiculo(flota, patente)
    preview, hecho = retirar(flota, chofer, patente)
    assert preview["estado"] == "PREVIEW" and hecho["estado"] == "APLICADA", (preview, hecho)
    assert any("disponible para otra asignación" in c for c in preview["consecuencias"])
    assert any("queda sin vehículo" in c for c in preview["consecuencias"]) is (not quedan)
    assert vigentes(flota, chofer) == quedan
    despues = vehiculo(flota, patente)
    assert (despues.estado_calidad, despues.estado_vigencia, despues.tipo) == ("CONFIRMADO", "ACTIVO", antes.tipo)
    assert despues.evidencias[:-1] == antes.evidencias and despues.vehiculo_id == antes.vehiculo_id  # nada se borra
    ultima = despues.evidencias[-1]
    assert ultima.campos_observados["operacion"] == "DESASIGNACION_CHOFER" and "rut_chofer_asociado" not in ultima.campos_observados
    assert ultima.campos_observados["rut_chofer_liberado"] == chofer and ultima.actor_proceso == "JAVIER_DESKTOP"
    assert auditoria(flota) == [("CHOFER_DESASIGNAR_VEHICULO", "JAVIER_DESKTOP", patente)]


def test_chofer_queda_sin_vehiculo_y_el_liberado_se_asigna_a_otro(flota, admin):
    for patente in ("TR1111", "RA2222"):
        assert retirar(flota, PEDRO, patente)[1]["estado"] == "APLICADA"
    assert vigentes(flota, PEDRO) == {}
    r = revisar_asignacion(vehiculos(flota), rut=RAIMUNDO, patente="TR1111", rol="tracto")
    assert r["rut_anterior"] == "" and r["sin_cambios"] is False  # disponible, sin traspaso
    assert asignar_accion(flota, RAIMUNDO, "TR1111", "tracto")[1]["estado"] == "APLICADA"
    assert vigentes(flota, RAIMUNDO) == {"tracto": "TR1111"} and vigentes(flota, PEDRO) == {}
    # y también puede volver al mismo chofer
    assert asignar_accion(flota, PEDRO, "RA2222", "rampla")[1]["estado"] == "APLICADA"
    assert vigentes(flota, PEDRO) == {"rampla": "RA2222"}


def test_cambio_de_tracto_y_rampla_a_rigido_y_viceversa(flota, admin):
    # antes: rechazado por combinación incompatible, sin escribir
    preview, _ = asignar_accion(flota, PEDRO, "CR7777", "camion_rigido")
    assert preview.get("codigo") == "COMBINACION_INCOMPATIBLE"
    for patente in ("TR1111", "RA2222"):
        retirar(flota, PEDRO, patente)
    assert retirar(flota, LUIS, "CR7777")[1]["estado"] == "APLICADA"
    assert asignar_accion(flota, PEDRO, "CR7777", "camion_rigido")[1]["estado"] == "APLICADA"
    assert vigentes(flota, PEDRO) == {"camion_rigido": "CR7777"}
    # y de vuelta: rígido -> tracto y rampla
    preview, _ = asignar_accion(flota, PEDRO, "TR1111", "tracto")
    assert preview.get("codigo") == "COMBINACION_INCOMPATIBLE"
    assert retirar(flota, PEDRO, "CR7777")[1]["estado"] == "APLICADA"
    for patente, rol in (("TR1111", "tracto"), ("RA2222", "rampla")):
        assert asignar_accion(flota, PEDRO, patente, rol)[1]["estado"] == "APLICADA"
    assert vigentes(flota, PEDRO) == {"tracto": "TR1111", "rampla": "RA2222"}
    assert vehiculo(flota, "CR7777").estado_vigencia == "ACTIVO" and vigentes(flota, LUIS) == {}


def test_supervisor_no_puede_retirar_y_nada_se_escribe(flota, monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", SUPERVISOR)
    antes = bytes_catalogos(flota)
    preview, hecho = retirar(flota, PEDRO, "TR1111")
    assert hecho is None and preview.get("codigo") == "PERMISO_DENEGADO", preview
    assert bytes_catalogos(flota) == antes and auditoria(flota) == []


def test_sin_sesion_con_identidad_exigida_se_niega(flota, monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", None)
    monkeypatch.setattr(idn, "exigencia_activa", lambda *a, **k: True)
    antes = bytes_catalogos(flota)
    preview, _ = retirar(flota, PEDRO, "TR1111")
    assert preview.get("codigo") == "PERMISO_DENEGADO" and bytes_catalogos(flota) == antes


def test_retiro_de_vehiculo_ajeno_se_rechaza_sin_escribir(flota, admin):
    antes = bytes_catalogos(flota)
    preview, _ = retirar(flota, RAIMUNDO, "TR1111")
    assert preview.get("codigo") == "SIN_ASIGNACION_VIGENTE" and bytes_catalogos(flota) == antes


def test_escritor_de_catalogo_exige_la_asignacion_vigente_de_ese_chofer(flota):
    ruta = flota / "catalogos_privados" / "vehiculos.json"
    with TurnoEscritura(flota), pytest.raises(ErrorCatalogoVehiculos):
        desasignar_chofer_de_vehiculo(ruta, patente="TR1111", actor="X", fuente_decision="P", fecha=FECHA,
                                      rut_chofer_liberado=RAIMUNDO)


# --- viajes históricos y publicación -----------------------------------------------

def _fila(fecha, tracto="XX0000"):
    return {"archivo": "g.jpg", "fecha": fecha, "patente_tracto": tracto, "patente_rampla": ""}


def test_guias_del_periodo_asignado_conservan_su_equipo(flota):
    ruta = flota / "catalogos_privados" / "vehiculos.json"
    retiro = FECHA + timedelta(days=5)
    with TurnoEscritura(flota):
        desasignar_chofer_de_vehiculo(ruta, patente="CR7777", actor="JAVIER", fuente_decision="P", fecha=retiro,
                                      rut_chofer_liberado=LUIS)
    vs = vehiculos(flota)
    assert "CR7777" not in asignaciones_vigentes_con_fecha(vs)
    assert asignaciones_liberadas_con_fecha(vs)["CR7777"] == [(LUIS, "CAMION_RIGIDO", FECHA.isoformat(), retiro.isoformat())]
    choferes = json.loads((flota / "catalogos_privados" / "choferes.json").read_text(encoding="utf-8"))

    def equipo(fecha):
        return equipo_por_asignacion_vigente(_fila(fecha), choferes=choferes, vehiculos=vs,
                                             choferes_operacionales={"g.jpg": {"rut": LUIS}})
    assert equipo("03-12-2026")["patente_tracto"]["valor_operacional"] == "CR7777"   # dentro del periodo
    assert equipo("06-12-2026")["patente_tracto"]["valor_operacional"] == "CR7777"   # el día del retiro
    assert equipo("07-12-2026") == {} and equipo("30-11-2026") == {}                  # después / antes: nada


def test_publicacion_mobile_deja_de_incluir_el_vehiculo_retirado(flota, admin):
    antes = asignaciones_publicables_por_rol(flota)
    assert {"chofer_id": PEDRO, "patente": "TR1111"} in antes["tracto"]
    retirar(flota, PEDRO, "TR1111")
    despues = asignaciones_publicables_por_rol(flota)
    assert {"chofer_id": PEDRO, "patente": "TR1111"} not in despues["tracto"]
    assert despues["rampla"] == antes["rampla"]


# --- ficha del chofer (asignar_vehiculo_chofer.py --desasignar) ----------------------

def ficha(raiz, **datos):  # noqa: F811
    return asignar.ejecutar(raiz, fabrica_escritor=lambda r: EscritorFalso(r), actor="JAVIER_DESKTOP",
                            desasignar=True, **{"chofer": PEDRO, "patente": "TR1111", **datos})


def test_ficha_revisa_sin_escribir_y_retira(flota, admin):
    antes = bytes_catalogos(flota)
    r = ficha(flota, patente="tr-1111", solo_validar=True)
    assert r["resultado"] == "VALIDO_SIN_ESCRIBIR" and r["texto_rol"] == "tracto" and r["quedan"] == ["RA2222"]
    assert r["queda_sin_vehiculo"] is False and bytes_catalogos(flota) == antes and auditoria(flota) == []
    hecho = ficha(flota)
    assert hecho["resultado"] == "DESASIGNACION_APLICADA" and all(hecho["verificacion"].values()), hecho
    assert auditoria(flota) == [("CHOFER_DESASIGNAR_VEHICULO", "mbt:admin.mbt", "TR1111")]
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        ficha(flota, solo_validar=True)
    assert error.value.codigo == "SIN_ASIGNACION_VIGENTE"
    assert ficha(flota, patente="RA2222", solo_validar=True)["queda_sin_vehiculo"] is True


@pytest.mark.parametrize("datos, codigo", [
    ({"chofer": "199999999"}, "CHOFER_NO_ENCONTRADO"),
    ({"chofer": RAIMUNDO}, "SIN_ASIGNACION_VIGENTE"),
    ({"patente": "ZZ9999"}, "VEHICULO_NO_DISPONIBLE"),
])
def test_ficha_rechaza_retiro_sin_escribir(flota, datos, codigo):
    antes = bytes_catalogos(flota)
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        ficha(flota, **datos)
    assert error.value.codigo == codigo and bytes_catalogos(flota) == antes


def test_ficha_supervisor_rechazado_sin_escribir(flota, monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", SUPERVISOR)
    antes = bytes_catalogos(flota)
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        ficha(flota)
    assert error.value.codigo == "PERMISO_DENEGADO" and bytes_catalogos(flota) == antes


def test_ficha_raiz_de_otra_empresa_se_rechaza_antes_de_leer(flota, monkeypatch):
    import atlas_core.aislamiento_empresas as ae

    def ajena(_raiz):
        raise ae.ErrorAislamiento("RAIZ_DE_OTRA_EMPRESA", "otra empresa")
    monkeypatch.setattr(ae, "exigir_raiz_de_proceso", ajena)
    monkeypatch.setattr(asignar, "revisar_desasignacion", lambda *a, **k: pytest.fail("no debe leer los catálogos"))
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        ficha(flota)
    assert error.value.codigo == "RAIZ_DE_OTRA_EMPRESA"


def test_cli_desasignar(flota, monkeypatch):
    import functools
    monkeypatch.setattr(asignar, "ejecutar", functools.partial(asignar.ejecutar, fabrica_escritor=lambda r: EscritorFalso(r)))
    salida = io.StringIO()
    with redirect_stdout(salida):
        codigo = asignar.main(["--raiz-atlas", str(flota), "--chofer", LUIS, "--patente", "CR7777", "--desasignar"])
    datos = json.loads(salida.getvalue())
    assert codigo == 0 and datos["resultado"] == "DESASIGNACION_APLICADA" and datos["queda_sin_vehiculo"] is True
    assert vigentes(flota, LUIS) == {}
    with pytest.raises(SystemExit):
        asignar.main(["--raiz-atlas", str(flota), "--chofer", LUIS, "--patente", "CR7777", "--desasignar", "--rol", "tracto"])
    with pytest.raises(SystemExit):
        asignar.main(["--raiz-atlas", str(flota), "--chofer", LUIS, "--patente", "CR7777"])


def test_asociacion_existente_sigue_intacta_con_escritor_de_catalogo(flota):
    """La asignación de siempre (sin retiros) no cambia de semántica."""
    ruta = flota / "catalogos_privados" / "vehiculos.json"
    with TurnoEscritura(flota):
        asociar_chofer_a_vehiculo_confirmado(ruta, patente="TR1111", actor="J", fuente_decision="P",
                                             fecha=datetime(2026, 12, 2, tzinfo=timezone.utc), rut_chofer_asociado=RAIMUNDO)
    assert vigentes(flota, RAIMUNDO) == {"tracto": "TR1111"} and vigentes(flota, PEDRO) == {"rampla": "RA2222"}
    assert asignaciones_liberadas_con_fecha(vehiculos(flota)) == {}
