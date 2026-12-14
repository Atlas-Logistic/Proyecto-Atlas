"""Resolución de DESTINO DE ENTREGA (Bloque ENTREGAS E1).

Regla de negocio operacional (definida por Javier, **prevalece sobre
inferencias anteriores de D2/D3/D3.1**): `DESPACHAR A` es la fuente
PRINCIPAL y AUTORITATIVA del destino geográfico de la ruta. La ruta debe
ser:

    PLANTA ORIGEN -> DESPACHAR A

nunca:

    PLANTA ORIGEN -> dirección del cliente/sitio registrado

aunque ese sitio esté "confirmado" como identidad comercial en
`destinos_maestros.json` (Bloque D2/D3: `DIRECCION`/`COMUNA`/
`COD DESTINATARIO` identifican el sitio/obra **registrado** contra el
que se emite la guía -- útil para clasificación/recurrencia, nunca como
reemplazo del punto de entrega real).

Auditoría real del bloque E1 (14 guías, 11 lecturas usables de `COMUNA`
+ `DESPACHAR A`): el campo `COMUNA` del formulario **coincide** con la
comuna real de entrega solo quando la entrega cae dentro de la misma
comuna/región que el sitio registrado (~8/11 casos, incluida coincidencia
casual en 2 casos donde la calle exacta de `DESPACHAR A` difiere de
`DIRECCION` pero la comuna sí coincide) -- pero en los 3 casos de entrega
interregional observados (464170: Mejillones/Antofagasta; 464264-465:
Coronel/Biobío; 464367: aparente Ñuble), `COMUNA` siguió mostrando la
comuna RM del sitio registrado, **no** la comuna real de entrega. Por
tanto este módulo **nunca** reutiliza `COMUNA` para geocodificar
`DESPACHAR A` -- geocodifica el texto crudo de `DESPACHAR A` tal cual,
dejando que el proveedor de geocodificación (contexto territorial real,
Chile) determine la localidad.
"""

from __future__ import annotations

import json
import re

from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from atlas_core.catalogo_destinos import (
    calle_de_direccion_catalogo,
    Destino,
    EstadoCalidadDestino,
    EstadoVigenciaDestino,
    consolidar_destinos_equivalentes,
    _distancia_metros,
    direccion_confirmada_coincide,
    normalizar_nombre_destino,
    nucleo_direccion_equivalente,
    numeracion_con_ruido_ocr,
    variantes_nombre_via,
)
from atlas_core.geografia import EstadoNormalizacion, cargar_geografia
from atlas_core.geografia.base_local import (
    BaseGeograficaLocal,
    evidencia_local_para_direccion,
)
from atlas_core.catalogo_plantas import Planta
from atlas_core.credibilidad_campos import NivelCredibilidad, evaluar_credibilidad_direccion
from atlas_core.direccion_equivalente import (
    calle_numero_normalizado,
    comuna_oficial,
    extension_geografica_compatible,
)
from atlas_core.extractor import (
    _despachar_a_lineal_contaminado,
    contiene_residuo_etiqueta_compuesta,
    limpiar_residuo_etiqueta_compuesta,
    limpiar_sufijo_chofer_pegado,
    limpiar_sufijo_rut_pegado,
    _extraer_despachar_a_geometrico,
    _texto_simple,
    _token_coincide_tolerante,
    _tokens_valor,
)
from atlas_core.rutas.destino_estructurado import extraer_identificadores_destino
from atlas_core.rutas.geocerca import (
    RADIO_GEOCERCA_KM_PREDETERMINADO,
    coordenada_ruteo_planta,
    distancia_km_haversine,
)
from atlas_core.rutas.modelos import CandidatoGeocodificacion, Coordenadas, EstadoRuta
from atlas_core.rutas.posicion_vehiculo import ProveedorPosicionVehiculo
from atlas_core.rutas.proveedor import ProveedorRutas
from atlas_core.territorio_chile import (
    ESTADO_COMUNA_EXACTA,
    ESTADO_COMUNA_NORMALIZADA_SEGURA,
    normalizar_comuna,
    normalizar_direccion_con_comunas,
    region_valida,
)

# Confianza mínima (score de Pelias/ORS, 0-1) para aceptar un único
# candidato sin ambigüedad como resuelto. Por debajo de este umbral, o
# sin score informado, se marca REVISAR igual que si hubiera múltiples
# candidatos -- ante duda, abstención, nunca "el más cercano a AZA".
UMBRAL_CONFIANZA_MINIMA = 0.5

# Radio dentro del cual varios candidatos de geocodificación se
# consideran "el mismo lugar real" (p. ej. números de casa vecinos sobre
# la misma calle que Pelias no pudo calzar exacto) en vez de una
# ambigüedad genuina de ubicación. Calibrado con evidencia real (Bloque
# E1): 5 candidatos de "AV. ALMTE. LATORRE 843, MEJILLONES" cayeron
# dentro de ~350 m entre sí (misma cuadra, mismo lado de calle) -- eso
# NO es la ambigüedad que la regla de negocio pide evitar. La ambigüedad
# real a evitar es la de calles homónimas entre comunas/regiones/países
# (p. ej. "SANTA ISABEL 585" devolvió resultados en Perú, Argentina,
# Puerto Rico y DOS puntos distintos dentro de Lampa, RM) -- eso sigue
# marcándose REVISAR sin excepción.
MARGEN_MISMO_LUGAR_KM = 1.0

ESTADO_RESUELTO = "RESUELTO"
ESTADO_REVISAR = "REVISAR"
ESTADO_SIN_DATO = "SIN_DATO"

FUENTE_COORDENADA_CANONICA_CONFIRMADA = "COORDENADA_CANONICA_CONFIRMADA"
FUENTE_COORDENADA_CANONICA_EVIDENCIA_FUERTE = "COORDENADA_CANONICA_EVIDENCIA_FUERTE"


@dataclass(frozen=True)
class ResultadoDestinoEntrega:
    """Resultado de resolver el punto real de entrega de un viaje.

    `despachar_a_crudo` se preserva siempre tal como aparece en el
    documento -- nunca se descarta, incluso si la geocodificación falla o
    queda en revisión, para no perder la evidencia original.
    """

    despachar_a_crudo: str = ""
    coordenadas: Coordenadas | None = None
    etiqueta_geocodificada: str = ""
    confianza: float | None = None
    estado: str = ESTADO_SIN_DATO
    motivo: str = ""
    # Bloque E2E R1: localidad/región tal como las devuelve el
    # geocodificador (Pelias) para el candidato aceptado -- nunca
    # derivadas de `DIRECCION`/`COMUNA` del sitio registrado (ver regla de
    # negocio del módulo). Vacías si el candidato no las trae o si no hubo
    # candidato aceptado.
    localidad: str = ""
    region: str = ""
    codigo_pais: str = ""
    codigo_unidad: str = ""
    codigo_contexto: str = ""
    # Bloque TELEMETRÍA T1 -- "TELEMETRIA_GPS" cuando un punto GPS real
    # (breadcrumb) ayudó a descartar candidatos y dejar uno solo coherente;
    # vacío en cualquier otro caso (comportamiento idéntico a antes de
    # este bloque).
    metodo_confirmacion: str = ""

    def a_dict(self) -> dict[str, str]:
        return {
            "despachar_a_crudo": self.despachar_a_crudo,
            "longitud_entrega": str(self.coordenadas.longitud) if self.coordenadas else "",
            "latitud_entrega": str(self.coordenadas.latitud) if self.coordenadas else "",
            "etiqueta_geocodificada": self.etiqueta_geocodificada,
            "confianza_geocodificacion": str(self.confianza) if self.confianza is not None else "",
            "estado_destino_entrega": self.estado,
            "motivo_destino_entrega": self.motivo,
            "localidad_entrega": self.localidad,
            "region_entrega": self.region,
            "metodo_confirmacion": self.metodo_confirmacion,
        }


def _texto_normalizado_sin_acentos(texto: str) -> str:
    import unicodedata

    normalizado = unicodedata.normalize("NFD", str(texto or "").upper())
    return "".join(c for c in normalizado if unicodedata.category(c) != "Mn")


def _contexto_geografico_desde_texto(texto: str):
    geografia = cargar_geografia("CL")
    nombre = _comuna_documental_inequivoca(texto)
    if not nombre:
        return None
    decision = geografia.normalizar(nombre, nivel=geografia.nivel_geocodificable)
    if decision.estado != EstadoNormalizacion.EXACTA or decision.unidad is None:
        return None
    return geografia.parametros_geocodificacion(decision.unidad)


def textos_documentales_destino(fila: Mapping[str, Any]) -> tuple[str, ...]:
    """Textos de destino que el propio documento aportó: DESPACHAR A,
    dirección de entrega y la identidad operacional que B1 dejó PERSISTIDA
    (nunca una llamada nueva). Esta última conserva el texto original aunque
    un revalidador haya vaciado después `direccion_entrega`."""
    textos = [str(fila.get("despachar_a_crudo") or ""), str(fila.get("direccion_entrega") or "")]
    try:
        resultados_b1 = json.loads(str(fila.get("resultado_atlas_ia_json") or "") or "[]")
    except ValueError:
        resultados_b1 = []
    for resultado in resultados_b1 if isinstance(resultados_b1, list) else []:
        contexto = resultado.get("contexto_final") if isinstance(resultado, dict) else None
        identidad = contexto.get("identidad_operacional") if isinstance(contexto, dict) else None
        if isinstance(identidad, dict):
            textos.extend(str(identidad.get(clave) or "") for clave in ("despachar_a_crudo", "direccion_entrega"))
    vistos: list[str] = []
    for texto in (t.strip() for t in textos):
        if texto and texto not in vistos:
            vistos.append(texto)
    return tuple(vistos)


def comuna_territorial_desde_evidencia(
    comuna_declarada: str, textos_evidencia: Iterable[str] = (),
) -> str:
    """Comuna utilizable como contexto territorial, o "" (abstención).

    Una comuna declarada (humano o catálogo) que ya es válida se respeta tal
    cual. Si no lo es, nunca degrada a una comuna válida que la evidencia
    documental menciona de forma inequívoca: una variante OCR que el motor
    territorial normaliza con seguridad a ESA misma comuna, o una declarada
    irreconocible, ceden ante ella. Si la variante apunta a otra comuna que
    la documental, o la documental es ambigua entre textos, se abstiene.
    Nunca inventa: sin comuna válida disponible devuelve ""."""
    declarada = str(comuna_declarada or "").strip()
    documentales = {c for c in (_comuna_documental_inequivoca(t) for t in textos_evidencia) if c}
    documental = next(iter(documentales)) if len(documentales) == 1 else ""
    if not declarada:
        return documental
    normalizada = normalizar_comuna(declarada)
    if normalizada.estado == ESTADO_COMUNA_EXACTA and normalizada.comuna:
        return declarada
    if normalizada.estado == ESTADO_COMUNA_NORMALIZADA_SEGURA and normalizada.comuna:
        if len(documentales) > 1 or (documental and documental != normalizada.comuna):
            return ""
        return normalizada.comuna
    return documental


def resolver_comuna_territorial_conocida(
    *, obra_canonica: str,
    catalogo_obras_ruta: str | Path, catalogo_clientes_ruta: str | Path,
    catalogo_destinos_ruta: str | Path,
    textos_evidencia: Iterable[str] = (),
) -> str:
    """Bloque REGISTRO_DIRECCION CONTEXTO -- causa raíz real del caso
    472640 (LAS VIOLETAS 55, DSI UNDERGROUND CHILE SPA): cuando un humano
    corrige `despachar_a_crudo` (calle+número, Bloque R6 A/B/E) escribiendo
    SÓLO la calle -- exactamente lo que se le pide, ver
    `aplicar_decision_obra` -- ninguna comuna viaja con esa corrección. Sin
    comuna, un candidato de geocodificación real pero ambiguo a nivel país
    queda con confianza insuficiente (`CONFIANZA_INSUFICIENTE`) y la ruta
    nunca se calcula, aunque Atlas pueda ya conocer la comuna por otra vía
    confiable -- nunca debe obligarse al humano a re-escribirla dentro del
    campo Dirección (eso mezclaría calle+comuna en un solo texto libre,
    justo lo que el Bloque E1 evita para no confundir "calle" con
    "sector/comuna").

    Devuelve una comuna sólo si proviene de evidencia YA confiable, en
    orden de prioridad (la primera que responda gana, nunca se combinan):

    1. Un destino ya CONFIRMADO (evidencia humana o externa previa, nunca
       un candidato nuevo) para la MISMA obra documental, vía
       `CatalogoObrasDestinos.resolver_obra_destino_confirmada_global`
       (R3.4 -- identidad global, no depende de qué cliente trae ESTE
       documento). Nunca dos destinos CONFIRMADOS en conflicto: esa
       función ya se abstiene ante ambigüedad.
    2. Una comuna real mencionada de forma INEQUÍVOCA en el propio nombre
       de la obra documental (mismo criterio ya usado como respaldo
       textual de candidatos, Bloque R2.5, caso real 464264 "SODIMAC SA
       CORONEL").

    Nunca lee `COMUNA`/`DIRECCION`/`COD DESTINATARIO` del formulario (ver
    docstring del módulo: esos campos NO son confiables como destino real
    de entrega) ni inventa nada -- devuelve "" cuando ninguna fuente
    resuelve algo inequívoco, dejando la decisión en manos del humano."""
    obra = str(obra_canonica or "").strip()
    if not obra:
        return ""
    try:
        from atlas_core.catalogo_obras_destinos import CatalogoObrasDestinos

        resolucion = CatalogoObrasDestinos(
            catalogo_obras_ruta, ruta_clientes=catalogo_clientes_ruta,
            ruta_destinos=catalogo_destinos_ruta,
        ).resolver_obra_destino_confirmada_global(nombre_obra=obra)
    except (OSError, ValueError):
        resolucion = None
    evidencia = tuple(textos_evidencia)
    if resolucion is not None and resolucion.destino.comuna.strip():
        # Una comuna de catálogo mal escrita (variante OCR/tipeo) nunca
        # reemplaza a la comuna válida que el documento sí trae.
        comuna = comuna_territorial_desde_evidencia(resolucion.destino.comuna, evidencia)
        if comuna:
            return comuna
    return comuna_territorial_desde_evidencia("", evidencia) or _comuna_documental_inequivoca(obra)


def _geocodificar_con_contexto(proveedor, direccion: str, contexto):
    metodo = getattr(proveedor, "geocodificar_estructurado", None)
    if contexto is not None and callable(metodo):
        return metodo(direccion, contexto)
    return proveedor.geocodificar(direccion)


def _misma_localidad(a: CandidatoGeocodificacion, b: CandidatoGeocodificacion) -> bool:
    """True si ambos candidatos declaran la MISMA localidad+región (Pelias
    ya los nombró igual) -- caso real Coronel/Biobío: dos candidatos del
    mismo lugar real a ~2 km entre sí (fuera del margen de distancia de
    `_candidatos_son_el_mismo_lugar`, que asume variación de número de
    casa, no de localidad completa).

    Bloque G1-C -- identidad territorial por CÓDIGO cuando ambos
    candidatos lo traen (ContextoGeocodificacion, ver G1-B): un alias o
    variante de mayúsculas/tildes que resuelve a la MISMA unidad
    administrativa oficial nunca debe leerse como "otra localidad" sólo
    porque el texto crudo del proveedor difiere -- código idéntico basta.
    Sólo cuando algún candidato no trae código resoluble (fuera de Chile,
    o la geografía no pudo resolverlo EXACTA) se cae al criterio legacy:
    igualdad textual exacta (sin acentos/mayúsculas) de localidad+región.
    Nunca compara localidades distintas por cercanía en ningún caso."""
    if a.codigo_unidad and b.codigo_unidad:
        return a.codigo_pais == b.codigo_pais and a.codigo_unidad == b.codigo_unidad
    localidad_a = _texto_normalizado_sin_acentos(a.localidad)
    localidad_b = _texto_normalizado_sin_acentos(b.localidad)
    region_a = _texto_normalizado_sin_acentos(a.region)
    region_b = _texto_normalizado_sin_acentos(b.region)
    if not localidad_a or not region_a or not localidad_b or not region_b:
        return False
    return localidad_a == localidad_b and region_a == region_b


def _candidatos_son_el_mismo_lugar(candidatos: tuple[CandidatoGeocodificacion, ...]) -> bool:
    """True si TODOS los candidatos caen dentro de `MARGEN_MISMO_LUGAR_KM`
    del primero (variación de número de casa) O TODOS declaran la misma
    localidad+región exacta (Bloque E2E R1.1 -- ver `_misma_localidad`,
    caso real Coronel/Biobío) -- en cualquier caso, el mismo lugar real,
    no ubicaciones distintas."""
    if len(candidatos) <= 1:
        return True
    base = candidatos[0]
    if all(
        distancia_km_haversine(base.coordenadas, c.coordenadas) <= MARGEN_MISMO_LUGAR_KM
        for c in candidatos[1:]
    ):
        return True
    # Más allá de MARGEN_MISMO_LUGAR_KM, compartir localidad+región sólo
    # prueba "mismo lugar" si es el MISMO rasgo nombrado con coordenadas
    # imprecisas (caso Coronel: dos "Coronel, BI"). Lugares DISTINTOS de una
    # misma comuna (Núcleo/Mall/Rotonda/Pasaje Los Trapenses, todos en Lo
    # Barnechea, dispersos hasta ~3 km) no colapsan: elegir uno sería
    # adivinar -- se abstiene y la ruta queda pendiente.
    etiqueta_base = _etiqueta_rasgo(base)
    return all(_misma_localidad(base, c) and _etiqueta_rasgo(c) == etiqueta_base for c in candidatos[1:])


def _etiqueta_rasgo(candidato: CandidatoGeocodificacion) -> str:
    """Nombre del rasgo geocodificado, normalizado (sin acentos/puntuación) y
    sin numeración: dos números de la MISMA vía ("Avenida Providencia" /
    "1964 Avenida Providencia") son el mismo rasgo; dos POI con nombres
    distintos ("Rotonda"/"Núcleo Los Trapenses") no."""
    tokens = re.findall(r"[A-Z0-9]+", _texto_normalizado_sin_acentos(str(candidato.etiqueta or "")).upper())
    return " ".join(t for t in tokens if not any(c.isdigit() for c in t))


def _candidatos_con_soporte_textual(
    candidatos: tuple[CandidatoGeocodificacion, ...], texto_original: str,
) -> tuple[CandidatoGeocodificacion, ...]:
    """Bloque E2E R1.1 -- descarta candidatos cuya localidad/región
    declarada NO aparece mencionada en ningún lugar del propio DESPACHAR A
    (p. ej. "Ránquil" cuando el documento dice "...CORONEL" -- Pelias
    ofrece un vecino administrativo sin ningún respaldo textual). Nunca
    reduce a una lista vacía: si NINGÚN candidato tiene respaldo textual
    (p. ej. Pelias no devolvió localidad/región en ninguno), se conservan
    todos -- este filtro solo AYUDA a desambiguar, nunca fabrica evidencia
    donde no la hay. Funciona para cualquier localidad/región (RM,
    Coronel, Temuco, Mejillones, ...), no compara contra una lista fija de
    nombres chilenos."""
    texto_normalizado = _texto_normalizado_sin_acentos(texto_original)

    def _tiene_soporte(candidato: CandidatoGeocodificacion) -> bool:
        for campo in (candidato.localidad, candidato.region):
            for palabra in _texto_normalizado_sin_acentos(campo).split():
                if len(palabra) >= 4 and palabra in texto_normalizado:
                    return True
        return False

    con_soporte = tuple(c for c in candidatos if _tiene_soporte(c))
    return con_soporte if con_soporte else candidatos


def descartar_candidatos_lejos_de_gps(
    candidatos: tuple[CandidatoGeocodificacion, ...],
    punto_gps: Coordenadas | None,
    radio_maximo_km: float,
) -> tuple[CandidatoGeocodificacion, ...]:
    """Bloque TELEMETRÍA T1 -- usa el punto final real de un recorrido GPS
    (breadcrumb de Onelogis u otro proveedor de telemetría) como evidencia
    ADICIONAL para descartar candidatos de geocodificación territorialmente
    incompatibles (caso real 463630: "Coronel, Región del Maule" a ~470 km
    del punto final GPS real se descarta; "Coronel, Región del Biobío" a
    ~7 km se conserva).

    Nunca fabrica una dirección exacta a partir del GPS -- solo DESCARTA;
    la decisión de aceptar el candidato restante sigue en manos de quien
    llama (p. ej. `resolver_destino_entrega`, exigiendo que quede
    exactamente uno). Si el descarte deja la lista vacía o no hay punto
    GPS, se conserva la lista original completa -- nunca inventa
    evidencia donde no la hay."""
    if punto_gps is None or not candidatos:
        return candidatos
    compatibles = tuple(
        c for c in candidatos
        if distancia_km_haversine(punto_gps, c.coordenadas) <= radio_maximo_km
    )
    return compatibles if compatibles else candidatos


def _descartar_lejos_de_todo_el_recorrido(
    candidatos: tuple[CandidatoGeocodificacion, ...],
    puntos_gps: tuple[Coordenadas, ...],
    radio_maximo_km: float,
) -> tuple[CandidatoGeocodificacion, ...]:
    """Variante de `descartar_candidatos_lejos_de_gps` para un RECORRIDO
    completo (varios puntos, no un único `punto_gps_destino` elegido por
    una ventana estrecha) -- conserva un candidato si está dentro del
    radio de AL MENOS UNO de los puntos (evidencia de que el vehículo
    pasó cerca en algún momento de la ventana documental), lo descarta
    sólo si está lejos de TODOS. Mismo radio ya calibrado y en uso en
    producción (`radio_gps_km`/`radio_gps_destino_km`, 50.0 km por
    defecto) -- nunca un umbral nuevo. Misma garantía que la función que
    generaliza: si el descarte deja la lista vacía o no hay puntos, se
    conserva la lista original completa."""
    if not puntos_gps or not candidatos:
        return candidatos
    compatibles = tuple(
        c for c in candidatos
        if any(distancia_km_haversine(p, c.coordenadas) <= radio_maximo_km for p in puntos_gps)
    )
    return compatibles if compatibles else candidatos


def _destino_confirmado_coincide_texto(destino: Destino, despachar_a_crudo: str) -> bool:
    """True si la CALLE del destino CONFIRMADO aparece literalmente
    (normalizada, sin acentos/mayúsculas, nunca fuzzy) dentro del texto
    documental crudo -- misma exigencia conservadora que el resto del
    catálogo (`clave_fisica_destino` nunca es fuzzy). `direccion` en
    `destinos_maestros.json` es "CALLE NÚMERO, COMUNA[, REGIÓN], PAÍS" (el
    propio catálogo la persiste así, ver `migracion_excel_estudio_distancias`)
    -- comparar la cadena COMPLETA fallaría siempre porque el documento
    nunca repite la coletilla ", CHILE"; se usa sólo el primer segmento
    (la calle+número, antes de la primera coma), que es la parte que
    realmente identifica el punto físico. Una dirección vacía nunca
    "coincide" con nada."""
    calle = calle_de_direccion_catalogo(destino.direccion)
    calle_normalizada = _texto_normalizado_sin_acentos(calle)
    if not calle_normalizada:
        return False
    return calle_normalizada in _texto_normalizado_sin_acentos(despachar_a_crudo)


def _candidato_respaldado_por_destino_confirmado(
    destino: Destino, candidatos: tuple[CandidatoGeocodificacion, ...],
) -> CandidatoGeocodificacion | None:
    """Entre los candidatos de geocodificación, el que cae dentro de
    `MARGEN_MISMO_LUGAR_KM` (ya calibrado, no nuevo) de las coordenadas
    del destino confirmado -- sólo si es EXACTAMENTE uno (dos candidatos
    igual de cerca del mismo destino confirmado no aportan evidencia de
    cuál es el correcto; se abstiene)."""
    if destino.latitud is None or destino.longitud is None:
        return None
    coordenada_destino = Coordenadas(destino.longitud, destino.latitud)
    coincidencias = [
        c for c in candidatos
        if distancia_km_haversine(coordenada_destino, c.coordenadas) <= MARGEN_MISMO_LUGAR_KM
    ]
    return coincidencias[0] if len(coincidencias) == 1 else None


VIA_CATALOGO_CONFIRMADO = "CATALOGO_CONFIRMADO"
VIA_GPS_DESCARTA_RIVALES = "GPS_DESCARTA_RIVALES"
# Bloque GEOGRAFÍA 2C -- la base geográfica local de Atlas corroboró la
# calle (+ número, si el documento lo trae) del candidato en su comuna.
VIA_BASE_LOCAL = "BASE_GEOGRAFICA_LOCAL"


@dataclass(frozen=True)
class ResultadoDesambiguacionInequivoca:
    """Resultado de intentar resolver, SIN adivinar, una ambigüedad de
    destino ya declarada (`MULTIPLES_UBICACIONES_DISPERSAS`).
    `resuelto=False` es siempre una abstención legítima -- nunca un
    error ni un fallo del mecanismo; simplemente no hay evidencia
    suficientemente fuerte para actuar sin consultar a un humano.

    `identidad_confirmada` (Bloque CONFIRMACIÓN D2, caso real 472037 --
    VICUÑA MACKENNA 655 CONFIRMADA por Javier en Revisión de Atlas, ruta
    seguía sin resolverse): True cuando existe una entrada CONFIRMADA de
    `destinos_maestros.json` cuya `direccion` coincide textualmente
    (`_destino_confirmado_coincide_texto`) con `despachar_a_crudo`,
    **independiente** de si esa entrada tiene coordenadas propias que
    permitan resolver el candidato (Vía A puede fallar por falta de
    coordenadas -- ver docstring del módulo de aplicación de decisiones,
    R16 -- y aun así la IDENTIDAD del destino ya está resuelta). Distingue
    "todavía no sabemos cuál lugar es" (ambigüedad de identidad genuina)
    de "ya sabemos cuál lugar es, sólo falta el punto geográfico exacto"
    (un problema técnico posterior, nunca la misma pregunta otra vez)."""

    resuelto: bool = False
    candidato: CandidatoGeocodificacion | None = None
    motivo: str = ""
    vias: tuple[str, ...] = ()
    identidad_confirmada: bool = False
    # Bloque COMUNA DOCUMENTAL EN LA RESOLUCIÓN -- la calle documental que
    # el respaldo ubicó DENTRO de la comuna documental pero sin número
    # (nunca una resolución: sólo explica por qué se abstiene).
    calle_sin_numero_en_comuna: CandidatoGeocodificacion | None = None


def resolver_destino_ambiguo_con_evidencia_inequivoca(
    despachar_a_crudo: str,
    candidatos_ambiguos: tuple[CandidatoGeocodificacion, ...],
    *,
    breadcrumbs: tuple[Coordenadas, ...] = (),
    destinos_confirmados: Iterable[Destino] = (),
    radio_gps_km: float = 50.0,
) -> ResultadoDesambiguacionInequivoca:
    """Bloque DESTINOS D1 -- intenta resolver, de forma general y sin
    hardcodear ningún caso concreto, una ambigüedad de destino ya
    declarada (`candidatos_ambiguos`: los candidatos de geocodificación
    que `resolver_destino_entrega` no pudo colapsar a uno solo -- YA
    filtrados por soporte textual, ver `_candidatos_con_soporte_textual`).

    Principio (Javier, verbatim): "Atlas puede sugerir. Atlas no debe
    adivinar." -- esta función SÓLO resuelve cuando la evidencia es
    inequívoca; en cualquier otro caso se abstiene explícitamente
    (`resuelto=False`), dejando `MULTIPLES_UBICACIONES_DISPERSAS`
    intacto para que un humano decida. Nunca implementa "elegir el
    candidato más cercano" como regla general -- eso sigue prohibido por
    la regla de negocio del módulo.

    Dos vías independientes, cada una reutilizando exclusivamente
    mecanismos e infraestructura YA EXISTENTES y calibrados -- ningún
    umbral nuevo se define en esta función:

    **Vía A -- catálogo confirmado.** Si existe una entrada de
    `destinos_maestros.json` con `estado_calidad=CONFIRMADO` (nunca
    `PENDIENTE` -- una relación pendiente jamás autoriza una resolución
    automática) cuya `direccion` aparece literalmente dentro del texto
    documental (`_destino_confirmado_coincide_texto`, comparación exacta,
    nunca fuzzy) Y cuyas coordenadas caen dentro de
    `MARGEN_MISMO_LUGAR_KM` (ya calibrado en este mismo módulo) de
    EXACTAMENTE un candidato de geocodificación -- ese candidato queda
    resuelto. Si dos entradas confirmadas distintas respaldan candidatos
    DISTINTOS, es un conflicto real -- se abstiene, nunca elige una al
    azar.

    **Vía B -- GPS descarta a todos los rivales.** Si se entrega el
    recorrido GPS completo de la ventana documental (`breadcrumbs`,
    TODOS los puntos disponibles -- nunca sólo el último punto de un
    recorrido "sustancial" con ventana estrecha, ver limitación conocida
    de T2/`seleccionar_recorrido_operacional` -- y nunca de otro
    día/patente) y, al descartar por el radio YA EXISTENTE (`radio_gps_km`,
    mismo valor que ya usan `resolver_destino_entrega`/
    `calcular_ruta_con_planta_conocida`) contra CADA candidato, sobrevive
    EXACTAMENTE uno -- ese candidato queda resuelto. Esto nunca es "el
    más cercano": un candidato sobrevive por estar DENTRO del radio ya
    calibrado, no por ser relativamente el mejor entre varios lejanos: si
    dos o más candidatos sobreviven el descarte (todos dentro del radio,
    aunque uno esté más cerca que otro), o si ninguno sobrevive (todos
    fuera -- la función de descarte conserva la lista original completa,
    ver `_descartar_lejos_de_todo_el_recorrido`), la función se abstiene.

    Si ambas vías producen una respuesta y DISCREPAN entre sí, se
    abstiene explícitamente (`CATALOGO_Y_GPS_DISCREPAN`) -- nunca se
    prioriza una fuente sobre otra en silencio."""
    texto = str(despachar_a_crudo or "").strip()
    # Bloque CONFIRMACIÓN D2 -- se calcula SIEMPRE, independiente de si
    # Vía A logra resolver un candidato: un destino CONFIRMADO cuya
    # dirección coincide textualmente con `despachar_a_crudo` significa
    # que un humano ya validó esa IDENTIDAD, aunque esa entrada del
    # catálogo no tenga coordenadas propias (p. ej. quedó confirmada sin
    # que la ruta llegara a calcularse -- ver `aplicar_decision_obra`,
    # Bloque R16) y por lo tanto Vía A no pueda respaldar ningún
    # candidato. Nunca decide el candidato -- sólo distingue "identidad
    # ya resuelta" de "identidad todavía ambigua" para el motivo que
    # `resolver_destino_entrega` deja si de todos modos no logra pinchar
    # un único punto.
    identidad_confirmada = texto and any(
        destino.estado_calidad == "CONFIRMADO" and destino.estado_vigencia == "ACTIVO"
        and _destino_confirmado_coincide_texto(destino, texto)
        for destino in destinos_confirmados
    )

    if len(candidatos_ambiguos) < 2:
        return ResultadoDesambiguacionInequivoca(
            motivo="NO_ES_UNA_AMBIGUEDAD_REAL", identidad_confirmada=identidad_confirmada,
        )

    candidato_via_a: CandidatoGeocodificacion | None = None
    conflicto_via_a = False
    if texto:
        for destino in destinos_confirmados:
            if destino.estado_calidad != "CONFIRMADO" or destino.estado_vigencia != "ACTIVO":
                continue
            if not _destino_confirmado_coincide_texto(destino, texto):
                continue
            respaldado = _candidato_respaldado_por_destino_confirmado(destino, candidatos_ambiguos)
            if respaldado is None:
                continue
            if candidato_via_a is not None and respaldado is not candidato_via_a:
                conflicto_via_a = True
            candidato_via_a = respaldado
    if conflicto_via_a:
        return ResultadoDesambiguacionInequivoca(
            motivo="CONFLICTO_ENTRE_DESTINOS_CONFIRMADOS", vias=(VIA_CATALOGO_CONFIRMADO,),
            identidad_confirmada=identidad_confirmada,
        )

    candidato_via_b: CandidatoGeocodificacion | None = None
    if breadcrumbs:
        sobrevivientes = _descartar_lejos_de_todo_el_recorrido(
            candidatos_ambiguos, breadcrumbs, radio_gps_km
        )
        if len(sobrevivientes) == 1 and len(sobrevivientes) < len(candidatos_ambiguos):
            candidato_via_b = sobrevivientes[0]

    if candidato_via_a is not None and candidato_via_b is not None:
        if candidato_via_a is not candidato_via_b:
            return ResultadoDesambiguacionInequivoca(
                motivo="CATALOGO_Y_GPS_DISCREPAN",
                vias=(VIA_CATALOGO_CONFIRMADO, VIA_GPS_DESCARTA_RIVALES),
                identidad_confirmada=identidad_confirmada,
            )
        return ResultadoDesambiguacionInequivoca(
            resuelto=True, candidato=candidato_via_a,
            motivo="CATALOGO_CONFIRMADO_Y_GPS_COINCIDEN",
            vias=(VIA_CATALOGO_CONFIRMADO, VIA_GPS_DESCARTA_RIVALES),
            identidad_confirmada=identidad_confirmada,
        )
    if candidato_via_a is not None:
        return ResultadoDesambiguacionInequivoca(
            resuelto=True, candidato=candidato_via_a,
            motivo="CATALOGO_CONFIRMADO_COINCIDE_GEOCODIFICACION",
            vias=(VIA_CATALOGO_CONFIRMADO,),
            identidad_confirmada=identidad_confirmada,
        )
    if candidato_via_b is not None:
        return ResultadoDesambiguacionInequivoca(
            resuelto=True, candidato=candidato_via_b,
            motivo="GPS_DESCARTA_TODO_RIVAL_FUERA_DE_RADIO",
            vias=(VIA_GPS_DESCARTA_RIVALES,),
            identidad_confirmada=identidad_confirmada,
        )
    return ResultadoDesambiguacionInequivoca(
        motivo="SIN_EVIDENCIA_INEQUIVOCA", identidad_confirmada=identidad_confirmada,
    )


VIA_FALLBACK_ESTRUCTURADO = "FALLBACK_GEOCODER_ESTRUCTURADO"

# Bloque CATCH-UP LOGÍSTICO -- caso real 460807/472008 ("INTERIOR NUEVA
# O1148 SAN BERNARDO"): un patrón OCR real y recurrente pierde/confunde
# el símbolo de numeral ("Nº"/"N°") con una única letra pegada al número
# ("O1148" en vez de "Nº 1148") -- `_PATRON_NUMERO_CALLE` (con `\b` a
# ambos lados) nunca lo detecta como número porque no hay borde de
# palabra entre la letra y los dígitos. Nunca vuelve a leer el
# documento/OCR -- sólo interpreta mejor el texto YA extraído.
_PATRON_NUMERO_CON_PREFIJO_OCR = re.compile(r"\b[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]\d{1,6}\b")

# Caso real 492036 ("APOQUINDO OE.605 PISO 6 6410 LAS CONDES"): el número
# de una oficina, piso, departamento o local NO es el número de la calle.
# Leer "605" como número de casa rechazaba la geocodificación correcta
# (APOQUINDO 6410) por GEOCODIFICACION_NUMERO_INCOMPATIBLE y la ruta
# quedaba sin kilómetros. Sólo se reconoce un complemento con su palabra
# explícita delante del número; "OE." únicamente con punto (lectura OCR de
# "OF." en ese caso), nunca "OE" suelto. Un piso tiene a lo más 2 dígitos y
# una oficina/depto/local a lo más 4: "PISO 6410" (decisión de 492036, el
# "PISO 6 6410" del documento sin espacio) no es un piso, así que 6410
# sigue siendo el número de la calle. Un texto cuyo único número es un
# complemento queda SIN número de calle (ausencia, no contradicción).
_PATRON_COMPLEMENTO_DIRECCION = re.compile(
    r"\bPISO\b\.?\s*(?:N[°º]?\.?\s*)?\d{1,2}\b"
    r"|\b(?:OF|OFIC|OFICINA|DEPTO|DPTO|DEPARTAMENTO|LOCAL)\b\.?\s*(?:N[°º]?\.?\s*)?\d{1,4}\b"
    r"|\bOE\.\s*\d{1,4}\b",
    re.IGNORECASE,
)


def sin_complementos_direccion(texto: str) -> str:
    """`texto` sin los complementos numerados (oficina, piso, depto,
    local): lo que queda es la calle con su numeración propia."""
    return re.sub(r"\s+", " ", _PATRON_COMPLEMENTO_DIRECCION.sub(" ", str(texto or ""))).strip()


def _numeros_de_calle(texto: str) -> set[str]:
    """Números de calle presentes en `texto` -- tokens numéricos
    completos, MÁS tokens con un único carácter pegado adelante
    (`_PATRON_NUMERO_CON_PREFIJO_OCR`) interpretados por su parte
    numérica (nunca por el prefijo, que un geocodificador estructurado
    tampoco trae en su propio `house_number`). Los números de oficina,
    piso, depto o local no son números de calle."""
    texto = sin_complementos_direccion(texto)
    numeros = set(_PATRON_NUMERO_CALLE.findall(texto))
    numeros.update(token[1:] for token in _PATRON_NUMERO_CON_PREFIJO_OCR.findall(texto))
    return numeros


def _candidato_unico_con_numero_de_calle(
    despachar_a_crudo: str, candidatos: tuple[CandidatoGeocodificacion, ...],
) -> CandidatoGeocodificacion | None:
    """Bloque B1 OBSERVADOR + FALLBACK GEOGRÁFICO -- entre los candidatos
    de un geocodificador de RESPALDO, el ÚNICO cuya etiqueta reproduce
    literalmente el mismo número de calle presente en el texto documental
    -- nunca "el primero" ni "el más cercano". Un número de casa exacto es
    evidencia mucho más específica que un mero nombre de calle/comuna
    (que puede repetirse en decenas de lugares reales de Chile); dos
    candidatos con el mismo número (calles homónimas distintas, cada una
    con esa numeración) siguen sin ser evidencia inequívoca -- se
    abstiene.

    Bloque DESTINOS E1 -- caso real 472339 (HELSINSKI 5810 LA REINA): el
    respaldo a veces ubica la CALLE pero no interpola el número exacto
    (hueco real y frecuente de cobertura de un geocodificador sobre
    calles chilenas menos densamente mapeadas) -- su etiqueta entonces
    NUNCA trae ningún número con el que calzar, aunque el respaldo haya
    devuelto un ÚNICO resultado total (nunca varios candidatos en
    competencia). Un único resultado total, sin ningún rival, sigue
    siendo evidencia real -- MUCHO más específica que un centroide de
    comuna genérico del proveedor principal -- se usa como segundo
    nivel, siempre detrás del calce exacto de número, y sigue exigiendo
    exactamente la misma corroboración territorial que ya exige el
    llamador para CUALQUIER candidato de este respaldo (nunca "único
    total" por sí solo, nunca un candidato sin ninguna localidad que
    corroborar).

    Crítico: este segundo nivel exige ADEMÁS que la etiqueta no sea
    ELLA MISMA sólo el nombre de la comuna (`_etiqueta_es_solo_
    localidad`) -- un candidato "Las Condes, RM, Chile" no aporta nada
    que el propio documento no dijera ya (la comuna, sin ninguna calle
    identificada) y nunca debe tratarse como si hubiera encontrado la
    calle real; sólo "Helsinski" (un nombre propio distinto de la
    comuna) cuenta como evidencia de calle."""
    numeros_documento = _numeros_de_calle(despachar_a_crudo)
    if not numeros_documento:
        return None
    coincidencias = [
        c for c in candidatos
        if _numeros_de_calle(c.etiqueta) & numeros_documento
    ]
    if len(coincidencias) == 1:
        return coincidencias[0]
    if coincidencias:
        return None  # más de un candidato con el mismo número -- ambigüedad real
    if (
        len(candidatos) == 1 and not _numeros_de_calle(candidatos[0].etiqueta)
        and candidatos[0].localidad and not _etiqueta_es_solo_localidad(candidatos[0])
    ):
        return candidatos[0]
    return None


def _etiqueta_es_solo_localidad(candidato: CandidatoGeocodificacion) -> bool:
    """True si el primer segmento de la etiqueta (antes de la primera
    coma -- la parte más específica de un label tipo Pelias/Nominatim,
    "Algo específico, Localidad, Región, País") es exactamente la
    localidad declarada -- el geocodificador no encontró nada más
    específico que el propio nombre de la comuna (un centroide genérico,
    mismo patrón que `_candidatos_son_el_mismo_lugar`/caso real
    Coronel/Biobío). Nunca es evidencia nueva por sí sola: no aporta
    nada que el texto documental no dijera ya."""
    if not candidato.localidad:
        return False
    primer_segmento = candidato.etiqueta.split(",", 1)[0]
    return _texto_normalizado_sin_acentos(primer_segmento) == _texto_normalizado_sin_acentos(candidato.localidad)


def _comuna_confirma_candidato(comuna_confirmada: str, comuna_candidato: str) -> bool:
    """True si ambas comunas identifican la MISMA comuna real del
    catálogo territorial cerrado (comparación exacta tras normalizar --
    nunca fuzzy), o si son compatibles bajo el criterio YA calibrado de
    `_comunas_territorialmente_compatibles` (caso "Santiago" como
    ciudad/área metropolitana vs comuna específica, Bloque TERRITORIAL
    T1) -- esa función por sí sola NO cubre "son la misma comuna", sólo
    el caso especial de Santiago; aquí se agrega primero el caso general
    (obvio pero no cubierto ahí) antes de delegar al caso especial."""
    documental = normalizar_comuna(comuna_confirmada)
    candidato = normalizar_comuna(comuna_candidato)
    if (
        documental.estado == ESTADO_COMUNA_EXACTA and candidato.estado == ESTADO_COMUNA_EXACTA
        and documental.comuna == candidato.comuna
    ):
        return True
    return _comunas_territorialmente_compatibles(comuna_confirmada, comuna_candidato)


def _comuna_candidato_en_texto(texto_documental: str, comuna_candidato: str) -> bool:
    """Bloque CIERRE LOGÍSTICA RESIDUAL -- True si `comuna_candidato`
    coincide (mismo criterio de `_comuna_confirma_candidato`: exacta o
    territorialmente compatible) con ALGUNA de las comunas reales que
    `texto_documental` menciona explícitamente (`_comunas_explicitas`,
    catálogo territorial cerrado, nunca fuzzy). El texto documental ya
    forma parte de la identidad CONFIRMADA (es el mismo texto que
    `_destino_confirmado_coincide_texto` ya usa) -- una comuna que el
    propio documento nombra es evidencia real, nunca inventada."""
    for comuna_mencionada in _comunas_explicitas(texto_documental):
        if _comuna_confirma_candidato(comuna_mencionada, comuna_candidato):
            return True
    return False


_PATRON_PALABRA = re.compile(r"[A-ZÁÉÍÓÚÜÑ]+")


def _texto_menciona_comuna_como_palabra_completa(texto: str, comuna: str) -> bool:
    """True si `comuna` aparece en `texto` como PALABRA COMPLETA (nunca
    substring dentro de otra palabra, nunca fuzzy) -- comparación por
    tokens, no por `in` sobre el string crudo. Sirve para leer evidencia
    YA PERSISTIDA (nunca nueva investigación) en busca de una mención
    territorial reconocible, sin el riesgo de coincidencias espurias de
    un `in` ingenuo (p. ej. "Colina" dentro de otra palabra)."""
    palabras = set(_PATRON_PALABRA.findall(_texto_normalizado_sin_acentos(texto).upper()))
    comuna_normalizada = _texto_normalizado_sin_acentos(comuna).upper()
    tokens_comuna = comuna_normalizada.split()
    if len(tokens_comuna) == 1:
        return comuna_normalizada in palabras
    # Comunas de más de una palabra (p. ej. "SAN BERNARDO"): exige la
    # frase completa como subsecuencia contigua de tokens, no sólo que
    # cada palabra suelta aparezca en cualquier parte del texto.
    return comuna_normalizada in " ".join(_PATRON_PALABRA.findall(_texto_normalizado_sin_acentos(texto).upper()))


def _candidato_geocodificacion_desde_base_local(
    base_geografica_local: "BaseGeograficaLocal | None", despachar_a_crudo: str,
    *, comuna_territorial_conocida: str = "",
) -> CandidatoGeocodificacion | None:
    """GEOGRAFÍA 2C.5 -- si la base territorial local (INE v3) resuelve el
    texto documental a UNA única dirección real con coordenada -- estado
    de alto nivel ``DIRECCION_EXACTA``: calle + número confirmados bajo la
    regla segura de ceros, un solo candidato, coordenada real de la
    fuente -- se sintetiza un ``CandidatoGeocodificacion`` con esa
    coordenada real y la comuna/región canónicas.

    Devuelve ``None`` -- nunca inventa ni fuerza un resultado -- cuando:
      * no hay base, o no está provisionada / es incompatible / está
        vacía (``cargar_base_geografica_local_ine`` ya devolvió ``None``);
      * la base devuelve ``MULTIPLE`` (ambigüedad real: se conserva, no se
        elige un candidato arbitrario);
      * ``CALLE_CONOCIDA_NUMERO_NO_EN_BASE`` / ``CALLE_NO_ENCONTRADA``
        (ausencia en ESTA fuente != dirección inexistente: nunca aporta
        coordenada, nunca asume una calle homónima -- p. ej. NUNCA
        "INTERIOR NUEVA 01148" == "SANTA MARGARITA 01148").

    El candidato sintetizado pasa después por EXACTAMENTE los mismos
    gates territoriales / de confianza que cualquier candidato del
    geocodificador -- nunca un camino paralelo con reglas propias."""
    if base_geografica_local is None:
        return None
    # La comuna que Atlas ya conoce por evidencia confiable (destino
    # CONFIRMADO de la misma obra, o mención inequívoca en el nombre de
    # obra -- ver `resolver_comuna_territorial_conocida`) se pasa como
    # pista cuando el propio texto documental no la trae: sin ella un
    # "CARMEN MENA 529" a secas no resuelve en la base. Nunca RECHAZA
    # nada -- sólo permite ubicar la calle en la comuna correcta.
    evidencia = evidencia_local_para_direccion(
        base_geografica_local, despachar_a_crudo,
        comuna=str(comuna_territorial_conocida or ""),
    )
    if evidencia.resultado != "DIRECCION_EXACTA" and str(comuna_territorial_conocida or "").strip():
        # Casos reales "HOLANDA 2040 PROVIDENCIA PROVIDENCIA" y "AV. VICUNA
        # MACKENNA 3451 SAN JOAQUIN SANTIAGO": la cola territorial repetida
        # o la etiqueta de ciudad final impiden separar la calle. Con la
        # comuna ya conocida se consulta sólo calle + numeración (mismo
        # núcleo que usa el catálogo, sin complementos de oficina/piso).
        nucleo = nucleo_direccion_equivalente(sin_complementos_direccion(despachar_a_crudo))
        if nucleo and nucleo != despachar_a_crudo:
            evidencia = evidencia_local_para_direccion(
                base_geografica_local, nucleo, comuna=str(comuna_territorial_conocida),
            )
    if evidencia.resultado != "DIRECCION_EXACTA" or len(evidencia.candidatos) != 1:
        return None
    fila = evidencia.candidatos[0]
    if fila.coordenadas is None or not fila.numero_coincide:
        return None
    try:
        coordenadas = Coordenadas(longitud=float(fila.coordenadas[0]), latitud=float(fila.coordenadas[1]))
    except (TypeError, ValueError):
        return None
    geografia = cargar_geografia("CL")
    unidad = geografia.buscar_por_codigo(str(fila.codigo_comuna))
    contexto = geografia.parametros_geocodificacion(unidad) if unidad is not None else None
    numero = (" " + fila.numero).rstrip()
    return CandidatoGeocodificacion(
        coordenadas=coordenadas,
        etiqueta=f"{fila.calle_canonica}{numero}, {fila.comuna_canonica} [INE]".strip(),
        # Coincidencia EXACTA de calle + número en el maestro territorial:
        # la evidencia más fuerte que produce la base local.
        confianza=1.0,
        localidad=fila.comuna_canonica,
        region=contexto.nombre_contexto if contexto is not None else "",
        codigo_pais=contexto.codigo_pais if contexto is not None else "CL",
        codigo_unidad=str(fila.codigo_comuna),
        codigo_contexto=contexto.codigo_contexto if contexto is not None else "",
    )


def resolver_destino_con_fallback_estructurado(
    despachar_a_crudo: str,
    *,
    proveedor_fallback: ProveedorRutas,
    destinos_confirmados: Iterable[Destino] = (),
    contexto_evidencia_b1: str = "",
    base_geografica_local: "BaseGeograficaLocal | None" = None,
    comuna_territorial_conocida: str = "",
) -> ResultadoDesambiguacionInequivoca:
    """Bloque B1 OBSERVADOR + FALLBACK GEOGRÁFICO -- "Vía C": cuando el
    proveedor PRINCIPAL deja una ambigüedad sin resolver y ni Vía A
    (catálogo confirmado) ni Vía B (GPS) tienen evidencia para
    desambiguar, se consulta UN proveedor de geocodificación de RESPALDO
    (sólo uno -- nunca "15 fuentes web", estructurado, restringido a
    Chile, nunca scraping frágil -- ver `NominatimGeocoder`) ANTES de
    escalar a investigación B1 compleja (Javier, Bloque D: "Sólo después:
    B1 investigación compleja").

    Se acepta el candidato del respaldo SÓLO cuando:
    1. es el ÚNICO candidato cuyo número de calle coincide literalmente
       con el texto documental (`_candidato_unico_con_numero_de_calle`
       -- nunca "el primero"/"el más cercano");
    2. Y corrobora contra evidencia YA CONFIRMADA/PERSISTIDA (nunca
       nueva), por cualquiera de estas dos vías equivalentes:
       a) un destino ya CONFIRMADO para esta misma dirección trae comuna
          propia territorialmente compatible con la comuna del
          candidato (mismo criterio ya calibrado, Bloque TERRITORIAL T1);
       b) o la evidencia de B1 YA PERSISTIDA (`contexto_evidencia_b1`,
          nunca una llamada nueva) menciona "Santiago" como ciudad/área
          metropolitana, y esa mención es territorialmente compatible
          con la comuna del candidato (mismo criterio T1 -- "Santiago"
          y una comuna específica de la misma región no son una
          contradicción, ver Bloque VALIDACIÓN TERRITORIAL T2).

    Sin ninguna de las dos corroboraciones, un número de calle
    coincidente por sí solo NO es "evidencia inequívoca" -- podría ser
    una calle homónima en una comuna real distinta (caso conocido:
    nombres de calle que se repiten en Chile) -- se abstiene en vez de
    adivinar, dejando el candidato visible sólo en el motivo técnico para
    que un humano o B1 lo revise si hace falta (Bloque F: "B1 puede
    validar semánticamente el candidato cuando haga falta")."""
    texto = str(despachar_a_crudo or "").strip()
    if not texto:
        return ResultadoDesambiguacionInequivoca(motivo="SIN_TEXTO_DOCUMENTAL")
    identidad_confirmada = any(
        d.estado_calidad == "CONFIRMADO" and d.estado_vigencia == "ACTIVO"
        and _destino_confirmado_coincide_texto(d, texto)
        for d in destinos_confirmados
    )
    if not _numeros_de_calle(texto):
        # Nunca gasta una consulta de red (Bloque J: "no gastar si no
        # hace falta") cuando el propio texto documental no tiene ningún
        # número de calle con el que un candidato del respaldo pudiera
        # siquiera coincidir -- `_candidato_unico_con_numero_de_calle`
        # abstendría igual, pero después de pagar la llamada.
        return ResultadoDesambiguacionInequivoca(
            motivo="SIN_NUMERO_DE_CALLE_EN_TEXTO_DOCUMENTAL",
            identidad_confirmada=identidad_confirmada,
        )
    def _resuelto_por_base_local_ine() -> "ResultadoDesambiguacionInequivoca | None":
        # GEOGRAFÍA 2C.5 -- cuando el geocodificador de respaldo tampoco
        # deja un candidato usable, la base territorial local (INE v3, si
        # está provisionada) puede aportar la coordenada REAL de una
        # dirección que resuelve como DIRECCION_EXACTA. Es evidencia, no
        # autoridad: sólo actúa donde el flujo YA se abstenía, y el
        # candidato pasa por los mismos gates de abajo.
        ine = _candidato_geocodificacion_desde_base_local(
            base_geografica_local, texto,
            comuna_territorial_conocida=comuna_territorial_conocida,
        )
        if ine is None:
            return None
        return ResultadoDesambiguacionInequivoca(
            resuelto=True, candidato=ine,
            motivo="DIRECCION_EXACTA_BASE_LOCAL_INE",
            vias=(VIA_BASE_LOCAL,), identidad_confirmada=identidad_confirmada,
        )

    # Bloque COMUNA DOCUMENTAL EN LA RESOLUCIÓN -- caso real 475208: el
    # respaldo se consultaba sólo con "TENIENTE BERGMAN 4933, Chile" aunque
    # la comuna (QUINTA NORMAL) ya era conocida. Misma regla que la consulta
    # principal: se completa con la comuna confiable sólo si el texto no
    # trae la suya; el texto documental de la decisión no cambia.
    texto_consulta = texto
    if comuna_territorial_conocida and not _comuna_documental_inequivoca(texto):
        if _texto_normalizado_sin_acentos(comuna_territorial_conocida) not in _texto_normalizado_sin_acentos(texto):
            texto_consulta = f"{texto} {comuna_territorial_conocida}".strip()
    try:
        resultado_fallback = _geocodificar_con_contexto(
            proveedor_fallback, f"{texto_consulta}, Chile", _contexto_geografico_desde_texto(texto_consulta)
        )
    except (OSError, ValueError):
        return _resuelto_por_base_local_ine() or ResultadoDesambiguacionInequivoca(
            motivo="FALLBACK_ESTRUCTURADO_NO_DISPONIBLE", vias=(VIA_FALLBACK_ESTRUCTURADO,),
            identidad_confirmada=identidad_confirmada,
        )
    candidato = _candidato_unico_con_numero_de_calle(texto, resultado_fallback.candidatos or ())
    if candidato is None:
        # Nunca resuelve con esto: sólo deja visible la calle documental
        # ubicada en la comuna documental (sin número confirmado) para que
        # quien llama se abstenga con el motivo verdadero.
        return _resuelto_por_base_local_ine() or ResultadoDesambiguacionInequivoca(
            motivo="FALLBACK_SIN_CANDIDATO_UNICO", vias=(VIA_FALLBACK_ESTRUCTURADO,),
            identidad_confirmada=identidad_confirmada,
            calle_sin_numero_en_comuna=_candidato_calle_en_comuna_documental(
                texto, resultado_fallback.candidatos or (),
                _comuna_referencia_documental(texto, comuna_territorial_conocida),
            ),
        )
    destino_corroborante = next(
        (
            d for d in destinos_confirmados
            if d.estado_calidad == "CONFIRMADO" and d.estado_vigencia == "ACTIVO"
            and _destino_confirmado_coincide_texto(d, texto) and d.comuna and candidato.localidad
            and _comuna_confirma_candidato(d.comuna, candidato.localidad)
        ),
        None,
    )
    corroborado_por_evidencia_b1 = (
        destino_corroborante is None and candidato.localidad
        # Bloque VALIDACIÓN TERRITORIAL T2 -- caso real 472037: el
        # destino CONFIRMADO no siempre trae comuna estructurada propia
        # (Bloque CONFIRMACIÓN D2 -- se confirmó sin que la ruta llegara
        # a calcularse), pero B1 ya investigó y dejó, en su evidencia YA
        # PERSISTIDA (nunca una llamada nueva), una mención territorial
        # de nivel ciudad/área metropolitana ("Santiago") -- el mismo
        # criterio YA calibrado (`_comunas_territorialmente_compatibles`,
        # Bloque TERRITORIAL T1) ya sabe que "Santiago" como ciudad/área
        # metropolitana es compatible con cualquier comuna real de la
        # MISMA región (p. ej. Maipú, RM) -- nunca exige que coincidan
        # literalmente. Nunca escanea la evidencia buscando cualquier
        # comuna del catálogo (345 nombres, muchos coinciden con
        # palabras comunes del español -- riesgo real de falso positivo,
        # ver `_comunas_explicitas`); se limita, a propósito, a esta
        # única mención de nivel ciudad ya reconocida como caso especial
        # en el resto del sistema.
        and _texto_menciona_comuna_como_palabra_completa(contexto_evidencia_b1, "Santiago")
        and _comunas_territorialmente_compatibles("Santiago", candidato.localidad)
    )
    # Bloque CIERRE LOGÍSTICA RESIDUAL -- casos reales 460807/472008
    # ("...SAN BERNARDO") y 464981 ("...SANTIAGO MAIPU"): la comuna real
    # del candidato a veces ya está escrita, LITERALMENTE, en el propio
    # texto documental confirmado -- evidencia todavía más directa que un
    # destino confirmado aparte o que B1 (es el mismo texto que la
    # identidad ya confirmada). Reutiliza el catálogo territorial cerrado
    # ya existente (`_comunas_explicitas`, nunca fuzzy, nunca una lista
    # propia) -- corrobora si el candidato cae en CUALQUIERA de las
    # comunas reales que el texto menciona explícitamente, incluso si
    # menciona más de una (p. ej. "Santiago" como área metropolitana +
    # "Maipú" como comuna específica -- Bloque TERRITORIAL T1: eso no es
    # una contradicción, son dos niveles del mismo lugar).
    corroborado_por_texto_documental = (
        destino_corroborante is None and not corroborado_por_evidencia_b1 and candidato.localidad
        and _comuna_candidato_en_texto(texto, candidato.localidad)
    )
    # Bloque GEOGRAFÍA 2C -- la base geográfica local de Atlas como fuente
    # de evidencia ADICIONAL (nunca autoridad): si ni el catálogo
    # confirmado, ni B1, ni el propio texto documental corroboran la
    # comuna del candidato del respaldo, se consulta la base local. Sólo
    # corrobora cuando reconoce la calle del documento EN la comuna del
    # candidato Y -- si el documento trae número -- confirma ese mismo
    # número bajo la regla segura de ceros a la izquierda (nunca acepta un
    # número distinto). Con la base no provisionada (sin PBF todavía) esto
    # es un no-op estricto: `disponible()` es False y devuelve
    # NO_ENCONTRADO. Nunca aporta coordenadas -- sólo confirma que el
    # lugar es real, igual que "la comuna aparece en el texto".
    corroborado_por_base_local = False
    if (
        base_geografica_local is not None
        and destino_corroborante is None
        and not corroborado_por_evidencia_b1
        and not corroborado_por_texto_documental
        and candidato.localidad
    ):
        evidencia_local = evidencia_local_para_direccion(
            base_geografica_local, texto, comuna=candidato.localidad
        )
        corroborado_por_base_local = evidencia_local.encontrada and (
            evidencia_local.numero_confirmado or not _numeros_de_calle(texto)
        )
    if (
        destino_corroborante is None
        and not corroborado_por_evidencia_b1
        and not corroborado_por_texto_documental
        and not corroborado_por_base_local
    ):
        # GEOGRAFÍA 3 -- ni el catálogo confirmado, ni B1, ni el texto
        # documental, ni la base consultada CON la comuna del candidato
        # del respaldo (que puede venir con una comuna equivocada)
        # corroboran. Antes de abstenerse, la base territorial INE puede
        # resolver la dirección POR SÍ MISMA como DIRECCION_EXACTA -- calle
        # + número confirmados en el maestro, un único punto real en una
        # única comuna de toda la RM: su coordenada REAL entra como
        # candidato y pasa por los mismos gates de `resolver_destino_
        # entrega`. Nunca inventa: MULTIPLE / número ausente / calle no
        # encontrada -> se conserva EXACTAMENTE la abstención de antes.
        rescate_ine = _resuelto_por_base_local_ine()
        if rescate_ine is not None:
            return rescate_ine
        return ResultadoDesambiguacionInequivoca(
            motivo=f"FALLBACK_SIN_CORROBORACION_TERRITORIAL: {candidato.etiqueta}",
            candidato=candidato, vias=(VIA_FALLBACK_ESTRUCTURADO,),
            identidad_confirmada=identidad_confirmada,
        )
    if corroborado_por_base_local:
        return ResultadoDesambiguacionInequivoca(
            resuelto=True, candidato=candidato,
            motivo="FALLBACK_ESTRUCTURADO_CORROBORADO_POR_BASE_LOCAL",
            vias=(VIA_FALLBACK_ESTRUCTURADO, VIA_BASE_LOCAL),
            identidad_confirmada=identidad_confirmada,
        )
    return ResultadoDesambiguacionInequivoca(
        resuelto=True, candidato=candidato, motivo="FALLBACK_ESTRUCTURADO_CORROBORADO",
        vias=(VIA_FALLBACK_ESTRUCTURADO,), identidad_confirmada=identidad_confirmada,
    )


def _mejor_candidato(candidatos: tuple[CandidatoGeocodificacion, ...]) -> CandidatoGeocodificacion:
    """Entre candidatos que ya se determinó que son el mismo lugar real,
    el de mayor confianza informada (nunca el más cercano a ninguna
    referencia externa como una planta AZA)."""
    return max(candidatos, key=lambda c: c.confianza if c.confianza is not None else -1.0)


_PATRON_NUMERO_CALLE = re.compile(r"\b\d{1,6}\b")
# Bloque FIX DE ACEPTACION -- caso real 472247 ("CAMINO A MELIFILLA
# 1OBOD SANTIAGO MAIPU": el OCR mezcló letras dentro del número de casa,
# "1OBOD" en vez de algo como "10800" -- ni un dígito puro ni el patrón
# ya cubierto de "una letra pegada ADELANTE de dígitos" que
# `_PATRON_NUMERO_CON_PREFIJO_OCR` (más abajo) ya reconoce para
# `_numeros_de_calle`). Un token corto (2-6 caracteres) que MEZCLA
# dígitos y letras en cualquier posición sigue ocupando, con altísima
# probabilidad, el lugar de un número de casa/local ruidoso por OCR --
# nunca decodifica ni asume qué número real es, sólo reconoce la FORMA
# (mismo principio barato que el resto de este proxy).
_PATRON_TOKEN_ALFANUMERICO_CORTO = re.compile(r"\b[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]{2,6}\b")


def _trae_numero_calle(texto: str) -> bool:
    """Proxy barato y genérico de "tiene una dirección específica" --
    al menos un token numérico de 1-6 dígitos (número de casa/local), o
    un token corto que mezcla dígitos y letras (número de casa
    corrompido por OCR, caso real 472247). Nunca depende de un formato
    fijo ni de nombres de comuna concretos, nunca compara ni decodifica
    el valor -- sólo su forma."""
    if _PATRON_NUMERO_CALLE.search(texto):
        return True
    return any(
        any(c.isdigit() for c in token) and any(c.isalpha() for c in token)
        for token in _PATRON_TOKEN_ALFANUMERICO_CORTO.findall(texto)
    )


DISTANCIA_PUNTO_EN_COMUNA_M = 1000.0


def precisar_comuna_tras_etiqueta_santiago(
    resultado: ResultadoDestinoEntrega, *, despachar_a_crudo: str, comuna_confirmada_humano: str = "",
    base_geografica_local: "BaseGeograficaLocal | None" = None,
) -> ResultadoDestinoEntrega:
    """Casos reales 492008/484015 (VISTA CLARA 2351 CERRILLOS, PEDRO AGUIRRE
    CERDA 7060): el geocodificador ubica bien el punto, pero su localidad es
    la etiqueta de CIUDAD "Santiago" (13101); la comuna real que trae
    DESPACHAR A se perdía en la fila y el reporte.

    Sólo se precisa cuando todo coincide: la localidad devuelta es
    exactamente "Santiago"; DESPACHAR A nombra inequívocamente UNA comuna
    (o la confirmó un humano; si ambas existen deben ser la misma), distinta
    de Santiago y territorialmente compatible; y la base territorial local
    confirma que el punto cae en esa comuna (alguna dirección suya a <=1 km,
    mismo umbral que el catálogo). Nunca usa el campo COMUNA del sitio
    registrado ni mueve coordenadas. Sin base local, o si no lo confirma,
    el resultado queda como estaba."""
    if (resultado.estado != ESTADO_RESUELTO or resultado.coordenadas is None or base_geografica_local is None
            or _texto_normalizado_sin_acentos(resultado.localidad or "").strip().upper() != "SANTIAGO"):
        return resultado
    candidatas = {c for c in (_comuna_documental_inequivoca(despachar_a_crudo or ""),
                              _comuna_documental_inequivoca(comuna_confirmada_humano or "")) if c}
    if len(candidatas) != 1:
        return resultado
    comuna = next(iter(candidatas))
    if (_texto_normalizado_sin_acentos(comuna).upper() == "SANTIAGO"
            or not _comunas_territorialmente_compatibles(comuna, resultado.localidad)):
        return resultado
    cubre = getattr(base_geografica_local, "comuna_cubre_punto", None)
    if cubre is None or cubre(comuna=comuna, latitud=resultado.coordenadas.latitud,
                              longitud=resultado.coordenadas.longitud,
                              radio_m=DISTANCIA_PUNTO_EN_COMUNA_M) is not True:
        return resultado
    geografia = cargar_geografia("CL")
    normalizada = geografia.normalizar(comuna)
    if normalizada.estado != EstadoNormalizacion.EXACTA or normalizada.unidad is None:
        return resultado
    contexto = geografia.parametros_geocodificacion(normalizada.unidad)
    return replace(resultado, localidad=contexto.nombre_unidad, region=contexto.nombre_contexto or resultado.region,
                   codigo_pais=contexto.codigo_pais, codigo_unidad=contexto.codigo_unidad,
                   codigo_contexto=contexto.codigo_contexto)


def _etiqueta_geocodificada_o_texto_documental(*, etiqueta: str, texto_documental: str) -> str:
    """Bloque LOGÍSTICA L1 -- jerarquía de especificidad del destino
    (dirección específica > comuna > ciudad > región > país): el
    proveedor de geocodificación a veces sólo puede resolver hasta nivel
    comuna (p. ej. "Las Condes, RM, Chile" cuando el documento trae
    "PUERTA DEL SOL 83 LAS CONDES") -- esa etiqueta sigue siendo válida
    para VALIDAR territorialmente y para las coordenadas de ruteo, pero
    nunca debe reemplazar una dirección con calle+número ya disponible en
    el propio documento como destino OPERACIONAL mostrado/persistido.
    Comparación barata (presencia de número de calle), nunca compara
    nombres de calle ni depende de una lista de comunas."""
    if _trae_numero_calle(texto_documental) and not _trae_numero_calle(etiqueta):
        return texto_documental
    return etiqueta


# --- Bloque FIX FINAL DE ACEPTACION -- caso real 472247/472212 --------
#
# "CAMINO A MELIFILLA 1OBOD SANTIAGO MAIPU" es específico (tiene forma
# de dirección con número, `_trae_numero_calle` ya lo preserva sobre una
# etiqueta genérica), pero el propio OCR corrompió DOS de sus tokens
# (nombre de calle + número). Atlas no necesita "leer" el OCR para
# corregirlo: otro documento del MISMO cliente (464981, misma obra real)
# ya trae la MISMA dirección sin ruido -- "CAMINO A MELIPILLA 10800
# SANTIAGO MAIPU". Comparar contra ese documento hermano (o contra un
# destino ya CONFIRMADO compatible) es evidencia real, nunca un mapeo de
# caracteres inventado ("MELIFILLA -> MELIPILLA" no existe en ningún
# lado del código -- se descubre comparando textos, no traduciéndolos).

_PATRON_TOKEN_DIRECCION = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+")


def _tokens_direccion(texto: str) -> tuple[str, ...]:
    return tuple(t.upper() for t in _PATRON_TOKEN_DIRECCION.findall(str(texto or "")))


def _token_con_ruido_ocr(token: str) -> bool:
    """Mismo criterio que `_trae_numero_calle` para "número corrompido"
    -- dígitos y letras mezclados en un token corto."""
    return 2 <= len(token) <= 6 and any(c.isdigit() for c in token) and any(c.isalpha() for c in token)


def _cantidad_tokens_con_ruido_ocr(texto: str) -> int:
    return sum(1 for token in _tokens_direccion(texto) if _token_con_ruido_ocr(token))


def _variante_documental_mas_limpia(candidato: str, objetivo: str) -> bool:
    """True si `candidato` es una variante de la MISMA dirección que
    `objetivo` (misma cantidad de tokens, la mayoría idénticos -- nunca
    menos de la mitad, para no confundir direcciones genuinamente
    distintas) y tiene MENOS ruido OCR que `objetivo`. Comparación
    puramente estructural (cantidad y posición de tokens iguales/
    distintos) -- nunca decodifica ni traduce ningún token."""
    tokens_candidato = _tokens_direccion(candidato)
    tokens_objetivo = _tokens_direccion(objetivo)
    if not tokens_candidato or len(tokens_candidato) != len(tokens_objetivo):
        return False
    diferencias = sum(1 for a, b in zip(tokens_candidato, tokens_objetivo) if a != b)
    if diferencias == 0:
        return False  # idéntico -- nada que ganar
    if len(tokens_candidato) - diferencias < len(tokens_candidato) / 2:
        return False  # menos de la mitad coincide -- no es la misma dirección
    return _cantidad_tokens_con_ruido_ocr(candidato) < _cantidad_tokens_con_ruido_ocr(objetivo)


def resolver_direccion_canonica_mas_limpia(*, texto_objetivo: str, candidatos: Iterable[str]) -> str | None:
    """Bloque FIX FINAL DE ACEPTACION -- entre `candidatos` (documentos
    hermanos del mismo cliente/obra, o direcciones de destinos ya
    CONFIRMADOS compatibles), busca una variante de la MISMA dirección
    con MENOS ruido OCR que `texto_objetivo`.

    Bloque SEGURIDAD (mismo principio ya calibrado para obras -- ver
    `resolver_obra_por_variacion_ortografica_menor`): sólo actúa si
    `texto_objetivo` en sí tiene ruido detectable (nunca toca un texto
    ya limpio); entre los candidatos compatibles, prefiere los que
    quedan SIN ningún ruido; si sobrevive más de una variante DISTINTA
    igualmente limpia, se abstiene -- nunca elige arbitrariamente entre
    dos direcciones reales parecidas ("dirección realmente nueva -> no
    sustituir por parecido débil")."""
    objetivo = str(texto_objetivo or "").strip()
    if not objetivo or _cantidad_tokens_con_ruido_ocr(objetivo) == 0:
        return None
    compatibles = [
        candidato for candidato in (str(c or "").strip() for c in candidatos)
        if candidato and _variante_documental_mas_limpia(candidato, objetivo)
    ]
    if not compatibles:
        return None
    limpios = [c for c in compatibles if _cantidad_tokens_con_ruido_ocr(c) == 0]
    fuente = limpios if limpios else compatibles
    unicos = set(fuente)
    if len(unicos) != 1:
        return None
    return next(iter(unicos))


_PATRON_TOKEN_SANTIAGO = re.compile(r"(?i)\bSANTIAGO\b")

# Bloque RESOLUCIÓN R18 -- casos reales 464395 ("CARMEN MENA 529 SAN
# MIGUEL SAN MIGUEL") y 464170 ("AV. ALMTE. LATORRE 843 MEJILLONES
# MEJILLONES"): el propio `despachar_a_crudo` trae la comuna/localidad
# repetida de forma literal e inmediata al final del texto -- no un
# campo `COMUNA` externo inyectado (esa fuente sigue sin usarse nunca,
# ver docstring del módulo), sino el mismo texto documental duplicándose
# a sí mismo. Un proveedor de geocodificación real no resuelve
# "SAN MIGUEL SAN MIGUEL" como dirección válida y devuelve 0
# candidatos -- basura de formato, no evidencia insuficiente. Máximo 5
# palabras de ventana (la comuna real más larga del catálogo territorial
# cerrado, "San Pedro de la Paz"/"San Juan de la Costa", tiene 5 --
# ninguna comuna/localidad chilena real excede eso, ver
# `atlas_core.geografia`); case/acento-insensible para detectar el
# duplicado, pero la porción que se conserva es siempre el texto
# ORIGINAL tal cual apareció primero -- nunca se inventa ni se
# selecciona texto que no estaba ya ahí. Genérico por diseño: no conoce
# ningún nombre de comuna en particular, sólo compara la cola del texto
# contra el tramo inmediatamente anterior.
_VENTANA_MAXIMA_DUPLICACION_INMEDIATA = 5


def _sin_duplicacion_inmediata_de_cola(texto: str) -> str:
    palabras = texto.split()
    limite = min(_VENTANA_MAXIMA_DUPLICACION_INMEDIATA, len(palabras) // 2)
    for tamano in range(limite, 0, -1):
        cola = palabras[-tamano:]
        tramo_previo = palabras[-2 * tamano:-tamano]
        if tramo_previo and [p.upper() for p in tramo_previo] == [p.upper() for p in cola]:
            return " ".join(palabras[:-tamano])
    return texto


def _texto_geocodificable_sin_etiqueta_ciudad_santiago(texto: str) -> str:
    """Bloque RESOLUCIÓN R17 -- casos reales 472018 (CAMINO LOS PINOS 3396
    SANTIAGO SAN BERNARDO) y 464981 (CAMINO A MELIPILLA 10800 SANTIAGO
    MAIPU): cuando el texto documental YA menciona, con el catálogo
    territorial cerrado, una comuna real DISTINTA de "Santiago", el token
    "SANTIAGO" que aparece junto a ella es, con altísima probabilidad, la
    etiqueta de CIUDAD/ÁREA METROPOLITANA que el propio documento repite
    (mismo principio ya establecido en `_comunas_territorialmente_
    compatibles`, Bloque TERRITORIAL T1 -- "Santiago" y una comuna
    específica de la misma región no son una contradicción, son dos
    niveles territoriales del mismo lugar) -- nunca un segundo componente
    real de la calle. Enviado tal cual al geocodificador, ese token
    compite como si fuera una comuna real distinta y dispersa candidatos
    (verificado: 5 candidatos -> 1 al quitarlo para 472018). Se elimina
    SÓLO el token "SANTIAGO" -- nunca ningún otro texto -- y SÓLO cuando
    el catálogo ya identificó, en el propio texto, al menos otra comuna
    real distinta; si "Santiago" es la ÚNICA comuna mencionada, se
    conserva intacta (podría ser genuinamente la comuna real). Nunca toca
    el texto ALMACENADO (`despachar_a_crudo`) -- sólo la consulta que se
    envía al proveedor de geocodificación."""
    comunas = _comunas_explicitas(texto)
    if "Santiago" not in comunas or len(comunas) < 2:
        return texto
    return " ".join(_PATRON_TOKEN_SANTIAGO.sub(" ", texto).split())


# Bloque RESOLUCIÓN R19 -- caso real 484838 (viaje 0000370724): el OCR leyó
# "SANTA ISABEL585 SANTIAGO LAMPA" (sin el espacio entre calle y número)
# y el geocodificador, sin poder separar la numeración, sólo devolvió la
# comuna ("Lampa") -> GEOCODIFICACION_DEMASIADO_GENERICA y dos tarjetas
# DESTINO, mientras las guías hermanas con "SANTA ISABEL 585" resuelven a
# nivel de calle. El catálogo ya tolera ese formato
# (`catalogo_destinos.direccion_confirmada_coincide`); faltaba en la
# consulta. Sólo una palabra de al menos tres letras seguida de 1-6
# dígitos al final del token ("ISABEL585" -> "ISABEL 585"): siglas cortas
# ("KM20", "CL14"), una letra suelta ("N585") o números con letras en
# medio ("58S", OCR) nunca se tocan. Igual que R17/R18, sólo cambia la
# consulta: `despachar_a_crudo` se conserva tal cual y la identidad la
# siguen decidiendo las mismas reglas de candidatos y catálogo.
_PATRON_CALLE_CON_NUMERACION_PEGADA = re.compile(
    r"(?<![A-Za-z0-9ÁÉÍÓÚÜÑáéíóúüñ])([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{3,})(\d{1,6})(?![A-Za-z0-9])"
)


def _texto_geocodificable_con_numeracion_separada(texto: str) -> str:
    return _PATRON_CALLE_CON_NUMERACION_PEGADA.sub(r"\1 \2", texto)


def resolver_destino_entrega(
    despachar_a_crudo: str | None,
    proveedor_geocodificacion: ProveedorRutas,
    *,
    contexto_territorial: str = "Chile",
    punto_gps_referencia: Coordenadas | None = None,
    radio_gps_km: float = 50.0,
    destinos_confirmados: Iterable[Destino] = (),
    proveedor_geocodificacion_fallback: ProveedorRutas | None = None,
    contexto_evidencia_b1: str = "",
    contexto_obra: str = "",
    comuna_territorial_conocida: str = "",
    base_geografica_local: "BaseGeograficaLocal | None" = None,
) -> ResultadoDestinoEntrega:
    """Geocodifica `DESPACHAR A` -- nunca `DIRECCION`/`COMUNA` del cliente.

    Nunca elige el candidato más cercano a una planta AZA ni a ninguna
    otra referencia -- eso violaría la regla de negocio ("nunca escoger
    una ubicación porque esté más cerca de AZA"). Ante más de un
    candidato, o un único candidato sin confianza suficiente, se
    abstiene (`REVISAR`) en vez de adivinar.

    `punto_gps_referencia` (Bloque TELEMETRÍA T1, opcional): punto final
    real de un recorrido GPS (breadcrumb de telemetría) -- si se entrega,
    se usa como evidencia ADICIONAL para descartar candidatos
    territorialmente incompatibles (ver `descartar_candidatos_lejos_de_gps`)
    antes de decidir si la ambigüedad es real. Nunca sustituye la
    geocodificación ni fabrica una dirección -- solo descarta.

    `destinos_confirmados` (Bloque RESOLUCIÓN R16, opcional): catálogo de
    destinos ya CONFIRMADOS -- si la ambigüedad persiste después de los
    descartes anteriores, se intenta resolver con evidencia inequívoca ya
    existente (`resolver_destino_ambiguo_con_evidencia_inequivoca`, Bloque
    DESTINOS D1 -- función ya probada, nunca antes conectada a este
    módulo). Nunca "el candidato más cercano": sólo actúa cuando el
    catálogo confirmado o el recorrido GPS completo dejan exactamente un
    candidato compatible; en cualquier otro caso, la ambigüedad
    `MULTIPLES_UBICACIONES_DISPERSAS` se preserva intacta para revisión
    humana/B1, exactamente igual que antes de este bloque.

    `proveedor_geocodificacion_fallback` (Bloque B1 OBSERVADOR + FALLBACK
    GEOGRÁFICO, opcional): un ÚNICO geocodificador de respaldo
    estructurado (nunca varios, nunca scraping) -- se consulta SÓLO si
    Vía A/Vía B tampoco resolvieron, ANTES de rendirse ante
    `MULTIPLES_UBICACIONES_DISPERSAS`/`COORDENADA_NO_CONFIRMADA` (ver
    `resolver_destino_con_fallback_estructurado`, "Vía C"). Nunca se
    llama si el proveedor principal ya resolvió sin ambigüedad -- "sólo
    si A falla" (Javier).

    `contexto_obra` (Bloque R2.5 -- PENDIENTE TÉCNICO PROGRESIVO,
    opcional): nombre de la obra/destino YA documental de este mismo
    documento (p. ej. "SODIMAC SA CORONEL"). Caso real 464264: la
    dirección confirmada por Javier ("AV GOLFO DE ARAUCO 3536") nunca
    mencionó la comuna, y el geocodificador devolvió varios candidatos
    homónimos dispersos -- exactamente el patrón que
    `_candidatos_con_soporte_textual` ya sabe resolver, pero sólo puede
    filtrar contra palabras presentes en `despachar_a_crudo`. Cuando ese
    texto NO trae ninguna comuna inequívoca (`_comuna_documental_
    inequivoca`) pero el nombre de la obra SÍ menciona, de forma
    inequívoca, una comuna real del catálogo territorial cerrado (el
    patrón operacional habitual: "CLIENTE OBRA COMUNA"), esa comuna se
    usa como respaldo textual ADICIONAL para el mismo filtro -- nunca
    para la consulta al geocodificador ni para el texto documental
    persistido, sólo para decidir cuáles de los candidatos YA devueltos
    por el proveedor tienen evidencia real. Nunca inventa una comuna: si
    el nombre de la obra es ambiguo (dos comunas reales) o no menciona
    ninguna, no aporta nada -- mismo comportamiento que sin este
    parámetro.

    `comuna_territorial_conocida` (Bloque REGISTRO_DIRECCION CONTEXTO,
    opcional -- ver `resolver_comuna_territorial_conocida`, caso real
    472640): a diferencia de `contexto_obra` (sólo filtra candidatos ya
    devueltos), esta comuna SÍ se agrega a la consulta enviada al
    geocodificador y al `ContextoGeocodificacion` estructurado -- porque
    viene de evidencia ya confiable (destino CONFIRMADO previo para la
    misma obra, o mención inequívoca en el nombre de obra), nunca del
    texto libre que un humano acaba de escribir. Sólo actúa cuando
    `despachar_a_crudo` NO trae ya su propia comuna inequívoca -- nunca
    reemplaza ni contradice evidencia documental existente, sólo la
    completa cuando falta. Resuelve exactamente el caso real 472640
    (LAS VIOLETAS 55): sin esto, un único candidato de baja confianza
    quedaba en `CONFIANZA_INSUFICIENTE` para siempre."""
    texto = str(despachar_a_crudo or "").strip()
    if not texto:
        return ResultadoDestinoEntrega(
            despachar_a_crudo="", estado=ESTADO_SIN_DATO, motivo="DESPACHAR_A_NO_INFORMADO"
        )

    # Bloque INTELIGENCIA N1 (Fase D/M) -- limpia, SOLO para la consulta al
    # geocodificador, un token de comuna corrupto por OCR cuando el
    # catálogo territorial local ya lo resuelve sin ambigüedad (p. ej. dos
    # campos del documento repiten la comuna -- uno legible, otro
    # corrompido -- caso real "CATEDRAL 759 CADQUENES CAUQUENES" ->
    # "CATEDRAL 759 CAUQUENES"). `despachar_a_crudo` en el resultado
    # siempre conserva el texto documental original tal cual -- esta
    # limpieza nunca reemplaza la evidencia, solo evita que un typo
    # bloquee la geocodificación cuando el propio catálogo local ya lo
    # resolvería (normalización local primero, nunca ORS para corregir
    # un typo que el catálogo ya resuelve -- Fase N).
    texto_geocodificable = normalizar_direccion_con_comunas(texto)
    # Bloque RESOLUCIÓN R19 -- ver `_texto_geocodificable_con_numeracion_
    # separada`: "ISABEL585" se consulta como "ISABEL 585".
    texto_geocodificable = _texto_geocodificable_con_numeracion_separada(texto_geocodificable)
    # Bloque RESOLUCIÓN R17 -- ver docstring de la función: quita SÓLO
    # para la consulta un token "SANTIAGO" redundante cuando el texto ya
    # trae otra comuna real distinta.
    texto_geocodificable = _texto_geocodificable_sin_etiqueta_ciudad_santiago(texto_geocodificable)
    # Bloque RESOLUCIÓN R18 -- ver docstring de la función: colapsa una
    # comuna/localidad que el propio texto repite de forma literal e
    # inmediata al final (nunca toca `despachar_a_crudo` almacenado).
    texto_geocodificable = _sin_duplicacion_inmediata_de_cola(texto_geocodificable)
    # Bloque REGISTRO_DIRECCION CONTEXTO -- caso real 472640: si el texto
    # documental no trae ninguna comuna propia inequívoca, pero SÍ existe
    # una comuna ya confiable de otra fuente (ver `comuna_territorial_
    # conocida`/`resolver_comuna_territorial_conocida`), se agrega aquí --
    # tanto a la consulta como al `ContextoGeocodificacion` estructurado
    # de abajo, que la detecta con el MISMO mecanismo ya existente
    # (`_comuna_documental_inequivoca` sobre el texto ya ampliado, nunca
    # un camino paralelo). Si el texto YA trae su propia comuna, nunca se
    # toca -- esto sólo completa evidencia ausente, nunca contradice la
    # documental.
    if comuna_territorial_conocida and not _comuna_documental_inequivoca(texto_geocodificable):
        comuna_normalizada = _texto_normalizado_sin_acentos(comuna_territorial_conocida)
        if comuna_normalizada and comuna_normalizada not in _texto_normalizado_sin_acentos(texto_geocodificable):
            texto_geocodificable = f"{texto_geocodificable} {comuna_territorial_conocida}".strip()
    consulta = (
        f"{texto_geocodificable}, {contexto_territorial}" if contexto_territorial else texto_geocodificable
    )
    contexto_geografico = _contexto_geografico_desde_texto(texto_geocodificable)
    resultado = _geocodificar_con_contexto(
        proveedor_geocodificacion, consulta, contexto_geografico
    )
    corroborado_por_gps = False
    metodo_confirmacion_fallback = ""

    # Bloque COMUNA DOCUMENTAL EN LA RESOLUCIÓN -- caso real 475208: con
    # una comuna válida (del texto, o ya conocida por evidencia confiable),
    # un candidato que la contradice -- o que nombra otra calle distinta de
    # la documental -- no es una "ubicación posible". Se descarta ANTES de
    # decidir si hay ambigüedad. Si no queda ninguno, no hay ambigüedad
    # real: sigue el camino "sin candidato utilizable" (respaldo con la
    # misma comuna, base local) y, si tampoco resuelve, se abstiene con el
    # motivo que corresponde -- nunca elige ni inventa.
    comuna_referencia = _comuna_referencia_documental(texto, comuna_territorial_conocida)
    principales_contradicen_documento = False
    fallback_sin_candidatos = None
    if resultado.estado == EstadoRuta.RESULTADO_AMBIGUO and comuna_referencia and resultado.candidatos:
        coherentes = tuple(
            c for c in resultado.candidatos if not _candidato_contradice_documento(c, texto, comuna_referencia)
        )
        if not coherentes:
            principales_contradicen_documento = True
            resultado = replace(resultado, estado=EstadoRuta.DIRECCION_NO_ENCONTRADA, candidatos=())
        elif len(coherentes) < len(resultado.candidatos):
            resultado = replace(
                resultado, candidatos=coherentes,
                estado=EstadoRuta.RESULTADO_AMBIGUO if len(coherentes) > 1 else EstadoRuta.REQUIERE_REVISION,
            )

    if resultado.estado == EstadoRuta.RESULTADO_AMBIGUO:
        # Bloque E2E R1.1 -- antes de decidir si hay ambigüedad real,
        # descarta candidatos sin ningún respaldo textual en el propio
        # DESPACHAR A (p. ej. "Ránquil" cuando el documento dice
        # "...CORONEL"). Nunca inventa evidencia: si ninguno tiene
        # respaldo, sigue con el conjunto completo (comportamiento
        # idéntico al de antes de este bloque).
        #
        # Bloque R2.5 -- si `despachar_a_crudo` NO trae ninguna comuna
        # inequívoca propia, pero la obra documental de este mismo
        # documento sí menciona una (caso real 464264: "SODIMAC SA
        # CORONEL" con dirección confirmada sin comuna), esa comuna se
        # suma como respaldo textual ADICIONAL para este mismo filtro --
        # nunca reemplaza `texto`, sólo lo amplía para esta decisión.
        texto_soporte = texto
        if not _comuna_documental_inequivoca(texto):
            comuna_obra = _comuna_documental_inequivoca(str(contexto_obra or ""))
            if comuna_obra and _texto_normalizado_sin_acentos(comuna_obra) not in _texto_normalizado_sin_acentos(texto):
                texto_soporte = f"{texto} {comuna_obra}"
            # Bloque REGISTRO_DIRECCION CONTEXTO -- mismo respaldo, pero
            # con una comuna ya confiable de OTRA fuente (destino
            # CONFIRMADO previo para la misma obra, ver
            # `comuna_territorial_conocida`), no sólo la que menciona el
            # propio nombre de obra.
            if comuna_territorial_conocida:
                comuna_normalizada = _texto_normalizado_sin_acentos(comuna_territorial_conocida)
                if comuna_normalizada and comuna_normalizada not in _texto_normalizado_sin_acentos(texto_soporte):
                    texto_soporte = f"{texto_soporte} {comuna_territorial_conocida}"
        candidatos_relevantes = _candidatos_con_soporte_textual(resultado.candidatos, texto_soporte)
        # Bloque TELEMETRÍA T1 -- evidencia GPS real (opcional), descarta
        # candidatos territorialmente incompatibles con el recorrido real.
        if punto_gps_referencia is not None:
            antes = candidatos_relevantes
            candidatos_relevantes = descartar_candidatos_lejos_de_gps(
                candidatos_relevantes, punto_gps_referencia, radio_gps_km
            )
            corroborado_por_gps = candidatos_relevantes != antes
        if _candidatos_son_el_mismo_lugar(candidatos_relevantes):
            # Varios candidatos, pero todos caen dentro de
            # MARGEN_MISMO_LUGAR_KM entre sí, o todos declaran la misma
            # localidad+región -- p. ej. Pelias no pudo calzar el número
            # de casa exacto y devolvió vecinos de la misma cuadra/zona.
            # No es la ambigüedad de calles homónimas que la regla de
            # negocio pide evitar (ver docstring del módulo) -- se usa el
            # candidato de mayor confianza.
            candidato = _mejor_candidato(candidatos_relevantes)
        else:
            # Bloque RESOLUCIÓN R16 -- antes de rendirse ante
            # `MULTIPLES_UBICACIONES_DISPERSAS`, agota la evidencia
            # INEQUÍVOCA ya disponible (nunca "el más cercano"): catálogo
            # de destinos CONFIRMADOS para la misma obra/cliente, o el
            # punto GPS real de este mismo recorrido como único breadcrumb
            # disponible aquí (ver docstring del parámetro). Si ninguna vía
            # produce una respuesta inequívoca, la abstención original se
            # preserva sin cambios.
            breadcrumbs = (punto_gps_referencia,) if punto_gps_referencia is not None else ()
            desambiguacion = resolver_destino_ambiguo_con_evidencia_inequivoca(
                texto, candidatos_relevantes,
                breadcrumbs=breadcrumbs, destinos_confirmados=destinos_confirmados,
                radio_gps_km=radio_gps_km,
            )
            if desambiguacion.resuelto and desambiguacion.candidato is not None:
                candidato = desambiguacion.candidato
                corroborado_por_gps = corroborado_por_gps or VIA_GPS_DESCARTA_RIVALES in desambiguacion.vias
            elif proveedor_geocodificacion_fallback is not None and (
                fallback := resolver_destino_con_fallback_estructurado(
                    texto, proveedor_fallback=proveedor_geocodificacion_fallback,
                    destinos_confirmados=destinos_confirmados,
                    contexto_evidencia_b1=contexto_evidencia_b1,
                    base_geografica_local=base_geografica_local,
                    comuna_territorial_conocida=comuna_territorial_conocida,
                )
            ).resuelto and fallback.candidato is not None:
                # Bloque B1 OBSERVADOR + FALLBACK GEOGRÁFICO -- "Vía C",
                # sólo se consulta cuando A/B ya fallaron ("sólo si A
                # falla"). El candidato, si corrobora, sigue pasando por
                # los MISMOS controles de abajo (territorio/confianza) --
                # nunca un camino paralelo con reglas propias.
                candidato = fallback.candidato
                metodo_confirmacion_fallback = "FALLBACK_ESTRUCTURADO_CORROBORADO"
            else:
                # Bloque CONFIRMACIÓN D2 -- caso real 472037 (VICUÑA
                # MACKENNA 655): Javier ya confirmó esta dirección en
                # Revisión de Atlas (`identidad_confirmada`, ver
                # docstring de `ResultadoDesambiguacionInequivoca`) pero
                # ninguna vía logró pinchar un único punto geográfico
                # entre los candidatos dispersos. `MULTIPLES_UBICACIONES_
                # DISPERSAS` implica que la IDENTIDAD del destino sigue
                # sin resolver -- eso ya no es cierto, y repetirlo
                # contradice una decisión humana ya aplicada (nunca debe
                # volver a sonar como si Atlas no supiera qué dirección
                # es). El problema real ahora es puramente geográfico/
                # técnico -- no está en `MOTIVOS_DESTINO_NO_RESUELTO`
                # (`decisiones_pendientes.py`), así que nunca vuelve a
                # generar una pregunta para Javier sobre algo que ya
                # respondió.
                motivo_base = (
                    "COORDENADA_NO_CONFIRMADA" if desambiguacion.identidad_confirmada
                    else "MULTIPLES_UBICACIONES_DISPERSAS"
                )
                return ResultadoDestinoEntrega(
                    despachar_a_crudo=texto, estado=ESTADO_REVISAR,
                    motivo=f"{motivo_base}({len(resultado.candidatos)})",
                )
    elif resultado.estado != EstadoRuta.REQUIERE_REVISION or not resultado.candidatos:
        # Cualquier otro estado (SIN_CREDENCIAL, SIN_CONEXION,
        # DIRECCION_NO_ENCONTRADA, LIMITE_CUOTA, PROVEEDOR_NO_DISPONIBLE,
        # RESPUESTA_INVALIDA, ...) es un fallo de geocodificación, no una
        # decisión de destino -- se preserva el texto crudo y se explica.
        #
        # Bloque GEOGRAFÍA 2A -- "0 candidatos" (DIRECCION_NO_ENCONTRADA) del
        # proveedor PRINCIPAL ya no es un callejón sin salida: se agota
        # primero el geocodificador de RESPALDO gratuito ("sólo si A falla"
        # cubre CUALQUIER forma de que A falle, no sólo la ambigüedad de
        # varios candidatos -- mismo principio que el camino de confianza
        # insuficiente de un único candidato). El candidato del respaldo, si
        # corrobora (número único + catálogo confirmado / evidencia B1 /
        # comuna del propio texto -- ver `resolver_destino_con_fallback_
        # estructurado`), sigue pasando por los MISMOS gates de abajo
        # (territorio / número / confianza) -- nunca un camino paralelo.
        # Sin respaldo, o sin corroboración, se conserva EXACTAMENTE la
        # abstención anterior (mismo motivo técnico específico).
        if proveedor_geocodificacion_fallback is not None and (
            fallback_sin_candidatos := resolver_destino_con_fallback_estructurado(
                texto, proveedor_fallback=proveedor_geocodificacion_fallback,
                destinos_confirmados=destinos_confirmados,
                contexto_evidencia_b1=contexto_evidencia_b1,
                base_geografica_local=base_geografica_local,
                comuna_territorial_conocida=comuna_territorial_conocida,
            )
        ).resuelto and fallback_sin_candidatos.candidato is not None:
            candidato = fallback_sin_candidatos.candidato
            metodo_confirmacion_fallback = "FALLBACK_ESTRUCTURADO_CORROBORADO"
        elif (
            principales_contradicen_documento
            and fallback_sin_candidatos is not None
            and fallback_sin_candidatos.calle_sin_numero_en_comuna is not None
        ):
            # Bloque COMUNA DOCUMENTAL EN LA RESOLUCIÓN -- el respaldo ubicó
            # la calle documental en la comuna documental, sin número
            # confirmado. Pasa por los mismos gates de abajo (nunca resuelve
            # bajo el umbral de confianza): la abstención queda como
            # CONFIANZA_INSUFICIENTE, no como "varias ubicaciones".
            candidato = fallback_sin_candidatos.calle_sin_numero_en_comuna
            metodo_confirmacion_fallback = METODO_CANDIDATOS_CONTRADICEN_DOCUMENTO
        else:
            return ResultadoDestinoEntrega(
                despachar_a_crudo=texto, estado=ESTADO_REVISAR,
                motivo=f"GEOCODIFICACION_{resultado.estado.value}",
                metodo_confirmacion=(
                    METODO_CANDIDATOS_CONTRADICEN_DOCUMENTO if principales_contradicen_documento else ""
                ),
            )
    else:
        # Un único candidato (REQUIERE_REVISION): sigue exigiendo
        # confianza suficiente antes de darlo por resuelto -- ver abajo.
        candidato = resultado.candidatos[0]

    # Bloque TERRITORIAL T1 -- caso real 472037 (VICUÑA MACKENNA 655):
    # descubierto al corregir el falso positivo de comuna -- sin ninguna
    # comuna documental que contradecir, el resultado del geocodificador
    # se aceptaba tal cual, y en este caso real el proveedor resolvió a
    # "Córdoba" (Argentina) -- una confusión real del propio proveedor
    # con una localidad homónima fuera de Chile, nunca detectada porque
    # nada validaba la REGIÓN devuelta contra el universo cerrado de
    # regiones chilenas (Atlas opera en Chile, ver docstring de
    # `territorio_chile`). Reutiliza el mismo catálogo territorial ya
    # existente (`region_valida`) -- nunca una lista propia de países o
    # regiones extranjeras a excluir. Protección independiente de la
    # comparación de comuna: corre siempre que se opera en contexto
    # Chile, exista o no evidencia documental de comuna.
    if (
        str(contexto_territorial or "").strip().casefold() == "chile"
        and candidato.region and not region_valida(candidato.region)
    ):
        return ResultadoDestinoEntrega(
            despachar_a_crudo=texto,
            coordenadas=candidato.coordenadas,
            etiqueta_geocodificada="",
            confianza=candidato.confianza,
            estado=ESTADO_REVISAR,
            motivo=f"GEOCODIFICACION_FUERA_DE_CHILE: {candidato.region}",
            localidad="", region="",
            metodo_confirmacion=metodo_confirmacion_fallback or ("TELEMETRIA_GPS" if corroborado_por_gps else ""),
        )
    etiqueta_final = _etiqueta_geocodificada_o_texto_documental(etiqueta=candidato.etiqueta, texto_documental=texto)
    if candidato.confianza is None or candidato.confianza < UMBRAL_CONFIANZA_MINIMA:
        # Bloque CATCH-UP LOGÍSTICO -- caso real 472044: un ÚNICO
        # candidato con confianza insuficiente (nunca ambiguo -- Pelias
        # sólo resolvió hasta nivel comuna/país) es exactamente el mismo
        # problema que la ambigüedad para efectos del fallback: "sólo si
        # A falla" cubre CUALQUIER forma de que A falle, no sólo la
        # ambigüedad de varios candidatos. Mismas reglas de corroboración
        # que Vía C ya exige en el camino ambiguo (número único +
        # catálogo confirmado o evidencia B1 ya persistida) -- nunca un
        # camino paralelo más permisivo.
        if proveedor_geocodificacion_fallback is not None and (
            fallback_unico := resolver_destino_con_fallback_estructurado(
                texto, proveedor_fallback=proveedor_geocodificacion_fallback,
                destinos_confirmados=destinos_confirmados,
                contexto_evidencia_b1=contexto_evidencia_b1,
                base_geografica_local=base_geografica_local,
                comuna_territorial_conocida=comuna_territorial_conocida,
            )
        ).resuelto and fallback_unico.candidato is not None:
            candidato = fallback_unico.candidato
            etiqueta_final = _etiqueta_geocodificada_o_texto_documental(
                etiqueta=candidato.etiqueta, texto_documental=texto,
            )
            metodo_confirmacion_fallback = "FALLBACK_ESTRUCTURADO_CORROBORADO"
        else:
            return ResultadoDestinoEntrega(
                despachar_a_crudo=texto,
                coordenadas=candidato.coordenadas,
                etiqueta_geocodificada=etiqueta_final,
                confianza=candidato.confianza,
                estado=ESTADO_REVISAR,
                motivo="CONFIANZA_INSUFICIENTE",
                localidad=candidato.localidad,
                region=candidato.region,
                codigo_pais=candidato.codigo_pais,
                codigo_unidad=candidato.codigo_unidad,
                codigo_contexto=candidato.codigo_contexto,
                metodo_confirmacion=metodo_confirmacion_fallback or ("TELEMETRIA_GPS" if corroborado_por_gps else ""),
            )
    return ResultadoDestinoEntrega(
        despachar_a_crudo=texto,
        coordenadas=candidato.coordenadas,
        etiqueta_geocodificada=etiqueta_final,
        confianza=candidato.confianza,
        estado=ESTADO_RESUELTO,
        motivo="",
        localidad=candidato.localidad,
        region=candidato.region,
        codigo_pais=candidato.codigo_pais,
        codigo_unidad=candidato.codigo_unidad,
        codigo_contexto=candidato.codigo_contexto,
        metodo_confirmacion=metodo_confirmacion_fallback or ("TELEMETRIA_GPS" if corroborado_por_gps else ""),
    )


def _comunas_territorialmente_compatibles(comuna_documental: str, comuna_geocodificada: str) -> bool:
    """Bloque TERRITORIAL T1 -- caso real 472238/472239 (VISTA CLARA 2351
    CERRILLOS): "Santiago" se usa a menudo -- tanto en el propio
    documento como en la respuesta del geocodificador -- como etiqueta
    de CIUDAD/ÁREA METROPOLITANA, no como la comuna específica "Santiago"
    (Región Metropolitana también tiene una comuna con ese nombre exacto,
    lo que agrava la confusión). Que un lado diga "Cerrillos" y el otro
    "Santiago" NO es una contradicción real -- son dos niveles
    territoriales distintos describiendo el mismo lugar, mientras ambos
    pertenezcan a la misma región. Reutiliza el catálogo territorial ya
    existente (`normalizar_comuna`, comuna -> región) -- nunca una lista
    propia de "comunas del Gran Santiago" a mantener aparte. Cualquier
    otra discrepancia entre dos comunas reales (regiones distintas, o
    misma región sin que ninguna sea "Santiago") sigue siendo una
    contradicción real -- caso real 460807: "San Bernardo" vs "Angol"
    (regiones distintas, ninguna es "Santiago") sigue bloqueada."""
    geografia = cargar_geografia("CL")
    documental = geografia.normalizar(comuna_documental, nivel=geografia.nivel_geocodificable)
    geocodificada = geografia.normalizar(comuna_geocodificada, nivel=geografia.nivel_geocodificable)
    return bool(
        documental.estado == EstadoNormalizacion.EXACTA and documental.unidad
        and geocodificada.estado == EstadoNormalizacion.EXACTA and geocodificada.unidad
        and geografia.compatibilidad_territorial(documental.unidad, geocodificada.unidad)
    )


def _motivo_incoherencia_destino_validado(
    *,
    despachar_a_crudo: str,
    localidad: str,
    region: str,
    etiqueta_geocodificada: str,
    comuna_confirmada_humano: str = "",
    coordenadas: Coordenadas | None = None,
    base_geografica_local: "BaseGeograficaLocal | None" = None,
    comuna_territorial_conocida: str = "",
) -> str:
    """Motivo por el que un destino RESUELTO por el geocodificador debe
    RECHAZARSE por incoherencia con la evidencia documental -- ``""`` si es
    coherente. Reúne, en orden y sin cambiar ninguna, las señales ya
    calibradas: comuna documental inequívoca / comuna que un humano
    confirmó explícitamente (Bloque CIERRE QUIRÚRGICO, 464784) / número de
    casa por orden de magnitud (`_numero_direccion_incompatible`) /
    calle-número-degradación materialmente distintos
    (`motivo_incoherencia_destino_documental`, 464170/464653/464746).

    Extraído para poder aplicar EXACTAMENTE las mismas guardas al
    candidato de la base territorial INE (GEOGRAFÍA 3) antes de aceptarlo
    como rescate -- nunca un camino más laxo."""
    # P0 falsa confianza geográfica (0000369696): comuna geocodificada sin
    # respaldo documental tras la etiqueta "SANTIAGO" -- ver
    # `_motivo_comuna_no_respaldada_tras_santiago`.
    motivo_santiago = _motivo_comuna_no_respaldada_tras_santiago(despachar_a_crudo or "", localidad or "")
    if motivo_santiago:
        return motivo_santiago
    comuna_documental = _comuna_documental_inequivoca(despachar_a_crudo or "")
    if (
        comuna_documental and localidad
        and _texto_normalizado_sin_acentos(comuna_documental) != _texto_normalizado_sin_acentos(localidad)
        and not _comunas_territorialmente_compatibles(comuna_documental, localidad)
    ):
        return f"GEOCODIFICACION_CONTRADICE_COMUNA_DOCUMENTAL: {comuna_documental} != {localidad}"
    comuna_humana = _comuna_documental_inequivoca(comuna_confirmada_humano or "")
    if (
        comuna_humana and localidad
        and _texto_normalizado_sin_acentos(comuna_humana) != _texto_normalizado_sin_acentos(localidad)
        and not _comunas_territorialmente_compatibles(comuna_humana, localidad)
    ):
        return f"GEOCODIFICACION_CONTRADICE_COMUNA_DOCUMENTAL: {comuna_humana} != {localidad}"
    if _numero_direccion_incompatible(despachar_a_crudo or "", etiqueta_geocodificada or ""):
        return (
            "GEOCODIFICACION_NUMERO_INCOMPATIBLE: "
            f"{_numero_calle(despachar_a_crudo or '')} != {_numero_calle(etiqueta_geocodificada or '')}"
        )
    motivo = motivo_incoherencia_destino_documental(
        despachar_a_crudo=despachar_a_crudo or "",
        etiqueta_geocodificada=etiqueta_geocodificada or "",
        localidad=localidad or "", region=region or "",
    )
    if motivo:
        return motivo
    return motivo_punto_fuera_de_comuna_conocida(
        coordenadas, base_geografica_local, despachar_a_crudo=despachar_a_crudo or "",
        comunas=(despachar_a_crudo or "", comuna_confirmada_humano or "", comuna_territorial_conocida or ""),
    )


MOTIVO_FUERA_DE_COMUNA_CONOCIDA = "GEOCODIFICACION_FUERA_DE_COMUNA_CONOCIDA"


def motivo_punto_fuera_de_comuna_conocida(
    coordenadas: Coordenadas | None, base_geografica_local: "BaseGeograficaLocal | None", *,
    comunas: Iterable[str], despachar_a_crudo: str = "",
) -> str:
    """Casos reales HELSINSKI 5810 LA REINA (472096/472339/475603/483277/
    83277; el punto cae en Huechuraba) y VICUÑA MACKENNA 3451 SAN JOAQUIN
    (cae en Ñuñoa): el geocodificador devolvió un punto en otra comuna con
    la etiqueta de ciudad "Santiago", compatible con cualquier comuna de la
    RM, así que ninguna comparación de TEXTO lo detectaba.

    Para cada comuna conocida con certeza (nombrada inequívocamente en
    DESPACHAR A, confirmada por un humano o territorial conocida) se
    exige evidencia POSITIVA de incompatibilidad en la base territorial
    local: ninguna dirección de esa comuna a <=1 km del punto Y alguna
    dirección de OTRA comuna de la misma región a <=1 km. Un punto sin
    cobertura de ninguna comuna (zona rural, p. ej. AZA COLINA) o una comuna
    fuera de la base (fuera de la RM) no se rechaza. La etiqueta de ciudad
    "Santiago" nunca se usa como comuna de control."""
    if coordenadas is None or base_geografica_local is None:
        return ""
    cubre = getattr(base_geografica_local, "comuna_cubre_punto", None)
    revisadas: set[str] = set()
    for texto in comunas:
        comuna = _comuna_documental_inequivoca(texto or "")
        clave = _texto_normalizado_sin_acentos(comuna).upper()
        if not comuna or clave == "SANTIAGO" or clave in revisadas:
            continue
        revisadas.add(clave)
        # Sólo un punto que la base sitúa FUERA de la comuna (ninguna
        # dirección suya a <=1 km) es candidato a rechazo; dentro de ella, o
        # sin cobertura (comuna fuera de la base), la ruta no se toca.
        if cubre is None or cubre(comuna=comuna, latitud=coordenadas.latitud, longitud=coordenadas.longitud,
                                  radio_m=DISTANCIA_PUNTO_EN_COMUNA_M) is not False:
            continue
        # 1) La base conoce la dirección EXACTA en esa comuna (HOLANDA 2040,
        #    VICUÑA MACKENNA 3451): evidencia inequívoca; el rescate INE la
        #    toma en lugar del punto rechazado.
        exacta = _candidato_geocodificacion_desde_base_local(
            base_geografica_local, despachar_a_crudo, comuna_territorial_conocida=comuna,
        ) if despachar_a_crudo else None
        if exacta is not None and exacta.coordenadas is not None:
            return f"{MOTIVO_FUERA_DE_COMUNA_CONOCIDA}: {comuna} (dirección exacta en la base territorial)"
        # 2) Sin dirección exacta: sólo evidencia positiva de OTRA comuna.
        otra = _comuna_que_cubre_punto(cubre, coordenadas, excluir=comuna)
        if otra:
            return f"{MOTIVO_FUERA_DE_COMUNA_CONOCIDA}: {comuna} (punto en {otra})"
    return ""



def coordenada_de_destino_fuera_de_su_comuna(destino, base_geografica_local: "BaseGeograficaLocal | None") -> str:
    """Motivo si las coordenadas guardadas de un destino del catálogo caen,
    con evidencia positiva de la base territorial, fuera de su PROPIA comuna
    (caso real 77a085b2 HELSINSKI 5810 / LA REINA, confirmado con el punto
    del geocodificador en Conchalí); '' si son coherentes o no se puede
    afirmar. Un consumidor de coordenadas confirmadas debe abstenerse ante
    un motivo: nunca se elige otra coordenada en su lugar."""
    try:
        coordenadas = Coordenadas(longitud=float(destino.longitud), latitud=float(destino.latitud))
    except (TypeError, ValueError, AttributeError):
        return ""
    return motivo_punto_fuera_de_comuna_conocida(
        coordenadas, base_geografica_local, comunas=(str(getattr(destino, "comuna", "") or ""),),
        despachar_a_crudo=str(getattr(destino, "direccion", "") or ""),
    )

def _comuna_que_cubre_punto(cubre, coordenadas: Coordenadas, *, excluir: str) -> str:
    """Primera comuna de la misma región que `excluir` con alguna dirección
    a <=1 km del punto, o ''."""
    geografia = cargar_geografia("CL")
    propia = geografia.normalizar(excluir)
    if propia.estado != EstadoNormalizacion.EXACTA or propia.unidad is None:
        return ""
    region = geografia.parametros_geocodificacion(propia.unidad).codigo_contexto
    for unidad in geografia.unidades:
        if (unidad.nivel != propia.unidad.nivel or unidad.codigo == propia.unidad.codigo
                or geografia.parametros_geocodificacion(unidad).codigo_contexto != region):
            continue
        if cubre(comuna=unidad.nombre_canonico, latitud=coordenadas.latitud, longitud=coordenadas.longitud,
                 radio_m=DISTANCIA_PUNTO_EN_COMUNA_M) is True:
            return unidad.nombre_canonico
    return ""


def resolver_destino_entrega_validado(
    despachar_a_crudo: str | None,
    proveedor_geocodificacion: ProveedorRutas,
    *,
    contexto_territorial: str = "Chile",
    punto_gps_referencia: Coordenadas | None = None,
    radio_gps_km: float = 50.0,
    destinos_confirmados: Iterable[Destino] = (),
    proveedor_geocodificacion_fallback: ProveedorRutas | None = None,
    contexto_evidencia_b1: str = "",
    contexto_obra: str = "",
    comuna_territorial_conocida: str = "",
    comuna_confirmada_humano: str = "",
    base_geografica_local: "BaseGeograficaLocal | None" = None,
    _texto_operable: bool = False,
) -> ResultadoDestinoEntrega:
    """Bloque F (destinos degradados/absurdos) -- igual que
    `resolver_destino_entrega`, con una validación adicional: un resultado
    RESUELTO nunca se acepta sólo porque el proveedor respondió con
    confianza suficiente, se contrasta contra la evidencia documental
    disponible. Si el propio `despachar_a_crudo` menciona de forma
    INEQUÍVOCA (`_comuna_documental_inequivoca` -- exactamente una comuna
    real distinta identificada, nunca varias en conflicto; ver su
    docstring, caso real 472002 "GALVARINO 8501 QUILICURA") una comuna del
    catálogo territorial cerrado (345 comunas/16 regiones, sin fuzzy) que
    CONTRADICE la localidad devuelta por el geocodificador -- caso real
    460807: el documento dice "SAN BERNARDO" dos veces, sin ninguna otra
    comuna mencionada, el proveedor devolvió "Angol, La Araucanía" -- se
    rechaza (`REVISAR`/`GEOCODIFICACION_CONTRADICE_COMUNA_DOCUMENTAL`)
    ANTES de calcular ninguna ruta, en vez de calcularla y descartarla
    después. Coordenadas/confianza se conservan como evidencia técnica de
    auditoría; etiqueta/localidad/región del destino rechazado NUNCA se
    exponen -- nunca aceptar un destino degradado sólo porque hubo alguna
    respuesta. Sin mención inequívoca de comuna en el texto (ausente, o
    ambigua entre dos comunas reales), no hay evidencia documental segura
    con la que contradecir -- se acepta igual que antes (nunca fabrica
    evidencia donde no la hay, ni arriesga un falso rechazo por una
    ambigüedad léxica del propio catálogo territorial).

    P1.6 -- se resuelve sobre la lectura operable de DESPACHAR A (campos
    vecinos pegados en los bordes recortados, comuna OCR de la cola
    reparada; ver `atlas_core.rutas.direccion_operable`). Todas las guardas
    se aplican a esa lectura; el resultado conserva el texto documental
    original."""
    if not _texto_operable:
        from atlas_core.rutas.direccion_operable import direccion_operable

        original = str(despachar_a_crudo or "").strip()
        operable = direccion_operable(original)
        if operable and operable != original:
            resultado_operable = resolver_destino_entrega_validado(
                operable, proveedor_geocodificacion,
                contexto_territorial=contexto_territorial,
                punto_gps_referencia=punto_gps_referencia, radio_gps_km=radio_gps_km,
                destinos_confirmados=destinos_confirmados,
                proveedor_geocodificacion_fallback=proveedor_geocodificacion_fallback,
                contexto_evidencia_b1=contexto_evidencia_b1, contexto_obra=contexto_obra,
                comuna_territorial_conocida=comuna_territorial_conocida,
                comuna_confirmada_humano=comuna_confirmada_humano,
                base_geografica_local=base_geografica_local, _texto_operable=True,
            )
            return replace(resultado_operable, despachar_a_crudo=original)
    resultado = resolver_destino_entrega(
        despachar_a_crudo, proveedor_geocodificacion,
        contexto_territorial=contexto_territorial,
        punto_gps_referencia=punto_gps_referencia, radio_gps_km=radio_gps_km,
        destinos_confirmados=destinos_confirmados,
        proveedor_geocodificacion_fallback=proveedor_geocodificacion_fallback,
        contexto_evidencia_b1=contexto_evidencia_b1,
        contexto_obra=contexto_obra,
        comuna_territorial_conocida=comuna_territorial_conocida,
        base_geografica_local=base_geografica_local,
    )
    if resultado.estado != ESTADO_RESUELTO:
        return resultado
    # Señales de INCOHERENCIA con la dirección documental (comuna
    # inequívoca / comuna confirmada por un humano -- 464784 / número de
    # casa por orden de magnitud / calle materialmente distinta o
    # degradación a comuna -- 464170/464653/464746). Ver
    # `_motivo_incoherencia_destino_validado` -- un solo lugar, sin
    # arquitectura paralela.
    motivo_incoherencia = _motivo_incoherencia_destino_validado(
        despachar_a_crudo=despachar_a_crudo or "",
        localidad=resultado.localidad or "", region=resultado.region or "",
        etiqueta_geocodificada=resultado.etiqueta_geocodificada or "",
        comuna_confirmada_humano=comuna_confirmada_humano,
        coordenadas=resultado.coordenadas, base_geografica_local=base_geografica_local,
        comuna_territorial_conocida=comuna_territorial_conocida,
    )
    if not motivo_incoherencia:
        return precisar_comuna_tras_etiqueta_santiago(
            resultado, despachar_a_crudo=despachar_a_crudo or "",
            comuna_confirmada_humano=comuna_confirmada_humano, base_geografica_local=base_geografica_local,
        )
    # GEOGRAFÍA 3 -- el candidato del geocodificador es incoherente con la
    # dirección documental; ANTES de rechazar, se prueba el candidato de
    # la base territorial INE v3 (calle + número confirmados en el maestro,
    # un solo punto real, comuna canónica). Pasa por EXACTAMENTE las
    # mismas guardas de coherencia (si también fuera incoherente -- p. ej.
    # una comuna que el propio documento contradice -- se descarta y gana
    # el rechazo original) y por la validación de región chilena. Sólo
    # actúa donde el flujo YA iba a abstenerse: nunca perturba un destino
    # aceptado.
    ine = _candidato_geocodificacion_desde_base_local(
        base_geografica_local, despachar_a_crudo or "",
        comuna_territorial_conocida=(
            comuna_territorial_conocida
            or _comuna_documental_inequivoca(comuna_confirmada_humano or "")
            # VICUÑA MACKENNA 3451 SAN JOAQUIN SANTIAGO: la etiqueta de ciudad
            # final no es la comuna; la inequívoca del propio texto sí.
            or _comuna_documental_inequivoca(despachar_a_crudo or "")
        ),
    )
    if (
        ine is not None and ine.coordenadas is not None
        and (not ine.region or region_valida(ine.region))
        and not _motivo_incoherencia_destino_validado(
            despachar_a_crudo=despachar_a_crudo or "",
            localidad=ine.localidad or "", region=ine.region or "",
            etiqueta_geocodificada=ine.etiqueta or "",
            comuna_confirmada_humano=comuna_confirmada_humano,
            coordenadas=ine.coordenadas, base_geografica_local=base_geografica_local,
            comuna_territorial_conocida=comuna_territorial_conocida,
        )
    ):
        return ResultadoDestinoEntrega(
            despachar_a_crudo=resultado.despachar_a_crudo,
            coordenadas=ine.coordenadas,
            etiqueta_geocodificada=_etiqueta_geocodificada_o_texto_documental(
                etiqueta=ine.etiqueta, texto_documental=despachar_a_crudo or "",
            ),
            confianza=ine.confianza,
            estado=ESTADO_RESUELTO,
            motivo="",
            localidad=ine.localidad, region=ine.region,
            codigo_pais=ine.codigo_pais, codigo_unidad=ine.codigo_unidad,
            codigo_contexto=ine.codigo_contexto,
            metodo_confirmacion="BASE_LOCAL_INE",
        )
    return ResultadoDestinoEntrega(
        despachar_a_crudo=resultado.despachar_a_crudo,
        coordenadas=resultado.coordenadas,
        etiqueta_geocodificada="",
        confianza=resultado.confianza,
        estado=ESTADO_REVISAR,
        motivo=motivo_incoherencia,
        localidad="", region="",
        metodo_confirmacion=resultado.metodo_confirmacion,
    )


CAMPOS_RESULTADO_RUTA_ENTREGA = (
    "planta_origen_id", "planta_origen_nombre",
    "despachar_a_crudo", "direccion_entrega_geocodificada",
    "localidad_entrega", "region_entrega",
    "longitud_entrega", "latitud_entrega", "confianza_geocodificacion",
    "distancia_km", "duracion_min",
    "proveedor_ruta", "estado_ruta", "motivo_ruta",
    "origen_determinado_por", "evidencia_origen",
    "metodo_confirmacion_destino",
)


@dataclass(frozen=True)
class ResultadoRutaEntrega:
    """Resultado de una ruta PLANTA ORIGEN -> DESPACHAR A (Bloque E1).

    Deliberadamente sin campos de `destino_id`/`destino_nombre` de
    catálogo: la entrega no es (todavía) una entidad de catálogo, es un
    punto geocodificado en vivo a partir del propio documento -- ver
    Fase E del bloque E1 (propuesta de modelo `destino_entrega`, no
    implementada). Sin caché propia por el mismo motivo (no hay una
    clave de catálogo estable que cachear contra ella todavía).
    """

    planta_origen_id: str = ""
    planta_origen_nombre: str = ""
    despachar_a_crudo: str = ""
    direccion_entrega_geocodificada: str = ""
    localidad_entrega: str = ""
    region_entrega: str = ""
    # Bloque G1-C -- identidad territorial por CÓDIGO (ver
    # atlas_core.geografia.ContextoGeocodificacion), no sólo el texto de
    # localidad/región de arriba (que conserva su semántica legacy sin
    # cambios). Permite que `invalidar_derivados_ruta` y cualquier
    # comparación futura usen identidad territorial real -- un alias o
    # variante de mayúsculas/tildes que resuelve al MISMO código nunca
    # debe leerse como un cambio; un código distinto sí. Vacíos cuando la
    # geografía del país no pudo resolver una unidad EXACTA (mismo
    # criterio conservador que ya usa `_contexto_geografico_desde_texto`).
    codigo_pais: str = ""
    codigo_unidad: str = ""
    codigo_contexto: str = ""
    longitud_entrega: str = ""
    latitud_entrega: str = ""
    confianza_geocodificacion: str = ""
    distancia_km: str = ""
    duracion_min: str = ""
    proveedor_ruta: str = ""
    estado_ruta: str = ""
    motivo_ruta: str = ""
    origen_determinado_por: str = ""
    evidencia_origen: str = ""
    metodo_confirmacion_destino: str = ""

    def a_dict(self) -> dict[str, str]:
        return asdict(self)


def _reintentar_ruta_sin_acceso_vial_con_destino_confirmado(
    *,
    ruta: "ResultadoRuta",
    entrega: ResultadoDestinoEntrega,
    coordenada_origen: Coordenadas,
    proveedor_rutas: ProveedorRutas,
    perfil: str,
    despachar_a_crudo: str,
    destinos_confirmados: Iterable[Destino],
    proveedor_geocodificacion_fallback: ProveedorRutas | None = None,
    contexto_evidencia_b1: str = "",
) -> tuple["ResultadoRuta", ResultadoDestinoEntrega]:
    """Bloque RESOLUCIÓN R16 -- Parte F (`SIN_ACCESO_VIAL`): investigado
    contra 3 casos reales (472044/472073/472163) -- el punto que ORS
    rechaza casi nunca es "la calle no existe": el geocodificador no
    encontró coincidencia a nivel de calle y devolvió sólo un centroide
    de comuna (confianza baja, sin número de calle), que efectivamente
    puede caer sin ningún acceso vial cercano. Si existe un destino ya
    CONFIRMADO (evidencia humana o externa previa -- nunca un candidato
    nuevo, nunca inventado aquí) cuya dirección coincide LITERALMENTE con
    el texto documental (mismo criterio exacto que Vía A,
    `_destino_confirmado_coincide_texto`) y cuyas coordenadas son
    DISTINTAS del centroide que falló, se reintenta el ruteo desde ese
    punto ya confirmado. Si el reintento también falla, o no hay ningún
    destino confirmado que coincida, `SIN_ACCESO_VIAL` se conserva con su
    causa explícita -- nunca se inventa un snap vial ni una coordenada."""
    if ruta.estado != EstadoRuta.SIN_ACCESO_VIAL or entrega.coordenadas is None:
        return ruta, entrega
    texto = str(despachar_a_crudo or "")
    for destino in destinos_confirmados:
        if destino.estado_calidad != "CONFIRMADO" or destino.estado_vigencia != "ACTIVO":
            continue
        if destino.latitud is None or destino.longitud is None:
            continue
        if not _destino_confirmado_coincide_texto(destino, texto):
            continue
        coordenada_confirmada = Coordenadas(destino.longitud, destino.latitud)
        if distancia_km_haversine(coordenada_confirmada, entrega.coordenadas) <= MARGEN_MISMO_LUGAR_KM:
            continue  # mismo punto que ya falló -- no aporta evidencia nueva
        ruta_reintentada = proveedor_rutas.calcular_ruta(coordenada_origen, coordenada_confirmada, perfil)
        if ruta_reintentada.estado == EstadoRuta.RUTA_CALCULADA:
            entrega_actualizada = replace(
                entrega,
                coordenadas=coordenada_confirmada,
                etiqueta_geocodificada=destino.direccion or entrega.etiqueta_geocodificada,
                localidad=destino.comuna or entrega.localidad,
                region=destino.region or entrega.region,
                metodo_confirmacion="CATALOGO_CONFIRMADO_SIN_ACCESO_VIAL",
            )
            return ruta_reintentada, entrega_actualizada
    # Bloque CATCH-UP LOGÍSTICO -- caso real 472073 (PDTE. RIESCO 5903 LAS
    # CONDES): un destino ya CONFIRMADO puede traer comuna/región propias
    # pero SIN coordenadas (Bloque CONFIRMACIÓN D2 -- se confirmó sin que
    # la ruta llegara a calcularse) -- el bucle de arriba nunca puede
    # usarlo (exige `latitud`/`longitud` ya presentes). Mismo mecanismo
    # que ya resolvió 472037 (Vía C, mismas reglas de corroboración
    # -- catálogo confirmado con comuna, o evidencia B1 ya persistida) --
    # reutilizado aquí, nunca una ruta paralela nueva.
    if proveedor_geocodificacion_fallback is not None:
        fallback = resolver_destino_con_fallback_estructurado(
            texto, proveedor_fallback=proveedor_geocodificacion_fallback,
            destinos_confirmados=destinos_confirmados, contexto_evidencia_b1=contexto_evidencia_b1,
        )
        if (
            fallback.resuelto and fallback.candidato is not None
            and distancia_km_haversine(fallback.candidato.coordenadas, entrega.coordenadas) > MARGEN_MISMO_LUGAR_KM
        ):
            ruta_reintentada = proveedor_rutas.calcular_ruta(
                coordenada_origen, fallback.candidato.coordenadas, perfil,
            )
            if ruta_reintentada.estado == EstadoRuta.RUTA_CALCULADA:
                entrega_actualizada = replace(
                    entrega,
                    coordenadas=fallback.candidato.coordenadas,
                    etiqueta_geocodificada=_etiqueta_geocodificada_o_texto_documental(
                        etiqueta=fallback.candidato.etiqueta, texto_documental=texto,
                    ),
                    localidad=fallback.candidato.localidad or entrega.localidad,
                    region=fallback.candidato.region or entrega.region,
                    metodo_confirmacion="FALLBACK_ESTRUCTURADO_SIN_ACCESO_VIAL",
                )
                return ruta_reintentada, entrega_actualizada
    return ruta, entrega


def calcular_ruta_con_planta_conocida(
    *,
    planta: Planta,
    despachar_a_crudo: str,
    proveedor_rutas: ProveedorRutas,
    origen_determinado_por: str = "TELEMETRIA_GPS",
    evidencia_origen: str = "",
    perfil: str = "driving-hgv",
    punto_gps_destino: Coordenadas | None = None,
    radio_gps_destino_km: float = 50.0,
    destinos_confirmados: Iterable[Destino] = (),
    proveedor_geocodificacion_fallback: ProveedorRutas | None = None,
    contexto_evidencia_b1: str = "",
    contexto_obra: str = "",
    comuna_territorial_conocida: str = "",
    comuna_confirmada_humano: str = "",
    base_geografica_local: "BaseGeograficaLocal | None" = None,
    destinos_relacion_confirmada: Iterable[Destino] = (),
    plantas_conocidas: Iterable[Planta] = (),
) -> ResultadoRutaEntrega:
    """Bloque OPERACIÓN REAL R1 -- calcula PLANTA ORIGEN -> DESPACHAR A
    cuando la planta YA se conoce con certeza (p. ej. confirmada por GPS)
    y no hace falta -- ni conviene -- volver a derivarla documentalmente
    (`resolver_planta_origen` no sirve aquí: el encabezado de la guía
    siempre menciona la misma planta matriz, sin importar desde cuál
    despachó realmente el camión -- ver `calcular_ruta_entrega_para_viaje`,
    que SÍ deriva la planta, para el camino normal donde no hay
    corroboración GPS todavía). Reutiliza exactamente la misma lógica de
    geocodificación/ORS que `calcular_ruta_entrega_para_viaje` -- solo se
    salta el paso de resolución de origen."""
    coordenada_origen = coordenada_ruteo_planta(planta)
    if coordenada_origen is None:
        return ResultadoRutaEntrega(
            planta_origen_id=planta.planta_id, planta_origen_nombre=planta.nombre,
            estado_ruta=EstadoRuta.ORIGEN_NO_DETERMINADO.value,
            motivo_ruta="PLANTA_SIN_COORDENADAS_EN_CATALOGO",
            origen_determinado_por=origen_determinado_por, evidencia_origen=evidencia_origen,
        )

    # Misma autoridad canónica que `calcular_ruta_entrega_para_viaje`: un
    # reintento con planta conocida no vuelve a geocodificar un DESPACHAR A
    # cuya coordenada ya está confirmada en catálogo (dirección o alias).
    entrega = _entrega_desde_conocimiento_confirmado(
        despachar_a_crudo, destinos_confirmados, destinos_relacion_confirmada,
        plantas_conocidas, comuna_confirmada_humano=comuna_confirmada_humano,
        planta_origen_id=planta.planta_id,
    )
    if entrega is None:
        entrega = resolver_destino_entrega_validado(
            despachar_a_crudo, proveedor_rutas,
            punto_gps_referencia=punto_gps_destino, radio_gps_km=radio_gps_destino_km,
            destinos_confirmados=destinos_confirmados,
            proveedor_geocodificacion_fallback=proveedor_geocodificacion_fallback,
            contexto_evidencia_b1=contexto_evidencia_b1,
            contexto_obra=contexto_obra,
            comuna_territorial_conocida=comuna_territorial_conocida,
            comuna_confirmada_humano=comuna_confirmada_humano,
            base_geografica_local=base_geografica_local,
        )
    if entrega.estado != ESTADO_RESUELTO:
        # Bloque F (destinos degradados/absurdos): un destino RECHAZADO
        # (confianza insuficiente, ambiguo, etc.) nunca debe exponerse como
        # si fuera el destino operacional -- antes de este fix,
        # `direccion_entrega_geocodificada`/`localidad`/`region` seguían
        # llevando la etiqueta descartada (p. ej. "Chile" a confianza 0.1)
        # hasta la columna que Desktop muestra como "Destino operacional".
        # Las coordenadas/confianza SÍ se conservan -- son evidencia técnica
        # de auditoría (Fase J), nunca "el destino", y `motivo_ruta` ya
        # explica por qué se descartó.
        return ResultadoRutaEntrega(
            planta_origen_id=planta.planta_id, planta_origen_nombre=planta.nombre,
            despachar_a_crudo=entrega.despachar_a_crudo,
            longitud_entrega=str(entrega.coordenadas.longitud) if entrega.coordenadas else "",
            latitud_entrega=str(entrega.coordenadas.latitud) if entrega.coordenadas else "",
            confianza_geocodificacion=str(entrega.confianza) if entrega.confianza is not None else "",
            estado_ruta=EstadoRuta.REQUIERE_REVISION.value, motivo_ruta=entrega.motivo,
            origen_determinado_por=origen_determinado_por, evidencia_origen=evidencia_origen,
            metodo_confirmacion_destino=entrega.metodo_confirmacion,
        )

    ruta = proveedor_rutas.calcular_ruta(
        coordenada_origen, entrega.coordenadas, perfil
    )
    ruta, entrega = _reintentar_ruta_sin_acceso_vial_con_destino_confirmado(
        ruta=ruta, entrega=entrega, coordenada_origen=coordenada_origen,
        proveedor_rutas=proveedor_rutas, perfil=perfil,
        despachar_a_crudo=despachar_a_crudo, destinos_confirmados=destinos_confirmados,
        proveedor_geocodificacion_fallback=proveedor_geocodificacion_fallback,
        contexto_evidencia_b1=contexto_evidencia_b1,
    )
    if ruta.estado != EstadoRuta.RUTA_CALCULADA:
        return ResultadoRutaEntrega(
            planta_origen_id=planta.planta_id, planta_origen_nombre=planta.nombre,
            despachar_a_crudo=entrega.despachar_a_crudo,
            direccion_entrega_geocodificada=entrega.etiqueta_geocodificada,
            localidad_entrega=entrega.localidad, region_entrega=entrega.region,
            codigo_pais=entrega.codigo_pais, codigo_unidad=entrega.codigo_unidad,
            codigo_contexto=entrega.codigo_contexto,
            longitud_entrega=str(entrega.coordenadas.longitud),
            latitud_entrega=str(entrega.coordenadas.latitud),
            confianza_geocodificacion=str(entrega.confianza) if entrega.confianza is not None else "",
            estado_ruta=ruta.estado.value, motivo_ruta=ruta.motivo,
            origen_determinado_por=origen_determinado_por, evidencia_origen=evidencia_origen,
            metodo_confirmacion_destino=entrega.metodo_confirmacion,
        )
    return ResultadoRutaEntrega(
        planta_origen_id=planta.planta_id, planta_origen_nombre=planta.nombre,
        despachar_a_crudo=entrega.despachar_a_crudo,
        direccion_entrega_geocodificada=entrega.etiqueta_geocodificada,
        localidad_entrega=entrega.localidad, region_entrega=entrega.region,
        codigo_pais=entrega.codigo_pais, codigo_unidad=entrega.codigo_unidad,
        codigo_contexto=entrega.codigo_contexto,
        longitud_entrega=str(entrega.coordenadas.longitud),
        latitud_entrega=str(entrega.coordenadas.latitud),
        confianza_geocodificacion=str(entrega.confianza) if entrega.confianza is not None else "",
        distancia_km=str(ruta.distancia_km), duracion_min=str(ruta.duracion_estimada_min),
        proveedor_ruta=proveedor_rutas.nombre,
        estado_ruta=ruta.estado.value, motivo_ruta="",
        origen_determinado_por=origen_determinado_por, evidencia_origen=evidencia_origen,
        metodo_confirmacion_destino=entrega.metodo_confirmacion,
    )


@dataclass(frozen=True)
class PlanImpactoCoordenadaCanonica:
    """Alcance demostrable de una coordenada canónica sobre un lote."""

    destino_id: str
    guias: tuple[str, ...]


def _destino_con_coordenada_canonica_para(
    despachar_a_crudo: str, destinos: Iterable[Destino],
) -> Destino | None:
    """Devuelve una única autoridad canónica por dirección o alias exacto."""
    clave_documental = normalizar_nombre_destino(despachar_a_crudo)
    if not clave_documental:
        return None
    candidatos = []
    for destino in destinos:
        if (
            destino.estado_calidad != EstadoCalidadDestino.CONFIRMADO.value
            or destino.estado_vigencia != EstadoVigenciaDestino.ACTIVO.value
            or destino.fuente not in (
                FUENTE_COORDENADA_CANONICA_CONFIRMADA,
                FUENTE_COORDENADA_CANONICA_EVIDENCIA_FUERTE,
            )
            or destino.latitud is None
            or destino.longitud is None
        ):
            continue
        claves_destino = {
            normalizar_nombre_destino(texto)
            for texto in (destino.direccion, *destino.aliases)
            if texto
        }
        if clave_documental not in claves_destino:
            continue
        # Defensa para objetos creados fuera del lector estricto del catálogo.
        try:
            latitud, longitud = float(destino.latitud), float(destino.longitud)
        except (TypeError, ValueError):
            continue
        if -90 <= latitud <= 90 and -180 <= longitud <= 180:
            candidatos.append(destino)
    return candidatos[0] if len(candidatos) == 1 else None


METODO_RELACION_OBRA_DESTINO_CONFIRMADA = "RELACION_OBRA_DESTINO_CONFIRMADA"


def destino_por_relacion_confirmada(
    despachar_a_crudo: str, destinos_relacion: Iterable[Destino],
) -> Destino | None:
    """Caso real 475176 -- catálogo primero, antes de geocodificar.

    `destinos_relacion` son los destinos con relación obra->destino
    CONFIRMADA (`CatalogoObrasDestinos.listar_destinos_confirmados_para_
    obra`) de la obra ya identificada en el documento. Si el DESPACHAR A
    corresponde a EXACTAMENTE UNO de ellos sólo gracias al ruido OCR que
    el criterio estricto de siempre tolera (`direccion_confirmada_coincide`:
    O->0, B->8, un token con typo -- con anclas numéricas y la comuna
    confirmada), y ese destino ya trae coordenadas propias, ese
    conocimiento resuelve el punto sin consultar ningún geocodificador
    (mismo criterio que la re-anclaje posterior de `revalidar_ruta_con_
    destino_confirmado_en_catalogo_sin_ocr`, ahora en el primer pase).

    Se abstiene (devuelve `None` y el pipeline normal continúa) ante:
    calle confirmada literal en el texto o ruido sólo en el maestro (no hay
    ruido documental que corregir),
    ninguna coincidencia (posible cambio real de destino: la revalidación
    lo marca como contradicción, nunca se oculta), dos o más coincidencias
    (ambigüedad: nunca "el primero"), destino sin coordenadas, texto
    canónico degradado, o una comuna documental explícita incompatible con
    la del destino confirmado (contradicción documental real)."""
    texto_documental = normalizar_nombre_destino(despachar_a_crudo)
    if not texto_documental:
        return None
    coincidentes = []
    for destino in destinos_relacion:
        if destino.estado_vigencia != EstadoVigenciaDestino.ACTIVO.value:
            continue
        if texto_destino_degradado(destino.direccion or ""):
            continue
        calle = normalizar_nombre_destino(calle_de_direccion_catalogo(destino.direccion))
        if calle and direccion_confirmada_coincide(calle, texto_documental, comuna_confirmada=destino.comuna):
            coincidentes.append(destino)
    # La misma dirección confirmada dos veces con otro formato es una sola.
    coincidentes = consolidar_destinos_equivalentes(coincidentes)
    # Sin numeración en la calle confirmada (sólo comuna, camino largo,
    # fundo) la coincidencia no identifica un punto: decide el pipeline.
    if len(coincidentes) == 1 and not re.search(
        r"\d", calle_de_direccion_catalogo(coincidentes[0].direccion),
    ):
        return None
    if len(coincidentes) != 1:
        return None
    destino = coincidentes[0]
    # Un DESPACHAR A que ya trae la calle confirmada literal no está
    # corrupto: el geocodificador (y su caché) lo resuelven igual que a
    # todas las guías históricas hacia ese lugar, y cambiar aquí de fuente
    # de coordenada alteraría los km frente al historial. La relación sólo
    # gana cuando la coincidencia existe gracias al ruido OCR tolerado --
    # justo cuando el texto corrupto llegaría al geocodificador.
    calle_confirmada = calle_de_direccion_catalogo(destino.direccion)
    if normalizar_nombre_destino(calle_confirmada) in texto_documental:
        return None
    # Si el ruido está en el maestro ("O1148", "73O") y no en el documento,
    # el DESPACHAR A es el texto sano: no hay nada que corregir con el
    # catálogo, y su etiqueta expondría la numeración corrupta.
    if numeracion_con_ruido_ocr(calle_confirmada):
        return None
    try:
        latitud, longitud = float(destino.latitud), float(destino.longitud)
    except (TypeError, ValueError):
        return None
    if not (-90 <= latitud <= 90 and -180 <= longitud <= 180):
        return None
    # Cualquier comuna explícita incompatible con la confirmada es una
    # posible contradicción documental real: nunca se oculta.
    if destino.comuna and any(
        not _comunas_territorialmente_compatibles(comuna, destino.comuna)
        for comuna in _comunas_explicitas(despachar_a_crudo)
    ):
        return None
    return destino


METODO_PLANTA_CONOCIDA_CATALOGO = "PLANTA_CONOCIDA_CATALOGO"


def _planta_confirmada_vigente(planta: Planta) -> bool:
    return (
        str(planta.estado_calidad).upper() in {"CONFIRMADA", "CONFIRMADO", "CONFIRMADO_DOCUMENTAL"}
        and str(planta.estado_vigencia).upper() in {"ACTIVA", "ACTIVO"}
    )


def planta_conocida_como_destino(
    despachar_a_crudo: str,
    plantas: Iterable[Planta],
    *,
    comuna_confirmada_humano: str = "",
    planta_origen_id: str = "",
) -> Planta | None:
    """Caso real 488392 -- el DESPACHAR A es una planta YA conocida.

    "PARAMERICANA NORTE 1850O SANTIAGO COLINA" es AZA COLINA, registrada
    y confirmada en el catálogo de plantas como "AV. PDTE. EDUARDO FREI
    MONTALVA 18500, COLINA", con un punto de ruteo validado con GPS real.
    El geocodificador no puede ubicar esa escritura (sólo devuelve el
    centro de Colina, a ~18 km del recinto), así que el reconocimiento del
    destino no puede depender de él.

    Usa la misma corroboración conservadora que los destinos confirmados
    (`direccion_confirmada_coincide`: número exacto o con O/B de OCR que
    equivale exactamente, un solo carácter distinto en un token largo) más
    el nombre oficial/de uso común de la vía (`variantes_nombre_via`). Por
    no pasar por el geocodificador, exige SIEMPRE la comuna de la planta
    como palabra completa en el texto documental o confirmada por un
    humano para esta guía.

    Se abstiene (`None`) ante: texto degradado, ninguna o varias plantas
    coincidentes, una comuna explícita incompatible, planta sin punto de
    ruteo, o la propia planta de origen (un despacho hacia su mismo origen
    revela un origen o destino equivocado; decide el pipeline normal)."""
    texto_documental = normalizar_nombre_destino(despachar_a_crudo)
    if not texto_documental or texto_destino_degradado(despachar_a_crudo):
        return None
    comuna_humana = normalizar_nombre_destino(comuna_confirmada_humano)
    texto_comparable = f"{texto_documental} {comuna_humana}".strip()
    coincidentes: dict[str, Planta] = {}
    for planta in plantas:
        if not _planta_confirmada_vigente(planta) or coordenada_ruteo_planta(planta) is None:
            continue
        calle = normalizar_nombre_destino(calle_de_direccion_catalogo(planta.direccion))
        comuna = normalizar_nombre_destino(planta.comuna)
        if not calle or not comuna or not re.search(r"\d", calle):
            continue
        if not re.search(rf"(?<![A-Z0-9]){re.escape(comuna)}(?![A-Z0-9])", texto_comparable):
            continue
        if any(
            direccion_confirmada_coincide(variante, texto_comparable, comuna_confirmada=planta.comuna)
            for variante in (calle, *variantes_nombre_via(calle))
        ):
            coincidentes[planta.planta_id] = planta
    if len(coincidentes) != 1:
        return None
    planta = next(iter(coincidentes.values()))
    if planta_origen_id and planta.planta_id == planta_origen_id:
        return None
    if any(
        not _comunas_territorialmente_compatibles(comuna, planta.comuna)
        for comuna in _comunas_explicitas(despachar_a_crudo)
    ):
        return None
    return planta


def _entrega_desde_conocimiento_confirmado(
    despachar_a_crudo: str,
    destinos_confirmados: Iterable[Destino],
    destinos_relacion_confirmada: Iterable[Destino],
    plantas_conocidas: Iterable[Planta] = (),
    *,
    comuna_confirmada_humano: str = "",
    planta_origen_id: str = "",
) -> ResultadoDestinoEntrega | None:
    """Autoridad interna previa al geocodificador: primero la coordenada
    canónica por dirección/alias exacto; luego la relación obra->destino
    confirmada (`destino_por_relacion_confirmada`); luego una planta
    confirmada del catálogo (`planta_conocida_como_destino`), con su punto
    de ruteo. `despachar_a_crudo` se conserva siempre como evidencia
    documental. Reconocer el destino es independiente de que el proveedor
    de rutas esté disponible: la ruta se calcula después."""
    from atlas_core.rutas.direccion_operable import direccion_operable

    # P1.6 -- el catálogo se consulta con la lectura operable (sin campos
    # pegados, comuna OCR reparada); el resultado conserva el texto original.
    operable = direccion_operable(despachar_a_crudo) or despachar_a_crudo
    metodo = "COORDENADA_CANONICA_CATALOGO"
    destino = _destino_con_coordenada_canonica_para(operable, destinos_confirmados)
    if destino is None:
        metodo = METODO_RELACION_OBRA_DESTINO_CONFIRMADA
        destino = destino_por_relacion_confirmada(operable, destinos_relacion_confirmada)
    if destino is None:
        planta = planta_conocida_como_destino(
            operable, plantas_conocidas,
            comuna_confirmada_humano=comuna_confirmada_humano, planta_origen_id=planta_origen_id,
        )
        coordenada = coordenada_ruteo_planta(planta) if planta is not None else None
        if coordenada is None:
            return None
        # Identidad territorial con la misma geografía oficial que usa el
        # resto del dataset ("Colina", "Metropolitana", código 13301).
        geografia = cargar_geografia("CL")
        normalizada = geografia.normalizar(planta.comuna)
        unidad = normalizada.unidad if normalizada.estado == EstadoNormalizacion.EXACTA else None
        contexto = geografia.parametros_geocodificacion(unidad) if unidad is not None else None
        return ResultadoDestinoEntrega(
            despachar_a_crudo=despachar_a_crudo, coordenadas=coordenada,
            etiqueta_geocodificada=f"{planta.direccion}, {planta.comuna}", confianza=1.0,
            estado=ESTADO_RESUELTO,
            localidad=contexto.nombre_unidad if contexto is not None else planta.comuna,
            region=contexto.nombre_contexto if contexto is not None else planta.region,
            codigo_pais=contexto.codigo_pais if contexto is not None else "",
            codigo_unidad=contexto.codigo_unidad if contexto is not None else "",
            codigo_contexto=contexto.codigo_contexto if contexto is not None else "",
            metodo_confirmacion=METODO_PLANTA_CONOCIDA_CATALOGO,
        )
    return ResultadoDestinoEntrega(
        despachar_a_crudo=despachar_a_crudo,
        coordenadas=Coordenadas(longitud=float(destino.longitud), latitud=float(destino.latitud)),
        etiqueta_geocodificada=destino.direccion, confianza=1.0, estado=ESTADO_RESUELTO,
        localidad=destino.comuna, region=destino.region, metodo_confirmacion=metodo,
    )


def plan_impacto_coordenada_canonica(
    *, destino: Destino, filas: Iterable[dict[str, Any]],
) -> PlanImpactoCoordenadaCanonica:
    """Identifica el subconjunto que se puede revalidar sin reconciliar todo."""
    guias: list[str] = []
    clave = normalizar_nombre_destino(destino.direccion)
    for fila in filas:
        texto = str(fila.get("despachar_a_crudo", ""))
        if normalizar_nombre_destino(texto) != clave:
            continue
        guia = str(fila.get("numero_guia") or fila.get("guia") or "").strip()
        if guia:
            guias.append(guia)
    return PlanImpactoCoordenadaCanonica(
        destino_id=destino.destino_id,
        guias=tuple(dict.fromkeys(guias)),
    )


def revalidar_coordenada_canonica_focal(
    *, destino: Destino, filas: Iterable[dict[str, Any]],
    revalidador: Callable[[dict[str, Any]], Any],
) -> tuple[PlanImpactoCoordenadaCanonica, tuple[Any, ...]]:
    """Ejecuta sólo las filas del PlanImpacto; el llamador controla escritura."""
    filas = tuple(filas)
    plan = plan_impacto_coordenada_canonica(destino=destino, filas=filas)
    afectadas = set(plan.guias)
    resultados = tuple(
        revalidador(fila)
        for fila in filas
        if str(fila.get("numero_guia") or fila.get("guia") or "").strip() in afectadas
    )
    return plan, resultados


def calcular_ruta_entrega_para_viaje(
    *,
    despachar_a_crudo: str,
    patente: str | None,
    instante_salida: datetime | None,
    plantas: Iterable[Planta],
    proveedor_posicion: ProveedorPosicionVehiculo | None,
    proveedor_rutas: ProveedorRutas,
    textos_documento: Iterable[str] | None = None,
    perfil: str = "driving-hgv",
    radio_geocerca_km: float = RADIO_GEOCERCA_KM_PREDETERMINADO,
    punto_gps_destino: Coordenadas | None = None,
    radio_gps_destino_km: float = 50.0,
    destinos_confirmados: Iterable[Destino] = (),
    proveedor_geocodificacion_fallback: ProveedorRutas | None = None,
    codigo_planta_mobile: str | None = None,
    categoria_documento: str | None = None,
    base_geografica_local: "BaseGeograficaLocal | None" = None,
    destinos_relacion_confirmada: Iterable[Destino] = (),
) -> ResultadoRutaEntrega:
    """Orquesta PLANTA ORIGEN -> DESPACHAR A (Bloque E1). Nunca usa
    `DIRECCION`/`COMUNA`/`COD DESTINATARIO` del cliente como destino de
    ruta -- ver regla de negocio en el docstring del módulo. Un fallo en
    cualquier paso deja campos vacíos y un estado/motivo explicativo --
    nunca lanza, nunca inventa, nunca elige el candidato más cercano a
    una planta AZA.

    `punto_gps_destino` (Bloque TELEMETRÍA T1, opcional): punto final real
    de un recorrido GPS -- quien llama decide cómo obtenerlo (este módulo
    nunca golpea un proveedor de telemetría directamente, ver límites
    multiempresa). Si se entrega, ayuda a descartar candidatos de
    geocodificación territorialmente incompatibles ante ambigüedad (ver
    `resolver_destino_entrega`).

    `proveedor_geocodificacion_fallback` (Bloque GEOGRAFÍA 2A, opcional):
    geocodificador de RESPALDO gratuito (Nominatim/OSM, sin credencial) --
    se consulta SÓLO cuando el principal deja la dirección sin resolver
    (0 candidatos, confianza insuficiente, o ambigüedad que ninguna otra
    vía desambiguó), y su candidato pasa por los MISMOS gates territoriales
    /de número/de confianza (ver `resolver_destino_entrega`). Sin él,
    comportamiento idéntico a antes de este bloque."""
    # Import perezoso: evita un ciclo de import a nivel de módulo con
    # enriquecimiento_viaje (que a su vez importa este módulo de forma
    # perezosa dentro de `calcular_ruta_para_viaje` -- ver Bloque D2).
    from atlas_core.rutas.enriquecimiento_viaje import resolver_planta_origen

    plantas = list(plantas)
    destinos_confirmados = tuple(destinos_confirmados)

    planta, motivo_origen, determinado_por, evidencia_origen = resolver_planta_origen(
        patente=patente, instante_salida=instante_salida,
        proveedor_posicion=proveedor_posicion, plantas=plantas,
        textos_documento=textos_documento, radio_km=radio_geocerca_km,
        codigo_planta_mobile=codigo_planta_mobile, categoria_documento=categoria_documento,
        destino_texto=despachar_a_crudo,
    )
    if planta is None:
        return ResultadoRutaEntrega(
            estado_ruta=EstadoRuta.ORIGEN_NO_DETERMINADO.value, motivo_ruta=motivo_origen,
        )
    coordenada_origen = coordenada_ruteo_planta(planta)
    if coordenada_origen is None:
        return ResultadoRutaEntrega(
            estado_ruta=EstadoRuta.ORIGEN_NO_DETERMINADO.value,
            motivo_ruta="PLANTA_SIN_COORDENADAS_EN_CATALOGO",
        )

    # La coordenada canónica confirmada tiene autoridad sólo para el mismo
    # DESPACHAR A exacto; antecede al geocoder y nunca eleva destinos pendientes.
    # Caso real 475176: luego, la relación obra->destino confirmada de la
    # obra ya identificada (ver `destino_por_relacion_confirmada`).
    entrega = _entrega_desde_conocimiento_confirmado(
        despachar_a_crudo, destinos_confirmados, destinos_relacion_confirmada,
        plantas, planta_origen_id=planta.planta_id,
    )
    if entrega is None:
        entrega = resolver_destino_entrega_validado(
            despachar_a_crudo, proveedor_rutas,
            punto_gps_referencia=punto_gps_destino, radio_gps_km=radio_gps_destino_km,
            destinos_confirmados=destinos_confirmados,
            proveedor_geocodificacion_fallback=proveedor_geocodificacion_fallback,
            base_geografica_local=base_geografica_local,
        )
    if entrega.estado != ESTADO_RESUELTO:
        # Bloque F: coordenadas/confianza SÍ se conservan (evidencia
        # técnica de auditoría, Fase J -- `motivo_ruta` ya explica por qué
        # se descartó), pero la ETIQUETA/localidad/región de un destino
        # RECHAZADO nunca se expone como si fuera el destino operacional --
        # ver `calcular_ruta_con_planta_conocida` (mismo criterio, casos
        # reales 460807/472008: "Angol"/"Chile" a confianza insuficiente o
        # contradiciendo la comuna documental seguían llegando a Desktop).
        return ResultadoRutaEntrega(
            planta_origen_id=planta.planta_id, planta_origen_nombre=planta.nombre,
            despachar_a_crudo=entrega.despachar_a_crudo,
            longitud_entrega=str(entrega.coordenadas.longitud) if entrega.coordenadas else "",
            latitud_entrega=str(entrega.coordenadas.latitud) if entrega.coordenadas else "",
            confianza_geocodificacion=str(entrega.confianza) if entrega.confianza is not None else "",
            estado_ruta=EstadoRuta.REQUIERE_REVISION.value, motivo_ruta=entrega.motivo,
            origen_determinado_por=determinado_por, evidencia_origen=evidencia_origen,
            metodo_confirmacion_destino=entrega.metodo_confirmacion,
        )

    ruta = proveedor_rutas.calcular_ruta(
        coordenada_origen, entrega.coordenadas, perfil
    )
    ruta, entrega = _reintentar_ruta_sin_acceso_vial_con_destino_confirmado(
        ruta=ruta, entrega=entrega, coordenada_origen=coordenada_origen,
        proveedor_rutas=proveedor_rutas, perfil=perfil,
        despachar_a_crudo=despachar_a_crudo, destinos_confirmados=destinos_confirmados,
        proveedor_geocodificacion_fallback=proveedor_geocodificacion_fallback,
    )
    if ruta.estado != EstadoRuta.RUTA_CALCULADA:
        return ResultadoRutaEntrega(
            planta_origen_id=planta.planta_id, planta_origen_nombre=planta.nombre,
            despachar_a_crudo=entrega.despachar_a_crudo,
            direccion_entrega_geocodificada=entrega.etiqueta_geocodificada,
            localidad_entrega=entrega.localidad, region_entrega=entrega.region,
            codigo_pais=entrega.codigo_pais, codigo_unidad=entrega.codigo_unidad,
            codigo_contexto=entrega.codigo_contexto,
            longitud_entrega=str(entrega.coordenadas.longitud),
            latitud_entrega=str(entrega.coordenadas.latitud),
            confianza_geocodificacion=str(entrega.confianza) if entrega.confianza is not None else "",
            estado_ruta=ruta.estado.value, motivo_ruta=ruta.motivo,
            origen_determinado_por=determinado_por, evidencia_origen=evidencia_origen,
            metodo_confirmacion_destino=entrega.metodo_confirmacion,
        )
    return ResultadoRutaEntrega(
        planta_origen_id=planta.planta_id, planta_origen_nombre=planta.nombre,
        despachar_a_crudo=entrega.despachar_a_crudo,
        direccion_entrega_geocodificada=entrega.etiqueta_geocodificada,
        localidad_entrega=entrega.localidad, region_entrega=entrega.region,
        codigo_pais=entrega.codigo_pais, codigo_unidad=entrega.codigo_unidad,
        codigo_contexto=entrega.codigo_contexto,
        longitud_entrega=str(entrega.coordenadas.longitud),
        latitud_entrega=str(entrega.coordenadas.latitud),
        confianza_geocodificacion=str(entrega.confianza) if entrega.confianza is not None else "",
        distancia_km=str(ruta.distancia_km), duracion_min=str(ruta.duracion_estimada_min),
        proveedor_ruta=proveedor_rutas.nombre,
        estado_ruta=ruta.estado.value, motivo_ruta="",
        origen_determinado_por=determinado_por, evidencia_origen=evidencia_origen,
        metodo_confirmacion_destino=entrega.metodo_confirmacion,
    )


CAMPOS_ENTREGA_DOCUMENTO = (
    "despachar_a_crudo", "direccion_entrega", "localidad_entrega",
    "region_entrega", "estado_entrega",
    "planta_origen_id", "planta_origen_nombre",
    "origen_determinado_por", "evidencia_origen",
    "distancia_km", "duracion_min", "proveedor_ruta",
    "estado_ruta", "motivo_ruta",
    # Bloque G1-C -- identidad territorial del destino por CÓDIGO opaco
    # (ver ContextoGeocodificacion), columnas nuevas agregadas al final --
    # backward-compatible, un dataset existente sin ellas sigue leyéndose
    # igual (csv.DictReader por nombre de columna). localidad_entrega/
    # region_entrega (texto legacy, arriba) NO se tocan ni se reemplazan.
    "codigo_pais", "codigo_unidad", "codigo_contexto",
)


_PATRON_NUMERO_DIRECCION = re.compile(r"\d+")


def _texto_candidato_a_comuna(texto: str) -> str:
    """Bloque TERRITORIAL T1 -- causa raíz real de "VICUÑA MACKENNA" leído
    como comuna "Vicuña" (472037): una dirección chilena convencional
    sigue el orden CALLE NÚMERO COMUNA -- la comuna, cuando el documento
    la trae, va DESPUÉS del número. Escanear el texto COMPLETO en busca
    de una comuna (como hacía este módulo antes) trata el nombre de una
    calle como un conjunto de tokens sueltos sin distinguir su posición:
    "Vicuña" es, de forma completamente real, una comuna de la región de
    Coquimbo -- pero aquí es sólo la primera palabra de una calle
    compuesta ("Vicuña Mackenna"), nunca una mención de comuna. Restringir
    la búsqueda al texto que sigue al ÚLTIMO número reconocible excluye
    por construcción el nombre de la calle, sin ninguna lista de nombres
    compuestos que mantener. Sin ningún número reconocible en el texto
    (p. ej. un OCR que fusionó letra y dígitos, caso real 460807
    "O1148" -- igual contiene el dígito "1148", así que esto no lo
    afecta; sólo direcciones verdaderamente sin ningún dígito), se
    conserva el texto completo -- mismo comportamiento de siempre, nunca
    se debilita una protección real por falta de evidencia posicional."""
    coincidencias = list(_PATRON_NUMERO_DIRECCION.finditer(str(texto or "")))
    return texto[coincidencias[-1].end():] if coincidencias else (texto or "")


def _comuna_explicita(texto: str) -> str:
    """Detecta sólo comunas exactas expresadas en la dirección OCR."""
    tokens = re.findall(r"[A-ZÁÉÍÓÚÜÑ]+", _texto_candidato_a_comuna(texto).upper())
    for largo in range(min(4, len(tokens)), 0, -1):
        for inicio in range(len(tokens) - largo + 1):
            resultado = normalizar_comuna(" ".join(tokens[inicio:inicio + largo]))
            if resultado.estado == ESTADO_COMUNA_EXACTA and resultado.comuna:
                return resultado.comuna
    return ""


def _comunas_explicitas(texto: str) -> tuple[str, ...]:
    """Todas las comunas DISTINTAS del catálogo territorial cerrado que
    aparecen como frase exacta en `texto` (sin fuzzy) -- a diferencia de
    `_comuna_explicita` (que se detiene en la primera coincidencia por
    ventana más larga), aquí se recogen TODAS las que aparecen, para
    poder distinguir una mención inequívoca de una genuinamente ambigua
    -- ver `_comuna_documental_inequivoca`. Restringido al texto después
    del último número (ver `_texto_candidato_a_comuna`) -- nunca busca
    comuna dentro del nombre de la calle."""
    tokens = re.findall(r"[A-ZÁÉÍÓÚÜÑ]+", _texto_candidato_a_comuna(texto).upper())
    encontradas: list[str] = []
    for largo in range(min(4, len(tokens)), 0, -1):
        for inicio in range(len(tokens) - largo + 1):
            resultado = normalizar_comuna(" ".join(tokens[inicio:inicio + largo]))
            if resultado.estado == ESTADO_COMUNA_EXACTA and resultado.comuna and resultado.comuna not in encontradas:
                encontradas.append(resultado.comuna)
    return tuple(encontradas)


def _comuna_documental_inequivoca(texto: str) -> str:
    """Bloque F -- una comuna documental sólo sirve como evidencia para
    CONTRADECIR un resultado de geocodificación cuando el texto la
    menciona de forma INEQUÍVOCA: exactamente una comuna real distinta
    identificada, nunca varias en conflicto.

    Caso real 472002 ("GALVARINO 8501 QUILICURA"): "Galvarino" es aquí el
    nombre de la CALLE, no la comuna -- pero también existe una comuna
    real llamada Galvarino (La Araucanía), completamente ajena a este
    documento; "Quilicura" (la comuna real de entrega, ya geocodificada
    correctamente) es la otra mención. Con dos comunas reales en el mismo
    texto, no hay forma determinista y segura de saber cuál es la comuna
    de entrega -- se abstiene (cadena vacía) en vez de arriesgarse a
    rechazar un destino correcto por una ambigüedad léxica del propio
    catálogo territorial (dos comunas reales que comparten nombre con una
    calle). Con una sola comuna mencionada (caso real 460807: "SAN
    BERNARDO" repetido, ninguna otra comuna en el texto), la evidencia sí
    es inequívoca y puede contradecir con seguridad.

    Bloque VALIDACIÓN GEOGRÁFICA OBLIGATORIA -- caso real 0000353303/
    464784 ("URUGUAY 15 ... LA CISTERNA"): el texto de destino trae a
    menudo la comuna específica de entrega PRECEDIDA por "Santiago" usado
    como etiqueta de CIUDAD / ÁREA METROPOLITANA (no la comuna homónima).
    `_comunas_explicitas` devuelve `("La Cisterna", "Santiago")` y, antes
    de este bloque, dos menciones bastaban para abstenerse -- así una
    geocodificación en Temuco (Araucanía) se aceptaba en silencio. Cuando
    hay EXACTAMENTE dos comunas y una es "Santiago" territorialmente
    compatible con la otra (misma región -- reutiliza
    `_comunas_territorialmente_compatibles`, el mismo criterio ya usado
    para no marcar falso conflicto contra la localidad geocodificada), la
    comuna específica ES la inequívoca. Nunca colapsa dos comunas
    específicas reales en conflicto (regiones distintas, o ninguna es
    "Santiago") -- ese caso (472002 GALVARINO/QUILICURA) sigue devolviendo
    "" igual que antes."""
    comunas = _comunas_explicitas(texto)
    if len(comunas) == 1:
        return comunas[0]
    if len(comunas) == 2:
        es_santiago = [_texto_normalizado_sin_acentos(c).strip().upper() == "SANTIAGO" for c in comunas]
        if es_santiago.count(True) == 1:
            especifica = comunas[es_santiago.index(False)]
            if _comunas_territorialmente_compatibles("Santiago", especifica):
                return especifica
    return ""


# ---------------------------------------------------------------------------
# COMUNA DOCUMENTAL TRAS LA ETIQUETA "SANTIAGO" (P0 falsa confianza geográfica)
# ---------------------------------------------------------------------------
# Caso real 0000369696 (guías 484436/484437, ARMACERO MATCO): ambas imprimen
# "SANTA ISABEL 585 SANTIAGO LAMPA", pero el OCR de 484437 leyó "SANTA ISABEL
# SSS SANTIAGO LAVPA". Sin número ni comuna reconocible, la única comuna exacta
# del texto era "SANTIAGO" -- la etiqueta de CIUDAD que los documentos AZA
# anteponen a la comuna real --, así que `_comuna_documental_inequivoca` la
# daba por evidencia documental y aceptaba "Santa Isabel, Santiago, RM, Chile"
# (comuna 13101, 24,8 km en vez de 5) como destino confiable. Esa comuna la
# infirió el geocodificador; el documento no la respalda.
#
# Aquí se distingue qué comuna dice el documento DESPUÉS de esa etiqueta:
# - EXACTA: comuna del catálogo cerrado (comportamiento de siempre);
# - OCR_UN_CARACTER: una sola sustitución de letra, mismo largo, >= 5 letras,
#   contra UNA única comuna de la región de Santiago (la etiqueta ya fija la
#   región). Nunca inserción ni eliminación ("LAPA" no es "LAMPA"), nunca
#   otra región ("LAJE" no es "Laja"), nunca números ni direcciones;
# - ILEGIBLE: hay texto de comuna pero no se reconoce de ninguna de esas formas;
# - "" (sin cola): "SANTIAGO" es la última palabra útil -- puede ser
#   genuinamente la comuna; nada cambia.
# Sólo la usa la puerta EN VIVO (`_motivo_incoherencia_destino_validado`):
# nunca reescribe filas históricas ni el texto documental.
LECTURA_COMUNA_EXACTA = "EXACTA"
LECTURA_COMUNA_OCR_UN_CARACTER = "OCR_UN_CARACTER"
LECTURA_COMUNA_ILEGIBLE = "ILEGIBLE"
LONGITUD_MINIMA_COMUNA_OCR = 5
# Mismo motivo base que la contradicción de comuna documental: ya genera la
# tarjeta de destino (`MOTIVOS_DESTINO_NO_RESUELTO`) y tiene texto en Desktop.
# El detalle conserva la causa para auditoría.
MOTIVO_COMUNA_CONTRADICE = "GEOCODIFICACION_CONTRADICE_COMUNA_DOCUMENTAL"
DETALLE_SOLO_SANTIAGO_GENERICO = "SOLO_SANTIAGO_GENERICO"
# Palabras que siguen a "SANTIAGO" sin ser una comuna: nivel territorial
# genérico o etiquetas del formulario pegadas por el OCR ("... LAMPA FECHA").
_TOKENS_NO_COMUNA_TRAS_SANTIAGO = frozenset({
    "CENTRO", "CHILE", "RM", "REGION", "REG", "METROPOLITANA", "DE", "DEL",
    "FECHA", "SALIDA", "LLEGADA", "RUT", "CHOFER", "RETIRA", "PATENTE",
    "CARRO", "GUIA", "NRO", "TRANSPORTE", "HORA", "FONO", "TELEFONO",
})


@dataclass(frozen=True)
class LecturaComunaTrasSantiago:
    estado: str = ""
    cola: str = ""
    comuna: str = ""


def _comunas_region_santiago_a_una_sustitucion(frase: str) -> set[str]:
    """Comunas de la región de Santiago a exactamente UNA sustitución de
    letra de `frase` (mismo largo; los espacios deben coincidir)."""
    from atlas_core import territorio_chile

    indice = territorio_chile._INDICE_COMUNAS
    region_santiago = (indice.get("SANTIAGO") or ("", ""))[1]
    if not region_santiago or len(frase.replace(" ", "")) < LONGITUD_MINIMA_COMUNA_OCR:
        return set()
    encontradas: set[str] = set()
    for clave, (canonica, region) in indice.items():
        if region != region_santiago or len(clave) != len(frase):
            continue
        diferencias = [(x, y) for x, y in zip(frase, clave) if x != y]
        if len(diferencias) == 1 and all(c.isalpha() for c in diferencias[0]):
            encontradas.add(canonica)
    return encontradas


def _es_santiago_repetido(token: str) -> bool:
    """Caso real 474097 ("... SANTIAGO SASTTAGO"): la etiqueta repetida y mal
    leída no es una comuna ilegible -- mismo largo y <= 2 sustituciones."""
    return len(token) == len("SANTIAGO") and sum(x != y for x, y in zip(token, "SANTIAGO")) <= 2


def leer_comuna_tras_etiqueta_santiago(texto: str) -> LecturaComunaTrasSantiago:
    """Qué comuna declara el documento tras su última etiqueta "SANTIAGO"
    (ver bloque arriba). Sólo lectura; nunca altera `texto`."""
    tokens = [
        _texto_normalizado_sin_acentos(t).upper()
        for t in re.findall(r"[0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", str(texto or ""))
    ]
    if "SANTIAGO" not in tokens:
        return LecturaComunaTrasSantiago()
    ultimo = len(tokens) - 1 - tokens[::-1].index("SANTIAGO")
    cola = [
        t for t in tokens[ultimo + 1:]
        if t.isalpha() and t not in _TOKENS_NO_COMUNA_TRAS_SANTIAGO and not _es_santiago_repetido(t)
    ]
    if not cola:
        return LecturaComunaTrasSantiago()
    cola_texto = " ".join(cola)
    ventanas = [
        " ".join(cola[inicio:inicio + largo])
        for largo in range(min(4, len(cola)), 0, -1)
        for inicio in range(len(cola) - largo + 1)
    ]
    for ventana in ventanas:
        exacta = normalizar_comuna(ventana)
        if exacta.estado == ESTADO_COMUNA_EXACTA and exacta.comuna:
            return LecturaComunaTrasSantiago(LECTURA_COMUNA_EXACTA, cola_texto, exacta.comuna)
    candidatas: set[str] = set()
    for ventana in ventanas:
        candidatas |= _comunas_region_santiago_a_una_sustitucion(ventana)
    if len(candidatas) == 1:
        return LecturaComunaTrasSantiago(LECTURA_COMUNA_OCR_UN_CARACTER, cola_texto, next(iter(candidatas)))
    return LecturaComunaTrasSantiago(LECTURA_COMUNA_ILEGIBLE, cola_texto)


def _motivo_comuna_no_respaldada_tras_santiago(despachar_a_crudo: str, localidad: str) -> str:
    """Rechazo de una comuna geocodificada que el documento no respalda:
    - comuna documental ILEGIBLE u OCR_UN_CARACTER y el geocodificador
      devolvió la comuna "Santiago": su única base es la etiqueta de ciudad;
    - comuna documental OCR_UN_CARACTER y el geocodificador devolvió OTRA
      comuna real: la contradice.
    Con comuna EXACTA o sin cola no decide nada (reglas de siempre). Una
    comuna ILEGIBLE no contradice a otra comuna geocodificada distinta de
    Santiago: ausencia de evidencia no es contradicción."""
    lectura = leer_comuna_tras_etiqueta_santiago(despachar_a_crudo)
    if lectura.estado not in (LECTURA_COMUNA_ILEGIBLE, LECTURA_COMUNA_OCR_UN_CARACTER) or not localidad:
        return ""
    geocodificada = normalizar_comuna(localidad)
    comuna_geo = geocodificada.comuna if geocodificada.estado == ESTADO_COMUNA_EXACTA else ""
    if not comuna_geo:
        return ""
    if _texto_normalizado_sin_acentos(comuna_geo).upper() == "SANTIAGO":
        detalle = f"{lectura.estado} ~ {lectura.comuna}" if lectura.comuna else lectura.estado
        return (
            f"{MOTIVO_COMUNA_CONTRADICE}: {DETALLE_SOLO_SANTIAGO_GENERICO} "
            f"comuna documental {lectura.cola} [{detalle}] != {localidad}"
        )
    if lectura.estado == LECTURA_COMUNA_OCR_UN_CARACTER and comuna_geo != lectura.comuna:
        return (
            f"{MOTIVO_COMUNA_CONTRADICE}: {lectura.comuna} "
            f"[OCR {lectura.cola}] != {localidad}"
        )
    return ""


def texto_destino_degradado(texto: str) -> bool:
    """Bloque DESTINOS CONFIRMADOS COMPLETOS -- caso real 0000353055/
    464715 ("AV. VICUNA MACKENNA 3451 SAN JOAQUIN SAN JOA"): un texto de
    destino que el OCR truncó a mitad de palabra NUNCA debe promoverse
    automáticamente a dirección canónica CONFIRMADA. Señal determinista y
    conservadora: la frase final (últimos 1..3 tokens) es un prefijo
    ESTRICTO -- >= 3 caracteres, distinta -- de la frase inmediatamente
    anterior de la misma longitud. Ese es exactamente el patrón de una
    comuna repetida y cortada ("SAN JOAQUIN" -> "SAN JOA"). No marca
    degradado un texto limpio, ni una comuna repetida COMPLETA ("LAS
    CONDES LAS CONDES" / "SAN MIGUEL SAN MIGUEL"), ni abreviaturas."""
    tokens = [t.upper() for t in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", str(texto or ""))]
    for k in range(1, 4):
        if len(tokens) < 2 * k:
            break
        final = " ".join(tokens[-k:])
        anterior = " ".join(tokens[-2 * k:-k])
        if len(final) >= 3 and final != anterior and anterior.startswith(final):
            return True
    return False


def _numero_calle(texto: str) -> str:
    """Primer número de casa reconocible en una dirección (el que va justo
    después del nombre de calle, antes de la comuna). Cadena vacía si no
    hay ninguno. Los números de oficina, piso, depto o local no cuentan
    (`sin_complementos_direccion`)."""
    coincidencia = re.search(r"\b(\d{1,6})\b", sin_complementos_direccion(texto))
    return coincidencia.group(1) if coincidencia else ""


def _numero_direccion_incompatible(despachar_a_crudo: str, etiqueta_geocodificada: str) -> bool:
    """Bloque VALIDACIÓN GEOGRÁFICA OBLIGATORIA -- caso real 464784
    ("URUGUAY 15" documental -> "1545 Uruguay, Temuco" geocodificado): un
    match de Nominatim no es confiable sólo porque devolvió coordenadas si
    el número de casa que trae difiere en ORDEN DE MAGNITUD del documental
    (15 vs 1545 -- dos dígitos de más). No se rechaza por un dígito de
    diferencia (OCR frecuente) ni cuando falta el número de un lado
    (ausencia != contradicción); sólo cuando ambos números existen y su
    largo difiere en >= 2 dígitos. Señal secundaria -- la comuna/región
    contradicha sigue siendo la barrera principal."""
    doc = _numero_calle(despachar_a_crudo)
    geo = _numero_calle(etiqueta_geocodificada)
    if not doc or not geo or doc == geo:
        return False
    # Bloque GEOGRAFÍA 2A -- equivalencia numérica segura: dos tokens
    # PURAMENTE numéricos que sólo difieren en ceros a la izquierda
    # ("0100" == "100", "0015" == "15") son el MISMO número de casa, nunca
    # una contradicción -- el criterio de orden de magnitud de abajo, que
    # compara LARGO de string, los marcaba incompatibles por error. Sólo
    # se colapsa cuando ambos tokens son dígitos puros: nunca "0114B" /
    # "O1148" / "10B00" (equivalencias alfanuméricas -- fuera de este
    # bloque). "15" vs "1545" siguen siendo distintos (valor distinto) y
    # el criterio de abajo los mantiene incompatibles.
    if doc.isdigit() and geo.isdigit() and int(doc) == int(geo):
        return False
    return abs(len(doc) - len(geo)) >= 2


# ---------------------------------------------------------------------------
# COHERENCIA DIRECCIÓN DOCUMENTAL <-> GEOCODIFICACIÓN
# ---------------------------------------------------------------------------
# Bloque COHERENCIA DESTINO -- casos reales 464170 ("ALMTE. LATORRE 843
# MEJILLONES" -> "898 Avenida Almirante Latorre"), 464653 ("PDTE. BRESCO
# 6903 LAS CONDES" -> "Avenida Las Condes 6903") y 464746 ("CAM. EL
# NOVICIADO LAMPA" -> "Lampa, RM, Chile"): un candidato geocodificado no
# es válido -- no puede producir RUTA_CALCULADA -- si CONTRADICE
# materialmente la calle o el número de una dirección documental clara, o
# si DEGRADA una dirección específica a sólo comuna/ciudad/región. Nunca
# se compara por string literal: se expanden abreviaturas y se tolera
# ruido OCR a nivel de token.

_ABREVIATURAS_VIA_DOCUMENTAL = {
    "PDTE": "PRESIDENTE", "PTE": "PRESIDENTE", "PRES": "PRESIDENTE",
    "ALMTE": "ALMIRANTE", "GRAL": "GENERAL", "CNEL": "CORONEL",
    "DR": "DOCTOR", "DRA": "DOCTORA", "PROF": "PROFESOR", "MONS": "MONSENOR",
    "AV": "AVENIDA", "AVDA": "AVENIDA", "AVE": "AVENIDA",
    "CAM": "CAMINO", "CMNO": "CAMINO", "PJE": "PASAJE", "PSJE": "PASAJE",
    "STA": "SANTA", "STO": "SANTO", "STGO": "SANTIAGO", "DIAG": "DIAGONAL",
}
_PREFIJOS_VIA_ESTRUCTURALES = frozenset({
    "AVENIDA", "CALLE", "CAMINO", "PASAJE", "RUTA", "DIAGONAL", "COSTANERA",
    "ALAMEDA", "AUTOPISTA", "CARRETERA", "SUBIDA", "BAJADA", "CALLEJON",
    "LOTE", "PARCELA", "SITIO", "MANZANA", "BLOCK", "DEPTO", "PISO",
    "LOCAL", "BODEGA", "GALPON", "OFICINA", "KM", "KMS",
})
_STOPWORDS_CALLE = frozenset({"DE", "DEL", "LA", "LAS", "LOS", "EL", "Y", "E", "A", "AL"})
_TOKENS_NIVEL_CIUDAD = frozenset({"SANTIAGO", "CHILE", "METROPOLITANA", "REGION", "REG"})


def _nucleo_calle(texto: str, *comunas_a_excluir: str) -> set[str]:
    """Tokens significativos del NOMBRE de la calle en `texto` -- lo que va
    ANTES del primer número de casa, sin prefijos de vía, sin stopwords,
    sin nombres de comuna/ciudad ni tokens de <3 caracteres, con las
    abreviaturas expandidas. Vacío si no hay una calle clara (p. ej.
    "Lampa, RM, Chile" tras excluir la comuna)."""
    excluir: set[str] = set()
    for comuna in comunas_a_excluir:
        excluir |= {
            t for t in re.findall(r"[A-Z0-9]+", _texto_normalizado_sin_acentos(comuna or "").upper())
        }
    texto = sin_complementos_direccion(texto)
    # Caso real 492036: el geocodificador escribe el número ANTES de la
    # calle ("6410 Avenida Apoquindo, Santiago, RM, Chile"). Leer sólo lo
    # anterior al número dejaba la calle vacía y la etiqueta se rechazaba
    # como DEMASIADO_GENERICA aunque calle y número coincidieran. Si el
    # primer segmento empieza por el número, la calle es lo que sigue.
    segmento = texto.split(",", 1)[0]
    inicial = re.match(r"\s*\d{1,6}\s+(?=\D)", segmento)
    if inicial:
        texto = segmento[inicial.end():]
    coincidencia = re.search(r"\b\d{1,6}\b", texto or "")
    cabeza = (texto or "")[: coincidencia.start()] if coincidencia else (texto or "")
    nucleo: set[str] = set()
    for token in re.findall(r"[A-Z0-9]+", _texto_normalizado_sin_acentos(cabeza).upper()):
        if token.isdigit():
            continue
        token = _ABREVIATURAS_VIA_DOCUMENTAL.get(token, token)
        if (
            len(token) < 3
            or token in _PREFIJOS_VIA_ESTRUCTURALES
            or token in _STOPWORDS_CALLE
            or token in _TOKENS_NIVEL_CIUDAD
            or token in excluir
        ):
            continue
        nucleo.add(token)
    return nucleo


def _distancia_edicion(a: str, b: str) -> int:
    if a == b:
        return 0
    fila = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        anterior, fila[0] = fila[0], i
        for j, cb in enumerate(b, 1):
            anterior, fila[j] = fila[j], min(fila[j] + 1, fila[j - 1] + 1, anterior + (ca != cb))
    return fila[-1]


def _tokens_calle_compatibles(a: str, b: str) -> bool:
    """``True`` si dos tokens de calle son "el mismo" salvo ruido OCR --
    iguales, uno prefijo del otro (>=4 chars), o distancia de edición
    pequeña relativa al largo ("MELIFILLA" ~ "MELIPILLA")."""
    if a == b:
        return True
    corto = min(len(a), len(b))
    if corto >= 4 and (a.startswith(b) or b.startswith(a)):
        return True
    if corto < 4:
        return False
    return _distancia_edicion(a, b) <= max(1, corto // 4)


# Confusiones OCR DOCUMENTADAS entre dígitos de un número de casa. Igual
# criterio que `catalogo_vehiculos._CONFUSIONES_OCR`: cada par entra SÓLO
# con un caso real persistido detrás -- nunca una tabla ampliada por
# parecido de trazo o por distancia de edición. Vacía por diseño: sin
# evidencia específica, un número de casa geocodificado que no coincide
# EXACTAMENTE con el documental (salvo ceros a la izquierda) es una
# contradicción -- "843" != "848".
_CONFUSIONES_OCR_NUMERO_CASA: tuple[frozenset[str], ...] = ()


def _numero_casa_incoherente(numero_documental: str, numero_geocodificado: str) -> bool:
    """``True`` si ambos números de casa existen y NO son el MISMO: el
    geocodificado debe coincidir EXACTAMENTE con el documental, admitiendo
    sólo ceros a la izquierda equivalentes ("0100" == "100"). Un único
    dígito distinto se tolera SÓLO si ese par está en
    `_CONFUSIONES_OCR_NUMERO_CASA` (evidencia OCR documentada para ese
    carácter) -- nunca por parecido/distancia de edición general
    ("843" != "848", "15" != "1545")."""
    doc = str(numero_documental or "").strip()
    geo = str(numero_geocodificado or "").strip()
    if not doc or not geo or doc == geo:
        return False
    if doc.isdigit() and geo.isdigit() and int(doc) == int(geo):
        return False
    if len(doc) != len(geo):
        return True
    diferencias = [(x, y) for x, y in zip(doc, geo) if x != y]
    if len(diferencias) == 1 and frozenset(diferencias[0]) in _CONFUSIONES_OCR_NUMERO_CASA:
        return False
    return True


MOTIVO_CALLE_DOCUMENTAL_DISTINTA = "GEOCODIFICACION_CALLE_DOCUMENTAL_DISTINTA"
MOTIVO_DESTINO_DEGRADADO_A_COMUNA = "GEOCODIFICACION_DEMASIADO_GENERICA"


def motivo_incoherencia_destino_documental(
    *, despachar_a_crudo: str, etiqueta_geocodificada: str,
    localidad: str = "", region: str = "",
) -> str:
    """Motivo de rechazo si la geocodificación NO es coherente con una
    dirección documental clara -- cadena vacía si es coherente (o si el
    documento no trae calle ni número con qué contrastar).

    - número documental claro que NO coincide EXACTAMENTE con el
      geocodificado (salvo ceros a la izquierda; un dígito distinto sólo
      se tolera con confusión OCR documentada para ese carácter, ver
      `_numero_casa_incoherente`) -> NUMERO_INCOMPATIBLE (criterio 2);
    - calle documental clara vs calle geocodificada sin ningún token
      compatible -> CALLE_DOCUMENTAL_DISTINTA (criterio 3);
    - calle documental clara pero la geocodificación no trae calle propia
      (sólo comuna/ciudad/región) -> DEMASIADO_GENERICA (criterio 4).

    El NOMBRE de la calle sí admite abreviaturas y ruido OCR (criterio 5);
    el número de casa NO. Nunca compara strings literales. Nunca toca
    `despachar_a_crudo` (criterio 7)."""
    documental = str(despachar_a_crudo or "").strip()
    etiqueta = str(etiqueta_geocodificada or "").strip()
    if not documental:
        return ""
    comuna_doc = _comuna_documental_inequivoca(documental)
    # Casos reales 488392/477043 (AZA COLINA): el destino resuelto es la
    # dirección oficial de una planta conocida ("AV. PDTE. EDUARDO FREI
    # MONTALVA 18500, COLINA") y el documento la escribe con su nombre de
    # uso común y ruido OCR ("PARAMERICANA NORTE 1850O ... COLINA"). Si el
    # documento corrobora la dirección resuelta con la misma regla
    # conservadora de siempre (número exacto o con O/B de OCR equivalente,
    # comuna presente como palabra completa, un carácter en un token largo,
    # nombre oficial/común de la vía), no hay incoherencia que rechazar.
    partes_etiqueta = [p.strip() for p in etiqueta.split(",")]
    calle_resuelta = partes_etiqueta[0]
    comuna_etiqueta = partes_etiqueta[1] if len(partes_etiqueta) > 1 else ""
    comuna_resuelta = normalizar_nombre_destino(comuna_etiqueta or str(localidad or "").strip() or comuna_doc)
    if comuna_etiqueta and localidad and not _comunas_territorialmente_compatibles(comuna_etiqueta, localidad):
        comuna_resuelta = ""
    if calle_resuelta and comuna_resuelta and re.search(r"\d", calle_resuelta) and re.search(
        rf"(?<![A-Z0-9]){re.escape(comuna_resuelta)}(?![A-Z0-9])", normalizar_nombre_destino(documental),
    ) and any(
        direccion_confirmada_coincide(variante, documental, comuna_confirmada=comuna_resuelta)
        for variante in (calle_resuelta, *variantes_nombre_via(calle_resuelta))
    ):
        return ""
    num_doc = _numero_calle(documental)
    num_geo = _numero_calle(etiqueta)
    if _numero_casa_incoherente(num_doc, num_geo):
        return f"GEOCODIFICACION_NUMERO_INCOMPATIBLE: {num_doc} != {num_geo}"
    nucleo_doc = _nucleo_calle(documental, comuna_doc, localidad)
    if not nucleo_doc:
        return ""  # el documento no fija una calle clara: nada que exigir aquí
    nucleo_geo = _nucleo_calle(etiqueta, comuna_doc, localidad)
    if not nucleo_geo:
        return MOTIVO_DESTINO_DEGRADADO_A_COMUNA
    if not any(_tokens_calle_compatibles(a, b) for a in nucleo_doc for b in nucleo_geo):
        return (
            f"{MOTIVO_CALLE_DOCUMENTAL_DISTINTA}: "
            f"{'/'.join(sorted(nucleo_doc))} != {'/'.join(sorted(nucleo_geo))}"
        )
    return ""


# Bloque COMUNA DOCUMENTAL EN LA RESOLUCIÓN -- caso real 475208/475209
# (transporte 0000361856): el documento dice "TENIENTE BERGMAN 4933 QUINTA
# NORMAL" y el proveedor principal devolvió 5 candidatos ("3797 Pasaje
# Parque Quinta Normal, Puente bajo" x4 y "Quinta Normal, Antofagasta").
# Ninguno era la calle/número/comuna del documento, pero se contaban como
# "varias ubicaciones posibles" (MULTIPLES_UBICACIONES_DISPERSAS) y el
# respaldo se consultaba sin la comuna. Un candidato que CONTRADICE el
# documento no es una ubicación posible: se descarta antes de hablar de
# ambigüedad. Este valor marca, en `metodo_confirmacion`, que el resultado
# salió de ese descarte (la revalidación lo usa para sustituir un motivo
# MULTIPLES_UBICACIONES_DISPERSAS que nacía de candidatos contradictorios).
METODO_CANDIDATOS_CONTRADICEN_DOCUMENTO = "CANDIDATOS_PRINCIPALES_CONTRADICEN_DOCUMENTO"


def _comuna_referencia_documental(texto: str, comuna_territorial_conocida: str = "") -> str:
    """Comuna real contra la que contrastar candidatos: la que el propio
    texto menciona de forma inequívoca o, si no trae ninguna, la comuna ya
    conocida por evidencia confiable (humano / catálogo / nombre de obra,
    ver `resolver_comuna_territorial_conocida`) si es una comuna exacta del
    catálogo territorial. Nunca inventa: "" si no hay ninguna válida."""
    propia = _comuna_documental_inequivoca(texto)
    if propia:
        return propia
    conocida = normalizar_comuna(str(comuna_territorial_conocida or ""))
    return conocida.comuna if conocida.estado == ESTADO_COMUNA_EXACTA and conocida.comuna else ""


def _nucleo_calle_de_etiqueta(etiqueta: str, *comunas_a_excluir: str) -> set[str]:
    """Núcleo de calle del rasgo geocodificado: sólo el primer segmento de
    la etiqueta (antes de la primera coma, lo más específico) y sin
    números -- sirve igual para "3797 Pasaje X, Localidad" (número
    adelante) y "Calle X 120, Localidad"; vacío para "Coronel, Biobío"."""
    primer_segmento = str(etiqueta or "").split(",", 1)[0]
    return _nucleo_calle(re.sub(r"\b\w*\d\w*\b", " ", primer_segmento), *comunas_a_excluir)


def _candidato_contradice_documento(
    candidato: CandidatoGeocodificacion, texto: str, comuna_referencia: str,
) -> bool:
    """True si el candidato contradice materialmente el documento: declara
    una comuna real distinta de `comuna_referencia`, o nombra una calle
    sin ningún token compatible con la calle documental (misma tolerancia
    de abreviaturas/ruido OCR que `motivo_incoherencia_destino_documental`).
    El número de casa NO descarta aquí: vecinos de la misma calle son
    evidencia del mismo lugar (caso Mejillones). Un candidato sin comuna
    determinable o sólo de nivel comuna/ciudad no es contradictorio
    (ausencia != contradicción)."""
    comuna_candidato = normalizar_comuna(candidato.localidad) if candidato.localidad else None
    if (
        comuna_candidato is not None and comuna_candidato.estado == ESTADO_COMUNA_EXACTA
        and comuna_candidato.comuna and not _comuna_confirma_candidato(comuna_referencia, comuna_candidato.comuna)
    ):
        return True
    comuna_texto = _comuna_documental_inequivoca(texto)
    nucleo_doc = _nucleo_calle(texto, comuna_texto, comuna_referencia)
    nucleo_geo = _nucleo_calle_de_etiqueta(candidato.etiqueta, comuna_texto, candidato.localidad)
    if not nucleo_doc or not nucleo_geo:
        return False
    return not any(_tokens_calle_compatibles(a, b) for a in nucleo_doc for b in nucleo_geo)


def _candidato_calle_en_comuna_documental(
    texto: str, candidatos: Iterable[CandidatoGeocodificacion], comuna_referencia: str,
) -> CandidatoGeocodificacion | None:
    """El candidato de la MISMA calle documental dentro de la comuna
    documental, cuando todos los candidatos coherentes son el mismo lugar
    (p. ej. el respaldo ubica "Teniente Bergman, Quinta Normal" sin número).
    Sólo sirve para abstenerse con el motivo correcto (confianza
    insuficiente), nunca para resolver: su confianza sigue pasando por el
    umbral normal. None si no hay comuna, no hay candidatos coherentes, o
    no son el mismo lugar."""
    if not comuna_referencia:
        return None
    coherentes = tuple(
        c for c in candidatos
        if c.localidad and _comuna_confirma_candidato(comuna_referencia, c.localidad)
        and not _candidato_contradice_documento(c, texto, comuna_referencia)
        and _nucleo_calle_de_etiqueta(c.etiqueta, comuna_referencia, c.localidad)
    )
    if not coherentes or not _candidatos_son_el_mismo_lugar(coherentes):
        return None
    return _mejor_candidato(coherentes)


def _comuna_de_la_misma_direccion(identificadores, despachar_a: str) -> set[str]:
    """Comuna de cabecera (DIRECCION/COMUNA) sólo cuando esa cabecera es la
    misma calle + número que DESPACHAR A: la cabecera describe al cliente y
    puede ser otra dirección, en cuyo caso no dice nada del despacho."""
    direccion = getattr(identificadores, "direccion", None) or ""
    comuna = comuna_oficial(getattr(identificadores, "comuna", None) or "")
    nucleo = calle_numero_normalizado(despachar_a)
    if comuna and nucleo and calle_numero_normalizado(direccion) == nucleo:
        return {comuna}
    return set()


# Cuerpo de RUT (7-8 dígitos, con o sin puntos) con guión y verificador al
# final, válido o no: ninguna numeración de calle tiene esa forma.
_PATRON_CUERPO_RUT_FINAL = re.compile(r"(?<!\d)(?:\d{7,8}|\d{1,2}\.\d{3}\.\d{3})\s*-\s*[0-9K]\s*$", re.IGNORECASE)
# Número fundido con texto en un solo token ("5ESSANTIAIGOLUA", caso 483859:
# "585 SANTIAGO LAMPA" leído sin espacios). Una designación corta ("3B",
# "KM20", "2DA") nunca llega a tres letras pegadas al número.
_PATRON_TOKEN_NUMERO_FUNDIDO = re.compile(r"\b(?=\w*\d)(?=(?:\w*[A-ZÑ]){3})\w+", re.IGNORECASE)


def _destino_legible_tras_residuo(valor: str) -> bool:
    """Sólo para una lectura que arrastró una etiqueta compuesta: el OCR de
    esa fila ya se mezcló, así que el texto restante debe ser legible por sí
    mismo para aceptarse sin intervención humana."""
    return bool(valor) and not _PATRON_TOKEN_NUMERO_FUNDIDO.search(valor)


def _geometrico_tras_prefijo_chofer(lineal: str, geometrico: str, chofer_resuelto: str) -> bool:
    """P0 contaminación de destino (caso real 483939, RapidOCR): la lectura
    lineal antepuso el valor de RETIRA a la dirección ("PATRICK ORTIZ
    MAESTRA LIDIA TORRES 92 SANTIAGO RECOLETA"), mientras que la lectura
    geométrica, con las cajas separadas de la misma fila, dio la dirección
    sola. `limpiar_sufijo_chofer_pegado` sólo recorta sufijos, y la regla de
    prefijo de `_despachar_a_lineal_contaminado` exige un chofer de 3 o más
    tokens.

    Sólo se prefiere la geométrica cuando hay evidencia doble y exacta:
    la lineal es, token a token, el chofer ya resuelto de este documento
    (2 o más palabras alfabéticas, o sus 2 o más primeras palabras si el
    OCR cortó el apellido) seguido EXACTAMENTE de la geométrica completa, y
    la geométrica conserva numeración. Si falta cualquiera de las dos
    condiciones, no cambia nada."""
    tokens_chofer = _tokens_valor(_texto_simple(chofer_resuelto))
    if len(tokens_chofer) < 2 or not all(t.isalpha() for t in tokens_chofer):
        return False
    tokens_lineal = _tokens_valor(_texto_simple(lineal))
    tokens_geometrico = _tokens_valor(_texto_simple(geometrico))
    if not tokens_geometrico or len(tokens_lineal) <= len(tokens_geometrico):
        return False
    prefijo = tokens_lineal[: -len(tokens_geometrico)]
    if tokens_lineal[-len(tokens_geometrico):] != tokens_geometrico:
        return False
    if not 2 <= len(prefijo) <= len(tokens_chofer):
        return False
    if not all(_token_coincide_tolerante(p, o) for p, o in zip(prefijo, tokens_chofer)):
        return False
    return bool(re.search(r"\d", geometrico) and re.search(r"[A-Za-z]", geometrico))


def despachar_a_documental(
    textos: Iterable[str],
    bloques: Iterable[Any] | None = None,
    *,
    chofer_resuelto: str = "",
    identificadores: Any = None,
) -> str:
    """`DESPACHAR A` documental de este documento: la lectura lineal ya
    limpiada o, si está contaminada y se entregan `bloques`, la lectura
    geométrica (ver `resolver_entrega_documento`)."""
    from atlas_core.registro_obra_destino import motivo_destino_documental_no_confiable

    if identificadores is None:
        identificadores = extraer_identificadores_destino(list(textos))
    # Bloque R2.2 Clase C -- una dirección real puede traer, pegado al
    # final, el RUT de OTRO campo sin su propia etiqueta (mismo
    # intercalado de columnas de PaddleOCR que ya cubre
    # `_despachar_a_lineal_contaminado`, pero aquí la dirección SÍ se
    # leyó completa antes -- ver `limpiar_sufijo_rut_pegado`).
    despachar_a_crudo = limpiar_sufijo_rut_pegado((identificadores.despachar_a or "").strip())
    # Mismo intercalado, pero con el VALOR de RETIRA (el chofer ya
    # resuelto) pegado al final -- ver `limpiar_sufijo_chofer_pegado`.
    # El RUT del chofer puede quedar antes o después de su nombre: se
    # repite la limpieza de RUT sobre el resultado.
    despachar_a_crudo = limpiar_sufijo_rut_pegado(
        limpiar_sufijo_chofer_pegado(despachar_a_crudo, chofer_resuelto)
    ).strip()
    # P0 destinos contaminados (casos reales 483859/483843): etiqueta
    # compuesta de la fila vecina pegada al inicio o al final, a menudo sin
    # espacios ("RUTCHOFER ..."). Sólo se recorta en los bordes. Si queda una
    # etiqueta en medio, o el RUT de esa etiqueta no se pudo recortar
    # (dígito verificador mal leído: "... 9706225-1"), la lectura lineal deja
    # de ser confiable y decide la geometría o se abstiene. En esa misma
    # fila mezclada, tanto la lineal limpia como la geométrica deben ser
    # legibles (ver `_destino_legible_tras_residuo`); si no, abstención.
    residuo_no_recortable = False
    lectura_con_residuo = contiene_residuo_etiqueta_compuesta(despachar_a_crudo)
    if lectura_con_residuo:
        despachar_a_crudo = limpiar_sufijo_rut_pegado(
            limpiar_residuo_etiqueta_compuesta(despachar_a_crudo)
        ).strip()
        residuo_no_recortable = bool(
            contiene_residuo_etiqueta_compuesta(despachar_a_crudo)
            or _PATRON_CUERPO_RUT_FINAL.search(despachar_a_crudo)
            or not _destino_legible_tras_residuo(despachar_a_crudo)
        )

    if bloques is None:
        return "" if residuo_no_recortable else despachar_a_crudo
    bloques = list(bloques)
    lineal_descartable = (
        not despachar_a_crudo
        or residuo_no_recortable
        or _despachar_a_lineal_contaminado(despachar_a_crudo, valor_chofer_resuelto=chofer_resuelto)
        or evaluar_credibilidad_direccion(despachar_a_crudo).nivel == NivelCredibilidad.INVALIDO
    )
    try:
        decision_geometrica = _extraer_despachar_a_geometrico(
            bloques, valor_chofer_resuelto=chofer_resuelto,
        )
    except Exception:
        decision_geometrica = {}
    candidato_geometrico = str(decision_geometrica.get("valor") or "").strip()
    if lectura_con_residuo and not _destino_legible_tras_residuo(candidato_geometrico):
        candidato_geometrico = ""
    if candidato_geometrico and not _despachar_a_lineal_contaminado(
        candidato_geometrico, valor_chofer_resuelto=chofer_resuelto
    ) and (
        lineal_descartable
        # Caso real 475368: PaddleOCR partió la fila ("CAMINO LO RUIZ
        # 2901" + "SANTIAGO RENCA", con RUT CHOFER intercalado) y la
        # lectura lineal quedó truncada pero limpia. Sólo se prefiere la
        # geométrica si es la lineal completa más un sufijo puramente
        # geográfico que no contradice la comuna del propio documento --
        # nunca por ser simplemente más larga.
        or extension_geografica_compatible(
            despachar_a_crudo, candidato_geometrico,
            comunas_conocidas=_comuna_de_la_misma_direccion(identificadores, despachar_a_crudo),
        )
        # Caso real 475603: la lineal es "12-10-2026 :17576134-9 LLEGADA"
        # (FECHA LLEGADA y RUT CHOFER intercalados); la geométrica, la
        # dirección impresa. Sólo se cambia si la geométrica pasa el mismo
        # validador que descalificó a la lineal.
        or (
            motivo_destino_documental_no_confiable(despachar_a_crudo)
            and not motivo_destino_documental_no_confiable(candidato_geometrico)
        )
        # Caso real 483939: chofer (RETIRA) antepuesto; ver
        # `_geometrico_tras_prefijo_chofer`.
        or _geometrico_tras_prefijo_chofer(despachar_a_crudo, candidato_geometrico, chofer_resuelto)
    ):
        despachar_a_crudo = candidato_geometrico
    elif lineal_descartable:
        # La lectura lineal ya fue identificada como valor de otro campo
        # (RETIRA/RUT/PATENTE/FECHA) y no existe una alternativa geométrica
        # suficiente. No se conserva como destino operacional: la evidencia
        # OCR original sigue disponible para auditoría, pero este campo se
        # abstiene en vez de inventar una dirección o enviar al ruteo el
        # nombre de un chofer.
        return ""
    return despachar_a_crudo


def resolver_entrega_documento(
    textos: Iterable[str],
    plantas: Iterable[Planta],
    proveedor_rutas: ProveedorRutas | None,
    *,
    perfil: str = "driving-hgv",
    bloques: Iterable[Any] | None = None,
    codigo_planta_mobile: str | None = None,
    categoria_documento: str | None = None,
    destinos_confirmados: Iterable[Destino] = (),
    proveedor_geocodificacion_fallback: ProveedorRutas | None = None,
    base_geografica_local: "BaseGeograficaLocal | None" = None,
    chofer_resuelto: str = "",
    destinos_relacion_confirmada: Iterable[Destino] = (),
) -> dict[str, str]:
    """Orquesta, para UN documento (Bloque E2E R1), lo que hace falta
    persistir por cada guía nueva: `DESPACHAR A` crudo (siempre -- lectura
    local del propio texto OCR, sin red), planta de origen documental, y --
    solo si ambos existen -- geocodificación de `DESPACHAR A` + ruta ORS
    `driving-hgv` (reutiliza `calcular_ruta_entrega_para_viaje`, que ya
    nunca geocodifica si la planta no se determinó -- ver
    `test_origen_no_determinado_nunca_geocodifica`).

    Nunca bloquea el documento: cualquier fallo deja campos vacíos con un
    `estado_ruta`/`motivo_ruta` explicativo en vez de lanzar.
    `proveedor_rutas=None` dejar todo el enriquecimiento de ruta vacío
    (`estado_entrega=SIN_PROVEEDOR_RUTAS` si había `DESPACHAR A` que
    intentar) -- este módulo nunca decide qué proveedor de rutas usar por
    defecto (ver Bloque N, límites multiempresa); quien llama decide si
    conecta un proveedor real o ninguno.

    `bloques` (Bloque E2E R1.1, opcional -- coordenadas OCR de la misma
    imagen): la extracción lineal de DESPACHAR A (regex sobre texto ya
    unido en una sola línea) puede absorber la etiqueta/valor de OTRO
    campo estructural cuando PaddleOCR intercala columnas en su orden de
    lectura (caso real guía 463594: "DESPACHAR A" quedó seguido, en el
    texto lineal, por "PATENTE : BDFG50"). Si el valor lineal está vacío o
    contaminado (ver `_despachar_a_lineal_contaminado`) y se entregan
    `bloques`, se reintenta por posición real en la imagen
    (`_extraer_despachar_a_geometrico`) -- nunca por el orden de lectura.

    `destinos_confirmados` / `proveedor_geocodificacion_fallback` (Bloque
    GEOGRAFÍA 2A, opcionales): conocimiento CONFIRMADO ya persistido y el
    geocodificador de RESPALDO gratuito -- exactamente los mismos que la
    revalidación posterior ya usa, ahora también en el PRIMER pase para no
    dejar como REVISAR una entrega que Atlas ya podía resolver sin costo.
    Ambos entran por el camino seguro existente (mismos gates); sin ellos,
    comportamiento idéntico a antes de este bloque.

    `base_geografica_local` (GEOGRAFÍA 3, opcional): la base territorial
    INE v3 -- ya provisionada y validada por `cargar_base_geografica_
    local_ine`. Se cablea también al PRIMER pase (no sólo a la
    revalidación retroactiva): una guía nueva cuya dirección resuelve como
    DIRECCION_EXACTA en el maestro territorial obtiene la coordenada real
    de una vez, en vez de nacer como pendiente técnico para recién después
    aprovechar INE. Mantiene TODAS las guardas: EXACT -> puede resolver;
    MULTIPLE / número ausente / calle no encontrada -> se abstiene y sigue
    con los demás fallbacks; nunca inventa; nunca altera la dirección
    documental. Sin base (o `None`), comportamiento idéntico.

    `chofer_resuelto` (Bloque CONTAMINACIÓN ENTRE CAMPOS, opcional -- caso
    real 472523): el chofer YA resuelto de este mismo documento, por su
    propia vía (zona RETIRA). Un DESPACHAR A lineal que coincide EXACTO
    con ese valor nunca es una dirección real -- se trata como
    contaminado (ver `_despachar_a_lineal_contaminado`) igual que una
    etiqueta/RUT ajenos, disparando el mismo reintento geométrico.
    Ausente (`""`), comportamiento idéntico a antes de este bloque.

    `destinos_relacion_confirmada` (caso real 475176, opcional): destinos
    con relación CONFIRMADA para la obra ya identificada del documento.
    Si uno solo corresponde al DESPACHAR A (ver `destino_por_relacion_
    confirmada`), su coordenada se usa ANTES de cualquier geocodificador;
    `despachar_a_crudo` sigue siendo el texto OCR original. Vacío,
    comportamiento idéntico."""
    textos = list(textos)
    identificadores = extraer_identificadores_destino(textos)
    despachar_a_crudo = despachar_a_documental(
        textos, bloques, chofer_resuelto=chofer_resuelto, identificadores=identificadores,
    )

    resultado = {campo: "" for campo in CAMPOS_ENTREGA_DOCUMENTO}
    resultado["despachar_a_crudo"] = despachar_a_crudo
    resultado["estado_entrega"] = "SIN_DATO" if not despachar_a_crudo else "NO_INTENTADO"

    plantas = list(plantas)
    from atlas_core.rutas.enriquecimiento_viaje import resolver_planta_origen

    planta, motivo_origen, determinado_por, evidencia_origen = resolver_planta_origen(
        patente=None, instante_salida=None, proveedor_posicion=None,
        plantas=plantas, textos_documento=textos,
        codigo_planta_mobile=codigo_planta_mobile, categoria_documento=categoria_documento,
        destino_texto=despachar_a_crudo,
    )
    if planta is None:
        resultado["estado_ruta"] = EstadoRuta.ORIGEN_NO_DETERMINADO.value
        resultado["motivo_ruta"] = motivo_origen
        return resultado

    resultado["planta_origen_id"] = planta.planta_id
    resultado["planta_origen_nombre"] = planta.nombre
    resultado["origen_determinado_por"] = determinado_por
    resultado["evidencia_origen"] = evidencia_origen

    if not despachar_a_crudo:
        return resultado
    if proveedor_rutas is None:
        resultado["estado_entrega"] = "SIN_PROVEEDOR_RUTAS"
        return resultado

    ruta_entrega = calcular_ruta_entrega_para_viaje(
        despachar_a_crudo=despachar_a_crudo,
        patente=None, instante_salida=None, plantas=plantas,
        proveedor_posicion=None, proveedor_rutas=proveedor_rutas,
        textos_documento=textos, perfil=perfil,
        codigo_planta_mobile=codigo_planta_mobile, categoria_documento=categoria_documento,
        destinos_confirmados=destinos_confirmados,
        proveedor_geocodificacion_fallback=proveedor_geocodificacion_fallback,
        base_geografica_local=base_geografica_local,
        destinos_relacion_confirmada=destinos_relacion_confirmada,
    )
    resultado["direccion_entrega"] = ruta_entrega.direccion_entrega_geocodificada
    resultado["localidad_entrega"] = ruta_entrega.localidad_entrega
    resultado["region_entrega"] = ruta_entrega.region_entrega
    resultado["codigo_pais"] = ruta_entrega.codigo_pais
    resultado["codigo_unidad"] = ruta_entrega.codigo_unidad
    resultado["codigo_contexto"] = ruta_entrega.codigo_contexto
    resultado["distancia_km"] = ruta_entrega.distancia_km
    resultado["duracion_min"] = ruta_entrega.duracion_min
    resultado["proveedor_ruta"] = ruta_entrega.proveedor_ruta
    resultado["estado_ruta"] = ruta_entrega.estado_ruta
    resultado["motivo_ruta"] = ruta_entrega.motivo_ruta
    resultado["estado_entrega"] = (
        "RESUELTO" if ruta_entrega.direccion_entrega_geocodificada else "REVISAR"
    )
    # Bloque F: la contradicción contra la comuna documental (p. ej.
    # "Angol" cuando el documento dice "SAN BERNARDO") ya se valida DENTRO
    # de `calcular_ruta_entrega_para_viaje` -- vía
    # `resolver_destino_entrega_validado`, ANTES de calcular ninguna ruta
    # -- así que `ruta_entrega` ya llega limpia (sin etiqueta/localidad/
    # región cuando hubo contradicción, con `motivo_ruta` explicando por
    # qué). No se repite la regla aquí -- un solo lugar, sin arquitectura
    # paralela.
    return resultado
