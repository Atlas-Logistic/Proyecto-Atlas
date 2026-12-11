"""Transacción atómica de un lote de acciones operacionales (P0 atomicidad B1).

Problema (P0.3, 01/12/2026): la edición integral de la ficha B1 ejecutaba
cada corrección por separado sobre la raíz y conservaba las ya aplicadas si
fallaba una posterior; además, cada escritura publicaba su contenido en el
diario de custodia, de modo que un corte dejaba recuperable -- y confirmable
-- un estado parcial (dataset de una corrección, ledger de otra...).

Ahora un lote se publica todo o nada:

1. PREPARAR: copia aislada, fuera de la raíz (carpeta local de Atlas), de lo
   que las acciones leen y escriben: ``operacion/actual``,
   ``catalogos_privados``, la configuración de publicación de reportes y los
   envíos Mobile de los transportes del lote. Las acciones corren ahí con la
   capa oficial (mismo plan, auditoría, ledger, reconciliación, revalidación
   y reporte). Una guardia impide escribir en la raíz real mientras tanto.
2. VALIDAR: cada acción aplicada exactamente una vez en la auditoría, ninguna
   publicación interrumpida, documentos del dataset sin pérdida ni
   duplicados, ledger sin pérdidas y ``estado_operacion`` coherente con el
   dataset y con un reporte presente.
3. PUBLICAR: con la raíz real aún igual a la base copiada (si cambió, se
   descarta todo), se custodian en UNA publicación del diario Cloud todas las
   rutas nuevas -- punto de confirmación -- y sólo entonces se escriben. Un
   corte antes del punto no deja nada; uno después se completa entero (la
   recuperación de custodia es todo o nada). Sin custodia activa (equipo sin
   lease Cloud) el punto de confirmación es un diario local de la
   transacción que :func:`completar_pendientes` termina.

Derivados fusionables (P0 10/12/2026, guía 493307 en OFICINA y viaje
0000375705 en CASA): la caché de geocodificación no es estado operacional
sino una memoria de respuestas del proveedor que cualquier proceso amplía.
Antes no se copiaba a la preparación: una corrección de dirección
geocodificaba de nuevo por red, creaba el archivo en la copia y, al publicar,
ese archivo «aparecía» ya existente en la raíz real, de modo que el lote se
rechazaba SIEMPRE con «los datos cambiaron mientras se preparaba el lote»,
sin ninguna concurrencia real. Ahora se copia (las consultas aciertan como en
la raíz), no participa de la comparación de conflictos y, al publicar, sólo
sus entradas nuevas se fusionan con la caché real VIGENTE -- conservando lo
que otro proceso haya agregado mientras tanto -- y viajan custodiadas en el
mismo punto de confirmación, bajo el lock de la propia caché. Cualquier otro
archivo sigue exigiendo la base exacta.
"""
from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import logging
import os
import shutil
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

CARPETAS = ("operacion/actual", "catalogos_privados")
SUELTOS = ("reportes/vigentes/publicacion.json",)
CARPETA_ENVIOS = "operacion/mobile/envios"
PUBLICABLES = ("reportes/", "respaldos/")
# Estado conversacional/observabilidad de B1: lo escribe el operador fuera de
# la transacción y no es entrada de ninguna acción.
VOLATILES = frozenset({"operacion/actual/b1_operador_conversaciones.json",
                       "operacion/actual/b1_observabilidad.jsonl"})
# Derivados no autoritativos que las acciones amplían dentro de la copia: ruta
# relativa -> nombre del lock de sesión con que su repositorio los escribe
# (``RepositorioCacheGeocodificacion.guardar``). Se fusionan por entrada al
# publicar y nunca invalidan el lote (ver el docstring del módulo).
FUSIONABLES = {"cache/geocodificacion/geocodificacion_cache.json": "geocodificacion"}
ESPERA_LOCK_FUSION_SEGUNDOS = 10.0
CARPETA_FUSION = "fusion"
ARCHIVO_DIARIO = "transaccion.json"
CARPETA_INCIERTOS = "inciertos"  # lotes con confirmación Cloud incierta
VIGENCIA_INCIERTO_SEGUNDOS = 30 * 60
ESTADO_CONFIRMADA = "CONFIRMADA"
ABANDONO_SEGUNDOS = 6 * 3600
# Orden de escritura en la raíz tras confirmar: estado_operacion (lo que leen
# Desktop y consultas para hallar el reporte) al final.
_ULTIMOS = ("operacion/actual/estado_operacion.json",)

# Sólo pruebas: se llama antes de escribir cada ruta ya confirmada.
_antes_de_escribir = None


class ErrorTransaccion(RuntimeError):
    def __init__(self, codigo: str, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo


def _ignorable(rel: str) -> bool:
    nombre = rel.rsplit("/", 1)[-1]
    bajo = nombre.lower()
    return (nombre.startswith(".atlas_lock_") or bajo.endswith(".tmp") or nombre.startswith("~$")
            or bajo == "desktop.ini" or ".atlas_restaurar." in nombre)


def _sha(ruta: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with open(ruta, "rb") as archivo:
            for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
                h.update(bloque)
        return h.hexdigest()
    except (FileNotFoundError, IsADirectoryError, PermissionError):
        return None


def _rel(base: Path, ruta: Path) -> str:
    return ruta.relative_to(base).as_posix()


def _archivos(base: Path, carpeta: str):
    raiz = base.joinpath(*carpeta.split("/"))
    if not raiz.is_dir():
        return
    for actual, _dirs, nombres in os.walk(raiz):
        for nombre in nombres:
            rel = _rel(base, Path(actual) / nombre)
            if not _ignorable(rel):
                yield rel


def carpeta_transacciones(raiz) -> Path:
    from atlas_core.aislamiento_empresas import base_local
    clave = hashlib.sha256(os.path.normcase(str(Path(raiz).resolve())).encode("utf-8")).hexdigest()[:16]
    return base_local() / "cache" / "lotes_b1" / clave


# ------------------------------------------------------------ guardia
_preparando: set[str] = set()
_hilo = threading.local()
# Copia aislada -> raíz real, mientras el lote corre (``aislada``). Sólo para
# recursos de SÓLO LECTURA que la copia no lleva (la base territorial INE,
# ver ``geografia.base_local.cargar_base_geografica_local_ine``); ninguna
# escritura usa este mapa.
_copias_aisladas: dict[str, Path] = {}


def _clave_copia(ruta) -> str:
    return os.path.normcase(os.path.abspath(os.fsdecode(ruta))).rstrip("\\/")


def raiz_real_de_copia(ruta) -> Path | None:
    """Raíz real de la copia de un lote en curso, o None si ``ruta`` no es la
    raíz de una copia aislada activa en este proceso."""
    try:
        return _copias_aisladas.get(_clave_copia(ruta))
    except (TypeError, ValueError):
        return None


def _destinos(evento: str, args) -> list:
    if evento == "open":
        ruta, modo, flags = args
        if (modo and any(c in modo for c in "wax+")) or (
                flags and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)):
            return [ruta]
        return []
    if evento in {"os.rename", "os.link", "os.symlink"}:
        return list(args[:2])
    if evento in {"shutil.copyfile", "shutil.copytree", "_winapi.CopyFile2", "shutil.move"}:
        return [args[1]]
    if evento in {"os.remove", "os.rmdir", "os.truncate", "shutil.rmtree", "os.chmod", "os.utime"}:
        return [args[0]]
    if evento == "os.mkdir":
        # Path.mkdir(exist_ok=True) sobre una carpeta existente no escribe.
        return [] if os.path.isdir(os.fsdecode(args[0])) else [args[0]]
    return []


def _guardia(evento: str, args) -> None:
    if not _preparando or getattr(_hilo, "dentro", False):
        return
    destinos = _destinos(evento, args)
    if not destinos:
        return
    _hilo.dentro = True
    try:
        for destino in destinos:
            if destino is None or isinstance(destino, int):
                continue
            normal = os.path.normcase(os.path.abspath(os.fsdecode(destino)))
            if any(normal == r.rstrip(os.sep) or normal.startswith(r) for r in _preparando):
                raise PermissionError(
                    f"Escritura en la raíz operacional durante la preparación de un lote ({evento}): {destino}. "
                    "El lote se prepara aislado y se publica completo o no se publica.")
    finally:
        _hilo.dentro = False


sys.addaudithook(_guardia)


def _leer_json_dict(ruta: Path) -> dict:
    """Contenido de un derivado fusionable; ausente o ilegible = vacío (igual
    que su repositorio, que trata una caché corrupta como vacía)."""
    try:
        contenido = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return contenido if isinstance(contenido, dict) else {}


def _entradas(contenido: dict) -> dict:
    consultas = contenido.get("consultas")
    return consultas if isinstance(consultas, dict) else {}


def fusionar_entradas(real: dict, base: dict | None, final: dict) -> dict | None:
    """Caché real vigente + entradas que el lote agregó o refrescó respecto de
    su base. Una entrada que la raíz cambió por su cuenta (otro proceso) se
    conserva tal cual. ``base=None`` (recuperación sin base): sólo se agregan
    claves ausentes. None = nada que escribir."""
    previas = _entradas(base) if base is not None else {}
    nuevas = {k: v for k, v in _entradas(final).items() if base is None or previas.get(k) != v}
    actuales = dict(_entradas(real))
    for clave, valor in nuevas.items():
        if clave not in actuales or (base is not None and actuales[clave] == previas.get(clave)):
            actuales[clave] = valor
    if actuales == _entradas(real):
        return None
    resultado = dict(real) if real else {k: v for k, v in final.items() if k != "consultas"}
    resultado["consultas"] = actuales
    return resultado


@contextlib.contextmanager
def _lock_fusionable(raiz: Path, rel: str):
    """Lock de sesión del repositorio del derivado (espera breve: él lo toma
    sólo para leer-agregar-escribir). Entrega False si no se obtuvo."""
    from atlas_core.almacenamiento_portable import SesionOcupadaError, bloqueo_sesion
    carpeta = raiz.joinpath(*rel.split("/")).parent
    limite = time.monotonic() + ESPERA_LOCK_FUSION_SEGUNDOS
    while True:
        lock = bloqueo_sesion(carpeta, FUSIONABLES[rel])
        try:
            lock.__enter__()
        except SesionOcupadaError:
            if time.monotonic() >= limite:
                yield False
                return
            time.sleep(0.05)
        else:
            break
    try:
        yield True
    finally:
        lock.__exit__(None, None, None)


def _escribir_reemplazando(origen: Path, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_name(f".{destino.name}.atlas_lote.{os.getpid()}.tmp")
    shutil.copyfile(origen, temporal)
    os.replace(temporal, destino)


def _escribir_json_durable(ruta: Path, contenido: dict) -> None:
    temporal = ruta.with_name(f".{ruta.name}.{os.getpid()}.tmp")
    with open(temporal, "w", encoding="utf-8") as archivo:
        json.dump(contenido, archivo, ensure_ascii=False, indent=1)
        archivo.flush()
        os.fsync(archivo.fileno())
    os.replace(temporal, ruta)


# --------------------------------------------------------- transacción
class TransaccionLote:
    """Una transacción por lote. Uso: ``preparar`` → ``capa`` + ``aislada``
    (ejecutar las acciones) → ``validar`` → ``publicar``; ``descartar`` al
    final siempre (conserva sólo un diario local aún sin completar)."""

    def __init__(self, raiz, *, documentos=(), reloj=lambda: datetime.now(timezone.utc)):
        self.raiz = Path(raiz).resolve()
        self.id = uuid.uuid4().hex
        self.carpeta = carpeta_transacciones(self.raiz) / f"{reloj().strftime('%Y%m%d_%H%M%S')}_{self.id[:12]}"
        self.copia = self.carpeta / "raiz"
        self.documentos = {str(d) for d in documentos if str(d)}
        self.base: dict[str, str | None] = {}
        self.envios: list[str] = []
        # Derivados fusionables: (huella, contenido) copiados a la preparación.
        self.base_fusion: dict[str, tuple[str | None, dict | None]] = {}
        self.fusion: dict[str, str] = {}
        self.base_real_fusion: dict[str, str | None] = {}
        self.publicada = False
        self._conservar = False

    # ---------------------------------------------------------- preparar
    def _envios_del_lote(self) -> list[str]:
        """Envíos Mobile de los transportes de los documentos del lote (la
        convergencia Mobile de una corrección recorre las guías afectadas)."""
        dataset = self.raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
        if not self.documentos or not dataset.is_file():
            return []
        from atlas_core.acciones_operacionales import _configurar_limite_campo_csv
        _configurar_limite_campo_csv()
        with dataset.open(encoding="utf-8-sig", newline="") as archivo:
            filas = list(csv.DictReader(archivo, delimiter=";"))
        transportes = {str(f.get("numero_transporte") or "").strip() for f in filas
                       if str(f.get("archivo") or "") in self.documentos} - {""}
        envios = set()
        for fila in filas:
            archivo = str(fila.get("archivo") or "")
            if archivo in self.documentos or str(fila.get("numero_transporte") or "").strip() in transportes:
                partes = archivo.split("/")
                if len(partes) > 2 and partes[0] == "mobile":
                    envios.add(partes[1])
        return sorted(e for e in envios if (self.raiz / CARPETA_ENVIOS / e).is_dir())

    def preparar(self) -> None:
        if self.copia.exists():
            raise ErrorTransaccion("TRANSACCION_EXISTENTE", f"{self.copia} ya existe")
        self.copia.mkdir(parents=True)
        self.envios = self._envios_del_lote()
        rels: list[str] = []
        for carpeta in (*CARPETAS, *(f"{CARPETA_ENVIOS}/{e}" for e in self.envios)):
            rels.extend(_archivos(self.raiz, carpeta))
        rels.extend(r for r in SUELTOS if (self.raiz / r).is_file())
        for carpeta in CARPETAS:
            self.copia.joinpath(*carpeta.split("/")).mkdir(parents=True, exist_ok=True)
        for rel in rels:
            destino = self.copia.joinpath(*rel.split("/"))
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.raiz.joinpath(*rel.split("/")), destino)
            # Huella de la COPIA: al publicar se exige que la raíz real siga así.
            self.base[rel] = _sha(destino)
        for rel in FUSIONABLES:
            # Fuera de ``base``: no se comparan; se fusionan al publicar.
            origen = self.raiz.joinpath(*rel.split("/"))
            destino = self.copia.joinpath(*rel.split("/"))
            destino.parent.mkdir(parents=True, exist_ok=True)
            if origen.is_file():
                shutil.copy2(origen, destino)
            self.base_fusion[rel] = (_sha(destino), _leer_json_dict(destino) if destino.is_file() else None)

    def capa(self, capa_real, *, escritor=None):
        from atlas_core.acciones_operacionales import CapaAccionesOperacionales
        ctx = capa_real._ctx
        return CapaAccionesOperacionales(
            self.copia, reloj=capa_real._reloj, proveedor_rutas=ctx.proveedor_rutas,
            proveedor_rutas_fallback=ctx.proveedor_rutas_fallback, ttl_preview=capa_real._ttl,
            fabrica_escritor=lambda: escritor)

    @contextlib.contextmanager
    def aislada(self):
        """Mientras corre, ninguna escritura del proceso puede tocar la raíz real."""
        clave = os.path.normcase(str(self.raiz)).rstrip("\\/") + os.sep
        _preparando.add(clave)
        copia = _clave_copia(self.copia)
        _copias_aisladas[copia] = self.raiz
        try:
            yield
        finally:
            _preparando.discard(clave)
            _copias_aisladas.pop(copia, None)

    # ----------------------------------------------------------- validar
    def _json_copia(self, rel: str, defecto):
        try:
            return json.loads(self.copia.joinpath(*rel.split("/")).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return defecto

    def validar(self, tokens: list[str]) -> list[str]:
        """Problemas que impiden publicar el lote completo (lista vacía = válido)."""
        from atlas_core.estado_confirmado import EstadoNoVerificado, identidades_dataset
        problemas: list[str] = []
        registro = self._json_copia("operacion/actual/acciones_operacionales.json", None)
        if not isinstance(registro, dict):
            return ["registro de acciones ilegible en la preparación"]
        marcas = [t for t, p in (registro.get("previews") or {}).items()
                  if isinstance(p, dict) and (p.get("publicacion_iniciada") or p.get("confirmacion_recuperable"))]
        if marcas:
            problemas.append(f"publicación interrumpida en la preparación ({len(marcas)})")
        auditoria = [a for a in registro.get("auditoria") or [] if isinstance(a, dict)]
        for token in tokens:
            n = sum(1 for a in auditoria if a.get("token") == token and a.get("resultado") == "APLICADA")
            if n != 1:
                problemas.append(f"la acción {token[:8]} figura {n} veces aplicada en la auditoría")
        dataset_rel = "operacion/actual/analisis_completo_guias.csv"
        real, copia = self.raiz / dataset_rel, self.copia / dataset_rel
        try:
            antes = identidades_dataset(real.read_bytes()) if real.is_file() else set()
            despues = identidades_dataset(copia.read_bytes()) if copia.is_file() else set()
            if antes != despues:
                problemas.append(f"el dataset perdería {len(antes - despues)} y ganaría {len(despues - antes)} documentos")
        except (OSError, EstadoNoVerificado) as error:
            problemas.append(f"dataset no verificable: {error}")
        ledger_rel = "operacion/actual/decisiones_aplicadas.json"
        try:
            previo = json.loads((self.raiz / ledger_rel).read_text(encoding="utf-8")) if (self.raiz / ledger_rel).is_file() else {}
        except (OSError, ValueError):
            previo = None
        nuevo = self._json_copia(ledger_rel, None)
        if previo is None or not isinstance(nuevo, dict) or not isinstance(nuevo.get("aplicaciones", []), list):
            problemas.append("ledger de decisiones ilegible")
        else:
            ids = lambda d: [json.dumps(a, sort_keys=True) for a in (d or {}).get("aplicaciones", []) if isinstance(a, dict)]
            faltan = set(ids(previo)) - set(ids(nuevo))
            if faltan:
                problemas.append(f"el ledger perdería {len(faltan)} asientos")
        estado_rel = "operacion/actual/estado_operacion.json"
        if self.base.get(estado_rel) != _sha(self.copia / estado_rel):
            estado = self._json_copia(estado_rel, {})
            reporte = str(estado.get("reporte_vigente") or "")
            if not reporte or not (self.copia / reporte / "viajes.csv").is_file():
                problemas.append("el reporte vigente del lote no quedó publicado en la preparación")
            huella = estado.get("dataset_sha256")
            if huella and huella != _sha(copia):
                problemas.append("estado_operacion no corresponde al dataset preparado")
        return problemas

    # ---------------------------------------------------------- publicar
    def cambios(self) -> tuple[dict[str, Path], list[str], list[str]]:
        escribir: dict[str, Path] = {}
        publicables: list[str] = []
        for actual, _dirs, nombres in os.walk(self.copia):
            for nombre in nombres:
                ruta = Path(actual) / nombre
                rel = _rel(self.copia, ruta)
                if _ignorable(rel) or rel in VOLATILES or rel in FUSIONABLES:
                    continue
                if rel.startswith(PUBLICABLES):
                    if rel not in self.base:
                        publicables.append(rel)
                    continue
                if self.base.get(rel, "ausente") != _sha(ruta):
                    escribir[rel] = ruta
        borrar = sorted(rel for rel in self.base
                        if not rel.startswith(PUBLICABLES) and rel not in VOLATILES
                        and not self.copia.joinpath(*rel.split("/")).is_file())
        return escribir, borrar, sorted(publicables)

    def _orden(self, rels) -> list[str]:
        return sorted(rels, key=lambda r: (r in _ULTIMOS, r))

    def publicar(self) -> dict:
        from atlas_core.acciones_operacionales import _bloqueo_acciones
        escribir, borrar, publicables = self.cambios()
        if not escribir and not borrar:
            return {"estado": "SIN_CAMBIOS", "rutas": [], "publicables": 0}
        with _bloqueo_acciones(self.raiz / "operacion" / "actual", esperar=True):
            distintos = sorted(rel for rel, sha in self.base.items()
                               if rel not in VOLATILES and _sha(self.raiz.joinpath(*rel.split("/"))) != sha)
            aparecidos = sorted(rel for rel in escribir if rel not in self.base
                                and self.raiz.joinpath(*rel.split("/")).exists())
            if distintos or aparecidos:
                raise ErrorTransaccion(
                    "ESTADO_CAMBIO_DURANTE_PREPARACION",
                    "los datos cambiaron mientras se preparaba el lote "
                    f"({', '.join((distintos + aparecidos)[:3])}); no se aplicó nada")
            with contextlib.ExitStack() as locks_fusion:
                fusionados = self._fusionar_derivados(locks_fusion)
                escribir.update(fusionados)
                return self._confirmar_y_escribir(escribir, borrar, publicables)

    def _fusionar_derivados(self, locks: contextlib.ExitStack) -> dict[str, Path]:
        """Por cada derivado fusionable que el lote amplió: toma su lock (hasta
        escribirlo en la raíz) y prepara, fuera de la raíz, la caché real
        vigente + las entradas nuevas del lote. Sin lock dentro de la espera,
        el derivado se omite: es una memoria, el lote no depende de ella."""
        listos: dict[str, Path] = {}
        for rel, (sha_base, base) in self.base_fusion.items():
            copia = self.copia.joinpath(*rel.split("/"))
            if not copia.is_file() or _sha(copia) == sha_base:
                continue
            if not locks.enter_context(_lock_fusionable(self.raiz, rel)):
                log.warning("Lote %s: %s ocupado; sus entradas nuevas no se guardan", self.id[:12], rel)
                self.fusion[rel] = "OMITIDO_LOCK_OCUPADO"
                continue
            real_ruta = self.raiz.joinpath(*rel.split("/"))
            real = _leer_json_dict(real_ruta)
            fusion = fusionar_entradas(real, base if base is not None else {}, _leer_json_dict(copia))
            if fusion is None:
                self.fusion[rel] = "SIN_ENTRADAS_NUEVAS"
                continue
            destino = self.carpeta / CARPETA_FUSION / Path(*rel.split("/"))
            destino.parent.mkdir(parents=True, exist_ok=True)
            _escribir_json_durable(destino, fusion)
            self.base_real_fusion[rel] = _sha(real_ruta)
            self.fusion[rel] = "FUSIONADO"
            listos[rel] = destino
        return listos

    def _confirmar_y_escribir(self, escribir: dict[str, Path], borrar: list[str], publicables: list[str]) -> dict:
        """Con el lock de acciones (y el de cada derivado fusionado) tomado."""
        from atlas_core.estado_confirmado import custodia_de_raiz
        # Reportes y respaldos nuevos (no custodiados): antes del punto de
        # confirmación, para que el estado confirmado nunca nombre un
        # reporte ausente. Si no se confirma, se retiran.
        copiados: list[Path] = []
        try:
            for rel in publicables:
                destino = self.raiz.joinpath(*rel.split("/"))
                if destino.exists():
                    continue
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.copia.joinpath(*rel.split("/")), destino)
                copiados.append(destino)
            custodia = custodia_de_raiz(self.raiz)
            pares = [(self.raiz.joinpath(*r.split("/")), escribir[r]) for r in self._orden(escribir)]
            pares += [(self.raiz.joinpath(*r.split("/")), None) for r in borrar]
            # ---------------- PUNTO DE CONFIRMACIÓN ----------------
            if custodia is not None:
                custodia.custodiar_conjunto(pares)
                modo = "CUSTODIA"
            else:
                self._confirmar_localmente(escribir, borrar)
                modo = "DIARIO_LOCAL"
        except BaseException as error:
            from atlas_core.estado_confirmado import ConfirmacionIncierta
            if isinstance(error, ConfirmacionIncierta):
                # Puede haber quedado (entonces la recuperación lo completa
                # entero y necesita sus reportes): no se retira nada. Se
                # deja constancia local para que el próximo lote lo
                # resuelva ANTES de prepararse (nunca se aplica dos veces).
                self._marcar_incierto(custodia, escribir, borrar)
                raise ErrorTransaccion(
                    "CONFIRMACION_INCIERTA",
                    "Cloud no respondió al confirmar el lote y no se pudo comprobar si lo registró. Será todo o "
                    "nada: si quedó registrado, Atlas lo completa entero en el próximo ciclo; si no, no se aplicó "
                    "ninguno. Abre de nuevo la ficha antes de reintentar") from error
            for destino in reversed(copiados):
                with contextlib.suppress(OSError):
                    destino.unlink()
            if isinstance(error, ErrorTransaccion):
                raise
            if not isinstance(error, Exception):
                raise
            raise ErrorTransaccion("CONFIRMACION_NO_PERSISTIDA",
                                   f"no se pudo confirmar el lote ({type(error).__name__}: {error}); "
                                   "no se aplicó nada") from error
        self.publicada = True
        pendientes = self._escribir_confirmado(pares, custodia)
        if modo == "DIARIO_LOCAL" and not pendientes:
            self._conservar = False
        return {"estado": "PUBLICADA", "modo": modo, "rutas": sorted([*escribir, *borrar]),
                "publicables": len(copiados), "pendientes_locales": pendientes,
                "derivados_fusionados": dict(self.fusion)}

    def _marcar_incierto(self, custodia, escribir: dict[str, Path], borrar: list[str]) -> None:
        from atlas_core.estado_confirmado import ruta_diario
        lease = getattr(custodia, "_lease", None)
        if lease is None:
            return
        marca = {"tipo": "ATLAS_LOTE_INCIERTO", "id": self.id, "raiz": str(self.raiz),
                 "diario": ruta_diario(lease.escritor_id, int(getattr(lease, "epoca", 0) or 0)),
                 "contenido": {**{rel: _sha(ruta) for rel, ruta in escribir.items()}, **{rel: None for rel in borrar}},
                 "en": datetime.now(timezone.utc).isoformat()}
        carpeta = carpeta_transacciones(self.raiz) / CARPETA_INCIERTOS
        carpeta.mkdir(parents=True, exist_ok=True)
        _escribir_json_durable(carpeta / f"{self.id}.json", marca)

    def _confirmar_localmente(self, escribir: dict[str, Path], borrar: list[str]) -> None:
        diario = {"tipo": "ATLAS_TRANSACCION_LOTE", "id": self.id, "raiz": str(self.raiz),
                  "estado": ESTADO_CONFIRMADA, "confirmada_en": datetime.now(timezone.utc).isoformat(),
                  "escribir": {rel: _sha(ruta) for rel, ruta in escribir.items()},
                  "borrar": list(borrar),
                  "base": {rel: (self.base_real_fusion.get(rel) if rel in FUSIONABLES else self.base.get(rel))
                           for rel in [*escribir, *borrar]},
                  # Se completan fusionando con la raíz de ese momento, nunca
                  # bloquean el lote (ver completar_pendientes).
                  "fusionables": sorted(rel for rel in escribir if rel in FUSIONABLES)}
        self._conservar = True
        _escribir_json_durable(self.carpeta / ARCHIVO_DIARIO, diario)

    def _escribir_confirmado(self, pares, custodia) -> list[str]:
        """Ya confirmado: un fallo aquí no deshace nada (la recuperación lo
        completa); sólo se informa qué rutas faltan en la raíz local."""
        from atlas_core.estado_confirmado import escrituras_ya_custodiadas
        contexto = escrituras_ya_custodiadas() if custodia is not None else contextlib.nullcontext()
        pendientes = []
        with contexto:
            for destino, origen in pares:
                rel = _rel(self.raiz, destino)
                try:
                    if _antes_de_escribir is not None:
                        _antes_de_escribir(rel)
                    if origen is None:
                        destino.unlink(missing_ok=True)
                    else:
                        _escribir_reemplazando(origen, destino)
                except Exception as error:  # noqa: BLE001 -- confirmado: se completa al recuperar
                    log.warning("Lote confirmado; %s pendiente en la raíz local: %s", rel, error)
                    pendientes.append(rel)
        if custodia is not None:
            for destino, origen in pares:
                rel = _rel(self.raiz, destino)
                if rel not in pendientes and _sha(destino) != custodia.contenido_custodiado(destino):
                    pendientes.append(rel)
        return pendientes

    def descartar(self) -> None:
        if self._conservar:
            return
        shutil.rmtree(self.carpeta, ignore_errors=True)


# ------------------------------------------------------- recuperación
def completar_pendientes(raiz) -> dict:
    """Termina las transacciones confirmadas con diario local (sin custodia)
    que un corte dejó a medias. Sólo escribe una ruta si la raíz aún tiene su
    contenido base (o ya el final); si otra cosa la cambió, se detiene sin
    tocarla y lo informa. Retira copias de preparación abandonadas."""
    raiz = Path(raiz).resolve()
    resultado = {"completadas": [], "bloqueadas": [], "retiradas": 0}
    carpeta = carpeta_transacciones(raiz)
    if not carpeta.is_dir():
        return resultado
    for transaccion in sorted(p for p in carpeta.iterdir() if p.is_dir() and p.name != CARPETA_INCIERTOS):
        ruta_diario = transaccion / ARCHIVO_DIARIO
        if not ruta_diario.is_file():
            try:
                viejo = time.time() - transaccion.stat().st_mtime > ABANDONO_SEGUNDOS
            except OSError:
                viejo = False
            if viejo:
                shutil.rmtree(transaccion, ignore_errors=True)
                resultado["retiradas"] += 1
            continue
        try:
            diario = json.loads(ruta_diario.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            resultado["bloqueadas"].append({"transaccion": transaccion.name, "motivo": "DIARIO_ILEGIBLE"})
            continue
        if diario.get("estado") != ESTADO_CONFIRMADA or os.path.normcase(str(diario.get("raiz"))) != os.path.normcase(str(raiz)):
            continue
        base = diario.get("base") or {}
        fusionables = set(diario.get("fusionables") or []) & set(FUSIONABLES)
        conflictos, acciones, fusiones = [], [], []
        for rel, final in (diario.get("escribir") or {}).items():
            actual = _sha(raiz.joinpath(*rel.split("/")))
            if actual == final:
                continue
            if rel in fusionables:
                fusiones.append(rel)
                continue
            origen = transaccion / "raiz" / Path(*rel.split("/"))
            if actual != base.get(rel) or _sha(origen) != final:
                conflictos.append(rel)
            else:
                acciones.append((rel, origen))
        for rel in diario.get("borrar") or []:
            actual = _sha(raiz.joinpath(*rel.split("/")))
            if actual is None:
                continue
            if actual != base.get(rel):
                conflictos.append(rel)
            else:
                acciones.append((rel, None))
        if conflictos:
            log.warning("Transacción de lote %s sin completar: %s cambió fuera de ella", transaccion.name, conflictos[:5])
            resultado["bloqueadas"].append({"transaccion": transaccion.name, "motivo": "CONTENIDO_AJENO",
                                            "rutas": sorted(conflictos)})
            continue
        for rel, origen in sorted(acciones, key=lambda a: (a[0] in _ULTIMOS, a[0])):
            destino = raiz.joinpath(*rel.split("/"))
            if origen is None:
                destino.unlink(missing_ok=True)
            else:
                _escribir_reemplazando(origen, destino)
        for rel in fusiones:
            _completar_fusion(raiz, rel, transaccion / CARPETA_FUSION / Path(*rel.split("/")))
        shutil.rmtree(transaccion, ignore_errors=True)
        resultado["completadas"].append({"transaccion": transaccion.name, "rutas": len(acciones)})
    return resultado


def _completar_fusion(raiz: Path, rel: str, preparado: Path) -> None:
    """Derivado fusionable de un lote confirmado localmente: se agregan a la
    caché VIGENTE las entradas preparadas que aún le falten (lo que la raíz
    tenga ya, aunque otro proceso lo haya cambiado, se conserva)."""
    if not preparado.is_file():
        return
    with _lock_fusionable(raiz, rel) as obtenido:
        if not obtenido:
            log.warning("Lote local: %s ocupado; sus entradas nuevas no se guardan", rel)
            return
        destino = raiz.joinpath(*rel.split("/"))
        fusion = fusionar_entradas(_leer_json_dict(destino), None, _leer_json_dict(preparado))
        if fusion is not None:
            destino.parent.mkdir(parents=True, exist_ok=True)
            _escribir_json_durable(destino, fusion)


def resolver_inciertos(raiz) -> dict:
    """Antes de preparar un lote: resuelve los lotes de este equipo cuya
    confirmación Cloud quedó incierta, para que reenviar la ficha nunca los
    aplique dos veces ni deje un diario abandonado (en revisión por
    VERSION_POSTERIOR). Con la sesión (custodia y lease vigentes):

    * diario del lote ABIERTO y con su contenido: se recupera entero ahora
      (``recuperar_turno``, todo o nada); el reenvío queda idempotente;
    * diario cerrado o sin ese contenido: el lote ya quedó (lo completó el
      PULL) o nunca llegó; la constancia se retira;
    * sin respuesta de Cloud, sin sesión o recuperación bloqueada: se lanza
      ``LOTE_INCIERTO_PENDIENTE`` y no se prepara nada nuevo."""
    from atlas_core.estado_confirmado import custodia_de_raiz, interpretar_diario
    raiz = Path(raiz).resolve()
    carpeta = carpeta_transacciones(raiz) / CARPETA_INCIERTOS
    marcas = sorted(carpeta.glob("*.json")) if carpeta.is_dir() else []
    resultado = {"recuperados": [], "descartados": []}
    if not marcas:
        return resultado
    custodia = custodia_de_raiz(raiz)
    lease = getattr(custodia, "_lease", None) if custodia is not None else None
    pendiente = ErrorTransaccion(
        "LOTE_INCIERTO_PENDIENTE",
        "un lote anterior quedó sin confirmación de Cloud y todavía no se puede resolver; no se aplicó nada nuevo. "
        "Reintenta en unos minutos (el PULL lo completa entero si quedó registrado)")
    if lease is None or not getattr(lease, "vigente", False):
        raise pendiente
    for ruta in marcas:
        try:
            marca = json.loads(ruta.read_text(encoding="utf-8"))
            diario, esperado = str(marca["diario"]), dict(marca["contenido"])
        except (OSError, ValueError, KeyError, TypeError):
            raise pendiente from None
        try:
            datos = custodia.cliente.manifiesto()
            remoto = {r: s for r, s, _v in datos.get("archivos", [])}
            sha = remoto.get(diario)
            contenido = interpretar_diario(diario, custodia.cliente.descargar(sha), sha)["contenido"] if sha else {}
        except Exception as error:  # noqa: BLE001 -- sin certeza no se prepara nada
            raise pendiente from error
        lleva_lote = bool(sha) and all(contenido.get(r, "ausente") == h for r, h in esperado.items())
        if lleva_lote:
            r = custodia.recuperar_turno(lease, diario, aplicar=True)
            if r.get("estado") not in {"RECUPERADO", "YA_CERRADO"}:
                log.warning("Lote incierto %s no recuperable aún: %s", diario, r.get("bloqueos") or r.get("estado"))
                try:
                    vencida = (datetime.now(timezone.utc) - datetime.fromisoformat(str(marca.get("en")))).total_seconds()                         > VIGENCIA_INCIERTO_SEGUNDOS
                except (TypeError, ValueError):
                    vencida = True
                if not vencida:
                    raise pendiente
                # Tras la vigencia no se bloquea más la ficha: si ese diario
                # sigue abierto ya no puede aplicarse sobre una versión
                # posterior (recuperación todo o nada), así que reenviar no
                # duplica; queda en revisión para la persona.
                log.warning("Lote incierto %s sin resolver tras la vigencia; se deja en revisión", diario)
                resultado["descartados"].append(diario)
                ruta.unlink(missing_ok=True)
                continue
            resultado["recuperados"].append(diario)
        else:
            resultado["descartados"].append(diario)
        ruta.unlink(missing_ok=True)
    return resultado
