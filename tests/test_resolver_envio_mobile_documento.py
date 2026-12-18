"""Asociación manual de un envío Mobile desde Desktop (casos reales 492295 y
492263, 26/11/2026): la guía debe quedar DENTRO del viaje elegido, no sólo el
envío marcado como asociado. Copias sintéticas en tmp_path; nunca G:."""
from __future__ import annotations

import csv
import json

import pytest

import resolver_envio_mobile as resolver_mod
from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from tests.test_acciones_operacionales import COLUMNAS, _EscritorDisponible, _fila, entorno  # noqa: F401

ENVIO = "49bfa2fd-4013-4da2-b1fa-2e1621b970bc"
ARCHIVO = f"mobile/{ENVIO}/original.jpg"


def _filas(e):
    with e["dataset"].open(encoding="utf-8-sig", newline="") as archivo:
        return {f["archivo"]: f for f in csv.DictReader(archivo, delimiter=";")}


def _escribir(e, filas):
    with e["dataset"].open("w", newline="", encoding="utf-8-sig") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";")
        escritor.writeheader()
        escritor.writerows(filas)


def _envio(e, envio_id=ENVIO, **extra):
    carpeta = e["raiz"] / "operacion" / "mobile" / "envios" / envio_id
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "original.jpg").write_bytes(b"foto-original")
    registro = {"schema_version": 1, "envio_id": envio_id, "estado": "REQUIERE_REVISION",
                "foto_original": "original.jpg", "imagen_mime": "image/jpeg", "observacion": "Carga en versalles",
                "datos_ocr": {"numero_guia": "500003"}, "resultado_asociacion": {"candidatos": []}, **extra}
    (carpeta / "envio.json").write_text(json.dumps(registro), encoding="utf-8")
    return carpeta


def _capa(e):
    return CapaAccionesOperacionales(e["raiz"], fabrica_escritor=lambda: _EscritorDisponible())


@pytest.fixture
def con_envio(entorno):  # noqa: F811
    filas = list(_filas(entorno).values())
    filas.append(_fila("500003", archivo=ARCHIVO, numero_transporte="No encontrado"))
    # P-028: guía y viaje con chofer y fecha legibles (la confirmación de un
    # clic exige comprobar ambos; si falta alguno pide una segunda confirmación).
    for f in filas:
        f["fecha"] = f.get("fecha") or "18-09-2026"
    _escribir(entorno, filas)
    entorno["carpeta"] = _envio(entorno)
    return entorno


def test_asociacion_manual_incorpora_la_guia_al_viaje_por_el_canal_oficial(con_envio):
    e = con_envio
    capa = _capa(e)
    r = resolver_mod.resolver(e["raiz"], ENVIO, "0000900001", capa=capa)
    assert r["ok"] and r["documento_incorporado"] and r["correccion_documental"]["antes"] == "No encontrado"
    filas = _filas(e)
    assert filas[ARCHIVO]["numero_transporte"] == "0000900001"
    assert {f["numero_transporte"] for f in filas.values()} == {"0000900001"}  # ningún viaje nuevo
    registro = json.loads((e["carpeta"] / "envio.json").read_text(encoding="utf-8"))
    assert registro["estado"] == "ASOCIADO" and registro["observacion"] == "Carga en versalles"
    assert registro["resultado_asociacion"]["estado"] == "ASOCIADO_MANUALMENTE"
    assert (e["carpeta"] / "original.jpg").read_bytes() == b"foto-original"
    [auditoria] = capa.auditoria()
    assert auditoria["accion"] == "DOCUMENTO_CORREGIR_CAMPO" and auditoria["confirmado_por"] == "JAVIER_DESKTOP"
    ledger = json.loads((e["actual"] / "decisiones_aplicadas.json").read_text(encoding="utf-8"))["aplicaciones"]
    [asiento] = [a for a in ledger if a.get("campo") == "numero_transporte"]
    assert asiento["valor_corregido"] == "0000900001" and asiento["documento"]["archivo"] == ARCHIVO


def test_guia_de_otro_viaje_no_se_mueve_y_el_envio_sigue_pendiente(con_envio):
    e = con_envio
    filas = list(_filas(e).values())
    for f in filas:
        if f["archivo"] == ARCHIVO:
            f["numero_transporte"] = "0000900002"
    filas.append(_fila("500004", numero_transporte="0000900001"))
    _escribir(e, filas)
    antes = e["dataset"].read_bytes()
    with pytest.raises(ValueError, match="ya pertenece al transporte 0000900002"):
        resolver_mod.resolver(e["raiz"], ENVIO, "0000900001", capa=_capa(e))
    assert e["dataset"].read_bytes() == antes
    assert json.loads((e["carpeta"] / "envio.json").read_text(encoding="utf-8"))["estado"] == "REQUIERE_REVISION"


def test_correccion_rechazada_deja_el_envio_pendiente(con_envio, monkeypatch):
    e = con_envio

    class CapaRechaza:
        def previsualizar(self, *a, **k):
            return {"estado": "RECHAZADA", "mensaje": "campo fijado por decisión humana"}

    with pytest.raises(ValueError, match="fijado por decisión humana"):
        resolver_mod.resolver(e["raiz"], ENVIO, "0000900001", capa=CapaRechaza())
    assert _filas(e)[ARCHIVO]["numero_transporte"] == "No encontrado"
    assert json.loads((e["carpeta"] / "envio.json").read_text(encoding="utf-8"))["estado"] == "REQUIERE_REVISION"


def test_envio_sin_documento_conserva_la_asociacion_de_observacion(entorno):  # noqa: F811
    carpeta = _envio(entorno, "2d8e88d3-e4d6-4109-9008-496e126751e6")
    antes = entorno["dataset"].read_bytes()

    class SinCapa:
        def previsualizar(self, *a, **k):
            raise AssertionError("sin documento no se corrige nada")

    # P-028: sin documento leído no se puede comprobar chofer ni fecha. La
    # primera confirmación sólo muestra la advertencia y no une nada.
    with pytest.raises(ValueError, match="Este envío no tiene documento leído") as aviso:
        resolver_mod.resolver(entorno["raiz"], "2d8e88d3-e4d6-4109-9008-496e126751e6", "900001", capa=SinCapa())
    assert "vuelva a confirmar con el mismo transporte (900001)" in str(aviso.value)
    assert entorno["dataset"].read_bytes() == antes
    assert json.loads((carpeta / "envio.json").read_text(encoding="utf-8"))["estado"] == "REQUIERE_REVISION"
    # La segunda confirmación explícita, sobre la misma advertencia, une el envío.
    r = resolver_mod.resolver(entorno["raiz"], "2d8e88d3-e4d6-4109-9008-496e126751e6", "0000900001", capa=SinCapa())
    assert r["ok"] and not r["documento_incorporado"]
    assert entorno["dataset"].read_bytes() == antes
    registro = json.loads((carpeta / "envio.json").read_text(encoding="utf-8"))
    assert registro["estado"] == "ASOCIADO"
    confirmada = registro["resultado_asociacion"]["advertencia_integridad_confirmada"]
    assert "no tiene documento leído" in confirmada["advertencia"] and confirmada["confirmada_en"]
    assert "advertencia_integridad_mostrada" not in registro


def _sin_cambios(e):
    return e["dataset"].read_bytes(), (e["carpeta"] / "envio.json").read_bytes()


def _assert_sin_cambios(e, antes):
    assert _sin_cambios(e) == antes
    assert json.loads((e["carpeta"] / "envio.json").read_text(encoding="utf-8"))["estado"] == "REQUIERE_REVISION"


# Caso real 493585 (14/12/2026): transporte nuevo, aún sin guías en la operación.
def test_transporte_nuevo_crea_el_viaje_por_el_canal_oficial(con_envio):
    e = con_envio
    capa = _capa(e)
    r = resolver_mod.resolver(e["raiz"], ENVIO, "0000999999", capa=capa)
    assert r["ok"] and r["documento_incorporado"] and r["transporte_nuevo"]
    filas = _filas(e)
    assert filas[ARCHIVO]["numero_transporte"] == "0000999999"
    assert [f["numero_guia"] for f in filas.values() if f["numero_transporte"] == "0000999999"] == ["500003"]
    assert {f["numero_transporte"] for a, f in filas.items() if a != ARCHIVO} == {"0000900001"}  # nada más se mueve
    registro = json.loads((e["carpeta"] / "envio.json").read_text(encoding="utf-8"))
    assert registro["estado"] == "ASOCIADO"
    assert registro["resultado_asociacion"]["transporte_nuevo"] is True
    assert registro["resultado_asociacion"]["numero_transporte"] == "0000999999"
    [auditoria] = capa.auditoria()
    assert auditoria["accion"] == "DOCUMENTO_CORREGIR_CAMPO" and auditoria["confirmado_por"] == "JAVIER_DESKTOP"
    ledger = json.loads((e["actual"] / "decisiones_aplicadas.json").read_text(encoding="utf-8"))["aplicaciones"]
    [asiento] = [a for a in ledger if a.get("campo") == "numero_transporte"]
    assert asiento["valor_corregido"] == "0000999999"


def test_transporte_nuevo_con_espacios_se_normaliza(con_envio):
    r = resolver_mod.resolver(con_envio["raiz"], ENVIO, " 0000999999 ", capa=_capa(con_envio))
    assert r["transporte_nuevo"] and _filas(con_envio)[ARCHIVO]["numero_transporte"] == "0000999999"


# P-028 (493929): «376322» ya no se rechaza; es 0000376322 (ver
# tests/test_p028_transporte_equivalente.py). Sigue sin aceptarse lo que no
# es un número de transporte completo.
@pytest.mark.parametrize("transporte, motivo", [
    ("00003763221", "más de 10 dígitos"), ("0000000000", "no es un número de transporte válido"),
    ("ABCDEFGHIJ", "sólo puede tener dígitos"), ("37632", "parece incompleto")])
def test_transporte_nuevo_con_formato_no_confiable_se_rechaza_sin_tocar_nada(con_envio, transporte, motivo):
    antes = _sin_cambios(con_envio)
    with pytest.raises(ValueError, match=motivo):
        resolver_mod.resolver(con_envio["raiz"], ENVIO, transporte, capa=_capa(con_envio))
    _assert_sin_cambios(con_envio, antes)


def test_transporte_nuevo_sin_documento_se_rechaza(entorno):  # noqa: F811
    carpeta = _envio(entorno, "2d8e88d3-e4d6-4109-9008-496e126751e6")
    antes = entorno["dataset"].read_bytes()
    with pytest.raises(ValueError, match="no tiene documento"):
        resolver_mod.resolver(entorno["raiz"], "2d8e88d3-e4d6-4109-9008-496e126751e6", "0000999999",
                              capa=_capa(entorno))
    assert entorno["dataset"].read_bytes() == antes
    assert json.loads((carpeta / "envio.json").read_text(encoding="utf-8"))["estado"] == "REQUIERE_REVISION"


@pytest.mark.parametrize("transporte", ["0000999999", "0000900001"])
def test_guia_ya_registrada_en_otro_documento_no_se_duplica(con_envio, transporte):
    e = con_envio
    filas = list(_filas(e).values())
    filas.append(_fila("500003", archivo="500003.jpeg", numero_transporte="0000900005"))
    _escribir(e, filas)
    antes = _sin_cambios(e)
    with pytest.raises(ValueError, match="ya está registrada en el transporte 0000900005"):
        resolver_mod.resolver(e["raiz"], ENVIO, transporte, capa=_capa(e))
    _assert_sin_cambios(e, antes)


def test_transporte_existente_de_otro_chofer_se_rechaza(con_envio):
    e = con_envio
    filas = list(_filas(e).values())
    for f in filas:
        if f["archivo"] == ARCHIVO:
            f["rut_chofer"], f["chofer"] = "15454297-3", "RODRIGO NAHUELÑIR"
    _escribir(e, filas)
    antes = _sin_cambios(e)
    with pytest.raises(ValueError, match="pertenece a otro chofer"):
        resolver_mod.resolver(e["raiz"], ENVIO, "0000900001", capa=_capa(e))
    _assert_sin_cambios(e, antes)


def test_transporte_existente_de_otra_fecha_se_rechaza(con_envio):
    e = con_envio
    filas = list(_filas(e).values())
    for f in filas:
        f["fecha"] = "13-12-2026" if f["archivo"] != ARCHIVO else "14-12-2026"
    _escribir(e, filas)
    antes = _sin_cambios(e)
    with pytest.raises(ValueError, match="es del 13-12-2026"):
        resolver_mod.resolver(e["raiz"], ENVIO, "0000900001", capa=_capa(e))
    _assert_sin_cambios(e, antes)


def test_transporte_existente_mismo_chofer_y_fecha_sigue_asociando(con_envio):
    e = con_envio
    filas = list(_filas(e).values())
    for f in filas:
        f["fecha"] = "14-12-2026"
    _escribir(e, filas)
    r = resolver_mod.resolver(e["raiz"], ENVIO, "0000900001", capa=_capa(e))
    assert r["ok"] and not r["transporte_nuevo"]


class _CapaQueReconciliaElEnvio:
    """Capa real; al ejecutar, imita la reconciliación post-decisión de Mobile
    (atlas_core.mobile) que deja el envío de la guía en ASOCIADO por sí sola."""

    def __init__(self, e, estado="ASOCIADO"):
        self._capa, self._e, self._estado = _capa(e), e, estado

    def previsualizar(self, *a, **k):
        return self._capa.previsualizar(*a, **k)

    def ejecutar(self, *a, **k):
        resultado = self._capa.ejecutar(*a, **k)
        ruta = self._e["carpeta"] / "envio.json"
        registro = json.loads(ruta.read_text(encoding="utf-8"))
        registro["estado"] = self._estado
        ruta.write_text(json.dumps(registro), encoding="utf-8")
        return resultado


@pytest.mark.parametrize("transporte", ["0000999999", "0000900001"])
def test_envio_reasociado_por_la_propia_correccion_no_es_error(con_envio, transporte):
    e = con_envio
    r = resolver_mod.resolver(e["raiz"], ENVIO, transporte, capa=_CapaQueReconciliaElEnvio(e))
    assert r["ok"] and r["correccion_documental"]["despues"] == transporte
    registro = json.loads((e["carpeta"] / "envio.json").read_text(encoding="utf-8"))
    assert registro["estado"] == "ASOCIADO"
    assert registro["resultado_asociacion"]["estado"] == "ASOCIADO_MANUALMENTE"
    assert registro["resultado_asociacion"]["numero_transporte"] == transporte


def test_envio_cambiado_a_otro_estado_durante_la_correccion_se_informa(con_envio):
    e = con_envio
    with pytest.raises(ValueError, match="ya no está pendiente"):
        resolver_mod.resolver(e["raiz"], ENVIO, "0000999999", capa=_CapaQueReconciliaElEnvio(e, estado="ERROR"))
