"""Escrituras manuales de Desktop bajo exclusividad explícita.

No recibe envíos Mobile ni inicia PULL. Las raíces locales no comparten
archivos; Drive/UNC requieren lease global o política de equipo único.
"""
from __future__ import annotations
import contextlib
import csv
import io
import json
import os
import runpy
import shutil
import subprocess
import sys
import uuid
import tempfile
import time
import re
import hashlib
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from atlas_core.almacenamiento_portable import bloqueo_sesion, leer_estado_operacion
from atlas_core.escritor_operativo import lease_desde_entorno
from atlas_core.medicion_etapas import en_etapa

RAIZ_CODIGO = Path(__file__).resolve().parent.parent
ESCRITORES = frozenset({
    'b1_operador_cli.py',
    'aplicar_decision_pendiente.py', 'aplicar_decisiones_multiples.py',
    'forzar_correccion_destino.py', 'previsualizar_registro_obra.py',
    'acciones_operacionales_cli.py', 'eventos_operacionales_cli.py',
    'confirmar_incidencias_operacionales.py', 'proponer_incidencias_operacionales.py',
    'asociar_evidencia_mobile.py', 'resolver_envio_mobile.py', 'revision_mobile_cli.py',
    'gestionar_catalogos.py', 'reconciliar_estado_derivado.py',
    'retomar_entradas_desktop.py', 'generar_reporte_viajes.py', 'resumen_procesamiento_desktop.py',
    'registrar_licencia_chofer.py', 'confirmar_licencia_chofer.py', 'clasificar_anverso_licencia.py',
    'registrar_expediente_digital.py', 'resolver_documento_expediente.py',
    'corregir_fechas_documento.py',
})
RUNTIME_RAPIDOCR_MANUAL = Path(os.environ.get('LOCALAPPDATA', '')) / 'Atlas' / 'runtime' / 'rapidocr' / 'Scripts' / 'python.exe'
_auditoria = ContextVar('desktop_escrituras', default=None)
_worker_ocr = ContextVar('desktop_worker_ocr', default=None)
_cierre_worker_ocr = ContextVar('desktop_cierre_worker_ocr', default=None)
# Escritor global que la sesión ya tiene: el árbitro Cloud no es reentrante,
# así que una acción ejecutada dentro de la sesión (B1 por el canal Desktop)
# debe usar este mismo lease en vez de pedir otro (que respondería 409).
_escritor_sesion = ContextVar('desktop_escritor_sesion', default=None)
_sesion_actual = ContextVar('desktop_sesion_actual', default=None)


def escritor_de_sesion():
    """Escritor global vigente de la sesión Desktop en curso, o None."""
    escritor = _escritor_sesion.get()
    return escritor if escritor is not None and escritor.vigente else None

@contextlib.contextmanager
def permiso_cierre_worker_ocr(pid):
    """Permiso temporal para terminar el árbol del worker OCR, nunca otro PID."""
    token = _cierre_worker_ocr.set(str(pid) if _worker_ocr.get() else None)
    try: yield
    finally: _cierre_worker_ocr.reset(token)

def _comando_exacto(args, esperado):
    """Windows audita la línea serializada y executable=None; POSIX, argv."""
    ejecutable, comando = args[:2]
    esperado = list(map(str,esperado))
    if ejecutable is not None and str(ejecutable) != esperado[0]: return False
    if isinstance(comando,str): return comando == subprocess.list2cmdline(esperado)
    return isinstance(comando,(list,tuple)) and list(map(str,comando)) == esperado

def _es_worker_ocr_permitido(args):
    permitido = _worker_ocr.get()
    if permitido and _comando_exacto(args, permitido): return True
    return _es_cierre_worker_ocr(args)

def _es_cierre_worker_ocr(args):
    pid = _cierre_worker_ocr.get()
    return bool(pid and _comando_exacto(args,['taskkill','/PID',pid,'/T','/F']))
def _auditar(evento, args):
    sesion_actual = _auditoria.get()
    if sesion_actual is None: return
    raices, vigente = sesion_actual
    destinos = []
    if evento == 'open':
        ruta, modo, flags = args
        if not ((modo and any(c in modo for c in 'wax+')) or (flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))): return
        destinos = [ruta]
    elif evento in {'os.mkdir','os.remove','os.rmdir','os.chmod','os.utime','os.truncate'}: destinos = [args[0]]
    elif evento in {'os.rename','os.link','os.symlink'}: destinos = args[:2]
    elif evento == 'subprocess.Popen' and _es_worker_ocr_permitido(args):
        if not vigente() and not _es_cierre_worker_ocr(args):
            raise PermissionError('Escritor global perdido: worker OCR detenido.')
        return
    elif evento in {'subprocess.Popen','os.system','os.startfile','os.exec','os.posix_spawn'}:
        raise PermissionError('Desktop no permite procesos operacionales ajenos al Motor.')
    else: return
    if not vigente(): raise PermissionError('Escritor global perdido: escritura detenida.')
    for destino in destinos:
        if isinstance(destino,int): continue  # Handle abierto por el propio Motor.
        real = Path(os.fsdecode(destino)).resolve()
        if not any(real.is_relative_to(r) for r in raices):
            raise PermissionError('Destino fuera de la raíz operacional y temporales aprobados: '+str(real))
sys.addaudithook(_auditar)

def compartida(raiz):
    texto = str(raiz).replace('/', '\\').lower()
    if texto.startswith('\\\\') or (len(texto) > 1 and texto[1] == ':' and texto[0] != 'c') or 'onedrive' in texto or 'google drive' in texto:
        return True
    # P0.3.1/P0.6: la raíz de trabajo local está en C:, pero su contenido es
    # el compartido de la empresa: se escribe sólo bajo lease y custodia.
    from atlas_core.raiz_publicada import es_raiz_de_trabajo
    return es_raiz_de_trabajo(raiz)

# Un turno manual que coincide con otro escritor no falla de inmediato:
# espera, acotado, SÓLO mientras el escritor esté ocupado (turno local o
# Cloud ESCRITOR_OCUPADO). Cloud caído o credencial inválida no se
# reintentan. Nunca se escribe sin lease.
#
# P0 coexistencia: un ciclo PULL con envíos retiene el turno minutos (OCR,
# reporte, reconciliación; 8,6 min medidos en CASA) y los ciclos se
# encadenan. Esperar más no basta: la sesión REGISTRA una solicitud de turno
# (exclusion_local.SolicitudTurno) y PULL la atiende en su próximo punto
# seguro, después de terminar y confirmar el envío en curso, y no inicia
# otro ciclo mientras exista. Por eso, si el dueño es PULL, la espera cubre
# como máximo un envío en curso; si es otro proceso, se mantiene la cota
# anterior. Ninguna espera es indefinida.
ESPERA_ESCRITOR_OCUPADO_SEGUNDOS = 150
ESPERA_CESION_PULL_SEGUNDOS = 600
INTERVALO_ESCRITOR_OCUPADO_SEGUNDOS = 5
INTERVALO_TURNO_LOCAL_SEGUNDOS = 1
_dormir = time.sleep
_reloj = time.monotonic

def _dueno_es_pull(raiz):
    from atlas_core.exclusion_local import dueno_turno
    dueno = dueno_turno(raiz) if raiz is not None else None
    return bool(dueno) and 'sincronizar_mobile_cloud' in str(dueno.get('proceso', ''))

@en_etapa('espera_turno')
def _adquirir_con_espera(escritor, raiz=None):
    from atlas_core.exclusion_local import CODIGO_OCUPADO, SolicitudTurno
    inicio = _reloj()
    solicitud = SolicitudTurno(raiz) if raiz is not None else None
    try:
        while not escritor.adquirir():
            if not getattr(escritor, 'ocupado', False): return False
            local = getattr(escritor, 'motivo', '') == CODIGO_OCUPADO
            if local and solicitud is not None:
                solicitud.registrar()  # idempotente; reintenta si otro operador la tenía
            cota = ESPERA_CESION_PULL_SEGUNDOS if local and _dueno_es_pull(raiz) else ESPERA_ESCRITOR_OCUPADO_SEGUNDOS
            if _reloj() - inicio >= cota: return False
            _dormir(INTERVALO_TURNO_LOCAL_SEGUNDOS if local else INTERVALO_ESCRITOR_OCUPADO_SEGUNDOS)
        return True
    finally:
        if solicitud is not None:
            solicitud.retirar()

@contextlib.contextmanager
def sesion(raiz, *, fabrica=lease_desde_entorno, reutilizar=False):
    raiz = Path(raiz).resolve()
    actual = _sesion_actual.get()
    if actual is not None and reutilizar:
        raiz_actual, comprobar_actual = actual
        if raiz != raiz_actual:
            raise PermissionError('La raíz no coincide con la sesión Desktop activa.')
        comprobar_actual()
        yield comprobar_actual
        return
    with contextlib.ExitStack() as stack:
        escritor = None
        from atlas_core.exclusividad_equipo import politica_equipo_unico, EscritorEquipoUnico, recuperar_bloqueos_huerfanos
        politica = politica_equipo_unico(raiz)
        if politica:
            escritor = EscritorEquipoUnico(raiz)
        elif compartida(raiz):
            escritor = fabrica()
            if escritor is None:
                raise PermissionError('Modo compartido sin lease: configure una política autorizada de equipo único o la credencial legítima del árbitro Cloud.')
            # Protocolo 2: la copia local se alinea con la marca Cloud antes de escribir.
            if hasattr(escritor, 'vincular_raiz'): escritor.vincular_raiz(raiz)
        if escritor is not None:
            stack.enter_context(escritor)
            if not _adquirir_con_espera(escritor, raiz):
                motivo = getattr(escritor, 'motivo', '')
                if motivo == 'PRIORIDAD_OTRO_EQUIPO':
                    raise PermissionError('Otro computador Atlas es el escritor activo. Este equipo podrá escribir cuando el otro lleve 10 minutos sin actividad. No se inició ninguna escritura.')
                if motivo == 'ESTADO_NO_VERIFICADO':
                    raise PermissionError('Los datos de este equipo aún no coinciden con el último estado confirmado (Google Drive sincronizando). No se inició ninguna escritura; reintente en unos minutos.')
                if getattr(escritor, 'ocupado', False):
                    raise PermissionError('Escritor ocupado por otro proceso Atlas (p. ej. PULL procesando envíos) tras la espera acotada. No se inició ninguna escritura; reintente.')
                raise PermissionError('Escritor ocupado o exclusividad no verificable. No se inició ninguna escritura.')
            # Mutex local o lease Cloud: con exclusividad vigente, un lock de
            # este PC cuyo PID terminó es huérfano (caída a mitad de ingreso).
            recuperar_bloqueos_huerfanos(raiz, escritor=escritor)
        def comprobar():
            if escritor is not None and (not escritor.vigente or not escritor.renovar()):
                raise PermissionError('Se perdió la exclusividad del escritor; operación detenida.')
        comprobar()
        # El lease se adquiere ANTES de crear incluso el lock local en Drive.
        stack.enter_context(bloqueo_sesion(raiz/'operacion'/'actual', 'desktop_manual'))
        raices = [raiz, Path(tempfile.gettempdir()).resolve()]
        # Cache derivado local: siempre se contrasta con las huellas de Drive.
        # Se permite sólo este directorio, sin ampliar el permiso a AppData.
        from atlas_core.aislamiento_empresas import EMPRESA_MBT, base_local, empresa_proceso
        cache = (base_local() if empresa_proceso() != EMPRESA_MBT or os.environ.get('LOCALAPPDATA')
                 else Path(tempfile.gettempdir())/'Atlas')/'cache'
        cache.mkdir(parents=True, exist_ok=True)
        raices.append(cache.resolve())
        if os.environ.get('EASYOCR_MODULE_PATH'): raices.append(Path(os.environ['EASYOCR_MODULE_PATH']).resolve())
        token = _auditoria.set((raices, lambda: escritor is None or escritor.vigente))
        token_escritor = _escritor_sesion.set(escritor)
        token_sesion = _sesion_actual.set((raiz, comprobar))
        try: yield comprobar
        finally:
            _sesion_actual.reset(token_sesion)
            _escritor_sesion.reset(token_escritor)
            _auditoria.reset(token)

@en_etapa('aplicacion')
def ejecutar_script(argumentos, entrada=None):
    script = Path(argumentos[0])
    if script.name not in ESCRITORES or (script.is_absolute() and script.parent.resolve() != RAIZ_CODIGO):
        raise PermissionError('Acción Desktop no admitida.')
    return _cli([script.name, *argumentos[1:]], entrada)

class _SalidaCLI(io.StringIO):
    """Captura la respuesta interna y entrega el progreso sin esperar al CLI."""

    def __init__(self, stderr):
        super().__init__()
        self._stderr = stderr
        self._pendiente = ''

    def _linea(self, linea):
        if re.fullmatch(r'\[\d+/\d+\]\s+[^\r\n]+', linea.rstrip('\r\n')):
            self._stderr.write(linea if linea.endswith('\n') else linea + '\n')
            self._stderr.flush()
        else:
            super().write(linea)

    def write(self, texto):
        self._pendiente += texto
        while '\n' in self._pendiente:
            linea, self._pendiente = self._pendiente.split('\n', 1)
            self._linea(linea + '\n')
        return len(texto)

    def finalizar(self):
        if self._pendiente:
            self._linea(self._pendiente)
            self._pendiente = ''


def _cli(argumentos, entrada=None):
    anteriores = sys.argv
    stdin_anterior = sys.stdin
    salida = _SalidaCLI(sys.stderr)
    try:
        sys.argv = [str(RAIZ_CODIGO/argumentos[0]), *map(str, argumentos[1:])]
        if entrada is not None: sys.stdin = io.StringIO(entrada)
        with contextlib.redirect_stdout(salida):
            try:
                runpy.run_path(sys.argv[0], run_name='__main__')
            except SystemExit as e:
                if e.code not in (None, 0): raise RuntimeError('Motor terminó con error: '+str(e.code)) from e
    finally:
        try:
            salida.finalizar()
        finally:
            sys.argv = anteriores
            sys.stdin = stdin_anterior
    return salida.getvalue()

def _reporte_focal_verificable(raiz, dataset, estado_previo):
    """Sólo reutiliza un reporte nuevo, completo y ligado al dataset actual."""
    estado = leer_estado_operacion(raiz=raiz) or {}
    rel = estado.get('reporte_vigente')
    if not rel or rel == (estado_previo or {}).get('reporte_vigente'):
        return None
    if estado.get('origen') != 'RECONCILIACION_ESTADO_DERIVADO':
        return None
    try:
        vigente = (raiz / rel).resolve()
        if not vigente.is_relative_to((raiz / 'reportes').resolve()): return None
        digest = hashlib.sha256(dataset.read_bytes()).hexdigest()
        manifiesto = json.loads((vigente / 'manifest_reporte_viajes.json').read_text(encoding='utf-8'))
        requeridos = {'viajes.csv', 'documentos_sin_transporte.csv', 'clientes_no_reconocidos.csv', 'resumen_viajes.md'}
        if estado.get('dataset_sha256') != digest or manifiesto.get('origen', {}).get('sha256') != digest:
            return None
        if not requeridos.issubset(set(manifiesto.get('salidas', []))): return None
        if any(not (vigente / nombre).is_file() or not (vigente / nombre).stat().st_size for nombre in requeridos): return None
        with (vigente / 'viajes.csv').open(encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f, delimiter=';')
            if not reader.fieldnames or 'numero_transporte' not in reader.fieldnames: return None
            if sum(1 for _ in reader) != manifiesto['totales']['viajes']: return None
        return vigente
    except (OSError, ValueError, TypeError, KeyError, csv.Error):
        return None


def ingresar(raiz, archivos, comprobar):
    raiz = Path(raiz).resolve()
    originales = [Path(p).resolve(strict=True) for p in archivos]
    if not originales or any(not p.is_file() or p.suffix.lower() not in {'.png','.jpg','.jpeg','.pdf'} for p in originales):
        raise ValueError('Seleccione guías JPG, PNG o PDF válidas.')
    nombres = [p.name.casefold() for p in originales]
    if len(set(nombres)) != len(nombres):
        raise ValueError('Hay archivos con el mismo nombre en el lote; no se sobrescribió ninguno.')
    from atlas_core.fuente_catalogos import validar_fuente_catalogos
    catalogos = raiz/'catalogos_privados'
    validar_fuente_catalogos(catalogos)
    comprobar()
    dataset = raiz/'operacion'/'actual'/'analisis_completo_guias.csv'
    csv.field_size_limit(2147483647)
    existentes = []
    if dataset.is_file():
        with dataset.open(encoding='utf-8-sig',newline='') as f: vigentes=list(csv.DictReader(f,delimiter=';'))
        # P0 16/12/2026 (caso 493749): el nombre <guía>.jpg ya no basta para
        # omitir una foto -- sólo se omite si sus BYTES ya fueron evaluados
        # para un documento registrado. Una foto distinta de una guía ya
        # registrada se procesa como nueva evidencia de ese documento
        # (relectura en procesamiento_masivo), nunca como una guía nueva.
        from atlas_core.procesamiento_masivo import RELECTURA_REGLAS_VERSION
        from atlas_core.reproceso_evidencia import huellas_evidencia_conocidas
        huellas = huellas_evidencia_conocidas(raiz, version_reglas=RELECTURA_REGLAS_VERSION)
        por_archivo = {r.get('archivo','').strip(): r for r in vigentes}
        por_guia = {}
        for r in vigentes: por_guia.setdefault(r.get('numero_guia','').strip(), []).append(r)
        nuevos=[]
        for p in originales:
            sha = hashlib.sha256(p.read_bytes()).hexdigest()
            canonico = huellas.get(sha, '')
            if not canonico and re.fullmatch(r'\d{3,12}',p.stem) and len(por_guia.get(p.stem, [])) == 1:
                from atlas_core.evidencia_documental import resolver_ruta_evidencia
                vigente = resolver_ruta_evidencia(raiz, por_guia[p.stem][0].get('archivo',''))
                if vigente.ruta is not None and hashlib.sha256(vigente.ruta.read_bytes()).hexdigest() == sha:
                    canonico = por_guia[p.stem][0].get('archivo','')
            r = por_archivo.get(canonico)
            if r is not None:
                existentes.append({'archivo':p.name,'numero_guia':r.get('numero_guia','').strip(),'numero_transporte':r.get('numero_transporte',''),
                                   'encontrado':True,'ya_existia':True,'foto_identica':True,'archivo_canonico':canonico})
            else: nuevos.append(p)
        originales=nuevos
    if not originales:
        estado=leer_estado_operacion(raiz=raiz) or {}
        return {'ok':True,'cantidad':0,'existentes':existentes,'resumen':existentes,'carpetaReportes':str(raiz/estado.get('reporte_vigente',''))}
    marca = datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
    entrada = raiz/'operacion'/'entradas'/marca
    entrada.mkdir(parents=True, exist_ok=False)
    for p in originales:
        comprobar()
        with p.open('rb') as fuente, (entrada/p.name).open('xb') as destino:
            shutil.copyfileobj(fuente, destino)
    snapshot = entrada/'_snapshot_antes.json'
    _cli(['resumen_procesamiento_desktop.py','snapshot','--csv-masivo',dataset,'--salida',snapshot])
    comprobar()
    estado_previo = leer_estado_operacion(raiz=raiz) or {}
    _cli(['analizar_guias_masivo.py',entrada,'--salida',dataset,'--catalogos',catalogos,'--reconciliar-focal','--sin-telemetria'])
    comprobar()
    from atlas_core.publicacion_reportes import ruta_reporte_automatico
    reporte = _reporte_focal_verificable(raiz, dataset, estado_previo)
    if reporte is None:
        reporte = ruta_reporte_automatico(raiz, 'reporte_desktop_'+marca)
        _cli(['generar_reporte_viajes.py',dataset,reporte,'--catalogos',catalogos])
    else:
        from atlas_core.acciones_operacionales import exigir_publicacion_documental_completa
        from atlas_core.almacenamiento_portable import escribir_estado_operacion
        exigir_publicacion_documental_completa(raiz)
        decisiones = raiz/'operacion'/'actual'/'decisiones_pendientes.json'
        try:
            escribir_estado_operacion(reporte_vigente=reporte, dataset_operacional=dataset,
                                      decisiones_pendientes=decisiones if decisiones.is_file() else None,
                                      dataset_sha256=hashlib.sha256(dataset.read_bytes()).hexdigest(), raiz=raiz)
        except OSError:
            # Igual que el CLI generador: el estado focal ya publicado sigue vigente.
            pass
    estado = leer_estado_operacion(raiz=raiz) or {}
    vigente = raiz/estado.get('reporte_vigente','')
    if not (vigente/'viajes.csv').is_file():
        raise RuntimeError('Motor no publicó un reporte vigente; no se declara ingreso completo.')
    args = ['resumen_procesamiento_desktop.py','resumen','--csv-masivo',dataset,'--reporte',vigente,'--snapshot',snapshot]
    for p in originales: args += ['--archivo',p.name]
    resumen = json.loads(_cli(args))
    with dataset.open(encoding='utf-8-sig',newline='') as f:
        filas = list(csv.DictReader(f,delimiter=';'))
    errores = [f.get('error','Error de procesamiento') for f in filas if any(f.get('archivo','') == p.name or f.get('archivo','').startswith(p.name+'::') for p in originales) and f.get('estado_procesamiento') == 'ERROR']
    if errores: raise RuntimeError('Guía guardada para revisión técnica, sin éxito de procesamiento: '+'; '.join(errores))
    return {'ok':True,'cantidad':len(originales),'resumen':resumen+existentes,'existentes':existentes,'carpetaReportes':str(vigente),'lote':marca,
            'reprocesos':_reprocesos_del_lote(raiz, marca)}


def _reprocesos_del_lote(raiz, marca):
    """Fotos de este lote evaluadas como nueva evidencia de una guía ya
    registrada (relecturas): resultado, campos corregidos y contradicciones
    enviadas a Revisión. Sólo lee el registro de relecturas."""
    from atlas_core.evidencia_documental import leer_registro_relecturas
    salida = []
    for archivo, documento in leer_registro_relecturas(raiz)['documentos'].items():
        for entrada in documento.get('historial') or []:
            if entrada.get('lote') != marca: continue
            salida.append({'archivo': str((entrada.get('evidencia_foto') or {}).get('nombre') or archivo),
                           'documento': archivo, 'numero_guia': entrada.get('numero_guia',''),
                           'resultado': entrada.get('resultado'), 'motivo': entrada.get('motivo',''),
                           'campos_corregidos': sorted((entrada.get('cambios') or {}).keys()),
                           'contradicciones': entrada.get('contradicciones') or {}})
    return salida

def _vista_previa(solicitud):
    """P0 07/12: vista previa B1 SIN turno ni lease (vista_previa_b1). Sólo
    b1_operador_cli.py con --vista-previa-confirmada, sobre la raíz que
    Desktop muestra; las escrituras del proceso quedan auditadas y limitadas
    al caché local de la empresa (lectura confirmada, mesa y propuestas) y
    a los temporales. Nada se escribe en la raíz publicada ni en la de trabajo."""
    argumentos = list(solicitud.get('argumentos') or [])
    if not argumentos or Path(argumentos[0]).name != 'b1_operador_cli.py' \
            or '--vista-previa-confirmada' not in argumentos or '--sesion' not in argumentos:
        raise PermissionError('Acción Desktop no admitida.')
    raiz = Path(solicitud['raiz']).resolve(strict=True)
    from atlas_core.aislamiento_empresas import base_local, empresa_de_raiz, exigir_raiz_de_proceso
    exigir_raiz_de_proceso(raiz)
    cache = base_local(empresa_de_raiz(raiz)) / 'cache'
    cache.mkdir(parents=True, exist_ok=True)
    raices = [cache.resolve(), Path(tempfile.gettempdir()).resolve()]
    token = _auditoria.set((raices, lambda: True))
    try:
        return {'ok': True, 'salida': ejecutar_script(argumentos)}
    finally:
        _auditoria.reset(token)


def ejecutar(solicitud):
    if solicitud.get('accion') == 'vista_previa':
        return _vista_previa(solicitud)
    if solicitud.get('accion') == 'ingresar':
        return _ingresar_medido(solicitud)
    if solicitud.get('accion') != 'script':
        return _ejecutar_en_vista(solicitud)
    # P0 07/12: una operación con turno (p. ej. confirmar B1) declara cuánto
    # fue espera del turno, aplicación, informe, custodia Cloud y liberación
    # (medicion_etapas: sólo mide). El resumen sale cuando el turno ya se
    # cerró, así que incluye la confirmación Cloud y la liberación.
    from atlas_core.medicion_etapas import medir
    with medir() as medicion:
        resultado = _ejecutar_en_vista(solicitud)
    if isinstance(resultado, dict):
        resultado = {**resultado, 'tiempos': medicion.resumen()}
    return resultado


def _ingresar_medido(solicitud):
    """P0 14/12 (493609, 278 s): el ingreso manual declara cuánto fue
    inicialización y lectura OCR, imagen, extracción documental,
    revalidación/reconciliación, geocodificación y rutas, informe y
    persistencia/custodia (medicion_etapas: sólo mide). La línea local se
    escribe ya fuera de la sesión (el gancho de auditoría no admite
    %LOCALAPPDATA% durante la escritura) y nunca altera el resultado."""
    from atlas_core.medicion_etapas import medir
    inicio = datetime.now().astimezone()
    resultado, error = None, None
    try:
        with medir() as medicion:
            resultado = _ejecutar_en_vista(solicitud)
    except BaseException as exc:
        error = type(exc).__name__
        raise
    finally:
        _registrar_tiempos_ingreso(inicio, solicitud, medicion.resumen(), error, resultado)
    if isinstance(resultado, dict):
        resultado = {**resultado, 'tiempos': medicion.resumen()}
    return resultado


def _ruta_tiempos_ingreso():
    base = os.environ.get('ATLAS_DIAGNOSTICO_DIR')
    if base: return Path(base)/'ingreso_tiempos.jsonl'
    local = os.environ.get('LOCALAPPDATA')
    return (Path(local) if local else Path.home()/'AppData'/'Local')/'Atlas'/'diagnostico'/'ingreso_tiempos.jsonl'


def _registrar_tiempos_ingreso(inicio, solicitud, tiempos, error, resultado):
    try:
        ruta = _ruta_tiempos_ingreso()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        linea = {'registrado_en': inicio.isoformat(timespec='seconds'),
                 'archivos': [Path(str(a)).name for a in solicitud.get('archivos') or []],
                 'cantidad': resultado.get('cantidad') if isinstance(resultado, dict) else None,
                 'error': error, 'tiempos': tiempos}
        with ruta.open('a', encoding='utf-8') as f:
            f.write(json.dumps(linea, ensure_ascii=False)+'\n')
    except Exception:
        pass


def _ejecutar_en_vista(solicitud):
    # P0.6: Desktop entrega la raíz que muestra (la publicada, sólo datos
    # confirmados); el Motor opera bajo lease en la raíz de trabajo y la
    # respuesta vuelve a nombrar la publicada.
    from atlas_core.raiz_publicada import operativa
    vista = Path(solicitud['raiz']).resolve(strict=True)
    raiz = Path(operativa(vista)).resolve(strict=True)
    if raiz != vista:
        solicitud = {**solicitud, 'raiz': str(raiz),
                     'argumentos': [operativa(a) if isinstance(a, str) else a for a in solicitud.get('argumentos') or []]}
        return _hacia_vista(_ejecutar(solicitud), raiz, vista)
    return _ejecutar(solicitud)


def _hacia_vista(resultado, raiz, vista):
    if isinstance(resultado, dict) and isinstance(resultado.get('carpetaReportes'), str):
        ruta = Path(resultado['carpetaReportes'])
        try:
            resultado = {**resultado, 'carpetaReportes': str(vista / ruta.resolve().relative_to(raiz))}
        except ValueError:
            pass
    return resultado


def _ejecutar(solicitud):
    raiz = Path(solicitud['raiz']).resolve(strict=True)
    from atlas_core.aislamiento_empresas import exigir_raiz_de_proceso
    exigir_raiz_de_proceso(raiz)
    os.environ['ATLAS_DATA_DIR'] = str(raiz)
    os.environ['ATLAS_CATALOGOS_DIR'] = str(raiz/'catalogos_privados')
    accion = solicitud.get('accion')
    if accion not in {'ingresar','script'}: raise ValueError('Acción Desktop inválida.')
    if accion == 'script' and Path(solicitud['argumentos'][0]).name not in ESCRITORES:
        raise PermissionError('Acción Desktop no admitida.')
    # El proveedor se decide dentro de esta invocación, no en el entorno de
    # usuario: RapidOCR queda limitado al ingreso manual. PULL arranca en
    # otro proceso y conserva su propio lanzador/configuración.
    proveedor_anterior = os.environ.get('ATLAS_OCR_PROVIDER')
    python_rapidocr_anterior = os.environ.get('ATLAS_RAPIDOCR_PYTHON')
    registro_documental = accion == 'script' and Path(solicitud['argumentos'][0]).name == 'registrar_expediente_digital.py'
    if accion == 'ingresar':
        os.environ['ATLAS_OCR_PROVIDER'] = 'rapidocr'
        os.environ['ATLAS_RAPIDOCR_PYTHON'] = str(RUNTIME_RAPIDOCR_MANUAL)
    elif registro_documental and os.environ.get('ATLAS_OCR_PROVIDER') == 'rapidocr':
        os.environ.setdefault('ATLAS_RAPIDOCR_PYTHON', str(RUNTIME_RAPIDOCR_MANUAL))
    else:
        os.environ.setdefault('ATLAS_OCR_PROVIDER','easyocr')
    # Solo ingreso y registro documental pueden lanzar el worker RapidOCR exacto.
    # Los demas scripts y cualquier otro proceso siguen bloqueados.
    permiso = None
    if (accion == 'ingresar' or registro_documental) and os.environ.get('ATLAS_OCR_PROVIDER') == 'rapidocr':
        python = Path(os.environ.get('ATLAS_RAPIDOCR_PYTHON') or sys.executable).resolve()
        if python.name.lower() not in {'python.exe', 'python', 'python3'} or not python.is_file():
            raise PermissionError('El runtime OCR manual debe ser un intérprete Python existente.')
        permiso = (python, (RAIZ_CODIGO/'atlas_core'/'rapidocr_worker.py').resolve())
    token = _worker_ocr.set(permiso)
    anterior_manual = os.environ.get('ATLAS_OCR_MANUAL')
    os.environ['ATLAS_OCR_MANUAL'] = '1' if accion == 'ingresar' else '0'
    try:
        with sesion(raiz) as comprobar:
            if accion == 'ingresar':
                # P0 14/12: una misma imagen no se vuelve a leer con OCR dentro del ingreso.
                from atlas_core.ocr_provider import reutilizar_resultados_ocr
                with reutilizar_resultados_ocr():
                    return ingresar(raiz, solicitud.get('archivos',[]), comprobar)
            comprobar()
            return {'ok':True,'salida':ejecutar_script(solicitud['argumentos'],solicitud.get('entrada'))}
    finally:
        _worker_ocr.reset(token)
        if anterior_manual is None: os.environ.pop('ATLAS_OCR_MANUAL',None)
        else: os.environ['ATLAS_OCR_MANUAL'] = anterior_manual
        if proveedor_anterior is None: os.environ.pop('ATLAS_OCR_PROVIDER', None)
        else: os.environ['ATLAS_OCR_PROVIDER'] = proveedor_anterior
        if python_rapidocr_anterior is None: os.environ.pop('ATLAS_RAPIDOCR_PYTHON', None)
        else: os.environ['ATLAS_RAPIDOCR_PYTHON'] = python_rapidocr_anterior
