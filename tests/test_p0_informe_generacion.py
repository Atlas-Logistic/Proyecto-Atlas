"""P0 optimizar generación del informe (sintético).

Lo que se reutiliza dentro de UNA generación (catálogo de vehículos, ledger,
índices por RUT, por archivo con destino decidido y por identidad documental,
y derivados de ruta/entregas por viaje) da exactamente el mismo resultado
que recalcularlo, y nada se arrastra a la generación siguiente.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

from atlas_core import catalogo_vehiculos
from atlas_core.atlas_ia import evidencia_dominios
from atlas_core.atlas_ia.evidencia_dominios import _cargar_decisiones_aplicadas, convergencia_vehiculo
from atlas_core.catalogo_vehiculos import TipoVehiculo, cargar_catalogo_vehiculos, confirmar_vehiculo
from atlas_core.destino_operacional import TIPO, archivos_con_destino_decidido, destino_vigente
from atlas_core.gestor_viajes import Viaje
from atlas_core.reporte_viajes import generar_reporte_viajes
from tests.test_acciones_operacionales import RUT_ACTIVO, _fila, entorno  # noqa: F401 -- fixture

RUT = "14.293.816-2"
FECHA = datetime(2026, 9, 21, tzinfo=timezone.utc)


# ------------------------------------------------------------ convergencia


def _catalogo(tmp_path, *patentes):
    carpeta = tmp_path / "catalogos"
    carpeta.mkdir()
    (carpeta / "vehiculos.json").write_text(json.dumps({"version": 1, "vehiculos": []}), encoding="utf-8")
    for patente in patentes:
        confirmar_vehiculo(carpeta / "vehiculos.json", patente=patente, tipo=TipoVehiculo.CARRO, actor="TEST",
                           fuente_decision="TEST", fecha=FECHA, rut_chofer_asociado=RUT)
    return carpeta


def test_convergencia_con_insumos_precargados_equivale_a_leerlos(tmp_path):
    carpeta = _catalogo(tmp_path, "JB8529")
    filas = [{"numero_guia": "1", "numero_transporte": "T-1", "rut_chofer": RUT, "patente_rampla": valor}
             for valor in ("JBH529", "ZZ0000")]
    vehiculos = tuple(cargar_catalogo_vehiculos(carpeta / "vehiculos.json").homologables())
    decisiones = tuple(_cargar_decisiones_aplicadas(carpeta))
    for valor in ("JBH529", "ZZ0000", "JB8529"):
        argumentos = dict(campo="patente_rampla", valor_documental=valor, rut_chofer=RUT, numero_transporte="T-1",
                          filas=filas, carpeta_catalogos=carpeta)
        assert convergencia_vehiculo(**argumentos) == convergencia_vehiculo(
            **argumentos, vehiculos_homologables=vehiculos, decisiones_aplicadas=decisiones)


# ------------------------------------------------------------- informe


def _generar(entorno, carpeta):  # noqa: F811
    return generar_reporte_viajes(entorno["dataset"], carpeta, carpeta_catalogos=entorno["cat"],
                                  ruta_ledger=entorno["actual"] / "decisiones_aplicadas.json")


def test_informe_lee_ledger_y_catalogo_una_vez_por_generacion(entorno, tmp_path, monkeypatch):  # noqa: F811
    # Dos guías con una patente OCR fuera del catálogo: la convergencia se
    # evalúa por cada una, pero el ledger y el catálogo se leen una vez.
    import csv
    from atlas_core.procesamiento_masivo import COLUMNAS
    with entorno["dataset"].open("w", newline="", encoding="utf-8-sig") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";")
        escritor.writeheader()
        escritor.writerows([_fila("500001", patente_tracto="KN543G"),
                            _fila("500002", patente_tracto="KN5A39", numero_transporte="0000900002")])
    cuenta = {"ledger": 0, "catalogo": 0, "convergencia": 0}
    leer_ledger, leer_catalogo = evidencia_dominios._cargar_decisiones_aplicadas, cargar_catalogo_vehiculos
    original_convergencia = evidencia_dominios.convergencia_vehiculo

    def contar_ledger(*a, **k):
        cuenta["ledger"] += 1
        return leer_ledger(*a, **k)

    def contar_catalogo(*a, **k):
        cuenta["catalogo"] += 1
        return leer_catalogo(*a, **k)

    def contar_convergencia(*a, **k):
        cuenta["convergencia"] += 1
        return original_convergencia(*a, **k)
    monkeypatch.setattr(evidencia_dominios, "_cargar_decisiones_aplicadas", contar_ledger)
    monkeypatch.setattr(catalogo_vehiculos, "cargar_catalogo_vehiculos", contar_catalogo)
    monkeypatch.setattr(evidencia_dominios, "convergencia_vehiculo", contar_convergencia)

    _generar(entorno, tmp_path / "r1")
    assert cuenta["convergencia"] >= 2, cuenta
    assert cuenta["ledger"] == 1, cuenta
    # Ninguna lectura sobrevive a la generación: la siguiente vuelve a leer.
    _generar(entorno, tmp_path / "r2")
    assert cuenta["ledger"] == 2, cuenta


def test_informe_refleja_un_cambio_del_ledger_entre_generaciones(entorno, tmp_path):  # noqa: F811
    _generar(entorno, tmp_path / "antes")
    ruta = entorno["actual"] / "decisiones_aplicadas.json"
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos["aplicaciones"].append({
        "tipo": TIPO, "decision_id": "d-1", "actor": "JAVIER_DESKTOP",
        "documento": {"archivo": "500001.jpeg", "numero_guia": "500001", "numero_transporte": "0000900001"},
        "destino_operacional": {"direccion": "AVENIDA NUEVA 123", "comuna": "RENCA"},
        "ruta_operacional": None})
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    _generar(entorno, tmp_path / "despues")

    def viajes(nombre):
        import csv
        with (tmp_path / nombre / "viajes.csv").open(encoding="utf-8-sig", newline="") as archivo:
            return {f["numero_transporte"]: f for f in csv.DictReader(archivo, delimiter=";")}
    assert "AVENIDA NUEVA 123" not in json.dumps(viajes("antes"), ensure_ascii=False)
    assert "AVENIDA NUEVA 123" in json.dumps(viajes("despues"), ensure_ascii=False)


# ---------------------------------------------------- destino por índice


def test_indice_de_destino_decidido_no_cambia_destino_vigente():
    def decision(archivo, guia, transporte, direccion):
        return {"tipo": TIPO, "decision_id": f"d-{archivo}-{direccion}",
                "documento": {"archivo": archivo, "numero_guia": guia, "numero_transporte": transporte},
                "destino_operacional": {"direccion": direccion, "comuna": "RENCA"}}
    folio = {"tipo": "CORRECCION_DOCUMENTAL_OPERADOR", "accion": "CORREGIR_NUMERO_GUIA", "campo": "numero_guia",
             "actor": "JAVIER_DESKTOP", "valor_documental": "100", "valor_corregido": "101",
             "documento": {"archivo": "a.jpeg", "numero_guia": "101", "numero_transporte": "T1"}}
    ledger = {"aplicaciones": [
        decision("a.jpeg", "100", "T1", "CALLE VIEJA 1"), folio, decision("b.jpeg", "200", "T2", "CALLE B 2"),
        {"tipo": TIPO, "documento": {"archivo": "c.jpeg"}}, "basura", {"tipo": "OTRO"},
    ]}
    indice = archivos_con_destino_decidido(ledger)
    assert indice == {"a.jpeg", "b.jpeg"}
    filas = [{"archivo": "a.jpeg", "numero_guia": "101", "numero_transporte": "T1"},
             {"archivo": "a.jpeg", "numero_guia": "100", "numero_transporte": "T1"},
             {"archivo": "b.jpeg", "numero_guia": "200", "numero_transporte": "T2"},
             {"archivo": "c.jpeg", "numero_guia": "300", "numero_transporte": "T3"},
             {"archivo": "z.jpeg", "numero_guia": "900", "numero_transporte": "T9"}]
    for fila in filas:
        assert destino_vigente(fila, ledger, archivos_con_decision=indice) == destino_vigente(fila, ledger)
    assert destino_vigente(filas[0], ledger)["direccion"] == "CALLE VIEJA 1"  # sigue la corrección de folio
    assert archivos_con_destino_decidido({"aplicaciones": "no-lista"}) == frozenset()


# ------------------------------------------------- derivados por viaje


def test_derivados_del_viaje_se_recalculan_si_cambian_sus_documentos():
    a, b = SimpleNamespace(n=1), SimpleNamespace(n=2)
    viaje = Viaje(viaje_id="v", numero_transporte="T", fecha="", documentos=[a])
    llamadas = []

    def calcular():
        llamadas.append(1)
        return [d.n for d in viaje.documentos]
    assert viaje._derivado("x", calcular) == [1]
    assert viaje._derivado("x", calcular) == [1] and len(llamadas) == 1
    viaje.documentos.append(b)
    assert viaje._derivado("x", calcular) == [1, 2] and len(llamadas) == 2
    viaje.documentos = [b]
    assert viaje._derivado("x", calcular) == [2] and len(llamadas) == 3
    # La memoria no es un campo del viaje: igualdad y representación intactas.
    gemelo = Viaje(viaje_id="v", numero_transporte="T", fecha="", documentos=[b])
    assert viaje == gemelo and repr(viaje) == repr(gemelo)
