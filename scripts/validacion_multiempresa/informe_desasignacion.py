"""SOLO PRUEBA: viajes históricos ante un retiro de vehículo, sobre COPIAS sintéticas.

Lo invoca ``validar_desasignacion_p0.py``.

* ``procesar <raiz copia> <rut> <nombre> <lectura tracto> <lectura rampla> <fecha dd-mm-aaaa>``:
  procesa una guía del chofer con el procesamiento real del Motor (sólo el OCR
  está simulado), escribe la fila documental tal cual en
  ``<raiz>/entrada_historica/dataset.csv`` y genera el informe de viajes (que
  aplica la regla de asignación vigente por fecha).
* ``informe <raiz copia> <dataset> <etiqueta>``: regenera el informe de ese mismo
  dataset con los catálogos de la copia (p. ej. después de retirar vehículos).

Imprime una línea JSON con los viajes del informe; nunca toca otra raíz.
"""
from __future__ import annotations

import csv
import json
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

MOTOR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MOTOR))
CAMPOS = ("numeros_guia", "fecha", "choferes", "ruts_chofer", "patentes_tracto", "patentes_rampla")


def informe(raiz: Path, dataset: Path, etiqueta: str) -> dict:
    from atlas_core.reporte_viajes import generar_reporte_viajes
    carpeta = raiz / "entrada_historica"
    carpeta.mkdir(parents=True, exist_ok=True)
    propio = carpeta / "dataset.csv"
    if dataset.resolve() != propio.resolve():
        shutil.copy2(dataset, propio)
    salida = carpeta / f"reporte_{etiqueta}"
    generar_reporte_viajes(propio, salida, carpeta_catalogos=raiz / "catalogos_privados")
    viajes = []
    for archivo in salida.rglob("viajes.csv"):
        texto = archivo.read_text(encoding="utf-8-sig")
        viajes.extend(csv.DictReader(texto.splitlines(), delimiter=";" if ";" in texto.splitlines()[0] else ","))
    return {"dataset": str(propio), "viajes": [{k: v for k, v in x.items() if k in CAMPOS} for x in viajes]}


def procesar(raiz: Path, rut: str, nombre: str, tracto: str, rampla: str, fecha: str) -> dict:
    import atlas_core.procesamiento_masivo as procesamiento
    catalogos = raiz / "catalogos_privados"
    rut_visible = f"{int(rut[:-1]):,}".replace(",", ".") + f"-{rut[-1]}"
    datos = {"número de guía": "900002", "número de transporte": "0000900002", "cliente": "No encontrado",
             "obra destino": "OBRA PRUEBA RETIRO", "chofer": nombre, "RUT del chofer": rut_visible,
             "patente del tracto": tracto, "patente del carro": rampla, "fecha": fecha}
    carpeta = raiz / "entrada_historica"
    guia = carpeta / "guia_900002.jpg"
    guia.parent.mkdir(parents=True, exist_ok=True)
    guia.write_bytes(b"\xff\xd8\xff\xd9")  # el OCR está simulado: el contenido no se lee
    with patch.object(procesamiento, "leer_texto_imagen", return_value=[f"FECHA {fecha}", "DESPACHAR A CALLE UNO 100"]), \
            patch.object(procesamiento, "leer_bloques_imagen", return_value=[]), \
            patch.object(procesamiento, "extraer_datos", return_value=datos):
        fila = procesamiento.procesar_archivo(guia, carpeta_catalogos=catalogos, proveedor_rutas=object(),
                                              recolector_decisiones=lambda _d: None)
    procesamiento._escribir_filas(carpeta / "dataset.csv", [fila])  # fila documental tal cual
    resultado = informe(raiz, carpeta / "dataset.csv", "antes")
    resultado["fila"] = {k: fila.get(k) for k in ("fecha", "patente_tracto", "patente_rampla")}
    return resultado


if __name__ == "__main__":
    modo, *args = sys.argv[1:]
    if modo == "procesar":
        r = procesar(Path(args[0]), *args[1:6])
    else:
        r = informe(Path(args[0]), Path(args[1]), args[2])
    print(json.dumps(r, ensure_ascii=False, default=str))
