"""Simula sobre una COPIA aislada la recuperación de la guía 493836 (archivo 493836.jpeg, fila ERROR)
mediante la edición integral de ficha B1 (@ficha-lote), igual que Desktop.

Uso (cwd = C:/Atlas/Proyecto-Atlas, PYTHONPATH = ese directorio):
    python simular_lote.py <fixture> <salida> <etiqueta> <valores.json> [fase]

fase: "uno" = un solo lote con todos los campos (incluido el folio);
      "dos" = primero el folio solo y después el resto.
Sin credenciales Cloud, con proxy inválido y escritor simulado: nada sale a la red ni toca la raíz real
(memoria validacion-copia-escritor-real-cloud)."""
from __future__ import annotations

import csv
import io
import json
import os
import shutil
import sys
from pathlib import Path

fixture, salida, etiqueta, valores_json = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
fase = sys.argv[5] if len(sys.argv) > 5 else "uno"
for clave in ("ATLAS_CLOUD_MOTOR_TOKEN", "ATLAS_CLOUD_MOTOR_URL", "ATLAS_DATA_DIR", "ATLAS_CATALOGOS_DIR"):
    os.environ.pop(clave, None)
trabajo = (salida / etiqueta).resolve()
assert "AtlasTrabajo" not in str(trabajo) and not str(trabajo).upper().startswith("G:")
if trabajo.exists():
    raise SystemExit(f"{trabajo} ya existe")
shutil.copytree(fixture / "Atlas", trabajo / "Atlas")
(trabajo / "local").mkdir(parents=True)
raiz = trabajo / "Atlas"
os.environ["ATLAS_DATA_DIR"] = str(raiz)
os.environ["LOCALAPPDATA"] = str(trabajo / "local")
os.environ["HTTP_PROXY"] = os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
os.environ["NO_PROXY"] = ""
csv.field_size_limit(2**31 - 1)
sys.stdout.reconfigure(encoding="utf-8")

from atlas_core import acciones_operacionales as ao  # noqa: E402
from atlas_core import b1_operador  # noqa: E402
from atlas_core.edicion_ficha_b1 import codificar_lote  # noqa: E402

ARCHIVO = "493836.jpeg"
valores: dict[str, str] = json.loads(valores_json.read_text(encoding="utf-8"))


class EscritorSimulado:
    vigente = True

    def adquirir(self):
        return True

    def cerrar(self):
        pass


def leer_csv(ruta: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(ruta.read_text(encoding="utf-8-sig"), newline=""), delimiter=";"))


actual = raiz / "operacion" / "actual"
dataset = actual / "analisis_completo_guias.csv"


def fila_objetivo() -> list[dict]:
    return [f for f in leer_csv(dataset) if f["archivo"] == ARCHIVO]


antes = fila_objetivo()
assert len(antes) == 1, antes
antes = antes[0]
filas_antes = leer_csv(dataset)
otras_antes = {f["archivo"]: f for f in filas_antes if f["archivo"] != ARCHIVO}
ledger_antes = len(json.loads((actual / "decisiones_aplicadas.json").read_text(encoding="utf-8"))["aplicaciones"])
auditoria_antes = len(json.loads((actual / "acciones_operacionales.json").read_text(encoding="utf-8"))["auditoria"])

capa = ao.CapaAccionesOperacionales(raiz, fabrica_escritor=lambda: EscritorSimulado())
b1 = b1_operador.OperadorB1(raiz, usuario="JAVIER_DESKTOP", capa=capa)
pasos = []


def lote(conv: str, campos: dict[str, str], guia: str) -> None:
    cambios = [{"archivo": ARCHIVO, "numero_guia": guia, "campo": c, "valor": v} for c, v in campos.items()]
    texto = codificar_lote(cambios)
    p = b1.atender(conv, texto)
    paso = {"conv": conv, "cambios": cambios, "preview_estado": p.get("estado"), "preview_mensaje": p.get("mensaje"),
            "preview_tablas": p.get("tablas")}
    print("PREVIEW", conv, p.get("estado"))
    print(p.get("mensaje"))
    print(json.dumps(p.get("tablas"), ensure_ascii=False)[:4000])
    if p.get("estado") == "PREVIEW_PENDIENTE":
        r = b1.atender(conv, "sí")
        paso.update(confirmar_estado=r.get("estado"), confirmar_mensaje=r.get("mensaje"), confirmar_tablas=r.get("tablas"))
        print("CONFIRMAR", r.get("estado"))
        print(r.get("mensaje"))
    pasos.append(paso)


if fase == "capa":
    # Fase 1 por el canal script de desktop_operacion: acciones_operacionales_cli previsualizar/ejecutar
    # (allí el OCR es EasyOCR y ATLAS_OCR_MANUAL=0).
    os.environ["ATLAS_OCR_PROVIDER"] = os.environ.get("SIM_OCR", "easyocr")
    os.environ["ATLAS_OCR_MANUAL"] = "0"
    prev = capa.previsualizar("DOCUMENTO_RECUPERAR_NUMERO_GUIA", {"archivo": ARCHIVO,
                              "referencia": "Recuperación puntual 493836 (fila ERROR por fecha truncada)"},
                              actor="JAVIER_DESKTOP", origen="HUMANO")
    print("FOLIO PREVIEW", json.dumps(prev, ensure_ascii=False, default=str)[:3000])
    paso = {"conv": "capa-folio", "preview": prev}
    if prev.get("estado") == "PREVIEW_PENDIENTE" or prev.get("token"):
        eje = capa.ejecutar(prev["token"], actor="JAVIER_DESKTOP", confirmado_por="JAVIER_DESKTOP",
                            accion_esperada="DOCUMENTO_RECUPERAR_NUMERO_GUIA")
        print("FOLIO EJECUTAR", json.dumps(eje, ensure_ascii=False, default=str)[:3000])
        paso["ejecutar"] = eje
    pasos.append(paso)
    resto = {c: v for c, v in valores.items() if c != "numero_guia"}
    if fila_objetivo()[0]["numero_guia"] == valores["numero_guia"]:
        lote("r493836-sim-resto", resto, valores["numero_guia"])
elif fase == "dos":
    lote("r493836-sim-folio", {"numero_guia": valores["numero_guia"]}, "")
    resto = {c: v for c, v in valores.items() if c != "numero_guia"}
    lote("r493836-sim-resto", resto, valores["numero_guia"])
else:
    lote("r493836-sim-uno", valores, "")

despues_l = fila_objetivo()
despues = despues_l[0] if len(despues_l) == 1 else {}
filas_despues = leer_csv(dataset)
otras_despues = {f["archivo"]: f for f in filas_despues if f["archivo"] != ARCHIVO}
otras_distintas = sorted(a for a in set(otras_antes) | set(otras_despues) if otras_antes.get(a) != otras_despues.get(a))
estado = json.loads((actual / "estado_operacion.json").read_text(encoding="utf-8"))
viajes = leer_csv(raiz / estado["reporte_vigente"] / "viajes.csv")
transporte = despues.get("numero_transporte", "")
viaje = [v for v in viajes if transporte and v.get("numero_transporte") == transporte]
sin_transporte = leer_csv(raiz / estado["reporte_vigente"] / "documentos_sin_transporte.csv")
registro = json.loads((actual / "acciones_operacionales.json").read_text(encoding="utf-8"))
nuevos = registro["auditoria"][auditoria_antes:]
ledger = json.loads((actual / "decisiones_aplicadas.json").read_text(encoding="utf-8"))["aplicaciones"]
decisiones = json.loads((actual / "decisiones_pendientes.json").read_text(encoding="utf-8"))["decisiones"]
resultado = {
    "fase": fase,
    "filas_total_antes": len(filas_antes), "filas_total_despues": len(filas_despues),
    "filas_del_archivo_despues": len(despues_l),
    "campos_cambiados": {k: (antes.get(k), despues.get(k)) for k in despues if antes.get(k) != despues.get(k)},
    "fila_despues": despues,
    "otras_filas_distintas": otras_distintas,
    "reporte_vigente": estado["reporte_vigente"],
    "viaje": viaje,
    "en_documentos_sin_transporte": [f.get("archivo") for f in sin_transporte if f.get("archivo") == ARCHIVO],
    "decisiones_de_la_guia": [d for d in decisiones if (d.get("documento") or {}).get("archivo") == ARCHIVO],
    "auditoria_nuevos": [{k: a.get(k) for k in ("accion", "actor", "origen", "confirmado_por", "referencia", "antes", "despues", "resultado")} for a in nuevos],
    "ledger_nuevos": len(ledger) - ledger_antes,
    "pasos": pasos,
}
(trabajo / "resultado.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print("RESUMEN", json.dumps({k: resultado[k] for k in ("filas_total_antes", "filas_total_despues", "filas_del_archivo_despues", "otras_filas_distintas", "ledger_nuevos")}, ensure_ascii=False))
