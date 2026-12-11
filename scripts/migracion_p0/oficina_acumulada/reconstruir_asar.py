"""Reconstruye, byte a byte, el app.asar de CASA (A47EE184 = Desktop 73ecef4, identidad MBT) a partir del instalado.

    python -I reconstruir_asar.py --entrada <copia del app.asar instalado> --salida <candidato.asar>
    python -I reconstruir_asar.py --entrada <...> --comprobar-desempaquetados <resources\\app.asar.unpacked>

No es un parche: entre 04AB6DD7 (lo que tiene OFICINA) y A47EE184 hay archivos que
DESAPARECEN (electron-updater y sus dependencias) además de cambiados y nuevos.
El kit lleva el «plano» del destino: la cabecera exacta de A47EE184 (cada archivo
con su SHA-256, tamaño y posición) y, en contenidos/, sólo los contenidos que no
están en todas las entradas admitidas. Cada archivo del destino se toma por su
SHA-256: del app.asar instalado si lo contiene, si no del kit. El resultado se
compara contra el SHA-256 de CASA; nunca se escribe un candidato distinto.

Nunca modifica la entrada. Los archivos desempaquetados (app.asar.unpacked) no se
tocan: sólo se comprueba que existan.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def sha256(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def leer_asar(datos: bytes) -> tuple[bytes, dict, bytes]:
    _, tam_pickle, _, largo = struct.unpack("<4I", datos[:16])
    texto = datos[16:16 + largo]
    return texto, json.loads(texto.decode("utf-8")), datos[8 + tam_pickle:]


def recorrer(nodo: dict, prefijo: str = ""):
    for nombre, entrada in nodo.get("files", {}).items():
        ruta = f"{prefijo}{nombre}"
        if "files" in entrada:
            yield from recorrer(entrada, ruta + "/")
        else:
            yield ruta, entrada


def envolver(texto: bytes, cuerpo: bytes) -> bytes:
    relleno = (4 - len(texto) % 4) % 4
    carga = struct.pack("<I", len(texto)) + texto + b"\0" * relleno
    pickle = struct.pack("<I", len(carga)) + carga
    return struct.pack("<2I", 4, len(pickle)) + pickle + cuerpo


def cargar_manifiesto() -> dict:
    return json.loads((AQUI / "manifiesto.json").read_text(encoding="utf-8"))


def reconstruir(entrada: bytes, manifiesto: dict) -> tuple[bytes, dict]:
    plano = (AQUI / "plano" / "cabecera_destino.json").read_bytes()
    if sha256(plano) != manifiesto["cabecera_destino_sha256"]:
        raise ValueError("plano del kit alterado (cabecera_destino.json)")
    cabecera = json.loads(plano.decode("utf-8"))
    _, cab_in, cuerpo_in = leer_asar(entrada)
    disponibles: dict[str, tuple[int, int]] = {}
    for _, e in recorrer(cab_in):
        if e.get("unpacked") or "link" in e:
            continue
        inicio = int(e["offset"])
        disponibles.setdefault(sha256(cuerpo_in[inicio:inicio + e["size"]]), (inicio, e["size"]))
    empaquetados = sorted(((r, e) for r, e in recorrer(cabecera) if not e.get("unpacked") and "link" not in e),
                          key=lambda par: int(par[1]["offset"]))
    cuerpo = bytearray()
    origen = {"instalado": 0, "kit": 0}
    for ruta, e in empaquetados:
        if int(e["offset"]) != len(cuerpo):
            raise ValueError(f"plano no contiguo en {ruta}")
        huella = e["integrity"]["hash"]
        if huella in disponibles:
            inicio, tam = disponibles[huella]
            datos = cuerpo_in[inicio:inicio + tam]
            origen["instalado"] += 1
        else:
            blob = AQUI / "contenidos" / huella
            if not blob.is_file():
                raise ValueError(f"falta el contenido de {ruta} ({huella[:12]}): la entrada no es la esperada")
            datos = blob.read_bytes()
            origen["kit"] += 1
        if sha256(datos) != huella or len(datos) != e["size"]:
            raise ValueError(f"contenido incorrecto para {ruta}")
        cuerpo += datos
    salida = envolver(plano, bytes(cuerpo))
    desempaquetados = sorted(r for r, e in recorrer(cabecera) if e.get("unpacked"))
    return salida, {"archivos": len(empaquetados), "desde_instalado": origen["instalado"], "desde_kit": origen["kit"],
                    "desempaquetados": desempaquetados}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entrada", required=True, type=Path)
    parser.add_argument("--salida", type=Path)
    parser.add_argument("--comprobar-desempaquetados", type=Path,
                        help="carpeta app.asar.unpacked del instalado: deben existir los archivos desempaquetados del destino")
    args = parser.parse_args()
    manifiesto = cargar_manifiesto()
    entrada = args.entrada.read_bytes()
    huella = sha256(entrada)
    admitidos = manifiesto["asar_entrada_sha256_admitidos"]
    if huella not in admitidos:
        print(json.dumps({"ok": False, "error": "ENTRADA_NO_ADMITIDA", "sha256": huella,
                          "admitidos": {h[:8]: d for h, d in admitidos.items()}}, ensure_ascii=False))
        return 2
    try:
        salida, resumen = reconstruir(entrada, manifiesto)
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2
    if sha256(salida) != manifiesto["asar_salida_sha256"]:
        print(json.dumps({"ok": False, "error": "CANDIDATO_DISTINTO", "sha256": sha256(salida)}))
        return 2
    if args.comprobar_desempaquetados:
        faltan = [r for r in resumen["desempaquetados"] if not args.comprobar_desempaquetados.joinpath(*r.split("/")).is_file()]
        if faltan:
            print(json.dumps({"ok": False, "error": "DESEMPAQUETADOS_AUSENTES", "faltan": faltan}, ensure_ascii=False))
            return 2
    if args.salida:
        if args.salida.exists():
            print(json.dumps({"ok": False, "error": "la salida ya existe; no se sobrescribe"}))
            return 2
        args.salida.write_bytes(salida)
    print(json.dumps({"ok": True, "entrada": admitidos[huella], "sha256": sha256(salida), **resumen,
                      "candidato": str(args.salida) if args.salida else None}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
