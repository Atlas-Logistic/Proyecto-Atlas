import csv, json, sys, collections
from pathlib import Path
sys.path.insert(0, sys.argv[1]); raiz = Path(sys.argv[2])
csv.field_size_limit(10**9)
from atlas_core.destino_operacional import ruta_hacia_ubicacion
filas = list(csv.DictReader(open(raiz/'operacion/actual/analisis_completo_guias.csv', encoding='utf-8-sig'), delimiter=';'))
plantas = collections.Counter((f['planta_origen_id'], f['distancia_km']) for f in filas if 'GALVARINO' in (f.get('despachar_a_crudo') or '').upper())
print(plantas.most_common(8))
for nombre, (lat, lon) in {'P': (-33.370934, -70.716168), 'H': (-33.342163, -70.70097)}.items():
    for planta in {p for (p, _) in plantas}:
        if not planta: continue
        r = ruta_hacia_ubicacion(planta, 'QUILICURA', {'latitud_entrega': lat, 'longitud_entrega': lon}, carpeta_catalogos=raiz/'catalogos_privados')
        print(nombre, planta[:8], r.get('distancia_km'), r.get('estado_ruta'), r.get('motivo', ''))
