import hashlib
import pytest
from atlas_core.mobile import RepositorioEnviosMobile, ErrorEnvioMobile
from atlas_core import estado_confirmado as ec, escritor_operativo as eo
from atlas_core.guardia_pull import proteger_escrituras
from test_estado_confirmado import CloudFalsa, Equipo

ID = 'envio-sintetico-123'
FOTO = b'foto sintetica sin credenciales'
META = {'planta_origen_informada': 'AZA_COLINA'}

def recibir(repo, foto=FOTO):
    return repo.recibir(envio_id=ID, imagen=foto, mime='image/jpeg', metadata=META)

def test_residuo_antiguo_y_temporal_ajeno_se_preservan(tmp_path):
    repo = RepositorioEnviosMobile(tmp_path)
    carpeta = repo.raiz / ID
    carpeta.mkdir(parents=True)
    viejo = carpeta / '.original.jpg.tmp'
    activo = carpeta / '.original.otra-operacion.tmp'
    viejo.write_bytes(b'parcial')
    activo.write_bytes(b'operacion activa')
    registro, nuevo = recibir(repo)
    assert nuevo and repo.foto_integra(ID, registro)
    assert viejo.read_bytes() == b'parcial' and activo.read_bytes() == b'operacion activa'
    antes = (carpeta / 'envio.json').read_bytes()
    assert recibir(repo) == (registro, False)
    assert (carpeta / 'envio.json').read_bytes() == antes
    assert len(list(carpeta.glob('original.*'))) == 1

@pytest.mark.parametrize('coincide', [True, False])
def test_original_sin_registro_no_se_sobrescribe(tmp_path, coincide):
    repo = RepositorioEnviosMobile(tmp_path)
    carpeta = repo.raiz / ID
    carpeta.mkdir(parents=True)
    original = carpeta / 'original.jpg'
    original.write_bytes(FOTO if coincide else b'otro documento')
    if coincide:
        registro, nuevo = recibir(repo)
        assert nuevo and repo.foto_integra(ID, registro)
    else:
        with pytest.raises(ErrorEnvioMobile, match='no coincide'):
            recibir(repo)
        assert not (carpeta / 'envio.json').exists()
    assert original.read_bytes() == (FOTO if coincide else b'otro documento')

def test_fallo_cloud_al_publicar_original_y_reintento_bajo_custodia(tmp_path, monkeypatch):
    cloud = CloudFalsa(protocolo_minimo=2)
    equipo = Equipo(tmp_path, 'casa', cloud)
    repo = RepositorioEnviosMobile(equipo.raiz)
    monkeypatch.setattr(eo, '_json', cloud.json)
    fallar = [True]
    def crudo(c, h, **kw):
        if kw.get('method') == 'PUT' and kw.get('data') == FOTO and fallar[0]:
            fallar[0] = False
            raise eo.ErrorEscritorOperativo('EOF TLS simulado')
        return cloud.crudo(c, h, **kw)
    monkeypatch.setattr(ec.ClienteEstado, '_crudo', crudo)
    carpeta = repo.raiz / ID
    carpeta.mkdir(parents=True)
    residuo = carpeta / '.original.jpg.tmp'
    residuo.write_bytes(b'parcial anterior')
    with equipo.lease() as lease:
        assert lease.adquirir()
        with proteger_escrituras(equipo.raiz, lambda: lease.vigente):
            with pytest.raises(ec.DiarioNoPersistido): recibir(repo)
            assert not (carpeta / 'original.jpg').exists()
            registro, nuevo = recibir(repo)
            assert nuevo and repo.foto_integra(ID, registro)
            assert recibir(repo) == (registro, False)
        lease.custodia.confirmar(lease)
    rel = f'operacion/mobile/envios/{ID}/original.jpg'
    assert cloud._vigentes()[rel][0] == hashlib.sha256(FOTO).hexdigest()
    assert residuo.read_bytes() == b'parcial anterior'

def test_colision_no_borra_temporal_de_otra_operacion(tmp_path, monkeypatch):
    import atlas_core.mobile as mobile
    repo = RepositorioEnviosMobile(tmp_path)
    carpeta = repo.raiz / ID
    carpeta.mkdir(parents=True)
    ajeno = carpeta / '.original.colision.tmp'
    ajeno.write_bytes(b'activo')
    monkeypatch.setattr(mobile.secrets, 'token_hex', lambda n: 'colision')
    with pytest.raises(FileExistsError): recibir(repo)
    assert ajeno.read_bytes() == b'activo'
    assert not (carpeta / 'original.jpg').exists()
