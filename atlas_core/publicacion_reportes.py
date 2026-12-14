"""Publicación del reporte vigente sin un snapshot permanente por cada cambio.

Cada ingreso Mobile, revalidación, acción operacional, mantenimiento o
reconciliación publicaba un ``reportes/<carpeta>/viajes.csv`` completo
(~7,4 MB) que nunca se borraba: 30-40 por día. Sólo el último es necesario
para operar (Desktop, MBT, consultas y Mobile lo leen vía
``estado_operacion.reporte_vigente``). Los anteriores eran, además, la única
fuente del lector histórico de relaciones.

Modos (``reportes/vigentes/publicacion.json``; ausente = ``snapshots``):

* ``snapshots``: exactamente el comportamiento anterior.
* ``rotativo``: los productores automáticos publican en
  ``reportes/vigentes/<misma carpeta>/`` (dentro de ``reportes/``, que la
  custodia Cloud excluye; el lector histórico sólo recorre un nivel y no lo
  ve). Tras publicar, la evidencia de ese ``viajes.csv`` se captura en el
  registro de relaciones, y el consumidor la suma a la de los reportes
  históricos: el lector no pierde nada aunque ya no haya snapshot. Se
  conservan las ``conservar`` publicaciones más recientes y la vigente; las
  demás se podan sólo si su evidencia quedó capturada o preservada. Si la
  captura falla, el reporte se copia como snapshot permanente.

El modo rotativo exige un registro legible; si deja de serlo, los
productores vuelven solos a ``snapshots``. Un snapshot permanente se puede
pedir explícitamente (``snapshot_explicito``) y ``generar_reporte_viajes.py``
sigue escribiendo exactamente donde se le indique. Nunca se tocan los
reportes históricos ya existentes.
"""
from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path

from atlas_core.almacenamiento_portable import escribir_json_atomico, leer_estado_operacion

CARPETA_VIGENTES = "vigentes"
ARCHIVO_CONFIGURACION = "publicacion.json"
MARCADOR = "publicacion_rotativa.json"
MODO_SNAPSHOTS = "snapshots"
MODO_ROTATIVO = "rotativo"
CONSERVAR_DEFECTO = 3
CONSERVAR_MINIMO = 2

log = logging.getLogger(__name__)

# Publicaciones capturadas por ESTE proceso: su segmento del diario puede no
# estar confirmado aún en Cloud (se confirma al cerrar el turno). Si el turno
# cae y otro equipo releva, ese segmento va a cuarentena local; por eso nunca
# se podan en el mismo proceso que las capturó.
_CAPTURADAS_EN_PROCESO: set[str] = set()


def raiz_vigentes(raiz: str | Path) -> Path:
    return Path(raiz) / "reportes" / CARPETA_VIGENTES


def ruta_configuracion(raiz: str | Path) -> Path:
    return raiz_vigentes(raiz) / ARCHIVO_CONFIGURACION


def leer_configuracion(raiz: str | Path) -> dict[str, object]:
    """Ausente o inválida = ``snapshots`` (comportamiento anterior)."""
    defecto: dict[str, object] = {"modo": MODO_SNAPSHOTS, "conservar": CONSERVAR_DEFECTO}
    try:
        valor = json.loads(ruta_configuracion(raiz).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return defecto
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {**defecto, "error": "CONFIGURACION_ILEGIBLE"}
    if not isinstance(valor, dict) or valor.get("modo") not in (MODO_SNAPSHOTS, MODO_ROTATIVO):
        return {**defecto, "error": "CONFIGURACION_INVALIDA"}
    conservar = valor.get("conservar", CONSERVAR_DEFECTO)
    if not isinstance(conservar, int) or isinstance(conservar, bool) or conservar < CONSERVAR_MINIMO:
        return {**defecto, "error": "CONFIGURACION_INVALIDA"}
    return {"modo": valor["modo"], "conservar": conservar}


def _registro_legible(raiz: str | Path) -> bool:
    from atlas_core.registro_relaciones_operacionales import estado_registro
    return bool(estado_registro(raiz).get("legible"))


def modo_efectivo(raiz: str | Path) -> str:
    """Rotativo sólo si está configurado Y el registro puede capturar evidencia."""
    if leer_configuracion(raiz)["modo"] != MODO_ROTATIVO:
        return MODO_SNAPSHOTS
    return MODO_ROTATIVO if _registro_legible(raiz) else MODO_SNAPSHOTS


def ruta_reporte_automatico(raiz: str | Path, nombre_carpeta: str) -> Path:
    """Carpeta de salida para un productor automático del reporte vigente."""
    base = Path(raiz) / "reportes"
    if nombre_carpeta == CARPETA_VIGENTES:
        raise ValueError(f"nombre de carpeta reservado: {nombre_carpeta}")
    if modo_efectivo(raiz) == MODO_ROTATIVO:
        return base / CARPETA_VIGENTES / nombre_carpeta
    return base / nombre_carpeta


def _es_rotativo(raiz: Path, reporte: Path) -> bool:
    try:
        return reporte.resolve().parent == raiz_vigentes(raiz).resolve()
    except OSError:
        return False


def _leer_marcador(carpeta: Path) -> dict[str, object]:
    try:
        valor = json.loads((carpeta / MARCADOR).read_text(encoding="utf-8"))
        return valor if isinstance(valor, dict) else {}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat()


def _preservar_como_snapshot(raiz: Path, reporte: Path) -> str | None:
    destino = raiz / "reportes" / reporte.name
    if not destino.exists():
        shutil.copytree(reporte, destino, ignore=shutil.ignore_patterns(MARCADOR))
    return destino.relative_to(raiz).as_posix() if (destino / "viajes.csv").is_file() else None


def tras_publicar_reporte_vigente(raiz: str | Path, reporte: str | Path) -> dict[str, object]:
    """Gancho de ``escribir_estado_operacion``: no hace nada fuera de
    ``reportes/vigentes``. Captura una vez la evidencia del reporte y poda."""
    raiz, reporte = Path(raiz), Path(reporte)
    if not _es_rotativo(raiz, reporte) or not (reporte / "viajes.csv").is_file():
        return {"aplica": False}
    marcador = _leer_marcador(reporte)
    if not (marcador.get("capturado") or marcador.get("preservado_en")):
        from atlas_core.registro_relaciones_operacionales import RegistroRelacionesError, capturar_reporte_publicado
        marcador = {"publicado_en": marcador.get("publicado_en") or _ahora()}
        try:
            marcador.update({"capturado": True, **capturar_reporte_publicado(raiz, reporte / "viajes.csv")})
            _CAPTURADAS_EN_PROCESO.add(_identidad_carpeta(reporte))
        except (RegistroRelacionesError, OSError, ValueError) as error:
            # Sin captura, la evidencia queda donde el lector histórico la lee.
            marcador.update({"capturado": False, "motivo": getattr(error, "codigo", type(error).__name__)})
            try:
                marcador["preservado_en"] = _preservar_como_snapshot(raiz, reporte)
            except OSError as error_copia:
                marcador["error_preservacion"] = str(error_copia)
        escribir_json_atomico(reporte / MARCADOR, marcador)
    return {"aplica": True, **marcador, "poda": podar_vigentes(raiz)}


def _identidad_carpeta(carpeta: Path) -> str:
    try:
        return str(carpeta.resolve())
    except OSError:
        return str(carpeta)


def _evidencia_en_registro(raiz: Path, carpeta: Path) -> bool:
    """La evidencia de esa publicación está en el registro TAL COMO ESTÁ AHORA
    (tras la alineación con Cloud). Si falta (p. ej. su segmento quedó en
    cuarentena tras un relevo), se vuelve a capturar en este turno y se
    conserva la carpeta: nunca se borra evidencia que sólo existe en ella."""
    from atlas_core import registro_relaciones_operacionales as registro
    leido = registro._leer_reporte(carpeta / "viajes.csv")
    if leido is None:
        return False
    try:
        presentes = {registro._clave(r) for r in registro.leer_relaciones(raiz)}
    except registro.RegistroRelacionesError:
        return False
    if all(registro._clave(r) in presentes for r in leido[2]):
        return True
    try:
        registro.capturar_reporte_publicado(raiz, carpeta / "viajes.csv")
        _CAPTURADAS_EN_PROCESO.add(_identidad_carpeta(carpeta))
    except (registro.RegistroRelacionesError, OSError, ValueError):
        pass
    return False


def podar_vigentes(raiz: str | Path, *, conservar: int | None = None) -> dict[str, object]:
    """Borra publicaciones rotativas antiguas, nunca la vigente, nunca una sin
    evidencia capturada/preservada, nunca nada fuera de ``reportes/vigentes``.
    Una capturada (no preservada como snapshot) sólo se borra si NO la capturó
    este proceso y su evidencia está en el registro vigente."""
    raiz = Path(raiz)
    conservar = max(int(conservar or leer_configuracion(raiz)["conservar"]), CONSERVAR_MINIMO)
    directorio = raiz_vigentes(raiz)
    estado = leer_estado_operacion(raiz=raiz) or {}
    vigente = str(estado.get("reporte_vigente") or "")
    actual = (raiz / vigente).resolve() if vigente else None
    publicadas = []
    for carpeta in directorio.iterdir() if directorio.is_dir() else []:
        marcador = _leer_marcador(carpeta) if carpeta.is_dir() else {}
        if marcador:
            publicadas.append((str(marcador.get("publicado_en", "")), carpeta.name, carpeta, marcador))
    publicadas.sort(reverse=True)
    conservadas, borradas, retenidas, a_borrar = [], [], [], []
    for indice, (_fecha, nombre, carpeta, marcador) in enumerate(publicadas):
        if indice < conservar or carpeta.resolve() == actual:
            conservadas.append(nombre)
        elif not (marcador.get("capturado") or marcador.get("preservado_en")):
            retenidas.append(nombre)  # su evidencia sólo existe aquí: nunca se borra
        elif not marcador.get("preservado_en") and (
            _identidad_carpeta(carpeta) in _CAPTURADAS_EN_PROCESO or not _evidencia_en_registro(raiz, carpeta)
        ):
            retenidas.append(nombre)  # captura aún sin confirmar en Cloud, o ausente del registro
        else:
            a_borrar.append((nombre, carpeta, marcador))
    # P1 14/12: cada baja queda registrada (ruta custodiada, confirmada con el
    # turno) ANTES de borrar; con turno, el mismo registro anota las
    # publicaciones antiguas que sólo quedan en la raíz publicada (Drive),
    # que la custodia borra allí tras confirmar. Sin registro no se borra.
    from atlas_core import retencion_reportes as retencion
    publicada = _publicada_del_turno(raiz)
    retencion_publicada: dict[str, object] = {}
    try:
        entradas = {}
        for nombre, carpeta, marcador in a_borrar:
            archivos, tamano = retencion.medir(carpeta)
            entradas[retencion.rel_baja(nombre)] = {"origen": "trabajo", "publicado_en": marcador.get("publicado_en", ""),
                                                    "archivos": archivos, "bytes": tamano}
        if publicada is not None:
            try:  # Drive desmontado o lento: la poda local sigue igual
                capturadas = {Path(c).name for c in _CAPTURADAS_EN_PROCESO}
                evaluacion = retencion.evaluar_publicada(raiz, publicada, limite=retencion.LIMITE_POR_TURNO,
                                                         excluir=capturadas | {n for n, _c, _m in a_borrar})
                for candidata in evaluacion["candidatas"]:
                    entradas.setdefault(retencion.rel_baja(candidata["nombre"]), {
                        "origen": "publicada", "publicado_en": candidata["publicado_en"],
                        "archivos": candidata["archivos"], "bytes": candidata["bytes"]})
                retencion_publicada = {"candidatas": len(evaluacion["candidatas"]),
                                       "bytes": evaluacion["bytes_recuperables"]}
            except Exception as error:  # noqa: BLE001
                log.warning("Retención: raíz publicada no evaluada: %s", error)
                retencion_publicada, publicada = {"error_publicada": str(error)}, None
        if entradas or publicada is not None:
            retencion_publicada.update(retencion.registrar_bajas(raiz, entradas, publicada=publicada))
    except Exception as error:  # noqa: BLE001 - sin registro no se borra nada; nunca impide publicar
        log.warning("Bajas de reportes no registradas; se conservan: %s", error)
        retenidas += [nombre for nombre, _c, _m in a_borrar]
        a_borrar, retencion_publicada = [], {"error": str(error)}
    for nombre, carpeta, _marcador in a_borrar:
        try:
            shutil.rmtree(carpeta)
            borradas.append(nombre)
        except OSError:  # p. ej. un lector la tiene abierta: se reintenta en la próxima publicación
            retenidas.append(nombre)
    return {"conservadas": conservadas, "borradas": borradas, "retenidas": retenidas,
            "retencion_publicada": retencion_publicada}


def _publicada_del_turno(raiz: Path) -> Path | None:
    """Raíz publicada de la custodia activa de ``raiz`` (turno con lease
    vigente, sin recuperación de diarios ajenos en curso), o None."""
    try:
        from atlas_core.estado_confirmado import custodia_de_raiz
        custodia = custodia_de_raiz(raiz)
    except Exception:  # noqa: BLE001
        return None
    if custodia is None or custodia.publicada is None or not getattr(custodia._lease, "vigente", False):
        return None
    if custodia._recuperacion or custodia._reversion_incompleta:
        return None
    return custodia.publicada


def configurar(raiz: str | Path, *, modo: str, conservar: int = CONSERVAR_DEFECTO) -> dict[str, object]:
    """Cambia el modo (reversible). Rotativo exige un registro legible."""
    if modo not in (MODO_SNAPSHOTS, MODO_ROTATIVO):
        raise ValueError(f"modo desconocido: {modo}")
    if not isinstance(conservar, int) or conservar < CONSERVAR_MINIMO:
        raise ValueError(f"conservar debe ser >= {CONSERVAR_MINIMO}")
    if modo == MODO_ROTATIVO and not _registro_legible(raiz):
        raise ValueError("REGISTRO_ILEGIBLE: el modo rotativo necesita capturar evidencia en el registro")
    escribir_json_atomico(ruta_configuracion(raiz), {
        "version": 1, "modo": modo, "conservar": conservar, "actualizado_en": _ahora(),
    })
    return estado_publicacion(raiz)


def snapshot_explicito(raiz: str | Path, *, reloj=lambda: datetime.now(timezone.utc)) -> Path:
    """Copia permanente del reporte vigente, sólo cuando se pide."""
    raiz = Path(raiz)
    estado = leer_estado_operacion(raiz=raiz) or {}
    vigente = raiz / str(estado.get("reporte_vigente") or "")
    if not estado.get("reporte_vigente") or not (vigente / "viajes.csv").is_file():
        raise FileNotFoundError("no hay un reporte vigente publicado")
    destino = raiz / "reportes" / f"snapshot_{reloj().strftime('%Y%m%d_%H%M%S_%f')}"
    shutil.copytree(vigente, destino, ignore=shutil.ignore_patterns(MARCADOR))
    return destino


def estado_publicacion(raiz: str | Path) -> dict[str, object]:
    configuracion = leer_configuracion(raiz)
    directorio = raiz_vigentes(raiz)
    rotativas = [c.name for c in directorio.iterdir() if c.is_dir()] if directorio.is_dir() else []
    return {
        **configuracion, "modo_efectivo": modo_efectivo(raiz), "registro_legible": _registro_legible(raiz),
        "publicaciones_rotativas": len(rotativas),
    }
