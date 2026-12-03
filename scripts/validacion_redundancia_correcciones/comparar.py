"""Compara el estado final de dos corridas de medir.py (base vs candidato).
Uso: python comparar.py <corrida_base> <corrida_candidato>
Imprime diferencias de dataset (por fila y columna), ledger, bandeja,
pendientes técnicos de las guías del caso y viajes del reporte vigente."""
from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path

csv.field_size_limit(2**31 - 1)
VOLATILES = {"fecha", "decision_id", "token", "auditoria_id", "creado_en", "registrado_en", "actualizado_en",
             "aplicado_en", "respaldo", "fecha_aplicacion", "timestamp", "ultimo_intento", "fecha_ingesta_utc",
             "historial_resultados", "intentos_misma_evidencia", "publicada_en", "generado_en", "detectado_en",
             "fecha_publicacion", "huella_conocimiento", "lote", "fecha_creacion"}


def leer_csv(ruta: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(ruta.read_text(encoding="utf-8-sig"), newline=""), delimiter=";"))


def limpio(valor):
    if isinstance(valor, dict):
        return {k: limpio(v) for k, v in sorted(valor.items()) if k not in VOLATILES}
    if isinstance(valor, list):
        return [limpio(v) for v in valor]
    if isinstance(valor, str) and valor[:1] in "[{":
        try:
            return limpio(json.loads(valor))
        except ValueError:
            return valor
    return valor


def diferencias_filas(a: list[dict], b: list[dict], clave, etiqueta: str) -> int:
    ia, ib = {clave(x): x for x in a}, {clave(x): x for x in b}
    n = 0
    for k in sorted(set(ia) | set(ib), key=str):
        if k not in ia or k not in ib:
            print(f"  [{etiqueta}] {k}: solo en {'candidato' if k in ib else 'base'}")
            n += 1
            continue
        for col in sorted((set(ia[k]) | set(ib[k])) - VOLATILES):
            va, vb = limpio(ia[k].get(col)), limpio(ib[k].get(col))
            if va != vb:
                print(f"  [{etiqueta}] {k} · {col}: base={json.dumps(va, ensure_ascii=False)[:300]} "
                      f"| candidato={json.dumps(vb, ensure_ascii=False)[:300]}")
                n += 1
    return n


base, cand = Path(sys.argv[1]) / "Atlas", Path(sys.argv[2]) / "Atlas"
actual = Path("operacion/actual")
total = 0
print("== dataset")
total += diferencias_filas(leer_csv(base / actual / "analisis_completo_guias.csv"),
                           leer_csv(cand / actual / "analisis_completo_guias.csv"),
                           lambda f: (f["archivo"], f["numero_guia"]), "dataset")
print("== ledger")
la = limpio(json.loads((base / actual / "decisiones_aplicadas.json").read_text(encoding="utf-8")).get("aplicaciones"))
lb = limpio(json.loads((cand / actual / "decisiones_aplicadas.json").read_text(encoding="utf-8")).get("aplicaciones"))
print("  igual" if la == lb else f"  DIFIERE ({len(la)} vs {len(lb)})")
total += la != lb
print("== bandeja")


def decisiones(raiz: Path) -> list[dict]:
    datos = json.loads((raiz / actual / "decisiones_pendientes.json").read_text(encoding="utf-8"))
    return datos.get("decisiones") or datos.get("decisions") or []


total += diferencias_filas(decisiones(base), decisiones(cand),
                           lambda d: (d.get("tipo"), json.dumps(limpio(d.get("documento")), sort_keys=True),
                                      d.get("campo")), "bandeja")
print("== viajes (reporte vigente)")


def viajes(raiz: Path) -> list[dict]:
    estado = json.loads((raiz / actual / "estado_operacion.json").read_text(encoding="utf-8"))
    return leer_csv(raiz / estado["reporte_vigente"] / "viajes.csv")


total += diferencias_filas(viajes(base), viajes(cand), lambda v: v.get("viaje_id") or v["numero_transporte"], "viajes")
print("== pendientes técnicos")


def pendientes(raiz: Path) -> dict:
    datos = json.loads((raiz / actual / "pendientes_tecnicos.json").read_text(encoding="utf-8"))
    return limpio(datos)


pa, pb = pendientes(base), pendientes(cand)
if pa != pb:
    print("  DIFIERE (ver detalle):")
    print("  base:", json.dumps(pa, ensure_ascii=False)[:1500])
    print("  cand:", json.dumps(pb, ensure_ascii=False)[:1500])
    total += 1
else:
    print("  igual")
print(f"TOTAL DIFERENCIAS: {total}")
