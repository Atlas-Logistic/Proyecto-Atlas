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
        script += "\nfunction probar-accesodirecto"
        return {"actualizar.ps1": script, "LEEME.md": "revertir; abrir por el acceso directo"}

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
    independiente = tmp_path / "otro_equipo"
    independiente.mkdir()
    monkeypatch.chdir(independiente)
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


def test_publicacion_obligatoria_y_cierre_con_custodia(remoto, publicador, tmp_path):
    cloud, casa = publicador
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


def test_lanzador_del_motor_no_es_auxiliar(remoto, monkeypatch):
    """La prueba de arranque nombra scripts\\iniciar_atlas.ps1 del Motor; otro .ps1 suelto sigue exigiéndose."""
    original = d.recuperar_kit

    def con_lanzador(k, extra=""):
        archivos = original(k)
        archivos["actualizar.ps1"] += " Join-Path $Motor 'scripts\\iniciar_atlas.ps1'" + extra
        return archivos
    monkeypatch.setattr(d, "recuperar_kit", con_lanzador)
    remoto.verificar()
    monkeypatch.setattr(d, "recuperar_kit", lambda k: con_lanzador(k, " 'iniciar_atlas.ps1'"))
    with pytest.raises(aa.ErrorActualizacion, match="auxiliar ausente"):
        remoto.verificar()


@pytest.mark.parametrize("falta", ["script", "instrucciones"])
def test_kit_sin_prueba_de_arranque_por_acceso_directo(remoto, monkeypatch, falta):
    """18/12/2026: el acceso directo oficial no abría Desktop y las 100 comprobaciones del kit no lo vieron."""
    original = d.recuperar_kit

    def sin_prueba(k):
        archivos = original(k)
        if falta == "script":
            archivos["actualizar.ps1"] = archivos["actualizar.ps1"].replace("probar-accesodirecto", "otra")
        else:
            archivos["LEEME.md"] = "revertir"
        return archivos
    monkeypatch.setattr(d, "recuperar_kit", sin_prueba)
    with pytest.raises(aa.ErrorActualizacion, match="acceso directo"):
        remoto.verificar()
    monkeypatch.setattr(d, "SIN_PRUEBA_DE_ARRANQUE", frozenset({"v2"}))
    remoto.verificar()


def test_certificado_real():
    m, huella = d.certificado("P0-20261216-A9A0342E")
    assert huella == "eec8915371570d12a750fae54f5f3b6cf8eb82e863c6c7e452084a386c63f281"
    assert m["commit_motor"] == "2dfb400c1322c0965b1ea2960d266814051e0843"


def test_validacion_cli_sin_turno_ni_instalacion(remoto, monkeypatch, capsys):
    import actualizar_atlas as cli
    monkeypatch.setattr(cli, "_config", lambda: pytest.fail("configuracion operativa"))
    del remoto.drive["manifiesto"]
    assert cli.main(["--validar-distribucion", "--version", "v2"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["estado"] == "VALIDADA" and r["manifiesto_sha256"] == remoto.ref["sha256"]
    assert r["publicacion"] == r["instalacion"] == "NO_EJECUTADA"
    assert r["cierre"] == "NO_EJECUTADO"


@pytest.mark.parametrize("opciones", [
    ["--validar-distribucion", "--publicar"], ["--validar-distribucion", "--sin-desktop"],
    ["--validar-distribucion", "--sha256", "x"], ["--publicar"], ["--cerrar-distribucion", "--publicar"],
    ["--public"], [], ["--rama", "rel"],
])
def test_cli_no_confunde_modos(opciones):
    import actualizar_atlas as cli
    with pytest.raises(SystemExit) as salida:
        cli.main(["--version", "v2", *opciones])
    assert salida.value.code == 2


@pytest.fixture
def publicador(monkeypatch, tmp_path):
    import actualizar_atlas as cli
    from atlas_core import estado_confirmado as ec, escritor_operativo
    from tests.test_estado_confirmado import CloudFalsa, Equipo

    cloud = CloudFalsa()
    casa = Equipo(tmp_path, "casa", cloud)
    from tests.apoyo_promocion import transporte
    monkeypatch.setattr(cli, "_config", lambda: {})
    monkeypatch.setattr("atlas_core.promocion_version.configuracion", lambda lease: ("https://firma.test", "demo", "f"))
    monkeypatch.setattr("atlas_core.promocion_version._post", transporte(cloud))
    monkeypatch.setattr(escritor_operativo, "_json", cloud.json)
    monkeypatch.setattr(ec.ClienteEstado, "_crudo", lambda c, h, **kw: cloud.crudo(c, h, **kw))
    monkeypatch.setattr(escritor_operativo, "lease_desde_entorno", lambda **kw: casa.lease())
    monkeypatch.setattr(aa, "verificar_commit_publicado", lambda *a: None)
    return cloud, casa


@pytest.mark.parametrize("fallo", ["version", "certificado", "remoto", "rama", "commit", "desktop", "retorno"])
def test_bloqueo_antes_del_turno(remoto, publicador, fallo, tmp_path):
    import actualizar_atlas as cli
    cloud, _ = publicador
    args = dict(version="v2", rama="rel", commit="2" * 40)
    if fallo in args:
        args[fallo] = "a" * 40
    elif fallo == "certificado":
        d.CERTIFICADOS["v2"][0].write_bytes(b"{}")
    elif fallo == "remoto":
        remoto.drive["manifiesto"] += b" "
    elif fallo == "retorno":
        remoto.drive["3"] += b"x"
    else:
        (tmp_path / "app.asar").write_bytes(asar({"index.js": b"otro"}))
    with pytest.raises(aa.ErrorActualizacion):
        cli.main(["--publicar", "--version", args["version"], "--rama", args["rama"],
                  "--commit", args["commit"], "--nivel-minimo", "1", "--raiz-atlas", str(tmp_path),
                  "--manifiesto-drive", "manifiesto", "--fecha", remoto.ref["fecha"],
                  "--sha256", remoto.ref["sha256"]] +
                 (["--desktop-recursos", str(tmp_path)] if fallo == "desktop" else []))
    assert cloud.lease["epoca"] == 0 and not cloud.objetos and not cloud.archivos


@pytest.mark.parametrize("fallo", ["paquete", "descriptor", "lease", "ninguno"])
def test_confirmacion_condicionada(remoto, publicador, fallo, tmp_path, monkeypatch):
    cloud, casa = publicador
    with casa.lease() as lease:
        cliente = lease.custodia.cliente
        descargar = cliente.descargar

        def leer(h):
            datos = descargar(h)
            if fallo == "lease":
                cloud.avanzar(3)
            if fallo == ("paquete" if datos.startswith(b"PK") else "descriptor"):
                return b"alterado"
            return datos

        monkeypatch.setattr(cliente, "descargar", leer)

        def publicar():
            return aa.publicar_version(lease, version="v2", rama="rel", commit="2" * 40,
                                       motor=tmp_path, paquete_desktop=None, nivel_minimo=1,
                                       distribucion=remoto.ref, adquirir_lease=True)

        if fallo == "ninguno":
            r = publicar()
            assert r["estado"] == "PUBLICADA" and r["cierre"] == "PENDIENTE"
            assert r["descriptor"]["distribucion"] == remoto.ref
        else:
            with pytest.raises(aa.ErrorActualizacion):
                publicar()
    assert any(r == aa.RUTA_DESCRIPTOR for r, _, _ in cloud.archivos) == (fallo == "ninguno")


def test_cli_revalida_aunque_el_candidato_ya_paso(remoto, publicador, tmp_path, capsys):
    import actualizar_atlas as cli
    cloud, _ = publicador
    assert cli.main(["--validar-distribucion", "--version", "v2"]) == 0
    capsys.readouterr()
    args = ["--publicar", "--version", "v2", "--rama", "rel", "--commit", "2" * 40,
            "--nivel-minimo", "1", "--raiz-atlas", str(tmp_path), "--manifiesto-drive", "manifiesto",
            "--fecha", remoto.ref["fecha"], "--sha256", remoto.ref["sha256"]]
    original = remoto.drive["1"]
    remoto.drive["1"] = b"alterado"
    with pytest.raises(aa.ErrorActualizacion):
        cli.main(args)
    assert cloud.lease["epoca"] == 0
    remoto.drive["1"] = original
    assert cli.main(args) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["publicada"] == "v2" and r["cierre"] == "PENDIENTE"
    assert cloud.lease["epoca"] == 1 and cloud.lease["token"] is None


def test_cierre_rechaza_cambio_de_descriptor(remoto):
    paquete = remoto.verificar()
    h = aa._sha(paquete)
    datos = aa._serializar(dict(tipo=aa.TIPO_DESCRIPTOR, formato=1, version="v2", nivel_custodia_minimo=1,
                                motor=dict(rama="rel", commit="2" * 40), distribucion=remoto.ref,
                                desktop=dict(paquete_sha256=h, bytes=len(paquete))))
    sha = aa._sha(datos)
    marcas = iter([sha, "d" * 64])
    cliente = SimpleNamespace(manifiesto=lambda: {"archivos": [[aa.RUTA_DESCRIPTOR, next(marcas), 1]]},
                              descargar={sha: datos, h: paquete}.__getitem__)
    with pytest.raises(aa.ErrorActualizacion, match="descriptor no vigente"):
        d.cerrar(cliente, "v2", sha)
