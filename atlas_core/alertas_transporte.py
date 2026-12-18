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
retira. P0 18/12 (494023): un transporte ausente o con la lectura descartada
también publica esta tarjeta; antes sólo quedaba el motivo TRANSPORTE_AUSENTE y
la guía no aparecía en ninguna pantalla.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Iterable, Mapping

TIPO_TRANSPORTE_INVALIDO = "TRANSPORTE_INVALIDO"
MOTIVO_TRANSPORTE_INCOMPLETO = "TRANSPORTE_INCOMPLETO"
_AUSENTES = {"", "No encontrado", "NO ENCONTRADO"}


def transporte_invalido(fila: Mapping[str, object]) -> dict | None:
    """Alerta para una guía vigente sin transporte confiable: incompleto
    (P-028), ausente, con la lectura OCR descartada o no impreso (P0 18/12,
    494023). La regla única vive en ``atlas_core.visibilidad_documentos``."""
    from atlas_core.visibilidad_documentos import aviso_transporte

    aviso = aviso_transporte(fila)
    if aviso is None:
        return None
    return {"archivo": str(fila.get("archivo") or "").strip(), "numero_guia": str(fila.get("numero_guia") or "").strip(),
            "transporte_guardado": str(fila.get("numero_transporte") or "").strip(), "motivo": aviso["motivo"],
            "valor_documental": aviso["valor_documental"], "lectura_ocr": aviso["lectura_ocr"]}


def actualizar_alertas_transporte(filas: Iterable[Mapping[str, object]], decisiones: Iterable[Mapping[str, object]],
                                  *, guias_objetivo: Iterable[str] | None = None) -> list[dict]:
    """Fusiona sólo las tarjetas TRANSPORTE_INVALIDO del alcance (mismo
    criterio que las alertas de fecha); no modifica filas ni ledger."""
    from atlas_core.visibilidad_documentos import TIPO_TRANSPORTE, detectar_tarjetas

    filas = list(filas)
    objetivo = None if guias_objetivo is None else set(guias_objetivo)
    archivos = Counter(str(f.get("archivo") or "").strip() for f in filas)
    evaluables = {str(f.get("archivo") or "").strip() for f in filas
                  if str(f.get("archivo") or "").strip()
                  and archivos[str(f.get("archivo") or "").strip()] == 1
                  and (objetivo is None or str(f.get("numero_guia") or "").strip() in objetivo)}
    salida = [d for d in decisiones if not (
        d.get("tipo") == TIPO_TRANSPORTE
        and str((d.get("documento") or {}).get("archivo") or "").strip() in evaluables)]
    salida.extend(d for d in detectar_tarjetas(filas, archivos=evaluables) if d.get("tipo") == TIPO_TRANSPORTE)
    return salida
