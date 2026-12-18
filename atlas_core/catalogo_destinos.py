"""Catálogo Maestro de Destinos asociado al Catálogo Maestro de Clientes."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Callable, Iterable
from uuid import uuid4

from atlas_core.almacenamiento_portable import bloqueo_sesion
from atlas_core.cache_validacion_catalogos import huella_contenido, registrar_validado, ya_validado
from atlas_core.geografia import texto_normalizado
from atlas_core.catalogo_clientes import (
    CatalogoClientes,
    ClienteNoEncontradoError,
    EstadoVigenciaCliente,
)


VERSION_FORMATO = 1
# Bloque CONSISTENCIA OPERACIONAL -- lock físico propio de este catálogo
# (mismo patrón ya establecido para obras_destinos/vehículos/evidencia/
# incidencias/clientes). `crear_o_reutilizar_global` NO lo adquiere
# directamente -- delega enteramente en `editar`/`crear` (que sí lo
# adquieren cada uno), evitando una reentrada del mismo lock no
# reentrante.
NOMBRE_LOCK_CATALOGO_DESTINOS = "catalogo_destinos"


class ErrorCatalogoDestinos(ValueError):
    """Error base del catálogo de destinos."""


class DestinoNoEncontradoError(ErrorCatalogoDestinos):
    """El destino solicitado no existe."""


class DestinoDuplicadoError(ErrorCatalogoDestinos):
    """Ya existe un destino con la misma identidad dentro del cliente."""


class AliasDestinoDuplicadoError(ErrorCatalogoDestinos):
    """El alias ya pertenece a un destino del mismo cliente."""


class ClienteDestinoInvalidoError(ErrorCatalogoDestinos):
    """El cliente asociado no existe o no está activo."""


class CatalogoDestinosCorruptoError(ErrorCatalogoDestinos):
    """El archivo no cumple el contrato del Catálogo Maestro de Destinos."""


class ModificacionDestinoProtegidaError(ErrorCatalogoDestinos):
    """Un destino confirmado requiere una operación manual explícita."""


class EstadoCalidadDestino(str, Enum):
    PENDIENTE = "PENDIENTE"
    CONFIRMADO = "CONFIRMADO"
    REQUIERE_REVISION = "REQUIERE_REVISION"


class EstadoVigenciaDestino(str, Enum):
    ACTIVO = "ACTIVO"
    INACTIVO = "INACTIVO"


class EstadoBusquedaDestino(str, Enum):
    COINCIDENCIA = "COINCIDENCIA"
    SIN_COINCIDENCIA = "SIN_COINCIDENCIA"
    AMBIGUA = "AMBIGUA"


@dataclass(frozen=True)
class ResultadoBusquedaDestino:
    estado: EstadoBusquedaDestino
    destino: "Destino | None" = None
    cantidad_coincidencias: int = 0
    # Vacío para las vías exactas de siempre; con la reutilización de un
    # destino equivalente (ver `CatalogoDestinos._equivalente_en_catalogo`)
    # explica por qué se reutilizó o por qué se abstuvo.
    motivo: str = ""


def normalizar_nombre_destino(nombre: str) -> str:
    """Normaliza para comparación exacta sin modificar el texto original."""
    return texto_normalizado(nombre)


def _texto_direccion_normalizado(texto: str) -> str:
    return normalizar_nombre_destino(texto)


# Bloque REUTILIZACIÓN DE DESTINO CONFIRMADO CON TOLERANCIA OCR -- caso
# real 472444 (obra "EMPRESA CONST SIGRO", cliente PRODALAM SA): la
# dirección "AVDA IRARRAZAVAL 5497 SANTIAGO NUNOA" ya está CONFIRMADA
# dos veces por Javier (guías 464550, 472227 -- ver `obras_destinos.
# json`), pero la guía 472444 la imprime con un único carácter OCR mal
# leído ("IRABRAZAVAL", R/B visualmente parecidas en el documento
# escaneado). Antes de este bloque, todos los sitios que reutilizan un
# destino ya confirmado (`decisiones_pendientes.py`,
# `procesamiento_masivo.py`, `revalidacion_documental.py`) exigían que
# la calle confirmada apareciera LITERALMENTE dentro del texto
# documental -- un solo carácter distinto bastaba para que Atlas tratara
# una dirección ya conocida como si fuera nueva y generara una revisión
# humana redundante para corregir un typo de OCR, exactamente lo que la
# Sección "normalización contextual antes de preguntar" pide evitar.
#
# La tolerancia sigue siendo deliberadamente estrecha -- nunca "fuzzy
# matching" general (ver comentarios "nunca fuzzy" repetidos en los
# sitios de llamada): sólo sustitución de caracteres en la MISMA
# posición/longitud (nunca inserción ni eliminación, que reordenarían la
# comparación y arriesgarían confundir dos calles reales distintas), y
# sólo quedó habilitada a partir de una longitud mínima -- un fragmento
# corto (p. ej. un número de calle o una palabra corta ambigua) exige
# coincidencia exacta como siempre.
_LONGITUD_MINIMA_TOLERANCIA_OCR_DIRECCION = 10


def _limite_tolerancia_ocr_direccion(longitud: int) -> int:
    """Cantidad máxima de caracteres que pueden diferir por error OCR al
    comparar una calle ya confirmada contra el texto documental de una
    guía nueva -- ver bloque arriba. Escala con la longitud del
    fragmento (una sustitución cada ~25 caracteres, tope 2) porque a
    mayor longitud una coincidencia accidental con una calle real
    distinta es cada vez menos probable; por debajo del mínimo, cero
    tolerancia (coincidencia exacta, comportamiento previo intacto)."""
    if longitud < _LONGITUD_MINIMA_TOLERANCIA_OCR_DIRECCION:
        return 0
    return 1 if longitud <= 25 else 2


_TOKENS_ESTRUCTURALES_DIRECCION = frozenset({
    "CALLE", "AVENIDA", "AV", "AVDA", "CAMINO", "PASAJE", "RUTA", "LOTE", "SITIO", "PARCELA", "KM",
})


def _tokens_direccion(texto: str) -> list[str]:
    return re.findall(r"[A-Z]+|\d+", texto)


def _distancia_edicion_acotada(a: str, b: str, limite: int) -> int:
    """Distancia de edici?n de un token, cortada al l?mite pedido.

    Se usa s?lo sobre UN token largo dentro de una direcci?n ya anclada;
    no es una b?squeda aproximada entre direcciones.
    """
    if abs(len(a) - len(b)) > limite:
        return limite + 1
    anterior = list(range(len(b) + 1))
    for i, caracter_a in enumerate(a, 1):
        actual = [i]
        for j, caracter_b in enumerate(b, 1):
            actual.append(min(anterior[j] + 1, actual[j - 1] + 1, anterior[j - 1] + (caracter_a != caracter_b)))
        if min(actual) > limite:
            return limite + 1
        anterior = actual
    return anterior[-1]


def _token_ocr_limitado(coincidente: str, documental: str) -> bool:
    """Admite UN token no estructural truncado o con error OCR peque?o.

    La variante documental debe conservar al menos seis caracteres y puede
    omitir hasta cuatro del final. Sobre ese prefijo la edici?n queda
    acotada a dos operaciones, suficiente para un truncamiento con lectura
    desplazada, sin habilitar semejanza libre.
    """
    if len(coincidente) < 6 or len(documental) < 6:
        return False
    if len(documental) > len(coincidente) or len(coincidente) - len(documental) > 4:
        return False
    return _distancia_edicion_acotada(coincidente[:len(documental)], documental, 2) <= 2


def _sustitucion_ocr_unica(coincidente: str, documental: str) -> bool:
    """UN carácter distinto, mismo largo, token alfabético de 6+ letras."""
    return (
        len(coincidente) == len(documental) >= 6 and coincidente.isalpha() and documental.isalpha()
        and sum(a != b for a, b in zip(coincidente, documental)) == 1
    )


# Caso real 480676 (AUSIN SAN BERNARDO): la numeración "01148" quedó
# confirmada como "O1148" (letra O inicial leída por OCR en 460807), y el
# tokenizador parte "O1148" en O + 1148 -- las anclas numéricas nunca
# coincidían con "01148". Sólo un token completo "O<dígitos>" se lee como
# "0<dígitos>"; nunca otra letra, nunca una O suelta ni dentro de palabra.
# Caso real 475036/475040 (PRODALAM SA TALCAHUANO): destino confirmado
# "AMERICO VESPUCIO 73O" (O final) vs documental "730" -- la O puede ir en
# cualquier posición de un token completo formado sólo por dígitos y O,
# siempre que tenga al menos un dígito.
_NUMERACION_CON_O_INICIAL = re.compile(r"\b(?=[\dO]*\d)[\dO]*O[\dO]*\b")


def _numeracion_o_como_cero(texto: str) -> str:
    return _NUMERACION_CON_O_INICIAL.sub(lambda coincidencia: coincidencia.group(0).replace("O", "0"), texto)


def _coincide_con_numeracion_o_cero(calle: str, texto: str) -> bool:
    """Misma dirección salvo la O inicial de una numeración leída como 0.

    Exige la calle confirmada COMPLETA, token por token y contigua, dentro
    del texto documental tras la sustitución (nunca subcadena: "01148" no
    coincide con "011489"), con al menos un número y un nombre de vía: no
    hay otra tolerancia encima.
    """
    calle_variante = _numeracion_o_como_cero(calle)
    texto_variante = _numeracion_o_como_cero(texto)
    if calle_variante == calle and texto_variante == texto:
        return False
    return _calle_completa_contigua_en_texto(calle_variante, texto_variante)


# Caso real 475176 (EBEMA SA, destino confirmado "GALVARINO 8501"): el OCR
# leyó el 8 inicial de la numeración como B ("GALVARINO B501 QUILICURA").
# Misma regla estricta que la O, más acotada: sólo una B INICIAL de un token
# completo "B<3+ dígitos>" se lee como 8. Nunca una B suelta, intermedia o
# final ("12B", "1234 B" son numeraciones reales con letra), nunca otra
# letra, y la comuna confirmada -- si el llamador la aporta -- debe estar en
# el texto documental.
_NUMERACION_CON_B_INICIAL = re.compile(r"\bB(?=\d{3,}\b)")


def _numeracion_b_como_ocho(texto: str) -> str:
    return _NUMERACION_CON_B_INICIAL.sub("8", texto)


def _coincide_con_numeracion_b_ocho(calle: str, texto: str, comuna_confirmada: str = "") -> bool:
    calle_variante = _numeracion_b_como_ocho(calle)
    texto_variante = _numeracion_b_como_ocho(texto)
    if calle_variante == calle and texto_variante == texto:
        return False
    comuna = normalizar_nombre_destino(comuna_confirmada)
    if comuna and comuna not in texto:
        return False
    return _calle_completa_contigua_en_texto(calle_variante, texto_variante)


# Casos reales 482106 ("CAMINO A MELIPILLA 10B00 ... MAIPU" vs confirmado
# 10800) y 482402 ("SANTA ISABSL SB5 ... LAMPA" vs confirmado 585): letras
# leídas por OCR DENTRO de una numeración (no sólo la B/O iniciales de
# arriba). Nunca es una interpretación libre: el token documental sólo
# equivale al número EXACTO de la calle confirmada contra la que se compara,
# con el mismo largo, al menos un dígito y terminando en dígito (una letra
# final, "12B", es numeración real). Sólo con comuna confirmada aportada por
# el llamador y presente en el texto: dirección + número + comuna convergen.
# Caso real 484007 ("CAMINO LO RUIZ 29Q1 ... RENCA" vs confirmado 2901): la Q es la misma confusión OCR con 0
# que la O; entra en la misma tabla, con las mismas exigencias (número EXACTO confirmado y comuna presente).
_LETRAS_OCR_COMO_DIGITO = str.maketrans({"O": "0", "Q": "0", "B": "8", "S": "5", "I": "1", "L": "1", "Z": "2"})
_TOKEN_NUMERACION_MIXTA = re.compile(r"\b(?=[0-9OQBSILZ]*\d)[0-9OQBSILZ]*[OQBSILZ][0-9OQBSILZ]*\d\b")


def _comuna_confirmada_en_texto(comuna_confirmada: str, texto: str) -> bool:
    comuna = normalizar_nombre_destino(comuna_confirmada)
    return bool(comuna) and bool(re.search(rf"\b{re.escape(comuna)}\b", texto))


def _numeracion_mixta_como_maestro(calle: str, texto: str, comuna_confirmada: str) -> str:
    """Texto con cada numeración OCR mixta reemplazada por el número de la
    calle confirmada al que equivale exactamente; sin cambios si no aplica."""
    if not _comuna_confirmada_en_texto(comuna_confirmada, texto):
        return texto
    numeros = {t for t in _tokens_direccion(calle) if t.isdigit()}
    if not numeros:
        return texto

    def reemplazo(coincidencia: re.Match) -> str:
        token = coincidencia.group(0)
        equivalente = token.translate(_LETRAS_OCR_COMO_DIGITO)
        return equivalente if equivalente in numeros else token

    texto = _TOKEN_NUMERACION_MIXTA.sub(reemplazo, texto)
    # Caso real 488392 ("PARAMERICANA NORTE 1850O ... COLINA"): la O leída
    # en lugar de 0 puede quedar al FINAL de la numeración, posición que
    # la regla mixta excluye (una letra final suele ser numeración real).
    # La regla O->0 de siempre ya la acepta en cualquier posición; aquí se
    # aplica sólo cuando equivale EXACTAMENTE al número confirmado y con la
    # comuna confirmada presente (exigida arriba), para que la tolerancia
    # de un carácter en el nombre de la vía pueda componerse con ella.

    def reemplazo_o(coincidencia: re.Match) -> str:
        token = coincidencia.group(0)
        equivalente = token.replace("O", "0")
        return equivalente if equivalente in numeros else token

    return _NUMERACION_CON_O_INICIAL.sub(reemplazo_o, texto)


def _coincide_con_numeracion_mixta(calle: str, texto: str, comuna_confirmada: str) -> bool:
    texto_variante = _numeracion_mixta_como_maestro(calle, texto, comuna_confirmada)
    return texto_variante != texto and _calle_completa_contigua_en_texto(calle, texto_variante)


def _coincide_con_numeracion_ocr(calle: str, texto: str, comuna_confirmada: str = "") -> bool:
    return (
        _coincide_con_numeracion_o_cero(calle, texto)
        or _coincide_con_numeracion_b_ocho(calle, texto, comuna_confirmada)
        or _coincide_con_numeracion_mixta(calle, texto, comuna_confirmada)
    )


def numeracion_con_ruido_ocr(texto: str) -> bool:
    """True si el texto trae una numeración con letra leída por OCR en vez
    de dígito (O->0, B->8, mismas reglas estrictas de arriba)."""
    normalizado = normalizar_nombre_destino(texto)
    return _numeracion_o_como_cero(normalizado) != normalizado or _numeracion_b_como_ocho(normalizado) != normalizado


def coincide_solo_por_numeracion_ocr(
    calle_confirmada: str, texto_documental: str, *, comuna_confirmada: str = "",
) -> bool:
    """True si el texto documental corresponde a la calle confirmada SÓLO
    gracias a la tolerancia de numeración OCR (O->0, B->8): la calle
    confirmada no aparece literal en el texto. Señala que cualquier
    geocodificación hecha con ese texto partió de un número corrupto."""
    calle = normalizar_nombre_destino(calle_confirmada)
    texto = normalizar_nombre_destino(texto_documental)
    if not calle or not texto or calle in texto:
        return False
    return _coincide_con_numeracion_ocr(calle, texto, comuna_confirmada)


def tiene_numeracion_b_inicial(texto_documental: str) -> bool:
    """Prefiltro barato: el texto trae algún token "B<3+ dígitos>"."""
    return bool(_NUMERACION_CON_B_INICIAL.search(normalizar_nombre_destino(texto_documental)))


def coincide_solo_por_numeracion_b_ocho(
    calle_confirmada: str, texto_documental: str, *, comuna_confirmada: str = "",
) -> bool:
    """Como `coincide_solo_por_numeracion_ocr`, pero sólo por la regla B->8
    (caso 475176) -- nunca por O->0 ni por otra tolerancia."""
    calle = normalizar_nombre_destino(calle_confirmada)
    texto = normalizar_nombre_destino(texto_documental)
    if not calle or not texto or calle in texto:
        return False
    return _coincide_con_numeracion_b_ocho(calle, texto, comuna_confirmada)


def _calle_completa_contigua_en_texto(calle_variante: str, texto_variante: str) -> bool:
    tokens = _tokens_direccion(calle_variante)
    if not any(token.isdigit() for token in tokens):
        return False
    if not any(len(token) >= 3 and token not in _TOKENS_ESTRUCTURALES_DIRECCION for token in tokens if token.isalpha()):
        return False
    tokens_texto = _tokens_direccion(texto_variante)
    return any(
        tokens_texto[inicio:inicio + len(tokens)] == tokens
        for inicio in range(len(tokens_texto) - len(tokens) + 1)
    )


def _anclas_fuertes_conservadas(calle: str, texto: str, comuna_confirmada: str) -> bool:
    tokens_calle = _tokens_direccion(calle)
    tokens_texto = _tokens_direccion(texto)
    # N?meros (incluidos lote/sitio) son anclas inviolables: nunca se tolera
    # una sustituci?n de d?gito ni se acepta que falte uno del maestro.
    numeros_calle = [t for t in tokens_calle if t.isdigit()]
    numeros_texto = [t for t in tokens_texto if t.isdigit()]
    if numeros_calle and any(n not in numeros_texto for n in numeros_calle):
        return False
    # Palabras que describen la estructura f?sica tampoco pueden ser OCR
    # tolerante: CALLE/LOTE/PARCELA son evidencia, no decoraci?n nominal.
    estructurales = set(tokens_calle) & _TOKENS_ESTRUCTURALES_DIRECCION
    if not estructurales.issubset(set(tokens_texto)):
        return False
    comuna = normalizar_nombre_destino(comuna_confirmada)
    return not comuna or comuna in texto


# Bloque DIRECCIONES CONOCIDAS CON OTRO FORMATO (26/10/2026) -- la misma
# dirección confirmada se escribe/lee como "CAM. LO RUIZ N° 2.901",
# "CAMINOLO RUIZ 2901" o "CAMINO LO RUIZ 290I" (482771): sin estas
# equivalencias se trataba como nueva o como contradicción del catálogo.
# Sólo cambian la escritura, nunca los números: la numeración confirmada
# sigue siendo un ancla exacta.
_ABREVIATURAS_VIA = {
    "CAM": "CAMINO", "AV": "AVENIDA", "AVDA": "AVENIDA", "AVE": "AVENIDA", "PDTE": "PRESIDENTE", "PDETE": "PRESIDENTE",
    "PSJE": "PASAJE", "PJE": "PASAJE", "GRAL": "GENERAL", "STA": "SANTA", "STO": "SANTO",
}
_MARCADORES_NUMERO = frozenset({"N", "NO", "NRO", "NUM", "NUMERO"})
# I/L final leída por OCR ("290I"). Casos reales 492111 ("VISTA CLARA 23SI CERRILLOS" vs confirmado 2351) y
# 484655 ("SANTA ISABEL 58S ... LAMPA" vs 585): la letra final puede ser también S (5), y venir junto con otra
# letra OCR DENTRO de la numeración (la S de la regla mixta, que por sí sola exige terminar en dígito). En el
# medio se admiten las letras de `_LETRAS_OCR_COMO_DIGITO`; al final nunca B ni Z ("12B" es numeración real).
# Las exigencias no cambian: equivalencia EXACTA con el número confirmado y comuna confirmada en el texto.
_NUMERACION_FINAL_IL = re.compile(r"^\d{2,}[0-9OQBSILZ]*[ILS]$")


def forma_comparable_direccion(texto: str) -> str:
    """Normalización de escritura para comparar direcciones: mayúsculas sin
    tildes ni puntuación, abreviaturas de vía expandidas y sin el marcador
    "N°/NRO" delante de la numeración. Nunca altera números ni palabras."""
    tokens = normalizar_nombre_destino(texto).split()
    salida = []
    for indice, token in enumerate(tokens):
        if token in _MARCADORES_NUMERO and indice + 1 < len(tokens) and tokens[indice + 1][:1].isdigit():
            continue
        salida.append(_ABREVIATURAS_VIA.get(token, token))
    return " ".join(salida)


# Caso real 488392 (AZA COLINA): la misma vía nacional tiene un nombre
# oficial y uno de uso común. La Ruta 5 Norte, en su tramo urbano/periurbano
# de Santiago, se llama oficialmente "Avenida Presidente Eduardo Frei
# Montalva" (así la registran el INE y el catálogo de plantas: "AV. PDTE.
# EDUARDO FREI MONTALVA 18500, COLINA"), pero las guías la imprimen como
# "PANAMERICANA NORTE 18500" y ningún geocodificador la ubica con ese
# nombre (sólo devuelve el centro de la comuna). Sólo se usa para comparar
# un texto documental contra una dirección YA conocida, con número y
# comuna como anclas exactas; nunca se envía al geocodificador ni cambia
# números.
_NOMBRES_EQUIVALENTES_VIA = (
    ("PRESIDENTE EDUARDO FREI MONTALVA", "PANAMERICANA NORTE"),
)


def variantes_nombre_via(calle: str) -> tuple[str, ...]:
    """Otras escrituras de la misma vía (nombre oficial <-> de uso común),
    en forma comparable, conservando el resto de la dirección intacto.
    Vacío si la calle no corresponde a una vía con nombre equivalente."""
    tokens = forma_comparable_direccion(calle).split()
    while tokens and tokens[0] in _TOKENS_ESTRUCTURALES_DIRECCION:
        tokens = tokens[1:]
    sin_via = " ".join(tokens)
    variantes = []
    for oficial, comun in _NOMBRES_EQUIVALENTES_VIA:
        for desde, hacia in ((oficial, comun), (comun, oficial)):
            if sin_via == desde or sin_via.startswith(desde + " "):
                variantes.append(hacia + sin_via[len(desde):])
    return tuple(variantes)


def separar_numero_comuna(texto: str) -> str:
    """Separa sólo un sufijo que sea una comuna chilena exacta.

    No modifica el original ni interpreta letras de una numeración como
    comuna por similitud. Se usa la misma autoridad territorial de Atlas.
    """
    from atlas_core.territorio_chile import _INDICE_COMUNAS

    def separar(m: re.Match) -> str:
        sufijo = m.group(2)
        return m.group(1) + " " + sufijo if sufijo in _INDICE_COMUNAS else m.group(0)

    return re.sub(r"(\d)([A-ZÁÉÍÓÚÜÑ]{3,})(?![A-ZÁÉÍÓÚÜÑ])", separar, texto)


def _numeracion_como_maestro(texto: str, numeros: set[str], comuna_confirmada: str) -> str:
    """Numeración partida por separador de miles ("2 901") o con I/L final
    leída por OCR ("290I"), sólo si equivale EXACTAMENTE a un número de la
    calle confirmada. La I/L final exige además la comuna confirmada."""
    tokens = texto.split()
    salida: list[str] = []
    indice = 0
    while indice < len(tokens):
        token = tokens[indice]
        siguiente = tokens[indice + 1] if indice + 1 < len(tokens) else ""
        if re.fullmatch(r"\d{1,3}", token) and re.fullmatch(r"\d{3}", siguiente) and token + siguiente in numeros:
            salida.append(token + siguiente)
            indice += 2
            continue
        if (_NUMERACION_FINAL_IL.match(token) and token.translate(_LETRAS_OCR_COMO_DIGITO) in numeros
                and _comuna_confirmada_en_texto(comuna_confirmada, texto)):
            token = token.translate(_LETRAS_OCR_COMO_DIGITO)
        salida.append(token)
        indice += 1
    return " ".join(salida)


def _coincide_con_palabras_pegadas(calle: str, texto: str) -> bool:
    """La calle confirmada aparece con sus palabras pegadas o separadas de
    otra forma ("CAMINOLO RUIZ 2901"): mismas letras y misma numeración
    exacta a continuación, sin cambiar ningún carácter."""
    tokens_calle, tokens_texto = calle.split(), texto.split()
    primero = next((i for i, t in enumerate(tokens_calle) if t.isdigit()), None)
    if not primero:
        return False
    letras_calle, cola = "".join(tokens_calle[:primero]), tokens_calle[primero:]
    if len(letras_calle) < 6 or not letras_calle.isalpha():
        return False
    for inicio in range(len(tokens_texto) - len(cola) + 1):
        if tokens_texto[inicio:inicio + len(cola)] != cola:
            continue
        previos = []
        for token in reversed(tokens_texto[:inicio]):
            if not token.isalpha():
                break
            previos.insert(0, token)
        if "".join(previos).endswith(letras_calle):
            return True
    return False


def _coincide_con_otro_formato(calle: str, texto: str, comuna_confirmada: str) -> bool:
    numeros = {t for t in _tokens_direccion(calle) if t.isdigit()}
    if not numeros:
        return False
    texto = _numeracion_como_maestro(texto, numeros, comuna_confirmada)
    numeros_texto = [t for t in _tokens_direccion(texto) if t.isdigit()]
    # Ninguna otra numeración en el texto: nunca se elige entre dos números.
    if sorted(set(numeros_texto)) != sorted(numeros):
        return False
    # Caso real 484838: el espacio omitido puede estar también entre la
    # calle y su numeración ("SANTA ISABEL585"). Separarlo no cambia ningún
    # carácter ni la numeración (ya exigida igual arriba); sin vía, la
    # tolerancia por token exigía además una comuna que no todo llamador
    # aporta (supresión de DESTINO_SIN_CONFIRMAR).
    texto = re.sub(r"(?<=[A-Z])(?=\d)", " ", texto)
    return _contiene_direccion(calle, texto) or _coincide_con_palabras_pegadas(calle, texto)


def _contiene_direccion(calle: str, texto: str) -> bool:
    return bool(re.search(rf"(?<![A-Z0-9]){re.escape(calle)}(?![A-Z0-9])", texto))


_RUIDO_TERRITORIAL_FINAL = frozenset({"CHILE", "REGION", "METROPOLITANA", "RM", "SANTIAGO", "DE"})


def calle_de_direccion_catalogo(direccion: object) -> str:
    """Calle + numeración de una dirección del catálogo (destinos/plantas),
    sin los segmentos territoriales que siguen ("GALVARINO 8501, QUILICURA,
    CHILE" -> "GALVARINO 8501"). Texto original, sin normalizar.

    Antes, cada sitio tomaba el segmento anterior a la PRIMERA coma. Caso real
    463990 (14/12/2026): la decisión humana registró "AV, CENTRAL 8260" (coma
    leída por OCR entre el tipo de vía y el nombre), el primer segmento quedaba
    en "AV", sin numeración, y el destino CONFIRMADO con coordenada desaparecía
    del índice de identidad: la ruta del destino humano se geocodificaba y caía
    en otro número de la avenida. Regla: si el primer segmento no trae ningún
    dígito y uno posterior sí, se unen los segmentos hasta el primero numerado,
    salvo que los segmentos previos sean sólo nombres territoriales (comuna,
    región, país: entonces la calle es el segmento numerado). Sin numeración en
    ningún segmento (o ya en el primero), el resultado es el de siempre."""
    texto = str(direccion or "")
    segmentos = texto.split(",")
    primero = segmentos[0]
    if len(segmentos) == 1 or any(c.isdigit() for c in primero):
        return primero
    indice = next((i for i, s in enumerate(segmentos) if any(c.isdigit() for c in s)), None)
    if indice is None:
        return primero
    from atlas_core.direccion_equivalente import comunas_en_sufijo

    previos = normalizar_nombre_destino(" ".join(segmentos[:indice])).split()
    if previos and comunas_en_sufijo(previos) is not None:
        return segmentos[indice].strip()
    return " ".join(s.strip() for s in segmentos[:indice + 1] if s.strip())


def _clave_fisica_destino(destino) -> tuple[tuple[str, ...], str]:
    comuna = forma_comparable_direccion(getattr(destino, "comuna", "") or "")
    tokens = forma_comparable_direccion(calle_de_direccion_catalogo(getattr(destino, "direccion", ""))).split()
    while tokens and (tokens[-1] in _RUIDO_TERRITORIAL_FINAL or tokens[-1] in comuna.split()):
        tokens.pop()
    return tuple(tokens), comuna


def _distancia_metros(a, b) -> float:
    from math import asin, cos, radians, sin, sqrt
    lat1, lon1, lat2, lon2 = map(radians, (a[0], a[1], b[0], b[1]))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6_371_000 * asin(sqrt(h))


DISTANCIA_MAXIMA_DESTINOS_EQUIVALENTES_M = 150.0
# Motivos de `motivo_destinos_no_consolidables` que sólo una persona puede
# resolver eligiendo la ubicación (misma calle, número y comuna).
MOTIVOS_RESOLUBLES_POR_ELECCION = frozenset({"COORDENADAS_DISTANTES", "SIN_COORDENADAS"})


def distancia_entre_destinos_m(a, b) -> float | None:
    """Metros entre las coordenadas de dos destinos; None si falta alguna."""
    try:
        return _distancia_metros((float(a.latitud), float(a.longitud)), (float(b.latitud), float(b.longitud)))
    except (TypeError, ValueError):
        return None


def consolidar_destinos_equivalentes(destinos: Iterable) -> list:
    """Varios destinos confirmados que son la MISMA dirección física (misma
    calle y numeración, misma comuna, sólo cambia el formato -- p. ej.
    "CAMINO LO RUIZ 2901, RENCA, CHILE" y "CAMINO LO RUIZ 2901") y cuyas
    coordenadas coinciden (≤150 m) son una sola coincidencia, no una
    ambigüedad. Devuelve uno con coordenadas. Si difieren en dirección,
    comuna o coordenadas, devuelve la lista intacta: el llamador se abstiene."""
    destinos = list(destinos)
    if len(destinos) < 2:
        return destinos
    claves = {_clave_fisica_destino(d) for d in destinos}
    if len(claves) != 1 or not any(t.isdigit() for t in next(iter(claves))[0]):
        return destinos
    con_coordenadas = []
    for destino in destinos:
        try:
            con_coordenadas.append((destino, (float(getattr(destino, "latitud", None)),
                                              float(getattr(destino, "longitud", None)))))
        except (TypeError, ValueError):
            continue
    if any(_distancia_metros(a[1], b[1]) > DISTANCIA_MAXIMA_DESTINOS_EQUIVALENTES_M
           for a in con_coordenadas for b in con_coordenadas):
        return destinos
    return [con_coordenadas[0][0] if con_coordenadas else destinos[0]]


# Consolidación explícita de un destino duplicado: mismo convenio que
# `migracion_destinos_globales` (el duplicado queda INACTIVO, conserva su ID,
# fuente y fecha de creación, y su observación nombra la identidad canónica).
# Las relaciones, el ledger y las métricas que lo citan no se reescriben.
MARCA_CONSOLIDACION_DESTINO = "CONSOLIDACION_DESTINO_DUPLICADO"
_PATRON_CONSOLIDACION_DESTINO = re.compile(
    rf"{MARCA_CONSOLIDACION_DESTINO}: identidad canónica ([0-9A-Fa-f-]{{36}})"
)


# Bloque P0 DESTINO EQUIVALENTE (auditoría 18/11/2026) -- R6, R3_4 y el
# registro conjunto creaban un destino nuevo cada vez que la dirección
# confirmada no coincidía LITERALMENTE con uno existente ("CAMINO LO RUIZ
# 2901" / "..., RENCA" / "..., RENCA, CHILE" fueron tres destinos
# confirmados; VISTA CLARA 2351 con comuna "Santiago" frente a Cerrillos),
# aunque la detección de la tarjeta ya usaba la comparación tolerante
# `direccion_confirmada_coincide`. Antes de crear se busca ahora en TODO el
# catálogo un destino del mismo punto: misma calle y numeración (núcleo sin
# la cola territorial, comparado con la tolerancia ya vigente en ambos
# sentidos) y misma comuna. Uno -> se reutiliza; varios, o comuna incierta,
# o una coordenada no verificable -> abstención (nunca se elige). La obra de
# la decisión desempata sólo con sus relaciones CONFIRMADAS.
MOTIVO_EQUIVALENTE_UNICO = "EQUIVALENTE_UNICO"
MOTIVO_EQUIVALENTE_DE_LA_OBRA = "EQUIVALENTE_DE_LA_OBRA"
MOTIVO_EQUIVALENTES_MULTIPLES = "EQUIVALENTES_MULTIPLES"
MOTIVO_EQUIVALENTE_COMUNA_INCIERTA = "EQUIVALENTE_COMUNA_INCIERTA"
MOTIVO_EQUIVALENTE_COORDENADA_NO_VERIFICABLE = "EQUIVALENTE_COORDENADA_NO_VERIFICABLE"
MOTIVO_EQUIVALENTE_COORDENADA_FUERA_DE_COMUNA = "EQUIVALENTE_COORDENADA_FUERA_DE_COMUNA"
MOTIVO_EQUIVALENTE_COORDENADA_CONTRADICTORIA = "EQUIVALENTE_COORDENADA_CONTRADICTORIA"
# Un PENDIENTE con coordenada sólo se reutiliza (y así se promueve) si esa
# coordenada cae en su comuna: alguna dirección de la comuna a <=1 km (mismo
# umbral que la coherencia territorial de `registro_obra_destino`).
DISTANCIA_COORDENADA_EN_COMUNA_M = 1000.0
_COLA_TERRITORIAL_NO_COMUNA = frozenset({
    "CHILE", "REGION", "REG", "METROPOLITANA", "RM", "DE", "DEL", "SANTIAGO",
})


def nucleo_direccion_equivalente(direccion: str) -> str:
    """Calle + numeración sin la cola territorial ("..., RENCA, CHILE",
    "... SANTIAGO NUNOA"). '' si, quitada esa cola, la dirección no termina
    en su numeración (p. ej. "9890 B", "55 SECTOR LA ESPERANZA", "S/N"): un
    calificador tras el número puede ser otro punto, así que no se iguala."""
    from atlas_core.territorio_chile import ESTADO_COMUNA_EXACTA, normalizar_comuna

    tokens = separar_numero_comuna(forma_comparable_direccion(direccion)).split()
    while tokens:
        if tokens[-1] in _COLA_TERRITORIAL_NO_COMUNA:
            tokens.pop()
            continue
        for largo in range(min(5, len(tokens) - 1), 0, -1):
            resultado = normalizar_comuna(" ".join(tokens[-largo:]))
            if resultado.estado == ESTADO_COMUNA_EXACTA and resultado.comuna:
                del tokens[-largo:]
                break
        else:
            break
    if tokens and tokens[0] == "CALLE":
        tokens = tokens[1:]
    if (
        len(tokens) < 2
        or not any(ch.isdigit() for ch in tokens[-1])
        or not any(not any(ch.isdigit() for ch in t) for t in tokens[:-1])
    ):
        return ""
    return " ".join(tokens)


def _comuna_de_destino(direccion: str, comuna_campo: str) -> tuple[str, bool]:
    """(comuna, cierta). Cierta = campo comuna exacto (no la etiqueta de
    ciudad "Santiago") sin contradicción con la que nombra la dirección, o
    la comuna inequívoca que nombra la dirección. ("", False) si se
    desconoce o es contradictoria; ("Santiago", False) para la etiqueta."""
    from atlas_core.rutas.destino_entrega import _comuna_documental_inequivoca, _comunas_explicitas
    from atlas_core.territorio_chile import ESTADO_COMUNA_EXACTA, normalizar_comuna

    resultado = normalizar_comuna(str(comuna_campo or ""))
    campo = resultado.comuna if resultado.estado == ESTADO_COMUNA_EXACTA and resultado.comuna else ""
    nombradas = _comunas_explicitas(direccion or "")
    nombrada = _comuna_documental_inequivoca(direccion or "") if nombradas else None
    if nombrada == "":
        return "", False  # la dirección nombra comunas en conflicto
    if campo and campo != "Santiago":
        if nombrada and nombrada not in (campo, "Santiago"):
            return "", False
        return campo, True
    if nombrada and nombrada != "Santiago":
        return nombrada, True
    if campo or nombrada:
        return "Santiago", False
    return "", False


def _relacion_comunas(a: tuple[str, bool], b: tuple[str, bool]) -> str:
    """MISMA, DISTINTA o INCIERTA (falta comuna, o sólo la etiqueta Santiago)."""
    from atlas_core.rutas.destino_entrega import _comunas_territorialmente_compatibles

    (comuna_a, cierta_a), (comuna_b, cierta_b) = a, b
    if cierta_a and cierta_b:
        return "MISMA" if comuna_a == comuna_b else "DISTINTA"
    if comuna_a and comuna_b and comuna_a != comuna_b and not _comunas_territorialmente_compatibles(comuna_a, comuna_b):
        return "DISTINTA"
    return "INCIERTA"


def _nucleos_equivalentes(nucleo_a: str, nucleo_b: str) -> bool:
    """Misma calle y numeración con la tolerancia OCR ya vigente, exigida
    en AMBOS sentidos (nunca contención de una calle dentro de otra)."""
    return bool(nucleo_a and nucleo_b) and (
        direccion_confirmada_coincide(nucleo_a, nucleo_b)
        and direccion_confirmada_coincide(nucleo_b, nucleo_a)
    )


def destino_consolidado_en(destino) -> str:
    """ID canónico al que una consolidación explícita retiró este destino
    ('' si sigue vigente o si se inactivó por otra razón)."""
    if getattr(destino, "estado_vigencia", "") != EstadoVigenciaDestino.INACTIVO.value:
        return ""
    marcas = _PATRON_CONSOLIDACION_DESTINO.findall(str(getattr(destino, "observacion", "") or ""))
    return marcas[-1] if marcas else ""


def motivo_destinos_no_consolidables(canonico, duplicado) -> str:
    """'' si ambos registros son, sin ambigüedad, el MISMO punto físico.

    Exige: misma calle y numeración; coordenadas de ambos a <=150 m; y la
    misma comuna, o bien que la dirección del duplicado nombre
    inequívocamente la comuna del canónico -- un campo comuna contradicho
    por la propia dirección confirmada no es otra ubicación. Ninguna de las
    dos direcciones puede nombrar otra comuna.

    La comuna que nombra una dirección se lee con la regla territorial ya
    vigente (`_comuna_documental_inequivoca`): "SANTIAGO MAIPU" es ciudad +
    comuna (Maipú), no dos comunas; dos comunas específicas, o "Santiago"
    junto a una comuna de otra región, siguen siendo contradictorias.
    Cualquier otra diferencia es un destino legítimamente distinto."""
    from atlas_core.rutas.destino_entrega import _comuna_documental_inequivoca, _comunas_explicitas
    from atlas_core.territorio_chile import ESTADO_COMUNA_EXACTA, normalizar_comuna

    if canonico.destino_id == duplicado.destino_id:
        return "MISMO_DESTINO"
    if canonico.estado_vigencia != EstadoVigenciaDestino.ACTIVO.value \
            or canonico.estado_calidad != EstadoCalidadDestino.CONFIRMADO.value:
        return "CANONICO_NO_CONFIRMADO_ACTIVO"
    if duplicado.estado_vigencia != EstadoVigenciaDestino.ACTIVO.value:
        return "DUPLICADO_NO_ACTIVO"
    calle_c, calle_d = _clave_fisica_destino(canonico)[0], _clave_fisica_destino(duplicado)[0]
    if not calle_c or calle_c != calle_d or not any(t.isdigit() for t in calle_c):
        return "DIRECCION_DISTINTA"
    try:
        punto_c = (float(canonico.latitud), float(canonico.longitud))
        punto_d = (float(duplicado.latitud), float(duplicado.longitud))
    except (TypeError, ValueError):
        return "SIN_COORDENADAS"
    if _distancia_metros(punto_c, punto_d) > DISTANCIA_MAXIMA_DESTINOS_EQUIVALENTES_M:
        return "COORDENADAS_DISTANTES"

    def comuna(texto: str) -> str:
        resultado = normalizar_comuna(str(texto or ""))
        return resultado.comuna if resultado.estado == ESTADO_COMUNA_EXACTA and resultado.comuna else ""

    def comuna_de_direccion(texto: str) -> str | None:
        """None si la dirección no nombra comuna; '' si nombra varias en conflicto."""
        return _comuna_documental_inequivoca(texto) if _comunas_explicitas(texto) else None

    comuna_c = comuna(canonico.comuna)
    if not comuna_c or comuna_de_direccion(canonico.direccion) not in (None, comuna_c):
        return "COMUNA_CANONICA_INCIERTA"
    nombrada_d = comuna_de_direccion(duplicado.direccion)
    if nombrada_d not in (None, comuna_c):
        return "COMUNA_DISTINTA"
    if comuna(duplicado.comuna) != comuna_c and nombrada_d != comuna_c:
        return "COMUNA_DISTINTA"
    return ""


def direccion_confirmada_coincide(
    calle_confirmada: str, texto_documental: str, *, comuna_confirmada: str = "",
) -> bool:
    """Corroboraci?n estructurada, conservadora y sin fuzzy matching libre.

    Conserva todas las anclas num?ricas y estructurales. Fuera de ellas admite
    s?lo un token largo, no estructural, con un typo OCR de un car?cter o un
    truncamiento/prefijo corto. La comuna se exige cuando el llamador aporta
    una comuna confirmada. La selecci?n entre varios destinos sigue siendo
    responsabilidad del llamador: m?s de una coincidencia debe abstenerse.
    """
    calle = forma_comparable_direccion(calle_confirmada)
    texto_original = forma_comparable_direccion(texto_documental)
    texto = separar_numero_comuna(texto_original)
    if (texto != texto_original and comuna_confirmada
            and not _comuna_confirmada_en_texto(comuna_confirmada, texto)):
        return False
    if not calle or not texto:
        return False
    # Secuencia completa, nunca parte de otro número ("2901" no está en "29011").
    if _contiene_direccion(calle, texto):
        return True
    if _coincide_con_numeracion_ocr(calle, texto, comuna_confirmada):
        return True
    if _coincide_con_otro_formato(calle, texto, comuna_confirmada):
        return True
    # Numeración OCR mixta ya fijada contra el número confirmado: los
    # números siguen siendo anclas exactas para la tolerancia de abajo.
    texto = _numeracion_mixta_como_maestro(calle, texto, comuna_confirmada)
    if not _anclas_fuertes_conservadas(calle, texto, comuna_confirmada):
        return False

    tokens_calle = _tokens_direccion(calle)
    tokens_texto = _tokens_direccion(texto)
    if not tokens_calle:
        return False
    # La tolerancia nunca puede elegir entre numeraciones distintas ni
    # descansar en el nombre de la obra. Exigimos la misma secuencia de
    # números en todo el texto documental y una vía física identificable.
    numeros_calle = [token for token in tokens_calle if token.isdigit()]
    numeros_texto = [token for token in tokens_texto if token.isdigit()]
    if not numeros_calle or numeros_calle != numeros_texto:
        return False
    vias = {"CALLE", "AVENIDA", "AV", "AVDA", "CAMINO", "PASAJE", "RUTA"}
    # Sin nombre de vía (caso real 482402, "SANTA ISABEL 585"), la comuna
    # confirmada presente reemplaza a la vía como ancla, y la tolerancia se
    # reduce a UNA sustitución de un carácter en un token largo (nunca
    # truncamiento ni dos ediciones).
    con_via = bool(set(tokens_calle) & vias)
    if not con_via and not _comuna_confirmada_en_texto(comuna_confirmada, texto):
        return False
    if any(token in vias and token not in tokens_calle for token in tokens_texto):
        return False
    # La ?nica tolerancia se aplica dentro de una secuencia completa de la
    # direcci?n maestra. Todo token salvo uno debe ser exacto; los n?meros y
    # las palabras estructurales ya fueron fijados arriba y nunca pasan aqu?.
    for inicio in range(len(tokens_texto) - len(tokens_calle) + 1):
        tolerados = 0
        anclas_exactas = 0
        for maestro, documental in zip(tokens_calle, tokens_texto[inicio:inicio + len(tokens_calle)]):
            if maestro == documental:
                if maestro.isdigit() or maestro in _TOKENS_ESTRUCTURALES_DIRECCION:
                    anclas_exactas += 1
                continue
            if maestro.isdigit() or maestro in _TOKENS_ESTRUCTURALES_DIRECCION:
                break
            if tolerados or not (
                _token_ocr_limitado(maestro, documental) if con_via
                else _sustitucion_ocr_unica(maestro, documental)
            ):
                break
            tolerados += 1
        else:
            # La v?a tolerante s?lo existe sobre una direcci?n ya anclada,
            # nunca sobre coincidencia nominal de obra/cliente.
            # Un prefijo recortado exige además lote/sitio/parcela y comuna
            # explícita. La sustitución de longitud igual conserva el umbral
            # anterior (vía + número), para no alterar OCR ya corroborado.
            truncado = any(
                a != b and len(b) < len(a)
                for a, b in zip(tokens_calle, tokens_texto[inicio:inicio + len(tokens_calle)])
            )
            anclas_truncamiento = (
                bool(comuna_confirmada)
                and bool(set(tokens_calle) & {"LOTE", "SITIO", "PARCELA"})
                and anclas_exactas >= 3
            )
            if tolerados == 1 and anclas_exactas >= (2 if con_via else 1) and (not truncado or anclas_truncamiento):
                return True

    # Separaci?n espuria OCR: conserva la conducta previa s?lo con n?meros
    # exactos y las dem?s anclas ya comprobadas; no introduce aproximaci?n.
    calle_compacta = "".join(calle.split())
    texto_compacto = "".join(texto.split())
    return bool(calle_compacta and calle_compacta in texto_compacto)


def clave_fisica_destino(direccion: str, comuna: str = "", region: str = "") -> tuple[str, str, str]:
    """Clave global exacta y conservadora; nunca fuzzy."""
    direccion_n = _texto_direccion_normalizado(direccion)
    if not direccion_n:
        raise ErrorCatalogoDestinos("dirección insuficiente para una identidad física")
    return direccion_n, normalizar_nombre_destino(comuna), normalizar_nombre_destino(region)


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _obligatorio(valor: str, campo: str) -> str:
    limpio = str(valor or "").strip()
    if not limpio:
        raise ErrorCatalogoDestinos(f"{campo} es obligatorio")
    return limpio


def _opcional(valor: str | None) -> str:
    return str(valor or "").strip()


def _validar_coordenadas(
    latitud: float | None, longitud: float | None
) -> tuple[float | None, float | None]:
    if (latitud is None) != (longitud is None):
        raise ErrorCatalogoDestinos("latitud y longitud deben informarse juntas")
    if latitud is not None and not -90 <= latitud <= 90:
        raise ErrorCatalogoDestinos("latitud debe estar entre -90 y 90")
    if longitud is not None and not -180 <= longitud <= 180:
        raise ErrorCatalogoDestinos("longitud debe estar entre -180 y 180")
    return latitud, longitud


def _validar_fecha(valor: str, campo: str) -> None:
    try:
        fecha = datetime.fromisoformat(valor)
    except (TypeError, ValueError) as error:
        raise ErrorCatalogoDestinos(f"{campo} debe ser una fecha ISO válida") from error
    if fecha.tzinfo is None:
        raise ErrorCatalogoDestinos(f"{campo} debe incluir zona horaria")


@dataclass(frozen=True)
class Destino:
    destino_id: str
    cliente_id: str
    nombre_destino: str
    nombre_normalizado: str
    codigo_destino: str
    direccion: str
    comuna: str
    region: str
    pais: str
    latitud: float | None
    longitud: float | None
    aliases: tuple[str, ...]
    estado_calidad: str
    estado_vigencia: str
    fuente: str
    observacion: str
    fecha_creacion: str
    fecha_modificacion: str

    def a_dict(self) -> dict[str, object]:
        datos = asdict(self)
        datos["aliases"] = list(self.aliases)
        return datos

    @classmethod
    def desde_dict(cls, datos: object) -> "Destino":
        if not isinstance(datos, dict):
            raise CatalogoDestinosCorruptoError("cada destino debe ser un objeto JSON")
        campos = set(cls.__dataclass_fields__)
        if set(datos) != campos or not isinstance(datos.get("aliases"), list):
            raise CatalogoDestinosCorruptoError("campos de destino incompatibles")
        try:
            destino = cls(**{**datos, "aliases": tuple(datos["aliases"])})
            _validar_destino(destino)
        except (TypeError, ErrorCatalogoDestinos) as error:
            raise CatalogoDestinosCorruptoError(str(error)) from error
        return destino


def _claves_identidad(destino: Destino) -> set[str]:
    return {
        normalizar_nombre_destino(valor)
        for valor in [destino.nombre_destino, *destino.aliases]
        if _opcional(valor)
    }


def _validar_destino(destino: Destino) -> None:
    _obligatorio(destino.destino_id, "destino_id")
    # `cliente_id` queda como procedencia histórica opcional; no es identidad.
    nombre = _obligatorio(destino.nombre_destino, "nombre_destino")
    if destino.nombre_normalizado != normalizar_nombre_destino(nombre):
        raise ErrorCatalogoDestinos("nombre_normalizado no corresponde a nombre_destino")
    _obligatorio(destino.pais, "pais")
    _obligatorio(destino.fuente, "fuente")
    try:
        EstadoCalidadDestino(destino.estado_calidad)
        EstadoVigenciaDestino(destino.estado_vigencia)
    except ValueError as error:
        raise ErrorCatalogoDestinos("estado de calidad o vigencia no permitido") from error
    _validar_coordenadas(destino.latitud, destino.longitud)
    claves_alias = [normalizar_nombre_destino(alias) for alias in destino.aliases]
    if any(not clave for clave in claves_alias):
        raise ErrorCatalogoDestinos("los alias no pueden estar vacíos")
    if len(claves_alias) != len(set(claves_alias)):
        raise ErrorCatalogoDestinos("el destino contiene alias duplicados")
    if destino.nombre_normalizado in claves_alias:
        raise ErrorCatalogoDestinos("un alias no puede duplicar el nombre del destino")
    _validar_fecha(destino.fecha_creacion, "fecha_creacion")
    _validar_fecha(destino.fecha_modificacion, "fecha_modificacion")


class CatalogoDestinos:
    """Administra destinos y valida su cliente al crear o reasignar."""

    def __init__(
        self,
        ruta: str | Path = "catalogos/destinos.json",
        *,
        ruta_clientes: str | Path = "catalogos/clientes.json",
        reloj: Callable[[], datetime] = _ahora_utc,
        generador_id: Callable[[], object] = uuid4,
    ) -> None:
        self.ruta = Path(ruta)
        self.ruta_clientes = Path(ruta_clientes)
        self._reloj = reloj
        self._generador_id = generador_id

    def listar(self, *, cliente_id: str | None = None) -> list[Destino]:
        destinos = self._leer()
        if cliente_id is None:
            return destinos
        buscado = str(cliente_id).strip()
        return [destino for destino in destinos if destino.cliente_id == buscado]

    def obtener(self, destino_id: str) -> Destino:
        destinos = self._leer()
        return destinos[self._indice(destinos, destino_id)]

    def buscar(
        self, texto: str, *, cliente_id: str | None = None
    ) -> ResultadoBusquedaDestino:
        clave = normalizar_nombre_destino(_obligatorio(texto, "texto"))
        destinos = [d for d in self.listar() if d.estado_vigencia == EstadoVigenciaDestino.ACTIVO.value]
        coincidencias = [destino for destino in destinos if clave in _claves_identidad(destino)]
        if len(coincidencias) == 1:
            return ResultadoBusquedaDestino(
                EstadoBusquedaDestino.COINCIDENCIA, coincidencias[0], 1
            )
        if len(coincidencias) > 1:
            return ResultadoBusquedaDestino(
                EstadoBusquedaDestino.AMBIGUA, None, len(coincidencias)
            )
        return ResultadoBusquedaDestino(EstadoBusquedaDestino.SIN_COINCIDENCIA)

    def resolver_direccion_global(self, direccion: str, *, comuna: str = "", region: str = "") -> ResultadoBusquedaDestino:
        clave = clave_fisica_destino(direccion, comuna, region)
        coincidencias = [d for d in self.listar() if d.estado_vigencia == EstadoVigenciaDestino.ACTIVO.value and clave_fisica_destino(d.direccion, d.comuna, d.region) == clave]
        if len(coincidencias) == 1:
            return ResultadoBusquedaDestino(EstadoBusquedaDestino.COINCIDENCIA, coincidencias[0], 1)
        if len(coincidencias) > 1:
            return ResultadoBusquedaDestino(EstadoBusquedaDestino.AMBIGUA, None, len(coincidencias))
        return ResultadoBusquedaDestino(EstadoBusquedaDestino.SIN_COINCIDENCIA)

    def crear_o_reutilizar_global(
        self, *, nombre_destino: str, direccion: str, comuna: str = "", region: str = "",
        pais: str = "CHILE", fuente: str, latitud: float | None = None, longitud: float | None = None,
        estado_calidad: EstadoCalidadDestino | str = EstadoCalidadDestino.PENDIENTE,
        destinos_obra: Iterable[str] = (),
    ) -> Destino:
        resuelto = self.buscar_reutilizable_global(
            direccion, comuna=comuna, region=region,
            latitud=latitud, longitud=longitud, destinos_obra=destinos_obra,
        )
        if resuelto.estado == EstadoBusquedaDestino.COINCIDENCIA:
            destino = resuelto.destino
            if resuelto.motivo:
                # Destino equivalente (no exacto): se reutiliza tal cual --
                # sólo puede promoverse a CONFIRMADO; nunca recibe
                # coordenadas nuevas por esta vía.
                latitud = longitud = None
            # Bloque RESOLUCIÓN R16 -- una dirección global ya existente
            # (misma clave física) que un llamador confirma ahora con
            # evidencia humana/externa nueva debe promoverse a CONFIRMADO
            # -- nunca quedarse en PENDIENTE para siempre sólo porque ya
            # existía. Nunca DEGRADA un destino (sólo promueve PENDIENTE/
            # REQUIERE_REVISION -> CONFIRMADO; jamás CONFIRMADO -> otra
            # cosa aquí), y sólo agrega coordenadas cuando el destino
            # existente aún no las tenía -- nunca sobrescribe una
            # coordenada ya presente con una nueva silenciosamente.
            estado_calidad_valor = EstadoCalidadDestino(estado_calidad).value
            necesita_coordenadas = (
                latitud is not None and longitud is not None
                and destino.latitud is None and destino.longitud is None
            )
            if (
                estado_calidad_valor == EstadoCalidadDestino.CONFIRMADO.value
                and destino.estado_calidad != EstadoCalidadDestino.CONFIRMADO.value
            ) or necesita_coordenadas:
                destino = self.editar(
                    destino.destino_id, modificacion_manual=True,
                    estado_calidad=(
                        EstadoCalidadDestino.CONFIRMADO
                        if estado_calidad_valor == EstadoCalidadDestino.CONFIRMADO.value else None
                    ),
                    latitud=latitud if necesita_coordenadas else None,
                    longitud=longitud if necesita_coordenadas else None,
                )
            return destino
        if resuelto.estado == EstadoBusquedaDestino.AMBIGUA:
            raise ErrorCatalogoDestinos(
                "dirección global ambigua" + (f": {resuelto.motivo}" if resuelto.motivo else "")
            )
        return self.crear(
            cliente_id="", nombre_destino=nombre_destino, direccion=direccion, comuna=comuna,
            region=region, pais=pais, fuente=fuente, latitud=latitud, longitud=longitud,
            estado_calidad=estado_calidad,
        )

    def buscar_reutilizable_global(
        self, direccion: str, *, comuna: str = "", region: str = "",
        latitud: float | None = None, longitud: float | None = None,
        destinos_obra: Iterable[str] = (),
    ) -> ResultadoBusquedaDestino:
        """Sólo lectura: qué destino global reutilizaría
        `crear_o_reutilizar_global` para esta dirección (COINCIDENCIA),
        si la búsqueda es AMBIGUA, o si crearía uno nuevo
        (SIN_COINCIDENCIA). Una vista previa usa esto para mostrar el
        destino real -- con sus coordenadas ya guardadas -- antes de
        confirmar nada."""
        resuelto = self.resolver_direccion_global(direccion, comuna=comuna, region=region)
        if resuelto.estado == EstadoBusquedaDestino.SIN_COINCIDENCIA and not normalizar_nombre_destino(region):
            # Caso real 475484 (CAMINO LO RUIZ 3099 / RENCA): sin región, la
            # clave exacta no ve el destino activo que ya tiene región -- y
            # el nuevo sin región se volvería duplicado en cuanto se
            # geocodifique. Misma dirección + misma comuna: uno se reutiliza,
            # varios son ambigüedad (nunca se crea ni se elige).
            direccion_n, comuna_n, _ = clave_fisica_destino(direccion, comuna, region)
            compatibles = [
                d for d in self.listar()
                if d.estado_vigencia == EstadoVigenciaDestino.ACTIVO.value
                and _texto_direccion_normalizado(d.direccion) == direccion_n
                and normalizar_nombre_destino(d.comuna) == comuna_n
            ]
            if len(compatibles) == 1:
                resuelto = ResultadoBusquedaDestino(EstadoBusquedaDestino.COINCIDENCIA, compatibles[0], 1)
            elif len(compatibles) > 1:
                resuelto = ResultadoBusquedaDestino(EstadoBusquedaDestino.AMBIGUA, None, len(compatibles))
        if resuelto.estado == EstadoBusquedaDestino.SIN_COINCIDENCIA:
            # La misma dirección de un destino ya consolidado se reutiliza en
            # su identidad canónica: nunca se recrea el duplicado retirado.
            resuelto = self._sucesor_consolidado(direccion, comuna=comuna, region=region)
        if resuelto.estado == EstadoBusquedaDestino.SIN_COINCIDENCIA:
            # Sólo cuando ninguna vía exacta encontró nada (su conducta no
            # cambia): antes de crear, un destino equivalente del catálogo.
            resuelto = self._equivalente_en_catalogo(
                direccion, comuna=comuna, latitud=latitud, longitud=longitud,
                destinos_obra=destinos_obra,
            )
        return resuelto

    def _equivalente_en_catalogo(
        self, direccion: str, *, comuna: str, latitud: float | None, longitud: float | None,
        destinos_obra: Iterable[str],
    ) -> ResultadoBusquedaDestino:
        """Ver bloque P0 DESTINO EQUIVALENTE. Sólo lectura."""
        nucleo = nucleo_direccion_equivalente(direccion)
        if not nucleo:
            return ResultadoBusquedaDestino(EstadoBusquedaDestino.SIN_COINCIDENCIA)
        comuna_nueva = _comuna_de_destino(direccion, comuna)
        candidatos: list[tuple[Destino, str]] = []
        for destino in self.listar():
            if destino.estado_vigencia != EstadoVigenciaDestino.ACTIVO.value:
                continue
            if not _nucleos_equivalentes(nucleo, nucleo_direccion_equivalente(destino.direccion)):
                continue
            relacion = _relacion_comunas(comuna_nueva, _comuna_de_destino(destino.direccion, destino.comuna))
            if relacion != "DISTINTA":
                candidatos.append((destino, relacion))
        if not candidatos:
            return ResultadoBusquedaDestino(EstadoBusquedaDestino.SIN_COINCIDENCIA)
        ids_obra = {str(i) for i in destinos_obra or ()}
        de_la_obra = [d for d, _ in candidatos if d.destino_id in ids_obra]
        if len(de_la_obra) == 1:
            elegido, motivo = de_la_obra[0], MOTIVO_EQUIVALENTE_DE_LA_OBRA
        elif len(candidatos) > 1 or len(de_la_obra) > 1:
            return ResultadoBusquedaDestino(
                EstadoBusquedaDestino.AMBIGUA, None, len(candidatos), MOTIVO_EQUIVALENTES_MULTIPLES,
            )
        elif candidatos[0][1] != "MISMA":
            return ResultadoBusquedaDestino(
                EstadoBusquedaDestino.AMBIGUA, None, 1, MOTIVO_EQUIVALENTE_COMUNA_INCIERTA,
            )
        else:
            elegido, motivo = candidatos[0][0], MOTIVO_EQUIVALENTE_UNICO
        motivo_abstencion = self._motivo_coordenada_no_reutilizable(
            elegido, comuna_nueva=comuna_nueva, latitud=latitud, longitud=longitud,
        )
        if motivo_abstencion:
            return ResultadoBusquedaDestino(EstadoBusquedaDestino.AMBIGUA, None, 1, motivo_abstencion)
        return ResultadoBusquedaDestino(EstadoBusquedaDestino.COINCIDENCIA, elegido, 1, motivo)

    def _motivo_coordenada_no_reutilizable(
        self, destino: Destino, *, comuna_nueva: tuple[str, bool],
        latitud: float | None, longitud: float | None,
    ) -> str:
        """'' si reutilizar `destino` no da autoridad a una coordenada dudosa."""
        if destino.latitud is None or destino.longitud is None:
            return ""
        punto = (float(destino.latitud), float(destino.longitud))
        if latitud is not None and longitud is not None and _distancia_metros(
            punto, (float(latitud), float(longitud)),
        ) > DISTANCIA_MAXIMA_DESTINOS_EQUIVALENTES_M:
            return MOTIVO_EQUIVALENTE_COORDENADA_CONTRADICTORIA
        if destino.estado_calidad == EstadoCalidadDestino.CONFIRMADO.value:
            return ""
        # PENDIENTE con coordenada: reutilizarlo la promovería a CONFIRMADA
        # (decisión de Javier 18/11/2026: sólo si cae en su comuna).
        comuna_destino = _comuna_de_destino(destino.direccion, destino.comuna)
        comuna = next((c for c, cierta in (comuna_destino, comuna_nueva) if cierta and c), "")
        if not comuna:
            return MOTIVO_EQUIVALENTE_COORDENADA_NO_VERIFICABLE
        from atlas_core.geografia.base_local import NOMBRE_ARCHIVO_PREDETERMINADO, BaseGeograficaLocalSQLite

        base = BaseGeograficaLocalSQLite(
            self.ruta.parent.parent / "datos_privados" / "geografia" / NOMBRE_ARCHIVO_PREDETERMINADO
        )
        try:
            cubre = base.comuna_cubre_punto(
                comuna=comuna, latitud=punto[0], longitud=punto[1], radio_m=DISTANCIA_COORDENADA_EN_COMUNA_M,
            )
        finally:
            base._cerrar_lectura()
        if cubre is None:
            return MOTIVO_EQUIVALENTE_COORDENADA_NO_VERIFICABLE
        return "" if cubre else MOTIVO_EQUIVALENTE_COORDENADA_FUERA_DE_COMUNA

    def _sucesor_consolidado(self, direccion: str, *, comuna: str, region: str) -> ResultadoBusquedaDestino:
        destinos = self.listar()
        por_id = {d.destino_id: d for d in destinos}
        direccion_n, comuna_n, _ = clave_fisica_destino(direccion, comuna, region)
        canonicos = set()
        for retirado in destinos:
            canonico = por_id.get(destino_consolidado_en(retirado))
            if canonico is None or _texto_direccion_normalizado(retirado.direccion) != direccion_n:
                continue
            if comuna_n and comuna_n not in {normalizar_nombre_destino(retirado.comuna),
                                             normalizar_nombre_destino(canonico.comuna)}:
                continue
            if canonico.estado_vigencia == EstadoVigenciaDestino.ACTIVO.value:
                canonicos.add(canonico.destino_id)
        if len(canonicos) == 1:
            return ResultadoBusquedaDestino(EstadoBusquedaDestino.COINCIDENCIA, por_id[canonicos.pop()], 1)
        if len(canonicos) > 1:
            return ResultadoBusquedaDestino(EstadoBusquedaDestino.AMBIGUA, None, len(canonicos))
        return ResultadoBusquedaDestino(EstadoBusquedaDestino.SIN_COINCIDENCIA)

    def crear(
        self,
        *,
        cliente_id: str,
        nombre_destino: str,
        pais: str,
        fuente: str,
        codigo_destino: str = "",
        direccion: str = "",
        comuna: str = "",
        region: str = "",
        latitud: float | None = None,
        longitud: float | None = None,
        aliases: Iterable[str] = (),
        estado_calidad: EstadoCalidadDestino | str = EstadoCalidadDestino.PENDIENTE,
        observacion: str = "",
    ) -> Destino:
        with bloqueo_sesion(self.ruta.parent, NOMBRE_LOCK_CATALOGO_DESTINOS):
            destinos = self._leer()
            cliente_limpio = self._validar_cliente_activo(cliente_id) if str(cliente_id or "").strip() else ""
            nombre = _obligatorio(nombre_destino, "nombre_destino")
            latitud, longitud = _validar_coordenadas(latitud, longitud)
            instante = self._instante_iso()
            destino = Destino(
                destino_id=str(self._generador_id()),
                cliente_id=cliente_limpio,
                nombre_destino=nombre,
                nombre_normalizado=normalizar_nombre_destino(nombre),
                codigo_destino=_opcional(codigo_destino),
                direccion=_opcional(direccion),
                comuna=_opcional(comuna),
                region=_opcional(region),
                pais=_obligatorio(pais, "pais"),
                latitud=latitud,
                longitud=longitud,
                aliases=tuple(_obligatorio(alias, "alias") for alias in aliases),
                estado_calidad=EstadoCalidadDestino(estado_calidad).value,
                estado_vigencia=EstadoVigenciaDestino.ACTIVO.value,
                fuente=_obligatorio(fuente, "fuente"),
                observacion=_opcional(observacion),
                fecha_creacion=instante,
                fecha_modificacion=instante,
            )
            _validar_destino(destino)
            self._validar_duplicado(destinos, destino)
            destinos.append(destino)
            self._escribir(destinos)
        from atlas_core.revalidacion_reactiva_tecnica import revalidar_tras_cambio_catalogo
        revalidar_tras_cambio_catalogo(self.ruta, destino=destino)
        return destino

    def editar(
        self,
        destino_id: str,
        *,
        modificacion_manual: bool = False,
        cliente_id: str | None = None,
        nombre_destino: str | None = None,
        codigo_destino: str | None = None,
        direccion: str | None = None,
        comuna: str | None = None,
        region: str | None = None,
        pais: str | None = None,
        latitud: float | None = None,
        longitud: float | None = None,
        limpiar_coordenadas: bool = False,
        estado_calidad: EstadoCalidadDestino | str | None = None,
        fuente: str | None = None,
        observacion: str | None = None,
    ) -> Destino:
        with bloqueo_sesion(self.ruta.parent, NOMBRE_LOCK_CATALOGO_DESTINOS):
            destinos = self._leer()
            indice = self._indice(destinos, destino_id)
            actual = destinos[indice]
            self._proteger(actual, modificacion_manual)
            cliente_nuevo = actual.cliente_id if cliente_id is None else (self._validar_cliente_activo(cliente_id) if str(cliente_id).strip() else "")
            nombre = actual.nombre_destino if nombre_destino is None else _obligatorio(nombre_destino, "nombre_destino")
            if limpiar_coordenadas:
                if latitud is not None or longitud is not None:
                    raise ErrorCatalogoDestinos("no combine limpiar_coordenadas con coordenadas")
                latitud_nueva = longitud_nueva = None
            elif latitud is None and longitud is None:
                latitud_nueva, longitud_nueva = actual.latitud, actual.longitud
            else:
                latitud_nueva, longitud_nueva = _validar_coordenadas(latitud, longitud)
            editado = Destino(
                destino_id=actual.destino_id,
                cliente_id=cliente_nuevo,
                nombre_destino=nombre,
                nombre_normalizado=normalizar_nombre_destino(nombre),
                codigo_destino=actual.codigo_destino if codigo_destino is None else _opcional(codigo_destino),
                direccion=actual.direccion if direccion is None else _opcional(direccion),
                comuna=actual.comuna if comuna is None else _opcional(comuna),
                region=actual.region if region is None else _opcional(region),
                pais=actual.pais if pais is None else _obligatorio(pais, "pais"),
                latitud=latitud_nueva,
                longitud=longitud_nueva,
                aliases=actual.aliases,
                estado_calidad=actual.estado_calidad if estado_calidad is None else EstadoCalidadDestino(estado_calidad).value,
                estado_vigencia=actual.estado_vigencia,
                fuente=actual.fuente if fuente is None else _obligatorio(fuente, "fuente"),
                observacion=actual.observacion if observacion is None else _opcional(observacion),
                fecha_creacion=actual.fecha_creacion,
                fecha_modificacion=self._instante_iso(),
            )
            _validar_destino(editado)
            self._validar_duplicado(destinos, editado, excluir_id=actual.destino_id)
            destinos[indice] = editado
            self._escribir(destinos)
        from atlas_core.revalidacion_reactiva_tecnica import revalidar_tras_cambio_catalogo
        revalidar_tras_cambio_catalogo(self.ruta, destino=editado)
        return editado

    def confirmar_coordenada_canonica(
        self, destino_id: str, *, latitud: float, longitud: float,
        actor: str, referencia: str,
    ) -> Destino:
        """Persiste una coordenada sólo por acto explícito y auditable.
        La autoridad queda en los campos ya canónicos del Destino: fuente,
        observación y fecha de modificación; no se crea otro catálogo."""
        actual = self.obtener(destino_id)
        actor = _obligatorio(actor, "actor")
        referencia = _obligatorio(referencia, "referencia")
        nota = (
            "COORDENADA_CANONICA_CONFIRMADA "
            f"actor={actor}; referencia={referencia}; fuente_previa={actual.fuente}"
        )
        if actual.latitud is not None and actual.longitud is not None:
            nota += f"; coordenada_previa={actual.latitud},{actual.longitud}"
        # El historial del destino (confirmaciones, aclaraciones, reversiones)
        # se conserva: la nota se agrega, nunca reemplaza la observación.
        previa = str(actual.observacion or "").strip()
        return self.editar(
            destino_id, modificacion_manual=True, latitud=latitud, longitud=longitud,
            fuente="COORDENADA_CANONICA_CONFIRMADA", observacion=f"{previa} | {nota}" if previa else nota,
        )

    def promover_coordenada_canonica_evidencia_fuerte(
        self, destino_id: str, *, latitud: float, longitud: float,
        proveedor: str, referencia: str,
    ) -> Destino:
        """Persiste sólo una promoción automática previamente evaluada.

        No confirma identidad: exige que el destino ya fuera CONFIRMADO y
        deja una procedencia distinta de la confirmación humana para que la
        auditoría pueda distinguir ambos actos.
        """
        actual = self.obtener(destino_id)
        if actual.estado_calidad != EstadoCalidadDestino.CONFIRMADO.value:
            raise ErrorCatalogoDestinos("un destino no confirmado no puede promover coordenada automática")
        if actual.latitud is not None or actual.longitud is not None:
            raise ErrorCatalogoDestinos("un destino con coordenada existente no puede sobrescribirse automáticamente")
        proveedor = _obligatorio(proveedor, "proveedor")
        referencia = _obligatorio(referencia, "referencia")
        nota = (
            "COORDENADA_CANONICA_EVIDENCIA_FUERTE "
            f"proveedor={proveedor}; referencia={referencia}; fuente_previa={actual.fuente}"
        )
        return self.editar(
            destino_id, modificacion_manual=True, latitud=latitud, longitud=longitud,
            fuente="COORDENADA_CANONICA_EVIDENCIA_FUERTE", observacion=nota,
        )

    def agregar_alias(
        self, destino_id: str, alias: str, *, modificacion_manual: bool = False
    ) -> Destino:
        with bloqueo_sesion(self.ruta.parent, NOMBRE_LOCK_CATALOGO_DESTINOS):
            destinos = self._leer()
            indice = self._indice(destinos, destino_id)
            actual = destinos[indice]
            self._proteger(actual, modificacion_manual)
            editado = replace(
                actual,
                aliases=(*actual.aliases, _obligatorio(alias, "alias")),
                fecha_modificacion=self._instante_iso(),
            )
            _validar_destino(editado)
            self._validar_duplicado(
                destinos, editado, excluir_id=actual.destino_id, error_alias=True
            )
            destinos[indice] = editado
            self._escribir(destinos)
        from atlas_core.revalidacion_reactiva_tecnica import revalidar_tras_cambio_catalogo
        revalidar_tras_cambio_catalogo(self.ruta, destino=editado)
        return editado

    def desactivar(
        self, destino_id: str, *, modificacion_manual: bool = False
    ) -> Destino:
        with bloqueo_sesion(self.ruta.parent, NOMBRE_LOCK_CATALOGO_DESTINOS):
            destinos = self._leer()
            indice = self._indice(destinos, destino_id)
            actual = destinos[indice]
            self._proteger(actual, modificacion_manual)
            if actual.estado_vigencia == EstadoVigenciaDestino.INACTIVO.value:
                return actual
            editado = replace(
                actual,
                estado_vigencia=EstadoVigenciaDestino.INACTIVO.value,
                fecha_modificacion=self._instante_iso(),
            )
            destinos[indice] = editado
            self._escribir(destinos)
            return editado

    def consolidar_destino_duplicado(
        self, canonico_id: str, duplicado_id: str, *, actor: str, referencia: str,
        ubicacion_elegida: bool = False,
    ) -> dict[str, object]:
        """Retira un duplicado del MISMO punto físico hacia su identidad canónica.

        Nunca borra: el duplicado queda INACTIVO con su ID, fuente, fechas y
        coordenadas; su observación registra la identidad canónica, el actor,
        la referencia y la vigencia previa. El canónico no se modifica. Las
        relaciones obra-destino, decisiones y métricas que citan el ID
        histórico siguen intactas (las lecturas de destinos vigentes ya omiten
        los inactivos). Idempotente para la misma pareja.

        ``ubicacion_elegida`` (P0 11/12/2026, SANTA ISABEL 585 / GALVARINO
        8501): la MISMA dirección (calle, número y comuna) registrada con
        dos puntos a más de 150 m, o uno sin coordenada, no es ambigüedad
        que el Motor pueda resolver; sólo una persona que elige la ubicación
        correcta la resuelve. Con esa elección explícita se admiten SÓLO
        esos dos motivos (`MOTIVOS_RESOLUBLES_POR_ELECCION`); otra calle,
        número o comuna sigue siendo un destino distinto. El duplicado
        conserva su coordenada y la nota registra la distancia."""
        actor = _obligatorio(actor, "actor")
        referencia = _obligatorio(referencia, "referencia")
        with bloqueo_sesion(self.ruta.parent, NOMBRE_LOCK_CATALOGO_DESTINOS):
            destinos = self._leer()
            canonico = destinos[self._indice(destinos, canonico_id)]
            indice = self._indice(destinos, duplicado_id)
            duplicado = destinos[indice]
            if destino_consolidado_en(duplicado) == canonico.destino_id:
                return {"canonico": canonico, "duplicado": duplicado, "idempotente": True}
            motivo = motivo_destinos_no_consolidables(canonico, duplicado)
            if motivo and not (ubicacion_elegida and motivo in MOTIVOS_RESOLUBLES_POR_ELECCION):
                raise ErrorCatalogoDestinos(f"destinos no consolidables: {motivo}")
            nota = (f"{MARCA_CONSOLIDACION_DESTINO}: identidad canónica {canonico.destino_id}; "
                    f"vigencia previa {duplicado.estado_vigencia}; comuna registrada {duplicado.comuna}; "
                    f"actor={actor}; referencia={referencia}; ID histórico preservado.")
            if motivo:
                distancia = distancia_entre_destinos_m(canonico, duplicado)
                nota += (f" Ubicación elegida por persona ({motivo}): coordenada retirada "
                         f"{duplicado.latitud},{duplicado.longitud}"
                         + (f" a {distancia:.0f} m del canónico." if distancia is not None else "."))
            previa = str(duplicado.observacion or "").strip()
            retirado = replace(
                duplicado,
                estado_vigencia=EstadoVigenciaDestino.INACTIVO.value,
                observacion=f"{previa} | {nota}" if previa else nota,
                fecha_modificacion=self._instante_iso(),
            )
            _validar_destino(retirado)
            destinos[indice] = retirado
            self._escribir(destinos)
        return {"canonico": canonico, "duplicado": retirado, "idempotente": False}

    def _validar_cliente_activo(self, cliente_id: str) -> str:
        buscado = _obligatorio(cliente_id, "cliente_id")
        try:
            cliente = CatalogoClientes(self.ruta_clientes).obtener(buscado)
        except ClienteNoEncontradoError as error:
            raise ClienteDestinoInvalidoError("cliente_id no existe") from error
        if cliente.estado_vigencia != EstadoVigenciaCliente.ACTIVO.value:
            raise ClienteDestinoInvalidoError("cliente_id está inactivo")
        return cliente.cliente_id

    @staticmethod
    def _proteger(destino: Destino, modificacion_manual: bool) -> None:
        if destino.estado_calidad == EstadoCalidadDestino.CONFIRMADO.value and not modificacion_manual:
            raise ModificacionDestinoProtegidaError(
                "El destino está confirmado; use una modificación manual explícita"
            )

    def _instante_iso(self) -> str:
        instante = self._reloj()
        if instante.tzinfo is None:
            instante = instante.replace(tzinfo=timezone.utc)
        return instante.astimezone(timezone.utc).isoformat()

    def _leer(self) -> list[Destino]:
        if not self.ruta.exists():
            return []
        # Ver `atlas_core.cache_validacion_catalogos`: sólo se omite la
        # validación de abajo si ESTE contenido exacto ya la pasó y no
        # cambió mientras se parseaba.
        huella = huella_contenido("catalogo_destinos", self.ruta)
        try:
            with self.ruta.open("r", encoding="utf-8") as archivo:
                contenido = json.load(archivo)
        except (OSError, json.JSONDecodeError) as error:
            raise CatalogoDestinosCorruptoError(f"No se pudo leer el catálogo: {error}") from error
        if not isinstance(contenido, dict) or contenido.get("version_formato") != VERSION_FORMATO:
            raise CatalogoDestinosCorruptoError("raíz o versión de formato no compatible")
        registros = contenido.get("destinos")
        if not isinstance(registros, list):
            raise CatalogoDestinosCorruptoError("destinos debe ser una lista")
        destinos = [Destino.desde_dict(registro) for registro in registros]
        contenido_estable = huella is not None and huella_contenido("catalogo_destinos", self.ruta) == huella
        if contenido_estable and ya_validado(huella):
            return destinos
        ids = [destino.destino_id for destino in destinos]
        if len(ids) != len(set(ids)):
            raise CatalogoDestinosCorruptoError("el catálogo contiene IDs duplicados")
        try:
            for destino in destinos:
                self._validar_duplicado(destinos, destino, excluir_id=destino.destino_id)
        except ErrorCatalogoDestinos as error:
            raise CatalogoDestinosCorruptoError(str(error)) from error
        if contenido_estable:
            registrar_validado(huella)
        return destinos

    def _escribir(self, destinos: Iterable[Destino]) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        contenido = {
            "version_formato": VERSION_FORMATO,
            "destinos": [destino.a_dict() for destino in destinos],
        }
        temporal: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", dir=self.ruta.parent,
                prefix=f".{self.ruta.name}.", suffix=".tmp", delete=False,
            ) as archivo:
                temporal = Path(archivo.name)
                json.dump(contenido, archivo, ensure_ascii=False, indent=2)
                archivo.write("\n")
                archivo.flush()
                os.fsync(archivo.fileno())
            os.replace(temporal, self.ruta)
        except OSError:
            if temporal is not None:
                temporal.unlink(missing_ok=True)
            raise

    @staticmethod
    def _indice(destinos: list[Destino], destino_id: str) -> int:
        buscado = str(destino_id or "").strip()
        for indice, destino in enumerate(destinos):
            if destino.destino_id == buscado:
                return indice
        raise DestinoNoEncontradoError(f"No existe el destino {buscado!r}")

    @staticmethod
    def _validar_duplicado(
        destinos: Iterable[Destino], candidato: Destino, *, excluir_id: str | None = None,
        error_alias: bool = False,
    ) -> None:
        for existente in destinos:
            if existente.destino_id == excluir_id:
                continue
            if candidato.estado_vigencia != EstadoVigenciaDestino.ACTIVO.value or existente.estado_vigencia != EstadoVigenciaDestino.ACTIVO.value:
                continue
            # Compatibilidad V1: los nombres/codigos/aliases no pueden chocar
            # dentro de una misma procedencia historica. Entre clientes no
            # definen identidad fisica y una busqueda textual se abstiene.
            if candidato.cliente_id and candidato.cliente_id == existente.cliente_id:
                if _claves_identidad(candidato) & _claves_identidad(existente):
                    error = AliasDestinoDuplicadoError if error_alias else DestinoDuplicadoError
                    raise error("El nombre, codigo o alias ya identifica otro destino")
            if (
                candidato.direccion and existente.direccion
                and _texto_direccion_normalizado(candidato.direccion)
                == _texto_direccion_normalizado(existente.direccion)
                and normalizar_nombre_destino(candidato.comuna)
                == normalizar_nombre_destino(existente.comuna)
                and normalizar_nombre_destino(candidato.region)
                == normalizar_nombre_destino(existente.region)
            ):
                raise DestinoDuplicadoError("La dirección ya pertenece a otro destino global activo")
