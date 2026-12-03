"""Genera el informe de viajes de una raíz COPIADA y mide su duración.

Uso (desde el worktree a medir, PYTHONPATH=<worktree>):
    python scripts/validacion_informe/generar.py <raiz_atlas> <salida> [repeticiones]

Sólo escribe en <salida>; no toca la raíz. Sin credenciales Cloud y con
proxy inválido."""
from __future__ import annotations

import csv
import json
import os
import shutil
import sys
import time
from pathlib import Path

for clave in ("ATLAS_CLOUD_MOTOR_TOKEN", "ATLAS_CLOUD_MOTOR_URL"):
    os.environ.pop(clave, None)
os.environ["HTTP_PROXY"] = os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
csv.field_size_limit(2**31 - 1)
raiz, salida = Path(sys.argv[1]), Path(sys.argv[2])
repeticiones = int(sys.argv[3]) if len(sys.argv) > 3 else 1
assert "AtlasTrabajo" not in str(raiz.resolve()) and not str(raiz.resolve()).upper().startswith("G:")
from atlas_core.reporte_viajes import generar_reporte_viajes  # noqa: E402

actual = raiz / "operacion" / "actual"
tiempos = []
for n in range(repeticiones):
    destino = salida / f"r{n}"
    if destino.exists():
        shutil.rmtree(destino)
    inicio = time.perf_counter()
    generar_reporte_viajes(actual / "analisis_completo_guias.csv", destino, carpeta_catalogos=raiz / "catalogos_privados",
                           ruta_ledger=actual / "decisiones_aplicadas.json")
    tiempos.append(round(time.perf_counter() - inicio, 3))
    print(f"generación {n}: {tiempos[-1]} s", flush=True)
(salida / "tiempos.json").write_text(json.dumps({"raiz": str(raiz), "segundos": tiempos}), encoding="utf-8")
