"""Convivencia integrada (copia AISLADA de CASA): tarjetas de destino confirmado
(Codex 1ffd69c) + recuperación automática (c4a13e3) + B1 lote con base INE.
Uso: convivencia.py <copia> <motor> <salida.json> <raiz_real> <validar_real.py>"""
import sys, json, csv, os, hashlib, subprocess
from pathlib import Path
csv.field_size_limit(10**9)
COPIA = Path(sys.argv[1]); MOTOR = sys.argv[2]; SALIDA = Path(sys.argv[3]); REAL = Path(sys.argv[4]); VALIDAR = sys.argv[5]
sys.path.insert(0, MOTOR)
assert 'pruebas' in str(COPIA).lower() and not os.environ.get('ATLAS_CLOUD_MOTOR_TOKEN')
A = COPIA / 'operacion' / 'actual'
DATASET = A / 'analisis_completo_guias.csv'
from atlas_core.decisiones_pendientes import _revisiones_ruta_destino_confirmado
from atlas_core.destino_operacional import destino_vigente, calcular_ruta_operacional
from atlas_core.transaccion_lote import TransaccionLote

sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
REALES = ('operacion/actual/analisis_completo_guias.csv', 'operacion/actual/decisiones_aplicadas.json',
          'operacion/actual/pendientes_tecnicos.json', 'operacion/actual/estado_operacion.json',
          'operacion/actual/decisiones_pendientes.json')
real0 = {p: sha(REAL / p) for p in REALES}


def tarjetas():
    return sorted({d['documento']['numero_guia'] for d in _revisiones_ruta_destino_confirmado(
        ruta_dataset=DATASET, archivos_excluidos=set(), guias_alcance=None)})


def publicadas():
    datos = json.loads((A / 'decisiones_pendientes.json').read_text(encoding='utf-8-sig'))
    lista = datos.get('decisiones', datos) if isinstance(datos, dict) else datos
    return sorted({d['documento']['numero_guia'] for d in lista
                   if (d.get('contexto') or {}).get('revision_ruta_destino_confirmado')})


def humanas():
    led = json.loads((A / 'decisiones_aplicadas.json').read_text(encoding='utf-8-sig'))
    return sorted(a.get('decision_id', '') for a in led['aplicaciones'] if a.get('tipo') == 'DESTINO_OPERACIONAL_DOCUMENTO'), led


res = {}
res['tarjetas_antes'] = tarjetas()
res['tarjetas_publicadas_antes'] = publicadas()
humanas0, led = humanas()
ledger0 = sha(A / 'decisiones_aplicadas.json')

# --- B1 lote con base territorial INE: misma copia de lote que usa la acción oficial.
filas = {f['numero_guia'].strip(): f for f in csv.DictReader(open(DATASET, encoding='utf-8-sig'), delimiter=';')}
res['lote_b1'] = {}
for g in ('493359', '493358', '493368'):
    f = filas[g]; v = destino_vigente(f, led)
    tx = TransaccionLote(COPIA, documentos=[f['archivo']])
    tx.preparar()
    try:
        assert not (tx.copia / 'datos_privados' / 'geografia').exists(), 'el lote no debía copiar la base INE'
        sin = calcular_ruta_operacional(f, v['direccion'], v['comuna'], carpeta_catalogos=tx.copia / 'catalogos_privados')
        with tx.aislada():
            con = calcular_ruta_operacional(f, v['direccion'], v['comuna'], carpeta_catalogos=tx.copia / 'catalogos_privados')
    finally:
        tx.descartar()
    res['lote_b1'][g] = {'direccion': v['direccion'], 'comuna': v['comuna'],
                         'fuera_del_lote_sin_base': [sin.get('estado_ruta'), sin.get('motivo') or sin.get('motivo_ruta')],
                         'dentro_del_lote': [con.get('estado_ruta'), con.get('distancia_km')]}
    print('lote', g, res['lote_b1'][g])

# --- Recuperación automática (2 pasadas, mismas mediciones que la validación de la rama).
r = subprocess.run([sys.executable, VALIDAR, str(COPIA), MOTOR, str(SALIDA.with_name('validacion_integrada.json')), str(REAL)],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print(r.stdout[-3000:], r.stderr[-3000:])
assert r.returncode == 0, 'validar_real falló'
val = json.loads(SALIDA.with_name('validacion_integrada.json').read_text(encoding='utf-8'))

res['tarjetas_despues'] = tarjetas()
res['tarjetas_publicadas_despues'] = publicadas()
humanas1, _ = humanas()
res['tarjetas_retiradas'] = sorted(set(res['tarjetas_antes']) - set(res['tarjetas_despues']))
res['tarjetas_nuevas'] = sorted(set(res['tarjetas_despues']) - set(res['tarjetas_antes']))
res['retiradas_son_recuperadas'] = set(res['tarjetas_retiradas']) <= set(val['guias_recuperadas'])
res['tarjetas_sin_ruta_coherentes'] = set(res['tarjetas_despues']) <= set(val['despues']['guias_sin_ruta'])
res['confirmaciones_humanas_intactas'] = humanas0 == humanas1 and sha(A / 'decisiones_aplicadas.json') == ledger0
res['km_cambiados'] = val['viajes_km_cambiados']
res['guias_recuperadas'] = val['guias_recuperadas']
res['guias_nuevas_sin_ruta'] = val['guias_nuevas_sin_ruta']
res['medicion'] = {k: {x: val[k][x] for x in ('n_guias_sin_ruta', 'viajes_sin_ruta', 'viajes_estado', 'cola_tecnica')}
                   for k in ('antes', 'despues', 'final')}
res['raiz_real_intacta'] = {p: sha(REAL / p) for p in REALES} == real0
SALIDA.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
for k in ('tarjetas_antes', 'tarjetas_publicadas_antes', 'tarjetas_despues', 'tarjetas_publicadas_despues',
          'tarjetas_retiradas', 'tarjetas_nuevas', 'retiradas_son_recuperadas', 'tarjetas_sin_ruta_coherentes',
          'confirmaciones_humanas_intactas', 'km_cambiados', 'guias_nuevas_sin_ruta', 'medicion', 'raiz_real_intacta'):
    print(k, res[k])
