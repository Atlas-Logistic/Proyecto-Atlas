import json
from atlas_core.faltantes_guia import construir_entregas_sin_comuna

def test_entregas_separadas_y_referencias(tmp_path):
    ruta = tmp_path / 'operacion/actual/analisis_completo_guias.csv'
    ruta.parent.mkdir(parents=True)
    ruta.write_text('numero_guia;archivo\n123456;a.jpg\n234567;b.jpg\n', encoding='utf-8')
    docs = [{'numero_guia':'123456','archivo':'a.jpg','cliente':'A'}, {'numero_guia':'234567','archivo':'b.jpg','cliente':'B'}]
    entregas = [{'numeros_guia':['123456'],'destino_operacional':'Calle 1'}, {'numeros_guia':['234567'],'destino_operacional':'Calle 2'}]
    ev = [{'numero_guia':'123456','archivo':'a.jpg','fecha':'2026-01-01','chofer':'Ana'}, {'numero_guia':'234567','archivo':'b.jpg','fecha':'2026-01-02','chofer':'Beto'}]
    viaje = {'viaje_id':'v','numero_transporte':'1234567890','entregas':json.dumps(entregas),'documentos_operacionales':json.dumps(docs),'evidencias_documentos':json.dumps(ev)}
    items = construir_entregas_sin_comuna([viaje],todos_los_viajes=[viaje],raiz_atlas=tmp_path)
    assert [(x['direccion'],x['cliente'],x['chofer'],x['numero_guia']) for x in items] == [('Calle 1','A','Ana','123456'),('Calle 2','B','Beto','234567')]
    assert items[0]['referencia_documental']['consulta_ficha'] == 'Datos de la guia 123456'
    assert all(x['estado_resolucion'] == 'PENDIENTE' for x in items)

def test_folio_ambiguo_y_sin_detalle_no_inventan_enlace():
    doc = {'numero_guia':'123456','archivo':'a.jpg'}
    viaje = {'entregas':json.dumps([{'numeros_guia':['123456']},{'numeros_guia':['123456']}]),'documentos_operacionales':json.dumps([doc])}
    items = construir_entregas_sin_comuna([viaje],todos_los_viajes=[viaje])
    assert len(items) == 2
    assert all(x['referencia_documental']['consulta_ficha'] is None and x['referencia_documental']['archivo'] is None for x in items)
    assert construir_entregas_sin_comuna([{}],todos_los_viajes=[{}])[0]['estado_resolucion'] == 'SIN_DETALLE'
import csv
from atlas_core.responder_consulta_atlas import responder_consulta_atlas

def test_consulta_viaje_parcial_con_varias_guias(tmp_path):
    docs = [
        {'numero_guia':'123456','archivo':'a.jpg','cliente':'A','despachar_a_crudo':'CALLE UNO 123 QUILICURA'},
        {'numero_guia':'234567','archivo':'b.jpg','cliente':'B','despachar_a_crudo':'CALLE DOS 456'},
        {'numero_guia':'345678','archivo':'c.jpg','cliente':'B','despachar_a_crudo':'CALLE DOS 456'},
    ]
    entregas = [{'numeros_guia':['123456'],'localidad_entrega':'QUILICURA','destino_operacional':'CALLE UNO 123'},
                {'numeros_guia':['234567','345678'],'destino_operacional':'CALLE DOS 456'}]
    v={'viaje_id':'v','numero_transporte':'1234567890','fecha':'01-12-2026','localidad_entrega':'QUILICURA',
       'numeros_guia':'123456 | 234567 | 345678','entregas':json.dumps(entregas),'documentos_operacionales':json.dumps(docs)}
    ruta=tmp_path/'viajes.csv'
    with ruta.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=v,delimiter=';'); w.writeheader(); w.writerow(v)
    extr=tmp_path/'operacion/actual/analisis_completo_guias.csv'; extr.parent.mkdir(parents=True)
    extr.write_text('numero_guia;archivo\n123456;a.jpg\n234567;b.jpg\n345678;c.jpg\n',encoding='utf-8')
    for pregunta in ('listar viajes sin comuna','cuantos viajes sin comuna'):
        r=responder_consulta_atlas(pregunta,ruta_viajes=ruta,raiz_atlas=tmp_path)
        assert r.resultado.total_coincidencias == 1
        assert len(r.resultado.faltantes) == 1
        entrega=r.resultado.faltantes[0]
        assert entrega['direccion']=='CALLE DOS 456'
        assert entrega['numeros_guia']==['234567','345678']
        assert [d['referencia_documental']['consulta_ficha'] for d in entrega['documentos']] == ['Datos de la guia 234567','Datos de la guia 345678']
        assert 'Entregas pendientes: 1; viajes afectados: 1' in r.texto_respuesta

def test_folio_repetido_en_extraccion_no_ofrece_ficha(tmp_path):
    ruta = tmp_path / 'operacion/actual/analisis_completo_guias.csv'
    ruta.parent.mkdir(parents=True)
    ruta.write_text('numero_guia;archivo\n123456;a.jpg\n123456;otra.jpg\n', encoding='utf-8')
    viaje = {'entregas':json.dumps([{'numeros_guia':['123456']}]),
             'documentos_operacionales':json.dumps([{'numero_guia':'123456','archivo':'a.jpg'}])}
    item = construir_entregas_sin_comuna([viaje],todos_los_viajes=[viaje],raiz_atlas=tmp_path)[0]
    assert item['referencia_documental']['consulta_ficha'] is None
