"""Reproduce frases B1 sobre una COPIA (escritor simulado, sin credenciales).
Uso: python reproducir.py <raiz_copia> <conversacion> "<texto>" ["<texto2>" ...]"""
import json, os, sys, csv
from pathlib import Path
assert not any(k in os.environ for k in ("ATLAS_CLOUD_MOTOR_TOKEN", "ATLAS_CLOUD_MOTOR_URL"))
raiz = Path(sys.argv[1]); assert "AtlasTrabajo" not in str(raiz) and not str(raiz).upper().startswith("G:")
csv.field_size_limit(2**31 - 1)
class EscritorSimulado:
    vigente = True
    def adquirir(self): return True
    def cerrar(self): pass
from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from atlas_core.b1_operador import OperadorB1
capa = CapaAccionesOperacionales(raiz, fabrica_escritor=lambda: EscritorSimulado())
b1 = OperadorB1(raiz, usuario="JAVIER_DESKTOP", capa=capa)
for texto in sys.argv[3:]:
    c = b1.consultar(texto, derivar_operacionales=True)
    print("== CONSULTA", texto, "->", c.get("estado"), str(c.get("mensaje") or "")[:200])
    if c.get("estado") == "REQUIERE_OPERADOR" or texto.lower() in ("si", "sí", "no"):
        r = b1.atender(sys.argv[2], texto)
        print("   OPERADOR ->", r.get("estado"), r.get("accion"), r.get("codigo"))
        print("   ", str(r.get("mensaje"))[:700])
        for t in r.get("tablas") or []:
            print("   TABLA", t.get("columnas")); [print("     ", f) for f in t.get("filas", [])[:12]]
