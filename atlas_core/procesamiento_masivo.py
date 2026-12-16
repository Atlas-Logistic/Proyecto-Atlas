"""Procesamiento reanudable de carpetas de guías de despacho."""

from __future__ import annotations

import csv
import hashlib
from contextvars import ContextVar
import json
import logging
import os
import re
import sys
import time
import tempfile
import unicodedata
import weakref
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Callable, Iterable, Mapping

from atlas_core.almacenamiento_portable import bloqueo_sesion, escribir_json_atomico
from atlas_core.deduplicacion_ingesta import (
    ClasificacionDuplicado,
    clasificar_reingesta_documental,
    sha256_binario,
)
from atlas_core.ingesta_pdf import (
    MIME_PDF, PaginaPdfRasterizada, ProveedorPaginaPdf, detectar_mime_documento, directorio_evidencia_pdf_para_dataset,
    PAGINA_OK, construir_asociacion_evidencia_adicional, evidencia_adicional_ya_registrada,
    identificador_pagina_pdf, leer_manifiestos_pdf, proveedor_para_documento, rasterizar_pdf,
    registrar_evidencia_adicional, separar_identificador_pagina_pdf, verificar_pagina_derivada,
)
from atlas_core.catalogos import (
    buscar_chofer_por_nombre_exacto,
    buscar_chofer_por_rut,
    buscar_empresa_por_rut,
    cargar_catalogo_json,
    corroborar_chofer_por_nombre_y_rut_documental,
    enriquecer_datos_con_catalogos,
    normalizar_rut,
    resolver_nombre_chofer_difuso,
    resolver_nombre_empresa_difuso,
    resolver_patente_canonica,
)
from atlas_core.normalizacion_semantica import normalizar_nombre_societario
from atlas_core.investigacion_documental import archivos_en_investigacion, raiz_desde_actual
from atlas_core.evidencia_documental import (
    RELECTURA_PROMOVIDA, RELECTURA_RECHAZADA, registrar_relectura, relectura_ya_registrada,
    resolver_ruta_evidencia,
)
from atlas_core.orientacion_documental import directorio_orientacion_para_raiz, normalizar_orientacion
from atlas_core.validadores import (
    EstadoValidacion,
    rut_documentalmente_confirmado_invalido,
    validar_rut_chileno,
)
from atlas_core.clasificador_material import clasificar_material
from atlas_core.material_codigo_sap import analizar_items_material
from atlas_core.comprobantes_pesaje import (
    TIPO_DOCUMENTAL_COMPROBANTE_PESAJE,
    extraer_comprobante_pesaje_aza,
)
from atlas_core.credibilidad_campos import (
    NivelCredibilidad,
    evaluar_credibilidad_direccion,
    evaluar_credibilidad_entidad_nombre,
    evaluar_credibilidad_material,
    evaluar_credibilidad_peso,
)
from atlas_core.experimento_numero_guia_contextual import decidir_bloques_ocr
from atlas_core.extractor import (
    _chofer_lineal_contaminado,
    _consensuar_transporte_focal,
    _extraer_asociaciones_geometricas,
    _extraer_fecha_geometrico,
    _extraer_identidad_cliente_cabecera_truncada,
    _extraer_identidad_cliente_recortada_geometrica,
    _extraer_numero_guia_geometrico,
    _extraer_patentes_geometrico,
    _extraer_rut_chofer_geometrico,
    _extraer_rut_cliente_geometrico,
    _extraer_transporte_geometrico,
    _extraer_chofer_geometrico,
    _patente_valida,
    _peso_tiene_forma_sospechosa,
    _reexaminar_peso_por_baja_confianza,
    contiene_residuo_etiqueta_compuesta,
    detectar_captura_recortada_posible,
    etiqueta_propietaria_valor_encabezado,
    extraer_datos,
    patron_etiqueta_fecha,
)

# Bloque P2 SPAWN/IPC -- `atlas_core.ocr` (vía `easyocr` -> `torch` ->
# `torchvision`) y `atlas_core.ocr_provider` cuestan, medido, ~6.3 s SOLO
# en importar -- antes de ejecutar una sola línea. Los consumidores "sin
# OCR" de este módulo (`reconciliar_estado_derivado.py`, `aplicar_
# decision_pendiente.py`, cualquier revalidador `_sin_ocr`) NUNCA llaman
# `procesar_archivo`/`procesar_carpeta` (los dos ÚNICOS lugares de este
# archivo que de verdad leen imagen), así que pagaban ese costo en CADA
# subproceso de Desktop sin usarlo jamás.
#
# Envoltorios diferidos en vez de un `import` dentro de la función: la
# suite existente parchea estos nombres como atributos DE ESTE MÓDULO
# (`monkeypatch.setattr(procesamiento_masivo, "leer_texto_imagen", ...)`)
# -- un `from atlas_core.ocr import X` local dentro de `procesar_archivo`
# crearía una variable LOCAL que ignora ese parche por completo (build
# roto: 160 tests). Cada envoltorio seguirá siendo el atributo del módulo
# que un test puede reemplazar; sin parche, importa `atlas_core.ocr`
# recién en la primera llamada real (costo pagado una sola vez por
# proceso, cacheado por `sys.modules` -- nunca en un proceso que jamás
# procesa una imagen).
def leer_texto_imagen(*args, **kwargs):
    from atlas_core.ocr import leer_texto_imagen as _f
    return _f(*args, **kwargs)


def leer_bloques_imagen(*args, **kwargs):
    from atlas_core.ocr import leer_bloques_imagen as _f
    return _f(*args, **kwargs)


def _leer_fecha_focal(*args, **kwargs):
    from atlas_core.ocr import _leer_fecha_focal as _f
    return _f(*args, **kwargs)


def _leer_transporte_focal(*args, **kwargs):
    from atlas_core.ocr import _leer_transporte_focal as _f
    return _f(*args, **kwargs)


def crear_proveedor_ocr(*args, **kwargs):
    from atlas_core.ocr_provider import crear_proveedor_ocr as _f
    return _f(*args, **kwargs)


# `ALLOWLIST_FECHA`/`ALLOWLIST_TRANSPORTE` son literales de texto sin
# ninguna dependencia real de `easyocr`/`torch` -- sólo viven en
# `atlas_core.ocr` por cercanía temática. Ningún test parchea estos dos
# como atributos de `procesamiento_masivo` (a diferencia de las funciones
# de arriba), así que replicar el valor aquí es más simple y no reintroduce
# el import pesado -- `atlas_core.ocr` sigue siendo la fuente canónica;
# si su valor cambiara alguna vez, `tests/test_ocr.py` lo detecta.
ALLOWLIST_FECHA = "0123456789-/ "
ALLOWLIST_TRANSPORTE = "0123456789OoDdQqIl| .-"
from atlas_core.trazabilidad_ocr import (
    ESTADO_BLOQUES_DISPONIBLES,
    ESTADO_BLOQUES_NO_DISPONIBLES,
    ESTADO_BLOQUES_NO_SOLICITADOS,
    persistir_traza_ocr,
    ruta_traza_ocr,
)
from atlas_core.catalogo_plantas import CatalogoPlantas
from atlas_core.catalogo_vehiculos import cargar_catalogo_vehiculos
from atlas_core.catalogo_clientes import (
    CatalogoClientes,
    ErrorCatalogoClientes,
    EstadoBusquedaCliente,
    EstadoCalidadCliente,
    EstadoVigenciaCliente,
    normalizar_rut_cliente,
)
from atlas_core.convergencia_identidad_conocida import (
    RESULTADO_RESUELTO,
    reconciliar_patentes_por_asignacion_chofer,
    resolver_identidad_cliente_contextual,
)
from atlas_core.catalogo_destinos import (
    calle_de_direccion_catalogo, direccion_confirmada_coincide, normalizar_nombre_destino,
)
from atlas_core.catalogo_obras_destinos import (
    CatalogoObrasDestinos,
    ErrorCatalogoObrasDestinos,
    ResolucionObraDestino,
)
from atlas_core.motor_evidencia_obras import (
    nombre_obra_documental_parece_incompleto,
    resolver_obra_por_prefijo_documental_confirmado,
    resolver_obra_por_recorte_corroborado_por_destino,
)
from atlas_core.decisiones_pendientes import (
    clasificar_patentes_por_asignacion_vigente,
    detectar_decisiones_documento,
)
from atlas_core.rutas.destino_entrega import (
    CAMPOS_ENTREGA_DOCUMENTO,
    calcular_ruta_con_planta_conocida,
    despachar_a_documental,
    resolver_entrega_documento,
)
from atlas_core.registro_obra_destino import motivo_destino_documental_no_confiable
from atlas_core.rutas.destino_estructurado import extraer_identificadores_destino
from atlas_core.rutas.modelos import EstadoRuta
from atlas_core.rutas.origen_evidencia import (
    FUENTE_CATEGORIA_DESTINO_EXTERNO,
    conflicto_gps_tiene_evidencia_real,
)
from atlas_core.telemetria.modelos import EstadoSeleccionRecorrido
from atlas_core.telemetria.seleccion_recorrido import (
    ORIGEN_GPS_CONFIRMADO,
    ORIGEN_GPS_CONFLICTO,
    ORIGEN_GPS_ESTADIA_SIN_PLANTA,
    ORIGEN_GPS_NO_DETERMINADO,
)
from atlas_core.telemetria.enriquecimiento import (
    CAMPOS_TELEMETRIA_DOCUMENTO,
    enriquecer_documento_con_telemetria,
)


logger = logging.getLogger(__name__)

# Mismo criterio que `mobile`, `acciones_operacionales`, `consultas_atlas` y
# `resumen_procesamiento_desktop`: el dataset operacional conserva evidencia
# por fila (p. ej. `resultado_atlas_ia_json`) que puede superar el límite por
# defecto de ``csv`` (131072 caracteres); ese límite no es una regla de
# Atlas. Vale para todos los lectores de este módulo (`_validar_csv_existente`
# y los que releen el dataset durante `procesar_carpeta`). Se baja sólo si la
# plataforma no admite ``sys.maxsize`` (Windows: C long de 32 bits).
def _configurar_limite_campo_csv() -> int:
    limite = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limite)
            return limite
        except OverflowError:
            limite //= 10


LIMITE_CAMPO_CSV = _configurar_limite_campo_csv()

# Contexto efímero del lote: permite que `procesar_carpeta` entregue la
# ubicación de evidencia a su implementación real sin cambiar el contrato de
# llamadas de `procesar_archivo` que consumidores y adaptadores ya observan.
_CONTEXTO_TRAZA_OCR: ContextVar[tuple[Path, str] | None] = ContextVar(
    "contexto_traza_ocr", default=None
)


EXTENSIONES_PERMITIDAS = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".pdf"}
)
RUTA_CATALOGO_CHOFERES = Path("catalogos/choferes.json")

# Bloque E2E R1.1: código ISO 3166-1 alfa-2 del país de operación actual de
# Atlas (documentos AZA, todos chilenos) -- usado como filtro estructurado
# de geocodificación (`OpenRouteService(pais=...)`, `boundary.country` en
# Pelias) SOLO cuando `procesar_archivo`/`procesar_carpeta` construyen el
# proveedor de rutas por defecto. Parámetro explícito y sustituible, no un
# hardcode enterrado en el geocodificador: cualquier llamador puede pasar
# `pais_operacion` distinto, o inyectar su propio `proveedor_rutas` y no
# usar este valor en absoluto (ver límites multiempresa, Bloque N).
PAIS_OPERACION_PREDETERMINADO = "CL"

# Bloque P0 ESTADO_OPERACIONAL -- criterio único (mismo ya usado por
# `_fila_requiere_atencion_operacional`, Bloque R7) para decidir si una
# ruta sigue pendiente de resolución: cualquier `estado_ruta` que no sea
# ni "sin dato" (ruta no aplicable/no intentada) ni el único estado de
# éxito (`RUTA_CALCULADA`) bloquea. Antes, `estado_operacional` se
# calculaba en 3 sitios distintos comparando contra una lista fija de
# sólo 3 valores conocidos (`REQUIERE_REVISION`/`ORIGEN_NO_DETERMINADO`/
# `DESTINO_NO_VALIDO`) -- cualquier otro estado real de fallo devuelto
# por el proveedor de rutas (`SIN_CREDENCIAL`, `SIN_CONEXION`,
# `DIRECCION_NO_ENCONTRADA`, `RESULTADO_AMBIGUO`, `PROVEEDOR_NO_
# DISPONIBLE`, `LIMITE_CUOTA`, `RESPUESTA_INVALIDA`, `SIN_ACCESO_VIAL` --
# ver `atlas_core.rutas.modelos.EstadoRuta`) se colaba sin marcarse,
# dejando `estado_operacional == "OK"` en un viaje sin ruta real
# calculada. P0: nunca enumerar fallos conocidos, sólo reconocer el
# único éxito.
def _ruta_pendiente_de_resolucion(estado_ruta: object) -> bool:
    valor = str(estado_ruta or "").strip()
    return valor not in ("", EstadoRuta.RUTA_CALCULADA.value)

# Guarda de plausibilidad temporal: cuando el llamador no entrega
# fecha_desde/fecha_hasta explícitos, igual se descartan años que ningún
# documento real de Atlas podría tener (OCR corrompido, p. ej. "7025").
# Centralizado aquí para no hardcodear el rango dentro de los regex de
# extraer_fecha ni duplicarlo entre la pasada estricta y la tolerante.
ANIO_MINIMO_PLAUSIBLE = 2015
ANIO_MAXIMO_PLAUSIBLE = 2035
FECHA_MINIMA_PLAUSIBLE = date(ANIO_MINIMO_PLAUSIBLE, 1, 1)
FECHA_MAXIMA_PLAUSIBLE = date(ANIO_MAXIMO_PLAUSIBLE, 12, 31)

# Umbral de confianza para el consenso de fecha por OCR focal (F2.2): un
# candidato con >=2 variantes coincidentes solo se acepta si TODAS esas
# variantes tienen confianza >= este umbral; si no, se prefiere abstenerse
# ("No encontrado") antes que aceptar un consenso débil. Validado sobre una
# muestra real limitada (7 casos con caja geométrica de la muestra histórica
# de 30 guías) — separa con margen los votos correctos observados (~0.90-0.98
# de confianza) de los votos incorrectos observados (~0.47-0.82), pero NO
# demuestra suficiencia general del motor OCR; requiere seguimiento con más
# muestra antes de tratarse como calibración definitiva.
CONFIANZA_MINIMA_FECHA_FOCAL = 0.70

# Bloque O1 -- rango operativo plausible de peso de carga (kg), a
# propósito generoso ("sin usar límites demasiado estrechos"): cubre
# holgadamente toda carga real observada en la muestra de validación
# (994-27.983 kg) sin acercarse al límite legal de un camión en Chile
# (~45.000 kg combinado tracto+rampla+carga). Un valor fuera de este
# rango se trata como no confiable (posible error de OCR) antes que
# propagarlo -- abstención preferible a un dato erróneo.
PESO_KG_MINIMO_PLAUSIBLE = 1
PESO_KG_MAXIMO_PLAUSIBLE = 60000


def _normalizar_peso_kg(peso_crudo: str | None) -> str:
    """Convierte el peso crudo ya extraído (formato chileno, p. ej.
    "7.756,00") a un valor numérico limpio en kg ("7756"). Nunca inventa:
    sin valor, no numérico o fuera del rango operativo plausible ->
    "No encontrado".

    Tolera que el OCR confunda "." y "," entre sí como separador de
    miles (caso real confirmado: "6,971,00" en vez de "6.971,00") -- se
    parte el valor por cualquiera de los dos separadores y, si el último
    grupo son puros ceros de 2-3 dígitos (los decimales, siempre
    observados en cero -- kilogramos enteros), se descarta; el resto se
    concatena como la parte entera, sin importar qué carácter separaba
    cada grupo."""
    texto = str(peso_crudo or "").strip()
    if not texto or texto == "No encontrado":
        return "No encontrado"
    grupos = [grupo for grupo in re.split(r"[.,]", texto) if grupo]
    if not grupos or not all(grupo.isdigit() for grupo in grupos):
        return "No encontrado"
    if len(grupos) >= 2 and len(grupos[-1]) in (2, 3) and set(grupos[-1]) <= {"0"}:
        grupos = grupos[:-1]
    parte_entera = "".join(grupos)
    if not parte_entera.isdigit():
        return "No encontrado"
    valor = int(parte_entera)
    if not (PESO_KG_MINIMO_PLAUSIBLE <= valor <= PESO_KG_MAXIMO_PLAUSIBLE):
        return "No encontrado"
    return str(valor)


def _calcular_permanencia_minutos(hora_entrada: str | None, hora_salida: str | None) -> str:
    """`permanencia_minutos = hora_salida_aza - hora_entrada_aza`, en
    minutos, solo si ambas horas son válidas. Bloque O1, Fase E: nunca
    asume automáticamente un cruce de medianoche (+24h) sin evidencia de
    fecha que lo respalde -- a nivel de documento no hay evidencia de
    fechas de entrada/salida distintas disponible, así que una salida
    anterior a la entrada se marca "No determinada" (motivo trazable) en
    vez de inventar una permanencia negativa o forzar +24h."""
    if hora_entrada in (None, "", "No encontrado") or hora_salida in (None, "", "No encontrado"):
        return "No encontrado"
    try:
        hora_e, minuto_e = (int(x) for x in str(hora_entrada).split(":"))
        hora_s, minuto_s = (int(x) for x in str(hora_salida).split(":"))
    except (ValueError, AttributeError):
        return "No encontrado"
    minutos_entrada = hora_e * 60 + minuto_e
    minutos_salida = hora_s * 60 + minuto_s
    if minutos_salida < minutos_entrada:
        return "No determinada"
    return str(minutos_salida - minutos_entrada)


def _parsear_fecha_dd_mm_yyyy(texto: str | None) -> date | None:
    """Bloque TELEMETRÍA T2 -- `fecha_actual` ya viene en este formato
    (DD-MM-YYYY) desde `extraer_fecha`; se parsea solo para consultar
    telemetría por fecha, nunca para reinterpretar el dato documental."""
    coincidencia = re.fullmatch(r"(\d{2})-(\d{2})-(\d{4})", str(texto or "").strip())
    if not coincidencia:
        return None
    dia, mes, anio = (int(x) for x in coincidencia.groups())
    try:
        return date(anio, mes, dia)
    except ValueError:
        return None


def _combinar_fecha_hora(fecha: date, hora_texto: str | None):
    """Bloque TELEMETRÍA T2 -- combina la fecha documental con una hora
    "HH:MM" ya normalizada (`extraer_datos`); `None` si la hora está
    ausente/es inválida -- nunca inventa una hora."""
    from datetime import datetime

    texto = str(hora_texto or "").strip()
    coincidencia = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", texto)
    if not coincidencia:
        return None
    hora, minuto = (int(x) for x in coincidencia.groups())
    return datetime(fecha.year, fecha.month, fecha.day, hora, minuto)


COLUMNAS = [
    "archivo",
    "estado_procesamiento",
    "error",
    "numero_guia",
    "numero_transporte",
    "fecha",
    "chofer",
    "rut_chofer",
    "cliente",
    "obra_destino",
    "patente_tracto",
    "patente_rampla",
    "descripcion_material",
    "tipo_carga",
    "indicador_revision",
    # Bloque O1: peso y horarios operacionales de planta. Agregadas al
    # final -- backward-compatible, un lector de CSV por nombre de
    # columna (csv.DictReader, como usa todo el pipeline) no se ve
    # afectado por columnas nuevas al final del encabezado.
    "peso_kg",
    "hora_entrada_aza",
    "hora_salida_aza",
    "permanencia_minutos",
    # Bloque ESTADOS S2: calidad del dato (motivos EXPLÍCITOS de por qué
    # requiere revisión, si acaso) separada de trazabilidad del método
    # (cómo se obtuvo el valor final) -- ver `MotivoRevisionDocumento` /
    # `MetodoObtencionDocumento`. Agregadas al final -- backward-compatible,
    # `indicador_revision` conserva su semántica REVISAR/OK de siempre.
    "motivos_revision_documento",
    "metodos_recuperacion_documento",
    "estado_documental",
    "estado_operacional",
    "metricas_procesamiento_json",
    "resultado_atlas_ia_json",
    "evidencia_documentos_relacionados",
    # Calidad de captura, separada de motivos documentales y de decisiones
    # humanas. No bloquea ni cambia el dato recuperado.
    "senal_calidad_captura",
    # Bloque E2E R1: enriquecimiento logístico por documento (planta origen
    # documental + DESPACHAR A + geocodificación + ORS driving-hgv).
    # Agregadas al final -- backward-compatible; sin catálogo de plantas ni
    # proveedor de rutas conectado, quedan vacías y el CSV es idéntico al
    # de antes de este bloque. `despachar_a_crudo` es la única de este
    # grupo que no depende de red: es lectura local del propio OCR, igual
    # que `obra_destino`.
    *CAMPOS_ENTREGA_DOCUMENTO,
    # Bloque TELEMETRÍA T2: enriquecimiento GPS opcional, resumen (sin
    # breadcrumbs -- viven en la caché de telemetría, no en este CSV).
    # Agregadas al final -- backward-compatible; sin
    # `servicio_telemetria` conectado, quedan vacías y el CSV es idéntico
    # al de antes de este bloque.
    *CAMPOS_TELEMETRIA_DOCUMENTO,
    # Bloque RUT CLIENTE V1: el RUT del cliente/destinatario YA se
    # extraía, validaba y usaba internamente para corroboración (ver
    # `datos["RUT del cliente"]`, `_extraer_rut_cliente_geometrico`,
    # `MotivoRevisionDocumento.RUT_CLIENTE_INVALIDO`), pero nunca se
    # exponía como su propia columna estructurada -- se perdía antes de
    # persistir (caso real guía 472593/PRODALAM SA). Mismo criterio que
    # `rut_chofer`: el valor final (RUT canónico validado, o "No
    # encontrado"); estado de validación/corroboración y método de
    # recuperación ya viajan en `motivos_revision_documento`/
    # `metodos_recuperacion_documento` -- no se duplica esa
    # información en una columna aparte. Agregada al final --
    # backward-compatible, un dataset existente sin esta columna sigue
    # leyéndose igual (csv.DictReader por nombre de columna).
    "rut_cliente",
    # Bloque P0 CÓDIGO CLIENTE/DESTINATARIO: dos identidades documentales
    # DISTINTAS, nunca fusionadas -- `codigo_cliente` (cuenta interna del
    # comprador, ancla "Código Cliente") es evidencia complementaria para
    # CLIENTE_COMPRADOR; `cod_destinatario` (ficha operacional AZA/SAP,
    # ancla "COD DESTINATARIO") es 1:N respecto del comprador y NUNCA
    # equivale a cliente, receptor jurídico ni dirección física -- se
    # persiste tal cual para servir de evidencia complementaria de OBRA
    # DESTINO, nunca de DESPACHAR_A. Agregadas al final -- backward-
    # compatible, ver `_COLUMNAS_SIN_CODIGO_CLIENTE_DESTINATARIO` en
    # revalidacion_documental.py.
    "codigo_cliente",
    "cod_destinatario",
    # Bloque P0 CASO B ("ingresadas hoy") -- timestamp REAL de ingesta a
    # Atlas (UTC ISO-8601), estampado UNA vez, por documento, en el
    # momento exacto en que `procesar_archivo` lo procesa -- nunca la
    # fecha documental (`fecha`, arriba), nunca recalculado por ningún
    # `revalidar_*_sin_ocr` (ninguno lo conoce; una reescritura completa
    # de fila simplemente preserva lo que ya traía el dict). Agregada al
    # final -- backward-compatible, ver `COLUMNAS_PRE_INGESTA`.
    "fecha_ingesta_utc",
]

_COLUMNAS_INGESTA_NUEVAS = {"fecha_ingesta_utc"}
COLUMNAS_PRE_INGESTA = [columna for columna in COLUMNAS if columna not in _COLUMNAS_INGESTA_NUEVAS]

_COLUMNAS_R4_NUEVAS = {
    "estado_documental", "estado_operacional", "metricas_procesamiento_json",
    "resultado_atlas_ia_json", "evidencia_documentos_relacionados",
}
COLUMNAS_PRE_R4 = [columna for columna in COLUMNAS if columna not in _COLUMNAS_R4_NUEVAS]

# Bloque G1-C: identidad territorial del destino por código opaco
# (codigo_pais/codigo_unidad/codigo_contexto -- ver
# atlas_core.geografia.ContextoGeocodificacion) agregada a
# CAMPOS_ENTREGA_DOCUMENTO. El dataset real de producción (nunca migrado
# masivamente por este bloque, ver `atlas_core.revalidacion_documental.
# _COLUMNAS_SIN_RUT_CLIENTE` para el mismo patrón con la migración
# anterior) sigue sin estas 3 columnas hasta que un escritor real las
# agregue de forma perezosa -- toda validación de esquema contra
# `COLUMNAS` debe aceptar también esta variante, igual que ya acepta
# `COLUMNAS_PRE_R4`.
_COLUMNAS_G1C_NUEVAS = {"codigo_pais", "codigo_unidad", "codigo_contexto"}
COLUMNAS_PRE_G1C = [columna for columna in COLUMNAS if columna not in _COLUMNAS_G1C_NUEVAS]

# Compatibilidad con datasets creados antes de registrar calidad de encuadre.
COLUMNAS_PRE_CAPTURA = [columna for columna in COLUMNAS if columna != "senal_calidad_captura"]

Procesador = Callable[[Path], Mapping[str, object]]


def descubrir_archivos(carpeta: str | Path) -> list[Path]:
    """Devuelve archivos procesables de la carpeta y sus subcarpetas."""
    raiz = Path(carpeta)
    if not raiz.exists():
        raise FileNotFoundError(f"La carpeta no existe: {raiz}")
    if not raiz.is_dir():
        raise NotADirectoryError(f"La ruta no es una carpeta: {raiz}")

    return sorted(
        (
            ruta
            for ruta in raiz.rglob("*")
            if ruta.is_file() and ruta.suffix.lower() in EXTENSIONES_PERMITIDAS
        ),
        key=lambda ruta: ruta.relative_to(raiz).as_posix().casefold(),
    )


def _directorio_artefactos_pdf_para_salida(ruta_csv: Path) -> Path:
    """Evidencia PDF fuera del snapshot ``actual`` cuando es operación real."""
    return directorio_evidencia_pdf_para_dataset(ruta_csv)


class ErrorEntradaDocumento(ValueError):
    """Entrada que no puede llegar al pipeline (PDF cifrado/corrupto/vacío,
    `.pdf` que no es PDF, página no renderizable). Se registra como fila
    ERROR con su identificador -- nunca desaparece del lote en silencio."""


from atlas_core.medicion_etapas import en_etapa as _en_etapa  # P0 14/12: sólo mide (sin efecto fuera de medir())
@_en_etapa('imagen.preparacion')
def _preparar_entradas_ocr(
    *, raiz: Path, archivos: list[Path], ruta_csv: Path,
    paginas_pdf: dict[str, PaginaPdfRasterizada] | None = None,
    errores_entrada: dict[str, str] | None = None,
) -> list[tuple[Path, str]]:
    """Expande PDFs a páginas PNG sin cambiar el camino de las imágenes.

    El identificador que se persiste en ``archivo`` mantiene el PDF y su
    página (`original.pdf::pagina=0001`); el manifiesto determinista enlaza
    ese identificador con el PNG, ambos hashes y el original preservado.

    PDF se reconoce por FIRMA (un PDF real con extensión `.jpg` también se
    expande), y un `.pdf` cuyo contenido no es PDF se rechaza. Imágenes: el
    camino no cambia. `paginas_pdf` (identificador -> página) y
    `errores_entrada` (identificador -> motivo) los completa esta función
    para que `procesar_carpeta` sepa qué páginas traen texto embebido y qué
    entradas deben quedar como fila ERROR.
    """
    entradas: list[tuple[Path, str]] = []
    destino_pdf = _directorio_artefactos_pdf_para_salida(ruta_csv)
    for ruta in archivos:
        referencia = ruta.relative_to(raiz).as_posix()
        if ruta.suffix.lower() != ".pdf" and detectar_mime_documento(ruta) != MIME_PDF:
            entradas.append((ruta, referencia))
            continue
        resultado = rasterizar_pdf(
            ruta, destino_pdf, referencia_original=referencia,
        )
        for pagina in resultado.paginas:
            identificador = identificador_pagina_pdf(referencia, pagina.pagina)
            entradas.append((pagina.ruta_imagen, identificador))
            if paginas_pdf is not None:
                paginas_pdf[identificador] = pagina
        for error in resultado.errores:
            logger.warning(
                "PDF %s, página %s: %s: %s (manifiesto %s)",
                referencia, error.pagina, error.tipo, error.mensaje,
                resultado.ruta_manifiesto,
            )
            identificador = (
                referencia if error.pagina is None
                else identificador_pagina_pdf(referencia, error.pagina)
            )
            if errores_entrada is not None:
                errores_entrada[identificador] = f"{error.tipo}: {error.mensaje}"
                entradas.append((ruta, identificador))
    return entradas


def _normalizar(texto: object) -> str:
    valor = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in valor if unicodedata.category(c) != "Mn").upper()


# Confusiones de OCR ya confirmadas contra guías reales para la palabra
# HORMIGON: {H,B} y {M,H} (guía 464265, "BORHIGON"), {R,M} (guía 464264,
# "HOMMIGON"). Igual que `_CONFUSIONES_OCR_ETIQUETA_VEHICULAR` en
# extractor.py, es una tabla pequeña y acotada -- nunca distancia de edición
# abierta -- y sólo decide si una línea se CONSERVA como evidencia de
# material; nunca reescribe el texto OCR que termina en descripcion_material.
_CONFUSIONES_OCR_MATERIAL = tuple(map(frozenset, ({"H", "B"}, {"M", "H"}, {"R", "M"})))


def _coincide_con_tolerancia_ocr(token: str, termino: str) -> bool:
    if len(token) != len(termino):
        return False
    diferencias = [(a, b) for a, b in zip(token, termino) if a != b]
    if not diferencias or len(diferencias) > 2:
        return False
    return all(frozenset(par) in _CONFUSIONES_OCR_MATERIAL for par in diferencias)


def _es_fragmento_estampado_no_material(linea_normalizada: str) -> bool:
    """Bloque R2.2 Clase C -- una línea OCR puede mencionar un término de
    material (p. ej. "BARRAS") sólo porque un sello/anotación operacional
    de OTRA sección del documento (código de bahía/sección + fecha
    compacta + hora) quedó en la misma línea que la descripción real --
    nunca porque describa un material en sí. Señal ESTRUCTURAL (forma,
    nunca un valor literal): un código corto tipo letra+dígito(s), una
    fecha compacta D.DD y una hora compacta HH(AM|PM) apareciendo juntos
    en la misma línea es la firma de esta contaminación (casos reales:
    "C6 10.08 12PM/BARRAS CYD", "C4 10.08 8AM/BARRAS CYD") -- nunca se
    compara contra "C4"/"C6"/fechas/horas específicas, sólo contra la
    forma. Una línea real de material nunca trae esta combinación."""
    tiene_codigo_corto = re.search(r"\b[A-Z]\d{1,2}\b", linea_normalizada)
    tiene_fecha_compacta = re.search(r"\b\d{1,2}\.\d{2}\b", linea_normalizada)
    tiene_hora_compacta = re.search(r"\b\d{1,2}(?:AM|PM)\b", linea_normalizada)
    return bool(tiene_codigo_corto and tiene_fecha_compacta and tiene_hora_compacta)


_TERMINOS_MATERIAL = (
    r"HORMIGON|BARRAS?|ROLLOS?|ALAMBRON|BOBINAS?|"
    r"ANGULOS?|REDONDOS?|CUADRADOS?|PLANAS?|PERFILES?|VIGAS?|MALLAS?|"
    # Productos reales despachados en guías AZA (460486, 477043/477355/
    # 477449, 480715) que quedaban como MATERIAL_AUSENTE con OCR limpio.
    r"SAFEROCK|CHATARRAS?|HEXAGONOS?"
)

# Familias de producto cuya palabra es larga y estable: las únicas a las
# que se les reconoce una lectura OCR deformada. Una palabra corta
# (BARRA, VIGA...) deformada se confunde con texto cualquiera.
_FAMILIAS_TOLERANTES_OCR = ("HORMIGON", "HEXAGONO")
# Dígitos que el OCR entrega en lugar de la letra de forma parecida
# (casos reales: "HORMIG0N", "HOMMI0ON", "HORM190H").
_DIGITO_COMO_LETRA = str.maketrans({"0": "O", "1": "I", "5": "S", "6": "G", "8": "B", "9": "G"})
# Una deformación mayor que la tabla de confusiones sólo se reconoce como
# la familia si la MISMA línea trae contexto de producto siderúrgico:
# coladas, calidad A630/A420/A270 (aun deformada: R630, 4630, A6j0) o
# norma SAE. Sin ese contexto, una palabra parecida no es evidencia.
_PATRON_CONTEXTO_SIDERURGICO = re.compile(
    r"COLAD|\b[A4R1]\s?6[3J]0|\bA\s?[2-6]\d0\b|\bSAE\s?\d{3,4}\b"
)
_MAX_DIFERENCIAS_FAMILIA_DEGRADADA = 3
# Familia reconocida pero diámetro/largo/calidad no legibles: se registra
# SÓLO la familia, nunca atributos reconstruidos. El texto OCR original
# sigue en la traza OCR del documento.
_SUFIJO_DETALLE_ILEGIBLE = "(DETALLE ILEGIBLE EN OCR)"

# Bloque PROPAGACIÓN MATERIAL M1 -- caso real 472640: cuando el documento
# no trae saltos de línea limpios entre filas de la tabla DESCRIPCIÓN
# (imagen inclinada/de baja calidad), el OCR devuelve VARIOS ítems reales
# de material fusionados en una sola línea de texto (p. ej. "B HORMIGON
# 32MM ... Coladas: ... B HORMIGON 22MM ... Coladas: ..."). El bucle de
# abajo split-ea por SALTO DE LÍNEA solamente, así que ese bloque
# fusionado se trataba como un ÚNICO ítem -- su longitud total (ambos
# ítems reales juntos) disparaba el umbral de contaminación de
# `evaluar_credibilidad_material` (`LONGITUD_EXCESIVA`) aunque cada ítem
# individual fuera perfectamente razonable, y Desktop terminaba mostrando
# "NO DETERMINADO" para un material que SÍ se había leído.
#
# El límite entre ítems NO puede detectarse por "aparece otro término de
# material" -- un ítem real legítimo puede mencionar dos términos juntos
# (p. ej. "ROLLOS ALAMBRON 6MM", un solo producto) y partirlo ahí
# fragmentaría un ítem real. "COLADAS" (las coladas/lotes de fabricación
# de acero) SÍ es un marcador de cierre de ítem confiable en este tipo de
# guía -- aparece UNA vez por cada fila real de la tabla, nunca dentro de
# la descripción del producto mismo -- así que el fin de cada bloque
# "Coladas: <números>" es el límite real entre un ítem y el siguiente.
# Mismo criterio que ya protege la unión con "|" (`evaluar_credibilidad_
# material`: "la longitud se evalúa por ítem, nunca sobre el texto ya
# unido completo"), sólo que aplicado también DENTRO de una línea OCR
# fusionada, no sólo entre líneas ya separadas.
_PATRON_FIN_ITEM_MATERIAL = re.compile(r"COLADAS?\s*:?\s*[\d,\s]*\d", re.IGNORECASE)
_PATRON_TERMINOS_MATERIAL = re.compile(rf"\b(?:{_TERMINOS_MATERIAL})\b")


def _tiene_evidencia_material(texto: str) -> bool:
    """Mismo criterio de evidencia que ya usa `extraer_descripcion_material`
    para aceptar una LÍNEA completa (término reconocido, o tolerancia OCR
    sobre "HORMIGON") -- reutilizado aquí para decidir si un fragmento
    suelto (el remanente tras el último "Coladas:", ver
    `_dividir_items_material_fusionados`) es en verdad un ítem de
    material o sólo texto ajeno (pie de página, observación, comentario)."""
    normalizado = _normalizar(texto)
    return bool(_PATRON_TERMINOS_MATERIAL.search(normalizado)) or any(
        _coincide_con_tolerancia_ocr(token, "HORMIGON")
        for token in re.findall(r"[A-Z]+", normalizado)
    ) or bool(_tokens_familia_con_digitos(normalizado))


def _tokens_familia_con_digitos(normalizado: str) -> dict[str, str]:
    """Tokens que son EXACTAMENTE una familia tolerante salvo dígitos de
    forma parecida ("HORMIG0N" -> "HORMIGON"). Es una lectura fiel de la
    palabra: sólo cambia el dígito por su letra, nada más."""
    encontrados: dict[str, str] = {}
    for token in re.findall(r"[A-Z0-9]+", normalizado):
        if not re.search(r"\d", token) or not re.search(r"[A-Z]", token):
            continue
        letras = token.translate(_DIGITO_COMO_LETRA)
        if letras in _FAMILIAS_TOLERANTES_OCR:
            encontrados[token] = letras
    return encontrados


def _familia_degradada(normalizado: str) -> str:
    """Familia de producto reconocible en una línea OCR muy deformada
    ("HORKIGOK ZzMM 7X: R630", "HEKAGONO 1 1/R** ... SAE 1045"): misma
    longitud que la palabra, a lo sumo `_MAX_DIFERENCIAS_FAMILIA_DEGRADADA`
    posiciones distintas (tras leer dígitos como letras) y contexto
    siderúrgico en la misma línea. Devuelve "" si no hay certeza."""
    if not _PATRON_CONTEXTO_SIDERURGICO.search(normalizado):
        return ""
    for token in re.findall(r"[A-Z0-9]+", normalizado):
        letras = token.translate(_DIGITO_COMO_LETRA)
        for familia in _FAMILIAS_TOLERANTES_OCR:
            if len(letras) == len(familia) and sum(a != b for a, b in zip(letras, familia)) <= _MAX_DIFERENCIAS_FAMILIA_DEGRADADA:
                return familia
    return ""


def _dividir_items_material_fusionados(limpia: str) -> list[str]:
    """Si `limpia` contiene 2+ cierres "Coladas: ..." (ver
    `_PATRON_FIN_ITEM_MATERIAL`), la parte justo después de cada uno --
    cualquier texto ANTES del primer ítem (p. ej. la etiqueta de columna
    "DESCRIPCION" que el OCR fusionó junto con la primera fila) queda
    dentro del primer segmento, nunca se descarta ni se trata como ítem
    aparte. Con 0 o 1 cierre reconocible (el caso normal: una línea OCR
    ya es un único ítem, con o sin su propio "Coladas"), devuelve la
    línea intacta, sin dividir -- nunca fragmenta un ítem real que
    mencione dos términos de material sin ningún "Coladas" de por medio.

    El REMANENTE después del ÚLTIMO "Coladas:" es distinto de los demás
    segmentos: a diferencia de éstos (siempre cerrados por su propio
    "Coladas:", ya validados como línea completa por el llamador antes de
    llegar aquí), el remanente nunca tiene ese cierre -- puede ser una
    fila de material real cuyo propio "Coladas:" el OCR simplemente no
    alcanzó a leer, pero TAMBIÉN puede ser pie de página/observación/
    comentario que el OCR fusionó en la misma línea (caso real: "...
    Coladas: 2 OBSERVACIONES GENERALES" -- "OBSERVACIONES GENERALES" NO
    es material). Sólo se conserva como ítem si trae su PROPIA evidencia
    explícita de material (`_tiene_evidencia_material`, mismo criterio
    que ya exige cualquier línea de material) -- sin ella, se descarta
    por completo (nunca se adjunta al segmento anterior, nunca se inventa
    evidencia que no está)."""
    fines = [m.end() for m in _PATRON_FIN_ITEM_MATERIAL.finditer(limpia)]
    if len(fines) < 2:
        return [limpia]
    segmentos = []
    inicio = 0
    for fin in fines:
        segmentos.append(limpia[inicio:fin].strip())
        inicio = fin
    resto = limpia[inicio:].strip()
    if resto and _tiene_evidencia_material(resto):
        segmentos.append(resto)
    return [s for s in segmentos if s]


# Etiquetas que cierran la tabla de productos AZA (mismo pie que usa el
# recorte focal, `revalidacion_documental._PIES_TABLA_MATERIAL`, más VALOR
# TOTAL). Caso real 483843: la glosa libre "C2 ROLLOS RICARDO 995468705",
# impresa junto a VALOR TOTAL, se publicaba como un segundo material.
_CIERRES_TABLA_MATERIAL = ("TIPODEDOCUMENTO", "VALORTOTAL", "PESOKG", "DESPACHARA")


def _fin_tabla_material(lineas: list[str]) -> int:
    """Índice del primer pie leído DESPUÉS del encabezado DESCRIPCION. Sin
    encabezado, o con el orden de lectura invertido (foto girada: el pie
    antes que la tabla, casos 480603/480604), no se recorta nada."""
    etiquetas = [re.sub(r"[^A-Z]", "", _normalizar(linea)) for linea in lineas]
    encabezado = next((i for i, e in enumerate(etiquetas) if e == "DESCRIPCION"), None)
    if encabezado is None:
        return len(lineas)
    return next(
        (i for i in range(encabezado + 1, len(lineas)) if etiquetas[i].startswith(_CIERRES_TABLA_MATERIAL)),
        len(lineas),
    )


def _depurar_items_linea_contaminada(items: list[str]) -> list[str]:
    """Ítems de una línea que el evaluador ya declaró contaminada.

    Casos 482107/482166 (párrafo EasyOCR con membrete, transportista y
    producto) y 473444: si lo depurado seguía sin pasar se conservaba la
    línea completa. Ahora cada ítem creíble se conserva tal cual (varias
    partidas fusionadas sólo son largas, caso 473391); al que sigue
    contaminado se le quita lo anterior a su primer marcador de producto,
    nunca lo posterior, y si aun así no pasa se descarta. Sin ítem que
    pase, la línea se abstiene: la lectura original queda en la traza OCR.
    Los índices de la normalización sólo sirven para cortar si la
    normalización no cambió la longitud."""
    depurados = []
    for item in items:
        if evaluar_credibilidad_material(item).nivel == NivelCredibilidad.INVALIDO:
            normalizado = _normalizar(item)
            marcador = _PATRON_TERMINOS_MATERIAL.search(normalizado)
            if marcador is None or len(normalizado) != len(item):
                continue
            # La designación de barra de una letra ("B HORMIGON", leída
            # también D/3) es parte del ítem, no del membrete.
            prefijo_barra = re.search(r"(?<!\S)[BD3]\s+$", normalizado[:marcador.start()])
            item = item[prefijo_barra.start() if prefijo_barra else marcador.start():]
            item = re.sub(r"^[D3]\s*(?=HORMIGON\b)", "B ", item, flags=re.IGNORECASE)
            if (
                not _tiene_evidencia_material(item)
                or evaluar_credibilidad_material(item).nivel == NivelCredibilidad.INVALIDO
            ):
                continue
        depurados.append(item)
    return depurados


# Caso real 484553 (envío Mobile leído como "8484553"): RapidOCR parte la
# H de HORMIGON en dos trazos verticales ("B1IORMIGON 8MM12MA630-4201(N)").
# Las tolerancias de arriba conservan la longitud de la palabra, así que
# nunca la reconocían y el material legible quedaba MATERIAL_AUSENTE. Sólo
# se reconstruye la H si tras los dos trazos sigue EXACTAMENTE "ORMIGON"
# (sin otra letra delante salvo la designación de barra B/D/3) y la misma
# línea trae el diámetro inmediatamente después ("8MM", "8 MM"): sin ese
# contexto de producto no se toca nada. El resto de la línea queda tal
# como lo leyó el OCR.
_PATRON_H_FRAGMENTADA_HORMIGON = re.compile(
    r"(?<![A-Z0-9])([BD3]?)\s*[1Il|]{2}(?=ORMIGON\s*\d{1,2}\s*MM(?![A-Z]))ORMIGON",
    re.IGNORECASE,
)


def _reconstruir_h_fragmentada(linea: str) -> str:
    return _PATRON_H_FRAGMENTADA_HORMIGON.sub(
        lambda m: f"{m.group(1)}{' ' if m.group(1) else ''}HORMIGON", linea,
    )


def extraer_descripcion_material(textos: Iterable[str]) -> str:
    """Conserva líneas OCR con evidencia explícita de material, sólo hasta el
    pie de la tabla de productos (ver `_fin_tabla_material`)."""
    encontradas: list[str] = []
    lineas = [linea for bloque in textos for linea in str(bloque).splitlines()]
    for linea in lineas[:_fin_tabla_material(lineas)]:
        limpia = re.sub(r"\s+", " ", linea).strip()
        if not limpia:
            continue
        limpia = _reconstruir_h_fragmentada(limpia)
        # RapidOCR también omite el espacio tras la designación B
        # ("BHORMIGON ...") y entre la familia y el diámetro
        # ("HORMIGON16MM", casos 483106/483138/482816): sin límite de
        # palabra la partida leída se descartaba entera. Sólo se separan
        # esas dos formas; el resto de la línea queda como la leyó el OCR.
        # El largo también puede venir pegado al diámetro ("HORMIGON10MM6M",
        # casos 483897/483812): basta con que tras MM no siga otra letra.
        limpia = re.sub(r"^B(?=HORMIGON)", "B ", limpia, flags=re.IGNORECASE)
        # Casos reales 484834 ("3HORMIGON25MM9MA630-420HS(N)") y 484838
        # ("ALAMBRON6MMSAE1005（I)"): con la designación pegada delante no
        # hay límite de palabra antes de la familia, y el alambrón trae la
        # calidad SAE pegada al diámetro. Misma separación familia/diámetro
        # (también para ALAMBRON) y, sólo en alambrón, diámetro/SAE.
        limpia = re.sub(
            r"(?<![A-Z])(HORMIGON|ALAMBRON)(?=\d{1,2}\s*MM(?:(?![A-Z])|SAE\d))", r"\1 ", limpia, flags=re.IGNORECASE,
        )
        limpia = re.sub(r"(?<=\bALAMBRON )(\d{1,2}\s*MM)(?=SAE\d)", r"\1 ", limpia, flags=re.IGNORECASE)
        # Caso real 493386 (envío Mobile 11/12/2026): "ALAMBRON5,5MMAZA
        # 1006(N)". El alambrón trae diámetro decimal (5,5MM / 11,5MM) y la
        # marca AZA pegada tras MM, así que la regla anterior no separaba la
        # familia y la partida entera se descartaba (MATERIAL_AUSENTE). En
        # alambrón la familia seguida del diámetro es inequívoca: sólo se
        # inserta el espacio tras ALAMBRON; el resto queda como lo leyó el OCR
        # (misma forma "ALAMBRON 5,5MMAZA 1006(N)" ya publicada en 492900).
        limpia = re.sub(
            r"(?<![A-Z])ALAMBRON(?=\d{1,2}(?:[.,]\d{1,2})?\s*MM)", r"\g<0> ", limpia, flags=re.IGNORECASE,
        )
        normalizada = _normalizar(limpia)
        if _es_fragmento_estampado_no_material(normalizada):
            continue
        # RapidOCR puede pegar la designación de barra a una familia
        # inequívoca ("3HORMIGON ...", caso 482264). Aún no pasa
        # `_tiene_evidencia_material` porque no hay límite de palabra;
        # se admite sólo este patrón completo, antes de normalizarlo.
        evidencia_material = _tiene_evidencia_material(limpia) or bool(
            re.match(r"^[D3]\s*HORMIGON\b", normalizada)
        )
        if evidencia_material:
            # Un OCR de tabla puede fusionar una fila de material con el
            # membrete que la antecede (caso real 475256). Ver
            # `_depurar_items_linea_contaminada`: con la línea completa ya
            # contaminada según el mismo evaluador de publicación, nunca se
            # conserva entera.
            contaminada = evaluar_credibilidad_material(limpia).nivel == NivelCredibilidad.INVALIDO
            # La palabra de familia leída con dígitos se escribe con sus
            # letras; el resto de la línea queda tal como lo leyó el OCR.
            for token, familia in _tokens_familia_con_digitos(normalizada).items():
                limpia = re.sub(rf"\b{re.escape(token)}\b", familia, limpia, flags=re.IGNORECASE)
            # Confusiones OCR acotadas al contexto inequívoco de una línea
            # de acero: B/3/D al inicio y 8/B antes de MM.
            # RapidOCR puede pegar la designación de barra a la familia
            # ("3HORMIGON ...", caso 482264). Es la misma confusión
            # D/3 -> B ya cubierta abajo; el separador ausente no puede
            # hacer que se descarte una partida que sí fue leída.
            limpia = re.sub(r"^[D3]\s*(?=HORMIGON\b)", "B ", limpia, flags=re.IGNORECASE)
            limpia = re.sub(r"(?<=HORMIGON\s)B(?=MM\b)", "8", limpia, flags=re.IGNORECASE)
            # Misma confusión 8/B en la posición del largo de la barra, entre
            # el diámetro y la calidad (caso real 484834: "25MM BMA630-420HS"
            # impreso "25MM 8M A630-420HS"). Ese hueco sólo admite un número.
            limpia = re.sub(r"(?<=\dMM\s)B(?=M\s?A[\dO]{3})", "8", limpia, flags=re.IGNORECASE)
            items = _dividir_items_material_fusionados(limpia)
            if contaminada:
                items = _depurar_items_linea_contaminada(items)
            encontradas.extend(items)
            continue
        familia = _familia_degradada(normalizada)
        if familia:
            encontradas.append(f"{familia} {_SUFIJO_DETALLE_ILEGIBLE}")
    return " | ".join(dict.fromkeys(encontradas))


def extraer_peso_kg_etiquetado(textos: Iterable[str]) -> str:
    """Recupera PESO KG desde su etiqueta estructural, no desde números libres."""
    lineas = [re.sub(r"\s+", " ", str(t)).strip() for t in textos]
    for indice, linea in enumerate(lineas):
        if not re.search(r"\b(?:PESO|ESO)\s*KG\b", _normalizar(linea)):
            continue
        cola = re.split(r"(?:PESO|ESO)\s*KG\.?", _normalizar(linea), maxsplit=1)[-1]
        for segmento in (cola, *(_normalizar(l) for l in lineas[indice + 1: indice + 4])):
            for coincidencia in re.finditer(r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2,3})?|\d{3,5}", segmento):
                candidato = coincidencia.group(0)
                # Caso real 475603: un número sin separador de miles sólo es
                # el peso si abre el valor tras la etiqueta; detrás de otro
                # texto es la numeración de otro campo ("HELSINSKI 5810 LA
                # REINA", DESPACHAR A intercalado), una fecha o un teléfono.
                if not re.search(r"[.,]", candidato) and (
                    segmento[: coincidencia.start()].strip(" :")
                    or segmento[coincidencia.end(): coincidencia.end() + 1].isalpha()
                ):
                    continue
                normalizado = _normalizar_peso_kg(candidato)
                if normalizado != "No encontrado":
                    return normalizado
    return "No encontrado"


_PATRON_PESO_MILES = r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2,3})?"


def extraer_peso_kg_corroborado_tara_bruto(textos: Iterable[str]) -> str:
    """PESO KG impreso cerca de su etiqueta que coincide EXACTO con Peso
    Bruto - Tara del mismo documento (PESO KG es el neto, ver
    `extractor.buscar_peso`). Caso real 475603: Paddle leyó ":10.700,00"
    antes de la etiqueta y la ventana posterior sólo traía otros campos;
    Tara 8.890 y Bruto 19.590 lo corroboran. Sin esa igualdad aritmética,
    o con valores distintos que la cumplan, se abstiene."""
    lineas = [_normalizar(re.sub(r"\s+", " ", str(t)).strip()) for t in textos]
    tara = bruto = None
    for linea in lineas:
        coincidencia_tara = re.search(rf"\bTARA\s*:?\s*({_PATRON_PESO_MILES})", linea)
        coincidencia_bruto = re.search(rf"\bBRUTO\s*:?\s*({_PATRON_PESO_MILES})", linea)
        if coincidencia_tara and coincidencia_bruto:
            tara, bruto = coincidencia_tara.group(1), coincidencia_bruto.group(1)
            break
    if tara is None:
        return "No encontrado"
    tara_kg, bruto_kg = _normalizar_peso_kg(tara), _normalizar_peso_kg(bruto)
    if "No encontrado" in (tara_kg, bruto_kg) or int(bruto_kg) <= int(tara_kg):
        return "No encontrado"
    neto = _normalizar_peso_kg(str(int(bruto_kg) - int(tara_kg)))
    candidatos = set()
    for indice, linea in enumerate(lineas):
        if not re.search(r"\b(?:PESO|ESO)\s*KG\b", linea):
            continue
        for vecina in lineas[max(0, indice - 4): indice + 5]:
            if "TARA" in vecina or "BRUTO" in vecina:
                continue
            candidatos.update(_normalizar_peso_kg(valor) for valor in re.findall(_PATRON_PESO_MILES, vecina))
    return neto if neto in candidatos else "No encontrado"


def _clasificar_contexto_fecha(
    contexto: str,
    inicio_candidato: int,
    fin_candidato: int,
) -> tuple[int, str]:
    etiquetas = (
        (re.compile(patron_etiqueta_fecha("EMISION")), 0, "FECHA DE EMISION"),
        (re.compile(patron_etiqueta_fecha("SALIDA")), 1, "FECHA SALIDA"),
        (re.compile(patron_etiqueta_fecha("LLEGADA")), 2, "FECHA LLEGADA"),
        (re.compile(r"\bFECHA\b"), 2, "OTRA ETIQUETA DE FECHA"),
    )
    encontradas: list[tuple[int, int, int, str]] = []
    for patron, prioridad, tipo in etiquetas:
        for coincidencia in patron.finditer(contexto):
            if coincidencia.end() <= inicio_candidato:
                distancia = inicio_candidato - coincidencia.end()
                despues = 0
            elif coincidencia.start() >= fin_candidato:
                distancia = coincidencia.start() - fin_candidato
                despues = 1
            else:
                distancia = 0
                despues = 0
            encontradas.append((distancia, despues, prioridad, tipo))

    if encontradas:
        _, _, prioridad, tipo = min(encontradas)
        return prioridad, tipo
    return 3, "GLOBAL"


def _limites_temporales_efectivos(
    fecha_desde: date | None,
    fecha_hasta: date | None,
) -> tuple[date, date]:
    """Resuelve los límites reales a aplicar durante la extracción de fecha.

    Un límite explícito siempre prevalece. Cuando el llamador no entrega
    fecha_desde y/o fecha_hasta, se completa con la guarda de plausibilidad
    temporal por defecto en vez de dejar ese lado sin cota.
    """
    efectivo_desde = fecha_desde if fecha_desde is not None else FECHA_MINIMA_PLAUSIBLE
    efectivo_hasta = fecha_hasta if fecha_hasta is not None else FECHA_MAXIMA_PLAUSIBLE
    return efectivo_desde, efectivo_hasta


def _valor_fecha_a_date(valor: str) -> date | None:
    """Convierte un valor ya devuelto por extraer_fecha a un date comparable.

    Solo se usa para comparar variantes focales entre sí (p. ej. "01-07-2026"
    contra "01/07/2026"); no reimplementa ni reemplaza el reconocimiento de
    extraer_fecha, que ya validó el valor antes de devolverlo.
    """
    coincidencia = re.fullmatch(r"(\d{2})[-/](\d{2})[-/](\d{4})", valor)
    if coincidencia:
        dia, mes, anio = (int(parte) for parte in coincidencia.groups())
    else:
        coincidencia = re.fullmatch(r"(\d{4})[-/](\d{2})[-/](\d{2})", valor)
        if not coincidencia:
            return None
        anio, mes, dia = (int(parte) for parte in coincidencia.groups())
    try:
        return date(anio, mes, dia)
    except ValueError:
        return None


def _fecha_dmy_valida(
    valor: str,
    fecha_desde: date | None,
    fecha_hasta: date | None,
) -> bool:
    dia, mes, anio = (int(parte) for parte in re.split(r"[-/]", valor))
    try:
        fecha_candidata = date(anio, mes, dia)
    except ValueError:
        return False
    if fecha_desde is not None and fecha_candidata < fecha_desde:
        return False
    if fecha_hasta is not None and fecha_candidata > fecha_hasta:
        return False
    return True


def _normalizaciones_fecha_unicas(
    propuestas: list[dict[str, int | str]],
) -> list[dict[str, int | str]]:
    """Conserva solo transformaciones con una interpretacion por tramo OCR."""
    por_tramo: dict[tuple[int, int, str], list[dict[str, int | str]]] = {}
    for propuesta in propuestas:
        clave = (
            int(propuesta["posicion"]),
            int(propuesta["fin"]),
            str(propuesta["valor_original"]),
        )
        por_tramo.setdefault(clave, []).append(propuesta)

    unicas: list[dict[str, int | str]] = []
    for grupo in por_tramo.values():
        valores = {str(propuesta["valor_normalizado"]) for propuesta in grupo}
        if len(valores) == 1:
            unicas.append(grupo[0])
    return unicas


def extraer_fecha(
    textos: Iterable[str],
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
) -> str:
    """Extrae el mejor candidato que representa una fecha de calendario válida."""
    if (
        fecha_desde is not None
        and fecha_hasta is not None
        and fecha_desde > fecha_hasta
    ):
        raise ValueError("fecha_desde no puede ser posterior a fecha_hasta")

    fecha_desde_efectiva, fecha_hasta_efectiva = _limites_temporales_efectivos(
        fecha_desde, fecha_hasta
    )

    texto = "\n".join(str(valor) for valor in textos)
    texto_normalizado = _normalizar(texto)
    patron_fecha = re.compile(
        r"\b(?:"
        r"\d{2}(?P<separador_dmy>[-/])\d{2}(?P=separador_dmy)\d{4}"
        r"|"
        r"\d{4}(?P<separador_iso>[-/])\d{2}(?P=separador_iso)\d{2}"
        r")\b"
    )

    candidatos: list[dict[str, int | str]] = []
    for coincidencia in patron_fecha.finditer(texto):
        valor = coincidencia.group(0)
        partes = [int(parte) for parte in re.split(r"[-/]", valor)]
        if coincidencia.group("separador_iso") is not None:
            anio, mes, dia = partes
        else:
            dia, mes, anio = partes

        try:
            fecha_candidata = date(anio, mes, dia)
        except ValueError:
            continue
        if fecha_candidata < fecha_desde_efectiva or fecha_candidata > fecha_hasta_efectiva:
            continue

        inicio_contexto = max(0, coincidencia.start() - 120)
        fin_contexto = min(len(texto_normalizado), coincidencia.end() + 40)
        contexto = texto_normalizado[inicio_contexto:fin_contexto]
        prioridad, tipo_contexto = _clasificar_contexto_fecha(
            contexto,
            coincidencia.start() - inicio_contexto,
            coincidencia.end() - inicio_contexto,
        )

        candidatos.append(
            {
                "valor": valor,
                "valor_original": valor,
                "valor_normalizado": valor,
                "posicion": coincidencia.start(),
                "contexto": contexto,
                "tipo_contexto": tipo_contexto,
                "prioridad": prioridad,
                "regla_aplicada": "ESTRICTA",
                "normalizado": 0,
            }
        )

    patrones_tolerantes = (
        (
            re.compile(
                r"(?<!\d)(?P<dia>\d{2})(?P<sep>[-/])"
                r"(?P<mes>\d{2})(?P<anio>\d{4})(?!\d)"
            ),
            "INSERTAR_SEPARADOR_ANTES_ANIO",
            lambda m: (
                f'{m.group("dia")}{m.group("sep")}{m.group("mes")}'
                f'{m.group("sep")}{m.group("anio")}'
            ),
        ),
        (
            re.compile(
                r"(?<!\d)(?P<dia>\d{2})(?P<sep>[-/])"
                r"(?P<mes>\d{2}) (?P<anio>\d{4})(?!\d)"
            ),
            "SUSTITUIR_ESPACIO_POR_SEPARADOR",
            lambda m: (
                f'{m.group("dia")}{m.group("sep")}{m.group("mes")}'
                f'{m.group("sep")}{m.group("anio")}'
            ),
        ),
        (
            re.compile(
                r"(?<!\d)(?P<dia>\d{2})(?P<inesperado>[^\s/-])"
                r"(?P<mes>\d{2})(?P<sep>[-/])(?P<anio>\d{4})(?!\d)"
            ),
            "SUSTITUIR_CARACTER_POR_SEPARADOR",
            lambda m: (
                f'{m.group("dia")}{m.group("sep")}{m.group("mes")}'
                f'{m.group("sep")}{m.group("anio")}'
            ),
        ),
    )
    propuestas: list[dict[str, int | str]] = []
    for patron, regla, normalizar in patrones_tolerantes:
        for coincidencia in patron.finditer(texto):
            inicio_contexto = max(0, coincidencia.start() - 120)
            fin_contexto = min(len(texto_normalizado), coincidencia.end() + 40)
            contexto = texto_normalizado[inicio_contexto:fin_contexto]
            prioridad, tipo_contexto = _clasificar_contexto_fecha(
                contexto,
                coincidencia.start() - inicio_contexto,
                coincidencia.end() - inicio_contexto,
            )
            if prioridad == 3:
                continue
            propuestas.append(
                {
                    "valor": normalizar(coincidencia),
                    "valor_original": coincidencia.group(0),
                    "valor_normalizado": normalizar(coincidencia),
                    "posicion": coincidencia.start(),
                    "fin": coincidencia.end(),
                    "contexto": contexto,
                    "tipo_contexto": tipo_contexto,
                    "prioridad": prioridad,
                    "regla_aplicada": regla,
                    "normalizado": 1,
                }
            )

    for propuesta in _normalizaciones_fecha_unicas(propuestas):
        valor = str(propuesta["valor_normalizado"])
        if _fecha_dmy_valida(valor, fecha_desde_efectiva, fecha_hasta_efectiva):
            candidatos.append(propuesta)

    if candidatos:
        seleccionado = min(
            candidatos,
            key=lambda candidato: (
                int(candidato["normalizado"]),
                int(candidato["prioridad"]),
                int(candidato["posicion"]),
            ),
        )
        fecha_sel = _valor_fecha_a_date(str(seleccionado["valor"]))
        if fecha_sel is not None:
            conteos: dict[date, int] = {}
            for candidato in candidatos:
                if candidato is seleccionado or int(candidato["prioridad"]) not in (1, 2):
                    continue
                fecha_otra = _valor_fecha_a_date(str(candidato["valor"]))
                if fecha_otra is not None and (fecha_otra.day, fecha_otra.month) == (fecha_sel.day, fecha_sel.month):
                    conteos[fecha_otra] = conteos.get(fecha_otra, 0) + 1
            consensos = [fecha for fecha, cantidad in conteos.items() if cantidad >= 2 and fecha != fecha_sel]
            if len(consensos) == 1:
                return consensos[0].strftime("%d-%m-%Y")
        return str(seleccionado["valor"])
    return "No encontrado"


# Guarda documental (M1): señal estructural mínima de degradación global del
# documento. Cuenta cuántos de estos campos volvieron vacíos/"No encontrado"
# a la vez; si son demasiados, el documento probablemente esté degradado en
# su conjunto (mala foto, guía ilegible) y no solo en un campo puntual. Esta
# señal solo puede EMPUJAR indicador_revision hacia "REVISAR" — nunca
# modifica un valor ya extraído (incluida la fecha) ni lo descarta.
CAMPOS_GUARDA_DOCUMENTAL = (
    "número de guía", "número de transporte", "cliente", "obra destino",
    "chofer", "patente del tracto", "patente del carro",
)
UMBRAL_CAMPOS_FALTANTES_DOCUMENTO_DEGRADADO = 5


def _documento_degradado(datos: dict, descripcion: str) -> bool:
    faltantes = sum(
        1 for campo in CAMPOS_GUARDA_DOCUMENTAL
        if datos.get(campo) in {None, "", "No encontrado"}
    )
    if not descripcion:
        faltantes += 1
    return faltantes >= UMBRAL_CAMPOS_FALTANTES_DOCUMENTO_DEGRADADO


# Bloque ESTADOS S2: separa explícitamente CALIDAD DEL DATO (¿requiere
# revisión humana, y por qué?) de TRAZABILIDAD DEL MÉTODO (¿cómo se obtuvo
# el valor final?). Antes de este bloque, el mero USO de un método de
# recuperación conservador (geometría, fuzzy, homologación, consenso focal)
# forzaba `indicador_revision="REVISAR"` sin dejar rastro de la causa real
# -- ver auditoría real en estado_revision_eval/ (bloque ESTADOS S1): 442
# documentos "REVISAR" correspondían a viajes que el reporte productivo
# consideraba CONFIRMADO, y ~27% de una muestra representativa de esos 442
# resultaron ser recuperaciones técnicas correctas y ya corroboradas
# (REVISAR_TECNICO), no problemas reales (REVISAR_LEGITIMO).
#
# Un método nunca fuerza revisión por sí solo. Solo la fuerzan: un dato
# realmente ausente, una ambigüedad real (varios candidatos igual de
# plausibles), un conflicto, o una recuperación SIN corroboración
# independiente suficiente (ver cada motivo abajo para su criterio
# concreto). La trazabilidad del método SIEMPRE se conserva, se haya
# corroborado o no -- nunca se descarta la evidencia de cómo se obtuvo el
# valor final.
class MetodoObtencionDocumento(str, Enum):
    """Cómo se obtuvo el valor final de uno o más campos -- puramente
    informativo, nunca decide por sí solo si el documento requiere
    revisión (ver `MotivoRevisionDocumento`)."""

    GEOMETRICO = "GEOMETRICO"
    CONTEXTUAL = "CONTEXTUAL"
    FUZZY = "FUZZY"
    HOMOLOGADO = "HOMOLOGADO"
    CORREGIDO = "CORREGIDO"
    FOCAL = "FOCAL"
    # Bloque ESTADOS S2.2: `enriquecer_datos_con_catalogos()` (mecanismo
    # preexistente, anterior a S1/S2) puede cambiar cliente/chofer/obra
    # destino contra los catálogos maestros -- ver criterio de
    # corroboración por campo junto a cada uso en `procesar_archivo()`.
    CATALOGO = "CATALOGO"
    CATALOGO_RUT_CLIENTE = "CATALOGO_RUT_CLIENTE"
    # Caso real 475042: código cliente con asociación humana confirmada +
    # nombre documental exacto (ver `_completar_cliente_ausente_por_cabecera_documental`).
    CATALOGO_CODIGO_CLIENTE = "CATALOGO_CODIGO_CLIENTE"
    CATALOGO_OBRA_DESTINO = "CATALOGO_OBRA_DESTINO"
    # Caso real 482559: tracto/carro reubicados o completados desde la
    # asignación chofer->vehículo confirmada (ver `_reconciliar_patentes_por_asignacion`).
    ASIGNACION_CHOFER_VEHICULO = "ASIGNACION_CHOFER_VEHICULO"
    # Bloque INTELIGENCIA N1: limpieza estructural de un nombre de entidad
    # (sufijos societarios/prefijo suelto, ver `normalizar_nombre_societario`)
    # -- nunca decide identidad, solo corrige una corrupción OCR segura del
    # propio texto documental.
    NORMALIZADO = "NORMALIZADO"
    # Bloque AUTORIDAD OPERACIONAL / CONVERGENCIA: el conocimiento
    # acumulado de Atlas (confirmación humana + catálogo canónico + RUT +
    # relaciones + ausencia de competidor) convergió de forma única en un
    # canónico dentro de una variación OCR pequeña -- se resolvió
    # silenciosamente, conservando el valor OCR original y la evidencia
    # (`metricas_procesamiento_json["resoluciones_convergentes"]`).
    CONVERGENCIA_VEHICULO = "CONVERGENCIA_VEHICULO"
    CONVERGENCIA_CLIENTE = "CONVERGENCIA_CLIENTE"
    CONVERGENCIA_OBRA = "CONVERGENCIA_OBRA"


class MotivoRevisionDocumento(str, Enum):
    """Motivo EXPLÍCITO por el que un documento requiere revisión humana.
    Nunca es el nombre de un método (eso vive en
    `MetodoObtencionDocumento`) -- cada motivo aquí representa una
    incertidumbre real: un campo clave ausente, una recuperación sin
    corroboración independiente, una ambigüedad real, o degradación
    documental."""

    GUIA_AUSENTE = "GUIA_AUSENTE"
    TRANSPORTE_AUSENTE = "TRANSPORTE_AUSENTE"
    # Bloque R5 I -- variante NO bloqueante de TRANSPORTE_AUSENTE: la
    # etiqueta "NRO...TRANSPORTE" nunca aparece en el texto OCR (no un
    # número ilegible, la etiqueta misma) y el documento no está degradado
    # en general -- omisión documental atribuible al mandante, se registra
    # como Incidencia Documental (ver `incidencias_documentales`), nunca
    # como pendiente de Revisión de Atlas. Ver criterio exacto de
    # abstención junto al punto donde se dispara, más abajo.
    TRANSPORTE_AUSENTE_SIN_ETIQUETA = "TRANSPORTE_AUSENTE_SIN_ETIQUETA"
    CLIENTE_AUSENTE = "CLIENTE_AUSENTE"
    CHOFER_AUSENTE = "CHOFER_AUSENTE"
    DOCUMENTO_DEGRADADO = "DOCUMENTO_DEGRADADO"
    # Recuperado (geometría), pero sin una segunda señal independiente que
    # lo corrobore -- criterio concreto de corroboración documentado junto
    # a cada uso más abajo (RUT válido para cliente/chofer; catálogo para
    # patente). Sin esa segunda señal, un error de OCR en la recuperación
    # geométrica no tendría forma de detectarse.
    CLIENTE_SIN_CORROBORAR = "CLIENTE_SIN_CORROBORAR"
    CHOFER_SIN_CORROBORAR = "CHOFER_SIN_CORROBORAR"
    OBRA_DESTINO_SIN_CORROBORAR = "OBRA_DESTINO_SIN_CORROBORAR"
    # El candidato geométrico (anclado inequívocamente a FECHA DE EMISIÓN,
    # ver `_extraer_fecha_geometrico`) difiere del valor lineal ya
    # aceptado, y la relectura focal con consenso no logró confirmar cuál
    # de los dos es correcto -- ninguno se descarta a ciegas.
    FECHA_SIN_CORROBORAR = "FECHA_SIN_CORROBORAR"
    PATENTE_SIN_HOMOLOGAR = "PATENTE_SIN_HOMOLOGAR"
    # Ambigüedad real (ALIAS con >1 candidato, o corrección OCR con >1
    # candidato igual de plausible) -- nunca se resuelve arbitrariamente.
    PATENTE_AMBIGUA = "PATENTE_AMBIGUA"
    # Informativo únicamente (ver MOTIVOS_NO_BLOQUEANTES) -- mismo
    # criterio ya establecido en el Bloque O1 para peso/horas: la ausencia
    # de un campo operacional secundario (no de identidad) se registra
    # pero nunca por sí sola invalida el documento completo.
    MATERIAL_AUSENTE = "MATERIAL_AUSENTE"
    # Materiales AZA fase 1 (casos 482229/473309/474216): algún ítem de
    # material quedó deformado por el OCR (familia, diámetro, largo o
    # calidad ilegibles, caracteres ajenos, confianza baja). Informativo:
    # el texto OCR se conserva tal cual y el detalle por ítem (código SAP,
    # confianza, señales) queda en `metricas_procesamiento_json`.
    MATERIAL_OCR_NO_CONFIABLE = "MATERIAL_OCR_NO_CONFIABLE"
    # Bloque INTELIGENCIA N1 (Fase I) -- informativo únicamente: el cliente
    # trae un RUT chileno válido y un nombre documental consistente, pero
    # ese RUT no existe (todavía) en `empresas.json` ni el nombre calzó por
    # fuzzy contra ninguna entidad conocida. Nunca se inventa una identidad
    # -- se distingue explícitamente de "OCR dudoso" (CLIENTE_SIN_CORROBORAR)
    # porque la evidencia documental en sí es internamente consistente.
    CLIENTE_NUEVA_ENTIDAD_NO_CATALOGADA = "CLIENTE_NUEVA_ENTIDAD_NO_CATALOGADA"
    # Bloque FIX RUT DOCUMENTAL -- caso real: guía de WLADIMIR AGUILAR con
    # "55.555.555-5" impreso (dígito verificador correcto, cuerpo
    # implausible -- ver `validar_rut_chileno`/`_cuerpo_implausible`).
    # Distinto de CHOFER_SIN_CORROBORAR/CLIENTE_SIN_CORROBORAR: ahí la
    # identidad misma es incierta (podría ser un error de OCR en el
    # nombre); acá la identidad de la entidad SÍ está establecida
    # (nombre coincide exacto en catálogo o histórico), el problema es
    # específicamente que el RUT documental no pasa validación
    # estructural. Nunca se usa el valor documental como dato
    # operacional; se conserva sólo como evidencia del error real de la
    # guía.
    RUT_CHOFER_INVALIDO = "RUT_CHOFER_INVALIDO"
    RUT_CLIENTE_INVALIDO = "RUT_CLIENTE_INVALIDO"
    # Bloque RUT CLIENTE V1 -- distinto de RUT_CLIENTE_INVALIDO: acá el RUT
    # documental SÍ es estructuralmente válido (dígito verificador
    # correcto) y SÍ existe en `empresas.json`, pero identifica una
    # empresa DISTINTA de la que dice el nombre impreso en la guía (Sección
    # 5 del bloque: "nombre coincide pero RUT válido contradice al
    # catálogo -> conflicto real"). A diferencia de RUT_CHOFER_INVALIDO/
    # RUT_CLIENTE_INVALIDO (identidad ya establecida por nombre, sólo el
    # RUT está mal -> Incidencia Documental automática), acá no hay forma
    # segura de saber cuál de los dos datos documentales es el correcto --
    # requiere revisión humana, nunca se resuelve solo. BLOQUEANTE (no
    # está en MOTIVOS_NO_BLOQUEANTES).
    RUT_CLIENTE_CONTRADICE_CATALOGO = "RUT_CLIENTE_CONTRADICE_CATALOGO"

    # Bloque C1 -- capa general de credibilidad (`atlas_core.
    # credibilidad_campos`), entre extracción y publicación: un campo
    # puede estar PRESENTE (nunca dispara *_AUSENTE) y aun así ser
    # estructuralmente poco creíble -- contaminado por otra sección del
    # documento, una etiqueta genérica en vez de una entidad real, un
    # fragmento truncado, o un RUT crudo haciendo de razón social.
    # BLOQUEANTES (no están en MOTIVOS_NO_BLOQUEANTES): publicar un dato
    # así como si fuera un campo limpio confirmado es exactamente el
    # "error con falsa seguridad" que este bloque existe para evitar.
    MATERIAL_POSIBLEMENTE_CONTAMINADO = "MATERIAL_POSIBLEMENTE_CONTAMINADO"
    OBRA_DESTINO_POSIBLEMENTE_INVALIDA = "OBRA_DESTINO_POSIBLEMENTE_INVALIDA"
    CLIENTE_POSIBLEMENTE_INVALIDO = "CLIENTE_POSIBLEMENTE_INVALIDO"
    DESTINO_FRAGMENTO_TRUNCADO = "DESTINO_FRAGMENTO_TRUNCADO"
    DESTINO_CONTAMINADO_POR_OTRA_SECCION = "DESTINO_CONTAMINADO_POR_OTRA_SECCION"
    # Distinto de los anteriores: el peso SÍ es legible y estructuralmente
    # válido (ya pasó el rango de sanidad de extracción, `PESO_KG_
    # MINIMO_PLAUSIBLE`/`PESO_KG_MAXIMO_PLAUSIBLE`) -- sólo atípico para
    # una guía de despacho de material a granel. Nunca se reemplaza ni
    # se inventa otro valor (nada de promedio/heurística silenciosa,
    # ver `credibilidad_campos.evaluar_credibilidad_peso`); es
    # puramente informativo, mismo criterio ya usado en Bloque O1 para
    # el resto de los campos operacionales secundarios -- por eso SÍ
    # está en MOTIVOS_NO_BLOQUEANTES, a diferencia de los 5 anteriores.
    PESO_OPERACIONALMENTE_ATIPICO = "PESO_OPERACIONALMENTE_ATIPICO"
    # Bloque O2 -- `peso_kg` fue corregido por
    # `extractor._reexaminar_peso_por_baja_confianza` tras encontrar
    # corroboración geométrica independiente de alta confianza para un
    # valor cuya lectura original tenía confianza baja (ver ese docstring
    # para las tres condiciones exigidas). Puramente informativo/auditable
    # -- el valor OCR original descartado queda en el propio motivo y en
    # la traza OCR; nunca bloquea revisión completa del documento.
    PESO_CORREGIDO_POR_BAJA_CONFIANZA_OCR = "PESO_CORREGIDO_POR_BAJA_CONFIANZA_OCR"


MOTIVOS_NO_BLOQUEANTES = frozenset({
    MotivoRevisionDocumento.MATERIAL_AUSENTE.value,
    # Fase 1: marca el material, no bloquea el documento (sin tarjeta que
    # lo resuelva, bloquear dejaría documentos huérfanos en revisión).
    MotivoRevisionDocumento.MATERIAL_OCR_NO_CONFIABLE.value,
    MotivoRevisionDocumento.CLIENTE_NUEVA_ENTIDAD_NO_CATALOGADA.value,
    # Bloque R5 I: no bloquea Revisión de Atlas -- se resuelve como
    # Incidencia Documental, un flujo separado (ver
    # `revalidacion_documental.detectar_incidencias_transporte_ausente_sin_ocr`).
    MotivoRevisionDocumento.TRANSPORTE_AUSENTE_SIN_ETIQUETA.value,
    # Bloque FIX RUT DOCUMENTAL: mismo criterio -- sólo se dispara cuando
    # la identidad (chofer/cliente) YA está establecida por nombre; nunca
    # bloquea Revisión de Atlas (esa cola es para incertidumbre de
    # identidad, no para un error documental ya identificado y
    # evidenciado). Se resuelve como Incidencia Documental.
    MotivoRevisionDocumento.RUT_CHOFER_INVALIDO.value,
    MotivoRevisionDocumento.RUT_CLIENTE_INVALIDO.value,
    # Bloque C1 -- peso legible pero atípico: advertencia informativa,
    # nunca bloquea (ver comentario junto a la definición del motivo).
    MotivoRevisionDocumento.PESO_OPERACIONALMENTE_ATIPICO.value,
    # Bloque O2 -- corrección ya resuelta por corroboración geométrica de
    # alta confianza: informativa/auditable, nunca bloquea (ver comentario
    # junto a la definición del motivo).
    MotivoRevisionDocumento.PESO_CORREGIDO_POR_BAJA_CONFIANZA_OCR.value,
})


def _resolver_cliente_id_corroborado(
    carpeta_catalogos: str | Path,
    *,
    cliente_texto: str,
    rut_cliente: str,
    identidad_cliente_corroborada: bool,
) -> str | None:
    """Resuelve una identidad ya corroborada al ID maestro, sin fuzzy."""
    catalogo = CatalogoClientes(Path(carpeta_catalogos) / "clientes.json")
    try:
        clientes = catalogo.listar()
        rut = normalizar_rut_cliente(rut_cliente)
    except ErrorCatalogoClientes:
        return None
    if rut:
        coincidencias = [
            cliente for cliente in clientes
            if cliente.rut == rut
            and cliente.estado_vigencia == EstadoVigenciaCliente.ACTIVO.value
            and cliente.estado_calidad == EstadoCalidadCliente.CONFIRMADO.value
        ]
        return coincidencias[0].cliente_id if len(coincidencias) == 1 else None
    if not identidad_cliente_corroborada:
        return None
    try:
        resultado = catalogo.buscar(cliente_texto)
    except ErrorCatalogoClientes:
        return None
    if (
        resultado.estado == EstadoBusquedaCliente.COINCIDENCIA
        and resultado.cliente is not None
        and resultado.cliente.estado_vigencia == EstadoVigenciaCliente.ACTIVO.value
    ):
        return resultado.cliente.cliente_id
    return None


def _completar_cliente_ausente_por_rut_catalogado(
    datos: dict[str, object], carpeta_catalogos: str | Path,
    *, campo_rut: str = "RUT del cliente",
) -> bool:
    """Completa sólo un cliente ausente mediante un RUT maestro inequívoco.

    La identidad se decide exclusivamente en `_resolver_cliente_id_corroborado`:
    esta función sólo materializa su razón social canónica y deja provenance.
    Nunca crea ni modifica aliases o entradas de catálogo.
    """
    if str(datos.get("cliente", "")).strip() not in {"", "No encontrado"}:
        return False
    cliente_id = _resolver_cliente_id_corroborado(
        carpeta_catalogos,
        cliente_texto="",
        rut_cliente=str(datos.get(campo_rut, "")),
        identidad_cliente_corroborada=False,
    )
    if cliente_id is None:
        return False
    try:
        cliente = CatalogoClientes(Path(carpeta_catalogos) / "clientes.json").obtener(cliente_id)
    except ErrorCatalogoClientes:
        return False
    datos["cliente"] = cliente.razon_social
    metodos = {
        metodo.strip()
        for metodo in str(datos.get("metodos_recuperacion_documento", "")).split("|")
        if metodo.strip()
    }
    metodos.add(MetodoObtencionDocumento.CATALOGO_RUT_CLIENTE.value)
    datos["metodos_recuperacion_documento"] = " | ".join(sorted(metodos))
    return True


_AUSENTES_CLIENTE_DOCUMENTAL = {"", "No encontrado", "REVISAR", "Ilegible"}


def _completar_cliente_ausente_por_cabecera_documental(
    datos: dict[str, object], identidad: dict[str, object] | None,
    carpeta_catalogos: str | Path,
) -> dict[str, object] | None:
    """Caso real 475042: resuelve un cliente ausente con la evidencia de la
    cabecera SEÑOR(ES) de ESTA guía (`_extraer_identidad_cliente_cabecera_
    truncada`), sólo contra clientes CONFIRMADO/ACTIVO del catálogo.

    - RUT documental válido que resuelve un único cliente: suficiente.
    - Código cliente con asociación confirmada por un humano: sólo si el
      nombre documental resuelve EXACTAMENTE al mismo cliente (el código
      es evidencia complementaria, ver `codigo_cliente_destinatario`).
    - El nombre documental por sí solo nunca decide; sólo corrobora.
    - Contradicción (RUT/código de la extracción primaria distinto, piezas
      que resuelven clientes distintos, nombre legible sin ningún token en
      común con el cliente resuelto) o ambigüedad: abstención, el
      documento conserva CLIENTE_AUSENTE.

    Nunca consulta otras guías ni crea/modifica entradas de catálogo.
    Devuelve la evidencia auditable aplicada, o `None` si se abstuvo.
    """
    if not identidad or str(datos.get("cliente", "")).strip() not in _AUSENTES_CLIENTE_DOCUMENTAL:
        return None
    from atlas_core.catalogo_clientes import normalizar_nombre_cliente
    from atlas_core.codigo_cliente_destinatario import CatalogoCodigosCliente

    def _rut(valor: object) -> str:
        texto = str(valor or "").strip()
        if texto in _AUSENTES_CLIENTE_DOCUMENTAL:
            return ""
        try:
            return normalizar_rut_cliente(texto)
        except ErrorCatalogoClientes:
            return ""

    def _codigo(valor: object) -> str:
        texto = str(valor or "").strip()
        return "" if texto in _AUSENTES_CLIENTE_DOCUMENTAL else re.sub(r"\s+", "", texto).upper()

    if identidad.get("rut_ambiguo"):
        return None
    rut_documental = _rut(identidad.get("rut"))
    codigo_documental = _codigo(identidad.get("codigo_cliente"))
    nombre_documental = str(identidad.get("cliente") or "").strip()
    rut_primario = _rut(datos.get("RUT del cliente"))
    codigo_primario = _codigo(datos.get("código cliente"))
    if rut_documental and rut_primario and rut_documental != rut_primario:
        return None
    if codigo_documental and codigo_primario and codigo_documental != codigo_primario:
        return None
    rut_efectivo = rut_documental or rut_primario
    codigo_efectivo = codigo_documental or codigo_primario

    try:
        clientes = [
            cliente for cliente in CatalogoClientes(Path(carpeta_catalogos) / "clientes.json").listar()
            if cliente.estado_vigencia == EstadoVigenciaCliente.ACTIVO.value
            and cliente.estado_calidad == EstadoCalidadCliente.CONFIRMADO.value
        ]
    except ErrorCatalogoClientes:
        return None
    por_id = {cliente.cliente_id: cliente for cliente in clientes}

    def _claves(cliente) -> set[str]:
        return {
            normalizar_nombre_cliente(valor)
            for valor in (cliente.razon_social, cliente.nombre_comercial, *cliente.aliases)
            if valor
        } - {""}

    ids_rut = {c.cliente_id for c in clientes if rut_efectivo and c.rut == rut_efectivo}
    clave_nombre = normalizar_nombre_cliente(nombre_documental) if nombre_documental else ""
    ids_nombre = {c.cliente_id for c in clientes if clave_nombre and clave_nombre in _claves(c)}
    id_codigo = None
    if codigo_efectivo:
        try:
            id_codigo = CatalogoCodigosCliente(Path(carpeta_catalogos) / "codigos_cliente.json").buscar(
                codigo_efectivo
            )
        except Exception:
            id_codigo = None
        if id_codigo not in por_id:
            id_codigo = None
    if len(ids_rut) > 1 or len(ids_nombre) > 1:
        return None

    resueltos = set(ids_rut) | set(ids_nombre) | ({id_codigo} if id_codigo else set())
    if len(resueltos) != 1:
        return None
    cliente_id = next(iter(resueltos))
    via_rut = bool(ids_rut)
    via_codigo = bool(id_codigo) and bool(ids_nombre)
    if not (via_rut or via_codigo):
        return None
    cliente = por_id[cliente_id]
    if nombre_documental and not ids_nombre:
        tokens_doc = {t for t in clave_nombre.split() if len(t) >= 3}
        tokens_cliente = {t for clave in _claves(cliente) for t in clave.split() if len(t) >= 3}
        if tokens_doc and not tokens_doc & tokens_cliente:
            return None

    datos["cliente"] = cliente.razon_social
    if not rut_primario and rut_documental:
        datos["RUT del cliente"] = str(identidad.get("rut"))
    if not codigo_primario and codigo_documental:
        datos["código cliente"] = codigo_documental
    corroboraciones = [
        via for via, presente in (
            ("RUT", via_rut), ("CODIGO_CLIENTE", bool(id_codigo)), ("NOMBRE_EXACTO", bool(ids_nombre)),
        ) if presente
    ]
    return {
        "metodo": "CABECERA_CLIENTE_DOCUMENTAL",
        "cliente_id": cliente_id,
        "razon_social": cliente.razon_social,
        "via": "RUT" if via_rut else "CODIGO_CLIENTE",
        "corroboraciones": corroboraciones,
        "nombre_documental": nombre_documental,
        "rut_documental": str(identidad.get("rut") or ""),
        "codigo_cliente_documental": codigo_documental,
    }


# Bloque P0 CONVERGENCIA SILENCIOSA -- ESTADO DERIVADO HUÉRFANO -- caso
# real 474252 (Cristopher Retamal, BPHR67): cuando una convergencia
# silenciosa corrige un valor documental, el motivo de revisión que ese
# valor había disparado debe limpiarse igual de determinista -- de lo
# contrario el viaje queda con un motivo huérfano (p. ej.
# PATENTE_SIN_HOMOLOGAR) aunque el valor operacional ya sea el canónico.
# Estas tablas son la ÚNICA fuente de qué motivo corresponde a cada
# campo -- tanto `_convergencia_documental` (abajo) como
# `_segunda_pasada_universal` (que resuelve con contexto de lote
# completo, fuera del alcance por-documento de `_convergencia_
# documental`) las reutilizan; nunca se duplican.
MOTIVOS_PATENTE_POR_CONVERGENCIA: tuple[MotivoRevisionDocumento, ...] = (
    MotivoRevisionDocumento.PATENTE_SIN_HOMOLOGAR, MotivoRevisionDocumento.PATENTE_AMBIGUA,
)
MOTIVOS_CLIENTE_POR_CONVERGENCIA: tuple[MotivoRevisionDocumento, ...] = (
    MotivoRevisionDocumento.CLIENTE_SIN_CORROBORAR,
    MotivoRevisionDocumento.CLIENTE_AUSENTE,
    MotivoRevisionDocumento.CLIENTE_POSIBLEMENTE_INVALIDO,
    MotivoRevisionDocumento.CLIENTE_NUEVA_ENTIDAD_NO_CATALOGADA,
)
MOTIVOS_OBRA_DESTINO_POR_CONVERGENCIA: tuple[MotivoRevisionDocumento, ...] = (
    MotivoRevisionDocumento.OBRA_DESTINO_SIN_CORROBORAR,
    MotivoRevisionDocumento.OBRA_DESTINO_POSIBLEMENTE_INVALIDA,
)
# Clave = nombre de columna del dataset persistido (el mismo `campo` que
# ya usa `_segunda_pasada_universal`) -- nunca la clave de OCR crudo.
MOTIVOS_POR_CAMPO_CONVERGENCIA: dict[str, tuple[MotivoRevisionDocumento, ...]] = {
    "patente_tracto": MOTIVOS_PATENTE_POR_CONVERGENCIA,
    "patente_rampla": MOTIVOS_PATENTE_POR_CONVERGENCIA,
    "cliente": MOTIVOS_CLIENTE_POR_CONVERGENCIA,
    "obra_destino": MOTIVOS_OBRA_DESTINO_POR_CONVERGENCIA,
}


def _limpiar_motivos_por_convergencia_silenciosa(fila: dict[str, object], campo: str) -> dict[str, object]:
    """Bloque P0 CONVERGENCIA SILENCIOSA -- ESTADO DERIVADO HUÉRFANO.
    Dado que un `campo` ya se resolvió `RESOLVER_SILENCIOSO` (valor
    operacional ya corregido por el llamador), retira ÚNICAMENTE los
    motivos de `MOTIVOS_POR_CAMPO_CONVERGENCIA[campo]` que sigan
    presentes en `motivos_revision_documento` -- cualquier motivo
    independiente (de otro campo, o técnico/operacional) se conserva tal
    cual. Recalcula `indicador_revision`/`estado_documental` con el mismo
    criterio de siempre (`MOTIVOS_NO_BLOQUEANTES`) y `estado_operacional`
    con el mismo criterio de `procesar_archivo` (también depende de
    `estado_ruta`, nunca sólo de lo documental). No escribe nada por sí
    sola -- devuelve sólo las claves que cambiaron, para que el llamador
    las fusione con su propio delta (mismo patrón que ya usa el resto de
    `_segunda_pasada_universal`). Nunca toca valores OCR/crudos ni
    `resultado_atlas_ia_json` (la auditoría de la propuesta original)."""
    motivos_del_campo = MOTIVOS_POR_CAMPO_CONVERGENCIA.get(campo)
    if not motivos_del_campo:
        return {}
    valores_quitar = {m.value for m in motivos_del_campo}
    motivos_antes = [m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()]
    if not any(m in valores_quitar for m in motivos_antes):
        return {}
    motivos_despues = [m for m in motivos_antes if m not in valores_quitar]
    cambios: dict[str, object] = {"motivos_revision_documento": " | ".join(motivos_despues)}
    indicador_nuevo = "REVISAR" if any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos_despues) else "OK"
    cambios["indicador_revision"] = indicador_nuevo
    cambios["estado_documental"] = "REQUIERE_REVISION" if indicador_nuevo == "REVISAR" else "OK"
    cambios["estado_operacional"] = (
        "REQUIERE_REVISION"
        if indicador_nuevo == "REVISAR" or _ruta_pendiente_de_resolucion(fila.get("estado_ruta"))
        else "OK"
    )
    return cambios


def _convergencia_documental(
    carpeta_catalogos: str | Path | None,
    datos: Mapping[str, object],
    *,
    despachar_a_documental: str = "",
    filas: "Iterable[Mapping[str, object]]" = (),
) -> dict[str, object]:
    """Bloque AUTORIDAD OPERACIONAL / CONVERGENCIA (Bloque A, criterio
    general): un error pequeño de OCR NO puede convertir conocimiento
    fuertemente establecido en desconocido. Si el conocimiento acumulado
    de Atlas (confirmación humana, catálogo canónico, RUT, relaciones
    chofer↔vehículo / cliente↔obra / obra↔destino, ausencia de
    competidor) converge de forma ÚNICA en un canónico dentro de una
    variación pequeña, se resuelve SILENCIOSAMENTE al canónico -- se
    conserva el valor OCR y la evidencia para auditoría, y NO se genera
    revisión. Dos candidatos plausibles -> nunca; una contradicción
    documental real (RUT válido de otra empresa, patente canónica real
    distinta) -> nunca se oculta, se marca.

    Devuelve un delta puro (nunca escribe): `datos` corregido, motivos a
    quitar/agregar, métodos a agregar y el registro de auditoría."""
    delta: dict[str, object] = {
        "datos": dict(datos), "resoluciones": [], "contradicciones": [], "desempates": [],
        "motivos_quitar": set(), "motivos_agregar": set(), "metodos_agregar": set(),
    }
    if carpeta_catalogos is None:
        return delta
    try:
        from atlas_core.atlas_ia.convergencia import (
            CONTRADICCION_FUERTE, RESOLVER_SILENCIOSO,
        )
        from atlas_core.atlas_ia.evidencia_dominios import (
            convergencia_cliente, convergencia_obra, convergencia_vehiculo,
        )
    except ImportError:
        return delta

    nuevos = delta["datos"]
    rut_chofer = str(nuevos.get("RUT del chofer", ""))
    numero_transporte = str(nuevos.get("número de transporte", ""))
    filas_lista = list(filas)

    # VEHÍCULO -- SÓLO cuando el llamador entrega el dataset completo
    # (`filas`): la unicidad del candidato depende de las OTRAS guías del
    # chofer (`_transportes_por_patente_de_chofer`). `procesar_archivo` es
    # por-documento y NO tiene ese contexto -- ahí la patente la resuelve
    # la segunda pasada universal (`_segunda_pasada_universal`), que sí
    # trae el lote entero. `convergencia_vehiculo` delega la jerarquía de
    # evidencia en `evaluar_evidencia_patente` (CONFIRMACION_HUMANA /
    # decisión humana previa del mismo RUT > DOCUMENTAL_INDEPENDIENTE > ...)
    # y sólo pliega cuando hay un ÚNICO candidato en el nivel más alto,
    # dentro de la distancia OCR tolerada -- caso real 472477 (Carlos
    # Simón): JD8659 con confirmación humana asociada al RUT gana a JE8659
    # (un transporte independiente, un tier por debajo) -> resuelve. Dos
    # candidatos EMPATADOS en el nivel más alto -> se conserva la revisión.
    for clave_datos, campo_convergencia, motivos_campo in (
        ("patente del tracto", "patente_tracto", MOTIVOS_PATENTE_POR_CONVERGENCIA),
        ("patente del carro", "patente_rampla", MOTIVOS_PATENTE_POR_CONVERGENCIA),
    ):
        valor = str(nuevos.get(clave_datos, "")).strip()
        if not filas_lista or valor in {"", "No encontrado"} or not rut_chofer.strip():
            continue
        try:
            r = convergencia_vehiculo(
                campo=campo_convergencia, valor_documental=valor, rut_chofer=rut_chofer,
                numero_transporte=numero_transporte, filas=filas_lista, carpeta_catalogos=carpeta_catalogos,
            )
        except Exception:  # nunca tumba el procesamiento por convergencia
            continue
        if r.decision == RESOLVER_SILENCIOSO:
            nuevos[clave_datos] = r.valor_canonico
            delta["metodos_agregar"].add(MetodoObtencionDocumento.CONVERGENCIA_VEHICULO.value)
            for m in motivos_campo:
                delta["motivos_quitar"].add(m.value)
            delta["resoluciones"].append({
                "campo": campo_convergencia, "valor_ocr": r.valor_ocr_original,
                "valor_canonico": r.valor_canonico, "metodo": r.metodo,
                "evidencias": list(r.evidencias), "confianza": r.confianza,
                "desempate": r.desempate,
            })
        elif r.decision == CONTRADICCION_FUERTE:
            delta["contradicciones"].append({"campo": campo_convergencia, "detalle": r.contradiccion})
            if r.desempate:
                delta.setdefault("desempates", []).append(r.desempate)
        elif r.desempate.get("candidatos"):
            # Abstención con competidores reales -- se deja traza del
            # desempate intentado (candidatos, evidencias, método
            # ABSTENCION_AMBIGUA) aunque no se resuelva nada.
            delta.setdefault("desempates", []).append(r.desempate)

    nombre_cliente = str(nuevos.get("cliente", "")).strip()
    if nombre_cliente not in {"", "No encontrado"}:
        try:
            r = convergencia_cliente(
                nombre_documental=nombre_cliente,
                rut_documental=str(nuevos.get("RUT del cliente", "")),
                carpeta_catalogos=carpeta_catalogos,
            )
        except Exception:
            r = None
        if r is not None and r.decision == RESOLVER_SILENCIOSO:
            nuevos["cliente"] = r.valor_canonico
            # Materializa el RUT canónico si el documento no traía uno
            # válido -- la identidad quedó determinada; así la regeneración
            # de la bandeja ya no vuelve a preguntar (CLIENTE_CANDIDATO
            # nace justo por "nombre sin RUT"). Mismo criterio que
            # `_completar_cliente_ausente_por_rut_catalogado`.
            if str(nuevos.get("RUT del cliente", "")).strip() in ("", "No encontrado"):
                rut_canon = _rut_cliente_canonico(carpeta_catalogos, r.valor_canonico)
                if rut_canon:
                    nuevos["RUT del cliente"] = rut_canon
            delta["metodos_agregar"].add(MetodoObtencionDocumento.CONVERGENCIA_CLIENTE.value)
            for m in MOTIVOS_CLIENTE_POR_CONVERGENCIA:
                delta["motivos_quitar"].add(m.value)
            delta["resoluciones"].append({
                "campo": "cliente", "valor_ocr": r.valor_ocr_original,
                "valor_canonico": r.valor_canonico, "metodo": r.metodo,
                "evidencias": list(r.evidencias), "confianza": r.confianza,
            })
        elif r is not None and r.decision == CONTRADICCION_FUERTE:
            delta["motivos_agregar"].add(MotivoRevisionDocumento.RUT_CLIENTE_CONTRADICE_CATALOGO.value)
            delta["contradicciones"].append({"campo": "cliente", "detalle": r.contradiccion})

    nombre_obra = str(nuevos.get("obra destino", "")).strip()
    if nombre_obra not in {"", "No encontrado"}:
        try:
            r = convergencia_obra(
                nombre_documental=nombre_obra, cliente_documental=nombre_cliente,
                rut_cliente_documental=str(nuevos.get("RUT del cliente", "")),
                despachar_a_documental=despachar_a_documental,
                carpeta_catalogos=carpeta_catalogos,
            )
        except Exception:
            r = None
        if r is not None and r.decision == RESOLVER_SILENCIOSO:
            nuevos["obra destino"] = r.valor_canonico
            delta["metodos_agregar"].add(MetodoObtencionDocumento.CONVERGENCIA_OBRA.value)
            for m in MOTIVOS_OBRA_DESTINO_POR_CONVERGENCIA:
                delta["motivos_quitar"].add(m.value)
            delta["resoluciones"].append({
                "campo": "obra_destino", "valor_ocr": r.valor_ocr_original,
                "valor_canonico": r.valor_canonico, "metodo": r.metodo,
                "evidencias": list(r.evidencias), "confianza": r.confianza,
            })

    return delta


def _fila_csv_a_datos_convergencia(fila: Mapping[str, str]) -> dict[str, str]:
    """Traduce una fila del dataset persistido a las claves-OCR mínimas que
    `_convergencia_documental` lee -- nunca vuelve a leer OCR ni catálogos,
    sólo columnas ya escritas."""
    return {
        "número de guía": str(fila.get("numero_guia", "")),
        "número de transporte": str(fila.get("numero_transporte", "")),
        "cliente": str(fila.get("cliente", "")),
        "RUT del cliente": str(fila.get("rut_cliente", "")),
        "obra destino": str(fila.get("obra_destino", "")),
        "patente del tracto": str(fila.get("patente_tracto", "")),
        "patente del carro": str(fila.get("patente_rampla", "")),
        "RUT del chofer": str(fila.get("rut_chofer", "")),
        "metodos_recuperacion_documento": str(fila.get("metodos_recuperacion_documento", "")),
    }


def revalidar_convergencia_identidad_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
    guias_objetivo: set[str] | None = None,
) -> dict[str, object]:
    """Bloque AUTORIDAD OPERACIONAL / CONVERGENCIA -- SIN OCR, SIN RED.

    `guias_objetivo` (Bloque P0 RECONCILIACIÓN FOCAL, opcional -- `None`
    conserva el barrido de SIEMPRE sobre todas las filas en revisión):
    cuando se entrega, sólo se evalúan las guías del conjunto -- el resto
    de filas en revisión queda intacta para el próximo mantenimiento/
    reconciliación global (que sigue disponible sin este argumento).

    Aplica el MISMO criterio de convergencia determinista que
    `_convergencia_documental` corre al final de `procesar_archivo`, pero
    sobre filas YA PERSISTIDAS -- para que una operación histórica (que ya
    migró a una `RULESET_VERSION` anterior a que este criterio existiera)
    pueda beneficiarse en la próxima reconciliación natural, sin reprocesar
    imágenes. Nunca pierde el valor OCR (queda en
    `metricas_procesamiento_json["resoluciones_convergentes"]`), nunca
    inventa (dos candidatos plausibles / variación grande -> no toca la
    fila), nunca oculta una contradicción documental real. Idempotente: una
    vez convergida, la siguiente corrida no encuentra nada que cambiar.

    Escritura atómica bajo el lock común del dataset (`revalidacion_dataset`),
    igual que el resto de los `revalidar_*_sin_ocr`."""
    ruta = Path(ruta_dataset)
    resumen: dict[str, object] = {"filas_convergidas": 0, "resoluciones": [], "contradicciones": []}
    if not ruta.is_file():
        return resumen
    with ruta.open("r", newline="", encoding="utf-8-sig") as archivo:
        lector = csv.DictReader(archivo, delimiter=";")
        campos = list(lector.fieldnames or [])
        # Sólo el esquema oficial (o sus variantes previas conocidas) --
        # un dataset con encabezado incompatible no es de esta función.
        if campos not in (COLUMNAS, COLUMNAS_PRE_INGESTA, COLUMNAS_PRE_R4, COLUMNAS_PRE_G1C, COLUMNAS_PRE_CAPTURA):
            return resumen
        filas = list(lector)

    deltas: dict[str, dict[str, str]] = {}
    for fila in filas:
        if guias_objetivo is not None and str(fila.get("numero_guia", "")).strip() not in guias_objetivo:
            continue
        if str(fila.get("estado_procesamiento", "")).strip() not in ("", "OK"):
            continue
        # Sólo filas que YA están en revisión: una fila `OK` no le está
        # preguntando nada a Javier -- reescribir su identidad a la forma
        # canónica (un alias ya reconocido, un sufijo societario) sería un
        # cambio de datos histórico sin ninguna decisión que resolver, y
        # fuera del alcance ("regenerar/retirar ÚNICAMENTE las decisiones
        # que ahora puedan resolverse"). Las decisiones sobre filas `OK`
        # (p. ej. una `OBRA_DESCONOCIDA` tardía) las cubre
        # `reconciliar_segunda_pasada_universal_sin_ocr`.
        if str(fila.get("indicador_revision", "")).strip().upper() != "REVISAR":
            continue
        datos = _fila_csv_a_datos_convergencia(fila)
        despachar_a = str(fila.get("despachar_a_crudo") or fila.get("direccion_entrega") or "")
        try:
            delta = _convergencia_documental(carpeta_catalogos, datos, despachar_a_documental=despachar_a)
        except Exception as exc:  # nunca tumba la reconciliación
            logger.warning("Convergencia sin_ocr omitida para %s: %s", fila.get("numero_guia"), exc)
            continue
        # Sólo se actúa cuando hay ALGO REAL que corregir en esta fila: un
        # valor de identidad distinto del canónico, un motivo documental
        # vigente que la convergencia retira, o una contradicción nueva.
        # Re-afirmar una fila ya limpia (cliente ya canónico, sin motivo,
        # sin decisión) no aporta nada y sólo genera churn.
        motivos_vigentes = {
            m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()
        }
        valor_cambia = any(
            str(delta["datos"].get(k, "")) and str(delta["datos"].get(k, "")) != str(fila.get(col, ""))
            for k, col in (
                ("cliente", "cliente"), ("obra destino", "obra_destino"),
                ("patente del tracto", "patente_tracto"), ("patente del carro", "patente_rampla"),
            )
        )
        # `delta["contradicciones"]` de patente ("ya es una patente
        # canónica real") NO son accionables -- son el guardarraíl diciendo
        # "no toques este valor". La contradicción accionable (RUT válido
        # de otra empresa) ya viaja en `motivos_agregar`.
        if not (
            valor_cambia
            or (delta["motivos_quitar"] & motivos_vigentes)
            or delta["motivos_agregar"]
        ):
            continue
        fila_antes = dict(fila)
        for clave_ocr, columna in (
            ("cliente", "cliente"), ("obra destino", "obra_destino"),
            ("patente del tracto", "patente_tracto"), ("patente del carro", "patente_rampla"),
        ):
            nuevo = str(delta["datos"].get(clave_ocr, ""))
            if nuevo and nuevo != str(fila.get(columna, "")):
                fila[columna] = nuevo
        # RUT del cliente materializado por la convergencia (identidad
        # determinada) -- sólo si el dataset no traía uno válido.
        rut_conv = str(delta["datos"].get("RUT del cliente", "")).strip()
        if rut_conv and str(fila.get("rut_cliente", "")).strip() in ("", "No encontrado"):
            fila["rut_cliente"] = rut_conv
        if delta["motivos_quitar"] or delta["motivos_agregar"]:
            motivos = [m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()]
            motivos = [m for m in motivos if m not in delta["motivos_quitar"]]
            for m in delta["motivos_agregar"]:
                if m not in motivos:
                    motivos.append(m)
            fila["motivos_revision_documento"] = " | ".join(motivos)
            fila["indicador_revision"] = "REVISAR" if any(
                m not in MOTIVOS_NO_BLOQUEANTES for m in motivos
            ) else "OK"
            fila["estado_documental"] = "REQUIERE_REVISION" if fila["indicador_revision"] == "REVISAR" else "OK"
        if delta["metodos_agregar"]:
            metodos = {m.strip() for m in str(fila.get("metodos_recuperacion_documento", "")).split("|") if m.strip()}
            metodos.update(delta["metodos_agregar"])
            fila["metodos_recuperacion_documento"] = " | ".join(sorted(metodos))
        if delta["resoluciones"]:
            try:
                met = json.loads(str(fila.get("metricas_procesamiento_json", "")) or "{}")
            except (TypeError, ValueError):
                met = {}
            met.setdefault("resoluciones_convergentes", [])
            existentes = {(r.get("campo"), r.get("valor_ocr")) for r in met["resoluciones_convergentes"]}
            for r in delta["resoluciones"]:
                if (r.get("campo"), r.get("valor_ocr")) not in existentes:
                    met["resoluciones_convergentes"].append(r)
            fila["metricas_procesamiento_json"] = json.dumps(met, ensure_ascii=False, sort_keys=True)
        cambios = {k: v for k, v in fila.items() if fila_antes.get(k) != v}
        if cambios:
            deltas[str(fila.get("archivo", ""))] = cambios
            resumen["filas_convergidas"] = int(resumen["filas_convergidas"]) + 1
            resumen["resoluciones"].extend(delta["resoluciones"])
            resumen["contradicciones"].extend(delta["contradicciones"])

    if deltas:
        with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
            with ruta.open("r", newline="", encoding="utf-8-sig") as archivo:
                frescas = list(csv.DictReader(archivo, delimiter=";"))
            por_archivo = {f.get("archivo", ""): f for f in frescas}
            for archivo_id, cambios in deltas.items():
                objetivo = por_archivo.get(archivo_id)
                if objetivo is not None:
                    objetivo.update(cambios)
            temporal = ruta.with_suffix(ruta.suffix + ".conv.tmp")
            with temporal.open("w", newline="", encoding="utf-8-sig") as archivo:
                escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore")
                escritor.writeheader(); escritor.writerows(frescas)
            temporal.replace(ruta)
    return resumen


def _corroborar_obra_destino_confirmada(
    carpeta_catalogos: str | Path,
    *,
    cliente_texto: str,
    rut_cliente: str,
    obra_documental: str,
    identidad_cliente_corroborada: bool,
    direccion_documental: str = "",
) -> object | None:
    """Consulta read-only una obra confirmada; ante cualquier duda, se abstiene.

    Bloque DESTINOS INTERNOS V1 -- causa raíz real (caso 472593: la obra
    "EMPRESA CONST SIGRO", para PRODALAM SA, YA tiene DOS relaciones
    CONFIRMADAS por Javier -- guías históricas 464550 y 472227 -- ambas
    hacia el mismo lugar real (Avda Irarrázaval 5497, Ñuñoa), sólo que
    quedaron como dos `Destino` de texto ligeramente distinto -- mismo
    patrón ya documentado y resuelto para AUSIN SAN BERNARDO, ver
    `decisiones_pendientes.py`). `resolver_obra_destino_confirmada`
    exige EXACTAMENTE una relación confirmada -- ante DOS (evidencia
    REDUNDANTE, nunca una contradicción real) devuelve `None` como si no
    hubiera ninguna, y 472593 escalaba a B1/Internet por algo que Javier
    ya había confirmado dos veces. Mismo fix ya aplicado en
    `decisiones_pendientes.py` (Bloque REGENERACIÓN B1): si la búsqueda
    estricta no resuelve, se prueba `listar_destinos_confirmados_para_
    obra` (sin exigir unicidad) y se acepta si la dirección documental
    coincide LITERALMENTE (normalizada, nunca fuzzy) con CUALQUIERA de
    los destinos confirmados -- nunca "el primero" ni "el más nuevo"."""
    obra = str(obra_documental or "").strip()
    if obra in {"", "No encontrado"}:
        return None
    obra = normalizar_nombre_societario(obra).valor_normalizado
    carpeta = Path(carpeta_catalogos)
    try:
        cliente_id = _resolver_cliente_id_corroborado(
            carpeta,
            cliente_texto=cliente_texto,
            rut_cliente=rut_cliente,
            identidad_cliente_corroborada=identidad_cliente_corroborada,
        )
        if cliente_id is None:
            return None
        catalogo_obras = CatalogoObrasDestinos(
            ruta=carpeta / "obras_destinos.json",
            ruta_clientes=carpeta / "clientes.json",
            ruta_destinos=carpeta / "destinos_maestros.json",
        )
        # Un fragmento terminal ("... E") no se puede confirmar sólo porque
        # una observación histórica acabó registrada con el mismo fragmento.
        # Antes de consultar relaciones se busca, únicamente para ese caso,
        # un canónico completo y único del mismo cliente. Nunca se inventa el
        # resto del nombre ni se usa una coincidencia fuzzy.
        direccion = str(direccion_documental or "").strip()
        # Un alias documental exacto + una dirección literal confirmada es
        # evidencia suficiente aun si el alias termina en una sola letra. La
        # lista exige una obra global única y el bucle nunca elige un destino
        # por nombre solo ni por similitud.
        if direccion not in {"", "No encontrado"} and nombre_obra_documental_parece_incompleto(obra):
            texto_documental = normalizar_nombre_destino(direccion)
            for destino in catalogo_obras.listar_destinos_confirmados_para_obra(nombre_obra=obra):
                calle = normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion))
                if calle and direccion_confirmada_coincide(calle, texto_documental):
                    return destino
        obra_a_corroborar = obra
        if nombre_obra_documental_parece_incompleto(obra):
            candidatas = tuple(
                candidata for candidata in catalogo_obras.listar_obras()
                if candidata.cliente_id == cliente_id
                and candidata.estado == "CONFIRMADA"
                and candidata.estado_vigencia == "ACTIVO"
                and not nombre_obra_documental_parece_incompleto(candidata.nombre_canonico)
            )
            candidata = resolver_obra_por_prefijo_documental_confirmado(
                nombre_documental=obra,
                obras_confirmadas_mismo_cliente=candidatas,
            )
            if candidata is None:
                return None
            obra_a_corroborar = candidata.nombre_canonico

        resolucion = catalogo_obras.resolver_obra_destino_confirmada(
            cliente_id=cliente_id,
            nombre_obra=obra_a_corroborar,
        )
        if resolucion is not None:
            return resolucion
        if direccion in {"", "No encontrado"}:
            return None
        texto_documental = normalizar_nombre_destino(direccion)
        destinos_confirmados_obra = catalogo_obras.listar_destinos_confirmados_para_obra(
            nombre_obra=obra_a_corroborar,
        )
        for destino in destinos_confirmados_obra:
            calle = normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion))
            if calle and direccion_confirmada_coincide(calle, texto_documental):
                return destino
        if obra_a_corroborar != obra:
            return None
        # Caso real 475603: "INMOB CASA HELSINS", recortado por el borde
        # del campo, sólo identifica a la obra confirmada del mismo cliente
        # si el destino confirmado de esa obra está en este documento.
        candidata = resolver_obra_por_recorte_corroborado_por_destino(
            nombre_documental=obra, direccion_documental=direccion,
            obras_confirmadas_mismo_cliente=tuple(
                candidata for candidata in catalogo_obras.listar_obras()
                if candidata.cliente_id == cliente_id
                and candidata.estado == "CONFIRMADA"
                and candidata.estado_vigencia == "ACTIVO"
            ),
            destinos_confirmados_de_obra=lambda o: catalogo_obras.listar_destinos_confirmados_para_obra(
                nombre_obra=o.nombre_canonico
            ),
        )
        if candidata is None:
            return None
        resolucion = catalogo_obras.resolver_obra_destino_confirmada(
            cliente_id=cliente_id, nombre_obra=candidata.nombre_canonico,
        )
        if resolucion is not None:
            return resolucion
        for destino in catalogo_obras.listar_destinos_confirmados_para_obra(nombre_obra=candidata.nombre_canonico):
            calle = normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion))
            if calle and direccion_confirmada_coincide(calle, texto_documental):
                return destino
        return None
    except (OSError, ValueError, ErrorCatalogoObrasDestinos):
        return None


def _obra_confirmada_en_catalogo(
    carpeta_catalogos: str | Path, *, obra_documental: str,
    cliente_texto: str = "", rut_cliente: str = "", identidad_cliente_corroborada: bool = False,
) -> bool:
    """Reconoce la identidad de una obra sin afirmar una dirección nueva.

    Una obra confirmada con al menos una relación vigente conocida demuestra
    que su nombre no es una entidad desconocida. No implica que el destino
    documental actual coincida con ninguno de sus destinos históricos.
    """
    return bool(_destinos_relacion_confirmada_para_obra(
        carpeta_catalogos, obra_documental=obra_documental, cliente_texto=cliente_texto,
        rut_cliente=rut_cliente, identidad_cliente_corroborada=identidad_cliente_corroborada,
    ))


def _destinos_relacion_confirmada_para_obra(
    carpeta_catalogos: str | Path, *, obra_documental: str,
    cliente_texto: str = "", rut_cliente: str = "", identidad_cliente_corroborada: bool = False,
) -> list:
    """Destinos con relación obra->destino CONFIRMADA de la obra documental
    (o de su canónico único si el nombre leído es un fragmento). Read-only;
    ante error, ambigüedad de obra o ausencia, lista vacía. Caso real
    475176: el ruteo del primer pase los consulta antes de geocodificar
    (ver `destino_por_relacion_confirmada`)."""
    obra = str(obra_documental or "").strip()
    if obra in {"", "No encontrado"}:
        return []
    carpeta = Path(carpeta_catalogos)
    try:
        catalogo = CatalogoObrasDestinos(
            ruta=carpeta / "obras_destinos.json",
            ruta_clientes=carpeta / "clientes.json",
            ruta_destinos=carpeta / "destinos_maestros.json",
        )
        if nombre_obra_documental_parece_incompleto(obra):
            cliente_id = _resolver_cliente_id_corroborado(
                carpeta,
                cliente_texto=cliente_texto,
                rut_cliente=rut_cliente,
                identidad_cliente_corroborada=identidad_cliente_corroborada,
            )
            if cliente_id is None:
                return []
            candidatas = tuple(
                candidata for candidata in catalogo.listar_obras()
                if candidata.cliente_id == cliente_id
                and candidata.estado == "CONFIRMADA"
                and candidata.estado_vigencia == "ACTIVO"
                and not nombre_obra_documental_parece_incompleto(candidata.nombre_canonico)
            )
            candidata = resolver_obra_por_prefijo_documental_confirmado(
                nombre_documental=obra,
                obras_confirmadas_mismo_cliente=candidatas,
            )
            if candidata is None:
                return []
            obra = candidata.nombre_canonico
        return list(catalogo.listar_destinos_confirmados_para_obra(nombre_obra=obra))
    except (OSError, ValueError, ErrorCatalogoObrasDestinos):
        return []


def _destinos_confirmados_cliente_sin_obra(
    carpeta_catalogos: str | Path, *, obra_documental: str,
    cliente_texto: str = "", rut_cliente: str = "", identidad_cliente_corroborada: bool = False,
) -> list:
    """Caso real 482402: sin obra leída no hay relación obra->destino que
    consultar, pero el cliente sí está identificado (RUT o identidad
    corroborada). Sus destinos CONFIRMADOS y ACTIVOS -- propios del maestro
    o de sus obras CONFIRMADAS -- son los candidatos para el DESPACHAR A
    (`destino_por_relacion_confirmada` exige una sola coincidencia y la
    comuna). Sólo para ruteo: nunca identifica ni confirma la obra. Vacío
    si hay obra, si el cliente no se resuelve sin ambigüedad o ante error."""
    if str(obra_documental or "").strip() not in {"", "No encontrado"}:
        return []
    carpeta = Path(carpeta_catalogos)
    try:
        cliente_id = _resolver_cliente_id_corroborado(
            carpeta, cliente_texto=cliente_texto, rut_cliente=rut_cliente,
            identidad_cliente_corroborada=identidad_cliente_corroborada,
        )
        if cliente_id is None:
            return []
        from atlas_core.catalogo_destinos import (
            CatalogoDestinos, EstadoCalidadDestino, EstadoVigenciaDestino,
        )
        catalogo = CatalogoObrasDestinos(
            ruta=carpeta / "obras_destinos.json",
            ruta_clientes=carpeta / "clientes.json",
            ruta_destinos=carpeta / "destinos_maestros.json",
        )
        destinos = {
            d.destino_id: d
            for d in CatalogoDestinos(carpeta / "destinos_maestros.json", ruta_clientes=carpeta / "clientes.json").listar()
            if d.cliente_id == cliente_id
            and d.estado_calidad == EstadoCalidadDestino.CONFIRMADO.value
            and d.estado_vigencia == EstadoVigenciaDestino.ACTIVO.value
        }
        for obra in catalogo.listar_obras():
            if obra.cliente_id == cliente_id and obra.estado == "CONFIRMADA" and obra.estado_vigencia == "ACTIVO":
                for destino in catalogo.listar_destinos_confirmados_para_obra(nombre_obra=obra.nombre_canonico):
                    destinos.setdefault(destino.destino_id, destino)
        return list(destinos.values())
    except (OSError, ValueError, ErrorCatalogoObrasDestinos):
        return []


def _revalidar_contaminacion_destino_final(
    motivos: list[str], resultado_entrega: Mapping[str, object], *, destino_lineal: str = "",
) -> None:
    """Retira contaminación resuelta por geometría o destino geocodificado convergente."""
    motivo = MotivoRevisionDocumento.DESTINO_CONTAMINADO_POR_OTRA_SECCION.value
    if motivo not in motivos:
        return
    destino = str(resultado_entrega.get("despachar_a_crudo", "")).strip()
    if (
        destino and destino_lineal and destino != destino_lineal
        and evaluar_credibilidad_direccion(destino_lineal).nivel == NivelCredibilidad.INVALIDO
        and evaluar_credibilidad_direccion(destino).nivel == NivelCredibilidad.CONFIABLE
    ):
        motivos.remove(motivo)
        return
    direccion = str(resultado_entrega.get("direccion_entrega", "")).strip()
    ambos_confiables = all(
        evaluar_credibilidad_direccion(valor).nivel == NivelCredibilidad.CONFIABLE
        for valor in (destino, direccion)
    )
    convergen = bool(destino and direccion) and (
        normalizar_nombre_destino(destino) == normalizar_nombre_destino(direccion)
    )
    if ambos_confiables and convergen:
        motivos.remove(motivo)


def _corroborar_destino_historico_repetido(
    carpeta_catalogos: str | Path, *, cliente_id: str, textos: Iterable[str],
) -> dict[str, object] | None:
    """Corrobora por identidad exacta + dirección repetida; una observación aislada no basta."""
    ruta = Path(carpeta_catalogos) / "destinos_maestros.json"
    try:
        contenido = json.loads(ruta.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return None
    texto = _normalizar(" ".join(str(t) for t in textos))
    candidatos = []
    for destino in contenido.get("destinos", []):
        if destino.get("cliente_id") != cliente_id or destino.get("estado_vigencia") != "ACTIVO":
            continue
        nombre = _normalizar(destino.get("nombre_destino", ""))
        observacion = _normalizar(destino.get("observacion", ""))
        repeticion = re.search(r"\b(\d+)\s+VIAJES?\b", observacion)
        if nombre and nombre in texto and repeticion and int(repeticion.group(1)) >= 2:
            candidatos.append(destino)
    if len(candidatos) != 1:
        return None
    return {
        "destino_id": candidatos[0].get("destino_id", ""),
        "fuente": "DESTINO_HISTORICO_REPETIDO",
        "viajes_historicos": int(re.search(r"\b(\d+)\s+VIAJES?\b", _normalizar(candidatos[0]["observacion"])).group(1)),
    }


# GEOGRAFÍA 3 -- la base territorial INE v3 se carga UNA vez por proceso:
# la validación de `cargar_base_geografica_local_ine` (`disponible()` ->
# `COUNT(*)` sobre ~1.5M filas) no debe repetirse por documento. Se
# invalida sola si el archivo cambia de fecha/tamaño (re-provisión).
_BASE_INE_MEMO: dict[str, object] = {}


def _base_geografica_ine_memoizada():
    """Devuelve la base INE v3 lista para el primer pase, o ``None`` si no
    está provisionada / no es v3 / está vacía (mismo guardián que la
    revalidación retroactiva). Nunca lanza."""
    try:
        from atlas_core.geografia.base_local import (
            cargar_base_geografica_local_ine,
            ruta_base_ine_predeterminada,
        )

        ruta = ruta_base_ine_predeterminada()
        firma = (
            (str(ruta), ruta.stat().st_mtime, ruta.stat().st_size)
            if ruta.exists() else (str(ruta), 0, 0)
        )
    except (OSError, ImportError):
        return _BASE_INE_MEMO.get("base")
    if _BASE_INE_MEMO.get("firma") != firma:
        _BASE_INE_MEMO["firma"] = firma
        try:
            _BASE_INE_MEMO["base"] = cargar_base_geografica_local_ine()
        except Exception:  # nunca tumba el procesamiento
            _BASE_INE_MEMO["base"] = None
    return _BASE_INE_MEMO.get("base")


def _reconciliar_patentes_por_asignacion(
    datos: dict, carpeta_catalogos: Path | str, vehiculos_homologables, *, con_problema: bool,
) -> dict[str, object] | None:
    """Aplica `reconciliar_patentes_por_asignacion_chofer` sobre `datos` y
    devuelve la traza (valores OCR originales incluidos) para las métricas.
    Sin cambio: traza sólo si la lectura tenía un problema que explicar."""
    tracto_ocr = str(datos.get("patente del tracto", "No encontrado"))
    carro_ocr = str(datos.get("patente del carro", "No encontrado"))
    choferes = cargar_catalogo_json(Path(carpeta_catalogos) / "choferes.json")
    reconciliacion = reconciliar_patentes_por_asignacion_chofer(
        nombre_documental=str(datos.get("chofer", "")), rut_documental=str(datos.get("RUT del chofer", "")),
        patente_tracto=tracto_ocr, patente_carro=carro_ocr, choferes=choferes, vehiculos=vehiculos_homologables,
    )
    ausente = {"", "No encontrado"}
    if reconciliacion.resultado == RESULTADO_RESUELTO:
        datos["patente del tracto"] = reconciliacion.patente_tracto
        datos["patente del carro"] = reconciliacion.patente_carro
        logger.info("patentes reconciliadas por asignacion confirmada: %s/%s -> %s/%s",
                    tracto_ocr, carro_ocr, reconciliacion.patente_tracto, reconciliacion.patente_carro)
    elif not (con_problema or tracto_ocr.strip() in ausente or carro_ocr.strip() in ausente):
        return None
    return {
        "metodo": "ASIGNACION_CHOFER_VEHICULO", "resultado": reconciliacion.resultado,
        "valor_ocr": {"patente_tracto": tracto_ocr, "patente_rampla": carro_ocr},
        "valor_aplicado": ({"patente_tracto": reconciliacion.patente_tracto,
                            "patente_rampla": reconciliacion.patente_carro}
                           if reconciliacion.resultado == RESULTADO_RESUELTO else None),
        "explicacion": reconciliacion.explicacion,
    }


@_en_etapa('extraccion.documental')
def procesar_archivo(
    ruta: Path,
    lector_ocr: object = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    proveedor: object = None,
    carpeta_catalogos: str | Path | None = None,
    proveedor_rutas: object = None,
    proveedor_geocodificacion_fallback: object = None,
    pais_operacion: str = PAIS_OPERACION_PREDETERMINADO,
    recolector_decisiones: Callable[[list[dict[str, object]]], None] | None = None,
    servicio_telemetria: object = None,
    planta_origen_informada: str | None = None,
    directorio_trazas_ocr: str | Path | None = None,
    directorio_orientacion: str | Path | None = None,
    referencia_imagen_traza: str | None = None,
    reloj: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> dict[str, str]:
    """Procesa una guía reutilizando el OCR y extractor actuales.

    `reloj` (Bloque P0 CASO B -- "ingresadas hoy", opcional, inyectable
    en pruebas -- por defecto `datetime.now(timezone.utc)`, comportamiento
    real de siempre): instante REAL en que ESTE documento se procesa,
    persistido en `fecha_ingesta_utc` -- nunca la fecha documental
    (`fecha`, un campo OCR distinto). Se estampa UNA sola vez, aquí, por
    documento -- ningún `revalidar_*_sin_ocr` posterior lo conoce ni lo
    recalcula, así que sobrevive intacto a cualquier revalidación
    (reescriben la fila completa a partir del dict ya existente, nunca
    limpian una clave que no reconocen).

    `servicio_telemetria` (Bloque TELEMETRÍA T2, opcional --
    `atlas_core.telemetria.servicio.ServicioTelemetria`): sin esto (por
    defecto), el documento se procesa exactamente igual que antes de este
    bloque -- telemetría es puramente opt-in, nunca automática por
    defecto ni obligatoria. Con un servicio conectado, se consulta SOLO
    cuando aporta valor real (planta sin determinar, o destino con
    ambigüedad real de geocodificación) -- nunca "para todo" (ver Fase I,
    política de eficiencia).

    `proveedor` (ProveedorOCR, opcional) permite usar cualquier motor OCR
    que cumpla el contrato de atlas_core.ocr_provider en vez de EasyOCR
    directo. Si no se entrega, el comportamiento es idéntico al anterior
    (EasyOCR vía `lector_ocr`) — no hay cambio de comportamiento por
    defecto.

    `proveedor_rutas` (Bloque E2E R1, opcional): objeto con el contrato de
    `atlas_core.rutas.proveedor.ProveedorRutas` (p. ej.
    `OpenRouteService()`) usado para geocodificar `DESPACHAR A` y calcular
    la ruta planta->entrega (`driving-hgv`). Sin `carpeta_catalogos` no se
    intenta nada de esto (no hay catálogo de plantas que resolver contra);
    con `carpeta_catalogos` pero sin `proveedor_rutas`, se construye un
    `OpenRouteService()` por defecto (lee `OPENROUTESERVICE_API_KEY` del
    entorno; sin credencial, se abstiene con motivo explícito -- nunca
    lanza). Este módulo nunca decide *cuál* proveedor de rutas usar salvo
    ese valor por defecto explícito y sustituible -- ver límites
    multiempresa en el bloque E2E R1.

    `planta_origen_informada` (Bloque ORIGEN OPERACIONAL V2, opcional):
    código de planta que Mobile informó al capturar la foto (ver
    `atlas_core.mobile.PLANTAS_ORIGEN_MOBILE`) -- se fusiona con el
    encabezado documental y la regla de compatibilidad planta<->categoría
    configurada (ver `atlas_core.rutas.origen_evidencia`) en vez de dejar
    que el encabezado societario lo sustituya sin más. Sin este valor
    (Desktop/procesamiento por lote, sin Mobile), comportamiento IDÉNTICO
    a antes de este bloque.

    `directorio_trazas_ocr` (opt-in desde `procesar_carpeta`) persiste una
    evidencia JSON lateral usando sólo el OCR que este documento ya leyó.
    La escritura es best-effort: su falla se registra y nunca altera los
    campos extraídos ni interrumpe el procesamiento."""
    # `leer_texto_imagen`/`leer_bloques_imagen`/`_leer_fecha_focal`/
    # `_leer_transporte_focal`/`ALLOWLIST_*` se resuelven como nombres de
    # MÓDULO (definidos arriba, envoltorios con import diferido de
    # `atlas_core.ocr`) -- nunca un import local aquí, que crearía una
    # variable de función y rompería los tests que los parchean vía
    # `monkeypatch.setattr(procesamiento_masivo, "leer_texto_imagen", ...)`.
    inicio_documento = time.perf_counter()

    def _leer_bloques_de(ruta_imagen) -> list:
        if proveedor is not None:
            return proveedor.leer_bloques(ruta_imagen)
        return leer_bloques_imagen(ruta_imagen, lector=lector_ocr)

    inicio_ocr = time.perf_counter()
    # Bloque ORIENTACIÓN DOCUMENTAL (caso real 480603/480604): TODA lectura
    # OCR de este documento (texto, bloques y focal) usa la MISMA imagen
    # -- la original o su copia girada -- para que la geometría etiqueta->
    # valor sea coherente. `ruta` sigue siendo la identidad/evidencia
    # (el original nunca se toca). Con catálogos (operación real: Desktop,
    # Mobile, reparadores) la versión girada y su registro auditable quedan
    # persistidos en `<raiz_atlas>/operacion/evidencia_orientada` -- misma
    # raíz derivada que la caché de geocodificación. Una página PDF con
    # texto embebido no se evalúa: sus líneas no salen de los píxeles.
    orientacion = None
    try:
        if not isinstance(proveedor, ProveedorPaginaPdf):
            contexto_traza = _CONTEXTO_TRAZA_OCR.get()
            orientacion = normalizar_orientacion(
                Path(ruta), _leer_bloques_de,
                directorio_persistencia=(
                    Path(directorio_orientacion)
                    if directorio_orientacion is not None
                    else (directorio_orientacion_para_raiz(Path(carpeta_catalogos).parent)
                          if carpeta_catalogos is not None else None)
                ),
                referencia=referencia_imagen_traza or (contexto_traza[1] if contexto_traza else None),
            )
            weakref.finalize(orientacion, orientacion.limpiar)
    except Exception as exc:
        logger.warning("Normalización de orientación omitida: %s: %s", type(exc).__name__, exc)
    ruta_ocr = orientacion.ruta_ocr if orientacion is not None else ruta
    bloques_ya_leidos = orientacion.bloques if orientacion is not None else None

    def _leer_texto() -> list[str]:
        if proveedor is not None:
            return proveedor.leer_texto(ruta_ocr)
        return leer_texto_imagen(ruta_ocr, lector=lector_ocr)

    def _leer_bloques() -> list:
        nonlocal bloques_ya_leidos
        if bloques_ya_leidos is not None:
            bloques, bloques_ya_leidos = bloques_ya_leidos, None
            return bloques
        return _leer_bloques_de(ruta_ocr)

    def _leer_focal(caja, allowlist: str, funcion_easyocr) -> dict:
        if proveedor is not None:
            return proveedor.leer_focal(ruta_ocr, caja, allowlist=allowlist)
        return funcion_easyocr(ruta_ocr, caja, lector=lector_ocr)

    try:
        textos = _leer_texto()
    except Exception as exc:
        # Bloque P2 -- BLOQUEO REAL DE PROCESAMIENTO DESKTOP: si el OCR (una
        # dependencia externa: proceso worker aislado / hardware / SO) falla
        # o se cuelga y agota su propio timeout, este documento se marca
        # como error de la etapa OCR (con cuánto tiempo llevaba) en vez de
        # dejar que la excepción llegue muda -- `procesar_carpeta` la
        # captura por documento y sigue con el resto del lote, nunca
        # inventa datos ni salta el documento en silencio.
        duracion = time.perf_counter() - inicio_ocr
        raise RuntimeError(
            f"OCR: {type(exc).__name__}: {exc} (tras {duracion:.1f}s)"
        ) from exc
    fin_ocr = time.perf_counter()
    datos = (
        extraer_datos(textos, carpeta_catalogos)
        if carpeta_catalogos is not None
        else extraer_datos(textos)
    )
    # P0 patentes por asignación vigente: la lectura OCR de las patentes se
    # guarda ANTES de cualquier sustitución (geometría, homologación,
    # reubicación o asignación) y se persiste en métricas si cambió.
    patentes_ocr_leidas = {
        "patente_tracto": str(datos.get("patente del tracto", "No encontrado")),
        "patente_rampla": str(datos.get("patente del carro", "No encontrado")),
    }
    fin_extraccion = time.perf_counter()
    comprobante = extraer_comprobante_pesaje_aza(textos)
    if comprobante is not None:
        # Un certificado de pesaje no es una guía: no debe entrar a las
        # validaciones de transporte/destino ni producir una fila operacional.
        metricas = {
            "ocr_seg": round(fin_ocr - inicio_ocr, 4),
            "extraccion_parsing_seg": round(fin_extraccion - fin_ocr, 4),
            "tipo_documental": TIPO_DOCUMENTAL_COMPROBANTE_PESAJE,
        }
        if orientacion is not None and orientacion.diagnostico:
            metricas["orientacion_documental"] = orientacion.diagnostico
        return {
            "tipo_documental": TIPO_DOCUMENTAL_COMPROBANTE_PESAJE,
            "comprobante_pesaje": comprobante,
            "numero_guia": "No encontrado", "numero_transporte": "No encontrado",
            "fecha": comprobante["fecha"], "chofer": comprobante["chofer"],
            "rut_chofer": comprobante["rut_chofer"], "cliente": "No encontrado",
            "obra_destino": "No encontrado", "patente_tracto": comprobante["patente"],
            "patente_rampla": "No encontrado", "descripcion_material": "",
            "tipo_carga": "NO DETERMINADO", "indicador_revision": "OK",
            "motivos_revision_documento": "", "metodos_recuperacion_documento": "COMPROBANTE_PESAJE_AZA",
            "estado_documental": "OK", "estado_operacional": "OK",
            "metricas_procesamiento_json": json.dumps(metricas, ensure_ascii=False, sort_keys=True),
            "resultado_atlas_ia_json": "", "evidencia_documentos_relacionados": "",
            "senal_calidad_captura": "", "peso_kg": comprobante["peso_neto_kg"],
            "hora_entrada_aza": "No encontrado", "hora_salida_aza": "No encontrado",
            "permanencia_minutos": "No encontrado", "despachar_a_crudo": "",
            "direccion_entrega": "", "localidad_entrega": "", "region_entrega": "",
            "estado_entrega": "NO_APLICA", "planta_origen_id": "",
            "planta_origen_nombre": comprobante["planta"], "origen_determinado_por": "COMPROBANTE_PESAJE",
            "evidencia_origen": "DOCUMENTAL", "distancia_km": "", "duracion_min": "",
            "proveedor_ruta": "", "estado_ruta": "NO_APLICA", "motivo_ruta": "",
        }
    # Bloque ESTADOS S2: `metodos_documento` es puramente informativo
    # (trazabilidad). `campos_geometricos_sin_corroborar` acumula qué
    # campos de identidad se recuperaron por geometría en ESTE documento
    # -- se resuelve más abajo, después de conocer el estado final de
    # RUT/homologación, si cada uno quedó corroborado o no.
    metodos_documento: set[str] = set()
    motivos_documento: list[str] = []

    def _motivo(motivo: MotivoRevisionDocumento) -> None:
        if motivo.value not in motivos_documento:
            motivos_documento.append(motivo.value)

    campos_geometricos_sin_corroborar: set[str] = set()
    cliente_corroborado_n1 = False
    obra_destino_corroborada = None
    destinos_relacion_obra: list = []
    chofer_geometrico = False
    patentes_geometricas_sin_homologar: set[str] = set()
    reclasificacion_patentes: dict[str, str] | None = None
    identidad_cliente_cabecera: dict[str, object] | None = None
    recuperacion_cliente_documental: dict[str, object] | None = None
    bloques_guia = None
    estado_bloques_ocr = ESTADO_BLOQUES_NO_SOLICITADOS

    def _leer_bloques_con_estado() -> list | None:
        """Reutiliza la lectura existente y deja su disponibilidad auditable."""
        nonlocal estado_bloques_ocr
        try:
            bloques = _leer_bloques()
        except Exception:
            estado_bloques_ocr = ESTADO_BLOQUES_NO_DISPONIBLES
            raise
        if bloques is None:
            estado_bloques_ocr = ESTADO_BLOQUES_NO_DISPONIBLES
            return None
        estado_bloques_ocr = ESTADO_BLOQUES_DISPONIBLES
        return bloques

    def _despachar_a_documental_temprano() -> str:
        """DESPACHAR A para corroborar obra/convergencia antes del ruteo.
        Caso real 475603: si la lectura lineal está contaminada (fecha, RUT,
        etiqueta), se usa la misma selección geométrica que el ruteo, que de
        todos modos leerá los bloques más adelante."""
        nonlocal bloques_guia
        lineal = (extraer_identificadores_destino(textos).despachar_a or "").strip()
        if not motivo_destino_documental_no_confiable(lineal):
            return lineal
        try:
            if bloques_guia is None:
                bloques_guia = _leer_bloques_con_estado()
            return despachar_a_documental(textos, bloques_guia, chofer_resuelto=str(datos.get("chofer") or ""))
        except Exception:
            return lineal

    codigo_destinatario_lineal = re.sub(
        r"[^A-Z0-9]", "", str(datos.get("cod destinatario") or "").upper()
    )
    codigo_destinatario_sospechoso = (
        not re.fullmatch(r"[A-Z0-9]{4,15}", codigo_destinatario_lineal or "")
        or not any(caracter.isdigit() for caracter in codigo_destinatario_lineal)
    )
    campos_ausentes = any(
        datos.get(campo) in {None, "", "No encontrado"}
        for campo in (
            "cliente", "obra destino", "número de transporte",
            "patente del tracto", "patente del carro", "RUT del cliente",
            "RUT del chofer",
            # Bloque FIX EXTRACCIÓN numero_guia -- caso real 472624: sin
            # este campo en el disparador, un documento donde SÓLO falla
            # el patrón textual de `buscar_numero_guia` (los demás campos
            # ya vienen completos) nunca activaba la lectura de bloques
            # geométricos (`bloques_guia`, abajo) y el fallback nuevo
            # jamás llegaba a intentarse.
            "número de guía",
        )
    ) or datos.get("chofer") in {None, "", "No encontrado"} or _chofer_lineal_contaminado(datos.get("chofer")) \
        or codigo_destinatario_sospechoso
    if campos_ausentes:
        # Hallazgo REVISIÓN DE ATLAS (clase EXTRACCIÓN/CORROBORACIÓN, caso
        # real 472624 -- RUT del cliente): antes, los ~6 intentos de
        # recuperación geométrica de abajo (cliente/obra destino, RUT
        # cliente, chofer, RUT chofer, transporte, patentes) compartían UN
        # solo try/except -- cada uno ya es independiente y se abstiene
        # solo ante ambigüedad (nunca inventa), pero una excepción en
        # CUALQUIERA de ellos (p. ej. asociación geométrica de cliente/obra
        # destino) abortaba el bloque completo y silenciaba TODOS los
        # demás, incluso los que nada tenían que ver con la causa del
        # fallo. `_extraer_rut_cliente_geometrico` ya localiza
        # correctamente el RUT en la zona SEÑOR(ES)/R.U.T. cuando se lo
        # invoca solo -- el síntoma real era que a veces nunca llegaba a
        # intentarlo. Ahora cada intento tiene su propio try/except: un
        # fallo en uno nunca vuelve a impedir que los demás, totalmente
        # independientes, se ejecuten.
        try:
            bloques_guia = _leer_bloques_con_estado()
        except Exception as exc:
            logger.warning("Lectura de bloques geométricos omitida: %s: %s", type(exc).__name__, exc)
            bloques_guia = None

        if bloques_guia is not None:
            # Hallazgo Codex (2da ronda, Revisión de Atlas) -- el aislamiento
            # anterior seguía incompleto: `_extraer_asociaciones_geometricas`
            # y `_extraer_identidad_cliente_recortada_geometrica` compartían
            # un mismo try/except -- si `asociaciones` ya se había obtenido
            # con éxito pero la identidad recortada fallaba DESPUÉS, la
            # excepción cortaba antes de llegar al `for campo in (...)` que
            # aplica esas asociaciones ya válidas, descartándolas sin
            # necesidad. Cada paso independiente tiene ahora su propio
            # try/except, y la aplicación de `asociaciones` corre SIEMPRE
            # (con `asociaciones = {}` -- abstención segura -- si ni
            # siquiera esa primera extracción tuvo éxito), nunca condicionada
            # a que un paso opcional posterior también haya funcionado.
            try:
                asociaciones = _extraer_asociaciones_geometricas(bloques_guia)
            except Exception as exc:
                logger.warning(
                    "Asociación geométrica cliente/obra destino omitida: %s: %s", type(exc).__name__, exc
                )
                asociaciones = {}

            if datos.get("cliente") in {None, "", "No encontrado"}:
                try:
                    identidad_recortada = _extraer_identidad_cliente_recortada_geometrica(
                        bloques_guia
                    )
                    if identidad_recortada:
                        asociaciones["cliente"] = identidad_recortada["cliente"]
                        if datos.get("RUT del cliente") in {None, "", "No encontrado"}:
                            datos["RUT del cliente"] = identidad_recortada["rut"]
                        metodos_documento.add(MetodoObtencionDocumento.GEOMETRICO.value)
                except Exception as exc:
                    logger.warning(
                        "Identidad de cliente recortada geométrica omitida: %s: %s", type(exc).__name__, exc
                    )

            for campo in ("cliente", "obra destino"):
                valor_actual = datos.get(campo)
                valor_geometrico = asociaciones.get(campo)
                # Una asociación etiqueta-valor no ambigua es evidencia más
                # fuerte que la secuencia lineal del OCR.  Antes sólo se usaba
                # si el campo venía vacío: una captura contaminada por GIRO o
                # TELEFONO sobrevivía aunque el valor correcto estuviera
                # geométricamente identificado. Una cadena contaminada puede
                # seguir pareciendo un nombre creíble, por lo que esa señal no
                # es un guardarraíl suficiente: la asociación de una etiqueta
                # explícita gana siempre, salvo que el propio selector se haya
                # abstenido por ambigüedad.
                if valor_geometrico and valor_geometrico != valor_actual:
                    datos[campo] = valor_geometrico
                    metodos_documento.add(MetodoObtencionDocumento.GEOMETRICO.value)
                    campos_geometricos_sin_corroborar.add(campo)
                    logger.info("%s recuperado mediante asociacion-geometrica-conservadora-v1", campo)

            # COD DESTINATARIO es evidencia de obra, no identidad del
            # cliente. Su extracción lineal puede capturar una etiqueta de
            # columna vecina (p. ej. "DIRECCION"); si la misma guía ofrece
            # una asociación geométrica inequívoca, ésta es autoritativa.
            codigo_geometrico = asociaciones.get("cod destinatario")
            if codigo_geometrico:
                codigo_actual = str(datos.get("cod destinatario") or "").strip()
                codigo_actual_normalizado = re.sub(r"[^A-Z0-9]", "", codigo_actual.upper())
                if not re.fullmatch(r"[A-Z0-9]{4,15}", codigo_actual_normalizado) or not any(
                    caracter.isdigit() for caracter in codigo_actual_normalizado
                ):
                    datos["cod destinatario"] = codigo_geometrico
                    metodos_documento.add(MetodoObtencionDocumento.GEOMETRICO.value)
                    logger.info("cod destinatario recuperado mediante asociacion-geometrica-conservadora-v1")

            if datos.get("cliente") in {None, "", "No encontrado"}:
                # Caso real 475042: etiquetas SEÑOR(ES)/R.U.T./CÓDIGO CLIENTE
                # truncadas por el borde de la foto. Sólo se recoge la
                # evidencia; la identidad se decide contra el catálogo más
                # abajo (`_completar_cliente_ausente_por_cabecera_documental`).
                try:
                    identidad_cliente_cabecera = _extraer_identidad_cliente_cabecera_truncada(bloques_guia) or None
                except Exception as exc:
                    logger.warning(
                        "Cabecera documental de cliente omitida: %s: %s", type(exc).__name__, exc
                    )

            try:
                if datos.get("RUT del cliente") in {None, "", "No encontrado"}:
                    decision_rut_cliente = _extraer_rut_cliente_geometrico(bloques_guia)
                    if decision_rut_cliente.get("valor"):
                        datos["RUT del cliente"] = decision_rut_cliente["valor"]
                        metodos_documento.add(MetodoObtencionDocumento.GEOMETRICO.value)
                        logger.info("RUT del cliente recuperado mediante rut-cliente-geometrico-conservador-v1")
            except Exception as exc:
                logger.warning("RUT del cliente geométrico omitido: %s: %s", type(exc).__name__, exc)

            try:
                if datos.get("número de guía") in {None, "", "No encontrado"}:
                    decision_numero_guia = _extraer_numero_guia_geometrico(bloques_guia)
                    if decision_numero_guia.get("valor"):
                        datos["número de guía"] = decision_numero_guia["valor"]
                        metodos_documento.add(MetodoObtencionDocumento.GEOMETRICO.value)
                        logger.info("número de guía recuperado mediante numero-guia-geometrico-conservador-v1")
            except Exception as exc:
                logger.warning("Número de guía geométrico omitido: %s: %s", type(exc).__name__, exc)

            try:
                chofer_actual = datos.get("chofer", "No encontrado")
                if chofer_actual in {None, "", "No encontrado"} or _chofer_lineal_contaminado(chofer_actual):
                    decision_chofer = _extraer_chofer_geometrico(bloques_guia)
                    if decision_chofer.get("valor"):
                        datos["chofer"] = decision_chofer["valor"]
                        metodos_documento.add(MetodoObtencionDocumento.GEOMETRICO.value)
                        chofer_geometrico = True
                        logger.info("chofer recuperado mediante asociacion-geometrica-conservadora-v1")
            except Exception as exc:
                logger.warning("Chofer geométrico omitido: %s: %s", type(exc).__name__, exc)

            try:
                rut_chofer_actual = str(datos.get("RUT del chofer", "No encontrado"))
                if rut_chofer_actual in {"", "No encontrado"}:
                    decision_rut_chofer = _extraer_rut_chofer_geometrico(bloques_guia)
                    if decision_rut_chofer.get("valor"):
                        datos["RUT del chofer"] = decision_rut_chofer["valor"]
                        metodos_documento.add(MetodoObtencionDocumento.GEOMETRICO.value)
                        logger.info("rut_chofer recuperado mediante rut-chofer-geometrico-conservador-v1")
            except Exception as exc:
                logger.warning("RUT del chofer geométrico omitido: %s: %s", type(exc).__name__, exc)

            try:
                transporte_actual = str(datos.get("número de transporte", "No encontrado"))
                if not re.fullmatch(r"\d{10}", transporte_actual):
                    decision_transporte = _extraer_transporte_geometrico(
                        bloques_guia, incluir_traza=True
                    )
                    if decision_transporte.get("valor"):
                        requiere_focal = bool(decision_transporte.get("corregido")) or float(
                            decision_transporte.get("confianza", 0.0)
                        ) < 0.65
                        if requiere_focal:
                            evidencia_focal = _leer_focal(
                                decision_transporte["caja"], ALLOWLIST_TRANSPORTE, _leer_transporte_focal
                            )
                            consenso = _consensuar_transporte_focal(
                                evidencia_focal["lecturas"],
                                str(decision_transporte.get("texto_global", "")),
                            )
                            if consenso.get("valor"):
                                datos["número de transporte"] = consenso["valor"]
                                # Corroborado por diseño: _consensuar_transporte_focal
                                # exige >=2 lecturas focales concordantes con
                                # confianza suficiente (ver su propio umbral) --
                                # nunca acepta una lectura focal aislada. No
                                # requiere un motivo de revisión adicional.
                                metodos_documento.add(MetodoObtencionDocumento.CORREGIDO.value)
                                metodos_documento.add(MetodoObtencionDocumento.FOCAL.value)
                                logger.info("numero_transporte recuperado mediante consenso-focal-v1")
                        else:
                            datos["número de transporte"] = decision_transporte["valor"]
                            metodos_documento.add(MetodoObtencionDocumento.GEOMETRICO.value)
                            logger.info("numero_transporte recuperado mediante transporte-contextual-numerico-v1")
            except Exception as exc:
                logger.warning("Número de transporte geométrico omitido: %s: %s", type(exc).__name__, exc)

            try:
                patente_tracto_actual = str(datos.get("patente del tracto", "No encontrado"))
                patente_carro_actual = str(datos.get("patente del carro", "No encontrado"))
                if patente_tracto_actual == "No encontrado" or patente_carro_actual == "No encontrado":
                    decision_patentes = _extraer_patentes_geometrico(bloques_guia)
                    if patente_tracto_actual == "No encontrado" and decision_patentes.get("tracto"):
                        datos["patente del tracto"] = decision_patentes["tracto"]
                        metodos_documento.add(MetodoObtencionDocumento.GEOMETRICO.value)
                        patentes_geometricas_sin_homologar.add("patente del tracto")
                        logger.info("patente_tracto recuperado mediante patentes-geometrico-conservador-v1")
                    if patente_carro_actual == "No encontrado" and decision_patentes.get("carro"):
                        datos["patente del carro"] = decision_patentes["carro"]
                        metodos_documento.add(MetodoObtencionDocumento.GEOMETRICO.value)
                        patentes_geometricas_sin_homologar.add("patente del carro")
                        logger.info("patente_carro recuperado mediante patentes-geometrico-conservador-v1")
            except Exception as exc:
                logger.warning("Patentes geométricas omitidas: %s: %s", type(exc).__name__, exc)

    # Caso real 474708 -- el regex lineal "OBRA DESTINO (.+?) COD
    # DESTINATARIO" depende del orden de lectura del OCR: con la foto
    # inclinada, el valor de COMUNA quedó entre ambas etiquetas y se aceptó
    # como obra. Con bloques OCR disponibles SIN una lectura adicional (ya
    # leídos o entregados por la orientación), el bloque capturado se
    # atribuye a la etiqueta que lo precede en su fila; si no es OBRA
    # DESTINO, la captura lineal se descarta y sólo la reemplaza la
    # asociación geométrica de OBRA DESTINO cuando existe y no es ambigua.
    # Sin ella, la obra queda "No encontrado" (nunca la comuna).
    obra_lineal = str(datos.get("obra destino", "No encontrado")).strip()
    if (
        obra_lineal not in {"", "No encontrado"}
        and "obra destino" not in campos_geometricos_sin_corroborar
        and (bloques_guia is not None or bloques_ya_leidos is not None)
    ):
        try:
            if bloques_guia is None:
                bloques_guia = _leer_bloques_con_estado()
            propietaria = (
                etiqueta_propietaria_valor_encabezado(bloques_guia, obra_lineal)
                if bloques_guia is not None else None
            )
            if propietaria and propietaria != "OBRA DESTINO":
                obra_geometrica = _extraer_asociaciones_geometricas(bloques_guia).get("obra destino")
                if obra_geometrica and obra_geometrica != obra_lineal:
                    datos["obra destino"] = obra_geometrica
                    metodos_documento.add(MetodoObtencionDocumento.GEOMETRICO.value)
                    campos_geometricos_sin_corroborar.add("obra destino")
                else:
                    datos["obra destino"] = "No encontrado"
                logger.info(
                    "obra destino lineal descartada: el bloque pertenece a %s (geometría: %s)",
                    propietaria, obra_geometrica or "sin valor",
                )
        except Exception as exc:
            logger.warning("Validación geométrica de obra destino omitida: %s: %s", type(exc).__name__, exc)

    # Bloque ESTADOS S2.2 -- caso real guía 383295: `enriquecer_datos_con_catalogos`
    # puede reemplazar cliente/chofer/obra_destino contra los catálogos
    # maestros por una vía completamente distinta a la recuperación
    # geométrica (`_extraer_asociaciones_geometricas`), que hasta este
    # bloque no dejaba ningún rastro de método ni de motivo -- un
    # documento podía terminar "OK" con un dato introducido por catálogo
    # sin ninguna corroboración documental. Se compara antes/después para
    # detectar exactamente qué cambió cada campo.
    cliente_antes_catalogo = datos.get("cliente")
    chofer_antes_catalogo = datos.get("chofer")
    obra_destino_antes_catalogo = datos.get("obra destino")
    patentes_por_asignacion: dict[str, object] | None = None
    if carpeta_catalogos is not None:
        # La geometría puede recuperar valores después de la extracción lineal;
        # reaplicar la misma fuente al final conserva el nombre canónico.
        datos = enriquecer_datos_con_catalogos(datos, textos, carpeta_catalogos)
        recuperacion_cliente_documental = _completar_cliente_ausente_por_cabecera_documental(
            datos, identidad_cliente_cabecera, carpeta_catalogos
        )
        if recuperacion_cliente_documental is not None:
            metodos_documento.add(MetodoObtencionDocumento.GEOMETRICO.value)
            metodos_documento.add(
                MetodoObtencionDocumento.CATALOGO_RUT_CLIENTE.value
                if recuperacion_cliente_documental["via"] == "RUT"
                else MetodoObtencionDocumento.CATALOGO_CODIGO_CLIENTE.value
            )
            logger.info(
                "cliente ausente resuelto por cabecera documental via=%s corroboraciones=%s",
                recuperacion_cliente_documental["via"],
                recuperacion_cliente_documental["corroboraciones"],
            )
        elif _completar_cliente_ausente_por_rut_catalogado(datos, carpeta_catalogos):
            metodos_documento.add(MetodoObtencionDocumento.CATALOGO_RUT_CLIENTE.value)
            logger.info(
                "cliente ausente resuelto por RUT único contra cliente maestro CONFIRMADO/ACTIVO"
            )

        # P2: homologación conservadora de patentes contra el catálogo canónico
        # de vehículos. Se aplica después de la recuperación geométrica (P1) para
        # cubrir el valor final, sea cual sea su origen. Nunca inventa una
        # patente nueva; ver jerarquía en resolver_patente_canonica.
        # Cliente con texto OCR levemente corrompido: se consulta el catálogo
        # vigente y se corrige sólo cuando RUT documental y similitud nominal
        # alta convergen en el mismo cliente confirmado/activo. No aprende
        # aliases ni fuerza ambigüedades.
        try:
            clientes_vigentes = CatalogoClientes(Path(carpeta_catalogos) / "clientes.json").listar()
            cliente_documental = str(cliente_antes_catalogo or datos.get("cliente", "")).strip()
            identidad_contextual = resolver_identidad_cliente_contextual(
                nombre_documental=cliente_documental,
                rut_documental=str(datos.get("RUT del cliente", "")),
                clientes=clientes_vigentes,
            )
            if identidad_contextual.resultado == RESULTADO_RESUELTO:
                datos["cliente"] = str(identidad_contextual.razon_social)
                cliente_corroborado_n1 = True
                metodos_documento.update({
                    MetodoObtencionDocumento.CATALOGO_RUT_CLIENTE.value,
                    MetodoObtencionDocumento.FUZZY.value,
                })
                campos_geometricos_sin_corroborar.discard("cliente")
                logger.info(
                    "cliente corregido mediante rut-y-similitud-documental-v1: %r -> %r",
                    cliente_documental, identidad_contextual.razon_social,
                )
        except (ErrorCatalogoClientes, OSError, ValueError) as exc:
            logger.warning("Resolución contextual de cliente omitida: %s: %s", type(exc).__name__, exc)

        try:
            vehiculos = Path(carpeta_catalogos) / "vehiculos.json"
            catalogo_vehiculos = cargar_catalogo_vehiculos(vehiculos)
            por_patente = {v.patente_canonica: v for v in catalogo_vehiculos.homologables()}
            # Casos reales 482953/482772/482902: el carro vigente del chofer
            # leído en el campo tracto vuelve a su campo (sólo coincidencia
            # exacta con su asignación vigente; ver
            # `clasificar_patentes_por_asignacion_vigente`). La lectura
            # original queda en `metricas["reclasificacion_patentes"]`.
            tracto_leido = str(datos.get("patente del tracto", "No encontrado"))
            carro_leido = str(datos.get("patente del carro", "No encontrado"))
            reclasificadas = clasificar_patentes_por_asignacion_vigente(
                tracto_leido, carro_leido, str(datos.get("RUT del chofer", "")),
                catalogo_vehiculos.homologables(),
            )
            if reclasificadas is not None:
                datos["patente del tracto"], datos["patente del carro"] = reclasificadas
                # La marca "recuperada por geometría" acompaña al valor movido.
                campos_patente = ("patente del tracto", "patente del carro")
                valores_geometricos = {
                    valor for campo, valor in zip(campos_patente, (tracto_leido, carro_leido))
                    if campo in patentes_geometricas_sin_homologar
                }
                patentes_geometricas_sin_homologar -= set(campos_patente)
                patentes_geometricas_sin_homologar |= {
                    campo for campo, valor in zip(campos_patente, reclasificadas) if valor in valores_geometricos
                }
                reclasificacion_patentes = {
                    "metodo": "ASIGNACION_VIGENTE_CHOFER",
                    "tracto_leido": tracto_leido, "carro_leido": carro_leido,
                    "tracto": reclasificadas[0], "carro": reclasificadas[1],
                }
                logger.info(
                    "patentes reclasificadas por asignacion-vigente-chofer-v1: tracto %s -> %s, carro %s -> %s",
                    tracto_leido, reclasificadas[0], carro_leido, reclasificadas[1],
                )
            rampla_documental_valida = _patente_valida(
                str(datos.get("patente del carro", "No encontrado"))
            )
            patente_ambigua = False
            for campo, tipo_esperado in (
                ("patente del tracto", "TRACTO"),
                ("patente del carro", "CARRO"),
            ):
                valor_actual = str(datos.get(campo, "No encontrado"))
                # Una patente aislada puede ser TRACTO o CAMION_RIGIDO. La
                # identidad exacta conocida prevalece sobre la expectativa
                # provisional del campo, pero CARRO nunca es compatible.
                decision_sin_tipo = resolver_patente_canonica(vehiculos, valor_actual)
                vehiculo_exacto = por_patente.get(decision_sin_tipo.valor_resultado)
                tipo_efectivo = tipo_esperado
                if (
                    campo == "patente del tracto"
                    and not rampla_documental_valida
                    and decision_sin_tipo.estado in {"COINCIDENCIA_EXACTA", "ALIAS"}
                    and vehiculo_exacto is not None
                    and vehiculo_exacto.tipo in {"TRACTO", "CAMION_RIGIDO"}
                ):
                    tipo_efectivo = vehiculo_exacto.tipo
                decision_patente = resolver_patente_canonica(
                    vehiculos, valor_actual, tipo_esperado=tipo_efectivo
                )
                if decision_patente.estado in {"ALIAS", "CORRECCION_OCR_SEGURA", "COINCIDENCIA_EXACTA"}:
                    datos[campo] = decision_patente.valor_resultado
                    metodos_documento.add(MetodoObtencionDocumento.HOMOLOGADO.value)
                    # Corroborado por diseño: catálogo confirma un único
                    # candidato determinista (coincidencia exacta, alias
                    # declarado, o corrección OCR de una sola posición sin
                    # ambigüedad) -- ya no necesita revisión solo por haber
                    # llegado ahí vía geometría.
                    patentes_geometricas_sin_homologar.discard(campo)
                    logger.info(
                        "%s homologado mediante resolucion-patente-catalogo-v1 (%s): %s -> %s",
                        campo, decision_patente.estado,
                        decision_patente.valor_original, decision_patente.valor_resultado,
                    )
                elif decision_patente.estado == "AMBIGUO":
                    patente_ambigua = True
                    _motivo(MotivoRevisionDocumento.PATENTE_AMBIGUA)
                    logger.info(
                        "%s homologacion abstenida por ambiguedad de catalogo: %s",
                        campo, decision_patente.valor_original,
                    )
            # Caso real 482559: tracto/carro intercambiados o uno ausente,
            # con una asignación chofer->vehículo única y confirmada. Antes
            # de PATENTE_SIN_HOMOLOGAR; nunca ante PATENTE_AMBIGUA.
            if not patente_ambigua:
                patentes_por_asignacion = _reconciliar_patentes_por_asignacion(
                    datos, carpeta_catalogos, catalogo_vehiculos.homologables(),
                    con_problema=bool(patentes_geometricas_sin_homologar),
                )
                if patentes_por_asignacion and patentes_por_asignacion["resultado"] == RESULTADO_RESUELTO:
                    metodos_documento.add(MetodoObtencionDocumento.ASIGNACION_CHOFER_VEHICULO.value)
                    patentes_geometricas_sin_homologar.clear()
        except Exception as exc:
            logger.warning("Homologación de patente omitida: %s: %s", type(exc).__name__, exc)
    if patentes_geometricas_sin_homologar:
        # Recuperada por geometría pero sin confirmación de catálogo (sin
        # carpeta_catalogos, catálogo vacío, o sin candidato) -- a
        # diferencia de una homologación exitosa, esta lectura no tiene una
        # segunda señal independiente que la corrobore.
        _motivo(MotivoRevisionDocumento.PATENTE_SIN_HOMOLOGAR)

    # Bloque INTELIGENCIA N1 -- normalización semántica + corroboración
    # ampliada de CLIENTE. Orden: (1) limpieza estructural de sufijos
    # societarios/prefijo suelto (Fase E, siempre -- nunca publicar una
    # deformación OCR evitable, corrobore o no); (2) RUT exacto contra
    # `empresas.json` (Fase F, NIVEL MUY FUERTE -- ya intentado antes por
    # `enriquecer_datos_con_catalogos`, pero eso solo dispara si el RUT
    # extraído calzó ahí; el bug real de extracción geométrica de RUT
    # cliente se corrigió aparte, ver `_extraer_rut_cliente_geometrico`);
    # (3) si el RUT no calza, fuzzy contra el nombre canónico (Fase F,
    # NIVEL FUERTE -- mismo criterio que chofer). RUT exacto que corrobora
    # R3.1: una variante nueva respaldada por RUT exacto ya no se aprende
    # silenciosamente. La resolución sigue siendo read-only y la variante se
    # emite después como ALIAS_CANDIDATO para una decisión humana futura.
    if carpeta_catalogos is not None:
        ruta_empresas = Path(carpeta_catalogos) / "empresas.json"
        catalogo_empresas = cargar_catalogo_json(ruta_empresas)
        nombre_cliente_actual = str(datos.get("cliente", "No encontrado")).strip()
        if nombre_cliente_actual not in {"", "No encontrado"}:
            normalizado_cliente = normalizar_nombre_societario(nombre_cliente_actual)
            if normalizado_cliente.cambio:
                datos["cliente"] = normalizado_cliente.valor_normalizado
                metodos_documento.add(MetodoObtencionDocumento.NORMALIZADO.value)
                logger.info(
                    "cliente normalizado mediante normalizacion-societaria-v1: %r -> %r",
                    normalizado_cliente.valor_ocr, normalizado_cliente.valor_normalizado,
                )
                nombre_cliente_actual = datos["cliente"]

            rut_cliente_actual = str(datos.get("RUT del cliente", "No encontrado")).strip()
            cliente_id_maestro = _resolver_cliente_id_corroborado(
                carpeta_catalogos,
                cliente_texto=nombre_cliente_actual,
                rut_cliente=rut_cliente_actual,
                identidad_cliente_corroborada=False,
            )
            registro_empresa = buscar_empresa_por_rut(catalogo_empresas, rut_cliente_actual)
            if cliente_id_maestro is not None:
                # El RUT exacto resuelve una identidad maestra Ãºnica,
                # CONFIRMADA y ACTIVA. El nombre documental no se sustituye:
                # el ID se usa solamente para corroboraciÃ³n interna.
                cliente_corroborado_n1 = True
            elif registro_empresa is not None:
                # Bloque RUT CLIENTE V1 (Sección 5) -- el RUT documental es
                # válido y existe en el catálogo, pero eso NO corrobora la
                # identidad por sí solo si el nombre ORIGINALMENTE impreso
                # (`cliente_antes_catalogo` -- ANTES de que
                # `enriquecer_datos_con_catalogos`, arriba, ya haya
                # sustituido `datos["cliente"]` por el nombre del catálogo;
                # comparar contra el valor YA sustituido sería comparar un
                # texto contra sí mismo) es confiablemente OTRA empresa (RUT
                # correcto de un tercero impreso por error, por ejemplo).
                # Sólo se compara cuando la resolución difusa del nombre
                # documental original es lo bastante segura como para
                # nombrar una empresa CONCRETA Y DISTINTA (mismos estados
                # "seguros" que ya usa el resto de esta función) -- un
                # simple typo/variante OCR del mismo nombre (p. ej. "EDMA
                # SA" por "EBEMA SA") resuelve al MISMO registro y sigue
                # corroborando en silencio, exactamente como antes de este
                # bloque (ver `test_cliente_corroborado_via_rut_propone_
                # alias_sin_escribir_catalogo`); ante una lectura ambigua/no
                # catalogada, se sigue confiando en el RUT (no hay una
                # segunda lectura confiable con la que contradecirlo).
                nombre_catalogo_por_rut = str(registro_empresa.get("nombre", "")).strip()
                nombre_documental_original = str(cliente_antes_catalogo or "").strip()
                decision_nombre_vs_rut = resolver_nombre_empresa_difuso(
                    catalogo_empresas, nombre_documental_original
                )
                if (
                    nombre_catalogo_por_rut
                    and decision_nombre_vs_rut.estado in {"SIN_CAMBIO", "ALIAS", "COINCIDENCIA_SEGURA"}
                    and decision_nombre_vs_rut.valor_resultado != nombre_catalogo_por_rut
                ):
                    _motivo(MotivoRevisionDocumento.RUT_CLIENTE_CONTRADICE_CATALOGO)
                    logger.info(
                        "RUT del cliente valido resuelve a una empresa distinta del nombre documental: "
                        "rut=%s nombre_documental=%r nombre_catalogo=%r",
                        rut_cliente_actual, nombre_documental_original, nombre_catalogo_por_rut,
                    )
                else:
                    cliente_corroborado_n1 = True
            else:
                decision_fuzzy_cliente = resolver_nombre_empresa_difuso(
                    catalogo_empresas, nombre_cliente_actual
                )
                if decision_fuzzy_cliente.estado in {"ALIAS", "COINCIDENCIA_SEGURA"}:
                    datos["cliente"] = decision_fuzzy_cliente.valor_resultado
                    metodos_documento.add(MetodoObtencionDocumento.FUZZY.value)
                    cliente_corroborado_n1 = True
                else:
                    # OPERACIÓN REAL R2: dos campos impresos e independientes
                    # pueden corroborar la misma identidad aun cuando el OCR
                    # del cliente aislado quede justo bajo el umbral normal.
                    # Solo se acepta si (a) obra destino resuelve de forma
                    # segura con el umbral normal, (b) cliente resuelve con
                    # candidato único y margen conservando al menos 0.80, y
                    # (c) ambos convergen exactamente en la misma empresa.
                    nombre_obra_para_corroborar = str(
                        datos.get("obra destino", "No encontrado")
                    ).strip()
                    decision_fuzzy_obra = resolver_nombre_empresa_difuso(
                        catalogo_empresas, nombre_obra_para_corroborar
                    )
                    decision_cliente_cruzada = resolver_nombre_empresa_difuso(
                        catalogo_empresas, nombre_cliente_actual, umbral=0.80
                    )
                    estados_seguros = {"SIN_CAMBIO", "ALIAS", "COINCIDENCIA_SEGURA"}
                    if (
                        decision_fuzzy_obra.estado in estados_seguros
                        and decision_cliente_cruzada.estado in estados_seguros
                        and decision_fuzzy_obra.valor_resultado
                        == decision_cliente_cruzada.valor_resultado
                    ):
                        datos["cliente"] = decision_cliente_cruzada.valor_resultado
                        metodos_documento.add(MetodoObtencionDocumento.FUZZY.value)
                        cliente_corroborado_n1 = True
                logger.info(
                    "fuzzy-matching-catalogo-empresas-v1 estado=%s similitud=%s",
                    decision_fuzzy_cliente.estado,
                    (
                        f"{decision_fuzzy_cliente.similitud:.3f}"
                        if decision_fuzzy_cliente.similitud is not None else "n/a"
                    ),
                )

            if cliente_corroborado_n1:
                campos_geometricos_sin_corroborar.discard("cliente")
                decision_obra_corroborada = resolver_nombre_empresa_difuso(
                    catalogo_empresas,
                    str(datos.get("obra destino", "No encontrado")).strip(),
                )
                if (
                    decision_obra_corroborada.estado
                    in {"SIN_CAMBIO", "ALIAS", "COINCIDENCIA_SEGURA"}
                    and decision_obra_corroborada.valor_resultado
                    == datos.get("cliente")
                ):
                    # Dos campos impresos independientes convergen en la
                    # identidad de cliente ya corroborada; no queda una duda
                    # adicional propia de obra destino.
                    campos_geometricos_sin_corroborar.discard("obra destino")
            elif (
                validar_rut_chileno(rut_cliente_actual).estado == EstadoValidacion.VALIDO
                and "cliente" in campos_geometricos_sin_corroborar
            ):
                # Fase I -- RUT válido + nombre documental consistente,
                # pero identidad genuinamente no catalogada: nunca se
                # inventa (no se toca `datos["cliente"]`), pero tampoco se
                # trata igual que un OCR dudoso -- motivo informativo
                # separado, no bloqueante.
                campos_geometricos_sin_corroborar.discard("cliente")
                _motivo(MotivoRevisionDocumento.CLIENTE_NUEVA_ENTIDAD_NO_CATALOGADA)

        # Fase E/H -- limpieza estructural de OBRA DESTINO (nunca decide
        # identidad ni corrobora: el criterio de corroboración de este
        # campo se mantiene deliberadamente conservador, ver más abajo).
        # Fase H: esto es la entidad/proyecto documental (`obra destino`),
        # nunca el punto físico de entrega (`despachar_a`/DESTINO ENTREGA)
        # -- esta normalización nunca toca `despachar_a_crudo` ni la ruta.
        nombre_obra_actual = str(datos.get("obra destino", "No encontrado")).strip()
        if nombre_obra_actual not in {"", "No encontrado"}:
            normalizado_obra = normalizar_nombre_societario(nombre_obra_actual)
            if normalizado_obra.cambio:
                datos["obra destino"] = normalizado_obra.valor_normalizado
                metodos_documento.add(MetodoObtencionDocumento.NORMALIZADO.value)
                logger.info(
                    "obra_destino normalizado mediante normalizacion-societaria-v1: %r -> %r",
                    normalizado_obra.valor_ocr, normalizado_obra.valor_normalizado,
                )

    chofer_corroborado = False
    nombre_chofer = str(datos.get("chofer", "No encontrado")).strip()
    if nombre_chofer not in {"", "No encontrado"}:
        ruta_choferes = (
            Path(carpeta_catalogos) / "choferes.json"
            if carpeta_catalogos is not None
            else RUTA_CATALOGO_CHOFERES
        )
        catalogo_choferes = cargar_catalogo_json(ruta_choferes)
        rut_chofer = str(datos.get("RUT del chofer", "No encontrado")).strip()
        dv_rut_chofer_leido = not datos.get("RUT del chofer (dv calculado)")
        if buscar_chofer_por_rut(catalogo_choferes, rut_chofer) is not None:
            # Corroborado: el RUT del chofer (independiente del nombre)
            # identifica un único chofer conocido en catálogo.
            chofer_corroborado = True
        else:
            coincidencia_exacta = buscar_chofer_por_nombre_exacto(
                catalogo_choferes, nombre_chofer
            )
            if coincidencia_exacta is not None:
                _identificador, registro_chofer = coincidencia_exacta
                datos["chofer"] = str(
                    registro_chofer.get("nombre", nombre_chofer)
                ).strip()
                # Bloque FIX RUT DOCUMENTAL / ID PLACEHOLDER -- caso real
                # WLADIMIR AGUILAR (ID interno `PENDIENTE00000006`, sin RUT
                # canónico): un ID placeholder NO debe impedir corroborar
                # una entidad activa única y conocida. Si la entidad tiene
                # RUT canónico se usa ése (y un RUT documental VÁLIDO
                # DISTINTO lo bloquea por contradicción, nunca se acepta en
                # silencio); si no lo tiene, el RUT documental
                # estructuralmente válido corrobora la identidad. Nunca
                # crea un segundo chofer ni desambigua por fuzzy.
                corroboracion_catalogo = corroborar_chofer_por_nombre_y_rut_documental(
                    catalogo_choferes, nombre_chofer, rut_chofer, dv_rut_chofer_leido
                )
                if corroboracion_catalogo is not None:
                    datos["chofer"], datos["RUT del chofer"] = corroboracion_catalogo
                    metodos_documento.add(MetodoObtencionDocumento.CATALOGO.value)
                    chofer_corroborado = True
            decision_fuzzy = resolver_nombre_chofer_difuso(
                catalogo_choferes, nombre_chofer
            )
            if (
                not chofer_corroborado
                and decision_fuzzy.estado in {"ALIAS", "COINCIDENCIA_SEGURA"}
            ):
                datos["chofer"] = decision_fuzzy.valor_resultado
                metodos_documento.add(MetodoObtencionDocumento.FUZZY.value)
                # Corroborado por diseño: resolver_nombre_chofer_difuso solo
                # marca "COINCIDENCIA_SEGURA" con margen suficiente sobre el
                # resto de candidatos (ver UMBRAL/MARGEN en catalogos.py) --
                # nunca aplica un match ambiguo.
                chofer_corroborado = True
                # Una coincidencia fuzzy ya declarada segura converge a un
                # nombre canónico único. Reutilizamos entonces la misma
                # corroboración estricta de la coincidencia exacta: un RUT
                # documental inválido (o con DV calculado y cuerpo a un
                # dígito del canónico) se sustituye por el RUT canónico; uno
                # leído válido pero contradictorio NO se sustituye y queda
                # tal cual. Antes este paso sólo existía para el nombre
                # exacto y dejaba el campo RUT obsoleto.
                corroboracion_catalogo = corroborar_chofer_por_nombre_y_rut_documental(
                    catalogo_choferes, decision_fuzzy.valor_resultado, rut_chofer,
                    dv_rut_chofer_leido,
                )
                if corroboracion_catalogo is not None:
                    datos["chofer"], datos["RUT del chofer"] = corroboracion_catalogo
                    metodos_documento.add(MetodoObtencionDocumento.CATALOGO.value)
            logger.info(
                "fuzzy-matching-catalogo-choferes-v1 estado=%s similitud=%s",
                decision_fuzzy.estado,
                (
                    f"{decision_fuzzy.similitud:.3f}"
                    if decision_fuzzy.similitud is not None
                    else "n/a"
                ),
            )
    if chofer_geometrico and not chofer_corroborado:
        # Recuperado por geometría pero sin RUT de catálogo ni fuzzy seguro
        # que lo respalde -- sin esa segunda señal, un error de OCR en la
        # asociación geométrica no tendría forma de detectarse.
        _motivo(MotivoRevisionDocumento.CHOFER_SIN_CORROBORAR)

    # Bloque FIX RUT DOCUMENTAL -- caso real WLADIMIR AGUILAR: el RUT
    # documental de la guía no pasó validación estructural (dígito
    # verificador correcto pero cuerpo implausible, o dígito verificador
    # incorrecto -- ver buscar_rut_chofer()/validar_rut_chileno). La
    # identidad del chofer YA está establecida por nombre (nombre_chofer
    # coincide exacto en catálogo, o al menos fue leído) -- esto nunca
    # reemplaza CHOFER_SIN_CORROBORAR (identidad incierta), es un motivo
    # distinto para un problema distinto: el RUT impreso en ESTE
    # documento es el que está mal, con o sin RUT canónico disponible
    # para sustituirlo. `_corroborar_documentos_relacionados` (batch)
    # puede corroborar un RUT canónico cruzando otros documentos del
    # mismo chofer si el catálogo todavía no tiene uno confirmado.
    #
    # Sólo se dispara cuando `rut_documentalmente_confirmado_invalido`
    # confirma que NO es explicable por una simple duda de OCR (dígito
    # verificador calza pero cuerpo implausible) -- un dígito verificador
    # que no calza queda para Revisión de Atlas/B1, nunca una Incidencia
    # Documental automática (Sección 2 del bloque).
    rut_chofer_invalido_documental = datos.get("RUT del chofer (documento, invalido)")
    if (
        rut_chofer_invalido_documental
        and nombre_chofer not in {"", "No encontrado"}
        and rut_documentalmente_confirmado_invalido(rut_chofer_invalido_documental)
    ):
        _motivo(MotivoRevisionDocumento.RUT_CHOFER_INVALIDO)

    rut_cliente_invalido_documental = datos.get("RUT del cliente (documento, invalido)")
    nombre_cliente_actual = str(datos.get("cliente", "No encontrado")).strip()
    if (
        rut_cliente_invalido_documental
        and nombre_cliente_actual not in {"", "No encontrado"}
        and rut_documentalmente_confirmado_invalido(rut_cliente_invalido_documental)
    ):
        _motivo(MotivoRevisionDocumento.RUT_CLIENTE_INVALIDO)

    numero_guia_actual = str(datos.get("número de guía", "No encontrado")).strip()
    if numero_guia_actual in {"", "No encontrado"}:
        try:
            if bloques_guia is None:
                bloques_guia = _leer_bloques_con_estado()
            decision_guia = decidir_bloques_ocr(bloques_guia, numero_guia_actual)
            candidato_guia = str(decision_guia["valor"])
            if decision_guia["emitida"] and re.fullmatch(r"\d{5,8}", candidato_guia):
                datos["número de guía"] = candidato_guia
                # Corroborado por diseño: decidir_bloques_ocr solo "emite" un
                # candidato cuando hay una cadena única guía->marcador->valor
                # (ver experimento_numero_guia_contextual.py), y aquí además
                # se exige formato numérico de 5-8 dígitos.
                metodos_documento.add(MetodoObtencionDocumento.CONTEXTUAL.value)
                numero_guia_actual = candidato_guia
                logger.info("numero_guia recuperado mediante numero-guia-contextual-conservador-v1")
        except Exception as exc:  # El OCR secundario nunca invalida el procesamiento principal.
            logger.warning("Fallback espacial de numero_guia omitido: %s: %s", type(exc).__name__, exc)

    fecha_actual = extraer_fecha(textos, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta)
    fecha_recuperada_focal = False
    if fecha_actual == "No encontrado":
        try:
            if bloques_guia is None:
                bloques_guia = _leer_bloques_con_estado()
            decision_fecha = _extraer_fecha_geometrico(bloques_guia)
            if decision_fecha.get("caja"):
                evidencia_focal = _leer_focal(decision_fecha["caja"], ALLOWLIST_FECHA, _leer_fecha_focal)
                votos_por_fecha: dict[date, list[tuple[str, object]]] = {}
                for lectura in evidencia_focal["lecturas"]:
                    valor_focal = extraer_fecha(
                        [str(lectura.get("texto", ""))],
                        fecha_desde=fecha_desde,
                        fecha_hasta=fecha_hasta,
                    )
                    if valor_focal == "No encontrado":
                        continue
                    fecha_comparable = _valor_fecha_a_date(valor_focal)
                    if fecha_comparable is None:
                        continue
                    votos_por_fecha.setdefault(fecha_comparable, []).append(
                        (valor_focal, lectura.get("confianza"))
                    )
                coincidencias = {
                    fecha: votos
                    for fecha, votos in votos_por_fecha.items()
                    if len(votos) >= 2
                    and all(
                        isinstance(confianza, (int, float))
                        and confianza >= CONFIANZA_MINIMA_FECHA_FOCAL
                        for _, confianza in votos
                    )
                }
                if len(coincidencias) == 1:
                    ((_, votos_ganadores),) = coincidencias.items()
                    fecha_actual = votos_ganadores[0][0]
                    # Corroborado por diseño: exige >=2 lecturas focales
                    # concordantes con confianza >= CONFIANZA_MINIMA_FECHA_FOCAL
                    # y una única fecha ganadora sin empate -- nunca acepta
                    # una lectura focal aislada.
                    metodos_documento.add(MetodoObtencionDocumento.FOCAL.value)
                    logger.info("fecha recuperada mediante consenso-focal-v1")
        except Exception as exc:  # El OCR secundario nunca invalida el procesamiento principal.
            logger.warning("Recuperación focal de fecha omitida: %s: %s", type(exc).__name__, exc)

    # Corroboración geométrica de una fecha lineal YA presente (caso real
    # 464367): el orden de lectura del OCR puede asociar el candidato
    # correcto de FECHA DE EMISIÓN con una etiqueta vecina (FECHA SALIDA/
    # LLEGADA) cuando esa etiqueta y su propio valor quedan invertidos en
    # el texto linealizado de un layout de dos columnas -- `extraer_fecha`
    # (lineal) pierde ese candidato frente a un rival cuya etiqueta sí
    # quedó adyacente. `_extraer_fecha_geometrico` ubica por posición real
    # en la imagen (inmune al orden de lectura) y está diseñado
    # específicamente para anclarse sólo a FECHA DE EMISIÓN, abstenerse
    # ante cualquier candidato rival (FECHA SALIDA/LLEGADA) y ante
    # ambigüedad -- ver `test_fecha_geometrica_prioriza_emision_sobre_
    # salida_cercana` y `test_fecha_geometrica_no_toma_candidato_mas_
    # cercano_a_salida_que_a_emision`. Auditoría real read-only sobre 43
    # guías del histórico disponible (2026-08-18): 38 coinciden, 4 sin
    # candidato geométrico (sin cambio), 1 discrepancia real (464367) --
    # el candidato geométrico fue el correcto, verificado contra la
    # imagen. Nunca se confía en el texto geométrico bruto por sí solo:
    # se exige la MISMA relectura focal con doble confirmación ya usada
    # arriba para el caso "No encontrado" antes de aceptar el cambio.
    #
    # Alcance deliberadamente acotado: sólo se corrobora si `bloques_guia`
    # YA está cargado (por necesitarse para otro campo ausente/contaminado
    # más arriba en esta misma función) -- nunca se fuerza una carga nueva
    # sólo para esto. Preserva el invariante ya existente y ya probado de
    # que un documento cuyo texto lineal resuelve todos los campos nunca
    # toca bloques/geometría (ver `test_procesar_archivo_preserva_chofer_
    # lineal_limpio`, `test_procesar_archivo_fecha_global_valida_no_
    # dispara_focal`). En evidencia real, el único caso encontrado
    # (464367) ya cumple esta condición (tenía cliente/patentes ausentes),
    # así que no se pierde cobertura del caso demostrado.
    if fecha_actual != "No encontrado" and bloques_guia is not None:
        try:
            decision_fecha_corrob = _extraer_fecha_geometrico(bloques_guia)
            fecha_geo_comparable = (
                _valor_fecha_a_date(str(decision_fecha_corrob["valor"]))
                if decision_fecha_corrob.get("caja")
                else None
            )
            fecha_lineal_comparable = _valor_fecha_a_date(fecha_actual)
            if (
                fecha_geo_comparable is not None
                and fecha_lineal_comparable is not None
                and fecha_geo_comparable != fecha_lineal_comparable
            ):
                evidencia_focal_corrob = _leer_focal(
                    decision_fecha_corrob["caja"], ALLOWLIST_FECHA, _leer_fecha_focal
                )
                votos_por_fecha_corrob: dict[date, list[tuple[str, object]]] = {}
                for lectura in evidencia_focal_corrob["lecturas"]:
                    valor_focal = extraer_fecha(
                        [str(lectura.get("texto", ""))],
                        fecha_desde=fecha_desde,
                        fecha_hasta=fecha_hasta,
                    )
                    if valor_focal == "No encontrado":
                        continue
                    fecha_comparable = _valor_fecha_a_date(valor_focal)
                    if fecha_comparable is None:
                        continue
                    votos_por_fecha_corrob.setdefault(fecha_comparable, []).append(
                        (valor_focal, lectura.get("confianza"))
                    )
                coincidencias_corrob = {
                    fecha: votos
                    for fecha, votos in votos_por_fecha_corrob.items()
                    if len(votos) >= 2
                    and all(
                        isinstance(confianza, (int, float))
                        and confianza >= CONFIANZA_MINIMA_FECHA_FOCAL
                        for _, confianza in votos
                    )
                }
                if len(coincidencias_corrob) == 1:
                    ((fecha_confirmada, votos_ganadores_corrob),) = coincidencias_corrob.items()
                    if fecha_confirmada == fecha_geo_comparable:
                        # Confirmado con la misma exigencia de consenso que
                        # la recuperación: el candidato geométrico
                        # (semánticamente anclado a FECHA DE EMISIÓN)
                        # reemplaza al lineal, que en este layout quedó
                        # asociado al candidato equivocado.
                        fecha_actual = votos_ganadores_corrob[0][0]
                        metodos_documento.add(MetodoObtencionDocumento.FOCAL.value)
                        logger.info("fecha corregida mediante corroboracion-geometrica-focal-v1")
                    elif fecha_confirmada == fecha_lineal_comparable:
                        pass  # confirma el valor lineal ya aceptado -- la discrepancia inicial no era real
                    else:
                        # Consenso en una tercera fecha distinta a ambos
                        # candidatos -- ninguno de los tres se elige a ciegas.
                        _motivo(MotivoRevisionDocumento.FECHA_SIN_CORROBORAR)
                else:
                    # Sin consenso único -- la discrepancia queda sin
                    # resolver, se conserva el valor lineal tal cual.
                    _motivo(MotivoRevisionDocumento.FECHA_SIN_CORROBORAR)
        except Exception as exc:  # El OCR secundario nunca invalida el procesamiento principal.
            logger.warning("Corroboración geométrica de fecha omitida: %s: %s", type(exc).__name__, exc)

    descripcion = extraer_descripcion_material(textos)
    # Barrera antes de publicar: un material que el mismo evaluador
    # declara contaminado (otras secciones de la guía) no se registra como
    # material; queda vacío con MATERIAL_POSIBLEMENTE_CONTAMINADO (ver
    # bloque C1 más abajo); la lectura descartada y sus señales quedan en
    # las métricas del documento (Mobile puede no tener traza OCR).
    credibilidad_material = evaluar_credibilidad_material(descripcion)
    material_contaminado = bool(descripcion) and credibilidad_material.nivel == NivelCredibilidad.INVALIDO
    material_descartado = None
    if material_contaminado:
        material_descartado = {"lectura_ocr": descripcion, "motivo": credibilidad_material.motivo,
                               "senales": list(credibilidad_material.senales)}
        descripcion = ""
    # Bloque ORIGEN OPERACIONAL V2 -- calculado aquí (no en la construcción
    # final de `datos`, más abajo) para poder cruzarlo con la fusión de
    # evidencia de origen (Mobile/documento) más adelante en esta misma
    # función -- función pura, sin efecto en el resultado ya existente.
    tipo_carga_preliminar = clasificar_material(descripcion).value

    # OPERACION REAL R2: el catálogo relacional solo corrobora una obra
    # documental que ya existe y que ningún catálogo anterior sustituyó.
    # La consulta es read-only; cualquier ausencia, corrupción o ambigüedad
    # termina en abstención conservadora.
    obra_documental = str(obra_destino_antes_catalogo or "").strip()
    obra_final = str(datos.get("obra destino", "")).strip()
    obra_documental_normalizada = (
        normalizar_nombre_societario(obra_documental).valor_normalizado
        if obra_documental not in {"", "No encontrado"}
        else obra_documental
    )
    if (
        carpeta_catalogos is not None
        and obra_documental not in {"", "No encontrado"}
        and obra_final == obra_documental_normalizada
    ):
        # Bloque DESTINOS INTERNOS V1 -- lectura de sólo texto, barata
        # (mismo `textos` ya en memoria, sin OCR ni red nueva), para que
        # el fallback de "destinos confirmados redundantes" (ver
        # docstring de `_corroborar_obra_destino_confirmada`) pueda
        # comparar contra la dirección de entrega REAL del documento --
        # la resolución de ruta/geocodificación todavía no corrió a esta
        # altura de la función.
        direccion_documental_temprana = _despachar_a_documental_temprano()
        obra_destino_corroborada = _corroborar_obra_destino_confirmada(
            carpeta_catalogos,
            cliente_texto=str(datos.get("cliente", "")),
            rut_cliente=str(datos.get("RUT del cliente", "")),
            obra_documental=obra_final,
            identidad_cliente_corroborada=cliente_corroborado_n1,
            direccion_documental=direccion_documental_temprana,
        )
        if obra_destino_corroborada is None:
            cliente_id_historico = _resolver_cliente_id_corroborado(
                carpeta_catalogos,
                cliente_texto=str(datos.get("cliente", "")),
                rut_cliente=str(datos.get("RUT del cliente", "")),
                identidad_cliente_corroborada=cliente_corroborado_n1,
            )
            if cliente_id_historico is not None:
                obra_destino_corroborada = _corroborar_destino_historico_repetido(
                    carpeta_catalogos, cliente_id=cliente_id_historico, textos=textos,
                )
        if isinstance(obra_destino_corroborada, ResolucionObraDestino):
            # Se mantiene `obra_documental` como evidencia del texto leído;
            # la salida operacional sólo expone el canónico cuando el prefijo
            # se resolvió de manera única y confirmada. Un destino confirmado
            # o histórico repetido (caso real 475141) corrobora sin traer una
            # obra canónica: la obra leída se conserva.
            datos["obra destino"] = obra_destino_corroborada.obra.nombre_canonico
            obra_final = str(datos["obra destino"])
        # Caso real 475176: los destinos confirmados de la obra identificada
        # también alimentan el ruteo, que los consulta antes de geocodificar.
        destinos_relacion_obra = _destinos_relacion_confirmada_para_obra(
            carpeta_catalogos,
            # El canónico, si el prefijo/recorte ya se resolvió (475603).
            obra_documental=(
                obra_final if isinstance(obra_destino_corroborada, ResolucionObraDestino) else obra_documental
            ),
            cliente_texto=str(datos.get("cliente", "")),
            rut_cliente=str(datos.get("RUT del cliente", "")),
            identidad_cliente_corroborada=cliente_corroborado_n1,
        )
        obra_identidad_confirmada = bool(destinos_relacion_obra)
        if obra_destino_corroborada is not None or obra_identidad_confirmada:
            campos_geometricos_sin_corroborar.discard("obra destino")
            metodos_documento.add(
                MetodoObtencionDocumento.CATALOGO_OBRA_DESTINO.value
            )
        else:
            # FIX falso-OK (lote controlado 20260818, guías 464395/464479):
            # una obra_destino leída limpiamente (sin fallback geométrico,
            # sin que el catálogo la reescribiera) nunca pasaba por ESTE
            # bloque salvo para *retirar* la sospecha -- si el cliente SÍ
            # resuelve a una identidad maestra concreta (hay contra qué
            # preguntar) pero ninguna obra/destino confirmada la respalda
            # todavía, la extracción correcta no equivale a corroboración
            # (ver comentario ESTADOS S2 más abajo) y el documento no puede
            # quedar OK silencioso. Mismo criterio de "cliente resoluble"
            # que ya usa `detectar_decisiones_documento` para decidir si
            # corresponde preguntar por la obra -- si el cliente no resuelve
            # (ver `_resolver_cliente_id_corroborado`), no hay base para
            # juzgar la obra y se conserva la abstención previa.
            cliente_id_para_obra = _resolver_cliente_id_corroborado(
                carpeta_catalogos,
                cliente_texto=str(datos.get("cliente", "")),
                rut_cliente=str(datos.get("RUT del cliente", "")),
                identidad_cliente_corroborada=cliente_corroborado_n1,
            )
            if cliente_id_para_obra is not None:
                campos_geometricos_sin_corroborar.add("obra destino")

    # Sólo ruteo (caso 482402): sin obra, los destinos confirmados del
    # cliente; nunca cuenta como identidad de obra confirmada. Fuera del
    # bloque anterior a propósito: ese bloque sólo corre con obra leída, y
    # el respaldo es justamente para cuando NO la hay (dentro, la variable
    # quedaba sin definir y el enriquecimiento logístico se omitía entero).
    destinos_relacion_ruteo = destinos_relacion_obra
    if not destinos_relacion_ruteo and carpeta_catalogos is not None:
        destinos_relacion_ruteo = _destinos_confirmados_cliente_sin_obra(
            carpeta_catalogos,
            obra_documental=obra_documental,
            cliente_texto=str(datos.get("cliente", "")),
            rut_cliente=str(datos.get("RUT del cliente", "")),
            identidad_cliente_corroborada=cliente_corroborado_n1,
        )

    # Bloque ESTADOS S2 -- corroboración de cliente/obra_destino recuperados
    # por geometría. Único criterio de corroboración disponible hoy para
    # cliente: un RUT con dígito verificador válido (ver validar_rut_chileno)
    # identifica de forma prácticamente única a un contribuyente chileno --
    # mismo criterio que ya usaba `rut_chofer_estado_validacion` en el
    # esquema histórico. `obra destino` no tiene hoy una señal de
    # corroboración independiente equivalente (no hay "RUT de destino") --
    # se mantiene deliberadamente conservador (sigue pidiendo revisión)
    # hasta que exista una, para no relajar sin evidencia (ver Fase C/D del
    # bloque ESTADOS S2).
    if "cliente" in campos_geometricos_sin_corroborar:
        rut_cliente_valido = (
            validar_rut_chileno(datos.get("RUT del cliente")).estado
            == EstadoValidacion.VALIDO
        )
        if not rut_cliente_valido:
            _motivo(MotivoRevisionDocumento.CLIENTE_SIN_CORROBORAR)
    if "obra destino" in campos_geometricos_sin_corroborar:
        _motivo(MotivoRevisionDocumento.OBRA_DESTINO_SIN_CORROBORAR)

    # Bloque ESTADOS S2.2 -- trazabilidad y corroboración de lo que cambió
    # `enriquecer_datos_con_catalogos()` (comparación contra el snapshot
    # tomado antes de llamarla, ver arriba).
    #
    # Cliente/chofer: `buscar_empresa_por_rut`/`buscar_chofer_por_rut` solo
    # cambian el valor cuando el RUT (ya extraído, por lo demás) calza
    # EXACTO con un registro del catálogo -- un RUT exacto identifica de
    # forma prácticamente única a un contribuyente/persona, igual que la
    # corroboración geométrica por RUT ya usada arriba. Se registra el
    # método, sin motivo de revisión.
    if datos.get("cliente") != cliente_antes_catalogo:
        metodos_documento.add(MetodoObtencionDocumento.CATALOGO.value)
    if datos.get("chofer") != chofer_antes_catalogo:
        metodos_documento.add(MetodoObtencionDocumento.CATALOGO.value)
    # Obra destino: `_buscar_destino_en_textos` resuelve por "COD
    # DESTINATARIO" contra el catálogo de destinos -- a diferencia de
    # cliente/chofer, esto puede completar (o reemplazar) `obra destino`
    # SIN que el campo "OBRA DESTINO" del propio documento tuviera nunca
    # un valor (caso real guía 383295: campo en blanco en la guía, pero
    # terminaba "OK" con un nombre de catálogo). "OBRA DESTINO" no es lo
    # mismo que "cliente" ni que "DESPACHAR A" (ver semántica de producto,
    # bloque E1) -- un código administrativo no es evidencia documental
    # directa de esa obra en ESTE documento. Deliberadamente conservador:
    # cualquier cambio de catálogo en este campo pide revisión, sin
    # excepción, tanto si el campo estaba vacío como si el catálogo
    # contradice un valor que el documento sí traía.
    if datos.get("obra destino") != obra_destino_antes_catalogo:
        metodos_documento.add(MetodoObtencionDocumento.CATALOGO.value)
        if obra_destino_corroborada is None:
            _motivo(MotivoRevisionDocumento.OBRA_DESTINO_SIN_CORROBORAR)

    numero_transporte_actual = datos.get("número de transporte")
    chofer_actual_final = datos.get("chofer")
    cliente_actual_final = datos.get("cliente")
    documento_degradado = _documento_degradado(datos, descripcion)
    if not numero_guia_actual or numero_guia_actual == "No encontrado":
        _motivo(MotivoRevisionDocumento.GUIA_AUSENTE)
    if not numero_transporte_actual or numero_transporte_actual == "No encontrado":
        # Bloque R5 I -- causa raíz: "sin número de transporte" mezclaba
        # tres situaciones muy distintas bajo un único motivo (una pestaña
        # manual, aparte de todo lo demás, que sólo mostraba el síntoma).
        # Un documento degradado en general (`documento_degradado`, ya
        # calculado arriba) ya lo cubre `DOCUMENTO_DEGRADADO` -- un problema
        # de calidad/captura del documento completo, no específico de este
        # campo. Descartado eso: si la propia etiqueta "NRO...TRANSPORTE"
        # nunca aparece en el texto OCR, el campo simplemente no está
        # impreso en el documento -- omisión atribuible al mandante, nunca
        # un problema de lectura de Atlas (ver
        # `atlas_core.incidencias_documentales` para la distinción y
        # `revalidacion_documental.detectar_incidencias_transporte_ausente_sin_ocr`
        # para el registro correspondiente). Si la etiqueta SÍ aparece pero
        # ningún número válido la acompaña, es Atlas quien no logró leerlo
        # -- eso sigue siendo `TRANSPORTE_AUSENTE` normal, bloqueante en
        # Revisión de Atlas, igual que siempre.
        if not documento_degradado and datos.get("_etiqueta_transporte_documental") == "NO":
            _motivo(MotivoRevisionDocumento.TRANSPORTE_AUSENTE_SIN_ETIQUETA)
        else:
            _motivo(MotivoRevisionDocumento.TRANSPORTE_AUSENTE)
    if not chofer_actual_final or chofer_actual_final == "No encontrado":
        _motivo(MotivoRevisionDocumento.CHOFER_AUSENTE)
    if not cliente_actual_final or cliente_actual_final == "No encontrado":
        _motivo(MotivoRevisionDocumento.CLIENTE_AUSENTE)
    if not descripcion:
        # Informativo (ver MOTIVOS_NO_BLOQUEANTES): un campo operacional
        # secundario ausente se registra, pero -- mismo criterio que Bloque
        # O1 para peso/horas -- nunca por sí solo fuerza revisión completa
        # del documento si el resto de identidad/operación está resuelto.
        _motivo(MotivoRevisionDocumento.MATERIAL_AUSENTE)
    if documento_degradado:
        _motivo(MotivoRevisionDocumento.DOCUMENTO_DEGRADADO)

    # Bloque C1 -- capa general de credibilidad, entre extracción y
    # publicación (ver `atlas_core.credibilidad_campos`): un campo
    # PRESENTE puede seguir siendo poco creíble (contaminado por otra
    # sección, una etiqueta genérica, un fragmento truncado, un RUT
    # crudo). Nunca reemplaza el valor documental -- sólo agrega el
    # motivo trazable correspondiente para que quede en revisión (o,
    # más adelante, escale a B1 vía `atlas_ia.registro_problemas`, ver
    # bloque U1) en vez de publicarse como dato limpio.
    if material_contaminado or evaluar_credibilidad_material(descripcion).nivel != NivelCredibilidad.CONFIABLE:
        _motivo(MotivoRevisionDocumento.MATERIAL_POSIBLEMENTE_CONTAMINADO)
    if evaluar_credibilidad_entidad_nombre(datos.get("obra destino")).nivel != NivelCredibilidad.CONFIABLE:
        _motivo(MotivoRevisionDocumento.OBRA_DESTINO_POSIBLEMENTE_INVALIDA)
    if evaluar_credibilidad_entidad_nombre(datos.get("cliente")).nivel != NivelCredibilidad.CONFIABLE:
        _motivo(MotivoRevisionDocumento.CLIENTE_POSIBLEMENTE_INVALIDO)
    destino_lineal = (extraer_identificadores_destino(textos).despachar_a or "").strip()
    resultado_credibilidad_destino = evaluar_credibilidad_direccion(destino_lineal)
    if resultado_credibilidad_destino.motivo == "DESTINO_FRAGMENTO_TRUNCADO":
        _motivo(MotivoRevisionDocumento.DESTINO_FRAGMENTO_TRUNCADO)
    elif resultado_credibilidad_destino.motivo == "DESTINO_CONTAMINADO_POR_OTRA_SECCION":
        _motivo(MotivoRevisionDocumento.DESTINO_CONTAMINADO_POR_OTRA_SECCION)

    # Bloque AUTORIDAD OPERACIONAL / CONVERGENCIA (Bloque A) -- último paso
    # DETERMINISTA antes de calcular `requiere_revision` y antes de la
    # ruta/telemetría y de detectar decisiones pendientes: si el
    # conocimiento acumulado de Atlas absorbe una pequeña variación OCR y
    # converge de forma única en un canónico, se resuelve SILENCIOSAMENTE
    # (valor OCR y evidencia conservados para auditoría) -- así el motivo
    # nunca se publica, la ruta usa el valor correcto y ninguna decisión
    # CLIENTE_CANDIDATO/OBRA_DESCONOCIDA/VEHICULO_DESCONOCIDO nace por una
    # imperfección OCR sobre conocimiento fuerte.
    resoluciones_convergentes: list[dict[str, object]] = []
    desempates_vehiculo: list[dict[str, object]] = []
    if carpeta_catalogos is not None:
        try:
            _delta_conv = _convergencia_documental(
                carpeta_catalogos, datos,
                despachar_a_documental=_despachar_a_documental_temprano(),
            )
        except Exception as _exc_conv:  # nunca tumba el documento
            logger.warning("Convergencia documental omitida: %s: %s", type(_exc_conv).__name__, _exc_conv)
            _delta_conv = None
        if _delta_conv:
            for _clave, _valor in _delta_conv["datos"].items():
                if datos.get(_clave) != _valor:
                    datos[_clave] = _valor
            for _m in _delta_conv["motivos_quitar"]:
                if _m in motivos_documento:
                    motivos_documento.remove(_m)
            for _m in _delta_conv["motivos_agregar"]:
                if _m not in motivos_documento:
                    motivos_documento.append(_m)
            metodos_documento.update(_delta_conv["metodos_agregar"])
            resoluciones_convergentes = list(_delta_conv["resoluciones"])
            desempates_vehiculo = list(_delta_conv.get("desempates") or [])

    requiere_revision = any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos_documento)

    # Bloque E2E R1: enriquecimiento logístico -- nunca participa de
    # `requiere_revision` (una ruta no disponible no es un motivo de
    # revisión documental, ver EstadoRuta.ORIGEN_NO_DETERMINADO/
    # REQUIERE_REVISION vs MotivoRevisionDocumento): es enriquecimiento
    # opcional a nivel de documento, igual que peso/horas en Bloque O1.
    # Nunca bloquea ni invalida el documento si falla o no aplica.
    fin_resolucion = time.perf_counter()
    inicio_rutas = fin_resolucion
    resultado_entrega = {campo: "" for campo in CAMPOS_ENTREGA_DOCUMENTO}
    if carpeta_catalogos is not None:
        try:
            from atlas_core.rutas.cache_geocodificacion import (
                ProveedorRutasConCacheGeocodificacion,
                RepositorioCacheGeocodificacion,
            )

            proveedor_rutas_efectivo = proveedor_rutas
            if proveedor_rutas_efectivo is None:
                from atlas_core.rutas.openrouteservice import OpenRouteService

                # INFRAESTRUCTURA S2.1: caché portable (Drive) de
                # geocodificación -- una dirección ya geocodificada en
                # casa/oficina no vuelve a pagar otra llamada a Pelias.
                # Bloque P0 AISLAMIENTO DE CACHÉ -- `raiz_atlas` derivada
                # de `carpeta_catalogos.parent` (mismo contrato que el
                # resto del sistema) para que una corrida contra una
                # `carpeta_catalogos` scratch nunca autodetecte G:\ real.
                proveedor_rutas_efectivo = ProveedorRutasConCacheGeocodificacion(
                    OpenRouteService(pais=pais_operacion),
                    RepositorioCacheGeocodificacion(raiz_atlas=Path(carpeta_catalogos).parent),
                )
            plantas_catalogo = CatalogoPlantas(Path(carpeta_catalogos) / "plantas.json").listar()
            if bloques_guia is None:
                bloques_guia = _leer_bloques_con_estado()
            # Bloque GEOGRAFÍA 2A -- el PRIMER pase usa las mismas dos
            # capacidades gratuitas que la revalidación posterior ya
            # aprovecha, para no dejar como REVISAR una entrega que Atlas
            # ya puede resolver sin costo: (1) el geocodificador de
            # RESPALDO (Nominatim/OSM, sin credencial, misma caché portable
            # -- nunca paga dos veces la misma consulta), consultado SÓLO
            # si el principal deja la dirección sin resolver; (2) los
            # destinos ya CONFIRMADOS del catálogo, que corroboran
            # IDENTIDAD y -- sólo si traen coordenadas válidas y
            # territorialmente compatibles -- resuelven el punto por el
            # camino seguro existente. Todo candidato sigue pasando por los
            # mismos gates (Chile/región, comuna documental/humana, número,
            # confianza) -- nunca se acepta algo sólo porque el respaldo lo
            # encontró.
            from atlas_core.rutas.nominatim import NominatimGeocoder

            proveedor_geocodificacion_fallback = (
                proveedor_geocodificacion_fallback
                or ProveedorRutasConCacheGeocodificacion(
                    NominatimGeocoder(pais=pais_operacion),
                    RepositorioCacheGeocodificacion(raiz_atlas=Path(carpeta_catalogos).parent),
                )
            )
            try:
                from atlas_core.catalogo_destinos import (
                    CatalogoDestinos,
                    EstadoCalidadDestino,
                )

                destinos_confirmados_primer_pase = [
                    d
                    for d in CatalogoDestinos(
                        Path(carpeta_catalogos) / "destinos_maestros.json",
                        ruta_clientes=Path(carpeta_catalogos) / "clientes.json",
                    ).listar()
                    if d.estado_calidad == EstadoCalidadDestino.CONFIRMADO.value
                ]
            except (OSError, ValueError):
                destinos_confirmados_primer_pase = []
            resultado_entrega = resolver_entrega_documento(
                textos, plantas_catalogo, proveedor_rutas_efectivo,
                bloques=bloques_guia,
                codigo_planta_mobile=planta_origen_informada,
                categoria_documento=tipo_carga_preliminar,
                destinos_confirmados=destinos_confirmados_primer_pase,
                proveedor_geocodificacion_fallback=proveedor_geocodificacion_fallback,
                # GEOGRAFÍA 3 -- INE v3 también en el primer pase: una guía
                # nueva no cae en pendiente técnico para recién después
                # usar el maestro territorial (mismas guardas de seguridad).
                base_geografica_local=_base_geografica_ine_memoizada(),
                # Bloque CONTAMINACIÓN ENTRE CAMPOS (caso real 472523): el
                # chofer ya quedó resuelto arriba (lineal o geométrico) --
                # se pasa para que un DESPACHAR A lineal que en realidad
                # es el nombre del chofer (columnas intercaladas de OCR)
                # se detecte como contaminado en vez de aceptarse tal
                # cual (ver `_despachar_a_lineal_contaminado`).
                chofer_resuelto=str(datos.get("chofer") or ""),
                # Caso real 475176: conocimiento confirmado obra->destino
                # antes que cualquier geocodificador.
                destinos_relacion_confirmada=destinos_relacion_ruteo,
            )
            logger.info(
                "enriquecimiento-logistico-documento-v1 estado_ruta=%s motivo_ruta=%s estado_entrega=%s",
                resultado_entrega.get("estado_ruta") or "(vacio)",
                resultado_entrega.get("motivo_ruta") or "(vacio)",
                resultado_entrega.get("estado_entrega") or "(vacio)",
            )
        except Exception as exc:
            logger.warning("Enriquecimiento logístico omitido: %s: %s", type(exc).__name__, exc)
    fin_rutas = time.perf_counter()
    try:
        captura_recortada_posible = (
            bloques_guia is not None
            and detectar_captura_recortada_posible(list(bloques_guia))
        )
    except TypeError:
        # Un proveedor que no entregue una secuencia valida no puede aportar
        # evidencia de borde; la senal se abstiene y nunca rompe el documento.
        captura_recortada_posible = False
    senal_calidad_captura = (
        "CAPTURA_RECORTADA_POSIBLE" if captura_recortada_posible else ""
    )

    # Bloque TELEMETRÍA T2 / corregido en OPERACIÓN REAL R1 -- causa raíz
    # encontrada: el encabezado de una guía AZA siempre imprime la misma
    # planta matriz ("CASA MATRIZ PLANTA RENCA"), sin importar desde qué
    # planta despachó realmente el camión -- la guía NO contiene la
    # dirección real de origen. Por eso, cuando hay `servicio_telemetria`
    # conectado, el origen SIEMPRE se intenta corroborar por GPS (Fase
    # G): GPS inequívoco gana siempre, incluso si "coincide" con lo que
    # ya decía el documento -- nunca se asume una planta por defecto.
    # Destino, en cambio, solo se reintenta con GPS cuando hace falta
    # (ambigüedad real de geocodificación) -- política de eficiencia
    # (Fase I), no toda guía necesita desambiguación de destino.
    # Nunca bloquea ni invalida el documento; nunca sobrescribe
    # hora_entrada_aza/hora_salida_aza documentales (son horas reales
    # registradas en planta, no aproximadas -- Fase B/H).
    inicio_telemetria = time.perf_counter()
    resultado_telemetria = {campo: "" for campo in CAMPOS_TELEMETRIA_DOCUMENTO}
    if servicio_telemetria is not None and carpeta_catalogos is not None:
        try:
            patente_actual = str(datos.get("patente del tracto", "")).strip().upper()
            if _patente_valida(patente_actual):
                fecha_documento = _parsear_fecha_dd_mm_yyyy(fecha_actual)
                hora_entrada_dt = (
                    _combinar_fecha_hora(fecha_documento, datos.get("hora de entrada"))
                    if fecha_documento is not None else None
                )
                hora_salida_dt = (
                    _combinar_fecha_hora(fecha_documento, datos.get("hora de salida"))
                    if fecha_documento is not None else None
                )
                if fecha_documento is not None and (hora_entrada_dt or hora_salida_dt):
                    resultado_gps = enriquecer_documento_con_telemetria(
                        servicio=servicio_telemetria, patente=patente_actual,
                        fecha=fecha_documento, hora_entrada=hora_entrada_dt,
                        hora_salida=hora_salida_dt, plantas=plantas_catalogo,
                    )
                    resultado_telemetria.update(resultado_gps.campos)
                    logger.info(
                        "enriquecimiento-telemetria-documento-v1 estado_telemetria=%s origen_gps=%s planta_gps=%s",
                        resultado_telemetria.get("estado_telemetria") or "(vacio)",
                        resultado_telemetria.get("origen_gps") or "(vacio)",
                        resultado_telemetria.get("planta_gps_nombre") or "(vacio)",
                    )

                    planta_gps_id = resultado_telemetria.get("planta_gps_id", "")
                    if resultado_telemetria.get("origen_gps") == ORIGEN_GPS_CONFIRMADO and planta_gps_id:
                        planta_origen_id_previo = resultado_entrega.get("planta_origen_id", "")
                        origen_cambio = planta_gps_id != planta_origen_id_previo
                        resultado_entrega["planta_origen_id"] = planta_gps_id
                        resultado_entrega["planta_origen_nombre"] = resultado_telemetria.get(
                            "planta_gps_nombre", ""
                        )
                        resultado_entrega["origen_determinado_por"] = "TELEMETRIA_GPS"
                        resultado_entrega["evidencia_origen"] = resultado_telemetria.get(
                            "evidencia_telemetria", ""
                        ) or "GEOCERCA_PLANTA"
                        if origen_cambio:
                            # Fase I -- cualquier ruta ya calculada asumía la
                            # planta documental (posiblemente equivocada, ver
                            # causa raíz arriba): se invalida y se recalcula
                            # con la planta ya corroborada por GPS, nunca se
                            # reutiliza.
                            planta_confirmada = next(
                                (p for p in plantas_catalogo if p.planta_id == planta_gps_id), None
                            )
                            despachar_a_actual = resultado_entrega.get("despachar_a_crudo", "")
                            if planta_confirmada is not None and despachar_a_actual:
                                ruta_recalculada = calcular_ruta_con_planta_conocida(
                                    planta=planta_confirmada, despachar_a_crudo=despachar_a_actual,
                                    proveedor_rutas=proveedor_rutas_efectivo,
                                    origen_determinado_por="TELEMETRIA_GPS",
                                    evidencia_origen=resultado_entrega["evidencia_origen"],
                                    punto_gps_destino=resultado_gps.punto_gps_destino,
                                    contexto_obra=str(datos.get("obra destino", "")),
                                    destinos_relacion_confirmada=destinos_relacion_ruteo,
                                    plantas_conocidas=plantas_catalogo,
                                )
                                resultado_entrega.update({
                                    "direccion_entrega": ruta_recalculada.direccion_entrega_geocodificada,
                                    "localidad_entrega": ruta_recalculada.localidad_entrega,
                                    "region_entrega": ruta_recalculada.region_entrega,
                                    "codigo_pais": ruta_recalculada.codigo_pais,
                                    "codigo_unidad": ruta_recalculada.codigo_unidad,
                                    "codigo_contexto": ruta_recalculada.codigo_contexto,
                                    "estado_entrega": (
                                        "RESUELTO" if ruta_recalculada.direccion_entrega_geocodificada
                                        else "REVISAR"
                                    ),
                                    "distancia_km": ruta_recalculada.distancia_km,
                                    "duracion_min": ruta_recalculada.duracion_min,
                                    "proveedor_ruta": ruta_recalculada.proveedor_ruta,
                                    "estado_ruta": ruta_recalculada.estado_ruta,
                                    "motivo_ruta": ruta_recalculada.motivo_ruta,
                                })
                            else:
                                # Sin DESPACHAR A o sin coordenadas de planta que
                                # recalcular -- igual se invalida cualquier
                                # distancia/duración que hubiera quedado del
                                # origen equivocado, nunca se deja una ruta
                                # calculada desde la planta incorrecta. Bloque
                                # G1-C: la identidad territorial por código del
                                # destino depende de la MISMA ruta calculada --
                                # se invalida junto con distancia/duración,
                                # nunca sobrevive sola.
                                resultado_entrega["distancia_km"] = ""
                                resultado_entrega["duracion_min"] = ""
                                resultado_entrega["codigo_pais"] = ""
                                resultado_entrega["codigo_unidad"] = ""
                                resultado_entrega["codigo_contexto"] = ""
                                resultado_entrega["estado_ruta"] = "ORIGEN_NO_DETERMINADO" if planta_confirmada is None else resultado_entrega.get("estado_ruta", "")
                            logger.info(
                                "telemetria-corrige-origen-v1 planta_antes=%s planta_gps=%s",
                                planta_origen_id_previo or "(vacio)", planta_gps_id,
                            )
                    elif (
                        resultado_telemetria.get("estado_telemetria")
                        == EstadoSeleccionRecorrido.SELECCIONADO.value
                        and resultado_telemetria.get("origen_gps")
                        in (ORIGEN_GPS_CONFLICTO, ORIGEN_GPS_NO_DETERMINADO, ORIGEN_GPS_ESTADIA_SIN_PLANTA)
                    ):
                        # Bloque OPERACIÓN REAL R1.1 -- causa raíz: el
                        # encabezado corporativo ("CASA MATRIZ PLANTA X")
                        # NUNCA es evidencia de origen operacional (se
                        # imprime igual sin importar la planta real de
                        # despacho). Antes de este bloque, cuando la
                        # telemetría corría con datos reales y no
                        # confirmaba una planta única (conflicto o sin
                        # evidencia GPS suficientemente cercana a
                        # ninguna geocerca conocida), se conservaba en
                        # silencio el valor que `resolver_origen_documental`
                        # había sacado del encabezado -- casi siempre
                        # "AZA RENCA", por ser la planta matriz impresa.
                        # Se elimina esa conservación: sin confirmación
                        # GPS, el origen queda explícitamente sin
                        # determinar, nunca con un valor heredado del
                        # documento. Solo aplica cuando la telemetría
                        # efectivamente corrió sobre datos reales
                        # (`estado_telemetria == SELECCIONADO`) -- si no
                        # hay servicio conectado, o el proveedor no pudo
                        # ni conectar (sin credencial, vehículo no
                        # encontrado), el comportamiento documental
                        # previo no cambia (no hay señal GPS real que lo
                        # reemplace).
                        planta_origen_id_previo = resultado_entrega.get("planta_origen_id", "")
                        # Bloque ORIGEN V3 -- CONVERGENCIA DE EVIDENCIA ANTES
                        # DE PREGUNTAR: causa raíz real (464730, lote 2) --
                        # un origen ya resuelto por categoría/destino
                        # (`resolver_planta_unica_por_categoria`, Fase 3 de
                        # `resolver_planta_origen`) es evidencia operacional
                        # determinante, no el mismo encabezado societario
                        # débil que este bloque fue diseñado para descartar.
                        # Sólo se descarta igual si la telemetría trae
                        # evidencia GPS REAL positiva apuntando a otra parte
                        # (`CONFLICTO_REAL_EN_VENTANA` con algún solape > 0%
                        # -- nunca el caso 464730, donde ambas plantas
                        # midieron 0.0% de solape, un empate en cero que no
                        # es evidencia real de nada).
                        origen_es_por_categoria = (
                            resultado_entrega.get("origen_determinado_por") == FUENTE_CATEGORIA_DESTINO_EXTERNO
                        )
                        gps_tiene_evidencia_real = conflicto_gps_tiene_evidencia_real(
                            resultado_telemetria.get("motivo_origen_gps", "")
                        )
                        preservar_origen_por_categoria = origen_es_por_categoria and not gps_tiene_evidencia_real
                        if planta_origen_id_previo and not preservar_origen_por_categoria:
                            resultado_entrega["planta_origen_id"] = ""
                            resultado_entrega["planta_origen_nombre"] = ""
                            resultado_entrega["origen_determinado_por"] = ""
                            resultado_entrega["evidencia_origen"] = resultado_telemetria.get("origen_gps", "")
                            resultado_entrega["distancia_km"] = ""
                            resultado_entrega["duracion_min"] = ""
                            resultado_entrega["proveedor_ruta"] = ""
                            resultado_entrega["estado_ruta"] = "ORIGEN_NO_DETERMINADO"
                            resultado_entrega["motivo_ruta"] = resultado_telemetria.get("origen_gps", "")
                            logger.info(
                                "telemetria-descarta-fallback-documental-v1 "
                                "planta_documental_descartada=%s origen_gps=%s",
                                planta_origen_id_previo, resultado_telemetria.get("origen_gps", ""),
                            )

                    destino_ambiguo = str(resultado_entrega.get("motivo_ruta", "")).startswith(
                        "MULTIPLES_UBICACIONES_DISPERSAS"
                    )
                    if destino_ambiguo and resultado_gps.punto_gps_destino is not None:
                        planta_para_destino = next(
                            (
                                p for p in plantas_catalogo
                                if p.planta_id == resultado_entrega.get("planta_origen_id", "")
                            ),
                            None,
                        )
                        if planta_para_destino is not None:
                            ruta_desambiguada = calcular_ruta_con_planta_conocida(
                                planta=planta_para_destino,
                                despachar_a_crudo=resultado_entrega.get("despachar_a_crudo", ""),
                                proveedor_rutas=proveedor_rutas_efectivo,
                                origen_determinado_por=resultado_entrega.get("origen_determinado_por", ""),
                                evidencia_origen=resultado_entrega.get("evidencia_origen", ""),
                                punto_gps_destino=resultado_gps.punto_gps_destino,
                                contexto_obra=str(datos.get("obra destino", "")),
                                destinos_relacion_confirmada=destinos_relacion_ruteo,
                                plantas_conocidas=plantas_catalogo,
                            )
                            if ruta_desambiguada.estado_ruta:
                                resultado_entrega.update({
                                    "direccion_entrega": ruta_desambiguada.direccion_entrega_geocodificada,
                                    "localidad_entrega": ruta_desambiguada.localidad_entrega,
                                    "region_entrega": ruta_desambiguada.region_entrega,
                                    "estado_entrega": (
                                        "RESUELTO" if ruta_desambiguada.direccion_entrega_geocodificada
                                        else resultado_entrega.get("estado_entrega", "")
                                    ),
                                    "distancia_km": ruta_desambiguada.distancia_km,
                                    "duracion_min": ruta_desambiguada.duracion_min,
                                    "proveedor_ruta": ruta_desambiguada.proveedor_ruta,
                                    "estado_ruta": ruta_desambiguada.estado_ruta,
                                    "motivo_ruta": ruta_desambiguada.motivo_ruta,
                                })
                                logger.info(
                                    "telemetria-desambigua-destino-v1 estado_ruta=%s",
                                    ruta_desambiguada.estado_ruta,
                                )
        except Exception as exc:
            logger.warning("Enriquecimiento con telemetría omitido: %s: %s", type(exc).__name__, exc)
    fin_telemetria = time.perf_counter()

    # R1: los motivos de credibilidad se detectan sobre la lectura temprana,
    # pero logística puede haber producido después un destino corroborado.
    # La lectura geométrica puede sustituir un lineal contaminado aunque
    # aún no exista punto geocodificado; la ruta pendiente se evalúa aparte.
    _revalidar_contaminacion_destino_final(
        motivos_documento, resultado_entrega, destino_lineal=destino_lineal,
    )
    # P0 destinos OCR corruptos (caso real 483859): la lectura arrastró una
    # etiqueta compuesta y ninguna lectura dejó una dirección aceptable. El
    # destino queda vacío y pendiente de revisión, nunca un OK sin destino.
    if (
        contiene_residuo_etiqueta_compuesta(destino_lineal)
        and not str(resultado_entrega.get("despachar_a_crudo") or "").strip()
        and not _despachar_a_documental_temprano()
    ):
        _motivo(MotivoRevisionDocumento.DESTINO_CONTAMINADO_POR_OTRA_SECCION)

    # Materiales AZA fase 1: código SAP por ítem y material OCR no confiable.
    # Aquí, después del enriquecimiento logístico, porque es éste el que lee
    # los bloques geométricos del documento; nunca se dispara otra lectura
    # OCR. Sólo observa: `descripcion` no cambia.
    items_material: list = []
    try:
        items_material = analizar_items_material(descripcion, textos=textos, bloques=bloques_guia)
    except Exception as exc:  # observabilidad: nunca invalida el documento
        logger.warning("Análisis de material por ítem omitido: %s: %s", type(exc).__name__, exc)
    if any(item.no_confiable for item in items_material):
        _motivo(MotivoRevisionDocumento.MATERIAL_OCR_NO_CONFIABLE)

    requiere_revision = any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos_documento)

    if recolector_decisiones is not None and carpeta_catalogos is not None:
        try:
            recolector_decisiones(detectar_decisiones_documento(
                archivo=Path(ruta).name,
                datos=datos,
                carpeta_catalogos=carpeta_catalogos,
                cliente_documental_original=str(cliente_antes_catalogo or ""),
                # R3.4: dirección documental ya resuelta por
                # `resolver_entrega_documento` más arriba (nunca una nueva
                # extracción) -- permite que DESTINO_SIN_CONFIRMAR muestre
                # "Destino leído" sin que Desktop infiera nada.
                despachar_a_documental=str(resultado_entrega.get("despachar_a_crudo", "")),
            ))
        except Exception as exc:
            logger.warning(
                "Detección de decisiones pendientes omitida: %s: %s",
                type(exc).__name__, exc,
            )

    estado_documental = "REQUIERE_REVISION" if requiere_revision else "OK"
    estado_operacional = (
        "REQUIERE_REVISION"
        if requiere_revision or _ruta_pendiente_de_resolucion(resultado_entrega.get("estado_ruta", ""))
        else "OK"
    )
    fin_documento = time.perf_counter()
    metricas = {
        "carga_preprocesamiento_seg": 0.0,
        "ocr_seg": round(fin_ocr - inicio_ocr, 4),
        "extraccion_parsing_seg": round(fin_extraccion - fin_ocr, 4),
        "resolucion_corroboracion_seg": round(fin_resolucion - fin_extraccion, 4),
        "atlas_ia_seg": 0.0,
        "geocodificacion_routing_seg": round(fin_rutas - inicio_rutas, 4),
        "telemetria_seg": round(fin_telemetria - inicio_telemetria, 4),
        "total_documento_seg": round(fin_documento - inicio_documento, 4),
    }
    if orientacion is not None and orientacion.diagnostico:
        metricas["orientacion_documental"] = orientacion.diagnostico
    if resoluciones_convergentes:
        # Auditoría de la resolución silenciosa por convergencia (Bloque
        # A): valor OCR original + canónico aplicado + método + evidencias
        # + confianza -- el OCR nunca se pierde aunque el canónico se haya
        # aplicado solo.
        metricas["resoluciones_convergentes"] = resoluciones_convergentes
    if patentes_por_asignacion:
        metricas["patentes_por_asignacion_chofer"] = patentes_por_asignacion
    if (patentes_ocr_leidas["patente_tracto"] != str(datos.get("patente del tracto", "No encontrado"))
            or patentes_ocr_leidas["patente_rampla"] != str(datos.get("patente del carro", "No encontrado"))):
        metricas["patentes_ocr_leidas"] = patentes_ocr_leidas
    if desempates_vehiculo:
        # Observabilidad del desempate de VEHÍCULO (Bloque E3): candidatos
        # considerados, evidencias/fuentes independientes por candidato,
        # contradicciones, método (CONTEXTO_DETERMINISTA / ABSTENCION_
        # AMBIGUA), valor OCR original y valor canónico aplicado -- también
        # cuando Atlas se abstuvo.
        metricas["desempates_vehiculo"] = desempates_vehiculo
    if reclasificacion_patentes is not None:
        metricas["reclasificacion_patentes"] = reclasificacion_patentes
    if recuperacion_cliente_documental is not None:
        # Auditoría de la recuperación del cliente por cabecera documental:
        # nombre/RUT/código leídos + cliente maestro + vía y corroboraciones.
        metricas["recuperacion_cliente_documental"] = recuperacion_cliente_documental
    if items_material:
        # Trazabilidad por ítem: texto OCR original, código SAP y cómo se
        # asoció, confianza OCR, señales y advertencias.
        metricas["material_items"] = [item.como_dict() for item in items_material]
    if material_descartado is not None:
        metricas["material_contaminado_descartado"] = material_descartado

    # Bloque C1 -- peso: se calcula aquí (antes del `return`, no dentro
    # del propio diccionario) para poder evaluar su credibilidad y
    # agregar el motivo informativo correspondiente ANTES de que
    # `motivos_revision_documento` (más abajo) se una a partir de
    # `motivos_documento` -- nunca reemplaza `peso_kg`, sólo puede
    # sumarle una advertencia trazable (ver `MOTIVOS_NO_BLOQUEANTES`:
    # nunca fuerza revisión completa del documento).
    peso_kg_final = (
        _normalizar_peso_kg(datos.get("peso"))
        if _normalizar_peso_kg(datos.get("peso")) != "No encontrado"
        else extraer_peso_kg_etiquetado(textos)
    )
    if peso_kg_final == "No encontrado":
        peso_kg_final = extraer_peso_kg_corroborado_tara_bruto(textos)
        if peso_kg_final != "No encontrado":
            metodos_documento.add("PESO_KG_CORROBORADO_BRUTO_MENOS_TARA")
    # Bloque O2 -- reexamina (nunca adivina) contra evidencia geométrica
    # independiente antes de aceptar un peso cuya lectura fue de baja
    # confianza; ver docstring de `_reexaminar_peso_por_baja_confianza`.
    # `_peso_tiene_forma_sospechosa` es un chequeo de texto puro (sin
    # bloques) para decidir SI VALE LA PENA cargar `bloques_guia` -- la
    # gran mayoría de los documentos no tiene esta forma y nunca debe
    # pagar el costo de esa lectura (ver comentario "Bloque P2 SPAWN/IPC"
    # arriba; varios tests verifican explícitamente que no se llame sin
    # necesidad real).
    motivo_correccion_peso = None
    if _peso_tiene_forma_sospechosa(peso_kg_final):
        if bloques_guia is None:
            bloques_guia = _leer_bloques_con_estado()
        peso_kg_final, motivo_correccion_peso = _reexaminar_peso_por_baja_confianza(
            peso_kg_final, bloques_guia
        )
    if motivo_correccion_peso:
        metodos_documento.add(motivo_correccion_peso)
        _motivo(MotivoRevisionDocumento.PESO_CORREGIDO_POR_BAJA_CONFIANZA_OCR)
    if evaluar_credibilidad_peso(peso_kg_final).nivel != NivelCredibilidad.CONFIABLE:
        _motivo(MotivoRevisionDocumento.PESO_OPERACIONALMENTE_ATIPICO)

    resultado = {
        "numero_guia": str(datos.get("número de guía", "No encontrado")),
        "numero_transporte": str(datos.get("número de transporte", "No encontrado")),
        "fecha": fecha_actual,
        "chofer": str(datos.get("chofer", "No encontrado")),
        "rut_chofer": str(datos.get("RUT del chofer", "No encontrado")),
        "cliente": str(datos.get("cliente", "No encontrado")),
        "obra_destino": str(datos.get("obra destino", "No encontrado")),
        "patente_tracto": str(datos.get("patente del tracto", "No encontrado")),
        "patente_rampla": str(datos.get("patente del carro", "No encontrado")),
        "descripcion_material": descripcion,
        "tipo_carga": tipo_carga_preliminar,
        "indicador_revision": "REVISAR" if requiere_revision else "OK",
        # Bloque ESTADOS S2: calidad del dato (por qué, si acaso, requiere
        # revisión) separada de trazabilidad del método (cómo se obtuvo el
        # valor final). Ninguna columna reemplaza a `indicador_revision`
        # (compatibilidad hacia atrás intacta) -- se agregan al final.
        "motivos_revision_documento": " | ".join(motivos_documento),
        "metodos_recuperacion_documento": " | ".join(sorted(metodos_documento)),
        "estado_documental": estado_documental,
        "estado_operacional": estado_operacional,
        "metricas_procesamiento_json": json.dumps(metricas, ensure_ascii=False, sort_keys=True),
        "resultado_atlas_ia_json": "",
        "evidencia_documentos_relacionados": "",
        "senal_calidad_captura": senal_calidad_captura,
        # Bloque O1: peso y horarios operacionales. La ausencia de estos
        # datos NUNCA por sí sola invalida el documento (no participan en
        # `requiere_revision`) -- "No encontrado"/"No determinada" ya es
        # el motivo trazable, sin degradar documentos que antes de este
        # bloque quedaban OK.
        "peso_kg": peso_kg_final,
        "hora_entrada_aza": str(datos.get("hora de entrada", "No encontrado")),
        "hora_salida_aza": str(datos.get("hora de salida", "No encontrado")),
        "permanencia_minutos": _calcular_permanencia_minutos(
            datos.get("hora de entrada"), datos.get("hora de salida")
        ),
        **resultado_entrega,
        **resultado_telemetria,
        # Bloque RUT CLIENTE V1 -- mismo criterio que `rut_chofer`: valor
        # final ya validado (dígito verificador correcto) o "No
        # encontrado". El estado de validación/corroboración vive en
        # `motivos_revision_documento` (RUT_CLIENTE_INVALIDO,
        # CLIENTE_SIN_CORROBORAR, CLIENTE_NUEVA_ENTIDAD_NO_CATALOGADA) y
        # el método de recuperación en `metodos_recuperacion_documento`
        # -- no se duplica esa información acá.
        "rut_cliente": str(datos.get("RUT del cliente", "No encontrado")),
        "codigo_cliente": str(datos.get("código cliente", "No encontrado")),
        "cod_destinatario": str(datos.get("cod destinatario", "No encontrado")),
        # Bloque P0 CASO B -- timestamp real de ingesta (ver docstring de
        # `reloj` arriba). ISO-8601 UTC, para que ordenar/comparar por
        # texto ya sea correcto sin parsear.
        "fecha_ingesta_utc": reloj().astimezone(timezone.utc).isoformat(),
    }
    contexto_traza = _CONTEXTO_TRAZA_OCR.get()
    directorio_traza_efectivo = (
        directorio_trazas_ocr
        if directorio_trazas_ocr is not None
        else (contexto_traza[0] if contexto_traza is not None else None)
    )
    referencia_traza_efectiva = (
        referencia_imagen_traza
        if referencia_imagen_traza is not None
        else (contexto_traza[1] if contexto_traza is not None else Path(ruta).name)
    )
    if directorio_traza_efectivo is not None:
        try:
            persistir_traza_ocr(
                directorio=directorio_traza_efectivo,
                referencia_imagen=referencia_traza_efectiva,
                textos=textos,
                bloques=bloques_guia,
                estado_bloques=estado_bloques_ocr,
                proveedor=proveedor,
                identificadores={
                    "numero_guia": resultado["numero_guia"],
                    "numero_transporte": resultado["numero_transporte"],
                },
            )
        except Exception as exc:
            # La evidencia es diagnóstica, no una dependencia de extracción:
            # un medio sin permisos o lleno no puede impedir el documento.
            logger.warning(
                "Traza OCR no persistida para %s: %s: %s",
                referencia_traza_efectiva,
                type(exc).__name__,
                exc,
            )
    return resultado


def _leer_filas_csv(ruta_csv: Path) -> list[dict[str, str]]:
    with Path(ruta_csv).open("r", newline="", encoding="utf-8-sig") as archivo:
        return list(csv.DictReader(archivo, delimiter=";"))


def _archivos_ya_procesados(ruta_csv: Path) -> set[str]:
    if not ruta_csv.exists():
        return set()
    with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
        return {
            fila.get("archivo", "")
            for fila in csv.DictReader(archivo, delimiter=";")
            if fila.get("archivo")
        }


def _identidades_documentales_existentes(ruta_csv: Path) -> set[tuple[str, str]]:
    """Índice de sólo lectura para el gate Desktop de reingesta confirmada."""
    if not ruta_csv.is_file() or ruta_csv.stat().st_size == 0:
        return set()
    with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
        return {
            (str(fila.get("numero_guia", "")), str(fila.get("numero_transporte", "")))
            for fila in csv.DictReader(archivo, delimiter=";")
        }


def _archivos_por_identidad_documental(ruta_csv: Path) -> dict[tuple[str, str], list[str]]:
    """(guía, transporte) -> `archivo` de las filas YA persistidas con esa
    identidad. Sólo lectura; base para asociar evidencia adicional."""
    salida: dict[tuple[str, str], list[str]] = {}
    if not ruta_csv.is_file() or ruta_csv.stat().st_size == 0:
        return salida
    with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
        for fila in csv.DictReader(archivo, delimiter=";"):
            identidad = (str(fila.get("numero_guia", "")).strip(), str(fila.get("numero_transporte", "")).strip())
            if all(identidad) and str(fila.get("archivo", "")).strip():
                salida.setdefault(identidad, []).append(str(fila["archivo"]).strip())
    return salida


# Bloque RELECTURA CON EVIDENCIA MEJOR (caso real 474699) -- Desktop copia
# cada arrastre a su propio lote, pero la ingesta omitía cualquier archivo
# cuyo nombre ya tuviera fila, sin mirar su contenido: una foto mejor de una
# guía ya ingresada quedaba guardada y jamás se leía. Una foto con el mismo
# `archivo` y OTRO contenido es una relectura: se extrae con el pipeline de
# siempre y sólo reemplaza la extracción vigente si identifica el mismo
# documento y no pierde información (ver `_evaluar_relectura`).
_CAMPOS_INFORMACION_RELECTURA = (
    "numero_guia", "numero_transporte", "fecha", "chofer", "rut_chofer", "cliente", "rut_cliente",
    "obra_destino", "despachar_a_crudo", "patente_tracto", "patente_rampla", "descripcion_material", "peso_kg",
)
_AUSENTES_RELECTURA = {"", "No encontrado", "REVISAR", "Ilegible"}
# Versión de las reglas de relectura: un rechazo registrado con reglas
# anteriores se reevalúa si el mismo contenido vuelve a ingresar.
# v3 (P0 16/12/2026): contraste campo a campo -- dos valores confiables
# distintos son una contradicción que va a Revisión, nunca un reemplazo.
RELECTURA_REGLAS_VERSION = 3
# Campos ESTRUCTURADOS que una relectura mejor puede no haber leído y que se
# conservan de la evidencia anterior sólo si allí eran válidos y sin motivo
# de revisión propio (nunca texto libre: un nombre/dirección ilegible de una
# foto peor no se arrastra a la extracción buena).
_CAMPOS_CONSERVABLES_RELECTURA: dict[str, tuple[object, tuple[str, ...]]] = {
    "fecha": (lambda v: bool(re.fullmatch(r"\d{2}-\d{2}-\d{4}", v)), ("FECHA_SIN_CORROBORAR",)),
    "rut_chofer": (lambda v: validar_rut_chileno(v).estado == EstadoValidacion.VALIDO, ("RUT_CHOFER_INVALIDO",)),
    "rut_cliente": (lambda v: validar_rut_chileno(v).estado == EstadoValidacion.VALIDO,
                    ("RUT_CLIENTE_INVALIDO", "RUT_CLIENTE_CONTRADICE_CATALOGO")),
    "codigo_cliente": (lambda v: v not in _AUSENTES_RELECTURA, ()),
    "patente_tracto": (lambda v: bool(re.fullmatch(r"[A-Z]{2,4}\d{2,4}", v)), ("PATENTE_SIN_HOMOLOGAR", "PATENTE_AMBIGUA")),
    "patente_rampla": (lambda v: bool(re.fullmatch(r"[A-Z]{2,4}\d{2,4}", v)), ("PATENTE_SIN_HOMOLOGAR", "PATENTE_AMBIGUA")),
    "peso_kg": (lambda v: bool(re.fullmatch(r"\d{2,6}", v)),
                ("PESO_OPERACIONALMENTE_ATIPICO", "PESO_CORREGIDO_POR_BAJA_CONFIANZA_OCR")),
}
# Dígitos que el OCR confunde entre sí (forma similar). Sólo con ellos un
# número de transporte distinto puede ser el MISMO documento mal leído.
_DIGITOS_CONFUNDIBLES_OCR = {frozenset(par) for par in ("38", "68", "36", "08", "06", "17", "56", "59", "89", "13")}
CONFIANZA_MINIMA_TRANSPORTE_RELECTURA = 0.98
MARGEN_CONFIANZA_TRANSPORTE_RELECTURA = 0.05


def _transportes_confundibles(a: str, b: str) -> bool:
    if len(a) != len(b) or not (a.isdigit() and b.isdigit()) or a == b:
        return False
    diferencias = [(x, y) for x, y in zip(a, b) if x != y]
    return len(diferencias) <= 2 and all(frozenset(par) in _DIGITOS_CONFUNDIBLES_OCR for par in diferencias)


def _confianza_ocr_de_valor(ruta_traza: Path, valor: str) -> float | None:
    """Mayor confianza OCR con que la traza leyó literalmente `valor`."""
    try:
        traza = json.loads(Path(ruta_traza).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ocr = traza.get("ocr") or {}
    confianzas = [
        float(item.get("confianza") or 0)
        for clave in ("lineas", "bloques") for item in (ocr.get(clave) or [])
        if isinstance(item, Mapping) and re.sub(r"[^0-9A-Z]", "", str(item.get("texto", "")).upper()) == valor
    ]
    return max(confianzas) if confianzas else None


# Motivos (por prefijo) con que la extracción vigente ya declaraba en duda un
# campo de texto: perderlo en una relectura mejor no degrada nada.
_PREFIJOS_DUDA_POR_CAMPO = {
    "numero_transporte": ("TRANSPORTE_",), "fecha": ("FECHA_",), "chofer": ("CHOFER_",),
    "rut_chofer": ("RUT_CHOFER_", "CHOFER_"), "cliente": ("CLIENTE_",), "rut_cliente": ("RUT_CLIENTE_", "CLIENTE_"),
    "obra_destino": ("OBRA_DESTINO_",), "despachar_a_crudo": ("DESTINO_", "OBRA_DESTINO_"),
    "patente_tracto": ("PATENTE_",), "patente_rampla": ("PATENTE_",), "descripcion_material": ("MATERIAL_",),
    "peso_kg": ("PESO_",),
}


def _campo_en_duda(fila: Mapping[str, str], campo: str) -> bool:
    prefijos = _PREFIJOS_DUDA_POR_CAMPO.get(campo, ())
    return any(m.startswith(prefijos) for m in _motivos(fila)) if prefijos else False


def _campo_conservable(fila: Mapping[str, str], campo: str) -> bool:
    regla = _CAMPOS_CONSERVABLES_RELECTURA.get(campo)
    valor = str(fila.get(campo, "")).strip()
    return bool(regla) and valor not in _AUSENTES_RELECTURA and regla[0](valor) and not _motivos(fila) & set(regla[1])


def _relectura_mejor(fila_vigente: Mapping[str, str], fila_nueva: Mapping[str, str]) -> bool:
    """La extracción nueva no agrega dudas y resuelve al menos una: sus
    motivos de revisión son un subconjunto ESTRICTO de los vigentes."""
    nuevos, vigentes = _motivos(fila_nueva), _motivos(fila_vigente)
    return MotivoRevisionDocumento.DOCUMENTO_DEGRADADO.value not in nuevos and nuevos < vigentes


def _raiz_atlas_para_relectura(raiz_lote: Path, ruta_csv: Path) -> Path | None:
    """Sólo en la operación real (lote bajo ``<raiz>/operacion/entradas`` y
    dataset en ``<raiz>/operacion/actual``) una relectura puede volverse la
    evidencia vigente; en cualquier otra salida se conserva la omisión."""
    raiz_atlas = raiz_desde_actual(ruta_csv.parent)
    if raiz_atlas is None or raiz_lote.parent.resolve() != (raiz_atlas / "operacion" / "entradas").resolve():
        return None
    return raiz_atlas


def _motivos(fila: Mapping[str, object]) -> set[str]:
    return {m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()}


def _evaluar_relectura(
    fila_vigente: Mapping[str, str], fila_nueva: Mapping[str, str], *, identidades_existentes: set[tuple[str, str]],
    confianzas_transporte: tuple[float | None, float | None] = (None, None),
) -> str:
    """Motivo de rechazo de la extracción nueva frente a la vigente, o ""
    si puede reemplazarla. Nunca compara textos de forma aproximada.

    Mismo `archivo` y misma guía con un número de transporte distinto sólo
    es el MISMO documento si ambos números difieren en dígitos que el OCR
    confunde y la captura nueva lo lee con confianza alta y claramente
    mayor (`confianzas_transporte` = (vigente, nueva), de sus trazas OCR);
    si no, conflicto real: se conserva la vigente (y su Revisión)."""
    if fila_nueva.get("estado_procesamiento") != "OK":
        return "EXTRACCION_FALLIDA"
    identidad_vigente = (str(fila_vigente.get("numero_guia", "")).strip(), str(fila_vigente.get("numero_transporte", "")).strip())
    identidad_nueva = (str(fila_nueva.get("numero_guia", "")).strip(), str(fila_nueva.get("numero_transporte", "")).strip())
    if any(v in _AUSENTES_RELECTURA for v in identidad_nueva):
        return "NO_IDENTIFICABLE"
    vigente_completa = all(v not in _AUSENTES_RELECTURA for v in identidad_vigente)
    if vigente_completa and identidad_nueva != identidad_vigente:
        confianza_vigente, confianza_nueva = confianzas_transporte
        transporte_releido = (
            identidad_nueva[0] == identidad_vigente[0]
            and _transportes_confundibles(identidad_vigente[1], identidad_nueva[1])
            and identidad_nueva not in identidades_existentes
            and confianza_nueva is not None and confianza_nueva >= CONFIANZA_MINIMA_TRANSPORTE_RELECTURA
            and (confianza_vigente is None
                 or confianza_nueva - confianza_vigente >= MARGEN_CONFIANZA_TRANSPORTE_RELECTURA)
        )
        if not transporte_releido:
            return "IDENTIDAD_DISTINTA"
    if not vigente_completa and identidad_nueva in identidades_existentes:
        return "IDENTIDAD_DE_OTRO_DOCUMENTO"
    if (
        MotivoRevisionDocumento.DOCUMENTO_DEGRADADO.value in _motivos(fila_nueva)
        and MotivoRevisionDocumento.DOCUMENTO_DEGRADADO.value not in _motivos(fila_vigente)
    ):
        return "EVIDENCIA_PEOR:DOCUMENTO_DEGRADADO"
    perdidos = [
        campo for campo in _CAMPOS_INFORMACION_RELECTURA
        if str(fila_vigente.get(campo, "")).strip() not in _AUSENTES_RELECTURA
        and str(fila_nueva.get(campo, "")).strip() in _AUSENTES_RELECTURA
    ]
    if perdidos:
        # Sólo una relectura MEJOR puede no haber leído algo, y únicamente si
        # cada dato no leído se conserva de la evidencia anterior
        # (estructurado válido) o allí ya estaba en duda (motivo de revisión
        # propio). Un dato bueno nunca se pierde por una lectura nueva.
        no_cubiertos = [
            campo for campo in perdidos
            if not _campo_conservable(fila_vigente, campo) and not _campo_en_duda(fila_vigente, campo)
        ]
        if not _relectura_mejor(fila_vigente, fila_nueva) or no_cubiertos:
            return "EVIDENCIA_PEOR:CAMPOS_PERDIDOS=" + ",".join(no_cubiertos or perdidos)
    return ""


def evaluar_nueva_evidencia(
    fila_vigente: Mapping[str, str], fila_nueva: Mapping[str, str], *, identidades_existentes: set[tuple[str, str]],
    aplicaciones: list[Mapping[str, object]] | None = None,
    confianzas_transporte: tuple[float | None, float | None] = (None, None), exigir_mejora: bool = False,
) -> tuple[str, dict[str, list[str]], dict[str, str]]:
    """P0 16/12/2026 -- política ÚNICA para una foto nueva de un documento ya
    registrado (Desktop con el mismo nombre o con otro, Mobile reenvío).

    Devuelve ``(motivo_rechazo, contradicciones, conservar)``. Sobre la
    política de relectura existente (`_evaluar_relectura`) agrega el
    contraste campo a campo (`reproceso_evidencia.comparar_evidencias`):

    - un campo fijado por una persona nunca se contrasta (lo conserva
      `_promover_relectura`);
    - vigente ausente/en duda y nueva confiable -> corrección concluyente;
    - vigente confiable y nueva distinta y también confiable ->
      ``CONTRADICCION``: nada se reemplaza y el llamador envía el documento
      a Revisión con `contradicciones` ({campo: [vigente, nueva]});
    - vigente confiable y nueva distinta pero dudosa -> no concluyente;
    - texto libre equivalente -> se conserva el vigente (`conservar`).

    `exigir_mejora`: la foto debe además resolver alguna duda sin agregar
    ninguna (`_relectura_mejor`), como un reenvío Mobile."""
    from atlas_core.reproceso_evidencia import (
        campos_con_decision_humana, comparar_evidencias, contradiccion_de_transporte,
    )
    humanos = campos_con_decision_humana(list(aplicaciones or []), fila_vigente)
    motivo = _evaluar_relectura(
        fila_vigente, fila_nueva, identidades_existentes=identidades_existentes,
        confianzas_transporte=confianzas_transporte,
    )
    if motivo == "IDENTIDAD_DISTINTA":
        transporte = contradiccion_de_transporte(
            fila_vigente, fila_nueva, identidades_existentes=identidades_existentes,
            transporte_con_decision_humana="numero_transporte" in humanos,
        )
        # Conserva el prefijo histórico IDENTIDAD_DISTINTA en el registro.
        return (("IDENTIDAD_DISTINTA:CONTRADICCION_TRANSPORTE", {"numero_transporte": transporte}, {})
                if transporte else (motivo, {}, {}))
    if motivo and not motivo.startswith("EVIDENCIA_PEOR:"):
        return motivo, {}, {}  # identidad no aceptada o extracción fallida
    # Misma identidad: una contradicción entre valores confiables va a
    # Revisión aunque la foto sea peor en otros campos.
    comparacion = comparar_evidencias(fila_vigente, fila_nueva, campos_con_decision_humana=humanos,
                                      nueva_estrictamente_mejor=_relectura_mejor(fila_vigente, fila_nueva))
    if comparacion.contradicciones:
        return "CONTRADICCION:" + ",".join(sorted(comparacion.contradicciones)), comparacion.contradicciones, {}
    if motivo:
        return motivo, {}, {}
    if comparacion.no_concluyentes:
        return "EVIDENCIA_NO_CONCLUYENTE:" + ",".join(sorted(comparacion.no_concluyentes)), {}, {}
    # Una foto que agrega dudas nunca reemplaza a la vigente (sus motivos
    # pasarían a ser los del documento): no degrada lo ya correcto.
    from atlas_core.reproceso_evidencia import MOTIVOS_CONTRADICCION
    nuevos = _motivos(fila_nueva) - _motivos(fila_vigente) - MOTIVOS_CONTRADICCION
    if nuevos:
        return "EVIDENCIA_PEOR:MOTIVOS_NUEVOS=" + ",".join(sorted(nuevos)), {}, {}
    if exigir_mejora and not (_relectura_mejor(fila_vigente, fila_nueva) or comparacion.corregibles):
        return "SIN_MEJORA", {}, {}
    return "", {}, comparacion.conservar


def _conservar_de_evidencia_anterior(
    fila_vigente: Mapping[str, str], reemplazo: dict[str, str],
) -> dict[str, str]:
    """Campos estructurados que la relectura no leyó pero la evidencia
    anterior sí, válidos y sin motivo de revisión propio: se conservan (una
    lectura que no ve un dato no lo borra). Devuelve {campo: valor}."""
    motivos_vigentes = _motivos(fila_vigente)
    conservados: dict[str, str] = {}
    for campo, (es_valido, motivos_campo) in _CAMPOS_CONSERVABLES_RELECTURA.items():
        anterior = str(fila_vigente.get(campo, "")).strip()
        if (
            str(reemplazo.get(campo, "")).strip() in _AUSENTES_RELECTURA
            and anterior not in _AUSENTES_RELECTURA and es_valido(anterior)
            and not motivos_vigentes & set(motivos_campo)
        ):
            reemplazo[campo] = anterior
            conservados[campo] = anterior
    return conservados


def _promover_relectura(
    ruta_csv: Path, *, archivo: str, fila_nueva: Mapping[str, str],
    conservados: dict[str, str] | None = None, conservar_vigentes: Mapping[str, str] | None = None,
) -> dict[str, list[str]]:
    """Reemplaza EN SU LUGAR la fila de `archivo` por la extracción nueva
    (nunca agrega una fila). Un campo con decisión humana en el ledger
    conserva su valor vigente; `fecha_ingesta_utc` sigue siendo la del
    documento. Devuelve {campo: [antes, después]} de lo que cambió."""
    from atlas_core.revalidacion_documental import (
        _escribir_filas_completas, _hay_decision_humana_para_campo, _leer_filas,
    )

    try:
        aplicaciones = json.loads((ruta_csv.parent / "decisiones_aplicadas.json").read_text(encoding="utf-8"))
        aplicaciones = [a for a in aplicaciones.get("aplicaciones", []) if isinstance(a, Mapping)]
    except (OSError, ValueError, AttributeError):
        aplicaciones = []
    with bloqueo_sesion(ruta_csv.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta_csv)
        indices = [i for i, f in enumerate(filas) if str(f.get("archivo", "")) == archivo]
        if len(indices) != 1:
            raise ValueError(f"Relectura de {archivo!r}: se esperaba una fila, hay {len(indices)}")
        vigente = filas[indices[0]]
        reemplazo = {columna: str(fila_nueva.get(columna, "")) for columna in COLUMNAS}
        reemplazo["archivo"] = archivo
        reemplazo["fecha_ingesta_utc"] = str(vigente.get("fecha_ingesta_utc", "")) or reemplazo["fecha_ingesta_utc"]
        anotar_fecha_recepcion(reemplazo, fecha_recepcion_de(vigente))
        for columna in COLUMNAS:
            if _hay_decision_humana_para_campo(aplicaciones, fila=vigente, campo=columna):
                reemplazo[columna] = str(vigente.get(columna, ""))
        conservados_ahora = _conservar_de_evidencia_anterior(vigente, reemplazo)
        # Texto libre equivalente (P0 16/12/2026): la variante OCR nueva no
        # reemplaza un valor vigente confiable.
        for campo, valor in dict(conservar_vigentes or {}).items():
            if campo in reemplazo and str(vigente.get(campo, "")) == valor:
                reemplazo[campo] = valor
                conservados_ahora[campo] = valor
        if conservados is not None:
            conservados.update(conservados_ahora)
        cambios = {
            campo: [str(vigente.get(campo, "")), reemplazo[campo]]
            for campo in _CAMPOS_INFORMACION_RELECTURA
            if str(vigente.get(campo, "")) != reemplazo[campo]
        }
        filas[indices[0]] = reemplazo
        _escribir_filas_completas(ruta_csv, filas)
    return cambios


def _instalar_traza_relectura(
    directorio_trazas: Path, directorio_relectura: Path, identificador: str, *, sha_anterior: str,
    identificador_nuevo: str | None = None, conservar_origen: bool = False,
) -> None:
    """La traza OCR se indexa por `archivo`: al promoverse una relectura,
    la de la evidencia anterior se conserva como copia y la nueva pasa a
    ser la del documento."""
    from atlas_core.trazabilidad_ocr import ruta_traza_ocr

    traza = ruta_traza_ocr(directorio_trazas, identificador)
    nueva = ruta_traza_ocr(directorio_relectura, identificador_nuevo or identificador)
    if traza.is_file():
        copia = traza.with_name(f"{traza.stem}--anterior-{(sha_anterior or 'desconocido')[:16]}{traza.suffix}")
        if not copia.exists():
            copia.write_bytes(traza.read_bytes())
    if nueva.is_file() and conservar_origen:
        # Foto con otro nombre: su traza sigue indexada por su propio nombre
        # (trazabilidad de esa evidencia) y además pasa a ser la del documento.
        traza.parent.mkdir(parents=True, exist_ok=True)
        traza.write_bytes(nueva.read_bytes())
    elif nueva.is_file():
        traza.parent.mkdir(parents=True, exist_ok=True)
        os.replace(nueva, traza)
        for carpeta in (nueva.parent, nueva.parent.parent):
            try:
                carpeta.rmdir()  # sólo si quedó vacía
            except OSError:
                break


def descartar_decisiones_de_relecturas_promovidas(
    decisiones: Iterable[Mapping[str, object]], relecturas: Iterable[Mapping[str, object]],
) -> list[Mapping[str, object]]:
    """Relectura promovida: las preguntas vigentes de ese documento se
    hicieron sobre la extracción reemplazada. Las que la nueva extracción
    siga necesitando las trae su propio lote (o las re-detecta la
    reconciliación); las ya respondidas viven en el ledger."""
    archivos = {str(r.get("archivo", "")) for r in relecturas if r.get("resultado") == RELECTURA_PROMOVIDA}
    return [d for d in decisiones if str((d.get("documento") or {}).get("archivo", "")) not in archivos]


def _asociar_pagina_pdf_como_evidencia_adicional(
    *, identificador: str, pagina: PaginaPdfRasterizada | None, fila: Mapping[str, object],
    archivos_por_identidad: Mapping[tuple[str, str], list[str]], raiz: Path, ruta_csv: Path,
    resumen: dict[str, object], aplicar: bool = True,
) -> dict[str, object] | None:
    """Una página PDF omitida por reingesta (misma guía+transporte ya
    existente) queda como evidencia ADICIONAL del documento existente -- sólo
    si ese documento es inequívoco (exactamente una fila con esa identidad).
    Nunca crea fila/viaje ni toca la fila existente. Imágenes: sin cambios.
    `aplicar=False` (asociación retroactiva en simulación) calcula el MISMO
    registro sin escribirlo. Devuelve lo registrado (o simulado)."""
    if pagina is None:
        return None
    identidad = (str(fila.get("numero_guia", "")).strip(), str(fila.get("numero_transporte", "")).strip())
    existentes = archivos_por_identidad.get(identidad, [])
    if len(existentes) != 1:
        resumen["evidencias_adicionales_ambiguas"].append(identificador)
        print(f"    EVIDENCIA ADICIONAL NO ASOCIADA (ambigua: {len(existentes)} documentos con esa guía+transporte).")
        return None
    referencia, _ = separar_identificador_pagina_pdf(identificador)
    directorio = directorio_evidencia_pdf_para_dataset(ruta_csv)
    asociacion = construir_asociacion_evidencia_adicional(
        documento={"archivo": existentes[0], "numero_guia": identidad[0], "numero_transporte": identidad[1]},
        identificador=identificador, ruta_original=raiz / referencia, pagina=pagina.pagina,
        imagen_tecnica=pagina.ruta_imagen.name, sha256_imagen=pagina.sha256_imagen,
        metodo=pagina.metodo, lote=raiz.name,
    )
    nueva = (
        registrar_evidencia_adicional(directorio, asociacion) if aplicar
        else not evidencia_adicional_ya_registrada(directorio, asociacion)
    )
    registro = {
        "archivo": identificador, "documento": existentes[0], "numero_guia": identidad[0],
        "numero_transporte": identidad[1], "nueva": nueva, "asociacion": asociacion,
    }
    resumen["evidencias_adicionales"].append(registro)
    if not nueva:
        estado = "YA ASOCIADA"
    else:
        estado = "ASOCIADA" if aplicar else "SE ASOCIARIA (simulacion)"
    print(f"    EVIDENCIA ADICIONAL {estado} al documento existente {existentes[0]!r}.")
    return registro


def asociar_evidencias_pdf_de_lote(
    *, raiz_atlas: str | Path, lote: str, aplicar: bool = False,
) -> dict[str, object]:
    """Asociación RETROACTIVA de evidencia adicional para un lote Desktop ya
    ingresado (p. ej. antes de existir `evidencias_adicionales.json`), SIN
    OCR ni reingesta: por cada página PDF del lote sin fila propia, toma la
    identidad que el OCR ya extrajo en su momento (traza OCR de esa página:
    los mismos `numero_guia`/`numero_transporte` finales que usó la
    compuerta de reingesta) y aplica EXACTAMENTE las mismas validaciones y
    el mismo registro que una reingesta actual. `aplicar=False` (por
    defecto): simulación, no escribe nada. Nunca toca el dataset."""
    from atlas_core.trazabilidad_ocr import ruta_traza_ocr

    raiz = Path(raiz_atlas)
    carpeta_lote = raiz / "operacion" / "entradas" / lote
    ruta_csv = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    if not carpeta_lote.is_dir():
        raise FileNotFoundError(f"No existe el lote {lote!r}: {carpeta_lote}")
    directorio_pdf = directorio_evidencia_pdf_para_dataset(ruta_csv)
    directorio_trazas = _directorio_trazas_ocr_para_salida(ruta_csv)
    ya_procesados = _archivos_ya_procesados(ruta_csv)
    identidades_existentes = _identidades_documentales_existentes(ruta_csv)
    archivos_por_identidad = _archivos_por_identidad_documental(ruta_csv)
    resumen: dict[str, object] = {
        "lote": lote, "aplicar": aplicar, "evidencias_adicionales": [],
        "evidencias_adicionales_ambiguas": [], "omitidas": [],
    }

    def omitir(identificador: str, motivo: str) -> None:
        resumen["omitidas"].append({"archivo": identificador, "motivo": motivo})

    for ruta in sorted(p for p in carpeta_lote.iterdir() if p.is_file()):
        if detectar_mime_documento(ruta) != MIME_PDF:
            continue
        referencia = ruta.relative_to(carpeta_lote).as_posix()
        sha = hashlib.sha256(ruta.read_bytes()).hexdigest()
        manifiestos = [
            m for m in leer_manifiestos_pdf(directorio_pdf, referencia)
            if m.get("original_pdf", {}).get("sha256") == sha
        ]
        if len(manifiestos) != 1:
            omitir(referencia, "SIN_MANIFIESTO_UNICO")
            continue
        for entrada in manifiestos[0].get("paginas", []):
            numero = int(entrada.get("pagina"))
            identificador = identificador_pagina_pdf(referencia, numero)
            if identificador in ya_procesados:
                omitir(identificador, "DOCUMENTO_CON_FILA_PROPIA")
                continue
            png, _, motivo_pagina = verificar_pagina_derivada(directorio_pdf, manifiestos[0], numero)
            if motivo_pagina != PAGINA_OK or png is None:
                omitir(identificador, f"DERIVADO_{motivo_pagina}")
                continue
            try:
                traza = json.loads(ruta_traza_ocr(directorio_trazas, identificador).read_text(encoding="utf-8"))
                identidad = traza.get("identificadores_extraidos") or {}
            except (OSError, ValueError):
                identidad = {}
            fila = {
                "numero_guia": str(identidad.get("numero_guia", "")),
                "numero_transporte": str(identidad.get("numero_transporte", "")),
            }
            if clasificar_reingesta_documental(
                numero_guia=fila["numero_guia"], numero_transporte=fila["numero_transporte"],
                identidades_existentes=identidades_existentes,
            ) is not ClasificacionDuplicado.DUPLICADO_CONFIRMADO:
                omitir(identificador, "SIN_IDENTIDAD_DE_REINGESTA_VALIDA")
                continue
            pagina = PaginaPdfRasterizada(
                numero, png, str(entrada.get("sha256_imagen", "")),
                metodo=str(entrada.get("metodo", "OCR")),
            )
            _asociar_pagina_pdf_como_evidencia_adicional(
                identificador=identificador, pagina=pagina, fila=fila,
                archivos_por_identidad=archivos_por_identidad, raiz=carpeta_lote, ruta_csv=ruta_csv,
                resumen=resumen, aplicar=aplicar,
            )
    return resumen


def fecha_recepcion_de(fila: Mapping[str, object]) -> str:
    """`fecha_recepcion_utc` guardada en `metricas_procesamiento_json`, o ""."""
    try:
        metricas = json.loads(str(fila.get("metricas_procesamiento_json") or "{}"))
    except ValueError:
        return ""
    return str(metricas.get("fecha_recepcion_utc") or "") if isinstance(metricas, dict) else ""


def anotar_fecha_recepcion(datos: dict, recibido_en: object) -> None:
    """Recepción REAL del documento en Atlas (Mobile: `recibido_en` del
    envío; Desktop: `ingresado_en_utc` del lote), distinta de
    `fecha_ingesta_utc` (cuándo se procesó: puede ser días después si el
    OCR se demora, caso real 482209). Va dentro de
    `metricas_procesamiento_json` para no cambiar el esquema del dataset;
    toda reescritura posterior de esa columna conserva las claves que no
    conoce. Nunca pisa una recepción ya anotada; un valor sin zona horaria
    o ilegible se ignora."""
    texto = str(recibido_en or "").strip()
    try:
        instante = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        return
    if instante.tzinfo is None:
        return
    try:
        metricas = json.loads(str(datos.get("metricas_procesamiento_json") or "{}"))
    except ValueError:
        metricas = {}
    if not isinstance(metricas, dict):
        metricas = {}
    metricas.setdefault("fecha_recepcion_utc", instante.astimezone(timezone.utc).isoformat())
    datos["metricas_procesamiento_json"] = json.dumps(metricas, ensure_ascii=False, sort_keys=True)


def _persistir_manifiesto_seleccion_desktop(
    *, raiz: Path, archivos: list[Path], ruta_csv: Path,
) -> Path:
    """Audita qué archivos seleccionó Desktop sin copiar ni mover imágenes."""
    instante = datetime.now(timezone.utc).isoformat()
    seleccion = []
    for ruta in archivos:
        seleccion.append({
            "nombre_archivo": ruta.name,
            "ruta_origen": str(ruta),
            "ingresado_en_utc": instante,
            "sha256": sha256_binario(ruta.read_bytes()),
        })
    ruta_manifiesto = ruta_csv.parent / "manifiestos_ingesta" / f"{raiz.name}.json"
    escribir_json_atomico(ruta_manifiesto, {
        "schema_version": 1,
        "lote": raiz.name,
        "seleccion": seleccion,
    })
    return ruta_manifiesto


def _validar_csv_existente(ruta_csv: Path) -> bool:
    """Valida el encabezado y devuelve si el CSV contiene filas de datos."""
    if not ruta_csv.exists() or ruta_csv.stat().st_size == 0:
        return False
    if not ruta_csv.is_file():
        raise ValueError(f"La salida existente no es un archivo: {ruta_csv}")

    with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
        lector = csv.DictReader(archivo, delimiter=";")
        filas = list(lector)
        encabezado = list(lector.fieldnames or [])
    if encabezado != COLUMNAS:
        # Bloque G1-C: mismo patrón de migración perezosa que ya usa la
        # rama R4 de abajo -- un dataset real todavía sin
        # codigo_pais/codigo_unidad/codigo_contexto (columnas nuevas, ver
        # COLUMNAS_PRE_G1C) se acepta igual y se reescribe con el
        # encabezado completo (restval="" para las filas existentes,
        # nunca inventa un valor real). Nunca migra masivamente datos
        # reales por su cuenta -- sólo normaliza el ENCABEZADO la próxima
        # vez que este mismo flujo ya iba a escribir en el archivo.
        if encabezado not in (COLUMNAS_PRE_INGESTA, COLUMNAS_PRE_R4, COLUMNAS_PRE_G1C, COLUMNAS_PRE_CAPTURA):
            raise ValueError(
                "El CSV existente tiene un esquema incompatible. "
                "Se esperaba el encabezado exacto separado por ';'."
            )
        temporal = ruta_csv.with_suffix(ruta_csv.suffix + ".r4.tmp")
        with temporal.open("w", newline="", encoding="utf-8-sig") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore")
            escritor.writeheader()
            escritor.writerows(filas)
        temporal.replace(ruta_csv)
    return bool(filas)


def _corroborar_documentos_relacionados(ruta_csv: Path, archivos_objetivo: set[str]) -> int:
    """Propaga sólo RUT de chofer con cuatro señales fuertes coincidentes.

    Bloque CONSISTENCIA OPERACIONAL -- lectura + cómputo + reemplazo
    completo del dataset, TODO bajo el lock físico común
    (`"revalidacion_dataset"`): es trabajo puro en memoria (sin OCR/red),
    así que sostener el lock durante todo el cómputo es seguro y evita
    que este reemplazo completo pise -- o sea pisado por -- cualquier
    otro escritor real del mismo archivo."""
    if not archivos_objetivo or not ruta_csv.is_file():
        return 0
    with bloqueo_sesion(ruta_csv.parent, "revalidacion_dataset"):
        return _corroborar_documentos_relacionados_bajo_lock(ruta_csv, archivos_objetivo)


def _corroborar_documentos_relacionados_bajo_lock(ruta_csv: Path, archivos_objetivo: set[str]) -> int:
    with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
        filas = list(csv.DictReader(archivo, delimiter=";"))
    cambios = 0
    for fila in filas:
        if fila.get("archivo") not in archivos_objetivo:
            continue
        motivos = [m.strip() for m in fila.get("motivos_revision_documento", "").split("|") if m.strip()]
        if "CHOFER_SIN_CORROBORAR" not in motivos:
            continue
        candidatas = []
        for otra in filas:
            if otra is fila or otra.get("rut_chofer") in {"", "No encontrado"}:
                continue
            # Bloque FIX RUT DOCUMENTAL -- causa raíz real (WLADIMIR
            # AGUILAR, 472230/472239.jpeg): dos documentos hermanos con
            # el MISMO RUT documental inválido ("55.555.555-5")
            # coincidían entre sí y esa mera coincidencia se aceptaba
            # como corroboración -- sin validar nunca que el valor
            # propagado fuera en sí un RUT estructuralmente válido. Se
            # exige ahora que el RUT de la fila FUENTE sea válido antes
            # de contar su coincidencia como corroboración; dos lecturas
            # igualmente inválidas nunca se confirman entre sí.
            if validar_rut_chileno(otra.get("rut_chofer", "")).estado != EstadoValidacion.VALIDO:
                continue
            senales = {
                "fecha": otra.get("fecha") == fila.get("fecha"),
                "chofer": _normalizar(otra.get("chofer")) == _normalizar(fila.get("chofer")),
                "patente": otra.get("patente_tracto") == fila.get("patente_tracto"),
                "obra": _normalizar(otra.get("obra_destino")) == _normalizar(fila.get("obra_destino")),
                # "No encontrado" en ambas no es el mismo viaje (caso 482179).
                "transporte": bool(_transporte_util_para_evidencia(fila.get("numero_transporte")))
                and otra.get("numero_transporte") == fila.get("numero_transporte"),
            }
            if senales["chofer"] and senales["patente"] and sum(senales.values()) >= 4:
                candidatas.append((otra, senales))
        ruts = {normalizar_rut(c[0].get("rut_chofer", "")) for c in candidatas}
        ruts.discard("")
        if len(ruts) != 1:
            continue
        fuente, senales = candidatas[0]
        fila["rut_chofer"] = fuente["rut_chofer"]
        fila["motivos_revision_documento"] = " | ".join(m for m in motivos if m != "CHOFER_SIN_CORROBORAR")
        fila["indicador_revision"] = "REVISAR" if any(
            m not in MOTIVOS_NO_BLOQUEANTES for m in fila["motivos_revision_documento"].split(" | ") if m
        ) else "OK"
        fila["estado_documental"] = "REQUIERE_REVISION" if fila["indicador_revision"] == "REVISAR" else "OK"
        ruta_requiere_revision = _ruta_pendiente_de_resolucion(fila.get("estado_ruta"))
        fila["estado_operacional"] = (
            "REQUIERE_REVISION"
            if fila["estado_documental"] == "REQUIERE_REVISION" or ruta_requiere_revision
            else "OK"
        )
        metodos = {m.strip() for m in fila.get("metodos_recuperacion_documento", "").split("|") if m.strip()}
        metodos.add("DOCUMENTO_RELACIONADO")
        fila["metodos_recuperacion_documento"] = " | ".join(sorted(metodos))
        fila["evidencia_documentos_relacionados"] = json.dumps({
            "campo": "rut_chofer", "archivo_fuente": fuente["archivo"],
            "senales": [nombre for nombre, coincide in senales.items() if coincide],
        }, ensure_ascii=False, sort_keys=True)
        cambios += 1
    if cambios:
        temporal = ruta_csv.with_suffix(ruta_csv.suffix + ".relacionados.tmp")
        with temporal.open("w", newline="", encoding="utf-8-sig") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore")
            escritor.writeheader(); escritor.writerows(filas)
        temporal.replace(ruta_csv)
    return cambios


# Caso real 475498 (transporte 0000362665): campos que describen el VIAJE
# (no la guía) y que, por eso, el consenso de las guías hermanas buenas puede
# corroborar en una guía degradada. Peso, material, número de guía, fecha y
# horas son propios de cada guía y nunca se copian.
_CAMPOS_VIAJE_CORROBORABLES = (
    "numero_transporte", "chofer", "rut_chofer", "cliente", "rut_cliente",
    "codigo_cliente", "cod_destinatario", "obra_destino", "patente_tracto", "patente_rampla",
)
_PATRON_PATENTE_CHILENA = re.compile(r"[A-Z]{2}\d{4}|[A-Z]{4}\d{2}")
_PATRON_TRANSPORTE_VALIDO = re.compile(r"\d{10}")
_SENALES_IDENTIDAD_VIAJE = frozenset({"transporte", "rut_chofer", "patente_tracto", "patente_rampla"})
# Motivos de AUSENCIA/FORMA que se retiran al rellenar el campo. Nunca un
# motivo semántico (p. ej. CLIENTE_NUEVA_ENTIDAD_NO_CATALOGADA).
_MOTIVOS_RESUELTOS_POR_CAMPO_VIAJE = {
    "numero_transporte": ("TRANSPORTE_AUSENTE", "TRANSPORTE_AUSENTE_SIN_ETIQUETA"),
    "chofer": ("CHOFER_AUSENTE",),
    "rut_chofer": ("RUT_CHOFER_INVALIDO",),
    "cliente": ("CLIENTE_AUSENTE",),
    "rut_cliente": ("RUT_CLIENTE_INVALIDO",),
    "patente_tracto": ("PATENTE_SIN_HOMOLOGAR", "PATENTE_AMBIGUA"),
}


def _texto_ausente(valor: object) -> bool:
    return _normalizar(valor).strip() in {"", "NO ENCONTRADO", "NO DETERMINADO"}


def _clave_comparable(campo: str, valor: object) -> str:
    if campo in ("rut_chofer", "rut_cliente"):
        return normalizar_rut(str(valor or ""))
    return re.sub(r"[^0-9A-Z]", "", _normalizar(valor))


def _valor_viaje_fuerte(fila: Mapping[str, str], campo: str) -> bool:
    """El propio documento leyó `campo` de forma confiable: presente, sin
    motivo de duda y, para identificadores con forma fija, bien formado."""
    valor = str(fila.get(campo, "")).strip()
    if _texto_ausente(valor) or _campo_en_duda(fila, campo):
        return False
    if campo in ("rut_chofer", "rut_cliente"):
        return validar_rut_chileno(valor).estado == EstadoValidacion.VALIDO
    if campo in ("patente_tracto", "patente_rampla"):
        return bool(_PATRON_PATENTE_CHILENA.fullmatch(_clave_comparable(campo, valor)))
    if campo == "numero_transporte":
        return bool(_PATRON_TRANSPORTE_VALIDO.fullmatch(valor))
    return True


def _valor_viaje_debil(fila: Mapping[str, str], campo: str) -> bool:
    """Ausente o con forma imposible para el campo ("GARC1A" como tracto).
    Un valor presente y bien formado, aunque en duda, nunca es débil."""
    valor = str(fila.get(campo, "")).strip()
    if _texto_ausente(valor):
        return True
    if campo in ("rut_chofer", "rut_cliente"):
        return validar_rut_chileno(valor).estado != EstadoValidacion.VALIDO
    if campo in ("patente_tracto", "patente_rampla"):
        return not _PATRON_PATENTE_CHILENA.fullmatch(_clave_comparable(campo, valor))
    if campo == "numero_transporte":
        return not _PATRON_TRANSPORTE_VALIDO.fullmatch(valor)
    return False


def _contradice_consenso(fila: Mapping[str, str], campo: str, valor_consenso: str) -> bool:
    """Un identificador del viaje bien formado y distinto contradice aunque
    venga en duda (otro transporte/RUT/patente válidos); el resto, sólo si
    la guía lo leyó de forma confiable."""
    propio = _clave_comparable(campo, fila.get(campo))
    esperado = _clave_comparable(campo, valor_consenso)
    if campo in ("numero_transporte", "rut_chofer", "patente_tracto", "patente_rampla"):
        if _valor_viaje_debil(fila, campo) or propio == esperado:
            return False
        if campo == "numero_transporte":
            return not _transportes_confundibles(propio, esperado)
        if campo != "rut_chofer":
            return not _difiere_en_a_lo_sumo_uno(propio, esperado)
        return True
    return _valor_viaje_fuerte(fila, campo) and propio != esperado


def _difiere_en_a_lo_sumo_uno(a: str, b: str) -> bool:
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b)) <= 1


def _destino_documental_compatible(crudo: str, referencia: str) -> bool:
    """Misma numeración y misma calle salvo UN carácter OCR ("1 CALVARINO
    8501 QUSLIC9A" ~ "GALVARINO 8501 QUILICURA")."""
    numeros_crudo = set(re.findall(r"\d{3,6}", crudo or ""))
    numeros_ref = set(re.findall(r"\d{3,6}", referencia or ""))
    if not numeros_crudo & numeros_ref:
        return False
    calles_crudo = _tokens_calle_documental(crudo)
    return any(
        _difiere_en_a_lo_sumo_uno(token, calle)
        for calle in _tokens_calle_documental(referencia) if len(calle) >= 5
        for token in calles_crudo
    )


def _senales_mismo_viaje(
    fila: Mapping[str, str], consenso: Mapping[str, str], textos_ocr: Iterable[str],
    destinos_hermanas: Iterable[str] = (),
) -> set[str]:
    """Señales documentales PROPIAS de la guía degradada (fila u OCR crudo)
    que coinciden con el consenso de sus hermanas."""
    lineas = [_normalizar(t) for t in textos_ocr]
    tokens = {t for linea in lineas for t in re.split(r"[^0-9A-Z]+", linea) if t}
    digitos_por_linea = [normalizar_rut(linea) for linea in lineas]
    senales: set[str] = set()

    transporte = consenso.get("numero_transporte", "")
    propio = str(fila.get("numero_transporte", "")).strip()
    if transporte and (
        propio == transporte or _transportes_confundibles(propio, transporte) or transporte in tokens
    ):
        senales.add("transporte")
    rut = normalizar_rut(consenso.get("rut_chofer", ""))
    if len(rut) >= 8 and (
        normalizar_rut(fila.get("rut_chofer", "")) == rut or any(rut in d for d in digitos_por_linea)
    ):
        senales.add("rut_chofer")
    for campo in ("patente_tracto", "patente_rampla"):
        patente = _clave_comparable(campo, consenso.get(campo, ""))
        if len(patente) == 6 and any(
            _difiere_en_a_lo_sumo_uno(t, patente) for t in {*tokens, _clave_comparable(campo, fila.get(campo))}
        ):
            senales.add(campo)
    codigo = re.sub(r"\D", "", consenso.get("codigo_cliente", ""))
    if len(codigo) >= 6 and (codigo in tokens or codigo == re.sub(r"\D", "", str(fila.get("codigo_cliente", "")))):
        senales.add("codigo_cliente")
    crudo = str(fila.get("despachar_a_crudo", ""))
    if any(_destino_documental_compatible(crudo, d) for d in destinos_hermanas if d):
        senales.add("destino")
    return senales


def _consenso_viaje(hermanas: list[Mapping[str, str]]) -> dict[str, str] | None:
    """Valor unánime de cada campo de viaje entre las guías hermanas que lo
    leyeron de forma confiable. Desacuerdo en un identificador del viaje
    (RUT, patentes) -> sin consenso; en otro campo -> ese campo se omite."""
    consenso: dict[str, str] = {}
    for campo in _CAMPOS_VIAJE_CORROBORABLES:
        fuertes = [h for h in hermanas if _valor_viaje_fuerte(h, campo)]
        if len({_clave_comparable(campo, h.get(campo)) for h in fuertes}) > 1:
            if campo in _SENALES_IDENTIDAD_VIAJE:
                return None
            continue
        if fuertes:
            consenso[campo] = str(fuertes[0].get(campo, "")).strip()
    return consenso


# Mismo conjunto que `revalidacion_documental.CAMPOS_DERIVADOS_RUTA` (no se
# importa: ese módulo importa éste).
_CAMPOS_ENTREGA_RUTA_VIAJE = (
    "distancia_km", "duracion_min", "proveedor_ruta",
    "direccion_entrega", "localidad_entrega", "region_entrega",
    "estado_ruta", "motivo_ruta", "estado_entrega",
    "codigo_pais", "codigo_unidad", "codigo_contexto",
)


def _corroborar_entrega_mismo_viaje(
    fila: dict[str, str], hermanas: list[Mapping[str, str]], transporte: str, senales: set[str],
) -> list[str]:
    """La guía degradada leyó un destino compatible con el de sus hermanas
    ("1 CALVARINO 8501 QUSLIC9A" ~ "GALVARINO 8501 QUILICURA") y TODAS
    ellas ya rutearon el mismo destino desde el mismo origen: comparte esa
    entrega. `despachar_a_crudo` (verdad documental) nunca se toca; un
    origen propio distinto, o una ruta propia ya calculada, se respetan."""
    if "destino" not in senales or str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value:
        return []
    if any(str(h.get("estado_ruta", "")).strip() != EstadoRuta.RUTA_CALCULADA.value for h in hermanas):
        return []
    claves = {
        (str(h.get("planta_origen_id", "")).strip(), str(h.get("distancia_km", "")).strip(),
         str(h.get("duracion_min", "")).strip())
        for h in hermanas
    }
    if len(claves) != 1:
        return []
    planta_id = next(iter(claves))[0]
    propia = str(fila.get("planta_origen_id", "")).strip()
    if not planta_id or (propia and propia != planta_id):
        return []
    fuente = hermanas[0]
    if not propia:
        fila["planta_origen_id"] = planta_id
        fila["planta_origen_nombre"] = str(fuente.get("planta_origen_nombre", ""))
        fila["origen_determinado_por"] = "DOCUMENTO_HERMANO_MISMO_TRANSPORTE"
        fila["evidencia_origen"] = f"MISMO_TRANSPORTE={transporte}"
    for campo in _CAMPOS_ENTREGA_RUTA_VIAJE:
        fila[campo] = str(fuente.get(campo, ""))
    return ["entrega"]


def entrega_corroborada_por_mismo_viaje(fila: Mapping[str, str]) -> bool:
    """La entrega vigente de la fila vino de sus hermanas del mismo viaje
    (`_corroborar_entrega_mismo_viaje`), no de geocodificar su crudo."""
    try:
        evidencia = json.loads(str(fila.get("evidencia_documentos_relacionados", "")) or "{}")
    except ValueError:
        return False
    return (
        isinstance(evidencia, dict) and evidencia.get("regla") == "MISMO_VIAJE"
        and "entrega" in (evidencia.get("campos") or ())
        and evidencia.get("numero_transporte") == str(fila.get("numero_transporte", "")).strip()
    )


def corroborar_campos_viaje_entre_guias_hermanas(
    filas: list[dict[str, str]], archivos_objetivo: set[str], textos_ocr_por_archivo: Mapping[str, list[str]],
) -> list[str]:
    """Corrobora en una guía degradada, sólo con evidencia fuerte de MISMO
    viaje, los campos de viaje que su OCR no pudo leer (caso real 475498
    junto a 475497/475499, transporte 0000362665).

    Mismo viaje = misma fecha + ninguna contradicción fuerte + al menos dos
    señales de identidad (transporte, RUT chofer, tracto, rampla) y tres en
    total (más código cliente, destino) leídas en la PROPIA guía, frente al
    consenso unánime de al menos dos guías hermanas con transporte válido.
    Si más de un transporte califica, se abstiene. Sólo rellena campos
    débiles (ausentes, en duda o mal formados); nunca pisa un valor fuerte.
    Muta `filas` y devuelve los archivos corroborados."""
    grupos: dict[tuple[str, str], list[dict[str, str]]] = {}
    for otra in filas:
        if _valor_viaje_fuerte(otra, "numero_transporte") and str(otra.get("estado_procesamiento", "")) == "OK":
            grupos.setdefault((str(otra.get("fecha", "")).strip(), otra["numero_transporte"].strip()), []).append(otra)

    corroborados: list[str] = []
    for fila in filas:
        archivo = str(fila.get("archivo", ""))
        if archivo not in archivos_objetivo or str(fila.get("estado_procesamiento", "")) != "OK":
            continue
        debiles = [c for c in _CAMPOS_VIAJE_CORROBORABLES if _valor_viaje_debil(fila, c)]
        fecha = str(fila.get("fecha", "")).strip()
        if not debiles or _texto_ausente(fecha):
            continue
        calificados = []
        for (fecha_grupo, transporte), miembros in grupos.items():
            hermanas = [h for h in miembros if h is not fila]
            if fecha_grupo != fecha or len(hermanas) < 2:
                continue
            consenso = _consenso_viaje(hermanas)
            if not consenso:
                continue
            contradice = any(
                _contradice_consenso(fila, campo, consenso[campo])
                for campo in _CAMPOS_VIAJE_CORROBORABLES if campo in consenso
            )
            if contradice:
                continue
            senales = _senales_mismo_viaje(
                fila, consenso, textos_ocr_por_archivo.get(archivo, ()),
                [str(h.get(c, "")) for h in hermanas for c in ("despachar_a_crudo", "direccion_entrega")],
            )
            if len(senales & _SENALES_IDENTIDAD_VIAJE) >= 2 and len(senales) >= 3:
                calificados.append((transporte, hermanas, consenso, senales))
        if len(calificados) != 1:
            continue
        transporte, hermanas, consenso, senales = calificados[0]
        campos = [c for c in debiles if c in consenso]
        campos += _corroborar_entrega_mismo_viaje(fila, hermanas, transporte, senales)
        if not campos:
            continue
        for campo in campos:
            if campo in consenso:
                fila[campo] = consenso[campo]
        resueltos = {m for c in campos for m in _MOTIVOS_RESUELTOS_POR_CAMPO_VIAJE.get(c, ())}
        if {"chofer", "rut_chofer"} <= set(campos):
            resueltos.add("CHOFER_SIN_CORROBORAR")
        motivos = [m for m in _motivos_ordenados(fila) if m not in resueltos]
        fila["motivos_revision_documento"] = " | ".join(motivos)
        fila["indicador_revision"] = "REVISAR" if any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos) else "OK"
        fila["estado_documental"] = "REQUIERE_REVISION" if fila["indicador_revision"] == "REVISAR" else "OK"
        fila["estado_operacional"] = (
            "REQUIERE_REVISION"
            if fila["estado_documental"] == "REQUIERE_REVISION" or _ruta_pendiente_de_resolucion(fila.get("estado_ruta"))
            else "OK"
        )
        metodos = {m.strip() for m in fila.get("metodos_recuperacion_documento", "").split("|") if m.strip()}
        metodos.add("DOCUMENTO_RELACIONADO")
        fila["metodos_recuperacion_documento"] = " | ".join(sorted(metodos))
        fila["evidencia_documentos_relacionados"] = json.dumps({
            "regla": "MISMO_VIAJE", "numero_transporte": transporte, "campos": campos,
            "archivos_fuente": sorted(str(h.get("archivo", "")) for h in hermanas),
            "senales": sorted(senales),
        }, ensure_ascii=False, sort_keys=True)
        corroborados.append(archivo)
    return corroborados


def _motivos_ordenados(fila: Mapping[str, str]) -> list[str]:
    return [m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()]


def _corroborar_campos_viaje_en_dataset(ruta_csv: Path, archivos_objetivo: set[str], directorio_trazas: Path) -> list[str]:
    """Envoltura de `corroborar_campos_viaje_entre_guias_hermanas` sobre el
    CSV real, bajo el mismo lock que `_corroborar_documentos_relacionados`.
    Las líneas OCR propias salen de la traza persistida de cada guía."""
    if not archivos_objetivo or not ruta_csv.is_file():
        return []
    textos: dict[str, list[str]] = {}
    for archivo in archivos_objetivo:
        try:
            traza = json.loads(ruta_traza_ocr(directorio_trazas, archivo).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        lineas = (traza.get("ocr") or {}).get("lineas") or []
        textos[archivo] = [str(l.get("texto", "") if isinstance(l, Mapping) else l) for l in lineas]
    with bloqueo_sesion(ruta_csv.parent, "revalidacion_dataset"):
        with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo_csv:
            filas = list(csv.DictReader(archivo_csv, delimiter=";"))
        corroborados = corroborar_campos_viaje_entre_guias_hermanas(filas, archivos_objetivo, textos)
        if corroborados:
            temporal = ruta_csv.with_suffix(ruta_csv.suffix + ".mismo_viaje.tmp")
            with temporal.open("w", newline="", encoding="utf-8-sig") as archivo_csv:
                escritor = csv.DictWriter(archivo_csv, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore")
                escritor.writeheader(); escritor.writerows(filas)
            temporal.replace(ruta_csv)
    return corroborados


# Valores de `obra_destino` que NO identifican una obra real -- nunca
# habilitan una promoción histórica de destino (Codex 472477: la obra
# "No encontrado" se usaba como clave de agrupación válida).
_PLACEHOLDERS_OBRA_DESTINO = frozenset({
    "", "NO ENCONTRADO", "SIN OBRA", "SIN INFORMACION", "SIN INFORMACIÓN",
    "NO INFORMADO", "NO APLICA", "N/A", "NA", "S/I", "SI", "-", "--",
    "SIN DATO", "SIN DATOS", "NO DETERMINADO", "DESCONOCIDO",
})

_PATRON_NUMERO_DIRECCION = re.compile(r"\d{2,6}")


def _es_placeholder_obra_destino(obra_normalizada: str) -> bool:
    valor = str(obra_normalizada or "").strip()
    if valor in _PLACEHOLDERS_OBRA_DESTINO:
        return True
    return not any(caracter.isalpha() for caracter in valor)


def _transporte_util_para_evidencia(valor: object) -> str:
    texto = str(valor or "").strip()
    return "" if _normalizar(texto) in {"", "NO ENCONTRADO", "SIN TRANSPORTE"} else texto


def _tokens_calle_documental(texto: str) -> set[str]:
    coincidencia = _PATRON_NUMERO_DIRECCION.search(texto or "")
    cabeza = (texto or "")[: coincidencia.start()] if coincidencia else (texto or "")
    return {t for t in _normalizar(cabeza).split() if len(t) >= 3 and t.isalpha()}


def _propuesta_historica_contradice_documental(documental: str, propuesta: str) -> bool:
    """Codex criterio 5: la propuesta histórica se descarta si contradice
    MATERIALMENTE la calle, el número o la comuna/ciudad de un destino
    documental CLARO. Un `despachar_a_crudo` que no es una dirección
    creíble (RUT/fecha/fragmento) no aporta contradicción -- ahí mandan
    los gates de obra/cliente/transporte."""
    doc = str(documental or "").strip()
    prop = str(propuesta or "").strip()
    if not doc or not prop or _normalizar(doc) == _normalizar(prop):
        return False
    if evaluar_credibilidad_direccion(doc).nivel != NivelCredibilidad.CONFIABLE:
        return False
    nums_doc = set(_PATRON_NUMERO_DIRECCION.findall(doc))
    nums_prop = set(_PATRON_NUMERO_DIRECCION.findall(prop))
    if nums_doc and nums_prop and nums_doc.isdisjoint(nums_prop):
        return True
    calle_doc, calle_prop = _tokens_calle_documental(doc), _tokens_calle_documental(prop)
    if calle_doc and calle_prop and calle_doc.isdisjoint(calle_prop):
        return True
    try:
        from atlas_core.rutas.destino_entrega import (
            _comuna_documental_inequivoca,
            _comunas_territorialmente_compatibles,
        )
        comuna_doc = _comuna_documental_inequivoca(doc)
        comuna_prop = _comuna_documental_inequivoca(prop)
        if (
            comuna_doc and comuna_prop
            and _normalizar(comuna_doc) != _normalizar(comuna_prop)
            and not _comunas_territorialmente_compatibles(comuna_doc, comuna_prop)
        ):
            return True
    except (ImportError, ValueError):
        pass
    return False


def _reflejar_estados_fila(fila: dict[str, str], motivos: list[str]) -> None:
    fila["motivos_revision_documento"] = " | ".join(motivos)
    fila["indicador_revision"] = "REVISAR" if any(
        m not in MOTIVOS_NO_BLOQUEANTES for m in motivos
    ) else "OK"
    fila["estado_documental"] = "REQUIERE_REVISION" if fila["indicador_revision"] == "REVISAR" else "OK"
    fila["estado_operacional"] = "REQUIERE_REVISION" if (
        fila["estado_documental"] == "REQUIERE_REVISION"
        or _ruta_pendiente_de_resolucion(fila.get("estado_ruta"))
    ) else "OK"


def _resolver_destinos_contaminados_por_historial(
    ruta_csv: Path, archivos_objetivo: set[str], *, minimo_transportes: int = 2,
) -> int:
    """Promueve un destino operacional SÓLO cuando historial de otros
    TRANSPORTES converge sin conflicto, con obra canónica real y el mismo
    cliente. Nunca sobrescribe `despachar_a_crudo` (evidencia documental).

    Codex 472477 -- la versión anterior: (1) usaba `obra_destino="No
    encontrado"` como clave válida; (2) no exigía mismo cliente; (3)
    contaba dos guías del MISMO transporte como dos pruebas; (4)
    sobrescribía `despachar_a_crudo`. Los cuatro puntos quedan cerrados."""
    if not archivos_objetivo or not ruta_csv.is_file():
        return 0
    motivo = MotivoRevisionDocumento.DESTINO_CONTAMINADO_POR_OTRA_SECCION.value
    motivo_obra = MotivoRevisionDocumento.OBRA_DESTINO_SIN_CORROBORAR.value
    with bloqueo_sesion(ruta_csv.parent, "revalidacion_dataset"):
        with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
            filas = list(csv.DictReader(archivo, delimiter=";"))
        cambios = 0
        for fila in filas:
            if fila.get("archivo") not in archivos_objetivo:
                continue
            motivos = [m.strip() for m in fila.get("motivos_revision_documento", "").split("|") if m.strip()]
            obra = _normalizar(fila.get("obra_destino", ""))
            cliente_fila = _normalizar(fila.get("cliente", ""))
            transporte_fila = _transporte_util_para_evidencia(fila.get("numero_transporte"))
            cambio_fila = False

            # Codex criterio 2/3: un placeholder de obra (o una obra vacía)
            # NUNCA habilita una promoción histórica.
            if _es_placeholder_obra_destino(obra):
                continue

            def _hermanas(pred_extra) -> list[dict[str, str]]:
                return [
                    otra for otra in filas
                    if otra.get("archivo") != fila.get("archivo")
                    and _normalizar(otra.get("obra_destino", "")) == obra
                    # Codex criterio 3: misma identidad de cliente.
                    and _normalizar(otra.get("cliente", "")) == cliente_fila
                    and pred_extra(otra)
                ]

            def _transportes_independientes(candidatas) -> set[str]:
                # Codex criterio 4: evidencia independiente = transportes
                # DISTINTOS; dos guías del mismo transporte no son dos
                # pruebas, y el propio transporte de la fila no cuenta.
                return {
                    _transporte_util_para_evidencia(c.get("numero_transporte"))
                    for c in candidatas
                    if _transporte_util_para_evidencia(c.get("numero_transporte"))
                    and _transporte_util_para_evidencia(c.get("numero_transporte")) != transporte_fila
                }

            if motivo_obra in motivos:
                hermanas = _hermanas(lambda o: bool(str(o.get("numero_guia", "")).strip()))
                if len(_transportes_independientes(hermanas)) >= minimo_transportes:
                    motivos.remove(motivo_obra)
                    cambio_fila = True

            if motivo in motivos:
                candidatos: dict[str, list[dict[str, str]]] = {}
                for otra in _hermanas(
                    lambda o: o.get("estado_ruta") == EstadoRuta.RUTA_CALCULADA.value
                    and str(o.get("direccion_entrega", "")).strip()
                    and evaluar_credibilidad_direccion(
                        str(o.get("direccion_entrega", "")).strip()
                    ).nivel == NivelCredibilidad.CONFIABLE
                ):
                    direccion_otra = str(otra.get("direccion_entrega", "")).strip()
                    candidatos.setdefault(normalizar_nombre_destino(direccion_otra), []).append(otra)
                grupos_suficientes = [
                    grupo for grupo in candidatos.values()
                    if len(_transportes_independientes(grupo)) >= minimo_transportes
                ]
                if len(grupos_suficientes) == 1:
                    direccion = str(grupos_suficientes[0][0]["direccion_entrega"]).strip()
                    if _propuesta_historica_contradice_documental(
                        fila.get("despachar_a_crudo", ""), direccion
                    ):
                        pass  # Codex criterio 5: contradicción material -> abstenerse
                    else:
                        # Codex criterio 1/6: la propuesta histórica SÓLO
                        # afecta el campo operacional; `despachar_a_crudo`
                        # (documental) NUNCA recibe ese valor. Si su
                        # contenido actual no es una dirección creíble --
                        # es el fragmento contaminado que originó el
                        # motivo -- se vacía (nunca se sustituye por la
                        # histórica) para no falsear las validaciones de
                        # coherencia aguas abajo (número/comuna).
                        fila["direccion_entrega"] = direccion
                        if evaluar_credibilidad_direccion(
                            str(fila.get("despachar_a_crudo", "")).strip()
                        ).nivel != NivelCredibilidad.CONFIABLE:
                            fila["despachar_a_crudo"] = ""
                        origen_actual = str(fila.get("planta_origen_id", "")).strip()
                        rutas = {
                            tuple(str(h.get(campo, "")) for campo in (
                                "planta_origen_id", "localidad_entrega", "region_entrega",
                                "distancia_km", "duracion_min", "proveedor_ruta",
                                "codigo_pais", "codigo_unidad", "codigo_contexto",
                            ))
                            for h in grupos_suficientes[0]
                            if h.get("estado_ruta") == EstadoRuta.RUTA_CALCULADA.value
                            and str(h.get("planta_origen_id", "")).strip() == origen_actual
                        }
                        if origen_actual and len(rutas) == 1:
                            ruta = next(iter(rutas))
                            for campo, valor in zip((
                                "planta_origen_id", "localidad_entrega", "region_entrega",
                                "distancia_km", "duracion_min", "proveedor_ruta",
                                "codigo_pais", "codigo_unidad", "codigo_contexto",
                            ), ruta):
                                fila[campo] = valor
                            fila["estado_entrega"] = "RESUELTO"
                            fila["estado_ruta"] = EstadoRuta.RUTA_CALCULADA.value
                            fila["motivo_ruta"] = ""
                        motivos.remove(motivo)
                        cambio_fila = True

            if cambio_fila:
                _reflejar_estados_fila(fila, motivos)
                cambios += 1
        if cambios:
            temporal = ruta_csv.with_suffix(ruta_csv.suffix + ".historial.tmp")
            with temporal.open("w", newline="", encoding="utf-8-sig") as archivo:
                escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore")
                escritor.writeheader(); escritor.writerows(filas)
            temporal.replace(ruta_csv)
        return cambios


def _revertir_promociones_historial_contaminado(ruta_csv: Path) -> int:
    """Codex criterio 8 -- deshace las promociones históricas de destino
    que la versión anterior de `_resolver_destinos_contaminados_por_
    historial` aplicó bajo reglas ahora inválidas (obra placeholder,
    distinto cliente, o un único transporte de origen). Sin OCR, sin red,
    idempotente.

    Caso testigo 472477: `despachar_a_crudo` = "SAN LUIS 1201 QUILICURA"
    fue INYECTADO desde 472623/472624 (mismo transporte 0000355433,
    cliente SODIMAC != PRODALAM, obra "No encontrado"). Reversión: el
    documental queda vacío (el valor real -- "PASAJE ISRAEL 1303 CHILLAN
    CHILLAN" -- sólo se recupera con OCR, fuera de este bloque) y se
    re-marca DESTINO_CONTAMINADO_POR_OTRA_SECCION para que la próxima
    re-extracción/revisión reestablezca la dirección real."""
    if not ruta_csv.is_file():
        return 0
    motivo = MotivoRevisionDocumento.DESTINO_CONTAMINADO_POR_OTRA_SECCION.value
    with bloqueo_sesion(ruta_csv.parent, "revalidacion_dataset"):
        with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
            filas = list(csv.DictReader(archivo, delimiter=";"))
        cambios = 0
        for fila in filas:
            despachar = str(fila.get("despachar_a_crudo", "")).strip()
            if not despachar:
                continue
            motivos = [m.strip() for m in fila.get("motivos_revision_documento", "").split("|") if m.strip()]
            if motivo in motivos:
                continue  # aún marcado como contaminado -> lo maneja el resolver
            # Guardas de ámbito -- la fila TIENE que verse como una
            # promoción que nunca aterrizó en un viaje operativo: sin
            # `direccion_entrega`, sin ruta calculada y todavía en
            # revisión. Una convergencia legítima ya tiene su
            # `direccion_entrega`/ruta y no pasa por aquí.
            if str(fila.get("direccion_entrega", "")).strip():
                continue
            if str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value:
                continue
            if str(fila.get("estado_operacional", "")).strip() != "REQUIERE_REVISION":
                continue
            obra = _normalizar(fila.get("obra_destino", ""))
            cliente_fila = _normalizar(fila.get("cliente", ""))
            transporte_fila = _transporte_util_para_evidencia(fila.get("numero_transporte"))
            despachar_norm = normalizar_nombre_destino(despachar)

            # ¿Existe un grupo de "fuentes" que -- bajo las reglas VIEJAS
            # (>=2 numero_guia distintos, misma obra normalizada) -- pudo
            # haber inyectado exactamente este `despachar_a_crudo`?
            fuentes = [
                otra for otra in filas
                if otra.get("archivo") != fila.get("archivo")
                and _normalizar(otra.get("obra_destino", "")) == obra
                and otra.get("estado_ruta") == EstadoRuta.RUTA_CALCULADA.value
                and str(otra.get("direccion_entrega", "")).strip()
                and normalizar_nombre_destino(str(otra.get("direccion_entrega", "")).strip()) == despachar_norm
                and evaluar_credibilidad_direccion(
                    str(otra.get("direccion_entrega", "")).strip()
                ).nivel == NivelCredibilidad.CONFIABLE
            ]
            if len({str(f.get("numero_guia", "")).strip() for f in fuentes if str(f.get("numero_guia", "")).strip()}) < 2:
                continue

            # Ninguna fuente comparte el transporte de ESTA fila: la
            # dirección vino ENTERAMENTE de otros transportes (si una
            # hermana del mismo transporte la trajera, sería evidencia
            # propia, no contaminación).
            if any(
                _transporte_util_para_evidencia(f.get("numero_transporte")) == transporte_fila
                and transporte_fila
                for f in fuentes
            ):
                continue

            transportes_fuente = {
                _transporte_util_para_evidencia(f.get("numero_transporte"))
                for f in fuentes
                if _transporte_util_para_evidencia(f.get("numero_transporte"))
            }
            clientes_fuente = {_normalizar(f.get("cliente", "")) for f in fuentes}
            # Las reglas NUEVAS habrían rechazado esas fuentes:
            invalida_ahora = (
                _es_placeholder_obra_destino(obra)
                or any(c != cliente_fila for c in clientes_fuente)
                or len(transportes_fuente) < 2
            )
            if not invalida_ahora:
                continue

            fila["despachar_a_crudo"] = ""
            if motivo not in motivos:
                motivos.append(motivo)
            for campo in (
                "direccion_entrega", "localidad_entrega", "region_entrega",
                "codigo_pais", "codigo_unidad", "codigo_contexto",
                "distancia_km", "duracion_min", "proveedor_ruta", "motivo_ruta",
            ):
                fila[campo] = ""
            fila["estado_entrega"] = "NO_INTENTADO"
            fila["estado_ruta"] = EstadoRuta.REQUIERE_REVISION.value
            _reflejar_estados_fila(fila, motivos)
            cambios += 1
        if cambios:
            temporal = ruta_csv.with_suffix(ruta_csv.suffix + ".revierte_historial.tmp")
            with temporal.open("w", newline="", encoding="utf-8-sig") as archivo:
                escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore")
                escritor.writeheader(); escritor.writerows(filas)
            temporal.replace(ruta_csv)
        return cambios


def _escribir_filas(ruta_csv: Path, filas: list[dict[str, str]]) -> None:
    if not filas:
        return
    ruta_csv.parent.mkdir(parents=True, exist_ok=True)
    existe_con_contenido = ruta_csv.exists() and ruta_csv.stat().st_size > 0
    with ruta_csv.open("a", newline="", encoding="utf-8-sig") as archivo:
        escritor = csv.DictWriter(
            archivo, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore"
        )
        if not existe_con_contenido:
            escritor.writeheader()
        escritor.writerows(filas)
    # Escritura directa ya cerrada: custodiar su contenido completo (P0.2).
    from atlas_core.estado_confirmado import punto_de_control_tras_escritura
    punto_de_control_tras_escritura(ruta_csv)


def _crear_orquestador_ia_configurado(
    *, filas: Iterable[Mapping[str, object]] = (), carpeta_catalogos: str | Path | None = None,
):
    """Activa B1 con la credencial segura que también ve Desktop en Windows.

    Bloque M2-C -- `filas`/`carpeta_catalogos` (opcionales, aditivos):
    únicos datos que le faltaban a `_herramientas_b1_disponibles` para
    poder registrar de verdad las herramientas de investigación de
    ORIGEN (`EVIDENCIA_HISTORIAL_ORIGEN`/`EVIDENCIA_CATALOGO_PLANTAS`)
    ya declaradas como disponibles para B1 en `atlas_ia.registro_
    problemas` -- sin este dato, quedaban declaradas pero no
    registradas (bug real confirmado: B1 pedía `EVIDENCIA_HISTORIAL_
    ORIGEN` y el orquestador respondía "herramienta no disponible").
    Ausentes (valor por defecto): comportamiento idéntico al de
    siempre, nunca un error."""
    if os.getenv("ATLAS_IA_B1_OPERACIONAL", "1") == "0":
        return None
    from atlas_core.atlas_ia.orquestador import OrquestadorAtlasIA
    from atlas_core.atlas_ia.proveedor_groq import ProveedorModeloIAGroq, resolver_groq_api_key
    if not resolver_groq_api_key():
        return None
    return OrquestadorAtlasIA(
        proveedor=ProveedorModeloIAGroq(),
        herramientas=_herramientas_b1_disponibles(filas=filas, carpeta_catalogos=carpeta_catalogos),
    )


def _herramientas_b1_disponibles(
    *, filas: Iterable[Mapping[str, object]] = (), carpeta_catalogos: str | Path | None = None,
) -> dict[str, object]:
    """Bloque B1 INVESTIGADOR -- herramientas reales que B1 puede
    solicitar en operación (nunca sólo durante desarrollo). Ausencia de
    credencial de búsqueda (`OPENROUTER_API_KEY`) no bloquea el resto de
    B1: la herramienta simplemente no queda registrada -- B1 sigue
    pudiendo razonar sobre evidencia ya reunida por el Motor, sólo no
    puede investigar más allá de eso (mismo criterio ya usado para
    GROQ_API_KEY ausente: B1 se desactiva, nunca lanza).

    Bloque M2-C/U1 -- fuente única de registro: cualquier herramienta que
    `atlas_ia.registro_problemas` declare como disponible para algún
    `TipoProblemaIA` debe tener aquí, en el mismo lugar, su conexión
    real -- nunca una segunda lista manual desincronizada. `filas`/
    `carpeta_catalogos` ausentes (valor por defecto `()`/`None`) sólo
    dejan sin registrar las herramientas que los necesitan -- nunca
    lanza, mismo criterio que el resto de esta función.

    Bloque U1 -- esta función es, por diseño, el ÚNICO lugar donde el
    nombre declarado de una herramienta (`atlas_ia.registro_problemas.
    nombres_herramientas_declaradas()`) se traduce en un objeto
    `HerramientaEvidencia` real. `test_u1_universalidad_b1.py` verifica
    estructuralmente que todo nombre declarado con datos suficientes
    (`filas` y `carpeta_catalogos` con catálogo real, credencial de
    búsqueda presente) termina registrado aquí -- así que un dominio
    nuevo que declare una herramienta sin conectarla aquí rompe la
    suite, nunca queda descubierto meses después en producción."""
    from atlas_core.atlas_ia.credenciales import resolver_openrouter_api_key

    herramientas: dict[str, object] = {}
    if resolver_openrouter_api_key():
        from atlas_core.atlas_ia.buscador_web import (
            BuscadorWebConCache, BuscadorWebOpenRouter, RepositorioCacheBusquedaWeb,
        )
        from atlas_core.atlas_ia.herramientas import herramienta_verificacion_externa

        buscador = BuscadorWebConCache(BuscadorWebOpenRouter(), RepositorioCacheBusquedaWeb())
        herramientas["VERIFICACION_EXTERNA"] = herramienta_verificacion_externa(buscador)

    filas_lista = list(filas)
    # Cuarentena EN_INVESTIGACION: su evidencia no sirve de historial a B1.
    if carpeta_catalogos is not None:
        en_investigacion = archivos_en_investigacion(Path(carpeta_catalogos).parent)
        if en_investigacion:
            filas_lista = [f for f in filas_lista if str(f.get("archivo", "")) not in en_investigacion]
    if filas_lista:
        from atlas_core.atlas_ia.herramientas import (
            herramienta_documentos_relacionados, herramienta_evidencia_historial_origen,
        )

        herramienta = herramienta_evidencia_historial_origen(filas_lista)
        herramientas[herramienta.nombre] = herramienta

        # Bloque U1 -- misma fuga que M2-C, con un radio de impacto mucho
        # mayor: `DOCUMENTOS_RELACIONADOS` está declarada como disponible
        # en `REGISTRO_PROBLEMAS_IA` para ~9 tipos de problema (CHOFER_
        # SIN_CORROBORAR/AUSENTE, PATENTE_SIN_HOMOLOGAR/AMBIGUA en ambos
        # campos, CLIENTE_SIN_CORROBORAR/AUSENTE/NUEVA_ENTIDAD, FECHA_SIN_
        # CORROBORAR, MATERIAL_AUSENTE, DESTINO) pero nunca tuvo conexión
        # real aquí -- `herramienta_documentos_relacionados` existía en
        # `atlas_ia.herramientas` desde antes, usada sólo en tests
        # aislados/experimentos, jamás en el orquestador real. Si B1
        # alguna vez pedía esta herramienta en cualquiera de esos
        # dominios, chocaba en silencio con "herramienta no disponible" --
        # nunca detectado porque ningún test end-to-end la ejercitaba
        # contra el registro real. Ver `test_u1_universalidad_b1.py`, que
        # ahora impide que esto vuelva a pasar para NINGÚN nombre nuevo.
        herramienta_docs = herramienta_documentos_relacionados(filas_lista)
        herramientas[herramienta_docs.nombre] = herramienta_docs

    if carpeta_catalogos is not None:
        try:
            from atlas_core.catalogo_plantas import CatalogoPlantas

            plantas = CatalogoPlantas(Path(carpeta_catalogos) / "plantas.json").listar()
        except (OSError, ValueError):
            plantas = []
        if plantas:
            from atlas_core.atlas_ia.herramientas import herramienta_evidencia_catalogo_plantas

            herramienta = herramienta_evidencia_catalogo_plantas(plantas)
            herramientas[herramienta.nombre] = herramienta

    return herramientas


def _fila_requiere_atencion_operacional(fila: Mapping[str, str]) -> bool:
    """Bloque R7 -- puerta de entrada barata (sin red, sin B1) para decidir
    si vale la pena siquiera preguntarle al registro universal de
    problemas: algún motivo documental presente, o una ruta/origen que
    todavía no llegó a un estado resuelto. Reemplaza la puerta anterior
    (`indicador_revision == "REVISAR"`), que sólo veía motivos
    documentales y dejaba invisibles los de ruta/origen (causa raíz de
    "B1 nunca interviene en destino/planta", Bloque R7)."""
    if str(fila.get("motivos_revision_documento", "")).strip():
        return True
    if str(fila.get("estado_ruta", "")).strip() not in ("", EstadoRuta.RUTA_CALCULADA.value):
        return True
    return False


def _ejecutar_ia_operacional(
    ruta_csv: Path, archivos_objetivo: set[str], orquestador: object,
    carpeta_catalogos: str | Path | None = None,
) -> dict[str, int | float]:
    """Bloque R7 -- escala a B1 CUALQUIER problema elegible (Motor primero
    siempre; ver `atlas_core.atlas_ia.registro_problemas`), no sólo los 4
    motivos documentales de antes. Aplica sólo autonomía A permitida por
    tipo de problema (`TipoProblemaIA.aplicable_automaticamente`); el
    resto (hoy: planta origen, destino) sólo aporta evidencia adicional a
    la decisión humana que ya existe (Bloque R5/R6) -- nunca se auto-
    aplica una planta o una dirección."""
    from atlas_core.atlas_ia.contratos import ContextoRazonamiento
    from atlas_core.atlas_ia.registro_problemas import (
        clasificar_motivo_no_registrado,
        codigos_residuales_no_registrados,
        detectar_problemas_elegibles,
    )

    resumen: dict[str, int | float] = {"llamadas": 0, "A": 0, "B": 0, "C": 0, "D": 0, "latencia_segundos": 0.0}
    if not ruta_csv.is_file():
        return resumen
    with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
        filas = list(csv.DictReader(archivo, delimiter=";"))
    # Bloque CONSISTENCIA OPERACIONAL -- esta función hace llamadas de RED
    # (B1/LLM, potencialmente minutos) intercaladas por documento; NUNCA
    # puede sostener el lock del dataset mientras tanto. En vez de un
    # reemplazo completo ciego basado en esta foto (potencialmente ya
    # vieja para columnas que este bloque no toca), se registra el DELTA
    # exacto que cada fila necesita -- sólo los campos que ESTE bloque
    # decidió cambiar -- y se aplica más abajo sobre una relectura FRESCA,
    # bajo lock, sólo en el momento de escribir.
    deltas: dict[str, dict[str, str]] = {}
    # Cuarentena EN_INVESTIGACION: B1 nunca investiga ni aprende de un
    # documento cuya evidencia está bajo investigación.
    en_investigacion = archivos_en_investigacion(
        raiz_desde_actual(ruta_csv.parent)
        or (Path(carpeta_catalogos).parent if carpeta_catalogos is not None else None)
    )
    for fila in filas:
        if fila.get("archivo") not in archivos_objetivo or fila.get("archivo") in en_investigacion:
            continue
        fila_antes = dict(fila)
        if not _fila_requiere_atencion_operacional(fila):
            # Bloque B1 OBSERVADOR -- el Motor resolvió esta guía sin
            # ningún problema elegible: 0 llamadas LLM (nunca se invoca
            # al orquestador), pero se deja un registro OBSERVACIONAL
            # compacto en la MISMA columna/contrato ya existente
            # (`resultado_atlas_ia_json`, nunca una memoria paralela)
            # para que B1 pueda, más adelante, consultar "¿qué pasó con
            # una guía similar?" sin tener que releer el CSV completo ni
            # volver a razonar nada. Idempotente por diseño: sólo se
            # escribe la PRIMERA vez (columna todavía vacía) -- una
            # revalidación posterior de la MISMA guía ya resuelta nunca
            # vuelve a tocarla ni gasta ciclos de más.
            if not str(fila.get("resultado_atlas_ia_json", "")).strip():
                fila["resultado_atlas_ia_json"] = json.dumps([{
                    "problema": "OBSERVACION_OPERACIONAL", "dominio": "CICLO_GUIA",
                    "campo": "resultado_final", "elegible_ia": False, "llamada_realizada": False,
                    "resultado_motor": "RESUELTO",
                    "resumen": {
                        "estado_ruta": str(fila.get("estado_ruta", "")),
                        "origen_determinado_por": str(fila.get("origen_determinado_por", "")),
                        "planta_origen_nombre": str(fila.get("planta_origen_nombre", "")),
                        "obra_destino": str(fila.get("obra_destino", "")),
                        "cliente": str(fila.get("cliente", "")),
                    },
                }], ensure_ascii=False, sort_keys=True)
                deltas[str(fila.get("archivo", ""))] = {
                    k: v for k, v in fila.items() if fila_antes.get(k) != v
                }
            continue
        resultados = []
        motivos = {m.strip() for m in fila.get("motivos_revision_documento", "").split("|") if m.strip()}
        # Bloque PERFORMANCE V1 -- causa real (caso 472339: 4 llamadas B1
        # de un mismo documento, ~38.7 s sumados porque se disparaban una
        # tras otra) -- cada problema elegible de ESTE documento es
        # independiente de los demás (campo distinto, evidencia propia,
        # ninguno depende del resultado de otro) así que la espera de red
        # de cada `orquestador.resolver(...)` nunca necesitaba ser
        # secuencial. Se arma primero la lista completa de tareas (sin
        # llamar a nadie todavía -- esto NUNCA cambia: sigue siendo
        # puramente determinista y sin red), después se disparan EN
        # PARALELO sólo las que sí requieren una llamada real (I/O de
        # red, no CPU -- un hilo por llamada es seguro y barato), y por
        # último se aplican los resultados en el MISMO ORDEN de siempre,
        # de a uno, en el hilo principal -- la mutación de `fila`/
        # `motivos` (y por lo tanto qué motivo puede quedar resuelto
        # automáticamente y con qué explicación) es idéntica a la versión
        # secuencial, byte a byte; sólo cambia CUÁNDO se esperó la red,
        # nunca el resultado ni el orden en que se decide.
        tareas: list[tuple[object, str, object, dict | None]] = []
        for tipo, codigo in detectar_problemas_elegibles(fila):
            if orquestador is None:
                # B1 desactivado/sin credencial: el problema SIGUE siendo
                # elegible (hay evidencia potencial que analizar), pero no
                # hay con qué llamar -- explícito, nunca un silencio de
                # "0 llamadas" sin razón.
                tareas.append((tipo, codigo, None, {
                    "problema": codigo, "dominio": tipo.dominio, "campo": tipo.campo,
                    "elegible_ia": True, "llamada_realizada": False,
                    "razon_no_elegible": "SIN_PROVEEDOR_IA_CONFIGURADO",
                }))
                continue
            evidencias = tipo.recopilar_evidencia(fila, filas, carpeta_catalogos=carpeta_catalogos)
            # Bloque B1 INVESTIGADOR -- causa raíz real de que B1 nunca
            # investigara nada (0 llamadas reales, siempre
            # SIN_EVIDENCIA_PARA_RAZONAR): esta puerta terminaba el
            # problema ANTES de siquiera invocar a B1 cuando el Motor no
            # había pre-reunido evidencia -- sin importar si el propio
            # dominio tenía una herramienta capaz de INVESTIGAR y
            # producir evidencia nueva (p. ej. "VERIFICACION_EXTERNA").
            # Ahora sólo se descarta sin llamar cuando NO hay evidencia
            # previa NI ninguna herramienta disponible que pudiera
            # aportarla -- B1 recibe el problema con evidencia vacía y
            # puede solicitar la herramienta él mismo (ver
            # `atlas_ia.orquestador`, ya soporta esta ronda).
            if not evidencias and not tipo.herramientas:
                tareas.append((tipo, codigo, None, {
                    "problema": codigo, "dominio": tipo.dominio, "campo": tipo.campo,
                    "elegible_ia": True, "llamada_realizada": False,
                    "razon_no_elegible": "SIN_EVIDENCIA_PARA_RAZONAR",
                }))
                continue
            contexto = ContextoRazonamiento(
                campo=tipo.campo, valor_documental=fila.get(tipo.campo, ""),
                rut_chofer=fila.get("rut_chofer", ""), numero_guia=fila.get("numero_guia", ""),
                numero_transporte=fila.get("numero_transporte", ""), evidencias=evidencias,
                resultado_motor="REQUIERE_REVISION", explicacion_motor=codigo,
                identidad_documento=fila.get("archivo", ""),
                # Bloque B1 INVESTIGADOR -- contexto operacional mínimo y
                # genérico (nunca un volcado completo de la fila) para
                # que una herramienta de investigación pueda vincular el
                # problema con obra/cliente -- "Regla crítica para
                # destinos": nunca investigar una dirección como string
                # aislado si Atlas ya conoce su obra/cliente.
                #
                # Bloque OBRA/DESTINO V2 -- causa raíz real (caso 472593):
                # faltaba aquí la dirección de entrega documental
                # (`despachar_a_crudo`/`direccion_entrega`) -- sin ella,
                # una herramienta que investiga OBRA_DESTINO (un NOMBRE,
                # nunca una dirección) no tenía con qué relacionar ese
                # nombre a un punto de entrega real, y terminaba
                # comparando domicilios corporativos genéricos entre sí
                # (empresa vs. cliente) en vez de la relación real
                # empresa/obra <-> dirección de entrega. Se agrega el
                # mismo campo ya oficial del destino operacional (ver
                # `atlas_core.rutas.destino_entrega`, DESPACHAR A es la
                # fuente autoritativa del punto de entrega -- nunca la
                # sede corporativa del cliente/receptor).
                identidad_operacional={
                    "obra_destino": str(fila.get("obra_destino", "")),
                    "cliente": str(fila.get("cliente", "")),
                    "direccion_entrega": str(fila.get("despachar_a_crudo") or fila.get("direccion_entrega") or ""),
                },
                herramientas_disponibles=tipo.herramientas,
                restricciones_dominio=("NO_INVENTAR_DATOS", "NO_ESCRIBIR_CATALOGOS", "MAXIMO_RONDAS_B1"),
            )
            tareas.append((tipo, codigo, contexto, None))

        indices_con_llamada = [i for i, (_, _, ctx, _) in enumerate(tareas) if ctx is not None]
        resultados_llamada: dict[int, tuple[object, float]] = {}
        if len(indices_con_llamada) == 1:
            # Una sola llamada -- ningún beneficio de un hilo aparte, y
            # evita el costo fijo de crear un executor para el caso más
            # común (un solo problema elegible).
            i = indices_con_llamada[0]
            inicio = time.perf_counter()
            resultado = orquestador.resolver(tareas[i][2])
            resultados_llamada[i] = (resultado, time.perf_counter() - inicio)
        elif indices_con_llamada:
            def _resolver_con_tiempo(indice: int) -> tuple[int, object, float]:
                inicio_hilo = time.perf_counter()
                resultado_hilo = orquestador.resolver(tareas[indice][2])
                return indice, resultado_hilo, time.perf_counter() - inicio_hilo

            with ThreadPoolExecutor(max_workers=len(indices_con_llamada)) as pool:
                for indice, resultado, latencia in pool.map(_resolver_con_tiempo, indices_con_llamada):
                    resultados_llamada[indice] = (resultado, latencia)

        for indice, (tipo, codigo, contexto, traza_previa) in enumerate(tareas):
            if contexto is None:
                resultados.append(traza_previa)
                continue
            resultado, latencia = resultados_llamada[indice]
            resumen["llamadas"] += 1
            resumen["latencia_segundos"] += latencia
            clase = str(resultado.clasificacion)[:1]
            resumen[clase] = int(resumen.get(clase, 0)) + 1
            traza = resultado.a_dict()
            traza.update({
                "problema": codigo, "dominio": tipo.dominio, "campo": tipo.campo,
                "elegible_ia": True, "llamada_realizada": True,
                "latencia_segundos": round(latencia, 6),
            })
            aplicable_a = (
                tipo.aplicable_automaticamente and tipo.aplicar is not None
                and clase == "A" and resultado.hipotesis is not None
                and resultado.hipotesis.resultado == "PROPUESTA"
            )
            if aplicable_a:
                tipo.aplicar(fila, resultado.hipotesis.valor_propuesto)
                motivos.discard(codigo)
                fila["motivos_revision_documento"] = " | ".join(sorted(m for m in motivos if m))
                fila["indicador_revision"] = "REVISAR" if any(
                    m not in MOTIVOS_NO_BLOQUEANTES for m in motivos if m
                ) else "OK"
                fila["estado_documental"] = "REQUIERE_REVISION" if fila["indicador_revision"] == "REVISAR" else "OK"
            traza["aplicado_operacionalmente"] = aplicable_a
            traza["evito_intervencion_humana"] = aplicable_a and fila["indicador_revision"] == "OK"
            resultados.append(traza)
        # Bloque R12 -- red de seguridad UNIVERSAL (generaliza el bloque R7
        # que sólo cubría `motivo_ruta`): NUNCA un silencio de "0 llamadas"
        # sin explicación, para NINGUNA de las tres fuentes (documental,
        # ruta, origen GPS) -- incluye cualquier motivo/código que
        # `REGISTRO_PROBLEMAS_IA` todavía no reconozca hoy, o que se
        # agregue mañana sin haber sido registrado todavía. Antes de este
        # bloque, un motivo documental (p. ej. CLIENTE_AUSENTE/CHOFER_
        # AUSENTE antes de tener entrada propia) o de origen GPS sin
        # registro pasaba en absoluto silencio -- ni evaluado ni
        # explicado, el bypass real que este bloque cierra.
        for fuente, codigo in codigos_residuales_no_registrados(fila):
            dominio = {"MOTIVO_RUTA": "RUTA", "MOTIVO_ORIGEN_GPS": "PLANTA_ORIGEN"}.get(fuente, "DOCUMENTAL")
            campo = {"MOTIVO_RUTA": "motivo_ruta", "MOTIVO_ORIGEN_GPS": "motivo_origen_gps"}.get(fuente, "motivos_revision_documento")
            resultados.append({
                "problema": codigo, "dominio": dominio, "campo": campo,
                "elegible_ia": False, "llamada_realizada": False,
                "razon_no_elegible": clasificar_motivo_no_registrado(fuente=fuente, codigo=codigo),
            })
        if resultados:
            fila["resultado_atlas_ia_json"] = json.dumps(resultados, ensure_ascii=False, sort_keys=True)
            metricas = json.loads(fila.get("metricas_procesamiento_json") or "{}")
            metricas["atlas_ia_segundos"] = round(
                sum(r.get("latencia_segundos", 0) for r in resultados), 6
            )
            fila["metricas_procesamiento_json"] = json.dumps(metricas, sort_keys=True)
            deltas[str(fila.get("archivo", ""))] = {
                k: v for k, v in fila.items() if fila_antes.get(k) != v
            }
    if deltas:
        # Bloque CONSISTENCIA OPERACIONAL -- se relee el dataset FRESCO
        # (nunca la foto de arriba, tomada antes de las llamadas de red)
        # y se aplica SÓLO el delta que este bloque calculó para cada
        # fila -- cualquier otro campo que haya cambiado mientras tanto
        # (otro escritor real) se conserva intacto. Todo bajo el mismo
        # lock físico común, sostenido sólo durante esta relectura +
        # aplicación + escritura -- nunca durante las llamadas de red de
        # arriba.
        with bloqueo_sesion(ruta_csv.parent, "revalidacion_dataset"):
            with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
                filas_frescas = list(csv.DictReader(archivo, delimiter=";"))
            por_archivo_fresco = {f.get("archivo", ""): f for f in filas_frescas}
            for archivo_id, delta in deltas.items():
                fila_fresca = por_archivo_fresco.get(archivo_id)
                if fila_fresca is not None:
                    fila_fresca.update(delta)
            temporal = ruta_csv.with_suffix(ruta_csv.suffix + ".ia.tmp")
            with temporal.open("w", newline="", encoding="utf-8-sig") as archivo:
                escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore")
                escritor.writeheader(); escritor.writerows(filas_frescas)
            temporal.replace(ruta_csv)
    return resumen


# ---------------------------------------------------------------------
# Bloque AUTORIDAD OPERACIONAL / SEGUNDA PASADA UNIVERSAL (Bloque C)
# ---------------------------------------------------------------------

# tipo de decisión pendiente -> campo del `ContextoRazonamiento`/columna
# CSV que representa. `VEHICULO_DESCONOCIDO` trae su propio `campo`
# (patente_tracto/patente_rampla) -- se toma de la decisión.
_DOMINIO_SEGUNDA_PASADA: dict[str, str] = {
    "CLIENTE_CANDIDATO": "cliente",
    "CLIENTE_DESCONOCIDO": "cliente",
    "OBRA_DESCONOCIDA": "obra_destino",
    "VEHICULO_DESCONOCIDO": "",  # desde decision["campo"]
}


def _rut_cliente_canonico(carpeta_catalogos: str | Path | None, razon_social: str) -> str:
    """RUT del cliente CONFIRMADO/ACTIVO cuya razón social/alias coincide
    (normalizado) con `razon_social` -- sólo si es único. `""` en cualquier
    otro caso."""
    if not carpeta_catalogos or not razon_social.strip():
        return ""
    try:
        from atlas_core.catalogo_clientes import (
            CatalogoClientes, EstadoCalidadCliente, EstadoVigenciaCliente,
            normalizar_nombre_cliente,
        )

        clave = normalizar_nombre_cliente(razon_social)
        coincidencias = [
            c for c in CatalogoClientes(Path(carpeta_catalogos) / "clientes.json").listar()
            if c.estado_calidad == EstadoCalidadCliente.CONFIRMADO.value
            and c.estado_vigencia == EstadoVigenciaCliente.ACTIVO.value
            and c.rut
            and clave in {normalizar_nombre_cliente(c.razon_social),
                          *(normalizar_nombre_cliente(a) for a in c.aliases)}
        ]
        return coincidencias[0].rut if len(coincidencias) == 1 else ""
    except (OSError, ValueError):
        return ""


def _datos_sinteticos_desde_fila(fila: Mapping[str, str]) -> dict[str, str]:
    """Reconstruye el `datos` de claves-OCR mínimo que
    `detectar_decisiones_documento` necesita, a partir de una fila del
    dataset ya persistida -- mismo patrón que
    `revalidacion_documental.detectar_decisiones_cliente_candidato_sin_ocr`."""
    return {
        "número de guía": str(fila.get("numero_guia", "")),
        "número de transporte": str(fila.get("numero_transporte", "")),
        "cliente": str(fila.get("cliente", "")),
        "RUT del cliente": str(fila.get("rut_cliente", "")),
        "obra destino": str(fila.get("obra_destino", "")),
        "patente del tracto": str(fila.get("patente_tracto", "")),
        "patente del carro": str(fila.get("patente_rampla", "")),
        "RUT del chofer": str(fila.get("rut_chofer", "")),
    }


def _campos_ya_evaluados_por_b1(fila: Mapping[str, str]) -> set[str]:
    """Campos para los que la pasada B1 sobre motivos YA hizo una llamada
    real en esta corrida (leído de la traza que persiste
    `_ejecutar_ia_operacional`) -- la segunda pasada no vuelve a
    consultarlos por una decisión equivalente (Bloque E: deduplicar
    tareas equivalentes entre pasadas, nunca una tormenta de llamadas)."""
    try:
        trazas = json.loads(str(fila.get("resultado_atlas_ia_json", "")) or "[]")
    except (TypeError, ValueError):
        return set()
    return {
        str(t.get("campo", "")) for t in trazas
        if isinstance(t, dict) and t.get("llamada_realizada")
    }


def _segunda_pasada_universal(
    ruta_csv: Path, archivos_objetivo: set[str],
    decisiones_pendientes: list[dict[str, object]],
    orquestador: object, carpeta_catalogos: str | Path | None,
) -> dict[str, object]:
    """NINGUNA decisión llega a Javier sin que Atlas primero (1) agote la
    resolución determinista con TODO el conocimiento (convergencia,
    Bloque A) y (2) B1 tenga una oportunidad REAL con evidencia interna
    suficiente. Recorre TODA decisión pendiente que podría todavía
    resolverse (CLIENTE/OBRA/VEHICULO), la deduplica, resuelve primero lo
    determinista, envía a B1 sólo lo que sobreviva, valida, aplica por el
    mismo mecanismo canónico (corrige la fila + `detectar_decisiones_
    documento` regenera la bandeja) y sólo entonces conserva la decisión
    humana realmente necesaria. Nunca modifica el CSV a mano ni crea un
    segundo sistema de decisiones.

    `decisiones_pendientes` se muta IN PLACE (las resueltas se retiran,
    las de guías tocadas se regeneran). Devuelve métricas por lote."""
    m: dict[str, object] = {
        "decisiones_detectadas": 0, "resueltas_determinista": 0,
        "entregadas_b1": 0, "b1_respondio": 0, "b1_resolvio": 0,
        "b1_abstuvo": 0, "b1_bloqueado": 0, "b1_bloqueado_motivos": [],
        "b1_error_413": 0, "b1_error_429_cooldown": 0, "a_humano": 0,
        "dedup_con_pasada_motivos": 0,
        "resoluciones_deterministas": [], "resoluciones_b1": [],
    }
    if not decisiones_pendientes or not ruta_csv.is_file() or carpeta_catalogos is None:
        return m
    from atlas_core.atlas_ia.contratos import ContextoRazonamiento
    from atlas_core.atlas_ia.convergencia import CONTRADICCION_FUERTE, RESOLVER_SILENCIOSO
    from atlas_core.atlas_ia.evidencia_dominios import (
        convergencia_cliente, convergencia_obra, convergencia_vehiculo,
        evidencia_cliente_interna, evidencia_obra_interna, evidencia_vehiculo_interna,
    )
    from atlas_core.decisiones_pendientes import detectar_decisiones_documento

    with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
        filas = list(csv.DictReader(archivo, delimiter=";"))
    fila_por_archivo = {str(f.get("archivo", "")): f for f in filas}
    fila_por_guia = {str(f.get("numero_guia", "")): f for f in filas}

    # 1) dedup: una tarea por (archivo, campo, valor_documental) -- varias
    #    decisiones equivalentes (p. ej. la misma guía re-detectada) no
    #    disparan varias llamadas a B1 (Bloque E).
    tareas: dict[tuple[str, str, str], dict[str, object]] = {}
    for dec in decisiones_pendientes:
        tipo = str(dec.get("tipo", ""))
        if tipo not in _DOMINIO_SEGUNDA_PASADA:
            continue
        doc = dec.get("documento") or {}
        archivo = str(doc.get("archivo", ""))
        if archivo not in archivos_objetivo:
            continue
        campo = _DOMINIO_SEGUNDA_PASADA[tipo] or str(dec.get("campo", ""))
        if not campo:
            continue
        clave = (archivo, campo, str(dec.get("valor_documental", "")))
        tareas.setdefault(clave, {"tipo": tipo, "decision": dec, "campo": campo, "archivo": archivo})

    guias_tocadas: set[str] = set()
    deltas: dict[str, dict[str, str]] = {}

    for (archivo, campo, valor_doc), tarea in tareas.items():
        fila = fila_por_archivo.get(archivo)
        if fila is None:
            continue
        m["decisiones_detectadas"] = int(m["decisiones_detectadas"]) + 1
        rut_cliente = str(fila.get("rut_cliente", ""))
        cliente_txt = str(fila.get("cliente", ""))
        despachar_a = str(fila.get("despachar_a_crudo") or fila.get("direccion_entrega") or "")

        # 2) DETERMINISTA primero -- convergencia (Bloque A).
        conv = None
        try:
            if campo == "cliente":
                conv = convergencia_cliente(
                    nombre_documental=cliente_txt, rut_documental=rut_cliente,
                    carpeta_catalogos=carpeta_catalogos,
                )
            elif campo == "obra_destino":
                conv = convergencia_obra(
                    nombre_documental=str(fila.get("obra_destino", "")),
                    cliente_documental=cliente_txt, rut_cliente_documental=rut_cliente,
                    despachar_a_documental=despachar_a, carpeta_catalogos=carpeta_catalogos,
                )
            elif campo in ("patente_tracto", "patente_rampla"):
                conv = convergencia_vehiculo(
                    campo=campo, valor_documental=str(fila.get(campo, "")),
                    rut_chofer=str(fila.get("rut_chofer", "")),
                    numero_transporte=str(fila.get("numero_transporte", "")),
                    filas=filas, carpeta_catalogos=carpeta_catalogos,
                )
        except Exception as exc:  # nunca tumba el lote
            logger.warning("Segunda pasada -- convergencia %s omitida: %s", campo, exc)

        if conv is not None and conv.decision == RESOLVER_SILENCIOSO:
            fila[campo] = conv.valor_canonico
            cambios = {campo: conv.valor_canonico}
            # Cliente: materializa además el RUT canónico -- la identidad
            # quedó determinada, así que la regeneración
            # (`detectar_decisiones_documento`) ya no vuelve a preguntar
            # (CLIENTE_CANDIDATO nace justo por "nombre sin RUT").
            if campo == "cliente" and str(fila.get("rut_cliente", "")).strip() in ("", "No encontrado"):
                rut_canon = _rut_cliente_canonico(carpeta_catalogos, conv.valor_canonico)
                if rut_canon:
                    fila["rut_cliente"] = rut_canon
                    cambios["rut_cliente"] = rut_canon
            # Bloque P0 CONVERGENCIA SILENCIOSA -- ESTADO DERIVADO HUÉRFANO
            # (caso real 474252): el valor ya quedó canónico arriba -- el
            # motivo que ese valor documental había disparado (y el
            # indicador/estado que dependen de él) deben converger igual
            # de determinista, o el viaje queda REQUIERE_REVISION con una
            # tarjeta que ya no tiene nada que mostrar. Sólo quita el/los
            # motivo(s) asociados a ESTE campo -- cualquier motivo
            # independiente (de otro campo, o técnico/operacional real)
            # se conserva intacto.
            for _clave, _valor in _limpiar_motivos_por_convergencia_silenciosa(fila, campo).items():
                fila[_clave] = _valor
                cambios[_clave] = _valor
            deltas[archivo] = {**deltas.get(archivo, {}), **cambios}
            guias_tocadas.add(str(fila.get("numero_guia", "")))
            m["resueltas_determinista"] = int(m["resueltas_determinista"]) + 1
            reg = {
                "archivo": archivo, "campo": campo, "valor_ocr": conv.valor_ocr_original,
                "valor_canonico": conv.valor_canonico, "confianza": conv.confianza,
                "evidencias": list(conv.evidencias),
            }
            if getattr(conv, "desempate", None):
                reg["desempate"] = conv.desempate
            m["resoluciones_deterministas"].append(reg)
            continue
        if conv is not None and conv.decision == CONTRADICCION_FUERTE:
            m["a_humano"] = int(m["a_humano"]) + 1
            if getattr(conv, "desempate", None):
                m.setdefault("desempates_vehiculo", []).append(conv.desempate)
            continue
        if (
            conv is not None
            and campo in ("patente_tracto", "patente_rampla")
            and getattr(conv, "desempate", None)
            and conv.desempate.get("candidatos")
        ):
            # Abstención con competidores reales -- traza del desempate
            # intentado (método ABSTENCION_AMBIGUA), aunque el caso siga
            # a B1 / a Javier.
            m.setdefault("desempates_vehiculo", []).append(conv.desempate)

        # 3) B1 -- sólo con evidencia INTERNA suficiente (nunca una
        #    tormenta de llamadas: sin proveedor o sin evidencia -> humano).
        if orquestador is None:
            m["a_humano"] = int(m["a_humano"]) + 1
            continue
        # Bloque E -- si la pasada B1 sobre motivos YA consultó este campo
        # en esta corrida, no se vuelve a llamar por una decisión
        # equivalente: se toma su resultado como final (quedó para Javier
        # si no se aplicó ahí).
        if campo in _campos_ya_evaluados_por_b1(fila):
            m["dedup_con_pasada_motivos"] = int(m.get("dedup_con_pasada_motivos", 0)) + 1
            m["a_humano"] = int(m["a_humano"]) + 1
            continue
        try:
            if campo == "cliente":
                evidencias = evidencia_cliente_interna(
                    nombre_documental=cliente_txt, rut_documental=rut_cliente,
                    numero_guia=str(fila.get("numero_guia", "")),
                    numero_transporte=str(fila.get("numero_transporte", "")),
                    carpeta_catalogos=carpeta_catalogos,
                )
            elif campo == "obra_destino":
                evidencias = evidencia_obra_interna(
                    nombre_documental=str(fila.get("obra_destino", "")),
                    cliente_documental=cliente_txt, rut_cliente_documental=rut_cliente,
                    despachar_a_documental=despachar_a, carpeta_catalogos=carpeta_catalogos,
                )
            else:
                evidencias = evidencia_vehiculo_interna(
                    campo=campo, valor_documental=str(fila.get(campo, "")),
                    rut_chofer=str(fila.get("rut_chofer", "")),
                    numero_transporte=str(fila.get("numero_transporte", "")),
                    filas=filas, carpeta_catalogos=carpeta_catalogos,
                )
        except Exception as exc:
            logger.warning("Segunda pasada -- evidencia %s omitida: %s", campo, exc)
            evidencias = ()
        if not evidencias:
            m["a_humano"] = int(m["a_humano"]) + 1
            continue

        contexto = ContextoRazonamiento(
            campo=campo, valor_documental=str(fila.get(campo, "")),
            rut_chofer=str(fila.get("rut_chofer", "")),
            numero_guia=str(fila.get("numero_guia", "")),
            numero_transporte=str(fila.get("numero_transporte", "")),
            evidencias=tuple(evidencias), resultado_motor="REQUIERE_REVISION",
            explicacion_motor=str(tarea["tipo"]),
            identidad_documento=archivo,
            identidad_operacional={
                "obra_destino": str(fila.get("obra_destino", "")),
                "cliente": cliente_txt, "direccion_entrega": despachar_a,
            },
            restricciones_dominio=("NO_INVENTAR_DATOS", "NO_ESCRIBIR_CATALOGOS", "MAXIMO_RONDAS_B1"),
        )
        m["entregadas_b1"] = int(m["entregadas_b1"]) + 1
        try:
            resultado = orquestador.resolver(contexto)
        except Exception as exc:
            texto = str(exc).lower()
            if "413" in texto or "request entity too large" in texto or "payload" in texto:
                m["b1_error_413"] = int(m["b1_error_413"]) + 1
            elif "429" in texto or "rate limit" in texto or "cooldown" in texto:
                m["b1_error_429_cooldown"] = int(m["b1_error_429_cooldown"]) + 1
            m["a_humano"] = int(m["a_humano"]) + 1
            continue

        estado = str(getattr(resultado, "estado", ""))
        clase = str(getattr(resultado, "clasificacion", ""))[:1]
        hipotesis = getattr(resultado, "hipotesis", None)
        if estado in ("ERROR_PROVEEDOR",):
            detalle = str(getattr(resultado, "detalle", "")).lower()
            if "429" in detalle or "rate limit" in detalle:
                m["b1_error_429_cooldown"] = int(m["b1_error_429_cooldown"]) + 1
            elif "413" in detalle:
                m["b1_error_413"] = int(m["b1_error_413"]) + 1
            m["a_humano"] = int(m["a_humano"]) + 1
            continue
        if estado == "BLOQUEADO_POR_VALIDACION":
            m["b1_bloqueado"] = int(m["b1_bloqueado"]) + 1
            val = getattr(resultado, "validacion", None)
            if val is not None:
                m["b1_bloqueado_motivos"].append(str(getattr(val, "motivo_rechazo", "")))
            m["a_humano"] = int(m["a_humano"]) + 1
            continue
        m["b1_respondio"] = int(m["b1_respondio"]) + 1
        aplicable = (
            clase == "A" and hipotesis is not None
            and getattr(hipotesis, "resultado", "") == "PROPUESTA"
            and getattr(hipotesis, "valor_propuesto", "")
        )
        if aplicable:
            fila[campo] = hipotesis.valor_propuesto
            deltas.setdefault(archivo, {})[campo] = hipotesis.valor_propuesto
            if campo == "cliente" and str(fila.get("rut_cliente", "")).strip() in ("", "No encontrado"):
                rut_canon = _rut_cliente_canonico(carpeta_catalogos, hipotesis.valor_propuesto)
                if rut_canon:
                    fila["rut_cliente"] = rut_canon
                    deltas[archivo]["rut_cliente"] = rut_canon
            guias_tocadas.add(str(fila.get("numero_guia", "")))
            m["b1_resolvio"] = int(m["b1_resolvio"]) + 1
            m["resoluciones_b1"].append({
                "archivo": archivo, "campo": campo,
                "valor_ocr": str(contexto.valor_documental),
                "valor_canonico": hipotesis.valor_propuesto,
                "clasificacion": clase,
            })
        else:
            m["b1_abstuvo"] = int(m["b1_abstuvo"]) + 1
            m["a_humano"] = int(m["a_humano"]) + 1

    # 4) REGENERAR la bandeja para las guías tocadas -- mismo mecanismo
    #    canónico (`detectar_decisiones_documento`), nunca se edita la
    #    lista a mano.
    if guias_tocadas:
        carpeta = Path(carpeta_catalogos)
        conservadas = [
            d for d in decisiones_pendientes
            if str((d.get("documento") or {}).get("numero_guia", "")) not in guias_tocadas
        ]
        regeneradas: list[dict[str, object]] = []
        for guia in guias_tocadas:
            fila = fila_por_guia.get(guia)
            if fila is None:
                continue
            try:
                regeneradas.extend(detectar_decisiones_documento(
                    archivo=str(fila.get("archivo", "")),
                    datos=_datos_sinteticos_desde_fila(fila),
                    carpeta_catalogos=carpeta,
                ))
            except (OSError, ValueError) as exc:
                logger.warning("Segunda pasada -- regeneración guía %s omitida: %s", guia, exc)
        decisiones_pendientes[:] = [*conservadas, *regeneradas]

    # 5) persistir las correcciones de fila -- relectura FRESCA bajo lock,
    #    sólo el delta calculado aquí (mismo patrón que _ejecutar_ia_operacional).
    if deltas:
        with bloqueo_sesion(ruta_csv.parent, "revalidacion_dataset"):
            with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
                frescas = list(csv.DictReader(archivo, delimiter=";"))
            por_archivo = {f.get("archivo", ""): f for f in frescas}
            for archivo_id, delta in deltas.items():
                objetivo = por_archivo.get(archivo_id)
                if objetivo is not None:
                    objetivo.update(delta)
            temporal = ruta_csv.with_suffix(ruta_csv.suffix + ".sp.tmp")
            with temporal.open("w", newline="", encoding="utf-8-sig") as archivo:
                escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore")
                escritor.writeheader(); escritor.writerows(frescas)
            temporal.replace(ruta_csv)

    return m


def consolidar_observabilidad_b1(
    *, ruta_csv: Path, archivos_objetivo: set[str],
    decisiones_pendientes: list[Mapping[str, object]],
    resumen_motivos: Mapping[str, object] | None,
    resumen_segunda_pasada: Mapping[str, object] | None,
) -> dict[str, object]:
    """OBSERVABILIDAD OBLIGATORIA -- un único registro por lote,
    auditable sin arqueología manual, que combina la pasada B1 sobre
    motivos (`resultado_atlas_ia_json` de cada fila) con la segunda
    pasada universal sobre decisiones. Nunca infiere: cuenta lo que
    quedó trazado."""
    motivos = dict(resumen_motivos or {})
    sp = dict(resumen_segunda_pasada or {})
    r: dict[str, object] = {
        "problemas_detectados": 0,
        "resueltos_determinista_antes_de_b1": int(sp.get("resueltas_determinista", 0)),
        "entregados_a_b1": int(sp.get("entregadas_b1", 0)),
        "b1_respondio": int(sp.get("b1_respondio", 0)) + int(sp.get("b1_abstuvo", 0)),
        "b1_resolvio_aplico": int(sp.get("b1_resolvio", 0)),
        "b1_se_abstuvo": int(sp.get("b1_abstuvo", 0)),
        "b1_bloqueado_validacion": int(sp.get("b1_bloqueado", 0)),
        "b1_bloqueado_motivos": list(sp.get("b1_bloqueado_motivos", []) or []),
        "b1_error_413": int(sp.get("b1_error_413", 0)),
        "b1_error_429_cooldown": int(sp.get("b1_error_429_cooldown", 0)),
        "dedup_tareas_equivalentes": int(sp.get("dedup_con_pasada_motivos", 0)),
        "decisiones_a_humano": int(sp.get("a_humano", 0)),
    }
    if ruta_csv.is_file():
        with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
            filas = list(csv.DictReader(archivo, delimiter=";"))
        for fila in filas:
            if fila.get("archivo") not in archivos_objetivo:
                continue
            try:
                trazas = json.loads(str(fila.get("resultado_atlas_ia_json", "")) or "[]")
            except (TypeError, ValueError):
                trazas = []
            for t in trazas if isinstance(trazas, list) else []:
                if not isinstance(t, dict):
                    continue
                if t.get("elegible_ia"):
                    r["problemas_detectados"] = int(r["problemas_detectados"]) + 1
                if t.get("razon_no_elegible") in {"SIN_EVIDENCIA_PARA_RAZONAR", "SIN_PROVEEDOR_IA_CONFIGURADO"}:
                    pass  # ni resuelto ni entregado -- ya cae en "a humano" por el motivo
                if t.get("llamada_realizada"):
                    r["entregados_a_b1"] = int(r["entregados_a_b1"]) + 1
                estado = str(t.get("estado", ""))
                if estado in ("RESUELTO_POR_IA", "ABSTENCION_IA"):
                    r["b1_respondio"] = int(r["b1_respondio"]) + 1
                if t.get("aplicado_operacionalmente"):
                    r["b1_resolvio_aplico"] = int(r["b1_resolvio_aplico"]) + 1
                if estado == "ABSTENCION_IA":
                    r["b1_se_abstuvo"] = int(r["b1_se_abstuvo"]) + 1
                if estado == "BLOQUEADO_POR_VALIDACION":
                    r["b1_bloqueado_validacion"] = int(r["b1_bloqueado_validacion"]) + 1
                    motivo = str((t.get("validacion") or {}).get("motivo_rechazo", ""))
                    if motivo:
                        r["b1_bloqueado_motivos"].append(motivo)
                if estado == "ERROR_PROVEEDOR":
                    detalle = str(t.get("detalle", "")).lower()
                    if "413" in detalle:
                        r["b1_error_413"] = int(r["b1_error_413"]) + 1
                    elif "429" in detalle or "rate limit" in detalle:
                        r["b1_error_429_cooldown"] = int(r["b1_error_429_cooldown"]) + 1
            # convergencia determinista (Bloque A) registrada en métricas
            try:
                met = json.loads(str(fila.get("metricas_procesamiento_json", "")) or "{}")
            except (TypeError, ValueError):
                met = {}
            r["resueltos_determinista_antes_de_b1"] = int(r["resueltos_determinista_antes_de_b1"]) + len(
                met.get("resoluciones_convergentes", []) or []
            )
    r["problemas_detectados"] = int(r["problemas_detectados"]) + int(sp.get("decisiones_detectadas", 0))
    # decisiones que finalmente siguen pendientes tras ambas pasadas
    r["decisiones_pendientes_finales"] = len([
        d for d in decisiones_pendientes
        if str((d.get("documento") or {}).get("archivo", "")) in archivos_objetivo
    ])
    r["b1_bloqueado_motivos"] = sorted(set(r["b1_bloqueado_motivos"]))
    r["latencia_b1_segundos"] = float(motivos.get("latencia_segundos", 0.0))
    return r


def _persistir_observabilidad_b1(ruta_csv: Path, registro: Mapping[str, object]) -> None:
    """Anexa una línea JSON por lote a `b1_observabilidad.jsonl` junto al
    dataset -- registro estructurado, no un dashboard, auditable directo."""
    try:
        import datetime as _dt

        linea = {"fecha": _dt.datetime.now(_dt.timezone.utc).isoformat(), **dict(registro)}
        destino = ruta_csv.parent / "b1_observabilidad.jsonl"
        with bloqueo_sesion(ruta_csv.parent, "revalidacion_dataset"):
            with destino.open("a", encoding="utf-8") as archivo:
                archivo.write(json.dumps(linea, ensure_ascii=False, sort_keys=True) + "\n")
            from atlas_core.estado_confirmado import punto_de_control_tras_escritura
            punto_de_control_tras_escritura(destino)
    except OSError as exc:
        logger.warning("No se pudo anexar b1_observabilidad.jsonl: %s", exc)


def escalar_resultado_ia_en_memoria(
    datos: Mapping[str, object], historial: Iterable[Mapping[str, object]],
    *, orquestador_ia: object = None, carpeta_catalogos: str | Path | None = None,
) -> tuple[dict[str, str], dict[str, int | float]]:
    """Entrada común para Mobile: reutiliza exactamente el escalamiento B1
    del lote (Bloque R7: el mismo registro universal, nunca un segundo
    camino de escalamiento para Mobile)."""
    datos_pre_b1: dict[str, object] = dict(datos)
    cliente_resuelto_por_rut = False
    if carpeta_catalogos is not None:
        cliente_resuelto_por_rut = _completar_cliente_ausente_por_rut_catalogado(
            datos_pre_b1, carpeta_catalogos, campo_rut="rut_cliente",
        )
    fila = {columna: str(datos_pre_b1.get(columna, "")) for columna in COLUMNAS}
    if cliente_resuelto_por_rut:
        motivos = {
            motivo.strip()
            for motivo in fila.get("motivos_revision_documento", "").split("|")
            if motivo.strip()
        }
        motivos.discard(MotivoRevisionDocumento.CLIENTE_AUSENTE.value)
        fila["motivos_revision_documento"] = " | ".join(sorted(motivos))
        fila["indicador_revision"] = "REVISAR" if any(
            motivo not in MOTIVOS_NO_BLOQUEANTES for motivo in motivos
        ) else "OK"
        fila["estado_documental"] = "REQUIERE_REVISION" if fila["indicador_revision"] == "REVISAR" else "OK"
    # Hallazgo REVISIÓN DE ATLAS (clase EXTRACCIÓN/CORROBORACIÓN, casos
    # reales 472624/472623 -- decisión ORIGEN_NO_CONFIRMADO duplicada y
    # "guía original no disponible"): `"__mobile_actual__"` es un
    # identificador puramente INTERNO/transitorio -- sólo existe para que
    # `_ejecutar_ia_operacional` sepa cuál fila del CSV temporal de abajo
    # es "la actual" cuando Mobile aún no conoce el `archivo` real (a
    # diferencia del lote, que ya trae nombres de archivo reales antes de
    # llegar aquí). Antes, ese placeholder se filtraba tal cual en
    # `salida` (el valor de retorno) -- de ahí terminaba en
    # `envio.json.datos_ocr.archivo` Y en `documento.archivo` de cualquier
    # decisión detectada con este `datos` en memoria (ver
    # `mobile.procesar_envio_mobile`). Esa misma decisión, detectada MÁS
    # TARDE contra la fila YA PERSISTIDA (con el `archivo` real), traía un
    # `documento.archivo` distinto -- mismo motivo lógico, `decision_id`
    # distinto -- duplicado en Revisión de Atlas, y la tarjeta con el
    # placeholder nunca podía resolver "ver evidencia" (no es una ruta
    # real). Se limpia acá, en el único lugar que conoce cuál de los dos
    # es real: si `archivo` no venía ya poblado en la entrada, nunca debe
    # salir poblado con el placeholder -- se restaura vacío antes de
    # devolver, exactamente como habría quedado sin este bloque.
    archivo_original = str(datos_pre_b1.get("archivo") or "")
    fila["archivo"] = fila.get("archivo") or "__mobile_actual__"
    filas = [{columna: str(f.get(columna, "")) for columna in COLUMNAS} for f in historial]
    filas.append(fila)
    with tempfile.TemporaryDirectory(prefix="atlas_b1_") as temporal:
        ruta = Path(temporal) / "contexto.csv"
        with ruta.open("w", newline="", encoding="utf-8-sig") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore")
            escritor.writeheader(); escritor.writerows(filas)
        orquestador = orquestador_ia if orquestador_ia is not None else _crear_orquestador_ia_configurado(
            filas=filas, carpeta_catalogos=carpeta_catalogos,
        )
        resumen = _ejecutar_ia_operacional(ruta, {fila["archivo"]}, orquestador, carpeta_catalogos)
        with ruta.open(newline="", encoding="utf-8-sig") as archivo:
            salida = list(csv.DictReader(archivo, delimiter=";"))[-1]
    if not archivo_original:
        salida["archivo"] = ""
    return salida, resumen


# Bloque P2 -- BLOQUEO REAL DE PROCESAMIENTO DESKTOP: instrumentación simple
# de latencia por documento (no una plataforma de monitoreo). Etiquetas
# derivadas de las etapas ya medidas en `procesar_archivo` (`metricas`, más
# arriba) -- nunca inventa una etapa que no se mide realmente. Se imprime
# por consola (mismo canal por el que Desktop ya recibe el progreso "[n/N]
# archivo" línea a línea), útil tanto para diagnóstico en vivo como para
# quedar en el log de la corrida.
_ETIQUETAS_METRICAS = (
    ("carga_preprocesamiento_seg", "PREPROCESAMIENTO"),
    ("ocr_seg", "OCR"),
    ("extraccion_parsing_seg", "EXTRACCIÓN"),
    ("resolucion_corroboracion_seg", "RESOLUCIÓN/CREDIBILIDAD"),
    ("atlas_ia_seg", "ATLAS IA"),
    ("geocodificacion_routing_seg", "RUTA/GEOCODIFICACIÓN"),
    ("telemetria_seg", "GPS/TELEMETRÍA"),
)


def _imprimir_metricas_documento(
    identificador: str, metricas: Mapping[str, float] | None, *,
    estado: str, detalle_error: str = "",
) -> None:
    print(f"  {identificador}")
    if metricas:
        for clave, etiqueta in _ETIQUETAS_METRICAS:
            valor = metricas.get(clave)
            if valor is not None:
                print(f"    {etiqueta:<24} {float(valor):6.1f} s")
        total = metricas.get("total_documento_seg")
        if total is not None:
            print(f"    {'TOTAL':<24} {float(total):6.1f} s")
    if estado != "OK":
        print(f"    ESTADO: {estado}{(' -- ' + detalle_error) if detalle_error else ''}")


def _directorio_trazas_ocr_para_salida(ruta_csv: Path) -> Path:
    """Ubica trazas persistentes fuera del snapshot ``operacion/actual``.

    En la operación canónica, ``actual`` es el estado vigente y puede
    resetearse; las trazas son evidencia histórica y por eso son hermanas de
    ``evidencia_resuelta`` bajo ``operacion/trazas_ocr``. Para una salida
    local/de prueba que no sigue esa estructura, se mantiene el sidecar junto
    a la salida indicada por el llamador.
    """
    carpeta_salida = ruta_csv.parent
    if (
        carpeta_salida.name.casefold() == "actual"
        and carpeta_salida.parent.name.casefold() == "operacion"
    ):
        return carpeta_salida.parent / "trazas_ocr"
    return carpeta_salida / "trazas_ocr"


def procesar_carpeta(
    carpeta: str | Path,
    salida: str | Path,
    *,
    reprocesar: bool = False,
    cada: int = 20,
    procesador: Procesador | None = None,
    lector_ocr: object = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    proveedor: object = None,
    carpeta_catalogos: str | Path | None = None,
    proveedor_rutas: object = None,
    pais_operacion: str = PAIS_OPERACION_PREDETERMINADO,
    servicio_telemetria: object = None,
    orquestador_ia: object = None,
) -> dict[str, int | float]:
    """Procesa secuencialmente una carpeta, persistiendo avances periódicos.

    `servicio_telemetria` (Bloque TELEMETRÍA T2, opcional): se propaga
    igual que `proveedor_rutas` -- NUNCA se construye uno por defecto
    aquí (a diferencia de OCR/rutas). Telemetría es opt-in explícito: sin
    `servicio_telemetria`, el lote se procesa exactamente igual que antes
    de este bloque.

    Bloque P0 INGESTA FOCAL -- esta función NUNCA publica `reportes/
    actual`/`estado_operacion.json` por sí sola (sólo el CSV y, vía
    `resumen["decisiones_pendientes"]`, las decisiones detectadas EN
    ESTE lote -- el caller, p. ej. `analizar_guias_masivo.py`, es quien
    funde eso con la bandeja ya persistida y publica). La reconciliación
    focal de cierre (PlanImpacto -> `reconciliar_estado_derivado(guias_
    objetivo=...)`) vive en ese caller, DESPUÉS de publicar la bandeja
    -- nunca aquí, porque aquí `decisiones_pendientes.json` en disco
    todavía no incluye las decisiones nuevas de este lote (ver
    `resumen["archivos_procesados_ahora"]`, expuesto para que el caller
    pueda construir el PlanImpacto sin volver a descubrir qué se acaba
    de procesar).

    Sin `procesador` ni `lector_ocr` explícitos, se construye **un solo**
    `ProveedorOCR` (vía `crear_proveedor_ocr()` — PaddleOCR si está
    disponible, si no EasyOCR) para todo el lote, y se reutiliza para cada
    archivo — el modelo no se recarga por imagen. Si se entrega
    `lector_ocr` explícito, se conserva el camino EasyOCR directo de
    siempre, sin pasar por el proveedor (compatibilidad).

    `proveedor_rutas` (Bloque E2E R1, opcional): igual patrón que
    `proveedor` pero para rutas -- se construye **un solo**
    `OpenRouteService()` para todo el lote (una sola credencial leída, una
    sola conexión reutilizada) si hay `carpeta_catalogos` y no se entrega
    uno explícito.
    """
    if cada < 1:
        raise ValueError("La frecuencia de guardado debe ser mayor que cero")
    if (
        fecha_desde is not None
        and fecha_hasta is not None
        and fecha_desde > fecha_hasta
    ):
        raise ValueError("fecha_desde no puede ser posterior a fecha_hasta")

    inicio = time.perf_counter()
    raiz = Path(carpeta).resolve()
    ruta_csv = Path(salida)
    contiene_datos = _validar_csv_existente(ruta_csv)
    if reprocesar and contiene_datos:
        raise FileExistsError(
            "No se puede usar --reprocesar con un CSV que ya contiene datos. "
            "Use una ruta de salida nueva o inexistente."
        )
    archivos = descubrir_archivos(raiz)
    ruta_manifiesto_ingesta = _persistir_manifiesto_seleccion_desktop(
        raiz=raiz, archivos=archivos, ruta_csv=ruta_csv,
    )
    recepcion_por_nombre = {
        str(s.get("nombre_archivo", "")): str(s.get("ingresado_en_utc", ""))
        for s in json.loads(ruta_manifiesto_ingesta.read_text(encoding="utf-8")).get("seleccion", [])
    }
    paginas_pdf: dict[str, PaginaPdfRasterizada] = {}
    errores_entrada: dict[str, str] = {}
    entradas_ocr = _preparar_entradas_ocr(
        raiz=raiz, archivos=archivos, ruta_csv=ruta_csv,
        paginas_pdf=paginas_pdf, errores_entrada=errores_entrada,
    )
    procesados = set() if reprocesar else _archivos_ya_procesados(ruta_csv)
    identidades_existentes = _identidades_documentales_existentes(ruta_csv)
    archivos_por_identidad = _archivos_por_identidad_documental(ruta_csv)
    archivos_procesados_ahora: set[str] = set()
    pendientes: list[dict[str, str]] = []
    decisiones_pendientes: list[dict[str, object]] = []
    resumen: dict[str, object] = {
        "encontrados": len(entradas_ocr),
        "procesados": 0,
        "omitidos": 0,
        "errores": 0,
        "barras": 0,
        "rollos": 0,
        "mixtos": 0,
        "no_determinados": 0,
        "tiempo_total_segundos": 0.0,
        "promedio_segundos_archivo": 0.0,
        "reingestas_omitidas": 0,
        "evidencias_adicionales": [],
        "evidencias_adicionales_ambiguas": [],
        "manifiesto_ingesta": str(ruta_manifiesto_ingesta),
        "decisiones_pendientes": decisiones_pendientes,
        "relecturas": [],
    }
    raiz_atlas_relectura = None if reprocesar else _raiz_atlas_para_relectura(raiz, ruta_csv)
    filas_vigentes_por_archivo: dict[str, dict[str, str]] = {}
    en_investigacion_relectura: frozenset[str] = frozenset()
    if raiz_atlas_relectura is not None and ruta_csv.is_file():
        with ruta_csv.open("r", newline="", encoding="utf-8-sig") as _archivo_vigente:
            filas_vigentes_por_archivo = {
                str(f.get("archivo", "")): f for f in csv.DictReader(_archivo_vigente, delimiter=";")
            }
        en_investigacion_relectura = frozenset(archivos_en_investigacion(raiz_atlas_relectura))

    # P0 16/12/2026 -- identidad documental vs evidencia fotográfica: una foto
    # NUEVA (otro nombre) de una guía ya registrada nunca crea otra fila; se
    # evalúa como relectura del documento canónico. Una foto ya evaluada
    # (mismos bytes) no vuelve a pasar por OCR.
    resumen["fotos_identicas"] = []
    resumen["evidencias_sin_identidad"] = []
    # Documentos enviados a Revisión por contradicción entre fotos: entran a
    # la reconciliación focal del llamador, nunca a la IA operacional (la
    # decide una persona).
    resumen["archivos_con_contradiccion"] = []
    archivos_por_guia_vigente: dict[str, list[str]] = {}
    for _archivo_vigente, _fila_vigente in filas_vigentes_por_archivo.items():
        _guia_vigente = str(_fila_vigente.get("numero_guia", "")).strip()
        if _guia_vigente not in _AUSENTES_RELECTURA:
            archivos_por_guia_vigente.setdefault(_guia_vigente, []).append(_archivo_vigente)
    _huellas_cache: list[dict[str, str]] = []

    def huella_ya_evaluada(sha: str) -> str:
        if not _huellas_cache:
            from atlas_core.reproceso_evidencia import huellas_evidencia_conocidas
            _huellas_cache.append(huellas_evidencia_conocidas(
                raiz_atlas_relectura, version_reglas=RELECTURA_REGLAS_VERSION, excluir_lote=raiz.name,
            ))
        return _huellas_cache[0].get(sha, "")

    def documento_para_nueva_evidencia(fila_nueva: Mapping[str, str], identificador: str) -> tuple[str, str]:
        """(archivo canónico, "") si la foto es evidencia de UNA guía ya
        registrada; ("", motivo) si lo es pero no puede asignarse sin
        ambigüedad (nunca se crea fila); ("", "") si es un documento nuevo.
        La guía leída manda; el nombre ``<guía>.jpg`` elegido en Desktop es
        un indicio que nunca contradice lo leído."""
        guia = str(fila_nueva.get("numero_guia", "")).strip()
        por_lectura = archivos_por_guia_vigente.get(guia, []) if guia not in _AUSENTES_RELECTURA else []
        nombre = Path(identificador.split("::")[0]).stem
        por_nombre = archivos_por_guia_vigente.get(nombre, []) if re.fullmatch(r"\d{3,12}", nombre) else []
        if len(por_lectura) > 1 or (not por_lectura and len(por_nombre) > 1):
            return "", "GUIA_REGISTRADA_EN_VARIAS_FILAS"
        if por_lectura and por_nombre and por_lectura != por_nombre:
            return "", "GUIA_LEIDA_DISTINTA_DEL_NOMBRE"
        return (por_lectura or por_nombre or [""])[0], ""

    def detectar_relectura(ruta: Path, identificador: str) -> dict[str, object] | None:
        """Foto con el `archivo` de un documento ya ingresado y OTRO
        contenido -> candidata a relectura. Mismo contenido que la vigente,
        o ya evaluado antes -> None (se omite como siempre)."""
        if (
            raiz_atlas_relectura is None or identificador in paginas_pdf
            or separar_identificador_pagina_pdf(identificador)[1] is not None
            or identificador not in filas_vigentes_por_archivo
        ):
            return None
        sha_nuevo = sha256_binario(ruta.read_bytes())
        anterior = resolver_ruta_evidencia(raiz_atlas_relectura, identificador, excluir_lote=raiz)
        sha_anterior = sha256_binario(anterior.ruta.read_bytes()) if anterior.ruta is not None else ""
        if sha_nuevo == sha_anterior or relectura_ya_registrada(
            raiz_atlas_relectura, identificador, sha_nuevo, version_reglas=RELECTURA_REGLAS_VERSION,
        ):
            return None
        lote_anterior = anterior.ruta.parent.name if anterior.ruta is not None else ""
        return {"sha256": sha_nuevo, "anterior": {"lote": lote_anterior, "sha256": sha_anterior}}

    def cerrar_relectura(
        identificador: str, relectura: Mapping[str, object], *, motivo: str,
        fila_nueva: Mapping[str, str], cambios: Mapping[str, list[str]] | None = None,
        conservados: Mapping[str, str] | None = None,
        confianzas_transporte: tuple[float | None, float | None] = (None, None),
        contradicciones: Mapping[str, list[str]] | None = None,
    ) -> None:
        resultado = RELECTURA_RECHAZADA if motivo else RELECTURA_PROMOVIDA
        detalle = {
            **({"contradicciones": dict(contradicciones)} if contradicciones else {}),
            "numero_guia": str(fila_nueva.get("numero_guia", "")),
            "numero_transporte": str(fila_nueva.get("numero_transporte", "")),
            "cambios": dict(cambios or {}),
            # Trazabilidad por campo: qué evidencia resolvió cada dato.
            "conservados_de_evidencia_anterior": dict(conservados or {}),
            "confianza_transporte": {"anterior": confianzas_transporte[0], "nueva": confianzas_transporte[1]},
            "reglas": RELECTURA_REGLAS_VERSION,
        }
        registrar_relectura(
            raiz_atlas_relectura, archivo=identificador, lote=raiz.name, sha256=str(relectura["sha256"]),
            resultado=resultado, motivo=motivo, anterior=relectura["anterior"], detalle=detalle,
            evidencia=relectura.get("evidencia"),
        )
        resumen["relecturas"].append({"archivo": identificador, "resultado": resultado, "motivo": motivo, **detalle,
                                      **({"evidencia_foto": dict(relectura["evidencia"])} if relectura.get("evidencia") else {})})
        if contradicciones:
            print(f"    CONTRADICCIÓN ENTRE FOTOS ({', '.join(sorted(contradicciones))}): el documento pasa a Revisión.")
        if motivo:
            print(f"    RELECTURA RECHAZADA ({motivo}): se conserva la extracción vigente.")
        else:
            print(f"    RELECTURA PROMOVIDA: {len(detalle['cambios'])} campo(s) actualizados desde la nueva evidencia.")

    from atlas_core.reproceso_evidencia import leer_aplicaciones, marcar_contradicciones
    aplicaciones_ledger = leer_aplicaciones(ruta_csv) if raiz_atlas_relectura is not None else []

    lector_compartido = lector_ocr
    proveedor_compartido = proveedor
    proveedor_rutas_compartido = proveedor_rutas

    directorio_trazas_ocr = _directorio_trazas_ocr_para_salida(ruta_csv)

    def ejecutar(
        ruta: Path, identificador: str, recolector_documento: Callable[[list[dict[str, object]]], None],
    ) -> Mapping[str, object]:
        nonlocal lector_compartido, proveedor_compartido, proveedor_rutas_compartido
        if identificador in errores_entrada:
            raise ErrorEntradaDocumento(errores_entrada[identificador])
        if procesador is not None:
            return procesador(ruta)

        argumentos_archivo: dict[str, object] = {}
        if carpeta_catalogos is not None:
            argumentos_archivo["carpeta_catalogos"] = carpeta_catalogos
            argumentos_archivo["recolector_decisiones"] = recolector_documento
            if proveedor_rutas_compartido is None:
                from atlas_core.rutas.openrouteservice import OpenRouteService
                from atlas_core.rutas.cache_geocodificacion import (
                    ProveedorRutasConCacheGeocodificacion,
                    RepositorioCacheGeocodificacion,
                )

                # INFRAESTRUCTURA S2.1: mismo motivo que en
                # `procesar_archivo` -- caché portable de geocodificación
                # compartida por todo el lote. Bloque P0 AISLAMIENTO DE
                # CACHÉ -- misma `raiz_atlas` derivada que en
                # `procesar_archivo`.
                proveedor_rutas_compartido = ProveedorRutasConCacheGeocodificacion(
                    OpenRouteService(pais=pais_operacion),
                    RepositorioCacheGeocodificacion(raiz_atlas=Path(carpeta_catalogos).parent),
                )
                logger.info(
                    "procesar_carpeta: proveedor de rutas creado una sola vez para todo el lote (%s)",
                    type(proveedor_rutas_compartido).__name__,
                )
            argumentos_archivo["proveedor_rutas"] = proveedor_rutas_compartido
            if servicio_telemetria is not None:
                # A diferencia del proveedor OCR/rutas, nunca se
                # construye un servicio de telemetría por defecto aquí --
                # requiere credencial/configuración explícita del
                # llamador (Fase J, opt-in).
                argumentos_archivo["servicio_telemetria"] = servicio_telemetria

        pagina_pdf = paginas_pdf.get(identificador)
        if pagina_pdf is not None and pagina_pdf.ruta_texto is not None:
            # Página PDF con texto embebido utilizable: MISMO
            # `procesar_archivo`, sólo cambia la fuente de líneas/bloques
            # (sidecar) -- las lecturas focales siguen yendo al OCR real.
            if lector_ocr is None and proveedor_compartido is None:
                proveedor_compartido = crear_proveedor_ocr()
            proveedor_documento, lector_documento = proveedor_para_documento(
                ruta_texto_pdf=pagina_pdf.ruta_texto,
                proveedor=proveedor_compartido if lector_ocr is None else None,
                lector_ocr=lector_compartido,
            )
            if fecha_desde is not None or fecha_hasta is not None:
                argumentos_archivo.update(fecha_desde=fecha_desde, fecha_hasta=fecha_hasta)
            return procesar_archivo(
                ruta, proveedor=proveedor_documento, lector_ocr=lector_documento,
                **argumentos_archivo,
            )

        if lector_ocr is not None:
            # Compatibilidad: EasyOCR explícito, sin pasar por el proveedor.
            if fecha_desde is None and fecha_hasta is None:
                return procesar_archivo(
                    ruta, lector_ocr=lector_compartido, **argumentos_archivo
                )
            return procesar_archivo(
                ruta, lector_ocr=lector_compartido,
                fecha_desde=fecha_desde, fecha_hasta=fecha_hasta,
                **argumentos_archivo,
            )

        if proveedor_compartido is None:
            # `crear_proveedor_ocr` es el nombre de módulo (envoltorio con
            # import diferido, ver arriba) -- nunca un import local aquí.
            proveedor_compartido = crear_proveedor_ocr()
            logger.info(
                "procesar_carpeta: proveedor OCR creado una sola vez para todo el lote (%s)",
                type(proveedor_compartido).__name__,
            )
        if fecha_desde is None and fecha_hasta is None:
            return procesar_archivo(
                ruta, proveedor=proveedor_compartido, **argumentos_archivo
            )
        return procesar_archivo(
            ruta, proveedor=proveedor_compartido,
            fecha_desde=fecha_desde, fecha_hasta=fecha_hasta,
            **argumentos_archivo,
        )

    def _procesar_evidencia_de_documento_registrado(
        *, identificador: str, ruta: Path, fila: dict[str, str], canonico: str, sha: str,
    ) -> None:
        """Foto con otro nombre de una guía ya registrada (Desktop sobre un
        documento nacido en Desktop o en Mobile): misma política que la
        relectura con el mismo nombre, sobre la fila canónica, nunca una fila
        nueva. La foto queda en su lote y en el registro de relecturas."""
        from atlas_core.reproceso_evidencia import ruta_relativa_evidencia
        from atlas_core.trazabilidad_ocr import ruta_traza_ocr
        vigente = filas_vigentes_por_archivo[canonico]
        anterior = resolver_ruta_evidencia(raiz_atlas_relectura, canonico, excluir_lote=raiz)
        relectura_x = {
            "sha256": sha,
            "anterior": {"lote": anterior.ruta.parent.name if anterior.ruta is not None else "",
                         "sha256": sha256_binario(anterior.ruta.read_bytes()) if anterior.ruta is not None else ""},
            "evidencia": {"nombre": identificador, "lote": raiz.name,
                          "ruta_relativa": ruta_relativa_evidencia(raiz_atlas_relectura, ruta)},
        }
        if canonico in en_investigacion_relectura:
            cerrar_relectura(canonico, relectura_x, motivo="DOCUMENTO_EN_INVESTIGACION", fila_nueva=vigente)
            resumen["omitidos"] += 1
            return
        confianzas = (
            _confianza_ocr_de_valor(ruta_traza_ocr(directorio_trazas_ocr, canonico),
                                    str(vigente.get("numero_transporte", "")).strip()),
            _confianza_ocr_de_valor(ruta_traza_ocr(directorio_trazas_ocr, identificador),
                                    str(fila.get("numero_transporte", "")).strip()),
        )
        motivo, contradicciones, conservar = evaluar_nueva_evidencia(
            vigente, fila, identidades_existentes=identidades_existentes, aplicaciones=aplicaciones_ledger,
            confianzas_transporte=confianzas, exigir_mejora=True,
        )
        cambios: dict[str, list[str]] = {}
        conservados: dict[str, str] = {}
        if not motivo:
            cambios = _promover_relectura(ruta_csv, archivo=canonico, fila_nueva=fila, conservados=conservados,
                                          conservar_vigentes=conservar)
            _instalar_traza_relectura(directorio_trazas_ocr, directorio_trazas_ocr, canonico,
                                      sha_anterior=str(relectura_x["anterior"]["sha256"]),
                                      identificador_nuevo=identificador, conservar_origen=True)
            if carpeta_catalogos is not None:
                # Las tarjetas del documento se recalculan desde su fila
                # promovida (las de la extracción reemplazada se descartan al
                # publicar, `descartar_decisiones_de_relecturas_promovidas`).
                from atlas_core.decisiones_pendientes import detectar_decisiones_documento
                promovida = next((f for f in _leer_filas_csv(ruta_csv) if f.get("archivo") == canonico), None)
                if promovida is not None:
                    decisiones_pendientes.extend(detectar_decisiones_documento(
                        archivo=canonico, datos=_datos_sinteticos_desde_fila(promovida),
                        carpeta_catalogos=Path(carpeta_catalogos),
                    ))
            resumen["procesados"] += 1
            archivos_procesados_ahora.add(canonico)
        else:
            if contradicciones:
                marcar_contradicciones(ruta_csv, archivo=canonico, campos=contradicciones)
                resumen["archivos_con_contradiccion"].append(canonico)
            # Contrato previo: una foto de un documento ya registrado que no
            # se aprovecha cuenta como reingesta omitida (nunca fila nueva).
            resumen["reingestas_omitidas"] += 1
        cerrar_relectura(canonico, relectura_x, motivo=motivo, fila_nueva=fila, cambios=cambios,
                         conservados=conservados, confianzas_transporte=confianzas, contradicciones=contradicciones)
        if not motivo or contradicciones:
            actualizada = next((f for f in _leer_filas_csv(ruta_csv) if f.get("archivo") == canonico), None)
            if actualizada is not None:
                filas_vigentes_por_archivo[canonico] = actualizada

    try:
        for indice, (ruta, identificador) in enumerate(entradas_ocr, start=1):
            print(f"[{indice}/{len(entradas_ocr)}] {identificador}")
            relectura: dict[str, object] | None = None
            if identificador in procesados:
                relectura = detectar_relectura(ruta, identificador)
                if relectura is None:
                    resumen["omitidos"] += 1
                    continue
                if identificador in en_investigacion_relectura:
                    cerrar_relectura(
                        identificador, relectura, motivo="DOCUMENTO_EN_INVESTIGACION",
                        fila_nueva=filas_vigentes_por_archivo[identificador],
                    )
                    resumen["omitidos"] += 1
                    continue
            sha_entrada = ""
            if (
                relectura is None and raiz_atlas_relectura is not None and identificador not in paginas_pdf
                and identificador not in errores_entrada and separar_identificador_pagina_pdf(identificador)[1] is None
                and ruta.is_file()
            ):
                sha_entrada = sha256_binario(ruta.read_bytes())
                canonico_identico = huella_ya_evaluada(sha_entrada)
                if canonico_identico:
                    resumen["omitidos"] += 1
                    resumen["fotos_identicas"].append(
                        {"archivo": identificador, "archivo_canonico": canonico_identico, "sha256": sha_entrada})
                    print(f"    FOTO IDÉNTICA a la evidencia ya evaluada de {canonico_identico}: no se reprocesa.")
                    continue

            inicio_intento = time.perf_counter()
            decisiones_documento: list[dict[str, object]] = []
            # La traza OCR de una relectura se escribe aparte hasta saber
            # si se promueve: la del documento sigue describiendo la
            # evidencia vigente.
            directorio_traza_documento = (
                directorio_trazas_ocr / "_relecturas" / raiz.name if relectura is not None
                else directorio_trazas_ocr
            )
            token_traza = (
                _CONTEXTO_TRAZA_OCR.set((directorio_traza_documento, identificador))
                if procesador is None else None
            )
            try:
                resultado = dict(ejecutar(ruta, identificador, decisiones_documento.extend))
                fila = {
                    columna: str(resultado.get(columna, ""))
                    for columna in COLUMNAS
                }
                fila.update(
                    archivo=identificador,
                    estado_procesamiento="OK",
                    error="",
                )
                if relectura is None:
                    anotar_fecha_recepcion(
                        fila, recepcion_por_nombre.get(Path(identificador.split("::")[0]).name))
                _imprimir_metricas_documento(
                    identificador,
                    json.loads(fila.get("metricas_procesamiento_json") or "{}"),
                    estado="OK",
                )
                if relectura is not None:
                    from atlas_core.trazabilidad_ocr import ruta_traza_ocr
                    vigente_relectura = filas_vigentes_por_archivo[identificador]
                    confianzas_transporte = (
                        _confianza_ocr_de_valor(ruta_traza_ocr(directorio_trazas_ocr, identificador),
                                                str(vigente_relectura.get("numero_transporte", "")).strip()),
                        _confianza_ocr_de_valor(ruta_traza_ocr(directorio_traza_documento, identificador),
                                                str(fila.get("numero_transporte", "")).strip()),
                    )
                    motivo_rechazo, contradicciones, conservar = evaluar_nueva_evidencia(
                        vigente_relectura, fila,
                        identidades_existentes=identidades_existentes, aplicaciones=aplicaciones_ledger,
                        confianzas_transporte=confianzas_transporte,
                    )
                    cambios_relectura: dict[str, list[str]] = {}
                    conservados_relectura: dict[str, str] = {}
                    if not motivo_rechazo:
                        cambios_relectura = _promover_relectura(
                            ruta_csv, archivo=identificador, fila_nueva=fila, conservados=conservados_relectura,
                            conservar_vigentes=conservar,
                        )
                        _instalar_traza_relectura(
                            directorio_trazas_ocr, directorio_traza_documento, identificador,
                            sha_anterior=str(relectura["anterior"]["sha256"]),
                        )
                    elif contradicciones:
                        marcar_contradicciones(ruta_csv, archivo=identificador, campos=contradicciones)
                    cerrar_relectura(
                        identificador, relectura, motivo=motivo_rechazo, fila_nueva=fila, cambios=cambios_relectura,
                        conservados=conservados_relectura, confianzas_transporte=confianzas_transporte,
                        contradicciones=contradicciones,
                    )
                    if motivo_rechazo:
                        if contradicciones:
                            resumen["archivos_con_contradiccion"].append(identificador)
                        resumen["omitidos"] += 1
                        continue
                    decisiones_pendientes.extend(decisiones_documento)
                    archivos_procesados_ahora.add(identificador)
                    resumen["procesados"] += 1
                    resumen[{
                        "BARRAS": "barras", "ROLLOS": "rollos", "MIXTO": "mixtos",
                    }.get(fila["tipo_carga"], "no_determinados")] += 1
                    continue
                canonico, motivo_identidad = (
                    documento_para_nueva_evidencia(fila, identificador)
                    if sha_entrada else ("", "")
                )
                if motivo_identidad:
                    resumen["omitidos"] += 1
                    resumen["evidencias_sin_identidad"].append({
                        "archivo": identificador, "motivo": motivo_identidad, "sha256": sha_entrada,
                        "numero_guia": str(fila.get("numero_guia", "")),
                    })
                    print(f"    FOTO NO ASIGNADA ({motivo_identidad}): se conserva en el lote, sin fila nueva.")
                    continue
                if canonico:
                    _procesar_evidencia_de_documento_registrado(
                        identificador=identificador, ruta=ruta, fila=fila, canonico=canonico, sha=sha_entrada,
                    )
                    continue
                clasificacion_reingesta = clasificar_reingesta_documental(
                    numero_guia=fila.get("numero_guia", ""),
                    numero_transporte=fila.get("numero_transporte", ""),
                    identidades_existentes=identidades_existentes,
                )
                if clasificacion_reingesta is ClasificacionDuplicado.DUPLICADO_CONFIRMADO:
                    resumen["reingestas_omitidas"] += 1
                    print(
                        "    REINGESTA OMITIDA: la combinación "
                        f"guía={fila['numero_guia']} + transporte={fila['numero_transporte']} ya existe."
                    )
                    _asociar_pagina_pdf_como_evidencia_adicional(
                        identificador=identificador, pagina=paginas_pdf.get(identificador), fila=fila,
                        archivos_por_identidad=archivos_por_identidad, raiz=raiz, ruta_csv=ruta_csv, resumen=resumen,
                    )
                    continue
                decisiones_pendientes.extend(decisiones_documento)
            except Exception as error:  # cada documento es una unidad independiente
                if relectura is not None:
                    # Una relectura que falla nunca agrega una fila de error
                    # junto a la del documento: queda registrada y se omite.
                    cerrar_relectura(
                        identificador, relectura, motivo=f"EXTRACCION_FALLIDA:{type(error).__name__}",
                        fila_nueva=filas_vigentes_por_archivo[identificador],
                    )
                    resumen["omitidos"] += 1
                    continue
                duracion_hasta_fallo = time.perf_counter() - inicio_intento
                fila = {columna: "" for columna in COLUMNAS}
                fila.update(
                    archivo=identificador,
                    estado_procesamiento="ERROR",
                    error=f"{type(error).__name__}: {error}",
                    tipo_carga="NO DETERMINADO",
                    indicador_revision="REVISAR",
                )
                _imprimir_metricas_documento(
                    identificador,
                    {"total_documento_seg": duracion_hasta_fallo},
                    estado="ERROR",
                    detalle_error=fila["error"],
                )
                resumen["errores"] += 1
            finally:
                if token_traza is not None:
                    _CONTEXTO_TRAZA_OCR.reset(token_traza)

            contador_tipo = {
                "BARRAS": "barras",
                "ROLLOS": "rollos",
                "MIXTO": "mixtos",
                "NO DETERMINADO": "no_determinados",
            }.get(fila["tipo_carga"], "no_determinados")
            resumen[contador_tipo] += 1

            pendientes.append(fila)
            archivos_procesados_ahora.add(identificador)
            resumen["procesados"] += 1
            if len(pendientes) >= cada:
                # Bloque CONSISTENCIA OPERACIONAL -- mismo lock físico
                # (`"revalidacion_dataset"`) que protege cualquier
                # reemplazo completo del dataset (revalidaciones,
                # reproceso, aplicación de decisión): un append sin lock
                # puede perderse si un reemplazo completo concurrente
                # captura su propia foto justo antes de que este append
                # llegue a disco.
                with bloqueo_sesion(ruta_csv.parent, "revalidacion_dataset"):
                    _escribir_filas(ruta_csv, pendientes)
                pendientes.clear()
    finally:
        with bloqueo_sesion(ruta_csv.parent, "revalidacion_dataset"):
            _escribir_filas(ruta_csv, pendientes)
        pendientes.clear()

    corroborados = 0
    for _ in range(len(archivos_procesados_ahora)):
        nuevos = _corroborar_documentos_relacionados(ruta_csv, archivos_procesados_ahora)
        corroborados += nuevos
        if not nuevos:
            break
    resumen["documentos_relacionados_corroborados"] = corroborados
    # Caso real 475498: guía degradada del MISMO viaje que otras ya bien
    # leídas -- sus campos de viaje se corroboran por consenso de las
    # hermanas y sus decisiones se regeneran desde la fila corregida (mismo
    # mecanismo canónico que la segunda pasada universal).
    corroborados_viaje = _corroborar_campos_viaje_en_dataset(
        ruta_csv, archivos_procesados_ahora, directorio_trazas_ocr,
    )
    if corroborados_viaje:
        with ruta_csv.open("r", newline="", encoding="utf-8-sig") as _archivo:
            fila_por_archivo = {f.get("archivo", ""): f for f in csv.DictReader(_archivo, delimiter=";")}
        regeneradas: list[dict[str, object]] = []
        for archivo_corroborado in corroborados_viaje:
            fila = fila_por_archivo.get(archivo_corroborado)
            if fila is not None and carpeta_catalogos is not None:
                regeneradas.extend(detectar_decisiones_documento(
                    archivo=archivo_corroborado, datos=_datos_sinteticos_desde_fila(fila),
                    carpeta_catalogos=Path(carpeta_catalogos),
                ))
        decisiones_pendientes[:] = [
            d for d in decisiones_pendientes
            if str((d.get("documento") or {}).get("archivo", "")) not in corroborados_viaje
        ] + regeneradas
    resumen["documentos_mismo_viaje_corroborados"] = sorted(corroborados_viaje)
    resumen["destinos_historial_revertidos"] = _revertir_promociones_historial_contaminado(ruta_csv)
    resumen["destinos_historial_resueltos"] = _resolver_destinos_contaminados_por_historial(
        ruta_csv, archivos_procesados_ahora,
    )
    if carpeta_catalogos is not None:
        from atlas_core.convergencia_destino_confirmado import (
            revalidar_destinos_confirmados_convergentes, retirar_decisiones_destino_convergente,
        )
        with ruta_csv.open("r", newline="", encoding="utf-8-sig") as _archivo:
            guias_lote = {f.get("numero_guia", "") for f in csv.DictReader(_archivo, delimiter=";")
                          if f.get("archivo") in archivos_procesados_ahora}
        resumen["destinos_confirmados_convergentes"] = revalidar_destinos_confirmados_convergentes(
            ruta_dataset=ruta_csv, carpeta_catalogos=carpeta_catalogos,
            guias_objetivo=guias_lote, directorio_trazas=directorio_trazas_ocr,
        )
        decisiones_pendientes[:] = retirar_decisiones_destino_convergente(
            decisiones_pendientes, ruta_dataset=ruta_csv, carpeta_catalogos=carpeta_catalogos,
        )
    if orquestador_ia is None:
        # Bloque M2-C -- `ruta_csv` ya tiene TODO el lote volcado a disco
        # en este punto (ver el `finally` arriba); se relee fresco para
        # que las herramientas de investigación de origen vean el
        # dataset completo, nunca una foto vieja de antes del lote.
        filas_lote: list[dict[str, str]] = []
        if ruta_csv.is_file():
            with ruta_csv.open("r", newline="", encoding="utf-8-sig") as _archivo:
                filas_lote = list(csv.DictReader(_archivo, delimiter=";"))
        orquestador_ia = _crear_orquestador_ia_configurado(filas=filas_lote, carpeta_catalogos=carpeta_catalogos)
    inicio_ia_lote = time.perf_counter()
    resumen["atlas_ia"] = _ejecutar_ia_operacional(ruta_csv, archivos_procesados_ahora, orquestador_ia, carpeta_catalogos)
    duracion_ia_lote = time.perf_counter() - inicio_ia_lote
    # Bloque P2: a diferencia de las demás etapas, Atlas IA/B1 se ejecuta
    # UNA vez para todo el lote (no por documento, ver más arriba) -- por
    # eso `atlas_ia_seg` en las métricas por documento es siempre 0.0 (no
    # es un dato faltante, es honesto: ese costo no está atribuido ahí).
    # Su latencia real -- la que en un lote real puede tardar minutos por
    # ser llamadas de red a un LLM -- queda invisible si no se imprime acá.
    if resumen["atlas_ia"].get("llamadas"):
        print(
            f"  Atlas IA (lote): {resumen['atlas_ia']['llamadas']} llamada(s), "
            f"{resumen['atlas_ia'].get('latencia_segundos', 0.0):.1f} s de latencia de red "
            f"({duracion_ia_lote:.1f} s en total la etapa)"
        )

    # Bloque AUTORIDAD OPERACIONAL / SEGUNDA PASADA UNIVERSAL (Bloque C) --
    # TODA decisión pendiente (CLIENTE/OBRA/VEHICULO) pasa antes de Javier
    # por: resolución determinista (convergencia) -> B1 con evidencia
    # interna -> validación -> aplicación canónica -> regeneración de la
    # bandeja. Muta `decisiones_pendientes` in place.
    resumen["segunda_pasada_b1"] = _segunda_pasada_universal(
        ruta_csv, archivos_procesados_ahora, decisiones_pendientes,
        orquestador_ia, carpeta_catalogos,
    )
    _sp = resumen["segunda_pasada_b1"]
    if _sp.get("decisiones_detectadas"):
        print(
            f"  Segunda pasada B1: {_sp['decisiones_detectadas']} decisión(es) -- "
            f"{_sp['resueltas_determinista']} determinista, {_sp['b1_resolvio']} por B1, "
            f"{_sp['a_humano']} a Javier"
        )

    # Codex 472623/472624 -- un destino que B1 acaba de RECHAZAR por
    # evidencia (`VALOR_NO_RESPALDADO_POR_EVIDENCIA` / `BLOQUEADO_POR_
    # VALIDACION`) no puede seguir como RUTA_CALCULADA. Import perezoso:
    # `revalidacion_documental` importa este módulo.
    from atlas_core.revalidacion_documental import (
        revalidar_destino_contaminado_rut_etiqueta_sin_ocr,
        revalidar_destino_rechazado_por_evidencia_b1_sin_ocr,
    )
    resumen["destinos_rechazados_por_evidencia_b1"] = (
        revalidar_destino_rechazado_por_evidencia_b1_sin_ocr(ruta_dataset=ruta_csv)
    )["guias_actualizadas"]

    # Bloque CONTAMINACIÓN RUT+ETIQUETA (caso real 460486) -- un
    # `despachar_a_crudo` que ES el RUT del chofer seguido de una etiqueta
    # administrativa truncada (FECHA/HORA/...) nunca es una dirección real
    # ni puede sobrevivir como propuesta B1 válida; ver `revalidar_destino_
    # contaminado_rut_etiqueta_sin_ocr` (misma detección ya usada en
    # ingesta por `_despachar_a_lineal_contaminado`, nunca una regla
    # nueva). Corre sobre TODO el dataset en cada lote, igual que la
    # revalidación hermana de arriba, para que una fila ya persistida con
    # este patrón (de antes de que existiera esta detección) también
    # converja sin necesidad de reprocesar el documento.
    resumen["destinos_contaminados_rut_etiqueta"] = (
        revalidar_destino_contaminado_rut_etiqueta_sin_ocr(ruta_dataset=ruta_csv)
    )["guias_actualizadas"]

    # OBSERVABILIDAD OBLIGATORIA -- un único registro por lote (motivos +
    # segunda pasada) anexado a `b1_observabilidad.jsonl` y expuesto en el
    # resumen.
    resumen["b1_lote"] = consolidar_observabilidad_b1(
        ruta_csv=ruta_csv, archivos_objetivo=archivos_procesados_ahora,
        decisiones_pendientes=decisiones_pendientes,
        resumen_motivos=resumen.get("atlas_ia"),
        resumen_segunda_pasada=resumen.get("segunda_pasada_b1"),
    )
    _persistir_observabilidad_b1(ruta_csv, resumen["b1_lote"])

    tiempo_total = time.perf_counter() - inicio
    resumen["tiempo_total_segundos"] = tiempo_total
    resumen["promedio_segundos_archivo"] = (
        tiempo_total / resumen["procesados"] if resumen["procesados"] else 0.0
    )
    # Bloque P0 INGESTA FOCAL -- expone los archivos genuinamente nuevos
    # de ESTE lote para que el caller pueda construir el PlanImpacto de
    # una reconciliación focal (guías nuevas + afectadas causalmente,
    # p. ej. mismo `numero_transporte`) sin tener que re-descubrir qué se
    # acaba de procesar comparando snapshots del CSV.
    resumen["archivos_procesados_ahora"] = sorted(archivos_procesados_ahora)
    return resumen
