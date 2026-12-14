"""Compara dos viajes.csv: viajes con cambios en entregas, km, estado o columnas de ruta. Uso: comparar_viajes.py <a> <b>"""
import sys, csv, json
csv.field_size_limit(10**9)
def leer(p): return {r["viaje_id"]: r for r in csv.DictReader(open(p, encoding="utf-8-sig"), delimiter=";")}
a, b = leer(sys.argv[1]), leer(sys.argv[2])
print("viajes", len(a), len(b), "| solo en a", len(set(a) - set(b)), "| solo en b", len(set(b) - set(a)))
cols = [c for c in next(iter(a.values())) if c not in ("fecha_creacion",)]
n = 0
for k in sorted(set(a) & set(b)):
    dif = [c for c in cols if a[k][c] != b[k][c]]
    if dif:
        n += 1
        ea, eb = json.loads(a[k]["entregas"] or "[]"), json.loads(b[k]["entregas"] or "[]")
        print(a[k]["numero_transporte"], a[k]["numeros_guia"], "| cols", dif[:8], "| entregas", len(ea), "->", len(eb),
              "| km", a[k]["distancia_km"] or "-", "->", b[k]["distancia_km"] or "-", "| estado", a[k]["estado"], "->", b[k]["estado"])
print("viajes con diferencias:", n)
