"""Cliente del lease global de escritor operativo de Atlas Mobile Cloud.

La identidad vive en almacenamiento local del PC, nunca en la raíz Atlas ni
en Google Drive. Si Cloud no responde o el lease está ocupado, el llamador
queda en modo seguro: no inicia escrituras operacionales.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Callable


LEASE_HEARTBEAT_SEGUNDOS = 30.0
MARGEN_RELEVO_SEGUNDOS = 30.0
URL_CLOUD_POR_DEFECTO = "https://atlas-mobile-cloud-receiver.1986jaar.workers.dev"


class ErrorEscritorOperativo(RuntimeError):
    """``transitorio``: Cloud no disponible por un momento (HTTP 5xx/429,
    tiempo agotado, conexión). Lo demás (409, 4xx) es una respuesta firme."""

    def __init__(self, mensaje: str = "", *, transitorio: bool = False) -> None:
        super().__init__(mensaje)
        self.transitorio = transitorio


# P0 503 (02/12/2026): un 503 aislado del Worker (fallo transitorio de R2)
# abortaba la escritura a mitad de una corrección. Reintentos ACOTADOS sólo
# ante fallos transitorios: ~8 s en total, muy por debajo del lease (120 s).
ESPERAS_REINTENTO_SEGUNDOS = (0.5, 1.5, 3.0, 3.0)


def _dormir_reintento(segundos: float) -> None:
    import time
    time.sleep(segundos)


def es_transitorio(error: BaseException) -> bool:
    return bool(getattr(error, "transitorio", False))


def reintentar(funcion, *, describir: str = "", verificar=None):
    """Ejecuta ``funcion`` y la reintenta ante fallos transitorios. Si se da
    ``verificar`` (se llama tras cada fallo transitorio) y devuelve
    ``(True, valor)``, la operación ya surtió efecto (respuesta perdida) y no
    se repite. Agotados los intentos, propaga el último error."""
    esperas = (*ESPERAS_REINTENTO_SEGUNDOS, None)
    for intento, espera in enumerate(esperas):
        try:
            return funcion()
        except ErrorEscritorOperativo as error:
            if not es_transitorio(error) or espera is None:
                raise
            logging.getLogger(__name__).warning("Cloud transitorio en %s (intento %d): %s", describir, intento + 1, error)
            _dormir_reintento(espera)
            if verificar is not None:
                hecho, valor = verificar()
                if hecho:
                    return valor
    raise AssertionError("inalcanzable")


def _transitorio_http(codigo: int) -> bool:
    return codigo >= 500 or codigo == 429


class EscritorOcupado(ErrorEscritorOperativo):
    """Cloud respondió 409 a `/adquirir`: otro titular tiene el lease vigente,
    el último escritor conserva prioridad, o el protocolo es obsoleto."""

    def __init__(self, mensaje: str, codigo: str = "ESCRITOR_OCUPADO") -> None:
        super().__init__(mensaje)
        self.codigo = codigo


def _url(base_url: str, ruta: str) -> str:
    url = base_url.rstrip("/") + ruta
    if not url.startswith("https://"):
        raise ErrorEscritorOperativo("Escritor operativo requiere HTTPS saliente")
    return url


def _json(base_url: str, ruta: str, token: str, *, method: str = "GET", body: dict | None = None, timeout: float) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(_url(base_url, ruta), method=method, data=data, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json",
        "User-Agent": "Atlas-Escritor-Operativo/1.0",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        # Sólo ESCRITOR_OCUPADO produce 409 en /adquirir: estado legítimo y
        # transitorio, distinto de Cloud caído o credencial inválida.
        if error.code == 409 and ruta.endswith("/adquirir"):
            try:
                codigo = str(json.loads(error.read()).get("error") or "ESCRITOR_OCUPADO")
            except (OSError, ValueError, AttributeError):
                codigo = "ESCRITOR_OCUPADO"
            raise EscritorOcupado(f"Cloud escritor {method} {ruta}: {error}", codigo) from error
        raise ErrorEscritorOperativo(f"Cloud escritor {method} {ruta}: {error}",
                                     transitorio=_transitorio_http(error.code)) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise ErrorEscritorOperativo(f"Cloud escritor {method} {ruta}: {error}", transitorio=True) from error
    except json.JSONDecodeError as error:
        raise ErrorEscritorOperativo(f"Cloud escritor {method} {ruta}: {error}") from error


def ruta_identidad_escritor() -> Path:
    from atlas_core.aislamiento_empresas import base_local
    return base_local() / "escritor_operativo_id.txt"


def ruta_relevo_confirmado() -> Path:
    return ruta_identidad_escritor().parent / "escritor_operativo_relevo.json"


def leer_relevo_confirmado(ruta: Path) -> dict:
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def registrar_relevo_confirmado(ruta: Path, *, escritor_id: str, epoca: int) -> None:
    """Sólo tras `LIBERADO` de Cloud. Reemplazo atómico; si falla, el próximo
    relevo aplica el margen (conservador)."""
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_name(f"{ruta.name}.{os.getpid()}.tmp")
        temporal.write_text(json.dumps({"escritor_id": escritor_id, "epoca": epoca}), encoding="utf-8")
        os.replace(temporal, ruta)
    except OSError:
        pass


def identidad_escritor(*, ruta: Path | None = None) -> str:
    """Identidad estable por instalación, con override explícito para soporte."""
    override = os.environ.get("ATLAS_ESCRITOR_ID", "").strip()
    if override:
        return override
    ruta = ruta or ruta_identidad_escritor()
    try:
        existente = ruta.read_text(encoding="utf-8").strip()
        if existente:
            return existente
    except OSError:
        pass
    ruta.parent.mkdir(parents=True, exist_ok=True)
    nueva = f"pc-{uuid.uuid4()}"
    try:
        with ruta.open("x", encoding="utf-8") as archivo:
            archivo.write(nueva)
        return nueva
    except FileExistsError:
        return ruta.read_text(encoding="utf-8").strip()


class LeaseEscritorOperativo:
    """Lease global cooperativo; el contexto libera sólo al cerrar el PULL."""

    def __init__(
        self, *, base_url: str, token_motor: str, escritor_id: str | None = None,
        timeout: float = 30.0, heartbeat_segundos: float = LEASE_HEARTBEAT_SEGUNDOS,
        margen_relevo_segundos: float = MARGEN_RELEVO_SEGUNDOS,
        dormir: Callable[[float], None] | None = None,
        ruta_relevo: Path | None = None,
        custodia=None,
    ) -> None:
        self.base_url = base_url
        self.token_motor = token_motor
        self.escritor_id = escritor_id or identidad_escritor()
        self.timeout = timeout
        self.heartbeat_segundos = heartbeat_segundos
        self.margen_relevo_segundos = margen_relevo_segundos
        self._dormir = dormir or (lambda segundos: self._detener.wait(segundos))
        self.ruta_relevo = ruta_relevo or ruta_relevo_confirmado()
        self.lease_token = ""
        self.epoca = 0
        # True sólo si el último `adquirir` falló porque otro titular lo tiene.
        self.ocupado = False
        # Código del último `adquirir` fallido (PRIORIDAD_OTRO_EQUIPO, ...).
        self.motivo = ""
        # Protocolo 2: con custodia, el lease sólo queda vigente con la copia
        # local alineada a la marca Cloud (ver atlas_core.estado_confirmado).
        self.custodia = custodia
        self.marca: dict = {}
        self._detener = threading.Event()
        self._perdido = threading.Event()
        self._hilo: threading.Thread | None = None
        # Turno local (atlas_core.exclusion_local): exclusión física entre
        # procesos del Motor de este equipo durante TODO el turno, desde antes
        # de pedir el lease hasta después de liberarlo.
        self.turno = None
        self.turno_abandonado = False
        self._turno_exigido = False

    @property
    def vigente(self) -> bool:
        return (bool(self.lease_token) and not self._perdido.is_set()
                and self._turno_autoriza())

    def _turno_autoriza(self) -> bool:
        """Con raíz operacional, sólo un turno físico vigente autoriza. Sin
        raíz no hay turno que exigir (y la guardia sigue rechazando escribir
        en una raíz protegida); haber tomado uno ya obliga para siempre."""
        if self.turno is not None:
            return self.turno.vigente
        return not self._turno_exigido and self._raiz_turno() is None

    def _raiz_turno(self):
        if self.custodia is not None and getattr(self.custodia, "raiz", None) is not None:
            return self.custodia.raiz
        return os.environ.get("ATLAS_DATA_DIR", "").strip() or None

    def _tomar_turno(self) -> bool:
        from atlas_core.exclusion_local import CODIGO_OCUPADO, TurnoEscritura
        raiz = self._raiz_turno()
        if raiz is None:
            return True  # sin raíz no hay turno; la guardia rechaza escribir en una raíz protegida
        self._turno_exigido = True
        if self.turno is None or not self.turno.vigente:
            self.turno = TurnoEscritura(raiz)
            if not self.turno.adquirir():
                self.turno = None
                # Igual que un titular Cloud vigente: estado legítimo y breve,
                # el llamador puede reintentar (Desktop espera acotado).
                self.ocupado = True
                self.motivo = CODIGO_OCUPADO
                return False
            self.turno_abandonado = self.turno.abandonado
        return True

    def _soltar_turno(self) -> None:
        turno, self.turno = self.turno, None
        if turno is not None:
            turno.soltar()

    def consultar(self) -> dict:
        return _json(self.base_url, "/api/motor/escritor/estado", self.token_motor, timeout=self.timeout)

    def vincular_raiz(self, raiz) -> None:
        """Activa el protocolo 2 sobre la raíz operacional que se escribirá."""
        from atlas_core.estado_confirmado import ClienteEstado, CustodiaEstado
        self.custodia = CustodiaEstado(raiz, ClienteEstado(self.base_url, self.token_motor, self.timeout))

    def adquirir(self) -> bool:
        self.ocupado = False
        self.motivo = ""
        try:
            if not self._tomar_turno():
                return False
            adquirido = self._adquirir_cloud()
        except BaseException:
            if not self.lease_token:
                self._soltar_turno()
            raise
        if not adquirido and not self.lease_token:
            self._soltar_turno()
        return adquirido

    def _adquirir_cloud(self) -> bool:
        cuerpo = {"escritor_id": self.escritor_id}
        if self.custodia is not None:
            from atlas_core.estado_confirmado import PROTOCOLO
            cuerpo["protocolo"] = PROTOCOLO
        try:
            previo = self.consultar()
            respuesta = _json(
                self.base_url, "/api/motor/escritor/adquirir", self.token_motor,
                method="POST", body=cuerpo, timeout=self.timeout,
            )
        except EscritorOcupado as error:
            codigo = getattr(error, "codigo", "ESCRITOR_OCUPADO")
            # Sólo un titular vigente justifica esperar; la prioridad del otro
            # equipo dura minutos y el protocolo obsoleto no se resuelve solo.
            self.ocupado = codigo == "ESCRITOR_OCUPADO"
            self.motivo = {"ESCRITOR_PRIORIDAD": "PRIORIDAD_OTRO_EQUIPO"}.get(codigo, codigo)
            return False
        except ErrorEscritorOperativo:
            return False
        token = str(respuesta.get("lease_token") or "")
        if respuesta.get("estado") != "ADQUIRIDO" or not token:
            return False
        self.lease_token = token
        self.epoca = int(respuesta.get("epoca") or 0)
        self.marca = respuesta.get("marca") if isinstance(respuesta.get("marca"), dict) else {}
        if self.custodia is not None and not self.marca:
            # Worker sin protocolo 2: no hay marca que verificar, no se escribe.
            self.motivo = "CLOUD_SIN_ESTADO_CONFIRMADO"
            self.cerrar()
            return False
        self._iniciar_heartbeat()
        # epoca previa > 0 significa que ya hubo un titular. Cloud no distingue
        # vencimiento de liberación voluntaria, así que el margen se aplica
        # salvo evidencia local inequívoca: este mismo PC recibió LIBERADO de
        # la época inmediatamente anterior y nadie más la tuvo entre medio.
        epoca_previa = int(previo.get("epoca") or 0)
        if epoca_previa > 0 and self.margen_relevo_segundos > 0 and not self._relevo_confirmado(previo, epoca_previa):
            self._dormir(self.margen_relevo_segundos)
        if not self.vigente:
            self.cerrar()
            return False
        if self.custodia is not None:
            try:
                self.custodia.alinear(self)
            except Exception as error:  # noqa: BLE001 - cualquier duda: no escribir
                logging.getLogger(__name__).warning("Estado local no verificado; lease liberado sin escribir: %s", error)
                from atlas_core.estado_confirmado import MotorIncompatible
                self.motivo = "MOTOR_INCOMPATIBLE" if isinstance(error, MotorIncompatible) else "ESTADO_NO_VERIFICADO"
                self.cerrar()
                return False
            if not self.vigente:
                self.cerrar()
                return False
            self.custodia.iniciar(self)
        return True

    def _relevo_confirmado(self, previo: dict, epoca_previa: int) -> bool:
        relevo = leer_relevo_confirmado(self.ruta_relevo)
        return (
            previo.get("vigente") is False
            and relevo.get("escritor_id") == self.escritor_id
            and relevo.get("epoca") == epoca_previa
            and self.epoca == epoca_previa + 1
        )

    def renovar(self) -> bool:
        if not self.vigente:
            return False
        try:
            # Renovar es idempotente: un 503 aislado no da el lease por perdido.
            respuesta = reintentar(lambda: _json(
                self.base_url, "/api/motor/escritor/renovar", self.token_motor,
                method="POST", body={"lease_token": self.lease_token}, timeout=self.timeout,
            ), describir="renovar lease")
            if respuesta.get("estado") != "RENOVADO":
                raise ErrorEscritorOperativo("renovación global inválida")
            return True
        except ErrorEscritorOperativo:
            self._perdido.set()
            return False

    def _iniciar_heartbeat(self) -> None:
        if self.heartbeat_segundos <= 0:
            return

        def latir() -> None:
            while not self._detener.wait(self.heartbeat_segundos):
                if not self.renovar():
                    return

        self._hilo = threading.Thread(target=latir, name="atlas-escritor-operativo", daemon=True)
        self._hilo.start()

    def cerrar(self) -> None:
        # Cada paso corre aunque el anterior falle (try/finally anidados) y la
        # excepción se propaga encadenada, nunca se oculta. El turno local se
        # suelta SIEMPRE al final, después de detener el heartbeat e intentar
        # liberar el lease: ninguna excepción deja el turno tomado.
        try:
            try:
                self._cerrar_custodia()
            finally:
                try:
                    self._detener.set()
                    if self._hilo is not None:
                        self._hilo.join(timeout=self.timeout + 1)
                finally:
                    self._liberar_lease()
        finally:
            self.lease_token = ""
            self._soltar_turno()

    def _cerrar_custodia(self) -> None:
        custodia = self.custodia
        if custodia is not None and custodia in _custodias_activas():
            # Antes de detener el heartbeat: subir contenido puede tardar y la
            # confirmación exige el lease vigente. Si falla, el diario local
            # queda para el próximo turno de este equipo.
            try:
                if self.vigente:
                    custodia.confirmar(self)
            except Exception as error:  # noqa: BLE001
                logging.getLogger(__name__).warning("Estado no confirmado al cerrar; queda diario local: %s", error)
            finally:
                custodia.detener()

    def _liberar_lease(self) -> None:
        if self.lease_token:
            # Sólo un lease aún vigente, con el heartbeat detenido, deja
            # constancia de relevo; perdido o sin LIBERADO, el siguiente espera.
            confiable = not self._perdido.is_set() and (self._hilo is None or not self._hilo.is_alive())
            try:
                respuesta = _json(
                    self.base_url, "/api/motor/escritor/liberar", self.token_motor,
                    method="POST", body={"lease_token": self.lease_token}, timeout=self.timeout,
                )
                if confiable and respuesta.get("estado") == "LIBERADO" and self.epoca > 0:
                    registrar_relevo_confirmado(self.ruta_relevo, escritor_id=self.escritor_id, epoca=self.epoca)
            except ErrorEscritorOperativo:
                pass

    def __enter__(self) -> "LeaseEscritorOperativo":
        return self

    def __exit__(self, _tipo, _valor, _traza) -> None:
        self.cerrar()


def _custodias_activas():
    from atlas_core.estado_confirmado import _activas
    return _activas


def lease_desde_entorno(*, timeout: float = 30.0, raiz=None) -> LeaseEscritorOperativo | None:
    """Lease con la misma configuración que el PULL (ATLAS_CLOUD_MOTOR_TOKEN y
    ATLAS_CLOUD_MOBILE_URL). Sin token devuelve None: el llamador no escribe."""
    token = os.environ.get("ATLAS_CLOUD_MOTOR_TOKEN", "").strip()
    if not token:
        return None
    base_url = os.environ.get("ATLAS_CLOUD_MOBILE_URL", "").strip() or URL_CLOUD_POR_DEFECTO
    lease = LeaseEscritorOperativo(base_url=base_url, token_motor=token, timeout=timeout)
    if raiz is not None:
        lease.vincular_raiz(raiz)
    return lease
