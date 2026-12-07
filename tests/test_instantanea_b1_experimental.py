import hashlib

import pytest

from atlas_core.estado_confirmado import EstadoNoVerificado
from atlas_core.instantanea_b1 import construir


def sha(datos):
    return hashlib.sha256(datos).hexdigest()


class Cliente:
    def __init__(self):
        self.datos = b'confirmado'
        self.archivos = [['operacion/actual/dataset.csv', sha(self.datos), 1]]
        self.version = 1
        self.descargas = 0

    def manifiesto(self):
        return {'version': self.version, 'archivos': self.archivos}

    def descargar(self, huella):
        self.descargas += 1
        return self.datos


def test_no_lee_cambios_no_confirmados(tmp_path):
    cliente = Cliente()
    origen = tmp_path/'origen'
    local = origen/'operacion/actual/dataset.csv'
    local.parent.mkdir(parents=True)
    local.write_bytes(b'en curso')
    resultado = construir(cliente, origen, tmp_path/'copia')
    assert resultado == {'version': 1, 'archivos': 1}
    assert (tmp_path/'copia/operacion/actual/dataset.csv').read_bytes() == b'confirmado'
    assert cliente.descargas == 1


def test_no_acepta_descarga_corrupta(tmp_path):
    cliente = Cliente()
    cliente.datos = b'corrupto'
    with pytest.raises(EstadoNoVerificado):
        construir(cliente, tmp_path/'origen', tmp_path/'copia')


def test_no_entrega_marca_que_cambia(tmp_path):
    cliente = Cliente()
    original = cliente.manifiesto
    llamadas = 0
    def cambia():
        nonlocal llamadas
        llamadas += 1
        if llamadas == 2:
            cliente.version = 2
        return original()
    cliente.manifiesto = cambia
    with pytest.raises(EstadoNoVerificado):
        construir(cliente, tmp_path/'origen', tmp_path/'copia')


@pytest.mark.parametrize('ruta', ['../ajena', 'C:/ajena', 'a\\b', 'a/../b', 'a./b'])
def test_rechaza_rutas_inseguras(tmp_path, ruta):
    cliente = Cliente()
    cliente.archivos = [[ruta, sha(cliente.datos), 1]]
    with pytest.raises(EstadoNoVerificado):
        construir(cliente, tmp_path/'origen', tmp_path/'copia')


def test_rechaza_destino_dentro_de_origen(tmp_path):
    with pytest.raises(EstadoNoVerificado):
        construir(Cliente(), tmp_path/'origen', tmp_path/'origen/copia')


def test_rechaza_manifiesto_de_otra_empresa(tmp_path):
    from atlas_core.aislamiento_empresas import ErrorAislamiento
    cliente = Cliente()
    cliente.archivos.append(['catalogos_privados/empresa_identidad.json', sha(b'otra'), 1])
    with pytest.raises(ErrorAislamiento):
        construir(cliente, tmp_path/'mbt', tmp_path/'copia', verificar_empresa=True)
    assert not (tmp_path/'copia').exists()
