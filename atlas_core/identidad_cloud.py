"""Sesión administrativa verificable por Cloud (ver docs/IDENTIDAD_PERMISOS.md).

El Worker emite y verifica la sesión contra el registro de usuarios de la
empresa (``catalogos_privados/desktop_usuarios.json``) tal como quedó
CONFIRMADO en su custodia: identidad, empresa, rol, vigencia (8 h) y revocación
(cuenta desactivada, rol cambiado, contraseña restablecida o sesión cerrada).
Es la misma cuenta del Motor; no hay cuentas en Cloud ni se usa el token Motor
como identidad de la persona (ese token sólo acredita a la empresa).

El token se devuelve al llamador una vez y nunca se guarda en disco: quien lo
use (p. ej. el futuro canal de gestión de choferes) lo conserva en memoria o lo
recibe en ``ATLAS_SESION_CLOUD``.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

from atlas_core import aislamiento_empresas as ae
from atlas_core import identidad as idn

VARIABLE_SESION_CLOUD = "ATLAS_SESION_CLOUD"
TIMEOUT = 30.0


def url_base() -> str:
    from atlas_core.escritor_operativo import URL_CLOUD_POR_DEFECTO
    base = (os.environ.get("ATLAS_CLOUD_MOBILE_URL", "").strip() or URL_CLOUD_POR_DEFECTO).rstrip("/")
    if not base.startswith("https://"):
        raise idn.ErrorIdentidad("CLOUD_SIN_HTTPS", "la sesión administrativa sólo viaja por HTTPS")
    return base


def empresa_cloud(ctx: ae.ContextoEmpresa | None = None) -> str:
    """Identificador Cloud de la empresa: el de su marca; MBT, el histórico."""
    ctx = ctx or idn.contexto()
    return ctx.cloud_id or (ae.CLOUD_MBT if ctx.es_mbt else "")


def _pedir(metodo: str, ruta: str, *, token: str | None = None, cuerpo: dict | None = None) -> dict:
    datos = None if cuerpo is None else json.dumps(cuerpo).encode("utf-8")
    cabeceras = {"Content-Type": "application/json", "User-Agent": "Atlas-Identidad-Admin/1.0"}
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    solicitud = urllib.request.Request(url_base() + ruta, data=datos, method=metodo, headers=cabeceras)
    try:
        with urllib.request.urlopen(solicitud, timeout=TIMEOUT) as respuesta:
            return json.loads(respuesta.read() or b"{}")
    except urllib.error.HTTPError as error:
        try:
            codigo = str(json.loads(error.read()).get("error") or f"HTTP_{error.code}")
        except (OSError, ValueError, AttributeError):
            codigo = f"HTTP_{error.code}"
        raise idn.ErrorIdentidad(codigo, f"Cloud respondió {error.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        raise idn.ErrorIdentidad("CLOUD_NO_DISPONIBLE", str(error)) from None


def iniciar_sesion_cloud(usuario: str, password: str) -> dict:
    """Sesión administrativa en Cloud para una cuenta de ESTA empresa. Antes de
    llamar a Cloud avisa si la cuenta aún no fue habilitada (sin revelar nada que
    el registro local no muestre ya a quien opera este equipo)."""
    ctx = idn.contexto()
    empresa = empresa_cloud(ctx)
    if not empresa:
        raise idn.ErrorIdentidad("EMPRESA_SIN_CLOUD", ctx.empresa_id)
    cuenta = idn._cuenta(idn.leer_registro(ctx), usuario)
    if cuenta is not None and cuenta.get("rol") in idn.ROLES_CLOUD and not idn.verificador_cloud_vigente(cuenta):
        raise idn.ErrorIdentidad("ACCESO_CLOUD_NO_HABILITADO", "use usuarios_atlas.py habilitar-cloud")
    r = _pedir("POST", "/api/admin/sesion", cuerpo={"empresa_id": empresa, "usuario": str(usuario or "").strip().lower(),
                                                     "password": str(password or "")})
    return {"sesion_cloud": r["token"], "empresa_id": r["empresa_id"], "usuario": r["usuario"], "rol": r["rol"],
            "permisos": r["permisos"], "expira": r["expira_en"]}


def _token(token: str | None) -> str:
    token = token if token is not None else os.environ.get(VARIABLE_SESION_CLOUD, "")
    if not token:
        raise idn.ErrorIdentidad("SIN_SESION", "inicie sesión en Cloud")
    return token


def quien_soy_cloud(token: str | None = None) -> dict:
    """Lo que Cloud verifica de la sesión en este momento (falla si fue revocada)."""
    return _pedir("GET", "/api/admin/sesion", token=_token(token))


def cerrar_sesion_cloud(token: str | None = None) -> dict:
    return _pedir("POST", "/api/admin/sesion/cerrar", token=_token(token))


def usuarios_mobile_cloud(token: str | None = None, empresa: str | None = None) -> dict:
    """Cuentas Mobile de la empresa según Cloud (exige usuarios.gestionar)."""
    empresa = empresa or empresa_cloud()
    return _pedir("GET", f"/api/admin/empresas/{urllib.parse.quote(empresa, safe='')}/usuarios-mobile", token=_token(token))


def _ruta_mobile(empresa: str | None, usuario_id: str | None = None, accion: str | None = None) -> str:
    ruta = f"/api/admin/empresas/{urllib.parse.quote(empresa or empresa_cloud(), safe='')}/usuarios-mobile"
    if usuario_id is not None:
        ruta += f"/{urllib.parse.quote(str(usuario_id), safe='')}/{accion}"
    return ruta


def crear_usuario_mobile_cloud(nombre_usuario: str, chofer_id: str, password: str, token: str | None = None) -> dict:
    """Cuenta Mobile para un chofer del catálogo confirmado de ESTA empresa (Cloud
    exige usuarios.gestionar y toma el nombre del chofer del catálogo)."""
    return _pedir("POST", _ruta_mobile(None), token=_token(token),
                  cuerpo={"nombre_usuario": nombre_usuario, "chofer_id": chofer_id, "password": password})


def modificar_usuario_mobile_cloud(usuario_id: str, accion: str, password: str | None = None, token: str | None = None) -> dict:
    """accion: deshabilitar | habilitar | contrasena. Deshabilitar y restablecer
    cierran en Cloud las sesiones Mobile abiertas del chofer."""
    if accion not in ("deshabilitar", "habilitar", "contrasena"):
        raise idn.ErrorIdentidad("ACCION_INVALIDA", accion)
    return _pedir("POST", _ruta_mobile(None, usuario_id, accion), token=_token(token),
                  cuerpo={"password": password} if accion == "contrasena" else {})
