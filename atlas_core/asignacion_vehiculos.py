"""Revisión previa de la asignación de un vehículo a un chofer (09/12/2026).

Misma regla para la acción oficial ``CHOFER_ASIGNAR_VEHICULO``, el alta de un
chofer con vehículos (``alta_chofer_mobile.py``) y la asignación desde la ficha
de un chofer existente (``asignar_vehiculo_chofer.py``). Función pura: nunca
escribe.

* Roles: ``tracto`` (TRACTO), ``rampla`` (CARRO) y ``camion_rigido``
  (CAMION_RIGIDO). El camión rígido ocupa el campo documental del tracto y
  circula sin rampla.
* El vehículo debe estar CONFIRMADO y ACTIVO y ser del tipo del rol. Única
  excepción: un tracto heredado de la migración que nadie confirmó ni asignó
  puede confirmarse como camión rígido al asignarlo (caso real BKYK63).
* Combinaciones incompatibles: un camión rígido nunca convive con otro
  vehículo vigente del mismo chofer (tracto, rampla u otro rígido), y un tracto
  o una rampla no se agregan a un chofer con camión rígido vigente. Tracto y
  rampla entre sí, como siempre.
* La asignación vigente de cada vehículo es la última confirmación humana
  (``decisiones_pendientes._asignaciones_vigentes``): asignarlo a otro chofer
  lo traspasa, y el anterior queda como historial.

Desasignación (09/12/2026): el administrador retira la asignación vigente de un
vehículo con la acción oficial ``CHOFER_DESASIGNAR_VEHICULO``. Se registra como
evidencia ``CONFIRMACION_HUMANA`` append-only con ``operacion`` =
``DESASIGNACION_CHOFER`` y ``rut_chofer_liberado`` (sin ``rut_chofer_asociado``):
nada se borra. El vehículo sigue CONFIRMADO y ACTIVO, sin chofer vigente y
disponible para otra asignación; el chofer puede quedar sin vehículo. El periodo
cerrado (desde la asignación hasta el retiro) se conserva para las guías de esas
fechas (``historial_asignacion``): retirar un vehículo no cambia viajes
históricos.
"""
from __future__ import annotations

from typing import Iterable

ROLES = {"tracto": "TRACTO", "rampla": "CARRO", "camion_rigido": "CAMION_RIGIDO"}
ROL_DE_TIPO = {tipo: rol for rol, tipo in ROLES.items()}
TEXTO_ROL = {"tracto": "tracto", "rampla": "rampla", "camion_rigido": "camión rígido"}
# Tipo que entiende la revalidación focal de tarjetas de vehículo.
TIPO_HUMANO = {"TRACTO": "TRACTO", "CARRO": "RAMPLA", "CAMION_RIGIDO": "CAMION_RIGIDO"}


OPERACION_DESASIGNACION = "DESASIGNACION_CHOFER"
CAMPO_RUT_LIBERADO = "rut_chofer_liberado"


class ErrorAsignacion(Exception):
    def __init__(self, codigo: str, detalle: str) -> None:
        super().__init__(f"{codigo}: {detalle}")
        self.codigo, self.detalle = codigo, detalle


def es_desasignacion(evidencia: object) -> bool:
    campos = getattr(evidencia, "campos_observados", {}) or {}
    return (getattr(evidencia, "tipo", "") == "CONFIRMACION_HUMANA"
            and str(campos.get("operacion", "")) == OPERACION_DESASIGNACION
            and not str(campos.get("rut_chofer_asociado", "")).strip())


def historial_asignacion(evidencias: Iterable[object]) -> tuple[tuple[str, str] | None, list[tuple[str, str, str]]]:
    """``(vigente, liberadas)`` de un vehículo a partir de sus evidencias.

    ``vigente`` es ``(rut_normalizado, fecha)`` de la asignación explícita más
    reciente (misma regla de siempre: máximo por ``(fecha, rut)``) o ``None`` si
    un retiro posterior la cerró. ``liberadas`` son ``(rut, desde, hasta)``: las
    asignaciones que cerró un retiro, que siguen valiendo para las guías de ese
    periodo. Un retiro cierra la asignación más reciente anterior a él (por
    fecha y orden de registro); una asignación reemplazada por otra (traspaso)
    sigue siendo sólo historial, como siempre."""
    from atlas_core.catalogos import normalizar_rut

    evidencias = list(evidencias)
    asignaciones = [
        (str(e.fecha), normalizar_rut(str(e.campos_observados.get("rut_chofer_asociado", ""))), i)
        for i, e in enumerate(evidencias)
        if e.tipo == "CONFIRMACION_HUMANA" and str(e.campos_observados.get("rut_chofer_asociado", "")).strip()
    ]
    if not asignaciones:
        return None, []
    cerradas: dict[tuple[str, str, int], str] = {}
    for fecha, i in sorted((str(e.fecha), i) for i, e in enumerate(evidencias) if es_desasignacion(e)):
        previas = [a for a in asignaciones if (a[0], a[2]) < (fecha, i)]
        if previas:
            cerrada = max(previas)
            cerradas.setdefault(cerrada, fecha)
    vigente = max(asignaciones)
    liberadas = sorted((a[1], a[0], hasta) for a, hasta in cerradas.items())
    return (None if vigente in cerradas else (vigente[1], vigente[0])), liberadas


def _incompatible(tipo_nuevo: str, tipo_vigente: str) -> bool:
    if tipo_nuevo == "CAMION_RIGIDO":
        return True  # el rígido va solo
    return tipo_vigente == "CAMION_RIGIDO"


def revisar_asignacion(vehiculos: Iterable[object], *, rut: str, patente: str, rol: str | None = None) -> dict:
    """``rut`` normalizado del chofer; ``patente`` canónica; ``rol`` opcional
    (sin él, el del tipo registrado). Devuelve ``{patente, rol, tipo,
    tipo_registrado, reclasificar, sin_cambios, rut_anterior}`` o lanza
    ``ErrorAsignacion``."""
    from atlas_core.catalogo_vehiculos import es_tracto_heredado_sin_confirmar
    from atlas_core.decisiones_pendientes import _asignaciones_vigentes

    vehiculos = list(vehiculos)
    vehiculo = next((v for v in vehiculos if v.patente_canonica == patente), None)
    if vehiculo is None or vehiculo.estado_calidad != "CONFIRMADO" or vehiculo.estado_vigencia != "ACTIVO":
        raise ErrorAsignacion("VEHICULO_NO_DISPONIBLE",
                              f"La patente {patente} no es un vehículo confirmado y activo de la empresa.")
    if rol is None:
        rol = ROL_DE_TIPO.get(vehiculo.tipo, "")
    if rol not in ROLES:
        raise ErrorAsignacion("TIPO_VEHICULO_INCORRECTO", f"tipo de vehículo {vehiculo.tipo} no asociable")
    tipo = ROLES[rol]
    reclasificar = False
    if vehiculo.tipo != tipo:
        if tipo == "CAMION_RIGIDO" and vehiculo.tipo == "TRACTO":
            if not es_tracto_heredado_sin_confirmar(vehiculo):
                raise ErrorAsignacion("TIPO_CONFIRMADO_POR_PERSONA",
                                      f"La patente {patente} ya fue confirmada como tracto por una persona; "
                                      "no se cambia su tipo.")
            reclasificar = True
        else:
            raise ErrorAsignacion("TIPO_VEHICULO_INCORRECTO",
                                  f"La patente {patente} no es un {TEXTO_ROL[rol]}.")
    vigentes = _asignaciones_vigentes(vehiculos)
    propias = sorted((p, t) for p, (r, t) in vigentes.items() if r == rut and p != patente)
    choques = [f"{TEXTO_ROL[ROL_DE_TIPO[t]]} {p}" for p, t in propias if t in ROL_DE_TIPO and _incompatible(tipo, t)]
    if choques:
        if tipo == "CAMION_RIGIDO":
            detalle = (f"Un camión rígido circula sin rampla ni tracto, y el chofer ya tiene asignado "
                       f"{' y '.join(choques)}.")
        else:
            detalle = f"El chofer tiene asignado el {' y '.join(choques)}, que circula sin tracto ni rampla."
        raise ErrorAsignacion("COMBINACION_INCOMPATIBLE", detalle)
    anterior = vigentes.get(patente)
    return {
        "patente": patente, "rol": rol, "tipo": tipo, "tipo_registrado": vehiculo.tipo,
        "reclasificar": reclasificar,
        "sin_cambios": bool(anterior and anterior[0] == rut and not reclasificar),
        "rut_anterior": anterior[0] if anterior and anterior[0] != rut else "",
    }


def revisar_desasignacion(vehiculos: Iterable[object], *, rut: str, patente: str) -> dict:
    """Retiro de la asignación vigente de ``patente`` a ``rut``. Función pura.
    Devuelve ``{patente, rol, tipo, quedan}`` (``quedan``: otras patentes
    vigentes del chofer) o lanza ``ErrorAsignacion``."""
    from atlas_core.decisiones_pendientes import _asignaciones_vigentes

    vehiculos = list(vehiculos)
    vehiculo = next((v for v in vehiculos if v.patente_canonica == patente), None)
    if vehiculo is None or vehiculo.estado_calidad != "CONFIRMADO" or vehiculo.estado_vigencia != "ACTIVO":
        raise ErrorAsignacion("VEHICULO_NO_DISPONIBLE",
                              f"La patente {patente} no es un vehículo confirmado y activo de la empresa.")
    vigentes = _asignaciones_vigentes(vehiculos)
    actual = vigentes.get(patente)
    if not actual or actual[0] != rut:
        raise ErrorAsignacion("SIN_ASIGNACION_VIGENTE", f"{patente} no está asignado a este chofer.")
    rol = ROL_DE_TIPO.get(vehiculo.tipo, "")
    if not rol:
        raise ErrorAsignacion("TIPO_VEHICULO_INCORRECTO", f"tipo de vehículo {vehiculo.tipo} no asociable")
    quedan = sorted(p for p, (r, _t) in vigentes.items() if r == rut and p != patente)
    return {"patente": patente, "rol": rol, "tipo": vehiculo.tipo, "quedan": quedan}
