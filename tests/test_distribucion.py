import io
import json
import warnings
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from atlas_core import actualizacion_atlas as aa, distribucion as d
from tests.test_actualizacion_atlas import asar


@pytest.fixture
def remoto(monkeypatch, tmp_path):
    drive = {}
    fecha = "2026-12-16"

    def ficha(nombre, datos):
        return dict(archivo=nombre, bytes=len(datos), sha256=aa._sha(datos))

    def paquete(i):
        buf = io.BytesIO()
        contenido = []
        with zipfile.ZipFile(buf, "w") as z:
            for n, datos in [("app.asar", asar({"index.js": i.encode()})),
                             ("app.asar.unpacked/src/consulta_python.py", b"print(1)")]:
                nombre = "resources/" + n
                z.writestr(nombre, datos)
                contenido.append(ficha(nombre, datos))
        drive[i] = buf.getvalue()
        return dict(zip=ficha(i + ".zip", drive[i]), contenido=contenido, drive_id=i, fecha=fecha,
                    desktop="1.4." + i, rama_motor="rel", commit_motor=i * 40,
                    rama_desktop="desktop", commit_desktop="a" * 39 + i)

    m = paquete("2")
    m.update(version="v2", nivel_custodia_minimo=1, commit_kit_casa="a" * 40, equipos={
        e: dict(retorno=paquete(i), actualizar="actualizar.ps1", instrucciones="LEEME.md", equipo=e,
                commit=c * 40)
        for e, i, c in (("CASA", "1", "a"), ("OFICINA", "3", "b"))})
    ref = dict(fecha=fecha, drive_id="manifiesto")

    def fijar():
        drive["manifiesto"] = json.dumps(m).encode()
        ref["sha256"] = aa._sha(drive["manifiesto"])
        ruta = tmp_path / "certificado.json"
        ruta.write_bytes(drive["manifiesto"])
        monkeypatch.setitem(d.CERTIFICADOS, "v2", (ruta, ref["sha256"]))

    def kit(k):
        script = k["equipo"].lower() + " actualizar revertir paqueterecuperacion"
        for rol, x, variable in (("viejo", k["retorno"], "ziprechash"), ("nuevo", m, "ziphash")):
            script += f"\n${variable}='{x['zip']['sha256']}'"
            for campo, valor in zip(("motor", "asar", "py"), [x["commit_motor"], *(y["sha256"] for y in x["contenido"])]):
                script += f"\n${campo}{rol}='{valor}'"
        return {"actualizar.ps1": script, "LEEME.md": "revertir"}

    fijar()
    monkeypatch.setattr(d, "descargar", lambda ident, fecha, nombre: drive[ident])
    monkeypatch.setattr(d, "recuperar_kit", kit)
    monkeypatch.setattr(d, "codigo", lambda *args: None)
    return SimpleNamespace(m=m, drive=drive, fijar=fijar, ref=ref,
                           verificar=lambda: d.verificar(ref, "v2", "rel", "2" * 40, 1))


@pytest.mark.parametrize("fallo", ["ausente", "huella", "incompleta", "retorno", "local", "kit", "compatibilidad"])
def test_bloquea(remoto, fallo):
    if fallo == "ausente":
        del remoto.drive["2"]
    elif fallo == "huella":
        remoto.drive["2"] = b"x" + remoto.drive["2"][1:]
    elif fallo == "incompleta":
        del remoto.m["equipos"]["OFICINA"]
    elif fallo == "retorno":
        del remoto.drive["1"]
    elif fallo == "local":
        remoto.m["drive_id"] = "C:/origen/desktop.zip"
    elif fallo == "kit":
        remoto.m["equipos"]["OFICINA"]["equipo"] = "CASA"
    else:
        remoto.m["nivel_custodia_minimo"] = 2
    remoto.fijar()
    with pytest.raises((aa.ErrorActualizacion, KeyError)):
        remoto.verificar()


def _zip_sintetico(remoto, nombres, extras=()):
    with zipfile.ZipFile(io.BytesIO(remoto.drive["2"])) as original:
        archivos = [(nombre, original.read(x["archivo"]))
                    for nombre, x in zip(nombres, remoto.m["contenido"], strict=True)]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for nombre, datos in [*archivos, *extras]:
            # ZipInfo(nombre) convertiría las barras en Windows antes de escribir.
            info = zipfile.ZipInfo()
            info.filename = nombre
            z.writestr(info, datos)
    remoto.drive["2"] = buf.getvalue()
    remoto.m["zip"].update(bytes=len(buf.getvalue()), sha256=aa._sha(buf.getvalue()))
    remoto.fijar()


@pytest.mark.parametrize("raiz, interior", [("\\", "\\"), ("/", "/"), ("\\", "/")])
def test_rutas_recuperacion_drive_20261216(remoto, raiz, interior):
    esperado = remoto.verificar()
    # Destino con directorio explícito vacío y retornos POSIX sin modificar.
    directorio = f"resources{raiz}app.asar.unpacked{interior}"
    nombres = [f"resources{raiz}app.asar", f"{directorio}src{interior}consulta_python.py"]
    _zip_sintetico(remoto, nombres, [(directorio, b"")])
    assert remoto.verificar() == esperado


@pytest.mark.parametrize("extras", [
    [("/resources/", b"")], [("\\resources\\", b"")], [("C:\\resources\\", b"")],
    [("\\\\host\\share\\", b"")], [("resources/../", b"")], [("resources\\..\\src/", b"")],
    [("resources/./", b"")], [("resources//", b"")], [("resources/", b"datos")],
    [("resources/app.asar/", b"")], [("resources/app.asar", b"otro")],
    [(r"resources\app.asar", b"otro")], [("resources/", b""), ("resources\\", b"")],
    [("resources/", b""), ("resources/", b"")],
])
def test_zip_rechaza_entradas_inseguras_o_duplicadas(remoto, extras):
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", "Duplicate name:", UserWarning)
        _zip_sintetico(remoto, [x["archivo"] for x in remoto.m["contenido"]], extras)
    with pytest.raises(aa.ErrorActualizacion, match="ZIP"):
        d.paquete(remoto.m, remoto.ref["fecha"])


def test_cierre_desde_otro_equipo_sin_origen(remoto, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    paquete = remoto.verificar()
    h = aa._sha(paquete)
    descriptor = aa._serializar(dict(tipo=aa.TIPO_DESCRIPTOR, formato=1, version="v2", nivel_custodia_minimo=1,
                                     motor=dict(rama="rel", commit="2" * 40), distribucion=remoto.ref,
                                     desktop=dict(paquete_sha256=h, bytes=len(paquete))))
    sha = aa._sha(descriptor)
    objetos = {sha: descriptor, h: paquete}
    cliente = SimpleNamespace(manifiesto=lambda: {"archivos": [[aa.RUTA_DESCRIPTOR, sha, 1]]},
                              descargar=objetos.__getitem__)
    r = d.cerrar(cliente, "v2", sha)
    assert r["distribucion"] == "VERIFICADA" and not list(Path.cwd().iterdir())
    assert r["equipos"]["CASA"]["validacion"] == "SIN_ACREDITAR"
    objetos[h] = b"incorrecto"
    with pytest.raises(aa.ErrorActualizacion):
        d.cerrar(cliente, "v2", sha)
    objetos[h] = paquete
    del remoto.drive["2"]
    with pytest.raises(KeyError):
        d.cerrar(cliente, "v2", sha)


def test_git_exige_sha_exacto(monkeypatch):
    monkeypatch.setattr(d.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=0, stdout=b"a" * 40 + b"\trefs/heads/rel\n"))
    with pytest.raises(aa.ErrorActualizacion):
        d.codigo("Proyecto-Atlas", "rel", "b" * 40)


def test_drive_rechaza_ruta_local_y_canal_ajeno(monkeypatch):
    monkeypatch.setattr(d, "_drive", lambda *args: b'{"name":"otro","trashed":false,"parents":["x"]}')
    for ident in ("C:/origen/file", "123456789012"):
        with pytest.raises(aa.ErrorActualizacion):
            d.descargar(ident, "2026-12-16", "desktop.zip")


def test_publicacion_obligatoria_y_cierre_con_custodia(remoto, monkeypatch, tmp_path):
    from atlas_core import estado_confirmado as ec, escritor_operativo
    from tests.test_estado_confirmado import CloudFalsa, Equipo

    cloud = CloudFalsa()
    casa = Equipo(tmp_path, "casa", cloud)
    monkeypatch.setattr(escritor_operativo, "_json", cloud.json)
    monkeypatch.setattr(ec.ClienteEstado, "_crudo", lambda c, h, **kw: cloud.crudo(c, h, **kw))
    monkeypatch.setattr(aa, "verificar_commit_publicado", lambda *a: None)
    with casa.lease() as lease:
        assert lease.adquirir()
        args = dict(version="v2", rama="rel", commit="2" * 40, motor=tmp_path, paquete_desktop=None, nivel_minimo=1)
        antes = cloud.marca.copy()
        with pytest.raises(aa.ErrorActualizacion):
            aa.publicar_version(lease, **args)
        with pytest.raises(aa.ErrorActualizacion):
            aa.publicar_version(lease, **args, distribucion=dict(remoto.ref, sha256="0" * 64))
        assert cloud.marca == antes
        r = aa.publicar_version(lease, **args, distribucion=remoto.ref)
        cliente = lease.custodia.cliente
    assert d.cerrar(cliente, "v2", r["sha256"])["distribucion"] == "VERIFICADA"


def test_kit_sin_auxiliar_falla(remoto, monkeypatch):
    kit = remoto.m["equipos"]["CASA"]
    recuperar = d.recuperar_kit
    archivos = recuperar(kit)
    archivos["actualizar.ps1"] += " 'comun.ps1'"
    monkeypatch.setattr(d, "recuperar_kit", lambda k: archivos)
    with pytest.raises(aa.ErrorActualizacion, match="auxiliar"):
        remoto.verificar()


@pytest.mark.parametrize("error", ["origen", "invertido"])
def test_kit_dependiente_o_invertido(remoto, monkeypatch, error):
    archivos = d.recuperar_kit(remoto.m["equipos"]["CASA"])
    if error == "origen":
        archivos["actualizar.ps1"] += r" Copy-Item 'C:\origen\desktop.zip' ."
    else:
        archivos["actualizar.ps1"] = (archivos["actualizar.ps1"].replace("viejo", "tmp")
                                      .replace("nuevo", "viejo").replace("tmp", "nuevo"))
    monkeypatch.setattr(d, "recuperar_kit", lambda k: archivos)
    with pytest.raises(aa.ErrorActualizacion, match="referencia absoluta|kit incompatible"):
        remoto.verificar()
