"""Validación real AISLADA (14/12/2026): pasada oficial de reintento del PULL sobre una copia de CASA con
proveedores reales. Uso: validar_real.py <copia> <motor> <salida.json> <raiz_real>
Sin token Cloud; ATLAS_DATA_DIR vacío; nunca toca la raíz real (se comprueba al final)."""
import sys, json, csv, collections, os, hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
csv.field_size_limit(10**9)
COPIA = Path(sys.argv[1]); sys.path.insert(0, sys.argv[2]); SALIDA = Path(sys.argv[3]); REAL = Path(sys.argv[4])
assert str(COPIA).lower().startswith("c:\\t\\nd") or str(COPIA).lower().startswith("c:/t/nd"), COPIA
assert not os.environ.get("ATLAS_CLOUD_MOTOR_TOKEN")
from atlas_core.destino_operacional import proyectar_destino
A = COPIA / "operacion" / "actual"
VIGILADOS = ("operacion/actual/analisis_completo_guias.csv", "operacion/actual/decisiones_aplicadas.json",
             "operacion/actual/pendientes_tecnicos.json", "operacion/actual/decisiones_pendientes.json",
             "catalogos_privados/destinos_maestros.json")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
def huellas(r): return {p: sha(r / p) for p in VIGILADOS}
def medir():
    led = json.loads((A / "decisiones_aplicadas.json").read_text(encoding="utf-8-sig"))
    guias = {}
    for f in csv.DictReader(open(A / "analisis_completo_guias.csv", encoding="utf-8-sig"), delimiter=";"):
        v = proyectar_destino(f, led)
        guias[f["archivo"]] = {"guia": f["numero_guia"], "km": str(v.get("distancia_km") or ""), "estado": v.get("estado_ruta") or "",
                               "motivo": (v.get("motivo_ruta") or "")[:80], "dir": v.get("direccion_entrega") or "",
                               "comuna": v.get("localidad_entrega") or "", "punto": f"{v.get('latitud_entrega') or ''},{v.get('longitud_entrega') or ''}"}
    est = json.loads((A / "estado_operacion.json").read_text(encoding="utf-8"))
    v = list(csv.DictReader(open(COPIA / est["reporte_vigente"] / "viajes.csv", encoding="utf-8-sig"), delimiter=";"))
    tar = json.loads((A / "decisiones_pendientes.json").read_text(encoding="utf-8")).get("decisiones") or []
    return {"guias": guias, "viajes": {x["viaje_id"]: [x["estado"], x["distancia_km"]] for x in v},
            "tarjetas": sorted(f"{d['documento'].get('numero_guia')}:{d.get('tipo')}" for d in tar if d.get("estado") == "PENDIENTE"),
            "ledger": len(led["aplicaciones"]), "catalogo": sha(COPIA / "catalogos_privados/destinos_maestros.json")}
real0 = huellas(REAL)
antes = medir()
from atlas_core.reintento_rutas_pendientes import reintentar_rutas_pendientes
t0 = datetime.now(timezone.utc)
p1 = reintentar_rutas_pendientes(raiz_atlas=COPIA)
despues = medir()
assert huellas(REAL) == real0, "LA RAIZ REAL CAMBIO"
cambios = {a: [antes["guias"].get(a), g] for a, g in despues["guias"].items() if antes["guias"].get(a) != g}
res = {"segundos": (datetime.now(timezone.utc) - t0).total_seconds(), "pasada": p1,
       "guias_cambiadas": cambios, "sin_km_antes": sum(1 for g in antes["guias"].values() if not g["km"]),
       "sin_km_despues": sum(1 for g in despues["guias"].values() if not g["km"]),
       "viajes_cambiados": {k: [antes["viajes"].get(k), v] for k, v in despues["viajes"].items() if antes["viajes"].get(k) != v},
       "tarjetas_antes": antes["tarjetas"], "tarjetas_despues": despues["tarjetas"],
       "ledger": [antes["ledger"], despues["ledger"]], "catalogo_intacto": antes["catalogo"] == despues["catalogo"],
       "raiz_real_intacta": True, "final": despues}
SALIDA.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print("guias cambiadas", len(cambios), "| sin km", res["sin_km_antes"], "->", res["sin_km_despues"], "| ledger", res["ledger"],
      "| catalogo intacto", res["catalogo_intacto"], "| tarjetas", len(antes["tarjetas"]), "->", len(despues["tarjetas"]))
for a, (x, y) in cambios.items(): print("  ", y["guia"], (x or {}).get("km"), "->", y["km"], y["estado"], y["motivo"][:50], y["punto"])
print("humanas recalculadas", [r["numero_guia"] for r in p1["destino_humano"]["recalculadas"]], "fallidas", len(p1["destino_humano"]["fallidas"]),
      "tecnicas", p1["tecnicas_reintentadas"], "rec", p1["reconciliacion"])
