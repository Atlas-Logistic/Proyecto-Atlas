"""La cesión descarta el lote aún no publicado y deja trabajo reanudable."""
import json

from atlas_core import recuperacion_incremental as ri
from tests.test_recuperacion_incremental import (
    raiz, _fila, _escribir, _leer, _datos, LectorFalso, LINEAS_BLOQUE, _pull,
)


def test_solicitud_durante_ocr_descarta_lote_y_reintenta(raiz, tmp_path):
    filas = [_fila(f"cesion{i}", f"49292{i}", patente_rampla="No encontrado") for i in range(2)]
    dataset = _escribir(raiz, filas)
    anterior = dataset.read_bytes()
    solicitado = [False]

    class Lector(LectorFalso):
        def leer(self, *args):
            lectura = super().leer(*args)
            solicitado[0] = True
            return lectura

    lecturas = {f["archivo"]: (_datos(patente_rampla="JB8529"), LINEAS_BLOQUE) for f in filas}
    lector = Lector(lecturas)
    r = ri.recuperar_campos_ausentes(
        raiz_atlas=raiz, lector=lector, reconciliar=False, directorio_respaldo=tmp_path / "backup",
        debe_ceder=lambda: solicitado[0],
    )
    assert r["cedido"] and len(lector.llamadas) == 1
    assert dataset.read_bytes() == anterior
    assert not (raiz / "operacion" / "actual" / ri.NOMBRE_REGISTRO).exists()
    siguiente = ri.recuperar_campos_ausentes(
        raiz_atlas=raiz, lector=LectorFalso(lecturas), reconciliar=False,
        directorio_respaldo=tmp_path / "backup", debe_ceder=lambda: False,
    )
    assert not siguiente.get("cedido")
    assert all(f["patente_rampla"] == "JB8529" for f in _leer(dataset).values())


def test_cesion_no_pospone_la_proxima_pasada(raiz, tmp_path, monkeypatch):
    marca = tmp_path / "marca.json"
    marca.write_text(json.dumps({"en_epoch": 10}), encoding="utf-8")
    monkeypatch.setattr(ri, "recuperar_campos_ausentes", lambda **_: {"cedido": True})
    r = ri.ejecutar_en_ciclo_pull(raiz_atlas=raiz, comprobar=lambda: None, fabrica_ocr=lambda: None,
                                 marca=marca, ahora=lambda: 1000)
    assert r["cedido"] and json.loads(marca.read_text(encoding="utf-8"))["en_epoch"] == 10


def test_pull_declara_cesion_de_la_recuperacion(tmp_path):
    resultado, llamada = _pull(tmp_path, {"encontrados": 0}, lambda **_: {"cedido": True})
    assert callable(llamada.call_args.kwargs["debe_ceder"])
    assert resultado["cedido_a_operador"]["fase"] == "recuperacion_campos_ausentes"
