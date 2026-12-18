"""Integridad al unir una guía a un viaje existente (P-028, 17/12/2026).

Regla ÚNICA para todo camino que crea, completa, modifica o asocia el
transporte de una guía cuando ese transporte ya tiene otras guías:

- asociación manual de un envío Mobile en Desktop (``resolver_envio_mobile``);
- corrección del transporte por la capa oficial (B1, ficha, lote, Revisión);
- asociación automática Mobile (por transporte leído, por folio ya
  existente y por respaldo de tanda);
- reproceso OCR del reparador (rescate de fila nueva y reparación de campos);
- relleno de campos de viaje por guías hermanas (MISMO_VIAJE).

Se comparan el chofer (RUT) y la fecha de la guía con los del viaje. Tres
resultados, nunca intercambiables:

- **Contradicción** (los dos valores son válidos y distintos): BLOQUEA en todo
  camino. Nunca se degrada a advertencia; se corrige el dato equivocado por
  el procedimiento que corresponda y recién entonces se vuelve a intentar.
- **Datos faltantes** (la guía o el viaje no tienen RUT o fecha legibles, de
  modo que alguna de las dos comprobaciones no pudo hacerse): no hay prueba
  completa de pertenencia. Un camino HUMANO muestra una advertencia
  comprensible, da acceso al original y exige una confirmación explícita.
  Un camino AUTOMÁTICO nunca une: deja la guía para Revisión.
- **Completa**: chofer y fecha coinciden.

Pura: no lee ni escribe nada.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Mapping

CHOFER_DISTINTO = "CHOFER_DISTINTO"
FECHA_DISTINTA = "FECHA_DISTINTA"
# Ni el chofer ni la fecha pudieron compararse (caso 493927). No bloquea:
# es el grado máximo de «datos faltantes».
SIN_CORROBORACION = "SIN_CORROBORACION"
FALTA_RUT = "FALTA_RUT_CHOFER"
FALTA_FECHA = "FALTA_FECHA"


def normalizar_rut(valor: object) -> str:
    return re.sub(r"[^0-9K]", "", str(valor or "").upper())


def rut_valido(valor: object) -> bool:
    return bool(re.fullmatch(r"\d{7,8}[0-9K]", normalizar_rut(valor)))


def fecha_valida(valor: object) -> bool:
    return bool(re.fullmatch(r"\d{2}-\d{2}-\d{4}", str(valor or "").strip()))


@dataclass(frozen=True)
class Verificacion:
    bloqueo: str = ""                         # sólo contradicciones: CHOFER_DISTINTO o FECHA_DISTINTA
    mensaje: str = ""                         # contradicción, o advertencia de datos faltantes
    avisos: tuple[str, ...] = field(default_factory=tuple)
    faltantes: tuple[str, ...] = field(default_factory=tuple)   # FALTA_RUT_CHOFER / FALTA_FECHA

    @property
    def admitida(self) -> bool:
        """Sin contradicción. Un camino humano puede seguir, con advertencia
        y confirmación explícita si hay `faltantes`."""
        return not self.bloqueo

    @property
    def completa(self) -> bool:
        """Chofer y fecha comprobados. Lo único que admite un camino automático."""
        return not self.bloqueo and not self.faltantes

    @property
    def sin_corroboracion(self) -> bool:
        return set(self.faltantes) == {FALTA_RUT, FALTA_FECHA}

    @property
    def codigo(self) -> str:
        if self.bloqueo:
            return self.bloqueo
        if self.sin_corroboracion:
            return SIN_CORROBORACION
        return self.faltantes[0] if self.faltantes else ""


def verificar_pertenencia(guia: Mapping[str, object] | None, filas_viaje: Iterable[Mapping[str, object]],
                          *, numero_transporte: str = "") -> Verificacion:
    """¿Puede la guía (``rut_chofer``, ``fecha``, ``chofer``, ``numero_guia``)
    unirse al viaje formado por ``filas_viaje``? ``guia`` None = no hay
    documento leído (nada que comparar). Sin filas de viaje (transporte nuevo)
    no hay nada con qué contrastar y la regla no interviene."""
    filas = list(filas_viaje)
    if not filas:
        return Verificacion()
    guia = guia or {}
    numero = str(guia.get("numero_guia") or "").strip()
    nombre_guia = f"La guía {numero}" if numero else "La guía"
    transporte = f"El transporte {numero_transporte}" if numero_transporte else "El viaje"
    al_viaje = f"al transporte {numero_transporte}" if numero_transporte else "a ese viaje"

    ruts_viaje = {normalizar_rut(f.get("rut_chofer")) for f in filas if rut_valido(f.get("rut_chofer"))}
    fechas_viaje = {str(f.get("fecha") or "").strip() for f in filas if fecha_valida(f.get("fecha"))}
    choferes_viaje = ", ".join(sorted({str(f.get("chofer") or "").strip() for f in filas} - {"", "No encontrado"}))

    rut = normalizar_rut(guia.get("rut_chofer")) if rut_valido(guia.get("rut_chofer")) else ""
    fecha = str(guia.get("fecha") or "").strip() if fecha_valida(guia.get("fecha")) else ""

    if rut and ruts_viaje and rut not in ruts_viaje:
        return Verificacion(CHOFER_DISTINTO, (
            f"{transporte} pertenece a otro chofer ({choferes_viaje or 'otro RUT'}); "
            f"{nombre_guia.lower()} es de {str(guia.get('chofer') or '').strip() or guia.get('rut_chofer')}. "
            "Revise el número."))
    if fecha and fechas_viaje and fecha not in fechas_viaje:
        return Verificacion(FECHA_DISTINTA, (
            f"{transporte} es del {', '.join(sorted(fechas_viaje))} y {nombre_guia.lower()} es del {fecha}. "
            "Revise el número."))

    faltantes: list[str] = []
    avisos: list[str] = []
    if not (rut and ruts_viaje):
        faltantes.append(FALTA_RUT)
        avisos.append(f"{nombre_guia} no tiene RUT del chofer legible: no se comprobó el chofer."
                      if ruts_viaje else "El viaje no tiene RUT del chofer registrado: no se comprobó el chofer.")
    if not (fecha and fechas_viaje):
        faltantes.append(FALTA_FECHA)
        avisos.append(f"{nombre_guia} no tiene fecha legible: no se comprobó la fecha."
                      if fechas_viaje else "El viaje no tiene fecha registrada: no se comprobó la fecha.")
    if not faltantes:
        return Verificacion()
    datos_viaje = "; ".join(x for x in (
        f"chofer {choferes_viaje}" if choferes_viaje else "",
        f"fecha {', '.join(sorted(fechas_viaje))}" if fechas_viaje else "") if x) or "sin chofer ni fecha registrados"
    que = " y ".join(("el chofer" if f == FALTA_RUT else "la fecha") for f in faltantes)
    mensaje = (f"No se pudo comprobar {que} de {nombre_guia.lower()} frente {al_viaje} "
               f"(el viaje es de {datos_viaje}). Revise el original antes de unirla: "
               "sólo una persona puede confirmarlo.")
    return Verificacion(mensaje=mensaje, avisos=tuple(avisos), faltantes=tuple(faltantes))
