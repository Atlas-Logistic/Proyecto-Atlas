"""Genera viajes.csv con el Motor del worktree indicado sobre una raiz AISLADA (nunca la real).
Uso: generar_viajes.py <motor> <raiz_copia> <salida>"""
import sys, json, csv
from pathlib import Path
from datetime import datetime, timezone
sys.path.insert(0, sys.argv[1])
raiz = Path(sys.argv[2]); salida = Path(sys.argv[3])
assert "c:/t/" in str(raiz).replace("\\", "/").lower(), raiz
from atlas_core.reporte_viajes import generar_reporte_viajes
A = raiz / "operacion/actual"
ledger = A / "decisiones_aplicadas.json"
generar_reporte_viajes(A / "analisis_completo_guias.csv", salida, carpeta_catalogos=raiz / "catalogos_privados",
                       ruta_ledger=ledger, reloj=lambda: datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc))
csv.field_size_limit(10**9)
v = list(csv.DictReader(open(salida / "viajes.csv", encoding="utf-8-sig"), delimiter=";"))
x = next(r for r in v if r["numero_transporte"] == "0000370628")
print("viajes", len(v), "| sin km", sum(1 for r in v if not r["distancia_km"]), "| 370628:", x["estado"], x["distancia_km"], "entregas", len(json.loads(x["entregas"] or "[]")))
