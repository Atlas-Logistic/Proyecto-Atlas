"""Texto operable de DESPACHAR A para RESOLVER el destino (P1.6).

`despachar_a_crudo` es evidencia documental y nunca se reescribe. Para
resolverlo (catálogo confirmado, geocodificación, base INE, coherencia de
comuna) se deriva aquí, en memoria, una lectura operable con dos
reparaciones acotadas, ambas de "lectura" y nunca de inferencia:

1. Campos vecinos pegados en los BORDES por el OCR (casos reales 482292
   "SANTA ISABEL 585 SANTIAGO LAMPA FECHA 10833150-K 15-10-2026", 482813
   "LAESTERA 222 RETRA RENE GARCIA RUTCHOFER 9701225-1", 480717
   "15489424-1 AVENIDA 0 HIGGINS 2086 CHILLAN", 480676 "... SAN BERNAR
   :10833150-X"): RUT, etiquetas del formulario (FECHA, RUT CHOFER,
   RETIRA, PATENTE, CARRO, LLEGADA, SALIDA) y lo que les sigue, fechas.
   Sólo se recorta en los bordes y sólo si lo que queda es, por sí mismo,
   una dirección legible (calle con letras + numeración) que el validador
   documental ya no considera contaminada. Si no, no se toca nada.

2. Comuna con error OCR en la COLA de la dirección -- después del último
   número, donde una dirección chilena trae la comuna (casos reales
   "SAN LUIS 1201 OUILICURA", "VISTA CLARA 235I CERAILLOS", "APOQUIND0 0F.
   605 PISO 6 6410 LAS CONDSS"). Una comuna tras la etiqueta "SANTIAGO"
   ("SANTIAGO NAIPU") no se toca: la lee y protege su propio mecanismo. Se reemplaza por el nombre oficial sólo si UNA única comuna
   del catálogo territorial cerrado está a una sustitución de letra
   (mismo largo, >= 5 letras) o dos, y cada sustitución es una confusión
   OCR conocida (O/Q, I/T, A/R, M/N, S/E...): "PARQUE" nunca es "PIRQUE". Nunca inserción ni eliminación ("LAPA" no
   es "LAMPA"), nunca dentro del nombre de la calle, nunca si la cola ya
   trae una comuna exacta.

La comuna reparada sólo es CONTEXTO para resolver: la dirección debe
seguir validándose (número, calle, punto dentro de la comuna) por las
mismas guardas de siempre. Una coincidencia de nombre por sí sola nunca
resuelve un destino.
"""
from __future__ import annotations

import re

from atlas_core.territorio_chile import ESTADO_COMUNA_EXACTA, normalizar_comuna

# Etiquetas de campos vecinos del formulario AZA que el OCR intercala con
# DESPACHAR A. Variantes OCR observadas: "RETRA", "PUT CHOFER".
_ETIQUETA_CAMPO = (
    r"(?:FECHA|R[UP]T\s*\.?\s*CHOFER|RETIRA|RETRA|PATENTE|CARRO|LLEGADA|SALIDA)"
)
_RUT = r"(?:\d{6,8}|\d{1,2}\.\d{3}\.\d{3})\s*-\s*[0-9KX]?"
_FECHA = r"\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
_PATENTE_VALOR = r"[A-Z]{2,4}\s*-?\s*\d{2,4}"

_PREFIJO_CONTAMINANTE = re.compile(
    rf"^\s*(?:[:;,.]\s*)?(?:{_RUT}|{_FECHA}|(?:PATENTE|CARRO)\s*:?\s*{_PATENTE_VALOR}|R[UP]T\s*\.?\s*CHOFER\s*:?)\s*(?=\S)",
    re.IGNORECASE,
)
_ETIQUETA_INTERNA = re.compile(rf"\b{_ETIQUETA_CAMPO}\b", re.IGNORECASE)
_SUFIJO_CONTAMINANTE = re.compile(rf"[\s:;,.]*(?:{_RUT}|{_FECHA})\s*$", re.IGNORECASE)

# Pares de caracteres que el OCR confunde en los documentos reales.
_CONFUSIONES_OCR = frozenset(frozenset(p) for p in (
    ("O", "Q"), ("O", "0"), ("O", "D"), ("Q", "0"), ("I", "1"), ("I", "L"), ("I", "T"), ("L", "1"),
    ("S", "5"), ("S", "3"), ("E", "3"), ("B", "8"), ("E", "B"), ("M", "N"), ("A", "R"), ("U", "V"),
    ("G", "6"), ("Z", "2"), ("C", "G"), ("E", "S"),
))
_LETRAS_MINIMAS_COMUNA_OCR = 5
# Palabras de la cola que nunca son comuna: nivel territorial genérico,
# complementos de la dirección o etiquetas del formulario.
_TOKENS_NO_COMUNA = frozenset({
    "SANTIAGO", "CENTRO", "CHILE", "RM", "REGION", "REG", "METROPOLITANA", "DE", "DEL", "LA", "LAS", "LOS",
    "NORTE", "SUR", "ORIENTE", "PONIENTE", "INTERIOR", "LOCAL", "BODEGA", "PISO", "DEPTO", "OFICINA", "OF",
    "FECHA", "SALIDA", "LLEGADA", "RUT", "CHOFER", "RETIRA", "PATENTE", "CARRO", "GUIA", "NRO", "HORA",
    "FONO", "TELEFONO", "SIN", "NUMERO", "S/N",
    "PARQUE", "INDUSTRIAL", "LOTE", "MANZANA", "SECTOR", "VILLA", "POBLACION", "CAMINO", "PASAJE", "CALLE",
    "AVENIDA", "AVDA", "PARCELA", "KM", "BLOCK", "CASA", "SITIO", "ESQUINA", "CRUCE", "RUTA",
})


def _sin_acentos(texto: str) -> str:
    import unicodedata

    normalizado = unicodedata.normalize("NFD", str(texto or "").upper())
    return "".join(c for c in normalizado if unicodedata.category(c) != "Mn")


def _es_direccion_legible(texto: str) -> bool:
    """Calle con letras (>= 3 seguidas) y alguna numeración."""
    return bool(re.search(r"[A-ZÑ]{3,}", _sin_acentos(texto)) and re.search(r"\d", texto))


def recortar_campos_pegados(texto: str) -> str:
    """DESPACHAR A sin los campos vecinos pegados en sus bordes, o el texto
    original si no hay nada que recortar con seguridad."""
    from atlas_core.registro_obra_destino import motivo_destino_documental_no_confiable
    from atlas_core.rutas.destino_entrega import _destino_legible_tras_residuo

    original = str(texto or "").strip()
    actual = original
    for _ in range(4):
        siguiente = _PREFIJO_CONTAMINANTE.sub("", actual, count=1).strip()
        if siguiente == actual:
            break
        actual = siguiente
    interna = _ETIQUETA_INTERNA.search(actual)
    if interna and interna.start() > 0:
        actual = actual[: interna.start()].strip()
    for _ in range(3):
        siguiente = _SUFIJO_CONTAMINANTE.sub("", actual).strip()
        if siguiente == actual:
            break
        actual = siguiente
    actual = actual.strip(" :;,.-")
    if actual == original:
        return original
    if (
        not _es_direccion_legible(actual)
        or _ETIQUETA_INTERNA.search(actual)
        or motivo_destino_documental_no_confiable(actual)
        or not _destino_legible_tras_residuo(actual)
    ):
        return original
    return actual


def _comunas_a_confusion_ocr(ventana: str) -> set[str]:
    from atlas_core import territorio_chile

    letras = ventana.replace(" ", "")
    if len(letras) < _LETRAS_MINIMAS_COMUNA_OCR:
        return set()
    encontradas: set[str] = set()
    for clave, (canonica, _region) in territorio_chile._INDICE_COMUNAS.items():
        if len(clave) != len(ventana):
            continue
        diferencias = [(x, y) for x, y in zip(ventana, clave) if x != y]
        if not diferencias or any(" " in par for par in diferencias):
            continue
        if len(diferencias) <= 2 and all(frozenset(p) in _CONFUSIONES_OCR for p in diferencias):
            encontradas.add(canonica)
    return encontradas


def comuna_ocr_en_cola(texto: str) -> tuple[str, str]:
    """(fragmento OCR, comuna oficial) leída en la cola de la dirección, o
    ("", "") si la cola trae una comuna exacta, ninguna, o varias posibles."""
    from atlas_core.rutas.destino_entrega import leer_comuna_tras_etiqueta_santiago

    # Una comuna tras la etiqueta de ciudad "SANTIAGO" la lee su propio
    # mecanismo (`leer_comuna_tras_etiqueta_santiago`), que además rechaza
    # el punto genérico "Santiago" (caso real 482661 "SANTIAGO LANPA"):
    # repararla aquí la volvería EXACTA y saltaría esa protección.
    if leer_comuna_tras_etiqueta_santiago(texto).estado:
        return "", ""
    texto = _sin_acentos(texto)
    numeros = list(re.finditer(r"\d+", texto))
    if not numeros:
        return "", ""
    cola = [t for t in re.findall(r"[A-Z0-9Ñ]+", texto[numeros[-1].end():])]
    # Un token que es sólo dígitos es numeración, no comuna.
    cola = [t for t in cola if not t.isdigit()]
    utiles = [t for t in cola if t not in _TOKENS_NO_COMUNA]
    if not utiles:
        return "", ""
    for largo in range(min(4, len(utiles)), 0, -1):
        for inicio in range(len(utiles) - largo + 1):
            exacta = normalizar_comuna(" ".join(utiles[inicio:inicio + largo]))
            if exacta.estado == ESTADO_COMUNA_EXACTA and exacta.comuna:
                return "", ""
    candidatas: dict[str, str] = {}
    for largo in range(min(3, len(utiles)), 0, -1):
        for inicio in range(len(utiles) - largo + 1):
            ventana = " ".join(utiles[inicio:inicio + largo])
            if not re.search(r"[A-Z]", ventana):
                continue
            for comuna in _comunas_a_confusion_ocr(ventana):
                candidatas.setdefault(comuna, ventana)
    if len(candidatas) != 1:
        return "", ""
    comuna, fragmento = next(iter(candidatas.items()))
    return fragmento, comuna


def direccion_operable(texto: str) -> str:
    """Lectura operable de DESPACHAR A (ver módulo). Igual al original si
    no hay nada que reparar con seguridad."""
    original = str(texto or "").strip()
    if not original:
        return original
    actual = recortar_campos_pegados(original)
    fragmento, comuna = comuna_ocr_en_cola(actual)
    if fragmento and comuna:
        normal = _sin_acentos(actual)
        numeros = list(re.finditer(r"\d+", normal))
        corte = numeros[-1].end() if numeros else 0
        patron = re.compile(r"(?<![A-Z0-9Ñ])" + r"\s+".join(map(re.escape, fragmento.split())) + r"(?![A-Z0-9Ñ])")
        coincidencia = patron.search(normal, corte)
        if coincidencia:
            actual = (actual[: coincidencia.start()] + _sin_acentos(comuna) + actual[coincidencia.end():]).strip()
    return actual
