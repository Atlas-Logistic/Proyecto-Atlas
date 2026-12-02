"""Consultas Atlas V1 -- orquestador de un extremo a otro (Bloque 22):

    pregunta -> interpretador -> ConsultaAtlas -> validador ->
    ejecutor determinístico -> ResultadoConsultaAtlas -> presentación.

Punto de entrada único que Desktop invoca (vía el CLI de
`atlas_core.cli_consulta_atlas`) -- nunca acopla la presentación
directamente al CSV ni duplica el cálculo del Motor (Bloque 22: "no
acoplar renderer directamente a CSV con lógica duplicada")."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from atlas_core.consultas_atlas import (
    DOMINIO_EVENTOS,
    DOMINIO_ASOCIACIONES_PATENTE_CHOFER,
    DOMINIO_INCIDENCIAS_DOCUMENTALES,
    DOMINIO_VIAJES,
    METRICA_COUNT_DISTINCT_CHOFER,
    METRICA_COUNT_DISTINCT_VIAJE,
    METRICA_COUNT_DISTINCT_RELACION,
    METRICA_COUNT_EVENTOS,
    METRICA_COUNT_GUIAS,
    METRICA_COUNT_INCIDENCIAS,
    METRICA_COUNT_PATENTES_SIN_CHOFER,
    METRICA_COUNT_VIAJES,
    METRICA_LIST_RELACION,
    METRICA_LISTAR_VIAJES,
    METRICA_LIST_DISTINCT_CHOFER,
    METRICA_LIST_VIAJES,
    METRICA_SUM_KM,
    METRICA_SUM_PESO,
    METRICA_SUM_TIEMPO,
    ConsultaAtlas,
    ErrorConsultaAtlas,
    ResultadoConsultaAtlas,
    cargar_viajes,
    enriquecer_eventos_operacionales,
    ejecutar_consulta_atlas,
    ejecutar_consulta_asociaciones_patente_chofer,
    ejecutar_consulta_eventos,
    ejecutar_consulta_incidencias_documentales,
    validar_consulta,
    validar_consistencia_respuesta,
)
from atlas_core.consultas_atlas import (
    ADICIONAL_CONFIRMADO, ADICIONAL_PENDIENTE, FILTROS_OBSERVACION, METRICA_SUM_ADICIONAL,
    montos_adicional_confirmados, parsear_filtro_adicional,
)
from atlas_core.incidencias_documentales import AlmacenIncidenciasDocumentales
from atlas_core.interpretador_consultas import (
    CatalogosConsulta,
    construir_catalogos_consulta,
    busqueda_transporte_explicita,
    interpretar_consulta_determinista,
    validar_compatibilidad_semantica,
)
from atlas_core.registro_eventos_operacionales import leer_eventos_operacionales
from atlas_core.proveedor_interpretacion_consultas import ProveedorInterpretacionConsulta

# Bloque B1 V2 (Bloque 16 del ticket) -- observabilidad SÓLO en logs
# internos de depuración, nunca en la UI principal ni en el JSON que
# recibe Desktop. Nunca registra la credencial ni el prompt completo de
# B1 -- sólo la decisión (intención propuesta, incompatibilidades,
# si escaló a B1).
_registro = logging.getLogger(__name__)

ESTADO_OK = "OK"
ESTADO_AMBIGUA = "AMBIGUA"
ESTADO_SIN_RESULTADOS = "SIN_RESULTADOS"
ESTADO_NO_INTERPRETABLE = "NO_INTERPRETABLE"
ESTADO_CONSULTA_INVALIDA = "CONSULTA_INVALIDA"
# Bloque B1 V2.1 (regresión "3 -> 0 incidencias sin cambio real de
# datos") -- distingue "la fuente de incidencias nunca se indicó" (el
# llamador -- Desktop -- no pasó `ruta_incidencias`, casi siempre una
# raíz Atlas sin resolver o un proceso Desktop desactualizado) de
# "el repositorio real está vacío" (`ruta_incidencias` sí se indicó,
# el archivo simplemente no existe todavía -- eso SÍ es cero real,
# mismo criterio que ya usa `src/incidencias_documentales.js`).
# Nunca responder "0" con la misma confianza en ambos casos.
ESTADO_FUENTE_NO_DISPONIBLE = "FUENTE_NO_DISPONIBLE"


@dataclass(frozen=True)
class RespuestaConsultaAtlas:
    """Lo que Desktop necesita para presentar la respuesta (Bloque 11):
    `texto_respuesta` breve y operacional, nunca un párrafo de
    razonamiento; `resultado` trae siempre las filas soporte reales
    cuando `estado == OK` (Bloque 9: trazabilidad); `opciones_aclaracion`
    sólo se llena cuando `estado == AMBIGUA` (Bloque 14)."""

    estado: str
    texto_respuesta: str
    resultado: ResultadoConsultaAtlas | None = None
    opciones_aclaracion: tuple[str, ...] = ()


_NOMBRE_FILTRO_LEGIBLE = {
    "chofer": "chofer", "cliente": "cliente", "obra": "obra", "destino": "destino",
    "comuna": "comuna", "material": "material", "tipo_carga": "tipo de carga",
    "patente_tracto": "patente tracto", "patente_rampla": "patente rampla",
    "estado": "estado", "numero_guia": "guía", "numero_transporte": "transporte",
    "periodo": "período", "patente": "patente",
    "rut": "RUT", "origen": "planta", "region": "región", "viaje": "viaje",
    "peso": "peso", "fecha": "fecha",
}
_NOMBRE_PERIODO_LEGIBLE = {
    "HOY": "hoy", "AYER": "ayer", "ESTA_SEMANA": "esta semana",
    "SEMANA_PASADA": "la semana pasada", "ESTE_MES": "este mes", "MES_PASADO": "el mes pasado",
}
_NOMBRE_AGRUPACION_LEGIBLE = {
    "chofer": "chofer", "cliente": "cliente", "obra": "obra", "destino": "destino",
    "comuna": "comuna", "material": "material", "tipo_carga": "tipo de carga",
    "dia": "día", "semana": "semana", "mes": "mes",
    # Bloque ANALYTICS V1 (caso real "¿Cuántas estadías hay aprobadas y
    # cuántas en espera?").
    "estado_gestion": "estado de gestión",
}
# Bloque ANALYTICS V1 -- término legible por estado real de gestión
# (nunca el enum técnico en mayúsculas en la respuesta al usuario).
# REPORTADA/ENVIADA/PENDIENTE_RESPUESTA se presentan juntas como "en
# espera" -- son estados operacionales EQUIVALENTES a ojos de Javier
# (misma agrupación canónica que ya usa el filtro `EN_ESPERA`, ver
# `consultas_atlas.ESTADOS_GESTION_EQUIVALENTES`); el dato agrupado que
# de verdad se calculó sigue siendo el real y granular (nunca se suma
# en el ejecutor) -- este mapeo es SÓLO de presentación.
_ESTADO_GESTION_LEGIBLE = {
    "APROBADA": "aprobada", "RECHAZADA": "rechazada",
    "REPORTADA": "en espera", "ENVIADA": "en espera", "PENDIENTE_RESPUESTA": "en espera",
}


def _etiqueta_estado_gestion(valor: str) -> str:
    return _ESTADO_GESTION_LEGIBLE.get(valor, valor.replace("_", " ").lower())


def _calificador_estado_gestion(valor: str, n: int) -> str:
    """Concuerda en número SÓLO los adjetivos reales -- "en espera" es
    una frase invariable ("2 estadías en espera", nunca "en esperas")."""
    etiqueta = _etiqueta_estado_gestion(valor)
    if etiqueta == "en espera":
        return etiqueta
    return etiqueta if n == 1 else f"{etiqueta}s"
# Bloque UNIVERSAL V1 (Bloque 9/16 del ticket) -- nombre humano de cada
# tipo de evento (singular, plural). Un `tipo_evento` desconocido por
# esta tabla (rubro futuro, Bloque 20/21: anti-hardcode) usa un
# fallback genérico (ver `_etiqueta_evento`), nunca revienta.
_NOMBRE_EVENTO_LEGIBLE = {
    "TIENE_ESTADIA": ("estadía", "estadías"),
    "ESPERA_AUTORIZACION_ESTADIA": ("espera de autorización de estadía", "esperas de autorización de estadía"),
    "DEVOLUCION_TOTAL": ("devolución total", "devoluciones totales"),
    "DEVOLUCION_PARCIAL": ("devolución parcial", "devoluciones parciales"),
    "DEVOLUCION": ("devolución", "devoluciones"),
    "DOBLE_VUELTA": ("doble vuelta", "dobles vueltas"),
}
# Bloque UNIVERSAL V1 (Bloque 8/16 del ticket) -- nombre humano de cada
# RELACIÓN (singular, plural).
_NOMBRE_RELACION_LEGIBLE = {
    "chofer": ("chofer", "choferes"), "cliente": ("cliente", "clientes"), "obra": ("obra", "obras"),
    "destino": ("destino", "destinos"), "comuna": ("comuna", "comunas"), "material": ("material", "materiales"),
    "tipo_carga": ("tipo de carga", "tipos de carga"), "guia": ("guía", "guías"),
    "patente_tracto": ("patente tracto", "patentes tracto"), "patente_rampla": ("patente rampla", "patentes rampla"),
    "vehiculo": ("patente", "patentes"), "transporte": ("transporte", "transportes"),
}


def _etiqueta_evento(tipo_evento: str | None, n: int) -> str:
    if not tipo_evento:
        return "incidencia operacional" if n == 1 else "incidencias operacionales"
    par = _NOMBRE_EVENTO_LEGIBLE.get(tipo_evento or "")
    if par is not None:
        return par[0] if n == 1 else par[1]
    return (tipo_evento or "evento").replace("_", " ").lower()


def _filtros_legibles(consulta: ConsultaAtlas) -> str:
    partes = []
    filtros = consulta.filtros
    for campo, valor in filtros.items():
        if campo == "periodo":
            partes.append(_NOMBRE_PERIODO_LEGIBLE.get(valor, valor))
            continue
        if campo == "ausente_alguno":
            partes.append("con algún dato faltante")
            continue
        if campo in ("ausente", "presente"):
            campos = ", ".join(_NOMBRE_FILTRO_LEGIBLE.get(c, c) for c in str(valor).split(",") if c)
            partes.append(f"{'sin' if campo == 'ausente' else 'con'} {campos}")
            continue
        if campo == "fecha_desde" and "fecha_hasta" in filtros and filtros["fecha_hasta"] != valor:
            partes.append(f"período {valor} al {filtros['fecha_hasta']} (ambos incluidos)")
            continue
        if campo == "fecha_hasta" and "fecha_desde" in filtros:
            continue
        if campo == "fecha_desde" and filtros.get("fecha_hasta") == valor:
            partes.append(f"fecha {valor}")
            continue
        if campo == "fecha_hasta" and filtros.get("fecha_desde") == valor:
            continue
        etiqueta = _NOMBRE_FILTRO_LEGIBLE.get(campo, campo)
        partes.append(f"{etiqueta} {valor}")
    return ", ".join(partes)


# Frases que ya resuelven las capacidades existentes (consulta de ausencia
# general y bandeja de revisiones de B1).
_OPCIONES_FALTANTES_REVISIONES = (
    "qué viajes tienen datos faltantes",
    "muéstrame los viajes con revisión pendiente",
)


def _resumen_faltantes_generales(resultado: ResultadoConsultaAtlas) -> str:
    """Qué falta, por dato y por nivel (guía o dato consolidado del viaje),
    y qué no incluye la consulta."""
    items = resultado.faltantes or ()
    viajes_por_campo: dict[str, set[str]] = {}
    for item in items:
        viajes_por_campo.setdefault(str(item["campo"]), set()).add(str(item["viaje_id"]))
    partes = []
    if items:
        por_dato = ", ".join(
            f"{_NOMBRE_FILTRO_LEGIBLE.get(c, c.replace('_', ' '))} {len(v)}"
            for c, v in sorted(viajes_por_campo.items(), key=lambda par: (-len(par[1]), par[0]))
        )
        en_guia = sum(1 for i in items if i.get("nivel") == "GUIA")
        partes.append(
            f"Viajes por dato faltante: {por_dato}. "
            f"{len(items)} faltante{'s' if len(items) != 1 else ''}: {en_guia} en guías y "
            f"{len(items) - en_guia} sólo en el dato consolidado del viaje."
        )
    partes.append(
        "No incluye revisiones operacionales pendientes ni la patente de rampla "
        "(un camión rígido no la lleva; consúltala con «viajes sin rampla»)."
    )
    return " ".join(partes)


def _nota_cobertura_km(resultado: ResultadoConsultaAtlas) -> str | None:
    """Bloque 10 -- si sólo ALGUNOS de los viajes que cumplen el filtro
    tienen distancia calculada, decirlo brevemente en vez de sumar en
    silencio sólo sobre los que sí la tienen (Bloque 12: "responder con
    los datos disponibles y anotar la cobertura si es relevante")."""
    total = resultado.total_coincidencias
    if total <= 1:
        return None
    con_distancia = sum(
        1 for v in resultado.viajes_soporte
        if str(v.get("distancia_km", "")).strip() not in ("", "0", "0.0")
    )
    if con_distancia and con_distancia != total:
        return f"Disponible en {con_distancia} de {total} viaje{'s' if total != 1 else ''}."
    return None


def _formatear_respuesta_incidencias(resultado: ResultadoConsultaAtlas) -> str:
    """Bloque 4.A/12 -- dominio INCIDENCIAS_DOCUMENTALES: cuenta
    registros, tal como el repositorio canónico los entrega (nunca
    infiere contando viajes REVISAR)."""
    n = resultado.resultado
    texto = f"Hay {n} incidencia{'s' if n != 1 else ''} documental{'es' if n != 1 else ''} registrada{'s' if n != 1 else ''}."
    if resultado.advertencias:
        texto += f" {resultado.advertencias[0]}"
    return texto


def _formatear_respuesta_eventos(resultado: ResultadoConsultaAtlas) -> str:
    """Bloque 9/16 -- dominio EVENTOS: "Retamal tuvo 2 estadías.",
    "Salomon Sack tuvo 2 devoluciones.", o el ranking cuando la pregunta
    pidió el TOP ("X tuvo más devoluciones")."""
    consulta = resultado.consulta_interpretada
    tipo_evento = consulta.filtros.get("tipo_evento")
    sujeto = consulta.filtros.get("chofer") or consulta.filtros.get("cliente") or consulta.filtros.get("obra")

    if consulta.agrupacion is not None:
        filas = resultado.resultado
        etiqueta_plural = _etiqueta_evento(tipo_evento, 2)
        if not filas:
            return f"No encontré {etiqueta_plural} para agrupar por {_NOMBRE_AGRUPACION_LEGIBLE.get(consulta.agrupacion, consulta.agrupacion)}."
        if consulta.agrupacion == "estado_gestion":
            # Bloque ANALYTICS V1 -- presentación legible + colapso de
            # los 3 estados reales "en espera" en una sola línea sumada
            # (el dato granular real sigue disponible en `resultado.
            # resultado`/`viajes_soporte`, esto es sólo texto). Nunca
            # reordena por magnitud -- mismo orden que ya trae el
            # ejecutor (determinístico, primer-visto).
            colapsado: dict[str, float] = {}
            for f in filas:
                etiqueta = _etiqueta_estado_gestion(str(f["grupo"]))
                colapsado[etiqueta] = colapsado.get(etiqueta, 0) + f["valor"]
            resumen = ", ".join(f"{etiqueta} ({_formatear_numero(valor)})" for etiqueta, valor in colapsado.items())
            return f"{etiqueta_plural.capitalize()} por estado de gestión: {resumen}."
        if consulta.limite == 1:
            top = filas[0]
            comparativo = "menos" if consulta.orden == "ASC" else "más"
            return f"{top['grupo']} tuvo {comparativo} {etiqueta_plural} ({_formatear_numero(top['valor'])})."
        ranking = ", ".join(f"{f['grupo']} ({_formatear_numero(f['valor'])})" for f in filas)
        etiqueta_agrupacion = _NOMBRE_AGRUPACION_LEGIBLE.get(consulta.agrupacion, consulta.agrupacion)
        return f"{etiqueta_plural.capitalize()} por {etiqueta_agrupacion}: {ranking}."

    if consulta.metrica == METRICA_LIST_DISTINCT_CHOFER:
        nombres = resultado.resultado
        return "No encontré choferes con ese evento." if not nombres else f"Choferes: {', '.join(nombres)}."
    if consulta.metrica == METRICA_LIST_VIAJES:
        viajes = resultado.resultado
        return "No encontré viajes con ese evento." if not viajes else f"Viajes: {', '.join(viajes)}."
    n = resultado.resultado
    etiqueta = _etiqueta_evento(tipo_evento, n)
    # Bloque ANALYTICS V1 -- "cuántas estadías están aprobadas": el
    # filtro por un único estado de gestión debe quedar explícito en el
    # texto (nunca un "Se registraron N estadías" ambiguo que oculte
    # cuál subconjunto se contó).
    estado_gestion_filtro = consulta.filtros.get("estado_gestion")
    calificador_estado = f" {_calificador_estado_gestion(estado_gestion_filtro, n)}" if estado_gestion_filtro else ""
    if consulta.metrica == METRICA_COUNT_DISTINCT_CHOFER:
        return f"{n} chofer{'es' if n != 1 else ''} tienen {etiqueta}."
    if consulta.metrica == METRICA_COUNT_DISTINCT_VIAJE:
        return f"{n} viaje{'s' if n != 1 else ''} tienen {etiqueta}."
    if sujeto:
        return f"{sujeto} tuvo {n} {etiqueta}{calificador_estado}."
    return f"Se registraron {n} {etiqueta}{calificador_estado}."


def _formatear_respuesta_relacion(resultado: ResultadoConsultaAtlas) -> str:
    """Bloque 8/16 -- "qué patentes ha usado X", "con qué chofer está
    vinculada X", "qué cliente aparece en el viaje X": proyecta valores
    distintos, respuesta breve nombrando el sujeto de la pregunta."""
    consulta = resultado.consulta_interpretada
    valores = resultado.resultado
    par = _NOMBRE_RELACION_LEGIBLE.get(consulta.relacion or "", (consulta.relacion or "valor", (consulta.relacion or "valores") + "s"))
    etiqueta = par[0] if len(valores) == 1 else par[1]
    if len(consulta.filtros) > 1 or any(c in consulta.filtros for c in ("ausente", "presente", "fecha_desde", "periodo")):
        # Varios criterios: se nombran todos y se dice cuántos son.
        contexto = _filtros_legibles(consulta)
        if not valores:
            return f"No encontré {par[1]} ({contexto})."
        return f"{len(valores)} {etiqueta} ({contexto}): {', '.join(valores)}."
    sujeto = next(iter(consulta.filtros.values()), "")
    if not valores:
        return f"No encontré {etiqueta} asociad{'a' if len(valores) == 1 else 'as'} a {sujeto}." if sujeto else f"No encontré {etiqueta}."
    lista = ", ".join(valores)
    if sujeto:
        return f"{sujeto}: {etiqueta} {lista}."
    return f"{etiqueta.capitalize()}: {lista}."


def _formatear_respuesta_count_distinct_relacion(resultado: ResultadoConsultaAtlas) -> str:
    """Bloque UNIVERSAL V1.1 (Bloque 2 del ticket) -- "cuántas patentes/
    clientes/obras/...": mismo vocabulario humano por relación que ya
    usa `_formatear_respuesta_relacion` (`_NOMBRE_RELACION_LEGIBLE`),
    pero devolviendo la CANTIDAD, nunca la lista de valores."""
    consulta = resultado.consulta_interpretada
    n = resultado.resultado
    par = _NOMBRE_RELACION_LEGIBLE.get(consulta.relacion or "", (consulta.relacion or "valor", (consulta.relacion or "valores") + "s"))
    etiqueta = par[0] if n == 1 else par[1]
    contexto = _filtros_legibles(consulta)
    sufijo = f" ({contexto})" if contexto else ""
    if n == 0:
        return f"No encontré {etiqueta}{sufijo}."
    return f"{n} {etiqueta}{sufijo}."


def _formatear_respuesta(resultado: ResultadoConsultaAtlas) -> str:
    """Bloque 11 -- respuesta breve y operacional, nunca un párrafo de
    razonamiento B1. Bloque 13 -- cero resultados nunca es un error."""
    consulta = resultado.consulta_interpretada
    if consulta.dominio == DOMINIO_INCIDENCIAS_DOCUMENTALES:
        return _formatear_respuesta_incidencias(resultado)
    if consulta.dominio == DOMINIO_EVENTOS:
        return _formatear_respuesta_eventos(resultado)
    if consulta.dominio == DOMINIO_ASOCIACIONES_PATENTE_CHOFER:
        n = resultado.resultado
        return (
            f"{n} patente{'s' if n != 1 else ''} sin asociación de chofer."
            if n else "No encontré patentes sin asociación de chofer."
        )
    if consulta.metrica == METRICA_LIST_RELACION:
        return _formatear_respuesta_relacion(resultado)
    if consulta.metrica == METRICA_COUNT_DISTINCT_RELACION:
        return _formatear_respuesta_count_distinct_relacion(resultado)

    contexto = _filtros_legibles(consulta)
    sufijo_contexto = f" ({contexto})" if contexto else ""

    if consulta.metrica == METRICA_COUNT_DISTINCT_CHOFER:
        n = resultado.resultado
        if n == 0:
            return f"No encontré choferes con viajes que cumplan esos criterios{sufijo_contexto}."
        return f"{n} chofer{'es' if n != 1 else ''}{sufijo_contexto}."

    if consulta.metrica == METRICA_LISTAR_VIAJES:
        n = resultado.total_coincidencias
        if n == 0:
            return f"No encontré viajes que cumplan esos criterios{sufijo_contexto}."
        return f"Encontré {n} viaje{'s' if n != 1 else ''}{sufijo_contexto}."

    if consulta.agrupacion is not None:
        filas = resultado.resultado
        if not filas:
            return f"No encontré datos para agrupar por {_NOMBRE_AGRUPACION_LEGIBLE.get(consulta.agrupacion, consulta.agrupacion)}{sufijo_contexto}."
        top = filas[0]
        if consulta.metrica == METRICA_SUM_PESO:
            valor_top = f"{_formatear_numero(top['valor'] / 1000.0)} toneladas"
        else:
            valor_top = f"{_formatear_numero(top['valor'])} {resultado.unidades}"
        return (
            f"Resultados por {_NOMBRE_AGRUPACION_LEGIBLE.get(consulta.agrupacion, consulta.agrupacion)}"
            f"{sufijo_contexto} -- el primero: {top['grupo']} con {valor_top}."
        )

    total = resultado.resultado
    if consulta.metrica == METRICA_COUNT_VIAJES:
        if total == 0:
            return f"No encontré viajes que cumplan esos criterios{sufijo_contexto}."
        return f"{total} viaje{'s' if total != 1 else ''}{sufijo_contexto}."
    if consulta.metrica == METRICA_COUNT_GUIAS:
        return f"{int(total)} guía{'s' if total != 1 else ''}{sufijo_contexto}."
    if consulta.metrica == METRICA_SUM_PESO:
        toneladas = total / 1000.0
        return f"{_formatear_numero(toneladas)} toneladas ({_formatear_numero(total)} kg){sufijo_contexto}."
    if consulta.metrica == METRICA_SUM_KM:
        # Bloque 10 -- `distancia_km` es la distancia RUTEADA (ORS
        # driving-hgv, ver `reporte_viajes.py`), nunca un GPS real de
        # recorrido (eso no existe todavía -- Ruta GPS V1 no implementada).
        # Se nombra explícitamente "km calculados", nunca "km recorridos
        # reales".
        texto = f"{_formatear_numero(total)} km calculados{sufijo_contexto}."
        cobertura = _nota_cobertura_km(resultado)
        return f"{texto} {cobertura}" if cobertura else texto
    if consulta.metrica == METRICA_SUM_TIEMPO:
        return f"{_formatear_numero(total)} minutos{sufijo_contexto}."
    return f"{_formatear_numero(total)} {resultado.unidades}{sufijo_contexto}."


def _formatear_numero(valor: object) -> str:
    if isinstance(valor, int):
        return str(valor)
    return f"{float(valor):.2f}".rstrip("0").rstrip(".")


def _cargar_incidencias(ruta_incidencias: str | Path | None) -> list[dict[str, object]]:
    """Read-only (Bloque 18/9): usa el repositorio canónico, nunca una
    lectura paralela del JSON. Un archivo ausente no es un error --
    significa "todavía no hay ninguna Incidencia Documental registrada"
    (mismo criterio ya usado por `src/incidencias_documentales.js`)."""
    if ruta_incidencias is None or not Path(ruta_incidencias).is_file():
        return []
    return [i.a_dict() for i in AlmacenIncidenciasDocumentales(ruta_incidencias).listar()]


def _cargar_eventos(raiz_atlas: str | Path | None, viajes: list[dict[str, str]]) -> list[dict[str, str]]:
    """Read-only (Bloque 9/13/18) -- usa el repositorio Mobile ya
    existente (`RepositorioEnviosMobile.historial()`), nunca una lectura
    paralela. Una raíz sin envíos todavía (carpeta ausente) no es un
    error -- significa "todavía no hay ningún evento operacional
    registrado" (mismo criterio ya establecido para incidencias)."""
    if raiz_atlas is None:
        return []
    salida = []
    for bruto in leer_eventos_operacionales(raiz=raiz_atlas).get("eventos", []):
        evento = dict(bruto)
        snapshot = evento.get("snapshot") if isinstance(evento.get("snapshot"), dict) else {}
        evento.setdefault("chofer", str(snapshot.get("chofer", "")).strip())
        evento.setdefault("chofer_id", str(snapshot.get("rut_chofer", "")).strip())
        salida.append(evento)
    return salida


def _cargar_observaciones(raiz_atlas, viajes):
    """(filas enriquecidas | None, diagnóstico, mensaje de error)."""
    from atlas_core.consulta_adicionales import FuenteObservacionesNoDisponible, indexar_observaciones, leer_eventos
    try:
        filas, diagnostico = indexar_observaciones(viajes, leer_eventos(raiz_atlas))
    except FuenteObservacionesNoDisponible as error:
        return None, {}, str(error)
    return filas, diagnostico, ""


def _pesos(valor: float | int) -> str:
    return "$" + f"{int(round(valor)):,}".replace(",", ".")


def _descripcion_adicional(filtros) -> str:
    estado = filtros.get("adicional_estado")
    base = {ADICIONAL_CONFIRMADO: "con adicional confirmado", ADICIONAL_PENDIENTE: "con adicional pendiente de confirmar"}.get(
        estado, "con adicional")
    if "adicional" not in filtros:
        return base if estado else ""
    comparador, montos = parsear_filtro_adicional(filtros["adicional"])
    if comparador is None:
        return base
    etiqueta = {"IGUAL": "de", "MAYOR": "superior a", "MENOR": "inferior a", "MAYOR_IGUAL": "de al menos",
                "MENOR_IGUAL": "de hasta"}[comparador]
    if estado is None:
        base = "con adicional confirmado"
    return f"{base} {etiqueta} {' o '.join(_pesos(m) for m in montos)}"


def _guia_legible(viaje) -> str:
    guias = str(viaje.get("numeros_guia") or "").replace(" | ", ", ").strip() or "sin guía"
    fecha = str(viaje.get("fecha") or "").strip()
    chofer = str(viaje.get("choferes") or "").strip()
    detalle = ", ".join(x for x in (fecha, chofer) if x)
    declarado = str(viaje.get("_adicional_declarado") or "")
    if declarado.isdigit():
        detalle = f"{detalle}, declarado {_pesos(int(declarado))}" if detalle else f"declarado {_pesos(int(declarado))}"
    return f"guía {guias}" + (f" ({detalle})" if detalle else "")


def _texto_observaciones(resultado, filas_observacion, diagnostico) -> str:
    """Respuesta para consultas con adicionales u observaciones: separa
    confirmados de pendientes, nunca suma un pendiente y, si se filtró por
    monto, informa los pendientes que podrían corresponder."""
    from dataclasses import replace as _replace
    consulta = resultado.consulta_interpretada
    filtros = dict(consulta.filtros)
    otros = {k: v for k, v in filtros.items() if k not in FILTROS_OBSERVACION}
    contexto = _filtros_legibles(ConsultaAtlas(metrica=consulta.metrica, filtros=otros))
    terminos = [t for t in str(filtros.get("observacion") or "").split("|") if t]
    partes_criterio = [x for x in (
        _descripcion_adicional(filtros),
        ("cuyas observaciones mencionan " + " y ".join(f"«{t}»" for t in terminos)) if terminos else "",
        contexto,
    ) if x]
    criterio = ", ".join(partes_criterio)
    viajes = list(resultado.viajes_soporte)
    if consulta.agrupacion is not None:
        filas = resultado.resultado
        if not filas:
            return f"No encontré viajes {criterio}."
        unidad = _pesos if consulta.metrica == METRICA_SUM_ADICIONAL else (lambda v: f"{int(v)} viaje{'s' if v != 1 else ''}")
        detalle = "; ".join(f"{f['grupo']}: {unidad(f['valor'])}" for f in filas[:10])
        return f"Resultados por {_NOMBRE_AGRUPACION_LEGIBLE.get(consulta.agrupacion, consulta.agrupacion)} ({criterio}): {detalle}."
    confirmados = [v for v in viajes if v.get("_adicional_estado") == ADICIONAL_CONFIRMADO]
    pendientes = [v for v in viajes if v.get("_adicional_estado") == ADICIONAL_PENDIENTE]
    n = resultado.total_coincidencias
    if consulta.metrica == METRICA_SUM_ADICIONAL:
        texto = (f"Total de adicionales confirmados: {_pesos(resultado.resultado)} en {len(confirmados)} "
                 f"viaje{'s' if len(confirmados) != 1 else ''} ({criterio}).")
    elif n == 0:
        texto = f"No encontré viajes {criterio}."
    else:
        verbo = "Encontré " if consulta.metrica == METRICA_LISTAR_VIAJES else ""
        texto = f"{verbo}{n} viaje{'s' if n != 1 else ''} {criterio}."
    if "adicional" in filtros and n and consulta.metrica != METRICA_SUM_ADICIONAL and (confirmados or pendientes):
        suma = sum(sum(montos_adicional_confirmados(v)) for v in confirmados)
        texto += (f" Con monto confirmado: {len(confirmados)}"
                  + (f" (total {_pesos(suma)})" if confirmados else "")
                  + f"; pendientes de confirmar monto: {len(pendientes)}.")
        if pendientes:
            texto += " Pendientes: " + "; ".join(_guia_legible(v) for v in pendientes[:10]) + (
                " …" if len(pendientes) > 10 else "") + "."
    # Con filtro de monto o de confirmados (o una suma), los pendientes que
    # cumplen todo lo demás podrían corresponder: se informan aparte.
    comparador = parsear_filtro_adicional(filtros["adicional"])[0] if "adicional" in filtros else None
    if filas_observacion is not None and "adicional" in filtros and filtros.get("adicional_estado") != ADICIONAL_PENDIENTE and (
            comparador is not None or filtros.get("adicional_estado") == ADICIONAL_CONFIRMADO
            or consulta.metrica == METRICA_SUM_ADICIONAL):
        sin_monto = dict(filtros, adicional="CUALQUIERA", adicional_estado=ADICIONAL_PENDIENTE)
        candidatos = ejecutar_consulta_atlas(
            _replace(consulta, metrica=METRICA_LISTAR_VIAJES, filtros=sin_monto, agrupacion=None, limite=None),
            filas_observacion).viajes_soporte
        if candidatos:
            texto += (f" Además, {len(candidatos)} viaje{'s' if len(candidatos) != 1 else ''} "
                      f"{'tiene' if len(candidatos) == 1 else 'tienen'} un adicional pendiente de confirmar monto "
                      "que no se incluye: " + "; ".join(_guia_legible(v) for v in candidatos[:10])
                      + (" …" if len(candidatos) > 10 else "") + ".")
    con_otras = [v for v in confirmados if str(v.get("_adicional_otras_pendientes") or "").isdigit()]
    if con_otras and "adicional" in filtros:
        texto += (f" {len(con_otras)} viaje{'s' if len(con_otras) != 1 else ''} con monto confirmado "
                  f"{'tiene' if len(con_otras) == 1 else 'tienen'} además otra observación de adicional sin monto "
                  "confirmado (no sumada): " + "; ".join(_guia_legible(v) for v in con_otras[:10]) + ".")
    sin_vinculo = int((diagnostico or {}).get("observaciones_adicional_sin_vinculo") or 0)
    if sin_vinculo and "adicional" in filtros:
        texto += (f" Atención: {sin_vinculo} observaci{'ón' if sin_vinculo == 1 else 'ones'} con adicional "
                  "no se pudo vincular a un viaje del reporte y no se incluye.")
    if (diagnostico or {}).get("eventos") == 0:
        texto += " El registro de observaciones está vacío; no demuestra que no existan adicionales fuera de esta fuente."
    return texto


def responder_consulta_atlas(
    pregunta: str, *, ruta_viajes: str | Path, ruta_incidencias: str | Path | None = None,
    raiz_atlas: str | Path | None = None,
    proveedor_interpretacion: ProveedorInterpretacionConsulta | None = None,
    consulta_anterior: ConsultaAtlas | None = None,
) -> RespuestaConsultaAtlas:
    """Punto de entrada único de Consultas Atlas V1. Read-only (Bloque
    18): nunca escribe nada, sólo lee `viajes.csv`, (dominio
    INCIDENCIAS_DOCUMENTALES) el repositorio canónico de incidencias, y
    (dominio EVENTOS, Bloque UNIVERSAL V1) los envíos Mobile bajo
    `raiz_atlas` -- misma raíz que ya usa Desktop para todo lo demás.

    Pipeline (Bloque 7 del ticket):
        determinístico -> [validador semántico] -> B1 (sólo si hace
        falta) -> [validador semántico] -> validador estructural ->
        ejecutor determinístico -> presentación.
    Toda cifra sigue saliendo siempre del ejecutor -- B1 nunca produce
    una respuesta numérica final, sólo una `ConsultaAtlas`.

    `consulta_anterior` (Bloque P0 CASO B, opcional -- `None` conserva
    el comportamiento de siempre, stateless): la `ConsultaAtlas` de la
    respuesta anterior (`respuesta.resultado.consulta_interpretada`) --
    el llamador (Desktop/CLI) es quien conserva ese único valor entre
    turnos, nunca este módulo. Un "muéstramelos" sin ningún contenido
    propio reutiliza su `filtros`/`dominio` EXACTOS (ver
    `interpretador_consultas._es_seguimiento_listar_bare`)."""
    # Valida fechas antes de cualquier ruta de interpretacion o proveedor.
    from atlas_core.interpretador_consultas import _filtros_periodo
    try:
        _filtros_periodo(pregunta.upper())
    except ValueError as error:
        return RespuestaConsultaAtlas(estado=ESTADO_CONSULTA_INVALIDA, texto_respuesta=str(error))
    viajes = cargar_viajes(ruta_viajes)
    from atlas_core.recuperacion_comuna_b1 import proyectar_comunas, proyectar_entregas
    viajes = proyectar_entregas(proyectar_comunas(viajes, raiz_atlas), raiz_atlas)
    # La direccion de entrega del reporte es de viaje; no identifica la
    # direccion de cada guia de un viaje con varios documentos.
    from atlas_core.consultas_atlas import normalizar_texto_atlas
    import re
    texto_seguro = normalizar_texto_atlas(pregunta)
    if (re.search(r"\bGUIAS?\b", texto_seguro)
            and re.search(r"\b(?:SIN|NO TIENEN?|FALTA(?:N)?)\s+(?:LA\s+)?DIRECCION(?: DE ENTREGA)?\b", texto_seguro)):
        return RespuestaConsultaAtlas(estado=ESTADO_NO_INTERPRETABLE,
            texto_respuesta="No puedo contar guias sin direccion de entrega: el reporte disponible contiene la direccion consolidada por viaje, no por guia.")
    from atlas_core.consulta_pendientes_b1 import consultar_pendientes_tecnicos
    pendientes = consultar_pendientes_tecnicos(pregunta, viajes, raiz_atlas)
    if pendientes is not None:
        if pendientes[0] == "limitacion":
            return RespuestaConsultaAtlas(estado=ESTADO_NO_INTERPRETABLE, texto_respuesta=pendientes[1])
        resultado = pendientes[1]
        return RespuestaConsultaAtlas(estado=ESTADO_OK if resultado.total_coincidencias else ESTADO_SIN_RESULTADOS,
                                      texto_respuesta=pendientes[2], resultado=resultado)
    # Observaciones operacionales (Mobile y correcciones humanas) por viaje:
    # alimentan el vocabulario del intérprete y, sólo si la consulta las
    # usa, las filas que filtra el ejecutor. Una fuente ilegible no impide
    # otras consultas; sí impide responder una que la necesita.
    filas_observacion, diagnostico_observacion, error_observacion = _cargar_observaciones(raiz_atlas, viajes)
    catalogos = construir_catalogos_consulta(filas_observacion if filas_observacion is not None else viajes)

    consulta, avisos = interpretar_consulta_determinista(
        pregunta, catalogos=catalogos, contexto_previo=consulta_anterior,
    )
    monto_ambiguo = next((a for a in avisos if a.startswith("AMBIGUO_MONTO:")), None)
    if monto_ambiguo is not None:
        valores = monto_ambiguo.split(":", 1)[1].split(",")
        opcion = re.sub(r"\b(" + "|".join(re.escape(v) for v in valores) + r")\b(?!\s*(?:mil|lucas|\.))",
                        lambda m: f"{int(m.group(1)) * 1000:,}".replace(",", "."), pregunta, flags=re.IGNORECASE)
        return RespuestaConsultaAtlas(
            estado=ESTADO_AMBIGUA,
            texto_respuesta=(f"¿El monto {' o '.join('$' + v for v in valores)} es en miles "
                             f"(por ejemplo ${int(valores[0]) * 1000:,})? Confírmalo para no filtrar un importe equivocado.".replace(",", ".")),
            opciones_aclaracion=(opcion,) if opcion != pregunta else (),
        )
    monto_invalido = next((a for a in avisos if a.startswith("MONTO_NO_INTERPRETABLE:")), None)
    if monto_invalido is not None:
        return RespuestaConsultaAtlas(
            estado=ESTADO_NO_INTERPRETABLE,
            texto_respuesta=(f"No pude interpretar el monto «{monto_invalido.split(':', 1)[1].lower()}» del adicional; "
                             "indica un importe como 30.000 o 30 mil (varios montos sólo con «de X o Y»)."),
        )

    if consulta is not None and (consulta.filtros.get("ausente") or consulta.filtros.get("ausente_alguno")):
        from atlas_core.consultas_atlas import _COLUMNA_PRESENCIA, _CAMPO_DOCUMENTO, _documentos_viaje
        campos = (consulta.filtros.get("ausente") or consulta.filtros["ausente_alguno"]).split(",")
        if any(_COLUMNA_PRESENCIA.get(c.strip()) not in v for c in campos for v in viajes):
            return RespuestaConsultaAtlas(estado=ESTADO_FUENTE_NO_DISPONIBLE,
                texto_respuesta="El reporte no contiene el campo solicitado; no puedo contar sus ausencias.")
        if consulta.metrica == METRICA_COUNT_GUIAS and any(c.strip() in _CAMPO_DOCUMENTO for c in campos):
            if any(not _documentos_viaje(v) and v.get("numeros_guia") for v in viajes):
                return RespuestaConsultaAtlas(estado=ESTADO_FUENTE_NO_DISPONIBLE,
                    texto_respuesta="El reporte no contiene el detalle documental necesario para contar las guias sin ese dato.")

    # Faltantes de datos y revisiones operacionales son fuentes distintas:
    # nunca se elige una por la persona.
    if "AMBIGUO_FALTANTES_REVISIONES" in avisos:
        return RespuestaConsultaAtlas(
            estado=ESTADO_AMBIGUA,
            texto_respuesta=(
                "¿Buscas viajes con datos faltantes (campos sin valor, como material, peso o chofer) "
                "o viajes con revisiones operacionales pendientes? Son consultas distintas."
            ),
            opciones_aclaracion=_OPCIONES_FALTANTES_REVISIONES,
        )
    if "FALTANTES_GENERALES_POR_VIAJE" in avisos:
        return RespuestaConsultaAtlas(
            estado=ESTADO_NO_INTERPRETABLE,
            texto_respuesta=(
                "Los datos faltantes en general se consultan por viaje, con la guía afectada en el detalle. "
                "Pregunta «qué viajes tienen datos faltantes», o nombra el dato (por ejemplo «guías sin material»)."
            ),
        )

    ambiguos = [a for a in avisos if a.startswith("AMBIGUO:")]
    if ambiguos:
        campo, candidatos_texto = ambiguos[0].split(":", 2)[1:]
        candidatos = tuple(candidatos_texto.split(" | "))
        etiqueta = _NOMBRE_FILTRO_LEGIBLE.get(campo, campo)
        return RespuestaConsultaAtlas(
            estado=ESTADO_AMBIGUA,
            texto_respuesta=(
                f"Encontré más de un/a {etiqueta} que coincide con tu pregunta: "
                f"{', '.join(candidatos)}. ¿Cuál quieres consultar?"
            ),
            opciones_aclaracion=candidatos,
        )

    # Bloque UNIVERSAL V1.1 (Bloque 1/10 del ticket) -- "filtro no
    # resuelto ≠ quitar filtro": la patente mencionada tiene forma válida
    # pero no existe en ninguna patente real de la operación. Es una
    # respuesta DEFINITIVA (nada que B1 pueda reinterpretar mejor -- el
    # token, literalmente, no aparece en ningún viaje) -- nunca se
    # degrada a un conteo sin filtro ni se intenta B1.
    sin_coincidencia_patente = next((a for a in avisos if a.startswith("SIN_COINCIDENCIA_PATENTE:")), None)
    if sin_coincidencia_patente is not None:
        token = sin_coincidencia_patente.split(":", 1)[1]
        return RespuestaConsultaAtlas(
            estado=ESTADO_SIN_RESULTADOS,
            texto_respuesta=f"No encontré viajes asociados a {token}.",
        )

    # Misma regla para una ausencia pedida sobre algo que no es un campo
    # consultable: definitiva, sin B1 (que podría volver a descartarla) y
    # nunca el total de viajes.
    condicion_no_aplicada = next((a for a in avisos if a.startswith("CONDICION_NO_APLICADA:")), None)
    if condicion_no_aplicada is not None:
        from atlas_core.consultas_atlas import CAMPOS_PRESENCIA
        frase = condicion_no_aplicada.split(":", 1)[1].lower()
        campos = sorted({_NOMBRE_FILTRO_LEGIBLE.get(c, c.replace("_", " ")) for c in CAMPOS_PRESENCIA})
        return RespuestaConsultaAtlas(
            estado=ESTADO_NO_INTERPRETABLE,
            texto_respuesta=(
                f"No pude aplicar la condición «{frase}», así que no respondo con el total de viajes. "
                f"Puedo consultar datos faltantes de: {', '.join(campos)}. ¿Cuál de ellos quieres revisar?"
            ),
        )

    # Bloque 6/7 -- "estructuralmente válida" no basta: si el
    # determinístico propuso algo semánticamente incompatible con la
    # pregunta (Bloque 2: KM+COUNT_VIAJES, CHOFERES+COUNT_VIAJES,
    # INCIDENCIAS+dominio VIAJES, PESO+COUNT_VIAJES), se descarta esa
    # propuesta y se cede a B1 en vez de responder con un número que no
    # corresponde -- este es EXACTAMENTE el criterio que antes hacía que
    # B1 nunca interviniera.
    # Bloque UNIVERSAL V1.1 (Bloque 3 del ticket) -- excepción explícita:
    # un `UNIDAD_NO_DISPONIBLE` ya es el propio determinístico
    # reconociendo, a propósito, "pediste piezas, te doy peso con
    # aviso" -- la regla de PESO+unidades-físicas de
    # `validar_compatibilidad_semantica` existe para atrapar ese MISMO
    # patrón cuando lo propone B1 sin darse cuenta; nunca debe rechazar
    # la propia respuesta ya correcta y ya avisada del determinístico.
    unidad_ya_avisada = any(a.startswith("UNIDAD_NO_DISPONIBLE:") for a in avisos)
    motivo_incompatibilidad: str | None = None
    if consulta is not None and not unidad_ya_avisada:
        motivo_incompatibilidad = validar_compatibilidad_semantica(pregunta, consulta)
        if motivo_incompatibilidad is not None:
            _registro.debug(
                "Consulta determinística descartada por incompatibilidad semántica: %s (métrica=%s dominio=%s)",
                motivo_incompatibilidad, consulta.metrica, consulta.dominio,
            )
            consulta = None
        else:
            _registro.debug(
                "Consulta determinística aceptada sin B1: métrica=%s dominio=%s", consulta.metrica, consulta.dominio,
            )

    if consulta is None:
        sin_coincidencia = next((a for a in avisos if a.startswith("SIN_COINCIDENCIA:")), None)
        if proveedor_interpretacion is not None:
            _registro.debug("Escalando a B1 (proveedor=%s)", getattr(proveedor_interpretacion, "nombre", "?"))
            consulta = proveedor_interpretacion.interpretar(pregunta, catalogos)
            if consulta is not None:
                motivo_b1 = validar_compatibilidad_semantica(pregunta, consulta)
                if motivo_b1 is not None:
                    _registro.debug("Consulta de B1 también incompatible: %s", motivo_b1)
                    consulta = None
                else:
                    _registro.debug("Consulta de B1 validada: métrica=%s dominio=%s", consulta.metrica, consulta.dominio)
        if consulta is None:
            if sin_coincidencia is not None:
                nombres = sin_coincidencia.split(":", 1)[1]
                return RespuestaConsultaAtlas(
                    estado=ESTADO_NO_INTERPRETABLE,
                    texto_respuesta=(f"No encontré a «{nombres}» entre los choferes, clientes u obras de la operación actual"
                                     f"{'' if error_observacion else ' ni en las observaciones registradas'}."),
                )
            no_reconocido = next((a for a in avisos if a.startswith("NO_RECONOCIDO:")), None)
            if no_reconocido is not None:
                palabras = no_reconocido.split(":", 1)[1]
                return RespuestaConsultaAtlas(
                    estado=ESTADO_NO_INTERPRETABLE,
                    texto_respuesta=(
                        f"No pude aplicar «{palabras}» como filtro: no coincide con choferes, clientes, obras, "
                        "destinos, fechas ni con las observaciones registradas. No respondo con el total de viajes; "
                        "reformula ese criterio (por ejemplo «viajes con observación que diga …» o el nombre del chofer)."
                    ),
                )
            return RespuestaConsultaAtlas(
                estado=ESTADO_NO_INTERPRETABLE,
                texto_respuesta="No pude interpretar esa pregunta como una consulta operacional de Atlas.",
            )

    try:
        validar_consulta(consulta)
    except ErrorConsultaAtlas as error:
        return RespuestaConsultaAtlas(estado=ESTADO_CONSULTA_INVALIDA, texto_respuesta=str(error))

    if consulta.dominio == DOMINIO_INCIDENCIAS_DOCUMENTALES:
        if ruta_incidencias is None:
            # Bloque B1 V2.1 -- nunca afirmar "0 incidencias" con la
            # misma confianza que un repositorio real y vacío: el
            # llamador ni siquiera indicó dónde está el repositorio
            # (Desktop sin raíz Atlas resuelta, o un proceso
            # desactualizado que todavía no pasa `--incidencias`).
            _registro.debug("Dominio INCIDENCIAS_DOCUMENTALES sin ruta_incidencias -- fuente no disponible")
            return RespuestaConsultaAtlas(
                estado=ESTADO_FUENTE_NO_DISPONIBLE,
                texto_respuesta=(
                    "No pude verificar las incidencias documentales -- no se indicó dónde está el "
                    "repositorio en este entorno. Esto no significa que no existan."
                ),
            )
        incidencias = _cargar_incidencias(ruta_incidencias)
        resultado = ejecutar_consulta_incidencias_documentales(consulta, incidencias)
    elif consulta.dominio == DOMINIO_EVENTOS:
        if raiz_atlas is None:
            # Bloque UNIVERSAL V1 (Bloque 14 del ticket) -- mismo
            # criterio que INCIDENCIAS_DOCUMENTALES: nunca afirmar "0
            # eventos" con la misma confianza que una fuente real y
            # vacía cuando ni siquiera se indicó dónde buscarla.
            _registro.debug("Dominio EVENTOS sin raiz_atlas -- fuente no disponible")
            return RespuestaConsultaAtlas(
                estado=ESTADO_FUENTE_NO_DISPONIBLE,
                texto_respuesta=(
                    "No pude verificar los eventos operacionales -- no se indicó dónde está la "
                    "raíz de datos en este entorno. Esto no significa que no existan."
                ),
            )
        eventos = enriquecer_eventos_operacionales(_cargar_eventos(raiz_atlas, viajes), viajes)
        resultado = ejecutar_consulta_eventos(consulta, eventos)
    elif consulta.dominio == DOMINIO_ASOCIACIONES_PATENTE_CHOFER:
        resultado = ejecutar_consulta_asociaciones_patente_chofer(consulta, viajes)
    else:
        usa_observaciones = any(f in consulta.filtros for f in FILTROS_OBSERVACION)
        if usa_observaciones and filas_observacion is None:
            return RespuestaConsultaAtlas(estado=ESTADO_FUENTE_NO_DISPONIBLE, texto_respuesta=error_observacion)
        # Las observaciones enriquecen cualquier listado: no cambian qué
        # viajes coinciden salvo cuando la pregunta explícitamente las filtra.
        filas_ejecucion = filas_observacion if filas_observacion is not None else viajes
        resumen_comunas = None
        if consulta.filtros.get("ausente", "").strip() == "comuna":
            from dataclasses import replace
            from atlas_core.faltantes_guia import construir_entregas_sin_comuna
            # Primero aplicar los demas filtros, sin exigir comuna ausente al viaje.
            filtros = {k: v for k, v in consulta.filtros.items() if k != "ausente"}
            candidatos_consulta = replace(consulta, filtros=filtros, metrica=METRICA_LISTAR_VIAJES,
                                           agrupacion=None, limite=None, relacion=None)
            candidatos = ejecutar_consulta_atlas(candidatos_consulta, filas_ejecucion).viajes_soporte
            marcados = [{**v, "__indice_comuna_b1": str(i)} for i, v in enumerate(candidatos)]
            detalles = []
            # Se prepara una sola vez el indice territorial y el indice documental.
            # La marca interna permite conservar la identidad incluso sin viaje_id unico.
            for item in construir_entregas_sin_comuna(marcados, todos_los_viajes=viajes, raiz_atlas=raiz_atlas):
                detalles.append(item)
            # El detalle incluye la marca de su fila de origen, no una asociacion inferida.
            por_indice = {}
            for item in detalles:
                por_indice.setdefault(item.pop("__indice_comuna_b1"), []).append(item)
            seleccion = [{**v, "localidad_entrega": ""} for v in marcados if v["__indice_comuna_b1"] in por_indice]
            resultado = ejecutar_consulta_atlas(consulta, seleccion)
            indices = [v["__indice_comuna_b1"] for v in resultado.viajes_soporte]
            originales = {str(i): v for i, v in enumerate(candidatos)}
            soporte = tuple(originales[i] for i in indices)
            valor = soporte if consulta.metrica == METRICA_LISTAR_VIAJES else resultado.resultado
            resultado = replace(resultado, resultado=valor, viajes_soporte=soporte,
                                faltantes=tuple(d for i in indices for d in por_indice[i]))
            resumen_comunas = (sum(d["estado_resolucion"] == "PENDIENTE" for d in detalles),
                               sum(any(d["estado_resolucion"] == "PENDIENTE" for d in grupo)
                                   for grupo in por_indice.values()),
                               sum(any(d["estado_resolucion"] == "SIN_DETALLE" for d in grupo)
                                   for grupo in por_indice.values()))
        else:
            resultado = ejecutar_consulta_atlas(consulta, filas_ejecucion)
        if consulta.filtros.get("ausente") and resumen_comunas is None:
            from dataclasses import replace
            from atlas_core.faltantes_guia import construir_faltantes
            resultado = replace(resultado, faltantes=construir_faltantes(
                [c.strip() for c in consulta.filtros["ausente"].split(",")], resultado.viajes_soporte,
                todos_los_viajes=viajes, raiz_atlas=raiz_atlas))
        elif consulta.filtros.get("ausente_alguno"):
            from dataclasses import replace
            from atlas_core.faltantes_guia import construir_faltantes
            resultado = replace(resultado, faltantes=construir_faltantes(
                [c.strip() for c in consulta.filtros["ausente_alguno"].split(",")], resultado.viajes_soporte,
                todos_los_viajes=viajes, raiz_atlas=raiz_atlas, solo_ausentes=True))
    try:
        validar_consistencia_respuesta(resultado)
    except ErrorConsultaAtlas as error:
        _registro.error("Respuesta descartada por inconsistencia semántica: %s", error)
        return RespuestaConsultaAtlas(estado=ESTADO_CONSULTA_INVALIDA, texto_respuesta=str(error))
    texto = _formatear_respuesta(resultado)
    if consulta.dominio == DOMINIO_VIAJES and 'resumen_comunas' in locals() and resumen_comunas is not None:
        pendientes, afectados, sin_detalle = resumen_comunas
        texto += f" Entregas pendientes: {pendientes}; viajes afectados: {afectados}."
        if sin_detalle:
            texto += f" {sin_detalle} viajes sin detalle de entregas no permiten contar sus entregas."
    busqueda = busqueda_transporte_explicita(pregunta)
    if busqueda and resultado.total_coincidencias > 1:
        # Desktop runs an option as a new query, so every offered option
        # must itself uniquely identify a result and be parseable.
        opciones_lista = []
        for v in resultado.viajes_soporte:
            fecha = str(v.get("fecha") or "").strip()
            patente = str(v.get("patentes_tracto") or "").strip()
            detalle = ""
            if re.fullmatch(r"\d{1,2}-\d{1,2}-\d{4}", fecha):
                detalle += f" fecha {fecha}"
            if re.fullmatch(r"[A-Z]{2,4}\d{2,4}", patente):
                detalle += f" patente {patente}"
            if not detalle:
                continue
            opcion = f"transporte {busqueda.group('numero')}{detalle}"
            interpretada, _ = interpretar_consulta_determinista(opcion, catalogos=catalogos)
            if interpretada and ejecutar_consulta_atlas(interpretada, viajes).total_coincidencias == 1:
                if opcion not in opciones_lista:
                    opciones_lista.append(opcion)
        opciones = tuple(opciones_lista)
        return RespuestaConsultaAtlas(estado=ESTADO_AMBIGUA,
            texto_respuesta="Hay varios viajes con ese transporte. Precisa fecha y patente; si no bastan, identifica el documento en Desktop antes de actuar. No se cambio nada.",
            opciones_aclaracion=opciones, resultado=resultado)
    if busqueda and resultado.total_coincidencias == 1:
        viaje = resultado.viajes_soporte[0]
        from atlas_core.consultas_atlas import _documentos_viaje
        documentos = _documentos_viaje(viaje)
        faltan_folios = any(str(d.get("numero_guia") or "").strip().upper() in
                            {"", "NO ENCONTRADO", "NO DISPONIBLE", "NO DETERMINADO"}
                            for d in documentos)
        if faltan_folios or not str(viaje.get("numeros_guia") or "").strip():
            texto += " Hay un documento sin n\u00famero de gu\u00eda disponible; identifica su original antes de corregirlo."
    # Bloque UNIVERSAL V1.1 (Bloque 3 del ticket) -- "unidad solicitada ≠
    # unidad disponible -> explicar la limitación": la consulta SÍ se
    # ejecuta (peso, la unidad que Atlas realmente tiene) pero la
    # respuesta deja explícito, primero, que no es la unidad pedida --
    # nunca se presenta el peso como si fuera la cantidad de piezas.
    unidad_no_disponible = next((a for a in avisos if a.startswith("UNIDAD_NO_DISPONIBLE:")), None)
    if unidad_no_disponible is not None:
        palabra = unidad_no_disponible.split(":", 1)[1].lower()
        texto = f"No tengo registrada la cantidad de {palabra} por unidad. Sí puedo verificar el peso: {texto}"
    if consulta.filtros.get("ausente_alguno"):
        texto = f"{texto} {_resumen_faltantes_generales(resultado)}"
    if consulta.dominio == DOMINIO_VIAJES and any(f in consulta.filtros for f in FILTROS_OBSERVACION):
        texto = _texto_observaciones(resultado, filas_observacion, diagnostico_observacion)
    estado = ESTADO_SIN_RESULTADOS if resultado.total_coincidencias == 0 else ESTADO_OK
    _registro.debug("Consulta ejecutada: métrica=%s dominio=%s resultado=%r", consulta.metrica, consulta.dominio, resultado.resultado)
    return RespuestaConsultaAtlas(estado=estado, texto_respuesta=texto, resultado=resultado)
