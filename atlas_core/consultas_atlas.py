"""Consultas Atlas V1 -- pregunta natural sobre la operación real,
respondida con cifras que salen SIEMPRE del dataset ya persistido
(`viajes.csv`, el mismo reporte que ya consume Desktop), nunca de un
LLM. Separación estricta (Bloque 1 del ticket):

    INTERPRETACIÓN (natural language -> `ConsultaAtlas`, determinística
    cuando es posible, B1 sólo cuando hace falta -- ver
    `interpretador_consultas.py`)
    vs
    CÁLCULO (`ejecutar_consulta_atlas`, siempre este módulo, siempre
    determinístico, nunca el LLM).

Read-only: este módulo nunca escribe nada -- ni al dataset, ni a
catálogos, ni a `decisiones_pendientes.json`. Sólo lee `viajes.csv` y
devuelve un `ResultadoConsultaAtlas`."""

from __future__ import annotations

import csv
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Mapping, Sequence

from atlas_core.registro_eventos_operacionales import (
    GESTION_ENVIADA,
    GESTION_PENDIENTE_RESPUESTA,
    GESTION_REPORTADA,
    ESTADOS_GESTION_SOPORTADOS,
)

SEPARADOR_MULTIVALOR = " | "

# --- Bloque ANALYTICS V1 -- estado de gestión de eventos (Bloque 1 del
# ticket real: "aprobadas" vs "en espera"). Reutiliza EXACTAMENTE las
# constantes canónicas de `registro_eventos_operacionales.py` -- nunca
# una copia paralela. "EN_ESPERA" es un valor SIMBÓLICO (nunca un estado
# real que un evento pueda tener) que agrupa los estados operacionales
# ya definidos como "a la espera de una respuesta" en ese mismo módulo
# (`estado_revision_viajes`, `pendientes_gestion`) -- la única fuente de
# verdad de qué significa "en espera", nunca inventada aquí de nuevo.
# "Sin estado_gestion" (evento cuyo tipo no requiere gestión) NUNCA
# coincide con esta ni con ninguna otra macro -- ausente significa "no
# aplica", no "pendiente" (ver docstring de `registro_eventos_
# operacionales.ESTADOS_GESTION_SOPORTADOS`).
ESTADO_GESTION_EN_ESPERA = "EN_ESPERA"
ESTADOS_GESTION_EQUIVALENTES = {
    ESTADO_GESTION_EN_ESPERA: (GESTION_REPORTADA, GESTION_ENVIADA, GESTION_PENDIENTE_RESPUESTA),
}
ESTADOS_GESTION_FILTRABLES = ESTADOS_GESTION_SOPORTADOS | {ESTADO_GESTION_EN_ESPERA}

# --- Bloque 3: métricas V1 -- exactamente las que el dataset real puede
# calcular sin inventar ningún dato. ---
METRICA_COUNT_VIAJES = "COUNT_VIAJES"
METRICA_COUNT_GUIAS = "COUNT_GUIAS"
METRICA_SUM_PESO = "SUM_PESO"
METRICA_SUM_KM = "SUM_KM"
METRICA_SUM_TIEMPO = "SUM_TIEMPO"
METRICA_LISTAR_VIAJES = "LISTAR_VIAJES"
# Bloque B1 V2 -- "cuántos choferes trabajaron" NO es COUNT_VIAJES: cuenta
# personas distintas, nunca filas/guías (Bloque 4.C del ticket).
METRICA_COUNT_DISTINCT_CHOFER = "COUNT_DISTINCT_CHOFER"
# Bloque B1 V2 -- dominio INCIDENCIAS_DOCUMENTALES, nunca calculado
# contando viajes REVISAR (Bloque 4.A/9 del ticket).
METRICA_COUNT_INCIDENCIAS = "COUNT_INCIDENCIAS"
# Bloque UNIVERSAL V1 (Bloque 9/19 del ticket) -- dominio EVENTOS
# (estadías, devoluciones, doble vuelta, y CUALQUIER tipo de evento
# futuro -- el ejecutor nunca valida `tipo_evento` contra una lista
# cerrada, ver `eventos_operacionales.py`).
METRICA_COUNT_EVENTOS = "COUNT_EVENTOS"
METRICA_COUNT_DISTINCT_VIAJE = "COUNT_DISTINCT_VIAJE"
METRICA_LIST_DISTINCT_CHOFER = "LIST_DISTINCT_CHOFER"
METRICA_LIST_VIAJES = "LIST_VIAJES"
# Bloque UNIVERSAL V1 (Bloque 8 del ticket) -- RELACIÓN genérica sobre
# el dominio VIAJES: "qué patentes ha usado Retamal", "con qué chofer
# está vinculada JF4288", "qué cliente aparece en el viaje X" son todas
# la MISMA operación (proyectar los valores distintos de un campo
# relacionado sobre los viajes que cumplen el filtro) -- nunca un
# comando nuevo por combinación. Ver `relacion` en `ConsultaAtlas`.
METRICA_LIST_RELACION = "LIST_RELACION"
# Bloque UNIVERSAL V1.1 (Bloque 2 del ticket) -- "cuántas patentes/
# clientes/obras/destinos/comunas/materiales", genérico sobre cualquier
# RELACIÓN ya soportada (`RELACIONES_SOPORTADAS`): cuenta los valores
# DISTINTOS proyectados, en vez de listarlos (`METRICA_LIST_RELACION` ya
# hace la proyección; esta métrica reutiliza exactamente el mismo camino
# de código y sólo cambia qué se devuelve -- el largo, no la lista).
# Deliberadamente NO reemplaza `METRICA_COUNT_DISTINCT_CHOFER` (ese
# camino queda intacto, ya probado en producción) -- cubre las demás
# dimensiones para las que hoy no existe ningún conteo dedicado.
METRICA_COUNT_DISTINCT_RELACION = "COUNT_DISTINCT_RELACION"
METRICA_COUNT_PATENTES_SIN_CHOFER = "COUNT_PATENTES_SIN_CHOFER"
# Suma de adicionales CONFIRMADOS (pesos) de los viajes que cumplen el
# filtro. Los pendientes nunca se suman: su monto no está registrado.
METRICA_SUM_ADICIONAL = "SUM_ADICIONAL"

# --- Observaciones operacionales por viaje (adicionales, motivo, lugar de
# retiro). Columnas VIRTUALES: no existen en `viajes.csv`; las agrega
# `consulta_adicionales.indexar_observaciones` a partir del registro
# canónico de eventos antes de ejecutar. Un filtro de observaciones sobre
# filas sin estas columnas es un error, nunca "cero coincidencias". ---
ADICIONAL_CONFIRMADO = "CONFIRMADO"
ADICIONAL_PENDIENTE = "PENDIENTE"
COLUMNA_OBSERVACIONES = "_observaciones"
COLUMNA_OBSERVACIONES_TEXTO = "_observaciones_texto"
# Líneas de observación del viaje (todas sus notas, una línea por línea
# escrita, sin repetir la misma línea de otra nota): para los listados.
COLUMNA_OBSERVACIONES_LINEAS = "_observaciones_lineas"
COLUMNA_ADICIONAL_ESTADO = "_adicional_estado"
COLUMNA_ADICIONAL_MONTOS = "_adicional_montos"
COLUMNA_ADICIONAL_DECLARADO = "_adicional_declarado"
COLUMNA_ADICIONAL_ORIGEN = "_adicional_origen"
# Viaje con monto confirmado que ademas tiene otra observacion de adicional
# sin monto inequivoco: se informa, nunca se suma ni se oculta.
COLUMNA_ADICIONAL_OTRAS_PENDIENTES = "_adicional_otras_pendientes"
FILTROS_OBSERVACION = ("observacion", "adicional", "adicional_estado")
# Comparadores canónicos del filtro `adicional` ("CUALQUIERA" o
# "<COMPARADOR> <monto>[,<monto>...]").
COMPARADORES_ADICIONAL = ("IGUAL", "MAYOR", "MENOR", "MAYOR_IGUAL", "MENOR_IGUAL")
METRICAS_SOPORTADAS = frozenset({
    METRICA_COUNT_VIAJES, METRICA_COUNT_GUIAS, METRICA_SUM_PESO,
    METRICA_SUM_KM, METRICA_SUM_TIEMPO, METRICA_LISTAR_VIAJES,
    METRICA_COUNT_DISTINCT_CHOFER, METRICA_COUNT_INCIDENCIAS,
    METRICA_COUNT_EVENTOS, METRICA_LIST_RELACION, METRICA_COUNT_DISTINCT_RELACION,
    METRICA_COUNT_DISTINCT_VIAJE, METRICA_LIST_DISTINCT_CHOFER, METRICA_LIST_VIAJES,
    METRICA_COUNT_PATENTES_SIN_CHOFER, METRICA_SUM_ADICIONAL,
})
_UNIDADES_POR_METRICA = {
    METRICA_SUM_ADICIONAL: "pesos",
    METRICA_COUNT_VIAJES: "viajes", METRICA_COUNT_GUIAS: "guías",
    # Bloque 10 -- "km calculados", nunca "km" a secas: `distancia_km`
    # sale del ruteo (ORS driving-hgv), no de un GPS real de recorrido
    # (Ruta GPS V1 no existe todavía) -- nunca sugerir lo contrario.
    METRICA_SUM_PESO: "kg", METRICA_SUM_KM: "km calculados", METRICA_SUM_TIEMPO: "min",
    METRICA_LISTAR_VIAJES: "viajes", METRICA_COUNT_DISTINCT_CHOFER: "choferes",
    METRICA_COUNT_INCIDENCIAS: "incidencias", METRICA_COUNT_EVENTOS: "eventos",
    METRICA_LIST_RELACION: "valores", METRICA_COUNT_DISTINCT_RELACION: "valores",
    METRICA_COUNT_DISTINCT_VIAJE: "viajes", METRICA_LIST_DISTINCT_CHOFER: "choferes", METRICA_LIST_VIAJES: "viajes",
    METRICA_COUNT_PATENTES_SIN_CHOFER: "patentes sin asociación de chofer",
}

# --- Bloque B1 V2 (Bloque 3 del ticket): DOMINIO -- una ConsultaAtlas ya
# no asume implícitamente "viajes.csv". VIAJES sigue siendo el default
# (compatibilidad total con toda consulta V1 existente, que nunca fija
# `dominio`); INCIDENCIAS_DOCUMENTALES es el único dominio adicional que
# este bloque implementa realmente -- sin sobrediseñar dominios que
# ningún caso real pide todavía (CHOFERES/VEHICULOS/CLIENTES/
# OBRAS_DESTINOS del Bloque 3 del ticket son, hoy, siempre una MÉTRICA o
# un FILTRO sobre el dominio VIAJES, nunca un dominio propio -- extender
# esto a un dominio real de verdad es la misma mecánica, cuando haga
# falta)."""
DOMINIO_VIAJES = "VIAJES"
DOMINIO_INCIDENCIAS_DOCUMENTALES = "INCIDENCIAS_DOCUMENTALES"
# Bloque UNIVERSAL V1 -- eventos operacionales (estadía, espera
# autorización, devolución total/parcial, doble vuelta, y cualquier
# tipo futuro que Javier empiece a registrar) -- otra fuente de datos
# por completo (Mobile, ver `eventos_operacionales.py`), igual que
# INCIDENCIAS_DOCUMENTALES ya lo es.
DOMINIO_EVENTOS = "EVENTOS"
DOMINIO_ASOCIACIONES_PATENTE_CHOFER = "ASOCIACIONES_PATENTE_CHOFER"
DOMINIOS_SOPORTADOS = frozenset({
    DOMINIO_VIAJES, DOMINIO_INCIDENCIAS_DOCUMENTALES, DOMINIO_EVENTOS,
    DOMINIO_ASOCIACIONES_PATENTE_CHOFER,
})
_METRICAS_POR_DOMINIO = {
    DOMINIO_VIAJES: METRICAS_SOPORTADAS - {METRICA_COUNT_INCIDENCIAS, METRICA_COUNT_EVENTOS},
    DOMINIO_INCIDENCIAS_DOCUMENTALES: frozenset({METRICA_COUNT_INCIDENCIAS}),
    DOMINIO_EVENTOS: frozenset({METRICA_COUNT_EVENTOS, METRICA_COUNT_DISTINCT_VIAJE, METRICA_COUNT_DISTINCT_CHOFER, METRICA_LIST_DISTINCT_CHOFER, METRICA_LIST_VIAJES}),
    DOMINIO_ASOCIACIONES_PATENTE_CHOFER: frozenset({METRICA_COUNT_PATENTES_SIN_CHOFER}),
}
# Registro semántico único: cada métrica declara la fuente que sustenta su
# cifra y soporte. Evita que el router pueda presentar viajes como evidencia
# de incidencias o de una asociación patente↔chofer.
CAPACIDADES_SEMANTICAS = {
    dominio: {"metricas": metricas, "soporte": dominio}
    for dominio, metricas in _METRICAS_POR_DOMINIO.items()
}

# --- Bloque 2: filtros V1 -- sólo campos que `viajes.csv` realmente
# trae (ver `reporte_viajes.py`). Cada filtro mapea a UNA columna real
# del reporte -- nunca un campo inventado. ---
_CAMPO_A_COLUMNA = {
    "chofer": "choferes", "cliente": "clientes", "obra": "obras_destino",
    "destino": "direccion_entrega", "comuna": "localidad_entrega",
    "material": "materiales", "tipo_carga": "tipos_carga",
    "patente_tracto": "patentes_tracto", "patente_rampla": "patentes_rampla",
    "estado": "estado", "numero_guia": "numeros_guia",
    "numero_transporte": "numero_transporte",
    "rut": "ruts_chofer", "origen": "planta_origen_nombre", "region": "region_entrega",
    "viaje": "viaje_id",
}
# Columnas cuyo valor real puede traer varios elementos separados por
# `SEPARADOR_MULTIVALOR` (ver `reporte_viajes.py` -- consolidación de
# viaje). `numero_transporte`/`estado` son siempre un único valor.
_COLUMNAS_MULTIVALOR = frozenset({
    "choferes", "clientes", "obras_destino", "materiales", "tipos_carga",
    "patentes_tracto", "patentes_rampla", "numeros_guia", "ruts_chofer", "transportes_aza",
})
# Filtros cuyo valor se compara por SUBCADENA (texto libre, sin
# catálogo finito de valores posibles -- Bloque 7: "material" es
# descripción libre, nunca una enumeración cerrada como tipo_carga).
# "region" también: el reporte trae variantes reales del mismo valor
# ("Metropolitana" / "REGIÓN METROPOLITANA").
_FILTROS_SUBCADENA = frozenset({"material", "destino", "region"})

# --- Presencia/ausencia de un campo ("sin material", "destino ausente",
# "con patente rampla"). Filtros `ausente`/`presente`: su valor es la
# lista de CAMPOS (separados por coma), nunca un valor de dato. Un campo
# que existe por guía en `documentos_operacionales` se evalúa guía a
# guía (un viaje "no tiene material" si alguna de sus guías no lo
# trae); el resto, sobre la columna del viaje. `presente` es siempre el
# complemento exacto de `ausente` -- ambos suman el universo. ---
# `ausente_alguno` (faltantes generales): el viaje cumple si le falta AL
# MENOS UNO de los campos listados, con la misma regla de `ausente`.
FILTROS_PRESENCIA = ("ausente", "presente", "ausente_alguno")
_COLUMNA_PRESENCIA = {
    **_CAMPO_A_COLUMNA, "peso": "peso_total_viaje_kg", "fecha": "fecha",
}
_CAMPO_DOCUMENTO = {
    "material": "descripcion_material", "cliente": "cliente", "obra": "obra_destino",
    "numero_guia": "numero_guia", "peso": "peso_kg",
}
CAMPOS_PRESENCIA = frozenset(_COLUMNA_PRESENCIA)
_VALORES_AUSENTES = frozenset({
    "", "NO ENCONTRADO", "NO ENCONTRADA", "NO_ENCONTRADO", "NO_ENCONTRADA",
    "N/A", "NA", "-", "SIN DATO", "SIN DATOS", "NONE", "NULL",
    "NO DETERMINADO", "NO DETERMINADA", "NO_DETERMINADO", "NO_DETERMINADA",
})
# Bloque UNIVERSAL V1 (Bloque 7/18 del ticket) -- "patente" es un filtro
# VIRTUAL: un usuario que pregunta por una patente no sabe (ni debería
# saber) si es tracto o rampla -- coincide contra CUALQUIERA de las dos
# columnas reales (ver `_fila_coincide`). "tipo_evento" sólo aplica al
# dominio EVENTOS (ver `eventos_operacionales.py`) -- se declara aquí
# para que `validar_consulta` lo acepte con el mismo mecanismo único.
FILTROS_SOPORTADOS = frozenset(_CAMPO_A_COLUMNA) | frozenset({
    "periodo", "fecha_desde", "fecha_hasta", "patente", "tipo_evento", "dias",
    # Bloque ANALYTICS V1 -- sólo válido en el dominio EVENTOS (ver
    # `validar_consulta`); un evento cuyo tipo no requiere gestión
    # simplemente no aparece en un filtro por estado real (nunca
    # "ausente" == "en espera").
    "estado_gestion",
    # Bloque P0 CASO B ("ingresadas hoy") -- espacio de nombres SEPARADO
    # de periodo/fecha_desde/fecha_hasta/dias: filtra por
    # `fecha_ingesta` (timestamp real de ingesta a Atlas), nunca por la
    # fecha documental. Ver `_rango_fecha_ingesta_de_consulta`.
    "periodo_ingesta", "fecha_ingesta_desde", "fecha_ingesta_hasta", "dias_ingesta",
    *FILTROS_PRESENCIA, *FILTROS_OBSERVACION,
})

# --- Bloque 4: agrupaciones V1. ---
AGRUPACIONES_SOPORTADAS = frozenset({
    "chofer", "cliente", "obra", "destino", "comuna", "material",
    "tipo_carga", "dia", "semana", "mes",
    # Bloque ANALYTICS V1 -- sólo válido en el dominio EVENTOS.
    "estado_gestion",
})
# Agrupaciones/filtros cuyo significado está atado a UN dominio -- nunca
# a viajes.csv (que no tiene columna estado_gestion) ni a ningún dominio
# futuro que reutilice el mismo nombre de campo por casualidad.
_CAMPOS_EXCLUSIVOS_POR_DOMINIO = {
    "estado_gestion": DOMINIO_EVENTOS,
    **{campo: DOMINIO_VIAJES for campo in FILTROS_OBSERVACION},
}

# --- Bloque UNIVERSAL V1 (Bloque 8 del ticket): RELACIÓN -- proyecta
# los valores DISTINTOS de un campo relacionado sobre los viajes que
# cumplen el filtro (dominio VIAJES únicamente). "vehiculo" es la única
# relación compuesta (tracto + rampla combinados, un usuario nunca
# distingue cuál usó); el resto reutiliza las mismas columnas reales ya
# usadas por filtros/agrupación -- nunca una tabla paralela. ---
_COLUMNA_RELACION = {
    "chofer": "choferes", "cliente": "clientes", "obra": "obras_destino",
    "destino": "direccion_entrega", "comuna": "localidad_entrega",
    "material": "materiales", "tipo_carga": "tipos_carga", "guia": "numeros_guia",
    "patente_tracto": "patentes_tracto", "patente_rampla": "patentes_rampla",
    "transporte": "transportes_aza",
}
RELACIONES_SOPORTADAS = frozenset(_COLUMNA_RELACION) | frozenset({"vehiculo"})

# --- Bloque 5: períodos V1 -- resueltos de forma determinística, nunca
# por el LLM (Bloque 5 del ticket: "no dejar que B1 invente fechas"). ---
PERIODO_HOY = "HOY"
PERIODO_AYER = "AYER"
PERIODO_ESTA_SEMANA = "ESTA_SEMANA"
PERIODO_SEMANA_PASADA = "SEMANA_PASADA"
PERIODO_ESTE_MES = "ESTE_MES"
PERIODO_MES_PASADO = "MES_PASADO"
# Bloque UNIVERSAL V1 (Bloque 12 del ticket) -- "últimos N días": el
# único período PARAMÉTRICO, el número vive en `filtros["dias"]` (nunca
# un token nuevo por cada N -- eso sí sería una explosión combinatoria).
PERIODO_ULTIMOS_N_DIAS = "ULTIMOS_N_DIAS"
PERIODOS_SOPORTADOS = frozenset({
    PERIODO_HOY, PERIODO_AYER, PERIODO_ESTA_SEMANA, PERIODO_SEMANA_PASADA,
    PERIODO_ESTE_MES, PERIODO_MES_PASADO, PERIODO_ULTIMOS_N_DIAS,
})


class ErrorConsultaAtlas(ValueError):
    """Consulta inválida -- métrica/filtro/agrupación/período inexistente,
    o fecha con formato inválido. Nunca se ejecuta una consulta que no
    pasó esta validación (Bloque 20: "validador rechaza")."""


@dataclass(frozen=True)
class ConsultaAtlas:
    """Contrato mínimo y extensible (Bloque 2). `filtros` ya trae
    valores CANÓNICOS resueltos (nunca texto parcial del usuario sin
    resolver -- eso es trabajo del interpretador, no del ejecutor)."""

    metrica: str
    filtros: Mapping[str, str] = field(default_factory=dict)
    agrupacion: str | None = None
    orden: str = "DESC"
    limite: int | None = None
    dominio: str = DOMINIO_VIAJES
    # Bloque UNIVERSAL V1 -- sólo se usa con `METRICA_LIST_RELACION`
    # (Bloque 8 del ticket): qué campo relacionado proyectar. Un único
    # campo nuevo, reutilizable para cualquier combinación entidad-
    # relación futura -- nunca "un comando por combinación".
    relacion: str | None = None


@dataclass(frozen=True)
class ResultadoConsultaAtlas:
    """Salida estructurada (Bloque 8). `resultado` es un número cuando
    no hay `agrupacion` y la métrica no es `LISTAR_VIAJES`; una lista de
    `{"grupo": ..., "valor": ...}` cuando hay `agrupacion`; o la lista
    de viajes soporte tal cual cuando la métrica es `LISTAR_VIAJES`.
    `viajes_soporte` SIEMPRE trae las filas reales que sustentan la
    respuesta (Bloque 9: trazabilidad) -- nunca sólo un número."""

    consulta_interpretada: ConsultaAtlas
    resultado: object
    unidades: str
    total_coincidencias: int
    viajes_soporte: tuple[Mapping[str, str], ...]
    advertencias: tuple[str, ...] = ()
    # Consultas con filtro `ausente`: guía y campo faltante de cada viaje
    # soporte (`faltantes_guia.construir_faltantes`).
    faltantes: tuple[Mapping[str, object], ...] | None = None


def validar_consulta(consulta: ConsultaAtlas) -> None:
    """Bloque 20 -- rechaza cualquier métrica/filtro/agrupación/período
    que el dataset real no soporte. Se llama SIEMPRE antes de ejecutar,
    tanto si la consulta la armó el interpretador determinístico como
    si la armó B1."""
    if consulta.dominio not in DOMINIOS_SOPORTADOS:
        raise ErrorConsultaAtlas(f"Dominio no soportado: {consulta.dominio!r}")
    capacidad = CAPACIDADES_SEMANTICAS.get(consulta.dominio)
    if capacidad is None or consulta.metrica not in capacidad["metricas"]:
        raise ErrorConsultaAtlas("La métrica no tiene una capacidad semántica para ese dominio.")
    if consulta.metrica not in METRICAS_SOPORTADAS:
        raise ErrorConsultaAtlas(f"Métrica no soportada: {consulta.metrica!r}")
    if consulta.metrica not in _METRICAS_POR_DOMINIO[consulta.dominio]:
        raise ErrorConsultaAtlas(
            f"Métrica {consulta.metrica!r} no es válida para el dominio {consulta.dominio!r}"
        )
    if consulta.metrica == METRICA_COUNT_DISTINCT_CHOFER and consulta.agrupacion is not None:
        raise ErrorConsultaAtlas("COUNT_DISTINCT_CHOFER no soporta agrupación todavía.")
    if consulta.metrica in (METRICA_LIST_RELACION, METRICA_COUNT_DISTINCT_RELACION):
        if consulta.dominio != DOMINIO_VIAJES:
            raise ErrorConsultaAtlas(f"{consulta.metrica} sólo está soportado en el dominio VIAJES.")
        if consulta.relacion not in RELACIONES_SOPORTADAS:
            raise ErrorConsultaAtlas(f"Relación no soportada: {consulta.relacion!r}")
    elif consulta.relacion is not None:
        raise ErrorConsultaAtlas("`relacion` sólo se usa junto con LIST_RELACION/COUNT_DISTINCT_RELACION.")
    for campo in consulta.filtros:
        if campo not in FILTROS_SOPORTADOS:
            raise ErrorConsultaAtlas(f"Filtro no soportado: {campo!r}")
        dominio_exclusivo = _CAMPOS_EXCLUSIVOS_POR_DOMINIO.get(campo)
        if dominio_exclusivo is not None and consulta.dominio != dominio_exclusivo:
            raise ErrorConsultaAtlas(f"El filtro {campo!r} sólo es válido para el dominio {dominio_exclusivo!r}.")
        if campo in FILTROS_PRESENCIA:
            if consulta.dominio != DOMINIO_VIAJES:
                raise ErrorConsultaAtlas(f"El filtro {campo!r} sólo es válido para el dominio {DOMINIO_VIAJES!r}.")
            campos = _campos_presencia(consulta.filtros[campo])
            if not campos or any(c not in CAMPOS_PRESENCIA for c in campos):
                raise ErrorConsultaAtlas(f"Campo de {campo} no soportado: {consulta.filtros[campo]!r}")
    if consulta.metrica == METRICA_SUM_ADICIONAL and "adicional" not in consulta.filtros:
        raise ErrorConsultaAtlas("SUM_ADICIONAL requiere el filtro `adicional`.")
    if "adicional" in consulta.filtros:
        parsear_filtro_adicional(consulta.filtros["adicional"])
    estado_adicional = consulta.filtros.get("adicional_estado")
    if estado_adicional is not None and estado_adicional not in (ADICIONAL_CONFIRMADO, ADICIONAL_PENDIENTE):
        raise ErrorConsultaAtlas(f"Estado de adicional no soportado: {estado_adicional!r}")
    if "observacion" in consulta.filtros and not terminos_observacion(consulta.filtros["observacion"]):
        raise ErrorConsultaAtlas("El filtro de observación no tiene términos.")
    if consulta.agrupacion is not None and consulta.agrupacion not in AGRUPACIONES_SOPORTADAS:
        raise ErrorConsultaAtlas(f"Agrupación no soportada: {consulta.agrupacion!r}")
    dominio_exclusivo_agrupacion = _CAMPOS_EXCLUSIVOS_POR_DOMINIO.get(consulta.agrupacion or "")
    if dominio_exclusivo_agrupacion is not None and consulta.dominio != dominio_exclusivo_agrupacion:
        raise ErrorConsultaAtlas(
            f"La agrupación {consulta.agrupacion!r} sólo es válida para el dominio {dominio_exclusivo_agrupacion!r}."
        )
    estado_gestion_filtro = consulta.filtros.get("estado_gestion")
    if estado_gestion_filtro is not None and estado_gestion_filtro not in ESTADOS_GESTION_FILTRABLES:
        raise ErrorConsultaAtlas(f"Estado de gestión no soportado: {estado_gestion_filtro!r}")
    periodo = consulta.filtros.get("periodo")
    if periodo is not None and periodo not in PERIODOS_SOPORTADOS:
        raise ErrorConsultaAtlas(f"Período no soportado: {periodo!r}")
    if periodo == PERIODO_ULTIMOS_N_DIAS:
        dias = consulta.filtros.get("dias")
        if dias is None or not str(dias).strip().isdigit() or int(dias) <= 0:
            raise ErrorConsultaAtlas(f"'dias' inválido para ULTIMOS_N_DIAS: {dias!r}")
    # Bloque P0 CASO B -- mismas reglas que `periodo`/`dias`, en el
    # espacio de nombres de ingesta.
    periodo_ingesta = consulta.filtros.get("periodo_ingesta")
    if periodo_ingesta is not None and periodo_ingesta not in PERIODOS_SOPORTADOS:
        raise ErrorConsultaAtlas(f"Período de ingesta no soportado: {periodo_ingesta!r}")
    if periodo_ingesta == PERIODO_ULTIMOS_N_DIAS:
        dias_ingesta = consulta.filtros.get("dias_ingesta")
        if dias_ingesta is None or not str(dias_ingesta).strip().isdigit() or int(dias_ingesta) <= 0:
            raise ErrorConsultaAtlas(f"'dias_ingesta' inválido para ULTIMOS_N_DIAS: {dias_ingesta!r}")
    if consulta.orden not in ("ASC", "DESC"):
        raise ErrorConsultaAtlas(f"Orden no soportado: {consulta.orden!r}")
    for clave in ("fecha_desde", "fecha_hasta", "fecha_ingesta_desde", "fecha_ingesta_hasta"):
        valor = consulta.filtros.get(clave)
        if valor is not None and _parsear_fecha_iso(valor) is None:
            raise ErrorConsultaAtlas(f"{clave} inválida: {valor!r}")


def validar_consistencia_respuesta(resultado: ResultadoConsultaAtlas) -> None:
    """Última barrera: intención ejecutada, métrica y soporte son un dominio."""
    consulta = resultado.consulta_interpretada
    validar_consulta(consulta)
    capacidad = CAPACIDADES_SEMANTICAS[consulta.dominio]
    if capacidad["soporte"] != consulta.dominio:
        raise ErrorConsultaAtlas("El soporte no corresponde al dominio de la métrica.")


def resolver_periodo(nombre: str, *, hoy: date, dias: int | None = None) -> tuple[date, date]:
    """Bloque 5 -- resolución determinística de período, siempre
    después de interpretar la intención (nunca antes: el LLM nunca ve
    ni produce una fecha concreta, sólo el NOMBRE del período). `dias`
    sólo se usa (y es obligatorio) para `PERIODO_ULTIMOS_N_DIAS` (Bloque
    12 del ticket) -- semántica calendario: los `dias` días hasta hoy
    inclusive."""
    if nombre == PERIODO_HOY:
        return hoy, hoy
    if nombre == PERIODO_AYER:
        ayer = hoy - timedelta(days=1)
        return ayer, ayer
    if nombre == PERIODO_ESTA_SEMANA:
        inicio = hoy - timedelta(days=hoy.weekday())
        return inicio, hoy
    if nombre == PERIODO_SEMANA_PASADA:
        inicio_esta = hoy - timedelta(days=hoy.weekday())
        inicio_pasada = inicio_esta - timedelta(days=7)
        fin_pasada = inicio_esta - timedelta(days=1)
        return inicio_pasada, fin_pasada
    if nombre == PERIODO_ESTE_MES:
        return hoy.replace(day=1), hoy
    if nombre == PERIODO_MES_PASADO:
        fin_mes_pasado = hoy.replace(day=1) - timedelta(days=1)
        return fin_mes_pasado.replace(day=1), fin_mes_pasado
    if nombre == PERIODO_ULTIMOS_N_DIAS:
        if not dias or dias <= 0:
            raise ErrorConsultaAtlas(f"'dias' inválido para ULTIMOS_N_DIAS: {dias!r}")
        return hoy - timedelta(days=dias - 1), hoy
    raise ErrorConsultaAtlas(f"Período no soportado: {nombre!r}")


# Mismo criterio que `atlas_core.mobile` (ed2b7bd) y `atlas_core.acciones_
# operacionales` (4b077eb): el reporte conserva evidencia JSON por viaje que
# puede superar el límite por defecto de ``csv`` (131072 caracteres); ese
# límite no es una regla de Atlas. Cualquier otro ``csv.Error`` se propaga.
def _configurar_limite_campo_csv() -> int:
    limite = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limite)
            return limite
        except OverflowError:
            limite //= 10


LIMITE_CAMPO_CSV = _configurar_limite_campo_csv()


def cargar_viajes(ruta_csv: str | Path) -> list[dict[str, str]]:
    """Lee el reporte oficial `viajes.csv` (el mismo que Desktop ya
    consume) -- ninguna otra fuente. Read-only, sin caché propia (el
    dataset ya es pequeño; recalcular siempre evita servir un resultado
    obsoleto tras una revalidación)."""
    with Path(ruta_csv).open("r", newline="", encoding="utf-8-sig") as archivo:
        return list(csv.DictReader(archivo, delimiter=";"))


def _valores_multivalor(viaje: Mapping[str, str], columna: str) -> tuple[str, ...]:
    crudo = str(viaje.get(columna, "")).strip()
    if not crudo:
        return ()
    return tuple(v.strip() for v in crudo.split(SEPARADOR_MULTIVALOR) if v.strip())


def normalizar_texto_atlas(texto: str) -> str:
    """Misma normalización ya usada en todo Atlas (mayúsculas, sin
    acentos, espacios colapsados) -- nunca una tercera variante."""
    mayuscula = " ".join(str(texto or "").strip().upper().split())
    sin_acentos = unicodedata.normalize("NFKD", mayuscula)
    return "".join(c for c in sin_acentos if not unicodedata.combining(c))


def normalizar_observacion(texto: object) -> str:
    """Nota de observación en mayúsculas, sin acentos; conserva saltos de
    línea, "$" y separadores de miles (necesarios para leer importes)."""
    sin_acentos = unicodedata.normalize("NFKD", str(texto or "").upper())
    plano = "".join(c for c in sin_acentos if not unicodedata.combining(c))
    plano = re.sub(r"[^A-Z0-9$.,/\n -]+", " ", plano.replace("\r", "\n"))
    return "\n".join(" ".join(linea.split()) for linea in plano.split("\n") if linea.strip())


def terminos_observacion(valor: str) -> tuple[str, ...]:
    return tuple(t.strip() for t in normalizar_texto_atlas(valor).split("|") if t.strip())


def _distancia_maxima_uno(a: str, b: str) -> bool:
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    corto, largo = (a, b) if len(a) < len(b) else (b, a)
    return any(largo[:i] + largo[i + 1:] == corto for i in range(len(largo)))


def palabra_en_observacion(palabra: str, palabras_nota) -> bool:
    """Coincidencia tolerante a la escritura libre de Mobile: exacta, o con
    una letra de diferencia en palabras de 5+ letras (VERSALLE/VERSALLES,
    ADISIONAL/ADICIONAL)."""
    if palabra in palabras_nota:
        return True
    # Con 5 letras o menos una letra cambia la palabra ("MARTE"/"MARTES").
    if len(palabra) < 6:
        return False
    return any(len(p) >= 5 and _distancia_maxima_uno(palabra, p) for p in palabras_nota)


_PALABRAS_VACIAS_TERMINO = frozenset({"DE", "DEL", "EL", "LA", "LOS", "LAS", "EN", "A", "AL"})


def termino_en_observacion(termino: str, texto_observaciones: str) -> bool:
    palabras_nota = set(re.findall(r"[A-Z0-9]+", re.sub(r"\bAFUERA\b", "FUERA", texto_observaciones)))
    palabras = [p for p in re.findall(r"[A-Z0-9]+", termino) if p not in _PALABRAS_VACIAS_TERMINO]
    return bool(palabras) and all(palabra_en_observacion(p, palabras_nota) for p in palabras)


def parsear_filtro_adicional(valor: str) -> tuple[str | None, tuple[int, ...]]:
    texto = str(valor or "").strip().upper()
    if texto == "CUALQUIERA":
        return None, ()
    partes = texto.split(" ", 1)
    if len(partes) != 2 or partes[0] not in COMPARADORES_ADICIONAL:
        raise ErrorConsultaAtlas(f"Filtro de adicional no soportado: {valor!r}")
    try:
        montos = tuple(int(m) for m in partes[1].split(","))
    except ValueError as error:
        raise ErrorConsultaAtlas(f"Monto de adicional inválido: {valor!r}") from error
    if not montos or any(m <= 0 for m in montos) or (len(montos) > 1 and partes[0] != "IGUAL"):
        raise ErrorConsultaAtlas(f"Monto de adicional inválido: {valor!r}")
    return partes[0], montos


def monto_cumple(monto: int, comparador: str | None, montos: tuple[int, ...]) -> bool:
    if comparador is None:
        return True
    referencia = montos[0]
    return {"IGUAL": monto in montos, "MAYOR": monto > referencia, "MENOR": monto < referencia,
            "MAYOR_IGUAL": monto >= referencia, "MENOR_IGUAL": monto <= referencia}[comparador]


def montos_adicional_confirmados(viaje: Mapping[str, str]) -> tuple[int, ...]:
    if viaje.get(COLUMNA_ADICIONAL_ESTADO) != ADICIONAL_CONFIRMADO:
        return ()
    return tuple(int(m) for m in str(viaje.get(COLUMNA_ADICIONAL_MONTOS) or "").split("|") if m.strip().isdigit())


def _coincide_observaciones(viaje: Mapping[str, str], consulta: "ConsultaAtlas") -> bool:
    filtros = consulta.filtros
    if not any(c in filtros for c in FILTROS_OBSERVACION):
        return True
    if COLUMNA_OBSERVACIONES not in viaje:
        raise ErrorConsultaAtlas("Las observaciones operacionales no fueron cargadas para esta consulta.")
    if "observacion" in filtros and not all(
            termino_en_observacion(t, str(viaje.get(COLUMNA_OBSERVACIONES) or ""))
            for t in terminos_observacion(filtros["observacion"])):
        return False
    estado = viaje.get(COLUMNA_ADICIONAL_ESTADO) or ""
    if "adicional_estado" in filtros and estado != filtros["adicional_estado"]:
        return False
    if "adicional" in filtros:
        if not estado:
            return False
        comparador, montos = parsear_filtro_adicional(filtros["adicional"])
        if comparador is not None:
            declarado = str(viaje.get(COLUMNA_ADICIONAL_DECLARADO) or "")
            if estado == ADICIONAL_CONFIRMADO:
                candidatos = montos_adicional_confirmados(viaje)
            elif filtros.get("adicional_estado") == ADICIONAL_PENDIENTE and declarado.isdigit():
                candidatos = (int(declarado),)
            else:
                candidatos = ()
            if not any(monto_cumple(m, comparador, montos) for m in candidatos):
                return False
    return True


def _parsear_fecha_dataset(texto: str) -> date | None:
    """`viajes.csv.fecha` viene DD-MM-YYYY (mismo formato documental
    que usa el resto de Motor)."""
    try:
        return datetime.strptime(str(texto or "").strip(), "%d-%m-%Y").date()
    except ValueError:
        return None


def ordenar_viajes_por_fecha(viajes: Sequence[Mapping[str, str]], *, descendente: bool = False) -> list[Mapping[str, str]]:
    """Orden documental existente, con desempate por transporte/ID y sin fecha al final."""
    def clave(viaje):
        fecha = _parsear_fecha_dataset(viaje.get("fecha", ""))
        ordinal = fecha.toordinal() if fecha is not None else 0
        return (fecha is None, -ordinal if descendente else ordinal,
                str(viaje.get("numero_transporte") or ""), str(viaje.get("viaje_id") or ""))
    return sorted(viajes, key=clave)


def _parsear_fecha_iso(texto: str) -> date | None:
    try:
        return date.fromisoformat(str(texto or "").strip())
    except ValueError:
        return None


def _num(texto: str) -> float:
    try:
        return float(str(texto or "").strip())
    except ValueError:
        return 0.0


def _rango_fecha_de_consulta(consulta: ConsultaAtlas) -> tuple[date, date] | None:
    periodo = consulta.filtros.get("periodo")
    if periodo is not None:
        dias = consulta.filtros.get("dias")
        return resolver_periodo(periodo, hoy=date.today(), dias=int(dias) if dias is not None else None)
    desde = consulta.filtros.get("fecha_desde")
    hasta = consulta.filtros.get("fecha_hasta")
    if desde is None and hasta is None:
        return None
    fecha_desde = _parsear_fecha_iso(desde) if desde is not None else date.min
    fecha_hasta = _parsear_fecha_iso(hasta) if hasta is not None else date.max
    return fecha_desde, fecha_hasta


def _rango_fecha_ingesta_de_consulta(consulta: ConsultaAtlas) -> tuple[date, date] | None:
    """Bloque P0 CASO B -- misma forma que `_rango_fecha_de_consulta`,
    pero para el espacio de nombres de ingesta (`periodo_ingesta`/
    `fecha_ingesta_desde`/`fecha_ingesta_hasta`/`dias_ingesta`).
    Intencionalmente una función separada -- nunca comparte rango con
    la fecha documental."""
    periodo = consulta.filtros.get("periodo_ingesta")
    if periodo is not None:
        dias = consulta.filtros.get("dias_ingesta")
        return resolver_periodo(periodo, hoy=date.today(), dias=int(dias) if dias is not None else None)
    desde = consulta.filtros.get("fecha_ingesta_desde")
    hasta = consulta.filtros.get("fecha_ingesta_hasta")
    if desde is None and hasta is None:
        return None
    fecha_desde = _parsear_fecha_iso(desde) if desde is not None else date.min
    fecha_hasta = _parsear_fecha_iso(hasta) if hasta is not None else date.max
    return fecha_desde, fecha_hasta


def _parsear_fecha_ingesta_dataset(texto: str) -> date | None:
    """`viajes.csv.fecha_ingesta` es UTC ISO-8601 (`datetime.isoformat()`
    de `procesar_archivo`) -- nunca DD-MM-YYYY como la fecha documental.
    Vacío o sin timestamp real -> `None` (nunca se inventa)."""
    crudo = str(texto or "").strip()
    if not crudo:
        return None
    try:
        return datetime.fromisoformat(crudo).date()
    except ValueError:
        return None


def _campos_presencia(valor: str) -> tuple[str, ...]:
    return tuple(c.strip() for c in str(valor or "").split(",") if c.strip())


def _valor_ausente(campo: str, valor: object) -> bool:
    if normalizar_texto_atlas(str(valor or "")) in _VALORES_AUSENTES:
        return True
    return campo == "peso" and _num(str(valor)) <= 0


def _documentos_viaje(viaje: Mapping[str, str]) -> list[Mapping[str, object]]:
    """Guías del viaje tal como las persiste `reporte_viajes.py`; lista
    vacía si el reporte no trae la columna (reportes antiguos)."""
    crudo = str(viaje.get("documentos_operacionales", "") or "").strip()
    if not crudo:
        return []
    try:
        documentos = json.loads(crudo)
    except ValueError:
        return []
    return [d for d in documentos if isinstance(d, Mapping)] if isinstance(documentos, list) else []


def _filtros_documento(consulta: ConsultaAtlas) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Campos de `ausente`/`presente` que se evalúan guía a guía."""
    ausentes = tuple(c for c in _campos_presencia(consulta.filtros.get("ausente", "")) if c in _CAMPO_DOCUMENTO)
    presentes = tuple(c for c in _campos_presencia(consulta.filtros.get("presente", "")) if c in _CAMPO_DOCUMENTO)
    return ausentes, presentes


def _documento_cumple(documento: Mapping[str, object], ausentes: Sequence[str], presentes: Sequence[str]) -> bool:
    return (
        all(_valor_ausente(c, documento.get(_CAMPO_DOCUMENTO[c])) for c in ausentes)
        and not any(_valor_ausente(c, documento.get(_CAMPO_DOCUMENTO[c])) for c in presentes)
    )


def _campo_ausente_en_viaje(viaje: Mapping[str, str], campo: str) -> bool:
    documentos = _documentos_viaje(viaje) if campo in _CAMPO_DOCUMENTO else []
    if documentos:
        return any(_valor_ausente(campo, d.get(_CAMPO_DOCUMENTO[campo])) for d in documentos)
    columna = _COLUMNA_PRESENCIA[campo]
    valores = _valores_multivalor(viaje, columna) if columna in _COLUMNAS_MULTIVALOR else (str(viaje.get(columna, "")),)
    return all(_valor_ausente(campo, v) for v in valores)


def campos_ausentes_en_viaje(viaje: Mapping[str, str], campos: Sequence[str]) -> tuple[str, ...]:
    """Campos de `campos` que faltan en el viaje, en el mismo orden."""
    return tuple(c for c in campos if _campo_ausente_en_viaje(viaje, c))


def _guias_coincidentes(viaje: Mapping[str, str], consulta: ConsultaAtlas) -> tuple[str, ...]:
    """Guías del viaje que cumplen la consulta. Con un filtro de
    presencia por guía, sólo cuentan las guías que lo cumplen (un viaje
    mixto aporta únicamente su guía sin material, nunca todas)."""
    ausentes, presentes = _filtros_documento(consulta)
    documentos = _documentos_viaje(viaje) if (ausentes or presentes) else []
    if not documentos:
        return _valores_multivalor(viaje, "numeros_guia")
    return tuple(dict.fromkeys(
        str(d.get("numero_guia", "")).strip() for d in documentos
        if str(d.get("numero_guia", "")).strip() and _documento_cumple(d, ausentes, presentes)
    ))


def _fila_coincide(
    viaje: Mapping[str, str], consulta: ConsultaAtlas, rango_fecha: tuple[date, date] | None,
    rango_fecha_ingesta: tuple[date, date] | None = None,
) -> bool:
    if rango_fecha is not None:
        fecha = _parsear_fecha_dataset(viaje.get("fecha", ""))
        if fecha is None or not (rango_fecha[0] <= fecha <= rango_fecha[1]):
            return False
    if rango_fecha_ingesta is not None:
        # Bloque P0 CASO B -- filtra por `fecha_ingesta` (timestamp REAL
        # de ingesta a Atlas), NUNCA por `fecha` (documental). Un viaje
        # sin `fecha_ingesta` real (histórico, de antes de este bloque)
        # nunca "cae" en un período de ingesta preguntado -- ausencia de
        # dato nunca se disfraza de coincidencia.
        fecha_ingesta = _parsear_fecha_ingesta_dataset(viaje.get("fecha_ingesta", ""))
        if fecha_ingesta is None or not (rango_fecha_ingesta[0] <= fecha_ingesta <= rango_fecha_ingesta[1]):
            return False
    if not _coincide_observaciones(viaje, consulta):
        return False
    for campo, valor in consulta.filtros.items():
        if campo in ("periodo", "fecha_desde", "fecha_hasta", "dias"):
            continue
        if campo in ("periodo_ingesta", "fecha_ingesta_desde", "fecha_ingesta_hasta", "dias_ingesta"):
            continue
        if campo == "tipo_evento":
            continue  # Bloque UNIVERSAL V1 -- sólo aplica al dominio EVENTOS
        if campo in FILTROS_OBSERVACION:
            continue  # ver `_coincide_observaciones`, evaluado una vez por fila
        if campo == "ausente_alguno":
            if not campos_ausentes_en_viaje(viaje, _campos_presencia(valor)):
                return False
            continue
        if campo in FILTROS_PRESENCIA:
            ausente_buscado = campo == "ausente"
            if any(_campo_ausente_en_viaje(viaje, c) != ausente_buscado for c in _campos_presencia(valor)):
                return False
            continue
        valor_normalizado = normalizar_texto_atlas(valor)
        if campo == "rut":
            # Mismo RUT con o sin puntos/guion.
            buscado = re.sub(r"[^0-9K]", "", valor_normalizado)
            if not any(re.sub(r"[^0-9K]", "", normalizar_texto_atlas(v)) == buscado
                       for v in _valores_multivalor(viaje, "ruts_chofer")):
                return False
            continue
        if campo == "patente":
            # Bloque UNIVERSAL V1 (Bloque 7/18) -- filtro virtual: coincide
            # contra CUALQUIERA de las dos columnas reales, nunca exige
            # que el usuario sepa si es tracto o rampla.
            valores = _valores_multivalor(viaje, "patentes_tracto") + _valores_multivalor(viaje, "patentes_rampla")
        elif campo == "numero_transporte":
            # Un viaje físico multitransporte responde a cualquiera de sus transportes AZA.
            valores = (str(viaje.get("numero_transporte", "")).strip(), *_valores_multivalor(viaje, "transportes_aza"))
        else:
            columna = _CAMPO_A_COLUMNA[campo]
            if columna in _COLUMNAS_MULTIVALOR:
                valores = _valores_multivalor(viaje, columna)
            else:
                valores = (str(viaje.get(columna, "")).strip(),)
        if campo == "numero_transporte":
            # P-028 (493929): «377119» encuentra el viaje 0000377119. Lo
            # escrito se lleva a su forma canónica y se compara EXACTO con
            # el dato guardado: una lectura OCR incompleta no aparece.
            # Un transporte heredado no canónico («000036042») se encuentra
            # escribiendo «36042», sin volverse válido.
            from atlas_core.numero_transporte import coincide_en_busqueda
            if not any(coincide_en_busqueda(valor, v) for v in valores):
                return False
        elif campo in _FILTROS_SUBCADENA:
            if not any(valor_normalizado in normalizar_texto_atlas(v) for v in valores):
                return False
        else:
            if not any(normalizar_texto_atlas(v) == valor_normalizado for v in valores):
                return False
    return True


def _valor_metrica(viaje: Mapping[str, str], metrica: str, consulta: ConsultaAtlas | None = None) -> float:
    if metrica == METRICA_COUNT_VIAJES:
        return 1.0
    ausentes, presentes = _filtros_documento(consulta) if consulta is not None else ((), ())
    documentos = _documentos_viaje(viaje) if (ausentes or presentes) else []
    if metrica == METRICA_COUNT_GUIAS:
        if documentos:
            return float(len(_guias_coincidentes(viaje, consulta)))
        return float(len(_valores_multivalor(viaje, "numeros_guia")) or (1 if str(viaje.get("numeros_guia", "")).strip() else 0))
    if metrica == METRICA_SUM_PESO:
        if documentos:
            return sum(_num(str(d.get("peso_kg", ""))) for d in documentos if _documento_cumple(d, ausentes, presentes))
        return _num(viaje.get("peso_total_viaje_kg"))
    if metrica == METRICA_SUM_KM:
        return _num(viaje.get("distancia_km"))
    if metrica == METRICA_SUM_TIEMPO:
        return _num(viaje.get("duracion_min"))
    if metrica == METRICA_SUM_ADICIONAL:
        filtro = (consulta.filtros if consulta is not None else {}).get("adicional", "CUALQUIERA")
        comparador, montos = parsear_filtro_adicional(filtro)
        return float(sum(m for m in montos_adicional_confirmados(viaje) if monto_cumple(m, comparador, montos)))
    return 0.0


_CHOFERES_AUSENTES = frozenset({"", "NO ENCONTRADO"})

_COLUMNA_AGRUPACION = {
    "chofer": "choferes", "cliente": "clientes", "obra": "obras_destino",
    "destino": "direccion_entrega", "comuna": "localidad_entrega",
    "material": "materiales", "tipo_carga": "tipos_carga",
}


def _claves_agrupacion(viaje: Mapping[str, str], agrupacion: str) -> tuple[str, ...]:
    if agrupacion == "dia":
        fecha = _parsear_fecha_dataset(viaje.get("fecha", ""))
        return (fecha.isoformat(),) if fecha else ()
    if agrupacion == "semana":
        fecha = _parsear_fecha_dataset(viaje.get("fecha", ""))
        if fecha is None:
            return ()
        inicio_semana = fecha - timedelta(days=fecha.weekday())
        return (f"Semana del {inicio_semana.isoformat()}",)
    if agrupacion == "mes":
        fecha = _parsear_fecha_dataset(viaje.get("fecha", ""))
        return (fecha.strftime("%Y-%m"),) if fecha else ()
    columna = _COLUMNA_AGRUPACION[agrupacion]
    if columna in _COLUMNAS_MULTIVALOR:
        return _valores_multivalor(viaje, columna)
    valor = str(viaje.get(columna, "")).strip()
    return (valor,) if valor else ()


def ejecutar_consulta_atlas(
    consulta: ConsultaAtlas, viajes: Sequence[Mapping[str, str]],
) -> ResultadoConsultaAtlas:
    """Bloque 8 -- ejecutor determinístico. Única autoridad de cálculo
    de Atlas: filtra, agrupa, suma/cuenta, ordena y devuelve las filas
    soporte reales -- nunca un número que no pueda inspeccionarse
    (Bloque 9). Nunca escribe nada (Bloque 18: read-only). Resuelve
    únicamente el dominio VIAJES -- INCIDENCIAS_DOCUMENTALES tiene su
    propio ejecutor (`ejecutar_consulta_incidencias_documentales`), otra
    fuente de datos por completo (Bloque 9 del ticket)."""
    validar_consulta(consulta)
    if consulta.dominio != DOMINIO_VIAJES:
        raise ErrorConsultaAtlas(
            f"ejecutar_consulta_atlas sólo resuelve el dominio {DOMINIO_VIAJES!r} "
            f"-- {consulta.dominio!r} no corresponde a viajes.csv."
        )
    rango_fecha = _rango_fecha_de_consulta(consulta)
    rango_fecha_ingesta = _rango_fecha_ingesta_de_consulta(consulta)
    coincidencias = [v for v in viajes if _fila_coincide(v, consulta, rango_fecha, rango_fecha_ingesta)]
    unidades = _UNIDADES_POR_METRICA[consulta.metrica]

    if consulta.metrica == METRICA_COUNT_DISTINCT_CHOFER:
        # Bloque 4.C/11 -- personas distintas, nunca filas: normaliza
        # identidad (mismo `normalizar_texto_atlas` de todo Atlas, nunca
        # una tercera variante) y excluye valores ausentes/"No
        # encontrado" -- un chofer sin resolver nunca cuenta como uno más.
        choferes = {
            normalizar_texto_atlas(c)
            for v in coincidencias
            for c in _valores_multivalor(v, "choferes")
            if normalizar_texto_atlas(c) not in _CHOFERES_AUSENTES
        }
        return ResultadoConsultaAtlas(
            consulta_interpretada=consulta, resultado=len(choferes), unidades=unidades,
            total_coincidencias=len(coincidencias), viajes_soporte=tuple(coincidencias),
        )

    if consulta.metrica in (METRICA_LIST_RELACION, METRICA_COUNT_DISTINCT_RELACION):
        # Bloque UNIVERSAL V1 (Bloque 8 del ticket) -- proyecta los
        # valores DISTINTOS del campo relacionado sobre los viajes que
        # cumplen el filtro; UN solo camino de código para cualquier
        # combinación entidad-relación ("qué patentes ha usado X", "con
        # qué chofer está vinculada Y", "qué cliente aparece en Z").
        # Bloque UNIVERSAL V1.1 (Bloque 2 del ticket) -- el mismo
        # conjunto de valores distintos, cuando la pregunta pide CUÁNTOS
        # en vez de CUÁLES, se devuelve como cantidad (nunca como lista).
        valores: set[str] = set()
        for v in coincidencias:
            if consulta.relacion == "vehiculo":
                valores.update(_valores_multivalor(v, "patentes_tracto"))
                valores.update(_valores_multivalor(v, "patentes_rampla"))
            elif consulta.relacion == "guia":
                valores.update(_guias_coincidentes(v, consulta))
            else:
                columna = _COLUMNA_RELACION[consulta.relacion]
                if columna in _COLUMNAS_MULTIVALOR:
                    valores.update(_valores_multivalor(v, columna))
                else:
                    valor_col = str(v.get(columna, "")).strip()
                    if valor_col:
                        valores.add(valor_col)
        if consulta.metrica == METRICA_COUNT_DISTINCT_RELACION:
            return ResultadoConsultaAtlas(
                consulta_interpretada=consulta, resultado=len(valores), unidades=unidades,
                total_coincidencias=len(coincidencias), viajes_soporte=tuple(coincidencias),
            )
        lista = tuple(sorted(valores))
        return ResultadoConsultaAtlas(
            consulta_interpretada=consulta, resultado=lista, unidades=unidades,
            total_coincidencias=len(coincidencias), viajes_soporte=tuple(coincidencias),
        )

    if consulta.metrica == METRICA_LISTAR_VIAJES:
        filas = ordenar_viajes_por_fecha(coincidencias, descendente=(consulta.orden == "DESC"))
        if consulta.limite is not None:
            filas = filas[: consulta.limite]
        return ResultadoConsultaAtlas(
            consulta_interpretada=consulta, resultado=tuple(filas), unidades=unidades,
            total_coincidencias=len(coincidencias), viajes_soporte=tuple(ordenar_viajes_por_fecha(filas)),
        )

    if consulta.agrupacion is None:
        total = sum(_valor_metrica(v, consulta.metrica, consulta) for v in coincidencias)
        if consulta.metrica == METRICA_COUNT_VIAJES:
            total = int(total)
            coincidencias = ordenar_viajes_por_fecha(coincidencias)
        return ResultadoConsultaAtlas(
            consulta_interpretada=consulta, resultado=total, unidades=unidades,
            total_coincidencias=len(coincidencias), viajes_soporte=tuple(coincidencias),
        )

    acumulado: dict[str, float] = {}
    filas_por_grupo: dict[str, list[Mapping[str, str]]] = {}
    for viaje in coincidencias:
        claves = _claves_agrupacion(viaje, consulta.agrupacion)
        for clave in claves:
            acumulado[clave] = acumulado.get(clave, 0.0) + _valor_metrica(viaje, consulta.metrica, consulta)
            filas_por_grupo.setdefault(clave, []).append(viaje)

    filas_resultado = [
        {"grupo": clave, "valor": (int(valor) if consulta.metrica == METRICA_COUNT_VIAJES else valor)}
        for clave, valor in acumulado.items()
    ]
    filas_resultado.sort(key=lambda f: f["valor"], reverse=(consulta.orden == "DESC"))
    if consulta.limite is not None:
        filas_resultado = filas_resultado[: consulta.limite]
    grupos_incluidos = {f["grupo"] for f in filas_resultado}
    soporte: list[Mapping[str, str]] = []
    vistos: set[int] = set()
    for grupo in grupos_incluidos:
        for viaje in filas_por_grupo.get(grupo, ()):
            if id(viaje) not in vistos:
                vistos.add(id(viaje))
                soporte.append(viaje)

    return ResultadoConsultaAtlas(
        consulta_interpretada=consulta, resultado=tuple(filas_resultado), unidades=unidades,
        total_coincidencias=len(coincidencias), viajes_soporte=tuple(soporte),
    )


def ejecutar_consulta_asociaciones_patente_chofer(
    consulta: ConsultaAtlas, viajes: Sequence[Mapping[str, str]],
) -> ResultadoConsultaAtlas:
    """Deriva asociaciones desde viajes reales; nunca usa filas genéricas como soporte."""
    validar_consulta(consulta)
    if consulta.dominio != DOMINIO_ASOCIACIONES_PATENTE_CHOFER:
        raise ErrorConsultaAtlas("El ejecutor no corresponde al dominio de asociaciones patente-chofer.")
    asociaciones: dict[str, dict[str, set[str]]] = {}
    for viaje in viajes:
        choferes = {
            chofer for chofer in _valores_multivalor(viaje, "choferes")
            if normalizar_texto_atlas(chofer) not in _CHOFERES_AUSENTES
        }
        for patente in (*_valores_multivalor(viaje, "patentes_tracto"), *_valores_multivalor(viaje, "patentes_rampla")):
            registro = asociaciones.setdefault(patente, {"choferes": set(), "transportes": set(), "guias": set()})
            registro["choferes"].update(choferes)
            valor_transporte = str(viaje.get("numero_transporte", "")).strip()
            if valor_transporte:
                registro["transportes"].add(valor_transporte)
            registro["guias"].update(_valores_multivalor(viaje, "numeros_guia"))
    soporte = tuple(
        {
            "patente": patente,
            "estado_asociacion_chofer": "SIN_CHOFER",
            "choferes_asociados": "",
            "transportes_soporte": " | ".join(sorted(registro["transportes"])),
            "guias_soporte": " | ".join(sorted(registro["guias"])),
        }
        for patente, registro in sorted(asociaciones.items())
        if not registro["choferes"]
    )
    return ResultadoConsultaAtlas(
        consulta_interpretada=consulta, resultado=len(soporte),
        unidades=_UNIDADES_POR_METRICA[consulta.metrica],
        total_coincidencias=len(soporte), viajes_soporte=soporte,
    )


def _parsear_fecha_evento(evento: Mapping[str, object]) -> date | None:
    """Fecha del HECHO operacional, nunca fecha de alta/gestión.

    Orden explícito: fecha declarada del evento, fecha operacional obtenida
    del viaje y, para eventos históricos, su campo legacy ``fecha``. Un
    ``creado_en`` sólo dice cuándo Atlas lo registró y no puede meter un
    viaje antiguo dentro de "últimos N días".
    """
    for campo in ("fecha_evento", "fecha_operacional", "fecha"):
        valor = str(evento.get(campo, "")).strip()
        fecha = _parsear_fecha_dataset(valor)
        if fecha is not None:
            return fecha
        try:
            return datetime.fromisoformat(valor.replace("Z", "+00:00")).date()
        except ValueError:
            pass
    return None


_DIMENSIONES_EVENTO_DESDE_VIAJE = {
    "chofer": "choferes", "cliente": "clientes", "obra": "obras_destino",
    "destino": "direccion_entrega", "comuna": "localidad_entrega",
    "patente_tracto": "patentes_tracto", "patente_rampla": "patentes_rampla",
    "origen": "planta_origen", "material": "materiales", "tipo_carga": "tipos_carga",
}


def enriquecer_eventos_operacionales(
    eventos: Sequence[Mapping[str, object]], viajes: Sequence[Mapping[str, str]],
) -> list[dict[str, object]]:
    """Proyección read-only evento → viaje → dimensiones consultables.

    No persiste ni migra el evento: el transporte sólo se une si identifica
    exactamente un viaje. Así también los JSON históricos V1 son
    consultables y un transporte inexistente/ambiguo queda absteniéndose.
    """
    def sin_valor(valor: object) -> bool:
        return valor is None or (isinstance(valor, (list, tuple, set, dict)) and not valor) or not str(valor).strip()

    por_transporte: dict[str, Mapping[str, str] | None] = {}
    for viaje in viajes:
        transporte = str(viaje.get("numero_transporte", "")).strip()
        if not transporte:
            continue
        por_transporte[transporte] = viaje if transporte not in por_transporte else None
    salida: list[dict[str, object]] = []
    for original in eventos:
        evento = dict(original)
        viaje = por_transporte.get(str(evento.get("numero_transporte", "")).strip())
        if viaje is not None:
            for destino, origen in (
                ("viaje_id", "viaje_id"), ("numeros_guia", "numeros_guia"),
                ("fecha_operacional", "fecha"),
            ):
                if sin_valor(evento.get(destino)):
                    evento[destino] = str(viaje.get(origen, "")).strip()
            for destino, origen in _DIMENSIONES_EVENTO_DESDE_VIAJE.items():
                if sin_valor(evento.get(destino)):
                    evento[destino] = str(viaje.get(origen, "")).strip()
        salida.append(evento)
    return salida


def ejecutar_consulta_eventos(
    consulta: ConsultaAtlas, eventos: Sequence[Mapping[str, object]],
) -> ResultadoConsultaAtlas:
    """Bloque UNIVERSAL V1 (Bloque 9/19 del ticket) -- ejecutor
    determinístico del dominio EVENTOS. Domain-agnóstico A PROPÓSITO
    (Bloque 21: anti-hardcode): `tipo_evento` NUNCA se valida contra una
    lista cerrada de eventos conocidos de MBT/AZA -- cuenta/agrupa lo
    que exista en los datos, sea "TIENE_ESTADIA" o "RECHAZO_TEMPERATURA"
    de un rubro completamente distinto (Bloque 20 del ticket). Recibe
    `eventos` ya construidos (`eventos_operacionales.
    construir_eventos_operacionales`) -- nunca lee Mobile directamente."""
    validar_consulta(consulta)
    if consulta.dominio != DOMINIO_EVENTOS:
        raise ErrorConsultaAtlas(f"ejecutar_consulta_eventos sólo resuelve el dominio {DOMINIO_EVENTOS!r}.")
    if consulta.metrica not in _METRICAS_POR_DOMINIO[DOMINIO_EVENTOS]:
        raise ErrorConsultaAtlas(f"Métrica no soportada para EVENTOS: {consulta.metrica!r}")
    rango_fecha = _rango_fecha_de_consulta(consulta)

    def _valor_evento(evento: Mapping[str, object], campo: str) -> str:
        # Bloque ANALYTICS V1 -- `evento.get(campo)` puede devolver el
        # `None` real de JSON (p. ej. `estado_gestion` de un tipo que no
        # requiere gestión, ver `registrar_evento`) -- `str(None)` daría
        # la cadena NO VACÍA "None", que este filtro/agrupación
        # confundiría con un valor real. "Ausente" siempre es "", nunca
        # el texto "None".
        crudo = evento.get(campo)
        directo = str(crudo).strip() if crudo is not None else ""
        if directo:
            return directo
        snapshot = evento.get("snapshot")
        if not isinstance(snapshot, Mapping):
            return ""
        if campo == "chofer":
            return str(snapshot.get("chofer", "")).strip()
        if campo == "chofer_id":
            return str(snapshot.get("rut_chofer", "")).strip()
        return ""

    def _coincide(evento: Mapping[str, object]) -> bool:
        if rango_fecha is not None:
            fecha = _parsear_fecha_evento(evento)
            if fecha is None or not (rango_fecha[0] <= fecha <= rango_fecha[1]):
                return False
        tipo_filtro = consulta.filtros.get("tipo_evento")
        if tipo_filtro is not None:
            tipo_evento_normalizado = normalizar_texto_atlas(str(evento.get("tipo_evento", "")))
            tipo_filtro_normalizado = normalizar_texto_atlas(tipo_filtro)
            # Bloque UNIVERSAL V1 (Bloque 19 caso B del ticket) -- filtro
            # JERÁRQUICO por prefijo: "DEVOLUCION" (genérico, "cuántas
            # devoluciones tuvo X") coincide con "DEVOLUCION_TOTAL" y
            # "DEVOLUCION_PARCIAL" (mismo convenio de nombres ya usado
            # por `mobile.TIPOS_NOVEDAD`) -- nunca sólo igualdad exacta,
            # que dejaría fuera las subcategorías. Un tipo exacto
            # ("DEVOLUCION_TOTAL") sigue exigiendo igualdad exacta.
            if tipo_evento_normalizado != tipo_filtro_normalizado and not tipo_evento_normalizado.startswith(
                tipo_filtro_normalizado + "_"
            ):
                return False
        for campo in ("chofer", "cliente", "obra"):
            valor = consulta.filtros.get(campo)
            if valor is None:
                continue
            if normalizar_texto_atlas(_valor_evento(evento, campo)) != normalizar_texto_atlas(valor):
                return False
        # Bloque ANALYTICS V1 -- filtro genérico y reutilizable por
        # `estado_gestion` (y cualquier otro campo real futuro del
        # evento que no requiera resolución especial): "EN_ESPERA" es la
        # ÚNICA macro soportada -- se expande a los estados reales
        # equivalentes ya definidos en `ESTADOS_GESTION_EQUIVALENTES`
        # (reutiliza la misma agrupación canónica de `registro_eventos_
        # operacionales`, nunca una lista paralela); un valor real
        # (APROBADA/RECHAZADA/...) exige igualdad exacta. Un evento sin
        # `estado_gestion` (tipo que no requiere gestión) nunca coincide
        # con ningún valor ni macro -- "ausente" no es "en espera".
        estado_gestion_filtro = consulta.filtros.get("estado_gestion")
        if estado_gestion_filtro is not None:
            estado_gestion_evento = _valor_evento(evento, "estado_gestion")
            if not estado_gestion_evento:
                return False
            equivalentes = ESTADOS_GESTION_EQUIVALENTES.get(estado_gestion_filtro, (estado_gestion_filtro,))
            if estado_gestion_evento not in equivalentes:
                return False
        guia = consulta.filtros.get("numero_guia")
        if guia is not None:
            guias = evento.get("numeros_guia", evento.get("numero_guia", ""))
            if isinstance(guias, (list, tuple, set)):
                valores_guia = {str(g).strip() for g in guias}
            else:
                valores_guia = {g.strip() for g in str(guias).split("|") if g.strip()}
            if str(guia).strip() not in valores_guia:
                return False
        return True

    coincidencias = [
        e for e in eventos
        if str(e.get("estado", "ACTIVO")).strip().upper() == "ACTIVO" and _coincide(e)
    ]
    unidades = _UNIDADES_POR_METRICA[consulta.metrica]

    def _distintos(*campos: str) -> tuple[str, ...]:
        valores = set()
        for evento in coincidencias:
            valor = next((_valor_evento(evento, campo) for campo in campos if _valor_evento(evento, campo)), "")
            if valor:
                valores.add(valor)
        return tuple(sorted(valores))

    def _choferes_distintos() -> tuple[str, ...]:
        por_id: dict[str, str] = {}
        for evento in coincidencias:
            nombre = _valor_evento(evento, "chofer")
            identificador = _valor_evento(evento, "chofer_id")
            clave = re.sub(r"[^A-Z0-9]", "", normalizar_texto_atlas(identificador or nombre))
            if clave and nombre:
                por_id.setdefault(clave, nombre)
        return tuple(sorted(por_id.values()))

    if consulta.agrupacion is None:
        if consulta.metrica == METRICA_COUNT_EVENTOS:
            resultado: object = len(coincidencias)
        elif consulta.metrica == METRICA_COUNT_DISTINCT_VIAJE:
            resultado = len(_distintos("viaje_id", "numero_transporte"))
        elif consulta.metrica == METRICA_COUNT_DISTINCT_CHOFER:
            resultado = len(_choferes_distintos())
        elif consulta.metrica == METRICA_LIST_DISTINCT_CHOFER:
            resultado = _choferes_distintos()
        else:  # LIST_VIAJES
            resultado = _distintos("viaje_id", "numero_transporte")
        return ResultadoConsultaAtlas(
            consulta_interpretada=consulta, resultado=resultado, unidades=unidades,
            total_coincidencias=len(coincidencias), viajes_soporte=tuple(coincidencias),
        )

    if consulta.metrica != METRICA_COUNT_EVENTOS:
        raise ErrorConsultaAtlas("Agrupación no soportada para esta métrica de eventos.")

    acumulado: dict[str, int] = {}
    por_grupo: dict[str, list[Mapping[str, object]]] = {}
    for evento in coincidencias:
        clave = _valor_evento(evento, consulta.agrupacion)
        if not clave:
            continue  # Bloque 11 -- nunca agrupar bajo una clave vacía/sin resolver
        acumulado[clave] = acumulado.get(clave, 0) + 1
        por_grupo.setdefault(clave, []).append(evento)

    filas = [{"grupo": clave, "valor": valor} for clave, valor in acumulado.items()]
    filas.sort(key=lambda f: f["valor"], reverse=(consulta.orden == "DESC"))
    if consulta.limite is not None:
        filas = filas[: consulta.limite]
    grupos_incluidos = {f["grupo"] for f in filas}
    soporte: list[Mapping[str, object]] = []
    for grupo in grupos_incluidos:
        soporte.extend(por_grupo.get(grupo, ()))

    return ResultadoConsultaAtlas(
        consulta_interpretada=consulta, resultado=tuple(filas), unidades=unidades,
        total_coincidencias=len(coincidencias), viajes_soporte=tuple(soporte),
    )


def ejecutar_consulta_incidencias_documentales(
    consulta: ConsultaAtlas, incidencias: Sequence[Mapping[str, object]],
) -> ResultadoConsultaAtlas:
    """Bloque 9 -- ejecutor determinístico del dominio
    INCIDENCIAS_DOCUMENTALES. Lee EXCLUSIVAMENTE lo que el repositorio
    canónico ya entrega (`atlas_core.incidencias_documentales.
    AlmacenIncidenciasDocumentales.listar()`, convertido a dict por el
    llamador) -- nunca infiere una incidencia contando viajes en estado
    REVISAR. Cuenta REGISTROS individuales tal como el repositorio los
    entrega (Bloque 4.A: "seguir el contrato real del repositorio", el
    mismo criterio que ya usa el contador "Total" de la pestaña
    Incidencias Documentales de Desktop). Si varias guías comparten el
    mismo `numero_transporte` (mismo viaje, la misma incidencia real
    duplicada en más de una guía), lo señala en `advertencias` -- nunca
    lo oculta ni recalcula con una regla de agrupación paralela."""
    validar_consulta(consulta)
    if consulta.dominio != DOMINIO_INCIDENCIAS_DOCUMENTALES:
        raise ErrorConsultaAtlas(
            f"ejecutar_consulta_incidencias_documentales sólo resuelve el dominio "
            f"{DOMINIO_INCIDENCIAS_DOCUMENTALES!r}."
        )
    registros = list(incidencias)
    guia = consulta.filtros.get("numero_guia")
    if guia is not None:
        registros = [r for r in registros if str(r.get("numero_guia", "")).strip() == str(guia).strip()]
    unidades = _UNIDADES_POR_METRICA[consulta.metrica]
    transportes = {
        str(r.get("numero_transporte", "")).strip()
        for r in registros if str(r.get("numero_transporte", "")).strip()
    }
    advertencias: tuple[str, ...] = ()
    if transportes and len(transportes) != len(registros):
        advertencias = (f"Corresponden a {len(transportes)} viaje{'s' if len(transportes) != 1 else ''}.",)
    return ResultadoConsultaAtlas(
        consulta_interpretada=consulta, resultado=len(registros), unidades=unidades,
        total_coincidencias=len(registros), viajes_soporte=tuple(registros),
        advertencias=advertencias,
    )
