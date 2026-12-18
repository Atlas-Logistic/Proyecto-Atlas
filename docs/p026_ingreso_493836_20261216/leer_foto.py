"""Diagnóstico de solo lectura: extracción de 493836 sobre la réplica aislada.

Uso: python leer_foto.py <raiz_replica> <modo: manual|rapidocr> <salida.json>
No toca la raíz real: catálogos copiados, rutas sin red, orientación en la réplica.
"""
import json
import os
import sys
import time
import traceback
from pathlib import Path

raiz = Path(sys.argv[1]).resolve()
modo = sys.argv[2]
salida = Path(sys.argv[3])
os.environ["ATLAS_DATA_DIR"] = str(raiz / "Atlas")
os.environ["ATLAS_OCR_PROVIDER"] = "rapidocr"
os.environ["ATLAS_OCR_MANUAL"] = "1" if modo == "manual" else "0"

from atlas_core.ocr_provider import crear_proveedor_ocr  # noqa: E402
from atlas_core.procesamiento_masivo import COLUMNAS, procesar_archivo  # noqa: E402
from atlas_core.recuperacion_incremental import _ProveedorRutasSinRed  # noqa: E402

imagen = raiz / "img" / "493836.jpeg"
proveedor = crear_proveedor_ocr()
sin_red = _ProveedorRutasSinRed()
t = time.perf_counter()
resultado = {"modo": modo, "proveedor": type(proveedor).__name__}
try:
    datos = procesar_archivo(
        imagen, proveedor=proveedor, carpeta_catalogos=raiz / "Atlas" / "catalogos_privados",
        proveedor_rutas=sin_red, proveedor_geocodificacion_fallback=sin_red,
        directorio_orientacion=raiz / "salida" / f"orientacion_{modo}",
    )
    resultado["ok"] = True
    resultado["campos"] = {c: str(datos.get(c, "")) for c in COLUMNAS if str(datos.get(c, "")).strip()}
except Exception as exc:  # diagnóstico
    resultado["ok"] = False
    resultado["error"] = f"{type(exc).__name__}: {exc}"
    resultado["traza"] = traceback.format_exc()[-3000:]
resultado["segundos"] = round(time.perf_counter() - t, 1)
resultado["evidencia_manual"] = getattr(proveedor, "evidencia_manual", None)
try:
    proveedor.cerrar()
except Exception:
    pass
salida.write_text(json.dumps(resultado, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps({k: resultado.get(k) for k in ("modo", "proveedor", "ok", "error", "segundos")}, ensure_ascii=False))
