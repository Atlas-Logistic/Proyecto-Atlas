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
"""
from __future__ import annotations

from typing import Iterable

ROLES = {"tracto": "TRACTO", "rampla": "CARRO", "camion_rigido": "CAMION_RIGIDO"}
ROL_DE_TIPO = {tipo: rol for rol, tipo in ROLES.items()}
TEXTO_ROL = {"tracto": "tracto", "rampla": "rampla", "camion_rigido": "camión rígido"}
# Tipo que entiende la revalidación focal de tarjetas de vehículo.
TIPO_HUMANO = {"TRACTO": "TRACTO", "CARRO": "RAMPLA", "CAMION_RIGIDO": "CAMION_RIGIDO"}


class ErrorAsignacion(Exception):
    def __init__(self, codigo: str, detalle: str) -> None:
        super().__init__(f"{codigo}: {detalle}")
        self.codigo, self.detalle = codigo, detalle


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
