"""Lectura B1 sobre el último estado confirmado, sin turno ni red.

``preparar_lectura_confirmada`` (P0 07/12) es la que usa la consulta B1 de
Desktop: arma, una vez por versión confirmada, una copia privada de lo que
una consulta lee (``operacion/actual``, ``catalogos_privados`` y el reporte
vigente) verificando cada byte contra el manifiesto que la custodia guarda en
la carpeta local de la empresa al confirmar en Cloud. Nunca lee la raíz de
trabajo, que PULL escribe con el turno: sólo la raíz publicada (que recibe
exclusivamente contenido confirmado) y la instantánea anterior. Escribe sólo
dentro de la carpeta de instantáneas que recibe.

``construir`` (prototipo 2b8b361) sigue siendo la variante con descarga desde
Cloud; no se usa desde Desktop porque la consulta corre sin red.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath

from atlas_core.estado_confirmado import EstadoNoVerificado


def _ruta_segura(ruta: str) -> bool:
    p = PurePosixPath(ruta)
    win = PureWindowsPath(ruta)
    return not (not ruta or '\\' in ruta or ':' in ruta or p.is_absolute() or win.is_absolute()
                or any(x in ('', '.', '..') or x.endswith((' ', '.')) for x in ruta.split('/')))


def _rutas(datos: dict) -> dict[str, str]:
    resultado = {}
    normalizadas = set()
    for fila in datos.get('archivos', []):
        if not isinstance(fila, (list, tuple)) or len(fila) != 3:
            raise EstadoNoVerificado('manifiesto invalido')
        ruta, huella, _version = fila
        if not isinstance(ruta, str):
            raise EstadoNoVerificado('ruta invalida')
        if ruta.startswith('.atlas_custodia/'):
            continue
        if not _ruta_segura(ruta):
            raise EstadoNoVerificado('ruta insegura en manifiesto')
        normal = ruta.casefold()
        if normal in normalizadas:
            raise EstadoNoVerificado('rutas duplicadas en manifiesto')
        normalizadas.add(normal)
        if huella is None:
            continue
        if not isinstance(huella, str) or not re.fullmatch(r'[0-9a-f]{64}', huella):
            raise EstadoNoVerificado('huella invalida en manifiesto')
        resultado[ruta] = huella
    return resultado


def construir(cliente, origen: Path, destino: Path, *, verificar_empresa=False) -> dict:
    """Copia bytes verificados, deteniéndose si la marca cambia en el proceso.

    Los archivos locales sirven solo como caché y nunca como autoridad. Un
    archivo sin huella remota no entra en la copia. Ante error el destino queda
    incompleto y el llamador no debe utilizarlo.
    """
    origen, destino = Path(origen).resolve(), Path(destino).resolve()
    if destino == origen or destino.is_relative_to(origen) or origen.is_relative_to(destino):
        raise EstadoNoVerificado('destino no aislado')
    if destino.exists():
        raise EstadoNoVerificado('destino ya existe')
    marca = cliente.manifiesto()
    rutas = _rutas(marca)
    if verificar_empresa:
        from atlas_core.aislamiento_empresas import verificar_manifiesto_empresa
        verificacion = verificar_manifiesto_empresa(origen, rutas, cliente.descargar)
        if verificacion['estado'] != 'COINCIDE':
            raise EstadoNoVerificado('custodia de empresa sin identidad verificable')
    if not isinstance(marca.get('version'), int):
        raise EstadoNoVerificado('version invalida')
    destino.mkdir(parents=True, exist_ok=False)
    for rel, huella in rutas.items():
        local = origen.joinpath(*rel.split('/'))
        datos = None
        try:
            # No seguir enlaces que conduzcan fuera de la raíz de la empresa.
            if local.resolve().is_relative_to(origen):
                datos = local.read_bytes()
        except OSError:
            pass
        if datos is None or hashlib.sha256(datos).hexdigest() != huella:
            datos = cliente.descargar(huella)
        if hashlib.sha256(datos).hexdigest() != huella:
            raise EstadoNoVerificado('contenido no coincide con huella confirmada')
        archivo = destino.joinpath(*rel.split('/'))
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_bytes(datos)
    final = cliente.manifiesto()
    if final.get('version') != marca['version'] or _rutas(final) != rutas:
        raise EstadoNoVerificado('marca cambio durante la lectura')
    return {'version': marca['version'], 'archivos': len(rutas)}


# ------------------------------------------------- lectura confirmada (P0 07/12)
# Lo que lee una consulta B1 (medido con gancho de auditoría sobre fichas,
# revisiones, aprobaciones y catálogos): los archivos directos de estas
# carpetas y el ``viajes.csv`` del reporte vigente.
CARPETAS_LECTURA = ('operacion/actual', 'catalogos_privados')
RUTA_DATASET = 'operacion/actual/analisis_completo_guias.csv'
RUTA_ESTADO = 'operacion/actual/estado_operacion.json'
MANIFIESTO_REPORTE = 'manifest_reporte_viajes.json'
REGISTRO = 'instantanea.json'
FORMATO = 1
_HUELLA = re.compile(r'[0-9a-f]{64}')
_NOMBRE_SALIDA = re.compile(r'[A-Za-z0-9_.-]{1,120}')
_TEMPORAL_VENCIDO_S = 600


class SinCustodiaLocal(EstadoNoVerificado):
    """Este equipo no tiene manifiesto confirmado local de la empresa."""


class InstantaneaIncompleta(EstadoNoVerificado):
    """La raíz publicada aún no tiene todo lo confirmado (publicación en curso)."""


def carpeta_estado_confirmado(raiz) -> Path:
    """Carpeta local donde la custodia guarda la marca confirmada de la empresa dueña de ``raiz``."""
    from atlas_core.aislamiento_empresas import base_local, empresa_de_raiz
    return base_local(empresa_de_raiz(raiz)) / 'cache' / 'estado_confirmado'


def carpeta_instantaneas(raiz) -> Path:
    """Única carpeta que escribe la consulta B1: privada de la empresa y fuera de toda raíz."""
    from atlas_core.aislamiento_empresas import base_local, empresa_de_raiz
    return base_local(empresa_de_raiz(raiz)) / 'cache' / 'instantanea_b1'


def manifiesto_confirmado_local(carpeta_estado: Path) -> tuple[int, dict[str, str]]:
    """``(version, {ruta: huella})`` que la custodia escribió al confirmar en Cloud."""
    ruta = Path(carpeta_estado) / 'manifiesto.json'
    try:
        datos = json.loads(ruta.read_bytes())
    except FileNotFoundError:
        raise SinCustodiaLocal('sin manifiesto confirmado local') from None
    except (OSError, ValueError) as error:
        raise EstadoNoVerificado(f'manifiesto confirmado local ilegible: {error}') from None
    version = datos.get('version') if isinstance(datos, dict) else None
    archivos = datos.get('archivos') if isinstance(datos, dict) else None
    if not isinstance(version, int) or isinstance(version, bool) or version < 0 or not isinstance(archivos, dict):
        raise EstadoNoVerificado('manifiesto confirmado local invalido')
    resultado, vistos = {}, set()
    for rel, huella in archivos.items():
        if not isinstance(rel, str) or rel.startswith('.atlas_custodia/'):
            continue
        if not _ruta_segura(rel):
            raise EstadoNoVerificado('ruta insegura en manifiesto')
        if rel.casefold() in vistos:
            raise EstadoNoVerificado('rutas duplicadas en manifiesto')
        vistos.add(rel.casefold())
        if huella is None:
            continue
        if not isinstance(huella, str) or not _HUELLA.fullmatch(huella):
            raise EstadoNoVerificado('huella invalida en manifiesto')
        resultado[rel] = huella
    return version, resultado


def _de_lectura(rel: str) -> bool:
    return rel.rpartition('/')[0] in CARPETAS_LECTURA


def _raiz_de(carpeta_version: Path, empresa_id: str) -> Path:
    # La posición conserva la empresa dueña (``empresa_de_raiz``) de la copia.
    from atlas_core.aislamiento_empresas import CARPETA_EMPRESAS, EMPRESA_MBT
    return carpeta_version / 'atlas' if empresa_id == EMPRESA_MBT else carpeta_version / CARPETA_EMPRESAS / empresa_id


def _sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _leer(ruta: Path) -> bytes | None:
    try:
        return ruta.read_bytes()
    except OSError:
        return None


def _filas_csv(datos: bytes) -> int:
    lector = csv.reader(io.StringIO(datos.decode('utf-8-sig'), newline=''), delimiter=';')
    return max(sum(1 for _ in lector) - 1, 0)


def _reporte_verificado(origenes: list[Path], carpeta: str, huella_dataset: str) -> dict[str, bytes]:
    """Archivos del reporte vigente generado desde el dataset confirmado.

    Los reportes no están en la marca (cada publicación crea su carpeta y no
    se reescribe); lo que los liga al estado confirmado es su manifiesto:
    ``origen.sha256`` debe ser la huella confirmada del dataset y
    ``viajes.csv`` debe estar completo (``totales.viajes`` filas)."""
    ultimo = 'reporte vigente no disponible'
    for origen in origenes:
        base = origen.joinpath(*carpeta.split('/'))
        crudo = _leer(base / MANIFIESTO_REPORTE)
        if crudo is None:
            continue
        try:
            manifiesto = json.loads(crudo.decode('utf-8-sig'))
            if manifiesto['origen']['sha256'] != huella_dataset:
                ultimo = 'reporte vigente de otro dataset'
                continue
            salidas = manifiesto['salidas']
            if (not isinstance(salidas, list) or 'viajes.csv' not in salidas
                    or not all(isinstance(n, str) and _NOMBRE_SALIDA.fullmatch(n) and n not in ('.', '..') for n in salidas)):
                ultimo = 'manifiesto de reporte invalido'
                continue
            archivos = {MANIFIESTO_REPORTE: crudo}
            for nombre in salidas:
                datos = _leer(base / nombre)
                if datos is None:
                    raise OSError(nombre)
                archivos[nombre] = datos
            if _filas_csv(archivos['viajes.csv']) != int(manifiesto['totales']['viajes']):
                ultimo = 'viajes.csv incompleto'
                continue
            return archivos
        except (OSError, ValueError, KeyError, TypeError, UnicodeDecodeError, csv.Error) as error:
            ultimo = f'reporte vigente ilegible: {type(error).__name__}'
    raise InstantaneaIncompleta(ultimo)


def _leer_registro(carpeta_version: Path) -> dict | None:
    try:
        registro = json.loads((carpeta_version / REGISTRO).read_bytes())
    except (OSError, ValueError):
        return None
    return registro if isinstance(registro, dict) and registro.get('formato') == FORMATO else None


def _verificar_existente(carpeta_version: Path, empresa_id: str, origen: str) -> dict | None:
    """Registro de una instantánea completa cuyos bytes siguen siendo los verificados."""
    registro = _leer_registro(carpeta_version)
    if registro is None or registro.get('empresa_id') != empresa_id or registro.get('raiz_origen') != origen:
        return None
    raiz = _raiz_de(carpeta_version, empresa_id)
    esperados = dict(registro.get('archivos') or {})
    reporte = registro.get('reporte')
    if isinstance(reporte, dict):
        for nombre, huella in (reporte.get('archivos') or {}).items():
            esperados[f"{reporte['carpeta']}/{nombre}"] = huella
    for rel, huella in esperados.items():
        datos = _leer(raiz.joinpath(*rel.split('/')))
        if datos is None or _sha(datos) != huella:
            return None
    return registro


def _origen_id(raiz) -> str:
    return os.path.normcase(os.path.abspath(raiz))


def _limpiar(base: Path, conservar: set[str]) -> None:
    """Deja la vigente y la anterior completa; borra temporales abandonados."""
    if not base.is_dir():
        return
    completas = []
    for hijo in base.iterdir():
        if hijo.name.startswith('.v'):
            try:
                if time.time() - hijo.stat().st_mtime > _TEMPORAL_VENCIDO_S:
                    shutil.rmtree(hijo, ignore_errors=True)
            except OSError:
                pass
        elif re.fullmatch(r'v\d+', hijo.name):
            completas.append(hijo)
    completas.sort(key=lambda p: int(p.name[1:]), reverse=True)
    sobran = [p for p in completas if p.name not in conservar][1:]
    for carpeta in sobran:
        shutil.rmtree(carpeta, ignore_errors=True)


def _anteriores(base: Path, version: int) -> list[Path]:
    if not base.is_dir():
        return []
    return sorted((p for p in base.iterdir() if re.fullmatch(r'v\d+', p.name) and int(p.name[1:]) < version),
                  key=lambda p: int(p.name[1:]), reverse=True)


def preparar_lectura_confirmada(raiz, *, base: Path | None = None, carpeta_estado: Path | None = None,
                                reloj=time.monotonic) -> dict:
    """Raíz de lectura con el último estado confirmado completo, verificado byte a byte.

    No toma turno, no usa red y no lee la raíz de trabajo. Devuelve
    ``{"raiz", "version", "version_confirmada", "vigente", "reutilizada",
    "reporte", "segundos"}``. Si la raíz publicada todavía no recibió toda la
    versión vigente (PULL publicando), entrega la instantánea completa
    anterior (``vigente`` False): también es un estado confirmado y coherente.
    Lanza ``SinCustodiaLocal`` si el equipo no tiene marca confirmada y
    ``EstadoNoVerificado`` si no hay ningún estado verificable."""
    from atlas_core.aislamiento_empresas import empresa_de_raiz, verificar_manifiesto_empresa
    inicio = reloj()
    raiz = Path(os.path.abspath(raiz))
    empresa_id = empresa_de_raiz(raiz)
    base = Path(base or carpeta_instantaneas(raiz)) / empresa_id
    origen = _origen_id(raiz)
    if base.resolve().is_relative_to(raiz.resolve()) or raiz.resolve().is_relative_to(base.resolve()):
        raise EstadoNoVerificado('instantanea no aislada de la raiz')
    version, confirmados = manifiesto_confirmado_local(carpeta_estado or carpeta_estado_confirmado(raiz))
    archivos = {rel: huella for rel, huella in confirmados.items() if _de_lectura(rel)}
    if RUTA_DATASET not in archivos or RUTA_ESTADO not in archivos:
        raise EstadoNoVerificado('estado confirmado sin dataset o sin estado de operacion')

    def resultado(carpeta_version: Path, registro: dict, reutilizada: bool) -> dict:
        reporte = registro.get('reporte')
        return {'raiz': _raiz_de(carpeta_version, empresa_id), 'version': registro['version'],
                'version_confirmada': version, 'vigente': registro['version'] == version,
                'reutilizada': reutilizada, 'reporte': reporte['carpeta'] if isinstance(reporte, dict) else None,
                'segundos': round(reloj() - inicio, 3)}

    destino = base / f'v{version}'
    registro = _verificar_existente(destino, empresa_id, origen)
    if registro is not None and registro.get('version') == version and registro.get('archivos') == archivos:
        return resultado(destino, registro, True)
    if destino.exists():
        # Incompleta o alterada: se aparta (nombre temporal) y se rehace.
        apartada = base / f'.v{version}-descartada-{uuid.uuid4().hex[:12]}'
        try:
            os.replace(destino, apartada)
            shutil.rmtree(apartada, ignore_errors=True)
        except OSError:
            pass
    anteriores = [p for p in _anteriores(base, version) if _leer_registro(p)]
    try:
        registro = _construir_version(raiz, base, destino, empresa_id, origen, version, archivos, anteriores,
                                      confirmados, verificar_manifiesto_empresa)
    except InstantaneaIncompleta:
        for anterior in anteriores:
            registro = _verificar_existente(anterior, empresa_id, origen)
            if registro is not None:
                return resultado(anterior, registro, True)
        raise
    _limpiar(base, {destino.name})
    return resultado(destino, registro, False)


def _construir_version(raiz: Path, base: Path, destino: Path, empresa_id: str, origen: str, version: int,
                       archivos: dict[str, str], anteriores: list[Path], confirmados: dict[str, str],
                       verificar_manifiesto_empresa) -> dict:
    fuentes = [_raiz_de(p, empresa_id) for p in anteriores[:1]] + [raiz]
    temporal = base / f'.v{version}-{uuid.uuid4().hex[:12]}'
    raiz_tmp = _raiz_de(temporal, empresa_id)
    try:
        contenido = {}
        for rel, huella in archivos.items():
            for fuente in fuentes:
                datos = _leer(fuente.joinpath(*rel.split('/')))
                if datos is not None and _sha(datos) == huella:
                    contenido[rel] = datos
                    break
            else:
                raise InstantaneaIncompleta(f'{rel} aun no publicado en su version confirmada')
        estado = json.loads(contenido[RUTA_ESTADO].decode('utf-8-sig'))
        from atlas_core.estado_confirmado import carpeta_reporte_vigente
        carpeta = carpeta_reporte_vigente(contenido[RUTA_ESTADO])
        reporte = None
        if carpeta is not None and estado.get('dataset_sha256') == archivos[RUTA_DATASET]:
            # Sin coherencia demostrable el reporte no entra: las consultas que
            # lo necesitan responden que no pudieron leerlo (falla cerrada).
            reporte = {'carpeta': carpeta,
                       'datos': _reporte_verificado(fuentes, carpeta, archivos[RUTA_DATASET])}
        for rel, datos in contenido.items():
            ruta = raiz_tmp.joinpath(*rel.split('/'))
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(datos)
        if reporte is not None:
            carpeta_tmp = raiz_tmp.joinpath(*carpeta.split('/'))
            carpeta_tmp.mkdir(parents=True, exist_ok=True)
            for nombre, datos in reporte['datos'].items():
                (carpeta_tmp / nombre).write_bytes(datos)
        # La marca confirmada debe ser de la empresa dueña de la raíz.
        from atlas_core.aislamiento_empresas import ErrorAislamiento
        try:
            verificar_manifiesto_empresa(raiz_tmp, confirmados, _sin_red)
        except ErrorAislamiento as error:
            raise EstadoNoVerificado(f'custodia de empresa no verificable: {error.codigo}') from None
        registro = {'formato': FORMATO, 'version': version, 'empresa_id': empresa_id, 'raiz_origen': origen,
                    'archivos': archivos, 'creada': datetime.now(timezone.utc).isoformat(),
                    'reporte': None if reporte is None else
                    {'carpeta': carpeta, 'archivos': {n: _sha(d) for n, d in reporte['datos'].items()}}}
        (temporal / REGISTRO).write_text(json.dumps(registro, ensure_ascii=False), encoding='utf-8')
        try:
            os.replace(temporal, destino)
        except OSError:
            # Otra consulta la completó primero: se usa la suya si es válida.
            existente = _verificar_existente(destino, empresa_id, origen)
            if existente is None or existente.get('archivos') != archivos:
                raise
            registro = existente
        return registro
    finally:
        if temporal.exists():
            shutil.rmtree(temporal, ignore_errors=True)


def _sin_red(_huella: str) -> bytes:
    raise InstantaneaIncompleta('marca de empresa no publicada en su version confirmada')
