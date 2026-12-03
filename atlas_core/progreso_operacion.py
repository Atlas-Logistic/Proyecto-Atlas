"""Telemetría efímera de etapas para clientes interactivos; no escribe estado."""
from __future__ import annotations
import json
import sys
import time

def emitir(etapa: str) -> None:
    print("ATLAS_PROGRESO " + json.dumps({"etapa": etapa, "monotonic_ns": time.monotonic_ns()}), file=sys.stderr, flush=True)
