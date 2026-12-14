"""Custodia del estado operacional confirmado en Cloud (protocolo 2 del lease).

Drive replica archivo por archivo y sin garantía de orden ni de plazo: tras un
relevo de escritor, la copia local puede estar atrasada, a medias, o recibir
más tarde archivos viejos que otro equipo no alcanzó a subir antes de
apagarse. El lease Cloud ya impide escritores simultáneos; esta custodia le
agrega la marca del último estado confirmado:

- Al cerrar su turno, el titular publica en Cloud la huella SHA-256 de cada
  archivo operacional que modificó y sube su contenido (R2, direccionado por
  huella). La confirmación es atómica y exige lease vigente y versión base.
- Al adquirir, y antes de cualquier escritura, el titular alinea su copia
  local con la marca: lo que difiere se restaura desde Cloud. Un contenido
  local nunca confirmado se copia antes a cuarentena local (no se pierde).
  Si no se logra la coincidencia exacta, el lease se libera sin escribir.
- Las escrituras se registran con un audit hook de Python (todas las
  escrituras del Motor ocurren en proceso) y en un diario local, para que un
  apagado inesperado se confirme al volver si nadie confirmó entre medio.
- Diario de recuperación remoto (P0.1): antes de la primera escritura de cada
  ruta, el diario del turno se sube a Cloud (objeto direccionado por huella) y
  su puntero se confirma en la misma marca, bajo la ruta reservada
  ``.atlas_custodia/diarios/<escritor_id>/<epoca>.json``. Queda ligado a la
  empresa (token Cloud y campo empresa_id), a la versión base y al turno
  (época del lease). Si no se logra persistir, la escritura se aborta. Al
  confirmar el turno, el puntero se anula en el mismo lote final; si el equipo
  desaparece, el diario sigue íntegro en Cloud y cualquier otro equipo de la
  empresa lo lee (``--diarios``). Ningún turno anula el diario de otro turno.
- Contenido recuperable (P0.2, diario formato 2): en el patrón temporal +
  os.replace el audit hook lee el temporal ya completo, lo sube a Cloud y lo
  anota en el diario ANTES del reemplazo; los borrados también. Una escritura
  directa (``open("a")``) queda pendiente hasta ``punto_de_control`` tras
  cerrar el archivo. ``--recuperar-turno`` aplica, desde otro escritor y bajo
  lease, el turno caído sólo con lo que hay en Cloud: todo o nada, sin pisar
  versiones posteriores ni perder o duplicar documentos del dataset, y cierra
  ese diario en el mismo lote que confirma los datos.
- Escritor sustituido (P0.3): el estado local del lease no autoriza nada.
  Cada escritura se valida en Cloud (publicación del diario, o renovación
  del lease si no hay nada nuevo que publicar) y exige que el destino tenga
  lo que el turno espera (lo último que escribió o la marca alineada): un
  contenido ajeno traído por Drive no se pisa ni se adopta. Al confirmar se
  publica la huella custodiada al escribir, no la que haya en la raíz.
- Raíz de trabajo aislada (P0.3.1, opt-in con ``raiz_publicada.json`` en la
  carpeta local de la empresa): el Motor escribe en una raíz local fuera de
  Drive; la raíz publicada (Drive) recibe sólo lo que Cloud confirmó (tras
  cada lote) y los reportes/respaldos de turnos confirmados. Ningún dato de
  un turno sin confirmar llega a Drive ni a otro escritor. La raíz publicada
  no se usa para escribir.

`reportes/`, `respaldos/` y `backups/` quedan fuera: cada escritura crea una
carpeta con marca de tiempo única, nunca reemplaza contenido previo.
"""
from __future__ import annotations

import contextlib
import csv
import hashlib
import gzip
import http.client
import io
import json
import logging
import os
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from atlas_core.medicion_etapas import en_etapa

# 3 (P0.5): Motor con diario remoto, custodia de contenido, escritor
# sustituido, raíz aislada y compuerta de versión. Con protocolo_minimo=3 en
# el Worker, un Motor anterior (que no respeta nada de eso) no obtiene lease.
PROTOCOLO = 3
EXCLUIDOS_PRIMER_NIVEL = frozenset({
    "reportes", "respaldos", "backups", "_respaldos_desarrollo", "historico_pre_infra_s2", "investigacion",
    ".atlas_custodia",
})
# Rutas de la marca que no son archivos operacionales: nunca se restauran a la
# raíz ni se comparan con ella (diarios de recuperación de los turnos).
PREFIJO_CUSTODIA = ".atlas_custodia/"
CARPETA_DIARIOS = ".atlas_custodia/diarios"
TIPO_DIARIO = "ATLAS_DIARIO_RECUPERACION"
# Formato 2 (P0.2): además de las rutas, la huella del contenido escrito, ya
# subido a Cloud antes de hacerse visible en la raíz. El 1 (acbe227) sólo se lee.
FORMATO_DIARIO = 2
FORMATOS_LEGIBLES = (1, 2)
RUTA_DATASET = "operacion/actual/analisis_completo_guias.csv"
# Bloqueos de recuperación que no cambian con el tiempo para el mismo diario.
BLOQUEOS_PERMANENTES = frozenset({"DIARIO_SIN_CONTENIDO", "CONTENIDO_NO_CUSTODIADO", "VERSION_POSTERIOR",
                                  "PERDERIA_DOCUMENTOS", "INTEGRIDAD"})
CARPETA_RECUPERACIONES = "operacion/actual/recuperaciones_turno"
# Línea base de la activación: archivos mutables que la operación reescribe.
SEMILLA_CARPETAS = ("operacion/actual", "operacion/procesamiento", "catalogos_privados", "fichas_digitales")
SEMILLA_ENVIOS = "operacion/mobile/envios"
# Lotes chicos: el Worker consulta R2/D1 por elemento y cada solicitud debe
# terminar dentro del timeout del cliente y de los límites por solicitud.
LOTE_CONFIRMACION = 50
LOTE_CONSULTA = 50
# Descarga de objetos (P0 10/12, OFICINA en hotspot de ~1 Mbit/s): el timeout
# de urllib es por operación de socket, no total; un cuerpo que gotea nunca
# vencía y, sin señal de avance, una alineación lenta parecía colgada. Cada
# descarga tiene ahora un plazo total finito según su tamaño declarado y
# exige recibir exactamente ese tamaño.
BLOQUE_DESCARGA = 256 * 1024
CAUDAL_MINIMO_DESCARGA = 8 * 1024          # bytes/s; OFICINA midió ~95 KB/s
PLAZO_BASE_DESCARGA = 60.0                 # s, además del tiempo por tamaño
PLAZO_MAXIMO_DESCARGA = 30 * 60.0          # s; también sin Content-Length
AVISO_PROGRESO_DESCARGA = 10.0             # s entre avisos de una descarga
MAX_BYTES_OBJETO = 95 * 1024 * 1024       # MAX_BYTES_OBJETO_ESTADO del Worker
# Inactividad del socket en descargas (no en subidas, que siguen con 120 s):
# el Worker entrega cabeceras en <1 s; OFICINA registró pausas del enlace que
# sólo se reintentaban tras 120 s sin datos.
INACTIVIDAD_DESCARGA = 60.0

log = logging.getLogger(__name__)


class DescargaExcedida(TimeoutError):
    """Descarga de objeto sin terminar dentro de su plazo total (transitoria)."""


class DescargaTruncada(ConnectionError):
    """Cuerpo recibido distinto del Content-Length declarado (transitoria)."""


def plazo_descarga(esperado: int | None) -> float:
    if esperado is None or esperado < 0:
        return PLAZO_MAXIMO_DESCARGA
    return min(PLAZO_MAXIMO_DESCARGA, PLAZO_BASE_DESCARGA + esperado / CAUDAL_MINIMO_DESCARGA)


class EstadoNoVerificado(RuntimeError):
    """La copia local no coincide con la marca de Cloud: no se escribe."""


class DiarioNoPersistido(EstadoNoVerificado):
    """El diario del turno no quedó en Cloud: la escritura no debe ocurrir."""


class MotorIncompatible(EstadoNoVerificado):
    """La versión publicada exige un nivel de custodia mayor que el de este
    Motor (P0.5): no escribe hasta actualizarse."""


class EscritorSustituido(DiarioNoPersistido):
    """El lease de este turno venció o lo tomó otro escritor (P0.3)."""


class ConfirmacionIncierta(DiarioNoPersistido):
    """Lote enviado a Cloud sin respuesta y sin poder determinar si quedó:
    será todo (lo completa la recuperación) o nada, nunca parcial."""


class ContenidoAjeno(EstadoNoVerificado):
    """El destino ya no contiene lo que este turno escribió o alineó: otro
    escritor (típicamente el anterior, replicado por Drive) lo cambió."""


def es_ruta_custodia(rel: str) -> bool:
    return rel.startswith(PREFIJO_CUSTODIA)


def operacionales(manifiesto: dict) -> dict:
    return {rel: sha for rel, sha in manifiesto.items() if not es_ruta_custodia(rel)}


def ruta_diario(escritor_id: str, epoca: int) -> str:
    return f"{CARPETA_DIARIOS}/{escritor_id}/{int(epoca)}.json"


def serializar_diario(diario: dict) -> bytes:
    return json.dumps(diario, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")


def interpretar_diario(rel: str, datos: bytes, sha: str) -> dict:
    """Diario remoto íntegro y coherente con su ruta, o EstadoNoVerificado."""
    if hashlib.sha256(datos).hexdigest() != sha:
        raise EstadoNoVerificado(f"diario {rel}: contenido no coincide con su huella")
    try:
        diario = json.loads(datos.decode("ascii"))
    except (UnicodeError, ValueError) as error:
        raise EstadoNoVerificado(f"diario {rel} ilegible: {error}") from error
    campos = {"tipo": str, "formato": int, "empresa_id": str, "escritor_id": str, "epoca": int,
              "lease_sha256": str, "version_base": int, "raiz": str, "abierto_en": str,
              "actualizado_en": str, "rutas": list, "huellas_base": dict}
    if isinstance(diario, dict) and diario.get("formato") == FORMATO_DIARIO:
        campos.update(contenido=dict, pendientes=list, cierra=list, recuperacion=dict)
    if not isinstance(diario, dict) or any(not isinstance(diario.get(c), t) for c, t in campos.items()):
        raise EstadoNoVerificado(f"diario {rel}: estructura inválida")
    if diario["tipo"] != TIPO_DIARIO or diario["formato"] not in FORMATOS_LEGIBLES:
        raise EstadoNoVerificado(f"diario {rel}: tipo o formato desconocido")
    if ruta_diario(diario["escritor_id"], diario["epoca"]) != rel:
        raise EstadoNoVerificado(f"diario {rel}: no corresponde a su turno")
    rutas = diario["rutas"]
    if (not all(isinstance(r, str) and rastreable(r) for r in rutas)
            or sorted(set(rutas)) != rutas or set(diario["huellas_base"]) != set(rutas)):
        raise EstadoNoVerificado(f"diario {rel}: rutas inválidas")
    if diario["formato"] == FORMATO_DIARIO:
        contenido, pendientes = diario["contenido"], diario["pendientes"]
        if (set(contenido) | set(pendientes) != set(rutas) or set(contenido) & set(pendientes)
                or sorted(set(pendientes)) != pendientes
                or not all(s is None or (isinstance(s, str) and len(s) == 64) for s in contenido.values())
                or not all(isinstance(c, str) and c.startswith(CARPETA_DIARIOS + "/") and c != rel for c in diario["cierra"])
                or not all(isinstance(r, str) and rastreable(r) and (s is None or (isinstance(s, str) and len(s) == 64))
                           for r, s in diario["recuperacion"].items())):
            raise EstadoNoVerificado(f"diario {rel}: contenido inválido")
    return diario


def identidades_dataset(datos: bytes) -> set[str]:
    """Columna ``archivo`` del dataset: única y completa, o EstadoNoVerificado."""
    csv.field_size_limit(max(csv.field_size_limit(), 100_000_000))
    try:
        lector = csv.DictReader(io.StringIO(datos.decode("utf-8-sig"), newline=""), delimiter=";", strict=True)
        if not lector.fieldnames or "archivo" not in lector.fieldnames:
            raise ValueError("falta columna archivo")
        resultado = set()
        for fila in lector:
            if None in fila or any(v is None for v in fila.values()):
                raise ValueError("fila incompleta")
            archivo = (fila.get("archivo") or "").strip()
            if not archivo or archivo in resultado:
                raise ValueError("identidad ausente o duplicada")
            resultado.add(archivo)
        return resultado
    except (UnicodeError, csv.Error, ValueError) as error:
        raise EstadoNoVerificado(f"dataset no verificable: {error}") from error


ARCHIVO_PUBLICACION = "raiz_publicada.json"
# Carpetas no custodiadas que el Motor sí lee entre equipos (reporte vigente,
# respaldos de acciones): se publican al confirmar y se traen si faltan.
PUBLICABLES_NO_CUSTODIADOS = ("reportes", "respaldos", "backups")
# Manifiesto que Desktop lee en la raíz publicada: nombra la carpeta del
# reporte vigente, que debe estar publicada ANTES que él (P0 02/12: G: quedó
# apuntando a un reporte que nunca llegó y Desktop abrió sin viajes).
RUTA_ESTADO_OPERACION = "operacion/actual/estado_operacion.json"


def carpeta_reporte_vigente(datos: bytes | None) -> str | None:
    """Ruta relativa segura de ``reporte_vigente`` en un estado_operacion.json."""
    try:
        valor = json.loads((datos or b"").decode("utf-8-sig")).get("reporte_vigente")
    except (ValueError, AttributeError, UnicodeDecodeError):
        return None
    if not isinstance(valor, str):
        return None
    partes = [p for p in valor.replace("\\", "/").split("/") if p not in ("", ".")]
    if len(partes) < 2 or partes[0] != "reportes" or ".." in partes or ":" in valor or valor.startswith(("/", "\\")):
        return None
    return "/".join(partes)


def ruta_configuracion_publicacion() -> Path:
    from atlas_core.raiz_publicada import ruta_configuracion
    return ruta_configuracion()


def configuracion_publicacion() -> dict | None:
    """P0.3.1. ``{"raiz_trabajo", "raiz_publicada"}`` de la empresa del
    proceso, o None (modo anterior: se escribe en la raíz que se reciba)."""
    from atlas_core.raiz_publicada import configuracion
    return configuracion(ruta_configuracion_publicacion())


def _misma_ruta(a, b) -> bool:
    from atlas_core.raiz_publicada import misma_ruta
    return misma_ruta(a, b)


def _publicable_no_custodiado(rel: str) -> bool:
    partes = rel.split("/")
    nombre = partes[-1].lower()
    return (len(partes) >= 2 and partes[0] in PUBLICABLES_NO_CUSTODIADOS and not nombre.endswith(".tmp")
            and not partes[-1].startswith(".atlas_lock_"))


def ruta_local() -> Path:
    # Dentro de LOCALAPPDATA/Atlas/cache: única carpeta local que la sesión
    # Desktop autoriza a escribir además de la raíz y los temporales.
    from atlas_core.aislamiento_empresas import base_local
    return base_local() / "cache" / "estado_confirmado"


def rastreable(rel: str) -> bool:
    partes = rel.split("/")
    if not partes or partes[0] in EXCLUIDOS_PRIMER_NIVEL:
        return False
    nombre = partes[-1]
    bajo = nombre.lower()
    return not (nombre.startswith(".atlas_lock_") or bajo.endswith(".tmp") or nombre.startswith("~$")
                or bajo == "desktop.ini" or ".atlas_restaurar." in nombre)


def sha256_archivo(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def _leer_json(ruta: Path, defecto):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defecto


def _escribir_json(ruta: Path, datos) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(f"{ruta.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    temporal.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    os.replace(temporal, ruta)


CODIGOS_TRANSITORIOS = frozenset({429, 500, 502, 503, 504})


def _http_de(error: BaseException):
    """HTTPError que originó ``error`` (directo o en su cadena), o None."""
    actual, vistos = error, 0
    while actual is not None and vistos < 5:
        if isinstance(actual, urllib.error.HTTPError):
            return actual
        actual, vistos = actual.__cause__ or actual.__context__, vistos + 1
    return None


def es_transitorio(error: BaseException) -> bool:
    """503/502/504/500/429 o falla de red/tiempo (P0 02/12, guía 488781).

    Una respuesta HTTP con otro código (400, 401, 404, 409, 413) es una
    decisión de Cloud, no un corte: nunca se reintenta."""
    http = _http_de(error)
    if http is not None:
        return http.code in CODIGOS_TRANSITORIOS
    actual, vistos = error, 0
    while actual is not None and vistos < 5:
        if isinstance(actual, (urllib.error.URLError, TimeoutError, ConnectionError)):
            return True
        actual, vistos = actual.__cause__ or actual.__context__, vistos + 1
    return False


def _correlacion(error: BaseException) -> str:
    http = _http_de(error)
    try:
        return str(http.headers.get("x-atlas-correlation-id") or "") if http is not None and http.headers else ""
    except Exception:  # noqa: BLE001 - diagnóstico best-effort
        return ""


class _AvanceAlineacion:
    """Señal de avance de una alineación (P0 10/12): un aviso al empezar y al
    terminar en el log del ciclo, y un archivo local reescrito por archivo y
    durante descargas largas, para distinguir una descarga lenta de un
    proceso detenido sin terminarlo. Nunca interrumpe la alineación."""

    def __init__(self, ruta: Path, version: int, total: int) -> None:
        self.ruta, self.inicio = ruta, time.monotonic()
        self.datos = {"version": version, "total": total, "hechos": 0, "ruta": None, "recibidos": 0,
                      "esperado": None, "pid": os.getpid(), "inicio": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "estado": "EN_CURSO"}
        log.warning("Estado confirmado: alineando %d archivo(s) con la marca Cloud v%d (avance en %s)", total, version, ruta)
        self._escribir()

    def _escribir(self) -> None:
        try:
            self.datos["actualizado"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            _escribir_json(self.ruta, self.datos)
        except OSError:
            pass

    def archivo(self, rel: str) -> None:
        if self.datos["ruta"] is not None:
            self.datos["hechos"] += 1
        self.datos.update(ruta=rel, recibidos=0, esperado=None)
        self._escribir()

    def descarga(self, _sha: str, recibidos: int, esperado: int | None) -> None:
        self.datos.update(recibidos=recibidos, esperado=esperado)
        self._escribir()

    def terminar(self, restaurados: int, borrados: int) -> None:
        self.datos.update(hechos=self.datos["total"], ruta=None, recibidos=0, esperado=None, estado="TERMINADA")
        self._escribir()
        log.warning("Estado confirmado: alineación terminada en %.0f s (%d restaurado(s), %d borrado(s))",
                    time.monotonic() - self.inicio, restaurados, borrados)


class ClienteEstado:
    """Endpoints /api/motor/estado/* del Worker, mismo token que el lease.

    Reintentos acotados (P0 02/12): un 503 aislado de Cloud al subir un objeto
    del diario detenía una corrección B1 a mitad de su publicación. Sólo se
    reintentan operaciones idempotentes ante fallas transitorias:

    - lecturas (manifiesto, conocidos, faltantes, descarga de objetos);
    - subida de objetos: direccionados por SHA-256, el Worker no reescribe un
      objeto presente y verifica la huella, así que repetirla no cambia nada;
    - confirmación: NO se repite a ciegas. Tras una falla transitoria se lee
      la marca: si ya avanzó con exactamente este lote, la confirmación
      ocurrió (se devuelve esa versión); si sigue en la versión base, se
      reintenta (el Worker exige lease vigente y versión base, así que un
      reintento nunca publica dos veces); en otro caso, EstadoNoVerificado.

    Cualquier otra respuesta HTTP no se reintenta. Agotados los intentos, el
    error original sube: la custodia sigue sin escribir sin respaldo."""

    ESPERAS_REINTENTO: tuple[float, ...] = (0.5, 1.5, 4.0)

    def __init__(self, base_url: str, token_motor: str, timeout: float) -> None:
        self.base_url = base_url
        self.token_motor = token_motor
        self.timeout = timeout
        self._dormir = time.sleep
        self._reloj = time.monotonic
        # Aviso opcional de avance de una descarga: (sha, recibidos, esperado|None).
        self.al_progresar = None

    def _registrar_reintento(self, operacion: str, intento: int, error: BaseException, *, agotado: bool) -> None:
        # Correlación con el registro del Worker (x-atlas-correlation-id, 00812c6).
        http = _http_de(error)
        entrada = {"evento": "cloud_estado_reintento", "fecha": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                   "operacion": operacion, "intento": intento, "agotado": agotado,
                   "http": http.code if http is not None else None, "correlacion_id": _correlacion(error),
                   "tipo": type(error.__cause__ or error).__name__}
        log.warning("Cloud estado transitorio: %s", json.dumps(entrada, ensure_ascii=False))
        try:
            ruta = ruta_local() / "reintentos_cloud.jsonl"
            ruta.parent.mkdir(parents=True, exist_ok=True)
            with open(ruta, "a", encoding="utf-8") as archivo:
                archivo.write(json.dumps(entrada, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def _con_reintentos(self, operacion: str, llamada):
        esperas = tuple(self.ESPERAS_REINTENTO)
        for intento in range(len(esperas) + 1):
            try:
                return llamada()
            except Exception as error:  # noqa: BLE001 - sólo se reintenta lo transitorio
                agotado = intento >= len(esperas)
                if not es_transitorio(error):
                    raise
                self._registrar_reintento(operacion, intento + 1, error, agotado=agotado)
                if agotado:
                    raise
                self._dormir(esperas[intento])
        raise AssertionError("inalcanzable")

    def _json(self, ruta, *, method="GET", body=None):
        from atlas_core.escritor_operativo import _json
        return _json(self.base_url, ruta, self.token_motor, method=method, body=body, timeout=self.timeout)

    def manifiesto(self) -> dict:
        return self._con_reintentos("manifiesto", lambda: self._json("/api/motor/estado/manifiesto"))

    def conocidos(self, consultas: list[list[str]]) -> list[bool]:
        salida: list[bool] = []
        for i in range(0, len(consultas), LOTE_CONSULTA):
            lote = consultas[i:i + LOTE_CONSULTA]
            salida += self._con_reintentos("conocidos", lambda: self._json(
                "/api/motor/estado/conocidos", method="POST", body={"consultas": lote}))["conocidos"]
        return salida

    def faltantes(self, huellas: list[str]) -> list[str]:
        salida: list[str] = []
        for i in range(0, len(huellas), LOTE_CONSULTA):
            lote = huellas[i:i + LOTE_CONSULTA]
            salida += self._con_reintentos("faltantes", lambda: self._json(
                "/api/motor/estado/faltantes", method="POST", body={"sha256": lote}))["faltantes"]
        return salida

    def _crudo(self, sha: str, *, method: str, data: bytes | None = None, lease_token: str = "", comprimido: bool = False) -> bytes:
        from atlas_core.escritor_operativo import ErrorEscritorOperativo, _url
        headers = {"Authorization": f"Bearer {self.token_motor}", "User-Agent": "Atlas-Estado-Confirmado/1.0",
                   "Content-Type": "application/octet-stream"}
        if lease_token:
            headers["X-Atlas-Lease"] = lease_token
        ruta = "objetos-gzip" if comprimido else "objetos"
        request = urllib.request.Request(_url(self.base_url, f"/api/motor/estado/{ruta}/{sha}"), method=method, data=data, headers=headers)
        try:
            espera = max(self.timeout, INACTIVIDAD_DESCARGA if method == "GET" else 120.0)
            with urllib.request.urlopen(request, timeout=espera) as response:
                if method != "GET":
                    return response.read()
                return self._leer_cuerpo(response, sha)
        except http.client.IncompleteRead as error:
            truncada = DescargaTruncada(f"cuerpo incompleto: {len(error.partial)} bytes")
            raise ErrorEscritorOperativo(f"Cloud estado {method} objeto {sha[:12]}: {truncada}") from truncada
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise ErrorEscritorOperativo(f"Cloud estado {method} objeto {sha[:12]}: {error}") from error

    def _leer_cuerpo(self, response, sha: str) -> bytes:
        """Lee por bloques con plazo total finito y tamaño exacto (P0 10/12)."""
        try:
            esperado = int(response.headers.get("Content-Length"))
        except (TypeError, ValueError):
            esperado = None
        inicio = self._reloj()
        limite = inicio + plazo_descarga(esperado)
        proximo_aviso = inicio + AVISO_PROGRESO_DESCARGA
        # read1: a lo más una lectura de socket, para revisar el plazo aunque
        # el cuerpo gotee (read(n) esperaría a completar el bloque).
        leer = getattr(response, "read1", None) or response.read
        partes, recibidos = [], 0
        while True:
            bloque = leer(BLOQUE_DESCARGA)
            if not bloque:
                break
            partes.append(bloque)
            recibidos += len(bloque)
            ahora = self._reloj()
            if recibidos > MAX_BYTES_OBJETO:
                raise DescargaTruncada(f"objeto mayor que el máximo del Worker ({recibidos} bytes)")
            if ahora > limite:
                raise DescargaExcedida(f"descarga sin terminar en {limite - inicio:.0f} s "
                                       f"({recibidos}/{esperado if esperado is not None else '?'} bytes)")
            if ahora >= proximo_aviso:
                proximo_aviso = ahora + AVISO_PROGRESO_DESCARGA
                self._avisar_progreso(sha, recibidos, esperado)
        if esperado is not None and recibidos != esperado:
            raise DescargaTruncada(f"recibidos {recibidos} de {esperado} bytes")
        return b"".join(partes)

    def _avisar_progreso(self, sha: str, recibidos: int, esperado: int | None) -> None:
        aviso = self.al_progresar
        if aviso is None:
            return
        try:
            aviso(sha, recibidos, esperado)
        except Exception:  # noqa: BLE001 - el aviso nunca interrumpe la descarga
            pass

    def subir(self, sha: str, datos: bytes, lease_token: str) -> None:
        comprimidos = gzip.compress(datos, compresslevel=6, mtime=0)
        if len(comprimidos) < len(datos):
            try:
                self._con_reintentos("subir_objeto_gzip", lambda: self._crudo(
                    sha, method="PUT", data=comprimidos, lease_token=lease_token, comprimido=True))
                return
            except Exception as error:
                http = _http_de(error)
                if http is None or http.code != 404:
                    raise
        self._con_reintentos("subir_objeto", lambda: self._crudo(sha, method="PUT", data=datos, lease_token=lease_token))

    def descargar(self, sha: str) -> bytes:
        return self._con_reintentos("descargar_objeto", lambda: self._crudo(sha, method="GET"))

    def _confirmacion_ya_aplicada(self, version_base: int, archivos: list[list]) -> int | None:
        """Tras una falla transitoria de /confirmar: None si la marca sigue en
        ``version_base`` (se puede reintentar); la versión si ya avanzó con
        exactamente este lote; EstadoNoVerificado en cualquier otro caso."""
        marca = self.manifiesto()
        version = int(marca.get("version") or 0)
        if version == version_base:
            return None
        if version != version_base + 1:
            raise EstadoNoVerificado("la marca avanzó durante una confirmación interrumpida; no se escribe")
        vigentes = {fila[0]: (fila[1], int(fila[2]) if len(fila) > 2 else None) for fila in marca.get("archivos") or []}
        for ruta, sha in archivos:
            if vigentes.get(ruta) != (sha, version):
                raise EstadoNoVerificado("la marca avanzó con otro contenido; no se escribe")
        return version

    def confirmar(self, lease_token: str, version_base: int, archivos: list[list]) -> int:
        cuerpo = {"lease_token": lease_token, "version_base": version_base, "archivos": archivos}
        esperas = tuple(self.ESPERAS_REINTENTO)
        for intento in range(len(esperas) + 1):
            try:
                respuesta = self._json("/api/motor/estado/confirmar", method="POST", body=cuerpo)
            except Exception as error:  # noqa: BLE001 - sólo se reintenta lo transitorio
                agotado = intento >= len(esperas)
                if not es_transitorio(error):
                    raise
                self._registrar_reintento("confirmar", intento + 1, error, agotado=agotado)
                aplicada = self._confirmacion_ya_aplicada(version_base, archivos)
                if aplicada is not None:
                    return aplicada
                if agotado:
                    raise
                self._dormir(esperas[intento])
                continue
            if respuesta.get("estado") != "CONFIRMADO":
                raise EstadoNoVerificado("confirmación de estado rechazada")
            return int(respuesta["version"])
        raise AssertionError("inalcanzable")


_activas: list["CustodiaEstado"] = []
PENDIENTE = "pendiente"
BORRADO = "borrado"
_local = threading.local()


def _dir_fd(valor):
    # Windows informa -1 cuando no hay dir_fd; sólo un descriptor real impide
    # conocer la ruta absoluta.
    return valor if isinstance(valor, int) and valor >= 0 else None


def _auditar(evento, args):
    if not _activas or getattr(_local, "dentro", False):
        return
    if evento == "open":
        ruta, modo, flags = args
        if not ((modo and any(c in modo for c in "wax+")) or
                (flags and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))):
            return
        # NamedTemporaryFile llama _io.open(dir, ..., opener=...) antes de
        # abrir el temporal real. El primer evento nombra el directorio, no
        # un archivo escrito; el segundo evento sí registra el archivo. Un
        # directorio existente tampoco puede abrirse como archivo escribible.
        # No aplicar esta excepción a renombres ni a rutas inexistentes.
        if not isinstance(ruta, int) and os.path.isdir(ruta):
            return
        # Escritura directa: el contenido final aún no existe (pendiente).
        destinos, dir_fd = [(ruta, PENDIENTE)], None
    elif evento == "os.rename":
        # El origen ya tiene el contenido completo: se custodia antes de que
        # aparezca en el destino (patrón temporal + os.replace del Motor).
        destinos = [(args[1], ("origen", args[0])), (args[0], BORRADO)]
        dir_fd = _dir_fd(args[2]) if _dir_fd(args[2]) is not None else _dir_fd(args[3])
        # El diario formato 2 custodia archivos, no árboles completos. No
        # permitir un movimiento de directorio que podría ocultar sus hijos.
        if dir_fd is None and os.path.isdir(args[0]):
            for custodia in tuple(_activas):
                rel = custodia._rel(args[0])
                destino = custodia._rel(args[1])
                if any(r is not None and rastreable(r) for r in (rel, destino)):
                    raise EstadoNoVerificado("renombrar directorios custodiados no es recuperable")
    elif evento in {"os.remove", "os.truncate"}:
        destinos = [(args[0], BORRADO if evento == "os.remove" else PENDIENTE)]
        dir_fd = _dir_fd(args[1]) if len(args) > 1 and evento == "os.remove" else None
    elif evento == "os.rmdir":
        destinos, dir_fd = [], _dir_fd(args[1]) if len(args) > 1 else None
        for custodia in tuple(_activas):
            if dir_fd is not None or custodia.contiene(args[0]):
                custodia.borrado_sin_ruta = True
        return
    else:
        return
    _local.dentro = True
    try:
        for custodia in tuple(_activas):
            if dir_fd is not None:
                custodia.borrado_sin_ruta = True
                continue
            cambios = [(d, efecto) for d, efecto in destinos if d is not None and not isinstance(d, int)]
            if cambios:
                custodia.anotar(cambios)
    finally:
        _local.dentro = False


def punto_de_control_tras_escritura(ruta) -> bool:
    """Para escritores directos ya cerrados: nunca lanza (la escritura ya
    ocurrió; relanzar invitaría a reintentar y duplicar). Si falla, la ruta
    queda pendiente: el turno confirma igual al cerrar, pero otro equipo no
    podrá recuperarlo automáticamente si este equipo se pierde antes."""
    try:
        punto_de_control(ruta)
        return True
    except Exception as error:  # noqa: BLE001
        log.warning("Contenido de %s no custodiado tras escribir; recuperación remota bloqueada: %s", ruta, error)
        return False


def punto_de_control(ruta) -> None:
    """Tras CERRAR una escritura directa (``open("a")``/``open("w")`` sobre la
    ruta final), custodia su contenido ya completo. Sin custodia activa no
    hace nada. Si falla, la excepción se propaga: el llamador no debe dar la
    operación por persistida."""
    if not _activas or getattr(_local, "dentro", False):
        return
    _local.dentro = True
    try:
        for custodia in tuple(_activas):
            if custodia.contiene(ruta):
                custodia.anotar([(ruta, ("origen", ruta))])
    finally:
        _local.dentro = False


sys.addaudithook(_auditar)


@contextlib.contextmanager
def escrituras_ya_custodiadas():
    """Sólo para escribir en la raíz lo que :meth:`CustodiaEstado.custodiar_conjunto`
    ya custodió: el hook no vuelve a anotar esas rutas (su contenido final ya
    está en el diario; volver a anotarlas lo exigiría en la raíz antes de
    escribirlo). Las demás guardias (turno local, sesión Desktop) siguen."""
    previo = getattr(_local, "dentro", False)
    _local.dentro = True
    try:
        yield
    finally:
        _local.dentro = previo


def custodia_de_raiz(raiz):
    """Custodia activa (turno con lease) cuya raíz es exactamente ``raiz``, o None."""
    objetivo = os.path.normcase(os.path.abspath(os.fsdecode(raiz))).rstrip("\\/") + os.sep
    return next((c for c in tuple(_activas) if c._raiz_norm == objetivo), None)


class CustodiaEstado:
    def __init__(self, raiz, cliente: ClienteEstado, *, carpeta_local: Path | None = None) -> None:
        from atlas_core.aislamiento_empresas import exigir_raiz_de_proceso
        exigir_raiz_de_proceso(raiz)
        self.raiz = Path(os.path.abspath(raiz))
        self._raiz_norm = os.path.normcase(str(self.raiz)).rstrip("\\/") + os.sep
        self.cliente = cliente
        self.local = carpeta_local or ruta_local()
        self.version = 0
        self.manifiesto: dict[str, str | None] = {}
        self.modificadas: set[str] = set()
        self.borrado_sin_ruta = False
        self.resumen: dict = {}
        self.ajenos_descartados: list[str] = []
        # P0.3.1: raíz de trabajo local (fuera de Drive) y raíz publicada.
        configuracion = configuracion_publicacion()
        self.publicada: Path | None = None
        self._raiz_es_publicada = False
        self._reportes_publicados: set[str] = set()
        if configuracion:
            if _misma_ruta(configuracion["raiz_trabajo"], self.raiz):
                self.publicada = Path(configuracion["raiz_publicada"])
            elif _misma_ruta(configuracion["raiz_publicada"], self.raiz):
                self._raiz_es_publicada = True
        self.publicables: set[str] = set()
        self._lease = None
        self._diario: str | None = None
        self._diario_abierto_en = ""
        self._version_turno = 0
        # Contenido custodiado de cada ruta escrita en el turno (huella ya en
        # Cloud, o None si se borró) y rutas cuyo contenido final aún no lo está.
        self.contenido: dict[str, str | None] = {}
        self.pendientes: set[str] = set()
        # Diarios de otros turnos que este turno recupera: se cierran en el
        # mismo lote final que confirma sus datos.
        self._cierra: set[str] = set()
        # Resultado esperado de una recuperación en curso (ruta -> huella).
        self._recuperacion: dict[str, str | None] = {}
        self._reversion_incompleta = False
        self._cerrojo = threading.RLock()

    # --------------------------------------------------------------- rutas
    @property
    def _ruta_manifiesto(self): return self.local / "manifiesto.json"
    @property
    def _ruta_pendiente(self): return self.local / "pendiente.json"

    def contiene(self, ruta) -> bool:
        return os.path.normcase(os.path.abspath(os.fsdecode(ruta))).startswith(self._raiz_norm)

    def _rel(self, ruta) -> str | None:
        absoluta = os.path.abspath(os.fsdecode(ruta))
        if not os.path.normcase(absoluta).startswith(self._raiz_norm):
            return None
        return os.path.relpath(absoluta, self.raiz).replace(os.sep, "/")

    def _abs(self, rel: str) -> Path:
        return self.raiz.joinpath(*rel.split("/"))

    # ------------------------------------------------------------- huellas
    def _huellas_locales(self, rels) -> dict[str, str | None]:
        """Siempre por contenido: dos escrituras de igual tamaño pueden compartir
        fecha (en Windows, dentro de un mismo tic del reloj), de modo que tamaño
        y fecha no prueban que un archivo siga igual."""
        salida = {}
        for rel in rels:
            ruta = self._abs(rel)
            try:
                ruta.stat()
            except OSError:
                salida[rel] = None
                continue
            salida[rel] = sha256_archivo(ruta) if ruta.is_file() else None
        return salida

    def _cargar_manifiesto(self, version: int) -> dict[str, str | None]:
        cache = _leer_json(self._ruta_manifiesto, {})
        if cache.get("version") == version and isinstance(cache.get("archivos"), dict):
            return cache["archivos"]
        datos = self.cliente.manifiesto()
        if int(datos.get("version", -1)) != version:
            raise EstadoNoVerificado("manifiesto Cloud cambió durante la alineación")
        archivos = {ruta: sha for ruta, sha, _v in datos.get("archivos", [])}
        _escribir_json(self._ruta_manifiesto, {"version": version, "archivos": archivos})
        return archivos

    # ---------------------------------------------------------- alineación
    def _proteger_dataset_local(self, distintos: dict[str, str | None]) -> None:
        """Fail closed before a Cloud alignment can discard local documents."""
        rel = RUTA_DATASET
        if rel not in distintos or not distintos[rel]:
            return
        if self.publicada is not None and self._dataset_de_turno_propio(rel):
            # P0.3.1: la raíz de trabajo no la toca Drive; un dataset local no
            # confirmado sólo puede venir de un turno propio superado, cuyo
            # diario sigue abierto en Cloud. Va a cuarentena (no se pierde).
            log.warning("Estado confirmado: dataset de un turno propio no confirmado va a cuarentena")
            return
        if distintos[rel] in self._contenidos_custodiados(rel):
            # El dataset local es exactamente el que escribió un turno caído
            # (Drive lo trajo) y su contenido ya está en Cloud, nombrado por
            # un diario abierto: alinear no pierde nada, la recuperación del
            # turno lo vuelve a aplicar desde Cloud.
            return
        esperado = self.manifiesto[rel]
        if not esperado:
            raise EstadoNoVerificado("Cloud eliminaria el dataset local; requiere revision")
        remoto = self.cliente.descargar(esperado)
        if hashlib.sha256(remoto).hexdigest() != esperado:
            raise EstadoNoVerificado("dataset Cloud no coincide con su huella")
        if identidades_dataset(self._abs(rel).read_bytes()) - identidades_dataset(remoto):
            raise EstadoNoVerificado("alineacion eliminaria documentos locales; requiere recuperacion")

    def _dataset_de_turno_propio(self, rel: str) -> bool:
        escritor = getattr(self, "_escritor_alineando", "")
        prefijo = f"{CARPETA_DIARIOS}/{escritor}/"
        for diario_rel, sha in self.manifiesto.items():
            if not escritor or not sha or not diario_rel.startswith(prefijo):
                continue
            try:
                if rel in interpretar_diario(diario_rel, self.cliente.descargar(sha), sha)["rutas"]:
                    return True
            except Exception:  # noqa: BLE001 - un diario ilegible no habilita nada
                continue
        return False

    def _contenidos_custodiados(self, rel: str) -> set[str]:
        """Huellas que los diarios abiertos (formato 2) custodian para ``rel``."""
        huellas = set()
        for diario_rel, sha in self.manifiesto.items():
            if not sha or not diario_rel.startswith(CARPETA_DIARIOS + "/"):
                continue
            try:
                diario = interpretar_diario(diario_rel, self.cliente.descargar(sha), sha)
            except Exception:  # noqa: BLE001 - un diario ilegible no habilita nada
                continue
            if diario["formato"] == FORMATO_DIARIO and diario["contenido"].get(rel):
                huellas.add(diario["contenido"][rel])
        return huellas

    def _exigir_custodia_propia(self) -> None:
        """Antes de restaurar nada: un token ajeno volcaría datos de otra empresa."""
        from atlas_core.aislamiento_empresas import ErrorAislamiento, multiempresa_activa, verificar_manifiesto_empresa
        try:
            manifiesto = operacionales(self.manifiesto)
            if multiempresa_activa(self.raiz):
                # La caché local va por versión: con varias empresas, un token
                # ajeno de igual versión pasaría por el manifiesto propio.
                datos = self.cliente.manifiesto()
                manifiesto = operacionales({fila[0]: fila[1] for fila in datos.get("archivos", [])})
            verificar_manifiesto_empresa(self.raiz, manifiesto, self.cliente.descargar)
        except ErrorAislamiento as error:
            raise EstadoNoVerificado(str(error)) from error

    @en_etapa('custodia_cloud.alinear')
    def alinear(self, lease) -> dict:
        """Antes de escribir: copia local == marca Cloud, o EstadoNoVerificado."""
        if self._raiz_es_publicada:
            raise EstadoNoVerificado("esta raíz es la publicada (Drive): sólo recibe datos confirmados; "
                                     "el Motor escribe en la raíz de trabajo")
        self.version = int(lease.marca.get("version") or 0)
        self._escritor_alineando = getattr(lease, "escritor_id", "")
        self.manifiesto = dict(self._cargar_manifiesto(self.version))
        self._exigir_custodia_propia()
        # P0.5: antes de cualquier escritura (incluida la recuperación del
        # pendiente propio), la versión publicada debe admitir este Motor.
        from atlas_core.actualizacion_atlas import exigir_compatibilidad
        exigir_compatibilidad(self.manifiesto, self.cliente.descargar)
        resumen = {"version": self.version, "restaurados": [], "borrados": [], "cuarentena": [], "pendiente_confirmado": 0,
                   "diarios_abiertos": []}
        self._recuperar_pendiente(lease, resumen)
        # Diarios de turnos que nunca confirmaron (equipo apagado o perdido):
        # quedan intactos en Cloud; este turno no los anula ni los adopta.
        resumen["diarios_abiertos"] = sorted(rel for rel, sha in self.manifiesto.items()
                                             if sha and rel.startswith(CARPETA_DIARIOS + "/"))
        if resumen["diarios_abiertos"]:
            log.warning("Estado confirmado: %d diario(s) de recuperación abiertos en Cloud: %s",
                        len(resumen["diarios_abiertos"]), resumen["diarios_abiertos"][:5])
        operacional = operacionales(self.manifiesto)
        locales = self._huellas_locales(operacional)
        distintos = {rel: sha for rel, sha in locales.items() if sha != operacional[rel]}
        if distintos:
            self._proteger_dataset_local(distintos)
            consultas = [[rel, sha] for rel, sha in distintos.items() if sha]
            conocidos = dict(zip((c[0] for c in consultas), self.cliente.conocidos(consultas))) if consultas else {}
            destino_cuarentena = self.local / "cuarentena" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            avance = _AvanceAlineacion(self.local / "alineacion_progreso.json", self.version, len(distintos))
            previo_aviso, self.cliente.al_progresar = getattr(self.cliente, "al_progresar", None), avance.descarga
            try:
                self._alinear_distintos(distintos, conocidos, destino_cuarentena, resumen, avance)
            finally:
                self.cliente.al_progresar = previo_aviso
            avance.terminar(len(resumen["restaurados"]), len(resumen["borrados"]))
            if resumen["cuarentena"]:
                log.warning("Estado confirmado: %d archivo(s) local(es) nunca confirmados en cuarentena %s", len(resumen["cuarentena"]), destino_cuarentena)
            locales = self._huellas_locales(operacional)
            residuo = [rel for rel, sha in locales.items() if sha != operacional[rel]]
            if residuo:
                raise EstadoNoVerificado(f"copia local no coincide con la marca Cloud v{self.version}: {residuo[:5]}")
        if self.publicada is not None:
            # P1 14/12: primero las bajas ya confirmadas (libera Drive antes
            # de publicar); lo dado de baja tampoco se vuelve a traer.
            resumen["retencion_publicada"] = self._aplicar_retencion()
            resumen["traidos_de_publicada"] = self._traer_publicados()
            resumen["publicacion_reintentada"] = self._reintentar_publicacion()
            resumen["reporte_publicado_reparado"] = self._reparar_reporte_publicado()
        self.resumen = resumen
        return resumen

    def _alinear_distintos(self, distintos: dict, conocidos: dict, destino_cuarentena: Path, resumen: dict, avance) -> None:
        for rel, sha_local in sorted(distintos.items()):
            avance.archivo(rel)
            if sha_local and not conocidos.get(rel):
                # Contenido nunca confirmado (escritura fuera de protocolo o
                # turno caído y superado): se conserva fuera de Drive.
                copia = destino_cuarentena.joinpath(*rel.split("/"))
                copia.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(self._abs(rel), copia)
                resumen["cuarentena"].append(rel)
            esperado = self.manifiesto[rel]
            if esperado is None:
                self._abs(rel).unlink(missing_ok=True)
                resumen["borrados"].append(rel)
            else:
                self._restaurar(rel, esperado)
                resumen["restaurados"].append(rel)

    # ------------------------------------------------ publicación (P0.3.1)
    @property
    def _ruta_publicacion_pendiente(self): return self.local / "publicacion_pendiente.json"

    def _escribir_publicada(self, rel: str, datos: bytes | None) -> None:
        destino = self.publicada.joinpath(*rel.split("/"))
        if datos is None:
            destino.unlink(missing_ok=True)
            return
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporal = destino.with_name(f".{destino.name}.atlas_publicar.{os.getpid()}.tmp")
        temporal.write_bytes(datos)
        os.replace(temporal, destino)

    @contextlib.contextmanager
    def _turno_publicada(self):
        """La raíz publicada (Drive) es una raíz protegida por la guardia del
        turno local: publicar exige poseer también su turno (P0.6)."""
        from atlas_core.exclusion_local import TurnoEscritura
        turno = TurnoEscritura(self.publicada, espera_segundos=30)
        if not turno.adquirir():
            raise EstadoNoVerificado(f"turno de la raíz publicada no disponible: {turno.error}")
        try:
            yield
        finally:
            turno.soltar()

    def _publicar(self, pares: list[list]) -> list[str]:
        """Copia a la raíz publicada lo que Cloud YA confirmó: la huella
        confirmada, desde la raíz de trabajo o, si allí hay otra cosa, desde
        Cloud. Nunca falla la confirmación: lo no publicado queda pendiente
        y se reintenta al alinear el próximo turno."""
        if self.publicada is None:
            return []
        pares = [par for par in pares if not es_ruta_custodia(par[0])]
        if not pares:
            return []
        try:
            with self._turno_publicada():
                fallidas = self._publicar_bajo_turno(pares)
        except Exception as error:  # noqa: BLE001
            log.warning("Publicación pendiente (%d ruta(s)): %s", len(pares), error)
            fallidas = {rel: sha for rel, sha in pares}
        if fallidas:
            pendiente = _leer_json(self._ruta_publicacion_pendiente, {})
            pendiente = pendiente if isinstance(pendiente, dict) else {}
            _escribir_json(self._ruta_publicacion_pendiente, {**pendiente, **fallidas})
        return sorted(fallidas)

    def _publicar_bajo_turno(self, pares: list[list]) -> dict:
        fallidas = {}
        for rel, sha in pares:
            try:
                datos = None
                if sha is not None:
                    origen = self._abs(rel)
                    datos = origen.read_bytes() if origen.is_file() else b""
                    if hashlib.sha256(datos).hexdigest() != sha:
                        datos = self.cliente.descargar(sha)
                        if hashlib.sha256(datos).hexdigest() != sha:
                            raise EstadoNoVerificado(f"contenido Cloud de {rel} no coincide con su huella")
                if rel == RUTA_ESTADO_OPERACION and datos is not None:
                    # Desktop no debe ver nunca un manifiesto cuyo reporte no
                    # está: si la carpeta no se publica, el manifiesto queda
                    # pendiente y la publicada conserva el anterior (válido).
                    try:
                        self._publicar_carpeta_reporte(carpeta_reporte_vigente(datos))
                    except OSError as error:
                        # P1 14/12: Drive lleno de reportes históricos no
                        # bloquea el vigente: bajas confirmadas y un reintento.
                        from atlas_core.retencion_reportes import sin_espacio
                        if not sin_espacio(error) or not self._retencion_bajo_turno().get("borradas"):
                            raise
                        self._publicar_carpeta_reporte(carpeta_reporte_vigente(datos))
                self._escribir_publicada(rel, datos)
            except Exception as error:  # noqa: BLE001
                log.warning("Publicación de %s pendiente: %s", rel, error)
                fallidas[rel] = sha
        return fallidas

    def _faltantes_reporte(self, carpeta: str) -> list[Path]:
        """Archivos de la carpeta del reporte (raíz de trabajo) ausentes o de
        otro tamaño en la publicada. Una carpeta de reporte no se reescribe
        (cada publicación crea otra), y así no se leen MB desde Drive en
        cada alineación."""
        origen = self.raiz.joinpath(*carpeta.split("/"))
        destino = self.publicada.joinpath(*carpeta.split("/"))
        faltan = []
        for archivo in sorted(origen.iterdir()) if origen.is_dir() else []:
            nombre = archivo.name
            if not archivo.is_file() or nombre.lower().endswith(".tmp") or nombre.startswith(".atlas_lock_"):
                continue
            publicado = destino / nombre
            try:
                if publicado.is_file() and publicado.stat().st_size == archivo.stat().st_size:
                    continue
            except OSError:
                pass
            faltan.append(archivo)
        return faltan

    def _publicar_carpeta_reporte(self, carpeta: str | None) -> None:
        """Bajo el turno de la publicada. Lanza si el reporte no queda allí."""
        if carpeta is None:
            raise EstadoNoVerificado("estado_operacion.json sin reporte_vigente válido")
        for archivo in self._faltantes_reporte(carpeta):
            self._escribir_publicada(f"{carpeta}/{archivo.name}", archivo.read_bytes())
        self._reportes_publicados.add(carpeta)
        destino = self.publicada.joinpath(*carpeta.split("/"))
        if not (destino / "viajes.csv").is_file():
            raise EstadoNoVerificado(f"reporte vigente {carpeta} no disponible para publicar")

    def _reparar_reporte_publicado(self) -> bool:
        """Si la publicada ya nombra un reporte que no tiene (publicaciones
        anteriores a esta corrección), se vuelve a publicar el estado vigente
        confirmado: primero su reporte y después el manifiesto."""
        try:
            publicado = self.publicada.joinpath(*RUTA_ESTADO_OPERACION.split("/"))
            if not publicado.is_file():
                return False
            carpeta = carpeta_reporte_vigente(publicado.read_bytes())
            if carpeta is not None and (self.publicada.joinpath(*carpeta.split("/")) / "viajes.csv").is_file() \
                    and not self._faltantes_reporte(carpeta):
                return False
        except OSError as error:
            log.warning("No se pudo revisar el reporte publicado: %s", error)
            return False
        sha = operacionales(self.manifiesto).get(RUTA_ESTADO_OPERACION)
        if sha is None:
            return False
        return not self._publicar([[RUTA_ESTADO_OPERACION, sha]])

    def _publicar_no_custodiados(self, rels) -> None:
        if self.publicada is None or not rels:
            return
        try:
            with self._turno_publicada():
                bajas = self._carpetas_dadas_de_baja()
                for rel in sorted(rels):
                    if rel.rsplit("/", 1)[0] in self._reportes_publicados:
                        continue  # ya publicado junto con el manifiesto que lo nombra
                    if rel.rsplit("/", 1)[0] in bajas:
                        continue  # dado de baja: no se vuelve a publicar
                    origen = self._abs(rel)
                    try:
                        if origen.is_file():
                            self._escribir_publicada(rel, origen.read_bytes())
                    except Exception as error:  # noqa: BLE001
                        log.warning("Publicación de %s no realizada: %s", rel, error)
        except Exception as error:  # noqa: BLE001
            log.warning("Reportes/respaldos del turno no publicados: %s", error)

    def _reintentar_publicacion(self) -> int:
        pendiente = _leer_json(self._ruta_publicacion_pendiente, None)
        if not isinstance(pendiente, dict) or not pendiente:
            return 0
        self._ruta_publicacion_pendiente.unlink(missing_ok=True)
        # Tras alinear, la raíz de trabajo es la marca vigente: se publica el
        # valor confirmado actual de cada ruta (puede ser más nuevo).
        actuales = operacionales(self.manifiesto)
        pares = [[rel, actuales.get(rel)] for rel in pendiente if isinstance(rel, str) and rel in actuales]
        self._publicar(pares)
        return len(pares)

    def _traer_publicados(self) -> int:
        """Reportes/respaldos de turnos confirmados en otros equipos (sólo
        llegan a la raíz publicada si su turno confirmó): se traen las
        carpetas que falten, sin sobrescribir nada. Nunca las dadas de baja
        (registro confirmado o no: ante la duda, no se recupera)."""
        from atlas_core.retencion_reportes import SUFIJO_BAJA
        bajas = self._carpetas_dadas_de_baja()

        def omitir(directorio, nombres):
            try:
                base = Path(directorio).relative_to(self.publicada).as_posix()
            except ValueError:
                return set()
            return {n for n in nombres if n.endswith(SUFIJO_BAJA) or f"{base}/{n}" in bajas}

        traidos = 0
        for carpeta in PUBLICABLES_NO_CUSTODIADOS:
            base = self.publicada / carpeta
            try:
                entradas = list(base.iterdir()) if base.is_dir() else []
            except OSError:
                continue
            for entrada in entradas:
                destino = self.raiz / carpeta / entrada.name
                if destino.exists() or entrada.name.lower().endswith(".tmp") or f"{carpeta}/{entrada.name}" in bajas:
                    continue
                try:
                    if entrada.is_dir():
                        shutil.copytree(entrada, destino, ignore=omitir)
                    else:
                        destino.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(entrada, destino)
                    traidos += 1
                except OSError as error:
                    log.warning("No se trajo %s desde la raíz publicada: %s", entrada, error)
        return traidos

    # ------------------------------------------- retención de reportes (P1)
    def _carpetas_dadas_de_baja(self) -> set[str]:
        try:
            from atlas_core.retencion_reportes import leer_registro
            return set(leer_registro(self.raiz)["bajas"])
        except Exception as error:  # noqa: BLE001
            log.warning("Registro de bajas de reportes no disponible: %s", error)
            return set()

    def _registro_bajas_confirmado(self) -> bool:
        from atlas_core.retencion_reportes import RUTA_REGISTRO, ruta_registro
        esperado = operacionales(self.manifiesto).get(RUTA_REGISTRO)
        ruta = ruta_registro(self.raiz)
        try:
            return bool(esperado) and ruta.is_file() and sha256_archivo(ruta) == esperado
        except OSError:
            return False

    def _protegidas_del_turno(self) -> set[str]:
        """Carpetas del turno en curso o pendientes de publicar: nunca se borran."""
        from atlas_core.publicacion_reportes import _CAPTURADAS_EN_PROCESO
        rels = set(self._reportes_publicados) | {r.rsplit("/", 1)[0] for r in self.publicables}
        pendiente = _leer_json(self._ruta_publicacion_pendiente, {})
        rels |= {r.rsplit("/", 1)[0] for r in pendiente} if isinstance(pendiente, dict) else set()
        return {r.rsplit("/", 1)[-1] for r in rels if r.startswith("reportes/vigentes/")} | \
            {Path(c).name for c in _CAPTURADAS_EN_PROCESO}

    def _retencion_bajo_turno(self) -> dict:
        """Con el turno de la publicada ya tomado. Sólo un registro confirmado
        en Cloud borra; nunca durante una recuperación. Nunca lanza."""
        try:
            if (self.publicada is None or self._reversion_incompleta or self._recuperacion
                    or not self._registro_bajas_confirmado()):
                return {}
            from atlas_core.retencion_reportes import aplicar_bajas
            resumen = aplicar_bajas(self.raiz, self.publicada, excluir=self._protegidas_del_turno())
            if resumen["borradas"]:
                log.info("Retención: %d reporte(s) dado(s) de baja en la raíz publicada (%d bytes)",
                         len(resumen["borradas"]), resumen["bytes"])
            return resumen
        except Exception as error:  # noqa: BLE001 - la retención nunca bloquea
            log.warning("Retención de reportes en la raíz publicada pendiente: %s", error)
            return {"error": str(error)}

    def _aplicar_retencion(self) -> dict:
        if self.publicada is None or not self._registro_bajas_confirmado():
            return {}
        try:
            with self._turno_publicada():
                return self._retencion_bajo_turno()
        except Exception as error:  # noqa: BLE001
            log.warning("Retención de reportes en la raíz publicada pendiente: %s", error)
            return {"error": str(error)}

    def _restaurar(self, rel: str, sha: str) -> None:
        datos = self.cliente.descargar(sha)
        if hashlib.sha256(datos).hexdigest() != sha:
            raise EstadoNoVerificado(f"contenido Cloud de {rel} no coincide con su huella")
        destino = self._abs(rel)
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporal = destino.with_name(f".{destino.name}.atlas_restaurar.{os.getpid()}.tmp")
        temporal.write_bytes(datos)
        os.replace(temporal, destino)

    def _recuperar_pendiente(self, lease, resumen: dict) -> None:
        pendiente = _leer_json(self._ruta_pendiente, None)
        if not isinstance(pendiente, dict):
            return
        rutas = [r for r in pendiente.get("rutas", []) if isinstance(r, str) and rastreable(r)]
        if (pendiente.get("escritor_id") == lease.escritor_id and pendiente.get("version_base") == self.version
                and pendiente.get("raiz") == str(self.raiz) and rutas):
            # Turno anterior de este mismo equipo caído antes de confirmar y
            # nadie confirmó después: esas escrituras son el estado más nuevo.
            # Su diario remoto se anula en el mismo lote que las confirma.
            # Si ese turno recuperaba diarios ajenos, se cierran sólo si la
            # recuperación quedó completa en la raíz; si no, sus rutas no se
            # confirman y el diario ajeno sigue abierto (se recupera de nuevo).
            diarios = [pendiente.get("diario")]
            recuperacion = pendiente.get("recuperacion") if isinstance(pendiente.get("recuperacion"), dict) else {}
            locales_rec = self._huellas_locales([r for r in recuperacion if rastreable(r)])
            if all(locales_rec.get(r) == s for r, s in recuperacion.items()):
                diarios += list(pendiente.get("cierra") or [])
            else:
                rutas = [r for r in rutas if r not in recuperacion]
            extra = [[d, None] for d in sorted({d for d in diarios if isinstance(d, str) and es_ruta_custodia(d)})
                     if self.manifiesto.get(d)]
            conocidos = pendiente.get("contenido") if isinstance(pendiente.get("contenido"), dict) else {}
            conocidos = {r: s for r, s in conocidos.items()
                         if isinstance(r, str) and (s is None or (isinstance(s, str) and len(s) == 64))}
            resumen["pendiente_confirmado"] = len(self._confirmar_rutas(lease, rutas, extra=extra, conocidos=conocidos))
        # Con la marca ya superada, la alineación pone esos archivos en
        # cuarentena (contenido nunca confirmado) y restaura la versión vigente.
        self._ruta_pendiente.unlink(missing_ok=True)

    # ------------------------------------------------------------ registro
    def iniciar(self, lease) -> None:
        self._lease = lease
        self.modificadas = set()
        self.borrado_sin_ruta = False
        self._diario = None
        self._diario_abierto_en = ""
        self._version_turno = self.version
        self.contenido = {}
        self.pendientes = set()
        self._cierra = set()
        self._recuperacion = {}
        self._reversion_incompleta = False
        self.publicables = set()
        _activas.append(self)

    def detener(self) -> None:
        if self in _activas:
            _activas.remove(self)
        self._lease = None

    def registrar(self, ruta) -> None:
        """Compatibilidad: una escritura de contenido aún desconocido."""
        self.anotar([(ruta, PENDIENTE)])

    @en_etapa('custodia_cloud.diario')
    def anotar(self, cambios) -> None:
        """Registra en el diario remoto, ANTES de que ocurra, cada cambio de
        ruta rastreable: ``PENDIENTE`` (escritura directa, contenido final aún
        desconocido), ``BORRADO`` o ``("origen", ruta)``: el archivo cuyo
        contenido completo pasará a la ruta (temporal + os.replace, o el mismo
        archivo en un punto de control). Ese contenido se sube a Cloud antes
        del diario que lo nombra. Si algo falla, la excepción sale del audit
        hook y la escritura no ocurre."""
        entradas = []
        for ruta, efecto in cambios:
            rel = self._rel(ruta)
            if rel is not None and rastreable(rel):
                entradas.append((rel, efecto))
            elif rel is not None and self.publicada is not None and _publicable_no_custodiado(rel) and efecto != BORRADO:
                # Reportes/respaldos del turno: se publican sólo si confirma.
                self.publicables.add(rel)
        if not entradas:
            return
        with self._cerrojo:
            if self._reversion_incompleta:
                raise EstadoNoVerificado("reversion de recuperacion incompleta; no se escribe")
            lease = self._lease
            # P0.3: el estado local del lease no basta (puede creerse vigente
            # tras una suspensión o un heartbeat atrasado) y el destino, la
            # raíz que Drive replica, no admite fencing propio. Cada escritura:
            # 1) exige que el destino contenga lo que este turno espera, así
            #    un contenido ajeno traído por Drive nunca se pisa ni se adopta;
            # 2) se valida contra el servidor (publicación del diario o
            #    renovación), que rechaza un lease vencido o sustituido.
            if lease is None or not getattr(lease, "vigente", False):
                raise EscritorSustituido("el turno ya no tiene lease vigente; no se escribe")
            for rel, efecto in entradas:
                self._exigir_contenido_esperado(rel)
            contenido, pendientes, objetos = dict(self.contenido), set(self.pendientes), {}
            for rel, efecto in entradas:
                if efecto == BORRADO:
                    contenido[rel] = None
                    pendientes.discard(rel)
                    continue
                datos = None
                if efecto != PENDIENTE:
                    origen = Path(os.fsdecode(efecto[1]))
                    try:
                        datos = origen.read_bytes() if origen.is_file() else None
                    except OSError:
                        datos = None
                    if datos is None and origen.is_dir():
                        self.borrado_sin_ruta = True
                if datos is None:
                    contenido.pop(rel, None)
                    pendientes.add(rel)
                else:
                    huella = hashlib.sha256(datos).hexdigest()
                    objetos[huella] = datos
                    contenido[rel] = huella
                    pendientes.discard(rel)
            rutas = self.modificadas | {rel for rel, _efecto in entradas}
            if (rutas == self.modificadas and contenido == self.contenido and pendientes == self.pendientes
                    and self._diario):
                # Nada nuevo que publicar: igual se consulta al servidor.
                self._exigir_lease_en_servidor(lease)
                return
            self._publicar_diario(lease, rutas, contenido, pendientes, objetos)
            self.modificadas, self.contenido, self.pendientes = rutas, contenido, pendientes
            self._guardar_pendiente_local(lease)

    @en_etapa('custodia_cloud.diario')
    def custodiar_conjunto(self, cambios) -> list[str]:
        """Atomicidad de lotes (P0 B1): custodia en UNA publicación del diario
        el contenido final de varias rutas ANTES de escribir ninguna.

        ``cambios``: ``[(destino, origen | None)]``; ``origen`` es el archivo
        (fuera o dentro de la raíz) con el contenido final completo, ``None``
        borra el destino. Exige lease vigente y que cada destino contenga lo
        que este turno espera. Si falla, no se custodió nada y la raíz no se
        tocó. Si prospera, el conjunto queda confirmado como unidad: el cierre
        del turno confirma el contenido custodiado aunque la raíz aún no lo
        muestre, y un turno caído se recupera completo (``_recuperar_pendiente``
        o ``recuperar_turno``, ambos todo o nada). El llamador escribe después
        las rutas dentro de :func:`escrituras_ya_custodiadas`."""
        entradas = []
        for destino, origen in cambios:
            rel = self._rel(destino)
            if rel is None or not rastreable(rel):
                raise EstadoNoVerificado(f"ruta fuera de la custodia del turno: {destino}")
            entradas.append((rel, origen))
        if not entradas:
            return []
        with self._cerrojo:
            if self._reversion_incompleta:
                raise EstadoNoVerificado("reversion de recuperacion incompleta; no se custodia")
            lease = self._lease
            if lease is None or not getattr(lease, "vigente", False):
                raise EscritorSustituido("el turno ya no tiene lease vigente; no se escribe")
            for rel, _origen in entradas:
                self._exigir_contenido_esperado(rel)
            contenido, pendientes, objetos = dict(self.contenido), set(self.pendientes), {}
            for rel, origen in entradas:
                pendientes.discard(rel)
                if origen is None:
                    contenido[rel] = None
                    continue
                datos = Path(os.fsdecode(origen)).read_bytes()
                huella = hashlib.sha256(datos).hexdigest()
                objetos[huella] = datos
                contenido[rel] = huella
            rutas = self.modificadas | {rel for rel, _origen in entradas}
            try:
                self._publicar_diario(lease, rutas, contenido, pendientes, objetos)
            except DiarioNoPersistido as error:
                # Sin respuesta no se sabe si Cloud registró el lote: se decide
                # antes de informar, para no decir "no se aplicó" de un lote
                # que la recuperación aplicaría después.
                try:
                    if not self._resolver_conjunto_sin_respuesta(lease, contenido):
                        raise
                except ConfirmacionIncierta:
                    self._adoptar_incierto(lease, rutas, contenido, pendientes)
                    raise
                log.warning("Lote confirmado en Cloud aunque la respuesta se perdió: %s", error)
            self.modificadas, self.contenido, self.pendientes = rutas, contenido, pendientes
            self._guardar_pendiente_local(lease)
        return sorted(rel for rel, _origen in entradas)

    def _adoptar_incierto(self, lease, rutas: set[str], contenido: dict, pendientes: set[str]) -> None:
        """Resultado incierto: el diario local queda como si el lote hubiera
        quedado (versión base + 1, contenido completo). La próxima alineación
        de CUALQUIER sesión de este equipo (Desktop o PULL), siempre antes de
        escribir, lo resuelve sola: si Cloud lo registró la versión coincide y
        ``_recuperar_pendiente`` lo confirma entero y cierra el diario; si no,
        la versión no coincide y se descarta (la raíz nunca se escribió). Todo
        o nada, sin diarios abandonados por reenvíos posteriores. En este
        mismo turno, una escritura posterior sólo prospera si el lote quedó
        (compare-and-set sobre esa versión)."""
        rel = ruta_diario(lease.escritor_id, int(getattr(lease, "epoca", 0) or 0))
        self.version += 1
        self._diario = rel
        self.manifiesto[rel] = self.manifiesto.get(rel) or "incierto"
        self.modificadas, self.contenido, self.pendientes = rutas, contenido, pendientes
        self._guardar_pendiente_local(lease)

    def _resolver_conjunto_sin_respuesta(self, lease, contenido: dict) -> bool:
        """True si el diario del lote quedó confirmado en Cloud; False si
        quedó descartado para siempre. Cerca: se republica el diario previo con
        la MISMA versión base; si prospera, la confirmación perdida ya no puede
        aplicarse (su versión quedó superada) y el lote no existe. Si no
        prospera, el manifiesto dice si el lote quedó. Si nada lo aclara,
        :class:`ConfirmacionIncierta`."""
        try:
            self._publicar_diario(lease, self.modificadas, self.contenido, self.pendientes, {})
            return False
        except DiarioNoPersistido:
            pass
        try:
            datos = self.cliente.manifiesto()
            remoto = {r: s for r, s, _v in datos.get("archivos", [])}
            rel = ruta_diario(lease.escritor_id, int(getattr(lease, "epoca", 0) or 0))
            sha = remoto.get(rel)
            diario = interpretar_diario(rel, self.cliente.descargar(sha), sha) if sha else None
        except Exception as error:  # noqa: BLE001
            raise ConfirmacionIncierta(f"no se pudo verificar si el lote quedó confirmado: {error}") from error
        if diario is None or any(diario["contenido"].get(r, "ausente") != h for r, h in contenido.items()):
            raise ConfirmacionIncierta("Cloud no confirma el lote ni permitió descartarlo")
        self.version = int(datos.get("version", self.version))
        self._diario = rel
        self.manifiesto[rel] = sha
        _escribir_json(self._ruta_manifiesto, {"version": self.version, "archivos": self.manifiesto})
        return True

    def contenido_custodiado(self, ruta) -> str | None:
        rel = self._rel(ruta)
        return self.contenido.get(rel) if rel is not None else None

    def _exigir_lease_en_servidor(self, lease) -> None:
        """La renovación sólo prospera con el token vigente en Cloud y lo
        extiende: tras ella nadie más puede adquirir durante el plazo del
        lease. Vencido o sustituido, la escritura se aborta."""
        renovar = getattr(lease, "renovar", None)
        if renovar is None or not renovar():
            raise EscritorSustituido("Cloud rechazó el lease de este turno (vencido o sustituido); no se escribe")

    def _contenido_esperado(self, rel: str):
        """Lo que la raíz debe contener en ``rel`` según este turno: lo último
        que escribió, o la marca alineada si no la tocó. ``PENDIENTE`` si no
        hay referencia: escritura directa sin contenido custodiado aún, o ruta
        que la marca no conoce (fuera de la semilla; la alineación no la fija)."""
        if rel in self.pendientes:
            return PENDIENTE
        if rel in self.contenido:
            return self.contenido[rel]
        manifiesto = operacionales(self.manifiesto)
        return manifiesto[rel] if rel in manifiesto else PENDIENTE

    def _exigir_contenido_esperado(self, rel: str) -> None:
        esperado = self._contenido_esperado(rel)
        if esperado == PENDIENTE:
            return
        actual = self._huellas_locales([rel])[rel]
        if actual != esperado:
            raise ContenidoAjeno(f"{rel} cambió fuera de este turno (posible escritor anterior vía Drive); no se escribe")

    def _guardar_pendiente_local(self, lease) -> None:
        # Diario local: si el equipo se apaga a mitad, el próximo turno de
        # este mismo equipo sabe qué confirmar o aislar.
        _escribir_json(self._ruta_pendiente, {
            "escritor_id": getattr(lease, "escritor_id", ""), "version_base": self.version,
            "raiz": str(self.raiz), "rutas": sorted(self.modificadas), "diario": self._diario,
            "cierra": sorted(self._cierra), "recuperacion": self._recuperacion, "contenido": self.contenido,
        })

    def _publicar_diario(self, lease, rutas: set[str], contenido: dict | None = None,
                         pendientes: set[str] | None = None, objetos: dict | None = None) -> None:
        from atlas_core.aislamiento_empresas import empresa_de_raiz
        contenido = self.contenido if contenido is None else contenido
        pendientes = self.pendientes if pendientes is None else pendientes
        try:
            ahora = datetime.now(timezone.utc).isoformat(timespec="microseconds")
            self._diario_abierto_en = self._diario_abierto_en or ahora
            ordenadas = sorted(rutas)
            base = operacionales(self.manifiesto)
            epoca = int(getattr(lease, "epoca", 0) or 0)
            diario = {
                "tipo": TIPO_DIARIO, "formato": FORMATO_DIARIO,
                "empresa_id": empresa_de_raiz(self.raiz),
                "escritor_id": lease.escritor_id, "epoca": epoca,
                "lease_sha256": hashlib.sha256(lease.lease_token.encode("utf-8")).hexdigest(),
                "version_base": self._version_turno, "raiz": str(self.raiz),
                "abierto_en": self._diario_abierto_en, "actualizado_en": ahora,
                "rutas": ordenadas, "huellas_base": {r: base.get(r) for r in ordenadas},
                "contenido": {r: contenido[r] for r in ordenadas if r in contenido},
                "pendientes": sorted(pendientes), "cierra": sorted(self._cierra),
                "recuperacion": dict(sorted(self._recuperacion.items())),
            }
            rel = ruta_diario(lease.escritor_id, epoca)
            datos = serializar_diario(diario)
            sha = hashlib.sha256(datos).hexdigest()
            # Primero el contenido y después el diario: un diario nunca nombra
            # lo que Cloud no tiene. Sólo se sube lo que falta (una consulta).
            subir = {**(objetos or {}), sha: datos}
            ausentes = set(self.cliente.faltantes(sorted(subir)))
            for huella in sorted(ausentes - {sha}) + sorted(ausentes & {sha}):
                self.cliente.subir(huella, subir[huella], lease.lease_token)
            # Igual que una confirmación de datos: exige lease vigente y la
            # versión que este turno conoce. Sin éxito no hay escritura.
            self.version = self.cliente.confirmar(lease.lease_token, self.version, [[rel, sha]])
        except Exception as error:  # noqa: BLE001 - cualquier duda: no escribir
            raise DiarioNoPersistido(f"diario de recuperación no persistido en Cloud; no se escribe: {error}") from error
        self._diario = rel
        self.manifiesto[rel] = sha
        _escribir_json(self._ruta_manifiesto, {"version": self.version, "archivos": self.manifiesto})

    # --------------------------------------------------------- confirmación
    @en_etapa('custodia_cloud.confirmar')
    def confirmar(self, lease) -> dict:
        with self._cerrojo:
            return self._confirmar_bajo_cerrojo(lease)

    def _confirmar_bajo_cerrojo(self, lease) -> dict:
        if self._reversion_incompleta:
            raise EstadoNoVerificado("reversion de recuperacion incompleta; no se confirma")
        if self._recuperacion:
            actuales = self._huellas_locales(self._recuperacion)
            if any(actuales.get(rel) != esperado for rel, esperado in self._recuperacion.items()):
                raise EstadoNoVerificado("recuperacion incompleta; no se confirma")
        rutas = set(self.modificadas)
        if self.borrado_sin_ruta:
            rutas |= {rel for rel, sha in operacionales(self.manifiesto).items() if sha is not None and not self._abs(rel).exists()}
        # El puntero al diario del turno se anula en el mismo lote final: los
        # datos y el cierre del diario quedan confirmados juntos o no quedan.
        cerrar = sorted({d for d in [self._diario, *self._cierra] if d and self.manifiesto.get(d)})
        extra = [[d, None] for d in cerrar]
        self.ajenos_descartados = []
        def avance(lote) -> None:
            # Bloque intermedio ya confirmado: el diario local pasa a nombrar
            # sólo lo que falta, con la versión nueva. Si el proceso se corta
            # antes del último bloque, la próxima alineación de este equipo
            # completa el resto y cierra el diario de una vez.
            hechas = {rel for rel, _sha in lote}
            self.modificadas = self.modificadas - hechas
            self.contenido = {r: h for r, h in self.contenido.items() if r not in hechas}
            self._guardar_pendiente_local(lease)

        confirmadas = (self._confirmar_rutas(lease, sorted(rutas), extra=extra, conocidos=dict(self.contenido),
                                             al_avanzar=avance)
                       if rutas or extra else [])
        self._diario = None
        self._cierra, self._recuperacion = set(), {}
        self._ruta_pendiente.unlink(missing_ok=True)
        self.modificadas = set()
        self.contenido, self.pendientes = {}, set()
        # El turno confirmó: también se publican sus reportes y respaldos.
        publicables, self.publicables = self.publicables, set()
        self._publicar_no_custodiados(publicables)
        # P1 14/12: las bajas que este turno registró ya están confirmadas.
        self.publicables = publicables
        try:
            self.resumen["retencion_confirmar"] = self._aplicar_retencion()
        finally:
            self.publicables = set()
        self._reportes_publicados = set()
        return {"version": self.version, "confirmados": len(confirmadas), "ajenos_descartados": self.ajenos_descartados}

    # ------------------------------------------------- recuperación (P0.2)
    def recuperar_turno(self, lease, diario_rel: str, *, aplicar: bool = False) -> dict:
        with self._cerrojo:
            return self._recuperar_turno_bajo_cerrojo(lease, diario_rel, aplicar=aplicar)

    def _recuperar_turno_bajo_cerrojo(self, lease, diario_rel: str, *, aplicar: bool = False) -> dict:
        """Recupera, desde este equipo, un turno de otro escritor que nunca
        confirmó, usando sólo lo que está en Cloud: su diario y el contenido
        custodiado de cada ruta. Sin ``aplicar`` sólo informa.

        Todo o nada. Se bloquea si: el diario no trae contenido (formato 1) o
        tiene rutas sin contenido custodiado; alguna ruta cambió en Cloud
        después de la base del turno (no se pisa una versión posterior); la
        copia local no coincide con Cloud; el dataset resultante perdería o
        duplicaría documentos. Al aplicar, los datos y el cierre del diario
        se confirman en el mismo lote final: un segundo intento ve el diario
        cerrado y no aplica nada (sin duplicados)."""
        from atlas_core.aislamiento_empresas import empresa_de_raiz
        if self not in _activas or self._lease is not lease or not getattr(lease, "vigente", False):
            raise EstadoNoVerificado("recuperar un turno exige lease vigente y custodia alineada")
        datos_marca = self.cliente.manifiesto()
        if int(datos_marca.get("version", -1)) != self.version:
            raise EstadoNoVerificado("la marca Cloud cambió desde la alineación; no se recupera")
        remoto = {r: s for r, s, _v in datos_marca.get("archivos", [])}
        resultado: dict = {"diario": diario_rel, "version": self.version}
        if not diario_rel.startswith(CARPETA_DIARIOS + "/") or diario_rel not in remoto:
            return {**resultado, "estado": "DIARIO_INEXISTENTE"}
        sha_diario = remoto[diario_rel]
        if not sha_diario:
            return {**resultado, "estado": "YA_CERRADO"}
        if diario_rel == self._diario:
            return {**resultado, "estado": "TURNO_PROPIO"}
        diario = interpretar_diario(diario_rel, self.cliente.descargar(sha_diario), sha_diario)
        if diario["empresa_id"] != empresa_de_raiz(self.raiz):
            raise EstadoNoVerificado(f"diario {diario_rel} pertenece a otra empresa: {diario['empresa_id']}")
        resultado.update(escritor_id=diario["escritor_id"], epoca=diario["epoca"], version_base=diario["version_base"],
                         sha256_diario=sha_diario)
        if diario["formato"] != FORMATO_DIARIO:
            return {**resultado, "estado": "BLOQUEADO", "bloqueos": [{"codigo": "DIARIO_SIN_CONTENIDO", "formato": diario["formato"]}]}
        bloqueos: list[dict] = []
        if diario["version_base"] > self.version:
            bloqueos.append({"codigo": "VERSION_INCOMPATIBLE", "version_base": diario["version_base"]})
        if diario["pendientes"]:
            bloqueos.append({"codigo": "CONTENIDO_NO_CUSTODIADO", "rutas": diario["pendientes"]})
        contenido, base = diario["contenido"], diario["huellas_base"]
        actuales = operacionales(remoto)
        interrumpida = sorted(r for r, s in diario["recuperacion"].items()
                              if contenido.get(r, "ausente") != s and actuales.get(r) != s)
        if interrumpida:
            # Ese turno recuperaba a otro y se cortó a mitad: primero se
            # recuperan los diarios que nombra en "cierra".
            bloqueos.append({"codigo": "RECUPERACION_INTERRUMPIDA", "rutas": interrumpida, "diarios": diario["cierra"]})
        rutas, aplicar_rutas, posteriores = [], [], []
        for rel in diario["rutas"]:
            actual = actuales.get(rel)
            if rel in contenido and actual == contenido[rel]:
                accion = "YA_APLICADO"
            elif actual == base[rel]:
                accion = "APLICAR"
                aplicar_rutas.append(rel)
            else:
                accion = "VERSION_POSTERIOR"
                posteriores.append(rel)
            rutas.append({"ruta": rel, "base": base[rel], "actual": actual, "recuperado": contenido.get(rel), "accion": accion})
        resultado["rutas"] = rutas
        if posteriores:
            bloqueos.append({"codigo": "VERSION_POSTERIOR", "rutas": posteriores})
        distintas = [r for r, s in self._huellas_locales(aplicar_rutas).items() if s != actuales.get(r)]
        if distintas:
            bloqueos.append({"codigo": "COPIA_LOCAL_DISTINTA", "rutas": distintas})
        if bloqueos:
            return {**resultado, "estado": "BLOQUEADO", "bloqueos": bloqueos}
        recuperados: dict[str, bytes] = {}
        for rel in aplicar_rutas:
            if contenido[rel]:
                datos = self.cliente.descargar(contenido[rel])
                if hashlib.sha256(datos).hexdigest() != contenido[rel]:
                    raise EstadoNoVerificado(f"contenido Cloud de {rel} no coincide con su huella")
                recuperados[rel] = datos
        if RUTA_DATASET in aplicar_rutas:
            previo = identidades_dataset(self._descargar_verificado(actuales[RUTA_DATASET])) if actuales.get(RUTA_DATASET) else set()
            nuevo = identidades_dataset(recuperados[RUTA_DATASET]) if RUTA_DATASET in recuperados else set()
            if previo - nuevo:
                return {**resultado, "estado": "BLOQUEADO",
                        "bloqueos": [{"codigo": "PERDERIA_DOCUMENTOS", "documentos": sorted(previo - nuevo)[:20]}]}
            resultado["documentos_recuperados"] = sorted(nuevo - previo)
        if not aplicar:
            return {**resultado, "estado": "RECUPERABLE"}

        # Cierre del diario ajeno (y de los que ése recuperaba) junto con los
        # datos, y el resultado completo esperado: ambos quedan en el diario
        # propio antes de la primera escritura. Un corte a mitad nunca cierra
        # el diario ajeno con una recuperación parcial.
        self._cierra |= {diario_rel, *(d for d in diario["cierra"] if remoto.get(d))}
        self._recuperacion = {rel: contenido[rel] for rel in aplicar_rutas}
        escritas = []
        try:
            for rel in aplicar_rutas:
                escritas.append(rel)
                self._escribir_desde_nube(rel, recuperados.get(rel))
        except BaseException:
            # Deshacer: la raíz vuelve a la base confirmada y el turno no
            # cierra el diario ajeno.
            # No borrar las referencias del diario hasta completar la reversion:
            # si vuelve a fallar, el proximo turno debe reconocer TODO el lote.
            try:
                for rel in escritas:
                    previo = actuales.get(rel)
                    self._escribir_desde_nube(rel, self._descargar_verificado(previo) if previo else None)
            except BaseException:
                self._reversion_incompleta = True
                raise
            self._cierra, self._recuperacion = set(), {}
            raise
        registro = {"diario": diario_rel, "sha256_diario": sha_diario, "escritor_id": diario["escritor_id"],
                    "epoca": diario["epoca"], "version_base": diario["version_base"], "version_recuperacion": self.version,
                    "recuperado_por": lease.escritor_id, "epoca_recuperacion": int(getattr(lease, "epoca", 0) or 0),
                    "recuperado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rutas": rutas}
        auditoria = self._abs(f"{CARPETA_RECUPERACIONES}/{diario['escritor_id']}__{diario['epoca']}.json")
        auditoria.parent.mkdir(parents=True, exist_ok=True)
        temporal = auditoria.with_name(f".{auditoria.name}.{os.getpid()}.tmp")
        temporal.write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporal, auditoria)
        self.confirmar(lease)
        despues = {r: s for r, s, _v in self.cliente.manifiesto().get("archivos", [])}
        if despues.get(diario_rel) is not None or any(despues.get(r) != contenido[r] for r in aplicar_rutas):
            raise EstadoNoVerificado("la recuperación no quedó confirmada en Cloud")
        return {**resultado, "estado": "RECUPERADO", "version_final": self.version}

    # --------------------------------------- recuperación automática (P0.4)
    @property
    def _ruta_revision(self): return self.local / "diarios_en_revision.json"

    def recuperar_automaticamente(self, lease) -> dict:
        """Al inicio del turno del PULL, antes de sus propias escrituras:
        recupera todo diario abierto compatible (los más antiguos primero) y
        deja los demás en revisión, sin cortar el turno.

        Usa ``recuperar_turno`` (todo o nada, idempotente, sin pisar versiones
        posteriores ni perder o duplicar documentos). Un bloqueo que no puede
        cambiar con el tiempo (diario sin contenido, rutas sin custodiar,
        versión posterior, pérdida de documentos, contenido corrupto) se
        recuerda por huella del diario y no se reevalúa en cada ciclo."""
        resultado: dict = {"recuperados": [], "en_revision": [], "omitidos": 0}
        if self not in _activas or self._lease is not lease or not getattr(lease, "vigente", False):
            return resultado
        revision = _leer_json(self._ruta_revision, {})
        revision = revision if isinstance(revision, dict) else {}

        def orden(rel: str):
            partes = rel.split("/")
            try:
                return int(partes[-1].removesuffix(".json")), rel
            except ValueError:
                return 0, rel

        abiertos = sorted((rel for rel, sha in self.manifiesto.items()
                           if sha and rel.startswith(CARPETA_DIARIOS + "/") and rel != self._diario), key=orden)
        for rel in abiertos:
            sha = self.manifiesto.get(rel)
            if not sha:
                continue  # lo cerró una recuperación anterior de este ciclo (cadena "cierra")
            previo = revision.get(rel)
            if isinstance(previo, dict) and previo.get("sha256") == sha and previo.get("permanente"):
                resultado["omitidos"] += 1
                resultado["en_revision"].append(previo)
                continue
            if not getattr(lease, "vigente", False):
                break
            try:
                r = self.recuperar_turno(lease, rel, aplicar=True)
            except DiarioNoPersistido:
                break  # el lease se perdió: el turno se detiene solo
            except EstadoNoVerificado as error:
                entrada = {"diario": rel, "sha256": sha, "permanente": True,
                           "bloqueos": [{"codigo": "INTEGRIDAD", "detalle": str(error)}]}
            except Exception as error:  # noqa: BLE001 - transitorio: se reintenta el próximo ciclo
                entrada = {"diario": rel, "sha256": sha, "permanente": False,
                           "bloqueos": [{"codigo": "ERROR_TRANSITORIO", "detalle": f"{type(error).__name__}: {error}"}]}
            else:
                if r["estado"] == "RECUPERADO":
                    resultado["recuperados"].append({k: r.get(k) for k in ("diario", "escritor_id", "epoca", "version_final")}
                                                    | {"rutas": [x["ruta"] for x in r.get("rutas", []) if x["accion"] == "APLICAR"],
                                                       "documentos_recuperados": r.get("documentos_recuperados", [])})
                    revision.pop(rel, None)
                    continue
                if r["estado"] != "BLOQUEADO":
                    revision.pop(rel, None)
                    continue
                codigos = {b["codigo"] for b in r["bloqueos"]}
                entrada = {"diario": rel, "sha256": sha, "escritor_id": r.get("escritor_id"), "epoca": r.get("epoca"),
                           "bloqueos": r["bloqueos"], "permanente": codigos <= BLOQUEOS_PERMANENTES}
            log.warning("Turno interrumpido %s queda en revisión: %s", rel, [b["codigo"] for b in entrada["bloqueos"]])
            revision[rel] = entrada
            resultado["en_revision"].append(entrada)
        revision = {rel: v for rel, v in revision.items() if self.manifiesto.get(rel)}
        _escribir_json(self._ruta_revision, revision)
        return resultado

    def _descargar_verificado(self, sha: str) -> bytes:
        datos = self.cliente.descargar(sha)
        if hashlib.sha256(datos).hexdigest() != sha:
            raise EstadoNoVerificado("contenido Cloud recuperado no coincide con su huella")
        return datos

    def _escribir_desde_nube(self, rel: str, datos: bytes | None) -> None:
        destino = self._abs(rel)
        if datos is None:
            destino.unlink(missing_ok=True)
            return
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporal = destino.with_name(f".{destino.name}.recuperar.{os.getpid()}.tmp")
        temporal.write_bytes(datos)
        os.replace(temporal, destino)

    def _confirmar_rutas(self, lease, rutas, *, extra: list[list] | None = None,
                         conocidos: dict | None = None, al_avanzar=None) -> list[list]:
        rutas = [r for r in rutas if rastreable(r)]
        locales = self._huellas_locales(rutas)
        # P0.3: lo que este turno escribió (huella custodiada al escribir) es
        # lo que se confirma, aunque la raíz muestre otra cosa: un contenido
        # que apareció después (escritor anterior vía Drive) nunca se adopta.
        conocidos = {r: s for r, s in (conocidos or {}).items() if r in locales}
        ajenos = sorted(r for r, s in conocidos.items() if locales[r] != s)
        if ajenos:
            log.warning("Estado confirmado: %d ruta(s) con contenido ajeno en la raíz; se confirma lo escrito por el turno: %s",
                        len(ajenos), ajenos[:5])
        self.ajenos_descartados = ajenos
        locales.update(conocidos)
        cambios = [[rel, sha] for rel, sha in sorted(locales.items()) if self.manifiesto.get(rel, "ausente") != sha]
        # Una ruta nueva que ya no existe (temporal efímero) no aporta estado.
        cambios = [c for c in cambios if c[1] is not None or c[0] in self.manifiesto]
        extra = [list(par) for par in (extra or []) if es_ruta_custodia(par[0])]
        if not cambios and not extra:
            return []
        # Un borrado observado por el hook es intención del turno; sólo los
        # inferidos de la raíz (unidad quizá desmontada) se recomprueban.
        borrados = [rel for rel, sha in cambios if sha is None and rel not in conocidos]
        if borrados:
            # Google Drive se reinicia solo y desmonta la unidad unos segundos:
            # sin raíz todo parece borrado. Un borrado se confirma sólo si la
            # raíz sigue montada y una segunda comprobación lo ratifica; si no,
            # el diario local queda para el próximo turno.
            self._exigir_raiz_disponible()
            if any(self._huellas_locales(borrados).values()):
                raise EstadoNoVerificado("un archivo dado por borrado sigue en la raíz; no se confirma")
            self._exigir_raiz_disponible()
        huellas = sorted({sha for _rel, sha in cambios if sha})
        for sha in self.cliente.faltantes(huellas) if huellas else []:
            rel = next(r for r, s in cambios if s == sha)
            try:
                datos = self._abs(rel).read_bytes()
            except OSError:
                datos = b""
            if hashlib.sha256(datos).hexdigest() != sha:
                raise EstadoNoVerificado(f"{rel} cambió durante la confirmación")
            self.cliente.subir(sha, datos, lease.lease_token)
        # Con más de LOTE_CONFIRMACION rutas la confirmación se divide (cada
        # solicitud debe caber en el timeout del cliente). El estado operativo
        # (dataset, ledger, bandeja, auditoría, estado_operacion) va en el
        # ÚLTIMO bloque, junto con el cierre del diario: un corte entre bloques
        # nunca deja publicados por separado el dato y su asiento o auditoría.
        cambios.sort(key=lambda par: (par[0].startswith("operacion/actual/"), par[0]))
        estado_op = [par for par in cambios if par[0].startswith("operacion/actual/")]
        otros = [par for par in cambios if not par[0].startswith("operacion/actual/")]

        def trozos(pares):
            return [pares[i:i + LOTE_CONFIRMACION] for i in range(0, len(pares), LOTE_CONFIRMACION)]

        if len(cambios) > LOTE_CONFIRMACION and estado_op and otros and len(estado_op) <= LOTE_CONFIRMACION:
            lotes = trozos(otros) + [estado_op]
        else:
            lotes = trozos(cambios) or [[]]
        lotes[-1] = lotes[-1] + extra
        # Con varios bloques, la raíz publicada (Drive) recibe TODO junto al
        # final: nunca muestra un bloque intermedio sin el estado operativo
        # del último. Lo ya confirmado queda anotado de forma durable en
        # publicacion_pendiente.json: si el proceso se corta, la próxima
        # alineación lo publica (``_reintentar_publicacion``).
        sin_publicar: list[list] = []
        for indice, lote in enumerate(lotes):
            self.version = self.cliente.confirmar(lease.lease_token, self.version, lote)
            for rel, sha in lote:
                self.manifiesto[rel] = sha
            _escribir_json(self._ruta_manifiesto, {"version": self.version, "archivos": self.manifiesto})
            if indice < len(lotes) - 1:
                sin_publicar += lote
                self._anotar_publicacion_pendiente(lote)
                if al_avanzar is not None:
                    al_avanzar(lote)
                continue
            # P0.3.1: sólo después de que Cloud confirmó el último bloque.
            fallidas = set(self._publicar(sin_publicar + lote))
            if sin_publicar:
                self._retirar_publicacion_pendiente({rel for rel, _sha in sin_publicar} - fallidas)
        return cambios

    def _anotar_publicacion_pendiente(self, pares) -> None:
        if self.publicada is None:
            return
        pendiente = _leer_json(self._ruta_publicacion_pendiente, {})
        pendiente = pendiente if isinstance(pendiente, dict) else {}
        pendiente.update({rel: sha for rel, sha in pares if not es_ruta_custodia(rel)})
        _escribir_json(self._ruta_publicacion_pendiente, pendiente)

    def _retirar_publicacion_pendiente(self, rels) -> None:
        pendiente = _leer_json(self._ruta_publicacion_pendiente, None)
        if not isinstance(pendiente, dict) or not rels:
            return
        resto = {rel: sha for rel, sha in pendiente.items() if rel not in rels}
        if resto:
            _escribir_json(self._ruta_publicacion_pendiente, resto)
        else:
            self._ruta_publicacion_pendiente.unlink(missing_ok=True)

    def _exigir_raiz_disponible(self) -> None:
        try:
            disponible = self.raiz.is_dir()
        except OSError:
            disponible = False
        if not disponible:
            raise EstadoNoVerificado("raíz operacional no disponible; no se confirman borrados")

    # -------------------------------------------------------------- semilla
    def rutas_semilla(self) -> list[str]:
        rels = []
        for carpeta in SEMILLA_CARPETAS:
            base = self._abs(carpeta)
            if base.is_dir():
                rels += [self._rel(p) for p in base.rglob("*") if p.is_file()]
        envios = self._abs(SEMILLA_ENVIOS)
        if envios.is_dir():
            rels += [self._rel(p) for p in envios.glob("*/envio.json") if p.is_file()]
        return sorted(r for r in rels if r and rastreable(r))

    def sembrar(self, lease) -> dict:
        """Activación: publica la línea base desde el equipo con el estado vigente."""
        return {"version": None, "confirmados": len(self._confirmar_rutas(lease, self.rutas_semilla())), "version_final": self.version}


def preparar_raiz_trabajo(raiz_publicada, raiz_trabajo) -> dict:
    """P0.3.1: la raíz de trabajo es una copia local, fuera de Drive, de la
    raíz publicada; desde aquí el Motor de este equipo escribe sólo en ella y
    la publicada recibe únicamente lo que Cloud confirma. No escribe en la
    publicada. La primera alineación deja la copia igual a la marca Cloud."""
    publicada, trabajo = Path(os.path.abspath(raiz_publicada)), Path(os.path.abspath(raiz_trabajo))
    if _misma_ruta(publicada, trabajo) or os.path.normcase(str(trabajo)).startswith(os.path.normcase(str(publicada)) + os.sep) \
            or os.path.normcase(str(publicada)).startswith(os.path.normcase(str(trabajo)) + os.sep):
        raise EstadoNoVerificado("la raíz de trabajo y la publicada deben ser carpetas separadas")
    if not publicada.is_dir():
        raise EstadoNoVerificado(f"raíz publicada inexistente: {publicada}")
    copiada = False
    if not trabajo.exists() or not any(trabajo.iterdir()):
        shutil.copytree(publicada, trabajo, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("*.tmp", ".atlas_lock_*", "desktop.ini", "~$*"))
        copiada = True
    _escribir_json(ruta_configuracion_publicacion(), {"raiz_trabajo": str(trabajo), "raiz_publicada": str(publicada)})
    return {"raiz_trabajo": str(trabajo), "raiz_publicada": str(publicada), "copiada": copiada,
            "configuracion": str(ruta_configuracion_publicacion())}


def verificar_sin_escribir(raiz, cliente: ClienteEstado, *, carpeta_local: Path | None = None) -> dict:
    """Sólo lectura: cuántos archivos locales difieren de la marca vigente."""
    custodia = CustodiaEstado(raiz, cliente, carpeta_local=carpeta_local)
    datos = cliente.manifiesto()
    completo = {ruta: sha for ruta, sha, _v in datos.get("archivos", [])}
    manifiesto = operacionales(completo)
    locales = custodia._huellas_locales(manifiesto)
    distintos = sorted(rel for rel, sha in locales.items() if sha != manifiesto[rel])
    return {"version": datos.get("version"), "protocolo_minimo": datos.get("protocolo_minimo"),
            "archivos": len(manifiesto), "distintos": len(distintos), "ejemplos": distintos[:10],
            "diarios_abiertos": sorted(r for r, s in completo.items() if s and r.startswith(CARPETA_DIARIOS + "/"))}


def leer_diarios_remotos(cliente: ClienteEstado, *, empresa_id: str | None = None) -> dict:
    """Sólo lectura, desde cualquier equipo de la empresa: los diarios de
    recuperación abiertos en Cloud, descargados y verificados por huella.

    ``vigente`` indica que nadie confirmó después de la última actualización
    del diario: las escrituras de ese turno serían el estado más nuevo."""
    datos = cliente.manifiesto()
    version = int(datos.get("version", -1))
    diarios = []
    for rel, sha, version_publicacion in datos.get("archivos", []):
        if not sha or not rel.startswith(CARPETA_DIARIOS + "/"):
            continue
        diario = interpretar_diario(rel, cliente.descargar(sha), sha)
        if empresa_id is not None and diario["empresa_id"] != empresa_id:
            raise EstadoNoVerificado(f"diario {rel} pertenece a otra empresa: {diario['empresa_id']}")
        diarios.append({"ruta": rel, "sha256": sha, "version_publicacion": int(version_publicacion),
                        "vigente": int(version_publicacion) == version, "diario": diario})
    return {"version": version, "diarios": diarios}


def main(argv=None) -> int:
    import argparse
    from atlas_core.escritor_operativo import lease_desde_entorno
    parser = argparse.ArgumentParser(description="Estado operacional confirmado en Cloud (protocolo 2).")
    parser.add_argument("--raiz-atlas", required=True)
    accion = parser.add_mutually_exclusive_group(required=True)
    accion.add_argument("--sembrar", action="store_true", help="Activación: publica la línea base bajo lease (sólo el equipo con el estado vigente)")
    accion.add_argument("--verificar", action="store_true", help="Sólo lectura: compara la copia local con la marca vigente")
    accion.add_argument("--diarios", action="store_true", help="Sólo lectura: diarios de recuperación abiertos en Cloud, verificados")
    accion.add_argument("--recuperar-turno", metavar="DIARIO",
                        help="Bajo lease: recupera el turno caído de otro escritor desde Cloud (vista previa salvo --aplicar)")
    parser.add_argument("--aplicar", action="store_true", help="Con --recuperar-turno: aplica y confirma la recuperación")
    accion.add_argument("--preparar-raiz-trabajo", metavar="RAIZ_PUBLICADA",
                        help="P0.3.1, sin lease: crea --raiz-atlas como raíz de trabajo local desde la raíz publicada (Drive)")
    args = parser.parse_args(argv)
    if args.aplicar and not args.recuperar_turno:
        parser.error("--aplicar sólo acompaña a --recuperar-turno")
    if args.preparar_raiz_trabajo:
        print(json.dumps(preparar_raiz_trabajo(args.preparar_raiz_trabajo, args.raiz_atlas), ensure_ascii=False))
        return 0
    lease = lease_desde_entorno(raiz=args.raiz_atlas)
    if lease is None:
        parser.error("Falta ATLAS_CLOUD_MOTOR_TOKEN")
    if args.verificar:
        print(json.dumps(verificar_sin_escribir(args.raiz_atlas, lease.custodia.cliente), ensure_ascii=False))
        return 0
    if args.diarios:
        from atlas_core.aislamiento_empresas import empresa_de_raiz
        cliente = lease.custodia.cliente
        print(json.dumps(leer_diarios_remotos(cliente, empresa_id=empresa_de_raiz(args.raiz_atlas)), ensure_ascii=False))
        return 0
    if args.recuperar_turno:
        with lease:
            if not lease.adquirir():
                print(json.dumps({"estado": "SIN_LEASE", "motivo": lease.motivo or "ESCRITOR_OCUPADO"}))
                return 1
            resultado = lease.custodia.recuperar_turno(lease, args.recuperar_turno, aplicar=args.aplicar)
        print(json.dumps(resultado, ensure_ascii=False))
        return 0 if resultado["estado"] in {"RECUPERABLE", "RECUPERADO", "YA_CERRADO"} else 3
    with lease:
        if not lease.adquirir():
            print(json.dumps({"sembrado": False, "motivo": lease.motivo or "ESCRITOR_OCUPADO"}))
            return 1
        resultado = lease.custodia.sembrar(lease)
    print(json.dumps({"sembrado": True, **resultado}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    # Ejecutado con -m: delegar al módulo importado, el mismo que usa el lease
    # (un segundo audit hook y una segunda lista de custodias no registran nada).
    from atlas_core.estado_confirmado import main as _main
    raise SystemExit(_main())
