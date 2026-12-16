"""Promoción ATLAS_PROMOCION_V1. El firmante externo custodia la clave privada."""
import base64
import http.client
import json
import os
import re
import time
import urllib.parse

from .actualizacion_atlas import ErrorActualizacion, RUTA_DESCRIPTOR, _sha
from .distribucion import exigir


class PromocionIncierta(ErrorActualizacion):
    """No volver a enviar el permiso. Conciliar antes de emitir otro."""


def configuracion(lease):
    url = os.getenv("ATLAS_PROMOCION_URL", "").strip()
    empresa = os.getenv("ATLAS_PROMOCION_EMPRESA_ID", "").strip()
    credencial = os.getenv("ATLAS_PROMOCION_TOKEN", "").strip()
    autoridad = urllib.parse.urlsplit(url)
    cloud = urllib.parse.urlsplit(lease.base_url)
    for destino in (autoridad, cloud):
        exigir(destino.scheme == "https" and destino.hostname and destino.username is None
               and not destino.query and not destino.fragment, "destino HTTPS de promoción inválido")
    exigir(autoridad.hostname.isascii() and cloud.hostname.isascii(), "dominio de promoción inválido")
    exigir(autoridad.hostname.rstrip(".") != cloud.hostname.rstrip("."), "autoridad sin separar de Cloud")
    exigir(empresa and re.fullmatch(r"[A-Za-z0-9._~+/=-]+", credencial)
           and credencial not in (lease.token_motor, os.getenv("ATLAS_DRIVE_TOKEN", "").strip()),
           "falta empresa o credencial independiente de promoción")
    return url, empresa, credencial


def _post(url, token, cuerpo, timeout):
    # Un solo envío. No seguir redirecciones ni incluir cuerpos de error en diagnósticos.
    destino = urllib.parse.urlsplit(url)
    conexion = http.client.HTTPSConnection(destino.hostname, destino.port, timeout=timeout)
    try:
        conexion.request("POST", destino.path or "/", json.dumps(cuerpo).encode(), headers={
            "Authorization": "Bearer " + token, "Content-Type": "application/json",
            "User-Agent": "Atlas-Promocion/1.0", "Cache-Control": "no-store",
        })
        respuesta = conexion.getresponse()
        if respuesta.status != 200:
            return respuesta.status, None
        datos = respuesta.read(4097)
        if len(datos) > 4096:
            raise ValueError("respuesta demasiado grande")
        return 200, json.loads(datos)
    finally:
        conexion.close()


def _autorizar(config, datos, token, base, epoca, expira):
    url, empresa, credencial = config
    mensaje = ["ATLAS_PROMOCION_V1", empresa, base, epoca, _sha(token.encode("utf-8")), _sha(datos), expira]
    solicitud = {
        "mensaje": json.dumps(mensaje, ensure_ascii=False, separators=(",", ":")),
        "descriptor_base64": base64.b64encode(datos).decode("ascii"),
    }
    try:
        estado, respuesta = _post(url, credencial, solicitud, 30)
    except (OSError, http.client.HTTPException, ValueError):
        raise ErrorActualizacion("Distribución bloqueada: autoridad no disponible") from None
    exigir(estado == 200 and isinstance(respuesta, dict) and set(respuesta) == {"firma"},
           "autorización de promoción rechazada")
    firma = respuesta["firma"]
    # ECDSA P-256, P1363 r||s de 64 bytes en base64url canónico sin relleno.
    # El Worker valida la firma criptográfica contra su clave pública.
    exigir(isinstance(firma, str) and re.fullmatch(r"[A-Za-z0-9_-]{85}[AQgw]", firma),
           "formato de firma inválido")
    return firma


def _conciliar(cliente, base, datos):
    try:
        marca = cliente.manifiesto()
        filas = [fila for fila in marca["archivos"] if fila[0] == RUTA_DESCRIPTOR]
        if (type(marca["version"]) is int and marca["version"] == base + 1
                and filas == [[RUTA_DESCRIPTOR, _sha(datos), base + 1]] and type(filas[0][2]) is int
                and cliente.descargar(_sha(datos)) == datos):
            return base + 1
    except (OSError, RuntimeError, ValueError, KeyError, IndexError, TypeError, http.client.HTTPException):
        # Una caída también durante la lectura no acredita éxito ni fracaso.
        pass
    raise PromocionIncierta("Revisar la marca y el descriptor antes de otra promoción") from None


def promover(lease, config, datos, base):
    from .estado_confirmado import _activas

    custodia = lease.custodia
    cliente = custodia.cliente
    token, epoca = lease.lease_token, lease.epoca
    exigir(type(base) is int and 0 <= base < 2**53 - 1 and type(epoca) is int and 0 < epoca < 2**53,
           "marca o época inválida")
    exigir(lease.vigente and custodia in _activas and custodia.version == base, "turno o marca perdidos")
    expira = int(time.time()) + 120
    firma = _autorizar(config, datos, token, base, epoca, expira)
    exigir(lease.renovar() and lease.vigente and lease.custodia is custodia and custodia in _activas
           and lease.lease_token == token and lease.epoca == epoca and custodia.version == base,
           "turno o marca cambiaron durante la autorización")
    marca = cliente.manifiesto()
    exigir(type(marca.get("version")) is int and marca["version"] == base, "marca remota superada")
    exigir(lease.vigente and lease.lease_token == token and lease.epoca == epoca and custodia in _activas
           and custodia.version == base, "turno o marca perdidos antes del envío")
    exigir(0 < expira - int(time.time()) <= 300, "autorización vencida")
    cuerpo = dict(lease_token=token, version_base=base, descriptor_sha256=_sha(datos), expira=expira, firma=firma)
    url = lease.base_url.rstrip("/") + "/api/motor/estado/promover"
    try:
        estado, respuesta = _post(url, lease.token_motor, cuerpo, cliente.timeout)
    except (OSError, http.client.HTTPException, ValueError):
        return _conciliar(cliente, base, datos)
    exigir(estado != 404, "Worker sin promoción certificada (404)")
    exigir(not (400 <= estado < 500 and estado != 408), f"promoción rechazada por Cloud (HTTP {estado})")
    if (estado == 200 and isinstance(respuesta, dict) and respuesta.get("estado") == "CONFIRMADO"
            and type(respuesta.get("version")) is int and respuesta["version"] == base + 1
            and type(respuesta.get("epoca")) is int and respuesta["epoca"] == epoca):
        return base + 1
    return _conciliar(cliente, base, datos)
