"""Mide por etapa las correcciones reales 485469 (lote de ficha) y 492926
(destino desde Revisión + material) sobre una COPIA aislada.

Uso (desde la raíz del worktree, con PYTHONPATH=<worktree>):
    python scripts/validacion_redundancia_correcciones/medir.py <fixture> <caso> <salida> <etiqueta>

<fixture> contiene ``Atlas/`` (estado previo real). Se copia a
<salida>/<etiqueta>/Atlas; LOCALAPPDATA apunta a <salida>/<etiqueta>/local,
sin credenciales Cloud y con proxy inválido (ninguna dirección sale a la red).
La instrumentación vive sólo aquí (envolturas de tiempo), no en el producto.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

fixture, caso, salida, etiqueta = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), sys.argv[4]
for clave in ("ATLAS_CLOUD_MOTOR_TOKEN", "ATLAS_CLOUD_MOTOR_URL", "ATLAS_DATA_DIR", "ATLAS_CATALOGOS_DIR"):
    os.environ.pop(clave, None)
trabajo = (salida / etiqueta).resolve()
assert "AtlasTrabajo" not in str(trabajo) and not str(trabajo).upper().startswith("G:")
if trabajo.exists():
    raise SystemExit(f"{trabajo} ya existe: usa otra etiqueta")
shutil.copytree(fixture / "Atlas", trabajo / "Atlas")
(trabajo / "local").mkdir(parents=True)
raiz = trabajo / "Atlas"
os.environ["LOCALAPPDATA"] = str(trabajo / "local")
os.environ["HTTP_PROXY"] = os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
os.environ["NO_PROXY"] = ""
csv.field_size_limit(2**31 - 1)

from atlas_core import acciones_operacionales as ao  # noqa: E402
from atlas_core import b1_operador, transaccion_lote  # noqa: E402
from atlas_core import reporte_viajes  # noqa: E402
from atlas_core.edicion_ficha_b1 import codificar_lote  # noqa: E402

tiempos: dict[str, list[float]] = defaultdict(list)
fase = {"actual": "-"}


def envolver(objeto, nombre: str, etiqueta_: str | None = None) -> None:
    original = getattr(objeto, nombre)
    clave = etiqueta_ or nombre

    def envoltura(*args, **kwargs):
        inicio = time.perf_counter()
        try:
            return original(*args, **kwargs)
        finally:
            tiempos[f"{fase['actual']}::{clave}"].append(time.perf_counter() - inicio)
    setattr(objeto, nombre, envoltura)


Capa = ao.CapaAccionesOperacionales
for metodo in ("previsualizar", "ejecutar", "_planificar", "_respaldar", "_guardar_registro", "_reconciliar",
               "_revalidar_guias", "_converger_mobile", "_regenerar_reporte", "_auditar", "_aplicar_confirmado"):
    if hasattr(Capa, metodo):
        envolver(Capa, metodo)
for metodo in ("completar_derivados_diferidos", "_aplicada_con_derivados_diferidos"):
    if hasattr(Capa, metodo):
        envolver(Capa, metodo)
envolver(ao, "_retirar_obsoletas_por_campo")
for metodo in ("preparar", "validar", "publicar", "descartar"):
    envolver(transaccion_lote.TransaccionLote, metodo, f"transaccion.{metodo}")
envolver(b1_operador.OperadorB1, "_fijar", "conversacion._fijar")
envolver(reporte_viajes, "generar_reporte_viajes")

# Escrituras de archivos operacionales (en producción cada una es una
# publicación custodiada: subida a R2 + versión de diario).
escrituras: dict[str, list[str]] = defaultdict(list)


def _auditoria(evento, args):
    if evento == "open" and len(args) > 1 and isinstance(args[0], (str, bytes, os.PathLike)):
        modo = args[1] if isinstance(args[1], str) else ""
        if any(c in modo for c in "wax+"):
            ruta = Path(os.fsdecode(args[0]))
            try:
                rel = ruta.resolve().relative_to(raiz.resolve()).as_posix()
            except ValueError:
                return
            escrituras[fase["actual"]].append(rel)
    elif evento == "os.replace" and len(args) > 1:
        try:
            rel = Path(os.fsdecode(args[1])).resolve().relative_to(raiz.resolve()).as_posix()
        except (ValueError, TypeError):
            return
        escrituras[fase["actual"]].append("replace:" + rel)


sys.addaudithook(_auditoria)


class EscritorSimulado:
    vigente = True

    def adquirir(self):
        return True

    def cerrar(self):
        pass


capa = ao.CapaAccionesOperacionales(raiz, fabrica_escritor=lambda: EscritorSimulado())
b1 = b1_operador.OperadorB1(raiz, usuario="JAVIER_DESKTOP", capa=capa)
pasos: list[dict] = []
from datetime import datetime, timezone  # noqa: E402
inicio_iso = datetime.now(timezone.utc).isoformat()


def paso(nombre: str, conversacion: str, texto: str) -> dict:
    fase["actual"] = nombre
    inicio = time.perf_counter()
    respuesta = b1.atender(conversacion, texto)
    total = time.perf_counter() - inicio
    pasos.append({"paso": nombre, "segundos": round(total, 3), "estado": respuesta.get("estado"),
                  "accion": respuesta.get("accion"), "codigo": respuesta.get("codigo"),
                  "mensaje": str(respuesta.get("mensaje") or "")[:400],
                  "tablas": [t.get("filas") for t in respuesta.get("tablas") or []]})
    print(f"{nombre}: {total:.2f}s {respuesta.get('estado')} {respuesta.get('codigo') or ''}", flush=True)
    return respuesta


if caso == "485469":
    archivo = "485469.jpeg"
    cambios = [{"archivo": archivo, "numero_guia": "485469", "campo": c, "valor": v} for c, v in (
        ("obra_destino", "EBEMA SA"), ("peso_kg", "27991"), ("patente_tracto", "AL1879"),
        ("patente_rampla", "JK2501"), ("hora_salida_aza", "09:39"))]
    conversacion = "desktop-medicion-485469"
    p = paso("vista_previa_lote", conversacion, codificar_lote(cambios))
    assert p.get("estado") == "PREVIEW_PENDIENTE", p
    r = paso("confirmar_lote", conversacion, "sí")
    assert r.get("estado") == "EJECUTADA", r
    guias = ["485469"]
elif caso == "492926":
    conversacion_revision = "revision-medicion-492926"
    p = paso("vista_previa_destino", conversacion_revision, "El destino de la guía 492926 es GALVARINO 8501, QUILICURA")
    r = paso("confirmar_destino", conversacion_revision, "sí")
    conversacion = "desktop-medicion-492926"
    p = paso("vista_previa_material", conversacion,
             "el material de la guia 492926 es B HORMIGON 10MM 12M A630-420H (N)")
    r = paso("confirmar_material", conversacion, "sí")
    guias = ["492926"]
else:
    raise SystemExit("caso desconocido")


# ------------------------------------------------------------ huellas finales
def leer_csv(ruta: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(ruta.read_text(encoding="utf-8-sig"), newline=""), delimiter=";"))


actual = raiz / "operacion" / "actual"
filas = leer_csv(actual / "analisis_completo_guias.csv")
fila = {g: next((f for f in filas if f["numero_guia"] == g), None) for g in guias}
estado = json.loads((actual / "estado_operacion.json").read_text(encoding="utf-8"))
viajes = leer_csv(raiz / estado["reporte_vigente"] / "viajes.csv")
transportes = {f["numero_transporte"] for f in fila.values() if f}
viaje = [v for v in viajes if v["numero_transporte"] in transportes]
registro = json.loads((actual / "acciones_operacionales.json").read_text(encoding="utf-8"))
auditoria = [a for a in registro["auditoria"] if (a.get("entidad") or {}).get("numero_guia") in guias
             and a["timestamp"] >= inicio_iso]
ledger = json.loads((actual / "decisiones_aplicadas.json").read_text(encoding="utf-8"))
volatiles = {"fecha", "decision_id", "token", "auditoria_id", "creado_en", "registrado_en", "actualizado_en",
             "aplicado_en", "respaldo", "fecha_aplicacion", "timestamp"}


def sin_volatiles(valor):
    if isinstance(valor, dict):
        return {k: sin_volatiles(v) for k, v in sorted(valor.items()) if k not in volatiles}
    if isinstance(valor, list):
        return [sin_volatiles(v) for v in valor]
    return valor


def huella(valor) -> str:
    return hashlib.sha256(json.dumps(valor, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


bandeja = json.loads((actual / "decisiones_pendientes.json").read_text(encoding="utf-8"))
pendientes = json.loads((actual / "pendientes_tecnicos.json").read_text(encoding="utf-8"))
columnas_viaje_volatiles = {"fecha_generacion", "generado_en"}
resultado = {
    "caso": caso, "etiqueta": etiqueta, "pasos": pasos,
    "etapas": {k: {"veces": len(v), "segundos": round(sum(v), 3)} for k, v in sorted(tiempos.items())},
    "escrituras": {k: {"total": len(v), "archivos": sorted(set(v))} for k, v in escrituras.items()},
    "fila": fila,
    "viaje": viaje,
    "auditoria": [{k: a.get(k) for k in ("accion", "entidad", "antes", "despues", "resultado", "confirmado_por",
                                         "referencia")} for a in auditoria],
    "huellas": {
        "dataset_sin_ingesta": huella([{k: v for k, v in f.items() if k != "fecha_ingesta_utc"} for f in filas]),
        "ledger": huella(sin_volatiles([a for a in ledger.get("aplicaciones", [])])),
        "bandeja": huella(sin_volatiles(bandeja)),
        "pendientes_tecnicos_guias": huella(sin_volatiles(
            [p for p in (pendientes.get("pendientes") or pendientes.get("items") or [])
             if isinstance(p, dict) and p.get("numero_guia") in guias]
            if isinstance(pendientes, dict) else pendientes)),
        "viajes_reporte": huella([{k: v for k, v in x.items() if k not in columnas_viaje_volatiles} for x in viajes]),
        "auditoria": huella(sin_volatiles([{k: a.get(k) for k in ("accion", "entidad", "antes", "despues",
                                                                  "resultado", "confirmado_por")} for a in auditoria])),
    },
    "reportes_generados": sorted(p.name for p in (raiz / "reportes" / "vigentes").iterdir() if p.is_dir()),
}
(trabajo / "resultado.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"pasos": [(p["paso"], p["segundos"]) for p in pasos], "huellas": resultado["huellas"]},
                 ensure_ascii=False))
