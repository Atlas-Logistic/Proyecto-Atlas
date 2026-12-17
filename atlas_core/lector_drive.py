"""Lector independiente de la carpeta desktop compartida en Mi unidad."""
from dataclasses import dataclass
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request

from .actualizacion_atlas import ErrorActualizacion

CARPETA = "1a6Rh1fELcHlm5Z0Db0YKNz6JMKxAnze9"
PADRE = "1Iz_R-5iesxUIxcOoawr1R4NtB5P4qx9e"
TIPO = "application/vnd.google-apps.folder"
MUTAR = ("canEdit", "canRename", "canDelete", "canTrash", "canShare", "canComment")
CAMPOS = ("id,name,parents,trashed,mimeType,owners(permissionId),version,sha256Checksum,size,"
          "capabilities(" + ",".join(MUTAR) + ",canListChildren,canAddChildren,canRemoveChildren,"
          "canDownload,canModifyContent)")
MAXIMO = 128 * 1024 ** 2


@dataclass(frozen=True)
class Identidad:
    correo: str
    permiso: str
    propietario: str


# Completar solo por revision de codigo, sin recibir anclajes del solicitante.
LECTOR = None


def exigir(ok, motivo):
    if not ok:
        raise ErrorActualizacion("Distribución bloqueada: Drive compartido, " + motivo)


class SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        exigir(False, "redirección")


def obtener(token, ruta, params, limite):
    url = "https://www.googleapis.com/drive/v3/" + ruta + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token,
                                               "Cache-Control": "no-cache", "Accept-Encoding": "identity"})
    with urllib.request.build_opener(SinRedireccion).open(req, timeout=60) as r:
        exigir(r.status == 200 and r.geturl() == url, "respuesta inesperada")
        b = r.read(limite + 1)
    exigir(len(b) <= limite, "respuesta excesiva")
    return b


def descargar(ident, fecha, nombre):
    from .distribucion import _id
    ident = _id(ident)
    p = LECTOR
    exigir(isinstance(p, Identidad) and p.permiso and p.propietario and p.permiso != p.propietario
           and re.fullmatch(r"[a-z0-9-]+@[a-z0-9-]+\.iam\.gserviceaccount\.com", p.correo),
           "identidad sin aprobar")
    token = os.environ.get("ATLAS_DRIVE_LECTOR_TOKEN", "").strip()
    exigir(token and not os.environ.get("ATLAS_DRIVE_TOKEN") and token not in (
        os.environ.get("ATLAS_CLOUD_MOTOR_TOKEN"), os.environ.get("ATLAS_PROMOCION_TOKEN")),
        "se requiere credencial independiente")
    exigir(re.fullmatch(r"\d{4}-\d\d-\d\d", fecha) and
           (nombre == "manifiesto.json" or re.fullmatch(r"[\w.-]+\.zip", nombre)), "ruta inválida")

    def api(ruta, **params):
        return json.loads(obtener(token, ruta, params, 1024 * 1024))

    def identidad():
        u = api("about", fields="user(emailAddress,permissionId)")["user"]
        exigir(u["emailAddress"] == p.correo and u["permissionId"] == p.permiso, "identidad incorrecta")

    def unico(padre, etiqueta, esperado):
        q = f"'{padre}' in parents and trashed = false and name = '{etiqueta}'"
        pagina = {}
        ids = []
        for _ in range(20):
            r = api("files", q=q, spaces="drive", corpora="user", pageSize=100,
                    fields="nextPageToken,incompleteSearch,files(id)", **pagina)
            exigir(r["incompleteSearch"] is False, "búsqueda parcial")
            ids.extend(f["id"] for f in r["files"])
            if not r.get("nextPageToken"):
                exigir(ids == [esperado], "objeto ausente o ambiguo")
                return
            pagina = {"pageToken": r["nextPageToken"]}
        exigir(False, "paginación excesiva")

    def meta(i, etiqueta, carpeta):
        m = api("files/" + i, fields=CAMPOS)
        exigir(m["id"] == i and m["name"] == etiqueta and m["trashed"] is False and
               [x["permissionId"] for x in m["owners"]] == [p.propietario] and m["version"],
               "procedencia incorrecta")
        c = m["capabilities"]
        negar = MUTAR + (("canAddChildren", "canRemoveChildren") if carpeta else ("canModifyContent",))
        exigir(all(c[k] is False for k in negar) and c["canListChildren" if carpeta else "canDownload"] is True,
               "permisos incompatibles")
        tipos = (TIPO,) if carpeta else (("application/json",) if nombre.endswith(".json") else
                                         ("application/zip", "application/x-zip-compressed"))
        exigir(m["mimeType"] in tipos, "tipo o acceso directo")
        return m

    def verificar():
        identidad()
        raiz = meta(CARPETA, "desktop", True)
        # El padre puede estar oculto al lector. El ID de desktop siempre es obligatorio.
        exigir(raiz.get("parents", []) in ([], [PADRE]), "carpeta desplazada")
        archivo = meta(ident, nombre, False)
        padres = archivo["parents"]
        exigir(len(padres) == 1, "padre ambiguo")
        dia = meta(_id(padres[0]), fecha, True)
        exigir(dia["parents"] == [CARPETA], "fecha fuera del canal")
        unico(CARPETA, fecha, dia["id"])
        unico(dia["id"], nombre, ident)
        return raiz, dia, archivo

    try:
        antes = verificar()
        m = antes[2]
        n = int(m["size"])
        exigir(0 < n <= MAXIMO and re.fullmatch("[a-f0-9]{64}", m["sha256Checksum"]), "ficha incompleta")
        b = obtener(token, "files/" + ident, {"alt": "media"}, n)
        exigir(len(b) == n and hashlib.sha256(b).hexdigest() == m["sha256Checksum"], "contenido divergente")
        exigir(verificar() == antes, "cambio durante la descarga")
        return b
    except ErrorActualizacion:
        raise
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise ErrorActualizacion("Distribución bloqueada: lectura independiente no acreditada") from None
