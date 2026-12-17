"""Drive simulado sin cuentas, red ni secretos."""
import json
import pytest

from atlas_core import distribucion as d, lector_drive as l
from tests.test_distribucion import remoto  # noqa: F401

DIA = "dia_sintetico"
ID = "manifiesto"
FECHA = "2026-12-16"


@pytest.fixture
def canal(monkeypatch):
    p = l.Identidad("atlas@prueba-f1.iam.gserviceaccount.com", "lector", "titular")
    monkeypatch.setattr(l, "LECTOR", p)
    monkeypatch.setenv("ATLAS_DRIVE_MODO", "compartido")
    monkeypatch.setenv("ATLAS_DRIVE_LECTOR_TOKEN", "sintetico")
    monkeypatch.setattr(d, "_drive", lambda *a: pytest.fail("no recurrir al propietario"))
    def meta(i, nombre, padre, tipo=l.TIPO):
        return dict(id=i, name=nombre, parents=[padre], trashed=False, owners=[dict(permissionId="titular")],
                    version="1", mimeType=tipo, capabilities=dict.fromkeys(l.MUTAR, False) | dict(
                        canListChildren=True, canAddChildren=False, canRemoveChildren=False,
                        canModifyContent=False, canDownload=True))
    objetos = {l.CARPETA: meta(l.CARPETA, "desktop", l.PADRE),
               DIA: meta(DIA, FECHA, l.CARPETA), ID: meta(ID, "manifiesto.json", DIA, "application/json")}
    b = b"{}"
    objetos[ID].update(size="2", sha256Checksum=l.hashlib.sha256(b).hexdigest())
    estado = dict(objetos=objetos, user=dict(emailAddress=p.correo, permissionId=p.permiso), media=b)
    estado["meta"] = meta
    def pedir(token, ruta, params, limite):
        assert token == "sintetico"
        if ruta == "about":
            return json.dumps(dict(user=estado["user"])).encode()
        if ruta == "files":
            i = DIA if l.CARPETA in params["q"] else ID
            if i == ID and "por_nombre" in estado:
                i = estado["por_nombre"][params["q"].split("'")[-2]]
            r = dict(incompleteSearch=False, files=[dict(id=i)])
            if estado.get("duplicado") == i:
                if "pageToken" in params:
                    r["files"] = [dict(id="otro")]
                else:
                    r["nextPageToken"] = "siguiente"
            if estado.get("parcial"):
                r["incompleteSearch"] = True
            return json.dumps(r).encode()
        if params.get("alt") == "media":
            if "durante" in estado:
                estado["durante"]()
            return estado.get("contenido", {}).get(ruta.split("/")[-1], estado["media"])
        return json.dumps(objetos[ruta.split("/")[-1]]).encode()
    monkeypatch.setattr(l, "obtener", pedir)
    return estado


def leer():
    return d.descargar(ID, FECHA, "manifiesto.json")


def test_raiz_anclada_sin_visibilidad_superior(canal):
    del canal["objetos"][l.CARPETA]["parents"]
    assert leer() == b"{}"


@pytest.mark.parametrize("i,k,v", [
    (ID, "trashed", True), (ID, "parents", [DIA, DIA]), (ID, "mimeType", "application/vnd.google-apps.shortcut"),
    (ID, "owners", [dict(permissionId="otro")]), (ID, "size", "3"), (ID, "sha256Checksum", "0"*64),
    (ID, "name", "historia.json"), (ID, "id", "ajeno"), (DIA, "name", "otra"),
    (DIA, "parents", ["otro"]), (l.CARPETA, "parents", ["otra"]), (l.CARPETA, "name", "copia")])
def test_procedencia(canal, i, k, v):
    canal["objetos"][i][k] = v
    with pytest.raises(d.aa.ErrorActualizacion):
        leer()


@pytest.mark.parametrize("i,k", [(ID, k) for k in (*l.MUTAR, "canDownload", "canModifyContent")] +
                         [(DIA, "canAddChildren"), (l.CARPETA, "canRemoveChildren"), (DIA, "canListChildren")])
def test_capacidades(canal, i, k):
    c = canal["objetos"][i]["capabilities"]
    c[k] = not c[k]
    with pytest.raises(d.aa.ErrorActualizacion):
        leer()
    del c[k]
    with pytest.raises(d.aa.ErrorActualizacion):
        leer()


@pytest.mark.parametrize("k,v", [("duplicado", ID), ("duplicado", DIA), ("parcial", True),
                                 ("media", b"[]"), ("user", {"permissionId": "otra"})])
def test_ambiguedad(canal, k, v):
    canal[k] = v
    with pytest.raises(d.aa.ErrorActualizacion):
        leer()


@pytest.mark.parametrize("cambio", ["version", "permiso", "identidad"])
def test_cambio_durante_lectura(canal, cambio):
    def cambiar():
        if cambio == "version":
            canal["objetos"][ID]["version"] = "2"
        elif cambio == "permiso":
            canal["objetos"][DIA]["capabilities"]["canEdit"] = True
        else:
            canal["user"]["permissionId"] = "otro"
    canal["durante"] = cambiar
    with pytest.raises(d.aa.ErrorActualizacion):
        leer()


@pytest.mark.parametrize("k,v", [("ATLAS_DRIVE_TOKEN", "titular"), ("ATLAS_CLOUD_MOTOR_TOKEN", "sintetico"),
                                 ("ATLAS_DRIVE_MODO", "otro"), ("ATLAS_DRIVE_LECTOR_TOKEN", "")])
def test_sin_mezcla(canal, monkeypatch, k, v):
    monkeypatch.setenv(k, v)
    with pytest.raises(d.aa.ErrorActualizacion):
        leer()
    assert "ATLAS_DRIVE_LECTOR_TOKEN" not in d._entorno_git()


def test_sin_identidad_aprobada(canal, monkeypatch):
    monkeypatch.setattr(l, "LECTOR", None)
    with pytest.raises(d.aa.ErrorActualizacion):
        leer()


def test_redireccion_rechazada():
    with pytest.raises(d.aa.ErrorActualizacion):
        l.SinRedireccion().redirect_request(None)


def test_certificado_independiente_de_metadatos(remoto, canal, monkeypatch):
    monkeypatch.setattr(d, "descargar", DESCARGAR)
    with pytest.raises(d.aa.ErrorActualizacion, match="SHA-256 del manifiesto"):
        d.validar_candidato("v2", manifiesto_drive=ID)


DESCARGAR = d.descargar

def test_canal_completo_compartido(remoto, canal, monkeypatch):
    monkeypatch.setattr(d, "descargar", DESCARGAR)
    canal["por_nombre"] = {}
    canal["contenido"] = {}
    for i, b in remoto.drive.items():
        ident = ID if i == ID else "zip_simulado_" + i
        if i == ID:
            nombre = "manifiesto.json"
        else:
            nombre = i + ".zip"
            canal["objetos"][ident] = canal["meta"](ident, nombre, DIA, "application/zip")
        canal["objetos"][ident].update(size=str(len(b)), sha256Checksum=l.hashlib.sha256(b).hexdigest())
        canal["por_nombre"][nombre] = ident
        canal["contenido"][ident] = b
    for ficha in (remoto.m, *(k["retorno"] for k in remoto.m["equipos"].values())):
        ficha["drive_id"] = "zip_simulado_" + ficha["drive_id"]
    remoto.fijar()
    b = remoto.drive[ID]
    canal["contenido"][ID] = b
    canal["objetos"][ID].update(size=str(len(b)), sha256Checksum=l.hashlib.sha256(b).hexdigest())
    assert d.validar_candidato("v2", manifiesto_drive=ID)["manifiesto_remoto"] == "VERIFICADO"


def test_propietario_exige_raiz_original(monkeypatch):
    padres = ["dia_original", "desktop_original", "distribucion_original", "plataforma_original", "raiz_original"]
    nombres = ["manifiesto.json", FECHA, "desktop", "distribucion", "Atlas_plataforma"]
    fichas = {i: dict(name=n, parents=[p], trashed=False)
              for i, n, p in zip([ID] + padres[:-1], nombres, padres)}
    fichas["root"] = dict(id=padres[-1])
    monkeypatch.setattr(d, "_drive", lambda i, q: b"ok" if q == "alt=media" else json.dumps(fichas[i]).encode())
    assert leer() == b"ok"
    fichas["root"]["id"] = "otra_raiz"
    with pytest.raises(d.aa.ErrorActualizacion):
        leer()
