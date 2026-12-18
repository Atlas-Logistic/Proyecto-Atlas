"""Verifica copias de GitHub sin ejecutar Atlas ni extraer archivos operativos."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

from unificada_20261218 import comprobar_retorno, SEDES, certificado

ROOT = Path(__file__).resolve().parents[1]
ARCHIVO = "db38a629afdfa9967c1ef129dc819f6de07f5650"
CORTE = "149fa37f0a0445daf429c3ad216ddfebe6d28c82"
CONTROL = "8846067ba72f4d7ec39ff941d91766fb08c42c2e"


def git(repo, *args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(repo), *args])


def exigir(condicion, detalle):
    if not condicion:
        raise ValueError(detalle)


def verificar(archivo):
    exigir(git(archivo, "rev-parse", "HEAD").decode().strip() == ARCHIVO, "respaldo incorrecto")
    for sha in (CORTE, CONTROL):
        git(ROOT, "merge-base", "--is-ancestor", sha, "HEAD")
    for ruta in ("docs/UNIFICADA_20261218.md", "scripts/unificada_20261218.py",
                 "tests/test_unificada_20261218.py", "docs/p0-f1-20261217/manifiesto.json",
                 "docs/p0-20261216/manifiesto.json"):
        exigir(git(ROOT, "show", CONTROL + ":" + ruta) == git(ROOT, "show", "HEAD:" + ruta), ruta)
    total = 0
    for nombre, n in (("regresion", 365), ("asociaciones", 156), ("contrato", 12), ("desktop", 32)):
        ruta = nombre + ".txt"
        bruto = (archivo / ruta).read_bytes()
        exigir(bruto == git(archivo, "show", ARCHIVO + ":" + ruta), ruta)
        texto = bruto.decode("utf-16")
        if nombre == "desktop":
            exigir("pass 32" in texto and "fail 0" in texto, ruta)
        else:
            exigir(f"{n} passed" in texto, ruta)
        total += n
        print(ruta, n, hashlib.sha256(bruto).hexdigest())
    print("Total", total)
    for sede in SEDES:
        datos = comprobar_retorno(sede, archivo / "retornos")
        kit = certificado()["equipos"][sede]
        base = kit["retorno"]["commit_motor"]
        arbol = {}
        for fila in git(ROOT, "ls-tree", "-rz", base).split(b"\0")[:-1]:
            meta, nombre = fila.split(b"\t", 1)
            arbol["motor/" + nombre.decode()] = meta.split()[2].decode()
        with zipfile.ZipFile(archivo / "retornos" / kit["archivo_retorno"]["archivo"]) as z:
            exigir(len(arbol) == json.loads(z.read("ficha.json"))["archivos_motor"], sede)
            for nombre, oid in arbol.items():
                contenido = z.read(nombre)
                prefijo = f"blob {len(contenido)}\0".encode()
                exigir(hashlib.sha1(prefijo + contenido).hexdigest() == oid, nombre)
        print(sede, len(arbol), "blobs", hashlib.sha256(datos).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archivo", type=Path)
    verificar(parser.parse_args().archivo)
