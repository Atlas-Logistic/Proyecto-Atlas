"""Activación de la identidad de MBT como primer cliente de Atlas (docs/ACTIVACION_IDENTIDAD_MBT.md).

Asistente para Javier sobre la identidad ya existente (atlas_core/identidad.py,
usuarios_atlas.py): no reimplementa nada, sólo ordena los pasos y agrega
salvaguardas para no dejar a nadie sin acceso.

  estado                                      sólo lectura
  preparar [--propietario U] [--admin U]      propietario de Atlas + administrador de MBT (sin activar)
  verificar [--usuario U]                     comprueba una contraseña (abre y cierra una sesión)
  activar --confirmo ACTIVAR-IDENTIDAD-MBT --oficina-actualizada
  desactivar --confirmo DESACTIVAR-IDENTIDAD-MBT
  reponer-administrador --admin NUEVO [--desactivar-anterior U]   (propietario; contraseña olvidada)

Contraseñas: se piden en la consola sin mostrarse (dos veces al definirlas).
Nunca van en argumentos, archivos ni registros; sólo queda su hash pbkdf2 en el
registro. Sin consola (pruebas automáticas) se leen de stdin, una por línea.
Las sesiones que abre el asistente se cierran antes de terminar.

Salida: una línea JSON. Códigos: 0 hecho, 2 rechazado, 3 precondición no
cumplida (no se cambió nada), 77 credenciales o permiso.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import subprocess
import sys
from pathlib import Path

from atlas_core import identidad as idn

MOTOR = Path(__file__).resolve().parent
EMPRESA = "mbt"
MINIMO_CONTRASENA = 12
CONFIRMAR_ACTIVAR = "ACTIVAR-IDENTIDAD-MBT"
CONFIRMAR_DESACTIVAR = "DESACTIVAR-IDENTIDAD-MBT"
# Lo exige Desktop para pedir usuario sin configuración por equipo (acceso_desktop.js).
MARCA_DESKTOP = b"configuracionExigidaPorEmpresa"
ASAR_INSTALADO = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Atlas Viajes" / "resources" / "app.asar"
SALIDA_OK, SALIDA_RECHAZO, SALIDA_PRECONDICION = 0, 2, 3


class Precondicion(RuntimeError):
    pass


# ------------------------------------------------------------ contraseñas
def _leer(texto: str) -> str:
    if sys.stdin is not None and sys.stdin.isatty():
        return getpass.getpass(f"{texto}: ")
    linea = sys.stdin.readline() if sys.stdin is not None else ""
    return linea.rstrip("\r\n")


def pedir_nueva(quien: str, usuario: str, *, distinta_de: str | None = None) -> str:
    """Contraseña nueva, escrita dos veces y nunca mostrada."""
    for _ in range(3):
        primera = _leer(f"Contraseña nueva para {quien} ({usuario})")
        if len(primera) < MINIMO_CONTRASENA or primera != primera.strip() or primera.casefold() == usuario.casefold():
            print(f"  Debe tener al menos {MINIMO_CONTRASENA} caracteres, sin espacios al borde y distinta del usuario.",
                  file=sys.stderr)
            continue
        if distinta_de and _misma(primera, distinta_de):
            print("  Debe ser distinta de la contraseña del propietario de Atlas.", file=sys.stderr)
            continue
        if _leer("Repítala") != primera:
            print("  No coinciden. Otra vez.", file=sys.stderr)
            continue
        return primera
    raise idn.ErrorIdentidad("PASSWORD_INVALIDA", "no se definió la contraseña: no se escribió nada")


def _misma(password: str, codificado: str) -> bool:
    from atlas_core.mobile import verificar_password
    try:
        return bool(verificar_password(password, codificado))
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- estado
def _contexto():
    ctx = idn.contexto()
    if ctx.empresa_id != EMPRESA:
        raise Precondicion(f"este asistente es sólo para MBT (empresa del proceso: {ctx.empresa_id})")
    return ctx


def _admins(registro: dict) -> list[str]:
    return [u["usuario"] for u in idn._activos(registro, idn.ROL_ADMIN)]


def desktop_admite(asar: Path) -> bool | None:
    """True si el Desktop instalado pide usuario cuando lo exige la empresa. None: no hay asar."""
    try:
        with open(asar, "rb") as archivo:
            previo = b""
            while bloque := archivo.read(1 << 22):
                if MARCA_DESKTOP in previo[-64:] + bloque:
                    return True
                previo = bloque
    except OSError:
        return None
    return False


def estado(args) -> dict:
    ctx = _contexto()
    registro = idn.leer_registro(ctx)
    plataforma = idn.leer_plataforma(ctx)
    from atlas_core.raiz_publicada import configuracion
    return {
        "empresa": ctx.empresa_id,
        "registro": str(idn.ruta_registro(ctx)), "registro_existe": idn.ruta_registro(ctx).is_file(),
        "exigir_identidad": registro.get("exigir_identidad") is True,
        "administradores_activos": _admins(registro),
        "usuarios": [idn._publica(u) for u in registro.get("usuarios", [])],
        "plataforma": str(idn.ruta_plataforma(ctx)), "plataforma_existe": plataforma is not None,
        "propietarios": [u.get("usuario") for u in (plataforma or {}).get("usuarios", []) if u.get("activo", True)],
        "raiz_publicada": configuracion(),
        "escritor_cloud": bool(os.environ.get("ATLAS_CLOUD_MOTOR_TOKEN", "").strip()),
        "desktop_instalado_admite_acceso": desktop_admite(Path(args.desktop_asar)),
    }


# -------------------------------------------------------------- sesiones
class Sesion:
    """Sesión del Motor abierta por el asistente; se cierra siempre al salir."""

    def __init__(self, usuario: str, password: str, *, plataforma: bool = False):
        emitida = idn.iniciar_sesion(usuario, password, plataforma=plataforma)
        self.secreto = emitida["sesion"]
        self.datos = idn.validar_sesion(self.secreto)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        idn.cerrar_sesion(self.secreto)
        self.secreto = None


def verificar_ingreso(usuario: str, password: str) -> dict:
    with Sesion(usuario, password) as s:
        return {"usuario": s.datos["usuario"], "rol": s.datos["rol"], "empresa": s.datos["empresa_id"]}


# ------------------------------------------------------------- acciones
def preparar(args) -> dict:
    """Propietario de Atlas (plataforma) y administrador de MBT. NO activa la exigencia."""
    ctx = _contexto()
    registro = idn.leer_registro(ctx)
    if registro.get("exigir_identidad") is True:
        raise Precondicion("la identidad de MBT ya está activada")
    hechos: list[str] = []
    plataforma = idn.leer_plataforma(ctx)
    propietario = args.propietario.strip().lower()
    if plataforma is None:
        print(f"Propietario de Atlas: {propietario}. Esta cuenta NO opera MBT; sólo repone su administrador.",
              file=sys.stderr)
        clave_propietario = pedir_nueva("el propietario de Atlas", propietario)
        idn.inicializar_plataforma(propietario, args.nombre_propietario, clave_propietario)
        hechos.append("PROPIETARIO_CREADO")
        plataforma = idn.leer_plataforma(ctx)
    else:
        clave_propietario = _leer(f"Contraseña del propietario de Atlas ({propietario})")
    admins = _admins(registro)
    if admins:
        hechos.append("ADMINISTRADOR_YA_EXISTIA")
        administrador = admins[0]
    else:
        administrador = args.admin.strip().lower()
        hash_propietario = next((u.get("password_hash") for u in plataforma.get("usuarios", [])
                                 if str(u.get("usuario", "")).lower() == propietario), None)
        with Sesion(propietario, clave_propietario, plataforma=True) as propia:
            print(f"Administrador de MBT: {administrador} (gestiona usuarios de MBT y opera).", file=sys.stderr)
            clave_admin = pedir_nueva("el administrador de MBT", administrador, distinta_de=hash_propietario)
            idn.crear_usuario(administrador, args.nombre_admin, idn.ROL_ADMIN, clave_admin, sesion=propia.datos)
        hechos.append("ADMINISTRADOR_CREADO")
        comprobado = verificar_ingreso(administrador, clave_admin)
        if comprobado["rol"] != idn.ROL_ADMIN:
            raise idn.ErrorIdentidad("VERIFICACION_FALLIDA", "el administrador no quedó con su rol")
        hechos.append("INGRESO_ADMINISTRADOR_VERIFICADO")
    registro = idn.leer_registro(ctx)
    return {"resultado": "PREPARADO", "hechos": hechos, "exigir_identidad": registro.get("exigir_identidad") is True,
            "administrador": administrador, "propietario": propietario, "registro": str(idn.ruta_registro(ctx)),
            "plataforma": str(idn.ruta_plataforma(ctx))}


def verificar(args) -> dict:
    _contexto()
    usuario = args.usuario.strip().lower()
    return {"resultado": "CONTRASENA_CORRECTA", **verificar_ingreso(usuario, _leer(f"Contraseña de {usuario}"))}


def _puerta(secreto: str | None) -> int:
    """Código con que la puerta del Motor deja pasar una consulta (sin hacer nada más)."""
    env = {k: v for k, v in os.environ.items() if k != idn.VARIABLE_SESION}
    if secreto:
        env[idn.VARIABLE_SESION] = secreto
    r = subprocess.run([sys.executable, "-B", str(MOTOR / "b1_consulta_cli.py"), "--help"], cwd=MOTOR, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    return r.returncode


def activar(args) -> dict:
    if args.confirmo != CONFIRMAR_ACTIVAR:
        raise Precondicion(f"falta --confirmo {CONFIRMAR_ACTIVAR}")
    if not args.oficina_actualizada:
        raise Precondicion("falta --oficina-actualizada: OFICINA debe tener el Motor y el Desktop con identidad "
                           "antes de activar (si no, su Desktop quedaría sin poder operar)")
    ctx = _contexto()
    registro = idn.leer_registro(ctx)
    if registro.get("exigir_identidad") is True:
        return {"resultado": "YA_ESTABA_ACTIVADA", "administradores_activos": _admins(registro)}
    admins = _admins(registro)
    if not admins:
        raise Precondicion("no hay administrador activo: ejecute primero «preparar»")
    if desktop_admite(Path(args.desktop_asar)) is not True:
        raise Precondicion(f"el Desktop instalado ({args.desktop_asar}) no pide usuario cuando la empresa lo exige: "
                           "instálelo antes de activar")
    if idn.leer_plataforma(ctx) is None:
        raise Precondicion("no existe el propietario de Atlas: sin él no habría recuperación del administrador")
    usuario = (args.usuario or admins[0]).strip().lower()
    clave = _leer(f"Contraseña del administrador de MBT ({usuario})")
    with Sesion(usuario, clave) as sesion:
        if sesion.datos["rol"] != idn.ROL_ADMIN:
            raise idn.ErrorIdentidad("PERMISO_DENEGADO", "sólo el administrador de MBT activa la identidad")
        idn.fijar_exigencia(True, sesion=sesion.datos)
        # Comprobación inmediata con la puerta real: sin sesión se niega y con la del
        # administrador pasa. Si no, se vuelve atrás en el acto.
        sin_sesion = _puerta(None)
        con_sesion = _puerta(sesion.secreto)
        if sin_sesion != idn.SALIDA_DENEGADO or con_sesion != 0:
            idn.fijar_exigencia(False, sesion=sesion.datos)
            raise idn.ErrorIdentidad("ACTIVACION_REVERTIDA",
                                     f"la puerta no respondió como se esperaba (sin sesión {sin_sesion}, con sesión {con_sesion})")
    return {"resultado": "ACTIVADA", "administrador": usuario, "puerta": {"sin_sesion": sin_sesion, "con_sesion": con_sesion},
            "registro": str(idn.ruta_registro(ctx))}


def desactivar(args) -> dict:
    if args.confirmo != CONFIRMAR_DESACTIVAR:
        raise Precondicion(f"falta --confirmo {CONFIRMAR_DESACTIVAR}")
    ctx = _contexto()
    registro = idn.leer_registro(ctx)
    if registro.get("exigir_identidad") is not True:
        return {"resultado": "YA_ESTABA_DESACTIVADA"}
    admins = _admins(registro)
    usuario = (args.usuario or (admins[0] if admins else "")).strip().lower()
    clave = _leer(f"Contraseña del administrador de MBT ({usuario})")
    with Sesion(usuario, clave) as sesion:
        idn.fijar_exigencia(False, sesion=sesion.datos)
    return {"resultado": "DESACTIVADA", "administrador": usuario, "puerta_sin_sesion": _puerta(None)}


def reponer_administrador(args) -> dict:
    """Contraseña del administrador olvidada: el propietario desactiva al anterior
    y crea uno nuevo (no puede restablecer la contraseña de un administrador)."""
    ctx = _contexto()
    registro = idn.leer_registro(ctx)
    plataforma = idn.leer_plataforma(ctx)
    if plataforma is None:
        raise Precondicion("no existe el propietario de Atlas")
    propietario = args.propietario.strip().lower()
    nuevo = args.admin.strip().lower()
    admins = _admins(registro)
    if admins and args.desactivar_anterior not in admins:
        raise Precondicion(f"hay administrador activo ({', '.join(admins)}): indique --desactivar-anterior")
    clave_propietario = _leer(f"Contraseña del propietario de Atlas ({propietario})")
    hash_propietario = next((u.get("password_hash") for u in plataforma.get("usuarios", [])
                             if str(u.get("usuario", "")).lower() == propietario), None)
    hechos = []
    with Sesion(propietario, clave_propietario, plataforma=True) as sesion:
        clave_admin = pedir_nueva("el nuevo administrador de MBT", nuevo, distinta_de=hash_propietario)
        if admins:
            idn.modificar_usuario(args.desactivar_anterior, "desactivar", sesion=sesion.datos)
            hechos.append(f"DESACTIVADO:{args.desactivar_anterior}")
        try:
            idn.crear_usuario(nuevo, args.nombre_admin, idn.ROL_ADMIN, clave_admin, sesion=sesion.datos)
        except idn.ErrorIdentidad as error:
            if hechos:  # el propietario sólo crea sin administrador activo: el orden es obligado
                raise idn.ErrorIdentidad(error.codigo, f"{error.detalle}. {args.desactivar_anterior} ya quedó desactivado: "
                                         "repita reponer-administrador SIN --desactivar-anterior") from error
            raise
        hechos.append(f"CREADO:{nuevo}")
    verificar_ingreso(nuevo, clave_admin)
    hechos.append("INGRESO_VERIFICADO")
    return {"resultado": "ADMINISTRADOR_REPUESTO", "hechos": hechos}


ACCIONES = {"estado": estado, "preparar": preparar, "verificar": verificar, "activar": activar,
            "desactivar": desactivar, "reponer-administrador": reponer_administrador}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("accion", choices=sorted(ACCIONES))
    p.add_argument("--propietario", default="propietario.atlas")
    p.add_argument("--nombre-propietario", default="Propietario de Atlas")
    p.add_argument("--admin", default="admin.mbt")
    p.add_argument("--nombre-admin", default="Administrador MBT")
    p.add_argument("--usuario", default=None)
    p.add_argument("--desactivar-anterior", default=None)
    p.add_argument("--confirmo", default="")
    p.add_argument("--oficina-actualizada", action="store_true")
    p.add_argument("--desktop-asar", default=str(ASAR_INSTALADO))
    args = p.parse_args(argv)
    if args.accion == "verificar" and not args.usuario:
        args.usuario = "admin.mbt"
    try:
        salida, codigo = ACCIONES[args.accion](args), SALIDA_OK
    except Precondicion as error:
        salida, codigo = {"resultado": "PRECONDICION", "detalle": str(error)}, SALIDA_PRECONDICION
    except idn.ErrorIdentidad as error:
        if error.codigo == "PRIORIDAD_OTRO_EQUIPO":
            error.detalle = ("el otro equipo escribió hace poco y tiene prioridad (hasta 10 minutos): no se escribió nada; "
                             "repita en unos minutos. Conviene administrar usuarios siempre desde el mismo equipo")
        denegado = error.codigo in ("CREDENCIALES_INVALIDAS", "DEMASIADOS_INTENTOS", "PERMISO_DENEGADO", "SIN_SESION",
                                    "SESION_INVALIDA", "SESION_EXPIRADA", "SESION_REVOCADA")
        salida = {"resultado": "DENEGADO" if denegado else "RECHAZADO", "codigo": error.codigo, "detalle": error.detalle}
        codigo = idn.SALIDA_DENEGADO if denegado else SALIDA_RECHAZO
    print(json.dumps(salida, ensure_ascii=False))
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
