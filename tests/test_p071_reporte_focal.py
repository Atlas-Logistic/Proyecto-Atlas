import hashlib
import json

from atlas_core import desktop_operacion as desktop


def preparar(tmp_path, monkeypatch):
    raiz = tmp_path
    raiz.mkdir(parents=True, exist_ok=True)
    dataset = raiz / 'dataset.csv'
    dataset.write_text('numero_guia\n1\n', encoding='utf-8')
    sha = hashlib.sha256(dataset.read_bytes()).hexdigest()
    reporte = raiz / 'reportes' / 'nuevo'
    reporte.mkdir(parents=True)
    (reporte / 'viajes.csv').write_text('numero_transporte\n123\n', encoding='utf-8')
    for nombre in ('documentos_sin_transporte.csv', 'clientes_no_reconocidos.csv', 'resumen_viajes.md'):
        (reporte / nombre).write_text('cabecera\n', encoding='utf-8')
    manifest = {'origen': {'sha256': sha}, 'totales': {'viajes': 1}, 'salidas': [
        'viajes.csv', 'documentos_sin_transporte.csv', 'clientes_no_reconocidos.csv', 'resumen_viajes.md']}
    (reporte / 'manifest_reporte_viajes.json').write_text(json.dumps(manifest), encoding='utf-8')
    estado = {'reporte_vigente': 'reportes/nuevo', 'origen': 'RECONCILIACION_ESTADO_DERIVADO', 'dataset_sha256': sha}
    monkeypatch.setattr(desktop, 'leer_estado_operacion', lambda **_: estado)
    return raiz, dataset, reporte, estado


def test_reutiliza_solo_reporte_nuevo_y_completo(tmp_path, monkeypatch):
    raiz, dataset, reporte, estado = preparar(tmp_path, monkeypatch)
    assert desktop._reporte_focal_verificable(raiz, dataset, {}) == reporte
    assert desktop._reporte_focal_verificable(raiz, dataset, estado) is None
    (reporte / 'clientes_no_reconocidos.csv').unlink()
    assert desktop._reporte_focal_verificable(raiz, dataset, {}) is None


def test_rechaza_cambio_de_dataset_y_reporte_truncado(tmp_path, monkeypatch):
    raiz, dataset, reporte, estado = preparar(tmp_path, monkeypatch)
    dataset.write_text('otro', encoding='utf-8')
    assert desktop._reporte_focal_verificable(raiz, dataset, {}) is None
    raiz, dataset, reporte, estado = preparar(tmp_path / 'otra', monkeypatch)
    (reporte / 'viajes.csv').write_text('numero_transporte\n', encoding='utf-8')
    assert desktop._reporte_focal_verificable(raiz, dataset, {}) is None


def test_csv_ilegible_usa_generacion_alternativa(tmp_path, monkeypatch):
    raiz, dataset, reporte, _ = preparar(tmp_path, monkeypatch)
    def fallo(*args, **kwargs):
        raise desktop.csv.Error('CSV dañado')
    monkeypatch.setattr(desktop.csv, 'DictReader', fallo)
    assert desktop._reporte_focal_verificable(raiz, dataset, {}) is None
