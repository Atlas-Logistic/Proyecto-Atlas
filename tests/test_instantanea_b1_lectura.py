"""P0 07/12: consulta B1 sobre el último estado confirmado, sin turno ni red."""
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

import b1_consulta_cli
from atlas_core.estado_confirmado import EstadoNoVerificado
from atlas_core.instantanea_b1 import (InstantaneaIncompleta, SinCustodiaLocal, carpeta_instantaneas,
                                       preparar_lectura_confirmada)

DATASET = 'operacion/actual/analisis_completo_guias.csv'
ESTADO = 'operacion/actual/estado_operacion.json'
REPORTE = 'reportes/vigentes/r1'
CABECERA = 'archivo;estado_procesamiento;numero_guia;numero_transporte;chofer;peso_kg\n'


def sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


class Mundo:
    """Raíz publicada D, marca local de la custodia y carpeta local aislada."""

    def __init__(self, tmp_path: Path, monkeypatch):
        self.local = tmp_path / 'local'
        monkeypatch.setenv('LOCALAPPDATA', str(self.local))
        for clave in list(os.environ):
            if 'TOKEN' in clave or clave.startswith('ATLAS_CLOUD'):
                monkeypatch.delenv(clave)
        self.D = tmp_path / 'Drive' / 'Atlas'
        self.version = 0
        self.manifiesto: dict[str, str] = {}
        self.escribir(DATASET, CABECERA + 'g1.jpg;OK;500001;0000500001;ANA;28000\n')
        self.escribir('operacion/actual/decisiones_pendientes.json', b'{"decisiones": []}')
        self.escribir('catalogos_privados/choferes.json', b'{}')
        self.escribir('operacion/mobile/envios/e1/envio.json', b'{}')  # fuera de lo que lee B1
        self.reporte(REPORTE, 1)
        self.confirmar()

    def escribir(self, rel: str, datos) -> None:
        datos = datos.encode('utf-8') if isinstance(datos, str) else datos
        ruta = self.D.joinpath(*rel.split('/'))
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(datos)

    def leer(self, rel: str) -> bytes:
        return self.D.joinpath(*rel.split('/')).read_bytes()

    def reporte(self, carpeta: str, viajes: int, *, dataset: bytes | None = None, filas: int | None = None) -> None:
        dataset = dataset if dataset is not None else self.leer(DATASET)
        csv = 'viaje_id;numero_transporte\n' + ''.join(f'v{i};0000{500000 + i}\n' for i in range(filas if filas is not None else viajes))
        self.escribir(f'{carpeta}/viajes.csv', csv)
        self.escribir(f'{carpeta}/manifest_reporte_viajes.json', json.dumps({
            'origen': {'sha256': sha(dataset)}, 'totales': {'viajes': viajes}, 'salidas': ['viajes.csv']}))
        self.escribir(ESTADO, json.dumps({'schema_version': 1, 'reporte_vigente': carpeta,
                                          'dataset_sha256': sha(dataset)}))

    def confirmar(self) -> int:
        """Lo que hace la custodia al confirmar en Cloud: marca local de la versión."""
        self.version += 1
        self.manifiesto = {}
        for ruta in self.D.rglob('*'):
            rel = ruta.relative_to(self.D).as_posix()
            if ruta.is_file() and not rel.startswith('reportes/'):
                self.manifiesto[rel] = sha(ruta.read_bytes())
        carpeta = self.local / 'Atlas' / 'cache' / 'estado_confirmado'
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / 'manifiesto.json').write_text(json.dumps({'version': self.version, 'archivos': self.manifiesto}))
        return self.version

    def preparar(self):
        return preparar_lectura_confirmada(self.D)


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    return Mundo(tmp_path, monkeypatch)


def test_copia_verificada_de_lo_que_lee_b1_y_reutilizada(mundo):
    primera = mundo.preparar()
    assert primera['version'] == 1 and primera['vigente'] and not primera['reutilizada']
    raiz = primera['raiz']
    assert (raiz / DATASET).read_bytes() == mundo.leer(DATASET)
    assert (raiz / REPORTE / 'viajes.csv').read_bytes() == mundo.leer(f'{REPORTE}/viajes.csv')
    assert not (raiz / 'operacion' / 'mobile').exists()  # sólo lo que lee una consulta
    assert raiz.is_relative_to(carpeta_instantaneas(mundo.D))
    segunda = mundo.preparar()
    assert segunda['reutilizada'] and segunda['raiz'] == raiz


def test_no_entrega_cambios_no_confirmados(mundo):
    mundo.preparar()
    # PULL publicando: la raíz publicada tiene algo que la marca aún no confirma.
    mundo.escribir(DATASET, mundo.leer(DATASET) + b'g2.jpg;OK;500002;0000500002;ANA;1\n')
    lectura = mundo.preparar()
    assert lectura['version'] == 1
    assert b'500002' not in (lectura['raiz'] / DATASET).read_bytes()


def test_version_nueva_a_medio_publicar_entrega_la_anterior_completa(mundo):
    mundo.preparar()
    nuevo = mundo.leer(DATASET) + b'g2.jpg;OK;500002;0000500002;ANA;1\n'
    mundo.escribir(DATASET, nuevo)
    mundo.reporte('reportes/vigentes/r2', 2)
    mundo.confirmar()  # v2 confirmada en Cloud ...
    mundo.escribir(DATASET, nuevo[:-10])  # ... pero el dataset aún llega a medias a la publicada
    lectura = mundo.preparar()
    assert lectura['version'] == 1 and lectura['version_confirmada'] == 2 and not lectura['vigente']
    mundo.escribir(DATASET, nuevo)  # publicación completa
    lectura = mundo.preparar()
    assert lectura['version'] == 2 and lectura['vigente'] and lectura['reporte'] == 'reportes/vigentes/r2'
    assert b'500002' in (lectura['raiz'] / DATASET).read_bytes()


def test_sin_estado_verificable_falla_cerrado(mundo):
    mundo.escribir(DATASET, b'otra cosa')
    with pytest.raises(InstantaneaIncompleta):
        mundo.preparar()


def test_reporte_de_otro_dataset_no_entra(mundo):
    mundo.reporte(REPORTE, 1, dataset=b'dataset anterior')
    mundo.escribir(ESTADO, json.dumps({'schema_version': 1, 'reporte_vigente': REPORTE,
                                       'dataset_sha256': sha(mundo.leer(DATASET))}))
    mundo.confirmar()
    with pytest.raises(InstantaneaIncompleta):
        mundo.preparar()


def test_estado_sin_huella_del_dataset_omite_el_reporte(mundo):
    mundo.escribir(ESTADO, json.dumps({'schema_version': 1, 'reporte_vigente': REPORTE}))
    mundo.confirmar()
    lectura = mundo.preparar()
    assert lectura['reporte'] is None and not (lectura['raiz'] / REPORTE).exists()


def test_reporte_truncado_no_entra(mundo):
    mundo.reporte(REPORTE, 3, filas=2)
    mundo.confirmar()
    with pytest.raises(InstantaneaIncompleta, match='incompleto'):
        mundo.preparar()


def test_instantanea_alterada_se_reconstruye(mundo):
    raiz = mundo.preparar()['raiz']
    (raiz / DATASET).write_bytes(b'alterado')
    lectura = mundo.preparar()
    assert not lectura['reutilizada'] and lectura['version'] == 1
    assert (lectura['raiz'] / DATASET).read_bytes() == mundo.leer(DATASET)


def test_marca_de_otra_empresa_falla_cerrado(mundo):
    mundo.escribir('catalogos_privados/empresa_identidad.json', json.dumps({'empresa_id': 'andes'}))
    mundo.confirmar()  # MBT con marca de otra empresa en su custodia
    with pytest.raises(EstadoNoVerificado, match='empresa'):
        mundo.preparar()


def test_sin_marca_local(mundo):
    (mundo.local / 'Atlas' / 'cache' / 'estado_confirmado' / 'manifiesto.json').unlink()
    with pytest.raises(SinCustodiaLocal):
        mundo.preparar()


def test_solo_escribe_en_su_carpeta(mundo):
    escrituras = []
    base = os.path.normcase(str(carpeta_instantaneas(mundo.D)))

    def gancho(evento, args):
        if evento in ('os.mkdir', 'os.rename', 'os.remove', 'os.rmdir') or (
                evento == 'open' and isinstance(args[0], (str, os.PathLike)) and args[1] and any(c in args[1] for c in 'wax+')):
            escrituras.append(os.path.normcase(os.path.abspath(os.fsdecode(args[0]))))
    sys.addaudithook(gancho)
    escrituras.clear()
    mundo.preparar()
    mundo.preparar()
    ajenas = [r for r in list(escrituras) if r != base and not r.startswith(base + os.sep)]
    escrituras.clear()
    assert not ajenas


def _sin_lectura(respuesta: dict) -> dict:
    return {k: v for k, v in respuesta.items() if k != 'lectura'}


@pytest.mark.parametrize('texto', ['Datos de la guía 500001', 'Muéstrame los choferes activos',
                                   'Cuántas revisiones pendientes hay', 'aprobaciones pendientes'])
def test_cli_responde_igual_que_la_raiz_confirmada(mundo, texto):
    directa = b1_consulta_cli.consultar(str(mundo.D), texto)
    confirmada = b1_consulta_cli.consultar(str(mundo.D), texto, lectura_confirmada=True)
    assert confirmada['lectura']['origen'] == 'CONFIRMADA' and confirmada['lectura']['version'] == 1
    assert _sin_lectura(confirmada) == directa


def test_cli_no_muestra_lo_no_confirmado(mundo):
    b1_consulta_cli.consultar(str(mundo.D), 'Muéstrame los choferes activos', lectura_confirmada=True)
    mundo.escribir(DATASET, mundo.leer(DATASET) + b'g2.jpg;OK;500002;0000500002;ANA;1\n')
    directa = b1_consulta_cli.consultar(str(mundo.D), 'Datos de la guía 500002')
    confirmada = b1_consulta_cli.consultar(str(mundo.D), 'Datos de la guía 500002', lectura_confirmada=True)
    assert '500002' in json.dumps(directa) and directa.get('estado') == 'FICHA'
    assert confirmada['lectura']['version'] == 1 and confirmada.get('estado') != 'FICHA'


def test_cli_sin_instantanea_previa_y_publicacion_a_medias_falla_cerrado(mundo):
    mundo.escribir(DATASET, mundo.leer(DATASET) + b'g2.jpg;OK;500002;0000500002;ANA;1\n')
    confirmada = b1_consulta_cli.consultar(str(mundo.D), 'Datos de la guía 500002', lectura_confirmada=True)
    assert confirmada['codigo'] == 'ESTADO_NO_VERIFICADO' and '500002' not in json.dumps(confirmada)


def test_cli_sin_marca_en_raiz_aislada_falla_cerrado(mundo, monkeypatch):
    (mundo.local / 'Atlas' / 'cache' / 'estado_confirmado' / 'manifiesto.json').unlink()
    monkeypatch.setattr(b1_consulta_cli, '_configuracion_publicacion',
                        lambda: {'raiz_trabajo': 'C:/x', 'raiz_publicada': str(mundo.D)})
    respuesta = b1_consulta_cli.consultar(str(mundo.D), 'Muéstrame los choferes activos', lectura_confirmada=True)
    assert respuesta['codigo'] == 'ESTADO_NO_VERIFICADO'


def test_cli_sin_custodia_lee_como_antes(mundo, monkeypatch):
    (mundo.local / 'Atlas' / 'cache' / 'estado_confirmado' / 'manifiesto.json').unlink()
    monkeypatch.setattr(b1_consulta_cli, '_configuracion_publicacion', lambda: {})
    respuesta = b1_consulta_cli.consultar(str(mundo.D), 'Muéstrame los choferes activos', lectura_confirmada=True)
    assert respuesta['lectura'] == {'origen': 'DIRECTA', 'motivo': 'SIN_CUSTODIA'}


def test_cli_descarta_respuesta_que_lee_la_raiz_viva(mundo, monkeypatch):
    from atlas_core import b1_operador
    original = b1_operador.OperadorB1.consultar

    def consultar(self, texto, **k):
        try:
            (mundo.D / DATASET).read_bytes()  # un módulo que ignora la raíz recibida
        except PermissionError:
            pass
        return original(self, texto, **k)
    monkeypatch.setattr(b1_operador.OperadorB1, 'consultar', consultar)
    respuesta = b1_consulta_cli.consultar(str(mundo.D), 'Muéstrame los choferes activos', lectura_confirmada=True)
    assert respuesta['codigo'] == 'ESTADO_NO_VERIFICADO'
    assert respuesta['lectura']['motivo'] == 'LECTURA_FUERA_DE_INSTANTANEA'
