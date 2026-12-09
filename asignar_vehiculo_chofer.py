"""Asigna un vehículo a un chofer existente, bajo el escritor oficial.

Lo usa Atlas Desktop (ficha del chofer › «Asignar vehículo») como proceso propio
del Motor con la sesión de la persona (``ATLAS_SESION``): la puerta de identidad
exige ``usuarios.gestionar`` (sólo el administrador de la empresa).

  python asignar_vehiculo_chofer.py --raiz-atlas "G:\\Mi unidad\\Atlas" --chofer 186111370 --patente BKYK63 --rol camion_rigido --solo-validar
  python asignar_vehiculo_chofer.py --raiz-atlas "G:\\Mi unidad\\Atlas" --chofer 186111370 --patente BKYK63 --rol camion_rigido
  python asignar_vehiculo_chofer.py --raiz-atlas "G:\\Mi unidad\\Atlas" --chofer 186111370 --patente BKYK63 --desasignar --solo-validar

Roles: ``tracto``, ``rampla`` o ``camion_rigido`` (sin rampla). La revisión
(``atlas_core.asignacion_vehiculos``) exige un vehículo CONFIRMADO y ACTIVO del
tipo del rol e impide combinaciones incompatibles (un camión rígido no convive
con tracto ni rampla). Un tracto heredado del catálogo antiguo que nadie
confirmó puede asignarse como camión rígido: queda confirmado como tal.

``--desasignar`` (09/12/2026) retira la asignación vigente de esa patente a ese
chofer con la acción oficial ``CHOFER_DESASIGNAR_VEHICULO`` (sin ``--rol``):
evidencia append-only, el vehículo sigue activo y queda disponible, el chofer
puede quedar sin vehículo y las guías del periodo asignado conservan su equipo.

``--solo-validar`` revisa sin pedir el escritor ni escribir nada (tampoco el
registro de previews). Sin él: escritor oficial (turno local + lease Cloud +
custodia, el mismo del PULL y de Desktop), revisión bajo el turno y la acción
oficial ``CHOFER_ASIGNAR_VEHICULO`` (preview + ejecución confirmada por la
persona, auditoría del registro de acciones, evidencia CONFIRMACION_HUMANA
append-only en el vehículo).

Salida: una línea JSON. Códigos: 0 asignación aplicada o revisión correcta, 2
datos rechazados, 3 escritor ocupado tras la espera acotada, 4 sin escritor, sin
permiso o estado no verificable (no se escribió nada).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from alta_chofer_mobile import (
    SALIDA_DATOS, SALIDA_OCUPADO, SALIDA_OK, SALIDA_SIN_ESCRITOR, ErrorAlta, _EscritorDelAlta, _exigir_vigente,
    actor_alta, adquirir_con_espera, escritor_oficial, validar_empresa)
from atlas_core.almacenamiento_portable import resolver_raiz_atlas

ACCION = "CHOFER_ASIGNAR_VEHICULO"
ACCION_DESASIGNAR = "CHOFER_DESASIGNAR_VEHICULO"
REFERENCIA = "ASIGNACION_VEHICULO_DESKTOP"
REFERENCIA_DESASIGNAR = "DESASIGNACION_VEHICULO_DESKTOP"
_SIN_ESCRITURA = {"PERMISO_DENEGADO", "ESCRITOR_NO_DISPONIBLE", "SESION_OCUPADA", "ESTADO_ILEGIBLE",
                  "VEHICULOS_NO_DISPONIBLES", "CATALOGO_INVALIDO", "PUBLICACION_INCOMPLETA"}


def _rutas(raiz: Path) -> tuple[Path, Path]:
    carpeta = raiz / "catalogos_privados"
    return carpeta / "choferes.json", carpeta / "vehiculos.json"


def _leer(raiz: Path, chofer: str, patente: str, *, exigir_activo: bool = True):
    """``(choferes, catálogo, clave, registro, rut, patente_canónica)``. Nunca escribe."""
    from atlas_core.catalogo_vehiculos import cargar_catalogo_vehiculos, normalizar_patente_vehiculo
    from atlas_core.catalogos import normalizar_rut, rut_canonico_de_registro_chofer
    ruta_choferes, ruta_vehiculos = _rutas(raiz)
    try:
        choferes = json.loads(ruta_choferes.read_text(encoding="utf-8-sig"))
        catalogo = cargar_catalogo_vehiculos(ruta_vehiculos)
    except Exception as error:  # noqa: BLE001 - ausente o ilegible: no hay nada que asignar
        raise ErrorAlta("VEHICULOS_NO_DISPONIBLES", "No se pudieron leer los catálogos; no se escribió nada.",
                        SALIDA_SIN_ESCRITOR) from error
    if not isinstance(choferes, dict):
        raise ErrorAlta("CATALOGO_INVALIDO", "choferes.json no es un catálogo válido.", SALIDA_SIN_ESCRITOR)
    buscado = normalizar_rut(str(chofer or ""))
    claves = [c for c, r in choferes.items() if c == chofer or (buscado and normalizar_rut(c) == buscado)]
    if len(claves) != 1:
        raise ErrorAlta("CHOFER_NO_ENCONTRADO", "El chofer no está en el catálogo de la empresa.")
    clave, registro = claves[0], choferes[claves[0]]
    if not isinstance(registro, dict) or (exigir_activo and registro.get("activo", True) is not True):
        raise ErrorAlta("CHOFER_INACTIVO", "El chofer está inactivo; actívelo antes de asignarle un vehículo.")
    rut = normalizar_rut(rut_canonico_de_registro_chofer(clave, registro) or "")
    if not rut:
        raise ErrorAlta("CHOFER_SIN_RUT", "El chofer no tiene RUT en el catálogo.")
    patente_canonica = normalizar_patente_vehiculo("".join(str(patente or "").split()).replace("-", "").replace(".", ""))
    return choferes, catalogo, clave, registro, rut, patente_canonica


def revisar(raiz: Path, chofer: str, patente: str, rol: str) -> dict:
    """Chofer activo de la empresa + revisión pura de la asignación. Nunca escribe."""
    from atlas_core.asignacion_vehiculos import ROLES, TEXTO_ROL, ErrorAsignacion, revisar_asignacion
    from atlas_core.catalogos import normalizar_rut
    rol = str(rol or "").strip().lower()
    if rol not in ROLES:
        raise ErrorAlta("ROL_INVALIDO", "Elija tracto, rampla o camión rígido.")
    choferes, catalogo, clave, registro, rut, patente_canonica = _leer(raiz, chofer, patente)
    try:
        revision = revisar_asignacion(catalogo.vehiculos, rut=rut, patente=patente_canonica, rol=rol)
    except ErrorAsignacion as error:
        raise ErrorAlta(error.codigo, error.detalle) from error
    if revision["sin_cambios"]:
        raise ErrorAlta("ASIGNACION_EXISTENTE", f"{patente_canonica} ya está asignado a este chofer.")
    anterior = ""
    if revision["rut_anterior"]:
        anterior = next((str(r.get("nombre", "")) for c, r in choferes.items()
                         if isinstance(r, dict) and normalizar_rut(c) == revision["rut_anterior"]), "") or revision["rut_anterior"]
    return {"chofer_id": clave, "nombre": str(registro.get("nombre", "")), "rut": rut,
            "patente": revision["patente"], "rol": revision["rol"], "texto_rol": TEXTO_ROL[revision["rol"]],
            "tipo": revision["tipo"], "confirmar_camion_rigido": revision["reclasificar"], "chofer_anterior": anterior}


def revisar_desasignacion(raiz: Path, chofer: str, patente: str) -> dict:
    """Retiro de la asignación vigente (revisión pura). Nunca escribe."""
    from atlas_core.asignacion_vehiculos import TEXTO_ROL, ErrorAsignacion, revisar_desasignacion as revisar_pura
    _choferes, catalogo, clave, registro, rut, patente_canonica = _leer(raiz, chofer, patente, exigir_activo=False)
    try:
        revision = revisar_pura(catalogo.vehiculos, rut=rut, patente=patente_canonica)
    except ErrorAsignacion as error:
        raise ErrorAlta(error.codigo, error.detalle) from error
    return {"chofer_id": clave, "nombre": str(registro.get("nombre", "")), "rut": rut, "operacion": "desasignar",
            "patente": revision["patente"], "rol": revision["rol"], "texto_rol": TEXTO_ROL[revision["rol"]],
            "tipo": revision["tipo"], "quedan": revision["quedan"], "queda_sin_vehiculo": not revision["quedan"]}


def registrar(raiz: Path, revision: dict, escritor, actor: str) -> dict:
    """Bajo el escritor: ``CHOFER_ASIGNAR_VEHICULO`` por la capa oficial."""
    from atlas_core.acciones_operacionales import CapaAccionesOperacionales
    capa = CapaAccionesOperacionales(raiz, fabrica_escritor=lambda: _EscritorDelAlta(escritor))
    _exigir_vigente(escritor)
    if revision.get("operacion") == "desasignar":
        accion = ACCION_DESASIGNAR
        parametros = {"chofer": revision["chofer_id"], "patente": revision["patente"], "referencia": REFERENCIA_DESASIGNAR}
        referencia = f"DESASIGNACION:{revision['chofer_id']}:{revision['patente']}"
    else:
        accion = ACCION
        parametros = {"chofer": revision["chofer_id"], "patente": revision["patente"], "rol": revision["rol"],
                      "referencia": REFERENCIA}
        referencia = f"ASIGNACION:{revision['chofer_id']}:{revision['patente']}"
    preview = capa.previsualizar(accion, parametros, actor=actor, referencia=referencia)
    if preview.get("estado") != "PREVIEW" or not preview.get("token"):
        codigo = str(preview.get("codigo") or preview.get("estado") or "PREVIEW_RECHAZADO")
        raise ErrorAlta(codigo, str(preview.get("mensaje") or "La acción oficial rechazó la asignación; no se escribió nada."),
                        SALIDA_SIN_ESCRITOR if codigo in _SIN_ESCRITURA else SALIDA_DATOS)
    _exigir_vigente(escritor)
    resultado = capa.ejecutar(str(preview["token"]), actor=actor, confirmado_por=actor, accion_esperada=accion)
    if resultado.get("estado") != "APLICADA":
        raise ErrorAlta(str(resultado.get("codigo") or resultado.get("estado") or "NO_APLICADA"),
                        str(resultado.get("mensaje") or "La acción oficial no se aplicó."), SALIDA_SIN_ESCRITOR)
    return {"token": preview["token"], "auditoria_id": resultado.get("auditoria_id")}


def verificar(raiz: Path, revision: dict, antes: dict, actor: str) -> dict[str, bool]:
    from atlas_core.catalogo_vehiculos import cargar_catalogo_vehiculos
    from atlas_core.fichas_choferes import asignaciones_de_chofer
    _, ruta_vehiculos = _rutas(raiz)
    despues = json.loads(ruta_vehiculos.read_text(encoding="utf-8-sig"))
    vigente = asignaciones_de_chofer(revision["rut"], cargar_catalogo_vehiculos(ruta_vehiculos).homologables())
    vehiculo = next((v for v in despues.get("vehiculos", []) if v.get("patente_canonica") == revision["patente"]), {})
    ultima = (vehiculo.get("evidencias") or [{}])[-1]
    anterior = next((v for v in antes.get("vehiculos", []) if v.get("patente_canonica") == revision["patente"]), {})
    otros = ([v for v in despues.get("vehiculos", []) if v.get("patente_canonica") != revision["patente"]]
             == [v for v in antes.get("vehiculos", []) if v.get("patente_canonica") != revision["patente"]])
    if revision.get("operacion") == "desasignar":
        from atlas_core.asignacion_vehiculos import CAMPO_RUT_LIBERADO, OPERACION_DESASIGNACION
        return {
            "sin_asignacion_vigente": vigente[revision["rol"]]["patente"] != revision["patente"]
            and revision["patente"] not in vigente[revision["rol"]]["candidatos"],
            "vehiculo_activo": vehiculo.get("estado_calidad") == "CONFIRMADO" and vehiculo.get("estado_vigencia") == "ACTIVO"
            and vehiculo.get("tipo") == revision["tipo"],
            "historial_conservado": (anterior.get("evidencias") or []) == (vehiculo.get("evidencias") or [])[:-1],
            "confirmacion_humana": ultima.get("tipo") == "CONFIRMACION_HUMANA" and ultima.get("actor_proceso") == actor
            and ultima.get("campos_observados", {}).get("operacion") == OPERACION_DESASIGNACION
            and ultima.get("campos_observados", {}).get(CAMPO_RUT_LIBERADO) == revision["rut"],
            "otros_vehiculos_intactos": otros,
        }
    return {
        "asignacion_vigente": vigente[revision["rol"]] == {"estado": "CONFIRMADO", "patente": revision["patente"],
                                                           "candidatos": [revision["patente"]]},
        "tipo_vehiculo": vehiculo.get("tipo") == revision["tipo"],
        "confirmacion_humana": ultima.get("tipo") == "CONFIRMACION_HUMANA" and ultima.get("actor_proceso") == actor
        and ultima.get("campos_observados", {}).get("rut_chofer_asociado") == revision["rut"],
        "otros_vehiculos_intactos": otros,
    }


def ejecutar(raiz: Path, *, chofer: str, patente: str, rol: str = "", empresa: str = "", solo_validar: bool = False,
             desasignar: bool = False, fabrica_escritor=escritor_oficial, adquirir=adquirir_con_espera,
             actor: str = "ASIGNACION_VEHICULO") -> dict:
    raiz = Path(raiz)
    actor = actor_alta(actor)
    from atlas_core.aislamiento_empresas import ErrorAislamiento, exigir_raiz_de_proceso
    try:  # la raíz es de la empresa del proceso (o su raíz de trabajo P0), antes de leer nada
        exigir_raiz_de_proceso(raiz)
    except ErrorAislamiento as error:
        raise ErrorAlta(error.codigo, str(error), SALIDA_SIN_ESCRITOR) from error
    validar_empresa(raiz, empresa)

    def revisar_operacion() -> dict:
        return revisar_desasignacion(raiz, chofer, patente) if desasignar else revisar(raiz, chofer, patente, rol)

    revision = revisar_operacion()
    if solo_validar:
        return {**revision, "resultado": "VALIDO_SIN_ESCRIBIR"}
    escritor = fabrica_escritor(raiz)
    if escritor is None:
        raise ErrorAlta("SIN_ESCRITOR_CONFIGURADO", "No hay escritor configurado (falta ATLAS_CLOUD_MOTOR_TOKEN o política de equipo único).",
                        SALIDA_SIN_ESCRITOR)
    with escritor:
        if not adquirir(escritor):
            motivo = getattr(escritor, "motivo", "") or ("ESCRITOR_OCUPADO" if getattr(escritor, "ocupado", False) else "ESCRITOR_NO_ADQUIRIDO")
            ocupado = motivo in ("ESCRITOR_OCUPADO", "ESCRITOR_LOCAL_OCUPADO") or getattr(escritor, "ocupado", False)
            raise ErrorAlta(motivo, "No se obtuvo el escritor; no se escribió nada.", SALIDA_OCUPADO if ocupado else SALIDA_SIN_ESCRITOR)
        revision = revisar_operacion()  # bajo el turno: el catálogo pudo cambiar al alinear la custodia
        antes = json.loads(_rutas(raiz)[1].read_text(encoding="utf-8-sig"))
        hecho = registrar(raiz, revision, escritor, actor)
        verificacion = verificar(raiz, revision, antes, actor)
        if not all(verificacion.values()):
            raise ErrorAlta("VERIFICACION_FALLIDA", f"Verificación posterior incompleta: {verificacion}", SALIDA_SIN_ESCRITOR)
    # El cierre del escritor (fin del with) confirma la custodia en Cloud.
    return {**revision, "resultado": "DESASIGNACION_APLICADA" if desasignar else "ASIGNACION_APLICADA", "actor": actor, "verificacion": verificacion, **hecho}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raiz-atlas", required=True)
    parser.add_argument("--chofer", required=True, help="identificador (RUT) del chofer en el catálogo")
    parser.add_argument("--patente", required=True)
    parser.add_argument("--rol", default="", help="tracto, rampla o camion_rigido (no con --desasignar)")
    parser.add_argument("--desasignar", action="store_true",
                        help="retira la asignación vigente de la patente a este chofer (el vehículo queda disponible)")
    parser.add_argument("--empresa", default="", help="identificador Cloud de la empresa; omitido, el de la raíz")
    parser.add_argument("--solo-validar", action="store_true", help="revisa sin pedir el escritor ni escribir")
    parser.add_argument("--actor", default="ASIGNACION_VEHICULO",
                        help="etiqueta declarada; con identidad exigida se registra la persona de la sesión")
    args = parser.parse_args(argv)
    if args.desasignar == bool(args.rol):
        parser.error("indique --rol para asignar o --desasignar para retirar (no ambos)")
    fecha = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        resultado = ejecutar(resolver_raiz_atlas(args.raiz_atlas), chofer=args.chofer, patente=args.patente, rol=args.rol,
                             empresa=args.empresa, solo_validar=args.solo_validar, desasignar=args.desasignar,
                             actor=args.actor)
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
