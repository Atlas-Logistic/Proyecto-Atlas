import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from atlas_core import cierre_diario_superado as cierre, estado_confirmado as ec
from tests.test_estado_confirmado import CloudFalsa, Equipo

class Cierre(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cloud = CloudFalsa()
        self.eq = Equipo(self.root, 'a', self.cloud)
        self.patches = [patch('atlas_core.escritor_operativo._json', side_effect=self.cloud.json),
                        patch.object(ec.ClienteEstado, '_crudo', lambda c, h, **kw: self.cloud.crudo(c, h, **kw))]
        for p in self.patches: p.start()
        self.client = ec.ClienteEstado('https://cloud.test', 't', 5)
        self.rel = ec.ruta_diario('pc-caido', 9145)
        old, current, evidence = [hashlib.sha256(x).hexdigest() for x in (b'old', b'current', b'evidence')]
        self.cloud.objetos.update({old: b'old', current: b'current', evidence: b'evidence'})
        diario = {'tipo': ec.TIPO_DIARIO, 'formato': 2, 'empresa_id': 'mbt', 'escritor_id': 'pc-caido', 'epoca': 9145,
                  'lease_sha256': '0'*64, 'version_base': 1, 'raiz': 'aislada', 'abierto_en': '', 'actualizado_en': '',
                  'rutas': ['operacion/actual/x'], 'huellas_base': {'operacion/actual/x': old},
                  'contenido': {'operacion/actual/x': evidence}, 'pendientes': [], 'cierra': [], 'recuperacion': {}}
        self.diario = ec.serializar_diario(diario)
        self.sha = hashlib.sha256(self.diario).hexdigest()
        self.cloud.objetos[self.sha] = self.diario
        self.cloud.marca['version'] = 2
        self.cloud.archivos = [(self.rel, 1, self.sha), ('operacion/actual/x', 2, current)]
        self.current = current
    def tearDown(self):
        for p in self.patches: p.stop()
        self.tmp.cleanup()
    def test_previa_autorizacion_y_cierre_atomico(self):
        previa = cierre.previsualizar(self.client, self.rel, 'mbt')
        lease = self.eq.lease(protocolo2=False)
        lease.custodia = cierre._CustodiaSinAlineacion(self.eq.raiz, self.client)
        with lease:
            self.assertTrue(lease.adquirir())
            with self.assertRaises(ec.EstadoNoVerificado): cierre.cerrar(lease, previa, autorizado_por='', confirmacion='')
            with self.assertRaises(ec.EstadoNoVerificado): cierre.cerrar(lease, previa, autorizado_por='ATLAS_AUTOMATICO', confirmacion='AUTORIZO CIERRE ADMINISTRATIVO')
            self.assertEqual(self.cloud.marca['version'], 2)
            resultado = cierre.cerrar(lease, previa, autorizado_por='JAVIER', confirmacion='AUTORIZO CIERRE ADMINISTRATIVO')
        vigentes = self.cloud._vigentes()
        self.assertIsNone(vigentes[self.rel][0])
        self.assertEqual(vigentes['operacion/actual/x'][0], self.current)
        self.assertEqual(self.client.descargar(vigentes[resultado['diario_preservado']][0]), self.diario)
        self.assertEqual(json.loads(self.client.descargar(vigentes[resultado['auditoria']][0]))['autorizado_por'], 'JAVIER')
        self.assertFalse((self.eq.raiz / 'operacion/actual/x').exists())
    def test_cambio_marca_rechaza_previa(self):
        previa = cierre.previsualizar(self.client, self.rel, 'mbt')
        lease = self.eq.lease(protocolo2=False)
        lease.custodia = cierre._CustodiaSinAlineacion(self.eq.raiz, self.client)
        with lease:
            self.assertTrue(lease.adquirir())
            self.cloud.marca['version'] += 1
            with self.assertRaises(ec.EstadoNoVerificado):
                cierre.cerrar(lease, previa, autorizado_por='JAVIER', confirmacion='AUTORIZO CIERRE ADMINISTRATIVO')
        self.assertEqual(self.cloud._vigentes()[self.rel][0], self.sha)
    def test_empresa_y_evidencia(self):
        with self.assertRaises(ec.EstadoNoVerificado): cierre.previsualizar(self.client, self.rel, 'otra')
        self.cloud.objetos.pop(next(s for s in self.cloud.objetos if self.cloud.objetos[s] == b'evidence'))
        with self.assertRaises(Exception): cierre.previsualizar(self.client, self.rel, 'mbt')
    def test_sin_turno_no_cierra(self):
        previa = cierre.previsualizar(self.client, self.rel, 'mbt')
        lease = self.eq.lease(protocolo2=False)
        lease.custodia = cierre._CustodiaSinAlineacion(self.eq.raiz, self.client)
        with self.assertRaises(ec.EstadoNoVerificado):
            cierre.cerrar(lease, previa, autorizado_por='JAVIER', confirmacion='AUTORIZO CIERRE ADMINISTRATIVO')
        self.assertEqual(self.cloud._vigentes()[self.rel][0], self.sha)
