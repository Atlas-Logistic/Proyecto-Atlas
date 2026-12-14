"""Retención segura de publicaciones rotativas en la raíz publicada (Drive).

P1 14/12/2026. ``podar_vigentes`` ya poda la raíz de trabajo, pero la raíz
publicada (G:) nunca recibía esas bajas: la custodia ignora los borrados de
``reportes/`` y cada publicación quedaba en Drive para siempre (CASA:
165 carpetas ``reportes/vigentes/*`` frente a 6 locales).

Protocolo de bajas (diagnóstico Codex 87085fd):

1. **Registro antes de borrar.** Cada baja se anota en
   ``operacion/retencion/bajas_reportes.json`` (raíz de trabajo) ANTES de
   borrar nada. Esa ruta es custodiada: el hook de la custodia sube su
   contenido a Cloud antes de escribirla y el turno la confirma con el resto.
   Si el registro no se puede escribir (sin espacio, turno perdido), no se
   borra.
2. **Borrado en la publicada sólo tras confirmar.** La custodia borra en la
   raíz publicada únicamente lo que nombra el registro CONFIRMADO en Cloud
   (huella local == huella de la marca), bajo el turno de la publicada y con
   lease vigente. Un registro no confirmado (turno caído) nunca borra en
   Drive: el relevo lo devuelve a la versión confirmada.
3. **Ni republicar ni recuperar.** Publicar reportes del turno y traer
   reportes desde la publicada omiten las carpetas dadas de baja. Como el
   registro viaja por Cloud y no por Drive, OFICINA lo conoce aunque Drive
   aún no le haya replicado el borrado de CASA.
4. **Protecciones.** Nunca: el reporte vigente (manifiesto publicado y de
   trabajo), las ``conservar`` publicaciones más recientes, las publicadas
   hace menos de ``ANTIGUEDAD_MINIMA``, las que no tienen marcador, las que
   no tienen su evidencia capturada en el registro de relaciones, nada fuera
   de ``reportes/vigentes/<carpeta>``, nada mientras el turno recupera un
   diario ajeno o tiene una reversión incompleta. Las rutas de custodia
   (``.atlas_custodia``, diarios) no son candidatas por construcción.
5. **Interrupciones.** Cada carpeta se renombra a ``.<carpeta>.atlas_baja.tmp``
   y después se borra; lo que quede a medias se termina en la siguiente
   alineación o confirmación (idempotente).
6. **Sin bloqueo.** Nada de esto lanza hacia la operación: un fallo deja la
   carpeta para el siguiente turno. Si Drive se queda sin espacio al
   publicar el reporte vigente, la custodia aplica las bajas confirmadas y
   reintenta una vez.
7. **Compactación.** Una baja se olvida ``GRACIA_REGISTRO`` después de
   registrada, cuando ya no existe ni en la raíz de trabajo ni en la
   publicada. Si una carpeta reaparece (Drive replica tarde un equipo
   desconectado), vuelve a ser candidata y se da de baja otra vez.

Multiempresa: el registro es de la raíz (cada empresa tiene la suya) y
lleva su ``empresa_id``; uno de otra empresa se ignora.
"""
from __future__ import annotations

import errno
import json
import logging
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

RUTA_REGISTRO = "operacion/retencion/bajas_reportes.json"
PREFIJO_VIGENTES = "reportes/vigentes/"
SUFIJO_BAJA = ".atlas_baja.tmp"
ANTIGUEDAD_MINIMA = timedelta(hours=24)
GRACIA_REGISTRO = timedelta(days=7)
# Candidatas de la publicada evaluadas por turno: cada una lee su viajes.csv
# desde Drive para verificar la evidencia (~1,7 s por carpeta en la
# simulación real de CASA, 14/12). El atraso se vacía en varios turnos sin
# alargar ninguno.
LIMITE_POR_TURNO = 5
VERSION_REGISTRO = 1

log = logging.getLogger(__name__)


# ---------------------------------------------------------------- utilidades
def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _fecha(valor: object) -> datetime | None:
    try:
        fecha = datetime.fromisoformat(str(valor))
    except (TypeError, ValueError):
        return None
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=timezone.utc)


def nombre_valido(nombre: object) -> bool:
    return (isinstance(nombre, str) and bool(nombre) and nombre not in (".", "..") and not nombre.startswith(".")
            and not any(c in nombre for c in '/\\:*?"<>|') and not nombre.lower().endswith(".tmp"))


def rel_baja(nombre: str) -> str:
    return PREFIJO_VIGENTES + nombre


def _nombre_de_rel(rel: object) -> str | None:
    if not isinstance(rel, str) or not rel.startswith(PREFIJO_VIGENTES):
        return None
    nombre = rel[len(PREFIJO_VIGENTES):]
    return nombre if nombre_valido(nombre) else None


def _empresa(raiz: Path) -> str:
    from atlas_core.aislamiento_empresas import empresa_de_raiz
    return empresa_de_raiz(raiz)


def medir(carpeta: Path) -> tuple[int, int]:
    archivos = tamano = 0
    for actual, _dirs, nombres in os.walk(carpeta):
        for nombre in nombres:
            try:
                tamano += os.stat(os.path.join(actual, nombre)).st_size
                archivos += 1
            except OSError:
                pass
    return archivos, tamano


def sin_espacio(error: BaseException) -> bool:
    return isinstance(error, OSError) and (error.errno == errno.ENOSPC or getattr(error, "winerror", None) in (39, 112))


# ------------------------------------------------------------------ registro
def ruta_registro(raiz: str | Path) -> Path:
    return Path(raiz).joinpath(*RUTA_REGISTRO.split("/"))


def leer_registro(raiz: str | Path) -> dict:
    """``{"version", "empresa_id", "bajas": {rel: entrada}}``. Ausente,
    ilegible o de otra empresa = sin bajas (nunca autoriza un borrado)."""
    raiz = Path(raiz)
    vacio = {"version": VERSION_REGISTRO, "empresa_id": _empresa(raiz), "bajas": {}}
    try:
        valor = json.loads(ruta_registro(raiz).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return vacio
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        log.warning("Registro de bajas de reportes ilegible: %s", error)
        return {**vacio, "error": "REGISTRO_ILEGIBLE"}
    if not isinstance(valor, dict) or not isinstance(valor.get("bajas"), dict):
        return {**vacio, "error": "REGISTRO_INVALIDO"}
    if valor.get("empresa_id") != vacio["empresa_id"]:
        log.warning("Registro de bajas de otra empresa (%s) ignorado en %s", valor.get("empresa_id"), raiz)
        return {**vacio, "error": "REGISTRO_DE_OTRA_EMPRESA"}
    bajas = {rel: e for rel, e in valor["bajas"].items() if _nombre_de_rel(rel) and isinstance(e, dict)}
    return {**vacio, "bajas": bajas}


def nombres_dados_de_baja(raiz: str | Path) -> set[str]:
    return {_nombre_de_rel(rel) for rel in leer_registro(raiz)["bajas"]} - {None}


def _compactar(raiz: Path, publicada: Path | None, bajas: dict, ahora: datetime) -> dict:
    """Sin raíz publicada conocida no se puede verificar la ausencia: no se compacta."""
    if publicada is None:
        return bajas
    conservadas = {}
    for rel, entrada in bajas.items():
        registrada = _fecha(entrada.get("registrada_en"))
        nombre = _nombre_de_rel(rel)
        vencida = registrada is not None and ahora - registrada >= GRACIA_REGISTRO
        ausente = not any((base / "reportes" / "vigentes" / candidato).exists()
                          for base in (raiz, publicada) for candidato in (nombre, f".{nombre}{SUFIJO_BAJA}"))
        if not (vencida and ausente):
            conservadas[rel] = entrada
    return conservadas


def registrar_bajas(raiz: str | Path, entradas: dict[str, dict], *, publicada: Path | None = None,
                    ahora: datetime | None = None) -> dict:
    """Anota (y compacta) ANTES de borrar. Lanza si no queda escrito: quien
    llama no debe borrar nada en ese caso."""
    from atlas_core.almacenamiento_portable import escribir_json_atomico
    raiz, ahora = Path(raiz), ahora or _ahora()
    actual = leer_registro(raiz)
    if actual.get("error"):
        # Nunca se reemplaza un registro que no se entiende: sin registro no
        # hay baja, y sin baja no se borra (la operación sigue igual).
        raise OSError(f"{actual['error']}: no se registran ni se borran reportes")
    bajas = dict(actual["bajas"])
    nuevas = {rel: e for rel, e in entradas.items() if _nombre_de_rel(rel) and rel not in bajas}
    for entrada in nuevas.values():
        entrada.setdefault("registrada_en", ahora.isoformat())
    bajas.update(nuevas)
    compactadas = _compactar(raiz, publicada, bajas, ahora)
    if nuevas or len(compactadas) != len(actual["bajas"]) + len(nuevas):
        escribir_json_atomico(ruta_registro(raiz), {
            "version": VERSION_REGISTRO, "empresa_id": actual["empresa_id"], "bajas": dict(sorted(compactadas.items())),
        })
    return {"nuevas": sorted(nuevas), "olvidadas": len(bajas) - len(compactadas), "total": len(compactadas)}


# ------------------------------------------------------------- protecciones
ILEGIBLE = None  # en el conjunto de protegidas: no se borra nada


def _vigente_de(raiz: Path) -> str | None:
    """Nombre del vigente si es rotativo; ``""`` si el manifiesto falta o
    nombra otra cosa; ``ILEGIBLE`` si existe pero no se puede leer."""
    ruta = raiz / "operacion" / "actual" / "estado_operacion.json"
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return ILEGIBLE
    if not isinstance(datos, dict):
        return ILEGIBLE
    vigente = str(datos.get("reporte_vigente") or "").replace("\\", "/").strip("/")
    return _nombre_de_rel(vigente) or ""


def protegidas(raiz: Path, publicada: Path | None, extra: set[str] = frozenset()) -> set:
    """Nombres que nunca se borran: el vigente de ambos manifiestos y los
    indicados. Un manifiesto ilegible protege TODO (``ILEGIBLE`` presente)."""
    nombres = set(extra)
    for base in (raiz, publicada):
        if base is not None:
            nombres.add(_vigente_de(base))
    nombres.discard("")
    return nombres


def _leer_marcador(carpeta: Path) -> dict:
    from atlas_core.publicacion_reportes import MARCADOR
    try:
        valor = json.loads((carpeta / MARCADOR).read_text(encoding="utf-8"))
        return valor if isinstance(valor, dict) else {}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}


class _Evidencia:
    """Claves del registro de relaciones de la raíz de trabajo (confirmado),
    leídas una vez; la evidencia de una carpeta se verifica sin escribir."""

    def __init__(self, raiz: Path):
        self.raiz, self._presentes = raiz, None

    def presente(self, carpeta: Path) -> bool:
        from atlas_core import registro_relaciones_operacionales as registro
        if self._presentes is None:
            try:
                self._presentes = {registro._clave(r) for r in registro.leer_relaciones(self.raiz)}
            except registro.RegistroRelacionesError:
                self._presentes = False
        if self._presentes is False:
            return False
        leido = registro._leer_reporte(carpeta / "viajes.csv")
        return leido is not None and all(registro._clave(r) in self._presentes for r in leido[2])


def evaluar_publicada(raiz: str | Path, publicada: str | Path, *, conservar: int | None = None,
                      ahora: datetime | None = None, limite: int | None = None, medir_tamano: bool = True,
                      excluir: set[str] = frozenset()) -> dict:
    """Clasifica cada ``reportes/vigentes/*`` de la publicada: candidata a
    baja o protegida (con motivo). No escribe nada."""
    from atlas_core.publicacion_reportes import CONSERVAR_MINIMO, MODO_ROTATIVO, leer_configuracion
    raiz, publicada, ahora = Path(raiz), Path(publicada), ahora or _ahora()
    configuracion = leer_configuracion(raiz)
    conservar = max(int(conservar or configuracion["conservar"]), CONSERVAR_MINIMO)
    resultado = {"modo": configuracion["modo"], "conservar": conservar, "carpetas": 0, "candidatas": [],
                 "protegidas": {}, "ya_dadas_de_baja": [], "archivos_recuperables": 0, "bytes_recuperables": 0}
    directorio = publicada / "reportes" / "vigentes"
    if configuracion["modo"] != MODO_ROTATIVO or not directorio.is_dir():
        return resultado
    try:
        entradas = sorted(c for c in directorio.iterdir() if c.is_dir() and nombre_valido(c.name))
    except OSError as error:
        resultado["error"] = str(error)
        return resultado
    resultado["carpetas"] = len(entradas)
    bajas = nombres_dados_de_baja(raiz)
    proteger = protegidas(raiz, publicada, set(excluir))
    locales = raiz / "reportes" / "vigentes"
    evidencia = _Evidencia(raiz)

    def proteger_por(motivo: str, nombre: str) -> None:
        resultado["protegidas"].setdefault(motivo, []).append(nombre)

    con_marcador = []
    for carpeta in entradas:
        marcador = _leer_marcador(carpeta)
        if carpeta.name in bajas:
            resultado["ya_dadas_de_baja"].append(carpeta.name)
        elif not marcador:
            proteger_por("sin_marcador", carpeta.name)
        else:
            con_marcador.append((str(marcador.get("publicado_en", "")), carpeta.name, carpeta, marcador))
    con_marcador.sort(reverse=True)
    evaluadas = 0
    for indice, (publicado_en, nombre, carpeta, marcador) in enumerate(con_marcador):
        fecha = _fecha(publicado_en)
        if ILEGIBLE in proteger:
            proteger_por("manifiesto_ilegible", nombre)
        elif nombre in proteger:
            proteger_por("vigente_o_en_publicacion", nombre)
        elif indice < conservar:
            proteger_por("recientes", nombre)
        elif fecha is None or ahora - fecha < ANTIGUEDAD_MINIMA:
            proteger_por("antiguedad_minima", nombre)
        elif (locales / nombre).exists():
            proteger_por("presente_en_trabajo", nombre)  # la poda local la gobierna
        elif not (marcador.get("capturado") or marcador.get("preservado_en")):
            proteger_por("evidencia_solo_aqui", nombre)
        elif limite is not None and evaluadas >= limite:
            proteger_por("siguiente_turno", nombre)
        else:
            evaluadas += 1
            if not marcador.get("preservado_en") and not evidencia.presente(carpeta):
                proteger_por("evidencia_no_registrada", nombre)
                continue
            archivos, tamano = medir(carpeta) if medir_tamano else (0, 0)
            resultado["candidatas"].append({"nombre": nombre, "publicado_en": publicado_en,
                                            "archivos": archivos, "bytes": tamano})
            resultado["archivos_recuperables"] += archivos
            resultado["bytes_recuperables"] += tamano
    return resultado


# ---------------------------------------------------------------- registro
def registrar_bajas_publicada(raiz: str | Path, publicada: str | Path, *, excluir: set[str] = frozenset(),
                              ahora: datetime | None = None, limite: int = LIMITE_POR_TURNO) -> dict:
    """Durante el turno (custodiado): anota como bajas las candidatas de la
    publicada. El borrado en Drive ocurre después, tras la confirmación."""
    evaluacion = evaluar_publicada(raiz, publicada, ahora=ahora, limite=limite, excluir=excluir)
    entradas = {rel_baja(c["nombre"]): {"origen": "publicada", "publicado_en": c["publicado_en"],
                                         "archivos": c["archivos"], "bytes": c["bytes"]}
                for c in evaluacion["candidatas"]}
    registro = registrar_bajas(raiz, entradas, publicada=Path(publicada), ahora=ahora)
    return {"candidatas": len(evaluacion["candidatas"]), "bytes": evaluacion["bytes_recuperables"], **registro}


# ----------------------------------------------------------------- borrado
def _borrar_carpeta(directorio: Path, nombre: str) -> tuple[int, int]:
    """Renombra a ``.<nombre>.atlas_baja.tmp`` y borra. Reanudable."""
    carpeta, apartada = directorio / nombre, directorio / f".{nombre}{SUFIJO_BAJA}"
    if carpeta.is_symlink() or apartada.is_symlink():
        raise OSError(f"{carpeta} es un enlace: no se borra")
    if carpeta.exists():
        if carpeta.resolve().parent != directorio.resolve():
            raise OSError(f"{carpeta} fuera de reportes/vigentes")
        if apartada.exists():
            shutil.rmtree(apartada)
        os.replace(carpeta, apartada)
    if not apartada.exists():
        return 0, 0
    medida = medir(apartada)
    shutil.rmtree(apartada)
    return medida


def aplicar_bajas(raiz: str | Path, publicada: str | Path, *, excluir: set[str] = frozenset()) -> dict:
    """Borra en la publicada lo que nombra el registro (que el llamador ya
    verificó CONFIRMADO). Nunca lo protegido. Nunca lanza."""
    raiz, publicada = Path(raiz), Path(publicada)
    resumen = {"borradas": [], "retenidas": [], "archivos": 0, "bytes": 0}
    directorio = publicada / "reportes" / "vigentes"
    if not directorio.is_dir():
        return resumen
    nombres = nombres_dados_de_baja(raiz)
    proteger = protegidas(raiz, publicada, set(excluir))
    if ILEGIBLE in proteger:
        resumen["retenidas"] = sorted(nombres)
        return resumen
    for nombre in sorted(nombres):
        if nombre in proteger:
            resumen["retenidas"].append(nombre)
            continue
        if not ((directorio / nombre).exists() or (directorio / f".{nombre}{SUFIJO_BAJA}").exists()):
            continue
        try:
            archivos, tamano = _borrar_carpeta(directorio, nombre)
            resumen["borradas"].append(nombre)
            resumen["archivos"] += archivos
            resumen["bytes"] += tamano
        except OSError as error:  # p. ej. un lector la tiene abierta: siguiente turno
            log.warning("Baja de %s en la raíz publicada pendiente: %s", nombre, error)
            resumen["retenidas"].append(nombre)
    return resumen


# -------------------------------------------------------------- simulación
def simular(raiz: str | Path, publicada: str | Path, *, ahora: datetime | None = None) -> dict:
    """Sin escribir: cuánto liberaría la retención si se aplicara completa
    (sin el límite por turno) y cuántas bajas registradas siguen en Drive."""
    raiz, publicada = Path(raiz), Path(publicada)
    evaluacion = evaluar_publicada(raiz, publicada, ahora=ahora)
    pendientes = archivos = tamano = 0
    for nombre in evaluacion["ya_dadas_de_baja"]:
        a, t = medir(publicada / "reportes" / "vigentes" / nombre)
        pendientes, archivos, tamano = pendientes + 1, archivos + a, tamano + t
    protegidas_n = {motivo: len(n) for motivo, n in evaluacion["protegidas"].items()}
    return {
        "raiz_trabajo": str(raiz), "raiz_publicada": str(publicada), "modo": evaluacion["modo"],
        "conservar": evaluacion["conservar"], "carpetas_publicadas": evaluacion["carpetas"],
        "candidatas": len(evaluacion["candidatas"]),
        "archivos_recuperables": evaluacion["archivos_recuperables"] + archivos,
        "bytes_recuperables": evaluacion["bytes_recuperables"] + tamano,
        "mb_recuperables": round((evaluacion["bytes_recuperables"] + tamano) / 1024 ** 2, 1),
        "bajas_registradas_pendientes_en_publicada": pendientes,
        "protegidas": protegidas_n, "turnos_estimados": -(-len(evaluacion["candidatas"]) // LIMITE_POR_TURNO),
        "detalle_candidatas": evaluacion["candidatas"], "detalle_protegidas": evaluacion["protegidas"],
    }
