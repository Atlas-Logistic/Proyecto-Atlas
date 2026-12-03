"""Microensayo sintético: tiempo desde una solicitud hasta salir de relecturas.

No ejecuta PULL real ni mide Desktop o custodia. Sólo compara el lazo de
recuperación con cuatro candidatas, límite habitual de dos lecturas simuladas
y solicitud durante la primera.
"""
import json
import tempfile
import time
from pathlib import Path

from pytest import MonkeyPatch
from atlas_core import recuperacion_incremental as ri
from tests.test_recuperacion_incremental import (
    raiz as fixture_raiz, _fila, _escribir, _datos, LectorFalso, LINEAS_BLOQUE,
)


def medir(base, ceder):
    mp = MonkeyPatch()
    raiz = fixture_raiz.__wrapped__(base, mp)
    filas = [_fila(f"medicion{i}", f"49292{i}", patente_rampla="No encontrado") for i in range(4)]
    dataset = _escribir(raiz, filas)
    antes = dataset.read_bytes()
    evento = {"en": None}

    class Lector(LectorFalso):
        def leer(self, *args):
            if evento["en"] is None:
                evento["en"] = time.monotonic()
            time.sleep(0.2)
            return super().leer(*args)

    lector = Lector({f["archivo"]: (_datos(patente_rampla="JB8529"), LINEAS_BLOQUE) for f in filas})
    resultado = ri.recuperar_campos_ausentes(
        raiz_atlas=raiz, lector=lector, reconciliar=False, directorio_respaldo=base / "respaldo",
        debe_ceder=(lambda: evento["en"] is not None) if ceder else None,
    )
    salida = {"segundos_desde_solicitud": round(time.monotonic() - evento["en"], 3),
              "lecturas": len(lector.llamadas), "cedido": bool(resultado.get("cedido")),
              "dataset_inalterado": dataset.read_bytes() == antes}
    mp.undo()
    return salida


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="atlas_cesion_sintetica_") as carpeta:
        base = Path(carpeta)
        (base / "antes").mkdir()
        (base / "despues").mkdir()
        print(json.dumps({"antes_sin_cesion": medir(base / "antes", False),
                          "despues_con_cesion": medir(base / "despues", True)}, indent=2))
