"""P0 11/12/2026 -- pendientes técnicos de cálculo de rutas (CASA ce969ed).

Casos reales:
- 493358/493359/493368 (CAMINO A MELIPILLA 10800, MAIPU): confirmados por la
  edición integral de la ficha B1 (lote). El lote corre en una copia sin la
  base territorial INE y la ruta quedó MULTIPLES_UBICACIONES_DISPERSAS(2);
  con la base se calcula (34,36 km).
- 473425 (SIN_CONEXION al confirmar) y 483668 (antes de la regla «Santiago»):
  ruta del destino humano congelada PENDIENTE, nunca reintentada.
- 484902/492420 (PROVEEDOR_NO_DISPONIBLE / SIN_CONEXION) y 484015/484016/
  484099 (determinista sin primer intento): la cola técnica sólo se reintenta
  en una reconciliación global que ya nadie ejecuta.
- 492251/492252: dirección confirmada «PANAMERICANA NORTE 22650 SANTIAGO»
  (etiqueta de ciudad del documento) -> no se geocodificaba.
- 485242 (SANTA ISABEL 585, dos puntos confirmados) y 485469 (GALVARINO 8501,
  confirmado y pendiente a ~3,5 km): abstención, nunca se elige un punto.
"""
from __future__ import annotations

import csv
import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from atlas_core import reintento_rutas_pendientes as rr
from atlas_core.catalogo_plantas import CatalogoPlantas, EstadoCalidad
from atlas_core.destino_operacional import RUTA_CALCULADA, TIPO, proyectar_destino
from atlas_core.procesamiento_masivo import COLUMNAS
from atlas_core.recalculo_ruta_planta import CLAVE_AUDITORIA, CLAVE_RUTA_OPERACIONAL
from atlas_core.rutas.modelos import EstadoRuta, ResultadoRuta
from atlas_core.rutas.proveedor import ProveedorRutasSimulado

FIXTURE_INE = Path(__file__).parent / "fixtures" / "ine_rm_muestra.csv"
T0 = datetime(2026, 12, 11, 15, 0, tzinfo=timezone.utc)
VISTA_CLARA = (-33.524258, -70.7149958)
SANTA_ISABEL_A = (-33.310665, -70.737609)
SANTA_ISABEL_B = (-33.307635, -70.733135)
GALVARINO_CONFIRMADO = (-33.342163, -70.70097)
GALVARINO_PENDIENTE = (-33.370934, -70.716168)


@pytest.fixture(autouse=True)
def _entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.delenv("ATLAS_CLOUD_MOTOR_TOKEN", raising=False)
    monkeypatch.delenv("ATLAS_CLOUD_MOTOR_URL", raising=False)


class Proveedor(ProveedorRutasSimulado):
    def __init__(self, distancia=17.4211):
        super().__init__(resultado_ruta=ResultadoRuta(EstadoRuta.RUTA_CALCULADA, distancia, 21.5, ""))
        self.rutas = 0

    def calcular_ruta(self, origen, destino, perfil):
        self.rutas += 1
        return super().calcular_ruta(origen, destino, perfil)


def _destino(direccion, comuna, punto, *, estado="CONFIRMADO"):
    return {
        "destino_id": str(uuid.uuid4()), "cliente_id": "", "nombre_destino": direccion.split(",")[0],
        "nombre_normalizado": direccion.split(",")[0], "codigo_destino": "", "direccion": direccion,
        "comuna": comuna, "region": "REGIÓN METROPOLITANA", "pais": "CHILE",
        "latitud": punto[0] if punto else None, "longitud": punto[1] if punto else None, "aliases": [],
        "estado_calidad": estado, "estado_vigencia": "ACTIVO", "fuente": "PRUEBA", "observacion": "",
        "fecha_creacion": "2026-08-04T00:00:00+00:00", "fecha_modificacion": "2026-08-04T00:00:00+00:00",
    }


def _fila(**valores):
    fila = {c: "" for c in COLUMNAS}
    fila.update(valores)
    return fila


CASOS = [
    # archivo, guía, destino humano, comuna, ruta del ledger
    ("492111.jpeg", "492111", "VISTA CLARA 2351", "CERRILLOS",
     {"estado_ruta": "PENDIENTE", "motivo": "GEOCODIFICACION_CONTRADICE_COMUNA_CONFIRMADA"}),
    ("485242.jpeg", "485242", "SANTA ISABEL 585", "LAMPA", {"estado_ruta": "PENDIENTE"}),
    ("485469.jpeg", "485469", "GALVARINO 8501", "QUILICURA", {"estado_ruta": "PENDIENTE"}),
    ("492251.jpeg", "492251", "PANAMERICANA NORTE 22650 SANTIAGO", "LAMPA",
     {"estado_ruta": "PENDIENTE", "motivo": "SIN_CONEXION"}),
]


@pytest.fixture
def raiz(tmp_path):
    actual = tmp_path / "operacion" / "actual"
    actual.mkdir(parents=True)
    catalogos = tmp_path / "catalogos_privados"
    catalogos.mkdir()
    renca = CatalogoPlantas(catalogos / "plantas.json").crear(
        nombre="AZA RENCA", direccion="LA UNIÓN 3070", comuna="RENCA", latitud=-33.401595, longitud=-70.685226,
        punto_ruteo_latitud=-33.399989, punto_ruteo_longitud=-70.687632, pais="CHILE", fuente="PRUEBA",
        region="RM", estado_calidad=EstadoCalidad.CONFIRMADA)
    destinos = [
        _destino("VISTA CLARA 2351, CERRILLOS, REGIÓN METROPOLITANA, CHILE", "CERRILLOS", VISTA_CLARA),
        _destino("SANTA ISABEL 585, LAMPA, CHILE", "LAMPA", SANTA_ISABEL_A),
        _destino("SANTA ISABEL 585", "LAMPA", SANTA_ISABEL_B),
        _destino("GALVARINO 8501", "QUILICURA", GALVARINO_CONFIRMADO),
        _destino("GALVARINO 8501, QUILICURA, CHILE", "QUILICURA", GALVARINO_PENDIENTE, estado="PENDIENTE"),
    ]
    (catalogos / "destinos_maestros.json").write_text(
        json.dumps({"version_formato": 1, "destinos": destinos}, ensure_ascii=False), encoding="utf-8")
    comunes = dict(estado_procesamiento="OK", planta_origen_id=renca.planta_id, planta_origen_nombre="AZA RENCA",
                   indicador_revision="OK", estado_documental="OK", estado_ruta="RUTA_CALCULADA",
                   distancia_km="12.5", motivo_ruta="", estado_operacional="OK", metricas_procesamiento_json="{}")
    filas = [_fila(archivo=a, numero_guia=g, numero_transporte=f"T{g}", despachar_a_crudo=d + " OCR", **comunes)
             for a, g, d, _c, _r in CASOS]
    with (actual / "analisis_completo_guias.csv").open("w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUMNAS, delimiter=";")
        escritor.writeheader()
        escritor.writerows(filas)
    ledger = {"schema_version": 1, "aplicaciones": [
        {"decision_id": f"D-{g}", "tipo": TIPO, "accion": "CORREGIR_DESTINO_OPERACIONAL", "actor": "B1",
         "confirmado_por": "JAVIER_DESKTOP",
         "documento": {"archivo": a, "numero_guia": g, "numero_transporte": f"T{g}"},
         "destino_operacional": {"direccion": d, "comuna": c}, "ruta_operacional": r,
         "conservar_estado_operacional": False}
        for a, g, d, c, r in CASOS]}
    (actual / "decisiones_aplicadas.json").write_text(json.dumps(ledger), encoding="utf-8")
    return tmp_path


def _filas(raiz):
    with (raiz / "operacion/actual/analisis_completo_guias.csv").open(encoding="utf-8-sig", newline="") as f:
        return {r["numero_guia"]: r for r in csv.DictReader(f, delimiter=";")}


def _ledger(raiz):
    return json.loads((raiz / "operacion/actual/decisiones_aplicadas.json").read_text(encoding="utf-8"))


def _falso_calculo(monkeypatch, respuesta):
    llamadas = []

    def calcular(fila, direccion, comuna, **opciones):
        # Lo que llega al geocodificador: el texto geocodificable si el
        # llamador lo separa de la dirección confirmada (14/12/2026).
        llamadas.append((str(fila.get("numero_guia")), opciones.get("texto_geocodificable") or direccion, comuna))
        return dict(respuesta(str(fila.get("numero_guia")), direccion, comuna))

    import atlas_core.destino_operacional as destino_operacional
    monkeypatch.setattr(destino_operacional, "calcular_ruta_operacional", calcular)
    return llamadas


# --------------------------------------------------- lote y base territorial
def test_lote_b1_lee_la_base_ine_de_la_raiz_real(tmp_path):
    from atlas_core.geografia.base_local import cargar_base_geografica_local_ine, ruta_base_ine_predeterminada
    from atlas_core.geografia.importador_ine import importar_a_sqlite
    from atlas_core.transaccion_lote import TransaccionLote, raiz_real_de_copia
    raiz = tmp_path / "Atlas"
    (raiz / "operacion" / "actual").mkdir(parents=True)
    (raiz / "catalogos_privados").mkdir()
    (raiz / "operacion" / "actual" / "estado_operacion.json").write_text("{}", encoding="utf-8")
    base = ruta_base_ine_predeterminada(raiz=raiz)
    base.parent.mkdir(parents=True)
    importar_a_sqlite(FIXTURE_INE, base, reemplazar=True)
    lote = TransaccionLote(raiz)
    lote.preparar()
    try:
        assert not ruta_base_ine_predeterminada(raiz=lote.copia).exists()  # la copia no la lleva
        assert cargar_base_geografica_local_ine(raiz=lote.copia) is None  # antes: siempre así
        with lote.aislada():
            assert raiz_real_de_copia(lote.copia) == raiz.resolve()
            cargada = cargar_base_geografica_local_ine(raiz=lote.copia)
            assert cargada is not None
            assert cargada.consultar(comuna="San Miguel", calle="CARMEN MENA", numero="529").resultado == "DIRECCION_EXACTA"
        assert raiz_real_de_copia(lote.copia) is None
        assert cargar_base_geografica_local_ine(raiz=lote.copia) is None
    finally:
        lote.descartar()
    assert not lote.carpeta.exists()


# ---------------------------------------------------- dirección geocodificable
@pytest.mark.parametrize("direccion,comuna,esperado", [
    ("PANAMERICANA NORTE 22650 SANTIAGO", "LAMPA", "PANAMERICANA NORTE 22650"),
    ("CERRO SAN LUIS 9890 B SANTIAGO", "QUILICURA", "CERRO SAN LUIS 9890 B"),
    ("CATEDRAL 758 CAUQUENES CAUQUENES", "CAUQUENES", "CATEDRAL 758"),
    ("CAMINO SAN BERNARDO 15 SANTIAGO SAN BERNARDO", "SAN BERNARDO", "CAMINO SAN BERNARDO 15"),
    ("AV LIBERTADOR 1234 SANTIAGO", "SANTIAGO", "AV LIBERTADOR 1234"),
    ("LAS CONDES 2000", "LAS CONDES", "LAS CONDES 2000"),
    ("CAMINO EL NOVICIADO", "LAMPA", "CAMINO EL NOVICIADO"),
    ("VISTA CLARA 2351", "CERRILLOS", "VISTA CLARA 2351"),
])
def test_direccion_geocodificable(direccion, comuna, esperado):
    assert rr.direccion_geocodificable(direccion, comuna) == esperado


# ---------------------------------------------------------- cola técnica
def _registro(guia, motivo, intentos, ultimo=None):
    return {"numero_guia": guia, "motivo_actual": motivo, "intentos_misma_evidencia": intentos,
            "ultimo_intento": ultimo.isoformat() if ultimo else None,
            "datos_disponibles": {"destino_documental": "CALLE 1", "obra": ""}}


def test_cola_tecnica_vencida_sigue_la_politica_de_la_reconciliacion(tmp_path):
    actual = tmp_path / "operacion" / "actual"
    actual.mkdir(parents=True)
    viejo, reciente = T0 - timedelta(days=20), T0 - timedelta(minutes=5)
    registros = [
        _registro("484902", "PROVEEDOR_NO_DISPONIBLE", 1, viejo),      # transitorio vencido
        _registro("492420", "SIN_CONEXION", 0),                         # transitorio sin intento
        _registro("T-RECIENTE", "SIN_CONEXION", 1, reciente),           # en cooldown
        _registro("T-AGOTADO", "SIN_CONEXION", 5, viejo),               # máximo alcanzado
        _registro("484015", "GEOCODIFICACION_DEMASIADO_GENERICA", 0),   # determinista sin intento
        _registro("D-INTENTADO", "GEOCODIFICACION_DEMASIADO_GENERICA", 1, viejo),
        _registro("482492", "COORDENADA_NO_CONFIRMADA(4)", 1, viejo),   # agotable vencido
        _registro("EXCLUIDA", "SIN_CONEXION", 0),
    ]
    (actual / "pendientes_tecnicos.json").write_text(json.dumps({"pendientes": registros}), encoding="utf-8")
    assert rr.guias_tecnicas_vencidas(tmp_path, instante=T0, excluir={"EXCLUIDA"}) == [
        "482492", "484015", "484902", "492420"]


# -------------------------------------------------------- destino humano
def test_destino_del_catalogo_se_recalcula_y_la_proyeccion_lo_publica(raiz):
    antes = _ledger(raiz)
    proveedor = Proveedor()
    resultado = rr.reintentar_rutas_destino_humano(
        raiz_atlas=raiz, proveedor_rutas=proveedor, proveedor_rutas_fallback=proveedor, reloj=lambda: T0)
    recalculadas = {r["numero_guia"] for r in resultado["recalculadas"]}
    assert "492111" in recalculadas
    assert _ledger(raiz) == antes  # nunca toca el ledger
    fila = _filas(raiz)["492111"]
    metricas = json.loads(fila["metricas_procesamiento_json"])
    assert metricas[CLAVE_RUTA_OPERACIONAL]["decision_id"] == "D-492111"
    assert metricas[CLAVE_RUTA_OPERACIONAL]["metodo"] == rr.METODO
    assert metricas[CLAVE_AUDITORIA][-1]["ruta_anterior"]["motivo"] == "GEOCODIFICACION_CONTRADICE_COMUNA_CONFIRMADA"
    proyectada = proyectar_destino(fila, antes)
    assert proyectada["estado_ruta"] == RUTA_CALCULADA
    assert float(proyectada["distancia_km"]) == pytest.approx(17.4211)
    # Idempotente: con la ruta ya publicada no hay otro intento.
    otra = rr.reintentar_rutas_destino_humano(
        raiz_atlas=raiz, proveedor_rutas=proveedor, proveedor_rutas_fallback=proveedor,
        reloj=lambda: T0 + timedelta(hours=2))
    assert "492111" not in {r["numero_guia"] for r in otra["recalculadas"] + otra["fallidas"]}


def test_catalogo_ambiguo_o_contradictorio_nunca_se_resuelve_solo(raiz, monkeypatch):
    llamadas = _falso_calculo(monkeypatch, lambda *_: {"estado_ruta": "PENDIENTE", "motivo": "X"})
    resultado = rr.reintentar_rutas_destino_humano(raiz_atlas=raiz, reloj=lambda: T0)
    abstenciones = {a["numero_guia"]: a["motivo"] for a in resultado["abstenciones"]}
    assert abstenciones["485242"] == rr.ABSTENCION_AMBIGUO
    assert abstenciones["485469"] == rr.ABSTENCION_CONTRADICTORIO
    assert not {"485242", "485469"} & {g for g, _d, _c in llamadas}


def test_etiqueta_santiago_no_se_envia_al_geocodificador(raiz, monkeypatch):
    llamadas = _falso_calculo(monkeypatch, lambda guia, d, c: {
        "estado_ruta": RUTA_CALCULADA, "distancia_km": "8.5231", "duracion_min": "12", "proveedor_ruta": "ors",
        "comuna": c, "planta_origen_id": _filas(raiz)[guia]["planta_origen_id"]})
    resultado = rr.reintentar_rutas_destino_humano(raiz_atlas=raiz, reloj=lambda: T0)
    assert ("492251", "PANAMERICANA NORTE 22650", "LAMPA") in llamadas
    assert "492251" in {r["numero_guia"] for r in resultado["recalculadas"]}
    fila = _filas(raiz)["492251"]
    registro = json.loads(fila["metricas_procesamiento_json"])[CLAVE_RUTA_OPERACIONAL]
    # La identidad es la de la decisión (texto original); la proyección la publica.
    assert registro["direccion"] == "PANAMERICANA NORTE 22650 SANTIAGO"
    assert proyectar_destino(fila, _ledger(raiz))["estado_ruta"] == RUTA_CALCULADA


def test_transitorio_se_reintenta_con_cooldown_y_maximo(raiz, monkeypatch):
    llamadas = _falso_calculo(monkeypatch, lambda *_: {"estado_ruta": "PENDIENTE", "motivo": "SIN_CONEXION"})

    def pasada(instante):
        antes = len(llamadas)
        rr.reintentar_rutas_destino_humano(raiz_atlas=raiz, reloj=lambda: instante)
        return [g for g, _d, _c in llamadas[antes:]]

    assert "492251" in pasada(T0)
    registro = json.loads(_filas(raiz)["492251"]["metricas_procesamiento_json"])[rr.CLAVE_INTENTOS]
    assert registro["intentos_transitorios"] == 1 and registro["ultimo_motivo"] == "SIN_CONEXION"
    assert "492251" not in pasada(T0 + timedelta(minutes=10))  # cooldown
    instante = T0
    for _ in range(rr.MAX_INTENTOS_TRANSITORIOS - 1):
        instante += timedelta(minutes=31)
        assert "492251" in pasada(instante)
    resultado = rr.reintentar_rutas_destino_humano(raiz_atlas=raiz, reloj=lambda: instante + timedelta(hours=1))
    assert {"numero_guia": "492251", "archivo": "492251.jpeg", "motivo": "TRANSITORIO_AGOTADO"} in resultado["abstenciones"]


def test_determinista_solo_vuelve_con_entorno_nuevo(raiz, monkeypatch):
    llamadas = _falso_calculo(monkeypatch, lambda *_: {"estado_ruta": "PENDIENTE",
                                                        "motivo": "MULTIPLES_UBICACIONES_DISPERSAS(2)"})
    rr.reintentar_rutas_destino_humano(raiz_atlas=raiz, reloj=lambda: T0)
    primeras = {g for g, _d, _c in llamadas}
    assert {"492111", "492251"} <= primeras
    llamadas.clear()
    rr.reintentar_rutas_destino_humano(raiz_atlas=raiz, reloj=lambda: T0 + timedelta(days=3))
    assert llamadas == []  # misma evidencia: no se repite
    ruta = raiz / "catalogos_privados" / "destinos_maestros.json"
    catalogo = json.loads(ruta.read_text(encoding="utf-8"))
    catalogo["destinos"].append(_destino("OTRA 1", "RENCA", (-33.4, -70.7)))
    ruta.write_text(json.dumps(catalogo, ensure_ascii=False), encoding="utf-8")
    rr.reintentar_rutas_destino_humano(raiz_atlas=raiz, reloj=lambda: T0 + timedelta(days=3))
    assert {"492111", "492251"} <= {g for g, _d, _c in llamadas}


def test_simulacion_no_escribe(raiz):
    antes = (raiz / "operacion/actual/analisis_completo_guias.csv").read_bytes()
    proveedor = Proveedor()
    resultado = rr.reintentar_rutas_destino_humano(
        raiz_atlas=raiz, proveedor_rutas=proveedor, proveedor_rutas_fallback=proveedor, reloj=lambda: T0,
        aplicar=False)
    assert "492111" in {r["numero_guia"] for r in resultado["recalculadas"]}
    assert (raiz / "operacion/actual/analisis_completo_guias.csv").read_bytes() == antes


# ------------------------------------------------------------- pasada
def test_pasada_reconcilia_en_foco_sin_reintentar_documental_de_destino_humano(raiz, monkeypatch):
    actual = raiz / "operacion" / "actual"
    (actual / "pendientes_tecnicos.json").write_text(json.dumps({"pendientes": [
        _registro("492420", "SIN_CONEXION", 0),
        _registro("492251", "SIN_CONEXION", 0),  # destino humano: lo resuelve la otra vía
    ]}), encoding="utf-8")
    _falso_calculo(monkeypatch, lambda guia, d, c: {
        "estado_ruta": RUTA_CALCULADA, "distancia_km": "8.5", "duracion_min": "12", "proveedor_ruta": "ors",
        "comuna": c, "planta_origen_id": _filas(raiz)[guia]["planta_origen_id"]})
    capturado = {}

    def reconciliar(**kwargs):
        capturado.update(kwargs)
        return {"reconciliado": True, "motivo": None, "version": 26}

    import atlas_core.reconciliacion_estado_derivado as red
    monkeypatch.setattr(red, "reconciliar_estado_derivado", reconciliar)
    resultado = rr.reintentar_rutas_pendientes(raiz_atlas=raiz, reloj=lambda: T0)
    assert resultado["tecnicas_reintentadas"] == ["492420"]
    assert capturado["guias_objetivo"] == {"492420", "492111", "492251"}
    assert capturado["guias_excluir_reintento_ruta"] == {"492111", "492251"}
    assert resultado["reconciliacion"]["reconciliado"] is True


def test_ciclo_pull_respeta_el_intervalo(raiz, monkeypatch, tmp_path):
    corridas = []
    monkeypatch.setattr(rr, "reintentar_rutas_pendientes", lambda **kw: corridas.append(kw) or {"ok": True})
    marca = tmp_path / "marca.json"
    base = 1_765_000_000.0
    reloj = iter([base, base, base + 60, base + rr.INTERVALO_PULL_SEGUNDOS + 1,
                  base + rr.INTERVALO_PULL_SEGUNDOS + 1])
    ahora = lambda: next(reloj)  # noqa: E731
    assert rr.ejecutar_en_ciclo_pull(raiz_atlas=raiz, comprobar=lambda: None, marca=marca, ahora=ahora) ["ok"] is True
    assert rr.ejecutar_en_ciclo_pull(raiz_atlas=raiz, comprobar=lambda: None, marca=marca, ahora=ahora) == {}
    assert rr.ejecutar_en_ciclo_pull(raiz_atlas=raiz, comprobar=lambda: None, marca=marca, ahora=ahora) ["ok"] is True
    assert len(corridas) == 2


# ------------------------------------------- integración consolidada 11/12
def test_actividad_mobile_continua_no_posterga_mas_de_dos_horas(raiz, monkeypatch, tmp_path):
    corridas = []
    monkeypatch.setattr(rr, "reintentar_rutas_pendientes", lambda **kw: corridas.append(kw) or {"ok": True})
    marca = tmp_path / "marca.json"
    base = 1_765_000_000.0
    marca.write_text(json.dumps({"en_epoch": base}), encoding="utf-8")

    def ciclo(segundos):
        return rr.ejecutar_en_ciclo_pull(raiz_atlas=raiz, comprobar=lambda: None, marca=marca,
                                         ahora=lambda: base + segundos, hubo_envios=True)

    # Envíos en cada ciclo: cede mientras no pasen 2 h desde la última pasada.
    for minutos in (31, 60, 90, 119):
        assert ciclo(minutos * 60) == {}
    resultado = ciclo(rr.MAXIMA_POSTERGACION_SEGUNDOS)
    assert resultado["forzada_por_postergacion"] is True
    assert corridas == [{"raiz_atlas": raiz, "comprobar": corridas[0]["comprobar"],
                         "limite_tecnicas": rr.LIMITE_TECNICAS_CON_ENVIOS,
                         "limite_humanas": rr.LIMITE_HUMANAS_CON_ENVIOS}]
    # Sin envíos, la cadencia normal de 30 min.
    assert rr.ejecutar_en_ciclo_pull(raiz_atlas=raiz, comprobar=lambda: None, marca=marca,
                                     ahora=lambda: base + rr.MAXIMA_POSTERGACION_SEGUNDOS + 1801,
                                     hubo_envios=False)["forzada_por_postergacion"] is False


def test_tarjeta_de_ruta_del_destino_confirmado_se_retira_tras_el_reintento(raiz):
    from atlas_core.decisiones_pendientes import _revisiones_ruta_destino_confirmado
    dataset = raiz / "operacion/actual/analisis_completo_guias.csv"

    def tarjetas():
        return {d["documento"]["numero_guia"] for d in _revisiones_ruta_destino_confirmado(
            ruta_dataset=dataset, archivos_excluidos=set(), guias_alcance=None)}

    assert {"492111", "485242", "485469", "492251"} <= tarjetas()  # Codex 1ffd69c: visibles
    proveedor = Proveedor()
    rr.reintentar_rutas_destino_humano(raiz_atlas=raiz, proveedor_rutas=proveedor,
                                       proveedor_rutas_fallback=proveedor, reloj=lambda: T0)
    restantes = tarjetas()
    assert "492111" not in restantes  # ruta recalculada: la tarjeta sobra
    # Abstenciones: siguen visibles para la persona, nunca se ocultan.
    assert {"485242", "485469"} <= restantes


def test_pasada_interrumpida_se_republica_en_la_siguiente(raiz, monkeypatch):
    actual = raiz / "operacion" / "actual"
    (actual / "estado_operacion.json").write_text(json.dumps({"dataset_sha256": "0" * 64}), encoding="utf-8")
    monkeypatch.setattr(rr, "reintentar_rutas_destino_humano", lambda **_: {"guias_actualizadas": []})
    capturado = {}
    import atlas_core.reconciliacion_estado_derivado as red
    monkeypatch.setattr(red, "reconciliar_estado_derivado",
                        lambda **kw: capturado.update(kw) or {"reconciliado": True})
    rr.reintentar_rutas_pendientes(raiz_atlas=raiz, reloj=lambda: T0)
    assert capturado["guias_objetivo"] == set()


def _pull_con_fases(raiz, monkeypatch, confirmados):
    import sincronizar_mobile_cloud as smc
    monkeypatch.setattr(smc, "sincronizar_envios_cloud", lambda *a, **k: {"confirmados": list(confirmados)})
    for funcion in ("sincronizar_licencias_cloud", "extraer_licencias_pendientes", "identificar_patentes_documentos",
                    "extraer_vencimientos_vehiculos", "publicar_asignaciones_cloud"):
        monkeypatch.setattr(smc, funcion, lambda *a, **k: {"ok": True})
    for funcion in ("recuperacion_incremental", "recuperar_campos_ausentes"):
        if hasattr(smc, funcion):
            monkeypatch.setattr(smc, funcion, lambda *a, **k: {})
    monkeypatch.delenv("ATLAS_PULL_AUTORIZACION", raising=False)
    escritor = type("E", (), {"vigente": True, "__init__": lambda s, **k: None, "__enter__": lambda s: s,
                              "__exit__": lambda s, *a: None, "adquirir": lambda s: True})
    repositorio = type("Repositorio", (), {"raiz_atlas": raiz})()
    return smc.ejecutar_pull_con_escritor(
        base_url="https://cloud.falsa", token_motor="x", consumidor="pc", repositorio=repositorio, timeout=1,
        procesar=True, dataset=None, carpeta_catalogos=None, fabrica_escritor=escritor)


def test_pull_pasa_la_actividad_mobile_y_cede_al_operador_durante_el_reintento(tmp_path, monkeypatch):
    from atlas_core import exclusion_local as el
    raiz = tmp_path / "raiz"
    llamadas = []
    solicitud = el.SolicitudTurno(raiz)

    def reintento(**kw):
        llamadas.append(kw["hubo_envios"])
        solicitud.registrar()  # el operador Desktop llega en plena pasada
        kw["comprobar"]()  # punto seguro previo a escribir
        raise AssertionError("no debió continuar")

    monkeypatch.setattr(rr, "ejecutar_en_ciclo_pull", reintento)
    try:
        resultado = _pull_con_fases(raiz, monkeypatch, confirmados=["envio-1"])
    finally:
        solicitud.retirar()
    assert llamadas == [True]
    assert resultado["cedido_a_operador"] == {"fase": "reintento_rutas_pendientes"}
    assert "reintento_rutas_pendientes" not in resultado

    llamadas.clear()
    monkeypatch.setattr(rr, "ejecutar_en_ciclo_pull", lambda **kw: llamadas.append(kw["hubo_envios"]) or {})
    resultado = _pull_con_fases(raiz, monkeypatch, confirmados=[])
    assert llamadas == [False] and "cedido_a_operador" not in resultado


def test_pasada_cedida_no_consume_su_intervalo(raiz, monkeypatch, tmp_path):
    marca = tmp_path / "marca.json"
    base = 1_765_000_000.0
    marca.write_text(json.dumps({"en_epoch": base}), encoding="utf-8")

    def cedida(**_):
        raise rr.ReintentoCedido("operador")

    monkeypatch.setattr(rr, "reintentar_rutas_pendientes", cedida)
    with pytest.raises(rr.ReintentoCedido):
        rr.ejecutar_en_ciclo_pull(raiz_atlas=raiz, comprobar=lambda: None, marca=marca, ahora=lambda: base + 1900)
    assert json.loads(marca.read_text(encoding="utf-8"))["en_epoch"] == base
    monkeypatch.setattr(rr, "reintentar_rutas_pendientes", lambda **_: {"ok": True})
    assert rr.ejecutar_en_ciclo_pull(raiz_atlas=raiz, comprobar=lambda: None, marca=marca,
                                     ahora=lambda: base + 2000)["ok"] is True

def _operador_ruta(raiz):
    from atlas_core.acciones_operacionales import CapaAccionesOperacionales
    from atlas_core.b1_operador import OperadorB1
    from atlas_core.revalidacion_documental import reconciliar_bandeja_decisiones

    class Turno:
        vigente = True

        def adquirir(self):
            return True

        def cerrar(self):
            pass

    proveedor = Proveedor()
    capa = CapaAccionesOperacionales(raiz, fabrica_escritor=Turno, proveedor_rutas=proveedor,
                                     proveedor_rutas_fallback=proveedor)
    reconciliar_bandeja_decisiones(raiz_atlas=raiz)
    return OperadorB1(raiz, capa=capa)


def test_accion_ruta_confirmacion_y_grupo(raiz):
    ledger = _ledger(raiz)
    ledger["aplicaciones"][-1]["destino_operacional"] = ledger["aplicaciones"][0]["destino_operacional"]
    (raiz / "operacion/actual/decisiones_aplicadas.json").write_text(json.dumps(ledger), encoding="utf8")
    op = _operador_ruta(raiz)
    assert op.consultar("Recalcular ruta guía 492111", derivar_operacionales=True)["estado"] == "REQUIERE_OPERADOR"
    solo = op.atender("ruta", "Recalcular ruta 492111 solo")
    assert solo["preview"]["afectados"]["guias"] == ["492111"], solo
    preview = op.atender("ruta", "Recalcular ruta guía 492111")
    assert preview["preview"]["afectados"]["guias"] == ["492111", "492251"]
    assert _filas(raiz)["492111"]["distancia_km"] == "12.5"
    resultado = op.atender("ruta", "sí")
    assert resultado["estado"] == "EJECUTADA", resultado
    assert len(resultado["resultado"]["despues"]["recalculadas"]) == 2
    assert _ledger(raiz) == ledger
    for g in ("492111", "492251"):
        fila = _filas(raiz)[g]
        assert fila["distancia_km"] == "12.5"
        assert proyectar_destino(fila, ledger)["estado_ruta"] == RUTA_CALCULADA
        assert not any(d["documento"]["numero_guia"] == g for d in op.capa._ctx.decisiones()
                       if d["contexto"].get("revision_ruta_destino_confirmado"))
    assert op.atender("ruta", "Recalcular ruta 492111")["estado"] == "RECHAZADA"


def test_accion_ruta_ambigua_y_fallo(raiz, monkeypatch):
    op = _operador_ruta(raiz)
    llamadas = _falso_calculo(monkeypatch, lambda *_: {"estado_ruta": "PENDIENTE", "motivo": "SIN_CONEXION"})
    ambiguo = op.atender("ruta", "Recalcular ruta 485242")
    assert ambiguo["accion"] == "DESTINO_DUPLICADO_CONSULTAR" and ambiguo["tablas"]
    tarjeta = next(d for d in op.capa._ctx.decisiones() if d["documento"]["numero_guia"] == "485242"
                   and d["contexto"].get("revision_ruta_destino_confirmado"))
    misma = op.atender("ruta", "@revision:" + tarjeta["decision_id"] + " SANTA ISABEL 585, LAMPA")
    assert misma["accion"] == "DESTINO_DUPLICADO_CONSULTAR"
    assert not llamadas
    d = next(d for d in op.capa._ctx.decisiones() if d["documento"]["numero_guia"] == "492111"
             and d["contexto"].get("revision_ruta_destino_confirmado"))
    orden = "@revision:" + d["decision_id"] + " "
    for _ in range(2):
        previa = op.atender("ruta", orden + "Recalcular ruta")
        assert previa["estado"] == "PREVIEW_PENDIENTE", (previa, len(llamadas))
        r = op.atender("ruta", orden + "sí")
        assert "SIN_CONEXION" in r["mensaje"] and not r["revision_tarjeta"]["resuelta"], r
    assert len(llamadas) == 2
