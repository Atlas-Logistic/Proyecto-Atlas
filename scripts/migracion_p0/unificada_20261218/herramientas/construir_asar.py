"""Construye un app.asar candidato a partir de uno certificado, reemplazando
o agregando SOLO los archivos indicados, de forma determinista.

    python -I construir_asar.py --base <app.asar certificado> --salida <nuevo.asar>
           [--archivo <ruta en asar>=<archivo origen> ...]

- La cabecera y el cuerpo conservan el orden del asar base (el que produjo
  electron-builder). Un archivo nuevo se inserta en la cabecera de su carpeta
  en orden alfabético y su contenido va al final del cuerpo.
- `integrity` (SHA256 del archivo y de cada bloque de 4 MiB) se recalcula
  para los archivos reemplazados o agregados.
- Sin --archivo, la salida debe ser idéntica byte a byte a la base (prueba de
  determinismo).
"""
from __future__ import annotations
import argparse, hashlib, json, struct
from pathlib import Path

BLOQUE = 4 * 1024 * 1024

def leer(datos: bytes):
    _, tam_pickle, _, largo = struct.unpack("<4I", datos[:16])
    cabecera = json.loads(datos[16:16 + largo].decode("utf-8"))
    return cabecera, datos[8 + tam_pickle:]

def envolver(texto: bytes, cuerpo: bytes) -> bytes:
    relleno = (4 - len(texto) % 4) % 4
    carga = struct.pack("<I", len(texto)) + texto + b"\0" * relleno
    pickle = struct.pack("<I", len(carga)) + carga
    return struct.pack("<2I", 4, len(pickle)) + pickle + cuerpo

def integridad(b: bytes) -> dict:
    bloques = [hashlib.sha256(b[i:i + BLOQUE]).hexdigest() for i in range(0, max(len(b), 1), BLOQUE)]
    return {"algorithm": "SHA256", "hash": hashlib.sha256(b).hexdigest(), "blockSize": BLOQUE, "blocks": bloques}

def recorrer(nodo, prefijo=""):
    for nombre, e in nodo["files"].items():
        ruta = prefijo + nombre
        if "files" in e:
            yield from recorrer(e, ruta + "/")
        else:
            yield ruta, e

def construir(base: bytes, reemplazos: dict[str, bytes]) -> bytes:
    cabecera, cuerpo = leer(base)
    contenidos = {}
    for ruta, e in recorrer(cabecera):
        if "offset" in e:
            o = int(e["offset"]); contenidos[ruta] = cuerpo[o:o + e["size"]]
    for ruta, datos in reemplazos.items():
        partes = ruta.split("/"); nodo = cabecera
        for p in partes[:-1]:
            nodo = nodo["files"][p]          # la carpeta debe existir
        archivos = nodo["files"]
        if partes[-1] in archivos:
            e = archivos[partes[-1]]
            if "offset" not in e:
                raise SystemExit(f"{ruta}: archivo desempaquetado o carpeta, no se reemplaza")
            e["size"] = len(datos); e["integrity"] = integridad(datos)
        else:
            nuevo = dict(archivos); nuevo[partes[-1]] = {"size": len(datos), "offset": "0", "integrity": integridad(datos)}
            nodo["files"] = {k: nuevo[k] for k in sorted(nuevo)} if list(archivos) == sorted(archivos) else nuevo
        contenidos[ruta] = datos
    # Orden del cuerpo: el de la base (por offset original); un reemplazo
    # conserva su lugar y los archivos nuevos van al final, en orden de cabecera.
    originales = {r: int(e["offset"]) for r, e in recorrer(leer(base)[0]) if "offset" in e}
    entradas = [(r, e) for r, e in recorrer(cabecera) if "offset" in e]
    entradas.sort(key=lambda x: (0, originales[x[0]]) if x[0] in originales else (1, 0))
    salida = bytearray(); posicion = 0
    for ruta, e in entradas:
        b = contenidos[ruta]
        e["offset"] = str(posicion); salida += b; posicion += len(b)
    texto = json.dumps(cabecera, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return envolver(texto, bytes(salida))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True); ap.add_argument("--salida", required=True)
    ap.add_argument("--archivo", action="append", default=[])
    a = ap.parse_args()
    reemplazos = {}
    for par in a.archivo:
        ruta, origen = par.split("=", 1); reemplazos[ruta] = Path(origen).read_bytes()
    nuevo = construir(Path(a.base).read_bytes(), reemplazos)
    Path(a.salida).write_bytes(nuevo)
    print(hashlib.sha256(nuevo).hexdigest(), len(nuevo))

if __name__ == "__main__":
    main()
