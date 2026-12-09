"""Alta autónoma de vehículos desde Desktop (datos sintéticos).

Revisión sin escritura y alta bajo el escritor oficial con la acción oficial
VEHICULO_REGISTRAR (preview + ejecución, auditoría, actor de la sesión).
"""
from __future__ import annotations

import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone

import pytest

import alta_chofer_mobile
import alta_vehiculo as alta
from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from atlas_core.alta_vehiculos import ErrorAltaVehiculo, normalizar_patente_alta, normalizar_tipo_alta
from atlas_core.catalogo_vehiculos import cargar_catalogo_vehiculos, migrar_v0_a_v1
from atlas_core.exclusion_local import TurnoEscritura
from tests.test_alta_chofer_mobile import EscritorFalso, bytes_catalogos, raiz  # noqa: F401

ADMIN = {"empresa_id": "mbt", "usuario": "admin.mbt", "rol": "administrador_empresa"}
SUPERVISOR = {"empresa_id": "mbt", "usuario": "sup.mbt", "rol": "supervisor"}


@pytest.fixture
def flota(raiz):  # noqa: F811 - fixture importada
    catalogo = migrar_v0_a_v1({"TR1111": {"tipo": "TRACTO", "alias": []}, "RA2222": {"tipo": "CARRO", "alias": []},
                               "IN3333": {"tipo": "TRACTO", "alias": []}, "OB4444": {"tipo": "CARRO", "alias": []},
                               "RE5555": {"tipo": "CARRO", "alias": []}},
                              fecha=datetime(2026, 12, 1, tzinfo=timezone.utc))
    for v in catalogo["vehiculos"]:
        if v["patente_canonica"] == "IN3333":
            v["estado_vigencia"] = "INACTIVO"
        if v["patente_canonica"] == "OB4444":
            v["estado_calidad"] = "OBSERVADO"
        if v["patente_canonica"] == "RE5555":
            v["estado_calidad"] = "RECHAZADO"
    with TurnoEscritura(raiz):
        (raiz / "catalogos_privados" / "vehiculos.json").write_text(json.dumps(catalogo, indent=2), encoding="utf-8")
        (raiz / "catalogos_privados" / "choferes.json").write_text(
            json.dumps({"116405008": {"nombre": "RAIMUNDO PINEDA", "activo": True}}), encoding="utf-8")
    return raiz


def ejecutar(raiz, *, escritores=None, **datos):  # noqa: F811
    escritores = [] if escritores is None else escritores

    def fabrica(r):
        escritor = EscritorFalso(r)
        escritores.append(escritor)
        return escritor
    return alta.ejecutar(raiz, fabrica_escritor=fabrica, **{"patente": "BC-DF 12", "tipo": "tracto", **datos})


def vehiculo(raiz, patente):  # noqa: F811
    catalogo = cargar_catalogo_vehiculos(raiz / "catalogos_privados" / "vehiculos.json")
    return next((v for v in catalogo.vehiculos if v.patente_canonica == patente), None)


def auditoria(raiz):  # noqa: F811
    ruta = raiz / "operacion" / "actual" / "acciones_operacionales.json"
    return json.loads(ruta.read_text(encoding="utf-8"))["auditoria"] if ruta.exists() else []


# --- validación ---------------------------------------------------------------

@pytest.mark.parametrize("valor, esperado", [("bcdf12", "BCDF12"), ("AB-1234", "AB1234"), ("AB 12.34", "AB1234")])
def test_patente_formato_chileno(valor, esperado):
    assert normalizar_patente_alta(valor) == esperado


@pytest.mark.parametrize("valor", ["", "AB123", "ABC123", "1234AB", "ABCDE1", "AB12345", "AB12C4", "ÑB1234"])
def test_patente_con_formato_invalido(valor):
    with pytest.raises(ErrorAltaVehiculo) as error:
        normalizar_patente_alta(valor)
    assert error.value.codigo == "PATENTE_INVALIDA"


@pytest.mark.parametrize("valor, esperado", [("tracto", "TRACTO"), ("rampla", "CARRO"), ("CARRO", "CARRO"),
                                             ("camion_rigido", "CAMION_RIGIDO"), ("Camión rígido", "CAMION_RIGIDO")])
def test_tipos_admitidos(valor, esperado):
    assert normalizar_tipo_alta(valor) == esperado


@pytest.mark.parametrize("valor", ["", "camioneta", "bus", "TRACTO_CARRO"])
def test_tipo_invalido(valor):
    with pytest.raises(ErrorAltaVehiculo) as error:
        normalizar_tipo_alta(valor)
    assert error.value.codigo == "TIPO_INVALIDO"


# --- alta correcta ------------------------------------------------------------

@pytest.mark.parametrize("tipo, canonico, asignable", [("tracto", "TRACTO", True), ("rampla", "CARRO", True),
                                                       ("camion_rigido", "CAMION_RIGIDO", False)])
def test_alta_registra_confirmado_activo_con_la_accion_oficial(flota, tipo, canonico, asignable):
    otros = [v.a_dict() for v in cargar_catalogo_vehiculos(flota / "catalogos_privados" / "vehiculos.json").vehiculos]
    escritores = []
    r = ejecutar(flota, escritores=escritores, tipo=tipo, actor="JAVIER_DESKTOP")
    assert r["resultado"] == "ALTA_APLICADA" and r["patente"] == "BCDF12" and r["tipo"] == canonico
    assert r["asignable"] is asignable and all(r["verificacion"].values())
    v = vehiculo(flota, "BCDF12")
    assert (v.tipo, v.estado_calidad, v.estado_vigencia, v.confirmado_por) == (canonico, "CONFIRMADO", "ACTIVO", "JAVIER_DESKTOP")
    assert v.vehiculo_id == r["vehiculo_id"] and v.procedencia == "CONFIRMACION_HUMANA"
    assert [(e.tipo, e.actor_proceso) for e in v.evidencias] == [("CONFIRMACION_HUMANA", "JAVIER_DESKTOP")]
    assert [x for x in (v.a_dict() for v in cargar_catalogo_vehiculos(flota / "catalogos_privados" / "vehiculos.json").vehiculos)
            if x["patente_canonica"] != "BCDF12"] == otros
    assert len(escritores) == 1 and escritores[0].intentos == 1 and escritores[0].cerrado  # un solo turno
    assert [(a["accion"], a.get("confirmado_por"), a.get("resultado")) for a in auditoria(flota)] == [
        ("VEHICULO_REGISTRAR", "JAVIER_DESKTOP", "APLICADA")]


def test_tracto_nuevo_disponible_para_asignar_a_un_chofer(flota):
    ejecutar(flota, patente="BCDF12", tipo="tracto", actor="JAVIER_DESKTOP")
    capa = CapaAccionesOperacionales(flota)
    with TurnoEscritura(flota):
        preview = capa.previsualizar("CHOFER_ASIGNAR_VEHICULO", {"chofer": "116405008", "patente": "BCDF12"},
                                     actor="JAVIER_DESKTOP")
    assert preview["estado"] == "PREVIEW", preview
    alta_chofer_mobile.comprobar_vehiculos(flota, {"tracto": "BCDF12"})  # la misma precondición del alta de choferes


def test_con_identidad_el_actor_es_la_persona_de_la_sesion(flota, monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", ADMIN)
    r = ejecutar(flota, actor="JAVIER_DESKTOP")
    assert r["actor"] == "mbt:admin.mbt" and vehiculo(flota, "BCDF12").confirmado_por == "mbt:admin.mbt"
    assert [(a["accion"], a.get("confirmado_por")) for a in auditoria(flota)] == [("VEHICULO_REGISTRAR", "mbt:admin.mbt")]


def test_similares_se_informan_sin_bloquear(flota):
    """TK1111 difiere de TR1111 sólo en K/R (confusión OCR documentada): se advierte, no se bloquea."""
    r = ejecutar(flota, patente="TK1111", solo_validar=True)
    assert r["resultado"] == "VALIDO_SIN_ESCRIBIR" and r["similares"] == ["TR1111"]
    r = ejecutar(flota, patente="TK1111", actor="JAVIER_DESKTOP")
    assert r["resultado"] == "ALTA_APLICADA" and r["similares"] == ["TR1111"]


# --- rechazos sin escritura ---------------------------------------------------

@pytest.mark.parametrize("patente, tipo, codigo", [
    ("TR1111", "tracto", "PATENTE_DUPLICADA"),
    ("tr-1111", "rampla", "PATENTE_DUPLICADA"),   # duplicado aunque se pida con otro tipo
    ("IN3333", "tracto", "PATENTE_INACTIVA"),
    ("OB4444", "rampla", "PATENTE_EN_REVISION"),
    ("RE5555", "rampla", "PATENTE_RECHAZADA"),
    ("AB123", "tracto", "PATENTE_INVALIDA"),
    ("AB1234", "camioneta", "TIPO_INVALIDO"),
])
@pytest.mark.parametrize("solo_validar", [True, False])
def test_rechazos_antes_de_escribir(flota, patente, tipo, codigo, solo_validar):
    antes, escritores = bytes_catalogos(flota), []
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        ejecutar(flota, escritores=escritores, patente=patente, tipo=tipo, solo_validar=solo_validar)
    assert error.value.codigo == codigo and error.value.salida == alta.SALIDA_DATOS
    assert bytes_catalogos(flota) == antes and escritores == [] and auditoria(flota) == []


def test_solo_validar_no_escribe_ni_registra_preview(flota):
    antes = bytes_catalogos(flota)
    r = ejecutar(flota, patente="ab 1234", tipo="rampla", solo_validar=True)
    assert r == {"patente": "AB1234", "tipo": "CARRO", "similares": [], "asignable": True, "resultado": "VALIDO_SIN_ESCRIBIR"}
    assert bytes_catalogos(flota) == antes
    assert not (flota / "operacion" / "actual" / "acciones_operacionales.json").exists()


def test_duplicado_aparecido_al_alinear_bajo_el_turno(flota):
    """Otro equipo dio de alta la misma patente: al tomar el turno se revalida y no se escribe."""
    from atlas_core.catalogo_vehiculos import confirmar_vehiculo

    def al_adquirir(escritor):
        confirmar_vehiculo(flota / "catalogos_privados" / "vehiculos.json", patente="BCDF12", tipo="TRACTO",
                           actor="OTRO_EQUIPO", fuente_decision="SINTETICO", fecha=datetime.now(timezone.utc))
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        alta.ejecutar(flota, patente="BCDF12", tipo="tracto", fabrica_escritor=lambda r: EscritorFalso(r, al_adquirir=al_adquirir))
    assert error.value.codigo == "PATENTE_DUPLICADA"
    assert vehiculo(flota, "BCDF12").confirmado_por == "OTRO_EQUIPO" and auditoria(flota) == []


def test_sin_escritor_configurado(flota):
    antes = bytes_catalogos(flota)
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        alta.ejecutar(flota, patente="BCDF12", tipo="tracto", fabrica_escritor=lambda r: None)
    assert error.value.codigo == "SIN_ESCRITOR_CONFIGURADO" and bytes_catalogos(flota) == antes


def test_escritor_ocupado(flota):
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        alta.ejecutar(flota, patente="BCDF12", tipo="tracto", fabrica_escritor=lambda r: EscritorFalso(r, ocupado=True),
                      adquirir=lambda e: e.adquirir())
    assert error.value.salida == alta.SALIDA_OCUPADO and vehiculo(flota, "BCDF12") is None


# --- permiso propio de la acción ---------------------------------------------

def test_supervisor_no_registra_vehiculos_por_ningun_canal(flota, monkeypatch):
    """La acción exige usuarios.gestionar aunque se pida por el CLI de acciones o B1 (permiso CORREGIR)."""
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", SUPERVISOR)
    antes = bytes_catalogos(flota)
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        ejecutar(flota, actor="JAVIER_DESKTOP")
    assert error.value.codigo == "PERMISO_DENEGADO" and error.value.salida == alta.SALIDA_SIN_ESCRITOR
    with TurnoEscritura(flota):
        preview = CapaAccionesOperacionales(flota).previsualizar(
            "VEHICULO_REGISTRAR", {"patente": "BCDF12", "tipo": "TRACTO"}, actor="JAVIER_DESKTOP")
    assert preview["estado"] == "RECHAZADA" and preview["codigo"] == "PERMISO_DENEGADO"
    assert bytes_catalogos(flota) == antes


def test_sin_sesion_con_exigencia_activa_se_rechaza(flota, monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", None)
    monkeypatch.setattr(idn, "exigencia_activa", lambda: True)
    with TurnoEscritura(flota):
        preview = CapaAccionesOperacionales(flota).previsualizar(
            "VEHICULO_REGISTRAR", {"patente": "BCDF12", "tipo": "TRACTO"}, actor="JAVIER_DESKTOP")
    assert preview["codigo"] == "PERMISO_DENEGADO"


def test_otras_acciones_no_cambian_sin_permiso_propio(flota, monkeypatch):
    import atlas_core.identidad as idn
    monkeypatch.setattr(idn, "_sesion_proceso", SUPERVISOR)
    with TurnoEscritura(flota):
        preview = CapaAccionesOperacionales(flota).previsualizar(
            "CHOFER_ASIGNAR_VEHICULO", {"chofer": "116405008", "patente": "TR1111"}, actor="JAVIER_DESKTOP")
    assert preview["estado"] == "PREVIEW", preview


def test_permiso_en_la_puerta_de_identidad():
    from atlas_core.identidad import CAPACIDADES, GESTIONAR
    assert CAPACIDADES["alta_vehiculo.py"] == GESTIONAR


# --- CLI ----------------------------------------------------------------------

def test_cli_alta_y_rechazo(flota, monkeypatch):
    import functools
    monkeypatch.setattr(alta, "ejecutar", functools.partial(alta.ejecutar, fabrica_escritor=lambda r: EscritorFalso(r)))
    texto = io.StringIO()
    with redirect_stdout(texto):
        codigo = alta.main(["--raiz-atlas", str(flota), "--patente", "BCDF12", "--tipo", "rampla", "--actor", "JAVIER_DESKTOP"])
    salida = json.loads(texto.getvalue())
    assert codigo == 0 and salida["resultado"] == "ALTA_APLICADA" and salida["tipo"] == "CARRO", salida
    texto = io.StringIO()
    with redirect_stdout(texto):
        codigo = alta.main(["--raiz-atlas", str(flota), "--patente", "BCDF12", "--tipo", "rampla", "--solo-validar"])
    salida = json.loads(texto.getvalue())
    assert codigo == alta.SALIDA_DATOS and salida["codigo"] == "PATENTE_DUPLICADA"


def test_raiz_de_otra_empresa_se_rechaza_antes_de_leer(flota, monkeypatch):
    from atlas_core import aislamiento_empresas as ae
    def ajena(raiz):
        raise ae.ErrorAislamiento("RAIZ_DE_OTRA_EMPRESA", f"andes-prueba: {raiz}")
    monkeypatch.setattr(ae, "exigir_raiz_de_proceso", ajena)
    monkeypatch.setattr(alta, "revisar", lambda *a, **k: pytest.fail("no debe leer el catálogo"))
    with pytest.raises(alta_chofer_mobile.ErrorAlta) as error:
        ejecutar(flota, solo_validar=True)
    assert error.value.codigo == "RAIZ_DE_OTRA_EMPRESA" and error.value.salida == alta.SALIDA_SIN_ESCRITOR
