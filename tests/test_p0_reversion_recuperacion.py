"""Regresion P0: fallo de reversion de una recuperacion remota."""
import http.client
import json
from unittest.mock import patch

import pytest
from atlas_core import estado_confirmado as ec
from tests.test_estado_confirmado import CloudFalsa, Equipo, DATASET, CATALOGO, sha


@pytest.mark.parametrize('descarga,excepcion', [('incompleteread', http.client.IncompleteRead), ('sin_longitud', ec.EstadoNoVerificado)])
def test_reversion_incompleta_no_confirma_y_reintenta_seguro(tmp_path, descarga, excepcion):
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
            assert b.leer(CATALOGO) == 'catalogo nuevo'
            with pytest.raises(ec.EstadoNoVerificado): lease_b.custodia.confirmar(lease_b)
            with pytest.raises(ec.EstadoNoVerificado): b.escribir(CATALOGO, 'no permitido')
            pendiente = json.loads((b.local / 'pendiente.json').read_text(encoding='utf-8'))
            assert set(pendiente['recuperacion']) == {DATASET, CATALOGO}
            assert diario in pendiente['cierra']
            propio = ec.ruta_diario(b.id, lease_b.epoca)
            huella = cloud._vigentes()[propio][0]
            evidencia = ec.interpretar_diario(propio, cloud.objetos[huella], huella)
            assert evidencia['recuperacion'] == {DATASET: sha(b'dataset nuevo'), CATALOGO: sha(b'catalogo nuevo')}
            assert diario in evidencia['cierra']
        assert cloud._vigentes()[DATASET][0] == sha(b'v1')
        assert cloud._vigentes()[CATALOGO][0] == sha(b'c1')
        assert cloud._vigentes()[diario][0] is not None
        cloud.avanzar(3)
        with b.lease() as reintento:
            assert reintento.adquirir()
            previa = reintento.custodia.recuperar_turno(reintento, diario)
            assert previa['estado'] == 'RECUPERABLE'
            assert reintento.custodia.recuperar_turno(reintento, diario, aplicar=True)['estado'] == 'RECUPERADO'
            assert b.leer(DATASET) == 'dataset nuevo' and b.leer(CATALOGO) == 'catalogo nuevo'
            assert cloud._vigentes()[diario][0] is None


def test_reversion_incompleta_no_sobrescribe_version_posterior(tmp_path):
    cloud = CloudFalsa(); a = Equipo(tmp_path, 'a', cloud); b = Equipo(tmp_path, 'b', cloud); c = Equipo(tmp_path, 'c', cloud)
    with patch('atlas_core.escritor_operativo._json', side_effect=cloud.json), \
         patch.object(ec.ClienteEstado, '_crudo', lambda cliente, h, **kw: cloud.crudo(cliente, h, **kw)):
        with a.lease() as semilla:
            assert semilla.adquirir(); a.escribir(DATASET, 'v1'); a.escribir(CATALOGO, 'c1')
        for equipo in (b, c): equipo.escribir(DATASET, 'v1'); equipo.escribir(CATALOGO, 'c1')
        cloud.avanzar(3); lease_a = a.lease(); assert lease_a.adquirir()
        src1 = tmp_path/'n1'; src2 = tmp_path/'n2'
        src1.write_bytes(b'dataset nuevo'); src2.write_bytes(b'catalogo nuevo')
        lease_a.custodia.custodiar_conjunto([(a.archivo(DATASET), src1), (a.archivo(CATALOGO), src2)])
        diario = ec.ruta_diario(a.id, lease_a.epoca)
        lease_a.custodia.detener(); lease_a._soltar_turno(); cloud.avanzar(11)
        with b.lease() as lease_b:
            assert lease_b.adquirir()
            escribir = lease_b.custodia._escribir_desde_nube; crudo = ec.ClienteEstado._crudo
            def fallo_escritura(rel, datos):
                if rel == DATASET: raise OSError('fallo sintetico de escritura')
                return escribir(rel, datos)
            def fallo_reversion(cliente, huella, **kw):
                if kw.get('method') == 'GET' and huella == sha(b'c1'):
                    raise http.client.IncompleteRead(b'c', 1)
                return crudo(cliente, huella, **kw)
            with patch.object(lease_b.custodia, '_escribir_desde_nube', fallo_escritura), \
                 patch.object(ec.ClienteEstado, '_crudo', fallo_reversion):
                with pytest.raises(http.client.IncompleteRead):
                    lease_b.custodia.recuperar_turno(lease_b, diario, aplicar=True)
        cloud.avanzar(11)
        with c.lease() as lease_c:
            assert lease_c.adquirir(); c.escribir(CATALOGO, 'posterior legitimo')
        assert cloud._vigentes()[CATALOGO][0] == sha(b'posterior legitimo')
        cloud.avanzar(11)
        with b.lease() as lease_b:
            assert lease_b.adquirir(), lease_b.motivo
            assert b.leer(CATALOGO) == 'posterior legitimo'
            previa = lease_b.custodia.recuperar_turno(lease_b, diario)
            assert previa['estado'] == 'BLOQUEADO'
            assert any(x['codigo'] == 'VERSION_POSTERIOR' for x in previa['bloqueos'])
        assert cloud._vigentes()[CATALOGO][0] == sha(b'posterior legitimo')
        assert cloud._vigentes()[diario][0] is not None


def test_no_confirma_mientras_recuperacion_esta_a_mitad(tmp_path):
    cloud = CloudFalsa(); a = Equipo(tmp_path, 'a', cloud); b = Equipo(tmp_path, 'b', cloud)
    with patch('atlas_core.escritor_operativo._json', side_effect=cloud.json), \
         patch.object(ec.ClienteEstado, '_crudo', lambda cliente, h, **kw: cloud.crudo(cliente, h, **kw)):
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
            assert lease_b.adquirir(); escribir = lease_b.custodia._escribir_desde_nube
            comprobaciones = []
            def confirmar_entre_archivos(rel, datos):
                escribir(rel, datos)
                if rel == CATALOGO:
                    with pytest.raises(ec.EstadoNoVerificado): lease_b.custodia.confirmar(lease_b)
                    assert cloud._vigentes()[CATALOGO][0] == sha(b'c1')
                    assert cloud._vigentes()[DATASET][0] == sha(b'v1')
                    comprobaciones.append(True)
            with patch.object(lease_b.custodia, '_escribir_desde_nube', confirmar_entre_archivos):
                assert lease_b.custodia.recuperar_turno(lease_b, diario, aplicar=True)['estado'] == 'RECUPERADO'
            assert comprobaciones == [True]
            assert b.leer(DATASET) == 'dataset nuevo' and b.leer(CATALOGO) == 'catalogo nuevo'


def test_cierre_concurrente_espera_y_no_confirma_reversion_fallida(tmp_path):
    import threading
    cloud = CloudFalsa(); a = Equipo(tmp_path, 'a', cloud); b = Equipo(tmp_path, 'b', cloud)
    with patch('atlas_core.escritor_operativo._json', side_effect=cloud.json), \
         patch.object(ec.ClienteEstado, '_crudo', lambda cliente, h, **kw: cloud.crudo(cliente, h, **kw)):
        with a.lease() as semilla:
            assert semilla.adquirir(); a.escribir(DATASET, 'v1'); a.escribir(CATALOGO, 'c1')
        b.escribir(DATASET, 'v1'); b.escribir(CATALOGO, 'c1'); cloud.avanzar(3)
        lease_a = a.lease(); assert lease_a.adquirir()
        src1 = tmp_path/'n1'; src2 = tmp_path/'n2'; src1.write_bytes(b'dataset nuevo'); src2.write_bytes(b'catalogo nuevo')
        lease_a.custodia.custodiar_conjunto([(a.archivo(DATASET), src1), (a.archivo(CATALOGO), src2)])
        diario = ec.ruta_diario(a.id, lease_a.epoca)
        lease_a.custodia.detener(); lease_a._soltar_turno(); cloud.avanzar(11)
        with b.lease() as lease_b:
            assert lease_b.adquirir(); escribir = lease_b.custodia._escribir_desde_nube; crudo = ec.ClienteEstado._crudo
            a_mitad = threading.Event(); continuar = threading.Event(); iniciado = threading.Event(); terminado = threading.Event(); errores = []
            def escribir_con_pausa(rel, datos):
                if rel == DATASET: raise OSError('fallo sintetico')
                escribir(rel, datos); a_mitad.set()
                if not continuar.wait(10): raise TimeoutError('espera de prueba')
            def cortar_respaldo(cliente, huella, **kw):
                if kw.get('method') == 'GET' and huella == sha(b'c1'): raise http.client.IncompleteRead(b'c', 1)
                return crudo(cliente, huella, **kw)
            def recuperar():
                try: lease_b.custodia.recuperar_turno(lease_b, diario, aplicar=True)
                except BaseException as error: errores.append(('recuperar', type(error)))
            def confirmar():
                iniciado.set()
                try: lease_b.custodia.confirmar(lease_b)
                except BaseException as error: errores.append(('confirmar', type(error)))
                finally: terminado.set()
            with patch.object(lease_b.custodia, '_escribir_desde_nube', escribir_con_pausa), \
                 patch.object(ec.ClienteEstado, '_crudo', cortar_respaldo):
                t1 = threading.Thread(target=recuperar); t1.start()
                assert a_mitad.wait(10)
                t2 = threading.Thread(target=confirmar); t2.start()
                assert iniciado.wait(10)
                try: assert not terminado.wait(0.2)
                finally: continuar.set()
                t1.join(10); t2.join(10)
                assert not t1.is_alive() and not t2.is_alive()
                assert ('recuperar', http.client.IncompleteRead) in errores
                assert ('confirmar', ec.EstadoNoVerificado) in errores
        assert cloud._vigentes()[CATALOGO][0] == sha(b'c1')
        assert cloud._vigentes()[DATASET][0] == sha(b'v1')
        assert cloud._vigentes()[diario][0] is not None


@pytest.mark.parametrize('caida', [False, True])
def test_otro_equipo_recupera_tras_reversion_incompleta(tmp_path, caida):
    cloud = CloudFalsa(); a = Equipo(tmp_path, 'a', cloud); b = Equipo(tmp_path, 'b', cloud); c = Equipo(tmp_path, 'c', cloud)
    with patch('atlas_core.escritor_operativo._json', side_effect=cloud.json), \
         patch.object(ec.ClienteEstado, '_crudo', lambda cliente, h, **kw: cloud.crudo(cliente, h, **kw)):
        with a.lease() as semilla:
            assert semilla.adquirir(); a.escribir(DATASET, 'v1'); a.escribir(CATALOGO, 'c1')
        for equipo in (b, c): equipo.escribir(DATASET, 'v1'); equipo.escribir(CATALOGO, 'c1')
        cloud.avanzar(3); lease_a = a.lease(); assert lease_a.adquirir()
        src1 = tmp_path/'n1'; src2 = tmp_path/'n2'; src1.write_bytes(b'dataset nuevo'); src2.write_bytes(b'catalogo nuevo')
        lease_a.custodia.custodiar_conjunto([(a.archivo(DATASET), src1), (a.archivo(CATALOGO), src2)])
        diario = ec.ruta_diario(a.id, lease_a.epoca)
        lease_a.custodia.detener(); lease_a._soltar_turno(); cloud.avanzar(11)
        with b.lease() as lease_b:
            assert lease_b.adquirir(); escribir = lease_b.custodia._escribir_desde_nube; crudo = ec.ClienteEstado._crudo
            def fallo_escritura(rel, datos):
                if rel == DATASET: raise OSError('fallo sintetico')
                return escribir(rel, datos)
            def fallo_respaldo(cliente, huella, **kw):
                if kw.get('method') == 'GET' and huella == sha(b'c1'): raise http.client.IncompleteRead(b'c', 1)
                return crudo(cliente, huella, **kw)
            with patch.object(lease_b.custodia, '_escribir_desde_nube', fallo_escritura), \
                 patch.object(ec.ClienteEstado, '_crudo', fallo_respaldo):
                with pytest.raises(http.client.IncompleteRead): lease_b.custodia.recuperar_turno(lease_b, diario, aplicar=True)
            if caida:
                lease_b.custodia.detener(); lease_b._soltar_turno(); lease_b.lease_token = ''
        cloud.avanzar(11)
        with c.lease() as lease_c:
            assert lease_c.adquirir(), lease_c.motivo
            assert lease_c.custodia.recuperar_turno(lease_c, diario, aplicar=True)['estado'] == 'RECUPERADO'
            assert c.leer(DATASET) == 'dataset nuevo' and c.leer(CATALOGO) == 'catalogo nuevo'
        assert cloud._vigentes()[diario][0] is None
