"""Capa canónica de ACCIONES OPERACIONALES para agentes (B1) y operadores.

Un agente nunca edita CSV/JSON/catálogos: pide una acción TIPADA, recibe un
PREVIEW estructurado y sólo una confirmación externa -- que cita el token de
ESE preview -- la ejecuta. El ejecutor usa exclusivamente los parámetros
guardados con el preview (nunca los que el llamador reenvíe), por lo que es
imposible confirmar una propuesta y ejecutar otra.

    acción tipada -> preview (token) -> confirmación -> ejecutar -> reconciliar
    -> revalidar afectados -> auditar -> resultado

Esta capa NO interpreta lenguaje natural ni decide nada: cada acción delega
la escritura en el servicio canónico ya existente del dominio (catálogo de
choferes/vehículos/obras/destinos, reparador focal, `aplicar_decision_obra`).
Lo que agrega es el contrato común: validación estricta de parámetros,
huella del estado base de la entidad afectada (PREVIEW_OBSOLETO si cambió),
bloqueo, respaldo focal con restauración ante fallo, reconciliación de la
bandeja, revalidación focal, idempotencia y auditoría append-only.

Nada es específico de una empresa: las entidades se identifican por los
identificadores de los catálogos (RUT/clave de chofer, patente, obra_id,
destino_id, decision_id, número de guía) y el registro de acciones es
extensible (`ACCIONES`).
"""
from __future__ import annotations

import csv
import contextlib
import hashlib
import io
import json
import math
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, Iterable, Mapping

from atlas_core.almacenamiento_portable import (
    SesionOcupadaError, bloqueo_sesion, escribir_json_atomico,
)
from atlas_core.escritor_operativo import lease_desde_entorno
from atlas_core.medicion_etapas import en_etapa

# Mismo criterio que `atlas_core.mobile` (ed2b7bd): el dataset operacional
# conserva evidencia JSON por fila que puede superar el límite por defecto de
# ``csv`` (131072 caracteres); ese límite no es una regla de Atlas.
def _configurar_limite_campo_csv() -> int:
    limite = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limite)
            return limite
        except OverflowError:
            limite //= 10


LIMITE_CAMPO_CSV = _configurar_limite_campo_csv()

SCHEMA_VERSION = 1
NOMBRE_REGISTRO = "acciones_operacionales.json"
NOMBRE_LOCK = "acciones_operacionales"
_LOCK_LOCAL = threading.local()
_ESPERA_LECTURA_SEGUNDOS = 3.0


@contextlib.contextmanager
def _bloqueo_acciones(actual: Path, *, esperar: bool = False):
    """El lock portable es reentrante sólo para el hilo que ya lo adquirió."""
    clave = str(actual.resolve())
    activos = getattr(_LOCK_LOCAL, "activos", None)
    if activos is None:
        activos = _LOCK_LOCAL.activos = set()
    if clave in activos:
        yield
        return
    limite = time.monotonic() + (_ESPERA_LECTURA_SEGUNDOS if esperar else 0)
    while True:
        lock = bloqueo_sesion(actual, NOMBRE_LOCK)
        try:
            lock.__enter__()
        except SesionOcupadaError:
            if not esperar or time.monotonic() >= limite:
                raise
            time.sleep(0.05)
        else:
            break
    activos.add(clave)
    try:
        yield
    finally:
        activos.remove(clave)
        lock.__exit__(None, None, None)
TTL_PREVIEW = timedelta(minutes=30)
# Tipo con que una corrección documental del operador queda en el ledger
# de decisiones: el replay OCR/reparador la respeta (`_hay_decision_
# humana_para_campo`), y ningún lector del ledger la confunde con una
# decisión de Revisión (todos filtran por tipo/acción).
TIPO_LEDGER_CORRECCION = "CORRECCION_DOCUMENTAL_OPERADOR"

_ACCIONES_CIERRAN_TARJETA_DESTINO = frozenset({"DOCUMENTO_CORREGIR_NUMERO_GUIA", "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"})
_ACCIONES_PUBLICACION_BASE = frozenset({"DOCUMENTO_RECALCULAR_RUTA", "DOCUMENTO_CORREGIR_NUMERO_GUIA", "DOCUMENTO_ASIGNAR_OBRA",
                                        "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL", "DOCUMENTO_CORREGIR_PLANTA_ORIGEN"})


def _publicacion_protegida(accion: object, parametros: object) -> bool:
    """Correcciones documentales que publican bajo marca durable. El cambio de
    transporte reubica guías entre viajes y conserva su flujo propio."""
    if accion in _ACCIONES_PUBLICACION_BASE:
        return True
    return (accion == "DOCUMENTO_CORREGIR_CAMPO" and isinstance(parametros, Mapping)
            and str(parametros.get("campo") or "").lower() != "numero_transporte")

# --------------------------------------------------------------- riesgo

LECTURA = "LECTURA"
OPERACIONAL_REVERSIBLE = "OPERACIONAL_REVERSIBLE"
SENSIBLE = "SENSIBLE"
DESTRUCTIVA = "DESTRUCTIVA"

ORIGEN_HUMANO = "HUMANO"
ORIGEN_B1 = "B1"
ORIGEN_SISTEMA = "SISTEMA"
ORIGENES = frozenset({ORIGEN_HUMANO, ORIGEN_B1, ORIGEN_SISTEMA})

POLITICA_AUTONOMIA = {
    LECTURA: "AUTOMATICA",
    OPERACIONAL_REVERSIBLE: "CONFIRMACION_HUMANA",
    SENSIBLE: "FUERA_DE_AUTONOMIA_B1",
    DESTRUCTIVA: "PROHIBIDA",
}

# --------------------------------------------------------------- errores


class ErrorAccionOperacional(ValueError):
    def __init__(self, codigo: str, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo


def _rechazo(error: ErrorAccionOperacional, **extra) -> dict[str, object]:
    return {"estado": "RECHAZADA", "codigo": error.codigo, "mensaje": str(error), **extra}


def _exigir_permiso_accion(definicion) -> None:
    """Acción con permiso propio: con identidad exigida, la persona de la sesión
    del proceso debe tenerlo; sin sesión (proceso de sistema) no se ejecuta.
    Sin exigencia de identidad, como siempre."""
    if definicion.permiso:
        _exigir_permiso(definicion.nombre, definicion.permiso)


def _exigir_permiso(que: str, permiso: str) -> None:
    from atlas_core import identidad
    sesion = identidad.sesion_proceso()
    if sesion is None:
        if identidad.exigencia_activa():
            raise ErrorAccionOperacional("PERMISO_DENEGADO", f"{que} requiere una sesión con {permiso}")
        return
    if not identidad.tiene(sesion, permiso):
        raise ErrorAccionOperacional("PERMISO_DENEGADO", f"{sesion.get('rol')} no tiene {permiso}")


# --------------------------------------------------------------- parámetros

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")

# Identidades técnicas con las que el Motor, Desktop, Mobile, Cloud o PULL
# firman sus propias escrituras. Nunca son una persona confirmando.
_IDENTIDADES_TECNICAS = frozenset({"SISTEMA", "MOTOR", "MOBILE", "DESKTOP", "PULL", "CLOUD", "WORKER", "OCR", "B1"})
_PREFIJOS_TECNICOS = ("ATLAS", "MOTOR", "SISTEMA", "CLOUD", "PULL", "MOBILE", "WORKER", "OCR", "B1")


def _confirmante_humano(confirmado: object, *, origen: object = ORIGEN_HUMANO) -> bool:
    """Única validación de «confirmado por una persona» del canal. Reutiliza
    la regla de identidad humana del ledger (`_actor_es_humano`: ATLAS* y B1
    no son personas) y además rechaza las demás identidades técnicas del
    sistema (con cualquier separador o sufijo: MOTOR_RECUPERACION_INCREMENTAL,
    atlas-automatico, Sistema…), toda identidad «automática» y una ejecución
    con origen SISTEMA, que por definición no tiene una persona detrás."""
    from atlas_core.decisiones_pendientes import _actor_es_humano
    texto = str(confirmado or "").strip()
    if not _ID.fullmatch(texto) or not _actor_es_humano(texto) or origen == ORIGEN_SISTEMA:
        return False
    plano = re.sub(r"[^A-Z0-9]+", "_", texto.upper()).strip("_")
    partes = set(plano.split("_"))
    return not (plano in _IDENTIDADES_TECNICAS or "AUTOMATIC" in plano.replace("_", "")
                or any(plano == p or plano.startswith(p + "_") for p in _PREFIJOS_TECNICOS)
                or partes & {"AUTOMATICO", "AUTOMATICA", "AUTOMATIC", "BOT", "ROBOT"})


@dataclass(frozen=True)
class Parametro:
    tipo: str  # texto | id | rut | patente | bool | enum | numero | lista_texto | guia | transporte | archivo_documento | fecha
    obligatorio: bool = False
    opciones: tuple[str, ...] = ()
    max_largo: int = 300


def _validar_valor(nombre: str, spec: Parametro, valor: object) -> object:
    def invalido(motivo: str) -> ErrorAccionOperacional:
        return ErrorAccionOperacional("PARAMETRO_INVALIDO", f"{nombre}: {motivo}")

    if spec.tipo == "bool":
        if not isinstance(valor, bool):
            raise invalido("debe ser booleano")
        return valor
    if spec.tipo == "numero":
        if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor):
            raise invalido("debe ser numérico")
        return float(valor)
    if spec.tipo == "lista_texto":
        if not isinstance(valor, list) or len(valor) > 10:
            raise invalido("debe ser una lista de a lo más 10 textos")
        return [_validar_valor(nombre, Parametro("texto", max_largo=spec.max_largo), v) for v in valor]
    if spec.tipo == "lista_id":
        if not isinstance(valor, list) or not valor or len(valor) > 200:
            raise invalido("debe ser una lista de 1 a 200 identificadores")
        return [_validar_valor(nombre, Parametro("id"), v) for v in valor]
    if not isinstance(valor, str):
        raise invalido("debe ser texto")
    texto = " ".join(valor.split()) if spec.tipo == "texto" else valor.strip()
    if not texto:
        raise invalido("vacío")
    if len(texto) > spec.max_largo or _CONTROL.search(valor):
        raise invalido("largo o caracteres no permitidos")
    if spec.tipo == "enum":
        texto = texto.upper()
        if texto not in spec.opciones:
            raise invalido(f"debe ser uno de {', '.join(spec.opciones)}")
    elif spec.tipo == "id":
        if not _ID.fullmatch(texto):
            raise invalido("identificador con formato inválido")
    elif spec.tipo == "rut":
        if not re.fullmatch(r"[0-9.]{1,12}-?[0-9Kk]", texto):
            raise invalido("RUT con formato inválido")
    elif spec.tipo == "patente":
        texto = re.sub(r"[\s-]", "", texto).upper()
        if not re.fullmatch(r"(?=.*[A-Z])(?=.*\d)[A-Z0-9]{5,8}", texto):
            raise invalido("patente con formato inválido")
    elif spec.tipo == "guia":
        if not re.fullmatch(r"\d{3,12}", texto):
            raise invalido("número de guía inválido")
    elif spec.tipo == "fecha":
        try:
            date.fromisoformat(texto)
        except ValueError:
            raise invalido("fecha inválida (AAAA-MM-DD)") from None
    elif spec.tipo == "transporte":
        if not re.fullmatch(r"\d{4,15}", texto):
            raise invalido("número de transporte inválido")
    elif spec.tipo == "archivo_documento":
        # Sólo una CLAVE de búsqueda contra el dataset (nunca se abre como
        # ruta): se rechaza cualquier forma de salto o ruta absoluta.
        if ".." in texto or texto.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", texto):
            raise invalido("referencia de documento no permitida")
    return texto


def _validar_parametros(esquema: Mapping[str, Parametro], parametros: object) -> dict[str, object]:
    if parametros is None:
        parametros = {}
    if not isinstance(parametros, Mapping):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "los parámetros deben ser un objeto")
    extra = sorted(str(k) for k in parametros if k not in esquema)
    if extra:
        raise ErrorAccionOperacional(
            "PARAMETRO_NO_PERMITIDO", f"parámetros no admitidos por la acción: {', '.join(extra)}",
        )
    limpios: dict[str, object] = {}
    for nombre, spec in esquema.items():
        if nombre not in parametros or parametros[nombre] is None:
            if spec.obligatorio:
                raise ErrorAccionOperacional("PARAMETRO_FALTANTE", f"falta el parámetro {nombre}")
            continue
        limpios[nombre] = _validar_valor(nombre, spec, parametros[nombre])
    return limpios


# --------------------------------------------------------------- utilidades


def _huella(valor: object) -> str:
    serializado = json.dumps(valor, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def _huella_archivo(ruta: Path) -> str | None:
    try:
        with ruta.open("rb") as archivo:
            resumen = hashlib.sha256()
            for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
                resumen.update(bloque)
            return resumen.hexdigest()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", f"no se pudo verificar {ruta.name}") from error


def _leer_json(ruta: Path, defecto):
    try:
        return json.loads(ruta.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return defecto
    except (OSError, json.JSONDecodeError) as error:
        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", f"no se pudo leer {ruta.name}") from error


def publicacion_documental_incompleta(raiz: str | Path) -> bool:
    """Sin locks ni escrituras: también sirve a lectores en SOLO CONSULTA."""
    registro = _leer_json(Path(raiz) / "operacion" / "actual" / NOMBRE_REGISTRO, {})
    previews = registro.get("previews") if isinstance(registro, dict) else None
    return isinstance(previews, dict) and any(
        isinstance(p, dict) and (p.get("publicacion_iniciada") or p.get("confirmacion_recuperable"))
        for p in previews.values())


def exigir_publicacion_documental_completa(raiz: str | Path, *, espera_segundos: float = _ESPERA_LECTURA_SEGUNDOS) -> None:
    """Para quien combina dataset, ledger y bandeja fuera de la capa de acciones."""
    limite = time.monotonic() + espera_segundos
    while publicacion_documental_incompleta(raiz):
        if time.monotonic() >= limite:
            raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "lectura detenida: publicación documental incompleta")
        time.sleep(0.05)


class _Contexto:
    def __init__(self, raiz: Path, reloj, proveedor_rutas, proveedor_rutas_fallback):
        self.raiz = raiz
        self.actual = raiz / "operacion" / "actual"
        self.catalogos = raiz / "catalogos_privados"
        self.reloj = reloj
        self.proveedor_rutas = proveedor_rutas
        self.proveedor_rutas_fallback = proveedor_rutas_fallback
        self.token = ""
        self.confirmado_por = ""
        self.sin_bloqueo = False
        # Guarda del escritor global mientras corre una acción que lo exige.
        self.puede_escribir: Callable[[], bool] | None = None
        # Únicos archivos que esta capa puede respaldar/restaurar -- rutas
        # fijas de la raíz, nunca derivadas de parámetros.
        self.archivos = {
            "choferes": self.catalogos / "choferes.json",
            "vehiculos": self.catalogos / "vehiculos.json",
            "clientes": self.catalogos / "clientes.json",
            "obras_destinos": self.catalogos / "obras_destinos.json",
            "destinos_maestros": self.catalogos / "destinos_maestros.json",
            "dataset": self.actual / "analisis_completo_guias.csv",
            "bandeja": self.actual / "decisiones_pendientes.json",
            "ledger_decisiones": self.actual / "decisiones_aplicadas.json",
            "agrupaciones_viaje": self.actual / "agrupaciones_viaje.json",
            "eventos_operacionales": self.actual / "eventos_operacionales.json",
            "incidencias": self.catalogos / "incidencias_documentales.json",
            # P-036 fase 2: registro de documentos retenidos (investigación o
            # excluidos de la operación por decisión humana).
            "investigacion": self.actual / "documentos_en_investigacion.json",
        }

    @contextlib.contextmanager
    def _lectura_documental(self):
        propietario = str(self.actual.resolve()) in getattr(_LOCK_LOCAL, "activos", set())
        if self.sin_bloqueo and not propietario:
            # SOLO CONSULTA no puede crear el archivo del lock: la marca durable
            # se comprueba antes y después de leer.
            exigir_publicacion_documental_completa(self.raiz)
            yield
            exigir_publicacion_documental_completa(self.raiz, espera_segundos=0)
            return
        with _bloqueo_acciones(self.actual, esperar=True):
            if not propietario:
                registro = _leer_json(self.actual / NOMBRE_REGISTRO, {"previews": {}})
                if not isinstance(registro, dict) or not isinstance(registro.get("previews", {}), dict):
                    raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "registro de acciones inválido")
                if any(isinstance(p, dict) and (p.get("publicacion_iniciada") or p.get("confirmacion_recuperable"))
                       for p in registro.get("previews", {}).values()):
                    raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "lectura detenida: publicación documental incompleta")
            yield

    def _filas_sin_bloqueo(self) -> list[dict[str, str]]:
        ruta = self.archivos["dataset"]
        if not ruta.is_file():
            return []
        with ruta.open("r", newline="", encoding="utf-8-sig") as archivo:
            return list(csv.DictReader(archivo, delimiter=";"))

    def filas(self) -> list[dict[str, str]]:
        with self._lectura_documental():
            return self._filas_sin_bloqueo()

    def _decisiones_sin_bloqueo(self) -> list[dict[str, object]]:
        contenido = _leer_json(self.archivos["bandeja"], {})
        clave = "decisiones" if isinstance(contenido.get("decisiones"), list) else "decisions"
        return [d for d in contenido.get(clave) or [] if isinstance(d, dict)]

    def decisiones(self) -> list[dict[str, object]]:
        with self._lectura_documental():
            return self._decisiones_sin_bloqueo()

    def instantanea_documental(self) -> dict[str, object]:
        """Lee CSV, ledger y bandeja bajo el mismo bloqueo de publicación B1."""
        with self._lectura_documental():
            return {"filas": self._filas_sin_bloqueo(),
                    "ledger": _leer_json(self.archivos["ledger_decisiones"], {"aplicaciones": []}),
                    "decisiones": self._decisiones_sin_bloqueo()}

    def choferes(self) -> dict[str, dict]:
        contenido = _leer_json(self.archivos["choferes"], {})
        return contenido if isinstance(contenido, dict) else {}

    def catalogo_obras(self):
        from atlas_core.catalogo_obras_destinos import CatalogoObrasDestinos
        return CatalogoObrasDestinos(
            ruta=self.archivos["obras_destinos"], ruta_clientes=self.archivos["clientes"],
            ruta_destinos=self.archivos["destinos_maestros"],
        )

    def catalogo_destinos(self):
        from atlas_core.catalogo_destinos import CatalogoDestinos
        return CatalogoDestinos(self.archivos["destinos_maestros"], ruta_clientes=self.archivos["clientes"])


@dataclass
class Plan:
    entidad: dict[str, object]
    valor_actual: object
    valor_propuesto: object
    estado_base: object
    sin_cambios: bool = False
    afectados: dict[str, object] = field(default_factory=dict)
    consecuencias: list[str] = field(default_factory=list)
    revalidaciones: list[str] = field(default_factory=list)
    archivos: tuple[str, ...] = ()
    datos: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class DefinicionAccion:
    nombre: str
    riesgo: str
    descripcion: str
    parametros: Mapping[str, Parametro]
    planificar: Callable[[_Contexto, dict], Plan] | None = None
    aplicar: Callable[[_Contexto, dict, Plan, str], dict] | None = None
    consultar: Callable[[_Contexto, dict], object] | None = None
    # Exige el lease global de escritor (el mismo del PULL Cloud) durante
    # respaldo, aplicación y restauración.
    escritor_global: bool = False
    # Permiso de identidad propio de la acción (además del de su punto de
    # entrada): p. ej. dar de alta un vehículo exige gestionar la empresa
    # aunque se pida por un canal de corrección (CLI de acciones, B1).
    permiso: str = ""


def _afectados_por_guias(ctx: _Contexto, guias: set[str], *, limite: int = 50) -> dict[str, object]:
    guias = {g for g in guias if g}
    decisiones = [
        {"decision_id": d.get("decision_id"), "tipo": d.get("tipo"),
         "numero_guia": (d.get("documento") or {}).get("numero_guia")}
        for d in ctx.decisiones() if str((d.get("documento") or {}).get("numero_guia", "")) in guias
    ]
    return {"guias": sorted(guias)[:limite], "total_guias": len(guias),
            "decisiones_pendientes": decisiones[:limite], "total_decisiones": len(decisiones)}


# =============================================================== CHOFERES


def _resolver_chofer(choferes: Mapping[str, dict], referencia: str) -> str:
    from atlas_core.catalogos import normalizar_rut
    if referencia in choferes and isinstance(choferes[referencia], dict):
        return referencia
    buscado = normalizar_rut(referencia)
    coincidencias = [
        clave for clave, registro in choferes.items()
        if isinstance(registro, dict) and buscado
        and buscado in {normalizar_rut(clave), normalizar_rut(str(registro.get("rut", "")))}
    ]
    if len(coincidencias) == 1:
        return coincidencias[0]
    if coincidencias:
        raise ErrorAccionOperacional("ENTIDAD_AMBIGUA", "el RUT identifica a más de un chofer")
    raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "chofer inexistente en el catálogo")


def _vista_chofer(clave: str, registro: Mapping[str, object]) -> dict[str, object]:
    from atlas_core.catalogos import rut_canonico_de_registro_chofer
    return {"chofer_id": clave, "nombre": str(registro.get("nombre", "")),
            "rut": rut_canonico_de_registro_chofer(clave, registro) or "",
            "activo": registro.get("activo", True) is True,
            "aliases": list(registro.get("aliases") or [])}


def _guias_de_chofer(ctx: _Contexto, clave: str, registro: Mapping[str, object]) -> set[str]:
    from atlas_core.catalogos import normalizar_rut
    ruts = {normalizar_rut(clave), normalizar_rut(str(registro.get("rut", "")))} - {""}
    return {str(f.get("numero_guia", "")).strip() for f in ctx.filas()
            if normalizar_rut(str(f.get("rut_chofer", ""))) in ruts}


def _fecha_documental(valor: object) -> date | None:
    try:
        return datetime.strptime(str(valor or "").strip(), "%d-%m-%Y").date()
    except ValueError:
        return None


def choferes_catalogo_con_viajes(
    choferes: Mapping[str, object], filas: Iterable[Mapping[str, str]], *,
    desde: date | None = None, hasta: date | None = None,
) -> dict[str, str]:
    """Choferes del CATÁLOGO que aparecen al menos una vez en el dataset
    operacional (o dentro de [desde, hasta]): {clave: "RUT" | "NOMBRE"}.

    Cruce sólo para estadística -- nunca crea ni confirma identidad, nunca
    escribe. Primero el RUT canónico; el nombre/alias normalizado sólo para
    choferes SIN RUT canónico y sólo si ese nombre identifica a UN único
    chofer del catálogo."""
    claves_por_rut, claves_por_nombre, sin_rut = _indices_catalogo_choferes(choferes)
    encontrados: dict[str, str] = {}
    for fila in filas:
        if desde is not None or hasta is not None:
            fecha = _fecha_documental(fila.get("fecha"))
            if fecha is None or (desde and fecha < desde) or (hasta and fecha > hasta):
                continue
        coincidencia = _chofer_catalogo_de_fila(fila, claves_por_rut, claves_por_nombre, sin_rut)
        if coincidencia is not None:
            encontrados.setdefault(*coincidencia)
    return encontrados


def _indices_catalogo_choferes(choferes: Mapping[str, object]):
    from atlas_core.catalogos import _normalizar_nombre_chofer, normalizar_rut, rut_canonico_de_registro_chofer

    claves_por_rut: dict[str, set[str]] = {}
    claves_por_nombre: dict[str, set[str]] = {}
    sin_rut: set[str] = set()
    for clave, registro in choferes.items():
        if not isinstance(registro, dict):
            continue
        rut = rut_canonico_de_registro_chofer(clave, registro)
        if rut:
            claves_por_rut.setdefault(normalizar_rut(rut), set()).add(clave)
        else:
            sin_rut.add(clave)
        for nombre in (registro.get("nombre"), *(registro.get("aliases") or ())):
            normalizado = _normalizar_nombre_chofer(str(nombre or ""))
            if normalizado:
                claves_por_nombre.setdefault(normalizado, set()).add(clave)
    return claves_por_rut, claves_por_nombre, sin_rut


def _chofer_catalogo_de_fila(
    fila: Mapping[str, str], claves_por_rut: Mapping[str, set[str]],
    claves_por_nombre: Mapping[str, set[str]], sin_rut: set[str],
) -> tuple[str, str] | None:
    """(clave, "RUT"|"NOMBRE") del chofer del catálogo de una fila, o None."""
    from atlas_core.catalogos import _normalizar_nombre_chofer, normalizar_rut

    por_rut = claves_por_rut.get(normalizar_rut(str(fila.get("rut_chofer", ""))), set())
    if len(por_rut) == 1:
        return next(iter(por_rut)), "RUT"
    if por_rut:
        return None  # RUT compartido por varios registros: nunca se elige
    por_nombre = claves_por_nombre.get(_normalizar_nombre_chofer(str(fila.get("chofer", ""))), set())
    if len(por_nombre) == 1 and next(iter(por_nombre)) in sin_rut:
        return next(iter(por_nombre)), "NOMBRE"
    return None


def ultimo_viaje_por_chofer_catalogo(
    choferes: Mapping[str, object], filas: Iterable[Mapping[str, str]],
) -> dict[str, date]:
    """Fecha documental más reciente de cada chofer del catálogo en el
    dataset, con el MISMO cruce que `choferes_catalogo_con_viajes`. Una fila
    sin fecha legible no aporta. Estadística: nunca escribe."""
    indices = _indices_catalogo_choferes(choferes)
    ultimas: dict[str, date] = {}
    for fila in filas:
        fecha = _fecha_documental(fila.get("fecha"))
        coincidencia = _chofer_catalogo_de_fila(fila, *indices) if fecha else None
        if coincidencia is not None and fecha > ultimas.get(coincidencia[0], date.min):
            ultimas[coincidencia[0]] = fecha
    return ultimas


def _consultar_inactividad_choferes(ctx: _Contexto, p: dict) -> dict[str, object]:
    """Choferes ACTIVOS del catálogo con más de N días (estricto) desde su
    último viaje. Los activos sin ningún viaje se informan aparte, sin una
    antigüedad inventada; los inactivos no participan."""
    dias = int(p["dias_sin_actividad"])
    hoy = ctx.reloj().astimezone().date()
    choferes = ctx.choferes()
    ultimas = ultimo_viaje_por_chofer_catalogo(choferes, ctx.filas())
    activos = [(k, r) for k, r in sorted(choferes.items()) if isinstance(r, dict) and r.get("activo", True) is True]
    vencidos, sin_registro = [], []
    for clave, registro in activos:
        vista = _vista_chofer(clave, registro)
        ultima = ultimas.get(clave)
        if ultima is None:
            sin_registro.append(vista)
        elif (hoy - ultima).days > dias:
            vencidos.append({**vista, "ultimo_viaje": ultima.isoformat(), "dias_sin_actividad": (hoy - ultima).days})
    vencidos.sort(key=lambda v: (-v["dias_sin_actividad"], v["nombre"]))
    return {"choferes": vencidos, "total": len(vencidos), "dias": dias, "fecha_referencia": hoy.isoformat(),
            "sin_viajes_registrados": sin_registro, "activos": len(activos),
            "detalle": bool(p.get("detalle")), "modo": "INACTIVIDAD"}


def _consultar_choferes(ctx: _Contexto, p: dict) -> object:
    """Catálogo de choferes (registrados/activos/inactivos) cruzado con su
    actividad en el dataset vigente (con/sin viajes, opcionalmente en un
    período). Nunca cuenta choferes que no están en el catálogo."""
    if p.get("dias_sin_actividad") is not None:
        return _consultar_inactividad_choferes(ctx, p)
    filtro = p.get("estado", "TODOS")
    viajes = p.get("viajes", "TODOS")
    desde = date.fromisoformat(p["fecha_desde"]) if p.get("fecha_desde") else None
    hasta = date.fromisoformat(p["fecha_hasta"]) if p.get("fecha_hasta") else None
    choferes = ctx.choferes()
    con_viajes = choferes_catalogo_con_viajes(choferes, ctx.filas(), desde=desde, hasta=hasta)
    todas = [{**_vista_chofer(k, r), "con_viajes": k in con_viajes}
             for k, r in sorted(choferes.items()) if isinstance(r, dict)]
    vistas = todas
    if p.get("chofer"):
        # Estado de UN chofer concreto, ya resuelto por el llamador.
        vistas = [v for v in todas if v["chofer_id"] == p["chofer"]]
        if not vistas:
            raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "chofer inexistente en el catálogo")
    if filtro != "TODOS":
        vistas = [v for v in vistas if v["activo"] is (filtro == "ACTIVO")]
    if viajes != "TODOS":
        vistas = [v for v in vistas if v["con_viajes"] is (viajes == "CON")]
    activos = sum(v["activo"] for v in todas)
    con = sum(v["con_viajes"] for v in todas)
    return {
        "choferes": vistas, "total": len(vistas), "estado": filtro, "viajes": viajes,
        "chofer_individual": bool(p.get("chofer")),
        "periodo": ({"desde": p.get("fecha_desde", ""), "hasta": p.get("fecha_hasta", "")}
                    if desde or hasta else None),
        "resumen": {"registrados": len(todas), "activos": activos, "inactivos": len(todas) - activos,
                    "con_viajes": con, "sin_viajes": len(todas) - con},
    }


def _plan_chofer_estado(ctx: _Contexto, p: dict) -> Plan:
    choferes = ctx.choferes()
    clave = _resolver_chofer(choferes, str(p["chofer"]))
    registro = choferes[clave]
    actual = registro.get("activo", True) is True
    nuevo = bool(p["activo"])
    guias = _guias_de_chofer(ctx, clave, registro)
    consecuencias = (
        ["Los resolutores de identidad sólo consideran choferes activos: guías nuevas con este chofer"
         " quedarán sin corroborar hasta reactivarlo.", "El historial documental y los viajes existentes no se modifican."]
        if not nuevo else
        ["El chofer vuelve a ser elegible para resolver identidad en guías nuevas y en la bandeja."]
    )
    return Plan(
        entidad={"tipo": "CHOFER", "id": clave, "nombre": registro.get("nombre", "")},
        valor_actual={"activo": actual}, valor_propuesto={"activo": nuevo},
        estado_base={"chofer": registro}, sin_cambios=actual == nuevo,
        afectados=_afectados_por_guias(ctx, guias), consecuencias=consecuencias,
        revalidaciones=["RECONCILIAR_BANDEJA"], archivos=("choferes", "bandeja"),
        datos={"clave": clave},
    )


def _aplicar_chofer_estado(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.catalogos import cambiar_estado_chofer
    registro = cambiar_estado_chofer(ctx.archivos["choferes"], str(plan.datos["clave"]), bool(p["activo"]))
    return {"despues": {"activo": registro.get("activo")}, "reconciliar": True}


def _plan_chofer_estado_lote(ctx: _Contexto, p: dict) -> Plan:
    """Varios choferes al MISMO estado bajo un único preview. Cada
    referencia debe resolver a exactamente un chofer (si una falla, falla
    el plan entero: nada se aplica a medias); los repetidos cuentan una vez
    y los que ya tienen el estado pedido quedan fuera de los cambios."""
    from atlas_core.catalogos import normalizar_rut
    choferes = ctx.choferes()
    claves = list(dict.fromkeys(_resolver_chofer(choferes, str(r)) for r in p["choferes"]))
    nuevo = bool(p["activo"])
    cambios = [c for c in claves if (choferes[c].get("activo", True) is True) != nuevo]
    ya = [c for c in claves if c not in cambios]
    ruts = {normalizar_rut(c): c for c in cambios} | {
        normalizar_rut(str(choferes[c].get("rut", ""))): c for c in cambios}
    ruts.pop("", None)
    guias = {str(f.get("numero_guia", "")).strip() for f in (ctx.filas() if cambios else [])
             if normalizar_rut(str(f.get("rut_chofer", ""))) in ruts}
    consecuencias = (
        ["Los resolutores de identidad sólo consideran choferes activos: guías nuevas con estos choferes"
         " quedarán sin corroborar hasta reactivarlos.", "El historial documental y los viajes existentes no se modifican."]
        if not nuevo else
        ["Los choferes vuelven a ser elegibles para resolver identidad en guías nuevas y en la bandeja."]
    )
    return Plan(
        entidad={"tipo": "CHOFERES", "id": _huella(sorted(cambios))[:32],
                 "choferes": [{"id": c, "nombre": str(choferes[c].get("nombre", ""))} for c in claves]},
        valor_actual={"activo": {c: choferes[c].get("activo", True) is True for c in claves}},
        valor_propuesto={"activo": nuevo},
        estado_base={"choferes": {c: choferes[c] for c in claves}}, sin_cambios=not cambios,
        afectados=_afectados_por_guias(ctx, guias), consecuencias=consecuencias,
        revalidaciones=["RECONCILIAR_BANDEJA"], archivos=("choferes", "bandeja"),
        datos={"cambios": cambios, "sin_cambio": ya},
    )


def _aplicar_chofer_estado_lote(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    """Reutiliza el único escritor de vigencia (`cambiar_estado_chofer`)
    chofer por chofer. Cualquier fallo (o un estado final distinto del
    pedido) se propaga: la capa restaura el respaldo del catálogo y de la
    bandeja tomado antes del primer cambio, así que el lote queda completo
    o sin aplicar. La bandeja se reconcilia UNA vez al final."""
    from atlas_core.catalogos import cambiar_estado_chofer
    nuevo = bool(p["activo"])
    for clave in plan.datos["cambios"]:
        cambiar_estado_chofer(ctx.archivos["choferes"], str(clave), nuevo)
    finales = ctx.choferes()
    despues = {c: (finales.get(c) or {}).get("activo", True) is True for c in plan.datos["cambios"]}
    incompletos = [c for c, activo in despues.items() if activo != nuevo]
    if incompletos:
        raise ErrorAccionOperacional("LOTE_INCOMPLETO", f"{len(incompletos)} chofer(es) no quedaron en el estado pedido")
    return {"despues": {"activo": despues}, "reconciliar": True}


def _plan_chofer_alias(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.catalogos import _normalizar_nombre_entidad
    choferes = ctx.choferes()
    clave = _resolver_chofer(choferes, str(p["chofer"]))
    registro = choferes[clave]
    alias = str(p["alias"])
    buscado = _normalizar_nombre_entidad(alias)
    propio = {_normalizar_nombre_entidad(str(v)) for v in (registro.get("nombre", ""), *(registro.get("aliases") or []))}
    for otra, otro in choferes.items():
        if otra != clave and isinstance(otro, dict) and buscado in {
            _normalizar_nombre_entidad(str(v)) for v in (otro.get("nombre", ""), *(otro.get("aliases") or []))
        }:
            raise ErrorAccionOperacional("CONFLICTO", "el alias ya identifica a otro chofer")
    return Plan(
        entidad={"tipo": "CHOFER", "id": clave, "nombre": registro.get("nombre", "")},
        valor_actual={"aliases": list(registro.get("aliases") or [])},
        valor_propuesto={"alias_agregado": alias}, estado_base={"chofer": registro},
        sin_cambios=buscado in propio,
        afectados=_afectados_por_guias(ctx, _guias_de_chofer(ctx, clave, registro)),
        consecuencias=["El alias pasa a resolver a este chofer en guías futuras y en la bandeja."],
        revalidaciones=["RECONCILIAR_BANDEJA"], archivos=("choferes", "bandeja"), datos={"clave": clave},
    )


def _aplicar_chofer_alias(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.catalogos import registrar_alias_seguro
    with bloqueo_sesion(ctx.catalogos, "choferes"):
        if not registrar_alias_seguro(ctx.archivos["choferes"], str(plan.datos["clave"]), str(p["alias"])):
            raise ErrorAccionOperacional("CONFLICTO", "el catálogo rechazó el alias")
    return {"despues": {"aliases": list(ctx.choferes()[str(plan.datos["clave"])].get("aliases") or [])},
            "reconciliar": True}


def _plan_chofer_vehiculo(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.asignacion_vehiculos import TEXTO_ROL, TIPO_HUMANO, ErrorAsignacion, revisar_asignacion
    from atlas_core.catalogo_vehiculos import cargar_catalogo_vehiculos
    from atlas_core.catalogos import normalizar_rut, rut_canonico_de_registro_chofer
    from atlas_core.operaciones_conversacionales import _plan_impacto_focal
    choferes = ctx.choferes()
    clave = _resolver_chofer(choferes, str(p["chofer"]))
    registro = choferes[clave]
    if registro.get("activo", True) is not True:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el chofer está inactivo")
    rut = rut_canonico_de_registro_chofer(clave, registro)
    if not rut:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el chofer no tiene RUT canónico")
    rut_normalizado = normalizar_rut(rut)
    patente = str(p["patente"])
    try:
        catalogo = cargar_catalogo_vehiculos(ctx.archivos["vehiculos"])
    except Exception as error:  # noqa: BLE001 -- ausente/corrupto: no hay vehículo que asociar
        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "catálogo de vehículos no disponible") from error
    vehiculo = next((v for v in catalogo.vehiculos if v.patente_canonica == patente), None)
    # Camión rígido (09/12/2026): rol opcional; sin él, el del tipo registrado. Combinaciones
    # incompatibles y confirmación de un tracto heredado como rígido: `asignacion_vehiculos`.
    try:
        revision = revisar_asignacion(catalogo.vehiculos, rut=rut_normalizado, patente=patente, rol=str(p.get("rol") or "").lower() or None)
    except ErrorAsignacion as error:
        codigo = "PRECONDICION_FALLIDA" if error.codigo == "VEHICULO_NO_DISPONIBLE" else error.codigo
        detalle = ("la patente no existe como vehículo CONFIRMADO y ACTIVO; esta acción no crea vehículos"
                   if error.codigo == "VEHICULO_NO_DISPONIBLE" else error.detalle)
        raise ErrorAccionOperacional(codigo, detalle) from error
    if revision["reclasificar"]:
        _exigir_permiso("Confirmar el tipo de un vehículo", "usuarios.gestionar")
    tipo = TIPO_HUMANO[revision["tipo"]]
    # Normalizado: asociaciones previas pudieron guardar el RUT con formato
    # ("18091588-5"); compararlas crudas duplicaría la misma relación.
    ruts_asociados = sorted({normalizar_rut(str(e.campos_observados.get("rut_chofer_asociado", "")))
                             for e in vehiculo.evidencias} - {""})
    impacto = _plan_impacto_focal(raiz=ctx.raiz, rut_chofer=rut_normalizado, tipo_humano=tipo,
                                  patente=patente, aplicar=False)
    consecuencias = ["Evidencia CONFIRMACION_HUMANA append-only en el vehículo; no modifica patentes documentales."]
    if revision["reclasificar"]:
        consecuencias.insert(0, f"{patente} figura como tracto heredado del catálogo antiguo, sin confirmar: queda "
                                "confirmado como camión rígido (sin rampla) por esta persona.")
    if revision["tipo"] == "CAMION_RIGIDO":
        consecuencias.append("Camión rígido: ocupa el campo del tracto de la guía y no lleva rampla.")
    if revision["rut_anterior"]:
        consecuencias.append(f"Deja de estar asignado al chofer {revision['rut_anterior']} (queda como historial).")
    return Plan(
        entidad={"tipo": "CHOFER_VEHICULO", "id": f"{clave}:{patente}", "chofer": registro.get("nombre", "")},
        valor_actual={"ruts_asociados_a_patente": ruts_asociados,
                      **({"tipo": revision["tipo_registrado"]} if revision["reclasificar"] else {})},
        valor_propuesto={"rut_chofer": rut_normalizado, "patente": patente, "tipo": tipo,
                         **({"tipo_confirmado": revision["tipo"]} if revision["reclasificar"] else {})},
        estado_base={"chofer": registro, "vehiculo": vehiculo.vehiculo_id, "ruts": ruts_asociados,
                     "tipo_registrado": revision["tipo_registrado"]},
        sin_cambios=revision["sin_cambios"],
        afectados={"decisiones_vehiculo_retirables": impacto.get("decisiones_retiradas", 0),
                   "decisiones_revisadas": impacto.get("decisiones", [])},
        consecuencias=consecuencias,
        revalidaciones=["RETIRO_FOCAL_VEHICULO_DESCONOCIDO", "RECONCILIAR_BANDEJA"],
        archivos=("vehiculos", "bandeja"),
        datos={"rut": rut_normalizado, "tipo": tipo, "reclasificar": revision["reclasificar"],
               "rol": revision["rol"], "texto_rol": TEXTO_ROL[revision["rol"]]},
    )


def _plan_vehiculo_registrar(ctx: _Contexto, p: dict) -> Plan:
    """Alta autónoma de un vehículo (Catálogos › Vehículos): misma validación que
    la revisión previa (`atlas_core.alta_vehiculos`), releída bajo el turno."""
    from atlas_core.alta_vehiculos import ErrorAltaVehiculo, validar_alta_en_ruta
    from atlas_core.catalogo_vehiculos import normalizar_patente_vehiculo
    try:
        alta = validar_alta_en_ruta(ctx.archivos["vehiculos"], p["patente"], p["tipo"])
    except ErrorAltaVehiculo as error:
        raise ErrorAccionOperacional(error.codigo, error.detalle) from error
    patente = str(alta["patente"])
    guias = {str(f.get("numero_guia", "")).strip() for f in ctx.filas()
             if patente in (normalizar_patente_vehiculo(str(f.get("patente_tracto", ""))),
                            normalizar_patente_vehiculo(str(f.get("patente_rampla", ""))))}
    consecuencias = [f"Registra {patente} como {alta['tipo_texto']} CONFIRMADO y ACTIVO de la empresa, con la "
                     "confirmación de esta persona (evidencia append-only en el catálogo de vehículos)."]
    consecuencias.append("Queda disponible de inmediato para asignarlo a un chofer"
                         + (" (sin rampla)." if alta["tipo"] == "CAMION_RIGIDO" else "."))
    if alta["similares"]:
        consecuencias.append("Atención: se parece a " + ", ".join(alta["similares"])
                             + " (difiere en un carácter que el OCR suele confundir). Verifique la patente.")
    return Plan(
        entidad={"tipo": "VEHICULO", "id": patente, "patente": patente},
        valor_actual=None,
        valor_propuesto={"patente": patente, "tipo": alta["tipo"], "estado_calidad": "CONFIRMADO",
                         "estado_vigencia": "ACTIVO"},
        estado_base={"patente": patente, "tipo": alta["tipo"], "similares": alta["similares"]},
        sin_cambios=False,
        afectados=_afectados_por_guias(ctx, guias),
        consecuencias=consecuencias,
        revalidaciones=["RECONCILIAR_BANDEJA"],
        archivos=("vehiculos", "bandeja"), datos={"tipo": alta["tipo"], "similares": alta["similares"]},
    )


def _aplicar_vehiculo_registrar(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.catalogo_vehiculos import ErrorCatalogoVehiculos, confirmar_vehiculo
    try:
        vehiculo = confirmar_vehiculo(
            ctx.archivos["vehiculos"], patente=str(plan.entidad["patente"]), tipo=str(plan.datos["tipo"]),
            actor=actor, fuente_decision=f"ACCION_OPERACIONAL:{ctx.token}", fecha=ctx.reloj(),
            observaciones=str(p.get("referencia", "")),
        )
    except ErrorCatalogoVehiculos as error:
        raise ErrorAccionOperacional("CONFLICTO", str(error)) from error
    return {"despues": {**plan.valor_propuesto, "vehiculo_id": vehiculo.vehiculo_id}, "reconciliar": True}


def _aplicar_chofer_vehiculo(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.catalogo_vehiculos import (
        ErrorCatalogoVehiculos, asociar_chofer_a_vehiculo_confirmado, confirmar_tipo_camion_rigido_heredado,
    )
    from atlas_core.operaciones_conversacionales import _plan_impacto_focal
    if plan.datos.get("reclasificar"):
        # Misma escritura protegida por el respaldo de la capa: si la asociación
        # falla, el catálogo vuelve a su estado anterior.
        try:
            confirmar_tipo_camion_rigido_heredado(
                ctx.archivos["vehiculos"], patente=str(p["patente"]), actor=actor,
                fuente_decision=f"ACCION_OPERACIONAL:{ctx.token}", fecha=ctx.reloj(),
                observaciones=str(p.get("referencia", "")),
            )
        except ErrorCatalogoVehiculos as error:
            raise ErrorAccionOperacional("CONFLICTO", str(error)) from error
    asociar_chofer_a_vehiculo_confirmado(
        ctx.archivos["vehiculos"], patente=str(p["patente"]), actor=actor,
        fuente_decision=f"ACCION_OPERACIONAL:{ctx.token}", fecha=ctx.reloj(),
        rut_chofer_asociado=str(plan.datos["rut"]), observaciones=str(p.get("referencia", "")),
    )
    impacto = _plan_impacto_focal(raiz=ctx.raiz, rut_chofer=str(plan.datos["rut"]),
                                  tipo_humano=str(plan.datos["tipo"]), patente=str(p["patente"]), aplicar=True)
    return {"despues": plan.valor_propuesto, "revalidacion_focal": impacto, "reconciliar": True}


def _plan_chofer_desasignar_vehiculo(ctx: _Contexto, p: dict) -> Plan:
    """Retira la asignación vigente de un vehículo a un chofer (09/12/2026):
    evidencia append-only en el vehículo; nada se borra. El vehículo queda
    CONFIRMADO y ACTIVO, sin chofer, disponible para otra asignación; el chofer
    puede quedar sin vehículo. Las guías del periodo asignado conservan su
    equipo (`asignacion_vehiculos.historial_asignacion`)."""
    from atlas_core.asignacion_vehiculos import TEXTO_ROL, ErrorAsignacion, revisar_desasignacion
    from atlas_core.catalogo_vehiculos import cargar_catalogo_vehiculos
    from atlas_core.catalogos import normalizar_rut, rut_canonico_de_registro_chofer
    choferes = ctx.choferes()
    clave = _resolver_chofer(choferes, str(p["chofer"]))
    registro = choferes[clave]
    rut = rut_canonico_de_registro_chofer(clave, registro)
    if not rut:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el chofer no tiene RUT canónico")
    rut_normalizado = normalizar_rut(rut)
    patente = str(p["patente"])
    try:
        catalogo = cargar_catalogo_vehiculos(ctx.archivos["vehiculos"])
    except Exception as error:  # noqa: BLE001 -- ausente/corrupto: no hay asignación que retirar
        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "catálogo de vehículos no disponible") from error
    try:
        revision = revisar_desasignacion(catalogo.vehiculos, rut=rut_normalizado, patente=patente)
    except ErrorAsignacion as error:
        codigo = "PRECONDICION_FALLIDA" if error.codigo == "VEHICULO_NO_DISPONIBLE" else error.codigo
        raise ErrorAccionOperacional(codigo, error.detalle) from error
    vehiculo = next(v for v in catalogo.vehiculos if v.patente_canonica == patente)
    texto = TEXTO_ROL[revision["rol"]]
    consecuencias = [
        f"{patente} deja de estar asignado a {registro.get('nombre') or rut_normalizado} como {texto}: evidencia "
        "CONFIRMACION_HUMANA append-only en el vehículo; no se borra nada.",
        f"{patente} sigue CONFIRMADO y ACTIVO, conserva su historial y queda disponible para otra asignación.",
        "Las guías de las fechas en que estuvo asignado conservan su equipo; no modifica viajes históricos ni "
        "patentes documentales.",
    ]
    if not revision["quedan"]:
        consecuencias.append("El chofer queda sin vehículo asignado.")
    return Plan(
        entidad={"tipo": "CHOFER_VEHICULO", "id": f"{clave}:{patente}", "chofer": registro.get("nombre", "")},
        valor_actual={"rut_chofer": rut_normalizado, "patente": patente, "tipo": revision["tipo"]},
        valor_propuesto={"rut_chofer": "", "patente": patente, "tipo": revision["tipo"],
                         "quedan_asignados": revision["quedan"]},
        estado_base={"vehiculo": vehiculo.vehiculo_id, "evidencias": len(vehiculo.evidencias),
                     "rut_vigente": rut_normalizado},
        sin_cambios=False,
        afectados={},
        consecuencias=consecuencias,
        revalidaciones=["RECONCILIAR_BANDEJA"],
        archivos=("vehiculos", "bandeja"),
        datos={"rut": rut_normalizado, "rol": revision["rol"], "texto_rol": texto, "quedan": revision["quedan"]},
    )


def _aplicar_chofer_desasignar_vehiculo(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.catalogo_vehiculos import ErrorCatalogoVehiculos, desasignar_chofer_de_vehiculo
    try:
        desasignar_chofer_de_vehiculo(
            ctx.archivos["vehiculos"], patente=str(p["patente"]), actor=actor,
            fuente_decision=f"ACCION_OPERACIONAL:{ctx.token}", fecha=ctx.reloj(),
            rut_chofer_liberado=str(plan.datos["rut"]), observaciones=str(p.get("referencia", "")),
        )
    except ErrorCatalogoVehiculos as error:
        raise ErrorAccionOperacional("CONFLICTO", str(error)) from error
    return {"despues": plan.valor_propuesto, "reconciliar": True}


# =============================================================== OBRAS / DESTINOS


def _evidencia_operador(ctx: _Contexto, actor: str, campos: Mapping[str, str]):
    from atlas_core.catalogo_obras_destinos import Evidencia, ResultadoEvidencia, TipoEvidencia
    return Evidencia(
        tipo=TipoEvidencia.CATALOGO.value, identificador_fuente=f"ACCION_OPERACIONAL:{ctx.token}",
        referencia_hash="", campos_observados={k: str(v) for k, v in campos.items()},
        fecha=ctx.reloj().astimezone(timezone.utc).isoformat(), actor_proceso=actor,
        resultado=ResultadoEvidencia.SOPORTA.value,
    )


def _guias_por_obra(ctx: _Contexto, claves: set[str]) -> set[str]:
    from atlas_core.catalogo_obras_destinos import normalizar_nombre_obra
    return {str(f.get("numero_guia", "")).strip() for f in ctx.filas()
            if normalizar_nombre_obra(str(f.get("obra_destino", ""))) in claves}


def _obra(ctx: _Contexto, obra_id: str):
    obra = next((o for o in ctx.catalogo_obras().listar_obras() if o.obra_id == obra_id), None)
    if obra is None:
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "obra inexistente")
    return obra


def _consultar_obras(ctx: _Contexto, p: dict) -> object:
    from atlas_core.catalogo_obras_destinos import normalizar_nombre_obra
    catalogo = ctx.catalogo_obras()
    clave = normalizar_nombre_obra(str(p.get("nombre", "")))
    relaciones = catalogo.listar_relaciones()
    obras = [o for o in catalogo.listar_obras()
             if not clave or clave in {normalizar_nombre_obra(x) for x in (o.nombre_canonico, *o.aliases_documentales)}]
    return {"obras": [
        {"obra_id": o.obra_id, "nombre": o.nombre_canonico, "aliases": list(o.aliases_documentales),
         "estado": o.estado, "vigencia": o.estado_vigencia,
         "relaciones": [{"destino_id": r.destino_id, "estado": r.estado} for r in relaciones if r.obra_id == o.obra_id]}
        for o in obras[:200]], "total": len(obras)}


def _plan_obra_registrar(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.catalogo_clientes import CatalogoClientes
    from atlas_core.catalogo_obras_destinos import normalizar_nombre_obra
    try:
        cliente = CatalogoClientes(ctx.archivos["clientes"]).obtener(str(p["cliente_id"]))
    except Exception as error:  # noqa: BLE001
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "cliente inexistente") from error
    if cliente.estado_vigencia != "ACTIVO":
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "cliente inactivo")
    nombre = str(p["nombre_obra"])
    clave = normalizar_nombre_obra(nombre)
    if not clave:
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "nombre_obra sin contenido normalizable")
    compatibles = [o for o in ctx.catalogo_obras().listar_obras() if o.estado_vigencia == "ACTIVO"
                   and clave in {normalizar_nombre_obra(x) for x in (o.nombre_canonico, *o.aliases_documentales)}]
    if len(compatibles) > 1:
        raise ErrorAccionOperacional("ENTIDAD_AMBIGUA", "el nombre coincide con más de una obra activa")
    existente = compatibles[0] if compatibles else None
    return Plan(
        entidad={"tipo": "OBRA", "id": existente.obra_id if existente else "", "nombre": nombre},
        valor_actual=({"obra_id": existente.obra_id, "estado": existente.estado} if existente else None),
        valor_propuesto={"nombre_obra": nombre, "cliente": cliente.razon_social, "estado": "OBSERVADA"},
        estado_base={"coincidentes": [o.a_dict() for o in compatibles]},
        sin_cambios=existente is not None,
        afectados=_afectados_por_guias(ctx, _guias_por_obra(ctx, {clave})),
        consecuencias=["Registra la obra como identidad global OBSERVADA (no confirma destino)."],
        revalidaciones=["REVALIDACION_REACTIVA_OBRA", "RECONCILIAR_BANDEJA"],
        archivos=("obras_destinos", "bandeja"), datos={"cliente_id": cliente.cliente_id},
    )


def _aplicar_obra_registrar(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.revalidacion_reactiva_tecnica import revalidar_tras_cambio_catalogo
    resultado = ctx.catalogo_obras().registrar_observacion(
        cliente_id=str(plan.datos["cliente_id"]), nombre_obra=str(p["nombre_obra"]),
        alias_documental=str(p.get("alias_documental", "")),
        evidencia=_evidencia_operador(ctx, actor, {"nombre_obra": str(p["nombre_obra"]),
                                                   "referencia": str(p.get("referencia", ""))}),
    )
    reactiva = revalidar_tras_cambio_catalogo(ctx.archivos["obras_destinos"], obra_id=resultado.obra.obra_id)
    return {"despues": {"obra_id": resultado.obra.obra_id, "estado": resultado.obra.estado},
            "revalidacion_focal": reactiva, "reconciliar": True}


def _plan_obra_corregir(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.catalogo_obras_destinos import normalizar_nombre_obra
    obra = _obra(ctx, str(p["obra_id"]))
    if obra.estado_vigencia != "ACTIVO":
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "obra inactiva")
    nombre = str(p["nombre_canonico"])
    aliases = list(p.get("aliases") or [])
    claves_actuales = {normalizar_nombre_obra(x) for x in (obra.nombre_canonico, *obra.aliases_documentales)}
    propuestas = {normalizar_nombre_obra(x) for x in (nombre, *aliases)}
    for otra in ctx.catalogo_obras().listar_obras():
        if otra.obra_id != obra.obra_id and otra.estado_vigencia == "ACTIVO" and propuestas & {
            normalizar_nombre_obra(x) for x in (otra.nombre_canonico, *otra.aliases_documentales)
        }:
            raise ErrorAccionOperacional("CONFLICTO", "la identidad propuesta colisiona con otra obra activa")
    sin_cambios = nombre == obra.nombre_canonico and propuestas <= claves_actuales
    return Plan(
        entidad={"tipo": "OBRA", "id": obra.obra_id, "nombre": obra.nombre_canonico},
        valor_actual={"nombre_canonico": obra.nombre_canonico, "aliases": list(obra.aliases_documentales)},
        valor_propuesto={"nombre_canonico": nombre, "aliases_agregados": aliases},
        estado_base={"obra": obra.a_dict()}, sin_cambios=sin_cambios,
        afectados=_afectados_por_guias(ctx, _guias_por_obra(ctx, claves_actuales | propuestas)),
        consecuencias=["Cambia el nombre canónico; el nombre anterior queda como alias si se incluye en aliases "
                       "o si el nuevo canónico era un alias de esta obra (ese alias deja de serlo).",
                       "No altera estado, relaciones ni cliente de la obra."],
        revalidaciones=["REVALIDACION_REACTIVA_OBRA", "RECONCILIAR_BANDEJA"],
        archivos=("obras_destinos", "bandeja"),
    )


def _aplicar_obra_corregir(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.revalidacion_reactiva_tecnica import revalidar_tras_cambio_catalogo
    obra = ctx.catalogo_obras().actualizar_identidad_obra(
        str(p["obra_id"]), nombre_canonico=str(p["nombre_canonico"]), aliases_documentales=list(p.get("aliases") or []),
        evidencia=_evidencia_operador(ctx, actor, {"nombre_canonico": str(p["nombre_canonico"]),
                                                   "referencia": str(p.get("referencia", ""))}),
    )
    reactiva = revalidar_tras_cambio_catalogo(ctx.archivos["obras_destinos"], obra_id=obra.obra_id)
    return {"despues": {"nombre_canonico": obra.nombre_canonico, "aliases": list(obra.aliases_documentales)},
            "revalidacion_focal": reactiva, "reconciliar": True}


def _plan_obra_consolidar_duplicada(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.catalogo_obras_destinos import EstadoObra, EstadoRelacion, EstadoVigencia, normalizar_nombre_obra
    principal = _obra(ctx, str(p["obra_principal_id"]))
    duplicada = _obra(ctx, str(p["obra_duplicada_id"]))
    if principal.obra_id == duplicada.obra_id:
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "las obras deben ser distintas")
    ya_consolidada = (
        duplicada.estado_vigencia == EstadoVigencia.INACTIVO.value
        and any(e.tipo == "CATALOGO"
                and e.campos_observados.get("operacion") == "CONSOLIDACION_OBRA_DUPLICADA"
                and e.campos_observados.get("obra_duplicada_id") == duplicada.obra_id
                for e in principal.evidencias)
    )
    if not ya_consolidada:
        if principal.estado != EstadoObra.CONFIRMADA.value or principal.estado_vigencia != EstadoVigencia.ACTIVO.value:
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "la obra principal debe estar CONFIRMADA y ACTIVA")
        if duplicada.estado not in {EstadoObra.OBSERVADA.value, EstadoObra.CANDIDATA.value} or duplicada.estado_vigencia != EstadoVigencia.ACTIVO.value:
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el duplicado debe estar OBSERVADO/CANDIDATO y ACTIVO")
        if not principal.cliente_id or principal.cliente_id != duplicada.cliente_id:
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "las obras no tienen el mismo cliente de procedencia")
    relaciones = ctx.catalogo_obras().listar_relaciones()
    relaciones_duplicada = [r for r in relaciones if r.obra_id == duplicada.obra_id]
    relaciones_principal = [r for r in relaciones if r.obra_id == principal.obra_id]
    if not ya_consolidada and any(r.estado == EstadoRelacion.CONFIRMADA.value for r in relaciones_duplicada):
        raise ErrorAccionOperacional("AMBIGUEDAD_REQUIERE_HUMANO", "el duplicado tiene una relación CONFIRMADA")
    destinos_principal = {r.destino_id for r in relaciones if r.obra_id == principal.obra_id
                           and r.estado not in {EstadoRelacion.RECHAZADA.value, EstadoRelacion.INACTIVA.value}}
    pendientes = [r for r in relaciones_duplicada if r.estado == EstadoRelacion.PENDIENTE.value]
    if not ya_consolidada and any(r.destino_id in destinos_principal for r in pendientes):
        raise ErrorAccionOperacional("AMBIGUEDAD_REQUIERE_HUMANO", "una relación pendiente colisiona con la obra principal")
    claves = {normalizar_nombre_obra(n) for n in (principal.nombre_canonico, *principal.aliases_documentales,
                                                   duplicada.nombre_canonico, *duplicada.aliases_documentales)}
    guias = _guias_por_obra(ctx, claves)
    return Plan(
        entidad={"tipo": "CONSOLIDACION_OBRA", "id": f"{principal.obra_id}:{duplicada.obra_id}",
                 "obra_principal_id": principal.obra_id, "obra_duplicada_id": duplicada.obra_id},
        valor_actual={"principal": principal.a_dict(), "duplicada": duplicada.a_dict()},
        valor_propuesto={"conservar_obra_id": principal.obra_id, "inactivar_obra_id": duplicada.obra_id,
                         "aliases_agregados": [n for n in (duplicada.nombre_canonico, *duplicada.aliases_documentales)
                                              if normalizar_nombre_obra(n) not in {normalizar_nombre_obra(x) for x in (principal.nombre_canonico, *principal.aliases_documentales)}],
                         "relaciones_pendientes_a_trasladar": [r.relacion_id for r in pendientes]},
        estado_base={"principal": principal.a_dict(), "duplicada": duplicada.a_dict(),
                     "relaciones_principal": [r.a_dict() for r in relaciones_principal],
                     "relaciones_duplicada": [r.a_dict() for r in relaciones_duplicada]},
        sin_cambios=ya_consolidada,
        afectados={**_afectados_por_guias(ctx, guias),
                    "relaciones_principal": [r.relacion_id for r in relaciones_principal],
                    "relaciones_duplicada": [r.relacion_id for r in relaciones_duplicada]},
        consecuencias=["Conserva la obra principal CONFIRMADA y marca el duplicado como INACTIVO; no borra obras, evidencias ni documentos.",
                       "Traslada sólo relaciones PENDIENTES sin colisión; una relación CONFIRMADA bloquea la acción para revisión humana.",
                       "Agrega los nombres del duplicado como aliases documentales de la obra principal."],
        revalidaciones=["RECONCILIAR_BANDEJA_SIN_OCR"], archivos=("obras_destinos", "bandeja"),
    )


def _aplicar_obra_consolidar_duplicada(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    resultado = ctx.catalogo_obras().consolidar_obra_duplicada(
        str(p["obra_principal_id"]), str(p["obra_duplicada_id"]),
        evidencia=_evidencia_operador(ctx, actor, {"referencia": str(p.get("referencia", ""))}),
    )
    return {"despues": {"obra_principal_id": resultado["principal"].obra_id,
                         "obra_duplicada_id": resultado["duplicada"].obra_id,
                         "estado_duplicada": resultado["duplicada"].estado,
                         "vigencia_duplicada": resultado["duplicada"].estado_vigencia,
                         "relaciones_trasladadas": list(resultado["relaciones_trasladadas"])},
            "reconciliar": True}


def _plan_destino_consolidar_duplicado(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.catalogo_destinos import (
        MOTIVOS_RESOLUBLES_POR_ELECCION, ErrorCatalogoDestinos, destino_consolidado_en, distancia_entre_destinos_m,
        motivo_destinos_no_consolidables,
    )
    catalogo = ctx.catalogo_destinos()
    try:
        canonico = catalogo.obtener(str(p["destino_canonico_id"]))
        duplicado = catalogo.obtener(str(p["destino_duplicado_id"]))
    except ErrorCatalogoDestinos as error:
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "destino inexistente") from error
    ya_consolidado = destino_consolidado_en(duplicado) == canonico.destino_id
    motivo = "" if ya_consolidado else motivo_destinos_no_consolidables(canonico, duplicado)
    if motivo in {"MISMO_DESTINO", "CANONICO_NO_CONFIRMADO_ACTIVO", "DUPLICADO_NO_ACTIVO"}:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", f"destinos no consolidables: {motivo}")
    # Misma calle, número y comuna con puntos distintos: sólo la ubicación
    # elegida explícitamente por una persona la resuelve (nunca el Motor).
    elegida = p.get("ubicacion_elegida") is True and motivo in MOTIVOS_RESOLUBLES_POR_ELECCION
    if motivo and not elegida:
        raise ErrorAccionOperacional("AMBIGUEDAD_REQUIERE_HUMANO",
                                     f"no está acreditado que sean el mismo punto físico: {motivo}")
    ids = {canonico.destino_id, duplicado.destino_id}
    relaciones = [r for r in ctx.catalogo_obras().listar_relaciones() if r.destino_id in ids]
    instantanea = ctx.instantanea_documental()
    decisiones = [e for e in instantanea["ledger"].get("aplicaciones", [])
                  if isinstance(e, dict) and str(e.get("destino_id") or "") in ids]
    guias = {str((e.get("documento") or {}).get("numero_guia") or "") for e in decisiones}
    for fila in instantanea["filas"]:
        try:
            convergencia = json.loads(fila.get("metricas_procesamiento_json") or "{}").get("convergencia_destino_confirmado")
        except (ValueError, AttributeError):
            continue
        if isinstance(convergencia, dict) and convergencia.get("destino_id") in ids:
            guias.add(str(fila.get("numero_guia") or ""))
    guias.discard("")
    return Plan(
        entidad={"tipo": "CONSOLIDACION_DESTINO", "id": f"{canonico.destino_id}:{duplicado.destino_id}",
                 "destino_canonico_id": canonico.destino_id, "destino_duplicado_id": duplicado.destino_id},
        valor_actual={"canonico": canonico.a_dict(), "duplicado": duplicado.a_dict()},
        valor_propuesto={"conservar_destino_id": canonico.destino_id, "inactivar_destino_id": duplicado.destino_id,
                         "relaciones_conservadas": sorted(r.relacion_id for r in relaciones),
                         "decisiones_conservadas": sorted(str(e.get("decision_id") or "") for e in decisiones)},
        estado_base={"canonico": canonico.a_dict(), "duplicado": duplicado.a_dict(),
                     "relaciones": [r.a_dict() for r in relaciones]},
        sin_cambios=ya_consolidado,
        afectados={**_afectados_por_guias(ctx, guias),
                   "relaciones": [{"relacion_id": r.relacion_id, "obra_id": r.obra_id, "destino_id": r.destino_id,
                                   "estado": r.estado} for r in relaciones],
                   "decisiones": [{"decision_id": e.get("decision_id"), "tipo": e.get("tipo"),
                                   "numero_guia": (e.get("documento") or {}).get("numero_guia"),
                                   "destino_id": e.get("destino_id")} for e in decisiones]},
        consecuencias=[
            "Conserva el destino canónico CONFIRMADO sin cambios y marca el duplicado INACTIVO; no borra destinos, "
            "relaciones, decisiones ni evidencias.",
            "Las relaciones y decisiones que citan el ID histórico se conservan tal cual (trazabilidad); "
            "las resoluciones vigentes dejan de verlo como alternativa.",
            "Una dirección idéntica a la del duplicado se reutiliza en el destino canónico: nunca se recrea.",
            "No recalcula rutas ni modifica el dataset documental.",
            *([f"Ubicación elegida por la persona: se conserva el punto del destino canónico "
               f"({canonico.latitud}, {canonico.longitud}); el punto del duplicado ({duplicado.latitud}, "
               f"{duplicado.longitud}"
               + (f", a {distancia_entre_destinos_m(canonico, duplicado):.0f} m"
                  if distancia_entre_destinos_m(canonico, duplicado) is not None else "")
               + ") queda sólo como historial."] if elegida else []),
        ],
        revalidaciones=["RECONCILIAR_BANDEJA_SIN_OCR"], archivos=("destinos_maestros", "bandeja"),
        datos={"ubicacion_elegida": elegida},
    )


def _aplicar_destino_consolidar_duplicado(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    resultado = ctx.catalogo_destinos().consolidar_destino_duplicado(
        str(p["destino_canonico_id"]), str(p["destino_duplicado_id"]),
        actor=f"{actor}/{ctx.confirmado_por}",
        referencia=f"ACCION_OPERACIONAL:{ctx.token}" + (f" {p['referencia']}" if p.get("referencia") else ""),
        ubicacion_elegida=bool((plan.datos or {}).get("ubicacion_elegida")),
    )
    return {"despues": {"destino_canonico_id": resultado["canonico"].destino_id,
                        "destino_duplicado_id": resultado["duplicado"].destino_id,
                        "vigencia_duplicado": resultado["duplicado"].estado_vigencia},
            "reconciliar": True, "servicio": "CatalogoDestinos.consolidar_destino_duplicado"}


def _plan_destino_registrar(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.catalogo_destinos import EstadoBusquedaDestino
    if ("latitud" in p) != ("longitud" in p):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "latitud y longitud van juntas")
    # Misma búsqueda que hará la aplicación (`crear_o_reutilizar_global`):
    # la vista previa nunca promete crear lo que luego se reutiliza.
    resuelto = ctx.catalogo_destinos().buscar_reutilizable_global(
        str(p["direccion"]), comuna=str(p.get("comuna", "")), region=str(p.get("region", "")),
        latitud=p.get("latitud"), longitud=p.get("longitud"))
    if resuelto.estado == EstadoBusquedaDestino.AMBIGUA:
        raise ErrorAccionOperacional(
            "ENTIDAD_AMBIGUA", "la dirección coincide con más de un destino activo"
            + (f" o con uno no verificable ({resuelto.motivo})" if resuelto.motivo else ""))
    existente = resuelto.destino
    # Un destino EQUIVALENTE (no exacto) se reutiliza sin recibir coordenadas.
    equivalente = existente is not None and bool(resuelto.motivo)
    sin_cambios = existente is not None and existente.estado_calidad == "CONFIRMADO" and (
        "latitud" not in p or existente.latitud is not None or equivalente)
    return Plan(
        entidad={"tipo": "DESTINO", "id": existente.destino_id if existente else "", "direccion": p["direccion"]},
        valor_actual=(existente.a_dict() if existente else None),
        valor_propuesto={k: p[k] for k in ("direccion", "comuna", "region", "latitud", "longitud") if k in p}
        | {"estado_calidad": "CONFIRMADO"},
        estado_base={"destino": existente.a_dict() if existente else None}, sin_cambios=sin_cambios,
        consecuencias=[(f"Reutiliza el destino equivalente {existente.direccion} ({resuelto.motivo}); "
                        "sólo puede promoverse a CONFIRMADO, sin recibir coordenadas."
                        if equivalente else
                        "Promueve el destino existente a CONFIRMADO (nunca degrada ni sobrescribe coordenadas)."
                        if existente else "Crea un destino global CONFIRMADO por el operador.")],
        revalidaciones=["REVALIDACION_REACTIVA_DESTINO", "RECONCILIAR_BANDEJA"],
        archivos=("destinos_maestros", "bandeja"),
    )


def _aplicar_destino_registrar(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.catalogo_destinos import EstadoCalidadDestino
    from atlas_core.revalidacion_reactiva_tecnica import revalidar_tras_cambio_catalogo
    destino = ctx.catalogo_destinos().crear_o_reutilizar_global(
        nombre_destino=str(p.get("nombre_destino") or p["direccion"]), direccion=str(p["direccion"]),
        comuna=str(p.get("comuna", "")), region=str(p.get("region", "")),
        fuente=f"ACCION_OPERACIONAL:{actor}", latitud=p.get("latitud"), longitud=p.get("longitud"),
        estado_calidad=EstadoCalidadDestino.CONFIRMADO,
    )
    reactiva = revalidar_tras_cambio_catalogo(ctx.archivos["destinos_maestros"], destino=destino)
    return {"despues": {"destino_id": destino.destino_id, "estado_calidad": destino.estado_calidad},
            "revalidacion_focal": reactiva, "reconciliar": True}


# Chile continental + insular cercano: una coordenada fuera (p. ej. signos
# invertidos) nunca es un punto de entrega de esta operación.
_LATITUD_CHILE, _LONGITUD_CHILE = (-56.0, -17.0), (-76.0, -66.0)


def _plan_destino_coordenada(ctx: _Contexto, p: dict) -> Plan:
    """Coordenada canónica confirmada por humano para un destino EXISTENTE.
    Deja el destino CONFIRMADO con fuente COORDENADA_CANONICA_CONFIRMADA:
    desde ahí `_destino_con_coordenada_canonica_para` la reutiliza para todo
    DESPACHAR A que coincida exactamente con su dirección o alias."""
    from atlas_core.catalogo_destinos import ErrorCatalogoDestinos
    from atlas_core.rutas.destino_entrega import (
        FUENTE_COORDENADA_CANONICA_CONFIRMADA, plan_impacto_coordenada_canonica,
    )
    latitud, longitud = float(p["latitud"]), float(p["longitud"])
    if not (_LATITUD_CHILE[0] <= latitud <= _LATITUD_CHILE[1] and _LONGITUD_CHILE[0] <= longitud <= _LONGITUD_CHILE[1]):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "la coordenada no está en Chile (revise signos y orden)")
    try:
        destino = ctx.catalogo_destinos().obtener(str(p["destino_id"]))
    except ErrorCatalogoDestinos as error:
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "destino inexistente") from error
    if destino.estado_vigencia != "ACTIVO":
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el destino no está activo")
    if not str(destino.direccion or "").strip():
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el destino no tiene dirección con qué coincidir")
    guias = list(plan_impacto_coordenada_canonica(destino=destino, filas=ctx.filas()).guias)
    sin_cambios = (destino.estado_calidad == "CONFIRMADO" and destino.fuente == FUENTE_COORDENADA_CANONICA_CONFIRMADA
                   and destino.latitud == latitud and destino.longitud == longitud)
    consecuencias = [
        f"Toda guía cuyo DESPACHAR A sea exactamente {destino.direccion!r} (o un alias del destino) "
        "se ruteará a este punto, sin geocodificar.",
        f"Se recalcula ahora la ruta de {len(guias)} guía(s)" + (f": {', '.join(guias)}." if guias else "."),
    ]
    if destino.latitud is not None and not sin_cambios:
        consecuencias.insert(0, f"Reemplaza la coordenada actual ({destino.latitud}, {destino.longitud}).")
    if destino.estado_calidad != "CONFIRMADO":
        consecuencias.append(f"El destino pasa de {destino.estado_calidad} a CONFIRMADO.")
    return Plan(
        entidad={"tipo": "DESTINO", "id": destino.destino_id, "direccion": destino.direccion},
        valor_actual={"latitud": destino.latitud, "longitud": destino.longitud,
                      "estado_calidad": destino.estado_calidad, "fuente": destino.fuente},
        valor_propuesto={"latitud": latitud, "longitud": longitud, "estado_calidad": "CONFIRMADO",
                         "fuente": FUENTE_COORDENADA_CANONICA_CONFIRMADA},
        estado_base={"destino": destino.a_dict(), "guias": guias}, sin_cambios=sin_cambios,
        afectados=_afectados_por_guias(ctx, set(guias)), consecuencias=consecuencias,
        revalidaciones=["MANTENIMIENTO_FOCAL_GUIAS", "RECONCILIAR_BANDEJA", "REGENERAR_REPORTE_VIAJES"],
        archivos=("destinos_maestros", "bandeja"), datos={"guias": guias},
    )


def _aplicar_destino_coordenada(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.catalogo_destinos import EstadoCalidadDestino
    catalogo = ctx.catalogo_destinos()
    destino_id = str(p["destino_id"])
    # Con el lock de decisión tomado, la revalidación reactiva del catálogo
    # se aparta (DECISION_EN_CURSO): la revalidación focal la hace esta
    # acción UNA vez, con el destino ya completo (CONFIRMADO + coordenada).
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        if plan.valor_actual["estado_calidad"] != EstadoCalidadDestino.CONFIRMADO.value:
            catalogo.editar(destino_id, estado_calidad=EstadoCalidadDestino.CONFIRMADO.value,
                            modificacion_manual=True)
        destino = catalogo.confirmar_coordenada_canonica(
            destino_id, latitud=float(p["latitud"]), longitud=float(p["longitud"]),
            actor=f"{actor}/{ctx.confirmado_por}",
            referencia=f"ACCION_OPERACIONAL:{ctx.token}" + (f" {p['referencia']}" if p.get("referencia") else ""),
        )
    return {"despues": {"latitud": destino.latitud, "longitud": destino.longitud,
                        "estado_calidad": destino.estado_calidad, "fuente": destino.fuente},
            "reconciliar": True, "guias_revalidar": list(plan.datos["guias"]), "regenerar_reporte": True,
            "servicio": "CatalogoDestinos.confirmar_coordenada_canonica"}


MOTIVO_COORDENADA_NO_CONFIRMADA = "COORDENADA_NO_CONFIRMADA"


def _filas_de_guias_para_destino(ctx: _Contexto, destino, guias: list[str]) -> list[dict[str, str]]:
    """Exactamente una fila por guía, y su DESPACHAR A debe ser la dirección
    del destino; si no, ninguna (nunca se elige entre varias filas)."""
    from atlas_core.revalidacion_documental import _direcciones_documentales_compatibles
    filas = ctx.filas()
    elegidas = []
    for guia in guias:
        candidatas = [f for f in filas if str(f.get("numero_guia", "")) == guia
                      and _direcciones_documentales_compatibles(destino.direccion, f.get("despachar_a_crudo", ""))]
        if len(candidatas) != 1:
            raise ErrorAccionOperacional(
                "PRECONDICION_FALLIDA",
                f"la guía {guia} no tiene exactamente un documento con la dirección {destino.direccion!r}")
        elegidas.append(candidatas[0])
    return elegidas


def _plan_destino_retirar_coordenada(ctx: _Contexto, p: dict) -> Plan:
    """Retira una coordenada NO verificada de un destino CONFIRMADO (identidad
    humana intacta) y deja pendiente la ruta de sus guías: nunca asigna otra
    coordenada ni recalcula a un punto aproximado."""
    from atlas_core.catalogo_destinos import ErrorCatalogoDestinos
    try:
        destino = ctx.catalogo_destinos().obtener(str(p["destino_id"]))
    except ErrorCatalogoDestinos as error:
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "destino inexistente") from error
    if destino.estado_vigencia != "ACTIVO" or destino.estado_calidad != "CONFIRMADO":
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el destino no está CONFIRMADO y activo")
    guias = [str(g) for g in p["guias"]]
    filas = _filas_de_guias_para_destino(ctx, destino, guias)
    comuna = str(p.get("comuna") or "").strip().upper()
    sin_cambios = (destino.latitud is None and destino.longitud is None
                   and (not comuna or destino.comuna == comuna)
                   and all(f.get("estado_ruta") != "RUTA_CALCULADA" for f in filas))
    return Plan(
        entidad={"tipo": "DESTINO", "id": destino.destino_id, "direccion": destino.direccion, "guias": guias},
        valor_actual={"latitud": destino.latitud, "longitud": destino.longitud, "comuna": destino.comuna,
                      "rutas": {f["numero_guia"]: [f.get("estado_ruta"), f.get("distancia_km")] for f in filas}},
        valor_propuesto={"latitud": None, "longitud": None, "comuna": comuna or destino.comuna,
                         "rutas": {f["numero_guia"]: ["REQUIERE_REVISION", MOTIVO_COORDENADA_NO_CONFIRMADA]
                                   for f in filas}},
        estado_base={"destino": destino.a_dict(), "filas": filas}, sin_cambios=sin_cambios,
        afectados=_afectados_por_guias(ctx, set(guias)),
        consecuencias=[
            "Se retira la coordenada no verificada del destino; su identidad (dirección confirmada) no cambia.",
            "No se asigna ninguna coordenada nueva: la ruta de las guías queda pendiente hasta una ubicación válida.",
            "No se reabre la revisión de destino: la dirección ya está confirmada.",
        ],
        revalidaciones=["MANTENIMIENTO_FOCAL_GUIAS", "RECONCILIAR_BANDEJA", "REGENERAR_REPORTE_VIAJES"],
        archivos=("destinos_maestros", "dataset", "bandeja"),
        datos={"guias": guias, "archivos": [f["archivo"] for f in filas], "comuna": comuna},
    )


def _aplicar_destino_retirar_coordenada(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.revalidacion_documental import invalidar_derivados_ruta
    destino_id = str(p["destino_id"])
    nota = (f"COORDENADA_RETIRADA_NO_VERIFICADA ({plan.valor_actual['latitud']}, {plan.valor_actual['longitud']}) "
            f"ACCION_OPERACIONAL:{ctx.token} {actor}/{ctx.confirmado_por}"
            + (f" {p['referencia']}" if p.get("referencia") else ""))[:500]
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        catalogo = ctx.catalogo_destinos()
        previa = str(catalogo.obtener(destino_id).observacion or "").strip()
        destino = catalogo.editar(
            destino_id, modificacion_manual=True, limpiar_coordenadas=True,
            comuna=plan.datos["comuna"] or None, observacion=(f"{previa} | {nota}" if previa else nota),
        )
        with bloqueo_sesion(ctx.actual, "revalidacion_dataset"):
            from atlas_core.revalidacion_documental import _escribir_filas_completas, _leer_filas
            filas = _leer_filas(ctx.archivos["dataset"])
            archivos = set(plan.datos["archivos"])
            for fila in filas:
                if fila.get("archivo") in archivos:
                    fila.update(invalidar_derivados_ruta())
                    fila["estado_ruta"] = "REQUIERE_REVISION"
                    fila["motivo_ruta"] = MOTIVO_COORDENADA_NO_CONFIRMADA
                    fila["direccion_entrega"] = ""
                    fila["localidad_entrega"] = destino.comuna
            _escribir_filas_completas(ctx.archivos["dataset"], filas)
    return {"despues": {"latitud": destino.latitud, "longitud": destino.longitud, "comuna": destino.comuna,
                        "guias_pendientes": list(plan.datos["guias"])},
            "reconciliar": True, "guias_revalidar": list(plan.datos["guias"]), "regenerar_reporte": True,
            "servicio": "CatalogoDestinos.editar(limpiar_coordenadas=True)"}


def _plan_obra_destino(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.catalogo_obras_destinos import normalizar_nombre_obra
    obra = _obra(ctx, str(p["obra_id"]))
    if obra.estado_vigencia != "ACTIVO" or obra.estado in {"RECHAZADA", "INACTIVA"}:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "una obra rechazada o inactiva no puede vincularse")
    try:
        destino = ctx.catalogo_destinos().obtener(str(p["destino_id"]))
    except Exception as error:  # noqa: BLE001
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "destino inexistente") from error
    if destino.estado_vigencia != "ACTIVO":
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "destino inactivo")
    relaciones = [r for r in ctx.catalogo_obras().listar_relaciones() if r.obra_id == obra.obra_id]
    propia = [r for r in relaciones if r.destino_id == destino.destino_id]
    terminal = [r for r in propia if r.estado in {"RECHAZADA", "INACTIVA"}]
    if terminal and not any(r.estado in {"PENDIENTE", "CONFIRMADA"} for r in propia):
        raise ErrorAccionOperacional(
            "PRECONDICION_FALLIDA", "la relación fue rechazada/inactivada antes; esta acción no la reactiva",
        )
    otras_confirmadas = [r.destino_id for r in relaciones if r.estado == "CONFIRMADA" and r.destino_id != destino.destino_id]
    consecuencias = ["Relación obra↔destino CONFIRMADA por humano: las guías de esta obra podrán rutear a ese destino."]
    if otras_confirmadas:
        consecuencias.append(
            f"La obra ya tiene {len(otras_confirmadas)} otro(s) destino(s) confirmado(s): la resolución única se abstendrá.")
    claves = {normalizar_nombre_obra(x) for x in (obra.nombre_canonico, *obra.aliases_documentales)}
    return Plan(
        entidad={"tipo": "RELACION_OBRA_DESTINO", "id": f"{obra.obra_id}:{destino.destino_id}",
                 "obra": obra.nombre_canonico, "destino": destino.direccion or destino.nombre_destino},
        valor_actual={"relaciones": [{"destino_id": r.destino_id, "estado": r.estado} for r in relaciones]},
        valor_propuesto={"destino_id": destino.destino_id, "estado": "CONFIRMADA"},
        estado_base={"obra": obra.a_dict(), "relaciones": [r.a_dict() for r in relaciones],
                     "destino_vigencia": destino.estado_vigencia},
        sin_cambios=any(r.estado == "CONFIRMADA" for r in propia),
        afectados=_afectados_por_guias(ctx, _guias_por_obra(ctx, claves)), consecuencias=consecuencias,
        revalidaciones=["REVALIDACION_REACTIVA_OBRA", "RECONCILIAR_BANDEJA"],
        archivos=("obras_destinos", "bandeja"),
        datos={"pendiente": next((r.relacion_id for r in propia if r.estado == "PENDIENTE"), ""),
               "cliente_id": obra.cliente_id},
    )


def _aplicar_obra_destino(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    catalogo = ctx.catalogo_obras()
    relacion_id = str(plan.datos.get("pendiente") or "")
    if not relacion_id:
        observacion = catalogo.registrar_observacion(
            cliente_id=str(p.get("cliente_id") or plan.datos.get("cliente_id") or ""),
            nombre_obra=_obra(ctx, str(p["obra_id"])).nombre_canonico, destino_id=str(p["destino_id"]),
            evidencia=_evidencia_operador(ctx, actor, {"destino_id": str(p["destino_id"]),
                                                       "referencia": str(p.get("referencia", ""))}),
        )
        if observacion.relacion is None or observacion.obra.obra_id != str(p["obra_id"]):
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el catálogo no pudo crear la relación")
        relacion_id = observacion.relacion.relacion_id
    # `confirmar_relacion` ya dispara la revalidación reactiva focal.
    relacion = catalogo.confirmar_relacion(
        relacion_id, actor=actor, fuente_confirmacion="ACCION_OPERACIONAL",
        observaciones=str(p.get("observaciones", "")), identificador_fuente=f"ACCION_OPERACIONAL:{ctx.token}",
    )
    return {"despues": {"relacion_id": relacion.relacion_id, "estado": relacion.estado}, "reconciliar": True}


# =============================================================== DOCUMENTO


def _campos_documentales() -> tuple[str, ...]:
    from atlas_core.campos_documentales import CAMPOS_DOCUMENTALES_CONTROLADOS, CAMPOS_FOCALES_CONOCIDOS
    return tuple(sorted({*CAMPOS_FOCALES_CONOCIDOS, *CAMPOS_DOCUMENTALES_CONTROLADOS}))


def _fila_documento(ctx: _Contexto, guia: str, archivo: str) -> dict[str, str]:
    if not guia.isdigit() and (guia != GUIA_AUSENTE_DOCUMENTAL or not archivo):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "un documento sin folio requiere archivo exacto")
    filas = [f for f in ctx.filas() if str(f.get("numero_guia", "")).strip() == guia
             and (not archivo or str(f.get("archivo", "")) == archivo)]
    if not filas:
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "documento inexistente en el dataset")
    if len(filas) > 1:
        raise ErrorAccionOperacional("ENTIDAD_AMBIGUA", "la guía tiene varios documentos; indique 'archivo'")
    return filas[0]


def _decision_obsoleta_por_campo(decision: Mapping[str, object], archivo: str, campo: str, valor: str,
                                 transporte_anterior: str = "") -> bool:
    documento = decision.get("documento") or {}
    if str(documento.get("archivo", "")) != archivo:
        return False
    if str(decision.get("campo", "")) == campo and str(decision.get("valor_documental", "")).strip() != valor:
        return True
    # Corrección de transporte: una tarjeta del mismo archivo que sigue
    # identificando el documento por el transporte anterior depende de él
    # (la independencia de evidencia se cuenta por transporte).
    return bool(transporte_anterior) and str(documento.get("numero_transporte", "")).strip() == transporte_anterior


def _transporte(fila: Mapping[str, str]) -> str:
    return str(fila.get("numero_transporte", "")).strip()


def _eventos_viaje_origen(ctx: _Contexto, transporte: str, guias: set[str]) -> list[dict]:
    """Eventos ACTIVOS del transporte. Un evento es una marca del viaje
    (estadía, observación, devolución, doble vuelta) que no depende de la
    planta de origen: se conserva y se informa. Se bloquea sólo un registro
    ilegible o un evento cuyo vínculo con el viaje es inconsistente (vínculo
    incompleto o guías que no pertenecen a este transporte)."""
    from atlas_core.agrupacion_viajes import _clave as clave_transporte
    registro = _leer_json(ctx.archivos["eventos_operacionales"], {"eventos": []})
    if not isinstance(registro, dict) or not isinstance(registro.get("eventos"), list):
        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "el registro de eventos es inválido")
    if any(not isinstance(e, dict) for e in registro["eventos"]):
        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "el registro de eventos contiene entradas inválidas")
    activos = [e for e in registro["eventos"] if e.get("estado", "ACTIVO") == "ACTIVO"
               and clave_transporte(e.get("numero_transporte", "")) == clave_transporte(transporte)]
    for evento in activos:
        numeros = evento.get("numeros_guia")
        if numeros is None:
            numeros = []
        if (evento.get("vinculo_completo") is False or not isinstance(numeros, list)
                or not {str(n).strip() for n in numeros} <= guias):
            raise ErrorAccionOperacional(
                "PRECONDICION_FALLIDA",
                f"el evento {evento.get('tipo_evento') or 'operacional'} del transporte no está vinculado "
                "de forma consistente a sus guías; revíselo antes de corregir el origen")
    return activos


def _plan_documento_planta_origen(ctx: _Contexto, p: dict) -> Plan:
    """Origen de un viaje ya determinado, corregido desde una de sus guías.

    El origen es del viaje físico (transporte): todas sus guías cambian
    juntas para que viaje, entregas y rutas no queden con dos orígenes. Se
    abstiene ante cualquier dependencia que la corrección no puede mantener
    coherente: revisión de origen pendiente (se usa esa tarjeta), agrupación
    activa, documento en investigación, guías sin folio o repetidas,
    transporte no válido y eventos con vínculo inconsistente.

    Un destino confirmado por una persona NO bloquea: es independiente del
    origen. Se conservan su decisión (dirección, comuna, cliente, obra) y
    sus coordenadas; sólo la ruta guardada, que salió de la planta
    anterior, se invalida y se recalcula desde la nueva planta."""
    from atlas_core.aislamiento_empresas import empresa_de_raiz, empresa_proceso
    from atlas_core.agrupacion_viajes import _clave as clave_transporte
    from atlas_core.catalogo_plantas import CatalogoPlantas
    from atlas_core.destino_operacional import (destino_vigente, identidades_destino_confirmado, proyectar_destino,
                                               ubicacion_confirmada)
    from atlas_core.investigacion_documental import archivos_en_investigacion

    empresa = empresa_de_raiz(ctx.raiz)
    if empresa != empresa_proceso():
        raise ErrorAccionOperacional("EMPRESA_INCOMPATIBLE", "la empresa de la raíz no corresponde al proceso")
    fila = _fila_documento(ctx, str(p["numero_guia"]), str(p.get("archivo", "")))
    archivo, guia, transporte = str(fila.get("archivo", "")).strip(), str(fila.get("numero_guia", "")).strip(), _transporte(fila)
    if not archivo or not guia.isdigit():
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "la guía requiere archivo y folio identificables")
    if not transporte.isdigit():
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA",
                                     "la guía no tiene un número de transporte válido; corrija primero el transporte")
    try:
        destinos_confirmados = identidades_destino_confirmado(ctx.archivos["ledger_decisiones"])
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        if not isinstance(ledger, dict) or not isinstance(ledger.get("aplicaciones"), list):
            raise ValueError("ledger sin aplicaciones válidas")
        plantas = CatalogoPlantas(ctx.catalogos / "plantas.json").listar()
        en_investigacion = archivos_en_investigacion(ctx.raiz)
    except (OSError, ValueError) as error:
        raise ErrorAccionOperacional("ESTADO_ILEGIBLE",
                                     "no se pudo verificar el catálogo, el ledger o las investigaciones") from error
    planta = next((x for x in plantas if x.planta_id == p["planta_id"] and
                   x.estado_calidad == "CONFIRMADA" and x.estado_vigencia == "ACTIVA"), None)
    if planta is None:
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "la planta no está confirmada y activa")
    viaje = [f for f in ctx.filas() if clave_transporte(_transporte(f)) == clave_transporte(transporte)]
    identidades = [(str(f.get("archivo", "")).strip(), str(f.get("numero_guia", "")).strip()) for f in viaje]
    if any(not a or not g.isdigit() for a, g in identidades):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA",
                                     "otra guía del transporte no tiene archivo o folio identificable")
    guias = [g for _, g in identidades]
    if len(set(guias)) != len(guias) or len({a for a, _ in identidades}) != len(identidades):
        raise ErrorAccionOperacional("ENTIDAD_AMBIGUA", "el transporte tiene guías o documentos repetidos")
    for a, g in identidades:
        if a in en_investigacion:
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", f"la guía {g} del viaje está en investigación")
    destinos = []
    for f in sorted(viaje, key=lambda f: str(f.get("numero_guia", ""))):
        a, g = str(f.get("archivo", "")).strip(), str(f.get("numero_guia", "")).strip()
        vigente = destino_vigente(f, ledger)
        if ((a, g) in destinos_confirmados) != (vigente is not None):
            # Fail closed: el ledger y la proyección no coinciden en si la
            # guía tiene destino humano; no se adivina cuál vale.
            raise ErrorAccionOperacional(
                "ESTADO_ILEGIBLE", f"no pude identificar con certeza el destino confirmado de la guía {g}")
        if vigente is None:
            continue
        actual = proyectar_destino(f, ledger)
        destinos.append({"archivo": a, "numero_guia": g, "decision_id": vigente["decision_id"],
                         "direccion": vigente["direccion"], "comuna": vigente["comuna"],
                         "conservar_estado_operacional": vigente["conservar"],
                         "con_coordenadas": ubicacion_confirmada(f, vigente) is not None,
                         "ruta_anterior": {c: str(actual.get(c) or "") for c in (
                             "distancia_km", "duracion_min", "estado_ruta", "latitud_entrega",
                             "longitud_entrega", "proveedor_ruta")}})
    conjunto = set(guias)
    if any(d.get("tipo") == "ORIGEN_NO_CONFIRMADO" and d.get("estado", "PENDIENTE") == "PENDIENTE"
           and str((d.get("documento") or {}).get("numero_guia", "")).strip() in conjunto
           for d in ctx.decisiones()):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA",
                                     "el viaje tiene una revisión de origen pendiente; corríjalo desde esa revisión")
    eventos = _eventos_viaje_origen(ctx, transporte, conjunto)
    registro_grupos = _leer_json(ctx.archivos["agrupaciones_viaje"], {"schema_version": 1, "agrupaciones": []})
    if (not isinstance(registro_grupos, dict) or registro_grupos.get("schema_version") != 1
            or not isinstance(registro_grupos.get("agrupaciones"), list)):
        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "el registro de agrupaciones es inválido")
    if any(not isinstance(a, dict) or (a.get("estado") == "ACTIVA" and not isinstance(a.get("transportes"), list))
           for a in registro_grupos["agrupaciones"]):
        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "el registro de agrupaciones contiene entradas inválidas")
    agrupaciones = [a for a in registro_grupos["agrupaciones"] if a.get("estado") == "ACTIVA"]
    if any(clave_transporte(transporte) in {clave_transporte(t) for t in a.get("transportes") or []}
           for a in agrupaciones):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el transporte pertenece a una agrupación activa")
    anterior = {"planta_origen": str(fila.get("planta_origen_nombre") or ""),
                "planta_id": str(fila.get("planta_origen_id") or "")}
    propuesto = {"planta_origen": planta.nombre, "planta_id": planta.planta_id}
    documentos = [{"archivo": str(f.get("archivo", "")).strip(), "numero_guia": str(f.get("numero_guia", "")).strip(),
                   "planta_origen": str(f.get("planta_origen_nombre") or ""),
                   "planta_id": str(f.get("planta_origen_id") or ""),
                   "origen_determinado_por": str(f.get("origen_determinado_por") or ""),
                   "evidencia_origen": str(f.get("evidencia_origen") or ""),
                   "distancia_km": str(f.get("distancia_km") or ""),
                   "estado_ruta": str(f.get("estado_ruta") or "")}
                  for f in sorted(viaje, key=lambda f: str(f.get("numero_guia", "")))]
    cambian = [d for d in documentos if d["planta_id"] != planta.planta_id]
    consecuencias = []
    if len(documentos) > 1:
        consecuencias.append(f"El origen es del viaje: cambia en sus {len(documentos)} guías ("
                             + ", ".join(d["numero_guia"] for d in documentos) + ").")
    por_archivo = {d["archivo"]: d for d in destinos}
    for d in cambian:
        destino = por_archivo.get(d["archivo"])
        anterior_km = (destino["ruta_anterior"]["distancia_km"] if destino else d["distancia_km"])
        km = f"{anterior_km} km" if anterior_km else "sin ruta calculada"
        if destino is None:
            consecuencias.append(f"Guía {d['numero_guia']}: {d['planta_origen'] or 'sin origen'} → {planta.nombre}; "
                                 f"la ruta anterior ({km}) se invalida y se recalcula desde la nueva planta.")
        else:
            hasta = ("sus mismas coordenadas confirmadas" if destino["con_coordenadas"]
                     else "esa misma dirección y comuna confirmadas")
            consecuencias.append(
                f"Guía {d['numero_guia']}: {d['planta_origen'] or 'sin origen'} → {planta.nombre}; "
                f"se conserva el destino confirmado {destino['direccion']}, {destino['comuna']}, con su cliente "
                "y obra (sin volver a pedir su confirmación); "
                f"la ruta anterior ({km}) se invalida y se recalcula desde {planta.nombre} hasta {hasta}"
                + ("; sigue requiriendo comprobación." if destino["conservar_estado_operacional"] else "."))
    consecuencias.append("Si la ruta no puede calcularse queda pendiente; no se conserva una distancia obsoleta.")
    humanas = [d["numero_guia"] for d in cambian if d["origen_determinado_por"] == "CONFIRMACION_HUMANA"]
    if humanas:
        consecuencias.append("Reemplaza el origen confirmado antes por una persona en la guía "
                             + ", ".join(humanas) + ".")
    if eventos:
        consecuencias.append("Se conservan los eventos del viaje: "
                             + ", ".join(sorted({str(e.get("tipo_evento") or "EVENTO") for e in eventos})) + ".")
    consecuencias.append("El documento, el OCR y la evidencia de origen anterior se conservan.")
    return Plan(entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": guia,
                         "numero_transporte": transporte, "empresa": empresa},
                valor_actual=anterior, valor_propuesto=propuesto,
                estado_base={"fila": fila, "viaje": viaje, "planta": vars(planta),
                             "eventos": eventos, "agrupaciones": agrupaciones, "destinos": destinos},
                sin_cambios=not cambian and all(d["origen_determinado_por"] == "CONFIRMACION_HUMANA"
                                                for d in documentos),
                afectados={"guias": [d["numero_guia"] for d in documentos], "numero_transporte": transporte,
                           "empresa": empresa, "documentos": documentos},
                consecuencias=consecuencias,
                revalidaciones=["RECALCULAR_RUTA", "RECONCILIAR_BANDEJA", "REGENERAR_REPORTE_VIAJES"],
                archivos=("dataset", "bandeja", "ledger_decisiones"),
                datos={"archivo": archivo, "guia": guia, "transporte": transporte, "empresa": empresa,
                       "documentos": documentos, "destinos": destinos})


def _rutas_destino_confirmado(ctx: _Contexto, plan: Plan) -> dict[str, dict]:
    """Ruta nueva (planta corregida -> destino confirmado) de cada guía con
    destino humano cuya planta cambia, calculada ANTES de tomar el lock del
    dataset. Las decisiones con «conservar estado» no tienen ruta propia."""
    from atlas_core.destino_operacional import destino_vigente, recalcular_ruta_desde_planta, ubicacion_confirmada
    nueva = plan.valor_propuesto["planta_id"]
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
    filas = {str(f.get("archivo", "")).strip(): f for f in plan.estado_base["viaje"]}
    rutas = {}
    for destino in plan.datos.get("destinos") or []:
        fila = filas.get(destino["archivo"])
        if fila is None or str(fila.get("planta_origen_id") or "") == nueva:
            continue
        vigente = destino_vigente(fila, ledger)
        if vigente is None or vigente["decision_id"] != destino["decision_id"]:
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA",
                                         f"el destino confirmado de la guía {destino['numero_guia']} cambió")
        rutas[destino["archivo"]] = recalcular_ruta_desde_planta(
            nueva, vigente["direccion"], vigente["comuna"], ubicacion_confirmada(fila, vigente), fila=fila,
            carpeta_catalogos=ctx.catalogos, proveedor_rutas=ctx.proveedor_rutas,
            proveedor_rutas_fallback=ctx.proveedor_rutas_fallback)
    return rutas


def _aplicar_documento_planta_origen(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.agrupacion_viajes import _clave as clave_transporte
    from atlas_core.revalidacion_documental import (_leer_filas, _escribir_filas_completas,
        invalidar_derivados_ruta, derivar_estado_ruta_tras_cambio_origen,
        revalidar_ruta_sin_destino_calculado_sin_ocr, revalidar_indicadores_documentales_sin_ocr)
    archivo, guia = plan.datos["archivo"], plan.datos["guia"]
    documentos = plan.datos["documentos"]
    from atlas_core.recalculo_ruta_planta import CLAVE_RUTA_OPERACIONAL, _metricas
    base = {str(f.get("archivo", "")).strip(): f for f in plan.estado_base["viaje"]}
    nueva = plan.valor_propuesto["planta_id"]
    # Destinos confirmados: el proveedor se consulta fuera del lock; la ruta
    # nueva se escribe junto con la planta, así ningún lector ve la planta
    # nueva con la distancia de la anterior.
    rutas_destino = _rutas_destino_confirmado(ctx, plan)
    instante = ctx.reloj().astimezone(timezone.utc).isoformat()
    fuente = f"ACCION_OPERACIONAL:{ctx.token}"
    destinos_ledger = []
    with bloqueo_sesion(ctx.actual, "revalidacion_dataset"):
        filas = _leer_filas(ctx.archivos["dataset"], completas=True)
        viaje = [f for f in filas if clave_transporte(_transporte(f)) == clave_transporte(plan.datos["transporte"])]
        if len(viaje) != len(base) or any(base.get(str(f.get("archivo", "")).strip()) != f for f in viaje):
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el viaje cambió desde la confirmación")
        destinos = {d["archivo"]: d for d in plan.datos.get("destinos") or []}
        for fila in viaje:
            clave = str(fila.get("archivo", "")).strip()
            if clave in rutas_destino:
                destino, ruta = destinos[clave], rutas_destino[clave]
                metricas = _metricas(fila)
                previa = metricas.get(CLAVE_RUTA_OPERACIONAL)
                metricas[CLAVE_RUTA_OPERACIONAL] = {
                    "decision_id": destino["decision_id"], "direccion": destino["direccion"],
                    "comuna": destino["comuna"], "ruta": ruta, "planta_origen_id": nueva,
                    "calculado_en": instante, "fuente": fuente}
                auditoria = metricas.get("recalculo_ruta_origen")
                auditoria = list(auditoria) if isinstance(auditoria, list) else []
                auditoria.append({"fecha": instante, "fuente": fuente, "decision_destino_id": destino["decision_id"],
                                  "planta_anterior_id": str(fila.get("planta_origen_id") or ""),
                                  "planta_nueva_id": nueva, "ruta_anterior": destino["ruta_anterior"],
                                  "registro_anterior": previa, "ruta_nueva": ruta})
                metricas["recalculo_ruta_origen"] = auditoria
                fila["metricas_procesamiento_json"] = json.dumps(metricas, ensure_ascii=False)
                destinos_ledger.append({**destino, "ruta_nueva": ruta})
            elif clave in destinos:
                destinos_ledger.append({**destinos[clave], "ruta_nueva": None})
        for fila in viaje:
            # Sólo una planta que realmente cambia invalida la ruta: una
            # distancia calculada desde la planta anterior nunca se publica.
            if str(fila.get("planta_origen_id") or "") != nueva:
                fila.update(invalidar_derivados_ruta())
                fila.update(estado_ruta="REQUIERE_REVISION", motivo_ruta="ORIGEN_MODIFICADO_RUTA_PENDIENTE")
            fila.update(planta_origen_id=nueva, planta_origen_nombre=plan.valor_propuesto["planta_origen"],
                        origen_determinado_por="CONFIRMACION_HUMANA",
                        evidencia_origen=f"ACCION_OPERACIONAL:{ctx.token}")
            fila.update(derivar_estado_ruta_tras_cambio_origen(fila))
        _escribir_filas_completas(ctx.archivos["dataset"], filas)
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        ledger.setdefault("aplicaciones", []).append({
            "decision_id": f"ACCION_OPERACIONAL:{ctx.token}", "tipo": "CORRECCION_ORIGEN_OPERACIONAL",
            "accion": "CORREGIR_PLANTA_ORIGEN", "actor": actor, "confirmado_por": ctx.confirmado_por,
            "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
            "empresa": plan.datos["empresa"], "documento": {"archivo": archivo, "numero_guia": guia,
                                                             "numero_transporte": plan.datos["transporte"]},
            "origen_anterior": plan.valor_actual, "origen_confirmado": plan.valor_propuesto,
            "evidencia_anterior": plan.estado_base["fila"].get("evidencia_origen", ""),
            # Estado previo de CADA guía del viaje (origen, fuente, evidencia y
            # ruta): la corrección queda auditable y reversible por documento.
            "documentos_viaje": documentos,
            # Destinos humanos del viaje: la decisión no cambia; se registra
            # la ruta que salía de la planta anterior y la recalculada.
            "destinos_confirmados": destinos_ledger,
            "referencia": str(p.get("referencia", "")),
        })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    guias = {d["numero_guia"] for d in documentos}
    revalidar_ruta_sin_destino_calculado_sin_ocr(
        ruta_dataset=ctx.archivos["dataset"], carpeta_catalogos=ctx.catalogos,
        proveedor_rutas=ctx.proveedor_rutas, proveedor_rutas_fallback=ctx.proveedor_rutas_fallback,
        guias_objetivo=guias)
    indicadores = revalidar_indicadores_documentales_sin_ocr(ruta_dataset=ctx.archivos["dataset"],
                                                              guias_objetivo=guias)
    for d in documentos:
        actual = _fila_documento(ctx, d["numero_guia"], d["archivo"])
        if (actual.get("planta_origen_id") != nueva
                or actual.get("origen_determinado_por") != "CONFIRMACION_HUMANA"):
            raise ErrorAccionOperacional("PERSISTENCIA_NO_VERIFICADA",
                                         f"la planta no quedó guardada en la guía {d['numero_guia']}")
    return {"despues": plan.valor_propuesto, "reconciliar": True, "guias_revalidar": [],
            "revalidacion_focal": indicadores,
            "omitir_convergencia_mobile": True, "regenerar_reporte": True}


def _precondiciones_cambio_transporte(ctx: _Contexto, fila: Mapping[str, str], nuevo: str) -> dict[str, object]:
    """Bloqueos de `numero_transporte` que el reparador no puede ver
    (eventos y agrupaciones viven fuera del dataset) y las filas de los dos
    viajes involucrados, que el preview muestra."""
    from atlas_core.agrupacion_viajes import agrupaciones_activas
    from atlas_core.numero_transporte import clave as clave_aza
    anterior = _transporte(fila)
    filas = ctx.filas()
    archivo = str(fila.get("archivo", ""))
    registro_eventos = _leer_json(ctx.archivos["eventos_operacionales"], {"eventos": []})
    if not isinstance(registro_eventos, dict) or not isinstance(registro_eventos.get("eventos", []), list):
        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "el registro de eventos operacionales es inválido")
    eventos_destino: list[dict] = []
    for transporte in (t for t in (anterior, nuevo) if t):
        eventos = [e for e in registro_eventos.get("eventos") or []
                   if isinstance(e, dict) and e.get("estado", "ACTIVO") == "ACTIVO"
                   and clave_aza(e.get("numero_transporte", "")) == clave_aza(transporte)]
        if eventos and transporte == anterior:
            # Sacar la guía de un viaje con eventos dejaría la observación,
            # la estadía o el adicional apuntando a un viaje que cambió.
            raise ErrorAccionOperacional(
                "PRECONDICION_FALLIDA",
                f"el transporte {transporte} tiene {len(eventos)} evento(s) operacional(es) activo(s); "
                "resuélvalos primero",
            )
        if eventos:
            # Caso real 377119 (493927/493929): AGREGAR una guía a un viaje
            # con eventos no los altera. Un evento es una marca del viaje
            # (se une por transporte y `viaje_id`, que no cambian): se
            # conserva íntegro y sólo se amplía su lista de guías. Se
            # bloquea únicamente un evento cuyo vínculo es inconsistente.
            guias_viaje = {str(f.get("numero_guia", "")).strip() for f in filas
                           if _transporte(f) == nuevo and str(f.get("archivo", "")) != archivo}
            for evento in eventos:
                numeros = evento.get("numeros_guia")
                if (evento.get("naturaleza", "MARCA_VIAJE") != "MARCA_VIAJE"
                        or evento.get("vinculo_completo") is False or not isinstance(numeros, list)
                        or not {str(n).strip() for n in numeros} <= guias_viaje):
                    raise ErrorAccionOperacional(
                        "PRECONDICION_FALLIDA",
                        f"el evento {evento.get('tipo_evento') or 'operacional'} del transporte {transporte} "
                        "no está vinculado de forma consistente a sus guías; revíselo antes de agregar la guía")
            eventos_destino = eventos
        agrupaciones = [a for a in agrupaciones_activas(ctx.actual)
                        if clave_aza(transporte) in {clave_aza(t) for t in a.get("transportes") or []}]
        if agrupaciones:
            raise ErrorAccionOperacional(
                "PRECONDICION_FALLIDA",
                f"el transporte {transporte} participa en una agrupación de viaje activa "
                f"({agrupaciones[0].get('agrupacion_id', '')}); desagrúpelo primero",
            )
    origen = [f for f in filas if anterior and _transporte(f) == anterior and str(f.get("archivo", "")) != archivo]
    # P-028: `nuevo` llega en forma canónica; el viaje destino se busca EXACTO
    # (una lectura OCR incompleta nunca se toma como ese viaje).
    destino = [f for f in filas if _transporte(f) == nuevo and str(f.get("archivo", "")) != archivo]
    # P-028: regla única de integridad al unir la guía a un viaje existente.
    # Contradicción de chofer o fecha: bloquea siempre. Datos faltantes: la
    # vista previa lo advierte y sólo la confirmación explícita de la persona
    # (este canal nunca aplica sin ella) une la guía.
    from atlas_core.integridad_viaje import verificar_pertenencia
    verificacion = verificar_pertenencia(fila, destino, numero_transporte=nuevo)
    if not verificacion.admitida:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", verificacion.mensaje)
    avisos = []
    if verificacion.faltantes:
        avisos = [f"ADVERTENCIA: {verificacion.mensaje}", *verificacion.avisos,
                  f"Original de la guía: {archivo}. Confirme sólo si lo revisó y la guía pertenece a ese viaje."]
    return {"origen": origen, "destino": destino, "avisos": avisos, "faltantes": list(verificacion.faltantes),
            "eventos_destino": _ampliacion_eventos(eventos_destino, fila, destino)}


def _fecha_unica_viaje(filas: list[Mapping[str, str]]) -> str:
    """Fecha ISO del viaje si todas sus guías con fecha legible coinciden."""
    from atlas_core.registro_eventos_operacionales import _fecha_operacional_iso
    fechas = {_fecha_operacional_iso(f.get("fecha", "")) for f in filas} - {""}
    return next(iter(fechas)) if len(fechas) == 1 else ""


def _ampliacion_eventos(eventos: list[dict], fila: Mapping[str, str],
                        destino: list[Mapping[str, str]]) -> list[dict]:
    """Plan de la ampliación de cada evento del viaje destino: la guía se
    agrega a su vínculo y, si todas las guías del viaje resultante coinciden
    en una fecha distinta de la guardada, se actualiza su fecha operacional.
    Nota, estado, montos y procedencias no cambian."""
    guia = str(fila.get("numero_guia", "")).strip()
    fecha = _fecha_unica_viaje([*destino, fila])
    plan = []
    for evento in eventos:
        antes = [str(n).strip() for n in evento.get("numeros_guia") or []]
        fecha_antes = str(evento.get("fecha_operacional") or "")
        plan.append({
            "evento_id": str(evento.get("evento_id", "")), "version": evento.get("version"),
            "tipo_evento": str(evento.get("tipo_evento", "")), "nota": str(evento.get("nota") or ""),
            "numeros_guia_antes": antes,
            "numeros_guia_despues": antes + ([guia] if guia and guia not in antes else []),
            "fecha_operacional_antes": fecha_antes,
            "fecha_operacional_despues": fecha if fecha and fecha != fecha_antes else fecha_antes,
        })
    return plan


# Caso real 484396 (0000369573, SALOMÓN PIZARRO): desde una tarjeta de rampla,
# «la patente es TG8925» se aplicó como rampla aunque TG8925 es el TRACTO
# confirmado y asignado a ese chofer. Una patente que el catálogo confirma
# inequívocamente como el OTRO tipo nunca se guarda en este campo: se rechaza
# y se indica el campo que corresponde, sin moverla. Patente desconocida,
# no confirmada o de un tipo sin campo propio (camión rígido): como siempre.
# Confirmada con ambos tipos: no se elige, se pide revisión del catálogo.
_TIPO_VEHICULO_POR_CAMPO = {"patente_tracto": "TRACTO", "patente_rampla": "CARRO"}
_CAMPO_POR_TIPO_VEHICULO = {tipo: campo for campo, tipo in _TIPO_VEHICULO_POR_CAMPO.items()}
_NOMBRE_CAMPO_PATENTE = {"patente_tracto": "tracto", "patente_rampla": "rampla"}


def _validar_tipo_patente_para_campo(ctx: _Contexto, campo: str, valor: str) -> None:
    esperado = _TIPO_VEHICULO_POR_CAMPO.get(campo)
    if esperado is None:
        return
    from atlas_core.catalogo_vehiculos import cargar_catalogo_vehiculos, normalizar_patente_vehiculo
    from atlas_core.catalogos import normalizar_rut
    from atlas_core.equipo_operacional import asignaciones_vigentes_con_fecha
    patente = normalizar_patente_vehiculo(valor)
    if not patente:
        return
    try:
        vehiculos = cargar_catalogo_vehiculos(ctx.archivos["vehiculos"]).vehiculos
    except Exception:  # noqa: BLE001 -- sin catálogo no hay evidencia de tipo: comportamiento de siempre
        return
    confirmados = [
        v for v in vehiculos
        if v.estado_calidad == "CONFIRMADO" and v.estado_vigencia == "ACTIVO"
        and (v.patente_canonica == patente or patente in (v.aliases or ()))
    ]
    tipos = {v.tipo for v in confirmados}
    if not tipos or tipos == {esperado}:
        return
    if len(tipos) > 1:
        raise ErrorAccionOperacional(
            "TIPO_VEHICULO_AMBIGUO",
            f"la patente {patente} figura confirmada como {' y '.join(sorted(tipos))} en el catálogo de vehículos; "
            f"no se guardó como {_NOMBRE_CAMPO_PATENTE[campo]}. Requiere revisión del catálogo. No se corrigió nada.",
        )
    tipo = next(iter(tipos))
    correcto = _CAMPO_POR_TIPO_VEHICULO.get(tipo)
    if correcto is None:
        return
    asignacion = ""
    vigente = asignaciones_vigentes_con_fecha(vehiculos).get(confirmados[0].patente_canonica)
    if vigente:
        rut = vigente[0]
        nombre = next((str(r.get("nombre") or "") for clave, r in ctx.choferes().items()
                       if isinstance(r, Mapping) and normalizar_rut(clave) == rut), "")
        asignacion = f", asignado a {nombre or 'RUT ' + rut}"
    raise ErrorAccionOperacional(
        "PATENTE_DE_OTRO_TIPO",
        f"{patente} está confirmada como {_NOMBRE_CAMPO_PATENTE[correcto]} en el catálogo de vehículos{asignacion}; "
        f"corresponde al campo {_NOMBRE_CAMPO_PATENTE[correcto]}, no a {_NOMBRE_CAMPO_PATENTE[campo]}. "
        f"No se corrigió nada. Para guardarla, corrige el campo «{_NOMBRE_CAMPO_PATENTE[correcto]}».",
    )


def _validar_cliente_catalogado(ctx: _Contexto, fila: Mapping[str, str], valor: str) -> None:
    """El cliente de una guía sólo se corrige a un cliente ACTIVO que ya existe
    en el catálogo, escrito con su razón social canónica. El reparador acepta
    cualquier texto y retira CLIENTE_NUEVA_ENTIDAD_NO_CATALOGADA: sin esta
    guardia, un nombre inventado quedaría como cliente válido. Tampoco se
    acepta si el RUT de cliente de la guía pertenece a OTRO cliente activo
    (el documento quedaría contradictorio)."""
    from atlas_core.catalogo_clientes import CatalogoClientes, normalizar_nombre_cliente, normalizar_rut_cliente
    clave = normalizar_nombre_cliente(valor)
    activos = [c for c in CatalogoClientes(ctx.archivos["clientes"]).listar() if c.estado_vigencia == "ACTIVO"]
    coincidentes = [c for c in activos if clave and clave in {
        normalizar_nombre_cliente(x) for x in (c.razon_social, c.nombre_comercial, *c.aliases) if x}]
    if not coincidentes:
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA",
                                     f"{valor!r} no es un cliente activo del catálogo; no se crean clientes al corregir")
    if len(coincidentes) > 1:
        raise ErrorAccionOperacional("ENTIDAD_AMBIGUA", f"{valor!r} coincide con más de un cliente activo")
    cliente = coincidentes[0]
    if valor != cliente.razon_social:
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO",
                                     f"use la razón social del catálogo: {cliente.razon_social}")
    def rut_o_vacio(texto: object) -> str:
        try:
            return normalizar_rut_cliente(str(texto or ""))
        except Exception:  # noqa: BLE001 -- RUT ilegible o "No encontrado": no prueba nada
            return ""

    rut = rut_o_vacio(fila.get("rut_cliente", ""))
    duenos = {c.cliente_id: c.razon_social for c in activos if rut and rut_o_vacio(c.rut) == rut}
    if duenos and cliente.cliente_id not in duenos:
        raise ErrorAccionOperacional(
            "CONFLICTO", f"el RUT de cliente de la guía ({fila.get('rut_cliente')}) pertenece a "
                         f"{', '.join(sorted(duenos.values()))}; corrija primero el RUT del cliente")


def _plan_documento_campo(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.investigacion_documental import archivos_en_investigacion
    from atlas_core.reprocesamiento_reparador import CAMPOS_DOCUMENTALES_CONTROLADOS, reparar_documento_focal_con_valores_conocidos
    fila = _fila_documento(ctx, str(p["numero_guia"]), str(p.get("archivo", "")))
    archivo = str(fila.get("archivo", ""))
    if archivo in archivos_en_investigacion(ctx.raiz):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el documento está en investigación (cuarentena)")
    campo, valor = str(p["campo"]).lower(), str(p["valor"])
    if campo == "numero_transporte":
        # P-028 (493929): todo canal (B1, ficha, Revisión, Envíos Mobile, lote)
        # escribe la forma canónica. «377119» es 0000377119, y así el
        # transporte coincide con su viaje y con sus duplicados.
        from atlas_core import numero_transporte as transporte_aza
        canonico = transporte_aza.canonico(valor)
        if not canonico:
            raise ErrorAccionOperacional("PARAMETRO_INVALIDO", transporte_aza.explicar_invalido(valor))
        valor = p["valor"] = canonico
    # Antes de comparar con el valor actual: repetir una patente ya mal
    # ubicada debe explicar el tipo, no responder «sin cambios».
    _validar_tipo_patente_para_campo(ctx, campo, valor)
    if campo == "cliente":
        _validar_cliente_catalogado(ctx, fila, valor)
    advertencia_rut = ""
    if campo in {"rut_chofer", "rut_cliente"}:
        from atlas_core.validadores import validar_rut_chileno
        from atlas_core.modelos import EstadoValidacion
        from atlas_core.catalogos import normalizar_rut, _normalizar_nombre_chofer
        from atlas_core.edicion_ficha_b1 import identidades_edicion
        if validar_rut_chileno(valor).estado != EstadoValidacion.VALIDO:
            raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "El RUT no tiene formato o dígito verificador válido.")
        tipo = "chofer" if campo == "rut_chofer" else "cliente"
        nombre = _normalizar_nombre_chofer(str(fila.get(tipo) or ""))
        coincidencias = [i for i in identidades_edicion(ctx)[tipo] if nombre and _normalizar_nombre_chofer(i["nombre"]) == nombre]
        if len(coincidencias) == 1 and normalizar_rut(valor) != normalizar_rut(coincidencias[0]["rut"]):
            advertencia_rut = (f"DISCREPANCIA: el RUT indicado no coincide con el catálogo de {tipo} "
                                f"({coincidencias[0]['rut']}). Se corrige solo el documento; el catálogo no cambia.")
    actual = str(fila.get(campo, "")).strip()
    if actual == valor:
        sin_cambios = True
        if campo == "fecha":
            from atlas_core.alertas_fecha import alerta_fecha
            ledger_fecha = _leer_json(ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
            aplicaciones_fecha = ledger_fecha.get("aplicaciones", []) if isinstance(ledger_fecha, dict) else []
            if alerta_fecha(fila, aplicaciones_fecha):
                sin_cambios = False
    else:
        # El propio reparador focal valida el valor y el guardián del ledger
        # (dry-run: nunca escribe).
        try:
            simulacion = reparar_documento_focal_con_valores_conocidos(
                raiz_atlas=ctx.raiz, archivo=archivo, valores={campo: valor}, dry_run=True,
                reconciliar=False, tipos_ledger_superables=frozenset({TIPO_LEDGER_CORRECCION}),
                superar_resoluciones_automaticas=True,
                numero_guia=str(fila.get("numero_guia", "")),
                campos_adicionales_permitidos=frozenset(CAMPOS_DOCUMENTALES_CONTROLADOS),
            )
        except ValueError as error:
            # La fila del documento no es única o no es de la guía: nunca se elige otra.
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", str(error)) from error
        if simulacion["campos_bloqueados_por_ledger"]:
            raise ErrorAccionOperacional(
                "CAMPO_FIJADO_POR_DECISION_HUMANA",
                "una decisión de Revisión ya fijó este campo; corríjalo desde esa decisión",
            )
        if simulacion.get("duplicados_guia_transporte"):
            raise ErrorAccionOperacional(
                "PRECONDICION_FALLIDA",
                f"ya existe la guía {fila.get('numero_guia', '')} con transporte {valor} "
                f"({', '.join(simulacion['duplicados_guia_transporte'])})",
            )
        if not simulacion["cambios"]:
            raise ErrorAccionOperacional("PARAMETRO_INVALIDO", f"valor no válido para {campo}")
        sin_cambios = False
    if campo == "numero_transporte":
        return _plan_documento_transporte(ctx, p, fila, sin_cambios=sin_cambios)
    if campo == "fecha":
        plan = _plan_documento_fecha(ctx, fila, actual, valor, sin_cambios=sin_cambios)
        if actual == valor and not sin_cambios:
            plan.datos["confirmar_fecha_existente"] = True
            plan.consecuencias = ["La fecha actual se registrará como confirmada por una persona; no se modificará el original."]
        return plan
    if campo == "descripcion_material":
        return _plan_documento_material_humano(ctx, fila, actual, valor, sin_cambios=sin_cambios)
    obsoletas = [d for d in ctx.decisiones() if _decision_obsoleta_por_campo(d, archivo, campo, valor)]
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": fila.get("numero_guia", ""),
                 "numero_transporte": fila.get("numero_transporte", ""), "campo": campo},
        valor_actual={campo: actual}, valor_propuesto={campo: valor},
        estado_base={"fila": fila}, sin_cambios=sin_cambios,
        afectados={"guias": [fila.get("numero_guia", "")], "numero_transporte": fila.get("numero_transporte", ""),
                   "decisiones_obsoletas": [{"decision_id": d.get("decision_id"), "tipo": d.get("tipo"),
                                             "valor_documental": d.get("valor_documental")} for d in obsoletas]},
        consecuencias=([advertencia_rut] if advertencia_rut else []) + ["El valor queda protegido en el ledger: un reproceso/OCR no lo revierte.",
                       "Se retiran sólo las decisiones que preguntaban por el valor anterior; los motivos críticos ajenos se conservan.",
                       "Se recalculan datos derivados, la bandeja y el reporte del viaje de esta guía, sin reconciliación global."],
        revalidaciones=["RETIRO_DECISIONES_OBSOLETAS", "RECONCILIAR_BANDEJA", "MANTENIMIENTO_FOCAL_GUIA",
                        "REGENERAR_REPORTE_VIAJES"],
        archivos=("dataset", "bandeja", "ledger_decisiones"),
        datos={"archivo": archivo, "guia": str(fila.get("numero_guia", "")),
               "transporte": str(fila.get("numero_transporte", ""))},
    )


def _fecha_dmy(valor: object) -> date | None:
    try:
        return datetime.strptime(str(valor or "").strip(), "%d-%m-%Y").date()
    except ValueError:
        return None


def _precondiciones_cambio_fecha(ctx: _Contexto, fila: Mapping[str, str], nueva: str) -> dict[str, object]:
    """Dependencias de la fecha de emisión que viven fuera de la fila.

    Se recalculan solas con la reconciliación focal y el reporte: el viaje
    (su fecha sale de sus guías), las tarjetas de la guía y la patente
    operacional por asignación vigente que se PROYECTA sobre la patente
    impresa. Bloquean, porque este canal no las rehace:
    - una agrupación de viaje confirmada por una persona, que exigió la
      misma fecha en todos sus transportes;
    - una patente que el procesamiento ESCRIBIÓ en la guía por la asignación
      vigente del chofer y que, con la nueva fecha, la asignación ya no
      respalda (la guía quedaría antes de esa asignación)."""
    from atlas_core.agrupacion_viajes import agrupaciones_activas
    from atlas_core.equipo_operacional import (
        ResolutorEquipoOperacional, sustituciones_automaticas_patente,
    )
    archivo, transporte = str(fila.get("archivo", "")), _transporte(fila)
    fecha_nueva = _fecha_dmy(nueva)
    if transporte:
        agrupaciones = [a for a in agrupaciones_activas(ctx.actual)
                        if transporte in {str(t).strip() for t in a.get("transportes") or []}]
        if agrupaciones:
            raise ErrorAccionOperacional(
                "PRECONDICION_FALLIDA",
                f"el transporte {transporte} participa en una agrupación de viaje confirmada, que exige la misma "
                "fecha en todos sus documentos; cambiar la fecha de una sola guía la dejaría inconsistente. "
                "No se corrigió nada.",
            )
    resolutor = ResolutorEquipoOperacional(carpeta_catalogos=ctx.catalogos,
                                           ruta_ledger=ctx.archivos["ledger_decisiones"])
    antes = sustituciones_automaticas_patente(fila, resolutor=resolutor)
    procesamiento = {c: d for c, d in antes.items() if d.get("origen") == "PROCESAMIENTO"}
    if procesamiento:
        vigentes = resolutor._vigentes
        for campo, datos in sorted(procesamiento.items()):
            vigente = vigentes.get(str(datos["valor_operacional"]))
            desde = datetime.fromisoformat(vigente[2]).date() if vigente else None
            if desde is None or fecha_nueva is None or fecha_nueva < desde:
                raise ErrorAccionOperacional(
                    "PRECONDICION_FALLIDA",
                    f"la patente {_NOMBRE_CAMPO_PATENTE.get(campo, campo)} {datos['valor_operacional']} se aplicó "
                    "a esta guía por la asignación vigente del chofer, y con la fecha "
                    f"{nueva} esa asignación ya no la respalda"
                    + (f" (vigente desde el {desde.strftime('%d-%m-%Y')})" if desde else "")
                    + ". Este canal no rehace la patente. No se corrigió nada.",
                )
    proyectadas = {c: d for c, d in antes.items() if d.get("origen") == "PROYECCION"}
    despues = {c: d for c, d in resolutor.discrepancias({**fila, "fecha": nueva}).items()
               if d.get("fuente") == "ASIGNACION_VIGENTE"}
    cambios_equipo = []
    for campo in sorted(set(proyectadas) | set(despues)):
        previo = (proyectadas.get(campo) or {}).get("valor_operacional") or ""
        nuevo = (despues.get(campo) or {}).get("valor_operacional") or ""
        if previo != nuevo:
            impresa = _patente_legible(fila.get(campo))
            cambios_equipo.append(
                f"Con la nueva fecha, la patente operacional del {_NOMBRE_CAMPO_PATENTE.get(campo, campo)} pasa de "
                f"{previo or impresa} a {nuevo or impresa} según la asignación vigente del chofer; "
                "la incidencia de patente se recalcula.")
    viaje = [dict(f) for f in ctx.filas() if transporte and _transporte(f) == transporte]
    otras = sorted({(str(f.get("numero_guia", "")).strip(), str(f.get("fecha", "")).strip())
                    for f in viaje if str(f.get("archivo", "")) != archivo
                    and _fecha_dmy(f.get("fecha")) is not None and str(f.get("fecha", "")).strip() != nueva})
    return {"viaje": viaje, "otras": otras, "cambios_equipo": cambios_equipo}


def _patente_legible(valor: object) -> str:
    texto = str(valor or "").strip()
    return texto if texto and texto.upper() not in {"NO ENCONTRADO", "REVISAR", "ILEGIBLE"} else "sin patente"


def _plan_documento_fecha(ctx: _Contexto, fila: dict[str, str], actual: str, nueva: str, *,
                          sin_cambios: bool) -> Plan:
    archivo, guia, transporte = str(fila.get("archivo", "")), str(fila.get("numero_guia", "")), _transporte(fila)
    dependencias = ({"viaje": [], "otras": [], "cambios_equipo": []} if sin_cambios
                    else _precondiciones_cambio_fecha(ctx, fila, nueva))
    obsoletas = [] if sin_cambios else [
        d for d in ctx.decisiones() if _decision_obsoleta_por_campo(d, archivo, "fecha", nueva)]
    consecuencias = []
    if dependencias["otras"]:
        consecuencias.append(
            f"Atención: en el transporte {transporte} " + ", ".join(
                f"la guía {g} tiene fecha {f}" for g, f in dependencias["otras"])
            + "; el viaje quedará en revisión por fechas distintas hasta que coincidan.")
    consecuencias.extend(dependencias["cambios_equipo"])
    consecuencias.extend([
        "El valor queda protegido en el ledger: un reproceso/OCR no lo revierte.",
        "Se recalculan las tarjetas de esta guía, la fecha del viaje y el reporte, sin reconciliación global.",
    ])
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": guia, "numero_transporte": transporte,
                 "campo": "fecha"},
        valor_actual={"fecha": actual}, valor_propuesto={"fecha": nueva},
        # Las filas del viaje: si otra guía del transporte cambia entre el
        # preview y la confirmación, el aviso mostrado ya no es cierto.
        estado_base={"fila": fila, "viaje": dependencias["viaje"]}, sin_cambios=sin_cambios,
        afectados={"guias": [guia], "numero_transporte": transporte,
                   "guias_del_viaje_con_otra_fecha": [{"numero_guia": g, "fecha": f} for g, f in dependencias["otras"]],
                   "decisiones_obsoletas": [{"decision_id": d.get("decision_id"), "tipo": d.get("tipo"),
                                             "valor_documental": d.get("valor_documental")} for d in obsoletas]},
        consecuencias=consecuencias,
        revalidaciones=["RETIRO_DECISIONES_OBSOLETAS", "RECONCILIAR_BANDEJA", "MANTENIMIENTO_FOCAL_GUIA",
                        "REGENERAR_REPORTE_VIAJES"],
        archivos=("dataset", "bandeja", "ledger_decisiones"),
        datos={"archivo": archivo, "guia": guia, "transporte": transporte},
    )


def _correcciones_humanas_material(ctx: _Contexto, fila: Mapping[str, str]) -> list[dict]:
    """Correcciones de material de un operador ya registradas para ESTE
    documento (por archivo; por guía sólo en entradas sin archivo). Las
    reemplaza una nueva corrección confirmada: el preview debe mostrarlas."""
    from atlas_core.decisiones_pendientes import _actor_es_humano
    archivo, guia = str(fila.get("archivo", "")).strip(), str(fila.get("numero_guia", "")).strip()
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
    previas = []
    for entrada in ledger.get("aplicaciones") or []:
        documento = entrada.get("documento") if isinstance(entrada, Mapping) else None
        # Propuesta por B1 (actor B1) pero confirmada por una persona: es humana.
        confirmante = str(entrada.get("confirmado_por") or "").strip() if isinstance(entrada, Mapping) else ""
        if (not isinstance(documento, Mapping) or entrada.get("tipo") != TIPO_LEDGER_CORRECCION
                or str(entrada.get("campo", "")).strip() != "descripcion_material"
                or not ((confirmante and _actor_es_humano(confirmante)) or _actor_es_humano(entrada.get("actor")))):
            continue
        doc_archivo = str(documento.get("archivo", "")).strip()
        if (doc_archivo and doc_archivo == archivo) or (not doc_archivo and guia
                                                        and str(documento.get("numero_guia", "")).strip() == guia):
            previas.append({"decision_id": entrada.get("decision_id"), "fecha": entrada.get("fecha"),
                            "confirmado_por": entrada.get("confirmado_por") or entrada.get("actor"),
                            "valor_corregido": entrada.get("valor_corregido")})
    return previas


def _plan_documento_material_humano(ctx: _Contexto, fila: dict[str, str], actual: str, nuevo: str, *,
                                    sin_cambios: bool) -> Plan:
    """Material indicado por una persona. Además del caso genérico: muestra
    el tipo de carga resultante y cualquier corrección humana previa del
    material que esta reemplazaría (conflicto explícito, nunca silencioso)."""
    from atlas_core.decisiones_pendientes import _actor_es_humano
    from atlas_core.reprocesamiento_reparador import _hay_decision_humana_para_campo, tipo_carga_tras_material
    archivo, guia, transporte = str(fila.get("archivo", "")), str(fila.get("numero_guia", "")), _transporte(fila)
    previas = _correcciones_humanas_material(ctx, fila)
    # Mismo criterio que el reparador: sólo una decisión humana ajena a este canal fija el tipo de carga.
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
    decisiones_tipo = [a for a in ledger.get("aplicaciones") or []
                       if isinstance(a, Mapping) and a.get("tipo") != TIPO_LEDGER_CORRECCION
                       and _actor_es_humano(a.get("actor"))]
    tipo_fijado = _hay_decision_humana_para_campo(decisiones_tipo, fila=fila, campo="tipo_carga")
    tipo_actual = str(fila.get("tipo_carga", "")).strip()
    tipo_nuevo = tipo_actual if sin_cambios else tipo_carga_tras_material(
        tipo_actual, actual, nuevo, fijado_por_decision=tipo_fijado)
    obsoletas = [] if sin_cambios else [
        d for d in ctx.decisiones() if _decision_obsoleta_por_campo(d, archivo, "descripcion_material", nuevo)]
    consecuencias = []
    if previas and not sin_cambios:
        consecuencias.append(
            "Atención: esta guía ya tiene el material corregido por una persona ("
            + "; ".join(f"«{p['valor_corregido']}», confirmado por {p['confirmado_por'] or 'sin registro'}"
                        f"{' el ' + str(p['fecha'])[:10] if p.get('fecha') else ''}" for p in previas)
            + "). Si confirmas, esta corrección la reemplaza y queda registrada como tal.")
    if not sin_cambios:
        consecuencias.append(
            (f"El tipo de carga se conserva en {tipo_actual or 'sin tipo'} porque lo fijó una decisión humana."
             if tipo_fijado else
             f"El tipo de carga pasa de {tipo_actual or 'sin tipo'} a {tipo_nuevo or 'sin tipo'}."
             if tipo_nuevo != tipo_actual else f"El tipo de carga se mantiene en {tipo_actual or 'sin tipo'}."))
    consecuencias.extend([
        "El valor queda protegido en el ledger: un reproceso/OCR no lo revierte.",
        "No cambian el documento original, su lectura OCR, la ruta, el estado del viaje ni las agrupaciones.",
        "Se retiran sólo las tarjetas que preguntaban por el material anterior y se recalculan la bandeja y el "
        "reporte del viaje de esta guía, sin reconciliación global.",
    ])
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": guia, "numero_transporte": transporte,
                 "campo": "descripcion_material"},
        valor_actual={"descripcion_material": actual, "tipo_carga": tipo_actual},
        valor_propuesto={"descripcion_material": nuevo, "tipo_carga": tipo_nuevo},
        # Si otra corrección del material llega entre el preview y el «sí», el
        # conflicto mostrado ya no es cierto: el preview queda obsoleto.
        estado_base={"fila": fila, "correcciones_previas": previas}, sin_cambios=sin_cambios,
        afectados={"guias": [guia], "numero_transporte": transporte, "correcciones_reemplazadas": previas,
                   "tipo_carga": {"antes": tipo_actual, "despues": tipo_nuevo, "fijado_por_decision": tipo_fijado},
                   "decisiones_obsoletas": [{"decision_id": d.get("decision_id"), "tipo": d.get("tipo"),
                                             "valor_documental": d.get("valor_documental")} for d in obsoletas]},
        consecuencias=consecuencias,
        revalidaciones=["RETIRO_DECISIONES_OBSOLETAS", "RECONCILIAR_BANDEJA", "MANTENIMIENTO_FOCAL_GUIA",
                        "REGENERAR_REPORTE_VIAJES"],
        archivos=("dataset", "bandeja", "ledger_decisiones"),
        datos={"archivo": archivo, "guia": guia, "transporte": transporte,
               "reemplaza": [p["decision_id"] for p in previas]},
    )


def _plan_documento_transporte(ctx: _Contexto, p: dict, fila: dict[str, str], *, sin_cambios: bool) -> Plan:
    archivo, guia = str(fila.get("archivo", "")), str(fila.get("numero_guia", ""))
    anterior, nuevo = _transporte(fila), str(p["valor"])
    viajes = ({"origen": [], "destino": []} if sin_cambios
              else _precondiciones_cambio_transporte(ctx, fila, nuevo))
    guias_origen = sorted({str(f.get("numero_guia", "")) for f in viajes["origen"]} - {""})
    guias_destino = sorted({str(f.get("numero_guia", "")) for f in viajes["destino"]} - {""})
    obsoletas = [] if sin_cambios else [
        d for d in ctx.decisiones()
        if _decision_obsoleta_por_campo(d, archivo, "numero_transporte", nuevo, anterior)
    ]
    eventos_destino = list(viajes.get("eventos_destino") or [])
    consecuencias_eventos = []
    for e in eventos_destino:
        nombre = "la observación" if e["tipo_evento"] == "OBSERVACION_OPERACIONAL" else f"el evento {e['tipo_evento']}"
        nota = f" («{' '.join(e['nota'].split())[:120]}»)" if e["nota"].strip() else ""
        consecuencias_eventos.append(
            f"El viaje {nuevo} conserva {nombre}{nota}: la guía {guia} se agrega a sus guías "
            f"({', '.join(e['numeros_guia_despues'])}); su texto, estado y montos no cambian.")
        if e["fecha_operacional_despues"] != e["fecha_operacional_antes"]:
            consecuencias_eventos.append(
                f"La fecha de {nombre} pasa de {e['fecha_operacional_antes'] or '(vacía)'} a "
                f"{e['fecha_operacional_despues']}, la fecha de todas las guías del viaje.")
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": guia, "numero_transporte": anterior,
                 "campo": "numero_transporte"},
        valor_actual={"numero_transporte": anterior}, valor_propuesto={"numero_transporte": nuevo},
        # Filas de ambos viajes: si otra guía entra o sale de cualquiera de
        # los dos entre el preview y la confirmación, el preview queda obsoleto.
        estado_base={"fila": fila, "viaje_origen": viajes["origen"], "viaje_destino": viajes["destino"],
                     # Si un evento del viaje cambia antes del «sí», el preview queda obsoleto.
                     "eventos_destino": [{"evento_id": e["evento_id"], "version": e["version"],
                                          "numeros_guia": e["numeros_guia_antes"]} for e in eventos_destino]},
        sin_cambios=sin_cambios,
        afectados={
            "guias": [guia], "archivo": archivo, "numero_transporte": anterior,
            "transporte_anterior": anterior, "transporte_nuevo": nuevo,
            "viaje_origen": {"numero_transporte": anterior, "guias_restantes": guias_origen},
            "viaje_destino": {"numero_transporte": nuevo, "guias_existentes": guias_destino,
                              "guias_resultantes": sorted({*guias_destino, guia})},
            "guias_revalidar": sorted({guia, *guias_destino}),
            "decisiones_obsoletas": [{"decision_id": d.get("decision_id"), "tipo": d.get("tipo"),
                                      "valor_documental": d.get("valor_documental")} for d in obsoletas],
        },
        consecuencias=[
            *viajes.get("avisos", []),  # P-028: datos de la guía que no se pudieron comprobar
            f"La guía {guia} ({archivo}) pasa del transporte {anterior or '(vacío)'} al {nuevo}; "
            "ningún otro campo del documento cambia.",
            (f"El viaje {anterior} queda con {len(guias_origen)} guía(s)" if anterior else "Sin viaje de origen")
            + f"; el viaje {nuevo} queda con {len(guias_destino) + 1} guía(s).",
            "El valor queda protegido en el ledger: un reproceso/OCR no lo revierte.",
            "Se retiran las tarjetas del documento que dependen del transporte anterior y se recalcula la bandeja.",
            *consecuencias_eventos,
        ],
        revalidaciones=["RETIRO_DECISIONES_OBSOLETAS", "RECONCILIAR_BANDEJA", "MANTENIMIENTO_FOCAL_GUIAS",
                        "REGENERAR_REPORTE_VIAJES"],
        archivos=(("dataset", "bandeja", "ledger_decisiones", "eventos_operacionales") if eventos_destino
                  else ("dataset", "bandeja", "ledger_decisiones")),
        datos={"archivo": archivo, "guia": guia, "transporte": anterior, "guias_destino": guias_destino,
               "transporte_nuevo": nuevo, "eventos_destino": eventos_destino},
    )


def _aplicar_documento_campo(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.reprocesamiento_reparador import CAMPOS_DOCUMENTALES_CONTROLADOS, reparar_documento_focal_con_valores_conocidos
    campo, valor, archivo = str(p["campo"]).lower(), str(p["valor"]), str(plan.datos["archivo"])
    if plan.datos.get("confirmar_fecha_existente"):
        with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
            ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
            ledger.setdefault("aplicaciones", []).append({
                "decision_id": f"ACCION_OPERACIONAL:{ctx.token}", "tipo": TIPO_LEDGER_CORRECCION,
                "accion": "CORREGIR_CAMPO", "actor": actor, "confirmado_por": ctx.confirmado_por,
                "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
                "documento": {"archivo": archivo, "numero_guia": plan.datos["guia"],
                              "numero_transporte": plan.datos["transporte"]},
                "campo": campo, "valor_documental": valor, "valor_corregido": valor,
                "referencia": str(p.get("referencia", "")),
            })
            escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
        return {"despues": {campo: valor}, "reconciliar": True,
                "guias_revalidar": [plan.datos["guia"]], "regenerar_reporte": True}
    resultado = reparar_documento_focal_con_valores_conocidos(
        raiz_atlas=ctx.raiz, archivo=archivo, valores={campo: valor}, dry_run=False,
        reconciliar=False, tipos_ledger_superables=frozenset({TIPO_LEDGER_CORRECCION}),
                superar_resoluciones_automaticas=True,
        numero_guia=str(plan.datos["guia"]),
        campos_adicionales_permitidos=frozenset(CAMPOS_DOCUMENTALES_CONTROLADOS),
        conservar_estado_operacional=bool(plan.datos.get("conservar_estado")),
    )
    if not resultado["cambios"]:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el reparador no aplicó el cambio")
    if (str(resultado.get("archivo")) != archivo
            or str(resultado.get("numero_guia")) != str(plan.datos["guia"])):
        # Defensa: el documento modificado debe ser exactamente el del plan.
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el documento modificado no es el del preview")
    antes = str(resultado["cambios"][0]["antes"])
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        ledger.setdefault("aplicaciones", []).append({
            "decision_id": f"ACCION_OPERACIONAL:{ctx.token}", "tipo": TIPO_LEDGER_CORRECCION,
            "accion": "CORREGIR_CAMPO", "actor": actor, "confirmado_por": ctx.confirmado_por,
            "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
            "documento": {"archivo": archivo, "numero_guia": plan.datos["guia"],
                          "numero_transporte": plan.datos["transporte"]},
            "campo": campo, "valor_documental": antes, "valor_corregido": valor,
            "referencia": str(p.get("referencia", "")),
            # Correcciones humanas previas del mismo campo que esta reemplaza (mostradas en el preview).
            **({"reemplaza": list(plan.datos["reemplaza"])} if plan.datos.get("reemplaza") else {}),
        })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    if plan.datos.get("conservar_estado"):
        return {"despues": {campo: valor}, "guias_revalidar": [], "omitir_convergencia_mobile": True, "regenerar_reporte": True}
    if campo == "numero_transporte":
        if plan.datos.get("eventos_destino"):
            from atlas_core.registro_eventos_operacionales import ampliar_vinculo_eventos
            ampliar_vinculo_eventos(
                raiz=ctx.raiz, numero_transporte=str(plan.datos["transporte_nuevo"]),
                ampliaciones=plan.datos["eventos_destino"], origen=f"ACCION_OPERACIONAL:{actor}",
                referencia=f"ACCION_OPERACIONAL:{ctx.token}", reloj=ctx.reloj)
        return {"despues": {campo: valor}, "reconciliar": True,
                "retirar_obsoletas": (archivo, campo, valor, str(plan.datos["transporte"])),
                "guias_revalidar": [plan.datos["guia"], *plan.datos["guias_destino"]], "regenerar_reporte": True}
    return {"despues": {campo: valor}, "reconciliar": True, "retirar_obsoletas": (archivo, campo, valor),
            "guias_revalidar": [plan.datos["guia"]], "regenerar_reporte": True}


def _retirar_obsoletas_por_campo(ctx: _Contexto, archivo: str, campo: str, valor: str,
                                 transporte_anterior: str = "") -> list[str]:
    """Red de seguridad DESPUÉS de la reconciliación canónica (que ya retira
    y recalcula los tipos que conoce): ninguna tarjeta puede seguir
    preguntando por el valor anterior de un campo que el operador corrigió.
    Sólo quita entradas -- los hashes publicados de la bandeja siguen válidos."""
    from atlas_core.decisiones_pendientes import NOMBRE_LOCK_DECISIONES_PENDIENTES
    if not ctx.archivos["bandeja"].is_file():
        return []
    retiradas: list[str] = []
    with bloqueo_sesion(ctx.actual, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        contenido = _leer_json(ctx.archivos["bandeja"], {})
        clave = "decisiones" if isinstance(contenido.get("decisiones"), list) else "decisions"
        vigentes = []
        for decision in contenido.get(clave) or []:
            if isinstance(decision, dict) and _decision_obsoleta_por_campo(
                    decision, archivo, campo, valor, transporte_anterior):
                retiradas.append(str(decision.get("decision_id", "")))
            else:
                vigentes.append(decision)
        if retiradas:
            contenido[clave] = vigentes
            escribir_json_atomico(ctx.archivos["bandeja"], contenido)
    return retiradas


def _plan_documento_obra(ctx: _Contexto, p: dict) -> Plan:
    """Obra de una guía = una obra YA EXISTENTE del catálogo (por obra_id).
    Se escribe su nombre canónico por la misma vía que DOCUMENTO_CORREGIR_CAMPO;
    el catálogo no se toca (ni obra nueva ni alias desde el texto anterior)."""
    obra = _obra(ctx, str(p["obra_id"]))
    if obra.estado_vigencia != "ACTIVO" or obra.estado in {"RECHAZADA", "INACTIVA"}:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "la obra está rechazada o inactiva")
    base = _plan_documento_campo(ctx, {"numero_guia": p["numero_guia"], "campo": "obra_destino",
                                       "valor": obra.nombre_canonico, "archivo": p.get("archivo", ""), "conservar_estado": p.get("conservar_estado", False)})
    if p.get("conservar_estado"):
        base.consecuencias = ["Se conserva la ruta y los estados operacionales; el documento original permanece intacto."]
        base.revalidaciones = ["REGENERAR_REPORTE_VIAJES"]
        base.datos["conservar_estado"] = True
    base.entidad["obra_id"] = obra.obra_id
    base.valor_propuesto = {"obra_destino": obra.nombre_canonico, "obra_id": obra.obra_id}
    base.estado_base = {"documento": base.estado_base, "obra": obra.a_dict()}
    base.consecuencias = [
        f"Reutiliza la obra existente {obra.nombre_canonico!r} (obra_id {obra.obra_id}); "
        "no crea obra nueva ni registra el valor anterior como alias.",
        *base.consecuencias,
        *( [] if p.get("conservar_estado") else ["Revalidación focal sólo de esta guía y su viaje."] ),
    ]
    return base


def _aplicar_documento_obra(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    salida = _aplicar_documento_campo(ctx, {"campo": "obra_destino", "valor": plan.valor_propuesto["obra_destino"],
                                            "referencia": p.get("referencia", "")}, plan, actor)
    salida["despues"] = dict(plan.valor_propuesto)
    return salida


def _identidad_chofer_activa(ctx: _Contexto, nombre: str, rut: str) -> tuple[str, str, str]:
    """Resuelve una identidad documental sólo contra el catálogo activo.

    El RUT y el nombre deben apuntar al MISMO registro.  No consulta ni usa
    identidad autenticada de Mobile: los dos valores provienen siempre de la
    confirmación humana documentada en el preview.
    """
    from atlas_core.catalogos import _normalizar_nombre_chofer, normalizar_rut, rut_canonico_de_registro_chofer

    clave = _resolver_chofer(ctx.choferes(), rut)
    registro = ctx.choferes()[clave]
    if registro.get("activo", True) is not True:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el chofer del catálogo está inactivo")
    rut_canonico = rut_canonico_de_registro_chofer(clave, registro)
    if not rut_canonico or normalizar_rut(rut) != normalizar_rut(rut_canonico):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el RUT no coincide con la identidad activa del catálogo")
    nombres = [registro.get("nombre", ""), *(registro.get("aliases") or [])]
    if _normalizar_nombre_chofer(nombre) not in {
        _normalizar_nombre_chofer(str(valor)) for valor in nombres if str(valor).strip()
    }:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el nombre no coincide con la identidad del RUT en catálogo")
    return clave, str(registro.get("nombre", "")).strip(), rut_canonico


def _plan_documento_corregir_chofer(ctx: _Contexto, p: dict) -> Plan:
    fila = _fila_documento(ctx, str(p["numero_guia"]), str(p.get("archivo", "")))
    clave, nombre, rut = _identidad_chofer_activa(ctx, str(p["chofer"]), str(p["rut_chofer"]))
    archivo, guia, transporte = (str(fila.get("archivo", "")), str(fila.get("numero_guia", "")),
                                  str(fila.get("numero_transporte", "")))
    viaje = sorted({str(otra.get("numero_guia", "")).strip() for otra in ctx.filas()
                     if str(otra.get("numero_transporte", "")).strip() == transporte} - {""})
    actual = {campo: str(fila.get(campo, "")).strip() for campo in ("chofer", "rut_chofer")}
    propuesto = {"chofer": nombre, "rut_chofer": rut}
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": guia,
                 "numero_transporte": transporte, "campo": "IDENTIDAD_CHOFER"},
        valor_actual=actual, valor_propuesto=propuesto,
        estado_base={"fila": fila, "chofer_id": clave, "chofer": ctx.choferes()[clave]},
        sin_cambios=actual == propuesto,
        afectados={"guias": viaje, "guia_corregida": guia, "numero_transporte": transporte},
        consecuencias=[
            "La identidad se toma exclusivamente del catálogo activo y coincide por nombre y RUT.",
            "La lectura documental previa se conserva en el ledger de auditoría.",
            "Sólo se revalidan esta guía y las guías de su viaje; no se reconcilia la bandeja global.",
            "Se regenera el reporte para que el viaje muestre el chofer y el RUT confirmados.",
        ],
        revalidaciones=["MANTENIMIENTO_FOCAL_GUIAS_DEL_VIAJE"],
        archivos=("dataset", "ledger_decisiones"),
        datos={"archivo": archivo, "guia": guia, "transporte": transporte, "guias_viaje": viaje,
               "chofer_id": clave},
    )


def _aplicar_documento_corregir_chofer(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.reprocesamiento_reparador import reparar_documento_focal_con_valores_conocidos

    valores = {"chofer": str(plan.valor_propuesto["chofer"]), "rut_chofer": str(plan.valor_propuesto["rut_chofer"])}
    resultado = reparar_documento_focal_con_valores_conocidos(
        raiz_atlas=ctx.raiz, archivo=str(plan.datos["archivo"]), valores=valores, dry_run=False,
        reconciliar=False, tipos_ledger_superables=frozenset({TIPO_LEDGER_CORRECCION}),
        superar_resoluciones_automaticas=True, numero_guia=str(plan.datos["guia"]),
        campos_adicionales_permitidos=frozenset({"chofer", "rut_chofer"}),
    )
    cambios = {str(cambio["campo"]): cambio for cambio in resultado.get("cambios", [])}
    esperados = {campo for campo, valor in valores.items() if str(plan.valor_actual.get(campo, "")) != valor}
    if set(cambios) != esperados:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el reparador no aplicó exactamente la identidad de chofer")
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        aplicaciones = ledger.setdefault("aplicaciones", [])
        for campo in ("chofer", "rut_chofer"):
            if campo not in cambios:
                continue
            aplicaciones.append({
                "decision_id": f"ACCION_OPERACIONAL:{ctx.token}:{campo}", "tipo": TIPO_LEDGER_CORRECCION,
                "accion": "CORREGIR_IDENTIDAD_CHOFER", "actor": actor,
                "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
                "documento": {"archivo": plan.datos["archivo"], "numero_guia": plan.datos["guia"],
                              "numero_transporte": plan.datos["transporte"]},
                "campo": campo, "valor_documental": cambios[campo]["antes"],
                "valor_corregido": cambios[campo]["despues"], "referencia": str(p.get("referencia", "")),
            })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    # P0 04/12/2026 (transporte 0000373363): sin regenerar el reporte, el viaje
    # que lee Desktop seguía con el RUT y los motivos anteriores
    # (CONFLICTO_RUT_CHOFER, documento en revisión) aunque el dataset ya tenía
    # la identidad confirmada. En un lote de ficha se regenera UNA vez.
    return {"despues": valores, "guias_revalidar": list(plan.datos["guias_viaje"]), "regenerar_reporte": True}


def _plan_recalcular_ruta(ctx, p):
    from atlas_core.catalogo_plantas import CatalogoPlantas
    from atlas_core.destino_operacional import destino_vigente, proyectar_destino
    from atlas_core.reintento_rutas_pendientes import _Catalogo, direccion_geocodificable

    guia = p["numero_guia"]
    fila = _fila_documento(ctx, guia, p.get("archivo", ""))
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {})
    vigente = destino_vigente(fila, ledger)
    if not vigente or proyectar_destino(fila, ledger).get("estado_ruta") == "RUTA_CALCULADA":
        raise ValueError("Se requiere un destino confirmado con ruta pendiente. Actualiza Revisión.")
    comuna = vigente["comuna"]
    direccion = direccion_geocodificable(vigente["direccion"], comuna)
    # La pasada automática tolera un catálogo ilegible. Una acción humana
    # no debe confundir esa situación con la ausencia de contradicciones.
    ctx.catalogo_destinos().listar()
    catalogo = _Catalogo(ctx.catalogos)
    if any(catalogo.abstencion(d, comuna) for d in (direccion, vigente["direccion"])):
        raise ErrorAccionOperacional("UBICACIONES_CONTRADICTORIAS", f"{direccion}, {comuna}")
    plantas = {x.planta_id for x in CatalogoPlantas(ctx.catalogos / "plantas.json").listar()}
    if fila.get("planta_origen_id") not in plantas:
        raise ValueError("PLANTA_ORIGEN_DESCONOCIDA. Confirma la planta de origen y vuelve a recalcular.")
    puntos = catalogo.confirmados.puntos_confirmados(direccion, comuna) or []
    agrupar = len(puntos) == 1 and any(c.isdigit() for c in direccion) and not p.get("solo")
    tarjetas = {(d["documento"]["archivo"], d["documento"]["numero_guia"]): d for d in ctx.decisiones()
                if (d.get("contexto") or {}).get("revision_ruta_destino_confirmado")
                and d.get("estado") == "PENDIENTE"}
    objetivos = {}
    for f in ctx.filas():
        nombre = f["archivo"]
        tarjeta = tarjetas.get((nombre, f["numero_guia"]))
        if not tarjeta or (f != fila and not agrupar) or f.get("planta_origen_id") not in plantas:
            continue
        v = destino_vigente(f, ledger)
        if (not v or v["comuna"] != comuna or direccion_geocodificable(v["direccion"], comuna) != direccion
                or catalogo.abstencion(v["direccion"], comuna)
                or not any(e.get("decision_destino_id") == v["decision_id"] for e in tarjeta["evidencias"])
                or proyectar_destino(f, ledger).get("estado_ruta") == "RUTA_CALCULADA"):
            continue
        objetivos[nombre] = f
    if fila["archivo"] not in objetivos:
        raise ValueError("La tarjeta de ruta ya no está vigente. Actualiza Revisión.")
    guias = sorted(f["numero_guia"] for f in objetivos.values())
    return Plan(entidad={"tipo": "DOCUMENTO", "id": fila["archivo"], "numero_guia": guia,
                         "campo": "RUTA", "guias": guias},
                valor_actual={"direccion": vigente["direccion"], "comuna": comuna},
                valor_propuesto={"recalcular": guias},
                estado_base={"filas": objetivos, "decisiones": [destino_vigente(f, ledger) for f in objetivos.values()],
                             "catalogo": _huella_archivo(ctx.archivos["destinos_maestros"]),
                             "plantas": _huella_archivo(ctx.catalogos / "plantas.json")},
                afectados={"guias": guias, "total_guias": len(guias), "total_decisiones": len(guias)},
                archivos=("dataset", "bandeja"))


def _aplicar_recalcular_ruta(ctx, p, plan, actor):
    from atlas_core.reintento_rutas_pendientes import reintentar_rutas_destino_humano
    from atlas_core.destino_operacional import proyectar_destino

    def comprobar():
        if not ctx.puede_escribir():
            raise ValueError("Se perdió el turno de escritura.")

    objetivos = plan.estado_base["filas"]
    resultado = reintentar_rutas_destino_humano(
        raiz_atlas=ctx.raiz, reloj=ctx.reloj, proveedor_rutas=ctx.proveedor_rutas,
        proveedor_rutas_fallback=ctx.proveedor_rutas_fallback, objetivos_manuales=objetivos,
        limite=len(objetivos), comprobar=comprobar)
    comprobar()
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {})
    publicables = {f["archivo"] for f in ctx._filas_sin_bloqueo() if f["archivo"] in objetivos
                   and proyectar_destino(f, ledger).get("estado_ruta") == "RUTA_CALCULADA"}
    if (publicables != {x["archivo"] for x in resultado["recalculadas"]}
            or sorted(resultado["guias_actualizadas"]) != plan.afectados["guias"]):
        raise ValueError("No se verificó la ruta. Actualiza Revisión y reintenta.")
    return {"despues": {k: resultado[k] for k in ("recalculadas", "fallidas")},
            "persistencia_verificada": True, "reconciliar": True, "omitir_convergencia_mobile": True,
            "regenerar_reporte": True}


def _plan_documento_destino_operacional(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.destino_operacional import proyectar_destino
    from atlas_core.direccion_equivalente import comuna_oficial
    from atlas_core.credibilidad_campos import evaluar_credibilidad_direccion, NivelCredibilidad
    direccion, comuna = str(p.get("direccion") or "").strip(), str(p["comuna"]).strip()
    if not comuna_oficial(comuna):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "Indica una comuna oficial explicita.")
    fila = _fila_documento(ctx, str(p["numero_guia"]), str(p.get("archivo", "")))
    archivo, guia = str(fila.get("archivo", "")).strip(), str(fila.get("numero_guia", "")).strip()
    if not archivo:
        raise ErrorAccionOperacional("ENTIDAD_AMBIGUA", "El documento no tiene archivo identificable.")
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
    actual = proyectar_destino(fila, ledger)
    anterior = {"direccion": str(actual.get("direccion_entrega") or fila.get("despachar_a_crudo") or ""),
                "comuna": str(actual.get("localidad_entrega") or "")}
    if not direccion:
        # Sólo la comuna (ficha B1 o «la comuna de la guía N es X»): se
        # conserva la dirección vigente; sin dirección no hay destino que fijar.
        direccion = str(actual.get("direccion_entrega") or "").strip()
        if not direccion:
            raise ErrorAccionOperacional("PARAMETRO_INVALIDO",
                                         "La guía no tiene dirección de entrega; indica también la dirección.")
    # La exigencia de dirección completa aplica a la que aporta la persona,
    # no a la vigente que se conserva al corregir sólo la comuna.
    if (direccion != anterior["direccion"]
            and evaluar_credibilidad_direccion(direccion).nivel != NivelCredibilidad.CONFIABLE):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "Indica una direccion completa y sin ambiguedad.")
    propuesto = {"direccion": direccion, "comuna": comuna_oficial(comuna)}
    return Plan(entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": guia,
                         "numero_transporte": _transporte(fila), "campo": "DESTINO_OPERACIONAL"},
                valor_actual=anterior, valor_propuesto=propuesto,
                estado_base={"fila": fila, "destino_actual": anterior},
                # «recalcular_ruta» (destinos duplicados B1, 11/12/2026): la
                # misma dirección confirmada se vuelve a fijar para recalcular
                # su ruta hacia la ubicación vigente; la decisión anterior
                # queda en el ledger como historial.
                sin_cambios=anterior == propuesto and p.get("recalcular_ruta") is not True,
                afectados={"guias": [guia], "total_guias": 1},
                consecuencias=["Solo cambia el destino operacional de esta guia.",
                               *(["Se vuelve a fijar la misma dirección para recalcular la ruta hacia la ubicación "
                                  "vigente del destino; la decisión anterior queda en el historial."]
                                 if anterior == propuesto and p.get("recalcular_ruta") is True else []),
                               ("La ruta histórica se conserva y requiere comprobación para la nueva dirección." if p.get("conservar_estado") else "La ruta anterior se descarta; al confirmar se recalcula para esta direccion y, si no es valida, queda pendiente."),
                               "El documento original, el OCR y las demas guias no se modifican."],
                archivos=("ledger_decisiones", "bandeja"),
                datos={"archivo": archivo, "guia": guia, "transporte": _transporte(fila)})


def _aplicar_documento_destino_operacional(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.destino_operacional import TIPO, calcular_ruta_operacional, proyectar_destino, ruta_valida
    # La ruta se calcula para la dirección confirmada (proveedor externo, sin
    # lock); sólo se publica si es válida, si no queda pendiente.
    conservar = bool(p.get("conservar_estado"))
    ruta = ({"estado_ruta": "PENDIENTE"} if conservar else calcular_ruta_operacional(
        plan.estado_base["fila"], plan.valor_propuesto["direccion"], plan.valor_propuesto["comuna"],
        carpeta_catalogos=ctx.catalogos, proveedor_rutas=ctx.proveedor_rutas,
        proveedor_rutas_fallback=ctx.proveedor_rutas_fallback))
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        ledger.setdefault("aplicaciones", []).append({
            "decision_id": f"ACCION_OPERACIONAL:{ctx.token}", "tipo": TIPO,
            "accion": "CORREGIR_DESTINO_OPERACIONAL", "actor": actor, "confirmado_por": ctx.confirmado_por,
            "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
            "documento": {"archivo": plan.datos["archivo"], "numero_guia": plan.datos["guia"],
                          "numero_transporte": plan.datos["transporte"]},
            "destino_operacional": plan.valor_propuesto, "destino_anterior": plan.valor_actual,
            "referencia": str(p.get("referencia", "")),
            "ruta_operacional": ruta, "conservar_estado_operacional": conservar,
        })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    comprobado = _leer_json(ctx.archivos["ledger_decisiones"], {})
    entradas = comprobado.get("aplicaciones", [])
    if not entradas or entradas[-1].get("decision_id") != f"ACCION_OPERACIONAL:{ctx.token}":
        raise ErrorAccionOperacional("PERSISTENCIA_NO_VERIFICADA", "No se verifico la decision operacional.")
    fila = _fila_documento(ctx, plan.datos["guia"], plan.datos["archivo"])
    proyectada = proyectar_destino(fila, comprobado)
    if (proyectada.get("direccion_entrega") != plan.valor_propuesto["direccion"] or
            proyectada.get("localidad_entrega") != plan.valor_propuesto["comuna"]):
        raise ErrorAccionOperacional("PERSISTENCIA_NO_VERIFICADA", "No se verifico el destino operacional.")
    calculada = ruta_valida(ruta, plan.valor_propuesto["comuna"])
    return {"despues": {**plan.valor_propuesto,
                        "distancia_km": ruta["distancia_km"] if calculada else "",
                        "duracion_min": ruta["duracion_min"] if calculada else "",
                        "ruta": "CALCULADA" if calculada else "PENDIENTE"},
            "persistencia_verificada": True, "reconciliar": not conservar, "omitir_convergencia_mobile": conservar, "regenerar_reporte": True}


def _plan_documento_chofer_operacional(ctx: _Contexto, p: dict) -> Plan:
    """Chofer OPERACIONAL de UNA guía con un chofer activo del catálogo (ver
    `atlas_core.chofer_operacional`). Nunca escribe `chofer`/`rut_chofer` del
    dataset (RUT impreso, OCR), ni otras guías del transporte, ni asignaciones
    chofer-vehículo. Un RUT impreso válido de otra identidad es una
    discrepancia visible que exige `confirmar_discrepancia_rut`."""
    from atlas_core.catalogos import buscar_chofer_por_rut, normalizar_rut, rut_canonico_de_registro_chofer
    from atlas_core.chofer_operacional import (
        MOTIVOS_IDENTIDAD_CHOFER, TIPOS_DECISION_CHOFER, choferes_operacionales_por_ledger, correccion_de_documento,
    )
    from atlas_core.validadores import EstadoValidacion, validar_rut_chileno

    fila = _fila_documento(ctx, str(p["numero_guia"]), str(p.get("archivo", "")))
    choferes = ctx.choferes()
    clave = _resolver_chofer(choferes, str(p["chofer"]))
    registro = choferes[clave]
    if registro.get("activo", True) is not True:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el chofer del catálogo está inactivo")
    nombre, rut = str(registro.get("nombre", "")).strip(), rut_canonico_de_registro_chofer(clave, registro) or ""
    if not nombre or not rut:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el chofer del catálogo no tiene nombre y RUT válidos")
    archivo, guia, transporte = (str(fila.get("archivo", "")), str(fila.get("numero_guia", "")).strip(),
                                  _transporte(fila))
    chofer_doc, rut_doc = str(fila.get("chofer", "")).strip(), str(fila.get("rut_chofer", "")).strip()
    vigente = choferes_operacionales_por_ledger(ctx.archivos["ledger_decisiones"]).get(archivo)
    discrepancia = (validar_rut_chileno(rut_doc).estado == EstadoValidacion.VALIDO
                    and normalizar_rut(rut_doc) != normalizar_rut(rut))
    motivos = {m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()}
    if vigente:
        sin_cambios = vigente["chofer_id"] == clave
    else:
        sin_cambios = (chofer_doc == nombre and normalizar_rut(rut_doc) == normalizar_rut(rut)
                       and not motivos & MOTIVOS_IDENTIDAD_CHOFER)
    hermanas = sorted({str(f.get("numero_guia", "")).strip() for f in ctx.filas()
                       if transporte and _transporte(f) == transporte} - {guia, ""})
    tarjetas = [{"decision_id": d.get("decision_id"), "tipo": d.get("tipo"), "numero_guia": guia}
                for d in ctx.decisiones() if d.get("tipo") in TIPOS_DECISION_CHOFER
                and correccion_de_documento({archivo: {"numero_guia": guia, "numero_transporte": transporte}},
                                            d.get("documento") or {}) is not None]
    consecuencias = [
        f"Sólo cambia el chofer operacional de la guía {guia}: Atlas usará {nombre} (RUT {rut}) en viajes, "
        "consultas y reportes.",
        f"Se conservan sin cambios el chofer y el RUT impresos ({chofer_doc or 'sin nombre'} / "
        f"{rut_doc or 'sin RUT'}), el OCR y la fotografía.",
    ]
    if hermanas:
        consecuencias.append(f"Las otras guías del transporte {transporte} ({', '.join(hermanas)}) no se "
                             "modifican ni se revalidan.")
    consecuencias.append("No cambia asignaciones de tractos ni ramplas.")
    if discrepancia:
        dueno = buscar_chofer_por_rut(choferes, rut_doc)
        de_quien = (f", que en el catálogo corresponde a {str(dueno.get('nombre', '')).strip()},"
                    if isinstance(dueno, dict) and str(dueno.get("nombre", "")).strip() else "")
        consecuencias.append(f"DISCREPANCIA: el RUT impreso {rut_doc}{de_quien} no corresponde a {nombre} "
                             f"(RUT {rut}). Requiere confirmación administrativa específica.")
    consecuencias.append("La corrección queda en auditoría; una nueva lectura OCR, el PULL o una revalidación "
                         "no la reemplazan.")
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": guia,
                 "numero_transporte": transporte, "campo": "CHOFER_OPERACIONAL"},
        valor_actual={"chofer": vigente["nombre"] if vigente else chofer_doc,
                      "rut_chofer": vigente["rut"] if vigente else rut_doc,
                      "fuente": "CORRECCION_OPERACIONAL" if vigente else "DOCUMENTO",
                      "chofer_documental": chofer_doc, "rut_documental": rut_doc},
        valor_propuesto={"chofer": nombre, "rut_chofer": rut, "discrepancia_rut": discrepancia,
                         "discrepancia_confirmada": discrepancia and p.get("confirmar_discrepancia_rut") is True},
        estado_base={"fila": fila, "chofer_id": clave, "chofer": registro, "vigente": vigente,
                     "tarjetas": sorted(str(t["decision_id"]) for t in tarjetas)},
        sin_cambios=sin_cambios,
        afectados={"guias": [guia], "total_guias": 1, "numero_transporte": transporte,
                   "guias_hermanas_sin_cambios": hermanas,
                   "decisiones_pendientes": tarjetas, "total_decisiones": len(tarjetas)},
        consecuencias=consecuencias,
        revalidaciones=["RECONCILIACION_FOCAL_DE_LA_GUIA"],
        archivos=("dataset", "ledger_decisiones", "bandeja"),
        datos={"archivo": archivo, "guia": guia, "transporte": transporte, "chofer_id": clave},
    )


def _aplicar_documento_chofer_operacional(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.chofer_operacional import (
        MOTIVOS_IDENTIDAD_CHOFER, TIPO_LEDGER_CHOFER_OPERACIONAL, choferes_operacionales_por_ledger,
        retirar_motivos_identidad_chofer,
    )
    from atlas_core.revalidacion_documental import _escribir_filas_completas, _leer_filas

    propuesto, actual = plan.valor_propuesto, plan.valor_actual
    if propuesto["discrepancia_rut"] and not propuesto["discrepancia_confirmada"]:
        raise ErrorAccionOperacional("DISCREPANCIA_RUT_SIN_CONFIRMAR",
                                     "el RUT impreso contradice al chofer propuesto; falta la confirmación administrativa")
    archivo, guia = str(plan.datos["archivo"]), str(plan.datos["guia"])
    decision_id = f"ACCION_OPERACIONAL:{ctx.token}"
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        ledger.setdefault("aplicaciones", []).append({
            "decision_id": decision_id, "tipo": TIPO_LEDGER_CHOFER_OPERACIONAL,
            "accion": "CORREGIR_CHOFER_OPERACIONAL", "actor": actor, "confirmado_por": ctx.confirmado_por,
            "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
            "documento": {"archivo": archivo, "numero_guia": guia, "numero_transporte": plan.datos["transporte"]},
            "chofer_id": plan.datos["chofer_id"],
            "chofer_operacional": {"nombre": propuesto["chofer"], "rut": propuesto["rut_chofer"]},
            "chofer_anterior": {"nombre": actual["chofer"], "rut": actual["rut_chofer"], "fuente": actual["fuente"]},
            "chofer_documental": actual["chofer_documental"], "rut_documental": actual["rut_documental"],
            "discrepancia_rut": propuesto["discrepancia_rut"],
            "discrepancia_confirmada": propuesto["discrepancia_confirmada"],
            "referencia": str(p.get("referencia", "")),
        })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    # Sólo el estado de revisión de ESTE documento; chofer/RUT impresos intactos.
    with bloqueo_sesion(ctx.actual, "revalidacion_dataset"):
        filas = _leer_filas(ctx.archivos["dataset"])
        objetivo = [f for f in filas if str(f.get("archivo", "")) == archivo
                    and str(f.get("numero_guia", "")).strip() == guia]
        if len(objetivo) > 1:
            raise ErrorAccionOperacional("ENTIDAD_AMBIGUA", "el documento aparece más de una vez en el dataset")
        if objetivo and retirar_motivos_identidad_chofer(objetivo[0]):
            _escribir_filas_completas(ctx.archivos["dataset"], filas)
    # Persistencia comprobada en disco antes de informar la corrección.
    vigente = choferes_operacionales_por_ledger(ctx.archivos["ledger_decisiones"]).get(archivo) or {}
    fila = next((f for f in ctx.filas() if str(f.get("archivo", "")) == archivo
                 and str(f.get("numero_guia", "")).strip() == guia), {})
    motivos = {m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()}
    if (vigente.get("decision_id") != decision_id or vigente.get("rut") != propuesto["rut_chofer"]
            or str(fila.get("chofer", "")).strip() != actual["chofer_documental"]
            or str(fila.get("rut_chofer", "")).strip() != actual["rut_documental"]
            or motivos & MOTIVOS_IDENTIDAD_CHOFER):
        raise ErrorAccionOperacional("PERSISTENCIA_NO_VERIFICADA", "la corrección no quedó persistida como se esperaba")
    return {"despues": {"chofer": propuesto["chofer"], "rut_chofer": propuesto["rut_chofer"]},
            "persistencia_verificada": True, "reconciliar": True, "regenerar_reporte": True}


def _plan_documento_error_documental_aza(ctx: _Contexto, p: dict) -> Plan:
    """Confirmación del administrador: lo impreso por AZA (patentes y/o RUT
    del chofer) es un error documental y la operación usa el equipo vigente
    del chofer. Exige chofer inequívoco (operacional fijado o corroborado por
    nombre y RUT) y una asignación vigente única por tipo; una patente impresa
    que el catálogo conoce es contradicción y se abstiene. Nunca escribe el
    dataset documental ni toca guías hermanas."""
    from atlas_core.catalogos import normalizar_rut, rut_canonico_de_registro_chofer
    from atlas_core.chofer_operacional import choferes_operacionales_por_ledger
    from atlas_core.equipo_operacional import (
        CAMPOS_EQUIPO, ResolutorEquipoOperacional, _patente, asignaciones_vigentes_con_fecha,
        errores_documentales_aza_por_ledger, rut_chofer_inequivoco,
    )
    from atlas_core.validadores import EstadoValidacion, validar_rut_chileno

    fila = _fila_documento(ctx, str(p["numero_guia"]), str(p.get("archivo", "")))
    archivo, guia, transporte = str(fila.get("archivo", "")), str(fila.get("numero_guia", "")).strip(), _transporte(fila)
    choferes = ctx.choferes()
    rut = rut_chofer_inequivoco(fila, choferes=choferes, choferes_operacionales=choferes_operacionales_por_ledger(
        ctx.archivos["ledger_decisiones"]))
    if not rut:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el chofer de la guía no está identificado de forma "
                                     "inequívoca; fije primero su chofer operacional")
    clave = next((k for k, r in choferes.items() if isinstance(r, dict) and normalizar_rut(k) == rut), "")
    registro = choferes.get(clave) or {}
    nombre, rut_canonico = str(registro.get("nombre", "")).strip(), rut_canonico_de_registro_chofer(clave, registro) or ""
    resolutor = ResolutorEquipoOperacional(carpeta_catalogos=ctx.catalogos, ruta_ledger=ctx.archivos["ledger_decisiones"])
    vehiculos = resolutor._vehiculos
    conocidas = {v.patente_canonica for v in vehiculos} | {a for v in vehiculos for a in (v.aliases or ())}
    vigentes = asignaciones_vigentes_con_fecha(vehiculos)
    discrepancias, equipo = [], {}
    for campo, tipo in CAMPOS_EQUIPO.items():
        propias = sorted(pat for pat, (r, t, _f) in vigentes.items() if r == rut and t == tipo)
        if len(propias) != 1:
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", f"{nombre or 'el chofer'} no tiene exactamente una "
                                         f"asignación vigente confirmada de {tipo} ({', '.join(propias) or 'ninguna'})")
        equipo[campo] = propias[0]
        documental = _patente(fila.get(campo))
        if documental and documental != propias[0]:
            if documental in conocidas:
                raise ErrorAccionOperacional("PRECONDICION_FALLIDA", f"la patente impresa {documental} es un "
                                             "vehículo conocido del catálogo; puede ser un cambio real de equipo")
            discrepancias.append({"campo": campo, "valor_documental": documental, "valor_operacional": propias[0]})
    rut_documental = str(fila.get("rut_chofer", "")).strip()
    if (validar_rut_chileno(rut_documental).estado == EstadoValidacion.VALIDO
            and normalizar_rut(rut_documental) != rut):
        discrepancias.append({"campo": "rut_chofer", "valor_documental": rut_documental,
                              "valor_operacional": rut_canonico})
    vigente = errores_documentales_aza_por_ledger(ctx.archivos["ledger_decisiones"]).get(archivo, {})
    sin_cambios = not discrepancias or (
        {(d["campo"], d["valor_documental"], d["valor_operacional"]) for d in discrepancias}
        == {(c, d["valor_documental"], d["valor_operacional"]) for c, d in vigente.items()})
    hermanas = sorted({str(f.get("numero_guia", "")).strip() for f in ctx.filas()
                       if transporte and _transporte(f) == transporte} - {guia, ""})
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": guia, "numero_transporte": transporte,
                 "campo": "ERROR_DOCUMENTAL_AZA"},
        valor_actual={"impreso": {d["campo"]: d["valor_documental"] for d in discrepancias},
                      "chofer": nombre},
        valor_propuesto={"operacional": {**equipo, **({"rut_chofer": rut_canonico} if any(
            d["campo"] == "rut_chofer" for d in discrepancias) else {})}, "discrepancias": discrepancias},
        estado_base={"fila": fila, "chofer": registro, "vigentes": {k: list(v) for k, v in vigentes.items()
                                                                  if v[0] == rut}, "ledger": vigente},
        sin_cambios=sin_cambios,
        afectados={"guias": [guia], "total_guias": 1, "numero_transporte": transporte,
                   "guias_hermanas_sin_cambios": hermanas},
        consecuencias=[
            f"Atlas usará el equipo vigente de {nombre}: tracto {equipo['patente_tracto']} y rampla "
            f"{equipo['patente_rampla']} en viajes, consultas y reportes de la guía {guia}.",
            "Se conservan sin cambios las patentes y el RUT impresos, el OCR y la fotografía.",
            *([f"Se registra «Error documental AZA» en Incidencias: " + "; ".join(
                f"{d['campo']} impreso {d['valor_documental']} -> {d['valor_operacional']}" for d in discrepancias)]
              if discrepancias else []),
            *([f"Las otras guías del transporte {transporte} ({', '.join(hermanas)}) no se modifican."]
              if hermanas else []),
        ],
        revalidaciones=["PATENTE_SIN_HOMOLOGAR_FOCAL", "RECONCILIACION_FOCAL_DE_LA_GUIA", "REGENERAR_REPORTE_VIAJES"],
        archivos=("dataset", "ledger_decisiones", "bandeja", "incidencias"),
        datos={"archivo": archivo, "guia": guia, "transporte": transporte, "chofer_id": clave, "rut": rut_canonico},
    )


def _aplicar_documento_error_documental_aza(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.equipo_operacional import (
        CAMPOS_EQUIPO, TIPO_INCIDENCIA_ERROR_DOCUMENTAL_AZA, TIPO_LEDGER_ERROR_DOCUMENTAL_AZA,
        errores_documentales_aza_por_ledger,
    )
    from atlas_core.incidencias_documentales import AlmacenIncidenciasDocumentales, EstadoIncidencia
    from atlas_core.revalidacion_documental import revalidar_patente_sin_homologar_sin_ocr

    discrepancias = list(plan.valor_propuesto["discrepancias"])
    archivo, guia = str(plan.datos["archivo"]), str(plan.datos["guia"])
    decision_id = f"ACCION_OPERACIONAL:{ctx.token}"
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        ledger.setdefault("aplicaciones", []).append({
            "decision_id": decision_id, "tipo": TIPO_LEDGER_ERROR_DOCUMENTAL_AZA,
            "accion": "CONFIRMAR_ERROR_DOCUMENTAL_AZA", "actor": actor, "confirmado_por": ctx.confirmado_por,
            "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
            "documento": {"archivo": archivo, "numero_guia": guia, "numero_transporte": plan.datos["transporte"]},
            "chofer_id": plan.datos["chofer_id"], "rut_chofer_operacional": plan.datos["rut"],
            "equipo_operacional": {k: v for k, v in plan.valor_propuesto["operacional"].items()},
            "discrepancias": discrepancias, "referencia": str(p.get("referencia", "")),
        })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    almacen = AlmacenIncidenciasDocumentales(ctx.archivos["incidencias"])
    for d in discrepancias:
        almacen.registrar(
            contexto=str(plan.valor_actual.get("chofer") or d["valor_operacional"]), numero_guia=guia,
            numero_transporte=str(plan.datos["transporte"]), campo=d["campo"],
            valor_documental=d["valor_documental"], valor_canonico=d["valor_operacional"],
            tipo_incidencia=TIPO_INCIDENCIA_ERROR_DOCUMENTAL_AZA,
            evidencia=("ERROR_DOCUMENTAL_AZA_CONFIRMADO_POR_ADMINISTRADOR", f"DECISION:{decision_id}"),
            fecha=ctx.reloj(), estado=EstadoIncidencia.CONFIRMADA, fuente_resolucion="CONFIRMACION_ADMINISTRADOR",
            actor=actor, decision_id=decision_id, clasificacion="DOCUMENTAL_CONFIRMADA",
            procedencia=(f"DECISION:{decision_id}",),
        )
    revalidar_patente_sin_homologar_sin_ocr(
        ruta_dataset=ctx.archivos["dataset"], carpeta_catalogos=ctx.catalogos,
        ruta_ledger=ctx.archivos["ledger_decisiones"], guias_objetivo={guia})
    # Persistencia comprobada en disco antes de informar.
    vigente = errores_documentales_aza_por_ledger(ctx.archivos["ledger_decisiones"]).get(archivo, {})
    esperadas = {d["campo"]: d["valor_operacional"] for d in discrepancias if d["campo"] in CAMPOS_EQUIPO}
    registradas = {(i.campo, i.valor_documental) for i in almacen.listar(estado="CONFIRMADA") if i.numero_guia == guia}
    if ({c: v["valor_operacional"] for c, v in vigente.items() if c in CAMPOS_EQUIPO} != esperadas
            or any((d["campo"], d["valor_documental"]) not in registradas for d in discrepancias)):
        raise ErrorAccionOperacional("PERSISTENCIA_NO_VERIFICADA", "la confirmación no quedó persistida como se esperaba")
    return {"despues": plan.valor_propuesto["operacional"], "persistencia_verificada": True,
            "reconciliar": True, "regenerar_reporte": True}


def _plan_documento_comuna_destino(ctx: _Contexto, p: dict) -> Plan:
    """Normalización geográfica de UNA guía: la comuna impresa no es una
    comuna oficial (p. ej. CAUTIN, una provincia) y el administrador indica la
    real. Corrige el destino operacional, conserva lo impreso en el ledger y
    corrige en el catálogo sólo los destinos con esa misma dirección y esa
    comuna no oficial. La ruta la calcula el geocodificador si la evidencia
    basta; nunca se inventan coordenadas ni kilómetros."""
    from atlas_core.territorio_chile import normalizar_comuna

    fila = _fila_documento(ctx, str(p["numero_guia"]), str(p.get("archivo", "")))
    archivo, guia = str(fila.get("archivo", "")), str(fila.get("numero_guia", "")).strip()
    oficial = normalizar_comuna(str(p["comuna"]))
    if oficial.estado not in ("EXACTA", "NORMALIZADA_SEGURA") or not oficial.comuna:
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", f"«{p['comuna']}» no es una comuna oficial de Chile")
    texto = str(fila.get("despachar_a_crudo", "")).strip()
    partes = [x.strip() for x in texto.split(",") if x.strip()]
    if len(partes) > 1 and normalizar_comuna(partes[-1]).estado not in ("EXACTA", "NORMALIZADA_SEGURA"):
        base, comuna_documental = ", ".join(partes[:-1]), partes[-1]
    else:
        base, localidad = texto, str(fila.get("localidad_entrega", "")).strip()
        comuna_documental = localidad if localidad and normalizar_comuna(localidad).estado not in (
            "EXACTA", "NORMALIZADA_SEGURA") else ""
    if not base or not comuna_documental:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el destino de la guía no trae una comuna no oficial "
                                     "que normalizar")
    nuevo = f"{base}, {oficial.comuna.upper()}"
    clave_doc = _clave_texto(comuna_documental)
    destinos = [d for d in ctx.catalogo_destinos().listar()
                if _clave_texto(d.comuna) == clave_doc and _clave_texto(d.direccion).startswith(_clave_texto(base))]
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": guia,
                 "numero_transporte": _transporte(fila), "campo": "despachar_a_crudo"},
        valor_actual={"despachar_a_crudo": texto, "comuna_documental": comuna_documental},
        valor_propuesto={"despachar_a_crudo": nuevo, "comuna": oficial.comuna, "region": oficial.region or ""},
        estado_base={"fila": fila, "destinos": [d.a_dict() for d in destinos]},
        sin_cambios=texto == nuevo,
        afectados={"guias": [guia], "total_guias": 1, "destinos_catalogo": [d.destino_id for d in destinos]},
        consecuencias=[
            f"Destino operacional de la guía {guia}: {nuevo}.",
            f"«{comuna_documental}» no es una comuna oficial; queda registrado como impreso en el ledger y en "
            "Incidencias (normalización geográfica).",
            *([f"Se corrige la comuna de {len(destinos)} destino(s) del catálogo con esa dirección."] if destinos else []),
            "La ruta se recalcula sólo con geocodificación suficiente; no se inventan coordenadas ni kilómetros.",
        ],
        revalidaciones=["MANTENIMIENTO_FOCAL_GUIA", "RECONCILIACION_FOCAL_DE_LA_GUIA", "REGENERAR_REPORTE_VIAJES"],
        archivos=("dataset", "ledger_decisiones", "bandeja", "destinos_maestros", "incidencias"),
        datos={"archivo": archivo, "guia": guia, "transporte": _transporte(fila), "base": base,
               "comuna_documental": comuna_documental, "destinos": [d.destino_id for d in destinos]},
    )


def _clave_texto(valor: object) -> str:
    import unicodedata
    texto = unicodedata.normalize("NFKD", str(valor or "")).encode("ascii", "ignore").decode().upper()
    return " ".join(re.findall(r"[A-Z0-9]+", texto))


def _aplicar_documento_comuna_destino(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.incidencias_documentales import (
        TIPO_COMUNA_DOCUMENTAL_INCORRECTA, AlmacenIncidenciasDocumentales, EstadoIncidencia,
    )
    from atlas_core.reprocesamiento_reparador import CAMPOS_DOCUMENTALES_CONTROLADOS, reparar_documento_focal_con_valores_conocidos
    from atlas_core.revalidacion_documental import _escribir_filas_completas, _leer_filas

    archivo, guia = str(plan.datos["archivo"]), str(plan.datos["guia"])
    nuevo, comuna = str(plan.valor_propuesto["despachar_a_crudo"]), str(plan.valor_propuesto["comuna"])
    resultado = reparar_documento_focal_con_valores_conocidos(
        raiz_atlas=ctx.raiz, archivo=archivo, valores={"despachar_a_crudo": nuevo}, dry_run=False, reconciliar=False,
        # La confirmación de dirección previa con la comuna no oficial queda
        # superada por esta normalización explícita (ambas en el ledger).
        tipos_ledger_superables=frozenset({TIPO_LEDGER_CORRECCION, "DESTINO_NO_RESUELTO"}),
        superar_resoluciones_automaticas=True, numero_guia=guia,
        campos_adicionales_permitidos=frozenset(CAMPOS_DOCUMENTALES_CONTROLADOS),
    )
    if [c["campo"] for c in resultado["cambios"]] != ["despachar_a_crudo"]:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el reparador no aplicó exactamente el destino")
    with bloqueo_sesion(ctx.actual, "revalidacion_dataset"):
        filas = _leer_filas(ctx.archivos["dataset"])
        objetivo = [f for f in filas if str(f.get("archivo", "")) == archivo and str(f.get("numero_guia", "")).strip() == guia]
        if len(objetivo) == 1 and _clave_texto(objetivo[0].get("localidad_entrega")) == _clave_texto(
                plan.datos["comuna_documental"]):
            objetivo[0]["localidad_entrega"] = ""
            _escribir_filas_completas(ctx.archivos["dataset"], filas)
    catalogo = ctx.catalogo_destinos()
    for destino_id in plan.datos["destinos"]:
        catalogo.editar(destino_id, modificacion_manual=True, comuna=comuna,
                        region=str(plan.valor_propuesto.get("region") or "") or None,
                        observacion=f"Comuna normalizada: «{plan.datos['comuna_documental']}» impreso -> {comuna}")
    decision_id = f"ACCION_OPERACIONAL:{ctx.token}"
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        ledger.setdefault("aplicaciones", []).append({
            "decision_id": decision_id, "tipo": TIPO_LEDGER_CORRECCION, "accion": "NORMALIZAR_COMUNA_DESTINO",
            "actor": actor, "confirmado_por": ctx.confirmado_por,
            "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
            "documento": {"archivo": archivo, "numero_guia": guia, "numero_transporte": plan.datos["transporte"]},
            "campo": "despachar_a_crudo", "valor_documental": plan.valor_actual["despachar_a_crudo"],
            "valor_corregido": nuevo,
            "normalizacion_geografica": {"comuna_documental": plan.datos["comuna_documental"], "comuna": comuna,
                                         "region": plan.valor_propuesto.get("region", ""),
                                         "destinos_catalogo": list(plan.datos["destinos"])},
            "referencia": str(p.get("referencia", "")),
        })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    AlmacenIncidenciasDocumentales(ctx.archivos["incidencias"]).registrar(
        contexto=nuevo, numero_guia=guia, numero_transporte=str(plan.datos["transporte"]), campo="comuna_destino",
        valor_documental=str(plan.datos["comuna_documental"]), valor_canonico=comuna.upper(),
        tipo_incidencia=TIPO_COMUNA_DOCUMENTAL_INCORRECTA,
        evidencia=("COMUNA_IMPRESA_NO_OFICIAL", "CONFIRMACION_ADMINISTRADOR", f"DECISION:{decision_id}"),
        fecha=ctx.reloj(), estado=EstadoIncidencia.CONFIRMADA, fuente_resolucion="NORMALIZACION_GEOGRAFICA",
        actor=actor, decision_id=decision_id, clasificacion="DOCUMENTAL_CONFIRMADA",
        procedencia=(f"DECISION:{decision_id}",),
    )
    return {"despues": {"despachar_a_crudo": nuevo, "comuna": comuna}, "reconciliar": True,
            "retirar_obsoletas": (archivo, "despachar_a_crudo", nuevo), "guias_revalidar": [guia],
            "regenerar_reporte": True}


GUIA_AUSENTE_DOCUMENTAL = "No encontrado"


def _fila_documental_corregida(fila: dict, campo: str, antes: Mapping, despues: Mapping) -> None:
    """Fila esperada tras una corrección documental publicada (para verificar
    una recuperación): el campo corregido y, si el folio estaba ausente, sólo
    el retiro de GUIA_AUSENTE, igual que el reparador."""
    fila[campo] = despues[campo]
    if campo == "numero_guia" and not str(antes.get(campo) or "").strip().isdigit():
        from atlas_core.revalidacion_documental import retirar_guia_ausente
        fila["motivos_revision_documento"] = retirar_guia_ausente(fila.get("motivos_revision_documento"))


# Dígito que el OCR antepone al folio al leer el "Nº" de la guía (casos reales
# 9482179 y 8484553).
_MARCADORES_FOLIO_ABSORBIDOS = ("8", "9")


def _plan_documento_corregir_numero_guia(ctx: _Contexto, p: dict) -> Plan:
    """Caso real 9482179 -> 482179: RapidOCR leyó el "º" de "Nº 482179" como
    "9" y el folio quedó con 7 dígitos. Sólo corrige ESE patrón (el folio
    persistido es "9" + el folio pedido, de 6 dígitos), nunca un folio que ya
    tenga otro documento ni uno con tarjetas pendientes que quedarían
    huérfanas. La lectura OCR original queda en el ledger.

    Caso real 8484553 -> 484553 (Mobile, 11-11, transporte 0000369979): el
    mismo "Nº" leído como "8" ("N8484553" en la traza OCR). Se admite con
    exactamente las mismas protecciones que el "9".

    Casos reales 482352/482350 (Mobile, 15-10): también un folio AUSENTE
    ("No encontrado"), que el operador toma de la foto. Como varias filas
    comparten "No encontrado", ahí `archivo` es obligatorio y las tarjetas
    pendientes se buscan por guía y transporte del documento."""
    guia_pedida = str(p["numero_guia"]).strip()
    ausente = guia_pedida == GUIA_AUSENTE_DOCUMENTAL
    if not ausente and not re.fullmatch(r"\d{3,12}", guia_pedida):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "número de guía inválido")
    if ausente and not str(p.get("archivo", "")).strip():
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "con folio ausente hay que indicar 'archivo'")
    fila = _fila_documento(ctx, guia_pedida, str(p.get("archivo", "")))
    archivo, actual, transporte = (str(fila.get("archivo", "")), str(fila.get("numero_guia", "")).strip(),
                                   str(fila.get("numero_transporte", "")))
    nuevo = str(p["numero_guia_corregido"]).strip()
    if not re.fullmatch(r"[1-9][0-9]{5}", nuevo):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "el folio corregido debe tener 6 dígitos")
    digito_inicial_omitido = bool(re.fullmatch(r"[0-9]{5}", actual)) and nuevo[1:] == actual
    if digito_inicial_omitido and not str(p.get("archivo", "")).strip():
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "con digito inicial ausente hay que indicar archivo")
    marcador_absorbido = actual in {marcador + nuevo for marcador in _MARCADORES_FOLIO_ABSORBIDOS}
    # Folio mal leído en general: sólo con el documento exacto y la persona
    # declarando que lo comparó con el original (ficha B1 o frase explícita).
    correccion_general = (bool(p.get("confirmado_contra_original")) and bool(str(p.get("archivo", "")).strip())
                          and bool(re.fullmatch(r"[0-9]{3,12}", actual)) and actual != nuevo)
    if (not marcador_absorbido and actual != GUIA_AUSENTE_DOCUMENTAL and not digito_inicial_omitido
            and not correccion_general):
        raise ErrorAccionOperacional(
            "PRECONDICION_FALLIDA",
            "solo se admite folio ausente, un digito inicial omitido o marcador inicial interpretado como 8 o 9")
    if ausente and sum(str(f.get("archivo", "")) == archivo for f in ctx.filas()) != 1:
        raise ErrorAccionOperacional("ENTIDAD_AMBIGUA", "el archivo no identifica un único documento")
    otros = sorted(str(f.get("archivo", "")) for f in ctx.filas()
                   if str(f.get("numero_guia", "")).strip() == nuevo and str(f.get("archivo", "")) != archivo)
    if otros:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", f"el folio {nuevo} ya pertenece a otro documento")
    decisiones = ctx.decisiones()
    pendientes = [
        d for d in decisiones
        if str((d.get("documento") or {}).get("numero_guia", "")) == actual
        and (actual != GUIA_AUSENTE_DOCUMENTAL
             or str((d.get("documento") or {}).get("numero_transporte", "")) == transporte)
    ]
    trasladar: list[dict[str, str]] = []
    # P-036 fase 2 (82187 -> 482187): el folio se corrige desde la propia
    # tarjeta de visibilidad del documento (transporte, lectura inconsistente
    # o sin lectura), que se reconstruye desde el dataset: sus tarjetas se
    # trasladan al folio nuevo como en el folio ausente. Cualquier otra
    # tarjeta pendiente, o una que no cite ESTE archivo, mantiene la
    # protección existente.
    from atlas_core.visibilidad_documentos import TIPOS_VISIBILIDAD
    if pendientes and actual != GUIA_AUSENTE_DOCUMENTAL and any(
            str((d.get("documento") or {}).get("archivo", "")).strip() != archivo
            or str(d.get("tipo") or "") not in TIPOS_VISIBILIDAD for d in pendientes):
        raise ErrorAccionOperacional(
            "PRECONDICION_FALLIDA", "la guía tiene tarjetas pendientes; resuélvalas antes de corregir el folio")
    if pendientes:
        # Caso real 482402 (folio ausente con DESTINO_NO_RESUELTO pendiente):
        # las tarjetas del MISMO documento se conservan y sólo pasan a citar
        # el folio nuevo; su id se recalcula con la misma identidad que usa la
        # bandeja. Una tarjeta "No encontrado" del mismo transporte que no
        # cite este archivo es otra identidad: nunca se adivina.
        trasladar = _tarjetas_a_trasladar(pendientes, decisiones, archivo=archivo, nuevo=nuevo)
    consecuencias = [
        f"El documento {archivo} pasa del folio {actual} al {nuevo}; ningún otro campo cambia.",
        "La lectura OCR original queda en el ledger de auditoría.",
        "Se conservan los estados y la ruta; se regenera el reporte sin reconciliar la bandeja global.",
    ]
    if digito_inicial_omitido:
        consecuencias[-1] = "Se regenera el reporte sin recalcular destino ni ruta."
    if actual == GUIA_AUSENTE_DOCUMENTAL:
        consecuencias[0] = (f"El documento {archivo} (transporte {transporte}) pasa de folio ausente al {nuevo}; "
                            "sólo se retira el motivo GUIA_AUSENTE y los demás motivos se conservan.")
    if trasladar:
        consecuencias.append(
            f"{len(trasladar)} tarjeta(s) pendiente(s) de este documento ("
            + ", ".join(sorted({t['tipo'] for t in trasladar}))
            + f") se conservan abiertas y pasan a citar el folio {nuevo}; no se cierra ni se resuelve ninguna.")
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": actual,
                 "numero_transporte": transporte, "campo": "numero_guia"},
        valor_actual={"numero_guia": actual}, valor_propuesto={"numero_guia": nuevo},
        estado_base={"fila": fila, "tarjetas": pendientes}, sin_cambios=False,
        afectados={"guias": [actual, nuevo], "archivo": archivo, "numero_transporte": transporte,
                   "tarjetas_trasladadas": trasladar},
        consecuencias=consecuencias,
        revalidaciones=["REGENERAR_REPORTE_VIAJES"],
        archivos=("dataset", "ledger_decisiones", "bandeja") if trasladar else ("dataset", "ledger_decisiones"),
        datos={"archivo": archivo, "guia": actual, "guia_nueva": nuevo, "transporte": transporte,
               "tarjetas": trasladar, "digito_inicial_omitido": digito_inicial_omitido},
    )


def _plan_documento_ubicar_destino(ctx: _Contexto, p: dict) -> Plan:
    """P-028: punto verificado por una persona para el destino YA confirmado
    de la guía (ver `atlas_core.ubicacion_destino_humano`)."""
    from atlas_core import ubicacion_destino_humano as udh
    from atlas_core.destino_operacional import destino_vigente
    latitud, longitud = float(p["latitud"]), float(p["longitud"])
    if not udh.en_chile(latitud, longitud):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "el punto no está en Chile (revise el enlace o la coordenada)")
    fila = _fila_documento(ctx, str(p["numero_guia"]), str(p.get("archivo", "")))
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
    vigente = destino_vigente(fila, ledger)
    if not vigente:
        raise ErrorAccionOperacional(
            "PRECONDICION_FALLIDA", "la guía no tiene un destino confirmado; indica primero la dirección de entrega")
    direccion, comuna = vigente["direccion"], vigente["comuna"]
    registrados = udh.puntos_registrados(ctx.catalogos, direccion, comuna)
    if len(registrados) > 1:
        raise ErrorAccionOperacional(
            "UBICACIONES_CONTRADICTORIAS",
            f"{direccion} ({comuna}) ya tiene {len(registrados)} ubicaciones registradas; elige una de ellas "
            "(«es la 1», «es la 2») en lugar de agregar otra")
    reemplaza = None
    if registrados:
        previo = registrados[0]
        distancia = udh.distancia_m(float(previo.latitud), float(previo.longitud), latitud, longitud)
        if distancia <= udh.MISMO_PUNTO_M:
            raise ErrorAccionOperacional(
                "PRECONDICION_FALLIDA", f"{direccion} ({comuna}) ya está ubicado en ese punto; la ruta pendiente no se debe "
                "a la ubicación (revisa la planta de origen)")
        reemplaza = {"destino_id": previo.destino_id, "latitud": float(previo.latitud),
                     "longitud": float(previo.longitud), "distancia_m": round(distancia)}
    else:
        resuelto = ctx.catalogo_destinos().buscar_reutilizable_global(direccion, comuna=comuna)
        if getattr(resuelto.estado, "value", resuelto.estado) == "AMBIGUA":
            raise ErrorAccionOperacional(
                "ENTIDAD_AMBIGUA", f"el catálogo tiene varios destinos parecidos a {direccion} ({comuna}); "
                "consolídalos antes de ubicarlo")
    verificado = udh.territorio(ctx.raiz, comuna, latitud, longitud)
    if verificado == udh.TERRITORIO_FUERA:
        raise ErrorAccionOperacional(
            "PRECONDICION_FALLIDA",
            f"según la base territorial el punto no está en {comuna}; revisa el punto o corrige la comuna del destino")
    pendientes, calculadas = udh.guias_mismo_destino(ctx.filas(), ledger, direccion=direccion, comuna=comuna)
    if not any(d["archivo"] == str(fila.get("archivo") or "") for d in pendientes):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "la ruta de esta guía ya está calculada; no hay nada que ubicar")
    guias = [d["guia"] for d in pendientes]
    consecuencias = [
        f"El destino confirmado {direccion} ({comuna}) se ubica en {latitud:.6f}, {longitud:.6f}; "
        "la dirección y la comuna no cambian.",
        f"Se calcula la ruta de {len(guias)} guía(s) con ese mismo destino: {', '.join(guias)}.",
        ("El punto está en la comuna según la base territorial." if verificado == udh.TERRITORIO_DENTRO else
         f"{comuna} está fuera de la cobertura de la base territorial: el punto queda registrado como verificado por usted."),
        "El catálogo guarda el punto como coordenada confirmada: las guías futuras con este destino lo usarán sin preguntar.",
    ]
    if reemplaza:
        consecuencias.insert(1, f"Reemplaza el punto que el catálogo tenía para este destino "
                                f"({reemplaza['latitud']:.6f}, {reemplaza['longitud']:.6f}, a {reemplaza['distancia_m']} m); "
                                "el punto anterior queda en el historial del catálogo.")
    if calculadas:
        consecuencias.append(f"No cambian {len(calculadas)} guía(s) con ruta ya calculada: "
                             f"{', '.join(d['guia'] for d in calculadas[:20])}.")
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": str(fila.get("archivo") or ""), "numero_guia": str(fila.get("numero_guia") or ""),
                 "numero_transporte": _transporte(fila), "campo": "UBICACION_DESTINO"},
        valor_actual={"direccion": direccion, "comuna": comuna, "latitud": None, "longitud": None},
        valor_propuesto={"direccion": direccion, "comuna": comuna, "latitud": latitud, "longitud": longitud,
                         "territorio": verificado, "enlace": udh.enlace_google_maps(latitud, longitud)},
        estado_base={"pendientes": [{k: d[k] for k in ("archivo", "guia")} for d in pendientes]},
        sin_cambios=False, afectados=_afectados_por_guias(ctx, set(guias)), consecuencias=consecuencias,
        revalidaciones=["RECONCILIAR_BANDEJA", "REGENERAR_REPORTE_VIAJES"],
        archivos=("ledger_decisiones", "destinos_maestros", "bandeja"),
        datos={"direccion": direccion, "comuna": comuna, "latitud": latitud, "longitud": longitud,
               "territorio": verificado, "pendientes": [d["archivo"] for d in pendientes], "reemplaza": reemplaza},
    )


def _aplicar_documento_ubicar_destino(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core import ubicacion_destino_humano as udh
    from atlas_core.catalogo_destinos import EstadoCalidadDestino
    from atlas_core.destino_operacional import TIPO, ruta_hacia_ubicacion, ruta_valida
    if ctx.puede_escribir is not None and not ctx.puede_escribir():
        raise ErrorAccionOperacional("ESCRITOR_PERDIDO", "se perdió el escritor global: no se escribió nada")
    d = plan.datos
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
    pendientes, _ = udh.guias_mismo_destino(ctx.filas(), ledger, direccion=d["direccion"], comuna=d["comuna"])
    if sorted(x["archivo"] for x in pendientes) != sorted(d["pendientes"]):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "las guías de este destino cambiaron desde la vista previa")
    ubicacion = udh.ubicacion_para(d["comuna"], d["latitud"], d["longitud"], d["territorio"])
    # Rutas fuera del lock (proveedor externo); sólo se publican si son válidas.
    rutas = {x["archivo"]: ruta_hacia_ubicacion(
        str(x["fila"].get("planta_origen_id") or "").strip(), d["comuna"], ubicacion, carpeta_catalogos=ctx.catalogos,
        proveedor_rutas=ctx.proveedor_rutas, pendiente_con_ubicacion=True) for x in pendientes}
    referencia = f"ACCION_OPERACIONAL:{ctx.token}" + (f" {p['referencia']}" if p.get("referencia") else "")
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        for x in pendientes:
            ledger.setdefault("aplicaciones", []).append({
                "decision_id": f"ACCION_OPERACIONAL:{ctx.token}:{x['archivo']}", "tipo": TIPO,
                "accion": "UBICAR_DESTINO_OPERACIONAL", "actor": actor, "confirmado_por": ctx.confirmado_por,
                "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
                "documento": {"archivo": x["archivo"], "numero_guia": x["guia"], "numero_transporte": x["transporte"]},
                "destino_operacional": {"direccion": d["direccion"], "comuna": d["comuna"]},
                "destino_anterior": {"direccion": d["direccion"], "comuna": d["comuna"]},
                "ubicacion_confirmada": {"latitud": d["latitud"], "longitud": d["longitud"], "territorio": d["territorio"],
                                         "decision_destino_id": x["vigente"]["decision_id"]},
                "referencia": str(p.get("referencia", "")), "ruta_operacional": rutas[x["archivo"]],
                "conservar_estado_operacional": False,
            })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    # Catálogo (su propio lock): la capa respalda destinos_maestros y ledger y
    # los restaura juntos si algo falla.
    catalogo = ctx.catalogo_destinos()
    if d.get("reemplaza"):
        destino = catalogo.obtener(d["reemplaza"]["destino_id"])
    else:
        destino = catalogo.crear_o_reutilizar_global(
            nombre_destino=d["direccion"], direccion=d["direccion"], comuna=d["comuna"],
            fuente=f"P028_UBICACION:{ctx.token}", estado_calidad=EstadoCalidadDestino.CONFIRMADO)
    destino = catalogo.confirmar_coordenada_canonica(destino.destino_id, latitud=d["latitud"], longitud=d["longitud"],
                                                     actor=f"{actor}/{ctx.confirmado_por}", referencia=referencia)
    calculadas = sorted(x["guia"] for x in pendientes if ruta_valida(rutas[x["archivo"]], d["comuna"]))
    return {"despues": {**plan.valor_propuesto, "destino_id": destino.destino_id, "guias_con_ruta": calculadas,
                        "guias_sin_ruta": sorted(x["guia"] for x in pendientes if x["guia"] not in calculadas)},
            "guias_revalidar": [], "omitir_convergencia_mobile": True, "regenerar_reporte": True}


def _plan_documento_identificar_sin_lectura(ctx: _Contexto, p: dict) -> Plan:
    """P-026 (493836): folio leído por una persona en el original de un
    documento que Atlas no pudo leer (fila ERROR). Sin OCR. Si el folio ya
    está vigente en otro documento, la fila ERROR queda SUPERADA (no se
    borra); si está libre, la fila toma el folio y sigue en revisión."""
    from atlas_core import documentos_sin_lectura as dsl
    from atlas_core.evidencia_documental import resolver_ruta_evidencia

    archivo = str(p["archivo"]).strip()
    try:
        plan = dsl.planificar_identificacion(ctx.filas(), archivo=archivo, folio=str(p["numero_guia"]))
    except dsl.ErrorDocumentoSinLectura as error:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", str(error)) from error
    evidencia = resolver_ruta_evidencia(ctx.raiz, archivo)
    if evidencia.ruta is None:
        # Sin original conservado no hay contra qué leer el folio.
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", f"original no disponible ({evidencia.ubicacion})")
    folio = str(p["numero_guia"]).strip()
    fila, valores = plan["fila"], plan["valores"]
    if plan["modo"] == dsl.MODO_SUPERAR:
        vigente = plan["vigente"]
        consecuencias = [
            f"La guía {folio} ya está vigente en {vigente.get('archivo')} (transporte "
            f"{vigente.get('numero_transporte')}); el documento {archivo}, que no se pudo leer, queda SUPERADO.",
            "No se borra nada: la fila conserva su error y el original sigue disponible; deja de figurar como "
            "pendiente y como documento sin transporte.",
            "La guía vigente y su viaje no cambian.",
        ]
    else:
        consecuencias = [
            f"El documento {archivo}, que no se pudo leer, pasa a la guía {folio} y sigue en revisión "
            f"({dsl.MOTIVO_NO_PROCESADO}).",
            f"Sus datos siguen vacíos: complétalos con la ficha de la guía {folio} en B1; no se inventa ninguno.",
        ]
    consecuencias.append("La identificación queda en el ledger con quien la confirmó; se regenera el reporte.")
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": "", "campo": "numero_guia",
                 "numero_transporte": str(fila.get("numero_transporte", ""))},
        valor_actual={c: str(fila.get(c, "")) for c in valores},
        valor_propuesto={"modo": plan["modo"], **valores},
        estado_base={"fila": fila}, sin_cambios=False,
        afectados={"guias": [folio], "archivo": archivo},
        consecuencias=consecuencias,
        revalidaciones=["REGENERAR_REPORTE_VIAJES"],
        archivos=("dataset", "ledger_decisiones", "bandeja"),
        datos={"archivo": archivo, "fila": fila, "valores": valores, "modo": plan["modo"], "folio": folio,
               "vigente": (plan["vigente"] or {}).get("archivo", "")},
    )


def _lectura_confirmable(ctx: _Contexto, campo: str, guia: str, archivo: str, escrito: str) -> dict:
    """Fila, valor vigente y si ya lo respaldó una persona, validando que se
    pueda confirmar (P0 18/12; P-036 fase 2 para varias guías a la vez)."""
    from atlas_core import visibilidad_documentos as vis
    from atlas_core.numero_transporte import equivalentes, es_canonico

    fila = _fila_documento(ctx, guia, archivo)
    archivo = str(fila.get("archivo", "")).strip()
    valor = str(fila.get(campo, "") or "").strip()
    if campo == "numero_transporte" and not es_canonico(valor):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", (
            f"el transporte guardado de la guía {guia} ({valor or 'sin transporte'}) no es un transporte completo: "
            "escribe el correcto, por ejemplo «el transporte es 0000377298»"))
    if campo == "fecha":
        try:
            datetime.strptime(valor, "%d-%m-%Y")
        except ValueError:
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", (
                f"la fecha guardada de la guía {guia} ({valor or 'sin fecha'}) no es válida: escribe la fecha de "
                "emisión")) from None
    if escrito and not (equivalentes(escrito, valor) if campo == "numero_transporte" else escrito == valor):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", (
            f"el valor vigente de la guía {guia} es {valor}, no {escrito}: para cambiarlo, corrígelo en vez de "
            "confirmarlo"))
    return {"fila": fila, "archivo": archivo, "guia": guia, "valor": valor,
            "numero_transporte": str(fila.get("numero_transporte", "")),
            "respaldado": vis.respaldado_por_persona(_ledger_aplicaciones(ctx), archivo, campo, valor)}


def _plan_documento_confirmar_lectura(ctx: _Contexto, p: dict) -> Plan:
    """P0 18/12 (494023/494024): una persona miró el original y confirma que
    el transporte o la fecha VIGENTES de la guía son correctos, aunque una
    guía correlativa del mismo tracto diga otra cosa. No cambia el dato:
    deja la confirmación en el ledger y la tarjeta LECTURA_INCONSISTENTE de
    esa guía se cierra. Un valor incompleto nunca se confirma: se escribe.

    P-036 fase 2 (requisito 2): con ``guias`` (y ``archivos`` en el mismo
    orden) se confirman de una vez TODAS las lecturas de una discrepancia
    cuya diferencia es legítima; la tarjeta de la discrepancia se cierra."""
    from atlas_core import visibilidad_documentos as vis

    campo = str(p["campo"]).strip().lower()
    if campo not in vis.CAMPOS_CONFIRMABLES:
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "sólo se confirma el transporte o la fecha de emisión")
    guias = [str(g).strip() for g in (p.get("guias") or [])]
    archivos = [str(a).strip() for a in (p.get("archivos") or [])]
    if guias and archivos and len(archivos) != len(guias):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "indique un archivo por cada guía")
    if not guias:
        guias, archivos = [str(p["numero_guia"]).strip()], [str(p.get("archivo") or "").strip()]
    elif str(p["numero_guia"]).strip() not in guias:
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "la guía principal debe estar entre las confirmadas")
    if len(set(guias)) != len(guias):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "una guía aparece dos veces")
    escrito = str(p.get("valor") or "").strip() if len(guias) == 1 else ""
    lecturas = [_lectura_confirmable(ctx, campo, g, archivos[i] if i < len(archivos) else "", escrito)
                for i, g in enumerate(guias)]
    nombre = "el transporte" if campo == "numero_transporte" else "la fecha de emisión"
    correcto = "correcto" if nombre == "el transporte" else "correcta"
    if len(lecturas) == 1:
        consecuencias = [
            f"Se deja constancia de que {nombre} {lecturas[0]['valor']} de la guía {lecturas[0]['guia']} es "
            f"{correcto} según el original.",
            "El dato no cambia; la alerta de guía correlativa de esta guía se cierra.",
        ]
    else:
        detalle = "; ".join(f"guía {x['guia']}: {x['valor']}" for x in lecturas)
        consecuencias = [
            f"Se deja constancia de que las lecturas de {nombre} de las {len(lecturas)} guías son correctas según "
            f"sus originales y la diferencia es legítima ({detalle}).",
            "Ningún dato cambia; la discrepancia entre estas guías se cierra de una vez.",
        ]
    consecuencias.append("La confirmación queda en el ledger con quien la confirmó.")
    primera = lecturas[0]
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": primera["archivo"], "numero_guia": primera["guia"], "campo": campo,
                 "numero_transporte": primera["numero_transporte"],
                 **({"guias": [x["guia"] for x in lecturas]} if len(lecturas) > 1 else {})},
        valor_actual={campo: primera["valor"], **({"lecturas": {x["guia"]: x["valor"] for x in lecturas}}
                                                  if len(lecturas) > 1 else {})},
        valor_propuesto={campo: primera["valor"], "confirmado_por_persona": True},
        estado_base={"filas": [{campo: x["valor"], "archivo": x["archivo"]} for x in lecturas]},
        sin_cambios=all(x["respaldado"] for x in lecturas),
        afectados={"guias": [x["guia"] for x in lecturas], "archivo": primera["archivo"]},
        consecuencias=consecuencias,
        revalidaciones=[], archivos=("ledger_decisiones", "bandeja"),
        datos={"campo": campo, "lecturas": [{k: x[k] for k in ("archivo", "guia", "valor", "numero_transporte")}
                                            for x in lecturas if not x["respaldado"]],
               # compatibilidad con la forma de una sola guía
               "archivo": primera["archivo"], "guia": primera["guia"], "valor": primera["valor"],
               "numero_transporte": primera["numero_transporte"]},
    )


def _ledger_aplicaciones(ctx: _Contexto) -> list[dict]:
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
    return [a for a in (ledger.get("aplicaciones") or []) if isinstance(a, dict)]


def _aplicar_documento_confirmar_lectura(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core import visibilidad_documentos as vis
    if ctx.puede_escribir is not None and not ctx.puede_escribir():
        raise ErrorAccionOperacional("ESCRITOR_PERDIDO", "se perdió el escritor global: no se escribió nada")
    d = plan.datos
    filas = ctx.filas()
    for lectura in d["lecturas"]:
        vigente = [f for f in filas if str(f.get("archivo", "")).strip() == lectura["archivo"]]
        if len(vigente) != 1 or str(vigente[0].get(d["campo"], "") or "").strip() != lectura["valor"]:
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el dato cambió desde la vista previa; no se confirmó")
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        fecha = ctx.reloj().astimezone(timezone.utc).isoformat()
        for lectura in d["lecturas"]:
            ledger.setdefault("aplicaciones", []).append({
                "decision_id": f"ACCION_OPERACIONAL:{ctx.token}", "tipo": vis.TIPO_LEDGER_CONFIRMACION,
                "accion": vis.ACCION_CONFIRMAR, "actor": actor, "confirmado_por": ctx.confirmado_por,
                "fecha": fecha,
                "documento": {"archivo": lectura["archivo"], "numero_guia": lectura["guia"],
                              "numero_transporte": lectura["numero_transporte"]},
                "campo": d["campo"], "valor_confirmado": lectura["valor"], "referencia": str(p.get("referencia", "")),
                **({"confirmacion_conjunta": [x["guia"] for x in d["lecturas"]]} if len(d["lecturas"]) > 1 else {}),
            })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    vis.reconciliar_bandeja(raiz_atlas=ctx.raiz, reloj=ctx.reloj)
    return {"despues": {d["campo"]: d["valor"], "confirmado_por_persona": True,
                        "guias_confirmadas": [x["guia"] for x in d["lecturas"]]}, "guias_revalidar": [],
            "omitir_convergencia_mobile": True, "regenerar_reporte": False}


# ------------------------------------------- P-036 fase 2: retención humana

TIPO_LEDGER_EXCLUSION = "EXCLUSION_OPERACION_OPERADOR"
_MINIMO_MOTIVO = 10


def _registros_documento(ctx: _Contexto, archivo: str) -> list[dict]:
    from atlas_core.investigacion_documental import registros_activos
    return [r for r in registros_activos(ctx.raiz) if str(r.get("archivo") or "") == archivo]


def _plan_documento_excluir_operacion(ctx: _Contexto, p: dict) -> Plan:
    """P-036 fase 2 (requisito 3): una persona decide, con un motivo, sacar de
    la operación una guía (típicamente histórica) que NO está en ningún
    viaje. No borra nada: el original, la fila y las tarjetas se conservan en
    el registro de documentos retenidos; Revisión deja de mostrarla y el
    invariante de visibilidad la cuenta como representada. Reversible con
    DOCUMENTO_REINCORPORAR_OPERACION."""
    from atlas_core import visibilidad_documentos as vis
    from atlas_core.investigacion_documental import CLASE_EXCLUIDA, CLASE_INVESTIGACION
    from atlas_core.numero_transporte import es_canonico

    guia = str(p["numero_guia"]).strip()
    fila = _fila_documento(ctx, guia, str(p.get("archivo") or "").strip())
    archivo = str(fila.get("archivo", "")).strip()
    motivo = " ".join(str(p.get("motivo") or "").split())
    if len(motivo) < _MINIMO_MOTIVO:
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", (
            "indica por qué se excluye la guía de la operación (por ejemplo «excluye la guía 472126 de la operación "
            "porque es de un período ya facturado»)"))
    transporte = _transporte(fila)
    if es_canonico(transporte):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", (
            f"la guía {guia} está en el viaje {transporte}: no se excluye de la operación; corrige sus datos o "
            "sepárala del viaje"))
    registros = _registros_documento(ctx, archivo)
    if any(str(r.get("clase") or CLASE_INVESTIGACION) == CLASE_INVESTIGACION for r in registros):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", (
            f"la guía {guia} está en investigación técnica; no se cambia su estado desde B1"))
    ya_excluida = any(str(r.get("clase")) == CLASE_EXCLUIDA for r in registros)
    pendientes = [d for d in ctx.decisiones() if str((d.get("documento") or {}).get("archivo") or "") == archivo]
    historica = vis._es_historica(fila, ctx.reloj().astimezone(timezone.utc).date())
    fecha = str(fila.get("fecha", "") or "").strip() or "sin fecha"
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": guia, "numero_transporte": transporte},
        valor_actual={"estado_operacion": "EXCLUIDA" if ya_excluida else "EN_OPERACION"},
        valor_propuesto={"estado_operacion": "EXCLUIDA", "motivo": motivo},
        estado_base={"fila": {"archivo": archivo, "numero_guia": guia, "numero_transporte": transporte},
                     "excluida": ya_excluida},
        sin_cambios=ya_excluida,
        afectados={"guias": [guia], "archivo": archivo, "tarjetas": [d.get("decision_id") for d in pendientes]},
        consecuencias=[
            f"La guía {guia} ({fecha}{', histórica' if historica else ''}) sale de la operación por decisión tuya: "
            f"motivo «{motivo}».",
            (f"Sus {len(pendientes)} tarjetas de Revisión quedan retenidas (no se borran)." if len(pendientes) != 1
             else "Su tarjeta de Revisión queda retenida (no se borra)."),
            "El original, la fila de la guía y su historial se conservan; no está en ningún viaje ni informe.",
            f"Se revierte cuando quieras con «reincorpora la guía {guia}».",
            *([] if historica else [f"Atención: la guía {guia} no es histórica (menos de {vis.DIAS_HISTORICA} días)."]),
        ],
        revalidaciones=[], archivos=("investigacion", "bandeja", "ledger_decisiones"),
        datos={"archivo": archivo, "guia": guia, "transporte": transporte, "motivo": motivo},
    )


def _aplicar_documento_excluir_operacion(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.investigacion_documental import CLASE_EXCLUIDA, poner_en_investigacion
    if ctx.puede_escribir is not None and not ctx.puede_escribir():
        raise ErrorAccionOperacional("ESCRITOR_PERDIDO", "se perdió el escritor global: no se escribió nada")
    d = plan.datos
    quien = ctx.confirmado_por or actor
    resultado = poner_en_investigacion(
        raiz_atlas=ctx.raiz, archivo=d["archivo"], actor=quien, motivo=d["motivo"],
        referencia_investigacion=f"ACCION_OPERACIONAL:{ctx.token}", reloj=ctx.reloj, clase=CLASE_EXCLUIDA)
    if not resultado.get("ok"):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", f"no se pudo excluir: {resultado.get('motivo')}")
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        ledger.setdefault("aplicaciones", []).append({
            "decision_id": f"ACCION_OPERACIONAL:{ctx.token}", "tipo": TIPO_LEDGER_EXCLUSION,
            "accion": "EXCLUIR_DE_OPERACION", "actor": actor, "confirmado_por": ctx.confirmado_por,
            "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
            "documento": {"archivo": d["archivo"], "numero_guia": d["guia"], "numero_transporte": d["transporte"]},
            "motivo": d["motivo"], "cuarentena_id": resultado.get("cuarentena_id"),
            "decisiones_retenidas": resultado.get("decisiones_retenidas", []),
            "referencia": str(p.get("referencia", "")),
        })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    return {"despues": {"estado_operacion": "EXCLUIDA", "tarjetas_retenidas": resultado.get("decisiones_retenidas", [])},
            "guias_revalidar": [], "omitir_convergencia_mobile": True, "regenerar_reporte": False}


def _plan_documento_reincorporar_operacion(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.investigacion_documental import CLASE_EXCLUIDA, CLASE_INVESTIGACION

    guia = str(p["numero_guia"]).strip()
    fila = _fila_documento(ctx, guia, str(p.get("archivo") or "").strip())
    archivo = str(fila.get("archivo", "")).strip()
    registros = _registros_documento(ctx, archivo)
    if any(str(r.get("clase") or CLASE_INVESTIGACION) == CLASE_INVESTIGACION for r in registros):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", (
            f"la guía {guia} está en investigación técnica; no se cambia su estado desde B1"))
    excluida = [r for r in registros if str(r.get("clase")) == CLASE_EXCLUIDA]
    motivo = " ".join(str(p.get("motivo") or "").split()) or "Reincorporada a la operación desde B1"
    previa = excluida[0] if excluida else {}
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": guia, "numero_transporte": _transporte(fila)},
        valor_actual={"estado_operacion": "EXCLUIDA" if excluida else "EN_OPERACION",
                      **({"motivo_exclusion": previa.get("motivo"), "excluida_por": previa.get("actor"),
                          "excluida_en": previa.get("activada_en")} if previa else {})},
        valor_propuesto={"estado_operacion": "EN_OPERACION"},
        estado_base={"archivo": archivo, "excluida": [r.get("cuarentena_id") for r in excluida]},
        sin_cambios=not excluida,
        afectados={"guias": [guia], "archivo": archivo},
        consecuencias=[
            f"La guía {guia} vuelve a la operación (estaba excluida: «{previa.get('motivo', '')}»).",
            "Sus tarjetas se vuelven a evaluar con los datos vigentes y reaparecen en Revisión las que sigan "
            "siendo una pregunta real.",
            "La exclusión anterior queda en el historial (no se borra).",
        ],
        revalidaciones=[], archivos=("investigacion", "bandeja", "ledger_decisiones"),
        datos={"archivo": archivo, "guia": guia, "transporte": _transporte(fila), "motivo": motivo},
    )


def _aplicar_documento_reincorporar_operacion(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.investigacion_documental import levantar_investigacion
    if ctx.puede_escribir is not None and not ctx.puede_escribir():
        raise ErrorAccionOperacional("ESCRITOR_PERDIDO", "se perdió el escritor global: no se escribió nada")
    d = plan.datos
    resultado = levantar_investigacion(raiz_atlas=ctx.raiz, archivo=d["archivo"], actor=ctx.confirmado_por or actor,
                                       motivo=d["motivo"], reloj=ctx.reloj)
    if not resultado.get("ok"):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", f"no se pudo reincorporar: {resultado.get('motivo')}")
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        ledger.setdefault("aplicaciones", []).append({
            "decision_id": f"ACCION_OPERACIONAL:{ctx.token}", "tipo": TIPO_LEDGER_EXCLUSION,
            "accion": "REINCORPORAR_A_OPERACION", "actor": actor, "confirmado_por": ctx.confirmado_por,
            "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
            "documento": {"archivo": d["archivo"], "numero_guia": d["guia"], "numero_transporte": d["transporte"]},
            "motivo": d["motivo"], "referencia": str(p.get("referencia", "")),
        })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    from atlas_core import visibilidad_documentos as vis
    vis.reconciliar_bandeja(raiz_atlas=ctx.raiz, reloj=ctx.reloj)
    return {"despues": {"estado_operacion": "EN_OPERACION",
                        "tarjetas_reevaluadas": resultado.get("decisiones_reevaluadas", [])},
            "guias_revalidar": [], "omitir_convergencia_mobile": True, "regenerar_reporte": False}


def _plan_documento_espera_informacion_externa(ctx: _Contexto, p: dict) -> Plan:
    """P-036 fase 2 (requisito 5): la guía NO trae el transporte impreso (el
    OCR no leyó ningún número junto a la etiqueta, o no hay etiqueta). Una
    persona la deja pendiente de información externa en vez de inventar un
    transporte. Se distingue de un error de lectura: si el OCR leyó un
    número (aunque incompleto), el transporte está impreso y se corrige."""
    from atlas_core import visibilidad_documentos as vis

    guia = str(p["numero_guia"]).strip()
    fila = _fila_documento(ctx, guia, str(p.get("archivo") or "").strip())
    archivo = str(fila.get("archivo", "")).strip()
    retirar = bool(p.get("retirar"))
    aviso = vis.aviso_transporte(fila)
    vigente = vis.espera_informacion_externa(_ledger_aplicaciones(ctx), archivo)
    if not retirar:
        if aviso is None:
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", (
                f"la guía {guia} ya tiene el transporte {_transporte(fila)}; no hay información que esperar"))
        if aviso["motivo"] not in (vis.MOTIVO_TRANSPORTE_SIN_ETIQUETA, vis.MOTIVO_TRANSPORTE_NO_LEIDO):
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", (
                f"el OCR leyó «{aviso['lectura_ocr']}» como transporte de la guía {guia}: el transporte está "
                "impreso y se leyó mal; escribe el valor del original (por ejemplo «el transporte es 0000377298»)"))
    motivo = " ".join(str(p.get("motivo") or "").split()) or (
        "La guía no trae el número de transporte impreso" if not retirar else "Se retira la espera")
    consecuencias = ([
        f"La guía {guia} queda pendiente de información externa: no trae el transporte impreso (no es un error de "
        "lectura).",
        "Su tarjeta sigue en Revisión marcada «en espera de información externa», separada de los errores de OCR.",
        "Cuando tengas el transporte, escríbelo en la tarjeta y la guía se incorpora a su viaje.",
        "Se registra una incidencia documental «transporte no impreso en la guía» y la decisión queda en el ledger.",
    ] if not retirar else [
        f"La guía {guia} deja de estar en espera de información externa; su tarjeta vuelve a los pendientes normales.",
        "La decisión anterior queda en el historial.",
    ])
    return Plan(
        entidad={"tipo": "DOCUMENTO", "id": archivo, "numero_guia": guia, "numero_transporte": _transporte(fila)},
        valor_actual={"espera_informacion_externa": bool(vigente)},
        valor_propuesto={"espera_informacion_externa": not retirar, "motivo": motivo},
        estado_base={"archivo": archivo, "transporte": _transporte(fila), "espera": bool(vigente)},
        sin_cambios=bool(vigente) != retirar,
        afectados={"guias": [guia], "archivo": archivo},
        consecuencias=consecuencias, revalidaciones=[],
        archivos=("ledger_decisiones", "bandeja", "incidencias"),
        datos={"archivo": archivo, "guia": guia, "transporte": _transporte(fila), "motivo": motivo,
               "retirar": retirar, "cliente": str(fila.get("cliente", "") or "")},
    )


def _aplicar_documento_espera_informacion_externa(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core import visibilidad_documentos as vis
    from atlas_core.incidencias_documentales import (
        TIPO_TRANSPORTE_AUSENTE_DOCUMENTAL, VALOR_CANONICO_CAMPO_REQUERIDO, VALOR_DOCUMENTAL_CAMPO_AUSENTE,
        AlmacenIncidenciasDocumentales,
    )
    if ctx.puede_escribir is not None and not ctx.puede_escribir():
        raise ErrorAccionOperacional("ESCRITOR_PERDIDO", "se perdió el escritor global: no se escribió nada")
    d = plan.datos
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        ledger.setdefault("aplicaciones", []).append({
            "decision_id": f"ACCION_OPERACIONAL:{ctx.token}", "tipo": vis.TIPO_LEDGER_ESPERA,
            "accion": vis.ACCION_RETIRAR_ESPERA if d["retirar"] else vis.ACCION_ESPERA,
            "actor": actor, "confirmado_por": ctx.confirmado_por,
            "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
            "documento": {"archivo": d["archivo"], "numero_guia": d["guia"], "numero_transporte": d["transporte"]},
            "campo": "numero_transporte", "motivo": d["motivo"], "referencia": str(p.get("referencia", "")),
        })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    incidencia = ""
    if not d["retirar"]:
        registrada = AlmacenIncidenciasDocumentales(ctx.archivos["incidencias"]).registrar(
            contexto=d["cliente"], numero_guia=d["guia"], numero_transporte=d["transporte"], campo="numero_transporte",
            valor_documental=VALOR_DOCUMENTAL_CAMPO_AUSENTE, valor_canonico=VALOR_CANONICO_CAMPO_REQUERIDO,
            tipo_incidencia=TIPO_TRANSPORTE_AUSENTE_DOCUMENTAL, evidencia=("DECLARADO_POR_OPERADOR_CONTRA_ORIGINAL",),
            fecha=ctx.reloj(), fuente_resolucion="DECISION_HUMANA_B1", actor=ctx.confirmado_por or actor,
            decision_id=f"ACCION_OPERACIONAL:{ctx.token}")
        incidencia = registrada.incidencia_id
    vis.reconciliar_bandeja(raiz_atlas=ctx.raiz, reloj=ctx.reloj)
    return {"despues": {"espera_informacion_externa": not d["retirar"],
                        **({"incidencia_id": incidencia} if incidencia else {})},
            "guias_revalidar": [], "omitir_convergencia_mobile": True, "regenerar_reporte": False}


def _aplicar_documento_identificar_sin_lectura(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core import documentos_sin_lectura as dsl
    if ctx.puede_escribir is not None and not ctx.puede_escribir():
        raise ErrorAccionOperacional("ESCRITOR_PERDIDO", "se perdió el escritor global: no se escribió nada")
    d = plan.datos
    try:
        dsl.aplicar_en_dataset(ctx.archivos["dataset"], archivo=d["archivo"], fila_base=d["fila"],
                               valores=d["valores"], modo=d["modo"], folio=d["folio"])
    except dsl.ErrorDocumentoSinLectura as error:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", str(error)) from error
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        ledger.setdefault("aplicaciones", []).append({
            "decision_id": f"ACCION_OPERACIONAL:{ctx.token}", "tipo": TIPO_LEDGER_CORRECCION,
            "accion": f"{d['modo']}_DOCUMENTO_SIN_LECTURA", "actor": actor, "confirmado_por": ctx.confirmado_por,
            "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
            "documento": {"archivo": d["archivo"], "numero_guia": d["folio"] if d["modo"] == dsl.MODO_IDENTIFICAR else "",
                          "numero_transporte": str(d["fila"].get("numero_transporte", ""))},
            "campo": "numero_guia" if d["modo"] == dsl.MODO_IDENTIFICAR else "estado_procesamiento",
            "valor_documental": "", "valor_corregido": d["folio"] if d["modo"] == dsl.MODO_IDENTIFICAR else dsl.ESTADO_SUPERADO,
            "superado_por": d["vigente"], "referencia": str(p.get("referencia", "")),
        })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    dsl.reconciliar_decisiones(raiz_atlas=ctx.raiz, reloj=ctx.reloj)
    return {"despues": {"modo": d["modo"], **d["valores"]}, "guias_revalidar": [],
            "omitir_convergencia_mobile": True, "regenerar_reporte": True}


def _tarjetas_a_trasladar(pendientes: list[dict], decisiones: list[dict], *, archivo: str,
                          nuevo: str) -> list[dict[str, str]]:
    from atlas_core.decisiones_pendientes import _decision_id
    if any(not str((d.get("documento") or {}).get("archivo", "")).strip() for d in pendientes):
        raise ErrorAccionOperacional(
            "ENTIDAD_AMBIGUA",
            "hay tarjetas pendientes con folio ausente en este transporte sin archivo; "
            "no se puede asegurar a qué documento pertenecen")
    existentes = {str(d.get("decision_id", "")) for d in decisiones}
    trasladar = []
    # Las que citan OTRO archivo son de otro documento: quedan intactas.
    for d in (d for d in pendientes if str((d.get("documento") or {}).get("archivo", "")) == archivo):
        documento = {**(d.get("documento") or {}), "numero_guia": nuevo}
        id_nuevo = _decision_id(tipo=str(d.get("tipo", "")), documento=documento, campo=str(d.get("campo", "")),
                                valor_documental=str(d.get("valor_documental", "")),
                                evidencias=[dict(e) for e in d.get("evidencias") or []])
        if id_nuevo in existentes:
            raise ErrorAccionOperacional(
                "PRECONDICION_FALLIDA", f"ya existe una tarjeta {d.get('tipo')} para el folio {nuevo}")
        trasladar.append({"decision_id": str(d.get("decision_id", "")), "decision_id_nuevo": id_nuevo,
                          "tipo": str(d.get("tipo", ""))})
    return trasladar


def _trasladar_tarjetas_a_folio(ctx: _Contexto, tarjetas: list[dict[str, str]], *, archivo: str, nuevo: str) -> None:
    """Re-referencia (nunca cierra ni crea) las tarjetas del plan. Exige que
    cada una siga en la bandeja; si no, falla y la capa restaura."""
    from atlas_core.decisiones_pendientes import NOMBRE_LOCK_DECISIONES_PENDIENTES
    por_id = {t["decision_id"]: t for t in tarjetas}
    with bloqueo_sesion(ctx.actual, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        contenido = _leer_json(ctx.archivos["bandeja"], {})
        clave = "decisiones" if isinstance(contenido.get("decisiones"), list) else "decisions"
        vistas = set()
        for decision in contenido.get(clave) or []:
            traslado = por_id.get(str(decision.get("decision_id", ""))) if isinstance(decision, dict) else None
            if traslado is None:
                continue
            if str((decision.get("documento") or {}).get("archivo", "")) != archivo:
                raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "una tarjeta cambió de documento desde el preview")
            decision["documento"] = {**decision["documento"], "numero_guia": nuevo}
            decision["decision_id"] = traslado["decision_id_nuevo"]
            vistas.add(traslado["decision_id"])
        if vistas != set(por_id):
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "una tarjeta pendiente ya no está en la bandeja")
        escribir_json_atomico(ctx.archivos["bandeja"], contenido)


def _aplicar_documento_corregir_numero_guia(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.reprocesamiento_reparador import reparar_documento_focal_con_valores_conocidos

    nuevo = str(plan.datos["guia_nueva"])
    resultado = reparar_documento_focal_con_valores_conocidos(
        raiz_atlas=ctx.raiz, archivo=str(plan.datos["archivo"]), valores={"numero_guia": nuevo}, dry_run=False,
        reconciliar=False, tipos_ledger_superables=frozenset({TIPO_LEDGER_CORRECCION}),
        superar_resoluciones_automaticas=True, numero_guia=str(plan.datos["guia"]),
        campos_adicionales_permitidos=frozenset({"numero_guia"}),
        conservar_estado_operacional=True,
    )
    cambios = resultado.get("cambios", [])
    if ([(c["campo"], c["antes"], c["despues"]) for c in cambios]
            != [("numero_guia", str(plan.datos["guia"]), nuevo)] or str(resultado.get("archivo")) != plan.datos["archivo"]):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el reparador no aplicó exactamente el folio del preview")
    with bloqueo_sesion(ctx.actual, "aplicar_decision_obra"):
        ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"schema_version": 1, "aplicaciones": []})
        ledger.setdefault("aplicaciones", []).append({
            "decision_id": f"ACCION_OPERACIONAL:{ctx.token}", "tipo": TIPO_LEDGER_CORRECCION,
            "accion": "CORREGIR_NUMERO_GUIA", "actor": actor, "confirmado_por": ctx.confirmado_por,
            "fecha": ctx.reloj().astimezone(timezone.utc).isoformat(),
            "documento": {"archivo": plan.datos["archivo"], "numero_guia": nuevo,
                          "numero_transporte": plan.datos["transporte"]},
            "campo": "numero_guia", "valor_documental": plan.datos["guia"], "valor_corregido": nuevo,
            "referencia": str(p.get("referencia", "")),
        })
        escribir_json_atomico(ctx.archivos["ledger_decisiones"], ledger)
    tarjetas = plan.datos.get("tarjetas") or []
    if tarjetas:
        _trasladar_tarjetas_a_folio(ctx, tarjetas, archivo=str(plan.datos["archivo"]), nuevo=nuevo)
    return {"despues": {"numero_guia": nuevo,
                        **({"tarjetas_trasladadas": tarjetas} if tarjetas else {})},
            "guias_revalidar": [], "omitir_convergencia_mobile": True, "regenerar_reporte": True}


# =============================================================== DECISIONES


_ACCIONES_DECISION = (
    "REGISTRAR", "NO_REGISTRAR", "CONFIRMAR", "NO_CONFIRMAR", "CONFIRMAR_PLANTA", "SELECCIONAR_OTRA_PLANTA",
    "NO_PUEDO_DETERMINAR", "USAR_PATENTE_EXISTENTE", "SELECCIONAR_OTRA_PATENTE", "CONFIRMAR_ALIAS", "RECHAZAR",
    "REGISTRAR_DIRECCION", "REGISTRAR_CLIENTE_MANUAL",
)
_EXTRAS_DECISION = (
    "tipo_vehiculo", "planta_id_elegida", "patente_elegida", "motivo_rechazo", "direccion_manual", "comuna_manual",
    "razon_social_manual", "rut_manual", "nombre_obra_manual", "cliente_correccion_manual", "rut_chofer_elegido",
)


def _consultar_decisiones(ctx: _Contexto, p: dict) -> object:
    guia = str(p.get("numero_guia", ""))
    decisiones = [d for d in ctx.decisiones()
                  if not guia or str((d.get("documento") or {}).get("numero_guia", "")) == guia]
    resultado = {"decisiones": [
        {"decision_id": d.get("decision_id"), "tipo": d.get("tipo"), "campo": d.get("campo"),
         "valor_documental": d.get("valor_documental"), "documento": d.get("documento"),
         "acciones_permitidas": d.get("acciones_permitidas"),
         **({k: d.get(k) for k in ("motivos", "contexto", "candidatos", "evidencias")} if guia else {})}
        for d in (decisiones if guia else decisiones[:200])], "total": len(decisiones)}
    if guia:
        resultado["numero_guia"] = guia
        resultado["documentos"] = [
            {k: fila.get(k, "") for k in ("numero_guia", "cliente", "obra_destino", "despachar_a_crudo", "direccion_entrega")}
            for fila in ctx.filas() if str(fila.get("numero_guia", "")) == guia]
        for decision in resultado["decisiones"]:
            nombre = (decision.get("contexto") or {}).get("obra_canonica")
            decision["obras_vinculadas"] = (
                _consultar_obras(ctx, {"nombre": nombre})["obras"]
                if nombre and ctx.archivos["obras_destinos"].is_file() else [])
    return resultado


def _plan_decision(ctx: _Contexto, p: dict) -> Plan:
    decision_id = str(p["decision_id"])
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {})
    aplicada = next((a for a in ledger.get("aplicaciones", []) or [] if a.get("decision_id") == decision_id), None)
    decision = next((d for d in ctx.decisiones() if d.get("decision_id") == decision_id), None)
    if aplicada is None and decision is None:
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "la decisión no está pendiente")
    accion = str(p["accion_decision"])
    if decision is not None and aplicada is None and accion not in (decision.get("acciones_permitidas") or []):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "la acción no está permitida para esta decisión")
    base = decision or {}
    return Plan(
        entidad={"tipo": "DECISION", "id": decision_id, "tipo_decision": base.get("tipo") or (aplicada or {}).get("tipo"),
                 "documento": base.get("documento") or (aplicada or {}).get("documento")},
        valor_actual={"estado": "APLICADA" if aplicada else "PENDIENTE", "valor_documental": base.get("valor_documental"),
                      "candidatos": base.get("candidatos")},
        valor_propuesto={"accion": accion, **{k: p[k] for k in _EXTRAS_DECISION if k in p}},
        estado_base={"decision": decision, "aplicada": bool(aplicada)}, sin_cambios=aplicada is not None,
        afectados={"guias": [str((base.get("documento") or {}).get("numero_guia", ""))]},
        consecuencias=["Se aplica por `aplicar_decision_obra` (misma vía que Revisión de Atlas), con su propio"
                       " respaldo transaccional y plan de impacto."],
        revalidaciones=["PLAN_DE_IMPACTO_APLICAR_DECISION"],
        archivos=("choferes", "vehiculos", "clientes", "obras_destinos", "destinos_maestros",
                  "dataset", "bandeja", "ledger_decisiones"),
    )


def _aplicar_decision(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.aplicacion_decisiones import ErrorAplicacionDecision, aplicar_decision_obra
    argumentos = dict(raiz_atlas=ctx.raiz, decision_id=str(p["decision_id"]), accion=str(p["accion_decision"]),
                      actor=actor, proveedor_rutas=ctx.proveedor_rutas,
                      proveedor_rutas_fallback=ctx.proveedor_rutas_fallback,
                      **{k: p[k] for k in _EXTRAS_DECISION if k in p})
    try:
        resultado = aplicar_decision_obra(**argumentos)
    except ErrorAplicacionDecision as error:
        raise ErrorAccionOperacional("SERVICIO_RECHAZO", str(error)) from error
    return {"despues": {"estado": "APLICADA", "accion": p["accion_decision"]}, "servicio": resultado}


# =============================================================== VIAJE FÍSICO


def _plan_viaje_agrupar(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.agrupacion_viajes import agrupaciones_activas, evaluar_agrupacion, identificador_agrupacion
    guias = [str(g) for g in p["guias"]]
    if not 2 <= len(set(guias)) <= 10 or any(not re.fullmatch(r"\d{3,12}", g) for g in guias):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "guias: entre 2 y 10 números de guía distintos")
    filas = ctx.filas()
    agrupaciones = agrupaciones_activas(ctx.actual)
    eventos = _leer_json(ctx.actual / "eventos_operacionales.json", {}).get("eventos") or []
    evaluacion = evaluar_agrupacion(guias=guias, filas=filas, agrupaciones=agrupaciones, eventos=eventos)
    if evaluacion.motivo_rechazo:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", evaluacion.motivo_rechazo)
    transportes = evaluacion.transportes
    todas_las_guias = sorted({d["numero_guia"] for docs in evaluacion.documentos.values() for d in docs})
    relevantes = [a for a in agrupaciones if set(a.get("transportes") or []) & set(transportes)]
    pendientes = {str((d.get("documento") or {}).get("numero_guia", "")).strip() for d in ctx.decisiones()
                  if d.get("estado", "PENDIENTE") == "PENDIENTE"}
    resultado = _simular_viaje_agrupado(filas, transportes, pendientes) if not evaluacion.ya_agrupadas else {}
    return Plan(
        entidad={"tipo": "VIAJE_FISICO", "id": identificador_agrupacion(transportes), "transportes": transportes,
                 "guias": evaluacion.guias},
        valor_actual={"viajes": [{"numero_transporte": t, "guias": [d["numero_guia"] for d in docs],
                                  "planta_horas": sorted({f"{d['planta_origen_nombre']} {d['hora_entrada_aza']}-"
                                                          f"{d['hora_salida_aza']}".strip() for d in docs})}
                                 for t, docs in evaluacion.documentos.items()]},
        valor_propuesto={"viaje_unico": {"numero_transporte_principal": evaluacion.principal,
                                         "transportes_aza": transportes, "guias": todas_las_guias,
                                         **resultado}},
        estado_base={"filas": [f for f in filas if str(f.get("numero_transporte", "")).strip() in set(transportes)],
                     "agrupaciones": relevantes},
        sin_cambios=evaluacion.ya_agrupadas,
        afectados=_afectados_por_guias(ctx, set(todas_las_guias)),
        consecuencias=[
            f"{len(transportes)} transportes AZA pasan a ser UN viaje Atlas (principal {evaluacion.principal}); "
            "cada guía conserva su número de transporte y sus datos documentales.",
            "Cada guía conserva su transporte, planta, material y peso; cada entrega conserva su destino y su "
            "propia ruta (nunca la del transporte principal). Ver cargas y entregas resultantes.",
        ],
        revalidaciones=["REGENERAR_REPORTE_VIAJES", "RECONCILIAR_BANDEJA", "MANTENIMIENTO_FOCAL_GUIAS"],
        archivos=("agrupaciones_viaje", "bandeja"),
        datos={"transportes": transportes, "guias": todas_las_guias},
    )


def _simular_viaje_agrupado(filas: list[dict[str, str]], transportes: list[str], pendientes: set[str]) -> dict:
    """Resultado EXACTO que publicará el reporte tras agrupar: el mismo
    `agrupar_viajes` sobre las filas involucradas, en memoria (no escribe)."""
    from atlas_core.gestor_viajes import agrupar_viajes
    involucradas = [f for f in filas if str(f.get("numero_transporte", "")).strip() in set(transportes)]
    viajes, _ = agrupar_viajes(involucradas, guias_revision_humana=pendientes - {""},
                               agrupaciones_transporte={t: transportes[0] for t in transportes})
    if len(viajes) != 1:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "la simulación no produjo un único viaje")
    return _detalle_viaje(viajes[0], transportes)


def _detalle_viaje(viaje, transportes: list[str]) -> dict:
    """Cargas por transporte AZA, entregas con su ruta, peso total y estado
    de un viaje simulado con `agrupar_viajes` (lo mismo que publicará el
    reporte)."""
    cargas = []
    for transporte in transportes:
        docs = [d for d in viaje.documentos if d.evidencia.get("numero_transporte", "").strip() == transporte]
        cargas.append({
            "numero_transporte": transporte,
            "plantas": sorted({d.planta_origen_nombre for d in docs if d.planta_origen_nombre}),
            "horas_planta": sorted({f"{d.hora_entrada_aza}-{d.hora_salida_aza}" for d in docs
                                    if d.hora_entrada_aza or d.hora_salida_aza}),
            "guias": [{"numero_guia": d.numero_guia, "peso_kg": d.peso_kg,
                       "material": d.descripcion_material} for d in docs],
        })
    entregas = [{"guias": list(e.get("numeros_guia") or []), "destino": e.get("destino_operacional", ""),
                 "localidad": e.get("localidad_entrega", ""), "distancia_km": e.get("distancia_km", ""),
                 "estado_ruta": e.get("estado_ruta", "")} for e in viaje.entregas]
    return {"cargas": cargas, "entregas": entregas, "peso_total_kg": viaje.peso_total_viaje_kg,
            "estado_resultante": viaje.estado.value, "motivos_revision": [m.value for m in viaje.motivos_revision]}


def _aplicar_viaje_agrupar(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.agrupacion_viajes import registrar_agrupacion
    agrupacion, _creada = registrar_agrupacion(
        ctx.actual, transportes=plan.datos["transportes"], guias=plan.datos["guias"], actor=actor,
        confirmado_por=ctx.confirmado_por or actor, fuente=f"ACCION_OPERACIONAL:{ctx.token}", referencia=str(p.get("referencia", "")),
        reloj=ctx.reloj,
    )
    return {"despues": {"agrupacion_id": agrupacion["agrupacion_id"], "transportes_aza": agrupacion["transportes"],
                        "numero_transporte_principal": agrupacion["transporte_principal"]},
            "reconciliar": True, "guias_revalidar": list(plan.datos["guias"]), "regenerar_reporte": True}


# =============================================================== SEPARACIÓN DE VIAJE
#
# Saca transportes AZA COMPLETOS de un viaje agrupado por un humano (ver
# `agrupacion_viajes.evaluar_separacion`). La vista previa muestra el viaje
# original y los viajes resultantes simulados con el mismo `agrupar_viajes`
# del reporte (cargas, entregas, rutas, pesos, estado). Nada que cuelgue del
# viaje se mueve ni se inventa: eventos (estadías, observaciones,
# adicionales), revisiones "sin incidencia" y pesos confirmados quedan donde
# están; si un evento quedaría repartido entre dos viajes o colgado de un
# transporte que ya no es la clave de su viaje, la separación se bloquea.


def _registro_eventos_estricto(ctx: _Contexto) -> dict:
    registro = _leer_json(ctx.archivos["eventos_operacionales"], {"eventos": [], "revisiones_incidencias": []})
    if (not isinstance(registro, dict) or not isinstance(registro.get("eventos"), list)
            or any(not isinstance(e, dict) for e in registro["eventos"])
            or not isinstance(registro.get("revisiones_incidencias", []), list)):
        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "el registro de eventos operacionales es inválido")
    return registro


def _registro_agrupaciones_estricto(ctx: _Contexto) -> list[dict]:
    registro = _leer_json(ctx.archivos["agrupaciones_viaje"], {"schema_version": 1, "agrupaciones": []})
    if (not isinstance(registro, dict) or registro.get("schema_version") != 1
            or not isinstance(registro.get("agrupaciones"), list)
            or any(not isinstance(a, dict) for a in registro["agrupaciones"])
            or any(a.get("estado") == "ACTIVA" and not isinstance(a.get("transportes"), list)
                   for a in registro["agrupaciones"])):
        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "el registro de agrupaciones es inválido")
    return registro["agrupaciones"]


def _viajes_simulados(ctx: _Contexto, filas: list[dict[str, str]], grupos: list[list[str]]) -> list[dict]:
    """Un viaje simulado por grupo de transportes (principal = el menor),
    con la bandeja vigente y los pesos confirmados del ledger, exactamente
    como los publicará el reporte."""
    from atlas_core.agrupacion_viajes import _clave as clave_transporte
    from atlas_core.gestor_viajes import agrupar_viajes, pesos_viaje_confirmados_por_ledger
    pendientes = {str((d.get("documento") or {}).get("numero_guia", "")).strip() for d in ctx.decisiones()
                  if d.get("estado", "PENDIENTE") == "PENDIENTE"} - {""}
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
    pesos = pesos_viaje_confirmados_por_ledger(ledger if isinstance(ledger, dict) else {})
    salida = []
    for grupo in grupos:
        claves = [clave_transporte(t) for t in grupo]
        involucradas = [f for f in filas if clave_transporte(f.get("numero_transporte")) in set(claves)]
        viajes, _ = agrupar_viajes(
            involucradas, guias_revision_humana=pendientes,
            agrupaciones_transporte={t: claves[0] for t in claves} if len(claves) > 1 else None,
            pesos_viaje_confirmados={t: p for t, p in pesos.items() if clave_transporte(t) in set(claves)})
        if len(viajes) != 1:
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "la simulación no produjo un único viaje por grupo")
        viaje = viajes[0]
        salida.append({"viaje_id": viaje.viaje_id, "numero_transporte": viaje.numero_transporte,
                       "transportes_aza": list(viaje.transportes_aza) or [viaje.numero_transporte],
                       "guias": list(viaje.numeros_guia),
                       **_detalle_viaje(viaje, claves)})
    return salida


def _dependencias_viaje(ctx: _Contexto, transportes: list[str], grupos: list[list[str]],
                        guias_por_transporte: Mapping[str, list[str]]) -> dict:
    """Eventos, revisiones de incidencias y pesos confirmados de los
    transportes del viaje, frente a los viajes resultantes `grupos`.
    Devuelve {'conservados', 'bloqueos', 'avisos', 'base'}."""
    from atlas_core.agrupacion_viajes import _clave as clave_transporte
    from atlas_core.gestor_viajes import pesos_viaje_confirmados_por_ledger
    claves = {clave_transporte(t) for t in transportes}
    grupo_de_guia = {g: i for i, grupo in enumerate(grupos) for t in grupo for g in guias_por_transporte.get(t, [])}
    principal_de_grupo = [grupo[0] for grupo in grupos]
    registro = _registro_eventos_estricto(ctx)
    conservados, bloqueos, avisos = [], [], []
    eventos = [e for e in registro["eventos"] if clave_transporte(e.get("numero_transporte")) in claves]
    for evento in eventos:
        if evento.get("estado", "ACTIVO") != "ACTIVO":
            continue
        tipo = str(evento.get("tipo_evento") or "evento").replace("_", " ").lower()
        transporte = clave_transporte(evento.get("numero_transporte"))
        nota = " ".join(str(evento.get("nota") or "").split())[:80]
        etiqueta = f"marca «{tipo}» del transporte {transporte}" + (f" («{nota}»)" if nota else "")
        numeros = evento.get("numeros_guia")
        guias_evento = {str(n).strip() for n in numeros} - {""} if isinstance(numeros, list) else set()
        if evento.get("vinculo_completo") is False or not guias_evento:
            bloqueos.append(f"La {etiqueta} no está vinculada a guías concretas; no se puede saber a qué viaje "
                            "resultante pertenece.")
            continue
        destinos = {grupo_de_guia.get(g) for g in guias_evento}
        if None in destinos:
            bloqueos.append(f"La {etiqueta} cita guías que no son de este viaje; revísela antes de separar.")
            continue
        if len(destinos) > 1:
            bloqueos.append(f"La {etiqueta} corresponde a guías ({', '.join(sorted(guias_evento))}) que quedarían "
                            "en viajes distintos; no se puede decidir a cuál pertenece.")
            continue
        destino = destinos.pop()
        if transporte != principal_de_grupo[destino]:
            bloqueos.append(f"La {etiqueta} quedaría en el viaje del transporte {principal_de_grupo[destino]}, pero "
                            f"está registrada con el transporte {transporte}; requiere reasignarla antes de separar.")
            continue
        conservados.append({"tipo_evento": evento.get("tipo_evento"), "numero_transporte": transporte,
                            "guias": sorted(guias_evento), "nota": nota})
    revisiones = [r for r in registro.get("revisiones_incidencias") or []
                  if isinstance(r, dict) and clave_transporte(r.get("numero_transporte")) in claves]
    for revision in revisiones:
        transporte = clave_transporte(revision.get("numero_transporte"))
        sin_revision = [principal_de_grupo[i] for i, grupo in enumerate(grupos) if transporte not in grupo]
        if sin_revision:
            avisos.append(f"La revisión «sin incidencia» se conserva en el viaje del transporte {transporte}; "
                          f"el viaje de {', '.join(sin_revision)} quedará como no revisado.")
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
    pesos = {t: p for t, p in pesos_viaje_confirmados_por_ledger(ledger if isinstance(ledger, dict) else {}).items()
             if clave_transporte(t) in claves}
    for transporte, peso in sorted(pesos.items()):
        avisos.append(f"El peso total confirmado ({peso} kg, transporte {transporte}) queda en el registro; sólo "
                      "se aplica si el viaje resultante conserva ese total, si no se vuelve a evaluar.")
    return {"conservados": conservados, "bloqueos": bloqueos, "avisos": avisos,
            "base": {"eventos": eventos, "revisiones": revisiones, "pesos": pesos}}


def _plan_viaje_separar(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.agrupacion_viajes import evaluar_separacion
    from atlas_core.aislamiento_empresas import empresa_de_raiz, empresa_proceso
    empresa = empresa_de_raiz(ctx.raiz)
    if empresa != empresa_proceso():
        raise ErrorAccionOperacional("EMPRESA_INCOMPATIBLE", "la empresa de la raíz no corresponde al proceso")
    guias = [str(g) for g in p["guias"]]
    guia_viaje = str(p.get("guia_viaje") or "").strip()
    if not 1 <= len(set(guias)) <= 10 or any(not re.fullmatch(r"\d{3,12}", g) for g in guias):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "guias: entre 1 y 10 números de guía distintos")
    filas = ctx.filas()
    agrupaciones = [a for a in _registro_agrupaciones_estricto(ctx) if a.get("estado") == "ACTIVA"]
    evaluacion = evaluar_separacion(guias=guias, filas=filas, agrupaciones=agrupaciones, guia_viaje=guia_viaje)
    if evaluacion.motivo_rechazo:
        raise ErrorAccionOperacional(evaluacion.codigo, evaluacion.motivo_rechazo)
    if evaluacion.ya_separadas:
        viajes = _viajes_simulados(ctx, filas, [[t] for t in evaluacion.transportes_separados])
        return Plan(entidad={"tipo": "VIAJE_FISICO", "empresa": empresa, "guias": evaluacion.guias,
                             "transportes": evaluacion.transportes_separados},
                    valor_actual={"viajes": viajes}, valor_propuesto={"viajes": viajes},
                    estado_base={"transportes": evaluacion.transportes_separados}, sin_cambios=True)
    agrupacion = evaluacion.agrupacion
    transportes = sorted(evaluacion.guias_por_transporte)
    grupos = evaluacion.grupos_resultantes
    todas = sorted({g for gs in evaluacion.guias_por_transporte.values() for g in gs})
    original = _viajes_simulados(ctx, filas, [transportes])[0]
    resultantes = _viajes_simulados(ctx, filas, grupos)
    if sorted(g for v in resultantes for g in v["guias"]) != todas or sorted(original["guias"]) != todas:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA",
                                     "la simulación no conserva exactamente las guías del viaje; no se separa")
    dependencias = _dependencias_viaje(ctx, transportes, grupos, evaluacion.guias_por_transporte)
    if dependencias["bloqueos"]:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "No se puede separar sin perder o reasignar datos del "
                                     "viaje: " + " ".join(dependencias["bloqueos"]))
    restantes = evaluacion.transportes_restantes
    guias_restantes = sorted({g for t in restantes for g in evaluacion.guias_por_transporte[t]})
    return Plan(
        entidad={"tipo": "VIAJE_FISICO", "id": agrupacion.get("agrupacion_id"), "empresa": empresa,
                 "viaje_id": original["viaje_id"], "numero_transporte": original["numero_transporte"],
                 "transportes": transportes, "guias": evaluacion.guias},
        valor_actual={"viaje": original},
        valor_propuesto={"viajes": resultantes, "transportes_separados": evaluacion.transportes_separados,
                         "eventos_conservados": dependencias["conservados"], "avisos": dependencias["avisos"]},
        estado_base={"agrupacion": agrupacion, "dependencias": dependencias["base"],
                     "filas": [f for f in filas if str(f.get("numero_transporte", "")).strip() in set(transportes)]},
        afectados=_afectados_por_guias(ctx, set(todas)),
        consecuencias=[
            f"El viaje Atlas del transporte {original['numero_transporte']} ({' + '.join(transportes)}) pasa a ser "
            f"{len(resultantes)} viajes; los transportes AZA no se dividen y cada guía conserva todos sus datos.",
            "Se recalculan entregas, rutas, pesos e indicadores de los viajes resultantes en el reporte.",
            "La agrupación anterior queda registrada como SEPARADA (con quién y cuándo); se puede revertir.",
            *dependencias["avisos"],
        ],
        revalidaciones=["REGENERAR_REPORTE_VIAJES", "RECONCILIAR_BANDEJA", "MANTENIMIENTO_FOCAL_GUIAS"],
        archivos=("agrupaciones_viaje", "bandeja"),
        datos={"agrupacion_id": agrupacion.get("agrupacion_id"), "transportes": transportes,
               "transportes_separados": evaluacion.transportes_separados, "guias_restantes": guias_restantes,
               "guias": todas},
    )


def _aplicar_viaje_separar(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.agrupacion_viajes import separar_agrupacion
    try:
        original, derivada = separar_agrupacion(
            ctx.actual, agrupacion_id=str(plan.datos["agrupacion_id"]), transportes_esperados=plan.datos["transportes"],
            transportes_separados=plan.datos["transportes_separados"], guias_restantes=plan.datos["guias_restantes"],
            actor=actor, confirmado_por=ctx.confirmado_por or actor, fuente=f"ACCION_OPERACIONAL:{ctx.token}",
            referencia=str(p.get("referencia", "")), reloj=ctx.reloj)
    except ValueError as error:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", str(error)) from error
    return {"despues": {"agrupacion_separada": original["agrupacion_id"],
                        "transportes_separados": original["separacion"]["transportes_separados"],
                        "agrupacion_derivada": derivada["agrupacion_id"] if derivada else None,
                        "viajes": [v["transportes_aza"] for v in plan.valor_propuesto["viajes"]]},
            "reconciliar": True, "guias_revalidar": list(plan.datos["guias"]), "regenerar_reporte": True}


def _plan_viaje_revertir_separacion(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.agrupacion_viajes import (
        _clave as clave_transporte, evaluar_agrupacion, ultima_separacion_reversible,
    )
    from atlas_core.aislamiento_empresas import empresa_de_raiz, empresa_proceso
    empresa = empresa_de_raiz(ctx.raiz)
    if empresa != empresa_proceso():
        raise ErrorAccionOperacional("EMPRESA_INCOMPATIBLE", "la empresa de la raíz no corresponde al proceso")
    guia = str(p["numero_guia"]).strip()
    filas = ctx.filas()
    propias = [f for f in filas if str(f.get("numero_guia", "")).strip() == guia]
    if len(propias) != 1:
        raise ErrorAccionOperacional("ENTIDAD_AMBIGUA" if propias else "ENTIDAD_NO_ENCONTRADA",
                                     f"la guía {guia} debe existir en un único documento")
    agrupaciones = _registro_agrupaciones_estricto(ctx)
    original = ultima_separacion_reversible(ctx.actual, clave_transporte(propias[0].get("numero_transporte")))
    if original is None:
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA",
                                     f"La guía {guia} no tiene una separación de viaje que se pueda revertir.")
    separacion = original["separacion"]
    transportes = sorted({clave_transporte(t) for t in original.get("transportes") or []})
    derivada_id = separacion.get("agrupacion_derivada")
    otras = [a for a in agrupaciones if a.get("estado") == "ACTIVA" and a.get("agrupacion_id") != derivada_id]
    representantes = []
    for t in transportes:
        del_transporte = sorted(str(f.get("numero_guia", "")).strip() for f in filas
                                if clave_transporte(f.get("numero_transporte")) == t)
        if not del_transporte or not all(del_transporte):
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", f"el transporte {t} no tiene guías identificables")
        representantes.append(del_transporte[0])
    eventos = _registro_eventos_estricto(ctx)["eventos"]
    evaluacion = evaluar_agrupacion(guias=representantes, filas=filas, agrupaciones=otras, eventos=eventos)
    if evaluacion.motivo_rechazo:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "No se puede volver a unir el viaje: "
                                     + evaluacion.motivo_rechazo)
    restantes = list(separacion.get("transportes_restantes") or [])
    actuales = [[t] for t in separacion.get("transportes_separados") or []]
    actuales = sorted(actuales + ([restantes] if len(restantes) > 1 else [[t] for t in restantes]),
                      key=lambda g: g[0])
    viajes_actuales = _viajes_simulados(ctx, filas, actuales)
    restaurado = _viajes_simulados(ctx, filas, [transportes])[0]
    todas = sorted(restaurado["guias"])
    return Plan(
        entidad={"tipo": "VIAJE_FISICO", "id": original["agrupacion_id"], "empresa": empresa,
                 "transportes": transportes, "guias": [guia]},
        valor_actual={"viajes": viajes_actuales},
        valor_propuesto={"viaje": restaurado, "separacion_revertida": separacion.get("fecha")},
        estado_base={"agrupaciones": [a for a in agrupaciones if a.get("agrupacion_id") in
                                      {original["agrupacion_id"], derivada_id}],
                     "eventos": [e for e in eventos
                                 if clave_transporte(e.get("numero_transporte")) in set(transportes)],
                     "filas": [f for f in filas if clave_transporte(f.get("numero_transporte")) in set(transportes)]},
        afectados=_afectados_por_guias(ctx, set(todas)),
        consecuencias=[
            f"Se revierte la separación del {str(separacion.get('fecha', ''))[:10]}: los transportes "
            f"{' + '.join(transportes)} vuelven a ser UN viaje Atlas (principal {transportes[0]}).",
            "Se recalculan entregas, rutas, pesos e indicadores en el reporte; el registro conserva la historia.",
        ],
        revalidaciones=["REGENERAR_REPORTE_VIAJES", "RECONCILIAR_BANDEJA", "MANTENIMIENTO_FOCAL_GUIAS"],
        archivos=("agrupaciones_viaje", "bandeja"),
        datos={"agrupacion_id": original["agrupacion_id"], "fecha_separacion": separacion.get("fecha"),
               "guias": todas},
    )


def _aplicar_viaje_revertir_separacion(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.agrupacion_viajes import revertir_separacion
    try:
        agrupacion = revertir_separacion(
            ctx.actual, agrupacion_id=str(plan.datos["agrupacion_id"]),
            fecha_separacion=str(plan.datos["fecha_separacion"]), actor=actor,
            confirmado_por=ctx.confirmado_por or actor, fuente=f"ACCION_OPERACIONAL:{ctx.token}",
            referencia=str(p.get("referencia", "")), reloj=ctx.reloj)
    except ValueError as error:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", str(error)) from error
    return {"despues": {"agrupacion_id": agrupacion["agrupacion_id"], "transportes_aza": agrupacion["transportes"],
                        "estado": agrupacion["estado"]},
            "reconciliar": True, "guias_revalidar": list(plan.datos["guias"]), "regenerar_reporte": True}


# =============================================================== OBSERVACIÓN DE VIAJE

# Observación libre de un viaje, como hecho canónico del Motor (una por
# transporte; su nota acumula líneas). Sin tag de Desktop: Desktop la ANEXA
# a la nota visible, nunca reemplaza la nota manual ni la de otro evento.
TIPO_EVENTO_OBSERVACION = "OBSERVACION_OPERACIONAL"


def _clave_texto(texto: object) -> str:
    return " ".join(str(texto or "").upper().split())


def _observacion_contiene(nota: object, texto: str) -> bool:
    clave = _clave_texto(texto)
    return any(_clave_texto(linea) == clave for linea in str(nota or "").splitlines())


def _eventos_por_transporte(ctx: _Contexto, transportes: set[str]) -> list[dict]:
    return [e for e in _leer_json(ctx.archivos["eventos_operacionales"], {}).get("eventos") or []
            if isinstance(e, dict) and str(e.get("numero_transporte", "")).strip() in transportes]



def _adicional_ya_registrado(texto: str, eventos: list[dict], transporte: str) -> bool:
    """Detecta equivalencia de montos solo para la orden canonica de adicional.
    Con motivo libre, el mismo importe con el mismo motivo es duplicado; con
    otro motivo (o uno solo de los dos con motivo) no se adivina: se pide
    revisar."""
    from atlas_core.consulta_adicionales import _MONTO, _monto, _normalizar, _sin_motivo_canonico
    propuesta_completa = _normalizar(texto).strip()
    propuesta = re.fullmatch(r"ESTE VIAJE TIENE ADICIONAL DE (" + _MONTO + r")", _sin_motivo_canonico(propuesta_completa))
    if not propuesta:
        return False
    importe = _monto(propuesta.group(1))
    con_motivo = propuesta.group(0) != propuesta_completa
    for evento in eventos:
        if evento.get("estado") != "ACTIVO" or str(evento.get("numero_transporte", "")).strip() != transporte:
            continue
        for linea in str(evento.get("nota") or "").splitlines():
            completa = _normalizar(linea).strip()
            nota = _sin_motivo_canonico(completa)
            if not re.search(r"\bADICIONAL(?:ES)?\b", nota):
                continue
            if re.search(r"\b(?:POR|CADA)\s+(?:GUIA|DOCUMENTO|FOTO)\b|\b(?:SIN|NO(?:\s+\w+){0,4})\s+ADICIONAL", nota):
                raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "Observacion de adicional ambigua; revise antes de agregar.")
            encontrados = re.findall(r"\bADICIONAL\s+(?:DE|POR|ES DE)\s*(" + _MONTO + r")", nota)
            if len(encontrados) != 1 or len(re.findall(r"\bADICIONAL(?:ES)?\b", nota)) != 1:
                raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "No se puede verificar el adicional existente; revise la observacion.")
            if re.search(r"\d", nota.replace(encontrados[0], "", 1)):
                raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "Observacion con importes ambiguos; revise antes de agregar.")
            if _monto(encontrados[0]) == importe:
                if completa == propuesta_completa or (not con_motivo and nota == completa):
                    return True
                raise ErrorAccionOperacional(
                    "PRECONDICION_FALLIDA",
                    f"El viaje ya tiene un adicional de ${importe:,} con otro motivo; revise antes de agregar.".replace(",", "."))
    return False


def _evaluar_adicional(texto: str, eventos: list[dict], transporte: str, previa: str) -> tuple[str, str]:
    """No modifica notas ajenas ni interpreta como corrección una línea ambigua."""
    from atlas_core.consulta_adicionales import _MONTO, _monto, _normalizar, _sin_motivo_canonico
    propuesta = _normalizar(texto).strip()
    patron = r"ESTE VIAJE TIENE ADICIONAL DE (" + _MONTO + r")"
    m = re.fullmatch(patron, _sin_motivo_canonico(propuesta))
    if not m:
        return ("YA_PRESENTE", previa) if _observacion_contiene(previa, texto) else ("AGREGAR", previa)
    # También admite la forma histórica sin signo $, conservando los demás
    # renglones y modificando sólo una línea del evento operacional editable.
    linea_patron = re.compile(r"ESTE VIAJE TIENE ADICIONAL DE (" + _MONTO +
                              r")(?:\s+((?:POR|DEBIDO A|CORRESPONDIENTE A) .+))?$")
    propuesta_linea = linea_patron.fullmatch(propuesta)
    lineas_adicional = [linea for e in eventos if e.get("estado") == "ACTIVO"
                        and str(e.get("numero_transporte", "")).strip() == transporte
                        for linea in str(e.get("nota") or "").splitlines()
                        if re.search(r"\bADICIONAL(?:ES)?\b", _normalizar(linea))]
    if propuesta_linea and len(lineas_adicional) == 1:
        linea = lineas_adicional[0]
        anterior = linea_patron.fullmatch(_normalizar(linea).strip())
        if anterior and _monto(anterior.group(1)) == _monto(propuesta_linea.group(1)):
            motivo = anterior.group(2) or ""
            if re.search(r"\$|\b(?:MIL|LUCAS|PESOS|ADICIONAL(?:ES)?)\b|\b(?:POR|CADA)\s+(?:GUIA|DOCUMENTO|FOTO)\b", motivo):
                return "CONFLICTO_ADICIONAL", previa
            if (anterior.group(2) or "") == (propuesta_linea.group(2) or ""):
                return "YA_PRESENTE", previa
            if linea in previa.splitlines():
                lineas = previa.splitlines(keepends=True)
                nueva = "".join(texto + parte[len(parte.rstrip('\r\n')):] if parte.rstrip('\r\n') == linea
                                else parte for parte in lineas)
                return "CORREGIR_MOTIVO", nueva
            return "CONFLICTO_ADICIONAL", previa
    try:
        if _adicional_ya_registrado(texto, eventos, transporte):
            return "YA_PRESENTE", previa
    except ErrorAccionOperacional as exc:
        # Sólo se corrige una línea canónica inequívoca de la nota editable.
        # Las observaciones de otras fuentes se conservan intactas.
        candidatos = []
        for linea in previa.splitlines():
            normal = _normalizar(linea).strip()
            anterior = re.fullmatch(patron, _sin_motivo_canonico(normal))
            if anterior and _monto(anterior.group(1)) == _monto(m.group(1)):
                candidatos.append(linea)
        notas_adicional = [linea for e in eventos if e.get("estado") == "ACTIVO"
                           and str(e.get("numero_transporte", "")).strip() == transporte
                           for linea in str(e.get("nota") or "").splitlines()
                           if re.search(r"\bADICIONAL(?:ES)?\b", _normalizar(linea))]
        if "otro motivo" in str(exc) and len(candidatos) == 1 and len(notas_adicional) == 1:
            lineas = previa.splitlines(keepends=True)
            nueva = "".join(texto + linea[len(linea.rstrip('\r\n')):] if linea.rstrip('\r\n') == candidatos[0]
                            else linea for linea in lineas)
            return "CORREGIR_MOTIVO", nueva
        return "CONFLICTO_ADICIONAL", previa
    return "AGREGAR", previa


def _plan_viaje_observacion(ctx: _Contexto, p: dict) -> Plan:
    """Una misma observación (p. ej. un adicional) para el viaje de cada guía o
    transporte indicado. El viaje se identifica por su transporte; un viaje
    físico agrupado (VIAJE_FISICO_MULTITRANSPORTE) es UNO solo: se registra
    una vez, en su transporte principal, y se evalúa con las notas de todos sus
    transportes. Lo que no se encuentra se informa por número y no se aplica."""
    from atlas_core.agrupacion_viajes import agrupaciones_activas
    from atlas_core.registro_eventos_operacionales import CONTEXTO_EMPRESARIAL_SIN_ASIGNAR
    texto = str(p["texto"])
    guias = list(dict.fromkeys(str(g).strip() for g in p.get("guias") or []))
    pedidos_transporte = list(dict.fromkeys(str(t).strip() for t in p.get("transportes") or []))
    if not guias and not pedidos_transporte:
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "indica al menos una guía o un transporte")
    if any(not re.fullmatch(r"\d{3,12}", g) for g in guias + pedidos_transporte):
        raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "guias/transportes: sólo números")
    # P-028: lo pedido («372894» o «0000372894») se lleva a su forma canónica y
    # se busca EXACTO en el dataset; una lectura OCR incompleta no es ese viaje.
    from atlas_core.numero_transporte import canonico
    clave = lambda t: canonico(t) or str(t or "").strip()  # noqa: E731
    try:
        grupos = agrupaciones_activas(ctx.actual)
    except (OSError, ValueError):
        grupos = []
    principal_de: dict[str, str] = {}
    transportes_de: dict[str, list[str]] = {}
    for grupo in grupos:
        principal = str(grupo.get("transporte_principal") or "").strip()
        miembros = [str(t).strip() for t in grupo.get("transportes") or [] if str(t).strip()]
        if principal and principal in miembros:
            for t in miembros:
                principal_de[t] = principal
            transportes_de[principal] = miembros
    transportes_por_guia: dict[str, set[str]] = {}
    conocidos: dict[str, str] = {}  # transporte del dataset, tal como está guardado
    for fila in ctx.filas():
        guia, transporte = str(fila.get("numero_guia", "")).strip(), _transporte(fila)
        if transporte:
            conocidos.setdefault(transporte, transporte)
        if guia in guias:
            transportes_por_guia.setdefault(guia, set()).add(transporte)
    detalle = []
    viaje_de_pedido: dict[tuple[str, str], str] = {}
    for guia in guias:
        transportes = sorted(t for t in transportes_por_guia.get(guia, ()) if t)
        viajes = sorted({principal_de.get(t, t) for t in transportes})
        estado = ("NO_ENCONTRADA" if guia not in transportes_por_guia else "SIN_TRANSPORTE" if not transportes
                  else "TRANSPORTE_AMBIGUO" if len(viajes) > 1 else "")
        detalle.append({"numero_guia": guia, "numero_transporte": ", ".join(transportes), "estado": estado})
        if not estado:
            viaje_de_pedido[("guia", guia)] = viajes[0]
    for pedido in pedidos_transporte:
        transporte = conocidos.get(clave(pedido))
        if not transporte:
            # P-028: un transporte heredado no canónico («000036042») se
            # encuentra escribiéndolo como se lee («36042»), sólo si es único.
            # Encontrarlo no lo vuelve válido ni lo une a otro viaje.
            from atlas_core.numero_transporte import coincide_en_busqueda
            heredados = sorted(t for t in conocidos if coincide_en_busqueda(pedido, t))
            transporte = heredados[0] if len(heredados) == 1 else None
        detalle.append({"numero_transporte_pedido": pedido, "numero_transporte": transporte or pedido,
                        "estado": "" if transporte else "NO_ENCONTRADO"})
        if transporte:
            viaje_de_pedido[("transporte", pedido)] = principal_de.get(transporte, transporte)
    viajes = sorted(set(viaje_de_pedido.values()))
    todos = {t for v in viajes for t in transportes_de.get(v, [v])}
    eventos = _eventos_por_transporte(ctx, todos)
    observacion = {str(e.get("numero_transporte", "")).strip(): e for e in eventos
                   if e.get("tipo_evento") == TIPO_EVENTO_OBSERVACION
                   and e.get("contexto_empresarial", CONTEXTO_EMPRESARIAL_SIN_ASIGNAR) == CONTEXTO_EMPRESARIAL_SIN_ASIGNAR}
    agregar: dict[str, str] = {}
    resultado_viaje: dict[str, dict] = {}
    for viaje in viajes:
        miembros = transportes_de.get(viaje, [viaje])
        # Las notas de todos los transportes del viaje cuentan como del viaje.
        del_viaje = [{**e, "numero_transporte": viaje} for e in eventos
                     if str(e.get("numero_transporte", "")).strip() in miembros]
        evento = observacion.get(viaje) or {}
        previa = str(evento.get("nota", "")) if evento.get("estado") == "ACTIVO" else ""
        vigentes = [str(e.get("nota", "")).strip() for e in del_viaje
                    if e.get("estado") == "ACTIVO" and str(e.get("nota", "")).strip()]
        estado, nueva = _evaluar_adicional(texto, del_viaje, viaje, previa)
        if estado == "AGREGAR":
            agregar[viaje] = f"{previa.rstrip()}\n{texto}" if previa.strip() else texto
        elif estado == "CORREGIR_MOTIVO":
            agregar[viaje] = nueva
        resultado_viaje[viaje] = {"estado": estado, "observaciones_vigentes": vigentes, "previa": previa,
                                  "transportes": miembros}
    for d in detalle:
        pedido = ("guia", d["numero_guia"]) if "numero_guia" in d else ("transporte", d["numero_transporte_pedido"])
        viaje = viaje_de_pedido.get(pedido)
        if viaje:
            d.update(estado=resultado_viaje[viaje]["estado"], viaje=viaje,
                     observaciones_vigentes=resultado_viaje[viaje]["observaciones_vigentes"])
        else:
            d.update(viaje="", observaciones_vigentes=[])
    resumen_viajes = [{"viaje": v, "transportes": resultado_viaje[v]["transportes"],
                       "guias": [d["numero_guia"] for d in detalle if d.get("viaje") == v and "numero_guia" in d],
                       "transportes_pedidos": [d["numero_transporte_pedido"] for d in detalle
                                               if d.get("viaje") == v and "numero_transporte_pedido" in d],
                       "estado": resultado_viaje[v]["estado"],
                       "observacion_vigente": resultado_viaje[v]["previa"],
                       "observaciones_vigentes": resultado_viaje[v]["observaciones_vigentes"],
                       "observacion_resultante": agregar.get(v, resultado_viaje[v]["previa"])} for v in viajes]
    excluidas = [d for d in detalle if not d.get("viaje")]
    if not viajes:
        # Un adicional canónico se responde «sin cambios» con la lista de lo
        # no encontrado; cualquier otra observación sin viaje se rechaza.
        from atlas_core.consulta_adicionales import _MONTO, _normalizar, _sin_motivo_canonico
        if not re.fullmatch(r"ESTE VIAJE TIENE ADICIONAL DE (" + _MONTO + r")",
                            _sin_motivo_canonico(_normalizar(texto).strip())):
            nombres = "; ".join((f"guía {d['numero_guia']}" if "numero_guia" in d
                                 else f"transporte {d['numero_transporte_pedido']}") + f" ({d['estado']})"
                                for d in excluidas)
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA",
                                         f"no encontré ningún viaje para lo indicado: {nombres}. No se cambió nada")
    consecuencias = [
        "Se agrega la observación o se corrige la línea de adicional indicada, una vez por viaje; las demás "
        "observaciones, las notas manuales de Desktop y los demás datos de la guía se conservan.",
        "Sin OCR, sin reconciliación de bandeja ni regeneración de reportes.",
    ]
    if excluidas:
        consecuencias.append("No se aplica a: " + "; ".join(
            (f"guía {d['numero_guia']}" if "numero_guia" in d else f"transporte {d['numero_transporte_pedido']}")
            + f" ({d['estado']})" for d in excluidas) + ".")
    guias_agregar = [d["numero_guia"] for d in detalle if "numero_guia" in d and d.get("viaje") in agregar]
    return Plan(
        entidad={"tipo": "OBSERVACION_VIAJE",
                 "id": _huella({"guias": sorted(guias), "transportes": sorted(pedidos_transporte), "texto": texto})[:16],
                 "guias": guias, "transportes": pedidos_transporte, "texto": texto},
        valor_actual={"observaciones": {t: str((observacion.get(t) or {}).get("nota", "")) for t in sorted(agregar)}},
        valor_propuesto={"texto": texto, "observaciones": dict(sorted(agregar.items())), "guias": detalle,
                         "viajes": resumen_viajes},
        estado_base={"viajes": {v: sorted(transportes_de.get(v, [v])) for v in viajes},
                     "transportes": {g: sorted(ts) for g, ts in sorted(transportes_por_guia.items())},
                     "eventos": eventos},
        sin_cambios=not agregar,
        afectados={"guias": guias_agregar, "total_guias": len(guias_agregar), "viajes": sorted(agregar),
                   "transportes": sorted(agregar), "excluidas": excluidas},
        consecuencias=consecuencias,
        revalidaciones=[],
        archivos=("eventos_operacionales",),
        datos={"agregar": dict(sorted(agregar.items())), "texto": texto},
    )


def _aplicar_viaje_observacion(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.registro_eventos_operacionales import (
        leer_eventos_operacionales, registrar_evento, resolver_enriquecimiento_transporte,
    )
    agregar, texto = plan.datos["agregar"], plan.datos["texto"]
    for transporte, nota in agregar.items():
        registrar_evento(
            raiz=ctx.raiz, tipo_evento=TIPO_EVENTO_OBSERVACION, numero_transporte=transporte, nota=nota,
            origen="ACCION_OPERACIONAL", referencia=f"{ctx.token}:{actor}",
            enriquecimiento=resolver_enriquecimiento_transporte(raiz=ctx.raiz, numero_transporte=transporte),
            reloj=ctx.reloj,
        )
    # Verificación de persistencia: se relee el archivo canónico; si algún
    # transporte no quedó con la nota exacta, falla y la capa restaura.
    persistidos = {str(e.get("numero_transporte", "")).strip(): e
                   for e in leer_eventos_operacionales(raiz=ctx.raiz).get("eventos", [])
                   if e.get("tipo_evento") == TIPO_EVENTO_OBSERVACION and e.get("estado") == "ACTIVO"}
    verificacion = {t: str((persistidos.get(t) or {}).get("nota", "")) == nota
                    and _observacion_contiene((persistidos.get(t) or {}).get("nota"), texto)
                    for t, nota in agregar.items()}
    fallidos = sorted(t for t, ok in verificacion.items() if not ok)
    if fallidos:
        raise ErrorAccionOperacional("VERIFICACION_FALLIDA",
                                     f"la observación no quedó persistida en: {', '.join(fallidos)}")
    return {"despues": {"observaciones": {t: str(persistidos[t].get("nota", "")) for t in agregar},
                        "verificacion": {"persistida": True, "transportes": sorted(agregar)}}}


# =============================================================== MOBILE


def _simular_mobile(ctx: _Contexto, guia: str) -> dict:
    from atlas_core.mobile import converger_envios_mobile_de_guias
    return converger_envios_mobile_de_guias(ctx.raiz, dataset=ctx.archivos["dataset"], guias={guia},
                                            traza={}, dry_run=True)


def _plan_mobile_estado(ctx: _Contexto, p: dict) -> Plan:
    guia = str(p["numero_guia"])
    filas = [f for f in ctx.filas() if str(f.get("numero_guia", "")).strip() == guia]
    if not filas:
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "documento inexistente en el dataset")
    simulacion = _simular_mobile(ctx, guia)
    if not simulacion["envios"]:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "la guía no tiene envío Mobile")
    estados = simulacion["estados"]
    return Plan(
        entidad={"tipo": "ENVIO_MOBILE", "id": ",".join(simulacion["envios"]), "numero_guia": guia},
        valor_actual={"estados": estados},
        valor_propuesto={"estados": {**estados, **simulacion["propuestos"]}},
        estado_base={"estados": estados, "indicadores": sorted(str(f.get("indicador_revision", "")) for f in filas)},
        sin_cambios=not simulacion["propuestos"],
        afectados={"guias": [guia], "envios": simulacion["envios"]},
        consecuencias=["Recalcula el estado del envío con la fila vigente (sin OCR); nunca otro envío.",
                       "Si la fila sigue en REVISAR, el envío sigue en revisión."],
        revalidaciones=["CONVERGENCIA_MOBILE_FOCAL"],
        archivos=("dataset",),
    )


def _aplicar_mobile_estado(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.mobile import converger_envios_mobile_de_guias
    resultado = converger_envios_mobile_de_guias(
        ctx.raiz, dataset=ctx.archivos["dataset"], guias={str(p["numero_guia"])},
        traza={"origen": "ACCION_OPERACIONAL", "accion": "MOBILE_RECALCULAR_ESTADO", "token": ctx.token,
               "actor": actor, "confirmado_por": ctx.confirmado_por},
    )
    return {"despues": {"estados": resultado["estados"], "actualizados": resultado["actualizados"]}}


# =============================================================== TRANSPORTE (sensible)


def _plan_transporte(ctx: _Contexto, p: dict) -> Plan:
    transporte = str(p["numero_transporte"])
    filas = [f for f in ctx.filas() if str(f.get("numero_transporte", "")).strip() == transporte]
    if not filas:
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "transporte sin documentos persistidos")
    return Plan(
        entidad={"tipo": "TRANSPORTE", "id": transporte},
        valor_actual={"documentos": [f.get("archivo", "") for f in filas]},
        valor_propuesto={"reextraccion": "OCR sobre la evidencia original de cada documento"},
        estado_base={"filas": filas},
        afectados=_afectados_por_guias(ctx, {str(f.get("numero_guia", "")) for f in filas}),
        consecuencias=["Re-extrae con OCR y puede cambiar campos documentales (el ledger humano siempre gana).",
                       "Reconcilia sólo las guías de este transporte (`revalidar_y_regenerar_reporte` focal); "
                       "nunca recalcula viajes ajenos."],
        revalidaciones=["REVALIDAR_Y_REGENERAR_REPORTE"],
        archivos=("dataset", "bandeja"),
    )


def _aplicar_transporte(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.reprocesamiento_reparador import revalidar_documentos_por_transporte
    resultado = revalidar_documentos_por_transporte(
        raiz_atlas=ctx.raiz, numero_transporte=str(p["numero_transporte"]), dry_run=False,
        puede_escribir=ctx.puede_escribir)
    if resultado.get("impedimento"):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "alcance focal no demostrable "
                                     f"({resultado['impedimento']}); no se reextrajo ni escribió nada")
    if resultado.get("escritor_operativo_perdido"):
        detalle = ("dataset reescrito; la reconciliación quedó pendiente y la completa la próxima "
                   "revalidación con escritor" if resultado.get("dataset_escrito") else "no se escribió nada")
        raise ErrorAccionOperacional("ESCRITOR_PERDIDO", f"se perdió el escritor global: {detalle}")
    return {"despues": {"reextraido": True}, "servicio": resultado}


# =============================================================== MATERIAL (OCR, sólo material)


def _leer_material_evidencia(ctx: _Contexto, archivo: str):
    """Relee sólo el material de la evidencia original del documento."""
    from atlas_core.evidencia_documental import resolver_ruta_evidencia
    from atlas_core.ingesta_pdf import proveedor_para_documento
    from atlas_core.ocr_provider import crear_proveedor_ocr
    from atlas_core.recuperacion_material import leer_material
    evidencia = resolver_ruta_evidencia(ctx.raiz, archivo)
    if evidencia.ruta is None:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", f"evidencia original no disponible ({evidencia.ubicacion})")
    proveedor = crear_proveedor_ocr()
    try:
        proveedor_documento, _ = proveedor_para_documento(
            ruta_texto_pdf=evidencia.ruta_texto_pdf, proveedor=proveedor, lector_ocr=None)
        return leer_material(evidencia.ruta, proveedor=proveedor_documento)
    finally:
        if hasattr(proveedor, "cerrar"):
            proveedor.cerrar()


def _leer_material_traza(ctx: _Contexto, archivo: str):
    """Material desde la traza OCR vigente del documento, sin volver a leer
    OCR (caso 483897: la relectura con otro backend no reproduce la lectura
    original). Sólo la traza que corresponde inequívocamente a `archivo`
    (misma ruta y misma referencia de imagen, igual que
    `reprocesamiento_reparador`), con backend declarado y líneas legibles,
    y sólo si la evidencia original sigue disponible. La traza vigente ya
    refleja una relectura promovida (la anterior queda en `historico`).
    Devuelve (lectura, procedencia) o None."""
    from atlas_core.evidencia_documental import resolver_ruta_evidencia
    from atlas_core.recuperacion_material import material_desde_lineas
    from atlas_core.replay_traza_ocr import ErrorReplayTrazaOCR, _reconstruir_bloque
    from atlas_core.trazabilidad_ocr import ruta_traza_ocr
    if resolver_ruta_evidencia(ctx.raiz, archivo).ruta is None:
        return None
    ruta = ruta_traza_ocr(ctx.raiz / "operacion" / "trazas_ocr", archivo)
    try:
        contenido = ruta.read_bytes()
        traza = json.loads(contenido.decode("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(traza, dict) or not isinstance(traza.get("imagen"), dict) or not isinstance(traza.get("ocr"), dict):
        return None
    ocr = traza["ocr"]
    backend = str((ocr.get("backend") or {}).get("nombre") or "").strip() if isinstance(ocr.get("backend"), dict) else ""
    lineas = ocr.get("lineas")
    if (traza["imagen"].get("referencia") != archivo or not backend or not isinstance(lineas, list)
            or not lineas or not all(isinstance(linea, str) for linea in lineas)):
        return None
    bloques = None
    if isinstance(ocr.get("bloques"), list):
        try:
            bloques = [_reconstruir_bloque(bloque, indice) for indice, bloque in enumerate(ocr["bloques"])]
        except ErrorReplayTrazaOCR:
            return None
    procedencia = {"traza_ocr": ruta.name, "sha256": hashlib.sha256(contenido).hexdigest(), "backend": backend}
    return material_desde_lineas(lineas, bloques), procedencia


def _plan_documento_material(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.investigacion_documental import archivos_en_investigacion
    from atlas_core import recuperacion_material as rm
    fila = _fila_documento(ctx, str(p["numero_guia"]), str(p.get("archivo", "")))
    archivo = str(fila.get("archivo", ""))
    if archivo in archivos_en_investigacion(ctx.raiz):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el documento está en investigación (cuarentena)")
    aplicaciones = [a for a in _leer_json(ctx.archivos["ledger_decisiones"], {}).get("aplicaciones") or []
                    if isinstance(a, dict)]
    if rm.protegido_por_decision(fila, aplicaciones):
        raise ErrorAccionOperacional("CAMPO_FIJADO_POR_DECISION_HUMANA",
                                     "una decisión registrada ya fijó el material o el tipo de carga de este documento")
    # Primero la traza OCR guardada; sin traza válida o sin evidencia
    # suficiente en ella se mantiene la relectura de la evidencia original.
    # Sólo cuenta si recupera, mejora o completa el material: la mayoría de
    # las trazas no guarda bloques y sin geometría los ítems se asocian peor,
    # así que una mera SINCRONIZACIÓN desde la traza degradaría ítems y
    # motivos de un material que no cambia.
    traza = _leer_material_traza(ctx, archivo)
    if traza is not None:
        lectura, procedencia = traza
        veredicto, valores = rm.evaluar_recuperacion(fila, lectura, aplicaciones)
    if traza is None or veredicto not in (rm.RECUPERAR, rm.MEJORAR, rm.COMPLETAR):
        procedencia = None
        lectura = _leer_material_evidencia(ctx, archivo)
        veredicto, valores = rm.evaluar_recuperacion(fila, lectura, aplicaciones)
    visibles = ("descripcion_material", "tipo_carga", "motivos_revision_documento")
    fuente = {"fuente_lectura": "TRAZA_OCR_GUARDADA", "traza_ocr": procedencia["traza_ocr"]} if procedencia \
        else {"fuente_lectura": "RELECTURA_OCR"}
    return Plan(
        entidad={"tipo": "MATERIAL_DOCUMENTO", "id": archivo, "numero_guia": fila.get("numero_guia", "")},
        valor_actual={c: fila.get(c, "") for c in visibles},
        valor_propuesto={"veredicto": veredicto, "lectura_ocr": lectura.descripcion,
                         **{c: v for c, v in valores.items() if c in visibles},
                         "material_items": [i.get("descripcion_ocr") for i in lectura.items], **fuente},
        # Fila completa (y la traza leída): cualquier cambio concurrente
        # invalida el preview.
        estado_base={"fila": fila, **({"traza_ocr": procedencia} if procedencia else {})},
        sin_cambios=not valores,
        afectados=_afectados_por_guias(ctx, {str(fila.get("numero_guia", ""))}),
        consecuencias=["Sólo cambia material, tipo de carga, ítems de material y los motivos de material del "
                       "documento; nunca rutas, destinos, identidad, estados, ledger ni bandeja.",
                       "No registra una decisión humana: el valor proviene del OCR de la evidencia original.",
                       "Regenera el reporte de viajes desde el dataset (sin OCR ni red)."],
        revalidaciones=[],
        archivos=("dataset",),
        datos={"archivo": archivo, "fila": fila, "valores": valores, "veredicto": veredicto},
    )


def _aplicar_documento_material(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.recuperacion_material import ErrorRecuperacionMaterial, aplicar_en_dataset
    if ctx.puede_escribir is not None and not ctx.puede_escribir():
        raise ErrorAccionOperacional("ESCRITOR_PERDIDO", "se perdió el escritor global: no se escribió nada")
    try:
        cambios = aplicar_en_dataset(ctx.archivos["dataset"], archivo=plan.datos["archivo"],
                                     fila_base=plan.datos["fila"], valores=plan.datos["valores"])
    except ErrorRecuperacionMaterial as error:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", str(error)) from error
    return {"despues": {"veredicto": plan.datos["veredicto"],
                        **{c: nuevo for c, (_, nuevo) in cambios.items() if c != "metricas_procesamiento_json"}},
            "regenerar_reporte": True}


# =============================================================== NÚMERO DE GUÍA (OCR, sólo el número)


def _leer_numero_guia_evidencia(ctx: _Contexto, archivo: str) -> str:
    """Relee sólo el número de guía de la evidencia original del documento."""
    from atlas_core.evidencia_documental import resolver_ruta_evidencia
    from atlas_core.ingesta_pdf import proveedor_para_documento
    from atlas_core.ocr_provider import crear_proveedor_ocr
    from atlas_core.recuperacion_numero_guia import leer_numero_guia
    evidencia = resolver_ruta_evidencia(ctx.raiz, archivo)
    if evidencia.ruta is None:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", f"evidencia original no disponible ({evidencia.ubicacion})")
    proveedor = crear_proveedor_ocr()
    try:
        proveedor_documento, _ = proveedor_para_documento(
            ruta_texto_pdf=evidencia.ruta_texto_pdf, proveedor=proveedor, lector_ocr=None)
        return leer_numero_guia(evidencia.ruta, proveedor=proveedor_documento)
    finally:
        if hasattr(proveedor, "cerrar"):
            proveedor.cerrar()


def _plan_documento_numero_guia(ctx: _Contexto, p: dict) -> Plan:
    from atlas_core.investigacion_documental import archivos_en_investigacion
    from atlas_core import recuperacion_numero_guia as rg
    archivo = str(p["archivo"])
    filas = ctx.filas()
    objetivo = [f for f in filas if str(f.get("archivo", "")) == archivo]
    if len(objetivo) != 1:
        raise ErrorAccionOperacional("ENTIDAD_NO_ENCONTRADA", "documento no encontrado o no único en el dataset")
    fila = objetivo[0]
    if archivo in archivos_en_investigacion(ctx.raiz):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", "el documento está en investigación (cuarentena)")
    numero = _leer_numero_guia_evidencia(ctx, archivo)
    veredicto, valores = rg.evaluar_recuperacion(fila, numero, filas)
    if veredicto in (rg.SIN_EVIDENCIA, rg.DUPLICADO):
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", f"{veredicto}: lectura OCR {numero or 'sin número'}")
    return Plan(
        entidad={"tipo": "NUMERO_GUIA_DOCUMENTO", "id": archivo, "numero_transporte": fila.get("numero_transporte", "")},
        valor_actual={c: fila.get(c, "") for c in sorted(rg.CAMPOS_ESCRITOS)},
        valor_propuesto={"veredicto": veredicto, "lectura_ocr": numero, **valores},
        # Fila completa: cualquier cambio concurrente invalida el preview.
        estado_base={"fila": fila},
        sin_cambios=not valores,
        afectados=_afectados_por_guias(ctx, {numero}),
        consecuencias=["Sólo escribe el número de guía leído en la evidencia original, retira GUIA_AUSENTE y "
                       "recalcula los estados de revisión; nunca ruta, destino, identidad, material ni ledger.",
                       "Reconcilia la bandeja de esa guía: publica sus preguntas pendientes y actualiza sus tarjetas.",
                       "No registra una decisión humana: el valor proviene del OCR.",
                       "Regenera el reporte de viajes desde el dataset (sin OCR ni red)."],
        revalidaciones=[],
        archivos=("dataset",),
        datos={"archivo": archivo, "fila": fila, "valores": valores},
    )


def _aplicar_documento_numero_guia(ctx: _Contexto, p: dict, plan: Plan, actor: str) -> dict:
    from atlas_core.recuperacion_numero_guia import ErrorRecuperacionGuia, aplicar_en_dataset
    if ctx.puede_escribir is not None and not ctx.puede_escribir():
        raise ErrorAccionOperacional("ESCRITOR_PERDIDO", "se perdió el escritor global: no se escribió nada")
    try:
        aplicar_en_dataset(ctx.archivos["dataset"], archivo=plan.datos["archivo"],
                           fila_base=plan.datos["fila"], valores=plan.datos["valores"])
    except ErrorRecuperacionGuia as error:
        raise ErrorAccionOperacional("PRECONDICION_FALLIDA", str(error)) from error
    # Caso 483169: recuperar el número no publicaba sus preguntas válidas y la
    # tarjeta de peso conservaba "No encontrado". Se reconcilia esa guía.
    return {"despues": dict(plan.datos["valores"]), "reconciliar": True, "regenerar_reporte": True}


# =============================================================== registro

_P = Parametro
_REF = _P("texto", max_largo=500)


def _aprobaciones():
    from atlas_core import aprobaciones_incidencias
    return aprobaciones_incidencias

ACCIONES: dict[str, DefinicionAccion] = {d.nombre: d for d in (
    DefinicionAccion("CHOFER_CONSULTAR", LECTURA,
                     "Choferes del catálogo: registrados, activos/inactivos y con/sin viajes (opcionalmente en un período).",
                     {"chofer": _P("id"), "estado": _P("enum", opciones=("ACTIVO", "INACTIVO", "TODOS")),
                      "viajes": _P("enum", opciones=("CON", "SIN", "TODOS")),
                      "fecha_desde": _P("fecha"), "fecha_hasta": _P("fecha"),
                      "dias_sin_actividad": _P("numero"), "detalle": _P("bool")}, consultar=_consultar_choferes),
    DefinicionAccion("OBRA_CONSULTAR", LECTURA, "Lista obras (opcionalmente por nombre) con sus relaciones.",
                     {"nombre": _P("texto")}, consultar=_consultar_obras),
    DefinicionAccion("DECISION_CONSULTAR", LECTURA, "Lista decisiones pendientes (opcionalmente por guía).",
                     {"numero_guia": _P("guia")}, consultar=_consultar_decisiones),
    DefinicionAccion("CHOFER_CAMBIAR_ESTADO", OPERACIONAL_REVERSIBLE, "Activa o inactiva un chofer (nunca lo borra).",
                     {"chofer": _P("id", True), "activo": _P("bool", True), "referencia": _REF},
                     _plan_chofer_estado, _aplicar_chofer_estado),
    DefinicionAccion("CHOFER_CAMBIAR_ESTADO_LOTE", OPERACIONAL_REVERSIBLE,
                     "Activa o inactiva varios choferes con una sola confirmación (todo o nada; nunca los borra).",
                     {"choferes": _P("lista_id", True), "activo": _P("bool", True), "referencia": _REF},
                     _plan_chofer_estado_lote, _aplicar_chofer_estado_lote),
    DefinicionAccion("CHOFER_AGREGAR_ALIAS", OPERACIONAL_REVERSIBLE, "Agrega un alias nominal a un chofer.",
                     {"chofer": _P("id", True), "alias": _P("texto", True, max_largo=120), "referencia": _REF},
                     _plan_chofer_alias, _aplicar_chofer_alias),
    DefinicionAccion("CHOFER_ASIGNAR_VEHICULO", OPERACIONAL_REVERSIBLE,
                     "Asocia un chofer a un vehículo CONFIRMADO y ACTIVO (evidencia append-only): tracto, rampla o "
                     "camión rígido (sin rampla).",
                     {"chofer": _P("id", True), "patente": _P("patente", True),
                      "rol": _P("enum", opciones=("TRACTO", "RAMPLA", "CAMION_RIGIDO")), "referencia": _REF},
                     _plan_chofer_vehiculo, _aplicar_chofer_vehiculo),
    DefinicionAccion("CHOFER_DESASIGNAR_VEHICULO", OPERACIONAL_REVERSIBLE,
                     "Retira la asignación vigente de un vehículo (tracto, rampla o camión rígido) a un chofer "
                     "(evidencia append-only): el vehículo sigue activo y queda disponible.",
                     {"chofer": _P("id", True), "patente": _P("patente", True), "referencia": _REF},
                     _plan_chofer_desasignar_vehiculo, _aplicar_chofer_desasignar_vehiculo,
                     permiso="usuarios.gestionar"),
    DefinicionAccion("VEHICULO_REGISTRAR", OPERACIONAL_REVERSIBLE,
                     "Da de alta un vehículo nuevo de la empresa (tracto, rampla o camión rígido) CONFIRMADO y ACTIVO.",
                     {"patente": _P("patente", True), "tipo": _P("enum", True, opciones=("TRACTO", "CARRO", "CAMION_RIGIDO")),
                      "referencia": _REF},
                     _plan_vehiculo_registrar, _aplicar_vehiculo_registrar, permiso="usuarios.gestionar"),
    DefinicionAccion("OBRA_REGISTRAR", OPERACIONAL_REVERSIBLE, "Registra una obra nueva (identidad global OBSERVADA).",
                     {"cliente_id": _P("id", True), "nombre_obra": _P("texto", True, max_largo=200),
                      "alias_documental": _P("texto", max_largo=200), "referencia": _REF},
                     _plan_obra_registrar, _aplicar_obra_registrar),
    DefinicionAccion("OBRA_CORREGIR", OPERACIONAL_REVERSIBLE, "Corrige nombre canónico / agrega aliases de una obra.",
                     {"obra_id": _P("id", True), "nombre_canonico": _P("texto", True, max_largo=200),
                      "aliases": _P("lista_texto", max_largo=200), "referencia": _REF},
                     _plan_obra_corregir, _aplicar_obra_corregir),
    DefinicionAccion("OBRA_CONSOLIDAR_DUPLICADA", OPERACIONAL_REVERSIBLE,
                     "Conserva una obra CONFIRMADA e inactiva un duplicado OBSERVADO/CANDIDATO del mismo cliente.",
                     {"obra_principal_id": _P("id", True), "obra_duplicada_id": _P("id", True), "referencia": _REF},
                     _plan_obra_consolidar_duplicada, _aplicar_obra_consolidar_duplicada,
                     escritor_global=True),
    DefinicionAccion("DESTINO_CONSOLIDAR_DUPLICADO", OPERACIONAL_REVERSIBLE,
                     "Conserva un destino CONFIRMADO e inactiva un duplicado del mismo punto físico (sin borrar historial).",
                     {"destino_canonico_id": _P("id", True), "destino_duplicado_id": _P("id", True),
                      "ubicacion_elegida": _P("bool"), "referencia": _REF},
                     _plan_destino_consolidar_duplicado, _aplicar_destino_consolidar_duplicado,
                     escritor_global=True),
    DefinicionAccion("DESTINO_REGISTRAR", OPERACIONAL_REVERSIBLE, "Registra (o reutiliza y confirma) un destino global.",
                     {"direccion": _P("texto", True), "comuna": _P("texto", max_largo=80),
                      "region": _P("texto", max_largo=80), "nombre_destino": _P("texto"),
                      "latitud": _P("numero"), "longitud": _P("numero"), "referencia": _REF},
                     _plan_destino_registrar, _aplicar_destino_registrar),
    DefinicionAccion("DESTINO_CONFIRMAR_COORDENADA", OPERACIONAL_REVERSIBLE,
                     "Confirma (humano) la coordenada canónica de un destino EXISTENTE y lo deja CONFIRMADO.",
                     {"destino_id": _P("id", True), "latitud": _P("numero", True), "longitud": _P("numero", True),
                      "referencia": _REF},
                     _plan_destino_coordenada, _aplicar_destino_coordenada),
    DefinicionAccion("DESTINO_RETIRAR_COORDENADA_NO_VERIFICADA", OPERACIONAL_REVERSIBLE,
                     "Retira una coordenada no verificada de un destino CONFIRMADO y deja pendiente la ruta "
                     "de sus guías (nunca asigna otra coordenada).",
                     {"destino_id": _P("id", True), "guias": _P("lista_texto", True, max_largo=12),
                      "comuna": _P("texto", max_largo=80), "referencia": _REF},
                     _plan_destino_retirar_coordenada, _aplicar_destino_retirar_coordenada),
    DefinicionAccion("OBRA_VINCULAR_DESTINO", OPERACIONAL_REVERSIBLE, "Confirma la relación obra↔destino.",
                     {"obra_id": _P("id", True), "destino_id": _P("id", True), "cliente_id": _P("id"),
                      "observaciones": _P("texto"), "referencia": _REF},
                     _plan_obra_destino, _aplicar_obra_destino),
    DefinicionAccion("DOCUMENTO_CORREGIR_CAMPO", OPERACIONAL_REVERSIBLE,
                     "Corrige un campo documental autorizado de una guía y reconcilia lo afectado.",
                     {"numero_guia": _P("guia", True), "campo": _P("enum", True, opciones=()),
                      "valor": _P("texto", True, max_largo=200), "archivo": _P("archivo_documento", max_largo=260),
                      "referencia": _REF},
                     _plan_documento_campo, _aplicar_documento_campo),
    DefinicionAccion("DOCUMENTO_CORREGIR_PLANTA_ORIGEN", OPERACIONAL_REVERSIBLE,
                     "Corrige el origen operacional de una guía a una planta confirmada y activa.",
                     {"numero_guia": _P("guia", True), "planta_id": _P("id", True),
                      "archivo": _P("archivo_documento", max_largo=260), "referencia": _REF},
                     _plan_documento_planta_origen, _aplicar_documento_planta_origen, escritor_global=True),
    DefinicionAccion("DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER", OPERACIONAL_REVERSIBLE,
                     "Corrige conjuntamente chofer y RUT documental con una identidad activa existente del catálogo.",
                     {"numero_guia": _P("guia", True), "chofer": _P("texto", True, max_largo=120),
                      "rut_chofer": _P("rut", True), "archivo": _P("archivo_documento", max_largo=260),
                      "referencia": _REF},
                     _plan_documento_corregir_chofer, _aplicar_documento_corregir_chofer),
    DefinicionAccion("DOCUMENTO_RECALCULAR_RUTA", OPERACIONAL_REVERSIBLE,
                     "Recalcula rutas pendientes sin modificar destinos humanos.",
                     {"numero_guia": _P("guia", True), "archivo": _P("archivo_documento", max_largo=260),
                      "solo": _P("bool")}, _plan_recalcular_ruta, _aplicar_recalcular_ruta, escritor_global=True),
    DefinicionAccion("DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL", OPERACIONAL_REVERSIBLE,
                     "Fija el destino operacional de una guia sin alterar su documento.",
                     {"numero_guia": _P("texto", True, max_largo=20), "conservar_estado": _P("bool"),
                      "recalcular_ruta": _P("bool"), "direccion": _P("texto", max_largo=200),
                      "comuna": _P("texto", True, max_largo=80),
                      "archivo": _P("archivo_documento", max_largo=260), "referencia": _REF},
                     _plan_documento_destino_operacional, _aplicar_documento_destino_operacional),
    DefinicionAccion("DOCUMENTO_CORREGIR_CHOFER_OPERACIONAL", OPERACIONAL_REVERSIBLE,
                     "Fija el chofer operacional de UNA guía con un chofer activo del catálogo; conserva el RUT "
                     "impreso, el OCR y la fotografía, sin tocar otras guías del transporte.",
                     {"numero_guia": _P("guia", True), "chofer": _P("texto", True, max_largo=120),
                      "confirmar_discrepancia_rut": _P("bool"), "archivo": _P("archivo_documento", max_largo=260),
                      "referencia": _REF},
                     _plan_documento_chofer_operacional, _aplicar_documento_chofer_operacional),
    DefinicionAccion("DOCUMENTO_CONFIRMAR_ERROR_DOCUMENTAL_AZA", OPERACIONAL_REVERSIBLE,
                     "Confirma que patentes y/o RUT impresos por AZA son un error documental: la guía usa el equipo "
                     "vigente de su chofer inequívoco y la discrepancia queda en Incidencias.",
                     {"numero_guia": _P("guia", True), "archivo": _P("archivo_documento", max_largo=260),
                      "referencia": _REF},
                     _plan_documento_error_documental_aza, _aplicar_documento_error_documental_aza),
    DefinicionAccion("DOCUMENTO_NORMALIZAR_COMUNA_DESTINO", OPERACIONAL_REVERSIBLE,
                     "Reemplaza una comuna de destino no oficial impresa en una guía por la comuna oficial indicada; "
                     "conserva lo impreso y corrige el catálogo de esa dirección.",
                     {"numero_guia": _P("guia", True), "comuna": _P("texto", True, max_largo=80),
                      "archivo": _P("archivo_documento", max_largo=260), "referencia": _REF},
                     _plan_documento_comuna_destino, _aplicar_documento_comuna_destino),
    DefinicionAccion("DOCUMENTO_CORREGIR_NUMERO_GUIA", OPERACIONAL_REVERSIBLE,
                     "Corrige un folio ausente, con digito inicial omitido o marcador inicial interpretado como 8 o 9.",
                     {"numero_guia": _P("texto", True, max_largo=20), "numero_guia_corregido": _P("guia", True),
                      "archivo": _P("archivo_documento", max_largo=260), "confirmado_contra_original": _P("bool"),
                      "referencia": _REF},
                     _plan_documento_corregir_numero_guia, _aplicar_documento_corregir_numero_guia),
    DefinicionAccion("DOCUMENTO_IDENTIFICAR_SIN_LECTURA", OPERACIONAL_REVERSIBLE,
                     "Identifica con el folio leído por una persona un documento que Atlas no pudo leer; si la guía "
                     "ya está vigente en otro documento, lo marca SUPERADO sin borrarlo.",
                     {"archivo": _P("archivo_documento", True, max_largo=260), "numero_guia": _P("guia", True),
                      "referencia": _REF},
                     _plan_documento_identificar_sin_lectura, _aplicar_documento_identificar_sin_lectura),
    DefinicionAccion("DOCUMENTO_CONFIRMAR_LECTURA", OPERACIONAL_REVERSIBLE,
                     "Confirma (persona, contra el original) que el transporte o la fecha vigentes de una guía son "
                     "correctos aunque una guía correlativa diga otra cosa; no cambia el dato.",
                     {"numero_guia": _P("guia", True), "campo": _P("texto", True, max_largo=40),
                      "valor": _P("texto", max_largo=40), "archivo": _P("archivo_documento", max_largo=260),
                      "guias": _P("lista_texto", max_largo=12), "archivos": _P("lista_texto", max_largo=260),
                      "referencia": _REF},
                     _plan_documento_confirmar_lectura, _aplicar_documento_confirmar_lectura),
    DefinicionAccion("DOCUMENTO_EXCLUIR_OPERACION", OPERACIONAL_REVERSIBLE,
                     "Excluye de la operación, por decisión humana justificada y reversible, una guía que no está "
                     "en ningún viaje; conserva el original, la fila y sus tarjetas.",
                     {"numero_guia": _P("guia", True), "archivo": _P("archivo_documento", max_largo=260),
                      "motivo": _P("texto", True, max_largo=300), "referencia": _REF},
                     _plan_documento_excluir_operacion, _aplicar_documento_excluir_operacion),
    DefinicionAccion("DOCUMENTO_REINCORPORAR_OPERACION", OPERACIONAL_REVERSIBLE,
                     "Devuelve a la operación una guía excluida; sus tarjetas se vuelven a evaluar.",
                     {"numero_guia": _P("guia", True), "archivo": _P("archivo_documento", max_largo=260),
                      "motivo": _P("texto", max_largo=300), "referencia": _REF},
                     _plan_documento_reincorporar_operacion, _aplicar_documento_reincorporar_operacion),
    DefinicionAccion("DOCUMENTO_ESPERA_INFORMACION_EXTERNA", OPERACIONAL_REVERSIBLE,
                     "Deja una guía sin transporte impreso pendiente de información externa (o retira la espera); "
                     "no inventa ni cambia el transporte.",
                     {"numero_guia": _P("guia", True), "archivo": _P("archivo_documento", max_largo=260),
                      "motivo": _P("texto", max_largo=300), "retirar": _P("bool"), "referencia": _REF},
                     _plan_documento_espera_informacion_externa, _aplicar_documento_espera_informacion_externa),
    DefinicionAccion("DOCUMENTO_UBICAR_DESTINO", OPERACIONAL_REVERSIBLE,
                     "Ubica (persona, punto verificado) el destino YA confirmado de una guía y calcula la ruta de "
                     "las guías con ese mismo destino; no cambia dirección ni comuna.",
                     {"numero_guia": _P("guia", True), "archivo": _P("archivo_documento", max_largo=260),
                      "latitud": _P("numero", True), "longitud": _P("numero", True), "referencia": _REF},
                     _plan_documento_ubicar_destino, _aplicar_documento_ubicar_destino, escritor_global=True),
    DefinicionAccion("MOBILE_RECALCULAR_ESTADO", OPERACIONAL_REVERSIBLE,
                     "Recalcula sin OCR el estado del envío Mobile de una guía con su fila vigente.",
                     {"numero_guia": _P("guia", True), "referencia": _REF},
                     _plan_mobile_estado, _aplicar_mobile_estado),
    DefinicionAccion("DOCUMENTO_ASIGNAR_OBRA", OPERACIONAL_REVERSIBLE,
                     "Asigna a una guía una obra EXISTENTE del catálogo (sin crear obra ni alias).",
                     {"numero_guia": _P("texto", True, max_largo=20), "obra_id": _P("id", True), "conservar_estado": _P("bool"),
                      "archivo": _P("archivo_documento", max_largo=260), "referencia": _REF},
                     _plan_documento_obra, _aplicar_documento_obra),
    DefinicionAccion("DECISION_APLICAR", OPERACIONAL_REVERSIBLE, "Aplica una decisión pendiente de Revisión.",
                     {"decision_id": _P("id", True), "accion_decision": _P("enum", True, opciones=_ACCIONES_DECISION),
                      **{k: _P("texto", max_largo=200) for k in _EXTRAS_DECISION}},
                     _plan_decision, _aplicar_decision),
    DefinicionAccion("VIAJE_AGRUPAR_GUIAS", OPERACIONAL_REVERSIBLE,
                     "Declara que 2+ guías (y sus transportes AZA completos) son un mismo viaje físico.",
                     {"guias": _P("lista_texto", True, max_largo=12), "referencia": _REF},
                     _plan_viaje_agrupar, _aplicar_viaje_agrupar),
    DefinicionAccion("VIAJE_SEPARAR_GUIAS", OPERACIONAL_REVERSIBLE,
                     "Saca de un viaje agrupado por un humano los transportes AZA completos de 1-10 guías; "
                     "cada transporte separado vuelve a ser su propio viaje.",
                     {"guias": _P("lista_texto", True, max_largo=12), "guia_viaje": _P("guia"), "referencia": _REF},
                     _plan_viaje_separar, _aplicar_viaje_separar),
    DefinicionAccion("VIAJE_REVERTIR_SEPARACION", OPERACIONAL_REVERSIBLE,
                     "Revierte la última separación de viaje de una guía si su resultado sigue intacto.",
                     {"numero_guia": _P("guia", True), "referencia": _REF},
                     _plan_viaje_revertir_separacion, _aplicar_viaje_revertir_separacion),
    DefinicionAccion("VIAJE_AGREGAR_OBSERVACION", OPERACIONAL_REVERSIBLE,
                     "Agrega una misma observación al viaje de 1 a 10 guías o transportes, conservando las anteriores "
                     "y sin duplicar (una vez por viaje).",
                     {"guias": _P("lista_texto", max_largo=12), "transportes": _P("lista_texto", max_largo=12),
                      "texto": _P("texto", True, max_largo=300), "referencia": _REF},
                     _plan_viaje_observacion, _aplicar_viaje_observacion),
    DefinicionAccion("INCIDENCIA_RESOLVER_APROBACION", OPERACIONAL_REVERSIBLE,
                     "Registra la decisión del mandante (APROBADO o RECHAZADO) sobre 1 a 10 incidencias existentes "
                     "de una misma categoría (estadía, doble vuelta...) con observación opcional; una doble vuelta "
                     "puede quedar compensada mediante la estadía del mismo viaje. Conserva la observación original "
                     "y el historial; no es pago ni facturación.",
                     {"numero_transporte": _P("transporte"), "transportes": _P("lista_texto", max_largo=15),
                      "categoria": _P("id", True, max_largo=40),
                      "decision": _P("enum", True, opciones=("APROBADO", "RECHAZADO")),
                      "observacion": _P("texto", max_largo=300), "compensar_con_estadia": _P("bool"),
                      "referencia": _REF},
                     lambda ctx, p: _aprobaciones().planificar(ctx, p),
                     lambda ctx, p, plan, actor: _aprobaciones().aplicar(ctx, p, plan, actor)),
    DefinicionAccion("TRANSPORTE_REVALIDAR", SENSIBLE, "Re-extrae con OCR los documentos de un transporte.",
                     {"numero_transporte": _P("transporte", True), "referencia": _REF},
                     _plan_transporte, _aplicar_transporte, escritor_global=True),
    DefinicionAccion("DOCUMENTO_RECUPERAR_MATERIAL", OPERACIONAL_REVERSIBLE,
                     "Relee con OCR sólo el material de una guía y lo recupera, mejora o completa sin tocar otros campos.",
                     {"numero_guia": _P("guia", True), "archivo": _P("archivo_documento", max_largo=260),
                      "referencia": _REF},
                     _plan_documento_material, _aplicar_documento_material, escritor_global=True),
    DefinicionAccion("DOCUMENTO_RECUPERAR_NUMERO_GUIA", OPERACIONAL_REVERSIBLE,
                     "Relee con OCR sólo el número de guía de un documento sin número y lo recupera sin tocar otros campos.",
                     {"archivo": _P("archivo_documento", True, max_largo=260), "referencia": _REF},
                     _plan_documento_numero_guia, _aplicar_documento_numero_guia, escritor_global=True),
    # Declaradas sólo para que su rechazo sea explícito y auditable.
    DefinicionAccion("ENTIDAD_ELIMINAR", DESTRUCTIVA, "Eliminar entidades de catálogo: prohibido.", {}),
    DefinicionAccion("EVIDENCIA_ELIMINAR", DESTRUCTIVA, "Eliminar evidencia original: prohibido.", {}),
    DefinicionAccion("HISTORIAL_ELIMINAR", DESTRUCTIVA, "Eliminar historial/auditoría: prohibido.", {}),
)}


def _esquema(definicion: DefinicionAccion) -> Mapping[str, Parametro]:
    if definicion.nombre == "DOCUMENTO_CORREGIR_CAMPO":
        esquema = dict(definicion.parametros)
        esquema["campo"] = Parametro("enum", True, opciones=tuple(c.upper() for c in _campos_documentales()))
        return esquema
    return definicion.parametros


def catalogo_acciones() -> list[dict[str, object]]:
    """Contrato público: qué acciones existen, su riesgo y sus parámetros."""
    return [{
        "accion": d.nombre, "riesgo": d.riesgo, "autonomia_b1": POLITICA_AUTONOMIA[d.riesgo],
        "escritor_global": d.escritor_global,
        "descripcion": d.descripcion,
        "parametros": {n: {"tipo": s.tipo, "obligatorio": s.obligatorio,
                           **({"opciones": list(s.opciones)} if s.opciones else {})}
                       for n, s in _esquema(d).items()},
    } for d in ACCIONES.values()]


# =============================================================== fachada


class _EscritorPrestado:
    """El lease de la sesión Desktop en curso: se usa mientras siga vigente,
    nunca se vuelve a adquirir ni se libera aquí (lo libera la sesión)."""

    def __init__(self, escritor):
        self._escritor = escritor

    @property
    def vigente(self) -> bool:
        return bool(self._escritor.vigente)

    def adquirir(self) -> bool:
        return self.vigente

    def cerrar(self) -> None:
        pass


@dataclass
class DerivadosLote:
    """Pasos derivados acumulados de un lote atómico (ver
    :meth:`CapaAccionesOperacionales.derivados_diferidos`)."""
    reconciliar: bool = False
    reconciliar_global: bool = False
    guias_reconciliar: set = field(default_factory=set)
    retirar: list = field(default_factory=list)
    guias_revalidar: set = field(default_factory=set)
    guias_mobile: set = field(default_factory=set)
    reporte: bool = False
    cierres_destino: list = field(default_factory=list)
    tokens: list = field(default_factory=list)
    acciones: list = field(default_factory=list)
    ids_antes: set = field(default_factory=set)
    guias: set = field(default_factory=set)
    actor: str = ""


# Acciones cuyo propio resultado depende de la reconciliación o del reporte
# (fallan cerradas si no quedan): siempre completan sus derivados en el acto.
_ACCIONES_DERIVADOS_INMEDIATOS = frozenset({"DOCUMENTO_CORREGIR_PLANTA_ORIGEN", "DOCUMENTO_RECALCULAR_RUTA"})


class CapaAccionesOperacionales:
    """Única puerta de escritura operacional para agentes."""

    def __init__(self, raiz_atlas: str | Path, *, reloj=lambda: datetime.now(timezone.utc),
                 proveedor_rutas=None, proveedor_rutas_fallback=None, ttl_preview: timedelta = TTL_PREVIEW,
                 fabrica_escritor: Callable[[], object | None] = lease_desde_entorno):
        self.raiz = Path(raiz_atlas)
        self._fabrica_escritor = fabrica_escritor
        self._reloj = reloj
        self._ttl = ttl_preview
        self._ctx = _Contexto(self.raiz, reloj, proveedor_rutas, proveedor_rutas_fallback)
        self._ruta_registro = self._ctx.actual / NOMBRE_REGISTRO
        self._antes_de_publicar_reporte: Callable[[str, str], None] | None = None
        self._diferidos: DerivadosLote | None = None
        self._previews_agrupados: dict[str, dict] | None = None

    @contextlib.contextmanager
    def previews_agrupados(self):
        """Vista previa de un lote: los previews ejecutables se acumulan y se
        registran en UNA escritura al salir (antes, una por acción: en la raíz
        de trabajo cada una es una publicación custodiada). Si el llamador
        vacía el diccionario (lote rechazado), no se escribe nada."""
        if self._previews_agrupados is not None:
            yield self._previews_agrupados
            return
        self._previews_agrupados = {}
        try:
            yield self._previews_agrupados
            if self._previews_agrupados:
                with _bloqueo_acciones(self._ctx.actual, esperar=True):
                    registro = self._leer_registro()
                    registro.setdefault("previews", {}).update(self._previews_agrupados)
                    self._guardar_registro(registro)
        finally:
            self._previews_agrupados = None

    # ------------------------------------------------------ derivados de lote

    @contextlib.contextmanager
    def derivados_diferidos(self):
        """P0 redundancia en correcciones. Sólo para un lote atómico que corre
        en la copia aislada de :mod:`atlas_core.transaccion_lote`: cada acción
        se aplica, se respalda y se audita como siempre, pero la reconciliación
        de bandeja, la revalidación de guías, la convergencia Mobile, el reporte
        de viajes y el cierre de tarjetas de destino se acumulan y corren UNA
        vez, sobre el estado final conjunto, en
        :meth:`completar_derivados_diferidos`. Nada intermedio sale de la copia
        (el lote se publica entero o no se publica), así que no hay un estado
        visible con derivados atrasados. Caso real 485469: cinco acciones de la
        misma guía regeneraban cinco reportes y reconciliaban cinco veces."""
        if self._diferidos is not None:
            raise RuntimeError("ya hay un lote con derivados diferidos en curso")
        self._diferidos = DerivadosLote()
        try:
            yield self._diferidos
        finally:
            self._diferidos = None

    def _difiere(self, definicion: "DefinicionAccion", preview: dict) -> bool:
        return (self._diferidos is not None and definicion.nombre not in _ACCIONES_DERIVADOS_INMEDIATOS
                and not preview.get("confirmacion_recuperable"))

    def completar_derivados_diferidos(self, diferidos: DerivadosLote) -> dict:
        """Ejecuta una sola vez los pasos derivados del lote, en el mismo orden
        que una acción individual: reconciliación (focal en la unión de guías,
        global si alguna acción la pedía global), segunda pasada de la red de
        seguridad, revalidación de guías, convergencia Mobile, reporte y cierre
        de tarjetas de destino. Deja el resumen en el asiento de cada acción."""
        resumen: dict[str, object] = {"tokens": list(diferidos.tokens), "acciones": list(diferidos.acciones)}
        if not diferidos.tokens:
            return resumen
        guias_objetivo = None if diferidos.reconciliar_global else (set(diferidos.guias_reconciliar) or None)
        resumen["reconciliacion"] = self._reconciliar(guias_objetivo=guias_objetivo) if diferidos.reconciliar else None
        red: list[str] = []
        for retirar in diferidos.retirar:
            red += _retirar_obsoletas_por_campo(self._ctx, *retirar)
        resumen["retiradas_por_red_de_seguridad"] = red
        resumen["revalidacion_guias"] = self._revalidar_guias(set(diferidos.guias_revalidar))
        resumen["mobile"] = self._converger_guias(
            set(diferidos.guias_mobile),
            traza={"origen": "ACCION_OPERACIONAL", "accion": "LOTE:" + ",".join(diferidos.acciones),
                   "token": diferidos.tokens[-1], "tokens": list(diferidos.tokens), "actor": diferidos.actor,
                   "confirmado_por": self._ctx.confirmado_por},
        ) if diferidos.guias_mobile else None
        resumen["reporte"] = self._regenerar_reporte() if diferidos.reporte else None
        cerradas: list[str] = []
        for archivo in diferidos.cierres_destino:
            cerradas += self._cerrar_tarjetas_destino(archivo)
        ids_final = self._ids_decisiones_guias(diferidos.guias)
        resumen["decisiones_retiradas"] = sorted((diferidos.ids_antes - ids_final) | set(cerradas))
        resumen["decisiones_nuevas"] = sorted(ids_final - diferidos.ids_antes)
        registro = self._leer_registro()
        publico_lote = {k: v for k, v in resumen.items() if k != "acciones"}
        for asiento in registro.get("auditoria", []):
            if asiento.get("token") in diferidos.tokens and asiento.get("resultado") == "APLICADA":
                asiento.setdefault("resultado_publico", {})["derivados_lote"] = publico_lote
        self._guardar_registro(registro)
        return resumen

    # ------------------------------------------------------------ registro

    def _leer_registro(self) -> dict:
        registro = _leer_json(self._ruta_registro, None)
        if registro is None:
            return {"schema_version": SCHEMA_VERSION, "previews": {}, "auditoria": []}
        if registro.get("schema_version") != SCHEMA_VERSION:
            raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "registro de acciones con versión desconocida")
        return registro

    def _guardar_registro(self, registro: dict) -> None:
        ahora = self._reloj()
        registro["previews"] = {
            t: v for t, v in registro.get("previews", {}).items()
            if v.get("estado") == "PREVIEW" and (v.get("publicacion_iniciada") or v.get("confirmacion_recuperable")
                                                    or datetime.fromisoformat(v["expira_en"]) > ahora)
        }
        escribir_json_atomico(self._ruta_registro, registro)

    def auditoria(self) -> list[dict]:
        return list(self._leer_registro().get("auditoria", []))

    def _huellas_publicacion(self) -> dict[str, str | None]:
        rutas = {k: self._ctx.archivos[k] for k in ("dataset", "ledger_decisiones", "bandeja")}
        rutas["estado_operacion"] = self._ctx.actual / "estado_operacion.json"
        return {clave: _huella_archivo(ruta) for clave, ruta in rutas.items()}

    @staticmethod
    def _verificar_sin_otra_publicacion(registro: dict, token: str) -> None:
        if any(t != token and isinstance(v, dict) and
               (v.get("publicacion_iniciada") or v.get("confirmacion_recuperable"))
               for t, v in registro.get("previews", {}).items()):
            raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "otra publicación documental sigue interrumpida")

    def inspeccionar_publicacion_interrumpida(self, token: str) -> dict:
        """Identifica diferencias y comprueba el asiento, sin modificar archivos.

        Una huella distinta no prueba quién hizo el cambio: el resultado no
        autoriza restaurar ni completar una publicación parcialmente escrita.
        """
        try:
            with _bloqueo_acciones(self._ctx.actual):
                registro = self._leer_registro()
                previas = [a for a in registro.get("auditoria", []) if a.get("token") == token]
                if len(previas) > 1:
                    raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "auditoría duplicada para el token")
                if previas:
                    return {"estado": "AUDITADA", "token": token, "auditoria_id": previas[0].get("auditoria_id")}
                preview = registro.get("previews", {}).get(token)
                marca = (preview.get("publicacion_iniciada") or preview.get("confirmacion_recuperable")) if isinstance(preview, dict) else None
                if not isinstance(marca, dict) or not isinstance(marca.get("huellas_antes"), dict):
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "no hay huellas previas verificables")
                anteriores = marca["huellas_antes"]
                actuales = self._huellas_publicacion()
                if set(anteriores) != set(actuales):
                    raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "las huellas previas están incompletas")
                ledger = _leer_json(self._ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
                if not isinstance(ledger, dict) or not isinstance(ledger.get("aplicaciones"), list):
                    raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "ledger documental inválido")
                entradas = [e for e in ledger["aplicaciones"] if isinstance(e, dict)
                            and e.get("decision_id") == f"ACCION_OPERACIONAL:{token}"]
                entidad = preview.get("entidad") or {}
                propuesto = preview.get("valor_propuesto") or {}
                if not isinstance(entidad, dict) or not isinstance(propuesto, dict):
                    raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "preview documental inválido")
                esperadas = {"DOCUMENTO_CORREGIR_NUMERO_GUIA": "CORREGIR_NUMERO_GUIA",
                             "DOCUMENTO_ASIGNAR_OBRA": "CORREGIR_CAMPO",
                             "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL": "CORREGIR_DESTINO_OPERACIONAL",
                             "DOCUMENTO_CORREGIR_PLANTA_ORIGEN": "CORREGIR_PLANTA_ORIGEN",
                             "DOCUMENTO_CORREGIR_CAMPO": "CORREGIR_CAMPO"}
                accion = preview.get("accion")
                if accion not in esperadas:
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "acción documental no admitida")
                conflictos = []
                from atlas_core.decisiones_pendientes import _actor_es_humano
                confirmante = marca.get("confirmado_por")
                if not isinstance(confirmante, str) or not _confirmante_humano(confirmante, origen=marca.get("origen")):
                    conflictos.append("CONFIRMACION_HUMANA_NO_VERIFICABLE")
                if len(entradas) > 1:
                    conflictos.append("TOKEN_DUPLICADO_EN_LEDGER")
                for entrada in entradas:
                    documento = entrada.get("documento") or {}
                    guia_esperada = propuesto.get("numero_guia") if accion == "DOCUMENTO_CORREGIR_NUMERO_GUIA" else entidad.get("numero_guia")
                    if (not isinstance(documento, dict) or documento.get("archivo") != entidad.get("id")
                            or str(documento.get("numero_guia") or "") != str(guia_esperada or "")
                            or str(documento.get("numero_transporte") or "") != str(entidad.get("numero_transporte") or "")
                            or entrada.get("actor") != marca.get("actor")
                            or entrada.get("confirmado_por") != marca.get("confirmado_por")):
                        conflictos.append("IDENTIDAD_O_CONFIRMACION_NO_COINCIDE")
                    if (entrada.get("accion") != esperadas[accion]
                            or (accion == "DOCUMENTO_CORREGIR_NUMERO_GUIA" and
                                (entrada.get("campo") != "numero_guia" or entrada.get("valor_corregido") != propuesto.get("numero_guia")))
                            or (accion == "DOCUMENTO_ASIGNAR_OBRA" and
                                (entrada.get("campo") != "obra_destino" or entrada.get("valor_corregido") != propuesto.get("obra_destino")))
                            or (accion == "DOCUMENTO_CORREGIR_CAMPO" and
                                (entrada.get("campo") != entidad.get("campo")
                                 or entrada.get("valor_corregido") != propuesto.get(entidad.get("campo"))))
                            or (accion == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL" and
                                entrada.get("destino_operacional") != propuesto)
                            or (accion == "DOCUMENTO_CORREGIR_PLANTA_ORIGEN" and
                                entrada.get("origen_confirmado") != propuesto)):
                        conflictos.append("ACCION_O_VALOR_NO_COINCIDE")
                archivos = {k: {"antes": anteriores[k], "actual": actuales[k],
                                 "estado": "SIN_CAMBIOS" if anteriores[k] == actuales[k] else "MODIFICADO"}
                            for k in actuales}
                return {"estado": "CONFLICTO" if conflictos else "INTERRUMPIDA", "token": token,
                        "archivos": archivos, "entradas_ledger": len(entradas), "conflictos": conflictos}
        except ErrorAccionOperacional as error:
            return _rechazo(error, token=str(token))
        except SesionOcupadaError as error:
            return _rechazo(ErrorAccionOperacional("SESION_OCUPADA", str(error)), token=str(token))

    def recuperar_publicacion_sin_cambios(self, token: str) -> dict:
        """Reintenta una confirmación interrumpida sólo si no dejó efectos.

        Nunca restaura snapshots ni interpreta cambios de otros escritores.
        La confirmación original se registra antes de reanudar y el preview
        vuelve a pasar las precondiciones normales.
        """
        try:
            with _bloqueo_acciones(self._ctx.actual):
                registro = self._leer_registro()
                self._verificar_sin_otra_publicacion(registro, token)
                previa = next((a for a in registro.get("auditoria", []) if a.get("token") == token), None)
                if previa:
                    return {**previa["resultado_publico"], "idempotente": True}
                preview = registro.get("previews", {}).get(token)
                marca = (preview.get("publicacion_iniciada") or preview.get("confirmacion_recuperable")) if isinstance(preview, dict) else None
                if not isinstance(marca, dict) or not isinstance(marca.get("huellas_antes"), dict):
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "no hay huellas previas verificables")
                actor, confirmante, origen = marca.get("actor"), marca.get("confirmado_por"), marca.get("origen")
                from atlas_core.decisiones_pendientes import _actor_es_humano
                if not isinstance(actor, str) or not isinstance(confirmante, str) or not _confirmante_humano(confirmante, origen=origen) or origen not in ORIGENES:
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "falta la confirmación humana original verificable")
                if marca["huellas_antes"] != self._huellas_publicacion():
                    raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "hay archivos modificados; no se restaura ni desbloquea")
                ledger = _leer_json(self._ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
                if not isinstance(ledger, dict) or not isinstance(ledger.get("aplicaciones"), list):
                    raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "ledger documental inválido")
                if any(isinstance(e, dict) and e.get("decision_id") == f"ACCION_OPERACIONAL:{token}"
                       for e in ledger["aplicaciones"]):
                    raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "la decisión ya figura en el ledger")
                preview["confirmacion_recuperable"] = marca
                preview.pop("publicacion_iniciada", None)
                self._guardar_registro(registro)
                return self._ejecutar_bloqueado(token, actor=actor, confirmado_por=confirmante, origen=origen,
                                                autorizacion_sensible=False, accion_esperada=preview["accion"],
                                                recuperando=True)
        except ErrorAccionOperacional as error:
            return _rechazo(error, token=str(token))
        except SesionOcupadaError as error:
            return _rechazo(ErrorAccionOperacional("SESION_OCUPADA", str(error)), token=str(token))

    # ------------------------------------- cierre con efecto ya confirmado
    #
    # P0 02/12 (guía 492737, token d236fae0): una publicación documental
    # quedó con `publicacion_iniciada` sin asiento en ledger ni auditoría y,
    # después, una persona dejó el mismo efecto confirmado por otra vía
    # (decisión de Revisión). Las recuperaciones anteriores sólo actúan con
    # huellas idénticas o salida canónica byte a byte, imposible tras
    # escrituras legítimas posteriores, y la marca detenía toda lectura B1.
    #
    # Este cierre NO reaplica ni declara aplicada la acción original: sólo
    # verifica, con el planificador de la propia acción y evidencia
    # independiente, que su efecto completo ya existe, y lo registra en una
    # sección propia (`cierres_publicacion`) con el preview íntegro, la marca,
    # el respaldo y la evidencia. Exige confirmación humana explícita.

    _CIERRE_ACCIONES = frozenset({"DOCUMENTO_ASIGNAR_OBRA", "DOCUMENTO_CORREGIR_CAMPO"})
    # Campo documental -> columna del reporte de viajes que lo publica.
    _CIERRE_COLUMNA_REPORTE = {"obra_destino": "obras_destino"}

    def _evidencia_efecto_confirmado(self, registro: dict, token: str) -> dict:
        """Dentro del lock de acciones. Lanza ErrorAccionOperacional si falta
        cualquier condición; devuelve la evidencia verificada."""
        from atlas_core.decisiones_pendientes import _actor_es_humano
        if any(isinstance(a, dict) and a.get("token") == token for a in registro.get("auditoria", [])):
            raise ErrorAccionOperacional("CIERRE_NO_APLICABLE", "el token ya tiene auditoría: no está interrumpido")
        preview = registro.get("previews", {}).get(token)
        marca = (preview.get("publicacion_iniciada") or preview.get("confirmacion_recuperable")) if isinstance(preview, dict) else None
        if not isinstance(marca, dict):
            raise ErrorAccionOperacional("CIERRE_NO_APLICABLE", "no hay una publicación interrumpida con ese token")
        accion = preview.get("accion")
        if accion not in self._CIERRE_ACCIONES:
            raise ErrorAccionOperacional("CIERRE_NO_APLICABLE", f"cierre no admitido para {accion}")
        entidad, propuesto = preview.get("entidad") or {}, preview.get("valor_propuesto") or {}
        campo = str(entidad.get("campo") or "")
        if campo not in self._CIERRE_COLUMNA_REPORTE or campo not in propuesto:
            raise ErrorAccionOperacional("CIERRE_NO_APLICABLE", f"campo {campo or '?'} sin verificación de reporte")
        valor = str(propuesto[campo])
        ledger = _leer_json(self._ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
        if not isinstance(ledger, dict) or not isinstance(ledger.get("aplicaciones"), list):
            raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "ledger documental inválido")
        if any(isinstance(e, dict) and e.get("decision_id") == f"ACCION_OPERACIONAL:{token}" for e in ledger["aplicaciones"]):
            raise ErrorAccionOperacional("CIERRE_NO_APLICABLE",
                                         "la acción dejó asiento en el ledger: corresponde la recuperación de la propia acción")
        faltas: list[str] = []
        # 1) El planificador de la acción, con sus parámetros originales, no
        #    tiene nada que aplicar sobre el estado actual.
        plan = self._planificar(self._definicion(accion), dict(preview.get("parametros") or {}))
        if not plan.sin_cambios:
            faltas.append("PLAN_CON_CAMBIOS")
        for clave in ("id", "numero_guia", "numero_transporte", "campo"):
            if str(plan.entidad.get(clave) or "") != str(entidad.get(clave) or ""):
                faltas.append(f"ENTIDAD_DISTINTA:{clave}")
        if str(plan.valor_actual.get(campo, "")) != valor:
            faltas.append("VALOR_ACTUAL_DISTINTO")
        if accion == "DOCUMENTO_ASIGNAR_OBRA" and str(plan.entidad.get("obra_id") or "") != str(propuesto.get("obra_id") or ""):
            faltas.append("OBRA_DISTINTA")
        # 2) Ninguna decisión pendiente pregunta todavía por el valor anterior.
        if (plan.afectados or {}).get("decisiones_obsoletas"):
            faltas.append("DECISIONES_PENDIENTES_DEL_CAMPO")
        # 3) Una persona dejó el valor protegido en el ledger para ESTE documento.
        protectoras = []
        for e in ledger["aplicaciones"]:
            documento = e.get("documento") if isinstance(e, dict) else None
            if (not isinstance(documento, dict) or documento.get("archivo") != entidad.get("id")
                    or str(documento.get("numero_guia") or "") != str(entidad.get("numero_guia") or "")
                    or not _actor_es_humano(str(e.get("actor") or ""))):
                continue
            fija_valor = e.get("campo") == campo and str(e.get("valor_corregido") or "") == valor
            fija_obra = (accion == "DOCUMENTO_ASIGNAR_OBRA" and campo == "obra_destino"
                         and str(e.get("obra_id") or "") == str(propuesto.get("obra_id") or ""))
            if fija_valor or fija_obra:
                protectoras.append({k: e.get(k) for k in ("decision_id", "tipo", "accion", "actor", "fecha",
                                                          "obra_id", "campo", "valor_corregido")})
        if not protectoras:
            faltas.append("SIN_PROTECCION_HUMANA_EN_LEDGER")
        # 4) El reporte vigente publica el valor en el viaje del documento.
        estado = _leer_json(self._ctx.actual / "estado_operacion.json", {})
        reporte = str((estado or {}).get("reporte_vigente") or "") if isinstance(estado, dict) else ""
        columna = self._CIERRE_COLUMNA_REPORTE[campo]
        filas_reporte: list[dict] = []
        viajes = self.raiz / reporte / "viajes.csv" if reporte else None
        if viajes is not None and viajes.is_file():
            with viajes.open("r", newline="", encoding="utf-8-sig") as archivo:
                filas_reporte = [f for f in csv.DictReader(archivo, delimiter=";")
                                 if str(f.get("numero_transporte") or "") == str(entidad.get("numero_transporte") or "")]
        if not filas_reporte or not all(
                valor in {x.strip() for x in str(f.get(columna) or "").split("|")} for f in filas_reporte):
            faltas.append("REPORTE_SIN_EL_VALOR")
        if faltas:
            raise ErrorAccionOperacional("EFECTO_NO_CONFIRMADO",
                                         "el efecto completo no está verificado: " + ", ".join(faltas))
        return {
            "plan_sin_cambios": True, "valor_vigente": {campo: valor}, "obra_id": propuesto.get("obra_id"),
            "protegido_por": protectoras, "reporte_vigente": reporte.replace("\\", "/"),
            "reporte_filas": [{k: f.get(k) for k in ("numero_transporte", "numeros_guia", columna)} for f in filas_reporte],
            "huellas_actuales": self._huellas_publicacion(),
        }

    def cerrar_publicacion_con_efecto_confirmado(self, token: str, *, confirmado_por: str = "",
                                                 origen: str = ORIGEN_HUMANO, aplicar: bool = False,
                                                 motivo: str = "") -> dict:
        """Previa (por defecto) o cierre de una publicación interrumpida cuyo
        efecto completo ya está confirmado por otra vía. Nunca escribe el
        dataset, el ledger ni la bandeja: sólo el registro de acciones."""
        token = str(token)
        escritor = None
        try:
            confirmado = str(confirmado_por or "").strip()
            if aplicar and (origen != ORIGEN_HUMANO or not _confirmante_humano(confirmado, origen=origen)):
                raise ErrorAccionOperacional("CONFIRMACION_REQUERIDA", "el cierre exige la confirmación de una persona")
            from atlas_core.desktop_operacion import escritor_de_sesion
            de_sesion = escritor_de_sesion()
            # Mismo criterio que la acción original (no exige escritor global):
            # el de la sesión Desktop si existe; si no, el de la fábrica; sin
            # ninguno, la guardia de la raíz protegida sigue impidiendo escribir.
            escritor = _EscritorPrestado(de_sesion) if de_sesion is not None else self._fabrica_escritor()
            if escritor is not None:
                if de_sesion is None and hasattr(escritor, "vincular_raiz"):
                    escritor.vincular_raiz(self.raiz)
                if not escritor.adquirir() or not escritor.vigente:
                    raise ErrorAccionOperacional("ESCRITOR_OCUPADO", "otro proceso tiene el escritor global; reintente")
                self._ctx.puede_escribir = lambda: escritor.vigente
            with _bloqueo_acciones(self._ctx.actual):
                registro = self._leer_registro()
                previo = next((c for c in registro.get("cierres_publicacion", [])
                               if isinstance(c, dict) and c.get("token") == token), None)
                if previo is not None:
                    return {"estado": "CERRADA_SIN_REAPLICAR", "token": token, "idempotente": True,
                            "cierre_id": previo.get("cierre_id")}
                evidencia = self._evidencia_efecto_confirmado(registro, token)
                preview = registro["previews"][token]
                if not aplicar:
                    return {"estado": "CIERRE_VERIFICABLE", "token": token, "accion": preview.get("accion"),
                            "entidad": preview.get("entidad"), "valor_propuesto": preview.get("valor_propuesto"),
                            "marca": preview.get("publicacion_iniciada") or preview.get("confirmacion_recuperable"),
                            "evidencia": evidencia,
                            "consecuencia": "Se registra el cierre sin reaplicar; la acción original NO queda como aplicada."}
                cierre = {
                    "cierre_id": uuid.uuid4().hex, "token": token, "accion": preview.get("accion"),
                    "resultado": "CERRADA_SIN_REAPLICAR", "motivo": "EFECTO_CONFIRMADO_POR_OTRA_VIA",
                    "detalle": str(motivo or "")[:500], "confirmado_por": confirmado, "origen": origen,
                    "fecha": self._reloj().astimezone(timezone.utc).isoformat(), "accion_original_aplicada": False,
                    "preview": json.loads(json.dumps(preview)), "evidencia": evidencia,
                }
                registro.setdefault("cierres_publicacion", []).append(cierre)
                del registro["previews"][token]
                self._guardar_registro(registro)
                return {"estado": "CERRADA_SIN_REAPLICAR", "token": token, "cierre_id": cierre["cierre_id"],
                        "accion": cierre["accion"], "evidencia": evidencia, "idempotente": False}
        except ErrorAccionOperacional as error:
            return _rechazo(error, token=token)
        except SesionOcupadaError as error:
            return _rechazo(ErrorAccionOperacional("SESION_OCUPADA", str(error)), token=token)
        finally:
            self._ctx.puede_escribir = None
            if escritor is not None:
                escritor.cerrar()

    def _respaldo_verificado(self, marca: dict, clave: str) -> Path:
        base = marca.get("respaldo")
        huellas = marca.get("huellas_antes") or {}
        if not isinstance(base, str) or not base or not huellas.get(clave):
            raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", f"sin respaldo de {clave}")
        segura = (self.raiz / "respaldos" / "acciones_operacionales").resolve()
        ruta = (self.raiz / base / self._ctx.archivos[clave].name).resolve()
        if not ruta.is_relative_to(segura) or not ruta.is_file() or _huella_archivo(ruta) != huellas[clave]:
            raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", f"respaldo de {clave} no verificable")
        return ruta

    def _huella_dataset_corregido(self, preview: dict, marca: dict) -> str:
        accion = preview.get("accion")
        if accion == "DOCUMENTO_CORREGIR_NUMERO_GUIA":
            campo = "numero_guia"
        elif accion == "DOCUMENTO_ASIGNAR_OBRA" and (preview.get("parametros") or {}).get("conservar_estado") is True:
            campo = "obra_destino"
        else:
            raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "acción documental no admitida")
        entidad, antes, despues = preview.get("entidad"), preview.get("valor_actual"), preview.get("valor_propuesto")
        if not all(isinstance(x, dict) for x in (entidad, antes, despues)):
            raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "preview documental inválido")
        respaldo = self._respaldo_verificado(marca, "dataset")
        from atlas_core.procesamiento_masivo import COLUMNAS
        from atlas_core.texto_unicode import sanear_filas_csv
        with respaldo.open("r", encoding="utf-8-sig", newline="") as original:
            lector = csv.DictReader(original, delimiter=";")
            if lector.fieldnames != list(COLUMNAS):
                raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "columnas del respaldo no coinciden")
            filas = list(lector)
        candidatas = [f for f in filas if f.get("archivo") == entidad.get("id")]
        if len(candidatas) != 1:
            raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "identidad documental ambigua")
        fila = candidatas[0]
        if (fila.get("numero_guia") != entidad.get("numero_guia")
                or fila.get("numero_transporte") != entidad.get("numero_transporte")
                or fila.get(campo) != antes.get(campo) or not isinstance(despues.get(campo), str)):
            raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "identidad o valor anterior no coincide")
        _fila_documental_corregida(fila, campo, antes, despues)
        sanear_filas_csv(filas)
        salida = io.StringIO(newline="")
        escritor = csv.DictWriter(salida, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows(filas)
        return hashlib.sha256(salida.getvalue().encode("utf-8-sig")).hexdigest()

    def _restaurar_respaldo_verificado(self, origen: Path, destino: Path, huella: str) -> None:
        temporal = None
        try:
            with tempfile.NamedTemporaryFile(dir=destino.parent, prefix=".recuperacion_b1_", delete=False) as archivo:
                temporal = Path(archivo.name)
                with origen.open("rb") as fuente:
                    shutil.copyfileobj(fuente, archivo)
                archivo.flush()
                os.fsync(archivo.fileno())
            if _huella_archivo(temporal) != huella:
                raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "respaldo cambió durante la copia")
            os.replace(temporal, destino)
        finally:
            if temporal is not None:
                temporal.unlink(missing_ok=True)

    def recuperar_folio_obra_tras_ledger(self, token: str) -> dict:
        """Reanuda folio u obra con ledger y, opcionalmente, bandeja escritos.

        Sólo revierte archivos que coinciden exactamente con el resultado
        canónico de ESTE token. Los cuatro recursos se verifican antes de la
        primera escritura y cada estado intermedio admite un nuevo intento.
        """
        try:
            with _bloqueo_acciones(self._ctx.actual):
                registro = self._leer_registro()
                self._verificar_sin_otra_publicacion(registro, token)
                previa = next((a for a in registro.get("auditoria", []) if a.get("token") == token), None)
                if previa:
                    return {**previa["resultado_publico"], "idempotente": True}
                preview = registro.get("previews", {}).get(token)
                marca = (preview.get("publicacion_iniciada") or preview.get("confirmacion_recuperable")) if isinstance(preview, dict) else None
                if not isinstance(marca, dict) or not isinstance(marca.get("huellas_antes"), dict):
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "sin huellas verificables")
                actor, confirmante, origen = marca.get("actor"), marca.get("confirmado_por"), marca.get("origen")
                from atlas_core.decisiones_pendientes import _actor_es_humano, NOMBRE_LOCK_DECISIONES_PENDIENTES
                if (not isinstance(actor, str) or not isinstance(confirmante, str) or not _confirmante_humano(confirmante, origen=origen)
                        or origen not in ORIGENES):
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "confirmación humana no verificable")
                accion = preview.get("accion")
                if accion not in {"DOCUMENTO_CORREGIR_NUMERO_GUIA", "DOCUMENTO_ASIGNAR_OBRA"}:
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "acción no admitida")
                entidad, antes, despues = preview.get("entidad"), preview.get("valor_actual"), preview.get("valor_propuesto")
                parametros, afectados = preview.get("parametros"), preview.get("afectados")
                if not all(isinstance(x, dict) for x in (entidad, antes, despues, parametros, afectados)):
                    raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "preview documental inválido")
                huellas = marca["huellas_antes"]
                dataset_esperado = self._huella_dataset_corregido(preview, marca)
                respaldo_ledger = self._respaldo_verificado(marca, "ledger_decisiones")
                anterior_ledger = _leer_json(respaldo_ledger, None)
                if not isinstance(anterior_ledger, dict) or not isinstance(anterior_ledger.get("aplicaciones"), list):
                    raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "respaldo de ledger inválido")
                tarjetas = afectados.get("tarjetas_trasladadas") or []
                if not isinstance(tarjetas, list):
                    raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "tarjetas del preview inválidas")
                respaldo_bandeja = self._respaldo_verificado(marca, "bandeja") if tarjetas else None
                bandeja_esperada = None
                if tarjetas:
                    contenido = _leer_json(respaldo_bandeja, None)
                    if not isinstance(contenido, dict):
                        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "respaldo de bandeja inválido")
                    clave = "decisiones" if isinstance(contenido.get("decisiones"), list) else "decisions"
                    if not isinstance(contenido.get(clave), list):
                        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "decisiones de bandeja inválidas")
                    por_id = {t["decision_id"]: t for t in tarjetas if isinstance(t, dict) and "decision_id" in t and "decision_id_nuevo" in t}
                    if len(por_id) != len(tarjetas):
                        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "tarjetas duplicadas o incompletas")
                    vistas = set()
                    for decision in contenido[clave]:
                        traslado = por_id.get(str(decision.get("decision_id", ""))) if isinstance(decision, dict) else None
                        if traslado is not None:
                            if (decision.get("documento") or {}).get("archivo") != entidad.get("id"):
                                raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "tarjeta de otro documento")
                            decision["documento"] = {**decision["documento"], "numero_guia": despues.get("numero_guia")}
                            decision["decision_id"] = traslado["decision_id_nuevo"]
                            vistas.add(traslado["decision_id"])
                    if vistas != set(por_id):
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "bandeja de respaldo no coincide")
                    bandeja_esperada = hashlib.sha256((json.dumps(contenido, ensure_ascii=False, indent=2) + "\n").encode("utf-8")).hexdigest()
                with bloqueo_sesion(self._ctx.actual, "revalidacion_dataset"), bloqueo_sesion(self._ctx.actual, "aplicar_decision_obra"), bloqueo_sesion(self._ctx.actual, NOMBRE_LOCK_DECISIONES_PENDIENTES):
                    actuales = self._huellas_publicacion()
                    if set(actuales) != set(huellas) or actuales["estado_operacion"] != huellas["estado_operacion"]:
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "estado del reporte no verificable")
                    if actuales["dataset"] not in {huellas["dataset"], dataset_esperado}:
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "dataset con cambios ajenos")
                    if actuales["bandeja"] != huellas["bandeja"] and (not tarjetas or actuales["bandeja"] != bandeja_esperada):
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "bandeja con cambios ajenos")
                    if actuales["ledger_decisiones"] != huellas["ledger_decisiones"]:
                        ledger = _leer_json(self._ctx.archivos["ledger_decisiones"], None)
                        if not isinstance(ledger, dict) or not isinstance(ledger.get("aplicaciones"), list) or len(ledger["aplicaciones"]) != len(anterior_ledger["aplicaciones"]) + 1:
                            raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "ledger con cambios ajenos")
                        entrada = ledger["aplicaciones"][-1]
                        if not isinstance(entrada, dict) or not isinstance(entrada.get("fecha"), str):
                            raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "fecha del asiento no verificable")
                        try:
                            if datetime.fromisoformat(entrada["fecha"]) < datetime.fromisoformat(str(marca.get("fecha") or "")):
                                raise ValueError("fecha anterior")
                        except (ValueError, TypeError):
                            raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "fecha del asiento no verificable") from None
                        campo = "numero_guia" if accion == "DOCUMENTO_CORREGIR_NUMERO_GUIA" else "obra_destino"
                        guia_ledger = despues[campo] if campo == "numero_guia" else entidad.get("numero_guia")
                        esperado = {"decision_id": f"ACCION_OPERACIONAL:{token}", "tipo": TIPO_LEDGER_CORRECCION,
                                    "accion": "CORREGIR_NUMERO_GUIA" if campo == "numero_guia" else "CORREGIR_CAMPO",
                                    "actor": actor, "confirmado_por": confirmante, "fecha": entrada["fecha"],
                                    "documento": {"archivo": entidad.get("id"), "numero_guia": guia_ledger,
                                                  "numero_transporte": entidad.get("numero_transporte")},
                                    "campo": campo, "valor_documental": antes.get(campo),
                                    "valor_corregido": despues.get(campo), "referencia": str(parametros.get("referencia", ""))}
                        esperado_ledger = {**anterior_ledger, "aplicaciones": [*anterior_ledger["aplicaciones"], esperado]}
                        hash_esperado = hashlib.sha256((json.dumps(esperado_ledger, ensure_ascii=False, indent=2) + "\n").encode("utf-8")).hexdigest()
                        if ledger != esperado_ledger or actuales["ledger_decisiones"] != hash_esperado:
                            raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "ledger no coincide con el token")
                    if actuales["bandeja"] != huellas["bandeja"]:
                        self._restaurar_respaldo_verificado(respaldo_bandeja, self._ctx.archivos["bandeja"], huellas["bandeja"])
                    if actuales["ledger_decisiones"] != huellas["ledger_decisiones"]:
                        self._restaurar_respaldo_verificado(respaldo_ledger, self._ctx.archivos["ledger_decisiones"], huellas["ledger_decisiones"])
                return self.recuperar_dataset_antes_del_ledger(token)
        except ErrorAccionOperacional as error:
            return _rechazo(error, token=str(token))
        except SesionOcupadaError as error:
            return _rechazo(ErrorAccionOperacional("SESION_OCUPADA", str(error)), token=str(token))

    def recuperar_dataset_antes_del_ledger(self, token: str) -> dict:
        """Recupera exclusivamente el corte posterior al CSV y anterior al ledger.

        Rechaza cualquier cambio que no coincida byte por byte con la salida
        canónica esperada. El CSV se restaura bajo el lock común del dataset;
        después se reejecuta el preview confirmado por la vía oficial.
        """
        try:
            with _bloqueo_acciones(self._ctx.actual):
                registro = self._leer_registro()
                self._verificar_sin_otra_publicacion(registro, token)
                previa = next((a for a in registro.get("auditoria", []) if a.get("token") == token), None)
                if previa:
                    return {**previa["resultado_publico"], "idempotente": True}
                preview = registro.get("previews", {}).get(token)
                marca = (preview.get("publicacion_iniciada") or preview.get("confirmacion_recuperable")) if isinstance(preview, dict) else None
                if not isinstance(marca, dict) or not isinstance(marca.get("huellas_antes"), dict):
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "sin huellas verificables")
                actor, confirmante, origen = marca.get("actor"), marca.get("confirmado_por"), marca.get("origen")
                from atlas_core.decisiones_pendientes import _actor_es_humano
                if (not isinstance(actor, str) or not isinstance(confirmante, str) or not _confirmante_humano(confirmante, origen=origen)
                        or origen not in ORIGENES):
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "confirmación humana no verificable")
                if marca["huellas_antes"] == self._huellas_publicacion():
                    return self.recuperar_publicacion_sin_cambios(token)
                accion = preview.get("accion")
                if accion == "DOCUMENTO_CORREGIR_NUMERO_GUIA":
                    campo = "numero_guia"
                elif accion == "DOCUMENTO_ASIGNAR_OBRA" and (preview.get("parametros") or {}).get("conservar_estado") is True:
                    campo = "obra_destino"
                else:
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "etapa o acción no admitida")
                entidad, antes, despues = preview.get("entidad"), preview.get("valor_actual"), preview.get("valor_propuesto")
                if not all(isinstance(x, dict) for x in (entidad, antes, despues)):
                    raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "preview documental inválido")
                directorio_respaldo = marca.get("respaldo")
                if not isinstance(directorio_respaldo, str) or not directorio_respaldo:
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "sin respaldo del dataset")
                base_segura = (self.raiz / "respaldos" / "acciones_operacionales").resolve()
                respaldo = (self.raiz / directorio_respaldo / self._ctx.archivos["dataset"].name).resolve()
                if not respaldo.is_relative_to(base_segura) or not respaldo.is_file():
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "respaldo fuera de la carpeta autorizada")
                huellas = marca["huellas_antes"]
                if _huella_archivo(respaldo) != huellas.get("dataset") or not huellas.get("dataset"):
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "respaldo no coincide con la huella previa")
                from atlas_core.procesamiento_masivo import COLUMNAS
                from atlas_core.texto_unicode import sanear_filas_csv
                with respaldo.open("r", encoding="utf-8-sig", newline="") as original:
                    lector = csv.DictReader(original, delimiter=";")
                    if lector.fieldnames != list(COLUMNAS):
                        raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "columnas del respaldo no coinciden")
                    filas = list(lector)
                candidatas = [f for f in filas if f.get("archivo") == entidad.get("id")]
                if len(candidatas) != 1:
                    raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "identidad documental ambigua")
                fila = candidatas[0]
                if (fila.get("numero_guia") != entidad.get("numero_guia")
                        or fila.get("numero_transporte") != entidad.get("numero_transporte")
                        or fila.get(campo) != antes.get(campo) or not isinstance(despues.get(campo), str)):
                    raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "identidad o valor anterior no coincide")
                _fila_documental_corregida(fila, campo, antes, despues)
                sanear_filas_csv(filas)
                salida = io.StringIO(newline="")
                escritor = csv.DictWriter(salida, fieldnames=COLUMNAS, delimiter=";", extrasaction="ignore")
                escritor.writeheader()
                escritor.writerows(filas)
                esperado = hashlib.sha256(salida.getvalue().encode("utf-8-sig")).hexdigest()
                with bloqueo_sesion(self._ctx.actual, "revalidacion_dataset"):
                    actuales = self._huellas_publicacion()
                    if (set(actuales) != set(huellas) or actuales["dataset"] != esperado
                            or any(actuales[k] != huellas[k] for k in actuales if k != "dataset")):
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "archivos distintos del estado esperado; no se sobrescriben")
                    temporal = None
                    try:
                        with tempfile.NamedTemporaryFile(dir=self._ctx.actual, prefix=".recuperacion_b1_", delete=False) as destino:
                            temporal = Path(destino.name)
                            with respaldo.open("rb") as fuente:
                                shutil.copyfileobj(fuente, destino)
                            destino.flush()
                            os.fsync(destino.fileno())
                        if _huella_archivo(temporal) != huellas["dataset"]:
                            raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "copia de respaldo no verificable")
                        os.replace(temporal, self._ctx.archivos["dataset"])
                    finally:
                        if temporal is not None:
                            temporal.unlink(missing_ok=True)
                return self.recuperar_publicacion_sin_cambios(token)
        except ErrorAccionOperacional as error:
            return _rechazo(error, token=str(token))
        except SesionOcupadaError as error:
            return _rechazo(ErrorAccionOperacional("SESION_OCUPADA", str(error)), token=str(token))

    def recuperar_destino_tras_ledger(self, token: str) -> dict:
        """Recupera el corte tras el ledger de destino si ningún otro archivo cambió."""
        try:
            with _bloqueo_acciones(self._ctx.actual):
                registro = self._leer_registro()
                self._verificar_sin_otra_publicacion(registro, token)
                previa = next((a for a in registro.get("auditoria", []) if a.get("token") == token), None)
                if previa:
                    return {**previa["resultado_publico"], "idempotente": True}
                preview = registro.get("previews", {}).get(token)
                marca = (preview.get("publicacion_iniciada") or preview.get("confirmacion_recuperable")) if isinstance(preview, dict) else None
                if not isinstance(marca, dict) or not isinstance(marca.get("huellas_antes"), dict):
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "sin huellas verificables")
                actor, confirmante, origen = marca.get("actor"), marca.get("confirmado_por"), marca.get("origen")
                from atlas_core.decisiones_pendientes import _actor_es_humano
                if (not isinstance(actor, str) or not isinstance(confirmante, str) or not _confirmante_humano(confirmante, origen=origen)
                        or origen not in ORIGENES):
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "confirmación humana no verificable")
                huellas = marca["huellas_antes"]
                if huellas == self._huellas_publicacion():
                    return self.recuperar_publicacion_sin_cambios(token)
                parametros = preview.get("parametros") or {}
                if preview.get("accion") != "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL" or parametros.get("conservar_estado") is not True:
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "sólo se admite destino sin recalcular ruta")
                base = marca.get("respaldo")
                if not isinstance(base, str) or not base:
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "sin respaldo del ledger")
                carpeta_segura = (self.raiz / "respaldos" / "acciones_operacionales").resolve()
                respaldo = (self.raiz / base / self._ctx.archivos["ledger_decisiones"].name).resolve()
                if not respaldo.is_relative_to(carpeta_segura) or not respaldo.is_file() or not huellas.get("ledger_decisiones"):
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "respaldo del ledger no disponible")
                if _huella_archivo(respaldo) != huellas["ledger_decisiones"]:
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "el respaldo del ledger no coincide")
                inspeccion = self.inspeccionar_publicacion_interrumpida(token)
                if inspeccion.get("estado") != "INTERRUMPIDA" or inspeccion.get("entradas_ledger") != 1:
                    raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "asiento de destino no verificable")
                from atlas_core.destino_operacional import TIPO
                with bloqueo_sesion(self._ctx.actual, "aplicar_decision_obra"):
                    actuales = self._huellas_publicacion()
                    if set(actuales) != set(huellas) or any(actuales[k] != huellas[k] for k in actuales if k != "ledger_decisiones"):
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "hay cambios ajenos; no se sobrescriben")
                    anterior = _leer_json(respaldo, None)
                    ledger = _leer_json(self._ctx.archivos["ledger_decisiones"], None)
                    if not isinstance(anterior, dict) or not isinstance(ledger, dict) or not isinstance(anterior.get("aplicaciones"), list) or not isinstance(ledger.get("aplicaciones"), list):
                        raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "ledger inválido")
                    entradas = ledger["aplicaciones"]
                    if len(entradas) != len(anterior["aplicaciones"]) + 1:
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "el ledger contiene otros cambios")
                    entrada = entradas[-1]
                    entidad = preview.get("entidad") or {}
                    fecha = entrada.get("fecha") if isinstance(entrada, dict) else None
                    if not isinstance(fecha, str):
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "fecha del asiento no verificable")
                    try:
                        if datetime.fromisoformat(fecha) < datetime.fromisoformat(str(marca.get("fecha") or "")):
                            raise ValueError("fecha anterior a la confirmación")
                    except (ValueError, TypeError):
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "fecha del asiento no verificable") from None
                    esperado = {"decision_id": f"ACCION_OPERACIONAL:{token}", "tipo": TIPO,
                                "accion": "CORREGIR_DESTINO_OPERACIONAL", "actor": actor,
                                "confirmado_por": confirmante, "fecha": fecha,
                                "documento": {"archivo": entidad.get("id"), "numero_guia": entidad.get("numero_guia"),
                                              "numero_transporte": entidad.get("numero_transporte")},
                                "destino_operacional": preview.get("valor_propuesto"),
                                "destino_anterior": preview.get("valor_actual"),
                                "referencia": str(parametros.get("referencia", "")),
                                "ruta_operacional": {"estado_ruta": "PENDIENTE"}, "conservar_estado_operacional": True}
                    esperado_ledger = {**anterior, "aplicaciones": [*anterior["aplicaciones"], esperado]}
                    serializado = (json.dumps(esperado_ledger, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
                    if ledger != esperado_ledger or hashlib.sha256(serializado).hexdigest() != actuales["ledger_decisiones"]:
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "el ledger difiere del resultado esperado")
                    temporal = None
                    try:
                        with tempfile.NamedTemporaryFile(dir=self._ctx.actual, prefix=".recuperacion_b1_", delete=False) as destino:
                            temporal = Path(destino.name)
                            with respaldo.open("rb") as fuente:
                                shutil.copyfileobj(fuente, destino)
                            destino.flush()
                            os.fsync(destino.fileno())
                        if _huella_archivo(temporal) != huellas["ledger_decisiones"]:
                            raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "copia del ledger no verificable")
                        os.replace(temporal, self._ctx.archivos["ledger_decisiones"])
                    finally:
                        if temporal is not None:
                            temporal.unlink(missing_ok=True)
                return self.recuperar_publicacion_sin_cambios(token)
        except ErrorAccionOperacional as error:
            return _rechazo(error, token=str(token))
        except SesionOcupadaError as error:
            return _rechazo(ErrorAccionOperacional("SESION_OCUPADA", str(error)), token=str(token))

    def _cerrar_tarjetas_destino(self, archivo: str) -> list[str]:
        """Una tarjeta de destino se cierra con la decisión humana del destino
        y un folio legible: sin folio sigue siendo el único modo de identificar
        el documento para completarlo. Las demás revisiones no se tocan."""
        from atlas_core.decisiones_pendientes import NOMBRE_LOCK_DECISIONES_PENDIENTES
        from atlas_core.destino_operacional import TIPO, TIPOS_TARJETA_DESTINO
        filas = [f for f in self._ctx._filas_sin_bloqueo() if f.get("archivo") == archivo]
        if len(filas) != 1 or not str(filas[0].get("numero_guia") or "").strip().isdigit():
            return []
        ledger = _leer_json(self._ctx.archivos["ledger_decisiones"], {})
        if not any(isinstance(a, dict) and a.get("tipo") == TIPO and (a.get("documento") or {}).get("archivo") == archivo
                   for a in ledger.get("aplicaciones") or []):
            return []
        if not self._ctx.archivos["bandeja"].is_file():
            return []
        with bloqueo_sesion(self._ctx.actual, NOMBRE_LOCK_DECISIONES_PENDIENTES):
            contenido = _leer_json(self._ctx.archivos["bandeja"], {})
            clave = "decisiones" if isinstance(contenido.get("decisiones"), list) else "decisions"
            decisiones = [d for d in contenido.get(clave) or [] if isinstance(d, dict)]
            cerradas = [d for d in decisiones if d.get("tipo") in TIPOS_TARJETA_DESTINO
                        and not (d.get("contexto") or {}).get("revision_ruta_destino_confirmado")
                        and (d.get("documento") or {}).get("archivo") == archivo]
            if cerradas:
                contenido[clave] = [d for d in decisiones if d not in cerradas]
                escribir_json_atomico(self._ctx.archivos["bandeja"], contenido)
        return [str(d.get("decision_id", "")) for d in cerradas]

    def _reconocer_reporte_publicado(self, registro: dict, preview: dict, marca: dict, token: str) -> dict | None:
        """Cierra la auditoría si el reporte vigente es el que preparó ESTE token.

        La carpeta se registra antes de publicar y es única por publicación:
        un puntero que la nombra no puede ser de otro escritor. Devuelve None
        si ese reporte no llegó a publicarse (siguen los otros caminos).
        """
        intento = marca.get("reporte_intento")
        if not isinstance(intento, dict) or not intento.get("reporte"):
            return None
        estado = _leer_json(self._ctx.actual / "estado_operacion.json", None)
        if not isinstance(estado, dict) or str(estado.get("reporte_vigente") or "").replace("\\", "/") != intento["reporte"]:
            return None
        huella = self._huellas_publicacion()["dataset"]
        if huella != intento.get("dataset_sha256") or estado.get("dataset_sha256") != huella:
            raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "el dataset ya no coincide con el reporte publicado")
        inspeccion = self.inspeccionar_publicacion_interrumpida(token)
        if inspeccion.get("estado") != "INTERRUMPIDA" or inspeccion.get("entradas_ledger") != 1:
            raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "asiento del reporte publicado no verificable")
        reporte = {"regenerado": True, "reporte": intento["reporte"], "reconocido_tras_corte": True}
        if preview["accion"] in _ACCIONES_CIERRAN_TARJETA_DESTINO:
            self._cerrar_tarjetas_destino(str((preview.get("entidad") or {}).get("id") or ""))
        return self._cerrar_recuperada(registro, preview, marca, token, {"reporte": reporte}, reconciliacion=None)

    def _cerrar_recuperada(self, registro: dict, preview: dict, marca: dict, token: str, revalidacion: dict,
                           *, reconciliacion: dict | None) -> dict:
        destino = preview["accion"] == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"
        publico = {"estado": "APLICADA", "token": token, "accion": preview["accion"], "riesgo": preview["riesgo"],
                   "entidad": preview["entidad"], "antes": preview["valor_actual"], "despues": preview["valor_propuesto"],
                   "decisiones_retiradas": [], "decisiones_nuevas": [], "retiradas_por_red_de_seguridad": [],
                   "reconciliacion": reconciliacion, "revalidacion": revalidacion, "servicio": None,
                   "respaldo": marca.get("respaldo"), "idempotente": False, "recuperada_tras_corte": True,
                   **({"persistencia_verificada": True} if destino else {}),
                   **({"completado_por": self._completado_por} if getattr(self, "_completado_por", None) else {})}
        publico["auditoria_id"] = self._auditar(
            registro, preview, actor=marca["actor"], confirmado_por=marca["confirmado_por"], origen=marca["origen"],
            instante=str(marca.get("fecha") or ""), despues=preview["valor_propuesto"], resultado="APLICADA",
            publico=publico, respaldo={"carpeta": marca.get("respaldo")},
        )
        return publico

    def _dataset_limitado_a_documento(self, respaldo: Path, preview: dict, *, solo_fila: bool) -> bool:
        """El dataset difiere del respaldo sólo en el documento corregido (o,
        ya con asiento, en su viaje) y ese documento tiene el valor confirmado."""
        def leer(ruta: Path) -> tuple[list[str] | None, list[dict[str, str]]]:
            with ruta.open("r", encoding="utf-8-sig", newline="") as flujo:
                lector = csv.DictReader(flujo, delimiter=";")
                return lector.fieldnames, list(lector)
        columnas_antes, antes = leer(respaldo)
        columnas_ahora, ahora = leer(self._ctx.archivos["dataset"])
        entidad, campo = preview["entidad"], preview["entidad"]["campo"]
        if columnas_antes != columnas_ahora or len(antes) != len(ahora):
            return False
        objetivo = 0
        for previa, fila in zip(antes, ahora):
            if previa.get("archivo") != fila.get("archivo"):
                return False
            if previa.get("archivo") == entidad["id"]:
                objetivo += 1
                if (fila.get(campo) != preview["valor_propuesto"].get(campo) or previa.get(campo) != preview["valor_actual"].get(campo)
                        or previa.get("numero_transporte") != entidad.get("numero_transporte")):
                    return False
            elif previa != fila and (solo_fila or previa.get("numero_transporte") != entidad.get("numero_transporte")):
                return False
        return objetivo == 1

    def recuperar_campo_documental(self, token: str) -> dict:
        """Corte de una corrección de campo: sin asiento vuelve al respaldo y
        reejecuta; con asiento la decisión ya es firme y sólo completa los
        pasos derivados. Cualquier cambio ajeno mantiene el bloqueo."""
        try:
            with _bloqueo_acciones(self._ctx.actual):
                registro = self._leer_registro()
                self._verificar_sin_otra_publicacion(registro, token)
                previa = next((a for a in registro.get("auditoria", []) if a.get("token") == token), None)
                if previa:
                    return {**previa["resultado_publico"], "idempotente": True}
                preview = registro.get("previews", {}).get(token)
                marca = (preview.get("publicacion_iniciada") or preview.get("confirmacion_recuperable")) if isinstance(preview, dict) else None
                if not isinstance(marca, dict) or not isinstance(marca.get("huellas_antes"), dict):
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "sin huellas verificables")
                huellas = marca["huellas_antes"]
                if huellas == self._huellas_publicacion():
                    return self.recuperar_publicacion_sin_cambios(token)
                if preview.get("accion") != "DOCUMENTO_CORREGIR_CAMPO":
                    raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "acción no admitida")
                inspeccion = self.inspeccionar_publicacion_interrumpida(token)
                if inspeccion.get("estado") != "INTERRUMPIDA" or inspeccion.get("entradas_ledger") not in (0, 1):
                    raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "asiento de la corrección no verificable")
                respaldo = self._respaldo_verificado(marca, "dataset")
                sin_asiento = inspeccion["entradas_ledger"] == 0
                if not sin_asiento and self._asiento_vigente_en_dataset(preview, marca, token):
                    # P0 02/12 (488781): con asiento la decisión ya es firme y
                    # completarla sólo recalcula bandeja y reporte desde el
                    # estado actual, sin restaurar respaldos: publicaciones
                    # legítimas posteriores (p. ej. una tarjeta de Revisión que
                    # regeneró el reporte) se conservan y no la bloquean.
                    return self._completar_campo_asentado(registro, preview, marca, token)
                with bloqueo_sesion(self._ctx.actual, "revalidacion_dataset"):
                    actuales = self._huellas_publicacion()
                    if actuales["estado_operacion"] != huellas["estado_operacion"]:
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "estado del reporte no verificable")
                    if sin_asiento and (actuales["ledger_decisiones"] != huellas["ledger_decisiones"]
                                        or actuales["bandeja"] != huellas["bandeja"]):
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "hay cambios ajenos; no se sobrescriben")
                    if not self._dataset_limitado_a_documento(respaldo, preview, solo_fila=sin_asiento):
                        raise ErrorAccionOperacional("PUBLICACION_INCOMPLETA", "dataset con cambios ajenos")
                    if sin_asiento:
                        self._restaurar_respaldo_verificado(respaldo, self._ctx.archivos["dataset"], huellas["dataset"])
                if sin_asiento:
                    return self.recuperar_publicacion_sin_cambios(token)
                return self._completar_campo_asentado(registro, preview, marca, token)
        except ErrorAccionOperacional as error:
            return _rechazo(error, token=str(token))
        except SesionOcupadaError as error:
            return _rechazo(ErrorAccionOperacional("SESION_OCUPADA", str(error)), token=str(token))

    def _asiento_vigente_en_dataset(self, preview: dict, marca: dict, token: str) -> bool:
        """El asiento único de ESTE token fija el valor propuesto, lo confirmó
        una persona y la fila del documento (única) lo conserva. Sólo lectura."""
        entidad, propuesto = preview.get("entidad") or {}, preview.get("valor_propuesto") or {}
        campo = str(entidad.get("campo") or "")
        if not campo or campo not in propuesto or not entidad.get("id"):
            return False
        if not _confirmante_humano(str(marca.get("confirmado_por") or ""), origen=marca.get("origen")):
            return False
        valor = str(propuesto[campo])
        ledger = _leer_json(self._ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
        asientos = [e for e in (ledger.get("aplicaciones") if isinstance(ledger, dict) else None) or []
                    if isinstance(e, dict) and e.get("decision_id") == f"ACCION_OPERACIONAL:{token}"]
        if len(asientos) != 1:
            return False
        asiento, documento = asientos[0], asientos[0].get("documento") or {}
        if (asiento.get("campo") != campo or str(asiento.get("valor_corregido") or "") != valor
                or documento.get("archivo") != entidad.get("id")
                or str(documento.get("numero_guia") or "") != str(entidad.get("numero_guia") or "")):
            return False
        filas = [f for f in self._ctx._filas_sin_bloqueo() if f.get("archivo") == entidad.get("id")]
        return (len(filas) == 1 and filas[0].get(campo) == valor
                and str(filas[0].get("numero_guia") or "") == str(entidad.get("numero_guia") or "")
                and str(filas[0].get("numero_transporte") or "") == str(entidad.get("numero_transporte") or ""))

    def completar_publicacion_asentada(self, token: str, *, confirmado_por: str = "", aplicar: bool = False) -> dict:
        """Previa (por defecto) o compleción de una corrección de campo
        interrumpida DESPUÉS de dejar su asiento (P0 02/12, guía 488781: 503
        de Cloud al publicar el reporte). No crea decisiones ni restaura
        respaldos: con la confirmación de una persona, reanuda los pasos
        derivados con el mismo token y la confirmación original."""
        token = str(token)
        try:
            confirmado = str(confirmado_por or "").strip()
            if aplicar and not _confirmante_humano(confirmado, origen=ORIGEN_HUMANO):
                raise ErrorAccionOperacional("CONFIRMACION_REQUERIDA", "completar exige la confirmación de una persona")
            registro = self._leer_registro()
            if any(isinstance(a, dict) and a.get("token") == token for a in registro.get("auditoria", [])):
                return {"estado": "AUDITADA", "token": token, "idempotente": True}
            preview = registro.get("previews", {}).get(token)
            marca = (preview.get("publicacion_iniciada") or preview.get("confirmacion_recuperable")) if isinstance(preview, dict) else None
            if not isinstance(marca, dict):
                raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "no hay una publicación interrumpida con ese token")
            if preview.get("accion") != "DOCUMENTO_CORREGIR_CAMPO":
                raise ErrorAccionOperacional("RECUPERACION_NO_DISPONIBLE", "acción no admitida")
            if not self._asiento_vigente_en_dataset(preview, marca, token):
                raise ErrorAccionOperacional("EFECTO_NO_CONFIRMADO",
                                             "sin asiento único confirmado por una persona o la fila ya no tiene el valor")
            if not aplicar:
                return {"estado": "COMPLECION_VERIFICABLE", "token": token, "accion": preview.get("accion"),
                        "entidad": preview.get("entidad"), "valor_propuesto": preview.get("valor_propuesto"),
                        "confirmacion_original": {k: marca.get(k) for k in ("confirmado_por", "actor", "origen", "fecha")},
                        "consecuencia": "Se recalculan bandeja y reporte con el valor ya asentado y se audita la acción original."}
            self._completado_por = confirmado
            try:
                return self.recuperar_campo_documental(token)
            finally:
                self._completado_por = None
        except ErrorAccionOperacional as error:
            return _rechazo(error, token=token)

    def _completar_campo_asentado(self, registro: dict, preview: dict, marca: dict, token: str) -> dict:
        definicion = self._definicion(preview["accion"])
        escritor = None
        if definicion.escritor_global:
            from atlas_core.desktop_operacion import escritor_de_sesion
            de_sesion = escritor_de_sesion()
            escritor = _EscritorPrestado(de_sesion) if de_sesion is not None else self._fabrica_escritor()
            if escritor is None:
                raise ErrorAccionOperacional("ESCRITOR_NO_DISPONIBLE", "sin escritor global no se completa la corrección")
            if de_sesion is None and hasattr(escritor, "vincular_raiz"):
                escritor.vincular_raiz(self.raiz)
        try:
            if escritor is not None:
                if not escritor.adquirir() or not escritor.vigente:
                    raise ErrorAccionOperacional("ESCRITOR_OCUPADO", "otro proceso tiene el escritor global; reintente")
                self._ctx.puede_escribir = lambda: escritor.vigente
            self._ctx.token, self._ctx.confirmado_por = token, marca["confirmado_por"]
            entidad = preview["entidad"]
            campo, valor = entidad["campo"], preview["valor_propuesto"][entidad["campo"]]
            retirar = (entidad["id"], campo, valor)
            _retirar_obsoletas_por_campo(self._ctx, *retirar)
            reconciliacion = self._reconciliar(guias_objetivo={str(entidad.get("numero_guia") or "")} - {""} or None)
            _retirar_obsoletas_por_campo(self._ctx, *retirar)
            guias = {str(entidad.get("numero_guia") or "")}
            revalidacion: dict = {"focal": None, "guias": self._revalidar_guias(guias), "mobile": self._converger_mobile(
                SimpleNamespace(afectados=preview.get("afectados") or {}), guias, token=token,
                actor=marca["actor"], accion=preview["accion"])}
            self._antes_de_publicar_reporte = self._intento_reporte(registro, marca)
            try:
                revalidacion["reporte"] = self._regenerar_reporte()
            finally:
                self._antes_de_publicar_reporte = None
            if not revalidacion["reporte"].get("regenerado"):
                return {"estado": "FALLIDA", "token": token, "accion": preview["accion"],
                        "codigo": "PUBLICACION_INCOMPLETA", "revalidacion": revalidacion,
                        "mensaje": "La corrección está registrada, pero el reporte no se publicó; la lectura sigue bloqueada."}
            return self._cerrar_recuperada(registro, preview, marca, token, revalidacion, reconciliacion=reconciliacion)
        finally:
            self._ctx.puede_escribir = None
            if escritor is not None:
                escritor.cerrar()

    def _intento_reporte(self, registro: dict, marca: dict):
        """Deja constancia durable del reporte de este token antes de publicarlo."""
        def registrar(reporte: str, huella: str) -> None:
            marca["reporte_intento"] = {"reporte": reporte, "dataset_sha256": huella}
            self._guardar_registro(registro)
        return registrar

    # ------------------------------------------------------------ preview

    @staticmethod
    def _definicion(accion: object) -> DefinicionAccion:
        definicion = ACCIONES.get(str(accion or "").strip().upper()) if isinstance(accion, str) else None
        if definicion is None:
            raise ErrorAccionOperacional("ACCION_INVALIDA", "acción no reconocida por la capa canónica")
        if definicion.riesgo == DESTRUCTIVA:
            raise ErrorAccionOperacional("ACCION_PROHIBIDA", "acción destructiva fuera del alcance de esta capa")
        _exigir_permiso_accion(definicion)
        return definicion

    def _planificar(self, definicion: DefinicionAccion, parametros: dict) -> Plan:
        try:
            return definicion.planificar(self._ctx, parametros)
        except ErrorAccionOperacional:
            raise
        except (ValueError, OSError) as error:
            raise ErrorAccionOperacional("PRECONDICION_FALLIDA", str(error)) from error

    def _construir_preview(self, definicion: DefinicionAccion, parametros: dict, plan: Plan, *,
                           actor: str, origen: str, referencia: str) -> dict:
        ahora = self._reloj()
        huella_base = _huella(plan.estado_base)
        return {
            "estado": "SIN_CAMBIOS" if plan.sin_cambios else "PREVIEW",
            "token": uuid.uuid4().hex,
            "accion": definicion.nombre, "riesgo": definicion.riesgo,
            "autonomia_b1": POLITICA_AUTONOMIA[definicion.riesgo],
            "entidad": plan.entidad, "valor_actual": plan.valor_actual, "valor_propuesto": plan.valor_propuesto,
            "afectados": plan.afectados, "consecuencias": plan.consecuencias,
            "revalidaciones": plan.revalidaciones,
            "requiere_confirmacion": not plan.sin_cambios,
            "parametros": parametros, "huella_base": huella_base,
            # Misma entidad resuelta + mismo valor propuesto = misma acción,
            # sin importar cómo se escribió el identificador (RUT con o sin
            # formato, patente con guion, etc.).
            "idempotency_key": _huella({"accion": definicion.nombre, "tipo": plan.entidad.get("tipo"),
                                        "id": plan.entidad.get("id"), "propuesto": plan.valor_propuesto}),
            "solicitado_por": actor, "origen": origen, "referencia": referencia,
            "creado_en": ahora.isoformat(), "expira_en": (ahora + self._ttl).isoformat(),
        }

    def previsualizar(self, accion: object, parametros: object = None, *, actor: str,
                      origen: str = ORIGEN_HUMANO, referencia: str = "") -> dict:
        """Nunca escribe datos operacionales: sólo registra el preview."""
        try:
            definicion = self._definicion(accion)
            esquema = _esquema(definicion)
            if (definicion.nombre == "DOCUMENTO_CORREGIR_CAMPO" and isinstance(parametros, Mapping)
                    and str(parametros.get("campo", "")).lower() == "descripcion_material"):
                from atlas_core.campos_documentales import MAXIMO_MATERIAL, normalizar_material
                parametros = dict(parametros)
                try:
                    if isinstance(parametros.get("valor"), str):
                        parametros["valor"] = normalizar_material(parametros["valor"])
                except ValueError as error:
                    raise ErrorAccionOperacional("PARAMETRO_INVALIDO", str(error)) from error
                esquema = dict(esquema)
                esquema["valor"] = Parametro("texto", obligatorio=True, max_largo=MAXIMO_MATERIAL)
            limpios = _validar_parametros(esquema, parametros)
            actor = self._validar_actor(actor, origen)
            with self._ctx._lectura_documental():
                if definicion.riesgo == LECTURA:
                    return {"estado": "RESULTADO", "accion": definicion.nombre, "riesgo": LECTURA,
                            "requiere_confirmacion": False, "resultado": definicion.consultar(self._ctx, limpios)}
                plan = self._planificar(definicion, limpios)
                preview = self._construir_preview(definicion, limpios, plan, actor=actor, origen=origen,
                                                  referencia=str(referencia or "")[:500])
                if plan.sin_cambios:
                    # Nada que confirmar: sin token ejecutable, sin escritura.
                    anterior = next((a for a in reversed(self.auditoria())
                                     if a.get("idempotency_key") == preview["idempotency_key"]
                                     and a.get("resultado") == "APLICADA"), None)
                    preview.update(token=None, idempotente=True,
                                   auditoria_previa=anterior.get("auditoria_id") if anterior else None)
                elif self._previews_agrupados is not None:
                    self._previews_agrupados[preview["token"]] = preview
                else:
                    registro = self._leer_registro()
                    registro.setdefault("previews", {})[preview["token"]] = preview
                    self._guardar_registro(registro)
                return preview
        except ErrorAccionOperacional as error:
            return _rechazo(error, accion=str(accion))
        except SesionOcupadaError as error:
            return _rechazo(ErrorAccionOperacional("SESION_OCUPADA", str(error)), accion=str(accion))

    consultar = previsualizar

    @staticmethod
    def _validar_actor(actor: object, origen: str) -> str:
        if origen not in ORIGENES:
            raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "origen desconocido")
        texto = str(actor or "").strip()
        if not _ID.fullmatch(texto):
            raise ErrorAccionOperacional("PARAMETRO_INVALIDO", "actor obligatorio (identificador simple)")
        return texto

    # ------------------------------------------------------------ ejecutar

    def ejecutar(self, token: str, *, actor: str, confirmado_por: str = "", origen: str = ORIGEN_HUMANO,
                 autorizacion_sensible: bool = False, accion_esperada: str | None = None) -> dict:
        """Ejecuta EXACTAMENTE el preview identificado por `token`."""
        try:
            actor = self._validar_actor(actor, origen)
            with _bloqueo_acciones(self._ctx.actual):
                return self._ejecutar_bloqueado(str(token or ""), actor=actor, confirmado_por=confirmado_por,
                                                origen=origen, autorizacion_sensible=autorizacion_sensible,
                                                accion_esperada=accion_esperada)
        except ErrorAccionOperacional as error:
            return _rechazo(error, token=str(token))
        except SesionOcupadaError as error:
            return _rechazo(ErrorAccionOperacional("SESION_OCUPADA", str(error)), token=str(token))

    def _ejecutar_bloqueado(self, token: str, *, actor: str, confirmado_por: str, origen: str,
                            autorizacion_sensible: bool, accion_esperada: str | None,
                            recuperando: bool = False) -> dict:
        registro = self._leer_registro()
        previa = next((a for a in registro.get("auditoria", []) if a.get("token") == token), None)
        if previa is not None:
            # Reintento del MISMO token: nunca vuelve a escribir.
            return {**previa["resultado_publico"], "idempotente": True}
        preview = registro.get("previews", {}).get(token)
        if preview is None:
            raise ErrorAccionOperacional("TOKEN_DESCONOCIDO", "no existe un preview vigente con ese token")
        if accion_esperada is not None and str(accion_esperada).upper() != preview["accion"]:
            raise ErrorAccionOperacional("TOKEN_NO_CORRESPONDE", "el token pertenece a otra acción")
        if _publicacion_protegida(preview.get("accion"), preview.get("parametros")):
            self._verificar_sin_otra_publicacion(registro, token)
            marca_propia = preview.get("publicacion_iniciada") or preview.get("confirmacion_recuperable")
            if isinstance(marca_propia, dict) and not recuperando:
                if (actor != marca_propia.get("actor") or confirmado_por != marca_propia.get("confirmado_por")
                        or origen != marca_propia.get("origen")):
                    raise ErrorAccionOperacional("CONFIRMACION_REQUERIDA", "el reintento debe conservar la confirmación original")
                reconocida = self._reconocer_reporte_publicado(registro, preview, marca_propia, token)
                if reconocida is not None:
                    return reconocida
                if preview["accion"] == "DOCUMENTO_CORREGIR_CAMPO":
                    return self.recuperar_campo_documental(token)
                if preview["accion"] == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL":
                    return self.recuperar_destino_tras_ledger(token)
                if preview["accion"] in _ACCIONES_DERIVADOS_INMEDIATOS:
                    return {"estado": "FALLIDA", "token": token, "codigo": "PUBLICACION_INCOMPLETA",
                            "mensaje": "La publicación quedó interrumpida; requiere recuperación controlada."}
                resultado = self.recuperar_dataset_antes_del_ledger(token)
                if resultado.get("codigo") == "PUBLICACION_INCOMPLETA":
                    return self.recuperar_folio_obra_tras_ledger(token)
                return resultado
            if any(v.get("publicacion_iniciada") for v in registro.get("previews", {}).values()
                   if isinstance(v, dict)):
                raise ErrorAccionOperacional(
                    "PUBLICACION_INCOMPLETA",
                    "Hay una publicación documental interrumpida; no se aplican nuevas correcciones.",
                )
            ledger = _leer_json(self._ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
            if not isinstance(ledger, dict) or not isinstance(ledger.get("aplicaciones"), list):
                raise ErrorAccionOperacional("ESTADO_ILEGIBLE", "ledger documental inválido")
            if any(isinstance(a, dict) and a.get("decision_id") == f"ACCION_OPERACIONAL:{token}"
                   for a in ledger["aplicaciones"]):
                raise ErrorAccionOperacional(
                    "PUBLICACION_INCOMPLETA",
                    "La decisión ya fue registrada pero falta cerrar su publicación; no se vuelve a aplicar.",
                )
        if not recuperando and datetime.fromisoformat(preview["expira_en"]) <= self._reloj():
            raise ErrorAccionOperacional("PREVIEW_EXPIRADO", "el preview expiró; solicite uno nuevo")
        definicion = self._definicion(preview["accion"])
        confirmado = str(confirmado_por or "").strip()
        if definicion.riesgo in (OPERACIONAL_REVERSIBLE, SENSIBLE):
            if not _ID.fullmatch(confirmado):
                raise ErrorAccionOperacional("CONFIRMACION_REQUERIDA", "falta la confirmación humana explícita")
            # Toda acción que exige confirmación humana (no sólo las de
            # publicación protegida): una identidad técnica o automática
            # nunca cuenta como persona (caso DOCUMENTO_CONFIRMAR_ERROR_
            # DOCUMENTAL_AZA con confirmado_por=ATLAS_AUTOMATICO).
            if not _confirmante_humano(confirmado, origen=origen):
                raise ErrorAccionOperacional("CONFIRMACION_REQUERIDA", "el confirmante debe ser una persona")
        if definicion.riesgo == SENSIBLE and (origen != ORIGEN_HUMANO or not autorizacion_sensible):
            raise ErrorAccionOperacional(
                "FUERA_DE_AUTONOMIA", "acción SENSIBLE: sólo un humano con autorización explícita puede ejecutarla",
            )
        parametros = dict(preview["parametros"])
        plan = self._planificar(definicion, parametros)
        if _huella(plan.estado_base) != preview["huella_base"]:
            nuevo = self._construir_preview(definicion, parametros, plan, actor=preview["solicitado_por"],
                                            origen=preview["origen"], referencia=preview.get("referencia", ""))
            registro["previews"][token]["estado"] = "OBSOLETO"
            if not plan.sin_cambios:
                registro["previews"][nuevo["token"]] = nuevo
            self._guardar_registro(registro)
            return {"estado": "PREVIEW_OBSOLETO", "token": token, "accion": definicion.nombre,
                    "mensaje": "la entidad cambió desde el preview; no se ejecutó nada", "preview_nuevo": nuevo}
        if plan.sin_cambios:
            registro["previews"][token]["estado"] = "SIN_CAMBIOS"
            self._guardar_registro(registro)
            anterior = next((a for a in reversed(registro.get("auditoria", []))
                             if a.get("idempotency_key") == preview["idempotency_key"]), None)
            return {"estado": "SIN_CAMBIOS", "token": token, "accion": definicion.nombre, "idempotente": True,
                    "auditoria_previa": anterior.get("auditoria_id") if anterior else None}

        adicional = (definicion.nombre == "VIAJE_AGREGAR_OBSERVACION" and
                     re.fullmatch(r"ESTE VIAJE TIENE ADICIONAL DE \$[0-9.]+(?: (?:POR|DEBIDO A|CORRESPONDIENTE A) .+)?",
                                  str(parametros.get("texto", ""))))
        if not definicion.escritor_global and not adicional:
            return self._aplicar_confirmado(registro, preview, definicion, parametros, plan, token=token,
                                            actor=actor, confirmado=confirmado, origen=origen)
        # Sin el lease global no se respalda, aplica ni restaura nada: el
        # preview sigue vigente para reintentar con el mismo token. Dentro de
        # una sesión Desktop (B1 por el canal instalado) se usa el lease que
        # la sesión ya tiene: el árbitro Cloud no es reentrante y la sesión
        # lo libera al terminar.
        from atlas_core.desktop_operacion import escritor_de_sesion
        de_sesion = escritor_de_sesion()
        escritor = _EscritorPrestado(de_sesion) if de_sesion is not None else self._fabrica_escritor()
        if de_sesion is None and hasattr(escritor, "vincular_raiz"):
            escritor.vincular_raiz(self.raiz)
        if escritor is None:
            raise ErrorAccionOperacional(
                "ESCRITOR_NO_DISPONIBLE", "falta ATLAS_CLOUD_MOTOR_TOKEN: sin escritor global no se ejecuta")
        try:
            if not escritor.adquirir() or not escritor.vigente:
                raise ErrorAccionOperacional(
                    "ESCRITOR_OCUPADO",
                    "otro proceso (p. ej. el PULL) tiene el escritor global; reintente con el mismo token")
            self._ctx.puede_escribir = lambda: escritor.vigente
            if adicional or definicion.nombre in _ACCIONES_DERIVADOS_INMEDIATOS:
                plan = self._planificar(definicion, parametros)
                if _huella(plan.estado_base) != preview["huella_base"]:
                    nuevo = self._construir_preview(definicion, parametros, plan, actor=preview["solicitado_por"],
                                                    origen=preview["origen"], referencia=preview.get("referencia", ""))
                    registro["previews"][token]["estado"] = "OBSOLETO"
                    if not plan.sin_cambios:
                        registro["previews"][nuevo["token"]] = nuevo
                    self._guardar_registro(registro)
                    return {"estado": "PREVIEW_OBSOLETO", "token": token, "accion": definicion.nombre,
                            "mensaje": "La informacion cambio al adquirir el escritor; no se ejecuto nada.",
                            "preview_nuevo": nuevo}
            return self._aplicar_confirmado(registro, preview, definicion, parametros, plan, token=token,
                                            actor=actor, confirmado=confirmado, origen=origen)
        finally:
            self._ctx.puede_escribir = None
            escritor.cerrar()

    def _aplicar_confirmado(self, registro: dict, preview: dict, definicion: DefinicionAccion, parametros: dict,
                            plan: Plan, *, token: str, actor: str, confirmado: str, origen: str) -> dict:
        self._ctx.token = token
        self._ctx.confirmado_por = confirmado
        respaldo = self._respaldar(plan.archivos, token)
        instante = self._reloj().astimezone(timezone.utc).isoformat()
        if _publicacion_protegida(definicion.nombre, parametros):
            # Persistir antes de tocar el dataset o el ledger: un corte en
            # cualquier escritura deja el mismo token bloqueado al reintentar.
            # No equivale a recuperar ni a publicar una transacción completa.
            preview["publicacion_iniciada"] = {"respaldo": respaldo.get("carpeta"), "fecha": instante,
                                               "actor": actor, "confirmado_por": confirmado, "origen": origen,
                                               "huellas_antes": self._huellas_publicacion()}
            self._guardar_registro(registro)
        try:
            salida = definicion.aplicar(self._ctx, parametros, plan, actor)
        except Exception as error:  # noqa: BLE001 -- se restaura y se audita cualquier fallo del servicio
            # Con el escritor global perdido, restaurar el respaldo podría
            # pisar lo que otro escritor ya persistió: no se restaura.
            restaurar = self._ctx.puede_escribir is None or self._ctx.puede_escribir()
            if not restaurar and definicion.nombre in _ACCIONES_DERIVADOS_INMEDIATOS:
                return {"estado": "FALLIDA", "token": token, "codigo": "PUBLICACION_INCOMPLETA",
                        "mensaje": "Se perdió el escritor durante la corrección; la lectura queda bloqueada."}
            if restaurar:
                self._restaurar(respaldo)
            codigo = error.codigo if isinstance(error, ErrorAccionOperacional) else "ERROR_SERVICIO"
            publico = {"estado": "FALLIDA", "token": token, "accion": definicion.nombre, "codigo": codigo,
                       "mensaje": f"{type(error).__name__}: {error}", "respaldo_restaurado": restaurar}
            try:
                self._auditar(registro, preview, actor=actor, confirmado_por=confirmado, origen=origen,
                              instante=instante, despues=None, resultado="FALLIDA", publico=publico,
                              respaldo=respaldo)
            except Exception as error_auditoria:  # noqa: BLE001
                from atlas_core.estado_confirmado import EstadoNoVerificado
                # Sin escritor global la custodia no deja escribir en la raíz
                # (diario remoto no persistible): el registro no se guarda,
                # pero el resultado sigue informando la falla real.
                if restaurar or not isinstance(error_auditoria, EstadoNoVerificado):
                    raise
                publico["auditoria_persistida"] = False
            return publico
        ids_antes = self._ids_decisiones_documento(plan)
        # La red de seguridad retira ANTES de reconciliar: así la
        # reconciliación canónica vuelve a publicar, con el valor nuevo, toda
        # tarjeta cuya condición siga vigente (caso real 482580: corregir el
        # transporte quitaba CLIENTE_AUSENTE después de reconciliar y nadie la
        # republicaba aunque el cliente seguía ausente). Una segunda pasada
        # garantiza que ninguna tarjeta republicada pregunte por el valor anterior.
        retirar = salida.get("retirar_obsoletas")
        red_seguridad = _retirar_obsoletas_por_campo(self._ctx, *retirar) if retirar else []
        if self._difiere(definicion, preview):
            return self._aplicada_con_derivados_diferidos(
                registro, preview, definicion, plan, salida, respaldo, token=token, actor=actor,
                confirmado=confirmado, origen=origen, instante=instante, ids_antes=ids_antes,
                red_seguridad=red_seguridad)
        reconciliacion = self._reconciliar(guias_objetivo=set(plan.afectados.get('guias') or []) or None) if salida.get("reconciliar") else None
        if (definicion.nombre in _ACCIONES_DERIVADOS_INMEDIATOS
                and (reconciliacion or {}).get("motivo") == "ERROR_RECONCILIACION"):
            return {"estado": "FALLIDA", "token": token, "accion": definicion.nombre,
                    "codigo": "PUBLICACION_INCOMPLETA", "reconciliacion": reconciliacion,
                    "mensaje": "No se actualizó la bandeja; la lectura queda bloqueada para recuperación controlada."}
        if retirar:
            red_seguridad += _retirar_obsoletas_por_campo(self._ctx, *retirar)
        ids_despues = self._ids_decisiones_documento(plan)
        revalidacion = {
            "focal": salida.get("revalidacion_focal"),
            "guias": self._revalidar_guias(set(salida.get("guias_revalidar") or ())),
        }
        # Después de revalidar las guías (indicador ya convergido) y antes del
        # reporte: el envío Mobile del documento corregido no espera a otro envío.
        revalidacion["mobile"] = None if salida.get("omitir_convergencia_mobile") else self._converger_mobile(
            plan, set(salida.get("guias_revalidar") or ()), token=token, actor=actor, accion=definicion.nombre,
        )
        marca_reporte = preview.get("publicacion_iniciada") or preview.get("confirmacion_recuperable")
        self._antes_de_publicar_reporte = self._intento_reporte(registro, marca_reporte) if isinstance(marca_reporte, dict) else None
        try:
            revalidacion["reporte"] = self._regenerar_reporte() if salida.get("regenerar_reporte") else None
        finally:
            self._antes_de_publicar_reporte = None
        if definicion.nombre in _ACCIONES_DERIVADOS_INMEDIATOS and (
                (reconciliacion or {}).get("motivo") == "ERROR_RECONCILIACION"
                or (revalidacion["guias"] or {}).get("motivo") == "ERROR_REVALIDACION"
                or not (revalidacion["reporte"] or {}).get("regenerado")):
            return {"estado": "FALLIDA", "token": token, "accion": definicion.nombre,
                    "codigo": "PUBLICACION_INCOMPLETA", "revalidacion": revalidacion,
                    "mensaje": "La corrección requiere completar la publicación; la lectura queda bloqueada."}
        if (preview.get("confirmacion_recuperable") and salida.get("regenerar_reporte")
                and not (revalidacion["reporte"] or {}).get("regenerado")):
            # No cerrar la marca ni auditar como aplicada una recuperación
            # cuyo reporte no se publicó; el estado requiere otro intento.
            return {"estado": "FALLIDA", "token": token, "accion": definicion.nombre,
                    "codigo": "PUBLICACION_INCOMPLETA", "revalidacion": revalidacion,
                    "mensaje": "La corrección se reintentó, pero el reporte no se publicó; la lectura sigue bloqueada."}
        # Tras el reporte: un corte aquí no deja una publicación a medias, y el
        # reintento que reconoce el reporte vuelve a cerrarla.
        cerradas = (self._cerrar_tarjetas_destino(str(plan.entidad.get("id") or ""))
                    if definicion.nombre in _ACCIONES_CIERRAN_TARJETA_DESTINO else [])
        publico = {
            "estado": "APLICADA", "token": token, "accion": definicion.nombre, "riesgo": definicion.riesgo,
            "entidad": plan.entidad, "antes": plan.valor_actual, "despues": salida.get("despues"),
            "decisiones_retiradas": sorted((ids_antes - ids_despues) | set(cerradas)),
            "decisiones_nuevas": sorted(ids_despues - ids_antes),
            "retiradas_por_red_de_seguridad": red_seguridad,
            "reconciliacion": reconciliacion, "revalidacion": revalidacion,
            "servicio": salida.get("servicio"), "respaldo": respaldo.get("carpeta"), "idempotente": False,
            **({"persistencia_verificada": True} if salida.get("persistencia_verificada") else {}),
        }
        publico["auditoria_id"] = self._auditar(
            registro, preview, actor=actor, confirmado_por=confirmado, origen=origen, instante=instante,
            despues=salida.get("despues"), resultado="APLICADA", publico=publico, respaldo=respaldo,
        )
        return publico

    def _aplicada_con_derivados_diferidos(self, registro: dict, preview: dict, definicion: DefinicionAccion,
                                          plan: Plan, salida: dict, respaldo: dict, *, token: str, actor: str,
                                          confirmado: str, origen: str, instante: str, ids_antes: set[str],
                                          red_seguridad: list[str]) -> dict:
        """La acción ya quedó aplicada en la copia del lote; sus derivados se
        acumulan para :meth:`completar_derivados_diferidos`."""
        diferidos = self._diferidos
        guias = {str(g) for g in (plan.afectados.get("guias") or []) if g}
        revalidar = {str(g) for g in (salida.get("guias_revalidar") or ()) if g}
        if salida.get("reconciliar"):
            diferidos.reconciliar = True
            if guias:
                diferidos.guias_reconciliar |= guias
            else:
                diferidos.reconciliar_global = True
        if salida.get("retirar_obsoletas"):
            diferidos.retirar.append(tuple(salida["retirar_obsoletas"]))
        diferidos.guias_revalidar |= revalidar
        if not salida.get("omitir_convergencia_mobile"):
            diferidos.guias_mobile |= guias | revalidar
        diferidos.reporte = diferidos.reporte or bool(salida.get("regenerar_reporte"))
        if definicion.nombre in _ACCIONES_CIERRAN_TARJETA_DESTINO:
            diferidos.cierres_destino.append(str(plan.entidad.get("id") or ""))
        diferidos.tokens.append(token)
        diferidos.acciones.append(definicion.nombre)
        diferidos.ids_antes |= ids_antes
        diferidos.guias |= guias
        diferidos.actor = actor
        ids_despues = self._ids_decisiones_documento(plan)
        publico = {
            "estado": "APLICADA", "token": token, "accion": definicion.nombre, "riesgo": definicion.riesgo,
            "entidad": plan.entidad, "antes": plan.valor_actual, "despues": salida.get("despues"),
            "decisiones_retiradas": sorted(ids_antes - ids_despues),
            "decisiones_nuevas": sorted(ids_despues - ids_antes),
            "retiradas_por_red_de_seguridad": red_seguridad,
            # Se completan una vez para todo el lote (ver ``derivados_lote``).
            "reconciliacion": {"diferida_al_lote": True},
            "revalidacion": {"diferida_al_lote": True, "focal": salida.get("revalidacion_focal")},
            "servicio": salida.get("servicio"), "respaldo": respaldo.get("carpeta"), "idempotente": False,
            **({"persistencia_verificada": True} if salida.get("persistencia_verificada") else {}),
        }
        publico["auditoria_id"] = self._auditar(
            registro, preview, actor=actor, confirmado_por=confirmado, origen=origen, instante=instante,
            despues=salida.get("despues"), resultado="APLICADA", publico=publico, respaldo=respaldo,
        )
        return publico

    # ------------------------------------------------------------ pasos comunes

    def _converger_mobile(self, plan: Plan, guias_extra: set[str], *, token: str, actor: str,
                          accion: str) -> dict | None:
        """Estado de los envíos Mobile de las guías afectadas, con la misma
        regla del barrido Mobile (sin OCR, sólo esos envíos). La acción ya
        está aplicada: un fallo aquí se informa, nunca la deshace."""
        guias = {str(g) for g in (plan.afectados.get("guias") or []) if g} | {str(g) for g in guias_extra if g}
        if not guias:
            return None
        return self._converger_guias(guias, traza={"origen": "ACCION_OPERACIONAL", "accion": accion, "token": token,
                                                   "actor": actor, "confirmado_por": self._ctx.confirmado_por})

    def _converger_guias(self, guias: set[str], *, traza: Mapping[str, object]) -> dict | None:
        from atlas_core.mobile import converger_envios_mobile_de_guias
        try:
            return converger_envios_mobile_de_guias(
                self.raiz, dataset=self._ctx.archivos["dataset"], guias=guias, traza=traza)
        except Exception as error:  # noqa: BLE001 -- diagnosticable, nunca revierte la acción
            return {"estado": "ERROR", "error": f"{type(error).__name__}: {error}"}

    def _ids_decisiones_documento(self, plan: Plan) -> set[str]:
        return self._ids_decisiones_guias({str(g) for g in (plan.afectados.get("guias") or []) if g})

    def _ids_decisiones_guias(self, guias: set[str]) -> set[str]:
        if not guias:
            return set()
        try:
            decisiones = self._ctx.decisiones()
        except ErrorAccionOperacional:
            return set()
        return {str(d.get("decision_id", "")) for d in decisiones
                if str((d.get("documento") or {}).get("numero_guia", "")) in guias}

    def _respaldar(self, claves: tuple[str, ...], token: str) -> dict:
        carpeta = (self.raiz / "respaldos" / "acciones_operacionales"
                   / f"{self._reloj().strftime('%Y%m%d_%H%M%S')}_{token[:12]}")
        copias: dict[str, str | None] = {}
        for clave in claves:
            origen = self._ctx.archivos[clave]
            if origen.is_file():
                carpeta.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origen, carpeta / origen.name)
                copias[clave] = origen.name
            else:
                copias[clave] = None
        return {"carpeta": str(carpeta.relative_to(self.raiz)) if carpeta.exists() else None, "copias": copias,
                "ruta": carpeta}

    def _restaurar(self, respaldo: dict) -> None:
        for clave, nombre in respaldo["copias"].items():
            destino = self._ctx.archivos[clave]
            if nombre is None:
                destino.unlink(missing_ok=True)
            else:
                # Atómico: un lector concurrente nunca ve el archivo a medio
                # copiar (incidente 28/10: la ingesta de Desktop leyó el
                # dataset durante una restauración en Drive y lo truncó).
                temporal = destino.with_name(f".{destino.name}.restauracion.tmp")
                shutil.copy2(respaldo["ruta"] / nombre, temporal)
                os.replace(temporal, destino)

    def _reconciliar(self, *, guias_objetivo=None) -> dict | None:
        """Republica la bandeja con hashes frescos y retira decisiones que el
        nuevo estado vuelve obsoletas -- `reconciliar_bandeja_decisiones` es
        la vía canónica (sin OCR, sin tocar el CSV documental)."""
        if not (self._ctx.archivos["bandeja"].is_file() and self._ctx.archivos["dataset"].is_file()):
            return {"ejecutado": False, "motivo": "SIN_BANDEJA_O_DATASET"}
        from atlas_core.revalidacion_documental import reconciliar_bandeja_decisiones
        try:
            resultado = reconciliar_bandeja_decisiones(raiz_atlas=self.raiz, reloj=self._reloj, guias_objetivo=guias_objetivo)
        except Exception as error:  # noqa: BLE001 -- la escritura ya ocurrió; la tarea periódica lo retoma
            return {"ejecutado": False, "motivo": "ERROR_RECONCILIACION", "error": f"{type(error).__name__}: {error}"}
        return {"ejecutado": True, **{k: v for k, v in (resultado or {}).items()
                                      if isinstance(v, (int, float, str, bool)) or v is None}}

    def _revalidar_guias(self, guias: set[str]) -> dict | None:
        guias = {g for g in guias if g}
        if not guias:
            return None
        from atlas_core.mantenimiento_pendientes_tecnicos import mantener_pendientes_tecnicos
        try:
            resultado = mantener_pendientes_tecnicos(
                raiz_atlas=self.raiz, reloj=self._reloj, solo_cambios=True, guias_forzadas=guias,
                proveedor_rutas=self._ctx.proveedor_rutas, proveedor_rutas_fallback=self._ctx.proveedor_rutas_fallback,
            )
        except Exception as error:  # noqa: BLE001
            return {"ejecutado": False, "motivo": "ERROR_REVALIDACION", "error": f"{type(error).__name__}: {error}"}
        return {"ejecutado": bool(resultado.get("ejecutado")), "motivo": resultado.get("motivo"),
                "resueltas": resultado.get("resueltas", []), "pendientes": resultado.get("pendientes", [])}

    @en_etapa('reporte')
    def _regenerar_reporte(self) -> dict:
        """Vista derivada de viajes tras un cambio del dataset (mismo patrón
        que el mantenimiento focal): sin OCR ni red."""
        from atlas_core.almacenamiento_portable import escribir_estado_operacion
        from atlas_core.reporte_viajes import _sha256_archivo, generar_reporte_viajes
        actual, dataset = self._ctx.actual, self._ctx.archivos["dataset"]
        instante = self._reloj()
        from atlas_core.publicacion_reportes import ruta_reporte_automatico
        reporte = ruta_reporte_automatico(self.raiz, f"accion_operacional_{instante.strftime('%Y%m%d_%H%M%S_%f')}")
        try:
            huella = _sha256_archivo(dataset)
            generar_reporte_viajes(dataset, reporte, carpeta_catalogos=self._ctx.catalogos,
                                   ruta_ledger=self._ctx.archivos["ledger_decisiones"], reloj=lambda: instante)
            if self._antes_de_publicar_reporte is not None:
                self._antes_de_publicar_reporte(reporte.relative_to(self.raiz).as_posix(), huella)
            escribir_estado_operacion(
                reporte_vigente=reporte, dataset_operacional=dataset,
                decisiones_pendientes=self._ctx.archivos["bandeja"] if self._ctx.archivos["bandeja"].is_file() else None,
                raiz=self.raiz, reloj=lambda: instante, origen="ACCION_OPERACIONAL", dataset_sha256=huella,
            )
        except Exception as error:  # noqa: BLE001
            shutil.rmtree(reporte, ignore_errors=True)
            return {"regenerado": False, "error": f"{type(error).__name__}: {error}"}
        return {"regenerado": True, "reporte": str(reporte.relative_to(self.raiz))}

    def _auditar(self, registro: dict, preview: dict, *, actor: str, confirmado_por: str, origen: str,
                 instante: str, despues: object, resultado: str, publico: dict, respaldo: dict) -> str:
        auditoria_id = uuid.uuid4().hex
        registro.setdefault("auditoria", []).append({
            "auditoria_id": auditoria_id, "token": preview["token"], "idempotency_key": preview["idempotency_key"],
            "accion": preview["accion"], "riesgo": preview["riesgo"], "entidad": preview["entidad"],
            "actor": actor, "origen": origen, "confirmado_por": confirmado_por,
            "solicitado_por": preview["solicitado_por"], "referencia": preview.get("referencia", ""),
            "parametros": preview["parametros"], "antes": preview["valor_actual"], "despues": despues,
            "timestamp": instante, "resultado": resultado, "respaldo": respaldo.get("carpeta"),
            "resultado_publico": {**publico, "auditoria_id": auditoria_id},
        })
        registro["previews"][preview["token"]]["estado"] = "EJECUTADO" if resultado == "APLICADA" else resultado
        self._guardar_registro(registro)
        return auditoria_id
