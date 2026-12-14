"""Abstracción de proveedor OCR (Bloques M1/M2).

El resto de Atlas debe depender de este contrato, no de easyocr.Reader
directamente. Dos implementaciones:

- EasyOCRProvider: envuelve las funciones ya existentes en atlas_core.ocr,
  en el mismo proceso (EasyOCR ya es dependencia del entorno principal).
- PaddleOCRProvider: ejecuta PaddleOCR en un proceso aislado — un runtime
  portable resuelto por atlas_core.paddle_runtime (nunca una ruta fija de
  este PC, nunca el entorno principal) — para no mezclar sus dependencias
  con las de Atlas. Habla con ese proceso por un protocolo JSON línea a
  línea sobre stdin/stdout (ver atlas_core/paddleocr_worker.py).

Selección de proveedor: crear_proveedor_ocr() intenta el proveedor
preferido (por defecto PaddleOCR: GPU si hay, si no CPU) y cae a EasyOCR si
no está disponible o falla al iniciar — nunca deja a Atlas sin poder leer
OCR, y siempre deja un log visible de cuál se usó.
"""
from __future__ import annotations

import collections
import hashlib
import json
import contextlib
import logging
import os
import queue
import re
import subprocess
import sys
import threading
from atlas_core.medicion_etapas import en_etapa as _en_etapa  # P0 14/12: sólo mide (sin efecto fuera de medir())
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from atlas_core.ocr import (
    BloqueOCR,
    ALLOWLIST_FECHA,
    ALLOWLIST_TRANSPORTE,
    _leer_region_focal,
    crear_lector_ocr,
    leer_bloques_imagen,
    leer_texto_imagen,
)
from atlas_core.paddle_runtime import asegurar_runtime_paddle
from atlas_core.rapidocr_adapter import BloqueRapidOCR, adaptar_bloques_rapidocr

logger = logging.getLogger(__name__)

RUTA_WORKER_PADDLE = Path(__file__).resolve().parent / "paddleocr_worker.py"
RUTA_WORKER_RAPIDOCR = Path(__file__).resolve().parent / "rapidocr_worker.py"
MODULO_WORKER_EASYOCR = "atlas_core.easyocr_worker"
RAIZ_PAQUETE_ATLAS = Path(__file__).resolve().parent.parent

TIMEOUT_INICIO_SEG = 120
TIMEOUT_COMANDO_SEG = 180
# El fallback automático de Paddle corre aislado: una carga/inferencia de
# EasyOCR bloqueada no puede retener el escritor global del PULL para siempre.
TIMEOUT_INICIO_EASYOCR_SEG = 120
TIMEOUT_COMANDO_EASYOCR_SEG = 180
# Plazo para recoger el stderr y el código de salida de un worker que YA
# cerró su stdout (terminó): nunca se acerca al timeout de cuelgue real.
ESPERA_CIERRE_WORKER_SEG = 5
# Cola del stderr del worker que se conserva para diagnóstico.
MAX_STDERR_CONSERVADO = 64 * 1024

# P0 14/12 (ingreso manual 493609): dentro de UN ingreso manual la
# recuperación focal de material crea otro proveedor RapidOCR y relee la
# imagen completa que el ingreso acababa de leer (mismo intérprete, mismo
# worker, mismos bytes). La respuesta del worker se reutiliza sólo si
# coinciden intérprete, operación, parámetros y SHA-256 del contenido del
# archivo; se guarda la línea JSON tal cual y se vuelve a decodificar, así
# que cada llamador recibe objetos nuevos, idénticos a una lectura fresca.
# Sólo dentro de :func:`reutilizar_resultados_ocr` (desktop_operacion la
# abre durante 'ingresar'); al salir la memoria se vacía.
MAXIMO_RESULTADOS_OCR_REUTILIZABLES = 16
_resultados_reutilizables: "collections.OrderedDict[tuple, str]" = collections.OrderedDict()
_cerrojo_resultados = threading.Lock()
_reutilizacion_activa = 0


@contextlib.contextmanager
def reutilizar_resultados_ocr():
    global _reutilizacion_activa
    with _cerrojo_resultados:
        _reutilizacion_activa += 1
    try:
        yield
    finally:
        with _cerrojo_resultados:
            _reutilizacion_activa -= 1
            if not _reutilizacion_activa:
                _resultados_reutilizables.clear()


def _clave_resultado_reutilizable(ruta_python: Path, kwargs: dict) -> tuple | None:
    if not _reutilizacion_activa or "ruta" not in kwargs:
        return None
    try:
        contenido = Path(str(kwargs["ruta"])).read_bytes()
    except OSError:
        return None
    parametros = json.dumps({k: v for k, v in kwargs.items() if k != "ruta"}, sort_keys=True)
    return (str(ruta_python), str(RUTA_WORKER_RAPIDOCR), parametros, hashlib.sha256(contenido).hexdigest())


class ProveedorOCRNoDisponible(RuntimeError):
    """El proveedor no pudo iniciarse o dejó de responder.

    El mensaje es apto para mostrarse (sin traceback ni rutas internas);
    ``detalle_tecnico`` conserva el stderr del worker, que además se
    registra completo en el log."""

    def __init__(self, mensaje: str, detalle_tecnico: str = "") -> None:
        super().__init__(mensaje)
        self.detalle_tecnico = detalle_tecnico


class _DrenadorStderr:
    """Lee el stderr del worker en un hilo propio desde que el proceso nace.

    Sin esto, un worker que escribe más que el búfer del pipe (~4 KB en
    Windows; p. ej. un traceback de importación) queda bloqueado en esa
    escritura sin terminar nunca, y Atlas sólo lo detectaba al vencer el
    timeout de arranque -- con el error real oculto. Conserva la cola del
    texto (``MAX_STDERR_CONSERVADO``)."""

    def __init__(self, stream: Any) -> None:
        self._partes: list[str] = []
        self._tamano = 0
        self._candado = threading.Lock()
        self._hilo = threading.Thread(target=self._leer, args=(stream,), daemon=True)
        self._hilo.start()

    def _leer(self, stream: Any) -> None:
        try:
            while True:
                fragmento = stream.read(4096)
                if not fragmento:
                    return
                with self._candado:
                    self._partes.append(fragmento)
                    self._tamano += len(fragmento)
                    while self._tamano > MAX_STDERR_CONSERVADO and len(self._partes) > 1:
                        self._tamano -= len(self._partes.pop(0))
        except (OSError, ValueError):
            return

    def texto(self, espera_seg: float = 0.0) -> str:
        if espera_seg > 0:
            self._hilo.join(espera_seg)
        with self._candado:
            return "".join(self._partes)[-MAX_STDERR_CONSERVADO:]


_PATRON_RUTA_WINDOWS = re.compile(r"[A-Za-z]:[\\/][^\"'\s]*")


def _resumen_error_worker(stderr: str) -> str:
    """Última línea significativa del stderr (normalmente ``Tipo: mensaje``
    de la excepción), con las rutas reducidas a su nombre de archivo."""
    lineas = [linea.strip() for linea in str(stderr or "").splitlines() if linea.strip()]
    if not lineas:
        return "sin detalle en stderr"
    ultima = _PATRON_RUTA_WINDOWS.sub(
        lambda m: re.split(r"[\\/]", m.group(0).rstrip("\\/"))[-1], lineas[-1]
    )
    return ultima[:300]


def _leer_linea_con_timeout(stream, timeout_seg: float) -> str | None:
    """`stream.readline()` acotado (Bloque P2 -- BLOQUEO REAL DE
    PROCESAMIENTO DESKTOP).

    Un pipe de `subprocess` en Windows no admite timeout nativo en
    `readline()`; la lectura se delega a un hilo daemon y se espera con
    `queue.get(timeout=...)`. Devuelve la línea leída (puede ser "" si el
    proceso cerró el pipe -- caso YA manejado por el llamador), o `None`
    si no llegó nada dentro del plazo: el proceso worker (o algo que él
    haya lanzado internamente, ej. un subproceso propio de PaddlePaddle)
    quedó sin responder -- nunca se asume la causa aquí, sólo se reporta
    el hecho observable. El hilo lector puede seguir bloqueado tras el
    timeout; se deja como daemon para no impedir que el proceso principal
    continúe, y el llamador debe matar el proceso worker para liberarlo."""
    resultado: queue.Queue = queue.Queue(maxsize=1)

    def _leer() -> None:
        try:
            resultado.put(stream.readline())
        except (OSError, ValueError):
            resultado.put("")

    hilo = threading.Thread(target=_leer, daemon=True)
    hilo.start()
    try:
        return resultado.get(timeout=timeout_seg)
    except queue.Empty:
        return None


def _matar_arbol_proceso(proceso: "subprocess.Popen") -> None:
    """Termina el proceso worker Y sus descendientes (Bloque P2).

    Un worker puede lanzar internamente subprocesos propios (comprobado en
    vivo: PaddlePaddle aísla la detección de dispositivo/GPU en un proceso
    hijo separado) -- `proceso.kill()` sólo mata al hijo directo y dejaría
    huérfano cualquier nieto atascado. `taskkill /T` mata el árbol completo;
    es una herramienta nativa de Windows (Atlas es Windows-only), sin
    dependencia nueva."""
    try:
        desktop = sys.modules.get('atlas_core.desktop_operacion')
        permiso = desktop.permiso_cierre_worker_ocr(proceso.pid) if desktop else contextlib.nullcontext()
        with permiso:
            subprocess.run(
                ["taskkill", "/PID", str(proceso.pid), "/T", "/F"],
                capture_output=True, timeout=15,
            )
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        proceso.kill()
    except OSError:
        pass


@runtime_checkable
class ProveedorOCR(Protocol):
    """Contrato mínimo que el resto de Atlas puede asumir de cualquier motor OCR."""

    def leer_texto(self, ruta_imagen: str | Path) -> list[str]:
        """Texto completo de la imagen, como lista de bloques/líneas."""
        ...

    def leer_bloques(self, ruta_imagen: str | Path) -> list[BloqueOCR]:
        """Bloques OCR con geometría (bounding_box) y confianza."""
        ...

    def leer_focal(
        self, ruta_imagen: str | Path, caja: tuple[float, float, float, float], allowlist: str
    ) -> dict[str, Any]:
        """Lectura focal de una región: recorte + 4 variantes, mismo formato que
        atlas_core.ocr._leer_region_focal: {"recorte":..., "lecturas": [...]}."""
        ...


class EasyOCRProvider:
    """Envuelve las funciones EasyOCR ya existentes en atlas_core.ocr, sin cambiarlas."""

    def __init__(self, lector: Any = None) -> None:
        self._lector = lector

    def _lector_o_crear(self) -> Any:
        if self._lector is None:
            self._lector = crear_lector_ocr()
        return self._lector

    def leer_texto(self, ruta_imagen: str | Path) -> list[str]:
        return leer_texto_imagen(ruta_imagen, lector=self._lector_o_crear())

    def leer_bloques(self, ruta_imagen: str | Path) -> list[BloqueOCR]:
        return leer_bloques_imagen(ruta_imagen, lector=self._lector_o_crear())

    def leer_focal(
        self, ruta_imagen: str | Path, caja: tuple[float, float, float, float], allowlist: str
    ) -> dict[str, Any]:
        return _leer_region_focal(ruta_imagen, caja, lector=self._lector_o_crear(), allowlist=allowlist)


class EasyOCRWorkerProvider:
    """EasyOCR acotado en un worker para el fallback automático del PULL.

    No reemplaza ``EasyOCRProvider``: éste conserva el contrato de uso
    explícito en proceso. Este adaptador existe para el camino degradado desde
    PaddleOCR, donde un timeout debe liberar CPU, lock y lease para la guía
    siguiente. El worker no escribe datos de Atlas; sólo devuelve OCR por
    stdout y se mata junto a sus descendientes al vencer el límite.
    """

    def __init__(self, ruta_python: Path | None = None) -> None:
        self._ruta_python = ruta_python or Path(sys.executable)
        self._proceso: subprocess.Popen | None = None
        self._drenador_stderr: _DrenadorStderr | None = None

    def _detalle(self) -> str:
        return self._drenador_stderr.texto(ESPERA_CIERRE_WORKER_SEG) if self._drenador_stderr else ""

    def _asegurar_proceso(self) -> subprocess.Popen:
        if self._proceso is not None and self._proceso.poll() is None:
            return self._proceso
        proceso = subprocess.Popen(
            [str(self._ruta_python), "-m", MODULO_WORKER_EASYOCR],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, bufsize=1, cwd=str(RAIZ_PAQUETE_ATLAS),
        )
        self._drenador_stderr = _DrenadorStderr(proceso.stderr)
        linea = _leer_linea_con_timeout(proceso.stdout, TIMEOUT_INICIO_EASYOCR_SEG)
        if linea is None:
            _matar_arbol_proceso(proceso)
            raise ProveedorOCRNoDisponible(
                f"El worker de EasyOCR no respondió en {TIMEOUT_INICIO_EASYOCR_SEG}s al iniciar "
                "(se detuvo para no bloquear el lote indefinidamente).", self._detalle(),
            )
        if not linea:
            _matar_arbol_proceso(proceso)
            raise ProveedorOCRNoDisponible(
                f"El worker de EasyOCR terminó al iniciar: {_resumen_error_worker(self._detalle())}", self._detalle(),
            )
        try:
            respuesta = json.loads(linea)
        except json.JSONDecodeError as error:
            _matar_arbol_proceso(proceso)
            raise ProveedorOCRNoDisponible("El worker de EasyOCR devolvió un inicio inválido", self._detalle()) from error
        if not respuesta.get("ok"):
            _matar_arbol_proceso(proceso)
            raise ProveedorOCRNoDisponible(
                f"El worker de EasyOCR falló al iniciar: {respuesta.get('error', 'sin detalle')}", self._detalle(),
            )
        self._proceso = proceso
        logger.info("EasyOCRWorkerProvider iniciado para fallback acotado")
        return proceso

    def _comando(self, **kwargs: Any) -> Any:
        proceso = self._asegurar_proceso()
        try:
            proceso.stdin.write(json.dumps(kwargs) + "\n")
            proceso.stdin.flush()
            linea = _leer_linea_con_timeout(proceso.stdout, TIMEOUT_COMANDO_EASYOCR_SEG)
        except (BrokenPipeError, OSError) as error:
            self._proceso = None
            raise ProveedorOCRNoDisponible(f"El worker de EasyOCR murió: {error}", self._detalle()) from error
        if linea is None:
            _matar_arbol_proceso(proceso)
            self._proceso = None
            raise ProveedorOCRNoDisponible(
                f"El worker de EasyOCR no respondió en {TIMEOUT_COMANDO_EASYOCR_SEG}s procesando "
                f"{kwargs.get('ruta')} (se detuvo para no bloquear el lote indefinidamente).", self._detalle(),
            )
        if not linea:
            _matar_arbol_proceso(proceso)
            self._proceso = None
            raise ProveedorOCRNoDisponible(
                f"El worker de EasyOCR terminó procesando {Path(str(kwargs.get('ruta'))).name}: "
                f"{_resumen_error_worker(self._detalle())}", self._detalle(),
            )
        respuesta = json.loads(linea)
        if not respuesta.get("ok"):
            raise RuntimeError(f"Error de EasyOCR procesando {kwargs.get('ruta')}: {respuesta.get('error')}")
        return respuesta["resultado"]

    def leer_texto(self, ruta_imagen: str | Path) -> list[str]:
        return [str(linea) for linea in self._comando(op="texto", ruta=str(ruta_imagen))]

    def leer_bloques(self, ruta_imagen: str | Path) -> list[BloqueOCR]:
        salida = []
        for bloque in self._comando(op="bloques", ruta=str(ruta_imagen)):
            puntos = tuple((float(p[0]), float(p[1])) for p in bloque["bbox"])
            if len(puntos) == 4:
                salida.append(BloqueOCR(str(bloque.get("texto", "")), puntos, float(bloque["confianza"])))
        return salida

    def leer_focal(
        self, ruta_imagen: str | Path, caja: tuple[float, float, float, float], allowlist: str
    ) -> dict[str, Any]:
        return dict(self._comando(op="focal", ruta=str(ruta_imagen), caja=list(caja), allowlist=allowlist))

    def cerrar(self) -> None:
        proceso, self._proceso = self._proceso, None
        if proceso is None or proceso.poll() is not None:
            return
        try:
            proceso.stdin.close()
        except (AttributeError, OSError):
            pass
        try:
            proceso.terminate()
            proceso.wait(timeout=ESPERA_CIERRE_WORKER_SEG)
        except (OSError, subprocess.TimeoutExpired):
            _matar_arbol_proceso(proceso)


def _gpu_nvidia_disponible() -> bool:
    """Detección genérica: ¿hay una GPU NVIDIA utilizable? Sin hardcodear ningún modelo."""
    try:
        resultado = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=10,
        )
        return resultado.returncode == 0 and bool(resultado.stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        return False


class PaddleOCRProvider:
    """Ejecuta PaddleOCR en un proceso del runtime aislado (nunca en el entorno principal).

    La ruta del runtime se resuelve vía atlas_core.paddle_runtime — portable,
    sin ningún nombre de usuario ni ruta de este PC hardcodeados. Selecciona
    GPU si hay una NVIDIA disponible, si no CPU (con el workaround
    enable_mkldnn=False). El proceso worker se mantiene vivo entre llamadas
    para no recargar el modelo en cada imagen.
    """

    def __init__(self, device: str | None = None, ruta_python: Path | None = None) -> None:
        self._device = device or ("gpu" if _gpu_nvidia_disponible() else "cpu")
        self._ruta_python_forzada = ruta_python
        self._proceso: subprocess.Popen | None = None
        self._drenador_stderr: _DrenadorStderr | None = None
        self._fallback_easyocr: EasyOCRWorkerProvider | None = None
        self._degradado_a_easyocr = False

    @property
    def device(self) -> str:
        return self._device

    def _asegurar_proceso(self) -> subprocess.Popen:
        if self._proceso is not None and self._proceso.poll() is None:
            return self._proceso

        ruta_python = self._ruta_python_forzada or asegurar_runtime_paddle()
        if ruta_python is None:
            raise ProveedorOCRNoDisponible("No se pudo preparar el runtime aislado de PaddleOCR")
        if not Path(ruta_python).exists():
            raise ProveedorOCRNoDisponible(
                f"No se encontró el intérprete del runtime de PaddleOCR: {ruta_python}"
            )

        proceso = subprocess.Popen(
            [str(ruta_python), str(RUTA_WORKER_PADDLE)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, bufsize=1,
        )
        self._drenador_stderr = _DrenadorStderr(proceso.stderr)
        proceso.stdin.write(json.dumps({"device": self._device}) + "\n")
        proceso.stdin.flush()
        linea = _leer_linea_con_timeout(proceso.stdout, TIMEOUT_INICIO_SEG)
        if linea is None:
            _matar_arbol_proceso(proceso)
            detalle = self._drenador_stderr.texto(ESPERA_CIERRE_WORKER_SEG)
            logger.warning(
                "Worker PaddleOCR sin respuesta en %ss al iniciar; stderr:\n%s",
                TIMEOUT_INICIO_SEG, detalle,
            )
            raise ProveedorOCRNoDisponible(
                f"El worker de PaddleOCR no respondió en {TIMEOUT_INICIO_SEG}s al iniciar "
                "(el proceso quedó sin completar el arranque -- puede deberse a una "
                "dependencia nativa bloqueada por una política del sistema operativo, "
                "un proceso interno colgado, u otra causa; se detuvo el proceso worker "
                "para no bloquear el lote indefinidamente).",
                detalle,
            )
        if not linea:
            raise self._worker_terminado(proceso, "al iniciar")
        respuesta = json.loads(linea)
        if not respuesta.get("ok"):
            _matar_arbol_proceso(proceso)
            raise ProveedorOCRNoDisponible(f"El worker de PaddleOCR falló al iniciar: {respuesta}")
        logger.info("PaddleOCRProvider iniciado (device=%s)", respuesta.get("device"))
        self._proceso = proceso
        return proceso

    def _worker_terminado(self, proceso: subprocess.Popen, momento: str) -> ProveedorOCRNoDisponible:
        """El worker cerró su stdout: recoge código de salida y stderr (ya
        drenado, nunca bloquea), deja el detalle completo en el log y
        devuelve un error con un resumen sin traceback ni rutas."""
        try:
            codigo = proceso.wait(timeout=ESPERA_CIERRE_WORKER_SEG)
        except subprocess.TimeoutExpired:
            _matar_arbol_proceso(proceso)
            codigo = None
        drenador = self._drenador_stderr
        detalle = drenador.texto(ESPERA_CIERRE_WORKER_SEG) if drenador is not None else ""
        logger.warning("Worker PaddleOCR terminó %s (código %s); stderr:\n%s", momento, codigo, detalle)
        return ProveedorOCRNoDisponible(
            f"El worker de PaddleOCR terminó {momento} (código {codigo}): {_resumen_error_worker(detalle)}",
            detalle,
        )

    def _comando(self, **kwargs: Any) -> Any:
        proceso = self._asegurar_proceso()
        try:
            proceso.stdin.write(json.dumps(kwargs) + "\n")
            proceso.stdin.flush()
            linea = _leer_linea_con_timeout(proceso.stdout, TIMEOUT_COMANDO_SEG)
        except (BrokenPipeError, OSError) as exc:
            raise ProveedorOCRNoDisponible(f"El proceso worker de PaddleOCR murió: {exc}") from exc
        if linea is None:
            _matar_arbol_proceso(proceso)
            self._proceso = None
            raise ProveedorOCRNoDisponible(
                f"El worker de PaddleOCR no respondió en {TIMEOUT_COMANDO_SEG}s procesando "
                f"{kwargs.get('ruta')} (se detuvo el proceso worker para no bloquear el "
                "lote indefinidamente; se reintentará con un proceso worker nuevo en el "
                "siguiente documento)."
            )
        if not linea:
            self._proceso = None
            raise self._worker_terminado(proceso, f"procesando {Path(str(kwargs.get('ruta'))).name}")
        respuesta = json.loads(linea)
        if not respuesta.get("ok"):
            raise RuntimeError(f"Error de PaddleOCR procesando {kwargs.get('ruta')}: {respuesta.get('error')}")
        return respuesta["resultado"]

    def _easyocr(self) -> EasyOCRWorkerProvider:
        if self._fallback_easyocr is None:
            self._fallback_easyocr = EasyOCRWorkerProvider()
        return self._fallback_easyocr

    def _con_fallback_easyocr(self, operacion: str, ruta: str | Path, leer_paddle, leer_easyocr):
        """Reintenta una operación fallida de Paddle una sola vez con EasyOCR.

        El fallback sólo captura la señal operacional del worker Paddle. Si
        EasyOCR falla, su excepción se propaga sin volver a Paddle ni crear
        un ciclo entre proveedores.
        """
        if self._degradado_a_easyocr:
            mensaje = f"PaddleOCR degradado; usando EasyOCR directamente para {operacion} de {ruta}"
            logger.warning(mensaje)
            print(f"[Atlas OCR] {mensaje}")
            return leer_easyocr()
        try:
            return leer_paddle()
        except ProveedorOCRNoDisponible as exc:
            self._degradado_a_easyocr = True
            mensaje = (
                f"PaddleOCR no disponible durante {operacion} de {ruta}; degradado a EasyOCR "
                f"para esta instancia y reintentando una vez con EasyOCR: {exc}"
            )
            logger.warning(mensaje)
            print(f"[Atlas OCR] {mensaje}")
            try:
                return leer_easyocr()
            except Exception as error_easyocr:
                logger.warning(
                    "EasyOCR también falló durante %s de %s; PaddleOCR: %s; EasyOCR: %s",
                    operacion, ruta, exc, error_easyocr,
                )
                raise ProveedorOCRNoDisponible(
                    f"PaddleOCR y EasyOCR no estuvieron disponibles durante {operacion} de {ruta}. "
                    f"PaddleOCR: {exc}. EasyOCR: {error_easyocr}",
                    getattr(error_easyocr, "detalle_tecnico", ""),
                ) from error_easyocr

    def leer_texto(self, ruta_imagen: str | Path) -> list[str]:
        return self._con_fallback_easyocr(
            "texto", ruta_imagen,
            lambda: (
                str(resultado).split("\n")
                if (resultado := self._comando(op="texto", ruta=str(ruta_imagen))) else []
            ),
            lambda: self._easyocr().leer_texto(ruta_imagen),
        )

    def leer_bloques(self, ruta_imagen: str | Path) -> list[BloqueOCR]:
        def convertir(crudos) -> list[BloqueOCR]:
            bloques = []
            for b in crudos:
                bbox = b.get("bbox")
                if not bbox or len(bbox) != 4:
                    continue
                puntos = tuple((float(p[0]), float(p[1])) for p in bbox)
                conf = b.get("confianza")
                bloques.append(BloqueOCR(texto=str(b.get("texto", "")), bounding_box=puntos, confianza=float(conf) if conf is not None else 0.0))
            return bloques

        return self._con_fallback_easyocr(
            "bloques", ruta_imagen,
            lambda: convertir(self._comando(op="bloques", ruta=str(ruta_imagen))),
            lambda: self._easyocr().leer_bloques(ruta_imagen),
        )

    def leer_focal(
        self, ruta_imagen: str | Path, caja: tuple[float, float, float, float], allowlist: str
    ) -> dict[str, Any]:
        # allowlist se ignora: PaddleOCR no expone una lista blanca de caracteres
        # equivalente en su API publica; el recorte/margen/variantes son
        # idénticos a EasyOCRProvider, la limitación de caracteres queda del
        # lado de extraer_fecha/consenso, que ya validan el formato resultante.
        return self._con_fallback_easyocr(
            "lectura focal", ruta_imagen,
            lambda: self._comando(op="focal", ruta=str(ruta_imagen), caja=list(caja)),
            lambda: self._easyocr().leer_focal(ruta_imagen, caja, allowlist),
        )

    def cerrar(self) -> None:
        if self._proceso is not None and self._proceso.poll() is None:
            try:
                self._proceso.stdin.close()
            except OSError:
                pass
            self._proceso.terminate()
        self._proceso = None
        if self._fallback_easyocr is not None:
            self._fallback_easyocr.cerrar()
            self._fallback_easyocr = None


class RapidOCRProvider:
    """RapidOCR/ONNX Runtime en CPU, siempre en un worker aislado.

    Se selecciona sólo con ``ATLAS_OCR_PROVIDER=rapidocr``. El intérprete es
    ``ATLAS_RAPIDOCR_PYTHON`` o, para pruebas/integraciones controladas, el
    recibido en ``ruta_python``; nunca instala dependencias ni reemplaza a
    PaddleOCR/EasyOCR. Mantiene en memoria la evidencia cruda/adaptada de la
    última imagen para que texto y geometría provengan de la misma lectura.
    """

    def __init__(self, ruta_python: Path | None = None) -> None:
        configurada = os.environ.get("ATLAS_RAPIDOCR_PYTHON", "").strip()
        self._ruta_python = ruta_python or (Path(configurada) if configurada else Path(sys.executable))
        self._proceso: subprocess.Popen | None = None
        self._drenador_stderr: _DrenadorStderr | None = None
        self._cache_ruta: str | None = None
        self._cache_bloques: list[BloqueRapidOCR] | None = None

    @property
    def evidencia_ultima(self) -> tuple[BloqueRapidOCR, ...]:
        """Traza en memoria; el Motor no la persiste ni la usa para decidir."""
        return tuple(self._cache_bloques or ())

    @_en_etapa('ocr.inicializacion')
    def _asegurar_proceso(self) -> subprocess.Popen:
        if self._proceso is not None and self._proceso.poll() is None:
            return self._proceso
        if not self._ruta_python.exists():
            raise ProveedorOCRNoDisponible(
                "No se encontró el intérprete RapidOCR configurado; defina ATLAS_RAPIDOCR_PYTHON."
            )
        proceso = subprocess.Popen(
            [str(self._ruta_python), str(RUTA_WORKER_RAPIDOCR)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, bufsize=1,
        )
        self._drenador_stderr = _DrenadorStderr(proceso.stderr)
        linea = _leer_linea_con_timeout(proceso.stdout, TIMEOUT_INICIO_SEG)
        if linea is None:
            _matar_arbol_proceso(proceso)
            detalle = self._drenador_stderr.texto(ESPERA_CIERRE_WORKER_SEG)
            raise ProveedorOCRNoDisponible(
                f"El worker de RapidOCR no respondió en {TIMEOUT_INICIO_SEG}s al iniciar.", detalle
            )
        if not linea:
            raise self._worker_terminado(proceso, "al iniciar")
        respuesta = json.loads(linea)
        if not respuesta.get("ok"):
            _matar_arbol_proceso(proceso)
            raise ProveedorOCRNoDisponible(f"El worker de RapidOCR falló al iniciar: {respuesta.get('error')}")
        self._proceso = proceso
        logger.info("RapidOCRProvider iniciado (CPU, worker aislado)")
        return proceso

    def _worker_terminado(self, proceso: subprocess.Popen, momento: str) -> ProveedorOCRNoDisponible:
        try:
            codigo = proceso.wait(timeout=ESPERA_CIERRE_WORKER_SEG)
        except subprocess.TimeoutExpired:
            _matar_arbol_proceso(proceso)
            codigo = None
        detalle = self._drenador_stderr.texto(ESPERA_CIERRE_WORKER_SEG) if self._drenador_stderr else ""
        logger.warning("Worker RapidOCR terminó %s (código %s); stderr:\n%s", momento, codigo, detalle)
        return ProveedorOCRNoDisponible(
            f"El worker de RapidOCR terminó {momento} (código {codigo}): {_resumen_error_worker(detalle)}", detalle
        )

    @_en_etapa('ocr.lectura')
    def _comando(self, **kwargs: Any) -> Any:
        clave = _clave_resultado_reutilizable(self._ruta_python, kwargs)
        if clave is not None:
            with _cerrojo_resultados:
                previa = _resultados_reutilizables.get(clave)
            if previa is not None:
                return json.loads(previa)["resultado"]
        proceso = self._asegurar_proceso()
        try:
            proceso.stdin.write(json.dumps(kwargs) + "\n")
            proceso.stdin.flush()
            linea = _leer_linea_con_timeout(proceso.stdout, TIMEOUT_COMANDO_SEG)
        except (BrokenPipeError, OSError) as exc:
            raise ProveedorOCRNoDisponible(f"El proceso worker de RapidOCR murió: {exc}") from exc
        if linea is None:
            _matar_arbol_proceso(proceso)
            self._proceso = None
            raise ProveedorOCRNoDisponible(
                f"El worker de RapidOCR no respondió en {TIMEOUT_COMANDO_SEG}s procesando {kwargs.get('ruta')}."
            )
        if not linea:
            self._proceso = None
            raise self._worker_terminado(proceso, f"procesando {Path(str(kwargs.get('ruta'))).name}")
        respuesta = json.loads(linea)
        if not respuesta.get("ok"):
            raise RuntimeError(f"Error de RapidOCR procesando {kwargs.get('ruta')}: {respuesta.get('error')}")
        if clave is not None:
            with _cerrojo_resultados:
                _resultados_reutilizables[clave] = linea
                while len(_resultados_reutilizables) > MAXIMO_RESULTADOS_OCR_REUTILIZABLES:
                    _resultados_reutilizables.popitem(last=False)
        return respuesta["resultado"]

    def _bloques_adaptados(self, ruta_imagen: str | Path) -> list[BloqueRapidOCR]:
        ruta = str(ruta_imagen)
        if self._cache_ruta != ruta:
            self._cache_bloques = adaptar_bloques_rapidocr(self._comando(op="bloques", ruta=ruta))
            self._cache_ruta = ruta
        return list(self._cache_bloques or [])

    def leer_texto(self, ruta_imagen: str | Path) -> list[str]:
        return [bloque.texto for bloque in self._bloques_adaptados(ruta_imagen)]

    def leer_bloques(self, ruta_imagen: str | Path) -> list[BloqueOCR]:
        return [bloque.a_bloque_atlas() for bloque in self._bloques_adaptados(ruta_imagen)]

    def leer_focal(
        self, ruta_imagen: str | Path, caja: tuple[float, float, float, float], allowlist: str
    ) -> dict[str, Any]:
        # RapidOCR no expone allowlist equivalente; el consenso/validadores
        # canónicos posteriores conservan esa responsabilidad.
        return dict(self._comando(op="focal", ruta=str(ruta_imagen), caja=list(caja)))

    def cerrar(self) -> None:
        if self._proceso is not None and self._proceso.poll() is None:
            try:
                self._proceso.stdin.close()
            except OSError:
                pass
            self._proceso.terminate()
        self._proceso = None
        self._cache_ruta, self._cache_bloques = None, None


PROVEEDORES_OCR_ADMITIDOS = frozenset({"paddleocr", "easyocr", "rapidocr"})


def resolver_preferencia_ocr_desde_entorno(entorno: dict[str, str] | None = None) -> str:
    """Devuelve la preferencia OCR explícita del proceso.

    La ausencia de ``ATLAS_OCR_PROVIDER`` conserva el contrato histórico
    (PaddleOCR preferido). Un valor desconocido es un error de configuración:
    nunca se degrada silenciosamente a otro motor.
    """
    fuente_entorno = os.environ if entorno is None else entorno
    valor = fuente_entorno.get("ATLAS_OCR_PROVIDER", "paddleocr")
    preferido = str(valor).strip().lower()
    if preferido not in PROVEEDORES_OCR_ADMITIDOS:
        admitidos = ", ".join(sorted(PROVEEDORES_OCR_ADMITIDOS))
        raise ValueError(
            f"ATLAS_OCR_PROVIDER inválido: {valor!r}. Valores admitidos: {admitidos}."
        )
    return preferido


def crear_proveedor_ocr(preferido: str | None = None) -> ProveedorOCR:
    """Selecciona el proveedor OCR activo, con fallback conservador a EasyOCR.

    PaddleOCR es el proveedor principal configurable; EasyOCR queda como
    fallback temporal si Paddle no está disponible (venv ausente, worker no
    arranca, etc.) — Atlas nunca se queda sin poder leer OCR por esto.

    Sin ``preferido`` explícito se usa ``ATLAS_OCR_PROVIDER`` (ausente =
    ``paddleocr``), así Desktop/CLI y el PULL respetan la misma selección.
    """
    if preferido is None:
        preferido = resolver_preferencia_ocr_desde_entorno()
    preferido = str(preferido).strip().lower()
    if preferido not in PROVEEDORES_OCR_ADMITIDOS:
        admitidos = ", ".join(sorted(PROVEEDORES_OCR_ADMITIDOS))
        raise ValueError(f"Proveedor OCR inválido: {preferido!r}. Valores admitidos: {admitidos}.")

    if preferido == "easyocr":
        logger.info("Proveedor OCR: EasyOCR (solicitado explícitamente)")
        print("[Atlas OCR] Proveedor activo: EasyOCR (solicitado explícitamente)")
        return EasyOCRProvider()

    if preferido == "rapidocr":
        if os.environ.get('ATLAS_OCR_MANUAL') == '1':
            from atlas_core.ocr_manual import RapidOCRManualProvider
            proveedor_rapidocr = RapidOCRManualProvider()
        else:
            proveedor_rapidocr = RapidOCRProvider()
        proveedor_rapidocr._asegurar_proceso()
        logger.info("Proveedor OCR: RapidOCR CPU (solicitado explícitamente)")
        print("[Atlas OCR] Proveedor activo: RapidOCR CPU (solicitado explícitamente)")
        return proveedor_rapidocr

    proveedor = PaddleOCRProvider()
    try:
        proveedor._asegurar_proceso()
    except ProveedorOCRNoDisponible as exc:
        mensaje = f"PaddleOCR no disponible, usando EasyOCR como fallback: {exc}"
        logger.warning(mensaje)
        print(f"[Atlas OCR] {mensaje}")  # visible en la CLI aunque no haya logging configurado
        return EasyOCRWorkerProvider()
    logger.info("Proveedor OCR: PaddleOCR (device=%s)", proveedor.device)
    print(f"[Atlas OCR] Proveedor activo: PaddleOCR (device={proveedor.device})")
    return proveedor
