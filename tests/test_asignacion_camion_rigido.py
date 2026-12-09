"""Asignación autónoma de camiones rígidos (datos sintéticos, 09/12/2026).

Caso real de referencia: Toledo con BKYK63, un tracto heredado de la migración
que circula sin rampla. Misma acción oficial CHOFER_ASIGNAR_VEHICULO (preview,
confirmación, auditoría) desde «Nuevo chofer» (alta_chofer_mobile.py) y desde la
ficha de un chofer existente (asignar_vehiculo_chofer.py).
"""
from __future__ import annotations

import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

import alta_chofer_mobile
import asignar_vehiculo_chofer as asignar
from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from atlas_core.asignacion_vehiculos import ErrorAsignacion, revisar_asignacion
from atlas_core.catalogo_vehiculos import (
    asociar_chofer_a_vehiculo_confirmado, cargar_catalogo_vehiculos, confirmar_vehiculo, migrar_v0_a_v1,
)
from atlas_core.exclusion_local import TurnoEscritura
from atlas_core.fichas_choferes import asignaciones_de_chofer
from tests.test_alta_chofer_mobile import EscritorFalso, bytes_catalogos, raiz  # noqa: F401

ADMIN = {"empresa_id": "mbt", "usuario": "admin.mbt", "rol": "administrador_empresa"}
SUPERVISOR = {"empresa_id": "mbt", "usuario": "sup.mbt", "rol": "supervisor"}
RAIMUNDO, PEDRO, LUIS, INACTIVO = "116405008", "142938162", "160000007", "180915885"
FECHA = datetime(2026, 12, 1, tzinfo=timezone.utc)


@pytest.fixture
def flota(raiz):  # noqa: F811 - fixture importada
    """TR1111/RA2222 de Pedro y el rígido CR7777 de Luis (asignaciones humanas), LE6363 tracto heredado
    sin confirmar ni asignar (como BKYK63), TC8888 tracto confirmado por una persona, IN3333 inactivo."""
    catalogo = migrar_v0_a_v1({"TR1111": {"tipo": "TRACTO", "alias": []}, "RA2222": {"tipo": "CARRO", "alias": []},
                               "LE6363": {"tipo": "TRACTO", "alias": []}, "IN3333": {"tipo": "TRACTO", "alias": []}},
                              fecha=FECHA)
    for v in catalogo["vehiculos"]:
        if v["patente_canonica"] == "IN3333":
            v["estado_vigencia"] = "INACTIVO"
    carpeta = raiz / "catalogos_privados"
    with TurnoEscritura(raiz):
        (carpeta / "vehiculos.json").write_text(json.dumps(catalogo, indent=2), encoding="utf-8")
        (carpeta / "choferes.json").write_text(json.dumps({
            RAIMUNDO: {"nombre": "RAIMUNDO PINEDA", "activo": True}, PEDRO: {"nombre": "PEDRO SOTO", "activo": True},
            LUIS: {"nombre": "LUIS ROJAS", "activo": True}, INACTIVO: {"nombre": "ANA DIAZ", "activo": False},
        }), encoding="utf-8")
        ruta = carpeta / "vehiculos.json"
        for patente, tipo in (("CR7777", "CAMION_RIGIDO"), ("TC8888", "TRACTO")):
            confirmar_vehiculo(ruta, patente=patente, tipo=tipo, actor="JAVIER", fuente_decision="PRUEBA", fecha=FECHA)
        for patente, rut in (("TR1111", PEDRO), ("RA2222", PEDRO), ("CR7777", LUIS)):
            asociar_chofer_a_vehiculo_confirmado(ruta, patente=patente, actor="JAVIER", fuente_decision="PRUEBA",
                                                 fecha=FECHA, rut_chofer_asociado=rut)
    return raiz


def vehiculos(raiz):  # noqa: F811
    return cargar_catalogo_vehiculos(raiz / "catalogos_privados" / "vehiculos.json").vehiculos


def vehiculo(raiz, patente):  # noqa: F811
    return next(v for v in vehiculos(raiz) if v.patente_canonica == patente)


def vigentes(raiz, rut):  # noqa: F811
    return {rol: d["patente"] for rol, d in asignaciones_de_chofer(rut, vehiculos(raiz)).items() if d["estado"] == "CONFIRMADO"}


def auditoria(raiz):  # noqa: F811
    ruta = raiz / "operacion" / "actual" / "acciones_operacionales.json"
    return [(a["accion"], a.get("confirmado_por"), (a.get("parametros") or {}).get("patente"))
            for a in json.loads(ruta.read_text(encoding="utf-8"))["auditoria"]] if ruta.is_file() else []


def accion(raiz, parametros, *, actor="JAVIER_DESKTOP"):  # noqa: F811
    with TurnoEscritura(raiz):
        capa = CapaAccionesOperacionales(raiz)
        preview = capa.previsualizar("CHOFER_ASIGNAR_VEHICULO", parametros, actor=actor)
        if preview.get("estado") != "PREVIEW":
            return preview, None
        return preview, capa.ejecutar(preview["token"], actor=actor, confirmado_por=actor,
                                      accion_esperada="CHOFER_ASIGNAR_VEHICULO")


# --- revisión previa (pura) ----------------------------------------------------

def test_revision_rigido_solo_y_traspaso_desde_otro_chofer(flota):
    r = revisar_asignacion(vehiculos(flota), rut=RAIMUNDO, patente="CR7777", rol="camion_rigido")
    assert r == {"patente": "CR7777", "rol": "camion_rigido", "tipo": "CAMION_RIGIDO", "tipo_registrado": "CAMION_RIGIDO",
                 "reclasificar": False, "sin_cambios": False, "rut_anterior": LUIS}
    assert revisar_asignacion(vehiculos(flota), rut=RAIMUNDO, patente="CR7777")["rol"] == "camion_rigido"  # rol del tipo


def test_revision_tracto_heredado_sin_confirmar_se_confirma_como_rigido(flota):
    r = revisar_asignacion(vehiculos(flota), rut=RAIMUNDO, patente="LE6363", rol="camion_rigido")
    assert r["reclasificar"] is True and r["tipo"] == "CAMION_RIGIDO" and r["tipo_registrado"] == "TRACTO"
    assert revisar_asignacion(vehiculos(flota), rut=RAIMUNDO, patente="LE6363")["rol"] == "tracto"  # sin rol: como siempre


@pytest.mark.parametrize("rut, patente, rol, codigo", [
    (PEDRO, "CR7777", "camion_rigido", "COMBINACION_INCOMPATIBLE"),   # ya tiene tracto y rampla
    (LUIS, "TC8888", "tracto", "COMBINACION_INCOMPATIBLE"),           # ya tiene camión rígido
    (LUIS, "RA2222", "rampla", "COMBINACION_INCOMPATIBLE"),
    (LUIS, "LE6363", "camion_rigido", "COMBINACION_INCOMPATIBLE"),    # dos rígidos
    (RAIMUNDO, "TC8888", "camion_rigido", "TIPO_CONFIRMADO_POR_PERSONA"),
    (RAIMUNDO, "TR1111", "camion_rigido", "TIPO_CONFIRMADO_POR_PERSONA"),  # heredado pero ya asignado por una persona
    (RAIMUNDO, "RA2222", "camion_rigido", "TIPO_VEHICULO_INCORRECTO"),
    (RAIMUNDO, "CR7777", "tracto", "TIPO_VEHICULO_INCORRECTO"),
    (RAIMUNDO, "CR7777", "rampla", "TIPO_VEHICULO_INCORRECTO"),
    (RAIMUNDO, "IN3333", "tracto", "VEHICULO_NO_DISPONIBLE"),
    (RAIMUNDO, "ZZ9999", "camion_rigido", "VEHICULO_NO_DISPONIBLE"),
])
def test_revision_rechaza_combinaciones_y_tipos_incompatibles(flota, rut, patente, rol, codigo):
    with pytest.raises(ErrorAsignacion) as error:
        revisar_asignacion(vehiculos(flota), rut=rut, patente=patente, rol=rol)
    assert error.value.codigo == codigo


def test_tracto_y_rampla_se_mantienen(flota):
    assert revisar_asignacion(vehiculos(flota), rut=RAIMUNDO, patente="TC8888", rol="tracto")["reclasificar"] is False
    assert revisar_asignacion(vehiculos(flota), rut=PEDRO, patente="TR1111", rol="tracto")["sin_cambios"] is True
    assert revisar_asignacion(vehiculos(flota), rut=PEDRO, patente="TC8888", rol="tracto")["tipo"] == "TRACTO"


# --- acción oficial -------------------------------------------------------------

def test_accion_asigna_camion_rigido_con_auditoria_y_traspaso(flota):
    antes_pedro = vigentes(flota, PEDRO)
    preview, hecho = accion(flota, {"chofer": RAIMUNDO, "patente": "CR7777", "rol": "camion_rigido"})
    assert preview["estado"] == "PREVIEW" and hecho["estado"] == "APLICADA", (preview, hecho)
    assert any("no lleva rampla" in c for c in preview["consecuencias"]) and any("160000007" in c for c in preview["consecuencias"])
    assert vigentes(flota, RAIMUNDO) == {"camion_rigido": "CR7777"} and vigentes(flota, LUIS) == {}
    assert vigentes(flota, PEDRO) == antes_pedro == {"tracto": "TR1111", "rampla": "RA2222"}
    assert auditoria(flota) == [("CHOFER_ASIGNAR_VEHICULO", "JAVIER_DESKTOP", "CR7777")]
    evidencias = [e for e in vehiculo(flota, "CR7777").evidencias if e.tipo == "CONFIRMACION_HUMANA"]
    assert [e.campos_observados.get("rut_chofer_asociado") for e in evidencias] == [None, LUIS, RAIMUNDO]  # historial intacto


def test_accion_sin_rol_admite_el_rigido_que_antes_rechazaba(flota):
    _preview, hecho = accion(flota, {"chofer": RAIMUNDO, "patente": "CR7777"})
    assert hecho["estado"] == "APLICADA" and vigentes(flota, RAIMUNDO) == {"camion_rigido": "CR7777"}


def test_accion_confirma_tracto_heredado_como_rigido_y_lo_asigna(flota, monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", ADMIN)
    preview, hecho = accion(flota, {"chofer": RAIMUNDO, "patente": "LE6363", "rol": "CAMION_RIGIDO"})
    assert hecho["estado"] == "APLICADA", (preview, hecho)
    assert preview["valor_propuesto"]["tipo_confirmado"] == "CAMION_RIGIDO" and "tracto heredado" in preview["consecuencias"][0]
    v = vehiculo(flota, "LE6363")
    assert (v.tipo, v.estado_calidad, v.estado_vigencia, v.procedencia, v.confirmado_por) == \
        ("CAMION_RIGIDO", "CONFIRMADO", "ACTIVO", "CATALOGO_LEGACY", "JAVIER_DESKTOP")
    tipo, asignacion = [e for e in v.evidencias if e.tipo == "CONFIRMACION_HUMANA"]
    assert tipo.campos_observados["tipo_anterior"] == "TRACTO" and tipo.identificador_fuente.startswith("ACCION_OPERACIONAL:")
    assert asignacion.campos_observados["rut_chofer_asociado"] == RAIMUNDO and asignacion.campos_observados["tipo"] == "CAMION_RIGIDO"
    assert vigentes(flota, RAIMUNDO) == {"camion_rigido": "LE6363"}


def test_confirmar_el_tipo_exige_permiso_de_gestion(flota, monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", SUPERVISOR)
    antes = bytes_catalogos(flota)
    preview, _ = accion(flota, {"chofer": RAIMUNDO, "patente": "LE6363", "rol": "camion_rigido"})
    assert preview["codigo"] == "PERMISO_DENEGADO" and bytes_catalogos(flota) == antes
    _preview, hecho = accion(flota, {"chofer": RAIMUNDO, "patente": "CR7777"})  # asignar sin cambiar tipo: como siempre
    assert hecho["estado"] == "APLICADA"


def test_si_la_asociacion_falla_el_tipo_no_queda_cambiado(flota, monkeypatch):
    import atlas_core.catalogo_vehiculos as cv
    monkeypatch.setattr(cv, "asociar_chofer_a_vehiculo_confirmado", Mock(side_effect=cv.ErrorCatalogoVehiculos("falla")))
    antes = (flota / "catalogos_privados" / "vehiculos.json").read_bytes()
    _preview, hecho = accion(flota, {"chofer": RAIMUNDO, "patente": "LE6363", "rol": "camion_rigido"})
    assert hecho["estado"] != "APLICADA"
    assert (flota / "catalogos_privados" / "vehiculos.json").read_bytes() == antes


def test_accion_rechaza_combinacion_incompatible_sin_escribir(flota):
    antes = bytes_catalogos(flota)
    preview, _ = accion(flota, {"chofer": PEDRO, "patente": "CR7777", "rol": "camion_rigido"})
    assert preview["codigo"] == "COMBINACION_INCOMPATIBLE" and bytes_catalogos(flota) == antes


# --- «Nuevo chofer» ---------------------------------------------------------------

def alta(raiz, **datos):  # noqa: F811
    return alta_chofer_mobile.ejecutar(raiz, usuario="", rut="13.000.000-2", nombre="Leandro Prueba", solo_chofer=True,
                                       fabrica_escritor=lambda r: EscritorFalso(r), actor="JAVIER_DESKTOP", **datos)


def test_nuevo_chofer_con_camion_rigido(flota):
    r = alta(flota, camion_rigido="cr-7777")
    assert r["resultado"] == "ALTA_APLICADA" and r["vehiculos"] == {"camion_rigido": "CR7777"}
    assert r["asignaciones"]["camion_rigido"]["estado"] == "APLICADA"
    assert vigentes(flota, "130000002") == {"camion_rigido": "CR7777"}


def test_nuevo_chofer_con_tracto_heredado_como_rigido(flota, monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", ADMIN)
    revision = alta(flota, camion_rigido="LE6363", solo_validar=True)
    assert revision["confirmar_camion_rigido"] == ["LE6363"] and vehiculo(flota, "LE6363").tipo == "TRACTO"
    alta(flota, camion_rigido="LE6363")
    assert vehiculo(flota, "LE6363").tipo == "CAMION_RIGIDO" and vigentes(flota, "130000002") == {"camion_rigido": "LE6363"}


@pytest.mark.parametrize("datos", [{"camion_rigido": "CR7777", "rampla": "RA2222"},
                                   {"camion_rigido": "CR7777", "tracto": "TC8888"}])
def test_nuevo_chofer_rigido_con_tracto_o_rampla_se_rechaza_sin_escribir(flota, datos):
    antes = bytes_catalogos(flota)
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        alta(flota, **datos)
    assert error.value.codigo == "COMBINACION_INCOMPATIBLE" and bytes_catalogos(flota) == antes


def test_nuevo_chofer_con_tracto_y_rampla_sigue_igual(flota):
    r = alta(flota, tracto="TC8888", rampla="RA2222")
    assert r["resultado"] == "ALTA_APLICADA" and vigentes(flota, "130000002") == {"tracto": "TC8888", "rampla": "RA2222"}


# --- ficha de un chofer existente --------------------------------------------------

def asignacion(raiz, **datos):  # noqa: F811
    return asignar.ejecutar(raiz, fabrica_escritor=lambda r: EscritorFalso(r), actor="JAVIER_DESKTOP",
                            **{"chofer": RAIMUNDO, "patente": "LE6363", "rol": "camion_rigido", **datos})


def test_ficha_revision_sin_escribir_y_asignacion(flota, monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", ADMIN)
    antes = bytes_catalogos(flota)
    r = asignacion(flota, patente="le-6363", solo_validar=True)
    assert r["resultado"] == "VALIDO_SIN_ESCRIBIR" and r["confirmar_camion_rigido"] is True and r["texto_rol"] == "camión rígido"
    assert bytes_catalogos(flota) == antes and auditoria(flota) == []
    hecho = asignacion(flota)
    assert hecho["resultado"] == "ASIGNACION_APLICADA" and all(hecho["verificacion"].values()), hecho
    assert hecho["actor"] == "mbt:admin.mbt" and auditoria(flota) == [("CHOFER_ASIGNAR_VEHICULO", "mbt:admin.mbt", "LE6363")]
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        asignacion(flota, solo_validar=True)
    assert error.value.codigo == "ASIGNACION_EXISTENTE"


def test_ficha_traspaso_informa_el_chofer_anterior(flota):
    r = asignacion(flota, patente="CR7777", solo_validar=True)
    assert r["chofer_anterior"] == "LUIS ROJAS" and r["confirmar_camion_rigido"] is False


@pytest.mark.parametrize("datos, codigo", [
    ({"chofer": INACTIVO}, "CHOFER_INACTIVO"),
    ({"chofer": "199999999"}, "CHOFER_NO_ENCONTRADO"),
    ({"rol": "bus"}, "ROL_INVALIDO"),
    ({"chofer": PEDRO, "patente": "CR7777"}, "COMBINACION_INCOMPATIBLE"),
    ({"patente": "TC8888"}, "TIPO_CONFIRMADO_POR_PERSONA"),
])
def test_ficha_rechaza_sin_escribir(flota, datos, codigo):
    antes = bytes_catalogos(flota)
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        asignacion(flota, **datos)
    assert error.value.codigo == codigo and bytes_catalogos(flota) == antes and auditoria(flota) == []


def test_ficha_raiz_de_otra_empresa_se_rechaza_antes_de_leer(flota, monkeypatch):
    from atlas_core import aislamiento_empresas as ae

    def ajena(raiz):  # noqa: F811
        raise ae.ErrorAislamiento("RAIZ_DE_OTRA_EMPRESA", f"andes-prueba: {raiz}")
    monkeypatch.setattr(ae, "exigir_raiz_de_proceso", ajena)
    monkeypatch.setattr(asignar, "revisar", lambda *a, **k: pytest.fail("no debe leer los catálogos"))
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        asignacion(flota, solo_validar=True)
    assert error.value.codigo == "RAIZ_DE_OTRA_EMPRESA" and error.value.salida == asignar.SALIDA_SIN_ESCRITOR


def test_ficha_supervisor_no_cambia_el_tipo(flota, monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", SUPERVISOR)
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        asignacion(flota)
    assert error.value.codigo == "PERMISO_DENEGADO" and vehiculo(flota, "LE6363").tipo == "TRACTO"


def test_permiso_en_la_puerta_de_identidad():
    from atlas_core.identidad import CAPACIDADES, GESTIONAR
    assert CAPACIDADES["asignar_vehiculo_chofer.py"] == GESTIONAR


def test_cli(flota, monkeypatch):
    import functools
    monkeypatch.setattr(asignar, "ejecutar", functools.partial(asignar.ejecutar, fabrica_escritor=lambda r: EscritorFalso(r)))
    texto = io.StringIO()
    with redirect_stdout(texto):
        codigo = asignar.main(["--raiz-atlas", str(flota), "--chofer", RAIMUNDO, "--patente", "CR7777", "--rol", "camion_rigido"])
    salida = json.loads(texto.getvalue())
    assert codigo == 0 and salida["resultado"] == "ASIGNACION_APLICADA", salida
    texto = io.StringIO()
    with redirect_stdout(texto):
        codigo = asignar.main(["--raiz-atlas", str(flota), "--chofer", PEDRO, "--patente", "LE6363", "--rol", "camion_rigido",
                               "--solo-validar"])
    salida = json.loads(texto.getvalue())
    assert codigo == asignar.SALIDA_DATOS and salida["codigo"] == "COMBINACION_INCOMPATIBLE"


# --- la guía de un chofer con camión rígido ----------------------------------------

def test_guia_de_chofer_con_rigido_no_exige_rampla(flota, monkeypatch):
    """Procesamiento (OCR simulado) + regla de asignación vigente: la guía usa el camión rígido
    asignado en el campo del tracto y nunca completa ni pide una rampla."""
    import atlas_core.procesamiento_masivo as procesamiento
    from atlas_core.equipo_operacional import equipo_por_asignacion_vigente
    accion(flota, {"chofer": RAIMUNDO, "patente": "CR7777", "rol": "camion_rigido"})
    datos = {"número de guía": "900001", "número de transporte": "0000900000", "cliente": "No encontrado",
             "obra destino": "OBRA PRUEBA", "chofer": "RAIMUNDO PINEDA", "RUT del chofer": "11.640.500-8",
             "patente del tracto": "CR7771", "patente del carro": "No encontrado", "fecha": "05-12-2026"}
    monkeypatch.setattr(procesamiento, "leer_texto_imagen", Mock(return_value=["DESPACHAR A CALLE UNO 100"]))
    monkeypatch.setattr(procesamiento, "leer_bloques_imagen", Mock(return_value=[]))
    monkeypatch.setattr(procesamiento, "extraer_datos", Mock(return_value=datos))
    decisiones = []
    fila = procesamiento.procesar_archivo(flota / "guia.jpg", carpeta_catalogos=flota / "catalogos_privados",
                                          proveedor_rutas=object(), recolector_decisiones=decisiones.extend)
    assert "RAMPLA" not in str(fila.get("motivos_revision_documento", "")).upper()
    assert not [d for d in decisiones if d.get("campo") == "patente_rampla"]
    choferes = json.loads((flota / "catalogos_privados" / "choferes.json").read_text(encoding="utf-8"))
    # Guía posterior a la asignación (nunca se infiere hacia atrás): el rígido corrige la lectura cercana del
    # campo tracto y la rampla ausente queda ausente.
    equipo = equipo_por_asignacion_vigente({**fila, "fecha": "31-12-2099"}, choferes=choferes, vehiculos=vehiculos(flota),
                                           choferes_operacionales={})
    assert equipo == {"patente_tracto": {"valor_documental": "CR7771", "valor_operacional": "CR7777",
                                         "motivo": "LECTURA_OCR_CERCANA"}}
