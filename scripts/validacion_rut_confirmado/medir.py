"""Reproduce y mide la corrección real de RUT del transporte 0000373363
(guías 492407 y 492408, chofer RODRIGO NAHUELÑIR) sobre una COPIA aislada.

Uso (desde la raíz del worktree a medir, con PYTHONPATH=<worktree>):
    python scripts/validacion_rut_confirmado/medir.py <fixture> <salida> <etiqueta>

<fixture> contiene ``Atlas/``: el estado real inmediatamente anterior a la
corrección (dataset y ledger del respaldo de la acción, registro sin su
asiento, envío Mobile sin su convergencia). Se copia a <salida>/<etiqueta>;
LOCALAPPDATA apunta a una carpeta propia, sin credenciales Cloud y con proxy
inválido: nada sale a la red ni toca la raíz real. El escritor global es un
simulador (ver la memoria del proyecto: un escritor real tomaría el lease
Cloud de CASA).

Envía el MISMO lote que Desktop: en la ficha, la 492408 pasa de «No
encontrado / 1545428-8» al chofer del catálogo con su RUT; «Aplicar a todas
las guías» no agrega la 492407 porque ya tiene ese chofer y ese RUT (Desktop
compara el RUT sin formato). Después vuelve a leer la ficha, como Desktop.
"""
from __future__ import annotations

import csv
import io
import json
import os
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

fixture, salida, etiqueta = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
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

T0 = time.perf_counter()
from atlas_core import acciones_operacionales as ao  # noqa: E402
from atlas_core import b1_operador, transaccion_lote  # noqa: E402
from atlas_core import reporte_viajes, reprocesamiento_reparador  # noqa: E402
from atlas_core.edicion_ficha_b1 import codificar_lote  # noqa: E402
IMPORTACION = time.perf_counter() - T0

tiempos: dict[str, list[float]] = defaultdict(list)
fase = {"actual": "-"}


def envolver(objeto, nombre: str, etiqueta_: str | None = None) -> None:
    if not hasattr(objeto, nombre):
        return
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
               "_revalidar_guias", "_converger_guias", "_regenerar_reporte", "_auditar", "_aplicar_confirmado",
               "completar_derivados_diferidos", "_ids_decisiones_guias", "_cerrar_tarjetas_destino"):
    envolver(Capa, metodo)
envolver(ao, "_retirar_obsoletas_por_campo")
for metodo in ("preparar", "validar", "publicar", "descartar"):
    envolver(transaccion_lote.TransaccionLote, metodo, f"transaccion.{metodo}")
for nombre in ("completar_pendientes", "resolver_inciertos"):
    envolver(transaccion_lote, nombre, f"transaccion.{nombre}")
envolver(reprocesamiento_reparador, "reparar_documento_focal_con_valores_conocidos", "reparador_focal")
envolver(b1_operador.OperadorB1, "_fijar", "conversacion._fijar")
envolver(reporte_viajes, "generar_reporte_viajes")


class EscritorSimulado:
    vigente = True

    def adquirir(self):
        return True

    def cerrar(self):
        pass


capa = ao.CapaAccionesOperacionales(raiz, fabrica_escritor=lambda: EscritorSimulado())
b1 = b1_operador.OperadorB1(raiz, usuario="JAVIER_DESKTOP", capa=capa)
pasos: list[dict] = []


def paso(nombre: str, conversacion: str, texto: str) -> dict:
    fase["actual"] = nombre
    inicio = time.perf_counter()
    respuesta = b1.atender(conversacion, texto)
    total = time.perf_counter() - inicio
    pasos.append({"paso": nombre, "segundos": round(total, 3), "estado": respuesta.get("estado"),
                  "accion": respuesta.get("accion"), "codigo": respuesta.get("codigo"),
                  "mensaje": str(respuesta.get("mensaje") or "")[:500],
                  "tablas": [t.get("filas") for t in respuesta.get("tablas") or []]})
    print(f"{nombre}: {total:.2f}s {respuesta.get('estado')} {respuesta.get('codigo') or ''}", flush=True)
    return respuesta


ARCHIVO_492408 = "mobile/7d85e42f-64af-4a8e-9788-23bf3b46de91/original.jpg"
CHOFER, RUT_CATALOGO = "RODRIGO NAHUELÑIR", "15.454.297-3"
conversacion = "desktop-medicion-373363"
ficha = paso("abrir_ficha", conversacion, "ficha del transporte 0000373363")
cambios = [{"archivo": ARCHIVO_492408, "numero_guia": "492408", "campo": "chofer", "valor": CHOFER},
           {"archivo": ARCHIVO_492408, "numero_guia": "492408", "campo": "rut_chofer", "valor": RUT_CATALOGO}]
p = paso("vista_previa_lote", conversacion, codificar_lote(cambios))
assert p.get("estado") == "PREVIEW_PENDIENTE", p
r = paso("confirmar_lote", conversacion, "sí")
assert r.get("estado") == "EJECUTADA", r
releida = paso("releer_ficha", conversacion, "ficha del transporte 0000373363")


def leer_csv(ruta: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(ruta.read_text(encoding="utf-8-sig"), newline=""), delimiter=";"))


actual = raiz / "operacion" / "actual"
filas = leer_csv(actual / "analisis_completo_guias.csv")
guias = {f["numero_guia"]: {k: f[k] for k in ("chofer", "rut_chofer", "indicador_revision",
                                               "motivos_revision_documento")}
         for f in filas if f["numero_guia"] in ("492407", "492408")}
estado = json.loads((actual / "estado_operacion.json").read_text(encoding="utf-8"))
viajes = leer_csv(raiz / estado["reporte_vigente"] / "viajes.csv")
viaje = [{k: v.get(k) for k in ("numero_transporte", "estado", "motivos_revision", "choferes", "ruts_chofer",
                                 "numeros_guia")} for v in viajes if v["numero_transporte"] == "0000373363"]
registro = json.loads((actual / "acciones_operacionales.json").read_text(encoding="utf-8"))
asientos = [a for a in registro["auditoria"] if (a.get("entidad") or {}).get("numero_guia") in ("492407", "492408")
            and a.get("referencia") == "Edición integral de la ficha B1"]


def ficha_transporte(respuesta: dict) -> list[dict]:
    salida_ = []
    for guia in ((respuesta.get("ficha") or {}).get("guias") or []):
        campos = {c.get("campo"): (c.get("estado"), c.get("valor")) for c in guia.get("campos") or []}
        salida_.append({"guia": (guia.get("documento") or {}).get("numero_guia"),
                        "chofer": campos.get("chofer"), "rut_chofer": campos.get("rut_chofer")})
    viaje_ = (respuesta.get("ficha") or {}).get("viaje") or {}
    return salida_ + [{"viaje": {k: viaje_.get(k) for k in ("ruts_chofer", "motivos_revision", "estado")
                                 if k in viaje_}}]


resultado = {
    "etiqueta": etiqueta, "importacion_s": round(IMPORTACION, 3), "pasos": pasos,
    "etapas": {k: {"veces": len(v), "segundos": round(sum(v), 3)} for k, v in sorted(tiempos.items())},
    "guias": guias, "viaje": viaje, "reporte_vigente": estado["reporte_vigente"],
    "asientos": [{k: a.get(k) for k in ("accion", "antes", "despues", "resultado")}
                 | {"derivados_lote": (a.get("resultado_publico") or {}).get("derivados_lote")} for a in asientos],
    "ficha_releida": ficha_transporte(releida),
}
(trabajo / "resultado.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"guias": guias, "viaje": viaje, "pasos": [(x["paso"], x["segundos"]) for x in pasos]},
                 ensure_ascii=False, indent=1))
