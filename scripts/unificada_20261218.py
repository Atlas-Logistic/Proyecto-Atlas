"""Controles locales parciales. Sin acceso remoto, instalacion ni certificacion."""
from datetime import date
from pathlib import Path
import io
import json
import re
import zipfile

from hashlib import sha256


def certificado():
    datos = (Path(__file__).resolve().parents[1] / "docs/p0-f1-20261217/manifiesto.json").read_bytes()
    if sha256(datos).hexdigest() != "ec439985fbccc393f0628b57393121c262d65f3589ef6ff5d0bab19d9663d4ba":
        raise ValueError("certificado F1")
    return json.loads(datos.decode("utf-8-sig"))


def comprobar(datos, ficha):
    if len(datos) != ficha["bytes"] or sha256(datos).hexdigest() != ficha["sha256"]:
        raise ValueError(ficha["archivo"])


SEDES = ("CASA", "OFICINA")

DESKTOP = "16b3bf074fe8baa6570927ed272e5ee13f513fcd"


def ruta(fecha, ocupadas):
    if date.fromisoformat(fecha).isoformat() != fecha or fecha <= "2026-12-17" or fecha in ocupadas:
        raise ValueError("fecha ocupada o no admisible")
    return f"desktop/{fecha}/manifiesto.json"


def contrato(m, ocupadas):
    """Validar un borrador antes de la verificacion integral con distribucion.py."""
    destino = ruta(m["fecha"], ocupadas)
    f1 = certificado()
    if m.get("fecha_paquete", m["fecha"]) != m["fecha"] or m["commit_desktop"] != DESKTOP:
        raise ValueError("Desktop o fecha del nuevo paquete")
    if set(m["equipos"]) != set(SEDES):
        raise ValueError("sedes")
    for sede in SEDES:
        kit = m["equipos"][sede]
        if not re.fullmatch("[0-9a-f]{40}", kit["commit"]):
            raise ValueError("commit del kit")
        if sede == "CASA" and m.get("commit_kit_casa") != kit["commit"]:
            raise ValueError("commit_kit_casa")
        for k in ("retorno", "archivo_retorno"):
            if kit[k] != f1["equipos"][sede][k]:
                raise ValueError("retorno " + sede)
    return destino


def comprobar_retorno(sede, directorio):
    kit = certificado()["equipos"][sede]
    archivo = kit["archivo_retorno"]
    datos = (directorio / archivo["archivo"]).read_bytes()
    comprobar(datos, archivo)
    base = kit["retorno"]
    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        ficha = json.loads(z.read("ficha.json"))
        if (ficha["equipo"], ficha["operacion"], ficha["motor"], ficha["desktop"]) != (
                sede, "Revertir", base["commit_motor"], base["commit_desktop"]):
            raise ValueError("ficha incompatible")
        paquete = z.read(base["zip"]["archivo"])
        comprobar(paquete, base["zip"])
        with zipfile.ZipFile(io.BytesIO(paquete)) as desktop:
            for componente in base["contenido"]:
                comprobar(desktop.read(componente["archivo"]), componente)
    return datos


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("origen", type=Path)
    parser.add_argument("destino", type=Path)
    args = parser.parse_args()
    copias = {s: comprobar_retorno(s, args.origen) for s in SEDES}
    args.destino.mkdir()
    for sede, datos in copias.items():
        with (args.destino / f"retorno-{sede}.zip").open("xb") as f:
            f.write(datos)
        comprobar_retorno(sede, args.destino)
        print(sede, len(datos), sha256(datos).hexdigest())

