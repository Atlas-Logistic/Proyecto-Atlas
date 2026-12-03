"""Compara dos salidas de generar.py (o dos carpetas de informe) archivo por
archivo, ignorando sólo marcas de tiempo de generación.

Uso: python scripts/validacion_informe/comparar.py <carpeta_a> <carpeta_b>"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
from pathlib import Path

csv.field_size_limit(2**31 - 1)
VOLATILES = {"fecha_creacion", "fecha_generacion", "generado_en", "fecha_ingesta"}
FECHA = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?[+-]\d{2}:\d{2}")


def normalizar_json(valor, clave=""):
    if isinstance(valor, dict):
        return {k: normalizar_json(v, k) for k, v in valor.items() if k not in VOLATILES and not k.startswith("sha")}
    if isinstance(valor, list):
        return [normalizar_json(v) for v in valor]
    return valor


def contenido(ruta: Path):
    texto = ruta.read_text(encoding="utf-8-sig")
    if ruta.suffix == ".csv":
        filas = list(csv.DictReader(io.StringIO(texto, newline=""), delimiter=";"))
        return [{k: v for k, v in f.items() if k not in VOLATILES} for f in filas]
    if ruta.suffix == ".json":
        return normalizar_json(json.loads(texto))
    return FECHA.sub("<fecha>", texto)


a, b = Path(sys.argv[1]), Path(sys.argv[2])
nombres_a = {p.relative_to(a).as_posix() for p in a.rglob("*") if p.is_file()}
nombres_b = {p.relative_to(b).as_posix() for p in b.rglob("*") if p.is_file()}
diferencias = 0
for nombre in sorted(nombres_a ^ nombres_b):
    print("solo en uno:", nombre)
    diferencias += 1
for nombre in sorted(nombres_a & nombres_b):
    ca, cb = contenido(a / nombre), contenido(b / nombre)
    if ca != cb:
        diferencias += 1
        print("DIFIERE:", nombre)
        if isinstance(ca, list) and isinstance(cb, list):
            for i, (x, y) in enumerate(zip(ca, cb)):
                if x != y:
                    for k in sorted(set(x) | set(y)):
                        if x.get(k) != y.get(k):
                            print(f"  fila {i} · {k}: {str(x.get(k))[:200]} | {str(y.get(k))[:200]}")
                    break
            if len(ca) != len(cb):
                print(f"  filas {len(ca)} vs {len(cb)}")
    else:
        print("igual:", nombre, f"({len(ca)} registros)" if isinstance(ca, list) else "")
print("TOTAL DIFERENCIAS:", diferencias)
