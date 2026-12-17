# SOLO LECTURA. Uso: python -I linea_base_envios.py <salida.json>
# Huellas de los 5 envios anteriores de chofer-prueba-javier en CASA (C:/AtlasTrabajo) y G:, y chofer de la guia en el dataset.
import csv, hashlib, json, sys
csv.field_size_limit(1 << 30)
from pathlib import Path
RAICES = {"CASA": Path("C:/AtlasTrabajo/Atlas"), "G": Path("G:/Mi unidad/Atlas")}
ENVIOS = ["5008894b", "582cfc39", "dc81c9a4", "5dd077a0", "e79c617e"]
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
out = {}
for nombre, raiz in RAICES.items():
    base = raiz / "operacion/mobile/envios"
    filas = list(csv.DictReader(open(raiz / "operacion/actual/analisis_completo_guias.csv", encoding="utf-8-sig", newline=""), delimiter=";"))
    r = {"filas_dataset": len(filas), "envios": {}}
    for pref in ENVIOS:
        cand = sorted(base.glob(pref + "*"))
        if not cand: r["envios"][pref] = None; continue
        c = cand[0]; ej = json.loads((c / "envio.json").read_text(encoding="utf-8-sig"))
        filas_envio = [f for f in filas if ej["envio_id"] in (f.get("archivo") or "")]
        r["envios"][pref] = {
            "envio_json_sha256": sha(c / "envio.json"), "original_sha256": sha(c / "original.jpg"),
            "imagen_sha256_declarado": ej.get("imagen_sha256"), "chofer_id": ej.get("chofer_id"), "estado": ej.get("estado"),
            "empresa_id": ej.get("empresa_id"), "rol_documento": ej.get("rol_documento"),
            "dataset": [{"numero_guia": f["numero_guia"], "chofer": f["chofer"], "rut_chofer": f["rut_chofer"]} for f in filas_envio],
        }
    out[nombre] = r
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for n, r in out.items():
    print(n, "filas", r["filas_dataset"])
    for k, v in r["envios"].items():
        print(" ", k, None if v is None else (v["chofer_id"], v["estado"], v["original_sha256"][:12] if v["original_sha256"] else None, v["original_sha256"] == v["imagen_sha256_declarado"], v["dataset"]))
