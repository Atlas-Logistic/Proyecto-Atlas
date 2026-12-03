import csv
import json
import pytest
from atlas_core.edicion_ficha_b1 import codificar_lote, identidades_edicion
from tests.test_edicion_ficha_b1 import b1, entorno, cambio, filas  # noqa: F401

@pytest.mark.parametrize('campo,valor', [('rut_chofer','12345678-4'), ('rut_cliente','76.111.111-5'), ('rut_chofer','abc')])
def test_rut_invalido_rechazado(entorno, b1, campo, valor):
    antes=entorno['dataset'].read_bytes()
    r=b1.atender('rut',codificar_lote([cambio('500001',campo,valor)]))
    assert r['estado']=='RECHAZADA', r
    assert entorno['dataset'].read_bytes()==antes
    assert b1.pendiente('rut') is None

@pytest.mark.parametrize('campo,valor', [('rut_chofer','76111111-6'), ('rut_cliente','12345678-5')])
def test_rut_contradictorio_advertido_pero_corregible_sin_catalogo(entorno,b1,campo,valor):
    before={x:(entorno['cat']/x).read_bytes() for x in ('choferes.json','clientes.json')}
    r=b1.atender('rut',codificar_lote([cambio('500001',campo,valor)]))
    assert r['estado']=='PREVIEW_PENDIENTE', r
    assert 'DISCREPANCIA:' in str(r['preview']), r
    assert len(r['tablas'][0]['filas'])==1
    assert r['tablas'][0]['filas'][0][1] in ('RUT chofer','RUT cliente')
    r=b1.atender('rut','sí')
    assert r['estado']=='EJECUTADA', r
    assert filas(entorno)['500001'][campo]==valor
    assert all((entorno['cat']/x).read_bytes()==v for x,v in before.items())

def test_identidades_activas_y_ficha_editable(entorno,b1):
    ids=identidades_edicion(b1.capa._ctx)
    assert {'nombre':'LUIS REYES','rut':'12.345.678-5'} in ids['chofer']
    assert all(i['nombre']!='ANA SOTO' for i in ids['chofer'])
    r=b1.atender('rut','Datos de la guia 500001')
    assert r['estado']=='FICHA',r
    assert {'rut_chofer','rut_cliente'} <= set(r['ficha']['edicion']['campos_editables'])

def test_cambio_chofer_y_rut_catalogado_accion_oficial(entorno, b1):
    ruta=entorno['cat']/'choferes.json'
    cat=json.loads(ruta.read_text(encoding='utf-8'))
    cat['761111116']={'nombre':'PEDRO PRUEBA','rut':'76111111-6','aliases':[],'activo':True}
    ruta.write_text(json.dumps(cat),encoding='utf-8')
    antes=ruta.read_bytes()
    r=b1.atender('rut',codificar_lote([cambio('500001','rut_chofer','76.111.111-6'),cambio('500001','chofer','PEDRO PRUEBA')]))
    assert r['estado']=='PREVIEW_PENDIENTE', r
    assert r['preview']['cambios'][0]['accion']=='DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER'
    assert '76.111.111-6' in r['tablas'][0]['filas'][0][3]
    r=b1.atender('rut','sí')
    assert r['estado']=='EJECUTADA', r
    f=filas(entorno)['500001']
    assert (f['chofer'],f['rut_chofer'])==('PEDRO PRUEBA','76.111.111-6')
    assert ruta.read_bytes()==antes

def test_chofer_sin_cambio_rut_no_muestra_rut(entorno,b1):
    ruta=entorno['cat']/'choferes.json'
    cat=json.loads(ruta.read_text(encoding='utf-8'))
    cat['761111116']={'nombre':'PEDRO PRUEBA','rut':'76111111-6','aliases':[],'activo':True}
    ruta.write_text(json.dumps(cat),encoding='utf-8')
    with entorno['dataset'].open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f,delimiter=';'); columnas=reader.fieldnames; datos=list(reader)
    datos[0]['rut_chofer']='76.111.111-6'
    with entorno['dataset'].open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=columnas,delimiter=';'); writer.writeheader(); writer.writerows(datos)
    r=b1.atender('rut',codificar_lote([cambio('500001','chofer','PEDRO PRUEBA')]))
    assert r['estado']=='PREVIEW_PENDIENTE', r
    assert r['tablas'][0]['filas'][0][1]=='Chofer'
    assert '76.111.111-6' not in str(r['tablas'])
