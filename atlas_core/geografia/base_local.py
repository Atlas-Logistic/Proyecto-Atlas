"""GEOGRAFÍA 2C -- BASE GEOGRÁFICA LOCAL (Región Metropolitana primero).

Conocimiento geográfico PROPIO de Atlas, costo incremental $0: un backend
local, persistente y determinista que responde "¿esta calle + número
existe en esta comuna?" con EVIDENCIA ESTRUCTURADA. Nunca es autoridad
ciega -- es UNA fuente de evidencia más, al mismo nivel que un destino ya
CONFIRMADO o la comuna que el propio documento nombra:

  * NUNCA inventa coordenadas -- una fila sin ``lon``/``lat`` reales
    (situación por defecto mientras no exista un PBF importado) devuelve
    ``coordenadas=None``, jamás un centroide;
  * NUNCA acepta un número distinto -- la única equivalencia numérica es
    la regla segura de ceros a la izquierda ya calibrada en GEOGRAFÍA 2A
    (``"0100" == "100"``, ``"0015" == "15"``; ``"15" != "1545"``);
  * preserva el número TAL CUAL se almacenó (``TEXT``), con sus ceros
    iniciales;
  * funciona aunque el archivo aún no exista (sin PBF descargado):
    ``disponible()`` devuelve ``False`` y toda consulta responde
    ``NO_ENCONTRADO`` con motivo explícito -- nunca un ``crash``.

Distingue el desenlace de matcheo del string -- ``EXACTA`` /
``NORMALIZADA`` / ``MULTIPLE`` / ``NO_ENCONTRADO`` (``EstadoConsultaLocal``)
-- y, encima, el desenlace de ALTO NIVEL para el flujo
(``EvidenciaGeoLocal.resultado``): ``DIRECCION_EXACTA`` (calle + número
confirmados, con coordenada real), ``CALLE_CONOCIDA_NUMERO_NO_EN_BASE``
(la calle existe en la comuna pero ese número no -- NUNCA aporta
coordenada), ``CALLE_NO_ENCONTRADA`` y ``MULTIPLE``.

Preparado para OSM y para el maestro territorial INE sin rediseñar el
Motor: el esquema SQLite trae ``lon``/``lat`` opcionales, ``fuente`` y
(GEOGRAFÍA 2C.3) ``ref_externa`` (gid INE / id OSM, trazabilidad) y
``alias`` (alias INE -- se almacena, NUNCA participa en la resolución)
por fila; cualquier importador offline sólo llama a ``importar_filas``,
que consume el iterable en CHUNKS (millones de filas sin cargar todo en
RAM). El contrato público (``BaseGeograficaLocal``) y ``consultar`` no
cambian.

GEOGRAFÍA 2C.4 -- la PERSISTENCIA preserva la MULTIPLICIDAD de
coordenadas por dirección: la PK incluye ``ref_externa`` (v3), de modo
que dos observaciones de la MISMA ``(comuna, calle, numero)`` con gid
distinto conviven en la tabla (auditables) en vez de que "la última
fila" pise a las demás por ``INSERT OR REPLACE``. En la CONSULTA, varias
observaciones que representan el MISMO punto -- duplicado exacto o
coordenadas dentro de la misma celda de ``_celda_espacial`` (rejilla
determinista de ~1e-4°) -- se colapsan a un candidato; si las
coordenadas son materialmente distintas, la consulta devuelve
``MULTIPLE`` con un candidato por punto, nunca uno elegido por orden.

GEOGRAFÍA 2C.5 -- ``cargar_base_geografica_local_ine()`` cablea la base
INE v3 al runtime de resolución de destino: sólo se usa si está
provisionada en la ruta canónica Y es esquema v3 (``esquema_v3_
compatible()``) Y tiene filas; en cualquier otro caso devuelve ``None`` y
Atlas sigue con su fallback actual, sin bloquear nada. Un
``DIRECCION_EXACTA`` con coordenada real puede aportar esa coordenada al
flujo (ver ``rutas.destino_entrega``); ``MULTIPLE`` conserva la
ambigüedad y ``CALLE_CONOCIDA``/``CALLE_NO_ENCONTRADA`` nunca inventan
coordenada ni convierten ausencia de fuente en inexistencia.

GEOGRAFÍA 3 -- ``consultar_sin_comuna`` resuelve REGIÓN-WIDE cuando el
documento no fija comuna y ninguna evidencia confiable la aporta (el
patrón real de una guía nueva: "CARMEN MENA 529" a secas). Busca la
calle en TODA la base y sólo devuelve ``DIRECCION_EXACTA`` -- coordenada
utilizable -- si el número consultado cae, bajo la regla segura de
ceros, en EXACTAMENTE una comuna y un único punto espacial. Con la calle
en >=2 comunas, o el número en >=2 puntos, devuelve ``MULTIPLE`` (nunca
elige); sin número se abstiene. El índice ``ix_direcciones_calle_numero``
(en ``_DDL``; se crea best-effort al cargar una base ya provisionada)
hace de esa consulta un acceso por índice y no un full scan.

Lo que ESTE bloque NO hace todavía: interpolar numeración ni calcular
centroides.
"""
from __future__ import annotations

import math
import re
import sqlite3
import sys
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path
from typing import Iterable, Mapping, Protocol, runtime_checkable

from .modelos import EstadoNormalizacion
from .motor import texto_normalizado

NOMBRE_ARCHIVO_PREDETERMINADO = "base_local_rm.sqlite"
# v2 (GEOGRAFÍA 2C.3): + columnas ``ref_externa`` / ``alias``.
# v3 (GEOGRAFÍA 2C.4): ``ref_externa`` entra en la PK -> varias
#     observaciones de la misma ``(comuna, calle, numero)`` conviven en
#     la tabla en vez de colapsar a una por ``INSERT OR REPLACE``.
VERSION_ESQUEMA = 3
# Tamaño de lote para la escritura en streaming -- millones de filas
# (maestro INE) sin materializar toda la lista en memoria.
TAMANO_CHUNK_IMPORT = 50_000

# Palabras estructurales de dirección que NO discriminan una calle (una
# consulta "CALLE LOS OLMOS" y un registro "LOS OLMOS" son la misma
# calle). Subconjunto deliberadamente pequeño de las de ``cl.py`` --
# sólo los prefijos de vía que en la práctica se anteponen u omiten.
# Ampliar a formas abreviadas ("AVDA" <-> "AVENIDA") es un bloque 2C
# posterior, no esta base mínima.
_PREFIJOS_ESTRUCTURALES = frozenset({
    "CALLE", "AVENIDA", "AV", "AVDA", "PASAJE", "PJE", "CAMINO", "RUTA",
    "DIAGONAL", "COSTANERA", "ALAMEDA",
})

_PATRON_NUMERO = re.compile(r"\b(\d{1,6})\b")


class EstadoConsultaLocal(str, Enum):
    """Desenlace de una consulta a la base local -- mismo vocabulario
    cerrado que el resto de la autoridad geográfica de Atlas."""

    EXACTA = "EXACTA"
    NORMALIZADA = "NORMALIZADA"
    MULTIPLE = "MULTIPLE"
    NO_ENCONTRADO = "NO_ENCONTRADO"


def numero_equivalente_seguro(a: str, b: str) -> bool:
    """``True`` si ``a`` y ``b`` son el MISMO número de casa bajo la única
    equivalencia segura ya calibrada en GEOGRAFÍA 2A: dos tokens
    PURAMENTE numéricos que sólo difieren en ceros a la izquierda
    (``"0100"`` == ``"100"``, ``"0015"`` == ``"15"``).

    Nunca colapsa valores distintos (``"15"`` != ``"1545"``) ni formas
    alfanuméricas (``"0114B"``). La ausencia de número de un lado NUNCA
    es coincidencia (ausencia != igualdad)."""
    a = str(a or "").strip()
    b = str(b or "").strip()
    if not a or not b:
        return False
    if a == b:
        return True
    if a.isdigit() and b.isdigit():
        return int(a) == int(b)
    return False


@dataclass(frozen=True)
class DireccionLocal:
    """Un registro de la base local -- una calle (y opcionalmente un
    número) dentro de una comuna real."""

    codigo_comuna: str
    comuna_canonica: str
    calle_canonica: str
    calle_normalizada: str
    numero: str = ""            # "" -> la base sólo conoce la calle
    numero_coincide: bool = False   # respecto del número consultado
    # (lon, lat) SÓLO si la fila trae coordenadas reales; None mientras
    # no exista un import OSM/INE -- nunca un centroide sintético.
    coordenadas: tuple[float, float] | None = None
    fuente: str = ""
    # GEOGRAFÍA 2C.3 -- trazabilidad. ``ref_externa``: gid INE / id OSM.
    # ``alias``: alias INE (se conserva, NUNCA se usa para resolver).
    ref_externa: str = ""
    alias: str = ""

    def a_dict(self) -> dict[str, object]:
        return {
            "codigo_comuna": self.codigo_comuna,
            "comuna_canonica": self.comuna_canonica,
            "calle_canonica": self.calle_canonica,
            "calle_normalizada": self.calle_normalizada,
            "numero": self.numero,
            "numero_coincide": self.numero_coincide,
            "longitud": self.coordenadas[0] if self.coordenadas else None,
            "latitud": self.coordenadas[1] if self.coordenadas else None,
            "fuente": self.fuente,
            "ref_externa": self.ref_externa,
            "alias": self.alias,
        }


@dataclass(frozen=True)
class EvidenciaGeoLocal:
    """Evidencia estructurada devuelta por la base local. ``resuelto`` NO
    existe a propósito: la base APORTA evidencia, nunca decide la ruta."""

    estado: EstadoConsultaLocal
    consulta: Mapping[str, str] = field(default_factory=dict)
    candidatos: tuple[DireccionLocal, ...] = ()
    disponible: bool = True
    motivo: str = ""
    codigo_comuna: str = ""

    @property
    def encontrada(self) -> bool:
        """La calle fue reconocida en la comuna (exacta o normalizada).
        ``MULTIPLE`` y ``NO_ENCONTRADO`` no cuentan como reconocimiento
        accionable."""
        return self.estado in (EstadoConsultaLocal.EXACTA, EstadoConsultaLocal.NORMALIZADA)

    @property
    def numero_confirmado(self) -> bool:
        """``True`` SÓLO si hay EXACTAMENTE un candidato y su número
        coincide con el consultado bajo la regla segura -- nunca con
        ``MULTIPLE``, nunca aceptando un número distinto, nunca cuando la
        consulta no traía número."""
        return (
            self.encontrada
            and len(self.candidatos) == 1
            and self.candidatos[0].numero_coincide
        )

    @property
    def calle_conocida(self) -> bool:
        """La calle existe en la comuna (aunque el número no esté). NUNCA
        implica dirección resuelta ni coordenada utilizable."""
        return self.encontrada

    @property
    def resultado(self) -> str:
        """Desenlace de alto nivel, vocabulario cerrado (GEOGRAFÍA 2C.3):
        ``DIRECCION_EXACTA`` / ``CALLE_CONOCIDA_NUMERO_NO_EN_BASE`` /
        ``CALLE_NO_ENCONTRADA`` / ``MULTIPLE`` / ``SIN_DATO``."""
        if self.numero_confirmado:
            return "DIRECCION_EXACTA"
        if self.estado == EstadoConsultaLocal.MULTIPLE:
            return "MULTIPLE"
        if self.encontrada:
            return "CALLE_CONOCIDA_NUMERO_NO_EN_BASE"
        if self.motivo in ("CALLE_NO_ENCONTRADA_EN_COMUNA", "CALLE_NO_ENCONTRADA_EN_REGION"):
            return "CALLE_NO_ENCONTRADA"
        return "SIN_DATO"

    def a_dict(self) -> dict[str, object]:
        return {
            "estado": self.estado.value,
            "resultado": self.resultado,
            "consulta": dict(self.consulta),
            "disponible": self.disponible,
            "motivo": self.motivo,
            "codigo_comuna": self.codigo_comuna,
            "encontrada": self.encontrada,
            "calle_conocida": self.calle_conocida,
            "numero_confirmado": self.numero_confirmado,
            "candidatos": [c.a_dict() for c in self.candidatos],
        }


@runtime_checkable
class BaseGeograficaLocal(Protocol):
    """Contrato para consultar una base geográfica local. Cualquier
    backend (SQLite hoy, un índice derivado de OSM mañana) que cumpla
    esta forma puede participar en el flujo geográfico sin tocar el
    Motor."""

    nombre: str
    version: str

    def disponible(self) -> bool:
        """``True`` sólo si la base existe y tiene al menos una fila --
        nunca lanza."""
        ...

    def consultar(self, *, comuna: str, calle: str, numero: str = "") -> EvidenciaGeoLocal:
        """Evidencia estructurada para ``comuna`` + ``calle`` (+ ``numero``
        opcional). Nunca lanza; nunca inventa coordenadas; nunca acepta un
        número distinto."""
        ...


def _norma_texto(valor: str) -> str:
    return texto_normalizado(valor)


def _sin_prefijo_estructural(calle_normalizada: str) -> str:
    tokens = calle_normalizada.split()
    if len(tokens) >= 2 and tokens[0] in _PREFIJOS_ESTRUCTURALES:
        return " ".join(tokens[1:])
    return calle_normalizada


def _coordenadas_de_fila(lon: object, lat: object) -> tuple[float, float] | None:
    if lon is None or lat is None:
        return None
    try:
        lon_f = float(lon)
        lat_f = float(lat)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lon_f) and math.isfinite(lat_f)):
        return None
    return (lon_f, lat_f)


# GEOGRAFÍA 2C.4 -- criterio ESPACIAL explícito y determinista para
# decidir si dos observaciones de la misma dirección son "el mismo
# punto": se redondea cada coordenada a una rejilla de 1e-4 grados
# (~9 m en longitud y ~11 m en latitud a la latitud de la RM) y dos
# observaciones son el MISMO punto si, y sólo si, caen en la MISMA celda.
#
# Se eligió una rejilla (cuantización) y NO un umbral de distancia por
# pares porque la rejilla es transitiva y no depende del orden de
# llegada: "A ~ B" y "B ~ C" nunca dejan "A !~ C". Coordenada ausente
# NUNCA equivale a otra (ausencia != igualdad): una fila sin coordenada
# no aporta punto y jamás fabrica una coincidencia.
_GRILLA_ESPACIAL = 10_000  # 1 / 1e-4 grados


def _celda_espacial(coordenadas: tuple[float, float] | None) -> tuple[int, int] | None:
    """Celda de la rejilla determinista a la que pertenece ``coordenadas``
    (``None`` si no hay coordenada). Dos coordenadas con la misma celda se
    consideran EL MISMO punto."""
    if coordenadas is None:
        return None
    lon, lat = coordenadas
    return (round(lon * _GRILLA_ESPACIAL), round(lat * _GRILLA_ESPACIAL))


def _orden_representante(candidato: "DireccionLocal") -> tuple:
    """Clave TOTALMENTE determinista para elegir el representante de un
    conjunto de observaciones del mismo punto -- por ``ref_externa`` (gid
    INE / id OSM), luego número y calle canónica, luego la coordenada.
    NUNCA "la última fila"."""
    coord = candidato.coordenadas or (math.inf, math.inf)
    return (candidato.ref_externa, candidato.numero, candidato.calle_canonica, coord[0], coord[1])


class BaseGeograficaLocalSQLite:
    """Backend SQLite -- persistente, portable y testeable.

    * archivo ausente o vacío -> ``disponible() == False`` y toda consulta
      es ``NO_ENCONTRADO`` (``BASE_LOCAL_NO_PROVISIONADA``);
    * lectura por conexión ``mode=ro`` (uri) -- una consulta JAMÁS crea el
      archivo;
    * ``importar_filas`` es el ÚNICO camino de escritura -- lo usará el
      importador OSM/PBF del próximo bloque sin cambiar nada aquí.
    """

    nombre = "base_local_rm"
    version = f"sqlite-v{VERSION_ESQUEMA}"

    _DDL = (
        "CREATE TABLE IF NOT EXISTS meta ("
        " clave TEXT PRIMARY KEY, valor TEXT NOT NULL);",
        "CREATE TABLE IF NOT EXISTS direcciones ("
        " codigo_comuna     TEXT NOT NULL,"
        " calle_normalizada TEXT NOT NULL,"
        " numero            TEXT NOT NULL DEFAULT '',"
        " calle_canonica    TEXT NOT NULL,"
        " comuna_canonica   TEXT NOT NULL DEFAULT '',"
        " lon               REAL,"
        " lat               REAL,"
        " fuente            TEXT NOT NULL DEFAULT '',"
        " ref_externa       TEXT NOT NULL DEFAULT '',"
        " alias             TEXT NOT NULL DEFAULT '',"
        # ``ref_externa`` en la PK (v3): preserva varias observaciones de
        # la misma ``(comuna, calle, numero)`` con gid distinto. Filas sin
        # ``ref_externa`` (semilla / OSM) siguen colapsando como antes.
        " PRIMARY KEY (codigo_comuna, calle_normalizada, numero, ref_externa));",
        # Índice de "calle conocida en la comuna" (prefijo comuna+calle).
        # La consulta por comuna+calle+número usa directamente la PK.
        "CREATE INDEX IF NOT EXISTS ix_direcciones_comuna_calle"
        " ON direcciones (codigo_comuna, calle_normalizada);",
        # GEOGRAFÍA 3 -- índice para la resolución REGIÓN-WIDE (sin comuna):
        # ``consultar_sin_comuna`` filtra por ``calle_normalizada`` sobre
        # TODA la base; sin este índice sería un full scan de ~1.5M filas.
        "CREATE INDEX IF NOT EXISTS ix_direcciones_calle_numero"
        " ON direcciones (calle_normalizada, numero);",
    )
    # Columnas agregadas después de v1 -- se añaden por ALTER a una base
    # antigua abierta sin ``--reemplazar`` (nunca se pierde lo ya escrito).
    # NOTA v3: cambiar la PK exige reconstruir la tabla, así que una base
    # de esquema pre-v3 sólo se acepta con ``reemplazar=True`` (ver
    # ``importar_filas``); esas bases son regenerables y offline.
    _COLUMNAS_V2 = ("ref_externa", "alias")

    def __init__(self, ruta: str | Path | None = None) -> None:
        if ruta is not None:
            self.ruta = Path(ruta)
        else:
            from atlas_core.almacenamiento_portable import ruta_datos_privados

            self.ruta = ruta_datos_privados("geografia") / NOMBRE_ARCHIVO_PREDETERMINADO
        self._conn_lectura: sqlite3.Connection | None = None
        # Expresiones SELECT para las columnas v2, tolerando una base v1
        # (``''`` literal en su lugar). Se resuelve en la 1ª lectura.
        self._select_v2: str | None = None
        # GEOGRAFÍA 3 -- ``contar()`` recorre ~1.5M filas (``COUNT(*)`` sin
        # WHERE): cachear el resultado por instancia evita pagarlo en CADA
        # ``consultar``/``consultar_sin_comuna``. Se invalida en
        # ``_cerrar_lectura`` (que ``importar_filas`` llama al terminar).
        self._conteo_cache: int | None = None

    # ---- disponibilidad -------------------------------------------------

    def disponible(self) -> bool:
        return self.contar() > 0

    def contar(self) -> int:
        """Número de filas en ``direcciones`` (0 si la base no existe o no
        es legible). Nunca lanza."""
        if self._conteo_cache is not None:
            return self._conteo_cache
        if not self.ruta.exists():
            return 0
        try:
            fila = self._conexion_lectura().execute(
                "SELECT COUNT(*) FROM direcciones"
            ).fetchone()
        except sqlite3.Error:
            return 0
        self._conteo_cache = int(fila[0]) if fila else 0
        return self._conteo_cache

    def esquema_v3_compatible(self) -> bool:
        """``True`` sólo si la tabla ``direcciones`` tiene la PK v3
        (GEOGRAFÍA 2C.4: incluye ``ref_externa``, que preserva la
        multiplicidad de coordenadas por dirección). Una base v1/v2
        antigua -- o cualquier archivo ilegible -- da ``False``. Nunca
        lanza: es el guardián que impide cablear una base vieja al runtime
        como si fuera la nueva."""
        if not self.ruta.exists():
            return False
        try:
            conn = self._conexion_lectura()
            existe = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='direcciones'"
            ).fetchone()
            if existe is None:
                return False
            pk_cols = [f[1] for f in conn.execute("PRAGMA table_info(direcciones)") if f[5]]
        except sqlite3.Error:
            return False
        return "ref_externa" in pk_cols

    # ---- consulta -----------------------------------------------------

    def consultar(self, *, comuna: str, calle: str, numero: str = "") -> EvidenciaGeoLocal:
        comuna = str(comuna or "").strip()
        calle = str(calle or "").strip()
        numero = str(numero or "").strip()
        consulta = {"comuna": comuna, "calle": calle, "numero": numero}

        if not self.disponible():
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.NO_ENCONTRADO, consulta,
                disponible=False, motivo="BASE_LOCAL_NO_PROVISIONADA",
            )
        if not calle:
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.NO_ENCONTRADO, consulta, motivo="CALLE_NO_INFORMADA",
            )

        resuelta = self._resolver_comuna(comuna)
        if resuelta is None:
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.NO_ENCONTRADO, consulta, motivo="COMUNA_NO_RESUELTA",
            )
        codigo_comuna, comuna_canonica = resuelta

        try:
            conn = self._conexion_lectura()
        except sqlite3.Error:
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.NO_ENCONTRADO, consulta,
                disponible=False, motivo="BASE_LOCAL_NO_LEGIBLE",
            )

        calle_norm = _norma_texto(calle)
        filas = self._filas_por_calle(conn, codigo_comuna, calle_norm)
        normalizada = False
        if not filas:
            # Reintento seguro: quita un prefijo de vía no discriminante
            # de la consulta ("CALLE LOS OLMOS" -> "LOS OLMOS").
            calle_alt = _sin_prefijo_estructural(calle_norm)
            if calle_alt != calle_norm:
                filas = self._filas_por_calle(conn, codigo_comuna, calle_alt)
                normalizada = bool(filas)

        if not filas:
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.NO_ENCONTRADO, consulta,
                motivo="CALLE_NO_ENCONTRADA_EN_COMUNA", codigo_comuna=codigo_comuna,
            )

        candidatos = tuple(self._fila_a_direccion(f, numero) for f in filas)
        # GEOGRAFÍA 2C.4 -- varias observaciones (gid) de la MISMA
        # dirección que representan el MISMO punto se colapsan a un
        # candidato; las que están en celdas espaciales distintas se
        # conservan (aguas abajo -> MULTIPLE). Nunca se elige por orden.
        candidatos = self._colapsar_observaciones(candidatos)
        estado_calle = (
            EstadoConsultaLocal.NORMALIZADA
            if normalizada or not self._alguna_calle_verbatim(calle, filas)
            else EstadoConsultaLocal.EXACTA
        )

        if not numero:
            # Sin número consultado: la evidencia es a nivel de calle.
            if len(candidatos) == 1:
                return EvidenciaGeoLocal(
                    estado_calle, consulta, candidatos,
                    motivo="CALLE_RECONOCIDA_SIN_NUMERO_CONSULTADO", codigo_comuna=codigo_comuna,
                )
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.MULTIPLE, consulta, candidatos,
                motivo="CALLE_RECONOCIDA_CON_MULTIPLES_REGISTROS", codigo_comuna=codigo_comuna,
            )

        coincidentes = tuple(c for c in candidatos if c.numero_coincide)
        if len(coincidentes) == 1:
            return EvidenciaGeoLocal(
                estado_calle, consulta, coincidentes,
                motivo="DIRECCION_CON_NUMERO_CONFIRMADO", codigo_comuna=codigo_comuna,
            )
        if len(coincidentes) > 1:
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.MULTIPLE, consulta, coincidentes,
                motivo="NUMERO_EN_MULTIPLES_REGISTROS", codigo_comuna=codigo_comuna,
            )

        # Cero coincidencias de número: la CALLE existe en la comuna pero
        # ese número no está en la base. NUNCA se devuelve un número
        # distinto como coincidencia, NUNCA se marca la dirección como
        # resuelta y NUNCA se expone la coordenada de OTRO número como si
        # fuera la del consultado -- los candidatos van SIN coordenada
        # (evidencia de "calle conocida", no un punto). Se prefieren los
        # registros de sólo-calle (``numero == ""``); si no hay, se
        # listan los numerados sólo como contexto (número visible, sin
        # ``numero_coincide`` y sin coordenada).
        contexto_calle = tuple(
            replace(c, coordenadas=None) for c in (
                tuple(c for c in candidatos if not c.numero) or candidatos
            )
        )
        return EvidenciaGeoLocal(
            estado_calle, consulta, contexto_calle,
            motivo="CALLE_CONOCIDA_NUMERO_NO_EN_BASE", codigo_comuna=codigo_comuna,
        )

    def comuna_cubre_punto(
        self, *, comuna: str, latitud: float, longitud: float, radio_m: float,
    ) -> bool | None:
        """Sólo lectura -- ¿hay alguna dirección registrada de `comuna` a
        `radio_m` metros o menos del punto?

        `None` si no se puede afirmar nada: base ausente o ilegible, comuna
        no reconocida, o comuna sin ninguna dirección con coordenadas en la
        base (fuera de cobertura). `False` sólo cuando la comuna SÍ está
        cubierta y ninguna de sus direcciones queda cerca del punto. Nunca
        lanza y nunca decide nada por sí misma: es evidencia."""
        from math import asin, cos, radians, sin, sqrt

        try:
            latitud, longitud, radio_m = float(latitud), float(longitud), float(radio_m)
        except (TypeError, ValueError):
            return None
        if not self.ruta.exists():
            return None
        try:
            resuelta = self._resolver_comuna(comuna)
        except Exception:  # noqa: BLE001 -- evidencia opcional, nunca bloquea por error propio
            return None
        if resuelta is None:
            return None
        codigo_comuna = resuelta[0]
        delta_lat = radio_m / 111_000.0
        delta_lon = radio_m / (111_000.0 * max(cos(radians(latitud)), 0.01))
        try:
            conn = self._conexion_lectura()
            cubierta = conn.execute(
                "SELECT 1 FROM direcciones WHERE codigo_comuna = ? AND lat IS NOT NULL LIMIT 1",
                (codigo_comuna,),
            ).fetchone()
            if cubierta is None:
                return None
            filas = conn.execute(
                "SELECT lat, lon FROM direcciones WHERE codigo_comuna = ? AND lat BETWEEN ? AND ? "
                "AND lon BETWEEN ? AND ?",
                (codigo_comuna, latitud - delta_lat, latitud + delta_lat,
                 longitud - delta_lon, longitud + delta_lon),
            ).fetchall()
        except sqlite3.Error:
            return None
        for lat, lon in filas:
            la1, lo1, la2, lo2 = map(radians, (latitud, longitud, float(lat), float(lon)))
            h = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
            if 2 * 6_371_000 * asin(sqrt(h)) <= radio_m:
                return True
        return False

    def consultar_sin_comuna(self, *, calle: str, numero: str = "") -> EvidenciaGeoLocal:
        """GEOGRAFÍA 3 -- resolución REGIÓN-WIDE: el documento NO fija
        comuna y ninguna evidencia confiable la aporta (patrón real de una
        guía nueva). Busca ``calle`` en TODA la base y sólo devuelve
        ``DIRECCION_EXACTA`` -- coordenada utilizable -- si el ``numero``
        consultado resuelve, bajo la regla segura de ceros a la izquierda,
        a UNA sola comuna y UN solo punto espacial (``_celda_espacial``).

        Se ABSTIENE -- nunca inventa, nunca elige -- cuando:
          * no hay ``numero`` (una calle homónima repartida en varias
            comunas jamás se colapsa a un punto sin número);
          * la calle no existe en ninguna comuna (``CALLE_NO_ENCONTRADA``);
          * el número aparece en >=2 comunas o en >=2 puntos distintos de
            una misma comuna (``MULTIPLE``);
          * la calle existe pero ese número no (``CALLE_CONOCIDA_NUMERO_
            NO_EN_BASE`` -- sin coordenada).

        Nunca degrada la dirección a comuna, nunca acepta un número
        distinto, nunca convierte ausencia de fuente en inexistencia."""
        calle = str(calle or "").strip()
        numero = str(numero or "").strip()
        consulta = {"comuna": "", "calle": calle, "numero": numero}

        if not self.disponible():
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.NO_ENCONTRADO, consulta,
                disponible=False, motivo="BASE_LOCAL_NO_PROVISIONADA",
            )
        if not calle:
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.NO_ENCONTRADO, consulta, motivo="CALLE_NO_INFORMADA",
            )
        if not numero:
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.NO_ENCONTRADO, consulta,
                motivo="NUMERO_NO_INFORMADO_CONSULTA_SIN_COMUNA",
            )

        try:
            conn = self._conexion_lectura()
        except sqlite3.Error:
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.NO_ENCONTRADO, consulta,
                disponible=False, motivo="BASE_LOCAL_NO_LEGIBLE",
            )

        calle_norm = _norma_texto(calle)
        filas = self._filas_por_calle_region(conn, calle_norm)
        if not filas:
            calle_alt = _sin_prefijo_estructural(calle_norm)
            if calle_alt != calle_norm:
                filas = self._filas_por_calle_region(conn, calle_alt)
        if not filas:
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.NO_ENCONTRADO, consulta,
                motivo="CALLE_NO_ENCONTRADA_EN_REGION",
            )

        candidatos = tuple(self._fila_a_direccion(f, numero) for f in filas)
        coincidentes = tuple(c for c in candidatos if c.numero_coincide)
        if not coincidentes:
            # La calle existe en la región, pero ese número no -> NUNCA
            # aporta coordenada (evidencia de "calle conocida", no un punto).
            contexto_calle = tuple(
                replace(c, coordenadas=None) for c in (
                    tuple(c for c in candidatos if not c.numero) or candidatos
                )
            )
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.NORMALIZADA, consulta, contexto_calle,
                motivo="CALLE_CONOCIDA_NUMERO_NO_EN_BASE",
            )

        comunas = {c.codigo_comuna for c in coincidentes}
        if len(comunas) > 1:
            representantes: list[DireccionLocal] = []
            for cc in sorted(comunas):
                grupo = tuple(c for c in coincidentes if c.codigo_comuna == cc)
                representantes.extend(self._colapsar_observaciones(grupo))
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.MULTIPLE, consulta, tuple(representantes),
                motivo="NUMERO_EN_MULTIPLES_COMUNAS",
            )

        codigo_comuna = next(iter(comunas))
        colapsados = self._colapsar_observaciones(coincidentes)
        con_punto = tuple(c for c in colapsados if c.coordenadas is not None)
        if len(con_punto) > 1:
            return EvidenciaGeoLocal(
                EstadoConsultaLocal.MULTIPLE, consulta, con_punto,
                motivo="NUMERO_EN_MULTIPLES_PUNTOS", codigo_comuna=codigo_comuna,
            )
        unico = con_punto[0] if con_punto else colapsados[0]
        return EvidenciaGeoLocal(
            EstadoConsultaLocal.NORMALIZADA, consulta, (unico,),
            motivo="DIRECCION_CON_NUMERO_CONFIRMADO_REGION", codigo_comuna=codigo_comuna,
        )

    # ---- import (único camino de escritura) --------------------------

    def importar_filas(
        self,
        filas: Iterable[Mapping[str, object]],
        *,
        fuente: str = "",
        reemplazar: bool = False,
        meta: Mapping[str, object] | None = None,
        chunk: int = TAMANO_CHUNK_IMPORT,
    ) -> int:
        """Puebla la base consumiendo ``filas`` en STREAMING (lotes de
        ``chunk``: millones de filas sin materializar todo en RAM).

        Cada fila requiere ``comuna`` (nombre o código CUT) y ``calle``;
        acepta ``numero`` (str, se preservan ceros iniciales),
        ``lon``/``lat`` (sólo se guardan si ambos son finitos), ``fuente``,
        ``ref_externa`` (gid INE / id OSM) y ``alias``. Una comuna no
        resoluble o una calle no normalizable abortan con ``ValueError``
        -- el importador debe entregar filas ya limpias. Devuelve el
        número de filas ENVIADAS a la base (``INSERT OR REPLACE``; ahora
        la PK incluye ``ref_externa``, así que sólo re-importar el MISMO
        gid pisa una fila -- dos gid distintos de la misma dirección
        conviven y ``contar()`` los cuenta a ambos).

        Una base de esquema pre-v3 (PK sin ``ref_externa``) sólo se acepta
        con ``reemplazar=True`` -- cambiar la PK exige reconstruir la
        tabla y esas bases son regenerables offline.

        ``reemplazar=True`` vacía ``direcciones`` antes de insertar.
        ``meta`` persiste pares clave/valor de procedencia en la tabla
        ``meta`` (p. ej. corte del dataset, paquete, sha256)."""
        from atlas_core.geografia import cargar_geografia

        geografia = cargar_geografia("CL")
        cache_comuna: dict[str, tuple[str, str]] = {}

        def _preparar(cruda: Mapping[str, object]) -> tuple:
            comuna_valor = str(cruda.get("comuna", "")).strip()
            calle_valor = str(cruda.get("calle", "")).strip()
            if not calle_valor:
                raise ValueError("cada fila requiere 'calle'")
            resuelta = cache_comuna.get(comuna_valor)
            if resuelta is None:
                resuelta = self._resolver_comuna(comuna_valor, geografia=geografia)
                if resuelta is None:
                    raise ValueError(f"comuna no resoluble en fila: {comuna_valor!r}")
                cache_comuna[comuna_valor] = resuelta
            codigo_comuna, comuna_canonica = resuelta
            calle_norm = _norma_texto(calle_valor)
            if not calle_norm:
                raise ValueError(f"'calle' no normalizable: {calle_valor!r}")
            coords = _coordenadas_de_fila(cruda.get("lon"), cruda.get("lat"))
            return (
                codigo_comuna, calle_norm, str(cruda.get("numero", "")).strip(),
                calle_valor, comuna_canonica,
                coords[0] if coords else None, coords[1] if coords else None,
                str(cruda.get("fuente", "") or fuente).strip(),
                str(cruda.get("ref_externa", "")).strip(),
                str(cruda.get("alias", "")).strip(),
            )

        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.ruta))
        insert = (
            "INSERT OR REPLACE INTO direcciones"
            " (codigo_comuna, calle_normalizada, numero, calle_canonica,"
            "  comuna_canonica, lon, lat, fuente, ref_externa, alias)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )
        total = 0
        try:
            # Base regenerable: se prioriza velocidad de carga; si se
            # interrumpe, se vuelve a correr con --reemplazar.
            conn.execute("PRAGMA journal_mode = MEMORY")
            conn.execute("PRAGMA synchronous = OFF")
            # Migración de esquema pre-v3: la PK antigua NO incluía
            # ``ref_externa`` y colapsaba varias observaciones de la misma
            # ``(comuna, calle, numero)`` a una sola fila (perdía la
            # multiplicidad de coordenadas). Cambiar la PK exige rehacer
            # la tabla -> sólo se hace con ``reemplazar`` (bases
            # regenerables); si no, se aborta con un mensaje accionable.
            tabla_previa = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='direcciones'"
            ).fetchone()
            if tabla_previa is not None:
                pk_previa = [f[1] for f in conn.execute("PRAGMA table_info(direcciones)") if f[5]]
                if "ref_externa" not in pk_previa:
                    if reemplazar:
                        conn.execute("DROP TABLE direcciones")
                    else:
                        raise ValueError(
                            "base local de esquema anterior a v3 (PK sin "
                            "ref_externa): reimporte con reemplazar=True para "
                            "preservar la multiplicidad de coordenadas por dirección"
                        )
            for sentencia in self._DDL:
                conn.execute(sentencia)
            columnas = {fila[1] for fila in conn.execute("PRAGMA table_info(direcciones)")}
            for columna in self._COLUMNAS_V2:
                if columna not in columnas:
                    conn.execute(
                        f"ALTER TABLE direcciones ADD COLUMN {columna} TEXT NOT NULL DEFAULT ''"
                    )
            if reemplazar:
                conn.execute("DELETE FROM direcciones")
            lote: list[tuple] = []
            for cruda in filas:
                lote.append(_preparar(cruda))
                if len(lote) >= chunk:
                    conn.executemany(insert, lote)
                    conn.commit()
                    total += len(lote)
                    lote.clear()
            if lote:
                conn.executemany(insert, lote)
                total += len(lote)
            conn.execute(
                "INSERT OR REPLACE INTO meta (clave, valor) VALUES ('version_esquema', ?)",
                (str(VERSION_ESQUEMA),),
            )
            for clave, valor in dict(meta or {}).items():
                conn.execute(
                    "INSERT OR REPLACE INTO meta (clave, valor) VALUES (?, ?)",
                    (str(clave), str(valor)),
                )
            conn.commit()
        finally:
            conn.close()
        self._cerrar_lectura()
        return total

    def cerrar(self) -> None:
        self._cerrar_lectura()

    # ---- internos ---------------------------------------------------

    def _conexion_lectura(self) -> sqlite3.Connection:
        if self._conn_lectura is None:
            uri = f"file:{self.ruta.as_posix()}?mode=ro"
            self._conn_lectura = sqlite3.connect(uri, uri=True)
        return self._conn_lectura

    def _cerrar_lectura(self) -> None:
        if self._conn_lectura is not None:
            try:
                self._conn_lectura.close()
            except sqlite3.Error:
                pass
            self._conn_lectura = None
        self._select_v2 = None
        self._conteo_cache = None

    def _expr_columnas_v2(self, conn: sqlite3.Connection) -> str:
        """Devuelve ``ref_externa, alias`` si la tabla los tiene, o
        ``'' AS ref_externa, '' AS alias`` en una base v1 -- así una base
        anterior a GEOGRAFÍA 2C.3 sigue siendo consultable sin re-importar."""
        if self._select_v2 is None:
            try:
                columnas = {fila[1] for fila in conn.execute("PRAGMA table_info(direcciones)")}
            except sqlite3.Error:
                columnas = set()
            self._select_v2 = ", ".join(
                col if col in columnas else f"'' AS {col}" for col in self._COLUMNAS_V2
            )
        return self._select_v2

    def _filas_por_calle(self, conn: sqlite3.Connection, codigo_comuna: str, calle_norm: str) -> list[tuple]:
        return conn.execute(
            "SELECT codigo_comuna, calle_normalizada, numero, calle_canonica,"
            f" comuna_canonica, lon, lat, fuente, {self._expr_columnas_v2(conn)}"
            " FROM direcciones WHERE codigo_comuna = ? AND calle_normalizada = ?"
            # Orden TOTAL y estable -- ahora puede haber varias filas por
            # ``numero`` (v3): el desenlace no debe depender del orden de
            # inserción / del CSV importado.
            " ORDER BY numero, ref_externa, lon, lat",
            (codigo_comuna, calle_norm),
        ).fetchall()

    def _filas_por_calle_region(self, conn: sqlite3.Connection, calle_norm: str) -> list[tuple]:
        """GEOGRAFÍA 3 -- todas las filas de ``calle_norm`` en CUALQUIER
        comuna (usa ``ix_direcciones_calle_numero``). Orden total y estable
        -- el desenlace no depende del orden de inserción / del CSV."""
        return conn.execute(
            "SELECT codigo_comuna, calle_normalizada, numero, calle_canonica,"
            f" comuna_canonica, lon, lat, fuente, {self._expr_columnas_v2(conn)}"
            " FROM direcciones WHERE calle_normalizada = ?"
            " ORDER BY codigo_comuna, numero, ref_externa, lon, lat",
            (calle_norm,),
        ).fetchall()

    @staticmethod
    def _colapsar_observaciones(candidatos: tuple[DireccionLocal, ...]) -> tuple[DireccionLocal, ...]:
        """Colapsa observaciones REDUNDANTES de una misma dirección (mismo
        ``numero`` almacenado) que representan EL MISMO punto -- duplicado
        exacto o coordenadas en la misma celda de ``_celda_espacial`` -- a
        UN candidato determinista. Observaciones en celdas distintas se
        conservan (una por celda): esa es la ambigüedad REAL que aguas
        abajo produce ``MULTIPLE``. Las filas sin coordenada quedan
        subsumidas cuando la dirección ya tiene al menos un punto (no
        crean una ambigüedad falsa); si NINGUNA observación trae punto, la
        dirección es una sola (sólo-calle/número) y se deja un
        representante. El representante nunca es "la última fila": es el
        menor por ``_orden_representante``."""
        if len(candidatos) <= 1:
            return candidatos
        por_numero: dict[str, list[DireccionLocal]] = {}
        for c in candidatos:
            por_numero.setdefault(c.numero, []).append(c)
        salida: list[DireccionLocal] = []
        for grupo in por_numero.values():
            por_celda: dict[tuple[int, int], list[DireccionLocal]] = {}
            sin_coord: list[DireccionLocal] = []
            for c in grupo:
                celda = _celda_espacial(c.coordenadas)
                if celda is None:
                    sin_coord.append(c)
                else:
                    por_celda.setdefault(celda, []).append(c)
            if por_celda:
                for obs in por_celda.values():
                    salida.append(min(obs, key=_orden_representante))
            else:
                salida.append(min(sin_coord, key=_orden_representante))
        return tuple(salida)

    @staticmethod
    def _alguna_calle_verbatim(calle_consultada: str, filas: list[tuple]) -> bool:
        objetivo = " ".join(str(calle_consultada or "").split()).casefold()
        return any(
            " ".join(str(f[3] or "").split()).casefold() == objetivo for f in filas
        )

    @staticmethod
    def _fila_a_direccion(fila: tuple, numero_consultado: str) -> DireccionLocal:
        cc, calle_norm, numero, calle_can, comuna_can, lon, lat, fuente, ref_externa, alias = fila
        return DireccionLocal(
            codigo_comuna=str(cc),
            comuna_canonica=str(comuna_can or ""),
            calle_canonica=str(calle_can or ""),
            calle_normalizada=str(calle_norm or ""),
            numero=str(numero or ""),
            numero_coincide=bool(numero_consultado)
            and numero_equivalente_seguro(str(numero or ""), numero_consultado),
            coordenadas=_coordenadas_de_fila(lon, lat),
            fuente=str(fuente or ""),
            ref_externa=str(ref_externa or ""),
            alias=str(alias or ""),
        )

    @staticmethod
    def _resolver_comuna(comuna: str, *, geografia=None) -> tuple[str, str] | None:
        comuna = str(comuna or "").strip()
        if not comuna:
            return None
        if geografia is None:
            from atlas_core.geografia import cargar_geografia

            geografia = cargar_geografia("CL")
        directa = geografia.buscar_por_codigo(comuna)
        if directa is not None and directa.nivel == geografia.nivel_geocodificable:
            return directa.codigo, directa.nombre_canonico
        decision = geografia.normalizar(comuna, nivel=geografia.nivel_geocodificable)
        if (
            decision.estado in (EstadoNormalizacion.EXACTA, EstadoNormalizacion.NORMALIZADA_SEGURA)
            and decision.unidad is not None
        ):
            return decision.unidad.codigo, decision.unidad.nombre_canonico
        return None


def evidencia_local_para_direccion(
    base: BaseGeograficaLocal | None,
    texto_direccion: str,
    *,
    comuna: str = "",
) -> EvidenciaGeoLocal:
    """Adaptador de FLUJO: interpreta un ``DESPACHAR A`` crudo (calle +
    número + a veces comuna al final) y consulta la base local. Es el
    punto por el que la base "participa como evidencia" antes de que el
    flujo geográfico declare un fallo agotado.

    Nunca lanza: sin ``base`` o con la base no provisionada devuelve
    ``NO_ENCONTRADO``. ``comuna`` explícita (p. ej. la localidad de un
    candidato del geocodificador de respaldo) tiene prioridad sobre la
    que pudiera venir incrustada en el texto."""
    texto = str(texto_direccion or "").strip()
    comuna_final = str(comuna or "").strip()
    consulta_vacia = {"comuna": comuna_final, "calle": texto, "numero": ""}
    if base is None:
        return EvidenciaGeoLocal(
            EstadoConsultaLocal.NO_ENCONTRADO, consulta_vacia,
            disponible=False, motivo="SIN_BASE_LOCAL",
        )
    if not texto:
        return EvidenciaGeoLocal(
            EstadoConsultaLocal.NO_ENCONTRADO, consulta_vacia, motivo="SIN_TEXTO_DOCUMENTAL",
        )

    from atlas_core.geografia import cargar_geografia

    geografia = cargar_geografia("CL")
    numero_match = _PATRON_NUMERO.search(texto)
    numero = numero_match.group(1) if numero_match else ""

    base_calle = texto.split(",")[0]
    if not comuna_final:
        tokens = base_calle.split()
        for largo in (3, 2, 1):
            if len(tokens) <= largo:
                continue
            candidato = " ".join(tokens[-largo:])
            decision = geografia.normalizar(candidato, nivel=geografia.nivel_geocodificable)
            if decision.estado == EstadoNormalizacion.EXACTA and decision.unidad is not None:
                comuna_final = decision.unidad.nombre_canonico
                base_calle = " ".join(tokens[:-largo]).strip() or base_calle
                break
    else:
        # Quita la comuna del final del segmento de calle si está pegada.
        objetivo = _norma_texto(comuna_final)
        tokens = base_calle.split()
        for largo in (3, 2, 1):
            if len(tokens) > largo and _norma_texto(" ".join(tokens[-largo:])) == objetivo:
                base_calle = " ".join(tokens[:-largo]).strip() or base_calle
                break

    calle = base_calle
    if numero:
        calle = _PATRON_NUMERO.sub(" ", calle, count=1)
    calle = " ".join(calle.split())

    # GEOGRAFÍA 3 -- sin comuna (ni en el texto ni aportada por evidencia
    # confiable) pero con número: se intenta la resolución REGIÓN-WIDE
    # (`consultar_sin_comuna`), que sólo resuelve una dirección ÚNICA en
    # toda la RM y se abstiene ante cualquier ambigüedad. Un backend que
    # no la implemente (doble de test antiguo) cae al camino de siempre.
    if not comuna_final and numero:
        consultar_region = getattr(base, "consultar_sin_comuna", None)
        if callable(consultar_region):
            return consultar_region(calle=calle, numero=numero)

    return base.consultar(comuna=comuna_final, calle=calle, numero=numero)


# ---------------------------------------------------------------------------
# GEOGRAFÍA 2C.5 -- cableado seguro de la base territorial INE al runtime
# ---------------------------------------------------------------------------

# Nombre canónico del SQLite que genera ``importador_ine`` (2C.3/2C.4).
# Distinto de ``NOMBRE_ARCHIVO_PREDETERMINADO`` (base OSM): el runtime
# consume la base INE por su nombre propio y NUNCA confunde una con otra.
NOMBRE_ARCHIVO_INE = "base_local_rm_ine.sqlite"


def ruta_base_ine_predeterminada(*, raiz: "str | Path | None" = None) -> Path:
    """Ruta persistente/canónica de la base INE: ``<datos_privados>/
    geografia/base_local_rm_ine.sqlite``. Sólo calcula la ruta -- no crea
    nada, no comprueba existencia."""
    from atlas_core.almacenamiento_portable import ruta_datos_privados

    return ruta_datos_privados("geografia", raiz=Path(raiz) if raiz is not None else None) / NOMBRE_ARCHIVO_INE


def cargar_base_geografica_local_ine(
    *, ruta: "str | Path | None" = None, raiz: "str | Path | None" = None,
) -> "BaseGeograficaLocal | None":
    """Devuelve la base geográfica local INE lista para consultar por el
    runtime, o ``None`` si NO se puede usar de forma segura.

    Devuelve ``None`` -- y el runtime sigue con sus mecanismos/fallback
    actuales, sin bloquear nada -- cuando:
      * el archivo no existe todavía (base aún no provisionada);
      * el esquema NO es v3 (una base v1/v2 vieja: ``esquema_v3_
        compatible()`` es ``False`` -- nunca se cablea como si fuera la
        nueva, aunque esté en la ruta canónica);
      * la base está vacía o es ilegible (``disponible()`` es ``False``).

    Nunca lanza. Nunca crea el archivo (la consulta abre en modo ``ro``).

    GEOGRAFÍA 3 -- sobre una base YA provisionada (las nuevas ya lo traen
    por ``_DDL``) se crea, best-effort, el índice
    ``ix_direcciones_calle_numero`` que la resolución región-wide
    necesita; si el archivo es de sólo lectura o el índice ya existe, no
    pasa nada (nunca bloquea el cableado)."""
    destino = Path(ruta) if ruta is not None else ruta_base_ine_predeterminada(raiz=raiz)
    try:
        if not destino.is_file() and ruta is None and raiz is not None:
            # P0 rutas pendientes 11/12/2026 (493358/493359/493368): un lote
            # B1 corre sus acciones en una copia que no lleva la base INE
            # (318 MB, sólo lectura); sin esta lectura la ruta del destino
            # confirmado se calculaba sin rescate territorial y quedaba
            # MULTIPLES_UBICACIONES_DISPERSAS. Se lee la base de la raíz real
            # de esa copia, sólo mientras el lote está aislado. Sin importar
            # el módulo del lote si este proceso no lo usa.
            lote = sys.modules.get("atlas_core.transaccion_lote")
            real = lote.raiz_real_de_copia(raiz) if lote is not None else None
            if real is not None:
                destino = ruta_base_ine_predeterminada(raiz=real)
        if not destino.is_file():
            return None
        base = BaseGeograficaLocalSQLite(destino)
        if not base.esquema_v3_compatible():
            return None
        if not base.disponible():
            return None
        _asegurar_indice_calle_numero(destino)
        return base
    except (OSError, sqlite3.Error, ValueError):
        return None


def _asegurar_indice_calle_numero(destino: Path) -> None:
    """Crea ``ix_direcciones_calle_numero`` en una base INE ya provisionada
    (GEOGRAFÍA 3 -- resolución región-wide sin comuna). Best-effort: una
    base de sólo lectura, o un índice ya existente, no son error. Se hace
    en una conexión propia de corta vida -- ``CREATE INDEX IF NOT EXISTS``
    es un no-op barato cuando el índice ya está."""
    try:
        conn = sqlite3.connect(str(destino))
        try:
            conn.execute(
                "CREATE INDEX IF NOT EXISTS ix_direcciones_calle_numero"
                " ON direcciones (calle_normalizada, numero)"
            )
            conn.commit()
        finally:
            conn.close()
    except sqlite3.Error:
        pass
