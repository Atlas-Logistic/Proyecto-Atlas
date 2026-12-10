from datetime import datetime, timezone
import json
from atlas_core.incidencias_documentales import AlmacenIncidenciasDocumentales
from atlas_core.clasificacion_documental import evaluar_incidencia
from atlas_core.consultas_atlas import ConsultaAtlas, ejecutar_consulta_incidencias_documentales, DOMINIO_INCIDENCIAS_DOCUMENTALES


def registro(almacen, **cambios):
    datos = dict(contexto='Empresa A', numero_guia='100001', numero_transporte='T', campo='rut_chofer',
                 valor_documental='11111111-1', valor_canonico='33333333-3', tipo_incidencia='CAMPO',
                 evidencia=('OCR',), fecha=datetime(2026, 10, 1, tzinfo=timezone.utc),
                 estado='CONFIRMADA', clasificacion='DOCUMENTAL_CONFIRMADA')
    datos.update(cambios)
    return almacen.registrar(**datos)


def evidencia(**cambios):
    d = dict(valor_extraido_atlas='11111111-1', valor_comprobado_original='22222222-2',
             original_sha256='a'*64, original_referencia='guia.jpg', verificado_por='REVISOR',
             evidencia_operacional_independiente='acta historica de empresa')
    d.update(cambios)
    return d


def test_100001_ocr_no_es_emision(tmp_path):
    a = AlmacenIncidenciasDocumentales(tmp_path / 'a.json')
    i = registro(a, **evidencia())
    assert i.clasificacion == 'NO_VERIFICABLE'
    assert i.valor_extraido_atlas == '11111111-1'
    assert i.valor_comprobado_original == '22222222-2'
    assert evaluar_incidencia(i).clasificacion.value == 'NO_VERIFICABLE'


def test_error_documental_con_evidencia_completa(tmp_path):
    a = AlmacenIncidenciasDocumentales(tmp_path / 'a.json')
    i = registro(a, valor_documental='22222222-2', **evidencia())
    assert i.clasificacion == 'DOCUMENTAL_CONFIRMADA'
    assert a.listar()[0] == i
    assert evaluar_incidencia(i).clasificacion.value == 'DOCUMENTAL_CONFIRMADA'


def test_correccion_ocr_y_sin_fuente_no_confirman(tmp_path):
    a = AlmacenIncidenciasDocumentales(tmp_path / 'a.json')
    i = registro(a, **evidencia(evidencia_operacional_independiente=''))
    assert i.clasificacion == 'NO_VERIFICABLE'


def test_b1_legacy_no_confirma_y_no_reescribe(tmp_path):
    a = AlmacenIncidenciasDocumentales(tmp_path / 'a.json')
    i = registro(a, valor_documental='22222222-2', **evidencia())
    valido = i.a_dict()
    legado = dict(valido, numero_guia='100001', valor_documental='11111111-1', valor_comprobado_original='', original_sha256='')
    antes = (tmp_path / 'a.json').read_bytes()
    consulta = ConsultaAtlas(metrica='COUNT_INCIDENCIAS', dominio=DOMINIO_INCIDENCIAS_DOCUMENTALES)
    salida = ejecutar_consulta_incidencias_documentales(consulta, [legado, valido])
    assert salida.resultado == 1
    assert salida.viajes_soporte == (valido,)
    assert salida.advertencias
    assert (tmp_path / 'a.json').read_bytes() == antes
