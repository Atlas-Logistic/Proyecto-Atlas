"""Consulta B1: proyeccion territorial sin escritura ni propagacion entre destinos."""
import csv
import json
import pytest
from atlas_core.recuperacion_comuna_b1 import comuna_recuperable, proyectar_comunas
from atlas_core.identidad_destino import IndiceIdentidadDestinos
from atlas_core.responder_consulta_atlas import responder_consulta_atlas

INDICE = IndiceIdentidadDestinos(())

def documento(n='1', direccion='CALLE PRUEBA 123 QUILICURA', comuna='', operacional=''):
    return {'numero_guia':n, 'archivo':n+'.jpg', 'despachar_a_crudo':direccion,
            'direccion_operacional':operacional, 'comuna_operacional':comuna}

def viaje(docs, entregas=None, comuna=''):
    if entregas is None:
        entregas=[{'numeros_guia':[d['numero_guia'] for d in docs], 'estado_ruta':'RUTA_CALCULADA', 'motivo_ruta':''}]
    return {'viaje_id':'v1', 'numero_transporte':'1234567', 'fecha':'01-12-2026', 'estado':'CONFIRMADO',
            'numeros_guia':' | '.join(d['numero_guia'] for d in docs), 'localidad_entrega':comuna,
            'entregas':json.dumps(entregas), 'documentos_operacionales':json.dumps(docs)}

def test_una_o_varias_guias_misma_direccion_y_comuna():
    assert comuna_recuperable(viaje([documento()]), INDICE)=='QUILICURA'
    docs=[documento('1'),documento('2','CALLE PRUEBA 123')]
    assert comuna_recuperable(viaje(docs),INDICE)=='QUILICURA'

def test_comuna_confirmada_de_entrega_con_direccion_igual():
    e=[{'numeros_guia':['1'], 'localidad_entrega':'QUILICURA', 'estado_ruta':'SIN_CONEXION', 'motivo_ruta':'SIN_CONEXION'}]
    assert comuna_recuperable(viaje([documento(direccion='CALLE PRUEBA 123')],e),INDICE)=='QUILICURA'

@pytest.mark.parametrize('docs,entregas', [
    ([documento('1'),documento('2','CALLE PRUEBA 124')],None),
    ([documento('1'),documento('2','CALLE PRUEBA 123 RENCA')],None),
    ([documento('1',comuna='RENCA')],None),
    ([documento('1',comuna='SANTIAGO')],None),
    ([documento('1',direccion='CALLE PRUEBA 123 SANTIAGO')],None),
    ([documento('1',direccion='CALLE PRUEBA')],None),
    ([documento('1')],[{'numeros_guia':['1'],'estado_ruta':'REQUIERE_REVISION','motivo_ruta':'GEOCODIFICACION_FUERA_DE_COMUNA'}]),
    ([documento('1')],[{'numeros_guia':['2'],'estado_ruta':'RUTA_CALCULADA'}]),
])
def test_conflictos_y_datos_insuficientes_se_abstienen(docs,entregas):
    assert comuna_recuperable(viaje(docs,entregas),INDICE)==''

def test_entregas_diferentes_no_heredan_comuna():
    docs=[documento('1'),documento('2','OTRA CALLE 456')]
    e=[{'numeros_guia':['1']}, {'numeros_guia':['2']}]
    assert comuna_recuperable(viaje(docs,e),INDICE)==''
    docs[1]['despachar_a_crudo']='OTRA CALLE 456 RENCA'
    assert comuna_recuperable(viaje(docs,e),INDICE)==''
    docs[1]['despachar_a_crudo']='OTRA CALLE 456 QUILICURA'
    assert comuna_recuperable(viaje(docs,e),INDICE)=='QUILICURA'

def test_nunca_sobrescribe_comuna_existente():
    a=viaje([documento()],comuna='RENCA')
    assert comuna_recuperable(a,INDICE)==''
    assert proyectar_comunas([a],None)==[a]

def test_b1_lista_usa_proyeccion_sin_modificar_fuente(tmp_path):
    ruta=tmp_path/'viajes.csv'; rows=[viaje([documento()]),viaje([documento('2','CALLE PRUEBA 123')])]
    rows[1]['viaje_id']='v2'; rows[1]['numero_transporte']='1234568'
    with ruta.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0],delimiter=';');w.writeheader();w.writerows(rows)
    antes=ruta.read_bytes()
    r=responder_consulta_atlas('cuantos viajes sin comuna',ruta_viajes=ruta,raiz_atlas=tmp_path)
    assert r.resultado.resultado==1
    assert ruta.read_bytes()==antes

def test_region_contradictoria_no_se_infiere():
    e=[{'numeros_guia':['1'],'estado_ruta':'RUTA_CALCULADA','region_entrega':'Del Bio-Bio'}]
    assert comuna_recuperable(viaje([documento()],e),INDICE)==''

def test_reutiliza_destino_confirmado_y_rechaza_otro_numero():
    from tests.test_entregas_identidad_destino import _indice
    indice = _indice()
    assert comuna_recuperable(viaje([documento(direccion='SANTA ISABEL S85 SANTIAGO LAMPA')]), indice)=='LAMPA'
    assert comuna_recuperable(viaje([documento(direccion='SANTA ISABEL 586 SANTIAGO LAMPA')]), indice)=='LAMPA'
    # La comuna impresa explicita por si sola no acredita que 586 sea 585.
    docs=[documento('1','SANTA ISABEL 585 SANTIAGO LAMPA'), documento('2','SANTA ISABEL 586 SANTIAGO LAMPA')]
    assert comuna_recuperable(viaje(docs),indice)==''
