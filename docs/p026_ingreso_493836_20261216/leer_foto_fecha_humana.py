"""Diagnóstico en réplica: proveedor manual con la fecha confirmada por Javier (16-12-2026)
SOLO cuando todas las relecturas focales leen exactamente '1-12-2026'. No es código de producto."""
import runpy, sys
import atlas_core.ocr_manual as om
_original = om.consensuar_fecha
def _con_fecha_humana(lecturas):
    valor = _original(lecturas)
    textos = {str(l.get('texto', '')).strip() for l in lecturas}
    if valor is None and textos == {'1-12-2026'}:
        return '16-12-2026'
    return valor
om.consensuar_fecha = _con_fecha_humana
sys.argv = [sys.argv[0]] + sys.argv[1:]
runpy.run_path(sys.argv[0].replace('leer_foto_fecha_humana.py', 'leer_foto.py'), run_name='__main__')
