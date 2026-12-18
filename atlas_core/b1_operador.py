"""B1 OPERADOR -- conecta órdenes en lenguaje natural con la capa canónica
de acciones operacionales (`atlas_core.acciones_operacionales`).

    texto -> intención (determinista o modelo) -> validación contra
    `catalogo_acciones()` -> resolución de entidades (sin adivinar) ->
    `previsualizar(origen="B1")` -> preview pendiente de ESTA conversación
    -> "sí" -> `ejecutar(token pendiente, confirmado_por=<humano>)`.

Reglas:
- LECTURA se responde directo, sin confirmación y sin tocar el pendiente.
- OPERACIONAL_REVERSIBLE: preview + una confirmación humana.
- SENSIBLE: se informa que requiere autorización sensible; nunca queda
  pendiente, así que ningún "sí" puede ejecutarla por esta vía.
- DESTRUCTIVA: la capa la rechaza.
- Una confirmación sólo ejecuta el token pendiente de su conversación; sin
  pendiente no se ejecuta nada; expirado u obsoleto -> se muestra el preview
  nuevo, nunca se ejecuta en silencio.
- Una instrucción operacional nueva reemplaza al pendiente anterior.
- Una mención de chofer ambigua o desconocida -> se pregunta, no se adivina.
- Lo que proponga un modelo es DATO: sólo {accion, parametros, menciones},
  acción del catálogo, parámetros del esquema, sin rutas/comandos/código.
- Una investigación deja en ESTA conversación su resultado estructurado (no
  su texto); "corrige la obra/el destino con lo que acabas de identificar"
  sólo lo reutiliza si es de la misma guía, exitoso, no ambiguo y reciente,
  y lo convierte en un preview del mecanismo controlado existente:
  DOCUMENTO_ASIGNAR_OBRA (obra existente) o DECISION_APLICAR/
  REGISTRAR_DIRECCION (revisión de destino pendiente).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Mapping, Protocol

from atlas_core.acciones_operacionales import (
    ACCIONES, DESTRUCTIVA, LECTURA, ORIGEN_B1, SENSIBLE, CapaAccionesOperacionales, _esquema,
)
from atlas_core.almacenamiento_portable import SesionOcupadaError, bloqueo_sesion, escribir_json_atomico
from atlas_core.identidad_canonica import clave_identidad, misma_identidad, nombre_visible

NOMBRE_ESTADO = "b1_operador_conversaciones.json"
ACTOR_B1 = "B1"
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")

# --------------------------------------------------------------- texto


def _plano(texto: str) -> str:
    """Mayúsculas sin tildes, MISMO largo que `texto.upper()` (carácter a
    carácter), para capturar valores del original con los mismos índices."""
    salida = []
    for caracter in str(texto or "").upper():
        base = unicodedata.normalize("NFKD", caracter)
        salida.append(base[0] if base and not unicodedata.combining(base[0]) else caracter)
    return "".join(salida)


def _limpio(texto: str) -> tuple[str, str]:
    original = " ".join(str(texto or "").split()).strip(" .!?¿¡").upper()
    return original, _plano(original)


_CONFIRMAR_FUERTES = {"SI", "CONFIRMA", "CONFIRMO", "CONFIRMADO", "APLICA", "APLICALO", "APLICAR", "DALE",
                      "OK", "OKAY", "HAZLO", "ADELANTE", "PROCEDE", "EJECUTA", "EJECUTALO", "ACUERDO"}
_CONFIRMAR_RELLENO = {"DE", "YA", "POR", "FAVOR", "PORFA", "NOMAS"}
_CANCELAR = {"NO", "CANCELA", "CANCELAR", "CANCELALO", "ANULA", "ANULALO", "OLVIDALO", "DEJALO", "MEJOR", "NADA"}


def _palabras(plano: str) -> list[str]:
    return re.findall(r"[A-Z0-9]+", plano)


def es_confirmacion(texto: str) -> bool:
    palabras = _palabras(_limpio(texto)[1])
    return (bool(palabras) and len(palabras) <= 5 and any(p in _CONFIRMAR_FUERTES for p in palabras)
            and all(p in _CONFIRMAR_FUERTES | _CONFIRMAR_RELLENO for p in palabras)
            and palabras[0] != "NO")


def es_cancelacion(texto: str) -> bool:
    palabras = _palabras(_limpio(texto)[1])
    return bool(palabras) and len(palabras) <= 4 and palabras[0] in _CANCELAR and all(p in _CANCELAR for p in palabras)


# --------------------------------------------------------------- intención


@dataclass
class Intencion:
    accion: str
    parametros: dict[str, object] = field(default_factory=dict)
    menciones: dict[str, str] = field(default_factory=dict)
    tipo_vehiculo_declarado: str = ""
    # Cambio de estado de VARIOS choferes: {"nombres": [...]} o {"grupo": "SIN_VIAJES"}
    # (+ "cantidad" si el humano la dijo). Sólo lo produce el intérprete determinista.
    lote: dict[str, object] = field(default_factory=dict)
    campo_error_equipo: str = ""
    patente_error_equipo: str = ""
    fuente: str = "DETERMINISTA"


_ESTADO_A = re.compile(
    r"^(?:PON|PONER|PONGA|DEJA|DEJAR|DEJE|MARCA|MARCAR|MARQUE)\s+(?:COMO\s+)?(IN)?ACTIV[OA]\s+"
    r"(?:A\s+|AL\s+)?(?:CHOFER\s+|CONDUCTOR\s+)?(?P<chofer>.+)$")
_ESTADO_B = re.compile(
    r"^(?:PON|PONER|DEJA|DEJAR|MARCA|MARCAR)\s+(?:A\s+|AL\s+)?(?:CHOFER\s+|CONDUCTOR\s+)?(?P<chofer>.+?)\s+"
    r"(?:COMO\s+)?(IN)?ACTIV[OA]$")
_ESTADO_C = re.compile(
    r"^(DESACTIVA|INACTIVA|ACTIVA|REACTIVA)(?:R)?\s+(?:A\s+|AL\s+)?(?:CHOFER\s+|CONDUCTOR\s+)?(?P<chofer>.+)$")
# Varios choferes a la vez ("pon inactivos a estos choferes: A, B y C",
# "activa a A y B", "pon los 11 choferes sin viajes como inactivos").
_LOTE_ESTADO_A = re.compile(
    r"^(?:PON|PONER|PONGA|DEJA|DEJAR|DEJE|MARCA|MARCAR|MARQUE)\s+(?:COMO\s+)?(IN)?ACTIV[OA]S?\s+(?:A\s+|AL\s+)?(?P<lista>.+)$")
_LOTE_ESTADO_B = re.compile(
    r"^(?:PON|PONER|DEJA|DEJAR|MARCA|MARCAR)\s+(?:A\s+|AL\s+)?(?P<lista>.+?)\s+(?:COMO\s+)?(IN)?ACTIV[OA]S?$")
_LOTE_ESTADO_C = re.compile(r"^(DESACTIVA|INACTIVA|ACTIVA|REACTIVA)(?:R)?\s+(?:A\s+|AL\s+)?(?P<lista>.+)$")
_LOTE_PREFIJO = re.compile(
    r"^(?:A\s+)?(?:(?:TODOS\s+)?(?:LOS|LAS|ESTOS|ESTAS)\s+)?(?:SIGUIENTES\s+)?(?:(?P<n>\d{1,3})\s+)?"
    r"(?:CHOFERES|CONDUCTORES|CONDUCTORAS)(?:\s+SIGUIENTES)?\s*:?\s*(?P<resto>.*)$")
_LOTE_GRUPO_SIN_VIAJES = re.compile(r"^(?:SIN\s+VIAJES?|QUE\s+NO\s+TIENEN\s+VIAJES?)(?:\s+REGISTRADOS)?$")
_LOTE_SEPARADOR = re.compile(r"\s*[,;]\s*|\s+[YE]\s+")
_TRANSPORTE = re.compile(r"\b(?:REVALIDA|REPROCESA|RELEE|REEXTRAE|VUELVE A LEER)\w*\s+(?:EL\s+)?(?:TRANSPORTE|VIAJE)\s+"
                         r"(?:N[°O]?\s*)?(?P<n>\d{4,15})\b")
_DESTRUCTIVA = re.compile(r"^(?:BORRA|BORRAR|ELIMINA|ELIMINAR|SUPRIME|SUPRIMIR|DESTRUYE)\w*\b(?P<resto>.*)$")
_CAMPOS_DOC = {
    "OBRA": "obra_destino", "CLIENTE": "cliente", "RUT DEL CLIENTE": "rut_cliente", "RUT CLIENTE": "rut_cliente",
    "TRACTO": "patente_tracto",
    "PATENTE": "patente_tracto", "PATENTE DEL TRACTO": "patente_tracto", "RAMPLA": "patente_rampla",
    "PATENTE DE LA RAMPLA": "patente_rampla", "CODIGO CLIENTE": "codigo_cliente",
    # P-028: el equipo de arrastre se nombra de varias formas en operación;
    # todas identifican inequívocamente la rampla (nunca el tracto).
    "CARRO": "patente_rampla", "PATENTE DEL CARRO": "patente_rampla",
    "SEMIRREMOLQUE": "patente_rampla", "SEMI REMOLQUE": "patente_rampla",
    "PATENTE DEL SEMIRREMOLQUE": "patente_rampla", "PATENTE DEL SEMI REMOLQUE": "patente_rampla",
    "CODIGO DE CLIENTE": "codigo_cliente", "COD DESTINATARIO": "cod_destinatario",
}
_DOCUMENTO = re.compile(
    r"^(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR)\s+(?:EL|LA)\s+(?P<campo>"
    + "|".join(sorted(_CAMPOS_DOC, key=len, reverse=True))
    + r")\s+DE\s+LA\s+GUIA\s+(?:N[°O]?\s*)?(?P<guia>\d{3,12})\s+(?:A|POR|AL VALOR)\s+(?P<valor>.+)$")
# P-028: «carro» y «semirremolque» son sinónimos de rampla en la forma
# imperativa («corrige el carro de la guía N a X»). La forma declarativa
# «la patente de la rampla de la guía N es X» NO se interpreta: es ambigua
# con el error documental AZA (patente impresa vs. equipo operacional).
# Lecturas de CATÁLOGO acotadas: las preguntas sobre la operación ("qué
# choferes trabajaron", "estadías pendientes", "qué obras tuvieron más
# viajes") pertenecen a Consultas/Incidencias, nunca a B1 operador.
# Catálogo de CHOFERES (no actividad): registrados / catálogo / activos /
# inactivos / con-sin viajes. "Trabajaron", "hicieron viajes"... sin ninguna
# de estas marcas sigue siendo una consulta sobre viajes (fuera de B1).
_PALABRA_CHOFER = re.compile(r"\b(?:CHOFER(?:ES)?|CONDUCTOR(?:ES)?)\b")
_MARCA_CATALOGO_CHOFERES = re.compile(r"\bREGISTRAD[OA]S?\b|\bCATALOGO\b|\b(?:IN)?ACTIV[OA]S?\b")
_SIN_VIAJES = re.compile(r"\bSIN\s+VIAJES?\b|\bNO\s+(?:TIENEN?|HAN\s+TENIDO|TUVIERON|REGISTRAN)\s+VIAJES?\b")
_CON_VIAJES = re.compile(r"\bCON\s+VIAJES?\b|\b(?:TIENEN?|HAN\s+TENIDO|TUVIERON|REGISTRAN)\s+VIAJES?\b")
_OTRA_ENTIDAD = re.compile(r"\b(?:OBRAS?|CLIENTES?|DESTINOS?|VEHICULOS?|PATENTES?|CAMION(?:ES)?|TRACTOS?|RAMPLAS?|"
                           r"GUIAS?|DECISIONES|REVISIONES|TARJETAS|PLANTAS?)\b")
# Estado de UN chofer concreto ("¿Luis Lara está activo?", "¿está inactivo
# Luis Lara?", "¿cuál es el estado de Luis Lara?"): lectura, nunca una orden.
_ESTADO_ADJ = r"(?:IN)?ACTIV[OA]|(?:DES)?HABILITAD[OA]"
_ESTADO_INDIVIDUAL = (
    re.compile(rf"^(?:EL\s+|LA\s+)?(?:CHOFER\s+|CONDUCTOR(?:A)?\s+)?(?P<chofer>.+?)\s+(?:ESTA|SIGUE|QUEDO)\s+(?:{_ESTADO_ADJ})$"),
    re.compile(rf"^(?:ESTA|SIGUE)\s+(?:{_ESTADO_ADJ})\s+(?:EL\s+|LA\s+)?(?:CHOFER\s+|CONDUCTOR(?:A)?\s+)?(?P<chofer>.+)$"),
    re.compile(r"^CUAL\s+ES\s+EL\s+ESTADO\s+(?:DE\s+|DEL\s+)(?:LA\s+)?(?:CHOFER\s+|CONDUCTOR(?:A)?\s+)?(?P<chofer>.+)$"),
)
# Antigüedad desde la última actividad: "más de N días sin cargar/trabajar/
# viajes" (y "... que no cargan"). N siempre explícito, nunca un valor fijo.
_INACTIVIDAD_CHOFERES = re.compile(
    r"\bMAS\s+DE\s+(?P<n>\d{1,4})\s+DIAS?\s+(?:"
    r"SIN\s+(?:HACER\s+|TENER\s+|REALIZAR\s+|REGISTRAR\s+)?(?:CARGAR|CARGAS?|TRABAJAR|VIAJES?|VIAJAR|ACTIVIDAD|SALIR|MANEJAR)"
    r"|QUE\s+NO\s+(?:CARGAN?|TRABAJAN?|VIAJAN?|SALEN?|MANEJAN?))\b")
# Una "mención" que en realidad es una pregunta general sobre el catálogo.
_MENCION_GENERAL = re.compile(r"\b(?:CHOFERES|CONDUCTORES|CUANTOS|CUANTAS|QUIENES|QUIEN|CUALES|QUE|TODOS|"
                              r"ALGUNO|ALGUN|NINGUNO|NINGUN|HAY)\b")
_VERBO_LECTURA = re.compile(r"^(?:CONSULTA(?:R)?|QUE|CUALES|CUANTOS|LISTA|LISTAR|MUESTRA|MUESTRAME|DAME|VER|HAY|QUIENES)\b")
_LECTURA_DECISIONES = re.compile(r"\b(?:DECISIONES|REVISIONES|TARJETAS|REVISION(?=\s+(?:DE\s+LA\s+|DE\s+)?GUIA))\b(?:.*\bGUIA\s+(?:N[°O]?\s*)?(?P<guia>\d{3,12}))?")
_NO_ES_DECISION = re.compile(r"\b(?:ESTADIAS?|INCIDENCIAS?|DEVOLUCION(?:ES)?|VUELTAS?)\b")
# DESTINO de una guía (mismo camino que Revisión: DESTINO_NO_RESUELTO /
# REGISTRAR_DIRECCION). Frases: "el destino de la guía N es X", "la guía N va
# a X", "corrige/cambia/asigna el destino de la guía N a X". Comuna opcional
# sólo si viene explícita ("..., comuna X").
_GUIA = r"GUIA\s+(?:N[°O]?\s*)?(?P<guia>\d{3,12})"
_DESTINO_GUIA = [
    re.compile(r"^(?:EL\s+|LA\s+)?(?:DESTINO|DIRECCION(?:\s+DE\s+ENTREGA)?)\s+(?:DE\s+LA\s+|DE\s+)?" + _GUIA
               + r"\s*(?:ES|SERA|DEBE\s+SER|DEBERIA\s+SER|CORRESPONDE\s+A|:)\s*(?P<dir>.+)$"),
    re.compile(r"^(?:LA\s+)?" + _GUIA + r"\s+(?:VA|IBA|FUE|SE\s+ENTREGA|SE\s+ENTREGO|SE\s+DESPACHA|SE\s+DESPACHO)\s+"
               r"(?:A|EN|HACIA)\s+(?P<dir>.+)$"),
    re.compile(r"^(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR|ASIGNA|ASIGNAR|REGISTRA|REGISTRAR|PON|PONER)\s+(?:EL\s+|LA\s+)?"
               r"(?:DESTINO|DIRECCION(?:\s+DE\s+ENTREGA)?)\s+(?:DE\s+LA\s+|DE\s+|A\s+LA\s+)?" + _GUIA
               + r"\s*(?:A|POR|COMO|EN|:)\s*(?P<dir>.+)$"),
]
# MISMO VIAJE FÍSICO: afirmación humana explícita de que 2+ guías son un
# solo viaje ("las guías A y B pertenecen al mismo viaje", "son del mismo
# viaje", "junta las guías A y B en un solo viaje"). Nunca una pregunta ni
# una negación.
# PESO de una guía dicho por un humano: "en la guía N el peso correcto es
# 12.450 kg", "el peso de la guía N es 12450", "corrige el peso de la guía N
# a 12.450 kilos", "la guía N pesa 12.450 kg". El valor sólo se acepta en
# kilos enteros (`_peso_kg_declarado`); nunca se infiere, redondea ni convierte.
_PESO = r"(?:EL\s+)?PESO(?:\s+(?:CORRECTO|REAL|VERDADERO))?"
_PESO_ES = r"(?:\s+(?:ES(?:\s+DE)?|SERA|DEBE\s+SER|DEBERIA\s+SER|CORRESPONDE\s+A)\s+|\s*:\s*)"
_PESO_GUIA = [
    re.compile(r"^EN\s+LA\s+" + _GUIA + r"\s*,?\s*" + _PESO + _PESO_ES + r"(?P<peso>.+)$"),
    re.compile(r"^" + _PESO + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA + _PESO_ES + r"(?P<peso>.+)$"),
    re.compile(r"^(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR|FIJA|FIJAR)\s+" + _PESO + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA
               + r"\s+(?:A|POR|EN|AL\s+VALOR)\s+(?P<peso>.+)$"),
    re.compile(r"^(?:LA\s+)?" + _GUIA + r"\s+(?:PESA|TIENE\s+UN\s+PESO(?:\s+(?:CORRECTO|REAL))?\s+DE)\s+(?P<peso>.+)$"),
]
# MATERIAL de una guía. Recuperar = propuesta desde la evidencia original
# (OCR, DOCUMENTO_RECUPERAR_MATERIAL); "el material de la guía N es X" = valor
# humano (DOCUMENTO_CORREGIR_CAMPO, con ledger). Ninguna escribe sin "sí".
_MATERIAL = r"(?:EL\s+)?MATERIAL(?:\s+(?:CORRECTO|REAL|VERDADERO))?"
_MATERIAL_RECUPERAR = re.compile(
    r"^(?:RECUPERA|RECUPERAR|PROPON|PROPONER|PROPONME|LEE|LEER|OBTEN|OBTENER)\s+" + _MATERIAL
    + r"\s+(?:DE\s+LA\s+|DE\s+|EN\s+LA\s+)" + _GUIA + r"$")
# Como _PESO_ES, pero admite una coma opcional tras el verbo ("es, ROLLO …",
# caso real 484418). Exige espacio o coma: "ES" nunca se separa de la
# palabra siguiente ("ESTRIBO") y la descripción no puede quedar vacía.
_MATERIAL_ES = (r"(?:\s+(?:ES(?:\s+DE)?|SERA|DEBE\s+SER|DEBERIA\s+SER|CORRESPONDE\s+A)(?:\s*,\s*|\s+)"
                r"|\s*:\s*)")
_MATERIAL_GUIA = [
    re.compile(r"^" + _MATERIAL + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA + _MATERIAL_ES + r"(?P<material>[^\s,].*)$"),
    re.compile(r"^(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR|FIJA|FIJAR)\s+" + _MATERIAL + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA
               + r"\s+(?:A|POR|EN|AL\s+VALOR)\s+(?P<material>.+)$"),
]
# Caso real 484838: «…, corrígelo» quedó guardado como parte del material. Las
# colas de cortesía, de orden o de reserva («no cambies nada más») no son
# material y se descartan; nunca confirman nada (el «sí» sigue siendo aparte).
_COLA_MATERIAL = re.compile(
    r"(?:\s*[,;.:]\s*|\s+)(?:"
    r"POR\s+FAVOR|PORFA|GRACIAS|"
    r"(?:Y\s+)?(?:CORRIGELO|CORRIJELO|CORRIJALO|CAMBIALO|CAMBIELO|ARREGLALO|ACTUALIZALO|FIJALO|HAZLO|"
    r"CONFIRMALO|APLICALO|REGISTRALO|GUARDALO)|"
    r"(?:Y\s+)?(?:NO\s+(?:MODIFIQUES|CAMBIES|TOQUES|ALTERES)|SIN\s+(?:MODIFICAR|CAMBIAR|TOCAR|ALTERAR))(?:\s+[A-Z]+)*"
    r")\s*[.!]*$")
# Una sola instrucción por dato: si tras el material aparece otro campo de la
# guía («y el peso es 30000») o se nombra otra guía, no se adivina qué es material.
_OTRO_DATO_EN_MATERIAL = re.compile(
    r"(?:^|[\s,;.])(?:Y\s+)?(?:EL|LA|LOS|LAS|SU)\s+(?:PESO|FECHA|CHOFER|CONDUCTOR|PATENTE|RAMPLA|TRACTO|DESTINO|"
    r"DIRECCION|CLIENTE|RUT|OBRA|TRANSPORTE|FOLIO|NUMERO|HORA|GUIA)S?\b|\bGUIAS?\s+(?:N[°O]?\s*)?\d")
_MATERIAL_VARIAS_GUIAS = re.compile(
    r"\bMATERIAL(?:ES)?\b.*\bGUIAS\b|\bGUIAS\b.*\bMATERIAL(?:ES)?\b"
    r"|\bMATERIAL\b.*\bGUIA\s+(?:N[°O]?\s*)?\d{3,12}\s*(?:,|\bY\b|\bE\b)\s*(?:(?:LA\s+)?GUIA\s+)?(?:N[°O]?\s*)?\d{3,12}\b")


def _intencion_material_guia(texto: str, original: str, plano: str) -> Intencion | None:
    """«El material de la guía N es X» / «Corrige el material de la guía N a X»:
    valor humano para DOCUMENTO_CORREGIR_CAMPO (campo `descripcion_material`).
    Rechaza con explicación lo que no es exactamente una guía y un material."""
    from atlas_core.campos_documentales import _material_documental_valido
    if _VERBO_LECTURA.match(plano) or not re.search(r"\bMATERIAL(?:ES)?\b", plano):
        return None
    if _MATERIAL_VARIAS_GUIAS.search(plano):
        raise ErrorContratoInterpretacion(
            "La instrucción de material nombra más de una guía. Corrige el material de una guía por instrucción, "
            "por ejemplo «El material de la guía 482816 es barras». No se corrigió nada.")
    for patron in _MATERIAL_GUIA:
        m = patron.match(plano)
        if not m:
            continue
        inicio, fin = m.span("material")
        while (cola := _COLA_MATERIAL.search(plano[inicio:fin])) is not None and cola.start() > 0:
            fin = inicio + cola.start()
        if _OTRO_DATO_EN_MATERIAL.search(plano[inicio:fin]):
            raise ErrorContratoInterpretacion(
                f"La instrucción mezcla el material de la guía {m.group('guia')} con otro dato. Corrige un dato por "
                f"instrucción, por ejemplo «El material de la guía {m.group('guia')} es barras». No se corrigió nada.")
        material = " ".join(original[inicio:fin].split()).strip(" .,:;!").upper()
        if not _material_documental_valido(material):
            raise ErrorContratoInterpretacion(
                f"«{material or texto.strip()}» no es un material válido para la guía {m.group('guia')}: indica la "
                "descripción del material con palabras, por ejemplo «barras» o «rollo 8mm». "
                "Una respuesta como «sí» nunca se guarda como material. No se corrigió nada.")
        return Intencion("DOCUMENTO_CORREGIR_CAMPO", {
            "numero_guia": m.group("guia"), "campo": "descripcion_material", "valor": material,
            "referencia": " ".join(str(texto).split())[:500]})
    return None
# FOLIO de una guía existente mal leído (caso real 8484553 -> 484553): "corrige
# el número de guía X a Y", "la guía X tiene como número correcto Y". Sólo
# admite al final una reserva que pide no tocar nada más ("no modifiques
# ningún otro dato del viaje"), sin números: cualquier otra cola no se
# interpreta. La acción decide si el cambio es compatible (folio ausente,
# dígito omitido o "Nº" leído como 8/9) y nada se escribe sin "sí".
_FOLIO_NUEVO = r"(?:EL\s+)?(?:N[°O]?\s*)?(?P<folio>\d{6})"
_GUIA_ACTUAL = r"(?:N[°O]?\s*)?(?P<guia>\d{5,9})"
_SIN_OTROS_CAMBIOS = (r"(?:\s*[,;.]\s*|\s+)(?:Y\s+)?(?:NO\s+(?:MODIFIQUES|CAMBIES|TOQUES|ALTERES)|"
                      r"SIN\s+(?:MODIFICAR|CAMBIAR|TOCAR|ALTERAR))(?:\s+[A-Z]+)*")
_FOLIO_GUIA_CORREGIR = [
    re.compile(r"^(?:CORRIGE|CORREGIR)\s+(?:EL\s+)?(?:NUMERO\s+DE\s+(?:LA\s+)?GUIA|FOLIO\s+DE\s+(?:LA\s+)?GUIA)\s+"
               + _GUIA_ACTUAL + r"\s+(?:A|POR)\s+" + _FOLIO_NUEVO + r"(?:" + _SIN_OTROS_CAMBIOS + r")?$"),
    re.compile(r"^LA\s+GUIA\s+" + _GUIA_ACTUAL + r"\s+TIENE\s+COMO\s+(?:NUMERO|FOLIO)\s+CORRECTO\s+"
               + _FOLIO_NUEVO + r"(?:" + _SIN_OTROS_CAMBIOS + r")?$"),
]
# FECHA DE EMISIÓN de una guía dicha por un humano: "la fecha de emisión de
# la guía N es 19-10-2026", "corrige la fecha de la guía N al 19 de octubre de
# 2026", "la guía N fue emitida el 19/10/2026". Mismo canal que peso y
# material (DOCUMENTO_CORREGIR_CAMPO, campo `fecha`, DD-MM-AAAA); la fecha
# sólo se normaliza si es inequívoca (`_fecha_emision_declarada`).
_FECHA = r"(?:LA\s+)?FECHA(?:\s+DE\s+EMISION)?(?:\s+(?:CORRECTA|REAL|VERDADERA))?"
_FECHA_ES = r"(?:\s+(?:ES(?:\s+(?:EL|DEL))?|SERA|DEBE\s+SER|DEBERIA\s+SER|CORRESPONDE\s+(?:A|AL))\s+|\s*:\s*)"
_FECHA_GUIA = [
    re.compile(r"^" + _FECHA + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA + _FECHA_ES + r"(?P<fecha>.+)$"),
    re.compile(r"^EN\s+LA\s+" + _GUIA + r"\s*,?\s*" + _FECHA + _FECHA_ES + r"(?P<fecha>.+)$"),
    re.compile(r"^(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR|FIJA|FIJAR)\s+" + _FECHA + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA
               + r"\s+(?:A|AL|POR|EN|COMO)\s+(?:EL\s+|LA\s+FECHA\s+)?(?P<fecha>.+)$"),
    re.compile(r"^(?:LA\s+)?" + _GUIA + r"\s+(?:FUE\s+EMITIDA|SE\s+EMITIO|ES\s+DE\s+FECHA|TIENE\s+FECHA(?:\s+DE\s+EMISION)?)"
               r"\s+(?:EL\s+|DEL?\s+|:\s*)?(?P<fecha>.+)$"),
]
# Una frase de fecha que nombra varias guías nunca se reduce a una sola.
_FECHA_VARIAS_GUIAS = re.compile(
    r"\b(?:FECHAS?(?:\s+DE\s+EMISION)?|EMITIDAS?|EMITIO|EMITIERON)\b.*\bGUIAS?\b|\bGUIAS?\b.*\b(?:FECHAS?|EMITIDAS?|EMITIERON)\b")
_MESES = {"ENERO": 1, "FEBRERO": 2, "MARZO": 3, "ABRIL": 4, "MAYO": 5, "JUNIO": 6, "JULIO": 7, "AGOSTO": 8,
          "SEPTIEMBRE": 9, "SETIEMBRE": 9, "OCTUBRE": 10, "NOVIEMBRE": 11, "DICIEMBRE": 12}
_NOMBRE_MES = {n: m for m, n in _MESES.items() if m != "SETIEMBRE"}
_FECHA_DMY = re.compile(r"^(?P<d>\d{1,2})(?P<s>[-/.])(?P<m>\d{1,2})(?P=s)(?P<a>\d{4})$")
_FECHA_ISO = re.compile(r"^(?P<a>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})$")
_FECHA_TEXTO = re.compile(r"^(?P<d>\d{1,2})\s+(?:DE\s+)?(?P<mes>[A-Z]+)\s+(?:DE(?:L)?\s+)?(?P<a>\d{4})$")
_FECHA_SIN_ANIO = re.compile(r"^\d{1,2}(?:[-/.]\d{1,2}(?:[-/.]\d{1,2})?|\s+(?:DE\s+)?[A-Z]+)$")


def _fecha_emision_declarada(original: str, *, hoy: date | None = None) -> str:
    """Fecha inequívoca -> DD-MM-AAAA (formato del canal). Numérica se lee
    día-mes-año (convención de las guías y del dataset); también ISO
    AAAA-MM-DD y «19 de octubre de 2026». Sin año, con año de dos cifras,
    relativa («ayer») o con más de una fecha: ambigua. Fecha imposible o
    posterior a hoy: inválida. Nunca se completa ni se adivina."""
    texto = " ".join(_plano(original).split()).strip(" .,;")
    texto = re.sub(r"^(?:EL\s+)?(?:DIA\s+)?(?:(?:LUNES|MARTES|MIERCOLES|JUEVES|VIERNES|SABADO|DOMINGO),?\s+)?", "", texto)
    ejemplo = "Indícala con día, mes y año, por ejemplo «19-10-2026» o «19 de octubre de 2026». No se corrigió nada."
    m = _FECHA_DMY.match(texto) or _FECHA_ISO.match(texto) or _FECHA_TEXTO.match(texto)
    if m is None:
        if _FECHA_SIN_ANIO.match(texto) or re.fullmatch(r"\d{1,2}[-/.]\d{1,2}[-/.]\d{2}", texto):
            raise ErrorContratoInterpretacion(f"La fecha «{original.strip()}» es ambigua: falta el año completo. {ejemplo}")
        raise ErrorContratoInterpretacion(f"No entendí la fecha «{original.strip()}» como una sola fecha exacta. {ejemplo}")
    if "mes" in m.groupdict():
        mes = _MESES.get(m.group("mes"))
        if mes is None:
            raise ErrorContratoInterpretacion(f"No reconozco el mes de «{original.strip()}». {ejemplo}")
    else:
        mes = int(m.group("m"))
    try:
        fecha = date(int(m.group("a")), mes, int(m.group("d")))
    except ValueError:
        raise ErrorContratoInterpretacion(f"La fecha «{original.strip()}» no existe en el calendario. {ejemplo}") from None
    from atlas_core.campos_documentales import _fecha_emision_valida
    normalizada = fecha.strftime("%d-%m-%Y")
    if not _fecha_emision_valida(normalizada):
        raise ErrorContratoInterpretacion(f"La fecha «{original.strip()}» está fuera del rango admitido. {ejemplo}")
    if fecha > (hoy or date.today()):
        raise ErrorContratoInterpretacion(
            f"La fecha «{original.strip()}» es posterior a hoy: una guía no puede emitirse en el futuro. No se corrigió nada.")
    return normalizada


def _fecha_emision_legible(valor: object) -> str:
    texto = str(valor or "").strip()
    try:
        fecha = datetime.strptime(texto, "%d-%m-%Y").date()
    except ValueError:
        return f"«{texto}»" if texto else "sin fecha"
    return f"{texto} ({fecha.day} de {_NOMBRE_MES[fecha.month].lower()} de {fecha.year})"


# Miles sólo con punto en grupos de 3 ("12.450"); coma, decimales u otra
# unidad (toneladas) son ambiguos y se rechazan.
_PESO_KG = re.compile(r"^(?P<n>[1-9]\d{0,2}(?:\.\d{3})+|[1-9]\d*)\s*(?:KG|KGS|KILOS?|KILOGRAMOS?)?$")


def _peso_kg_declarado(original: str) -> str:
    from atlas_core.campos_documentales import _peso_documental_valido
    m = _PESO_KG.match(_plano(original).strip())
    kilos = m.group("n").replace(".", "") if m else ""
    if not kilos or not _peso_documental_valido(kilos):
        raise ErrorContratoInterpretacion(
            f"No entendí el peso «{original}». Indícalo en kilos enteros, por ejemplo «12.450 kg». "
            "No se corrigió nada.")
    return kilos


# B1 EN TARJETAS DE REVISIÓN -- Desktop antepone "@revision:<decision_id>" a
# lo que el operador escribe en una tarjeta. El Motor lee esa tarjeta VIGENTE
# de la bandeja (nunca confía en datos enviados por Desktop) y reescribe la
# instrucción a la frase canónica que B1 ya interpreta: ningún tipo de
# corrección nuevo, mismas acciones, preview, confirmación y auditoría.
_REVISION = re.compile(r"^@revision:(?P<id>[A-Za-z0-9_.:-]{1,128})(?:\s+(?P<texto>.*))?$", re.S)
_PATENTE_SUELTA = re.compile(r"^[A-Z]{2,4}\d{2,4}$")
# campo de la tarjeta -> (cómo lo nombra el operador, frase canónica de B1,
# valor que se acepta escrito solo, cómo se nombra en los mensajes, ejemplo)
_REVISION_CAMPOS = {
    "fecha": (r"FECHA(?:\s+DE\s+EMISION)?", "La fecha de emision de la guia {guia} es {valor}",
              re.compile(r"^\d{1,2}[-/.]\d{1,2}[-/.]\d{4}$"), "la fecha de emision", "la fecha es 24-11-2026"),
    # Un número suelto va siempre al validador de peso, que explica el formato.
    "peso_kg": (r"PESO", "En la guía {guia} el peso correcto es {valor}", re.compile(r"^-?\d"),
                "el peso", "el peso correcto es 12.450 kg"),
    "patente_tracto": (r"PATENTE(?:\s+DEL\s+TRACTO)?|TRACTO", "Corrige el tracto de la guía {guia} a {valor}",
                       _PATENTE_SUELTA, "la patente del tracto", "la patente correcta es AB1234"),
    "patente_rampla": (r"PATENTE(?:\s+DE(?:\s+LA|L)\s+(?:RAMPLA|CARRO|SEMI\s?RREMOLQUE))?|RAMPLA|CARRO|SEMI\s?RREMOLQUE",
                       "Corrige la rampla de la guía {guia} a {valor}",
                       _PATENTE_SUELTA, "la patente de la rampla", "la patente correcta es JC4173"),
    "cliente": (r"CLIENTE", "Corrige el cliente de la guía {guia} a {valor}", None,
                "el cliente", "el cliente es CONSTRUCTORA EJEMPLO SPA"),
    "obra_destino": (r"OBRA", "La obra de la guía {guia} es {valor}", None, "la obra", "la obra es EDIFICIO CENTRAL"),
    "despachar_a_crudo": (r"DESTINO|DIRECCION(?:\s+DE\s+ENTREGA)?", "El destino de la guía {guia} es {valor}", None,
                          "el destino", "el destino es AV. EJEMPLO 123, COMUNA DE MAIPU"),
    # Nombre o RUT escrito solo; siempre se resuelve contra el catálogo activo.
    "chofer": (r"CHOFER|CONDUCTOR(?:A)?", "El chofer de la guía {guia} es {valor}",
               re.compile(r"^(?:[A-Z][A-Z.' -]{2,}|[0-9.]{1,12}-?[0-9K])$"), "el chofer", "el chofer es JUAN PEREZ"),
}
_REVISION_CAMPOS["rut_chofer"] = (r"RUT(?:\s+DEL\s+CHOFER)?|CHOFER|CONDUCTOR(?:A)?", *_REVISION_CAMPOS["chofer"][1:])
# Tarjetas de relación obra-destino (DESTINO_SIN_CONFIRMAR): mismo destino operacional.
_REVISION_CAMPOS["destino_entrega"] = _REVISION_CAMPOS["despachar_a_crudo"]
# Tarjeta ORIGEN_NO_CONFIRMADO: la planta se elige entre las confirmadas del catálogo.
_REVISION_CAMPOS["planta_origen"] = (
    r"PLANTA(?:\s+DE\s+ORIGEN)?|ORIGEN", "La planta de origen de la guía {guia} es {valor}", None,
    "la planta de origen", "la planta es AZA COLINA")
# P-028: una tarjeta revisa un DOCUMENTO; toda corrección que B1 ya sabe
# hacer sobre ese documento se admite desde la tarjeta, nombre el dato que
# nombre (no sólo el campo que originó la tarjeta).
_REVISION_CAMPOS["numero_transporte"] = (
    # P-028 (493929): el número suelto se admite con o sin ceros iniciales
    # y con separadores; su validez la decide atlas_core.numero_transporte.
    r"(?:NUMERO\s+DE\s+)?TRANSPORTE", "El transporte de la guía {guia} es {valor}",
    re.compile(r"^\d[\d .\-]{4,}\d$"),
    "el número de transporte", "el transporte es 377119 (o 0000377119)")
_REVISION_CAMPOS["descripcion_material"] = (
    r"MATERIAL", "El material de la guía {guia} es {valor}", None,
    "el material", "el material es B HORMIGON 12MM 12M A630-420H")
# Dato nombrado al inicio de lo escrito -> campo (orden: lo más específico primero).
_REVISION_DATO_NOMBRADO = (
    (re.compile(r"^(?:LA\s+)?(?:PLANTA(?:\s+DE\s+ORIGEN)?|ORIGEN)\b"), "planta_origen"),
    (re.compile(r"^(?:EL\s+)?(?:NUMERO\s+DE\s+)?TRANSPORTE\b"), "numero_transporte"),
    (re.compile(r"^(?:EL\s+)?MATERIAL\b"), "descripcion_material"),
    (re.compile(r"^(?:LA\s+)?FECHA\b"), "fecha"),
    (re.compile(r"^(?:EL\s+)?PESO\b"), "peso_kg"),
    (re.compile(r"^(?:LA\s+|EL\s+)?(?:PATENTE\s+DEL?\s+)?TRACTO\b"), "patente_tracto"),
    (re.compile(r"^(?:LA\s+|EL\s+)?(?:PATENTE\s+DE(?:L|\s+LA)\s+)?(?:RAMPLA|CARRO|SEMI\s?RREMOLQUE)\b"), "patente_rampla"),
    (re.compile(r"^(?:EL\s+)?CLIENTE\b"), "cliente"),
    (re.compile(r"^(?:EL\s+)?(?:RUT\s+DEL\s+)?(?:CHOFER|CONDUCTOR(?:A)?)\b"), "chofer"),
)
_REVISION_CAMPOS_CHOFER = {"chofer", "rut_chofer"}
_REVISION_NO_SOPORTADO: dict[str, str] = {}
_REVISION_TIPOS_DESTINO = {"DESTINO_NO_RESUELTO"}
# Únicas acciones de B1 que una tarjeta puede usar (correcciones ya existentes).
# P-028: acciones de B1 sobre UN documento (identificado por su guía) que una
# tarjeta de ese documento admite tal cual (misma vista previa y confirmación).
_REVISION_ACCIONES_DOCUMENTO = {"DOCUMENTO_UBICAR_DESTINO", 
    "DOCUMENTO_CORREGIR_PLANTA_ORIGEN", "DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER", "DOCUMENTO_RECUPERAR_MATERIAL",
    "DOCUMENTO_RECALCULAR_RUTA", "DOCUMENTO_NORMALIZAR_COMUNA_DESTINO", "DOCUMENTO_UBICAR_DESTINO",
    "DOCUMENTO_CONFIRMAR_ERROR_DOCUMENTAL_AZA",
}
_REVISION_ACCIONES = {"DOCUMENTO_CORREGIR_CAMPO", "DOCUMENTO_ASIGNAR_OBRA", "DECISION_APLICAR",
                      "DOCUMENTO_CORREGIR_CHOFER_OPERACIONAL", "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL",
                      *_REVISION_ACCIONES_DOCUMENTO}


_ENLACE_CORRECCION = r"(?:\s+(?:ES|A|POR|DEBE\s+SER)\s+|\s*:\s*|\s+)"
_VERBO_CORRECCION = r"(?:(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR|FIJA|FIJAR|PON|PONER)\s+)?"
_DATO_OBRA = r"(?:LA\s+)?OBRA(?:\s+CORRECTA)?"
_DATO_DIRECCION = r"(?:(?:EL|LA)\s+)?(?:DESTINO|DIRECCION(?:\s+DE\s+ENTREGA)?)(?:\s+CORRECT[OA])?"
_OBRA_Y_DIRECCION = re.compile(
    rf"^{_VERBO_CORRECCION}{_DATO_OBRA}{_ENLACE_CORRECCION}(?P<obra>.+?)\s*[,;]?\s+Y\s+{_DATO_DIRECCION}{_ENLACE_CORRECCION}(?P<dir>.+)$")
_DIRECCION_Y_OBRA = re.compile(
    rf"^{_VERBO_CORRECCION}{_DATO_DIRECCION}{_ENLACE_CORRECCION}(?P<dir>.+?)\s*[;]?\s+Y\s+{_DATO_OBRA}{_ENLACE_CORRECCION}(?P<obra>.+)$")
_RESERVA_FINAL = re.compile(r"\s*[,;.]?\s+(?:CONSERVANDO|MANTENIENDO|SIN\s+CAMBIAR)\b.*$")
_GUIA_Y_TRANSPORTE = re.compile(
    r"^(?:(?:CORRIGE|CORREGIR)\s+)?(?:EN\s+)?(?:LA\s+)?GUIA\s+(?:N[°O]?\s*)?(?P<guia>\d{3,12})\s*,?\s*(?:DEL?\s+)?"
    r"TRANSPORTE\s+(?P<transporte>\d{3,})\s*[:,;-]?\s*(?P<resto>.+)$")
_MATERIAL_SUELTO = re.compile(rf"^(?:EL\s+)?MATERIAL(?:\s+CORRECTO)?{_ENLACE_CORRECCION}(?P<valor>.+)$")
# Sólo la obra («la obra es X»): sin esto la frase caía al intérprete general,
# que leía «… LA OBRA es CONSTRUCTORA …» como chofer ↔ patente.
_OBRA_SUELTA = re.compile(rf"^{_VERBO_CORRECCION}{_DATO_OBRA}{_ENLACE_CORRECCION}(?P<valor>.+)$")
# Sólo la dirección («la dirección de destino es X»): mismo caso que la obra.
_DIRECCION_SUELTA = re.compile(
    rf"^{_VERBO_CORRECCION}(?:(?:EL|LA)\s+)?(?:DESTINO|DIRECCION(?:\s+DE\s+(?:ENTREGA|DESTINO))?)(?:\s+CORRECT[OA])?"
    rf"{_ENLACE_CORRECCION}(?P<valor>.+)$")


def _obra_suelta(resto: str, patron: re.Pattern = _OBRA_SUELTA) -> str:
    """Obra (o dirección) pedida sola tras «Guía N, transporte T:», o "" si no es eso."""
    if separar_obra_y_direccion(resto) is not None:
        return ""
    plano = _plano(resto)
    m = patron.match(plano)
    if m is None:
        return ""
    fin = _RESERVA_FINAL.search(plano)
    return resto[m.start("valor"):min(m.end("valor"), fin.start() if fin else len(plano))].strip(" ,;.")


def separar_obra_y_direccion(texto: str) -> tuple[str, str] | None:
    """(frase de obra, frase de dirección) si una sola orden pide ambas."""
    original, plano = _limpio(texto)
    m = _OBRA_Y_DIRECCION.match(plano) or _DIRECCION_Y_OBRA.match(plano)
    if m is None:
        return None
    fin = _RESERVA_FINAL.search(plano)
    corte = fin.start() if fin else len(plano)
    def tramo(nombre: str) -> str:
        return original[m.start(nombre):min(m.end(nombre), corte)].strip(" ,;.")
    obra, direccion = tramo("obra"), tramo("dir")
    return (f"la obra es {obra}", f"la dirección es {direccion}") if obra and direccion else None


# Folio de un documento sin folio leído, identificado por su transporte:
# «el documento del transporte T corresponde a la guía F», «el folio del
# transporte T es F», «transporte T: el folio correcto es F».
_TRANSPORTE_FOLIO = r"TRANSPORTE\s+(?:N[°O]?\s*)?(?P<transporte>\d{3,})"
_FOLIO_PROPUESTO = r"(?:LA\s+)?(?:GUIA\s+|FOLIO\s+)?(?:N[°O]?\s*)?(?P<folio>\d{6})\s*\.?$"
_DATO_FOLIO = r"(?:EL\s+|LA\s+)?(?:FOLIO|NUMERO\s+DE\s+(?:LA\s+)?GUIA|GUIA)(?:\s+CORRECT[OA])?"
_FOLIO_POR_TRANSPORTE = [
    re.compile(rf"^(?:EL\s+)?DOCUMENTO\s+DEL?\s+{_TRANSPORTE_FOLIO}\s+(?:CORRESPONDE\s+A|ES|PERTENECE\s+A)\s+{_FOLIO_PROPUESTO}"),
    re.compile(rf"^{_DATO_FOLIO}\s+DEL?\s+(?:DOCUMENTO\s+DEL?\s+)?{_TRANSPORTE_FOLIO}\s*(?:ES|CORRESPONDE\s+A|:)\s*{_FOLIO_PROPUESTO}"),
    re.compile(rf"^(?:EN\s+)?(?:EL\s+)?{_TRANSPORTE_FOLIO}\s*[:,;-]?\s*{_DATO_FOLIO}\s*(?:ES|CORRESPONDE\s+A|:)\s*{_FOLIO_PROPUESTO}"),
    re.compile(rf"^(?:CORRIGE|CORREGIR|REGISTRA|REGISTRAR|ASIGNA|ASIGNAR)\s+{_DATO_FOLIO}\s+DEL?\s+(?:DOCUMENTO\s+DEL?\s+)?"
               rf"{_TRANSPORTE_FOLIO}\s*(?:A|COMO|:|EN)\s*{_FOLIO_PROPUESTO}"),
]


def folio_por_transporte(texto: str) -> tuple[str, str] | None:
    """(transporte, folio) si la frase registra el folio del documento de un transporte."""
    plano = _limpio(texto)[1]
    for patron in _FOLIO_POR_TRANSPORTE:
        m = patron.match(plano)
        if m:
            return m.group("transporte"), m.group("folio")
    return None


def es_correccion_por_guia_y_transporte(texto: str) -> bool:
    """«Guía N, transporte T: …» con obra y dirección o material."""
    if folio_por_transporte(texto) is not None:
        return True
    original, plano = _limpio(texto)
    m = _GUIA_Y_TRANSPORTE.match(plano)
    if m is None:
        return False
    resto = original[m.start("resto"):m.end("resto")].strip()
    return (separar_obra_y_direccion(resto) is not None or _MATERIAL_SUELTO.match(_plano(resto)) is not None
            or bool(_obra_suelta(resto)) or bool(_obra_suelta(resto, _DIRECCION_SUELTA)))


# Qué falta en cada revisión, en palabras de operación (mismo sentido que el
# texto de la tarjeta en Desktop). Sólo describe; nunca decide ni corrige.
_FALTA_POR_MOTIVO = {
    "MULTIPLES_UBICACIONES_DISPERSAS": "la dirección leída coincide con varios lugares dispersos; falta la dirección exacta (calle, número y comuna).",
    "DESTINO_SIN_DATO": "la guía no trae dirección de entrega; falta la dirección real (calle, número y comuna).",
    "DESTINO_DOCUMENTAL_AUSENTE": "no se leyó el destino (DESPACHAR A); falta la dirección y la comuna.",
    "GEOCODIFICACION_CONTRADICE_COMUNA_DOCUMENTAL": "la dirección se ubica en una comuna distinta a la del documento; falta la dirección y comuna correctas.",
    "GEOCODIFICACION_DEMASIADO_GENERICA": "la dirección sólo se ubicó de forma genérica; falta una dirección más precisa.",
    "GEOCODIFICACION_DIRECCION_NO_ENCONTRADA": "ningún proveedor ubicó la dirección; falta una dirección reconocible o una referencia vial.",
    "DESTINO_REVISAR": "no se pudo calcular la ruta con el destino actual; falta una dirección correcta.",
    "DESTINO_CONTRADICE_CATALOGO_CONFIRMADO": "la dirección difiere de la ya confirmada para la obra; falta indicar cuál es la correcta.",
    "CORRECCION_MANUAL_LOGISTICA": "falta la dirección correcta del destino.",
    "PESO_NO_DISPONIBLE": "no se leyó el peso; falta el peso en kilos.",
    "TRANSPORTE_INCOMPLETO": "el transporte guardado está incompleto o no es válido; falta el número de transporte del original (por ejemplo 377119).",
    "FECHA_ALEJADA_RECEPCION": "la fecha leída está muy alejada de la recepción; falta confirmar o corregir la fecha de emisión.",
    "FECHA_NO_LEIDA": "no se pudo leer la fecha de emisión; falta la fecha (día-mes-año) de la guía original.",
    "DOCUMENTO_NO_PROCESADO": "Atlas no pudo leer este documento; falta el folio de la guía original (o sus datos si ya lo tiene).",
    "GUIA_AUSENTE": "no se leyó el folio; falta el número de guía del original.",
    "CLIENTE_AUSENTE": "la guía no trae cliente legible; falta la razón social.",
    "OBRA_SIN_RELACION_CONFIRMADA_UNICA": "la obra se conoce, pero falta confirmar este destino.",
}


def explicar_revision(decision: Mapping[str, object]) -> str:
    """Qué problema tiene una tarjeta y qué dato falta, en una frase."""
    contexto = decision.get("contexto") if isinstance(decision.get("contexto"), Mapping) else {}
    guia = _guia_revision(decision) or "sin folio"
    if decision.get("tipo") == "DESTINO_NO_RESUELTO" and contexto.get("falta") == "UBICACION_RUTEABLE":
        return f"Guía {guia}: el destino está confirmado, pero falta una ubicación precisa para calcular la ruta."
    for motivo in decision.get("motivos") or []:
        if motivo in _FALTA_POR_MOTIVO:
            return f"Guía {guia}: {_FALTA_POR_MOTIVO[motivo]}"
    campo = str(decision.get("campo") or "el dato").replace("_", " ")
    return f"Guía {guia}: revisión {str(decision.get('tipo') or '').replace('_', ' ').lower()} sobre {campo}."


def resumen_revision(decision: Mapping[str, object]) -> dict:
    return {"decision_id": decision.get("decision_id"), "tipo": decision.get("tipo"), "campo": decision.get("campo"),
            "numero_guia": _guia_revision(decision), "valor_documental": decision.get("valor_documental"),
            "motivos": list(decision.get("motivos") or []), "explicacion": explicar_revision(decision)}


def explicar_ruta_pendiente(ruta: Mapping[str, object], destino: Mapping[str, object] | None = None) -> str:
    """Por qué la ruta de un destino confirmado no se calculó y qué hacer
    (P0 10/12: 493358/493364 quedaron sin km y sin explicación)."""
    motivo = str((ruta or {}).get("motivo") or "")
    base = motivo.split("(", 1)[0]
    comuna = str((destino or {}).get("comuna") or "").strip()
    if base == "GEOCODIFICACION_CONTRADICE_COMUNA_CONFIRMADA":
        donde = str((ruta or {}).get("comuna_resuelta") or "otra comuna")
        return (f"la dirección se ubicó en {donde}{f' y no en {comuna}' if comuna else ''}; revisa que no incluya "
                "el nombre de otra comuna (por ejemplo «SANTIAGO») o indica una referencia vial.")
    if base == "MULTIPLES_UBICACIONES_DISPERSAS":
        return ("la dirección coincide con varios lugares distintos; revisa el número (por ejemplo una letra O "
                "en lugar de un cero) o agrega una referencia vial.")
    if base == "GEOCODIFICACION_DIRECCION_NO_ENCONTRADA":
        return "ningún proveedor encontró la dirección; revisa cómo está escrita o agrega una referencia vial."
    if base == "GEOCODIFICACION_DEMASIADO_GENERICA":
        return "la dirección sólo se ubicó de forma genérica; falta calle y número."
    if base == "PLANTA_ORIGEN_DESCONOCIDA":
        return "la guía no tiene planta de origen confirmada; corrige primero la planta de origen."
    return f"no se pudo calcular con seguridad ({motivo or 'sin detalle del proveedor'})."


def ruta_pendiente_de_destino(ledger: Mapping[str, object], numero_guia: str, archivo: str = "",
                              tokens: set[str] | None = None) -> str:
    """Explicación si la ÚLTIMA corrección de destino de esa guía dejó la ruta
    sin calcular (sin conservar la histórica); "" si se calculó."""
    for entrada in reversed(list((ledger or {}).get("aplicaciones") or [])):
        if not isinstance(entrada, Mapping) or entrada.get("accion") != "CORREGIR_DESTINO_OPERACIONAL":
            continue
        documento = entrada.get("documento") or {}
        if str(documento.get("numero_guia") or "") != str(numero_guia) or (
                archivo and str(documento.get("archivo") or "") != archivo):
            continue
        if tokens is not None and str(entrada.get("decision_id") or "").split(":", 1)[-1] not in tokens:
            continue
        ruta = entrada.get("ruta_operacional") or {}
        if entrada.get("conservar_estado_operacional") or str(ruta.get("estado_ruta") or "") == "RUTA_CALCULADA":
            return ""
        return explicar_ruta_pendiente(ruta, entrada.get("destino_operacional") or {})
    return ""


MENSAJE_SIN_PREVIEW = ("No se aplicó ningún cambio: no hay una vista previa vigente para confirmar (pudo "
                       "reemplazarse por otra instrucción, expirar o haberse aplicado ya). Escribe la corrección "
                       "otra vez para preparar una nueva vista previa.")


def _orden_ruta(texto):
    return re.fullmatch(r"RECALCULAR (?:LA )?RUTA(?: (?:DE )?(?:LA )?(?:GUIA )?(\d{3,12}))?( SOLO)?",
                        _limpio(texto)[1])


def separar_contexto_revision(texto: str) -> tuple[str, str]:
    """("decision_id", instrucción) si el texto viene de una tarjeta de Revisión."""
    m = _REVISION.match(str(texto or "").strip())
    return (m.group("id"), (m.group("texto") or "").strip()) if m else ("", str(texto or ""))


def _guia_revision(decision: Mapping[str, object]) -> str:
    return str((decision.get("documento") or {}).get("numero_guia", "")).strip()


# P0 18/12 (494023/494024): en una tarjeta LECTURA_INCONSISTENTE, «es correcto»,
# «está bien» o «confirmo» confirman (con vista previa) el valor VIGENTE de la
# guía de la tarjeta. Cualquier otro texto sigue siendo una corrección.
_CONFIRMA_LECTURA = re.compile(
    r"^(?:SI\s*,?\s*)?(?:(?:EL\s+TRANSPORTE|LA\s+FECHA|EL\s+VALOR|ESTE\s+VALOR|LA\s+LECTURA)\s+)?"
    r"(?:ES\s+CORRECT[OA]|ESTA\s+(?:BIEN|CORRECT[OA])|CORRECT[OA]|CONFIRM[OA](?:\s+(?:EL\s+TRANSPORTE|LA\s+FECHA))?)"
    r"(?:\s+SEGUN\s+EL\s+ORIGINAL)?$")


def _confirmacion_lectura(decision: Mapping[str, object], texto: str, *, exacta: bool = False) -> Intencion | None:
    if decision.get("tipo") != "LECTURA_INCONSISTENTE":
        return None
    plano = _limpio(texto)[1].strip(" .!")
    if not _CONFIRMA_LECTURA.match(plano):
        return None
    documento = decision.get("documento") or {}
    pendientes = guias_sin_respaldo(decision)
    if not exacta and _guia_revision(decision) not in pendientes and len(pendientes) == 1:
        # P-036 fase 2: «es correcto» sin nombrar guía confirma la ÚNICA
        # lectura que falta respaldar, no necesariamente la de la tarjeta.
        vista = vista_de_documento(decision, pendientes[0])
        if vista is not None:
            decision, documento = vista, vista["documento"]
    return Intencion("DOCUMENTO_CONFIRMAR_LECTURA", {
        "numero_guia": _guia_revision(decision), "campo": str(decision.get("campo") or ""),
        "valor": str(decision.get("valor_documental") or ""), "archivo": str(documento.get("archivo") or "")})


# ------------------------------------------- P-036 fase 2: tarjetas generales

def documentos_involucrados(decision: Mapping[str, object]) -> list[dict]:
    """Guías que una tarjeta declara involucradas (discrepancia entre guías);
    vacío para las tarjetas de un solo documento."""
    documentos = (decision.get("contexto") or {}).get("documentos_involucrados") or []
    return [dict(d) for d in documentos if isinstance(d, Mapping) and str(d.get("numero_guia") or "").strip()]


def aclaracion_guia_involucrada(guias: list[str], dato: str = "") -> str:
    """La tarjeta reúne varias guías y el dato no dice a cuál corresponde:
    nunca se asume la titular (P-036 fase 2, 482263/482264)."""
    ejemplo = f"la fecha de emisión de la guía {guias[-1]} es …"
    sobre = f"«{dato}»: " if dato else ""
    return (f"{sobre}esta tarjeta reúne las guías {', '.join(guias)} y Atlas no sabe cuál tiene el error. "
            f"Indica la guía del dato, por ejemplo «{ejemplo}». No se corrigió nada.")


def vista_de_documento(decision: Mapping[str, object], guia: str) -> dict | None:
    """La misma tarjeta, vista desde OTRA de sus guías involucradas (mismo
    ``decision_id``): B1 corrige o confirma esa guía con el mismo canal,
    vista previa y confirmación. None si la guía no está involucrada."""
    for documento in documentos_involucrados(decision):
        if str(documento.get("numero_guia")).strip() == str(guia).strip():
            return {**decision, "documento": {
                "archivo": str(documento.get("archivo") or ""), "numero_guia": str(documento.get("numero_guia")),
                "numero_transporte": str(documento.get("numero_transporte") or "")},
                "valor_documental": str(documento.get("valor") or "")}
    return None


_MENCION_GUIA = re.compile(r"(?:\b(?:DE|EN)\s+)?(?:\bLA\s+)?\bGUIA\s+(?:N[°O]?\s*)?(?P<n>\d{3,12})\b\s*,?\s*")
_MENCION_NUMERO = re.compile(r"^(?:LA\s+)?(?P<n>\d{5,9})\b\s*,?\s*")
_CONFIRMA_CONJUNTA = re.compile(
    r"^(?:SI\s*,?\s*)?(?P<confirmo>CONFIRMO\s+)?(?:QUE\s+)?(?:AMBAS|AMBOS|LAS\s+DOS|LOS\s+DOS|TODAS|TODOS)\b"
    r"(?:\s+(?:LAS\s+|LOS\s+)?(?:LECTURAS|GUIAS|FECHAS|TRANSPORTES|VALORES))?"
    r"(?P<correctas>\s+(?:SON|ESTAN)\s+(?:CORRECT[OA]S|BIEN))?"
    r"(?:\s+SEGUN\s+(?:EL|LOS)\s+ORIGINAL(?:ES)?)?(?P<resto>(?:\s*[,;:.]\s*|\s+(?:PORQUE|YA\s+QUE|POR)\b).*)?$")


def guias_sin_respaldo(decision: Mapping[str, object]) -> list[str]:
    contexto = decision.get("contexto") or {}
    if "guias_sin_respaldo" in contexto:
        return [str(g) for g in contexto.get("guias_sin_respaldo") or []]
    return [_guia_revision(decision)]


def confirmacion_conjunta(decision: Mapping[str, object], texto: str) -> Intencion | None:
    """«Ambas son correctas», «confirmo las dos lecturas», «todas están bien
    según los originales, la diferencia es legítima»: confirma de una vez las
    lecturas no respaldadas de una discrepancia (requisito 2)."""
    if decision.get("tipo") != "LECTURA_INCONSISTENTE":
        return None
    m = _CONFIRMA_CONJUNTA.match(_limpio(texto)[1].strip(" .!"))
    if m is None or not (m.group("confirmo") or m.group("correctas")):
        return None
    pendientes = set(guias_sin_respaldo(decision))
    documentos = [d for d in documentos_involucrados(decision) if str(d["numero_guia"]) in pendientes]
    if not documentos:
        return None
    return Intencion("DOCUMENTO_CONFIRMAR_LECTURA", {
        "numero_guia": str(documentos[0]["numero_guia"]), "campo": str(decision.get("campo") or ""),
        "guias": [str(d["numero_guia"]) for d in documentos], "archivos": [str(d["archivo"]) for d in documentos],
        "referencia": f"Revisión de Atlas: {' '.join(str(texto).split())}"[:500]})


def _crudo(texto: str) -> str:
    """Lo escrito, con los mismos espacios y recortes que ``_limpio`` pero sin
    pasar a mayúsculas (mismos índices que el texto plano, si el largo no
    cambia al pasar a mayúsculas)."""
    crudo = " ".join(str(texto or "").split()).strip(" .!?¿¡")
    return crudo if len(crudo) == len(crudo.upper()) else crudo.upper()


def separar_guia_mencionada(decision: Mapping[str, object], texto: str) -> tuple[str, str]:
    """(guía involucrada nombrada en lo escrito, texto sin esa mención) o
    ("", texto). Acepta «la guía 482264 …», «de la guía 482264 …» y un folio
    involucrado escrito al inicio («482264 es correcta»)."""
    plano = _limpio(texto)[1]
    original = _crudo(texto)
    involucradas = {str(d["numero_guia"]) for d in documentos_involucrados(decision)}
    if not involucradas:
        return "", texto
    for patron in (_MENCION_GUIA, _MENCION_NUMERO):
        m = patron.search(plano) if patron is _MENCION_GUIA else patron.match(plano)
        if m and m.group("n") in involucradas:
            resto = (original[:m.start()] + " " + original[m.end():]).strip(" ,")
            return m.group("n"), " ".join(resto.split())
    return "", texto


_EXCLUIR_OPERACION = re.compile(
    r"^(?:EXCLUYE|EXCLUIR|EXCLUYELA|EXCLUYELO|SACA|SACAR|RETIRA|RETIRAR)(?:LA|LO)?\s+"
    r"(?:(?:LA\s+)?GUIA\s+(?:N[°O]?\s*)?(?P<guia>\d{3,12})\s+)?"
    r"(?:DE\s+LA\s+OPERACION|DE\s+(?:LA\s+)?REVISION)\b(?P<resto>.*)$")
_REINCORPORAR_OPERACION = re.compile(
    r"^(?:REINCORPORA|REINCORPORAR|REINTEGRA|REINTEGRAR|DEVUELVE|DEVOLVER)(?:LA|LO)?\s+"
    r"(?:(?:LA\s+)?GUIA\s+(?:N[°O]?\s*)?(?P<guia>\d{3,12}))(?:\s+A\s+LA\s+OPERACION)?\b(?P<resto>.*)$")
_ESPERA_EXTERNA = re.compile(
    r"^(?:(?:LA\s+)?GUIA\s+(?:N[°O]?\s*)?(?P<guia>\d{3,12})\s*,?\s*)?(?:(?:NO\s+TIENE|SIN)\s+(?:EL\s+)?"
    r"(?:NUMERO\s+DE\s+)?TRANSPORTE\s+IMPRESO\s*[,;:.]?\s*)?(?:QUEDA\s+|DEJALA\s+|DEJALO\s+|DEJAR\s+)?"
    r"(?:PENDIENTE|EN\s+ESPERA)\s+DE\s+INFORMACION\s+EXTERNA\b(?P<resto>.*)$")
_ESPERA_SIN_IMPRESO = re.compile(
    r"^(?:(?:LA\s+)?GUIA\s+(?:N[°O]?\s*)?(?P<guia>\d{3,12})\s*,?\s*)?(?:NO\s+TIENE|SIN)\s+(?:EL\s+)?"
    r"(?:NUMERO\s+DE\s+)?TRANSPORTE\s+IMPRESO\b(?P<resto>.*)$")
_RETIRAR_ESPERA = re.compile(
    r"^(?:(?:LA\s+)?GUIA\s+(?:N[°O]?\s*)?(?P<guia>\d{3,12})\s+)?YA\s+NO\s+(?:ESPERA|ESTA\s+EN\s+ESPERA\s+DE|"
    r"ESTA\s+PENDIENTE\s+DE)\s+INFORMACION\s+EXTERNA\b")


def _motivo_libre(original: str, plano: str, resto: str) -> str:
    """El motivo tal como se escribió (tras «porque», «:», «,» o «motivo»)."""
    m = re.match(r"^\s*(?:[,;:.\-]\s*)?(?:(?:PORQUE|YA\s+QUE|POR\s+QUE|MOTIVO\s*:?|DEBIDO\s+A(?:\s+QUE)?)\s*)?", resto)
    inicio = len(plano) - len(resto) + (m.end() if m else 0)
    return " ".join(original[inicio:].split()).strip(" .")


def intencion_retencion(texto: str, guia_tarjeta: str = "", archivo: str = "") -> Intencion | None:
    """Excluir de la operación / reincorporar / dejar en espera de
    información externa (P-036 fase 2, requisitos 3 y 5). Fuera de una
    tarjeta la guía debe nombrarse; dentro, se toma la de la tarjeta."""
    plano = _limpio(texto)[1].strip(" .")
    original = _crudo(texto)[:len(plano)]
    referencia = " ".join(str(texto).split())[:500]
    for patron, accion in ((_EXCLUIR_OPERACION, "DOCUMENTO_EXCLUIR_OPERACION"),
                           (_REINCORPORAR_OPERACION, "DOCUMENTO_REINCORPORAR_OPERACION"),
                           (_RETIRAR_ESPERA, "RETIRAR_ESPERA"),
                           (_ESPERA_EXTERNA, "DOCUMENTO_ESPERA_INFORMACION_EXTERNA"),
                           (_ESPERA_SIN_IMPRESO, "DOCUMENTO_ESPERA_INFORMACION_EXTERNA")):
        m = patron.match(plano)
        if not m:
            continue
        guia = m.group("guia") or guia_tarjeta
        if not guia:
            return None
        parametros: dict[str, object] = {"numero_guia": guia, "referencia": referencia}
        if archivo and guia == guia_tarjeta:
            parametros["archivo"] = archivo
        resto = m.groupdict().get("resto") or ""
        motivo = _motivo_libre(original, plano, resto) if resto.strip() else ""
        if accion == "RETIRAR_ESPERA":
            return Intencion("DOCUMENTO_ESPERA_INFORMACION_EXTERNA", {**parametros, "retirar": True})
        if accion == "DOCUMENTO_EXCLUIR_OPERACION":
            return Intencion(accion, {**parametros, "motivo": motivo})
        if motivo:
            parametros["motivo"] = motivo
        return Intencion(accion, parametros)
    return None


def instruccion_en_revision(decision: Mapping[str, object], texto: str) -> str | None:
    """Frase canónica de B1 para lo escrito en la tarjeta, o None si no se
    entiende como corrección del dato que la tarjeta revisa. Una orden que ya
    nombra una guía se interpreta tal cual (la guía se verifica después)."""
    dato = dato_en_revision(decision, texto)
    if dato is None:
        return None
    clave, valor = dato
    if clave == "@texto":
        return valor
    if clave == "@folio":
        return "@folio_revision:" + valor
    guia = _guia_revision(decision)
    identificador = guia if guia.isdigit() else "999999999999"
    return _REVISION_CAMPOS[clave][1].format(guia=identificador, valor=valor)


def dato_en_revision(decision: Mapping[str, object], texto: str) -> tuple[str, str] | None:
    """(campo de ``_REVISION_CAMPOS``, valor escrito) de lo escrito en la
    tarjeta; ("@folio", folio) para el número de guía; ("@texto", texto) si
    es una orden de B1 que ya nombra la guía; o None."""
    original, plano = _limpio(texto)
    mencion = re.search(r"(?:\bEN\s+)?(?:\bLA\s+)?\bGUIA\s+(?:N[°O]?\s*)?(?P<n>\d{3,12})\s*,?\s*", plano)
    if mencion:
        try:
            explicita = interpretar_determinista(texto)
            if mencion.group("n") != _guia_revision(decision) or (
                    explicita is not None and explicita.accion in _REVISION_ACCIONES):
                return ("@texto", texto)
        except ErrorContratoInterpretacion:
            return ("@texto", texto)
        # La guía de la propia tarjeta en una frase que B1 no tiene: se quita y
        # se interpreta como el resto de lo escrito en la tarjeta.
        original = (original[:mencion.start()] + original[mencion.end():]).strip(" ,")
        plano = _plano(original)
    # La tarjeta documental admite los tres datos independientemente de su campo.
    guia = _guia_revision(decision)
    folio = re.match(r"^(?:EL\s+)?(?:FOLIO|NUMERO\s+DE\s+GUIA)(?:\s+CORRECTO)?\s+(?:ES|:|CORRESPONDE\s+A)\s*(\d{6})$", plano)
    if folio:
        return ("@folio", folio.group(1))
    nombrado = next((campo for patron, campo in _REVISION_DATO_NOMBRADO if patron.match(plano)), None)
    if re.match(r"^(?:LA\s+)?OBRA\b", plano):
        clave = "obra_destino"
    elif re.match(r"^(?:EL\s+|LA\s+)?(?:DESTINO|DIRECCION)\b", plano):
        clave = "despachar_a_crudo"
    elif not guia.isdigit():
        return None
    elif nombrado is not None:
        clave = nombrado
    else:
        clave = str(decision.get("campo") or "")
    regla = _REVISION_CAMPOS.get(clave)
    if regla is None or not plano:
        return None
    palabras, frase, suelto = regla[0], regla[1], regla[2]
    dato = rf"(?:(?:EL|LA)\s+)?(?:{palabras})(?:\s+(?:CORRECT[OA]|REAL|VERDADER[OA]))?"
    for patron in (rf"^(?:{dato}\s*)?:\s*(?P<v>.+)$",
                   rf"^(?:{dato}\s+)?(?:ES(?:\s+DE)?|SERA|DEBE\s+SER|DEBERIA\s+SER|CORRESPONDE\s+A)\s+(?P<v>.+)$",
                   rf"^(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR|FIJA|FIJAR|PON|PONER)(?:LO|LA)?\s+(?:{dato}\s+)?"
                   rf"(?:A|POR|EN|COMO)\s+(?P<v>.+)$"):
        m = re.match(patron, plano)
        if m:
            return (clave, original[m.start("v"):m.end("v")].strip())
    if suelto is not None and suelto.match(plano):
        return (clave, original)
    if regla is _REVISION_CAMPOS["despachar_a_crudo"]:
        direccion = direccion_escrita_sola(original)
        if direccion:
            return (clave, direccion)
    return None


# P0 10/12 (493365): en una tarjeta de destino, la dirección escrita sola
# («SANTA ISABEL 585, LAMPA» o «Santa Isabel 585 Lampa») es la corrección del
# dato que la tarjeta revisa. Se exige calle con número y comuna: separada por
# coma o, sin coma, sólo si las últimas palabras son EXACTAMENTE una comuna
# oficial (nunca difusa). Otra cosa sigue pidiendo aclaración.
_OTRO_DATO = re.compile(r"\b(?:PESO|FECHA|PATENTE|TRACTO|RAMPLA|CHOFER|CONDUCTOR|RUT|CLIENTE|OBRA|MATERIAL|"
                        r"FOLIO|TRANSPORTE|PLANTA|ORIGEN|KG|KILOS)\b")


def direccion_escrita_sola(texto: str) -> str:
    original = " ".join(str(texto or "").split()).strip(" .;")
    plano = _plano(original)
    if not original or len(original) > 200 or _OTRO_DATO.search(plano) or not re.search(r"[A-Z]{2,}", plano):
        return ""
    if "," in original:
        calle, comuna = (v.strip() for v in original.rsplit(",", 1))
        return original if re.search(r"\d", calle) and re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}", comuna) else ""
    from atlas_core.territorio_chile import ESTADO_COMUNA_EXACTA, normalizar_comuna
    palabras = original.split()
    for n in (3, 2, 1):
        if len(palabras) <= n:
            continue
        calle, comuna = " ".join(palabras[:-n]), " ".join(palabras[-n:])
        if not re.search(r"\d", calle) or re.search(r"\d", comuna):
            continue
        resultado = normalizar_comuna(comuna)
        if resultado.estado == ESTADO_COMUNA_EXACTA and resultado.comuna:
            return f"{calle}, {comuna}"
    return ""


def aclaracion_revision(decision: Mapping[str, object]) -> str:
    campo, guia = str(decision.get("campo") or ""), _guia_revision(decision)
    if not guia.isdigit():
        # Todas las correcciones de B1 identifican la guía por su número.
        return ("Esta tarjeta es de un documento sin número de guía; B1 corrige por número de guía. "
                "Usa las opciones de la tarjeta. No se corrigió nada.")
    regla = _REVISION_CAMPOS.get(campo)
    if regla is None:
        dato = _REVISION_NO_SOPORTADO.get(campo, "este dato")
        return (f"Desde esta tarjeta B1 todavía no corrige {dato} de la guía {guia}. "
                "Usa las opciones de la tarjeta. No se corrigió nada.")
    dato = regla[3]
    ejemplo = ("AV. EJEMPLO 123, MAIPU» (calle, número y comuna) o «el destino es AV. EJEMPLO 123, MAIPU"
               if regla is _REVISION_CAMPOS["despachar_a_crudo"] else regla[4])
    return (f"No entendí la corrección de {dato} de la guía {guia}. Escribe, por ejemplo: «{ejemplo}». "
            "No se corrigió nada.")


def ajustar_a_revision(intencion: Intencion, decision: Mapping[str, object], instruccion: str,
                       archivos_dataset: set[str] | None = None, *, ruta_vigente: bool = True) -> str:
    """Limita la intención a la guía y al dato de la tarjeta y fija el
    documento exacto (sólo si la tarjeta nombra un archivo que existe en el
    dataset; tarjetas antiguas traen sólo "original.jpg" y se resuelven por
    guía, que sigue rechazando la ambigüedad). Devuelve un mensaje de
    rechazo, o "" si se admite."""
    guia, campo = _guia_revision(decision), str(decision.get("campo") or "")
    archivo = str((decision.get("documento") or {}).get("archivo", "")).strip()
    p = intencion.parametros
    if intencion.accion == "DOCUMENTO_CORREGIR_NUMERO_GUIA":
        guia_orden, admitida = guia, True
    elif intencion.accion == "DOCUMENTO_CORREGIR_CAMPO":
        # P-028: cualquier campo documental que B1 corrige, no sólo el de la tarjeta.
        guia_orden, admitida = str(p.get("numero_guia") or ""), p.get("campo") in _REVISION_CAMPOS
    elif intencion.accion in _REVISION_ACCIONES_DOCUMENTO:
        guia_orden, admitida = str(p.get("numero_guia") or ""), True
    elif intencion.accion == "DOCUMENTO_ASIGNAR_OBRA":
        guia_orden, admitida = str(p.get("numero_guia") or ""), True  # P-028: mismo documento
    elif intencion.accion == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL":
        guia_orden, admitida = str(p.get("numero_guia") or ""), True
    elif intencion.accion == "DOCUMENTO_CORREGIR_CHOFER_OPERACIONAL":
        guia_orden, admitida = str(p.get("numero_guia") or ""), True  # P-028: mismo documento
    elif intencion.accion == "DECISION_APLICAR" and p.get("accion_decision") == "REGISTRAR_DIRECCION":
        guia_orden = str(intencion.menciones.get("guia_destino") or "")
        admitida = decision.get("tipo") in _REVISION_TIPOS_DESTINO and "REGISTRAR_DIRECCION" in (
            decision.get("acciones_permitidas") or [])
    elif intencion.accion == "DECISION_APLICAR" and p.get("accion_decision") == "SELECCIONAR_OTRA_PLANTA":
        guia_orden = str(intencion.menciones.get("guia_origen") or "")
        propia_origen = decision.get("tipo") == "ORIGEN_NO_CONFIRMADO"
        # P-028: desde otra tarjeta del MISMO documento (p. ej. la de ruta de
        # un destino confirmado cuyo bloqueo es el origen) la planta se corrige
        # con la acción focal de origen, sin aplicar esa otra tarjeta.
        admitida = (not propia_origen) or "SELECCIONAR_OTRA_PLANTA" in (decision.get("acciones_permitidas") or [])
    else:
        return aclaracion_revision(decision)
    if not guia.isdigit() and guia_orden == "999999999999":
        guia_orden = guia
        p["numero_guia"] = guia
    if guia_orden != guia:
        return f"Esta tarjeta es de la guía {guia}; la instrucción menciona la guía {guia_orden}. No se corrigió nada."
    if not admitida:
        return aclaracion_revision(decision)
    if intencion.accion == "DECISION_APLICAR" and (
            p.get("accion_decision") != "SELECCIONAR_OTRA_PLANTA" or decision.get("tipo") == "ORIGEN_NO_CONFIRMADO"):
        # La tarjeta identifica la revisión exacta: sin adivinar entre varias.
        p["decision_id"] = str(decision["decision_id"])
        intencion.menciones.pop("guia_destino", None)
    elif intencion.accion == "DECISION_APLICAR":
        pass  # planta desde otra tarjeta del documento: la resuelve `_planta_origen`
    else:
        if archivo and (archivos_dataset is None or archivo in archivos_dataset):
            p["archivo"] = archivo
        # P0 10/12 (493365): si la guía NO tiene ruta calculada, la dirección
        # escrita en su tarjeta DESTINO_NO_RESUELTO recalcula la ruta, igual que
        # la misma corrección desde B1 principal o la ficha; conservar dejaba la
        # ruta PENDIENTE sin km y retiraba la tarjeta sin resolver su causa. Con
        # una ruta ya calculada, sin folio, o al corregir sólo la obra, se
        # conserva el estado como antes (la ruta histórica requiere comprobación).
        conserva = (not guia.isdigit()) or (decision.get("tipo") == "DESTINO_NO_RESUELTO" and (
            intencion.accion == "DOCUMENTO_ASIGNAR_OBRA" or ruta_vigente))
        if conserva and intencion.accion in {"DOCUMENTO_ASIGNAR_OBRA", "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"}:
            p["conservar_estado"] = True
        p["referencia"] = f"Revisión de Atlas, {_guia_legible(guia)}: {' '.join(str(instruccion).split())}"[:500]
    return ""


_MISMO_VIAJE = re.compile(
    r"\bGUIAS\b.*\b(?:PERTENECEN|SON|CORRESPONDEN|VAN|IBAN|FUERON|ESTAN|JUNTA|JUNTAR|AGRUPA|AGRUPAR|UNE|UNIR)\b"
    r".*\b(?:(?:AL|DEL|EL|EN\s+EL|A\s+UN|EN\s+UN|UN)\s+(?:MISMO|SOLO|UNICO)\s+(?:VIAJE|REPARTO))\b"
    r"|\b(?:JUNTA|JUNTAR|AGRUPA|AGRUPAR|UNE|UNIR)\s+LAS\s+GUIAS\b.*\b(?:VIAJE|REPARTO)\b")
# OBRA de una guía: "la obra de la guía N es X", "la guía N pertenece a la
# obra X", "cambia/corrige/asigna la obra de la guía N a X". Va antes que
# DOCUMENTO_CORREGIR_CAMPO y que la asociación chofer↔vehículo (que leía
# "OBRA DE LA GUÍA N" como nombre de chofer).
_OBRA_GUIA = [
    re.compile(r"^(?:LA\s+)?OBRA\s+(?:DE\s+LA\s+|DE\s+)?" + _GUIA
               + r"\s*(?:ES|SERA|DEBE\s+SER|DEBERIA\s+SER|CORRESPONDE\s+A|:)\s*(?:LA\s+OBRA\s+)?(?P<obra>.+)$"),
    re.compile(r"^(?:LA\s+)?" + _GUIA + r"\s+(?:PERTENECE\s+A|CORRESPONDE\s+A|ES\s+DE)\s+LA\s+OBRA\s*:?\s*(?P<obra>.+)$"),
    re.compile(r"^(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR|ASIGNA|ASIGNAR)\s+(?:LA\s+)?OBRA\s+(?:DE\s+LA\s+|DE\s+|A\s+LA\s+)?"
               + _GUIA + r"\s*(?:A|POR|COMO|:)\s*(?:LA\s+OBRA\s+)?(?P<obra>.+)$"),
]
# CHOFER operacional de una guía: "el chofer de la guía N es X", "en la guía N
# el chofer correcto es X", "corrige/cambia el chofer de la guía N a X". X es
# un nombre o RUT que se resuelve SÓLO contra el catálogo activo; nunca se
# toca el RUT impreso ni otras guías del transporte.
ACCION_CHOFER_OPERACIONAL = "DOCUMENTO_CORREGIR_CHOFER_OPERACIONAL"
_CHOFER = r"(?:EL\s+)?(?:CHOFER|CONDUCTOR(?:A)?)(?:\s+(?:CORRECT[OA]|REAL|VERDADER[OA]|OPERACIONAL))?"
_CHOFER_ES = r"(?:\s+(?:ES|SERA|DEBE\s+SER|DEBERIA\s+SER|CORRESPONDE\s+A)\s+|\s*:\s*)"
_CHOFER_GUIA = [
    re.compile(r"^" + _CHOFER + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA + _CHOFER_ES + r"(?:EL\s+CHOFER\s+)?(?P<chofer>.+)$"),
    re.compile(r"^EN\s+LA\s+" + _GUIA + r"\s*,?\s*" + _CHOFER + _CHOFER_ES + r"(?P<chofer>.+)$"),
    re.compile(r"^(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR|FIJA|FIJAR)\s+" + _CHOFER + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA
               + r"\s+(?:A|POR|COMO)\s+(?:EL\s+CHOFER\s+)?(?P<chofer>.+)$"),
]
# CLIENTE de una guía dicho como afirmación (caso real 484418: "el cliente de
# la guía 484418 es SODIMAC SA" caía al intérprete general y se leía como
# chofer ↔ patente). Misma acción que "Corrige el cliente de la guía N a X"
# (_DOCUMENTO, que no cambia): DOCUMENTO_CORREGIR_CAMPO con campo cliente,
# preview y "sí". Coma opcional tras el verbo; el valor no puede empezar con
# espacio ni coma. "RUT del cliente" y "código cliente" nunca coinciden.
_CLIENTE = r"(?:EL\s+)?CLIENTE(?:\s+(?:CORRECTO|REAL|VERDADERO))?"
_CLIENTE_ES = (r"(?:\s+(?:ES|SERA|DEBE\s+SER|DEBERIA\s+SER|CORRESPONDE\s+A)(?:\s*,\s*|\s+)"
               r"|\s*:\s*)")
_CLIENTE_GUIA = [
    re.compile(r"^" + _CLIENTE + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA + r"\s*,?" + _CLIENTE_ES
               + r"(?P<cliente>[^\s,].*)$"),
    re.compile(r"^EN\s+LA\s+" + _GUIA + r"\s*,?\s*" + _CLIENTE + _CLIENTE_ES + r"(?P<cliente>[^\s,].*)$"),
    re.compile(r"^(?:FIJA|FIJAR)\s+" + _CLIENTE + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA
               + r"\s+(?:A|POR|EN|AL\s+VALOR)\s+(?P<cliente>[^\s,].*)$"),
    re.compile(r"^(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR|FIJA|FIJAR)\s+" + _CLIENTE + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA
               + r"\s*:\s*(?P<cliente>[^\s,].*)$"),
]
# NÚMERO DE TRANSPORTE y PLANTA DE ORIGEN de una guía, con las mismas formas
# naturales que el cliente («el X de la guía N es V», «en la guía N, el X es
# V», «corrige el X de la guía N a V»). El transporte usa la ruta oficial
# DOCUMENTO_CORREGIR_CAMPO (forma canónica de 10 dígitos: con o sin ceros
# iniciales es el mismo transporte, ver atlas_core.numero_transporte);
# la planta, la revisión de origen pendiente (DECISION_APLICAR).
_TRANSPORTE_DOC = r"(?:EL\s+)?(?:NUMERO\s+DE\s+)?TRANSPORTE(?:\s+(?:CORRECTO|REAL|VERDADERO))?"
_PLANTA_DOC = (r"(?:(?:LA|EL)\s+)?(?:PLANTA(?:\s+DE\s+ORIGEN)?|ORIGEN)"
               r"(?:\s+(?:CORRECT[OA]|REAL|VERDADER[OA]))?")


def _formas_campo_guia(dato: str) -> list[re.Pattern]:
    return [
        re.compile(r"^" + dato + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA + r"\s*,?" + _CLIENTE_ES + r"(?P<v>[^\s,].*)$"),
        re.compile(r"^EN\s+LA\s+" + _GUIA + r"\s*,?\s*" + dato + _CLIENTE_ES + r"(?P<v>[^\s,].*)$"),
        re.compile(r"^(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR|FIJA|FIJAR)\s+" + dato + r"\s+(?:DE\s+LA\s+|DE\s+)" + _GUIA
                   + r"\s*(?:\s(?:A|POR|EN|AL\s+VALOR)\s+|:\s*)(?P<v>[^\s,].*)$"),
    ]


_TRANSPORTE_GUIA = _formas_campo_guia(_TRANSPORTE_DOC)
_PLANTA_GUIA = _formas_campo_guia(_PLANTA_DOC)
# Campos que la ficha B1 edita y que también se corrigen con las mismas formas
# naturales: horas AZA y comuna de entrega (conserva la dirección vigente).
# Las patentes no: «la patente de la rampla de la guía N es X» es ambigua con
# el error documental AZA y sigue sin interpretarse (se editan en la ficha).
_CAMPOS_NATURALES_GUIA = (
    ("hora_entrada_aza", _formas_campo_guia(
        r"(?:LA\s+)?HORA\s+DE\s+(?:ENTRADA|INGRESO|LLEGADA)(?:\s+(?:A\s+)?(?:LA\s+)?PLANTA)?")),
    ("hora_salida_aza", _formas_campo_guia(
        r"(?:LA\s+)?HORA\s+DE\s+(?:SALIDA|DESPACHO)(?:\s+(?:DE\s+)?(?:LA\s+)?PLANTA)?")),
    ("localidad_entrega", _formas_campo_guia(r"(?:LA\s+)?COMUNA(?:\s+DE\s+(?:ENTREGA|DESTINO))?")),
)
# Folio leído de otra forma, sólo en forma afirmativa y con el folio completo:
# «el número (correcto) de la guía N es NNNNNN». «Corrige el número de guía N
# a M» conserva su significado restringido (marcador 8/9, dígito omitido).
_FOLIO_NATURAL = re.compile(r"^(?:EL\s+)?(?:NUMERO|FOLIO)(?:\s+(?:CORRECTO|REAL))?\s+DE\s+(?:LA\s+)?" + _GUIA
                            + r"\s+ES\s+(?:EL\s+)?(?:N[°O]?\s*)?(?P<folio>[1-9][0-9]{5})$")


def _hora_declarada(valor: str) -> str:
    m = re.fullmatch(r"(\d{1,2})\s*[:.H]\s*(\d{2})(?:\s*(?:HRS?|HORAS))?\.?", valor.strip())
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else valor.strip()


def _intencion_campo_natural(texto: str, plano: str) -> Intencion | None:
    referencia = " ".join(str(texto).split())[:500]
    for campo, patrones in _CAMPOS_NATURALES_GUIA:
        for patron in patrones:
            m = patron.match(plano)
            if not m:
                continue
            guia, valor = m.group("guia"), m.group("v").strip(" ,:.")
            if campo in {"hora_entrada_aza", "hora_salida_aza"}:
                return Intencion("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": guia, "campo": campo,
                                                              "valor": _hora_declarada(valor), "referencia": referencia})
            return Intencion("DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL",
                             {"numero_guia": guia, "comuna": valor, "referencia": referencia})
    m = _FOLIO_NATURAL.match(plano)
    if m and m.group("folio") != m.group("guia"):
        return Intencion("DOCUMENTO_CORREGIR_NUMERO_GUIA", {
            "numero_guia": m.group("guia"), "numero_guia_corregido": m.group("folio"),
            "confirmado_contra_original": True, "referencia": referencia})
    return None
# Confirmación administrativa específica de una discrepancia de RUT: nunca
# basta un "sí" cuando el RUT impreso contradice al chofer propuesto.
_CONFIRMAR_DISCREPANCIA = re.compile(r"^CONFIRMO\s+(?:LA\s+)?DISCREPANCIA(?:\s+(?:DE(?:L)?\s+)?RUT)?$")
_PIDE_DISCREPANCIA = (" El RUT impreso en la guía contradice al chofer propuesto: para aplicarla de todos modos "
                      "escribe «confirmo la discrepancia de RUT», o «no» para cancelar.")


def es_confirmacion_discrepancia(texto: str) -> bool:
    return bool(_CONFIRMAR_DISCREPANCIA.match(_limpio(texto)[1]))


# COORDENADA de un destino existente, dada por un humano: "la coordenada del
# destino X es LAT, LON", "el destino X está en LAT, LON", "confirma la
# coordenada LAT, LON para el destino X", "confirma la coordenada del destino
# X: LAT, LON". Decimales con punto; el signo lo valida la capa (Chile).
_COORD = r"(?P<lat>-?\s?\d{1,2}\.\d+)\s*[,;/]?\s*(?P<lon>-?\s?\d{1,3}\.\d+)"
_VERBO_COORD = r"(?:CONFIRMA|CONFIRMAR|ASIGNA|ASIGNAR|REGISTRA|REGISTRAR|FIJA|FIJAR|PON|PONER)"
_COORDENADA_DESTINO = [
    re.compile(r"^(?:LA\s+|LAS\s+)?(?:COORDENADAS?|UBICACION)\s+(?:DEL\s+DESTINO\s+|DE\s+)(?P<destino>.+?)\s*"
               r"(?:\s(?:ES|SON)|:)\s*(?:LA\s+)?" + _COORD + r"$"),
    re.compile(r"^(?:EL\s+)?DESTINO\s+(?P<destino>.+?)\s+(?:ESTA|QUEDA|SE\s+UBICA)\s+EN\s+"
               r"(?:LAS?\s+COORDENADAS?\s+)?" + _COORD + r"$"),
    re.compile(r"^" + _VERBO_COORD + r"\s+(?:LA\s+|LAS\s+)?COORDENADAS?\s+" + _COORD
               + r"\s+(?:PARA|AL|DEL|EN)\s+(?:EL\s+)?DESTINO\s+(?P<destino>.+)$"),
    re.compile(r"^" + _VERBO_COORD + r"\s+(?:LA\s+|LAS\s+)?COORDENADAS?\s+(?:DEL\s+DESTINO\s+|DE\s+)"
               r"(?P<destino>.+?)(?:\s+(?:EN|A|COMO)|\s*:)\s*" + _COORD + r"$"),
]
_NEGACION_MISMO_VIAJE = re.compile(r"\bNO\s+(?:PERTENECEN|SON|CORRESPONDEN|VAN|IBAN|FUERON|ESTAN|ES)\b")
# SEPARAR guías de un viaje agrupado (VIAJE_SEPARAR_GUIAS):
#   "separa la guía N del viaje", "saca las guías N y M del viaje de la guía K",
#   "la guía N no es del mismo viaje que la guía K", "las guías N y K no son del mismo viaje".
_LISTA_GUIAS = r"\d{5,9}(?:\s*(?:,|\bY\b|\bE\b)\s*\d{5,9})*"
_SEPARAR_GUIAS = re.compile(
    r"^(?:POR\s+FAVOR\s+)?(?:SEPARA|SEPARAR|SEPARE|SACA|SACAR|SAQUE|QUITA|QUITAR|QUITE|DESAGRUPA|DESAGRUPAR|"
    r"DESAGRUPE)\s+(?:LA\s+|LAS\s+)?GUIAS?\s+(?P<guias>" + _LISTA_GUIAS + r")\s+(?:DEL|DE\s+SU|DE\s+ESE|DE\s+ESTE)"
    r"\s+VIAJE(?:\s+(?:AGRUPADO\s+)?(?:DE\s+LA|CON\s+LA|DONDE\s+ESTA\s+LA)\s+GUIA\s+(?P<ref>\d{5,9}))?$")
_NO_ES_DEL_VIAJE = re.compile(
    r"^LAS?\s+GUIAS?\s+(?P<guias>" + _LISTA_GUIAS + r")\s+NO\s+(?:ES|SON|PERTENECE|PERTENECEN|CORRESPONDE|"
    r"CORRESPONDEN|VA|VAN|IBA|IBAN|FUE|FUERON)\s+(?:PARTE\s+)?(?:DEL|AL|DE\s+ESE|DE\s+ESTE)\s+(?:MISMO\s+)?VIAJE"
    r"(?:\s+(?:DE|QUE|CON)\s+LA\s+GUIA\s+(?P<ref>\d{5,9}))?$")
_REVERTIR_SEPARACION = re.compile(
    r"^(?:DESHAZ|DESHACER|REVIERTE|REVERTIR|REVIERTA)\s+LA\s+SEPARACION\s+(?:DEL\s+VIAJE\s+)?DE\s+LA\s+GUIA\s+"
    r"(?P<guia>\d{5,9})$")


def _intencion_separar_viaje(plano: str) -> Intencion | None:
    m = _REVERTIR_SEPARACION.match(plano)
    if m:
        return Intencion("VIAJE_REVERTIR_SEPARACION", {"numero_guia": m.group("guia")})
    m = _SEPARAR_GUIAS.match(plano) or _NO_ES_DEL_VIAJE.match(plano)
    if not m:
        return None
    guias = list(dict.fromkeys(re.findall(r"\d{5,9}", m.group("guias"))))
    referencia = m.group("ref") or ""
    if m.re is _NO_ES_DEL_VIAJE and not referencia:
        # "las guías N y K no son del mismo viaje": la primera identifica el
        # viaje que queda y se separa la otra; con más de dos no hay certeza.
        if len(guias) != 2:
            return None
        referencia, guias = guias[0], guias[1:]
    if referencia in guias:
        return None
    return Intencion("VIAJE_SEPARAR_GUIAS", {"guias": guias, **({"guia_viaje": referencia} if referencia else {})})
_NUMERO_GUIA = re.compile(r"\b\d{5,9}\b")
_COMUNA_EXPLICITA = re.compile(r"^(?P<dir>.+?)\s*,?\s+COMUNA\s+(?:DE\s+)?(?P<comuna>[A-Z ]+)$")
_LECTURA_OBRAS = re.compile(r"^(?:BUSCA|BUSCAR|BUSCAME|MUESTRA|MUESTRAME)\s+LA\s+OBRA\b\s*(?P<nombre>.*)$")
# Catálogo de OBRAS (no guías): el cliente es obligatorio al registrar porque
# es la procedencia verificable de la observación. Nunca se infiere desde el
# nombre de la obra ni desde una conversación anterior.
_OBRA_CATALOGO_CORREGIR = re.compile(
    r"^(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR|ACTUALIZA|ACTUALIZAR)\s+(?:LA\s+)?OBRA\s+"
    r"(?P<actual>.+?)\s+(?:A|POR|COMO)\s+(?P<nueva>.+)$")
_OBRA_CATALOGO_REGISTRAR = re.compile(
    r"^(?:REGISTRA|REGISTRAR|CREA|CREAR)\s+(?:LA\s+)?OBRA\s+(?P<obra>.+?)"
    r"(?:\s+(?:PARA|DEL|DE)\s+(?:EL\s+)?CLIENTE\s+(?P<cliente>.+))?$")
# Observación a varias guías: "agrega la observación TEXTO a las guías N, M"
# o "agrega a las guías N, M la observación TEXTO". El texto se toma del
# original (sin normalizar); los números sólo de la lista de guías, nunca del
# texto (que puede traer montos).
_VERBO_OBSERVACION = (r"(?:AGREGA|AGREGAR|AGREGALE|ANADE|ANADIR|INCORPORA|INCORPORAR|REGISTRA|REGISTRAR|ANOTA|ANOTAR|"
                      r"PON|PONER|PONLE|COLOCA|COLOCAR)")
_LISTA_GUIAS_OBS = r"(?P<lista>\d{3,12}(?:(?:\s*[,;]\s*|\s+[YE]\s+|\s+)\d{3,12})*)"
_GUIAS_OBS = r"(?:LAS\s+|LOS\s+)?(?:VIAJES?\s+DE\s+(?:LAS\s+)?)?GUIAS?\s*(?:N[°O]?S?\.?\s*)?:?\s*"
_OBSERVACION_LOTE = (
    re.compile(rf"^{_VERBO_OBSERVACION}\s+(?:LA\s+|UNA\s+|ESTA\s+)?OBSERVACION\s*:?\s*(?P<texto>.+?)\s*,?\s+"
               rf"(?:A|EN|PARA)\s+{_GUIAS_OBS}{_LISTA_GUIAS_OBS}$"),
    re.compile(rf"^{_VERBO_OBSERVACION}\s+(?:A|EN)\s+{_GUIAS_OBS}{_LISTA_GUIAS_OBS}\s*,?\s*:?\s*"
               rf"(?:LA\s+|UNA\s+|ESTA\s+)?OBSERVACION\s*:?\s*(?P<texto>.+)$"),
)


def _intencion_observacion_lote(texto: str, original: str, plano: str) -> Intencion | None:
    crudo = " ".join(str(texto or "").split()).strip(" .!?¿¡")
    fuente = crudo if len(crudo) == len(plano) else original
    for patron in _OBSERVACION_LOTE:
        m = patron.match(plano)
        if m:
            observacion = fuente[m.start("texto"):m.end("texto")].strip(" :\"'«»“”")
            guias = list(dict.fromkeys(re.findall(r"\d{3,12}", m.group("lista"))))
            if observacion and guias:
                return Intencion("VIAJE_AGREGAR_OBSERVACION", {"guias": guias, "texto": observacion})
    return None


# Motivo libre del adicional ("... de $15.000 por segunda vuelta del viernes
# 23/10/2026 a las guías ..."), antes o después de la lista de guías. Se
# conserva tal cual (del original, con tildes); nunca se infiere ni completa.
_CONECTOR_MOTIVO_ADICIONAL = r"(?:POR|DEBIDO\s+A|CORRESPONDIENTE\s+A)"
# A quién se aplica: una o varias guías o transportes, con o sin artículo y
# con o sin «(al) viaje de»: «a las guías N y M», «al viaje de la guía N»,
# «al transporte T», «a los viajes de los transportes T1 y T2».
_ARTICULO_ADICIONAL = r"(?:(?:LA|LAS|EL|LOS)\s+)?"
_ENTIDAD_ADICIONAL = (_ARTICULO_ADICIONAL + r"(?:(?:CADA\s+UNO\s+DE\s+)?(?:ESTOS\s+|ESOS\s+)?VIAJES?\s*,?\s*(?:(?:DE|DEL)\s+)?)?"
                      + _ARTICULO_ADICIONAL + r"(?P<tipo>GUIAS?|TRANSPORTES?)\s*(?:N[°O]?S?\.?\s*)?:?\s*"
                      + _LISTA_GUIAS_OBS)
_MONTO_ADICIONAL = r"(?P<monto>\$?\s*(?:\d{1,3}(?:[.]\d{3})+|\d+)(?:\s*(?:MIL|LUCAS|PESOS))?)"
_ADICIONAL_GUIAS = re.compile(
    rf"^{_VERBO_OBSERVACION}\s+(?:UN\s+)?ADICIONAL\s+(?:DE\s+)?{_MONTO_ADICIONAL}"
    rf"(?:\s+(?P<motivo>{_CONECTOR_MOTIVO_ADICIONAL}\s+.+?))?\s*,?\s+"
    rf"(?:A|AL|PARA|EN)\s+{_ENTIDAD_ADICIONAL}"
    rf"(?:\s*,?\s+(?P<motivo_final>{_CONECTOR_MOTIVO_ADICIONAL}\s+.+))?$")
_ADICIONAL_GUIAS_DECLARATIVO = re.compile(
    rf"^(?:EN\s+)?{_ENTIDAD_ADICIONAL}\s+(?:TIENEN|TIENE|LLEVAN|LLEVA)\s+(?:UN\s+)?ADICIONAL\s+(?:DE\s+)?"
    rf"{_MONTO_ADICIONAL}(?:\s+(?P<motivo_final>{_CONECTOR_MOTIVO_ADICIONAL}\s+.+))?$")
_ORDEN_ADICIONAL = re.compile(rf"^{_VERBO_OBSERVACION}\s+(?:UN\s+)?ADICIONAL\b")
# Una frase que habla de un adicional de guías o transportes concretos es
# siempre una orden de adicional (nunca material ni una consulta), salvo que
# sea una pregunta.
_MENCION_ADICIONAL = re.compile(r"\bADICIONAL(?:ES)?\b")
_NUMERO_ENTIDAD_ADICIONAL = re.compile(r"\b(?:GUIAS?|TRANSPORTES?|VIAJES?)\b\D{0,20}\d{3,12}")
_PREGUNTA_ADICIONAL = re.compile(
    r"^(?:QUE|CUAL|CUALES|CUANTO|CUANTOS|CUANTAS|TIENE|TIENEN|HAY|EXISTE|EXISTEN|MUESTRA|MUESTRAME|MOSTRAR|LISTA|"
    r"LISTAME|DAME|VER|DATOS|FICHA|DETALLE|CONSULTA|SI)\b")
_EJEMPLO_ADICIONAL = ("Escribe, por ejemplo: «la guía 482634 tiene adicional de $30.000 por carga en Versalles» o «agrega "
                      "un adicional de $15.000 por MOTIVO a las guías 483082 y 483043» (también con transportes)")
_DIAS_SEMANA = ("LUNES", "MARTES", "MIERCOLES", "JUEVES", "VIERNES", "SABADO", "DOMINGO")


def _problema_motivo_adicional(motivo: str) -> str:
    """Motivo (plano) que no puede guardarse sin preguntar: otro importe,
    un monto por guía, otro adicional o una fecha imposible o que contradice
    el día de la semana escrito. "" si se conserva tal cual."""
    if re.search(r"\$|\b(?:MIL|LUCAS|PESOS)\b", motivo):
        return "el motivo menciona otro importe"
    if re.search(r"\bADICIONAL(?:ES)?\b", motivo):
        return "el motivo menciona otro adicional"
    if re.search(r"\b(?:POR|CADA)\s+(?:GUIA|DOCUMENTO|FOTO)\b", motivo):
        return "no queda claro si el monto es por viaje o por guía"
    from datetime import date
    fechas = []
    for d, m, a in re.findall(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4}|\d{2})\b", motivo):
        try:
            fechas.append(date(int(a) + (2000 if len(a) == 2 else 0), int(m), int(d)))
        except ValueError:
            return f"la fecha {d}/{m}/{a} no existe"
    dias = [d for d in _DIAS_SEMANA if re.search(rf"\b{d}\b", motivo)]
    if len(fechas) == 1 and len(dias) == 1 and _DIAS_SEMANA[fechas[0].weekday()] != dias[0]:
        return f"el {fechas[0]:%d/%m/%Y} no fue {dias[0].lower()}"
    return ""


def _adicional_guias(original: str, plano: str) -> tuple[Intencion | None, str]:
    """(intención, "") para una orden de adicional por guías explícitas;
    (None, motivo de aclaración) si es una orden de adicional que no puede
    proponerse sin preguntar; (None, "") si no es una orden de adicional."""
    from atlas_core.consulta_adicionales import _monto
    m = _ADICIONAL_GUIAS.fullmatch(plano) or _ADICIONAL_GUIAS_DECLARATIVO.fullmatch(plano)
    if not m:
        if es_frase_adicional(plano):
            return None, "no pude separar el monto, el motivo y las guías o transportes. " + _EJEMPLO_ADICIONAL
        return None, ""
    importe = _monto(m.group("monto"))
    if importe is None or importe <= 0:
        return None, "no pude leer el monto del adicional. " + _EJEMPLO_ADICIONAL
    motivo_inicial = m.groupdict().get("motivo")
    if motivo_inicial and m.group("motivo_final"):
        return None, "la orden trae dos motivos; indica uno solo"
    grupo = "motivo" if motivo_inicial else "motivo_final" if m.group("motivo_final") else ""
    texto = f"ESTE VIAJE TIENE ADICIONAL DE ${importe:,}".replace(",", ".")
    if grupo:
        problema = _problema_motivo_adicional(m.group(grupo))
        if problema:
            return None, problema
        texto += " " + original[m.start(grupo):m.end(grupo)].strip(" ,")
    numeros = list(dict.fromkeys(re.findall(r"\d{3,12}", m.group("lista"))))
    clave = "transportes" if m.group("tipo").startswith("TRANSPORTE") else "guias"
    return Intencion("VIAJE_AGREGAR_OBSERVACION", {clave: numeros, "texto": texto}), ""


def es_frase_adicional(plano: str) -> bool:
    """Afirma u ordena un adicional para guías/transportes concretos."""
    # «Agrega la observación … ADICIONAL … a las guías …» es una observación
    # literal con su propio camino (VIAJE_AGREGAR_OBSERVACION), no una orden
    # de adicional a separar.
    return bool(_MENCION_ADICIONAL.search(plano) and _NUMERO_ENTIDAD_ADICIONAL.search(plano)
                and not _PREGUNTA_ADICIONAL.match(plano) and not re.search(r"\bOBSERVACION(?:ES)?\b", plano))


def _intencion_adicional_guias(original: str, plano: str) -> Intencion | None:
    return _adicional_guias(original, plano)[0]


ACCION_INVESTIGAR_REVISION = "INVESTIGAR_REVISION"
_GUIA_INVESTIGACION = re.compile(r"\bGUIA\s+(?:N[°O]?\s*)?(?P<guia>\d{3,12})\b")
_VERBO_INVESTIGAR = re.compile(r"\b(?:INVESTIGA(?:R)?|BUSCA(?:R)?|AVERIGUA(?:R)?)\b")
# Corregir obra o destino con el resultado de la investigación
# inmediatamente anterior: "corrige el nombre de la obra de la guía N usando
# el nombre completo que acabas de identificar", "corrige el destino de la
# guía N usando la dirección que acabas de identificar". Va antes que la
# investigación y que la asignación explícita ("... A <valor>").
ACCION_DESDE_INVESTIGACION = "CORRECCION_DESDE_INVESTIGACION_PREVIA"
ACCION_OBRA_DESDE_INVESTIGACION = ACCION_DESDE_INVESTIGACION  # compatibilidad
_VERBO_CORREGIR = re.compile(
    r"^(?:CORRIGE|CORREGIR|CAMBIA|CAMBIAR|ACTUALIZA|ACTUALIZAR|ASIGNA|ASIGNAR|APLICA|APLICAR|"
    r"REEMPLAZA|REEMPLAZAR|USA|USAR|REGISTRA|REGISTRAR)\b")
_MENCION_OBRA = re.compile(r"\bOBRA\b")
_MENCION_DESTINO = re.compile(r"\b(?:DESTINO|DIRECCION)\b")
_REFERENCIA_INVESTIGACION = re.compile(
    r"\b(?:ACABAS?\s+DE\s+(?:IDENTIFICAR|ENCONTRAR|INVESTIGAR|PROPONER|OBTENER|DETERMINAR)"
    r"|(?:QUE|LO\s+QUE)\s+(?:IDENTIFICASTE|ENCONTRASTE|PROPUSISTE|INVESTIGASTE|DETERMINASTE)"
    r"|PROPUESTA\s+(?:ANTERIOR|DE\s+LA\s+INVESTIGACION|QUE\s+(?:ME\s+)?DISTE))\b")
# Una investigación sólo es "inmediatamente anterior" mientras es reciente.
VIGENCIA_INVESTIGACION = timedelta(minutes=30)
_NIVELES_PROPUESTA_REUTILIZABLE = {"PROPUESTA_RESOLUBLE", "DOCUMENTAL_CONVERGENTE"}


def _intencion_desde_investigacion(plano: str) -> Intencion | None:
    obra, destino = bool(_MENCION_OBRA.search(plano)), bool(_MENCION_DESTINO.search(plano))
    if not (_VERBO_CORREGIR.match(plano) and (obra or destino) and _REFERENCIA_INVESTIGACION.search(plano)):
        return None
    guia = _GUIA_INVESTIGACION.search(plano)
    # Nombra obra Y destino a la vez: no se adivina cuál corregir.
    campo = "" if obra and destino else "obra_destino" if obra else "despachar_a_crudo"
    return Intencion(ACCION_DESDE_INVESTIGACION,
                     {"numero_guia": guia.group("guia") if guia else "", "campo": campo})


# Resolver el destino con una CONFIRMACIÓN HUMANA previa de otra guía del mismo
# contexto: "resuelve el destino de la guía N con el destino ya confirmado".
# Nunca búsqueda externa; ver `atlas_core.destino_confirmacion_previa`.
ACCION_DESTINO_CONFIRMADO_PREVIO = "DESTINO_DESDE_CONFIRMACION_PREVIA"
_VERBO_DESTINO_PREVIO = re.compile(
    r"^(?:RESUELVE|RESOLVER|CORRIGE|CORREGIR|ASIGNA|ASIGNAR|USA|USAR|APLICA|APLICAR|COMPLETA|COMPLETAR|"
    r"REGISTRA|REGISTRAR|PROPON|PROPONE|PROPONER)\b")
_REFERENCIA_CONFIRMACION_PREVIA = re.compile(
    r"\b(?:YA\s+)?CONFIRMAD[OA]S?\b|\bCONFIRMACION\s+(?:HUMANA|PREVIA|ANTERIOR)\b|\bEVIDENCIA\s+INTERNA\b")


def _intencion_destino_confirmado_previo(plano: str) -> Intencion | None:
    guia = _GUIA_INVESTIGACION.search(plano)
    if not (guia and _VERBO_DESTINO_PREVIO.match(plano) and _MENCION_DESTINO.search(plano)
            and not _MENCION_OBRA.search(plano.replace("MISMA OBRA", ""))
            and _REFERENCIA_CONFIRMACION_PREVIA.search(plano)):
        return None
    return Intencion(ACCION_DESTINO_CONFIRMADO_PREVIO, {"numero_guia": guia.group("guia")})


def _intencion_investigar_revision(plano: str) -> Intencion | None:
    """Reconoce investigación consultiva; nunca es una acción del catálogo.
    Sólo un verbo de investigación o un pedido explícito de "nombre/dirección
    completa" la activan: mencionar el destino ("el destino de la guía N es
    X", "¿cuál es el destino de la guía N?") nunca es investigar."""
    pide_nombre = bool(re.search(r"\bNOMBRE\s+COMPLETO\b.*\bOBRA\b|\bOBRA\b.*\bNOMBRE\s+COMPLETO\b", plano))
    pide_direccion_completa = bool(re.search(r"\bDIRECCION\s+COMPLETA\b", plano))
    pide_direccion = pide_direccion_completa or bool(re.search(r"\bDESTINO\b", plano))
    guia = _GUIA_INVESTIGACION.search(plano)
    investigacion = bool(_VERBO_INVESTIGAR.search(plano)) or pide_nombre or pide_direccion_completa
    # "busca la obra X" sigue siendo la consulta de catálogo ya existente.
    if not investigacion or (not guia and not re.search(r"\bESTA\s+(?:OBRA|DIRECCION)\b", plano)):
        return None
    if pide_nombre and pide_direccion:
        campos = ("obra_destino", "despachar_a_crudo")
    elif pide_nombre or (re.search(r"\bOBRA\b", plano) and not pide_direccion):
        campos = ("obra_destino",)
    elif pide_direccion and not re.search(r"\bOBRA\b", plano):
        campos = ("despachar_a_crudo",)
    else:
        campos = ("obra_destino", "despachar_a_crudo")
    return Intencion(ACCION_INVESTIGAR_REVISION,
                     {"numero_guia": guia.group("guia") if guia else "", "campos": campos})


def _consulta_catalogo_choferes(plano: str) -> dict[str, str] | None:
    """Parámetros de CHOFER_CONSULTAR si la pregunta es sobre el CATÁLOGO de
    choferes; None si no (p. ej. "¿cuántos choferes trabajaron?", que se
    responde sobre viajes)."""
    sin_viajes = bool(_SIN_VIAJES.search(plano))
    con_viajes = not sin_viajes and bool(_CON_VIAJES.search(plano))
    if not (_MARCA_CATALOGO_CHOFERES.search(plano) or sin_viajes or con_viajes) or _OTRA_ENTIDAD.search(plano):
        return None
    if not _PALABRA_CHOFER.search(plano) and not _MARCA_CATALOGO_CHOFERES.search(plano):
        return None  # "¿cuántos tienen viajes?" sin decir de quién: no se asume
    parametros = {
        "estado": "INACTIVO" if re.search(r"\bINACTIV", plano) else "ACTIVO" if re.search(r"\bACTIV", plano) else "TODOS",
    }
    if sin_viajes or con_viajes:
        parametros["viajes"] = "SIN" if sin_viajes else "CON"
        parametros.update(_periodo_documental(plano))
    return parametros


def _periodo_documental(plano: str) -> dict[str, str]:
    """Mismo intérprete de período que las consultas sobre viajes."""
    from datetime import date
    from atlas_core.consultas_atlas import resolver_periodo
    from atlas_core.interpretador_consultas import _filtros_periodo

    filtros = _filtros_periodo(plano)
    if "fecha_desde" in filtros:
        return {"fecha_desde": filtros["fecha_desde"], "fecha_hasta": filtros["fecha_hasta"]}
    if "periodo" in filtros:
        dias = int(filtros["dias"]) if filtros.get("dias") else None
        desde, hasta = resolver_periodo(filtros["periodo"], hoy=date.today(), dias=dias)
        return {"fecha_desde": desde.isoformat(), "fecha_hasta": hasta.isoformat()}
    return {}


def _intencion_estado_lote(original: str, plano: str) -> Intencion | None:
    """Cambio de estado de VARIOS choferes; None si la orden nombra a uno
    solo (sigue el camino individual de siempre). "Sin viajes" es el grupo
    del catálogo sin viajes registrados (la misma lectura de B1), nunca la
    antigüedad de "más de N días sin cargar"."""
    for patron in (_LOTE_ESTADO_A, _LOTE_ESTADO_B, _LOTE_ESTADO_C):
        m = patron.match(plano)
        if not m:
            continue
        activo = m.group(1) in {"ACTIVA", "REACTIVA"} if patron is _LOTE_ESTADO_C else m.group(1) is None
        inicio, fin = m.span("lista")
        lista_plano, lista_original = plano[inicio:fin], original[inicio:fin]
        prefijo = _LOTE_PREFIJO.match(lista_plano)
        cantidad = {}
        if prefijo:
            if prefijo.group("n"):
                cantidad = {"cantidad": int(prefijo.group("n"))}
            lista_plano, lista_original = lista_plano[prefijo.start("resto"):], lista_original[prefijo.start("resto"):]
            if _LOTE_GRUPO_SIN_VIAJES.match(lista_plano.strip()):
                return Intencion("CHOFER_CAMBIAR_ESTADO_LOTE", {"activo": activo},
                                 lote={"grupo": "SIN_VIAJES", **cantidad})
            if re.match(r"^(?:CON|QUE|DE|DEL|CUYOS?|SIN)\b", lista_plano.strip()):
                # Otro criterio ("con más de 45 días sin cargar"...): no se infiere.
                return Intencion("CHOFER_CAMBIAR_ESTADO_LOTE", {"activo": activo},
                                 lote={"grupo": "NO_SOPORTADO"})
        partes, posicion = [], 0
        for separador in [*_LOTE_SEPARADOR.finditer(lista_plano), None]:
            corte = separador.start() if separador else len(lista_plano)
            parte = lista_original[posicion:corte].strip(" .:")
            if parte:
                partes.append(parte)
            posicion = separador.end() if separador else corte
        if len(partes) < 2 and not prefijo:
            return None
        return Intencion("CHOFER_CAMBIAR_ESTADO_LOTE", {"activo": activo}, lote={"nombres": partes, **cantidad})
    return None


def _intencion_fecha_guia(texto: str, original: str, plano: str) -> Intencion | None:
    if _VERBO_LECTURA.match(plano):
        return None
    if _FECHA_VARIAS_GUIAS.search(plano) and len(set(_NUMERO_GUIA.findall(plano))) >= 2:
        raise ErrorContratoInterpretacion(
            "La instrucción de fecha nombra más de una guía. Corrige la fecha de una guía por instrucción, "
            "por ejemplo «La fecha de emisión de la guía 482492 es 19-10-2026». No se corrigió nada.")
    for patron in _FECHA_GUIA:
        m = patron.match(plano)
        if m:
            return Intencion("DOCUMENTO_CORREGIR_CAMPO", {
                "numero_guia": m.group("guia"), "campo": "fecha",
                "valor": _fecha_emision_declarada(original[m.start("fecha"):m.end("fecha")]),
                "referencia": " ".join(str(texto).split())[:500]})
    return None


def interpretar_determinista(texto: str) -> Intencion | None:
    """Sólo patrones de alta certeza; ante la duda devuelve None."""
    from atlas_core.operaciones_conversacionales import _interpretar
    original, plano = _limpio(texto)
    if not plano:
        return None
    from atlas_core.intenciones_equipo_operacional import interpretar_error_equipo
    equipo = interpretar_error_equipo(texto)
    if equipo and equipo.parametros.get("campo_declarado"):
        return Intencion(equipo.accion, {k: v for k, v in equipo.parametros.items()
                                        if k not in {"campo_declarado", "patente_declarada"}},
                         campo_error_equipo=equipo.parametros["campo_declarado"],
                         patente_error_equipo=equipo.parametros["patente_declarada"])
    if re.search(r"\bERROR\b", plano) and re.search(r"\bPATENTE\b", plano) and re.search(r"\bGUIA\b", plano):
        raise ErrorContratoInterpretacion(
            "Indica una sola guia, tipo de vehiculo y patente en una declaracion explicita de error documental u OCR. No se cambio nada.")
    separacion = _intencion_separar_viaje(plano)
    if separacion is not None:
        return separacion
    retencion = intencion_retencion(texto)
    if retencion is not None:
        return retencion
    m = _DESTRUCTIVA.match(plano)
    if m:
        resto = m.group("resto")
        accion = ("EVIDENCIA_ELIMINAR" if re.search(r"EVIDENCIA|FOTO|IMAGEN|DOCUMENTO", resto)
                  else "HISTORIAL_ELIMINAR" if re.search(r"HISTORIAL|AUDITORIA|REGISTRO", resto) else "ENTIDAD_ELIMINAR")
        return Intencion(accion)
    adicional = _intencion_adicional_guias(original, plano)
    if adicional is not None:
        return adicional
    observacion = _intencion_observacion_lote(texto, original, plano)
    if observacion is not None:
        return observacion
    lote = _intencion_estado_lote(original, plano)
    if lote is not None:
        return lote
    for patron in (_ESTADO_A, _ESTADO_B, _ESTADO_C):
        m = patron.match(plano)
        if m:
            activo = m.group(1) in {"ACTIVA", "REACTIVA"} if patron is _ESTADO_C else m.group(1) is None
            return Intencion("CHOFER_CAMBIAR_ESTADO", {"activo": activo},
                             {"chofer": original[m.start("chofer"):m.end("chofer")]})
    m = _TRANSPORTE.search(plano)
    if m:
        return Intencion("TRANSPORTE_REVALIDAR", {"numero_transporte": m.group("n")})
    reutilizacion = _intencion_desde_investigacion(plano)
    if reutilizacion is not None:
        return reutilizacion
    confirmado_previo = _intencion_destino_confirmado_previo(plano)
    if confirmado_previo is not None:
        return confirmado_previo
    investigacion = _intencion_investigar_revision(plano)
    if investigacion is not None:
        return investigacion
    es_pregunta = str(texto or "").strip().endswith("?") or str(texto or "").strip().startswith("¿")
    if not es_pregunta and _MISMO_VIAJE.search(plano) and not _NEGACION_MISMO_VIAJE.search(plano):
        guias = list(dict.fromkeys(_NUMERO_GUIA.findall(plano)))
        if len(guias) >= 2:
            return Intencion("VIAJE_AGRUPAR_GUIAS", {"guias": guias})
    if not es_pregunta:
        fecha = _intencion_fecha_guia(texto, original, plano)
        if fecha is not None:
            return fecha
        for patron in _CHOFER_GUIA:
            m = patron.match(plano)
            if m:
                return Intencion(ACCION_CHOFER_OPERACIONAL, {
                    "numero_guia": m.group("guia"), "referencia": " ".join(str(texto).split())[:500]},
                    {"chofer": original[m.start("chofer"):m.end("chofer")].strip(" ,:")})
        for patron in _CLIENTE_GUIA:
            m = patron.match(plano)
            if m:
                # Mismo camino que "Corrige el cliente de la guía N a X": valor
                # humano tal cual, sin resolver ni crear clientes del catálogo.
                return Intencion("DOCUMENTO_CORREGIR_CAMPO", {
                    "numero_guia": m.group("guia"), "campo": "cliente",
                    "valor": " ".join(original[m.start("cliente"):m.end("cliente")].split()).strip(" ,:"),
                    "referencia": " ".join(str(texto).split())[:500]})
        for patron in _TRANSPORTE_GUIA:
            m = patron.match(plano)
            if m:
                # El número tal como se escribió; se lleva a su forma canónica
                # (ceros iniciales) al validarlo, con su explicación si no vale.
                return Intencion("DOCUMENTO_CORREGIR_CAMPO", {
                    "numero_guia": m.group("guia"), "campo": "numero_transporte",
                    "valor": re.sub(r"[\s.\-]", "", original[m.start("v"):m.end("v")]).strip(" ,:"),
                    "referencia": " ".join(str(texto).split())[:500]})
        natural = _intencion_campo_natural(texto, plano)
        if natural is not None:
            return natural
        for patron in _PLANTA_GUIA:
            m = patron.match(plano)
            if m:
                return Intencion("DECISION_APLICAR", {"accion_decision": "SELECCIONAR_OTRA_PLANTA"},
                                 {"guia_origen": m.group("guia"),
                                  "planta": " ".join(original[m.start("v"):m.end("v")].split()).strip(" ,:.")})
        for patron in _PESO_GUIA:
            m = patron.match(plano)
            if m:
                # La instrucción humana queda también en el ledger de la decisión.
                return Intencion("DOCUMENTO_CORREGIR_CAMPO", {
                    "numero_guia": m.group("guia"), "campo": "peso_kg",
                    "valor": _peso_kg_declarado(original[m.start("peso"):m.end("peso")].strip()),
                    "referencia": " ".join(str(texto).split())[:500]})
        for patron in _FOLIO_GUIA_CORREGIR:
            m = patron.match(plano)
            if m:
                # El documento exacto se resuelve después contra el dataset
                # (`_archivo_unico_de_guia`); la acción valida el patrón.
                return Intencion("DOCUMENTO_CORREGIR_NUMERO_GUIA", {
                    "numero_guia": m.group("guia"), "numero_guia_corregido": m.group("folio"),
                    "referencia": " ".join(str(texto).split())[:500]})
        m = _MATERIAL_RECUPERAR.match(plano)
        if m:
            return Intencion("DOCUMENTO_RECUPERAR_MATERIAL", {
                "numero_guia": m.group("guia"), "referencia": " ".join(str(texto).split())[:500]})
        # Sólo el material interpreta saltos como separadores de descripciones.
        from atlas_core.campos_documentales import normalizar_material
        try:
            original_material, plano_material = _limpio(normalizar_material(texto))
        except ValueError:
            if re.search(r"\bMATERIAL(?:ES)?\b", plano):
                raise ErrorContratoInterpretacion("El material contiene caracteres de control. No se corrigió nada.")
            original_material, plano_material = original, plano
        material = _intencion_material_guia(texto, original_material, plano_material)
        if material is not None:
            return material
        for patron in _COORDENADA_DESTINO:
            m = patron.match(plano)
            if m:
                return Intencion("DESTINO_CONFIRMAR_COORDENADA",
                                 {"latitud": float(m.group("lat").replace(" ", "")),
                                  "longitud": float(m.group("lon").replace(" ", ""))},
                                 {"destino": original[m.start("destino"):m.end("destino")].strip(" ,:")})
        for patron in _OBRA_GUIA:
            m = patron.match(plano)
            if m:
                return Intencion("DOCUMENTO_ASIGNAR_OBRA", {"numero_guia": m.group("guia")},
                                 {"obra": original[m.start("obra"):m.end("obra")].strip(" ,:")})
        m = _OBRA_CATALOGO_CORREGIR.match(plano)
        if m and "GUIA" not in m.group("actual"):
            return Intencion("OBRA_CORREGIR", {
                "nombre_canonico": original[m.start("nueva"):m.end("nueva")].strip(" ,:")},
                {"obra": original[m.start("actual"):m.end("actual")].strip(" ,:")})
        m = _OBRA_CATALOGO_REGISTRAR.match(plano)
        if m:
            menciones = {}
            if m.group("cliente"):
                menciones["cliente"] = original[m.start("cliente"):m.end("cliente")].strip(" ,:")
            return Intencion("OBRA_REGISTRAR", {
                "nombre_obra": original[m.start("obra"):m.end("obra")].strip(" ,:")}, menciones)
    for patron in _DESTINO_GUIA:
        m = patron.match(plano)
        if m:
            direccion = original[m.start("dir"):m.end("dir")].strip(" ,")
            comuna_match = _COMUNA_EXPLICITA.match(_plano(direccion))
            if comuna_match:
                comuna = direccion[comuna_match.start("comuna"):comuna_match.end("comuna")].strip()
                direccion = direccion[:comuna_match.end("dir")].strip(" ,")
            elif "," in direccion:
                direccion, comuna = (v.strip() for v in direccion.rsplit(",", 1))
            else:
                comuna = ""
            return Intencion("DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL", {
                "numero_guia": m.group("guia"), "direccion": direccion, "comuna": comuna})
    m = _DOCUMENTO.match(plano)
    if m:
        return Intencion("DOCUMENTO_CORREGIR_CAMPO", {
            "numero_guia": m.group("guia"), "campo": _CAMPOS_DOC[m.group("campo")],
            "valor": original[m.start("valor"):m.end("valor")].strip()})
    m = _LECTURA_OBRAS.match(plano)
    if m:
        nombre = original[m.start("nombre"):m.end("nombre")].strip()
        return Intencion("OBRA_CONSULTAR", {"nombre": nombre} if nombre else {})
    if _VERBO_LECTURA.match(plano) or str(texto or "").strip().endswith("?"):
        m = _INACTIVIDAD_CHOFERES.search(plano)
        if m and not (_OTRA_ENTIDAD.search(plano) and not _PALABRA_CHOFER.search(plano)):
            return Intencion("CHOFER_CONSULTAR", {"dias_sin_actividad": int(m.group("n")),
                                                  "detalle": not re.match(r"^CUANT[OA]S\b", plano)})
        for patron in _ESTADO_INDIVIDUAL:
            m = patron.match(plano)
            if m and not _MENCION_GENERAL.search(m.group("chofer")):
                return Intencion("CHOFER_CONSULTAR", {},
                                 {"chofer": original[m.start("chofer"):m.end("chofer")].strip(" ,:")})
        consulta_choferes = _consulta_catalogo_choferes(plano)
        if consulta_choferes is not None:
            return Intencion("CHOFER_CONSULTAR", consulta_choferes)
        m = _LECTURA_DECISIONES.search(plano)
        if m and not _NO_ES_DECISION.search(plano):
            return Intencion("DECISION_CONSULTAR", {"numero_guia": m.group("guia")} if m.group("guia") else {})
        return None
    if re.search(r"\b(?:DESTINOS?|DIRECCION(?:ES)?)\b", plano):
        # Caso real 0000373648: «el destino del viaje T es X» no es «chofer usa patente».
        return None
    asociacion = _interpretar(texto)
    if asociacion:
        tipo, chofer, patente = asociacion
        return Intencion("CHOFER_ASIGNAR_VEHICULO", {"patente": patente}, {"chofer": chofer},
                         tipo_vehiculo_declarado=tipo)
    return None


# --------------------------------------------------------------- modelo (opcional)


class ProveedorInterpretacionAcciones(Protocol):
    """Traduce texto a {accion, parametros, menciones}. Recibe el contrato
    público para elegir; su salida SIEMPRE se valida después."""

    def interpretar(self, texto: str, contrato: list[dict]) -> Mapping[str, object] | None: ...


class ErrorContratoInterpretacion(ValueError):
    pass


# mención -> parámetro de la acción que resuelve (nunca se pasa cruda).
_MENCIONES_PERMITIDAS = {"chofer": "chofer", "guia_destino": "decision_id", "obra": "obra_id",
                         "destino": "destino_id", "cliente": "cliente_id",
                         "guia_origen": "decision_id", "planta": "planta_id_elegida"}
_SOSPECHOSO = re.compile(
    r"(^[A-Za-z]:[\\/])|(\.\.[\\/])|(^[\\/])|(\\\\)|[;|&`$<>{}]|"
    r"\b(?:rm|del|rmdir|powershell|cmd|bash|sh|python|py|pip|import|exec|eval|subprocess|os\.system|"
    r"open|drop|select|insert|update|delete|curl|wget)\b\s*[\-(/\\*.]|\w+\.\w+\s*\(|\.(?:py|ps1|bat|exe|sh|json|csv)\b",
    re.I,
)


def _guardia_valor(nombre: str, valor: object) -> None:
    valores = valor if isinstance(valor, list) else [valor]
    for v in valores:
        if isinstance(v, bool) or isinstance(v, (int, float)):
            continue
        if not isinstance(v, str):
            raise ErrorContratoInterpretacion(f"{nombre}: tipo de valor no permitido")
        if _SOSPECHOSO.search(v):
            raise ErrorContratoInterpretacion(f"{nombre}: el valor parece una ruta, comando o código")


def validar_intencion(intencion: Intencion) -> Intencion:
    """Contrato común (determinista o modelo) ANTES de llegar al ejecutor."""
    definicion = ACCIONES.get(intencion.accion)
    if definicion is None:
        raise ErrorContratoInterpretacion("acción fuera del catálogo canónico")
    esquema = _esquema(definicion)
    fuera = sorted(set(intencion.parametros) - set(esquema))
    if fuera:
        raise ErrorContratoInterpretacion(f"parámetros fuera del esquema: {', '.join(fuera)}")
    if set(intencion.menciones) - set(_MENCIONES_PERMITIDAS):
        raise ErrorContratoInterpretacion("mención no permitida")
    for mencion in intencion.menciones:
        if _MENCIONES_PERMITIDAS[mencion] not in esquema:
            raise ErrorContratoInterpretacion(f"la acción no admite la mención {mencion}")
    for nombre, valor in {**intencion.parametros, **intencion.menciones}.items():
        # El simbolo monetario ante un importe es texto documental, no shell.
        # Validar una copia; conservar intacta la observacion que se persistira.
        validable = valor
        if intencion.accion == "VIAJE_AGREGAR_OBSERVACION" and nombre == "texto" and isinstance(valor, str):
            validable = re.sub(r"\$(?=\s*\d)", "", valor)
        # La barra separa descripciones de material; el resto de la guardia
        # contra rutas y comandos permanece vigente.
        if (intencion.accion == "DOCUMENTO_CORREGIR_CAMPO"
                and intencion.parametros.get("campo") == "descripcion_material"
                and nombre in {"valor", "referencia"} and isinstance(validable, str)):
            validable = validable.replace("|", " ")
        _guardia_valor(nombre, validable)
    return intencion


def intencion_desde_modelo(propuesta: object) -> Intencion:
    if not isinstance(propuesta, Mapping):
        raise ErrorContratoInterpretacion("la propuesta del modelo no es un objeto")
    if set(propuesta) - {"accion", "parametros", "menciones"}:
        raise ErrorContratoInterpretacion("la propuesta del modelo trae claves fuera del contrato")
    accion = propuesta.get("accion")
    parametros = propuesta.get("parametros") or {}
    menciones = propuesta.get("menciones") or {}
    if not isinstance(accion, str) or not isinstance(parametros, Mapping) or not isinstance(menciones, Mapping):
        raise ErrorContratoInterpretacion("propuesta del modelo con tipos inválidos")
    if not all(isinstance(v, str) for v in menciones.values()):
        raise ErrorContratoInterpretacion("menciones deben ser texto")
    return validar_intencion(Intencion(accion.strip().upper(), dict(parametros), dict(menciones), fuente="MODELO"))


# --------------------------------------------------------------- resolución de entidades


def _candidatos_chofer(choferes: Mapping[str, dict], mencion: str) -> list[dict]:
    from atlas_core.catalogos import rut_canonico_de_registro_chofer
    from atlas_core.convergencia_identidad_conocida import _candidatos_contextuales_chofer
    return [{"chofer": clave, "nombre": str(r.get("nombre", "")), "rut": rut_canonico_de_registro_chofer(clave, r) or "",
             "activo": r.get("activo", True) is True}
            for clave, r in _candidatos_contextuales_chofer(choferes, mencion)]


def resolver_chofer(choferes: Mapping[str, dict], mencion: str, *, incluir_inactivos: bool) -> dict:
    """{'estado': RESUELTO|AMBIGUO|DESCONOCIDO, 'chofer', 'nombre', 'candidatos'}"""
    from atlas_core.catalogos import normalizar_rut
    from atlas_core.convergencia_identidad_conocida import resolver_identidad_nominal_fuerte_chofer
    from atlas_core.validadores import EstadoValidacion, validar_rut_chileno
    vista = {k: ({**r, "activo": True} if incluir_inactivos else r) for k, r in choferes.items() if isinstance(r, dict)}
    if validar_rut_chileno(mencion).estado == EstadoValidacion.VALIDO:
        buscado = normalizar_rut(mencion)
        claves = [k for k, r in vista.items() if r.get("activo", True) is True
                  and buscado in {normalizar_rut(k), normalizar_rut(str(r.get("rut", "")))}]
        if len(claves) == 1:
            return {"estado": "RESUELTO", "chofer": claves[0], "nombre": str(vista[claves[0]].get("nombre", ""))}
    identidad = resolver_identidad_nominal_fuerte_chofer(nombre_documental=mencion, rut_documental="", choferes=vista)
    if identidad.resultado == "RESUELTO" and identidad.identificador:
        return {"estado": "RESUELTO", "chofer": identidad.identificador, "nombre": identidad.nombre_canonico or ""}
    candidatos = _candidatos_chofer(vista, mencion)
    for c in candidatos:
        c["activo"] = choferes.get(c["chofer"], {}).get("activo", True) is True
    return {"estado": "AMBIGUO" if len(candidatos) > 1 else "DESCONOCIDO", "candidatos": candidatos}


def resolver_decision_destino(decisiones: list[Mapping[str, object]], guia: str) -> tuple[str, str]:
    """(decision_id, "") si la guía tiene EXACTAMENTE una revisión de destino
    pendiente que admite REGISTRAR_DIRECCION (misma tarjeta que Revisión);
    si no, ("", mensaje de aclaración). Nunca crea ni adivina una decisión."""
    candidatas = [
        d for d in decisiones
        if str((d.get("documento") or {}).get("numero_guia", "")).strip() == guia
        and d.get("tipo") == "DESTINO_NO_RESUELTO" and d.get("estado", "PENDIENTE") == "PENDIENTE"
        and "REGISTRAR_DIRECCION" in (d.get("acciones_permitidas") or [])
    ]
    if len(candidatas) == 1:
        return str(candidatas[0]["decision_id"]), ""
    if len(candidatas) > 1:
        archivos = ", ".join(str((d.get("documento") or {}).get("archivo", "")) for d in candidatas)
        return "", (f"La guía {guia} tiene más de una revisión de destino pendiente ({archivos}); "
                    "resuélvela desde Revisión de Atlas.")
    return "", (f"La guía {guia} no tiene una revisión de destino pendiente en la bandeja. Si el destino "
                "de un viaje ya calculado está mal, usa «Corregir destino» en la Logística del viaje.")


def resolver_planta(plantas: list, mencion: str) -> dict:
    """{'estado': RESUELTO|AMBIGUO|DESCONOCIDO, 'planta_id', 'nombre', 'candidatos'}.
    Sólo plantas CONFIRMADAS y ACTIVAS del catálogo: coincidencia exacta del
    nombre normalizado o, si no la hay, de la comuna cuando una sola planta
    está en ella («Colina» -> AZA COLINA). Nunca crea ni elige entre varias."""
    from atlas_core.catalogo_plantas import normalizar_nombre_planta
    clave = normalizar_nombre_planta(mencion)
    vigentes = [p for p in plantas if p.estado_calidad == "CONFIRMADA" and p.estado_vigencia == "ACTIVA"]
    exactas = [p for p in vigentes if clave and normalizar_nombre_planta(p.nombre) == clave]
    if not exactas:
        exactas = [p for p in vigentes if clave and normalizar_nombre_planta(p.comuna) == clave]
    if len(exactas) == 1:
        return {"estado": "RESUELTO", "planta_id": exactas[0].planta_id, "nombre": exactas[0].nombre}
    return {"estado": "AMBIGUO" if exactas else "DESCONOCIDO",
            "candidatos": [{"nombre": p.nombre} for p in (exactas or vigentes)][:10]}


def resolver_decision_origen(decisiones: list[Mapping[str, object]], guia: str) -> tuple[Mapping[str, object] | None, str]:
    """(decisión, "") si la guía tiene EXACTAMENTE una revisión de origen
    pendiente que admite elegir planta; si no, (None, aclaración)."""
    candidatas = [
        d for d in decisiones
        if str((d.get("documento") or {}).get("numero_guia", "")).strip() == guia
        and d.get("tipo") == "ORIGEN_NO_CONFIRMADO" and d.get("estado", "PENDIENTE") == "PENDIENTE"
        and "SELECCIONAR_OTRA_PLANTA" in (d.get("acciones_permitidas") or [])
    ]
    if len(candidatas) == 1:
        return candidatas[0], ""
    if len(candidatas) > 1:
        return None, (f"La guía {guia} tiene más de una revisión de origen pendiente; resuélvela desde "
                      "Revisión de Atlas. No se corrigió nada.")
    return None, ""


def _clave_obra(nombre: str) -> str:
    """Clave de comparación de obras de resolver_obra (LTDA = LIMITADA)."""
    from atlas_core.catalogo_obras_destinos import normalizar_nombre_obra
    return re.sub(r"\bLTDA\b", "LIMITADA", normalizar_nombre_obra(nombre))


def _abreviatura_de(corta: str, larga: str) -> bool:
    """`corta` abrevia `larga` por prefijo (BOD -> BODEGA). Sólo palabras
    alfabéticas de al menos 3 letras: los números nunca se abrevian."""
    return (corta.isalpha() and larga.isalpha() and 3 <= len(corta) < len(larga)
            and larga.startswith(corta))


def obra_equivale_por_abreviatura(a: str, b: str) -> bool:
    """Caso real 492040: «SODIMAC SA RENCA BODEGA 721» (dicho por Javier) y
    «SODIMAC SA RENCA BOD 721» (catálogo) son la misma obra escrita con y sin
    abreviatura. Misma cantidad de palabras, cada palabra distinta es una
    abreviatura por prefijo de la otra y toda palabra con dígitos es idéntica
    (BOD 721 nunca equivale a BOD 209). No es fuzzy: no tolera letras
    cambiadas, palabras faltantes ni números distintos."""
    ta, tb = _clave_obra(a).split(), _clave_obra(b).split()
    if not ta or len(ta) != len(tb) or ta == tb:
        return False
    return all(x == y or _abreviatura_de(x, y) or _abreviatura_de(y, x) for x, y in zip(ta, tb))


def _obras_equivalentes_del_cliente(obras: list, nombre: str, cliente_id: str) -> list:
    """Obras vigentes del cliente cuyo nombre canónico o alias equivale a
    `nombre` por abreviatura. Nunca cruza clientes."""
    if not cliente_id or not str(nombre or "").strip():
        return []
    return [o for o in obras
            if o.estado_vigencia == "ACTIVO" and o.estado not in {"RECHAZADA", "INACTIVA"}
            and str(o.cliente_id or "") == cliente_id
            and any(obra_equivale_por_abreviatura(nombre, x) for x in (o.nombre_canonico, *o.aliases_documentales))]


def resolver_obra(obras: list, mencion: str, cliente_id: str = "") -> dict:
    """{'estado': RESUELTO|AMBIGUO|DESCONOCIDO, 'obra_id', 'nombre', 'candidatos'}.
    Primero coincidencia exacta normalizada con el nombre canónico o un alias
    de una obra vigente (LTDA y LIMITADA son la misma forma jurídica). Sólo
    si no hay ninguna exacta y se conoce el cliente de la guía, se acepta la
    misma obra escrita con abreviaturas (`obra_equivale_por_abreviatura`)
    entre las obras de ESE cliente, y únicamente si es una sola. Nunca crea
    obra ni adivina entre varias."""
    from atlas_core.catalogo_obras_destinos import normalizar_nombre_obra as _normalizar

    def normalizar_nombre_obra(nombre: str) -> str:
        return re.sub(r"\bLTDA\b", "LIMITADA", _normalizar(nombre))

    clave = normalizar_nombre_obra(mencion)
    vigentes = [o for o in obras if o.estado_vigencia == "ACTIVO" and o.estado not in {"RECHAZADA", "INACTIVA"}]
    exactas = [o for o in vigentes
               if clave and clave in {normalizar_nombre_obra(x) for x in (o.nombre_canonico, *o.aliases_documentales)}]
    if len(exactas) == 1:
        return {"estado": "RESUELTO", "obra_id": exactas[0].obra_id, "nombre": exactas[0].nombre_canonico}
    if not exactas:
        equivalentes = _obras_equivalentes_del_cliente(vigentes, mencion, cliente_id)
        if len(equivalentes) == 1:
            return {"estado": "RESUELTO", "obra_id": equivalentes[0].obra_id,
                    "nombre": equivalentes[0].nombre_canonico, "equivalencia": "ABREVIATURA"}
        if len(equivalentes) > 1:
            return {"estado": "AMBIGUO",
                    "candidatos": [{"obra_id": o.obra_id, "nombre": o.nombre_canonico} for o in equivalentes[:10]]}
    parecidas = exactas or [o for o in vigentes if clave and (clave in normalizar_nombre_obra(o.nombre_canonico)
                                                              or normalizar_nombre_obra(o.nombre_canonico) in clave)]
    return {"estado": "AMBIGUO" if len(exactas) > 1 else "DESCONOCIDO",
            "candidatos": [{"obra_id": o.obra_id, "nombre": o.nombre_canonico} for o in parecidas[:10]]}


def resolver_cliente(clientes: list, mencion: str) -> dict:
    """Resuelve sólo identidad canónica/alias activa; nunca crea clientes."""
    from atlas_core.catalogo_clientes import normalizar_nombre_cliente
    clave = normalizar_nombre_cliente(mencion)
    activos = [c for c in clientes if c.estado_vigencia == "ACTIVO"]
    exactos = [c for c in activos if clave and clave in {
        normalizar_nombre_cliente(x) for x in (c.razon_social, c.nombre_comercial, *c.aliases) if x}]
    parecidos = exactos or [c for c in activos if clave and (
        clave in normalizar_nombre_cliente(c.razon_social)
        or normalizar_nombre_cliente(c.razon_social) in clave)]
    if len(exactos) == 1:
        return {"estado": "RESUELTO", "cliente_id": exactos[0].cliente_id, "nombre": exactos[0].razon_social}
    return {"estado": "AMBIGUO" if len(exactos) > 1 else "DESCONOCIDO",
            "candidatos": [{"nombre": c.razon_social} for c in parecidos[:10]]}


def resolver_destino(destinos: list, mencion: str) -> dict:
    """{'estado': RESUELTO|AMBIGUO|DESCONOCIDO, 'destino_id', 'direccion', 'candidatos'}.
    Sólo coincidencia exacta normalizada con dirección, nombre o alias de un
    destino ACTIVO existente; nunca crea destinos ni elige entre varios."""
    from atlas_core.catalogo_destinos import normalizar_nombre_destino
    clave = normalizar_nombre_destino(mencion)
    activos = [d for d in destinos if d.estado_vigencia == "ACTIVO"]
    exactos = [d for d in activos if clave and clave in {
        normalizar_nombre_destino(t) for t in (d.direccion, d.nombre_destino, *d.aliases) if t}]
    if len(exactos) == 1:
        return {"estado": "RESUELTO", "destino_id": exactos[0].destino_id, "direccion": exactos[0].direccion}
    parecidos = exactos or [d for d in activos if clave and clave in normalizar_nombre_destino(d.direccion or "")]
    return {"estado": "AMBIGUO" if len(exactos) > 1 else "DESCONOCIDO",
            "candidatos": [{"destino_id": d.destino_id, "direccion": d.direccion or d.nombre_destino,
                            "comuna": d.comuna} for d in parecidos[:10]]}


# --------------------------------------------------------------- formato


_RECHAZO_PESO = {
    "ENTIDAD_AMBIGUA": "La guía {guia} tiene más de un documento en Atlas; no corrijo el peso de una guía ambigua. "
                       "No se corrigió nada.",
    "ENTIDAD_NO_ENCONTRADA": "No encontré la guía {guia} en Atlas. No se corrigió nada.",
    "CAMPO_FIJADO_POR_DECISION_HUMANA": "El peso de la guía {guia} ya fue fijado por una decisión de Revisión de "
                                        "Atlas; corrígelo desde esa decisión. No se corrigió nada.",
}


_RECHAZO_FECHA = {
    "ENTIDAD_AMBIGUA": "La guía {guia} tiene más de un documento en Atlas; no corrijo la fecha de una guía ambigua. "
                       "No se corrigió nada.",
    "ENTIDAD_NO_ENCONTRADA": "No encontré la guía {guia} en Atlas. No se corrigió nada.",
    "CAMPO_FIJADO_POR_DECISION_HUMANA": "La fecha de la guía {guia} ya fue fijada por una decisión de Revisión de "
                                        "Atlas; corrígela desde esa decisión. No se corrigió nada.",
    "PRECONDICION_FALLIDA": "No corregí la fecha de la guía {guia}: {m}",
}


_SUGERENCIA_MATERIAL = "Si conoces el material, escríbelo así: «el material de la guía {guia} es …»."


_RECHAZO_CHOFER = {
    "ENTIDAD_AMBIGUA": "La guía {guia} tiene más de un documento en Atlas; no corrijo el chofer de una guía ambigua. "
                       "No se corrigió nada.",
    "ENTIDAD_NO_ENCONTRADA": "No encontré la guía {guia} en Atlas. No se corrigió nada.",
}


def _peso_legible(valor: object) -> str:
    texto = str(valor or "").strip()
    return f"{int(texto):,} kg".replace(",", ".") if texto.isdigit() else "peso no disponible"


def _km_legible(valor: object) -> str:
    try:
        return f"{float(str(valor)):.0f} km"
    except ValueError:
        return "ruta no disponible"


def _material_legible(valor: object) -> str:
    texto = str(valor or "").strip()
    return f"«{texto}»" if texto else "sin material"


def _folio_legible(numero: object) -> str:
    texto = str(numero or "").strip()
    return repr(texto) if texto.isdigit() else "folio ausente"


def _guia_legible(numero: object) -> str:
    """«guía N», o «sin folio leído» si el documento no tiene folio: nunca «guía No encontrado»."""
    texto = str(numero or "").strip()
    return f"guía {texto}" if texto.isdigit() else "sin folio leído"


def _viaje_legible(viaje: Mapping[str, object]) -> str:
    """Un viaje simulado en una línea: transportes AZA con sus guías y
    pesos, entregas con destino y ruta, peso total y estado."""
    cargas = viaje.get("cargas") or []
    partes = "; ".join(
        f"transporte {c['numero_transporte']}: "
        + ", ".join(f"guía {g['numero_guia']} {_peso_legible(g['peso_kg'])}" for g in c["guias"])
        for c in cargas)
    entregas = viaje.get("entregas") or []
    texto = (f"viaje {viaje.get('numero_transporte')} [{partes}]; {len(entregas)} "
             f"{_plural(len(entregas), 'entrega', 'entregas')}: " + ", ".join(
                 f"guía {', '.join(e['guias'])} -> {e['destino'] or 'destino no disponible'}"
                 f"{' (' + e['localidad'] + ')' if e['localidad'] else ''}"
                 f"{' ' + _km_legible(e['distancia_km']) if e['distancia_km'] else ''}" for e in entregas))
    motivos = viaje.get("motivos_revision") or []
    return (texto + f"; peso total {_peso_legible(viaje.get('peso_total_kg'))}; estado "
            f"{viaje.get('estado_resultante')}{' (' + ', '.join(motivos) + ')' if motivos else ''}.")


def _describir_preview(preview: Mapping[str, object]) -> str:
    accion, entidad = preview.get("accion"), preview.get("entidad") or {}
    actual, propuesto = preview.get("valor_actual"), preview.get("valor_propuesto") or {}
    if accion == "DOCUMENTO_CONFIRMAR_ERROR_DOCUMENTAL_AZA":
        d = (propuesto.get("discrepancias") or [{}])[0]
        texto = (f"Guía {entidad.get('numero_guia')}, {d.get('campo')}: valor documental "
                 f"{d.get('valor_documental')}, patente operacional vigente {d.get('valor_operacional')}; "
                 f"corrección propuesta {d.get('valor_operacional')}. Se conservan documento y OCR originales.")
    elif accion == "CHOFER_ASIGNAR_VEHICULO":
        texto = (f"Asociar {propuesto.get('tipo')} {propuesto.get('patente')} al chofer "
                 f"{entidad.get('chofer')} (RUT {propuesto.get('rut_chofer')}).")
    elif accion == "CHOFER_CAMBIAR_ESTADO":
        estado = "ACTIVO" if propuesto.get("activo") else "INACTIVO"
        texto = f"Dejar al chofer {entidad.get('nombre')} como {estado}."
    elif accion == "DOCUMENTO_RECALCULAR_RUTA":
        texto = (f"Recalcular ruta para {actual['direccion']}, {actual['comuna']}. "
                 f"Guías pendientes: {', '.join(propuesto['recalcular'])}. "
                 "Se conservan las confirmaciones y los kilómetros históricos.")
        if len(propuesto["recalcular"]) > 1:
            texto += f" Para limitarlo a esta guía escribe «Recalcular ruta {entidad['numero_guia']} solo»."
    elif accion == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL":
        texto = (f"Destino del documento {entidad.get('id')} ({_guia_legible(entidad.get('numero_guia'))}, transporte {entidad.get('numero_transporte')}): "
                 f"{(actual or {}).get('direccion') or 'sin destino'} -> "
                 f"{propuesto.get('direccion')}, {propuesto.get('comuna')}. "
                 + ("La ruta histórica se conserva y requiere comprobación para la nueva dirección; el documento original se conserva."
                    if any("histórica" in c for c in preview.get("consecuencias", [])) else
                    "La ruta anterior se descarta y se recalcula al confirmar; el documento original se conserva."))
    elif accion == "DECISION_APLICAR" and propuesto.get("accion") == "REGISTRAR_DIRECCION":
        documento = entidad.get("documento") or {}
        comuna = f", comuna {propuesto['comuna_manual']}" if propuesto.get("comuna_manual") else ""
        texto = (f"Registrar el destino de la guía {documento.get('numero_guia')} (transporte "
                 f"{documento.get('numero_transporte')}): leído {(actual or {}).get('valor_documental')!r} -> "
                 f"{propuesto.get('direccion_manual')!r}{comuna}. Se geocodifica, se recalcula la ruta del viaje "
                 "y se cierra la revisión de destino.")
    elif accion == "VIAJE_AGRUPAR_GUIAS":
        unico = propuesto.get("viaje_unico") or {}
        partes_viajes = "; ".join(
            f"transporte {v.get('numero_transporte')} (guía {', '.join(v.get('guias') or [])})"
            for v in (actual or {}).get("viajes") or [])
        texto = (f"Agrupar en UN solo viaje Atlas: {partes_viajes}. Viaje resultante con transporte principal "
                 f"{unico.get('numero_transporte_principal')} y transportes AZA "
                 f"{' + '.join(unico.get('transportes_aza') or [])}; cada guía conserva su número de transporte.")
        cargas = unico.get("cargas") or []
        entregas = unico.get("entregas") or []
        if cargas:
            texto += " CARGAS: " + "; ".join(
                f"transporte {c['numero_transporte']} en {' / '.join(c['plantas']) or 'planta no disponible'}"
                f"{' (' + ', '.join(c['horas_planta']) + ')' if c['horas_planta'] else ''}: "
                + ", ".join(f"guía {g['numero_guia']} {_peso_legible(g['peso_kg'])}" for g in c["guias"])
                for c in cargas) + "."
        if entregas:
            texto += f" {len(entregas)} ENTREGA(S): " + "; ".join(
                f"{i}) guía {', '.join(e['guias'])} -> {e['destino'] or 'destino no disponible'}"
                f"{' (' + e['localidad'] + ')' if e['localidad'] else ''}"
                f"{', ' + _km_legible(e['distancia_km']) if e['distancia_km'] else ''}"
                for i, e in enumerate(entregas, 1)) + "."
        if unico.get("estado_resultante"):
            motivos = unico.get("motivos_revision") or []
            texto += (f" Peso total {_peso_legible(unico.get('peso_total_kg'))}. Estado resultante: "
                      f"{unico['estado_resultante']}{' (' + ', '.join(motivos) + ')' if motivos else ''}.")
    elif accion == "VIAJE_SEPARAR_GUIAS":
        original = (actual or {}).get("viaje") or {}
        viajes = propuesto.get("viajes") or []
        texto = (f"Separar el viaje Atlas del transporte {original.get('numero_transporte')} (empresa "
                 f"{str(entidad.get('empresa') or '').upper()}). VIAJE ORIGINAL: {_viaje_legible(original)} RESULTARÁN "
                 f"{len(viajes)} VIAJES: " + " ".join(f"{i}) {_viaje_legible(v)}" for i, v in enumerate(viajes, 1))
                 + " Los transportes AZA no se dividen y cada guía conserva todos sus datos documentales.")
        conservados = propuesto.get("eventos_conservados") or []
        if conservados:
            texto += " Se conservan sin cambios: " + "; ".join(
                f"{str(e.get('tipo_evento') or '').replace('_', ' ').lower()} del transporte "
                f"{e.get('numero_transporte')} (guía {', '.join(e.get('guias') or [])})" for e in conservados) + "."
        for aviso in propuesto.get("avisos") or []:
            texto += f" {aviso}"
        texto += " Se puede revertir con «deshaz la separación de la guía N»."
    elif accion == "VIAJE_REVERTIR_SEPARACION":
        viajes = (actual or {}).get("viajes") or []
        texto = (f"Revertir la separación del {str(propuesto.get('separacion_revertida') or '')[:10]} (empresa "
                 f"{str(entidad.get('empresa') or '').upper()}). VIAJES ACTUALES: "
                 + " ".join(f"{i}) {_viaje_legible(v)}" for i, v in enumerate(viajes, 1))
                 + f" VIAJE RESULTANTE: {_viaje_legible(propuesto.get('viaje') or {})}")
    elif accion == "VIAJE_AGREGAR_OBSERVACION" and isinstance(propuesto.get("viajes"), list):
        viajes = propuesto["viajes"]
        cuenta = lambda e: sum(v.get("estado") == e for v in viajes)  # noqa: E731
        faltan = [_indicado_observacion(d) for d in propuesto.get("guias") or [] if not d.get("viaje")]
        partes = []
        if cuenta("AGREGAR"):
            partes.append(f"se agrega en {cuenta('AGREGAR')} {_plural(cuenta('AGREGAR'), 'viaje', 'viajes')}")
        if cuenta("CORREGIR_MOTIVO"):
            partes.append(f"se corrige el motivo en {cuenta('CORREGIR_MOTIVO')}")
        if cuenta("YA_PRESENTE"):
            partes.append(f"ya está en {cuenta('YA_PRESENTE')}")
        if cuenta("CONFLICTO_ADICIONAL"):
            partes.append(f"{cuenta('CONFLICTO_ADICIONAL')} con otro adicional a revisar (no se aplica)")
        texto = f"«{propuesto.get('texto')}»: " + (", ".join(partes) if partes else "ningún viaje cambia") + "."
        if faltan:
            texto += f" No encontré: {', '.join(faltan)} (no se aplica)."
        texto += " Una vez por viaje; las demás observaciones se conservan."
        return texto
    elif accion == "VIAJE_AGREGAR_OBSERVACION":
        detalle = propuesto.get("guias") or []
        agregar = [d for d in detalle if d.get("estado") == "AGREGAR"]
        corregir = [d for d in detalle if d.get("estado") == "CORREGIR_MOTIVO"]
        viajes = len(propuesto.get("observaciones") or {})
        texto = (f"Agregar la observación «{propuesto.get('texto')}» a {len(agregar)} "
                 f"{_plural(len(agregar), 'guía', 'guías')} y corregir el motivo en {len(corregir)} "
                 f"({_plural(viajes, 'viaje', 'viajes')}: {viajes}).")
        return " ".join([texto, *(str(c) for c in preview.get("consecuencias") or [])])
    elif accion == "DESTINO_CONFIRMAR_COORDENADA":
        texto = (f"Confirmar la coordenada del destino {entidad.get('direccion')!r}: "
                 f"{propuesto.get('latitud')}, {propuesto.get('longitud')}.")
        # sólo destino, coordenada y consecuencias operacionales
        return " ".join([texto, *(str(c) for c in preview.get("consecuencias") or [])])
    elif accion == "DOCUMENTO_CORREGIR_NUMERO_GUIA":
        texto = (f"Corregir el folio del documento {entidad.get('id')} (transporte {entidad.get('numero_transporte')}): "
                 f"{_folio_legible((actual or {}).get('numero_guia'))} -> {propuesto.get('numero_guia')!r}.")
    elif accion == "DOCUMENTO_UBICAR_DESTINO":
        texto = (f"Ubicar el destino confirmado {propuesto.get('direccion')} ({propuesto.get('comuna')}) de la guía "
                 f"{entidad.get('numero_guia')} en el punto {float(propuesto.get('latitud')):.6f}, "
                 f"{float(propuesto.get('longitud')):.6f} (ver en Google Maps: {propuesto.get('enlace')}).")
        return " ".join([texto, *(str(c) for c in preview.get("consecuencias") or [])])
    elif accion == "DOCUMENTO_CONFIRMAR_LECTURA":
        nombre = "el transporte" if entidad.get("campo") == "numero_transporte" else "la fecha de emisión"
        correcto = "correcto" if nombre == "el transporte" else "correcta"
        valor = (actual or {}).get(entidad.get("campo")) or ""
        lecturas = (actual or {}).get("lecturas") or {}
        if len(lecturas) > 1:
            detalle = "; ".join(f"guía {g}: {v}" for g, v in lecturas.items())
            texto = (f"Confirmar que las lecturas de {nombre} de las guías {', '.join(lecturas)} son correctas "
                     f"según sus originales y que la diferencia es legítima ({detalle}). No se cambia ningún dato.")
        else:
            texto = (f"Confirmar que {nombre} {valor} de la guía {entidad.get('numero_guia')} es {correcto} según "
                     "el original (no se cambia el dato).")
    elif accion == "DOCUMENTO_EXCLUIR_OPERACION":
        texto = (f"Excluir de la operación la guía {entidad.get('numero_guia')} (documento {entidad.get('id')}). "
                 "No se borra nada.")
        return " ".join([texto, *(str(c) for c in preview.get("consecuencias") or [])])
    elif accion == "DOCUMENTO_REINCORPORAR_OPERACION":
        texto = f"Reincorporar a la operación la guía {entidad.get('numero_guia')} (documento {entidad.get('id')})."
        return " ".join([texto, *(str(c) for c in preview.get("consecuencias") or [])])
    elif accion == "DOCUMENTO_ESPERA_INFORMACION_EXTERNA":
        texto = (f"Dejar la guía {entidad.get('numero_guia')} pendiente de información externa (transporte no "
                 "impreso)." if propuesto.get("espera_informacion_externa") else
                 f"Retirar la espera de información externa de la guía {entidad.get('numero_guia')}.")
        return " ".join([texto, *(str(c) for c in preview.get("consecuencias") or [])])
    elif accion == "DOCUMENTO_IDENTIFICAR_SIN_LECTURA":
        modo = propuesto.get("modo")
        texto = (f"Marcar como SUPERADO el documento {entidad.get('id')}, que no se pudo leer."
                 if modo == "SUPERAR" else
                 f"Identificar el documento {entidad.get('id')}, que no se pudo leer, como la guía "
                 f"{propuesto.get('numero_guia')}.")
    elif accion == "DOCUMENTO_ASIGNAR_OBRA":
        texto = (f"Asignar la obra del documento {entidad.get('id')}, guía {entidad.get('numero_guia')} (transporte "
                 f"{entidad.get('numero_transporte')}): actual {(actual or {}).get('obra_destino')!r} -> "
                 f"{propuesto.get('obra_destino')!r} (obra existente, obra_id {propuesto.get('obra_id')}).")
    elif accion == ACCION_CHOFER_OPERACIONAL:
        actual = actual or {}
        texto = (f"Corregir el chofer operacional de la guía {entidad.get('numero_guia')} (transporte "
                 f"{entidad.get('numero_transporte') or 'sin transporte'}): chofer actual "
                 f"{actual.get('chofer') or 'sin chofer'} (RUT {actual.get('rut_chofer') or 'sin RUT'}) -> "
                 f"chofer propuesto {propuesto.get('chofer')} (RUT {propuesto.get('rut_chofer')}).")
        return " ".join([texto, *(str(c) for c in preview.get("consecuencias") or [])])
    elif accion == "DOCUMENTO_CORREGIR_CAMPO" and entidad.get("campo") == "peso_kg":
        texto = (f"Corregir el peso de la guía {entidad.get('numero_guia')} (transporte "
                 f"{entidad.get('numero_transporte') or 'sin transporte'}): peso actual "
                 f"{_peso_legible((actual or {}).get('peso_kg'))}, peso propuesto "
                 f"{_peso_legible(propuesto.get('peso_kg'))}. Sólo cambia el peso de esta guía.")
    elif accion == "DOCUMENTO_CORREGIR_CAMPO" and entidad.get("campo") == "descripcion_material":
        texto = (f"Corregir el material de la guía {entidad.get('numero_guia')} (transporte "
                 f"{entidad.get('numero_transporte') or 'sin transporte'}): material actual "
                 f"{_material_legible((actual or {}).get('descripcion_material'))}, material propuesto "
                 f"{_material_legible(propuesto.get('descripcion_material'))}. Origen: indicado por el usuario "
                 "(decisión humana). Sólo cambia el material de esta guía y su tipo de carga derivado; "
                 "el documento original no se modifica.")
    elif accion == "DOCUMENTO_CORREGIR_CAMPO" and entidad.get("campo") == "fecha":
        texto = (f"Corregir la fecha de emisión de la guía {entidad.get('numero_guia')} (transporte "
                 f"{entidad.get('numero_transporte') or 'sin transporte'}): fecha anterior "
                 f"{_fecha_emision_legible((actual or {}).get('fecha'))}, fecha propuesta "
                 f"{_fecha_emision_legible(propuesto.get('fecha'))}. Origen: indicado por el usuario (decisión humana). "
                 "Sólo cambia la fecha de esta guía; el documento original y su lectura OCR no se modifican.")
    elif accion == "DOCUMENTO_RECUPERAR_MATERIAL":
        texto = (f"Material de la guía {entidad.get('numero_guia')}: actual "
                 f"{_material_legible((actual or {}).get('descripcion_material'))}, propuesto "
                 f"{_material_legible(propuesto.get('descripcion_material'))}"
                 f"{' (tipo de carga ' + str(propuesto['tipo_carga']) + ')' if propuesto.get('tipo_carga') else ''}. "
                 f"Origen: lectura OCR de la evidencia original ({propuesto.get('veredicto')}); "
                 "no es una decisión humana hasta que la confirmes.")
    elif accion == "DOCUMENTO_CORREGIR_CAMPO":
        texto = (f"Corregir {entidad.get('campo')} de la guía {entidad.get('numero_guia')}: "
                 f"{(actual or {}).get(entidad.get('campo'))!r} -> {propuesto.get(entidad.get('campo'))!r}.")
    else:
        texto = f"{accion}: {entidad} -> {propuesto}."
    afectados = preview.get("afectados") or {}
    partes = [texto]
    if isinstance(afectados, Mapping):
        if "total_guias" in afectados:
            partes.append(f"Afecta {afectados['total_guias']} guía(s) y {afectados.get('total_decisiones', 0)} "
                          "decisión(es) pendiente(s).")
        if afectados.get("decisiones_obsoletas"):
            partes.append(f"Retirará {len(afectados['decisiones_obsoletas'])} decisión(es) obsoleta(s).")
    partes.extend(str(c) for c in preview.get("consecuencias") or [])
    return " ".join(partes)


_ESTADO_OBSERVACION_LEGIBLE = {
    "AGREGAR": "Se agrega", "YA_PRESENTE": "Ya la tiene (sin cambio)",
    "CORREGIR_MOTIVO": "Se corrige el motivo (requiere confirmación)",
    "CONFLICTO_ADICIONAL": "Adicional ambiguo (revisar; no se aplica)",
    "NO_ENCONTRADA": "No existe en Atlas (no se aplica)", "NO_ENCONTRADO": "No existe en Atlas (no se aplica)",
    "SIN_TRANSPORTE": "Sin transporte (no se aplica)",
    "TRANSPORTE_AMBIGUO": "Transporte ambiguo (no se aplica)",
}


def _indicado_observacion(d: Mapping[str, object]) -> str:
    return (f"guía {d.get('numero_guia')}" if d.get("numero_guia")
            else f"transporte {d.get('numero_transporte_pedido') or d.get('numero_transporte')}")


def _tablas_observacion(preview: Mapping[str, object]) -> list[dict[str, object]]:
    """Una fila por VIAJE afectado (una guía o varias del mismo viaje = una sola
    observación) y, aparte, lo indicado que no se encontró o no se aplica."""
    propuesto_todo = preview.get("valor_propuesto") or {}
    viajes = propuesto_todo.get("viajes")
    if isinstance(viajes, list):
        detalle = propuesto_todo.get("guias") or []
        filas = [[v.get("viaje", ""),
                  ", ".join([*(v.get("guias") or []), *(f"transporte {t}" for t in v.get("transportes_pedidos") or [])]) or "-",
                  _ESTADO_OBSERVACION_LEGIBLE.get(v.get("estado"), v.get("estado")),
                  " | ".join(v.get("observaciones_vigentes") or []) or "-",
                  str(v.get("observacion_resultante") or "").replace("\n", " | ")
                  if v.get("estado") in {"AGREGAR", "CORREGIR_MOTIVO"} else "-"] for v in viajes]
        tablas = [{"tipo": "observacion_viaje_preview", "resumen": "",
                   "columnas": ["Viaje (transporte)", "Guías indicadas", "Resultado", "Observación vigente",
                                "Observación resultante"], "filas": filas}] if filas else []
        faltan = [[_indicado_observacion(d), _ESTADO_OBSERVACION_LEGIBLE.get(d.get("estado"), d.get("estado"))]
                  for d in detalle if not d.get("viaje")]
        if faltan:
            tablas.append({"tipo": "observacion_viaje_no_encontradas", "resumen": "",
                           "columnas": ["Indicado", "Motivo (no se aplica)"], "filas": faltan})
        return tablas
    detalle = (preview.get("valor_propuesto") or {}).get("guias") or []
    propuesto = (preview.get("valor_propuesto") or {}).get("texto", "")
    filas = [[d.get("numero_guia", ""), d.get("numero_transporte", "") or "-",
              _ESTADO_OBSERVACION_LEGIBLE.get(d.get("estado"), d.get("estado")),
              " | ".join(d.get("observaciones_vigentes") or []) or "-",
              propuesto if d.get("estado") in {"AGREGAR", "CORREGIR_MOTIVO"} else "-"] for d in detalle]
    return [{"tipo": "observacion_viaje_preview", "resumen": "",
             "columnas": ["Guia", "Transporte", "Resultado", "Observacion vigente", "Cambio propuesto"],
             "filas": filas}] if filas else []


def _fecha_legible(iso: object) -> str:
    texto = str(iso or "")
    return f"{texto[8:10]}-{texto[5:7]}-{texto[:4]}" if len(texto) == 10 else texto


def _choferes_publicos(choferes: list[Mapping[str, object]]) -> list[dict[str, object]]:
    """Sólo datos operacionales: nunca la clave interna del catálogo. El RUT
    se muestra sólo para distinguir a dos choferes con el mismo nombre."""
    repetidos = {n for n in (str(c.get("nombre", "")) for c in choferes)
                 if sum(str(c.get("nombre", "")) == n for c in choferes) > 1}
    publicos = []
    for c in choferes:
        vista = {"nombre": str(c.get("nombre", "")), "activo": c.get("activo") is True}
        if "con_viajes" in c:
            vista["con_viajes"] = c.get("con_viajes") is True
        for campo in ("ultimo_viaje", "dias_sin_actividad"):
            if campo in c:
                vista[campo] = c[campo]
        if vista["nombre"] in repetidos and c.get("rut"):
            vista["rut"] = str(c["rut"])
        publicos.append(vista)
    return publicos


def _resultado_lectura_publico(accion: str, resultado: Mapping[str, object]) -> Mapping[str, object]:
    if accion != "CHOFER_CONSULTAR":
        return resultado
    publico = {**{k: v for k, v in resultado.items() if k not in {"choferes", "sin_viajes_registrados"}},
               "choferes": _choferes_publicos(list(resultado.get("choferes") or []))}
    if "sin_viajes_registrados" in resultado:
        publico["sin_viajes_registrados"] = _choferes_publicos(list(resultado["sin_viajes_registrados"] or []))
    return publico


def _describir_inactividad_choferes(resultado: Mapping[str, object]) -> str:
    """Sólo el resumen natural: el detalle por chofer va en `tablas`
    (ver `_tablas_inactividad_choferes`), nunca concatenado en el texto."""
    dias, total = resultado.get("dias"), int(resultado.get("total", 0) or 0)
    texto = (f"{total} chofer{'es' if total != 1 else ''} activo{'s' if total != 1 else ''} "
             f"lleva{'n' if total != 1 else ''} más de {dias} días sin cargar "
             f"(al {_fecha_legible(resultado.get('fecha_referencia'))}).")
    k = len(resultado.get("sin_viajes_registrados") or [])
    if k:
        texto += (f" Además, {k} chofer{'es' if k != 1 else ''} activo{'s' if k != 1 else ''} "
                  f"no tiene{'n' if k != 1 else ''} viajes registrados.")
    return texto


def _nombre_chofer_tabla(chofer: Mapping[str, object]) -> str:
    return str(chofer["nombre"]) + (f" (RUT {chofer['rut']})" if chofer.get("rut") else "")


def _tablas_inactividad_choferes(resultado: Mapping[str, object]) -> list[dict[str, object]]:
    """Mismo contrato que el soporte semántico de Consultas que Desktop ya
    renderiza ({tipo, resumen, columnas, filas} con celdas de texto): una
    tabla por bloque, sin tablas vacías y sin claves internas."""
    choferes = _choferes_publicos(list(resultado.get("choferes") or []))
    sin_registro = _choferes_publicos(list(resultado.get("sin_viajes_registrados") or []))
    tablas: list[dict[str, object]] = []
    if choferes:
        tablas.append({"tipo": "choferes_sin_cargar", "resumen": "",
                       "columnas": ["Chofer", "Último viaje", "Días sin cargar"],
                       "filas": [[_nombre_chofer_tabla(c), _fecha_legible(c["ultimo_viaje"]),
                                  str(c["dias_sin_actividad"])] for c in choferes]})
    if sin_registro:
        tablas.append({"tipo": "choferes_sin_viajes_registrados",
                       "resumen": f"Activos sin viajes registrados ({len(sin_registro)})",
                       "columnas": ["Chofer"], "filas": [[_nombre_chofer_tabla(c)] for c in sin_registro]})
    return tablas


def _tablas_lectura(accion: str, resultado: Mapping[str, object]) -> list[dict[str, object]]:
    if accion == "DECISION_CONSULTAR" and resultado.get("numero_guia"):
        tablas = []
        for documento in resultado.get("documentos") or []:
            tablas.append({"tipo": "documento_revision", "resumen": "Valores registrados de la guía",
                           "columnas": ["Campo", "Valor"], "filas": [
                               ["Cliente", documento.get("cliente") or "No disponible"],
                               ["Obra documental", documento.get("obra_destino") or "No disponible"],
                               ["Dirección documental", documento.get("despachar_a_crudo") or "No disponible"],
                               ["Destino registrado", documento.get("direccion_entrega") or "No disponible"]]})
        if not resultado.get("documentos"):
            tablas.append({"tipo": "documento_revision", "resumen": "",
                           "columnas": ["Campo", "Valor"],
                           "filas": [["Valores documentales", "No disponibles en el dataset vigente"]]})
        for decision in resultado.get("decisiones") or []:
            contexto = decision.get("contexto") or {}
            filas = [["Tipo", decision.get("tipo") or "No disponible"],
                     ["Motivo", ", ".join(decision.get("motivos") or []) or "No disponible"],
                     ["Valor documental", decision.get("valor_documental") or "No disponible"],
                     ["Cliente de catálogo", contexto.get("cliente_canonico") or "No disponible"],
                     ["Obra de catálogo", contexto.get("obra_canonica") or "No disponible"],
                     ["Acciones declaradas en la revisión", ", ".join(decision.get("acciones_permitidas") or []) or "Ninguna disponible"]]
            if not decision.get("evidencias"):
                filas.append(["Evidencia registrada", "No disponible"])
            if not decision.get("obras_vinculadas"):
                filas.append(["Vínculos de catálogo", "No disponibles para esta obra"])
            for evidencia in decision.get("evidencias") or []:
                filas.append(["Evidencia registrada", str(evidencia)])
            for obra in decision.get("obras_vinculadas") or []:
                filas.append(["Obra vinculada", f"{obra['nombre']} ({obra['estado']})"])
                for relacion in obra.get("relaciones") or []:
                    filas.append(["Relación de catálogo", f"Destino {relacion['destino_id']}: {relacion['estado']}"])
            tablas.append({"tipo": "detalle_revision", "resumen": "Revisión vigente",
                           "columnas": ["Campo", "Valor"], "filas": filas})
        return tablas
    if accion == "CHOFER_CONSULTAR" and resultado.get("modo") == "INACTIVIDAD":
        return _tablas_inactividad_choferes(resultado)
    return []


def _describir_catalogo_choferes(resultado: Mapping[str, object]) -> str:
    if resultado.get("modo") == "INACTIVIDAD":
        return _describir_inactividad_choferes(resultado)
    if resultado.get("chofer_individual"):
        chofer = (resultado.get("choferes") or [{}])[0]
        return f"{chofer.get('nombre', '')} está {'ACTIVO' if chofer.get('activo') else 'INACTIVO'}."
    resumen = resultado.get("resumen") or {}
    periodo = resultado.get("periodo") or {}
    en_periodo = (f" entre el {_fecha_legible(periodo.get('desde'))} y el {_fecha_legible(periodo.get('hasta'))}"
                  if periodo else "")
    estado, viajes = resultado.get("estado", "TODOS"), resultado.get("viajes", "TODOS")
    if estado == "TODOS" and viajes == "TODOS":
        activos, inactivos = int(resumen.get("activos", 0)), int(resumen.get("inactivos", 0))
        return (f"{resumen.get('registrados', 0)} choferes registrados en el catálogo: "
                f"{activos} activo{'s' if activos != 1 else ''} y {inactivos} inactivo{'s' if inactivos != 1 else ''}; "
                f"{resumen.get('con_viajes', 0)} con viajes y {resumen.get('sin_viajes', 0)} sin viajes{en_periodo}.")
    partes = []
    if estado != "TODOS":
        partes.append("activos" if estado == "ACTIVO" else "inactivos")
    if viajes != "TODOS":
        partes.append(("con" if viajes == "CON" else "sin") + f" viajes{en_periodo}")
    total = int(resultado.get("total", 0) or 0)
    descripcion = f"chofer(es) del catálogo {' y '.join(partes)}"
    if not total:
        return f"0 {descripcion}."
    nombres = "; ".join(
        c["nombre"] + (f" (RUT {c['rut']})" if c.get("rut") else "")
        for c in _choferes_publicos(list(resultado.get("choferes") or [])))
    return f"{total} {descripcion} (de {resumen.get('registrados', 0)} registrados): {nombres}."


def _presentacion_chofer_estado(preview: Mapping[str, object]) -> dict[str, object]:
    """Preview/resultado de activar-inactivar un chofer sin claves internas."""
    entidad = preview.get("entidad") or {}
    afectados = preview.get("afectados") or {}

    def legible(valor: object) -> str:
        return "ACTIVO" if (valor or {}).get("activo") else "INACTIVO"

    return {"tipo": "chofer_estado", "chofer": str(entidad.get("nombre", "")),
            "antes": legible(preview.get("valor_actual")), "despues": legible(preview.get("valor_propuesto")),
            "guias_afectadas": int(afectados.get("total_guias", 0) or 0) if isinstance(afectados, Mapping) else 0,
            "decisiones_afectadas": int(afectados.get("total_decisiones", 0) or 0) if isinstance(afectados, Mapping) else 0,
            "consecuencias": [str(c) for c in preview.get("consecuencias") or []]}


def _preview_chofer_estado_publico(presentacion: Mapping[str, object]) -> dict[str, object]:
    """Mismo contrato que Desktop ya consume (entidad / valor_actual /
    valor_propuesto / afectados), sin ninguna clave interna del catálogo."""
    return {"entidad": {"nombre": presentacion["chofer"]},
            "valor_actual": {"activo": presentacion["antes"] == "ACTIVO"},
            "valor_propuesto": {"activo": presentacion["despues"] == "ACTIVO"},
            "afectados": {"total_guias": presentacion["guias_afectadas"],
                          "total_decisiones": presentacion["decisiones_afectadas"]},
            "consecuencias": list(presentacion["consecuencias"]), "chofer": presentacion["chofer"]}


def _resultado_chofer_estado_publico(presentacion: Mapping[str, object], *, reconciliada: bool) -> dict[str, object]:
    return {"estado": "APLICADA", "entidad": {"nombre": presentacion["chofer"]}, "chofer": presentacion["chofer"],
            "antes": {"activo": presentacion["antes"] == "ACTIVO"},
            "despues": {"activo": presentacion["despues"] == "ACTIVO"},
            "bandeja_reconciliada": reconciliada}


_SIN_EFECTOS_CHOFER = ("No se borrarán los choferes ni se modificarán sus viajes históricos, RUT, alias ni "
                       "vehículos.")


def _estado_legible(activo: object) -> str:
    return "ACTIVO" if activo else "INACTIVO"


def _presentacion_chofer_lote(preview: Mapping[str, object], choferes: Mapping[str, dict]) -> dict[str, object]:
    """Preview de un lote de choferes. Guarda las claves sólo para el
    resultado (estado interno de la conversación); nunca se publican."""
    from atlas_core.catalogos import rut_canonico_de_registro_chofer
    entidad = preview.get("entidad") or {}
    actuales = (preview.get("valor_actual") or {}).get("activo") or {}
    nuevo = bool((preview.get("valor_propuesto") or {}).get("activo"))
    afectados = preview.get("afectados") or {}
    miembros = list(entidad.get("choferes") or [])
    nombres = [str(c.get("nombre", "")) for c in miembros]
    filas = []
    for c in miembros:
        rut = (rut_canonico_de_registro_chofer(c["id"], choferes.get(c["id"])) or "") if nombres.count(c["nombre"]) > 1 else ""
        filas.append({"clave": c["id"], "nombre": str(c.get("nombre", "")) + (f" (RUT {rut})" if rut else ""),
                      "antes": _estado_legible(actuales.get(c["id"]))})
    return {"tipo": "chofer_estado_lote", "objetivo": _estado_legible(nuevo), "origen": _estado_legible(not nuevo),
            "cambios": [f for f in filas if f["antes"] != _estado_legible(nuevo)],
            "sin_cambio": [f for f in filas if f["antes"] == _estado_legible(nuevo)],
            "guias_afectadas": int(afectados.get("total_guias", 0) or 0),
            "decisiones_afectadas": int(afectados.get("total_decisiones", 0) or 0),
            "consecuencias": [str(c) for c in preview.get("consecuencias") or []]}


def _plural(n: int, singular: str, plural: str) -> str:
    return singular if n == 1 else plural


def _tablas_chofer_lote(presentacion: Mapping[str, object]) -> list[dict[str, object]]:
    """Mismo contrato de tabla que las lecturas ({tipo, resumen, columnas, filas})."""
    objetivo, cambios, ya = presentacion["objetivo"], presentacion["cambios"], presentacion["sin_cambio"]
    tablas: list[dict[str, object]] = []
    if cambios:
        tablas.append({"tipo": "choferes_cambio_estado", "resumen": "",
                       "columnas": ["Chofer", "Estado actual", "Nuevo estado"],
                       "filas": [[f["nombre"], f["antes"], objetivo] for f in cambios]})
    if ya:
        tablas.append({"tipo": "choferes_ya_en_estado",
                       "resumen": f"{_plural(len(ya), 'Ya estaba', 'Ya estaban')} {objetivo}"
                                  f"{'' if len(ya) == 1 else 'S'} ({len(ya)})",
                       "columnas": ["Chofer"], "filas": [[f["nombre"]] for f in ya]})
    return tablas


def _preview_chofer_lote_publico(presentacion: Mapping[str, object]) -> dict[str, object]:
    """Mismo contrato que Desktop ya consume para un chofer (entidad /
    valor_actual / valor_propuesto / afectados), sin claves internas."""
    n = len(presentacion["cambios"])
    return {"entidad": {"nombre": f"{n} {_plural(n, 'chofer', 'choferes')}"},
            "valor_actual": {"activo": presentacion["origen"] == "ACTIVO"},
            "valor_propuesto": {"activo": presentacion["objetivo"] == "ACTIVO"},
            "afectados": {"total_guias": presentacion["guias_afectadas"],
                          "total_decisiones": presentacion["decisiones_afectadas"]},
            "consecuencias": [_SIN_EFECTOS_CHOFER, *presentacion["consecuencias"]],
            "choferes_a_cambiar": n, "choferes_sin_cambio": len(presentacion["sin_cambio"])}


def _mensaje_chofer_lote(presentacion: Mapping[str, object]) -> str:
    n, k, objetivo = len(presentacion["cambios"]), len(presentacion["sin_cambio"]), presentacion["objetivo"]
    texto = (f"Se {_plural(n, 'cambiará', 'cambiarán')} {n} {_plural(n, 'chofer', 'choferes')} de "
             f"{presentacion['origen']} a {objetivo}.")
    if k:
        texto += f" {k} {_plural(k, 'ya estaba', 'ya estaban')} {objetivo}{'' if k == 1 else 'S'} y no cambia{'' if k == 1 else 'n'}."
    return (texto + f" {_SIN_EFECTOS_CHOFER} Guías relacionadas: {presentacion['guias_afectadas']}; decisiones "
            f"pendientes: {presentacion['decisiones_afectadas']}.")


def _mensaje_chofer_estado(presentacion: Mapping[str, object]) -> str:
    return (f"Dejar al chofer {presentacion['chofer']} como {presentacion['despues']} "
            f"(hoy {presentacion['antes']}). No se borra el chofer ni se modifican sus viajes, RUT, alias ni "
            f"vehículos. Guías relacionadas: {presentacion['guias_afectadas']}; decisiones pendientes: "
            f"{presentacion['decisiones_afectadas']}. " + " ".join(presentacion["consecuencias"]))


def _describir_lectura(accion: str, resultado: Mapping[str, object]) -> str:
    if accion == "CHOFER_CONSULTAR":
        return _describir_catalogo_choferes(resultado)
    if accion == "DECISION_CONSULTAR":
        decisiones = resultado.get("decisiones") or []
        if resultado.get("numero_guia"):
            return (f"Guía {resultado['numero_guia']}: {resultado.get('total', 0)} revisiones vigentes. "
                    "Consulta de solo lectura. Los valores y vínculos mostrados son registros existentes. "
                    "Esta lectura no compara obras ni demuestra que una obra sea duplicada de otra confirmada. "
                    "Las acciones declaradas no constituyen una recomendación ni acreditan sus precondiciones. "
                    "No puedo proponer una acción sobre una supuesta duplicación con esta evidencia. "
                    "No se aplicaron cambios ni se confirmó el destino.")
        return (f"{resultado.get('total', 0)} decisión(es) pendiente(s): "
                + "; ".join(f"{d['tipo']} guía {(d.get('documento') or {}).get('numero_guia')}" for d in decisiones)
                if decisiones else "No hay decisiones pendientes.")
    if accion == "OBRA_CONSULTAR":
        obras = resultado.get("obras") or []
        return (f"{resultado.get('total', 0)} obra(s): " + "; ".join(f"{o['nombre']} ({o['estado']})" for o in obras)
                if obras else "No encontré obras con ese nombre.")
    return str(resultado)


def _describir_resultado(resultado: Mapping[str, object]) -> str:
    partes = [f"Aplicado: {resultado.get('accion')}. Antes: {resultado.get('antes')}. Después: {resultado.get('despues')}."]
    reconciliacion = resultado.get("reconciliacion") or {}
    if reconciliacion:
        partes.append("Bandeja reconciliada." if reconciliacion.get("ejecutado")
                      else f"Bandeja no reconciliada ({reconciliacion.get('motivo')}).")
    if resultado.get("decisiones_retiradas"):
        partes.append(f"Decisiones retiradas: {len(resultado['decisiones_retiradas'])}.")
    revalidacion = resultado.get("revalidacion") or {}
    if revalidacion.get("focal"):
        partes.append("Revalidación focal ejecutada.")
    if (revalidacion.get("reporte") or {}).get("regenerado"):
        partes.append("Reporte de viajes regenerado.")
    return " ".join(partes)


# --------------------------------------------------------------- investigación previa


def registro_investigacion_obra(numero_guia: str, campos: tuple, resultado: Mapping | None,
                                creado_en: str) -> dict:
    """Resultado ESTRUCTURADO de una investigación (de sus expedientes, nunca
    del texto mostrado) para que la conversación pueda reutilizarlo.
    estado: PROPUESTA | SIN_PROPUESTA | AMBIGUA | FALLIDA | NO_SOLICITADA."""
    registro = {"numero_guia": str(numero_guia), "campo": "obra_destino", "creado_en": creado_en,
                "estado": "FALLIDA", "valor_documental": "", "propuesta_publicada": "",
                "nivel_evidencia": "", "evidencia_relevante": "", "fuentes": []}
    if "obra_destino" not in tuple(campos or ()):
        return {**registro, "estado": "NO_SOLICITADA"}
    if resultado is None:
        return registro
    registro["numero_transporte"] = str(resultado.get("numero_transporte") or "")
    expedientes = [e for e in resultado.get("expedientes") or []
                   if isinstance(e, Mapping) and e.get("CAMPO") == "obra_destino"]
    for expediente in expedientes:
        valor = str((expediente.get("HECHOS_DOCUMENTALES") or {}).get("valor_extraido") or "")
        if valor and not registro["valor_documental"]:
            registro["valor_documental"] = valor
    propuestas = [e for e in expedientes
                  if str(e.get("PROPUESTA") or "").strip()
                  and e.get("ACCION_RECOMENDADA") == "PROPONER_A_HUMANO"
                  and e.get("NIVEL_EVIDENCIA") in _NIVELES_PROPUESTA_REUTILIZABLE
                  and (e.get("EVALUACION_CANDIDATOS_EXTERNOS") or {}).get("estado") in (None, "PROPUESTA_RESOLUBLE")]
    if not propuestas:
        sin_busqueda = (resultado.get("BUSQUEDA_EXTERNA") or {}).get("estado") in {"FALLIDA", "NO_DISPONIBLE"}
        return {**registro, "estado": "FALLIDA" if sin_busqueda or not expedientes else "SIN_PROPUESTA"}
    distintas: list[str] = []
    for expediente in propuestas:
        nombre = str(expediente["PROPUESTA"]).strip()
        if not any(misma_identidad(nombre, previa) for previa in distintas):
            distintas.append(nombre)
    if len(distintas) != 1:
        return {**registro, "estado": "AMBIGUA"}
    elegido = propuestas[0]
    evaluacion = elegido.get("EVALUACION_CANDIDATOS_EXTERNOS") or {}
    fuentes: list[str] = []
    for evidencia in elegido.get("EVIDENCIA_EXTERNA") or []:
        referencias = (evidencia.get("referencias_fuente") or []) if isinstance(evidencia, Mapping) else []
        for referencia in referencias:
            if str(referencia).startswith("http") and referencia not in fuentes:
                fuentes.append(str(referencia))
    return {**registro, "estado": "PROPUESTA", "propuesta_publicada": distintas[0],
            "nivel_evidencia": str(elegido.get("NIVEL_EVIDENCIA") or ""),
            "evidencia_relevante": str((elegido.get("PREVIEW_OPERACIONAL") or {}).get("evidencia_relevante")
                                       or evaluacion.get("razon") or "")[:300],
            "fuentes": fuentes[:5]}


def _numero_calle(texto: object) -> str:
    """Número de calle del texto (primer token con dígitos), '' si no hay."""
    m = re.search(r"\b(\d{1,6}[A-Z]?)\b", str(texto or "").upper())
    return m.group(1) if m else ""


def registro_investigacion_destino(numero_guia: str, campos: tuple, resultado: Mapping | None,
                                   creado_en: str) -> dict:
    """Propuesta ESTRUCTURADA de dirección operacional de una investigación.

    Reutiliza el veredicto de `evaluar_candidatos` (dos fuentes públicas
    independientes verificadas, calle y comuna compatibles con el documento,
    vínculo con la obra/cliente de la guía; nunca propiedad ni titularidad)
    y además exige aquí, sin excepción: un número de calle publicado
    literalmente por TODAS las fuentes del candidato (nunca inferido), que no
    contradiga el número documental, y una sola dirección.
    estado: PROPUESTA | SIN_PROPUESTA | NUMERO_NO_SUSTENTADO | CONTRADICCION |
    AMBIGUA | FALLIDA | NO_SOLICITADA."""
    registro = {"numero_guia": str(numero_guia), "campo": "despachar_a_crudo", "creado_en": creado_en,
                "estado": "FALLIDA", "valor_documental": "", "propuesta_publicada": "", "calle": "",
                "numero": "", "comuna": "", "nivel_evidencia": "", "evidencia_relevante": "",
                "fuentes": [], "dominios": []}
    if "despachar_a_crudo" not in tuple(campos or ()):
        return {**registro, "estado": "NO_SOLICITADA"}
    if resultado is None:
        return registro
    expedientes = [e for e in resultado.get("expedientes") or []
                   if isinstance(e, Mapping) and e.get("CAMPO") == "despachar_a_crudo"]
    for expediente in expedientes:
        hechos = expediente.get("HECHOS_DOCUMENTALES") or {}
        valor = str(hechos.get("valor_extraido") or hechos.get("destino_original") or "")
        if valor and not registro["valor_documental"]:
            registro["valor_documental"] = valor
    propuestas = [e for e in expedientes
                  if str(e.get("PROPUESTA") or "").strip()
                  and e.get("ACCION_RECOMENDADA") == "PROPONER_A_HUMANO"
                  and e.get("NIVEL_EVIDENCIA") in _NIVELES_PROPUESTA_REUTILIZABLE
                  and (e.get("EVALUACION_CANDIDATOS_EXTERNOS") or {}).get("estado") == "PROPUESTA_RESOLUBLE"
                  and isinstance((e.get("EVALUACION_CANDIDATOS_EXTERNOS") or {}).get("propuesta"), Mapping)]
    if not propuestas:
        sin_busqueda = (resultado.get("BUSQUEDA_EXTERNA") or {}).get("estado") in {"FALLIDA", "NO_DISPONIBLE"}
        return {**registro, "estado": "FALLIDA" if sin_busqueda or not expedientes else "SIN_PROPUESTA"}
    candidatas: list[dict] = []
    for expediente in propuestas:
        evaluacion = expediente["EVALUACION_CANDIDATOS_EXTERNOS"]
        ganador = evaluacion["propuesta"]
        if any(v == "CONTRADICE" for v in (ganador.get("comparaciones") or {}).values()):
            return {**registro, "estado": "CONTRADICCION"}
        fuentes = [f for f in ganador.get("fuentes") or []
                   if isinstance(f, Mapping) and f.get("verificacion") == "VERIFICADA"]
        numeros = {_numero_calle(f.get("numero")) for f in fuentes}
        if not fuentes or len(numeros) != 1 or "" in numeros:
            return {**registro, "estado": "NUMERO_NO_SUSTENTADO"}
        numero = next(iter(numeros))
        documental = _numero_calle(evaluacion.get("numero_documental"))
        if documental and documental != numero:
            return {**registro, "estado": "CONTRADICCION"}
        patron = fuentes[0]
        candidatas.append({
            "calle": " ".join(str(patron.get("direccion") or "").split()),
            "numero": numero, "comuna": " ".join(str(patron.get("comuna") or "").split()),
            "nivel_evidencia": str(expediente.get("NIVEL_EVIDENCIA") or ""),
            "evidencia_relevante": str(evaluacion.get("razon") or "")[:300],
            "fuentes": [str(f.get("url")) for f in fuentes if str(f.get("url") or "").startswith("http")][:5],
            "dominios": [str(d) for d in ganador.get("fuentes_independientes") or []][:5],
        })
    claves = {(clave_identidad(c["calle"]), c["numero"], clave_identidad(c["comuna"])) for c in candidatas}
    if len(claves) != 1:
        return {**registro, "estado": "AMBIGUA"}
    elegida = candidatas[0]
    if not elegida["calle"] or not elegida["comuna"]:
        return {**registro, "estado": "SIN_PROPUESTA"}
    return {**registro, **elegida, "estado": "PROPUESTA",
            "propuesta_publicada": f"{elegida['calle']} {elegida['numero']}, {elegida['comuna']}"}


def _obra_por_identidad(obras: list, nombre: str) -> list:
    """Obras vigentes cuyo nombre canónico (o, si ninguna, un alias) es la
    misma identidad que `nombre`. Nunca fuzzy."""
    vigentes = [o for o in obras if o.estado_vigencia == "ACTIVO" and o.estado not in {"RECHAZADA", "INACTIVA"}]
    por_nombre = [o for o in vigentes if misma_identidad(o.nombre_canonico, nombre)]
    return por_nombre or [o for o in vigentes if any(misma_identidad(a, nombre) for a in o.aliases_documentales)]


_MOTIVO_SIN_CONFIRMACION_PREVIA = {
    "SIN_CONFIRMACION_COMPATIBLE": ("no encontré un destino confirmado por una persona para otra guía del mismo "
                                    "cliente y la misma obra cuyo destino en la guía diga lo mismo"),
    "CONFIRMACIONES_INCOMPATIBLES": "hay más de un destino confirmado posible y no elijo entre ellos",
    "IDENTIDAD_OBJETIVO_INSUFICIENTE": "no pude identificar sin ambigüedad el documento de esa guía",
}

_MOTIVO_NO_REUTILIZABLE = {
    "FALLIDA": "la investigación anterior no se completó, así que no hay propuesta que aplicar",
    "SIN_PROPUESTA": "la investigación anterior no encontró evidencia suficiente para proponer un valor",
    "AMBIGUA": "la investigación anterior encontró más de un valor posible y no elijo entre ellos",
    "CONTRADICCION": "la evidencia encontrada contradice lo que dice la guía",
    "NUMERO_NO_SUSTENTADO": ("las fuentes sólo sustentan la calle y la comuna; no completo el número "
                             "de calle sin evidencia"),
    "NO_SOLICITADA": "la investigación anterior no fue sobre ese dato",
}

# Presentación por campo: etiqueta visible, clave del preview (Desktop la
# rotula), consecuencias operacionales y frase de cierre.
_PRESENTACION_CAMPO = {
    "obra_destino": {
        "etiqueta": "Obra", "clave": "obra_destino",
        "respaldo": "Se usa la obra ya registrada en Atlas; el texto leído en la guía se conserva como respaldo.",
        "consecuencias": ["Se usa la obra ya registrada en Atlas; no se crea una obra nueva.",
                          "El texto leído en la guía se conserva como respaldo.",
                          "Atlas revisará la guía y su viaje."],
        "aplicado": "queda con la obra",
    },
    "despachar_a_crudo": {
        "etiqueta": "Destino", "clave": "destino",
        "respaldo": ("Se registra como destino operacional de la guía, se ubica en el mapa y se recalcula la "
                     "ruta del viaje; el texto leído en la guía se conserva como respaldo."),
        "consecuencias": ["Se registra el destino operacional y se cierra la revisión de destino pendiente.",
                          "Se ubica la dirección en el mapa y se recalcula la ruta del viaje.",
                          "El texto leído en la guía se conserva como respaldo."],
        "aplicado": "queda con el destino",
    },
    "planta_origen": {
        "etiqueta": "Planta de origen", "clave": "planta_origen",
        "respaldo": ("Se confirma la planta desde la revisión de origen pendiente; la ruta calculada con otra "
                     "planta deja de publicarse hasta recalcularse y la evidencia GPS/documental se conserva."),
        "consecuencias": ["Se aplica la revisión de origen pendiente con una planta confirmada del catálogo.",
                          "Si cambia la planta, la ruta calculada con la anterior deja de publicarse.",
                          "La evidencia GPS y documental original se conserva."],
        "aplicado": "queda con la planta de origen",
    },
}


def _campo_presentacion(presentacion: Mapping[str, str]) -> dict:
    return _PRESENTACION_CAMPO[presentacion.get("campo") or "obra_destino"]


def _mensaje_preview(presentacion: Mapping[str, str]) -> str:
    campo = _campo_presentacion(presentacion)
    etiqueta = campo["etiqueta"]
    evidencia = f"Evidencia: {presentacion['evidencia']}\n" if presentacion.get("evidencia") else ""
    if presentacion.get("origen_directo"):
        return (f"Empresa: {presentacion['empresa']}\nGuía: {presentacion['numero_guia']}\n"
                f"Planta de origen actual: {presentacion['antes'] or 'sin dato'}\n"
                f"Planta de origen propuesta: {presentacion['despues']}\n"
                + "".join(f"- {c}\n" for c in presentacion.get("consecuencias") or [])
                + "¿Confirmas? (sí / no)")
    return (f"Guía: {presentacion['numero_guia']}\n"
            f"{etiqueta} actual: {presentacion['antes'] or 'sin dato'}\n"
            f"{etiqueta} {'propuesta' if etiqueta == 'Obra' else 'propuesto'}: {presentacion['despues']}\n"
            f"{evidencia}{campo['respaldo']} ¿Confirmas? (sí / no)")


def _preview_publico(presentacion: Mapping[str, str], preview: Mapping[str, object]) -> dict:
    """Preview visible sin IDs, tokens, códigos ni nombres de acciones."""
    campo = _campo_presentacion(presentacion)
    obsoletas = (preview.get("afectados") or {}).get("decisiones_obsoletas") or []
    publico = {
        "entidad": {"numero_guia": presentacion["numero_guia"]},
        "valor_actual": {campo["clave"]: presentacion["antes"]},
        "valor_propuesto": {campo["clave"]: presentacion["despues"]},
        "afectados": {"total_guias": 1,
                      "total_decisiones": max(len(obsoletas), 1 if campo["clave"] == "destino" else 0)},
        "consecuencias": list(campo["consecuencias"]),
    }
    if presentacion.get("evidencia"):
        publico["evidencia"] = presentacion["evidencia"]
    if presentacion.get("origen_directo"):
        publico["entidad"]["empresa"] = presentacion["empresa"]
        publico["consecuencias"] = list(preview.get("consecuencias") or [])
        publico["afectados"]["total_guias"] = len((preview.get("afectados") or {}).get("guias") or []) or 1
    return publico


def _presentacion_catalogo_obra(preview: Mapping[str, object]) -> dict[str, str]:
    """Vista humana de una mutación de obra, sin IDs, tokens ni parámetros."""
    accion = str(preview.get("accion") or "")
    actual = preview.get("valor_actual") or {}
    propuesto = preview.get("valor_propuesto") or {}
    if accion == "OBRA_CORREGIR":
        return {"tipo": "obra_catalogo", "operacion": "CORREGIR",
                "antes": str(actual.get("nombre_canonico") or "sin dato"),
                "despues": str(propuesto.get("nombre_canonico") or "")}
    return {"tipo": "obra_catalogo", "operacion": "REGISTRAR", "antes": "no existe",
            "despues": str(propuesto.get("nombre_obra") or ""),
            "cliente": str(propuesto.get("cliente") or "")}


def _preview_catalogo_obra_publico(presentacion: Mapping[str, str]) -> dict:
    publico = {"entidad": {"tipo": "obra"},
               "valor_actual": {"nombre": presentacion["antes"]},
               "valor_propuesto": {"nombre": presentacion["despues"]},
               "revalidacion": "focal del catálogo de obras y conciliación de bandeja"}
    if presentacion.get("cliente"):
        publico["valor_propuesto"]["cliente"] = presentacion["cliente"]
    return publico


def _mensaje_preview_catalogo_obra(presentacion: Mapping[str, str]) -> str:
    if presentacion["operacion"] == "REGISTRAR":
        return (f"Obra actual: no existe.\nObra propuesta a crear: {presentacion['despues']}\n"
                f"Cliente explícito: {presentacion.get('cliente') or 'sin dato'}.\n"
                "Se creará sólo esta obra observada; no se crearán relaciones, destinos ni clientes. "
                "¿Confirmas? (sí / no)")
    return (f"Obra actual: {presentacion['antes']}\nCambio propuesto: {presentacion['despues']}\n"
            "La equivalencia del nombre actual se conserva como alias; no se alteran cliente ni relaciones. "
            "¿Confirmas? (sí / no)")


def _evidencia_visible(registro: Mapping[str, object]) -> str:
    """Evidencia operacional comprensible: razón + dominios, sin scores ni códigos."""
    razon = str(registro.get("evidencia_relevante") or "").strip().rstrip(".")
    dominios = [str(d) for d in registro.get("dominios") or [] if d]
    partes = [razon] if razon else []
    if dominios:
        partes.append("fuentes: " + ", ".join(dominios))
    return "; ".join(partes) + ("." if partes else "")


# --------------------------------------------------------------- operador


class OperadorB1:
    """Estado conversacional del preview pendiente + puente a la capa."""

    def __init__(self, raiz_atlas: str | Path, *, usuario: str = "JAVIER",
                 proveedor: ProveedorInterpretacionAcciones | None = None,
                 capa: CapaAccionesOperacionales | None = None, reloj=lambda: datetime.now(timezone.utc)):
        if not _ID.fullmatch(str(usuario or "")):
            raise ValueError("usuario inválido")
        self.raiz = Path(raiz_atlas)
        self.usuario = usuario
        self.proveedor = proveedor
        self.reloj = reloj
        self.capa = capa or CapaAccionesOperacionales(self.raiz, reloj=reloj)
        self._actual = self.raiz / "operacion" / "actual"
        self._ruta = self._actual / NOMBRE_ESTADO

    # ------------------------------------------------------------ estado

    def _leer(self) -> dict:
        import json
        try:
            datos = json.loads(self._ruta.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"schema_version": 1, "conversaciones": {}}
        if datos.get("schema_version") != 1:
            raise ValueError("estado conversacional con versión desconocida")
        return datos

    def pendiente(self, conversacion_id: str) -> dict | None:
        return (self._leer().get("conversaciones", {}).get(conversacion_id) or {}).get("pendiente")

    def _fijar(self, estado: dict, conversacion_id: str, clave: str, valor: dict | None) -> None:
        """Fija/borra una sola clave de la conversación sin tocar las demás."""
        conversaciones = estado.setdefault("conversaciones", {})
        conversacion = dict(conversaciones.get(conversacion_id) or {})
        if valor is None:
            conversacion.pop(clave, None)
        else:
            conversacion[clave] = valor
        if conversacion:
            conversaciones[conversacion_id] = conversacion
        else:
            conversaciones.pop(conversacion_id, None)
        escribir_json_atomico(self._ruta, estado)

    def _fijar_pendiente(self, estado: dict, conversacion_id: str, pendiente: dict | None) -> None:
        self._fijar(estado, conversacion_id, "pendiente", pendiente)

    def _olvidar_investigacion(self, estado: dict, conversacion_id: str) -> None:
        if "investigacion" in (estado.get("conversaciones", {}).get(conversacion_id) or {}):
            self._fijar(estado, conversacion_id, "investigacion", None)

    def investigacion_previa(self, conversacion_id: str) -> dict | None:
        return (self._leer().get("conversaciones", {}).get(conversacion_id) or {}).get("investigacion")

    # ------------------------------------------------------------ entrada

    def consultar(self, texto: str, *, derivar_operacionales: bool = False) -> dict:
        """Consulta sin locks ni estado conversacional; rechaza acciones antes de resolverlas."""
        from atlas_core.acciones_operacionales import ErrorAccionOperacional
        self.capa._ctx.sin_bloqueo = True
        try:
            return self._consultar(texto, derivar_operacionales=derivar_operacionales)
        except ErrorAccionOperacional as error:
            if error.codigo != "PUBLICACION_INCOMPLETA":
                raise
            return {"estado": "RECHAZADA", "codigo": error.codigo,
                    "mensaje": "Hay una corrección en publicación; vuelve a consultar en unos segundos."}
        finally:
            self.capa._ctx.sin_bloqueo = False

    def _consultar(self, texto: str, *, derivar_operacionales: bool = False) -> dict:
        from atlas_core import destinos_duplicados_b1 as duplicados
        if _orden_ruta(separar_contexto_revision(texto)[1]) or duplicados.interpretar_eleccion(texto) is not None:
            # Elegir la ubicación de un destino duplicado siempre prepara una propuesta.
            return ({"estado": "REQUIERE_OPERADOR"} if derivar_operacionales else
                    {"estado": "RECHAZADA", "mensaje": "SOLO CONSULTA: las acciones operacionales están deshabilitadas."})
        mencion_duplicado = duplicados.interpretar_consulta(texto)
        if mencion_duplicado is not None:
            return duplicados.responder_consulta(self.capa._ctx, mencion_duplicado)
        from atlas_core.consulta_revisiones_b1 import consultar_revisiones
        respuesta_revision = consultar_revisiones(self.capa._ctx, texto)
        if respuesta_revision is not None:
            return respuesta_revision
        from atlas_core.edicion_ficha_b1 import es_lote_ficha
        if es_lote_ficha(texto):
            # Cambios de la ficha: siempre una corrección (operador o rechazo).
            return ({"estado": "REQUIERE_OPERADOR"} if derivar_operacionales else
                    {"estado": "RECHAZADA", "mensaje": "SOLO CONSULTA: las acciones operacionales están deshabilitadas."})
        from atlas_core.destino_alcance_b1 import es_destino_con_alcance
        if es_destino_con_alcance(texto):
            # Destino de una o varias guías, un viaje o un transporte: siempre
            # una corrección (P0 02/12, 488742/0000373648).
            return ({"estado": "REQUIERE_OPERADOR"} if derivar_operacionales else
                    {"estado": "RECHAZADA", "mensaje": "SOLO CONSULTA: las acciones operacionales están deshabilitadas."})
        from atlas_core.ficha_consulta_b1 import responder_ficha
        ficha = responder_ficha(self.capa._ctx, texto)
        if ficha is not None:
            return ficha
        from atlas_core.aprobaciones_incidencias import es_decision, interpretar_decision, responder_aprobaciones
        if es_decision(texto) or interpretar_decision(texto) is not None:
            # «Aprobado»/«Rechazado» de una incidencia: siempre una escritura.
            return ({"estado": "REQUIERE_OPERADOR"} if derivar_operacionales else
                    {"estado": "RECHAZADA", "mensaje": "SOLO CONSULTA: las acciones operacionales están deshabilitadas."})
        aprobaciones = responder_aprobaciones(self.capa.raiz, texto)
        if aprobaciones is not None:
            return aprobaciones
        if separar_contexto_revision(texto)[0] or es_correccion_por_guia_y_transporte(texto):
            # Lo escrito en una tarjeta de Revisión siempre es una corrección.
            return ({"estado": "REQUIERE_OPERADOR"} if derivar_operacionales else
                    {"estado": "RECHAZADA", "mensaje": "SOLO CONSULTA: las acciones operacionales están deshabilitadas."})
        if derivar_operacionales and (es_confirmacion(texto) or es_cancelacion(texto)
                                      or es_confirmacion_discrepancia(texto)):
            return {"estado": "REQUIERE_OPERADOR"}
        try:
            intencion = self._interpretar(texto)
        except ErrorContratoInterpretacion as error:
            return {"estado": "RECHAZADA", "mensaje": str(error)}
        if intencion is None:
            original_adicional, plano_adicional = _limpio(texto)
            if _adicional_guias(original_adicional, plano_adicional)[1]:
                # Orden de adicional que no se puede separar: la aclaración
                # la da el operador; nunca se interpreta como consulta ni
                # como corrección de otro campo (p. ej. material).
                return ({"estado": "REQUIERE_OPERADOR"} if derivar_operacionales else
                        {"estado": "RECHAZADA", "mensaje": "SOLO CONSULTA: las acciones operacionales están deshabilitadas."})
            return {"estado": "NO_INTERPRETADA", "mensaje": "Continúe con la consulta de viajes."}
        definicion = ACCIONES.get(intencion.accion)
        if definicion is None or definicion.riesgo != LECTURA:
            if derivar_operacionales:
                return {"estado": "REQUIERE_OPERADOR"}
            return {"estado": "RECHAZADA", "mensaje": "SOLO CONSULTA: las acciones operacionales están deshabilitadas."}
        return self._instruccion({"conversaciones": {}}, "solo-consulta", texto)

    def atender(self, conversacion_id: str, texto: str) -> dict:
        if not _ID.fullmatch(str(conversacion_id or "")):
            return {"estado": "RECHAZADA", "mensaje": "conversación inválida"}
        from atlas_core import destinos_duplicados_b1 as duplicados
        mencion_duplicado = duplicados.interpretar_consulta(texto)
        if mencion_duplicado is not None:
            return duplicados.responder_consulta(self.capa._ctx, mencion_duplicado)  # solo lectura
        from atlas_core.consulta_revisiones_b1 import consultar_revisiones
        respuesta_revision = consultar_revisiones(self.capa._ctx, texto)
        if respuesta_revision is not None:
            return respuesta_revision
        from atlas_core.ficha_consulta_b1 import responder_ficha
        ficha = responder_ficha(self.capa._ctx, texto)
        if ficha is not None:
            return ficha  # solo lectura: no toca la conversación ni su preview
        from atlas_core.aprobaciones_incidencias import es_decision, responder_aprobaciones
        aprobaciones = responder_aprobaciones(self.capa.raiz, texto)
        if aprobaciones is not None:
            return aprobaciones  # solo lectura, igual que la ficha
        try:
            with bloqueo_sesion(self._actual, "b1_operador_conversaciones"):
                estado = self._leer()
                from atlas_core.edicion_ficha_b1 import es_lote_ficha, previsualizar_lote
                if es_lote_ficha(texto):
                    self._olvidar_investigacion(estado, conversacion_id)
                    return previsualizar_lote(self, estado, conversacion_id, texto, actor=ACTOR_B1, origen=ORIGEN_B1)
                if es_decision(texto):
                    self._olvidar_investigacion(estado, conversacion_id)
                    return self._decision_aprobacion(estado, conversacion_id, texto)
                from atlas_core.aprobaciones_incidencias import interpretar_decision
                orden_aprobacion = interpretar_decision(texto)
                if orden_aprobacion is not None:
                    self._olvidar_investigacion(estado, conversacion_id)
                    return self._decision_aprobacion_natural(estado, conversacion_id, texto, orden_aprobacion)
                decision_id, texto = separar_contexto_revision(texto)
                # El ofrecimiento de registrar una obra vale sólo para el mensaje
                # inmediatamente siguiente, en la misma conversación y tarjeta.
                oferta_obra = self._tomar_oferta_obra(estado, conversacion_id)
                if es_confirmacion_discrepancia(texto):
                    self._olvidar_investigacion(estado, conversacion_id)
                    return self._resultado_en_tarjeta(
                        decision_id, self._confirmar(estado, conversacion_id, discrepancia_rut=True))
                if es_confirmacion(texto):
                    self._olvidar_investigacion(estado, conversacion_id)
                    siguiente = ((estado.get("conversaciones", {}).get(conversacion_id) or {}).get("pendiente") or {}).get("siguiente")
                    resultado = self._confirmar(estado, conversacion_id)
                    return self._resultado_en_tarjeta(
                        decision_id, self._continuar_correccion(estado, conversacion_id, siguiente, resultado))
                if es_cancelacion(texto):
                    self._olvidar_investigacion(estado, conversacion_id)
                    tenia = (estado.get("conversaciones", {}).get(conversacion_id) or {}).get("pendiente")
                    self._fijar_pendiente(estado, conversacion_id, None)
                    return {"estado": "CANCELADA" if tenia else "SIN_PREVIEW_PENDIENTE",
                            "mensaje": "Operación pendiente descartada." if tenia else "No había nada pendiente."}
                registro = self._registro_obra_ofrecida(estado, conversacion_id, decision_id, texto, oferta_obra)
                if registro is not None:
                    return registro
                orden = _orden_ruta(texto)
                if orden and not decision_id:
                    return self._proponer_ruta(estado, conversacion_id, orden[1], texto, solo=bool(orden[2]))
                eleccion_duplicado = duplicados.interpretar_eleccion(texto)
                if eleccion_duplicado is not None and not decision_id:
                    self._olvidar_investigacion(estado, conversacion_id)
                    self._fijar_pendiente(estado, conversacion_id, None)
                    return duplicados.proponer(self, estado, conversacion_id, *eleccion_duplicado, texto,
                                               actor=ACTOR_B1, origen=ORIGEN_B1)
                if decision_id:
                    return self._instruccion_revision(estado, conversacion_id, decision_id, texto)
                destino_alcance = self._instruccion_destino_alcance(estado, conversacion_id, texto)
                if destino_alcance is not None:
                    return destino_alcance
                por_folio = self._instruccion_folio_transporte(estado, conversacion_id, texto)
                if por_folio is not None:
                    return por_folio
                por_transporte = self._instruccion_guia_transporte(estado, conversacion_id, texto)
                if por_transporte is not None:
                    return por_transporte
                return self._instruccion(estado, conversacion_id, texto)
        except SesionOcupadaError:
            return {"estado": "RECHAZADA", "mensaje": "Otra operación de esta conversación está en curso."}

    def _resultado_en_tarjeta(self, decision_id: str, respuesta: dict) -> dict:
        """P0 10/12 (493365): la confirmación hecha desde una tarjeta de
        Revisión dice siempre qué pasó con ESA tarjeta, leyendo la bandeja ya
        regenerada: resuelta, o qué sigue faltando. Nunca un «nada pendiente»
        mudo. Fuera de una tarjeta, la respuesta no cambia."""
        if not decision_id or respuesta.get("estado") not in {"EJECUTADA", "SIN_PREVIEW_PENDIENTE"}:
            return respuesta
        try:
            decisiones = [d for d in self.capa._ctx.decisiones() if isinstance(d, dict)
                          and str(d.get("estado", "PENDIENTE")).upper() == "PENDIENTE"]
        except Exception:  # noqa: BLE001 -- sin bandeja legible no se afirma nada sobre la tarjeta
            return respuesta
        tarjeta = next((d for d in decisiones if d.get("decision_id") == decision_id), None)
        if respuesta.get("estado") == "SIN_PREVIEW_PENDIENTE":
            if tarjeta is None:
                mensaje = ("No se aplicó ningún cambio ahora: esta revisión ya no está pendiente. "
                           "Actualiza Revisión de Atlas.")
            else:
                mensaje = ("No se aplicó ningún cambio: esta tarjeta no tiene una corrección preparada para "
                           f"confirmar. Falta: {explicar_revision(tarjeta)} Escribe el dato correcto en la tarjeta "
                           "para preparar la vista previa.")
            return {**respuesta, "mensaje": mensaje,
                    "revision_tarjeta": {"decision_id": decision_id, "resuelta": tarjeta is None, "pendientes": (
                        [] if tarjeta is None else [resumen_revision(tarjeta)])}}
        documento = None
        for fuente in (respuesta.get("preview") or {}, respuesta.get("resultado") or {}):
            entidad = fuente.get("entidad") if isinstance(fuente, dict) else None
            if isinstance(entidad, dict) and entidad.get("id"):
                documento = str(entidad["id"])
        restantes = [d for d in decisiones if d.get("decision_id") == decision_id or (
            documento and str((d.get("documento") or {}).get("archivo") or "") == documento)]
        if not restantes:
            if respuesta.get("ruta_pendiente"):
                # Política 2B: no se vuelve a preguntar una dirección que la persona
                # ya confirmó; la causa de la ruta se dice aquí, no se oculta.
                cierre = (" La tarjeta de Revisión se cerró porque confirmaste el destino; la ruta sigue pendiente "
                          "hasta corregir la dirección.")
            else:
                cierre = " La revisión de la tarjeta quedó resuelta."
            return {**respuesta, "mensaje": f"{respuesta.get('mensaje', '')}{cierre}".strip(),
                    "revision_tarjeta": {"decision_id": decision_id, "resuelta": True, "pendientes": [],
                                         "ruta_pendiente": respuesta.get("ruta_pendiente", "")}}
        faltan = " ".join(f"{explicar_revision(d)}" for d in restantes[:3])
        return {**respuesta, "mensaje": f"{respuesta.get('mensaje', '')} La guía sigue con revisión pendiente: {faltan}".strip(),
                "revision_tarjeta": {"decision_id": decision_id, "resuelta": False,
                                     "pendientes": [resumen_revision(d) for d in restantes]}}

    def _decision_aprobacion_natural(self, estado: dict, conversacion_id: str, texto: str, orden: dict) -> dict:
        """«Aprueba la estadía del viaje X» / «Rechaza la doble vuelta de la
        guía X» / «Aprueba las estadías de las guías X e Y»: se identifica una
        única incidencia por cada número y se usa la MISMA acción (vista previa
        + «sí»). Si algo no se identifica, nada se prepara."""
        from atlas_core.aprobaciones_incidencias import ReglasAprobacionInvalidas, resolver_objetivos
        problemas = [orden["problema"]] if orden.get("problema") else []
        resolucion = {"transportes": []}
        if not problemas:
            try:
                resolucion = resolver_objetivos(self.capa.raiz, orden, self.capa._ctx.filas())
            except ReglasAprobacionInvalidas as error:
                problemas = [f"las reglas de aprobación de la empresa no son válidas: {error}"]
            problemas += resolucion.get("problemas") or []
        if problemas:
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "accion": "INCIDENCIA_RESOLVER_APROBACION",
                    "mensaje": "No se registró ninguna decisión: " + "; ".join(problemas) + "."}
        parametros = {"transportes": resolucion["transportes"], "categoria": orden["categoria"],
                      "decision": orden["decision"]}
        if orden.get("observacion"):
            parametros["observacion"] = orden["observacion"][:300]
        if orden.get("compensar"):
            parametros["compensar_con_estadia"] = True
        return self._decision_aprobacion(estado, conversacion_id, texto, parametros=parametros,
                                         referencia=str(texto)[:500])

    def _decision_aprobacion(self, estado: dict, conversacion_id: str, texto: str, *,
                             parametros: dict | None = None, referencia: str = "Aprobaciones B1") -> dict:
        """Botón «Aprobado»/«Rechazado» de una incidencia (o una orden en
        lenguaje natural ya identificada): vista previa por la capa canónica;
        sólo el «sí» de la persona la registra."""
        from atlas_core.aprobaciones_incidencias import ACCION, parametros_de_decision
        parametros = parametros if parametros is not None else parametros_de_decision(texto)
        preview = self.capa.previsualizar(ACCION, parametros, actor=ACTOR_B1, origen=ORIGEN_B1,
                                          referencia=referencia)
        if preview.get("estado") == "SIN_CAMBIOS":
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "SIN_CAMBIOS", "accion": ACCION,
                    "mensaje": "Esa decisión ya está registrada así; no hay nada que confirmar."}
        if preview.get("estado") != "PREVIEW":
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "RECHAZADA", "accion": ACCION, "codigo": preview.get("codigo"),
                    "mensaje": f"No se registró ninguna decisión: {preview.get('mensaje') or 'no se puede preparar'}."}
        self._fijar_pendiente(estado, conversacion_id, {
            "token": preview["token"], "accion": ACCION, "parametros": parametros,
            "referencia": referencia, "creado_en": self.reloj().isoformat()})
        propuesto = preview.get("valor_propuesto") or {}
        publico = {k: v for k, v in preview.items() if k != "token"}
        tablas = [{"tipo": "aprobacion_preview", "resumen": "",
                   "columnas": ["Viaje (transporte)", "Incidencia", "Estado actual", "Decisión del mandante",
                                "Observación de resolución"],
                   "filas": propuesto.get("filas") or []}]
        decision = "la aprobación" if parametros.get("decision") == "APROBADO" else "el rechazo"
        return {"estado": "PREVIEW_PENDIENTE", "accion": ACCION, "preview": publico, "tablas": tablas,
                "mensaje": f"Registrar {decision} del mandante. La observación original se conserva; aprobar no "
                           "es pago ni facturación. ¿Confirmas? (sí / no)"}

    def _interpretar(self, texto: str) -> Intencion | None:
        intencion = interpretar_determinista(texto)
        if intencion is not None:
            if intencion.accion in {ACCION_INVESTIGAR_REVISION, ACCION_DESDE_INVESTIGACION,
                                    ACCION_DESTINO_CONFIRMADO_PREVIO}:
                return intencion
            return validar_intencion(intencion)
        if self.proveedor is None:
            return None
        from atlas_core.acciones_operacionales import catalogo_acciones
        propuesta = self.proveedor.interpretar(str(texto), catalogo_acciones())
        interpretada = None if propuesta is None else intencion_desde_modelo(propuesta)
        if interpretada and interpretada.accion == "DOCUMENTO_CONFIRMAR_ERROR_DOCUMENTAL_AZA":
            return None  # Sólo la declaración explícita determinista autoriza esta ruta.
        return interpretada

    def _tiene_destino_confirmado(self, parametros: Mapping[str, object]) -> bool:
        from atlas_core.destino_operacional import TIPO
        guia, archivo = str(parametros.get("numero_guia") or ""), str(parametros.get("archivo") or "")
        vista = self.capa._ctx.instantanea_documental()
        archivos = {str(f.get("archivo") or "") for f in vista["filas"]
                    if (archivo and f.get("archivo") == archivo) or (not archivo and str(f.get("numero_guia") or "") == guia)}
        return len(archivos) == 1 and any(
            isinstance(a, dict) and a.get("tipo") == TIPO and (a.get("documento") or {}).get("archivo") in archivos
            for a in vista["ledger"].get("aplicaciones") or [])

    # ------------------------------------------------- obra nueva ofrecida

    def _ofrecer_registro_obra(self, estado: dict, conversacion_id: str, mencion: str, parametros: Mapping[str, object],
                               candidatos: list, revision: tuple[Mapping[str, object], str] | None,
                               texto: str) -> dict | None:
        """La obra pedida para una guía no existe en el catálogo de OBRAS.
        No se crea nada: se ofrece el registro oficial (OBRA_REGISTRAR, con
        cliente explícito, preview y confirmación) y, sólo si la persona lo
        pide en el mensaje siguiente, la corrección de la guía queda encadenada
        con su propia vista previa y confirmación. None si la orden no
        identifica un documento único (se responde como antes)."""
        from atlas_core.catalogo_clientes import CatalogoClientes
        guia, archivo = str(parametros.get("numero_guia") or ""), str(parametros.get("archivo") or "")
        filas = [f for f in self.capa._ctx.filas()
                 if (str(f.get("archivo") or "").strip() == archivo if archivo
                     else str(f.get("numero_guia") or "").strip() == guia)]
        if len(filas) != 1:
            return None
        documento = f"la guía {guia}" if guia.isdigit() else "este documento"
        compacta = re.sub(r"[^A-Z0-9]", "", _clave_obra(mencion))
        casi = [o for o in self.capa._ctx.catalogo_obras().listar_obras()
                if o.estado_vigencia == "ACTIVO" and o.estado not in {"RECHAZADA", "INACTIVA"} and compacta
                and compacta in {re.sub(r"[^A-Z0-9]", "", _clave_obra(x)) for x in (o.nombre_canonico, *o.aliases_documentales)}]
        if casi:
            # Sólo difiere en puntuación o espacios de una obra existente: se
            # propone ésa; registrar otra sería un duplicado.
            listado = "; ".join(o.nombre_canonico for o in casi)
            return {"estado": "ACLARACION_REQUERIDA", "accion": "DOCUMENTO_ASIGNAR_OBRA",
                    "candidatos": [{"obra_id": o.obra_id, "nombre": o.nombre_canonico} for o in casi],
                    "mensaje": f"«{mencion}» no coincide exactamente con una obra, pero equivale a: {listado}. "
                               f"Repite la corrección de {documento} con ese nombre. No se corrigió ni se creó nada."}
        clientes = CatalogoClientes(self.capa._ctx.archivos["clientes"]).listar()
        del_documento = resolver_cliente(clientes, str(filas[0].get("cliente") or ""))
        cliente = str(del_documento["nombre"]) if del_documento["estado"] == "RESUELTO" else ""
        es_cliente = resolver_cliente(clientes, mencion)["estado"] == "RESUELTO"
        decision_id = str(revision[0].get("decision_id") or "") if revision else ""
        self._fijar(estado, conversacion_id, "oferta_obra", {
            "obra": mencion, "decision_id": decision_id, "documento": documento,
            "siguiente": {"decision_id": decision_id, "texto": revision[1] if revision else str(texto),
                          **({"alternativa": f"La obra de la guía {guia} es {mencion}"}
                             if revision and guia.isdigit() else {})},
            "creado_en": self.reloj().isoformat()})
        listado = "; ".join(str(c["nombre"]) for c in candidatos)
        orden = f"registra la obra {mencion} para el cliente {cliente or '<cliente existente>'}"
        mensaje = (f"«{mencion}» no está registrada en el catálogo de obras"
                   + (f" (sí existe como cliente, y un cliente no es una obra)" if es_cliente else "")
                   + (f". ¿Te refieres a alguna de estas? {listado}" if candidatos else "")
                   + f". No se corrigió ni se creó nada. Si es una obra nueva, escribe: «{orden}». Te mostraré el "
                   f"registro para que lo confirmes y, después, la corrección de {documento} por separado.")
        return {"estado": "ACLARACION_REQUERIDA", "accion": "DOCUMENTO_ASIGNAR_OBRA", "candidatos": candidatos,
                "registro_ofrecido": {"obra": mencion, **({"cliente": cliente} if cliente else {})},
                "mensaje": mensaje}

    def _tomar_oferta_obra(self, estado: dict, conversacion_id: str) -> dict | None:
        oferta = (estado.get("conversaciones", {}).get(conversacion_id) or {}).get("oferta_obra")
        if oferta is not None:
            self._fijar(estado, conversacion_id, "oferta_obra", None)
        return oferta if isinstance(oferta, dict) else None

    def _registro_obra_ofrecida(self, estado: dict, conversacion_id: str, decision_id: str, texto: str,
                                oferta: dict | None) -> dict | None:
        """«registra la obra X …» justo después de ofrecerla para una guía:
        el registro sigue el canal oficial (preview + confirmación) y deja
        encadenada la corrección de la guía, que se confirma por separado.
        Cualquier otro mensaje sigue su curso normal."""
        if oferta is None or str(oferta.get("decision_id") or "") != decision_id:
            return None
        try:
            intencion = interpretar_determinista(texto)
        except ErrorContratoInterpretacion:
            return None
        if (intencion is None or intencion.accion != "OBRA_REGISTRAR"
                or _clave_obra(str(intencion.parametros.get("nombre_obra") or "")) != _clave_obra(str(oferta["obra"]))):
            return None
        siguiente = oferta["siguiente"]
        respuesta = self._instruccion(estado, conversacion_id, texto)
        if respuesta.get("estado") == "SIN_CAMBIOS":
            # Ya registrada (p. ej. por otra persona): se reutiliza, sin duplicar.
            return self._continuar_correccion(estado, conversacion_id, siguiente, {
                "estado": "EJECUTADA", "mensaje": f"La obra {oferta['obra']} ya existe; no se crea otra."})
        return self._dejar_siguiente(estado, conversacion_id, respuesta, dict(siguiente),
                                     f"Al confirmar el registro te mostraré la corrección de {oferta['documento']} "
                                     "para que la confirmes por separado.")

    def _dejar_siguiente(self, estado: dict, conversacion_id: str, respuesta: dict, siguiente: dict, aviso: str) -> dict:
        """Una orden con dos correcciones: cada una conserva su propia vista
        previa, confirmación y auditoría; si no se confirma, la otra no ocurre."""
        pendiente = (estado.get("conversaciones", {}).get(conversacion_id) or {}).get("pendiente")
        if respuesta.get("estado") == "PREVIEW_PENDIENTE" and pendiente:
            self._fijar_pendiente(estado, conversacion_id, {**pendiente, "siguiente": siguiente})
            respuesta = {**respuesta, "mensaje": f"{respuesta.get('mensaje', '')} {aviso}".strip()}
        return respuesta

    def _continuar_correccion(self, estado: dict, conversacion_id: str, siguiente: object, resultado: dict) -> dict:
        if not isinstance(siguiente, dict) or resultado.get("estado") != "EJECUTADA":
            return resultado
        texto = str(siguiente.get("texto") or "")
        decision_id = str(siguiente.get("decision_id") or "")
        respuesta = (self._instruccion_revision(estado, conversacion_id, decision_id, texto) if decision_id
                     else self._instruccion(estado, conversacion_id, texto))
        if respuesta.get("codigo") == "REVISION_NO_PENDIENTE" and siguiente.get("alternativa"):
            # La confirmación anterior retiró la tarjeta: misma corrección por número de guía.
            respuesta = self._instruccion(estado, conversacion_id, str(siguiente["alternativa"]))
        return {**respuesta, "aplicado_previo": resultado.get("mensaje", ""),
                "mensaje": f"{resultado.get('mensaje', '')} {respuesta.get('mensaje', '')}".strip()}

    def _correccion_compuesta(self, estado: dict, conversacion_id: str, decision_id: str, partes: tuple[str, str]) -> dict:
        obra, direccion = partes
        return self._dejar_siguiente(estado, conversacion_id, self._instruccion_revision(estado, conversacion_id, decision_id, obra),
                                     {"decision_id": decision_id, "texto": direccion},
                                     "Al confirmar te mostraré la dirección para que la confirmes por separado.")

    def _instruccion_folio_transporte(self, estado: dict, conversacion_id: str, texto: str) -> dict | None:
        """Folio de un documento sin folio leído, por su transporte: el único
        documento sin folio del transporte; nunca se elige entre varios. Usa
        la corrección de folio existente (vista previa, confirmación, ledger)."""
        pedido = folio_por_transporte(texto)
        if pedido is None:
            return None
        transporte, folio = pedido
        from atlas_core import numero_transporte as transporte_aza
        # P-028: lo escrito, con o sin ceros iniciales, se lleva a su forma
        # canónica y se compara EXACTO con el dato guardado (una lectura OCR
        # incompleta nunca se toma como ese viaje).
        buscado = transporte_aza.canonico(transporte) or str(transporte).strip()
        filas = [f for f in self.capa._ctx.filas() if str(f.get("numero_transporte") or "").strip() == buscado]
        if any(str(f.get("numero_guia") or "").strip() == folio for f in filas):
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "SIN_CAMBIOS", "mensaje": (
                f"La guía {folio} ya está registrada en el transporte {transporte}; no hay nada que confirmar.")}
        sin_folio = [f for f in filas if not str(f.get("numero_guia") or "").strip().isdigit()]
        if len(sin_folio) != 1:
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "candidatos": [], "mensaje": (
                f"No identifiqué un único documento sin folio en el transporte {transporte} "
                f"({len(sin_folio)} encontrados). No se corrigió nada.")}
        fila = sin_folio[0]
        intencion = Intencion("DOCUMENTO_CORREGIR_NUMERO_GUIA", {
            "numero_guia": str(fila.get("numero_guia") or "").strip(), "numero_guia_corregido": folio,
            "archivo": str(fila.get("archivo") or "").strip(),
            "referencia": f"B1, transporte {transporte}: {' '.join(str(texto).split())}"[:500]})
        respuesta = self._instruccion(estado, conversacion_id, texto, intencion_revision=intencion)
        if respuesta.get("estado") == "PREVIEW_PENDIENTE":
            datos = ", ".join(f"{n} {fila.get(c)}" for n, c in (("chofer", "chofer"), ("fecha", "fecha"))
                              if str(fila.get(c) or "").strip())
            if datos:
                respuesta = {**respuesta, "mensaje": f"Documento del transporte {transporte}: {datos}. {respuesta.get('mensaje', '')}"}
        return respuesta

    def _instruccion_destino_alcance(self, estado: dict, conversacion_id: str, texto: str) -> dict | None:
        """«El destino de la(s) guía(s) A, B / del viaje T / del transporte T es
        X»: lote de la acción oficial de destino, un documento por guía. Una
        sola guía que el camino individual ya entiende sigue por ese camino."""
        from atlas_core.destino_alcance_b1 import ErrorAlcanceDestino, interpretar, previsualizar
        try:
            alcance = interpretar(texto)
        except ErrorAlcanceDestino as error:
            self._olvidar_investigacion(estado, conversacion_id)
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "RECHAZADA", "accion": "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL", "mensaje": str(error)}
        if alcance is None:
            return None
        if len(alcance.guias) == 1 and not alcance.transportes and not alcance.guias_de_viaje:
            try:
                individual = interpretar_determinista(texto)
            except ErrorContratoInterpretacion:
                individual = None
            if individual is not None and individual.accion == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL":
                return None
        self._olvidar_investigacion(estado, conversacion_id)
        respuesta = previsualizar(self, estado, conversacion_id, alcance, actor=ACTOR_B1, origen=ORIGEN_B1)
        if respuesta.get("estado") != "PREVIEW_PENDIENTE":
            self._fijar_pendiente(estado, conversacion_id, None)
        return respuesta

    def _instruccion_guia_transporte(self, estado: dict, conversacion_id: str, texto: str) -> dict | None:
        """«Guía N, transporte T: …» identifica un documento aunque su folio
        no se haya leído. Sin un documento único no se elige ninguno."""
        original, plano = _limpio(texto)
        m = _GUIA_Y_TRANSPORTE.match(plano)
        if m is None:
            return None
        guia, transporte = m.group("guia"), m.group("transporte")
        resto = original[m.start("resto"):m.end("resto")].strip()
        partes = separar_obra_y_direccion(resto)
        material = _MATERIAL_SUELTO.match(_plano(resto))
        obra_sola = _obra_suelta(resto)
        direccion_sola = _obra_suelta(resto, _DIRECCION_SUELTA)
        if partes is None and material is None and not obra_sola and not direccion_sola:
            return None
        from atlas_core import numero_transporte as transporte_aza
        # P-028: lo escrito, con o sin ceros iniciales, se lleva a su forma
        # canónica y se compara EXACTO con el dato guardado (una lectura OCR
        # incompleta nunca se toma como ese viaje).
        buscado = transporte_aza.canonico(transporte) or str(transporte).strip()
        filas = [f for f in self.capa._ctx.filas() if str(f.get("numero_transporte") or "").strip() == buscado]
        propias = [f for f in filas if str(f.get("numero_guia") or "").strip() == guia]
        if not propias and (partes is not None or obra_sola or direccion_sola):
            propias = [f for f in filas if not str(f.get("numero_guia") or "").strip().isdigit()]
        if len(propias) != 1:
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "candidatos": [], "mensaje": (
                f"No identifiqué un documento único para la guía {guia} del transporte {transporte}. No se corrigió nada.")}
        if material is not None:
            if not str(propias[0].get("numero_guia") or "").strip().isdigit():
                return None
            valor = resto[material.start("valor"):material.end("valor")].strip()
            return self._instruccion(estado, conversacion_id, f"El material de la guía {guia} es {valor}")
        archivo = str(propias[0].get("archivo") or "").strip()
        tarjetas = [d for d in self.capa._ctx.decisiones() if d.get("estado", "PENDIENTE") == "PENDIENTE"
                    and str((d.get("documento") or {}).get("archivo") or "").strip() == archivo
                    and d.get("tipo") == "DESTINO_NO_RESUELTO"]
        if len(tarjetas) == 1 and (obra_sola or direccion_sola):
            canonica = f"la obra es {obra_sola}" if obra_sola else f"la dirección es {direccion_sola}"
            return self._instruccion_revision(estado, conversacion_id, str(tarjetas[0]["decision_id"]), canonica)
        if len(tarjetas) == 1:
            return self._correccion_compuesta(estado, conversacion_id, str(tarjetas[0]["decision_id"]), partes)
        if not str(propias[0].get("numero_guia") or "").strip().isdigit():
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "candidatos": [], "mensaje": (
                "El documento no tiene folio leído y no hay una única tarjeta de revisión que lo identifique. No se corrigió nada.")}
        if obra_sola:
            return self._instruccion(estado, conversacion_id, f"La obra de la guía {guia} es {obra_sola}")
        if direccion_sola:
            return self._instruccion(estado, conversacion_id, f"El destino de la guía {guia} es {direccion_sola}")
        obra, direccion = (p.split(" es ", 1)[1] for p in partes)
        return self._dejar_siguiente(estado, conversacion_id, self._instruccion(estado, conversacion_id, f"La obra de la guía {guia} es {obra}"),
                                     {"decision_id": "", "texto": f"El destino de la guía {guia} es {direccion}"},
                                     "Al confirmar te mostraré la dirección para que la confirmes por separado.")

    def _proponer_ruta(self, estado, conversacion_id, guia, texto, archivo="", solo=False):
        self._fijar_pendiente(estado, conversacion_id, None)
        if not guia:
            return {"estado": "ACLARACION_REQUERIDA", "mensaje": "Indica «Recalcular ruta guía 473425» con el folio correspondiente."}
        p = {"numero_guia": guia, "solo": solo}
        if archivo:
            p["archivo"] = archivo
        respuesta = self._previsualizar(estado, conversacion_id, Intencion("DOCUMENTO_RECALCULAR_RUTA", p), p, texto)
        if respuesta.get("codigo") == "UBICACIONES_CONTRADICTORIAS":
            from atlas_core.destinos_duplicados_b1 import responder_consulta
            alternativas = responder_consulta(self.capa._ctx, respuesta["mensaje"])
            if archivo:
                alternativas["mensaje"] += (" Cuando verifiques cuál es la correcta, escribe aquí «es la 1» o «es la 2»"
                                            " (o pega el enlace de Google Maps del punto correcto si no es ninguna).")
            return alternativas
        return respuesta

    def _revision_ruta_ubicacion(self, estado: dict, conversacion_id: str, decision: Mapping[str, object],
                                 texto: str, archivo: str, fila: Mapping[str, object]) -> dict | None:
        """P-028: tarjeta de ruta de un destino YA confirmado. Desde la propia
        tarjeta la persona puede (a) pegar el enlace de Google Maps o la
        coordenada del punto que verificó, o (b) elegir una de las
        ubicaciones registradas («es la 2») cuando hay varias. None si el
        texto no es ninguna de las dos (sigue la interpretación general)."""
        import json
        from atlas_core import destinos_duplicados_b1 as duplicados
        from atlas_core import ubicacion_destino_humano as udh
        from atlas_core.destino_operacional import destino_vigente
        guia = _guia_revision(decision)
        referencia = f"B1, tarjeta {decision.get('decision_id')}: {' '.join(str(texto).split())}"[:500]
        punto = udh.coordenada_escrita(texto)
        if punto is not None:
            intencion = Intencion("DOCUMENTO_UBICAR_DESTINO", {
                "numero_guia": guia, "archivo": archivo, "latitud": punto[0], "longitud": punto[1],
                "referencia": referencia})
            return self._instruccion(estado, conversacion_id, texto, intencion_revision=intencion)
        if punto is None and re.search(r"(?:maps\.app\.goo\.gl|goo\.gl/maps)/", str(texto), re.I):
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "mensaje": (
                "Ese enlace corto de Google Maps no trae el punto escrito. Ábrelo, copia la dirección completa de la "
                "barra del navegador (la que contiene «@-33…») o mantén presionado el punto y copia sus coordenadas. "
                "No se corrigió nada.")}
        if udh.coordenada_imprecisa(texto):
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "mensaje": (
                "Esa coordenada tiene muy pocos decimales para ubicar una entrega. Pega el enlace de Google Maps del "
                "punto (Compartir → Copiar enlace) o una coordenada con al menos 4 decimales, por ejemplo "
                "«-33.4569, -70.6483». No se corrigió nada.")}
        eleccion = duplicados.interpretar_eleccion(texto)
        if eleccion is None:
            m = re.fullmatch(r"\s*(?:(?:LA\s+)?UBICACION\s+(?:CORRECTA\s+)?(?:ES\s+)?(?:LA\s+)?(?:NUMERO\s+)?"
                             r"|(?:ES|ELIJO|USA)\s+LA\s+(?:UBICACION\s+)?(?:NUMERO\s+)?)(\d{1,2})\s*\.?\s*",
                             _limpio(texto)[1])
            if m is None:
                return None
            try:
                ledger = json.loads(self.capa._ctx.archivos["ledger_decisiones"].read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                ledger = {"aplicaciones": []}
            vigente = destino_vigente(fila, ledger if isinstance(ledger, dict) else {"aplicaciones": []})
            if not vigente:
                self._fijar_pendiente(estado, conversacion_id, None)
                return {"estado": "ACLARACION_REQUERIDA", "mensaje": (
                    f"La guía {guia} no tiene un destino confirmado del cual elegir ubicación. No se corrigió nada.")}
            eleccion = (vigente["direccion"], int(m.group(1)))
        self._olvidar_investigacion(estado, conversacion_id)
        self._fijar_pendiente(estado, conversacion_id, None)
        return duplicados.proponer(self, estado, conversacion_id, *eleccion, texto, actor=ACTOR_B1, origen=ORIGEN_B1)

    def _revision_sin_lectura(self, estado: dict, conversacion_id: str, decision: Mapping[str, object],
                              texto: str) -> dict:
        """P-026: tarjeta de un documento sin lectura o sin folio. La persona
        escribe el folio que lee en el original («es la guía 493836», «el
        folio es 493836»). Nunca lee con OCR ni elige entre documentos."""
        from atlas_core import documentos_sin_lectura as dsl
        archivo = str((decision.get("documento") or {}).get("archivo") or "").strip()
        filas = [f for f in self.capa._ctx.filas() if str(f.get("archivo") or "").strip() == archivo]
        if not archivo or len(filas) != 1:
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "mensaje": "La tarjeta no identifica un documento único y vigente. No se corrigió nada."}
        fila = filas[0]
        folio_actual = str(fila.get("numero_guia") or "").strip()
        if folio_actual.isdigit():
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "mensaje": (
                f"El documento ya es la guía {folio_actual}, pero no se pudo leer: completa sus datos (transporte, "
                f"fecha, chofer, patentes, peso…) con la ficha de la guía {folio_actual} en B1. No se corrigió nada.")}
        plano = _limpio(texto)[1]
        m = (re.search(r"\b(?:GUIA|FOLIO|NUMERO\s+DE\s+(?:LA\s+)?GUIA)\b\D{0,25}?\b([1-9][0-9]{5})\b", plano)
             or re.fullmatch(r"\s*(?:N[°O]?\s*)?([1-9][0-9]{5})\s*\.?\s*", plano))
        if m is None:
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "candidatos": [], "mensaje": (
                f"Abre el original de {archivo} y escribe su folio, por ejemplo «es la guía 493836». "
                "No se corrigió nada.")}
        folio = m.group(1)
        referencia = f"B1, tarjeta {decision.get('decision_id')}: {' '.join(str(texto).split())}"[:500]
        if str(fila.get("estado_procesamiento") or "").strip() == dsl.ESTADO_ERROR:
            intencion = Intencion(dsl.ACCION, {"archivo": archivo, "numero_guia": folio, "referencia": referencia})
        else:
            intencion = Intencion("DOCUMENTO_CORREGIR_NUMERO_GUIA", {
                "numero_guia": folio_actual or "No encontrado", "numero_guia_corregido": folio,
                "archivo": archivo, "referencia": referencia})
        return self._instruccion(estado, conversacion_id, texto, intencion_revision=intencion)

    def _instruccion_revision(self, estado: dict, conversacion_id: str, decision_id: str, texto: str) -> dict:
        partes = separar_obra_y_direccion(texto)
        if partes is not None:
            return self._correccion_compuesta(estado, conversacion_id, decision_id, partes)
        decision = next((d for d in self.capa._ctx.decisiones() if d.get("decision_id") == decision_id
                         and d.get("estado", "PENDIENTE") == "PENDIENTE"), None)
        if decision is None:
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "RECHAZADA", "codigo": "REVISION_NO_PENDIENTE",
                    "mensaje": "Esta revisión ya no está pendiente; actualiza Revisión de Atlas. No se corrigió nada."}
        if decision.get("tipo") == "DOCUMENTO_SIN_LECTURA":
            return self._revision_sin_lectura(estado, conversacion_id, decision, texto)
        # P-036 fase 2 (requisito 2): la diferencia entre las guías es legítima.
        conjunta = confirmacion_conjunta(decision, texto)
        if conjunta is not None:
            return self._instruccion(estado, conversacion_id, texto, intencion_revision=conjunta)
        # Requisito 10: varios datos en una instrucción (separados por «;» o
        # en líneas distintas) -> UNA vista previa y UNA confirmación (lote).
        segmentos = [x.strip() for x in re.split(r"[;\n]+", str(texto)) if x.strip()]
        documento_tarjeta = decision.get("documento") or {}
        if len(segmentos) > 1 and intencion_retencion(
                texto, _guia_revision(decision), str(documento_tarjeta.get("archivo") or "")) is None:
            return self._revision_varios_datos(estado, conversacion_id, decision, segmentos, texto)
        # Requisito 1: la tarjeta de una discrepancia corrige o confirma
        # CUALQUIERA de sus guías; nunca asume cuál tiene el error.
        nombrada, sin_mencion = separar_guia_mencionada(decision, texto)
        if nombrada and nombrada != _guia_revision(decision):
            decision = vista_de_documento(decision, nombrada) or decision
        if (decision.get("tipo") == "LECTURA_INCONSISTENTE" and not nombrada
                and _CONFIRMA_LECTURA.match(_limpio(texto)[1].strip(" .!"))
                and len(guias_sin_respaldo(decision)) > 1):
            self._fijar_pendiente(estado, conversacion_id, None)
            guias = guias_sin_respaldo(decision)
            return {"estado": "ACLARACION_REQUERIDA", "candidatos": [], "mensaje": (
                f"Esta discrepancia es entre las guías {', '.join(guias)}. Indica cuál es correcta "
                f"(por ejemplo «la guía {guias[0]} es correcta») o, si la diferencia es legítima, escribe "
                "«ambas son correctas». No se corrigió nada.")}
        confirmacion = _confirmacion_lectura(decision, sin_mencion if nombrada else texto, exacta=bool(nombrada))
        if confirmacion is not None:
            return self._instruccion(estado, conversacion_id, texto, intencion_revision=confirmacion)
        documento_vista = decision.get("documento") or {}
        retencion = intencion_retencion(sin_mencion if nombrada else texto, _guia_revision(decision),
                                        str(documento_vista.get("archivo") or ""))
        if retencion is not None:
            if not _guia_revision(decision).isdigit():
                self._fijar_pendiente(estado, conversacion_id, None)
                return {"estado": "ACLARACION_REQUERIDA", "candidatos": [],
                        "mensaje": aclaracion_revision(decision)}
            return self._instruccion(estado, conversacion_id, texto, intencion_revision=retencion)
        involucradas = [str(d.get("numero_guia")) for d in documentos_involucrados(decision)]
        if not nombrada and len(involucradas) > 1:
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "candidatos": [], "mensaje": aclaracion_guia_involucrada(involucradas)}
        otra = re.search(r"\bGUIA\s+(?:N[°O]?\s*)?(\d{3,12})", _limpio(texto)[1])
        if otra and otra.group(1) != _guia_revision(decision):
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "candidatos": [], "mensaje": (
                f"Esta tarjeta es de la guía {_guia_revision(decision)}; la instrucción menciona la guía "
                f"{otra.group(1)}. No se corrigió nada.")}
        documento = decision.get("documento") or {}
        archivo = str(documento.get("archivo") or "").strip()
        transporte = str(documento.get("numero_transporte") or "").strip()
        filas = [f for f in self.capa._ctx.filas() if str(f.get("archivo") or "").strip() == archivo]
        if (decision.get("tipo") == "DESTINO_NO_RESUELTO" or not _guia_revision(decision).isdigit()) and (not archivo or not transporte or len(filas) != 1 or str(filas[0].get("numero_transporte") or "").strip() != transporte or str(filas[0].get("numero_guia") or "").strip() != _guia_revision(decision)):
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "mensaje": "La tarjeta no identifica un documento único y vigente. No se corrigió nada."}
        orden = _orden_ruta(texto)
        es_ruta = (decision.get("contexto") or {}).get("revision_ruta_destino_confirmado")
        if orden and es_ruta and orden[1] in (None, _guia_revision(decision)):
            return self._proponer_ruta(estado, conversacion_id, _guia_revision(decision), texto, archivo, bool(orden[2]))
        if es_ruta:
            ubicada = self._revision_ruta_ubicacion(estado, conversacion_id, decision, texto, archivo, filas[0])
            if ubicada is not None:
                return ubicada
        canonica = instruccion_en_revision(decision, texto)
        if canonica is None:
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "candidatos": [], "mensaje": aclaracion_revision(decision)}
        if canonica.startswith("@folio_revision:"):
            if not archivo or not transporte or len(filas) != 1 or str(filas[0].get("numero_transporte") or "").strip() != transporte:
                self._fijar_pendiente(estado, conversacion_id, None)
                return {"estado": "ACLARACION_REQUERIDA", "mensaje": "La tarjeta no identifica un documento único y vigente. No se corrigió nada."}
            intencion = Intencion("DOCUMENTO_CORREGIR_NUMERO_GUIA", {"numero_guia": _guia_revision(decision), "numero_guia_corregido": canonica.split(":", 1)[1]})
            return self._instruccion(estado, conversacion_id, canonica, revision=(decision, texto), intencion_revision=intencion)
        respuesta = self._instruccion(estado, conversacion_id, canonica, revision=(decision, texto))
        if respuesta.get("estado") == "PREVIEW_PENDIENTE":
            # Qué pasará con la tarjeta: se comprueba al confirmar, sobre la bandeja regenerada.
            respuesta = {**respuesta, "mensaje": (
                f"{respuesta.get('mensaje', '')} Al confirmar se actualizan los datos y la bandeja: esta tarjeta "
                "se cierra si el problema queda resuelto; si no, te diré qué falta.").strip()}
        return respuesta

    def _revision_varios_datos(self, estado: dict, conversacion_id: str, decision: Mapping[str, object],
                               segmentos: list[str], texto: str) -> dict:
        """P-036 fase 2 (requisito 10): varios datos de una o más guías de la
        tarjeta en UNA instrucción. Cada dato se traduce con las mismas
        reglas de la tarjeta y el conjunto pasa por el lote de la ficha B1
        (``edicion_ficha_b1.previsualizar_cambios``): una vista previa, una
        confirmación, todo o nada, con la auditoría de cada acción canónica."""
        from atlas_core.edicion_ficha_b1 import CAMPOS_EDITABLES, previsualizar_cambios
        cambios, errores = [], []
        involucradas = [str(d.get("numero_guia")) for d in documentos_involucrados(decision)]
        for segmento in segmentos:
            vista = decision
            nombrada, _ = separar_guia_mencionada(decision, segmento)
            if not nombrada and len(involucradas) > 1:
                # Requisito 1: con varias guías, cada dato dice a cuál corresponde.
                self._fijar_pendiente(estado, conversacion_id, None)
                return {"estado": "ACLARACION_REQUERIDA", "candidatos": [],
                        "mensaje": aclaracion_guia_involucrada(involucradas, segmento)}
            if nombrada and nombrada != _guia_revision(decision):
                vista = vista_de_documento(decision, nombrada) or decision
            documento = vista.get("documento") or {}
            guia, archivo = _guia_revision(vista), str(documento.get("archivo") or "").strip()
            dato = dato_en_revision(vista, segmento)
            if dato is not None and dato[0] == "@texto":
                try:
                    explicita = interpretar_determinista(segmento)
                except ErrorContratoInterpretacion:
                    explicita = None
                p = explicita.parametros if explicita is not None else {}
                dato = ((str(p.get("campo")), str(p.get("valor")))
                        if explicita is not None and explicita.accion == "DOCUMENTO_CORREGIR_CAMPO"
                        and str(p.get("numero_guia")) == guia else None)
            if dato is None or not guia.isdigit() or not archivo:
                errores.append(segmento)
                continue
            clave, valor = dato
            if clave == "@folio":
                cambios.append({"archivo": archivo, "numero_guia": guia, "campo": "numero_guia", "valor": valor})
                continue
            if clave in {"despachar_a_crudo", "destino_entrega"}:
                direccion, _, comuna = valor.rpartition(",")
                if direccion.strip() and comuna.strip():
                    cambios.append({"archivo": archivo, "numero_guia": guia, "campo": "direccion_entrega",
                                    "valor": direccion.strip()})
                    cambios.append({"archivo": archivo, "numero_guia": guia, "campo": "localidad_entrega",
                                    "valor": comuna.strip()})
                else:
                    cambios.append({"archivo": archivo, "numero_guia": guia, "campo": "direccion_entrega",
                                    "valor": valor.strip()})
                continue
            campo = {"rut_chofer": "chofer", "planta_origen": "planta_origen_nombre"}.get(clave, clave)
            if campo == "fecha":
                valor = _fecha_emision_declarada(valor) or valor
            elif campo == "peso_kg":
                valor = _peso_kg_declarado(valor) or valor
            elif campo == "numero_transporte":
                valor = re.sub(r"[\s.\-]", "", valor)
            if campo not in CAMPOS_EDITABLES:
                errores.append(segmento)
                continue
            cambios.append({"archivo": archivo, "numero_guia": guia, "campo": campo, "valor": valor})
        repetidos = {(c["archivo"], c["campo"]) for c in cambios
                     if sum((o["archivo"], o["campo"]) == (c["archivo"], c["campo"]) for o in cambios) > 1}
        if errores or repetidos or not cambios:
            self._fijar_pendiente(estado, conversacion_id, None)
            detalle = (f"no entendí: «{'», «'.join(errores)}»" if errores
                       else "un mismo dato aparece dos veces" if repetidos else "no hay datos que corregir")
            return {"estado": "ACLARACION_REQUERIDA", "candidatos": [], "mensaje": (
                f"No preparé ningún cambio ({detalle}). Escribe un dato por parte, separados por «;», por ejemplo "
                "«la fecha es 14-10-2026; el transporte es 0000364243». No se corrigió nada.")}
        return previsualizar_cambios(
            self, estado, conversacion_id, cambios, actor=ACTOR_B1, origen=ORIGEN_B1,
            referencia=f"Revisión de Atlas: {' '.join(str(texto).split())}"[:500])

    def _ajustar_revision(self, intencion: Intencion, revision: tuple[Mapping[str, object], str]) -> str:
        filas = self.capa._ctx.filas()
        archivo = str((revision[0].get("documento") or {}).get("archivo") or "").strip()
        propia = [f for f in filas if str(f.get("archivo") or "").strip() == archivo]
        # Ruta vigente = la que el reporte publica para la guía (con el ledger proyectado).
        ruta_vigente = True
        if len(propia) == 1:
            import json
            from atlas_core.destino_operacional import proyectar_destino
            try:
                ledger = json.loads(self.capa._ctx.archivos["ledger_decisiones"].read_text(encoding="utf-8"))
                vigente = proyectar_destino(propia[0], ledger if isinstance(ledger, dict) else {"aplicaciones": []})
            except Exception:  # noqa: BLE001 -- sin proyección fiable, se conserva como antes
                vigente = None
            if vigente is not None:
                ruta_vigente = bool(str(vigente.get("distancia_km") or "").strip())
        return ajustar_a_revision(intencion, revision[0], revision[1],
                                  {str(f.get("archivo", "")) for f in filas}, ruta_vigente=ruta_vigente)

    def _instruccion(self, estado: dict, conversacion_id: str, texto: str,
                     revision: tuple[Mapping[str, object], str] | None = None, intencion_revision: Intencion | None = None) -> dict:
        original_adicional, plano_adicional = _limpio(texto)
        if (re.match(r"^" + _VERBO_OBSERVACION + r"\s+(?:UN\s+)?ADICIONAL\b", plano_adicional)
                and re.search(r"\b(?:ESTOS|ESOS)\s+VIAJES\b", plano_adicional)
                and not re.search(r"\bGUIAS?\b", plano_adicional)):
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "mensaje":
                    "Indica los numeros de guia de esos viajes para preparar la propuesta; no se guardo ningun cambio."}
        aclaracion = _adicional_guias(original_adicional, plano_adicional)[1]
        if aclaracion:
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "mensaje":
                    f"No preparé el adicional: {aclaracion}. No se guardó ningún cambio."}
        try:
            intencion = intencion_revision or self._interpretar(texto)
        except ErrorContratoInterpretacion as error:
            self._olvidar_investigacion(estado, conversacion_id)
            return {"estado": "RECHAZADA", "codigo": "CONTRATO_INTERPRETACION", "mensaje": str(error)}
        if revision is not None:
            rechazo = (aclaracion_revision(revision[0]) if intencion is None
                       else self._ajustar_revision(intencion, revision))
            if rechazo:
                self._fijar_pendiente(estado, conversacion_id, None)
                return {"estado": "ACLARACION_REQUERIDA", "candidatos": [], "mensaje": rechazo}
        if (intencion is not None and intencion.accion == "DOCUMENTO_ASIGNAR_OBRA"
                and self._tiene_destino_confirmado(intencion.parametros)):
            # Con destino decidido por una persona, corregir la obra no
            # recalcula su ruta ni sus estados.
            intencion.parametros["conservar_estado"] = True
        if intencion is None or intencion.accion not in {ACCION_INVESTIGAR_REVISION, ACCION_DESDE_INVESTIGACION}:
            # Sólo la investigación INMEDIATAMENTE anterior es reutilizable:
            # cualquier otra instrucción la deja sin efecto.
            self._olvidar_investigacion(estado, conversacion_id)
        if intencion is None:
            return {"estado": "NO_INTERPRETADA", "mensaje": (
                "No reconocí una instrucción operacional. Puedo: asociar vehículo a chofer, activar/inactivar un "
                "chofer, corregir el peso, un campo o la obra de una guía, o consultar choferes, obras y decisiones.")}
        if intencion.accion == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL" and not intencion.parametros.get("comuna"):
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "ACLARACION_REQUERIDA", "accion": intencion.accion, "candidatos": [],
                    "mensaje": "Indica la direccion completa y la comuna, separadas por una coma. No se cambio nada."}
        if intencion.accion == ACCION_INVESTIGAR_REVISION:
            return self._investigar_revision(intencion, estado, conversacion_id)
        if intencion.accion == ACCION_DESDE_INVESTIGACION:
            return self._desde_investigacion(estado, conversacion_id, intencion, texto)
        if intencion.accion == ACCION_DESTINO_CONFIRMADO_PREVIO:
            return self._destino_confirmado_previo(estado, conversacion_id, intencion, texto)
        definicion = ACCIONES[intencion.accion]
        if definicion.riesgo != LECTURA:
            # Toda instrucción operacional nueva invalida el pendiente anterior.
            self._fijar_pendiente(estado, conversacion_id, None)
        if intencion.accion == "CHOFER_CAMBIAR_ESTADO_LOTE":
            return self._cambiar_estado_lote(estado, conversacion_id, intencion, texto)
        parametros = dict(intencion.parametros)
        if "chofer" in intencion.menciones:
            resolucion = resolver_chofer(self.capa._ctx.choferes(), intencion.menciones["chofer"],
                                         incluir_inactivos=intencion.accion in {"CHOFER_CAMBIAR_ESTADO", "CHOFER_CONSULTAR"})
            if resolucion["estado"] != "RESUELTO":
                # Nunca una acción ejecutable ambigua ni claves internas: sólo
                # nombre (y RUT real, si lo hay) para que el humano precise.
                candidatos = [{"nombre": c["nombre"], "activo": c["activo"], **({"rut": c["rut"]} if c["rut"] else {})}
                              for c in resolucion.get("candidatos") or []]
                mensaje = ("¿A cuál chofer te refieres? " + "; ".join(
                               c["nombre"] + (f" (RUT {c['rut']})" if c.get("rut") else "") for c in candidatos)
                           + ". Repite la orden con el nombre completo o el RUT."
                           if candidatos else f"No encontré un chofer que coincida con «{intencion.menciones['chofer']}».")
                return {"estado": "ACLARACION_REQUERIDA", "accion": intencion.accion, "candidatos": candidatos,
                        "mensaje": mensaje}
            parametros["chofer"] = resolucion["chofer"]
        if "guia_destino" in intencion.menciones:
            guia = intencion.menciones["guia_destino"]
            decision_id, aclaracion = resolver_decision_destino(self.capa._ctx.decisiones(), guia)
            if aclaracion:
                return {"estado": "ACLARACION_REQUERIDA", "accion": intencion.accion, "candidatos": [],
                        "mensaje": aclaracion}
            parametros["decision_id"] = decision_id
        if "guia_origen" in intencion.menciones:
            return self._planta_origen(estado, conversacion_id, intencion, parametros, texto)
        if intencion.accion == "DOCUMENTO_CORREGIR_CAMPO" and parametros.get("campo") == "numero_transporte":
            # P-028 (493929): «377119» y «0000377119» son el mismo transporte.
            # Sólo se completan ceros a la IZQUIERDA; un número incompleto o
            # demasiado largo se explica y no se corrige nada.
            from atlas_core import numero_transporte as transporte_aza
            escrito = str(parametros.get("valor") or "")
            canonico = transporte_aza.canonico(escrito)
            if not canonico:
                return {"estado": "ACLARACION_REQUERIDA", "accion": intencion.accion, "candidatos": [],
                        "mensaje": transporte_aza.explicar_invalido(escrito) + " No se corrigió nada."}
            parametros["valor"] = canonico
        if intencion.accion == "DOCUMENTO_CORREGIR_CAMPO" and parametros.get("campo") == "cliente":
            from atlas_core.catalogo_clientes import CatalogoClientes
            mencion = str(parametros.get("valor") or "")
            resolucion = resolver_cliente(CatalogoClientes(self.capa._ctx.archivos["clientes"]).listar(), mencion)
            if resolucion["estado"] != "RESUELTO":
                candidatos = resolucion.get("candidatos") or []
                listado = "; ".join(str(c["nombre"]) for c in candidatos)
                mensaje = (f"«{mencion}» coincide con más de un cliente: {listado}. Indica cuál. No se corrigió nada."
                           if resolucion["estado"] == "AMBIGUO" else
                           f"«{mencion}» no es un cliente registrado en el catálogo de clientes"
                           + (f". ¿Te refieres a alguno de estos? {listado}" if candidatos else "")
                           + ". Corregir la guía no crea clientes: regístralo primero por el flujo de clientes "
                             "y repite la corrección. No se corrigió nada.")
                return {"estado": "ACLARACION_REQUERIDA", "accion": intencion.accion,
                        "candidatos": [{"nombre": c["nombre"]} for c in candidatos], "mensaje": mensaje}
            # Se escribe la razón social canónica, no el texto tal como se dijo.
            parametros["valor"] = resolucion["nombre"]
        if "obra" in intencion.menciones:
            mencion = intencion.menciones["obra"]
            # La obra de una guía se busca también entre las obras de SU
            # cliente escritas con abreviaturas (caso real 492040).
            cliente_guia = (self._cliente_id_de_guia(parametros, revision)
                            if intencion.accion == "DOCUMENTO_ASIGNAR_OBRA" else "")
            resolucion = resolver_obra(self.capa._ctx.catalogo_obras().listar_obras(), mencion, cliente_guia)
            if resolucion["estado"] == "DESCONOCIDO" and intencion.accion == "DOCUMENTO_ASIGNAR_OBRA":
                oferta = self._ofrecer_registro_obra(estado, conversacion_id, mencion, parametros,
                                                     resolucion["candidatos"], revision, texto)
                if oferta is not None:
                    return oferta
            if resolucion["estado"] != "RESUELTO":
                candidatos = resolucion["candidatos"]
                listado = "; ".join(str(c["nombre"]) for c in candidatos)
                mensaje = (f"«{mencion}» coincide con más de una obra: {listado}. Indica cuál."
                           if resolucion["estado"] == "AMBIGUO" else
                           f"No encontré una obra existente llamada «{mencion}»"
                           + (f". ¿Te refieres a alguna de estas? {listado}" if candidatos else "")
                           + ". No creo obras nuevas desde aquí; repite la orden con el nombre exacto.")
                candidatos_publicos = ([{"nombre": c["nombre"]} for c in candidatos]
                                       if intencion.accion == "OBRA_CORREGIR" else candidatos)
                return {"estado": "ACLARACION_REQUERIDA", "accion": intencion.accion,
                        "candidatos": candidatos_publicos, "mensaje": mensaje}
            parametros["obra_id"] = resolucion["obra_id"]
            if intencion.accion == "OBRA_CORREGIR":
                # La corrección conserva la equivalencia canónica existente.
                parametros["aliases"] = [resolucion["nombre"]]
        if intencion.accion == "OBRA_REGISTRAR" and "cliente" not in intencion.menciones:
            return {"estado": "ACLARACION_REQUERIDA", "accion": intencion.accion, "candidatos": [],
                    "mensaje": "Para registrar una obra indica el cliente existente de forma explícita; no lo infiero."}
        if "cliente" in intencion.menciones:
            from atlas_core.catalogo_clientes import CatalogoClientes
            mencion = intencion.menciones["cliente"]
            resolucion = resolver_cliente(CatalogoClientes(self.capa._ctx.archivos["clientes"]).listar(), mencion)
            if resolucion["estado"] != "RESUELTO":
                candidatos = resolucion.get("candidatos") or []
                listado = "; ".join(str(c["nombre"]) for c in candidatos)
                if resolucion["estado"] == "AMBIGUO":
                    mensaje = f"Cliente ambiguo: {listado}. Indica cuál."
                else:
                    mensaje = (f"No encontré un cliente existente llamado {mencion!r}"
                               + (f". ¿Te refieres a alguno de estos? {listado}" if candidatos else "")
                               + ". No crearé un cliente desde B1.")
                candidatos_publicos = ([{"nombre": c["nombre"]} for c in candidatos]
                                       if intencion.accion == "OBRA_CORREGIR" else candidatos)
                return {"estado": "ACLARACION_REQUERIDA", "accion": intencion.accion, "candidatos": candidatos_publicos,
                        "mensaje": mensaje}
            parametros["cliente_id"] = resolucion["cliente_id"]
        if intencion.accion == "OBRA_REGISTRAR" and parametros.get("cliente_id"):
            nombre_obra = str(parametros.get("nombre_obra") or "")
            existentes = _obras_equivalentes_del_cliente(self.capa._ctx.catalogo_obras().listar_obras(), nombre_obra,
                                                         str(parametros["cliente_id"]))
            if existentes:
                # Misma obra con otra abreviatura: registrarla sería un duplicado.
                listado = "; ".join(o.nombre_canonico for o in existentes)
                return {"estado": "ACLARACION_REQUERIDA", "accion": intencion.accion,
                        "candidatos": [{"obra_id": o.obra_id, "nombre": o.nombre_canonico} for o in existentes],
                        "mensaje": f"«{nombre_obra}» ya está registrada para ese cliente como {listado} "
                                   "(solo cambia la abreviatura). No se crea otra obra; para corregir una guía "
                                   f"escribe «la obra es {existentes[0].nombre_canonico}». No se creó nada."}
        if "destino" in intencion.menciones:
            mencion = intencion.menciones["destino"]
            resolucion = resolver_destino(self.capa._ctx.catalogo_destinos().listar(), mencion)
            if resolucion["estado"] != "RESUELTO":
                candidatos = resolucion["candidatos"]
                listado = "; ".join(f"{c['direccion']}{' (' + c['comuna'] + ')' if c['comuna'] else ''}"
                                    for c in candidatos)
                mensaje = (f"«{mencion}» coincide con más de un destino: {listado}. Indica cuál."
                           if resolucion["estado"] == "AMBIGUO" else
                           f"No encontré un destino existente «{mencion}»"
                           + (f". ¿Te refieres a alguno de estos? {listado}" if candidatos else "")
                           + ". No creo destinos desde aquí; repite la orden con la dirección exacta.")
                return {"estado": "ACLARACION_REQUERIDA", "accion": intencion.accion, "candidatos": candidatos,
                        "mensaje": mensaje}
            parametros["destino_id"] = resolucion["destino_id"]
        if (intencion.accion == "DOCUMENTO_CORREGIR_NUMERO_GUIA" and revision is None
                and intencion_revision is None and not str(parametros.get("archivo") or "").strip()):
            archivo, rechazo = self._archivo_unico_de_guia(str(parametros.get("numero_guia") or ""))
            if rechazo:
                self._fijar_pendiente(estado, conversacion_id, None)
                return {"estado": "ACLARACION_REQUERIDA", "accion": intencion.accion, "candidatos": [],
                        "mensaje": rechazo}
            parametros["archivo"] = archivo
        return self._previsualizar(estado, conversacion_id, intencion, parametros, texto)

    def _cliente_id_de_guia(self, parametros: Mapping[str, object],
                            revision: tuple[Mapping[str, object], str] | None) -> str:
        """cliente_id del cliente vigente de la guía (fila del dataset resuelta
        contra el catálogo de clientes); si la fila no lo resuelve, el
        cliente ya resuelto en la tarjeta de revisión. "" si no se sabe."""
        from atlas_core.catalogo_clientes import CatalogoClientes
        guia, archivo = str(parametros.get("numero_guia") or "").strip(), str(parametros.get("archivo") or "").strip()
        filas = [f for f in self.capa._ctx.filas()
                 if (str(f.get("archivo") or "").strip() == archivo if archivo
                     else guia and str(f.get("numero_guia") or "").strip() == guia)]
        if len(filas) == 1 and str(filas[0].get("cliente") or "").strip():
            resolucion = resolver_cliente(CatalogoClientes(self.capa._ctx.archivos["clientes"]).listar(),
                                          str(filas[0].get("cliente")))
            if resolucion["estado"] == "RESUELTO":
                return str(resolucion["cliente_id"])
        if revision:
            return str((revision[0].get("contexto") or {}).get("cliente_id") or "")
        return ""

    def _archivo_unico_de_guia(self, guia: str) -> tuple[str, str]:
        """(archivo, "") del ÚNICO documento con ese folio, o ("", motivo). Una
        corrección de folio nunca elige entre documentos: sin documento, con
        varios o con un archivo repetido no se prepara nada."""
        filas = [f for f in self.capa._ctx.filas() if str(f.get("numero_guia") or "").strip() == guia]
        archivos = [str(f.get("archivo") or "").strip() for f in filas]
        if not filas:
            return "", f"No encontré la guía {guia}. No se corrigió nada."
        if len(filas) != 1 or not archivos[0]:
            return "", (f"La guía {guia} aparece en {len(filas)} documentos; no elijo uno. "
                        "Corrígela desde su tarjeta de revisión. No se corrigió nada.")
        return archivos[0], ""

    def _investigar_revision(self, intencion: Intencion, estado: dict | None = None,
                             conversacion_id: str = "") -> dict:
        """Investiga en modo lectura: no crea preview ni altera el pendiente.
        Deja en la conversación sólo su resultado estructurado (reutilizable)."""
        numero_guia = str(intencion.parametros.get("numero_guia") or "")
        campos = tuple(intencion.parametros.get("campos") or ())
        if not numero_guia:
            return {"estado": "ACLARACION_REQUERIDA", "accion": ACCION_INVESTIGAR_REVISION,
                    "mensaje": "Indica el número de guía que quieres investigar."}

        def registrar(resultado: Mapping | None) -> None:
            if estado is not None and conversacion_id:
                creado_en = self.reloj().isoformat()
                self._fijar(estado, conversacion_id, "investigacion", {
                    "numero_guia": numero_guia, "creado_en": creado_en,
                    "obra": registro_investigacion_obra(numero_guia, campos, resultado, creado_en),
                    "destino": registro_investigacion_destino(numero_guia, campos, resultado, creado_en)})

        from atlas_core.atlas_ia.investigacion_revision import investigar_revision
        try:
            resultado = investigar_revision(numero_guia, raiz_atlas=self.raiz,
                                             campos_solicitados=campos,
                                             permitir_ocr_nuevo=False)
        except (OSError, ValueError) as error:
            registrar(None)
            return {"estado": "INVESTIGACION_NO_DISPONIBLE", "accion": ACCION_INVESTIGAR_REVISION,
                    "mensaje": f"No pude investigar la guía {numero_guia}: {error}"}
        registrar(resultado)
        etiquetas = {"obra_destino": "obra", "despachar_a_crudo": "dirección de destino"}
        # "No se pudo buscar" no es "no hay evidencia": se informa aparte y en
        # lenguaje operacional (el detalle técnico queda sólo en el expediente).
        sin_busqueda = (resultado.get("BUSQUEDA_EXTERNA") or {}).get("estado") in {"FALLIDA", "NO_DISPONIBLE"}
        busqueda_externa = "NO_DISPONIBLE" if sin_busqueda else "DISPONIBLE"
        propuestas: dict[str, dict[str, str]] = {}
        for expediente in resultado.get("expedientes") or []:
            campo = str(expediente.get("CAMPO") or "")
            if campo not in campos or campo in propuestas:
                continue
            preview = expediente.get("PREVIEW_OPERACIONAL") or {}
            evaluacion = expediente.get("EVALUACION_CANDIDATOS_EXTERNOS") or {}
            propuesta = str(preview.get("valor_propuesto") or expediente.get("PROPUESTA") or "").strip()
            evidencia = str(preview.get("evidencia_relevante") or evaluacion.get("razon")
                            or expediente.get("RAZON_ABSTENCION") or "Evidencia insuficiente para proponer.")
            if sin_busqueda and not propuesta:
                evidencia = "No se pudieron consultar fuentes públicas: la búsqueda externa no está disponible."
            propuestas[etiquetas[campo]] = {
                "valor_actual": str(preview.get("valor_actual") or
                                     (expediente.get("HECHOS_DOCUMENTALES") or {}).get("valor_extraido") or ""),
                "valor_propuesto": propuesta or "Sin propuesta suficiente",
                "evidencia_relevante": evidencia,
                "consecuencia_operacional": str(preview.get("consecuencia_operacional") or
                    ("No se aplicará ningún cambio sin confirmación humana." if propuesta else
                     "Atlas se abstiene: no hay evidencia suficiente para cambiar el dato.")),
            }
        if sin_busqueda and not any(p["valor_propuesto"] != "Sin propuesta suficiente" for p in propuestas.values()):
            return {"estado": "RESULTADO_INVESTIGACION", "accion": ACCION_INVESTIGAR_REVISION,
                    "propuestas": propuestas, "busqueda_externa": busqueda_externa, "mensaje": (
                        f"Investigación de guía {numero_guia}, sin cambios: no pude consultar fuentes públicas "
                        "porque la búsqueda externa no está disponible en este momento. Intenta de nuevo más tarde.")}
        if not propuestas:
            return {"estado": "RESULTADO_INVESTIGACION", "accion": ACCION_INVESTIGAR_REVISION,
                    "propuestas": {}, "busqueda_externa": busqueda_externa, "mensaje": (
                        f"Investigación de guía {numero_guia}, sin cambios: no encontré evidencia reutilizable "
                        "para los datos solicitados.")}
        resumen = "; ".join(
            f"{etiqueta}: actual {dato['valor_actual']!r}; propuesta {dato['valor_propuesto']!r}."
            for etiqueta, dato in propuestas.items())
        return {"estado": "RESULTADO_INVESTIGACION", "accion": ACCION_INVESTIGAR_REVISION,
                "propuestas": propuestas, "busqueda_externa": busqueda_externa,
                "mensaje": f"Investigación de guía {numero_guia}, sin cambios: {resumen}"}

    def _desde_investigacion(self, estado: dict, conversacion_id: str, intencion: Intencion,
                             texto: str) -> dict:
        """Convierte la propuesta ESTRUCTURADA (obra o destino) de la
        investigación anterior de esta conversación en un preview del
        mecanismo controlado existente. Nunca relee texto libre, nunca crea
        entidades y nunca aplica sin confirmación."""
        self._fijar_pendiente(estado, conversacion_id, None)
        campo = str(intencion.parametros.get("campo") or "")

        def rechazo(motivo: str) -> dict:
            return {"estado": "RECHAZADA", "accion": ACCION_DESDE_INVESTIGACION, "mensaje": motivo}

        if not campo:
            return rechazo("Indica si quieres corregir la obra o el destino; no aplico las dos cosas a la vez.")
        dato = "obra" if campo == "obra_destino" else "destino"
        previa = (estado.get("conversaciones", {}).get(conversacion_id) or {}).get("investigacion")
        try:
            vigente = bool(previa) and (
                self.reloj() - datetime.fromisoformat(previa["creado_en"]) <= VIGENCIA_INVESTIGACION)
        except (KeyError, TypeError, ValueError):
            vigente = False
        if not vigente:
            return rechazo(f"No tengo una investigación reciente de {dato} en esta conversación para reutilizar. "
                           f"Pide primero: «Investiga {'la obra' if dato == 'obra' else 'el destino'} de la guía N».")
        guia = str(intencion.parametros.get("numero_guia") or "") or previa["numero_guia"]
        if guia != previa["numero_guia"]:
            return rechazo(f"La investigación anterior fue de la guía {previa['numero_guia']}, no de la guía {guia}; "
                           "no reutilizo una propuesta de otra guía.")
        registro = previa.get(dato) or {}
        if registro.get("estado") != "PROPUESTA":
            motivo = _MOTIVO_NO_REUTILIZABLE.get(registro.get("estado"), _MOTIVO_NO_REUTILIZABLE["FALLIDA"])
            return rechazo(f"No hice cambios en la guía {guia}: {motivo}.")
        if dato == "obra":
            return self._obra_desde_registro(estado, conversacion_id, guia, registro, texto, rechazo)
        return self._destino_desde_registro(estado, conversacion_id, guia, registro, texto, rechazo)

    def _destino_desde_registro(self, estado: dict, conversacion_id: str, guia: str, previa: dict,
                                texto: str, rechazo) -> dict:
        """Destino: misma tarjeta y misma acción que Revisión (DESTINO_NO_RESUELTO
        -> REGISTRAR_DIRECCION vía DECISION_APLICAR); geocodifica, recalcula la
        ruta y cierra la revisión sólo tras confirmación."""
        decision_id, aclaracion = resolver_decision_destino(self.capa._ctx.decisiones(), guia)
        if aclaracion:
            return rechazo(f"No hice cambios: {aclaracion}")
        referencia = (f"{str(texto)[:120]} | Investigación B1 previa, guía {guia}: documental "
                      f"{previa.get('valor_documental')!r}; propuesta {previa['propuesta_publicada']!r}; nivel "
                      f"{previa.get('nivel_evidencia')}; evidencia: {previa.get('evidencia_relevante')}; fuentes: "
                      f"{', '.join(previa.get('fuentes') or []) or 'sin URL'}")[:500]
        return self._preview_destino(
            estado, conversacion_id, guia, decision_id, rechazo, referencia=referencia,
            direccion=f"{previa['calle']} {previa['numero']}".upper(), comuna=previa["comuna"].upper(),
            antes=str(previa.get("valor_documental") or ""), evidencia=_evidencia_visible(previa),
            accion_origen=ACCION_DESDE_INVESTIGACION)

    def _destino_confirmado_previo(self, estado: dict, conversacion_id: str, intencion: Intencion,
                                   texto: str) -> dict:
        """Propone el destino de la guía con la dirección que un HUMANO ya
        confirmó para otra guía del mismo cliente, obra y destino documental
        (`destino_confirmacion_previa`). Sin búsqueda externa; nunca inventa
        número; aplica sólo tras preview + confirmación."""
        import csv
        import json
        from atlas_core.destino_confirmacion_previa import proponer_destino_por_confirmacion_humana
        from atlas_core.geografia.cl import RUTA_DATASET
        self._fijar_pendiente(estado, conversacion_id, None)
        guia = str(intencion.parametros.get("numero_guia") or "")

        def rechazo(motivo: str) -> dict:
            return {"estado": "RECHAZADA", "accion": ACCION_DESTINO_CONFIRMADO_PREVIO, "mensaje": motivo}

        decisiones = self.capa._ctx.decisiones()
        decision_id, aclaracion = resolver_decision_destino(decisiones, guia)
        if aclaracion:
            return rechazo(f"No hice cambios: {aclaracion}")
        decision = next(d for d in decisiones if str(d.get("decision_id")) == decision_id)
        archivos = self.capa._ctx.archivos
        with archivos["dataset"].open(encoding="utf-8-sig", newline="") as flujo:
            filas = list(csv.DictReader(flujo, delimiter=";"))
        try:
            aplicaciones = json.loads(archivos["ledger_decisiones"].read_text(encoding="utf-8")).get("aplicaciones", [])
        except (OSError, ValueError):
            aplicaciones = []
        try:
            comunas = [str(c["nombre_comuna"]) for c in json.loads(RUTA_DATASET.read_text(encoding="utf-8"))]
        except (OSError, ValueError, KeyError):
            comunas = []
        resultado = proponer_destino_por_confirmacion_humana(
            decision=decision, filas=filas, aplicaciones=aplicaciones,
            obras=self.capa._ctx.catalogo_obras().listar_obras(), comunas=comunas)
        if resultado["estado"] != "PROPUESTA":
            return rechazo(f"No hice cambios en la guía {guia}: "
                           + _MOTIVO_SIN_CONFIRMACION_PREVIA.get(resultado["motivo"],
                                                                 _MOTIVO_SIN_CONFIRMACION_PREVIA["SIN_CONFIRMACION_COMPATIBLE"])
                           + ".")
        evidencia = resultado["evidencias"][-1]
        documental = str(decision.get("valor_documental") or "")
        referencia = (f"DESTINO_DESDE_CONFIRMACION_HUMANA_PREVIA: guia {evidencia['numero_guia']} "
                      f"({evidencia['archivo']}) confirmada por {evidencia['actor']} el {evidencia['fecha']}; "
                      f"documental previo {evidencia['valor_documental_anterior']!r} -> "
                      f"{evidencia['direccion_manual']!r}, {evidencia['comuna_manual']}; documental objetivo "
                      f"{documental!r}; sin numero de calle inventado | {str(texto)[:100]}")[:500]
        fecha = evidencia["fecha"][:10]
        fecha_visible = "-".join(reversed(fecha.split("-"))) if fecha else "una fecha anterior"
        evidencia_visible = (f"Destino confirmado en Revisión el {fecha_visible} para la guía "
                             f"{evidencia['numero_guia']}, del mismo cliente y la misma obra, cuya guía decía el "
                             "mismo destino." + ("" if resultado["numero"] else
                                                 " Sin número de calle: ninguna evidencia lo trae."))
        return self._preview_destino(
            estado, conversacion_id, guia, decision_id, rechazo, referencia=referencia,
            direccion=resultado["direccion"], comuna=resultado["comuna"], antes=documental,
            evidencia=evidencia_visible, accion_origen=ACCION_DESTINO_CONFIRMADO_PREVIO)

    def _planta_origen(self, estado: dict, conversacion_id: str, intencion: Intencion, parametros: dict,
                       texto: str) -> dict:
        """Corrige por revisión pendiente o por la acción focal de origen."""
        from atlas_core.catalogo_plantas import CatalogoPlantas
        accion, guia = intencion.accion, str(intencion.menciones.get("guia_origen") or "")
        mencion = str(intencion.menciones.get("planta") or "")

        def aclaracion(mensaje: str, candidatos: list | None = None) -> dict:
            return {"estado": "ACLARACION_REQUERIDA", "accion": accion, "candidatos": candidatos or [],
                    "mensaje": mensaje}

        ruta = self.capa._ctx.catalogos / "plantas.json"
        planta = resolver_planta(CatalogoPlantas(ruta).listar() if ruta.is_file() else [], mencion)
        if planta["estado"] != "RESUELTO":
            listado = "; ".join(c["nombre"] for c in planta["candidatos"])
            return aclaracion((f"«{mencion}» coincide con más de una planta: {listado}. Indica cuál."
                               if planta["estado"] == "AMBIGUO" else
                               f"«{mencion}» no es una planta confirmada del catálogo"
                               + (f"; las plantas confirmadas son: {listado}" if listado else "")
                               + ". No creo plantas.") + " No se corrigió nada.", planta["candidatos"])
        decisiones = self.capa._ctx.decisiones()
        if parametros.get("decision_id"):  # desde la propia tarjeta (ya validada)
            decision = next((d for d in decisiones if d.get("decision_id") == parametros["decision_id"]), None)
            motivo = "" if decision is not None else "Esta revisión ya no está pendiente. No se corrigió nada."
        else:
            decision, motivo = resolver_decision_origen(decisiones, guia)
        filas = [f for f in self.capa._ctx.filas() if str(f.get("numero_guia") or "").strip() == guia]
        if decision is None:
            if motivo:
                return aclaracion(motivo)
            parametros = {"numero_guia": guia, "planta_id": planta["planta_id"]}
            referencia = " ".join(str(texto).split())[:500]
            nombre_accion = "DOCUMENTO_CORREGIR_PLANTA_ORIGEN"
            preview = self.capa.previsualizar(nombre_accion, parametros, actor=ACTOR_B1,
                                              origen=ORIGEN_B1, referencia=referencia)
            if preview.get("estado") == "SIN_CAMBIOS":
                return {"estado": "SIN_CAMBIOS", "accion": nombre_accion,
                        "mensaje": f"La guía {guia} ya tiene esa planta; no hay nada que confirmar."}
            if preview.get("estado") != "PREVIEW":
                return aclaracion(f"No hice cambios en la guía {guia}: {preview.get('mensaje') or 'no se puede preparar la corrección'}.")
            presentacion = {"campo": "planta_origen", "numero_guia": guia,
                            "antes": (preview.get("valor_actual") or {}).get("planta_origen", ""),
                            "despues": planta["nombre"], "origen_directo": True,
                            "empresa": (preview.get("entidad") or {}).get("empresa", ""),
                            "consecuencias": list(preview.get("consecuencias") or [])}
            self._fijar_pendiente(estado, conversacion_id, {
                "token": preview["token"], "accion": nombre_accion, "parametros": parametros,
                "referencia": referencia, "creado_en": self.reloj().isoformat(), "presentacion": presentacion})
            return {"estado": "PREVIEW_PENDIENTE", "accion": nombre_accion,
                    "preview": _preview_publico(presentacion, preview), "mensaje": _mensaje_preview(presentacion)}
        archivo = str((decision.get("documento") or {}).get("archivo") or "")
        propias = [f for f in filas if str(f.get("archivo") or "") == archivo] or filas
        antes = str(propias[0].get("planta_origen_nombre") or "") if len(propias) == 1 else ""
        parametros = {"decision_id": str(decision["decision_id"]), "accion_decision": "SELECCIONAR_OTRA_PLANTA",
                      "planta_id_elegida": planta["planta_id"]}
        referencia = " ".join(str(texto).split())[:500]
        preview = self.capa.previsualizar("DECISION_APLICAR", parametros, actor=ACTOR_B1, origen=ORIGEN_B1,
                                          referencia=referencia)
        if preview.get("estado") == "SIN_CAMBIOS":
            return {"estado": "SIN_CAMBIOS", "accion": accion,
                    "mensaje": f"La revisión de origen de la guía {guia} ya estaba aplicada; no hay nada que confirmar."}
        if preview.get("estado") != "PREVIEW" or preview.get("riesgo") == SENSIBLE:
            return {"estado": "RECHAZADA", "accion": accion, "codigo": preview.get("codigo"),
                    "mensaje": f"No hice cambios en la guía {guia}: " + str(preview.get("mensaje") or "la corrección no "
                                                                         "se puede preparar ahora") + "."}
        presentacion = {"campo": "planta_origen", "numero_guia": guia, "antes": antes, "despues": planta["nombre"]}
        self._fijar_pendiente(estado, conversacion_id, {
            "token": preview["token"], "accion": "DECISION_APLICAR", "parametros": parametros,
            "referencia": referencia, "creado_en": self.reloj().isoformat(), "presentacion": presentacion})
        return {"estado": "PREVIEW_PENDIENTE", "accion": "DECISION_APLICAR",
                "preview": _preview_publico(presentacion, preview), "mensaje": _mensaje_preview(presentacion)}

    def _preview_destino(self, estado: dict, conversacion_id: str, guia: str, decision_id: str, rechazo, *,
                         referencia: str, direccion: str, comuna: str, antes: str, evidencia: str,
                         accion_origen: str) -> dict:
        """Preview de REGISTRAR_DIRECCION (DECISION_APLICAR) con presentación limpia."""
        parametros = {"decision_id": decision_id, "accion_decision": "REGISTRAR_DIRECCION",
                      "direccion_manual": direccion, "comuna_manual": comuna}
        preview = self.capa.previsualizar("DECISION_APLICAR", parametros, actor=ACTOR_B1, origen=ORIGEN_B1,
                                          referencia=referencia)
        if preview.get("estado") == "SIN_CAMBIOS":
            return {"estado": "SIN_CAMBIOS", "accion": accion_origen,
                    "mensaje": f"La guía {guia} ya tiene ese destino; no hay nada que confirmar."}
        if preview.get("estado") != "PREVIEW" or preview.get("riesgo") == SENSIBLE:
            return rechazo(f"No hice cambios en la guía {guia}: la corrección no se puede preparar ahora"
                           + (f" ({preview['mensaje']})." if preview.get("mensaje") else "."))
        presentacion = {"campo": "despachar_a_crudo", "numero_guia": guia,
                        "antes": antes or str((preview.get("valor_actual") or {}).get("valor_documental") or ""),
                        "despues": f"{direccion}, {comuna}", "evidencia": evidencia}
        self._fijar_pendiente(estado, conversacion_id, {
            "token": preview["token"], "accion": "DECISION_APLICAR", "parametros": parametros,
            "referencia": referencia, "creado_en": self.reloj().isoformat(), "presentacion": presentacion})
        return {"estado": "PREVIEW_PENDIENTE", "accion": "DECISION_APLICAR",
                "preview": _preview_publico(presentacion, preview),
                "mensaje": _mensaje_preview(presentacion)}

    def _obra_desde_registro(self, estado: dict, conversacion_id: str, guia: str, previa: dict,
                             texto: str, rechazo) -> dict:
        propuesta = previa["propuesta_publicada"]
        coincidencias = _obra_por_identidad(self.capa._ctx.catalogo_obras().listar_obras(), propuesta)
        if not coincidencias:
            return rechazo(f"No hice cambios en la guía {guia}: la obra propuesta «{nombre_visible(propuesta)}» "
                           "no está registrada en Atlas y no creo obras desde aquí.")
        if len(coincidencias) > 1:
            return rechazo(f"No hice cambios en la guía {guia}: «{nombre_visible(propuesta)}» coincide con más de "
                           "una obra registrada y no elijo entre ellas.")
        obra = coincidencias[0]
        referencia = (f"{str(texto)[:120]} | Investigación B1 previa, guía {guia}: documental "
                      f"{previa.get('valor_documental')!r}; propuesta publicada {propuesta!r}; nivel "
                      f"{previa.get('nivel_evidencia')}; evidencia: {previa.get('evidencia_relevante')}; fuentes: "
                      f"{', '.join(previa.get('fuentes') or []) or 'sin URL'}")[:500]
        # La evidencia viaja también como parámetro: queda en el ledger junto al documental.
        parametros = {"numero_guia": guia, "obra_id": obra.obra_id, "referencia": referencia}
        preview = self.capa.previsualizar("DOCUMENTO_ASIGNAR_OBRA", parametros, actor=ACTOR_B1, origen=ORIGEN_B1,
                                          referencia=referencia)
        if preview.get("estado") == "SIN_CAMBIOS":
            return {"estado": "SIN_CAMBIOS", "accion": ACCION_DESDE_INVESTIGACION,
                    "mensaje": f"La guía {guia} ya tiene la obra {nombre_visible(obra.nombre_canonico)}; "
                               "no hay nada que confirmar."}
        if preview.get("estado") != "PREVIEW" or preview.get("riesgo") == SENSIBLE:
            return rechazo(f"No hice cambios en la guía {guia}: la corrección no se puede preparar ahora"
                           + (f" ({preview['mensaje']})." if preview.get("mensaje") else "."))
        presentacion = {"campo": "obra_destino", "numero_guia": guia,
                        "antes": str((preview.get("valor_actual") or {}).get("obra_destino") or ""),
                        "despues": nombre_visible(obra.nombre_canonico)}
        self._fijar_pendiente(estado, conversacion_id, {
            "token": preview["token"], "accion": "DOCUMENTO_ASIGNAR_OBRA", "parametros": parametros,
            "referencia": referencia, "creado_en": self.reloj().isoformat(), "presentacion": presentacion})
        return {"estado": "PREVIEW_PENDIENTE", "accion": "DOCUMENTO_ASIGNAR_OBRA",
                "preview": _preview_publico(presentacion, preview),
                "mensaje": _mensaje_preview(presentacion)}

    def _cambiar_estado_lote(self, estado: dict, conversacion_id: str, intencion: Intencion, texto: str) -> dict:
        """Varios choferes, UN preview y UNA confirmación. Todo o nada desde
        la resolución: si un solo nombre no identifica exactamente a un
        chofer, no se prepara ningún cambio."""
        accion = intencion.accion
        lote = intencion.lote or {}
        activo = intencion.parametros.get("activo") is True

        def aclaracion(mensaje: str, candidatos: list | None = None) -> dict:
            return {"estado": "ACLARACION_REQUERIDA", "accion": accion, "candidatos": candidatos or [],
                    "mensaje": mensaje}

        if lote.get("grupo") not in (None, "SIN_VIAJES") or not (lote.get("grupo") or lote.get("nombres")):
            return aclaracion("Para cambiar varios choferes a la vez indica sus nombres (por ejemplo «pon inactivos "
                              "a A, B y C») o «los choferes sin viajes». No infiero otros criterios.")
        choferes = self.capa._ctx.choferes()
        if lote.get("grupo") == "SIN_VIAJES":
            # La MISMA lectura de catálogo que "¿cuántos choferes no tienen viajes?".
            lectura = self.capa.previsualizar("CHOFER_CONSULTAR", {"estado": "TODOS", "viajes": "SIN"},
                                              actor=ACTOR_B1, origen=ORIGEN_B1)
            if lectura.get("estado") != "RESULTADO":
                return {"estado": "RECHAZADA", "accion": accion, "codigo": lectura.get("codigo"),
                        "mensaje": lectura.get("mensaje")}
            claves = [str(c["chofer_id"]) for c in lectura["resultado"].get("choferes") or []]
            if not claves:
                return {"estado": "SIN_CAMBIOS", "accion": accion,
                        "mensaje": "No hay choferes sin viajes registrados en el catálogo; no hay nada que cambiar."}
        else:
            claves, problemas, candidatos = [], [], []
            for nombre in dict.fromkeys(str(n) for n in lote["nombres"]):
                resolucion = resolver_chofer(choferes, nombre, incluir_inactivos=True)
                if resolucion["estado"] == "RESUELTO":
                    claves.append(str(resolucion["chofer"]))
                    continue
                opciones = [{"nombre": c["nombre"], "activo": c["activo"], **({"rut": c["rut"]} if c["rut"] else {})}
                            for c in resolucion.get("candidatos") or []]
                candidatos.extend(opciones)
                problemas.append(
                    f"«{nombre}» coincide con más de un chofer: " + "; ".join(
                        c["nombre"] + (f" (RUT {c['rut']})" if c.get("rut") else "") for c in opciones) + "."
                    if opciones else f"«{nombre}»: no encontré ese chofer en el catálogo.")
            if problemas:
                return aclaracion("No preparé ningún cambio (el lote se aplica completo o no se aplica): "
                                  + " ".join(problemas) + " Repite la orden con los nombres completos o el RUT.",
                                  candidatos)
        parametros = {"choferes": list(dict.fromkeys(claves)), "activo": activo}
        preview = self.capa.previsualizar(accion, parametros, actor=ACTOR_B1, origen=ORIGEN_B1,
                                          referencia=str(texto)[:500])
        if preview.get("estado") not in ("PREVIEW", "SIN_CAMBIOS"):
            return {"estado": "RECHAZADA", "accion": accion, "codigo": preview.get("codigo"),
                    "mensaje": preview.get("mensaje")}
        presentacion = _presentacion_chofer_lote(preview, choferes)
        n, total = len(presentacion["cambios"]), len(presentacion["cambios"]) + len(presentacion["sin_cambio"])
        if lote.get("cantidad") and lote["cantidad"] not in (n, total):
            return aclaracion(
                f"Dijiste {lote['cantidad']} choferes, pero encontré {total} "
                f"({n} {_plural(n, 'cambiaría', 'cambiarían')} a {presentacion['objetivo']}). "
                "No preparé ningún cambio; repite la orden sin la cantidad o con la lista de nombres.")
        tablas = _tablas_chofer_lote(presentacion)
        if preview.get("estado") == "SIN_CAMBIOS":
            return {"estado": "SIN_CAMBIOS", "accion": accion, "tablas": tablas,
                    "mensaje": f"{_plural(total, 'El chofer ya estaba', f'Los {total} choferes ya estaban')} "
                               f"{presentacion['objetivo']}{'' if total == 1 else 'S'}; no hay nada que confirmar."}
        self._fijar_pendiente(estado, conversacion_id, {
            "token": preview["token"], "accion": accion, "parametros": parametros,
            "referencia": str(texto)[:500], "creado_en": self.reloj().isoformat(), "presentacion": presentacion})
        return {"estado": "PREVIEW_PENDIENTE", "accion": accion, "preview": _preview_chofer_lote_publico(presentacion),
                "tablas": tablas, "mensaje": _mensaje_chofer_lote(presentacion) + " ¿Confirmas? (sí / no)"}

    def _previsualizar(self, estado: dict, conversacion_id: str, intencion: Intencion, parametros: dict,
                       texto: str) -> dict:
        preview = self.capa.previsualizar(intencion.accion, parametros, actor=ACTOR_B1, origen=ORIGEN_B1,
                                          referencia=str(texto)[:500])
        if preview.get("estado") == "RECHAZADA":
            mensaje = preview.get("mensaje")
            if intencion.accion == "DOCUMENTO_CORREGIR_CAMPO" and parametros.get("campo") == "peso_kg":
                mensaje = _RECHAZO_PESO.get(str(preview.get("codigo")), "{m}").format(
                    guia=parametros.get("numero_guia"), m=mensaje)
            elif intencion.accion == "DOCUMENTO_CORREGIR_CAMPO" and parametros.get("campo") == "fecha":
                mensaje = _RECHAZO_FECHA.get(str(preview.get("codigo")), "{m}. No se corrigió nada.").format(
                    guia=parametros.get("numero_guia"), m=mensaje)
            elif intencion.accion == ACCION_CHOFER_OPERACIONAL:
                mensaje = _RECHAZO_CHOFER.get(str(preview.get("codigo")), "{m}. No se corrigió nada.").format(
                    guia=parametros.get("numero_guia"), m=mensaje)
            elif intencion.accion == "DOCUMENTO_RECUPERAR_MATERIAL" and preview.get("codigo") == "PRECONDICION_FALLIDA":
                mensaje = f"No pude leer el material de la guía {parametros.get('numero_guia')}: {mensaje}. " + \
                    _SUGERENCIA_MATERIAL.format(guia=parametros.get("numero_guia"))
            return {"estado": "RECHAZADA", "accion": intencion.accion, "codigo": preview.get("codigo"),
                    "mensaje": mensaje}
        if preview.get("estado") == "RESULTADO":
            respuesta = {"estado": "RESULTADO_LECTURA", "accion": intencion.accion,
                         "resultado": _resultado_lectura_publico(intencion.accion, preview["resultado"]),
                         "mensaje": _describir_lectura(intencion.accion, preview["resultado"])}
            tablas = _tablas_lectura(intencion.accion, preview["resultado"])
            if tablas:
                respuesta["tablas"] = tablas
            return respuesta
        if (intencion.tipo_vehiculo_declarado
                and (preview.get("valor_propuesto") or {}).get("tipo") not in (None, intencion.tipo_vehiculo_declarado)):
            return {"estado": "ACLARACION_REQUERIDA", "accion": intencion.accion, "mensaje": (
                f"Dijiste {intencion.tipo_vehiculo_declarado}, pero {parametros.get('patente')} es "
                f"{preview['valor_propuesto']['tipo']} en el catálogo. Revisa la patente.")}
        if intencion.accion == "DOCUMENTO_CONFIRMAR_ERROR_DOCUMENTAL_AZA":
            discrepancias = (preview.get("valor_propuesto") or {}).get("discrepancias") or []
            campo = intencion.campo_error_equipo
            patente = intencion.patente_error_equipo
            if (len(discrepancias) != 1 or discrepancias[0].get("campo") != campo
                    or discrepancias[0].get("valor_operacional") != patente):
                self._fijar_pendiente(estado, conversacion_id, None)
                return {"estado": "RECHAZADA", "accion": intencion.accion,
                        "codigo": "PROPUESTA_NO_COINCIDE", "mensaje": (
                            "La patente propuesta debe coincidir con la asignación vigente confirmada y ser la única "
                            "discrepancia documental de esta acción. No se cambió nada.")}
        publico = {k: v for k, v in preview.items() if k != "token"}
        if intencion.accion == ACCION_CHOFER_OPERACIONAL:
            return self._pendiente_chofer_operacional(estado, conversacion_id, preview, parametros, str(texto)[:500])
        if intencion.accion in {"OBRA_REGISTRAR", "OBRA_CORREGIR"} and preview.get("estado") != "SIN_CAMBIOS":
            presentacion = _presentacion_catalogo_obra(preview)
            self._fijar_pendiente(estado, conversacion_id, {
                "token": preview["token"], "accion": intencion.accion, "parametros": parametros,
                "referencia": str(texto)[:500], "creado_en": self.reloj().isoformat(),
                "presentacion": presentacion})
            return {"estado": "PREVIEW_PENDIENTE", "accion": intencion.accion,
                    "preview": _preview_catalogo_obra_publico(presentacion),
                    "mensaje": _mensaje_preview_catalogo_obra(presentacion)}
        if intencion.accion == "CHOFER_CAMBIAR_ESTADO":
            presentacion = _presentacion_chofer_estado(preview)
            visible = _preview_chofer_estado_publico(presentacion)
            if preview.get("estado") == "SIN_CAMBIOS":
                return {"estado": "SIN_CAMBIOS", "accion": intencion.accion, "preview": visible,
                        "mensaje": f"El chofer {presentacion['chofer']} ya está {presentacion['antes']}; "
                                   "no hay nada que confirmar."}
            self._fijar_pendiente(estado, conversacion_id, {
                "token": preview["token"], "accion": intencion.accion, "parametros": parametros,
                "referencia": str(texto)[:500], "creado_en": self.reloj().isoformat(),
                "presentacion": presentacion})
            return {"estado": "PREVIEW_PENDIENTE", "accion": intencion.accion, "preview": visible,
                    "mensaje": _mensaje_chofer_estado(presentacion) + " ¿Confirmas? (sí / no)"}
        if intencion.accion == "VIAJE_AGREGAR_OBSERVACION":
            tablas = _tablas_observacion(preview)
            if preview.get("estado") == "SIN_CAMBIOS":
                return {"estado": "SIN_CAMBIOS", "accion": intencion.accion, "preview": publico, "tablas": tablas,
                        "mensaje": "No hay cambios válidos que confirmar. " + _describir_preview(preview)}
            self._fijar_pendiente(estado, conversacion_id, {
                "token": preview["token"], "accion": intencion.accion, "parametros": parametros,
                "referencia": str(texto)[:500], "creado_en": self.reloj().isoformat()})
            return {"estado": "PREVIEW_PENDIENTE", "accion": intencion.accion, "preview": publico, "tablas": tablas,
                    "mensaje": _describir_preview(preview) + " ¿Confirmas? (sí / no)"}
        if preview.get("estado") == "SIN_CAMBIOS" and intencion.accion == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL":
            archivo = preview["entidad"]["id"]
            if any((d.get("contexto") or {}).get("revision_ruta_destino_confirmado")
                   and d["documento"]["archivo"] == archivo for d in self.capa._ctx.decisiones()):
                return self._proponer_ruta(estado, conversacion_id, parametros["numero_guia"], texto, archivo)
        if preview.get("estado") == "SIN_CAMBIOS":
            mensaje = "Eso ya está así; no hay nada que confirmar."
            if intencion.accion == "DOCUMENTO_RECUPERAR_MATERIAL":
                # Abstención: la lectura no da un material mejor que el actual.
                guia, propuesto = parametros.get("numero_guia"), preview.get("valor_propuesto") or {}
                actual = ((preview.get("valor_actual") or {}).get("descripcion_material") or "").strip()
                mensaje = ((f"La guía {guia} ya tiene el material {_material_legible(actual)} y la evidencia original "
                            "no aporta uno mejor" if actual else
                            f"La evidencia original no permite proponer un material confiable para la guía {guia}")
                           + f" (resultado {propuesto.get('veredicto')}; lectura OCR "
                           f"{_material_legible(propuesto.get('lectura_ocr'))}). No se cambió nada. "
                           + _SUGERENCIA_MATERIAL.format(guia=guia))
            if intencion.accion == "VIAJE_AGRUPAR_GUIAS":
                unico = (preview.get("valor_propuesto") or {}).get("viaje_unico") or {}
                mensaje = (f"Las guías {', '.join((preview.get('entidad') or {}).get('guias') or [])} ya pertenecen "
                           f"al mismo viaje (transporte principal {unico.get('numero_transporte_principal')}); "
                           "no hay nada que confirmar.")
            if intencion.accion == "VIAJE_SEPARAR_GUIAS":
                entidad = preview.get("entidad") or {}
                mensaje = (f"{'La guía' if len(entidad.get('guias') or []) == 1 else 'Las guías'} "
                           f"{', '.join(entidad.get('guias') or [])} ya "
                           f"{'forma' if len(entidad.get('transportes') or []) == 1 else 'forman'} un viaje propio "
                           f"(transporte {', '.join(entidad.get('transportes') or [])}); no está agrupada con otro "
                           "transporte y no hay nada que separar.")
            return {"estado": "SIN_CAMBIOS", "accion": intencion.accion, "preview": publico, "mensaje": mensaje}
        if preview.get("riesgo") == SENSIBLE:
            return {"estado": "REQUIERE_AUTORIZACION_SENSIBLE", "accion": intencion.accion, "preview": publico,
                    "mensaje": ("Esta operación es SENSIBLE (" + _describir_preview(preview) + ") y requiere "
                                "autorización sensible explícita de un humano; B1 no la ejecuta como operación normal.")}
        self._fijar_pendiente(estado, conversacion_id, {
            "token": preview["token"], "accion": intencion.accion, "parametros": parametros,
            "referencia": str(texto)[:500], "creado_en": self.reloj().isoformat()})
        return {"estado": "PREVIEW_PENDIENTE", "accion": intencion.accion, "preview": publico,
                "mensaje": _describir_preview(preview) + " ¿Confirmas? (sí / no)"}

    def _pendiente_chofer_operacional(self, estado: dict, conversacion_id: str, preview: Mapping[str, object],
                                      parametros: dict, referencia: str, *, estado_respuesta: str = "PREVIEW_PENDIENTE",
                                      prefijo: str = "") -> dict:
        """Preview del chofer operacional: guía, chofer actual/propuesto y RUT.
        Con discrepancia de RUT sin confirmar, el pendiente sólo se ejecuta con
        la confirmación administrativa específica, nunca con un "sí"."""
        publico = {k: v for k, v in preview.items() if k != "token"}
        propuesto = preview.get("valor_propuesto") or {}
        if preview.get("estado") == "SIN_CAMBIOS":
            self._fijar_pendiente(estado, conversacion_id, None)
            return {"estado": "SIN_CAMBIOS", "accion": ACCION_CHOFER_OPERACIONAL, "preview": publico, "mensaje": (
                f"{prefijo}La guía {(preview.get('entidad') or {}).get('numero_guia')} ya tiene como chofer "
                f"operacional a {propuesto.get('chofer')}; no hay nada que confirmar.")}
        administrativa = bool(propuesto.get("discrepancia_rut")) and not propuesto.get("discrepancia_confirmada")
        self._fijar_pendiente(estado, conversacion_id, {
            "token": preview["token"], "accion": ACCION_CHOFER_OPERACIONAL, "parametros": parametros,
            "referencia": referencia, "creado_en": self.reloj().isoformat(), "huella_base": preview["huella_base"],
            "requiere_confirmacion_discrepancia": administrativa, "preview_publico": publico})
        respuesta = {"estado": estado_respuesta, "accion": ACCION_CHOFER_OPERACIONAL, "preview": publico,
                     "mensaje": prefijo + _describir_preview(preview)
                                + (_PIDE_DISCREPANCIA if administrativa else " ¿Confirmas? (sí / no)")}
        if estado_respuesta == "PREVIEW_RENOVADO":
            respuesta["ejecutado"] = False
        if administrativa:
            respuesta["confirmacion_requerida"] = "DISCREPANCIA_RUT"
        return respuesta

    def _confirmar_chofer_operacional(self, estado: dict, conversacion_id: str, pendiente: dict,
                                      discrepancia_rut: bool) -> dict:
        requiere = bool(pendiente.get("requiere_confirmacion_discrepancia"))
        if requiere and not discrepancia_rut:
            return {"estado": "PREVIEW_PENDIENTE", "accion": ACCION_CHOFER_OPERACIONAL,
                    "preview": pendiente.get("preview_publico"), "confirmacion_requerida": "DISCREPANCIA_RUT",
                    "mensaje": "No apliqué nada." + _PIDE_DISCREPANCIA}
        if discrepancia_rut and not requiere:
            return {"estado": "ACLARACION_REQUERIDA", "accion": ACCION_CHOFER_OPERACIONAL, "candidatos": [],
                    "mensaje": "Esta corrección no tiene una discrepancia de RUT que confirmar; responde «sí» o «no»."}

        def renovar(motivo: str) -> dict:
            # Siempre desde los parámetros sin confirmación administrativa: una
            # discrepancia vigente vuelve a exigirla sobre el preview nuevo.
            nuevo = self.capa.previsualizar(ACCION_CHOFER_OPERACIONAL, pendiente["parametros"], actor=ACTOR_B1,
                                            origen=ORIGEN_B1, referencia=pendiente.get("referencia", ""))
            if nuevo.get("estado") == "RECHAZADA":
                self._fijar_pendiente(estado, conversacion_id, None)
                return {"estado": "RECHAZADA", "accion": ACCION_CHOFER_OPERACIONAL, "codigo": nuevo.get("codigo"),
                        "mensaje": f"No ejecuté nada: {motivo} y la corrección ya no es válida ({nuevo.get('mensaje')})."}
            return self._pendiente_chofer_operacional(
                estado, conversacion_id, nuevo, pendiente["parametros"], pendiente.get("referencia", ""),
                estado_respuesta="PREVIEW_RENOVADO", prefijo=f"No ejecuté nada: {motivo}. ")

        token = pendiente["token"]
        if discrepancia_rut:
            # El MISMO preview que vio el humano, ahora con su confirmación
            # administrativa: si algo cambió desde entonces, no se ejecuta.
            confirmado = self.capa.previsualizar(
                ACCION_CHOFER_OPERACIONAL, {**pendiente["parametros"], "confirmar_discrepancia_rut": True},
                actor=ACTOR_B1, origen=ORIGEN_B1, referencia=pendiente.get("referencia", ""))
            if confirmado.get("estado") != "PREVIEW" or confirmado.get("huella_base") != pendiente.get("huella_base"):
                return renovar("cambió la información")
            token = confirmado["token"]
        resultado = self.capa.ejecutar(token, actor=ACTOR_B1, origen=ORIGEN_B1, confirmado_por=self.usuario,
                                       accion_esperada=ACCION_CHOFER_OPERACIONAL)
        estado_capa = resultado.get("estado")
        if estado_capa == "PREVIEW_OBSOLETO" or resultado.get("codigo") in {"PREVIEW_EXPIRADO", "TOKEN_DESCONOCIDO"}:
            return renovar("cambió la información" if estado_capa == "PREVIEW_OBSOLETO" else "la propuesta expiró")
        self._fijar_pendiente(estado, conversacion_id, None)
        if estado_capa == "APLICADA" and resultado.get("persistencia_verificada"):
            entidad, despues = resultado.get("entidad") or {}, resultado.get("despues") or {}
            return {"estado": "EJECUTADA", "accion": ACCION_CHOFER_OPERACIONAL, "resultado": resultado, "mensaje": (
                f"Listo: la guía {entidad.get('numero_guia')} quedó con chofer operacional {despues.get('chofer')} "
                f"(RUT {despues.get('rut_chofer')}). Se conservan el RUT impreso, el OCR y la fotografía; las demás "
                "guías del transporte no cambiaron.")}
        if estado_capa == "SIN_CAMBIOS":
            return {"estado": "SIN_CAMBIOS", "accion": ACCION_CHOFER_OPERACIONAL, "mensaje": "Ya estaba aplicado."}
        restaurado = " Atlas restauró el estado anterior." if resultado.get("respaldo_restaurado") else ""
        return {"estado": "FALLIDA" if estado_capa in {"FALLIDA", "APLICADA"} else "RECHAZADA",
                "accion": ACCION_CHOFER_OPERACIONAL, "codigo": resultado.get("codigo"),
                "mensaje": f"No se aplicó la corrección del chofer: {resultado.get('mensaje') or 'sin verificación'}."
                           f"{restaurado}"}

    def _confirmar(self, estado: dict, conversacion_id: str, *, discrepancia_rut: bool = False) -> dict:
        pendiente = (estado.get("conversaciones", {}).get(conversacion_id) or {}).get("pendiente")
        if not pendiente:
            return {"estado": "SIN_PREVIEW_PENDIENTE", "aplicado": False, "mensaje": MENSAJE_SIN_PREVIEW}
        if pendiente.get("accion") == ACCION_CHOFER_OPERACIONAL:
            return self._confirmar_chofer_operacional(estado, conversacion_id, pendiente, discrepancia_rut)
        if pendiente.get("accion") == "FICHA_EDITAR" and pendiente.get("tipo") == "DESTINO_DUPLICADO":
            if discrepancia_rut:
                return {"estado": "ACLARACION_REQUERIDA", "candidatos": [],
                        "mensaje": "La propuesta de destino no tiene una discrepancia de RUT que confirmar; responde «sí» o «no»."}
            from atlas_core.destinos_duplicados_b1 import confirmar as confirmar_duplicado
            return confirmar_duplicado(self, estado, conversacion_id, pendiente, actor=ACTOR_B1, origen=ORIGEN_B1)
        if pendiente.get("accion") == "FICHA_EDITAR":
            if discrepancia_rut:
                return {"estado": "ACLARACION_REQUERIDA", "candidatos": [],
                        "mensaje": "Los cambios de la ficha no tienen una discrepancia de RUT que confirmar; responde «sí» o «no»."}
            from atlas_core.edicion_ficha_b1 import confirmar_lote
            return confirmar_lote(self, estado, conversacion_id, pendiente, actor=ACTOR_B1, origen=ORIGEN_B1)
        if discrepancia_rut:
            return {"estado": "ACLARACION_REQUERIDA", "candidatos": [],
                    "mensaje": "No hay una discrepancia de RUT pendiente de confirmar; responde «sí» o «no»."}
        resultado = self.capa.ejecutar(pendiente["token"], actor=ACTOR_B1, origen=ORIGEN_B1,
                                       confirmado_por=self.usuario, accion_esperada=pendiente["accion"])
        estado_capa = resultado.get("estado")
        presentacion = pendiente.get("presentacion")
        if estado_capa == "APLICADA":
            self._fijar_pendiente(estado, conversacion_id, None)
            if pendiente["accion"] == "DOCUMENTO_RECALCULAR_RUTA":
                datos = resultado["despues"]
                mensajes = [f"Guía {x['numero_guia']}: ruta calculada, {x['distancia_km']} km."
                            for x in datos["recalculadas"]]
                for x in datos["fallidas"]:
                    motivo = x["motivo"]
                    consejo = ("Comprueba la conexión y vuelve a pulsar Recalcular ruta."
                               if "CONEXION" in motivo or "TIMEOUT" in motivo else
                               explicar_ruta_pendiente(x))
                    if consejo.startswith("no se pudo"):
                        consejo = "Verifica la ubicación y el servicio de rutas antes de reintentar."
                    if motivo == "SIN_CREDENCIAL":
                        consejo = "Pide al administrador revisar la credencial del proveedor y vuelve a intentar."
                    mensajes.append(f"Guía {x['numero_guia']}: pendiente ({motivo}). {consejo}")
                return {"estado": "EJECUTADA", "accion": pendiente["accion"], "resultado": resultado,
                        "mensaje": " ".join(mensajes)}
            if presentacion:
                if presentacion.get("tipo") == "chofer_estado_lote":
                    return self._resultado_chofer_lote(pendiente, presentacion, resultado)
                if presentacion.get("tipo") == "chofer_estado":
                    reconciliada = bool((resultado.get("reconciliacion") or {}).get("ejecutado"))
                    return {"estado": "EJECUTADA", "accion": pendiente["accion"],
                            "resultado": _resultado_chofer_estado_publico(presentacion, reconciliada=reconciliada),
                            "mensaje": f"Listo: el chofer {presentacion['chofer']} quedó {presentacion['despues']}."
                                       + (" Bandeja reconciliada." if reconciliada else "")}
                if presentacion.get("tipo") == "obra_catalogo":
                    resultado_visible = {"estado": "APLICADA", "obra": {"nombre": presentacion["despues"]},
                                         "revalidacion": "focal del catálogo y conciliación ejecutadas"}
                    verbo = "creada" if presentacion["operacion"] == "REGISTRAR" else "corregida"
                    return {"estado": "EJECUTADA", "accion": pendiente["accion"], "resultado": resultado_visible,
                            "mensaje": f"Obra {verbo}: {presentacion['despues']}."}
                campo = _campo_presentacion(presentacion)
                visible = {**resultado, "antes": {campo["clave"]: presentacion["antes"]},
                           "despues": {campo["clave"]: presentacion["despues"]}}
                return {"estado": "EJECUTADA", "accion": pendiente["accion"], "resultado": visible,
                        "mensaje": f"Aplicado: la guía {presentacion['numero_guia']} {campo['aplicado']} "
                                   f"{presentacion['despues']}."}
            if pendiente["accion"] == "VIAJE_AGREGAR_OBSERVACION":
                observaciones = (resultado.get("despues") or {}).get("observaciones") or {}
                n = len(observaciones)
                tablas = [{"tipo": "observacion_viaje_aplicada", "resumen": "",
                           "columnas": ["Transporte", "Observación resultante (verificada en disco)"],
                           "filas": [[t, nota.replace("\n", " | ")] for t, nota in observaciones.items()]}]
                return {"estado": "EJECUTADA", "accion": pendiente["accion"], "resultado": resultado,
                        "tablas": tablas,
                        "mensaje": f"Listo: observación agregada y verificada en {n} {_plural(n, 'viaje', 'viajes')}. "
                                   "Recarga Atlas Viajes para verla en Observaciones."}
            if pendiente["accion"] == "DOCUMENTO_CORREGIR_CAMPO" and pendiente["parametros"].get("campo") == "peso_kg":
                return {"estado": "EJECUTADA", "accion": pendiente["accion"], "resultado": resultado,
                        "mensaje": (f"Listo: la guía {pendiente['parametros']['numero_guia']} quedó con peso "
                                    f"{_peso_legible((resultado.get('despues') or {}).get('peso_kg'))} "
                                    f"(antes {_peso_legible((resultado.get('antes') or {}).get('peso_kg'))}). "
                                    "La corrección queda registrada y Atlas no la reemplazará con una nueva lectura.")}
            if pendiente["accion"] == "DOCUMENTO_CORREGIR_CAMPO" and pendiente["parametros"].get("campo") == "descripcion_material":
                return {"estado": "EJECUTADA", "accion": pendiente["accion"], "resultado": resultado,
                        "mensaje": (f"Listo: la guía {pendiente['parametros']['numero_guia']} quedó con material "
                                    f"{_material_legible((resultado.get('despues') or {}).get('descripcion_material'))} "
                                    f"(antes {_material_legible((resultado.get('antes') or {}).get('descripcion_material'))}). "
                                    "La corrección queda registrada y Atlas no la reemplazará con una nueva lectura.")}
            if pendiente["accion"] == "DOCUMENTO_CORREGIR_CAMPO" and pendiente["parametros"].get("campo") == "fecha":
                return {"estado": "EJECUTADA", "accion": pendiente["accion"], "resultado": resultado,
                        "mensaje": (f"Listo: la guía {pendiente['parametros']['numero_guia']} quedó con fecha de emisión "
                                    f"{_fecha_emision_legible((resultado.get('despues') or {}).get('fecha'))} "
                                    f"(antes {_fecha_emision_legible((resultado.get('antes') or {}).get('fecha'))}). "
                                    "La corrección queda registrada y Atlas no la reemplazará con una nueva lectura.")}
            if pendiente["accion"] == "DOCUMENTO_RECUPERAR_MATERIAL":
                despues = resultado.get("despues") or {}
                return {"estado": "EJECUTADA", "accion": pendiente["accion"], "resultado": resultado,
                        "mensaje": (f"Listo: la guía {pendiente['parametros']['numero_guia']} quedó con material "
                                    f"{_material_legible(despues.get('descripcion_material'))}, leído de la evidencia "
                                    "original. No quedó registrado como decisión humana.")}
            if pendiente["accion"] == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL":
                reporte = (resultado.get("revalidacion") or {}).get("reporte") or {}
                if not resultado.get("persistencia_verificada"):
                    return {"estado": "FALLIDA", "accion": pendiente["accion"],
                            "mensaje": "No se pudo verificar la persistencia del destino."}
                despues = resultado.get("despues") or {}
                if pendiente["parametros"].get("conservar_estado"):
                    mensaje = ("Destino operacional guardado y verificado. La ruta histórica se conserva y "
                               "requiere comprobación para la nueva dirección.")
                elif despues.get("ruta") == "CALCULADA":
                    mensaje = (f"Destino operacional guardado y verificado. Ruta recalculada: "
                               f"{despues.get('distancia_km')} km.")
                else:
                    import json
                    try:
                        ledger = json.loads(self.capa._ctx.archivos["ledger_decisiones"].read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        ledger = {}
                    causa = ruta_pendiente_de_destino(ledger, str(pendiente["parametros"].get("numero_guia") or ""),
                                                      str(pendiente["parametros"].get("archivo") or ""))
                    mensaje = ("Destino operacional guardado y verificado, pero la ruta no se pudo calcular: "
                               + (causa or "no se pudo calcular con seguridad para esta dirección.")
                               + " Usa Recalcular ruta para volver a intentarlo con este destino.")
                if not reporte.get("regenerado"):
                    mensaje += " No se pudo actualizar el viaje; vuelve a cargar Atlas."
                if not pendiente["parametros"].get("conservar_estado") and not (resultado.get("reconciliacion") or {}).get("ejecutado"):
                    mensaje += " No se pudo actualizar la bandeja de revisiones."
                salida = {"estado": "EJECUTADA", "accion": pendiente["accion"], "resultado": resultado,
                          "mensaje": mensaje}
                if not pendiente["parametros"].get("conservar_estado") and despues.get("ruta") != "CALCULADA":
                    salida["ruta_pendiente"] = mensaje.split("calcular: ", 1)[-1]
                return salida
            return {"estado": "EJECUTADA", "accion": pendiente["accion"], "resultado": resultado,
                    "mensaje": _describir_resultado(resultado)}
        if estado_capa == "PREVIEW_OBSOLETO" or resultado.get("codigo") in {"PREVIEW_EXPIRADO", "TOKEN_DESCONOCIDO"}:
            nuevo = resultado.get("preview_nuevo") or self.capa.previsualizar(
                pendiente["accion"], pendiente["parametros"], actor=ACTOR_B1, origen=ORIGEN_B1,
                referencia=pendiente.get("referencia", ""))
            motivo = "cambió la información" if estado_capa == "PREVIEW_OBSOLETO" else "la propuesta expiró"
            if nuevo.get("estado") != "PREVIEW":
                self._fijar_pendiente(estado, conversacion_id, None)
                return {"estado": "PREVIEW_RENOVADO", "accion": pendiente["accion"], "ejecutado": False,
                        "mensaje": f"No ejecuté nada: {motivo} y ya no hay cambio que confirmar "
                                   f"({nuevo.get('estado')}: {nuevo.get('mensaje', 'sin cambios')})."}
            if presentacion:
                if presentacion.get("tipo") == "chofer_estado_lote":
                    presentacion = _presentacion_chofer_lote(nuevo, self.capa._ctx.choferes())
                    self._fijar_pendiente(estado, conversacion_id, {**pendiente, "token": nuevo["token"],
                                                                   "creado_en": self.reloj().isoformat(),
                                                                   "presentacion": presentacion})
                    return {"estado": "PREVIEW_RENOVADO", "accion": pendiente["accion"], "ejecutado": False,
                            "preview": _preview_chofer_lote_publico(presentacion),
                            "tablas": _tablas_chofer_lote(presentacion),
                            "mensaje": f"No ejecuté nada: {motivo}. " + _mensaje_chofer_lote(presentacion)
                                       + " ¿Confirmas? (sí / no)"}
                if presentacion.get("tipo") == "chofer_estado":
                    presentacion = _presentacion_chofer_estado(nuevo)
                    self._fijar_pendiente(estado, conversacion_id, {**pendiente, "token": nuevo["token"],
                                                                   "creado_en": self.reloj().isoformat(),
                                                                   "presentacion": presentacion})
                    return {"estado": "PREVIEW_RENOVADO", "accion": pendiente["accion"], "ejecutado": False,
                            "preview": _preview_chofer_estado_publico(presentacion),
                            "mensaje": f"No ejecuté nada: {motivo}. " + _mensaje_chofer_estado(presentacion)
                                       + " ¿Confirmas? (sí / no)"}
                if presentacion.get("tipo") == "obra_catalogo":
                    presentacion = _presentacion_catalogo_obra(nuevo)
                    self._fijar_pendiente(estado, conversacion_id, {**pendiente, "token": nuevo["token"],
                                                                   "creado_en": self.reloj().isoformat(),
                                                                   "presentacion": presentacion})
                    return {"estado": "PREVIEW_RENOVADO", "accion": pendiente["accion"], "ejecutado": False,
                            "preview": _preview_catalogo_obra_publico(presentacion),
                            "mensaje": f"No ejecuté nada: {motivo}. " + _mensaje_preview_catalogo_obra(presentacion)}
                if (presentacion.get("campo") or "obra_destino") == "obra_destino":
                    presentacion = {**presentacion,
                                    "antes": str((nuevo.get("valor_actual") or {}).get("obra_destino") or "")}
                elif presentacion.get("origen_directo"):
                    presentacion = {**presentacion,
                                    "antes": str((nuevo.get("valor_actual") or {}).get("planta_origen") or ""),
                                    "empresa": str((nuevo.get("entidad") or {}).get("empresa") or ""),
                                    "consecuencias": list(nuevo.get("consecuencias") or [])}
                self._fijar_pendiente(estado, conversacion_id, {**pendiente, "token": nuevo["token"],
                                                               "creado_en": self.reloj().isoformat(),
                                                               "presentacion": presentacion})
                return {"estado": "PREVIEW_RENOVADO", "accion": pendiente["accion"], "ejecutado": False,
                        "preview": _preview_publico(presentacion, nuevo),
                        "mensaje": f"No ejecuté nada: {motivo}. " + _mensaje_preview(presentacion)}
            self._fijar_pendiente(estado, conversacion_id, {**pendiente, "token": nuevo["token"],
                                                           "creado_en": self.reloj().isoformat()})
            renovado = {"estado": "PREVIEW_RENOVADO", "accion": pendiente["accion"], "ejecutado": False,
                        "preview": {k: v for k, v in nuevo.items() if k != "token"},
                        "mensaje": f"No ejecuté nada: {motivo}. Propuesta vigente: {_describir_preview(nuevo)} "
                                   "¿Confirmas? (sí / no)"}
            if pendiente["accion"] == "VIAJE_AGREGAR_OBSERVACION":
                renovado["tablas"] = _tablas_observacion(nuevo)
            return renovado
        self._fijar_pendiente(estado, conversacion_id, None)
        if estado_capa == "SIN_CAMBIOS":
            return {"estado": "SIN_CAMBIOS", "accion": pendiente["accion"], "mensaje": "Ya estaba aplicado."}
        mensaje = resultado.get("mensaje")
        if (presentacion or {}).get("tipo") == "chofer_estado_lote" and estado_capa == "FALLIDA":
            # El lote nunca queda a medias en silencio: la capa restauró el
            # respaldo tomado antes del primer cambio.
            mensaje = (f"No se aplicó el lote ({mensaje}). "
                       + ("Se restauró el catálogo: ningún chofer cambió de estado."
                          if resultado.get("respaldo_restaurado") else "Revisa el catálogo de choferes."))
        return {"estado": "RECHAZADA" if estado_capa == "RECHAZADA" else "FALLIDA", "accion": pendiente["accion"],
                "codigo": resultado.get("codigo"), "mensaje": mensaje}

    def _resultado_chofer_lote(self, pendiente: dict, presentacion: Mapping[str, object], resultado: dict) -> dict:
        """Resultado individual (una fila por chofer, estado leído tras aplicar)
        y agregado, sin claves internas."""
        finales = (resultado.get("despues") or {}).get("activo") or {}
        objetivo, cambios = presentacion["objetivo"], presentacion["cambios"]
        reconciliada = bool((resultado.get("reconciliacion") or {}).get("ejecutado"))
        n = len(cambios)
        tablas = [{"tipo": "choferes_estado_aplicado", "resumen": "", "columnas": ["Chofer", "Antes", "Ahora"],
                   "filas": [[f["nombre"], f["antes"], _estado_legible(finales.get(f["clave"]))] for f in cambios]}]
        tablas += [t for t in _tablas_chofer_lote(presentacion) if t["tipo"] == "choferes_ya_en_estado"]
        visible = {"estado": "APLICADA", "entidad": {"nombre": f"{n} {_plural(n, 'chofer', 'choferes')}"},
                   "antes": {"activo": presentacion["origen"] == "ACTIVO"},
                   "despues": {"activo": objetivo == "ACTIVO"},
                   "choferes_cambiados": n, "choferes_sin_cambio": len(presentacion["sin_cambio"]),
                   "bandeja_reconciliada": reconciliada}
        return {"estado": "EJECUTADA", "accion": pendiente["accion"], "resultado": visible, "tablas": tablas,
                "mensaje": f"Listo: {n} {_plural(n, 'chofer quedó', 'choferes quedaron')} {objetivo}"
                           f"{'' if n == 1 else 'S'}." + (" Bandeja reconciliada." if reconciliada else "")}
