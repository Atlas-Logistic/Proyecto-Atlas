"""Motor de Evidencia -- Obras. Mismo patrón genérico
(`atlas_core.motor_evidencia`), aplicado al caso real que lo motivó: la
guía 464493 trae "EMPRESA CONST SIGRO SA" y Atlas ya tiene confirmada,
para el mismo cliente, la obra "EMPRESA CONST SIGRO" -- misma entidad,
sólo con un sufijo societario de más.

Deliberadamente NO se modifica `normalizar_nombre_obra`
(`atlas_core.catalogo_obras_destinos`): esa función decide identidad
EXACTA para deduplicar el catálogo real, ya validada en producción --
ensancharla para ignorar sufijos societarios arriesgaría fusionar en
silencio dos obras que de verdad son entidades legales distintas (p.ej.
"Constructora ABC SA" y "Constructora ABC SPA" podrían no ser la misma
empresa). En cambio, este módulo agrega una función NUEVA y calibrada,
`coincide_salvo_sufijo_societario`, que sólo SUGIERE la posible
coincidencia -- nunca decide identidad por sí sola. Mismo principio ya
usado para vehículos (`_diferencia_ocr_segura` sugiere, nunca autocorrige)."""
from __future__ import annotations

import re
import unicodedata
from typing import Callable, Iterable

from atlas_core.catalogo_obras_destinos import Obra, normalizar_nombre_obra
from atlas_core.motor_evidencia import (
    NIVEL_DOCUMENTAL_DEBIL, NIVEL_EXTERNO_CORPORATIVO, NIVEL_EXTERNO_DIRECTORIO, NIVEL_EXTERNO_OFICIAL,
    RESULTADO_ALTA_NUEVA, RESULTADO_CONTRADICCION_DOCUMENTAL, RESULTADO_RESUELTO_AUTOMATICAMENTE, RESULTADO_SUGERENCIA_HUMANA,
    CandidatoEvidencia, ResultadoEvidencia, elegir_mejor_candidato, hay_empate_en_el_tope,
)
from atlas_core.verificacion_externa import TIPO_FUENTE_CORPORATIVO, TIPO_FUENTE_DIRECTORIO, TIPO_FUENTE_OFICIAL, EvidenciaExterna

# Bloque 472339/CASA HELSINSKI -- nombre OCR aproximado ("INMOB CASA
# RELSINSKI SPA") + dirección documental ya resuelta por el pipeline
# determinista ("HELSINSKI 5810 LA REINA SANTIAGO", RUTA_CALCULADA) +
# fuente externa de alta confianza (sitio corporativo del desarrollador,
# inmobiliariaiknow.cl: "Casa Helsinski", Helsinski 5810, La Reina) que
# corrobora EXACTAMENTE esa misma dirección: la conjunción de una
# dirección documental YA demostrada real (no inventada por la fuente
# externa) con una fuente externa de alto nivel que corrobora esa misma
# dirección es más fuerte que cualquiera de las dos por separado --
# nunca se resuelve sola sólo por evidencia externa (ver más abajo).
# Palabras administrativas genéricas que nunca aportan a la comparación
# de una dirección (comuna/región/país repetidos de formas distintas
# entre el documento y la fuente externa).
_PALABRAS_ADMINISTRATIVAS_IGNORADAS = frozenset({"SANTIAGO", "REGION", "METROPOLITANA", "CHILE", "RM"})


def _normalizar_direccion_obra(valor: str) -> str:
    sin_tildes = unicodedata.normalize("NFD", str(valor or ""))
    sin_tildes = "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")
    solo_alfanumerico = re.sub(r"[^A-Za-z0-9]+", " ", sin_tildes).upper().strip()
    tokens = [t for t in solo_alfanumerico.split() if t not in _PALABRAS_ADMINISTRATIVAS_IGNORADAS]
    return " ".join(tokens)


def _direccion_obra_coincide(direccion_a: str, direccion_b: str) -> bool:
    """True sólo si ambas direcciones, normalizadas (sin tildes/puntuación/
    palabras administrativas genéricas), son la misma calle+número -- una
    coincide dentro de la otra. Nunca "misma comuna" ni "mismo texto
    parcial" -- eso no demuestra la misma dirección (Sección 8, caso B:
    nombre parecido pero dirección distinta nunca debe corroborar)."""
    normalizada_a = _normalizar_direccion_obra(direccion_a)
    normalizada_b = _normalizar_direccion_obra(direccion_b)
    if not normalizada_a or not normalizada_b:
        return False
    return normalizada_a == normalizada_b or normalizada_a in normalizada_b or normalizada_b in normalizada_a

# Sufijos societarios chilenos habituales -- lista pequeña y explícita,
# nunca "cualquier última palabra". Un único sufijo removido de CADA lado
# como máximo (nunca en cascada).
_SUFIJOS_SOCIETARIOS = ("SA", "LTDA", "SPA", "EIRL", "LIMITADA")

_NIVEL_POR_TIPO_FUENTE_EXTERNA = {
    TIPO_FUENTE_OFICIAL: NIVEL_EXTERNO_OFICIAL,
    TIPO_FUENTE_CORPORATIVO: NIVEL_EXTERNO_CORPORATIVO,
    TIPO_FUENTE_DIRECTORIO: NIVEL_EXTERNO_DIRECTORIO,
}


def _sin_sufijo_societario(tokens: tuple[str, ...]) -> tuple[str, ...]:
    if tokens and tokens[-1] in _SUFIJOS_SOCIETARIOS:
        return tokens[:-1]
    return tokens


def nombre_obra_documental_parece_incompleto(nombre: str) -> bool:
    """Detecta un recorte textual inequívoco, sin adivinar una identidad.

    Una última palabra alfabética de una sola letra, tras un nombre de obra
    sustantivo, suele ser el borde de un campo impreso/extraído (por ejemplo,
    ``CONSTRUCTORA INMOBILIARIA E``). No intenta completar ese texto: sólo
    impide que una entidad de catálogo con el mismo fragmento lo convierta en
    una identidad resuelta. Un prefijo así puede resolverse más adelante sólo
    contra una obra canónica completa y única.
    """
    tokens = tuple(normalizar_nombre_obra(nombre).split())
    return len(tokens) >= 3 and len(tokens[-1]) == 1 and tokens[-1].isalpha()


def coincide_salvo_sufijo_societario(nombre_a: str, nombre_b: str) -> bool:
    """True si dos nombres, ya normalizados por `normalizar_nombre_obra`,
    son IDÉNTICOS una vez que se retira -- como mucho -- un sufijo
    societario final de cada lado, y los textos originales normalizados
    NO eran ya idénticos (ese caso ni siquiera necesita esta función)."""
    tokens_a = tuple(normalizar_nombre_obra(nombre_a).split())
    tokens_b = tuple(normalizar_nombre_obra(nombre_b).split())
    if not tokens_a or not tokens_b or tokens_a == tokens_b:
        return False
    return _sin_sufijo_societario(tokens_a) == _sin_sufijo_societario(tokens_b)


def evaluar_evidencia_obra(
    *, nombre_documental: str, obras_confirmadas_mismo_cliente: tuple[Obra, ...] = (),
    evidencia_externa: tuple[EvidenciaExterna, ...] = (), direccion_documental_resuelta: str = "",
) -> ResultadoEvidencia:
    """Se invoca DESPUÉS de que la coincidencia exacta
    (`normalizar_nombre_obra`, ya usada por `regenerar_decisiones_persistidas`)
    falló -- nunca la reemplaza. Busca coincidencias por sufijo societario
    contra obras ya confirmadas del mismo cliente, y considera evidencia
    externa si se le entrega.

    `direccion_documental_resuelta` (Bloque 472339/CASA HELSINSKI, Sección
    2 del bloque): la dirección de ESTE documento ya resuelta por el
    pipeline determinista (geocoding/routing -- p.ej. `despachar_a_crudo`
    con `estado_ruta=RUTA_CALCULADA`), no la de la fuente externa. Cuando
    un candidato de evidencia externa OFICIAL/CORPORATIVO, sin
    contradicciones, corrobora exactamente esa misma dirección
    (`_direccion_obra_coincide`), y es el único candidato en el nivel más
    alto, la evidencia converge sin ambigüedad -- dos fuentes
    INDEPENDIENTES (el documento+routing propio de Atlas, y la fuente
    externa) coinciden en la misma dirección física, lo cual es
    estructuralmente más fuerte que cualquiera de las dos por separado.
    Sin esa corroboración de dirección (o sin `direccion_documental_
    resuelta` disponible), el techo sigue siendo CONTRADICCION_DOCUMENTAL
    -- nunca se resuelve sola sólo por existir un sitio corporativo
    (Sección 8, caso D: fuente débil/no corroborada nunca promueve)."""
    documental = str(nombre_documental or "").strip()
    if not documental:
        return ResultadoEvidencia(resultado=RESULTADO_SUGERENCIA_HUMANA, explicacion="Sin nombre documental que evaluar.")

    candidatos: list[CandidatoEvidencia] = []
    for obra in obras_confirmadas_mismo_cliente:
        if coincide_salvo_sufijo_societario(documental, obra.nombre_canonico):
            candidatos.append(CandidatoEvidencia(
                identificador=obra.obra_id, valor_canonico=obra.nombre_canonico,
                nivel=NIVEL_DOCUMENTAL_DEBIL, evidencias=("COINCIDE_SALVO_SUFIJO_SOCIETARIO",),
                conflictos=("TEXTO_DOCUMENTAL_DIFIERE",),
                razon_legible=(
                    f'Atlas considera "{obra.nombre_canonico}" porque ya está confirmada para este mismo '
                    f'cliente y coincide con "{documental}" salvo un sufijo societario (p.ej. "SA", "LTDA").'
                ),
            ))

    direccion_resuelta = str(direccion_documental_resuelta or "").strip()
    for evidencia in evidencia_externa:
        nivel = _NIVEL_POR_TIPO_FUENTE_EXTERNA.get(evidencia.tipo_fuente, NIVEL_DOCUMENTAL_DEBIL)
        direccion_corroborada = bool(
            direccion_resuelta and not evidencia.contradicciones
            and evidencia.tipo_fuente in (TIPO_FUENTE_OFICIAL, TIPO_FUENTE_CORPORATIVO)
            and _direccion_obra_coincide(evidencia.direccion, direccion_resuelta)
        )
        evidencias_candidato = ("EVIDENCIA_EXTERNA:" + evidencia.tipo_fuente,)
        if direccion_corroborada:
            evidencias_candidato += ("DIRECCION_DOCUMENTAL_CORROBORADA",)
            razon = (
                f'Atlas encontró "{evidencia.razon_social}" en una fuente externa '
                f"({evidencia.tipo_fuente.lower()}: {evidencia.fuente}) cuya dirección "
                f'("{evidencia.direccion}") coincide exactamente con la dirección ya resuelta de este '
                f'documento ("{direccion_resuelta}") -- dos fuentes independientes convergen en la misma '
                "dirección física, sin candidatas alternativas."
            )
        else:
            razon = (
                f'Atlas encontró "{evidencia.razon_social}" en una fuente externa '
                f"({evidencia.tipo_fuente.lower()}: {evidencia.fuente}) que corrobora "
                f"{', '.join(evidencia.campos_corroborados) or 'esta identidad'} -- pero una dirección o "
                "sitio web corporativo por sí solo no demuestra que exista una obra operacional en curso."
            )
        candidatos.append(CandidatoEvidencia(
            identificador=evidencia.rut or evidencia.razon_social, valor_canonico=evidencia.razon_social,
            nivel=nivel, evidencias=evidencias_candidato, conflictos=tuple(evidencia.contradicciones),
            razon_legible=razon,
            metadatos={
                "fuente": evidencia.fuente, "url": evidencia.url, "rut": evidencia.rut,
                "direccion": evidencia.direccion, "comuna": evidencia.comuna,
                "direccion_corroborada": direccion_corroborada,
            },
        ))

    if not candidatos:
        return ResultadoEvidencia(
            resultado=RESULTADO_ALTA_NUEVA,
            explicacion=f'"{documental}" no coincide con ninguna obra conocida del cliente ni con evidencia externa en contra.',
        )

    if hay_empate_en_el_tope(tuple(candidatos)):
        return ResultadoEvidencia(
            resultado=RESULTADO_SUGERENCIA_HUMANA, candidatos=tuple(candidatos),
            explicacion="Hay más de una candidata igualmente respaldada -- Atlas no elige arbitrariamente entre ellas.",
        )

    mejor = elegir_mejor_candidato(tuple(candidatos))
    assert mejor is not None
    # Bloque 472339/CASA HELSINSKI -- única vía que alcanza
    # RESUELTO_AUTOMATICAMENTE para obras: fuente externa OFICIAL/
    # CORPORATIVO, sin contradicciones, corroborando exactamente la
    # dirección ya resuelta del documento, Y sin empate en el tope (ya
    # descartado arriba). Fuera de esa combinación exacta, ninguna fuente
    # disponible para obras alcanza hoy el nivel de confirmación humana
    # estructural -- el resultado más fuerte posible es
    # CONTRADICCION_DOCUMENTAL (sugerir con fuerza, nunca resolver solo)
    # cuando la fuente es de alta confianza; el resto queda como
    # sugerencia. Ver la misma decisión de producto tomada para
    # VP6521->VP8521 en el bloque anterior -- esto no la afloja, agrega
    # una vía nueva y estrecha, calibrada sobre evidencia real.
    if mejor.nivel in (NIVEL_EXTERNO_OFICIAL, NIVEL_EXTERNO_CORPORATIVO) and mejor.metadatos.get("direccion_corroborada"):
        return ResultadoEvidencia(
            resultado=RESULTADO_RESUELTO_AUTOMATICAMENTE, candidatos=tuple(candidatos), explicacion=mejor.razon_legible,
        )
    if mejor.nivel in (NIVEL_EXTERNO_OFICIAL, NIVEL_EXTERNO_CORPORATIVO):
        return ResultadoEvidencia(
            resultado=RESULTADO_CONTRADICCION_DOCUMENTAL, candidatos=tuple(candidatos), explicacion=mejor.razon_legible,
        )
    return ResultadoEvidencia(
        resultado=RESULTADO_SUGERENCIA_HUMANA, candidatos=tuple(candidatos), explicacion=mejor.razon_legible,
    )


# --- Bloque FIX DE ACEPTACION -- caso real 460861 ---------------------
#
# "SALOMON SACK SA SAN BERNGARDO" (OCR) vs "SALOMON SACK SA SAN
# BERNARDO" (obra ya CONFIRMADA, mismo cliente): un solo carácter
# insertado en un solo token, el resto idéntico palabra por palabra --
# una variación ortográfica/OCR menor, no una obra nueva.
#
# A diferencia de `evaluar_evidencia_obra` (evidencia EXTERNA -- nunca
# resuelve sola, sólo sugiere: ver la decisión de producto ya tomada
# para VP6521->VP8521 arriba), esto es evidencia INTERNA/determinística
# contra el propio catálogo -- mismo principio ya probado en producción
# para patentes de vehículo (`catalogo_vehiculos._diferencia_ocr_segura`
# + `resolver_patente`: una diferencia de UN carácter, único candidato,
# se corrige sola sin pedir confirmación humana). Este bloque agrega el
# equivalente para obras: deliberadamente estrecho, nunca "fuzzy
# matching" general.

def _distancia_edicion(a: str, b: str) -> int:
    """Distancia de Levenshtein clásica (programación dinámica, sin
    dependencias externas) -- usada sólo para detectar variaciones
    ortográficas MÍNIMAS de un único token (ver
    `coincide_salvo_variacion_ortografica_menor`), nunca para comparar
    nombres completos ni para "fuzzy matching" general."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    anterior = list(range(len(b) + 1))
    for i, letra_a in enumerate(a, start=1):
        actual = [i] + [0] * len(b)
        for j, letra_b in enumerate(b, start=1):
            costo = 0 if letra_a == letra_b else 1
            actual[j] = min(
                anterior[j] + 1,  # eliminar
                actual[j - 1] + 1,  # insertar
                anterior[j - 1] + costo,  # sustituir
            )
        anterior = actual
    return anterior[-1]


# Piso de seguridad: un token más corto que esto es demasiado
# inespecífico para que una distancia de edición de 1 sea evidencia
# confiable (p.ej. "SA" vs "SA" ya sería idéntico, pero "SAN" vs "SAL"
# con sólo 3 letras es mucho menos concluyente que "BERNGARDO" vs
# "BERNARDO" con 8-9). Calibrado sobre el caso real del bloque, no
# arbitrario.
_LONGITUD_MINIMA_VARIACION_ORTOGRAFICA = 6


def coincide_salvo_variacion_ortografica_menor(nombre_a: str, nombre_b: str) -> bool:
    """True si dos nombres, ya normalizados por `normalizar_nombre_obra`,
    son IDÉNTICOS salvo por una diferencia ortográfica MÍNIMA en un
    único token -- caso real 460861. Deliberadamente estrecho:

    - mismo número de tokens en ambos nombres (nunca compensa una
      palabra de más/de menos);
    - TODOS los tokens idénticos salvo exactamente UNO (dos o más
      tokens distintos ya no es "variación menor", es abstención);
    - ese único token distinto tiene distancia de edición == 1 (una
      sola inserción/eliminación/sustitución, nunca una diferencia
      mayor);
    - el token más corto de ese par alcanza
      `_LONGITUD_MINIMA_VARIACION_ORTOGRAFICA` caracteres."""
    tokens_a = tuple(normalizar_nombre_obra(nombre_a).split())
    tokens_b = tuple(normalizar_nombre_obra(nombre_b).split())
    if not tokens_a or not tokens_b or tokens_a == tokens_b or len(tokens_a) != len(tokens_b):
        return False
    diferencias = [(x, y) for x, y in zip(tokens_a, tokens_b) if x != y]
    if len(diferencias) != 1:
        return False
    token_a, token_b = diferencias[0]
    if min(len(token_a), len(token_b)) < _LONGITUD_MINIMA_VARIACION_ORTOGRAFICA:
        return False
    return _distancia_edicion(token_a, token_b) == 1


def resolver_obra_por_variacion_ortografica_menor(
    *, nombre_documental: str, obras_confirmadas_mismo_cliente: tuple[Obra, ...] = (),
) -> Obra | None:
    """Bloque SEGURIDAD -- a diferencia de `evaluar_evidencia_obra`, esta
    función SÍ autoriza resolución automática (sin pasar por B1 ni por
    Javier), pero sólo bajo las condiciones más estrictas: exactamente
    UN candidato entre las obras ya CONFIRMADAS del mismo cliente
    (contexto/histórico compatible, Bloque SEGURIDAD) cuya única
    diferencia con el texto documental es una variación ortográfica
    menor de un solo token (`coincide_salvo_variacion_ortografica_menor`,
    contra el nombre canónico o cualquier alias ya aprendido). Con dos o
    más candidatos igualmente plausibles, o ninguno, se abstiene --
    nunca elige arbitrariamente entre obras reales similares."""
    documental = str(nombre_documental or "").strip()
    if not documental:
        return None
    candidatos = [
        obra for obra in obras_confirmadas_mismo_cliente
        if coincide_salvo_variacion_ortografica_menor(documental, obra.nombre_canonico)
        or any(coincide_salvo_variacion_ortografica_menor(documental, alias) for alias in obra.aliases_documentales)
    ]
    if len(candidatos) != 1:
        return None
    return candidatos[0]


# Bloque REVISIONES ESTANCADAS (caso real 473309) -- "AGP ACEROS DE
# CHILS SPA" (OCR) vs el propio CLIENTE ya resuelto "AGF ACEROS DE CHILE
# SPA" (evidencia independiente: RUT_COINCIDE + CATALOGO_CANONICO). A
# diferencia de `coincide_salvo_variacion_ortografica_menor` (calibrada
# para distinguir DOS OBRAS reales potencialmente distintas -- de ahí
# exigir un único token con distancia de edición == 1, abstenerse ante
# dos o más tokens distintos), acá el candidato de comparación es una
# identidad YA resuelta por evidencia mucho más fuerte que el propio
# texto (el RUT documental del cliente coincidió contra catálogo) -- no
# hay "dos entidades reales similares" entre las que elegir, sólo la
# pregunta de si el texto de `obra_destino` es simplemente ese mismo
# cliente, mal leído por OCR. Por eso tolera más de un token afectado,
# pero exige que la distancia de edición TOTAL sobre el nombre completo
# sea mínima (<=2, "errores OCR pequeños") y que el nombre sea lo
# bastante largo para que esa tolerancia no sea, por sí sola, ambigua.
_LONGITUD_MINIMA_CLIENTE_OBRA_OCR = 15
_DISTANCIA_MAXIMA_CLIENTE_OBRA_OCR = 2


def coincide_con_cliente_por_variacion_ortografica_menor(nombre_obra_documental: str, nombre_cliente: str) -> bool:
    """True si el texto documental de `obra_destino` es, con evidencia
    suficiente, una lectura OCR levemente degradada del nombre del propio
    CLIENTE ya resuelto (nunca de una obra) -- mismo número de tokens que
    `nombre_cliente`, ambos con al menos `_LONGITUD_MINIMA_CLIENTE_OBRA_OCR`
    caracteres normalizados, y distancia de edición total sobre el nombre
    completo <= `_DISTANCIA_MAXIMA_CLIENTE_OBRA_OCR`. El llamador es
    responsable de que `nombre_cliente` sea una identidad ya confirmada
    (nunca un texto documental sin resolver) -- esta función sólo compara
    texto, nunca decide identidad de cliente por sí sola."""
    documental = normalizar_nombre_obra(nombre_obra_documental)
    cliente = normalizar_nombre_obra(nombre_cliente)
    if not documental or not cliente or documental == cliente:
        return documental == cliente and bool(documental)
    if min(len(documental), len(cliente)) < _LONGITUD_MINIMA_CLIENTE_OBRA_OCR:
        return False
    if len(documental.split()) != len(cliente.split()):
        return False
    return _distancia_edicion(documental, cliente) <= _DISTANCIA_MAXIMA_CLIENTE_OBRA_OCR


def resolver_obra_por_prefijo_documental_confirmado(
    *, nombre_documental: str, obras_confirmadas_mismo_cliente: tuple[Obra, ...] = (),
) -> Obra | None:
    """Resuelve un recorte OCR sólo cuando éste es un prefijo inequívoco.

    No es fuzzy matching: exige al menos tres palabras, veinte caracteres y
    que el texto documental completo sea prefijo del nombre canónico o de un
    alias ya confirmado. El llamador debe además corroborar el destino
    confirmado del mismo documento; este helper sólo decide la identidad de
    obra y se abstiene ante más de un candidato.
    """
    documental = normalizar_nombre_obra(nombre_documental)
    if len(documental) < 20 or len(documental.split()) < 3:
        return None
    candidatos = []
    for obra in obras_confirmadas_mismo_cliente:
        claves = (obra.nombre_canonico, *obra.aliases_documentales)
        if any(normalizar_nombre_obra(clave).startswith(documental) for clave in claves):
            candidatos.append(obra)
    return candidatos[0] if len(candidatos) == 1 else None


# Bloque VARIACIÓN CORROBORADA POR DESTINO (caso real 475353) -- "PRODALAM
# SA TALCAEUANC" (OCR) vs la obra ya CONFIRMADA del mismo cliente cuyo
# alias es "PRODALAM SA TALCAHUANO": dos caracteres de diferencia en un
# único token, fuera del alcance de `coincide_salvo_variacion_ortografica_
# menor` (== 1). El texto solo no basta para tolerar más; lo que hace
# segura la relación es la conjunción con el destino CONFIRMADO de esa
# obra apareciendo en el MISMO documento -- igual que ya exige el camino
# por prefijo. Más estrecho en longitud (>= 8) para compensar la
# tolerancia extra; nunca fuzzy global.
_LONGITUD_MINIMA_VARIACION_CORROBORADA = 8
_DISTANCIA_MAXIMA_VARIACION_CORROBORADA = 2
_DESTINOS_AUSENTES = frozenset({"", "NO ENCONTRADO", "REVISAR", "ILEGIBLE"})


def _token_unico_distinto(nombre_a: str, nombre_b: str) -> tuple[str, str] | None:
    """El único par de tokens distinto entre dos nombres de igual número
    de tokens, o `None` si difieren en cero, dos o más tokens."""
    tokens_a = tuple(normalizar_nombre_obra(nombre_a).split())
    tokens_b = tuple(normalizar_nombre_obra(nombre_b).split())
    if not tokens_a or len(tokens_a) != len(tokens_b):
        return None
    diferencias = [(x, y) for x, y in zip(tokens_a, tokens_b) if x != y]
    return diferencias[0] if len(diferencias) == 1 else None


def _coincide_por_variacion_corroborable(nombre_documental: str, clave: str) -> tuple[str, str] | None:
    par = _token_unico_distinto(nombre_documental, clave)
    if par is None:
        return None
    token_documental, token_clave = par
    if min(len(token_documental), len(token_clave)) < _LONGITUD_MINIMA_VARIACION_CORROBORADA:
        return None
    if _distancia_edicion(token_documental, token_clave) > _DISTANCIA_MAXIMA_VARIACION_CORROBORADA:
        return None
    return par


def _token_es_otra_comuna_real(token_documental: str, token_candidato: str) -> bool:
    """True si el token documental es, tal cual, el nombre EXACTO de una
    comuna chilena distinta de la que nombra el token del candidato
    ("TALCA" vs "TALCAHUANO"): ahí la diferencia no es ruido OCR sino
    otro lugar real, y la variación no puede absorberla."""
    from atlas_core.territorio_chile import ESTADO_COMUNA_EXACTA, normalizar_comuna

    documental = normalizar_comuna(token_documental)
    if documental.estado != ESTADO_COMUNA_EXACTA:
        return False
    return documental.comuna != normalizar_comuna(token_candidato).comuna


def resolver_obra_por_variacion_ortografica_corroborada_por_destino(
    *, nombre_documental: str, direccion_documental: str,
    obras_confirmadas_mismo_cliente: tuple[Obra, ...] = (),
    destinos_confirmados_de_obra: Callable[[Obra], Iterable[object]],
) -> Obra | None:
    """Resuelve una variación OCR de hasta dos caracteres en un único token
    sólo si el destino CONFIRMADO de la obra candidata coincide con la
    dirección de este mismo documento.

    Condiciones (todas): obras CONFIRMADAS/ACTIVAS del cliente ya resuelto
    (responsabilidad del llamador); mismo número de tokens y exactamente
    uno distinto, contra canónico o alias; ese token con distancia <= 2 y
    largo >= 8; exactamente UN candidato textual (si hay dos, se abstiene
    aunque sólo uno tenga destino a favor); y un destino confirmado de esa
    obra coincide (`direccion_confirmada_coincide`) con la dirección
    documental. Se abstiene además si la dirección falta, es placeholder o
    está degradada, o si el token documental es otra comuna real."""
    documental = str(nombre_documental or "").strip()
    texto_direccion = _direccion_documental_comparable(direccion_documental)
    if not documental or not texto_direccion:
        return None

    candidatos: list[tuple[Obra, tuple[str, str]]] = []
    for obra in obras_confirmadas_mismo_cliente:
        for clave in (obra.nombre_canonico, *obra.aliases_documentales):
            par = _coincide_por_variacion_corroborable(documental, clave)
            if par is not None:
                candidatos.append((obra, par))
                break
    if len(candidatos) != 1:
        return None
    obra, (token_documental, token_candidato) = candidatos[0]
    if _token_es_otra_comuna_real(token_documental, token_candidato):
        return None
    return obra if _destino_confirmado_coincide(obra, texto_direccion, destinos_confirmados_de_obra) else None


def _direccion_documental_comparable(direccion_documental: str) -> str:
    """Dirección documental normalizada, o "" si falta, es placeholder o
    está degradada (nunca corrobora una identidad)."""
    from atlas_core.catalogo_destinos import normalizar_nombre_destino
    from atlas_core.rutas.destino_entrega import texto_destino_degradado

    direccion = str(direccion_documental or "").strip()
    if direccion.upper() in _DESTINOS_AUSENTES or texto_destino_degradado(direccion):
        return ""
    return normalizar_nombre_destino(direccion)


def _destino_confirmado_coincide(
    obra: Obra, texto_direccion: str, destinos_confirmados_de_obra: Callable[[Obra], Iterable[object]],
) -> bool:
    from atlas_core.catalogo_destinos import (
        calle_de_direccion_catalogo, direccion_confirmada_coincide, normalizar_nombre_destino,
    )

    for destino in destinos_confirmados_de_obra(obra):
        calle = normalizar_nombre_destino(calle_de_direccion_catalogo(getattr(destino, "direccion", "")))
        if calle and direccion_confirmada_coincide(calle, texto_direccion):
            return True
    return False


# Caso real 475603 -- "INMOB CASA HELSINS": el borde de la columna impresa
# cortó el nombre a mitad de palabra ("HELSINSKI SPA"). El prefijo sin
# corroborar exige 20 caracteres y un último token de una sola letra; aquí
# la identidad la sostiene el destino CONFIRMADO de la obra presente en el
# mismo documento, igual que en la variación corroborada de arriba.
_TOKENS_MINIMOS_RECORTE_CORROBORADO = 3
_LONGITUD_MINIMA_TOKEN_RECORTADO = 4


def resolver_obra_por_recorte_corroborado_por_destino(
    *, nombre_documental: str, direccion_documental: str,
    obras_confirmadas_mismo_cliente: tuple[Obra, ...] = (),
    destinos_confirmados_de_obra: Callable[[Obra], Iterable[object]],
) -> Obra | None:
    """Resuelve un nombre de obra recortado al final por el borde del campo.

    Condiciones (todas): al menos tres tokens; todos menos el último
    idénticos al inicio del canónico o de un alias de una obra CONFIRMADA/
    ACTIVA del mismo cliente (responsabilidad del llamador); el último es
    prefijo estricto (>= 4 caracteres) del token correspondiente, o el
    nombre documental termina en un token completo antes que la clave;
    exactamente UNA obra candidata; y un destino confirmado de esa obra
    coincide con la dirección de este documento. Se abstiene si el último
    token es otra comuna real. El recorte nunca debe aprenderse como alias."""
    documental = normalizar_nombre_obra(nombre_documental)
    tokens = documental.split()
    texto_direccion = _direccion_documental_comparable(direccion_documental)
    if len(tokens) < _TOKENS_MINIMOS_RECORTE_CORROBORADO or not texto_direccion:
        return None
    if len(tokens[-1]) < _LONGITUD_MINIMA_TOKEN_RECORTADO:
        return None

    candidatos: list[tuple[Obra, str]] = []
    for obra in obras_confirmadas_mismo_cliente:
        for clave in (obra.nombre_canonico, *obra.aliases_documentales):
            tokens_clave = normalizar_nombre_obra(clave).split()
            if len(tokens_clave) < len(tokens) or tokens_clave == tokens:
                continue
            if tokens_clave[: len(tokens) - 1] != tokens[:-1]:
                continue
            if tokens_clave[len(tokens) - 1].startswith(tokens[-1]):
                candidatos.append((obra, tokens_clave[len(tokens) - 1]))
                break
    if len({obra.obra_id for obra, _ in candidatos}) != 1:
        return None
    obra, token_candidato = candidatos[0]
    if tokens[-1] != token_candidato and _token_es_otra_comuna_real(tokens[-1], token_candidato):
        return None
    return obra if _destino_confirmado_coincide(obra, texto_direccion, destinos_confirmados_de_obra) else None


# Bloque RUIDO OCR INICIAL (caso real 472516) -- un artefacto de OCR real
# (checkbox/viñeta/numeración de renglón mal leída) puede anteponer un
# token corto puramente numérico al nombre real de la obra -- "1
# CONSTRUCTORA LO BLANCO SPA" en vez de "CONSTRUCTORA LO BLANCO SPA".
# Deliberadamente estrecho: sólo 1-2 dígitos, sólo al INICIO, sólo
# aceptado si el texto que queda coincide EXACTO (normalizado) con una
# obra ya CONFIRMADA de ese mismo cliente -- nunca fuzzy, nunca combina
# con la variación ortográfica de arriba (ver docstring).
_PATRON_RUIDO_NUMERICO_INICIAL = re.compile(r"^\s*[0-9]{1,2}\s+")


def resolver_obra_por_ruido_ocr_inicial(
    *, nombre_documental: str, obras_confirmadas_mismo_cliente: tuple[Obra, ...] = (),
) -> Obra | None:
    """Resuelve un token numérico corto (1-2 dígitos) pegado al INICIO del
    nombre documental cuando, al quitarlo, el texto restante coincide
    EXACTO (normalizado) con una obra ya CONFIRMADA del mismo cliente.

    No es fuzzy matching sobre el resto del nombre -- eso sigue siendo
    terreno exclusivo de `resolver_obra_por_variacion_ortografica_menor`
    (y ambas pueden combinarse: el llamador puede intentar esta función
    primero y, si no resuelve, pasar el texto ya sin el prefijo numérico
    a la variación ortográfica). Se abstiene si el texto no trae ningún
    prefijo numérico que quitar, o ante más de un candidato."""
    documental = str(nombre_documental or "").strip()
    if not documental:
        return None
    sin_ruido = _PATRON_RUIDO_NUMERICO_INICIAL.sub("", documental, count=1)
    if sin_ruido == documental or not sin_ruido.strip():
        return None
    clave_sin_ruido = normalizar_nombre_obra(sin_ruido)
    if not clave_sin_ruido:
        return None
    candidatos = [
        obra for obra in obras_confirmadas_mismo_cliente
        if clave_sin_ruido == normalizar_nombre_obra(obra.nombre_canonico)
        or any(clave_sin_ruido == normalizar_nombre_obra(alias) for alias in obra.aliases_documentales)
    ]
    return candidatos[0] if len(candidatos) == 1 else None
