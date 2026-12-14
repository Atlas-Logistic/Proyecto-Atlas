"""Mide un ingreso manual real (desktop_operacion 'ingresar') en una raíz aislada.

Uso (desde cualquier carpeta):
  python medir.py <motor> <preparado> <salida_dir> <etiqueta> [--perfil] [--canal] <imagen> [<imagen> ...]

--canal usa desktop_operacion.ejecutar (canal completo: devuelve 'tiempos' por
etapa y anota ingreso_tiempos.jsonl en <preparado>/local/Atlas/diagnostico).

<preparado> es la carpeta creada por preparar.py (raiz/ y local/). Corre el
mismo camino que Desktop (ingresar -> analizador con RapidOCR manual ->
reconciliación focal -> resumen) con LOCALAPPDATA apuntando a <preparado>/local
y sin credenciales Cloud: la raíz bajo C:/Atlas/pruebas no es compartida, así
que la sesión no pide lease. Mide por etapas (tiempo exclusivo) envolviendo
funciones del Motor y, con --perfil, guarda además un cProfile.
"""
import cProfile
import functools
import io
import json
import os
import pstats
import sys
import threading
import time
from pathlib import Path

args = [a for a in sys.argv[1:] if a not in ('--perfil', '--canal')]
PERFIL = '--perfil' in sys.argv
CANAL = '--canal' in sys.argv
MOTOR, PREPARADO, SALIDA = (Path(a).resolve() for a in args[:3])
ETIQUETA = args[3]
IMAGENES = [str(Path(a).resolve()) for a in args[4:]]
RAIZ = PREPARADO / 'raiz'
if not str(RAIZ).lower().startswith('c:\\atlas\\pruebas\\'):
    raise SystemExit('Raíz fuera de C:/Atlas/pruebas.')

for variable in list(os.environ):
    if variable.startswith('ATLAS_CLOUD') or variable in ('ATLAS_DATA_DIR', 'ATLAS_CATALOGOS_DIR'):
        os.environ.pop(variable)
os.environ['LOCALAPPDATA'] = str(PREPARADO / 'local')
os.environ['ATLAS_DATA_DIR'] = str(RAIZ)  # antes de importar atlas_core (puerta e identidad)
os.environ['ATLAS_CATALOGOS_DIR'] = str(RAIZ / 'catalogos_privados')
os.environ['ATLAS_IA_B1_OPERACIONAL'] = os.environ.get('ATLAS_IA_B1_OPERACIONAL', '0')
sys.path.insert(0, str(MOTOR))
os.chdir(MOTOR)

T0 = time.perf_counter()
import atlas_core.desktop_operacion as desktop_operacion  # noqa: E402
T_IMPORT = time.perf_counter() - T0

# ---- medición exclusiva por etapas (pila por hilo) -------------------------
_local = threading.local()
EXCL: dict[str, float] = {}
INCL: dict[str, float] = {}
VECES: dict[str, int] = {}


def envolver(objeto, nombre, etiqueta):
    original = getattr(objeto, nombre, None)
    if original is None or getattr(original, '_medido', False):
        return False

    @functools.wraps(original)
    def medido(*a, **k):
        pila = getattr(_local, 'pila', None)
        if pila is None:
            pila = _local.pila = []
        pila.append([etiqueta, time.perf_counter(), 0.0])
        try:
            return original(*a, **k)
        finally:
            et, inicio, hijos = pila.pop()
            dur = time.perf_counter() - inicio
            EXCL[et] = EXCL.get(et, 0.0) + max(0.0, dur - hijos)
            VECES[et] = VECES.get(et, 0) + 1
            if not any(p[0] == et for p in pila):  # inclusivo sin doble conteo recursivo
                INCL[et] = INCL.get(et, 0.0) + dur
            if pila:
                pila[-1][2] += dur
    medido._medido = True
    setattr(objeto, nombre, medido)
    return True


def instrumentar():
    import importlib
    objetivos = [
        # OCR (worker RapidOCR: arranque + comandos por operación)
        ('atlas_core.ocr_provider', 'RapidOCRProvider._asegurar_proceso', 'ocr.arranque_worker'),
        ('atlas_core.ocr_provider', 'RapidOCRProvider._comando', 'ocr.comando'),
        ('atlas_core.ocr_manual', 'RapidOCRManualProvider._bloques_adaptados', 'ocr.bloques_adaptados'),
        # Lectura/preprocesamiento de imagen
        ('atlas_core.procesamiento_masivo', '_preparar_entradas_ocr', 'imagen.preparar_entradas'),
        # Extracción documental
        ('atlas_core.procesamiento_masivo', 'procesar_archivo', 'extraccion.procesar_archivo'),
        ('atlas_core.procesamiento_masivo', '_segunda_pasada_universal', 'extraccion.segunda_pasada'),
        ('atlas_core.procesamiento_masivo', '_corroborar_documentos_relacionados', 'revalidacion.relacionados'),
        ('atlas_core.procesamiento_masivo', '_corroborar_campos_viaje_en_dataset', 'revalidacion.campos_viaje'),
        ('atlas_core.procesamiento_masivo', 'revalidar_convergencia_identidad_sin_ocr', 'revalidacion.convergencia'),
        ('atlas_core.procesamiento_masivo', '_escribir_filas', 'persistencia.escribir_csv'),
        ('atlas_core.procesamiento_masivo', 'procesar_carpeta', 'analizador.procesar_carpeta'),
        # Reconciliación focal (incluye geocodificación/rutas y reporte)
        ('atlas_core.reconciliacion_estado_derivado', 'reconciliar_estado_derivado', 'reconciliacion.focal'),
        ('atlas_core.reporte_viajes', 'generar_reporte_viajes', 'reporte.generar'),
        # Geocodificación y rutas
        ('requests.sessions', 'Session.request', 'red.http'),
        ('http.client', 'HTTPConnection.getresponse', 'red.http'),
        # Persistencia / publicación
        ('atlas_core.almacenamiento_portable', 'escribir_estado_operacion', 'persistencia.estado_operacion'),
        ('atlas_core.desktop_operacion', '_cli', 'cli'),
    ]
    hechos = []
    for modulo, ruta, etiqueta in objetivos:
        try:
            m = importlib.import_module(modulo)
        except Exception as exc:  # módulo inexistente en esta versión
            hechos.append((etiqueta, f'sin módulo: {exc}'))
            continue
        partes = ruta.split('.')
        obj = m
        for p in partes[:-1]:
            obj = getattr(obj, p, None)
        ok = obj is not None and envolver(obj, partes[-1], etiqueta)
        hechos.append((etiqueta, 'ok' if ok else 'no encontrado'))
    return hechos


def main():
    SALIDA.mkdir(parents=True, exist_ok=True)
    hechos = instrumentar()
    perfil = cProfile.Profile() if PERFIL else None
    error = None
    inicio = time.perf_counter()
    if perfil:
        perfil.enable()
    try:
        solicitud = {'accion': 'ingresar', 'raiz': str(RAIZ), 'archivos': IMAGENES}
        resultado = (desktop_operacion.ejecutar if CANAL else desktop_operacion._ejecutar_en_vista)(solicitud)
    except Exception as exc:
        resultado, error = None, f'{type(exc).__name__}: {exc}'
    finally:
        if perfil:
            perfil.disable()
    total = time.perf_counter() - inicio
    informe = {
        'etiqueta': ETIQUETA, 'motor': str(MOTOR), 'imagenes': [Path(i).name for i in IMAGENES],
        'import_desktop_operacion_s': round(T_IMPORT, 3), 'total_ingresar_s': round(total, 3), 'error': error,
        'exclusivo_s': {k: round(v, 3) for k, v in sorted(EXCL.items(), key=lambda x: -x[1])},
        'inclusivo_s': {k: round(v, 3) for k, v in sorted(INCL.items(), key=lambda x: -x[1])},
        'veces': VECES, 'instrumentacion': hechos,
        'resultado': {k: resultado.get(k) for k in ('ok', 'cantidad', 'lote', 'tiempos')} if isinstance(resultado, dict) else None,
    }
    (SALIDA / f'{ETIQUETA}.json').write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding='utf-8')
    if perfil:
        perfil.dump_stats(str(SALIDA / f'{ETIQUETA}.prof'))
        texto = io.StringIO()
        st = pstats.Stats(perfil, stream=texto).sort_stats('cumulative')
        st.print_stats(120)
        st.sort_stats('tottime').print_stats(60)
        (SALIDA / f'{ETIQUETA}.perfil.txt').write_text(texto.getvalue(), encoding='utf-8')
    print(json.dumps({k: informe[k] for k in ('etiqueta', 'total_ingresar_s', 'error', 'exclusivo_s')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
