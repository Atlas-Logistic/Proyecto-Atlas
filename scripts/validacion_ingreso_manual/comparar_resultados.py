"""Compara lo que dejó un ingreso base contra uno nuevo (misma guía, misma copia inicial).

Uso: python comparar_resultados.py <corrida_base> <corrida_nueva> <guia>

Compara, ignorando sólo marcas de tiempo, identificadores de lote y rutas
que contienen el nombre de la corrida:
- todas las filas del dataset (analisis_completo_guias.csv),
- la bandeja decisiones_pendientes.json,
- viajes.csv del reporte vigente,
- la traza OCR de la guía (líneas leídas).
"""
import csv
import json
import re
import sys
from pathlib import Path

csv.field_size_limit(2**31 - 1)
VOLATIL = re.compile(r'\d{8}_\d{6}(_[0-9a-f]{8})?|\d{4}-\d{2}-\d{2}T[\d:.]+(\+00:00|Z)?|corridas\\\\[^\\\\"]+|corridas\\[^\\"]+')
CAMPOS_VOLATILES = {'fecha_procesamiento', 'procesado_en', 'procesado_en_utc', 'fecha_recepcion', 'ingresado_en_utc',
                    'tiempo_procesamiento_segundos', 'duracion_procesamiento_segundos', 'generado_en', 'registrado_en'}


SEGUNDOS = re.compile(r'(\\?"[a-z_]*_(seg|segundos|ms)\\?":\s*)-?[\d.eE+-]+')


# Orden preexistente no determinista: detectar_problemas_elegibles recorre un
# set de motivos (orden según PYTHONHASHSEED del proceso). Se compara sin orden.
SIN_ORDEN = {'resultado_atlas_ia_json'}


def _sin_orden(texto):
    try:
        lista = json.loads(texto)
    except (TypeError, ValueError):
        return texto
    return json.dumps(sorted(lista, key=lambda x: json.dumps(x, sort_keys=True)), sort_keys=True) if isinstance(lista, list) else texto


def limpiar(valor):
    if isinstance(valor, dict):
        if 'evidencias_documentos' in valor:
            try:
                docs = json.loads(valor['evidencias_documentos'])
                valor = {**valor, 'evidencias_documentos': json.dumps([
                    {k: _sin_orden(v) if k in SIN_ORDEN else v for k, v in d.items()} for d in docs], sort_keys=True)}
            except (TypeError, ValueError, AttributeError):
                pass
        return {k: limpiar(_sin_orden(v) if k in SIN_ORDEN else v) for k, v in valor.items() if k not in CAMPOS_VOLATILES}
    if isinstance(valor, list):
        return [limpiar(v) for v in valor]
    if isinstance(valor, str):
        return SEGUNDOS.sub(r'\1<s>', VOLATIL.sub('<v>', valor))
    return valor


def filas(ruta):
    with open(ruta, encoding='utf-8-sig', newline='') as f:
        return [limpiar(dict(r)) for r in csv.DictReader(f, delimiter=';')]


def vigente(raiz):
    estado = json.loads((raiz / 'operacion' / 'actual' / 'estado_operacion.json').read_text(encoding='utf-8'))
    return raiz / estado['reporte_vigente']


def diferencias(a, b, etiqueta, salida):
    if a == b:
        salida.append(f'{etiqueta}: IDENTICO')
        return 0
    if isinstance(a, list) and isinstance(b, list):
        n = sum(1 for x, y in zip(a, b) if x != y) + abs(len(a) - len(b))
        ejemplos = [(i, {k: (x.get(k), y.get(k)) for k in set(x) | set(y) if x.get(k) != y.get(k)})
                    for i, (x, y) in enumerate(zip(a, b)) if x != y and isinstance(x, dict)][:3]
        salida.append(f'{etiqueta}: {n} DIFERENCIAS (filas {len(a)} vs {len(b)}) {json.dumps(ejemplos, ensure_ascii=False)[:1500]}')
        return n
    salida.append(f'{etiqueta}: DISTINTO')
    return 1


def main():
    base, nueva = Path(sys.argv[1]) / 'raiz', Path(sys.argv[2]) / 'raiz'
    guia = sys.argv[3]
    salida, total = [], 0
    dataset = Path('operacion') / 'actual' / 'analisis_completo_guias.csv'
    fa, fb = filas(base / dataset), filas(nueva / dataset)
    total += diferencias(fa, fb, 'dataset', salida)
    ga = [f for f in fa if f.get('numero_guia') == guia]
    salida.append(f'filas de la guia {guia}: {len(ga)}; material={[f.get("descripcion_material") for f in ga]}; '
                  f'estado={[f.get("estado_revision_documento") for f in ga]}')
    bandeja = Path('operacion') / 'actual' / 'decisiones_pendientes.json'
    da = limpiar(json.loads((base / bandeja).read_text(encoding='utf-8')).get('decisiones', []))
    db = limpiar(json.loads((nueva / bandeja).read_text(encoding='utf-8')).get('decisiones', []))
    total += diferencias(da, db, 'decisiones_pendientes', salida)
    total += diferencias(filas(vigente(base) / 'viajes.csv'), filas(vigente(nueva) / 'viajes.csv'), 'viajes.csv vigente', salida)
    ta = sorted((base / 'operacion' / 'trazas_ocr').glob(f'{guia}--*.json'))
    tb = sorted((nueva / 'operacion' / 'trazas_ocr').glob(f'{guia}--*.json'))
    la = [json.loads(p.read_text(encoding='utf-8'))['ocr']['lineas'] for p in ta]
    lb = [json.loads(p.read_text(encoding='utf-8'))['ocr']['lineas'] for p in tb]
    total += diferencias(la, lb, f'trazas OCR {guia} ({len(ta)} vs {len(tb)})', salida)
    print('\n'.join(salida))
    print(f'TOTAL_DIFERENCIAS={total}')


if __name__ == '__main__':
    main()
