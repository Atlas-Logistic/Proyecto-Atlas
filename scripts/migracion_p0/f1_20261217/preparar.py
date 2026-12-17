"""Kit F1. Recupera un arbol Git exacto y el ZIP original, sin instalar."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import subprocess
import tempfile
import zipfile

ORIGIN = "https://github.com/Atlas-Logistic/Proyecto-Atlas.git"
PARES = {
    "Actualizar": ("entrega/p0-f1-20261217/motor", "b813e0fc8e78bf3a78acd40ffc830c957705f783"),
    "Revertir": ("integracion/p0-ruta-20261215", "2dfb400c1322c0965b1ea2960d266814051e0843"),
}
DESKTOP = "95d47b748b43c536e1294a7344f815f501dee263"
ZIP = "desktop-95d47b7-a9a0342e.zip"
HUELLA = "e9cb52a7f44795d09b6b310b301f22700c21026e9cf7014141d81ebd2fedb042"
ASAR = "a9a0342e340fdd5873f30b619022017412d7fdf77bbe1a92d132ef28c3695922"
PY = "36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75"


def exigir(condicion, motivo):
    if not condicion:
        raise ValueError(motivo)


def sha(datos):
    return hashlib.sha256(datos).hexdigest()


def recuperar(rama, commit):
    with tempfile.TemporaryDirectory() as repo:
        def git(*args, entrada=None):
            return subprocess.check_output(["git", "--no-replace-objects", "-C", repo, *args],
                                           input=entrada, timeout=180)
        git("init", "--quiet", "--bare")
        git("fetch", "-q", "--depth=1", "--no-tags", ORIGIN, "refs/heads/" + rama)
        exigir(git("rev-parse", "FETCH_HEAD").decode().strip() == commit, "Rama desplazada")
        arbol = {}
        for fila in git("ls-tree", "-rz", commit).split(b"\0")[:-1]:
            meta, nombre = fila.split(b"\t", 1)
            modo, tipo, oid = meta.split()
            ruta = nombre.decode("utf8")
            exigir(tipo == b"blob" and modo in (b"100644", b"100755") and
                   not PurePosixPath(ruta).is_absolute() and ".." not in ruta.split("/")
                   and "\\" not in ruta and ":" not in ruta, "Entrada Git insegura")
            arbol[ruta] = oid
        flujo = io.BytesIO(git("cat-file", "--batch", entrada=b"\n".join(arbol.values()) + b"\n"))
        datos = {}
        for ruta, oid in arbol.items():
            objeto, tipo, n = flujo.readline().split()
            bruto = flujo.read(int(n))
            exigir(oid == objeto and tipo == b"blob" and flujo.read(1) == b"\n" and
                   hashlib.sha1(b"blob " + n + b"\0" + bruto).hexdigest().encode() == oid, "Blob divergente")
            datos["motor/" + ruta] = bruto
        return datos


def preparar(equipo, operacion, paquete, salida):
    rama, commit = PARES[operacion]
    exigir(equipo in ("CASA", "OFICINA"), "Equipo")
    desktop = paquete.read_bytes()
    exigir(sha(desktop) == HUELLA, "ZIP incorrecto")
    with zipfile.ZipFile(io.BytesIO(desktop)) as z:
        miembros = {i.filename.replace("\\", "/"): i for i in z.infolist()}
        exigir(sha(z.read(miembros["resources/app.asar"])) == ASAR and
               sha(z.read(miembros["resources/app.asar.unpacked/src/consulta_python.py"])) == PY, "Desktop")
    datos = recuperar(rama, commit)
    ficha = dict(equipo=equipo, operacion=operacion, motor=commit, rama=rama, desktop=DESKTOP,
                 zip_sha256=HUELLA, asar=ASAR, puente=PY, archivos_motor=len(datos))
    datos[ZIP] = desktop
    datos["ficha.json"] = json.dumps(ficha, sort_keys=True, indent=2).encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for nombre, contenido in sorted(datos.items()):
            info = zipfile.ZipInfo(nombre, (2026, 12, 17, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, contenido)
    with zipfile.ZipFile(buf) as z:
        exigir(len(z.infolist()) == len(datos) and all(z.read(k) == v for k, v in datos.items()), "Relectura")
    contenido = buf.getvalue()
    with salida.open("xb") as f:
        f.write(contenido)
    exigir(sha(salida.read_bytes()) == sha(contenido), "Escritura incompleta")
    return dict(ficha, bytes=len(contenido), sha256=sha(contenido))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("equipo", choices=["CASA", "OFICINA"])
    a.add_argument("operacion", choices=list(PARES))
    a.add_argument("paquete", type=Path)
    a.add_argument("salida", type=Path)
    args = a.parse_args()
    print(json.dumps(preparar(**vars(args)), sort_keys=True))
