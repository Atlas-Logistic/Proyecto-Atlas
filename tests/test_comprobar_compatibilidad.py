from unittest.mock import patch
from actualizar_atlas import comprobar_compatibilidad
from atlas_core import actualizacion_atlas as aa

class Cliente:
    def __init__(self, minimo=3, descriptor=None):
        self.minimo, self.descriptor = minimo, descriptor
    def manifiesto(self):
        return {'protocolo_minimo': self.minimo, 'archivos': []}
    def descargar(self, sha):
        raise AssertionError('sin descriptor')

def test_protocolo_cloud_y_nivel_obligatorio():
    cliente = Cliente()
    with patch('atlas_core.estado_confirmado.PROTOCOLO', 2):
        assert comprobar_compatibilidad(cliente)['estado'] == 'INCOMPATIBLE'
    assert comprobar_compatibilidad(cliente)['estado'] == 'COMPATIBLE'
    with patch.object(aa, 'leer_descriptor', return_value={'nivel_custodia_minimo': 2}):
        assert comprobar_compatibilidad(cliente)['estado'] == 'INCOMPATIBLE'

def test_marca_invalida_no_se_declara_compatible():
    assert comprobar_compatibilidad(Cliente(None))['estado'] == 'SIN_VERIFICAR'
