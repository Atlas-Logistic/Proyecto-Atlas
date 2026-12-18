"""Ingreso Mobile durable, idempotente y conectado al pipeline real de Atlas."""

from __future__ import annotations

import base64
import copy
import csv
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sys
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Collection, Mapping, Sequence

from atlas_core.almacenamiento_portable import SesionOcupadaError, bloqueo_sesion, escribir_json_atomico
from atlas_core.decisiones_pendientes import (
    NOMBRE_LOCK_DECISIONES_PENDIENTES, _generar_artefacto_sin_lock, regenerar_decisiones_persistidas,
    reidentificar_documento,
)
from atlas_core.gestor_viajes import transporte_valido
from atlas_core.alcance_revalidacion import alcance_guias, guias_en_alcance
from atlas_core.procesamiento_masivo import (
    COLUMNAS, COLUMNAS_PRE_G1C, _directorio_trazas_ocr_para_salida, _escribir_filas, anotar_fecha_recepcion,
    escalar_resultado_ia_en_memoria, procesar_archivo,
)


def _argumentos_traza_ocr_mobile(dataset: Path | None, identificador: str) -> dict[str, object]:
    """Traza OCR de un envío Mobile con el mismo mecanismo que el lote de
    Desktop (`procesar_carpeta`): `operacion/trazas_ocr`, hermana del
    dataset, nombrada por el identificador lógico `mobile/<envio>/<foto>`
    (todas las fotos Mobile se llaman igual). La traza guarda sólo líneas y
    geometría OCR más esa referencia lógica: nunca copia la imagen ni una
    ruta local. Sin dataset no hay operación a la que asociarla."""
    if dataset is None:
        return {}
    return {
        "directorio_trazas_ocr": _directorio_trazas_ocr_para_salida(Path(dataset)),
        "referencia_imagen_traza": identificador,
    }


# El dataset operacional conserva evidencia JSON por fila. Algunas evidencias
# válidas superan el límite por defecto de ``csv`` (131072 caracteres); ese
# límite no es una regla documental ni una validación de Atlas. Se configura
# una sola vez para todas las lecturas del dataset hechas por este módulo.
def _configurar_limite_campo_csv_mobile() -> int:
    limite = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limite)
            return limite
        except OverflowError:
            limite //= 10


LIMITE_CAMPO_CSV_MOBILE = _configurar_limite_campo_csv_mobile()


def _lector_dataset_mobile(archivo) -> csv.DictReader:
    """Construye el lector único del CSV operacional para Mobile.

    No captura ``csv.Error``: un CSV realmente inválido debe conservar su
    error y seguir el manejo normal del flujo, sin confundirse con el antiguo
    límite accidental de tamaño de campo.
    """
    return csv.DictReader(archivo, delimiter=";")


# Bloque P2 SPAWN/IPC -- ver comentario equivalente en
# `procesamiento_masivo.py`: envoltorio con import diferido de
# `atlas_core.ocr_provider` (evita pagar ~4-6 s de `easyocr`/`torch` en
# CADA subproceso, incluidos los "sin OCR"), definido como nombre DE ESTE
# MÓDULO -- nunca un import local dentro de las funciones que lo usan --
# para seguir siendo patcheable por
# `monkeypatch.setattr(mobile, "crear_proveedor_ocr", ...)`, como ya hace
# la suite existente.
def crear_proveedor_ocr(*args, **kwargs):
    from atlas_core.ocr_provider import crear_proveedor_ocr as _f
    return _f(*args, **kwargs)

ESTADOS = (
    "RECIBIDO", "PROCESANDO", "ASOCIADO", "REQUIERE_REVISION", "ERROR",
    # Bloque REPROCESO PERSISTIDO IDEMPOTENTE -- ver
    # `ESTADO_DERIVADOS_PENDIENTES` más abajo: el dataset ya quedó con
    # los datos nuevos de un reproceso, pero decisiones/bandeja todavía
    # no -- nunca "ERROR" (el documento en sí está bien).
    "DATOS_REPROCESADOS_DERIVADOS_PENDIENTES",
    # Bloque MOBILE CONTRATO V2 -- sólo envíos con rol EVIDENCIA_FIRMADA
    # (nunca pasan por OCR): esperando documento inequívoco / asociada.
    "PENDIENTE_ASOCIACION", "EVIDENCIA_ASOCIADA",
)
TIPOS_NOVEDAD = (
    "", "ESPERA_AUTORIZACION_ESTADIA", "TIENE_ESTADIA", "DEVOLUCION_TOTAL",
    "DEVOLUCION_PARCIAL", "DOBLE_VUELTA",
)
# Bloque MOBILE CONTRATO V2 --
# - `tipos_novedad`: lista de los MISMOS códigos de `TIPOS_NOVEDAD` (nunca
#   códigos nuevos); `tipo_novedad` sigue existiendo (compatibilidad v1) y
#   vale el primero de la lista.
# - `rol_documento`: GUIA (por defecto, igual que v1) o EVIDENCIA_FIRMADA
#   (foto de la guía firmada: evidencia adicional, nunca OCR/dataset).
# - `evidencia_de_envio_id`: en una EVIDENCIA_FIRMADA, el `envio_id` de la
#   guía de ESE mismo flujo a la que corresponde (relación explícita).
ROL_GUIA = "GUIA"
ROL_EVIDENCIA_FIRMADA = "EVIDENCIA_FIRMADA"
ROLES_DOCUMENTO = (ROL_GUIA, ROL_EVIDENCIA_FIRMADA)
TIPO_DOCUMENTAL_COMPROBANTE_PESAJE = "COMPROBANTE_PESAJE"
ESTADO_PENDIENTE_ASOCIACION = "PENDIENTE_ASOCIACION"
ESTADO_EVIDENCIA_ASOCIADA = "EVIDENCIA_ASOCIADA"
# Incompatibilidad operacional REAL ya definida en Atlas (no preferencia de
# UI): el registro canónico tiene UN solo hecho TIENE_ESTADIA por viaje con
# UN estado vigente -- "espera autorización" y "tiene estadía" son dos
# estados del mismo hecho, nunca dos incidencias simultáneas.
_TIPOS_NOVEDAD_EXCLUYENTES = (frozenset({"ESPERA_AUTORIZACION_ESTADIA", "TIENE_ESTADIA"}),)
# Bloque MOBILE V1 -- selector de planta de origen (COLINA/RENCA) en la
# app del chofer (ver Atlas-Conductores-Mobile/src/sync-core.js,
# PLANTAS_ORIGEN_VALIDAS -- mismos dos códigos, nunca texto libre).
# Igual que `TIPOS_NOVEDAD`, esto es la validación de CONTRATO
# (¿el dato que llegó es uno de los válidos?) -- nunca decide identidad
# operacional por sí sola. La planta que el chofer informa es evidencia
# operacional, NO verdad absoluta (Sección 6 del bloque): se persiste
# en el envío tal cual, nunca sobrescribe `planta_origen_id`/
# `planta_origen_nombre` del dataset (esos siguen viniendo del
# pipeline determinista ya existente -- GPS/documento, ver
# `atlas_core.procesamiento_masivo`/`rutas.origen_documental`). Cruzar
# ambas fuentes y resolver contradicciones queda para un bloque
# posterior, no para este.
PLANTAS_ORIGEN_MOBILE = ("AZA_COLINA", "AZA_RENCA")
MIME_PERMITIDOS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
# Bloque MOBILE ENVÍO REAL (fix puntual, 2do round): evidencia real (log
# de diagnóstico) confirmó que el 400 real del iPhone era por tamaño, no
# por MIME -- una foto HEIC de alta resolución (iPhone moderno) supera
# fácilmente los 15 MiB que tenía este límite. Sube a 28 MiB (mismo
# espíritu que servidor_mobile.MAX_PAYLOAD_BYTES=30 MiB, con margen para
# el resto del multipart). El celular además ahora recomprime/
# redimensiona antes de subir (ver Atlas-Conductores-Mobile/src/camera.js).
MAX_IMAGEN_BYTES = 28 * 1024 * 1024
_ID_SEGURO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{7,127}$")
# Bloque MOBILE OBSERVACIÓN DEL CHOFER V1 -- texto libre OPCIONAL que el
# chofer escribe para el ENVÍO completo (la tanda "Enviar N guías"; cada
# documento de la tanda lleva la MISMA observación junto a su `lote_id`).
# Se conserva tal cual lo escribió -- nunca se interpreta ni se convierte
# en una decisión operacional aquí. Mismo límite que
# Atlas-Conductores-Mobile/src/sync-core.js (MAX_OBSERVACION_CARACTERES),
# contado en caracteres Unicode (code points) tras normalizar.
MAX_OBSERVACION_CARACTERES = 500
# Caracteres de control prohibidos: todo C0 salvo tabulación y salto de
# línea (el textarea puede traer "\n"; "\r" se normaliza antes), más DEL.
_CONTROL_OBSERVACION = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


class ErrorEnvioMobile(ValueError):
    pass


def normalizar_observacion_mobile(valor: object) -> str:
    """Normaliza y valida la observación del chofer. `None`/ausente -> "".

    Sólo transformaciones que no cambian lo escrito: NFC (tildes/ñ
    compuestas o descompuestas cuentan igual), CRLF/CR -> LF (multipart
    serializa los saltos de un textarea como CRLF) y recorte de espacios
    en los extremos. Nunca recorta silenciosamente sobre el límite: lo
    rechaza, para que el chofer no pierda texto sin saberlo."""
    if valor is None:
        return ""
    if not isinstance(valor, str):
        raise ErrorEnvioMobile("observacion inválida")
    texto = unicodedata.normalize("NFC", valor).replace("\r\n", "\n").replace("\r", "\n").strip()
    if _CONTROL_OBSERVACION.search(texto):
        raise ErrorEnvioMobile("observacion contiene caracteres no permitidos")
    if len(texto) > MAX_OBSERVACION_CARACTERES:
        raise ErrorEnvioMobile(f"observacion supera {MAX_OBSERVACION_CARACTERES} caracteres")
    return texto


def normalizar_tipos_novedad(tipos: object, tipo_legado: object) -> tuple[list[str], str]:
    """Bloque MOBILE CONTRATO V2 -- (`tipos_novedad`, `tipo_novedad`)
    normalizados. Acepta la lista v2 (lista o JSON) y/o el campo v1:
    - sólo v1 -> `[tipo_novedad]` (o `[]` si vacío);
    - v2 -> cada código debe existir en `TIPOS_NOVEDAD`, sin repetidos, y
      `tipo_novedad` (si viene) debe estar en la lista;
    - "espera autorización" + "tiene estadía" juntos se rechazan."""
    legado = str(tipo_legado or "").strip()
    if legado not in TIPOS_NOVEDAD:
        raise ErrorEnvioMobile("tipo_novedad inválido")
    if tipos is None or (isinstance(tipos, str) and not tipos.strip()):
        lista: object = []
    elif isinstance(tipos, str):
        try:
            lista = json.loads(tipos)
        except ValueError as error:
            raise ErrorEnvioMobile("tipos_novedad inválido") from error
    else:
        lista = tipos
    if not isinstance(lista, (list, tuple)) or len(lista) > len(TIPOS_NOVEDAD):
        raise ErrorEnvioMobile("tipos_novedad inválido")
    salida: list[str] = []
    for tipo in lista:
        codigo = tipo.strip() if isinstance(tipo, str) else ""
        if not codigo or codigo not in TIPOS_NOVEDAD:
            raise ErrorEnvioMobile("tipos_novedad inválido")
        if codigo not in salida:
            salida.append(codigo)
    if not salida and legado:
        salida = [legado]
    if legado and legado not in salida:
        raise ErrorEnvioMobile("tipo_novedad no coincide con tipos_novedad")
    for grupo in _TIPOS_NOVEDAD_EXCLUYENTES:
        if len(grupo & set(salida)) > 1:
            raise ErrorEnvioMobile("tipos_novedad incompatibles: " + " y ".join(sorted(grupo)))
    return salida, (legado or (salida[0] if salida else ""))


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return f"pbkdf2_sha256$200000${base64.urlsafe_b64encode(salt).decode()}${base64.urlsafe_b64encode(digest).decode()}"


def verificar_password(password: str, codificado: str) -> bool:
    try:
        algoritmo, iteraciones, salt_b64, digest_b64 = codificado.split("$", 3)
        if algoritmo != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_b64)
        esperado = base64.urlsafe_b64decode(digest_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, int(iteraciones))
        return hmac.compare_digest(actual, esperado)
    except (ValueError, TypeError):
        return False


class AutenticadorMobile:
    def __init__(self, usuarios: Mapping[str, Mapping[str, str]], secreto: str, *, ttl: int = 86400) -> None:
        if len(secreto) < 24:
            raise ValueError("El secreto Mobile debe tener al menos 24 caracteres.")
        self.usuarios = {str(k): dict(v) for k, v in usuarios.items()}
        self.secreto = secreto.encode()
        self.ttl = ttl

    def login(self, usuario: str, password: str) -> dict[str, str] | None:
        cuenta = self.usuarios.get(usuario)
        if not cuenta or not verificar_password(password, cuenta.get("password_hash", "")):
            return None
        ahora = int(datetime.now(timezone.utc).timestamp())
        payload = {"sub": cuenta["chofer_id"], "usuario": usuario, "exp": ahora + self.ttl}
        cuerpo = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
        firma = base64.urlsafe_b64encode(hmac.new(self.secreto, cuerpo.encode(), hashlib.sha256).digest()).decode().rstrip("=")
        return {"token": f"{cuerpo}.{firma}", "chofer_id": cuenta["chofer_id"]}

    def autenticar(self, token: str) -> dict[str, str] | None:
        try:
            cuerpo, firma = token.split(".", 1)
            esperada = base64.urlsafe_b64encode(hmac.new(self.secreto, cuerpo.encode(), hashlib.sha256).digest()).decode().rstrip("=")
            if not hmac.compare_digest(firma, esperada):
                return None
            payload = json.loads(base64.urlsafe_b64decode(cuerpo + "=" * (-len(cuerpo) % 4)))
            if int(payload["exp"]) < int(datetime.now(timezone.utc).timestamp()):
                return None
            return {"chofer_id": str(payload["sub"]), "usuario": str(payload["usuario"])}
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return None


# Bloque MOBILE SINCRONIZACIÓN PULL V1 -- credencial DISTINTA de la del
# chofer (`AutenticadorMobile`): quien llama a `/api/mobile/sync/*` es el
# propio Atlas local (PC de Javier) tirando de la recepción central, nunca
# un celular -- separar el secreto es mínimo privilegio real (un token de
# chofer filtrado nunca debe poder listar/descargar TODOS los envíos de
# TODOS los choferes; un token de sincronización filtrado nunca debe poder
# hacerse pasar por un chofer para subir envíos falsos). A diferencia de
# `AutenticadorMobile.login` (sesión de un humano, con expiración corta),
# este es un secreto compartido de máquina a máquina configurado una vez
# por Javier en ambos lados (`ATLAS_MOBILE_SYNC_TOKEN`) -- sin estado, sin
# expiración, comparado con `hmac.compare_digest` (tiempo constante, nunca
# `==`) para no filtrar el secreto por temporización.
class AutenticadorSincronizacionMobile:
    def __init__(self, secreto: str) -> None:
        if len(secreto) < 24:
            raise ValueError("El secreto de sincronización Mobile debe tener al menos 24 caracteres.")
        self.secreto = secreto

    def autenticar(self, token: str) -> bool:
        if not token:
            return False
        return hmac.compare_digest(token.encode(), self.secreto.encode())


@dataclass
class RepositorioEnviosMobile:
    raiz_atlas: Path

    @property
    def raiz(self) -> Path:
        return self.raiz_atlas / "operacion" / "mobile" / "envios"

    def foto_integra(self, envio_id: str, registro: Mapping[str, object]) -> bool:
        """Comprueba el original contra la identidad durable del envio."""
        extension = MIME_PERMITIDOS.get(registro.get("imagen_mime"))
        if (not _ID_SEGURO.fullmatch(envio_id) or registro.get("envio_id") != envio_id
                or not extension or registro.get("foto_original") != "original" + extension):
            return False
        esperado = str(registro.get("imagen_sha256") or "")
        if not re.fullmatch(r"[0-9a-f]{64}", esperado):
            return False
        ruta = self.raiz / envio_id / ("original" + extension)
        try:
            if not ruta.is_file() or ruta.is_symlink() or not 0 < ruta.stat().st_size <= MAX_IMAGEN_BYTES:
                return False
            with ruta.open("rb") as archivo:
                actual = hashlib.file_digest(archivo, "sha256").hexdigest()
            return hmac.compare_digest(actual, esperado)
        except OSError:
            return False

    def _restaurar_foto(self, envio_id: str, registro: Mapping[str, object], imagen: bytes, mime: str) -> None:
        esperado = str(registro.get("imagen_sha256") or "")
        extension = MIME_PERMITIDOS.get(mime)
        if (registro.get("envio_id") != envio_id or not extension
                or registro.get("foto_original") != "original" + extension
                or registro.get("imagen_mime") != mime
                or not re.fullmatch(r"[0-9a-f]{64}", esperado)
                or not hmac.compare_digest(hashlib.sha256(imagen).hexdigest(), esperado)):
            raise ErrorEnvioMobile("La imagen recibida no coincide con la identidad original del envio")
        directorio = self.raiz / envio_id
        original = directorio / ("original" + extension)
        if original.is_symlink():
            raise ErrorEnvioMobile("La foto original no puede ser un enlace")
        temporal = directorio / f".original.{secrets.token_hex(16)}.tmp"
        try:
            with temporal.open("xb") as archivo:
                archivo.write(imagen)
                archivo.flush()
                os.fsync(archivo.fileno())
            if temporal.stat().st_size != len(imagen):
                raise ErrorEnvioMobile("Tamano de la foto restaurada no coincide")
            with temporal.open("rb") as archivo:
                if not hmac.compare_digest(hashlib.file_digest(archivo, "sha256").hexdigest(), esperado):
                    raise ErrorEnvioMobile("SHA-256 de la foto restaurada no coincide")
            os.replace(temporal, original)
        finally:
            temporal.unlink(missing_ok=True)

    def recibir(self, *, envio_id: str, imagen: bytes, mime: str, metadata: Mapping[str, object]) -> tuple[dict, bool]:
        if not _ID_SEGURO.fullmatch(envio_id):
            raise ErrorEnvioMobile("envio_id inválido")
        if mime not in MIME_PERMITIDOS:
            raise ErrorEnvioMobile("tipo de imagen no permitido")
        if not imagen or len(imagen) > MAX_IMAGEN_BYTES:
            raise ErrorEnvioMobile("imagen vacía o demasiado grande")
        # Bloque MOBILE CONTRATO V2 (compatible con v1: sin los campos
        # nuevos, `tipos_novedad = [tipo_novedad]` y `rol_documento = GUIA`).
        tipos, tipo = normalizar_tipos_novedad(metadata.get("tipos_novedad"), metadata.get("tipo_novedad", ""))
        rol = str(metadata.get("rol_documento") or ROL_GUIA).strip()
        if rol not in ROLES_DOCUMENTO:
            raise ErrorEnvioMobile("rol_documento inválido")
        evidencia_de = str(metadata.get("evidencia_de_envio_id") or "").strip()
        if evidencia_de and (rol != ROL_EVIDENCIA_FIRMADA or not _ID_SEGURO.fullmatch(evidencia_de) or evidencia_de == envio_id):
            raise ErrorEnvioMobile("evidencia_de_envio_id inválido")
        metadata = {
            **dict(metadata), "tipo_novedad": tipo, "tipos_novedad": tipos,
            "rol_documento": rol, "evidencia_de_envio_id": evidencia_de,
        }
        # Bloque MOBILE V1 -- a diferencia de tipo_novedad (donde "" es
        # una respuesta válida, "ninguna aplica"), la planta de origen es
        # obligatoria: la propia app ya bloquea el envío sin ella (ver
        # Sección 9 del bloque), y Core nunca confía sólo en esa
        # validación del cliente.
        planta = str(metadata.get("planta_origen_informada", ""))
        if planta not in PLANTAS_ORIGEN_MOBILE:
            raise ErrorEnvioMobile("planta_origen_informada inválida")
        # Bloque MOBILE OBSERVACIÓN DEL CHOFER V1 -- opcional; un cliente
        # anterior que no manda el campo queda con "" (igual que `lote_id`).
        metadata = {**dict(metadata), "observacion": normalizar_observacion_mobile(metadata.get("observacion"))}
        directorio = self.raiz / envio_id
        registro_path = directorio / "envio.json"
        # Bloque CONSISTENCIA OPERACIONAL -- fast path SIN lock: un
        # reintento de red (mismo `envio_id`, ya aceptado -- exactamente
        # lo que hace `sync-core.js` ante un timeout) es el caso COMÚN, y
        # nunca debe contender por `mobile_<envio_id>` con
        # `procesar_envio_mobile`/`reprocesar_envio_mobile_persistido`
        # (que sostienen ese mismo lock toda su duración) ni con las
        # escrituras diagnósticas breves de `servidor_mobile.py` -- antes
        # de este fix, un reintento que llegaba mientras cualquiera de
        # esos tenía el lock tomado recibía `SesionOcupadaError` sin
        # capturar, cortando la conexión HTTP del cliente (caso real:
        # E2E con Mobile real). Sólo la creación de un envío
        # VERDADERAMENTE nuevo necesita el lock -- para excluir dos
        # primeras subidas simultáneas del mismo `envio_id` entre sí.
        if registro_path.is_file():
            registro = json.loads(registro_path.read_text(encoding="utf-8"))
            if self.foto_integra(envio_id, registro):
                return registro, False
        with bloqueo_sesion(self.raiz, f"mobile_{envio_id}", tiempo_expiracion_segundos=300):
            # Revalida DENTRO del lock -- la única carrera real que esto
            # protege es dos creaciones simultáneas del mismo envío.
            if registro_path.is_file():
                registro = json.loads(registro_path.read_text(encoding="utf-8"))
                if not self.foto_integra(envio_id, registro):
                    self._restaurar_foto(envio_id, registro, imagen, mime)
                return registro, False
            directorio.mkdir(parents=True, exist_ok=True)
            extension = MIME_PERMITIDOS[mime]
            original = directorio / f"original{extension}"
            esperado = hashlib.sha256(imagen).hexdigest()
            for otra_extension in set(MIME_PERMITIDOS.values()) - {extension}:
                otra = directorio / f"original{otra_extension}"
                if otra.exists() or otra.is_symlink():
                    raise ErrorEnvioMobile("Existe un original previo con otro formato")
            # Un corte puede dejar tanto el temporal como el original, antes
            # de escribir envio.json. Nunca borrar temporales de otro proceso.
            if original.exists() or original.is_symlink():
                if original.is_symlink() or not original.is_file():
                    raise ErrorEnvioMobile("Original previo no es un archivo seguro")
                with original.open("rb") as archivo:
                    previo = hashlib.file_digest(archivo, "sha256").hexdigest()
                if not hmac.compare_digest(previo, esperado):
                    raise ErrorEnvioMobile("Original previo no coincide con la imagen del envio")
            else:
                temporal = directorio / f".original.{secrets.token_hex(16)}.tmp"
                creado = False
                try:
                    with temporal.open("xb") as archivo:
                        creado = True
                        archivo.write(imagen)
                        archivo.flush()
                        os.fsync(archivo.fileno())
                    with temporal.open("rb") as archivo:
                        if not hmac.compare_digest(hashlib.file_digest(archivo, "sha256").hexdigest(), esperado):
                            raise ErrorEnvioMobile("SHA-256 de la foto recibida no coincide")
                    os.replace(temporal, original)
                finally:
                    if creado:
                        temporal.unlink(missing_ok=True)
            registro = {
                "schema_version": 1, "envio_id": envio_id, "estado": "RECIBIDO",
                "foto_original": original.name, "imagen_mime": mime,
                "imagen_sha256": esperado,
                "recibido_en": datetime.now(timezone.utc).isoformat(),
                **dict(metadata), "resultado_asociacion": None, "error": "",
            }
            escribir_json_atomico(registro_path, registro)
            return registro, True

    def cargar(self, envio_id: str) -> dict:
        return json.loads((self.raiz / envio_id / "envio.json").read_text(encoding="utf-8"))

    def guardar(self, envio_id: str, registro: Mapping[str, object]) -> None:
        escribir_json_atomico(self.raiz / envio_id / "envio.json", dict(registro))

    def pendientes(self) -> list[dict]:
        salida = []
        if not self.raiz.is_dir():
            return salida
        for ruta in self.raiz.glob("*/envio.json"):
            try:
                registro = json.loads(ruta.read_text(encoding="utf-8"))
                if registro.get("estado") == "REQUIERE_REVISION":
                    salida.append(registro)
            except (OSError, json.JSONDecodeError):
                continue
        return sorted(salida, key=lambda r: r.get("recibido_en", ""))

    def historial(self) -> list[dict]:
        """Bloque UNIVERSAL V1 -- TODOS los envíos, cualquier estado
        (mismo criterio de lectura que ya usa `main.js`,
        `atlas:cargar-envios-mobile-historial` -- registro tal cual,
        sin decodificar la foto, que Motor nunca necesita). Read-only,
        base para el dominio EVENTOS (`eventos_operacionales.py`): un
        envío inválido/corrupto se omite, nunca rompe la consulta."""
        salida = []
        if not self.raiz.is_dir():
            return salida
        for ruta in self.raiz.glob("*/envio.json"):
            try:
                salida.append(json.loads(ruta.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError):
                continue
        return sorted(salida, key=lambda r: r.get("recibido_en", ""))

    # Bloque MOBILE SINCRONIZACIÓN PULL V1 -- lado RECEPTOR CENTRAL: qué
    # envíos todavía no confirmó ningún consumidor (Sección "IDEMPOTENCIA"
    # del bloque: la marca vive en un campo APARTE, `sincronizacion`,
    # nunca en `estado` -- `estado` sigue describiendo únicamente el
    # resultado de PROCESAR el documento -- RECIBIDO/PROCESANDO/ASOCIADO/
    # REQUIERE_REVISION/ERROR -- nunca si ya viajó a un PC local. "Recibido
    # por Atlas" para el chofer (el 202 de `POST /envios`) ya significa
    # "el receptor lo guardó bien"; esto es una dimensión ortogonal y
    # posterior, invisible para el chofer).
    def listar_pendientes_sincronizacion(self) -> list[dict]:
        salida = []
        if not self.raiz.is_dir():
            return salida
        for ruta in self.raiz.glob("*/envio.json"):
            try:
                registro = json.loads(ruta.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if registro.get("sincronizacion", {}).get("estado") == "SINCRONIZADO_LOCAL":
                continue
            salida.append(registro)
        return sorted(salida, key=lambda r: r.get("recibido_en", ""))

    def ruta_imagen(self, envio_id: str) -> Path:
        """Resuelve la ruta de la foto original de un envío para servirla
        por `/api/mobile/sync/envios/<id>/imagen`. Revalida `envio_id` con
        el mismo patrón que `recibir()` -- nunca confía en que el llamador
        (el propio servidor HTTP) ya lo haya hecho, misma defensa en
        profundidad contra path traversal que el resto del módulo."""
        if not _ID_SEGURO.fullmatch(envio_id):
            raise ErrorEnvioMobile("envio_id inválido")
        registro = self.cargar(envio_id)
        return self.raiz / envio_id / str(registro["foto_original"])

    def marcar_sincronizado(self, envio_id: str, *, consumidor: str) -> dict:
        """Bloque MOBILE SINCRONIZACIÓN PULL V1 -- idempotente a propósito:
        confirmar un envío ya confirmado sólo actualiza el timestamp, nunca
        falla ni duplica nada -- un consumidor que reintenta la
        confirmación (timeout de red, reinicio a mitad) siempre puede
        volver a llamar esto sin efecto secundario distinto. Bajo el MISMO
        lock por envío (`mobile_<id>`) que ya usan `procesar_envio_mobile`/
        las escrituras diagnósticas de `servidor_mobile.py` -- nunca una
        exclusión paralela distinta para este campo."""
        with bloqueo_sesion(
            self.raiz, f"mobile_{envio_id}",
            tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
        ):
            registro = self.cargar(envio_id)
            registro["sincronizacion"] = {
                "estado": "SINCRONIZADO_LOCAL",
                "sincronizado_en": datetime.now(timezone.utc).isoformat(),
                "consumidor": consumidor,
            }
            self.guardar(envio_id, registro)
            return registro


def asociar_documento(
    datos: Mapping[str, object], filas: list[dict[str, str]],
    *, candidatos_lote: Sequence[str] = (), fila_documento: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Distingue tres conceptos que ANTES de Asociación Mobile V2 se
    confundían bajo un solo resultado/etiqueta (caso real 472593, guía y
    transporte OCR limpios que terminaban en SIN_ASOCIACION):

    1. Transporte LEÍDO por OCR (`datos.get("numero_transporte")`, dato
       crudo -- puede no existir/ser dudoso).
    2. Transporte que EXISTE en la operación vigente (hay OTRA fila en
       `filas` -- otro documento, de este mismo envío o de cualquier
       otro -- con el mismo transporte o la misma guía).
    3. Documento ASOCIADO inequívocamente (`ASOCIADO_AUTOMATICAMENTE`,
       lo único que Desktop debe rotular "Transporte asociado").

    Sección 13.2 del bloque, explícita: transporte leído + NINGUNA
    coincidencia todavía en la operación vigente → nunca inventar una
    asociación sólo porque el texto se lea limpio (eso sería "mismo
    texto → asociación ciega", prohibido en Sección 3). Ser el PRIMER
    documento conocido de un transporte es un estado legítimo, no un
    error -- se resuelve solo, sin intervención humana, en cuanto
    aparece un segundo documento con el mismo transporte (Multiguía,
    Sección 4) vía `revalidar_asociacion_mobile_sin_ocr` (Sección 7),
    nunca reescribiendo esta función para adivinar antes de tiempo.

    `candidatos_lote` (Bloque RESPALDO POR LOTE, prueba real "5 guías / 2
    viajes"): transportes YA resueltos (`ASOCIADO_AUTOMATICAMENTE`) de
    OTROS documentos de la MISMA tanda Mobile (`lote_id`) -- calculados
    por el llamador (`_procesar_envio_mobile_impl`/`revalidar_asociacion_
    mobile_sin_ocr`), nunca por esta función (que sigue sin tocar disco).
    `numero_transporte` sigue siendo la única identidad canónica del
    viaje -- `lote_id` NUNCA la reemplaza, sólo aporta un respaldo
    determinista para el caso en que ESTE documento no tenga ninguna
    evidencia propia utilizable (ver más abajo). Ausente/vacío ->
    comportamiento histórico intacto, idéntico a antes de este bloque.
    """
    guia = str(datos.get("numero_guia", "")).strip()
    transporte = str(datos.get("numero_transporte", "")).strip()
    # Bloque GUÍAS MÓVILES V1 (Sección 9): si ya existe una fila con el
    # MISMO número de guía en el dataset, este documento ya está
    # representado -- nunca se le agrega una fila nueva (evita duplicar el
    # viaje si la misma foto llega por Mobile y luego se carga a mano en
    # Desktop). Reutiliza el mismo mecanismo de coincidencia por número de
    # guía que ya usa esta función, no una estrategia paralela.
    candidatas_por_guia = [f for f in filas if guia not in ("", "No encontrado") and f.get("numero_guia") == guia]
    # Caso real 475498 (envío e79c617e): la fila ya existente de la guía
    # tenía transporte "No encontrado" -- un marcador, nunca un transporte.
    # Sólo cuentan transportes válidos; si la fila de la guía no aporta
    # ninguno, decide el transporte válido que leyó ESTE envío.
    candidatas = [f for f in candidatas_por_guia if transporte_valido(f.get("numero_transporte", ""))]
    # Una guía histórica con el mismo folio no puede sustituir el transporte
    # documental actual. Si ambos son válidos y difieren, hay contradicción
    # real: se expone para revisión y nunca se asocia al transporte previo.
    transportes_de_guia = sorted({str(f.get("numero_transporte", "")).strip() for f in candidatas})
    if transporte_valido(transporte) and transportes_de_guia and transporte not in transportes_de_guia:
        return {
            "estado": "PROPUESTA_REQUIERE_REVISION", "numero_transporte": "", "numero_guia": guia,
            "candidatos": transportes_de_guia,
            "motivo": "La guía ya existe con un transporte distinto al leído en este documento; no se asocia sin corroboración.",
            "documento_ya_existe": True,
        }
    via_transporte = False
    if not candidatas and transporte_valido(transporte):
        candidatas = [f for f in filas if f.get("numero_transporte") == transporte]
        via_transporte = bool(candidatas)
    transportes = sorted({f.get("numero_transporte", "") for f in candidatas if f.get("numero_transporte")})
    documento_ya_existe = bool(candidatas_por_guia)

    if len(transportes) == 1:
        # P-028: la guía se uniría sola a un viaje existente (por el transporte
        # leído o por su folio ya registrado). Misma regla de integridad que
        # los caminos manuales, en su forma automática: sin chofer Y fecha
        # comprobados no se asocia. Por folio se compara también con la fila
        # de ese folio: un folio repetido de otro chofer o de otra fecha no es
        # este documento.
        bloqueo = _bloqueo_integridad(_datos_para_integridad(datos, fila_documento), filas, transportes[0],
                                      guia, documento_ya_existe, excluir_guia=via_transporte)
        if bloqueo:
            return bloqueo
    if len(transportes) == 1:
        return {"estado": "ASOCIADO_AUTOMATICAMENTE", "numero_transporte": transportes[0], "numero_guia": guia, "candidatos": transportes, "motivo": "Coincidencia exacta determinista de guía/transporte.", "documento_ya_existe": documento_ya_existe}
    if len(transportes) > 1:
        return {
            "estado": "PROPUESTA_REQUIERE_REVISION", "numero_transporte": "", "numero_guia": guia,
            "candidatos": transportes, "motivo": "Múltiples transportes compatibles.",
            "documento_ya_existe": documento_ya_existe,
        }

    # Bloque ASOCIACIÓN MOBILE V2 -- el motivo anterior ("Sin coincidencia
    # INEQUÍVOCA en la operación vigente") mezclaba dos situaciones muy
    # distintas bajo el mismo texto: cero coincidencias (este bloque) y
    # varias coincidencias contradictorias (el `if len(transportes) > 1`
    # de arriba) -- literalmente decía lo contrario de lo que pasaba (no
    # hubo NINGUNA coincidencia, ni ambigua ni clara). `transporte_valido`
    # es el MISMO criterio (sólo dígitos, presente) que ya usa
    # `gestor_viajes.agrupar_viajes` para decidir si un transporte es
    # agrupable -- se reutiliza para distinguir, dentro de SIN_ASOCIACION,
    # bucket A (TRANSPORTE_NO_LEIDO) de bucket B (TRANSPORTE_LEIDO_SIN_
    # COINCIDENCIA, Sección 2) -- nunca se inventa un estado nuevo
    # (Sección 2: "no crear estados nuevos si los actuales ya
    # representan correctamente estas situaciones").
    # Bloque RESPALDO POR LOTE -- sólo entra aquí un documento SIN
    # evidencia propia utilizable (transporte vacío/"No encontrado"/
    # formato inválido, `not transporte_valido(transporte)`). Uno con
    # transporte válido, aunque no matchee todavía (bucket "primer
    # documento de un transporte nuevo", legítimo por Sección 13.2),
    # NUNCA llega a este bloque -- evidencia documental propia, aunque
    # sea sólo suya, siempre pesa más que una inferencia de lote y jamás
    # se pisa silenciosamente (ticket "no sobrescribir evidencia fuerte
    # contradictoria"). `candidatos_lote` ya viene filtrado por el
    # llamador a sólo transportes de OTROS documentos de la MISMA tanda
    # (`lote_id`) que ya resolvieron `ASOCIADO_AUTOMATICAMENTE` -- mismo
    # criterio "coincidencia exacta determinista" que el resto de esta
    # función, nunca una heurística nueva ni un `numero_transporte`
    # inventado.
    if not transporte_valido(transporte) and candidatos_lote:
        candidatos_lote_unicos = sorted(set(candidatos_lote))
        if len(candidatos_lote_unicos) == 1:
            bloqueo = _bloqueo_integridad(_datos_para_integridad(datos, fila_documento), filas,
                                          candidatos_lote_unicos[0], guia, documento_ya_existe)
            if bloqueo:
                return bloqueo
            return {
                "estado": "ASOCIADO_AUTOMATICAMENTE", "numero_transporte": candidatos_lote_unicos[0],
                "numero_guia": guia, "candidatos": candidatos_lote_unicos,
                "motivo": "Respaldo por lote Mobile: otro documento de la misma tanda ya resolvió este transporte.",
                "documento_ya_existe": documento_ya_existe,
            }
        if len(candidatos_lote_unicos) > 1:
            # Más de un transporte resuelto dentro de la misma tanda:
            # inconsistencia real (p. ej. dos viajes distintos mezclados
            # en una tanda por error humano) -- nunca se elige uno al
            # azar, mismo criterio que el `len(transportes) > 1` de
            # arriba (reutiliza el mismo estado, Sección 2: "no crear
            # estados nuevos si los actuales ya representan
            # correctamente estas situaciones").
            return {
                "estado": "PROPUESTA_REQUIERE_REVISION", "numero_transporte": "", "numero_guia": guia,
                "candidatos": candidatos_lote_unicos,
                "motivo": "La misma tanda Mobile ya resolvió más de un transporte distinto -- ambigüedad real, no se elige ninguno.",
                "documento_ya_existe": documento_ya_existe,
            }
        # 0 candidatos resueltos todavía en la tanda: sigue sin evidencia
        # -- cae al SIN_ASOCIACION de siempre, se reintentará solo cuando
        # algún documento hermano resuelva (revalidar_asociacion_mobile_
        # sin_ocr, disparada automáticamente tras cada envío nuevo).

    if transporte_valido(transporte):
        motivo = "Transporte leído, pero todavía sin ninguna otra coincidencia en la operación vigente."
    elif transporte:
        motivo = "El número de transporte leído no tiene un formato confiable para asociar."
    else:
        motivo = "El documento no informa número de transporte."
    return {
        "estado": "SIN_ASOCIACION", "numero_transporte": "", "numero_guia": guia, "candidatos": [],
        "motivo": motivo, "documento_ya_existe": documento_ya_existe,
    }


def _datos_para_integridad(datos: Mapping[str, object],
                           fila_documento: Mapping[str, str] | None) -> Mapping[str, object]:
    """Caso real 493928 (18/12): al recalcular un envío ya procesado, su
    `datos_ocr` es la lectura ORIGINAL (fecha 17-11-2024, sin chofer) y su
    fila vigente del dataset ya tiene lo que corrigió una persona (17-12-2026,
    ANDRES TORRES). El chofer y la fecha de ESTE documento se comprueban con
    su fila vigente; la lectura OCR sólo cuenta si la fila no trae el dato."""
    if not fila_documento:
        return datos
    from atlas_core.integridad_viaje import fecha_valida, rut_valido  # noqa: PLC0415
    vigentes: dict[str, object] = {}
    if rut_valido(fila_documento.get("rut_chofer")):
        vigentes["rut_chofer"] = fila_documento.get("rut_chofer")
        if str(fila_documento.get("chofer") or "").strip() not in ("", "No encontrado"):
            vigentes["chofer"] = fila_documento.get("chofer")
    if fecha_valida(fila_documento.get("fecha")):
        vigentes["fecha"] = fila_documento.get("fecha")
    return {**datos, **vigentes} if vigentes else datos


def _bloqueo_integridad(datos: Mapping[str, object], filas: list[dict[str, str]], transporte: str,
                        guia: str, documento_ya_existe: bool, *, excluir_guia: bool = True) -> dict[str, object] | None:
    """P-028: regla única de `atlas_core.integridad_viaje` antes de unir sola
    una guía a un viaje existente. Camino AUTOMÁTICO: una contradicción de
    chofer o fecha, o un dato que falte (en la guía o en el viaje), la deja
    para una persona con el motivo explícito; nunca se asocia."""
    from atlas_core.integridad_viaje import verificar_pertenencia
    viaje = [f for f in filas if str(f.get("numero_transporte", "")).strip() == transporte
             and not (excluir_guia and guia and str(f.get("numero_guia", "")).strip() == guia)]
    verificacion = verificar_pertenencia(datos, viaje, numero_transporte=transporte)
    if verificacion.completa:
        return None
    return {
        "estado": "PROPUESTA_REQUIERE_REVISION", "numero_transporte": "", "numero_guia": guia,
        "candidatos": [transporte], "motivo": verificacion.mensaje,
        "bloqueo_integridad": verificacion.codigo, "documento_ya_existe": documento_ya_existe,
    }


def _transportes_resueltos_del_lote(
    historial: list[dict[str, object]], lote_id: str, *, excluir_envio_id: str,
) -> list[str]:
    """Bloque RESPALDO POR LOTE -- transportes YA resueltos
    (`ASOCIADO_AUTOMATICAMENTE`) de otros envíos de la MISMA tanda
    (`lote_id`), para que `asociar_documento` los use como respaldo
    determinista. Puramente de lectura sobre un `historial()` ya
    obtenido por el llamador (nunca vuelve a tocar disco por su cuenta) --
    lo mismo que ya resolvió otro documento de la tanda (por el mecanismo
    normal O por este mismo respaldo, ver más abajo) cuenta igual, lo que
    permite que la convergencia sea transitiva sin importar el orden de
    llegada. `lote_id` vacío nunca debería llegar aquí (el llamador ya
    filtra) -- por las dudas, devuelve vacío en vez de agrupar por
    "todos los envíos sin lote".
    """
    if not lote_id:
        return []
    transportes: set[str] = set()
    for registro in historial:
        if registro.get("envio_id") == excluir_envio_id:
            continue
        if str(registro.get("lote_id", "")) != lote_id:
            continue
        asociacion = registro.get("resultado_asociacion") or {}
        if asociacion.get("estado") != "ASOCIADO_AUTOMATICAMENTE":
            continue
        transporte_resuelto = str(asociacion.get("numero_transporte", "")).strip()
        if transporte_resuelto:
            transportes.add(transporte_resuelto)
    return sorted(transportes)


class _HistorialPorLote:
    """Relectura fresca ACOTADA para el respaldo por lote dentro de UNA
    pasada de `revalidar_asociacion_mobile_sin_ocr`.

    Antes la pasada releía `historial()` completo (todos los envio.json)
    por cada envío reintentable con `lote_id` -- caso medido: 88 envíos x
    130 archivos = ~11.700 lecturas en G: (~33 s por reconciliación). Para
    `_transportes_resueltos_del_lote` sólo importan los envíos de ESE lote,
    así que basta releer esos: mismo contenido fresco que vería un
    `historial()` completo en ese instante, filtrado al lote.

    `lote_id` se fija al recibir el envío y nunca se reescribe, así que el
    índice lote -> envíos armado con el snapshot inicial sigue vigente.
    Un envío que aparece DURANTE la pasada (u otro que en el snapshot aún
    no tenía envio.json legible) se detecta listando la carpeta antes de
    cada consulta y se incorpora al índice -- igual que lo habría visto la
    relectura completa. Un envío borrado o ilegible se omite, igual que en
    `historial()`."""

    def __init__(self, repositorio: "RepositorioEnviosMobile", historial: list[dict[str, object]]) -> None:
        self._repositorio = repositorio
        self._por_lote: dict[str, list[str]] = {}
        self._conocidos: set[str] = set()
        for registro in historial:
            self._indexar_snapshot(registro)

    def _indexar(self, carpeta: str, registro: Mapping[str, object]) -> None:
        if not carpeta or carpeta in self._conocidos:
            return
        self._conocidos.add(carpeta)
        self._por_lote.setdefault(str(registro.get("lote_id", "")), []).append(carpeta)

    def _indexar_snapshot(self, registro: Mapping[str, object]) -> None:
        # `historial()` no expone la carpeta; `recibir` usa `envio_id` como
        # nombre. Si alguna no coincidiera, la carpeta real queda sin
        # conocer y `_incorporar_nuevos` la indexa por su nombre.
        self._indexar(str(registro.get("envio_id", "")), registro)

    def _incorporar_nuevos(self) -> None:
        try:
            carpetas = [entrada.name for entrada in os.scandir(self._repositorio.raiz) if entrada.is_dir()]
        except OSError:
            return
        for carpeta in carpetas:
            if carpeta in self._conocidos:
                continue
            try:
                registro = self._repositorio.cargar(carpeta)
            except (OSError, json.JSONDecodeError):
                continue  # aún sin envio.json legible: se reintenta en la próxima consulta
            self._indexar(carpeta, registro)

    def registros_frescos(self, lote_id: str, *, excluir_envio_id: str) -> list[dict[str, object]]:
        self._incorporar_nuevos()
        registros: list[dict[str, object]] = []
        for carpeta in self._por_lote.get(lote_id, []):
            if carpeta == excluir_envio_id:
                continue  # `_transportes_resueltos_del_lote` lo excluiría igual
            try:
                registros.append(self._repositorio.cargar(carpeta))
            except (OSError, json.JSONDecodeError):
                continue
        return registros


def _corregir_transporte_por_respaldo_lote_en_dataset(
    dataset: Path, *, identificador_documento: str, numero_transporte: str,
) -> bool:
    """Bloque RESPALDO POR LOTE -- cuando `revalidar_asociacion_mobile_
    sin_ocr` converge un documento vía respaldo de lote DESPUÉS de que su
    fila ya se persistió (la primera vez que se procesó, sin nada
    todavía con qué asociarse -- el mismo caso de siempre, Sección 4),
    esa fila ya en disco sigue mostrando el `numero_transporte` crudo que
    leyó el OCR (vacío/"No encontrado") y NUNCA se actualiza sola:
    `agrupar_viajes` (Desktop) lee `numero_transporte` de la fila, nunca
    de `resultado_asociacion` (que vive sólo en `envio.json`). Sin esta
    corrección, la convergencia quedaría invisible para Desktop pese a
    estar resuelta en Mobile.

    Corrige ÚNICAMENTE ese campo, de ESA fila (por `archivo`, mismo
    identificador que usa el resto de este módulo) -- nunca reinterpreta
    ni toca ningún otro dato documental. Reutiliza el mismo lock
    (`NOMBRE_LOCK_DATASET_OPERACIONAL`) y el mismo escritor atómico
    (`_escribir_filas_completas`, ya usado más arriba para la migración
    G1-C) que el resto de las escrituras al dataset operacional -- nunca
    un segundo mecanismo paralelo. Conservador con esquemas no
    estándar (fixtures de prueba con columnas reducidas, dataset
    ausente, fila no encontrada, o encabezado `COLUMNAS_PRE_G1C` sin
    migrar): en cualquiera de esos casos no hace nada y devuelve
    ``False`` -- exactamente la misma cautela que ya aplica la escritura
    original de esta misma fila (`encabezado_compatible`)."""
    if not dataset.is_file():
        return False
    with bloqueo_sesion(dataset.parent, NOMBRE_LOCK_DATASET_OPERACIONAL):
        with dataset.open(encoding="utf-8-sig", newline="") as archivo_csv:
            lector = _lector_dataset_mobile(archivo_csv)
            filas_frescas = list(lector)
            encabezado_fresco = list(lector.fieldnames or [])
        if encabezado_fresco != COLUMNAS:
            return False  # esquema reducido/en migración -- no se toca.
        cambiado = False
        for fila in filas_frescas:
            if fila.get("archivo") != identificador_documento:
                continue
            if fila.get("numero_transporte") != numero_transporte:
                fila["numero_transporte"] = numero_transporte
                cambiado = True
            break
        if not cambiado:
            return False
        from atlas_core.revalidacion_documental import _escribir_filas_completas
        _escribir_filas_completas(dataset, filas_frescas)
        return True


def _captura_ilegible(datos: Mapping[str, object]) -> bool:
    """Sección 10: una foto borrosa/cortada/ilegible no debe confundirse
    con una Incidencia Documental (dato humano erróneo). Reutiliza los dos
    campos ancla que ya extrae el Core (`numero_guia`/`numero_transporte`)
    -- si el OCR no pudo leer NINGUNO de los dos, es un problema de
    captura, no de contenido. No inventa un motor de calidad de imagen
    nuevo."""
    guia = str(datos.get("numero_guia", "")).strip()
    transporte = str(datos.get("numero_transporte", "")).strip()
    return guia in ("", "No encontrado") and transporte in ("", "No encontrado")


def _asociar_comprobante_pesaje(
    repositorio: "RepositorioEnviosMobile", registro: dict, datos: Mapping[str, object], *, dataset: Path,
) -> dict:
    """Asocia un ticket sólo si su número y dos identidades coinciden.

    El comprobante nunca agrega una fila al dataset: queda como evidencia
    adicional del documento de guía ya existente. Sin coincidencia suficiente
    permanece conservado y pendiente, nunca se convierte en una revisión de
    guía ficticia.
    """
    comprobante = datos.get("comprobante_pesaje") or {}
    numero = str(comprobante.get("numero") or "").strip()
    filas = _filas_dataset(dataset)
    candidatas = [f for f in filas if numero and str(f.get("numero_guia") or "").strip() == numero]
    def iguales(a: object, b: object) -> bool:
        a, b = re.sub(r"[^A-Z0-9]", "", str(a or "").upper()), re.sub(r"[^A-Z0-9]", "", str(b or "").upper())
        return bool(a and b and a == b)
    compatibles = []
    for fila in candidatas:
        pruebas = sum((
            iguales(comprobante.get("patente"), fila.get("patente_tracto")),
            iguales(comprobante.get("rut_chofer"), fila.get("rut_chofer")),
            iguales(comprobante.get("chofer"), fila.get("chofer")),
        ))
        if pruebas >= 2:
            compatibles.append(fila)
    if len(compatibles) != 1:
        motivo = "SIN_COINCIDENCIA_INEQUIVOCA" if not compatibles else "COINCIDENCIAS_MULTIPLES"
        registro.update({"estado": ESTADO_PENDIENTE_ASOCIACION, "tipo_documental": TIPO_DOCUMENTAL_COMPROBANTE_PESAJE,
                         "datos_ocr": dict(datos), "comprobante_pesaje": {"estado": ESTADO_PENDIENTE_ASOCIACION, "motivo": motivo, "campos": comprobante}})
        repositorio.guardar(str(registro["envio_id"]), registro)
        return registro
    fila = compatibles[0]
    documento = _documento_de_fila(fila)
    from atlas_core.ingesta_pdf import (
        construir_asociacion_evidencia_mobile, directorio_evidencia_pdf_para_dataset, registrar_evidencia_adicional,
    )
    asociacion = construir_asociacion_evidencia_mobile(documento=documento, envio=registro, motivo="COMPROBANTE_PESAJE_AZA")
    asociacion["evidencia"].update({"tipo_documental": TIPO_DOCUMENTAL_COMPROBANTE_PESAJE, "comprobante_pesaje": comprobante})
    nueva = registrar_evidencia_adicional(directorio_evidencia_pdf_para_dataset(dataset), asociacion)
    registro.update({"estado": ESTADO_EVIDENCIA_ASOCIADA, "tipo_documental": TIPO_DOCUMENTAL_COMPROBANTE_PESAJE,
                     "datos_ocr": dict(datos), "archivo_dataset": "", "error": "",
                     "comprobante_pesaje": {"estado": ESTADO_EVIDENCIA_ASOCIADA, "motivo": "COINCIDENCIA_EXACTA_NUMERO_Y_IDENTIDAD",
                                            "campos": comprobante, "documento": documento, "evidencia_nueva": nueva,
                                            "asociado_en": datetime.now(timezone.utc).isoformat()}})
    repositorio.guardar(str(registro["envio_id"]), registro)
    return registro


def _estado_final_mobile(
    datos: Mapping[str, object], asociacion: Mapping[str, object], captura_ilegible: bool,
    *, indicador_revision_actual: str | None = None,
) -> str:
    """Deriva el `estado` final del envío a partir de la asociación y de
    las mismas señales documentales que ya respeta Desktop. Extraída de
    `procesar_envio_mobile` (Asociación Mobile V2) para que
    `revalidar_asociacion_mobile_sin_ocr` pueda recalcular el estado tras
    una reevaluación sin duplicar esta decisión en dos lugares.

    `indicador_revision_actual` (Bloque RECONCILIACIÓN POST-DECISIÓN,
    opcional -- caso real 472640): `datos.get("indicador_revision")` es
    una FOTO fija tomada cuando este envío se procesó por primera vez --
    nunca se actualiza sola. Si el documento de este envío YA tiene su
    propia fila en el dataset vigente (`procesar_envio_mobile` ya la
    escribió), su `indicador_revision` ahí es la fuente FRESCA -- puede
    haber bajado a "OK" desde entonces (p. ej. una decisión humana
    retiró el motivo que lo mantenía en REVISAR). Cuando se entrega, éste
    reemplaza a la foto fija; sin él (compatibilidad con el llamador
    original en `procesar_envio_mobile`, donde la fila TODAVÍA no
    existe), el comportamiento es idéntico al de siempre."""
    if captura_ilegible:
        return "REQUIERE_REVISION"
    if asociacion["estado"] == "PROPUESTA_REQUIERE_REVISION":
        return "REQUIERE_REVISION"
    indicador = (
        indicador_revision_actual if indicador_revision_actual is not None
        else datos.get("indicador_revision", "")
    )
    if str(indicador).strip().casefold() == "revisar":
        # Sección 7/11: el propio Core ya marcó esta guía para revisión
        # (regla existente, p. ej. chofer sin corroborar o dato
        # documental incoherente) -- Mobile no inventa una regla
        # especial, sólo respeta la señal que Desktop también respeta.
        return "REQUIERE_REVISION"
    return "ASOCIADO"


# Bloque CONSISTENCIA OPERACIONAL -- lock por envío (misma convención de
# nombre que ya usa `RepositorioEnviosMobile.recibir`, ver más abajo):
# 30 min de expiración -- generoso para OCR/B1/red, pero sin dejar un
# proceso muerto bloqueando reintentos por 6 horas (el default de
# `bloqueo_sesion`).
TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS = 1800


def procesar_envio_mobile(
    repositorio: RepositorioEnviosMobile, envio_id: str, *,
    procesador: Callable[[Path], Mapping[str, object]] | None = None,
    dataset: Path | None = None,
    carpeta_catalogos: str | Path | None = None,
    orquestador_ia: object = None,
    proveedor_ocr: object | None = None,
    diferir_reconciliacion_bandeja: bool = False,
) -> dict:
    """Wrapper PROTEGIDO de `_procesar_envio_mobile_impl` -- adquiere el
    lock POR ENVÍO (`mobile_<envio_id>`) para TODA la operación, incluido
    el OCR/B1/red (Sección "Lock por envío", Bloque CONSISTENCIA
    OPERACIONAL): a diferencia del lock del dataset (alta contención,
    liberado en ventanas breves), este lock es de bajísima contención
    -- sólo compite con OTRA operación sobre ese MISMO envío exacto
    (`reprocesar_envio_mobile_persistido`, `revalidar_asociacion_mobile_
    sin_ocr`) -- así que sostenerlo toda la llamada es simple y correcto:
    dos operaciones sobre el MISMO envío nunca se pisan; envíos distintos
    corren en paralelo sin ninguna contención entre sí (lock distinto por
    `envio_id`)."""
    with bloqueo_sesion(
        repositorio.raiz, f"mobile_{envio_id}",
        tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
    ):
        return _procesar_envio_mobile_impl(
            repositorio, envio_id, procesador=procesador, dataset=dataset,
            carpeta_catalogos=carpeta_catalogos, orquestador_ia=orquestador_ia,
            proveedor_ocr=proveedor_ocr,
            diferir_reconciliacion_bandeja=diferir_reconciliacion_bandeja,
        )


def recuperar_envio_mobile_error_pre_persistencia(
    repositorio: RepositorioEnviosMobile, envio_id: str, *,
    dataset: Path, carpeta_catalogos: str | Path | None = None,
    orquestador_ia: object = None, puede_escribir: Callable[[], bool] | None = None,
) -> dict:
    """Recupera explícitamente un ERROR Mobile que nunca alcanzó el dataset.

    No es un barrido ni un cambio de semántica para ``ERROR``: sólo admite
    el envío indicado, con su imagen y metadatos íntegros, y únicamente si
    su identificador aún no existe en el dataset. Reutiliza la misma
    implementación interna del procesamiento normal bajo el lock del envío.
    """
    if puede_escribir is None or not puede_escribir():
        raise ErrorEnvioMobile("La recuperación requiere un lease global de escritor vigente")
    with bloqueo_sesion(
        repositorio.raiz, f"mobile_{envio_id}",
        tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
    ):
        if not puede_escribir():
            raise ErrorEnvioMobile("El lease global de escritor ya no está vigente")
        registro = repositorio.cargar(envio_id)
        if registro.get("estado") != "ERROR":
            raise ErrorEnvioMobile("La recuperación sólo admite un envío en estado ERROR")
        if registro.get("envio_id") != envio_id:
            raise ErrorEnvioMobile("envio_id inconsistente en el registro Mobile")
        if registro.get("foto_original") != "original.jpg":
            raise ErrorEnvioMobile("La recuperación requiere la foto original Mobile esperada")
        if str(registro.get("imagen_mime") or "") not in MIME_PERMITIDOS:
            raise ErrorEnvioMobile("Metadato imagen_mime inválido para recuperación")
        esperado = str(registro.get("imagen_sha256") or "")
        if len(esperado) != 64:
            raise ErrorEnvioMobile("Metadato imagen_sha256 inválido para recuperación")
        for campo in ("empresa_id", "documento_id", "chofer_id", "capturado_en"):
            if not str(registro.get(campo) or "").strip():
                raise ErrorEnvioMobile(f"Metadato {campo} ausente para recuperación")
        imagen = repositorio.raiz / envio_id / "original.jpg"
        if not imagen.is_file():
            raise ErrorEnvioMobile("No existe original.jpg para recuperación")
        actual = hashlib.sha256(imagen.read_bytes()).hexdigest()
        if not hmac.compare_digest(actual, esperado):
            raise ErrorEnvioMobile("SHA-256 de original.jpg no coincide con el registro")
        if not dataset.is_file():
            raise ErrorEnvioMobile("No existe el dataset operacional para recuperación")
        identificador = f"mobile/{envio_id}/original.jpg"
        with dataset.open(encoding="utf-8-sig", newline="") as archivo:
            if any(fila.get("archivo") == identificador for fila in _lector_dataset_mobile(archivo)):
                raise ErrorEnvioMobile("El envío ya tiene una fila documental; usar reproceso persistido")

        registro["recuperacion_error_pre_persistencia"] = {
            "estado": "INICIADA", "iniciada_en": datetime.now(timezone.utc).isoformat(),
            "error_anterior": str(registro.get("error") or ""),
        }
        repositorio.guardar(envio_id, registro)
        resultado = _procesar_envio_mobile_impl(
            repositorio, envio_id, dataset=dataset,
            carpeta_catalogos=carpeta_catalogos, orquestador_ia=orquestador_ia,
        )
        recuperacion = dict(resultado.get("recuperacion_error_pre_persistencia") or {})
        recuperacion.update({
            "estado": "COMPLETADA" if resultado.get("estado") != "ERROR" else "FALLIDA",
            "finalizada_en": datetime.now(timezone.utc).isoformat(),
        })
        resultado["recuperacion_error_pre_persistencia"] = recuperacion
        repositorio.guardar(envio_id, resultado)
    # Caso real 65aefff1 (474982, ESPERA_AUTORIZACION_ESTADIA): el cierre
    # normal (revalidación, reporte, eventos canónicos) debe correr igual
    # que en una ingesta. Fuera del lock `mobile_{envio_id}` (no
    # reentrante); con el envío ya fuera de RECIBIDO/PROCESANDO,
    # `procesar_y_revalidar_envio_mobile` nunca vuelve a correr OCR.
    if resultado.get("estado") != "ERROR" and puede_escribir():
        procesar_y_revalidar_envio_mobile(
            repositorio, envio_id, dataset=dataset, carpeta_catalogos=carpeta_catalogos,
        )
        resultado = repositorio.cargar(envio_id)
    return resultado


def _procesar_envio_mobile_impl(
    repositorio: RepositorioEnviosMobile, envio_id: str, *,
    procesador: Callable[[Path], Mapping[str, object]] | None = None,
    dataset: Path | None = None,
    carpeta_catalogos: str | Path | None = None,
    orquestador_ia: object = None,
    proveedor_ocr: object | None = None,
    diferir_reconciliacion_bandeja: bool = False,
) -> dict:
    """Procesa un envío Mobile reutilizando el MISMO Core que Desktop.

    Bloque GUÍAS MÓVILES V1 (Sección 2): OCR, catálogos, decisiones y B1
    son exactamente `procesar_archivo`/`escalar_resultado_ia_en_memoria`
    -- las mismas funciones que ya usa el lote de Desktop
    (`procesar_carpeta`). La única diferencia con Desktop es de
    orquestación: aquí se procesa un solo archivo a la vez (llega uno por
    vez desde el teléfono) en vez de una carpeta completa.

    Implementación real -- sólo se llama desde el wrapper protegido de
    arriba (`procesar_envio_mobile`), que ya sostiene el lock por envío;
    nunca directamente (evita readquirir un lock no reentrante)."""
    registro = repositorio.cargar(envio_id)
    if es_evidencia_firmada(registro):
        # Bloque MOBILE CONTRATO V2 -- una guía firmada es EVIDENCIA, nunca
        # un documento nuevo: sin OCR, sin dataset, sin viaje, sin routing.
        # Queda PENDIENTE_ASOCIACION hasta que `asociar_evidencia_firmada_
        # mobile` encuentre UN documento inequívoco.
        if registro.get("estado") != ESTADO_EVIDENCIA_ASOCIADA:
            registro["estado"] = ESTADO_PENDIENTE_ASOCIACION
            registro.setdefault("evidencia_firmada", {"estado": ESTADO_PENDIENTE_ASOCIACION, "motivo": "AUN_NO_EVALUADA"})
            repositorio.guardar(envio_id, registro)
        return registro
    # Copia del registro tal como estaba antes de este intento: si el
    # intento choca con un lock legítimo de otra sesión, el envío vuelve
    # EXACTAMENTE a este estado (reintentable), nunca a ERROR.
    registro_previo = copy.deepcopy(registro)
    registro["estado"] = "PROCESANDO"
    repositorio.guardar(envio_id, registro)
    try:
        imagen = repositorio.raiz / envio_id / registro["foto_original"]
        identificador = f"mobile/{envio_id}/{registro['foto_original']}"
        decisiones_nuevas: list[dict[str, object]] = []
        if procesador is not None:
            datos = dict(procesador(imagen))
        else:
            # `crear_proveedor_ocr` es el nombre de módulo (envoltorio con
            # import diferido, ver arriba) -- nunca un import local aquí.
            argumentos: dict[str, object] = {}
            # El llamador trabajador puede mantener un proveedor vivo para
            # toda su cola. Las llamadas directas conservan exactamente el
            # comportamiento previo: crear uno para este envío.
            argumentos["proveedor"] = proveedor_ocr if proveedor_ocr is not None else crear_proveedor_ocr()
            if carpeta_catalogos is not None:
                argumentos["carpeta_catalogos"] = carpeta_catalogos
                argumentos["recolector_decisiones"] = decisiones_nuevas.extend
            # Bloque ORIGEN OPERACIONAL V2 -- la planta que el chofer
            # informó al capturar (Sección 6 de Mobile V1: "evidencia
            # operacional, NO verdad absoluta") ahora SÍ llega al motor de
            # evidencia de origen, para que se fusione con el encabezado
            # documental y la regla de compatibilidad -- ver
            # `atlas_core.rutas.origen_evidencia`. Antes de este bloque
            # nunca se pasaba, así que el encabezado societario siempre
            # ganaba por defecto (causa raíz real del caso 472593).
            planta_informada = str(registro.get("planta_origen_informada", "")).strip()
            if planta_informada:
                argumentos["planta_origen_informada"] = planta_informada
            argumentos.update(_argumentos_traza_ocr_mobile(dataset, identificador))
            datos = dict(procesar_archivo(imagen, **argumentos))
            _identidad_canonica_mobile(decisiones_nuevas, imagen, identificador)
        # Recepción real del envío (no su procesamiento) para el filtro Hoy.
        anotar_fecha_recepcion(datos, registro.get("recibido_en"))

        if datos.get("tipo_documental") == TIPO_DOCUMENTAL_COMPROBANTE_PESAJE:
            # No escala a IA, no crea decisiones, ni escribe dataset/viaje.
            # La única salida permitida es evidencia asociada o pendiente.
            if dataset is None:
                registro.update({"estado": ESTADO_PENDIENTE_ASOCIACION,
                                 "tipo_documental": TIPO_DOCUMENTAL_COMPROBANTE_PESAJE,
                                 "datos_ocr": datos,
                                 "comprobante_pesaje": {"estado": ESTADO_PENDIENTE_ASOCIACION, "motivo": "DATASET_NO_DISPONIBLE"}})
                repositorio.guardar(envio_id, registro)
                return registro
            return _asociar_comprobante_pesaje(repositorio, registro, datos, dataset=Path(dataset))

        filas: list[dict[str, str]] = []
        encabezado_compatible = True
        # Bloque G1-C -- `COLUMNAS` ganó codigo_pais/codigo_unidad/
        # codigo_contexto; el dataset real todavía no las tiene
        # (`COLUMNAS_PRE_G1C`, sin migración masiva). `_escribir_filas`
        # (más abajo) sólo AGREGA (modo "a", nunca reescribe el
        # encabezado ya en disco) -- si se le dejara escribir directo
        # sobre un archivo con el encabezado viejo, las filas nuevas
        # quedarían con más columnas que el encabezado, corrompiendo el
        # CSV. Se detecta ese caso concreto (nunca cualquier esquema
        # reducido -- eso sigue siendo incompatible de verdad, ver abajo)
        # para forzar una reescritura completa UNA sola vez, en vez de un
        # append a ciegas.
        requiere_migracion_g1c = False
        if dataset and dataset.is_file():
            with dataset.open(encoding="utf-8-sig", newline="") as archivo:
                lector = _lector_dataset_mobile(archivo)
                filas = list(lector)
                encabezado_actual = list(lector.fieldnames or [])
                if encabezado_actual == COLUMNAS_PRE_G1C:
                    requiere_migracion_g1c = True
                elif encabezado_actual and encabezado_actual != COLUMNAS:
                    # Dataset de esquema reducido (p. ej. fixtures de
                    # prueba): se sigue usando para la asociación por
                    # guía/transporte, pero nunca se le escribe una fila
                    # con el esquema completo encima.
                    encabezado_compatible = False

        datos, resumen_ia = escalar_resultado_ia_en_memoria(
            datos, filas, orquestador_ia=orquestador_ia, carpeta_catalogos=carpeta_catalogos,
        )
        # Bloque RESPALDO POR LOTE -- sólo se molesta en escanear
        # `historial()` cuando este envío realmente trae `lote_id`
        # (Mobile V1 histórico, sin tanda, nunca paga este costo -- ver
        # `_transportes_resueltos_del_lote`).
        lote_id = str(registro.get("lote_id", "")).strip()
        candidatos_lote: list[str] = (
            _transportes_resueltos_del_lote(repositorio.historial(), lote_id, excluir_envio_id=envio_id)
            if lote_id else []
        )
        asociacion = asociar_documento(datos, filas, candidatos_lote=candidatos_lote)
        captura_ilegible = _captura_ilegible(datos)

        # Caso real 475498 (e79c617e): reenvío de una guía ya registrada --
        # la lectura nueva mejora la fila canónica sólo si la política de
        # relectura lo autoriza; si no, comportamiento de siempre.
        relectura_documento = None
        if dataset and encabezado_compatible and not captura_ilegible:
            relectura_documento = _promover_relectura_de_reenvio(
                datos, asociacion, identificador=identificador, envio_id=envio_id,
                imagen_sha256=str(registro.get("imagen_sha256", "")), dataset=Path(dataset),
                carpeta_catalogos=carpeta_catalogos,
            )

        archivo_dataset = ""
        if (
            dataset and encabezado_compatible and not captura_ilegible
            and not asociacion.get("documento_ya_existe")
        ):
            # Sección 12: la guía se persiste en el MISMO dataset que usa
            # Desktop -- pasa a existir como fila real y puede aparecer en
            # Viajes sin que nadie tenga que reprocesarla a mano.
            fila = {columna: str(datos.get(columna, "")) for columna in COLUMNAS}
            fila.update(
                archivo=identificador,
                estado_procesamiento=str(datos.get("estado_procesamiento") or "OK"),
                error="",
            )
            # Bloque RESPALDO POR LOTE -- si `asociacion` resolvió el
            # transporte por respaldo de lote (no por lo que ESTE
            # documento leyó por su cuenta), la fila que se persiste debe
            # reflejarlo -- si no, Desktop (`agrupar_viajes`, que lee
            # `numero_transporte` de esta MISMA fila, nunca de
            # `resultado_asociacion`) nunca agruparía este documento bajo
            # su viaje real. Sólo pisa el campo cuando la asociación es
            # `ASOCIADO_AUTOMATICAMENTE` -- nunca en SIN_ASOCIACION/
            # PROPUESTA_REQUIERE_REVISION, donde no hay ningún valor
            # determinista que escribir.
            if asociacion.get("estado") == "ASOCIADO_AUTOMATICAMENTE":
                fila["numero_transporte"] = str(asociacion.get("numero_transporte", ""))
            # Bloque CONSISTENCIA OPERACIONAL -- el chequeo de duplicado
            # (`filas`, leído ANTES del OCR, arriba) puede haber quedado
            # obsoleto mientras corría el OCR: se revalida por segunda vez
            # contra una lectura FRESCA, ya bajo el lock común del
            # dataset -- nunca un append a ciegas, y el mismo lock excluye
            # cualquier reemplazo completo concurrente (revalidación,
            # reproceso, aplicación de decisión) mientras se agrega esta
            # fila.
            with bloqueo_sesion(dataset.parent, NOMBRE_LOCK_DATASET_OPERACIONAL):
                filas_frescas: list[dict[str, str]] = []
                encabezado_fresco: list[str] = []
                if dataset.is_file():
                    with dataset.open(encoding="utf-8-sig", newline="") as archivo_csv:
                        lector_fresco = _lector_dataset_mobile(archivo_csv)
                        filas_frescas = list(lector_fresco)
                        encabezado_fresco = list(lector_fresco.fieldnames or [])
                if identificador not in {f.get("archivo", "") for f in filas_frescas}:
                    if encabezado_fresco == COLUMNAS_PRE_G1C:
                        # Bloque G1-C -- primer escritor real que toca este
                        # dataset desde que `COLUMNAS` creció: reescritura
                        # completa UNA vez (mismo escritor atómico que ya
                        # usan las revalidaciones `_sin_ocr`), nunca un
                        # append a ciegas sobre un encabezado más corto que
                        # las filas que va a escribir. Filas viejas quedan
                        # con codigo_pais/codigo_unidad/codigo_contexto=""
                        # -- nunca se inventa un valor real para ellas.
                        from atlas_core.revalidacion_documental import _escribir_filas_completas
                        _escribir_filas_completas(dataset, filas_frescas + [fila])
                    else:
                        _escribir_filas(dataset, [fila])
                    archivo_dataset = identificador

        if carpeta_catalogos is not None:
            # Bloque M2-D -- paridad real con Desktop: `analizar_guias_
            # masivo.py` (lote) invoca `detectar_decision_origen_no_
            # confirmado` para cada documento; este camino (un envío
            # Mobile a la vez) nunca lo hacía -- una contradicción/
            # ambigüedad real de origen producida desde Mobile (caso
            # real 472624) podía quedar invisible en Revisión de Atlas
            # para siempre, sin que ningún mecanismo la volviera a
            # detectar. El propio detector ya se abstiene solo (`None`)
            # cuando el origen quedó inequívocamente resuelto -- nunca
            # fabrica una pregunta redundante.
            from atlas_core.catalogo_plantas import CatalogoPlantas
            from atlas_core.decisiones_pendientes import detectar_decision_origen_no_confirmado

            try:
                plantas_catalogo = CatalogoPlantas(Path(carpeta_catalogos) / "plantas.json").listar()
            except (OSError, ValueError):
                plantas_catalogo = []
            decision_origen = detectar_decision_origen_no_confirmado(
                archivo=str(datos.get("archivo") or identificador), fila=datos, plantas=plantas_catalogo,
            )
            if decision_origen is not None:
                decisiones_nuevas.append(decision_origen)

        if dataset and dataset.is_file() and carpeta_catalogos is not None:
            # Sección 8: las decisiones que este documento haya generado
            # también deben quedar en la MISMA bandeja de Revisión de Atlas
            # que usa Desktop -- se fusionan con las que ya estuvieran
            # pendientes (nunca se pisan) y se reusa el mismo
            # deduplicador/ledger de `generar_artefacto` (nunca un segundo
            # camino de publicación para Mobile).
            #
            # Bloque CONSISTENCIA OPERACIONAL -- la secuencia completa
            # (leer bandeja FRESCA -> fusionar -> deduplicar -> publicar)
            # corre bajo `NOMBRE_LOCK_DECISIONES_PENDIENTES`: leer
            # `previas` ANTES de adquirir el lock dejaría la fusión igual
            # de racy que no tener lock -- dos publicaciones concurrentes
            # fusionarían cada una contra una foto vieja y la última en
            # escribir pisaría las decisiones que la otra acababa de
            # agregar. `_generar_artefacto_sin_lock` (nunca el wrapper
            # protegido `generar_artefacto`, que reintentaría adquirir
            # este mismo lock no reentrante) hace la escritura final,
            # todavía dentro de la misma sección crítica.
            guias, _ = _alcance_causal_mobile(
                repositorio, {envio_id}, dataset,
                registro_actual={**registro, 'datos_ocr': datos, 'resultado_asociacion': asociacion,
                                 'relectura_documento': relectura_documento or {}},
            )
            with alcance_guias(dataset, guias):
                ruta_artefacto = Path(dataset).parent / "decisiones_pendientes.json"
                if (relectura_documento and relectura_documento.get("promovida")) or _reenvio_sin_fila_propia(
                        asociacion, identificador=identificador, dataset=Path(dataset)):
                    # Las tarjetas del documento viven en su fila canónica
                    # (regeneradas si se promovió); las de esta lectura no
                    # tienen fila propia: ninguna corrección las alcanzaría
                    # (caso real 484396, reenvío 5dd077a0 SIN_MEJORA).
                    decisiones_nuevas.clear()
                with bloqueo_sesion(ruta_artefacto.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
                    previas: list[dict[str, object]] = []
                    try:
                        previas = list(json.loads(ruta_artefacto.read_text(encoding="utf-8")).get("decisiones", []))
                    except (OSError, json.JSONDecodeError):
                        pass
                    decisiones_reconciliadas = regenerar_decisiones_persistidas(
                        decisiones=previas + decisiones_nuevas,
                        carpeta_catalogos=carpeta_catalogos,
                        ruta_dataset=dataset,
                    )
                    _generar_artefacto_sin_lock(
                        ruta_dataset=dataset, carpeta_catalogos=carpeta_catalogos,
                        decisiones=decisiones_reconciliadas, ruta_salida=ruta_artefacto,
                    )
                # El lote Desktop no termina al publicar una tarjeta: pasa la
                # bandeja por el motor de evidencia, que enriquece vehículos
                # con la asignación humana chofer->vehículo y aplica sólo los
                # casos realmente inequívocos. Mobile publicaba la misma
                # tarjeta, pero omitía esa pasada final; por eso una lectura
                # distinta con asignación fuerte quedaba pendiente aunque el
                # Motor ya podía resolverla. Se invoca fuera del lock de la
                # bandeja (el reconciliador adquiere ese lock por sí mismo).
                #
                # P0 BLOQUEO MOBILE (08-10-2026, envío 35f58c4e): esa pasada es
                # GLOBAL (toda la bandeja + escaneo de `reportes/*/viajes.csv`)
                # y sobre G: en streaming tardó horas, reteniendo el cierre de
                # ESTE envío (envio.json, reporte, confirmación Cloud) y con él
                # toda la cola PULL. Con `diferir_reconciliacion_bandeja` el
                # envío sólo deja constancia persistida (`reconciliacion_
                # bandeja.estado == PENDIENTE`) y el consumidor la ejecuta UNA
                # vez al final de su pasada (`reconciliar_bandeja_diferida_
                # mobile`), que sólo la marca COMPLETADA si realmente corrió.
                if diferir_reconciliacion_bandeja:
                    registro["reconciliacion_bandeja"] = _solicitud_reconciliacion_bandeja(registro)
                else:
                    from atlas_core.revalidacion_documental import reconciliar_bandeja_decisiones
                    reconciliar_bandeja_decisiones(raiz_atlas=Path(dataset).parent.parent.parent, guias_objetivo=guias)
        estado_final = _estado_final_mobile(datos, asociacion, captura_ilegible)

        registro.update({
            "estado": estado_final,
            "datos_ocr": datos, "resultado_asociacion": asociacion,
            "atlas_ia": resumen_ia,
            "problema_captura": captura_ilegible,
            "archivo_dataset": archivo_dataset,
            "procesado_en": datetime.now(timezone.utc).isoformat(), "error": "",
        })
        if relectura_documento is not None:
            registro["relectura_documento"] = relectura_documento
    except SesionOcupadaError as error:
        # Caso real c4211f4c (05-10-2026): otra sesión sostenía el lock del
        # dataset/bandeja al momento de escribir. Es concurrencia normal,
        # no un fallo del documento: el envío vuelve a su estado previo
        # (RECIBIDO en el flujo normal) con original, SHA y metadatos
        # intactos, y el bloqueo se relanza -- PULL lo cuenta como
        # `omitidos_por_bloqueo` y lo reintenta en la pasada siguiente.
        # Nada parcial queda publicado: la fila (si alcanzó a escribirse)
        # está completa y el reintento la reconoce por su identificador.
        reintento = dict(registro_previo.get("reintento_por_bloqueo") or {})
        reintento.update({
            "intentos": int(reintento.get("intentos") or 0) + 1,
            "ultimo_en": datetime.now(timezone.utc).isoformat(),
            "ultimo_error": f"{type(error).__name__}: {error}",
        })
        registro_previo["reintento_por_bloqueo"] = reintento
        repositorio.guardar(envio_id, registro_previo)
        raise
    except Exception as error:
        registro.update({"estado": "ERROR", "error": f"{type(error).__name__}: {error}"})
    repositorio.guardar(envio_id, registro)
    return registro


# Bloque REPROCESO PERSISTIDO IDEMPOTENTE -- causa raíz real (472624):
# `procesar_envio_mobile` es deliberadamente APPEND-ONLY (Sección 12 de
# ese bloque) -- si el `identificador` ya existe en el dataset, nunca
# vuelve a escribir la fila, exactamente lo que evita duplicar un
# documento ya procesado. Pero eso también significa que, hasta este
# bloque, un fix real de extracción/OCR (Motor corregido) nunca podía
# llegar a la fila YA PERSISTIDA de un documento -- quedaba mostrando el
# estado viejo para siempre, sin ningún mecanismo canónico para
# reflejar la corrección. Este es exactamente el modo COMPLEMENTARIO
# (reemplazo explícito, nunca append) que faltaba -- reutiliza el MISMO
# pipeline OCR/extracción/asociación que `procesar_envio_mobile`, nunca
# un segundo camino.
#
# Fases explícitas (Hallazgo Codex -- diagnóstico de hasta dónde llegó
# un reproceso, aun sin transacción distribuida completa): cada una se
# persiste en `registro["reproceso_persistido"]` a medida que se
# alcanza, así que una interrupción entre fases deja rastro recuperable
# de exactamente qué se alcanzó a hacer.
FASE_PREPARADO = "PREPARADO"
FASE_PROCESADO_EN_MEMORIA = "PROCESADO_EN_MEMORIA"
FASE_DATASET_REEMPLAZADO = "DATASET_REEMPLAZADO"
FASE_DERIVADOS_REGENERADOS = "DERIVADOS_REGENERADOS"
FASE_COMPLETADO = "COMPLETADO"
# Estado del ENVÍO (`registro["estado"]`) cuando el dataset ya quedó con
# los datos nuevos pero los derivados (decisiones/bandeja) todavía no --
# nunca "ERROR": el documento en sí está bien: sólo falta que ESTE
# MISMO reproceso (reejecutado) o el reconciliador general
# (`revalidar_y_regenerar_reporte`, para el REPORTE/estado_operación --
# nunca para las decisiones de ESTE documento, ver más abajo) vuelvan a
# correr. Se agrega a `ESTADOS` -- ningún validador existente lo exigía
# antes (no hay una lista cerrada enforced), pero se documenta ahí
# igual, como el resto de los estados posibles.
ESTADO_DERIVADOS_PENDIENTES = "DATOS_REPROCESADOS_DERIVADOS_PENDIENTES"
# Bloque REPROCESO PERSISTIDO IDEMPOTENTE, Sección 4 (revisión Codex) --
# lock COMÚN por recurso, no uno propio por operación: `revalidacion_
# documental.py` YA usa exactamente este nombre (`bloqueo_sesion(ruta.
# parent, "revalidacion_dataset")`) en las 23 revalidaciones `_sin_ocr`
# que hacen lectura+modificación+reemplazo del MISMO
# `analisis_completo_guias.csv` -- reutilizado tal cual (nunca un lock
# nuevo) para que este reproceso quede mutuamente excluido con TODAS
# ellas, alcanzables tanto desde `revalidar_y_regenerar_reporte`
# (servidor_mobile.py, `reconciliar_estado_derivado.py`) como desde las
# llamadas que `aplicar_decision_obra` hace a esas mismas revalidaciones
# Y (ronda 6, microcorrección) desde sus propias 3 escrituras directas,
# que ahora TAMBIÉN adquieren este mismo lock -- ver el docstring de
# `reprocesar_envio_mobile_persistido` y `aplicacion_decisiones.py`.
#
# GAP CERRADO (ronda 6, microcorrección -- antes documentado como
# pendiente): `aplicacion_decisiones.aplicar_decision_obra` hacía 3
# escrituras DIRECTAS de fila (fuera de las revalidaciones `_sin_ocr`)
# bajo ÚNICAMENTE su propio lock ("aplicar_decision_obra") -- ahora
# TAMBIÉN adquiere "revalidacion_dataset" alrededor de cada una de esas
# 3 ventanas de lectura+modificación+reemplazo (liberándolo ANTES de
# llamar a los revalidadores `_sin_ocr` que ella misma invoca -- lock de
# archivo NO reentrante), sin tocar su lock EXTERIOR
# ("aplicar_decision_obra", que sigue protegiendo la transacción lógica
# completa de la feature, siempre por FUERA). GAP RESIDUAL, todavía
# documentado a propósito (evaluado, no corregido -- fuera del alcance
# de "reproceso persistido Mobile"): `reconciliar_estado_derivado`
# envuelve su respaldo/manifest en OTRO lock más
# ("reconciliacion_estado_derivado"), aunque sus escrituras de fila
# reales SÍ pasan por "revalidacion_dataset" igual que todos -- unificar
# ese tercer nombre también sería más consistente, pero no protege
# ninguna escritura directa desprotegida (a diferencia del gap que sí se
# cerró arriba), así que no era bloqueante.
NOMBRE_LOCK_DATASET_OPERACIONAL = "revalidacion_dataset"
# Journal separado del recurso cuyo guardado puede fallar (envio.json,
# Sección 2): un archivo propio, chico, junto al dataset -- vive DENTRO
# del mismo directorio que ya protege `NOMBRE_LOCK_DATASET_OPERACIONAL`.
# Guarda, por `identificador`, exactamente lo que un reproceso ya
# calculó (OCR/B1/asociación/decisiones nuevas) en el momento en que el
# dataset quedó reemplazado -- sobrevive aunque el guardado de
# `envio.json` que sigue falle, y permite que una reejecución posterior
# complete lo que falta SIN repetir OCR ni duplicar decisiones. Se borra
# la entrada de un `identificador` en cuanto ese reproceso completa
# TODAS sus fases -- nunca crece sin límite.
NOMBRE_JOURNAL_REPROCESO_PERSISTIDO = ".reproceso_persistido_journal.json"


def _ruta_journal_reproceso(dataset: Path) -> Path:
    return dataset.parent / NOMBRE_JOURNAL_REPROCESO_PERSISTIDO


def _leer_journal_reproceso(dataset: Path) -> dict[str, dict[str, object]]:
    try:
        contenido = json.loads(_ruta_journal_reproceso(dataset).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return contenido if isinstance(contenido, dict) else {}


def _escribir_entrada_journal_reproceso_sin_lock(
    dataset: Path, identificador: str, entrada: dict[str, object] | None,
) -> None:
    """`entrada=None` retira la entrada -- el reproceso de ese
    identificador ya completó todas sus fases, nada que reanudar.

    Microcorrección (Codex, ronda 7) -- variante "_sin_lock": lectura +
    modificación + reemplazo del journal COMPLETO, SIN adquirir ningún
    lock por su cuenta. Existe para el ÚNICO caller que ya sostiene
    `NOMBRE_LOCK_DATASET_OPERACIONAL` al llamarla (la escritura de la
    entrada nueva dentro de la fase DATASET_REEMPLAZADO, más abajo) --
    reutilizar el wrapper protegido ahí adentro reintentaría adquirir un
    lock de archivo NO reentrante que el propio caller ya tiene tomado,
    fallando en seco (`SesionOcupadaError` contra sí mismo). Cualquier
    otro caller debe usar `_escribir_entrada_journal_reproceso` (el
    wrapper protegido, abajo) -- nunca esta función directamente."""
    journal = _leer_journal_reproceso(dataset)
    if entrada is None:
        journal.pop(identificador, None)
    else:
        journal[identificador] = entrada
    escribir_json_atomico(_ruta_journal_reproceso(dataset), journal)


def _escribir_entrada_journal_reproceso(
    dataset: Path, identificador: str, entrada: dict[str, object] | None,
) -> None:
    """Wrapper PROTEGIDO de `_escribir_entrada_journal_reproceso_sin_lock`
    -- para todo caller que NO sostenga ya el lock común del dataset.

    Microcorrección (Codex, ronda 7 -- bloqueante): el journal es un
    archivo propio con su PROPIO patrón read-modify-write (lee el dict
    completo, modifica UNA clave, reescribe el dict completo) -- antes
    de esta corrección, sólo la escritura de la entrada NUEVA (dentro de
    la fase DATASET_REEMPLAZADO) corría bajo lock; las otras 3
    mutaciones (limpieza short-circuit cuando `envio.json` ya está
    COMPLETADO, limpieza de una entrada huérfana tras un fallo, y la
    limpieza final tras COMPLETADO) escribían el journal SIN ningún
    lock. Eso permitía exactamente la pérdida de actualización que
    reportó Codex: reproceso A lee el journal para borrar su propia
    entrada, reproceso B agrega/actualiza la SUYA mientras tanto, A
    escribe de vuelta su copia (ya obsoleta, sin la entrada de B) --
    la entrada de B desaparece en silencio. Ahora las 4 mutaciones usan
    el MISMO lock común (`NOMBRE_LOCK_DATASET_OPERACIONAL`,
    "revalidacion_dataset") que ya protege el dataset -- nunca un lock
    nuevo -- así que dos mutaciones concurrentes del journal (vengan de
    donde vengan) quedan serializadas exactamente igual que dos
    escrituras concurrentes del dataset: la segunda se entera con
    `SesionOcupadaError`, nunca pisa ni pierde en silencio la de la
    primera."""
    with bloqueo_sesion(dataset.parent, NOMBRE_LOCK_DATASET_OPERACIONAL):
        _escribir_entrada_journal_reproceso_sin_lock(dataset, identificador, entrada)


def _hash_fila(fila: dict[str, str]) -> str:
    return hashlib.sha256(repr(fila).encode("utf-8")).hexdigest()


def _diagnostico_reproceso_persistido(
    *, fase: str, estado: str, error: Exception | None = None,
) -> dict[str, object]:
    diagnostico: dict[str, object] = {
        "fase": fase, "estado": estado,
        "intentado_en": datetime.now(timezone.utc).isoformat(),
    }
    if error is not None:
        diagnostico["error"] = f"{type(error).__name__}: {error}"
    return diagnostico


def reprocesar_envio_mobile_persistido(
    repositorio: RepositorioEnviosMobile, envio_id: str, *,
    dataset: Path, carpeta_catalogos: str | Path | None = None,
    orquestador_ia: object = None,
) -> dict:
    """Wrapper PROTEGIDO de `_reprocesar_envio_mobile_persistido_impl` --
    adquiere el lock POR ENVÍO (`mobile_<envio_id>`, misma convención que
    `procesar_envio_mobile`/`RepositorioEnviosMobile.recibir`) para TODA
    la llamada, incluidas fases OCR/B1 -- Bloque CONSISTENCIA
    OPERACIONAL: dos reprocesos del MISMO envío (o un reproceso y un
    `procesar_envio_mobile`/`revalidar_asociacion_mobile_sin_ocr` sobre
    ese mismo envío) quedan serializados estructuralmente por este lock,
    ANTES incluso de llegar al dataset -- el segundo intento recibe
    `SesionOcupadaError` de inmediato (tratado como cualquier otro fallo
    en fase PREPARADO: nunca toca nada). Reprocesos de envíos DISTINTOS
    usan locks distintos (`envio_id` distinto) -- corren en paralelo sin
    ninguna contención entre sí."""
    with bloqueo_sesion(
        repositorio.raiz, f"mobile_{envio_id}",
        tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
    ):
        return _reprocesar_envio_mobile_persistido_impl(
            repositorio, envio_id, dataset=dataset,
            carpeta_catalogos=carpeta_catalogos, orquestador_ia=orquestador_ia,
        )


def _reprocesar_envio_mobile_persistido_impl(
    repositorio: RepositorioEnviosMobile, envio_id: str, *,
    dataset: Path, carpeta_catalogos: str | Path | None = None,
    orquestador_ia: object = None,
) -> dict:
    """Implementación real -- sólo se llama desde el wrapper protegido de
    arriba, que ya sostiene el lock por envío; nunca directamente (evita
    readquirir un lock no reentrante).

    Reprocesa un envío Mobile YA PERSISTIDO y SUSTITUYE su propia fila
    existente en `dataset` -- nunca agrega, nunca decide entre varias.

    La fila se identifica EXCLUSIVAMENTE por el identificador
    persistente del documento (`archivo`, el mismo campo/valor que ya
    usa el guard anti-duplicado de `procesar_envio_mobile`):

    - Ninguna fila con ese `archivo`: se abstiene (`ErrorEnvioMobile`)
      ANTES de tocar nada -- ni siquiera actualiza el `estado` del
      envío. Nunca hace un append silencioso; para eso ya existe
      `procesar_envio_mobile`.
    - Más de una fila con ese `archivo`: aborta (`ErrorEnvioMobile`) --
      es una anomalía del dataset que este modo nunca decide por su
      cuenta cuál conservar.
    - Exactamente una: se reemplaza en el lugar, vía
      `_escribir_filas_completas` (el mismo reescritor atómico completo
      -- temp file + fsync + os.replace -- que ya usan todas las
      revalidaciones `_sin_ocr` de `revalidacion_documental`; nunca un
      segundo escritor de CSV). El número total de filas del dataset se
      preserva siempre.

    Bloque REPROCESO PERSISTIDO IDEMPOTENTE (Hallazgo Codex) -- un
    reproceso fallido NUNCA degrada un envío previamente válido:

    - Fallo ANTES de reemplazar el dataset (lectura del dataset, OCR/B1,
      asociación, o la validación de concurrencia justo antes de
      escribir): el envío se RESTAURA tal cual estaba (mismo
      `estado`/`datos_ocr`/`resultado_asociacion`/etc. capturados al
      inicio) -- nunca queda en `ERROR` genérico ni pierde datos válidos
      de un procesamiento anterior. El intento fallido se registra
      aparte, en `registro["reproceso_persistido"]`
      (`{fase, estado="FALLIDO", error, intentado_en}`), nunca mezclado
      con los campos que describen el documento en sí.
    - Fallo DESPUÉS de reemplazar el dataset (regenerar decisiones/
      artefacto): el reemplazo NUNCA se revierte -- el dataset y
      `datos_ocr`/`resultado_asociacion` del envío quedan con los datos
      NUEVOS del reproceso. `estado` pasa a `ESTADO_DERIVADOS_
      PENDIENTES` (nunca "ERROR" -- el documento está bien, sólo los
      derivados quedaron desactualizados), diagnosticable en
      `reproceso_persistido`.

    Bloque REPROCESO PERSISTIDO IDEMPOTENTE, 5ta ronda (Hallazgo Codex)
    -- journal separado del recurso que puede fallar:

    1) Ventana entre `os.replace` del dataset y el checkpoint de
       `envio.json`: NUNCA se promete atomicidad imposible entre dos
       archivos independientes -- en vez de eso, DENTRO del mismo lock,
       se escribe PRIMERO una entrada de journal
       (`NOMBRE_JOURNAL_REPROCESO_PERSISTIDO`, un archivo propio,
       escritura atómica aparte) con TODO lo que este reproceso ya
       calculó -- `datos_ocr`/`resultado_asociacion`/`decisiones_nuevas`/
       la huella de la fila que está por escribirse -- y SÓLO DESPUÉS se
       reemplaza el dataset (Microcorrección, ronda 6: antes era al
       revés). Si el proceso se interrumpe justo ahí (o el guardado de
       `envio.json` que sigue falla), al REEJECUTAR, la fase PREPARADO
       relee el dataset, ve que la fila YA tiene la huella que el
       journal registró, y SALTA directo a reconciliar `envio.json`
       (autosanando cualquier checkpoint atrasado) y a completar
       `DERIVADOS_REGENERADOS` -- nunca repite OCR, nunca degrada, nunca
       duplica. Ninguno de los dos escritores (journal, dataset) es
       atómico ENTRE SÍ -- cada uno SÍ lo es individualmente (temp file
       + fsync + os.replace / `escribir_json_atomico`), así que una
       excepción en cualquiera de los dos dejaría su propio archivo
       exactamente como estaba, nunca a medio escribir. Por eso el orden
       (journal primero) hace que un fallo del journal implique, con
       certeza, que el dataset TAMPOCO cambió -- pero el `except` que
       envuelve todo esto NUNCA confía ciegamente en ese orden: relee el
       dataset y compara la huella de la fila ya persistida contra la
       que este intento quería escribir (evidencia verificable del
       propio dataset) antes de decidir si el fallo fue "antes" o
       "después" del reemplazo real.
    2) Fallo AL GUARDAR `envio.json` justo después del reemplazo: queda
       en su propio `try/except` explícito -- si el dataset ya cambió
       (verificado por huella, no asumido), JAMÁS se trata como "fallo
       antes de reemplazo" ni se restaura `estado_previo` encima de los
       datos nuevos (el journal, ya escrito antes que el dataset, es la
       evidencia que sobrevive). Se relanza como `ErrorEnvioMobile` con
       el mensaje exacto de qué pasó y qué hacer (reintentar este mismo
       reproceso). Simétricamente, el checkpoint final de `COMPLETADO`
       se persiste ANTES de borrar la entrada del journal -- nunca al
       revés (Microcorrección, ronda 6): si esa persistencia fallara con
       el journal ya borrado, una reejecución no tendría cómo saber que
       ya se había completado y repetiría OCR/B1 sin necesidad. Con el
       orden correcto, si sólo la LIMPIEZA posterior del journal falla
       (best-effort, nunca crítico), una reejecución reconoce -- antes
       de tocar nada -- que `envio.json` YA muestra `COMPLETADO` para
       esa misma huella de fila, y se limita a reintentar la limpieza,
       sin reprocesar absolutamente nada.
    3) Decisiones nuevas después de un fallo de artefacto:
       `decisiones_nuevas` (incluida la de origen, `detectar_decision_
       origen_no_confirmado`) se calcula ANTES de reemplazar el dataset
       y se journaliza junto con lo demás -- una reejecución que
       reanuda desde el journal la vuelve a tener completa, sin
       recalcular nada y sin duplicar (el merge por `decision_id`
       determinista de `regenerar_decisiones_persistidas` ya es
       idempotente, incluso si la fase de derivados se reintenta más de
       una vez). Nunca se afirma que `revalidar_y_regenerar_reporte`
       reconstruye estas decisiones por sí solo -- ese reconciliador
       general reconstruye REPORTE/`estado_operación` a partir del
       dataset ya correcto, no las decisiones de un OCR que nunca llegó
       a persistirse en ningún lado más que este journal.

    Idempotente por diseño: sin cambios reales en el documento/Motor
    entre corridas, dos reprocesos producen la MISMA fila -- una
    segunda corrida no introduce ninguna diferencia nueva en el
    dataset ni en el ledger, y si la corrida anterior se quedó en
    `ESTADO_DERIVADOS_PENDIENTES` (con o sin journal) o incluso ya
    `COMPLETADO` con sólo la limpieza del journal pendiente, una
    reejecución completa exactamente lo que faltaba -- nunca más.

    Concurrencia (Sección 4, revisión Codex -- lock COMÚN por recurso,
    ronda 6: bloqueante, ya cerrado): la lectura + validación de
    coincidencia + reemplazo del dataset, Y el journal que se escribe
    junto, corren bajo `bloqueo_sesion` con
    `NOMBRE_LOCK_DATASET_OPERACIONAL` -- el MISMO nombre que ya usan las
    23 revalidaciones `_sin_ocr` de `revalidacion_documental.py` para
    esta misma operación (lectura+modificación+reemplazo del mismo
    `analisis_completo_guias.csv`), alcanzables desde
    `revalidar_y_regenerar_reporte` (servidor_mobile.py,
    `reconciliar_estado_derivado.py`) y, desde la ronda 6, TAMBIÉN desde
    las 3 escrituras DIRECTAS de `aplicar_decision_obra`
    (`aplicacion_decisiones.py`) -- que ahora adquieren este mismo lock
    común alrededor de cada una de sus 3 ventanas de
    lectura+modificación+reemplazo directo, liberándolo ANTES de llamar
    a los revalidadores `_sin_ocr` que ella misma invoca (que lo
    adquieren por su cuenta -- lock de archivo NO reentrante). Su lock
    EXTERIOR ("aplicar_decision_obra", una transacción lógica más amplia
    que sólo esa feature necesita) no cambió -- sigue siempre por FUERA;
    "revalidacion_dataset" siempre por DENTRO, en ventanas acotadas;
    ningún caller conocido adquiere ese orden al revés. `SesionOcupadaError`
    se trata igual que cualquier otro fallo antes del reemplazo (fase
    `DATASET_REEMPLAZADO`, el envío se restaura, verificado por huella
    igual que cualquier otro fallo de esa fase -- ver punto 1).

    Nunca conoce ninguna guía/cliente/envío concreto -- opera sobre
    CUALQUIER `envio_id` ya persistido que se le pida."""
    registro = repositorio.cargar(envio_id)
    if es_evidencia_firmada(registro):
        # Bloque MOBILE CONTRATO V2 -- una evidencia firmada nunca se
        # reprocesa como guía (no tiene fila propia en el dataset).
        raise ErrorEnvioMobile("una EVIDENCIA_FIRMADA no se reprocesa con OCR")
    identificador = f"mobile/{envio_id}/{registro['foto_original']}"

    # `bloqueo_sesion`/`escribir_json_atomico` ya se importan a nivel de
    # módulo arriba. `_escribir_filas_completas`/`_leer_filas` sí
    # requieren import perezoso -- evita un ciclo de import a nivel de
    # módulo (`revalidacion_documental` ya importa `RepositorioEnviosMobile`
    # de este mismo archivo).
    #
    # DEUDA MODERADA, documentada a propósito (Sección 6 -- evaluada, no
    # corregida en este bloque): importar un helper "privado" (guión
    # bajo) de otro módulo YA es un patrón existente en el codebase
    # (`aplicacion_decisiones.py` hace exactamente esto mismo). Moverlos
    # a un módulo de almacenamiento compartido (p. ej.
    # `almacenamiento_portable.py`, hoy sin ninguna dependencia interna
    # propia) no es un cambio chico: ambos validan contra `COLUMNAS`
    # (definido en `procesamiento_masivo.py`, con todo el árbol de
    # OCR/extracción detrás) -- moverlos ahí invertiría la arquitectura
    # (un módulo de almacenamiento genérico pasaría a depender del
    # pipeline de procesamiento completo). Se deja así, reusando el
    # patrón ya establecido, en vez de ampliar este diff con un
    # refactor de arquitectura no pedido.
    from atlas_core.revalidacion_documental import _escribir_filas_completas, _leer_filas

    def _validar_coincidencia_unica(filas: list[dict[str, str]]) -> int:
        coincidencias = [indice for indice, fila in enumerate(filas) if fila.get("archivo", "") == identificador]
        if not coincidencias:
            raise ErrorEnvioMobile(
                f"No existe ninguna fila con archivo={identificador!r} en el dataset -- "
                "este modo nunca agrega una fila nueva (usar procesar_envio_mobile para eso)."
            )
        if len(coincidencias) > 1:
            raise ErrorEnvioMobile(
                f"Existen {len(coincidencias)} filas con archivo={identificador!r} en el dataset -- "
                "anomalía preexistente; este modo nunca decide cuál reemplazar."
            )
        return coincidencias[0]

    # FASE PREPARADO -- validación previa, SIN lock (no hay nada que
    # proteger todavía: sólo lectura, y se vuelve a validar bajo lock
    # justo antes de escribir). Ante 0/2+ coincidencias se aborta ANTES
    # de tocar el envío -- ni `estado` ni ningún otro campo cambian, ni
    # siquiera se registra un diagnóstico de reproceso (esa es una
    # precondición inválida, no un intento fallido).
    try:
        filas = _leer_filas(dataset)
    except ValueError as error:
        raise ErrorEnvioMobile(f"El dataset tiene un esquema incompatible: {error}") from error
    indice_fila = _validar_coincidencia_unica(filas)
    from atlas_core.destino_operacional import identidades_destino_confirmado, tiene_destino_confirmado
    if tiene_destino_confirmado(filas[indice_fila], identidades_destino_confirmado(dataset.parent / "decisiones_aplicadas.json")):
        raise ErrorEnvioMobile("Documento con destino operacional confirmado; reproceso detenido para conservarlo.")
    # El resto del dataset (todas las filas MENOS la que se va a
    # reemplazar) es el mismo "historial" que vería un documento nuevo
    # -- asociación/B1 evalúan este documento contra sus HERMANOS reales
    # (p. ej. otra guía del mismo transporte), nunca contra su propia
    # fila anterior, que sería un autoemparejamiento sin evidencia real.
    otras_filas = [fila for indice, fila in enumerate(filas) if indice != indice_fila]
    hash_fila_actual = _hash_fila(filas[indice_fila])
    entrada_journal = _leer_journal_reproceso(dataset).get(identificador)
    reanudar_desde_journal = (
        isinstance(entrada_journal, dict) and entrada_journal.get("fila_hash") == hash_fila_actual
    )

    # Microcorrección (Codex, Problema B) -- si `envio.json` YA muestra
    # `COMPLETADO` para esta misma huella de fila (el checkpoint final SÍ
    # se persistió la vez anterior) pero el journal todavía tiene una
    # entrada vigente, lo único que pudo fallar fue la limpieza posterior
    # (best-effort, ver el final de la función) -- no hay absolutamente
    # nada que reprocesar: ni OCR, ni dataset, ni derivados. Se reintenta
    # ÚNICAMENTE esa limpieza y se retorna tal cual, sin tocar nada más.
    diagnostico_previo = registro.get("reproceso_persistido") or {}
    if (
        reanudar_desde_journal
        and diagnostico_previo.get("fase") == FASE_COMPLETADO
        and diagnostico_previo.get("estado") == "COMPLETADO"
    ):
        try:
            _escribir_entrada_journal_reproceso(dataset, identificador, None)
        except Exception:
            pass
        return registro

    # Captura del estado previo relevante -- si el reproceso falla antes
    # de reemplazar el dataset, se restaura EXACTAMENTE así, nunca
    # degradado a un "ERROR" que perdería lo que el envío ya tenía de
    # válido. Se captura DESPUÉS de una posible reconciliación por
    # journal (más abajo) para que, si el checkpoint de `envio.json`
    # venía atrasado respecto de un reemplazo previo ya exitoso, la
    # línea de base a restaurar sea la real -- nunca una más vieja que
    # el propio dataset.
    def _estado_previo_actual() -> dict[str, object]:
        return {
            campo: registro.get(campo) for campo in (
                "estado", "datos_ocr", "resultado_asociacion", "atlas_ia",
                "problema_captura", "archivo_dataset", "procesado_en", "error",
            )
        }

    if reanudar_desde_journal:
        # Hallazgo Codex #1/#3 -- el dataset YA refleja exactamente lo
        # que un intento anterior calculó (misma huella de fila); nunca
        # hace falta repetir OCR/B1/asociación ni recalcular
        # `decisiones_nuevas` -- se reutilizan tal cual desde el
        # journal, y `envio.json` se reconcilia ANTES de seguir (nunca
        # queda mostrando una fase más vieja que la realidad).
        datos = dict(entrada_journal["datos_ocr"])
        asociacion = dict(entrada_journal["resultado_asociacion"])
        resumen_ia = dict(entrada_journal["atlas_ia"])
        captura_ilegible = bool(entrada_journal["problema_captura"])
        decisiones_nuevas: list[dict[str, object]] = list(entrada_journal.get("decisiones_nuevas", []))
        registro.update({
            "datos_ocr": datos, "resultado_asociacion": asociacion,
            "atlas_ia": resumen_ia, "problema_captura": captura_ilegible,
            "archivo_dataset": identificador,
            "procesado_en": str(entrada_journal.get("reemplazado_en") or datetime.now(timezone.utc).isoformat()),
            "error": "",
        })
        registro["reproceso_persistido"] = _diagnostico_reproceso_persistido(
            fase=FASE_DATASET_REEMPLAZADO, estado="REANUDADO_DESDE_JOURNAL",
        )
        repositorio.guardar(envio_id, registro)
        estado_previo = _estado_previo_actual()
    else:
        estado_previo = _estado_previo_actual()
        registro["estado"] = "PROCESANDO"
        registro["reproceso_persistido"] = _diagnostico_reproceso_persistido(
            fase=FASE_PREPARADO, estado="EN_PROGRESO",
        )
        repositorio.guardar(envio_id, registro)

        # FASE PROCESADO_EN_MEMORIA -- OCR/B1/asociación, todavía sin
        # tocar el dataset. `decisiones_nuevas` se completa ACÁ (incluida
        # la de origen) para que el journal, más abajo, ya la tenga
        # entera (Hallazgo Codex #3). Un fallo acá se restaura tal cual
        # (Sección 1).
        try:
            imagen = repositorio.raiz / envio_id / registro["foto_original"]
            decisiones_nuevas = []
            argumentos: dict[str, object] = {"proveedor": crear_proveedor_ocr()}
            if carpeta_catalogos is not None:
                argumentos["carpeta_catalogos"] = carpeta_catalogos
                argumentos["recolector_decisiones"] = decisiones_nuevas.extend
            planta_informada = str(registro.get("planta_origen_informada", "")).strip()
            if planta_informada:
                argumentos["planta_origen_informada"] = planta_informada
            argumentos.update(_argumentos_traza_ocr_mobile(dataset, identificador))
            datos = dict(procesar_archivo(imagen, **argumentos))
            _identidad_canonica_mobile(decisiones_nuevas, imagen, identificador)
            anotar_fecha_recepcion(datos, registro.get("recibido_en"))

            datos, resumen_ia = escalar_resultado_ia_en_memoria(
                datos, otras_filas, orquestador_ia=orquestador_ia, carpeta_catalogos=carpeta_catalogos,
            )
            asociacion = asociar_documento(datos, otras_filas, fila_documento=filas[indice_fila])
            captura_ilegible = _captura_ilegible(datos)

            fila_reemplazo = {columna: str(datos.get(columna, "")) for columna in COLUMNAS}
            fila_reemplazo.update(
                archivo=identificador,
                estado_procesamiento=str(datos.get("estado_procesamiento") or "OK"),
                error="",
            )

            if carpeta_catalogos is not None:
                # Mismo bloque M2-D que `procesar_envio_mobile` -- se
                # calcula ACÁ (antes del reemplazo) para que quede
                # journalizado junto con el resto, no perdido si
                # `generar_artefacto` falla después.
                from atlas_core.catalogo_plantas import CatalogoPlantas
                from atlas_core.decisiones_pendientes import detectar_decision_origen_no_confirmado

                try:
                    plantas_catalogo = CatalogoPlantas(Path(carpeta_catalogos) / "plantas.json").listar()
                except (OSError, ValueError):
                    plantas_catalogo = []
                decision_origen = detectar_decision_origen_no_confirmado(
                    archivo=str(datos.get("archivo") or identificador), fila=datos, plantas=plantas_catalogo,
                )
                if decision_origen is not None:
                    decisiones_nuevas.append(decision_origen)
        except Exception as error:
            registro.update(estado_previo)
            registro["reproceso_persistido"] = _diagnostico_reproceso_persistido(
                fase=FASE_PROCESADO_EN_MEMORIA, estado="FALLIDO", error=error,
            )
            repositorio.guardar(envio_id, registro)
            return registro

        registro["reproceso_persistido"] = _diagnostico_reproceso_persistido(
            fase=FASE_PROCESADO_EN_MEMORIA, estado="EN_PROGRESO",
        )
        repositorio.guardar(envio_id, registro)

        # FASE DATASET_REEMPLAZADO -- lectura + validación de coincidencia
        # + reemplazo + journal, TODO bajo el mismo lock COMÚN (Sección
        # 4): se relee el dataset FRESCO (nunca la copia de la fase
        # PREPARADO, que puede haber quedado obsoleta si otro escritor
        # tocó el archivo mientras corría OCR/B1) y se revalida la
        # coincidencia única antes de escribir. Un fallo acá (incluida
        # `SesionOcupadaError` por contención real) TAMPOCO tocó el
        # dataset todavía -- se restaura igual que en la fase anterior.
        try:
            with bloqueo_sesion(dataset.parent, NOMBRE_LOCK_DATASET_OPERACIONAL):
                filas_frescas = _leer_filas(dataset)
                indice_fresco = _validar_coincidencia_unica(filas_frescas)
                if tiene_destino_confirmado(filas_frescas[indice_fresco], identidades_destino_confirmado(dataset.parent / "decisiones_aplicadas.json")):
                    raise ErrorEnvioMobile("Destino confirmado durante el reproceso; documento conservado.")
                # Microcorrección (Codex, Problema A) -- el journal se
                # escribe PRIMERO, con el dataset TODAVÍA sin tocar: si
                # esta escritura falla, el dataset ni se tocó -- sigue
                # siendo correcto restaurar `estado_previo` más abajo. Si
                # el journal SÍ queda escrito pero el reemplazo del
                # dataset que sigue falla, la MISMA garantía de
                # atomicidad (temp file + fsync + os.replace, ambos
                # escritores) dice que el dataset TAMPOCO cambió -- la
                # entrada del journal queda huérfana (inofensiva: no
                # coincidirá con ninguna huella real hasta que un
                # reproceso futuro la sobrescriba o hasta que el `except`
                # de abajo la limpie). Nunca se promete atomicidad ENTRE
                # los dos archivos -- por eso el `except` de abajo NUNCA
                # confía ciegamente en este orden: relee el dataset y
                # verifica por huella.
                #
                # Microcorrección (Codex, ronda 7) -- variante `_sin_lock`
                # acá: ya estamos DENTRO del `with bloqueo_sesion(...)` de
                # arriba (mismo lock común) -- usar el wrapper protegido
                # reintentaría adquirirlo, fallando en seco contra sí
                # mismo (lock no reentrante).
                _escribir_entrada_journal_reproceso_sin_lock(dataset, identificador, {
                    "envio_id": envio_id,
                    "reemplazado_en": datetime.now(timezone.utc).isoformat(),
                    "fila_hash": _hash_fila(fila_reemplazo),
                    "datos_ocr": datos, "resultado_asociacion": asociacion,
                    "atlas_ia": resumen_ia, "problema_captura": captura_ilegible,
                    "decisiones_nuevas": decisiones_nuevas,
                })
                filas_frescas[indice_fresco] = fila_reemplazo
                _escribir_filas_completas(dataset, filas_frescas)
        except Exception as error:
            # Microcorrección (Codex, Problema A) -- verificación por
            # EVIDENCIA, no por confianza ciega en el orden de arriba: se
            # relee el dataset (fuera del lock -- cualquier escritor real
            # concurrente es atómico, así que esta lectura ve la fila
            # completa vieja o completa nueva, nunca a medio escribir) y
            # se compara la huella de la fila ya persistida contra la que
            # este intento quería escribir. Si coinciden, el reemplazo SÍ
            # aterrizó (el fallo fue en otra cosa, típicamente el
            # journal) -- jamás se trata como "antes del reemplazo" ni se
            # restaura `estado_previo` encima de datos ya nuevos.
            try:
                filas_verificacion = _leer_filas(dataset)
                indice_verificacion = next(
                    (i for i, f in enumerate(filas_verificacion) if f.get("archivo", "") == identificador), None,
                )
                dataset_ya_reemplazado = (
                    indice_verificacion is not None
                    and _hash_fila(filas_verificacion[indice_verificacion]) == _hash_fila(fila_reemplazo)
                )
            except Exception:
                dataset_ya_reemplazado = False

            if dataset_ya_reemplazado:
                registro.update({
                    "datos_ocr": datos, "resultado_asociacion": asociacion,
                    "atlas_ia": resumen_ia, "problema_captura": captura_ilegible,
                    "archivo_dataset": identificador,
                    "procesado_en": datetime.now(timezone.utc).isoformat(), "error": "",
                })
                registro["reproceso_persistido"] = _diagnostico_reproceso_persistido(
                    fase=FASE_DATASET_REEMPLAZADO, estado="FALLIDO_JOURNAL", error=error,
                )
                try:
                    repositorio.guardar(envio_id, registro)
                except Exception:
                    pass  # el dataset ya es la evidencia recuperable -- ver el mensaje de abajo
                raise ErrorEnvioMobile(
                    f"El dataset ya se reemplazó correctamente para {identificador!r}, pero no se "
                    f"pudo registrar el journal ({type(error).__name__}: {error}). Sin journal, una "
                    "reejecución no podrá saltar OCR -- pero SÍ revalidará la coincidencia contra el "
                    "dataset ya correcto y volverá a journalizar; reintentar este mismo reproceso."
                ) from error

            # El dataset NO llegó a cambiar (verificado releyéndolo) --
            # cualquier entrada de journal que haya alcanzado a
            # escribirse antes de este fallo (journal OK, pero el
            # reemplazo del dataset después falló) queda huérfana: se
            # limpia en un mejor esfuerzo, nunca crítico.
            try:
                _escribir_entrada_journal_reproceso(dataset, identificador, None)
            except Exception:
                pass
            registro.update(estado_previo)
            registro["reproceso_persistido"] = _diagnostico_reproceso_persistido(
                fase=FASE_DATASET_REEMPLAZADO, estado="FALLIDO", error=error,
            )
            repositorio.guardar(envio_id, registro)
            return registro

        # A partir de acá el dataset YA tiene los datos nuevos, y el
        # journal YA los conserva -- nunca se revierte, pase lo que pase
        # con el guardado de abajo o con los derivados (Sección 2).
        registro.update({
            "datos_ocr": datos, "resultado_asociacion": asociacion,
            "atlas_ia": resumen_ia, "problema_captura": captura_ilegible,
            "archivo_dataset": identificador,
            "procesado_en": datetime.now(timezone.utc).isoformat(), "error": "",
        })
        registro["reproceso_persistido"] = _diagnostico_reproceso_persistido(
            fase=FASE_DATASET_REEMPLAZADO, estado="EN_PROGRESO",
        )
        # Hallazgo Codex #2 -- manejo EXPLÍCITO de este guardado
        # específico: si FALLA, el dataset ya cambió -- jamás se trata
        # como "antes de reemplazo", jamás se restaura `estado_previo`
        # encima de los datos nuevos. El journal (ya escrito arriba) es
        # la evidencia que sobrevive; se relanza un error claro con qué
        # hacer, en vez de dejar una excepción críptica sin contexto.
        try:
            repositorio.guardar(envio_id, registro)
        except Exception as error:
            raise ErrorEnvioMobile(
                f"El dataset ya se reemplazó correctamente para {identificador!r}, pero no se "
                f"pudo actualizar el registro del envío ({type(error).__name__}: {error}). El "
                f"journal ({_ruta_journal_reproceso(dataset)}) conserva el estado completo -- "
                "reintentar este mismo reproceso para converger; nunca tratar esto como si nada "
                "hubiera cambiado."
            ) from error

    # FASE DERIVADOS_REGENERADOS -- decisiones/asociación (mismo bloque
    # M2-D que `procesar_envio_mobile`, nunca un segundo camino), ya sea
    # que vengamos de un reproceso fresco o de reanudar desde el journal.
    # Un fallo acá NUNCA marca el documento como fallo total (Sección 2):
    # los datos nuevos ya persistidos arriba se conservan tal cual, sólo
    # el `estado` pasa a `ESTADO_DERIVADOS_PENDIENTES` -- Y el journal
    # NO se borra, así que una reejecución posterior retoma exactamente
    # acá, sin repetir OCR ni duplicar decisiones (Hallazgo Codex #3).
    try:
        if carpeta_catalogos is not None:
            # Bloque CONSISTENCIA OPERACIONAL -- misma disciplina que
            # `procesar_envio_mobile`: leer `previas` + fusionar +
            # publicar es UNA sección crítica bajo
            # `NOMBRE_LOCK_DECISIONES_PENDIENTES`, nunca una lectura
            # suelta antes del lock.
            ruta_artefacto = Path(dataset).parent / "decisiones_pendientes.json"
            with bloqueo_sesion(ruta_artefacto.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
                previas: list[dict[str, object]] = []
                try:
                    previas = list(json.loads(ruta_artefacto.read_text(encoding="utf-8")).get("decisiones", []))
                except (OSError, json.JSONDecodeError):
                    pass
                decisiones_reconciliadas = regenerar_decisiones_persistidas(
                    decisiones=previas + decisiones_nuevas,
                    carpeta_catalogos=carpeta_catalogos,
                    ruta_dataset=dataset,
                )
                _generar_artefacto_sin_lock(
                    ruta_dataset=dataset, carpeta_catalogos=carpeta_catalogos,
                    decisiones=decisiones_reconciliadas, ruta_salida=ruta_artefacto,
                )
    except Exception as error:
        registro["estado"] = ESTADO_DERIVADOS_PENDIENTES
        registro["reproceso_persistido"] = _diagnostico_reproceso_persistido(
            fase=FASE_DERIVADOS_REGENERADOS, estado="FALLIDO", error=error,
        )
        repositorio.guardar(envio_id, registro)
        return registro

    estado_final = _estado_final_mobile(datos, asociacion, captura_ilegible)
    registro["estado"] = estado_final
    registro["reproceso_persistido"] = _diagnostico_reproceso_persistido(
        fase=FASE_COMPLETADO, estado="COMPLETADO",
    )
    # Microcorrección (Codex, Problema B) -- el checkpoint final se
    # persiste PRIMERO; el journal recién se borra DESPUÉS de que
    # `envio.json` YA muestra COMPLETADO en disco (antes era al revés).
    # Si este guardado fallara con el journal ya borrado, una
    # reejecución no tendría forma de saber que ya se completó y
    # repetiría OCR/B1 sin necesidad -- con el orden correcto, el
    # journal sigue vigente y una reejecución reanuda desde ahí (nunca
    # repite OCR, sólo vuelve a regenerar derivados -- ya idempotente --
    # y reintenta este mismo checkpoint).
    try:
        repositorio.guardar(envio_id, registro)
    except Exception as error:
        raise ErrorEnvioMobile(
            f"El dataset y los derivados ya se regeneraron correctamente para {identificador!r}, "
            f"pero no se pudo persistir el checkpoint final del envío "
            f"({type(error).__name__}: {error}). El journal ({_ruta_journal_reproceso(dataset)}) "
            "sigue vigente -- reintentar este mismo reproceso: reanudará sin repetir OCR ni "
            "duplicar decisiones, y sólo entonces se limpiará."
        ) from error

    # Sólo AHORA, con COMPLETADO ya durable, se limpia el journal --
    # best-effort: si ESTA limpieza fallara, una reejecución posterior
    # reconoce (más arriba, antes de la fase PREPARADO) que el envío ya
    # está COMPLETADO con esa misma huella y sólo reintenta la limpieza,
    # sin reprocesar nada.
    try:
        _escribir_entrada_journal_reproceso(dataset, identificador, None)
    except Exception:
        pass

    return registro


def _promover_relectura_de_reenvio(
    datos: Mapping[str, object], asociacion: Mapping[str, object], *,
    identificador: str, envio_id: str, imagen_sha256: str,
    dataset: Path, carpeta_catalogos: str | Path | None,
) -> dict[str, object] | None:
    """Caso real 475498 (envío e79c617e): un reenvío Mobile de una guía YA
    registrada mejora esa MISMA fila sólo si la política de relectura de
    Desktop lo autoriza (`_evaluar_relectura` + `_relectura_mejor` ->
    `_promover_relectura`: identidad compatible, nunca evidencia peor, al
    menos una duda resuelta y ninguna nueva; campos con decisión humana y
    valores válidos no leídos se conservan). Nunca agrega una fila.

    Devuelve None si no aplica (no es reenvío, cero o varias filas de la
    guía, o la fila es la del propio envío); si no, el resultado de la
    evaluación (`promovida`, `motivo`, `cambios`), ya registrado en el
    historial de relecturas del documento canónico."""
    from atlas_core.evidencia_documental import (
        RELECTURA_PROMOVIDA, RELECTURA_RECHAZADA, registrar_relectura,
    )
    from atlas_core.procesamiento_masivo import _evaluar_relectura, _promover_relectura, _relectura_mejor

    if asociacion.get("documento_ya_existe") is not True or not dataset.is_file():
        return None
    guia = str(datos.get("numero_guia", "")).strip()
    filas = _filas_dataset(dataset)
    vigentes = [f for f in filas if str(f.get("numero_guia", "")).strip() == guia]
    if len(vigentes) != 1 or vigentes[0].get("archivo") == identificador:
        return None
    vigente = vigentes[0]
    archivo = str(vigente.get("archivo", ""))
    fila_nueva = {columna: str(datos.get(columna, "")) for columna in COLUMNAS}
    fila_nueva.update(archivo=archivo, estado_procesamiento=str(datos.get("estado_procesamiento") or "OK"), error="")
    identidades = {
        (str(f.get("numero_guia", "")).strip(), str(f.get("numero_transporte", "")).strip()) for f in filas
    }
    motivo = _evaluar_relectura(vigente, fila_nueva, identidades_existentes=identidades)
    # Un reenvío no es una relectura pedida: además de no perder nada, debe
    # resolver dudas sin agregar ninguna (misma política, `_relectura_mejor`)
    # -- una foto igual o peor nunca toca una fila ya buena.
    if not motivo and not _relectura_mejor(vigente, fila_nueva):
        motivo = "SIN_MEJORA"
    cambios: dict[str, list[str]] = {}
    conservados: dict[str, str] = {}
    if not motivo:
        cambios = _promover_relectura(dataset, archivo=archivo, fila_nueva=fila_nueva, conservados=conservados)
        if carpeta_catalogos is not None:
            _regenerar_decisiones_de_documento(dataset, archivo=archivo, carpeta_catalogos=carpeta_catalogos)
    registrar_relectura(
        dataset.parent.parent.parent, archivo=archivo, lote=f"mobile/{envio_id}", sha256=imagen_sha256,
        resultado=RELECTURA_RECHAZADA if motivo else RELECTURA_PROMOVIDA, motivo=motivo,
        anterior={c: str(vigente.get(c, "")) for c in ("numero_guia", "numero_transporte")},
        detalle={"origen": "MOBILE", "envio_id": envio_id, "evidencia": identificador,
                 "cambios": cambios, "conservados": conservados},
    )
    return {"archivo_canonico": archivo, "promovida": not motivo, "motivo": motivo, "cambios": cambios}


def _regenerar_decisiones_de_documento(dataset: Path, *, archivo: str, carpeta_catalogos: str | Path) -> None:
    """Tras una relectura promovida, las tarjetas de ESE documento se
    regeneran desde la fila corregida (mismo mecanismo canónico que la
    segunda pasada universal); las demás se conservan intactas."""
    from atlas_core.decisiones_pendientes import detectar_decisiones_documento
    from atlas_core.procesamiento_masivo import _datos_sinteticos_desde_fila

    fila = next((f for f in _filas_dataset(dataset) if f.get("archivo") == archivo), None)
    if fila is None:
        return
    with alcance_guias(dataset, {str(fila.get('numero_guia') or '').strip()} - {''}):
        ruta_artefacto = dataset.parent / "decisiones_pendientes.json"
        with bloqueo_sesion(ruta_artefacto.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
            try:
                previas = list(json.loads(ruta_artefacto.read_text(encoding="utf-8")).get("decisiones", []))
            except (OSError, json.JSONDecodeError):
                previas = []
            conservadas = [d for d in previas if str((d.get("documento") or {}).get("archivo", "")) != archivo]
            regeneradas = detectar_decisiones_documento(
                archivo=archivo, datos=_datos_sinteticos_desde_fila(fila), carpeta_catalogos=Path(carpeta_catalogos),
            )
            _generar_artefacto_sin_lock(
                ruta_dataset=dataset, carpeta_catalogos=carpeta_catalogos,
                decisiones=regenerar_decisiones_persistidas(
                    decisiones=conservadas + list(regeneradas), carpeta_catalogos=carpeta_catalogos, ruta_dataset=dataset,
                ),
                ruta_salida=ruta_artefacto,
            )


def recuperar_relectura_reenvio_mobile(
    repositorio: "RepositorioEnviosMobile", envio_id: str, *, dataset: Path, carpeta_catalogos: str | Path | None,
) -> dict[str, object]:
    """Recuperación SIN OCR de un reenvío ya almacenado (caso real
    e79c617e): reevalúa su `datos_ocr` guardado contra la fila canónica
    con la misma política, actualiza su asociación y, si promovió,
    regenera el reporte. Idempotente: una segunda llamada ya no cambia
    la fila (la vigente es la promovida)."""
    with bloqueo_sesion(
        repositorio.raiz, f"mobile_{envio_id}", tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
    ):
        registro = repositorio.cargar(envio_id)
        datos = dict(registro.get("datos_ocr") or {})
        if not datos or registro.get("problema_captura"):
            return {"promovida": False, "motivo": "SIN_DATOS_OCR_UTILIZABLES"}
        identificador = f"mobile/{envio_id}/{registro.get('foto_original', '')}"
        asociacion = asociar_documento(datos, [f for f in _filas_dataset(dataset) if f.get("archivo") != identificador])
        resultado = _promover_relectura_de_reenvio(
            datos, asociacion, identificador=identificador, envio_id=envio_id,
            imagen_sha256=str(registro.get("imagen_sha256", "")), dataset=dataset,
            carpeta_catalogos=carpeta_catalogos,
        ) or {"promovida": False, "motivo": "NO_ES_REENVIO_DE_DOCUMENTO_UNICO"}
        registro["resultado_asociacion"] = asociacion
        registro["relectura_documento"] = resultado
        repositorio.guardar(envio_id, registro)
    if resultado.get("promovida"):
        _regenerar_reporte_tras_envio_mobile(repositorio, envio_id)
    return resultado


def _indicador_fila_canonica_de_reenvio(
    datos: Mapping[str, object], asociacion: Mapping[str, object], filas: list[dict[str, str]],
) -> str | None:
    """Bloque REENVÍO YA REGISTRADO -- caso real envío e8c572b1 (guía
    475413, transporte 0000362423): un envío cuyo documento YA existía
    (`documento_ya_existe`) nunca escribe fila propia en el dataset (ver
    `_procesar_envio_mobile_impl`), así que `revalidar_asociacion_mobile_
    sin_ocr` no tenía fuente fresca de `indicador_revision` y conservaba
    para siempre el REVISAR de la foto fija de `datos_ocr`, aunque la fila
    canónica del MISMO documento (otro envío) ya estuviera OK.

    Devuelve el `indicador_revision` de esa fila canónica sólo si es
    inequívoca: asociación automática a un único transporte, guía y
    transporte leídos por ESTE envío, ambos coincidentes con la
    asociación, y exactamente UNA fila con esa misma guía Y ese mismo
    transporte (`filas` ya excluye la propia). En cualquier otro caso
    devuelve None -- el llamador conserva el comportamiento histórico
    (foto fija). Nunca escribe nada."""
    if asociacion.get("estado") != "ASOCIADO_AUTOMATICAMENTE" or asociacion.get("documento_ya_existe") is not True:
        return None
    guia = str(datos.get("numero_guia", "")).strip()
    transporte = str(datos.get("numero_transporte", "")).strip()
    if guia in ("", "No encontrado") or transporte in ("", "No encontrado"):
        return None
    if str(asociacion.get("numero_guia", "")).strip() != guia:
        return None
    if str(asociacion.get("numero_transporte", "")).strip() != transporte:
        return None
    candidatas = [
        f for f in filas
        if str(f.get("numero_guia", "")).strip() == guia
        and str(f.get("numero_transporte", "")).strip() == transporte
    ]
    if len(candidatas) != 1:
        return None
    return candidatas[0].get("indicador_revision")


def _alcance_causal_mobile(repositorio, envio_ids, dataset, *, registro_actual=None):
    """Documento/reenvio canonico, transporte y vinculos explicitos de lote/evidencia.

    Leer otras filas como evidencia no autoriza revalidarlas. No se expande
    por chofer, cliente, obra, fecha ni placeholders compartidos. Sin una
    guia identificable se devuelve vacio, nunca mantenimiento global.
    """
    filas = _filas_dataset(Path(dataset)) if dataset and Path(dataset).is_file() else []
    registros = {r['envio_id']: r for r in repositorio.historial()}
    if registro_actual is not None:
        registros[registro_actual['envio_id']] = registro_actual
    elegidos = set(envio_ids)
    guias, transportes, lotes = set(), set(), set()

    def guia(valor):
        texto = str(valor or '').strip()
        return texto if texto.upper() not in {'', 'NO ENCONTRADO', 'NO DETERMINADO', 'SIN DATO', 'N/A'} else ''

    def identidades(registro):
        doc = registro.get('datos_ocr') or {}
        asociacion = registro.get('resultado_asociacion') or {}
        archivos = {str(registro.get('archivo_dataset') or ''),
                    f"mobile/{registro['envio_id']}/{registro.get('foto_original', 'original.jpg')}",
                    str((registro.get('relectura_documento') or {}).get('archivo_canonico') or '')} - {''}
        propias = [f for f in filas if f.get('archivo') in archivos]
        documentos = propias or [doc, asociacion]
        gs = {guia(d.get('numero_guia')) for d in documentos} - {''}
        ts = {str(d.get('numero_transporte') or '').strip() for d in documentos
              if transporte_valido(d.get('numero_transporte', ''))}
        if propias and not ts:
            # Una fila aun sin transporte puede tener asociacion resuelta;
            # eso no la vuelve candidata a otro viaje de la misma tanda.
            ts.update(str(d.get('numero_transporte') or '').strip() for d in [asociacion, doc]
                      if guia(d.get('numero_guia')) in gs and transporte_valido(d.get('numero_transporte', '')))
        return gs, ts

    identidades_por_envio = {id: identidades(r) for id, r in registros.items()}
    # Punto fijo acotado por filas/envios existentes: preserva hermanos del
    # mismo viaje y la inferencia de transporte por lote, sin barrido escritor.
    cambio = True
    while cambio:
        anterior = (set(elegidos), set(guias), set(transportes), set(lotes))
        for id in tuple(elegidos):
            registro = registros.get(id)
            if registro is None:
                continue
            gs, ts = identidades_por_envio[id]
            guias.update(gs); transportes.update(ts)
            lote = str(registro.get('lote_id') or '').strip()
            if lote:
                lotes.add(lote)
            referencia = str(registro.get('evidencia_de_envio_id') or '').strip()
            if referencia:
                elegidos.add(referencia)
        for fila in filas:
            g = guia(fila.get('numero_guia'))
            t = str(fila.get('numero_transporte') or '').strip()
            if (g and g in guias) or (transporte_valido(t) and t in transportes):
                if g:
                    guias.add(g)
                if transporte_valido(t):
                    transportes.add(t)
        for id, registro in registros.items():
            gs, ts = identidades_por_envio[id]
            if (gs & guias or ts & transportes or
                (not ts and registro.get('lote_id') and registro['lote_id'] in lotes) or
                registro.get('evidencia_de_envio_id') in elegidos):
                elegidos.add(id)
        cambio = anterior != (elegidos, guias, transportes, lotes)
    heredado = guias_en_alcance(dataset) if dataset else None
    if heredado is not None:
        guias &= heredado
        elegidos = {id for id in elegidos if identidades_por_envio.get(id, (set(), set()))[0] & guias}
    return guias, elegidos


def revalidar_asociacion_mobile_sin_ocr(
    repositorio: RepositorioEnviosMobile, *, dataset: Path,
    envios_objetivo: set[str] | None = None,
    envio_ids: Collection[str] | None = None, traza: Mapping[str, object] | None = None,
    dry_run: bool = False,
) -> dict[str, object]:
    """Bloque ASOCIACIÓN MOBILE V2, Sección 7 -- reevaluación: relee la
    operación vigente (`dataset`, ya persistida) y vuelve a intentar
    `asociar_documento` para los envíos que quedaron SIN_ASOCIACION o
    PROPUESTA_REQUIERE_REVISION, usando el `datos_ocr` YA GUARDADO -- sin
    volver a correr OCR, sin recrear el envío, sin escribir una fila nueva
    en el dataset (la fila de un documento válido ya se escribió, si
    correspondía, la primera vez que se procesó -- ver `procesar_envio_
    mobile`). Mismo patrón que `revalidar_*_sin_ocr` de
    `atlas_core.revalidacion_documental`: sólo actualiza lo que
    corresponde a SU propio motivo (aquí, la asociación), nunca toca
    `datos_ocr` ni otros campos.

    Pensado para la evidencia nueva que aparece con el tiempo: otro
    documento del mismo transporte llega más tarde, o un supervisor
    corrige en Desktop la fila que generaba la ambigüedad -- en ambos
    casos el envío mobile original quedó con una `resultado_asociacion`
    desactualizada hasta que algo vuelve a evaluarla.

    Nunca DEGRADA un envío ya `ASOCIADO_AUTOMATICAMENTE` (conservador:
    una asociación ya resuelta jamás se vuelve a INTENTAR, ver más abajo)
    ni uno con `problema_captura` (sin más OCR no hay nada nuevo que
    evaluar -- ver `_captura_ilegible`).

    Bloque CONVERGENCIA DE ESTADO -- causa raíz sistémica real (viaje
    0000355433, guías 472623/472624): `estado` puede quedar obsoleto por
    DOS motivos INDEPENDIENTES -- la asociación en sí (cubierto arriba) O
    una condición documental de la fila (p. ej. patente sin homologar,
    ver `_estado_final_mobile`) que cambió DESPUÉS, sin que la asociación
    (ya `ASOCIADO_AUTOMATICAMENTE` desde el principio, "coincidencia
    exacta determinista") tuviera nada que reevaluar. Antes de este
    bloque, un envío con asociación YA resuelta pero `estado` todavía
    `REQUIERE_REVISION` por esa OTRA condición quedaba fuera del filtro
    de entrada por completo -- nunca se le recalculaba `estado`, aunque
    la condición real ya se hubiera resuelto. Por eso se entra al bucle
    con CUALQUIERA de las dos señales (asociación reintentable, o estado
    todavía en revisión) -- pero sólo se REINTENTA `asociar_documento`
    cuando la asociación en sí lo amerita; una ya resuelta nunca se
    revisita, sólo se usa tal cual para recalcular `estado`. Devuelve un
    resumen, mismo criterio que el resto de `revalidar_*_sin_ocr`.

    Bloque CONVERGENCIA FOCAL POST-ACCIÓN -- caso real 482559 (envío
    bd67b564, 2026-10-20): `envio_ids` limita el barrido a esos envíos
    (misma regla, nunca una segunda), para que una corrección operacional
    no dependa de que llegue otro envío. Con `traza`, cada envío que
    cambia guarda en `convergencias_estado` quién lo provocó y qué estado
    tenía antes. `dry_run` sólo informa en `propuestos` el estado que
    tendría cada envío, sin escribir nada."""
    # `envios_objetivo` (alcance causal) y `envio_ids` (convergencia post-
    # acción) son filtros por envío; si llegan ambos se exige pertenecer a los dos.
    objetivo = None if envio_ids is None else {str(i) for i in envio_ids}
    if envios_objetivo is not None:
        objetivo = {str(i) for i in envios_objetivo} if objetivo is None else objetivo & {str(i) for i in envios_objetivo}
    propuestos: dict[str, str] = {}
    filas: list[dict[str, str]] = []
    if dataset and dataset.is_file():
        with dataset.open(encoding="utf-8-sig", newline="") as archivo:
            filas = list(_lector_dataset_mobile(archivo))

    def _asociacion_reintentable(asociacion: Mapping[str, object]) -> bool:
        # Caso real 475498 (e79c617e): "asociado" a "No encontrado" no es
        # una asociación resuelta -- se reevalúa como cualquier otra.
        if asociacion.get("estado") == "ASOCIADO_AUTOMATICAMENTE":
            return not transporte_valido(asociacion.get("numero_transporte", ""))
        return asociacion.get("estado") in ("SIN_ASOCIACION", "PROPUESTA_REQUIERE_REVISION")

    revisados = 0
    actualizados: list[str] = []
    # Una sola lectura completa por pasada; el respaldo por lote relee
    # sólo los hermanos de cada envío (ver `_HistorialPorLote`).
    historial_inicial = repositorio.historial()
    historial_por_lote = _HistorialPorLote(repositorio, historial_inicial)
    for registro_historial in historial_inicial:
        if objetivo is not None and str(registro_historial.get("envio_id", "")) not in objetivo:
            continue
        asociacion_previa_historial = registro_historial.get("resultado_asociacion") or {}
        if (
            not _asociacion_reintentable(asociacion_previa_historial)
            and str(registro_historial.get("estado", "")) != "REQUIERE_REVISION"
        ):
            continue  # asociación ya resuelta Y estado ya no en revisión -- nada que reevaluar.
        if registro_historial.get("problema_captura"):
            continue  # sin más OCR no hay evidencia nueva que pueda cambiar esto.
        if not (registro_historial.get("datos_ocr") or {}):
            continue
        envio_id = registro_historial["envio_id"]
        revisados += 1
        # Bloque CONSISTENCIA OPERACIONAL -- lock POR ENVÍO alrededor de
        # la relectura fresca + decisión + escritura de ESTE envío
        # específico (nunca de todo el barrido: envíos distintos no se
        # bloquean entre sí). Si otra operación (Mobile normal, un
        # reproceso) está tocando este MISMO envío en este instante,
        # `SesionOcupadaError` se trata como "nada que hacer todavía" --
        # el próximo ciclo natural de esta revalidación lo reintenta;
        # nunca se pisa la escritura ajena en curso.
        try:
            with bloqueo_sesion(
                repositorio.raiz, f"mobile_{envio_id}",
                tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
            ):
                # Relectura fresca -- `registro_historial` puede haber
                # quedado obsoleta desde que `historial()` lo snapshoteó.
                registro = repositorio.cargar(envio_id)
                asociacion_previa = registro.get("resultado_asociacion") or {}
                reintentar_asociacion = _asociacion_reintentable(asociacion_previa)
                if not reintentar_asociacion and str(registro.get("estado", "")) != "REQUIERE_REVISION":
                    continue  # otra operación ya lo convergió mientras tanto -- ya no aplica.
                if registro.get("problema_captura"):
                    continue
                datos = registro.get("datos_ocr") or {}
                if not datos:
                    continue
                # A diferencia de `procesar_envio_mobile` (que evalúa
                # ANTES de escribir su propia fila), acá `filas` ya
                # incluye la fila que este MISMO documento escribió la
                # primera vez que se procesó -- sin excluirla, un
                # documento se "auto-matchearía" por su propia guía y
                # quedaría ASOCIADO_AUTOMATICAMENTE sin ninguna evidencia
                # real nueva (justo lo que Sección 13.2 prohíbe). Se
                # excluye por `archivo`, el mismo identificador que ya
                # usa `procesar_envio_mobile` para saber si una fila es
                # "de este documento".
                identificador_propio = f"mobile/{envio_id}/{registro.get('foto_original', '')}"
                filas_sin_propia = [f for f in filas if f.get("archivo") != identificador_propio]
                # Nunca DEGRADA una asociación ya resuelta -- sólo se
                # reintenta `asociar_documento` cuando la asociación en sí
                # sigue pendiente; si ya está resuelta, se conserva TAL
                # CUAL (nunca se re-evalúa, nunca se inventa una nueva).
                if reintentar_asociacion:
                    # Bloque RESPALDO POR LOTE -- los hermanos de la
                    # tanda se releen FRESCOS acá (nunca el snapshot con
                    # el que empezó este barrido) para que un hermano de
                    # la MISMA tanda que ya convergió más temprano en
                    # este mismo barrido cuente igual -- la convergencia
                    # es transitiva e independiente del orden de llegada.
                    lote_id = str(registro.get("lote_id", "")).strip()
                    candidatos_lote: list[str] = (
                        _transportes_resueltos_del_lote(
                            historial_por_lote.registros_frescos(lote_id, excluir_envio_id=envio_id),
                            lote_id, excluir_envio_id=envio_id,
                        )
                        if lote_id else []
                    )
                    asociacion_nueva = asociar_documento(
                        datos, filas_sin_propia, candidatos_lote=candidatos_lote,
                        fila_documento=next((f for f in filas if f.get("archivo") == identificador_propio), None))
                else:
                    asociacion_nueva = asociacion_previa
                # Bloque RECONCILIACIÓN POST-DECISIÓN -- caso real 472640:
                # la fila propia (si `procesar_envio_mobile` ya la
                # escribió) es la fuente FRESCA de `indicador_revision`,
                # a diferencia de la foto fija en `datos_ocr` -- ver
                # docstring de `_estado_final_mobile`. `estado` puede
                # necesitar recalcularse aunque la ASOCIACIÓN en sí no
                # haya cambiado (p. ej. sigue SIN_ASOCIACION porque este
                # documento nunca tendrá un segundo documento hermano con
                # el mismo transporte, o ya está `ASOCIADO_AUTOMATICAMENTE`
                # desde el principio -- ninguno de los dos es lo que
                # cambió -- pero una decisión humana ya retiró el motivo
                # documental que mantenía la fila en REVISAR).
                fila_propia = next((f for f in filas if f.get("archivo") == identificador_propio), None)
                if fila_propia is not None:
                    indicador_actual = fila_propia.get("indicador_revision")
                else:
                    indicador_actual = _indicador_fila_canonica_de_reenvio(
                        datos, asociacion_nueva, filas_sin_propia,
                    )
                estado_nuevo = _estado_final_mobile(
                    datos, asociacion_nueva, False, indicador_revision_actual=indicador_actual,
                )
                if asociacion_nueva == asociacion_previa and estado_nuevo == registro.get("estado"):
                    continue
                if dry_run:
                    propuestos[envio_id] = estado_nuevo
                    continue
                if traza is not None:
                    registro["convergencias_estado"] = [*(registro.get("convergencias_estado") or []), {
                        **traza, "estado_anterior": registro.get("estado"), "estado_nuevo": estado_nuevo,
                        "asociacion_cambiada": asociacion_nueva != asociacion_previa,
                        "indicador_revision_fila": indicador_actual,
                        "en": datetime.now(timezone.utc).isoformat(),
                    }]
                registro["resultado_asociacion"] = asociacion_nueva
                registro["estado"] = estado_nuevo
                repositorio.guardar(envio_id, registro)
                actualizados.append(envio_id)
                # Bloque RESPALDO POR LOTE -- si la convergencia de este
                # pase resolvió un transporte que ESTE documento no leyó
                # por su cuenta (respaldo de lote), la fila ya persistida
                # en el dataset todavía muestra el valor crudo original --
                # Desktop/`agrupar_viajes` leen de ahí, nunca de
                # `resultado_asociacion`. Se intenta también en el caso
                # normal (mismo valor ya escrito, ver docstring) -- no-op
                # seguro, nunca un segundo camino de decisión.
                if asociacion_nueva.get("estado") == "ASOCIADO_AUTOMATICAMENTE":
                    _corregir_transporte_por_respaldo_lote_en_dataset(
                        dataset, identificador_documento=identificador_propio,
                        numero_transporte=str(asociacion_nueva.get("numero_transporte", "")),
                    )
        except SesionOcupadaError:
            continue

    if dry_run:
        return {"revisados": revisados, "actualizados": [], "propuestos": propuestos}
    return {"revisados": revisados, "actualizados": actualizados}


def converger_envios_mobile_de_guias(
    raiz_atlas: Path, *, dataset: Path, guias: Collection[str], traza: Mapping[str, object],
    dry_run: bool = False,
) -> dict[str, object]:
    """Recalcula, sin OCR, el `estado` de los envíos Mobile cuyas filas del
    dataset son de `guias` (vínculo por `archivo` = mobile/<envio_id>/...),
    y de ningún otro envío. Lo usa la capa de acciones operacionales tras
    una corrección validada: si la fila ya no tiene motivos (indicador OK)
    el envío deja REQUIERE_REVISION; si sigue en REVISAR, no cambia."""
    objetivo = {str(g).strip() for g in guias if str(g).strip()}
    envio_ids: set[str] = set()
    if objetivo and dataset.is_file():
        with dataset.open(encoding="utf-8-sig", newline="") as archivo:
            for fila in _lector_dataset_mobile(archivo):
                if str(fila.get("numero_guia", "")).strip() not in objetivo:
                    continue
                coincidencia = re.match(r"^mobile/([^/]+)/", str(fila.get("archivo", "")))
                if coincidencia:
                    envio_ids.add(coincidencia.group(1))
    repositorio = RepositorioEnviosMobile(raiz_atlas=Path(raiz_atlas))
    existentes = sorted(i for i in envio_ids if (repositorio.raiz / i / "envio.json").is_file())
    if not existentes:
        return {"envios": [], "revisados": 0, "actualizados": [], "estados": {}}
    resultado = revalidar_asociacion_mobile_sin_ocr(
        repositorio, dataset=dataset, envio_ids=existentes, traza=traza, dry_run=dry_run,
    )
    estados = {i: str(repositorio.cargar(i).get("estado", "")) for i in existentes}
    return {"envios": existentes, **resultado, "estados": estados}


# Bloque MOBILE SINCRONIZACIÓN PULL V1 -- movidas tal cual desde
# `servidor_mobile.py` (antes `_procesar_y_revalidar`/`_revalidar_
# asociacion_diagnosticable`/`_regenerar_reporte_tras_envio_mobile`,
# privadas de ese archivo) para que el consumidor PULL local
# (`atlas_core.mobile_sync_cliente`) reutilice EXACTAMENTE la misma
# orquestación que ya usa el servidor LAN tras `POST /api/mobile/envios`
# -- nunca una segunda implementación paralela de "qué pasa después de
# recibir un envío". `servidor_mobile.py` ahora sólo importa y llama a
# `procesar_y_revalidar_envio_mobile`; ningún comportamiento cambia para
# el modo LAN existente.
def _revalidar_asociacion_diagnosticable(repositorio: "RepositorioEnviosMobile", envio_id: str, *, dataset: Path) -> None:
    """Envoltorio de `revalidar_asociacion_mobile_sin_ocr` que nunca deja
    que un fallo ahí (p. ej. catálogo ilegible) se propague y corte la
    cadena de `procesar_y_revalidar_envio_mobile` antes de la
    reconciliación del reporte -- el documento de este envío ya quedó
    persistido por `procesar_envio_mobile` (paso anterior); esta
    revalidación es sólo un refinamiento posterior sin OCR, no una
    condición para que el reporte se regenere. El fallo se registra
    diagnosticable en un campo APARTE (`revalidacion_asociacion_post_ocr`)
    del envío que se estaba procesando -- nunca en `estado`/`error` (que
    siguen describiendo únicamente el resultado de procesar el documento),
    y nunca duplica ni reprocesa nada."""
    try:
        _, envios = _alcance_causal_mobile(repositorio, {envio_id}, dataset)
        revalidar_asociacion_mobile_sin_ocr(repositorio, dataset=dataset, envios_objetivo=envios)
    except Exception as error:  # nunca debe impedir la reconciliación del reporte que sigue.
        try:
            with bloqueo_sesion(
                repositorio.raiz, f"mobile_{envio_id}",
                tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
            ):
                registro = repositorio.cargar(envio_id)
                registro["revalidacion_asociacion_post_ocr"] = {
                    "estado": "ERROR",
                    "error": f"{type(error).__name__}: {error}",
                    "intentado_en": datetime.now(timezone.utc).isoformat(),
                }
                repositorio.guardar(envio_id, registro)
        except Exception:
            pass  # el registro del intento es best-effort; nunca debe volver a cortar el flujo.


def _regenerar_reporte_tras_envio_mobile(repositorio: "RepositorioEnviosMobile", envio_id: str) -> bool:
    """Corre SIEMPRE (en un worker en segundo plano en modo LAN; de forma
    síncrona en el consumidor PULL) -- nunca bloquea la subida/descarga
    esperando OCR/B1/reporte más de lo que ya toma. `revalidar_y_
    regenerar_reporte` ya es idempotente por diseño (sólo reescribe el
    reporte si algo cambió de verdad) -- no hace falta ninguna lógica
    nueva de idempotencia acá, sólo invocarlo.

    Un fallo acá (p. ej. catálogos ilegibles, proveedor de rutas caído)
    NUNCA debe borrar ni duplicar el envío ya procesado -- se captura y
    se registra en un campo APARTE (`reconciliacion_reporte`), nunca en
    `estado`/`error` (que siguen describiendo únicamente el resultado
    de procesar el DOCUMENTO, no el de reconciliar el reporte) -- queda
    diagnosticable en el propio envio.json sin adivinar."""
    # Import diferido -- evita el ciclo real `mobile.py` -> `revalidacion_
    # documental.py` -> `mobile.py` (ese módulo importa `RepositorioEnvios
    # Mobile` de acá). Mismo criterio que `crear_proveedor_ocr` arriba.
    from atlas_core.revalidacion_documental import revalidar_y_regenerar_reporte

    sello = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    intento: dict[str, object] = {"intentado_en": datetime.now(timezone.utc).isoformat()}
    try:
        dataset = repositorio.raiz_atlas / 'operacion/actual/analisis_completo_guias.csv'
        guias, _ = _alcance_causal_mobile(repositorio, {envio_id}, dataset)
        resultado = revalidar_y_regenerar_reporte(
            raiz_atlas=repositorio.raiz_atlas, nombre_carpeta_reporte=f"reporte_mobile_{sello}",
            guias_objetivo=guias,
        )
        intento.update({
            "estado": "OK",
            "reporte_regenerado": bool(resultado.get("reporte_regenerado")),
            "reporte_vigente": resultado.get("reporte_vigente"),
        })
        exito = True
    except Exception as error:  # nunca debe perder/duplicar el envío ya procesado.
        intento.update({"estado": "ERROR", "error": f"{type(error).__name__}: {error}"})
        exito = False
    with bloqueo_sesion(
        repositorio.raiz, f"mobile_{envio_id}",
        tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
    ):
        registro = repositorio.cargar(envio_id)
        registro["reconciliacion_reporte"] = intento
        repositorio.guardar(envio_id, registro)
    return exito


# ===================================================================
# Bloque MOBILE CONTRATO V2 -- incidencias múltiples + evidencia firmada
# ===================================================================

def es_evidencia_firmada(registro: Mapping[str, object]) -> bool:
    return str(registro.get("rol_documento") or ROL_GUIA) == ROL_EVIDENCIA_FIRMADA


def tipos_novedad_de(registro: Mapping[str, object]) -> list[str]:
    """Incidencias de un envío v2 (`tipos_novedad`) o v1 (`tipo_novedad`)."""
    tipos = registro.get("tipos_novedad")
    if isinstance(tipos, list):
        return [str(t) for t in tipos if str(t).strip()]
    legado = str(registro.get("tipo_novedad") or "").strip()
    return [legado] if legado else []


def _identidad_canonica_mobile(decisiones: list[dict[str, object]], imagen: Path, identificador: str) -> None:
    """El detector de `procesar_archivo` identifica el documento por el nombre
    del archivo ("original.jpg"); en el dataset Mobile la fila es
    `mobile/<envío>/<foto>` (caso 482816: tarjetas que nunca se cerraban).
    Se re-identifican en sitio antes de publicarlas."""
    nombre = Path(imagen).name
    for indice, decision in enumerate(decisiones):
        if nombre != identificador and str((decision.get("documento") or {}).get("archivo", "")) == nombre:
            decisiones[indice] = reidentificar_documento(decision, {"archivo": identificador})


def _filas_dataset(dataset: Path) -> list[dict[str, str]]:
    if not dataset or not Path(dataset).is_file():
        return []
    with Path(dataset).open("r", encoding="utf-8-sig", newline="") as archivo:
        return list(_lector_dataset_mobile(archivo))


def _reenvio_sin_fila_propia(asociacion: Mapping[str, object], *, identificador: str, dataset: Path) -> bool:
    """Reenvío de un documento ya registrado cuya lectura NO quedó como fila
    del dataset (lectura fresca: un reintento cuyo intento previo sí escribió
    la fila del envío conserva sus tarjetas)."""
    if asociacion.get("documento_ya_existe") is not True or not Path(dataset).is_file():
        return False
    return identificador not in {str(f.get("archivo", "")).strip() for f in _filas_dataset(Path(dataset))}


def _documento_de_fila(fila: Mapping[str, str]) -> dict[str, str]:
    return {
        "archivo": str(fila.get("archivo", "")).strip(),
        "numero_guia": str(fila.get("numero_guia", "")).strip(),
        "numero_transporte": str(fila.get("numero_transporte", "")).strip(),
    }


def _guia_de_referencia(
    repositorio: "RepositorioEnviosMobile", evidencia: Mapping[str, object],
) -> tuple[dict | None, str]:
    """La guía (envío GUIA) a la que corresponde la evidencia: la indicada
    explícitamente (`evidencia_de_envio_id`) o, si no se indicó, la ÚNICA
    guía de su misma tanda. Nunca elige entre varias."""
    objetivo = str(evidencia.get("evidencia_de_envio_id") or "").strip()
    if not objetivo:
        lote = str(evidencia.get("lote_id") or "").strip()
        if not lote:
            return None, "SIN_GUIA_DE_REFERENCIA"
        guias = [
            r for r in repositorio.historial()
            if str(r.get("lote_id") or "") == lote and not es_evidencia_firmada(r)
        ]
        if len(guias) != 1:
            return None, "TANDA_CON_VARIAS_GUIAS" if guias else "GUIA_DE_REFERENCIA_NO_RECIBIDA"
        return guias[0], ""
    try:
        guia = repositorio.cargar(objetivo)
    except (OSError, ValueError):
        return None, "GUIA_DE_REFERENCIA_NO_RECIBIDA"
    if es_evidencia_firmada(guia):
        return None, "REFERENCIA_NO_ES_GUIA"
    return guia, ""


def _documento_para_evidencia(
    guia: Mapping[str, object], filas: list[dict[str, str]],
) -> tuple[dict[str, str] | None, str]:
    """Documento del dataset al que pertenece la guía de referencia -- su
    propia fila si existe; si no (p. ej. reingesta omitida), la ÚNICA fila
    con su misma guía+transporte. Nunca adivina entre varias."""
    if str(guia.get("estado") or "") in ("RECIBIDO", "PROCESANDO"):
        return None, "GUIA_DE_REFERENCIA_SIN_PROCESAR"
    propio = f"mobile/{guia.get('envio_id')}/{guia.get('foto_original')}"
    propias = [f for f in filas if str(f.get("archivo", "")).strip() == propio]
    if len(propias) == 1:
        return _documento_de_fila(propias[0]), ""
    asociacion = guia.get("resultado_asociacion") or {}
    ocr = guia.get("datos_ocr") or {}
    numero_guia = str((asociacion.get("numero_guia") if isinstance(asociacion, Mapping) else "") or (ocr.get("numero_guia") if isinstance(ocr, Mapping) else "") or "").strip()
    transporte = str((asociacion.get("numero_transporte") if isinstance(asociacion, Mapping) else "") or "").strip()
    if not numero_guia or not transporte or numero_guia == "No encontrado":
        return None, "DOCUMENTO_NO_IDENTIFICADO"
    candidatas = [
        f for f in filas
        if str(f.get("numero_guia", "")).strip() == numero_guia and str(f.get("numero_transporte", "")).strip() == transporte
    ]
    if len(candidatas) != 1:
        return None, "DOCUMENTO_AMBIGUO" if candidatas else "DOCUMENTO_NO_ENCONTRADO"
    return _documento_de_fila(candidatas[0]), ""


def _registrar_evidencia(
    repositorio: "RepositorioEnviosMobile", envio_id: str, *, dataset: Path,
    documento: dict[str, str], motivo: str, asociado_por: str = "",
) -> dict:
    from atlas_core.ingesta_pdf import (
        construir_asociacion_evidencia_mobile, directorio_evidencia_pdf_para_dataset, registrar_evidencia_adicional,
    )

    registro = repositorio.cargar(envio_id)
    asociacion = construir_asociacion_evidencia_mobile(
        documento=documento, envio=registro, motivo=motivo, asociado_por=asociado_por,
    )
    nueva = registrar_evidencia_adicional(directorio_evidencia_pdf_para_dataset(dataset), asociacion)
    registro["estado"] = ESTADO_EVIDENCIA_ASOCIADA
    registro["evidencia_firmada"] = {
        "estado": ESTADO_EVIDENCIA_ASOCIADA, "documento": documento["archivo"],
        "numero_guia": documento["numero_guia"], "numero_transporte": documento["numero_transporte"],
        "motivo": motivo, "asociado_en": datetime.now(timezone.utc).isoformat(),
        **({"asociado_por": asociado_por} if asociado_por else {}),
    }
    repositorio.guardar(envio_id, registro)
    return {"envio_id": envio_id, "estado": ESTADO_EVIDENCIA_ASOCIADA, "documento": documento["archivo"], "nueva": nueva}


def asociar_evidencia_firmada_mobile(
    repositorio: "RepositorioEnviosMobile", envio_id: str, *, dataset: Path,
) -> dict:
    """Asociación AUTOMÁTICA de una EVIDENCIA_FIRMADA: sólo si la guía de
    referencia resuelve a exactamente un documento del dataset. Si no, queda
    PENDIENTE_ASOCIACION con su motivo -- nunca se asocia por suposición.
    Idempotente (el registro de evidencias deduplica por documento+SHA)."""
    with bloqueo_sesion(
        repositorio.raiz, f"mobile_{envio_id}", tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
    ):
        registro = repositorio.cargar(envio_id)
        if not es_evidencia_firmada(registro):
            return {"envio_id": envio_id, "estado": registro.get("estado"), "motivo": "NO_ES_EVIDENCIA"}
        if registro.get("estado") == ESTADO_EVIDENCIA_ASOCIADA:
            return {"envio_id": envio_id, "estado": ESTADO_EVIDENCIA_ASOCIADA, "documento": (registro.get("evidencia_firmada") or {}).get("documento"), "nueva": False}
        guia, motivo = _guia_de_referencia(repositorio, registro)
        documento = None
        if guia is not None:
            documento, motivo = _documento_para_evidencia(guia, _filas_dataset(dataset))
        if documento is None:
            registro["estado"] = ESTADO_PENDIENTE_ASOCIACION
            registro["evidencia_firmada"] = {
                "estado": ESTADO_PENDIENTE_ASOCIACION, "motivo": motivo,
                "evaluado_en": datetime.now(timezone.utc).isoformat(),
            }
            repositorio.guardar(envio_id, registro)
            return {"envio_id": envio_id, "estado": ESTADO_PENDIENTE_ASOCIACION, "motivo": motivo}
        from atlas_core.ingesta_pdf import MOTIVO_EVIDENCIA_FIRMADA_MOBILE

        return _registrar_evidencia(repositorio, envio_id, dataset=dataset, documento=documento, motivo=MOTIVO_EVIDENCIA_FIRMADA_MOBILE)


def asociar_evidencia_firmada_mobile_manual(
    repositorio: "RepositorioEnviosMobile", envio_id: str, *, dataset: Path, numero_guia: str, actor: str,
) -> dict:
    """Asociación EXPLÍCITA decidida por una persona en Desktop: la guía
    indicada debe corresponder a exactamente UN documento del dataset."""
    from atlas_core.ingesta_pdf import MOTIVO_EVIDENCIA_FIRMADA_MOBILE_MANUAL

    guia = str(numero_guia or "").strip()
    if not guia:
        raise ErrorEnvioMobile("número de guía requerido")
    with bloqueo_sesion(
        repositorio.raiz, f"mobile_{envio_id}", tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
    ):
        registro = repositorio.cargar(envio_id)
        if not es_evidencia_firmada(registro):
            raise ErrorEnvioMobile("el envío no es una EVIDENCIA_FIRMADA")
        if registro.get("estado") == ESTADO_EVIDENCIA_ASOCIADA:
            raise ErrorEnvioMobile("la evidencia ya está asociada")
        candidatas = [f for f in _filas_dataset(dataset) if str(f.get("numero_guia", "")).strip() == guia]
        if len(candidatas) != 1:
            raise ErrorEnvioMobile(
                f"la guía {guia} corresponde a {len(candidatas)} documentos: no se asocia (debe ser exactamente uno)"
            )
        return _registrar_evidencia(
            repositorio, envio_id, dataset=dataset, documento=_documento_de_fila(candidatas[0]),
            motivo=MOTIVO_EVIDENCIA_FIRMADA_MOBILE_MANUAL, asociado_por=str(actor or "DESKTOP"),
        )


def reintentar_evidencias_firmadas_pendientes(
    repositorio: "RepositorioEnviosMobile", *, dataset: Path,
) -> list[dict]:
    """Reintenta TODAS las evidencias aún pendientes (p. ej. la guía de su
    tanda terminó de procesarse después). Idempotente."""
    salida = []
    for registro in repositorio.historial():
        if es_evidencia_firmada(registro) and registro.get("estado") != ESTADO_EVIDENCIA_ASOCIADA:
            try:
                salida.append(asociar_evidencia_firmada_mobile(repositorio, str(registro["envio_id"]), dataset=dataset))
            except (SesionOcupadaError, OSError, ValueError, KeyError) as error:
                salida.append({"envio_id": registro.get("envio_id"), "error": f"{type(error).__name__}: {error}"})
    return salida


# Incidencia Mobile -> (tipo canónico, estado de estadía). Mismos códigos
# de siempre; la espera y la aprobación son estados del MISMO hecho
# TIENE_ESTADIA (ver `registro_eventos_operacionales`).
_EVENTO_CANONICO_MOBILE = {
    "ESPERA_AUTORIZACION_ESTADIA": ("TIENE_ESTADIA", "ESPERA_ESTADIA"),
    "TIENE_ESTADIA": ("TIENE_ESTADIA", "ESTADIA_APROBADA"),
    "DEVOLUCION_PARCIAL": ("DEVOLUCION_PARCIAL", None),
    "DEVOLUCION_TOTAL": ("DEVOLUCION_TOTAL", None),
    "DOBLE_VUELTA": ("DOBLE_VUELTA", None),
}


VIA_VIAJE_CREADO_CON_ESTA_GUIA = "VIAJE_CREADO_CON_ESTA_GUIA"
VIA_DOCUMENTO_EN_VIAJE_DEL_REPORTE = "DOCUMENTO_EN_VIAJE_DEL_REPORTE"


def _viajes_del_reporte_vigente(raiz: Path) -> list[dict]:
    """Filas de `viajes.csv` del reporte vigente (la MISMA fuente que usa
    `resolver_enriquecimiento_transporte` y Desktop). Sin reporte o
    ilegible -> `[]`: nunca se inventa un viaje."""
    from atlas_core.almacenamiento_portable import leer_estado_operacion
    from atlas_core.consultas_atlas import cargar_viajes

    estado = leer_estado_operacion(raiz=Path(raiz))
    reporte_rel = str((estado or {}).get("reporte_vigente", "")).strip()
    if not reporte_rel:
        return []
    ruta_viajes = Path(raiz) / reporte_rel / "viajes.csv"
    try:
        return cargar_viajes(ruta_viajes) if ruta_viajes.is_file() else []
    except OSError:
        return []


def _transporte_de_viaje_creado_con_esta_guia(viajes: list[dict], envio_id: str) -> str:
    """Caso real 474562 -> 0000360111 (y 474548 -> 0000360098): el primer
    documento de un transporte nuevo queda `SIN_ASOCIACION` con
    `numero_transporte` vacío PARA SIEMPRE (la revalidación excluye su
    propia fila -- regla anti-autoasociación, intacta). El viaje igual
    existe: lo creó este mismo envío. Se usa la MISMA prueba que Desktop
    ("Viaje creado con esta guía", `estados_mobile.indexarViajesReporte`):
    el propio documento `mobile/<envio_id>/...` figura en
    `evidencias_documentos` de un viaje del reporte vigente. Sólo si hay
    EXACTAMENTE un viaje así; 0 o >1 -> "" (no se proyecta, se reintenta
    en la próxima pasada)."""
    prefijo = f"mobile/{envio_id}/"
    transportes = []
    for viaje in viajes:
        transporte = str(viaje.get("numero_transporte") or "").strip()
        if not transporte:
            continue
        try:
            evidencias = json.loads(viaje.get("evidencias_documentos") or "[]")
        except (TypeError, ValueError):
            continue
        if not isinstance(evidencias, list):
            continue
        if any(isinstance(d, Mapping) and str(d.get("archivo") or "").startswith(prefijo) for d in evidencias):
            transportes.append(transporte)
    return transportes[0] if len(transportes) == 1 else ""


def _envio_en_revision_con_vinculo_propio(registro: Mapping[str, object], asociacion: Mapping[str, object]) -> bool:
    """Caso real 475413 -> 0000362423 (envío 8fcb1e7f, 06-10-2026): la guía
    creó su viaje, pero el envío quedó REQUIERE_REVISION por una duda
    documental INDEPENDIENTE del vínculo (OBRA_DESTINO_SIN_CORROBORAR) y la
    DEVOLUCION_TOTAL del chofer nunca llegó al viaje. La revisión sólo se
    ignora para las incidencias cuando la duda no es sobre el vínculo mismo:
    - foto ilegible (`problema_captura`): no hay documento que vincular;
    - `PROPUESTA_REQUIERE_REVISION`: varios transportes, decide una persona."""
    return (
        registro.get("estado") == "REQUIERE_REVISION"
        and not registro.get("problema_captura")
        and asociacion.get("estado") != "PROPUESTA_REQUIERE_REVISION"
    )


def _vinculo_evento_mobile(registro, viajes_reporte, raiz):
    asociacion = registro.get("resultado_asociacion") or {}
    if not isinstance(asociacion, Mapping):
        asociacion = {}
    envio_id = str(registro.get("envio_id") or "")
    transporte = str(asociacion.get("numero_transporte") or "").strip()
    en_revision = _envio_en_revision_con_vinculo_propio(registro, asociacion)
    if registro.get("estado") != "ASOCIADO" and not en_revision:
        return "", None, viajes_reporte
    via = None
    if en_revision or (not transporte and asociacion.get("estado") == "SIN_ASOCIACION"):
        if viajes_reporte is None:
            viajes_reporte = _viajes_del_reporte_vigente(raiz)
        del_reporte = _transporte_de_viaje_creado_con_esta_guia(viajes_reporte, envio_id)
        if en_revision:
            transporte = del_reporte if del_reporte and transporte in ("", del_reporte) else ""
            via = VIA_DOCUMENTO_EN_VIAJE_DEL_REPORTE if transporte else None
        else:
            transporte = del_reporte
            via = VIA_VIAJE_CREADO_CON_ESTA_GUIA if transporte else None
    return transporte, via, viajes_reporte


def registrar_observaciones_canonicas_mobile(repositorio, *, envios_objetivo=None):
    """Proyecta textos originales con vinculo probado, independientemente de incidencias.

    El envio conserva su observacion original. El evento libre acumula textos,
    procedencias por envio y notas administrativas existentes; no reactiva anulados.
    """
    from atlas_core import registro_eventos_operacionales as reo
    raiz = repositorio.raiz_atlas
    viajes = None
    salida = []
    for registro in repositorio.historial():
        envio_id = str(registro.get("envio_id") or "")
        if envios_objetivo is not None and envio_id not in envios_objetivo:
            continue
        texto = str(registro.get("observacion") or "").strip()
        if not texto or es_evidencia_firmada(registro) or registro.get("observacion_canonica"):
            continue
        transporte, via, viajes = _vinculo_evento_mobile(registro, viajes, raiz)
        if not transporte:
            continue
        existente = next((e for e in reo.leer_eventos_operacionales(raiz=raiz).get("eventos", [])
                          if e.get("clave_idempotencia") == reo.clave_idempotencia(
                              contexto_empresarial=reo.CONTEXTO_EMPRESARIAL_SIN_ASIGNAR,
                              tipo_evento="OBSERVACION_OPERACIONAL", numero_transporte=transporte)), None)
        if existente and existente.get("estado") == reo.ESTADO_ANULADO:
            continue
        enriquecimiento = reo.resolver_enriquecimiento_transporte(raiz=raiz, numero_transporte=transporte)
        resultado = reo.registrar_evento(
            raiz=raiz, tipo_evento="OBSERVACION_OPERACIONAL", numero_transporte=transporte,
            nota=texto, anexar_nota=True,
            origen=f"MOBILE:{registro.get('usuario') or registro.get('chofer_id') or 'chofer'}",
            referencia=f"ENVIO_MOBILE:{envio_id}", enriquecimiento=enriquecimiento)
        evento = resultado["evento"]
        marca = {"evento_id": evento["evento_id"], "numero_transporte": transporte,
                 "via": via, "en": datetime.now(timezone.utc).isoformat()}
        with bloqueo_sesion(repositorio.raiz, f"mobile_{envio_id}",
                            tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS):
            actual = repositorio.cargar(envio_id)
            actual["observacion_canonica"] = marca
            repositorio.guardar(envio_id, actual)
        salida.append({"envio_id": envio_id, **marca})
    return salida


def registrar_eventos_canonicos_mobile(repositorio: "RepositorioEnviosMobile") -> list[dict]:
    """Lleva las incidencias de los envíos GUIA vinculados a un viaje al
    registro canónico `eventos_operacionales.json`, con la MISMA semántica e
    idempotencia que Desktop (un hecho por tipo y viaje). Vinculado significa
    ASOCIADO, o REQUIERE_REVISION por una duda ajena al vínculo cuando el
    propio documento del envío figura en exactamente un viaje del reporte
    vigente (ver `_envio_en_revision_con_vinculo_propio`). La observación
    del chofer va como `nota` sólo si el hecho no tiene ya una. Cada envío
    recuerda qué incidencias ya llevó (`eventos_canonicos`), así Mobile nunca:
    - reactiva un hecho que una persona anuló en Desktop;
    - retrocede una estadía ya APROBADA a "espera";
    - pisa la nota escrita en Desktop."""
    from atlas_core import registro_eventos_operacionales as reo

    raiz = repositorio.raiz_atlas
    salida: list[dict] = []
    viajes_reporte: list[dict] | None = None  # se lee una vez, sólo si hace falta
    for registro in repositorio.historial():
        envio_id = str(registro.get("envio_id") or "")
        asociacion = registro.get("resultado_asociacion") or {}
        if not isinstance(asociacion, Mapping):
            asociacion = {}
        transporte = str(asociacion.get("numero_transporte") or "").strip()
        if es_evidencia_firmada(registro):
            continue
        en_revision = _envio_en_revision_con_vinculo_propio(registro, asociacion)
        if registro.get("estado") != "ASOCIADO" and not en_revision:
            continue
        ya = registro.get("eventos_canonicos") or {}
        pendientes = [t for t in tipos_novedad_de(registro) if t in _EVENTO_CANONICO_MOBILE and t not in ya]
        if not pendientes:
            continue
        transporte, via, viajes_reporte = _vinculo_evento_mobile(registro, viajes_reporte, raiz)
        if not transporte:
            continue
        observacion = str(registro.get("observacion") or "").strip()
        existentes = {e.get("clave_idempotencia"): e for e in reo.leer_eventos_operacionales(raiz=raiz).get("eventos", [])}
        try:
            enriquecimiento = reo.resolver_enriquecimiento_transporte(raiz=raiz, numero_transporte=transporte)
        except Exception:  # sin reporte vigente: vínculo incompleto explícito, nunca inventado
            enriquecimiento = None
        origen = f"MOBILE:{registro.get('usuario') or registro.get('chofer_id') or 'chofer'}"
        marcas: dict[str, dict] = {}
        for tipo_mobile in pendientes:
            tipo_evento, estado_estadia = _EVENTO_CANONICO_MOBILE[tipo_mobile]
            clave = reo.clave_idempotencia(
                contexto_empresarial=reo.CONTEXTO_EMPRESARIAL_SIN_ASIGNAR, tipo_evento=tipo_evento, numero_transporte=transporte,
            )
            existente = existentes.get(clave)
            ahora = datetime.now(timezone.utc).isoformat()
            if existente is not None and existente.get("estado") == reo.ESTADO_ANULADO:
                marcas[tipo_mobile] = {"resultado": "OMITIDO_ANULADO_EN_DESKTOP", "evento_id": existente.get("evento_id"), "en": ahora}
                continue
            if (
                estado_estadia == reo.ESTADO_INCIDENCIA_ESPERA_ESTADIA and existente is not None
                and reo.estado_estadia_vigente(existente) == reo.ESTADO_INCIDENCIA_ESTADIA_APROBADA
            ):
                marcas[tipo_mobile] = {"resultado": "OMITIDO_ESTADIA_YA_APROBADA", "evento_id": existente.get("evento_id"), "en": ahora}
                continue
            if (
                estado_estadia and existente is not None
                and ((existente.get("aprobaciones") or {}).get("ESTADIA") or {}).get("estado")
            ):
                # La decisión del mandante registrada en B1 (P1.4) no la
                # reescribe un envío del chofer, ni siquiera uno posterior.
                marcas[tipo_mobile] = {"resultado": "OMITIDO_ESTADIA_RESUELTA_EN_B1", "evento_id": existente.get("evento_id"), "en": ahora}
                continue
            # La observación del chofer sólo llena una nota vacía: nunca pisa
            # la de Desktop ni la de otro envío que llegó antes.
            nota = observacion if existente is None or not str(existente.get("nota") or "").strip() else ""
            comun = dict(
                raiz=raiz, numero_transporte=transporte, origen=origen, nota=nota,
                referencia=f"ENVIO_MOBILE:{envio_id}", enriquecimiento=enriquecimiento,
            )
            if estado_estadia:
                resultado = reo.registrar_estado_estadia(estado_incidencia=estado_estadia, **comun)
            else:
                resultado = reo.registrar_evento(tipo_evento=tipo_evento, **comun)
            evento = resultado.get("evento") or {}
            existentes[clave] = evento
            marcas[tipo_mobile] = {
                "resultado": "CREADO" if resultado.get("creado") else "EXISTENTE",
                "tipo_evento": tipo_evento, "estado_incidencia": estado_estadia,
                "evento_id": evento.get("evento_id"), "en": ahora,
            }
        if via:
            for marca in marcas.values():
                marca["via"] = via
        with bloqueo_sesion(
            repositorio.raiz, f"mobile_{envio_id}", tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
        ):
            actual = repositorio.cargar(envio_id)
            actual["eventos_canonicos"] = {**(actual.get("eventos_canonicos") or {}), **marcas}
            repositorio.guardar(envio_id, actual)
        salida.append({"envio_id": envio_id, "numero_transporte": transporte, "eventos": marcas})
    return salida


def _sincronizar_contrato_v2(repositorio: "RepositorioEnviosMobile", envio_id: str, *, dataset: Path | None) -> None:
    """Tras procesar CUALQUIER envío: eventos canónicos pendientes y
    evidencias firmadas pendientes. Best-effort: un fallo aquí nunca pierde
    ni duplica el envío -- queda anotado en el propio envío."""
    intento: dict[str, object] = {"intentado_en": datetime.now(timezone.utc).isoformat()}
    try:
        intento["eventos"] = registrar_eventos_canonicos_mobile(repositorio)
    except Exception as error:
        intento["error_eventos"] = f"{type(error).__name__}: {error}"
    try:
        intento["observaciones"] = registrar_observaciones_canonicas_mobile(repositorio)
    except Exception as error:
        intento["error_observaciones"] = f"{type(error).__name__}: {error}"
    if dataset:
        try:
            intento["evidencias"] = reintentar_evidencias_firmadas_pendientes(repositorio, dataset=dataset)
        except Exception as error:
            intento["error_evidencias"] = f"{type(error).__name__}: {error}"
    if "error_eventos" not in intento and "error_evidencias" not in intento:
        return  # nada que anotar: sin escrituras ni locks extra
    try:
        with bloqueo_sesion(
            repositorio.raiz, f"mobile_{envio_id}", tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
        ):
            registro = repositorio.cargar(envio_id)
            registro["sincronizacion_contrato_v2"] = {
                k: v for k, v in intento.items() if k in ("intentado_en", "error_eventos", "error_evidencias")
            }
            repositorio.guardar(envio_id, registro)
    except (SesionOcupadaError, OSError, ValueError):
        pass


def _huella_dataset(dataset: Path) -> str | None:
    try:
        return hashlib.sha256(Path(dataset).read_bytes()).hexdigest()
    except OSError:
        return None


def _converger_envios_tras_reporte(repositorio: "RepositorioEnviosMobile", envio_id: str, *, dataset: Path) -> bool:
    """Bloque CONVERGENCIA MOBILE POST-REPORTE -- caso real 475222 (envío
    6bcf5dcd, 2026-10-02; antes 475208/475209): la guía se procesó con
    `indicador_revision=REVISAR` (OBRA_DESTINO_SIN_CORROBORAR) y el envío
    quedó REQUIERE_REVISION; segundos después la batería de
    `revalidar_y_regenerar_reporte` resolvió la fila (indicador OK, viaje
    CONFIRMADO), pero el estado del envío ya se había derivado ANTES de esa
    batería y nadie volvía a mirarlo -- Desktop lo seguía mostrando en
    revisión hasta que "Refrescar datos" corría `reconciliar_estado_
    derivado` (que sí revalida Mobile después de su batería).

    Misma regla que esa reconciliación ("Mobile debe leer el indicador YA
    convergido en esta misma pasada"): se revalida la asociación/estado
    sobre la fila ya resuelta. Si esa convergencia escribe el dataset
    (p. ej. transporte resuelto por respaldo de lote), el reporte publicado
    quedó viejo y se regenera UNA vez más -- nunca más de una: cualquier
    resto lo toma la próxima pasada natural, sin bucles."""
    huella_antes = _huella_dataset(dataset)
    _revalidar_asociacion_diagnosticable(repositorio, envio_id, dataset=dataset)
    if _huella_dataset(dataset) == huella_antes:
        return True
    return _regenerar_reporte_tras_envio_mobile(repositorio, envio_id)


def procesar_y_revalidar_envio_mobile(
    repositorio: "RepositorioEnviosMobile", envio_id: str, *, dataset: Path, carpeta_catalogos,
    proveedor_ocr: object | None = None,
    diferir_reconciliacion_bandeja: bool = False,
) -> dict[str, bool]:
    """Punto de entrada único para "qué pasa después de recibir un envío
    Mobile", sea que haya llegado por `POST /api/mobile/envios` (LAN,
    `servidor_mobile.py`) o por el consumidor PULL local (`atlas_core.
    mobile_sync_cliente`, Bloque MOBILE SINCRONIZACIÓN PULL V1). Procesa
    (OCR/B1/asociación) y, en el MISMO hilo llamante, reintenta la
    asociación de hermanos causales que hubieran quedado SIN_ASOCIACION/
    PROPUESTA_REQUIERE_REVISION, y siempre reconcilia el reporte/`estado_
    operacion.json` al final -- incluso si el paso de revalidación de
    asociación falló (ver `_revalidar_asociacion_diagnosticable`)."""
    # Un envío que sobrevivió una caída puede haber quedado en PROCESANDO
    # después de escribir el dataset, o haber terminado el documento antes
    # de caer durante la reconciliación. Reanudar sólo procesa de nuevo los
    # dos estados incompletos; la inserción documental ya protege el mismo
    # identificador mobile/<envio_id>/<archivo> bajo su lock común.
    registro = repositorio.cargar(envio_id)
    if registro.get("estado") in ("RECIBIDO", "PROCESANDO"):
        argumentos_procesamiento = {
            "dataset": dataset,
            "carpeta_catalogos": carpeta_catalogos,
        }
        # No alterar la firma efectiva de sustitutos previos: proveedor y
        # diferimiento sólo se pasan cuando de verdad se usan (LAN, pruebas
        # que sustituyen esta función quedan idénticos).
        if proveedor_ocr is not None:
            argumentos_procesamiento["proveedor_ocr"] = proveedor_ocr
        if diferir_reconciliacion_bandeja:
            argumentos_procesamiento["diferir_reconciliacion_bandeja"] = True
        registro = procesar_envio_mobile(repositorio, envio_id, **argumentos_procesamiento)
    if registro.get("estado") == "ERROR":
        # ERROR es un resultado funcional persistido, no una interrupción:
        # nunca se reintenta como si fuera RECIBIDO/PROCESANDO.
        return {"procesamiento_ok": False, "reconciliacion_ok": False}
    if dataset:
        _revalidar_asociacion_diagnosticable(repositorio, envio_id, dataset=dataset)
    reconciliacion_ok = _regenerar_reporte_tras_envio_mobile(repositorio, envio_id)
    if dataset and reconciliacion_ok:
        reconciliacion_ok = _converger_envios_tras_reporte(repositorio, envio_id, dataset=dataset)
    # Bloque MOBILE CONTRATO V2 -- DESPUÉS del reporte: los eventos
    # canónicos se enriquecen con el `viajes.csv` vigente.
    _sincronizar_contrato_v2(repositorio, envio_id, dataset=dataset)
    return {"procesamiento_ok": True, "reconciliacion_ok": reconciliacion_ok}


def _solicitud_reconciliacion_bandeja(registro: Mapping[str, object]) -> dict[str, object]:
    """Constancia persistida de que este envío dejó su bandeja focal
    pendiente de reconciliar. Un reproceso del mismo envío la renueva
    (nuevo `solicitud_id`) sin perder el historial de intentos."""
    previa = dict(registro.get("reconciliacion_bandeja") or {})
    return {
        "estado": "PENDIENTE",
        "solicitud_id": secrets.token_hex(8),
        "solicitada_en": datetime.now(timezone.utc).isoformat(),
        "intentos": int(previa.get("intentos") or 0),
    }


def reconciliar_bandeja_diferida_mobile(
    repositorio: "RepositorioEnviosMobile", *, raiz_atlas: str | Path,
    reconciliador: Callable[..., object] | None = None,
) -> dict[str, object]:
    """Ejecuta UNA vez la reconciliación focal de la bandeja que los
    envíos procesados con `diferir_reconciliacion_bandeja=True` dejaron
    PENDIENTE (P0 BLOQUEO MOBILE).

    - Sin envíos PENDIENTE no hace nada (idempotente).
    - Si la reconciliación falla, ningún envío se marca COMPLETADA: quedan
      PENDIENTE con `intentos`/`ultimo_error`, y la próxima pasada (o una
      corrida posterior a una interrupción) la vuelve a ejecutar.
    - Sólo marca COMPLETADA, bajo el lock por envío, la MISMA solicitud
      que vio al empezar (`solicitud_id`): una renovada mientras corría
      (reproceso concurrente) sigue PENDIENTE. No depende del reloj.
    - Nunca toca `estado` del envío ni la confirmación Cloud."""
    pendientes = [
        registro for registro in repositorio.historial()
        if (registro.get("reconciliacion_bandeja") or {}).get("estado") == "PENDIENTE"
    ]
    if not pendientes:
        return {"ejecutada": False, "pendientes": 0}
    if reconciliador is None:
        from atlas_core.revalidacion_documental import reconciliar_bandeja_decisiones as reconciliador
    vistas = {
        str(registro.get("envio_id", "")): (registro.get("reconciliacion_bandeja") or {}).get("solicitud_id")
        for registro in pendientes
    }
    error: str | None = None
    try:
        dataset = Path(raiz_atlas) / 'operacion/actual/analisis_completo_guias.csv'
        guias, _ = _alcance_causal_mobile(repositorio, set(vistas), dataset)
        with alcance_guias(dataset, guias):
            reconciliador(raiz_atlas=Path(raiz_atlas), guias_objetivo=guias)
    except Exception as exc:  # la bandeja vigente queda intacta; se reintenta después
        error = f"{type(exc).__name__}: {exc}"
    fin = datetime.now(timezone.utc).isoformat()
    marcados: list[str] = []
    for envio_id, solicitud_vista in vistas.items():
        try:
            with bloqueo_sesion(
                repositorio.raiz, f"mobile_{envio_id}",
                tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
            ):
                registro = repositorio.cargar(envio_id)
                solicitud = dict(registro.get("reconciliacion_bandeja") or {})
                if solicitud.get("estado") != "PENDIENTE":
                    continue
                solicitud["intentos"] = int(solicitud.get("intentos") or 0) + 1
                solicitud["ultimo_intento_en"] = fin
                if error is not None:
                    solicitud["ultimo_error"] = error
                elif solicitud_vista and solicitud.get("solicitud_id") == solicitud_vista:
                    solicitud.update({"estado": "COMPLETADA", "completada_en": fin})
                    solicitud.pop("ultimo_error", None)
                    marcados.append(envio_id)
                registro["reconciliacion_bandeja"] = solicitud
                repositorio.guardar(envio_id, registro)
        except SesionOcupadaError:
            continue  # otra operación sostiene el envío: sigue PENDIENTE
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            continue  # constancia ilegible: sigue PENDIENTE, nunca COMPLETADA a ciegas
    return {
        "ejecutada": error is None, "pendientes": len(pendientes),
        "completados": marcados, "error": error,
    }
