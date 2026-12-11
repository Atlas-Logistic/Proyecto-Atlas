"""Medición SOLO LECTURA de pendientes de ruta en una raíz (la real de CASA antes/después
de la recuperación automática oficial). Misma proyección efectiva que validar_real.py.
Uso: medir_oficial.py <raiz> <motor> <salida.json> <etiqueta>"""
import sys, json, csv, collections, hashlib
from datetime import datetime, timezone
from pathlib import Path
csv.field_size_limit(10**9)
R = Path(sys.argv[1]); sys.path.insert(0, sys.argv[2]); SALIDA = Path(sys.argv[3]); ETIQUETA = sys.argv[4]
from atlas_core.destino_operacional import archivos_con_destino_decidido, proyectar_destino, destino_vigente
A = R / 'operacion' / 'actual'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
huellas = {p.name: sha(p) for p in (A / 'analisis_completo_guias.csv', A / 'decisiones_aplicadas.json')}
led = json.loads((A / 'decisiones_aplicadas.json').read_text(encoding='utf-8-sig'))
acd = archivos_con_destino_decidido(led)
filas = list(csv.DictReader(open(A / 'analisis_completo_guias.csv', encoding='utf-8-sig'), delimiter=';'))
sin = {}
for f in filas:
    pr = proyectar_destino(f, led, archivos_con_decision=acd) if destino_vigente(f, led, archivos_con_decision=acd) else f
    if pr.get('estado_ruta') != 'RUTA_CALCULADA':
        sin[f['numero_guia'].strip()] = (pr.get('motivo_ruta') or '').split(':')[0]
est = json.loads((A / 'estado_operacion.json').read_text(encoding='utf-8'))
v = list(csv.DictReader(open(R / est['reporte_vigente'] / 'viajes.csv', encoding='utf-8-sig'), delimiter=';'))
pt = json.loads((A / 'pendientes_tecnicos.json').read_text(encoding='utf-8'))['pendientes']
dp = json.loads((A / 'decisiones_pendientes.json').read_text(encoding='utf-8-sig'))
lista = dp.get('decisiones', dp) if isinstance(dp, dict) else dp
tarjetas = sorted({d['documento']['numero_guia'] for d in lista if (d.get('contexto') or {}).get('revision_ruta_destino_confirmado')})
viajes_sin_ruta = sum(1 for x in v if x['estado_ruta'] != 'RUTA_CALCULADA' and not (
    x['estado_ruta'] == '' and x['entregas'] not in ('', '[]')
    and all(e.get('estado_ruta') == 'RUTA_CALCULADA' for e in json.loads(x['entregas'] or '[]'))))
res = {'etiqueta': ETIQUETA, 'en': datetime.now(timezone.utc).isoformat(), 'reporte': est['reporte_vigente'],
       'version': est.get('version'), 'n_guias_sin_ruta': len(sin), 'guias_sin_ruta': dict(sorted(sin.items())),
       'motivos': dict(collections.Counter(sin.values()).most_common()), 'viajes': len(v),
       'viajes_estado': dict(collections.Counter(x['estado'] for x in v)), 'viajes_sin_ruta': viajes_sin_ruta,
       'km': {x['viaje_id']: x['distancia_km'] for x in v}, 'cola_tecnica': len(pt),
       'cola_por_espera': dict(collections.Counter(p.get('estado_espera') for p in pt)),
       'tarjetas_ruta_destino_confirmado': tarjetas, 'decisiones_pendientes': len(lista)}
assert {p.name: sha(p) for p in (A / 'analisis_completo_guias.csv', A / 'decisiones_aplicadas.json')} == huellas, 'la raíz cambió durante la medición: repetir'
SALIDA.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
print(ETIQUETA, 'version', res['version'], 'guias_sin_ruta', len(sin), 'viajes_sin_ruta', viajes_sin_ruta,
      res['viajes_estado'], 'cola', len(pt), 'tarjetas_ruta', len(tarjetas), 'decisiones_pendientes', len(lista))
