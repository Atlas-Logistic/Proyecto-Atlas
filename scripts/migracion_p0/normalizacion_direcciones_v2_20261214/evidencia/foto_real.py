"""Foto SOLO LECTURA de la raiz real: guias (proyeccion), viajes, tarjetas, ledger, catalogo. Uso: foto_real.py <salida.json>"""
import sys, json, csv, hashlib
from pathlib import Path
csv.field_size_limit(10**9)
sys.path.insert(0, "C:/Atlas/pruebas/normalizacion-direcciones-20261214/motor")
from atlas_core.destino_operacional import proyectar_destino
R = Path("C:/AtlasTrabajo/Atlas"); A = R / "operacion/actual"
led = json.loads((A / "decisiones_aplicadas.json").read_text(encoding="utf-8-sig"))
guias = {}
for f in csv.DictReader(open(A / "analisis_completo_guias.csv", encoding="utf-8-sig"), delimiter=";"):
    v = proyectar_destino(f, led)
    guias[f["archivo"]] = {"guia": f["numero_guia"], "km": str(v.get("distancia_km") or ""), "estado": v.get("estado_ruta") or "",
                           "dir": v.get("direccion_entrega") or "", "comuna": v.get("localidad_entrega") or "",
                           "punto": f"{v.get('latitud_entrega') or ''},{v.get('longitud_entrega') or ''}"}
est = json.loads((A / "estado_operacion.json").read_text(encoding="utf-8"))
v = list(csv.DictReader(open(R / est["reporte_vigente"] / "viajes.csv", encoding="utf-8-sig"), delimiter=";"))
tar = json.loads((A / "decisiones_pendientes.json").read_text(encoding="utf-8")).get("decisiones") or []
out = {"guias": guias, "viajes": {x["viaje_id"]: [x["estado"], x["distancia_km"]] for x in v},
       "tarjetas": sorted(f"{d['documento'].get('numero_guia')}:{d.get('tipo')}" for d in tar if d.get("estado") == "PENDIENTE"),
       "ledger": len(led["aplicaciones"]), "ledger_sha_prefijo": hashlib.sha256(json.dumps(led["aplicaciones"][:753], sort_keys=True).encode()).hexdigest(),
       "catalogo": hashlib.sha256((R / "catalogos_privados/destinos_maestros.json").read_bytes()).hexdigest(), "reporte": est["reporte_vigente"]}
Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
g = [x for x in guias.values() if x["guia"] == "463990"]
print("463990", g, "| sin km", sum(1 for x in guias.values() if not x["km"]), "| tarjetas", len(out["tarjetas"]), "| ledger", out["ledger"], "| reporte", out["reporte"])
