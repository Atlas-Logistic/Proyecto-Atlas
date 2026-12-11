"""Validación real AISLADA: pasada de reintento de rutas sobre la copia de CASA
con proveedores reales. Nunca toca la raíz real (se comprueba al final)."""
import sys, json, csv, collections, os, hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
csv.field_size_limit(10**9)
COPIA = Path(sys.argv[1]); sys.path.insert(0, sys.argv[2]); SALIDA = Path(sys.argv[3]); REAL = Path(sys.argv[4])
assert 'pruebas' in str(COPIA).lower() and not os.environ.get('ATLAS_CLOUD_MOTOR_TOKEN')
from atlas_core.destino_operacional import archivos_con_destino_decidido, proyectar_destino, destino_vigente
A = COPIA/'operacion'/'actual'

def huellas_reales():
    return {p: hashlib.sha256((REAL/p).read_bytes()).hexdigest() for p in (
        'operacion/actual/analisis_completo_guias.csv', 'operacion/actual/decisiones_aplicadas.json',
        'operacion/actual/pendientes_tecnicos.json', 'operacion/actual/estado_operacion.json')}

def medir():
    led = json.loads((A/'decisiones_aplicadas.json').read_text(encoding='utf-8-sig'))
    acd = archivos_con_destino_decidido(led)
    filas = list(csv.DictReader(open(A/'analisis_completo_guias.csv', encoding='utf-8-sig'), delimiter=';'))
    sin = {}
    for f in filas:
        pr = proyectar_destino(f, led, archivos_con_decision=acd) if destino_vigente(f, led, archivos_con_decision=acd) else f
        if pr.get('estado_ruta') != 'RUTA_CALCULADA':
            sin[f['numero_guia'].strip()] = pr.get('motivo_ruta', '')
    est = json.loads((A/'estado_operacion.json').read_text(encoding='utf-8'))
    rep = COPIA/est['reporte_vigente']
    v = list(csv.DictReader(open(rep/'viajes.csv', encoding='utf-8-sig'), delimiter=';'))
    pt = json.loads((A/'pendientes_tecnicos.json').read_text(encoding='utf-8'))['pendientes']
    return {'guias_sin_ruta': sorted(sin), 'n_guias_sin_ruta': len(sin), 'reporte': est['reporte_vigente'],
            'viajes': len(v), 'viajes_estado': dict(collections.Counter(x['estado'] for x in v)),
            'viajes_sin_ruta': sum(1 for x in v if x['estado_ruta'] != 'RUTA_CALCULADA' and not (
                x['estado_ruta'] == '' and all(e.get('estado_ruta') == 'RUTA_CALCULADA' for e in json.loads(x['entregas'] or '[]')) and x['entregas'] not in ('', '[]'))),
            'km': {x['viaje_id']: x['distancia_km'] for x in v},
            'cola_tecnica': len(pt), 'cola_por_espera': dict(collections.Counter(p.get('estado_espera') for p in pt))}

real0 = huellas_reales()
antes = medir()
from atlas_core.reintento_rutas_pendientes import reintentar_rutas_pendientes
t0 = datetime.now(timezone.utc)
p1 = reintentar_rutas_pendientes(raiz_atlas=COPIA)
d1 = (datetime.now(timezone.utc) - t0).total_seconds()
despues = medir()
t1 = datetime.now(timezone.utc)
p2 = reintentar_rutas_pendientes(raiz_atlas=COPIA, reloj=lambda: datetime.now(timezone.utc) + timedelta(minutes=5))
d2 = (datetime.now(timezone.utc) - t1).total_seconds()
final = medir()
assert huellas_reales() == real0, 'LA RAIZ REAL CAMBIO'
recuperadas = sorted(set(antes['guias_sin_ruta']) - set(despues['guias_sin_ruta']))
nuevas = sorted(set(despues['guias_sin_ruta']) - set(antes['guias_sin_ruta']))
km_cambiados = {k: (antes['km'].get(k), despues['km'][k]) for k in despues['km'] if antes['km'].get(k) != despues['km'][k]}
res = {'antes': {k: v for k, v in antes.items() if k != 'km'}, 'despues': {k: v for k, v in despues.items() if k != 'km'},
       'final': {k: v for k, v in final.items() if k != 'km'}, 'pasada1': p1, 'duracion1_s': d1, 'pasada2': p2, 'duracion2_s': d2,
       'guias_recuperadas': recuperadas, 'guias_nuevas_sin_ruta': nuevas, 'viajes_km_cambiados': km_cambiados,
       'raiz_real_intacta': True}
SALIDA.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print('antes', antes['n_guias_sin_ruta'], antes['viajes_sin_ruta'], antes['viajes_estado'], 'cola', antes['cola_tecnica'])
print('despues', despues['n_guias_sin_ruta'], despues['viajes_sin_ruta'], despues['viajes_estado'], 'cola', despues['cola_tecnica'], despues['cola_por_espera'])
print('final', final['n_guias_sin_ruta'], final['viajes_sin_ruta'])
print('recuperadas', len(recuperadas), recuperadas)
print('nuevas sin ruta', nuevas)
print('viajes con km cambiado', len(km_cambiados))
print('p1 tecnicas', p1['tecnicas_reintentadas'], 'rec', p1['reconciliacion'], 'dur', round(d1))
print('p2 tecnicas', p2['tecnicas_reintentadas'], 'humanas', [r['numero_guia'] for r in p2['destino_humano']['recalculadas']], len(p2['destino_humano']['fallidas']), 'rec', p2['reconciliacion'], 'dur', round(d2))
