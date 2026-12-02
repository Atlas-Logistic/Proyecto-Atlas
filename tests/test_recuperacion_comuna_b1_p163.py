import csv
import json
from types import SimpleNamespace
import pytest
from atlas_core.identidad_destino import IndiceIdentidadDestinos
from atlas_core.recuperacion_comuna_b1 import RecuperadorEntregas, proyectar_entregas


def entorno(tmp_path, monkeypatch, destinos=()):
    from atlas_core.catalogo_destinos import CatalogoDestinos
    monkeypatch.setattr(CatalogoDestinos, 'listar', lambda self: list(destinos))
    actual = tmp_path / 'operacion/actual'
    actual.mkdir(parents=True)
    (actual / 'decisiones_aplicadas.json').write_text(json.dumps({'aplicaciones': []}), encoding='utf-8')
    filas = [{'archivo':'a.jpg','numero_guia':'123456','numero_transporte':'1234567'}]
    with (actual / 'analisis_completo_guias.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=filas[0],delimiter=';'); w.writeheader(); w.writerows(filas)
    return actual


def destino(direccion='CALLE PRUEBA 123', comuna='QUILICURA', ident='x'):
    return SimpleNamespace(estado_vigencia='ACTIVO',estado_calidad='CONFIRMADO',direccion=direccion,comuna=comuna,destino_id=ident)


def datos(direccion='CALLE PRUEBA 123 SANTIAGO'):
    e={'numeros_guia':['123456'],'estado_ruta':'RUTA_CALCULADA'}
    d={'archivo':'a.jpg','numero_guia':'123456','despachar_a_crudo':direccion}
    return e,[d]


def test_destino_confirmado_exige_coincidencia_exacta_y_unica(tmp_path,monkeypatch):
    entorno(tmp_path,monkeypatch,[destino()])
    r=RecuperadorEntregas(tmp_path,IndiceIdentidadDestinos(()))
    e,d=datos(); x=r.resolver(e,d)
    assert x['comuna']=='QUILICURA' and x['metodo']=='DESTINO_CONFIRMADO_EXACTO'
    assert not r.resolver(*datos('CALLE PRUEBA 124 SANTIAGO'))
    assert not r.resolver(*datos('CALLE PRUEBB 123 SANTIAGO'))
    assert not r.resolver(*datos('CALLE PRUEBA 123 SUFIJO INCIERTO'))
    r.catalogo[('CALLE PRUEBA','123')].append(destino(comuna='RENCA',ident='y'))
    assert not r.resolver(e,d)


def test_ocr_documental_inequivoco_y_abstencion(tmp_path,monkeypatch):
    entorno(tmp_path,monkeypatch)
    r=RecuperadorEntregas(tmp_path,IndiceIdentidadDestinos(()))
    x=r.resolver(*datos('CALLE PRUEBA 123 OUILICURA'))
    assert x['comuna']=='QUILICURA' and x['metodo']=='DIRECCION_DOCUMENTAL_OPERABLE'
    assert not r.resolver(*datos('CALLE PRUEBA 123 LAPA'))
    assert not r.resolver(*datos('CALLE PRUEBA 123 SANTIAGO'))


def test_confirmacion_humana_y_conflicto_de_region_no_se_sustituyen(tmp_path,monkeypatch):
    actual=entorno(tmp_path,monkeypatch,[destino()]); e,d=datos()
    ledger={'aplicaciones':[{'tipo':'CORRECCION_DOCUMENTAL_OPERADOR','accion':'NORMALIZAR_COMUNA_DESTINO','campo':'despachar_a_crudo','documento':{'archivo':'a.jpg','numero_guia':'123456'}}]}
    (actual/'decisiones_aplicadas.json').write_text(json.dumps(ledger),encoding='utf-8')
    r=RecuperadorEntregas(tmp_path,IndiceIdentidadDestinos(())); assert not r.resolver(e,d)
    r.ledger={'aplicaciones':[]}; e['region_entrega']='Del Bio-Bio'; assert not r.resolver(e,d)
    e['region_entrega']=''; e['estado_ruta']='REQUIERE_REVISION'; assert not r.resolver(e,d)


def test_proyeccion_de_solo_lectura_por_entrega(tmp_path,monkeypatch):
    entorno(tmp_path,monkeypatch,[destino()]); e,d=datos()
    v={'viaje_id':'v','localidad_entrega':'QUILICURA','entregas':json.dumps([e]),'documentos_operacionales':json.dumps(d)}
    antes=json.dumps(v,sort_keys=True)
    salida=proyectar_entregas([v],tmp_path)
    entrega=json.loads(salida[0]['entregas'])[0]
    assert entrega['localidad_entrega']=='QUILICURA'
    assert entrega['comuna_recuperacion']['documentos'][0]['archivo']=='a.jpg'
    assert salida[0]['localidad_entrega']=='QUILICURA' and json.dumps(v,sort_keys=True)==antes


def test_no_contradice_comuna_del_viaje_con_una_sola_entrega(tmp_path,monkeypatch):
    entorno(tmp_path,monkeypatch,[destino()]); e,d=datos()
    v={'localidad_entrega':'RENCA','entregas':json.dumps([e]),'documentos_operacionales':json.dumps(d)}
    assert proyectar_entregas([v],tmp_path)==[v]

def test_falta_evidencia_y_folio_duplicado_no_proyectan(tmp_path,monkeypatch):
    actual=entorno(tmp_path,monkeypatch,[destino()]); e,d=datos()
    r=RecuperadorEntregas(tmp_path,IndiceIdentidadDestinos(()))
    r.filas[('a.jpg','123456')].append(dict(r.filas[('a.jpg','123456')][0]))
    assert not r.resolver(e,d)
    r.ledger=None
    assert not r.resolver(e,d)


def test_documento_con_localidad_contradictoria_no_se_sustituye(tmp_path,monkeypatch):
    entorno(tmp_path,monkeypatch,[destino()]); e,d=datos()
    r=RecuperadorEntregas(tmp_path,IndiceIdentidadDestinos(()))
    r.filas[('a.jpg','123456')][0]['localidad_entrega']='RENCA'
    assert not r.resolver(e,d)

def test_b1_usa_la_proyeccion_sin_escribir(tmp_path,monkeypatch):
    from atlas_core.responder_consulta_atlas import responder_consulta_atlas
    entorno(tmp_path,monkeypatch,[destino()]); e,d=datos()
    v={'viaje_id':'v','numero_transporte':'1234567','fecha':'01-12-2026','localidad_entrega':'',
       'numeros_guia':'123456','entregas':json.dumps([e]),'documentos_operacionales':json.dumps(d)}
    ruta=tmp_path/'viajes.csv'
    with ruta.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=v,delimiter=';'); w.writeheader(); w.writerow(v)
    antes=ruta.read_bytes()
    respuesta=responder_consulta_atlas('listar viajes sin comuna',ruta_viajes=ruta,raiz_atlas=tmp_path)
    assert respuesta.resultado.total_coincidencias==0
    assert respuesta.resultado.faltantes==()
    assert ruta.read_bytes()==antes
