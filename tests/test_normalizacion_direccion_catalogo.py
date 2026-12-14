"""P0 14/12/2026 -- normalización de la calle de las direcciones del catálogo
y texto de catálogo vs texto geocodificable en el reintento de rutas.

Casos reales (CASA e05dd60):
- 463990: decisión humana «AV CENTRAL 8260» (LO ESPEJO); el catálogo tiene el
  destino CONFIRMADO «AV, CENTRAL 8260» con la coordenada INE exacta, pero la
  calle se tomaba antes de la primera coma («AV», sin numeración) y el destino
  quedaba fuera del índice de identidad: la ruta se geocodificaba y caía en el
  número 6762 de la misma avenida (~830 m).
- 484834: decisión humana «CERRO SAN LUIS 9890 B SANTIAGO» (QUILICURA); el
  reintento del PULL quitaba «SANTIAGO» ANTES de buscar en el catálogo, cuyo
  registro conserva esa escritura, y terminaba geocodificando.
"""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone

import pytest

from atlas_core import reintento_rutas_pendientes as rr
from atlas_core.catalogo_destinos import _clave_fisica_destino, calle_de_direccion_catalogo, normalizar_nombre_destino
from atlas_core.catalogo_plantas import CatalogoPlantas, EstadoCalidad
from atlas_core.destino_operacional import RUTA_CALCULADA, TIPO, calcular_ruta_operacional, ubicacion_destino_catalogo
from atlas_core.identidad_destino import IndiceIdentidadDestinos
from atlas_core.procesamiento_masivo import COLUMNAS
from atlas_core.recalculo_ruta_planta import CLAVE_RUTA_OPERACIONAL
from atlas_core.rutas.modelos import Coordenadas, EstadoRuta, ResultadoRuta
from atlas_core.rutas.proveedor import ProveedorRutasSimulado

T0 = datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc)
CENTRAL_8260 = (-33.522351, -70.697333)
CERRO_SAN_LUIS_9890 = (-33.330986, -70.725284)
GALVARINO_8501 = (-33.342163, -70.70097)


@pytest.fixture(autouse=True)
def _entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.delenv("ATLAS_CLOUD_MOTOR_TOKEN", raising=False)
    monkeypatch.delenv("ATLAS_CLOUD_MOTOR_URL", raising=False)


class Proveedor(ProveedorRutasSimulado):
    """Registra el punto pedido; no sabe geocodificar (si se geocodifica, falla)."""

    def __init__(self):
        super().__init__(resultado_ruta=ResultadoRuta(EstadoRuta.RUTA_CALCULADA, 29.7775, 30.0, ""))
        self.destinos: list[Coordenadas] = []

    def calcular_ruta(self, origen, destino, perfil):
        self.destinos.append(destino)
        return super().calcular_ruta(origen, destino, perfil)


def _destino(destino_id, direccion, comuna, punto, *, estado="CONFIRMADO"):
    return {
        "destino_id": destino_id, "cliente_id": "", "nombre_destino": direccion,
        "nombre_normalizado": normalizar_nombre_destino(direccion),
        "codigo_destino": "", "direccion": direccion, "comuna": comuna, "region": "Metropolitana", "pais": "CHILE",
        "latitud": punto[0] if punto else None, "longitud": punto[1] if punto else None, "aliases": [],
        "estado_calidad": estado, "estado_vigencia": "ACTIVO", "fuente": "PRUEBA", "observacion": "",
        "fecha_creacion": "2026-10-28T00:00:00+00:00", "fecha_modificacion": "2026-10-28T00:00:00+00:00",
    }


DESTINOS = [
    _destino("a0ea1553-2724-4029-963d-db0000000001", "AV, CENTRAL 8260", "LO ESPEJO", CENTRAL_8260),
    _destino("47abd2a9-2724-4029-963d-db0000000002", "CERRO SAN LUIS 9890 B SANTIAGO", "QUILICURA", CERRO_SAN_LUIS_9890),
    _destino("3cc01911-1517-443a-928f-c00c11f8bea2", "GALVARINO 8501", "QUILICURA", GALVARINO_8501),
]


def _catalogos(carpeta, destinos=DESTINOS):
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "destinos_maestros.json").write_text(
        json.dumps({"version_formato": 1, "destinos": destinos}, ensure_ascii=False), encoding="utf-8")
    return CatalogoPlantas(carpeta / "plantas.json").crear(
        nombre="AZA COLINA", direccion="AV. PDTE. EDUARDO FREI MONTALVA 18500, COLINA", comuna="COLINA",
        latitud=-33.137558, longitud=-70.665977, pais="CHILE", fuente="PRUEBA", region="RM",
        estado_calidad=EstadoCalidad.CONFIRMADA)


# ---------------------------------------------------------------- normalización
@pytest.mark.parametrize("direccion, esperado", [
    ("AV, CENTRAL 8260", "AV CENTRAL 8260"),
    ("VISTA CLARA, 2351", "VISTA CLARA 2351"),
    ("AV. FORESTAL, MANZANA 1 1014, CORONEL, CHILE", "AV. FORESTAL MANZANA 1 1014"),
    # Sin cambios respecto de la regla anterior:
    ("GALVARINO 8501, QUILICURA, CHILE", "GALVARINO 8501"),
    ("VISTA CLARA 2351, CERRILLOS, REGIÓN METROPOLITANA, CHILE", "VISTA CLARA 2351"),
    ("HELSINSKI 5810 LA REINA SANTIAGO", "HELSINSKI 5810 LA REINA SANTIAGO"),
    ("CAM. EL NOVICIADO, LAMPA", "CAM. EL NOVICIADO"),
    ("CAM. EL NOVICIADO", "CAM. EL NOVICIADO"),
    ("", ""),
    # Segmentos previos sólo territoriales: la calle es el segmento numerado.
    ("QUILICURA, GALVARINO 8501", "GALVARINO 8501"),
])
def test_calle_de_direccion_catalogo(direccion, esperado):
    assert calle_de_direccion_catalogo(direccion) == esperado


def test_clave_fisica_une_la_calle_partida_por_coma():
    class D:
        direccion, comuna = "AV, CENTRAL 8260", "LO ESPEJO"

    class E:
        direccion, comuna = "AV CENTRAL 8260, LO ESPEJO, CHILE", "LO ESPEJO"

    assert _clave_fisica_destino(D) == _clave_fisica_destino(E)


# ----------------------------------------------------- identidad en el catálogo
def test_destino_con_coma_entra_al_indice_y_conserva_su_comuna(tmp_path):
    carpeta = tmp_path / "catalogos_privados"
    _catalogos(carpeta)
    ubicacion = ubicacion_destino_catalogo("AV CENTRAL 8260", "LO ESPEJO", carpeta_catalogos=carpeta)
    assert ubicacion is not None and ubicacion["destino_id"].startswith("a0ea1553")
    assert (float(ubicacion["latitud_entrega"]), float(ubicacion["longitud_entrega"])) == CENTRAL_8260
    # La misma calle y número en otra comuna nunca es este destino.
    assert ubicacion_destino_catalogo("AV CENTRAL 8260", "SAN MIGUEL", carpeta_catalogos=carpeta) is None
    # Otro número de la misma calle tampoco.
    assert ubicacion_destino_catalogo("AV CENTRAL 6762", "LO ESPEJO", carpeta_catalogos=carpeta) is None


def test_destino_con_coma_y_otro_registro_del_mismo_punto_no_crea_ambiguedad(tmp_path):
    carpeta = tmp_path / "catalogos_privados"
    _catalogos(carpeta, DESTINOS + [_destino("0e0e0e0e-0000-4000-8000-000000000003", "AV CENTRAL 8260, LO ESPEJO, CHILE", "LO ESPEJO",
                                             (CENTRAL_8260[0] + 0.0002, CENTRAL_8260[1]))])
    indice = IndiceIdentidadDestinos.desde_carpeta(carpeta)
    assert len(indice.puntos_confirmados("AV CENTRAL 8260", "LO ESPEJO")) == 1


def test_destino_con_coma_y_otro_punto_distante_se_abstiene(tmp_path):
    carpeta = tmp_path / "catalogos_privados"
    _catalogos(carpeta, DESTINOS + [_destino("0e0e0e0e-0000-4000-8000-000000000003", "AV CENTRAL 8260, LO ESPEJO, CHILE", "LO ESPEJO",
                                             (-33.515397, -70.693537))])
    assert ubicacion_destino_catalogo("AV CENTRAL 8260", "LO ESPEJO", carpeta_catalogos=carpeta) is None


# ----------------------------------------- texto de catálogo vs geocodificable
def test_catalogo_se_consulta_con_la_direccion_confirmada_y_no_se_geocodifica(tmp_path):
    carpeta = tmp_path / "catalogos_privados"
    planta = _catalogos(carpeta)
    proveedor = Proveedor()
    ruta = calcular_ruta_operacional(
        {"planta_origen_id": planta.planta_id}, "CERRO SAN LUIS 9890 B SANTIAGO", "QUILICURA",
        carpeta_catalogos=carpeta, proveedor_rutas=proveedor, proveedor_rutas_fallback=proveedor,
        texto_geocodificable="CERRO SAN LUIS 9890 B")
    assert ruta["estado_ruta"] == RUTA_CALCULADA
    assert proveedor.llamadas_geocodificacion == 0
    assert (proveedor.destinos[-1].latitud, proveedor.destinos[-1].longitud) == CERRO_SAN_LUIS_9890


def test_texto_geocodificable_es_respaldo_de_la_identidad(tmp_path):
    """Catálogo sin la etiqueta de ciudad, confirmado con ella: como antes, el
    texto recortado encuentra el destino."""
    carpeta = tmp_path / "catalogos_privados"
    planta = _catalogos(carpeta, [_destino("0e0e0e0e-0000-4000-8000-000000000004", "PANAMERICANA NORTE 22650", "LAMPA", (-33.28, -70.73))])
    proveedor = Proveedor()
    ruta = calcular_ruta_operacional(
        {"planta_origen_id": planta.planta_id}, "PANAMERICANA NORTE 22650 SANTIAGO", "LAMPA",
        carpeta_catalogos=carpeta, proveedor_rutas=proveedor, proveedor_rutas_fallback=proveedor,
        texto_geocodificable="PANAMERICANA NORTE 22650")
    assert ruta["estado_ruta"] == RUTA_CALCULADA
    assert proveedor.llamadas_geocodificacion == 0


# ------------------------------------------------------- reintento del PULL
CASOS = [
    ("463990.pdf", "463990", "AV CENTRAL 8260", "LO ESPEJO", CENTRAL_8260),
    ("484834.jpeg", "484834", "CERRO SAN LUIS 9890 B SANTIAGO", "QUILICURA", CERRO_SAN_LUIS_9890),
]


@pytest.fixture
def raiz(tmp_path):
    actual = tmp_path / "operacion" / "actual"
    actual.mkdir(parents=True)
    planta = _catalogos(tmp_path / "catalogos_privados")
    filas = []
    for archivo, guia, direccion, _comuna, _p in CASOS:
        fila = {c: "" for c in COLUMNAS}
        fila.update(archivo=archivo, numero_guia=guia, numero_transporte=f"T{guia}", despachar_a_crudo=direccion,
                    estado_procesamiento="OK", planta_origen_id=planta.planta_id, planta_origen_nombre="AZA COLINA",
                    estado_ruta="REQUIERE_REVISION", motivo_ruta="MULTIPLES_UBICACIONES_DISPERSAS(5)",
                    metricas_procesamiento_json="{}")
        filas.append(fila)
    with (actual / "analisis_completo_guias.csv").open("w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUMNAS, delimiter=";")
        escritor.writeheader()
        escritor.writerows(filas)
    ledger = {"schema_version": 1, "aplicaciones": [
        {"decision_id": f"D-{g}", "tipo": TIPO, "accion": "CORREGIR_DESTINO_OPERACIONAL", "actor": "B1",
         "confirmado_por": "JAVIER_DESKTOP", "documento": {"archivo": a, "numero_guia": g, "numero_transporte": f"T{g}"},
         "destino_operacional": {"direccion": d, "comuna": c},
         "ruta_operacional": {"estado_ruta": "PENDIENTE", "motivo": "MULTIPLES_UBICACIONES_DISPERSAS(5)"},
         "conservar_estado_operacional": False}
        for a, g, d, c, _p in CASOS]}
    (actual / "decisiones_aplicadas.json").write_text(json.dumps(ledger), encoding="utf-8")
    return tmp_path


def test_reintento_recupera_destinos_humanos_con_la_coordenada_del_catalogo(raiz):
    ledger_antes = (raiz / "operacion/actual/decisiones_aplicadas.json").read_bytes()
    proveedor = Proveedor()
    resultado = rr.reintentar_rutas_destino_humano(
        raiz_atlas=raiz, proveedor_rutas=proveedor, proveedor_rutas_fallback=proveedor, reloj=lambda: T0)
    assert {r["numero_guia"] for r in resultado["recalculadas"]} == {"463990", "484834"}
    assert not resultado["fallidas"] and not resultado["abstenciones"]
    assert proveedor.llamadas_geocodificacion == 0
    assert {(d.latitud, d.longitud) for d in proveedor.destinos} == {CENTRAL_8260, CERRO_SAN_LUIS_9890}
    # Nunca toca el ledger (decisiones humanas intactas).
    assert (raiz / "operacion/actual/decisiones_aplicadas.json").read_bytes() == ledger_antes
    with (raiz / "operacion/actual/analisis_completo_guias.csv").open(encoding="utf-8-sig", newline="") as f:
        filas = {r["numero_guia"]: r for r in csv.DictReader(f, delimiter=";")}
    registro = json.loads(filas["484834"]["metricas_procesamiento_json"])[CLAVE_RUTA_OPERACIONAL]
    assert registro["direccion"] == "CERRO SAN LUIS 9890 B SANTIAGO"


def test_intento_fallido_con_la_normalizacion_anterior_se_reintenta_una_vez(raiz, monkeypatch):
    """Caso real CASA 14/12: la pasada de las 10:38 (código e05dd60) registró
    463990 como fallida con la huella del entorno vigente; sin un cambio de
    VERSION el reintento la consideraba SIN_EVIDENCIA_NUEVA para siempre y la
    corrección instalada nunca la alcanzaba."""
    assert rr.VERSION >= 2  # la normalización de 14/12 cuenta como evidencia nueva
    dataset = raiz / "operacion/actual/analisis_completo_guias.csv"
    with monkeypatch.context() as m:
        m.setattr(rr, "VERSION", rr.VERSION - 1)
        huella_anterior = rr.huella_entorno(raiz)
    with dataset.open(encoding="utf-8-sig", newline="") as f:
        filas = list(csv.DictReader(f, delimiter=";"))
    for fila, (_a, guia, direccion, comuna, _p) in zip(filas, CASOS):
        fila["metricas_procesamiento_json"] = json.dumps({rr.CLAVE_INTENTOS: {
            "decision_id": f"D-{guia}", "direccion": direccion, "comuna": comuna,
            "ultimo_intento": "2026-12-14T13:38:14+00:00", "ultimo_motivo": "MULTIPLES_UBICACIONES_DISPERSAS(5)",
            "huella_entorno": huella_anterior, "version": rr.VERSION - 1}})
    with dataset.open("w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUMNAS, delimiter=";")
        escritor.writeheader()
        escritor.writerows(filas)
    proveedor = Proveedor()
    # Con la misma VERSION no habría evidencia nueva...
    with monkeypatch.context() as m:
        m.setattr(rr, "VERSION", rr.VERSION - 1)
        sin_cambio = rr.reintentar_rutas_destino_humano(
            raiz_atlas=raiz, proveedor_rutas=proveedor, proveedor_rutas_fallback=proveedor, reloj=lambda: T0,
            aplicar=False)
    assert not sin_cambio["recalculadas"] and not sin_cambio["fallidas"]
    # ...con la VERSION actual cada intento previo se repite una vez.
    resultado = rr.reintentar_rutas_destino_humano(
        raiz_atlas=raiz, proveedor_rutas=proveedor, proveedor_rutas_fallback=proveedor, reloj=lambda: T0)
    assert {r["numero_guia"] for r in resultado["recalculadas"]} == {"463990", "484834"}
    assert proveedor.llamadas_geocodificacion == 0
