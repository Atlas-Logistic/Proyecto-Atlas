"""Agrupación trazable y conservadora de documentos en viajes.

La agrupación usa ``numero_transporte`` como clave, pero nunca resuelve en
silencio contradicciones entre documentos. Los valores originales quedan en
``evidencias_documentos`` para permitir auditorías posteriores.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from enum import Enum
from typing import Callable, Iterable, Mapping
from uuid import NAMESPACE_URL, uuid5

from atlas_core.catalogos import normalizar_rut
from atlas_core.credibilidad_campos import (
    NivelCredibilidad,
    evaluar_credibilidad_direccion,
    evaluar_credibilidad_entidad_nombre,
    evaluar_credibilidad_material,
    evaluar_credibilidad_peso_total_viaje,
    valor_publicable,
)


_AUSENTES = {"", "no encontrado", "revisar", "ilegible"}
_PATRON_TRANSPORTE = re.compile(r"^\d+$")


def _valor_presente(valor: object) -> bool:
    texto = str(valor or "").strip()
    return bool(texto) and texto.casefold() not in _AUSENTES


def _clave_normalizada(valor: object) -> str:
    texto = " ".join(str(valor or "").strip().casefold().split())
    sin_acentos = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sin_acentos if not unicodedata.combining(c))


def transporte_valido(valor: object) -> bool:
    """Único criterio de "número de transporte utilizable" en todo Atlas:
    presente y puramente numérico. Pública (sin `_`) porque Asociación
    Mobile V2 la reutiliza (`atlas_core.mobile.asociar_documento`) para
    decidir cuándo un transporte leído por OCR es evidencia suficiente
    para asociación automática -- nunca se duplica este criterio."""
    texto = str(valor or "").strip()
    return _valor_presente(texto) and _PATRON_TRANSPORTE.fullmatch(texto) is not None


def _fecha_para_desktop(valor: object) -> str | None:
    texto = str(valor or "").strip()
    if not _valor_presente(texto):
        return None
    dmy = re.fullmatch(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", texto)
    iso = re.fullmatch(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", texto)
    if dmy:
        dia, mes, anio = map(int, dmy.groups())
    elif iso:
        anio, mes, dia = map(int, iso.groups())
    else:
        return None
    try:
        fecha = date(anio, mes, dia)
    except ValueError:
        return None
    return fecha.strftime("%d-%m-%Y")


def _valores_unicos(valores: Iterable[str]) -> list[str]:
    unicos: dict[str, str] = {}
    for valor in valores:
        if _valor_presente(valor):
            unicos.setdefault(_clave_normalizada(valor), str(valor).strip())
    return sorted(unicos.values(), key=_clave_normalizada)


def _valores_unicos_rut(valores: Iterable[str]) -> list[str]:
    """Como `_valores_unicos`, con la misma clave que `_valores_compatibles_rut`:
    puntos, guion y mayúscula del DV son formato. Sin esto «15454297-3» (OCR)
    y «15.454.297-3» (catálogo, corrección humana) se publicaban como dos RUT
    en un viaje sin conflicto (P0 04/12/2026, transporte 0000373363). Entre
    formas equivalentes se publica la menor por `_clave_normalizada` (la con
    puntos, la del catálogo), sin depender del orden de las guías."""
    unicos: dict[str, str] = {}
    for valor in valores:
        if _valor_presente(valor):
            clave, texto = normalizar_rut(valor) or _clave_normalizada(valor), str(valor).strip()
            unicos[clave] = min(unicos.get(clave, texto), texto, key=_clave_normalizada)
    return sorted(unicos.values(), key=_clave_normalizada)


def _valores_compatibles(valores: Iterable[str]) -> bool:
    return len({_clave_normalizada(v) for v in valores if _valor_presente(v)}) <= 1


def _valores_compatibles_rut(valores: Iterable[str]) -> bool:
    """Como `_valores_compatibles`, pero tolerante al formato de RUT
    (puntos, guion, mayúscula/minúscula del dígito verificador) mediante la
    misma normalización canónica que Atlas ya usa para corroborar RUT de
    chofer contra catálogo (`atlas_core.catalogos.normalizar_rut`). Sólo se
    usa para `rut_chofer` -- ningún otro campo de conflicto cambia.

    Si un valor no contiene ningún dígito ni "K" tras normalizar (no tiene
    forma de RUT -- p. ej. texto libre, un error de OCR sin dígitos), se
    compara por su forma literal (`_clave_normalizada`) en vez de por RUT
    normalizado, para no fusionar dos textos distintos que no son RUT en
    una igualdad artificial. Esto conserva exactamente el comportamiento
    previo para valores ausentes/inválidos/no parseables como RUT."""
    return len({
        normalizar_rut(v) or _clave_normalizada(v)
        for v in valores if _valor_presente(v)
    }) <= 1


def _documento_marca_revision(fila: Mapping[str, object]) -> bool:
    """True si el documento de origen ya viene marcado REVISAR -- por el
    pipeline de extracción/homologación (`indicador_revision`) O PORQUE
    una dependencia operacional bloqueante (ruta/origen/destino) quedó sin
    resolver (`estado_operacional`).

    Bloque R2 -- COHERENCIA ENTRE PROBLEMAS, ESTADO Y REVISIÓN ACCIONABLE:
    antes de este bloque sólo se miraba `indicador_revision`, que sólo
    refleja problemas de EXTRACCIÓN documental -- un problema puramente
    operacional (ej. `CONTRADICCION_OPERACIONAL_ORIGEN`,
    `MULTIPLES_UBICACIONES_DISPERSAS`, ambos viven en `motivo_ruta`/
    `estado_ruta`, nunca en `motivos_revision_documento`) podía convivir
    con `indicador_revision=OK` y el viaje quedaba CONFIRMADO en silencio
    pese a que Atlas ya sabía que esa pieza operacional no estaba resuelta
    (caso real: guías 464170/464493/464511). `estado_operacional` YA
    combina ambas señales correctamente (`procesamiento_masivo.
    procesar_archivo`/`_corroborar_documentos_relacionados`) -- este
    detector sólo necesitaba empezar a mirarlo también. Independiente de
    si contradice o no a otros documentos del viaje."""
    if str(fila.get("indicador_revision", "")).strip().casefold() == "revisar":
        return True
    return str(fila.get("estado_operacional", "")).strip().casefold() == "requiere_revision"


def _calcular_permanencia_minutos(hora_entrada: str, hora_salida: str) -> str:
    """Igual semántica que `procesamiento_masivo._calcular_permanencia_minutos`
    (duplicada a propósito para no acoplar este módulo a uno de nivel más
    bajo): permanencia en minutos entre dos horas "HH:MM", o "No
    determinada" si la salida es anterior a la entrada sin evidencia de
    cruce de medianoche."""
    try:
        hora_e, minuto_e = (int(x) for x in hora_entrada.split(":"))
        hora_s, minuto_s = (int(x) for x in hora_salida.split(":"))
    except (ValueError, AttributeError):
        return ""
    minutos_entrada = hora_e * 60 + minuto_e
    minutos_salida = hora_s * 60 + minuto_s
    if minutos_salida < minutos_entrada:
        return "No determinada"
    return str(minutos_salida - minutos_entrada)


def _peso_kg_numerico(valor: str) -> int | None:
    texto = str(valor or "").strip()
    return int(texto) if texto.isdigit() else None


def pesos_viaje_confirmados_por_ledger(ledger: Mapping[str, object]) -> dict[str, int]:
    """{transporte: peso total} confirmado por un humano con
    `PESO_VIAJE_IMPLAUSIBLE`/`CONFIRMAR` (la última confirmación gana)."""
    confirmados: dict[str, int] = {}
    for aplicacion in ledger.get("aplicaciones", []) or []:
        if not isinstance(aplicacion, Mapping):
            continue
        if aplicacion.get("tipo") != "PESO_VIAJE_IMPLAUSIBLE" or aplicacion.get("accion") != "CONFIRMAR":
            continue
        transporte = str(aplicacion.get("numero_transporte_viaje") or "").strip()
        peso = _peso_kg_numerico(str(aplicacion.get("peso_total_viaje_kg") or ""))
        if transporte and peso is not None:
            confirmados[transporte] = peso
    return confirmados


def _hora_a_minutos(valor: object) -> int | None:
    """Minutos desde medianoche para una hora ``"H:MM"``/``"HH:MM"`` real,
    o ``None`` si no lo es (los centinelas "No encontrado"/"Revisar"/… caen
    por `_valor_presente`)."""
    texto = str(valor or "").strip()
    if not _valor_presente(texto):
        return None
    coincidencia = re.fullmatch(r"(\d{1,2}):(\d{2})", texto)
    if not coincidencia:
        return None
    hora, minuto = int(coincidencia.group(1)), int(coincidencia.group(2))
    if hora > 23 or minuto > 59:
        return None
    return hora * 60 + minuto


def _ventana_planta_comun(documentos: Iterable["DocumentoViaje"]) -> tuple[str, str] | None:
    """Bloque VENTANA DE PLANTA COMÚN -- causa raíz real (transporte
    0000356848, guías 473210/473209, ambas AZA COLINA; Javier verificó que
    en LAS DOS fotos la hora de entrada y de salida son exactamente
    iguales): una guía se leyó completa (12:38 -> 13:40) y la otra sólo
    capturó un único timbre ("13:40") que el OCR ubicó en
    `hora_entrada_aza` en vez de `hora_salida_aza`. `_valores_compatibles`
    veía "12:38" != "13:40" y levantaba un `CONFLICTO_HORA_ENTRADA` falso.

    Un `numero_transporte` es UN viaje físico; para las guías que
    comparten transporte Y planta, la visita a planta es UN solo evento
    con exactamente dos timbres reales (entrada, salida). Si existe una
    guía con la ventana COMPLETA y ORDENADA ``[E, S]`` (E < S, ambas horas
    reales) y TODA hora de entrada/salida presente en las demás guías de
    esa misma planta coincide EXACTAMENTE con ``E`` o con ``S``, entonces
    no hay un tercer horario en juego: el "conflicto" es sólo un timbre
    parcial o mal asignado del mismo evento. Devuelve ``(E, S)`` -- la
    ventana ya LEÍDA de una guía real, nunca inventada ni interpolada ni
    copiada campo a campo al documento.

    Devuelve ``None`` (y el criterio estricto `_valores_compatibles` sigue
    mandando, generando la revisión) si: las guías con hora no comparten
    una única `planta_origen_id` presente (plantas distintas pueden tener
    ventanas distintas); no hay ninguna ventana completa que ancle; o
    alguna hora presente cae fuera de ``{E, S}`` -- una discrepancia real
    siempre conserva la revisión."""
    con_hora = [
        d for d in documentos
        if _hora_a_minutos(d.hora_entrada_aza) is not None
        or _hora_a_minutos(d.hora_salida_aza) is not None
    ]
    if len(con_hora) < 2:
        return None
    if any(not _valor_presente(d.planta_origen_id) for d in con_hora):
        return None
    if len({_clave_normalizada(d.planta_origen_id) for d in con_hora}) != 1:
        return None
    for ancla in con_hora:
        entrada_min = _hora_a_minutos(ancla.hora_entrada_aza)
        salida_min = _hora_a_minutos(ancla.hora_salida_aza)
        if entrada_min is None or salida_min is None or entrada_min >= salida_min:
            continue
        extremos = {entrada_min, salida_min}
        if all(
            (
                (minutos := _hora_a_minutos(d.hora_entrada_aza)) is None
                or minutos in extremos
            )
            and (
                (minutos := _hora_a_minutos(d.hora_salida_aza)) is None
                or minutos in extremos
            )
            for d in con_hora
        ):
            return ancla.hora_entrada_aza.strip(), ancla.hora_salida_aza.strip()
    return None


class EstadoViaje(str, Enum):
    CONFIRMADO = "CONFIRMADO"
    REQUIERE_REVISION = "REQUIERE_REVISION"
    INCOMPLETO_TECNICO = "INCOMPLETO_TECNICO"


class MotivoRevision(str, Enum):
    FECHA_NO_COMPATIBLE_DESKTOP = "FECHA_NO_COMPATIBLE_DESKTOP"
    CONFLICTO_FECHA = "CONFLICTO_FECHA"
    CONFLICTO_CHOFER = "CONFLICTO_CHOFER"
    CONFLICTO_RUT_CHOFER = "CONFLICTO_RUT_CHOFER"
    CONFLICTO_CLIENTE = "CONFLICTO_CLIENTE"
    CONFLICTO_OBRA_DESTINO = "CONFLICTO_OBRA_DESTINO"
    CONFLICTO_ORIGEN = "CONFLICTO_ORIGEN"
    CONFLICTO_PATENTE_TRACTO = "CONFLICTO_PATENTE_TRACTO"
    CONFLICTO_PATENTE_RAMPLA = "CONFLICTO_PATENTE_RAMPLA"
    DOCUMENTO_REQUIERE_REVISION = "DOCUMENTO_REQUIERE_REVISION"
    # Bloque O1: horas de planta que deberían referirse al mismo
    # ingreso/salida del camión cuando varias guías comparten transporte
    # -- si las horas válidas presentes difieren entre documentos, nunca
    # se elige una arbitrariamente.
    CONFLICTO_HORA_ENTRADA = "CONFLICTO_HORA_ENTRADA"
    CONFLICTO_HORA_SALIDA = "CONFLICTO_HORA_SALIDA"
    # Bloque O3 -- defensa de plausibilidad del PESO TOTAL DEL VIAJE
    # (`peso_total_viaje_kg`, suma de todos los documentos), distinta de
    # `PESO_OPERACIONALMENTE_ATIPICO` (por documento, informativa, rango
    # 150-45.000 kg). Un camión real (tracto+rampla) no debería terminar
    # cargado con 45-48 toneladas de carga -- rango operacional máximo
    # aproximado confirmado por Javier: 27-30 t. Nunca corrige el peso
    # automáticamente (ver `credibilidad_campos.evaluar_credibilidad_
    # peso_total_viaje`): sólo señala para revisión humana cuando la suma
    # sigue siendo implausible después de que `extractor._reexaminar_
    # peso_por_baja_confianza` ya tuvo su oportunidad de resolverla con
    # evidencia geométrica (Bloque O2). SÍ bloquea (fuerza
    # REQUIERE_REVISION) -- a diferencia del motivo por documento, aquí la
    # contradicción persiste sin explicación, exactamente el caso en que
    # Atlas debe abstenerse de publicar el viaje como confirmado.
    PESO_TOTAL_VIAJE_IMPLAUSIBLE = "PESO_TOTAL_VIAJE_IMPLAUSIBLE"


@dataclass(frozen=True)
class DocumentoViaje:
    archivo: str
    numero_guia: str
    cliente: str
    obra_destino: str
    origen: str
    chofer: str
    chofer_original: str
    rut_chofer: str
    patente_tracto: str
    patente_rampla: str
    descripcion_material: str
    tipo_carga: str
    peso_kg: str
    hora_entrada_aza: str
    hora_salida_aza: str
    permanencia_minutos: str
    # Bloque E2E R1: enriquecimiento logístico por documento (planta origen
    # + DESPACHAR A + ORS). Igual criterio que peso/horas de Bloque O1: la
    # ausencia nunca invalida el documento ni el viaje.
    despachar_a_crudo: str
    direccion_entrega: str
    localidad_entrega: str
    region_entrega: str
    estado_entrega: str
    planta_origen_id: str
    planta_origen_nombre: str
    origen_determinado_por: str
    evidencia_origen: str
    distancia_km: str
    duracion_min: str
    proveedor_ruta: str
    estado_ruta: str
    motivo_ruta: str
    # Bloque TELEMETRÍA T2: enriquecimiento GPS opcional por documento.
    # Igual criterio -- la ausencia nunca invalida el documento ni el viaje.
    proveedor_telemetria: str
    estado_telemetria: str
    origen_gps: str
    planta_gps_id: str
    planta_gps_nombre: str
    hora_entrada_gps: str
    hora_salida_gps: str
    distancia_gps_km: str
    evidencia_telemetria: str
    # Bloque TELEMETRÍA T3: detención GPS real (Fase C) -- poblados solo
    # cuando `origen_gps == ORIGEN_GPS_ESTADIA_SIN_PLANTA`.
    motivo_origen_gps: str
    latitud_estadia_gps: str
    longitud_estadia_gps: str
    duracion_estadia_gps_min: str
    # Bloque P0 CASO B ("ingresadas hoy"): timestamp real de ingesta a
    # Atlas (UTC ISO-8601), tal cual lo escribió `procesar_archivo` --
    # nunca `fecha` (documental).
    fecha_ingesta_utc: str
    evidencia: dict[str, str]
    destino_operacional_confirmado: bool = False
    identidad_entrega_confirmada: tuple[str, str, str] | None = None
    material_humano_confirmado: bool = False
    # Identidad física del destino (clave, dirección y comuna canónicas del
    # catálogo) que la lectura documental ya acredita, independiente de su
    # escritura OCR -- ver `atlas_core.identidad_destino`. Sólo agrupa
    # entregas y elige representación; nunca cambia ruta ni evidencia.
    identidad_destino: tuple[str, str, str] | None = None
    # Chofer fijado por una persona para ESTE documento
    # (`atlas_core.chofer_operacional`): se publica por documento para que
    # el informe MBT no vuelva a mostrar el nombre leído por el OCR.
    chofer_operacional_confirmado: bool = False

    @property
    def material_publicable(self) -> str:
        if self.material_humano_confirmado:
            return self.descripcion_material
        return valor_publicable(self.descripcion_material, evaluar_credibilidad_material)


# Bloque ORIGEN DE VIAJE: jerarquía de confianza de la fuente que determinó
# la planta de origen de un documento -- menor número, mayor confianza.
# GPS/telemetría real siempre gana sobre el encabezado documental (causa
# raíz ya demostrada en el Bloque OPERACIÓN REAL R1: el encabezado AZA
# imprime siempre la misma planta matriz, sin importar la planta real de
# despacho -- nunca es evidencia confiable por sí sola). "ONELOGIS_GPS" es
# la fuente que devolvería `atlas_core/rutas/enriquecimiento_viaje.py` (sin
# proveedor real conectado en producción hoy, ver Bloque RUTAS R1) -- se
# incluye en el mismo nivel que "TELEMETRIA_GPS" para no duplicar la
# jerarquía si se conecta en el futuro. Cualquier fuente no listada
# (incluida "DOCUMENTO" si algún día se retira, o vacía) queda al final.
#
# Bloque ORIGEN D1: "CONFIRMACION_HUMANA" (ver
# `atlas_core.aplicacion_decisiones.FUENTE_ORIGEN_CONFIRMACION_HUMANA`) gana
# sobre CUALQUIER evidencia automática, incluida GPS -- caso real 464730:
# el GPS mostraba visitas reales y fuertes a DOS plantas (AZA Colina y AZA
# Renca) en la misma ventana documental; Javier confirmó operacionalmente
# que el origen real fue Renca, contradiciendo la secuencia que la propia
# evidencia GPS sugería como más plausible. Ni GPS ni historial son
# autoridad absoluta -- una confirmación humana explícita sí lo es para ese
# documento/viaje, y nunca debe quedar por debajo de una fuente automática
# en esta jerarquía.
_JERARQUIA_FUENTE_ORIGEN: dict[str, int] = {
    "CONFIRMACION_HUMANA": -1,
    "TELEMETRIA_GPS": 0,
    "ONELOGIS_GPS": 0,
    # Bloque ORIGEN OPERACIONAL V2 -- dato operacional explícito (Mobile
    # informa la planta donde está cargando/saliendo), ya fusionado
    # contra el encabezado documental y la regla de compatibilidad
    # planta<->categoría (ver `atlas_core.rutas.origen_evidencia`) antes
    # de llegar aquí -- nunca compite "en bruto" contra GPS ni documento,
    # sólo participa en la consolidación a nivel de viaje.
    "MOBILE": 1,
    "DOCUMENTO": 2,
}


def _nivel_fuente_origen(fuente: str) -> int:
    return _JERARQUIA_FUENTE_ORIGEN.get(str(fuente or "").strip().upper(), 99)


def _resolver_origen_viaje(
    documentos: Iterable["DocumentoViaje"],
) -> tuple[str, str, str, str, bool]:
    """Consolida la planta de origen a nivel de VIAJE completo, no por
    documento aislado (Bloque ORIGEN DE VIAJE). Caso real que lo motivó:
    transporte `0000351135` -- un documento confirma su planta por GPS
    real, su documento hermano del mismo viaje cae al respaldo documental
    (menos confiable) porque su propia patente no permitió ubicar el
    vehículo en telemetría. Sin este mecanismo, el fallback documental del
    segundo documento degradaba en silencio el origen ya confirmado del
    viaje completo.

    Regla (deriva directamente la jerarquía GPS > documento > sin
    determinar ya vigente, aplicada ahora al conjunto del viaje en vez de
    a cada documento por separado):

    1. Sólo participan documentos con origen presente (`planta_origen_id`
       y `planta_origen_nombre` no vacíos) -- un documento sin origen no
       impide ni degrada la consolidación de los demás.
    2. Entre los documentos con origen presente, se conserva únicamente la
       fuente de MAYOR confianza disponible (`_nivel_fuente_origen`, menor
       número gana) -- un origen documental nunca compite contra uno ya
       confirmado por GPS en el mismo viaje.
    3. Si todos los documentos de esa mejor fuente coinciden en la misma
       planta (comparados por `planta_origen_id`, el identificador
       canónico estable del catálogo -- nunca por nombre, para no generar
       un conflicto falso por diferencias de formato/mayúsculas), el viaje
       usa esa planta, con esa fuente y la evidencia del documento que la
       aportó.
    4. Si discrepan entre sí (mismo nivel de confianza, plantas
       distintas), es un conflicto real -- nunca se elige una
       arbitrariamente (`CONFLICTO_ORIGEN`).
    5. Sin ningún documento con origen presente, el viaje queda sin
       determinar -- igual que hoy.

    Devuelve (planta_origen_id, planta_origen_nombre, origen_determinado_por,
    evidencia_origen, hay_conflicto)."""
    candidatos = [
        d for d in documentos
        if _valor_presente(d.planta_origen_id) and _valor_presente(d.planta_origen_nombre)
    ]
    if not candidatos:
        return "", "", "", "", False

    mejor_nivel = min(_nivel_fuente_origen(d.origen_determinado_por) for d in candidatos)
    mejores = [d for d in candidatos if _nivel_fuente_origen(d.origen_determinado_por) == mejor_nivel]

    ids_unicos = {_clave_normalizada(d.planta_origen_id) for d in mejores}
    if len(ids_unicos) > 1:
        return "", "", "", "", True

    ganador = mejores[0]
    return (
        ganador.planta_origen_id,
        ganador.planta_origen_nombre,
        ganador.origen_determinado_por,
        ganador.evidencia_origen,
        False,
    )


@dataclass
class Viaje:
    viaje_id: str
    numero_transporte: str
    fecha: str
    documentos: list[DocumentoViaje] = field(default_factory=list)
    estado: EstadoViaje = EstadoViaje.CONFIRMADO
    motivos_revision: list[MotivoRevision] = field(default_factory=list)
    fecha_creacion: str = ""
    # Viaje físico multitransporte confirmado por un humano
    # (`atlas_core.agrupacion_viajes`): TODOS los transportes AZA del viaje.
    # Vacío = viaje de un solo transporte (`numero_transporte`).
    transportes_aza: list[str] = field(default_factory=list)

    @property
    def numeros_guia(self) -> list[str]:
        return _valores_unicos(d.numero_guia for d in self.documentos)

    @property
    def clientes(self) -> list[str]:
        return _valores_unicos(self._campos_publicables("cliente", evaluar_credibilidad_entidad_nombre))

    @property
    def obras_destino(self) -> list[str]:
        return _valores_unicos(self._campos_publicables("obra_destino", evaluar_credibilidad_entidad_nombre))

    def _campos_publicables(self, campo: str, evaluador) -> list[str]:
        """Bloque P1/P1.1 (BLOQUEANTE 2) -- SEPARACIÓN evidencia OCR /
        dato operacional publicable, por documento: si un valor queda
        DUDOSO/INVÁLIDO (Bloque C1), se publica `VALOR_NO_DETERMINADO`
        -- NUNCA el de un documento "hermano" sólo por compartir
        `numero_transporte`. Compartir transporte demuestra relación de
        VIAJE, nunca igualdad de cliente/obra/destino -- un mismo
        transporte puede llevar múltiples entregas/obras/clientes
        distintos (caso real que lo motivó: P1 recuperaba "SODIMAC SA"/
        "SAN LUIS 1201 QUILICURA" de 472623 hacia 472624 sin ninguna
        evidencia positiva de que ambos documentos correspondan
        realmente a la misma entrega -- ausencia de contradicción no es
        corroboración). La recuperación con evidencia INDEPENDIENTE
        real (documentos relacionados con señales adicionales de
        correspondencia, catálogo, B1) sigue existiendo -- pero vive en
        el mecanismo general ya conectado en el PROCESAMIENTO (Bloques
        C1/U1: `atlas_ia.registro_problemas`/`_ejecutar_ia_operacional`,
        con su propia barrera anti-alucinación), nunca aquí. El valor
        documental original sigue disponible íntegro en `evidencia`
        (ver `DocumentoViaje.evidencia`/`evidencias_documentos`)."""
        return [valor_publicable(getattr(d, campo), evaluador) for d in self.documentos]

    @property
    def origenes(self) -> list[str]:
        return _valores_unicos(d.origen for d in self.documentos)

    @property
    def choferes(self) -> list[str]:
        return _valores_unicos(d.chofer for d in self.documentos)

    @property
    def ruts_chofer(self) -> list[str]:
        return _valores_unicos_rut(d.rut_chofer for d in self.documentos)

    @property
    def patentes_tracto(self) -> list[str]:
        return _valores_unicos(d.patente_tracto for d in self.documentos)

    @property
    def patentes_rampla(self) -> list[str]:
        return _valores_unicos(d.patente_rampla for d in self.documentos)

    @property
    def materiales(self) -> list[str]:
        # Bloque P1 -- a diferencia de cliente/obra_destino, el material es
        # un hecho POR DOCUMENTO (cada guía puede transportar una carga
        # distinta dentro del mismo viaje) -- nunca se recupera desde un
        # documento hermano (sería atribuirle a un documento la carga de
        # otro). Sin recuperación posible: DUDOSO/INVÁLIDO -> `VALOR_NO_
        # DETERMINADO` directo.
        return _valores_unicos(
            d.material_publicable for d in self.documentos
        )

    @property
    def tipos_carga(self) -> list[str]:
        return _valores_unicos(d.tipo_carga for d in self.documentos)

    @property
    def peso_total_viaje_kg(self) -> str:
        """Bloque O1 -- suma de `peso_kg` de todos los documentos del
        viaje. Evidencia real (2 transportes multi-guía verificados
        contra la guía impresa): cada documento trae el peso PARCIAL de
        su propia línea de carga (materiales/códigos distintos, nunca el
        mismo peso repetido) -- sumarlos no duplica. Solo se calcula si
        TODOS los documentos del viaje tienen un `peso_kg` numérico
        válido; si falta en alguno, no puede demostrarse que la suma esté
        completa, así que se deja vacío en vez de sumar un subconjunto."""
        pesos = [_peso_kg_numerico(d.peso_kg) for d in self.documentos]
        if not pesos or any(peso is None for peso in pesos):
            return ""
        return str(sum(pesos))

    @property
    def fecha_ingesta(self) -> str:
        """Bloque P0 CASO B ("ingresadas hoy") -- la MÁS TEMPRANA
        `fecha_ingesta_utc` entre los documentos del viaje (cuándo Atlas
        vio por primera vez alguna parte de este viaje). A diferencia de
        `peso_total_viaje_kg`, un documento sin este dato (viaje
        histórico, de antes de este bloque) nunca invalida el resto --
        simplemente no participa; si NINGÚN documento lo trae, queda
        vacío (nunca se falsifica con `fecha`, el campo documental)."""
        valores = sorted(d.fecha_ingesta_utc for d in self.documentos if d.fecha_ingesta_utc.strip())
        return valores[0] if valores else ""

    @property
    def hora_entrada_aza(self) -> str:
        """Consolidada solo si todas las horas de entrada válidas
        presentes coinciden (documentos sin dato no impiden consolidar) —
        nunca se elige una arbitrariamente ante conflicto. Bloque VENTANA
        DE PLANTA COMÚN: si varias guías del mismo transporte+planta
        describen la misma visita a planta con timbres parciales/mal
        asignados pero compatibles con una única ventana `[E, S]` ya
        leída completa por una de ellas, se publica esa ventana (ver
        `_ventana_planta_comun`)."""
        ventana = _ventana_planta_comun(self.documentos)
        if ventana is not None:
            return ventana[0]
        valores = _valores_unicos(d.hora_entrada_aza for d in self.documentos)
        return valores[0] if len(valores) == 1 else ""

    @property
    def hora_salida_aza(self) -> str:
        ventana = _ventana_planta_comun(self.documentos)
        if ventana is not None:
            return ventana[1]
        valores = _valores_unicos(d.hora_salida_aza for d in self.documentos)
        return valores[0] if len(valores) == 1 else ""

    @property
    def permanencia_minutos(self) -> str:
        """Derivada de las horas ya consolidadas a nivel de viaje --
        nunca promedia las permanencias de los documentos individuales."""
        entrada, salida = self.hora_entrada_aza, self.hora_salida_aza
        if not entrada or not salida:
            return ""
        return _calcular_permanencia_minutos(entrada, salida)

    def _campo_ruta_consolidado(self, campo: str, documentos=None) -> str:
        """Bloque E2E R1 -- mismo criterio conservador que hora_entrada_aza/
        hora_salida_aza: un campo de enriquecimiento logístico (calculado
        por documento, no por viaje) solo se consolida al nivel de viaje si
        todos los documentos que lo informan coinciden. Documentos sin dato
        no impiden consolidar; ante conflicto real, nunca se elige uno
        arbitrariamente -- se deja vacío.

        Bloque VIAJE MULTIENTREGA V1.1 -- excepción acotada SÓLO a
        `direccion_entrega` (caso real 0000359510): un typo de OCR en un
        documento ("SANTA ISADEL" vs "SANTA ISABEL" en sus hermanos) hace
        que la unanimidad exigida arriba nunca se cumpla, aunque sea
        evidente cuál dirección es la real. Con MAYORÍA ESTRICTA (más
        documentos comparten un mismo valor exacto que cualquier otro), se
        presenta ese valor -- nunca uno inventado ni promediado. Nunca se
        aplica a `localidad_entrega`/`region_entrega`/`estado_entrega`:
        esos reflejan si CADA documento quedó resuelto, no texto OCR de una
        dirección, y una mayoría ahí podría esconder un documento
        genuinamente sin resolver.

        P0 D2 -- INVARIANTE: un candidato de destino rechazado, de baja
        confianza o contradictorio nunca puede reaparecer como destino
        operacional por mayoría entre documentos. Se vota únicamente entre
        los valores CONFIABLES (mismo criterio ya usado por `despachar_a`
        más abajo) -- un `direccion_entrega` DUDOSO/INVÁLIDO (fragmento
        truncado o contaminado por otra sección, ver `credibilidad_
        campos.evaluar_credibilidad_direccion`) nunca entra a la cuenta,
        gane o no la mayoría de votos crudos."""
        documentos = self.documentos if documentos is None else documentos
        if campo == "direccion_entrega":
            valores_presentes = [
                str(getattr(d, campo) or "").strip() for d in documentos
                if _valor_presente(getattr(d, campo, ""))
            ]
            valores_confiables = [
                v for v in valores_presentes
                if evaluar_credibilidad_direccion(v).nivel == NivelCredibilidad.CONFIABLE
            ]
            if not valores_confiables:
                return ""
            conteo = Counter(_clave_normalizada(v) for v in valores_confiables)
            clave_mayoritaria, votos = conteo.most_common(1)[0]
            if votos > len(valores_confiables) - votos:
                return next(v for v in valores_confiables if _clave_normalizada(v) == clave_mayoritaria)
            # Sin mayoría, la identidad física común (mismo criterio que
            # `entregas._destino_operacional_consolidado`) decide qué se
            # presenta; sin identidad común, vacío como siempre.
            from atlas_core.entregas import representacion_canonica

            return representacion_canonica(documentos)
        valores = _valores_unicos(getattr(d, campo) for d in documentos)
        return valores[0] if len(valores) == 1 else ""

    def _derivado(self, nombre: str, calcular: Callable[[], object]) -> object:
        """P0 informe: valor derivado SÓLO de `self.documentos`, calculado una
        vez por conjunto de documentos. `a_dict` consulta la ruta y las
        entregas consolidadas unas 18 veces por viaje (direccion_entrega,
        localidad, región, estado, km, tiempo...), y cada consulta volvía a
        agrupar las entregas. La clave es la identidad de cada documento
        (`DocumentoViaje` es inmutable) y la memoria guarda los propios
        documentos, así que si la lista cambia el valor se recalcula. Vive en
        el objeto `Viaje`, que se construye en cada generación del informe:
        no hay caché entre operaciones."""
        documentos = tuple(self.documentos)
        clave = tuple(id(d) for d in documentos)
        memoria = self.__dict__.get("_memoria_derivados")
        if memoria is None or memoria[0] != clave:
            memoria = (clave, documentos, {})
            self.__dict__["_memoria_derivados"] = memoria
        valores = memoria[2]
        if nombre not in valores:
            valores[nombre] = calcular()
        return valores[nombre]

    def _entregas_para_ruta(self):
        # La confirmaci?n de cat?logo s?lo agrupa paradas; no cambia el
        # c?lculo hist?rico de rutas ni estados de los documentos: el
        # DESTINO se compara aquí sólo con la regla documental y el destino
        # humano. Caso real 0000370628 (484834/484835): la obra sí se
        # compara por su nombre canónico confirmado por Javier -- la misma
        # relación humana obra/destino registró "TORRES OCARANZA LTDA
        # QUILICU" (campo impreso cortado) como alias documental de "TORRES
        # OCARANZA LTDA QUILICURA" --; sin eso, el alias contradecía a la
        # obra canónica de la guía hermana y el viaje perdía sus km aunque
        # ambas guías fueran al mismo destino.
        def calcular():
            from dataclasses import replace
            from atlas_core.entregas import derivar_entregas
            return derivar_entregas([
                replace(d, identidad_entrega_confirmada=None,
                        obra_destino=d.identidad_entrega_confirmada[2] or d.obra_destino)
                if d.identidad_entrega_confirmada else d
                for d in self.documentos
            ])
        return list(self._derivado("entregas_para_ruta", calcular))

    def _campo_destino_consolidado(self, campo: str) -> str:
        """Bloque COHERENCIA DE DESTINO CONSOLIDADO -- caso real 0000351135
        (464264 con destino ya resuelto + 464265 bloqueado por
        `DESTINO_CONTRADICE_CATALOGO_CONFIRMADO`): `_campo_ruta_consolidado`
        exige coincidencia sólo entre los documentos que SÍ informan un
        valor, tratando cualquier campo vacío como "sin dato" -- pero un
        documento cuyo destino sigue bloqueado por un conflicto REAL (no
        simplemente ausente) deja `direccion_entrega` vacío por esa razón
        distinta, y antes de este bloque eso nunca lo distinguía de "no
        informa nada". Resultado real: la ficha mostraba "AV GOLFO DE
        ARAUCO 3536" como si el destino del VIAJE ya estuviera resuelto,
        mientras `estado_ruta` seguía `REQUIERE_REVISION` -- dos
        presentaciones del mismo viaje, incoherentes entre sí.

        La presentación del destino consolidado (`direccion_entrega`/
        `localidad_entrega`/`region_entrega`/`estado_entrega`) sólo tiene
        sentido cuando el bloque de ROUTING del viaje -- el mismo `_bloque_
        routing_consolidado` que ya gobierna `distancia_km`/`estado_ruta`,
        nunca una regla paralela -- también quedó consolidado a `RUTA_
        CALCULADA`. Si el viaje tiene un único documento (o varios,
        legítimamente coherentes) que sí calculó ruta, esto es un no-op:
        exactamente el mismo valor que ya devolvía `_campo_ruta_
        consolidado`. Ningún dato por documento se toca -- `despachar_a_
        crudo`/las decisiones humanas existentes siguen intactas; esto
        sólo decide qué se PRESENTA como destino consolidado del viaje."""
        if any(d.destino_operacional_confirmado for d in self.documentos) and len(self._entregas_para_ruta()) == 1:
            # La identidad humana no depende de haber calculado una ruta;
            # una hermana documental reunida con ella no la contradice.
            return self._campo_ruta_consolidado(campo, self._documentos_destino())
        if _clave_normalizada(self._bloque_routing_consolidado()["estado_ruta"]) != "ruta_calculada":
            return ""
        return self._campo_ruta_consolidado(campo)

    def _documentos_destino(self) -> list[DocumentoViaje]:
        """Con una sola entrega, los mismos documentos que fijan su destino
        y ruta (`entregas.documentos_de_destino`); si no, todos."""
        def calcular():
            if len(self._entregas_para_ruta()) == 1:
                from atlas_core.entregas import documentos_de_destino

                return documentos_de_destino(self.documentos)
            return list(self.documentos)
        return list(self._derivado("documentos_destino", calcular))

    def _bloque_routing_consolidado(self) -> dict[str, str]:
        """Consolida la ruta como una unidad, nunca campo por campo.

        Un documento con una ruta calculada y otro con un fallo explícito
        no pueden aportar, respectivamente, los derivados y el diagnóstico
        de un supuesto estado único. Ante esa contradicción se conserva el
        único fallo coherente, pero se invalidan km/tiempo/proveedor.
        """
        return dict(self._derivado("bloque_routing", self._calcular_bloque_routing))

    def _calcular_bloque_routing(self) -> dict[str, str]:
        campos = (
            "distancia_km", "duracion_min", "proveedor_ruta",
            "estado_ruta", "motivo_ruta",
        )
        # Mismo criterio que `entregas._entrega_a_dict`: si una guía se
        # reunió por la identidad de catálogo confirmada (sólo identifica la
        # entrega, nunca cambia rutas), su propia ruta participa -- un fallo
        # suyo nunca queda oculto tras la ruta del destino humano.
        documentos_ruta = (
            list(self.documentos)
            if any(d.identidad_entrega_confirmada for d in self.documentos)
            else self._documentos_destino()
        )
        bloques = [
            {campo: str(getattr(documento, campo) or "").strip() for campo in campos}
            for documento in documentos_ruta
        ]
        informados = [bloque for bloque in bloques if any(bloque.values())]
        if not informados:
            return {campo: "" for campo in campos}

        # Las rutas de entregas distintas no representan una ruta del viaje.
        # Un fallo unico sigue siendo un diagnostico real, sin km ni tiempos.
        if len(self._entregas_para_ruta()) > 1:
            fallos = {(b["estado_ruta"], b["motivo_ruta"]) for b in informados
                      if b["estado_ruta"] and _clave_normalizada(b["estado_ruta"]) != "ruta_calculada"}
            salida = {campo: "" for campo in campos}
            if len(fallos) == 1:
                salida["estado_ruta"], salida["motivo_ruta"] = next(iter(fallos))
            return salida

        firmas = {tuple(bloque[campo] for campo in campos) for bloque in informados}
        if len(firmas) == 1:
            return informados[0]

        fallos = [
            bloque for bloque in informados
            if _clave_normalizada(bloque["estado_ruta"]) != "ruta_calculada"
        ]
        firmas_fallo = {
            (bloque["estado_ruta"], bloque["motivo_ruta"])
            for bloque in fallos
        }
        if len(firmas_fallo) == 1:
            estado, motivo = next(iter(firmas_fallo))
            return {
                "distancia_km": "",
                "duracion_min": "",
                "proveedor_ruta": "",
                "estado_ruta": estado,
                "motivo_ruta": motivo,
            }
        # Bloque VIAJE MULTIENTREGA V1.1 -- mismo criterio que
        # `entregas._routing_consolidado` (nunca una regla paralela
        # distinta, ver docstring de esa función para el caso real que lo
        # motivó, transporte 0000359510): varios documentos calcularon
        # EXITOSAMENTE una ruta pero con resultados numéricos distintos,
        # típicamente porque un typo de OCR en la dirección de uno de
        # ellos generó una geocodificación independiente y ligeramente
        # distinta del MISMO destino real. Nunca se promedia/inventa un
        # punto intermedio: si una ruta YA calculada es compartida por la
        # MAYORÍA ESTRICTA de los documentos exitosos, se reutiliza esa.
        # Ante empate real, Atlas se abstiene igual que siempre.
        if not fallos:
            conteo = Counter(tuple(bloque[campo] for campo in campos) for bloque in informados)
            firma_mayoritaria, votos = conteo.most_common(1)[0]
            if votos > len(informados) - votos:
                return dict(zip(campos, firma_mayoritaria))
        return {campo: "" for campo in campos}

    @property
    def despachar_a(self) -> str:
        # Bloque P1/P1.1 (BLOQUEANTE 2) -- mismo criterio conservador
        # que `_campo_ruta_consolidado` (exige coincidencia exacta entre
        # TODOS los documentos que sí traen dato: ausente nunca bloquea)
        # PERO un valor PRESENTE y DUDOSO/INVÁLIDO (p. ej. un fragmento
        # truncado, Bloque C1) nunca se trata como "documento sin dato":
        # a diferencia de la ausencia real, un documento con un destino
        # dudoso SÍ pudo haber traído una entrega DISTINTA a la de su
        # hermano -- compartir `numero_transporte` demuestra relación de
        # viaje, nunca igualdad de destino (caso real que lo motivó:
        # 472624 nunca debe heredar "SAN LUIS 1201 QUILICURA" de 472623
        # sólo porque su propio "SAN" quedó descartado). Con al menos un
        # documento dudoso/inválido presente, el destino consolidado del
        # viaje queda vacío -- nunca se elige el de otro documento.
        # `despachar_a_crudo` (evidencia documental) nunca se modifica --
        # esto sólo filtra qué participa en la consolidación PUBLICADA;
        # el ruteo/KM ya calculado (`direccion_entrega`/`estado_ruta`)
        # usa la dirección resuelta en el procesamiento, no esta
        # propiedad.
        valores_presentes = [d.despachar_a_crudo for d in self.documentos if _valor_presente(d.despachar_a_crudo)]
        if any(
            evaluar_credibilidad_direccion(valor).nivel != NivelCredibilidad.CONFIABLE
            for valor in valores_presentes
        ):
            return ""
        unicos = _valores_unicos(valores_presentes)
        return unicos[0] if len(unicos) == 1 else ""

    @property
    def direccion_entrega(self) -> str:
        return self._campo_destino_consolidado("direccion_entrega")

    @property
    def localidad_entrega(self) -> str:
        return self._campo_destino_consolidado("localidad_entrega") or self._territorio_recuperado()[0]

    @property
    def region_entrega(self) -> str:
        return self._campo_destino_consolidado("region_entrega") or self._territorio_recuperado()[1]

    def _territorio_recuperado(self) -> tuple[str, str]:
        """(comuna, región) del viaje cuando la consolidación de destino lo
        deja vacío pero sus guías lo determinan sin ambigüedad.

        `_campo_destino_consolidado` exige ruta del viaje `RUTA_CALCULADA`
        y texto idéntico, así que un viaje cuyas guías dicen todas "Renca"/
        "Metropolitana" queda sin comuna ni región cuando sus km difieren
        (0000367068), y "RM" frente a "Metropolitana" cuenta como
        contradicción (0000362665). Sólo se usa para el campo vacío: nunca
        reemplaza un valor ya consolidado ni toca las guías.

        Cada guía de destino (`_documentos_destino`) debe tener su propio
        destino resuelto (confirmado por humano, o ruta calculada sin
        entrega `REVISAR`); una guía en revisión o sin dato deja el viaje
        sin evidencia suficiente. La comuna exige una comuna oficial
        idéntica en todas, y "SANTIAGO" no basta: en las guías AZA suele
        ser la ciudad, no la comuna (`direccion_equivalente._CIUDAD_
        GENERICA`). La región se normaliza con `region_valida`, o se toma de
        la comuna oficial de la guía (catálogo territorial, sin
        geocodificar); si ambas existen y difieren, la guía se contradice y
        no se recupera nada."""
        from atlas_core.direccion_equivalente import _CIUDAD_GENERICA, comuna_oficial
        from atlas_core.territorio_chile import normalizar_comuna, region_valida

        documentos = self._documentos_destino()
        if not documentos or not all(
            d.destino_operacional_confirmado or (
                _clave_normalizada(d.estado_ruta) == "ruta_calculada"
                and _clave_normalizada(d.estado_entrega) != "revisar"
            )
            for d in documentos
        ):
            return "", ""
        comunas: list[tuple[str, str]] = []
        regiones: list[tuple[str, str]] = []
        for d in documentos:
            comuna = comuna_oficial(d.localidad_entrega) if _valor_presente(d.localidad_entrega) else ""
            region_comuna = (normalizar_comuna(comuna).region or "") if comuna else ""
            region = (region_valida(d.region_entrega) or "") if _valor_presente(d.region_entrega) else ""
            if region and region_comuna and _clave_normalizada(region) != _clave_normalizada(region_comuna):
                return "", ""
            comuna_util = "" if comuna == _CIUDAD_GENERICA else comuna
            comunas.append((comuna_util, str(d.localidad_entrega).strip() if comuna_util else ""))
            regiones.append((region or region_comuna, str(d.region_entrega).strip() if region else ""))

        def _unanime(pares: list[tuple[str, str]]) -> str:
            claves = {_clave_normalizada(clave) for clave, _ in pares}
            if "" in claves or len(claves) != 1:
                return ""
            literales = [literal for _, literal in pares if literal]
            return Counter(literales).most_common(1)[0][0] if literales else pares[0][0]

        return _unanime(comunas), _unanime(regiones)

    @property
    def estado_entrega(self) -> str:
        return self._campo_destino_consolidado("estado_entrega")

    @property
    def planta_origen_id(self) -> str:
        # Bloque ORIGEN DE VIAJE: a diferencia del resto de campos de ruta
        # (que exigen coincidencia exacta entre TODOS los documentos, ver
        # `_campo_ruta_consolidado`), la planta de origen se consolida con
        # jerarquía de fuente (GPS > documento) -- un origen documental
        # discrepante en un documento no degrada el origen ya confirmado
        # por GPS de otro documento del mismo viaje. Ver
        # `_resolver_origen_viaje`.
        return _resolver_origen_viaje(self.documentos)[0]

    @property
    def planta_origen_nombre(self) -> str:
        return _resolver_origen_viaje(self.documentos)[1]

    @property
    def origen_determinado_por(self) -> str:
        return _resolver_origen_viaje(self.documentos)[2]

    @property
    def evidencia_origen(self) -> str:
        return _resolver_origen_viaje(self.documentos)[3]

    @property
    def distancia_km(self) -> str:
        return self._bloque_routing_consolidado()["distancia_km"]

    @property
    def duracion_min(self) -> str:
        return self._bloque_routing_consolidado()["duracion_min"]

    @property
    def proveedor_ruta(self) -> str:
        return self._bloque_routing_consolidado()["proveedor_ruta"]

    @property
    def estado_ruta(self) -> str:
        return self._bloque_routing_consolidado()["estado_ruta"]

    @property
    def motivo_ruta(self) -> str:
        return self._bloque_routing_consolidado()["motivo_ruta"]

    @property
    def proveedor_telemetria(self) -> str:
        return self._campo_ruta_consolidado("proveedor_telemetria")

    @property
    def estado_telemetria(self) -> str:
        return self._campo_ruta_consolidado("estado_telemetria")

    @property
    def origen_gps(self) -> str:
        return self._campo_ruta_consolidado("origen_gps")

    @property
    def planta_gps_id(self) -> str:
        return self._campo_ruta_consolidado("planta_gps_id")

    @property
    def planta_gps_nombre(self) -> str:
        return self._campo_ruta_consolidado("planta_gps_nombre")

    @property
    def hora_entrada_gps(self) -> str:
        return self._campo_ruta_consolidado("hora_entrada_gps")

    @property
    def hora_salida_gps(self) -> str:
        return self._campo_ruta_consolidado("hora_salida_gps")

    @property
    def distancia_gps_km(self) -> str:
        return self._campo_ruta_consolidado("distancia_gps_km")

    @property
    def evidencia_telemetria(self) -> str:
        return self._campo_ruta_consolidado("evidencia_telemetria")

    @property
    def motivo_origen_gps(self) -> str:
        return self._campo_ruta_consolidado("motivo_origen_gps")

    @property
    def latitud_estadia_gps(self) -> str:
        return self._campo_ruta_consolidado("latitud_estadia_gps")

    @property
    def longitud_estadia_gps(self) -> str:
        return self._campo_ruta_consolidado("longitud_estadia_gps")

    @property
    def duracion_estadia_gps_min(self) -> str:
        return self._campo_ruta_consolidado("duracion_estadia_gps_min")

    @property
    def entregas(self) -> list[dict[str, object]]:
        """Bloque VIAJE MULTIENTREGA V1 -- derivación (no persistente) de las
        1..N entregas/paradas ya inferibles desde los documentos del viaje.
        Compartir `numero_transporte` nunca basta para agrupar dos
        documentos en la misma entrega (caso real 0000352376: 464698/464699
        a una comuna, 464700 a otra). Con un único destino inferible, la
        lista tiene un solo elemento -- Desktop mantiene entonces la ficha
        de Logística compacta de siempre. Ver `atlas_core.entregas`."""
        from atlas_core.entregas import derivar_entregas

        return derivar_entregas(self.documentos)

    @property
    def documentos_operacionales(self) -> list[dict[str, str]]:
        """Bloque P1.1 (BLOQUEANTE 1) -- representación PUBLICABLE, POR
        DOCUMENTO, de cliente/obra_destino/material/destino -- nunca la
        lista agregada (`clientes`/`obras_destino`/`materiales`, que
        pierde correspondencia por documento cuando hay más de uno con
        valores distintos) ni `evidencia`/`evidencias_documentos` (OCR
        crudo, sólo para diagnóstico/B1/trazabilidad -- Desktop
        (`consolidacion_viaje.js`) usaba ese crudo como sustituto de un
        valor publicable, exactamente el "error con falsa seguridad"
        que este bloque cierra: podía volver a mostrar el bloque OCR
        contaminado como Material, o "TRANSPORTES" como Obra, aunque
        Motor ya hubiera publicado NO DETERMINADO).

        Cada entrada se evalúa de forma INDEPENDIENTE por documento --
        nunca recuperada de un documento hermano sólo por compartir
        `numero_transporte` (Bloque P1.1, BLOQUEANTE 2: eso no
        demuestra igualdad de campo). `peso_kg` se conserva tal cual
        (la capa de credibilidad sólo lo marca sospechoso, nunca lo
        oculta ni lo reemplaza, ver `credibilidad_campos.evaluar_
        credibilidad_peso`)."""
        return [
            {
                "archivo": d.archivo,
                "numero_guia": d.numero_guia,
                "cliente": valor_publicable(d.cliente, evaluar_credibilidad_entidad_nombre),
                "obra_destino": valor_publicable(d.obra_destino, evaluar_credibilidad_entidad_nombre),
                "descripcion_material": d.material_publicable,
                "despachar_a_crudo": valor_publicable(d.despachar_a_crudo, evaluar_credibilidad_direccion),
                "peso_kg": d.peso_kg,
                # Destino confirmado por una persona (ficha B1, Revisión o
                # «el destino de la guía N es …»): Desktop, Excel y PDF lo
                # muestran por documento en lugar de la lectura impresa.
                **({"direccion_operacional": d.direccion_entrega, "comuna_operacional": d.localidad_entrega}
                   if d.destino_operacional_confirmado else {}),
                # Chofer corregido por una persona (caso real 493927): el
                # informe MBT lo muestra en lugar del nombre impreso/OCR.
                **({"chofer": d.chofer, "rut_chofer": d.rut_chofer}
                   if d.chofer_operacional_confirmado else {}),
            }
            for d in self.documentos
        ]

    def a_dict(self) -> dict[str, object]:
        return {
            "viaje_id": self.viaje_id,
            "numero_transporte": self.numero_transporte,
            "transportes_aza": list(self.transportes_aza) or [self.numero_transporte],
            "fecha": self.fecha,
            "estado": self.estado.value,
            "motivos_revision": [m.value for m in self.motivos_revision],
            "documentos": [d.archivo for d in self.documentos],
            "numeros_guia": self.numeros_guia,
            "clientes": self.clientes,
            "obras_destino": self.obras_destino,
            "origenes": self.origenes,
            "choferes": self.choferes,
            "ruts_chofer": self.ruts_chofer,
            "patentes_tracto": self.patentes_tracto,
            "patentes_rampla": self.patentes_rampla,
            "materiales": self.materiales,
            "tipos_carga": self.tipos_carga,
            "peso_total_viaje_kg": self.peso_total_viaje_kg,
            "hora_entrada_aza": self.hora_entrada_aza,
            "hora_salida_aza": self.hora_salida_aza,
            "permanencia_minutos": self.permanencia_minutos,
            "despachar_a": self.despachar_a,
            "direccion_entrega": self.direccion_entrega,
            "localidad_entrega": self.localidad_entrega,
            "region_entrega": self.region_entrega,
            "estado_entrega": self.estado_entrega,
            "planta_origen_id": self.planta_origen_id,
            "planta_origen_nombre": self.planta_origen_nombre,
            "origen_determinado_por": self.origen_determinado_por,
            "evidencia_origen": self.evidencia_origen,
            "distancia_km": self.distancia_km,
            "duracion_min": self.duracion_min,
            "proveedor_ruta": self.proveedor_ruta,
            "estado_ruta": self.estado_ruta,
            "motivo_ruta": self.motivo_ruta,
            "proveedor_telemetria": self.proveedor_telemetria,
            "estado_telemetria": self.estado_telemetria,
            "origen_gps": self.origen_gps,
            "planta_gps_id": self.planta_gps_id,
            "planta_gps_nombre": self.planta_gps_nombre,
            "hora_entrada_gps": self.hora_entrada_gps,
            "hora_salida_gps": self.hora_salida_gps,
            "distancia_gps_km": self.distancia_gps_km,
            "evidencia_telemetria": self.evidencia_telemetria,
            "motivo_origen_gps": self.motivo_origen_gps,
            "latitud_estadia_gps": self.latitud_estadia_gps,
            "longitud_estadia_gps": self.longitud_estadia_gps,
            "duracion_estadia_gps_min": self.duracion_estadia_gps_min,
            "evidencias_documentos": [d.evidencia for d in self.documentos],
            "documentos_operacionales": self.documentos_operacionales,
            "entregas": self.entregas,
            "fecha_creacion": self.fecha_creacion,
            "fecha_ingesta": self.fecha_ingesta,
        }


# Anotaciones de proyección que `reporte_viajes` agrega a la fila: no son
# evidencia documental ni forman parte de la huella de deduplicación.
_CLAVES_PROYECCION_PRIVADAS = frozenset({
    "_identidad_entrega_confirmada", "_material_humano_confirmado", "_identidad_destino",
})


def _documento_desde_fila(
    fila: Mapping[str, object],
    *,
    normalizador_chofer: Callable[[str], str] | None,
    resolver_patente: Callable[[str, str, str], str] | None = None,
    choferes_operacionales: Mapping[str, Mapping[str, str]] | None = None,
) -> DocumentoViaje:
    original = fila.get("_evidencia_documental_original")
    evidencia_fila = original if isinstance(original, Mapping) else fila
    evidencia = {str(clave): str(valor or "") for clave, valor in evidencia_fila.items()
                 if clave not in _CLAVES_PROYECCION_PRIVADAS}
    chofer_original = str(fila.get("chofer", "")).strip()
    chofer = (
        normalizador_chofer(chofer_original)
        if normalizador_chofer and _valor_presente(chofer_original)
        else chofer_original
    )
    rut_chofer = str(fila.get("rut_chofer", "")).strip()
    # Chofer operacional fijado por un humano para ESTE documento (ver
    # `atlas_core.chofer_operacional`): sólo cambia el valor operacional;
    # `evidencia` ya conserva el nombre y el RUT impresos tal cual.
    correccion = (choferes_operacionales or {}).get(str(fila.get("archivo", "")).strip())
    if correccion:
        chofer, rut_chofer = correccion["nombre"], correccion["rut"]
    chofer_operacional_confirmado = bool(correccion)
    # Bloque VEHÍCULO D1 (cierre, G1) -- `evidencia` (arriba) ya capturó la
    # fila documental tal cual, byte a byte, ANTES de este bloque: la
    # evidencia original (p. ej. "JD6659") sigue disponible íntegra en
    # `evidencias_documentos` del viaje pase lo que pase aquí. Lo que se
    # resuelve abajo es sólo el VALOR OPERACIONAL de `DocumentoViaje`
    # (usado por `Viaje.patentes_tracto`/`patentes_rampla` y por la
    # detección de `CONFLICTO_PATENTE_TRACTO`/`CONFLICTO_PATENTE_RAMPLA`
    # más abajo en `agrupar_viajes`) -- mismo patrón ya usado arriba para
    # `chofer`/`normalizador_chofer`. Sin `resolver_patente` (compatible
    # hacia atrás, comportamiento idéntico al de siempre), o sin una
    # decisión humana ya aplicada para esta guía/campo/valor exactos, el
    # valor operacional es el mismo documental sin cambios -- nunca
    # inventa ni asume una corrección que nadie confirmó.
    numero_guia_doc = str(fila.get("numero_guia", "")).strip()
    patente_tracto_doc = str(fila.get("patente_tracto", "")).strip()
    patente_rampla_doc = str(fila.get("patente_rampla", "")).strip()
    # P0 patentes por asignación vigente: un resolver que declara
    # `resuelve_ausentes` también completa una patente que la guía no trae
    # (sólo con la asignación vigente del chofer de ese documento).
    resuelve_ausentes = bool(getattr(resolver_patente, "resuelve_ausentes", False))
    patente_tracto = (
        resolver_patente(numero_guia_doc, "patente_tracto", patente_tracto_doc)
        if resolver_patente and (resuelve_ausentes or _valor_presente(patente_tracto_doc))
        else patente_tracto_doc
    )
    patente_rampla = (
        resolver_patente(numero_guia_doc, "patente_rampla", patente_rampla_doc)
        if resolver_patente and (resuelve_ausentes or _valor_presente(patente_rampla_doc))
        else patente_rampla_doc
    )
    # Bloque ORIGEN DE VIAJE: antes leía columnas "origen"/"planta_origen",
    # ninguna existente en el esquema real (la columna real, ya poblada por
    # el enriquecimiento logístico, es "planta_origen_nombre") -- `origen`
    # quedaba siempre vacío, y con eso tanto `Viaje.origenes` (lista de
    # auditoría, todas las plantas distintas vistas en los documentos del
    # viaje) como el conflicto de origen (ver `_resolver_origen_viaje` más
    # abajo, que ya no depende de este campo) perdían su única fuente real.
    origen = str(fila.get("planta_origen_nombre", ""))
    return DocumentoViaje(
        archivo=str(fila.get("archivo", "")).strip(),
        numero_guia=str(fila.get("numero_guia", "")).strip(),
        cliente=str(fila.get("cliente", "")).strip(),
        obra_destino=str(fila.get("obra_destino", "")).strip(),
        origen=origen.strip(),
        chofer=str(chofer).strip(),
        chofer_original=chofer_original,
        rut_chofer=rut_chofer,
        patente_tracto=patente_tracto,
        patente_rampla=patente_rampla,
        descripcion_material=str(fila.get("descripcion_material", "")).strip(),
        tipo_carga=str(fila.get("tipo_carga", "")).strip(),
        peso_kg=str(fila.get("peso_kg", "")).strip(),
        hora_entrada_aza=str(fila.get("hora_entrada_aza", "")).strip(),
        hora_salida_aza=str(fila.get("hora_salida_aza", "")).strip(),
        permanencia_minutos=str(fila.get("permanencia_minutos", "")).strip(),
        despachar_a_crudo=str(fila.get("despachar_a_crudo", "")).strip(),
        direccion_entrega=str(fila.get("direccion_entrega", "")).strip(),
        localidad_entrega=str(fila.get("localidad_entrega", "")).strip(),
        region_entrega=str(fila.get("region_entrega", "")).strip(),
        estado_entrega=str(fila.get("estado_entrega", "")).strip(),
        planta_origen_id=str(fila.get("planta_origen_id", "")).strip(),
        planta_origen_nombre=str(fila.get("planta_origen_nombre", "")).strip(),
        origen_determinado_por=str(fila.get("origen_determinado_por", "")).strip(),
        evidencia_origen=str(fila.get("evidencia_origen", "")).strip(),
        distancia_km=str(fila.get("distancia_km", "")).strip(),
        duracion_min=str(fila.get("duracion_min", "")).strip(),
        proveedor_ruta=str(fila.get("proveedor_ruta", "")).strip(),
        estado_ruta=str(fila.get("estado_ruta", "")).strip(),
        motivo_ruta=str(fila.get("motivo_ruta", "")).strip(),
        proveedor_telemetria=str(fila.get("proveedor_telemetria", "")).strip(),
        estado_telemetria=str(fila.get("estado_telemetria", "")).strip(),
        origen_gps=str(fila.get("origen_gps", "")).strip(),
        planta_gps_id=str(fila.get("planta_gps_id", "")).strip(),
        planta_gps_nombre=str(fila.get("planta_gps_nombre", "")).strip(),
        hora_entrada_gps=str(fila.get("hora_entrada_gps", "")).strip(),
        hora_salida_gps=str(fila.get("hora_salida_gps", "")).strip(),
        distancia_gps_km=str(fila.get("distancia_gps_km", "")).strip(),
        evidencia_telemetria=str(fila.get("evidencia_telemetria", "")).strip(),
        motivo_origen_gps=str(fila.get("motivo_origen_gps", "")).strip(),
        latitud_estadia_gps=str(fila.get("latitud_estadia_gps", "")).strip(),
        longitud_estadia_gps=str(fila.get("longitud_estadia_gps", "")).strip(),
        duracion_estadia_gps_min=str(fila.get("duracion_estadia_gps_min", "")).strip(),
        fecha_ingesta_utc=str(fila.get("fecha_ingesta_utc", "")).strip(),
        evidencia=evidencia,
        destino_operacional_confirmado=isinstance(original, Mapping),
        identidad_entrega_confirmada=fila.get("_identidad_entrega_confirmada"),
        material_humano_confirmado=fila.get("_material_humano_confirmado") is True,
        identidad_destino=fila.get("_identidad_destino"),
        chofer_operacional_confirmado=chofer_operacional_confirmado,
    )


def _deduplicar_filas(
    filas: Iterable[Mapping[str, object]],
) -> list[Mapping[str, object]]:
    """Evita duplicados exactos y fija un orden independiente de la entrada."""
    unicas: dict[tuple[tuple[str, str], ...], Mapping[str, object]] = {}
    for fila in filas:
        huella = tuple(
            sorted((str(k), str(v or "")) for k, v in fila.items() if k not in _CLAVES_PROYECCION_PRIVADAS)
        )
        unicas.setdefault(huella, fila)
    return [unicas[huella] for huella in sorted(unicas)]


def agrupar_viajes(
    filas: Iterable[Mapping[str, object]],
    *,
    normalizador_chofer: Callable[[str], str] | None = None,
    resolver_patente: Callable[[str, str, str], str] | None = None,
    guias_revision_humana: Iterable[str] | None = None,
    reloj: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    generador_id: Callable[[], str] | None = None,
    agrupaciones_transporte: Mapping[str, str] | None = None,
    pesos_viaje_confirmados: Mapping[str, int] | None = None,
    choferes_operacionales: Mapping[str, Mapping[str, str]] | None = None,
) -> tuple[list[Viaje], list[dict[str, object]]]:
    """Agrupa por transporte y conserva toda contradicción como revisión.

    ``choferes_operacionales`` ({archivo: {nombre, rut}}, ver
    `atlas_core.chofer_operacional`): chofer operacional fijado por un humano
    para ese documento exacto. Las demás guías del viaje conservan el suyo;
    si difieren, el conflicto de chofer se mantiene visible.

    ``pesos_viaje_confirmados`` ({transporte: peso total en kg}, ver
    `pesos_viaje_confirmados_por_ledger`): un peso total que Javier ya
    confirmó como correcto para ese transporte no vuelve a marcar
    `PESO_TOTAL_VIAJE_IMPLAUSIBLE` mientras el total vigente sea ese mismo.

    ``agrupaciones_transporte`` ({transporte: transporte principal}, ver
    `atlas_core.agrupacion_viajes`): transportes AZA que un humano confirmó
    como UN mismo viaje físico se agrupan bajo el principal (mismo
    `viaje_id`/`numero_transporte` que tendría éste solo; todos en
    `transportes_aza`). Sin agrupaciones, comportamiento histórico idéntico.

    Cuando se entrega ``guias_revision_humana`` (la bandeja canónica), una
    dependencia operacional sin resolver pero sin decisión accionable queda
    ``INCOMPLETO_TECNICO``. Sin ese argumento se conserva la semántica binaria
    histórica para llamadores antiguos.
    """
    guias_humanas = (
        {str(g).strip() for g in guias_revision_humana if str(g).strip()}
        if guias_revision_humana is not None else None
    )
    grupos: dict[str, list[Mapping[str, object]]] = {}
    sin_transporte: list[dict[str, object]] = []
    grupo_de_transporte = {
        _clave_normalizada(t): _clave_normalizada(p) for t, p in (agrupaciones_transporte or {}).items()
    }
    pesos_confirmados = {
        grupo_de_transporte.get(_clave_normalizada(t), _clave_normalizada(t)): int(p)
        for t, p in (pesos_viaje_confirmados or {}).items()
    }

    for fila in _deduplicar_filas(filas):
        # P-026: un documento SUPERADO por otro del mismo documento físico se
        # conserva en el dataset (con su original y su error) pero no es un
        # viaje ni un documento sin transporte pendiente.
        if str(fila.get("estado_procesamiento", "")).strip() == "SUPERADO":
            continue
        transporte = str(fila.get("numero_transporte", "")).strip()
        if not transporte_valido(transporte):
            sin_transporte.append(dict(fila))
            continue
        clave = _clave_normalizada(transporte)
        grupos.setdefault(grupo_de_transporte.get(clave, clave), []).append(fila)

    viajes: list[Viaje] = []
    ahora = reloj().isoformat()
    for clave_transporte, filas_grupo in grupos.items():
        documentos = [
            _documento_desde_fila(
                fila, normalizador_chofer=normalizador_chofer, resolver_patente=resolver_patente,
                choferes_operacionales=choferes_operacionales,
            )
            for fila in filas_grupo
        ]
        fechas_originales = [str(f.get("fecha", "")).strip() for f in filas_grupo]
        fechas_desktop = [_fecha_para_desktop(valor) for valor in fechas_originales]
        # Bloque ORIGEN DE VIAJE: CONFLICTO_ORIGEN antes comparaba `d.origen`
        # (columna inexistente en el esquema real -- siempre vacío, nunca se
        # disparaba, ver comentario en `_documento_desde_fila`). Ahora usa la
        # misma resolución con jerarquía de fuente (GPS > documento) que ya
        # consolida `planta_origen_*` a nivel de viaje -- sólo es conflicto
        # real cuando dos o más documentos coinciden en la MEJOR fuente
        # disponible y aun así discrepan en la planta; un origen documental
        # discrepante que ya perdió frente a un GPS confirmado no cuenta
        # como conflicto (jerarquía, no empate).
        _, _, _, _, hay_conflicto_origen = _resolver_origen_viaje(documentos)
        # Bloque VIAJES MULTIGUÍA/MULTICLIENTE/MULTIOBRA -- causa raíz real
        # (transporte 0000352376, guías 464698/464699/464700, auditoría
        # previa): esta tupla comparaba `cliente`/`obra_destino` con el
        # MISMO criterio de unanimidad (`_valores_compatibles`) que los
        # campos que sí describen el VEHÍCULO/VIAJE FÍSICO (chofer, RUT,
        # patente, fecha, hora) -- un solo camión, un solo chofer, una
        # sola fecha, pero un mismo transporte puede legítimamente llevar
        # varias entregas a clientes/obras distintos (ya lo reconoce
        # `Viaje.clientes`/`obras_destino`, Bloque P1/P1.1, caso real
        # 472623/472624: "un mismo transporte puede llevar múltiples
        # entregas/obras/clientes distintos" -- esta detección nunca se
        # actualizó para coincidir con esa misma premisa). Diversidad de
        # cliente/obra NUNCA es, por sí sola, evidencia de que dos
        # documentos contradigan el mismo hecho -- `destino/dirección`
        # (`_campo_destino_consolidado`) y `material`
        # (`Viaje.materiales`) ya tratan esa misma diversidad como
        # legítima, publicando listas en vez de exigir unanimidad; sólo
        # cliente/obra_destino seguían tratándose como si el viaje fuera
        # de un único cliente/obra. Una contradicción real dentro del
        # MISMO hecho operacional (p. ej. 464265/`DESTINO_CONTRADICE_
        # CATALOGO_CONFIRMADO`, un documento cuyo propio destino
        # contradice el catálogo ya confirmado para su obra) sigue
        # detectándose -- eso vive en `motivo_ruta`/las decisiones
        # `DESTINO_NO_RESUELTO`, un mecanismo totalmente distinto, nunca
        # tocado aquí.
        # Bloque VENTANA DE PLANTA COMÚN -- caso real 0000356848: una hora
        # de entrada/salida sólo es CONFLICTO si no puede explicarse como
        # timbre parcial o mal asignado de una única visita a planta ya
        # leída completa por una guía hermana del mismo transporte+planta
        # (ver `_ventana_planta_comun`). Nunca inventa ni copia horas.
        ventana_planta_comun = _ventana_planta_comun(documentos) is not None
        _horas_compatibles = (
            lambda valores, _ok=ventana_planta_comun: _ok or _valores_compatibles(valores)
        )
        transportes_grupo = sorted({str(f["numero_transporte"]).strip() for f in filas_grupo})
        multitransporte = len({_clave_normalizada(t) for t in transportes_grupo}) > 1
        if multitransporte:
            # Viaje físico multitransporte (agrupación humana): cada
            # transporte AZA es SU PROPIA visita a planta, con su propia
            # ventana de horas -- sólo es conflicto una discrepancia DENTRO
            # de un mismo transporte. Chofer/fecha/vehículo siguen
            # exigiendo unanimidad en todo el viaje.
            por_transporte: dict[str, list[DocumentoViaje]] = {}
            for fila, documento in zip(filas_grupo, documentos):
                por_transporte.setdefault(
                    _clave_normalizada(fila["numero_transporte"]), []).append(documento)

            def _horas_por_transporte(campo: str) -> bool:
                return all(
                    _ventana_planta_comun(docs) is not None
                    or _valores_compatibles([getattr(d, campo) for d in docs])
                    for docs in por_transporte.values()
                )

            entrada_ok = _horas_por_transporte("hora_entrada_aza")
            salida_ok = _horas_por_transporte("hora_salida_aza")
            # Mismo criterio para el ORIGEN: cada transporte es su propia
            # carga en su propia planta (viaje multiplanta confirmado por un
            # humano). Sólo es conflicto una contradicción DENTRO de un
            # mismo transporte; el viaje no publica una planta única.
            hay_conflicto_origen = any(
                _resolver_origen_viaje(docs)[4] for docs in por_transporte.values()
            )
            _horas_entrada = lambda _valores, _ok=entrada_ok: _ok  # noqa: E731
            _horas_salida = lambda _valores, _ok=salida_ok: _ok  # noqa: E731
        else:
            _horas_entrada = _horas_salida = _horas_compatibles
        campos_conflicto = (
            (MotivoRevision.CONFLICTO_FECHA, [valor or "" for valor in fechas_desktop], _valores_compatibles),
            (MotivoRevision.CONFLICTO_CHOFER, [d.chofer for d in documentos], _valores_compatibles),
            (MotivoRevision.CONFLICTO_RUT_CHOFER, [d.rut_chofer for d in documentos], _valores_compatibles_rut),
            (MotivoRevision.CONFLICTO_ORIGEN, [], lambda _valores, _c=hay_conflicto_origen: not _c),
            (MotivoRevision.CONFLICTO_PATENTE_TRACTO, [d.patente_tracto for d in documentos], _valores_compatibles),
            (MotivoRevision.CONFLICTO_PATENTE_RAMPLA, [d.patente_rampla for d in documentos], _valores_compatibles),
            (MotivoRevision.CONFLICTO_HORA_ENTRADA, [d.hora_entrada_aza for d in documentos], _horas_entrada),
            (MotivoRevision.CONFLICTO_HORA_SALIDA, [d.hora_salida_aza for d in documentos], _horas_salida),
        )
        motivos = [
            motivo for motivo, valores, comparador in campos_conflicto
            if not comparador(valores)
        ]
        if any(
            _valor_presente(original) and normalizada is None
            for original, normalizada in zip(fechas_originales, fechas_desktop)
        ):
            motivos.append(MotivoRevision.FECHA_NO_COMPATIBLE_DESKTOP)
        # Bloque O3 -- peso total del viaje físicamente implausible (>30t,
        # ver `credibilidad_campos.evaluar_credibilidad_peso_total_viaje`).
        # Mismo criterio que `Viaje.peso_total_viaje_kg`: sólo se evalúa
        # cuando TODOS los documentos tienen un peso numérico válido -- una
        # suma parcial (algún documento sin peso) nunca es evidencia de
        # nada. Nunca corrige el peso, sólo señala para revisión humana.
        pesos_documentos = [_peso_kg_numerico(d.peso_kg) for d in documentos]
        if pesos_documentos and all(peso is not None for peso in pesos_documentos):
            peso_total_viaje = str(sum(pesos_documentos))
            confirmado_por_humano = (
                pesos_confirmados.get(clave_transporte) == sum(pesos_documentos)
            )
            if (
                evaluar_credibilidad_peso_total_viaje(peso_total_viaje).nivel != NivelCredibilidad.CONFIABLE
                and not confirmado_por_humano
            ):
                motivos.append(MotivoRevision.PESO_TOTAL_VIAJE_IMPLAUSIBLE)
        # Un documento marcado REVISAR por el pipeline (campos ausentes,
        # recuperación geométrica, chofer no homologado, etc.) nunca puede
        # quedar CONFIRMADO en silencio a nivel de viaje, tenga o no
        # contradicciones con otros documentos del mismo transporte. Esto es
        # independiente y se suma a los conflictos ya detectados arriba.
        documentos_no_ok = [fila for fila in filas_grupo if _documento_marca_revision(fila)]
        hay_revision_documental = bool(documentos_no_ok)
        if hay_revision_documental:
            motivos.append(MotivoRevision.DOCUMENTO_REQUIERE_REVISION)
        hay_conflicto = bool([m for m in motivos if m != MotivoRevision.DOCUMENTO_REQUIERE_REVISION])
        hay_decision_humana = bool(
            guias_humanas is not None
            and any(str(fila.get("numero_guia", "")).strip() in guias_humanas for fila in filas_grupo)
        )
        if not motivos:
            estado_viaje = EstadoViaje.CONFIRMADO
        elif guias_humanas is None or hay_conflicto or hay_decision_humana:
            estado_viaje = EstadoViaje.REQUIERE_REVISION
        else:
            estado_viaje = EstadoViaje.INCOMPLETO_TECNICO
        fecha = next((valor for valor in fechas_desktop if valor), "")
        identificador = (
            generador_id()
            if generador_id
            else str(uuid5(NAMESPACE_URL, f"atlas:viaje:{clave_transporte}"))
        )
        viajes.append(
            Viaje(
                viaje_id=identificador,
                numero_transporte=(transportes_grupo[0] if multitransporte
                                   else str(filas_grupo[0]["numero_transporte"]).strip()),
                fecha=fecha,
                documentos=documentos,
                estado=estado_viaje,
                motivos_revision=motivos,
                fecha_creacion=ahora,
                transportes_aza=transportes_grupo if multitransporte else [],
            )
        )
    return viajes, sin_transporte
