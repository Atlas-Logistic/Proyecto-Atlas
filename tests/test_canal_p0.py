"""Canal P0 de lectura. No se necesitan cuentas ni claves."""
import json

import pytest

import actualizar_atlas as cli
from atlas_core import actualizacion_atlas as aa, distribucion as d
from tests.test_distribucion import remoto  # noqa: F401


@pytest.fixture
def validar(monkeypatch):
    def prohibida(*a, **kw):
        pytest.fail("La comprobación de Drive no puede operar sobre el equipo o Cloud")
    monkeypatch.setattr(cli, "_config", prohibida)
    monkeypatch.setattr(aa, "publicar_version", prohibida)
    monkeypatch.setattr(aa.Actualizador, "actualizar", prohibida)
    monkeypatch.setattr(d, "cerrar", prohibida)
    return lambda *args: cli.main(["--validar-distribucion", "--version", "v2", *args])


def test_distingue_candidato_de_canal(remoto, validar, capsys):
    assert validar() == 0
    local = json.loads(capsys.readouterr().out)
    assert local["manifiesto_remoto"] == "SIN_COMPROBAR"
    assert validar("--manifiesto-drive", "manifiesto") == 0
    r = json.loads(capsys.readouterr().out)
    assert r["manifiesto_remoto"] == "VERIFICADO"
    assert r["manifiesto_drive"] == "manifiesto"
    assert r["manifiesto_sha256"] == remoto.ref["sha256"]
    assert r["paquete_bytes"] == len(remoto.verificar())
    assert r["paquete_sha256"] == local["paquete_sha256"]
    assert r["instalacion"] == r["publicacion"] == "NO_EJECUTADA"
    assert r["cierre"] == "NO_EJECUTADO"


@pytest.mark.parametrize("objeto", ["manifiesto", "1", "2", "3"])
def test_sin_caida_a_candidato_si_drive_cambia(remoto, validar, objeto, capsys):
    remoto.drive[objeto] += b" "
    with pytest.raises(aa.ErrorActualizacion):
        validar("--manifiesto-drive", "manifiesto")
    assert not capsys.readouterr().out


@pytest.mark.parametrize("ident", ["", "../manifiesto.json", "https://drive.test/archivo"])
def test_id_invalido_no_omite_verificacion(remoto, validar, ident):
    with pytest.raises(aa.ErrorActualizacion, match="ID Drive"):
        validar("--manifiesto-drive", ident)


@pytest.mark.parametrize("modo", [[], ["--cerrar-distribucion"]])
def test_id_fuera_de_modo_no_inicia_actualizacion(modo):
    with pytest.raises(SystemExit) as salida:
        cli.main([*modo, "--manifiesto-drive", "manifiesto"])
    assert salida.value.code == 2


@pytest.fixture
def equipo():
    # Usa la misma instalación temporal con origin bare de las pruebas oficiales.
    from tests import test_actualizacion_atlas as base
    pc = base.Actualizacion()
    pc.setUp()
    try:
        yield pc
    finally:
        pc.tearDown()


@pytest.mark.parametrize("incidente", ["puente", "registro_anterior", "fallo_salud", "durante_salud", "asar_salud"])
def test_canal_hasta_consumidor_sin_zip_local(remoto, equipo, monkeypatch, incidente):
    pc = equipo
    # La base real del ensayo debe coincidir con el retorno certificado.
    import io
    import zipfile
    remoto.m["equipos"]["CASA"]["retorno"]["commit_motor"] = pc.c1
    with zipfile.ZipFile(io.BytesIO(remoto.drive["1"])) as z:
        for nombre in (aa.ASAR, aa.PUENTE.as_posix()):
            (pc.recursos / nombre).write_bytes(z.read("resources/" + nombre))
    remoto.m["commit_motor"] = pc.c2
    remoto.fijar()
    resultado = d.validar_candidato("v2", manifiesto_drive="manifiesto")
    paquete = d.verificar(remoto.ref, "v2", "rel", pc.c2, 1)
    assert resultado["paquete_sha256"] == aa._sha(paquete)
    pc.cliente.publicar("v2", pc.c2, paquete=paquete)
    objetos = pc.cliente.objetos
    desc = json.loads(objetos[pc.cliente.archivos[aa.RUTA_DESCRIPTOR]])
    datos = aa._serializar(dict(desc, distribucion=remoto.ref))
    sha = aa._sha(datos)
    objetos[sha] = datos
    pc.cliente.archivos[aa.RUTA_DESCRIPTOR] = sha
    assert d.cerrar(pc.cliente, "v2", sha)["estado"] == "CIERRE_VERIFICADO"
    # Desde aquí el cliente sólo recibe el descriptor y objetos de la custodia.
    remoto.drive.clear()
    antes = pc.instalado()
    if incidente.endswith("salud"):
        def fallo(*args):
            if incidente != "fallo_salud":
                recurso = aa.ASAR if incidente == "asar_salud" else aa.PUENTE
                (pc.recursos / recurso).write_bytes(b"modificado")
                return {}
            raise aa.ErrorActualizacion("salud simulada")
        monkeypatch.setattr(aa.Actualizador, "_salud", fallo)
        assert pc.actualizador().actualizar()["estado"] == "REVERTIDA"
        assert pc.instalado() == antes
        assert not (pc.estado / "version_instalada.json").exists()
        return
    assert pc.actualizador().actualizar()["estado"] == "ACTUALIZADA"
    assert pc.instalado()[0] == pc.c2
    assert aa.empaquetar_desktop(pc.recursos) == paquete
    registro = pc.estado / "version_instalada.json"
    assert json.loads(registro.read_bytes())["desktop_puente_sha256"] == aa._sha(b"print(1)")
    if incidente == "registro_anterior":
        r = json.loads(registro.read_bytes())
        r.pop("desktop_puente_sha256", None)
        registro.write_text(json.dumps(r), encoding="utf8")
    assert pc.actualizador().actualizar()["estado"] == "AL_DIA"
    puente = pc.recursos / "app.asar.unpacked" / "src" / "consulta_python.py"
    puente.write_bytes(b"cambio posterior")
    assert pc.actualizador().actualizar()["estado"] == "ACTUALIZADA"
    assert aa.empaquetar_desktop(pc.recursos) == paquete
