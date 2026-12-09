"""Alta de un vehículo nuevo de la empresa, bajo el escritor oficial.

Lo usa Atlas Desktop (Catálogos › Vehículos › «Nuevo vehículo») como proceso
propio del Motor con la sesión de la persona (``ATLAS_SESION``): la puerta de
identidad exige ``usuarios.gestionar`` (sólo el administrador de la empresa) y
la acción oficial lo vuelve a exigir.

  python alta_vehiculo.py --raiz-atlas "G:\\Mi unidad\\Atlas" --patente BCDF12 --tipo tracto --solo-validar
  python alta_vehiculo.py --raiz-atlas "G:\\Mi unidad\\Atlas" --patente BCDF12 --tipo tracto

``--solo-validar`` revisa formato, tipo y duplicados del catálogo de la empresa
sin pedir el escritor ni escribir nada (tampoco el registro de previews).
Sin él: escritor oficial (turno local + lease Cloud + custodia, el mismo del PULL
y de Desktop), y en ese turno la acción oficial ``VEHICULO_REGISTRAR`` (preview +
ejecución confirmada por la persona, auditoría del registro de acciones): el
vehículo queda CONFIRMADO y ACTIVO con evidencia CONFIRMACION_HUMANA del actor.
Un tracto, una rampla o un camión rígido quedan disponibles para asignarlos a un chofer.

Salida: una línea JSON. Códigos: 0 alta aplicada o validación correcta, 2 datos
inválidos/duplicados, 3 escritor ocupado tras la espera acotada, 4 sin escritor,
sin permiso o estado no verificable (no se escribió nada).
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
from atlas_core.alta_vehiculos import ErrorAltaVehiculo, validar_alta_en_ruta

ACCION = "VEHICULO_REGISTRAR"
REFERENCIA = "ALTA_VEHICULO_DESKTOP"
# Rechazos de la acción que no son datos de la persona: nada se escribió.
_SIN_ESCRITURA = {"PERMISO_DENEGADO", "ESCRITOR_NO_DISPONIBLE", "SESION_OCUPADA", "ESTADO_ILEGIBLE",
                  "CATALOGO_NO_DISPONIBLE", "CATALOGO_NO_V1", "PUBLICACION_INCOMPLETA"}


def _ruta(raiz: Path) -> Path:
    return raiz / "catalogos_privados" / "vehiculos.json"


def revisar(raiz: Path, patente: str, tipo: str) -> dict:
    try:
        return validar_alta_en_ruta(_ruta(raiz), patente, tipo)
    except ErrorAltaVehiculo as error:
        salida = SALIDA_SIN_ESCRITOR if error.codigo in _SIN_ESCRITURA else SALIDA_DATOS
        raise ErrorAlta(error.codigo, error.detalle, salida) from error


def _leer(raiz: Path) -> dict:
    return json.loads(_ruta(raiz).read_text(encoding="utf-8-sig"))


def registrar(raiz: Path, alta: dict, escritor, actor: str) -> dict:
    """Bajo el escritor del alta: ``VEHICULO_REGISTRAR`` por la capa oficial."""
    from atlas_core.acciones_operacionales import CapaAccionesOperacionales
    capa = CapaAccionesOperacionales(raiz, fabrica_escritor=lambda: _EscritorDelAlta(escritor))
    _exigir_vigente(escritor)
    preview = capa.previsualizar(ACCION, {"patente": alta["patente"], "tipo": alta["tipo"], "referencia": REFERENCIA},
                                 actor=actor, referencia=f"ALTA_VEHICULO:{alta['patente']}")
    if preview.get("estado") != "PREVIEW" or not preview.get("token"):
        codigo = str(preview.get("codigo") or preview.get("estado") or "PREVIEW_RECHAZADO")
        raise ErrorAlta(codigo, str(preview.get("mensaje") or "La acción oficial rechazó el alta; no se escribió nada."),
                        SALIDA_SIN_ESCRITOR if codigo in _SIN_ESCRITURA else SALIDA_DATOS)
    _exigir_vigente(escritor)
    resultado = capa.ejecutar(str(preview["token"]), actor=actor, confirmado_por=actor, accion_esperada=ACCION)
    if resultado.get("estado") != "APLICADA":
        raise ErrorAlta(str(resultado.get("codigo") or resultado.get("estado") or "NO_APLICADA"),
                        str(resultado.get("mensaje") or "La acción oficial no se aplicó."), SALIDA_SIN_ESCRITOR)
    return {"token": preview["token"], "auditoria_id": resultado.get("auditoria_id")}


def verificar(raiz: Path, alta: dict, antes: dict, actor: str) -> dict[str, bool]:
    despues = _leer(raiz)
    nuevos = [v for v in despues.get("vehiculos", []) if v.get("patente_canonica") == alta["patente"]]
    previos = [v for v in antes.get("vehiculos", [])]
    vehiculo = nuevos[0] if len(nuevos) == 1 else {}
    evidencias = vehiculo.get("evidencias") or [{}]
    return {
        "vehiculo_registrado": vehiculo.get("tipo") == alta["tipo"] and vehiculo.get("estado_calidad") == "CONFIRMADO"
        and vehiculo.get("estado_vigencia") == "ACTIVO" and vehiculo.get("confirmado_por") == actor,
        "confirmacion_humana": evidencias[-1].get("tipo") == "CONFIRMACION_HUMANA" and evidencias[-1].get("actor_proceso") == actor,
        "otros_vehiculos_intactos": [v for v in despues.get("vehiculos", []) if v.get("patente_canonica") != alta["patente"]] == previos,
    }


def ejecutar(raiz: Path, *, patente: str, tipo: str, empresa: str = "", solo_validar: bool = False,
             fabrica_escritor=escritor_oficial, adquirir=adquirir_con_espera, actor: str = "ALTA_VEHICULO") -> dict:
    raiz = Path(raiz)
    actor = actor_alta(actor)
    from atlas_core.aislamiento_empresas import ErrorAislamiento, exigir_raiz_de_proceso
    try:  # la raíz es de la empresa del proceso (o su raíz de trabajo P0), antes de leer nada
        exigir_raiz_de_proceso(raiz)
    except ErrorAislamiento as error:
        raise ErrorAlta(error.codigo, str(error), SALIDA_SIN_ESCRITOR) from error
    validar_empresa(raiz, empresa)
    alta = revisar(raiz, patente, tipo)
    resumen = {"patente": alta["patente"], "tipo": alta["tipo"], "similares": alta["similares"],
               "asignable": alta["tipo"] in ("TRACTO", "CARRO", "CAMION_RIGIDO")}
    if solo_validar:
        return {**resumen, "resultado": "VALIDO_SIN_ESCRIBIR"}
    escritor = fabrica_escritor(raiz)
    if escritor is None:
        raise ErrorAlta("SIN_ESCRITOR_CONFIGURADO", "No hay escritor configurado (falta ATLAS_CLOUD_MOTOR_TOKEN o política de equipo único).",
                        SALIDA_SIN_ESCRITOR)
    with escritor:
        if not adquirir(escritor):
            motivo = getattr(escritor, "motivo", "") or ("ESCRITOR_OCUPADO" if getattr(escritor, "ocupado", False) else "ESCRITOR_NO_ADQUIRIDO")
            ocupado = motivo in ("ESCRITOR_OCUPADO", "ESCRITOR_LOCAL_OCUPADO") or getattr(escritor, "ocupado", False)
            raise ErrorAlta(motivo, "No se obtuvo el escritor; no se escribió nada.", SALIDA_OCUPADO if ocupado else SALIDA_SIN_ESCRITOR)
        alta = revisar(raiz, patente, tipo)  # bajo el turno: el catálogo pudo cambiar al alinear la custodia
        antes = _leer(raiz)
        hecho = registrar(raiz, alta, escritor, actor)
        verificacion = verificar(raiz, alta, antes, actor)
        if not all(verificacion.values()):
            raise ErrorAlta("VERIFICACION_FALLIDA", f"Verificación posterior incompleta: {verificacion}", SALIDA_SIN_ESCRITOR)
        vehiculo_id = next(v["vehiculo_id"] for v in _leer(raiz)["vehiculos"] if v["patente_canonica"] == alta["patente"])
    # El cierre del escritor (fin del with) confirma la custodia en Cloud.
    return {**resumen, "resultado": "ALTA_APLICADA", "vehiculo_id": vehiculo_id, "actor": actor,
            "verificacion": verificacion, **hecho}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raiz-atlas", required=True)
    parser.add_argument("--patente", required=True, help="AB1234 o BCDF12 (se aceptan espacios, puntos y guiones)")
    parser.add_argument("--tipo", required=True, help="tracto, rampla o camion_rigido")
    parser.add_argument("--empresa", default="", help="identificador Cloud de la empresa; omitido, el de la raíz")
    parser.add_argument("--solo-validar", action="store_true", help="revisa sin pedir el escritor ni escribir")
    parser.add_argument("--actor", default="ALTA_VEHICULO",
                        help="etiqueta declarada; con identidad exigida se registra la persona de la sesión")
    args = parser.parse_args(argv)
    fecha = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        resultado = ejecutar(resolver_raiz_atlas(args.raiz_atlas), patente=args.patente, tipo=args.tipo,
                             empresa=args.empresa, solo_validar=args.solo_validar, actor=args.actor)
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
