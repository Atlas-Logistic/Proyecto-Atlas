"""Vistas previas B1 sin turno de escritura (P0 07/12).

La vista previa se calcula con el operador B1 de siempre, pero sobre una
«mesa» desechable: una copia privada de la lectura confirmada
(``instantanea_b1``), nunca la raíz viva. De la mesa sólo se conserva la
propuesta —la entrada de la conversación y los previews que la capa
registró (con su ``huella_base``)— en un almacén privado por empresa,
usuario y sesión, fuera de toda raíz operacional:

    <LOCALAPPDATA>/Atlas[/empresas/<id>]/cache/vistas_previas_b1/<usuario>/<sesion>/<conversacion>.json

Nada de esto toca datos operacionales ni publica: no hay lease, ni custodia,
ni escritura en la raíz publicada o de trabajo.

Al confirmar («sí»), el canal con turno importa la propuesta a la raíz de
trabajo y delega en la confirmación existente, que vuelve a planificar sobre
los datos vigentes y compara ``huella_base``: si los valores originales
cambiaron, la propuesta se rechaza (``PREVIEW_OBSOLETO``) y se pide una vista
previa nueva. La propuesta sólo la confirma el mismo usuario, empresa y sesión.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

FORMATO = 1
CARPETA = 'vistas_previas_b1'
VIGENCIA_ALMACEN = timedelta(hours=24)
_SEGMENTO = re.compile(r'[A-Za-z0-9_.:-]{1,120}')
# Lo único que la vista previa puede escribir en la mesa (todo lo demás
# delataría una ejecución, que nunca ocurre sin turno).
_ESCRITURAS_PERMITIDAS = ('operacion/actual/b1_operador_conversaciones.json',
                          'operacion/actual/acciones_operacionales.json')
_VARIABLES_ESCRITOR = ('ATLAS_CLOUD_MOTOR_TOKEN', 'ATLAS_CLOUD_MOTOR_URL')


class RequiereTurno(RuntimeError):
    """La solicitud necesita el escritor (confirmar, ejecutar o leer fuera de la copia)."""


def _clave(texto: str) -> str:
    return hashlib.sha256(texto.encode('utf-8')).hexdigest()[:24]


def carpeta_almacen(raiz) -> Path:
    from atlas_core.aislamiento_empresas import base_local, empresa_de_raiz
    return base_local(empresa_de_raiz(raiz)) / 'cache' / CARPETA


def ruta_propuesta(raiz, actor: str, sesion: str, conversacion: str) -> Path:
    for nombre, valor in (('sesion', sesion), ('conversacion', conversacion)):
        if not _SEGMENTO.fullmatch(str(valor or '')) or valor in ('.', '..'):
            raise ValueError(f'{nombre} inválida')
    # El usuario va por huella: un nombre de cuenta nunca forma una ruta.
    return carpeta_almacen(raiz) / _clave(actor) / sesion / f'{conversacion}.json'


def leer_propuesta(raiz, actor: str, sesion: str, conversacion: str) -> dict | None:
    from atlas_core.aislamiento_empresas import empresa_de_raiz
    ruta = ruta_propuesta(raiz, actor, sesion, conversacion)
    try:
        datos = json.loads(ruta.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if (not isinstance(datos, dict) or datos.get('formato') != FORMATO or datos.get('actor') != actor
            or datos.get('sesion') != sesion or datos.get('conversacion') != conversacion
            or datos.get('empresa_id') != empresa_de_raiz(raiz)):
        return None  # de otro usuario, sesión o empresa: no existe para éste
    return datos


def _guardar_propuesta(raiz, actor, sesion, conversacion, entrada: dict | None, previews: dict, version) -> None:
    from atlas_core.almacenamiento_portable import escribir_json_atomico
    from atlas_core.aislamiento_empresas import empresa_de_raiz
    ruta = ruta_propuesta(raiz, actor, sesion, conversacion)
    if not entrada:
        ruta.unlink(missing_ok=True)
        return
    ruta.parent.mkdir(parents=True, exist_ok=True)
    escribir_json_atomico(ruta, {
        'formato': FORMATO, 'empresa_id': empresa_de_raiz(raiz), 'actor': actor, 'sesion': sesion,
        'conversacion': conversacion, 'version_confirmada': version,
        'creada': datetime.now(timezone.utc).isoformat(), 'conversacion_estado': entrada, 'previews': previews})


def descartar_propuesta(raiz, actor, sesion, conversacion) -> bool:
    ruta = ruta_propuesta(raiz, actor, sesion, conversacion)
    existia = ruta.is_file()
    ruta.unlink(missing_ok=True)
    return existia


def _limpiar_vencidas(raiz) -> None:
    base = carpeta_almacen(raiz)
    limite = time.time() - VIGENCIA_ALMACEN.total_seconds()
    for archivo in base.glob('*/*/*.json') if base.is_dir() else []:
        try:
            if archivo.stat().st_mtime < limite:
                archivo.unlink()
        except OSError:
            pass
    for mesa in (base / '_mesas').glob('*') if (base / '_mesas').is_dir() else []:
        try:
            if mesa.stat().st_mtime < time.time() - 600:
                shutil.rmtree(mesa, ignore_errors=True)
        except OSError:
            pass


def _huellas(raiz: Path) -> dict[str, str]:
    salida = {}
    for p in raiz.rglob('*'):
        if p.is_file():
            rel = p.relative_to(raiz).as_posix()
            if rel.endswith('.tmp') or p.name.startswith('.atlas_lock_') or p.name.endswith('.lock'):
                continue
            salida[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return salida


def _leer_json(ruta: Path, defecto):
    try:
        return json.loads(ruta.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return defecto


class _Vigilancia:
    """Durante la vista previa ninguna lectura sale de la mesa hacia una raíz
    viva, ni hacia datos confirmados que la copia no contiene."""

    def __init__(self, vivas: list[str], mesa: Path, confirmadas: set[str]):
        self.vivas = [os.path.normcase(os.path.abspath(r)).rstrip('\\/') + os.sep for r in vivas if r]
        self.mesa = os.path.normcase(str(mesa)).rstrip('\\/') + os.sep
        self.confirmadas = confirmadas
        self.carpetas = {c.rsplit('/', 1)[0] for c in confirmadas if '/' in c}
        self.activa = False
        self.fuera: list[str] = []
        sys.addaudithook(self._gancho)

    def _gancho(self, evento, argumentos):
        if not self.activa or evento not in ('open', 'os.listdir', 'os.scandir'):
            return
        ruta = argumentos[0] if argumentos else None
        if not isinstance(ruta, (str, bytes, os.PathLike)):
            return
        normal = os.path.normcase(os.path.abspath(os.fsdecode(ruta)))
        if any((normal + os.sep).startswith(r) for r in self.vivas):
            self.fuera.append(normal)
            raise PermissionError('B1: vista previa fuera del estado confirmado')
        if (normal + os.sep).startswith(self.mesa) and not os.path.exists(normal):
            rel = os.path.relpath(normal, self.mesa).replace(os.sep, '/')
            # Pide algo confirmado que la copia no trae: el resultado no sería fiel.
            if rel in self.confirmadas or rel in self.carpetas:
                self.fuera.append(normal)


@contextlib.contextmanager
def _sin_escritor(mesa: Path):
    """Sin credencial del árbitro en el proceso: ningún lease es posible. Las
    rutas de datos que un lanzador haya fijado apuntan a la mesa, no a la raíz."""
    nombres = (*_VARIABLES_ESCRITOR, 'ATLAS_DATA_DIR', 'ATLAS_CATALOGOS_DIR')
    guardadas = {k: os.environ[k] for k in nombres if k in os.environ}
    for k in _VARIABLES_ESCRITOR:
        os.environ.pop(k, None)
    os.environ['ATLAS_DATA_DIR'] = str(mesa)
    os.environ['ATLAS_CATALOGOS_DIR'] = str(mesa / 'catalogos_privados')
    try:
        yield
    finally:
        for k in nombres:
            os.environ.pop(k, None)
        os.environ.update(guardadas)


def previsualizar(raiz, conversacion: str, texto: str, *, actor: str, sesion: str) -> dict:
    """Turno B1 sin escritor. Devuelve la respuesta del operador, o
    ``{"estado": "REQUIERE_TURNO"}`` si necesita el canal con turno."""
    from atlas_core.b1_operador import (OperadorB1, es_cancelacion, es_confirmacion,
                                        es_confirmacion_discrepancia, NOMBRE_ESTADO)
    orden = _sin_contexto_revision(texto)
    from atlas_core.instantanea_b1 import (manifiesto_confirmado_local, carpeta_estado_confirmado,
                                           preparar_lectura_confirmada)
    inicio = time.monotonic()
    raiz = Path(os.path.abspath(raiz))
    if es_confirmacion(orden) or es_confirmacion_discrepancia(orden):
        return {'estado': 'REQUIERE_TURNO', 'motivo': 'CONFIRMACION'}
    if es_cancelacion(orden):
        propia = leer_propuesta(raiz, actor, sesion, conversacion)
        if propia is None:
            return {'estado': 'REQUIERE_TURNO', 'motivo': 'SIN_PROPUESTA_PROPIA'}
        descartar_propuesta(raiz, actor, sesion, conversacion)
        return {'estado': 'CANCELADA', 'mensaje': 'Operación pendiente descartada. No se modificó nada.',
                'vista_previa': {'origen': 'SIN_TURNO'}}
    _limpiar_vencidas(raiz)
    lectura = preparar_lectura_confirmada(raiz)
    _version, confirmados = manifiesto_confirmado_local(carpeta_estado_confirmado(raiz))
    mesas = carpeta_almacen(raiz) / '_mesas'
    mesas.mkdir(parents=True, exist_ok=True)
    contenedor = mesas / uuid.uuid4().hex[:16]
    # Misma posición relativa que la instantánea: conserva la empresa dueña.
    relativa = lectura['raiz'].relative_to(lectura['raiz'].parent.parent) if lectura['raiz'].name != 'atlas' \
        else Path('atlas')
    mesa = contenedor / relativa
    pila = contextlib.ExitStack()
    try:
        shutil.copytree(lectura['raiz'], mesa)
        pila.enter_context(_sin_escritor(mesa))
        actual = mesa / 'operacion' / 'actual'
        propia = leer_propuesta(raiz, actor, sesion, conversacion)
        # Conversación: la de este usuario y sesión, nunca la que haya en la raíz.
        conversaciones = _leer_json(actual / NOMBRE_ESTADO, {'schema_version': 1, 'conversaciones': {}})
        conversaciones.setdefault('conversaciones', {}).pop(conversacion, None)
        if propia:
            conversaciones['conversaciones'][conversacion] = propia['conversacion_estado']
        (actual / NOMBRE_ESTADO).write_text(json.dumps(conversaciones, ensure_ascii=False), encoding='utf-8')
        operador = OperadorB1(mesa, usuario=actor)
        registro = operador.capa._leer_registro()
        registro.setdefault('previews', {}).update((propia or {}).get('previews') or {})
        operador.capa._guardar_registro(registro)
        previos = set(registro['previews'])
        antes = _huellas(mesa)

        def sin_ejecucion(*_a, **_k):
            raise RequiereTurno('ejecución')
        operador.capa.ejecutar = sin_ejecucion
        vivas = [str(raiz)]
        from atlas_core.estado_confirmado import configuracion_publicacion
        configuracion = configuracion_publicacion() or {}
        vivas += [configuracion.get('raiz_trabajo'), configuracion.get('raiz_publicada')]
        vigilancia = _Vigilancia([v for v in vivas if v], mesa, set(confirmados))
        try:
            vigilancia.activa = True
            try:
                respuesta = operador.atender(conversacion, texto)
            finally:
                vigilancia.activa = False
        except RequiereTurno:
            return {'estado': 'REQUIERE_TURNO', 'motivo': 'EJECUCION'}
        except Exception as error:  # noqa: BLE001 -- sin vista previa fiel, decide el canal con turno
            motivo = 'FUERA_DE_VISTA_PREVIA' if vigilancia.fuera else 'ERROR_VISTA_PREVIA'
            return {'estado': 'REQUIERE_TURNO', 'motivo': motivo,
                    'detalle': (vigilancia.fuera[:3] or [f'{type(error).__name__}: {str(error)[:200]}'])}
        despues = _huellas(mesa)
        cambiados = sorted(r for r in set(antes) | set(despues)
                           if antes.get(r) != despues.get(r) and r not in _ESCRITURAS_PERMITIDAS)
        if cambiados or vigilancia.fuera:
            # Algo más que proponer, o datos fuera de la copia: no es una vista previa fiel.
            return {'estado': 'REQUIERE_TURNO', 'motivo': 'FUERA_DE_VISTA_PREVIA',
                    'detalle': (cambiados or vigilancia.fuera)[:3]}
        if respuesta.get('estado') in ('EJECUTADA', 'APLICADA', 'PREVIEW_RENOVADO'):
            return {'estado': 'REQUIERE_TURNO', 'motivo': 'EJECUCION'}
        entrada = (_leer_json(actual / NOMBRE_ESTADO, {}).get('conversaciones') or {}).get(conversacion)
        registro = operador.capa._leer_registro()
        tokens = _tokens(entrada)
        nuevos = {t: p for t, p in registro.get('previews', {}).items()
                  if (t not in previos or t in tokens) and t in tokens}
        _guardar_propuesta(raiz, actor, sesion, conversacion, entrada, nuevos, lectura['version'])
        return {**respuesta, 'vista_previa': {
            'origen': 'SIN_TURNO', 'version': lectura['version'], 'vigente': lectura['vigente'],
            'segundos': round(time.monotonic() - inicio, 3)}}
    finally:
        pila.close()
        shutil.rmtree(contenedor, ignore_errors=True)


def _sin_contexto_revision(texto: str) -> str:
    """P0 10/12 (493365): en una tarjeta de Revisión Desktop antepone
    «@revision:<id>» también al «sí»/«no». Confirmar o cancelar se decide
    sobre lo que la persona escribió; sin esto la confirmación de toda
    tarjeta descartaba su propia propuesta y respondía «nada pendiente»."""
    from atlas_core.b1_operador import separar_contexto_revision
    return separar_contexto_revision(texto)[1]


def _tokens(valor) -> set[str]:
    """Todo token de preview que la conversación referencia (individual o lote)."""
    encontrados: set[str] = set()
    if isinstance(valor, dict):
        for clave, v in valor.items():
            if clave in ('token', 'tokens') and isinstance(v, str) and re.fullmatch(r'[0-9a-f]{32}', v):
                encontrados.add(v)
            else:
                encontrados |= _tokens(v)
    elif isinstance(valor, list):
        for v in valor:
            if isinstance(v, str) and re.fullmatch(r'[0-9a-f]{32}', v):
                encontrados.add(v)
            else:
                encontrados |= _tokens(v)
    return encontrados


def revalidar_propuesta(operador, propia: dict) -> str | None:
    """Bajo turno y SIN escribir: ¿siguen vigentes los valores originales de
    cada preview de la propuesta? Devuelve el motivo si quedó obsoleta."""
    from atlas_core.acciones_operacionales import _huella
    capa = operador.capa
    for preview in (propia.get('previews') or {}).values():
        try:
            if datetime.fromisoformat(preview['expira_en']) <= capa._reloj():
                return 'la propuesta expiró'
            definicion = capa._definicion(preview['accion'])
            plan = capa._planificar(definicion, dict(preview['parametros']))
        except Exception:  # noqa: BLE001 -- entidad ya no planificable: también es un cambio
            return 'los datos cambiaron desde la vista previa'
        if _huella(plan.estado_base) != preview.get('huella_base'):
            return 'los datos cambiaron desde la vista previa'
    return None


def rechazo_obsoleta(motivo: str, accion=None) -> dict:
    return {'estado': 'PREVIEW_OBSOLETO', 'accion': accion, 'ejecutado': False,
            'mensaje': f'No se aplicó nada: {motivo}. Solicita una nueva vista previa.'}


def importar_propuesta(operador, conversacion: str, texto: str, *, sesion: str) -> dict | None:
    """Bajo turno: si el texto confirma, revalida la propuesta de este usuario
    y sesión y, sólo si sigue vigente, la lleva a la raíz de trabajo. Devuelve
    la propuesta (None si no había o el texto no confirma); con
    ``propia['obsoleta']`` no se importó nada ni se escribió en la raíz."""
    from atlas_core.acciones_operacionales import _bloqueo_acciones
    from atlas_core.almacenamiento_portable import bloqueo_sesion, escribir_json_atomico
    from atlas_core.b1_operador import es_confirmacion, es_confirmacion_discrepancia
    # El usuario es el de la sesión vigente (b1_operador_cli lo toma de la
    # puerta de identidad): otro usuario o sesión no encuentra la propuesta.
    actor = operador.usuario
    propia = leer_propuesta(operador.raiz, actor, sesion, conversacion)
    if propia is None:
        return None
    orden = _sin_contexto_revision(texto)
    if not (es_confirmacion(orden) or es_confirmacion_discrepancia(orden)):
        # Una instrucción nueva reemplaza la propuesta, como reemplazaba el pendiente.
        descartar_propuesta(operador.raiz, actor, sesion, conversacion)
        return None
    motivo = revalidar_propuesta(operador, propia)
    if motivo:
        descartar_propuesta(operador.raiz, actor, sesion, conversacion)
        return {**propia, 'obsoleta': motivo}
    with bloqueo_sesion(operador._actual, 'b1_operador_conversaciones'):
        estado = operador._leer()
        estado.setdefault('conversaciones', {})[conversacion] = propia['conversacion_estado']
        escribir_json_atomico(operador._ruta, estado)
    with _bloqueo_acciones(operador.capa._ctx.actual):
        registro = operador.capa._leer_registro()
        for token, preview in (propia.get('previews') or {}).items():
            if token not in registro.get('previews', {}):  # nunca pisa un token existente
                registro.setdefault('previews', {})[token] = preview
        operador.capa._guardar_registro(registro)
        propia['_tokens_antes'] = sorted(registro.get('previews', {}))
    return propia


def cerrar_importada(operador, conversacion: str, propia: dict, respuesta: dict, *, sesion: str) -> dict:
    """Tras la confirmación: consume la propuesta. Si los datos cambiaron, no
    se ofrece otra propuesta bajo turno: se rechaza y se pide una nueva."""
    from atlas_core.acciones_operacionales import _bloqueo_acciones
    from atlas_core.almacenamiento_portable import bloqueo_sesion
    descartar_propuesta(operador.raiz, operador.usuario, sesion, conversacion)
    if respuesta.get('estado') != 'PREVIEW_RENOVADO':
        return respuesta
    with bloqueo_sesion(operador._actual, 'b1_operador_conversaciones'):
        estado = operador._leer()
        operador._fijar_pendiente(estado, conversacion, None)
    importados = set((propia.get('previews') or {}))
    antes = set(propia.get('_tokens_antes') or [])
    with _bloqueo_acciones(operador.capa._ctx.actual):
        registro = operador.capa._leer_registro()
        for token in list(registro.get('previews', {})):
            # La propuesta importada y la que la confirmación haya renovado.
            if token in importados or token not in antes:
                registro['previews'].pop(token, None)
        operador.capa._guardar_registro(registro)
    motivo = 'la propuesta expiró' if 'expir' in str(respuesta.get('mensaje', '')).lower() else \
        'los datos cambiaron desde la vista previa'
    return rechazo_obsoleta(motivo, respuesta.get('accion'))
