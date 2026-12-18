"""Contrato R3.1 de decisiones pendientes, separado del resultado documental.

El módulo sólo observa resultados y catálogos. Nunca aplica decisiones ni
modifica catálogos; la única escritura permitida es el artefacto versionado.
"""
from __future__ import annotations
from atlas_core.alcance_revalidacion import guias_en_alcance, conservar_decisiones_ajenas

import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping

from atlas_core.almacenamiento_portable import bloqueo_sesion, escribir_json_atomico
from atlas_core.investigacion_documental import (
    archivos_en_investigacion, excluir_decisiones_en_investigacion, raiz_desde_actual,
)

# Bloque CONSISTENCIA OPERACIONAL -- lock físico ÚNICO para
# `decisiones_pendientes.json`, el mismo nombre en TODO el codebase (nunca
# uno distinto por caller): la secuencia real siempre es "leer bandeja
# FRESCA -> fusionar candidatas -> deduplicar -> publicar" -- si esa
# secuencia completa no corre bajo el MISMO lock en cada sitio que la
# ejecuta, dos publicaciones concurrentes pueden fusionar cada una contra
# una foto vieja y la segunda en escribir pisa las decisiones que la
# primera acababa de agregar (last-writer-wins silencioso).
NOMBRE_LOCK_DECISIONES_PENDIENTES = "decisiones_pendientes"
from atlas_core.catalogo_clientes import (
    CatalogoClientes,
    EstadoCalidadCliente,
    EstadoVigenciaCliente,
    normalizar_nombre_cliente,
    normalizar_rut_cliente,
)
from atlas_core.catalogo_destinos import (
    calle_de_direccion_catalogo, direccion_confirmada_coincide, normalizar_nombre_destino,
)
from atlas_core.catalogo_obras_destinos import (
    CatalogoObrasDestinos,
    EstadoObra,
    EstadoVigencia,
    normalizar_nombre_obra,
)
from atlas_core.catalogo_plantas import CatalogoPlantas, Planta
from atlas_core.catalogo_vehiculos import (
    _diferencia_ocr_segura,
    cargar_catalogo_vehiculos,
    normalizar_patente_vehiculo,
    resolver_patente,
)
from atlas_core.catalogos import (
    buscar_empresa_por_rut,
    buscar_chofer_por_rut,
    corroborar_chofer_por_nombre_y_rut_documental,
    cargar_catalogo_json,
    normalizar_rut,
    resolver_nombre_chofer_difuso,
    resolver_nombre_cliente_difuso,
)
from atlas_core.convergencia_identidad_conocida import (
    RESULTADO_RESUELTO as _IDENTIDAD_RESUELTA,
    resolver_identidad_nominal_fuerte_chofer,
    resolver_identidad_nominal_fuerte_cliente,
    resolver_patente_operacional_canonica_por_chofer,
)
from atlas_core.evidencia_entidades import ConfirmacionIdentidad
from atlas_core.motor_evidencia_clientes import evaluar_evidencia_cliente
from atlas_core.motor_evidencia_obras import (
    _PATRON_RUIDO_NUMERICO_INICIAL, coincide_con_cliente_por_variacion_ortografica_menor, evaluar_evidencia_obra,
    resolver_obra_por_prefijo_documental_confirmado, resolver_obra_por_ruido_ocr_inicial,
    resolver_obra_por_variacion_ortografica_corroborada_por_destino, resolver_obra_por_variacion_ortografica_menor,
)
from atlas_core.rutas.geocerca import coordenada_ruteo_planta, distancia_km_haversine
from atlas_core.rutas.modelos import Coordenadas
from atlas_core.rutas.origen_evidencia import (
    MOTIVO_CONTRADICCION_OPERACIONAL,
    MOTIVO_ENCABEZADO_NO_CONFIABLE,
)
from atlas_core.validadores import EstadoValidacion, validar_rut_chileno
from atlas_core.verificacion_externa import EvidenciaExterna


SCHEMA_VERSION = 1
NOMBRE_ARTEFACTO = "decisiones_pendientes.json"
TIPOS_SOPORTADOS = frozenset({
    "VEHICULO_DESCONOCIDO", "CHOFER_DESCONOCIDO", "CHOFER_CANDIDATO", "CLIENTE_DESCONOCIDO", "CLIENTE_CANDIDATO",
    "OBRA_DESCONOCIDA", "DESTINO_SIN_CONFIRMAR", "ALIAS_CANDIDATO",
    "ORIGEN_NO_CONFIRMADO", "DESTINO_NO_RESUELTO", "CLIENTE_AUSENTE",
    "PESO_VIAJE_IMPLAUSIBLE", "PESO_NO_DISPONIBLE", "FECHA_SOSPECHOSA",
    # P-026: documento que no se pudo leer o sin folio (por archivo).
    "DOCUMENTO_SIN_LECTURA",
    # P-028 (480728): transporte guardado incompleto o no válido; se corrige con B1.
    # P0 18/12 (494023): también ausente o con la lectura OCR descartada.
    "TRANSPORTE_INVALIDO",
    # P0 18/12: transporte a un dígito o fecha contradictoria con una guía
    # correlativa del mismo tracto (``atlas_core.visibilidad_documentos``).
    "LECTURA_INCONSISTENTE",
})
_AUSENTES = {"", "No encontrado", "REVISAR", "Ilegible"}
# Peso total del viaje > 30 t (`credibilidad_campos`): Javier confirma que
# el peso documental es correcto, o escribe el peso real del documento.
ACCIONES_PESO_VIAJE_IMPLAUSIBLE = ("CONFIRMAR", "CORREGIR_PESO", "POSPONER")
# Caso real 483526 (transporte 0000367059): la foto trae peso y DESPACHAR A,
# pero el margen izquierdo cortado dejó al OCR sin sus etiquetas; la guía
# quedaba en revisión sin ninguna tarjeta. PESO_NO_DISPONIBLE y el motivo
# DESTINO_DOCUMENTAL_AUSENTE (tarjeta DESTINO_NO_RESUELTO) se corrigen con
# B1 en la propia tarjeta (DOCUMENTO_CORREGIR_CAMPO / destino operacional).
# Por decisión de Javier sólo se publican para guías ingresadas desde esta
# fecha (UTC); las anteriores siguen corrigiéndose por el chat de B1.
INGESTA_DESDE_TARJETAS_CAMPO_AUSENTE = "2026-10-28"
MOTIVO_DESTINO_DOCUMENTAL_AUSENTE = "DESTINO_DOCUMENTAL_AUSENTE"
ACCIONES_PESO_NO_DISPONIBLE = ("POSPONER",)


def _ingresada_desde_tarjetas_campo_ausente(fila: Mapping[str, str]) -> bool:
    return str(fila.get("fecha_ingesta_utc", "")).strip()[:10] >= INGESTA_DESDE_TARJETAS_CAMPO_AUSENTE


def _sin_destino_documental(fila: Mapping[str, str]) -> bool:
    return all(str(fila.get(campo, "")).strip() in _AUSENTES
               for campo in ("despachar_a_crudo", "direccion_entrega", "estado_ruta", "motivo_ruta"))


def _obra_esta_ausente(obra_canonica: str) -> bool:
    """Bloque OBRA AUSENTE (Codex 472477) -- mismo criterio EXACTO que ya
    usa `_decisiones_obra_para_cliente` para abstenerse de publicar
    `OBRA_DESCONOCIDA` (`obra_texto in _AUSENTES`): un campo `obra_destino`
    genuinamente vacío/placeholder (nunca extraído), nunca un texto real
    -- por raro que sea -- que sólo no calce con catálogo (ese caso sigue
    siendo, correctamente, terreno de `OBRA_DESCONOCIDA`)."""
    return str(obra_canonica or "").strip() in _AUSENTES

# R3.2/R3.2.1: pregunta operacional única para una entidad realmente
# desconocida -- registrarla, no registrarla o decidir después. Se usa tal
# cual para OBRA_DESCONOCIDA, VEHICULO_DESCONOCIDO y CLIENTE_DESCONOCIDO.
ACCIONES_ENTIDAD_DESCONOCIDA = ("REGISTRAR", "NO_REGISTRAR", "POSPONER")
TIPOS_ENTIDAD_DESCONOCIDA = frozenset({
    "OBRA_DESCONOCIDA", "VEHICULO_DESCONOCIDO", "CHOFER_DESCONOCIDO", "CLIENTE_DESCONOCIDO",
})
# R3.4: para DESTINO_SIN_CONFIRMAR la entidad (obra) ya se conoce; lo único
# pendiente es confirmar la relación obra<->destino -- pregunta distinta a
# "registrar una entidad nueva", por eso usa su propio set de acciones.
ACCIONES_DESTINO_SIN_CONFIRMAR = ("CONFIRMAR", "NO_CONFIRMAR", "POSPONER")
# Bloque CLIENTE_CANDIDATO (R4.8) -- tipo reservado en TIPOS_SOPORTADOS desde
# R3.1 y nunca implementado hasta ahora. Distinto de ALIAS_CANDIDATO (que
# exige RUT exacto como anclaje) y de CLIENTE_DESCONOCIDO (registrar una
# entidad genuinamente nueva): aquí el nombre documental coincide -- difuso
# o por alias, mismo motor ya calibrado para chofer/empresa -- con un
# cliente YA CONFIRMADO/ACTIVO, pero el documento no trae un RUT que lo
# corrobore. Mismas tres acciones que DESTINO_SIN_CONFIRMAR (confirmar/
# rechazar/posponer una relación ya sugerida, no registrar nada nuevo).
ACCIONES_CLIENTE_CANDIDATO = ("CONFIRMAR", "NO_CONFIRMAR", "POSPONER")
# Coincidencias de `resolver_nombre_cliente_difuso`/`resolver_nombre_empresa_difuso`
# que representan evidencia real de identidad, no una adivinanza -- mismo
# set ya usado en `procesamiento_masivo.py` para corroboración cruzada.
_ESTADOS_NOMBRE_SEGUROS = {"SIN_CAMBIO", "ALIAS", "COINCIDENCIA_SEGURA"}
# Bloque ORIGEN D1: distinta otra vez -- aquí no se registra ni se confirma
# una entidad de catálogo, se elige entre plantas YA CONOCIDAS cuál es el
# origen canónico de ESTE documento/viaje. "NO_PUEDO_DETERMINAR" es
# deliberadamente distinto de "POSPONER": un humano que ya miró la
# evidencia y no puede decidir no debe volver a recibir la misma pregunta
# mientras la evidencia no cambie (ver `crear_decision`/`_decision_id`,
# la evidencia forma parte del hash -- nueva evidencia, nueva pregunta).
ACCIONES_ORIGEN_NO_CONFIRMADO = (
    "CONFIRMAR_PLANTA", "SELECCIONAR_OTRA_PLANTA", "NO_PUEDO_DETERMINAR", "POSPONER",
)

# Bloque R6 A/B/E -- distinta de DESTINO_SIN_CONFIRMAR (que confirma/rechaza
# un valor YA OBSERVADO en el documento) y de ORIGEN_NO_CONFIRMADO (elige
# entre plantas YA CONOCIDAS): aquí, con origen ya resuelto, el documento
# no trae ninguna dirección de entrega utilizable (ausente, o geocodifica
# de forma contradictoria/demasiado genérica/ambigua) y Atlas agotó toda
# fuente automática (documento, obra, histórico, relación confirmada,
# catálogos) sin encontrar una dirección confiable. "REGISTRAR_DIRECCION"
# es la única acción que aporta un dato nuevo -- un humano escribe la
# dirección real de entrega, que se valida con el MISMO mecanismo
# determinista de geocodificación/ruta ya existente (nunca se acepta a
# ciegas). "NO_PUEDO_DETERMINAR" es terminal, igual que en
# ORIGEN_NO_CONFIRMADO: no vuelve a preguntar mientras la evidencia no
# cambie.
ACCIONES_DESTINO_NO_RESUELTO = ("REGISTRAR_DIRECCION", "NO_PUEDO_DETERMINAR", "POSPONER")

# Motivos de `motivo_ruta` que representan, específicamente, un problema de
# DESTINO (nunca de origen) con evidencia documental insuficiente o
# contradictoria -- el conjunto que hoy puede producir la ruta de un
# documento real (`resolver_destino_entrega_validado`/
# `calcular_ruta_con_planta_conocida`/`resolver_entrega_documento`).
# Deliberadamente una lista cerrada y explícita, no "cualquier
# REQUIERE_REVISION": un estado de ruta nuevo, no reconocido aquí, se trata
# como evidencia insuficiente para preguntar (mismo criterio conservador
# que `detectar_decision_origen_no_confirmado`), nunca como oportunidad
# automática de generar una pregunta.
MOTIVOS_DESTINO_NO_RESUELTO = frozenset({
    "DESTINO_SIN_DATO",
    "GEOCODIFICACION_CONTRADICE_COMUNA_DOCUMENTAL",
    # Bloque VALIDACIÓN GEOGRÁFICA OBLIGATORIA -- caso real 464784: el
    # número de casa geocodificado difiere en orden de magnitud del
    # documental (15 vs 1545) -- evidencia de match espurio, un callejón
    # sin salida automático igual que la contradicción de comuna: sólo un
    # humano puede decir cuál es la dirección real.
    "GEOCODIFICACION_NUMERO_INCOMPATIBLE",
    "GEOCODIFICACION_DEMASIADO_GENERICA",
    # Bloque COHERENCIA DESTINO -- casos reales 464653 ("PDTE. BRESCO 6903
    # LAS CONDES" geocodificado a "Avenida Las Condes 6903"): la calle
    # geocodificada no comparte ningún token con la calle documental
    # clara, ni siquiera tolerando abreviaturas/ruido OCR -- match
    # espurio, callejón sin salida automático igual que la contradicción
    # de comuna: sólo un humano puede decir cuál es la calle real.
    "GEOCODIFICACION_CALLE_DOCUMENTAL_DISTINTA",
    "MULTIPLES_UBICACIONES_DISPERSAS",
    # Bloque R9 -- caso real 472044: el punto geocodificado no tiene
    # acceso vial cercano (evidencia real de imprecisión del destino,
    # nunca una falla técnica del proveedor -- ver
    # atlas_core.rutas.openrouteservice/EstadoRuta.SIN_ACCESO_VIAL).
    "SIN_ACCESO_VIAL",
    # Bloque RESOLUCIÓN R18 -- caso real 472037 (VICUÑA MACKENNA 655):
    # un candidato geocodificado fuera de Chile (Bloque TERRITORIAL T1)
    # es exactamente el mismo tipo de problema de DESTINO que los demás
    # -- evidencia insuficiente/contradictoria, nunca una falla técnica
    # externa. Sin esta entrada, el documento quedaba bloqueado sin
    # ninguna decisión accionable en Revisión de Atlas -- mismo criterio
    # ya aplicado a la elegibilidad de B1 (Bloque R16,
    # atlas_ia.registro_problemas).
    "GEOCODIFICACION_FUERA_DE_CHILE",
    # Bloque CONVERGENCIA POST LOTE 2 -- caso real 464395: el proveedor de
    # geocodificación no encuentra NINGÚN candidato para la dirección
    # documental, incluso ya limpia (verificado en vivo contra el
    # proveedor) -- no es una falla técnica transitoria, es evidencia de
    # que el texto de destino no alcanza para ubicar el punto: el mismo
    # tipo de problema de DESTINO que los demás motivos de este conjunto,
    # nunca "cero intentos automáticos razonables por explotar".
    "GEOCODIFICACION_DIRECCION_NO_ENCONTRADA",
    # Bloque CONVERGENCIA POST LOTE 2 -- casos reales 464265/464367:
    # `derivar_estado_ruta_tras_cambio_origen` (revalidacion_documental.py)
    # deja este motivo genérico cuando el origen se resuelve DESPUÉS y la
    # ruta queda pendiente con `estado_entrega` real pero sin detalle
    # técnico reconstruible (deliberado: "nunca inventa el detalle exacto
    # del problema de destino, eso está fuera de su alcance" -- ver esa
    # función). Sin esta entrada, un destino ya rechazado por Javier
    # (464367) o pendiente de la misma clase (464265) quedaba sin ninguna
    # tarjeta accionable en Revisión de Atlas, atrapado como
    # INCOMPLETO_TECNICO para siempre -- exactamente el hueco que este
    # bloque cierra.
    "DESTINO_REVISAR",
    # Bloque CIERRE REAL DE CONVERGENCIA DE DESTINOS -- caso real 464265:
    # `revalidar_ruta_con_destino_confirmado_en_catalogo_sin_ocr` deja
    # este motivo cuando la obra documental YA tiene un destino
    # CONFIRMADO en catálogo, pero su calle NO corrobora (ni siquiera
    # normalizada) el texto de ESTA guía -- una contradicción real
    # (posible cambio de destino, incidencia documental, u OCR
    # suficientemente distinto de la dirección hermana ya confirmada,
    # p. ej. 464264 para la misma obra) que nunca debe ocultarse ni
    # reintentarse en silencio para siempre. Callejón sin salida
    # automático -- inmediato, igual que los demás motivos de este
    # conjunto: la evidencia ya es definitiva, sólo un humano puede decir
    # cuál de las dos direcciones es la correcta.
    "DESTINO_CONTRADICE_CATALOGO_CONFIRMADO",
})

# Bloque CONVERGENCIA POST LOTE 2 -- a diferencia del conjunto de arriba
# (motivos que son, con la evidencia ya persistida, un callejón sin salida
# automático), estos motivos representan un candidato AMBIGUO pero no
# necesariamente agotado: una geocodificación pudo devolver una coordenada
# de baja confianza que un reintento posterior (con evidencia distinta --
# p. ej. un fix de deduplicación de comuna ya en producción) puede resolver
# solo, sin preguntarle nada a Javier. Caso real 464588
# (`COORDENADA_NO_CONFIRMADA(5)`): el fix de deduplicación de comuna ya
# corregía este caso, pero de haberse tratado como "inmediato" habría
# generado una pregunta humana innecesaria antes de darle a Atlas la
# oportunidad de su propio reintento automático -- justo lo que el punto 3
# de este bloque (REINTENTOS Y ESCALAMIENTO) pide evitar ("evitar preguntas
# humanas mientras aún exista evidencia automática razonable por
# explotar"). Sólo produce una decisión cuando `intentos_misma_evidencia`
# (ver `detectar_decision_destino_no_resuelto`) ya alcanzó
# `UMBRAL_INTENTOS_TECNICOS_AGOTADOS` -- es decir, cuando el propio
# `escalamiento` de `reconciliacion_estado_derivado.py` ya declaró la
# evidencia agotada.
MOTIVOS_DESTINO_TECNICO_AGOTABLE = frozenset({
    # Bloque CIERRE 472477/472541 -- se mantiene AGOTABLE a propósito,
    # nunca DETERMINISTA: "repetir la MISMA consulta" no es sólo repetir
    # la llamada HTTP con el mismo texto -- cada reintento vuelve a
    # correr el pipeline COMPLETO de resolución (deduplicación de
    # comuna, base territorial INE, destinos ya confirmados, etc.), así
    # que un fix de código o un dato geográfico nuevo desplegado entre
    # reintentos SÍ puede cambiar el resultado sin que la evidencia
    # externa documental haya cambiado un ápice (`RULESET_VERSION`
    # fuerza esto también, de inmediato, ante cualquier cambio de
    # reglas -- el cooldown de abajo sólo cubre la ventana entre
    # versiones). El bug real que hacía perder los reintentos ya
    # acumulados no era la clase AGOTABLE en sí -- era que la huella de
    # "misma evidencia" (`reconciliacion_estado_derivado._huella_ruta`)
    # incluía `resultado_atlas_ia_json` (diagnóstico, no evidencia de
    # ruteo), reseteando `intentos_misma_evidencia` en cada pasada
    # aunque nada relevante hubiera cambiado -- corregido ahí, no aquí.
    "COORDENADA_NO_CONFIRMADA",
    # Bloque GEOGRAFÍA 2B -- causa raíz real (472044/PUERTA DEL SOL 83): un
    # único candidato del proveedor con confianza insuficiente podía
    # reintentarse 3 veces, no generar NUNCA una tarjeta y quedar
    # `INCOMPLETO_TECNICO` para siempre (no estaba en NINGÚN conjunto). Con
    # Geografía 2A el primer pase ya agota principal + fallback gratuito +
    # destinos confirmados antes de dejar este motivo -- si aun así queda,
    # un reintento posterior todavía puede mejorar (el fallback pudo fallar
    # transitoriamente), pero NO para siempre: tras
    # `UMBRAL_INTENTOS_TECNICOS_AGOTADOS` converge a una tarjeta accionable
    # (`REGISTRAR_DIRECCION`) -- salvo que la dirección YA fuera confirmada
    # por un humano, en cuyo caso nunca se re-pregunta (ver
    # `guias_direccion_confirmada` en `detectar_decision_destino_no_resuelto`).
    "CONFIANZA_INSUFICIENTE",
})

# Bloque GEOGRAFÍA 2B -- CLASIFICACIÓN EXPLÍCITA DE FALLOS TÉCNICOS.
# Motivos de `motivo_ruta` cuyo fallo es puramente temporal (proveedor
# externo caído, sin conexión, cuota, respuesta corrupta): repetir la
# MISMA consulta en una reconciliación futura sí puede resolverlos, así
# que se reintentan automáticamente con un cooldown corto y un máximo
# finito -- nunca un loop. `resolver_destino_entrega` antepone
# "GEOCODIFICACION_" al estado crudo del proveedor, así que se aceptan
# ambas formas.
CLASE_FALLO_TRANSITORIO = "TRANSITORIO"
CLASE_FALLO_DETERMINISTA = "DETERMINISTA"
CLASE_FALLO_AGOTABLE = "AGOTABLE"

_MOTIVOS_FALLO_TRANSITORIO = frozenset({
    "SIN_CREDENCIAL", "SIN_CONEXION", "PROVEEDOR_NO_DISPONIBLE",
    "LIMITE_CUOTA", "RESPUESTA_INVALIDA",
    "GEOCODIFICACION_SIN_CREDENCIAL", "GEOCODIFICACION_SIN_CONEXION",
    "GEOCODIFICACION_PROVEEDOR_NO_DISPONIBLE", "GEOCODIFICACION_LIMITE_CUOTA",
    "GEOCODIFICACION_RESPUESTA_INVALIDA",
})


def _motivo_ruta_base(motivo_ruta: str) -> str:
    """Código base de `motivo_ruta` (sin el detalle tras ':', '(' o '[')
    -- mismo criterio que `detectar_decision_destino_no_resuelto` ya usa
    inline y que `atlas_core.atlas_ia.registro_problemas.motivo_ruta_base`.
    Local para no crear un import cruzado nuevo."""
    texto = str(motivo_ruta or "").strip()
    posiciones = [texto.index(s) for s in (":", "(", "[") if s in texto]
    return texto[:min(posiciones)].strip() if posiciones else texto


def clasificar_fallo_tecnico(motivo_ruta: str) -> str:
    """Bloque GEOGRAFÍA 2B -- clasifica un `motivo_ruta` de fallo
    geográfico/routing en exactamente una categoría de ciclo de vida:

    - `TRANSITORIO`: proveedor externo temporalmente indisponible -- se
      reintenta con cooldown corto y máximo finito.
    - `AGOTABLE`: candidato de baja confianza que un reintento posterior
      podría mejorar, pero no indefinidamente -- máximo pequeño y luego
      converge (tarjeta accionable o `ESPERANDO_EVIDENCIA_NUEVA`).
    - `DETERMINISTA`: repetir la MISMA consulta no cambiará nada
      (contradicción de comuna, número incompatible, fuera de Chile,
      múltiples ubicaciones dispersas, dirección no encontrada tras agotar
      el fallback) -- no se reintenta sólo por paso del tiempo; sólo un
      cambio de evidencia (huella) o de reglas (`RULESET_VERSION`) lo
      reactiva. Si hay una corrección humana posible, se publica tarjeta.

    Un motivo no reconocido se trata como `DETERMINISTA` (nunca se
    reintenta a ciegas por tiempo)."""
    base = _motivo_ruta_base(motivo_ruta)
    if base in _MOTIVOS_FALLO_TRANSITORIO:
        return CLASE_FALLO_TRANSITORIO
    if base in MOTIVOS_DESTINO_TECNICO_AGOTABLE:
        return CLASE_FALLO_AGOTABLE
    return CLASE_FALLO_DETERMINISTA


def clasificar_pendiente_tecnico(motivo_ruta: str, *, obra: str = "", destino_documental: str = "") -> str:
    """Clase de ciclo de vida de un pendiente técnico. Un motivo VACÍO no es
    un fallo determinista: el ruteo nunca se intentó (casos 483138, 482771,
    482772, 483017: destino resuelto mientras faltaba la credencial ORS).
    Recibe reintentos acotados como AGOTABLE, salvo que la obra ausente
    bloquee el ruteo, que sigue esperando acción humana
    (`OBRA_AUSENTE_BLOQUEA_RUTEO`)."""
    if not str(motivo_ruta or "").strip():
        if _obra_esta_ausente(obra) and str(destino_documental or "").strip():
            return CLASE_FALLO_DETERMINISTA
        return CLASE_FALLO_AGOTABLE
    return clasificar_fallo_tecnico(motivo_ruta)


def clase_de_registro_tecnico(registro: Mapping[str, object]) -> str:
    """`clasificar_pendiente_tecnico` sobre un registro de `pendientes_tecnicos.json`."""
    datos = registro.get("datos_disponibles") or {}
    return clasificar_pendiente_tecnico(
        str(registro.get("motivo_actual", "")), obra=str(datos.get("obra", "")),
        destino_documental=str(datos.get("destino_documental", "")),
    )

# Mismo valor que `reconciliacion_estado_derivado.MAX_REINTENTOS_IGUALES_
# ARRANQUE` -- deliberadamente una constante local propia (no un import)
# para evitar un ciclo: `reconciliacion_estado_derivado.py` ya importa
# `NOMBRE_ARTEFACTO` DESDE este módulo. Si ese valor cambia allá, este debe
# actualizarse igual -- están documentados cruzados a propósito.
UMBRAL_INTENTOS_TECNICOS_AGOTADOS = 3


def _evidencia_externa_resumida(evidencias: list) -> tuple[str, tuple[str, ...]]:
    """Bloque B1 EXPOSICIÓN -- traduce evidencia `EXTERNO` (Bloque B1
    INVESTIGADOR) a un resumen compacto para la tarjeta de Revisión de
    Atlas -- nunca un dump de URLs. `referencias_fuente` ya trae
    "Título <url>" (ver `atlas_ia.herramientas.herramienta_verificacion_
    externa`); aquí sólo se cuenta y se recortan los títulos."""
    externas = [e for e in evidencias if isinstance(e, dict) and e.get("tipo_fuente") == "EXTERNO"]
    if not externas:
        return "", ()
    total_fuentes = sum(len(e.get("referencias_fuente") or []) for e in externas) or len(externas)
    plural = "s" if total_fuentes != 1 else ""
    resumen = f"Evidencia externa: {total_fuentes} fuente{plural} concordante{plural}"
    fuentes: list[str] = []
    for evidencia in externas:
        for referencia in (evidencia.get("referencias_fuente") or [])[:2]:
            titulo = str(referencia).split(" <", 1)[0].strip()
            if titulo and titulo not in fuentes:
                fuentes.append(titulo)
    return resumen, tuple(fuentes[:4])


def _propuesta_b1_confirmable(valor_propuesto: str, valor_documental: str) -> bool:
    """Bloque B1 EXPOSICIÓN -- `valor_propuesto` sólo es "confirmable con
    un clic" si tiene forma de dato real (nunca "Sí"/"No"/una palabra
    suelta que a veces devuelve el modelo cuando el problema no era
    literalmente proponer un valor) -- con un número (probable número de
    calle) o compartiendo texto real con lo documental. Conservador a
    propósito: cuando hay duda, se cae al flujo existente de "Registrar
    dirección" -- nunca se ofrece "Confirmar" sobre algo dudoso."""
    valor = str(valor_propuesto or "").strip()
    if len(valor) < 8:
        return False
    if re.search(r"\d", valor):
        return True
    tokens_doc = {t for t in re.findall(r"[A-ZÁÉÍÓÚÜÑ0-9]{4,}", str(valor_documental or "").upper())}
    tokens_val = {t for t in re.findall(r"[A-ZÁÉÍÓÚÜÑ0-9]{4,}", valor.upper())}
    return bool(tokens_doc & tokens_val)


def resumen_hallazgo_b1(fila: Mapping[str, str], *, dominio: str, campo: str) -> dict[str, object] | None:
    """Bloque B1 EXPOSICIÓN -- lee `resultado_atlas_ia_json` (YA
    persistido por `procesamiento_masivo._ejecutar_ia_operacional`,
    misma fuente de verdad, nunca una memoria paralela) y traduce el
    resultado de B1 a lenguaje operacional para una tarjeta de Revisión
    de Atlas. `None` si B1 nunca se llamó para este dominio, o si se
    llamó pero no dejó ni explicación ni evidencia externa (caso 7:
    B1 realmente se abstuvo sin nada útil que mostrar)."""
    crudo = str(fila.get("resultado_atlas_ia_json", "")).strip()
    if not crudo:
        return None
    try:
        trazas = json.loads(crudo)
    except (TypeError, ValueError):
        return None
    if not isinstance(trazas, list):
        return None
    traza = next(
        (
            t for t in trazas if isinstance(t, dict)
            and t.get("dominio") == dominio and t.get("campo") == campo and t.get("llamada_realizada")
        ),
        None,
    )
    if traza is None:
        return None
    hipotesis = traza.get("hipotesis") or {}
    explicacion = str(hipotesis.get("explicacion", "")).strip()
    contexto_final = traza.get("contexto_final") or {}
    evidencias = contexto_final.get("evidencias")
    resumen_evidencia, fuentes = _evidencia_externa_resumida(evidencias if isinstance(evidencias, list) else [])
    if not explicacion and not resumen_evidencia:
        return None
    valor_documental = str(fila.get(campo, ""))
    valor_propuesto = str(hipotesis.get("valor_propuesto", "")).strip()
    confirmable = _propuesta_b1_confirmable(valor_propuesto, valor_documental)
    estado = str(traza.get("estado", ""))
    clasificacion = str(traza.get("clasificacion", ""))
    if estado == "BLOQUEADO_POR_VALIDACION":
        motivo_no_autoaplicable = "La evidencia encontrada no cumple el formato exacto que Atlas exige para aplicarse sola -- necesita su confirmación."
    elif clasificacion == "C_ABSTENCION":
        motivo_no_autoaplicable = "Atlas investigó, pero la evidencia encontrada no alcanza para confirmar el destino por sí sola."
    elif clasificacion == "B_ASISTENCIA":
        motivo_no_autoaplicable = "La evidencia es fuerte, pero Atlas nunca aplica un destino nuevo sin confirmación humana."
    else:
        motivo_no_autoaplicable = "Atlas no puede confirmar este destino por sí solo con la evidencia disponible."
    return {
        "b1_resumen_hallazgo": explicacion,
        "b1_propuesta": valor_propuesto if confirmable else "",
        "b1_evidencia_resumida": resumen_evidencia,
        "b1_fuentes_resumidas": list(fuentes),
        "b1_motivo_no_autoaplicable": motivo_no_autoaplicable,
        "b1_pregunta_humana": (
            "¿Confirma que este es el destino correcto?" if confirmable
            else "¿Puede indicar la dirección real de entrega?"
        ),
    }


def resumen_observacion_operacional(fila: Mapping[str, str]) -> dict[str, object] | None:
    """Bloque B1 OBSERVADOR -- lee la traza OBSERVACIONAL que
    `procesamiento_masivo._ejecutar_ia_operacional` deja en
    `resultado_atlas_ia_json` para una guía que el Motor resolvió SIN
    ningún problema elegible (0 llamadas LLM) -- misma fuente de verdad
    que `resumen_hallazgo_b1`, nunca una memoria paralela. Permite que
    B1 (o cualquier código futuro) consulte "¿qué pasó con esta guía?"
    sin tener que reprocesarla ni volver a razonar nada. `None` si la
    fila no trae ninguna traza (nunca procesada, o procesada antes de
    este bloque -- comportamiento idéntico a `resumen_hallazgo_b1` en el
    mismo caso)."""
    crudo = str(fila.get("resultado_atlas_ia_json", "")).strip()
    if not crudo:
        return None
    try:
        trazas = json.loads(crudo)
    except (TypeError, ValueError):
        return None
    if not isinstance(trazas, list):
        return None
    traza = next(
        (t for t in trazas if isinstance(t, dict) and t.get("dominio") == "CICLO_GUIA"), None,
    )
    if traza is None:
        return None
    return {
        "resultado_motor": str(traza.get("resultado_motor", "")),
        "resumen": dict(traza.get("resumen") or {}),
    }


def _comuna_sugerida_para_contexto(
    *, obra_canonica: str, carpeta_catalogos: str | Path | None,
    fila: Mapping[str, str] | None = None,
) -> str:
    """Bloque REGISTRO_DIRECCION CONTEXTO (caso real 472640) -- lectura
    READ-ONLY de catálogos, sólo para adjuntar al `contexto` de la
    decisión (nunca para decidir nada por su cuenta) una comuna YA
    confiable si existe, mediante `resolver_comuna_territorial_conocida`
    (destino CONFIRMADO previo de la misma obra, o mención inequívoca en
    el nombre de obra). `carpeta_catalogos=None` (compatibilidad con
    llamadores que todavía no la entregan) -- se abstiene sin romper
    nada. Nunca lanza: un catálogo ilegible/ausente sólo significa "sin
    sugerencia todavía", igual que sin este bloque."""
    if not carpeta_catalogos:
        return ""
    from atlas_core.rutas.destino_entrega import (
        resolver_comuna_territorial_conocida, textos_documentales_destino,
    )

    carpeta = Path(carpeta_catalogos)
    try:
        return resolver_comuna_territorial_conocida(
            obra_canonica=obra_canonica,
            catalogo_obras_ruta=carpeta / "obras_destinos.json",
            catalogo_clientes_ruta=carpeta / "clientes.json",
            catalogo_destinos_ruta=carpeta / "destinos_maestros.json",
            textos_evidencia=textos_documentales_destino(fila or {}),
        )
    except (OSError, ValueError):
        return ""


def _guias_con_direccion_confirmada_por_humano(ruta_ledger: str | Path) -> frozenset[str]:
    """Bloque GEOGRAFÍA 2B -- guías cuya dirección de entrega YA fue
    registrada/corregida por un humano (decisión `DESTINO_NO_RESUELTO` +
    acción `REGISTRAR_DIRECCION` aplicada en el ledger). Para esas la
    IDENTIDAD del destino está resuelta: nunca se vuelve a preguntar; si
    el geocodificador aún no la ubica, el caso queda técnico
    `ESPERANDO_EVIDENCIA_NUEVA`, nunca una tarjeta repetida (spec 2/7)."""
    try:
        contenido = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return frozenset()
    guias: set[str] = set()
    for aplicacion in contenido.get("aplicaciones", []) or []:
        if (
            aplicacion.get("tipo") == "DESTINO_NO_RESUELTO"
            and aplicacion.get("accion") == "REGISTRAR_DIRECCION"
        ):
            guia = str((aplicacion.get("documento") or {}).get("numero_guia", "")).strip()
            if guia:
                guias.add(guia)
    return frozenset(guias)


def _guias_destino_terminado_por_humano(ruta_ledger: str | Path) -> frozenset[str]:
    """Bloque GEOGRAFÍA 2B -- guías cuya decisión `DESTINO_NO_RESUELTO` un
    humano cerró de forma TERMINAL (`NO_PUEDO_DETERMINAR` / `NO_CONFIRMAR`):
    no hay más acción humana ni automática -- el pendiente técnico queda
    `AGOTADO`, nunca se vuelve a preguntar ni a reintentar en silencio."""
    try:
        contenido = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return frozenset()
    guias: set[str] = set()
    for aplicacion in contenido.get("aplicaciones", []) or []:
        if aplicacion.get("tipo") == "DESTINO_NO_RESUELTO" and aplicacion.get("accion") in {
            "NO_PUEDO_DETERMINAR", "NO_CONFIRMAR",
        }:
            guia = str((aplicacion.get("documento") or {}).get("numero_guia", "")).strip()
            if guia:
                guias.add(guia)
    return frozenset(guias)


def _clientes_confirmados_por_humano_por_guia(ruta_ledger: str | Path) -> dict[str, set[str]]:
    """Bloque REVISIONES ESTANCADAS -- ``{numero_guia: {cliente_id, ...}}``
    de las guías donde un humano ya FIJÓ la identidad del cliente en el
    ledger: ``CLIENTE_CANDIDATO``/``CONFIRMAR`` o ``CLIENTE_AUSENTE``/
    ``REGISTRAR_CLIENTE_MANUAL``. Caso real 472037: el humano confirmó el
    cliente con ``valor_documental="COMERCIAL A Y B LTDA"``; una
    reextracción posterior leyó ``"CONERCIAL A Y B LTDA"`` (una letra) y
    ``detectar_decisiones_documento`` regeneró un ``CLIENTE_CANDIDATO`` con
    otro ``decision_id`` -- el ledger (que sólo empata por ``decision_id``
    exacto) no lo suprimía. La identidad resuelta es la MISMA: no hay
    pregunta nueva que hacerle a un humano."""
    try:
        contenido = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    por_guia: dict[str, set[str]] = {}
    aceptables = {
        ("CLIENTE_CANDIDATO", "CONFIRMAR"),
        ("CLIENTE_AUSENTE", "REGISTRAR_CLIENTE_MANUAL"),
        ("CLIENTE_DESCONOCIDO", "REGISTRAR"),
    }
    for aplicacion in contenido.get("aplicaciones", []) or []:
        if (str(aplicacion.get("tipo", "")), str(aplicacion.get("accion", ""))) not in aceptables:
            continue
        guia = str((aplicacion.get("documento") or {}).get("numero_guia", "")).strip()
        cliente_id = str(aplicacion.get("cliente_id", "")).strip()
        if guia and cliente_id:
            por_guia.setdefault(guia, set()).add(cliente_id)
    return por_guia


def _obras_con_relacion_confirmada_por_humano_por_guia(catalogo_obras) -> dict[str, set[str]]:
    """Bloque REVISIONES ESTANCADAS -- ``{numero_guia: {obra_id, ...}}`` de
    las relaciones obra<->destino que YA están ``CONFIRMADA`` a nivel
    ``CONFIRMACION_HUMANA`` y cuya evidencia cita esa guía concreta. Casos
    reales 472008 / 472227: el humano (o una corroboración de evidencia
    externa registrada al nivel ``CONFIRMACION_HUMANA``) ya confirmó la
    relación PARA ESA GUÍA, pero una reextracción posterior dejó el
    ``destino_documental`` de la tarjeta ``DESTINO_SIN_CONFIRMAR`` como un
    texto OCR distinto ("Jefe de Adquisiciones ...", "INTERIOR NUEVA
    0114B" vs "O1148"), así que la supresión por coincidencia LITERAL de
    calle ya existente no la reconocía. La pregunta está respondida."""
    por_guia: dict[str, set[str]] = {}
    if catalogo_obras is None:
        return por_guia
    try:
        relaciones = catalogo_obras.listar_relaciones()
    except (OSError, ValueError, AttributeError):
        return por_guia
    for relacion in relaciones:
        if str(getattr(relacion, "estado", "")) != "CONFIRMADA":
            continue
        evidencias = list(getattr(relacion, "evidencias", ()) or ())
        nivel_humano = str(getattr(relacion, "fuente_confirmacion", "")) == "CONFIRMACION_HUMANA" or any(
            str(getattr(e, "tipo", "")) == "CONFIRMACION_HUMANA" for e in evidencias
        )
        if not nivel_humano:
            continue
        obra_id = str(getattr(relacion, "obra_id", "")).strip()
        if not obra_id:
            continue
        for evidencia in evidencias:
            campos = getattr(evidencia, "campos_observados", {}) or {}
            guia = str(campos.get("numero_guia", "")).strip()
            if not guia:
                fuente = str(getattr(evidencia, "identificador_fuente", "")).strip()
                fuente = fuente.split(":", 1)[1] if fuente.startswith("guia:") else fuente
                guia = fuente if fuente.isdigit() else ""
            if guia:
                por_guia.setdefault(guia, set()).add(obra_id)
    return por_guia


def _obras_con_relacion_confirmada_por_humano(catalogo_obras) -> set[str]:
    """``{obra_id, ...}`` de las relaciones obra<->destino que YA están
    ``CONFIRMADA`` a nivel ``CONFIRMACION_HUMANA`` -- mismo filtro EXACTO
    que ``_obras_con_relacion_confirmada_por_humano_por_guia``, pero sin
    indexar por la guía que citó la confirmación (caso real 473149:
    "EMPRESA CONSTRUCTORA MENA Y" -> "CAM. EL NOVICIADO LAMPA LAMPA" ya
    fue confirmada por Javier para la guía 464746; la guía 473149, con el
    mismo `obra_destino` y el mismo `despachar_a_crudo` LITERAL, es una
    guía DISTINTA que nunca citó esa confirmación -- pero la relación
    obra<->destino es una identidad GLOBAL, no un hecho ligado a una
    guía particular, así que el aprendizaje debe poder reutilizarse.
    Usada únicamente por `guias_destino_conocido_ruta_pendiente`, que ya
    exige además coincidencia LITERAL del texto documental contra un
    destino confirmado de esa misma obra -- la variante `_por_guia` de
    arriba se conserva intacta para su otro uso (reconocer que ESTA
    MISMA guía ya fue respondida pese a que su propio texto OCR haya
    derivado, ver docstring de esa función)."""
    obras_confirmadas: set[str] = set()
    if catalogo_obras is None:
        return obras_confirmadas
    try:
        relaciones = catalogo_obras.listar_relaciones()
    except (OSError, ValueError, AttributeError):
        return obras_confirmadas
    for relacion in relaciones:
        if str(getattr(relacion, "estado", "")) != "CONFIRMADA":
            continue
        evidencias = list(getattr(relacion, "evidencias", ()) or ())
        nivel_humano = str(getattr(relacion, "fuente_confirmacion", "")) == "CONFIRMACION_HUMANA" or any(
            str(getattr(e, "tipo", "")) == "CONFIRMACION_HUMANA" for e in evidencias
        )
        if not nivel_humano:
            continue
        obra_id = str(getattr(relacion, "obra_id", "")).strip()
        if obra_id:
            obras_confirmadas.add(obra_id)
    return obras_confirmadas


# Bloque SEPARAR CONOCIMIENTO DE DESTINO DE RESOLUCIÓN TÉCNICA DE RUTA --
# caso real 464746 (CAM. EL NOVICIADO LAMPA LAMPA): `GEOCODIFICACION_
# DEMASIADO_GENERICA` es un problema puro de PRECISIÓN de ruteo (la
# dirección documental nunca trajo número de calle -- un camino rural sin
# numeración -- nunca algo que un humano pueda "corregir"), a diferencia
# de los demás motivos de `MOTIVOS_DESTINO_NO_RESUELTO`, que sí pueden
# esconder una identidad todavía en duda. Deliberadamente restringido a
# ESTE único motivo -- nunca se extiende a `GEOCODIFICACION_NUMERO_
# INCOMPATIBLE`/`DESTINO_CONTRADICE_CATALOGO_CONFIRMADO`/etc., donde la
# MISMA clase de confirmación previa (`DESTINO_SIN_CONFIRMAR`/`CONFIRMAR`)
# puede seguir siendo justo la evidencia que expone una contradicción
# real (caso 464170: mismo tipo de confirmación previa, motivo distinto
# -- sigue siendo HUMANO_LEGITIMO, esta función nunca lo toca).
_MOTIVO_DESTINO_DEMASIADO_GENERICO = "GEOCODIFICACION_DEMASIADO_GENERICA"


def guias_destino_conocido_ruta_pendiente(
    *, carpeta_catalogos: str | Path, ruta_dataset: str | Path,
) -> frozenset[str]:
    """Guías cuyo `motivo_ruta` vigente es `GEOCODIFICACION_DEMASIADO_
    GENERICA` y cuya obra (`obra_destino` de la fila) YA tiene, para
    CUALQUIER guía (caso real 473149: la confirmación humana original fue
    para la guía 464746; esta función reconoce que también aplica a
    guías posteriores con la misma obra), una relación obra<->destino
    CONFIRMADA a nivel CONFIRMACION_HUMANA (`_obras_con_relacion_
    confirmada_por_humano`) cuyo destino confirmado coincide LITERALMENTE
    (normalizado, nunca fuzzy) con el propio `despachar_a_crudo` de la
    fila -- la identidad de destino ya está respondida, sólo falta la
    PRECISIÓN de ruteo (nunca inventada aquí). La relación obra<->destino
    es una identidad GLOBAL (no atada a la guía que la originó); distinto
    de `DESTINO_SIN_CONFIRMAR` más abajo, que sí necesita saber qué guía
    CITÓ la confirmación (reconocer que ESA MISMA guía ya fue respondida
    pese a que su propio texto OCR haya derivado).

    Usada para dos efectos, deliberadamente el MISMO conjunto de guías en
    ambos: (1) `regenerar_decisiones_persistidas` deja de republicar una
    tarjeta `DESTINO_NO_RESUELTO` ya respondida; (2) el ciclo de vida del
    pendiente técnico de ruta (`reconciliacion_estado_derivado`) refleja
    `ESPERANDO_EVIDENCIA_NUEVA` en vez de `ESPERANDO_ACCION_HUMANA` --
    nunca debe quedar un pendiente técnico anunciando una acción humana
    para la que ninguna tarjeta existe.

    Ausente/corrupto cualquier archivo -> conjunto vacío, igual que el
    resto de los lectores `sin_ocr`."""
    import csv as _csv

    try:
        filas_por_guia: dict[str, dict[str, str]] = {}
        with Path(ruta_dataset).open("r", newline="", encoding="utf-8-sig") as _archivo:
            for _fila in _csv.DictReader(_archivo, delimiter=";"):
                guia = str(_fila.get("numero_guia", "")).strip()
                if guia:
                    filas_por_guia[guia] = dict(_fila)
    except (OSError, UnicodeDecodeError):
        return frozenset()

    from atlas_core.atlas_ia.registro_problemas import motivo_ruta_base

    candidatas = {
        guia for guia, fila in filas_por_guia.items()
        if motivo_ruta_base(str(fila.get("motivo_ruta", ""))) == _MOTIVO_DESTINO_DEMASIADO_GENERICO
    }
    if not candidatas:
        return frozenset()

    carpeta = Path(carpeta_catalogos)
    try:
        catalogo_obras = CatalogoObrasDestinos(
            ruta=carpeta / "obras_destinos.json", ruta_clientes=carpeta / "clientes.json",
            ruta_destinos=carpeta / "destinos_maestros.json",
        )
        obras = catalogo_obras.listar_obras()
    except (OSError, ValueError):
        return frozenset()
    # Bloque REVISIONES ESTANCADAS (caso real 473149) -- a diferencia de
    # `DESTINO_SIN_CONFIRMAR` más abajo (que sí necesita saber qué guía
    # CITÓ la confirmación, para reconocer que ESA MISMA guía ya fue
    # respondida pese a que su propio texto OCR haya derivado), acá la
    # pregunta es otra: ¿esta obra ya tiene una relación CONFIRMADA cuyo
    # destino coincide LITERALMENTE con lo que ESTA guía trae? Esa
    # relación es una identidad GLOBAL de la obra, no un hecho atado a la
    # guía que la originó -- por eso se usa la variante sin indexar por
    # guía (`_obras_con_relacion_confirmada_por_humano`), y no la que
    # exige que la guía candidata sea, además, la que citó la evidencia.
    obras_confirmadas_humano = _obras_con_relacion_confirmada_por_humano(catalogo_obras)
    if not obras_confirmadas_humano:
        return frozenset()

    resultado: set[str] = set()
    for guia in candidatas:
        fila = filas_por_guia[guia]
        despachar_a = str(fila.get("despachar_a_crudo", "")).strip()
        obra_nombre = str(fila.get("obra_destino", "")).strip()
        if not despachar_a or not obra_nombre:
            continue
        obra = next(
            (o for o in obras if normalizar_nombre_obra(o.nombre_canonico) == normalizar_nombre_obra(obra_nombre)),
            None,
        )
        if obra is None or obra.obra_id not in obras_confirmadas_humano:
            continue
        try:
            destinos = catalogo_obras.listar_destinos_confirmados_para_obra(nombre_obra=obra.nombre_canonico)
        except (OSError, ValueError):
            destinos = []
        texto_documental = normalizar_nombre_destino(despachar_a)
        if any(normalizar_nombre_destino(d.direccion) == texto_documental for d in destinos):
            resultado.add(guia)
    return frozenset(resultado)


CAUSA_ESPERA_DESTINO_CONFIRMADO = "DIRECCION_CONFIRMADA_POR_HUMANO__GEOCODER_NO_RESUELVE"


def guias_destino_confirmado_sin_ubicacion_ruteable(
    *, carpeta_catalogos: str | Path, ruta_dataset: str | Path,
) -> frozenset[str]:
    """Política ESPERA TÉCNICA (casos reales 472541/472647): guías cuyo
    destino ya tiene IDENTIDAD confirmada a nivel humano y a las que sólo
    les falta una ubicación ruteable. Todas estas condiciones a la vez:

    - `motivo_ruta` vigente es un motivo AGOTABLE de destino (candidato
      ambiguo/no confirmado, nunca un callejón documental) y la ruta no
      está calculada;
    - la obra de la fila tiene una relación obra<->destino CONFIRMADA a
      nivel `CONFIRMACION_HUMANA` (mismo filtro que `guias_destino_
      conocido_ruta_pendiente`);
    - exactamente UN destino confirmado de esa obra coincide con el
      `despachar_a_crudo` de la fila (sin ambigüedad sobre QUÉ destino es);
    - ese destino no tiene coordenadas (si las tuviera, el reintento
      interno ya calcula la ruta).

    No mira intentos: quien la usa decide cuándo aplica (el ciclo de vida
    sólo tras agotar los intentos AGOTABLES; la regeneración sólo sobre la
    tarjeta que se publica tras agotarlos). Para estas guías no se vuelve
    a pedir la dirección: el pendiente técnico queda ESPERANDO_EVIDENCIA_
    NUEVA con `CAUSA_ESPERA_DESTINO_CONFIRMADO` y se reactiva por cambio de
    huella (catálogo/coordenadas, evidencia de la guía, reglas). Nunca
    escribe nada ni registra respuestas humanas."""
    import csv as _csv

    from atlas_core.atlas_ia.registro_problemas import motivo_ruta_base

    try:
        with Path(ruta_dataset).open("r", newline="", encoding="utf-8-sig") as _archivo:
            filas = [dict(f) for f in _csv.DictReader(_archivo, delimiter=";")]
    except (OSError, UnicodeDecodeError):
        return frozenset()
    candidatas = [
        f for f in filas
        if str(f.get("numero_guia", "")).strip()
        and motivo_ruta_base(str(f.get("motivo_ruta", ""))) in MOTIVOS_DESTINO_TECNICO_AGOTABLE
        and str(f.get("estado_ruta", "")).strip() != "RUTA_CALCULADA"
        and str(f.get("despachar_a_crudo", "")).strip()
        and str(f.get("obra_destino", "")).strip()
    ]
    if not candidatas:
        return frozenset()
    carpeta = Path(carpeta_catalogos)
    try:
        catalogo_obras = CatalogoObrasDestinos(
            ruta=carpeta / "obras_destinos.json", ruta_clientes=carpeta / "clientes.json",
            ruta_destinos=carpeta / "destinos_maestros.json",
        )
        obras = catalogo_obras.listar_obras()
    except (OSError, ValueError):
        return frozenset()
    obras_humanas = _obras_con_relacion_confirmada_por_humano(catalogo_obras)
    if not obras_humanas:
        return frozenset()
    resultado: set[str] = set()
    for fila in candidatas:
        clave = normalizar_nombre_obra(str(fila["obra_destino"]))
        if not any(o.obra_id in obras_humanas and clave in catalogo_obras._claves_obra(o) for o in obras):
            continue
        try:
            destinos = catalogo_obras.listar_destinos_confirmados_para_obra(nombre_obra=str(fila["obra_destino"]))
        except (OSError, ValueError):
            continue
        texto = normalizar_nombre_destino(str(fila["despachar_a_crudo"]))
        coincidentes = [
            d for d in destinos
            if (calle := normalizar_nombre_destino(calle_de_direccion_catalogo(d.direccion)))
            and direccion_confirmada_coincide(calle, texto)
        ]
        if len({d.destino_id for d in coincidentes}) != 1:
            continue
        if all(d.latitud is None or d.longitud is None for d in coincidentes):
            resultado.add(str(fila["numero_guia"]).strip())
    return frozenset(resultado)


def detectar_decision_destino_no_resuelto(
    *, archivo: str, fila: Mapping[str, str], carpeta_catalogos: str | Path | None = None,
    intentos_misma_evidencia: int = 0, forzar: bool = False,
    guias_direccion_confirmada: frozenset[str] = frozenset(),
) -> dict[str, object] | None:
    """Bloque R6 A/B/E: genera una pregunta `DESTINO_NO_RESUELTO` para UN
    documento YA PROCESADO cuyo origen ya está resuelto (`planta_origen_id`
    presente -- preguntar por destino antes de tener origen no aporta nada)
    pero cuya ruta quedó bloqueada por un problema de DESTINO reconocido
    (ver `MOTIVOS_DESTINO_NO_RESUELTO`). Opera exclusivamente sobre columnas
    YA PERSISTIDAS (`fila`) -- nunca OCR, nunca red.

    Se abstiene (`None`) cuando:
    - ya hay ruta calculada (`estado_ruta == RUTA_CALCULADA`) -- nada que
      preguntar;
    - no hay planta de origen todavía -- ese es un problema de ORIGEN,
      cubierto aparte por `detectar_decision_origen_no_confirmado`;
    - el motivo de ruta no es uno de los reconocidos como "problema de
      destino" (p. ej. `ORIGEN_NO_DETERMINADO`, o cualquier motivo técnico
      transitorio como proveedor caído/sin credencial -- eso no es una
      pregunta para un humano, es un problema de infraestructura);
    - el motivo SÍ es reconocido pero pertenece a
      `MOTIVOS_DESTINO_TECNICO_AGOTABLE` (candidato ambiguo, no un
      callejón sin salida) y `intentos_misma_evidencia` todavía no alcanza
      `UMBRAL_INTENTOS_TECNICOS_AGOTADOS` -- Atlas aún tiene un reintento
      automático razonable por explotar (caso real 464588) y preguntarle a
      Javier antes de agotarlo sería exactamente la pregunta humana
      prematura que el punto 3 de "convergencia post lote 2" pide evitar.

    Bloque BLOQUEO PREVIO AL RUTEO (Codex 472623/472624): cuando
    `motivo_ruta`/`estado_ruta` están AMBOS vacíos (el ruteo nunca se
    intentó, típicamente porque la obra nunca se extrajo del documento),
    esto NO se trata automáticamente como "sin acción humana útil" -- si
    la obra está ausente (`_obra_esta_ausente`) y ya hay una dirección
    documental (`despachar_a_crudo`) que preguntar junto, se genera la
    misma tarjeta que si hubiera un motivo de ruta reconocido (motivo
    sintético `OBRA_AUSENTE_BLOQUEA_RUTEO`). Nunca reabre algo que el
    ledger/catálogo ya resolvió -- eso lo sigue cubriendo
    `guias_direccion_confirmada` arriba, antes de llegar aquí.

    `intentos_misma_evidencia` (Bloque CONVERGENCIA POST LOTE 2, opcional y
    aditivo -- por defecto 0, compatible con todos los llamadores
    existentes que no lo conocían) es la misma cuenta que ya mantiene
    `reconciliacion_estado_derivado._registro_pendiente` en
    `pendientes_tecnicos.json`: cuántas veces se reintentó la MISMA
    evidencia sin que cambiara el resultado. No decide nada por sí sola
    para los motivos de `MOTIVOS_DESTINO_NO_RESUELTO` (esos siempre fueron,
    y siguen siendo, callejones sin salida inmediatos) -- sólo gobierna los
    de `MOTIVOS_DESTINO_TECNICO_AGOTABLE`.

    `forzar` (Bloque CORRECCIÓN HUMANA DE DESTINO, opcional -- por defecto
    False, compatible con todo llamador automático existente): un humano
    (Javier, desde la sección Logística del viaje en Desktop, "Corregir
    destino") puede descubrir un destino operacional erróneo aunque Atlas
    nunca haya detectado ningún problema técnico -- ni `estado_ruta`
    bloqueado, ni un `motivo_ruta` reconocido (el caso típico: la ruta ya
    quedó `RUTA_CALCULADA` con una dirección que, en la práctica, resultó
    incorrecta). `forzar=True` omite las dos abstenciones basadas en
    evidencia automática (estado de ruta, motivo reconocido) -- la única
    que se conserva es la de origen sin resolver, porque preguntar por un
    destino antes de tener planta de origen sigue sin aportar nada, con o
    sin evidencia técnica de por medio. El resto del contrato (misma
    forma de decisión, mismas acciones permitidas, misma aplicación vía
    `aplicar_decision_obra`/REGISTRAR_DIRECCION) es idéntico -- nunca un
    camino de aplicación nuevo, sólo un origen distinto para la pregunta."""
    if not str(fila.get("planta_origen_id", "")).strip():
        return None
    # Bloque GEOGRAFÍA 2B -- si un humano YA registró/corrigió la dirección
    # de esta guía, la identidad del destino está resuelta: no se vuelve a
    # preguntar lo mismo aunque el geocodificador siga sin ubicarla (spec
    # 2/7). `forzar=True` (un humano re-corrigiendo desde "Corregir
    # destino") sigue pasando -- es una acción humana nueva y deliberada.
    if not forzar and str(fila.get("numero_guia", "")).strip() in guias_direccion_confirmada:
        return None
    motivo_ruta = str(fila.get("motivo_ruta", "")).strip()
    motivo_base = motivo_ruta.split(":", 1)[0].split("(", 1)[0].strip()
    estado_ruta = str(fila.get("estado_ruta", "")).strip()
    # Bloque CORRECCIÓN HUMANA DE DESTINO -- caso real detectado en vivo
    # (464367, demostración visual de "Corregir destino"): si la fila YA
    # tiene un motivo técnico real y reconocido, forzar la pregunta debe
    # producir el MISMO `decision_id` que la detección automática --
    # nunca una tarjeta duplicada para el mismo problema. `es_correccion_
    # manual` (y el marcador `origen_pregunta` de la evidencia, más abajo)
    # se reserva EXCLUSIVAMENTE para cuando no hay ningún motivo técnico
    # que citar (el caso genuino de "Atlas nunca detectó nada, Javier lo
    # reportó solo").
    es_correccion_manual = forzar and not motivo_base
    if forzar:
        # Bloque CORRECCIÓN HUMANA DE DESTINO -- sin motivo técnico real
        # que citar (p. ej. ruta ya calculada), se documenta el origen
        # humano de la pregunta en vez de dejar `motivos` vacío.
        motivo_base = motivo_base or "CORRECCION_MANUAL_LOGISTICA"
    else:
        # Bloque R9 -- los 4 motivos originales (rechazo de destino/
        # geocodificación) siempre normalizan `estado_ruta` a
        # "REQUIERE_REVISION" (ver `resolver_destino_entrega`/`_validado`).
        # Un rechazo a nivel de ROUTING (p. ej. `SIN_ACCESO_VIAL`, caso real
        # 472044) en cambio deja `estado_ruta` igual a su propio motivo crudo
        # -- se acepta también esa forma, nunca una lista fija de estados
        # nueva por cada motivo.
        if estado_ruta not in ("REQUIERE_REVISION", motivo_base):
            return None
        if motivo_base in MOTIVOS_DESTINO_NO_RESUELTO:
            pass
        elif motivo_base in MOTIVOS_DESTINO_TECNICO_AGOTABLE:
            if int(intentos_misma_evidencia) < UMBRAL_INTENTOS_TECNICOS_AGOTADOS:
                return None
        elif (not motivo_base and _sin_destino_documental(fila)
              and _ingresada_desde_tarjetas_campo_ausente(fila)):
            # Caso real 483526: ningún texto de destino que rutear ni que
            # preguntar junto a la obra -- sólo un humano puede leerlo en la
            # foto.
            motivo_base = MOTIVO_DESTINO_DOCUMENTAL_AUSENTE
        elif not motivo_base and not estado_ruta:
            # Bloque BLOQUEO PREVIO AL RUTEO (Codex 472623/472624) -- un
            # `motivo_ruta`/`estado_ruta` vacíos NO significan "nada que
            # preguntar": el ruteo puede no haberse intentado NUNCA porque
            # algo lo bloqueó ANTES de llegar a geocodificar -- el caso
            # real es la obra nunca extraída del documento
            # (`_obra_esta_ausente`), exactamente la misma condición que
            # ya sabe preguntar `OBRA_AUSENTE` más abajo, pero hasta ahora
            # sólo se evaluaba cuando SÍ existía un motivo de ruta
            # reconocido que citar. Sólo se activa con una acción humana
            # útil real y NUEVA -- obra ausente Y una dirección documental
            # ya extraída para preguntar junto en la misma tarjeta --
            # nunca para volver a pedir algo que el ledger/catálogo ya
            # resolvió (esa abstención (`guias_direccion_confirmada`) ya
            # corrió arriba, antes de este bloque).
            if not (
                _obra_esta_ausente(str(fila.get("obra_destino", "")))
                and str(fila.get("despachar_a_crudo", "")).strip()
            ):
                return None
            # Bloque CIERRE B1 EVIDENCIA DESTINO (Codex 472623/472624) --
            # si B1 YA aceptó el valor de `despachar_a_crudo` con
            # evidencia real (mismo criterio exacto que usa
            # `revalidar_destino_rechazado_por_evidencia_b1_sin_ocr` para
            # abstenerse de invalidar la ruta -- nunca uno nuevo),
            # preguntar por la obra no aporta nada: el ruteo puede
            # avanzar solo, sin esa pregunta, en la próxima
            # reconciliación natural. Sin este chequeo, una tarjeta ya
            # retirada por `regenerar_decisiones_persistidas` (mismo
            # criterio) se regeneraría de inmediato en la MISMA pasada,
            # con el mismo `decision_id` -- bloqueo circular real.
            from atlas_core.revalidacion_documental import _destino_aceptado_por_b1

            if _destino_aceptado_por_b1(fila):
                return None
            motivo_base = "OBRA_AUSENTE_BLOQUEA_RUTEO"
        else:
            return None
    documento = fila.get("numero_guia", ""), fila.get("numero_transporte", "")
    evidencias = [{
        "tipo": "RUTA_BLOQUEADA", "motivo_ruta": motivo_ruta,
        "despachar_a_crudo": str(fila.get("despachar_a_crudo", "")),
        "planta_origen_nombre": str(fila.get("planta_origen_nombre", "")),
    }]
    if motivo_base in MOTIVOS_DESTINO_TECNICO_AGOTABLE:
        # Bloque REINTENTOS Y ESCALAMIENTO -- conserva el diagnóstico
        # técnico (cuántos intentos automáticos con la misma evidencia se
        # agotaron) en la propia tarjeta, nunca lo descarta al convertirla
        # en acción humana.
        evidencias[0]["intentos_misma_evidencia"] = int(intentos_misma_evidencia)
    if es_correccion_manual:
        # Bloque CORRECCIÓN HUMANA DE DESTINO -- deja explícito, en la
        # propia evidencia de la tarjeta, que esta pregunta nació de una
        # corrección manual (Logística) y no de un problema técnico
        # detectado por Atlas -- nunca se disfraza de hallazgo automático.
        # Sólo se agrega cuando NO había motivo técnico real (ver
        # `es_correccion_manual` más arriba): si ya existía uno, esta
        # tarjeta debe ser IDÉNTICA (mismo `decision_id`) a la que el
        # detector automático ya publicó o publicaría -- nunca una
        # segunda pregunta para el mismo problema.
        evidencias[0]["origen_pregunta"] = "CORRECCION_MANUAL_LOGISTICA"
    obra_canonica = str(fila.get("obra_destino", ""))
    contexto = {
        "obra_canonica": obra_canonica,
        "cliente_canonico": str(fila.get("cliente", "")),
        "planta_origen_id": str(fila.get("planta_origen_id", "")),
    }
    # Bloque OBRA AUSENTE (Codex 472477) -- cuando el propio campo de obra
    # nunca se extrajo (placeholder, nunca un texto real desconocido),
    # Desktop debe pedir el nombre de la obra en la MISMA tarjeta -- una
    # sola interacción humana cierra ambos aprendizajes (ver
    # `aplicar_decision_obra`/REGISTRAR_DIRECCION, `nombre_obra_manual`).
    # Ausente del contexto (comportamiento previo intacto) cuando la obra
    # sí trae un texto documental, por raro que sea.
    if _obra_esta_ausente(obra_canonica):
        contexto["obra_ausente"] = True
    # Bloque B1 EXPOSICIÓN -- si B1 (Bloque B1 INVESTIGADOR) ya investigó
    # este mismo problema y dejó una explicación/evidencia útil en
    # `resultado_atlas_ia_json` (misma fuente de verdad, nunca una
    # memoria paralela), se traduce y se adjunta al contexto -- Desktop
    # la usa para mostrar qué encontró Atlas en vez de un mensaje
    # genérico. Sin resultado B1 útil, `contexto` queda exactamente
    # como antes (caso 7: sin hipótesis, flujo sin cambios).
    hallazgo = resumen_hallazgo_b1(fila, dominio="DESTINO", campo="despachar_a_crudo")
    if hallazgo:
        contexto.update(hallazgo)
    # Bloque REGISTRO_DIRECCION CONTEXTO -- caso real 472640: si Atlas ya
    # conoce una comuna confiable para esta obra (destino CONFIRMADO
    # previo, o mención inequívoca en el nombre de obra), se adjunta aquí
    # para que Desktop la prellene/oculte el campo "Comuna/localidad" en
    # vez de pedírsela al humano de nuevo -- nunca se adjunta si no hay
    # nada confiable (`comuna_sugerida` ausente del contexto).
    comuna_sugerida = _comuna_sugerida_para_contexto(
        obra_canonica=obra_canonica, carpeta_catalogos=carpeta_catalogos, fila=fila,
    )
    if comuna_sugerida:
        contexto["comuna_sugerida"] = comuna_sugerida
    return crear_decision(
        tipo="DESTINO_NO_RESUELTO", entidad="DESTINO", archivo=str(archivo),
        numero_guia=str(documento[0]), numero_transporte=str(documento[1]),
        campo="despachar_a_crudo", valor_documental=str(fila.get("despachar_a_crudo", "")),
        valor_normalizado="", identidad_resuelta=None,
        candidatos=(), motivos=[motivo_base],
        evidencias=evidencias, acciones_permitidas=ACCIONES_DESTINO_NO_RESUELTO,
        contexto=contexto,
    )

# Bloque R2 -- COHERENCIA ENTRE PROBLEMAS, ESTADO Y REVISIÓN ACCIONABLE:
# `DESTINO_CONTAMINADO_POR_OTRA_SECCION`/`DESTINO_FRAGMENTO_TRUNCADO` viven
# en `motivos_revision_documento` (fuente MOTIVO_DOCUMENTAL en
# `registro_problemas.REGISTRO_PROBLEMAS_IA`, `aplicable_automaticamente=
# False` -- Atlas IA/B1 puede investigar pero NUNCA auto-aplica un
# destino) -- a diferencia de `detectar_decision_destino_no_resuelto`
# (arriba), que sólo mira si la RUTA quedó bloqueada (`estado_ruta`/
# `motivo_ruta`). Caso real 464491/464264: el routing puede calcular una
# ruta igual (`estado_ruta=RUTA_CALCULADA`) usando el texto documental TAL
# CUAL, sin saber que ese mismo texto ya viene marcado contaminado --
# antes de este bloque, ese caso no generaba NINGUNA decisión (ni por acá
# ni por el detector de ruta, que se abstiene cuando la ruta "ya
# funcionó"). Esta función es la única que mira el motivo DOCUMENTAL de
# contaminación directamente, sin importar si el routing "funcionó" con
# el valor contaminado -- un destino contaminado sigue siendo una
# pregunta real aunque el cálculo de ruta no se haya dado cuenta.
MOTIVOS_DESTINO_CONTAMINADO_DOCUMENTAL = frozenset({
    "DESTINO_CONTAMINADO_POR_OTRA_SECCION", "DESTINO_FRAGMENTO_TRUNCADO",
})


def detectar_decision_destino_contaminado_documental(
    *, archivo: str, fila: Mapping[str, str], carpeta_catalogos: str | Path | None = None,
) -> dict[str, object] | None:
    """Genera `DESTINO_NO_RESUELTO` para un documento cuyo destino
    documental sigue marcado contaminado/truncado en
    `motivos_revision_documento`, sin importar el estado del routing --
    complementa (nunca reemplaza) a `detectar_decision_destino_no_resuelto`."""
    motivos = {m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()}
    motivo_presente = motivos & MOTIVOS_DESTINO_CONTAMINADO_DOCUMENTAL
    if not motivo_presente:
        return None
    documento = fila.get("numero_guia", ""), fila.get("numero_transporte", "")
    evidencias = [{
        "tipo": "DESTINO_DOCUMENTAL_CONTAMINADO", "motivos": sorted(motivo_presente),
        "despachar_a_crudo": str(fila.get("despachar_a_crudo", "")),
        "estado_ruta": str(fila.get("estado_ruta", "")),
    }]
    obra_canonica = str(fila.get("obra_destino", ""))
    contexto: dict[str, object] = {
        "obra_canonica": obra_canonica,
        "cliente_canonico": str(fila.get("cliente", "")),
        "planta_origen_id": str(fila.get("planta_origen_id", "")),
    }
    # Bloque OBRA AUSENTE (Codex 472477) -- ver
    # `detectar_decision_destino_no_resuelto`, mismo mecanismo: este
    # detector es precisamente el que publica la tarjeta de 472477 (motivo
    # documental, no de ruta), así que necesita la misma señal.
    if _obra_esta_ausente(obra_canonica):
        contexto["obra_ausente"] = True
    hallazgo = resumen_hallazgo_b1(fila, dominio="DESTINO", campo="despachar_a_crudo")
    if hallazgo:
        contexto.update(hallazgo)
    # Bloque REGISTRO_DIRECCION CONTEXTO -- ver
    # `detectar_decision_destino_no_resuelto`, mismo mecanismo.
    comuna_sugerida = _comuna_sugerida_para_contexto(
        obra_canonica=obra_canonica, carpeta_catalogos=carpeta_catalogos, fila=fila,
    )
    if comuna_sugerida:
        contexto["comuna_sugerida"] = comuna_sugerida
    return crear_decision(
        tipo="DESTINO_NO_RESUELTO", entidad="DESTINO", archivo=str(archivo),
        numero_guia=str(documento[0]), numero_transporte=str(documento[1]),
        campo="despachar_a_crudo", valor_documental=str(fila.get("despachar_a_crudo", "")),
        valor_normalizado="", identidad_resuelta=None,
        candidatos=(), motivos=sorted(motivo_presente),
        evidencias=evidencias, acciones_permitidas=ACCIONES_DESTINO_NO_RESUELTO,
        contexto=contexto,
    )


# Bloque R9 -- distinto de CLIENTE_DESCONOCIDO/CLIENTE_CANDIDATO/
# ALIAS_CANDIDATO (los tres exigen ALGÚN texto documental de partida,
# `cliente_documental not in _AUSENTES`): aquí el campo "cliente" está
# genuinamente vacío -- ningún nombre que registrar, corroborar ni
# comparar. Caso real 472238/472239: `CLIENTE_AUSENTE` (motivo
# bloqueante en `motivos_revision_documento`) nunca tenía ninguna
# decisión asociada -- el documento quedaba huérfano en REQUIERE_REVISION
# para siempre, invisible en Revisión de Atlas. La única acción que
# aporta un dato nuevo es que un humano escriba la razón social real
# (mirando el documento físico) -- "REGISTRAR_CLIENTE_MANUAL".
ACCIONES_CLIENTE_AUSENTE = ("REGISTRAR_CLIENTE_MANUAL", "NO_PUEDO_DETERMINAR", "POSPONER")


def detectar_decision_cliente_ausente(
    *, archivo: str, fila: Mapping[str, str],
) -> dict[str, object] | None:
    """Bloque R9: genera una pregunta `CLIENTE_AUSENTE` para UN documento
    YA PROCESADO cuyo campo cliente quedó genuinamente vacío (nunca para
    un nombre presente pero no corroborable -- eso ya lo cubren
    CLIENTE_CANDIDATO/CLIENTE_DESCONOCIDO/ALIAS_CANDIDATO). Opera
    exclusivamente sobre columnas YA PERSISTIDAS (`fila`) -- nunca OCR,
    nunca red. Se abstiene si el cliente ya trae algún valor (incluso
    dudoso) o si el motivo bloqueante ya se resolvió."""
    if str(fila.get("cliente", "")).strip() not in _AUSENTES:
        return None
    motivos = {m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()}
    if "CLIENTE_AUSENTE" not in motivos:
        return None
    documento = fila.get("numero_guia", ""), fila.get("numero_transporte", "")
    return crear_decision(
        tipo="CLIENTE_AUSENTE", entidad="CLIENTE", archivo=str(archivo),
        numero_guia=str(documento[0]), numero_transporte=str(documento[1]),
        campo="cliente", valor_documental="",
        valor_normalizado="", identidad_resuelta=None,
        candidatos=(), motivos=("CLIENTE_AUSENTE",),
        evidencias=({"tipo": "CAMPO_VACIO", "campo": "cliente"},),
        acciones_permitidas=ACCIONES_CLIENTE_AUSENTE,
    )


# Bloque VEHÍCULO D1 -- cuando una patente documental (probable error de
# OCR o del mandante) no homologa con ningún vehículo del catálogo, PERO
# el mismo RUT de chofer ya tiene, en otro documento del dataset, una
# patente CONFIRMADA/ACTIVA distinta, esas dos acciones se SUMAN a las
# tres ya existentes de `ACCIONES_ENTIDAD_DESCONOCIDA` (nunca las
# reemplazan: seguir pudiendo registrar la lectura tal cual, o no
# registrar nada, sigue siendo válido). Nunca autocorrige -- ver
# `sugerir_vehiculos_por_chofer`.
ACCIONES_PATENTE_SUGERIDA = ("USAR_PATENTE_EXISTENTE", "SELECCIONAR_OTRA_PATENTE")

# Radio dentro del cual una detención real sin planta identificada
# (`ORIGEN_GPS_ESTADIA_SIN_PLANTA`) se considera candidata plausible para
# SUGERIR una planta a un humano -- deliberadamente más amplio que el
# umbral usado para RESOLVER automáticamente (proporción de puntos dentro
# del polígono, o el radio de geocerca circular ya calibrado): una
# sugerencia para revisión humana nunca decide por sí sola, así que puede
# permitirse más candidatos plausibles sin ningún riesgo de adivinar. Se
# reutiliza el mismo valor (50.0 km) ya usado en todo
# `atlas_core.rutas.destino_entrega` como radio genérico de relevancia GPS
# -- no es un umbral nuevo, es el mismo ya establecido en este código base,
# reutilizado para un propósito distinto (sugerir, nunca resolver).
RADIO_CANDIDATO_ORIGEN_SUGERIDO_KM = 50.0

_PATRON_CONFLICTO_ORIGEN = re.compile(r"([A-Za-z0-9_]+):score=([\d.]+),solape=([\d.]+)%")

# Bloque ORIGEN OPERACIONAL V2 -- parsea el motivo que deja
# `atlas_core.rutas.origen_evidencia.fusionar_evidencia_origen` cuando
# Mobile/documento discrepan sin que ninguna regla de compatibilidad
# pueda desempatar (`ResultadoFusionOrigen.motivo`, persistido en
# `motivo_ruta`, mismo criterio ya usado por `motivo_origen_gps` arriba).
_PATRON_CONTRADICCION_ORIGEN = re.compile(
    r"(MOBILE|DOCUMENTO)=([A-Z0-9_]+):(COMPATIBLE|INCOMPATIBLE|SIN_REGLA)"
)


def _sha256(ruta: Path) -> str:
    digest = hashlib.sha256()
    with ruta.open("rb") as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            digest.update(bloque)
    return digest.hexdigest().upper()


def _decision_id(*, tipo: str, documento: Mapping[str, str], campo: str,
                 valor_documental: str, evidencias: list[dict[str, object]]) -> str:
    identidad = {
        "schema_version": SCHEMA_VERSION,
        "tipo": tipo,
        "documento": dict(documento),
        "campo": campo,
        "valor_documental": valor_documental,
        "evidencias": evidencias,
    }
    serializado = json.dumps(
        identidad, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(serializado).hexdigest()


def crear_decision(
    *, tipo: str, entidad: str, archivo: str, numero_guia: str,
    numero_transporte: str, campo: str, valor_documental: str,
    valor_normalizado: str, identidad_resuelta: dict[str, object] | None,
    candidatos: Iterable[Mapping[str, object]], motivos: Iterable[str],
    evidencias: Iterable[Mapping[str, object]], acciones_permitidas: Iterable[str],
    contexto: dict[str, object] | None = None,
    tipo_resolucion: str | None = None,
    tipo_vehiculo_propuesto: str | None = None,
) -> dict[str, object]:
    """`contexto` (R3.1.3, opcional y aditivo): identidad de una entidad DE
    APOYO que Motor ya resolvió antes de emitir la decisión -- distinta de
    `identidad_resuelta`, que es la identidad de la propia entidad del
    campo (`valor_documental`). No participa en `decision_id`: la entidad
    de apoyo ya queda capturada en `evidencias` (p. ej. CLIENTE_RESUELTO),
    así que agregar/quitar sólo su nombre legible aquí no cambia qué
    pregunta representa la decisión."""
    if tipo not in TIPOS_SOPORTADOS:
        raise ValueError(f"tipo de decisión no soportado: {tipo}")
    documento = {
        "archivo": str(archivo),
        "numero_guia": str(numero_guia),
        "numero_transporte": str(numero_transporte),
    }
    evidencias_lista = [dict(evidencia) for evidencia in evidencias]
    decision = {
        "decision_id": _decision_id(
            tipo=tipo, documento=documento, campo=campo,
            valor_documental=str(valor_documental), evidencias=evidencias_lista,
        ),
        "estado": "PENDIENTE",
        "tipo": tipo,
        "entidad": entidad,
        "documento": documento,
        "campo": campo,
        "valor_documental": str(valor_documental),
        "valor_normalizado": str(valor_normalizado),
        "identidad_resuelta": identidad_resuelta,
        "contexto": dict(contexto) if contexto is not None else None,
        "candidatos": [dict(candidato) for candidato in candidatos],
        "motivos": [str(motivo) for motivo in motivos],
        "evidencias": evidencias_lista,
        "acciones_permitidas": [str(accion) for accion in acciones_permitidas],
    }
    if tipo == "VEHICULO_DESCONOCIDO":
        decision["tipo_resolucion"] = tipo_resolucion
        decision["tipo_vehiculo_propuesto"] = tipo_vehiculo_propuesto
    return decision


def _patente_documental_valida(valor: object) -> bool:
    patente = normalizar_patente_vehiculo(str(valor or ""))
    return bool(re.fullmatch(r"(?=.*[A-Z])(?=.*\d)[A-Z0-9]{6}", patente))


def actualizar_contrato_vehiculos_persistidos(
    decisiones: Iterable[Mapping[str, object]],
) -> list[dict[str, object]]:
    """Añade la clasificación R3.6.1 sin resolver ni descartar preguntas."""
    salida = [dict(d) for d in decisiones]
    documentos_con_rampla_valida = {
        tuple(sorted((d.get("documento") or {}).items()))
        for d in salida
        if d.get("tipo") == "VEHICULO_DESCONOCIDO"
        and d.get("campo") == "patente_rampla"
        and _patente_documental_valida(d.get("valor_documental"))
    }
    for decision in salida:
        if decision.get("tipo") != "VEHICULO_DESCONOCIDO":
            continue
        campo = decision.get("campo")
        documento = tuple(sorted((decision.get("documento") or {}).items()))
        if campo == "patente_rampla":
            decision["tipo_resolucion"] = "INEQUIVOCO"
            decision["tipo_vehiculo_propuesto"] = "CARRO"
        elif campo == "patente_tracto":
            # Bug real encontrado en producción (MOTOR DE EVIDENCIA FASE 3):
            # `documentos_con_rampla_valida` sólo mira las decisiones
            # `patente_rampla` TODAVÍA PENDIENTES en esta misma corrida --
            # si la decisión hermana de rampla ya se resolvió y salió de
            # la bandeja (caso real: 464265, rampla resuelta en el bloque
            # anterior), el tracto perdía su clasificación INEQUIVOCO y
            # dejaba de filtrar candidatos por tipo, permitiendo que una
            # patente CARRO apareciera como candidata para un campo
            # TRACTO. Una vez INEQUIVOCO/TRACTO, la clasificación nunca
            # se degrada -- sólo puede confirmarse o mantenerse, jamás
            # perderse porque un hermano ya fue respondido.
            si_ya_era_tracto_inequivoco = decision.get("tipo_vehiculo_propuesto") == "TRACTO"
            if documento in documentos_con_rampla_valida or si_ya_era_tracto_inequivoco:
                decision["tipo_resolucion"] = "INEQUIVOCO"
                decision["tipo_vehiculo_propuesto"] = "TRACTO"
            else:
                decision["tipo_resolucion"] = "REQUIERE_CONFIRMACION_HUMANA"
                decision["tipo_vehiculo_propuesto"] = None
    return salida


# Bloque VEHÍCULO E1 -- Motor de Evidencia de Vehículos. Primera capa de
# razonamiento determinista (NUNCA IA generativa/LLM) que combina señales
# YA existentes en el sistema -- catálogo, historial documental del
# dataset, confirmaciones humanas ya registradas, la corrección OCR ya
# calibrada de `resolver_patente` -- para explicar, con evidencia
# nombrada y auditable, por qué Atlas considera (o no) una patente
# candidata cuando la lectura documental no homologa. Nunca decide "por
# puntaje": cada candidata expone qué señales la respaldan y qué
# conflictos tiene; la clasificación final es una jerarquía de
# precedencia explicable, no una suma de pesos inventados.
NIVEL_CONFIRMACION_HUMANA = "CONFIRMACION_HUMANA"
NIVEL_DOCUMENTAL_INDEPENDIENTE = "DOCUMENTAL_INDEPENDIENTE"
NIVEL_DOCUMENTAL_DEBIL = "DOCUMENTAL_DEBIL"
_ORDEN_NIVEL_EVIDENCIA = {
    NIVEL_CONFIRMACION_HUMANA: 0, NIVEL_DOCUMENTAL_INDEPENDIENTE: 1, NIVEL_DOCUMENTAL_DEBIL: 2,
}

RESULTADO_RESUELTO_AUTOMATICAMENTE = "RESUELTO_AUTOMATICAMENTE"
RESULTADO_SUGERENCIA_HUMANA = "SUGERENCIA_HUMANA"
RESULTADO_ABSTENCION = "ABSTENCION"


def _transportes_por_patente_de_chofer(
    *, campo: str, filas: Iterable[Mapping[str, object]], rut_normalizado: str,
) -> dict[str, dict[str, set[str]]]:
    """Para cada patente observada del mismo RUT en `campo`, agrupa las
    guías por `numero_transporte` -- REGLA CRÍTICA (caso real Carlos
    Simón): la independencia de una evidencia se mide en TRANSPORTES
    distintos, nunca en documentos sueltos. Varios documentos del MISMO
    transporte son el mismo evento operacional (p. ej. 3 fotos de guías
    de un solo despacho) -- un mandante puede repetir el mismo error en
    cada una sin que eso sume tres verificaciones independientes.
    Repetición no equivale a independencia."""
    resultado: dict[str, dict[str, set[str]]] = {}
    for fila in filas:
        if normalizar_rut(str(fila.get("rut_chofer", ""))) != rut_normalizado:
            continue
        if str(fila.get("estado_procesamiento", "")).strip() != "OK":
            continue
        patente = normalizar_patente_vehiculo(str(fila.get(campo, "")))
        if not patente:
            continue
        transporte = str(fila.get("numero_transporte", "")).strip()
        guia = str(fila.get("numero_guia", "")).strip()
        resultado.setdefault(patente, {}).setdefault(transporte, set()).add(guia)
    return resultado


def _vehiculos_confirmados_para_rut(
    *, rut_normalizado: str, tipo_esperado: str | None, vehiculos: Iterable[object],
) -> set[str]:
    """Patentes CONFIRMADO/ACTIVO cuya asignación VIGENTE es este RUT (ver
    `_asignaciones_vigentes`) -- nunca inferido: sólo lo que un humano dejó
    dicho explícitamente (`rut_chofer_asociado`, `confirmar_vehiculo`/
    `CHOFER_ASIGNAR_VEHICULO`). Una asignación ya reemplazada es historial
    y no cuenta."""
    return {
        patente for patente, (rut, tipo) in _asignaciones_vigentes(vehiculos).items()
        if rut == rut_normalizado and (not tipo_esperado or tipo == tipo_esperado)
    }


def _asignaciones_vigentes(vehiculos: Iterable[object]) -> dict[str, tuple[str, str]]:
    """`{patente: (rut_chofer, tipo)}`: el único chofer vigente de cada camión.

    Fuente única: las evidencias `CONFIRMACION_HUMANA` con
    `rut_chofer_asociado` del catálogo de vehículos (append-only; las escriben
    `confirmar_vehiculo` y `CHOFER_ASIGNAR_VEHICULO`). El chofer vigente de un
    camión es el de su asignación explícita más reciente; las anteriores son
    historial y nunca compiten. Un cambio sólo ocurre por una asignación
    explícita nueva -- nunca por OCR ni por viajes históricos. Un chofer con
    dos camiones vigentes del mismo tipo es una contradicción que decide un
    humano (nunca se elige "el más reciente"). Un retiro explícito posterior
    (`CHOFER_DESASIGNAR_VEHICULO`) deja el camión sin chofer vigente
    (`asignacion_vehiculos.historial_asignacion`)."""
    from atlas_core.asignacion_vehiculos import historial_asignacion

    vigentes: dict[str, tuple[str, str]] = {}
    for v in vehiculos:
        if v.estado_calidad != "CONFIRMADO" or v.estado_vigencia != "ACTIVO":
            continue
        vigente, _liberadas = historial_asignacion(v.evidencias)
        if vigente:
            vigentes[v.patente_canonica] = (vigente[0], v.tipo)
    return vigentes


def clasificar_patentes_por_asignacion_vigente(
    tracto: str, rampla: str, rut_chofer: str, vehiculos: Iterable[object],
) -> tuple[str, str] | None:
    """`(tracto, rampla)` reubicados según la asignación vigente del chofer, o
    `None` si no corresponde reclasificar.

    Casos reales 482953/482772/482902: la patente del CARRO vigente del chofer
    quedó en el campo tracto. Sólo actúa con el chofer identificado y
    exactamente un TRACTO y un CARRO vigentes confirmados para él, y sólo con
    coincidencia EXACTA: una patente leída en el campo equivocado se mueve al
    suyo. Nunca completa el campo que el documento no trae (la patente
    asignada no es una lectura) ni corrige valores, y se abstiene ante
    evidencia contradictoria (el otro campo trae una patente ajena a la
    asignación) -- esa queda para revisión humana."""
    rut = normalizar_rut(str(rut_chofer or ""))
    if not rut:
        return None
    propios: dict[str, list[str]] = {}
    for patente, (rut_vigente, tipo) in _asignaciones_vigentes(vehiculos).items():
        if rut_vigente == rut:
            propios.setdefault(tipo, []).append(patente)
    if len(propios.get("TRACTO", ())) != 1 or len(propios.get("CARRO", ())) != 1:
        return None
    tracto_vigente, carro_vigente = propios["TRACTO"][0], propios["CARRO"][0]

    def _leida(valor: str) -> str | None:
        texto = re.sub(r"[\s.\-]", "", str(valor or "")).upper()
        return texto if texto and texto != "NOENCONTRADO" else None

    tracto_leido, rampla_leida = _leida(tracto), _leida(rampla)
    if tracto_leido == carro_vigente and rampla_leida in (None, carro_vigente):
        return "No encontrado", carro_vigente
    if tracto_leido == carro_vigente and rampla_leida == tracto_vigente:
        return tracto_vigente, carro_vigente
    if tracto_leido is None and rampla_leida == tracto_vigente:
        return tracto_vigente, "No encontrado"
    return None


# Acciones del ledger que CIERRAN una VEHICULO_DESCONOCIDO fijando una
# patente canónica -- una decisión humana explícita sobre qué vehículo
# corresponde a este documento (nunca un registro nuevo, nunca un
# rechazo).
_ACCIONES_LEDGER_PATENTE_ELEGIDA = frozenset({"USAR_PATENTE_EXISTENTE", "SELECCIONAR_OTRA_PATENTE"})


def _actor_es_humano(actor: object) -> bool:
    """Caso real 474708: una `SELECCIONAR_OTRA_PATENTE` aplicada por
    `ATLAS_AUTOMATICO` (472477) contaba como "decisión humana previa" y
    reforzaba al mismo candidato en la siguiente guía del chofer. Una
    aplicación sin actor (ledger antiguo) se sigue tratando como humana."""
    texto = str(actor or "").strip().upper()
    return not (texto.startswith("ATLAS") or texto == "B1")


def _distancia_documental_patente(a: str, b: str) -> int:
    """Caracteres distintos entre la lectura documental y una patente del
    catálogo (misma longitud); otra longitud nunca es "cercana"."""
    return sum(x != y for x, y in zip(a, b)) if len(a) == len(b) else max(len(a), len(b))


def _distancia_edicion_patente(a: str, b: str) -> int:
    """Ediciones mínimas entre dos patentes: sustitución (confusión letra/
    número), omisión, adición o transposición de dos caracteres adyacentes
    (distancia OSA). Sólo se usa contra la asignación VIGENTE del chofer:
    caso real 482995 JF9557 -> JF9575 es una transposición (1 edición)."""
    filas = [list(range(len(b) + 1))] + [[i] + [0] * len(b) for i in range(1, len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            costo = 0 if a[i - 1] == b[j - 1] else 1
            filas[i][j] = min(filas[i - 1][j] + 1, filas[i][j - 1] + 1, filas[i - 1][j - 1] + costo)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                filas[i][j] = min(filas[i][j], filas[i - 2][j - 2] + 1)
    return filas[len(a)][len(b)]


# Distancia documental máxima que tolera cada nivel para resolver solo
# (misma calibración que `atlas_ia.evidencia_dominios.convergencia_vehiculo`).
_DISTANCIA_DOCUMENTAL_MAXIMA_POR_NIVEL = {
    "CONFIRMACION_HUMANA": 2, "DOCUMENTAL_INDEPENDIENTE": 1, "DOCUMENTAL_DEBIL": 1,
}


def _patentes_por_decision_humana_de_rut(
    *, campo: str, rut_normalizado: str, decisiones_aplicadas: Iterable[Mapping[str, object]],
) -> set[str]:
    """Patentes canónicas que un humano YA eligió, en el ledger de
    decisiones aplicadas, para una `VEHICULO_DESCONOCIDO` del MISMO
    RUT de chofer y el MISMO campo (`patente_rampla`/`patente_tracto`).

    Es una decisión humana previa sobre "qué vehículo es de este
    chofer/RUT" -- pesa igual que una confirmación humana asociada al RUT
    en el catálogo (`_vehiculos_confirmados_para_rut`), y nunca se infiere:
    sólo cuenta lo que un operador dejó registrado como
    `USAR_PATENTE_EXISTENTE`/`SELECCIONAR_OTRA_PATENTE`, con `rut_chofer`
    explícito en la aplicación. Una entrada del ledger que no conserva el
    RUT (aplicaciones anteriores a este bloque) simplemente no cuenta --
    nunca se adivina a partir del documento."""
    resultado: set[str] = set()
    if not rut_normalizado or campo not in ("patente_rampla", "patente_tracto"):
        return resultado
    tipo_campo = "CARRO" if campo == "patente_rampla" else "TRACTO"
    for ap in decisiones_aplicadas or ():
        if not isinstance(ap, Mapping):
            continue
        if str(ap.get("tipo", "")) != "VEHICULO_DESCONOCIDO":
            continue
        if str(ap.get("accion", "")) not in _ACCIONES_LEDGER_PATENTE_ELEGIDA:
            continue
        if str(ap.get("campo", "")) != campo:
            continue
        if normalizar_rut(str(ap.get("rut_chofer", "") or "")) != rut_normalizado:
            continue
        if not _actor_es_humano(ap.get("actor")):
            continue  # una resolución automática previa nunca es "decisión humana"
        if str(ap.get("tipo_vehiculo", "")).strip() not in ("", tipo_campo):
            continue
        canonica = normalizar_patente_vehiculo(str(ap.get("patente_canonica", "") or ""))
        if canonica:
            resultado.add(canonica)
    return resultado


def _razon_legible_candidato(*, patente: str, evidencias: tuple[str, ...], conflictos: tuple[str, ...], valor_documental: str) -> str:
    frases_evidencia = {
        "RUT_CHOFER_COINCIDE": "corresponde al mismo chofer/RUT",
        "TIPO_COMPATIBLE": "es un tipo de vehículo compatible",
        "CONFIRMACION_HUMANA_ASOCIADA_AL_CHOFER": "fue confirmada directamente por un humano para este chofer",
        "DECISION_HUMANA_PREVIA_MISMO_RUT": "un operador ya la eligió antes para otra guía de este mismo chofer",
        "SIMILITUD_OCR_CALIBRADA": f"difiere de \"{valor_documental}\" en un solo carácter, dentro de las confusiones OCR ya conocidas",
    }
    frases_conflicto = {
        "OCR_ACTUAL_DIFIERE": f"el OCR de este documento leyó \"{valor_documental}\", un valor distinto",
        "TIPO_NO_DETERMINADO_SIN_CONFIRMACION": "el tipo de vehículo esperado en este documento todavía no está confirmado",
        # Bloque R11 -- honesto sobre la ausencia de historial de ESTE
        # chofer/RUT cuando la única evidencia es la similitud OCR contra
        # el catálogo completo (caso real 472247/JE4288 -> JF4288): nunca
        # se etiqueta como "RUT_CHOFER_COINCIDE" algo que no corroboró
        # ningún documento de este chofer.
        "SIN_HISTORIAL_PARA_ESTE_RUT": "ningún otro documento de este chofer corrobora esta patente todavía",
    }
    razones = [frases_evidencia[e] for e in evidencias if e in frases_evidencia]
    razones += [f"corroborada por {e.split('(')[1].rstrip(')')} transporte(s) independiente(s)" for e in evidencias if e.startswith("CORROBORACION_TRANSPORTE_INDEPENDIENTE")]
    razones += [
        f"difiere de \"{valor_documental}\" en un solo carácter y ya circuló con el otro vehículo de este "
        f"documento en {e.split('(')[1].rstrip(')')} transporte(s)"
        for e in evidencias if e.startswith("COMBINACION_VEHICULO_CONOCIDA")
    ]
    if any(e == "CORROBORACION_MISMO_TRANSPORTE" for e in evidencias):
        razones.append("aparece en otro documento del mismo transporte (no es una fuente independiente)")
    texto = f"Atlas considera \"{patente}\" porque " + "; ".join(razones) + "." if razones else f"Atlas encontró \"{patente}\" sin evidencia suficiente."
    if conflictos:
        texto += " Sin embargo, " + "; ".join(frases_conflicto.get(c, c) for c in conflictos) + "."
    return texto


def evaluar_evidencia_patente(
    *, campo: str, valor_documental: str, rut_chofer: str, tipo_esperado: str | None,
    numero_transporte_actual: str, filas: Iterable[Mapping[str, object]], vehiculos: Iterable[object],
    decisiones_aplicadas: Iterable[Mapping[str, object]] = (),
    patente_contexto: str = "",
) -> dict[str, object]:
    """Bloque VEHÍCULO E1 -- combina, de forma determinista y auditable,
    todas las señales ya disponibles en el sistema para explicar (nunca
    autocorregir) una patente documental que no homologa con el
    catálogo. Devuelve SIEMPRE uno de tres resultados:

    - `RESUELTO_AUTOMATICAMENTE`: existe una única candidata con
      evidencia de más alto nivel (`CONFIRMACION_HUMANA` -- un humano ya
      confirmó explícitamente esa patente PARA este mismo chofer/RUT en
      el catálogo, O ya la eligió antes en el ledger para una
      `VEHICULO_DESCONOCIDO` del mismo RUT y campo -- ver
      `decisiones_aplicadas`) y ninguna otra candidata compite en ese
      mismo nivel. Esta
      clasificación es puramente informativa/explicativa -- NUNCA aplica
      nada por sí sola; la escritura sigue exigiendo la acción humana ya
      existente (`USAR_PATENTE_EXISTENTE`/`SELECCIONAR_OTRA_PATENTE`).
    - `SUGERENCIA_HUMANA`: existe evidencia real pero no alcanza el
      nivel anterior sin ambigüedad (un único candidato documental, o
      candidatos empatados en el mismo nivel -- nunca se elige entre
      ellos arbitrariamente).
    - `ABSTENCION`: no hay ningún candidato con evidencia relevante.

    Bloque R11: además del historial de este chofer/RUT, también se
    consideran patentes CONFIRMADAS/ACTIVAS de todo el catálogo cuya única
    diferencia con el valor documental es una confusión OCR calibrada
    (`_diferencia_ocr_segura`) -- sólo cuando el tipo de vehículo esperado
    ya es INEQUIVOCO (nunca sin tipo conocido). Nunca alcanzan
    `RESUELTO_AUTOMATICAMENTE` por sí solas (ese nivel exige evidencia de
    `CONFIRMACION_HUMANA` asociada al RUT, que estas no tienen) -- siempre
    quedan como `SUGERENCIA_HUMANA`, auditables (`SIN_HISTORIAL_PARA_ESTE_RUT`
    como conflicto explícito), y compiten entre sí igual que cualquier otra
    candidata si más de una patente del catálogo calza.

    Nunca usa repetición documental como prueba de verdad (un mandante
    puede repetir el mismo error en cada documento de un único
    transporte -- ver `_transportes_por_patente_de_chofer`), nunca
    convierte similitud de texto en autocorrección por sí sola (la
    corrección OCR seguro-calibrada de `resolver_patente`/
    `_diferencia_ocr_segura` es sólo UNA evidencia adicional entre
    varias, nunca decide sola)."""
    rut_normalizado = normalizar_rut(rut_chofer)
    valor_norm = normalizar_patente_vehiculo(str(valor_documental or ""))
    if not rut_normalizado or not valor_norm:
        return {
            "resultado": RESULTADO_ABSTENCION, "candidatos": [],
            "explicacion": "Sin RUT de chofer o valor documental disponible -- no hay evidencia con la que razonar.",
        }

    vehiculos = list(vehiculos)
    filas = list(filas)
    transportes_por_patente = _transportes_por_patente_de_chofer(
        campo=campo, filas=filas, rut_normalizado=rut_normalizado,
    )
    # Asignación vigente chofer-camión: el tipo sale del campo leído cuando la
    # tarjeta no lo trae (caso real 483017, tracto sin tipo propuesto), así
    # la patente de un tracto nunca corrige la de un carro ni al revés.
    tipo_vigente = tipo_esperado or {"patente_tracto": "TRACTO", "patente_rampla": "CARRO"}.get(campo)
    confirmadas_para_rut = _vehiculos_confirmados_para_rut(
        rut_normalizado=rut_normalizado, tipo_esperado=tipo_vigente, vehiculos=vehiculos,
    )
    # Bloque VEHÍCULO E3 -- desempate contextual: una decisión humana
    # previa del MISMO RUT y campo, ya registrada en el ledger
    # (`USAR_PATENTE_EXISTENTE`/`SELECCIONAR_OTRA_PATENTE`), es una
    # afirmación humana explícita sobre qué vehículo es de este chofer.
    # Pesa igual que `_vehiculos_confirmados_para_rut` -- nunca se infiere
    # del documento, sólo cuenta lo que un operador dejó escrito.
    decididas_por_humano = _patentes_por_decision_humana_de_rut(
        campo=campo, rut_normalizado=rut_normalizado, decisiones_aplicadas=decisiones_aplicadas,
    )
    homologables_por_patente = {
        v.patente_canonica: v for v in vehiculos
        if v.estado_calidad == "CONFIRMADO" and v.estado_vigencia == "ACTIVO"
    }

    # Bloque R11 -- caso real 472247 (Rodrigo Nahuelñir, JE4288 -> JF4288):
    # hasta este bloque, un chofer SIN ningún documento hermano (ni en este
    # dataset ni en el ledger) nunca podía recibir ninguna candidata --
    # `_diferencia_ocr_segura` ya existía como señal, pero sólo se
    # evaluaba sobre candidatas que YA venían del historial de RUT, nunca
    # ampliaba el universo por sí sola. Ahora también se consideran las
    # patentes CONFIRMADAS/ACTIVAS de TODO el catálogo que difieren del
    # valor documental en una única confusión OCR calibrada -- sólo
    # cuando el tipo de vehículo esperado ya es INEQUIVOCO (nunca a
    # ciegas, sin tipo conocido: demasiado universo, demasiado riesgo de
    # ambigüedad). Si más de una patente del catálogo compite en este
    # nivel, ninguna gana sola -- misma regla de empate ya vigente más
    # abajo (nunca elige por Atlas).
    patentes_ocr_similares = (
        {
            patente for patente, vehiculo in homologables_por_patente.items()
            if vehiculo.tipo == tipo_esperado and _diferencia_ocr_segura(valor_norm, patente)
        }
        if tipo_esperado else set()
    )

    # Contexto del MISMO documento (caso real 474708): la otra patente ya
    # leída (el tracto si se evalúa la rampla, o al revés). Una patente del
    # catálogo a un solo carácter de la lectura que ya circuló con ese mismo
    # vehículo en otro transporte es candidata aunque el chofer sea otro: el
    # conjunto tracto+rampla es evidencia del vehículo, no del chofer.
    campo_contexto = {"patente_rampla": "patente_tracto", "patente_tracto": "patente_rampla"}.get(campo, "")
    contexto_norm = normalizar_patente_vehiculo(str(patente_contexto or ""))
    pares_contexto: dict[str, set[str]] = {}
    # Mismas guardas que la ampliación R11: tipo esperado inequívoco y un
    # vehículo de contexto que existe confirmado/activo en el catálogo.
    if (
        tipo_esperado and campo_contexto and contexto_norm and contexto_norm != valor_norm
        and contexto_norm in homologables_por_patente
    ):
        for fila in filas:
            if normalizar_patente_vehiculo(str(fila.get(campo_contexto, "") or "")) != contexto_norm:
                continue
            patente_fila = normalizar_patente_vehiculo(str(fila.get(campo, "") or ""))
            transporte_fila = str(fila.get("numero_transporte", "") or "").strip()
            if (
                patente_fila and patente_fila != valor_norm and transporte_fila
                and transporte_fila != numero_transporte_actual
                and _distancia_documental_patente(valor_norm, patente_fila) <= 1
            ):
                pares_contexto.setdefault(patente_fila, set()).add(transporte_fila)

    patentes_candidatas = (
        set(transportes_por_patente) | confirmadas_para_rut | decididas_por_humano | patentes_ocr_similares
        | set(pares_contexto)
    ) - {valor_norm}
    candidatos: list[dict[str, object]] = []
    for patente in sorted(patentes_candidatas):
        vehiculo = homologables_por_patente.get(patente)
        if vehiculo is None:
            continue  # no confirmado/activo -- ruido documental, no candidata real
        if tipo_esperado and vehiculo.tipo != tipo_esperado:
            continue  # tipo incompatible -- nunca gana, aunque tenga otra evidencia

        transportes = transportes_por_patente.get(patente, {})
        independientes = {t for t in transportes if t and t != numero_transporte_actual}
        n_independientes = len(independientes)
        guias = sorted({g for grupo in transportes.values() for g in grupo})
        referencias_fuente = [
            {
                "numero_guia": guia,
                "numero_transporte": transporte,
                "relacion_evento": (
                    "MISMO_TRANSPORTE" if transporte == numero_transporte_actual
                    else "TRANSPORTE_INDEPENDIENTE"
                ),
            }
            for transporte, guias_transporte in sorted(transportes.items())
            for guia in sorted(guias_transporte)
        ]

        es_decision_humana_previa = patente in decididas_por_humano
        tiene_historial_rut = (
            bool(transportes) or patente in confirmadas_para_rut or es_decision_humana_previa
        )
        evidencias: list[str] = (["RUT_CHOFER_COINCIDE"] if tiene_historial_rut else []) + ["TIPO_COMPATIBLE"]
        conflictos: list[str] = ["OCR_ACTUAL_DIFIERE"]
        if not tiene_historial_rut:
            conflictos.append("SIN_HISTORIAL_PARA_ESTE_RUT")
        if not tipo_esperado:
            conflictos.append("TIPO_NO_DETERMINADO_SIN_CONFIRMACION")
        if n_independientes >= 1:
            evidencias.append(f"CORROBORACION_TRANSPORTE_INDEPENDIENTE({n_independientes})")
        elif transportes:
            evidencias.append("CORROBORACION_MISMO_TRANSPORTE")
        es_confirmacion_directa = patente in confirmadas_para_rut
        distancia = _distancia_documental_patente(valor_norm, patente)
        if es_confirmacion_directa:
            evidencias.append("CONFIRMACION_HUMANA_ASOCIADA_AL_CHOFER")
            # Camión vigente del chofer: tolera sustitución, omisión, adición o
            # transposición. Si otro vehículo confirmado del mismo tipo queda
            # igual de cerca de la lectura, la coincidencia es ambigua.
            distancia = _distancia_edicion_patente(valor_norm, patente)
            if distancia <= _DISTANCIA_DOCUMENTAL_MAXIMA_POR_NIVEL[NIVEL_CONFIRMACION_HUMANA] and any(
                otra != patente and otro.tipo == vehiculo.tipo
                and _distancia_edicion_patente(valor_norm, otra) <= distancia
                for otra, otro in homologables_por_patente.items()
            ):
                conflictos.append("OTRO_VEHICULO_CONFIRMADO_IGUAL_DE_CERCANO")
        if es_decision_humana_previa:
            evidencias.append("DECISION_HUMANA_PREVIA_MISMO_RUT")
            if confirmadas_para_rut and patente not in confirmadas_para_rut:
                # El chofer tiene otro camión vigente de este tipo: una
                # decisión anterior sobre esta patente es historial.
                es_decision_humana_previa = False
                conflictos.append("NO_ES_LA_ASIGNACION_VIGENTE")
        if _diferencia_ocr_segura(valor_norm, patente):
            evidencias.append("SIMILITUD_OCR_CALIBRADA")
        n_pares_contexto = len(pares_contexto.get(patente, ()))
        if n_pares_contexto:
            evidencias.append(f"COMBINACION_VEHICULO_CONOCIDA({n_pares_contexto})")

        es_ancla_humana = es_confirmacion_directa or es_decision_humana_previa
        if es_ancla_humana:
            nivel = NIVEL_CONFIRMACION_HUMANA
        elif n_independientes >= 1 or n_pares_contexto >= 1:
            nivel = NIVEL_DOCUMENTAL_INDEPENDIENTE
        else:
            nivel = NIVEL_DOCUMENTAL_DEBIL

        candidatos.append({
            "patente": patente, "vehiculo_id": vehiculo.vehiculo_id, "tipo_vehiculo": vehiculo.tipo,
            "nivel": nivel, "evidencias": tuple(evidencias), "conflictos": tuple(conflictos),
            "guias": guias, "transportes_independientes": n_independientes,
            "distancia_documental": distancia,
            "referencias_fuente": referencias_fuente,
            "razon_legible": _razon_legible_candidato(
                patente=patente, evidencias=tuple(evidencias), conflictos=tuple(conflictos), valor_documental=valor_documental,
            ),
            # Compatibilidad con el contrato ya publicado (Bloque VEHÍCULO D1):
            # mismas claves que ya consumen aplicar_decision_obra/Desktop.
            "evidencia_resumen": _razon_legible_candidato(
                patente=patente, evidencias=tuple(evidencias), conflictos=tuple(conflictos), valor_documental=valor_documental,
            ),
        })

    candidatos.sort(key=lambda c: (_ORDEN_NIVEL_EVIDENCIA[c["nivel"]], -c["transportes_independientes"], c["patente"]))

    if not candidatos:
        return {
            "resultado": RESULTADO_ABSTENCION, "candidatos": [],
            "explicacion": f"No puedo determinarlo con seguridad: ningún vehículo confirmado/activo asociado a este RUT tiene evidencia relevante para \"{valor_documental}\".",
        }

    # Bloque VEHÍCULO E4 -- compatibilidad documental (caso real 474708:
    # OCR "JE6159", real "JE6359"; el motor elegía "JD8659" por historial del
    # chofer aunque difiere en 3 de 6 caracteres de lo leído). El historial
    # corrige errores OCR, pero nunca impone una patente que el documento no
    # puede haber querido decir:
    # - sólo resuelve una candidata a la distancia que tolera su nivel;
    # - y sólo si es la ÚNICA compatible con la lectura: dos o más
    #   candidatas plausibles -- aunque una tenga más historial -- se
    #   preguntan (publicar una decisión es preferible a asignar mal).
    # Un empate en el nivel más alto sigue obligando a preguntar (E1/E3):
    # la compatibilidad sólo puede redirigir o frenar una puntera única,
    # nunca romper un empate.
    compatibles = [
        c for c in candidatos
        if c["distancia_documental"] <= _DISTANCIA_DOCUMENTAL_MAXIMA_POR_NIVEL[c["nivel"]]
    ]
    empatadas_arriba = [c for c in candidatos if c["nivel"] == candidatos[0]["nivel"]]
    if len(empatadas_arriba) > 1:
        compatibles = empatadas_arriba
    ganadora = compatibles[0] if len(compatibles) == 1 else None
    evidencia_suficiente = ganadora is not None and "OTRO_VEHICULO_CONFIRMADO_IGUAL_DE_CERCANO" not in ganadora["conflictos"] and (
        ganadora["nivel"] == NIVEL_CONFIRMACION_HUMANA
        or (
            ganadora["nivel"] == NIVEL_DOCUMENTAL_INDEPENDIENTE
            and (
                "SIMILITUD_OCR_CALIBRADA" in ganadora["evidencias"]
                or any(e.startswith("COMBINACION_VEHICULO_CONOCIDA") for e in ganadora["evidencias"])
            )
        )
    )
    if evidencia_suficiente:
        candidatos.remove(ganadora)
        candidatos.insert(0, ganadora)
        return {
            "resultado": RESULTADO_RESUELTO_AUTOMATICAMENTE, "candidatos": candidatos,
            "explicacion": ganadora["razon_legible"], "ganadora": ganadora["patente"],
        }
    resultado = RESULTADO_SUGERENCIA_HUMANA
    if not compatibles:
        explicacion = (
            f'Ninguna patente conocida es compatible con la lectura del documento ("{valor_documental}") '
            "-- el historial no basta para elegir, requiere confirmación humana."
        )
    elif ganadora is None:
        nombres = ", ".join(f'"{c["patente"]}"' for c in compatibles)
        explicacion = (
            f"Hay {len(compatibles)} candidatas con evidencia comparable ({nombres}) -- Atlas no elige "
            "entre ellas, requiere confirmación humana."
        )
    else:
        explicacion = ganadora["razon_legible"]

    return {"resultado": resultado, "candidatos": candidatos, "explicacion": explicacion}


def sugerir_vehiculos_por_chofer(
    *, rut_chofer: str, campo: str, valor_documental: str,
    filas: Iterable[Mapping[str, object]], vehiculos: Iterable[object],
) -> list[dict[str, object]]:
    """Envoltorio de compatibilidad (Bloque VEHÍCULO D1, ya publicado):
    devuelve sólo la lista de `candidatos` del motor de evidencia
    (Bloque VEHÍCULO E1, `evaluar_evidencia_patente`), sin `tipo_esperado`
    ni `numero_transporte_actual` (se asumen desconocidos -- comportamiento
    más permisivo que el motor completo, preservado para no romper
    llamadores existentes)."""
    resultado = evaluar_evidencia_patente(
        campo=campo, valor_documental=valor_documental, rut_chofer=rut_chofer,
        tipo_esperado=None, numero_transporte_actual="",
        filas=filas, vehiculos=vehiculos,
    )
    return [dict(c) for c in resultado["candidatos"]]


def enriquecer_decisiones_vehiculo(
    *, decisiones: Iterable[Mapping[str, object]],
    filas: Iterable[Mapping[str, object]], vehiculos: Iterable[object],
    relaciones_historicas: Iterable[Mapping[str, object]] = (),
    decisiones_aplicadas: Iterable[Mapping[str, object]] = (),
) -> list[dict[str, object]]:
    """Bloque VEHÍCULO D1/E1 -- añade `candidatos`/acciones adicionales a
    decisiones `VEHICULO_DESCONOCIDO` YA generadas (nunca las crea desde
    cero: reutiliza exactamente lo que `detectar_decisiones_documento` ya
    produjo). Decisiones de otros tipos pasan sin cambios. Usa el motor
    de evidencia completo (`evaluar_evidencia_patente`), con `tipo_esperado`
    tomado de `tipo_vehiculo_propuesto` (ya calculado por
    `actualizar_contrato_vehiculos_persistidos`) y el `numero_transporte`
    real del documento -- nunca se abstiene de aplicar el filtro de tipo
    ni de excluir el propio transporte como "evidencia independiente".

    SIEMPRE recalcula (nunca se detiene sólo porque la decisión ya trae
    `candidatos` de una corrida anterior): el catálogo puede haber ganado
    una confirmación humana nueva (p. ej. una patente recién confirmada y
    asociada a este RUT de chofer) desde la última vez que se enriqueció
    esta misma decisión, y esa evidencia nueva debe reflejarse la próxima
    vez que se reconcilie la bandeja -- sin esto, una decisión que ya
    tenía candidatos documentales débiles quedaría congelada para
    siempre en esa clasificación, aunque después aparezca una
    confirmación humana directa. `decision_id` no depende de `candidatos`
    (ver `_decision_id`/`crear_decision`), así que recalcularlos nunca
    resucita una decisión ya cerrada en el ledger ni le cambia identidad.
    Idempotente: recalcular con los mismos datos produce el mismo
    resultado."""
    filas = list(filas)
    vehiculos = list(vehiculos)
    relaciones_historicas = list(relaciones_historicas)
    decisiones_aplicadas = list(decisiones_aplicadas)
    vehiculos_por_patente = {
        v.patente_canonica: v for v in vehiculos
        if v.estado_calidad == "CONFIRMADO" and v.estado_vigencia == "ACTIVO"
    }
    # La fila del documento se identifica por `archivo` (único). Caso real
    # 482995 (envío Mobile ae70a62b, guía leída "No encontrado"): buscarla
    # por número de guía tomaba la PRIMERA fila con esa guía -- la de otro
    # documento (473316, otro chofer) -- y evaluaba la patente con el RUT y
    # el historial ajenos (candidatas JB6878/JK2501 en vez de JF9575). Si el
    # archivo no identifica una única fila se recurre a la guía, y sólo si es
    # legible y única; si no, no se evalúa (la tarjeta queda para revisión).
    filas_por_archivo: dict[str, dict[str, object]] = {}
    archivos_repetidos: set[str] = set()
    filas_por_guia_unica: dict[str, list[dict[str, object]]] = {}
    for fila in filas:
        archivo_fila = str(fila.get("archivo", "")).strip()
        if archivo_fila in filas_por_archivo:
            archivos_repetidos.add(archivo_fila)
        elif archivo_fila:
            filas_por_archivo[archivo_fila] = fila
        guia_fila = str(fila.get("numero_guia", "")).strip()
        if guia_fila not in _AUSENTES:
            filas_por_guia_unica.setdefault(guia_fila, []).append(fila)
    for archivo_fila in archivos_repetidos:
        filas_por_archivo.pop(archivo_fila)

    def _fila_del_documento(documento: Mapping[str, object]) -> Mapping[str, object] | None:
        archivo_documento = str(documento.get("archivo", "")).strip()
        if archivo_documento in filas_por_archivo:
            return filas_por_archivo[archivo_documento]
        candidatas = filas_por_guia_unica.get(str(documento.get("numero_guia", "")).strip(), [])
        return candidatas[0] if len(candidatas) == 1 else None

    salida: list[dict[str, object]] = []
    for decision_original in decisiones:
        decision = dict(decision_original)
        if decision.get("tipo") == "VEHICULO_DESCONOCIDO":
            documento = decision.get("documento") or {}
            transporte = str(documento.get("numero_transporte", ""))
            fila = _fila_del_documento(documento)
            rut = str(fila.get("rut_chofer", "")).strip() if fila else ""
            if rut:
                campo_decision = str(decision.get("campo", ""))
                campo_otro = {"patente_rampla": "patente_tracto", "patente_tracto": "patente_rampla"}.get(campo_decision, "")
                evaluacion = evaluar_evidencia_patente(
                    campo=campo_decision, valor_documental=str(decision.get("valor_documental", "")),
                    rut_chofer=rut, tipo_esperado=decision.get("tipo_vehiculo_propuesto"),
                    numero_transporte_actual=transporte, filas=filas, vehiculos=vehiculos,
                    decisiones_aplicadas=decisiones_aplicadas,
                    patente_contexto=str(fila.get(campo_otro, "")) if fila and campo_otro else "",
                )
                sugeridos = evaluacion["candidatos"]
                motor_resolvio = evaluacion.get("resultado") == RESULTADO_RESUELTO_AUTOMATICAMENTE
                tipo = decision.get("tipo_vehiculo_propuesto")
                campo_hist = "patente_tracto" if tipo == "TRACTO" else "patente_rampla" if tipo == "CARRO" else ""
                valor_norm = normalizar_patente_vehiculo(str(decision.get("valor_documental", "")))
                rel_por_patente: dict[str, set[tuple[str, str]]] = {}
                for rel in relaciones_historicas:
                    if normalizar_rut(str(rel.get("rut_chofer", ""))) != normalizar_rut(rut) or not campo_hist:
                        continue
                    patente = normalizar_patente_vehiculo(str(rel.get(campo_hist, "")))
                    vehiculo = vehiculos_por_patente.get(patente)
                    if vehiculo is None or vehiculo.tipo != tipo or patente == valor_norm:
                        continue
                    tracto = normalizar_patente_vehiculo(str(rel.get("patente_tracto", "")))
                    rampla = normalizar_patente_vehiculo(str(rel.get("patente_rampla", "")))
                    if not tracto or not rampla:
                        continue
                    otro = vehiculos_por_patente.get(rampla if tipo == "TRACTO" else tracto)
                    if otro is None or otro.tipo != ("CARRO" if tipo == "TRACTO" else "TRACTO"):
                        continue
                    rel_por_patente.setdefault(patente, set()).add((
                        str(rel.get("numero_transporte", "")), str(rel.get("numero_guia", "")),
                    ))
                existentes = {str(c.get("patente", "")) for c in sugeridos}
                rel_competidoras_nuevas = [p for p in rel_por_patente if p not in existentes]
                for patente, referencias in sorted(rel_por_patente.items()):
                    if patente in existentes:
                        continue
                    vehiculo = vehiculos_por_patente[patente]
                    refs = [
                        {"numero_transporte": t, "numero_guia": g, "relacion_evento": "HISTORICO_RELACIONAL"}
                        for t, g in sorted(referencias)
                    ]
                    sugeridos.append({
                        "patente": patente, "vehiculo_id": vehiculo.vehiculo_id,
                        "tipo_vehiculo": vehiculo.tipo, "nivel": NIVEL_DOCUMENTAL_DEBIL,
                        "evidencias": ("RUT_CHOFER_COINCIDE", "TIPO_COMPATIBLE", "PAREJA_TRACTO_RAMPLA_HISTORICA"),
                        "conflictos": ("OCR_ACTUAL_DIFIERE", "RELACION_HISTORICA_NO_CONFIRMA_LECTURA"),
                        "guias": sorted({g for _, g in referencias if g}),
                        "transportes_independientes": len({t for t, _ in referencias if t}),
                        "referencias_fuente": refs,
                        "razon_legible": (
                            f'Atlas conoce "{patente}" en un par tracto/rampla histórico del mismo chofer, '
                            f'pero el OCR actual leyó "{decision.get("valor_documental", "")}". '
                            "La relación frena registrar una entidad nueva, pero no autoriza autocorregir."
                        ),
                        "evidencia_resumen": "Relación histórica aislada del mismo chofer; requiere confirmación humana.",
                    })
                # Bloque VEHÍCULO E3 -- la relación tracto/rampla histórica
                # sólo BAJA a `SUGERENCIA_HUMANA` cuando de verdad
                # introduce una competencia que el Motor no vio: aporta un
                # candidato nuevo (`rel_competidoras_nuevas`), o el Motor
                # tampoco resolvió inequívocamente por su cuenta. Si el
                # Motor ya tiene un único candidato dominante (p. ej. una
                # confirmación humana asociada al RUT) y la relación
                # histórica sólo repite a un competidor de menor nivel que
                # el Motor ya conoce y descartó, la relación NO revierte
                # esa resolución -- antes cualquier par histórico del
                # chofer congelaba el caso, sin mirar la jerarquía de
                # evidencia (caso real 472477, Carlos Simón).
                override_por_relacion = bool(
                    rel_por_patente and (rel_competidoras_nuevas or not motor_resolvio)
                )
                if override_por_relacion:
                    evaluacion = {
                        "resultado": RESULTADO_SUGERENCIA_HUMANA,
                        "explicacion": "La relación histórica contradice una lectura OCR dudosa; Atlas no registra ni autocorrige sin confirmación.",
                    }
                decision["candidatos"] = sugeridos
                decision["evaluacion_evidencia"] = {
                    "resultado": evaluacion["resultado"], "explicacion": evaluacion["explicacion"],
                }
                if evaluacion.get("ganadora"):
                    decision["evaluacion_evidencia"]["ganadora"] = evaluacion["ganadora"]
                # Base limpia -- nunca acumula sobre acciones ya agregadas
                # en una corrida anterior (evita duplicados y permite que
                # unas candidatas que desaparecieron también retiren las
                # acciones que ya no corresponden).
                base = [a for a in (decision.get("acciones_permitidas") or ACCIONES_ENTIDAD_DESCONOCIDA) if a not in ACCIONES_PATENTE_SUGERIDA]
                if override_por_relacion:
                    base = [a for a in base if a != "REGISTRAR"]
                if sugeridos:
                    nuevas = [a for a in ACCIONES_PATENTE_SUGERIDA if a not in base]
                    if "POSPONER" in base:
                        indice = base.index("POSPONER")
                        base[indice:indice] = nuevas
                    else:
                        base.extend(nuevas)
                decision["acciones_permitidas"] = base
        salida.append(decision)
    return salida


def rut_documental_de_decision_cliente(decision: Mapping[str, object]) -> str:
    """Extrae el RUT documental crudo que `detectar_decisiones_documento`
    ya guardó en `evidencias` (tipo `RUT_EXACTO`/`RUT_VALIDO`) de una
    decisión `CLIENTE_DESCONOCIDO`/`ALIAS_CANDIDATO` -- el CSV consolidado
    NO retiene RUT de cliente por guía (sólo el nombre ya resuelto), así
    que ésta es la única fuente disponible al reconciliar la bandeja."""
    for evidencia in decision.get("evidencias") or ():
        if evidencia.get("tipo") in ("RUT_EXACTO", "RUT_VALIDO") and evidencia.get("campo") == "rut_cliente":
            return str(evidencia.get("valor", ""))
    return ""


def enriquecer_decisiones_cliente(
    *, decisiones: Iterable[Mapping[str, object]], clientes: Iterable[object],
    confirmaciones: Iterable[ConfirmacionIdentidad] = (),
    evidencia_externa_por_clave: Mapping[str, tuple[EvidenciaExterna, ...]] | None = None,
) -> list[dict[str, object]]:
    """Bloque MOTOR DE EVIDENCIA FASE 3 -- enriquece decisiones
    `CLIENTE_DESCONOCIDO`/`ALIAS_CANDIDATO` YA generadas por
    `detectar_decisiones_documento` (nunca las crea desde cero, nunca
    reemplaza `_identidad_cliente_por_rut`) con la clasificación completa
    del motor de evidencia -- puramente informativo (`evaluacion_evidencia`/
    `candidatos_evidencia`), nunca cambia qué acciones puede aplicar el
    humano: `ALIAS_CANDIDATO` ya tiene `CONFIRMAR_ALIAS` para vincular la
    canónica sugerida (ver `aplicar_decision_obra`, que ahora usa la
    evidencia para decidir SI además registra una Incidencia Documental).
    SIEMPRE recalcula (mismo motivo que `enriquecer_decisiones_vehiculo`:
    una confirmación humana nueva debe reflejarse la próxima vez que se
    reconcilie la bandeja, no quedar congelada)."""
    evidencia_externa_por_clave = evidencia_externa_por_clave or {}
    confirmaciones = list(confirmaciones)
    salida: list[dict[str, object]] = []
    for decision_original in decisiones:
        decision = dict(decision_original)
        if decision.get("entidad") == "CLIENTE" and decision.get("tipo") in ("CLIENTE_DESCONOCIDO", "ALIAS_CANDIDATO"):
            rut_doc = rut_documental_de_decision_cliente(decision)
            documental = str(decision.get("valor_documental", ""))
            evidencia_externa = evidencia_externa_por_clave.get(normalizar_nombre_cliente(documental), ())
            evaluacion = evaluar_evidencia_cliente(
                razon_social_documental=documental, rut_documental=rut_doc,
                numero_guia=str((decision.get("documento") or {}).get("numero_guia", "")),
                numero_transporte=str((decision.get("documento") or {}).get("numero_transporte", "")),
                clientes=clientes, confirmaciones=confirmaciones, evidencia_externa=evidencia_externa,
            )
            decision["evaluacion_evidencia"] = {"resultado": evaluacion.resultado, "explicacion": evaluacion.explicacion}
            decision["candidatos_evidencia"] = [c.a_dict() for c in evaluacion.candidatos]
        salida.append(decision)
    return salida


def enriquecer_decisiones_obra(
    *, decisiones: Iterable[Mapping[str, object]], obras: Iterable[object],
    evidencia_externa_por_clave: Mapping[str, tuple[EvidenciaExterna, ...]] | None = None,
) -> list[dict[str, object]]:
    """Mismo patrón que `enriquecer_decisiones_cliente`, para
    `OBRA_DESCONOCIDA`. `obras` es la lista completa del catálogo -- se
    filtra aquí por `contexto.cliente_id` de cada decisión (misma obra
    global, evidencia por cliente)."""
    evidencia_externa_por_clave = evidencia_externa_por_clave or {}
    obras = list(obras)
    salida: list[dict[str, object]] = []
    for decision_original in decisiones:
        decision = dict(decision_original)
        if decision.get("tipo") == "OBRA_DESCONOCIDA":
            contexto = decision.get("contexto") or {}
            cliente_id = str(contexto.get("cliente_id", ""))
            documental = str(decision.get("valor_documental", ""))
            obras_mismo_cliente = tuple(
                o for o in obras
                if getattr(o, "cliente_id", None) == cliente_id and getattr(o, "estado_vigencia", None) == "ACTIVO"
            )
            evidencia_externa = evidencia_externa_por_clave.get(normalizar_nombre_obra(documental), ())
            # Bloque 472339/CASA HELSINSKI -- la misma dirección
            # documental ya resuelta que `OBRA_DESCONOCIDA` transporta
            # para poder generar, después de REGISTRAR, la pregunta de
            # destino (`decision_destino_para_obra_registrada`); acá se
            # reutiliza como corroboración cruzada contra evidencia
            # externa, nunca se vuelve a resolver ni a leer el documento.
            evaluacion = evaluar_evidencia_obra(
                nombre_documental=documental, obras_confirmadas_mismo_cliente=obras_mismo_cliente,
                evidencia_externa=evidencia_externa,
                direccion_documental_resuelta=str(contexto.get("destino_documental", "")),
            )
            decision["evaluacion_evidencia"] = {"resultado": evaluacion.resultado, "explicacion": evaluacion.explicacion}
            decision["candidatos_evidencia"] = [c.a_dict() for c in evaluacion.candidatos]
        salida.append(decision)
    return salida


def _identidad_cliente_por_rut(carpeta: Path, rut: str):
    try:
        normalizado = normalizar_rut_cliente(rut)
        coincidencias = [
            cliente for cliente in CatalogoClientes(carpeta / "clientes.json").listar()
            if cliente.rut == normalizado
            and cliente.estado_calidad == EstadoCalidadCliente.CONFIRMADO.value
            and cliente.estado_vigencia == EstadoVigenciaCliente.ACTIVO.value
        ]
        return coincidencias[0] if len(coincidencias) == 1 else None
    except (OSError, ValueError):
        return None


def _direccion_confirmada_para_pregunta(calle: str, texto: str, comuna: str) -> bool:
    """Suprime solo una pregunta textual, sin elegir un destino geografico."""
    if direccion_confirmada_coincide(calle, texto):
        return True  # conservar las equivalencias previas
    # El comparador tolera OCR con comuna, pero por si solo puede aceptar
    # una segunda numeracion. No ampliar este camino si existe tal conflicto.
    numeros_calle = [t for t in re.findall(r"[A-Z0-9]+", calle) if any(c.isdigit() for c in t)]
    numeros_texto = [t for t in re.findall(r"[A-Z0-9]+", texto) if any(c.isdigit() for c in t)]
    return (len(numeros_calle) == len(numeros_texto) == 1
            and direccion_confirmada_coincide(calle, texto, comuna_confirmada=comuna))


def _decisiones_obra_para_cliente(
    *, carpeta: Path, cliente_id: str, cliente_razon_social: str,
    cliente_aliases: Iterable[str], obra_texto: str, despachar_a_documental: str,
    comunes: Mapping[str, str],
) -> list[dict[str, object]]:
    """Bloque OBRA_DESCONOCIDA/DESTINO_SIN_CONFIRMAR -- extraído de
    `detectar_decisiones_documento` (R4.8) para poder reutilizarse tal
    cual desde la reconciliación `sin_ocr` que encadena la pregunta de
    obra/destino DESPUÉS de que un `CLIENTE_CANDIDATO` se confirma (ver
    `revalidacion_documental.detectar_decisiones_obra_para_cliente_confirmado_sin_ocr`).
    Recibe la identidad de cliente YA RESUELTA (por RUT en la corrida
    original, o por confirmación humana posterior) -- nunca decide
    identidad, sólo la pregunta de obra/destino que depende de ella."""
    decisiones: list[dict[str, object]] = []
    if obra_texto in _AUSENTES:
        return decisiones
    try:
        catalogo_obras = CatalogoObrasDestinos(
            ruta=carpeta / "obras_destinos.json",
            ruta_clientes=carpeta / "clientes.json",
            ruta_destinos=carpeta / "destinos_maestros.json",
        )
        clave = normalizar_nombre_obra(obra_texto)
        # R3.3.1: obra = identidad GLOBAL -- la búsqueda ya NO filtra por
        # cliente_id. Una obra observada antes para cualquier cliente se
        # reconoce igual para éste (comparación exacta normalizada,
        # sin fuzzy).
        obras = [
            obra for obra in catalogo_obras.listar_obras()
            if obra.estado_vigencia == EstadoVigencia.ACTIVO.value
            and clave in {
                normalizar_nombre_obra(obra.nombre_canonico),
                *(normalizar_nombre_obra(alias) for alias in obra.aliases_documentales),
            }
        ]
        # R3.2: si el valor documental de "obra" es, en realidad, el
        # propio cliente ya reconocido (comparación exacta normalizada,
        # sin fuzzy -- misma normalización que ya usa este bloque para
        # `clave`), no hay ninguna obra nueva que preguntar: es el mismo
        # hecho dos veces, no dos entidades. Genérico para cualquier
        # cliente, sin hardcode.
        claves_cliente = {
            normalizar_nombre_obra(cliente_razon_social),
            *(normalizar_nombre_obra(alias) for alias in cliente_aliases),
        }
        # Bloque FIX DE ACEPTACION -- caso real 460861 (SALOMON SACK SA
        # SAN BERNGARDO vs la obra ya CONFIRMADA "SALOMON SACK SA SAN
        # BERNARDO"): antes de concluir "obra nueva", se compara contra
        # las obras ya CONFIRMADAS de ESTE MISMO cliente (contexto como
        # evidencia auxiliar, Bloque SEGURIDAD) usando una variación
        # ortográfica/OCR MÍNIMA de un solo token
        # (`resolver_obra_por_variacion_ortografica_menor` --
        # deliberadamente estrecho, nunca "fuzzy matching" agresivo; se
        # abstiene solo si hay más de un candidato plausible). Sólo se
        # intenta cuando la comparación exacta de arriba (incluye alias
        # ya aprendidos) y la comparación cliente==obra ya fallaron --
        # nunca reemplaza esas vías, sólo se agrega después de ellas.
        if not obras and clave not in claves_cliente:
            obras_confirmadas_mismo_cliente = tuple(
                obra for obra in catalogo_obras.listar_obras()
                if obra.cliente_id == cliente_id
                and obra.estado == EstadoObra.CONFIRMADA.value
                and obra.estado_vigencia == EstadoVigencia.ACTIVO.value
            )
            obra_por_variacion = resolver_obra_por_variacion_ortografica_menor(
                nombre_documental=obra_texto,
                obras_confirmadas_mismo_cliente=obras_confirmadas_mismo_cliente,
            )
            if obra_por_variacion is not None:
                obras = [obra_por_variacion]
            # Bloque RUIDO OCR INICIAL (caso real 472516) -- un token
            # numérico corto (checkbox/viñeta OCR) antepuesto al nombre
            # real de la obra ("1 CONSTRUCTORA LO BLANCO SPA"). Se
            # intenta primero coincidencia EXACTA tras quitarlo; si el
            # texto restante sigue sin calzar exacto (p. ej. combina
            # ADEMÁS una variación ortográfica menor), se reintenta la
            # variación ortográfica ya existente sobre el texto YA sin
            # el prefijo -- nunca al revés (el prefijo numérico nunca es
            # parte de una "variación ortográfica").
            if not obras:
                obra_por_ruido = resolver_obra_por_ruido_ocr_inicial(
                    nombre_documental=obra_texto,
                    obras_confirmadas_mismo_cliente=obras_confirmadas_mismo_cliente,
                )
                if obra_por_ruido is not None:
                    obras = [obra_por_ruido]
                else:
                    sin_ruido = _PATRON_RUIDO_NUMERICO_INICIAL.sub("", obra_texto, count=1)
                    if sin_ruido != obra_texto and sin_ruido.strip():
                        obra_por_variacion_sin_ruido = resolver_obra_por_variacion_ortografica_menor(
                            nombre_documental=sin_ruido,
                            obras_confirmadas_mismo_cliente=obras_confirmadas_mismo_cliente,
                        )
                        if obra_por_variacion_sin_ruido is not None:
                            obras = [obra_por_variacion_sin_ruido]
            # Un recorte OCR no es por sí solo una identidad. Sólo se
            # reutiliza una obra confirmada si el texto completo es su
            # prefijo inequívoco Y el destino humano ya confirmado de esa
            # obra aparece literalmente en este mismo documento.
            if not obras:
                obra_por_prefijo = resolver_obra_por_prefijo_documental_confirmado(
                    nombre_documental=obra_texto,
                    obras_confirmadas_mismo_cliente=obras_confirmadas_mismo_cliente,
                )
                if obra_por_prefijo is not None:
                    destino_documental = normalizar_nombre_destino(str(despachar_a_documental or ""))
                    destinos = catalogo_obras.listar_destinos_confirmados_para_obra(
                        nombre_obra=obra_por_prefijo.nombre_canonico
                    )
                    if any(
                        (calle := normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion)))
                        and direccion_confirmada_coincide(calle, destino_documental)
                        for destino in destinos
                    ):
                        obras = [obra_por_prefijo]
            # Caso real 475353: hasta dos caracteres de diferencia en un
            # único token, sólo si el destino confirmado de esa obra
            # aparece en este mismo documento.
            if not obras:
                obra_corroborada = resolver_obra_por_variacion_ortografica_corroborada_por_destino(
                    nombre_documental=obra_texto, direccion_documental=str(despachar_a_documental or ""),
                    obras_confirmadas_mismo_cliente=obras_confirmadas_mismo_cliente,
                    destinos_confirmados_de_obra=lambda obra: catalogo_obras.listar_destinos_confirmados_para_obra(
                        nombre_obra=obra.nombre_canonico
                    ),
                )
                if obra_corroborada is not None:
                    obras = [obra_corroborada]
        if not obras and clave in claves_cliente:
            pass
        elif not obras:
            decisiones.append(crear_decision(
                tipo="OBRA_DESCONOCIDA", entidad="OBRA", campo="obra_destino",
                valor_documental=obra_texto, valor_normalizado=clave,
                identidad_resuelta=None, candidatos=(),
                motivos=("OBRA_NO_EXISTE_PARA_CLIENTE",),
                evidencias=({"tipo": "CLIENTE_RESUELTO", "entidad_id": cliente_id},),
                acciones_permitidas=ACCIONES_ENTIDAD_DESCONOCIDA,
                # R3.1.3: nombre legible de la identidad de cliente que
                # YA resolvió Motor (misma fuente que `identidad_cliente`
                # más arriba, nunca inferido de `obra_texto`) -- se
                # conserva como evidencia operacional de quién observó
                # esta obra, no como su propietario.
                # R3.4.2: `destino_documental` (dirección ya resuelta por
                # `resolver_entrega_documento`, la misma fuente que ya usa
                # DESTINO_SIN_CONFIRMAR más abajo) viaja aquí también --
                # la obra todavía no existe, así que hoy no puede
                # generarse la pregunta de destino, pero cuando Javier
                # REGISTRE esta obra, `aplicar_decision_obra` la necesita
                # para poder generar el siguiente paso sin volver a leer
                # el documento (ver decision_destino_para_obra_registrada).
                contexto={
                    "cliente_id": cliente_id,
                    "cliente_canonico": cliente_razon_social,
                    "destino_documental": str(despachar_a_documental or "").strip(),
                },
                **comunes,
            ))
        elif len(obras) > 1:
            # Ambigüedad global (no debería ocurrir tras la migración a
            # unicidad global -- ver CatalogoObrasDestinos): Atlas se
            # abstiene en vez de adivinar cuál es la obra correcta.
            pass
        # Bloque FIX DE ACEPTACION -- se consulta con el nombre CANÓNICO
        # de la obra ya resuelta (`obras[0]`), nunca con `obra_texto` sin
        # procesar: cuando la obra se resolvió por variación ortográfica
        # menor (arriba), `obra_texto` sigue siendo el texto documental
        # ORIGINAL (con el typo) -- una búsqueda exacta con ese texto
        # fallaría de nuevo y generaría una pregunta de destino
        # redundante pese a que la obra (y, en este caso real, la ruta)
        # ya están resueltas.
        else:
            obra = obras[0]
            destino_texto = str(despachar_a_documental or "").strip()
            # Una relación obra↔destino sólo se puede preguntar si el
            # documento realmente aporta un destino. Reutilizar el nombre
            # de la obra como valor de una tarjeta sin dirección crea una
            # revisión imposible de responder y no representa evidencia
            # nueva para el catálogo.
            if destino_texto in _AUSENTES:
                return decisiones
            resuelta = catalogo_obras.resolver_obra_destino_confirmada(
                cliente_id=cliente_id, nombre_obra=obra.nombre_canonico
            ) is not None
            # Bloque SINCRONIZACIÓN OPERACIONAL 472593 -- mismo patrón ya
            # corregido en Destinos Internos V1 (procesamiento_masivo.
            # _corroborar_obra_destino_confirmada) y en la reconciliación
            # de esta misma bandeja (`regenerar_decisiones_persistidas`,
            # tipo DESTINO_SIN_CONFIRMAR): dos confirmaciones humanas/de
            # evidencia DISTINTAS sobre variantes de texto OCR de la MISMA
            # dirección real dejan a la obra con DOS relaciones
            # CONFIRMADAS -- evidencia REDUNDANTE, nunca una contradicción
            # -- y el resolver estricto de arriba se abstiene. Se intenta
            # `listar_destinos_confirmados_para_obra` (sin exigir
            # unicidad) y se suprime la pregunta sólo si la dirección
            # documental coincide LITERALMENTE (normalizada, nunca fuzzy)
            # con CUALQUIERA de los destinos confirmados -- nunca "el
            # primero" ni "el más nuevo". Caso real: guía 472593.
            if not resuelta and destino_texto:
                texto_documental = normalizar_nombre_destino(destino_texto)
                destinos_confirmados_obra = catalogo_obras.listar_destinos_confirmados_para_obra(
                    nombre_obra=obra.nombre_canonico
                )
                resuelta = any(
                    (calle := normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion)))
                    and _direccion_confirmada_para_pregunta(calle, texto_documental, destino.comuna)
                    for destino in destinos_confirmados_obra
                )
            if resuelta:
                return decisiones
            # R3.4: la obra ya se conoce (identidad_resuelta); lo único
            # pendiente es confirmar la relación con ESTE destino. El
            # valor de la decisión pasa a ser el destino documental (lo
            # que Atlas todavía no sabe), no la obra (lo que ya sabe) --
            # `contexto` transporta cliente y obra ya resueltos, tal como
            # ya usa OBRA_DESCONOCIDA para el cliente.
            decisiones.append(crear_decision(
                tipo="DESTINO_SIN_CONFIRMAR", entidad="RELACION_OBRA_DESTINO",
                campo="destino_entrega",
                valor_documental=destino_texto or obra_texto,
                valor_normalizado=(
                    normalizar_nombre_destino(destino_texto) if destino_texto else clave
                ),
                identidad_resuelta={
                    "entidad_id": obra.obra_id,
                    "valor_canonico": obra.nombre_canonico,
                },
                candidatos=(), motivos=("OBRA_SIN_RELACION_CONFIRMADA_UNICA",),
                evidencias=({"tipo": "OBRA_IDENTIFICADA", "entidad_id": obra.obra_id},),
                acciones_permitidas=ACCIONES_DESTINO_SIN_CONFIRMAR,
                contexto={
                    "cliente_id": cliente_id,
                    "cliente_canonico": cliente_razon_social,
                    "obra_id": obra.obra_id,
                    "obra_canonica": obra.nombre_canonico,
                    "destino_documental": destino_texto,
                },
                **comunes,
            ))
    except (OSError, ValueError):
        pass
    return decisiones


def detectar_decisiones_documento(
    *, archivo: str, datos: Mapping[str, object], carpeta_catalogos: str | Path,
    cliente_documental_original: str = "", despachar_a_documental: str = "",
) -> list[dict[str, object]]:
    """Detecta incertidumbres por el estado final, no por la ruta OCR usada."""
    carpeta = Path(carpeta_catalogos)
    guia = str(datos.get("número de guía", ""))
    transporte = str(datos.get("número de transporte", ""))
    comunes = {"archivo": archivo, "numero_guia": guia, "numero_transporte": transporte}
    decisiones: list[dict[str, object]] = []
    # Un chofer que no pudo corroborarse automáticamente debe terminar en
    # una vía humana accionable, nunca sólo en el motivo técnico terminal.
    # Primero se vuelve a aplicar el mismo catálogo/RUT/alias que el flujo
    # automático: si aquello basta, no se publica tarjeta. Sólo se pregunta
    # al humano por una entidad nueva o por candidatos realmente competitivos.
    nombre_chofer = str(datos.get("chofer", "")).strip()
    rut_chofer = str(datos.get("RUT del chofer", "")).strip()
    if nombre_chofer not in _AUSENTES:
        try:
            choferes = cargar_catalogo_json(carpeta / "choferes.json")
            corroborado = corroborar_chofer_por_nombre_y_rut_documental(
                choferes, nombre_chofer, rut_chofer,
            )
            por_rut = buscar_chofer_por_rut(choferes, rut_chofer)
            difuso = resolver_nombre_chofer_difuso(choferes, nombre_chofer)
            if choferes and not corroborado and not por_rut:
                if difuso.estado == "AMBIGUO":
                    candidatos = [
                        {"nombre": str(r.get("nombre", "")).strip(), "rut": str(r.get("rut", "")).strip()}
                        for r in choferes.values()
                        if isinstance(r, dict) and r.get("activo", True) is True
                        and str(r.get("nombre", "")).strip()
                    ]
                    decisiones.append(crear_decision(
                        tipo="CHOFER_CANDIDATO", entidad="CHOFER", campo="chofer",
                        valor_documental=nombre_chofer, valor_normalizado=nombre_chofer,
                        identidad_resuelta=None, candidatos=candidatos,
                        motivos=("CHOFER_SIN_CORROBORAR_CANDIDATOS_AMBIGUOS",),
                        evidencias=({"tipo": "RUT_DOCUMENTAL", "valor": rut_chofer},),
                        acciones_permitidas=("CONFIRMAR", "NO_CONFIRMAR", "POSPONER"), **comunes,
                    ))
                elif difuso.estado in _ESTADOS_NOMBRE_SEGUROS:
                    # Si el nombre se parece de forma segura pero el RUT lo
                    # contradice, no se autocorrige: el humano debe confirmar
                    # (o rechazar) esa identidad explícitamente.
                    candidato = next(
                        (r for r in choferes.values() if isinstance(r, dict)
                         and str(r.get("nombre", "")).strip() == difuso.valor_resultado),
                        {},
                    )
                    decisiones.append(crear_decision(
                        tipo="CHOFER_CANDIDATO", entidad="CHOFER", campo="chofer",
                        valor_documental=nombre_chofer, valor_normalizado=nombre_chofer,
                        identidad_resuelta=None,
                        candidatos=[{"nombre": difuso.valor_resultado, "rut": str(candidato.get("rut", "")).strip()}],
                        motivos=("CHOFER_SIN_CORROBORAR_REQUIERE_CONFIRMACION",),
                        evidencias=({"tipo": "RUT_DOCUMENTAL", "valor": rut_chofer},),
                        acciones_permitidas=("CONFIRMAR", "NO_CONFIRMAR", "POSPONER"), **comunes,
                    ))
                else:
                    decisiones.append(crear_decision(
                        tipo="CHOFER_DESCONOCIDO", entidad="CHOFER", campo="chofer",
                        valor_documental=nombre_chofer, valor_normalizado=nombre_chofer,
                        identidad_resuelta=None, candidatos=(),
                        motivos=("CHOFER_SIN_CORROBORAR_SIN_ESTRATEGIA_AUTOMATICA",),
                        evidencias=({"tipo": "RUT_DOCUMENTAL", "valor": rut_chofer},),
                        acciones_permitidas=ACCIONES_ENTIDAD_DESCONOCIDA, **comunes,
                    ))
        except (OSError, ValueError):
            # Catálogo no disponible: no inventar identidad ni una tarjeta
            # basada en candidatos incompletos; la próxima reconciliación la
            # reintentará con la fuente normal disponible.
            pass
    rampla_documental_valida = _patente_documental_valida(datos.get("patente del carro", ""))
    # R4: mismo catálogo que ya carga `resolver_patente` más abajo, leído
    # una sola vez aquí -- sólo para poder mirar el TIPO de una identidad ya
    # exacta antes de decidir el filtro, nunca para elegir entre candidatos.
    try:
        vehiculos_por_patente_tracto = {
            v.patente_canonica: v
            for v in cargar_catalogo_vehiculos(carpeta / "vehiculos.json").homologables()
        }
    except (OSError, ValueError):
        vehiculos_por_patente_tracto = {}

    for campo, clave_dato, tipo_esperado in (
        ("patente_tracto", "patente del tracto", "TRACTO"),
        ("patente_rampla", "patente del carro", "CARRO"),
    ):
        valor = str(datos.get(clave_dato, "")).strip()
        if valor in _AUSENTES:
            continue
        # R4 (paridad con `procesamiento_masivo.procesar_archivo` P2 y con
        # `revalidar_patente_sin_homologar_sin_ocr`): una patente_tracto
        # AISLADA (sin rampla documental) puede ser un TRACTO articulado o
        # un CAMION_RIGIDO -- las otras dos capas del pipeline ya tratan
        # ambos tipos como compatibles con ese rol documental. Antes de
        # este fix, sólo esta función seguía filtrando por TRACTO exclusivo,
        # así que una patente YA CONFIRMADA como CAMION_RIGIDO (documento ya
        # homologado a OK por P2) volvía a generar aquí una decisión
        # VEHICULO_DESCONOCIDO -- Revisión de Atlas contradiciendo a Viajes
        # para el mismo documento en la misma corrida. Se resuelve primero
        # SIN restricción de tipo (sólo para leer la identidad EXACTA ya
        # conocida, nunca para elegir entre varias) y sólo si esa identidad
        # exacta es TRACTO o CAMION_RIGIDO se usa como filtro efectivo --
        # nunca se afloja el filtro para una coincidencia ambigua ni para
        # aceptar CARRO en este campo.
        tipo_efectivo = tipo_esperado
        if campo == "patente_tracto" and not rampla_documental_valida:
            identidad_sin_tipo = resolver_patente(carpeta / "vehiculos.json", valor)
            vehiculo_exacto = vehiculos_por_patente_tracto.get(identidad_sin_tipo.valor_resultado)
            if (
                identidad_sin_tipo.estado in {"COINCIDENCIA_EXACTA", "ALIAS"}
                and vehiculo_exacto is not None
                and vehiculo_exacto.tipo in {"TRACTO", "CAMION_RIGIDO"}
            ):
                tipo_efectivo = vehiculo_exacto.tipo
        resultado = resolver_patente(
            carpeta / "vehiculos.json", valor, tipo_esperado=tipo_efectivo
        )
        if resultado.estado in {"SIN_CANDIDATO", "CATALOGO_VACIO"}:
            # R3.2: "esta patente no está registrada en Atlas" es toda la
            # pregunta -- Atlas no conoce la entidad, así que sólo tiene
            # sentido Registrar/No registrar (regla de Javier). Una posible
            # corrección OCR contra una patente YA existente (estado
            # CORRECCION_OCR_SEGURA de resolver_patente) es un caso distinto
            # que hoy no genera ninguna decisión -- deliberadamente no se
            # mezcla aquí; quedaría para un tipo de decisión futuro y
            # específico.
            decisiones.append(crear_decision(
                tipo="VEHICULO_DESCONOCIDO", entidad="VEHICULO", campo=campo,
                valor_documental=valor, valor_normalizado=resultado.valor_resultado,
                identidad_resuelta=None, candidatos=(),
                motivos=("SIN_VEHICULO_CONFIRMADO_COMPATIBLE",),
                evidencias=({"tipo": "OCR_DOCUMENTAL", "campo": campo, "valor": valor},),
                acciones_permitidas=ACCIONES_ENTIDAD_DESCONOCIDA,
                tipo_resolucion=(
                    "INEQUIVOCO" if campo == "patente_rampla" or rampla_documental_valida
                    else "REQUIERE_CONFIRMACION_HUMANA"
                ),
                tipo_vehiculo_propuesto=(
                    "CARRO" if campo == "patente_rampla"
                    else ("TRACTO" if rampla_documental_valida else None)
                ),
                **comunes,
            ))

    cliente_final = str(datos.get("cliente", "")).strip()
    cliente_documental = str(cliente_documental_original or cliente_final).strip()
    rut_cliente = str(datos.get("RUT del cliente", "")).strip()
    cliente = _identidad_cliente_por_rut(carpeta, rut_cliente)
    rut_valido = validar_rut_chileno(rut_cliente).estado == EstadoValidacion.VALIDO
    if rut_valido:
        # `validar_rut_chileno` acepta cuerpos cortos cuyo DV cuadra por
        # azar (OCR truncado "772.000-9" de 93.772.000-9); si el catálogo
        # no puede normalizarlo, no es un RUT corroborable -- sigue por la
        # vía sin RUT (nombre contra catálogo), nunca CLIENTE_DESCONOCIDO.
        try:
            normalizar_rut_cliente(rut_cliente)
        except ValueError:
            rut_valido = False
    identidad_cliente = None
    if cliente is not None:
        identidad_cliente = {
            "entidad_id": cliente.cliente_id,
            "valor_canonico": cliente.razon_social,
            "rut": cliente.rut,
        }
        # Un RUT exacto ya conocido determina la identidad canónica. Una
        # variante documental del nombre no constituye ambigüedad humana.
    elif rut_valido and cliente_documental not in _AUSENTES:
        empresas = cargar_catalogo_json(carpeta / "empresas.json")
        empresa = buscar_empresa_por_rut(empresas, rut_cliente)
        if empresa is not None:
            # Misma regla para el catálogo legado: el nombre OCR distinto
            # no vuelve ambigua una identidad determinada por RUT exacto.
            pass
        else:
            # R3.2: cliente realmente nuevo (RUT válido, no existe en ningún
            # catálogo maestro) -- Registrar/No registrar, nada más.
            decisiones.append(crear_decision(
                tipo="CLIENTE_DESCONOCIDO", entidad="CLIENTE", campo="cliente",
                valor_documental=cliente_documental,
                valor_normalizado=normalizar_nombre_cliente(cliente_documental),
                identidad_resuelta=None, candidatos=(),
                motivos=("RUT_VALIDO_NO_EXISTE_EN_CATALOGO_MAESTRO",),
                evidencias=({"tipo": "RUT_VALIDO", "campo": "rut_cliente", "valor": rut_cliente},),
                acciones_permitidas=ACCIONES_ENTIDAD_DESCONOCIDA,
                **comunes,
            ))
    elif cliente_documental not in _AUSENTES:
        # R4.8 -- Bloque CLIENTE_CANDIDATO: sin RUT corroborable (ausente o
        # con dígito verificador inválido), Atlas no puede confirmar
        # identidad por RUT -- pero el motivo documental `CLIENTE_SIN_CORROBORAR`
        # SÍ requiere intervención humana, y silenciarlo aquí (como antes de
        # este bloque) dejaba ese motivo sin ninguna ruta accionable en
        # Revisión de Atlas -- caso real 472037/464981. Si el nombre
        # documental coincide (difuso o por alias, mismo motor ya calibrado
        # para chofer/`empresas.json`, nunca una heurística nueva) con un
        # cliente YA CONFIRMADO/ACTIVO, se presenta esa coincidencia como
        # pregunta -- nunca se autoconfirma (nombre solo, sin RUT, nunca es
        # prueba suficiente en este módulo). Si no hay ningún candidato
        # claro, se abstiene -- el motivo documental queda como revisión no
        # accionable, honesto en vez de forzar una sugerencia sin evidencia.
        try:
            clientes_confirmados = [
                c for c in CatalogoClientes(carpeta / "clientes.json").listar()
                if c.estado_calidad == EstadoCalidadCliente.CONFIRMADO.value
                and c.estado_vigencia == EstadoVigenciaCliente.ACTIVO.value
            ]
        except (OSError, ValueError):
            clientes_confirmados = []
        coincidencia = resolver_nombre_cliente_difuso(clientes_confirmados, cliente_documental)
        if coincidencia.estado in _ESTADOS_NOMBRE_SEGUROS:
            candidato = next(
                (c for c in clientes_confirmados if c.razon_social == coincidencia.valor_resultado), None,
            )
            if candidato is not None:
                identidad_candidata = {
                    "entidad_id": candidato.cliente_id,
                    "valor_canonico": candidato.razon_social,
                    "rut": candidato.rut,
                }
                decisiones.append(crear_decision(
                    tipo="CLIENTE_CANDIDATO", entidad="CLIENTE", campo="cliente",
                    valor_documental=cliente_documental,
                    valor_normalizado=normalizar_nombre_cliente(cliente_documental),
                    identidad_resuelta=identidad_candidata,
                    candidatos=(identidad_candidata,),
                    motivos=("NOMBRE_SIN_RUT_CORROBORABLE",),
                    evidencias=({
                        "tipo": "NOMBRE_" + coincidencia.estado, "campo": "cliente",
                        "valor": cliente_documental,
                    },),
                    acciones_permitidas=ACCIONES_CLIENTE_CANDIDATO,
                    **comunes,
                ))

    obra_texto = str(datos.get("obra destino", "")).strip()
    if identidad_cliente is not None:
        decisiones.extend(_decisiones_obra_para_cliente(
            carpeta=carpeta, cliente_id=cliente.cliente_id,
            cliente_razon_social=cliente.razon_social, cliente_aliases=cliente.aliases,
            obra_texto=obra_texto, despachar_a_documental=despachar_a_documental,
            comunes=comunes,
        ))
    return decisiones


def detectar_decisiones_peso_viaje_implausible(
    filas: Iterable[Mapping[str, object]], *,
    agrupaciones_transporte: Mapping[str, str] | None = None,
    pesos_viaje_confirmados: Mapping[str, int] | None = None,
) -> list[dict[str, object]]:
    """Una pregunta `PESO_VIAJE_IMPLAUSIBLE` por viaje cuyo peso total supera
    el máximo operacional (`gestor_viajes`, Bloque O3). Casos reales
    473263 (56.940 kg) y 473424 (42.868 kg): el viaje quedaba en revisión
    para siempre sin ninguna tarjeta. Se ancla al documento de mayor peso.

    Se abstiene cuando el mismo número de guía aparece en más de un
    documento del viaje: la suma infla un duplicado (caso 472238), no es
    una pregunta de peso para Javier."""
    from atlas_core.credibilidad_campos import UMBRAL_MAXIMO_PESO_TOTAL_VIAJE_KG
    from atlas_core.gestor_viajes import MotivoRevision, _peso_kg_numerico, agrupar_viajes

    viajes, _ = agrupar_viajes(
        filas, guias_revision_humana=(), agrupaciones_transporte=agrupaciones_transporte,
        pesos_viaje_confirmados=pesos_viaje_confirmados,
    )
    decisiones: list[dict[str, object]] = []
    for viaje in viajes:
        if MotivoRevision.PESO_TOTAL_VIAJE_IMPLAUSIBLE not in viaje.motivos_revision:
            continue
        guias = [str(d.numero_guia).strip() for d in viaje.documentos]
        if len(guias) != len(set(guias)):
            continue
        pesos = [(_peso_kg_numerico(d.peso_kg) or 0, d) for d in viaje.documentos]
        peso_total = sum(p for p, _ in pesos)
        _, ancla = max(pesos, key=lambda par: par[0])
        decisiones.append(crear_decision(
            tipo="PESO_VIAJE_IMPLAUSIBLE", entidad="PESO", archivo=ancla.archivo,
            numero_guia=ancla.numero_guia, numero_transporte=viaje.numero_transporte,
            campo="peso_kg", valor_documental=str(ancla.peso_kg), valor_normalizado=str(peso_total),
            identidad_resuelta=None, candidatos=(), motivos=("PESO_TOTAL_VIAJE_IMPLAUSIBLE",),
            evidencias=[{
                "tipo": "PESO_TOTAL_VIAJE", "peso_total_viaje_kg": peso_total,
                "documentos": [{"numero_guia": d.numero_guia, "archivo": d.archivo, "peso_kg": str(d.peso_kg)}
                               for _, d in pesos],
            }],
            acciones_permitidas=ACCIONES_PESO_VIAJE_IMPLAUSIBLE,
            contexto={"peso_total_viaje_kg": peso_total,
                      "umbral_maximo_viaje_kg": int(UMBRAL_MAXIMO_PESO_TOTAL_VIAJE_KG)},
        ))
    return decisiones


def detectar_decisiones_peso_no_disponible(
    filas: Iterable[Mapping[str, str]],
) -> list[dict[str, object]]:
    """Una pregunta `PESO_NO_DISPONIBLE` por guía procesada sin peso
    numérico (caso real 483526), sólo si se ingresó desde
    `INGESTA_DESDE_TARJETAS_CAMPO_AUSENTE`. Nunca propone un valor: el
    humano lo lee en la foto y lo corrige con B1 en la tarjeta. Al quedar
    corregido (dataset protegido por el ledger) deja de detectarse."""
    from atlas_core.gestor_viajes import _peso_kg_numerico

    decisiones: list[dict[str, object]] = []
    for fila in filas:
        guia = str(fila.get("numero_guia", "")).strip()
        peso = str(fila.get("peso_kg", "")).strip()
        if (str(fila.get("estado_procesamiento", "")).strip() != "OK" or not guia.isdigit()
                or _peso_kg_numerico(peso) is not None or not _ingresada_desde_tarjetas_campo_ausente(fila)):
            continue
        decisiones.append(crear_decision(
            tipo="PESO_NO_DISPONIBLE", entidad="PESO", archivo=str(fila.get("archivo", "")),
            numero_guia=guia, numero_transporte=str(fila.get("numero_transporte", "")),
            campo="peso_kg", valor_documental=peso, valor_normalizado="",
            identidad_resuelta=None, candidatos=(), motivos=("PESO_NO_DISPONIBLE",),
            evidencias=[{"tipo": "PESO_DOCUMENTAL_NO_LEIDO", "peso_kg": peso}],
            acciones_permitidas=ACCIONES_PESO_NO_DISPONIBLE,
        ))
    return decisiones


def detectar_decision_origen_no_confirmado(
    *, archivo: str, fila: Mapping[str, str], plantas: Iterable[Planta],
) -> dict[str, object] | None:
    """Bloque ORIGEN D1: genera una pregunta `ORIGEN_NO_CONFIRMADO` para UN
    documento YA PROCESADO cuya planta de origen quedó sin determinar --
    SÓLO cuando existe evidencia GPS real y suficiente para formular una
    sugerencia útil. Opera exclusivamente sobre columnas YA PERSISTIDAS en
    el dataset (`fila`) y el catálogo de plantas -- nunca OCR, nunca red,
    nunca vuelve a consultar telemetría.

    Se abstiene (devuelve `None`, no genera ninguna pregunta) en dos
    familias de caso, deliberadamente:
    - el documento YA tiene origen (`planta_origen_id` presente) -- nada
      que preguntar;
    - la evidencia GPS es demasiado escasa para ofrecer siquiera un
      candidato razonable (p. ej. `SIN_HISTORICO`, `NINGUN_PUNTO_DENTRO_DE_GEOCERCA`
      sin ninguna coordenada de estadía, o cualquier motivo no reconocido)
      -- caso real 464479/464529: 1 solo trip/5 puntos GPS ese día, sin
      relación con ninguna planta. Preguntarle a Javier sin nada que
      mostrarle sería la misma adivinanza que se le prohíbe a Atlas, sólo
      que delegada a un humano sin necesidad.

    Reconoce dos formas de evidencia YA CALCULADA por el pipeline
    existente (nunca inventa un cálculo nuevo):
    1. `motivo_origen_gps` empieza con `CONFLICTO_REAL_EN_VENTANA` (Fase D
       de `resolver_planta_origen_gps`) -- ya trae, en el propio texto,
       cada planta candidata con su `score`/`solape` ya calculados; se
       parsean tal cual, sin recalcular nada. Caso real: 464730 (AZA
       COLINA Y AZA RENCA, ambas con evidencia real).
    2. `motivo_origen_gps` empieza con `DETENCION_REAL_FUERA_DE_TODA_GEOCERCA`
       (Fase K) -- ya trae la coordenada de la detención real
       (`latitud_estadia_gps`/`longitud_estadia_gps`) y su duración. Se
       ofrece como candidata cualquier planta CONFIRMADA+ACTIVA dentro de
       `RADIO_CANDIDATO_ORIGEN_SUGERIDO_KM`. Casos reales: 464717, 464892
       (ambos AZA COLINA, con evidencia real aunque por debajo del umbral
       de resolución automática).

    Bloque CIERRE DE ESTADOS NO TERMINALES (caso real 472477) -- opera
    también sobre `estado_ruta` VACÍO, no sólo `ORIGEN_NO_DETERMINADO`:
    un documento cuyo destino se resolvió recién (p. ej. vía
    `REGISTRAR_DIRECCION`) nunca llegó a intentar ruta mientras el
    destino faltaba, así que `estado_ruta` sigue en blanco -- "nunca se
    intentó" no es menos elegible que "se intentó y no se pudo
    determinar" para esta misma pregunta; ambos casos comparten
    exactamente la misma evidencia de origen (`motivo_origen_gps`) y las
    mismas guardas de abstención de arriba. Sin esto, un conflicto GPS
    real entre dos plantas conocidas (472477: AZA_COLINA/AZA_RENCA, con
    evidencia agotada por completo -- sin convergencia de vecinos, sin
    categoría determinable, material irrecuperable) quedaba invisible
    para siempre: `REQUIERE_REPROCESAMIENTO` sin ninguna acción técnica
    pendiente real es, en los hechos, una ambigüedad humana disfrazada
    de pendiente técnico."""
    if str(fila.get("estado_ruta", "")).strip() not in ("", "ORIGEN_NO_DETERMINADO"):
        return None
    if str(fila.get("planta_origen_id", "")).strip():
        return None  # ya tiene origen -- nada que preguntar

    plantas_activas = [
        p for p in plantas
        if getattr(p, "estado_calidad", "") == "CONFIRMADA" and getattr(p, "estado_vigencia", "") == "ACTIVA"
    ]

    # Bloque ORIGEN OPERACIONAL V2 -- contradicción real entre Mobile y
    # documento que ninguna regla de compatibilidad configurada pudo
    # desempatar (`atlas_core.rutas.origen_evidencia.
    # fusionar_evidencia_origen`, persistido en `motivo_ruta` -- nunca en
    # `motivo_origen_gps`, que es exclusivo de telemetría). Se revisa
    # ANTES que la evidencia GPS: son fuentes de motivo distintas, nunca
    # se mezclan.
    motivo_ruta = str(fila.get("motivo_ruta", "")).strip()
    if motivo_ruta.startswith(MOTIVO_CONTRADICCION_OPERACIONAL) or motivo_ruta == MOTIVO_ENCABEZADO_NO_CONFIABLE:
        candidatos_contradiccion: list[dict[str, object]] = []
        hubo_senal = motivo_ruta == MOTIVO_ENCABEZADO_NO_CONFIABLE
        for fuente, nombre_token, veredicto in _PATRON_CONTRADICCION_ORIGEN.findall(motivo_ruta):
            nombre_normalizado = nombre_token.replace("_", " ").strip().upper()
            planta = next((p for p in plantas_activas if p.nombre.strip().upper() == nombre_normalizado), None)
            if planta is None:
                continue
            hubo_senal = True
            if veredicto == "INCOMPATIBLE":
                # Bloque CORRECCIÓN ESTRUCTURAL DE ORIGEN DOCUMENTAL AZA --
                # una planta que la propia regla de compatibilidad ya
                # marcó incompatible con la categoría documental NUNCA
                # puede aparecer como "planta sugerida": mostrarla
                # induciría a confirmar exactamente lo que Atlas ya
                # determinó implausible (caso real 472648: "AZA RENCA"
                # aparecía como candidato pese a que la propia regla ya
                # la había descartado). La señal queda igual registrada en
                # `evidencias` para trazabilidad -- nunca como candidato
                # accionable con "Confirmar planta sugerida".
                continue
            candidatos_contradiccion.append({
                "planta_id": planta.planta_id, "planta_nombre": planta.nombre,
                "evidencia_resumen": f"fuente={fuente.lower()}, compatibilidad con la regla configurada={veredicto.lower()}",
            })
        if not hubo_senal:
            return None
        documento_contradiccion = fila.get("numero_guia", ""), fila.get("numero_transporte", "")
        return crear_decision(
            tipo="ORIGEN_NO_CONFIRMADO", entidad="ORIGEN", archivo=str(archivo),
            numero_guia=str(documento_contradiccion[0]), numero_transporte=str(documento_contradiccion[1]),
            campo="planta_origen", valor_documental="",
            valor_normalizado="", identidad_resuelta=None,
            candidatos=candidatos_contradiccion, motivos=[motivo_ruta.split("[", 1)[0] or motivo_ruta],
            evidencias=[{
                "tipo": motivo_ruta.split("[", 1)[0] or motivo_ruta, "motivo_ruta": motivo_ruta,
                "tipo_carga": str(fila.get("tipo_carga", "")),
            }],
            acciones_permitidas=ACCIONES_ORIGEN_NO_CONFIRMADO,
        )

    motivo_origen_gps = str(fila.get("motivo_origen_gps", "")).strip()
    candidatos: list[dict[str, object]] = []
    motivo_decision = ""

    # Bloque FIX GPS ORIGEN: CALIDAD ABSOLUTA -- `resolver_planta_origen_
    # gps` puede descartar TODOS sus candidatos por falta de solape real
    # con la ventana documental (caso real 472224: único candidato con
    # score=0.0/solape=0.0%; también un caso degenerado donde ambos
    # candidatos quedan igual de descartados, ver `_MOTIVO_RUTA_BASE_
    # SEPARADORES`/test). Nunca se sugiere una planta ya descartada por
    # falta de evidencia real -- `candidatos` queda vacío a propósito
    # (mismo criterio que MOTIVO_ENCABEZADO_NO_CONFIABLE arriba), pero
    # la señal es real y sigue mereciendo una pregunta neutral, así que
    # se bypasea el `if not candidatos: return None` genérico de las
    # otras dos ramas GPS con este flag.
    hubo_senal_sin_solape = motivo_origen_gps.startswith("EVIDENCIA_GEOCERCA_SIN_SOLAPE_SUFICIENTE")
    if hubo_senal_sin_solape:
        motivo_decision = "ORIGEN_GPS_SIN_SOLAPE_SUFICIENTE"
    elif motivo_origen_gps.startswith("CONFLICTO_REAL_EN_VENTANA"):
        motivo_decision = "ORIGEN_GPS_CONFLICTO"
        for nombre_token, score, solape in _PATRON_CONFLICTO_ORIGEN.findall(motivo_origen_gps):
            nombre_normalizado = nombre_token.replace("_", " ").strip().upper()
            planta = next(
                (p for p in plantas_activas if p.nombre.strip().upper() == nombre_normalizado), None,
            )
            if planta is None:
                continue
            candidatos.append({
                "planta_id": planta.planta_id, "planta_nombre": planta.nombre,
                "evidencia_resumen": f"score={score}, solape con la ventana documental={solape}%",
            })
    elif motivo_origen_gps.startswith("DETENCION_REAL_FUERA_DE_TODA_GEOCERCA"):
        motivo_decision = "ORIGEN_GPS_ESTADIA_SIN_PLANTA"
        try:
            lat = float(fila.get("latitud_estadia_gps", ""))
            lon = float(fila.get("longitud_estadia_gps", ""))
        except (TypeError, ValueError):
            return None
        duracion = str(fila.get("duracion_estadia_gps_min", "")).strip()
        punto = Coordenadas(lon, lat)
        cercanas: list[tuple[float, Planta]] = []
        for planta in plantas_activas:
            coordenada_planta = coordenada_ruteo_planta(planta)
            if coordenada_planta is None:
                continue
            distancia = distancia_km_haversine(punto, coordenada_planta)
            if distancia <= RADIO_CANDIDATO_ORIGEN_SUGERIDO_KM:
                cercanas.append((distancia, planta))
        cercanas.sort(key=lambda par: par[0])
        for distancia, planta in cercanas:
            candidatos.append({
                "planta_id": planta.planta_id, "planta_nombre": planta.nombre,
                "evidencia_resumen": (
                    f"detención real de {duracion} min, a {round(distancia, 1)} km de esta planta"
                ),
            })
    else:
        return None  # otro motivo (SIN_HISTORICO, NINGUN_PUNTO_DENTRO_DE_GEOCERCA, etc.) -- evidencia insuficiente

    if not candidatos and not hubo_senal_sin_solape:
        return None

    documento = fila.get("numero_guia", ""), fila.get("numero_transporte", "")
    evidencias = [{
        "tipo": "GPS_ORIGEN",
        "motivo_origen_gps": motivo_origen_gps,
        "estado_telemetria": str(fila.get("estado_telemetria", "")),
        "evidencia_telemetria": str(fila.get("evidencia_telemetria", "")),
        "duracion_estadia_gps_min": str(fila.get("duracion_estadia_gps_min", "")),
    }]
    return crear_decision(
        tipo="ORIGEN_NO_CONFIRMADO", entidad="ORIGEN", archivo=str(archivo),
        numero_guia=str(documento[0]), numero_transporte=str(documento[1]),
        campo="planta_origen", valor_documental="",
        valor_normalizado="", identidad_resuelta=None,
        candidatos=candidatos, motivos=[motivo_decision],
        evidencias=evidencias, acciones_permitidas=ACCIONES_ORIGEN_NO_CONFIRMADO,
    )


def decision_destino_para_obra_registrada(
    *, obra, cliente_id: str, cliente_canonico: str, destino_documental: str,
    documento: Mapping[str, object] | None, catalogo_obras: CatalogoObrasDestinos,
) -> dict[str, object] | None:
    """R3.4.2: cierra el ciclo OBRA_DESCONOCIDA -> DESTINO_SIN_CONFIRMAR.

    Cuando `detectar_decisiones_documento` emitió OBRA_DESCONOCIDA, la obra
    todavía no existía -- por eso no pudo generar también la pregunta de
    destino (ese bloque exige `obras` no vacío). Una vez que la obra queda
    registrada (`obra` ya resuelta, con `obra_id`), esta función reconstruye
    exactamente esa pregunta pendiente, usando SÓLO datos ya observados y
    persistidos (`destino_documental`, capturado en el `contexto` de la
    decisión original en el momento del procesamiento) -- sin OCR, sin volver
    a leer el documento ni el dataset.

    CASO A -- destino ya corroborable: si la relación obra<->destino global
    ya puede resolverse sin decisión adicional (p.ej. la obra resultó
    coincidir por nombre con una obra ya CONFIRMADA con una única relación
    CONFIRMADA), se abstiene -- no hay pregunta redundante que hacer.

    CASO B -- confirmación humana: si hay destino documental, genera la
    decisión DESTINO_SIN_CONFIRMAR (idéntica en forma a la que habría
    emitido `detectar_decisiones_documento` si la obra ya hubiera existido).

    CASO C -- información insuficiente: si no hay destino documental
    capturado (ausente, o decisión persistida antes de este cambio y por
    tanto sin el campo), se abstiene -- nunca inventa un destino que el
    documento no trajo.
    """
    try:
        if catalogo_obras.resolver_obra_destino_confirmada_global(
            nombre_obra=obra.nombre_canonico
        ) is not None:
            return None  # CASO A: ya corroborada, nada que preguntar
    except (OSError, ValueError):
        pass
    destino_texto = str(destino_documental or "").strip()
    if destino_texto in _AUSENTES:
        return None  # CASO C: sin destino documental, no se inventa nada
    comunes = {
        "archivo": str((documento or {}).get("archivo", "")),
        "numero_guia": str((documento or {}).get("numero_guia", "")),
        "numero_transporte": str((documento or {}).get("numero_transporte", "")),
    }
    return crear_decision(
        tipo="DESTINO_SIN_CONFIRMAR", entidad="RELACION_OBRA_DESTINO",
        campo="destino_entrega", valor_documental=destino_texto,
        valor_normalizado=normalizar_nombre_destino(destino_texto),
        identidad_resuelta={"entidad_id": obra.obra_id, "valor_canonico": obra.nombre_canonico},
        candidatos=(), motivos=("OBRA_SIN_RELACION_CONFIRMADA_UNICA",),
        evidencias=({"tipo": "OBRA_IDENTIFICADA", "entidad_id": obra.obra_id},),
        acciones_permitidas=ACCIONES_DESTINO_SIN_CONFIRMAR,
        contexto={
            "cliente_id": cliente_id, "cliente_canonico": cliente_canonico,
            "obra_id": obra.obra_id, "obra_canonica": obra.nombre_canonico,
            "destino_documental": destino_texto,
        },
        **comunes,
    )


def _firma_regenerar_decisiones_persistidas(
    *, decisiones: Iterable[Mapping[str, object]], carpeta_catalogos: str | Path,
    ids_resueltos: Iterable[str], ruta_dataset: str | Path | None,
) -> tuple[object, ...]:
    """Bloque P0 MEMOIZACIÓN -- huella de los ÚNICOS insumos de los que
    depende el resultado de `regenerar_decisiones_persistidas` (identidad
    de las decisiones de entrada, contenido real de los catálogos
    consultados, contenido real del dataset si se entregó, e
    `ids_resueltos`). Dos llamadas con la MISMA huella producen,
    determinísticamente, el MISMO resultado -- la función es de lectura
    pura (nunca escribe nada) sobre esos mismos insumos."""
    ids_decisiones = tuple(sorted(str(d.get("decision_id", "")) for d in decisiones))
    carpeta = Path(carpeta_catalogos)
    nombres_catalogo = ("clientes.json", "choferes.json", "vehiculos.json", "obras_destinos.json", "destinos_maestros.json")
    hashes_catalogos = tuple(
        _sha256(carpeta / nombre) if (carpeta / nombre).is_file() else None
        for nombre in nombres_catalogo
    )
    hash_dataset = None
    if ruta_dataset is not None:
        ruta_dataset_path = Path(ruta_dataset)
        if ruta_dataset_path.is_file():
            hash_dataset = _sha256(ruta_dataset_path)
    return (ids_decisiones, hashes_catalogos, hash_dataset, tuple(sorted(str(i) for i in ids_resueltos)))


_PATRON_ARCHIVO_MOBILE = re.compile(r"^mobile/[^/]+/([^/]+)$")


def _fila_mobile_unica_para_decision(
    documento: Mapping[str, object], filas_mobile_por_nombre: Mapping[str, list[dict[str, str]]],
) -> dict[str, str] | None:
    """Caso real 475036 -- una decisión detectada sobre un envío Mobile puede
    persistir sólo el nombre corto de la foto (``"original.jpg"``) mientras
    la fila documental usa la identidad completa ``mobile/<envio_id>/
    original.jpg``. El nombre corto se repite entre envíos, así que nunca
    basta por sí solo: la fila debe coincidir además en ``numero_guia``
    (y en ``numero_transporte`` cuando la decisión lo trae) y ser ÚNICA.
    Ante cero o varias coincidencias se abstiene (``None``)."""
    archivo = str(documento.get("archivo", "")).strip()
    guia = str(documento.get("numero_guia", "")).strip()
    if not archivo or "/" in archivo or "\\" in archivo or guia in _AUSENTES:
        return None
    transporte = str(documento.get("numero_transporte", "")).strip()
    coincidentes = [
        fila for fila in filas_mobile_por_nombre.get(archivo, ())
        if str(fila.get("numero_guia", "")).strip() == guia
        and (transporte in _AUSENTES or str(fila.get("numero_transporte", "")).strip() == transporte)
    ]
    return coincidentes[0] if len(coincidentes) == 1 else None


_GUIAS_SIN_NUMERO = {"", "No encontrado", "REVISAR", "Ilegible"}
_CACHE_IDENTIDAD: dict[str, tuple[tuple[int, int], object]] = {}


def _leer_memoizado(ruta: Path, leer):
    """Una lectura por versión del archivo (mtime, tamaño); ausente => None."""
    try:
        info = ruta.stat()
    except OSError:
        return None
    firma = (info.st_mtime_ns, info.st_size)
    previo = _CACHE_IDENTIDAD.get(str(ruta))
    if previo is None or previo[0] != firma:
        previo = (firma, leer(ruta))
        _CACHE_IDENTIDAD[str(ruta)] = previo
    return previo[1]


def _filas_identidad(ruta: Path) -> list[tuple[str, str, str]]:
    csv.field_size_limit(max(csv.field_size_limit(), 10 ** 8))
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        return [(str(f.get("archivo", "")), str(f.get("numero_guia", "")).strip(),
                 str(f.get("numero_transporte", "")).strip()) for f in csv.DictReader(archivo, delimiter=";")]


def _claves_resueltas(ruta: Path) -> set[tuple[str, str, str, str]]:
    try:
        aplicaciones = json.loads(ruta.read_text(encoding="utf-8")).get("aplicaciones", [])
    except (OSError, ValueError):
        return set()
    return {(str(a.get("tipo", "")), str(a.get("campo", "")), str(a.get("valor_documental", "")),
             str((a.get("documento") or {}).get("archivo", ""))) for a in aplicaciones if isinstance(a, Mapping)}


def reidentificar_documento(decision: Mapping[str, object], documento: Mapping[str, str]) -> dict[str, object]:
    """La misma pregunta con la identidad documental vigente (`decision_id` recalculado)."""
    nueva = {**decision, "documento": {**(decision.get("documento") or {}), **documento}}
    nueva["decision_id"] = _decision_id(
        tipo=str(nueva.get("tipo", "")), documento=nueva["documento"], campo=str(nueva.get("campo", "")),
        valor_documental=str(nueva.get("valor_documental", "")),
        evidencias=[dict(e) for e in nueva.get("evidencias") or []],
    )
    return nueva


def normalizar_identidad_documental(
    decisiones: Iterable[Mapping[str, object]], *, ruta_dataset: str | Path,
) -> list[dict[str, object]]:
    """Alinea la identidad de cada tarjeta con la fila vigente del dataset:
    - Mobile publicaba el nombre base ("original.jpg") en vez de
      `mobile/<envío>/<foto>` (caso 482816): se re-identifica cuando guía y
      transporte apuntan a UNA sola fila con ese nombre.
    - La guía se recuperó después de publicar la tarjeta (caso 483169,
      "No encontrado" -> número): se re-identifica con el número vigente.
    Si la pregunta re-identificada ya existe en la bandeja o ya fue resuelta
    en el ledger, la tarjeta antigua se retira (nunca se vuelve a preguntar)."""
    decisiones = [dict(d) for d in decisiones]
    ruta = Path(ruta_dataset)
    filas = _leer_memoizado(ruta, _filas_identidad)
    if not filas:
        return decisiones
    por_archivo = {archivo: (guia, transporte) for archivo, guia, transporte in filas}
    cambios: dict[int, dict[str, object]] = {}
    for indice, decision in enumerate(decisiones):
        doc = decision.get("documento") or {}
        archivo = str(doc.get("archivo", ""))
        guia, transporte = str(doc.get("numero_guia", "")).strip(), str(doc.get("numero_transporte", "")).strip()
        if archivo in por_archivo:
            guia_vigente, transporte_vigente = por_archivo[archivo]
            if (guia in _GUIAS_SIN_NUMERO and guia_vigente not in _GUIAS_SIN_NUMERO
                    and transporte == transporte_vigente):
                cambios[indice] = reidentificar_documento(decision, {"numero_guia": guia_vigente})
        elif archivo and "/" not in archivo and guia not in _GUIAS_SIN_NUMERO:
            filas_mobile = [a for a, g, t in filas if a.endswith("/" + archivo) and g == guia and t == transporte]
            if len(filas_mobile) == 1:
                cambios[indice] = reidentificar_documento(decision, {"archivo": filas_mobile[0]})
    if not cambios:
        return decisiones

    def clave(d: Mapping[str, object]) -> tuple[str, str, str, str]:
        return (str(d.get("tipo", "")), str(d.get("campo", "")), str(d.get("valor_documental", "")),
                str((d.get("documento") or {}).get("archivo", "")))

    vigentes = {clave(d) for i, d in enumerate(decisiones) if i not in cambios}
    resueltas = _leer_memoizado(ruta.parent / "decisiones_aplicadas.json", _claves_resueltas) or set()
    salida = []
    for indice, decision in enumerate(decisiones):
        nueva = cambios.get(indice)
        if nueva is None:
            salida.append(decision)
        elif clave(nueva) not in vigentes and clave(nueva) not in resueltas:
            vigentes.add(clave(nueva))
            salida.append(nueva)
    return salida


def _reenvio_mobile_no_promovido(raiz: Path, archivo: str) -> tuple[str, str, str] | None:
    """`(archivo_canonico, guia, transporte)` si `envio.json` acredita que
    `archivo` (`mobile/<envío>/<foto>`) es un reenvío NO promovido de un
    documento que ya existía; `None` ante cualquier duda."""
    partes = archivo.split("/")
    if len(partes) != 3 or partes[0] != "mobile" or not partes[1] or not partes[2]:
        return None
    try:
        registro = json.loads(
            (raiz / "operacion" / "mobile" / "envios" / partes[1] / "envio.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(registro, Mapping):
        return None
    asociacion = registro.get("resultado_asociacion") or {}
    relectura = registro.get("relectura_documento") or {}
    datos = registro.get("datos_ocr") or {}
    if not (isinstance(asociacion, Mapping) and isinstance(relectura, Mapping) and isinstance(datos, Mapping)):
        return None
    if (str(registro.get("envio_id", "")) != partes[1] or str(registro.get("foto_original", "")) != partes[2]
            or str(registro.get("archivo_dataset", "")).strip()
            or asociacion.get("documento_ya_existe") is not True or relectura.get("promovida") is not False):
        return None
    canonico = str(relectura.get("archivo_canonico", "")).strip()
    if not canonico or canonico == archivo:
        return None
    return canonico, str(datos.get("numero_guia", "")).strip(), str(datos.get("numero_transporte", "")).strip()


def retirar_decisiones_reenvio_mobile_huerfanas(
    decisiones: Iterable[Mapping[str, object]], *, ruta_dataset: str | Path,
) -> list[dict[str, object]]:
    """Retira las tarjetas de un reenvío Mobile NO promovido (caso real
    484396/0000369573, envío 5dd077a0): esa lectura no tiene fila propia, así
    que ninguna corrección de la fila canónica las alcanza y quedaban en
    Revisión de Atlas para siempre. Sólo retira con prueba inequívoca:
    - el `archivo` de la tarjeta (`mobile/<envío>/<foto>`) no es fila del dataset;
    - su `envio.json` acredita reenvío de documento existente, sin fila
      propia (`archivo_dataset` vacío) y relectura `promovida: False`;
    - el `archivo_canonico` de esa relectura es exactamente UNA fila vigente
      con la misma guía y transporte que la tarjeta y que la lectura.
    Cualquier otra tarjeta (sin envío legible, otra guía, canónica ausente o
    ambigua) se conserva tal cual. Nunca toca el ledger de decisiones aplicadas."""
    decisiones = [dict(d) for d in decisiones]
    ruta = Path(ruta_dataset)
    raiz = raiz_desde_actual(ruta.parent)
    filas = _leer_memoizado(ruta, _filas_identidad) if raiz is not None else None
    if not filas:
        return decisiones
    por_archivo: dict[str, list[tuple[str, str]]] = {}
    for archivo_fila, guia_fila, transporte_fila in filas:
        por_archivo.setdefault(archivo_fila, []).append((guia_fila, transporte_fila))
    salida: list[dict[str, object]] = []
    for decision in decisiones:
        doc = decision.get("documento") or {}
        archivo = str(doc.get("archivo", "")).strip() if isinstance(doc, Mapping) else ""
        if archivo.startswith("mobile/") and archivo not in por_archivo:
            reenvio = _reenvio_mobile_no_promovido(raiz, archivo)
            if reenvio is not None:
                canonico, guia_leida, transporte_leido = reenvio
                guia = str(doc.get("numero_guia", "")).strip()
                transporte = str(doc.get("numero_transporte", "")).strip()
                if (guia not in _GUIAS_SIN_NUMERO and transporte not in _GUIAS_SIN_NUMERO
                        and por_archivo.get(canonico) == [(guia, transporte)]
                        and (guia_leida, transporte_leido) == (guia, transporte)):
                    continue
        salida.append(decision)
    return salida


from atlas_core.medicion_etapas import en_etapa as _en_etapa  # P0 14/12: sólo mide (sin efecto fuera de medir())
@_en_etapa('revalidacion.bandeja_decisiones')
def regenerar_decisiones_persistidas(
    *, decisiones: Iterable[Mapping[str, object]], carpeta_catalogos: str | Path,
    ids_resueltos: Iterable[str] = (), ruta_dataset: str | Path | None = None,
    cache_memoizacion: dict[tuple[object, ...], list[dict[str, object]]] | None = None,
) -> list[dict[str, object]]:
    """Ver `_regenerar_decisiones_persistidas`. Cuarentena EN_INVESTIGACION
    (`atlas_core.investigacion_documental`): las decisiones de un documento
    en cuarentena activa nunca entran ni salen de la regeneración -- ni las
    persistidas ni las que los detectores internos vuelvan a producir."""
    decisiones = list(decisiones)
    if ruta_dataset is not None:
        decisiones = normalizar_identidad_documental(decisiones, ruta_dataset=ruta_dataset)
    guias = guias_en_alcance(ruta_dataset) if ruta_dataset is not None else None
    if guias is not None:
        # P-036 fase 2: una discrepancia entre guías está en alcance si lo está
        # cualquiera de sus guías (corregir 482264 re-evalúa la de 482263).
        from atlas_core.visibilidad_documentos import ampliar_alcance
        guias = ampliar_alcance(guias, decisiones)
    ajenas = []
    if guias is not None:
        ajenas = [d for d in decisiones if str((d.get('documento') or {}).get('numero_guia','')).strip() not in guias]
        decisiones = [d for d in decisiones if str((d.get('documento') or {}).get('numero_guia','')).strip() in guias]
    if ruta_dataset is not None:
        decisiones = retirar_decisiones_reenvio_mobile_huerfanas(decisiones, ruta_dataset=ruta_dataset)
    archivos = (
        archivos_en_investigacion(raiz_desde_actual(Path(ruta_dataset).parent))
        if ruta_dataset is not None else frozenset()
    )
    resultado = _regenerar_decisiones_persistidas(
        decisiones=excluir_decisiones_en_investigacion(decisiones, archivos),
        carpeta_catalogos=carpeta_catalogos, ids_resueltos=ids_resueltos,
        ruta_dataset=ruta_dataset, cache_memoizacion=cache_memoizacion,
    )
    resultado = excluir_decisiones_en_investigacion(resultado, archivos) if archivos else resultado
    if ruta_dataset is not None:
        from atlas_core.convergencia_destino_confirmado import retirar_decisiones_destino_convergente
        resultado = retirar_decisiones_destino_convergente(
            resultado, ruta_dataset=ruta_dataset, carpeta_catalogos=carpeta_catalogos,
        )
        # El destino operacional confirmado resuelve solo la tarjeta de destino
        # de ese documento; no oculta otras revisiones de la misma guia.
        from atlas_core.destino_operacional import retirar_decisiones_destino_operacional
        resultado = retirar_decisiones_destino_operacional(
            resultado, ruta_ledger=Path(ruta_dataset).parent / "decisiones_aplicadas.json")
        # La identidad humana no responde una revision de la ruta. Se reconstruye
        # desde el estado efectivo y se retira cuando hay una ruta valida.
        resultado = [d for d in resultado if not (d.get("contexto") or {}).get("revision_ruta_destino_confirmado")]
        resultado.extend(_revisiones_ruta_destino_confirmado(
            ruta_dataset=Path(ruta_dataset), archivos_excluidos=archivos, guias_alcance=guias,
            carpeta_catalogos=carpeta_catalogos))
        # P-026: un documento sin lectura (ERROR o sin folio) siempre tiene su
        # tarjeta, reconstruida desde el dataset en cada regeneración: ninguna
        # regeneración posterior la pierde y se retira sola cuando la fila se
        # identifica o se marca SUPERADO. Con alcance por guías se conservan
        # las existentes (van en `ajenas`: no tienen folio en alcance).
        if guias is None:
            from atlas_core import documentos_sin_lectura as _dsl
            resultado = [d for d in resultado if d.get("tipo") != _dsl.TIPO_DECISION]
            resultado.extend(_dsl.detectar_decisiones_dataset(Path(ruta_dataset), archivos_excluidos=archivos))
        # P0 18/12 (494023): una guía vigente sin transporte confiable, o con
        # una lectura que contradice a su correlativa, siempre tiene tarjeta,
        # reconstruida desde el dataset (en alcance, o todas sin alcance).
        from atlas_core.visibilidad_documentos import completar_regeneracion
        resultado = completar_regeneracion(
            resultado, ruta_dataset=Path(ruta_dataset), guias=guias, archivos_excluidos=archivos, ajenas=ajenas)
        # Chofer operacional ya fijado por un humano para el documento: la
        # tarjeta de chofer no vuelve aunque una relectura la regenere.
        from atlas_core.chofer_operacional import retirar_decisiones_chofer_operacional
        resultado = retirar_decisiones_chofer_operacional(
            resultado, ruta_ledger=Path(ruta_dataset).parent / "decisiones_aplicadas.json",
        )
        # Patente impresa distinta ya resuelta (error documental AZA
        # confirmado o asignación vigente única): sin tarjeta repetitiva.
        if any(d.get("tipo") == "VEHICULO_DESCONOCIDO" for d in resultado):
            from atlas_core.equipo_operacional import (
                ResolutorEquipoOperacional, retirar_decisiones_vehiculo_resueltas,
            )
            try:
                with Path(ruta_dataset).open(encoding="utf-8-sig", newline="") as archivo:
                    filas_por_archivo = {str(f.get("archivo", "")).strip(): f
                                         for f in csv.DictReader(archivo, delimiter=";")}
            except OSError:
                filas_por_archivo = {}
            resultado = retirar_decisiones_vehiculo_resueltas(
                resultado, filas_por_archivo=filas_por_archivo,
                resolutor=ResolutorEquipoOperacional(
                    carpeta_catalogos=carpeta_catalogos,
                    ruta_ledger=Path(ruta_dataset).parent / "decisiones_aplicadas.json"),
            )
    return ajenas + resultado if guias is not None else resultado


def _revisiones_ruta_destino_confirmado(*, ruta_dataset: Path, archivos_excluidos, guias_alcance,
                                        carpeta_catalogos=None):
    """Revision de ruta separada de la confirmacion humana del destino."""
    from atlas_core.destino_operacional import (
        archivos_con_destino_decidido, destino_vigente, proyectar_destino,
        ruta_de_planta_actual, ruta_valida,
    )
    from atlas_core.recalculo_ruta_planta import ruta_operacional_recalculada
    try:
        ledger = json.loads((ruta_dataset.parent / "decisiones_aplicadas.json").read_text(encoding="utf-8-sig"))
        csv.field_size_limit(max(csv.field_size_limit(), 100_000_000))
        with ruta_dataset.open(encoding="utf-8-sig", newline="") as archivo:
            filas = list(csv.DictReader(archivo, delimiter=";"))
    except (OSError, ValueError, UnicodeError, csv.Error):
        return []
    if not isinstance(ledger, dict) or not isinstance(ledger.get("aplicaciones"), list):
        return []
    resultado = []
    vistas = set()
    archivos_decididos = archivos_con_destino_decidido(ledger)
    for fila in filas:
        archivo = str(fila.get("archivo") or "").strip()
        guia = str(fila.get("numero_guia") or "").strip()
        identidad = (archivo, guia)
        if (not archivo or not guia or archivo not in archivos_decididos or identidad in vistas
                or archivo in archivos_excluidos or (guias_alcance is not None and guia not in guias_alcance)):
            continue
        vistas.add(identidad)
        vigente = destino_vigente(fila, ledger, archivos_con_decision=archivos_decididos)
        if not vigente:
            continue
        efectiva = proyectar_destino(fila, ledger, archivos_con_decision=archivos_decididos)
        if efectiva.get("estado_ruta") == "RUTA_CALCULADA" and str(efectiva.get("distancia_km") or "").strip():
            continue
        ruta = vigente.get("ruta") if isinstance(vigente.get("ruta"), Mapping) else {}
        recalculada = ruta_operacional_recalculada(fila, decision_id=vigente["decision_id"], direccion=vigente["direccion"], comuna=vigente["comuna"])
        if (not vigente["conservar"] and ruta_de_planta_actual(recalculada, fila, origen_corregido_despues=vigente["origen_corregido_despues"])
                and (ruta_valida(recalculada, vigente["comuna"]) or str(recalculada.get("planta_origen_id") or "").strip())):
            ruta = recalculada
        elif vigente["origen_corregido_despues"] or (not vigente["conservar"] and not ruta_de_planta_actual(
                ruta, fila, origen_corregido_despues=vigente["origen_corregido_despues"])):
            ruta = {"motivo": "ORIGEN_MODIFICADO_RUTA_PENDIENTE"}
        motivo = str(ruta.get("motivo") or ruta.get("motivo_ruta") or efectiva.get("motivo_ruta") or "RUTA_PENDIENTE")
        from atlas_core.reintento_rutas_pendientes import CLAVE_INTENTOS, _metricas
        # La evidencia identifica la decisión original. El último fallo cambia
        # el diagnóstico visible, nunca el id de la tarjeta abierta.
        motivo_original = motivo
        intento = _metricas(fila).get(CLAVE_INTENTOS)
        if (isinstance(intento, dict) and intento.get("decision_id") == vigente["decision_id"]
                and intento.get("planta_origen_id") == fila.get("planta_origen_id")):
            motivo = intento.get("ultimo_motivo") or motivo
        contexto = {"obra_canonica": str(fila.get("obra_destino") or ""),
                    "cliente_canonico": str(fila.get("cliente") or ""),
                    "identidad_destino_confirmada": True, "falta": "UBICACION_RUTEABLE",
                    "revision_ruta_destino_confirmado": True, "ultimo_motivo_ruta": motivo, "comuna_sugerida": vigente["comuna"]}
        # P-028: qué bloquea realmente la ruta y qué se puede hacer desde la tarjeta.
        from atlas_core.ubicacion_destino_humano import clasificar_bloqueo_ruta
        contexto["bloqueo_ruta"] = clasificar_bloqueo_ruta(
            fila, vigente, motivo, carpeta_catalogos=carpeta_catalogos, intento=intento)
        resultado.append(crear_decision(
            tipo="DESTINO_NO_RESUELTO", entidad="DESTINO", archivo=archivo, numero_guia=guia,
            numero_transporte=str(fila.get("numero_transporte") or ""), campo="despachar_a_crudo",
            valor_documental=vigente["direccion"], valor_normalizado="", identidad_resuelta=None,
            candidatos=(), motivos=[motivo.split("(", 1)[0].split(":", 1)[0]],
            evidencias=[{"tipo": "RUTA_DESTINO_CONFIRMADO", "decision_destino_id": vigente["decision_id"], "motivo_ruta": motivo_original}],
            acciones_permitidas=ACCIONES_DESTINO_NO_RESUELTO, contexto=contexto))
    return resultado


def _regenerar_decisiones_persistidas(
    *, decisiones: Iterable[Mapping[str, object]], carpeta_catalogos: str | Path,
    ids_resueltos: Iterable[str] = (), ruta_dataset: str | Path | None = None,
    cache_memoizacion: dict[tuple[object, ...], list[dict[str, object]]] | None = None,
) -> list[dict[str, object]]:
    """R3.2.1: reclasifica decisiones YA PERSISTIDAS (p. ej. las de un
    artefacto `decisiones_pendientes.json` generado antes de R3.2) sin volver
    a leer datos documentales ni ejecutar OCR.

    `cache_memoizacion` (Bloque P0 MEMOIZACIÓN, opcional y aditivo --
    `None` conserva el comportamiento de siempre, recalcular SIEMPRE):
    caso real medido -- dentro de UNA sola `reconciliar_estado_derivado`,
    `reconciliar_decisiones_destino_no_resuelto`/`reconciliar_bandeja_
    decisiones`/`reconciliar_segunda_pasada_universal_sin_ocr` llaman
    cada una, por su cuenta, a esta función sobre la MISMA lista de
    decisiones y los MISMOS catálogos/dataset (nadie los cambió entre
    medio) -- 3 reclasificaciones idénticas pagadas como si fueran 3
    resultados distintos (~26s medidos para 8 decisiones). Si el caller
    entrega un `dict` compartido (vacío al empezar la operación), esta
    función lo usa como caché por huella de insumos (`_firma_regenerar_
    decisiones_persistidas`) -- misma huella, mismo resultado, sin
    recalcular; huella distinta (cambió qué decisiones se pasan, o
    cambió de verdad algún catálogo/dataset consultado) SIEMPRE
    recalcula. Nunca se persiste a disco ni sobrevive más allá del
    `dict` que el caller decida conservar -- vive y muere con la
    operación que lo creó.

    Fuente de verdad: el propio contenido de cada decisión (`valor_documental`,
    `contexto`, `evidencias`) más una lectura read-only de catálogos para
    validar que la identidad de apoyo siga vigente. No inventa nada que la
    decisión no traiga ya: una `OBRA_DESCONOCIDA` sin `contexto` (artefactos
    previos a R3.1.3) se conserva sin filtrar -- no hay base para decidir
    cliente==obra sin ese dato.

    Efectos:
    - Cliente==obra (comparación exacta normalizada): la decisión se
      descarta -- Atlas ya conoce el hecho, no hay pregunta que hacer.
    - Para las decisiones de entidad realmente desconocida que se conservan
      (OBRA_DESCONOCIDA, VEHICULO_DESCONOCIDO, CLIENTE_DESCONOCIDO),
      `acciones_permitidas` se normaliza a REGISTRAR/NO_REGISTRAR/POSPONER,
      reemplazando códigos R3.1 (ASOCIAR_EXISTENTE, CONFIRMAR_NUEVO,
      REGISTRAR_OBSERVACION, ...).
    - El contexto canónico de apoyo se refresca por ID desde los catálogos
      vigentes cuando existe. `decision_id` no cambia para las decisiones
      conservadas: su identidad (tipo, documento, campo, valor_documental,
      evidencias) es la misma de antes; contexto y hashes no forman parte de
      esa identidad.

    `ruta_dataset` (Bloque R13, opcional y aditivo -- compatible hacia
    atrás): si se entrega, descarta ADEMÁS cualquier decisión cuyo
    `motivos` declarado sea íntegramente un código de
    `MotivoRevisionDocumento` (obra/cliente/patente/etc. -- nunca un
    motivo interno propio de la decisión, como
    `OBRA_SIN_RELACION_CONFIRMADA_UNICA` o
    `SIN_VEHICULO_CONFIRMADO_COMPATIBLE`, que no viven en esa columna)
    que YA NO está presente en `motivos_revision_documento` de la fila
    actual de ese documento -- caso real 472238/472239: una revalidación
    `sin_ocr` (p. ej. `revalidar_cliente_ausente_por_obra_coincidente_
    sin_ocr`) puede retirar el motivo del dataset sin que este mecanismo
    lo supiera nunca, dejando la tarjeta de Revisión de Atlas huérfana
    indefinidamente. Genérico por construcción -- cualquier tipo de
    decisión futuro cuyo motivo coincida con la columna documental queda
    cubierto automáticamente, sin agregar un caso por tipo."""
    # Bloque P0 MEMOIZACIÓN -- `decisiones` se materializa una sola vez
    # (puede ser un generador; si lo fuera, iterarlo dos veces -- para la
    # huella y para el cuerpo real -- lo dejaría vacío la segunda vez).
    decisiones = list(decisiones)
    firma_memoizacion = None
    if cache_memoizacion is not None:
        firma_memoizacion = _firma_regenerar_decisiones_persistidas(
            decisiones=decisiones, carpeta_catalogos=carpeta_catalogos,
            ids_resueltos=ids_resueltos, ruta_dataset=ruta_dataset,
        )
        if firma_memoizacion in cache_memoizacion:
            return cache_memoizacion[firma_memoizacion]
    carpeta = Path(carpeta_catalogos)
    # Política ESPERA TÉCNICA: calculado una sola vez y sólo si hace falta.
    _memo_espera_tecnica: list[frozenset[str]] = []

    def _guias_espera_tecnica() -> frozenset[str]:
        if ruta_dataset is None:
            return frozenset()
        if not _memo_espera_tecnica:
            try:
                _memo_espera_tecnica.append(guias_destino_confirmado_sin_ubicacion_ruteable(
                    carpeta_catalogos=carpeta, ruta_dataset=ruta_dataset,
                ))
            except (OSError, ValueError, AttributeError):
                _memo_espera_tecnica.append(frozenset())
        return _memo_espera_tecnica[0]

    motivos_por_guia: dict[str, set[str]] | None = None
    codigos_motivo_documental: frozenset[str] = frozenset()
    # Bloque RESOLUCIÓN R19 -- caso real 472037: cuando una revalidación
    # `sin_ocr` refresca `motivo_ruta` (p. ej. `GEOCODIFICACION_FUERA_
    # DE_CHILE` -> `MULTIPLES_UBICACIONES_DISPERSAS`, tras corregir un
    # bug de caché), la evidencia que originó la decisión `DESTINO_NO_
    # RESUELTO` ya publicada queda desactualizada -- `crear_decision`
    # incluye el `motivo_ruta` crudo en su hash, así que un motivo fresco
    # produce un `decision_id` DISTINTO en la próxima detección, dejando
    # la tarjeta VIEJA huérfana junto a una nueva (una dirección visible
    # dos veces, con una razón obsoleta). Mismo criterio exacto que el
    # bloque de arriba (R13), aplicado a `motivo_ruta` en vez de
    # `motivos_revision_documento`.
    motivo_ruta_por_guia: dict[str, str] | None = None
    # Bloque B1 EXPOSICIÓN -- fila completa por guía (misma lectura de
    # arriba, sin un segundo paso por el CSV) para poder refrescar el
    # hallazgo B1 (`resumen_hallazgo_b1`) de una decisión `DESTINO_NO_
    # RESUELTO` YA PUBLICADA -- si no se refrescara aquí, una decisión
    # publicada ANTES de que B1 investigara se quedaría con el contexto
    # viejo (sin hallazgo) para siempre, porque `decision_id` no cambia
    # sólo por eso (el hallazgo no participa del hash) y la próxima
    # detección quedaría descartada como duplicado por `generar_artefacto`.
    filas_por_guia: dict[str, dict[str, str]] | None = None
    # Bloque REFRESCO ESTRUCTURAL GENERAL (caso real 473325/473326, lote
    # REPROCESAMIENTO_REPARADOR) -- misma necesidad que ya resolvió R21
    # para DESTINO_NO_RESUELTO/despachar_a_crudo, generalizada a
    # cualquier tipo/campo. A diferencia de `filas_por_guia`, se indexa
    # por `archivo` (identidad estable del documento) -- `numero_guia`
    # puede ser justamente uno de los campos que la reparación corrige
    # (473326 pasó de "No encontrado" a "473326"), así que indexar por
    # guía perdería o cruzaría la fila correcta para ese caso exacto.
    filas_por_archivo: dict[str, dict[str, str]] | None = None
    # Filas Mobile indexadas por nombre corto de foto (ver
    # `_fila_mobile_unica_para_decision`); nunca se usan sin desambiguar.
    filas_mobile_por_nombre: dict[str, list[dict[str, str]]] = {}
    # Bloque CONVERGENCIA POST LOTE 2 -- cuenta de reintentos con la misma
    # evidencia por guía, leída del artefacto hermano
    # `pendientes_tecnicos.json` (mismo directorio que `ruta_dataset`,
    # nunca uno distinto) para que `detectar_decision_destino_no_resuelto`
    # pueda distinguir "callejón sin salida inmediato" de "candidato
    # ambiguo con reintentos automáticos todavía por explotar" (ver
    # `MOTIVOS_DESTINO_TECNICO_AGOTABLE`). Puramente aditivo: si el
    # artefacto no existe o no puede leerse, cada guía cuenta como 0
    # intentos -- exactamente el comportamiento de antes de este bloque.
    intentos_por_guia: dict[str, int] = {}
    # Bloque GEOGRAFÍA 2B -- guías cuya dirección de entrega YA fue
    # registrada/corregida por un humano (REGISTRAR_DIRECCION aplicado):
    # su identidad de destino está resuelta, nunca se re-pregunta.
    guias_direccion_confirmada: frozenset[str] = frozenset()
    # Bloque REVISIONES ESTANCADAS -- ledger de identidad ya fijada por un
    # humano, tolerante al drift de OCR entre pasadas (ver helpers).
    clientes_confirmados_por_guia: dict[str, set[str]] = {}
    if ruta_dataset is not None:
        import csv as _csv

        from atlas_core.atlas_ia.registro_problemas import motivo_ruta_base as _motivo_ruta_base
        from atlas_core.procesamiento_masivo import MotivoRevisionDocumento as _MotivoRevisionDocumento
        codigos_motivo_documental = frozenset(m.value for m in _MotivoRevisionDocumento)
        motivos_por_guia = {}
        motivo_ruta_por_guia = {}
        filas_por_guia = {}
        filas_por_archivo = {}
        _archivos_ambiguos: set[str] = set()
        try:
            with Path(ruta_dataset).open("r", newline="", encoding="utf-8-sig") as _archivo_csv:
                for _fila in _csv.DictReader(_archivo_csv, delimiter=";"):
                    _guia = str(_fila.get("numero_guia", "")).strip()
                    _nombre_archivo = str(_fila.get("archivo", "")).strip()
                    # `archivo` DEBE ser único por documento en datos reales
                    # (es la identidad que usa todo el resto de Atlas, ver
                    # `resolver_ruta_evidencia`), pero algunas fixtures de
                    # test históricas repiten "1.jpeg" para dos guías
                    # distintas (nunca importó antes -- nada indexaba por
                    # archivo). Ante una colisión real, nunca se adivina cuál
                    # fila es la correcta: se excluye esa clave por completo
                    # (mismo criterio conservador de "ante la duda, no
                    # tocar" que el resto de este bloque) en vez de dejar
                    # que la última fila leída pise silenciosamente a la
                    # primera.
                    if _nombre_archivo:
                        if _nombre_archivo in filas_por_archivo:
                            _archivos_ambiguos.add(_nombre_archivo)
                        else:
                            filas_por_archivo[_nombre_archivo] = dict(_fila)
                        _coincidencia_mobile = _PATRON_ARCHIVO_MOBILE.match(_nombre_archivo)
                        if _coincidencia_mobile:
                            filas_mobile_por_nombre.setdefault(_coincidencia_mobile.group(1), []).append(dict(_fila))
                    if not _guia:
                        continue
                    motivos_por_guia[_guia] = {
                        m.strip() for m in str(_fila.get("motivos_revision_documento", "")).split("|") if m.strip()
                    }
                    motivo_ruta_por_guia[_guia] = _motivo_ruta_base(str(_fila.get("motivo_ruta", "")))
                    filas_por_guia[_guia] = dict(_fila)
            for _nombre_archivo in _archivos_ambiguos:
                filas_por_archivo.pop(_nombre_archivo, None)
        except (OSError, UnicodeDecodeError):
            motivos_por_guia = None
            motivo_ruta_por_guia = None
            filas_por_guia = None
            filas_por_archivo = None
        try:
            _ruta_pendientes_tecnicos = Path(ruta_dataset).parent / "pendientes_tecnicos.json"
            _contenido_pendientes = json.loads(_ruta_pendientes_tecnicos.read_text(encoding="utf-8"))
            for _registro in _contenido_pendientes.get("pendientes", []) or []:
                _guia_pendiente = str(_registro.get("numero_guia", "")).strip()
                if _guia_pendiente:
                    intentos_por_guia[_guia_pendiente] = int(_registro.get("intentos_misma_evidencia", 0) or 0)
        except (OSError, ValueError, UnicodeDecodeError, AttributeError):
            intentos_por_guia = {}
        # Bloque GEOGRAFÍA 2B -- guías con un `DESTINO_NO_RESUELTO` +
        # `REGISTRAR_DIRECCION` YA aplicado en el ledger: el humano ya
        # respondió "¿cuál es la dirección?" para ESA guía. Nunca se
        # re-pregunta (spec 2/7); si el geocodificador aún no la ubica, el
        # caso queda técnico `ESPERANDO_EVIDENCIA_NUEVA` (ver
        # `pendientes_tecnicos.json`). Read-only del ledger ya existente.
        try:
            guias_direccion_confirmada = _guias_con_direccion_confirmada_por_humano(
                Path(ruta_dataset).parent / "decisiones_aplicadas.json"
            )
        except (OSError, ValueError, AttributeError):
            guias_direccion_confirmada = frozenset()
        try:
            clientes_confirmados_por_guia = _clientes_confirmados_por_humano_por_guia(
                Path(ruta_dataset).parent / "decisiones_aplicadas.json"
            )
        except (OSError, ValueError, AttributeError):
            clientes_confirmados_por_guia = {}
    try:
        clientes_por_id = {c.cliente_id: c for c in CatalogoClientes(carpeta / "clientes.json").listar()}
    except (OSError, ValueError):
        clientes_por_id = {}

    ids_terminales = {str(valor) for valor in ids_resueltos}
    try:
        catalogo_obras = CatalogoObrasDestinos(
            ruta=carpeta / "obras_destinos.json",
            ruta_clientes=carpeta / "clientes.json",
            ruta_destinos=carpeta / "destinos_maestros.json",
        )
        obras_existentes = catalogo_obras.listar_obras()
    except (OSError, ValueError):
        catalogo_obras = None
        obras_existentes = []
    # Bloque REVISIONES ESTANCADAS -- relación obra<->destino ya CONFIRMADA
    # (nivel CONFIRMACION_HUMANA) cuya evidencia cita una guía concreta;
    # para esa guía la pregunta DESTINO_SIN_CONFIRMAR ya está respondida
    # aunque el `destino_documental` de la tarjeta haya derivado por OCR.
    obras_relacion_confirmada_por_guia: dict[str, set[str]] = (
        _obras_con_relacion_confirmada_por_humano_por_guia(catalogo_obras)
        if ruta_dataset is not None else {}
    )
    # Bloque SEPARAR CONOCIMIENTO DE DESTINO DE RESOLUCIÓN TÉCNICA DE RUTA
    # -- caso real 464746: ver `guias_destino_conocido_ruta_pendiente`.
    try:
        guias_destino_generico_confirmado = (
            guias_destino_conocido_ruta_pendiente(carpeta_catalogos=carpeta, ruta_dataset=ruta_dataset)
            if ruta_dataset is not None else frozenset()
        )
    except (OSError, ValueError, AttributeError):
        guias_destino_generico_confirmado = frozenset()
    try:
        patentes_homologables = {
            v.patente_canonica
            for v in cargar_catalogo_vehiculos(carpeta / "vehiculos.json").homologables()
        }
    except (OSError, ValueError):
        patentes_homologables = set()
    # Bloque CORRECCIÓN ESTRUCTURAL DE ORIGEN DOCUMENTAL AZA -- catálogo de
    # plantas vivo, para poder recalcular (nunca sólo conservar tal cual)
    # los `candidatos` de una decisión `ORIGEN_NO_CONFIRMADO` YA
    # PUBLICADA. Ver bloque de reconciliación más abajo.
    try:
        plantas_vigentes = CatalogoPlantas(carpeta / "plantas.json").listar()
    except (OSError, ValueError):
        plantas_vigentes = []

    decisiones = list(decisiones)
    # Una misma pregunta de destino puede llegar por el detector documental
    # y por el de ruta. Si conservan guía/campo/valor documental idénticos,
    # son una sola duda humana: se fusionan los motivos/evidencias, no se
    # publican dos tarjetas equivalentes.
    decisiones_sin_duplicados: list[dict[str, object]] = []
    indice_destino: dict[tuple[str, str, str, str], dict[str, object]] = {}
    for decision_original in decisiones:
        clave = (
            str(decision_original.get("tipo", "")),
            str((decision_original.get("documento") or {}).get("numero_guia", "")),
            str(decision_original.get("campo", "")),
            str(decision_original.get("valor_documental", "")),
        )
        if clave[0] != "DESTINO_NO_RESUELTO" or clave not in indice_destino:
            copia = dict(decision_original)
            decisiones_sin_duplicados.append(copia)
            if clave[0] == "DESTINO_NO_RESUELTO":
                indice_destino[clave] = copia
            continue
        vigente = indice_destino[clave]
        vigente["motivos"] = list(dict.fromkeys([
            *(vigente.get("motivos") or []), *(decision_original.get("motivos") or []),
        ]))
        vigente["evidencias"] = list(dict.fromkeys([
            *(json.dumps(e, sort_keys=True, ensure_ascii=False) for e in (vigente.get("evidencias") or [])),
            *(json.dumps(e, sort_keys=True, ensure_ascii=False) for e in (decision_original.get("evidencias") or [])),
        ]))
        vigente["evidencias"] = [json.loads(e) for e in vigente["evidencias"]]
    decisiones = decisiones_sin_duplicados
    # Si la fila vigente ya tiene dirección canónica, ruta válida y estado
    # operacional limpio, la tarjeta vieja es sólo evidencia OCR histórica:
    # no queda trabajo humano pendiente. Una contradicción real activa no
    # pasa este criterio porque conserva REQUIERE_REVISION.
    if filas_por_guia is not None:
        decisiones = [
            decision for decision in decisiones
            if not (
                str(decision.get("tipo", "")) == "DESTINO_NO_RESUELTO"
                and (fila := filas_por_guia.get(str((decision.get("documento") or {}).get("numero_guia", "")))) is not None
                and str(fila.get("direccion_entrega", "")).strip()
                and str(fila.get("estado_ruta", "")).strip() == "RUTA_CALCULADA"
                and str(fila.get("indicador_revision", "")).strip() == "OK"
                and str(fila.get("estado_operacional", "")).strip() == "OK"
            )
        ]
    # Bloque R21 -- REFRESCO ESTRUCTURAL DE DECISIONES VIVAS: caso real
    # 472640 (DSI UNDERGROUND CHILE SPA) -- una tarjeta `DESTINO_NO_
    # RESUELTO` ya publicada por el camino DOCUMENTAL (`DESTINO_
    # CONTAMINADO_POR_OTRA_SECCION`/`DESTINO_FRAGMENTO_TRUNCADO`, ver
    # `detectar_decision_destino_contaminado_documental`) seguía mostrando
    # `valor_documental="LAS VIOLETAS"` y `cliente_canonico="No
    # encontrado"` DESPUÉS de que una reextracción corrigiera
    # `despachar_a_crudo`/`cliente` en el dataset -- Atlas ya tenía el
    # dato correcto persistido, pero Revisión de Atlas seguía preguntando
    # con evidencia vieja.
    #
    # `valor_documental` SÍ participa del hash de `decision_id` (ver
    # `_decision_id`) -- conservar el mismo ID mientras ese valor cambia
    # sería una inconsistencia real (el ID dejaría de representar la
    # evidencia que en verdad respalda la tarjeta), no una corrección. El
    # detector documental siempre fija `campo="despachar_a_crudo"` y
    # `valor_documental=fila["despachar_a_crudo"]` en el momento de la
    # detección -- comparar ese valor contra el `despachar_a_crudo`
    # VIGENTE de la fila (misma lectura `filas_por_guia` que ya usa R19,
    # sin OCR ni red) es la comparación fresca correcta para ESTE origen.
    #
    # Requiere un motivo en `MOTIVOS_DESTINO_CONTAMINADO_DOCUMENTAL`,
    # incluso si la tarjeta fusionó además un motivo de ruta. NUNCA a una
    # decisión cuyo motivo venga sólo de
    # `motivo_ruta` (`detectar_decision_destino_no_resuelto`): para esas,
    # R19 (más abajo) ya compara la señal correcta (el código de
    # `motivo_ruta`, no el texto de `valor_documental`) y es la única
    # comparación válida ahí -- `despachar_a_crudo` puede legítimamente no
    # reflejar por qué una decisión de ruta sigue vigente (p. ej. un test
    # o un flujo que no repobló esa columna), así que aplicar este mismo
    # chequeo a ese origen descartaría tarjetas vivas sin evidencia real
    # de que quedaron obsoletas (regresión real detectada en
    # `test_bug_perdida_decision_multiguia.py`, motivo `MULTIPLES_
    # UBICACIONES_DISPERSAS`, fila de prueba sin `despachar_a_crudo`
    # poblado). Si difiere, la tarjeta se descarta AQUÍ -- antes de
    # construir `tipos_ya_presentes` más abajo -- para que, si el
    # problema de destino sigue vigente, el bloque `candidatas_nuevas` de
    # más abajo pueda publicar una tarjeta fresca con un `decision_id`
    # nuevo y evidencia al día, en vez de quedar bloqueado por el "tipo ya
    # presente" de la tarjeta vieja. Si el problema ya no aplica (motivo
    # retirado, ruta calculada), no se genera reemplazo -- mismo
    # comportamiento ya establecido por R19.
    if filas_por_guia is not None:
        decisiones = [
            decision for decision in decisiones
            if not (
                str(decision.get("tipo", "")) == "DESTINO_NO_RESUELTO"
                and str(decision.get("campo", "")) == "despachar_a_crudo"
                and bool(decision.get("motivos"))
                and {str(m) for m in decision.get("motivos") or []} & MOTIVOS_DESTINO_CONTAMINADO_DOCUMENTAL
                and (
                    fila_vigente := filas_por_guia.get(
                        str((decision.get("documento") or {}).get("numero_guia", ""))
                    )
                ) is not None
                and str(decision.get("valor_documental", ""))
                != str(fila_vigente.get("despachar_a_crudo", ""))
            )
        ]
    # Bloque REFRESCO ESTRUCTURAL VEHICULO/CHOFER DESCONOCIDO -- caso real
    # 473325 (VEHICULO_DESCONOCIDO sobre patente_tracto="2PAR67", reparado
    # a "BPHR67") y 473326 (CHOFER_DESCONOCIDO sobre chofer="CRISIOPHER
    # RSTAVAR BPHR NETOS", reparado a "CRISTOPHER RETAMAL") -- ninguno de
    # los bloques de arriba los cubre: su `motivos` es una razón INTERNA
    # propia de la decisión (p. ej. "SIN_VEHICULO_CONFIRMADO_COMPATIBLE"),
    # nunca un código de `MotivoRevisionDocumento` (R13 nunca aplica), y
    # R19/R21 están deliberadamente acotados a DESTINO_NO_RESUELTO/
    # despachar_a_crudo. Mismo principio de R21 (una decisión es una
    # pregunta sobre `valor_documental` de `campo` EN EL MOMENTO en que se
    # detectó -- si el valor VIGENTE ya no coincide, la evidencia que la
    # sustentaba desapareció y la tarjeta queda obsoleta; una fresca, con
    # `decision_id` nuevo y evidencia al día, se publica más abajo si el
    # campo lo sigue necesitando), pero DELIBERADAMENTE ACOTADO a
    # VEHICULO_DESCONOCIDO/CHOFER_DESCONOCIDO -- nunca un chequeo
    # type-agnostic: la primera versión de este bloque, sin acotar por
    # tipo, comparaba `valor_documental` contra el campo vigente para
    # CUALQUIER decisión y rompió en la práctica `CLIENTE_CANDIDATO` (su
    # semántica es justamente tolerar drift de OCR frente al valor
    # confirmado -- `test_revisiones_estancadas_ocr_drift.py`) y
    # `OBRA_DESCONOCIDA`/multi-guía en fixtures sintéticas cuya fila no
    # necesariamente refleja el `valor_documental` de una decisión
    # inyectada sin evidencia nueva (`test_bug_perdida_decision_
    # multiguia.py`). VEHICULO_DESCONOCIDO/CHOFER_DESCONOCIDO no tienen
    # esa tolerancia por diseño: representan "no hay NINGÚN candidato de
    # catálogo compatible con este valor documental" -- si el valor
    # documental cambió, la pregunta original ya no tiene sentido tal
    # cual, sin ambigüedad de drift que preservar.
    #
    # Se indexa por `archivo` (`filas_por_archivo`), nunca por
    # `numero_guia` (`filas_por_guia`): 473326 es justo un caso donde
    # `numero_guia` mismo fue uno de los campos reparados ("No
    # encontrado" -> "473326") -- indexar por guía habría perdido o
    # cruzado la fila con la de otro documento que todavía tuviera
    # "No encontrado".
    _TIPOS_REFRESCO_VEHICULO_CHOFER = frozenset({"VEHICULO_DESCONOCIDO", "CHOFER_DESCONOCIDO"})
    if filas_por_archivo is not None:
        decisiones = [
            decision for decision in decisiones
            if not (
                str(decision.get("tipo", "")) in _TIPOS_REFRESCO_VEHICULO_CHOFER
                and bool(str(decision.get("campo", "")))
                and (
                    fila_vigente := filas_por_archivo.get(
                        str((decision.get("documento") or {}).get("archivo", ""))
                    )
                ) is not None
                and str(decision.get("campo", "")) in fila_vigente
                and str(decision.get("valor_documental", "")).strip()
                != str(fila_vigente.get(str(decision.get("campo", "")), "")).strip()
            )
        ]
    # Bloque DECISIÓN SUPERADA POR EL VALOR VIGENTE (caso real 474708) --
    # una OBRA_DESCONOCIDA pregunta por la obra `valor_documental` que el
    # documento traía al detectarse. Si después el valor vigente de la fila
    # cambió a OTRA obra real (reextracción, corrección humana, B1, catálogo
    # o cualquier revalidación que escriba el dataset), esa pregunta quedó
    # superada: se retira y, con el cliente YA resuelto que la propia
    # decisión conserva (`contexto.cliente_id`, nunca re-resuelto desde el
    # texto OCR), el detector canónico `_decisiones_obra_para_cliente`
    # decide qué pregunta corresponde al valor NUEVO -- ninguna si ya es una
    # obra conocida, OBRA_DESCONOCIDA si sigue desconocida. Sólo con el
    # motivo OBRA_DESTINO_SIN_CORROBORAR vigente se genera algo nuevo.
    # Conservador: vigente ausente ("No encontrado", vacío) -> no se toca
    # (fixtures multi-guía sin obra en la fila); cliente no confirmado/
    # activo, o guía con obra ya decidida por un humano en el ledger ->
    # no se reemplaza la tarjeta.
    if filas_por_archivo is not None and any(
        d.get("tipo") == "OBRA_DESCONOCIDA" and d.get("campo") == "obra_destino" for d in decisiones
    ):
        from atlas_core.revalidacion_documental import resolver_obras_resueltas_por_ledger

        guias_obra_resuelta_ledger = resolver_obras_resueltas_por_ledger(
            Path(ruta_dataset).parent / "decisiones_aplicadas.json"
        )
        try:
            clientes_por_id = {
                c.cliente_id: c for c in CatalogoClientes(carpeta / "clientes.json").listar()
                if c.estado_calidad == "CONFIRMADO" and c.estado_vigencia == "ACTIVO"
            }
        except (OSError, ValueError):
            clientes_por_id = {}
        conservadas: list[Mapping[str, object]] = []
        reemplazos: list[dict[str, object]] = []
        for decision in decisiones:
            documento = decision.get("documento") or {}
            fila_vigente = filas_por_archivo.get(str(documento.get("archivo", "")))
            if fila_vigente is None and str(documento.get("numero_transporte", "")).strip() not in _AUSENTES:
                # Caso real 475603: tarjeta Mobile con el nombre corto de la
                # foto; sólo con una fila única por nombre, guía y transporte.
                fila_vigente = _fila_mobile_unica_para_decision(documento, filas_mobile_por_nombre)
            valor_vigente = str((fila_vigente or {}).get("obra_destino", "")).strip()
            cliente = clientes_por_id.get(str((decision.get("contexto") or {}).get("cliente_id", "")))
            superada = (
                decision.get("tipo") == "OBRA_DESCONOCIDA"
                and decision.get("campo") == "obra_destino"
                and fila_vigente is not None
                and valor_vigente not in _AUSENTES
                and normalizar_nombre_obra(valor_vigente)
                != normalizar_nombre_obra(str(decision.get("valor_documental", "")))
                and cliente is not None
                and str(documento.get("numero_guia", "")) not in guias_obra_resuelta_ledger
            )
            if not superada:
                conservadas.append(decision)
                continue
            motivos_vigentes = {
                m.strip() for m in str(fila_vigente.get("motivos_revision_documento", "")).split("|") if m.strip()
            }
            if "OBRA_DESTINO_SIN_CORROBORAR" in motivos_vigentes:
                reemplazos.extend(_decisiones_obra_para_cliente(
                    carpeta=carpeta, cliente_id=cliente.cliente_id, cliente_razon_social=cliente.razon_social,
                    cliente_aliases=cliente.aliases, obra_texto=valor_vigente,
                    despachar_a_documental=str(fila_vigente.get("despachar_a_crudo", "")).strip(),
                    comunes={
                        "archivo": str(documento.get("archivo", "")),
                        "numero_guia": str(documento.get("numero_guia", "")),
                        "numero_transporte": str(documento.get("numero_transporte", "")),
                    },
                ))
        ids_conservados = {str(d.get("decision_id", "")) for d in conservadas}
        decisiones = conservadas + [
            nueva for nueva in {str(n["decision_id"]): n for n in reemplazos}.values()
            if str(nueva["decision_id"]) not in ids_conservados
        ]
    # Bloque CONVERGENCIA DE IDENTIDADES CONOCIDAS -- casos reales 473546
    # (CHOFER_CANDIDATO sobre "SALOMÓN PIZARRO", único chofer activo de
    # ese nombre en catálogo, con RUT documental estructuralmente válido
    # pero DISTINTO del canónico -- OCR degradado, nunca una contradicción
    # real de identidad cuando el nombre por sí solo ya es inequívoco) y
    # 473442 (CLIENTE_DESCONOCIDO sobre "TORRES OCARANZA LTDA", cliente
    # ya confirmado/activo). Atlas no debe mantener una tarjeta pidiendo
    # confirmar que una entidad es ella misma -- ver
    # `convergencia_identidad_conocida.py` para la regla completa
    # (asimetría deliberada: CHOFER tolera RUT documental problemático de
    # cualquier tipo si el nombre es único+activo; CLIENTE exige RUT sin
    # contradicción real). Nunca aprende/corrige RUT, nunca crea
    # entidades/aliases -- sólo retira la pregunta cuando ya no tiene
    # sentido. El ledger sigue ganando siempre: una decisión ya aplicada
    # ni siquiera llega hasta aquí como `decisiones_pendientes` vigente.
    if filas_por_archivo is not None:
        _hay_chofer_candidato = any(d.get("tipo") == "CHOFER_CANDIDATO" for d in decisiones)
        # Una tarjeta CLIENTE_CANDIDATO tampoco debe sobrevivir si la fila
        # vigente ya identifica EXACTAMENTE, de manera única, a un cliente
        # confirmado/activo. Es la misma certeza nominal que evita crear la
        # tarjeta en ingesta; nunca abarca fuzzy y el resolver se abstiene
        # ante un RUT documental válido contradictorio.
        _hay_cliente_desconocido = any(
            d.get("tipo") in {"CLIENTE_DESCONOCIDO", "CLIENTE_CANDIDATO"}
            for d in decisiones
        )
        # Bloque P0 FINAL -- ASIGNACIÓN OPERACIONAL CHOFER->VEHÍCULO (casos
        # reales 473442/473546): mismo principio de convergencia, para
        # VEHICULO_DESCONOCIDO/patente_tracto -- ver `resolver_patente_
        # operacional_canonica_por_chofer` en `convergencia_identidad_
        # conocida.py`. Nunca usa historial (deliberado, a pedido
        # explícito): sólo catálogo ya confirmado.
        _hay_vehiculo_desconocido = any(
            d.get("tipo") == "VEHICULO_DESCONOCIDO"
            and str(d.get("campo", "")) in {"patente_tracto", "patente_rampla"}
            for d in decisiones
        )
        _choferes_convergencia = (
            cargar_catalogo_json(carpeta / "choferes.json") if (_hay_chofer_candidato or _hay_vehiculo_desconocido) else {}
        )
        if _hay_cliente_desconocido:
            try:
                _clientes_convergencia = [
                    c for c in CatalogoClientes(carpeta / "clientes.json").listar()
                    if c.estado_calidad == "CONFIRMADO" and c.estado_vigencia == "ACTIVO"
                ]
            except (OSError, ValueError):
                _clientes_convergencia = []
        else:
            _clientes_convergencia = []
        if _hay_vehiculo_desconocido:
            try:
                _vehiculos_convergencia = [
                    v for v in cargar_catalogo_vehiculos(carpeta / "vehiculos.json").homologables()
                ]
            except (OSError, ValueError):
                _vehiculos_convergencia = []
        else:
            _vehiculos_convergencia = []

        def _identidad_converge(decision: Mapping[str, object]) -> bool:
            tipo_decision = str(decision.get("tipo", ""))
            if tipo_decision not in (
                "CHOFER_CANDIDATO", "CLIENTE_DESCONOCIDO", "CLIENTE_CANDIDATO",
                "VEHICULO_DESCONOCIDO",
            ):
                return False
            fila_vigente = filas_por_archivo.get(str((decision.get("documento") or {}).get("archivo", "")))
            if fila_vigente is None and tipo_decision in {"CLIENTE_DESCONOCIDO", "CLIENTE_CANDIDATO"}:
                fila_vigente = _fila_mobile_unica_para_decision(
                    decision.get("documento") or {}, filas_mobile_por_nombre,
                )
            if fila_vigente is None:
                return False
            if tipo_decision == "CHOFER_CANDIDATO":
                resultado = resolver_identidad_nominal_fuerte_chofer(
                    nombre_documental=str(fila_vigente.get("chofer", "")),
                    rut_documental=str(fila_vigente.get("rut_chofer", "")),
                    choferes=_choferes_convergencia,
                )
                return resultado.resultado == _IDENTIDAD_RESUELTA
            if tipo_decision in {"CLIENTE_DESCONOCIDO", "CLIENTE_CANDIDATO"}:
                resultado = resolver_identidad_nominal_fuerte_cliente(
                    nombre_documental=str(fila_vigente.get("cliente", "")),
                    rut_documental=str(fila_vigente.get("rut_cliente", "")),
                    clientes=_clientes_convergencia,
                )
                return resultado.resultado == _IDENTIDAD_RESUELTA
            # Caso real 474708 (rampla JE6159, Carlos Simón): la asignación
            # chofer->vehículo convergía a JD8659 y retiraba la tarjeta,
            # pero `revalidar_patente_sin_homologar_sin_ocr` no usa esa
            # asignación y deja `PATENTE_SIN_HOMOLOGAR` en la fila -- el
            # viaje quedaba bloqueado sin ninguna pregunta. Mientras el
            # motivo siga vigente, la tarjeta se conserva (la asignación
            # sigue llegando como sugerencia en `enriquecer_decisiones_
            # vehiculo`).
            motivos_vigentes = {
                m.strip() for m in str(fila_vigente.get("motivos_revision_documento", "")).split("|")
            }
            if "PATENTE_SIN_HOMOLOGAR" in motivos_vigentes:
                return False
            tipo_esperado = {
                "patente_tracto": "TRACTO",
                "patente_rampla": "CARRO",
            }.get(str(decision.get("campo", "")))
            if tipo_esperado is None:
                return False
            resultado_patente = resolver_patente_operacional_canonica_por_chofer(
                nombre_documental=str(fila_vigente.get("chofer", "")),
                rut_documental=str(fila_vigente.get("rut_chofer", "")),
                choferes=_choferes_convergencia, vehiculos=_vehiculos_convergencia,
                tipo_esperado=tipo_esperado,
            )
            return (
                resultado_patente.resultado == _IDENTIDAD_RESUELTA
                and resultado_patente.patente is not None
            )

        decisiones = [decision for decision in decisiones if not _identidad_converge(decision)]
    # Bloque CIERRE B1 EVIDENCIA DESTINO (Codex 472623/472624) -- una
    # decisión DESTINO_NO_RESUELTO con el motivo sintético
    # `OBRA_AUSENTE_BLOQUEA_RUTEO` (Bloque BLOQUEO PREVIO AL RUTEO) nunca
    # corresponde a un `motivo_ruta` real -- ni el bloque de arriba
    # (R19/documental) ni el de abajo (motivo de ruta) pueden reconocerla
    # como obsoleta, porque ninguno de los dos existe para ESTE motivo:
    # `motivo_ruta` de la fila se queda vacío para siempre en este caso
    # (el ruteo nunca llegó a intentarse), así que nada en el dataset
    # marca nunca la tarjeta como resuelta -- y mientras la tarjeta siga
    # viva, `_pendientes_ruta` (Bloque R2.5/reconciliación) la excluye de
    # todo reintento automático de ruteo, así que la evidencia que la
    # volvería obsoleta (una ruta calculada) nunca llega a producirse:
    # bloqueo circular real, no hipotético (472623/472624).
    #
    # La condición real de obsolescencia de ESTA tarjeta es otra: si B1
    # YA aceptó el valor de `despachar_a_crudo` con evidencia real
    # (`_destino_aceptado_por_b1`, el mismo criterio que ya usa
    # `revalidar_destino_rechazado_por_evidencia_b1_sin_ocr` para
    # abstenerse de invalidar la ruta -- nunca un criterio nuevo),
    # preguntar por la obra ya no aporta nada: el ruteo puede avanzar
    # solo, sin esa pregunta, en la próxima reconciliación natural.
    # Nunca descarta una `OBRA_AUSENTE_BLOQUEA_RUTEO` genuina (sin
    # evidencia B1 aceptada todavía) -- ésa sigue siendo, correctamente,
    # una pregunta real para Javier.
    if filas_por_guia is not None:
        from atlas_core.revalidacion_documental import _destino_aceptado_por_b1

        decisiones = [
            decision for decision in decisiones
            if not (
                str(decision.get("tipo", "")) == "DESTINO_NO_RESUELTO"
                and "OBRA_AUSENTE_BLOQUEA_RUTEO" in {str(m) for m in decision.get("motivos") or []}
                and (
                    fila_vigente := filas_por_guia.get(
                        str((decision.get("documento") or {}).get("numero_guia", ""))
                    )
                ) is not None
                and _destino_aceptado_por_b1(fila_vigente)
            )
        ]
        # Caso real 483526: la pregunta por un destino documental ausente
        # deja de aplicar en cuanto el documento trae destino o ruta (por
        # ejemplo, tras un reproceso). La confirmación humana la retira el
        # escritor de la bandeja (`retirar_decisiones_destino_operacional`).
        decisiones = [
            decision for decision in decisiones
            if not (
                str(decision.get("tipo", "")) == "DESTINO_NO_RESUELTO"
                and MOTIVO_DESTINO_DOCUMENTAL_AUSENTE in {str(m) for m in decision.get("motivos") or []}
                and (
                    fila_vigente := filas_por_guia.get(
                        str((decision.get("documento") or {}).get("numero_guia", ""))
                    )
                ) is not None
                and not _sin_destino_documental(fila_vigente)
            )
        ]
    # Bloque CIERRE REAL DE CONVERGENCIA DE DESTINOS -- caso real 464265:
    # mismo tipo de bug que el bloque de arriba (R19/contaminación
    # documental), pero para el origen de motivo `motivo_ruta` en vez de
    # `motivos_revision_documento`. Antes, este mismo descarte por motivo
    # obsoleto sólo vivía MÁS ABAJO, dentro del bucle principal de
    # reconciliación (`if es_motivo_de_ruta and motivo_ruta_por_guia...`)
    # -- DESPUÉS de que `tipos_ya_presentes` (justo abajo) ya se hubiera
    # construido a partir de la lista VIEJA de decisiones (todavía con la
    # tarjeta obsoleta adentro). Efecto real: cuando `motivo_ruta` de una
    # fila cambia de un motivo reconocido a OTRO motivo reconocido en la
    # MISMA pasada (aquí, `revalidar_ruta_con_destino_confirmado_en_
    # catalogo_sin_ocr` reescribe `GEOCODIFICACION_DIRECCION_NO_ENCONTRADA`
    # -> `DESTINO_CONTRADICE_CATALOGO_CONFIRMADO`), el bloque `candidatas_
    # nuevas` de abajo veía "DESTINO_NO_RESUELTO ya presente para esta
    # guía" (por la tarjeta VIEJA, todavía sin descartar) y se abstenía de
    # generar la fresca; la tarjeta vieja recién se descartaba MÁS TARDE,
    # en el bucle principal -- la guía quedaba sin ninguna tarjeta. Se
    # descarta AQUÍ, antes de construir `tipos_ya_presentes`, exactamente
    # igual que ya hace el bloque de arriba para el motivo documental.
    if filas_por_guia is not None and motivo_ruta_por_guia is not None:
        motivos_ruta_reconocidos = MOTIVOS_DESTINO_NO_RESUELTO | MOTIVOS_DESTINO_TECNICO_AGOTABLE
        decisiones = [
            decision for decision in decisiones
            if not (
                str(decision.get("tipo", "")) == "DESTINO_NO_RESUELTO"
                and bool(decision.get("motivos"))
                and {str(m) for m in decision.get("motivos") or []} <= motivos_ruta_reconocidos
                and (
                    motivo_actual := motivo_ruta_por_guia.get(
                        str((decision.get("documento") or {}).get("numero_guia", ""))
                    )
                ) is not None
                and motivo_actual not in {str(m) for m in decision.get("motivos") or []}
            )
        ]
    # Bloque CIERRE DUPLICADO DESTINO_NO_RESUELTO -- caso real 473444:
    # dos tarjetas `DESTINO_NO_RESUELTO` simultáneas para el MISMO
    # archivo, con el MISMO motivo ("GEOCODIFICACION_DIRECCION_NO_
    # ENCONTRADA" -- la geocodificación TODAVÍA falla incluso con el
    # texto corregido, así que R19 arriba, que sólo compara el CÓDIGO de
    # `motivo_ruta`, nunca ve un cambio) pero `valor_documental` distinto
    # ("VaRGAS BUSTOS 899 SAn MIGUEL..." vs "VARGAS BUSTOS 899 SAN
    # MIGUEL..."). R21 (más arriba) sólo cubre el conjunto de motivos de
    # "destino contaminado documental" -- un origen distinto.
    #
    # Deliberadamente ACOTADO a colisiones reales (2+ decisiones para el
    # MISMO archivo+campo), nunca una comparación type-wide contra
    # "cualquier" `DESTINO_NO_RESUELTO` -- una primera versión de este
    # bloque, sin acotar a duplicados, comparaba `valor_documental`
    # contra el `despachar_a_crudo` vigente para TODA decisión de este
    # tipo y rompió `test_bug_perdida_decision_multiguia.py`/
    # `test_cierre_quirurgico_revisiones.py`/`test_vehiculo_documental_
    # canonico.py`: sus fixtures inyectan una única `DESTINO_NO_RESUELTO`
    # sin poblar `despachar_a_crudo` en la fila (nunca importó antes --
    # nada comparaba ese campo type-wide). Acotar a duplicados reales
    # hace que esas fixtures (una sola decisión, nada que desambiguar)
    # nunca entren a este bloque -- mismo criterio que ya aprendió el
    # bloque VEHICULO/CHOFER de arriba con la colisión de `archivo`.
    #
    # De cada grupo duplicado, se retira la(s) que YA NO coincide(n) con
    # el `despachar_a_crudo` vigente del archivo -- la que sí coincide
    # sobrevive sola (nunca se genera una fresca redundante encima); si
    # NINGUNA coincide (el valor cambió una tercera vez), se retiran
    # todas y una fresca correcta se genera más abajo si el destino
    # TODAVÍA necesita resolución. `filas_por_archivo` ya excluye por
    # construcción cualquier `archivo` ambiguo/duplicado en el propio
    # dataset (ver bloque de lectura del CSV, más arriba) -- ese caso
    # nunca entra aquí tampoco. Se ejecuta ANTES de "tipos_ya_presentes"
    # (justo abajo) -- mismo motivo exacto que ya documentó el bloque de
    # arriba para `motivo_ruta`.
    if filas_por_archivo is not None:
        _grupos_destino: dict[tuple[str, str], list[dict[str, object]]] = {}
        for decision in decisiones:
            if str(decision.get("tipo", "")) == "DESTINO_NO_RESUELTO" and str(decision.get("campo", "")) == "despachar_a_crudo":
                _clave_grupo = (
                    str((decision.get("documento") or {}).get("archivo", "")),
                    str(decision.get("campo", "")),
                )
                _grupos_destino.setdefault(_clave_grupo, []).append(decision)
        _ids_destino_obsoletos: set[str] = set()
        for (_archivo_grupo, _campo_grupo), _grupo in _grupos_destino.items():
            if len(_grupo) < 2 or not _archivo_grupo:
                continue  # nada que desambiguar -- nunca toca una decisión única
            _fila_vigente_grupo = filas_por_archivo.get(_archivo_grupo)
            if _fila_vigente_grupo is None:
                continue
            _valor_vigente_grupo = str(_fila_vigente_grupo.get(_campo_grupo, "")).strip()
            for _decision_grupo in _grupo:
                if str(_decision_grupo.get("valor_documental", "")).strip() != _valor_vigente_grupo:
                    _ids_destino_obsoletos.add(str(_decision_grupo.get("decision_id", "")))
        if _ids_destino_obsoletos:
            decisiones = [
                decision for decision in decisiones
                if str(decision.get("decision_id", "")) not in _ids_destino_obsoletos
            ]
    # Bloque R2 -- COHERENCIA ENTRE PROBLEMAS, ESTADO Y REVISIÓN ACCIONABLE:
    # hasta este punto `decisiones` sólo trae lo que YA existía -- nunca se
    # genera una decisión nueva desde cero para un documento recién
    # procesado que nunca tuvo una. Los detectores de ORIGEN_NO_CONFIRMADO/
    # DESTINO_NO_RESUELTO/CLIENTE_AUSENTE son correctos y ya se usan desde
    # Mobile y la revalidación manual (`atlas_core.mobile`/
    # `atlas_core.revalidacion_documental`) -- pero el lote real de Desktop
    # (`analizar_guias_masivo.py` -> `procesar_carpeta` ->
    # `detectar_decisiones_documento`) nunca los llamaba, así que un
    # problema real (origen contradictorio, destino sin resolver/
    # contaminado, cliente ausente) podía quedar en REQUIERE_REVISION para
    # siempre sin ninguna ficha en Revisión de Atlas (casos reales:
    # 464170/464479 -- origen; 464493/464511 -- destino MULTIPLES_
    # UBICACIONES_DISPERSAS; 464491/464264 -- destino contaminado; 464265
    # -- cliente ausente). Las candidatas se agregan AQUÍ, ANTES del bucle
    # de reconciliación de abajo -- nunca directo a `resultado` -- para que
    # pasen por EXACTAMENTE las mismas supresiones que ya existen (obra ya
    # con relación confirmada, motivo obsoleto, cliente==obra, etc.); una
    # decisión fresca que ya está resuelta por evidencia de catálogo se
    # suprime igual que si hubiera sido persistida antes. `generar_
    # artefacto` deduplica por `decision_id` contra el ledger -- llamar
    # esto en cada corrida es idempotente.
    if filas_por_guia is not None:
        tipos_ya_presentes: dict[str, set[str]] = {}
        for decision_existente in decisiones:
            guia_existente = str((decision_existente.get("documento") or {}).get("numero_guia", ""))
            tipos_ya_presentes.setdefault(guia_existente, set()).add(str(decision_existente.get("tipo", "")))
        # Con alcance causal, sólo se preguntan cosas nuevas de las guías del
        # alcance (caso 483169: atender otra guía publicaba sus preguntas).
        guias_alcance = guias_en_alcance(ruta_dataset)
        for numero_guia, fila_actual in filas_por_guia.items():
            if guias_alcance is not None and numero_guia not in guias_alcance:
                continue
            archivo_fila = str(fila_actual.get("archivo") or numero_guia)
            tipos_de_esta_guia = tipos_ya_presentes.setdefault(numero_guia, set())
            for nueva in (
                detectar_decision_origen_no_confirmado(
                    archivo=archivo_fila, fila=fila_actual, plantas=plantas_vigentes,
                ),
                detectar_decision_destino_no_resuelto(
                    archivo=archivo_fila, fila=fila_actual, carpeta_catalogos=carpeta_catalogos,
                    intentos_misma_evidencia=intentos_por_guia.get(numero_guia, 0),
                    guias_direccion_confirmada=guias_direccion_confirmada,
                ),
                detectar_decision_destino_contaminado_documental(
                    archivo=archivo_fila, fila=fila_actual, carpeta_catalogos=carpeta_catalogos,
                ),
                detectar_decision_cliente_ausente(archivo=archivo_fila, fila=fila_actual),
            ):
                if nueva is None:
                    continue
                tipo_nueva = str(nueva.get("tipo", ""))
                if tipo_nueva in tipos_de_esta_guia:
                    continue
                tipos_de_esta_guia.add(tipo_nueva)
                decisiones.append(nueva)

    decisiones_lista = actualizar_contrato_vehiculos_persistidos(decisiones)
    resultado: list[dict[str, object]] = []
    for original in decisiones_lista:
        decision = dict(original)
        if str(decision.get("decision_id", "")) in ids_terminales:
            continue
        if motivos_por_guia is not None:
            motivos_decision = {str(m) for m in (decision.get("motivos") or [])}
            if motivos_decision and motivos_decision <= codigos_motivo_documental:
                numero_guia_decision = str((decision.get("documento") or {}).get("numero_guia", ""))
                motivos_fila = motivos_por_guia.get(numero_guia_decision)
                if motivos_fila is not None and not (motivos_decision & motivos_fila):
                    continue  # el motivo que originó esta decisión ya no está en el dataset
        tipo = decision.get("tipo")
        if tipo == "ALIAS_CANDIDATO" and "RUT_EXACTO_ALIAS_NO_CONFIRMADO" in (decision.get("motivos") or ()):
            rut_exacto = rut_documental_de_decision_cliente(decision)
            cliente_exacto = _identidad_cliente_por_rut(carpeta, rut_exacto) if rut_exacto else None
            identidad_id = str((decision.get("identidad_resuelta") or {}).get("entidad_id", ""))
            if cliente_exacto is not None and cliente_exacto.cliente_id == identidad_id:
                continue
        contexto = dict(decision.get("contexto") or {})
        cliente_id_contexto = str(contexto.get("cliente_id") or "")
        cliente_vigente_contexto = clientes_por_id.get(cliente_id_contexto)
        if cliente_vigente_contexto is not None:
            contexto["cliente_canonico"] = cliente_vigente_contexto.razon_social
            decision["contexto"] = contexto

        if tipo == "OBRA_DESCONOCIDA":
            cliente_canonico = contexto.get("cliente_canonico")
            cliente_id = contexto.get("cliente_id")
            if cliente_canonico:
                claves_cliente = {normalizar_nombre_obra(str(cliente_canonico))}
                cliente_vigente = clientes_por_id.get(str(cliente_id)) if cliente_id else None
                if cliente_vigente is not None:
                    claves_cliente.add(normalizar_nombre_obra(cliente_vigente.razon_social))
                    claves_cliente.update(
                        normalizar_nombre_obra(alias) for alias in cliente_vigente.aliases
                    )
                obra_texto = str(decision.get("valor_documental", ""))
                # Bloque REVISIONES ESTANCADAS (caso real 473309) -- además
                # de la coincidencia EXACTA de arriba, un texto documental
                # que es una lectura OCR levemente degradada del propio
                # cliente (evidencia independiente: RUT documental ya
                # coincidió contra catálogo) tampoco es una obra nueva --
                # ver `coincide_con_cliente_por_variacion_ortografica_menor`
                # (deliberadamente distinta de la comparación obra-vs-obra:
                # acá no hay dos entidades reales entre las que elegir,
                # sólo el propio cliente ya resuelto).
                if normalizar_nombre_obra(obra_texto) in claves_cliente or any(
                    coincide_con_cliente_por_variacion_ortografica_menor(obra_texto, clave)
                    for clave in claves_cliente
                ):
                    continue  # cliente==obra: no hay obra nueva que preguntar
                # R3.3.1: obra = identidad GLOBAL -- ya no se filtra por
                # cliente_id. Si la obra ya existe para CUALQUIER cliente
                # (p. ej. otro cliente la registró después de que este
                # artefacto se generó), se descarta la pregunta.
                obra_coincidente = next(
                    (
                        o for o in obras_existentes
                        if o.estado_vigencia == EstadoVigencia.ACTIVO.value
                        and normalizar_nombre_obra(obra_texto) in {
                            normalizar_nombre_obra(o.nombre_canonico),
                            *(normalizar_nombre_obra(alias) for alias in o.aliases_documentales),
                        }
                    ),
                    None,
                )
                if obra_coincidente is not None:
                    # R3.4.2: la obra ya no es la pregunta -- pero puede
                    # faltar la pregunta de destino que
                    # `detectar_decisiones_documento` no pudo generar en su
                    # momento porque, cuando se procesó este documento, la
                    # obra todavía no existía. `generar_artefacto` filtra
                    # después contra el ledger, así que una decisión ya
                    # terminal (CONFIRMAR/NO_CONFIRMAR) nunca resucita aquí.
                    if catalogo_obras is not None:
                        siguiente = decision_destino_para_obra_registrada(
                            obra=obra_coincidente,
                            cliente_id=str(cliente_id or ""),
                            cliente_canonico=str(cliente_canonico or obra_coincidente.nombre_canonico),
                            destino_documental=contexto.get("destino_documental", ""),
                            documento=decision.get("documento"),
                            catalogo_obras=catalogo_obras,
                        )
                        if siguiente is not None:
                            resultado.append(siguiente)
                    continue

        if tipo == "DESTINO_SIN_CONFIRMAR":
            # R3.4: si la obra referenciada ya tiene una relación CONFIRMADA
            # con algún destino (global -- sin exigir cliente), la pregunta
            # ya quedó resuelta -- por esta guía o por cualquier otra.
            entidad_id = (decision.get("identidad_resuelta") or {}).get("entidad_id")
            obra_canonica = (decision.get("contexto") or {}).get("obra_canonica")
            nombre_obra = str(obra_canonica or "")
            if not nombre_obra and entidad_id:
                obra_actual = next((o for o in obras_existentes if o.obra_id == entidad_id), None)
                nombre_obra = obra_actual.nombre_canonico if obra_actual is not None else ""
            contexto_destino = decision.get("contexto") or {}
            # Las tarjetas persistidas por la versión anterior usaban el
            # nombre de la obra como `valor_documental` incluso cuando el
            # documento no traía destino. Si el contexto explícito confirma
            # esa ausencia, no existe una relación que preguntar: se retira
            # al reconciliar en vez de conservar una revisión espuria.
            if (
                "destino_documental" in contexto_destino
                and str(contexto_destino.get("destino_documental") or "").strip() in _AUSENTES
            ):
                continue
            resuelta = bool(
                nombre_obra and catalogo_obras is not None
                and catalogo_obras.resolver_obra_destino_confirmada_global(nombre_obra=nombre_obra) is not None
            )
            # Bloque SINCRONIZACIÓN OPERACIONAL 472593 -- mismo patrón ya
            # corregido en Destinos Internos V1 (procesamiento_masivo.
            # _corroborar_obra_destino_confirmada) y ya usado más abajo
            # para DESTINO_NO_RESUELTO (familia AUSIN SAN BERNARDO): dos
            # confirmaciones humanas/de evidencia DISTINTAS sobre variantes
            # de texto OCR de la MISMA dirección real dejan a la obra con
            # DOS relaciones CONFIRMADAS -- evidencia REDUNDANTE, nunca una
            # contradicción -- y el resolver estricto de arriba se
            # abstiene. Se intenta `listar_destinos_confirmados_para_obra`
            # (sin exigir unicidad) y se suprime la pregunta sólo si la
            # dirección documental coincide LITERALMENTE (normalizada,
            # nunca fuzzy) con CUALQUIERA de los destinos confirmados --
            # nunca "el primero" ni "el más nuevo". Caso real: guía 472593
            # (PRODALAM SA / EMPRESA CONST SIGRO / Avda Irarrázaval 5497).
            if not resuelta and nombre_obra and catalogo_obras is not None:
                destino_documental_decision = str(
                    (decision.get("contexto") or {}).get("destino_documental")
                    or decision.get("valor_documental") or ""
                )
                if destino_documental_decision:
                    texto_documental = normalizar_nombre_destino(destino_documental_decision)
                    destinos_confirmados_obra = catalogo_obras.listar_destinos_confirmados_para_obra(
                        nombre_obra=nombre_obra
                    )
                    resuelta = any(
                        (calle := normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion)))
                        and _direccion_confirmada_para_pregunta(calle, texto_documental, destino.comuna)
                        for destino in destinos_confirmados_obra
                    )
            # Bloque REVISIONES ESTANCADAS -- casos reales 472008 / 472227:
            # para ESTA guía ya existe una relación obra<->destino
            # CONFIRMADA a nivel CONFIRMACION_HUMANA cuya evidencia la cita
            # explícitamente, pero el `destino_documental` de la tarjeta
            # quedó como un texto OCR distinto tras una reextracción
            # ("Jefe de Adquisiciones ...", "0114B" vs "O1148"), así que
            # la coincidencia LITERAL de calle de arriba no lo veía. Sólo
            # se suprime si la fila vigente de esa guía está
            # operacionalmente limpia (ruta calculada, sin revisión,
            # estado OK) -- una contradicción real conserva
            # REQUIERE_REVISION y no pasa este filtro.
            if not resuelta and entidad_id and filas_por_guia is not None:
                numero_guia_decision = str((decision.get("documento") or {}).get("numero_guia", ""))
                obras_confirmadas_guia = obras_relacion_confirmada_por_guia.get(
                    numero_guia_decision, set()
                )
                fila_guia = filas_por_guia.get(numero_guia_decision) or {}
                fila_limpia = (
                    str(fila_guia.get("estado_ruta", "")).strip() == "RUTA_CALCULADA"
                    and str(fila_guia.get("indicador_revision", "")).strip() == "OK"
                    and str(fila_guia.get("estado_operacional", "")).strip() == "OK"
                )
                if str(entidad_id) in obras_confirmadas_guia and fila_limpia:
                    resuelta = True
            if resuelta:
                continue
            obra_actual = next((o for o in obras_existentes if o.obra_id == entidad_id), None)
            if obra_actual is not None:
                identidad = dict(decision.get("identidad_resuelta") or {})
                identidad.update({
                    "entidad_id": obra_actual.obra_id,
                    "valor_canonico": obra_actual.nombre_canonico,
                })
                decision["identidad_resuelta"] = identidad
                contexto.update({
                    "obra_id": obra_actual.obra_id,
                    "obra_canonica": obra_actual.nombre_canonico,
                })
                decision["contexto"] = contexto

        if tipo == "DESTINO_NO_RESUELTO":
            # Bloque RESOLUCIÓN R19 -- caso real 472037: si `motivo_ruta`
            # de la fila actual ya no coincide (por código base) con el
            # motivo que originó ESTA decisión, la evidencia quedó
            # obsoleta -- se descarta; si el problema de destino sigue
            # vigente con causa fresca, la próxima detección publica una
            # tarjeta nueva con evidencia al día (nunca deja dos tarjetas
            # para la misma guía, una viva y una fantasma).
            # Bloque R2 -- esta comparación sólo tiene sentido para
            # decisiones cuya evidencia realmente viene de `motivo_ruta`
            # (`detectar_decision_destino_no_resuelto`). Una decisión
            # `DESTINO_NO_RESUELTO` originada en `motivos_revision_
            # documento` (`detectar_decision_destino_contaminado_
            # documental`, ej. DESTINO_CONTAMINADO_POR_OTRA_SECCION) casi
            # siempre tiene `motivo_ruta` vacío o irrelevante (el routing
            # puede haber "funcionado" con el texto contaminado) -- sin
            # este resguardo, `motivo_actual_fila` (vacío) nunca coincide
            # y la tarjeta se descartaría como falsamente "obsoleta" en
            # cuanto se genera (caso real 464491/464264). Esas decisiones
            # ya están protegidas por el chequeo genérico de arriba
            # (`codigos_motivo_documental`/`motivos_por_guia`).
            motivos_decision_ruta = {str(m) for m in (decision.get("motivos") or [])}
            # Bloque CONVERGENCIA POST LOTE 2 -- incluye también los
            # motivos "agotables" (`MOTIVOS_DESTINO_TECNICO_AGOTABLE`,
            # p. ej. `COORDENADA_NO_CONFIRMADA`): una tarjeta publicada tras
            # agotar los reintentos automáticos es igual de descartable si
            # el motivo de la fila cambia por cualquier vía (p. ej. una
            # decisión humana aplicada a otra evidencia del mismo
            # documento) -- misma lógica de R19, ningún motivo nuevo.
            es_motivo_de_ruta = bool(motivos_decision_ruta) and motivos_decision_ruta <= (
                MOTIVOS_DESTINO_NO_RESUELTO | MOTIVOS_DESTINO_TECNICO_AGOTABLE
            )
            if es_motivo_de_ruta and motivo_ruta_por_guia is not None:
                numero_guia_decision = str((decision.get("documento") or {}).get("numero_guia", ""))
                motivo_actual_fila = motivo_ruta_por_guia.get(numero_guia_decision)
                if motivo_actual_fila is not None and motivo_actual_fila not in motivos_decision_ruta:
                    continue
            # Bloque SEPARAR CONOCIMIENTO DE DESTINO DE RESOLUCIÓN TÉCNICA
            # DE RUTA -- caso real 464746 (CAM. EL NOVICIADO LAMPA LAMPA):
            # `GEOCODIFICACION_DEMASIADO_GENERICA` es un problema puro de
            # PRECISIÓN de ruteo (la dirección nunca trajo número de
            # calle -- nada que corregir) cuando la relación obra<->
            # destino de ESTA guía ya está CONFIRMADA a nivel
            # CONFIRMACION_HUMANA y coincide literalmente con el propio
            # `despachar_a_crudo`. La identidad ya está respondida: nunca
            # se vuelve a preguntar "¿cuál es el destino?" sólo porque el
            # geocodificador no puede ubicar un número que el documento
            # nunca trajo -- el problema de ruta sigue vivo en el
            # dataset (`motivo_ruta`/`estado_ruta` intactos), sólo se
            # retira la pregunta humana duplicada.
            if (
                motivos_decision_ruta == {_MOTIVO_DESTINO_DEMASIADO_GENERICO}
                and str((decision.get("documento") or {}).get("numero_guia", "")) in guias_destino_generico_confirmado
            ):
                continue
            # Bloque CIERRE QUIRÚRGICO DE REVISIONES -- caso real 464717
            # (obra AMERICAN SCREW CHILE SPA): una tarjeta
            # DESTINO_NO_RESUELTO nacida de "Corregir destino"
            # (`detectar_decision_destino_no_resuelto(forzar=True)` sin
            # ningún motivo técnico que citar -> `motivos =
            # ["CORRECCION_MANUAL_LOGISTICA"]`) NO entra en la comprobación
            # de obsolescencia R19 de arriba (`es_motivo_de_ruta` es False:
            # ese marcador no vive en `MOTIVOS_DESTINO_NO_RESUELTO`) ni en
            # el chequeo genérico de motivos documentales -- así que cuando
            # el problema real que la originó se resuelve DESPUÉS por vía
            # automática (aquí: `OBRA_DESTINO_SIN_CORROBORAR` retirado
            # porque la entrega es a la sede del propio cliente, ruta 35,3
            # km / 49 min, `estado_operacional` OK), la tarjeta quedaba
            # viva para siempre sin ninguna vía que la cerrara.
            #
            # No se puede distinguir por estado "recién forzada" de "vieja
            # y olvidada" (ambas pueden tener ruta calculada -- "Corregir
            # destino" existe justamente para el caso ruta-OK-pero-destino-
            # equivocado). Por eso el cierre exige una corroboración
            # POSITIVA e inequívoca de que el destino vigente ya no es el
            # que Javier venía a corregir: la fila está enteramente limpia
            # (`indicador_revision`/`estado_operacional` OK, ruta
            # calculada) Y la entrega es a la SEDE DEL PROPIO CLIENTE
            # (`obra_destino` normaliza EXACTO a `cliente`, ambos no
            # vacíos -- la misma regla R4.8 que ya retira
            # `OBRA_DESTINO_SIN_CORROBORAR`). Una tarjeta cuya fila sólo
            # tiene un geocode sin corroborar se CONSERVA -- nunca se
            # oculta una pregunta que podría seguir siendo real. El ledger
            # de auditoría queda intacto (esto sólo saca la pregunta viva
            # de la bandeja).
            if (
                filas_por_guia is not None
                and motivos_decision_ruta == {"CORRECCION_MANUAL_LOGISTICA"}
            ):
                numero_guia_decision = str((decision.get("documento") or {}).get("numero_guia", ""))
                fila_correccion_manual = filas_por_guia.get(numero_guia_decision) or {}
                cliente_fila = normalizar_nombre_destino(str(fila_correccion_manual.get("cliente", "")))
                obra_fila = normalizar_nombre_destino(str(fila_correccion_manual.get("obra_destino", "")))
                fila_enteramente_limpia = (
                    str(fila_correccion_manual.get("estado_ruta", "")).strip() == "RUTA_CALCULADA"
                    and str(fila_correccion_manual.get("indicador_revision", "")).strip() == "OK"
                    and str(fila_correccion_manual.get("estado_operacional", "")).strip() == "OK"
                )
                entrega_a_sede_propia = bool(cliente_fila) and cliente_fila == obra_fila
                if fila_enteramente_limpia and entrega_a_sede_propia:
                    continue
            # Bloque B1 EXPOSICIÓN -- refresca el hallazgo B1 de una
            # decisión YA PUBLICADA: si B1 investigó DESPUÉS de que esta
            # tarjeta se publicó (`resultado_atlas_ia_json` cambió), el
            # contexto viejo (sin hallazgo, o con uno desactualizado) se
            # reemplaza -- `decision_id` no cambia por esto (el hallazgo
            # nunca participa del hash), así que nunca aparece como una
            # tarjeta duplicada.
            if filas_por_guia is not None:
                numero_guia_decision = str((decision.get("documento") or {}).get("numero_guia", ""))
                fila_actual = filas_por_guia.get(numero_guia_decision)
                for clave in tuple(contexto):
                    if clave.startswith("b1_"):
                        del contexto[clave]
                if fila_actual is not None:
                    # Bloque R21 -- mismo caso real 472640: `cliente_
                    # canonico`/`obra_canonica` se fijaron en el contexto al
                    # momento de la detección original (ver
                    # `detectar_decision_destino_no_resuelto`/`_contaminado_
                    # documental`, ambas copian `fila["cliente"]`/`fila[
                    # "obra_destino"]` tal cual) -- si esos campos del
                    # documento se corrigieron DESPUÉS (p. ej. una
                    # reextracción resolvió el cliente), la tarjeta seguía
                    # mostrando el valor viejo aunque el resto del sistema
                    # ya tuviera el dato correcto. Ninguno de los dos
                    # participa de `decision_id` (sólo campo/valor_
                    # documental/evidencias lo hacen) -- refrescarlos aquí,
                    # en el mismo lugar que ya refresca el hallazgo B1, no
                    # cambia qué tarjeta es ésta, sólo pone al día su
                    # presentación. El refresco por `cliente_id` de más
                    # arriba (`cliente_vigente_contexto`) no cubre este caso
                    # porque estas dos decisiones nunca guardaron
                    # `cliente_id` -- sólo el texto plano.
                    #
                    # SÓLO se refresca una clave que la decisión YA traía
                    # (`in contexto`) -- nunca se inyecta `obra_canonica`
                    # de la nada en una decisión que nunca la tuvo. Una
                    # decisión sin `obra_canonica` propio nunca pasó por
                    # el detector real (p. ej. una construida a mano en un
                    # test, o un artefacto de un esquema anterior a R3.1.3)
                    # y agregar la clave aquí activaría, sin evidencia
                    # real detrás, la supresión "obra ya tiene destino
                    # confirmado" de más abajo -- regresión real detectada
                    # en `test_bug_perdida_decision_multiguia.py::test_
                    # caso_c_evidencia_real_resuelve_solo_la_decision_
                    # correspondiente` (decisión sin `contexto` que
                    # empezaba a suprimirse por una obra/destino que nunca
                    # formó parte de su propia evidencia).
                    if "cliente_canonico" in contexto:
                        contexto["cliente_canonico"] = str(fila_actual.get("cliente", ""))
                    if "obra_canonica" in contexto:
                        contexto["obra_canonica"] = str(fila_actual.get("obra_destino", ""))
                    # Bloque OBRA AUSENTE (Codex 472477) -- a diferencia de
                    # `obra_canonica`/`cliente_canonico` (arriba), esta
                    # bandera es pura metadata para Desktop: NINGUNA
                    # supresión de este bloque la consulta, así que
                    # inyectarla/retirarla contra el estado VIGENTE de la
                    # fila es seguro incluso en una decisión publicada
                    # antes de que este bloque existiera -- nunca activa
                    # la supresión "obra ya tiene destino confirmado" de
                    # más abajo (ésa sigue mirando sólo `obra_canonica`).
                    if _obra_esta_ausente(str(fila_actual.get("obra_destino", ""))):
                        contexto["obra_ausente"] = True
                    else:
                        contexto.pop("obra_ausente", None)
                    hallazgo = resumen_hallazgo_b1(
                        fila_actual, dominio="DESTINO", campo=str(decision.get("campo", "despachar_a_crudo")),
                    )
                    if hallazgo:
                        contexto.update(hallazgo)
                decision["contexto"] = contexto
            # Bloque R13 -- caso real 472238/472239 (VISTA CLARA 2351
            # CERRILLOS, misma obra que 472099, ya confirmada por Javier):
            # "¿es correcta esta dirección?" ya tiene respuesta humana
            # (la obra global ya tiene una relación CONFIRMADA con algún
            # destino) -- no hace falta preguntarlo otra vez sólo porque
            # el proveedor de rutas siga sin poder geocodificarla (eso
            # sigue visible aparte, vía `estado_ruta`/`motivo_ruta` en el
            # reporte, nunca oculto). Mismo criterio ya usado arriba para
            # DESTINO_SIN_CONFIRMAR -- global, sin exigir cliente_id.
            #
            # Bloque RESOLUCIÓN R18 -- causa raíz real de una supresión
            # FALSA (caso real 472044, obra "EMPRESA CONSTRUCTORA MENA Y"):
            # una obra puede despachar a MÁS DE UN destino real distinto
            # (esta misma obra ya tenía "CAM. EL NOVICIADO LAMPA LAMPA"
            # confirmado para OTRA guía, mientras ÉSTA trae "PUERTA DEL SOL
            # 83 LAS CONDES" -- un lugar completamente distinto). Suprimir
            # sólo porque la obra TIENE alguna relación confirmada,
            # cualquiera sea, silenciaba una pregunta genuina sobre una
            # dirección que Javier NUNCA confirmó. Ahora sólo se suprime
            # cuando el destino confirmado coincide LITERALMENTE (mismo
            # criterio exacto que Vía A,
            # `rutas.destino_entrega._destino_confirmado_coincide_texto`)
            # con el texto documental de ESTA decisión -- si no coincide,
            # sigue siendo una pregunta real y distinta.
            #
            # Bloque REGENERACIÓN B1 -- causa raíz real de la reaparición
            # de 460807/472008 (familia AUSIN SAN BERNARDO): dos
            # confirmaciones humanas/de evidencia DISTINTAS (Bloques R13 y
            # R19) sobre variantes de texto OCR de la MISMA dirección real
            # dejaron a la obra con DOS relaciones CONFIRMADAS -- evidencia
            # REDUNDANTE, nunca una contradicción. `resolver_obra_destino_
            # confirmada_global` exige EXACTAMENTE una relación confirmada
            # (correcto para elegir UN destino operacional a usar en
            # rutas), así que ante dos empezó a devolver `None` -- "no hay
            # relación confirmada" es lo opuesto de lo que pasó realmente
            # (hay DOS). Se reemplaza por `listar_destinos_confirmados_
            # para_obra` (sin exigir unicidad) y se suprime si CUALQUIERA
            # de los destinos confirmados coincide literalmente -- nunca
            # sólo "el primero" ni "el más nuevo".
            #
            # Bloque CIERRE OPERACIONAL DE PENDIENTE_TECNICO -- caso real
            # 464715 (obra "CONSTRUCTORA INMOBILIARIA E", destino "AV.
            # VICUÑA MACKENNA 3451 ..." con relación pero degradado): la
            # relación destino existe, su texto coincide LITERALMENTE con
            # el de esta decisión... pero el `Destino` quedó degradado --
            # `estado_calidad=PENDIENTE`, sin lat/lon -- y la ruta sigue en
            # un callejón sin salida (`MULTIPLES_UBICACIONES_DISPERSAS`).
            # Una relación así NO es una respuesta a "¿cuál es la dirección
            # real?": nunca se resolvió a un punto usable ni la confirmó un
            # humano vía REGISTRAR_DIRECCION. Suprimir la tarjeta por "la
            # obra ya tiene destino confirmado" dejaría el viaje
            # INCOMPLETO_TECNICO en silencio. Sólo se suprime cuando el
            # destino que coincide es utilizable: `estado_calidad`
            # CONFIRMADO (lo que deja `aplicar_decision_obra` al registrar
            # una dirección humana -- el caso que R13/R18/B1 cubren) o con
            # coordenadas reales.
            obra_canonica_destino = str((decision.get("contexto") or {}).get("obra_canonica", ""))
            if obra_canonica_destino and catalogo_obras is not None:
                texto_documental = normalizar_nombre_destino(str(decision.get("valor_documental", "")))
                destinos_confirmados_obra = catalogo_obras.listar_destinos_confirmados_para_obra(
                    nombre_obra=obra_canonica_destino
                )
                # Bloque CIERRE QUIRÚRGICO DE REVISIONES -- caso real 464784
                # (URUGUAY 15, obra CONSTRUCTORA ALTIUS SPA):
                # `aplicar_decision_obra`/REGISTRAR_DIRECCION deja el
                # `Destino` en `estado_calidad=CONFIRMADO` AUNQUE la
                # geocodificación de esa misma dirección siga sin dar un
                # punto usable ("URUGUAY 15" -> "Uruguay 1545",
                # `GEOCODIFICACION_NUMERO_INCOMPATIBLE`). Un Destino
                # CONFIRMADO SIN coordenadas propias cuya fila vigente
                # sigue en un callejón de DESTINO (`motivo_ruta` en
                # `MOTIVOS_DESTINO_NO_RESUELTO` y sin ruta calculada) NO
                # responde "¿dónde queda?" -- suprimir la tarjeta aquí
                # dejaría el viaje como pendiente técnico invisible (nunca
                # se autorresuelve: el proveedor seguirá devolviendo 1545).
                # Sólo cuenta como utilizable un Destino con coordenadas
                # reales, o una fila que YA tiene `estado_ruta=
                # RUTA_CALCULADA` (ahí la pregunta está de verdad cerrada).
                # Sin `ruta_dataset` (`filas_por_guia is None`) se conserva
                # el criterio previo (CONFIRMADO o coordenadas), compatible
                # con todos los llamadores que no lo pasan.
                #
                # Bloque GEOGRAFÍA 2B -- cambio de política deliberado sobre
                # el "Cierre Quirúrgico": antes, si el humano respondía ESTA
                # guía (REGISTRAR_DIRECCION en el ledger) y la ruta seguía
                # sin calcularse, la tarjeta se MANTENÍA viva "para que no
                # quedara pendiente técnico invisible" (464784/URUGUAY 15).
                # Ya no es invisible: `pendientes_tecnicos.json` ahora lleva
                # `estado_espera=ESPERANDO_EVIDENCIA_NUEVA` + causa
                # explícita. Volver a preguntar una dirección que el humano
                # ya confirmó (y que el geocodificador aún no ubica) es
                # exactamente la "tarjeta falsa" que 2B prohíbe -- se
                # suprime igual que cuando la relación vino de una guía
                # hermana. El ruteo fallido se ve aparte vía `estado_ruta`.
                numero_guia_destino = str((decision.get("documento") or {}).get("numero_guia", ""))
                fila_destino = (
                    filas_por_guia.get(numero_guia_destino) if filas_por_guia is not None else None
                )
                ruta_ya_calculada = (
                    fila_destino is not None
                    and str(fila_destino.get("estado_ruta", "")).strip() == "RUTA_CALCULADA"
                )
                coincidentes = [
                    destino for destino in destinos_confirmados_obra
                    if (calle := normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion)))
                    and direccion_confirmada_coincide(calle, texto_documental)
                ]
                # Tarjeta de un AGOTABLE que ya agotó sus reintentos: el
                # humano confirmó la IDENTIDAD del destino, pero ese destino
                # nunca tuvo ubicación ruteable (sin coordenadas, ruta sin
                # calcular) y nadie registró aún una dirección ubicable para
                # ESTA guía. La pregunta que queda es otra -- dónde queda --
                # y suprimirla dejaría el pendiente anunciando una acción
                # humana sin ninguna tarjeta.
                falta_ubicacion_de_identidad_confirmada = (
                    bool(motivos_decision_ruta)
                    and motivos_decision_ruta <= MOTIVOS_DESTINO_TECNICO_AGOTABLE
                    and bool(coincidentes)
                    and not ruta_ya_calculada
                    and numero_guia_destino not in guias_direccion_confirmada
                    and all(d.latitud is None or d.longitud is None for d in coincidentes)
                )
                if falta_ubicacion_de_identidad_confirmada and numero_guia_destino in _guias_espera_tecnica():
                    # Política ESPERA TÉCNICA: identidad confirmada por un
                    # humano, sin ambigüedad, sólo falta ubicarla -- no se
                    # vuelve a pedir la dirección; el pendiente técnico
                    # queda esperando evidencia nueva (ver
                    # `guias_destino_confirmado_sin_ubicacion_ruteable`).
                    continue
                if falta_ubicacion_de_identidad_confirmada:
                    decision["contexto"] = {
                        **(decision.get("contexto") or {}),
                        "identidad_destino_confirmada": True,
                        "falta": "UBICACION_RUTEABLE",
                    }
                elif any(
                    (destino.latitud is not None and destino.longitud is not None)
                    or ruta_ya_calculada
                    or str(getattr(destino, "estado_calidad", "")) == "CONFIRMADO"
                    for destino in coincidentes
                ):
                    continue

        if tipo == "ORIGEN_NO_CONFIRMADO" and filas_por_guia is not None:
            # Bloque CORRECCIÓN ESTRUCTURAL DE ORIGEN DOCUMENTAL AZA --
            # causa raíz real (472648): a diferencia de
            # DESTINO_NO_RESUELTO/R19 arriba, aquí el propio `motivo_ruta`
            # de la fila NO cambió de texto (sigue siendo la misma
            # contradicción ya detectada) -- lo que cambió fue la
            # POLÍTICA de `detectar_decision_origen_no_confirmado` sobre
            # cómo interpretarlo (una planta INCOMPATIBLE ya no se ofrece
            # como candidato). Comparar sólo el código de motivo, como
            # hace R19, no habría detectado nada obsoleto. En vez de eso,
            # se vuelve a ejecutar el MISMO detector -- fuente de verdad
            # única, nunca una copia paralela de su lógica -- contra la
            # fila y el catálogo de plantas VIGENTES; si sigue habiendo
            # una pregunta real, se adopta su resultado completo
            # (candidatos/motivos/evidencias ya recalculados, nunca sólo
            # los campos de presentación); si la evidencia ya no sostiene
            # ninguna pregunta (`None`), la tarjeta se retira -- nunca
            # queda una sugerencia ya descartada por la propia regla.
            numero_guia_decision = str((decision.get("documento") or {}).get("numero_guia", ""))
            fila_actual = filas_por_guia.get(numero_guia_decision)
            if fila_actual is not None:
                decision_fresca = detectar_decision_origen_no_confirmado(
                    archivo=str((decision.get("documento") or {}).get("archivo", numero_guia_decision)),
                    fila=fila_actual, plantas=plantas_vigentes,
                )
                if decision_fresca is None:
                    continue
                decision = decision_fresca

        if tipo == "CLIENTE_CANDIDATO":
            # Bloque REVISIÓN DE ATLAS -- AUDITORÍA Y RESOLUCIÓN AUTÓNOMA V1
            # -- causa raíz real (472593): `CLIENTE_CANDIDATO` se genera por
            # coincidencia de NOMBRE (`motivos=("NOMBRE_SIN_RUT_CORROBORABLE",)`)
            # exactamente cuando, al momento de esa detección, no había un
            # RUT documental disponible/válido -- pero nunca se reconcilia
            # después contra evidencia RUT que llegue más tarde (a
            # diferencia de OBRA_DESCONOCIDA/DESTINO_SIN_CONFIRMAR arriba,
            # que sí se revisan cada vez). Si la fila vigente de ESTE
            # documento (`ruta_dataset`) ya trae hoy un `rut_cliente` válido
            # que resuelve al MISMO cliente que esta decisión ya proponía
            # como candidato, la pregunta quedó respondida por evidencia más
            # fuerte (RUT, no nombre) -- se retira. Si el RUT resuelve a un
            # cliente DISTINTO, es una contradicción real: nunca se
            # autoaplica, la tarjeta se conserva tal cual para que un humano
            # la resuelva.
            if filas_por_guia is not None:
                numero_guia_decision = str((decision.get("documento") or {}).get("numero_guia", ""))
                fila_actual = filas_por_guia.get(numero_guia_decision)
                rut_cliente_fila = str((fila_actual or {}).get("rut_cliente", "")).strip()
                entidad_id_decision = str((decision.get("identidad_resuelta") or {}).get("entidad_id", ""))
                if rut_cliente_fila and validar_rut_chileno(rut_cliente_fila).estado == EstadoValidacion.VALIDO:
                    cliente_por_rut = _identidad_cliente_por_rut(carpeta, rut_cliente_fila)
                    if cliente_por_rut is not None and cliente_por_rut.cliente_id == entidad_id_decision:
                        continue
                # Bloque REVISIONES ESTANCADAS -- caso real 472037: un
                # humano YA confirmó el cliente de ESTA guía en el ledger
                # (CLIENTE_CANDIDATO/CONFIRMAR) a la MISMA identidad que
                # esta decisión propone. Una reextracción posterior varió
                # el `valor_documental` ("COMERCIAL" -> "CONERCIAL", una
                # letra) y `detectar_decisiones_documento` regeneró la
                # tarjeta con otro `decision_id`, que el ledger (empata por
                # `decision_id` exacto) no suprimía. La identidad no
                # cambió: no hay pregunta nueva. Se exige además que el
                # `cliente` vigente de la fila NO contradiga esa identidad
                # (mismo nombre canónico/alias) -- si la reextracción
                # aterrizó en OTRO cliente, es contradicción real y la
                # tarjeta se conserva.
                if entidad_id_decision in clientes_confirmados_por_guia.get(numero_guia_decision, set()):
                    cliente_catalogo = clientes_por_id.get(entidad_id_decision)
                    cliente_fila = normalizar_nombre_cliente(str((fila_actual or {}).get("cliente", "")))
                    nombres_identidad = set()
                    if cliente_catalogo is not None:
                        nombres_identidad.add(normalizar_nombre_cliente(cliente_catalogo.razon_social))
                        nombres_identidad.update(
                            normalizar_nombre_cliente(a) for a in cliente_catalogo.aliases
                        )
                    if not cliente_fila or cliente_fila in nombres_identidad:
                        continue

        if tipo == "VEHICULO_DESCONOCIDO":
            patente = normalizar_patente_vehiculo(str(decision.get("valor_documental") or ""))
            if patente in patentes_homologables:
                continue

        if tipo in TIPOS_ENTIDAD_DESCONOCIDA:
            # Bloque VEHÍCULO D1 -- si esta decisión ya trae `candidatos`
            # (sugerencia por asociación histórica de RUT, ver
            # `enriquecer_decisiones_vehiculo`), las acciones adicionales
            # se conservan -- nunca se pierden sólo porque OTRA decisión
            # no relacionada se aplicó y disparó esta regeneración (ver
            # `aplicar_decision_obra`, que llama esta función tras CADA
            # aplicación exitosa).
            base = list(ACCIONES_ENTIDAD_DESCONOCIDA)
            if tipo == "VEHICULO_DESCONOCIDO" and decision.get("candidatos"):
                indice = base.index("POSPONER") if "POSPONER" in base else len(base)
                base[indice:indice] = [a for a in ACCIONES_PATENTE_SUGERIDA if a not in base]
            decision["acciones_permitidas"] = base
        elif tipo == "DESTINO_SIN_CONFIRMAR":
            decision["acciones_permitidas"] = list(ACCIONES_DESTINO_SIN_CONFIRMAR)

        resultado.append(decision)
    if cache_memoizacion is not None:
        cache_memoizacion[firma_memoizacion] = resultado
    return resultado


def generar_artefacto(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
    decisiones: Iterable[Mapping[str, object]], ruta_salida: str | Path | None = None,
    reloj=lambda: datetime.now(timezone.utc),
) -> dict[str, object]:
    """Wrapper PROTEGIDO de `_generar_artefacto_sin_lock` -- para todo
    caller que NO sostenga ya `NOMBRE_LOCK_DECISIONES_PENDIENTES`.

    Bloque CONSISTENCIA OPERACIONAL: esta función sólo protege su PROPIA
    escritura -- no basta por sí sola si el caller lee la bandeja previa
    ANTES de adquirir el lock (la fusión en memoria seguiría siendo
    racy). Todo caller que hace "leer bandeja fresca -> fusionar ->
    publicar" debe envolver esa secuencia COMPLETA (lectura incluida) en
    `with bloqueo_sesion(<carpeta>, NOMBRE_LOCK_DECISIONES_PENDIENTES):`
    y usar `_generar_artefacto_sin_lock` (nunca este wrapper, que
    reintentaría adquirir el mismo lock no reentrante) para la escritura
    final dentro de esa misma sección crítica."""
    salida = Path(ruta_salida) if ruta_salida is not None else Path(ruta_dataset).parent / NOMBRE_ARTEFACTO
    with bloqueo_sesion(salida.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        return _generar_artefacto_sin_lock(
            ruta_dataset=ruta_dataset, carpeta_catalogos=carpeta_catalogos,
            decisiones=decisiones, ruta_salida=salida, reloj=reloj,
        )


def _generar_artefacto_sin_lock(
    *, ruta_dataset: str | Path, carpeta_catalogos: str | Path,
    decisiones: Iterable[Mapping[str, object]], ruta_salida: str | Path | None = None,
    reloj=lambda: datetime.now(timezone.utc),
) -> dict[str, object]:
    """Variante `_sin_lock`: la escritura cruda del artefacto, SIN
    adquirir ningún lock por su cuenta. Uso exclusivo de callers que YA
    sostienen `NOMBRE_LOCK_DECISIONES_PENDIENTES` (p. ej. el propio
    wrapper protegido de arriba, o cualquier caller que primero relee la
    bandeja fresca bajo ese mismo lock antes de fusionar). Cualquier
    otro caller debe usar `generar_artefacto` -- nunca esta función
    directamente."""
    # P0 18/12: las tarjetas que se reconstruyen desde el dataset (sin
    # lectura, transporte, lectura inconsistente) nunca se publican dos veces.
    from atlas_core.visibilidad_documentos import deduplicar
    decisiones = deduplicar(decisiones)
    dataset = Path(ruta_dataset)
    catalogos = Path(carpeta_catalogos)
    salida = Path(ruta_salida) if ruta_salida is not None else dataset.parent / NOMBRE_ARTEFACTO
    hashes = {}
    for clave, nombre in {
        "clientes": "clientes.json", "choferes": "choferes.json", "vehiculos": "vehiculos.json",
        "obras_destinos": "obras_destinos.json",
        "destinos_maestros": "destinos_maestros.json",
    }.items():
        ruta = catalogos / nombre
        hashes[clave] = _sha256(ruta) if ruta.is_file() else None
    ids_terminales: set[str] = set()
    ruta_ledger = salida.parent / "decisiones_aplicadas.json"
    try:
        ledger = json.loads(ruta_ledger.read_text(encoding="utf-8"))
        ids_terminales = {
            str(item.get("decision_id", "")) for item in ledger.get("aplicaciones", [])
            if item.get("accion") in {
                "REGISTRAR", "NO_REGISTRAR", "CONFIRMAR", "NO_CONFIRMAR",
                # Bloque ORIGEN D1: "NO_PUEDO_DETERMINAR" es terminal como
                # "NO_CONFIRMAR" -- un humano ya miró esta evidencia exacta
                # (forma parte del decision_id) y no pudo decidir; no debe
                # volver a preguntarse lo mismo mientras la evidencia no
                # cambie. "CONFIRMAR_PLANTA"/"SELECCIONAR_OTRA_PLANTA" son
                # terminales igual que "CONFIRMAR". Bloque VEHÍCULO D1:
                # "USAR_PATENTE_EXISTENTE"/"SELECCIONAR_OTRA_PATENTE" son
                # terminales por el mismo motivo -- confirmación humana
                # sobre evidencia ya vista.
                "CONFIRMAR_PLANTA", "SELECCIONAR_OTRA_PLANTA", "NO_PUEDO_DETERMINAR",
                "USAR_PATENTE_EXISTENTE", "SELECCIONAR_OTRA_PATENTE",
                # Una dirección y comuna que el humano acaba de registrar
                # responden definitivamente ESTA pregunta documental. Si el
                # geocoder o routing no logra ubicarla, ese fallo permanece
                # explícito en la fila (estado/motivo_ruta), pero no se debe
                # reabrir la misma tarjeta para pedir exactamente el mismo
                # dato. Una evidencia posterior distinta produce otro
                # decision_id y sigue siendo revisable.
                "REGISTRAR_DIRECCION",
                # El peso corregido por un humano responde esta pregunta; si
                # el total nuevo sigue fuera de rango, la evidencia cambió y
                # el `decision_id` también.
                "CORREGIR_PESO",
            }
        }
    except (OSError, json.JSONDecodeError, AttributeError):
        pass
    decisiones_unicas: list[dict[str, object]] = []
    ids_vistos: set[str] = set()
    # Cuarentena EN_INVESTIGACION: único escritor de la bandeja -- ningún
    # camino (detección, regeneración, mantenimiento, Mobile) puede
    # publicar una decisión de un documento en cuarentena activa.
    en_investigacion = archivos_en_investigacion(raiz_desde_actual(salida.parent))
    for decision_original in excluir_decisiones_en_investigacion(decisiones, en_investigacion):
        decision = dict(decision_original)
        decision_id = str(decision.get("decision_id", ""))
        if decision_id in ids_terminales:
            continue
        if decision_id and decision_id in ids_vistos:
            continue
        if decision_id:
            ids_vistos.add(decision_id)
        decisiones_unicas.append(decision)
    artefacto = {
        "schema_version": SCHEMA_VERSION,
        "generado_en": reloj().astimezone(timezone.utc).isoformat(),
        "dataset_sha256": _sha256(dataset),
        "catalogos_sha256": hashes,
        # Toda publicación pasa por aquí, también la que conserva tarjetas
        # ajenas a un alcance focal: todas quedan con su identidad vigente.
        "decisiones": normalizar_identidad_documental(
            conservar_decisiones_ajenas(dataset, salida, decisiones_unicas), ruta_dataset=dataset,
        ),
    }
    # Destino operacional confirmado desde Desktop: ninguna publicación (ni
    # las tarjetas ajenas conservadas) vuelve a preguntar por ese destino.
    from atlas_core.destino_operacional import retirar_decisiones_destino_operacional
    artefacto["decisiones"] = retirar_decisiones_destino_operacional(
        artefacto["decisiones"], ruta_ledger=ruta_ledger)
    # Una sola duda humana de destino por documento: la relación obra-destino
    # y la ruta bloqueada sobre el mismo texto son la misma pregunta.
    artefacto["decisiones"] = fusionar_preguntas_destino_equivalentes(
        artefacto["decisiones"], ruta_ledger=ruta_ledger)
    escribir_json_atomico(salida, artefacto)
    return artefacto


# Bloque PREGUNTAS DE DESTINO EQUIVALENTES -- caso real 493365 (viaje
# 0000375707, ARMACERO MATCO SA, "SANTA ISABEL SBS SANTIAGO LAMPA"): dos
# detectores independientes preguntan lo mismo sobre el mismo documento.
# `_decisiones_obra_para_cliente` publica DESTINO_SIN_CONFIRMAR («¿es este el
# destino de la obra?») y `detectar_decision_destino_no_resuelto` publica
# DESTINO_NO_RESUELTO («la ruta no se pudo ubicar: ¿cuál es la dirección?»).
# Para Javier son la misma duda: REGISTRAR_DIRECCION valida la dirección y,
# si la ruta se calcula, deja CONFIRMADA la misma relación obra-destino que
# pedía la otra tarjeta. Se publica sólo DESTINO_NO_RESUELTO (su respuesta
# cubre las dos) y se anota en `decisiones_equivalentes` la absorbida.
#
# Equivalencia estricta: mismo documento (archivo, guía, transporte), misma
# obra y cliente, mismo texto de destino (comparación normalizada exacta,
# nunca difusa) y DESTINO_SIN_CONFIRMAR sin candidatos. Cualquier diferencia
# conserva ambas tarjetas. Tampoco se fusiona un DESTINO_NO_RESUELTO con obra
# ausente: esa tarjeta pregunta además por la obra.
#
# Si el humano ya respondió en el ledger la tarjeta de ruta equivalente
# (REGISTRAR_DIRECCION o NO_PUEDO_DETERMINAR sobre el mismo documento y el
# mismo texto), la de relación no vuelve a publicarse: casos reales 473187 y
# 474708, respondidos dos veces con minutos de diferencia.
CAMPO_EQUIVALENTES_DESTINO = "decisiones_equivalentes"
_ACCIONES_RUTA_RESPONDIDA = frozenset({"REGISTRAR_DIRECCION", "NO_PUEDO_DETERMINAR"})


def _documento_pregunta_destino(decision: Mapping[str, object]) -> tuple[str, str, str] | None:
    documento = decision.get("documento") or {}
    archivo = str(documento.get("archivo") or "").strip()
    guia = str(documento.get("numero_guia") or "").strip()
    transporte = str(documento.get("numero_transporte") or "").strip()
    if not archivo or not guia or guia in _AUSENTES:
        return None
    return archivo, guia, transporte


def _texto_pregunta_destino(texto: object) -> str:
    texto = str(texto or "").strip()
    return "" if texto in _AUSENTES else normalizar_nombre_destino(texto)


def _clave_pregunta_destino(decision: Mapping[str, object]) -> tuple[str, ...] | None:
    """Identidad de la duda humana de destino, o None si no es fusionable."""
    tipo = str(decision.get("tipo") or "")
    contexto = decision.get("contexto") or {}
    if tipo == "DESTINO_NO_RESUELTO":
        if decision.get("campo") != "despachar_a_crudo" or contexto.get("obra_ausente"):
            return None
        obra = contexto.get("obra_canonica")
        texto = decision.get("valor_documental")
    elif tipo == "DESTINO_SIN_CONFIRMAR":
        if decision.get("campo") != "destino_entrega" or decision.get("candidatos"):
            return None
        obra = contexto.get("obra_canonica") or (decision.get("identidad_resuelta") or {}).get("valor_canonico")
        texto = contexto.get("destino_documental") or decision.get("valor_documental")
    else:
        return None
    documento = _documento_pregunta_destino(decision)
    cliente = str(contexto.get("cliente_canonico") or "").strip()
    obra = str(obra or "").strip()
    texto_normalizado = _texto_pregunta_destino(texto)
    if documento is None or not texto_normalizado or obra in _AUSENTES or cliente in _AUSENTES:
        return None
    return (*documento, normalizar_nombre_cliente(cliente), normalizar_nombre_obra(obra), texto_normalizado)


def _preguntas_ruta_respondidas(ruta_ledger: str | Path | None) -> set[tuple[str, str, str]]:
    """(archivo, guía, texto) de tarjetas de ruta ya respondidas por un humano."""
    if ruta_ledger is None:
        return set()
    try:
        ledger = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
        aplicaciones = ledger.get("aplicaciones", []) or []
    except (OSError, ValueError, AttributeError):
        return set()
    respondidas: set[tuple[str, str, str]] = set()
    for aplicacion in aplicaciones:
        if not isinstance(aplicacion, Mapping):
            continue
        if aplicacion.get("tipo") != "DESTINO_NO_RESUELTO" or aplicacion.get("accion") not in _ACCIONES_RUTA_RESPONDIDA:
            continue
        documento = _documento_pregunta_destino(aplicacion)
        texto = _texto_pregunta_destino(aplicacion.get("valor_documental_anterior"))
        if documento is not None and texto:
            respondidas.add((documento[0], documento[1], texto))
    return respondidas


def fusionar_preguntas_destino_equivalentes(
    decisiones: Iterable[Mapping[str, object]], *, ruta_ledger: str | Path | None = None,
) -> list[dict[str, object]]:
    """Una tarjeta por duda de destino: ver bloque PREGUNTAS DE DESTINO
    EQUIVALENTES. Idempotente; nunca toca otros tipos ni cambia un
    `decision_id`."""
    copias = [dict(decision) for decision in decisiones]
    for copia in copias:
        copia.pop(CAMPO_EQUIVALENTES_DESTINO, None)
    claves = [_clave_pregunta_destino(copia) for copia in copias]
    ruta_por_clave: dict[tuple[str, ...], dict[str, object]] = {}
    for copia, clave in zip(copias, claves):
        if clave is not None and copia.get("tipo") == "DESTINO_NO_RESUELTO":
            ruta_por_clave.setdefault(clave, copia)
    respondidas = _preguntas_ruta_respondidas(ruta_ledger)
    resultado: list[dict[str, object]] = []
    for copia, clave in zip(copias, claves):
        if clave is not None and copia.get("tipo") == "DESTINO_SIN_CONFIRMAR":
            representante = ruta_por_clave.get(clave)
            if representante is not None:
                equivalentes = list(representante.get(CAMPO_EQUIVALENTES_DESTINO) or [])
                decision_id = str(copia.get("decision_id") or "")
                if decision_id and decision_id not in equivalentes:
                    equivalentes.append(decision_id)
                representante[CAMPO_EQUIVALENTES_DESTINO] = equivalentes
                continue
            if (clave[0], clave[1], clave[5]) in respondidas:
                continue
        resultado.append(copia)
    return resultado
