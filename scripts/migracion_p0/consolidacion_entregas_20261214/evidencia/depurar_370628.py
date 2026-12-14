"""Depura la agrupación de 484834/484835 (copia aislada). Uso: depurar_370628.py <motor> <raiz_copia>"""
import sys; sys.path.insert(0, sys.argv[1])
from pathlib import Path
from dataclasses import replace
from datetime import datetime, timezone
import tempfile
import atlas_core.gestor_viajes as gv, atlas_core.entregas as en
capt = {}
orig = gv.Viaje._entregas_para_ruta
def esp(self):
    if {d.numero_guia for d in self.documentos} == {"484834", "484835"}: capt["docs"] = list(self.documentos); capt["v"] = self
    return orig(self)
gv.Viaje._entregas_para_ruta = esp
from atlas_core.reporte_viajes import generar_reporte_viajes
R = Path(sys.argv[2]); A = R / "operacion/actual"
generar_reporte_viajes(A / "analisis_completo_guias.csv", Path(tempfile.mkdtemp(dir="C:/T/ce")) / "o", carpeta_catalogos=R / "catalogos_privados",
                       ruta_ledger=A / "decisiones_aplicadas.json", reloj=lambda: datetime(2026, 12, 14, 15, tzinfo=timezone.utc))
a, b = [replace(d, identidad_entrega_confirmada=None) for d in capt["docs"]]
conf, doc = (a, b) if a.destino_operacional_confirmado else (b, a)
print("confirmado", conf.numero_guia, repr(conf.direccion_entrega), "| documental", doc.numero_guia, repr(doc.direccion_entrega), repr(doc.despachar_a_crudo))
print("compatible_con_confirmado", en._documento_compatible_con_destino_confirmado(doc, conf), "| misma_entrega (sin identidad)", en._misma_entrega(a, b))
print("entregas_para_ruta", len(capt["v"]._entregas_para_ruta()), "| entregas presentadas", len(capt["v"].entregas), "| km viaje", capt["v"].distancia_km)
