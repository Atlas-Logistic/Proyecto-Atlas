"""Resolución centralizada de la raíz de datos operativos portables de Atlas.

INFRAESTRUCTURA S2 / S2.1 -- decisión permanente de arquitectura:

    código = GitHub; estado operativo portable = raíz Atlas sincronizada
    por Drive; secretos = almacenamiento local seguro (variables de
    entorno), nunca Drive ni Git.

Este módulo es el ÚNICO lugar que debe conocer CÓMO se resuelve esa raíz.
El resto de Atlas solo pide subcarpetas (`ruta_catalogos_privados()`,
`ruta_cache(...)`, etc.) y nunca construye la ruta a mano ni asume una
letra de unidad o un usuario de Windows concreto.

Orden de resolución (funciona igual en casa y en oficina, sin importar
el usuario de Windows, la letra de unidad de Drive ni dónde esté
clonado el repo):

1. Argumento explícito `override` (para CLIs y tests).
2. Variable de entorno ``ATLAS_DATA_DIR``.
3. Autodetección de SOLO LECTURA de una carpeta ``Atlas`` dentro de
   Google Drive -- nunca crea, mueve ni borra nada durante la
   autodetección; si no encuentra evidencia real en el filesystem
   devuelve ``None`` en lugar de inventar una ruta.
4. Fallback local relativo al directorio de trabajo (uso de
   desarrollo/tests; nunca escribe en el Drive real).

Los tests deben aislar este módulo del entorno real (ver
``tests/conftest.py``): sin eso, un ATLAS_DATA_DIR heredado del shell o
una autodetección real de Drive en la máquina de desarrollo podría
hacer que las pruebas escriban fuera de ``tmp_path``.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import socket
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

VARIABLE_ENTORNO = "ATLAS_DATA_DIR"
NOMBRE_RAIZ_ATLAS = "Atlas"
NOMBRES_CARPETA_MI_UNIDAD = ("Mi unidad", "My Drive")

# Fallback de desarrollo/tests -- relativo al cwd, igual de "local y
# regenerable" que el histórico `Path("output")`/`Path("catalogos")` de
# Atlas antes de S2. Nunca representa una ruta de Drive real.
FALLBACK_LOCAL = Path(".atlas_local")

# C: es casi siempre el disco de sistema en Windows; Drive for Desktop
# monta "Mi unidad"/"My Drive" en otra letra (histéricamente D:-Z:).
_LETRAS_UNIDAD = "DEFGHIJKLMNOPQRSTUVWXYZ"


def autodetectar_raiz_drive() -> Path | None:
    """Busca ``<unidad>:\\{Mi unidad|My Drive}\\Atlas`` en este PC.

    Puramente de lectura: solo confirma que la carpeta ya existe en el
    filesystem. Nunca crea, mueve ni borra nada. Devuelve ``None`` si no
    hay evidencia real -- nunca "inventa" una ruta de Drive.
    """
    candidatos: list[Path] = []
    for letra in _LETRAS_UNIDAD:
        base = Path(f"{letra}:/")
        try:
            if not base.exists():
                continue
        except OSError:
            continue
        for nombre in NOMBRES_CARPETA_MI_UNIDAD:
            candidato = base / nombre / NOMBRE_RAIZ_ATLAS
            if candidato.is_dir():
                candidatos.append(candidato)
    # Compatibilidad con el cliente de escritorio antiguo de Google
    # Drive (sincronización directa a una carpeta bajo el perfil).
    perfil = os.environ.get("USERPROFILE") or str(Path.home())
    for nombre in ("Google Drive", "GoogleDrive"):
        candidato = Path(perfil) / nombre / NOMBRE_RAIZ_ATLAS
        if candidato.is_dir():
            candidatos.append(candidato)
    return candidatos[0] if candidatos else None


def resolver_raiz_atlas(override: str | Path | None = None) -> Path:
    """Resuelve la raíz portable de datos operativos de Atlas.

    Ver el orden de prioridad documentado en el módulo. Nunca crea la
    carpeta -- solo calcula la ruta; quien escribe es responsable de
    crear subcarpetas con ``mkdir(parents=True, exist_ok=True)``.
    """
    if override not in (None, ""):
        return Path(override).expanduser()
    valor_env = os.environ.get(VARIABLE_ENTORNO)
    if valor_env:
        return Path(valor_env).expanduser()
    detectada = autodetectar_raiz_drive()
    if detectada is not None:
        return detectada
    return FALLBACK_LOCAL


def ruta_operacion(subcarpeta: str = "", *, raiz: Path | None = None) -> Path:
    base = (raiz if raiz is not None else resolver_raiz_atlas()) / "operacion"
    return (base / subcarpeta) if subcarpeta else base


def ruta_catalogos_privados(*, raiz: Path | None = None) -> Path:
    return (raiz if raiz is not None else resolver_raiz_atlas()) / "catalogos_privados"


def ruta_cache(subcarpeta: str, *, raiz: Path | None = None) -> Path:
    return (raiz if raiz is not None else resolver_raiz_atlas()) / "cache" / subcarpeta


def ruta_reportes(subcarpeta: str = "actual", *, raiz: Path | None = None) -> Path:
    return (raiz if raiz is not None else resolver_raiz_atlas()) / "reportes" / subcarpeta


def ruta_respaldos(*, raiz: Path | None = None) -> Path:
    return (raiz if raiz is not None else resolver_raiz_atlas()) / "respaldos"


def ruta_datos_privados(subcarpeta: str = "", *, raiz: Path | None = None) -> Path:
    base = (raiz if raiz is not None else resolver_raiz_atlas()) / "datos_privados"
    return (base / subcarpeta) if subcarpeta else base


def ruta_coordinacion(*, raiz: Path | None = None) -> Path:
    return (raiz if raiz is not None else resolver_raiz_atlas()) / "coordinacion"


# INFRAESTRUCTURA S2.2 -- manifiesto de operación vigente, contrato
# compartido con Atlas Desktop (ver `estado_operacion.js` en el repo
# Atlas-Viajes-Desktop y `docs/CONTRATO_ESTADO_OPERACION_PORTABLE.md`,
# versionado en ambos repos). Un único archivo pequeño, con escritura
# atómica, en vez de que cada lado adivine "la carpeta con timestamp más
# reciente" -- eso podría seleccionar un reporte incompleto o promover
# por accidente algo de `historico_pre_infra_s2/`.
VERSION_SCHEMA_ESTADO_OPERACION = 1
RUTA_RELATIVA_MANIFIESTO_OPERACION = Path("operacion") / "actual" / "estado_operacion.json"


def _ruta_relativa_segura(raiz: Path, ruta: str | Path) -> Path | None:
    """``ruta`` relativa a ``raiz``, o ``None`` si cae fuera de ``raiz``.

    Nunca se acepta silenciosamente una ruta fuera de la raíz portable en
    el manifiesto -- evita publicar un manifiesto "mentiroso" que apunte
    a un CSV/reporte que en realidad vive fuera de Drive.
    """
    raiz_resuelta = Path(raiz).resolve()
    ruta_resuelta = Path(ruta).resolve()
    try:
        return ruta_resuelta.relative_to(raiz_resuelta)
    except ValueError:
        return None


from atlas_core.medicion_etapas import en_etapa as _en_etapa  # P0 14/12: sólo mide (sin efecto fuera de medir())
@_en_etapa('persistencia.estado_operacion')
def escribir_estado_operacion(
    *,
    reporte_vigente: str | Path,
    dataset_operacional: str | Path | None = None,
    decisiones_pendientes: str | Path | None = None,
    origen: str | None = None,
    version_estado_derivado: int | None = None,
    versiones_capacidades: dict[str, int] | None = None,
    dataset_sha256: str | None = None,
    huella_filas_dataset: str | None = None,
    firma_bateria_compartida: str | None = None,
    raiz: Path | None = None,
    reloj: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> Path | None:
    """Publica/actualiza el manifiesto de operación vigente.

    Best-effort y deliberadamente silencioso ante rutas fuera de la raíz
    portable (devuelve ``None`` sin lanzar) -- generar un reporte fuera
    de ``ATLAS_DATA_DIR`` (uso local/de desarrollo) sigue funcionando
    exactamente igual que antes de S2.2, simplemente no publica
    manifiesto. Escritura atómica (ver `escribir_json_atomico`).
    """
    raiz_efectiva = raiz if raiz is not None else resolver_raiz_atlas()
    ruta_reporte_relativa = _ruta_relativa_segura(raiz_efectiva, reporte_vigente)
    if ruta_reporte_relativa is None:
        return None
    # Bloque PUBLICACIÓN / RECONCILIACIÓN DEL DROP -- causa raíz real
    # (lote de 10 guías): `contenido` se arma de cero en cada llamada, así
    # que un publicador que NO conoce `version_estado_derivado` (p. ej.
    # `generar_reporte_viajes.py`, el 1er reporte del ingreso Desktop, o
    # `revalidar_y_regenerar_reporte`) BORRABA el campo -- y la siguiente
    # `reconciliar_estado_derivado` leía `version_estado_derivado=0`,
    # tratando un dataset ya vigente como una migración completa v0->N
    # sobre TODAS las filas históricas. Cuando el llamador no pasa
    # `version_estado_derivado` se ARRASTRA el del manifiesto actual --
    # `reconciliar_estado_derivado` (el único dueño real del campo)
    # siempre lo pasa explícito, así que sigue mandando cuando de verdad
    # migra. `huella_filas_dataset` NO se arrastra: su ausencia ya tiene
    # un fallback definido (`dataset_sha256` histórico, ver
    # `revalidar_y_regenerar_reporte`) y arrastrar un valor viejo tras un
    # cambio real de dataset sería peor que omitirlo.
    if version_estado_derivado is None:
        _previo = leer_estado_operacion(raiz=raiz_efectiva) or {}
        if isinstance(_previo.get("version_estado_derivado"), int):
            version_estado_derivado = _previo["version_estado_derivado"]
    # `versiones_capacidades` (Bloque REEVALUACIÓN RETROACTIVA UNIVERSAL):
    # mismo criterio de arrastre que `version_estado_derivado` -- un
    # publicador que no lo conoce (1er reporte del ingreso, revalidar_y_
    # regenerar_reporte) NUNCA debe borrarlo; su dueño real es
    # `reconciliar_estado_derivado`, que siempre lo pasa explícito cuando
    # de verdad estampa.
    if versiones_capacidades is None:
        _previo_cap = leer_estado_operacion(raiz=raiz_efectiva) or {}
        _vc = _previo_cap.get("versiones_capacidades")
        if isinstance(_vc, dict):
            versiones_capacidades = {str(k): int(v) for k, v in _vc.items() if isinstance(v, int)}
    ruta_dataset_relativa = None
    if dataset_operacional is not None:
        ruta_dataset_relativa = _ruta_relativa_segura(raiz_efectiva, dataset_operacional)
        if ruta_dataset_relativa is None:
            return None
    ruta_decisiones_relativa = None
    if decisiones_pendientes is not None:
        ruta_decisiones_relativa = _ruta_relativa_segura(
            raiz_efectiva, decisiones_pendientes
        )
        if ruta_decisiones_relativa is None:
            return None
    contenido = {
        "schema_version": VERSION_SCHEMA_ESTADO_OPERACION,
        "reporte_vigente": ruta_reporte_relativa.as_posix(),
        "dataset_operacional": ruta_dataset_relativa.as_posix() if ruta_dataset_relativa else None,
        "decisiones_pendientes": (
            ruta_decisiones_relativa.as_posix() if ruta_decisiones_relativa else None
        ),
        "fecha_actualizacion": reloj().astimezone(timezone.utc).isoformat(),
        "origen": origen,
    }
    if version_estado_derivado is not None:
        contenido["version_estado_derivado"] = version_estado_derivado
    if versiones_capacidades is not None:
        contenido["versiones_capacidades"] = dict(versiones_capacidades)
    # Bloque R2.5 -- huella del dataset operacional en el momento en que
    # ESTE `reporte_vigente` se generó a partir de él. `atlas:cargar-
    # automatico` (Desktop) la compara contra el hash ACTUAL del dataset
    # en cada carga (ver `reconciliacion_estado_derivado.reconciliar_
    # estado_derivado`) -- si difieren, el dataset cambió (p. ej. una
    # decisión humana aplicada) DESPUÉS de que este reporte se generó, y
    # el reporte se regenera antes de mostrarse. Sin esto, `viajes.csv`
    # podía quedar publicando un estado operacional (destino/km/tiempo/
    # bandeja) obsoleto indefinidamente entre corridas de procesamiento
    # de imágenes nuevas -- la única otra vía que ya regeneraba el
    # reporte (caso real 464264: "Revisión de Atlas" en 0 pero el reporte
    # seguía mostrando el destino/ruta de antes de la decisión).
    if dataset_sha256 is not None:
        contenido["dataset_sha256"] = dataset_sha256
    # Hallazgo Codex (diff Mobile -> reporte Desktop, 2da ronda) -- campo
    # SEPARADO y ADITIVO, nunca reemplaza ni reinterpreta `dataset_sha256`
    # de arriba (que sigue siendo, exactamente igual que siempre, el hash
    # binario de los BYTES crudos del archivo -- `reconciliar_estado_
    # derivado` y cualquier consumidor histórico lo siguen leyendo tal
    # cual, sin ningún cambio de formato). Esta huella es una
    # comparación SEMÁNTICA por filas (vía `_leer_filas`, que tolera una
    # línea en blanco inerte al final igual que el resto de las
    # revalidaciones) que sólo usa `revalidar_y_regenerar_reporte` para
    # decidir si de verdad hace falta regenerar -- un manifiesto legacy
    # que nunca pasó por esta función (p. ej. escrito sólo por
    # `reconciliar_estado_derivado`) simplemente no trae esta clave, y
    # ese caso se sigue resolviendo con el `dataset_sha256` histórico
    # (ver `revalidacion_documental.revalidar_y_regenerar_reporte`).
    if huella_filas_dataset is not None:
        contenido["huella_filas_dataset"] = huella_filas_dataset
    # Bloque P1 ELIMINAR DOBLE RECONCILIACIÓN -- a diferencia de
    # `version_estado_derivado`/`versiones_capacidades` de arriba, este
    # campo NUNCA se arrastra desde el manifiesto previo cuando el
    # llamador no lo pasa: sólo `revalidar_y_regenerar_reporte` (Fase 1)
    # lo escribe, justo después de correr su batería compartida contra el
    # dataset ya final. Cualquier otra escritura (incluida la que hace
    # `reconciliar_estado_derivado`/Fase 2 al terminar, o cualquier otro
    # publicador que no conozca este campo) simplemente lo omite -- así
    # la oportunidad de omitir la batería compartida existe sólo para la
    # Fase 2 que corre INMEDIATAMENTE después de esa Fase 1, nunca
    # sobrevive a una reconciliación posterior. Ver
    # `atlas_core.frescura_reconciliacion` para el contrato completo.
    if firma_bateria_compartida is not None:
        contenido["firma_bateria_compartida"] = firma_bateria_compartida
    ruta_manifiesto = raiz_efectiva / RUTA_RELATIVA_MANIFIESTO_OPERACION
    escribir_json_atomico(ruta_manifiesto, contenido)
    # Publicación rotativa (ver `atlas_core.publicacion_reportes`): sin
    # efecto fuera de `reportes/vigentes`; jamás impide publicar.
    try:
        from atlas_core.publicacion_reportes import tras_publicar_reporte_vigente
        tras_publicar_reporte_vigente(raiz_efectiva, raiz_efectiva / ruta_reporte_relativa)
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("Fallo tras publicar el reporte vigente rotativo")
    return ruta_manifiesto


def leer_estado_operacion(*, raiz: Path | None = None) -> dict | None:
    """Lee el manifiesto de operación vigente, o ``None`` si no existe/es inválido.

    Nunca lanza por un manifiesto ausente o corrupto -- ausencia es un
    caso válido (operación aún no importada/generada).
    """
    raiz_efectiva = raiz if raiz is not None else resolver_raiz_atlas()
    ruta_manifiesto = raiz_efectiva / RUTA_RELATIVA_MANIFIESTO_OPERACION
    if not ruta_manifiesto.is_file():
        return None
    try:
        contenido = json.loads(ruta_manifiesto.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(contenido, dict) or contenido.get("schema_version") != VERSION_SCHEMA_ESTADO_OPERACION:
        return None
    return contenido


def escribir_json_atomico(ruta: str | Path, contenido: object) -> None:
    """Escribe JSON vía temp-file + ``os.replace``.

    Mismo patrón ya usado por ``RepositorioRutas``/``RepositorioTelemetria``
    -- nunca deja un archivo truncado si el proceso muere a mitad de
    escritura; ``os.replace`` es una operación atómica a nivel de
    filesystem.
    """
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=ruta.parent,
            prefix=f".{ruta.name}.", suffix=".tmp", delete=False,
        ) as archivo:
            temporal = Path(archivo.name)
            try:
                json.dump(contenido, archivo, ensure_ascii=False, indent=2)
            except UnicodeEncodeError:
                # Caso real 474823: un surrogate suelto abortaba la escritura
                # UTF-8. Se reescribe el temporal saneando sólo lo inválido
                # (U+FFFD, con trazabilidad en el log).
                from atlas_core.texto_unicode import sanear_texto
                archivo.seek(0)
                archivo.truncate()
                archivo.write(sanear_texto(json.dumps(contenido, ensure_ascii=False, indent=2), ubicacion=ruta.name))
            archivo.write("\n")
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(temporal, ruta)
    except BaseException:
        if temporal is not None:
            temporal.unlink(missing_ok=True)
        raise


class SesionOcupadaError(RuntimeError):
    """Otra sesión de Atlas ya sostiene el bloqueo para esta operación."""


@contextlib.contextmanager
def bloqueo_sesion(
    directorio: str | Path,
    nombre: str,
    *,
    tiempo_expiracion_segundos: float = 6 * 3600,
) -> Iterator[None]:
    """Lock simple basado en archivo -- evita que dos Atlas se pisen.

    No es infraestructura distribuida: crea ``<directorio>/.atlas_lock_<nombre>``
    con ``open(..., "x")`` (falla si ya existe). Si el lock existente es
    más viejo que ``tiempo_expiracion_segundos`` se trata como huérfano
    (un proceso anterior murió sin liberarlo) y se reemplaza en vez de
    bloquear para siempre.
    """
    directorio = Path(directorio)
    directorio.mkdir(parents=True, exist_ok=True)
    ruta_lock = directorio / f".atlas_lock_{nombre}"
    _adquirir(ruta_lock, tiempo_expiracion_segundos)
    try:
        yield
    finally:
        ruta_lock.unlink(missing_ok=True)


def _adquirir(ruta_lock: Path, tiempo_expiracion_segundos: float) -> None:
    info = json.dumps(
        {"pid": os.getpid(), "host": socket.gethostname(), "adquirido_en": time.time()}
    )
    try:
        with open(ruta_lock, "x", encoding="utf-8") as archivo:
            archivo.write(info)
        return
    except FileExistsError:
        pass
    try:
        edad = time.time() - ruta_lock.stat().st_mtime
    except OSError:
        edad = float("inf")
    if edad <= tiempo_expiracion_segundos:
        raise SesionOcupadaError(
            f"Bloqueo activo en {ruta_lock} (edad {edad:.0f}s); "
            "otra sesión de Atlas puede estar escribiendo la misma operación."
        )
    # Lock huérfano (más viejo que el umbral): un proceso anterior murió
    # sin liberarlo. Se reemplaza en vez de bloquear para siempre.
    ruta_lock.unlink(missing_ok=True)
    with open(ruta_lock, "x", encoding="utf-8") as archivo:
        archivo.write(info)
