"""Cierre auditado, sin reaplicar, de una publicación documental interrumpida
cuyo efecto completo ya quedó confirmado por otra vía (caso real 492737,
token d236fae0, 01/12/2026). Datos sintéticos; nunca producción."""
from __future__ import annotations

import csv
import hashlib
import json

import pytest

import atlas_core.acciones_operacionales as acciones
from atlas_core.acciones_operacionales import CapaAccionesOperacionales, publicacion_documental_incompleta
from atlas_core.decisiones_pendientes import generar_artefacto
from tests.test_acciones_operacionales import _escribir_dataset, _fila, _registrar_obra, _sin_reporte_real, entorno  # noqa: F401


def _sha(ruta):
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _interrumpida(entorno, monkeypatch, *, efecto=True, proteccion=True, reporte=True, bandeja_limpia=True):
    """Publicación DOCUMENTO_ASIGNAR_OBRA cortada antes del ledger (sin
    auditoría) y, después, el mismo efecto dejado por una persona por otra vía."""
    _sin_reporte_real(monkeypatch, [])
    capa = CapaAccionesOperacionales(entorno["raiz"])
    obra_id = _registrar_obra(capa, entorno["cliente"].cliente_id, "OBRA NUEVA SA")
    preview = capa.previsualizar("DOCUMENTO_ASIGNAR_OBRA", {"numero_guia": "500001", "obra_id": obra_id},
                                 actor="B1", origen="B1")
    assert preview["estado"] == "PREVIEW", preview
    nombre = preview["valor_propuesto"]["obra_destino"]
    escribir = acciones.escribir_json_atomico

    def corte(ruta, contenido):
        if ruta.name == "decisiones_aplicadas.json":
            raise SystemExit("corte antes del ledger")
        escribir(ruta, contenido)

    monkeypatch.setattr(acciones, "escribir_json_atomico", corte)
    with pytest.raises(SystemExit):
        capa.ejecutar(preview["token"], actor="B1", origen="B1", confirmado_por="JAVIER_DESKTOP")
    monkeypatch.setattr(acciones, "escribir_json_atomico", escribir)
    assert publicacion_documental_incompleta(entorno["raiz"])
    # --- la otra vía (decisión de Revisión de una persona), más escrituras posteriores
    _escribir_dataset(entorno, [_fila("500001", obra_destino=nombre if efecto else "OBRA VIEJA"),
                                _fila("500002", obra_destino="OBRA OTRA")])
    ledger = json.loads((entorno["actual"] / "decisiones_aplicadas.json").read_text(encoding="utf-8"))
    if proteccion:
        ledger["aplicaciones"].append({
            "decision_id": "d" * 64, "tipo": "OBRA_DESCONOCIDA", "accion": "REGISTRAR", "actor": "JAVIER_DESKTOP",
            "fecha": "2026-12-01T18:17:07+00:00", "obra_id": obra_id, "valor_documental": "OBRA VIEJA",
            "documento": {"archivo": "500001.jpeg", "numero_guia": "500001", "numero_transporte": "0000900001"}})
    (entorno["actual"] / "decisiones_aplicadas.json").write_text(json.dumps(ledger), encoding="utf-8")
    if bandeja_limpia:
        generar_artefacto(ruta_dataset=entorno["dataset"], carpeta_catalogos=entorno["cat"], decisiones=[])
    viajes = entorno["raiz"] / "reportes" / "vigente" / "viajes.csv"
    viajes.parent.mkdir(parents=True)
    with viajes.open("w", newline="", encoding="utf-8-sig") as archivo:
        w = csv.DictWriter(archivo, fieldnames=["numero_transporte", "numeros_guia", "obras_destino"], delimiter=";")
        w.writeheader()
        w.writerow({"numero_transporte": "0000900001", "numeros_guia": "500001 | 500002",
                    "obras_destino": f"{nombre if reporte else 'OBRA VIEJA'} | OBRA OTRA"})
    (entorno["actual"] / "estado_operacion.json").write_text(json.dumps({"reporte_vigente": "reportes/vigente"}),
                                                              encoding="utf-8")
    return preview, obra_id, nombre


def _fotos(entorno):
    return {n: _sha(entorno["actual"] / n) for n in
            ("analisis_completo_guias.csv", "decisiones_aplicadas.json", "decisiones_pendientes.json",
             "estado_operacion.json")}


def test_cierra_sin_reaplicar_y_desbloquea_b1(entorno, monkeypatch):
    preview, obra_id, nombre = _interrumpida(entorno, monkeypatch)
    token = preview["token"]
    registro = entorno["actual"] / "acciones_operacionales.json"
    marca = json.loads(registro.read_text(encoding="utf-8"))["previews"][token]["publicacion_iniciada"]
    respaldo = entorno["raiz"] / marca["respaldo"]
    assert respaldo.is_dir()
    capa = CapaAccionesOperacionales(entorno["raiz"])
    # Mientras siga interrumpida, B1 no lee ni corrige.
    bloqueada = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": "500002", "campo": "obra_destino",
                                                                "valor": "OBRA OTRA 2"}, actor="B1", origen="B1")
    assert bloqueada["codigo"] == "PUBLICACION_INCOMPLETA"

    antes_registro, antes = registro.read_bytes(), _fotos(entorno)
    previa = capa.cerrar_publicacion_con_efecto_confirmado(token)
    assert previa["estado"] == "CIERRE_VERIFICABLE", previa
    assert previa["evidencia"]["plan_sin_cambios"] and previa["evidencia"]["valor_vigente"] == {"obra_destino": nombre}
    assert previa["evidencia"]["protegido_por"][0]["obra_id"] == obra_id
    assert registro.read_bytes() == antes_registro  # la previa no escribe

    for confirmante in ("", "ATLAS_AUTOMATICO", "B1"):
        r = capa.cerrar_publicacion_con_efecto_confirmado(token, confirmado_por=confirmante, aplicar=True)
        assert r["codigo"] == "CONFIRMACION_REQUERIDA"
    assert registro.read_bytes() == antes_registro

    cierre = capa.cerrar_publicacion_con_efecto_confirmado(token, confirmado_por="JAVIER", aplicar=True,
                                                           motivo="efecto confirmado por REGISTRAR")
    assert cierre["estado"] == "CERRADA_SIN_REAPLICAR" and not cierre["idempotente"], cierre
    datos = json.loads(registro.read_text(encoding="utf-8"))
    assert token not in datos["previews"]
    assert not any(a.get("token") == token for a in datos["auditoria"])  # nunca figura como aplicada
    [registrado] = datos["cierres_publicacion"]
    assert registrado["accion_original_aplicada"] is False and registrado["confirmado_por"] == "JAVIER"
    assert registrado["preview"]["publicacion_iniciada"] == marca  # historial íntegro
    assert _fotos(entorno) == antes  # dataset, ledger, bandeja y estado intactos
    ledger = json.loads((entorno["actual"] / "decisiones_aplicadas.json").read_text(encoding="utf-8"))
    assert not any(e.get("decision_id") == f"ACCION_OPERACIONAL:{token}" for e in ledger["aplicaciones"])
    assert respaldo.is_dir()

    assert not publicacion_documental_incompleta(entorno["raiz"])
    nueva = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": "500002", "campo": "obra_destino",
                                                            "valor": "OBRA OTRA 2"}, actor="B1", origen="B1")
    assert nueva["estado"] == "PREVIEW", nueva
    otra = capa.cerrar_publicacion_con_efecto_confirmado(token, confirmado_por="JAVIER", aplicar=True)
    assert otra["idempotente"] and otra["cierre_id"] == cierre["cierre_id"]
    assert len(json.loads(registro.read_text(encoding="utf-8"))["cierres_publicacion"]) == 1
    # El token cerrado no se puede ejecutar después.
    assert capa.ejecutar(token, actor="B1", origen="B1", confirmado_por="JAVIER_DESKTOP")["codigo"] == "TOKEN_DESCONOCIDO"


@pytest.mark.parametrize("falta,codigo", [
    ({"efecto": False}, "PLAN_CON_CAMBIOS"),
    ({"proteccion": False}, "SIN_PROTECCION_HUMANA_EN_LEDGER"),
    ({"reporte": False}, "REPORTE_SIN_EL_VALOR"),
    ({"bandeja_limpia": False}, "DECISIONES_PENDIENTES_DEL_CAMPO"),
])
def test_sin_efecto_completo_no_cierra_ni_escribe(entorno, monkeypatch, falta, codigo):
    preview, _obra, _nombre = _interrumpida(entorno, monkeypatch, **falta)
    registro = entorno["actual"] / "acciones_operacionales.json"
    antes = registro.read_bytes(), _fotos(entorno)
    r = CapaAccionesOperacionales(entorno["raiz"]).cerrar_publicacion_con_efecto_confirmado(
        preview["token"], confirmado_por="JAVIER", aplicar=True)
    assert r["codigo"] == "EFECTO_NO_CONFIRMADO" and codigo in r["mensaje"], r
    assert (registro.read_bytes(), _fotos(entorno)) == antes
    assert publicacion_documental_incompleta(entorno["raiz"])


def test_token_sin_publicacion_interrumpida_no_aplica(entorno, monkeypatch):
    _sin_reporte_real(monkeypatch, [])
    capa = CapaAccionesOperacionales(entorno["raiz"])
    r = capa.cerrar_publicacion_con_efecto_confirmado("0" * 32, confirmado_por="JAVIER", aplicar=True)
    assert r["codigo"] == "CIERRE_NO_APLICABLE"


def test_cli_previa_y_cierre(entorno, monkeypatch, capsys):
    import acciones_operacionales_cli as cli
    preview, _obra, _nombre = _interrumpida(entorno, monkeypatch)
    base = ["--raiz-atlas", str(entorno["raiz"]), "cerrar-publicacion", "--token", preview["token"]]
    assert cli.main(base) == 0
    assert json.loads(capsys.readouterr().out)["estado"] == "CIERRE_VERIFICABLE"
    assert cli.main(base + ["--confirmado-por", "JAVIER", "--aplicar"]) == 0
    assert json.loads(capsys.readouterr().out)["estado"] == "CERRADA_SIN_REAPLICAR"
