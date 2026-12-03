"""P0 procesamiento redundante en correcciones (sintético).

Un lote de ficha aplica cada acción, pero reconcilia, revalida, converge y
regenera el reporte UNA vez sobre el estado final conjunto; la vista previa
del lote registra sus previews en una sola escritura y no carga el OCR; una
corrección de hora recalcula la permanencia de la guía (igual que el viaje).
"""
from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from atlas_core import acciones_operacionales as ao
from atlas_core.acciones_operacionales import ACCIONES, CapaAccionesOperacionales
from atlas_core.b1_operador import OperadorB1
from atlas_core.edicion_ficha_b1 import codificar_lote
from tests.test_acciones_operacionales import entorno  # noqa: F401 -- fixture
from tests.test_edicion_ficha_b1 import CONV, b1, cambio, filas, ledger  # noqa: F401

CUATRO = [("500001", "peso_kg", "12000"), ("500001", "hora_entrada_aza", "07:12"),
          ("500002", "peso_kg", "8000"), ("500002", "patente_rampla", "JF9575")]
VOLATILES = {"fecha", "decision_id", "token", "auditoria_id", "creado_en", "registrado_en", "actualizado_en",
             "aplicado_en", "respaldo", "fecha_aplicacion", "timestamp", "fecha_ingesta_utc", "lote", "generado_en"}


def _contar(monkeypatch, *nombres) -> dict[str, int]:
    cuenta = {n: 0 for n in nombres}
    for nombre in nombres:
        original = getattr(CapaAccionesOperacionales, nombre)

        def envoltura(self, *args, _n=nombre, _o=original, **kwargs):
            cuenta[_n] += 1
            return _o(self, *args, **kwargs)
        monkeypatch.setattr(CapaAccionesOperacionales, nombre, envoltura)
    return cuenta


def _sin_volatiles(valor):
    if isinstance(valor, dict):
        return {k: _sin_volatiles(v) for k, v in sorted(valor.items()) if k not in VOLATILES}
    if isinstance(valor, list):
        return [_sin_volatiles(v) for v in valor]
    return valor


def _reescribir_fila(entorno, guia, **valores):  # noqa: F811
    with entorno["dataset"].open(encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo, delimiter=";")
        columnas, todas = lector.fieldnames, list(lector)
    for fila in todas:
        if fila["numero_guia"] == guia:
            fila.update(valores)
    with entorno["dataset"].open("w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=columnas, delimiter=";")
        escritor.writeheader()
        escritor.writerows(todas)


# ------------------------------------------------------ derivados del lote


def test_lote_corre_los_derivados_una_sola_vez(entorno, b1, monkeypatch):  # noqa: F811
    assert b1.atender(CONV, codificar_lote([cambio(*c) for c in CUATRO]))["estado"] == "PREVIEW_PENDIENTE"
    cuenta = _contar(monkeypatch, "_regenerar_reporte", "_reconciliar", "_revalidar_guias", "_aplicar_confirmado")
    resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "EJECUTADA", resultado
    assert cuenta["_aplicar_confirmado"] == 4
    assert cuenta["_regenerar_reporte"] == 1 and cuenta["_reconciliar"] <= 1 and cuenta["_revalidar_guias"] <= 1, cuenta
    registro = json.loads((entorno["actual"] / "acciones_operacionales.json").read_text(encoding="utf-8"))
    aplicadas = [a for a in registro["auditoria"] if a.get("resultado") == "APLICADA"][-4:]
    assert len({a["token"] for a in aplicadas}) == 4
    for asiento in aplicadas:  # cada acción conserva su auditoría y declara el derivado conjunto
        derivados = asiento["resultado_publico"]["derivados_lote"]
        assert sorted(derivados["tokens"]) == sorted(a["token"] for a in aplicadas)
        assert derivados["reporte"]["regenerado"] is True


def test_lote_deja_el_mismo_estado_que_aplicar_una_por_una(entorno, b1, tmp_path):  # noqa: F811
    gemela = tmp_path / "gemela"
    shutil.copytree(entorno["raiz"], gemela)
    assert b1.atender(CONV, codificar_lote([cambio(*c) for c in CUATRO]))["estado"] == "PREVIEW_PENDIENTE"
    assert b1.atender(CONV, "sí")["estado"] == "EJECUTADA"
    individual = OperadorB1(gemela, usuario="JAVIER_DESKTOP")
    for c in CUATRO:  # cuatro lotes de una acción: derivados inmediatamente tras cada una
        assert individual.atender("uno", codificar_lote([cambio(*c)]))["estado"] == "PREVIEW_PENDIENTE"
        assert individual.atender("uno", "sí")["estado"] == "EJECUTADA"
    entorno_gemelo = {"dataset": gemela / "operacion" / "actual" / "analisis_completo_guias.csv",
                      "actual": gemela / "operacion" / "actual"}
    assert _sin_volatiles(filas(entorno)) == _sin_volatiles(filas(entorno_gemelo))
    assert _sin_volatiles(ledger(entorno)) == _sin_volatiles(ledger(entorno_gemelo))
    bandeja = [json.loads((e["actual"] / "decisiones_pendientes.json").read_text(encoding="utf-8"))
               for e in (entorno, entorno_gemelo)]
    assert _sin_volatiles(bandeja[0]) == _sin_volatiles(bandeja[1])


def test_planta_de_origen_no_difiere_sus_derivados(entorno):  # noqa: F811
    capa = CapaAccionesOperacionales(entorno["raiz"])
    otra = next(d for n, d in ACCIONES.items() if n != "DOCUMENTO_CORREGIR_PLANTA_ORIGEN")
    assert not capa._difiere(otra, {})  # fuera de un lote nada se difiere
    with capa.derivados_diferidos():
        assert capa._difiere(otra, {})
        assert not capa._difiere(ACCIONES["DOCUMENTO_CORREGIR_PLANTA_ORIGEN"], {})
        assert not capa._difiere(otra, {"confirmacion_recuperable": True})
        with pytest.raises(RuntimeError):
            with capa.derivados_diferidos():
                pass
    assert capa._diferidos is None


# ------------------------------------------------------------ vista previa


def test_vista_previa_del_lote_escribe_el_registro_una_vez(entorno, b1, monkeypatch):  # noqa: F811
    cuenta = _contar(monkeypatch, "_guardar_registro")
    preview = b1.atender(CONV, codificar_lote([cambio(*c) for c in CUATRO]))
    assert preview["estado"] == "PREVIEW_PENDIENTE"
    assert cuenta["_guardar_registro"] == 1
    registro = json.loads((entorno["actual"] / "acciones_operacionales.json").read_text(encoding="utf-8"))
    assert len(registro["previews"]) == 4


def test_vista_previa_rechazada_no_registra_previews(entorno, b1, monkeypatch):  # noqa: F811
    ruta = entorno["actual"] / "acciones_operacionales.json"
    antes = ruta.read_bytes() if ruta.exists() else None
    cuenta = _contar(monkeypatch, "_guardar_registro")
    r = b1.atender(CONV, codificar_lote([cambio("500001", "peso_kg", "12000"),
                                         cambio("500001", "localidad_entrega", "NARNIA")]))
    assert r["estado"] == "RECHAZADA"
    assert cuenta["_guardar_registro"] == 0
    assert (ruta.read_bytes() if ruta.exists() else None) == antes


def test_modulos_de_la_vista_previa_no_cargan_el_ocr():
    codigo = ("import sys; import atlas_core.b1_operador, atlas_core.edicion_ficha_b1, "
              "atlas_core.reprocesamiento_reparador, atlas_core.acciones_operacionales; "
              "cargados = [m for m in ('easyocr', 'torch', 'rapidocr_onnxruntime') if m in sys.modules]; "
              "print(cargados); sys.exit(1 if cargados else 0)")
    raiz = Path(__file__).resolve().parents[1]
    salida = subprocess.run([sys.executable, "-c", codigo], cwd=raiz, capture_output=True, text=True,
                            env={**__import__("os").environ, "PYTHONPATH": str(raiz)}, timeout=120)
    assert salida.returncode == 0, salida.stdout + salida.stderr


# ------------------------------------------------------------- permanencia


def test_corregir_hora_recalcula_la_permanencia_de_la_guia(entorno, b1):  # noqa: F811
    _reescribir_fila(entorno, "500001", hora_entrada_aza="05:39", hora_salida_aza="11:06", permanencia_minutos="327")
    assert b1.atender(CONV, codificar_lote([cambio("500001", "hora_entrada_aza", "09:39")]))["estado"] \
        == "PREVIEW_PENDIENTE"
    assert b1.atender(CONV, "sí")["estado"] == "EJECUTADA"
    fila = filas(entorno)["500001"]
    assert (fila["hora_entrada_aza"], fila["permanencia_minutos"]) == ("09:39", "87")


def test_salida_anterior_a_la_entrada_deja_permanencia_no_determinada(entorno, b1):  # noqa: F811
    _reescribir_fila(entorno, "500001", hora_entrada_aza="05:39", hora_salida_aza="11:06", permanencia_minutos="327")
    assert b1.atender(CONV, codificar_lote([cambio("500001", "hora_salida_aza", "04:00")]))["estado"] \
        == "PREVIEW_PENDIENTE"
    assert b1.atender(CONV, "sí")["estado"] == "EJECUTADA"
    assert filas(entorno)["500001"]["permanencia_minutos"] == "No determinada"


def test_permanencia_decidida_por_una_persona_no_se_recalcula(entorno, b1):  # noqa: F811
    _reescribir_fila(entorno, "500001", hora_entrada_aza="05:39", hora_salida_aza="11:06", permanencia_minutos="300")
    ruta = entorno["actual"] / "decisiones_aplicadas.json"
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos["aplicaciones"].append({
        "tipo": "CORRECCION_HUMANA", "campo": "permanencia_minutos", "valor_corregido": "300",
        "documento": {"archivo": "500001.jpeg", "numero_guia": "500001"}, "confirmado_por": "JAVIER_DESKTOP"})
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    assert b1.atender(CONV, codificar_lote([cambio("500001", "hora_entrada_aza", "09:39")]))["estado"] \
        == "PREVIEW_PENDIENTE"
    assert b1.atender(CONV, "sí")["estado"] == "EJECUTADA"
    fila = filas(entorno)["500001"]
    assert (fila["hora_entrada_aza"], fila["permanencia_minutos"]) == ("09:39", "300")


def test_nada_se_difiere_fuera_de_un_lote(entorno):  # noqa: F811
    capa = CapaAccionesOperacionales(entorno["raiz"])
    assert capa._diferidos is None and capa._previews_agrupados is None
    assert ao.DerivadosLote().tokens == []
