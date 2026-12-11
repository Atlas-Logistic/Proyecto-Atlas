import csv
import json
import pytest
from tests.test_acciones_operacionales import entorno, _fila
from atlas_core.procesamiento_masivo import COLUMNAS
from atlas_core.decisiones_pendientes import regenerar_decisiones_persistidas, generar_artefacto
from atlas_core.recalculo_ruta_planta import CLAVE_RUTA_OPERACIONAL


def guardar(mundo, filas, entradas):
    with mundo['dataset'].open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS, delimiter=';'); w.writeheader(); w.writerows(filas)
    (mundo['actual'] / 'decisiones_aplicadas.json').write_text(json.dumps({'aplicaciones': entradas}), encoding='utf-8')


def entrada(fila, motivo, direccion):
    return {'tipo':'DESTINO_OPERACIONAL_DOCUMENTO', 'accion':'CORREGIR_DESTINO_OPERACIONAL',
            'decision_id':'destino-'+fila['numero_guia'], 'documento':{'archivo':fila['archivo'], 'numero_guia':fila['numero_guia'], 'numero_transporte':fila['numero_transporte']},
            'destino_operacional':{'direccion':direccion, 'comuna':'LAMPA'},
            'ruta_operacional':{'estado_ruta':'PENDIENTE', 'motivo':motivo}, 'confirmado_por':'JAVIER'}


def tarjetas(mundo, existentes=()):
    ds = regenerar_decisiones_persistidas(decisiones=existentes, carpeta_catalogos=mundo['cat'], ruta_dataset=mundo['dataset'])
    resultado = generar_artefacto(ruta_dataset=mundo['dataset'], carpeta_catalogos=mundo['cat'], decisiones=ds)
    return [d for d in resultado['decisiones'] if (d.get('contexto') or {}).get('revision_ruta_destino_confirmado')]


def test_ciclo_rutas_confirmadas_y_recalculo(entorno):
    f1 = _fila('493364', planta_origen_id='planta', distancia_km='42')
    f2 = _fila('493358', planta_origen_id='planta', distancia_km='42')
    e1 = entrada(f1, 'GEOCODIFICACION_CONTRADICE_COMUNA_CONFIRMADA', 'SANTA ISABEL 585 SANTIAGO')
    e2 = entrada(f2, 'MULTIPLES_UBICACIONES_DISPERSAS(4)', 'CAMINO A MELIPILLA 1O800')
    guardar(entorno, [f1, f2], [e1, e2])
    ledger = (entorno['actual'] / 'decisiones_aplicadas.json').read_bytes()
    primera = tarjetas(entorno)
    assert {d['documento']['numero_guia'] for d in primera} == {'493364', '493358'}
    assert {d['motivos'][0] for d in primera} == {'GEOCODIFICACION_CONTRADICE_COMUNA_CONFIRMADA', 'MULTIPLES_UBICACIONES_DISPERSAS'}
    segunda = tarjetas(entorno, primera)
    assert {d['decision_id'] for d in primera} == {d['decision_id'] for d in segunda}
    assert len(segunda) == 2
    ruta = {'estado_ruta':'RUTA_CALCULADA', 'distancia_km':'23.5', 'comuna':'LAMPA', 'planta_origen_id':'planta'}
    f1['metricas_procesamiento_json'] = json.dumps({CLAVE_RUTA_OPERACIONAL: {'decision_id':e1['decision_id'], 'direccion':e1['destino_operacional']['direccion'], 'comuna':'LAMPA', 'ruta':ruta}})
    guardar(entorno, [f1, f2], [e1, e2])
    assert (entorno['actual'] / 'decisiones_aplicadas.json').read_bytes() == ledger
    quedan = tarjetas(entorno, segunda)
    assert [d['documento']['numero_guia'] for d in quedan] == ['493358']
    assert tarjetas(entorno, quedan) == quedan
    f2['metricas_procesamiento_json'] = json.dumps({CLAVE_RUTA_OPERACIONAL: {'decision_id':e2['decision_id'], 'direccion':e2['destino_operacional']['direccion'], 'comuna':'LAMPA', 'ruta':ruta}})
    guardar(entorno, [f1, f2], [e1, e2])
    assert tarjetas(entorno, quedan) == []


def test_ruta_valida_desde_confirmacion_no_crea_tarjeta(entorno):
    fila = _fila('500001', planta_origen_id='planta')
    e = entrada(fila, '', 'CALLE 10')
    e['ruta_operacional'] = {'estado_ruta':'RUTA_CALCULADA', 'distancia_km':'10', 'comuna':'LAMPA'}
    guardar(entorno, [fila], [e])
    assert tarjetas(entorno) == []

def test_corregir_desde_tarjeta_recalcula_ruta_humana(mundo, ruta):
    from tests.test_resolucion_tarjetas_revision_p0 import _tarjeta_destino, _pendientes
    from tests.test_vista_previa_b1_sin_turno import _filas, _previa, _confirmar_con_turno
    _tarjeta_destino(mundo)
    fila = next(f for f in _filas(mundo['dataset']) if f['numero_guia'] == '500001')
    e = entrada(fila, 'MULTIPLES_UBICACIONES_DISPERSAS(4)', 'SANTA ISABEL 585 SANTIAGO')
    ledger_path = mundo['actual'] / 'decisiones_aplicadas.json'
    ledger = json.loads(ledger_path.read_text(encoding='utf-8'))
    ledger['aplicaciones'].append(e)
    ledger_path.write_text(json.dumps(ledger), encoding='utf-8')
    tarjetas_vivas = tarjetas(mundo, _pendientes(mundo))
    assert len(tarjetas_vivas) == 1
    mundo['confirmar']()
    decision_id = tarjetas_vivas[0]['decision_id']
    conversacion = 'revision-' + decision_id
    p = _previa(mundo, f'@revision:{decision_id} SANTA ISABEL 585, LAMPA', conversacion)
    assert p['estado'] == 'PREVIEW_PENDIENTE', p
    final = _confirmar_con_turno(mundo['raiz'], f'@revision:{decision_id} sí', conversacion=conversacion)
    assert final['estado'] == 'EJECUTADA', final
    assert ruta
    assert not tarjetas(mundo, _pendientes(mundo))

from tests.test_resolucion_tarjetas_revision_p0 import mundo, ruta

def test_copias_filas_reales_con_ledger_reconstruido(entorno):
    import os
    from pathlib import Path
    fuente = os.environ.get('ATLAS_FIXTURE_RUTAS_REALES')
    if not fuente:
        pytest.skip('fixture local no incluida en repositorio')
    csv.field_size_limit(max(csv.field_size_limit(), 100_000_000))
    with Path(fuente).open(encoding='utf-8-sig', newline='') as f:
        filas = [r for r in csv.DictReader(f, delimiter=';') if r.get('numero_guia') in {'493364', '493358'}]
    assert {f['numero_guia'] for f in filas} == {'493364', '493358'}
    asientos = []
    for f in filas:
        if f['numero_guia'] == '493364':
            e = entrada(f, 'GEOCODIFICACION_CONTRADICE_COMUNA_CONFIRMADA', 'SANTA ISABEL 585 SANTIAGO')
        else:
            e = entrada(f, 'MULTIPLES_UBICACIONES_DISPERSAS', 'CAMINO A MELIPILLA 1O800')
            e['destino_operacional']['comuna'] = 'MAIPU'
        asientos.append(e)
    guardar(entorno, filas, asientos)
    antes = (entorno['actual'] / 'decisiones_aplicadas.json').read_bytes()
    d = tarjetas(entorno)
    assert {x['documento']['numero_guia']:x['motivos'][0] for x in d} == {
        '493364':'GEOCODIFICACION_CONTRADICE_COMUNA_CONFIRMADA',
        '493358':'MULTIPLES_UBICACIONES_DISPERSAS'}
    assert (entorno['actual'] / 'decisiones_aplicadas.json').read_bytes() == antes

def test_motivo_de_recalculo_pendiente_reemplaza_el_historico(entorno):
    f = _fila('500001', planta_origen_id='planta')
    e = entrada(f, 'MULTIPLES_UBICACIONES_DISPERSAS', 'CALLE 10')
    f['metricas_procesamiento_json'] = json.dumps({CLAVE_RUTA_OPERACIONAL: {
        'decision_id': e['decision_id'], 'direccion': 'CALLE 10', 'comuna': 'LAMPA',
        'ruta': {'estado_ruta': 'PENDIENTE', 'motivo': 'SIN_ACCESO_VIAL', 'planta_origen_id': 'planta'}}})
    guardar(entorno, [f], [e])
    d = tarjetas(entorno)
    assert len(d) == 1 and d[0]['motivos'] == ['SIN_ACCESO_VIAL']

def test_correccion_sin_ruta_mantiene_revision(mundo, monkeypatch):
    from tests.test_resolucion_tarjetas_revision_p0 import _tarjeta_destino, _pendientes
    from tests.test_vista_previa_b1_sin_turno import _filas, _previa, _confirmar_con_turno
    import atlas_core.destino_operacional as destino
    _tarjeta_destino(mundo)
    fila = next(f for f in _filas(mundo['dataset']) if f['numero_guia'] == '500001')
    e = entrada(fila, 'MULTIPLES_UBICACIONES_DISPERSAS', 'SANTA ISABEL 585 SANTIAGO')
    ledger_path = mundo['actual'] / 'decisiones_aplicadas.json'
    ledger = json.loads(ledger_path.read_text(encoding='utf-8'))
    ledger['aplicaciones'].append(e)
    ledger_path.write_text(json.dumps(ledger), encoding='utf-8')
    d = tarjetas(mundo, _pendientes(mundo))[0]
    mundo['confirmar']()
    monkeypatch.setattr(destino, 'calcular_ruta_operacional', lambda *a, **k: {
        'estado_ruta': 'PENDIENTE', 'motivo': 'MULTIPLES_UBICACIONES_DISPERSAS'})
    conv = 'revision-' + d['decision_id']
    assert _previa(mundo, f"@revision:{d['decision_id']} SANTA ISABEL 585, LAMPA", conv)['estado'] == 'PREVIEW_PENDIENTE'
    resultado = _confirmar_con_turno(mundo['raiz'], f"@revision:{d['decision_id']} si", conversacion=conv)
    assert resultado['estado'] == 'EJECUTADA'
    assert len(tarjetas(mundo, _pendientes(mundo))) == 1
