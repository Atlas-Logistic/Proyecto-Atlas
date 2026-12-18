"""Número de transporte AZA: forma canónica única y equivalencia (P-028, 493929).

El transporte impreso en la guía tiene 10 dígitos con ceros a la izquierda
(«0000377119»). Las personas lo escriben con o sin esos ceros («377119»), y
el OCR a veces pierde algún cero. Antes, cada canal comparaba el texto tal
cual y exigía exactamente 10 dígitos: «377119» no coincidía con el viaje
«0000377119» existente y, además, se rechazaba por formato.

Reglas:

- **Equivalencia, sólo para lo que escribe o confirma una persona.** Lo
  escrito se lleva a su forma canónica y se compara EXACTO con el dato
  guardado. Una lectura OCR nunca se normaliza ni se completa: ingreso,
  reparador y asociación automática exigen los 10 dígitos tal cual
  (``es_canonico``). Sólo cuentan los ceros a la IZQUIERDA: nunca se
  agregan ni se quitan dígitos significativos.
- **Forma canónica.** Se guarda siempre con 10 dígitos («0000377119»); la
  presentación (MBT, tablas) lo muestra sin los ceros iniciales.
- **Búsqueda** (``coincide_en_busqueda``): además encuentra valores heredados
  no canónicos («36042» → «000036042») sin volverlos válidos.
- **Validez** de lo escrito por una persona: se admiten espacios,
  puntos y guiones entre dígitos. El número tiene como máximo 10 dígitos en
  total, ceros incluidos: si tiene más, sobra algo y no se adivina qué. Debe
  tener al menos ``MINIMO_SIGNIFICATIVOS`` dígitos significativos. Un número
  más corto no se completa: podría ser un número incompleto, no uno sin
  ceros.
- Un valor que no cumple (``"No encontrado"``, vacío, letras, sólo ceros)
  no tiene forma canónica. Conserva su propia clave para no fusionarse con
  nada.
"""
from __future__ import annotations

import re

LONGITUD = 10
# Todos los transportes de la operación tienen 6 dígitos significativos
# (serie 0000NNNNNN). Uno de menos de 6 es casi siempre un número incompleto
# o una lectura que perdió dígitos. Completarlo crearía un viaje falso.
MINIMO_SIGNIFICATIVOS = 6

_SEPARADORES = re.compile(r"[\s.\-]")


def canonico(valor: object) -> str:
    """Forma canónica de 10 dígitos, o ``""`` si el valor no es un transporte válido."""
    texto = str(valor or "").strip()
    compacto = _SEPARADORES.sub("", texto)
    if not compacto.isdigit() or not compacto.isascii():
        return ""
    if len(compacto) > LONGITUD:
        return ""
    significativo = compacto.lstrip("0")
    if len(significativo) < MINIMO_SIGNIFICATIVOS:
        return ""
    return significativo.zfill(LONGITUD)


def clave(valor: object) -> str:
    """Clave de comparación: la canónica si el valor es válido. Si no, el
    texto sin espacios en mayúsculas, que sólo coincide consigo mismo."""
    return canonico(valor) or re.sub(r"\s+", "", str(valor or "")).upper()


def equivalentes(a: object, b: object) -> bool:
    """Mismo transporte con o sin ceros a la izquierda. Dos valores inválidos
    nunca son equivalentes, aunque se escriban igual («No encontrado»)."""
    ca, cb = canonico(a), canonico(b)
    return bool(ca) and ca == cb


def coincide_en_busqueda(escrito: object, guardado: object) -> bool:
    """Sólo para BUSCAR o CONSULTAR (nunca para asociar ni para escribir).

    - Lo escrito es un transporte válido: coincide sólo con su forma
      canónica guardada («377119» encuentra 0000377119, no una lectura OCR
      incompleta «000377119»).
    - Lo escrito no es válido (heredado, p. ej. «36042»): coincide sólo con
      valores guardados que TAMPOCO son canónicos y tienen los mismos dígitos
      significativos («000036042»). Encontrarlo no lo vuelve válido ni lo une
      a ningún otro viaje."""
    guardado_txt = str(guardado or "").strip()
    buscado = canonico(escrito)
    if buscado:
        return guardado_txt == buscado
    escrito_txt = str(escrito or "").strip()
    if escrito_txt and escrito_txt.upper() != "NO ENCONTRADO" and guardado_txt == escrito_txt:
        return True  # igualdad literal, como siempre
    compacto = _SEPARADORES.sub("", str(escrito or "").strip())
    if not compacto.isdigit() or not compacto.isascii() or not compacto.lstrip("0"):
        return False
    guardado_compacto = _SEPARADORES.sub("", guardado_txt)
    return (guardado_compacto.isdigit() and not es_canonico(guardado_txt)
            and guardado_compacto.lstrip("0") == compacto.lstrip("0"))


def es_canonico(valor: object) -> bool:
    """True sólo si el valor YA está escrito en su forma canónica."""
    texto = str(valor or "").strip()
    return bool(texto) and canonico(texto) == texto


def explicar_invalido(valor: object) -> str:
    """Motivo legible por el que un número escrito no se acepta como transporte."""
    texto = str(valor or "").strip()
    compacto = _SEPARADORES.sub("", texto)
    if not texto:
        return "No se indicó el número de transporte."
    if not compacto.isdigit() or not compacto.isascii():
        return f"«{texto}» no es un número de transporte: sólo puede tener dígitos."
    significativo = compacto.lstrip("0")
    if len(compacto) > LONGITUD:
        return (f"«{texto}» tiene más de {LONGITUD} dígitos: un transporte tiene {LONGITUD} contando los ceros "
                "iniciales. Revise el número impreso en «Nro. TRANSPORTE».")
    if not significativo:
        return f"«{texto}» no es un número de transporte válido."
    if len(significativo) < MINIMO_SIGNIFICATIVOS:
        return (f"«{texto}» parece incompleto: un transporte tiene al menos {MINIMO_SIGNIFICATIVOS} dígitos "
                "además de los ceros iniciales (por ejemplo 377119 o 0000377119). Revise el número impreso "
                "en «Nro. TRANSPORTE».")
