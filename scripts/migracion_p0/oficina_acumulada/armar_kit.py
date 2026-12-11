"""Arma plano/ y contenidos/ del kit a partir del app.asar de CASA y de las entradas admitidas (se corre UNA vez, en CASA).

    python -I armar_kit.py --destino <app.asar A47EE184> --entrada 04AB6DD7=<asar> --entrada A6CE4580=<asar> ...

Sólo lee los asar. Escribe plano/cabecera_destino.json (cabecera exacta del
destino), contenidos/<sha256> (los contenidos del destino que falten en alguna
entrada admitida) y actualiza en manifiesto.json las huellas del plano y de las
entradas. Después hay que comprobar con reconstruir_asar.py cada entrada.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # con -I la carpeta del script no está en sys.path
from reconstruir_asar import AQUI, leer_asar, recorrer, sha256  # noqa: E402


def contenidos(datos: bytes) -> set[str]:
    _, cab, cuerpo = leer_asar(datos)
    out = set()
    for _, e in recorrer(cab):
        if not e.get("unpacked") and "link" not in e:
            inicio = int(e["offset"])
            out.add(sha256(cuerpo[inicio:inicio + e["size"]]))
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--destino", required=True, type=Path)
    p.add_argument("--entrada", action="append", required=True, help="ETIQUETA=ruta")
    args = p.parse_args()
    destino = args.destino.read_bytes()
    texto, cab, cuerpo = leer_asar(destino)
    entradas = {}
    comunes = None
    for item in args.entrada:
        etiqueta, ruta = item.rsplit("=", 1)
        datos = Path(ruta).read_bytes()
        entradas[sha256(datos)] = etiqueta
        c = contenidos(datos)
        comunes = c if comunes is None else comunes & c
    (AQUI / "plano").mkdir(exist_ok=True)
    (AQUI / "plano" / "cabecera_destino.json").write_bytes(texto)
    (AQUI / "contenidos").mkdir(exist_ok=True)
    incluidos = {}
    for ruta, e in recorrer(cab):
        if e.get("unpacked") or "link" in e:
            continue
        inicio = int(e["offset"])
        datos = cuerpo[inicio:inicio + e["size"]]
        h = sha256(datos)
        if h not in comunes:
            (AQUI / "contenidos" / h).write_bytes(datos)
            incluidos[h] = ruta
    m_ruta = AQUI / "manifiesto.json"
    m = json.loads(m_ruta.read_text(encoding="utf-8"))
    m["asar_entrada_sha256_admitidos"] = entradas
    m["asar_salida_sha256"] = sha256(destino)
    m["cabecera_destino_sha256"] = sha256(texto)
    m["contenidos_kit"] = dict(sorted(incluidos.items(), key=lambda x: x[1]))
    m_ruta.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"contenidos_kit": len(incluidos), "cabecera_bytes": len(texto),
                      "bytes_kit": sum((AQUI / "contenidos" / h).stat().st_size for h in incluidos)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
