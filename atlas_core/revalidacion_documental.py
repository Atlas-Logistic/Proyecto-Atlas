"""R3.4/R3.6.2: revalidación de resultados documentales YA procesados contra
el estado VIGENTE de los catálogos, sin ejecutar OCR ni volver a extraer
ningún campo.

Resuelve dos casos concretos y generales, cada uno restringido a su propio
motivo -- nunca se mezclan ni se generaliza a una limpieza indiscriminada de
REVISAR:
  - ``OBRA_DESTINO_SIN_CORROBORAR`` queda obsoleto cuando, después de
    generado el dataset, la relación obra<->destino global fue confirmada
    (por la misma guía o por cualquier otra -- ver R3.3.1/R3.4.1).
  - ``PATENTE_SIN_HOMOLOGAR`` (R3.6.2) queda obsoleto cuando TODAS las
    patentes documentales relevantes de la fila (patente_tracto/
    patente_rampla) ya resuelven, de forma inequívoca, contra un vehículo
    CONFIRMADO+ACTIVO del catálogo vigente, con un tipo canónico compatible
    con el rol documental observado -- ver `revalidar_patente_sin_homologar_sin_ocr`.
Ante cualquier duda, ausencia de evidencia o incompatibilidad, la fila se
conserva intacta. El resto de la fila -- todo dato documental -- permanece
byte por byte igual.
"""
from __future__ import annotations
from atlas_core.alcance_revalidacion import alcance_guias, guias_en_alcance

import csv
import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Collection, Mapping

from atlas_core.almacenamiento_portable import bloqueo_sesion
from atlas_core.aplicacion_decisiones import (
    resolver_choferes_confirmados_por_ledger,
    resolver_clientes_confirmados_por_ledger,
    resolver_patentes_confirmadas_por_ledger,
)
from atlas_core.catalogo_clientes import CatalogoClientes, normalizar_nombre_cliente
from atlas_core.catalogo_destinos import (
    calle_de_direccion_catalogo,
    coincide_solo_por_numeracion_b_ocho,
    coincide_solo_por_numeracion_ocr,
    consolidar_destinos_equivalentes,
    direccion_confirmada_coincide,
    normalizar_nombre_destino,
    tiene_numeracion_b_inicial,
)
from atlas_core.catalogo_obras_destinos import CatalogoObrasDestinos, normalizar_nombre_obra
from atlas_core.catalogo_plantas import CatalogoPlantas, normalizar_nombre_planta
from atlas_core.catalogo_vehiculos import (
    CatalogoVehiculosAusenteError,
    CatalogoVehiculosCorruptoError,
    VersionCatalogoVehiculosDesconocidaError,
    Vehiculo,
    VehiculoDuplicadoError,
    cargar_catalogo_vehiculos,
    normalizar_patente_vehiculo,
)
from atlas_core.catalogos import (
    buscar_chofer_por_nombre_exacto,
    cargar_catalogo_json,
    buscar_chofer_por_rut,
    corroborar_chofer_por_nombre_y_rut_documental,
    resolver_nombre_chofer_difuso,
)
from atlas_core.direccion_equivalente import calle_numero_normalizado
from atlas_core.credibilidad_campos import (
    NivelCredibilidad, evaluar_credibilidad_direccion,
    evaluar_credibilidad_entidad_nombre, evaluar_credibilidad_material,
)
from atlas_core.extractor import (
    _es_rut_seguido_de_etiqueta_administrativa, _patente_valida, limpiar_sufijo_chofer_pegado,
    limpiar_sufijo_rut_pegado,
)
from atlas_core.incidencias_documentales import (
    TIPO_RUT_DOCUMENTAL_AUSENTE,
    TIPO_RUT_DOCUMENTAL_INVALIDO,
    TIPO_TRANSPORTE_AUSENTE_DOCUMENTAL,
    VALOR_CANONICO_CAMPO_REQUERIDO,
    VALOR_CANONICO_RUT_NO_CONFIRMADO,
    VALOR_DOCUMENTAL_CAMPO_AUSENTE,
    AlmacenIncidenciasDocumentales,
)
from atlas_core.mobile import RepositorioEnviosMobile
from atlas_core.modelos import EstadoValidacion
from atlas_core.clasificador_material import clasificar_material
from atlas_core.procesamiento_masivo import (
    COLUMNAS,
    LIMITE_CAMPO_CSV,
    COLUMNAS_PRE_INGESTA,
    COLUMNAS_PRE_G1C,
    COLUMNAS_PRE_CAPTURA,
    MOTIVOS_NO_BLOQUEANTES,
    MotivoRevisionDocumento,
    _combinar_fecha_hora,
    entrega_corroborada_por_mismo_viaje,
    _dividir_items_material_fusionados,
    _es_fragmento_estampado_no_material,
    _normalizar,
    _parsear_fecha_dd_mm_yyyy,
    extraer_descripcion_material,
)
from atlas_core.reporte_viajes import _sha256_archivo, generar_reporte_viajes
from atlas_core.rutas.modelos import EstadoRuta
from atlas_core.rutas.origen_evidencia import (
    FUENTE_CATEGORIA_DESTINO_EXTERNO,
    MOTIVO_CONTRADICCION_OPERACIONAL,
    MOTIVO_RESUELTO_POR_ELIMINACION_CATEGORIA,
    _es_el_propio_destino,
    conflicto_gps_tiene_evidencia_real,
    fusionar_evidencia_origen,
    plantas_mencionadas_en_conflicto_gps,
    resolver_planta_alternativa_por_categoria,
    resolver_planta_por_codigo_mobile,
    resolver_planta_unica_por_categoria,
)
from atlas_core.telemetria.enriquecimiento import enriquecer_documento_con_telemetria
from atlas_core.telemetria.modelos import EstadoSeleccionRecorrido
from atlas_core.telemetria.proveedor import ProveedorTelemetriaSoloCache
from atlas_core.telemetria.repositorio import RepositorioTelemetria
from atlas_core.telemetria.seleccion_recorrido import (
    ORIGEN_GPS_CONFIRMADO,
    ORIGEN_GPS_CONFLICTO,
    ORIGEN_GPS_ESTADIA_SIN_PLANTA,
    ORIGEN_GPS_NO_DETERMINADO,
)
from atlas_core.telemetria.servicio import ServicioTelemetria
from atlas_core.validadores import rut_documentalmente_confirmado_invalido, validar_rut_chileno
from atlas_core.replay_traza_ocr import reproducir_extraccion_geometrica_desde_traza
from atlas_core.trazabilidad_ocr import ruta_traza_ocr

# Bloque VALIDACIÓN E2E FOCAL 472593 -- causa raíz real: `rut_cliente` se
# agregó a `COLUMNAS` (Bloque RUT CLIENTE V1) explícitamente como
# "backward-compatible, un dataset existente sin esta columna sigue
# leyéndose igual" (ver docstring en `procesamiento_masivo.py`) -- pero
# `_leer_filas` seguía exigiendo un encabezado IDÉNTICO byte a byte a
# `COLUMNAS`, así que el dataset productivo real (nunca reescrito desde
# que se agregó esa columna) quedaba bloqueado para CUALQUIER
# revalidación sin OCR con "esquema incompatible" -- nunca se llegó a
# probar en producción real hasta este bloque. Mismo patrón ya usado en
# `procesamiento_masivo._validar_csv_existente`/`COLUMNAS_PRE_R4` para la
# migración R4 anterior: se acepta también el encabezado sin
# `rut_cliente` (la única columna agregada desde entonces); las filas
# leídas así, al reescribirse con `_escribir_filas_completas`
# (`DictWriter(fieldnames=COLUMNAS, ...)`, `restval=""` por defecto),
# quedan con `rut_cliente=""` para toda fila que no la traía -- nunca se
# INVENTA ni se migra un valor real, sólo se permite que el esquema
# avance de forma perezosa, igual que ya hace la migración R4.
_COLUMNAS_SIN_RUT_CLIENTE = [columna for columna in COLUMNAS if columna != "rut_cliente"]
# Bloque P0 CÓDIGO CLIENTE/DESTINATARIO: mismo patrón que
# `_COLUMNAS_SIN_RUT_CLIENTE` para la migración -- un dataset real
# (G:\) escrito antes de este bloque no trae `codigo_cliente`/
# `cod_destinatario` todavía; `_leer_filas` sigue aceptando ese
# encabezado hasta la próxima reescritura completa.
_COLUMNAS_SIN_CODIGO_CLIENTE_DESTINATARIO = [
    columna for columna in COLUMNAS if columna not in {"codigo_cliente", "cod_destinatario"}
]

SEPARADOR_MOTIVOS = " | "
_AUSENTES = {"", "No encontrado"}
_TIPO_TRACTO = "TRACTO"
_TIPO_CARRO = "CARRO"
_TIPO_CAMION_RIGIDO = "CAMION_RIGIDO"
_ERRORES_CATALOGO_VEHICULOS = (
    CatalogoVehiculosAusenteError,
    CatalogoVehiculosCorruptoError,
    VersionCatalogoVehiculosDesconocidaError,
    VehiculoDuplicadoError,
    OSError,
    ValueError,
)


def _transporte_identificable(fila: Mapping[str, str]) -> str:
    """`numero_transporte` que identifica un viaje, o "" si está ausente.

    "No encontrado" es un marcador de ausencia, no un transporte: agrupar
    por él junta guías de viajes distintos como si fueran hermanas (caso
    real 482179 tomó el origen de 472126 con MISMO_TRANSPORTE=No encontrado).
    """
    transporte = str(fila.get("numero_transporte", "")).strip()
    return "" if transporte in _AUSENTES else transporte


# Recuperaciones P0: versiones locales y deliberadamente pequeñas.  Se
# persisten dentro de la métrica ya propia de cada fila; no se introduce otro
# registro ni se convierte cada reconciliación en un reproceso masivo.
_VERSION_REPLAY_P0 = 1
_VERSION_MATERIAL_FOCAL_P0 = 1
_VERSION_MATERIAL_TRAZA_P0 = 1
_VERSION_MATERIAL_DESCRIPCION_FOCAL_P1 = 1
_LIMITE_MATERIAL_FOCAL_POR_CICLO = 2

logger = logging.getLogger(__name__)


# Bloque R2.5 -- INVARIANTE DE INVALIDACIÓN: caso real 464264 (destino
# corregido por decisión humana de "SODIMAC SA CORONEL" -> "AV GOLFO DE
# ARAUCO 3536"; la fila conservó 546,8 km / 10 h 22 min calculados para
# el destino ANTERIOR incluso después de que la geocodificación del
# destino nuevo quedara ambigua/pendiente). Regla general: si cambia una
# dependencia BASE usada para calcular la ruta (planta de origen o
# dirección de entrega), todo derivado calculado con el valor anterior
# (km, tiempo, proveedor, etiqueta geocodificada, comuna/región, estado/
# motivo de ruta, estado de entrega) deja INMEDIATAMENTE de ser
# publicable -- nunca sobrevive un valor stale de la dependencia vieja,
# aunque el recálculo todavía no pueda completarse. Pequeña abstracción
# reutilizable (no un framework de transacciones): función pura que
# devuelve sólo los campos a limpiar; quien llama decide cuándo
# invocarla (siempre ANTES de reemplazar la dependencia base) y si
# además dispara un recálculo inmediato (ver `aplicacion_decisiones.py`,
# ramas `DESTINO_NO_RESUELTO`/`ORIGEN_NO_CONFIRMADO`).
CAMPOS_DERIVADOS_RUTA: tuple[str, ...] = (
    "distancia_km", "duracion_min", "proveedor_ruta",
    "direccion_entrega", "localidad_entrega", "region_entrega",
    "estado_ruta", "motivo_ruta", "estado_entrega",
    # Bloque G1-C -- identidad territorial del destino por CÓDIGO opaco
    # (ver atlas_core.geografia.ContextoGeocodificacion, G1-B). Antes de
    # este bloque estas 3 columnas ni siquiera existían en el dataset --
    # se calculaban en memoria (ResultadoDestinoEntrega) pero nunca
    # llegaban a persistirse ni a esta lista, así que un cambio de
    # dependencia base (planta u origen) invalidaba correctamente
    # localidad_entrega/region_entrega (texto legacy) pero podía dejar
    # codigo_unidad/codigo_contexto de una unidad territorial que ya no
    # es la vigente. Mismo criterio que el resto de este tuple: se limpia
    # SIEMPRE que se invalida el resto de la ruta, nunca por separado.
    "codigo_pais", "codigo_unidad", "codigo_contexto",
)


def invalidar_derivados_ruta() -> dict[str, str]:
    """Devuelve el dict `{campo: ""}` de todos los campos derivados de
    ruta (ver `CAMPOS_DERIVADOS_RUTA`) -- se fusiona en la fila justo
    antes de reemplazar la dependencia base (destino u origen) que los
    produjo, para que ningún valor calculado con el valor anterior quede
    publicado ni un instante. Nunca inventa un resultado nuevo: sólo
    limpia: quien llama decide después si intenta recalcular."""
    return {campo: "" for campo in CAMPOS_DERIVADOS_RUTA}


def derivar_estado_ruta_tras_cambio_origen(fila: Mapping[str, object]) -> dict[str, str]:
    """Bloque OBSERVABILIDAD D1 -- deriva `estado_ruta`/`motivo_ruta` desde
    el estado REAL ya persistido (origen + destino), sin llamar ORS ni
    Onelogis. Corrige el hallazgo real (464717/464522): un origen resuelto
    DESPUÉS de que `motivo_ruta` quedó fijado en un texto relacionado a
    origen (por `revalidar_telemetria_sin_ocr` o por una confirmación
    humana de `ORIGEN_NO_CONFIRMADO`, ninguna de las dos toca estas dos
    columnas) deja esas columnas describiendo un problema que ya no
    existe -- y, peor, oculta que el destino de ese mismo documento
    también puede seguir bloqueado (enmascaramiento ya conocido).

    Función pura: recibe una fila y devuelve sólo los campos que deberían
    cambiar (`{}` si no hay nada que corregir) -- quien llama decide si
    y cómo fusionarlos. Reglas, en orden:
    - Si el origen sigue sin determinar: no hay nada que derivar -- el
      bloqueo real HOY es el origen, el texto ya es correcto tal cual.
    - Si ya existe una ruta calculada (`distancia_km` no vacío): no hay
      nada que derivar -- ya está correcto.
    - Si el origen ya está determinado pero el destino todavía no
      (`estado_entrega` distinto de `RESUELTO`): el texto pasa a
      expresar el bloqueo de DESTINO -- nunca inventa el detalle exacto
      (para eso habría que volver a geocodificar, fuera de alcance
      aquí); se deriva directamente de `estado_entrega`, que ya es la
      fuente de verdad confiable de si el destino está resuelto."""
    if not str(fila.get("planta_origen_nombre", "")).strip():
        return {}
    if str(fila.get("distancia_km", "")).strip():
        return {}
    estado_entrega = str(fila.get("estado_entrega", "")).strip()
    if not estado_entrega or estado_entrega == "RESUELTO":
        return {}
    return {"estado_ruta": "REQUIERE_REVISION", "motivo_ruta": f"DESTINO_{estado_entrega}"}


_COLUMNAS_ACEPTADAS = (
    COLUMNAS, COLUMNAS_PRE_INGESTA, COLUMNAS_PRE_G1C, COLUMNAS_PRE_CAPTURA, _COLUMNAS_SIN_RUT_CLIENTE,
    _COLUMNAS_SIN_CODIGO_CLIENTE_DESTINATARIO,
)


def _leer_filas(ruta_csv: Path, *, completas=False) -> list[dict[str, str]]:
    with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
        lector = csv.DictReader(archivo, delimiter=";")
        campos = list(lector.fieldnames or [])
        if campos not in _COLUMNAS_ACEPTADAS:
            raise ValueError(
                "El dataset tiene un esquema incompatible; se esperaba el encabezado oficial."
            )
        filas = list(lector)
        guias = guias_en_alcance(ruta_csv)
        return filas if guias is None or completas else [f for f in filas if str(f.get('numero_guia','')).strip() in guias]


def _huella_contenido_dataset(ruta_csv: Path) -> str | None:
    """Huella (sha256) SEMÁNTICA de las FILAS reales del dataset -- usa el
    mismo `_leer_filas` que ya usa cada revalidación de esta función, así
    que tolera exactamente lo mismo que ellas (p. ej. una línea en blanco
    al final del archivo, que `csv.DictReader` simplemente omite). A
    diferencia de `dataset_sha256` (hash BINARIO histórico de los bytes
    crudos del archivo -- ver Bloque R2.5 en `escribir_estado_operacion`,
    NUNCA se toca ni se reinterpreta acá), un artefacto inerte al final
    (sin fila real) no cuenta como cambio para ESTA huella -- sólo una
    fila agregada, quitada o con contenido modificado lo hace. Se graba
    en un campo APARTE (`huella_filas_dataset`), nunca en `dataset_sha256`
    -- evita alternar dos formatos distintos bajo la misma clave.
    ``None`` si el archivo no existe o tiene un esquema incompatible
    (mismos casos en que el resto de esta función tampoco puede leerlo)."""
    if not ruta_csv.is_file():
        return None
    try:
        filas = _leer_filas(ruta_csv, completas=True)
    except ValueError:
        return None
    return hashlib.sha256(repr(filas).encode("utf-8")).hexdigest()


def _reporte_vigente_valido(raiz: Path, estado: dict | None) -> bool:
    """``True`` si `estado` (de `leer_estado_operacion`) describe un
    reporte previo que de verdad existe en disco -- Hallazgo Codex #3
    (2da ronda): un `dataset_sha256`/`huella_filas_dataset` grabado no
    basta por sí solo si el `reporte_vigente` al que apuntan ya no está
    (carpeta borrada/movida); en ese caso no hay nada "previo" contra qué
    comparar, así que nunca se fuerza una regeneración sólo por eso."""
    if not estado or not estado.get("dataset_sha256"):
        return False
    reporte_vigente = estado.get("reporte_vigente")
    if not reporte_vigente:
        return False
    return (raiz / reporte_vigente / "viajes.csv").is_file()


def retirar_guia_ausente(motivos: object) -> str:
    """Motivos sin GUIA_AUSENTE, en su orden: un folio registrado ya no está ausente."""
    return SEPARADOR_MOTIVOS.join(m.strip() for m in str(motivos or "").split("|")
                                  if m.strip() and m.strip() != "GUIA_AUSENTE")


def _escribir_filas_completas(ruta_csv: Path, filas: list[dict[str, str]], *, transicion_folio=None) -> None:
    guias = guias_en_alcance(ruta_csv)
    if guias is not None:
        # Los revalidadores sólo reciben las filas afectadas. Publicar conserva
        # el resto desde el dataset vigente, nunca desde un snapshot anterior.
        from collections import defaultdict, deque
        nuevas = defaultdict(deque)
        for fila in filas:
            if str(fila.get('numero_guia','')).strip() not in guias:
                raise ValueError('Revalidación intentó escribir una guía fuera de alcance.')
            nuevas[(fila.get('archivo',''),fila.get('numero_guia',''))].append(fila)
        with ruta_csv.open(encoding='utf-8-sig',newline='') as f:
            completas = list(csv.DictReader(f,delimiter=';'))
        for i,fila in enumerate(completas):
            if str(fila.get('numero_guia','')).strip() in guias:
                clave = (fila.get('archivo',''),fila.get('numero_guia',''))
                if not nuevas[clave]: raise ValueError('Revalidación focal incompleta; no se publica.')
                completas[i] = nuevas[clave].popleft()
        if any(nuevas.values()): raise ValueError('Revalidación focal agregó documentos; no se publica.')
        filas = completas
    # Los datos documentales y derivados anteriores de un destino humano no
    # se reescriben durante una revalidacion automatica. La vista operacional
    # se obtiene del ledger; conservar las demas columnas sin cambios.
    from atlas_core.destino_operacional import identidades_destino_confirmado
    identidades = identidades_destino_confirmado(ruta_csv.parent / "decisiones_aplicadas.json")
    if identidades:
        with ruta_csv.open(encoding="utf-8-sig", newline="") as archivo:
            originales = {(str(f.get("archivo", "")).strip(), str(f.get("numero_guia", "")).strip()): f
                          for f in csv.DictReader(archivo, delimiter=";")}
        campos_protegidos = {"despachar_a_crudo", "latitud_entrega", "longitud_entrega", *CAMPOS_DERIVADOS_RUTA}
        claves_nuevas = [(str(f.get("archivo", "")).strip(), str(f.get("numero_guia", "")).strip()) for f in filas]
        if transicion_folio is not None and (transicion_folio[0], transicion_folio[1]) in identidades:
            archivo_id, guia_anterior, guia_nueva, transporte = transicion_folio
            antigua, nueva = (archivo_id, guia_anterior), (archivo_id, guia_nueva)
            candidatas = [f for f in filas if (str(f.get("archivo", "")).strip(), str(f.get("numero_guia", "")).strip()) == nueva]
            original = originales.get(antigua)
            admitidas = [{**original, "numero_guia": guia_nueva}] if original else []
            if original and not str(guia_anterior).strip().isdigit():
                # Folio que estaba ausente: además sólo puede retirarse GUIA_AUSENTE.
                admitidas.append({**admitidas[0], "motivos_revision_documento":
                                  retirar_guia_ausente(original.get("motivos_revision_documento"))})
            if (not original or len(candidatas) != 1 or claves_nuevas.count(antigua) != 0
                    or not transporte or str(original.get("numero_transporte", "")).strip() != transporte
                    or candidatas[0] not in admitidas):
                raise ValueError("Transición de folio no identifica un documento único e intacto")
            if antigua in identidades:
                identidades = (identidades - {antigua}) | {nueva}
                originales[nueva] = original
        for identidad in identidades:
            if identidad in originales and claves_nuevas.count(identidad) != 1:
                raise ValueError("Documento con destino confirmado eliminado o duplicado; escritura detenida")
        for fila in filas:
            clave = (str(fila.get("archivo", "")).strip(), str(fila.get("numero_guia", "")).strip())
            if clave in identidades:
                original = originales.get(clave)
                if original is None:
                    raise ValueError("Documento confirmado ausente; no se reescribe el dataset")
                for campo in campos_protegidos:
                    if campo in original:
                        fila[campo] = original[campo]
    # P-026 (493836): un documento que no se pudo leer nunca queda "OK" por
    # un recálculo desde sus motivos (no tiene ninguno): sigue en revisión.
    from atlas_core.documentos_sin_lectura import normalizar_estados_sin_lectura
    normalizar_estados_sin_lectura(filas)
    # Caso real 474823: un surrogate suelto en cualquier valor abortaba la
    # escritura UTF-8 a mitad de archivo. Se sanea sólo lo inválido (con
    # trazabilidad en el log); el texto Unicode válido queda intacto.
    from atlas_core.texto_unicode import sanear_filas_csv
    sanear_filas_csv(filas)
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", newline="", encoding="utf-8-sig", dir=ruta_csv.parent,
            prefix=f".{ruta_csv.name}.", suffix=".tmp", delete=False,
        ) as archivo:
            temporal = Path(archivo.name)
            escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore")
            escritor.writeheader()
            escritor.writerows(filas)
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(temporal, ruta_csv)
    except BaseException:
        # Cualquier fallo (no sólo OSError) debe retirar el temporal parcial:
        # en 474823 un UnicodeEncodeError dejó un .tmp truncado en actual/.
        if temporal is not None:
            temporal.unlink(missing_ok=True)
        raise


def resolver_obras_resueltas_por_ledger(ruta_ledger: str | Path) -> set[str]:
    """R4.9 -- índice de solo lectura del ledger: `numero_guia` de todo
    documento con AL MENOS una aplicación TERMINAL de `OBRA_DESCONOCIDA`
    (`REGISTRAR`/`NO_REGISTRAR`) o `DESTINO_SIN_CONFIRMAR`
    (`CONFIRMAR`/`NO_CONFIRMAR`) -- cualquiera sea el resultado, un humano
    ya revisó y decidió sobre la obra/destino de ESE documento exacto.

    Necesario porque `REGISTRAR` sin destino documental capturado (CASO C
    de `decision_destino_para_obra_registrada`: el documento nunca trajo
    un destino que preguntar) es, por diseño, terminal -- no genera ninguna
    decisión siguiente. Sin este índice, `OBRA_DESTINO_SIN_CORROBORAR`
    quedaba fijado para siempre en esa fila aunque la obra ya estuviera
    registrada y no hubiera ninguna pregunta pendiente que un humano
    pudiera responder -- caso real 472037 (`REGISTRAR` de "ING Y CONST
    FUNDAMENTA SPA", sin `despachar_a_crudo`)."""
    guias: set[str] = set()
    try:
        ledger = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return guias
    terminales = {
        ("OBRA_DESCONOCIDA", "REGISTRAR"), ("OBRA_DESCONOCIDA", "NO_REGISTRAR"),
        ("DESTINO_SIN_CONFIRMAR", "CONFIRMAR"), ("DESTINO_SIN_CONFIRMAR", "NO_CONFIRMAR"),
    }
    for aplicacion in ledger.get("aplicaciones", []):
        if (aplicacion.get("tipo"), aplicacion.get("accion")) not in terminales:
            continue
        numero_guia = str((aplicacion.get("documento") or {}).get("numero_guia", ""))
        if numero_guia:
            guias.add(numero_guia)
    return guias


def revalidar_obra_destino_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path, ruta_ledger: str | Path | None = None,
    guias_objetivo: Collection[str] | None = None,
) -> dict[str, object]:
    """Relee cada fila del dataset y reevalúa ÚNICAMENTE el motivo
    ``OBRA_DESTINO_SIN_CORROBORAR`` contra `resolver_obra_destino_confirmada_global`
    (sin cliente_id -- ver R3.4/R3.3.1). Si ahora resuelve, retira el motivo
    de esa fila y recalcula `indicador_revision`; nunca toca ningún otro
    campo. No ejecuta OCR ni vuelve a extraer nada -- sólo lee el dataset ya
    persistido y los catálogos vigentes. Se abstiene fila por fila ante
    cualquier duda (obra ausente/"No encontrado", error de catálogo, etc.).

    R4.8 -- además, retira el motivo cuando el texto de `obra_destino` de
    ESA misma fila normaliza EXACTO (sin fuzzy, misma comparación que ya
    usa `detectar_decisiones_documento`) al `cliente` de esa misma fila:
    "es el mismo hecho documental dos veces, no dos entidades" -- Motor ya
    reconoce este caso en detección (se abstiene de generar una pregunta,
    ver el bloque `claves_cliente`/`pass` de `detectar_decisiones_documento`),
    pero antes de este fix el motivo documental seguía fijado en el CSV sin
    ninguna vía para retirarse -- caso real 464981 (obra_destino ==
    cliente == "AMERICAN SCREW CHILE SPA"). Comparación puramente textual
    dentro del mismo documento, sin consultar catálogo -- no hace falta: si
    ambos campos ya dicen lo mismo, no hay identidad que corroborar.

    R4.9 -- `ruta_ledger` (opcional, compatible hacia atrás): si YA hay una
    aplicación terminal de obra/destino para ESTE `numero_guia` exacto (ver
    `resolver_obras_resueltas_por_ledger`), el motivo se retira aunque no
    exista relación destino CONFIRMADA -- un humano ya revisó este
    documento y no queda ninguna pregunta pendiente que responder.

    `guias_objetivo` (opcional): restringe la pasada a esas guías -- el
    registro conjunto obra+destino sólo revalida los documentos que esa
    decisión afecta. `None` (default) recorre todo el dataset, como siempre."""
    ruta = Path(ruta_dataset)
    carpeta = Path(carpeta_catalogos)
    objetivo = {str(g).strip() for g in guias_objetivo} if guias_objetivo is not None else None
    catalogo_obras = CatalogoObrasDestinos(
        ruta=carpeta / "obras_destinos.json",
        ruta_clientes=carpeta / "clientes.json",
        ruta_destinos=carpeta / "destinos_maestros.json",
    )
    motivo_objetivo = MotivoRevisionDocumento.OBRA_DESTINO_SIN_CORROBORAR.value
    guias_resueltas_ledger = (
        resolver_obras_resueltas_por_ledger(Path(ruta_ledger)) if ruta_ledger is not None else set()
    )

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            if objetivo is not None and str(fila.get("numero_guia", "")).strip() not in objetivo:
                continue
            motivos = [m for m in fila.get("motivos_revision_documento", "").split(SEPARADOR_MOTIVOS) if m]
            if motivo_objetivo not in motivos:
                continue
            obra_documental = str(fila.get("obra_destino", "")).strip()
            if obra_documental in _AUSENTES:
                continue
            numero_guia = str(fila.get("numero_guia", ""))
            cliente_documental = str(fila.get("cliente", "")).strip()
            mismo_hecho_que_cliente = (
                cliente_documental not in _AUSENTES
                and normalizar_nombre_obra(obra_documental) == normalizar_nombre_obra(cliente_documental)
            )
            # Bloque ENTREGA A SEDE DEL PROPIO CLIENTE -- "no aplicar si
            # existe una obra distinta real": si el catálogo tiene una obra
            # ACTIVA con ese mismo nombre normalizado que pertenece a OTRO
            # cliente (cliente_id que no resuelve al cliente documental de
            # esta fila), no es "el mismo hecho dos veces" -- hay una
            # entidad obra real homónima y la corroboración sigue teniendo
            # sentido. Se abstiene (deja el motivo).
            if mismo_hecho_que_cliente:
                try:
                    _clave_obra_fila = normalizar_nombre_obra(obra_documental)
                    _cliente_fila = next(
                        (c for c in CatalogoClientes(carpeta / "clientes.json").listar()
                         if c.nombre_normalizado == normalizar_nombre_cliente(cliente_documental)),
                        None,
                    )
                    _cliente_id_fila = _cliente_fila.cliente_id if _cliente_fila is not None else ""
                    _obra_homonima_de_otro_cliente = any(
                        normalizar_nombre_obra(o.nombre_canonico) == _clave_obra_fila
                        and o.estado_vigencia == "ACTIVO"
                        and str(o.cliente_id) not in ("", _cliente_id_fila)
                        for o in catalogo_obras.listar_obras()
                    )
                    if _obra_homonima_de_otro_cliente:
                        mismo_hecho_que_cliente = False
                except (OSError, ValueError):
                    pass
            ya_revisado_por_humano = numero_guia in guias_resueltas_ledger
            if not mismo_hecho_que_cliente and not ya_revisado_por_humano:
                try:
                    resuelto = catalogo_obras.resolver_obra_destino_confirmada_global(
                        nombre_obra=obra_documental
                    )
                except (OSError, ValueError):
                    continue
                if resuelto is not None:
                    # Bloque HOMOLOGACIÓN OBRA -> OPERACIÓN -- mismo
                    # criterio que ya aplica el sub-camino "resuelto_por_
                    # variacion" más abajo (única rama que, antes de este
                    # fix, sí reescribía `obra_destino`): una resolución
                    # global ÚNICA y CONFIRMADA (ver guardas de
                    # `resolver_obra_destino_confirmada_global`, nunca
                    # ambigua) es evidencia tan fuerte como una variación
                    # ortográfica menor -- el texto documental de ESTA fila
                    # se corrige al nombre canónico, nunca se deja el
                    # crudo conviviendo con un motivo ya retirado.
                    nombre_canonico_resuelto = resuelto.obra.nombre_canonico
                    if nombre_canonico_resuelto and nombre_canonico_resuelto != obra_documental:
                        fila["obra_destino"] = nombre_canonico_resuelto
                if resuelto is None:
                    # Bloque VALIDACIÓN E2E FOCAL 472593 -- misma causa raíz
                    # ya corregida en `procesamiento_masivo._corroborar_
                    # obra_destino_confirmada` (Bloque DESTINOS INTERNOS
                    # V1): una obra puede acumular más de una relación
                    # CONFIRMADA hacia el mismo lugar real (evidencia
                    # REDUNDANTE, nunca una contradicción -- caso real
                    # AUSIN SAN BERNARDO/472593, dos confirmaciones humanas
                    # independientes contra dos `Destino` de texto
                    # ligeramente distinto). El resolver estricto de arriba
                    # se abstiene ante esa redundancia; antes de este
                    # bloque, esta vía de revalidación SIN OCR se quedaba
                    # ahí -- sin el mismo fallback que ya prueba, primero,
                    # `_corroborar_obra_destino_confirmada`. Mismo mecanismo
                    # aquí: `listar_destinos_confirmados_para_obra` (sin
                    # exigir unicidad) + coincidencia LITERAL (normalizada,
                    # nunca fuzzy) de la dirección YA documental de esta
                    # misma fila contra cualquiera de los destinos
                    # confirmados -- nunca "el primero" ni "el más nuevo".
                    direccion_documental = str(
                        fila.get("despachar_a_crudo") or fila.get("direccion_entrega") or ""
                    ).strip()
                    resuelto_por_direccion = False
                    if direccion_documental and direccion_documental not in _AUSENTES:
                        texto_documental = normalizar_nombre_destino(direccion_documental)
                        try:
                            candidatos_confirmados = catalogo_obras.listar_destinos_confirmados_para_obra(
                                nombre_obra=obra_documental
                            )
                        except (OSError, ValueError):
                            candidatos_confirmados = []
                        for destino in candidatos_confirmados:
                            calle = normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion))
                            if calle and direccion_confirmada_coincide(calle, texto_documental):
                                resuelto_por_direccion = True
                                break
                    # Bloque R2.5 -- caso real 464265 ("SODIMAC SA COROBEL"
                    # vs la obra ya CONFIRMADA "SODIMAC SA CORONEL" del
                    # mismo cliente, `CONFLICTO_OBRA_DESTINO` a nivel de
                    # viaje con su hermana 464264): mismo mecanismo ya
                    # probado en `revalidar_obra_desconocida_por_variacion_
                    # ortografica_sin_ocr` (distancia de edición == 1 en un
                    # único token, nunca dos o más candidatos plausibles),
                    # aplicado aquí a OBRA_DESTINO_SIN_CORROBORAR: si NI la
                    # coincidencia global ni la dirección ya resolvieron,
                    # pero exactamente UNA obra CONFIRMADA del MISMO cliente
                    # coincide salvo una variación ortográfica menor, se
                    # corrige el texto persistido al nombre canónico (nunca
                    # dos entidades reales conviviendo como si fueran
                    # distintas por un error de OCR) y se registra el texto
                    # documental como alias -- la MISMA guía u otra con
                    # idéntico texto resuelve por coincidencia EXACTA la
                    # próxima vez.
                    resuelto_por_variacion = False
                    if not resuelto_por_direccion and cliente_documental not in _AUSENTES:
                        from atlas_core.catalogo_obras_destinos import (
                            EstadoObra, Evidencia, ResultadoEvidencia, TipoEvidencia,
                        )
                        from atlas_core.motor_evidencia_obras import resolver_obra_por_variacion_ortografica_menor

                        try:
                            cliente_resuelto = next(
                                (
                                    c for c in CatalogoClientes(carpeta / "clientes.json").listar()
                                    if c.nombre_normalizado == normalizar_nombre_cliente(cliente_documental)
                                ),
                                None,
                            )
                        except (OSError, ValueError):
                            cliente_resuelto = None
                        if cliente_resuelto is not None:
                            try:
                                obras_confirmadas_cliente = tuple(
                                    o for o in catalogo_obras.listar_obras()
                                    if o.cliente_id == cliente_resuelto.cliente_id
                                    and o.estado == EstadoObra.CONFIRMADA.value and o.estado_vigencia == "ACTIVO"
                                )
                            except (OSError, ValueError):
                                obras_confirmadas_cliente = ()
                            obra_variacion = resolver_obra_por_variacion_ortografica_menor(
                                nombre_documental=obra_documental,
                                obras_confirmadas_mismo_cliente=obras_confirmadas_cliente,
                            )
                            if obra_variacion is not None:
                                evidencia_variacion = Evidencia(
                                    tipo=TipoEvidencia.GUIA.value,
                                    identificador_fuente=numero_guia or str(fila.get("archivo", "")),
                                    referencia_hash=numero_guia,
                                    campos_observados={
                                        "obra_documental": obra_documental,
                                        "obra_canonica": obra_variacion.nombre_canonico,
                                        "numero_guia": numero_guia,
                                    },
                                    fecha=datetime.now(timezone.utc).isoformat(),
                                    actor_proceso="RESOLUCION_AUTOMATICA_VARIACION_ORTOGRAFICA_MENOR",
                                    resultado=ResultadoEvidencia.SOPORTA.value,
                                )
                                try:
                                    catalogo_obras.actualizar_identidad_obra(
                                        obra_variacion.obra_id, nombre_canonico=obra_variacion.nombre_canonico,
                                        aliases_documentales=(obra_documental,), evidencia=evidencia_variacion,
                                    )
                                except (OSError, ValueError):
                                    pass
                                else:
                                    fila["obra_destino"] = obra_variacion.nombre_canonico
                                    resuelto_por_variacion = True
                    if not resuelto_por_direccion and not resuelto_por_variacion:
                        continue
            motivos = [m for m in motivos if m != motivo_objetivo]
            fila["motivos_revision_documento"] = SEPARADOR_MOTIVOS.join(motivos)
            fila["indicador_revision"] = (
                "REVISAR" if any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos) else "OK"
            )
            # Bloque VALIDACIÓN E2E FOCAL 472593 -- caso real: al retirar el
            # último motivo bloqueante, `estado_documental` (columna
            # separada, NUNCA tocada antes por esta función) quedaba
            # congelada en su valor original ("REQUIERE_REVISION") aunque
            # `indicador_revision` ya pasara a "OK" -- una incoherencia
            # visible (Desktop/reportes). Se recalcula con la MISMA fórmula
            # que ya usa `procesamiento_masivo.py` en los 3 lugares donde se
            # fija esta columna (nunca "forzar OK": se deriva de
            # `indicador_revision`, igual que siempre) -- nunca se inventa
            # un criterio nuevo.
            fila["estado_documental"] = (
                "REQUIERE_REVISION" if fila["indicador_revision"] == "REVISAR" else "OK"
            )
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def revalidar_obra_destino_por_decision_aplicada_sin_ocr(
    *, ruta_dataset: str | Path, ruta_ledger: str | Path, carpeta_catalogos: str | Path,
    numeros_transporte: Collection[str] | None = None,
) -> dict[str, object]:
    """Bloque HOMOLOGACIÓN OBRA -> OPERACIÓN -- catch-up genérico, nunca
    hardcodeado a ningún transporte/guía, para decisiones OBRA_DESCONOCIDA/
    REGISTRAR ya aplicadas ANTES de que `aplicar_decision_obra` escribiera
    de inmediato el nombre canónico en la fila del documento (ver ese
    bloque). El ledger ya demuestra, para cada `numero_guia` exacto, que
    un humano confirmó un nombre canónico distinto del texto documental --
    pero la fila puede haber quedado con el texto documental para siempre
    porque, en su momento, nada la reescribía.

    A diferencia de `revalidar_obra_destino_sin_ocr`, NO exige que la fila
    tenga ningún motivo bloqueante presente -- la evidencia aquí es el
    ledger mismo (una decisión humana ya terminal), no el estado de
    revisión de la fila (caso real: la fila puede llevar tiempo mostrando
    `indicador_revision=OK` con el motivo ya retirado por otra vía,
    mientras el texto seguía siendo el documental).

    Sólo escribe cuando la fila sigue mostrando EXACTAMENTE el mismo texto
    documental que originó esa decisión (nunca pisa un cambio real
    posterior de otra fuente, ni una fila que nunca tuvo esa obra) y el
    nombre canónico vigente de esa obra en el catálogo difiere -- mismo
    criterio de seguridad que el write-back inmediato de
    `aplicar_decision_obra`. No ejecuta OCR ni toca ningún otro campo.

    `numeros_transporte` (opcional, mismo criterio de alcance que
    `atlas_core.reprocesamiento_reparador.revalidar_documentos_por_
    transporte`): acota el catch-up a sólo esos transportes -- para una
    reconciliación general (sin acotar) se omite, que es el uso normal
    dentro de la batería de `revalidar_y_regenerar_reporte`."""
    ruta = Path(ruta_dataset)
    try:
        ledger = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"filas_totales": 0, "guias_actualizadas": []}

    # Última aplicación terminal de OBRA_DESCONOCIDA/REGISTRAR por guía --
    # nunca la primera si hubiera más de una para la misma guía (no
    # debería ocurrir, pero se prefiere la más reciente si ocurriera).
    canonicos_por_guia: dict[str, tuple[str, str]] = {}
    for aplicacion in ledger.get("aplicaciones", []):
        if aplicacion.get("tipo") != "OBRA_DESCONOCIDA" or aplicacion.get("accion") != "REGISTRAR":
            continue
        obra_id = str(aplicacion.get("obra_id") or "")
        numero_guia = str((aplicacion.get("documento") or {}).get("numero_guia") or "")
        valor_documental = str(aplicacion.get("valor_documental") or "").strip()
        if not obra_id or not numero_guia or not valor_documental:
            continue
        canonicos_por_guia[numero_guia] = (valor_documental, obra_id)

    if not canonicos_por_guia:
        return {"filas_totales": 0, "guias_actualizadas": []}

    try:
        catalogo_obras = CatalogoObrasDestinos(
            ruta=Path(carpeta_catalogos) / "obras_destinos.json",
            ruta_clientes=Path(carpeta_catalogos) / "clientes.json",
            ruta_destinos=Path(carpeta_catalogos) / "destinos_maestros.json",
        )
        obras_por_id = {obra.obra_id: obra for obra in catalogo_obras.listar_obras()}
    except (OSError, ValueError):
        return {"filas_totales": 0, "guias_actualizadas": []}

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            if numeros_transporte is not None and str(fila.get("numero_transporte", "")) not in numeros_transporte:
                continue
            numero_guia = str(fila.get("numero_guia", ""))
            datos_ledger = canonicos_por_guia.get(numero_guia)
            if datos_ledger is None:
                continue
            valor_documental, obra_id = datos_ledger
            if str(fila.get("obra_destino", "")).strip() != valor_documental:
                continue  # ya cambió por otra vía -- nunca se pisa.
            obra = obras_por_id.get(obra_id)
            if obra is None:
                continue
            nombre_canonico = str(obra.nombre_canonico or "").strip()
            if not nombre_canonico or nombre_canonico == valor_documental:
                continue
            fila["obra_destino"] = nombre_canonico
            guias_actualizadas.append(numero_guia)
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def _fechas_difieren_solo_en_anio_un_digito(fecha_a: str, fecha_b: str) -> bool:
    """True si dos fechas ``DD-MM-YYYY`` comparten EXACTAMENTE el mismo
    día y mes, y su año difiere en un único dígito -- el único patrón de
    error de OCR que este bloque considera lo bastante plausible como
    para corregir automáticamente: dos documentos del MISMO transporte
    (mismo despacho real) comparten con certeza el mismo día/mes; el año
    es el único campo donde un solo dígito mal leído (p. ej. "4" léido
    como "6") es una explicación creíble sin inventar nada. Una
    diferencia en día o mes queda deliberadamente fuera -- ahí la
    ambigüedad es real (dos fechas genuinamente distintas), no un patrón
    de error conocido, y debe resolverla un humano."""
    if len(fecha_a) != 10 or len(fecha_b) != 10 or fecha_a == fecha_b:
        return False
    if fecha_a[:6] != fecha_b[:6]:
        return False
    anio_a, anio_b = fecha_a[6:], fecha_b[6:]
    return sum(1 for x, y in zip(anio_a, anio_b) if x != y) == 1


def revalidar_fecha_documental_por_transporte_compartido_sin_ocr(
    *, ruta_dataset: str | Path,
) -> dict[str, object]:
    """Bloque R2.5 -- REQUIERE_REVISION ACCIONABLE: caso real 464264/
    464265, mismo `numero_transporte` (0000351135, mismo camión/despacho
    real) con `fecha` "05-08-2026" vs "05-08-2024" -- `CONFLICTO_FECHA` a
    nivel de viaje (`gestor_viajes.MotivoRevision.CONFLICTO_FECHA`) sin
    ninguna decisión pendiente ni dependencia técnica detrás: una
    revisión huérfana. Nunca vuelve a leer el documento -- investiga
    ÚNICAMENTE evidencia ya persistida, en dos niveles:

    - Mayoría dentro del MISMO transporte (3+ documentos, uno discrepa de
      los demás en el año): se corrige el discrepante al año mayoritario.
    - Empate dentro del transporte (típicamente 2 documentos, 1 v/s 1):
      se desempata por el año DOMINANTE del RESTO del lote (todo el
      dataset, excluyendo este propio transporte) -- sólo si exactamente
      uno de los dos años en conflicto aparece también fuera de este
      transporte y el otro no aparece en ningún otro documento del lote.

    Restringido, en ambos niveles, a pares de fecha que sólo difieren en
    el AÑO por un único dígito (`_fechas_difieren_solo_en_anio_un_
    digito`) -- nunca corrige una diferencia de día/mes, ni un año que
    difiera en más de un dígito. Ante cualquier ambigüedad (3+ variantes
    simultáneas dentro del transporte, empate sin desempate claro del
    lote, o una diferencia que no calza el patrón), la fila se conserva
    intacta -- el conflicto sigue vigente para una decisión humana
    explícita (ver `decisiones_pendientes.detectar_decision_conflicto_
    fecha_documental`)."""
    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        grupos: dict[str, list[dict[str, str]]] = {}
        for fila in filas:
            transporte = _transporte_identificable(fila)
            if transporte:
                grupos.setdefault(transporte, []).append(fila)

        conteo_anios_lote: dict[str, int] = {}
        for fila in filas:
            fecha = str(fila.get("fecha", "")).strip()
            if _parsear_fecha_dd_mm_yyyy(fecha) is not None:
                anio = fecha[-4:]
                conteo_anios_lote[anio] = conteo_anios_lote.get(anio, 0) + 1

        guias_actualizadas: list[str] = []
        for filas_grupo in grupos.values():
            if len(filas_grupo) < 2:
                continue
            con_fecha = [
                (fila, str(fila.get("fecha", "")).strip()) for fila in filas_grupo
                if _parsear_fecha_dd_mm_yyyy(str(fila.get("fecha", "")).strip()) is not None
            ]
            distintas = sorted({fecha for _, fecha in con_fecha})
            if len(distintas) != 2:
                # Restringido a EXACTAMENTE 2 valores en conflicto dentro
                # del transporte -- 3+ variantes reales simultáneas no es
                # "un documento mal leído", es una duda más profunda que
                # merece revisión humana directa, nunca una corrección
                # automática.
                continue
            fecha_a, fecha_b = distintas
            if not _fechas_difieren_solo_en_anio_un_digito(fecha_a, fecha_b):
                continue
            conteo_grupo = {fecha_a: 0, fecha_b: 0}
            for _, fecha in con_fecha:
                conteo_grupo[fecha] += 1
            corroborada: str | None = None
            if conteo_grupo[fecha_a] != conteo_grupo[fecha_b]:
                corroborada = fecha_a if conteo_grupo[fecha_a] > conteo_grupo[fecha_b] else fecha_b
            else:
                anio_a, anio_b = fecha_a[-4:], fecha_b[-4:]
                resto_a = conteo_anios_lote.get(anio_a, 0) - conteo_grupo[fecha_a]
                resto_b = conteo_anios_lote.get(anio_b, 0) - conteo_grupo[fecha_b]
                if resto_a > 0 and resto_b == 0:
                    corroborada = fecha_a
                elif resto_b > 0 and resto_a == 0:
                    corroborada = fecha_b
            if corroborada is None:
                continue
            for fila, fecha in con_fecha:
                if fecha != corroborada:
                    fila["fecha"] = corroborada
                    guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def _fecha_desde_timestamp_gps(texto: object) -> date | None:
    """Extrae sólo la FECHA (AAAA-MM-DD) de un timestamp de telemetría YA
    persistido (`hora_entrada_gps`/`hora_salida_gps`, formato "AAAA-MM-DD
    HH:MM:SS") -- nunca reinterpreta la hora, sólo el día real que el GPS
    confirmó, para compararlo contra la fecha documental (DD-MM-AAAA)."""
    coincidencia = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(texto or "").strip())
    if not coincidencia:
        return None
    anio, mes, dia = (int(x) for x in coincidencia.groups())
    try:
        return date(anio, mes, dia)
    except ValueError:
        return None


def revalidar_fecha_por_telemetria_de_transporte_compartido_sin_ocr(
    *, ruta_dataset: str | Path,
) -> dict[str, object]:
    """Bloque FECHA POR TELEMETRÍA -- caso real 0000354651 (472276/472277,
    PRODALAM SA/CRISTOPHER RETAMAL): dos documentos del MISMO transporte
    con `fecha` documental distinta en el DÍA ("21-08-2026" vs
    "23-08-2026") -- fuera del alcance de `revalidar_fecha_documental_
    por_transporte_compartido_sin_ocr` (hermana de esta función, que sólo
    corrige un dígito del AÑO, nunca del día/mes: una diferencia de día
    puede ser, en principio, una fecha real distinta, así que esa función
    exige el patrón MÁS estrecho posible -- mayoría/desempate por
    conteo). Aquí la evidencia es de otra clase, más fuerte que contar
    OCR: telemetría GPS propia, ya persistida, del propio vehículo.

    Sólo corrige cuando, dentro del MISMO `numero_transporte`:
    - hay EXACTAMENTE 2 fechas documentales distintas;
    - TODO el grupo comparte el mismo `patente_tracto` normalizado
      (coherencia fuerte de vehículo -- "mismo transporte" solo no
      basta para asumir "mismo camión, mismo día real");
    - UNA de las dos fechas está respaldada por al menos un documento con
      GPS PROPIO confirmado (`origen_gps == ORIGEN_GPS_CONFIRMADO`) cuyo
      propio `hora_entrada_gps`/`hora_salida_gps` cae en esa MISMA fecha
      (autoconsistente: el documento no se contradice a sí mismo);
    - la OTRA fecha no tiene, en NINGÚN documento del grupo, esa misma
      clase de respaldo propio.

    Se abstiene (conserva ambas fechas intactas) ante cualquier otro
    escenario -- en particular:
    - 3 o más fechas distintas en el transporte (duda más profunda,
      nunca "la mayoría");
    - patentes distintas dentro del grupo (sin coherencia de vehículo,
      "mismo transporte" no es evidencia suficiente);
    - AMBAS fechas respaldadas por GPS propio (contradicción real entre
      dos evidencias fuertes -- un empate genuino, nunca "la primera");
    - NINGUNA fecha respaldada por GPS propio (nada que copiar sin
      inventar).

    Nunca toca `motivo_ruta`/`estado_ruta`/derivados de ruta -- sólo el
    campo `fecha`, para que `CONFLICTO_FECHA`
    (`gestor_viajes.MotivoRevision`) deje de ver una discrepancia que la
    propia telemetría ya resolvió. Sin OCR, sin red -- sólo columnas ya
    persistidas."""
    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(ruta)
        except (OSError, ValueError):
            return {"filas_totales": 0, "guias_actualizadas": []}
        grupos: dict[str, list[dict[str, str]]] = {}
        for fila in filas:
            transporte = _transporte_identificable(fila)
            if transporte:
                grupos.setdefault(transporte, []).append(fila)

        def _gps_propio_confirmado(fila: Mapping[str, str]) -> bool:
            if str(fila.get("origen_gps", "")).strip() != ORIGEN_GPS_CONFIRMADO:
                return False
            fecha_doc = _parsear_fecha_dd_mm_yyyy(str(fila.get("fecha", "")).strip())
            if fecha_doc is None:
                return False
            return any(
                _fecha_desde_timestamp_gps(fila.get(campo)) == fecha_doc
                for campo in ("hora_entrada_gps", "hora_salida_gps")
            )

        guias_actualizadas: list[str] = []
        for filas_grupo in grupos.values():
            if len(filas_grupo) < 2:
                continue
            con_fecha = [
                (fila, str(fila.get("fecha", "")).strip()) for fila in filas_grupo
                if _parsear_fecha_dd_mm_yyyy(str(fila.get("fecha", "")).strip()) is not None
            ]
            distintas = sorted({fecha for _, fecha in con_fecha})
            if len(distintas) != 2:
                continue

            patentes_validas = {
                str(fila.get("patente_tracto", "")).strip().upper() for fila, _ in con_fecha
                if _patente_valida(str(fila.get("patente_tracto", "")).strip().upper())
            }
            if len(patentes_validas) != 1:
                continue

            respaldo_por_fecha: dict[str, bool] = {fecha: False for fecha in distintas}
            for fila, fecha in con_fecha:
                if _gps_propio_confirmado(fila):
                    respaldo_por_fecha[fecha] = True
            fechas_respaldadas = [fecha for fecha, respaldada in respaldo_por_fecha.items() if respaldada]
            if len(fechas_respaldadas) != 1:
                # 0 (nada que copiar) o 2 (contradicción real entre dos
                # evidencias propias fuertes) -- ambos casos se abstienen.
                continue
            fecha_corroborada = fechas_respaldadas[0]

            for fila, fecha in con_fecha:
                if fecha != fecha_corroborada:
                    fila["fecha"] = fecha_corroborada
                    guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def regenerar_decisiones_obra_faltantes_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
    decisiones_pendientes: list[dict[str, object]], ruta_ledger: str | Path | None = None,
) -> list[dict[str, object]]:
    """Bloque 472339/CASA HELSINSKI -- red de seguridad GENERAL contra la
    "revisión huérfana": un motivo ``OBRA_DESTINO_SIN_CORROBORAR`` vigente
    en una fila SIEMPRE debe tener una decisión pendiente correspondiente
    (``OBRA_DESCONOCIDA`` o ``DESTINO_SIN_CONFIRMAR``) para ESA guía
    exacta -- si por cualquier razón (p.ej. la decisión original nunca se
    persistió, o se perdió en una republicación anterior) no la tiene, se
    regenera aquí usando ÚNICAMENTE datos ya extraídos y persistidos en el
    dataset (`cliente`/`obra_destino`/`despachar_a_crudo` de esa misma
    fila, vía `_decisiones_obra_para_cliente` -- el mismo motor que ya usa
    `detectar_decisiones_documento`) -- nunca OCR, nunca vuelve a leer el
    documento ni llama a B1. Caso real: guía 472339 mostraba el motivo
    vigente pero ninguna tarjeta -- Javier no podía confirmarla aunque
    quisiera.

    Nunca duplica: se abstiene si esa guía ya tiene una decisión pendiente
    de obra/destino, o si el ledger ya tiene una aplicación TERMINAL para
    ella (`resolver_obras_resueltas_por_ledger` -- un humano ya decidió,
    nada que regenerar). Se abstiene fila por fila ante cualquier duda
    (cliente ausente/no confirmado, obra ausente, error de catálogo)."""
    from atlas_core.decisiones_pendientes import _decisiones_obra_para_cliente

    ruta = Path(ruta_dataset)
    carpeta = Path(carpeta_catalogos)
    try:
        filas = _leer_filas(ruta)
    except (OSError, ValueError):
        return list(decisiones_pendientes)

    motivo_objetivo = MotivoRevisionDocumento.OBRA_DESTINO_SIN_CORROBORAR.value
    guias_con_decision_obra = {
        str((d.get("documento") or {}).get("numero_guia", ""))
        for d in decisiones_pendientes
        if d.get("tipo") in ("OBRA_DESCONOCIDA", "DESTINO_SIN_CONFIRMAR")
    }
    guias_resueltas_ledger = (
        resolver_obras_resueltas_por_ledger(Path(ruta_ledger)) if ruta_ledger is not None else set()
    )
    try:
        todos_los_clientes = CatalogoClientes(carpeta / "clientes.json").listar()
    except (OSError, ValueError):
        todos_los_clientes = []
    clientes_confirmados = {
        normalizar_nombre_cliente(c.razon_social): c
        for c in todos_los_clientes
        if c.estado_calidad == "CONFIRMADO" and c.estado_vigencia == "ACTIVO"
    }
    guias_con_decision_cliente = {
        str((d.get("documento") or {}).get("numero_guia", ""))
        for d in decisiones_pendientes
        if str(d.get("tipo", "")).startswith("CLIENTE_") or d.get("tipo") == "ALIAS_CANDIDATO"
    }
    guias_cliente_en_ledger: set[str] = set()
    if ruta_ledger is not None:
        try:
            ledger = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            ledger = {}
        guias_cliente_en_ledger = {
            str((a.get("documento") or {}).get("numero_guia", ""))
            for a in ledger.get("aplicaciones", [])
            if str(a.get("tipo", "")).startswith("CLIENTE_") or a.get("tipo") == "ALIAS_CANDIDATO"
        }

    regeneradas: list[dict[str, object]] = []
    for fila in filas:
        motivos = {m for m in fila.get("motivos_revision_documento", "").split(SEPARADOR_MOTIVOS) if m}
        if motivo_objetivo not in motivos:
            continue
        numero_guia = str(fila.get("numero_guia", ""))
        if not numero_guia or numero_guia in guias_con_decision_obra or numero_guia in guias_resueltas_ledger:
            continue
        obra_documental = str(fila.get("obra_destino", "")).strip()
        cliente_documental = str(fila.get("cliente", "")).strip()
        if obra_documental in _AUSENTES or cliente_documental in _AUSENTES:
            continue
        cliente = clientes_confirmados.get(normalizar_nombre_cliente(cliente_documental))
        comunes = {
            "archivo": str(fila.get("archivo", "")), "numero_guia": numero_guia,
            "numero_transporte": str(fila.get("numero_transporte", "")),
        }
        if cliente is None:
            # Caso real 475413 (FERRETERIA COVADONGA LTDA, RUT
            # 94.707.000-2): el cliente sólo existe en el catálogo LEGADO
            # (`empresas.json`), nunca en `clientes.json` -- sin identidad
            # canónica la pregunta de obra/destino no se puede formular y
            # el motivo quedaba sin ninguna tarjeta. La primera pregunta
            # real es registrar el cliente; al registrarlo, esta misma red
            # de seguridad encadena la de obra/destino en la pasada
            # siguiente. Nunca si el cliente ya existe en `clientes.json`
            # en cualquier estado, ni si un humano ya decidió el cliente de
            # esta guía, ni si ya hay una tarjeta de cliente pendiente.
            if numero_guia not in guias_con_decision_cliente and numero_guia not in guias_cliente_en_ledger:
                decision_cliente = _decision_cliente_solo_en_catalogo_legado(
                    fila=fila, carpeta=carpeta, todos_los_clientes=todos_los_clientes, comunes=comunes,
                )
                if decision_cliente is not None:
                    regeneradas.append(decision_cliente)
            continue
        regeneradas.extend(_decisiones_obra_para_cliente(
            carpeta=carpeta, cliente_id=cliente.cliente_id, cliente_razon_social=cliente.razon_social,
            cliente_aliases=cliente.aliases, obra_texto=obra_documental,
            despachar_a_documental=str(fila.get("despachar_a_crudo", "")).strip(),
            comunes=comunes,
        ))
    return list(decisiones_pendientes) + regeneradas


def regenerar_decisiones_vehiculo_faltantes_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
    decisiones_pendientes: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Red de seguridad hermana de `regenerar_decisiones_obra_faltantes_
    sin_ocr`, para `PATENTE_SIN_HOMOLOGAR`: un motivo vigente sin ninguna
    tarjeta `VEHICULO_DESCONOCIDO` pendiente para ese documento se vuelve a
    preguntar con el MISMO detector canónico (`detectar_decisiones_
    documento`, sólo patentes/chofer ya persistidos -- nunca OCR). Caso
    real 474708 (rampla JE6159): la tarjeta original nunca llegó a la
    bandeja y el viaje quedó bloqueado sin pregunta. Nunca duplica (se
    abstiene si el documento ya tiene una tarjeta de vehículo) y nunca
    resucita una respuesta humana (`generar_artefacto` filtra el ledger
    por `decision_id`)."""
    from atlas_core.decisiones_pendientes import detectar_decisiones_documento

    try:
        filas = _leer_filas(Path(ruta_dataset))
    except (OSError, ValueError):
        return list(decisiones_pendientes)
    motivo_objetivo = MotivoRevisionDocumento.PATENTE_SIN_HOMOLOGAR.value
    archivos_con_decision_vehiculo = {
        str((d.get("documento") or {}).get("archivo", ""))
        for d in decisiones_pendientes if d.get("tipo") == "VEHICULO_DESCONOCIDO"
    }
    regeneradas: list[dict[str, object]] = []
    for fila in filas:
        motivos = {m for m in fila.get("motivos_revision_documento", "").split(SEPARADOR_MOTIVOS) if m}
        archivo = str(fila.get("archivo", ""))
        if motivo_objetivo not in motivos or not archivo or archivo in archivos_con_decision_vehiculo:
            continue
        datos = {
            "número de guía": fila.get("numero_guia", ""),
            "número de transporte": fila.get("numero_transporte", ""),
            "chofer": fila.get("chofer", ""), "RUT del chofer": fila.get("rut_chofer", ""),
            "patente del tracto": fila.get("patente_tracto", ""),
            "patente del carro": fila.get("patente_rampla", ""),
        }
        try:
            decisiones = detectar_decisiones_documento(
                archivo=archivo, datos=datos, carpeta_catalogos=carpeta_catalogos,
            )
        except (OSError, ValueError):
            continue
        regeneradas.extend(d for d in decisiones if d.get("tipo") == "VEHICULO_DESCONOCIDO")
    return list(decisiones_pendientes) + regeneradas


def _decision_cliente_solo_en_catalogo_legado(
    *, fila: Mapping[str, str], carpeta: Path, todos_los_clientes: list,
    comunes: Mapping[str, str],
) -> dict[str, object] | None:
    """`CLIENTE_DESCONOCIDO` para un cliente con RUT válido que no existe en
    `clientes.json` (en ningún estado). Si aparece en el catálogo legado
    `empresas.json`, se adjunta como evidencia -- nunca se registra solo:
    lo decide Javier con la misma tarjeta Registrar/No registrar."""
    from atlas_core.catalogo_clientes import normalizar_rut_cliente
    from atlas_core.catalogos import buscar_empresa_por_rut, cargar_catalogo_json
    from atlas_core.decisiones_pendientes import ACCIONES_ENTIDAD_DESCONOCIDA, crear_decision

    cliente_documental = str(fila.get("cliente", "")).strip()
    rut = str(fila.get("rut_cliente", "")).strip()
    if rut in _AUSENTES or validar_rut_chileno(rut).estado != EstadoValidacion.VALIDO:
        return None
    try:
        rut_normalizado = normalizar_rut_cliente(rut)
    except ValueError:
        return None
    nombre_normalizado = normalizar_nombre_cliente(cliente_documental)
    for existente in todos_los_clientes:
        if existente.nombre_normalizado == nombre_normalizado:
            return None
        try:
            if existente.rut and normalizar_rut_cliente(existente.rut) == rut_normalizado:
                return None
        except ValueError:
            continue
    evidencias: list[dict[str, object]] = [{"tipo": "RUT_VALIDO", "campo": "rut_cliente", "valor": rut}]
    try:
        empresa = buscar_empresa_por_rut(cargar_catalogo_json(carpeta / "empresas.json"), rut)
    except (OSError, ValueError):
        empresa = None
    if empresa:
        evidencias.append({
            "tipo": "EMPRESA_CATALOGO_LEGADO", "valor": str(empresa.get("nombre", "")),
            "codigo_cliente": str(empresa.get("codigo_cliente", "")),
        })
    return crear_decision(
        tipo="CLIENTE_DESCONOCIDO", entidad="CLIENTE", campo="cliente",
        valor_documental=cliente_documental, valor_normalizado=nombre_normalizado,
        identidad_resuelta=None, candidatos=(),
        motivos=("CLIENTE_SIN_IDENTIDAD_CANONICA_BLOQUEA_OBRA",),
        evidencias=evidencias, acciones_permitidas=ACCIONES_ENTIDAD_DESCONOCIDA,
        **comunes,
    )


def revalidar_cliente_sin_corroborar_sin_ocr(
    *, ruta_dataset: str | Path, ruta_ledger: str | Path,
) -> dict[str, object]:
    """R4.8: relee cada fila del dataset y reevalúa ÚNICAMENTE el motivo
    ``CLIENTE_SIN_CORROBORAR`` contra el ledger (`resolver_clientes_confirmados_por_ledger`)
    -- sin OCR, sin volver a extraer nada, sin tocar catálogos. Este motivo
    (documento sin RUT de cliente corroborable) nunca lo puede resolver un
    recálculo automático por sí solo -- la única forma de que deje de ser
    válido es que un humano confirme explícitamente la identidad candidata
    (`CLIENTE_CANDIDATO`/`CONFIRMAR`, ver `aplicar_decision_obra`). Retira
    el motivo de una fila sólo cuando el ledger tiene una confirmación para
    ESE `numero_guia` exacto (nunca por coincidencia de texto con otra
    fila) y el `cliente` ya persistido en esa fila coincide (comparación
    exacta normalizada, sin fuzzy -- la confirmación humana ya hizo el
    trabajo difuso una sola vez) con el nombre canónico confirmado. Se
    abstiene fila por fila ante cualquier duda."""
    ruta = Path(ruta_dataset)
    motivo_objetivo = MotivoRevisionDocumento.CLIENTE_SIN_CORROBORAR.value
    confirmados_por_guia = resolver_clientes_confirmados_por_ledger(Path(ruta_ledger))

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            motivos = [m for m in fila.get("motivos_revision_documento", "").split(SEPARADOR_MOTIVOS) if m]
            if motivo_objetivo not in motivos:
                continue
            numero_guia = str(fila.get("numero_guia", ""))
            valor_canonico_confirmado = confirmados_por_guia.get(numero_guia)
            if valor_canonico_confirmado is None:
                continue
            cliente_documental = str(fila.get("cliente", "")).strip()
            if cliente_documental in _AUSENTES:
                continue
            if normalizar_nombre_cliente(cliente_documental) != normalizar_nombre_cliente(valor_canonico_confirmado):
                continue
            motivos = [m for m in motivos if m != motivo_objetivo]
            fila["motivos_revision_documento"] = SEPARADOR_MOTIVOS.join(motivos)
            fila["indicador_revision"] = (
                "REVISAR" if any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos) else "OK"
            )
            guias_actualizadas.append(numero_guia)
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def revalidar_cliente_ausente_por_obra_coincidente_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
) -> dict[str, object]:
    """Bloque R13 -- caso real 472238/472239 (TORRES OCARANZA LTDA): el
    campo `cliente` quedó genuinamente vacío en la extracción original
    (`CLIENTE_AUSENTE`, nada que corroborar), pero `obra_destino` de ESA
    MISMA fila -- resuelto por catálogo (`CATALOGO_OBRA_DESTINO`) -- ya
    normaliza EXACTO (sin fuzzy) contra un cliente CONFIRMADO/ACTIVO del
    catálogo: el mismo patrón de autodespacho ("cliente == obra") que
    `revalidar_obra_destino_sin_ocr` ya reconoce en sentido inverso (obra
    == cliente retira `OBRA_DESTINO_SIN_CORROBORAR`), aplicado aquí para
    RELLENAR un cliente genuinamente ausente -- nunca para corregir uno
    ya presente mal leído (eso es `CLIENTE_SIN_CORROBORAR`, dominio
    distinto). Sin esa coincidencia exacta, se abstiene -- nunca inventa
    un cliente a partir de una obra distinta."""
    ruta = Path(ruta_dataset)
    carpeta = Path(carpeta_catalogos)
    motivo_objetivo = MotivoRevisionDocumento.CLIENTE_AUSENTE.value
    try:
        clientes_confirmados = {
            normalizar_nombre_cliente(c.razon_social): c
            for c in CatalogoClientes(carpeta / "clientes.json").listar()
            if c.estado_calidad == "CONFIRMADO" and c.estado_vigencia == "ACTIVO"
        }
    except (OSError, ValueError):
        clientes_confirmados = {}

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            motivos = [m for m in fila.get("motivos_revision_documento", "").split(SEPARADOR_MOTIVOS) if m]
            if motivo_objetivo not in motivos:
                continue
            cliente_actual = str(fila.get("cliente", "")).strip()
            if cliente_actual not in _AUSENTES:
                continue  # ya no está genuinamente ausente -- otra vía ya lo resolvió
            obra_documental = str(fila.get("obra_destino", "")).strip()
            if obra_documental in _AUSENTES:
                continue
            cliente_coincidente = clientes_confirmados.get(normalizar_nombre_cliente(obra_documental))
            if cliente_coincidente is None:
                continue
            fila["cliente"] = cliente_coincidente.razon_social
            motivos = [m for m in motivos if m != motivo_objetivo]
            fila["motivos_revision_documento"] = SEPARADOR_MOTIVOS.join(motivos)
            fila["indicador_revision"] = (
                "REVISAR" if any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos) else "OK"
            )
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def _vehiculo_homologado(
    vehiculos_homologables: tuple[Vehiculo, ...], patente_normalizada: str,
) -> Vehiculo | None:
    """Busca, entre los vehículos CONFIRMADO+ACTIVO (o legacy V0, siempre
    homologables), uno cuya patente canónica o alias coincida EXACTAMENTE
    con la patente documental ya normalizada. No corrige OCR ni asume
    ambigüedad -- `_validar_unicidad` del catálogo ya garantiza que un
    alias jamás colisiona con la patente canónica de otro vehículo, así
    que a lo sumo hay una coincidencia."""
    for vehiculo in vehiculos_homologables:
        if vehiculo.patente_canonica == patente_normalizada or patente_normalizada in vehiculo.aliases:
            return vehiculo
    return None


def revalidar_patente_sin_homologar_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path, ruta_ledger: str | Path | None = None,
    guias_objetivo: set[str] | None = None,
) -> dict[str, object]:
    """R3.6.2: relee cada fila del dataset y reevalúa ÚNICAMENTE el motivo
    ``PATENTE_SIN_HOMOLOGAR`` contra el estado VIGENTE del catálogo de
    vehículos (sin OCR, sin re-extraer nada). Retira el motivo de una fila
    sólo cuando TODAS las patentes documentales relevantes presentes en esa
    fila (``patente_tracto``/``patente_rampla``) resuelven de forma
    inequívoca contra un vehículo CONFIRMADO+ACTIVO con un tipo canónico
    compatible con el rol documental observado -- misma regla final ya
    validada en R3.6.1:
      - ``patente_rampla`` presente debe resolver a tipo CARRO.
      - ``patente_tracto`` presente, con ``patente_rampla`` también
        presente y resuelta a CARRO, debe resolver a tipo TRACTO.
      - ``patente_tracto`` presente y aislada (sin rampla documental
        relevante) puede resolver a TRACTO o a CAMION_RIGIDO -- ambas
        resuelven el motivo si el vehículo está CONFIRMADO y ACTIVO.

    Bloque CIERRE OPERACIONAL D1 -- ``ruta_ledger`` (opcional, compatible
    hacia atrás): cuando la patente documental NUNCA va a homologar por sí
    sola (p. ej. ``JD6659``, una lectura OCR de una rampla cuya canónica
    real es ``JD8659``, confirmada por `USAR_PATENTE_EXISTENTE`/
    `SELECCIONAR_OTRA_PATENTE`), se consulta el ledger para esa fila/campo
    exactos -- si existe una confirmación humana ya aplicada, se trata
    igual que si la propia canónica confirmada hubiera homologado
    directamente. Caso real que motivó esto: 464265 (Carlos Simón, tracto
    VP6521->VP8521 confirmado por Javier) seguía mostrando
    `PATENTE_SIN_HOMOLOGAR` después de la confirmación -- el valor
    documental jamás iba a homologar solo, la revalidación anterior nunca
    podía resolverlo. Un `NO_REGISTRAR` (p. ej. 464036, error documental
    sin canónica -- ver `_confirmaciones_ledger_por_guia_campo`) NUNCA
    entra en este índice, así que sigue conservando el motivo, tal como
    corresponde a un caso real sin resolución.

    Se abstiene fila por fila ante cualquier duda: patente ausente pero
    relevante sin resolver, catálogo ambiguo/inactivo/no confirmado, tipo
    incompatible con el rol documental, o error de catálogo. Nunca crea
    relación chofer<->vehículo (fuera de alcance de R3.6.2)."""
    ruta = Path(ruta_dataset)
    carpeta = Path(carpeta_catalogos)
    motivo_objetivo = MotivoRevisionDocumento.PATENTE_SIN_HOMOLOGAR.value
    confirmaciones_ledger = (
        resolver_patentes_confirmadas_por_ledger(Path(ruta_ledger)) if ruta_ledger is not None else {}
    )

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        try:
            catalogo = cargar_catalogo_vehiculos(carpeta / "vehiculos.json")
        except _ERRORES_CATALOGO_VEHICULOS:
            return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}
        vehiculos_homologables = catalogo.homologables()
        from atlas_core.equipo_operacional import ResolutorEquipoOperacional
        resolutor_equipo = ResolutorEquipoOperacional(
            carpeta_catalogos=carpeta, ruta_ledger=ruta.parent / "decisiones_aplicadas.json")

        def resolver_contextual(
            *, fila: Mapping[str, str], campo: str, valor_documental: str,
        ) -> Vehiculo | None:
            resuelto = _vehiculo_homologado(
                vehiculos_homologables, normalizar_patente_vehiculo(valor_documental),
            )
            if resuelto is not None:
                return resuelto
            canonica_ledger = confirmaciones_ledger.get((
                str(fila.get("numero_guia", "")), campo, valor_documental,
            ))
            if canonica_ledger:
                resuelto = _vehiculo_homologado(
                    vehiculos_homologables, normalizar_patente_vehiculo(canonica_ledger),
                )
                if resuelto is not None:
                    return resuelto
            # Error documental AZA confirmado o asignación vigente única del
            # chofer inequívoco: la patente impresa se conserva tal cual.
            if operacional := resolutor_equipo.patente_operacional(fila, campo):
                resuelto = _vehiculo_homologado(vehiculos_homologables, normalizar_patente_vehiculo(operacional))
                if resuelto is not None:
                    return resuelto
            try:
                from atlas_core.atlas_ia.convergencia import RESOLVER_SILENCIOSO
                from atlas_core.atlas_ia.evidencia_dominios import convergencia_vehiculo

                convergencia = convergencia_vehiculo(
                    campo=campo, valor_documental=valor_documental,
                    rut_chofer=str(fila.get("rut_chofer", "")),
                    numero_transporte=str(fila.get("numero_transporte", "")),
                    filas=filas, carpeta_catalogos=carpeta,
                )
            except (OSError, ValueError):
                return None
            if convergencia.decision != RESOLVER_SILENCIOSO:
                return None
            return _vehiculo_homologado(
                vehiculos_homologables,
                normalizar_patente_vehiculo(convergencia.valor_canonico),
            )

        for fila in filas:
            if guias_objetivo is not None and str(fila.get("numero_guia", "")) not in guias_objetivo:
                continue
            motivos = [m for m in fila.get("motivos_revision_documento", "").split(SEPARADOR_MOTIVOS) if m]
            if motivo_objetivo not in motivos:
                continue
            tracto_doc = str(fila.get("patente_tracto", "")).strip()
            rampla_doc = str(fila.get("patente_rampla", "")).strip()
            tracto_presente = tracto_doc not in _AUSENTES
            rampla_presente = rampla_doc not in _AUSENTES
            if not tracto_presente and not rampla_presente:
                continue  # sin ninguna patente documental relevante -> conservar

            numero_guia = str(fila.get("numero_guia", ""))

            if rampla_presente:
                rampla_resuelta = resolver_contextual(
                    fila=fila, campo="patente_rampla", valor_documental=rampla_doc,
                )
                if rampla_resuelta is None or rampla_resuelta.tipo != _TIPO_CARRO:
                    continue  # rampla sin resolver o tipo incompatible -> conservar

            if tracto_presente:
                tracto_resuelto = resolver_contextual(
                    fila=fila, campo="patente_tracto", valor_documental=tracto_doc,
                )
                if tracto_resuelto is None:
                    continue  # tracto sin resolver -> conservar
                tipos_compatibles = (
                    (_TIPO_TRACTO,) if rampla_presente
                    else (_TIPO_TRACTO, _TIPO_CAMION_RIGIDO)
                )
                if tracto_resuelto.tipo not in tipos_compatibles:
                    continue  # tipo canónico incompatible con el rol documental -> conservar

            motivos = [m for m in motivos if m != motivo_objetivo]
            fila["motivos_revision_documento"] = SEPARADOR_MOTIVOS.join(motivos)
            fila["indicador_revision"] = (
                "REVISAR" if any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos) else "OK"
            )
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def revalidar_tipo_carga_sin_ocr(*, ruta_dataset: str | Path) -> dict[str, object]:
    """Bloque MATERIALES Y COHERENCIA OPERACIONAL V1 -- releé cada fila del
    dataset y reevalúa `tipo_carga` contra `clasificador_material.
    clasificar_material` aplicado al `descripcion_material` YA persistido
    -- sin OCR, sin volver a extraer nada. `clasificar_material` es una
    función pura del texto documental (nunca cambia sola); cualquier
    discrepancia entre el `tipo_carga` ya persistido y lo que el
    clasificador VIGENTE produce hoy sólo puede deberse a que el propio
    clasificador ganó categorías/alias nuevos después de que esa fila se
    procesó -- nunca a una diferencia de evidencia. Resincronizar es
    aplicar conocimiento ya existente, no inventar uno nuevo.

    Caso real 460861/460807: "ANGULO"/"PLANA" ya identifican la categoría
    ANGULOS (`_TERMINOS_ANGULOS`, Bloque ORIGEN OPERACIONAL V2), pero
    ambas guías se procesaron antes de que esa categoría existiera y
    quedaron con `tipo_carga=NO DETERMINADO` para siempre -- sin ninguna
    vía para resincronizar contra el conocimiento ya vigente. Universal
    por diseño: nunca compara contra un valor de guía específico, sólo
    contra lo que el clasificador (configurable, ver `clasificador_
    material.py`) produce para el texto documental de CADA fila."""
    from atlas_core.clasificador_material import clasificar_material

    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            actual = str(fila.get("tipo_carga", "")).strip()
            nuevo = clasificar_material(fila.get("descripcion_material", "")).value
            if nuevo != actual:
                fila["tipo_carga"] = nuevo
                guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def _metricas_recuperacion_p0(fila: Mapping[str, object]) -> dict[str, object]:
    """Lee sólo el pequeño espacio de trazabilidad P0 de una fila."""
    try:
        metricas = json.loads(str(fila.get("metricas_procesamiento_json", "") or "{}"))
    except (TypeError, ValueError):
        metricas = {}
    valor = metricas.get("recuperacion_p0") if isinstance(metricas, dict) else None
    return dict(valor) if isinstance(valor, dict) else {}


def _anotar_recuperacion_p0(fila: dict[str, str], clave: str, valor: Mapping[str, object]) -> None:
    try:
        metricas = json.loads(str(fila.get("metricas_procesamiento_json", "") or "{}"))
    except (TypeError, ValueError):
        metricas = {}
    if not isinstance(metricas, dict):
        metricas = {}
    recuperacion = metricas.get("recuperacion_p0")
    if not isinstance(recuperacion, dict):
        recuperacion = {}
    recuperacion[clave] = dict(valor)
    metricas["recuperacion_p0"] = recuperacion
    fila["metricas_procesamiento_json"] = json.dumps(metricas, ensure_ascii=False, sort_keys=True)


def _hay_decision_humana_para_campo(
    aplicaciones: list[Mapping[str, object]], *, fila: Mapping[str, str], campo: str,
) -> bool:
    """Una decisión humana del mismo documento siempre gana al replay.

    Se compara primero por archivo (estable aun si falta número de guía) y,
    como defensa para ledgers antiguos, también por guía. No se infiere una
    decisión por similitud de texto.
    """
    archivo = str(fila.get("archivo", "")).strip()
    guia = str(fila.get("numero_guia", "")).strip()
    for aplicacion in aplicaciones:
        documento = aplicacion.get("documento")
        if not isinstance(documento, Mapping):
            continue
        mismo_documento = (
            bool(archivo) and str(documento.get("archivo", "")).strip() == archivo
        ) or (
            bool(guia) and str(documento.get("numero_guia", "")).strip() == guia
        )
        if mismo_documento and str(aplicacion.get("campo", "")).strip() == campo:
            return True
    return False


def recuperar_pendientes_desde_replay_traza_ocr_sin_ocr(
    *, raiz_atlas: str | Path, limite_por_ciclo: int = 20,
) -> dict[str, object]:
    """Aplica replay geométrico sólo a ausencias compatibles y trazadas.

    El replay no relee imagen ni OCR y sólo conoce los cuatro campos que hoy
    expone. Cada candidato atraviesa el validador estructural ya usado por el
    flujo documental; una decisión humana del ledger o un valor existente
    bloquean la escritura. Un replay ejecutado (inclusive si se abstuvo) se
    registra en la métrica de la fila para no repetirlo sin evidencia nueva.
    """
    raiz = Path(raiz_atlas)
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    ledger = raiz / "operacion" / "actual" / "decisiones_aplicadas.json"
    directorios = (raiz / "operacion" / "trazas_ocr", dataset.parent / "trazas_ocr")
    if not dataset.is_file() or limite_por_ciclo <= 0:
        return {"revisadas": 0, "guias_actualizadas": [], "abstenciones": 0, "sin_traza": 0}
    try:
        aplicaciones = json.loads(ledger.read_text(encoding="utf-8")).get("aplicaciones", [])
        aplicaciones = [a for a in aplicaciones if isinstance(a, Mapping)]
    except (OSError, ValueError, AttributeError):
        aplicaciones = []

    mapeo = {
        "numero_guia": ("numero_guia", None),
        "cliente": ("cliente", evaluar_credibilidad_entidad_nombre),
        "obra destino": ("obra_destino", evaluar_credibilidad_entidad_nombre),
        "despachar_a_crudo": ("despachar_a_crudo", evaluar_credibilidad_direccion),
    }
    with bloqueo_sesion(dataset.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(dataset)
        except (OSError, ValueError):
            return {"revisadas": 0, "guias_actualizadas": [], "abstenciones": 0, "sin_traza": 0}
        actualizadas: list[str] = []
        revisadas = abstenciones = sin_traza = 0
        for fila in filas:
            if revisadas >= limite_por_ciclo:
                break
            pendientes = [
                (origen, destino, validador) for origen, (destino, validador) in mapeo.items()
                if str(fila.get(destino, "")).strip() in _AUSENTES
                and not _hay_decision_humana_para_campo(aplicaciones, fila=fila, campo=destino)
            ]
            if not pendientes:
                continue
            previa = _metricas_recuperacion_p0(fila).get("replay")
            if isinstance(previa, Mapping) and previa.get("version") == _VERSION_REPLAY_P0:
                continue
            archivo = str(fila.get("archivo", "")).strip()
            ruta = next((ruta_traza_ocr(d, archivo) for d in directorios if ruta_traza_ocr(d, archivo).is_file()), None)
            if ruta is None:
                sin_traza += 1
                continue  # una traza puede llegar después; no se consume el intento
            revisadas += 1
            try:
                traza = json.loads(ruta.read_text(encoding="utf-8"))
                replay = reproducir_extraccion_geometrica_desde_traza(
                    traza, referencia_esperada=archivo,
                ).get("extraccion", {})
            except (OSError, ValueError, TypeError) as exc:
                _anotar_recuperacion_p0(fila, "replay", {
                    "version": _VERSION_REPLAY_P0, "resultado": "ERROR_TRAZA",
                    "detalle": type(exc).__name__, "campos": [],
                })
                abstenciones += 1
                continue
            aplicados: list[str] = []
            for origen, destino, validador in pendientes:
                candidato = str(replay.get(origen, "")).strip()
                if not candidato or candidato in _AUSENTES:
                    continue
                if destino == "numero_guia" and not re.fullmatch(r"\d{5,9}", candidato):
                    continue
                if validador is not None and validador(candidato).nivel != NivelCredibilidad.CONFIABLE:
                    continue
                # Defensa final: no sobrescribir si otro paso de esta misma
                # reconciliación hubiera llenado la fila antes del write.
                if str(fila.get(destino, "")).strip() not in _AUSENTES:
                    continue
                fila[destino] = candidato
                aplicados.append(destino)
            _anotar_recuperacion_p0(fila, "replay", {
                "version": _VERSION_REPLAY_P0,
                "resultado": "APLICADO" if aplicados else "ABSTENCION",
                "campos": aplicados, "traza": ruta.name,
            })
            if aplicados:
                actualizadas.append(str(fila.get("numero_guia", "")) or archivo)
            else:
                abstenciones += 1
        if actualizadas or revisadas:
            _escribir_filas_completas(dataset, filas)
    return {
        "revisadas": revisadas, "guias_actualizadas": actualizadas,
        "abstenciones": abstenciones, "sin_traza": sin_traza,
    }


def recuperar_material_ausente_desde_traza_ocr_sin_ocr(*, raiz_atlas: str | Path) -> dict[str, object]:
    """Reaplica `extraer_descripcion_material` sobre el OCR YA persistido
    (traza OCR del documento) de cada fila con MATERIAL_AUSENTE.

    Nunca relee la imagen ni ejecuta OCR. Sólo escribe `descripcion_material`
    (vacía o "No encontrado"), su `tipo_carga` derivado, el retiro de
    MATERIAL_AUSENTE y los indicadores documentales que dependen de ese
    motivo -- mismas escrituras que `reprocesar_material_focal_desde_imagen_
    original`. Una decisión humana sobre el material bloquea la fila. Cada
    intento queda anotado con `_VERSION_MATERIAL_TRAZA_P0`: subirla cuando
    el extractor aprenda algo nuevo vuelve a evaluar las filas pendientes.
    """
    raiz = Path(raiz_atlas)
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    ledger = raiz / "operacion" / "actual" / "decisiones_aplicadas.json"
    directorios = (raiz / "operacion" / "trazas_ocr", dataset.parent / "trazas_ocr")
    if not dataset.is_file():
        return {"revisadas": 0, "guias_actualizadas": [], "sin_traza": 0}
    try:
        aplicaciones = json.loads(ledger.read_text(encoding="utf-8")).get("aplicaciones", [])
        aplicaciones = [a for a in aplicaciones if isinstance(a, Mapping)]
    except (OSError, ValueError, AttributeError):
        aplicaciones = []
    motivo_material = MotivoRevisionDocumento.MATERIAL_AUSENTE.value
    with bloqueo_sesion(dataset.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(dataset)
        except (OSError, ValueError):
            return {"revisadas": 0, "guias_actualizadas": [], "sin_traza": 0}
        actualizadas: list[str] = []
        revisadas = sin_traza = 0
        for fila in filas:
            motivos = [m.strip() for m in str(fila.get("motivos_revision_documento", "")).split(SEPARADOR_MOTIVOS) if m.strip()]
            if (
                str(fila.get("descripcion_material", "")).strip() not in _AUSENTES
                or motivo_material not in motivos
                or _hay_decision_humana_para_campo(aplicaciones, fila=fila, campo="descripcion_material")
            ):
                continue
            previa = _metricas_recuperacion_p0(fila).get("material_traza")
            if isinstance(previa, Mapping) and previa.get("version") == _VERSION_MATERIAL_TRAZA_P0:
                continue
            archivo = str(fila.get("archivo", "")).strip()
            ruta = next((ruta_traza_ocr(d, archivo) for d in directorios if ruta_traza_ocr(d, archivo).is_file()), None)
            if ruta is None:
                sin_traza += 1
                continue  # una traza puede llegar después; no se consume el intento
            revisadas += 1
            try:
                lineas = json.loads(ruta.read_text(encoding="utf-8")).get("ocr", {}).get("lineas", [])
            except (OSError, ValueError, AttributeError):
                lineas = []
            material = extraer_descripcion_material(str(l) for l in lineas if isinstance(l, str)) if isinstance(lineas, list) else ""
            # Un material contaminado nunca completa la fila (se abstiene).
            if material and evaluar_credibilidad_material(material).nivel == NivelCredibilidad.INVALIDO:
                material = ""
            _anotar_recuperacion_p0(fila, "material_traza", {
                "version": _VERSION_MATERIAL_TRAZA_P0,
                "resultado": "RECUPERADO" if material else "ABSTENCION", "traza": ruta.name,
            })
            if not material:
                continue
            fila["descripcion_material"] = material
            fila["tipo_carga"] = clasificar_material(material).value
            motivos_restantes = [m for m in motivos if m != motivo_material]
            fila["motivos_revision_documento"] = SEPARADOR_MOTIVOS.join(motivos_restantes)
            indicador, documental, operacional = _indicadores_documentales_coherentes(
                motivos_restantes, str(fila.get("estado_ruta", "")).strip(),
            )
            fila["indicador_revision"] = indicador
            fila["estado_documental"] = documental
            fila["estado_operacional"] = operacional
            actualizadas.append(str(fila.get("numero_guia", "")).strip() or archivo)
        if revisadas:
            _escribir_filas_completas(dataset, filas)
    return {"revisadas": revisadas, "guias_actualizadas": actualizadas, "sin_traza": sin_traza}


def recuperar_material_ausente_focal_controlado(
    *, raiz_atlas: str | Path, limite_por_ciclo: int = _LIMITE_MATERIAL_FOCAL_POR_CICLO,
) -> dict[str, object]:
    """Consume, con presupuesto fijo, OCR focal sólo de MATERIAL_AUSENTE.

    La función de reproceso existente conserva la autoridad de escritura. Esta
    envoltura sólo selecciona candidatos con evidencia preservada y registra
    el intento equivalente, de modo que un ciclo siguiente no reabra OCR.
    """
    from atlas_core.capacidades_reevaluacion import DOMINIO_MATERIAL, versiones_actuales
    from atlas_core.evidencia_documental import resolver_ruta_evidencia

    raiz = Path(raiz_atlas)
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    if not dataset.is_file() or limite_por_ciclo <= 0:
        return {"intentados": 0, "recuperados": [], "omitidos": 0}
    capacidad_material = versiones_actuales()[DOMINIO_MATERIAL]
    with bloqueo_sesion(dataset.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(dataset)
        except (OSError, ValueError):
            return {"intentados": 0, "recuperados": [], "omitidos": 0}
        candidatas = []
        for fila in filas:
            motivos = {m.strip() for m in str(fila.get("motivos_revision_documento", "")).split(SEPARADOR_MOTIVOS) if m.strip()}
            ya = _metricas_recuperacion_p0(fila).get("material_focal")
            if (
                str(fila.get("descripcion_material", "")).strip() in _AUSENTES
                and MotivoRevisionDocumento.MATERIAL_AUSENTE.value in motivos
                and not (
                    isinstance(ya, Mapping) and ya.get("version") == _VERSION_MATERIAL_FOCAL_P0
                    # Un intento previo sólo bloquea mientras la capacidad de
                    # MATERIAL no avance: una mejora de lectura/extracción
                    # habilita UN reintento, nunca uno por ciclo.
                    and ya.get("capacidad_material") == capacidad_material
                )
                and resolver_ruta_evidencia(raiz, str(fila.get("archivo", ""))).ruta is not None
            ):
                candidatas.append(str(fila.get("numero_guia", "")).strip())
            if len(candidatas) >= limite_por_ciclo:
                break
    recuperados: list[str] = []
    for guia in candidatas:
        resultado = reprocesar_material_focal_desde_imagen_original(raiz_atlas=raiz, numero_guia=guia)
        with bloqueo_sesion(dataset.parent, "revalidacion_dataset"):
            filas = _leer_filas(dataset)
            fila = next((f for f in filas if str(f.get("numero_guia", "")).strip() == guia), None)
            if fila is not None:
                _anotar_recuperacion_p0(fila, "material_focal", {
                    "version": _VERSION_MATERIAL_FOCAL_P0, "capacidad_material": capacidad_material,
                    "resultado": "RECUPERADO" if resultado.get("aplicado") else str(resultado.get("motivo", "ABSTENCION")),
                })
                _escribir_filas_completas(dataset, filas)
        if resultado.get("aplicado"):
            recuperados.append(guia)
    # Aunque la función focal ya clasifica el material recuperado, este pase
    # cubre filas históricas que se resincronicen en el mismo ciclo.
    tipo = revalidar_tipo_carga_sin_ocr(ruta_dataset=dataset)
    return {"intentados": len(candidatas), "recuperados": recuperados, "omitidos": 0, "tipo_carga": tipo}


def revalidar_credibilidad_campos_sin_ocr(*, ruta_dataset: str | Path) -> dict[str, object]:
    """Bloque C1 -- releé cada fila del dataset y reevalúa la
    credibilidad de material/obra_destino/cliente/despachar_a/peso YA
    persistidos (`atlas_core.credibilidad_campos`, función pura sobre
    el texto/número ya extraído) -- sin OCR, sin volver a extraer nada.
    Mismo criterio general que `revalidar_tipo_carga_sin_ocr`: una fila
    procesada ANTES de que esta capa existiera nunca pasó por estas
    señales; resincronizar contra el conocimiento ya vigente no es
    inventar uno nuevo.

    Nunca reemplaza ningún valor documental (material/obra/cliente/
    dirección/peso quedan byte por byte iguales) -- sólo puede AGREGAR
    el motivo trazable correspondiente (nunca retirar uno ya presente,
    a diferencia de las demás funciones de este módulo) cuando el valor
    persistido resulta DUDOSO/INVÁLIDO y ese motivo todavía no está en
    `motivos_revision_documento`. `indicador_revision`/`estado_
    documental` se recalculan con la MISMA fórmula que usa
    `procesamiento_masivo.py` (nunca un criterio nuevo), respetando
    `MOTIVOS_NO_BLOQUEANTES` (p. ej. `PESO_OPERACIONALMENTE_ATIPICO` es
    informativo, nunca fuerza revisión por sí solo)."""
    from atlas_core.credibilidad_campos import (
        NivelCredibilidad,
        evaluar_credibilidad_direccion,
        evaluar_credibilidad_entidad_nombre,
        evaluar_credibilidad_material,
        evaluar_credibilidad_peso,
    )

    _COMPROBACIONES: tuple[tuple[str, MotivoRevisionDocumento, object], ...] = (
        ("descripcion_material", MotivoRevisionDocumento.MATERIAL_POSIBLEMENTE_CONTAMINADO, evaluar_credibilidad_material),
        ("obra_destino", MotivoRevisionDocumento.OBRA_DESTINO_POSIBLEMENTE_INVALIDA, evaluar_credibilidad_entidad_nombre),
        ("cliente", MotivoRevisionDocumento.CLIENTE_POSIBLEMENTE_INVALIDO, evaluar_credibilidad_entidad_nombre),
        ("peso_kg", MotivoRevisionDocumento.PESO_OPERACIONALMENTE_ATIPICO, evaluar_credibilidad_peso),
    )

    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            motivos = [m for m in str(fila.get("motivos_revision_documento", "")).split(SEPARADOR_MOTIVOS) if m]
            motivos_nuevos: list[str] = []
            for campo, motivo, evaluador in _COMPROBACIONES:
                if motivo.value in motivos:
                    continue
                if evaluador(fila.get(campo, "")).nivel != NivelCredibilidad.CONFIABLE:
                    motivos_nuevos.append(motivo.value)
            # `despachar_a_crudo`: dos motivos posibles sobre el mismo
            # campo (fragmento truncado / contaminado por otra sección)
            # -- se evalúa aparte porque el resultado decide CUÁL de los
            # dos motivos corresponde, nunca ambos a la vez.
            if (
                MotivoRevisionDocumento.DESTINO_FRAGMENTO_TRUNCADO.value not in motivos
                and MotivoRevisionDocumento.DESTINO_CONTAMINADO_POR_OTRA_SECCION.value not in motivos
            ):
                resultado_destino = evaluar_credibilidad_direccion(fila.get("despachar_a_crudo", ""))
                if resultado_destino.motivo == "DESTINO_FRAGMENTO_TRUNCADO":
                    motivos_nuevos.append(MotivoRevisionDocumento.DESTINO_FRAGMENTO_TRUNCADO.value)
                elif resultado_destino.motivo == "DESTINO_CONTAMINADO_POR_OTRA_SECCION":
                    motivos_nuevos.append(MotivoRevisionDocumento.DESTINO_CONTAMINADO_POR_OTRA_SECCION.value)
            if not motivos_nuevos:
                continue
            motivos = motivos + motivos_nuevos
            fila["motivos_revision_documento"] = SEPARADOR_MOTIVOS.join(motivos)
            fila["indicador_revision"] = (
                "REVISAR" if any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos) else "OK"
            )
            fila["estado_documental"] = (
                "REQUIERE_REVISION" if fila["indicador_revision"] == "REVISAR" else "OK"
            )
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def revalidar_telemetria_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
    proveedor_nombre: str = "onelogis",
    servicio_telemetria: ServicioTelemetria | None = None,
) -> dict[str, object]:
    """Bloque ONELOGIS/DESTINO/KM -- conecta a filas YA procesadas la
    telemetría GPS que ya existe en `telemetria_cache.json` pero nunca
    llegó a persistirse en el dataset (causa raíz documentada en
    `docs/BITACORA_TECNICA_CRONOLOGICA.md`: un reprocesamiento posterior
    de un documento en particular, sin telemetría conectada, puede
    sobrescribir su fila con columnas de telemetría vacías aunque el
    proveedor ya tenga sus trips en caché). Sin OCR, sin volver a extraer
    ningún campo documental -- sólo lee el dataset y la caché de
    telemetría ya persistidos.

    Nunca llama a la red: usa `ProveedorTelemetriaSoloCache`, que se
    abstiene con `SIN_CONEXION` ante cualquier consulta no ya resuelta
    por la caché -- una fila cuya patente/fecha no tiene ningún trip
    cacheado queda intacta (abstención real, nunca inventa telemetría ni
    persiste un estado engañoso). Idempotente: una fila que ya tiene
    `estado_telemetria` poblado (por esta función o por el procesamiento
    original) se conserva tal cual, nunca se reconsulta.

    Deliberadamente NO recalcula ruta/kilómetros (nunca llama a ORS):
    sólo actualiza las columnas de telemetría y, si la telemetría
    confirma o descarta origen por GPS, las columnas de planta de origen
    -- misma regla ya vigente en `procesamiento_masivo.procesar_archivo`
    (Bloque OPERACIÓN REAL R1/R1.1: GPS inequívoco gana siempre; sin
    confirmación GPS con telemetría que sí corrió sobre datos reales, el
    origen documental heredado se descarta explícitamente, nunca se
    conserva en silencio). Si el origen cambia y la fila YA traía una
    ruta/km calculados con el origen ANTERIOR (posiblemente la planta
    matriz documental, no la real), esos campos se INVALIDAN (nunca se
    deja un kilometraje que ya no corresponde al origen vigente) pero NO
    se recalculan -- eso sí requeriría ORS, fuera de alcance de este
    bloque; queda `estado_ruta=REQUIERE_REVISION`,
    `motivo_ruta=ORIGEN_ACTUALIZADO_PENDIENTE_RECALCULO_RUTA`. Si el
    origen no cambia (o no había ruta previa), `distancia_km`/
    `estado_ruta`/`motivo_ruta`/`proveedor_ruta` quedan intactos.

    `servicio_telemetria` (opcional, uso en tests): inyecta un
    `ServicioTelemetria` ya construido en vez del `ProveedorTelemetriaSoloCache`
    + `RepositorioTelemetria(carpeta_catalogos/telemetria_cache.json)`
    predeterminado -- permite verificar en tests que la caché real nunca
    se toca de más."""
    ruta = Path(ruta_dataset)
    carpeta = Path(carpeta_catalogos)
    servicio = servicio_telemetria or ServicioTelemetria(
        ProveedorTelemetriaSoloCache(nombre=proveedor_nombre),
        RepositorioTelemetria(carpeta / "telemetria_cache.json"),
    )
    plantas_catalogo = CatalogoPlantas(carpeta / "plantas.json").listar()

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            # Bloque ORIGEN D1 -- una confirmación humana explícita
            # (`atlas_core.aplicacion_decisiones.FUENTE_ORIGEN_CONFIRMACION_HUMANA`)
            # nunca se sobrescribe silenciosamente: se comprueba ANTES de
            # cualquier otro chequeo, incluso si `estado_telemetria` llegara
            # vacío por cualquier motivo futuro. Sólo una NUEVA decisión
            # humana explícita puede cambiarla -- nunca un reprocesamiento
            # automático.
            if str(fila.get("origen_determinado_por", "")).strip() == "CONFIRMACION_HUMANA":
                continue
            if str(fila.get("estado_telemetria", "")).strip():
                continue  # ya tiene telemetría -- idempotente, no se reconsulta

            patente = str(fila.get("patente_tracto", "")).strip().upper()
            if not _patente_valida(patente):
                continue
            fecha_doc = _parsear_fecha_dd_mm_yyyy(fila.get("fecha"))
            if fecha_doc is None:
                continue
            hora_entrada_dt = _combinar_fecha_hora(fecha_doc, fila.get("hora_entrada_aza"))
            hora_salida_dt = _combinar_fecha_hora(fecha_doc, fila.get("hora_salida_aza"))
            if hora_entrada_dt is None and hora_salida_dt is None:
                continue

            # Chequeo de caché ANTES de invocar el enriquecimiento: si no
            # hay ningún trip cacheado para esta patente/fecha exacta, se
            # abstiene sin dejar rastro -- nunca persiste un estado
            # sintético (p. ej. SIN_CONEXION) que pueda confundirse con un
            # fallo real de conectividad.
            if servicio.repositorio.buscar_viajes(
                servicio.proveedor.nombre, patente, fecha_doc, fecha_doc
            ) is None:
                continue

            resultado_gps = enriquecer_documento_con_telemetria(
                servicio=servicio, patente=patente, fecha=fecha_doc,
                hora_entrada=hora_entrada_dt, hora_salida=hora_salida_dt,
                plantas=plantas_catalogo,
            )
            campos = resultado_gps.campos
            for campo, valor in campos.items():
                fila[campo] = valor

            planta_origen_id_previo = str(fila.get("planta_origen_id", "")).strip()
            planta_gps_id = campos.get("planta_gps_id", "")
            origen_cambio = False
            if campos.get("origen_gps") == ORIGEN_GPS_CONFIRMADO and planta_gps_id:
                origen_cambio = planta_gps_id != planta_origen_id_previo
                fila["planta_origen_id"] = planta_gps_id
                fila["planta_origen_nombre"] = campos.get("planta_gps_nombre", "")
                fila["origen_determinado_por"] = "TELEMETRIA_GPS"
                fila["evidencia_origen"] = campos.get("evidencia_telemetria", "") or "GEOCERCA_PLANTA"
            elif (
                campos.get("estado_telemetria") == EstadoSeleccionRecorrido.SELECCIONADO.value
                and campos.get("origen_gps")
                in (ORIGEN_GPS_CONFLICTO, ORIGEN_GPS_NO_DETERMINADO, ORIGEN_GPS_ESTADIA_SIN_PLANTA)
                and planta_origen_id_previo
            ):
                # Fase R1.1 (ya vigente en procesamiento_masivo): sin
                # confirmación GPS con telemetría que sí corrió sobre datos
                # reales, un origen heredado del documento nunca se
                # conserva en silencio.
                origen_cambio = True
                fila["planta_origen_id"] = ""
                fila["planta_origen_nombre"] = ""
                fila["origen_determinado_por"] = ""
                fila["evidencia_origen"] = campos.get("origen_gps", "")

            # El origen cambió y había una ruta/km ya calculados con el
            # origen ANTERIOR (posiblemente equivocado, p. ej. la planta
            # matriz documental) -- se invalida (nunca se deja un km
            # numérico que ya no corresponde al origen vigente) pero no se
            # recalcula: eso requeriría ORS, explícitamente fuera de
            # alcance de esta revalidación (Bloque ONELOGIS/DESTINO/KM).
            if origen_cambio and str(fila.get("distancia_km", "")).strip():
                fila["distancia_km"] = ""
                fila["duracion_min"] = ""
                fila["proveedor_ruta"] = ""
                fila["estado_ruta"] = "REQUIERE_REVISION"
                fila["motivo_ruta"] = "ORIGEN_ACTUALIZADO_PENDIENTE_RECALCULO_RUTA"
            elif origen_cambio:
                # Bloque OBSERVABILIDAD D1 -- no había ruta que invalidar
                # (el destino nunca se había resuelto), pero si SIGUE sin
                # resolverse tras este cambio de origen, `estado_ruta`/
                # `motivo_ruta` no deben seguir describiendo el origen que
                # ya cambió (caso real 464522: origen resuelto por GPS,
                # motivo_ruta seguía diciendo "sin evidencia GPS" para
                # siempre). Nunca fuerza RUTA_CALCULADA.
                fila.update(derivar_estado_ruta_tras_cambio_origen(fila))

            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


# Bloque CIERRE ORIGEN GPS -- causa raíz real (472224): antes de este
# bloque, `resolver_planta_origen_gps` confirmaba un ÚNICO candidato de
# geocerca aunque no tuviera NINGÚN contacto temporal real con la
# ventana documental (`solape_ventana=0.0%`, sin margen contra un
# segundo candidato con quien compararlo -- "único" se trataba como
# sinónimo de "válido"). El motivo persistido de ese resultado tiene una
# firma reconocible SIN ambigüedad: formato `VENTANA_DOCUMENTAL;
# score=...;solape_ventana=0.0%;...` y SIN el segmento
# `margen_vs_siguiente=` (que sólo aparece cuando hubo un segundo
# candidato real con quien comparar). Detectable de forma general -- sin
# enumerar guías a mano.
_FIRMA_ORIGEN_GPS_UNICO_SIN_CONTACTO = (
    "VENTANA_DOCUMENTAL;", "solape_ventana=0.0%",
)


def _motivo_origen_gps_es_candidato_unico_sin_contacto(motivo_origen_gps: str) -> bool:
    return (
        motivo_origen_gps.startswith(_FIRMA_ORIGEN_GPS_UNICO_SIN_CONTACTO[0])
        and _FIRMA_ORIGEN_GPS_UNICO_SIN_CONTACTO[1] in motivo_origen_gps
        and "margen_vs_siguiente=" not in motivo_origen_gps
    )


def revalidar_origen_gps_candidato_unico_sin_contacto_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
    proveedor_nombre: str = "onelogis",
    servicio_telemetria: ServicioTelemetria | None = None,
) -> dict[str, object]:
    """Bloque CIERRE ORIGEN GPS -- revalida, de forma general (nunca
    enumerando guías a mano), toda fila cuyo origen quedó determinado por
    `TELEMETRIA_GPS` bajo la firma exacta del bug de "candidato único sin
    contacto real con la ventana documental" (ver `_motivo_origen_gps_es_
    candidato_unico_sin_contacto`). Vuelve a ejecutar el MISMO `resolver_
    planta_origen_gps` ya corregido -- fuente de verdad única, nunca una
    copia paralela de su lógica -- contra la caché de telemetría YA
    persistida (sin red) y el catálogo de plantas VIGENTE (incluida
    cualquier geocerca ya enriquecida). El resultado puede ser: la MISMA
    planta con evidencia ahora genuina, una planta DISTINTA, o ningún
    origen determinable -- se persiste tal cual, sin forzar ni preferir
    ningún desenlace.

    Nunca toca una fila cuyo origen ya fue fijado por una decisión
    humana explícita (`CONFIRMACION_HUMANA`) -- misma regla ya vigente en
    `revalidar_telemetria_sin_ocr`. Idempotente: una fila ya revalidada
    pierde la firma exacta del bug (deja de tener `solape_ventana=0.0%`
    sin `margen_vs_siguiente=`), así que una segunda pasada no la vuelve
    a tocar."""
    ruta = Path(ruta_dataset)
    carpeta = Path(carpeta_catalogos)
    servicio = servicio_telemetria or ServicioTelemetria(
        ProveedorTelemetriaSoloCache(nombre=proveedor_nombre),
        RepositorioTelemetria(carpeta / "telemetria_cache.json"),
    )
    try:
        plantas_catalogo = CatalogoPlantas(carpeta / "plantas.json").listar()
    except (OSError, ValueError):
        return {"filas_totales": 0, "guias_actualizadas": []}

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(ruta)
        except (OSError, ValueError):
            return {"filas_totales": 0, "guias_actualizadas": []}
        guias_actualizadas: list[str] = []
        for fila in filas:
            if str(fila.get("origen_determinado_por", "")).strip() != "TELEMETRIA_GPS":
                continue
            motivo_previo = str(fila.get("motivo_origen_gps", "")).strip()
            if not _motivo_origen_gps_es_candidato_unico_sin_contacto(motivo_previo):
                continue

            patente = str(fila.get("patente_tracto", "")).strip().upper()
            if not _patente_valida(patente):
                continue
            fecha_doc = _parsear_fecha_dd_mm_yyyy(fila.get("fecha"))
            if fecha_doc is None:
                continue
            hora_entrada_dt = _combinar_fecha_hora(fecha_doc, fila.get("hora_entrada_aza"))
            hora_salida_dt = _combinar_fecha_hora(fecha_doc, fila.get("hora_salida_aza"))
            if hora_entrada_dt is None and hora_salida_dt is None:
                continue

            resultado_gps = enriquecer_documento_con_telemetria(
                servicio=servicio, patente=patente, fecha=fecha_doc,
                hora_entrada=hora_entrada_dt, hora_salida=hora_salida_dt,
                plantas=plantas_catalogo,
            )
            campos = resultado_gps.campos
            planta_origen_id_previo = str(fila.get("planta_origen_id", "")).strip()
            planta_gps_id = campos.get("planta_gps_id", "")
            origen_cambio = False
            for campo, valor in campos.items():
                fila[campo] = valor
            if campos.get("origen_gps") == ORIGEN_GPS_CONFIRMADO and planta_gps_id:
                origen_cambio = planta_gps_id != planta_origen_id_previo
                fila["planta_origen_id"] = planta_gps_id
                fila["planta_origen_nombre"] = campos.get("planta_gps_nombre", "")
                fila["origen_determinado_por"] = "TELEMETRIA_GPS"
                fila["evidencia_origen"] = campos.get("evidencia_telemetria", "") or "GEOCERCA_PLANTA"
            else:
                # Ya no confirma -- nunca se conserva en silencio un
                # origen que la propia lógica corregida ya no sostiene
                # (mismo criterio R1.1 vigente en revalidar_telemetria_
                # sin_ocr, aplicado aquí aunque `estado_telemetria` YA
                # estuviera poblado -- por diseño, es justo lo que este
                # bloque debe poder corregir).
                if planta_origen_id_previo:
                    origen_cambio = True
                fila["planta_origen_id"] = ""
                fila["planta_origen_nombre"] = ""
                fila["origen_determinado_por"] = ""
                fila["evidencia_origen"] = campos.get("origen_gps", "")

            if origen_cambio and str(fila.get("distancia_km", "")).strip():
                fila["distancia_km"] = ""
                fila["duracion_min"] = ""
                fila["proveedor_ruta"] = ""
                fila["estado_ruta"] = "REQUIERE_REVISION"
                fila["motivo_ruta"] = "ORIGEN_ACTUALIZADO_PENDIENTE_RECALCULO_RUTA"
            elif origen_cambio:
                fila.update(derivar_estado_ruta_tras_cambio_origen(fila))

            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


# Bloque FINAL CORE V1 -- caso real 464981: ventana en días para
# considerar un viaje del MISMO vehículo "vecino temporal" -- calibrada
# sobre el caso real (los vecinos GPS-confirmados quedaron a 1-2 días),
# nunca "el patrón habitual del chofer" sin límite temporal.
_VENTANA_DIAS_VECINOS_TEMPORALES = 5


def revalidar_origen_por_vecinos_temporales_gps_sin_ocr(
    *, ruta_dataset: str | Path,
) -> dict[str, object]:
    """Bloque FINAL CORE V1 -- caso real 464981 (SIN_EVIDENCIA_GPS: sin
    trips telemetría en la ventana documental exacta de ESE viaje) --
    "no tener GPS en esa ventana no significa que no se pueda inferir el
    origen": si el MISMO vehículo tiene viajes vecinos (dentro de
    `_VENTANA_DIAS_VECINOS_TEMPORALES`) cuyo origen SÍ fue confirmado
    por GPS (nunca por documento -- ese origen ya es, por diseño del
    resto del sistema, menos confiable que uno GPS-confirmado), y TODOS
    esos vecinos convergen en la MISMA planta, esa planta se acepta como
    hipótesis fuerte -- nunca "el chofer normalmente carga en X" (no hay
    umbral de frecuencia ni promedio: exige convergencia ABSOLUTA entre
    al menos 2 observaciones GPS reales, y CERO vecinos GPS-confirmados
    en desacuerdo). Con una sola observación, sin vecinos, o con
    vecinos que no coinciden entre sí, se abstiene -- la fila queda
    exactamente como estaba (`ORIGEN_NO_DETERMINADO`/`SIN_EVIDENCIA_GPS`
    siguen siendo la causa final honesta).

    Sólo resuelve la PLANTA -- nunca toca ruta/km/tiempo aquí (eso lo
    hace, en la misma pasada de revalidación, `revalidar_ruta_sin_
    destino_calculado_sin_ocr`, que ya sabe reintentar en cuanto
    `planta_origen_id` deja de estar vacío). Sin OCR, sin red -- sólo
    relee el dataset ya persistido.

    Bloque CIERRE DE ORQUESTACIÓN (caso real 472037) -- nunca se aplica
    si la fila OBJETIVO ya trae, en su propia ventana documental,
    evidencia GPS real y positiva (`conflicto_gps_tiene_evidencia_real`,
    o una detención real fuera de toda geocerca) apuntando a un
    candidato -- aunque esa evidencia sea, en sí misma, un conflicto
    entre dos plantas: un patrón de vecinos (evidencia de OTROS viajes
    del mismo vehículo, siempre más débil) nunca debe pisar evidencia
    real y propia de ESTE documento, ni siquiera para "desempatar" un
    conflicto -- eso es exactamente lo que `detectar_decision_origen_no_
    confirmado` existe para preguntarle a un humano. Sin esta guarda, un
    conflicto real (dos plantas con solape > 0%) terminaba oculto tras
    un `planta_origen_id` ya escrito -- el detector de la decisión se
    abstiene apenas ve la planta ya resuelta, así que la tarjeta nunca
    se generaba."""
    from atlas_core.rutas.origen_evidencia import conflicto_gps_tiene_evidencia_real

    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(ruta)
        except (OSError, ValueError):
            return {"guias_actualizadas": []}
        gps_confirmados_por_patente: dict[str, list[tuple]] = {}
        for fila in _leer_filas(ruta, completas=True):
            if str(fila.get("origen_determinado_por", "")).strip() != "TELEMETRIA_GPS":
                continue
            patente = str(fila.get("patente_tracto", "")).strip().upper()
            planta_id = str(fila.get("planta_origen_id", "")).strip()
            if patente in ("", "NO ENCONTRADO") or not planta_id:
                continue
            fecha = _parsear_fecha_dd_mm_yyyy(fila.get("fecha"))
            if fecha is None:
                continue
            gps_confirmados_por_patente.setdefault(patente, []).append(
                (fecha, planta_id, str(fila.get("planta_origen_nombre", "")), str(fila.get("numero_guia", "")))
            )

        guias_actualizadas: list[str] = []
        for fila in filas:
            if str(fila.get("planta_origen_id", "")).strip():
                continue  # ya tiene origen -- nunca se reinvestiga
            motivo_origen_gps_propio = str(fila.get("motivo_origen_gps", "")).strip()
            if (
                conflicto_gps_tiene_evidencia_real(motivo_origen_gps_propio)
                or motivo_origen_gps_propio.startswith("DETENCION_REAL_FUERA_DE_TODA_GEOCERCA")
            ):
                continue  # evidencia GPS real y propia de este documento -- nunca se pisa con un patrón más débil
            patente = str(fila.get("patente_tracto", "")).strip().upper()
            if patente in ("", "NO ENCONTRADO"):
                continue
            fecha_objetivo = _parsear_fecha_dd_mm_yyyy(fila.get("fecha"))
            if fecha_objetivo is None:
                continue
            vecinos = [
                registro for registro in gps_confirmados_por_patente.get(patente, ())
                if abs((registro[0] - fecha_objetivo).days) <= _VENTANA_DIAS_VECINOS_TEMPORALES
            ]
            plantas_distintas = {registro[1] for registro in vecinos}
            if len(vecinos) < 2 or len(plantas_distintas) != 1:
                continue  # sin convergencia real (o dos plantas plausibles) -- se abstiene
            planta_id, planta_nombre = vecinos[0][1], vecinos[0][2]
            fila["planta_origen_id"] = planta_id
            fila["planta_origen_nombre"] = planta_nombre
            fila["origen_determinado_por"] = "PATRON_VEHICULO_GPS_VECINOS"
            fila["evidencia_origen"] = (
                f"vecinos_gps_confirmados={len(vecinos)};ventana_dias={_VENTANA_DIAS_VECINOS_TEMPORALES};"
                f"guias_vecinas={','.join(sorted({r[3] for r in vecinos}))}"
            )
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"guias_actualizadas": guias_actualizadas}


def revalidar_origen_vecinos_gps_contra_evidencia_propia_real_sin_ocr(
    *, ruta_dataset: str | Path,
) -> dict[str, object]:
    """Bloque CIERRE DE ORQUESTACIÓN (caso real 472037) -- limpieza
    retroactiva, sin OCR y sin red, hermana de `revalidar_origen_
    encabezado_no_confiable_sin_ocr`: revierte todo origen que quedó
    determinado ÚNICAMENTE por `origen_determinado_por=
    "PATRON_VEHICULO_GPS_VECINOS"` (patrón de OTROS viajes del mismo
    vehículo) cuando la propia fila, en su PROPIA ventana documental, ya
    tenía evidencia GPS real y positiva (`conflicto_gps_tiene_evidencia_
    real`, o una detención real fuera de toda geocerca) que nunca debió
    pisarse -- mismo criterio que la guarda ya agregada en `revalidar_
    origen_por_vecinos_temporales_gps_sin_ocr`, aplicado retroactivamente
    a filas que ya quedaron persistidas ANTES de esa guarda existir.

    Causa raíz real: 472037 tenía `motivo_origen_gps=CONFLICTO_REAL_EN_
    VENTANA(AZA_COLINA:score=0.3681,solape=22.4%;AZA_RENCA:score=0.3096,
    solape=1.1%)` -- un conflicto REAL entre dos plantas, evidencia
    propia de este documento -- pero `planta_origen_id` ya estaba fijado
    en AZA COLINA por el patrón de vecinos, evidencia MÁS DÉBIL de otros
    viajes. `detectar_decision_origen_no_confirmado` se abstenía de
    generar `ORIGEN_NO_CONFIRMADO` porque veía `planta_origen_id` ya
    resuelto ("nada que preguntar") -- exactamente lo opuesto de lo que
    el conflicto real amerita.

    `estado_ruta`/`motivo_ruta` nunca se tocan aquí si ya describen
    correctamente la ambigüedad de origen (el caso real, 472037, ya los
    tenía en `ORIGEN_NO_DETERMINADO`/`ORIGEN_GPS_CONFLICTO` -- el patrón
    de vecinos nunca los sincroniza, ver esa función): sólo se limpian
    si describían otra cosa (p. ej. una ruta que llegó a calcularse con
    el origen ahora revertido), igual que `revalidar_origen_encabezado_
    no_confiable_sin_ocr`."""
    from atlas_core.rutas.origen_evidencia import conflicto_gps_tiene_evidencia_real

    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(ruta)
        except (OSError, ValueError):
            return {"filas_totales": 0, "guias_actualizadas": []}
        guias_actualizadas: list[str] = []
        for fila in filas:
            if str(fila.get("origen_determinado_por", "")).strip() != "PATRON_VEHICULO_GPS_VECINOS":
                continue
            motivo_origen_gps_propio = str(fila.get("motivo_origen_gps", "")).strip()
            if not (
                conflicto_gps_tiene_evidencia_real(motivo_origen_gps_propio)
                or motivo_origen_gps_propio.startswith("DETENCION_REAL_FUERA_DE_TODA_GEOCERCA")
            ):
                continue  # el patrón de vecinos era, en su momento, la mejor evidencia disponible -- se conserva
            fila["planta_origen_id"] = ""
            fila["planta_origen_nombre"] = ""
            fila["origen_determinado_por"] = ""
            fila["evidencia_origen"] = ""
            if str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value:
                fila["distancia_km"] = ""
                fila["duracion_min"] = ""
                fila["proveedor_ruta"] = ""
            fila["estado_ruta"] = "ORIGEN_NO_DETERMINADO"
            fila["motivo_ruta"] = "ORIGEN_GPS_CONFLICTO"
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def revalidar_origen_por_evidencia_mobile_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path, repositorio: RepositorioEnviosMobile,
) -> dict[str, object]:
    """Bloque SINCRONIZACIÓN OPERACIONAL 472593 -- reaplica la política ya
    vigente de ORIGEN OPERACIONAL V2 (`atlas_core.rutas.origen_evidencia.
    fusionar_evidencia_origen`, sin cambios) sobre filas cuyo origen quedó
    determinado ÚNICAMENTE por el encabezado documental
    (`origen_determinado_por == "DOCUMENTO"`) sin que la evidencia Mobile
    -- ya persistida en `envio.json`, `planta_origen_informada` -- llegara
    a fusionarse con él. Sin OCR, sin GPS nuevo, sin red: usa sólo la
    planta que Mobile ya informó al capturar, la planta documental YA
    resuelta (`planta_origen_id` de esta misma fila -- se busca por ID en
    el catálogo vigente, nunca se vuelve a leer el encabezado OCR) y la
    categoría/tipo de carga YA persistida (`tipo_carga`).

    Caso real que expone el gap (472593): Mobile informó AZA_COLINA,
    compatible con la carga documental (BARRAS); el documento resolvió
    AZA RENCA por el encabezado societario -- pero este documento se
    procesó antes de que `planta_origen_informada` llegara a fusionarse
    (guía ya persistida con la fusión pendiente). Genérico por diseño
    (igual que `origen_evidencia.py`): no conoce AZA/COLINA/RENCA/BARRAS
    -- cualquier documento histórico con evidencia Mobile persistida cuyo
    origen siga reflejando sólo el encabezado queda cubierto igual.

    Nunca revisita GPS (`TELEMETRIA_GPS`/`ONELOGIS_GPS`, más confiable en
    la jerarquía existente) ni confirmación humana (`CONFIRMACION_
    HUMANA`). Ante una fusión CONTRADICTORIA (evidencia real
    incompatible, `fusionar_evidencia_origen` así lo determina) o si el
    resultado coincide con el origen ya persistido, la fila se conserva
    intacta -- nunca se fuerza ni se inventa. Si cambia el origen y ya
    había una ruta/km calculados con el origen ANTERIOR, se invalidan
    (mismo patrón ya usado en `revalidar_telemetria_sin_ocr`) -- nunca
    se recalculan aquí (eso exigiría ORS, fuera de alcance).

    Bloque M2 -- causa raíz real (472624, prueba Mobile end-to-end):
    antes sólo se revalidaba el caso `origen_determinado_por ==
    "DOCUMENTO"` (encabezado ganó por defecto, Mobile nunca llegó a
    fusionarse). Pero una fusión Mobile-SOLO marcada como contradicción
    por un bug hoy corregido (`evaluar_compatibilidad_planta_categoria`
    trataba "NO DETERMINADO" -- el centinela de material no determinado
    -- como si fuera una categoría real incompatible, nunca como
    ausencia de evidencia) deja el origen COMPLETAMENTE VACÍO
    (`origen_determinado_por == ""`), no `"DOCUMENTO"`. Se generaliza a
    ambos estados de partida -- misma operación conceptual (re-fusionar
    con la lógica de HOY la evidencia Mobile ya persistida), nunca una
    función paralela."""
    ruta = Path(ruta_dataset)
    try:
        plantas = CatalogoPlantas(Path(carpeta_catalogos) / "plantas.json").listar()
    except (OSError, ValueError):
        return {"filas_totales": 0, "guias_actualizadas": []}
    plantas_por_id = {p.planta_id: p for p in plantas}

    # Índice archivo -> planta informada, sólo de envíos Mobile YA
    # persistidos -- lectura read-only, nunca reprocesa el envío.
    informada_por_archivo: dict[str, str] = {}
    for registro in repositorio.historial():
        informada = str(registro.get("planta_origen_informada", "")).strip()
        envio_id = str(registro.get("envio_id", "")).strip()
        foto = str(registro.get("foto_original", "")).strip()
        if not informada or not envio_id or not foto:
            continue
        informada_por_archivo[f"mobile/{envio_id}/{foto}"] = informada

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            if str(fila.get("origen_determinado_por", "")).strip() not in ("DOCUMENTO", ""):
                continue
            planta_informada = informada_por_archivo.get(str(fila.get("archivo", "")).strip())
            if not planta_informada:
                continue  # sin evidencia Mobile persistida para este documento
            planta_mobile = resolver_planta_por_codigo_mobile(planta_informada, plantas)
            if planta_mobile is None:
                continue
            planta_doc_id_previo = str(fila.get("planta_origen_id", "")).strip()
            planta_doc = plantas_por_id.get(planta_doc_id_previo) if planta_doc_id_previo else None
            fusion = fusionar_evidencia_origen(
                planta_mobile=planta_mobile, planta_documento=planta_doc, categoria=fila.get("tipo_carga"),
            )
            if fusion.contradiccion or fusion.planta is None or fusion.planta.planta_id == planta_doc_id_previo:
                continue  # sin cambio real, o evidencia incompatible -- nunca se fuerza

            origen_cambio = True
            fila["planta_origen_id"] = fusion.planta.planta_id
            fila["planta_origen_nombre"] = fusion.planta.nombre
            fila["origen_determinado_por"] = fusion.fuente
            fila["evidencia_origen"] = fusion.evidencia
            if origen_cambio and str(fila.get("distancia_km", "")).strip():
                fila["distancia_km"] = ""
                fila["duracion_min"] = ""
                fila["proveedor_ruta"] = ""
                fila["estado_ruta"] = "REQUIERE_REVISION"
                fila["motivo_ruta"] = "ORIGEN_ACTUALIZADO_PENDIENTE_RECALCULO_RUTA"
            else:
                fila.update(derivar_estado_ruta_tras_cambio_origen(fila))
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def revalidar_rut_cliente_desde_mobile_sin_ocr(
    *, ruta_dataset: str | Path, repositorio: RepositorioEnviosMobile,
) -> dict[str, object]:
    """Bloque REVISIÓN DE ATLAS -- AUDITORÍA Y RESOLUCIÓN AUTÓNOMA V1 --
    sincroniza `rut_cliente` (columna del dataset) desde `envio.json`
    (`datos_ocr.rut_cliente`, YA extraído por un OCR anterior) para filas
    Mobile cuya columna quedó vacía -- sin OCR, sin red: sólo copia un
    valor que ya existe, persistido, en el propio registro Mobile, nunca
    vuelve a leer la imagen ni inventa nada.

    Caso real 472593: `rut_cliente` se agregó al dataset (Bloque RUT
    CLIENTE V1) DESPUÉS de que este documento se procesara -- el valor
    documental ("93.772.000-9") siempre existió, ya extraído, en
    `envio.json`, pero nunca se propagó al dataset (la columna simplemente
    no existía todavía cuando este envío se guardó). Genérico por diseño:
    cualquier envío Mobile con este mismo patrón (columna agregada después
    de la captura) queda cubierto igual, nunca ligado a esta guía.

    Nunca sobrescribe un `rut_cliente` YA persistido, aunque parezca
    distinto -- sólo completa un vacío con evidencia que ya existía."""
    from atlas_core.catalogo_clientes import ErrorCatalogoClientes, normalizar_rut_cliente

    ruta = Path(ruta_dataset)
    rut_por_archivo: dict[str, str] = {}
    for registro in repositorio.historial():
        rut_crudo = str((registro.get("datos_ocr") or {}).get("rut_cliente", "")).strip()
        envio_id = str(registro.get("envio_id", "")).strip()
        foto = str(registro.get("foto_original", "")).strip()
        if not rut_crudo or rut_crudo == "No encontrado" or not envio_id or not foto:
            continue
        try:
            rut_por_archivo[f"mobile/{envio_id}/{foto}"] = normalizar_rut_cliente(rut_crudo)
        except ErrorCatalogoClientes:
            continue  # RUT documental inválido -- nunca se persiste basura

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            if str(fila.get("rut_cliente", "")).strip():
                continue  # ya tiene un valor persistido -- nunca se sobrescribe
            rut = rut_por_archivo.get(str(fila.get("archivo", "")).strip())
            if not rut:
                continue
            fila["rut_cliente"] = rut
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def revalidar_origen_encabezado_no_confiable_sin_ocr(*, ruta_dataset: str | Path) -> dict[str, object]:
    """Bloque CORRECCIÓN ESTRUCTURAL DE ORIGEN DOCUMENTAL AZA -- revierte
    todo origen que quedó determinado ÚNICAMENTE por
    `evidencia_origen="ENCABEZADO_GUIA"` (`atlas_core.rutas.
    origen_documental.resolver_origen_documental`, sin Mobile, sin GPS) --
    sin OCR, sin red: sólo relee columnas ya persistidas.

    Causa raíz real (472647/472648, transporte 0000355231): "CASA MATRIZ
    PLANTA RENCA..." es el domicilio legal/societario del EMISOR
    (terminología SII estándar, idéntica en cada guía de esa empresa),
    nunca la planta física real de despacho -- Javier confirma que el
    membrete/encabezado corporativo NUNCA debe tratarse como evidencia de
    origen, bajo ningún contexto. `resolver_origen_documental` ya se
    corrigió para dejar de producir este resultado en documentos NUEVOS
    (excluye la zona de casa matriz/sucursales, ver
    `rutas.origen_documental._tokens_encabezado_origen`) -- pero un
    origen YA PERSISTIDO con esta firma exacta (`origen_determinado_por
    ="DOCUMENTO"` + `evidencia_origen="ENCABEZADO_GUIA"`, sin excepción:
    esa firma nunca distinguió CUÁL porción del encabezado produjo el
    match) quedó con el mismo problema estructural, sin ninguna vía para
    resincronizar. Genérico por diseño -- nunca compara contra un nombre
    de planta ni de empresa en particular, sólo contra la firma de
    evidencia ya persistida.

    Si ya existía una ruta calculada con ese origen (posiblemente
    equivocado), se invalida -- nunca se recalcula aquí (exigiría ORS,
    fuera de alcance) ni se conserva un km que ya no corresponde a un
    origen que Atlas acaba de dejar de creer."""
    from atlas_core.rutas.origen_evidencia import MOTIVO_ENCABEZADO_NO_CONFIABLE

    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            if (
                str(fila.get("origen_determinado_por", "")).strip() != "DOCUMENTO"
                or str(fila.get("evidencia_origen", "")).strip() != "ENCABEZADO_GUIA"
            ):
                continue
            fila["planta_origen_id"] = ""
            fila["planta_origen_nombre"] = ""
            fila["origen_determinado_por"] = ""
            fila["evidencia_origen"] = ""
            fila["distancia_km"] = ""
            fila["duracion_min"] = ""
            fila["proveedor_ruta"] = ""
            fila["estado_ruta"] = "ORIGEN_NO_DETERMINADO"
            fila["motivo_ruta"] = MOTIVO_ENCABEZADO_NO_CONFIABLE
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


_MOTIVO_RUTA_DESTINO_RECHAZADO_B1 = "DESTINO_RECHAZADO_POR_EVIDENCIA_B1"
_MOTIVO_DESTINO_CONTAMINADO = MotivoRevisionDocumento.DESTINO_CONTAMINADO_POR_OTRA_SECCION.value
_RECHAZOS_EVIDENCIA_B1 = frozenset({"VALOR_NO_RESPALDADO_POR_EVIDENCIA"})


def _trazas_atlas_ia(fila: Mapping[str, str]) -> list:
    try:
        datos = json.loads(str(fila.get("resultado_atlas_ia_json", "")) or "[]")
    except (ValueError, TypeError):
        return []
    return datos if isinstance(datos, list) else []


def _traza_es_de_destino(traza: object) -> bool:
    return isinstance(traza, dict) and (
        str(traza.get("dominio", "")).upper() == "DESTINO"
        or str(traza.get("campo", "")) == "despachar_a_crudo"
    )


def _valor_destino_rechazado_por_b1(traza: object) -> str:
    """Valor de destino que B1 / la validación de evidencia RECHAZÓ
    EXPLÍCITAMENTE en esta traza -- cadena vacía si no es un rechazo.
    Rechazo = `aplicado_operacionalmente` falso Y (`BLOQUEADO_POR_
    VALIDACION` con `VALOR_NO_RESPALDADO_POR_EVIDENCIA`, o
    `validacion.aceptada == false`, o `hipotesis.evidencia_en_contra`)."""
    if not _traza_es_de_destino(traza) or traza.get("aplicado_operacionalmente"):
        return ""
    validacion = traza.get("validacion") or {}
    hipotesis = traza.get("hipotesis") or {}
    contradiccion = bool(hipotesis.get("evidencia_en_contra"))
    bloqueada = str(traza.get("estado", "")) == "BLOQUEADO_POR_VALIDACION"
    rechazada_validacion = validacion.get("aceptada") is False
    if not (contradiccion or bloqueada or rechazada_validacion):
        return ""
    motivo = str(validacion.get("motivo_rechazo", ""))
    if bloqueada and motivo and motivo not in _RECHAZOS_EVIDENCIA_B1 and not contradiccion:
        return ""
    contexto = traza.get("contexto_final") or {}
    identidad = contexto.get("identidad_operacional") or {}
    return str(
        hipotesis.get("valor_propuesto")
        or hipotesis.get("valor_observado")
        or contexto.get("valor_documental")
        or identidad.get("direccion_entrega")
        or ""
    ).strip()


def _destino_aceptado_por_b1(fila: Mapping[str, str]) -> bool:
    for traza in _trazas_atlas_ia(fila):
        if not _traza_es_de_destino(traza):
            continue
        validacion = traza.get("validacion") or {}
        if traza.get("aplicado_operacionalmente") or validacion.get("aceptada") is True:
            return True
    return False


def revalidar_destino_rechazado_por_evidencia_b1_sin_ocr(
    *, ruta_dataset: str | Path, ruta_ledger: str | Path | None = None,
) -> dict[str, object]:
    """Codex 472623/472624 -- una dirección que la evidencia documental /
    B1 RECHAZÓ explícitamente (`VALOR_NO_RESPALDADO_POR_EVIDENCIA` /
    `BLOQUEADO_POR_VALIDACION` / `evidencia_en_contra`, con
    `aplicado_operacionalmente=false`) NUNCA puede quedar como destino
    operacional confirmado, `RUTA_CALCULADA` ni fuente histórica
    confiable. Sin OCR, sin red -- sólo `resultado_atlas_ia_json` ya
    persistido.

    - invalida `direccion_entrega` / ruta / km / tiempo derivados de ese
      valor y vacía `despachar_a_crudo` (el valor rechazado NO es
      evidencia documental confiable; el texto crudo sobrevive en la
      traza B1 y en los respaldos para auditar -- criterio 5);
    - re-marca `DESTINO_CONTAMINADO_POR_OTRA_SECCION`: la fila queda
      EXPLÍCITAMENTE sin resolver (criterio 7), nunca "SAN LUIS" por
      comodidad;
    - alcance por TRANSPORTE (criterio 4): si B1 rechazó ese valor para
      UNA guía, otra guía del MISMO transporte con ese mismo valor
      operacional tampoco lo conserva -- dos guías del mismo transporte
      no se validan mutuamente;
    - se abstiene si hay evidencia SUPERIOR para esa guía: un
      `REGISTRAR_DIRECCION` humano, un destino de catálogo confirmado
      (`CATALOGO_OBRA_DESTINO`), o una traza de destino B1 ACEPTADA.

    Idempotente: una fila ya invalidada (sin destino/despachar + motivo
    contaminado) no se vuelve a tocar."""
    from atlas_core.decisiones_pendientes import _guias_con_direccion_confirmada_por_humano

    ruta = Path(ruta_dataset)
    ledger = Path(ruta_ledger) if ruta_ledger is not None else ruta.parent / "decisiones_aplicadas.json"
    try:
        guias_registro_direccion = _guias_con_direccion_confirmada_por_humano(ledger)
    except (OSError, ValueError, AttributeError):
        guias_registro_direccion = frozenset()

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(ruta)
        except (OSError, ValueError):
            return {"filas_totales": 0, "guias_actualizadas": []}
        rechazados_por_transporte: dict[str, set[str]] = {}
        for fila in filas:
            transporte = _transporte_identificable(fila)
            if not transporte:
                continue
            for traza in _trazas_atlas_ia(fila):
                valor = _valor_destino_rechazado_por_b1(traza)
                if valor:
                    rechazados_por_transporte.setdefault(transporte, set()).add(
                        normalizar_nombre_destino(valor)
                    )
        if not rechazados_por_transporte:
            return {"filas_totales": len(filas), "guias_actualizadas": []}

        guias_actualizadas: list[str] = []
        for fila in filas:
            transporte = _transporte_identificable(fila)
            rechazados = rechazados_por_transporte.get(transporte, set())
            if not rechazados:
                continue
            direccion = str(fila.get("direccion_entrega", "")).strip()
            despachar = str(fila.get("despachar_a_crudo", "")).strip()
            valor_operacional = direccion or despachar
            if not valor_operacional:
                continue
            if normalizar_nombre_destino(valor_operacional) not in rechazados:
                continue
            guia = str(fila.get("numero_guia", "")).strip()
            # Evidencia SUPERIOR -> se conserva tal cual.
            if guia in guias_registro_direccion:
                continue
            if "CATALOGO_OBRA_DESTINO" in str(fila.get("metodos_recuperacion_documento", "")):
                continue
            if _destino_aceptado_por_b1(fila):
                continue
            motivos = [m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()]

            for campo in (
                "despachar_a_crudo", "direccion_entrega", "localidad_entrega", "region_entrega",
                "codigo_pais", "codigo_unidad", "codigo_contexto",
                "distancia_km", "duracion_min", "proveedor_ruta",
            ):
                fila[campo] = ""
            fila["estado_ruta"] = EstadoRuta.REQUIERE_REVISION.value
            fila["motivo_ruta"] = _MOTIVO_RUTA_DESTINO_RECHAZADO_B1
            fila["estado_entrega"] = "NO_INTENTADO"
            if _MOTIVO_DESTINO_CONTAMINADO not in motivos:
                motivos.append(_MOTIVO_DESTINO_CONTAMINADO)
            fila["motivos_revision_documento"] = " | ".join(motivos)
            fila["indicador_revision"] = "REVISAR" if any(
                m not in MOTIVOS_NO_BLOQUEANTES for m in motivos
            ) else "OK"
            fila["estado_documental"] = "REQUIERE_REVISION" if fila["indicador_revision"] == "REVISAR" else "OK"
            fila["estado_operacional"] = "REQUIERE_REVISION"
            guias_actualizadas.append(guia)
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


# Bloque BRECHA DE CITACIÓN B1 -- evidencia que B1 usó para proponer un
# destino y que la fila trae, palabra por palabra, en SUS PROPIOS campos
# (nunca de otro documento ni de un catálogo/historial): el propio OCR de
# ESTE documento (`valor_documental_observado`) y el contexto operacional
# de ESTE MISMO documento (`identidad_operacional.direccion_entrega`).
# `_valor_destino_rechazado_por_b1` exige exactamente uno de estos dos
# códigos como origen del `hipotesis_id` -- un tercer código (histórico,
# de otro documento, de catálogo) NUNCA entra en este conjunto: eso sigue
# siendo, correctamente, terreno de `revalidar_destino_rechazado_por_
# evidencia_b1_sin_ocr`.
_EVIDENCIA_USADA_PROPIA_DOCUMENTO = frozenset({
    "valor_documental_observado", "identidad_operacional.direccion_entrega",
})
_CONFIANZA_MINIMA_AUTOCITACION = 0.9


def _destino_propio_respaldado_sin_citar(traza: object) -> str:
    """Valor de destino que B1 propuso con evidencia EXCLUSIVAMENTE
    propia del documento (nunca de otra guía/catálogo/historial) pero que
    la barrera anti-alucinación rechazó por `VALOR_NO_RESPALDADO_POR_
    EVIDENCIA` -- cadena vacía si no aplica. Distinto de un rechazo
    genuino (`_valor_destino_rechazado_por_b1`): aquí `contexto_final.
    evidencias` llegó vacío por una brecha de EMPAQUETADO (el mismo tipo
    de causa raíz que documenta `atlas_ia.evidencia_dominios`), no porque
    la evidencia citada por B1 sea insuficiente o contradictoria."""
    if not _traza_es_de_destino(traza) or traza.get("aplicado_operacionalmente"):
        return ""
    if str(traza.get("estado", "")) != "BLOQUEADO_POR_VALIDACION":
        return ""
    validacion = traza.get("validacion") or {}
    if str(validacion.get("motivo_rechazo", "")) not in _RECHAZOS_EVIDENCIA_B1:
        return ""
    hipotesis = traza.get("hipotesis") or {}
    if hipotesis.get("evidencia_en_contra"):
        return ""  # una contradicción real nunca es una brecha de citación
    evidencia_usada = {str(e) for e in (hipotesis.get("evidencia_usada") or ())}
    if not evidencia_usada or not evidencia_usada <= _EVIDENCIA_USADA_PROPIA_DOCUMENTO:
        return ""  # cita algo fuera de este documento -- terreno del rechazo genuino
    metadata = hipotesis.get("metadata") or {}
    try:
        confianza = float(metadata.get("confianza_declarada", 0) or 0)
    except (TypeError, ValueError):
        confianza = 0.0
    if confianza < _CONFIANZA_MINIMA_AUTOCITACION:
        return ""
    contexto_final = traza.get("contexto_final") or {}
    identidad = contexto_final.get("identidad_operacional") or {}
    valores = {
        str(hipotesis.get("valor_propuesto", "")).strip(),
        str(hipotesis.get("valor_observado", "")).strip(),
        str(contexto_final.get("valor_documental", "")).strip(),
        str(identidad.get("direccion_entrega", "")).strip(),
    }
    if len(valores) != 1 or not next(iter(valores)):
        return ""  # las cuatro fuentes propias deben coincidir EXACTO, sin divergencia
    return next(iter(valores))


def revalidar_destino_propio_respaldado_por_b1_sin_ocr(
    *, ruta_dataset: str | Path,
) -> dict[str, object]:
    """Codex 472623/472624 -- CIERRA LA BRECHA DE CITACIÓN inversa a
    `revalidar_destino_rechazado_por_evidencia_b1_sin_ocr`: un destino que
    B1 propuso con confianza alta (>=0.9), citando ÚNICAMENTE evidencia
    del PROPIO documento (`valor_documental_observado` == `identidad_
    operacional.direccion_entrega` == `valor_propuesto` == `valor_
    observado`, las cuatro idénticas) y SIN ninguna contradicción
    (`evidencia_en_contra` vacío), quedó bloqueado por `VALOR_NO_
    RESPALDADO_POR_EVIDENCIA` sólo porque `contexto_final.evidencias`
    llegó vacío -- una brecha de EMPAQUETADO de evidencia (mismo tipo de
    causa raíz que corrige `atlas_ia.evidencia_dominios` para CLIENTE/
    OBRA/VEHÍCULO), nunca una evidencia genuinamente insuficiente.

    Nunca relaja `VALOR_NO_RESPALDADO_POR_EVIDENCIA`: si B1 citó CUALQUIER
    evidencia fuera de este documento (otra guía, un catálogo, un
    historial) o dejó una contradicción, esta función no toca la fila --
    ese sigue siendo terreno exclusivo de la función hermana. Restaura
    `despachar_a_crudo` al MISMO texto que la propia traza B1 ya
    demuestra que el OCR de este documento observó (nunca un valor
    nuevo/adivinado) y retira `DESTINO_CONTAMINADO_POR_OTRA_SECCION` de
    `motivos_revision_documento` -- ese motivo describía la sospecha
    inicial que llevó a invocar a B1, no un hecho confirmado; con
    evidencia propia y sin contradicción, la sospecha queda descartada
    para ESTE documento. `estado_ruta`/`motivo_ruta`/`direccion_entrega`
    se limpian a un estado "pendiente de recalcular" (nunca se calcula
    aquí una ruta -- sin red): la próxima geocodificación real de la
    operación normal recalcula con el destino ya restaurado.

    Alcance por TRANSPORTE (mismo criterio, invertido, que la función
    hermana): una guía SIN traza propia de destino (p. ej. 472624) pero
    que comparte `numero_transporte` con una guía que SÍ quedó respaldada
    en esta misma pasada, y cuyo `despachar_a_crudo` sigue vacío con el
    mismo motivo de contaminación, es la MISMA parada de entrega -- se le
    aplica el mismo texto ya restaurado, sin crear una segunda evidencia
    histórica independiente (ningún catálogo se toca aquí).

    Idempotente: una fila cuyo `despachar_a_crudo` ya trae texto, o cuyo
    motivo ya no incluye la contaminación, se conserva intacta."""
    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(ruta)
        except (OSError, ValueError):
            return {"filas_totales": 0, "guias_actualizadas": []}

        def _aplicar(fila: dict[str, str], valor: str) -> None:
            fila["despachar_a_crudo"] = valor
            motivos = [
                m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|")
                if m.strip() and m.strip() != _MOTIVO_DESTINO_CONTAMINADO
            ]
            fila["motivos_revision_documento"] = SEPARADOR_MOTIVOS.join(motivos)
            for campo in (
                "direccion_entrega", "localidad_entrega", "region_entrega",
                "codigo_pais", "codigo_unidad", "codigo_contexto",
                "distancia_km", "duracion_min", "proveedor_ruta",
            ):
                fila[campo] = ""
            fila["estado_ruta"] = ""
            fila["motivo_ruta"] = ""
            fila["estado_entrega"] = "NO_INTENTADO"

        def _motivos_fila(fila: Mapping[str, str]) -> set[str]:
            return {m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()}

        guias_actualizadas: list[str] = []
        valores_respaldados_por_transporte: dict[str, str] = {}
        for fila in filas:
            if _MOTIVO_DESTINO_CONTAMINADO not in _motivos_fila(fila):
                continue
            if str(fila.get("despachar_a_crudo", "")).strip():
                continue  # ya tiene texto -- nunca se sobrescribe
            valor = ""
            for traza in _trazas_atlas_ia(fila):
                valor = _destino_propio_respaldado_sin_citar(traza)
                if valor:
                    break
            if not valor:
                continue
            _aplicar(fila, valor)
            transporte = _transporte_identificable(fila)
            if transporte:
                valores_respaldados_por_transporte[transporte] = valor
            guias_actualizadas.append(str(fila.get("numero_guia", "")).strip())

        # Documento hermano del mismo transporte/parada -- nunca una
        # segunda evidencia histórica independiente, sólo la misma fila de
        # entrega ya respaldada arriba.
        for fila in filas:
            guia = str(fila.get("numero_guia", "")).strip()
            if guia in guias_actualizadas:
                continue
            if _MOTIVO_DESTINO_CONTAMINADO not in _motivos_fila(fila):
                continue
            if str(fila.get("despachar_a_crudo", "")).strip():
                continue
            transporte = _transporte_identificable(fila)
            valor = valores_respaldados_por_transporte.get(transporte) if transporte else None
            if not valor:
                continue
            _aplicar(fila, valor)
            guias_actualizadas.append(guia)

        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def revalidar_destino_contra_comuna_documental_sin_ocr(
    *, ruta_dataset: str | Path,
    guias_objetivo: set[str] | None = None,
) -> dict[str, object]:
    """Bloque F (R4.10) -- limpieza retroactiva, sin OCR y sin red: releé
    cada fila con `direccion_entrega` YA persistida (de una corrida
    anterior al fix de `resolver_destino_entrega_validado`, que ahora
    aplica estas mismas reglas ANTES de calcular la ruta) y la retira si
    demuestra ser un destino degradado/absurdo -- mismos criterios ya
    usados en vivo, nunca una regla nueva. Nunca vuelve a golpear el
    geocodificador -- trabaja sólo con columnas ya escritas.

    Dos motivos, cada uno restringido a su propia evidencia:
    - `GEOCODIFICACION_CONTRADICE_COMUNA_DOCUMENTAL`: el propio
      `despachar_a_crudo` menciona de forma INEQUÍVOCA (exactamente una
      comuna real distinta, nunca varias en conflicto -- ver
      `_comuna_documental_inequivoca`, caso real 472002 "GALVARINO 8501
      QUILICURA": "Galvarino" es la calle, pero también existe una comuna
      real con ese nombre en otra región -- ambigüedad léxica, nunca se
      usa como evidencia) una comuna del catálogo territorial cerrado que
      NO coincide con la localidad geocodificada -- caso real 460807
      ("SAN BERNARDO" documental, sin ninguna otra comuna en el texto, vs
      "Angol" geocodificado).
    - `GEOCODIFICACION_DEMASIADO_GENERICA`: el resultado no trae
      localidad NI región (coincidencia a nivel país, p. ej. la etiqueta
      "Chile" sola) -- nunca un destino operacional útil, sin importar la
      confianza informada. Restringido a filas que NO quedaron
      `RUTA_CALCULADA` (nunca toca una ruta ya completa y confiable) --
      caso real 472008 (misma obra que 460807, degradado a "Chile").

    Cualquiera sea el estado actual (incluso si una corrida anterior a
    este fix llegó a calcular una ruta completa hasta el destino
    contradicho), se retira por completo: nunca se deja un km/tiempo
    calculado hacia un destino ya demostrado incorrecto. Se abstiene fila
    por fila si no hay evidencia demostrable (nunca inventa una)."""
    from atlas_core.rutas.destino_entrega import (
        _comuna_documental_inequivoca, _comunas_territorialmente_compatibles,
        _texto_normalizado_sin_acentos, motivo_incoherencia_destino_documental,
    )

    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            if guias_objetivo is not None and str(fila.get('numero_guia','')) not in guias_objetivo:
                continue
            direccion = str(fila.get("direccion_entrega", "")).strip()
            if not direccion:
                continue
            # Caso real 475498: la entrega vino de las guías hermanas del
            # mismo viaje (destino documental ya cotejado allí), no de
            # geocodificar este crudo degradado ("1 CALVARINO 8501 ...").
            if entrega_corroborada_por_mismo_viaje(fila):
                continue
            localidad = str(fila.get("localidad_entrega", "")).strip()
            region = str(fila.get("region_entrega", "")).strip()
            despachar_a = str(fila.get("despachar_a_crudo", "")).strip()
            estado_ruta_actual = str(fila.get("estado_ruta", "")).strip()

            motivo_rechazo = ""
            if despachar_a and localidad:
                comuna_documental = _comuna_documental_inequivoca(despachar_a)
                if (
                    comuna_documental
                    and _texto_normalizado_sin_acentos(comuna_documental)
                    != _texto_normalizado_sin_acentos(localidad)
                    and not _comunas_territorialmente_compatibles(comuna_documental, localidad)
                ):
                    motivo_rechazo = (
                        "GEOCODIFICACION_CONTRADICE_COMUNA_DOCUMENTAL: "
                        f"{comuna_documental} != {localidad}"
                    )
            # Bloque COHERENCIA DESTINO -- casos reales 464170 / 464653 /
            # 464746: número documental != número geocodificado (coincidencia
            # EXACTA salvo ceros a la izquierda; un dígito distinto sólo si
            # hay confusión OCR documentada para ese carácter), calle
            # documental materialmente distinta, o dirección específica
            # degradada a sólo comuna/ciudad. Mismo criterio EXACTO que en
            # vivo (`resolver_destino_entrega_validado`), nunca una regla
            # nueva ni comparación literal.
            if not motivo_rechazo and despachar_a:
                motivo_rechazo = motivo_incoherencia_destino_documental(
                    despachar_a_crudo=despachar_a, etiqueta_geocodificada=direccion,
                    localidad=localidad, region=region,
                )
            if (
                not motivo_rechazo and not localidad and not region
                and estado_ruta_actual != EstadoRuta.RUTA_CALCULADA.value
            ):
                motivo_rechazo = "GEOCODIFICACION_DEMASIADO_GENERICA"
            if not motivo_rechazo:
                continue

            fila["direccion_entrega"] = ""
            fila["localidad_entrega"] = ""
            fila["region_entrega"] = ""
            fila["codigo_pais"] = ""
            fila["codigo_unidad"] = ""
            fila["codigo_contexto"] = ""
            fila["distancia_km"] = ""
            fila["duracion_min"] = ""
            # Derivados de una ruta ya demostrada incorrecta: nunca deben
            # sobrevivir junto a un destino invalidado (mismo criterio que
            # el resto de la limpieza retroactiva -- 472477 / 472623).
            fila["proveedor_ruta"] = ""
            fila["estado_entrega"] = "NO_INTENTADO"
            fila["estado_ruta"] = EstadoRuta.REQUIERE_REVISION.value
            fila["motivo_ruta"] = motivo_rechazo
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def revalidar_destino_operacional_sin_numero_de_calle_sin_ocr(
    *, ruta_dataset: str | Path,
) -> dict[str, object]:
    """Bloque CONFIRMACIÓN D2 -- limpieza retroactiva, sin OCR y sin red,
    hermana de `revalidar_destino_contra_comuna_documental_sin_ocr`: caso
    real 472044 (PUERTA DEL SOL 83 LAS CONDES), donde `direccion_entrega`
    quedó persistida a nivel comuna ("Las Condes, RM, Chile", sin número
    de calle) de una corrida ANTERIOR a Bloque F (que ya impide que un
    candidato rechazado se exponga como destino operacional) -- ese valor
    sobrevivía para siempre a cualquier confirmación humana posterior,
    porque `revalidar_ruta_sin_destino_calculado_sin_ocr` sólo reescribe
    esta columna cuando el MOTIVO cambia (aquí no cambiaba: seguía siendo
    `CONFIANZA_INSUFICIENTE`, una causa técnica ya correcta -- el problema
    era sólo la etiqueta, no el motivo).

    Mismo criterio EXACTO ya usado prospectivamente por
    `_etiqueta_geocodificada_o_texto_documental` (dentro de
    `resolver_destino_entrega`, nunca duplicado aquí): si `despachar_a_
    crudo` trae un número de calle y `direccion_entrega` NO, la etiqueta
    geocodificada es MENOS específica que lo documental -- se retira.
    Nunca inventa un reemplazo: `despachar_a_crudo` (columna separada,
    intacta) sigue siendo la evidencia documental; Desktop ya cae de
    vuelta a ella cuando `direccion_entrega` queda vacía (mismo mecanismo
    que usa ahora mismo para cualquier fila sin ruta calculada).

    A propósito, NUNCA toca `motivo_ruta`/`estado_ruta` -- a diferencia de
    `revalidar_destino_contra_comuna_documental_sin_ocr` (que sí describe
    una causa de rechazo nueva), aquí el motivo YA persistido sigue siendo
    la causa técnica correcta (p. ej. `CONFIANZA_INSUFICIENTE`); cambiarlo
    a algo de `MOTIVOS_DESTINO_NO_RESUELTO` resucitaría una pregunta sobre
    una identidad que un humano ya confirmó -- exactamente lo que este
    bloque existe para evitar."""
    from atlas_core.rutas.destino_entrega import _trae_numero_calle

    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            direccion = str(fila.get("direccion_entrega", "")).strip()
            if not direccion:
                continue
            if str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value:
                continue
            despachar_a = str(fila.get("despachar_a_crudo", "")).strip()
            if not (despachar_a and _trae_numero_calle(despachar_a) and not _trae_numero_calle(direccion)):
                continue
            fila["direccion_entrega"] = ""
            fila["localidad_entrega"] = ""
            fila["region_entrega"] = ""
            fila["codigo_pais"] = ""
            fila["codigo_unidad"] = ""
            fila["codigo_contexto"] = ""
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def revalidar_destinos_confirmados_sin_coordenadas_sin_ocr(
    *, carpeta_catalogos: str | Path, proveedor_rutas=None,
) -> dict[str, object]:
    """Bloque RESOLUCIÓN R18 -- causa raíz real de que Vía A (Bloque
    RESOLUCIÓN R16) nunca pudiera desbloquear guías hermanas pese a que
    Javier YA había confirmado la dirección (casos reales 460807/472008
    -- AUSIN SAN BERNARDO; 472073/472163): la confirmación humana de un
    destino (`DESTINO_SIN_CONFIRMAR`/CONFIRMAR, o una reconciliación
    anterior) sólo registra identidad -- nunca geocodifica, así que el
    destino queda `estado_calidad=CONFIRMADO` para siempre SIN
    coordenadas. "¿Es correcta esta dirección?" ya tiene respuesta
    humana real; lo único que falta es un dato que Atlas puede obtener
    solo, sin volver a preguntar nada.

    Geocodifica (con caché, restringido a Chile -- mismo criterio que el
    resto del sistema) cada destino `CONFIRMADO` sin coordenadas, con el
    mismo mecanismo determinista ya calibrado
    (`resolver_destino_entrega_validado` -- nunca lógica nueva). Si
    resuelve con confianza suficiente, persiste latitud/longitud; si no
    resuelve (limitación real del proveedor, ambigüedad, etc.), el
    destino queda exactamente como estaba -- nunca inventa un punto,
    nunca sobreescribe una coordenada ya presente."""
    from atlas_core.catalogo_destinos import CatalogoDestinos, DestinoDuplicadoError, EstadoCalidadDestino
    from atlas_core.rutas.destino_entrega import (
        ESTADO_RESUELTO, resolver_destino_entrega_validado, texto_destino_degradado,
    )

    carpeta = Path(carpeta_catalogos)
    if proveedor_rutas is None:
        # Bloque P0 AISLAMIENTO DE CACHÉ -- reutiliza el mismo constructor
        # predeterminado que el resto de revalidadores (nunca duplica la
        # construcción del proveedor por su cuenta), con `raiz_atlas`
        # derivada de `carpeta_catalogos.parent` -- mismo contrato que ya
        # usa `cargar_base_geografica_local_ine` -- para que el caché de
        # geocodificación nunca autodetecte G:\ real cuando esta función
        # recibió una raíz scratch explícita.
        proveedor_rutas = _proveedor_rutas_ors_predeterminado(raiz_atlas=carpeta.parent)
    catalogo = CatalogoDestinos(carpeta / "destinos_maestros.json", ruta_clientes=carpeta / "clientes.json")
    destinos_actualizados: list[str] = []
    destinos_duplicados: list[str] = []
    try:
        destinos = catalogo.listar()
    except (OSError, ValueError):
        return {"destinos_actualizados": destinos_actualizados, "destinos_duplicados": destinos_duplicados}
    for destino in destinos:
        if destino.estado_calidad != EstadoCalidadDestino.CONFIRMADO.value:
            continue
        if destino.estado_vigencia != "ACTIVO":
            continue
        if destino.latitud is not None or destino.longitud is not None:
            continue
        texto = destino.direccion.strip()
        if not texto:
            continue
        # Bloque DESTINOS CONFIRMADOS COMPLETOS -- un destino cuyo texto
        # canónico quedó truncado por OCR ("SAN JOAQUIN" -> "SAN JOA",
        # caso 464715) NUNCA se completa a ciegas: geocodificar ese texto
        # sólo fijaría un punto dudoso sobre una fila ya CONFIRMADA. Se
        # deja intacto -- la corrección honesta pasa por el humano
        # (tarjeta DESTINO_NO_RESUELTO / "Corregir destino").
        if texto_destino_degradado(texto):
            continue
        if destino.comuna and destino.comuna.upper() not in texto.upper():
            texto = f"{texto}, {destino.comuna}"
        try:
            resultado = resolver_destino_entrega_validado(texto, proveedor_rutas, contexto_territorial="Chile")
        except (OSError, ValueError):
            continue
        if resultado.estado == ESTADO_RESUELTO and resultado.coordenadas is not None:
            # Bloque DESTINOS CONFIRMADOS COMPLETOS -- se completa TODO lo
            # que el punto validado aporta y el destino aún no tiene:
            # coordenadas + comuna + región (nunca se pisa un valor ya
            # presente -- `editar` con `None` conserva el actual).
            try:
                catalogo.editar(
                    destino.destino_id, modificacion_manual=True,
                    latitud=resultado.coordenadas.latitud, longitud=resultado.coordenadas.longitud,
                    comuna=(resultado.localidad or None) if not destino.comuna else None,
                    region=(resultado.region or None) if not destino.region else None,
                )
            except DestinoDuplicadoError as error:
                # Caso real 475484: completar comuna/región volvería este
                # destino idéntico a otro activo. Nunca se fusiona ni se toca
                # en silencio -- se salta ESTE destino y se registra; una
                # decisión humana ajena nunca cae por un duplicado latente.
                logger.warning(
                    "Destino %s (%s) no completado: duplicaría otro destino activo (%s)",
                    destino.destino_id, destino.direccion, error,
                )
                destinos_duplicados.append(destino.destino_id)
                continue
            destinos_actualizados.append(destino.destino_id)
    return {"destinos_actualizados": destinos_actualizados, "destinos_duplicados": destinos_duplicados}


def revalidar_obra_desconocida_por_variacion_ortografica_sin_ocr(
    *, ruta_decisiones: str | Path, carpeta_catalogos: str | Path, ruta_dataset: str | Path,
) -> dict[str, object]:
    """Bloque FIX DE ACEPTACION -- caso real 460861: "SALOMON SACK SA SAN
    BERNGARDO" (OCR) vs la obra ya CONFIRMADA "SALOMON SACK SA SAN
    BERNARDO" (mismo cliente). `_decisiones_obra_para_cliente` ya evita
    generar la pregunta para procesamiento NUEVO (Bloque SEGURIDAD, ver
    `resolver_obra_por_variacion_ortografica_menor`), pero una decisión
    `OBRA_DESCONOCIDA` YA PERSISTIDA de una corrida anterior a este fix
    no se corrige sola -- esta función revisa cada decisión pendiente de
    ese tipo contra el mismo mecanismo y, si resuelve, la retira.

    Aprendizaje reutilizable (Bloque APRENDIZAJE): el texto documental
    exacto que motivó la decisión se persiste como ALIAS de la obra ya
    confirmada (`actualizar_identidad_obra`, evidencia tipo GUIA -- no
    decisional, nunca `CONFIRMACION_HUMANA`) -- la MISMA guía u otra con
    idéntico texto resuelve por comparación EXACTA la próxima vez, sin
    recalcular la variación ortográfica. Nunca una regla global de texto
    -- el alias queda atado a ESTA obra, nunca a un patrón de caracteres."""
    from atlas_core.catalogo_obras_destinos import EstadoObra, Evidencia, ResultadoEvidencia, TipoEvidencia
    from atlas_core.decisiones_pendientes import NOMBRE_LOCK_DECISIONES_PENDIENTES, _generar_artefacto_sin_lock
    from atlas_core.motor_evidencia_obras import (
        resolver_obra_por_prefijo_documental_confirmado,
        resolver_obra_por_variacion_ortografica_corroborada_por_destino,
        resolver_obra_por_variacion_ortografica_menor,
    )

    ruta = Path(ruta_decisiones)
    catalogos = Path(carpeta_catalogos)
    try:
        bandeja = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"decisiones_resueltas": []}

    catalogo_obras = CatalogoObrasDestinos(
        ruta=catalogos / "obras_destinos.json", ruta_clientes=catalogos / "clientes.json",
        ruta_destinos=catalogos / "destinos_maestros.json",
    )
    try:
        obras_activas = catalogo_obras.listar_obras()
    except (OSError, ValueError):
        return {"decisiones_resueltas": []}

    decisiones_restantes: list[dict[str, object]] = []
    decisiones_resueltas: list[dict[str, object]] = []
    for decision in bandeja.get("decisiones", []):
        guias_scope = guias_en_alcance(Path(ruta_dataset)) if ruta_dataset is not None else None
        if guias_scope is not None and str((decision.get('documento') or {}).get('numero_guia','')).strip() not in guias_scope:
            decisiones_restantes.append(decision)
            continue
        if decision.get("tipo") != "OBRA_DESCONOCIDA" or decision.get("estado", "PENDIENTE") != "PENDIENTE":
            decisiones_restantes.append(decision)
            continue
        contexto = decision.get("contexto") or {}
        cliente_id = str(contexto.get("cliente_id", ""))
        documental = str(decision.get("valor_documental", ""))
        obras_confirmadas_mismo_cliente = tuple(
            obra for obra in obras_activas
            if obra.cliente_id == cliente_id
            and obra.estado == EstadoObra.CONFIRMADA.value
            and obra.estado_vigencia == "ACTIVO"
        )
        obra = resolver_obra_por_variacion_ortografica_menor(
            nombre_documental=documental, obras_confirmadas_mismo_cliente=obras_confirmadas_mismo_cliente,
        )
        por_prefijo = False
        if obra is None:
            candidata = resolver_obra_por_prefijo_documental_confirmado(
                nombre_documental=documental, obras_confirmadas_mismo_cliente=obras_confirmadas_mismo_cliente,
            )
            destino_documental = normalizar_nombre_destino(str(contexto.get("destino_documental", "")))
            if candidata is not None and any(
                (calle := normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion)))
                and direccion_confirmada_coincide(calle, destino_documental)
                for destino in catalogo_obras.listar_destinos_confirmados_para_obra(
                    nombre_obra=candidata.nombre_canonico
                )
            ):
                obra = candidata
                por_prefijo = True
        por_destino = False
        if obra is None:
            # Caso real 475353: variación de hasta dos caracteres
            # corroborada por el destino confirmado de la obra.
            obra = resolver_obra_por_variacion_ortografica_corroborada_por_destino(
                nombre_documental=documental, direccion_documental=str(contexto.get("destino_documental", "")),
                obras_confirmadas_mismo_cliente=obras_confirmadas_mismo_cliente,
                destinos_confirmados_de_obra=lambda o: catalogo_obras.listar_destinos_confirmados_para_obra(
                    nombre_obra=o.nombre_canonico
                ),
            )
            por_destino = obra is not None
        if obra is None:
            decisiones_restantes.append(decision)
            continue
        numero_guia = str((decision.get("documento") or {}).get("numero_guia") or "")
        evidencia = Evidencia(
            tipo=TipoEvidencia.GUIA.value,
            identificador_fuente=numero_guia or str((decision.get("documento") or {}).get("archivo") or ""),
            referencia_hash=str(decision.get("decision_id", "")),
            campos_observados={
                "obra_documental": documental, "obra_canonica": obra.nombre_canonico,
                "numero_guia": numero_guia, "decision_id": str(decision.get("decision_id", "")),
            },
            fecha=datetime.now(timezone.utc).isoformat(),
            actor_proceso=(
                "RESOLUCION_AUTOMATICA_PREFIJO_DESTINO_CONFIRMADO" if por_prefijo
                else "RESOLUCION_AUTOMATICA_VARIACION_CORROBORADA_DESTINO" if por_destino
                else "RESOLUCION_AUTOMATICA_VARIACION_ORTOGRAFICA_MENOR"
            ),
            resultado=ResultadoEvidencia.SOPORTA.value,
        )
        try:
            catalogo_obras.actualizar_identidad_obra(
                obra.obra_id, nombre_canonico=obra.nombre_canonico,
                # Un texto truncado sirve de evidencia de este documento,
                # pero nunca se aprende como alias exacto reutilizable.
                aliases_documentales=() if por_prefijo else (documental,), evidencia=evidencia,
            )
        except (OSError, ValueError):
            decisiones_restantes.append(decision)
            continue
        decisiones_resueltas.append({
            "decision_id": decision.get("decision_id"), "numero_guia": numero_guia,
            "obra_documental": documental, "obra_canonica": obra.nombre_canonico,
        })

    if not decisiones_resueltas:
        return {"decisiones_resueltas": []}

    # Bloque CONSISTENCIA OPERACIONAL -- `decisiones_restantes` viene de
    # la lectura de `bandeja` al INICIO de la función (antes de las
    # escrituras de catálogo, que no son instantáneas) -- publicarla tal
    # cual pisaría cualquier decisión que otro publicador haya agregado
    # mientras tanto. En vez de eso: se relee la bandeja FRESCA bajo el
    # lock común de decisiones y se retiran de ahí, por `decision_id`,
    # ÚNICAMENTE las que ESTA función resolvió -- lo demás que haya
    # cambiado concurrentemente se conserva intacto.
    ids_resueltos = {str(d.get("decision_id")) for d in decisiones_resueltas}
    with bloqueo_sesion(ruta.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        try:
            bandeja_fresca = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            bandeja_fresca = {"decisiones": []}
        decisiones_finales = [
            d for d in bandeja_fresca.get("decisiones", []) if str(d.get("decision_id")) not in ids_resueltos
        ]
        _generar_artefacto_sin_lock(
            ruta_dataset=ruta_dataset, carpeta_catalogos=catalogos,
            decisiones=decisiones_finales, ruta_salida=ruta,
        )
    return {"decisiones_resueltas": decisiones_resueltas}


def revalidar_destino_confirmado_desde_ledger_sin_ocr(
    *, carpeta_catalogos: str | Path, ruta_ledger: str | Path,
) -> dict[str, object]:
    """Bloque CIERRE LOGÍSTICA RESIDUAL -- caso real 472044 (destino
    ``0036d792-...``): una confirmación humana histórica
    (``REGISTRAR_DIRECCION`` sobre ``DESTINO_NO_RESUELTO``, actor
    JAVIER_DESKTOP) quedó persistida en el catálogo con la etiqueta
    degradada a nivel comuna ("Las Condes, RM, Chile") en vez de la
    dirección específica que el propio ledger ya registra como
    ``direccion_manual`` ("PUERTA DEL SOL 83") -- un residuo de un bug de
    especificidad corregido en un bloque anterior para la fila del
    dataset (`revalidar_direccion_entrega_degradada_sin_ocr`) pero nunca
    aplicado retroactivamente al CATÁLOGO, porque esta entrada se creó
    ANTES de ese fix. Consecuencia real: `_destino_confirmado_coincide_
    texto` nunca puede volver a emparejar este destino CONFIRMADO contra
    el texto documental real ("PUERTA DEL SOL 83"), así que Vía A/Vía C
    quedan permanentemente ciegas a un destino que un humano YA confirmó.

    El ledger es la fuente de verdad de esa confirmación (mismo
    `destino_id` que `CatalogoDestinos` usa) -- nunca inventa nada, sólo
    reescribe la etiqueta con el mismo texto que el propio Javier
    confirmó, y sólo cuando esa reescritura es estrictamente MÁS
    específica (misma regla de especificidad que ya usa
    `revalidar_direccion_entrega_degradada_sin_ocr`,
    `_etiqueta_geocodificada_o_texto_documental` -- calle+número gana a
    una etiqueta sin número). Nunca toca un destino cuya dirección actual
    ya sea igual o más específica que la del ledger. General -- recorre
    TODAS las aplicaciones `REGISTRAR_DIRECCION` del ledger, no una guía
    en particular."""
    from atlas_core.catalogo_destinos import CatalogoDestinos, DestinoNoEncontradoError
    from atlas_core.rutas.destino_entrega import _etiqueta_geocodificada_o_texto_documental

    try:
        ledger = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"destinos_corregidos": []}
    carpeta = Path(carpeta_catalogos)
    catalogo = CatalogoDestinos(carpeta / "destinos_maestros.json", ruta_clientes=carpeta / "clientes.json")
    destinos_corregidos: list[str] = []
    for aplicacion in ledger.get("aplicaciones", []):
        if aplicacion.get("tipo") != "DESTINO_NO_RESUELTO" or aplicacion.get("accion") != "REGISTRAR_DIRECCION":
            continue
        destino_id = str(aplicacion.get("destino_id") or "").strip()
        direccion_manual = str(aplicacion.get("direccion_manual") or "").strip()
        if not destino_id or not direccion_manual:
            continue
        try:
            destino = catalogo.obtener(destino_id)
        except (DestinoNoEncontradoError, OSError, ValueError):
            continue
        direccion_corregida = _etiqueta_geocodificada_o_texto_documental(
            etiqueta=destino.direccion, texto_documental=direccion_manual,
        )
        if direccion_corregida == destino.direccion:
            continue
        catalogo.editar(
            destino.destino_id, modificacion_manual=True,
            direccion=direccion_corregida,
            nombre_destino=direccion_corregida if destino.nombre_destino == destino.direccion else None,
        )
        destinos_corregidos.append(destino.destino_id)
    return {"destinos_corregidos": destinos_corregidos}


def revalidar_destino_vacio_confirmado_por_documento_sin_ocr(
    *, ruta_dataset: str | Path, ruta_ledger: str | Path,
) -> dict[str, object]:
    """Bloque DESTINO HUMANO YA CONFIRMADO (Codex 472037) -- causa raíz
    real: un humano confirmó `REGISTRAR_DIRECCION` (`direccion_manual`, a
    veces `nombre_obra_manual`) para un documento cuyo `despachar_a_crudo`
    NUNCA llegó a extraerse del OCR (vacío -- no un texto OCR parecido
    que corregir, el campo simplemente no existía). En el momento de esa
    confirmación la planta de origen todavía no estaba resuelta
    (bloqueada por otra dependencia, p. ej. un conflicto GPS que otra
    capacidad corrigió después), así que la confirmación nunca pudo
    aplicarse a la fila. Cuando esa dependencia se resuelve más tarde, la
    fila sigue con `despachar_a_crudo` vacío -- ninguna revalidación
    existente vuelve a mirar una confirmación humana YA registrada; sin
    este bloque, el humano tendría que repetir exactamente lo que ya dijo.

    Reaplica esa confirmación usando la identidad EXACTA del documento
    (`numero_guia` + `numero_transporte`, la misma pareja que identifica
    la decisión en el ledger) -- nunca por texto/similitud, para no
    aplicar una confirmación a un documento equivocado. Sólo llena el
    campo; NO calcula ruta aquí -- `revalidar_ruta_sin_destino_calculado_
    sin_ocr` (que ya corre después en la misma reconciliación) hace eso:
    su propio docstring ya documenta 472037 explícitamente para el caso
    "`motivo_ruta` en blanco, sin causa estable, se reintenta con el
    despachar_a_crudo fresco" -- este bloque resuelve la capa anterior
    (el campo seguía vacío, así que ese reintento nunca llegaba a correr).

    Se abstiene (no toca la fila) cuando:
    - `despachar_a_crudo` YA tiene texto (aunque sea genérico/incorrecto
      -- eso es terreno de otras revalidaciones; nunca sobrescribe lo que
      el documento ya trae);
    - no hay planta de origen todavía (la dependencia sigue bloqueada,
      nada que reaplicar todavía);
    - la fila ya tiene `estado_ruta == RUTA_CALCULADA` (nada pendiente);
    - no existe ninguna aplicación `REGISTRAR_DIRECCION` en el ledger
      para ESA MISMA pareja (numero_guia, numero_transporte)."""
    ruta = Path(ruta_dataset)
    try:
        ledger = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"filas_totales": 0, "guias_actualizadas": []}

    # La aplicación MÁS RECIENTE por (guía, transporte) -- el ledger es
    # cronológico (se recorre en orden), así que la última vista para una
    # misma clave es la vigente: una corrección posterior del mismo
    # humano reemplaza a la anterior, nunca se mezclan.
    confirmaciones: dict[tuple[str, str], dict[str, object]] = {}
    for aplicacion in ledger.get("aplicaciones", []) or []:
        if aplicacion.get("tipo") != "DESTINO_NO_RESUELTO" or aplicacion.get("accion") != "REGISTRAR_DIRECCION":
            continue
        direccion_manual = str(aplicacion.get("direccion_manual") or "").strip()
        if not direccion_manual:
            continue
        documento = aplicacion.get("documento") or {}
        guia = str(documento.get("numero_guia", "")).strip()
        transporte = str(documento.get("numero_transporte", "")).strip()
        if not guia or not transporte:
            continue
        confirmaciones[(guia, transporte)] = aplicacion

    if not confirmaciones:
        return {"filas_totales": 0, "guias_actualizadas": []}

    from atlas_core.decisiones_pendientes import _obra_esta_ausente

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        actualizadas: list[str] = []
        for fila in filas:
            if str(fila.get("despachar_a_crudo", "")).strip():
                continue
            if str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value:
                continue
            planta_id = str(fila.get("planta_origen_id", "")).strip()
            if not planta_id:
                continue
            clave = (
                str(fila.get("numero_guia", "")).strip(),
                str(fila.get("numero_transporte", "")).strip(),
            )
            aplicacion = confirmaciones.get(clave)
            if aplicacion is None:
                continue
            fila["despachar_a_crudo"] = str(aplicacion.get("direccion_manual") or "").strip()
            comuna_manual = str(aplicacion.get("comuna_manual") or "").strip()
            if comuna_manual and not str(fila.get("localidad_entrega", "")).strip():
                fila["localidad_entrega"] = comuna_manual
            nombre_obra_manual = str(aplicacion.get("nombre_obra_manual") or "").strip()
            if nombre_obra_manual and _obra_esta_ausente(str(fila.get("obra_destino", ""))):
                fila["obra_destino"] = nombre_obra_manual
            # `motivo_ruta` queda vacío a propósito -- ver docstring:
            # `revalidar_ruta_sin_destino_calculado_sin_ocr` ya trata un
            # motivo en blanco como "sin causa estable" y reintenta con
            # el `despachar_a_crudo` fresco; nunca se inventa un motivo
            # aquí.
            actualizadas.append(str(fila.get("numero_guia", "")))
        if actualizadas:
            _escribir_filas_completas(ruta, filas)
    return {"filas_totales": len(filas), "guias_actualizadas": actualizadas}


def revalidar_destino_contaminado_rut_etiqueta_sin_ocr(
    *, ruta_dataset: str | Path,
) -> dict[str, object]:
    """Bloque CONTAMINACIÓN RUT+ETIQUETA (caso real 460486: `despachar_a_
    crudo` = "10833150-K FECHA" -- el mismo RUT del chofer de esta guía,
    seguido de la etiqueta "FECHA" truncada de "FECHA SALIDA") --
    `despachar_a_crudo` ya persistido puede haber quedado contaminado por
    el mismo intercalado de columnas que ya protege `_despachar_a_
    lineal_contaminado` en ingesta (nunca vuelve a correr solo sobre una
    fila ya persistida). Reutiliza EXACTAMENTE la misma detección
    (`_es_rut_seguido_de_etiqueta_administrativa`, extractor.py) -- nunca
    una regla nueva ni una lista de guías.

    NUNCA es evidencia real de destino: un RUT+etiqueta administrativa no
    es una dirección truncada, es el campo de OTRA sección arrastrado por
    el orden de lectura de OCR. Limpia `despachar_a_crudo` y los campos
    de ruta derivados de ese valor contaminado (quedan "pendiente de
    recalcular" -- nunca se inventa una dirección ni se calcula ruta
    aquí, sin red). Nunca toca `obra_destino`/`cliente`/otros campos de
    identidad -- ese es terreno de otras revalidaciones, sin relación con
    este patrón. Idempotente: una fila ya limpia (`despachar_a_crudo`
    vacío) no vuelve a tocarse."""
    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        actualizadas: list[str] = []
        for fila in filas:
            valor = str(fila.get("despachar_a_crudo", "")).strip()
            if not valor or not _es_rut_seguido_de_etiqueta_administrativa(valor):
                continue
            fila["despachar_a_crudo"] = ""
            fila["direccion_entrega"] = ""
            fila["estado_ruta"] = ""
            fila["motivo_ruta"] = ""
            fila["estado_entrega"] = "NO_INTENTADO"
            actualizadas.append(str(fila.get("numero_guia", "")))
        if actualizadas:
            _escribir_filas_completas(ruta, filas)
    return {"filas_totales": len(filas), "guias_actualizadas": actualizadas}


# Compartido con la agrupación de entregas (`atlas_core.direccion_equivalente`).
_calle_numero_normalizado = calle_numero_normalizado


def revalidar_ruta_por_historial_de_obra_sin_ocr(
    *, ruta_dataset: str | Path,
) -> dict[str, object]:
    """Codex 464784 (URUGUAY 15, EASY RETAIL SA / CONSTRUCTORA ALTIUS SPA)
    -- la dirección de esta guía ya fue `REGISTRAR_DIRECCION` por un
    humano ("URUGUAY 15", sin comuna): la IDENTIDAD del destino nunca
    estuvo en duda. El geocodificador la deja en `GEOCODIFICACION_
    NUMERO_INCOMPATIBLE` para siempre porque, sin comuna, el número "15"
    cae ambiguo entre dos comunas reales de la RM (La Cisterna / Puente
    Alto). La MISMA obra (mismo `obra_destino` + `planta_origen_id`) ya
    tiene OTRA guía -- 464491, "URUGUAY 15 SANTIAGO LA CISTERNA" -- con
    la MISMA calle+número, una comuna EXPLÍCITA y una ruta YA CALCULADA
    por el proveedor real en una corrida anterior: misma calle+número +
    comuna explícita sin contradicción entre hermanos de la misma obra es
    evidencia suficiente para REUTILIZAR esa ruta ya persistida, sin
    volver a geocodificar ni tocar la red -- nunca inventa una
    coordenada ni un km/tiempo nuevo, sólo copia el resultado que un
    proveedor real ya calculó para la misma obra+planta+calle+número.

    Nunca sobrescribe `despachar_a_crudo` (columna documental intacta --
    sigue siendo el texto humano); sólo completa las columnas derivadas
    de ruta con el resultado ya persistido del documento hermano.

    Se abstiene si:
    - la guía no fue confirmada por un humano vía `REGISTRAR_DIRECCION`
      (evita reabrir una identidad de destino que sigue en duda -- éste
      no es el mecanismo para eso, ver `detectar_decision_destino_no_
      resuelto`);
    - ya tiene `RUTA_CALCULADA` (nada que reutilizar);
    - no hay ningún hermano `RUTA_CALCULADA` de la MISMA obra+planta con
      la MISMA calle+número;
    - hay dos o más hermanos con la MISMA calle+número pero comunas
      DISTINTAS (ambigüedad real entre hermanos -- nunca "el primero").

    Idempotente: vuelve a correr sobre el dataset ya actualizado sin
    cambiar nada más."""
    from atlas_core.decisiones_pendientes import _guias_con_direccion_confirmada_por_humano

    ruta = Path(ruta_dataset)
    from atlas_core.destino_operacional import identidades_destino_confirmado, tiene_destino_confirmado
    destinos_humanos = identidades_destino_confirmado(ruta.parent / "decisiones_aplicadas.json")
    ledger = ruta.parent / "decisiones_aplicadas.json"
    try:
        guias_direccion_confirmada = _guias_con_direccion_confirmada_por_humano(ledger)
    except (OSError, ValueError, AttributeError):
        guias_direccion_confirmada = frozenset()
    if not guias_direccion_confirmada:
        return {"filas_totales": 0, "guias_actualizadas": []}

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(ruta)
        except (OSError, ValueError):
            return {"filas_totales": 0, "guias_actualizadas": []}

        # Hermanos candidatos: RUTA_CALCULADA, con comuna explícita ya
        # geocodificada, agrupados por (obra, planta de origen).
        hermanos_por_obra_planta: dict[tuple[str, str], list[dict[str, str]]] = {}
        for hermano in _leer_filas(ruta, completas=True):
            if tiene_destino_confirmado(hermano, destinos_humanos):
                continue
            if str(hermano.get("estado_ruta", "")).strip() != EstadoRuta.RUTA_CALCULADA.value:
                continue
            if not str(hermano.get("localidad_entrega", "")).strip():
                continue
            clave = (
                normalizar_nombre_obra(str(hermano.get("obra_destino", ""))),
                str(hermano.get("planta_origen_id", "")).strip(),
            )
            if not clave[0] or not clave[1]:
                continue
            hermanos_por_obra_planta.setdefault(clave, []).append(hermano)

        guias_actualizadas: list[str] = []
        for fila in filas:
            if tiene_destino_confirmado(fila, destinos_humanos):
                continue
            guia = str(fila.get("numero_guia", "")).strip()
            if guia not in guias_direccion_confirmada:
                continue
            if str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value:
                continue
            despachar_a = str(fila.get("despachar_a_crudo", "")).strip()
            calle_numero_objetivo = _calle_numero_normalizado(despachar_a) if despachar_a else None
            if not calle_numero_objetivo:
                continue
            clave = (
                normalizar_nombre_obra(str(fila.get("obra_destino", ""))),
                str(fila.get("planta_origen_id", "")).strip(),
            )
            if not clave[0] or not clave[1]:
                continue
            candidatos = [
                hermano for hermano in hermanos_por_obra_planta.get(clave, ())
                if _calle_numero_normalizado(str(hermano.get("despachar_a_crudo", ""))) == calle_numero_objetivo
            ]
            if not candidatos:
                continue
            comunas = {str(h.get("localidad_entrega", "")).strip() for h in candidatos}
            if len(comunas) != 1:
                continue  # ambigüedad real entre hermanos -- nunca "el primero"
            hermano = candidatos[0]
            fila["direccion_entrega"] = str(hermano.get("direccion_entrega", ""))
            fila["localidad_entrega"] = str(hermano.get("localidad_entrega", ""))
            fila["region_entrega"] = str(hermano.get("region_entrega", ""))
            fila["codigo_pais"] = str(hermano.get("codigo_pais", ""))
            fila["codigo_unidad"] = str(hermano.get("codigo_unidad", ""))
            fila["codigo_contexto"] = str(hermano.get("codigo_contexto", ""))
            fila["distancia_km"] = str(hermano.get("distancia_km", ""))
            fila["duracion_min"] = str(hermano.get("duracion_min", ""))
            fila["proveedor_ruta"] = str(hermano.get("proveedor_ruta", ""))
            fila["estado_ruta"] = EstadoRuta.RUTA_CALCULADA.value
            fila["motivo_ruta"] = ""
            fila["estado_entrega"] = "NO_INTENTADO"
            if (
                str(fila.get("indicador_revision", "")).strip() == "OK"
                and str(fila.get("estado_documental", "")).strip() in ("", "OK")
            ):
                fila["estado_operacional"] = "OK"
            guias_actualizadas.append(guia)
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def _direcciones_documentales_compatibles(a: object, b: object) -> bool:
    """Misma dirección documental (variantes OCR/comuna repetida/O<->0), nunca
    por similitud libre: `direccion_confirmada_coincide` en ambos sentidos."""
    texto_a, texto_b = str(a or "").split(",", 1)[0].strip(), str(b or "").split(",", 1)[0].strip()
    if not texto_a or not texto_b:
        return False
    return direccion_confirmada_coincide(texto_a, texto_b) or direccion_confirmada_coincide(texto_b, texto_a)


def _destino_con_etiqueta_residual_convergencia(texto: object) -> bool:
    """Etiqueta completa del formulario, incluso compuesta sin espacios.

    Solo se usa en convergencia GPS historica; no altera la evidencia.
    Los limites de palabra evitan confundir una etiqueta con parte de una calle.
    """
    from atlas_core.extractor import (
        _ETIQUETAS_FILA_ENCABEZADO, _FRASE_DESPACHAR_A,
        _texto_simple, etiquetas_estructurales_documento,
    )

    valor = _texto_simple(str(texto or ""))
    etiquetas = (*etiquetas_estructurales_documento(), *_ETIQUETAS_FILA_ENCABEZADO, _FRASE_DESPACHAR_A)
    for etiqueta in etiquetas:
        partes = re.findall(r"[A-Z0-9]+", etiqueta)
        if not partes:
            continue
        patron = r"(?<!\w)" + r"[\s.]*".join(map(re.escape, partes)) + r"(?!\w)"
        for coincidencia in re.finditer(patron, valor):
            # CIUDAD tambien forma parte de nombres de calles legitimos.
            if etiqueta == "CIUDAD" and re.search(r"\b\d+\b", valor[coincidencia.end():]):
                continue
            return True
    return False


def revalidar_ruta_por_convergencia_gps_historica_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
    proveedor_rutas=None, perfil: str = "driving-hgv",
    servicio_telemetria: ServicioTelemetria | None = None, proveedor_nombre: str = "onelogis",
) -> dict[str, object]:
    """Bloque FINAL CORE V1 -- caso real 460807/472008 (obra ya
    CONFIRMADA "AUSIN SAN BERNARDO", dirección postal "INTERIOR NUEVA
    O1148 SAN BERNARDO" que ningún geocodificador indexa a nivel de
    número): cuando el destino no es geocodificable, el punto real de
    entrega puede seguir siendo derivable de evidencia GPS ya cacheada,
    SI converge entre entregas HISTÓRICAS independientes -- "una sola
    observación GPS aislada no basta" (Bloque C del bloque).

    Para cada `obra_destino` (identidad ya conocida, nunca se
    reinvestiga), calcula `punto_gps_destino` (recorrido de entrega
    seleccionado por telemetría YA CACHEADA -- `enriquecer_documento_
    con_telemetria`, `ProveedorTelemetriaSoloCache`, nunca red) para
    CADA fila de esa obra con patente/fecha/horas y telemetría cacheada
    -- resueltas o no, cualquier entrega histórica cuenta como
    evidencia. Si al menos DOS observaciones caen dentro de
    `MARGEN_MISMO_LUGAR_KM` (mismo criterio ya calibrado que usa Vía A
    para "mismo lugar"), ese punto convergente se acepta como PUNTO
    OPERACIONAL/RUTEABLE real -- nunca con una sola observación.

    Con el punto ya validado, calcula ruta real (ORS) SOLO para las
    filas de esa obra que siguen sin `RUTA_CALCULADA` -- nunca
    recalcula una fila ya resuelta por otra vía. Persiste también el
    punto en cualquier destino ya CONFIRMADO de esa misma obra sin
    coordenadas (`CatalogoDestinos.editar`, evidencia GPS -- nunca
    `CONFIRMACION_HUMANA`) para que futuras guías de la misma obra lo
    reutilicen directo, sin volver a calcular convergencia."""
    from atlas_core.catalogo_destinos import CatalogoDestinos, EstadoCalidadDestino
    from atlas_core.catalogo_obras_destinos import CatalogoObrasDestinos
    from atlas_core.catalogo_plantas import CatalogoPlantas
    from atlas_core.rutas.destino_entrega import MARGEN_MISMO_LUGAR_KM
    from atlas_core.rutas.geocerca import (
        coordenada_ruteo_planta, distancia_km_haversine, resolver_planta_por_posicion,
    )

    ruta = Path(ruta_dataset)
    from atlas_core.destino_operacional import identidades_destino_confirmado, tiene_destino_confirmado
    destinos_humanos = identidades_destino_confirmado(ruta.parent / "decisiones_aplicadas.json")
    carpeta = Path(carpeta_catalogos)
    if proveedor_rutas is None:
        # Bloque P0 AISLAMIENTO DE CACHÉ -- ver docstring de
        # `_proveedor_rutas_ors_predeterminado`.
        proveedor_rutas = _proveedor_rutas_ors_predeterminado(raiz_atlas=carpeta.parent)
    servicio = servicio_telemetria or ServicioTelemetria(
        ProveedorTelemetriaSoloCache(nombre=proveedor_nombre),
        RepositorioTelemetria(carpeta / "telemetria_cache.json"),
    )
    try:
        plantas_por_id = {p.planta_id: p for p in CatalogoPlantas(carpeta / "plantas.json").listar()}
    except (OSError, ValueError):
        plantas_por_id = {}

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        # Convergencia por OBRA + DIRECCIÓN documental compatible: una obra
        # puede tener varios destinos reales (caso Los Trapenses vs San
        # Damián, misma obra) -- el GPS de las entregas a una dirección
        # nunca ubica, rutea ni rellena otra dirección de la misma obra.
        filas_por_obra: dict[tuple[str, int], list[dict[str, str]]] = {}
        direcciones_por_obra: dict[str, list[str]] = {}
        for fila in (filas if guias_en_alcance(ruta) is None else _leer_filas(ruta, completas=True)):
            if tiene_destino_confirmado(fila, destinos_humanos):
                continue
            obra = normalizar_nombre_obra(str(fila.get("obra_destino", "")))
            direccion = str(fila.get("despachar_a_crudo", "")).strip()
            if not obra or not direccion or _destino_con_etiqueta_residual_convergencia(direccion):
                continue  # sin dirección no hay a qué atribuir un punto
            grupos = direcciones_por_obra.setdefault(obra, [])
            indice = next((i for i, representante in enumerate(grupos)
                           if _direcciones_documentales_compatibles(representante, direccion)), None)
            if indice is None:
                grupos.append(direccion)
                indice = len(grupos) - 1
            filas_por_obra.setdefault((obra, indice), []).append(fila)

        guias_actualizadas: list[str] = []
        destinos_aprendidos: list[str] = []
        for (obra_clave, indice_direccion), filas_obra in filas_por_obra.items():
            scope = guias_en_alcance(ruta)
            if scope is not None and not any(str(f.get('numero_guia','')).strip() in scope for f in filas_obra):
                continue
            direccion_grupo = direcciones_por_obra[obra_clave][indice_direccion]
            if len(filas_obra) < 2:
                continue  # nunca converge con una sola fila de esa obra/dirección
            puntos: list[tuple[dict[str, str], object]] = []
            for fila in filas_obra:
                patente = str(fila.get("patente_tracto", "")).strip().upper()
                if patente in ("", "NO ENCONTRADO"):
                    continue
                fecha_doc = _parsear_fecha_dd_mm_yyyy(fila.get("fecha"))
                if fecha_doc is None:
                    continue
                hora_entrada_dt = _combinar_fecha_hora(fecha_doc, fila.get("hora_entrada_aza"))
                hora_salida_dt = _combinar_fecha_hora(fecha_doc, fila.get("hora_salida_aza"))
                if hora_entrada_dt is None and hora_salida_dt is None:
                    continue
                if servicio.repositorio.buscar_viajes(
                    servicio.proveedor.nombre, patente, fecha_doc, fecha_doc
                ) is None:
                    continue  # sin trip cacheado -- nunca llama a la red aquí
                resultado_gps = enriquecer_documento_con_telemetria(
                    servicio=servicio, patente=patente, fecha=fecha_doc,
                    hora_entrada=hora_entrada_dt, hora_salida=hora_salida_dt,
                    plantas=list(plantas_por_id.values()),
                )
                punto = resultado_gps.punto_gps_destino
                if punto is not None and resolver_planta_por_posicion(
                    punto, plantas_por_id.values()
                ).motivo == "FUERA_DE_GEOCERCA":
                    puntos.append((fila, punto))

            if len(puntos) < 2:
                continue  # una sola observación GPS no basta
            base_fila, base_punto = puntos[0]
            convergentes = [
                punto for _fila, punto in puntos
                if distancia_km_haversine(base_punto, punto) <= MARGEN_MISMO_LUGAR_KM
            ]
            if len(convergentes) < 2:
                continue  # sin convergencia real -- se abstiene, nunca elige un punto aislado
            punto_convergente = base_punto

            for fila in filas_obra:
                if scope is not None:
                    fila = next((f for f in filas if f.get('archivo') == fila.get('archivo') and f.get('numero_guia') == fila.get('numero_guia')), None)
                    if fila is None: continue
                if str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value:
                    continue
                planta_id = str(fila.get("planta_origen_id", "")).strip()
                planta = plantas_por_id.get(planta_id)
                if planta is None:
                    continue
                # Mismo punto de partida que las demás vías de ruteo: el acceso
                # real de la planta (`punto_ruteo_*`), no su coordenada textual.
                # Caso real AZA COLINA: la textual queda a 18,5 km del recinto
                # (La Estera 525: 30,13 km en vez de 7,00 km).
                origen = coordenada_ruteo_planta(planta)
                if origen is None:
                    continue
                try:
                    resultado_ruta = proveedor_rutas.calcular_ruta(origen, punto_convergente, perfil)
                except (OSError, ValueError):
                    continue
                if resultado_ruta.estado != EstadoRuta.RUTA_CALCULADA:
                    continue
                fila["distancia_km"] = str(resultado_ruta.distancia_km)
                fila["duracion_min"] = str(resultado_ruta.duracion_estimada_min)
                fila["proveedor_ruta"] = proveedor_rutas.nombre
                fila["estado_ruta"] = EstadoRuta.RUTA_CALCULADA.value
                fila["motivo_ruta"] = ""
                despachar_a = str(fila.get("despachar_a_crudo", "")).strip()
                if despachar_a:
                    fila["direccion_entrega"] = despachar_a
                guias_actualizadas.append(str(fila.get("numero_guia", "")))

            # Aprendizaje -- persiste el punto convergente en cualquier
            # destino ya CONFIRMADO de esta obra que aún no tenga
            # coordenadas, para que futuras guías lo reutilicen directo.
            try:
                catalogo_obras = CatalogoObrasDestinos(
                    ruta=carpeta / "obras_destinos.json", ruta_clientes=carpeta / "clientes.json",
                    ruta_destinos=carpeta / "destinos_maestros.json",
                )
                obra_registro = next(
                    (o for o in catalogo_obras.listar_obras() if o.nombre_normalizado == obra_clave), None,
                )
                if obra_registro is not None:
                    catalogo_destinos = CatalogoDestinos(
                        carpeta / "destinos_maestros.json", ruta_clientes=carpeta / "clientes.json",
                    )
                    destino_ids = {
                        r.destino_id for r in catalogo_obras.listar_relaciones()
                        if r.obra_id == obra_registro.obra_id and r.estado == "CONFIRMADA"
                    }
                    for destino_id in destino_ids:
                        try:
                            destino = catalogo_destinos.obtener(destino_id)
                        except (OSError, ValueError):
                            continue
                        if (
                            destino.estado_calidad == EstadoCalidadDestino.CONFIRMADO.value
                            and destino.latitud is None and destino.longitud is None
                            # Sólo el destino de ESTA dirección; nunca otro de la misma obra.
                            and not _destino_con_etiqueta_residual_convergencia(destino.direccion)
                            and _direcciones_documentales_compatibles(destino.direccion, direccion_grupo)
                        ):
                            catalogo_destinos.editar(
                                destino_id, modificacion_manual=True,
                                latitud=punto_convergente.latitud, longitud=punto_convergente.longitud,
                            )
                            destinos_aprendidos.append(destino_id)
            except (OSError, ValueError):
                pass

        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"guias_actualizadas": guias_actualizadas, "destinos_aprendidos": destinos_aprendidos}


def _proveedor_rutas_ors_predeterminado(*, raiz_atlas: str | Path | None = None):
    """Bloque RESOLUCIÓN R16 -- proveedor principal por defecto para
    cualquier revalidación `_sin_ocr` que calcule ruta/geocodifique: ORS
    con caché de geocodificación real y filtro de país ya restringido a
    Chile (sin esto, la búsqueda queda sin restricción territorial,
    dejando competir candidatos de cualquier país contra los chilenos --
    causa raíz real del caso 472037, VICUÑA MACKENNA resuelto en Córdoba,
    Argentina). Extraído para que ningún llamador reconstruya este mismo
    proveedor por su cuenta.

    Bloque P0 AISLAMIENTO DE CACHÉ -- `raiz_atlas` (opcional) se reenvía
    tal cual a `RepositorioCacheGeocodificacion`: si el caller la conoce
    (todo revalidador `_sin_ocr` recibe `carpeta_catalogos`, y
    `carpeta_catalogos.parent` ES esa raíz por el mismo contrato que ya
    usa `cargar_base_geografica_local_ine`), el caché queda bajo ESA
    raíz -- nunca autodetecta G:\\ real mientras se entregue. `None`
    (ningún caller la pasa hoy salvo los ya migrados) conserva el
    comportamiento productivo de siempre."""
    from atlas_core.procesamiento_masivo import PAIS_OPERACION_PREDETERMINADO
    from atlas_core.rutas.cache_geocodificacion import (
        ProveedorRutasConCacheGeocodificacion,
        RepositorioCacheGeocodificacion,
    )
    from atlas_core.rutas.openrouteservice import OpenRouteService

    return ProveedorRutasConCacheGeocodificacion(
        OpenRouteService(pais=PAIS_OPERACION_PREDETERMINADO),
        RepositorioCacheGeocodificacion(raiz_atlas=raiz_atlas),
    )


def _proveedor_rutas_fallback_predeterminado(*, raiz_atlas: str | Path | None = None):
    """Bloque B1 OBSERVADOR + FALLBACK GEOGRÁFICO -- geocodificador de
    RESPALDO estructurado (Nominatim/OSM, sin credencial, misma caché de
    geocodificación -- nunca paga dos veces la misma consulta), sólo
    consultado por `resolver_destino_entrega` cuando el principal (ORS)
    deja una ambigüedad sin resolver ("sólo si A falla", Bloque J).
    Extraído para que ningún llamador reconstruya este mismo proveedor
    por su cuenta.

    `raiz_atlas` (Bloque P0 AISLAMIENTO DE CACHÉ): mismo criterio que
    `_proveedor_rutas_ors_predeterminado` -- ver ese docstring."""
    from atlas_core.procesamiento_masivo import PAIS_OPERACION_PREDETERMINADO
    from atlas_core.rutas.cache_geocodificacion import (
        ProveedorRutasConCacheGeocodificacion,
        RepositorioCacheGeocodificacion,
    )
    from atlas_core.rutas.nominatim import NominatimGeocoder

    return ProveedorRutasConCacheGeocodificacion(
        NominatimGeocoder(pais=PAIS_OPERACION_PREDETERMINADO),
        RepositorioCacheGeocodificacion(raiz_atlas=raiz_atlas),
    )


def _comunas_humanas_vigentes_por_guia(ruta_ledger: Path, filas: list[dict[str, str]]) -> dict[str, str]:
    """Bloque COMUNA DOCUMENTAL EN LA RESOLUCIÓN -- caso real 475208/475209:
    la comuna que un humano registró con REGISTRAR_DIRECCION
    (`comuna_manual`) sólo llegaba al intento inline de esa misma decisión;
    los reintentos posteriores ya no la tenían. Se relee del ledger: la
    aplicación MÁS RECIENTE por (guía, transporte), y sólo si su
    `direccion_manual` sigue siendo el `despachar_a_crudo` vigente de la
    fila (si la dirección cambió después, esa comuna ya no acompaña)."""
    try:
        ledger = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    vigentes: dict[tuple[str, str], dict[str, object]] = {}
    for aplicacion in ledger.get("aplicaciones", []) or []:
        if aplicacion.get("tipo") != "DESTINO_NO_RESUELTO" or aplicacion.get("accion") != "REGISTRAR_DIRECCION":
            continue
        documento = aplicacion.get("documento") or {}
        clave = (str(documento.get("numero_guia", "")).strip(), str(documento.get("numero_transporte", "")).strip())
        if all(clave):
            vigentes[clave] = aplicacion
    salida: dict[str, str] = {}
    for fila in filas:
        guia = str(fila.get("numero_guia", "")).strip()
        aplicacion = vigentes.get((guia, str(fila.get("numero_transporte", "")).strip()))
        if aplicacion is None:
            continue
        direccion = " ".join(str(aplicacion.get("direccion_manual") or "").split()).casefold()
        comuna = str(aplicacion.get("comuna_manual") or "").strip()
        if comuna and direccion and direccion == " ".join(str(fila.get("despachar_a_crudo", "")).split()).casefold():
            salida[guia] = comuna
    return salida


def revalidar_ruta_sin_destino_calculado_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
    proveedor_rutas=None, perfil: str = "driving-hgv",
    proveedor_rutas_fallback=None,
    guias_objetivo: set[str] | None = None,
    comuna_manual_por_guia: dict[str, str] | None = None,
    guias_excluir_reintento: set[str] | None = None,
) -> dict[str, object]:
    """Bloque H (R4.10) -- para filas con planta de origen y
    `despachar_a_crudo` YA persistidos (documento ya procesado, sin OCR
    aquí) pero sin ruta calculada, reintenta geocodificación/ruta con las
    reglas ya corregidas (`resolver_destino_entrega_validado`, vía
    `calcular_ruta_con_planta_conocida`) -- nunca vuelve a leer el
    documento, pero SÍ puede consultar el proveedor de geocodificación/
    rutas real: con caché (una dirección ya geocodificada, como en el
    caso real que motivó esto, no vuelve a pagar la consulta).

    Caso real 464991: DESPACHAR A menciona "PROVIDENCIA" Y "SANTIAGO" --
    dos comunas reales en el mismo texto (ver
    `_comuna_documental_inequivoca`) -- así que la comuna documental es
    ambigua y nunca contradice nada; el candidato geocodificado
    (confianza 1.0, "Avenida Providencia, Santiago, RM, Chile") ya era
    válido, sólo que el código anterior lo rechazaba por error (comparaba
    contra la primera comuna mencionada, "Providencia", sin considerar la
    ambigüedad). Corregido ese error, la ruta sí puede calcularse.

    Ejecutar DESPUÉS de `revalidar_destino_contra_comuna_documental_sin_ocr`
    (que ya retira cualquier destino degradado/absurdo persistido): filas
    con un motivo de rechazo real (comuna inequívocamente contradicha,
    resultado demasiado genérico, múltiples ubicaciones dispersas, origen
    no determinado) vuelven a fallar exactamente igual y quedan intactas
    -- nunca inventa, nunca fuerza un resultado. `proveedor_rutas=None`
    (por defecto) usa `OpenRouteService` + caché de geocodificación real,
    igual que el pipeline en vivo -- inyectable para tests.

    `comuna_manual_por_guia` (Bloque REGISTRO_DIRECCION CONTEXTO, opcional
    -- caso real 472640): `{numero_guia: comuna}` -- una comuna que un
    humano acaba de escribir explícitamente (campo separado "Comuna/
    localidad", nunca incrustada en `despachar_a_crudo`) para ESA guía
    concreta, con prioridad sobre la resolución automática (ver
    `resolver_comuna_territorial_conocida`). Para cualquier fila sin
    entrada aquí (la inmensa mayoría, incluida toda revalidación masiva
    sin decisión humana de por medio), la comuna se resuelve solo, en
    orden: destino ya CONFIRMADO para la misma obra documental, o mención
    inequívoca en el nombre de la obra -- nunca obliga al humano a
    escribirla si Atlas ya la conoce por evidencia confiable.

    Bloque R9 -- caso real 472044: `estado_ruta` había quedado en
    `PROVEEDOR_NO_DISPONIBLE` (el proveedor externo falló durante el
    procesamiento original) y, al reintentar aquí, el proveedor SÍ
    respondía pero con confianza insuficiente (un resultado real, no una
    falla técnica). Antes de este bloque la fila quedaba con el motivo
    técnico viejo, aunque la causa real ya hubiera cambiado -- confundía
    "proveedor caído" con "evidencia insuficiente" (exactamente lo que
    Bloque 6.3/R7 exige distinguir). Ahora, si el motivo YA persistido es
    una falla puramente técnica conocida (`MOTIVOS_RUTA_TECNICOS_NO_
    ELEGIBLES`, mismo catálogo que ya usa `atlas_ia.registro_problemas`
    para B1) y el reintento no llega a `RUTA_CALCULADA`, se actualiza
    igual el motivo al resultado FRESCO del reintento -- nunca se inventa
    una ruta, sólo se corrige la etiqueta para que diga la verdad
    vigente. Un motivo de rechazo YA basado en evidencia real (comuna
    contradicha, genérico, disperso) nunca se reintenta ni se reescribe
    aquí -- es estable por diseño, no ruido técnico.

    `guias_excluir_reintento` (Bloque CIERRE DE ORQUESTACIÓN, opcional --
    caso real Uruguay 15/Puerta del Sol 83): guías que YA tuvieron un
    intento genuino de esta misma revalidación -- con la misma planta,
    el mismo `despachar_a_crudo` y el mismo proveedor -- unos instantes
    antes, dentro de la MISMA transacción (`aplicar_decision_obra`
    escribió la dirección y llamó esta función directamente ANTES de
    que `revalidar_y_regenerar_reporte` la vuelva a invocar sobre todo
    el dataset). Reintentar de inmediato, sin evidencia nueva, no es
    idempotente: `comuna_territorial_conocida` puede cambiar entre
    ambos intentos (esta misma decisión pudo confirmar un destino de
    catálogo para la obra, lo que sesga la consulta de geocodificación
    de forma distinta la segunda vez) y silenciosamente reemplazar un
    rechazo ya definitivo (`direccion_entrega=""`, Bloque F) por un
    resultado distinto. Nunca se excluye una guía que NO tuvo ese
    primer intento real (p. ej. porque `planta_origen_id` seguía vacío
    en ese momento) -- ésas sí deben tener su primera oportunidad real
    aquí, típicamente porque el origen se acaba de resolver en la misma
    pasada."""
    from atlas_core.catalogo_destinos import CatalogoDestinos, EstadoCalidadDestino
    from atlas_core.catalogo_plantas import CatalogoPlantas
    from atlas_core.rutas.destino_entrega import (
        METODO_CANDIDATOS_CONTRADICEN_DOCUMENTO,
        calcular_ruta_con_planta_conocida,
        comuna_territorial_desde_evidencia,
        resolver_comuna_territorial_conocida,
        textos_documentales_destino,
    )

    comuna_manual_por_guia = comuna_manual_por_guia or {}
    guias_excluir_reintento = guias_excluir_reintento or set()

    ruta = Path(ruta_dataset)
    carpeta = Path(carpeta_catalogos)
    if proveedor_rutas is None:
        proveedor_rutas = _proveedor_rutas_ors_predeterminado(raiz_atlas=carpeta.parent)
    if proveedor_rutas_fallback is None:
        proveedor_rutas_fallback = _proveedor_rutas_fallback_predeterminado(raiz_atlas=carpeta.parent)
    try:
        destinos_confirmados = [
            d for d in CatalogoDestinos(
                carpeta / "destinos_maestros.json", ruta_clientes=carpeta / "clientes.json",
            ).listar()
            if d.estado_calidad == EstadoCalidadDestino.CONFIRMADO.value
        ]
    except (OSError, ValueError):
        destinos_confirmados = []
    try:
        plantas_por_id = {p.planta_id: p for p in CatalogoPlantas(carpeta / "plantas.json").listar()}
    except (OSError, ValueError):
        plantas_por_id = {}

    # GEOGRAFÍA 2C.5 -- base territorial local INE (v3) como evidencia
    # geográfica adicional. `None` si no está provisionada / es esquema
    # incompatible / está vacía: la revalidación sigue idéntica a antes,
    # nunca bloquea. Se resuelve UNA vez por corrida (no por fila).
    from atlas_core.geografia.base_local import cargar_base_geografica_local_ine
    base_geografica_local_ine = cargar_base_geografica_local_ine(raiz=carpeta.parent)

    from atlas_core.atlas_ia.registro_problemas import (
        MOTIVOS_RUTA_TECNICOS_NO_ELEGIBLES,
        motivo_ruta_base,
    )
    from atlas_core.decisiones_pendientes import _MOTIVOS_FALLO_TRANSITORIO, resumen_hallazgo_b1

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        # La comuna humana del ledger acompaña también a los reintentos; la
        # que entrega el llamador (intento inline de la decisión) manda.
        comuna_manual_por_guia = {
            **_comunas_humanas_vigentes_por_guia(ruta.parent / "decisiones_aplicadas.json", filas),
            **comuna_manual_por_guia,
        }
        guias_actualizadas: list[str] = []
        # Bloque P0 EVITAR SEGUNDO INTENTO -- caso real 473545: a
        # diferencia de `guias_actualizadas` (sólo guías cuyo resultado
        # PERSISTIDO cambió), esta lista registra CUALQUIER guía para la
        # que se llegó a invocar realmente `calcular_ruta_con_planta_
        # conocida` (consulta externa real, incluso si terminó en
        # RESULTADO_AMBIGUO/fallo/excepción -- la llamada externa YA se
        # pagó) -- nunca las que se saltaron por los guards de arriba
        # (`guias_excluir_reintento`, sin planta/despachar_a, etc.). El
        # caller (`aplicar_decision_obra`, intento inline) la usa para
        # que el mismo lote sepa qué guía NO debe volver a intentarse en
        # la batería diferida -- ver `TIPOS_ELEGIBLES_DIFERIR_
        # REVALIDACION_GLOBAL` en `aplicacion_decisiones.py`.
        guias_intentadas: list[str] = []
        from atlas_core.destino_operacional import identidades_destino_confirmado, tiene_destino_confirmado
        destinos_humanos = identidades_destino_confirmado(ruta.parent / "decisiones_aplicadas.json")
        for fila in filas:
            if guias_objetivo is not None and str(fila.get("numero_guia", "")).strip() not in guias_objetivo:
                continue
            # Su ruta se calcula al confirmar el destino operacional, nunca
            # desde el destino documental que la decisión reemplazó.
            if tiene_destino_confirmado(fila, destinos_humanos):
                continue
            if str(fila.get("numero_guia", "")).strip() in guias_excluir_reintento:
                continue
            if str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value:
                continue
            despachar_a = str(fila.get("despachar_a_crudo", "")).strip()
            planta_id = str(fila.get("planta_origen_id", "")).strip()
            if not despachar_a or not planta_id:
                continue
            planta = plantas_por_id.get(planta_id)
            if planta is None:
                continue
            motivo_previo_crudo = str(fila.get("motivo_ruta", "")).strip()
            # Casos 482909/483208/483223: "GEOCODIFICACION_SIN_CREDENCIAL" (con
            # prefijo) no estaba en el catálogo técnico y quedaba congelado
            # aunque ORS ya respondiera. Todo fallo transitorio del proveedor
            # (misma clasificación que la cola técnica) es reemplazable.
            motivo_previo_tecnico = (
                motivo_ruta_base(motivo_previo_crudo) in MOTIVOS_RUTA_TECNICOS_NO_ELEGIBLES
                or motivo_ruta_base(motivo_previo_crudo) in _MOTIVOS_FALLO_TRANSITORIO
            )
            # Bloque LOGÍSTICA L1 -- caso real (460807/472008/472018/
            # 472037/472073/472099/472163): `motivo_ruta` había quedado
            # en blanco (reset por un intento anterior -- p. ej.
            # REGISTRAR_DIRECCION, ver `aplicar_decision_obra` -- que
            # nunca llegó a persistir un motivo fresco si el reintento
            # fallaba). Un motivo en blanco NUNCA es una causa estable
            # basada en evidencia real (a diferencia de un rechazo ya
            # explicado) -- "Atlas no sabe por qué" no es lo mismo que
            # "Atlas ya investigó y rechazó por evidencia real". Se
            # trata igual que un motivo técnico obsoleto: el resultado
            # FRESCO del reintento (sea cual sea) se registra siempre,
            # nunca se deja un "No disponible" silencioso.
            motivo_previo_sin_causa = not motivo_previo_crudo
            # Bloque TERRITORIAL T1 -- caso real 472037 (VICUÑA MACKENNA):
            # `GEOCODIFICACION_CONTRADICE_COMUNA_DOCUMENTAL` no es una
            # respuesta externa del proveedor -- es la comparación
            # TERRITORIAL propia de Atlas (`_comuna_documental_
            # inequivoca`/`_comunas_territorialmente_compatibles`), que
            # este mismo bloque acaba de corregir (nombres compuestos de
            # calle, jerarquía Santiago/comuna). Un rechazo con esta causa
            # exacta merece un reintento con la lógica FRESCA, a
            # diferencia de un rechazo por evidencia real e inmutable
            # (comuna genuinamente distinta, SIN_ACCESO_VIAL) -- reintentar
            # una contradicción real de todas formas da el mismo resultado
            # (nunca se afloja la protección), sólo cuesta una consulta
            # más, ya cacheada.
            #
            # Bloque RESOLUCIÓN R19 -- mismo criterio, extendido a
            # `GEOCODIFICACION_FUERA_DE_CHILE` (Bloque TERRITORIAL T1):
            # también es una verificación propia de Atlas (`region_valida`
            # contra el candidato del proveedor), no evidencia externa
            # inmutable. Caso real 472037: antes de este bloque, el
            # proveedor construía la consulta SIN restricción de país
            # (Bloque RESOLUCIÓN R16 lo corrigió, `pais=CL`), así que la
            # fila quedó persistida con "GEOCODIFICACION_FUERA_DE_CHILE:
            # Cordoba" -- un candidato que, reintentado con la consulta ya
            # restringida a Chile, ya NO vuelve a aparecer. Sin esta
            # extensión, esa fila quedaba con una causa obsoleta/engañosa
            # para siempre (la reconciliación automática nunca la
            # reintentaba).
            # Bloque CONVERGENCIA POST LOTE 2 -- casos reales 464265/
            # 464367: `DESTINO_REVISAR` (`derivar_estado_ruta_tras_cambio_
            # origen`) es, por diseño de esa misma función, un rótulo
            # genérico sin diagnóstico técnico reconstruible -- "Atlas no
            # sabe todavía por qué", exactamente el mismo caso que
            # `motivo_previo_sin_causa` ya trata como reevaluable, nunca
            # una causa estable basada en evidencia real. Sin esto, un
            # origen que se resuelve DESPUÉS del intento inicial de ruta
            # dejaba esta etiqueta genérica congelada para siempre, aunque
            # el reintento aquí mismo sí calculara el motivo técnico real
            # (p. ej. `GEOCODIFICACION_DIRECCION_NO_ENCONTRADA`).
            motivo_previo_reevaluable = motivo_ruta_base(motivo_previo_crudo) in (
                "GEOCODIFICACION_CONTRADICE_COMUNA_DOCUMENTAL", "GEOCODIFICACION_FUERA_DE_CHILE",
                "DESTINO_REVISAR",
            )
            # Bloque VALIDACIÓN TERRITORIAL T2 -- caso real 472037: B1 ya
            # investigó y dejó evidencia PERSISTIDA (`resultado_atlas_ia_
            # json`, misma fuente de verdad que usa `decisiones_pendientes.
            # resumen_hallazgo_b1`, nunca una llamada nueva) -- se lee aquí
            # para que la Vía C del fallback estructurado pueda corroborar
            # un candidato contra una mención territorial de nivel ciudad
            # ("Santiago") cuando el destino confirmado no trae comuna
            # propia. Texto compacto (explicación + resumen de evidencia),
            # nunca un dump de la fila completa.
            hallazgo_b1 = resumen_hallazgo_b1(fila, dominio="DESTINO", campo="despachar_a_crudo")
            contexto_evidencia_b1 = " ".join(
                str(hallazgo_b1.get(clave, "")) for clave in ("b1_resumen_hallazgo", "b1_evidencia_resumida")
            ) if hallazgo_b1 else ""
            obra_documental = str(fila.get("obra_destino", ""))
            # Bloque REGISTRO_DIRECCION CONTEXTO -- caso real 472640: una
            # comuna manual explícita para ESTA guía (campo separado,
            # nunca incrustada en `despachar_a_crudo`) tiene prioridad;
            # sin ella, se intenta resolver sola (destino CONFIRMADO
            # previo de la misma obra, o mención inequívoca en el nombre
            # de obra) -- nunca pide al humano algo que Atlas ya sabe.
            textos_destino = textos_documentales_destino(fila)
            comuna_confirmada_humano = str(
                comuna_manual_por_guia.get(str(fila.get("numero_guia", "")).strip(), "")
            ).strip()
            comuna_registrada_por_humano = comuna_confirmada_humano
            # Una variante mal escrita de la comuna humana nunca desplaza a
            # la comuna válida que el propio documento trae.
            comuna_confirmada_humano = (
                comuna_territorial_desde_evidencia(comuna_confirmada_humano, textos_destino)
                or comuna_confirmada_humano
            )
            comuna_conocida = comuna_confirmada_humano
            if not comuna_conocida:
                comuna_conocida = resolver_comuna_territorial_conocida(
                    obra_canonica=obra_documental,
                    catalogo_obras_ruta=carpeta / "obras_destinos.json",
                    catalogo_clientes_ruta=carpeta / "clientes.json",
                    catalogo_destinos_ruta=carpeta / "destinos_maestros.json",
                    textos_evidencia=textos_destino,
                )
            guias_intentadas.append(str(fila.get("numero_guia", "")))
            try:
                resultado = calcular_ruta_con_planta_conocida(
                    planta=planta, despachar_a_crudo=despachar_a, proveedor_rutas=proveedor_rutas,
                    origen_determinado_por=str(fila.get("origen_determinado_por", "")),
                    evidencia_origen=str(fila.get("evidencia_origen", "")),
                    perfil=perfil, destinos_confirmados=destinos_confirmados,
                    proveedor_geocodificacion_fallback=proveedor_rutas_fallback,
                    contexto_evidencia_b1=contexto_evidencia_b1,
                    contexto_obra=obra_documental,
                    comuna_territorial_conocida=comuna_conocida,
                    # Sólo la comuna que un HUMANO escribió explícitamente
                    # es un gate DURO contra un candidato que la contradiga
                    # (ver `resolver_destino_entrega_validado`); la comuna
                    # auto-resuelta del nombre de obra sólo sesga la query.
                    comuna_confirmada_humano=comuna_confirmada_humano,
                    base_geografica_local=base_geografica_local_ine,
                    plantas_conocidas=tuple(plantas_por_id.values()),
                )
            except (OSError, ValueError):
                continue
            if resultado.estado_ruta != EstadoRuta.RUTA_CALCULADA.value:
                # Bloque R9 -- sigue sin resolver con evidencia suficiente
                # -- nunca inventa. Pero si el motivo YA persistido era
                # una falla puramente técnica (proveedor caído/sin
                # credencial/etc.) y el reintento sí llegó a una
                # respuesta real (aunque rechazada), esa etiqueta técnica
                # quedó obsoleta -- se corrige para que nunca se confunda
                # "proveedor no disponible" con "evidencia insuficiente".
                # Un rechazo YA basado en evidencia real nunca se toca.
                #
                # Bloque CONFIRMACIÓN D2 -- una única excepción, estrecha
                # a propósito (nunca se agregó `MULTIPLES_UBICACIONES_
                # DISPERSAS` al conjunto general de arriba: ese motivo
                # sigue siendo estable frente a cualquier reintento que
                # simplemente vuelva a fallar distinto, ver `test_
                # motivo_de_evidencia_externa_inmutable_nunca_se_
                # reescribe`). Caso real 472037: Javier confirmó la
                # dirección en Revisión de Atlas DESPUÉS de que esta
                # función ya había persistido `MULTIPLES_UBICACIONES_
                # DISPERSAS` -- el catálogo confirmado no existía todavía
                # en ese reintento. La ÚNICA transición que se acepta aquí
                # es exactamente esa: de `MULTIPLES_UBICACIONES_DISPERSAS`
                # a `COORDENADA_NO_CONFIRMADA` (`resolver_destino_entrega`
                # sólo produce ese motivo cuando encuentra, en el
                # catálogo, un destino CONFIRMADO cuya dirección coincide
                # textualmente -- evidencia real de una decisión humana,
                # nunca una respuesta distinta del proveedor por azar).
                identidad_recien_confirmada = (
                    motivo_ruta_base(motivo_previo_crudo) == "MULTIPLES_UBICACIONES_DISPERSAS"
                    and motivo_ruta_base(resultado.motivo_ruta or "") == "COORDENADA_NO_CONFIRMADA"
                )
                # Bloque COMUNA DOCUMENTAL EN LA RESOLUCIÓN -- caso real
                # 475208/475209: la "dispersión" persistida estaba hecha de
                # candidatos que contradicen la comuna/calle/número del
                # documento. Sólo cuando la resolución fresca lo demuestra
                # explícitamente (`metodo_confirmacion_destino`) se reemplaza
                # el motivo; un reintento que simplemente falla distinto
                # sigue sin tocarlo.
                dispersion_contradice_documento = (
                    motivo_ruta_base(motivo_previo_crudo) == "MULTIPLES_UBICACIONES_DISPERSAS"
                    and resultado.metodo_confirmacion_destino == METODO_CANDIDATOS_CONTRADICEN_DOCUMENTO
                )
                if (
                    motivo_previo_tecnico or motivo_previo_sin_causa
                    or motivo_previo_reevaluable or identidad_recien_confirmada
                    or dispersion_contradice_documento
                ) and resultado.motivo_ruta:
                    motivo_nuevo = motivo_ruta_base(resultado.motivo_ruta)
                    if (
                        motivo_previo_sin_causa
                        or motivo_nuevo != motivo_ruta_base(motivo_previo_crudo)
                    ):
                        fila["estado_ruta"] = resultado.estado_ruta
                        fila["motivo_ruta"] = resultado.motivo_ruta
                        # Un reintento que vuelve a fallar por una causa
                        # transitoria (sin credencial/conexión, cuota...) sin
                        # dirección geocodificada nueva no es evidencia contra
                        # la resolución territorial ya persistida: se corrige
                        # sólo la etiqueta. Caso real 482995: la homologación
                        # de su rampla reintentaba la ruta sin credencial y
                        # vaciaba GALVARINO 8501 QUILICURA, comuna, región y
                        # códigos territoriales.
                        if (
                            motivo_nuevo in _MOTIVOS_FALLO_TRANSITORIO
                            and not resultado.direccion_entrega_geocodificada
                        ):
                            guias_actualizadas.append(str(fila.get("numero_guia", "")))
                            continue
                        # Bloque CONFIRMACIÓN D2 -- caso real 472044
                        # (PUERTA DEL SOL 83 LAS CONDES): estas tres
                        # columnas quedaban SIN TOCAR en esta rama (sólo
                        # se escribían en el camino RUTA_CALCULADA, más
                        # abajo) -- un valor DEGRADADO que quedó
                        # persistido en un intento anterior (p. ej. "Las
                        # Condes, RM, Chile", de antes del fix de Bloque F
                        # que ya impide que un candidato descartado se
                        # exponga como destino operacional) sobrevivía
                        # para siempre a cualquier reintento posterior,
                        # incluida una confirmación humana nueva -- porque
                        # `calcular_ruta_con_planta_conocida` YA calcula
                        # el valor fresco correcto (vacío cuando el
                        # candidato no queda resuelto, per Bloque F;
                        # `_etiqueta_geocodificada_o_texto_documental`
                        # cuando sí), pero nadie lo escribía aquí. Se
                        # sincroniza siempre que se reescribe el motivo --
                        # mismos tres campos que ya escribe la rama
                        # RUTA_CALCULADA, nunca inventa nada nuevo.
                        fila["direccion_entrega"] = resultado.direccion_entrega_geocodificada
                        # Una comuna registrada por un humano nunca se borra
                        # porque el destino siga sin resolverse.
                        fila["localidad_entrega"] = resultado.localidad_entrega or comuna_registrada_por_humano
                        fila["region_entrega"] = resultado.region_entrega
                        fila["codigo_pais"] = resultado.codigo_pais
                        fila["codigo_unidad"] = resultado.codigo_unidad
                        fila["codigo_contexto"] = resultado.codigo_contexto
                        guias_actualizadas.append(str(fila.get("numero_guia", "")))
                continue
            fila["direccion_entrega"] = resultado.direccion_entrega_geocodificada
            fila["localidad_entrega"] = resultado.localidad_entrega
            fila["region_entrega"] = resultado.region_entrega
            fila["codigo_pais"] = resultado.codigo_pais
            fila["codigo_unidad"] = resultado.codigo_unidad
            fila["codigo_contexto"] = resultado.codigo_contexto
            fila["distancia_km"] = resultado.distancia_km
            fila["duracion_min"] = resultado.duracion_min
            fila["proveedor_ruta"] = resultado.proveedor_ruta
            fila["estado_ruta"] = resultado.estado_ruta
            fila["motivo_ruta"] = ""
            # La ruta recuperada completa la dependencia operacional. Si
            # el documento ya estaba sano, no debe sobrevivir la bandera
            # derivada REQUIERE_REVISION que originó el pendiente técnico.
            if (
                str(fila.get("indicador_revision", "")).strip() == "OK"
                and str(fila.get("estado_documental", "")).strip() in ("", "OK")
            ):
                fila["estado_operacional"] = "OK"
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {
        "filas_totales": len(filas), "guias_actualizadas": guias_actualizadas,
        "guias_intentadas": guias_intentadas,
    }


def _guias_con_decision_humana_de_destino(ruta_ledger: Path) -> set[str] | None:
    """Guías cuyo destino ya decidió una persona (ledger): `DESTINO_*` o
    corrección documental del operador. `None` si el ledger existe pero no
    se puede leer -- quien llama se abstiene, nunca asume que no hay
    decisión humana."""
    if not ruta_ledger.is_file():
        return set()
    try:
        aplicaciones = json.loads(ruta_ledger.read_text(encoding="utf-8")).get("aplicaciones", [])
    except (OSError, ValueError, AttributeError):
        return None
    return {
        str((aplicacion.get("documento") or {}).get("numero_guia", "")).strip()
        for aplicacion in aplicaciones
        if isinstance(aplicacion, Mapping)
        and (
            str(aplicacion.get("tipo", "")).startswith("DESTINO_")
            or aplicacion.get("tipo") == "CORRECCION_DOCUMENTAL_OPERADOR"
        )
    }


def _destinos_confirmados_coincidentes(catalogo_obras, fila: Mapping[str, object]) -> list | None:
    """Destinos CONFIRMADOS de la obra de la fila (sin texto degradado) que
    corroboran su `despachar_a_crudo`. `None` si la fila no tiene con qué
    consultar o la obra no tiene ninguno."""
    from atlas_core.rutas.destino_entrega import texto_destino_degradado

    despachar_a = str(fila.get("despachar_a_crudo", "")).strip()
    obra_documental = str(fila.get("obra_destino", "")).strip()
    if not despachar_a or not obra_documental:
        return None
    try:
        destinos = catalogo_obras.listar_destinos_confirmados_para_obra(nombre_obra=obra_documental)
    except (OSError, ValueError):
        return None
    destinos = [d for d in destinos if not texto_destino_degradado(d.direccion or "")]
    if not destinos:
        return None
    texto_documental = normalizar_nombre_destino(despachar_a)
    return consolidar_destinos_equivalentes([
        destino for destino in destinos
        if (calle := normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion)))
        and direccion_confirmada_coincide(calle, texto_documental, comuna_confirmada=destino.comuna)
    ])


def _ruta_calculada_reanclable(fila: Mapping[str, object], candidatos: list | None, *, solo_b_ocho: bool) -> bool:
    """Caso real 475176: una ruta YA calculada sólo se re-ancla cuando el
    texto documental corresponde a UN único destino confirmado
    exclusivamente por la tolerancia de numeración OCR (esa ruta partió de
    un número corrupto, no de la entidad conocida) y la fila todavía no
    muestra ese destino canónico."""
    if not candidatos or len(candidatos) != 1:
        return False
    destino = candidatos[0]
    coincide = coincide_solo_por_numeracion_b_ocho if solo_b_ocho else coincide_solo_por_numeracion_ocr
    return (
        coincide(
            calle_de_direccion_catalogo(destino.direccion), str(fila.get("despachar_a_crudo", "")),
            comuna_confirmada=destino.comuna,
        )
        and str(fila.get("direccion_entrega", "")).strip() != destino.direccion
    )


def guias_ruta_calculada_reanclables_por_numeracion_b_ocho(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path, ruta_ledger: str | Path | None = None,
) -> list[str]:
    """Selección read-only (sin red) para la reconciliación automática: filas
    `RUTA_CALCULADA` cuyo destino confirmado se determina SÓLO por la regla
    B->8 (caso 475176), sin decisión humana de destino en el ledger. Es la
    cola focal que se suma a `revalidar_ruta_con_destino_confirmado_en_
    catalogo_sin_ocr`; ninguna otra ruta calculada se reconsidera."""
    ruta = Path(ruta_dataset)
    carpeta = Path(carpeta_catalogos)
    humanas = _guias_con_decision_humana_de_destino(
        Path(ruta_ledger) if ruta_ledger is not None else ruta.parent / "decisiones_aplicadas.json"
    )
    if humanas is None:
        return []
    try:
        catalogo_obras = CatalogoObrasDestinos(
            ruta=carpeta / "obras_destinos.json", ruta_clientes=carpeta / "clientes.json",
            ruta_destinos=carpeta / "destinos_maestros.json",
        )
        filas = _leer_filas(ruta)
    except (OSError, ValueError):
        return []
    return [
        numero_guia for fila in filas
        if str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value
        and tiene_numeracion_b_inicial(str(fila.get("despachar_a_crudo", "")))
        and (numero_guia := str(fila.get("numero_guia", "")).strip())
        and numero_guia not in humanas
        and _ruta_calculada_reanclable(
            fila, _destinos_confirmados_coincidentes(catalogo_obras, fila), solo_b_ocho=True,
        )
    ]


def revalidar_ruta_con_destino_confirmado_en_catalogo_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
    proveedor_rutas=None, perfil: str = "driving-hgv",
    proveedor_rutas_fallback=None,
    guias_objetivo: set[str] | None = None,
    guias_excluir_reintento: set[str] | None = None,
    solo_con_coordenadas: bool = False,
) -> dict[str, object]:
    """Bloque CIERRE REAL DE CONVERGENCIA DE DESTINOS -- causa raíz real
    (464588): `destinos_confirmados` (parámetro ya existente en
    `resolver_destino_entrega`) sólo se usa para CORROBORAR un candidato
    que el proveedor de geocodificación YA devolvió -- nunca como fuente
    autoritativa que reemplace la geocodificación cuando el proveedor
    directamente falla (0 candidatos, o ninguno cae cerca del punto ya
    confirmado). Un destino con coordenadas ya CONFIRMADAS por Javier
    (`CatalogoObrasDestinos.listar_destinos_confirmados_para_obra`) es
    evidencia MÁS fuerte que cualquier geocodificación fresca -- "¿es
    correcta esta dirección?" ya tiene respuesta humana (mismo principio
    que Bloque R13/R18 en `decisiones_pendientes.py`, que sólo retira la
    PREGUNTA; esta función completa la mitad que faltaba, la RUTA).

    Regla (idéntica a la pedida: "obra/destino inequívocamente
    identificado + dirección canónica confirmada en catálogo + sin
    evidencia nueva contradictoria"):
    1. La obra documental de la fila resuelve, en catálogo, a un destino
       CONFIRMADO cuya calle aparece literalmente (normalizada, nunca
       fuzzy) en el propio `despachar_a_crudo` -- exactamente el mismo
       chequeo ya usado por R13/R18 para suprimir la pregunta. Si NINGÚN
       destino confirmado de esa obra corrobora el texto documental
       (existiendo al menos uno), es una posible CONTRADICCIÓN real (la
       guía podría estar despachando a un destino distinto del ya
       confirmado) -- nunca se oculta: se marca con un motivo técnico
       propio, para investigar/clasificar, en vez de aplicar cualquier
       cosa a ciegas. Si corroboran DOS O MÁS (ambigüedad real), se
       abstiene igual -- nunca "el primero".
    2. Con exactamente un destino confirmado corroborado: si ya tiene
       coordenadas propias (confirmación humana previa con lat/lon reales
       -- caso 464588), se calcula la ruta DIRECTO desde esas coordenadas,
       sin volver a geocodificar nada. Si el destino confirmado NO tiene
       coordenadas propias (su "confirmación" nunca llegó a geocodificar
       -- casos reales 464395/464740, donde la dirección canónica es
       idéntica al texto que ya fallaba), se reintenta geocodificar esa
       MISMA dirección canónica -- nunca inventa coordenadas: si el
       proveedor real sigue sin poder ubicarla, la fila queda intacta
       (sigue técnica, con su motivo real ya correcto).

    `despachar_a_crudo` NUNCA se sobrescribe aquí -- es la verdad
    documental; sólo se completan las columnas derivadas de ruta
    (idéntico conjunto que ya escribe `revalidar_ruta_sin_destino_
    calculado_sin_ocr`). No corrige OCR, no inventa nada: sólo usa
    evidencia YA confirmada por un humano o YA persistida en catálogo."""
    from atlas_core.catalogo_obras_destinos import CatalogoObrasDestinos
    from atlas_core.catalogo_plantas import CatalogoPlantas
    from atlas_core.geografia.base_local import cargar_base_geografica_local_ine
    from atlas_core.rutas.destino_entrega import calcular_ruta_con_planta_conocida, texto_destino_degradado
    from atlas_core.rutas.geocerca import coordenada_ruteo_planta
    from atlas_core.rutas.modelos import Coordenadas

    ruta = Path(ruta_dataset)
    carpeta = Path(carpeta_catalogos)
    if proveedor_rutas is None:
        proveedor_rutas = _proveedor_rutas_ors_predeterminado(raiz_atlas=carpeta.parent)
    if proveedor_rutas_fallback is None:
        proveedor_rutas_fallback = _proveedor_rutas_fallback_predeterminado(raiz_atlas=carpeta.parent)
    # GEOGRAFÍA 3 -- misma base territorial INE v3 que usa el reintento de
    # ruta sin destino calculado: la dirección canónica del catálogo
    # confirmado (casos 464395/464740) puede resolver como DIRECCION_
    # EXACTA en el maestro aunque el geocodificador externo siga sin
    # ubicarla. `None` si no está provisionada -> comportamiento idéntico.
    base_geografica_local_ine = cargar_base_geografica_local_ine(raiz=carpeta.parent)
    try:
        catalogo_obras = CatalogoObrasDestinos(
            ruta=carpeta / "obras_destinos.json", ruta_clientes=carpeta / "clientes.json",
            ruta_destinos=carpeta / "destinos_maestros.json",
        )
    except (OSError, ValueError):
        return {"filas_totales": 0, "guias_actualizadas": [], "guias_contradiccion": []}
    try:
        plantas_por_id = {p.planta_id: p for p in CatalogoPlantas(carpeta / "plantas.json").listar()}
    except (OSError, ValueError):
        plantas_por_id = {}

    guias_excluir_reintento = guias_excluir_reintento or set()
    guias_decision_humana_destino = _guias_con_decision_humana_de_destino(ruta.parent / "decisiones_aplicadas.json")

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        guias_contradiccion: list[str] = []
        for fila in filas:
            numero_guia = str(fila.get("numero_guia", "")).strip()
            if guias_objetivo is not None and numero_guia not in guias_objetivo:
                continue
            # Bloque P0 EVITAR SEGUNDO INTENTO -- caso real 473545: esta
            # función es OTRA vía independiente (destino ya CONFIRMADO en
            # catálogo para la misma obra) que puede volver a invocar
            # `calcular_ruta_con_planta_conocida` para una guía que YA
            # tuvo su intento real en esta misma operación (ver
            # `guias_intentadas` en `revalidar_ruta_sin_destino_calculado_
            # sin_ocr` y `aplicar_decision_obra`) -- mismo set, misma
            # semántica de exclusión (nunca permanente, sólo para ESTA
            # llamada).
            if numero_guia in guias_excluir_reintento:
                continue
            # Caso real 475176: una ruta YA calculada sólo se reconsidera
            # cuando la guía fue pedida explícitamente (cola focal, nunca un
            # barrido completo), no tiene decisión humana de destino, y su
            # texto documental corresponde al destino confirmado únicamente
            # por la tolerancia de numeración OCR (ver
            # `_ruta_calculada_reanclable`) -- esa ruta partió de un número
            # corrupto ("B501"), no de la entidad conocida.
            ruta_ya_calculada = str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value
            if ruta_ya_calculada and (
                guias_objetivo is None
                or guias_decision_humana_destino is None
                or numero_guia in guias_decision_humana_destino
            ):
                continue
            despachar_a = str(fila.get("despachar_a_crudo", "")).strip()
            planta_id = str(fila.get("planta_origen_id", "")).strip()
            obra_documental = str(fila.get("obra_destino", "")).strip()
            if not despachar_a or not planta_id or not obra_documental:
                continue
            planta = plantas_por_id.get(planta_id)
            if planta is None:
                continue
            try:
                destinos_confirmados_obra = catalogo_obras.listar_destinos_confirmados_para_obra(
                    nombre_obra=obra_documental,
                )
            except (OSError, ValueError):
                continue
            # Bloque DESTINOS CONFIRMADOS COMPLETOS -- un destino cuyo
            # texto canónico quedó truncado por OCR (caso 464715) no es
            # una dirección canónica utilizable: no se rutea contra él ni
            # se lo trata como evidencia -- la fila sigue su curso técnico
            # normal (tarjeta DESTINO_NO_RESUELTO), nunca se re-geocodifica
            # basura en cada pasada.
            destinos_confirmados_obra = [
                d for d in destinos_confirmados_obra if not texto_destino_degradado(d.direccion or "")
            ]
            if not destinos_confirmados_obra:
                continue
            texto_documental = normalizar_nombre_destino(despachar_a)
            # La misma dirección confirmada con otro formato es una sola.
            candidatos_coincidentes = consolidar_destinos_equivalentes([
                destino for destino in destinos_confirmados_obra
                if (calle := normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion))) and direccion_confirmada_coincide(calle, texto_documental, comuna_confirmada=destino.comuna)
            ])
            if ruta_ya_calculada and not _ruta_calculada_reanclable(
                fila, candidatos_coincidentes, solo_b_ocho=False,
            ):
                continue
            if len(candidatos_coincidentes) != 1:
                if not candidatos_coincidentes:
                    # Bloque CIERRE REAL DE CONVERGENCIA DE DESTINOS --
                    # la obra SÍ tiene destino(s) confirmado(s), pero
                    # ninguno corrobora el texto de ESTA guía: posible
                    # cambio de destino real o incidencia documental --
                    # nunca se oculta la contradicción ni se ignora.
                    motivo_nuevo = "DESTINO_CONTRADICE_CATALOGO_CONFIRMADO"
                    if str(fila.get("motivo_ruta", "")).strip() != motivo_nuevo:
                        fila["estado_ruta"] = "REQUIERE_REVISION"
                        fila["motivo_ruta"] = motivo_nuevo
                        guias_contradiccion.append(numero_guia)
                        guias_actualizadas.append(numero_guia)
                # Dos o más coincidencias: ambigüedad real, se abstiene
                # (nunca "el primero" ni "el más nuevo").
                continue
            destino = candidatos_coincidentes[0]
            # Pasada sólo con conocimiento interno (mantenimiento de
            # pendientes técnicos): un destino confirmado sin coordenada
            # exigiría geocodificar -- se abstiene, nunca contradice.
            if solo_con_coordenadas and (destino.latitud is None or destino.longitud is None):
                continue
            # Caso real 77a085b2 (HELSINSKI 5810 / LA REINA, guías 83277 y
            # 483277): el destino quedó CONFIRMADO con el punto del
            # geocodificador en Conchalí. Coordenadas que la base territorial
            # sitúa fuera de la propia comuna del destino no se usan: la fila
            # sigue pendiente (nunca se elige otra coordenada).
            if destino.latitud is not None and destino.longitud is not None:
                from atlas_core.rutas.destino_entrega import coordenada_de_destino_fuera_de_su_comuna
                if coordenada_de_destino_fuera_de_su_comuna(destino, base_geografica_local_ine):
                    continue
            coordenada_origen = coordenada_ruteo_planta(planta)
            if coordenada_origen is None:
                continue
            if destino.latitud is not None and destino.longitud is not None:
                # Bloque CIERRE REAL DE CONVERGENCIA DE DESTINOS -- caso
                # real 464588: coordenadas YA confirmadas por Javier en
                # catálogo -- nunca se vuelve a geocodificar (el texto
                # documental puede traer ruido OCR que el proveedor
                # externo no logra resolver; la coordenada humana ya
                # confirmada es evidencia más fuerte).
                try:
                    ruta_calculada = proveedor_rutas.calcular_ruta(
                        coordenada_origen, Coordenadas(destino.longitud, destino.latitud), perfil,
                    )
                except (OSError, ValueError):
                    continue
                if ruta_calculada.estado != EstadoRuta.RUTA_CALCULADA:
                    continue
                fila["direccion_entrega"] = destino.direccion
                fila["localidad_entrega"] = destino.comuna
                fila["region_entrega"] = destino.region
                fila["codigo_pais"] = ""
                fila["codigo_unidad"] = ""
                fila["codigo_contexto"] = ""
                fila["distancia_km"] = str(ruta_calculada.distancia_km)
                fila["duracion_min"] = str(ruta_calculada.duracion_estimada_min)
                fila["proveedor_ruta"] = proveedor_rutas.nombre
                fila["estado_ruta"] = ruta_calculada.estado.value
                fila["motivo_ruta"] = ""
            else:
                # Bloque CIERRE REAL DE CONVERGENCIA DE DESTINOS -- casos
                # reales 464395/464740: el destino confirmado nunca llegó
                # a geocodificar (sin lat/lon propias) -- se reintenta con
                # la dirección CANÓNICA del catálogo (misma maquinaria de
                # siempre, reutilizada tal cual vía `calcular_ruta_con_
                # planta_conocida`), nunca el texto documental crudo. Si
                # el proveedor real sigue sin poder ubicarla (aquí, la
                # canónica es idéntica al texto que ya fallaba), la fila
                # queda intacta -- nunca se inventa una coordenada.
                comuna_destino_control = str(destino.comuna or "").strip()
                if normalizar_nombre_destino(comuna_destino_control) == "SANTIAGO":
                    comuna_destino_control = ""
                resultado = calcular_ruta_con_planta_conocida(
                    planta=planta, despachar_a_crudo=destino.direccion, proveedor_rutas=proveedor_rutas,
                    origen_determinado_por=str(fila.get("origen_determinado_por", "")),
                    evidencia_origen=str(fila.get("evidencia_origen", "")),
                    perfil=perfil, destinos_confirmados=destinos_confirmados_obra,
                    proveedor_geocodificacion_fallback=proveedor_rutas_fallback,
                    base_geografica_local=base_geografica_local_ine,
                    plantas_conocidas=tuple(plantas_por_id.values()),
                    # Caso real 484099: la comuna del destino CONFIRMADO de la
                    # obra ("SAN MARTIN 262", CONCEPCION) no viajaba y el
                    # respaldo ubicó la calle homónima de Santiago (21,4 km).
                    # La etiqueta de ciudad "Santiago" no es comuna de control.
                    comuna_territorial_conocida=comuna_destino_control,
                    comuna_confirmada_humano=comuna_destino_control,
                )
                if resultado.estado_ruta != EstadoRuta.RUTA_CALCULADA.value:
                    continue
                fila["direccion_entrega"] = resultado.direccion_entrega_geocodificada
                fila["localidad_entrega"] = resultado.localidad_entrega
                fila["region_entrega"] = resultado.region_entrega
                fila["codigo_pais"] = resultado.codigo_pais
                fila["codigo_unidad"] = resultado.codigo_unidad
                fila["codigo_contexto"] = resultado.codigo_contexto
                fila["distancia_km"] = resultado.distancia_km
                fila["duracion_min"] = resultado.duracion_min
                fila["proveedor_ruta"] = resultado.proveedor_ruta
                fila["estado_ruta"] = resultado.estado_ruta
                fila["motivo_ruta"] = ""
            # Misma sincronización ya usada por revalidar_ruta_sin_
            # destino_calculado_sin_ocr: la ruta recuperada completa la
            # dependencia operacional -- si el documento ya estaba sano,
            # no debe sobrevivir la bandera REQUIERE_REVISION derivada
            # que originó el pendiente técnico.
            if (
                str(fila.get("indicador_revision", "")).strip() == "OK"
                and str(fila.get("estado_documental", "")).strip() in ("", "OK")
            ):
                fila["estado_operacional"] = "OK"
            guias_actualizadas.append(numero_guia)
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {
        "filas_totales": len(filas), "guias_actualizadas": guias_actualizadas,
        "guias_contradiccion": guias_contradiccion,
    }


def revalidar_direccion_entrega_degradada_sin_ocr(*, ruta_dataset: str | Path) -> dict[str, object]:
    """Bloque LOGÍSTICA L1 -- caso real (472044/472227/472247 y otras
    filas con ruta YA calculada antes del fix de especificidad): filas
    con `estado_ruta == RUTA_CALCULADA` nunca pasan por `revalidar_ruta_
    sin_destino_calculado_sin_ocr` (se saltan por diseño -- ya no
    necesitan reintentar geocodificación/routing), así que una etiqueta
    degradada (p. ej. "Las Condes, RM, Chile" en vez de "PUERTA DEL SOL
    83 LAS CONDES") que quedó persistida ANTES de ese fix nunca se
    corregía sola. Esta revalidación es puramente de ETIQUETA -- nunca
    toca coordenadas/km/tiempo/localidad/región (esos ya son válidos, la
    ruta no cambia) -- sin OCR, sin red, sólo relee lo ya persistido y
    aplica el mismo criterio de especificidad
    (`_etiqueta_geocodificada_o_texto_documental`)."""
    from atlas_core.rutas.destino_entrega import _etiqueta_geocodificada_o_texto_documental

    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        guias_actualizadas: list[str] = []
        for fila in filas:
            if str(fila.get("estado_ruta", "")).strip() != EstadoRuta.RUTA_CALCULADA.value:
                continue
            entrega_actual = str(fila.get("direccion_entrega", "")).strip()
            crudo = str(fila.get("despachar_a_crudo", "")).strip()
            if not entrega_actual or not crudo:
                continue
            entrega_corregida = _etiqueta_geocodificada_o_texto_documental(
                etiqueta=entrega_actual, texto_documental=crudo,
            )
            if entrega_corregida != entrega_actual:
                fila["direccion_entrega"] = entrega_corregida
                guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def revalidar_direccion_entrega_por_documentos_hermanos_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
) -> dict[str, object]:
    """Bloque FIX FINAL DE ACEPTACION -- caso real 472247/472212: el OCR
    corrompió DOS tokens de la misma dirección real ("CAMINO A MELIFILLA
    1OBOD SANTIAGO MAIPU" / "CAMINO A MELIPILLA 10B00 SANTIAGO MAIPU")
    -- `revalidar_direccion_entrega_degradada_sin_ocr` ya preserva un
    texto documental específico sobre una etiqueta genérica, pero no
    tiene forma de saber que ESE texto específico está, a su vez,
    corrompido. Otro documento del mismo cliente (464981) ya trae la
    misma dirección real sin ruido -- comparar contra ese "documento
    hermano" (y contra cualquier destino ya CONFIRMADO compatible) es
    evidencia real, nunca un mapeo de caracteres inventado.

    Restringida a filas con `estado_ruta == RUTA_CALCULADA` (mismo
    alcance que su función hermana) -- nunca toca coordenadas/km/tiempo/
    ruta, sólo la ETIQUETA `direccion_entrega`; `despachar_a_crudo`
    (evidencia documental original) nunca se modifica. Sin OCR, sin red
    -- sólo relee el dataset y catálogos ya persistidos."""
    from atlas_core.catalogo_destinos import CatalogoDestinos, EstadoCalidadDestino
    from atlas_core.rutas.destino_entrega import resolver_direccion_canonica_mas_limpia

    ruta = Path(ruta_dataset)
    from atlas_core.destino_operacional import identidades_destino_confirmado, tiene_destino_confirmado
    destinos_humanos = identidades_destino_confirmado(ruta.parent / "decisiones_aplicadas.json")
    catalogos = Path(carpeta_catalogos)
    candidatos_catalogo: list[str] = []
    try:
        candidatos_catalogo = [
            d.direccion for d in CatalogoDestinos(
                catalogos / "destinos_maestros.json", ruta_clientes=catalogos / "clientes.json",
            ).listar()
            if d.estado_calidad == EstadoCalidadDestino.CONFIRMADO.value
            and d.estado_vigencia == "ACTIVO" and d.direccion.strip()
        ]
    except (OSError, ValueError):
        pass

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        # Candidatos "documento hermano": texto documental de CUALQUIER
        # otra fila del mismo cliente -- el propio dataset ya persistido
        # es el histórico, sin necesidad de un catálogo aparte.
        crudos_por_cliente: dict[str, list[str]] = {}
        for fila in _leer_filas(ruta, completas=True):
            if tiene_destino_confirmado(fila, destinos_humanos):
                continue
            cliente = str(fila.get("cliente", "")).strip()
            crudo = str(fila.get("despachar_a_crudo", "")).strip()
            if cliente and crudo:
                crudos_por_cliente.setdefault(cliente, []).append(crudo)

        guias_actualizadas: list[str] = []
        for fila in filas:
            if tiene_destino_confirmado(fila, destinos_humanos):
                continue
            if str(fila.get("estado_ruta", "")).strip() != EstadoRuta.RUTA_CALCULADA.value:
                continue
            entrega_actual = str(fila.get("direccion_entrega", "")).strip()
            cliente = str(fila.get("cliente", "")).strip()
            if not entrega_actual:
                continue
            candidatos = [*candidatos_catalogo, *crudos_por_cliente.get(cliente, ())]
            entrega_corregida = resolver_direccion_canonica_mas_limpia(
                texto_objetivo=entrega_actual, candidatos=candidatos,
            )
            if entrega_corregida is not None and entrega_corregida != entrega_actual:
                fila["direccion_entrega"] = entrega_corregida
                guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(ruta, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


def _indicadores_documentales_coherentes(motivos: list[str], estado_ruta: str) -> tuple[str, str, str]:
    """Única fuente de verdad para derivar (`indicador_revision`,
    `estado_documental`, `estado_operacional`) a partir de lo que YA es
    canónico en la fila (`motivos_revision_documento` YA reconciliado +
    `estado_ruta` YA calculado) -- mismo criterio exacto que cada
    `revalidar_*_sin_ocr` de retiro de motivo ya reimplementaba por su
    cuenta (destino, material...), ahora en un solo lugar."""
    indicador_revision = "REVISAR" if any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos) else "OK"
    estado_documental = "REQUIERE_REVISION" if indicador_revision == "REVISAR" else "OK"
    estado_operacional = (
        "OK" if estado_documental == "OK" and estado_ruta == EstadoRuta.RUTA_CALCULADA.value
        else "REQUIERE_REVISION"
    )
    return indicador_revision, estado_documental, estado_operacional


def revalidar_indicadores_documentales_sin_ocr(
    *, ruta_dataset: str | Path, guias_objetivo: Collection[str] | None = None,
) -> dict[str, object]:
    """Bloque CONVERGENCIA DE ESTADO -- causa raíz sistémica real (viaje
    0000355433, guías 472623/472624): varios `revalidar_*_sin_ocr`
    retiran motivos de `motivos_revision_documento` (destino contaminado,
    material fusionado, patente sin homologar...) y CADA UNO reimplementa
    por su cuenta el mismo cálculo de `indicador_revision`/
    `estado_documental`/`estado_operacional` -- `revalidar_patente_sin_
    homologar_sin_ocr` sólo actualizaba `indicador_revision` (quedó `OK`)
    y nunca `estado_documental`/`estado_operacional` (quedaron
    `REQUIERE_REVISION`, obsoletos): `gestor_viajes._documento_marca_
    revision` sigue viendo `estado_operacional=REQUIERE_REVISION` y el
    viaje queda `INCOMPLETO_TECNICO` ("pendiente completar el cálculo de
    ruta") aunque la ruta YA esté calculada y NINGÚN motivo documental
    real siga pendiente.

    Esta función es la CONVERGENCIA final, independiente de CUÁL función
    anterior retiró qué motivo (y de cualquier retiro futuro que se
    agregue): releé cada fila y recalcula los TRES campos derivados
    (`_indicadores_documentales_coherentes`) a partir de lo que YA es
    canónico -- `motivos_revision_documento` y `estado_ruta`, ambos ya
    reconciliados por las funciones anteriores de este mismo módulo.
    Nunca decide POR SU CUENTA si un motivo sigue vigente (eso es
    responsabilidad exclusiva de cada `revalidar_*_sin_ocr` específico,
    que ya corrió antes en la misma pasada) -- sólo hace que los TRES
    campos deriven, siempre, de la misma fuente y con el mismo criterio,
    para que ningún retiro de motivo vuelva a dejar sólo uno o dos de los
    tres campos al día.

    `guias_objetivo` (opcional): sólo esas guías -- la confirmación focal
    de una relación obra/destino converge únicamente lo que acaba de
    revalidar. `None` (default) recorre todo el dataset, como siempre."""
    ruta = Path(ruta_dataset)
    objetivo = {str(g).strip() for g in guias_objetivo} if guias_objetivo is not None else None
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        actualizadas: list[str] = []
        for fila in filas:
            if objetivo is not None and str(fila.get("numero_guia", "")).strip() not in objetivo:
                continue
            motivos = [m for m in str(fila.get("motivos_revision_documento", "")).split(SEPARADOR_MOTIVOS) if m]
            estado_ruta = str(fila.get("estado_ruta", "")).strip()
            indicador, documental, operacional = _indicadores_documentales_coherentes(motivos, estado_ruta)
            if (
                str(fila.get("indicador_revision", "")).strip() == indicador
                and str(fila.get("estado_documental", "")).strip() == documental
                and str(fila.get("estado_operacional", "")).strip() == operacional
            ):
                continue
            fila["indicador_revision"] = indicador
            fila["estado_documental"] = documental
            fila["estado_operacional"] = operacional
            actualizadas.append(str(fila.get("numero_guia", "")))
        if actualizadas:
            _escribir_filas_completas(ruta, filas)
    return {"filas_totales": len(filas), "guias_actualizadas": actualizadas}


def revalidar_motivo_destino_ya_confirmado_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
) -> dict[str, object]:
    """Retira motivos documentales de destino que quedaron obsoletos.

    Corrobora por DOS vías independientes, cualquiera de las dos basta
    (nunca se exigen ambas):

    1. La obra vigente tiene un destino CONFIRMADO en catálogo cuya calle
       coincide literalmente, normalizada, con el texto del propio
       documento.
    2. Bloque RECONCILIACIÓN POST-DECISIÓN -- causa raíz real del caso
       472640: `estado_ruta` de ESTA MISMA fila ya es `RUTA_CALCULADA`
       para el `despachar_a_crudo` VIGENTE. R2.5 (`invalidar_derivados_
       ruta`, ver `aplicar_decision_obra`) garantiza que un `RUTA_
       CALCULADA` nunca sobrevive a un cambio de `despachar_a_crudo` --
       siempre se invalida ANTES de escribir el texto nuevo -- así que
       este estado sólo puede corresponder al texto actual. Un destino
       genuinamente "contaminado por otra sección" nunca llega a
       geocodificar y rutear con confianza suficiente; si lo hizo, la
       lectura documental YA NO es el problema, sin importar si la obra
       alguna vez llegó a tener un destino CONFIRMADO reutilizable en
       catálogo. Esta vía es indispensable para la PRIMERA guía de una
       obra nunca antes vista: `aplicar_decision_obra` sólo aprende un
       destino de catálogo cuando la obra YA existía como registro
       previo (busca `obra_objetivo` entre obras existentes, nunca crea
       una) -- para una obra nueva, ninguna guía individual queda jamás
       corroborada por la vía 1, aunque su propia ruta esté
       perfectamente resuelta; la decisión humana (REGISTRAR_DIRECCION)
       igual queda representada, sólo que en la fila misma, no en el
       catálogo.

    No corrige OCR ni copia valores: reconcilia el estado derivado contra
    evidencia YA persistida que resolvió el problema. Si el destino
    realmente sigue sin resolver (ninguna de las dos vías corrobora), el
    motivo se conserva intacto."""
    ruta = Path(ruta_dataset)
    catalogo = CatalogoObrasDestinos(
        ruta=Path(carpeta_catalogos) / "obras_destinos.json",
        ruta_clientes=Path(carpeta_catalogos) / "clientes.json",
        ruta_destinos=Path(carpeta_catalogos) / "destinos_maestros.json",
    )
    motivos_objetivo = {
        MotivoRevisionDocumento.DESTINO_CONTAMINADO_POR_OTRA_SECCION.value,
        MotivoRevisionDocumento.DESTINO_FRAGMENTO_TRUNCADO.value,
    }
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        actualizadas: list[str] = []
        for fila in filas:
            motivos = [m for m in str(fila.get("motivos_revision_documento", "")).split(SEPARADOR_MOTIVOS) if m]
            if not (set(motivos) & motivos_objetivo):
                continue
            destino_documental = str(fila.get("despachar_a_crudo", "")).strip()
            if not destino_documental:
                continue
            corroborado = str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value
            if not corroborado:
                obra = str(fila.get("obra_destino", "")).strip()
                if obra:
                    texto_documental = normalizar_nombre_destino(destino_documental)
                    try:
                        destinos = catalogo.listar_destinos_confirmados_para_obra(nombre_obra=obra)
                    except (OSError, ValueError):
                        destinos = []
                    corroborado = any(
                        (calle := normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion)))
                        and direccion_confirmada_coincide(calle, texto_documental)
                        for destino in destinos
                    )
            if not corroborado:
                continue
            motivos = [m for m in motivos if m not in motivos_objetivo]
            fila["motivos_revision_documento"] = SEPARADOR_MOTIVOS.join(motivos)
            fila["indicador_revision"] = (
                "REVISAR" if any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos) else "OK"
            )
            fila["estado_documental"] = "REQUIERE_REVISION" if fila["indicador_revision"] == "REVISAR" else "OK"
            fila["estado_operacional"] = (
                "OK" if fila["estado_documental"] == "OK"
                and str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value
                else "REQUIERE_REVISION"
            )
            actualizadas.append(str(fila.get("numero_guia", "")))
        if actualizadas:
            _escribir_filas_completas(ruta, filas)
    return {"filas_totales": len(filas), "guias_actualizadas": actualizadas}


def revalidar_material_estampado_persistido_sin_ocr(
    *, ruta_dataset: str | Path,
) -> dict[str, object]:
    """Bloque R2.3 -- cierra la brecha entre la regla nueva de R2.2
    (`atlas_core.procesamiento_masivo._es_fragmento_estampado_no_material`)
    y los datos YA PERSISTIDOS: esa regla sólo se aplica dentro de
    `extraer_descripcion_material`, en el momento de la extracción -- un
    documento procesado ANTES de R2.2 (casos reales 464511/464489) sigue
    mostrando el sello contaminado ("C6 10.08 12PM/BARRAS CYD") porque
    nunca se volvió a extraer, nunca porque el fix no funcione.

    Nunca vuelve a leer OCR: `descripcion_material` ya está persistido con
    el mismo formato que produce la extracción (materiales separados por
    " | ", ver `extraer_descripcion_material`) -- sólo se re-evalúa cada
    segmento YA EXTRAÍDO contra la regla vigente y se retira el que
    coincide con la firma de sello (código corto + fecha compacta + hora
    compacta). Nunca inventa un material nuevo; si un documento queda sin
    ningún segmento válido, el campo simplemente queda vacío (nunca se
    rellena con nada).

    Bloque PROPAGACIÓN MATERIAL M1 (extensión) -- misma brecha, para el
    hallazgo estructural de `_dividir_items_material_fusionados`: un
    documento procesado ANTES de ese bloque puede tener persistido un
    ÚNICO segmento que en realidad fusiona varios ítems reales (caso real
    472640, DSI UNDERGROUND CHILE SPA) -- se re-divide con la MISMA regla
    vigente, ANTES de filtrar sellos. Si el resultado deja de disparar
    `MATERIAL_POSIBLEMENTE_CONTAMINADO` (`evaluar_credibilidad_material`),
    ese motivo se retira de `motivos_revision_documento` y se recalculan
    `indicador_revision`/`estado_documental`/`estado_operacional` -- MISMO
    criterio exacto que ya usa `revalidar_motivo_destino_ya_confirmado_
    sin_ocr` para el motivo de destino contaminado (nunca dos criterios
    distintos para el mismo tipo de reconciliación). Cualquier OTRO motivo
    ya presente (material ausente, obra/cliente sin corroborar, etc.) se
    conserva intacto -- esta función sólo decide sobre el motivo de
    material, nunca sobre los demás."""
    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        actualizadas: list[str] = []
        for fila in filas:
            cambio = False
            crudo = str(fila.get("descripcion_material", "")).strip()
            if crudo:
                segmentos = [s.strip() for s in crudo.split(SEPARADOR_MOTIVOS) if s.strip()]
                divididos = [
                    item
                    for segmento in segmentos
                    for item in _dividir_items_material_fusionados(segmento)
                ]
                conservados = [s for s in divididos if not _es_fragmento_estampado_no_material(_normalizar(s))]
                nuevo_valor = SEPARADOR_MOTIVOS.join(dict.fromkeys(conservados))
                if nuevo_valor != crudo:
                    fila["descripcion_material"] = nuevo_valor
                    cambio = True
            motivos_previos = [
                m for m in str(fila.get("motivos_revision_documento", "")).split(SEPARADOR_MOTIVOS) if m
            ]
            motivo_material = MotivoRevisionDocumento.MATERIAL_POSIBLEMENTE_CONTAMINADO.value
            if motivo_material in motivos_previos:
                valor_actual = str(fila.get("descripcion_material", "")).strip()
                if evaluar_credibilidad_material(valor_actual).nivel == NivelCredibilidad.CONFIABLE:
                    motivos_nuevos = [m for m in motivos_previos if m != motivo_material]
                    fila["motivos_revision_documento"] = SEPARADOR_MOTIVOS.join(motivos_nuevos)
                    fila["indicador_revision"] = (
                        "REVISAR" if any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos_nuevos) else "OK"
                    )
                    fila["estado_documental"] = "REQUIERE_REVISION" if fila["indicador_revision"] == "REVISAR" else "OK"
                    fila["estado_operacional"] = (
                        "OK" if fila["estado_documental"] == "OK"
                        and str(fila.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value
                        else "REQUIERE_REVISION"
                    )
                    cambio = True
            if cambio:
                actualizadas.append(str(fila.get("numero_guia", "")))
        if actualizadas:
            _escribir_filas_completas(ruta, filas)
    return {"filas_totales": len(filas), "guias_actualizadas": actualizadas}


def _registrar_relectura_traza_ocr(raiz: Path, archivo: str, textos: list[str], proveedor: object) -> None:
    """La relectura queda como traza vigente del documento; la traza
    anterior (si existía) se archiva intacta en `trazas_ocr/historico`.
    Diagnóstico: un fallo de escritura nunca impide el reproceso."""
    from atlas_core.trazabilidad_ocr import persistir_traza_ocr

    directorio = raiz / "operacion" / "trazas_ocr"
    try:
        previa = ruta_traza_ocr(directorio, archivo)
        if previa.is_file():
            historico = directorio / "historico"
            historico.mkdir(parents=True, exist_ok=True)
            sello = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            shutil.copy2(previa, historico / f"{previa.stem}.{sello}.json")
        persistir_traza_ocr(directorio=directorio, referencia_imagen=archivo, textos=textos, bloques=None,
                            proveedor=proveedor)
    except OSError:
        pass


def _texto_etiqueta_documental(texto: object) -> str:
    """Normalización mínima para comparar encabezados, no productos OCR."""
    return re.sub(r"[^A-Z]", "", _normalizar(str(texto)))


def _caja_bloque_ocr(bloque: object) -> tuple[float, float, float, float] | None:
    puntos = getattr(bloque, "bounding_box", None)
    if not puntos or len(puntos) != 4:
        return None
    try:
        xs = [float(p[0]) for p in puntos]
        ys = [float(p[1]) for p in puntos]
    except (IndexError, TypeError, ValueError):
        return None
    return min(xs), min(ys), max(xs), max(ys)


_ENCABEZADOS_IZQUIERDA_DESCRIPCION = frozenset({"CODIGO", "CANTIDAD"})
_ENCABEZADOS_DERECHA_DESCRIPCION = frozenset({"UNIDAD", "PRECIO", "VALOR"})
_PIES_TABLA_MATERIAL = frozenset({"TIPODEDOCUMENTO", "PESOKG", "DESPACHARA"})
# El borde izquierdo de la celda no está impreso como texto: se prueba con
# dos anclajes estructurales y TODAS las lecturas deben coincidir. Si el
# recorte amputa la primera letra en uno ("HORMIGON" vs "B HORMIGON",
# casos reales 473550/474576) las lecturas difieren y Atlas se abstiene.
_AVANCES_BORDE_IZQUIERDO = (0.05, 0.15)
METODO_RELECTURA_FOCAL_DESCRIPCION = "RELECTURA_FOCAL_DESCRIPCION"


def _localizar_region_descripcion_material(
    bloques: Collection[object], *, avance_izquierdo: float = _AVANCES_BORDE_IZQUIERDO[0],
) -> tuple[float, float, float, float] | None:
    """Delimita la celda de producto bajo DESCRIPCION desde la estructura.

    No usa coordenadas de una guía ni porcentajes de página: exige UN único
    encabezado DESCRIPCION, un encabezado vecino a cada lado en su misma banda
    y un pie de tabla debajo. Si la estructura no está completa, se abstiene
    antes de cualquier OCR. La región empieza justo bajo el encabezado (caso
    real 474993: con la franja gris del encabezado dentro del recorte el
    detector funde la línea de producto con el borde de la tabla).
    """
    ubicados = []
    for bloque in bloques:
        caja = _caja_bloque_ocr(bloque)
        if caja is not None:
            ubicados.append((caja, _texto_etiqueta_documental(getattr(bloque, "texto", ""))))
    descripciones = [c for c, etiqueta in ubicados if etiqueta == "DESCRIPCION"]
    if len(descripciones) != 1:
        return None
    descripcion = descripciones[0]
    centro_y = (descripcion[1] + descripcion[3]) / 2
    alto = max(1.0, descripcion[3] - descripcion[1])
    # Los encabezados de la misma banda dan los bordes de la columna. Se
    # piden ambos lados: sin ellos un recorte ancho podría leer otra columna.
    banda = [(c, e) for c, e in ubicados if abs(((c[1] + c[3]) / 2) - centro_y) <= alto * 1.8]
    izquierdos = [c for c, e in banda if e in _ENCABEZADOS_IZQUIERDA_DESCRIPCION and c[2] <= descripcion[0]]
    derechos = [c for c, e in banda if e in _ENCABEZADOS_DERECHA_DESCRIPCION and c[0] >= descripcion[2]]
    if not izquierdos or not derechos:
        return None
    izquierdo = max(izquierdos, key=lambda c: c[2])
    derecho = min(derechos, key=lambda c: c[0])
    # El texto del encabezado va centrado en su celda: el borde izquierdo se
    # ancla al encabezado previo y avanza sólo una fracción del espacio libre,
    # para no amputar el inicio de la descripción ni invadir el código.
    x1 = izquierdo[2] + (descripcion[0] - izquierdo[2]) * avance_izquierdo
    x2 = (descripcion[2] + derecho[0]) / 2
    pies = [c[1] for c, e in ubicados if e in _PIES_TABLA_MATERIAL and c[1] > descripcion[3]]
    if not pies:
        return None
    pie_tabla = min(pies)
    # Si el OCR completo vio "Coladas" dentro de la columna, cierra la fila de
    # producto; si no, una ventana acotada de primeras filas, nunca la página.
    cierres_colada = [c for c, e in ubicados
                      if e.startswith("COLAD") and c[1] > descripcion[3]
                      and c[0] >= x1 and c[2] <= x2 and c[3] < pie_tabla]
    y2 = (max(c[3] for c in cierres_colada) + alto * 2) if cierres_colada else (descripcion[3] + alto * 6)
    y2 = min(y2, pie_tabla)
    y1 = descripcion[3]
    return (x1, y1, x2, y2) if x1 < x2 and y1 < y2 else None


def _leer_descripcion_focal(
    proveedor: object, ruta_imagen: Path, caja: tuple[float, float, float, float], *, etiqueta: str = "",
) -> list[dict[str, object]]:
    """Lee la región EXACTA (sin margen) en dos variantes independientes.

    El recorte se hace en el mismo marco orientado (EXIF) en que el proveedor
    devolvió los bloques, y se entrega al mismo `leer_texto` de la ingesta.
    Sin ampliaciones: en 474993 la línea se pierde al reescalar, así que una
    ampliación sólo restaría votos, nunca sumaría evidencia."""
    from PIL import Image, ImageOps

    with Image.open(ruta_imagen) as imagen:
        orientada = ImageOps.exif_transpose(imagen).convert("RGB")
    x1, y1, x2, y2 = caja
    recorte = (
        max(0, int(x1)), max(0, int(y1)),
        min(orientada.width, int(x2 + 0.999)), min(orientada.height, int(y2 + 0.999)),
    )
    if recorte[0] >= recorte[2] or recorte[1] >= recorte[3]:
        raise ValueError("La región DESCRIPCION quedó fuera de la imagen")
    original = orientada.crop(recorte)
    variantes = (("original", original), ("grises", ImageOps.grayscale(original).convert("RGB")))
    lecturas = []
    with tempfile.TemporaryDirectory(prefix="atlas_descripcion_focal_") as temporal:
        for nombre, variante in variantes:
            ruta_variante = Path(temporal) / f"{nombre}.png"
            variante.save(ruta_variante)
            lineas = [str(t).strip() for t in proveedor.leer_texto(ruta_variante) if str(t).strip()]
            lecturas.append({"variante": f"{etiqueta}{nombre}", "recorte": list(recorte), "lineas": lineas})
    return lecturas


def _consensuar_material_focal(lecturas: object) -> tuple[str, list[dict[str, object]]]:
    """Acepta un material sólo si TODAS las variantes (mínimo dos) extraen
    exactamente el mismo con las reglas vigentes del extractor. Una variante
    vacía o distinta es una lectura ambigua: se abstiene."""
    materiales = []
    evidencia = []
    for lectura in lecturas if isinstance(lecturas, list) else []:
        if not isinstance(lectura, Mapping):
            continue
        lineas = [str(t) for t in lectura.get("lineas", []) if str(t).strip()]
        material = extraer_descripcion_material(lineas)
        materiales.append(material)
        evidencia.append({**dict(lectura), "lineas": lineas, "material": material})
    if len(materiales) >= 2 and materiales[0] and all(m == materiales[0] for m in materiales):
        return materiales[0], evidencia
    return "", evidencia


# Caso real 493386 (Mobile 11/12/2026): en el recorte focal RapidOCR entregó
# la fila "ALAMBRON 5,5MM AZA 1006 (N)" palabra por palabra, una por línea.
# El extractor conservaba sólo la línea "ALAMBRON" y las cuatro variantes
# coincidían en esa familia sola: se publicaba "ALAMBRON" como RECUPERADO y
# la guía quedaba OK con un material incompleto (también 484945/488503:
# "HORMIGON"). La palabra de familia sin diámetro ni otro atributo no
# identifica el producto: el consenso sobre ella es una abstención, nunca
# un material. Productos cuyo nombre ya es completo sin medidas (CHATARRA C
# PESADA..., SAFEROCK) no están en esta lista.
_FAMILIA_SIN_DETALLE_FOCAL = re.compile(
    r"^(?:[BD3]\s+|ROLLOS?\s+)?(?:HORMIGON|ALAMBRON|BARRAS?|ROLLOS?|BOBINAS?|ANGULOS?|"
    r"REDONDOS?|CUADRADOS?|PLANAS?|PERFILES?|VIGAS?|MALLAS?|HEXAGONOS?)$"
)


def _material_focal_sin_detalle(material: str) -> bool:
    """True si alguna partida del material consensuado es sólo la familia."""
    return any(
        _FAMILIA_SIN_DETALLE_FOCAL.match(re.sub(r"\s+", " ", _normalizar(item)).strip())
        for item in str(material).split("|") if item.strip()
    )


# Misma causa, forma general (casos reales 482341/482342/482953/482995/
# 483576/488503/493386): el recorte focal parte la fila y el extractor sólo
# conserva el primer pedazo ("B HORMIGON 25MM" seguido de "9MA630-420H",
# "(N)"; "ALAMBRON" seguido de "5,5MM", "AZA"...). Si entre una línea de
# material y el cierre "Coladas" (o la siguiente partida) quedan restos que
# el extractor descartó, la lectura está fragmentada: lo conservado es parte
# de la fila, no la fila. Se toleran la calidad suelta "(N)" y números sueltos
# (columna de código/cantidad invadida por el recorte). OCR real del cierre:
# "Coladas", "Co1ada5", "o1ada5", "Coladns", "Co1A489".
_CIERRE_COLADA_FOCAL = re.compile(r"^C?[O0][L1I]A")
_RESTO_TOLERADO_FOCAL = re.compile(r"^[\(（]?[A-Z]?[\)）]?$|^[\d.,:]+$")


def _lectura_focal_fragmentada(lineas: list[str]) -> bool:
    for indice, linea in enumerate(lineas):
        if not extraer_descripcion_material([linea]):
            continue
        for siguiente in lineas[indice + 1:]:
            compacta = re.sub(r"\s+", "", _normalizar(siguiente))
            if not compacta or _CIERRE_COLADA_FOCAL.match(compacta) or extraer_descripcion_material([siguiente]):
                break
            if not _RESTO_TOLERADO_FOCAL.match(compacta):
                return True
    return False


def _registrar_traza_material_descripcion_focal(
    raiz: Path, *, numero_guia: str, archivo: str, cajas: list[tuple[float, float, float, float]],
    evidencia: list[dict[str, object]], material: str,
) -> None:
    """Persistencia aditiva: nunca reemplaza la traza OCR vigente ni la
    original. El nombre incluye la guía y un hash del identificador lógico
    (en Mobile el archivo siempre se llama original.jpg)."""
    try:
        destino = raiz / "operacion" / "trazas_ocr" / "focal_material"
        destino.mkdir(parents=True, exist_ok=True)
        sello = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        clave = hashlib.sha256(archivo.encode("utf-8")).hexdigest()[:12]
        (destino / f"{numero_guia or 'sin_guia'}.{clave}.{sello}.json").write_text(json.dumps({
            "version": _VERSION_MATERIAL_DESCRIPCION_FOCAL_P1, "numero_guia": numero_guia, "archivo": archivo,
            "metodo": METODO_RELECTURA_FOCAL_DESCRIPCION, "cajas_documentales": [[round(v, 1) for v in caja] for caja in cajas],
            "lecturas": evidencia, "material_consensuado": material,
            "resultado": "RECUPERADO" if material else "ABSTENCION",
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def _material_desde_descripcion_focal(
    proveedor: object, ruta_imagen: Path, *, raiz: Path, numero_guia: str, archivo: str,
) -> tuple[str, str]:
    """Último recurso tras el flujo normal: localiza DESCRIPCION por estructura,
    relee esa región y reutiliza las reglas actuales del extractor. Devuelve
    (material, detalle); material vacío = abstención. Nunca lanza."""
    try:
        bloques = proveedor.leer_bloques(ruta_imagen)
        cajas = [
            _localizar_region_descripcion_material(bloques, avance_izquierdo=avance)
            for avance in _AVANCES_BORDE_IZQUIERDO
        ]
        if any(caja is None for caja in cajas):
            return "", "ESTRUCTURA_DESCRIPCION_INCOMPLETA"
        lecturas = [
            lectura
            for avance, caja in zip(_AVANCES_BORDE_IZQUIERDO, cajas)
            for lectura in _leer_descripcion_focal(proveedor, ruta_imagen, caja, etiqueta=f"borde_{avance:.2f}_")
        ]
    except (OSError, ValueError, KeyError, RuntimeError, AttributeError, TypeError) as exc:
        return "", f"ERROR_RELECTURA_FOCAL: {type(exc).__name__}: {exc}"
    material, evidencia = _consensuar_material_focal(lecturas)
    detalle = "" if material else "LECTURA_FOCAL_SIN_CONSENSO"
    if material and any(_lectura_focal_fragmentada(e.get("lineas", [])) for e in evidencia):
        material, detalle = "", "LECTURA_FOCAL_FRAGMENTADA"
    elif material and _material_focal_sin_detalle(material):
        material, detalle = "", "LECTURA_FOCAL_FAMILIA_SIN_DETALLE"
    _registrar_traza_material_descripcion_focal(
        raiz, numero_guia=numero_guia, archivo=archivo, cajas=cajas, evidencia=evidencia, material=material,
    )
    return material, detalle


def reprocesar_material_focal_desde_imagen_original(
    *, raiz_atlas: str | Path, numero_guia: str, lector_ocr: object = None,
    proveedor_ocr: object = None,
) -> dict[str, object]:
    """Bloque REPROCESO FOCAL DE MATERIAL -- caso real 0000354651/472277
    (PRODALAM SA): a diferencia de TODAS las demás funciones de este
    módulo, ÉSTA SÍ ejecuta OCR nuevo -- deliberadamente, y sólo cuando
    se invoca de forma explícita para UNA guía concreta (nunca en un
    lote/batch automático, nunca dentro de `reconciliar_estado_derivado`/
    `revalidar_y_regenerar_reporte`; el llamador -- CLI o Desktop -- es
    quien decide reprocesar). El OCR (`atlas_core.ocr.leer_texto_imagen`,
    EasyOCR local) no toca red -- el modelo ya está descargado la primera
    vez que se usó.

    Único alcance: releer la imagen original YA conservada
    (`atlas_core.evidencia_documental.resolver_ruta_evidencia`, el mismo
    mecanismo que ya usa Desktop para "Ver guía original") de un
    documento con `MATERIAL_AUSENTE` y `descripcion_material` vacío, para
    reintentar `extraer_descripcion_material` -- nunca para re-derivar
    fecha/chofer/cliente/destino/ruta/ningún otro campo de la fila,
    aunque el OCR complete vuelva a leer toda la imagen.

    Se abstiene (`{"aplicado": False, "motivo": ...}`, nunca lanza) si:
    - la guía no existe en el dataset (`GUIA_NO_ENCONTRADA`);
    - `descripcion_material` YA tiene texto -- nunca sobrescribe una
      evidencia documental ya capturada (`MATERIAL_YA_PRESENTE`);
    - `MATERIAL_AUSENTE` no está entre los motivos vigentes de esa fila
      -- nada que reprocesar (`SIN_MOTIVO_MATERIAL_AUSENTE`);
    - la imagen original no se encuentra o ya fue purgada
      (`IMAGEN_NO_ENCONTRADA`/`IMAGEN_PURGADA`);
    - el OCR en sí falla (`ERROR_OCR`, con el detalle -- documento
      corrupto/ilegible, nunca deja el dataset a medio escribir).

    Si el OCR reprocesado SIGUE sin encontrar ninguna línea con
    evidencia de material (`MATERIAL_NO_RECUPERABLE_TRAS_REPROCESO`): se
    conserva `MATERIAL_AUSENTE` intacto -- `motivo_ruta`/`estado_ruta`/
    todo lo demás de la fila, sin tocar. Nunca inventa un material, y
    nunca genera una decisión humana nueva (`MATERIAL_AUSENTE` no tiene
    tipo de decisión asociado -- ver Desktop `_TIPOS_DECISION_POR_
    MOTIVO_DOCUMENTAL` -- sigue siendo, correctamente, sólo una
    observación documental no bloqueante)."""
    from atlas_core.evidencia_documental import resolver_ruta_evidencia
    from atlas_core.ocr import leer_texto_imagen

    raiz = Path(raiz_atlas)
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    guia_objetivo = str(numero_guia).strip()
    with bloqueo_sesion(dataset.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(dataset)
        except (OSError, ValueError):
            return {"aplicado": False, "motivo": "DATASET_NO_DISPONIBLE"}
        fila = next(
            (f for f in filas if str(f.get("numero_guia", "")).strip() == guia_objetivo), None,
        )
        if fila is None:
            return {"aplicado": False, "motivo": "GUIA_NO_ENCONTRADA", "numero_guia": guia_objetivo}
        # El CSV histórico usa ambos sentinelas de ausencia. ``No
        # encontrado`` no es evidencia material y debe poder entrar al mismo
        # reproceso focal que una celda vacía; un texto real sigue siendo
        # intocable.
        if str(fila.get("descripcion_material", "")).strip() not in _AUSENTES:
            return {"aplicado": False, "motivo": "MATERIAL_YA_PRESENTE", "numero_guia": guia_objetivo}
        motivo_material = MotivoRevisionDocumento.MATERIAL_AUSENTE.value
        motivos_actuales = [m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()]
        if motivo_material not in motivos_actuales:
            return {"aplicado": False, "motivo": "SIN_MOTIVO_MATERIAL_AUSENTE", "numero_guia": guia_objetivo}

        archivo = str(fila.get("archivo", "")).strip()
        evidencia = resolver_ruta_evidencia(raiz, archivo)
        if evidencia.ruta is None:
            return {
                "aplicado": False, "motivo": f"IMAGEN_{evidencia.ubicacion}",
                "numero_guia": guia_objetivo, "archivo": archivo,
            }
        try:
            if evidencia.ruta_texto_pdf is not None:
                # Página PDF procesada con texto embebido: se relee la MISMA
                # fuente que usó la ingesta (sidecar), nunca OCR distinto.
                from atlas_core.ingesta_pdf import ProveedorPaginaPdf

                textos = ProveedorPaginaPdf(None, evidencia.ruta_texto_pdf).leer_texto(evidencia.ruta)
            elif lector_ocr is not None:
                textos = leer_texto_imagen(evidencia.ruta, lector=lector_ocr)
            else:
                # Mismo motor OCR que la ingesta actual (el que generó las
                # trazas), nunca un motor distinto: EasyOCR en modo párrafo
                # no recuperaba la línea de producto que sí lee la ingesta.
                from atlas_core.ocr_provider import crear_proveedor_ocr

                proveedor = proveedor_ocr or crear_proveedor_ocr()
                textos = proveedor.leer_texto(evidencia.ruta)
                _registrar_relectura_traza_ocr(raiz, archivo, textos, proveedor)
        except (OSError, ValueError, FileNotFoundError, KeyError, RuntimeError) as exc:
            return {
                "aplicado": False, "motivo": "ERROR_OCR", "numero_guia": guia_objetivo,
                "detalle": f"{type(exc).__name__}: {exc}",
            }
        material_recuperado = extraer_descripcion_material(textos)
        # Un material contaminado no cuenta como recuperado.
        if material_recuperado and evaluar_credibilidad_material(material_recuperado).nivel == NivelCredibilidad.INVALIDO:
            material_recuperado = ""
        metodo_material = ""
        detalle_focal = ""
        if not material_recuperado and evidencia.ruta_texto_pdf is None:
            # Sólo tras el flujo normal fallido, y sólo con imagen: la
            # estructura localiza DESCRIPCION antes de releerla; estructura o
            # consenso incompletos conservan MATERIAL_AUSENTE intacto.
            if proveedor_ocr is not None:
                proveedor_focal = proveedor_ocr
            elif lector_ocr is not None:
                from atlas_core.ocr_provider import EasyOCRProvider

                proveedor_focal = EasyOCRProvider(lector_ocr)
            else:
                proveedor_focal = proveedor
            material_recuperado, detalle_focal = _material_desde_descripcion_focal(
                proveedor_focal, evidencia.ruta, raiz=raiz, numero_guia=guia_objetivo, archivo=archivo,
            )
            if material_recuperado:
                metodo_material = METODO_RELECTURA_FOCAL_DESCRIPCION
        if not material_recuperado:
            return {
                "aplicado": False, "motivo": "MATERIAL_NO_RECUPERABLE_TRAS_REPROCESO",
                "numero_guia": guia_objetivo,
                **({"detalle_focal": detalle_focal} if detalle_focal else {}),
            }

        fila["descripcion_material"] = material_recuperado
        fila["tipo_carga"] = clasificar_material(material_recuperado).value
        if metodo_material:
            metodos = {m.strip() for m in str(fila.get("metodos_recuperacion_documento", "")).split("|") if m.strip()}
            fila["metodos_recuperacion_documento"] = " | ".join(sorted(metodos | {metodo_material}))
        motivos_restantes = [m for m in motivos_actuales if m != motivo_material]
        fila["motivos_revision_documento"] = SEPARADOR_MOTIVOS.join(motivos_restantes)
        indicador, documental, operacional = _indicadores_documentales_coherentes(
            motivos_restantes, str(fila.get("estado_ruta", "")).strip(),
        )
        fila["indicador_revision"] = indicador
        fila["estado_documental"] = documental
        fila["estado_operacional"] = operacional
        _escribir_filas_completas(dataset, filas)

    return {
        "aplicado": True, "numero_guia": guia_objetivo,
        "descripcion_material": material_recuperado, "tipo_carga": fila["tipo_carga"],
        **({"metodo": metodo_material} if metodo_material else {}),
    }


def revalidar_destino_rut_pegado_persistido_sin_ocr(
    *, ruta_dataset: str | Path,
) -> dict[str, object]:
    """Bloque R2.3 -- misma brecha que la función anterior, para el otro
    hallazgo estructural de R2.2 (`atlas_core.extractor.
    limpiar_sufijo_rut_pegado`): un documento procesado ANTES de ese fix
    (caso real 464511: "SANTA ISABEL 585 SANTIAGO LAMPA :15454297-3")
    sigue mostrando el RUT pegado porque la limpieza sólo corre dentro de
    `resolver_entrega_documento`, en el momento de la extracción.

    Nunca vuelve a leer OCR ni recalcula ruta/geocodificación: sólo
    re-evalúa el texto YA PERSISTIDO de `despachar_a_crudo`/
    `direccion_entrega` contra la regla vigente (sufijo con dígito
    verificador de RUT válido). Si el destino cambia, NO recalcula
    distancia/tiempo aquí -- eso es responsabilidad de la reconciliación
    de ruta ya existente (`revalidar_ruta_sin_destino_calculado_sin_ocr`),
    que puede correr después con el texto ya limpio.

    Aplica también `limpiar_sufijo_chofer_pegado` con el `chofer` de la
    MISMA fila (caso real transporte 0000360025: el nombre del chofer
    impreso bajo RETIRA quedó pegado al final de DESPACHAR A y partió el
    viaje en dos entregas falsas) -- mismas garantías: nunca relee OCR."""
    ruta = Path(ruta_dataset)
    from atlas_core.destino_operacional import identidades_destino_confirmado, tiene_destino_confirmado
    destinos_humanos = identidades_destino_confirmado(ruta.parent / "decisiones_aplicadas.json")
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(ruta)
        except (OSError, ValueError):
            return {"filas_totales": 0, "guias_actualizadas": []}
        actualizadas: list[str] = []
        for fila in filas:
            if tiene_destino_confirmado(fila, destinos_humanos):
                continue
            cambio = False
            chofer = str(fila.get("chofer", "")).strip()
            for campo in ("despachar_a_crudo", "direccion_entrega"):
                original = str(fila.get(campo, "")).strip()
                if not original:
                    continue
                limpio = limpiar_sufijo_rut_pegado(
                    limpiar_sufijo_chofer_pegado(limpiar_sufijo_rut_pegado(original), chofer)
                ).strip()
                if limpio != original:
                    fila[campo] = limpio
                    cambio = True
            if cambio:
                actualizadas.append(str(fila.get("numero_guia", "")))
        if actualizadas:
            _escribir_filas_completas(ruta, filas)
    return {"filas_totales": len(filas), "guias_actualizadas": actualizadas}


FUENTE_DOCUMENTO_HERMANO_MISMO_TRANSPORTE = "DOCUMENTO_HERMANO_MISMO_TRANSPORTE"


def revalidar_origen_por_documento_hermano_de_transporte_sin_ocr(
    *, ruta_dataset: str | Path,
) -> dict[str, object]:
    """Bloque CAPABILITY SUITE DE ORIGEN -- causa raíz sistémica: dos
    documentos que comparten `numero_transporte` describen, físicamente,
    el MISMO viaje de UN solo camión -- no una inferencia estadística
    (como el patrón de vecinos temporales, que agrupa por vehículo+
    ventana de días) ni una convergencia de negocio (como el historial
    de cliente), sino identidad directa del hecho físico: si un
    documento hermano YA tiene `planta_origen_id` resuelto (por
    cualquier vía, incluida una decisión humana), el resto de los
    documentos del MISMO transporte comparten ese mismo origen sin
    ambigüedad -- caso real 0000354651 (472276/472277).

    Corre ANTES que la regla documental por categoría y el resto de la
    familia de revalidadores de origen, a propósito: es la evidencia
    MÁS fuerte disponible (nunca una inferencia, es el mismo evento
    físico), así que ninguna regla más débil debe competir con ella.

    Se abstiene ante cualquier duda real: sin `numero_transporte`
    (nunca agrupa filas sin identidad de transporte), sin ningún
    hermano con origen ya resuelto, hermanos en desacuerdo entre sí
    (nunca debería ocurrir para el MISMO transporte, pero si ocurre es
    una contradicción real -- se abstiene, nunca se promedia ni se
    elige arbitrariamente), evidencia GPS real y propia de ESTE
    documento (conflicto real o detención real -- una contradicción
    real entre el propio documento y su hermano es, en sí misma, motivo
    para preguntar a un humano, no para que uno pise al otro en
    silencio), o la única candidata es ella misma el destino del
    despacho (traslado interno)."""
    ruta = Path(ruta_dataset)
    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(ruta)
        except (OSError, ValueError):
            return {"filas_totales": 0, "guias_actualizadas": []}

        candidatos_por_transporte: dict[str, set[tuple[str, str]]] = {}
        for fila in filas:
            transporte = _transporte_identificable(fila)
            planta_id = str(fila.get("planta_origen_id", "")).strip()
            if not transporte or not planta_id:
                continue
            candidatos_por_transporte.setdefault(transporte, set()).add(
                (planta_id, str(fila.get("planta_origen_nombre", "")))
            )

        actualizadas: list[str] = []
        for fila in filas:
            if str(fila.get("planta_origen_id", "")).strip():
                continue  # ya tiene origen -- nunca se reinvestiga
            motivo_origen_gps = str(fila.get("motivo_origen_gps", "")).strip()
            if (
                motivo_origen_gps.startswith("DETENCION_REAL_FUERA_DE_TODA_GEOCERCA")
                or conflicto_gps_tiene_evidencia_real(motivo_origen_gps)
            ):
                continue  # evidencia GPS real y propia de este documento -- nunca se pisa
            transporte = _transporte_identificable(fila)
            if not transporte:
                continue
            candidatos = candidatos_por_transporte.get(transporte, set())
            if len(candidatos) != 1:
                continue  # sin hermano resuelto, o hermanos en desacuerdo -- se abstiene
            planta_id, planta_nombre = next(iter(candidatos))
            destino_texto = str(fila.get("despachar_a_crudo", "") or fila.get("direccion_entrega", "")).strip()
            if destino_texto and normalizar_nombre_planta(destino_texto) == normalizar_nombre_planta(planta_nombre):
                continue  # traslado interno hacia la propia candidata -- no prueba que salió de ahí

            fila["planta_origen_id"] = planta_id
            fila["planta_origen_nombre"] = planta_nombre
            fila["origen_determinado_por"] = FUENTE_DOCUMENTO_HERMANO_MISMO_TRANSPORTE
            fila["evidencia_origen"] = f"MISMO_TRANSPORTE={transporte}"
            fila["estado_ruta"] = ""
            fila["motivo_ruta"] = ""
            fila["estado_operacional"] = (
                "OK" if fila.get("estado_documental", "") == "OK" and not destino_texto else "REQUIERE_REVISION"
            )
            actualizadas.append(str(fila.get("numero_guia", "")))
        if actualizadas:
            _escribir_filas_completas(ruta, filas)
    return {"filas_totales": len(filas), "guias_actualizadas": actualizadas}


_PATRON_CONTRADICCION_ORIGEN_R23 = re.compile(
    r"(MOBILE|DOCUMENTO)=([A-Z0-9_]+):(COMPATIBLE|INCOMPATIBLE|SIN_REGLA)"
)


def revalidar_origen_por_eliminacion_categoria_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
) -> dict[str, object]:
    """Bloque R2.3 (adición -- RESOLUCIÓN OPERACIONAL DE PLANTA ORIGEN):
    intenta RESOLVER, antes de escalar a Javier, un origen que quedó
    `CONTRADICCION_OPERACIONAL_ORIGEN[...]` porque la planta que indica
    el encabezado documental resultó incompatible con la categoría real
    de la carga -- ver `atlas_core.rutas.origen_evidencia.
    resolver_planta_alternativa_por_categoria` (universal, data-driven
    vía `categorias_permitidas`, nunca conoce ninguna empresa/material en
    particular; la "regla AZA" es enteramente DATO de catálogo, no
    código nuevo). Nunca vuelve a leer OCR, nunca consulta GPS/red --
    opera sólo sobre columnas ya persistidas.

    Se abstiene ante cualquier duda real: motivo_ruta no reconocido, más
    de una planta candidata (documental o alternativa), o evidencia GPS
    REAL Y POSITIVA que ya apunta a otra planta (`motivo_origen_gps`
    que empieza por `CONFLICTO_REAL_EN_VENTANA`/`DETENCION_REAL_FUERA_
    DE_TODA_GEOCERCA`) -- evidencia real nunca se sobrescribe con una
    inferencia más débil por categoría."""
    ruta = Path(ruta_dataset)
    try:
        plantas = CatalogoPlantas(Path(carpeta_catalogos) / "plantas.json").listar()
    except (OSError, ValueError):
        return {"filas_totales": 0, "guias_actualizadas": []}
    plantas_por_nombre = {p.nombre_normalizado: p for p in plantas}

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(ruta)
        except (OSError, ValueError):
            return {"filas_totales": 0, "guias_actualizadas": []}
        actualizadas: list[str] = []
        for fila in filas:
            if str(fila.get("estado_ruta", "")).strip() != EstadoRuta.ORIGEN_NO_DETERMINADO.value:
                continue
            if str(fila.get("planta_origen_id", "")).strip():
                continue  # ya tiene origen -- nada que resolver
            motivo_ruta = str(fila.get("motivo_ruta", "")).strip()
            if not motivo_ruta.startswith(MOTIVO_CONTRADICCION_OPERACIONAL):
                continue
            motivo_origen_gps = str(fila.get("motivo_origen_gps", "")).strip()
            if motivo_origen_gps.startswith("CONFLICTO_REAL_EN_VENTANA") or \
                    motivo_origen_gps.startswith("DETENCION_REAL_FUERA_DE_TODA_GEOCERCA"):
                continue  # evidencia GPS real y positiva ya disponible -- no se pisa

            plantas_documentales = [
                plantas_por_nombre.get(normalizar_nombre_planta(token.replace("_", " ")))
                for fuente, token, veredicto in _PATRON_CONTRADICCION_ORIGEN_R23.findall(motivo_ruta)
                if fuente == "DOCUMENTO" and veredicto == "INCOMPATIBLE"
            ]
            plantas_documentales = [p for p in plantas_documentales if p is not None]
            if len(plantas_documentales) != 1:
                continue  # ambiguo o planta no identificable en el catálogo vigente -- se abstiene

            categoria = str(fila.get("tipo_carga", "")).strip()
            destino_texto = str(fila.get("despachar_a_crudo", "") or fila.get("direccion_entrega", "")).strip()
            alternativa = resolver_planta_alternativa_por_categoria(
                planta_documental=plantas_documentales[0], categoria=categoria,
                plantas=plantas, destino_texto=destino_texto,
            )
            if alternativa is None:
                continue

            fila["planta_origen_id"] = alternativa.planta_id
            fila["planta_origen_nombre"] = alternativa.nombre
            fila["origen_determinado_por"] = MOTIVO_RESUELTO_POR_ELIMINACION_CATEGORIA
            fila["evidencia_origen"] = (
                f"planta_documental={plantas_documentales[0].nombre};categoria={categoria or 'NO_DETERMINADO'};"
                f"motivo_original={motivo_ruta}"
            )
            # Bloque R2.3 -- limpia el bloqueo de origen; `estado_ruta`/
            # `motivo_ruta` de RUTA (distancia/tiempo) quedan para que
            # `revalidar_ruta_sin_destino_calculado_sin_ocr` (ya existente,
            # ejecutada después en la misma pasada por `revalidar_y_
            # regenerar_reporte`) los recalcule con el origen ya resuelto
            # -- esta función nunca llama a un proveedor de rutas/red.
            fila["estado_ruta"] = ""
            fila["motivo_ruta"] = ""
            # Bloque R2.4 -- CORRECCIÓN: origen resuelto NO es lo mismo que
            # "viaje operacionalmente completo" -- si el documento tiene
            # destino (`despachar_a_crudo`), la dependencia de ruta/km/
            # tiempo SIGUE pendiente hasta que el revalidador de ruta la
            # calcule de verdad (recién ÉSE, más abajo en la misma pasada,
            # puede poner "OK" -- ver su propio código, línea ~2164). Bug
            # real encontrado en producción: la versión anterior ponía
            # "OK" aquí mismo, apenas se limpiaba estado_ruta, sin haber
            # calculado ningún km/tiempo todavía -- Desktop mostraba
            # "estado OK" + "Ruta aún no calculada" a la vez (464170). Sin
            # destino que rutear, no hay dependencia pendiente -- ahí sí
            # basta con la extracción documental.
            fila["estado_operacional"] = (
                "OK"
                if fila.get("estado_documental", "") == "OK" and not str(fila.get("despachar_a_crudo", "")).strip()
                else "REQUIERE_REVISION"
            )
            actualizadas.append(str(fila.get("numero_guia", "")))
        if actualizadas:
            _escribir_filas_completas(ruta, filas)
    return {"filas_totales": len(filas), "guias_actualizadas": actualizadas}


def revalidar_origen_por_categoria_sin_candidato_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
) -> dict[str, object]:
    """Bloque ORIGEN V3 -- CONVERGENCIA DE EVIDENCIA ANTES DE PREGUNTAR:
    causa raíz sistémica real (lote 2 -- 464730, 464631, 464529). A
    diferencia de `revalidar_origen_por_eliminacion_categoria_sin_ocr`
    (exige un motivo `CONTRADICCION_OPERACIONAL_ORIGEN[...]`, es decir,
    que YA exista una planta documental identificada e incompatible),
    estos tres casos reales nunca tuvieron ningún origen informado por
    Mobile ni por el encabezado -- el pipeline se rendía de inmediato
    con `SIN_EVIDENCIA_GPS` (un motivo genérico que ni siquiera refleja
    que la telemetría corrió después y encontró 0% de solape/conflicto)
    sin cruzar nunca la categoría real de la carga contra el catálogo,
    aunque esa evidencia por sí sola ya alcanzaba (dato YA declarado en
    `categorias_permitidas`: AZA COLINA despacha BARRAS/ROLLOS, AZA
    RENCA no). Reutiliza `resolver_planta_unica_por_categoria` -- misma
    función, mismo criterio, que el motor de ingesta ya usa para
    documentos NUEVOS (Bloque ORIGEN V3 en `enriquecimiento_viaje.
    resolver_planta_origen`); esta es la vía RETROACTIVA para la
    bandeja ya persistida, sin OCR, sin red, sin GPS nuevo.

    Se abstiene ante cualquier duda real: `planta_origen_id` ya
    presente (nada que resolver), categoría no determinada o más de una
    planta compatible (ambigüedad real -- SIN_REGLA nunca cuenta), la
    única candidata es ella misma el destino del despacho (traslado
    interno), o evidencia GPS REAL y positiva ya disponible
    (`_conflicto_gps_es_evidencia_real`, o `motivo_origen_gps` que
    empieza por `DETENCION_REAL_FUERA_DE_TODA_GEOCERCA`) -- evidencia
    física real nunca se pisa con una inferencia más débil por
    categoría.

    Bloque CIERRE DE ORQUESTACIÓN (caso real 472477) -- opera también
    sobre `estado_ruta` VACÍO, no sólo `ORIGEN_NO_DETERMINADO`: un
    documento cuyo destino recién se resolvió HOY (p. ej. vía
    `REGISTRAR_DIRECCION`) nunca llegó a intentar ruta mientras el
    destino faltaba, así que `estado_ruta` sigue en blanco -- "nunca se
    intentó" no es menos elegible que "se intentó y no se pudo
    determinar" para esta misma resolución por categoría; ambos casos
    comparten exactamente la misma pregunta (¿qué planta compatible
    tiene esta categoría de carga?) y las mismas guardas de abstención
    de arriba siguen aplicando sin cambios.

    Bloque CIERRE PRECEDENCIA ORIGEN (caso real 472037) -- un
    `CONFLICTO_REAL_EN_VENTANA` NUNCA es, por definición, un origen ya
    confirmado: es la propia telemetría diciendo que no pudo decidir
    entre dos o más candidatos. "GPS es una fuente de evidencia, no un
    bloqueo terminal" -- si la categoría resuelve de forma única a UNA
    de esas mismas plantas que el GPS ya venía considerando (472037:
    AZA COLINA, con 22.4% de solape -- el candidato con MÁS evidencia de
    los dos, aunque no lo bastante para que la telemetría se decidiera
    sola), la regla documental CORROBORA la ambigüedad de GPS -- nunca
    la contradice -- así que se acepta. Sólo se sigue abstiene cuando la
    categoría apunta a una planta que el GPS ni siquiera mencionó como
    candidata (una contradicción real entre dos fuentes de evidencia
    independientes, ninguna de las dos gana en silencio) o cuando la
    evidencia GPS es más fuerte que un conflicto de ventana
    (`DETENCION_REAL_FUERA_DE_TODA_GEOCERCA`, arriba, sin cambios)."""
    ruta = Path(ruta_dataset)
    try:
        plantas = CatalogoPlantas(Path(carpeta_catalogos) / "plantas.json").listar()
    except (OSError, ValueError):
        return {"filas_totales": 0, "guias_actualizadas": []}

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        filas = _leer_filas(ruta)
        actualizadas: list[str] = []
        for fila in filas:
            if str(fila.get("estado_ruta", "")).strip() not in ("", EstadoRuta.ORIGEN_NO_DETERMINADO.value):
                continue
            if str(fila.get("planta_origen_id", "")).strip():
                continue  # ya tiene origen -- nada que resolver
            motivo_origen_gps = str(fila.get("motivo_origen_gps", "")).strip()
            if motivo_origen_gps.startswith("DETENCION_REAL_FUERA_DE_TODA_GEOCERCA"):
                continue  # evidencia GPS real y positiva ya disponible -- no se pisa

            categoria = str(fila.get("tipo_carga", "")).strip()
            destino_texto = str(fila.get("despachar_a_crudo", "") or fila.get("direccion_entrega", "")).strip()
            planta_resuelta = resolver_planta_unica_por_categoria(
                categoria=categoria, plantas=plantas, destino_texto=destino_texto,
            )
            if planta_resuelta is None:
                continue
            if conflicto_gps_tiene_evidencia_real(motivo_origen_gps):
                candidatos_gps = plantas_mencionadas_en_conflicto_gps(motivo_origen_gps)
                if planta_resuelta.nombre.strip().upper() not in candidatos_gps:
                    continue  # la categoría contradice a TODOS los candidatos que el GPS sí consideró -- no se pisa

            fila["planta_origen_id"] = planta_resuelta.planta_id
            fila["planta_origen_nombre"] = planta_resuelta.nombre
            fila["origen_determinado_por"] = FUENTE_CATEGORIA_DESTINO_EXTERNO
            fila["evidencia_origen"] = f"CATEGORIA={categoria or 'NO_DETERMINADO'};UNICA_PLANTA_COMPATIBLE"
            # Mismo criterio que `revalidar_origen_por_eliminacion_categoria_
            # sin_ocr` (Bloque R2.3/R2.4): limpia el bloqueo de origen, deja
            # `estado_ruta`/`motivo_ruta` de RUTA para que `revalidar_ruta_
            # sin_destino_calculado_sin_ocr` (misma pasada) calcule km/tiempo
            # de verdad -- origen resuelto no es "viaje completo" por sí solo.
            fila["estado_ruta"] = ""
            fila["motivo_ruta"] = ""
            fila["estado_operacional"] = (
                "OK"
                if fila.get("estado_documental", "") == "OK" and not destino_texto
                else "REQUIERE_REVISION"
            )
            actualizadas.append(str(fila.get("numero_guia", "")))
        if actualizadas:
            _escribir_filas_completas(ruta, filas)
    return {"filas_totales": len(filas), "guias_actualizadas": actualizadas}


# Bloque CAPABILITY SUITE DE ORIGEN (caso real 472477) -- fuentes de
# origen ya persistidas cuya confiabilidad justifica usarlas como
# historial (nunca una inferencia de una inferencia): telemetría GPS
# directa y las dos reglas documentales por categoría, ya deterministas
# por diseño. Deliberadamente NUNCA incluye `PATRON_VEHICULO_GPS_
# VECINOS` (ver `revalidar_origen_por_vecinos_temporales_gps_sin_ocr`)
# ni esta misma fuente (`HISTORIAL_CLIENTE`, más abajo) -- evitar que
# una inferencia ya débil se use, a su vez, como evidencia para otra
# fila, componiendo incertidumbre en vez de reducirla.
FUENTE_HISTORIAL_CLIENTE = "HISTORIAL_CLIENTE"
_FUENTES_ORIGEN_CONFIABLES_PARA_HISTORIAL = frozenset({
    "TELEMETRIA_GPS", FUENTE_CATEGORIA_DESTINO_EXTERNO, MOTIVO_RESUELTO_POR_ELIMINACION_CATEGORIA,
})
_MINIMO_OBSERVACIONES_HISTORIAL_CLIENTE = 2


def revalidar_origen_por_historial_de_cliente_sin_ocr(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
    guias_objetivo: set[str] | None = None,
) -> dict[str, object]:
    """Bloque CAPABILITY SUITE DE ORIGEN -- causa raíz real 472477: un
    cliente puede tener, en el propio dataset ya persistido, una
    convergencia de origen tan absoluta como la de un vehículo (ver
    `revalidar_origen_por_vecinos_temporales_gps_sin_ocr`), sólo que sin
    ventana temporal -- una relación comercial cliente<->planta es
    estable a lo largo de meses, no de días. Caso real: PRODALAM SA
    tiene, en TODA su historia en el dataset, cero guías despachadas
    desde una planta distinta a AZA COLINA (14 observaciones GPS/
    categoría-confirmadas, ninguna en desacuerdo) -- exactamente la
    misma convergencia ABSOLUTA que ya exige el patrón de vecinos, sólo
    que agrupada por identidad de cliente en vez de por vehículo+fecha.
    Nunca "el cliente normalmente recibe de X" con un umbral de
    frecuencia: exige TODAS las observaciones confiables de ese cliente
    de acuerdo (cero en desacuerdo) y al menos
    `_MINIMO_OBSERVACIONES_HISTORIAL_CLIENTE` para no generalizar de un
    solo dato.

    Corre DESPUÉS de la regla documental por categoría y del patrón de
    vecinos temporales (ambas evidencia más directa: catálogo
    declarado, o el mismo vehículo físico) -- es la última vía
    automática antes de escalar a `ORIGEN_NO_CONFIRMADO`. Sólo usa
    observaciones de fuentes YA confiables (`_FUENTES_ORIGEN_
    CONFIABLES_PARA_HISTORIAL`) -- nunca compone esta misma inferencia,
    ni el patrón de vecinos, como evidencia de sí misma.

    Se abstiene ante cualquier duda real: sin cliente documental, sin
    historial suficiente, historial en desacuerdo (más de una planta),
    evidencia GPS real y propia de ESTE documento ya disponible (mismo
    criterio que el resto de la familia de revalidadores de origen), o
    la única planta candidata es ella misma el destino del despacho
    (traslado interno)."""
    ruta = Path(ruta_dataset)
    try:
        plantas_por_id = {p.planta_id: p for p in CatalogoPlantas(Path(carpeta_catalogos) / "plantas.json").listar()}
    except (OSError, ValueError):
        return {"filas_totales": 0, "guias_actualizadas": []}

    with bloqueo_sesion(ruta.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(ruta)
        except (OSError, ValueError):
            return {"filas_totales": 0, "guias_actualizadas": []}

        plantas_por_cliente: dict[str, list[str]] = {}
        for fila in _leer_filas(ruta, completas=True):
            if str(fila.get("origen_determinado_por", "")).strip() not in _FUENTES_ORIGEN_CONFIABLES_PARA_HISTORIAL:
                continue
            cliente = normalizar_nombre_cliente(str(fila.get("cliente", "")).strip())
            planta_id = str(fila.get("planta_origen_id", "")).strip()
            if not cliente or not planta_id:
                continue
            plantas_por_cliente.setdefault(cliente, []).append(planta_id)

        actualizadas: list[str] = []
        for fila in filas:
            if guias_objetivo is not None and str(fila.get('numero_guia','')) not in guias_objetivo:
                continue
            if str(fila.get("planta_origen_id", "")).strip():
                continue  # ya tiene origen -- nunca se reinvestiga
            motivo_origen_gps = str(fila.get("motivo_origen_gps", "")).strip()
            if (
                motivo_origen_gps.startswith("DETENCION_REAL_FUERA_DE_TODA_GEOCERCA")
                or conflicto_gps_tiene_evidencia_real(motivo_origen_gps)
            ):
                continue  # evidencia GPS real y propia de este documento -- nunca se pisa
            cliente = normalizar_nombre_cliente(str(fila.get("cliente", "")).strip())
            if not cliente:
                continue
            observaciones = plantas_por_cliente.get(cliente, [])
            if len(observaciones) < _MINIMO_OBSERVACIONES_HISTORIAL_CLIENTE:
                continue
            plantas_distintas = set(observaciones)
            if len(plantas_distintas) != 1:
                continue  # historial en desacuerdo -- ambigüedad real, se abstiene
            planta_id = next(iter(plantas_distintas))
            planta = plantas_por_id.get(planta_id)
            if planta is None:
                continue
            destino_texto = str(fila.get("despachar_a_crudo", "") or fila.get("direccion_entrega", "")).strip()
            if _es_el_propio_destino(planta, destino_texto):
                continue  # traslado interno hacia la propia candidata -- no prueba que salió de ahí

            fila["planta_origen_id"] = planta.planta_id
            fila["planta_origen_nombre"] = planta.nombre
            fila["origen_determinado_por"] = FUENTE_HISTORIAL_CLIENTE
            fila["evidencia_origen"] = (
                f"CLIENTE={cliente};OBSERVACIONES_CONFIABLES={len(observaciones)};UNANIMES"
            )
            fila["estado_ruta"] = ""
            fila["motivo_ruta"] = ""
            fila["estado_operacional"] = (
                "OK" if fila.get("estado_documental", "") == "OK" and not destino_texto else "REQUIERE_REVISION"
            )
            actualizadas.append(str(fila.get("numero_guia", "")))
        if actualizadas:
            _escribir_filas_completas(ruta, filas)
    return {"filas_totales": len(filas), "guias_actualizadas": actualizadas}


def _firma_efectiva_bandeja(ruta: Path) -> tuple[str, ...] | None:
    """Firma semántica de las decisiones, sin metadatos volátiles del artefacto."""
    try:
        artefacto = json.loads(ruta.read_text(encoding="utf-8"))
        decisiones = artefacto.get("decisiones", [])
        if not isinstance(decisiones, list):
            return None
        return tuple(sorted(json.dumps(d, ensure_ascii=False, sort_keys=True) for d in decisiones))
    except (OSError, json.JSONDecodeError, TypeError):
        return None


def revalidar_y_regenerar_reporte(
    *, raiz_atlas, nombre_carpeta_reporte, reloj=None, proveedor_rutas=None,
    proveedor_rutas_fallback=None, comuna_manual_por_guia=None,
    guias_excluir_reintento_ruta=None, guias_objetivo=None,
):
    from atlas_core.alcance_revalidacion import alcance_guias
    dataset = Path(raiz_atlas)/'operacion/actual/analisis_completo_guias.csv'
    with alcance_guias(dataset,guias_objetivo):
        resultado = _revalidar_y_regenerar_reporte(
            raiz_atlas=raiz_atlas,nombre_carpeta_reporte=nombre_carpeta_reporte,reloj=reloj,
            proveedor_rutas=proveedor_rutas,proveedor_rutas_fallback=proveedor_rutas_fallback,
            comuna_manual_por_guia=comuna_manual_por_guia,
            guias_excluir_reintento_ruta=guias_excluir_reintento_ruta,
        )
        guias = guias_en_alcance(dataset)
        return {**resultado,'alcance':'GLOBAL' if guias is None else 'FOCAL',
                'guias_objetivo':None if guias is None else sorted(guias)}


def _revalidar_y_regenerar_reporte(
    *, raiz_atlas: str | Path, nombre_carpeta_reporte: str, reloj=None, proveedor_rutas=None,
    proveedor_rutas_fallback=None,
    comuna_manual_por_guia: dict[str, str] | None = None,
    guias_excluir_reintento_ruta: set[str] | None = None,
) -> dict[str, object]:
    """Orquesta la revalidación del dataset (R3.4 obra/destino + R3.6.2
    patente de vehículo, cada una restringida a su propio motivo) y, sólo
    si algo cambió, regenera el reporte oficial (`generar_reporte_viajes`)
    para que `reportes/actual`/Desktop dejen de mostrar un motivo ya
    resuelto -- sin OCR, usando exclusivamente el dataset ya persistido y
    los catálogos vigentes. Publica el nuevo `reporte_vigente` en
    `estado_operacion.json` mediante la misma infraestructura oficial que
    usa el CLI de reportes.

    `comuna_manual_por_guia` (Bloque CIERRE DE ORQUESTACIÓN, caso real
    Uruguay 15/`test_comuna_humana_rechaza_candidato_contradictorio_pero_
    persiste_la_direccion`): reenviado tal cual a `revalidar_ruta_sin_
    destino_calculado_sin_ocr` -- sin este parámetro, una segunda pasada
    de esta misma función (p. ej. la que ahora corre justo después de
    aplicar `REGISTRAR_DIRECCION`, ver `aplicar_decision_obra`) reintenta
    geocodificar esa guía SIN saber que un humano ya rechazó
    explícitamente un candidato por contradecir la comuna que escribió --
    y podía aceptar ese mismo candidato contradictorio en esta segunda
    pasada, revirtiendo en silencio un rechazo humano ya vigente. Nunca
    se infiere de otra fuente (ledger, catálogo): sólo la aplicación de
    decisión que ACABA de escribir esa comuna conoce este valor en el
    momento de esta llamada -- cualquier otro caller sigue con `None`
    (comportamiento idéntico al de siempre).

    `guias_excluir_reintento_ruta` (mismo bloque, caso real Puerta del
    Sol 83): reenviado tal cual a `revalidar_ruta_sin_destino_calculado_
    sin_ocr` -- guías que ya tuvieron, segundos antes y en la MISMA
    transacción, un intento real de esta misma revalidación (mismo
    origen, mismo `despachar_a_crudo`, mismo proveedor). Ver el
    docstring de esa función para el detalle completo; de nuevo, `None`
    para cualquier caller que no sea `aplicar_decision_obra` reprocesando
    su propia decisión recién aplicada.

    `proveedor_rutas_fallback` (Bloque P0 AISLAMIENTO DE CACHÉ/EVITAR
    SEGUNDO INTENTO, aditivo): reenviado tal cual a `revalidar_ruta_sin_
    destino_calculado_sin_ocr` -- antes esta función nunca lo exponía y
    cada caller quedaba atado al respaldo (Nominatim) predeterminado.
    `None` conserva ese mismo comportamiento; inyectarlo permite pruebas
    deterministas y a `aplicar_decisiones_multiples` propagar el mismo
    proveedor de respaldo que ya usó el intento inline."""
    # Bloque MÉTRICAS DE DURACIÓN -- caso real: "Aplicar decisión" tardaba
    # ~40s en Desktop antes de que la tarjeta cambiara, sin ningún log que
    # dijera dónde. Instrumentación pura (`time.perf_counter`, nunca
    # decide nada); ver `atlas_core.reconciliacion_estado_derivado` para
    # el desglose fino equivalente del otro tramo ("Actualizando
    # operación").
    _t_inicio_fase1 = time.perf_counter()
    raiz = Path(raiz_atlas)
    actual = raiz / "operacion" / "actual"
    catalogos = raiz / "catalogos_privados"
    dataset = actual / "analisis_completo_guias.csv"
    ruta_decisiones_inicial = actual / "decisiones_pendientes.json"
    firma_bandeja_inicial = _firma_efectiva_bandeja(ruta_decisiones_inicial)
    # Una decisión humana histórica ya contiene la evidencia documental y
    # canónica necesaria. Proyéctala en Incidencias sin OCR, sin tocar la
    # fila operacional y con el deduplicador ya existente del almacén.
    from atlas_core.aplicacion_decisiones import (
        reconciliar_incidencias_documentales_confirmadas_desde_ledger,
    )
    resultado_incidencias_confirmadas = (reconciliar_incidencias_documentales_confirmadas_desde_ledger(
        ruta_ledger=actual / "decisiones_aplicadas.json",
        ruta_incidencias=catalogos / "incidencias_documentales.json",
        reloj=reloj or (lambda: datetime.now(timezone.utc)),
    ) if guias_en_alcance(dataset) is None else {'omitido':'MANTENIMIENTO_GLOBAL'})
    # Patentes sustituidas automáticamente por la asignación vigente única de
    # un chofer inequívoco (distinta o ausente en la guía): incidencia
    # DETECTADA visible en Desktop (las confirmadas ya se registraron). En un
    # flujo focal (PULL, B1, ingreso) sólo las guías en alcance.
    alcance_incidencias_equipo = guias_en_alcance(dataset)
    if alcance_incidencias_equipo is None or alcance_incidencias_equipo:
        from atlas_core.equipo_operacional import (
            ResolutorEquipoOperacional, proyectar_incidencias_equipo_por_asignacion,
        )
        try:
            resultado_incidencias_confirmadas = {
                **resultado_incidencias_confirmadas,
                "equipo_por_asignacion": proyectar_incidencias_equipo_por_asignacion(
                    filas=[f for f in _leer_filas(dataset) if alcance_incidencias_equipo is None
                           or str(f.get("numero_guia", "")).strip() in alcance_incidencias_equipo],
                    resolutor=ResolutorEquipoOperacional(
                        carpeta_catalogos=catalogos, ruta_ledger=actual / "decisiones_aplicadas.json"),
                    ruta_incidencias=catalogos / "incidencias_documentales.json",
                    reloj=reloj or (lambda: datetime.now(timezone.utc)),
                ),
            }
        except (OSError, ValueError) as error:
            logger.warning("No se proyectaron incidencias de equipo operacional: %s", error)

    # Hallazgo Codex (diff Mobile -> reporte Desktop) -- un envío Mobile
    # nuevo que agrega una fila LIMPIA al dataset (sin motivo que ninguna
    # revalidación de abajo necesite tocar, sin cambio de bandeja) no
    # movía ni `guias_actualizadas` ni `bandeja_cambio_efectivo`: el
    # reporte simplemente nunca se regeneraba y esa guía quedaba invisible
    # en Desktop pese a estar ya persistida correctamente.
    #
    # Corrección Codex (2da ronda) -- `dataset_sha256` es histórico
    # (hash BINARIO de los bytes crudos del archivo, el mismo que ya
    # escriben/leen `estado_operacion`/`reconciliar_estado_derivado`) y
    # NUNCA se reinterpreta acá; se sigue leyendo/escribiendo tal cual,
    # sin alternar formatos. La comparación por FILAS reales
    # (`_huella_contenido_dataset`, tolera una línea en blanco inerte al
    # final -- a diferencia del hash crudo) vive en un campo APARTE
    # (`huella_filas_dataset`, ver Bloque R2.5 en `escribir_estado_
    # operacion`) que sólo esta función conoce -- nunca un segundo
    # reconciliador paralelo, sólo un campo adicional del mismo
    # manifiesto ya existente.
    #
    # Un manifiesto LEGACY (p. ej. escrito únicamente por `reconciliar_
    # estado_derivado`, que nunca conoció `huella_filas_dataset`) no trae
    # esa clave -- para ese caso se cae de vuelta al `dataset_sha256`
    # histórico, exactamente el mismo criterio de siempre, sin forzar una
    # regeneración falsa sólo por la migración a este código. Y si nunca
    # hubo NINGÚN reporte previo válido en disco, tampoco hay nada contra
    # qué comparar -- ese caso lo siguen cubriendo únicamente
    # `guias_actualizadas`/`bandeja_cambio_efectivo`, como siempre (nunca
    # fuerza una primera regeneración porque sí).
    from atlas_core.almacenamiento_portable import escribir_estado_operacion, leer_estado_operacion

    estado_previo = leer_estado_operacion(raiz=raiz)
    reporte_previo_valido = _reporte_vigente_valido(raiz, estado_previo)
    dataset_sha256_previo = estado_previo.get("dataset_sha256") if estado_previo else None
    huella_filas_previa = estado_previo.get("huella_filas_dataset") if estado_previo else None
    dataset_sha256_inicial = _sha256_archivo(dataset) if dataset.is_file() else None
    huella_filas_inicial = _huella_contenido_dataset(dataset)

    if not reporte_previo_valido:
        dataset_incorporo_cambios = False
    elif huella_filas_previa is not None:
        dataset_incorporo_cambios = huella_filas_inicial != huella_filas_previa
    else:
        dataset_incorporo_cambios = dataset_sha256_inicial != dataset_sha256_previo

    # Bloque R13 -- caso real 472238/472239 (TORRES OCARANZA LTDA): corre
    # ANTES que `revalidar_obra_destino_sin_ocr` a propósito -- si esta
    # rellena `cliente` desde `obra_destino` en esta misma pasada, la
    # comparación "obra == cliente" de abajo ya puede aprovecharlo sin
    # esperar un segundo ciclo de reconciliación.
    resultado_cliente_ausente = revalidar_cliente_ausente_por_obra_coincidente_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos,
    )
    # R3.6.2: cada revalidación es un pase atómico independiente que sólo
    # toca su propio motivo -- se ejecutan en secuencia (no anidadas) y son
    # conmutativas/idempotentes entre sí, así que el orden no importa. Se
    # combina el resultado para decidir si hace falta regenerar el reporte.
    from atlas_core.convergencia_destino_confirmado import revalidar_destinos_confirmados_convergentes
    resultado_convergencia_destino = revalidar_destinos_confirmados_convergentes(
        ruta_dataset=dataset, carpeta_catalogos=catalogos, guias_objetivo=guias_en_alcance(dataset),
        directorio_trazas=raiz / 'operacion' / 'trazas_ocr',
    )
    resultado_obra_destino = revalidar_obra_destino_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos, ruta_ledger=actual / "decisiones_aplicadas.json",
    )
    resultado_patente = revalidar_patente_sin_homologar_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos, ruta_ledger=actual / "decisiones_aplicadas.json",
    )
    # Chofer operacional fijado por un humano: una relectura no le devuelve
    # el motivo de identidad (`atlas_core.chofer_operacional`).
    from atlas_core.chofer_operacional import revalidar_motivos_choferes_operacionales_sin_ocr
    resultado_chofer_operacional = revalidar_motivos_choferes_operacionales_sin_ocr(ruta_dataset=dataset)
    # R4.8: mismo patrón, restringido a CLIENTE_SIN_CORROBORAR -- ver
    # `revalidar_cliente_sin_corroborar_sin_ocr`.
    resultado_cliente = revalidar_cliente_sin_corroborar_sin_ocr(
        ruta_dataset=dataset, ruta_ledger=actual / "decisiones_aplicadas.json",
    )
    # Codex 472623/472624 -- destino con evidencia B1 EXCLUSIVAMENTE
    # propia del documento, bloqueado sólo por un empaquetado de
    # evidencia vacío (nunca una evidencia genuinamente insuficiente).
    # Sin OCR, sin red.
    resultado_destino_propio = revalidar_destino_propio_respaldado_por_b1_sin_ocr(
        ruta_dataset=dataset,
    )
    # Bloque F (R4.10): limpieza retroactiva de destinos degradados/
    # absurdos que quedaron persistidos antes del fix de
    # `resolver_destino_entrega_validado` -- sin OCR, sin red.
    resultado_destino_contradicho = revalidar_destino_contra_comuna_documental_sin_ocr(
        ruta_dataset=dataset,
    )
    # Bloque CONFIRMACIÓN D2 -- caso real 472044: hermana de la anterior,
    # misma filosofía (limpieza retroactiva, sin OCR, sin red, nunca toca
    # motivo_ruta/estado_ruta), para filas SIN ruta calculada cuya
    # `direccion_entrega` quedó a nivel comuna (sin número de calle)
    # mientras `despachar_a_crudo` sí lo trae -- `revalidar_ruta_sin_
    # destino_calculado_sin_ocr` sólo refresca esta columna cuando el
    # MOTIVO cambia entre reintentos; una fila estable en el mismo motivo
    # técnico (p. ej. `CONFIANZA_INSUFICIENTE`) podía quedar con la
    # etiqueta degradada para siempre.
    resultado_destino_sin_numero = revalidar_destino_operacional_sin_numero_de_calle_sin_ocr(
        ruta_dataset=dataset,
    )
    # Bloque CIERRE LOGÍSTICA RESIDUAL -- corre ANTES que R18 y que la
    # revalidación de ruta a propósito: si la propia etiqueta del destino
    # CONFIRMADO quedó degradada en el catálogo (caso real 472044), Vía
    # A/Vía C nunca podrán emparejarlo contra el texto documental sin
    # importar cuántas veces se reintente geocodificación después -- hay
    # que corregir la IDENTIDAD antes de intentar resolver la RUTA.
    resultado_destino_confirmado_ledger = (revalidar_destino_confirmado_desde_ledger_sin_ocr(
        carpeta_catalogos=catalogos, ruta_ledger=actual / "decisiones_aplicadas.json",
    ) if guias_en_alcance(dataset) is None else {'omitido':'MANTENIMIENTO_GLOBAL'})
    # Bloque CORRECCIÓN ESTRUCTURAL DE ORIGEN DOCUMENTAL AZA -- causa raíz
    # real (464367): un origen determinado ÚNICAMENTE por
    # `evidencia_origen="ENCABEZADO_GUIA"` (membrete/casa matriz
    # societaria) nunca se revertía sola en esta pasada tampoco -- misma
    # función ya usada en `reconciliar_estado_derivado`, ahora también
    # aquí para que cualquier consumidor de esta orquestación (no sólo la
    # carga automática de Desktop) converja igual. Corre ANTES de todo lo
    # demás de este bloque de origen, a propósito -- mismo orden ya usado
    # en `reconciliar_estado_derivado` (ver esa función): un origen
    # recién revertido merece la misma oportunidad de resolverse por
    # categoría/eliminación/vecinos en ESTA misma pasada.
    resultado_origen_encabezado = revalidar_origen_encabezado_no_confiable_sin_ocr(ruta_dataset=dataset)
    # Bloque CIERRE ORIGEN GPS -- causa raíz real (472224): hermana de la
    # limpieza de arriba, misma filosofía -- un origen confirmado por
    # `resolver_planta_origen_gps` ANTES del fix que exige contacto
    # temporal real (nunca "único candidato" tratado como sinónimo de
    # "válido") queda con la firma exacta de ese bug para siempre si
    # nadie lo reintenta. Corre justo después de la limpieza de
    # encabezado, mismo motivo: una fila recién corregida merece la
    # misma oportunidad de resolverse (o de quedar honestamente sin
    # origen) en ESTA misma pasada, antes de la familia de reglas por
    # categoría/hermano/vecinos/historial de abajo.
    resultado_origen_gps_candidato_unico = revalidar_origen_gps_candidato_unico_sin_contacto_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos,
    )
    # Bloque R2.3 (adición) -- intenta resolver origen por eliminación de
    # categoría ANTES de la revalidación de ruta más abajo, a propósito:
    # con `planta_origen_id` ya resuelto, esa misma pasada puede calcular
    # distancia/tiempo reales en vez de dejarlo para una corrida aparte.
    # Bloque CIERRE DE ORQUESTACIÓN -- corrige una discrepancia real entre
    # el comentario original de este bloque (que siempre dijo "ANTES de
    # la revalidación de ruta") y el orden en que el código realmente
    # corría (después) -- nunca ejercitada hasta que `aplicar_decision_
    # obra` empezó a invocar esta función completa tras `REGISTRAR_
    # DIRECCION` (caso real 472477): un origen recién resuelto aquí
    # llegaba demasiado tarde para que la ruta, más abajo EN LA MISMA
    # pasada, pudiera aprovecharlo.
    resultado_origen_eliminacion = revalidar_origen_por_eliminacion_categoria_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos,
    )
    # Bloque ORIGEN V3 -- CONVERGENCIA DE EVIDENCIA ANTES DE PREGUNTAR:
    # corre DESPUÉS de revertir un encabezado no confiable (arriba), a
    # propósito -- una fila recién revertida (planta_origen_id vacío,
    # ORIGEN_NO_DETERMINADO) merece la misma oportunidad de resolverse
    # por categoría/destino en la MISMA pasada, nunca esperar a una
    # corrida aparte.
    #
    # Bloque CIERRE PRECEDENCIA ORIGEN (caso real 472037) -- corre ANTES
    # que el patrón de vecinos temporales (más abajo), a propósito: una
    # regla documental determinística (categoría de carga -> ÚNICA planta
    # compatible, declarada en el catálogo) es evidencia más fuerte que
    # un patrón inferido de OTROS viajes del mismo vehículo -- si ambas
    # pudieran resolver esta misma fila, la regla documental nunca debe
    # perder sólo por el orden en que casualmente corrieron. Con la
    # categoría ya resuelta aquí, el patrón de vecinos (que exige
    # `planta_origen_id` vacío) se abstiene solo, igual que ante un
    # origen ya confirmado por cualquier otra vía.
    resultado_origen_categoria = revalidar_origen_por_categoria_sin_candidato_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos,
    )
    # Bloque CAPABILITY SUITE DE ORIGEN -- corre DESPUÉS de la regla
    # documental por categoría, a propósito: así un hermano de
    # transporte que la categoría acaba de resolver ya está disponible
    # para propagarse, en la MISMA pasada, a cualquier otro documento
    # del mismo transporte sin categoría propia (caso real 0000354651,
    # 472276/472277). Sigue siendo evidencia MÁS fuerte que categoría en
    # términos absolutos (es el mismo evento físico, no una regla
    # inferida) -- el orden aquí es sólo para maximizar cuántas filas
    # convergen en una sola pasada, nunca una jerarquía de fuerza.
    resultado_origen_hermano_transporte = revalidar_origen_por_documento_hermano_de_transporte_sin_ocr(
        ruta_dataset=dataset,
    )
    # Bloque CIERRE DE ORQUESTACIÓN (caso real 472037) -- corre ANTES que
    # el patrón de vecinos, a propósito: limpia cualquier origen ya
    # persistido que el patrón de vecinos haya fijado por encima de
    # evidencia GPS real y propia del documento (conflicto real entre
    # plantas, o detención real) -- así el patrón de vecinos, si corre
    # de nuevo en esta misma pasada, ve la fila ya revertida y se
    # abstiene igual que lo haría con una fila nunca tocada (ver la
    # guarda ya agregada en esa misma función).
    resultado_origen_vecinos_contra_evidencia_propia = revalidar_origen_vecinos_gps_contra_evidencia_propia_real_sin_ocr(
        ruta_dataset=dataset,
    )
    # Bloque FINAL CORE V1 -- caso real 464981: corre ANTES que la
    # revalidación de ruta a propósito -- resuelve la PLANTA (vecinos
    # temporales GPS del mismo vehículo) para que la revalidación de
    # ruta, más abajo, ya tenga `planta_origen_id` con qué intentar
    # geocodificación/routing en esta MISMA pasada. Corre DESPUÉS de la
    # regla documental por categoría (arriba), a propósito -- ver Bloque
    # CIERRE PRECEDENCIA ORIGEN.
    resultado_origen_vecinos = revalidar_origen_por_vecinos_temporales_gps_sin_ocr(ruta_dataset=dataset)
    # Bloque CAPABILITY SUITE DE ORIGEN (caso real 472477) -- última vía
    # automática antes de escalar a `ORIGEN_NO_CONFIRMADO`: convergencia
    # ABSOLUTA de origen en TODO el historial confiable de este mismo
    # cliente (sin ventana temporal, a diferencia del patrón de
    # vecinos) -- corre DESPUÉS de esa función, a propósito, porque es
    # una evidencia de negocio (relación comercial), no física
    # (vehículo/GPS).
    resultado_origen_historial_cliente = revalidar_origen_por_historial_de_cliente_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos,
    )
    # Bloque FINAL CORE V1 -- caso real 460807/472008 (AUSIN SAN
    # BERNARDO): corre ANTES también -- resuelve un punto operacional
    # por convergencia GPS histórica cuando la dirección postal no es
    # geocodificable por ningún proveedor, calculando la ruta
    # directamente (no depende de la revalidación de ruta genérica de
    # abajo, que sí necesita un candidato geocodificado).
    resultado_ruta_convergencia_gps = revalidar_ruta_por_convergencia_gps_historica_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos, proveedor_rutas=proveedor_rutas,
    )
    # Codex 464784 (URUGUAY 15) -- reutiliza una ruta YA CALCULADA de un
    # documento hermano de la MISMA obra+planta con la MISMA calle+número
    # y comuna explícita sin contradicción. Sin OCR, sin red -- corre
    # ANTES de los bloques de geocodificación de abajo.
    resultado_ruta_historial_obra = revalidar_ruta_por_historial_de_obra_sin_ocr(
        ruta_dataset=dataset,
    )
    # Bloque RESOLUCIÓN R18 -- corre ANTES que la revalidación de ruta a
    # propósito: un destino recién geocodificado aquí (confirmado por
    # Javier, pero sin coordenadas hasta ahora) es exactamente lo que Vía
    # A necesita para desbloquear, en esta misma pasada, cualquier guía
    # hermana que comparta esa dirección -- ver docstring de la función.
    resultado_destinos_confirmados = (revalidar_destinos_confirmados_sin_coordenadas_sin_ocr(
        carpeta_catalogos=catalogos, proveedor_rutas=proveedor_rutas,
    ) if guias_en_alcance(dataset) is None else {'omitido':'MANTENIMIENTO_GLOBAL'})
    # Bloque DESTINO HUMANO YA CONFIRMADO (Codex 472037) -- corre justo
    # ANTES de la revalidación de ruta, a propósito: un `despachar_a_
    # crudo` recién llenado aquí desde una confirmación humana YA
    # registrada en el ledger (que nunca pudo aplicarse porque el origen
    # seguía bloqueado en ese momento) es exactamente el dato fresco que
    # la revalidación de ruta, justo abajo EN LA MISMA pasada, necesita
    # para intentar geocodificar/rutear -- mismo criterio que ya rige
    # todo este bloque (una capacidad recién resuelta merece la misma
    # oportunidad de propagarse en la pasada actual, nunca esperar a una
    # corrida aparte).
    resultado_destino_vacio_confirmado = revalidar_destino_vacio_confirmado_por_documento_sin_ocr(
        ruta_dataset=dataset, ruta_ledger=actual / "decisiones_aplicadas.json",
    )
    # Bloque LOGÍSTICA L1 -- caso real (11 viajes sin km/tiempo pese a
    # tener origen+destino documental ya persistidos): a diferencia de
    # las revalidaciones anteriores, ÉSTA sí puede tocar red (geocodificación/
    # routing, con caché -- nunca vuelve a leer el documento). Se ejecuta
    # AL FINAL, después de que cliente/obra/destino Y origen ya quedaron
    # al día en esta misma pasada (una obra recién corroborada, o un
    # origen recién resuelto por categoría, puede ser exactamente lo que
    # faltaba para intentar de nuevo con datos frescos). Origen+destino
    # confiables nunca deben depender de que alguien corra un script
    # aparte -- "Atlas debe automáticamente".
    resultado_ruta = revalidar_ruta_sin_destino_calculado_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos, proveedor_rutas=proveedor_rutas,
        proveedor_rutas_fallback=proveedor_rutas_fallback,
        comuna_manual_por_guia=comuna_manual_por_guia,
        guias_excluir_reintento=guias_excluir_reintento_ruta,
    )
    # Bloque LOGÍSTICA L1 -- caso real 472044/472227/472247: filas YA con
    # `RUTA_CALCULADA` nunca pasan por la revalidación anterior (no lo
    # necesitan) -- si su etiqueta quedó degradada (persistida antes del
    # fix de especificidad), sólo esta pasada la corrige. Nunca toca
    # km/tiempo/coordenadas -- sólo la etiqueta.
    resultado_direccion_degradada = revalidar_direccion_entrega_degradada_sin_ocr(ruta_dataset=dataset)
    # Bloque FIX FINAL DE ACEPTACION -- caso real 472247/472212: corre
    # DESPUÉS de la anterior a propósito (esa ya deja `direccion_entrega`
    # igual al texto documental específico cuando corresponde; ésta
    # revisa si ESE texto, a su vez, tiene una variante más limpia entre
    # los documentos hermanos del mismo cliente o los destinos ya
    # CONFIRMADOS).
    resultado_direccion_hermanos = revalidar_direccion_entrega_por_documentos_hermanos_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos,
    )
    # Bloque R2.3 -- cierra la brecha entre las reglas de extracción de R2.2
    # y los datos YA PERSISTIDOS de un documento procesado ANTES de ese
    # bloque (casos reales 464511/464489). Corre ANTES de la reconciliación
    # de motivo/destino de arriba a propósito: con el sufijo de RUT ya
    # retirado, la comparación "calle confirmada dentro del texto
    # documental" de esa función trabaja sobre el texto real, no el
    # contaminado.
    resultado_destino_rut_pegado = revalidar_destino_rut_pegado_persistido_sin_ocr(
        ruta_dataset=dataset,
    )
    resultado_material_estampado = revalidar_material_estampado_persistido_sin_ocr(
        ruta_dataset=dataset,
    )
    resultado_motivo_destino_resuelto = revalidar_motivo_destino_ya_confirmado_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos,
    )
    # Bloque R2.5 -- REQUIERE_REVISION ACCIONABLE: corre en cualquier
    # punto de esta secuencia (no depende de ni alimenta ninguna otra
    # revalidación de esta pasada) -- reconcilia `CONFLICTO_FECHA` a
    # nivel de viaje cuando la evidencia de "mismo transporte + patrón de
    # lote" ya alcanza (ver docstring), para que un viaje no quede
    # REQUIERE_REVISION huérfano (sin decisión pendiente ni dependencia
    # técnica) por un solo dígito de OCR.
    resultado_fecha_transporte = revalidar_fecha_documental_por_transporte_compartido_sin_ocr(
        ruta_dataset=dataset,
    )
    # Bloque FECHA POR TELEMETRÍA -- caso real 0000354651 (472276/472277):
    # hermana de la anterior para el patrón que ESA función deliberadamente
    # no cubre (un dígito del DÍA, no del año) -- aquí la evidencia es
    # telemetría GPS propia ya persistida, más fuerte que un conteo de
    # OCR. Corre justo después, mismo criterio de ubicación.
    resultado_fecha_telemetria = revalidar_fecha_por_telemetria_de_transporte_compartido_sin_ocr(
        ruta_dataset=dataset,
    )
    # Bloque FIX RUT AUSENTE/INVÁLIDO -- deliberadamente NO conectado
    # aquí: esta orquestación corre transitivamente dentro de
    # `aplicar_decision_obra` (toda aplicación de CUALQUIER decisión la
    # dispara), así que conectarla acá le da un alcance mucho mayor al
    # "bloque mínimo" pedido -- cada aplicación de decisión, de cualquier
    # tipo, en cualquier operación, quedaría revisando RUT de chofer de
    # TODAS las filas. Vive sólo en `reconciliar_estado_derivado` (la
    # carga automática de Desktop), que es donde el caso real (464367)
    # necesita que corra.
    # Bloque CONVERGENCIA DE ESTADO -- causa raíz sistémica real (viaje
    # 0000355433): cada revalidación de arriba retira SU PROPIO motivo de
    # `motivos_revision_documento` (y, cada una por su cuenta, reimplementa
    # el cálculo de `indicador_revision`/`estado_documental`/
    # `estado_operacional` -- varias de forma incompleta, ver docstring de
    # `revalidar_indicadores_documentales_sin_ocr`). Corre AL FINAL, una
    # sola vez, DESPUÉS de que `motivos_revision_documento` y `estado_ruta`
    # ya reflejan el resultado definitivo de TODAS las revalidaciones de
    # esta misma pasada -- nunca decide si un motivo sigue vigente, sólo
    # hace que los tres campos deriven, siempre, de esa misma fuente ya
    # canónica.
    resultado_indicadores = revalidar_indicadores_documentales_sin_ocr(ruta_dataset=dataset)
    from atlas_core.coherencia_comuna_derivada import revalidar_comunas_confirmadas
    resultado_comuna_confirmada = revalidar_comunas_confirmadas(
        ruta_dataset=dataset, carpeta_catalogos=catalogos, guias_objetivo=guias_en_alcance(dataset),
    )
    guias_actualizadas = sorted(
        set(resultado_comuna_confirmada["guias_actualizadas"])
        | set(resultado_obra_destino["guias_actualizadas"])
        | set(resultado_convergencia_destino["guias_actualizadas"])
        | set(resultado_patente["guias_actualizadas"])
        | set(resultado_chofer_operacional["guias_actualizadas"])
        | set(resultado_cliente["guias_actualizadas"])
        | set(resultado_destino_contradicho["guias_actualizadas"])
        | set(resultado_destino_sin_numero["guias_actualizadas"])
        | set(resultado_cliente_ausente["guias_actualizadas"])
        | set(resultado_ruta["guias_actualizadas"])
        | set(resultado_direccion_degradada["guias_actualizadas"])
        | set(resultado_direccion_hermanos["guias_actualizadas"])
        | set(resultado_motivo_destino_resuelto["guias_actualizadas"])
        | set(resultado_origen_gps_candidato_unico["guias_actualizadas"])
        | set(resultado_origen_hermano_transporte["guias_actualizadas"])
        | set(resultado_origen_vecinos_contra_evidencia_propia["guias_actualizadas"])
        | set(resultado_origen_vecinos["guias_actualizadas"])
        | set(resultado_origen_historial_cliente["guias_actualizadas"])
        | set(resultado_ruta_convergencia_gps["guias_actualizadas"])
        | set(resultado_destino_rut_pegado["guias_actualizadas"])
        | set(resultado_material_estampado["guias_actualizadas"])
        | set(resultado_origen_eliminacion["guias_actualizadas"])
        | set(resultado_fecha_transporte["guias_actualizadas"])
        | set(resultado_origen_encabezado["guias_actualizadas"])
        | set(resultado_origen_categoria["guias_actualizadas"])
        | set(resultado_indicadores["guias_actualizadas"])
    )
    resultado_revalidacion: dict[str, object] = {
        "filas_totales": resultado_patente["filas_totales"],
        "guias_actualizadas": guias_actualizadas,
        "dataset_incorporo_cambios": dataset_incorporo_cambios,
        "obra_destino": resultado_obra_destino,
        "patente": resultado_patente,
        "cliente": resultado_cliente,
        "direccion_degradada": resultado_direccion_degradada,
        "direccion_hermanos": resultado_direccion_hermanos,
        "motivo_destino_resuelto": resultado_motivo_destino_resuelto,
        "destino_contradicho": resultado_destino_contradicho,
        "destino_sin_numero": resultado_destino_sin_numero,
        "destinos_confirmados_convergentes": resultado_convergencia_destino,
        "cliente_ausente": resultado_cliente_ausente,
        "destino_confirmado_ledger": resultado_destino_confirmado_ledger,
        "origen_vecinos_gps_contra_evidencia_propia": resultado_origen_vecinos_contra_evidencia_propia,
        "origen_gps_candidato_unico": resultado_origen_gps_candidato_unico,
        "origen_hermano_transporte": resultado_origen_hermano_transporte,
        "origen_vecinos_temporales_gps": resultado_origen_vecinos,
        "origen_historial_cliente": resultado_origen_historial_cliente,
        "ruta_convergencia_gps_historica": resultado_ruta_convergencia_gps,
        "destinos_confirmados_geocodificados": resultado_destinos_confirmados,
        "destino_vacio_confirmado": resultado_destino_vacio_confirmado,
        "ruta": resultado_ruta,
        "destino_rut_pegado": resultado_destino_rut_pegado,
        "material_estampado": resultado_material_estampado,
        "origen_eliminacion_categoria": resultado_origen_eliminacion,
        "fecha_transporte_compartido": resultado_fecha_transporte,
        "origen_encabezado_no_confiable": resultado_origen_encabezado,
        "origen_categoria_sin_candidato": resultado_origen_categoria,
        "indicadores_documentales": resultado_indicadores,
        "incidencias_documentales_confirmadas": resultado_incidencias_confirmadas,
    }

    # Bloque R11 -- causa raíz de "la decisión quedó obsoleta porque cambió
    # el dataset" reapareciendo indefinidamente (caso real: catch-up de R10
    # aplicado directo contra producción, sin pasar por `aplicar_decision_obra`):
    # esta función podía cambiar el dataset (arriba) sin nunca republicar
    # `decisiones_pendientes.json` -- su `dataset_sha256` grabado quedaba
    # apuntando al dataset ANTERIOR, y la comprobación de obsolescencia de
    # `aplicar_decision_obra` (que compara ese hash contra el dataset actual,
    # a nivel de archivo completo -- nunca por documento) empezaba a
    # rechazar TODAS las decisiones pendientes, no sólo las de la guía que
    # cambió. "Refrescar datos" en Desktop sólo relee archivos -- nunca
    # revalida -- así que sin este bloque el usuario quedaba atrapado para
    # siempre. Se regenera SIEMPRE que se llega hasta aquí (barato, sin OCR,
    # sin red, idempotente si nada cambió) -- nunca condicionado a
    # `guias_actualizadas`: el hash pudo quedar desincronizado en una
    # corrida ANTERIOR de esta misma función, no sólo en la actual.
    from atlas_core.decisiones_pendientes import (
        NOMBRE_ARTEFACTO, NOMBRE_LOCK_DECISIONES_PENDIENTES,
        _generar_artefacto_sin_lock, regenerar_decisiones_persistidas,
    )
    ruta_decisiones = actual / NOMBRE_ARTEFACTO
    if ruta_decisiones.is_file():
        # Bloque FIX DE ACEPTACION -- caso real 460861: una `OBRA_
        # DESCONOCIDA` YA PERSISTIDA (de una corrida anterior a este fix)
        # cuya única causa era una variación ortográfica/OCR menor contra
        # una obra ya CONFIRMADA del mismo cliente se retira aquí, ANTES
        # de la regeneración de abajo (para que la lista base que ésta
        # recibe ya no la incluya). Sin OCR, sin red -- sólo catálogo y
        # decisiones ya persistidas.
        resultado_obra_por_variacion = revalidar_obra_desconocida_por_variacion_ortografica_sin_ocr(
            ruta_decisiones=ruta_decisiones, carpeta_catalogos=catalogos, ruta_dataset=dataset,
        )
        if resultado_obra_por_variacion["decisiones_resueltas"]:
            resultado_revalidacion["obra_por_variacion_ortografica"] = resultado_obra_por_variacion
        try:
            bandeja_previa = json.loads(ruta_decisiones.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            bandeja_previa = None
        if bandeja_previa is not None:
            # Bloque RESOLUCIÓN R18 -- causa raíz real de "requiere
            # confirmación humana + 0 decisiones en Revisión de Atlas"
            # (casos 460807/472008/472037/472044/472073/472163):
            # `detectar_decisiones_origen_sin_ocr`/`_destino_no_resuelto_
            # sin_ocr`/`_cliente_ausente_sin_ocr` (Bloques ORIGEN D1/R6
            # A-B-E/R9) ya existían, ya probadas, cada una con su propia
            # función `reconciliar_decisiones_*` -- pero NINGUNA de esas
            # tres estaba conectada al auto-republicado de la bandeja que
            # esta función SÍ corre siempre (después de cada revalidación
            # retroactiva de ruta/destino/origen). Sólo se PODABAN
            # decisiones ya publicadas; nunca se DESCUBRÍAN candidatas
            # nuevas que la revalidación de arriba acababa de habilitar.
            # Mismo patrón ya usado 3 veces por separado -- unificado aquí
            # para que corra siempre, automáticamente, sin script manual.
            # `generar_artefacto` deduplica por `decision_id` (determinista
            # por evidencia) -- nunca produce una tarjeta repetida ni
            # resucita una ya cerrada en el ledger.
            candidatas_nuevas = [
                *detectar_decisiones_chofer_sin_corroborar_sin_ocr(raiz_atlas=raiz),
                *detectar_decisiones_origen_sin_ocr(raiz_atlas=raiz),
                *detectar_decisiones_destino_no_resuelto_sin_ocr(raiz_atlas=raiz),
                *detectar_decisiones_cliente_ausente_sin_ocr(raiz_atlas=raiz),
            ]
            kwargs_artefacto = {"reloj": reloj} if reloj is not None else {}
            # Bloque CONSISTENCIA OPERACIONAL -- `bandeja_previa` (leída
            # arriba, línea 3070, sólo como precondición de "¿hay algo que
            # republicar?") puede haber quedado obsoleta mientras se
            # calculaban `candidatas_nuevas` -- se relee FRESCA dentro del
            # lock, justo antes de fusionar y publicar.
            with bloqueo_sesion(ruta_decisiones.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
                try:
                    bandeja_fresca = json.loads(ruta_decisiones.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    bandeja_fresca = {"decisiones": []}
                restantes = regenerar_decisiones_persistidas(
                    decisiones=[*bandeja_fresca.get("decisiones", []), *candidatas_nuevas],
                    carpeta_catalogos=catalogos, ruta_dataset=dataset,
                )
                _generar_artefacto_sin_lock(
                    ruta_dataset=dataset, carpeta_catalogos=catalogos, decisiones=restantes,
                    ruta_salida=ruta_decisiones, **kwargs_artefacto,
                )
            resultado_revalidacion["bandeja_republicada"] = True
            resultado_revalidacion["decisiones_candidatas_descubiertas"] = len(candidatas_nuevas)

    firma_bandeja_final = _firma_efectiva_bandeja(ruta_decisiones)
    bandeja_cambio_efectivo = firma_bandeja_final != firma_bandeja_inicial
    resultado_revalidacion["bandeja_cambio_efectivo"] = bandeja_cambio_efectivo
    _tiempos_ms_fase1 = {"bateria_revalidadores_ms": round((time.perf_counter() - _t_inicio_fase1) * 1000, 1)}
    resultado_revalidacion["tiempos_ms"] = _tiempos_ms_fase1

    if not guias_actualizadas and not bandeja_cambio_efectivo and not dataset_incorporo_cambios:
        return {**resultado_revalidacion, "reporte_regenerado": False}

    from atlas_core.publicacion_reportes import ruta_reporte_automatico
    salida = ruta_reporte_automatico(raiz, nombre_carpeta_reporte)
    kwargs = {"carpeta_catalogos": catalogos, "ruta_ledger": actual / "decisiones_aplicadas.json"}
    if reloj is not None:
        kwargs["reloj"] = reloj
    # Bloque CONSISTENCIA OPERACIONAL, Sección 3 -- publicación
    # VERSIONADA: se captura la huella del dataset justo ANTES de generar
    # el reporte y se vuelve a comprobar justo DESPUÉS -- si otra
    # operación real (una decisión humana, un reproceso, otra
    # revalidación) cambió el dataset mientras `generar_reporte_viajes`
    # corría, este reporte YA NO corresponde al dataset vigente: nunca se
    # publica como `reporte_vigente`. Se descarta la carpeta recién
    # creada (huérfana, nunca "vigente") y se retorna sin publicar --
    # `reporte_regenerado=False` con el motivo explícito, nunca una
    # mentira. El próximo ciclo natural de reconciliación (esta misma
    # función, ya idempotente, ya se dispara en cada carga de Desktop y
    # tras cada envío Mobile) converge con el dataset ya estable.
    huella_para_publicar = _sha256_archivo(dataset) if dataset.is_file() else None
    _t_inicio_reporte = time.perf_counter()
    manifest = generar_reporte_viajes(dataset, salida, **kwargs)
    _tiempos_ms_fase1["generar_reporte_ms"] = round((time.perf_counter() - _t_inicio_reporte) * 1000, 1)
    _tiempos_ms_fase1["total_ms"] = round((time.perf_counter() - _t_inicio_fase1) * 1000, 1)
    huella_tras_reporte = _sha256_archivo(dataset) if dataset.is_file() else None
    if huella_tras_reporte != huella_para_publicar:
        import shutil
        shutil.rmtree(salida, ignore_errors=True)
        return {
            **resultado_revalidacion, "reporte_regenerado": False,
            "motivo": "DATASET_AVANZO_DURANTE_GENERACION_REPORTE",
        }
    # Se graban AMBAS huellas vigentes del dataset (post-revalidaciones de
    # esta misma pasada, que pueden haberlo modificado) para que la
    # PRÓXIMA corrida tenga un punto de comparación correcto y la
    # detección de arriba siga siendo idempotente (una corrida sin
    # cambios reales no vuelve a regenerar): `dataset_sha256` con el
    # mismo hash binario histórico de siempre (compatible con
    # `reconciliar_estado_derivado` y cualquier otro consumidor
    # existente) y `huella_filas_dataset`, aparte, con la huella
    # semántica por filas que usa esta función. Ambas se calculan sobre
    # la MISMA lectura ya verificada arriba -- nunca una relectura
    # adicional que podría, en teoría, ver una versión distinta.
    huella_filas_final = _huella_contenido_dataset(dataset)
    # Bloque P1 ELIMINAR DOBLE RECONCILIACIÓN -- las 18 funciones de
    # `FUNCIONES_BATERIA_COMPARTIDA` (subconjunto auditado, función por
    # función, que también corre dentro de `reconciliar_estado_derivado`
    # con los MISMOS argumentos) ya corrieron arriba, sobre el dataset que
    # `huella_para_publicar` describe. Se estampa la firma AQUÍ (dataset
    # ya final, misma lectura verificada que se acaba de usar para
    # publicar) para que Fase 2, si corre inmediatamente después sin que
    # nada más haya tocado dataset/catálogos/ledger/reglas, pueda
    # abstenerse de repetirlas. Import diferido -- evita el ciclo con
    # `reconciliacion_estado_derivado` (que sí importa de este módulo al
    # cargar).
    from atlas_core.capacidades_reevaluacion import versiones_actuales as _versiones_cap_actuales_p1
    from atlas_core.frescura_reconciliacion import calcular_firma_bateria_compartida
    from atlas_core.reconciliacion_estado_derivado import RULESET_VERSION as _RULESET_VERSION_P1
    firma_bateria_compartida = calcular_firma_bateria_compartida(
        dataset=dataset, carpeta_catalogos=catalogos, ruta_ledger=actual / "decisiones_aplicadas.json",
        ruleset_version=_RULESET_VERSION_P1, versiones_capacidades=_versiones_cap_actuales_p1(),
    )
    escribir_estado_operacion(
        reporte_vigente=salida,
        dataset_operacional=dataset,
        decisiones_pendientes=(ruta_decisiones if ruta_decisiones.is_file() else None),
        dataset_sha256=huella_para_publicar,
        huella_filas_dataset=huella_filas_final,
        firma_bateria_compartida=(firma_bateria_compartida if guias_en_alcance(dataset) is None else None),
        raiz=raiz,
    )
    # Actualización incremental portable desde el dataset ya verificado;
    # nunca reabre ni modifica los reportes publicados.
    # Un registro ilegible/incompatible u ocupado nunca se sobrescribe ni
    # interrumpe la regeneración: queda informado por su código. Antes de
    # completar la migración no se escribe nada (los snapshots siguen siendo
    # la fuente y catalogos_privados -- custodiado por Cloud -- no cambia).
    from atlas_core.registro_relaciones_operacionales import (
        RegistroRelacionesError, incorporar_dataset, requiere_incorporacion_dataset,
    )
    try:
        if requiere_incorporacion_dataset(raiz):
            resultado_revalidacion["registro_relaciones"] = incorporar_dataset(raiz, dataset)
        else:
            resultado_revalidacion["registro_relaciones"] = {"omitido": "MIGRACION_NO_COMPLETA"}
    except RegistroRelacionesError as error_registro:
        resultado_revalidacion["registro_relaciones"] = {"bloqueado": error_registro.codigo}
    except (OSError, ValueError, TypeError):
        resultado_revalidacion["registro_relaciones"] = {"bloqueado": "ESCRITURA_REGISTRO_FALLO"}
    return {**resultado_revalidacion, "reporte_regenerado": True, "reporte_vigente": str(salida)}


def detectar_decisiones_destino_historicas_sin_ocr(
    *, raiz_atlas: str | Path,
) -> list[dict[str, object]]:
    """R3.4.3: reconciliación histórica, READ-ONLY -- nunca escribe nada.

    Para cada aplicación ``OBRA_DESCONOCIDA``/``REGISTRAR`` ya persistida en
    el ledger (``decisiones_aplicadas.json``) -- una obra que Atlas ya
    conoce porque Javier la registró, antes de que R3.4.2 existiera --
    reconstruye, si corresponde, la decisión ``DESTINO_SIN_CONFIRMAR`` que
    R3.4.2 habría generado en el momento de aplicar si el fix ya hubiera
    existido. Reutiliza exclusivamente identidad canónica ya persistida por
    Atlas: ``obra_id``/``cliente_id`` vienen del propio ledger (nunca se
    infieren por nombre); el destino documental viene de la fila del
    dataset con el MISMO ``numero_guia`` que el ledger asocia a esa
    aplicación -- la misma clave exacta que todo el resto del sistema usa
    para correlacionar decisión <-> documento, nunca coincidencia de texto
    ni heurística. Sin OCR, sin volver a leer nada del documento original.

    Elegibilidad (todas deben cumplirse; ante cualquier duda se abstiene,
    nunca inventa ni adivina):
      - la obra referenciada por el ledger existe y sigue ``ACTIVA``;
      - el cliente referenciado por el ledger existe y sigue ``ACTIVO``;
      - existe EXACTAMENTE una fila en el dataset con ese ``numero_guia``
        (cero o varias -> correlación no confiable, se descarta);
      - esa fila trae ``obra_destino`` documental que normaliza EXACTO (sin
        fuzzy, misma comparación que usa el resto del módulo obra/destino)
        al nombre canónico o a un alias de la MISMA obra que el ledger
        asoció -- si no coincide, la fila no corrobora ser el mismo hecho
        y se descarta (nunca se asume);
      - esa fila trae ``despachar_a_crudo`` no ausente -- si no lo trae, no
        hay destino documental que preguntar (CASO C, no se inventa nada);
      - CASO A (la obra ya tiene una relación ``CONFIRMADA`` única): se
        delega en `decision_destino_para_obra_registrada`, que se abstiene
        -- no hay pregunta redundante que hacer.

    No decide ni publica nada por sí sola: sólo devuelve decisiones
    candidatas. Igual que el resto del sistema, la idempotencia y la
    no-resurrección de decisiones ya terminales las garantiza
    `generar_artefacto` al publicar (filtra contra el ledger) -- no esta
    función.
    """
    raiz = Path(raiz_atlas)
    catalogos = raiz / "catalogos_privados"
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    ledger_ruta = actual / "decisiones_aplicadas.json"

    try:
        ledger = json.loads(ledger_ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    registros_obra = [
        a for a in ledger.get("aplicaciones", [])
        if a.get("tipo") == "OBRA_DESCONOCIDA" and a.get("accion") == "REGISTRAR"
        and a.get("obra_id") and a.get("cliente_id")
    ]
    if not registros_obra:
        return []

    try:
        filas = _leer_filas(dataset)
    except (OSError, ValueError):
        return []
    filas_por_guia: dict[str, list[dict[str, str]]] = {}
    for fila in filas:
        filas_por_guia.setdefault(str(fila.get("numero_guia", "")), []).append(fila)

    catalogo_obras = CatalogoObrasDestinos(
        ruta=catalogos / "obras_destinos.json", ruta_clientes=catalogos / "clientes.json",
        ruta_destinos=catalogos / "destinos_maestros.json",
    )
    try:
        obras_por_id = {o.obra_id: o for o in catalogo_obras.listar_obras()}
    except (OSError, ValueError):
        return []
    try:
        clientes_por_id = {c.cliente_id: c for c in CatalogoClientes(catalogos / "clientes.json").listar()}
    except (OSError, ValueError):
        clientes_por_id = {}

    from atlas_core.decisiones_pendientes import decision_destino_para_obra_registrada

    candidatas: list[dict[str, object]] = []
    for aplicacion in registros_obra:
        obra = obras_por_id.get(str(aplicacion.get("obra_id")))
        if obra is None or obra.estado_vigencia != "ACTIVO":
            continue
        cliente = clientes_por_id.get(str(aplicacion.get("cliente_id")))
        if cliente is None or cliente.estado_vigencia != "ACTIVO":
            continue
        guia = str((aplicacion.get("documento") or {}).get("numero_guia") or "")
        filas_guia = filas_por_guia.get(guia, [])
        if len(filas_guia) != 1:
            continue  # sin fila, o ambigua entre varias -- no se adivina
        fila = filas_guia[0]
        obra_documental = str(fila.get("obra_destino", "")).strip()
        if obra_documental in _AUSENTES:
            continue
        claves_obra = {
            normalizar_nombre_obra(obra.nombre_canonico),
            *(normalizar_nombre_obra(alias) for alias in obra.aliases_documentales),
        }
        if normalizar_nombre_obra(obra_documental) not in claves_obra:
            continue  # la fila no corrobora ser la MISMA obra que registró el ledger
        decision = decision_destino_para_obra_registrada(
            obra=obra, cliente_id=cliente.cliente_id, cliente_canonico=cliente.razon_social,
            destino_documental=fila.get("despachar_a_crudo", ""),
            documento={
                "archivo": fila.get("archivo", ""), "numero_guia": guia,
                "numero_transporte": fila.get("numero_transporte", ""),
            },
            catalogo_obras=catalogo_obras,
        )
        if decision is not None:
            candidatas.append(decision)
    return candidatas


def detectar_decisiones_chofer_sin_corroborar_sin_ocr(
    *, raiz_atlas: str | Path,
) -> list[dict[str, object]]:
    """Reconstruye la salida humana para choferes históricos terminales.

    No lee imágenes ni altera filas: usa nombre/RUT ya preservados y el
    detector canónico. Es la regla de escape: si no queda una estrategia
    automática que pueda retirar ``CHOFER_SIN_CORROBORAR``, publica una
    tarjeta ``CHOFER_DESCONOCIDO`` o ``CHOFER_CANDIDATO``.
    """
    from atlas_core.decisiones_pendientes import detectar_decisiones_documento
    raiz = Path(raiz_atlas)
    try:
        filas = _leer_filas(raiz / "operacion" / "actual" / "analisis_completo_guias.csv")
    except (OSError, ValueError):
        return []
    resultado: list[dict[str, object]] = []
    motivo = MotivoRevisionDocumento.CHOFER_SIN_CORROBORAR.value
    for fila in filas:
        motivos = {m.strip() for m in str(fila.get("motivos_revision_documento", "")).split(SEPARADOR_MOTIVOS) if m.strip()}
        if motivo not in motivos:
            continue
        datos = {
            "número de guía": fila.get("numero_guia", ""),
            "número de transporte": fila.get("numero_transporte", ""),
            "chofer": fila.get("chofer", ""), "RUT del chofer": fila.get("rut_chofer", ""),
        }
        try:
            decisiones = detectar_decisiones_documento(
                archivo=str(fila.get("archivo", "")), datos=datos,
                carpeta_catalogos=raiz / "catalogos_privados",
            )
        except (OSError, ValueError):
            continue
        resultado.extend(d for d in decisiones if d.get("tipo") in {"CHOFER_DESCONOCIDO", "CHOFER_CANDIDATO"})
    return resultado


def reconciliar_decisiones_destino_historicas(
    *, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc),
) -> dict[str, object]:
    """Publica en `decisiones_pendientes.json` la unión de la bandeja
    pendiente vigente con las decisiones reconciliadas desde el histórico
    (ver `detectar_decisiones_destino_historicas_sin_ocr`). No toca ningún
    catálogo, el CSV documental ni el ledger -- sólo (re)escribe la bandeja,
    igual que cualquier otra regeneración del sistema. Misma garantía de
    idempotencia y no-resurrección de decisiones terminales que el resto
    del sistema: `generar_artefacto` filtra contra el ledger al publicar.
    """
    from atlas_core.decisiones_pendientes import (
        NOMBRE_ARTEFACTO, NOMBRE_LOCK_DECISIONES_PENDIENTES,
        _generar_artefacto_sin_lock, regenerar_decisiones_persistidas,
    )

    raiz = Path(raiz_atlas)
    catalogos = raiz / "catalogos_privados"
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    artefacto_ruta = actual / NOMBRE_ARTEFACTO

    candidatas = detectar_decisiones_destino_historicas_sin_ocr(raiz_atlas=raiz)
    # Bloque CONSISTENCIA OPERACIONAL -- leer `pendientes_actuales` +
    # fusionar + publicar es UNA sola sección crítica bajo
    # `NOMBRE_LOCK_DECISIONES_PENDIENTES`: leer antes del lock (como
    # antes) dejaría la fusión racy frente a otro publicador concurrente.
    with bloqueo_sesion(artefacto_ruta.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        try:
            artefacto_actual = json.loads(artefacto_ruta.read_text(encoding="utf-8"))
            pendientes_actuales = artefacto_actual.get("decisiones", [])
        except (OSError, json.JSONDecodeError):
            pendientes_actuales = []
        restantes = regenerar_decisiones_persistidas(
            decisiones=[*pendientes_actuales, *candidatas], carpeta_catalogos=catalogos,
        )
        bandeja = _generar_artefacto_sin_lock(
            ruta_dataset=dataset, carpeta_catalogos=catalogos,
            decisiones=restantes, ruta_salida=artefacto_ruta, reloj=reloj,
        )
    return {"decisiones_candidatas": len(candidatas), "decisiones_publicadas": len(bandeja["decisiones"]), "bandeja": bandeja}


def detectar_decisiones_cliente_candidato_sin_ocr(
    *, raiz_atlas: str | Path,
) -> list[dict[str, object]]:
    """R4.8 -- READ-ONLY, nunca escribe nada, sin OCR. A diferencia de
    `VEHICULO_DESCONOCIDO` (donde la decisión SIEMPRE existió y sólo había
    que reconciliarla contra el catálogo vigente, ver
    `regenerar_decisiones_persistidas`), `CLIENTE_CANDIDATO` nunca llegó a
    generarse para documentos ya procesados ANTES de este bloque -- no hay
    nada que reconciliar, hay que reconstruir la decisión desde cero, sólo
    con datos YA PERSISTIDOS (el dataset no retiene el RUT documental del
    cliente por guía, pero `CLIENTE_CANDIDATO` no lo necesita: opera
    exclusivamente sobre el nombre ya persistido en `cliente`).

    Para cada fila con el motivo `CLIENTE_SIN_CORROBORAR`, reconstruye un
    `datos` sintético mínimo (guía, transporte, cliente) y llama
    directamente a `detectar_decisiones_documento` -- el mismo mecanismo
    canónico de detección, nunca una segunda regla en paralelo -- filtrando
    sólo las decisiones `CLIENTE_CANDIDATO` que produce. Idéntico
    resultado, byte a byte, al que habría generado el procesamiento
    original si esta función ya hubiera existido entonces."""
    from atlas_core.decisiones_pendientes import detectar_decisiones_documento

    raiz = Path(raiz_atlas)
    catalogos = raiz / "catalogos_privados"
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    motivo_objetivo = MotivoRevisionDocumento.CLIENTE_SIN_CORROBORAR.value

    try:
        filas = _leer_filas(dataset)
    except (OSError, ValueError):
        return []

    candidatas: list[dict[str, object]] = []
    for fila in filas:
        motivos = [m for m in fila.get("motivos_revision_documento", "").split(SEPARADOR_MOTIVOS) if m]
        if motivo_objetivo not in motivos:
            continue
        cliente_documental = str(fila.get("cliente", "")).strip()
        if cliente_documental in _AUSENTES:
            continue
        datos_sinteticos = {
            "número de guía": fila.get("numero_guia", ""),
            "número de transporte": fila.get("numero_transporte", ""),
            "cliente": cliente_documental,
            "RUT del cliente": "",
        }
        try:
            decisiones = detectar_decisiones_documento(
                archivo=str(fila.get("archivo", "")), datos=datos_sinteticos, carpeta_catalogos=catalogos,
            )
        except (OSError, ValueError):
            continue
        candidatas.extend(d for d in decisiones if d.get("tipo") == "CLIENTE_CANDIDATO")
    return candidatas


def reconciliar_decisiones_cliente_candidato_historico(
    *, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc),
) -> dict[str, object]:
    """Publica en `decisiones_pendientes.json` la unión de la bandeja
    pendiente vigente con las decisiones `CLIENTE_CANDIDATO` reconstruidas
    desde el histórico (ver `detectar_decisiones_cliente_candidato_sin_ocr`)
    -- mismo patrón que `reconciliar_decisiones_destino_historicas`/
    `reconciliar_decisiones_origen`. No toca ningún catálogo, el CSV
    documental ni el ledger -- sólo (re)escribe la bandeja."""
    from atlas_core.decisiones_pendientes import (
        NOMBRE_ARTEFACTO, NOMBRE_LOCK_DECISIONES_PENDIENTES,
        _generar_artefacto_sin_lock, regenerar_decisiones_persistidas,
    )

    raiz = Path(raiz_atlas)
    catalogos = raiz / "catalogos_privados"
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    artefacto_ruta = actual / NOMBRE_ARTEFACTO

    candidatas = detectar_decisiones_cliente_candidato_sin_ocr(raiz_atlas=raiz)
    # Bloque CONSISTENCIA OPERACIONAL -- ver `reconciliar_decisiones_destino_historicas`.
    with bloqueo_sesion(artefacto_ruta.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        try:
            artefacto_actual = json.loads(artefacto_ruta.read_text(encoding="utf-8"))
            pendientes_actuales = artefacto_actual.get("decisiones", [])
        except (OSError, json.JSONDecodeError):
            pendientes_actuales = []
        restantes = regenerar_decisiones_persistidas(
            decisiones=[*pendientes_actuales, *candidatas], carpeta_catalogos=catalogos,
        )
        bandeja = _generar_artefacto_sin_lock(
            ruta_dataset=dataset, carpeta_catalogos=catalogos,
            decisiones=restantes, ruta_salida=artefacto_ruta, reloj=reloj,
        )
    return {"decisiones_candidatas": len(candidatas), "decisiones_publicadas": len(bandeja["decisiones"]), "bandeja": bandeja}


def detectar_decisiones_origen_sin_ocr(
    *, raiz_atlas: str | Path,
) -> list[dict[str, object]]:
    """Bloque ORIGEN D1 -- READ-ONLY, nunca escribe nada. Recorre el
    dataset vigente (ya persistido, sin OCR, sin red) y devuelve una
    decisión `ORIGEN_NO_CONFIRMADO` candidata por cada documento que hoy
    quedó sin planta de origen pero SÍ trae evidencia GPS suficiente para
    formular una sugerencia útil -- ver
    `atlas_core.decisiones_pendientes.detectar_decision_origen_no_confirmado`
    para el criterio exacto de abstención (nunca genera nada para un
    documento con telemetría demasiado escasa, tipo 464479/464529)."""
    from atlas_core.catalogo_plantas import CatalogoPlantas
    from atlas_core.decisiones_pendientes import detectar_decision_origen_no_confirmado

    raiz = Path(raiz_atlas)
    catalogos = raiz / "catalogos_privados"
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"

    try:
        filas = _leer_filas(dataset)
    except (OSError, ValueError):
        return []
    try:
        plantas = CatalogoPlantas(catalogos / "plantas.json").listar()
    except (OSError, ValueError):
        return []

    candidatas: list[dict[str, object]] = []
    for fila in filas:
        decision = detectar_decision_origen_no_confirmado(
            archivo=fila.get("archivo", ""), fila=fila, plantas=plantas,
        )
        if decision is not None:
            candidatas.append(decision)
    return candidatas


def reconciliar_decisiones_origen(
    *, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc),
) -> dict[str, object]:
    """Bloque ORIGEN D1 -- publica en `decisiones_pendientes.json` la unión
    de la bandeja pendiente vigente con las decisiones `ORIGEN_NO_CONFIRMADO`
    recién detectadas (mismo patrón que `reconciliar_decisiones_destino_historicas`).
    No toca ningún catálogo, el CSV documental ni el ledger -- sólo
    (re)escribe la bandeja. `generar_artefacto` filtra contra el ledger al
    publicar, así que una decisión ya aplicada (CONFIRMAR_PLANTA/
    SELECCIONAR_OTRA_PLANTA/NO_PUEDO_DETERMINAR, todas terminales) nunca
    resucita mientras la evidencia (parte del `decision_id`) no cambie."""
    from atlas_core.decisiones_pendientes import (
        NOMBRE_ARTEFACTO, NOMBRE_LOCK_DECISIONES_PENDIENTES,
        _generar_artefacto_sin_lock, regenerar_decisiones_persistidas,
    )

    raiz = Path(raiz_atlas)
    catalogos = raiz / "catalogos_privados"
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    artefacto_ruta = actual / NOMBRE_ARTEFACTO

    candidatas = detectar_decisiones_origen_sin_ocr(raiz_atlas=raiz)
    # Bloque CONSISTENCIA OPERACIONAL -- ver `reconciliar_decisiones_destino_historicas`.
    with bloqueo_sesion(artefacto_ruta.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        try:
            artefacto_actual = json.loads(artefacto_ruta.read_text(encoding="utf-8"))
            pendientes_actuales = artefacto_actual.get("decisiones", [])
        except (OSError, json.JSONDecodeError):
            pendientes_actuales = []
        restantes = regenerar_decisiones_persistidas(
            decisiones=[*pendientes_actuales, *candidatas], carpeta_catalogos=catalogos,
        )
        bandeja = _generar_artefacto_sin_lock(
            ruta_dataset=dataset, carpeta_catalogos=catalogos,
            decisiones=restantes, ruta_salida=artefacto_ruta, reloj=reloj,
        )
    return {"decisiones_candidatas": len(candidatas), "decisiones_publicadas": len(bandeja["decisiones"]), "bandeja": bandeja}


def detectar_decisiones_destino_no_resuelto_sin_ocr(
    *, raiz_atlas: str | Path, guias_objetivo: set[str] | None = None,
) -> list[dict[str, object]]:
    """Bloque R6 A/B/E -- READ-ONLY, nunca escribe nada. Recorre el
    dataset vigente y devuelve una decisión `DESTINO_NO_RESUELTO`
    candidata por cada documento con origen ya resuelto pero cuya ruta
    quedó bloqueada por un problema de destino reconocido -- ver
    `atlas_core.decisiones_pendientes.detectar_decision_destino_no_resuelto`."""
    from atlas_core.decisiones_pendientes import (
        _guias_con_direccion_confirmada_por_humano,
        detectar_decision_destino_no_resuelto,
    )

    raiz = Path(raiz_atlas)
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    catalogos = raiz / "catalogos_privados"
    try:
        filas = _leer_filas(dataset)
    except (OSError, ValueError):
        return []
    # Bloque GEOGRAFÍA 2B -- nunca re-generar la pregunta de destino para
    # una guía cuya dirección un humano YA registró/corrigió.
    guias_direccion_confirmada = _guias_con_direccion_confirmada_por_humano(
        actual / "decisiones_aplicadas.json"
    )
    # Un AGOTABLE sólo publica tarjeta tras agotar sus reintentos: el
    # contador persistido es parte de la evidencia de la detección.
    try:
        intentos_por_guia = {
            str(r.get("numero_guia", "")).strip(): int(r.get("intentos_misma_evidencia", 0) or 0)
            for r in json.loads((actual / "pendientes_tecnicos.json").read_text(encoding="utf-8")).get("pendientes", [])
            if isinstance(r, dict)
        }
    except (OSError, ValueError, AttributeError, TypeError):
        intentos_por_guia = {}
    candidatas: list[dict[str, object]] = []
    for fila in filas:
        if guias_objetivo is not None and str(fila.get("numero_guia", "")).strip() not in guias_objetivo:
            continue
        decision = detectar_decision_destino_no_resuelto(
            archivo=fila.get("archivo", ""), fila=fila, carpeta_catalogos=catalogos,
            intentos_misma_evidencia=intentos_por_guia.get(str(fila.get("numero_guia", "")).strip(), 0),
            guias_direccion_confirmada=guias_direccion_confirmada,
        )
        if decision is not None:
            candidatas.append(decision)
    return candidatas


def reconciliar_decisiones_destino_no_resuelto(
    *, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc),
    cache_memoizacion: dict[tuple[object, ...], list[dict[str, object]]] | None = None,
    guias_objetivo: set[str] | None = None,
) -> dict[str, object]:
    """Bloque R6 A/B/E -- publica en `decisiones_pendientes.json` la unión
    de la bandeja pendiente vigente con las decisiones `DESTINO_NO_RESUELTO`
    recién detectadas (mismo patrón que `reconciliar_decisiones_origen`). No
    toca el CSV documental, el ledger ni ningún catálogo -- sólo
    (re)escribe la bandeja.

    `cache_memoizacion` (Bloque P0 MEMOIZACIÓN, opcional -- ver docstring
    de `regenerar_decisiones_persistidas`): se reenvía tal cual."""
    from atlas_core.decisiones_pendientes import (
        NOMBRE_ARTEFACTO, NOMBRE_LOCK_DECISIONES_PENDIENTES,
        _generar_artefacto_sin_lock, regenerar_decisiones_persistidas,
    )

    raiz = Path(raiz_atlas)
    catalogos = raiz / "catalogos_privados"
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    artefacto_ruta = actual / NOMBRE_ARTEFACTO

    candidatas = detectar_decisiones_destino_no_resuelto_sin_ocr(
        raiz_atlas=raiz, guias_objetivo=guias_objetivo,
    )
    # Bloque CONSISTENCIA OPERACIONAL -- ver `reconciliar_decisiones_destino_historicas`.
    with bloqueo_sesion(artefacto_ruta.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        try:
            artefacto_actual = json.loads(artefacto_ruta.read_text(encoding="utf-8"))
            pendientes_actuales = artefacto_actual.get("decisiones", [])
        except (OSError, json.JSONDecodeError):
            pendientes_actuales = []
        if guias_objetivo is None:
            no_objetivo = []
            del_objetivo = pendientes_actuales
        else:
            no_objetivo = [d for d in pendientes_actuales
                           if str((d.get("documento") or {}).get("numero_guia", "")).strip() not in guias_objetivo]
            del_objetivo = [d for d in pendientes_actuales
                            if str((d.get("documento") or {}).get("numero_guia", "")).strip() in guias_objetivo]
        # Focal de verdad: los detectores internos de la regeneración sólo
        # miran las guías objetivo (caso 483169: corregir otra guía publicaba
        # sus preguntas). Sin objetivo, el alcance sigue siendo global.
        from atlas_core.alcance_revalidacion import alcance_guias
        with alcance_guias(dataset, guias_objetivo):
            regeneradas = regenerar_decisiones_persistidas(
                decisiones=[*del_objetivo, *candidatas], carpeta_catalogos=catalogos,
                # Bloque CIERRE OPERACIONAL DE PENDIENTE_TECNICO -- pasar el
                # dataset activa el filtro R19 (descarta tarjetas cuyo
                # `motivo_ruta` vigente ya no coincide -- limpieza de tarjetas
                # obsoletas) y le da a la supresión "la obra ya tiene destino
                # confirmado" el `motivo_ruta` VIGENTE para no silenciar un
                # callejón sin salida real (caso 464715: destino confirmado por
                # un humano que aun así NO produce ruta).
                ruta_dataset=dataset,
                cache_memoizacion=cache_memoizacion,
            )
        restantes = [*no_objetivo, *regeneradas]
        bandeja = _generar_artefacto_sin_lock(
            ruta_dataset=dataset, carpeta_catalogos=catalogos,
            decisiones=restantes, ruta_salida=artefacto_ruta, reloj=reloj,
        )
    return {"decisiones_candidatas": len(candidatas), "decisiones_publicadas": len(bandeja["decisiones"]), "bandeja": bandeja}


def reconciliar_decisiones_peso_viaje(
    *, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc),
    cache_memoizacion: dict[tuple[object, ...], list[dict[str, object]]] | None = None,
) -> dict[str, object]:
    """Publica una tarjeta `PESO_VIAJE_IMPLAUSIBLE` por viaje cuyo peso
    total sigue fuera de rango y una `PESO_NO_DISPONIBLE` por guía sin peso
    (caso 483526), y retira las que ya no aplican (peso corregido,
    confirmado o viaje que cambió). Sin OCR, sin red; sólo (re)escribe la
    bandeja."""
    from atlas_core.agrupacion_viajes import agrupaciones_activas, mapa_transporte_a_grupo
    from atlas_core.decisiones_pendientes import (
        NOMBRE_ARTEFACTO, NOMBRE_LOCK_DECISIONES_PENDIENTES,
        _generar_artefacto_sin_lock, detectar_decisiones_peso_no_disponible,
        detectar_decisiones_peso_viaje_implausible, regenerar_decisiones_persistidas,
    )
    from atlas_core.gestor_viajes import pesos_viaje_confirmados_por_ledger

    raiz = Path(raiz_atlas)
    catalogos = raiz / "catalogos_privados"
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    artefacto_ruta = actual / NOMBRE_ARTEFACTO
    try:
        filas = _leer_filas(dataset)
    except (OSError, ValueError):
        return {"decisiones_candidatas": 0, "motivo": "SIN_DATASET"}
    try:
        ledger = json.loads((actual / "decisiones_aplicadas.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        ledger = {}
    candidatas = detectar_decisiones_peso_viaje_implausible(
        filas, agrupaciones_transporte=mapa_transporte_a_grupo(agrupaciones_activas(actual)),
        pesos_viaje_confirmados=pesos_viaje_confirmados_por_ledger(ledger),
    ) + detectar_decisiones_peso_no_disponible(filas)
    ids_candidatas = {d["decision_id"] for d in candidatas}
    with bloqueo_sesion(artefacto_ruta.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        try:
            pendientes_actuales = json.loads(artefacto_ruta.read_text(encoding="utf-8")).get("decisiones", [])
        except (OSError, json.JSONDecodeError):
            pendientes_actuales = []
        vigentes = [
            d for d in pendientes_actuales
            if d.get("tipo") not in {"PESO_VIAJE_IMPLAUSIBLE", "PESO_NO_DISPONIBLE"}
            or d.get("decision_id") in ids_candidatas
        ]
        ids_vigentes = {d.get("decision_id") for d in vigentes}
        nuevas = [d for d in candidatas if d["decision_id"] not in ids_vigentes]
        if not nuevas and len(vigentes) == len(pendientes_actuales):
            return {"decisiones_candidatas": len(candidatas), "cambio": False}
        regeneradas = regenerar_decisiones_persistidas(
            decisiones=[*vigentes, *nuevas], carpeta_catalogos=catalogos,
            ruta_dataset=dataset, cache_memoizacion=cache_memoizacion,
        )
        bandeja = _generar_artefacto_sin_lock(
            ruta_dataset=dataset, carpeta_catalogos=catalogos,
            decisiones=regeneradas, ruta_salida=artefacto_ruta, reloj=reloj,
        )
    return {
        "decisiones_candidatas": len(candidatas), "cambio": True,
        "decisiones_publicadas": len(bandeja["decisiones"]),
    }


def detectar_decisiones_cliente_ausente_sin_ocr(
    *, raiz_atlas: str | Path,
) -> list[dict[str, object]]:
    """Bloque R9 -- READ-ONLY, nunca escribe nada. Recorre el dataset
    vigente y devuelve una decisión `CLIENTE_AUSENTE` candidata por cada
    documento con el campo cliente genuinamente vacío y el motivo
    bloqueante todavía presente -- ver
    `atlas_core.decisiones_pendientes.detectar_decision_cliente_ausente`."""
    from atlas_core.decisiones_pendientes import detectar_decision_cliente_ausente

    raiz = Path(raiz_atlas)
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    try:
        filas = _leer_filas(dataset)
    except (OSError, ValueError):
        return []
    candidatas: list[dict[str, object]] = []
    for fila in filas:
        decision = detectar_decision_cliente_ausente(archivo=fila.get("archivo", ""), fila=fila)
        if decision is not None:
            candidatas.append(decision)
    return candidatas


def reconciliar_decisiones_cliente_ausente(
    *, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc),
) -> dict[str, object]:
    """Bloque R9 -- publica en `decisiones_pendientes.json` la unión de la
    bandeja pendiente vigente con las decisiones `CLIENTE_AUSENTE` recién
    detectadas (mismo patrón que `reconciliar_decisiones_destino_no_
    resuelto`). No toca el CSV documental, el ledger ni ningún catálogo
    -- sólo (re)escribe la bandeja."""
    from atlas_core.decisiones_pendientes import (
        NOMBRE_ARTEFACTO, NOMBRE_LOCK_DECISIONES_PENDIENTES,
        _generar_artefacto_sin_lock, regenerar_decisiones_persistidas,
    )

    raiz = Path(raiz_atlas)
    catalogos = raiz / "catalogos_privados"
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    artefacto_ruta = actual / NOMBRE_ARTEFACTO

    candidatas = detectar_decisiones_cliente_ausente_sin_ocr(raiz_atlas=raiz)
    # Bloque CONSISTENCIA OPERACIONAL -- ver `reconciliar_decisiones_destino_historicas`.
    with bloqueo_sesion(artefacto_ruta.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        try:
            artefacto_actual = json.loads(artefacto_ruta.read_text(encoding="utf-8"))
            pendientes_actuales = artefacto_actual.get("decisiones", [])
        except (OSError, json.JSONDecodeError):
            pendientes_actuales = []
        restantes = regenerar_decisiones_persistidas(
            decisiones=[*pendientes_actuales, *candidatas], carpeta_catalogos=catalogos,
        )
        bandeja = _generar_artefacto_sin_lock(
            ruta_dataset=dataset, carpeta_catalogos=catalogos,
            decisiones=restantes, ruta_salida=artefacto_ruta, reloj=reloj,
        )
    return {"decisiones_candidatas": len(candidatas), "decisiones_publicadas": len(bandeja["decisiones"]), "bandeja": bandeja}


def detectar_incidencias_transporte_ausente_sin_ocr(
    *, raiz_atlas: str | Path,
) -> list[dict[str, str]]:
    """Bloque R5 I -- READ-ONLY, nunca escribe nada. Recorre el dataset
    vigente (ya persistido, sin OCR, sin red) y devuelve un candidato por
    cada documento marcado `TRANSPORTE_AUSENTE_SIN_ETIQUETA` (la etiqueta
    "NRO...TRANSPORTE" nunca apareció en el texto OCR y el documento no
    está degradado en general -- ver
    `atlas_core.procesamiento_masivo.MotivoRevisionDocumento`): omisión
    documental atribuible al mandante, candidata a Incidencia Documental."""
    raiz = Path(raiz_atlas)
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    try:
        filas = _leer_filas(dataset)
    except (OSError, ValueError):
        return []
    candidatas = []
    for fila in filas:
        motivos = {m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|")}
        if MotivoRevisionDocumento.TRANSPORTE_AUSENTE_SIN_ETIQUETA.value not in motivos:
            continue
        candidatas.append({
            "numero_guia": str(fila.get("numero_guia", "")),
            "numero_transporte": str(fila.get("numero_transporte", "")),
            "cliente": str(fila.get("cliente", "")),
        })
    return candidatas


def reconciliar_incidencias_transporte_documental(
    *, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc),
) -> dict[str, object]:
    """Bloque R5 I -- registra, en el almacén ya existente de Incidencias
    Documentales (`atlas_core.incidencias_documentales`), una incidencia
    por cada documento detectado por
    `detectar_incidencias_transporte_ausente_sin_ocr`. Idempotente
    (`AlmacenIncidenciasDocumentales.registrar` no duplica por
    `incidencia_id`). No toca el CSV documental, el ledger de decisiones ni
    ningún catálogo -- sólo agrega al almacén de incidencias, que ya
    alimenta la pestaña Incidencias Documentales. `actor=""` porque la
    detección es automática, sin intervención humana puntual (mismo
    criterio documentado en `AlmacenIncidenciasDocumentales.registrar`)."""
    raiz = Path(raiz_atlas)
    ruta_incidencias = raiz / "catalogos_privados" / "incidencias_documentales.json"
    almacen = AlmacenIncidenciasDocumentales(ruta_incidencias)
    candidatas = detectar_incidencias_transporte_ausente_sin_ocr(raiz_atlas=raiz)
    registradas = []
    for candidata in candidatas:
        incidencia = almacen.registrar(
            contexto=candidata["cliente"], numero_guia=candidata["numero_guia"],
            numero_transporte=candidata["numero_transporte"], campo="numero_transporte",
            valor_documental=VALOR_DOCUMENTAL_CAMPO_AUSENTE, valor_canonico=VALOR_CANONICO_CAMPO_REQUERIDO,
            tipo_incidencia=TIPO_TRANSPORTE_AUSENTE_DOCUMENTAL,
            evidencia=("ETIQUETA_NRO_TRANSPORTE_NO_ENCONTRADA_EN_OCR", "DOCUMENTO_NO_DEGRADADO"),
            fecha=reloj(), fuente_resolucion="DETECCION_AUTOMATICA_SIN_ETIQUETA",
        )
        registradas.append(incidencia.incidencia_id)
    return {"candidatas": len(candidatas), "incidencias_registradas": registradas}


def _rut_canonico_para_chofer(
    *, nombre_chofer: str, filas: list[dict[str, str]], numero_guia_excluir: str,
    catalogo_choferes: dict[str, object],
) -> str | None:
    """Bloque FIX RUT DOCUMENTAL -- busca un RUT canónico confiable para
    `nombre_chofer` -- primero en el catálogo (nombre/alias exacto, único
    match, RUT confirmado -- nunca un placeholder `PENDIENTE...`), si no
    en el histórico del propio dataset (otras filas del MISMO nombre
    exacto de chofer cuyo `rut_chofer` persistido SÍ pasa validación
    estructural). Sólo lo usa si hay un único valor válido consistente
    entre los candidatos; nunca inventa, nunca promedia ni elige por
    mayoría entre valores distintos."""
    coincidencia = buscar_chofer_por_nombre_exacto(catalogo_choferes, nombre_chofer)
    if coincidencia is not None:
        identificador, _registro = coincidencia
        if len(identificador) >= 2 and not identificador.upper().startswith("PENDIENTE"):
            candidato = validar_rut_chileno(f"{identificador[:-1]}-{identificador[-1]}")
            if candidato.estado == EstadoValidacion.VALIDO:
                return candidato.valor

    vistos: set[str] = set()
    for fila in filas:
        if str(fila.get("numero_guia", "")) == numero_guia_excluir:
            continue
        if str(fila.get("chofer", "")).strip() != nombre_chofer:
            continue
        candidato = validar_rut_chileno(str(fila.get("rut_chofer", "")).strip())
        if candidato.estado == EstadoValidacion.VALIDO:
            vistos.add(candidato.valor)
    return next(iter(vistos)) if len(vistos) == 1 else None


def detectar_incidencias_rut_chofer_invalido_sin_ocr(
    *, raiz_atlas: str | Path,
) -> list[dict[str, str]]:
    """Bloque FIX RUT DOCUMENTAL -- READ-ONLY, nunca escribe nada, nunca
    OCR ni red. A diferencia de `detectar_incidencias_transporte_ausente_
    sin_ocr` (que lee un motivo ya fijado por el pipeline al momento del
    procesamiento), ésta RE-VALIDA directamente el `rut_chofer` ya
    persistido en el dataset -- necesario porque documentos procesados
    ANTES de que `atlas_core.validadores.validar_rut_chileno` incorporara
    el chequeo de plausibilidad nunca tuvieron oportunidad de fijar
    `RUT_CHOFER_INVALIDO` en `motivos_revision_documento` (caso real:
    guía de WLADIMIR AGUILAR con "55.555.555-5", dígito verificador
    correcto pero cuerpo implausible).

    Bloque FIX RUT AUSENTE -- caso real 464367 (CARLOS ÑANCUCHEO): un RUT
    genuinamente AUSENTE (nunca leído, nunca impreso -- `rut_chofer` en
    `_AUSENTES`) es un dominio distinto de un RUT INVÁLIDO (impreso pero
    mal formado), pero la recuperación es la MISMA evidencia ya existente
    (`_rut_canonico_para_chofer`: catálogo por nombre exacto, o histórico
    consistente del propio dataset) -- antes de este bloque el guard sólo
    entraba con `rut_chofer` no vacío, así que un chofer ya conocido en
    catálogo con RUT ausente en ESTE documento nunca se beneficiaba de la
    misma recuperación que ya funcionaba para el caso inválido. Cada
    candidata trae ahora `tipo_incidencia` explícito -- nunca se etiqueta
    una ausencia real como si fuera un valor documental inválido.

    Devuelve un candidato por cada fila con chofer identificado por
    nombre pero `rut_chofer` ausente o inválido, junto con el RUT
    canónico encontrado (catálogo o histórico del propio dataset), si lo
    hay -- `rut_canonico` viene vacío cuando no hay ninguno confiable."""
    raiz = Path(raiz_atlas)
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    catalogo_ruta = raiz / "catalogos_privados" / "choferes.json"
    try:
        filas = _leer_filas(dataset)
    except (OSError, ValueError):
        return []
    catalogo_choferes = cargar_catalogo_json(catalogo_ruta)

    candidatas = []
    for fila in filas:
        nombre_chofer = str(fila.get("chofer", "")).strip()
        rut_chofer = str(fila.get("rut_chofer", "")).strip()
        if not nombre_chofer or nombre_chofer == "No encontrado":
            continue
        if rut_chofer in _AUSENTES:
            # Ausencia de extracción no prueba una omisión en la guía. El
            # hallazgo queda en Revisión de Atlas, no en Incidencias.
            continue
        elif rut_documentalmente_confirmado_invalido(rut_chofer):
            # Sección 2 del bloque: sólo se trata como error documental
            # confirmado (nunca duda de OCR) -- mismo criterio que el
            # tiempo real en `procesamiento_masivo`.
            tipo_incidencia = TIPO_RUT_DOCUMENTAL_INVALIDO
        else:
            continue
        canonico = _rut_canonico_para_chofer(
            nombre_chofer=nombre_chofer, filas=filas,
            numero_guia_excluir=str(fila.get("numero_guia", "")),
            catalogo_choferes=catalogo_choferes,
        )
        candidatas.append({
            "numero_guia": str(fila.get("numero_guia", "")),
            "numero_transporte": str(fila.get("numero_transporte", "")),
            "cliente": str(fila.get("cliente", "")),
            "chofer": nombre_chofer,
            "rut_documental": rut_chofer,
            "rut_canonico": canonico or "",
            "tipo_incidencia": tipo_incidencia,
        })
    return candidatas


def reconciliar_incidencias_rut_chofer_documental(
    *, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc),
) -> dict[str, object]:
    """Bloque FIX RUT DOCUMENTAL -- registra, en el almacén ya existente
    de Incidencias Documentales (`atlas_core.incidencias_documentales`),
    una incidencia por cada documento detectado por
    `detectar_incidencias_rut_chofer_invalido_sin_ocr` (RUT inválido O
    ausente -- ver bloque FIX RUT AUSENTE en esa función). Idempotente
    (`AlmacenIncidenciasDocumentales.registrar` no duplica por
    `incidencia_id`). Cuando hay un RUT canónico confiable (catálogo o
    histórico consistente), además CORRIGE ese `rut_chofer` en el
    dataset -- el valor documental inválido/ausente queda conservado como
    evidencia sólo en la incidencia, nunca en el dato operacional (ver
    Sección 3 del bloque: nunca se contamina catálogo/dataset con el
    valor inválido). Cuando no hay RUT canónico confiable, el dataset se
    deja intacto -- nunca se inventa un valor -- y la incidencia queda
    para revisión humana. `actor=""` porque la detección es automática."""
    raiz = Path(raiz_atlas)
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    ruta_incidencias = raiz / "catalogos_privados" / "incidencias_documentales.json"
    almacen = AlmacenIncidenciasDocumentales(ruta_incidencias)
    candidatas = detectar_incidencias_rut_chofer_invalido_sin_ocr(raiz_atlas=raiz)

    registradas = []
    # Bloque CONSISTENCIA OPERACIONAL -- se registra cada incidencia (no
    # toca el dataset) y se acumula, POR NÚMERO DE GUÍA, qué corrección
    # habría que aplicar -- la aplicación real, más abajo, corre contra
    # una relectura FRESCA del dataset bajo el lock común, nunca contra
    # esta foto (`candidatas` puede haberse detectado sobre un dataset
    # ya desactualizado).
    correcciones_candidatas: dict[str, tuple[str, str]] = {}
    for candidata in candidatas:
        valor_canonico = candidata["rut_canonico"] or VALOR_CANONICO_RUT_NO_CONFIRMADO
        tipo_incidencia = candidata.get("tipo_incidencia") or TIPO_RUT_DOCUMENTAL_INVALIDO
        # `registrar()` exige un `valor_documental` no vacío -- una
        # ausencia real ("" o "No encontrado") usa el mismo sentinela ya
        # usado para transporte ausente, nunca el string vacío tal cual.
        valor_documental = (
            VALOR_DOCUMENTAL_CAMPO_AUSENTE if tipo_incidencia == TIPO_RUT_DOCUMENTAL_AUSENTE
            else candidata["rut_documental"]
        )
        incidencia = almacen.registrar(
            contexto=candidata["cliente"], numero_guia=candidata["numero_guia"],
            numero_transporte=candidata["numero_transporte"], campo="RUT del chofer",
            valor_documental=valor_documental, valor_canonico=valor_canonico,
            tipo_incidencia=tipo_incidencia,
            evidencia=(
                f"CHOFER_IDENTIFICADO_POR_NOMBRE:{candidata['chofer']}",
                "RUT_CANONICO_CORROBORADO_CATALOGO_O_HISTORICO" if candidata["rut_canonico"]
                else "SIN_CANDIDATO_CANONICO_CONFIABLE",
            ),
            fecha=reloj(), fuente_resolucion=(
                "DETECCION_AUTOMATICA_RUT_AUSENTE" if tipo_incidencia == TIPO_RUT_DOCUMENTAL_AUSENTE
                else "DETECCION_AUTOMATICA_RUT_INVALIDO"
            ),
            # La validación estructural no comprueba la región visual: queda
            # como hallazgo interno hasta confirmación humana explícita.
            clasificacion="NO_VERIFICABLE", vigente_documental=False,
        )
        registradas.append(incidencia.incidencia_id)
        if candidata["rut_canonico"]:
            correcciones_candidatas[str(candidata["numero_guia"])] = (
                candidata["rut_documental"], candidata["rut_canonico"],
            )

    corregidas: list[str] = []
    if correcciones_candidatas:
        with bloqueo_sesion(dataset.parent, "revalidacion_dataset"):
            filas = _leer_filas(dataset)
            por_guia = {str(fila.get("numero_guia", "")): fila for fila in filas}
            for numero_guia, (rut_documental_esperado, rut_canonico) in correcciones_candidatas.items():
                fila = por_guia.get(numero_guia)
                # Verificación por evidencia (nunca ciega): sólo corrige
                # si el valor documental SIGUE siendo el que se detectó --
                # si otro proceso ya lo cambió mientras tanto, se
                # abstiene, nunca pisa ese cambio más nuevo.
                if fila is not None and fila.get("rut_chofer") == rut_documental_esperado:
                    fila["rut_chofer"] = rut_canonico
                    corregidas.append(numero_guia)
            if corregidas:
                _escribir_filas_completas(dataset, filas)

    return {
        "candidatas": len(candidatas), "incidencias_registradas": registradas,
        "rut_corregido_en_dataset": corregidas,
    }


def revalidar_chofer_sin_corroborar_por_catalogo_sin_ocr(
    *, raiz_atlas: str | Path,
) -> dict[str, object]:
    """Bloque FIX RUT DOCUMENTAL / ID PLACEHOLDER -- caso real WLADIMIR
    AGUILAR (viaje 0000354443): relee cada fila del dataset y reevalúa
    ÚNICAMENTE el motivo ``CHOFER_SIN_CORROBORAR`` contra el catálogo de
    choferes vigente -- sin OCR, sin red, sin tocar el catálogo.

    Retira el motivo de una fila SÓLO cuando
    ``corroborar_chofer_por_nombre_y_rut_documental`` (misma lógica que ya
    usa el pipeline al procesar un documento nuevo) confirma la identidad:
    el ``chofer`` ya persistido coincide EXACTO con un único chofer activo
    del catálogo y, o bien la entidad tiene un RUT canónico consistente
    con el documental, o bien -- si su ID interno es un placeholder
    (``PENDIENTE...``) y no tiene RUT canónico -- el ``rut_chofer``
    documental es estructuralmente válido. Un RUT documental válido
    DISTINTO del canónico bloquea (contradicción). Se abstiene fila por
    fila ante cualquier duda; nunca crea un segundo chofer ni desambigua
    por fuzzy.

    El ``rut_chofer`` de la fila se sincroniza al valor corroborado (el
    canónico de la entidad, o el documental ya validado) -- nunca un valor
    inválido/ausente."""
    raiz = Path(raiz_atlas)
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    catalogo_choferes = cargar_catalogo_json(raiz / "catalogos_privados" / "choferes.json")
    motivo_objetivo = MotivoRevisionDocumento.CHOFER_SIN_CORROBORAR.value
    confirmaciones_ledger = resolver_choferes_confirmados_por_ledger(dataset.parent / "decisiones_aplicadas.json")
    from atlas_core.chofer_operacional import choferes_operacionales_por_ledger, retirar_motivos_identidad_chofer
    choferes_operacionales = choferes_operacionales_por_ledger(dataset.parent / "decisiones_aplicadas.json")

    with bloqueo_sesion(dataset.parent, "revalidacion_dataset"):
        try:
            filas = _leer_filas(dataset)
        except (OSError, ValueError):
            return {"filas_totales": 0, "guias_actualizadas": []}
        guias_actualizadas: list[str] = []
        for fila in filas:
            # Chofer operacional fijado por un humano para ESTE documento: la
            # identidad ya está resuelta aunque una relectura haya vuelto a
            # traer el motivo. Se conserva lo documental (`chofer`,
            # `rut_chofer` impreso) tal cual; el reporte usa el ledger.
            if str(fila.get("archivo", "")).strip() in choferes_operacionales:
                if retirar_motivos_identidad_chofer(fila):
                    guias_actualizadas.append(str(fila.get("numero_guia", "")))
                continue
            motivos = [
                m for m in str(fila.get("motivos_revision_documento", "")).split(SEPARADOR_MOTIVOS) if m
            ]
            if motivo_objetivo not in motivos:
                continue
            nombre_chofer = str(fila.get("chofer", "")).strip()
            if not nombre_chofer or nombre_chofer == "No encontrado":
                continue
            corroboracion = corroborar_chofer_por_nombre_y_rut_documental(
                catalogo_choferes, nombre_chofer, str(fila.get("rut_chofer", "")).strip()
            )
            por_rut = buscar_chofer_por_rut(catalogo_choferes, str(fila.get("rut_chofer", "")).strip())
            if corroboracion is None and isinstance(por_rut, dict) and por_rut.get("activo", True) is True:
                # RUT válido ya conocido es un ancla más fuerte que una
                # variante de nombre; preservamos su nombre canónico.
                nombre_por_rut = str(por_rut.get("nombre", "")).strip()
                if nombre_por_rut:
                    corroboracion = corroborar_chofer_por_nombre_y_rut_documental(
                        catalogo_choferes, nombre_por_rut, str(fila.get("rut_chofer", "")).strip(),
                    )
            # Alias confirmado o una variación única, por encima del umbral
            # existente, es la misma evidencia fuerte que ya usa ingesta.
            # Se revalida luego con el RUT canónico: una contradicción de RUT
            # sigue absteniéndose, nunca se "arregla" sólo por parecido.
            if corroboracion is None:
                difuso = resolver_nombre_chofer_difuso(catalogo_choferes, nombre_chofer)
                if difuso.estado in {"ALIAS", "COINCIDENCIA_SEGURA"}:
                    corroboracion = corroborar_chofer_por_nombre_y_rut_documental(
                        catalogo_choferes, difuso.valor_resultado,
                        str(fila.get("rut_chofer", "")).strip(),
                    )
            # Caso real 482136: un humano ya confirmó en Revisión el chofer de
            # ESTE documento, pero el `rut_chofer` mal extraído ("10800-6",
            # sacado de la dirección, con DV válido) bloqueaba como
            # contradicción. La confirmación sólo vale para la misma lectura
            # que el humano vio y para un chofer activo del catálogo; la
            # lectura original queda en el ledger (`rut_documental`).
            if corroboracion is None:
                confirmado = confirmaciones_ledger.get(str(fila.get("numero_guia", "")).strip())
                if confirmado is not None and confirmado[0] == nombre_chofer:
                    registro_confirmado = buscar_chofer_por_rut(catalogo_choferes, confirmado[1])
                    if isinstance(registro_confirmado, dict) and registro_confirmado.get("activo", True) is True:
                        corroboracion = corroborar_chofer_por_nombre_y_rut_documental(
                            catalogo_choferes, str(registro_confirmado.get("nombre", "")).strip(), confirmado[1],
                        )
            if corroboracion is None:
                continue
            nombre_canonico, rut_corroborado = corroboracion
            fila["chofer"] = nombre_canonico
            fila["rut_chofer"] = rut_corroborado
            motivos = [m for m in motivos if m != motivo_objetivo]
            fila["motivos_revision_documento"] = SEPARADOR_MOTIVOS.join(motivos)
            fila["indicador_revision"] = (
                "REVISAR" if any(m not in MOTIVOS_NO_BLOQUEANTES for m in motivos) else "OK"
            )
            fila["estado_documental"] = (
                "REQUIERE_REVISION" if fila["indicador_revision"] == "REVISAR" else "OK"
            )
            fila["estado_operacional"] = (
                "REQUIERE_REVISION"
                if fila["estado_documental"] == "REQUIERE_REVISION"
                or str(fila.get("estado_ruta", "")).strip() != "RUTA_CALCULADA"
                else "OK"
            )
            metodos = {m.strip() for m in str(fila.get("metodos_recuperacion_documento", "")).split("|") if m.strip()}
            metodos.add("CATALOGO")
            fila["metodos_recuperacion_documento"] = " | ".join(sorted(metodos))
            guias_actualizadas.append(str(fila.get("numero_guia", "")))
        if guias_actualizadas:
            _escribir_filas_completas(dataset, filas)

    return {"filas_totales": len(filas), "guias_actualizadas": guias_actualizadas}


# MOTOR DE EVIDENCIA FASE 4 -- tope del punto fijo de auto-resolución en
# `reconciliar_bandeja_decisiones`: nunca un bucle infinito, aunque las
# aplicaciones se desbloqueen en cadena unas a otras.
MAX_ITERACIONES_AUTO_RESOLUCION = 10


_CAMPOS_RELACION_HISTORICA = (
    "numero_guia", "numero_transporte", "rut_chofer", "patente_tracto", "patente_rampla",
)


def _asegurar_limite_campo_csv_historico() -> None:
    """`viajes.csv` publicados conservan `evidencias_documentos` por viaje,
    que puede superar el límite por defecto de ``csv`` (131072 caracteres).
    El límite es global del proceso y hasta ahora sólo se subía como efecto
    lateral de importar `mobile`/`procesamiento_masivo` -- se asegura acá,
    justo antes de cada lectura, sin depender del orden de importación (ni
    de que otro código lo haya vuelto a bajar). Nunca lo baja."""
    if csv.field_size_limit() < LIMITE_CAMPO_CSV:
        csv.field_size_limit(LIMITE_CAMPO_CSV)


def _leer_reporte_historico(ruta_viajes_csv: Path) -> list[dict[str, object]] | None:
    """Como `_relaciones_de_un_reporte`, pero distingue "reporte sin
    relaciones" (``[]``) de "reporte ilegible" (``None``): el cache
    incremental NUNCA debe marcar como incorporada una carpeta que no pudo
    leer -- se reintenta en la próxima llamada. Una lectura que falla a
    mitad no aporta nada parcial."""
    _asegurar_limite_campo_csv_historico()
    encontradas: dict[tuple[str, ...], dict[str, object]] = {}
    try:
        with ruta_viajes_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
            for viaje in csv.DictReader(archivo, delimiter=";"):
                try:
                    documentos = json.loads(str(viaje.get("evidencias_documentos", "") or "[]"))
                except (json.JSONDecodeError, TypeError):
                    documentos = []
                for doc in documentos if isinstance(documentos, list) else []:
                    if not isinstance(doc, dict):
                        continue
                    fila = {k: str(doc.get(k, "")) for k in _CAMPOS_RELACION_HISTORICA}
                    clave = tuple(fila[k] for k in _CAMPOS_RELACION_HISTORICA)
                    if clave[0] and clave[2]:
                        encontradas[clave] = fila
    except (OSError, UnicodeDecodeError, csv.Error):
        return None
    return list(encontradas.values())


def _relaciones_de_un_reporte(ruta_viajes_csv: Path) -> list[dict[str, object]]:
    """Extrae, de UN `viajes.csv` ya publicado, las relaciones documentales
    de evidencia histórica -- unidad de trabajo del fallback sin cache.
    Nunca lanza -- una carpeta ilegible simplemente no aporta nada."""
    return _leer_reporte_historico(ruta_viajes_csv) or []


def _huella_reporte(ruta_viajes_csv: Path) -> list[int] | None:
    try:
        info = ruta_viajes_csv.stat()
    except OSError:
        return None
    return [info.st_mtime_ns, info.st_size]


def _escribir_cache_atomico(ruta_cache: Path, contenido: dict[str, object]) -> None:
    """Temporal único en la misma carpeta + `os.replace`: otro proceso
    (PULL, mantenimiento, Desktop) nunca lee un cache vacío o a medio
    escribir. Un fallo deja el cache anterior intacto y nunca rompe."""
    temporal: Path | None = None
    try:
        ruta_cache.parent.mkdir(parents=True, exist_ok=True)
        descriptor, nombre = tempfile.mkstemp(
            prefix=f".{ruta_cache.name}.", suffix=".tmp", dir=ruta_cache.parent,
        )
        temporal = Path(nombre)
        with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
            json.dump(contenido, archivo, ensure_ascii=False)
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(temporal, ruta_cache)
        temporal = None
    except OSError:
        pass  # el cache es sólo aceleración -- un fallo de escritura nunca rompe el resultado
    finally:
        if temporal is not None:
            try:
                temporal.unlink(missing_ok=True)
            except OSError:
                pass


def _rutas_reportes_historicos(raiz: Path) -> list[Path]:
    """Lista sólo el directorio reportes; no enumera cada carpeta en Drive.

    Path.glob('*/viajes.csv') hace scandir de cada reporte en Python 3.12.
    La existencia y huella del archivo se verifican al leer/stat, igual que antes.
    """
    directorio = Path(raiz) / 'reportes'
    if not directorio.is_dir(): return []
    return sorted(carpeta / 'viajes.csv' for carpeta in directorio.iterdir() if carpeta.is_dir())


def _leer_relaciones_historicas_reportadas_sin_cache(raiz: Path) -> list[dict[str, object]]:
    """Escaneo COMPLETO, SIN cache -- el comportamiento original, byte a
    byte. Usado como fallback seguro cuando el cache incremental está
    ausente/corrupto/inutilizable (nunca puede dar un resultado peor que
    éste, sólo más lento)."""
    unicas: dict[tuple[str, ...], dict[str, object]] = {}
    for ruta in _rutas_reportes_historicos(raiz):
        for fila in _relaciones_de_un_reporte(ruta):
            clave = tuple(str(fila.get(k, "")) for k in _CAMPOS_RELACION_HISTORICA)
            unicas[clave] = fila
    return list(unicas.values())


def _ruta_cache_relaciones_historicas(raiz: Path) -> Path:
    """Bloque P0 CACHE INCREMENTAL -- ubicación LOCAL, fuera de
    `raiz_atlas`/G:\\ (G sigue siendo fuente de verdad, nunca cache de
    rendimiento) -- mismo criterio ya establecido en
    `atlas_core.paddle_runtime.ruta_runtime_paddle` / el diagnóstico de
    reconciliación (`ATLAS_DIAGNOSTICO_DIR`): override explícito primero
    (pruebas), si no `%LOCALAPPDATA%\\Atlas\\cache\\`. Namespaced por la
    raíz operacional (huella de la ruta absoluta) -- dos raíces distintas
    (G real vs. una raíz scratch de prueba) nunca comparten ni
    colisionan cache."""
    override = os.environ.get("ATLAS_CACHE_DIR")
    if override:
        base = Path(override)
    else:
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = (Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local") / "Atlas" / "cache"
    huella_raiz = hashlib.sha256(str(Path(raiz).resolve()).encode("utf-8")).hexdigest()[:16]
    return base / "relaciones_historicas_reportadas" / f"{huella_raiz}.json"


def _leer_relaciones_historicas_reportadas(raiz: Path) -> list[dict[str, object]]:
    """Bloque P0 ELIMINAR ESCANEO HISTÓRICO REPETITIVO -- causa raíz
    medida (reconciliación real, guías 474211/474252): recorría CADA
    `viajes.csv` bajo `reportes/` (518 archivos, 396 MB medidos) en CADA
    llamada -- ~30s, incluso con la bandeja vacía (resultado sin usar).
    `reportes/<carpeta>/viajes.csv` es INMUTABLE una vez creado
    (`generar_reporte_viajes.py` nunca sobrescribe un directorio
    existente -- garantía YA vigente en el código, no nueva) -- una vez
    parseada una carpeta, su resultado no puede cambiar; sólo hace falta
    reparsear las que son nuevas.

    Cache LOCAL (nunca en G -- ver `_ruta_cache_relaciones_historicas`):
    guarda el conjunto YA fusionado/deduplicado de relaciones + qué
    carpetas (con su huella `mtime_ns`+`size`, barata de obtener vía
    `stat()`, sin abrir el archivo) ya se incorporaron -- evita que 518
    copias equivalentes de la misma evidencia se guarden por separado
    (bloque 4: un solo almacén fusionado, no uno por carpeta).

    En cada llamada: 1) lista qué carpetas existen HOY (sólo `glob`+
    `stat`, sin leer contenido); 2) si el cache es un SUBCONJUNTO de eso
    (ninguna carpeta que conocía desapareció) Y las huellas de las que sí
    conoce siguen calzando -> lo reutiliza y sólo parsea las carpetas
    NUEVAS, fusionándolas; 3) si no (carpeta desaparecida, huella
    distinta, cache ausente/corrupto) -> reconstruye completo desde
    disco, igual que `_leer_relaciones_historicas_reportadas_sin_cache`.
    G sigue siendo la fuente de verdad: el cache nunca sirve evidencia
    que el disco ya no respalda, y un fallo de lectura/escritura del
    cache se degrada en silencio al escaneo completo -- el resultado
    jamás depende de que el cache exista o esté íntegro, sólo la
    velocidad."""
    raiz = Path(raiz)
    try:
        rutas_actuales = _rutas_reportes_historicos(raiz)
    except OSError:
        return _leer_relaciones_historicas_reportadas_sin_cache(raiz)

    huellas_actuales: dict[str, list[int]] = {}
    for ruta in rutas_actuales:
        huella = _huella_reporte(ruta)
        if huella is not None:
            huellas_actuales[ruta.parent.name] = huella

    ruta_cache = _ruta_cache_relaciones_historicas(raiz)
    cache_valido = False
    carpetas_cache: dict[str, list[int]] = {}
    relaciones_por_clave: dict[tuple[str, ...], dict[str, object]] = {}
    try:
        contenido = json.loads(ruta_cache.read_text(encoding="utf-8"))
        crudo_carpetas = contenido.get("carpetas")
        crudo_relaciones = contenido.get("relaciones")
        if isinstance(crudo_carpetas, dict) and isinstance(crudo_relaciones, list):
            carpetas_cache = {str(k): list(v) for k, v in crudo_carpetas.items()}
            # El cache es confiable sólo si TODA carpeta que recuerda sigue
            # existiendo HOY con la MISMA huella -- cualquier discrepancia
            # (desaparecida, tamaño/mtime distinto) invalida por completo
            # en vez de intentar restar evidencia a ciegas.
            cache_valido = all(
                nombre in huellas_actuales and huellas_actuales[nombre] == huella
                for nombre, huella in carpetas_cache.items()
            )
            if cache_valido:
                for fila in crudo_relaciones:
                    if isinstance(fila, dict):
                        clave = tuple(str(fila.get(k, "")) for k in _CAMPOS_RELACION_HISTORICA)
                        relaciones_por_clave[clave] = fila
    except (OSError, json.JSONDecodeError, AttributeError, TypeError, ValueError):
        cache_valido = False

    if not cache_valido:
        carpetas_cache = {}
        relaciones_por_clave = {}

    # Carpetas nuevas o PENDIENTES (ilegibles en una llamada anterior, por
    # eso nunca registradas): se parsean. Una carpeta sólo queda registrada
    # como incorporada si se leyó completa Y su huella no cambió durante la
    # lectura (un `viajes.csv` todavía escribiéndose no se congela a medias:
    # se reintenta). Las ilegibles no aportan nada parcial y no impiden
    # guardar lo demás -- antes, un solo `csv.Error` abortaba toda la
    # llamada sin escribir el cache y forzaba el escaneo completo siempre.
    carpetas_nuevas = [
        nombre for nombre in sorted(huellas_actuales) if nombre not in carpetas_cache
    ]
    incorporadas: dict[str, list[int]] = {}
    # Leídas pero NO registradas (huella cambió durante la lectura): valen
    # para esta llamada, pero nunca entran al cache -- si la carpeta luego
    # desaparece, el cache no puede seguir sirviendo su evidencia.
    solo_esta_llamada: dict[tuple[str, ...], dict[str, object]] = {}
    for nombre in carpetas_nuevas:
        ruta = raiz / "reportes" / nombre / "viajes.csv"
        filas = _leer_reporte_historico(ruta)
        if filas is None:
            continue
        registrable = _huella_reporte(ruta) == huellas_actuales[nombre]
        destino = relaciones_por_clave if registrable else solo_esta_llamada
        for fila in filas:
            clave = tuple(str(fila.get(k, "")) for k in _CAMPOS_RELACION_HISTORICA)
            destino[clave] = fila
        if registrable:
            incorporadas[nombre] = huellas_actuales[nombre]

    if incorporadas or not cache_valido:
        _escribir_cache_atomico(ruta_cache, {
            "carpetas": {**carpetas_cache, **incorporadas},
            "relaciones": list(relaciones_por_clave.values()),
        })

    return list({**relaciones_por_clave, **solo_esta_llamada}.values())


def _relaciones_historicas_operacionales(raiz: Path) -> list[dict[str, object]]:
    """Registro portable sólo si la migración de la empresa está completa,
    verificada y activada; si no (o si el registro es ilegible o
    incompatible), el lector histórico vigente más la evidencia capturada
    de reportes publicados sin snapshot. Así el consumidor nunca abandona
    los reportes antes de tiempo ni pierde evidencia."""
    from atlas_core.registro_relaciones_operacionales import (
        relaciones_de_reportes_publicados, relaciones_si_activo,
    )
    relaciones = relaciones_si_activo(raiz)
    if relaciones is not None:
        return relaciones
    historicas = _leer_relaciones_historicas_reportadas(raiz)
    # Publicación rotativa: la evidencia de los reportes vigentes que ya no
    # quedan como snapshot se capturó en el registro; se suma a la de los
    # reportes históricos (sin duplicar) para que el lector no pierda nada.
    publicadas = relaciones_de_reportes_publicados(raiz) or []
    if not publicadas:
        return historicas

    def _clave(fila: dict[str, object]) -> tuple[str, ...]:
        return tuple(str(fila.get(k, "")).strip() for k in _CAMPOS_RELACION_HISTORICA)

    vistas = {_clave(fila) for fila in historicas}
    return [*historicas, *(fila for fila in publicadas if _clave(fila) not in vistas)]


def enriquecer_decisiones_bandeja(
    *, decisiones: list[dict[str, object]], carpeta_catalogos: str | Path, ruta_dataset: str | Path,
    relaciones_historicas: list[dict[str, object]] | None = None,
    decisiones_aplicadas: list[dict[str, object]] | None = None,
) -> list[dict[str, object]]:
    """Cadena de enriquecimiento con la que `reconciliar_bandeja_decisiones`
    publica la bandeja (vehículo, cliente, código cliente, obra y COD
    DESTINATARIO), extraída sin cambios para que la confirmación focal de un
    destino publique sus tarjetas con el MISMO contenido, sin reconciliar
    toda la bandeja. `relaciones_historicas=None` las lee sólo si hay una
    decisión de vehículo (mismo short-circuit de la reconciliación).
    Nunca escribe nada."""
    from atlas_core.catalogo_clientes import CatalogoClientes
    from atlas_core.catalogo_obras_destinos import CatalogoObrasDestinos
    from atlas_core.codigo_cliente_destinatario import (
        CatalogoCodigosCliente, enriquecer_decisiones_cliente_por_codigo,
        enriquecer_decisiones_obra_por_destinatario,
    )
    from atlas_core.decisiones_pendientes import (
        enriquecer_decisiones_cliente, enriquecer_decisiones_obra, enriquecer_decisiones_vehiculo,
    )
    from atlas_core.evidencia_entidades import AlmacenEvidenciaEntidades
    from atlas_core.verificacion_externa import CacheVerificacionExterna

    catalogos = Path(carpeta_catalogos)
    dataset = Path(ruta_dataset)
    guias_scope = guias_en_alcance(dataset)
    if guias_scope is not None:
        decisiones = [d for d in decisiones if str((d.get('documento') or {}).get('numero_guia','')).strip() in guias_scope]
    if relaciones_historicas is None:
        relaciones_historicas = (
            _relaciones_historicas_operacionales(catalogos.parent)
            if any(str(d.get("tipo", "")) == "VEHICULO_DESCONOCIDO" for d in decisiones) else []
        )
    decisiones_aplicadas_ledger = list(decisiones_aplicadas or [])
    filas = _leer_filas(dataset)
    try:
        vehiculos = cargar_catalogo_vehiculos(catalogos / "vehiculos.json").homologables()
    except (OSError, CatalogoVehiculosAusenteError, CatalogoVehiculosCorruptoError, VersionCatalogoVehiculosDesconocidaError):
        vehiculos = ()
    enriquecidas_locales = enriquecer_decisiones_vehiculo(
        decisiones=decisiones, filas=filas, vehiculos=vehiculos,
        relaciones_historicas=relaciones_historicas,
        decisiones_aplicadas=decisiones_aplicadas_ledger,
    )

    try:
        clientes_confirmados = [
            c for c in CatalogoClientes(catalogos / "clientes.json").listar()
            if c.estado_calidad == "CONFIRMADO" and c.estado_vigencia == "ACTIVO"
        ]
    except (OSError, ValueError):
        clientes_confirmados = ()
    try:
        confirmaciones = AlmacenEvidenciaEntidades(catalogos / "evidencia_entidades.json").listar()
    except (OSError, ValueError):
        confirmaciones = ()
    try:
        cache_externa = CacheVerificacionExterna.desde_dict(
            json.loads((catalogos / "verificacion_externa_cache.json").read_text(encoding="utf-8"))
        )
    except (OSError, json.JSONDecodeError, ValueError):
        cache_externa = CacheVerificacionExterna()
    evidencia_externa_clientes = {clave: cache_externa.obtener(clave) or () for clave in cache_externa.entradas}
    enriquecidas_locales = enriquecer_decisiones_cliente(
        decisiones=enriquecidas_locales, clientes=clientes_confirmados, confirmaciones=confirmaciones,
        evidencia_externa_por_clave=evidencia_externa_clientes,
    )
    # Bloque P0 CÓDIGO CLIENTE/DESTINATARIO: evidencia COMPLEMENTARIA
    # en un campo aparte (`evaluacion_evidencia_codigo`) -- nunca
    # reemplaza ni sube el nivel de `evaluacion_evidencia` de arriba
    # (RUT/nombre), ver contrato P0 punto B.
    enriquecidas_locales = enriquecer_decisiones_cliente_por_codigo(
        decisiones=enriquecidas_locales, filas=filas,
        clientes=clientes_confirmados,
        catalogo_codigos=CatalogoCodigosCliente(catalogos / "codigos_cliente.json"),
    )
    try:
        obras_vigentes = CatalogoObrasDestinos(
            ruta=catalogos / "obras_destinos.json", ruta_clientes=catalogos / "clientes.json",
            ruta_destinos=catalogos / "destinos_maestros.json",
        ).listar_obras()
    except (OSError, ValueError):
        obras_vigentes = ()
    enriquecidas_locales = enriquecer_decisiones_obra(
        decisiones=enriquecidas_locales, obras=obras_vigentes, evidencia_externa_por_clave=evidencia_externa_clientes,
    )
    # Bloque P0 CÓDIGO CLIENTE/DESTINATARIO: evidencia complementaria
    # de OBRA_DESCONOCIDA por relación observada cliente+COD
    # DESTINATARIO -> obra histórica; contexto informativo para
    # DESTINO_NO_RESUELTO -- nunca toca despachar_a_crudo/dirección
    # (contrato P0 puntos C/E).
    enriquecidas_locales = enriquecer_decisiones_obra_por_destinatario(
        decisiones=enriquecidas_locales, filas=filas,
    )
    return enriquecidas_locales


def reconciliar_bandeja_decisiones(
    *, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc),
    cache_memoizacion: dict[tuple[object, ...], list[dict[str, object]]] | None = None,
    guias_objetivo: set[str] | None = None,
) -> dict[str, object]:
    """Bloque RECONCILIACIÓN D1 -- re-publica la bandeja de decisiones
    pendientes vigente con un `dataset_sha256`/`catalogos_sha256` frescos,
    sin re-ejecutar OCR ni tocar el CSV documental. Necesario después de
    cualquier escritura controlada del dataset que no haya pasado por
    `generar_artefacto` (p. ej. la aplicación directa de ruta/km de un
    bloque anterior, que deja el `dataset_sha256` del artefacto desalineado
    del dataset real -- `aplicar_decision_obra` seguiría rechazando
    correctamente CUALQUIER decisión con `DecisionObsoletaError` hasta
    reconciliar).

    Reutiliza exclusivamente mecanismos ya existentes, en este orden:
    1. `regenerar_decisiones_persistidas` -- conserva sólo las decisiones
       todavía vigentes (descarta, por ejemplo, cualquier
       `VEHICULO_DESCONOCIDO` cuya patente documental ya homologó por otra
       vía), refresca contexto de apoyo (cliente/obra) por ID, y normaliza
       `acciones_permitidas` a la base de cada tipo.
    2. `enriquecer_decisiones_vehiculo` -- SÓLO DESPUÉS del paso anterior
       (que resetea `acciones_permitidas`): añade candidatos por
       asociación histórica de RUT de chofer a las `VEHICULO_DESCONOCIDO`
       que todavía no traigan ninguno, sumando `USAR_PATENTE_EXISTENTE`/
       `SELECCIONAR_OTRA_PATENTE` a las acciones ya normalizadas. Nunca
       autocorrige, nunca decide por mayoría/repetición documental.
    2b. MOTOR DE EVIDENCIA FASE 3 -- `enriquecer_decisiones_cliente`/
       `enriquecer_decisiones_obra`: añaden `evaluacion_evidencia`/
       `candidatos_evidencia` (informativo -- nunca cambia qué acciones
       puede aplicar el humano) a `CLIENTE_DESCONOCIDO`/`ALIAS_CANDIDATO`/
       `OBRA_DESCONOCIDA`, usando confirmaciones humanas independientes ya
       registradas y evidencia externa cacheada, si existen.
    3. `generar_artefacto` -- filtra contra el ledger (ninguna decisión ya
       cerrada, de cualquier tipo, resucita mientras su `decision_id` --
       que depende de la evidencia -- no cambie) y publica con los hashes
       actuales.
    4. MOTOR DE EVIDENCIA FASE 4 -- decisión de producto de Javier:
       `RESUELTO_AUTOMATICAMENTE` se aplica SOLO, sin pedir un clic.
       Reutiliza `aplicar_decision_obra` (nunca un segundo camino de
       escritura), `actor="ATLAS_AUTOMATICO"` -- auditable y
       distinguible de una confirmación humana en el ledger.
       `ALIAS_CANDIDATO` (CONFIRMAR_ALIAS), `VEHICULO_DESCONOCIDO`
       (USAR_PATENTE_EXISTENTE -- sólo cuando `evaluar_evidencia_patente`
       encuentra un único candidato con corroboración documental
       independiente Y similitud OCR calibrada, ver
       `decisiones_pendientes.evaluar_evidencia_patente`) y, desde Bloque
       472339/CASA HELSINSKI, `OBRA_DESCONOCIDA` (REGISTRAR -- sólo
       cuando `evaluar_evidencia_obra` encuentra evidencia externa
       OFICIAL/CORPORATIVO, sin contradicciones, que corrobora EXACTAMENTE
       la dirección documental ya resuelta del mismo documento, sin
       ambigüedad) pueden alcanzar `RESUELTO_AUTOMATICAMENTE` hoy
       (`CLIENTE_DESCONOCIDO` todavía no tiene una fuente de evidencia
       calibrada para ese nivel -- ver `atlas_core.motor_evidencia_clientes`);
       cuando la tenga, este mismo mecanismo la cubre sin cambios.
       Punto fijo acotado (`MAX_ITERACIONES_AUTO_RESOLUCION`): una
       aplicación puede desbloquear otra (una confirmación nueva puede
       cruzar el umbral de independencia para una decisión hermana), así
       que se repite hasta que una pasada no aplique nada más.

    No modifica ningún catálogo ni el CSV documental por sí sola (el paso
    4 SÍ escribe catálogos/ledger -- exactamente lo mismo que ya hace
    `aplicar_decision_obra` para una confirmación humana, con el mismo
    respaldo/rollback transaccional).

    `cache_memoizacion` (Bloque P0 MEMOIZACIÓN, opcional -- ver docstring
    de `regenerar_decisiones_persistidas`): se reenvía tal cual a cada
    invocación interna de `regenerar_decisiones_persistidas` (incluidas
    las del punto fijo acotado -- una iteración cuyos insumos SÍ cambiaron
    respecto de la anterior nunca usa la caché, sólo las repeticiones con
    huella idéntica)."""
    from atlas_core.aplicacion_decisiones import aplicar_decision_obra
    from atlas_core.catalogo_clientes import CatalogoClientes
    from atlas_core.catalogo_obras_destinos import CatalogoObrasDestinos
    from atlas_core.codigo_cliente_destinatario import (
        CatalogoCodigosCliente, enriquecer_decisiones_cliente_por_codigo,
        enriquecer_decisiones_obra_por_destinatario,
    )
    from atlas_core.decisiones_pendientes import (
        NOMBRE_ARTEFACTO, enriquecer_decisiones_cliente, enriquecer_decisiones_obra,
        enriquecer_decisiones_vehiculo, generar_artefacto, regenerar_decisiones_persistidas,
    )
    from atlas_core.evidencia_entidades import AlmacenEvidenciaEntidades
    from atlas_core.verificacion_externa import CacheVerificacionExterna

    raiz = Path(raiz_atlas)
    catalogos = raiz / "catalogos_privados"
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    artefacto_ruta = actual / NOMBRE_ARTEFACTO
    # Un alcance explicito nunca amplia el contexto causal heredado.
    with alcance_guias(dataset, guias_objetivo):
        guias_objetivo = guias_en_alcance(dataset)
    if guias_objetivo is not None:
        # P-036 fase 2 (482263/482264): una discrepancia entre guías se
        # re-evalúa entera si cualquiera de sus guías está en alcance; si no,
        # corregir 482264 dejaba publicada la tarjeta anclada en 482263.
        try:
            _bandeja_previa = json.loads(artefacto_ruta.read_text(encoding="utf-8")).get("decisiones", [])
        except (OSError, json.JSONDecodeError, AttributeError):
            _bandeja_previa = []
        from atlas_core.visibilidad_documentos import ampliar_alcance
        guias_objetivo = ampliar_alcance(guias_objetivo, [d for d in _bandeja_previa if isinstance(d, dict)])
    # Bloque P0 SHORT-CIRCUIT -- `relaciones_historicas` (ver más abajo,
    # después de conocer `pendientes_actuales`) sólo se calcula si de
    # verdad hay una decisión que la use (`VEHICULO_DESCONOCIDO`, la
    # única consumida por `enriquecer_decisiones_vehiculo`). Una bandeja
    # vacía o sin decisiones de vehículo cuesta prácticamente cero en
    # esta parte -- referenciada por `_regenerar_enriquecer_publicar` vía
    # closure (Python resuelve la variable libre al momento de la
    # llamada, no de la definición, así que asignarla más abajo, antes
    # de invocar el closure, es seguro).
    relaciones_historicas: list[dict[str, object]] = []
    def en_alcance(decision):
        return guias_objetivo is None or str((decision.get('documento') or {}).get('numero_guia','')) in guias_objetivo
    ledger_fecha_disponible = False
    try:
        _ledger = json.loads((actual / "decisiones_aplicadas.json").read_text(encoding="utf-8"))
        decisiones_aplicadas_ledger = [
            a for a in (_ledger.get("aplicaciones") or []) if isinstance(a, dict)
        ]
        ledger_fecha_disponible = isinstance(_ledger.get("aplicaciones"), list)
    except (OSError, json.JSONDecodeError, AttributeError):
        decisiones_aplicadas_ledger = []

    def _regenerar_enriquecer_publicar(pendientes: list[dict[str, object]]) -> dict[str, object]:
        conservadas = [d for d in pendientes if not en_alcance(d)]
        vigentes_locales = regenerar_decisiones_persistidas(
            decisiones=[d for d in pendientes if en_alcance(d)], carpeta_catalogos=catalogos, ruta_dataset=dataset,
            cache_memoizacion=cache_memoizacion,
        )
        enriquecidas_locales = enriquecer_decisiones_bandeja(
            decisiones=vigentes_locales, carpeta_catalogos=catalogos, ruta_dataset=dataset,
            relaciones_historicas=relaciones_historicas, decisiones_aplicadas=decisiones_aplicadas_ledger,
        )

        # La publicacion conserva las tarjetas ajenas exactas, incluso
        # frente al filtrado de ledger o enriquecimiento de la bandeja.
        with alcance_guias(dataset, guias_objetivo):
            bandeja_local = generar_artefacto(
                ruta_dataset=dataset, carpeta_catalogos=catalogos,
                decisiones=[*conservadas, *enriquecidas_locales], ruta_salida=artefacto_ruta, reloj=reloj,
            )
        return {"vigentes": vigentes_locales, "bandeja": bandeja_local}

    try:
        artefacto_actual = json.loads(artefacto_ruta.read_text(encoding="utf-8"))
        pendientes_actuales = artefacto_actual.get("decisiones", [])
    except (OSError, json.JSONDecodeError):
        pendientes_actuales = []

    # La misma reconciliación atiende ingresos focales e históricos; la
    # recepción sólo genera una pregunta, nunca una fecha nueva ni ledger.
    if ledger_fecha_disponible:
        from atlas_core.alertas_fecha import actualizar_alertas
        pendientes_actuales = actualizar_alertas(
            _leer_filas(dataset), pendientes_actuales, decisiones_aplicadas_ledger,
            guias_objetivo=guias_objetivo,
        )
    # P-028 (480728): un transporte guardado incompleto o no válido se pide a
    # una persona en Revisión (B1 en la tarjeta); nunca se corrige solo.
    from atlas_core.alertas_transporte import actualizar_alertas_transporte
    try:
        pendientes_actuales = actualizar_alertas_transporte(
            _leer_filas(dataset), pendientes_actuales, guias_objetivo=guias_objetivo)
    except (OSError, ValueError) as exc:
        # Sin dataset legible no se publica la señal; la reconciliación sigue.
        logger.warning("No se pudieron evaluar los transportes inválidos (P-028): %s", exc)

    # Bloque 472339/CASA HELSINSKI -- red de seguridad GENERAL: antes de
    # reconciliar, se completa cualquier decisión de obra/destino
    # faltante para una fila que todavía tiene el motivo
    # OBRA_DESTINO_SIN_CORROBORAR vigente pero ninguna tarjeta pendiente
    # (nunca motivo sin decisión) -- sin OCR, ver
    # `regenerar_decisiones_obra_faltantes_sin_ocr`.
    # Ambos detectores leen solo las filas del alcance causal. Las
    # tarjetas ajenas ya existentes se conservan, pero no se crean nuevas.
    with alcance_guias(dataset, guias_objetivo):
        pendientes_actuales = regenerar_decisiones_obra_faltantes_sin_ocr(
            ruta_dataset=dataset, carpeta_catalogos=catalogos,
            decisiones_pendientes=pendientes_actuales, ruta_ledger=actual / "decisiones_aplicadas.json",
        )
        pendientes_actuales = regenerar_decisiones_vehiculo_faltantes_sin_ocr(
            ruta_dataset=dataset, carpeta_catalogos=catalogos, decisiones_pendientes=pendientes_actuales,
        )

    # Bloque P0 SHORT-CIRCUIT -- ver comentario junto a la declaración de
    # `relaciones_historicas` más arriba. `pendientes_actuales` ya es el
    # conjunto COMPLETO de instancias de decisión para esta corrida (las
    # pasadas siguientes sólo filtran/enriquecen/auto-aplican miembros de
    # este mismo conjunto -- nunca fabrican un tipo nuevo de la nada), así
    # que basta evaluar esto UNA vez, antes de la primera pasada.
    # El ingreso focal usa evidencia del dataset y del ledger vigentes.
    # Consultar reportes antiguos aqui descarga/abre el historial de Drive
    # incluso con cache frio o invalidado y retiene el escritor de Desktop.
    # El enriquecimiento historico queda para la reconciliacion global;
    # una evidencia ausente nunca autoriza una confirmacion nueva.
    if guias_objetivo is None and any(
        str(d.get("tipo", "")) == "VEHICULO_DESCONOCIDO" for d in pendientes_actuales
    ):
        relaciones_historicas = _relaciones_historicas_operacionales(raiz)

    resultado_primero = _regenerar_enriquecer_publicar(pendientes_actuales)
    vigentes = resultado_primero["vigentes"]
    bandeja = resultado_primero["bandeja"]

    # Bloque VEHÍCULO E2 -- acción de aplicación automática por tipo:
    # ALIAS_CANDIDATO vincula la canónica sugerida vía CONFIRMAR_ALIAS
    # (ya existente); VEHICULO_DESCONOCIDO hace lo mismo vía
    # USAR_PATENTE_EXISTENTE (exige exactamente un candidato en
    # `decision["candidatos"]" -- garantizado por
    # `evaluar_evidencia_patente`, que sólo alcanza
    # RESUELTO_AUTOMATICAMENTE con un único competidor en el nivel más
    # alto). Nunca CLIENTE_DESCONOCIDO con REGISTRAR: eso crearía una
    # entidad nueva sin ninguna fuente de evidencia calibrada para ese
    # nivel todavía (ver `atlas_core.motor_evidencia_clientes`).
    #
    # Bloque 472339/CASA HELSINSKI -- OBRA_DESCONOCIDA SÍ se agrega aquí
    # con REGISTRAR, a diferencia de CLIENTE_DESCONOCIDO: a partir de este
    # bloque `evaluar_evidencia_obra` SÍ tiene una fuente calibrada para
    # RESUELTO_AUTOMATICAMENTE (evidencia externa OFICIAL/CORPORATIVO,
    # sin contradicciones, que corrobora EXACTAMENTE la dirección
    # documental ya resuelta del mismo documento). REGISTRAR sí crea una
    # entidad nueva aquí -- a diferencia del resto de esta tabla -- pero
    # `aplicar_decision_obra` usa el nombre CANÓNICO de esa evidencia
    # (nunca el texto OCR aproximado) y conserva el texto documental como
    # alias, exactamente como haría un humano que REGISTRA a mano viendo
    # la misma evidencia.
    _ACCION_AUTO_POR_TIPO = {
        "ALIAS_CANDIDATO": "CONFIRMAR_ALIAS", "VEHICULO_DESCONOCIDO": "USAR_PATENTE_EXISTENTE",
        "OBRA_DESCONOCIDA": "REGISTRAR",
    }

    # Bloque VEHÍCULO E3 -- `evaluar_evidencia_patente` puede alcanzar
    # RESUELTO_AUTOMATICAMENTE con un ÚNICO candidato en el NIVEL MÁS ALTO
    # pero conservando en `candidatos` competidores de nivel inferior
    # (caso real 472477: JD8659 con confirmación humana asociada al RUT +
    # JE8659 con un transporte independiente real -- un tier por debajo).
    # `USAR_PATENTE_EXISTENTE` exige EXACTAMENTE un candidato; con más de
    # uno, la vía canónica es `SELECCIONAR_OTRA_PATENTE` indicando la
    # ganadora. Dos o más candidatos EMPATADOS en el nivel más alto ->
    # NO hay ganadora única -> la tarjeta se conserva para Javier
    # ("dos plausibles -> preguntar").
    _ORDEN_NIVEL = {"CONFIRMACION_HUMANA": 0, "DOCUMENTAL_INDEPENDIENTE": 1, "DOCUMENTAL_DEBIL": 2}

    def _ganadora_unica_patente(decision: dict) -> str | None:
        cands = decision.get("candidatos") or []
        if not cands:
            return None
        if len(cands) == 1:
            return None  # ya lo cubre USAR_PATENTE_EXISTENTE
        # Bloque VEHÍCULO E4: la ganadora la decide el motor de evidencia
        # (compatibilidad con la lectura documental), nunca sólo el nivel.
        ganadora_motor = str((decision.get("evaluacion_evidencia") or {}).get("ganadora") or "")
        if ganadora_motor:
            return ganadora_motor if any(str(c.get("patente")) == ganadora_motor for c in cands) else None
        rangos = [(_ORDEN_NIVEL.get(str(c.get("nivel", "")), 9), c) for c in cands]
        mejor = min(r for r, _ in rangos)
        top = [c for r, c in rangos if r == mejor]
        return str(top[0].get("patente") or "") if len(top) == 1 else None

    aplicadas_automaticamente: list[dict[str, object]] = []
    for _ in range(MAX_ITERACIONES_AUTO_RESOLUCION):
        candidatas = [
            d for d in bandeja["decisiones"]
            if en_alcance(d) and d.get("tipo") in _ACCION_AUTO_POR_TIPO
            and (d.get("evaluacion_evidencia") or {}).get("resultado") == "RESUELTO_AUTOMATICAMENTE"
            and (
                d.get("tipo") != "VEHICULO_DESCONOCIDO"
                or len(d.get("candidatos") or []) == 1
                or _ganadora_unica_patente(d) is not None
            )
        ]
        if not candidatas:
            break
        for decision in candidatas:
            accion_auto = _ACCION_AUTO_POR_TIPO[decision["tipo"]]
            patente_elegida = None
            if decision["tipo"] == "VEHICULO_DESCONOCIDO" and len(decision.get("candidatos") or []) > 1:
                patente_elegida = _ganadora_unica_patente(decision)
                accion_auto = "SELECCIONAR_OTRA_PATENTE"
            resultado_aplicacion = aplicar_decision_obra(
                raiz_atlas=raiz, decision_id=decision["decision_id"],
                accion=accion_auto, patente_elegida=patente_elegida,
                actor="ATLAS_AUTOMATICO", reloj=reloj,
            )
            aplicadas_automaticamente.append({
                "decision_id": decision["decision_id"], "documento": decision.get("documento"),
                "valor_documental": decision.get("valor_documental"),
                "patente_canonica": patente_elegida, "resultado": resultado_aplicacion,
            })
        pendientes_tras_aplicar = json.loads(artefacto_ruta.read_text(encoding="utf-8")).get("decisiones", [])
        resultado_pasada = _regenerar_enriquecer_publicar(pendientes_tras_aplicar)
        bandeja = resultado_pasada["bandeja"]

    return {
        "decisiones_antes": len(pendientes_actuales),
        "decisiones_conservadas": len(vigentes),
        "decisiones_publicadas": len(bandeja["decisiones"]),
        "decisiones_aplicadas_automaticamente": aplicadas_automaticamente,
        "bandeja": bandeja,
    }


def reconciliar_segunda_pasada_universal_sin_ocr(
    *, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc),
    archivos_objetivo: set[str] | None = None,
    cache_memoizacion: dict[tuple[object, ...], list[dict[str, object]]] | None = None,
) -> dict[str, object]:
    """Bloque AUTORIDAD OPERACIONAL / SEGUNDA PASADA UNIVERSAL -- SIN OCR,
    SIN RED. Da a una operación HISTÓRICA (que ya migró a una
    `RULESET_VERSION` anterior a que existiera este criterio) la misma
    oportunidad que un lote nuevo: TODA decisión pendiente CLIENTE_
    CANDIDATO/CLIENTE_DESCONOCIDO/OBRA_DESCONOCIDA/VEHICULO_DESCONOCIDO
    pasa por convergencia determinista (`atlas_core.atlas_ia.convergencia`)
    antes de quedar para Javier. `orquestador=None` -> nunca B1 aquí
    (B1 es una llamada de red; la reconciliación histórica se mantiene
    determinista). Al resolver: corrige la fila (valor OCR + evidencia
    conservados en `metricas_procesamiento_json`), regenera la bandeja por
    el mecanismo canónico (`regenerar_decisiones_persistidas` +
    `generar_artefacto`, que filtra contra el ledger -- ninguna decisión
    ya cerrada por un humano resucita, ninguna se duplica) y publica con
    hashes frescos. Dos candidatos plausibles / variación grande / sin
    OCR -> la decisión se conserva intacta. Idempotente.

    `archivos_objetivo` (Bloque P0 RECONCILIACIÓN FOCAL, opcional --
    `None` conserva el barrido de SIEMPRE, TODOS los archivos del
    dataset): cuando se entrega, sólo las decisiones pendientes de esos
    archivos entran a la segunda pasada -- el resto de la bandeja se
    conserva intacta (nunca se descarta, nunca se toca; `_segunda_pasada_
    universal` ya filtra internamente por archivo, esto sólo acota qué
    universo de archivos se le declara "en juego" para ESTA llamada).
    Pensado para una reconciliación disparada por una ingesta puntual
    (guía(s) nueva(s) + afectadas causales) -- el mantenimiento/
    reconciliación global sigue disponible sin pasar este argumento.

    `cache_memoizacion` (Bloque P0 MEMOIZACIÓN): ver docstring de
    `regenerar_decisiones_persistidas`."""
    from atlas_core.decisiones_pendientes import (
        NOMBRE_ARTEFACTO, generar_artefacto, regenerar_decisiones_persistidas,
    )
    from atlas_core.procesamiento_masivo import _segunda_pasada_universal

    raiz = Path(raiz_atlas)
    catalogos = raiz / "catalogos_privados"
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    artefacto_ruta = actual / NOMBRE_ARTEFACTO
    if not dataset.is_file():
        return {"aplicado": False, "motivo": "SIN_DATASET"}
    try:
        pendientes = json.loads(artefacto_ruta.read_text(encoding="utf-8")).get("decisiones", [])
    except (OSError, json.JSONDecodeError):
        pendientes = []
    if not pendientes:
        return {"aplicado": False, "motivo": "SIN_DECISIONES", "metricas": {}}

    try:
        if archivos_objetivo is not None:
            archivos = set(archivos_objetivo)
        else:
            archivos = {
                str(f.get("archivo", "")).strip()
                for f in _leer_filas(dataset)
                if str(f.get("archivo", "")).strip()
            }
        metricas = _segunda_pasada_universal(dataset, archivos, pendientes, None, catalogos)
        vigentes = regenerar_decisiones_persistidas(
            decisiones=pendientes, carpeta_catalogos=catalogos, ruta_dataset=dataset,
            cache_memoizacion=cache_memoizacion,
        )
        bandeja = generar_artefacto(
            ruta_dataset=dataset, carpeta_catalogos=catalogos,
            decisiones=vigentes, ruta_salida=artefacto_ruta, reloj=reloj,
        )
    except (OSError, ValueError) as exc:
        # Esquema incompatible / catálogo ausente -- nunca tumba la
        # reconciliación (mismo criterio que el resto de la batería).
        return {"aplicado": False, "motivo": f"OMITIDO:{type(exc).__name__}", "metricas": {}}
    return {
        "aplicado": bool(metricas.get("resueltas_determinista")),
        "metricas": {k: v for k, v in metricas.items() if not isinstance(v, list)},
        "resoluciones_deterministas": metricas.get("resoluciones_deterministas", []),
        "decisiones_publicadas": len(bandeja["decisiones"]),
    }


def forzar_decision_correccion_destino(*, raiz_atlas: str | Path, numero_guia: str) -> dict[str, object]:
    """Bloque CORRECCIÓN HUMANA DE DESTINO -- publica (o reutiliza, si ya
    existe una idéntica) una decisión `DESTINO_NO_RESUELTO` para UN
    documento concreto, a pedido explícito de un humano: la acción
    "Corregir destino" de la sección Logística del viaje en Desktop, para
    un destino que Javier descubre erróneo FUERA de Revisión de Atlas
    (típicamente una guía cuya ruta ya quedó `RUTA_CALCULADA` -- ningún
    problema técnico que Atlas pudiera haber detectado solo).

    Reutiliza `detectar_decision_destino_no_resuelto(forzar=True)` para
    construir la decisión (misma forma, mismas acciones permitidas que
    cualquier `DESTINO_NO_RESUELTO` automática) y `reconciliar_bandeja_
    decisiones` (mismo mecanismo canónico de enriquecimiento/publicación
    que usa cualquier otra decisión, incluida la protección de
    `NOMBRE_LOCK_DECISIONES_PENDIENTES` contra una fusión concurrente) para
    publicarla -- ningún camino de aplicación nuevo: una vez publicada, la
    corrección real (invalidar derivados, geocodificar, calcular ruta,
    aprender la relación) la sigue haciendo `aplicar_decision_obra` con
    `REGISTRAR_DIRECCION`, exactamente como cualquier `DESTINO_NO_RESUELTO`
    detectada automáticamente. Idempotente: si Javier abre "Corregir
    destino" dos veces sin que el documento cambie, `decision_id` es el
    mismo -- nunca se duplica la tarjeta."""
    from atlas_core.decisiones_pendientes import (
        NOMBRE_ARTEFACTO, NOMBRE_LOCK_DECISIONES_PENDIENTES,
        _generar_artefacto_sin_lock, detectar_decision_destino_no_resuelto,
    )

    raiz = Path(raiz_atlas)
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    catalogos = raiz / "catalogos_privados"
    guia = str(numero_guia or "").strip()
    if not guia:
        return {"ok": False, "error": "Debe indicar el número de guía a corregir."}
    if not dataset.is_file():
        return {"ok": False, "error": "No hay un dataset operacional vigente."}
    fila = next(
        (f for f in _leer_filas(dataset) if str(f.get("numero_guia", "")).strip() == guia), None,
    )
    if fila is None:
        return {"ok": False, "error": "No se encontró ese documento en el dataset vigente."}
    decision = detectar_decision_destino_no_resuelto(
        archivo=str(fila.get("archivo") or guia), fila=fila, carpeta_catalogos=catalogos, forzar=True,
    )
    if decision is None:
        # Único caso real de abstención con `forzar=True`: sin origen
        # confirmado todavía -- preguntar por destino antes no aporta
        # nada (ver docstring de `detectar_decision_destino_no_resuelto`).
        return {
            "ok": False,
            "error": "Este documento todavía no tiene un origen confirmado. Resuelva primero el origen en Revisión de Atlas.",
        }
    artefacto_ruta = actual / NOMBRE_ARTEFACTO
    with bloqueo_sesion(actual, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        try:
            pendientes_actuales = json.loads(artefacto_ruta.read_text(encoding="utf-8")).get("decisiones", [])
        except (OSError, json.JSONDecodeError):
            pendientes_actuales = []
        ya_publicada = any(
            str(d.get("decision_id", "")) == decision["decision_id"] for d in pendientes_actuales
        )
        if not ya_publicada:
            _generar_artefacto_sin_lock(
                ruta_dataset=dataset, carpeta_catalogos=catalogos,
                decisiones=[*pendientes_actuales, decision], ruta_salida=artefacto_ruta,
            )
    # Bloque CONSISTENCIA OPERACIONAL -- la misma reconciliación canónica
    # que corre tras cualquier otra publicación de decisión: enriquece
    # (vehículo/cliente/obra), reconcilia contra el dataset/ledger vigente
    # (nunca resucita algo ya terminal) y republica -- fuera del lock de
    # arriba, igual que hace `aplicar_decision_pendiente.py` tras una
    # `DecisionObsoletaError`.
    resultado = reconciliar_bandeja_decisiones(raiz_atlas=raiz)
    decision_publicada = next(
        (
            d for d in resultado["bandeja"]["decisiones"]
            if str(d.get("decision_id", "")) == decision["decision_id"]
        ),
        None,
    )
    if decision_publicada is None:
        # Bloque CORRECCIÓN HUMANA DE DESTINO -- caso real detectado en
        # vivo (464367, demostración visual): la reconciliación canónica
        # de arriba puede suprimir la tarjeta recién publicada si, en el
        # mismo instante, ya existe una relación obra<->destino CONFIRMADA
        # cuya calle corrobora literalmente ESTE MISMO texto (R13/R18 --
        # p. ej. Javier ya corrigió y confirmó esta obra segundos antes, y
        # nadie volvió a cambiar el texto documental desde entonces). Sin
        # este chequeo, se devolvía `ok: True` con una decisión FANTASMA
        # (nunca realmente publicada) -- Desktop la mostraba como
        # aplicable, pero `aplicar_decision_obra` la rechazaba después
        # como "ya no está pendiente", una falla confusa y tardía. Ahora
        # se informa aquí mismo, de inmediato y con una razón real.
        return {
            "ok": False,
            "error": (
                "El destino de esta obra ya quedó confirmado con el texto actual -- "
                "no hay ninguna pregunta pendiente que corregir. Si el destino real es "
                "otro, edite primero la dirección documental."
            ),
        }
    return {"ok": True, "decision": decision_publicada}
