"""Alta de un chofer y de su credencial Mobile local, bajo el escritor oficial.

MBT por defecto. Otra empresa: el proceso corre con el entorno de esa empresa
(``ATLAS_EMPRESA_ID``...; lo arma ``alta_empresa.py``) y ``--empresa`` es su
``cloud_id``, el de su marca.

Uso (consola interactiva; la contraseña se pide con getpass, nunca por argumento):

  python alta_chofer_mobile.py --raiz-atlas "G:\\Mi unidad\\Atlas" \\
      --usuario raimundo.pineda --rut 11.640.500-8 --nombre "RAIMUNDO PINEDA" --solo-validar
  python alta_chofer_mobile.py ... (sin --solo-validar)        # pide contraseña y escribe

Escribe SOLO dos registros nuevos, nunca reemplaza uno existente:
  * catalogos_privados/choferes.json        <rut>     = {"nombre", "activo": true}
  * catalogos_privados/usuarios_mobile.json <usuario> = {"chofer_id", "password_hash"}

``--solo-chofer`` (sin ``--usuario`` ni contraseña) registra sólo el chofer y su
ficha documental: la cuenta Mobile la crea después el administrador de la
empresa desde Atlas Desktop, en Cloud (D1 es la autoridad de esas cuentas), y
este procedimiento no deja una credencial local paralela.
Chofer nuevo con ``--tracto``/``--rampla`` o ``--camion-rigido`` (Atlas Desktop, Catálogos › Choferes;
el camión rígido va solo, sin rampla):
en el MISMO turno, después de la ficha, asocia cada vehículo con la acción
oficial ``CHOFER_ASIGNAR_VEHICULO`` (preview + ejecución, evidencia append-only,
auditoría del registro de acciones). Sólo vehículos existentes CONFIRMADOS y
ACTIVOS del tipo indicado; se validan antes de escribir nada. Con identidad
exigida el actor auditable es la persona de la sesión (``--actor`` es la
etiqueta declarada, como en el resto de Desktop).
No toca otras cuentas. La escritura ocurre con el mismo
escritor que PULL, Desktop y mantenimiento (lease Cloud o equipo único): turno
local + lease + custodia, que al cerrar confirma el estado en Cloud. La
publicación en D1 es un paso aparte (Atlas-Mobile-Cloud/scripts/
migrar_usuario_mobile_cloud.py), que vuelve a pedir la contraseña.

Salida: una línea JSON sin contraseña ni hash. Códigos: 0 alta aplicada o
validación correcta, 2 datos inválidos/duplicados, 3 escritor ocupado tras la
espera acotada, 4 sin escritor o estado no verificable (no se escribió nada).
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from atlas_core.aislamiento_empresas import (  # noqa: F401
    CARPETA_EMPRESAS, CLOUD_MBT, EMPRESA_MBT, ErrorAislamiento, contexto_desde_entorno, empresa_de_raiz)
from atlas_core.almacenamiento_portable import escribir_json_atomico, resolver_raiz_atlas
from atlas_core.catalogos import normalizar_rut
from atlas_core.mobile import hash_password, verificar_password
from atlas_core.validadores import EstadoValidacion, validar_rut_chileno

SALIDA_OK, SALIDA_DATOS, SALIDA_OCUPADO, SALIDA_SIN_ESCRITOR = 0, 2, 3, 4
LARGO_MINIMO_PASSWORD = 8  # mismo mínimo que crear_usuario_mobile.py
LARGO_MAXIMO_PASSWORD = 128
# Mismo contrato que desktop_operacion._adquirir_con_espera (no se importa: ese
# módulo instala su propia guardia al cargarse). Sólo se reintenta mientras el
# árbitro responde "ocupado"; Cloud caído o credencial inválida no se reintentan.
ESPERA_ESCRITOR_OCUPADO_SEGUNDOS = 150
INTERVALO_ESCRITOR_OCUPADO_SEGUNDOS = 5
_USUARIO = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*$")  # subconjunto del SEGURO de Cloud
_NOMBRE = re.compile(r"^[A-ZÁÉÍÓÚÜÑ]+(?: [A-ZÁÉÍÓÚÜÑ]+)+$")


class ErrorAlta(Exception):
    def __init__(self, codigo: str, detalle: str, salida: int = SALIDA_DATOS) -> None:
        super().__init__(detalle)
        self.codigo, self.detalle, self.salida = codigo, detalle, salida


def _sin_acentos(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto)
    return " ".join("".join(c for c in base if not unicodedata.combining(c)).upper().split())


def _rutas(raiz: Path) -> tuple[Path, Path]:
    carpeta = raiz / "catalogos_privados"
    return carpeta / "choferes.json", carpeta / "usuarios_mobile.json"


def _leer(ruta: Path) -> dict:
    if not ruta.is_file():
        raise ErrorAlta("CATALOGO_AUSENTE", f"No existe {ruta.name} en la raíz indicada; no se crea uno nuevo.", SALIDA_SIN_ESCRITOR)
    contenido = json.loads(ruta.read_text(encoding="utf-8-sig"))
    if not isinstance(contenido, dict):
        raise ErrorAlta("CATALOGO_INVALIDO", f"{ruta.name} no es un objeto JSON.", SALIDA_SIN_ESCRITOR)
    return contenido


def normalizar_datos(*, usuario: str, rut: str, nombre: str, sin_usuario: bool = False) -> dict[str, str]:
    usuario = str(usuario or "").strip()
    if sin_usuario:
        if usuario:
            raise ErrorAlta("USUARIO_INVALIDO", "Con --solo-chofer no se indica usuario: la cuenta Mobile la crea el administrador.")
    elif len(usuario) > 64 or not _USUARIO.fullmatch(usuario):
        raise ErrorAlta("USUARIO_INVALIDO", "Usuario inválido: minúsculas, números y . _ - (p. ej. raimundo.pineda).")
    texto_rut = str(rut or "").strip()
    if "-" not in texto_rut and len(texto_rut) > 1:
        texto_rut = f"{texto_rut[:-1]}-{texto_rut[-1]}"
    resultado = validar_rut_chileno(texto_rut)
    if resultado.estado != EstadoValidacion.VALIDO:
        raise ErrorAlta("RUT_INVALIDO", "RUT inválido o con dígito verificador incorrecto.")
    nombre = " ".join(str(nombre or "").split()).upper()
    if len(nombre) > 80 or not _NOMBRE.fullmatch(nombre):
        raise ErrorAlta("NOMBRE_INVALIDO", "Nombre inválido: al menos nombre y apellido, sólo letras.")
    return {"usuario": usuario, "rut": normalizar_rut(resultado.valor), "nombre": nombre}


def validar_empresa(raiz: Path, empresa: str = "") -> str:
    """MBT: como siempre, su raíz y ``CLOUD_MBT``. Otra empresa: el proceso debe
    ser de ESA empresa (su entorno), ``raiz`` su raíz y ``empresa`` su ``cloud_id``.
    Sin ``empresa`` explícita (Atlas Desktop), es la de la raíz: ``CLOUD_MBT`` o
    el ``cloud_id`` de la marca de la empresa del proceso. Devuelve la empresa Cloud."""
    if empresa_de_raiz(raiz) == EMPRESA_MBT:
        if empresa not in ("", CLOUD_MBT):
            raise ErrorAlta("EMPRESA_NO_SOPORTADA",
                            f"La raíz de MBT sólo admite la empresa Cloud {CLOUD_MBT!r}.")
        return CLOUD_MBT
    try:
        contexto = contexto_desde_entorno()
    except ErrorAislamiento as error:
        raise ErrorAlta("EMPRESA_NO_SOPORTADA", f"Proceso sin la empresa de la raíz: {error.codigo}.") from error
    if (contexto.empresa_id != empresa_de_raiz(raiz) or os.path.normcase(os.path.realpath(contexto.raiz))
            != os.path.normcase(os.path.realpath(raiz)) or not contexto.cloud_id or empresa not in ("", contexto.cloud_id)):
        raise ErrorAlta("EMPRESA_NO_SOPORTADA",
                        f"La raíz pertenece a {contexto.empresa_id!r} (Cloud {contexto.cloud_id!r}), no a {empresa!r}.")
    return contexto.cloud_id


def comprobar_duplicados(datos: dict[str, str], choferes: dict, usuarios: dict, *, existente: bool = False) -> str:
    """Rechaza cualquier coincidencia: el alta nunca reemplaza ni fusiona.

    Chofer nuevo: el RUT y el nombre no pueden existir en el catálogo.
    Chofer existente: debe haber exactamente un registro activo con ese RUT y
    ese nombre (sin acentos), y ningún otro registro con el mismo nombre.
    Devuelve el `chofer_id` (clave exacta del catálogo) para la credencial."""
    rut, usuario, nombre = datos["rut"], datos["usuario"], _sin_acentos(datos["nombre"])
    propios = [clave for clave in choferes if normalizar_rut(clave) == rut]
    if existente:
        if len(propios) != 1:
            raise ErrorAlta("CHOFER_NO_ENCONTRADO" if not propios else "RUT_AMBIGUO",
                            "El RUT no corresponde a exactamente un chofer del catálogo.")
        registro = choferes[propios[0]] if isinstance(choferes[propios[0]], dict) else {}
        if registro.get("activo") is not True:
            raise ErrorAlta("CHOFER_INACTIVO", "El chofer del catálogo no está activo.")
        if _sin_acentos(str(registro.get("nombre", ""))) != nombre:
            raise ErrorAlta("NOMBRE_NO_COINCIDE", "El nombre no coincide con el del catálogo para ese RUT.")
    elif propios:
        raise ErrorAlta("RUT_DUPLICADO", "El RUT ya existe en el catálogo de choferes.")
    for clave, registro in choferes.items():
        if clave in propios and existente:
            continue
        registro = registro if isinstance(registro, dict) else {}
        nombres = [registro.get("nombre", "")] + list(registro.get("aliases") or [])
        if any(isinstance(n, str) and _sin_acentos(n) == nombre for n in nombres):
            raise ErrorAlta("NOMBRE_DUPLICADO", f"El nombre ya existe en el catálogo con otro identificador ({clave}).")
    cuentas = usuarios.get("usuarios")
    if not isinstance(cuentas, dict):
        raise ErrorAlta("CATALOGO_INVALIDO", "usuarios_mobile.json no tiene la sección 'usuarios'.", SALIDA_SIN_ESCRITOR)
    if usuario and any(u.casefold() == usuario.casefold() for u in cuentas):
        raise ErrorAlta("USUARIO_DUPLICADO", "El usuario Mobile ya existe.")
    for nombre_cuenta, cuenta in cuentas.items():
        if isinstance(cuenta, dict) and normalizar_rut(str(cuenta.get("chofer_id", ""))) == rut:
            raise ErrorAlta("CUENTA_DUPLICADA", f"El RUT ya tiene la cuenta Mobile {nombre_cuenta!r}.")
    return propios[0] if existente else rut


def normalizar_vehiculos(tracto: str = "", rampla: str = "", camion_rigido: str = "") -> dict[str, str]:
    """``{"tracto": PATENTE, "rampla": PATENTE}`` o ``{"camion_rigido": PATENTE}`` con las indicadas
    (patente canónica). Un camión rígido circula sin tracto ni rampla."""
    from atlas_core.catalogo_vehiculos import normalizar_patente_vehiculo
    if str(camion_rigido or "").strip() and (str(tracto or "").strip() or str(rampla or "").strip()):
        raise ErrorAlta("COMBINACION_INCOMPATIBLE", "Un camión rígido se asigna solo: sin tracto ni rampla.")
    vehiculos = {}
    for rol, valor in (("tracto", tracto), ("rampla", rampla), ("camion_rigido", camion_rigido)):
        texto = str(valor or "").strip()
        if not texto:
            continue
        patente = normalizar_patente_vehiculo(re.sub(r"[\s.\-]", "", texto))
        if not re.fullmatch(r"[A-Z0-9]{4,8}", patente):
            raise ErrorAlta("PATENTE_INVALIDA", f"Patente de {rol} inválida.")
        vehiculos[rol] = patente
    return vehiculos


def comprobar_vehiculos(raiz: Path, vehiculos: dict[str, str], rut: str = "") -> dict[str, dict]:
    """Cada patente debe ser un vehículo existente CONFIRMADO y ACTIVO de su tipo
    (la misma revisión que ``CHOFER_ASIGNAR_VEHICULO``): el alta no crea vehículos.
    Un tracto heredado sin confirmar puede elegirse como camión rígido: se confirma
    su tipo al asignarlo. Devuelve la revisión de cada rol."""
    if not vehiculos:
        return {}
    from atlas_core.asignacion_vehiculos import ErrorAsignacion, revisar_asignacion
    from atlas_core.catalogo_vehiculos import cargar_catalogo_vehiculos
    try:
        catalogo = cargar_catalogo_vehiculos(raiz / "catalogos_privados" / "vehiculos.json")
    except Exception as error:  # noqa: BLE001 - ausente o ilegible: no hay vehículo que asignar
        raise ErrorAlta("VEHICULOS_NO_DISPONIBLES", "No se pudo leer el catálogo de vehículos; no se escribió nada.",
                        SALIDA_SIN_ESCRITOR) from error
    revisiones = {}
    for rol, patente in vehiculos.items():
        try:
            revisiones[rol] = revisar_asignacion(catalogo.vehiculos, rut=rut, patente=patente, rol=rol)
        except ErrorAsignacion as error:
            raise ErrorAlta(error.codigo, error.detalle) from error
    return revisiones


class _EscritorDelAlta:
    """El escritor que el alta ya tiene: la acción lo usa, nunca lo pide ni lo suelta."""

    def __init__(self, escritor) -> None:
        self._escritor = escritor

    @property
    def vigente(self) -> bool:
        return bool(self._escritor.vigente)

    def adquirir(self) -> bool:
        return self.vigente

    def cerrar(self) -> None:
        pass


def asignar_vehiculos(raiz: Path, chofer_id: str, vehiculos: dict[str, str], escritor, actor: str) -> dict[str, dict]:
    """Bajo el escritor del alta: ``CHOFER_ASIGNAR_VEHICULO`` por la capa oficial,
    con preview y ejecución confirmada por la persona (``actor``)."""
    from atlas_core.acciones_operacionales import CapaAccionesOperacionales
    capa = CapaAccionesOperacionales(raiz, fabrica_escritor=lambda: _EscritorDelAlta(escritor))
    hechos: dict[str, dict] = {}
    for rol, patente in vehiculos.items():
        _exigir_vigente(escritor)
        preview = capa.previsualizar("CHOFER_ASIGNAR_VEHICULO", {"chofer": chofer_id, "patente": patente, "rol": rol},
                                     actor=actor, referencia=f"ALTA_CHOFER:{chofer_id}")
        if preview.get("estado") == "SIN_CAMBIOS":
            hechos[rol] = {"patente": patente, "estado": "SIN_CAMBIOS"}
            continue
        if preview.get("estado") != "PREVIEW" or not preview.get("token"):
            raise ErrorAlta("ASIGNACION_PENDIENTE", "El chofer y su ficha quedaron registrados; falta asignar " + f"{rol} {patente}: {preview.get('codigo')} {preview.get('mensaje', '')}".strip(),
                            SALIDA_SIN_ESCRITOR)
        resultado = capa.ejecutar(str(preview["token"]), actor=actor, confirmado_por=actor,
                                  accion_esperada="CHOFER_ASIGNAR_VEHICULO")
        if resultado.get("estado") != "APLICADA":
            raise ErrorAlta("ASIGNACION_PENDIENTE", "El chofer y su ficha quedaron registrados; falta asignar " + f"{rol} {patente}: {resultado.get('codigo')} {resultado.get('mensaje', '')}".strip(),
                            SALIDA_SIN_ESCRITOR)
        hechos[rol] = {"patente": patente, "estado": "APLICADA", "token": preview["token"]}
    return hechos


def actor_alta(declarado: str) -> str:
    """Persona identificada (``<empresa>:<usuario>``) si la empresa exige identidad; si no, el declarado."""
    try:
        from atlas_core.identidad import actor_operacion
    except Exception:  # noqa: BLE001 - Motor sin identidad: como siempre
        return declarado
    return actor_operacion(declarado)


def pedir_password(usuario: str, pedir: Callable[[str], str] = getpass.getpass) -> str:
    password = pedir(f"Contraseña inicial de {usuario} (no se muestra): ")
    if not (LARGO_MINIMO_PASSWORD <= len(password) <= LARGO_MAXIMO_PASSWORD):
        raise ErrorAlta("PASSWORD_INVALIDA", f"La contraseña debe tener entre {LARGO_MINIMO_PASSWORD} y {LARGO_MAXIMO_PASSWORD} caracteres.")
    if password != password.strip():
        raise ErrorAlta("PASSWORD_INVALIDA", "La contraseña no puede empezar ni terminar con espacios.")
    if password.casefold() == usuario.casefold():
        raise ErrorAlta("PASSWORD_INVALIDA", "La contraseña no puede ser igual al usuario.")
    if pedir("Repita la contraseña: ") != password:
        raise ErrorAlta("PASSWORD_NO_COINCIDE", "Las contraseñas no coinciden. No se escribió nada.")
    return password


def escritor_oficial(raiz: Path):
    """El mismo escritor que PULL, Desktop y mantenimiento: equipo único o lease Cloud con custodia."""
    from atlas_core.escritor_operativo import lease_desde_entorno
    from atlas_core.exclusividad_equipo import EscritorEquipoUnico, politica_equipo_unico
    return EscritorEquipoUnico(raiz) if politica_equipo_unico(raiz) else lease_desde_entorno(raiz=raiz)


def adquirir_con_espera(escritor, *, espera=ESPERA_ESCRITOR_OCUPADO_SEGUNDOS, intervalo=INTERVALO_ESCRITOR_OCUPADO_SEGUNDOS,
                        reloj=time.monotonic, dormir=time.sleep) -> bool:
    limite = reloj() + espera
    while not escritor.adquirir():
        if not getattr(escritor, "ocupado", False) or reloj() >= limite:
            return False
        dormir(intervalo)
    return bool(escritor.vigente)


def _exigir_vigente(escritor) -> None:
    if not escritor.vigente:
        raise ErrorAlta("ESCRITOR_PERDIDO", "Se perdió la exclusividad del escritor antes de escribir.", SALIDA_SIN_ESCRITOR)


def aplicar_alta(raiz: Path, datos: dict[str, str], password_hash: str | None, escritor, *, existente: bool = False,
                 actor: str = "ALTA_CHOFER") -> str:
    """Con el escritor vigente: relee, revalida y agrega los registros.
    Chofer existente: sólo la credencial; el catálogo de choferes no se escribe.
    Sin ``password_hash`` (``--solo-chofer``): sólo el chofer y su ficha; ninguna credencial.
    Si falla la credencial de un chofer nuevo, el chofer se retira (mismo turno)."""
    ruta_choferes, ruta_usuarios = _rutas(raiz)
    choferes, usuarios = _leer(ruta_choferes), _leer(ruta_usuarios)
    # El estado pudo cambiar al alinear la custodia.
    chofer_id = comprobar_duplicados(datos, choferes, usuarios, existente=existente)
    nuevos_usuarios = {**usuarios, "usuarios": {**usuarios["usuarios"],
                                               datos["usuario"]: {"chofer_id": chofer_id, "password_hash": password_hash}}}
    _exigir_vigente(escritor)
    if not existente:
        from atlas_core.fichas_choferes import EMPRESA_ACTUAL, leer_almacen, preparar_ficha_selectiva
        catalogo_propuesto = {**choferes, chofer_id: {"nombre": datos["nombre"], "activo": True}}
        # Rechaza antes de escribir si la identidad documental es ambigua.
        preparar_ficha_selectiva(leer_almacen(raiz, empresa=EMPRESA_ACTUAL), catalogo_propuesto,
                                 empresa=EMPRESA_ACTUAL, referencia=chofer_id, actor=actor)
        escribir_json_atomico(ruta_choferes, catalogo_propuesto)
    try:
        _exigir_vigente(escritor)
        if password_hash is not None:
            escribir_json_atomico(ruta_usuarios, nuevos_usuarios)
    except BaseException:
        if not existente and escritor.vigente:
            escribir_json_atomico(ruta_choferes, choferes)
        raise
    if not existente:
        from atlas_core.fichas_choferes import inicializar_ficha_selectiva_en_turno
        try:
            inicializar_ficha_selectiva_en_turno(raiz, empresa=EMPRESA_ACTUAL, actor=actor,
                                                 referencia=chofer_id, comprobar=lambda: _exigir_vigente(escritor))
        except Exception as error:
            # Los dos registros anteriores ya fueron publicados. Se informa la
            # aplicacion parcial para reparar por la operacion selectiva idempotente.
            raise ErrorAlta('FICHA_DOCUMENTAL_PENDIENTE',
                            'El chofer y la cuenta fueron creados; falta su ficha documental. '
                            'Use la inicializacion selectiva antes de continuar: ' + str(error),
                            SALIDA_SIN_ESCRITOR) from error
    return chofer_id


def verificar_alta(raiz: Path, datos: dict[str, str], password: str | None,
                   choferes_antes: dict, usuarios_antes: dict, *, chofer_id: str | None = None,
                   existente: bool = False, solo_chofer: bool = False) -> dict[str, bool]:
    chofer_id = chofer_id or datos["rut"]
    ruta_choferes, ruta_usuarios = _rutas(raiz)
    choferes, usuarios = _leer(ruta_choferes), _leer(ruta_usuarios)
    cuentas = usuarios.get("usuarios", {})
    cuenta = cuentas.get(datos["usuario"], {})
    resultado = {
        "chofer_registrado": (choferes == choferes_antes and chofer_id in choferes) if existente
        else choferes.get(chofer_id) == {"nombre": datos["nombre"], "activo": True},
        "credencial_local": usuarios == usuarios_antes if solo_chofer
        else cuenta.get("chofer_id") == chofer_id
        and (password is None or verificar_password(password, str(cuenta.get("password_hash", "")))),
        "otros_choferes_intactos": {k: v for k, v in choferes.items() if existente or k != chofer_id} == choferes_antes,
        "otras_cuentas_intactas": {k: v for k, v in cuentas.items() if k != datos["usuario"]} == usuarios_antes.get("usuarios")
        and {k: v for k, v in usuarios.items() if k != "usuarios"} == {k: v for k, v in usuarios_antes.items() if k != "usuarios"},
    }
    return resultado


def ejecutar(raiz: Path, *, usuario: str, rut: str, nombre: str, empresa: str = "", solo_validar: bool = False,
             existente: bool = False, pedir: Callable[[str], str] = getpass.getpass, fabrica_escritor=escritor_oficial,
             adquirir: Callable = adquirir_con_espera, solo_chofer: bool = False, tracto: str = "", rampla: str = "",
             camion_rigido: str = "", actor: str = "ALTA_CHOFER") -> dict:
    raiz = Path(raiz)
    if solo_chofer and existente:
        raise ErrorAlta("OPCIONES_INCOMPATIBLES", "--solo-chofer registra un chofer nuevo; no se combina con --chofer-existente.")
    vehiculos = normalizar_vehiculos(tracto, rampla, camion_rigido)
    if vehiculos and existente:
        raise ErrorAlta("OPCIONES_INCOMPATIBLES", "--tracto/--rampla/--camion-rigido sólo acompañan el alta de un chofer nuevo.")
    actor = actor_alta(actor)
    datos = normalizar_datos(usuario=usuario, rut=rut, nombre=nombre, sin_usuario=solo_chofer)
    empresa = validar_empresa(raiz, empresa)
    ruta_choferes, ruta_usuarios = _rutas(raiz)
    choferes, usuarios = _leer(ruta_choferes), _leer(ruta_usuarios)
    chofer_id = comprobar_duplicados(datos, choferes, usuarios, existente=existente)
    revisiones = comprobar_vehiculos(raiz, vehiculos, normalizar_rut(chofer_id))
    reclasificados = sorted(r["patente"] for r in revisiones.values() if r["reclasificar"])
    resumen = {"usuario": datos["usuario"], "chofer_id": chofer_id, "nombre": datos["nombre"], "empresa_cloud": empresa,
               "modo": "SOLO_CHOFER" if solo_chofer else "CHOFER_EXISTENTE" if existente else "CHOFER_NUEVO",
               **({"vehiculos": vehiculos} if vehiculos else {}),
               **({"confirmar_camion_rigido": reclasificados} if reclasificados else {})}
    if solo_validar:
        return {**resumen, "resultado": "VALIDO_SIN_ESCRIBIR"}
    password = None if solo_chofer else pedir_password(datos["usuario"], pedir)
    try:
        password_hash = None if solo_chofer else hash_password(password)
        escritor = fabrica_escritor(raiz)
        if escritor is None:
            raise ErrorAlta("SIN_ESCRITOR_CONFIGURADO", "No hay escritor configurado (falta ATLAS_CLOUD_MOTOR_TOKEN o política de equipo único).",
                            SALIDA_SIN_ESCRITOR)
        with escritor:
            if not adquirir(escritor):
                motivo = getattr(escritor, "motivo", "") or ("ESCRITOR_OCUPADO" if getattr(escritor, "ocupado", False) else "ESCRITOR_NO_ADQUIRIDO")
                ocupado = motivo in ("ESCRITOR_OCUPADO", "ESCRITOR_LOCAL_OCUPADO") or getattr(escritor, "ocupado", False)
                raise ErrorAlta(motivo, "No se obtuvo el escritor; no se escribió nada.", SALIDA_OCUPADO if ocupado else SALIDA_SIN_ESCRITOR)
            choferes, usuarios = _leer(ruta_choferes), _leer(ruta_usuarios)
            comprobar_vehiculos(raiz, vehiculos, normalizar_rut(chofer_id))  # bajo el turno: el catálogo pudo cambiar al alinear
            chofer_id = aplicar_alta(raiz, datos, password_hash, escritor, existente=existente, actor=actor)
            verificacion = verificar_alta(raiz, datos, password, choferes, usuarios, chofer_id=chofer_id, existente=existente,
                                          solo_chofer=solo_chofer)
            if not all(verificacion.values()):
                raise ErrorAlta("VERIFICACION_FALLIDA", f"Verificación posterior incompleta: {verificacion}", SALIDA_SIN_ESCRITOR)
            asignados = asignar_vehiculos(raiz, chofer_id, vehiculos, escritor, actor) if vehiculos else {}
        # El cierre del escritor (fin del with) confirma la custodia en Cloud.
        if not all(verificacion.values()):
            raise ErrorAlta("VERIFICACION_FALLIDA", f"Verificación posterior incompleta: {verificacion}", SALIDA_SIN_ESCRITOR)
        return {**resumen, "resultado": "ALTA_APLICADA", "verificacion": verificacion, "actor": actor,
                **({"asignaciones": asignados} if vehiculos else {})}
    finally:
        password = None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raiz-atlas", required=True)
    parser.add_argument("--usuario", default="")
    parser.add_argument("--rut", required=True, help="RUT con dígito verificador (11.640.500-8)")
    parser.add_argument("--nombre", required=True)
    parser.add_argument("--empresa", default="",
                        help=f"identificador Cloud de la empresa (MBT: {CLOUD_MBT}); omitido, el de la empresa de la raíz")
    parser.add_argument("--password-stdin", action="store_true",
                        help="lee la contraseña de la primera línea de stdin (la usa alta_empresa.py; nunca por argumento)")
    parser.add_argument("--solo-validar", action="store_true", help="valida datos y duplicados sin pedir contraseña ni escribir")
    parser.add_argument("--chofer-existente", action="store_true",
                        help="el chofer ya está activo en el catálogo: sólo se crea la credencial (no escribe choferes.json)")
    parser.add_argument("--tracto", default="", help="patente de un tracto CONFIRMADO y ACTIVO a asignar al chofer nuevo")
    parser.add_argument("--rampla", default="", help="patente de una rampla (carro) CONFIRMADA y ACTIVA a asignar al chofer nuevo")
    parser.add_argument("--camion-rigido", default="",
                        help="patente de un camión rígido (sin rampla) a asignar al chofer nuevo; no se combina con "
                             "--tracto/--rampla. Un tracto heredado sin confirmar queda confirmado como camión rígido")
    parser.add_argument("--actor", default="ALTA_CHOFER",
                        help="etiqueta declarada; con identidad exigida se registra la persona de la sesión")
    parser.add_argument("--solo-chofer", action="store_true",
                        help="registra sólo el chofer y su ficha (sin usuario ni contraseña): la cuenta Mobile la crea el "
                             "administrador desde Atlas Desktop")
    args = parser.parse_args(argv)
    if not args.solo_chofer and not args.usuario:
        parser.error("--usuario es obligatorio salvo con --solo-chofer")
    fecha = datetime.now(timezone.utc).isoformat(timespec="seconds")
    opciones = {}
    if args.password_stdin and not args.solo_validar and not args.solo_chofer:
        leida = sys.stdin.readline().rstrip("\r\n")
        opciones["pedir"] = lambda _texto: leida  # la misma para "repita"
    try:
        resultado = ejecutar(resolver_raiz_atlas(args.raiz_atlas), usuario=args.usuario, rut=args.rut, nombre=args.nombre,
                             empresa=args.empresa, solo_validar=args.solo_validar, existente=args.chofer_existente,
                             solo_chofer=args.solo_chofer, tracto=args.tracto, rampla=args.rampla,
                             camion_rigido=args.camion_rigido, actor=args.actor,
                             **opciones)
        salida = SALIDA_OK
    except ErrorAlta as error:
        resultado, salida = {"resultado": "RECHAZADO", "codigo": error.codigo, "detalle": error.detalle}, error.salida
    except KeyboardInterrupt:
        resultado, salida = {"resultado": "CANCELADO", "codigo": "CANCELADO"}, SALIDA_SIN_ESCRITOR
    except Exception as error:  # noqa: BLE001 - sin traza: sólo el tipo, nunca valores locales
        resultado = {"resultado": "ERROR", "codigo": "ERROR_INESPERADO", "detalle": f"{type(error).__name__}: {error}"}
        salida = SALIDA_SIN_ESCRITOR
    print(json.dumps({"fecha": fecha, **resultado}, ensure_ascii=False))
    return salida


if __name__ == "__main__":
    sys.exit(main())
