"""Corte HTTP en lectura y recuperacion de diario, solo datos sinteticos."""
import http.client
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import pytest
from atlas_core import escritor_operativo as eo
from atlas_core import estado_confirmado as ec
from tests.test_estado_confirmado import CloudFalsa, Equipo, DATASET, CATALOGO, sha


@contextmanager
def servidor_corte(datos, *, modo):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args): pass
        def do_GET(self):
            self.server.rutas.append(self.path)
            self.send_response(200)
            if modo != 'corto_sin_longitud':
                self.send_header('Content-Length', str(len(datos)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(datos if modo == 'completo' else datos[:len(datos)//2])
            self.close_connection = True
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.rutas = []
    hilo = threading.Thread(target=server.serve_forever, daemon=True)
    hilo.start()
    try:
        with patch.object(eo, '_url', side_effect=lambda _base, path: f'http://127.0.0.1:{server.server_port}{path}'):
            yield server
    finally:
        server.shutdown(); server.server_close(); hilo.join()


def test_corte_real_reproduce_incompleteread_sin_reintento():
    datos = b'contenido sintetico' * 3000
    cliente = ec.ClienteEstado('https://cloud.test', 'prueba', 1)
    with servidor_corte(datos, modo='cortado') as servidor:
        with pytest.raises(http.client.IncompleteRead) as error:
            cliente.descargar(sha(datos))
        assert bytes(error.value.partial) == datos[:len(datos)//2]
        assert not ec.es_transitorio(error.value)
        assert servidor.rutas == ['/api/motor/estado/objetos/' + sha(datos)]
    with servidor_corte(datos, modo='completo'):
        assert cliente.descargar(sha(datos)) == datos


@pytest.mark.parametrize('modo,excepcion', [('cortado', http.client.IncompleteRead),
                                           ('corto_sin_longitud', ec.EstadoNoVerificado)])
def test_restauracion_no_sustituye_original_si_descarga_falla(tmp_path, modo, excepcion):
    raiz = tmp_path / 'atlas'; destino = raiz / DATASET
    destino.parent.mkdir(parents=True); destino.write_bytes(b'original intacto')
    datos = b'archivo nuevo sintetico' * 3000
    cliente = ec.ClienteEstado('https://cloud.test', 'prueba', 1)
    custodia = ec.CustodiaEstado(raiz, cliente, carpeta_local=tmp_path/'local')
    with servidor_corte(datos, modo=modo):
        with pytest.raises(excepcion): custodia._restaurar(DATASET, sha(datos))
    assert destino.read_bytes() == b'original intacto'
    assert list(destino.parent.glob('*.atlas_restaurar.*')) == []


@pytest.mark.parametrize('modo,excepcion', [('cortado', http.client.IncompleteRead),
                                           ('corto_sin_longitud', ec.EstadoNoVerificado)])
def test_relevo_no_publica_lote_si_segundo_objeto_llega_incompleto(tmp_path, modo, excepcion):
    cloud = CloudFalsa(); a = Equipo(tmp_path, 'a', cloud); b = Equipo(tmp_path, 'b', cloud)
    with patch('atlas_core.escritor_operativo._json', side_effect=cloud.json), \
         patch.object(ec.ClienteEstado, '_crudo', lambda c, h, **kw: cloud.crudo(c, h, **kw)):
        with a.lease() as semilla:
            assert semilla.adquirir()
            a.escribir(DATASET, 'v1'); a.escribir(CATALOGO, 'c1')
        b.escribir(DATASET, 'v1'); b.escribir(CATALOGO, 'c1')
        cloud.avanzar(3)
        lease_a = a.lease(); assert lease_a.adquirir()
        src1 = tmp_path/'nuevo-dataset'; src2 = tmp_path/'nuevo-catalogo'
        nuevo = b'nuevo dataset sintetico' * 3000
        src1.write_bytes(nuevo); src2.write_bytes(b'nuevo catalogo')
        lease_a.custodia.custodiar_conjunto([(a.archivo(DATASET), src1), (a.archivo(CATALOGO), src2)])
        diario = ec.ruta_diario(a.id, lease_a.epoca)
        lease_a.custodia.detener(); lease_a._soltar_turno()
        cloud.avanzar(11)
        with b.lease() as lease_b:
            assert lease_b.adquirir(), lease_b.motivo
            version = cloud.marca['version']; marca_antes = dict(cloud._vigentes())
            original_crudo = ec.ClienteEstado._crudo
            real_crudo = _CRUDO_REAL
            leidos = []
            def cortar(c, h, **kw):
                if kw.get('method') == 'GET': leidos.append(h)
                if kw.get('method') == 'GET' and h == sha(nuevo):
                    return real_crudo(c, h, method='GET')
                return original_crudo(c, h, **kw)
            with servidor_corte(nuevo, modo=modo) as servidor, patch.object(ec.ClienteEstado, '_crudo', cortar):
                with pytest.raises(excepcion): lease_b.custodia.recuperar_turno(lease_b, diario, aplicar=True)
                assert servidor.rutas == ['/api/motor/estado/objetos/' + sha(nuevo)]
                assert leidos.index(sha(src2.read_bytes())) < leidos.index(sha(nuevo))
            assert b.leer(DATASET) == 'v1' and b.leer(CATALOGO) == 'c1'
            assert cloud.marca['version'] == version and cloud._vigentes() == marca_antes
            assert cloud._vigentes()[diario][0] is not None
            resultado = lease_b.custodia.recuperar_turno(lease_b, diario, aplicar=True)
            assert resultado['estado'] == 'RECUPERADO'
            assert b.archivo(DATASET).read_bytes() == nuevo and b.leer(CATALOGO) == 'nuevo catalogo'
            assert cloud._vigentes()[diario][0] is None
            assert lease_b.custodia.recuperar_turno(lease_b, diario, aplicar=True)['estado'] == 'YA_CERRADO'


_CRUDO_REAL = ec.ClienteEstado._crudo


@pytest.mark.parametrize('descarga,esperado,excepcion', [('incompleteread', 'catalogo nuevo', http.client.IncompleteRead), ('sin_longitud', 'c', OSError)])
def test_caracterizacion_corte_durante_reversion_de_relevo(tmp_path, descarga, esperado, excepcion):
    cloud = CloudFalsa(); a = Equipo(tmp_path, 'a', cloud); b = Equipo(tmp_path, 'b', cloud)
    with patch('atlas_core.escritor_operativo._json', side_effect=cloud.json), \
         patch.object(ec.ClienteEstado, '_crudo', lambda c, h, **kw: cloud.crudo(c, h, **kw)):
        with a.lease() as semilla:
            assert semilla.adquirir(); a.escribir(DATASET, 'v1'); a.escribir(CATALOGO, 'c1')
        b.escribir(DATASET, 'v1'); b.escribir(CATALOGO, 'c1'); cloud.avanzar(3)
        lease_a = a.lease(); assert lease_a.adquirir()
        src1 = tmp_path/'n1'; src2 = tmp_path/'n2'
        src1.write_bytes(b'dataset nuevo'); src2.write_bytes(b'catalogo nuevo')
        lease_a.custodia.custodiar_conjunto([(a.archivo(DATASET), src1), (a.archivo(CATALOGO), src2)])
        diario = ec.ruta_diario(a.id, lease_a.epoca)
        lease_a.custodia.detener(); lease_a._soltar_turno(); cloud.avanzar(11)
        with b.lease() as lease_b:
            assert lease_b.adquirir()
            version = cloud.marca['version']; marca = dict(cloud._vigentes())
            escribir = lease_b.custodia._escribir_desde_nube
            def fallo_escritura(rel, datos):
                if rel == DATASET: raise OSError('fallo sintetico de escritura')
                return escribir(rel, datos)
            crudo = ec.ClienteEstado._crudo
            def fallo_reversion(c, h, **kw):
                if kw.get('method') == 'GET' and h == sha(b'c1'):
                    if descarga == 'incompleteread': raise http.client.IncompleteRead(b'c', 1)
                    return b'c'
                return crudo(c, h, **kw)
            with patch.object(lease_b.custodia, '_escribir_desde_nube', fallo_escritura), \
                 patch.object(ec.ClienteEstado, '_crudo', fallo_reversion):
                with pytest.raises(excepcion):
                    lease_b.custodia.recuperar_turno(lease_b, diario, aplicar=True)
            assert cloud.marca['version'] > version
            assert ec.operacionales({r: h for r, (h, _) in cloud._vigentes().items()}) == ec.operacionales({r: h for r, (h, _) in marca.items()})
            assert cloud._vigentes()[diario][0] is not None
            assert b.leer(DATASET) == 'v1'
            assert b.leer(CATALOGO) == esperado
        assert cloud._vigentes()[DATASET][0] == sha(b'v1')
        assert cloud._vigentes()[CATALOGO][0] == sha(esperado.encode())
        assert cloud._vigentes()[diario][0] is not None
        cloud.avanzar(3)
        with b.lease() as reintento:
            assert reintento.adquirir()
            previa = reintento.custodia.recuperar_turno(reintento, diario)
            if descarga == 'incompleteread':
                assert previa['estado'] == 'RECUPERABLE'
            else:
                assert previa['estado'] == 'BLOQUEADO'
                assert any(x['codigo'] == 'VERSION_POSTERIOR' for x in previa['bloqueos'])
