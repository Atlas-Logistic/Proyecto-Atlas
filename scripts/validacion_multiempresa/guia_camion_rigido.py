"""SOLO PRUEBA: guía de un chofer con camión rígido, de punta a punta, sobre una COPIA sintética.

Lo invoca ``validar_asignacion_rigido_p0.py`` con la raíz copiada de la empresa
(catálogos ya escritos por el Desktop empaquetado). Procesa una guía con el
procesamiento real del Motor (sólo el OCR está simulado: la guía trae el rígido
leído con un carácter cercano en el campo del tracto y ninguna rampla), aplica
la regla de asignación vigente y genera el informe de viajes. Imprime una línea
JSON con lo observado; nunca toca otra raíz.

    python guia_camion_rigido.py <raiz copia> <rut> <nombre> <patente rígido> <lectura OCR>
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from unittest.mock import patch

MOTOR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MOTOR))


def main(raiz: Path, rut: str, nombre: str, patente: str, lectura: str) -> dict:
    import atlas_core.procesamiento_masivo as procesamiento
    from atlas_core.equipo_operacional import equipo_por_asignacion_vigente
    from atlas_core.catalogo_vehiculos import cargar_catalogo_vehiculos
    from atlas_core.reporte_viajes import generar_reporte_viajes

    catalogos = raiz / "catalogos_privados"
    rut_visible = f"{int(rut[:-1]):,}".replace(",", ".") + f"-{rut[-1]}"
    datos = {"número de guía": "900001", "número de transporte": "0000900001", "cliente": "No encontrado",
             "obra destino": "OBRA PRUEBA RIGIDO", "chofer": nombre, "RUT del chofer": rut_visible,
             "patente del tracto": lectura, "patente del carro": "No encontrado", "fecha": "10-12-2026"}
    guia = raiz / f"entrada_prueba_{lectura}" / "guia_900001.jpg"
    guia.parent.mkdir(parents=True, exist_ok=True)
    guia.write_bytes(b"\xff\xd8\xff\xd9")  # el OCR está simulado: el contenido no se lee
    decisiones: list[dict] = []
    with patch.object(procesamiento, "leer_texto_imagen", return_value=["FECHA 10-12-2026", "DESPACHAR A CALLE UNO 100"]), \
            patch.object(procesamiento, "leer_bloques_imagen", return_value=[]), \
            patch.object(procesamiento, "extraer_datos", return_value=datos):
        fila = procesamiento.procesar_archivo(guia, carpeta_catalogos=catalogos, proveedor_rutas=object(),
                                              recolector_decisiones=decisiones.extend)
    choferes = json.loads((catalogos / "choferes.json").read_text(encoding="utf-8-sig"))
    vehiculos = cargar_catalogo_vehiculos(catalogos / "vehiculos.json").vehiculos
    equipo = equipo_por_asignacion_vigente(fila, choferes=choferes, vehiculos=vehiculos, choferes_operacionales={})
    # Informe de viajes con la fila tal como la deja el procesamiento + la corrección de la asignación vigente.
    operacional = dict(fila)
    for campo, cambio in equipo.items():
        operacional[campo] = cambio["valor_operacional"]
    dataset = raiz / f"entrada_prueba_{lectura}" / "dataset.csv"
    procesamiento._escribir_filas(dataset, [operacional])  # el mismo escritor del dataset oficial
    salida = raiz / f"entrada_prueba_{lectura}" / "reporte"
    reporte = generar_reporte_viajes(dataset, salida, carpeta_catalogos=catalogos)
    viajes = []
    for archivo in salida.rglob("viajes.csv"):
        texto = archivo.read_text(encoding="utf-8-sig")
        viajes.extend(csv.DictReader(texto.splitlines(), delimiter=";" if ";" in texto.splitlines()[0] else ","))
    motivos = str(fila.get("motivos_revision_documento", ""))
    return {
        "fila": {k: fila.get(k) for k in ("numero_guia", "fecha", "rut_chofer", "chofer", "patente_tracto", "patente_rampla")},
        "motivos_revision": motivos,
        "decisiones": [{k: d.get(k) for k in ("campo", "tipo", "valor")} for d in decisiones],
        "equipo_vigente": equipo,
        "reporte": {k: v for k, v in (reporte or {}).items() if isinstance(v, (str, int, float, bool))},
        "viajes": [{k: v for k, v in x.items() if k in ("numeros_guia", "fecha", "choferes", "ruts_chofer", "patentes_tracto", "patentes_rampla", "estado")} for x in viajes],
        "sin_rampla_exigida": "RAMPLA" not in motivos.upper() and not [d for d in decisiones if d.get("campo") == "patente_rampla"],
    }


if __name__ == "__main__":
    raiz_, rut_, nombre_, patente_, lectura_ = sys.argv[1:6]
    print(json.dumps(main(Path(raiz_), rut_, nombre_, patente_, lectura_), ensure_ascii=False, default=str))
