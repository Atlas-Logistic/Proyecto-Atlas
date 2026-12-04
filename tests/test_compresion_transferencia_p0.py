import gzip
import hashlib
import urllib.error

import pytest
from atlas_core.estado_confirmado import ClienteEstado


def test_subida_comprimida_y_retorno_a_worker_antiguo():
    datos = b'dataset, acciones, ledger\n' * 1000
    huella = hashlib.sha256(datos).hexdigest()
    cliente = ClienteEstado('https://local', 'token', 1)
    llamadas = []
    def crudo(sha, **kw):
        llamadas.append(kw)
        assert sha == huella
        if kw.get('comprimido'):
            assert gzip.decompress(kw['data']) == datos
            raise urllib.error.HTTPError('https://local', 404, 'no existe', {}, None)
        assert kw['data'] == datos
    cliente._crudo = crudo
    cliente.subir(huella, datos, 'lease')
    assert [bool(x.get('comprimido')) for x in llamadas] == [True, False]


def test_no_oculta_fallo_de_integridad_ni_lease():
    cliente = ClienteEstado('https://local', 'token', 1)
    llamadas = []
    def crudo(sha, **kw):
        llamadas.append(kw)
        raise urllib.error.HTTPError('https://local', 409, 'lease', {}, None)
    cliente._crudo = crudo
    with pytest.raises(urllib.error.HTTPError):
        cliente.subir('a' * 64, b'x' * 500, 'lease')
    assert len(llamadas) == 1


def test_no_crece_transferencia_incompresible():
    cliente = ClienteEstado('https://local', 'token', 1)
    llamadas = []
    cliente._crudo = lambda sha, **kw: llamadas.append(kw)
    cliente.subir('a' * 64, b'x', 'lease')
    assert llamadas[0]['data'] == b'x' and not llamadas[0].get('comprimido')
