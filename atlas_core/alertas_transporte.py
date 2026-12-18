"""Transporte guardado que no es un transporte completo (P-028, caso 480728).

Una guía puede tener guardado un número de transporte que no es válido:
lecturas OCR anteriores a P-028 admitían de 8 a 14 dígitos («000036042», con
un dígito tapado en el original). Ese valor forma su propio «viaje» y la guía
figuraba OK sin que nadie lo revisara.

Esta señal NO escribe datos ni corrige nada: publica una tarjeta en Revisión
de Atlas (``TRANSPORTE_INVALIDO``) con el valor leído como evidencia. Una
persona mira el original y escribe el transporte con B1 en la misma tarjeta
(vista previa, confirmación y auditoría del canal oficial). Cuando el
transporte guardado pasa a ser válido, la tarjeta deja de detectarse y se
retira. Un transporte ausente («No encontrado») no es de esta señal: ya lo
marca ``TRANSPORTE_AUSENTE``.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Iterable, Mapping

TIPO_TRANSPORTE_INVALIDO = "TRANSPORTE_INVALIDO"
MOTIVO_TRANSPORTE_INCOMPLETO = "TRANSPORTE_INCOMPLETO"
_AUSENTES = {"", "No encontrado", "NO ENCONTRADO"}


def transporte_invalido(fila: Mapping[str, object]) -> dict | None:
    """Alerta para una guía procesada con folio cuyo transporte guardado
    existe pero no es un transporte completo de 10 dígitos."""
    from atlas_core.numero_transporte import es_canonico

    archivo = str(fila.get("archivo") or "").strip()
    guia = str(fila.get("numero_guia") or "").strip()
    valor = str(fila.get("numero_transporte") or "").strip()
    # Sólo lecturas NUMÉRICAS que no forman un transporte completo (el riesgo
    # real: dígitos perdidos o de más). El OCR sólo lee dígitos y B1 y la capa
    # rechazan letras, así que un valor con letras no llega desde la operación.
    numerico = re.sub(r"[\s.\-]", "", valor)
    if (not archivo or not guia.isdigit() or valor in _AUSENTES or es_canonico(valor)
            or not numerico.isdigit() or not numerico.isascii()
            or str(fila.get("estado_procesamiento") or "").strip() != "OK"):
        return None
    return {"archivo": archivo, "numero_guia": guia, "transporte_guardado": valor,
            "motivo": MOTIVO_TRANSPORTE_INCOMPLETO}


def actualizar_alertas_transporte(filas: Iterable[Mapping[str, object]], decisiones: Iterable[Mapping[str, object]],
                                  *, guias_objetivo: Iterable[str] | None = None) -> list[dict]:
    """Fusiona sólo las tarjetas TRANSPORTE_INVALIDO del alcance (mismo
    criterio que las alertas de fecha); no modifica filas ni ledger."""
    from atlas_core.decisiones_pendientes import crear_decision

    filas = list(filas)
    objetivo = None if guias_objetivo is None else set(guias_objetivo)
    archivos = Counter(str(f.get("archivo") or "").strip() for f in filas)
    evaluables = {str(f.get("archivo") or "").strip(): f for f in filas
                  if str(f.get("archivo") or "").strip()
                  and archivos[str(f.get("archivo") or "").strip()] == 1
                  and (objetivo is None or str(f.get("numero_guia") or "").strip() in objetivo)}
    salida = [d for d in decisiones if not (
        d.get("tipo") == TIPO_TRANSPORTE_INVALIDO
        and str((d.get("documento") or {}).get("archivo") or "").strip() in evaluables)]
    for archivo, fila in evaluables.items():
        aviso = transporte_invalido(fila)
        if aviso is None:
            continue
        salida.append(crear_decision(
            tipo=TIPO_TRANSPORTE_INVALIDO, entidad="DOCUMENTO", archivo=archivo,
            numero_guia=aviso["numero_guia"], numero_transporte=aviso["transporte_guardado"],
            campo="numero_transporte", valor_documental=aviso["transporte_guardado"], valor_normalizado="",
            identidad_resuelta=None, candidatos=[], motivos=[MOTIVO_TRANSPORTE_INCOMPLETO],
            evidencias=[{"tipo": "TRANSPORTE_LEIDO_NO_VALIDO", "valor": aviso["transporte_guardado"]}],
            acciones_permitidas=["POSPONER"]))
    return salida
