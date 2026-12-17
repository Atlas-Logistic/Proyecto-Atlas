"""P-028 (17/12/2026) -- tarjetas de ruta de un destino YA confirmado.

Casos reales (copia aislada): CAMINO LONQUÉN 15388 (SAN BERNARDO), CAMINO EL
NOVICIADO, CATEDRAL 758: la tarjeta «falta una ubicación precisa» no admitía
el punto verificado por la persona, ni la elección «es la N» cuando el
destino tiene varias ubicaciones registradas (SANTA ISABEL 585). Sólo datos
sintéticos; sin red ni token.
"""
from __future__ import annotations

import json

import pytest

from atlas_core import ubicacion_destino_humano as udh
from atlas_core.decisiones_pendientes import crear_decision, generar_artefacto
from atlas_core.destino_operacional import TIPO
from tests.test_vista_previa_b1_sin_turno import (  # noqa: F401 -- fixtures compartidas
    _escribir, _filas, _operador, entorno, mundo)

DIRECCION, COMUNA = "CAMINO LONQUEN 15388", "SAN BERNARDO"
LAT, LON = -33.593, -70.705


@pytest.mark.parametrize("texto, esperado", [
    ("https://www.google.com/maps/place/X/@-33.62,-70.80,17z/data=!3d-33.6201!4d-70.8012", (-33.6201, -70.8012)),
    ("https://www.google.com/maps/@-33.4569,-70.6483,17z", (-33.4569, -70.6483)),
    ("https://www.google.com/maps/search/?api=1&query=-33.456900,-70.648300", (-33.4569, -70.6483)),
    ("-33.4569, -70.6483", (-33.4569, -70.6483)),
    ("es -33.4569 -70.6483", (-33.4569, -70.6483)),
    ("-33.45, -70.64", None),
    ("es la 2", None),
    ("CAMINO LONQUEN 15388, SAN BERNARDO", None),
])
def test_coordenada_escrita(texto, esperado):
    assert udh.coordenada_escrita(texto) == esperado


def test_coordenada_imprecisa_se_distingue():
    assert udh.coordenada_imprecisa("-33.45, -70.64")
    assert not udh.coordenada_imprecisa("-33.4569, -70.6483")
    assert not udh.coordenada_imprecisa("es la 2")


def test_en_chile_y_enlaces():
    assert udh.en_chile(-33.45, -70.64) and not udh.en_chile(40.4, -3.7)
    assert udh.enlace_google_maps(-33.45, -70.64).endswith("query=-33.450000,-70.640000")
    assert "CAMINO%20LONQUEN" in udh.enlace_busqueda_google_maps(DIRECCION, COMUNA)


def _destino_confirmado(mundo, archivos):
    """Ledger: destino humano confirmado para cada archivo, sin ruta."""
    ledger = {"schema_version": 1, "aplicaciones": []}
    filas = _filas(mundo["dataset"])
    for fila in filas:
        if fila["archivo"] in archivos:
            fila.update(estado_ruta="REQUIERE_REVISION", distancia_km="", motivo_ruta="COORDENADAS_DESTINO_INVALIDAS")
            ledger["aplicaciones"].append({
                "decision_id": f"previa:{fila['archivo']}", "tipo": TIPO, "accion": "CORREGIR_DESTINO_OPERACIONAL",
                "actor": "JAVIER", "confirmado_por": "JAVIER", "fecha": "2026-12-01T10:00:00+00:00",
                "documento": {"archivo": fila["archivo"], "numero_guia": fila["numero_guia"],
                              "numero_transporte": fila["numero_transporte"]},
                "destino_operacional": {"direccion": DIRECCION, "comuna": COMUNA},
                "ruta_operacional": {"estado_ruta": "PENDIENTE", "motivo": "GEOCODIFICACION_SIN_RESULTADO"},
                "conservar_estado_operacional": False})
    _escribir(mundo["dataset"], filas)
    (mundo["actual"] / "decisiones_aplicadas.json").write_text(json.dumps(ledger), encoding="utf-8")
    fila = next(f for f in filas if f["archivo"] == archivos[0])
    decision = crear_decision(
        tipo="DESTINO_NO_RESUELTO", entidad="DESTINO", archivo=fila["archivo"], numero_guia=fila["numero_guia"],
        numero_transporte=fila["numero_transporte"], campo="despachar_a_crudo", valor_documental=DIRECCION,
        valor_normalizado=DIRECCION, identidad_resuelta=None, candidatos=(),
        motivos=("GEOCODIFICACION_SIN_RESULTADO",), evidencias=(),
        acciones_permitidas=("REGISTRAR_DIRECCION", "NO_PUEDO_DETERMINAR", "POSPONER"),
        contexto={"revision_ruta_destino_confirmado": True, "direccion_confirmada": DIRECCION, "comuna": COMUNA})
    generar_artefacto(ruta_dataset=mundo["dataset"], carpeta_catalogos=mundo["cat"], decisiones=[decision])
    mundo["confirmar"]()
    return decision["decision_id"], fila


@pytest.fixture
def ruta(monkeypatch):
    import atlas_core.destino_operacional as destino_modulo
    llamadas = []

    def hacia(planta, comuna, ubicacion, **k):
        llamadas.append((comuna, ubicacion["latitud_entrega"], ubicacion["longitud_entrega"], ubicacion["metodo_ubicacion"]))
        return {**ubicacion, "comuna": comuna, "planta_origen_id": planta, "estado_ruta": "RUTA_CALCULADA",
                "distancia_km": "31.5", "duracion_min": "40", "coordenadas_confirmadas": True}
    monkeypatch.setattr(destino_modulo, "ruta_hacia_ubicacion", hacia)
    monkeypatch.setattr(udh, "territorio", lambda raiz, comuna, lat, lon: udh.TERRITORIO_DENTRO)
    return llamadas


def test_tarjeta_acepta_enlace_de_google_maps_y_muestra_las_guias_afectadas(mundo, ruta):
    decision_id, fila = _destino_confirmado(mundo, ["500001.jpeg", "500002.jpeg"])
    b1 = _operador(mundo["raiz"])
    previa = b1.atender("t", f"@revision:{decision_id} https://www.google.com/maps/place/x/@-33.6,-70.7,17z/data=!3d{LAT}!4d{LON}")
    assert previa["estado"] == "PREVIEW_PENDIENTE", previa
    assert previa["preview"]["accion"] == "DOCUMENTO_UBICAR_DESTINO"
    assert "500001" in previa["mensaje"] and "500002" in previa["mensaje"]
    assert "la dirección y la comuna no cambian" in previa["mensaje"]
    assert ruta == []  # la vista previa no calcula ni escribe nada


def test_confirmar_ubica_el_destino_calcula_las_rutas_y_registra_el_punto(mundo, ruta):
    decision_id, fila = _destino_confirmado(mundo, ["500001.jpeg", "500002.jpeg"])
    b1 = _operador(mundo["raiz"])
    assert b1.atender("t", f"@revision:{decision_id} {LAT}, {LON}")["estado"] == "PREVIEW_PENDIENTE"
    final = b1.atender("t", f"@revision:{decision_id} sí")
    assert final["estado"] == "EJECUTADA", final
    assert sorted(c[0] for c in ruta) == [COMUNA, COMUNA]
    assert all(c[3] == udh.METODO_UBICACION for c in ruta)
    ledger = json.loads((mundo["actual"] / "decisiones_aplicadas.json").read_text(encoding="utf-8"))
    nuevas = [a for a in ledger["aplicaciones"] if a.get("accion") == "UBICAR_DESTINO_OPERACIONAL"]
    assert sorted(a["documento"]["archivo"] for a in nuevas) == ["500001.jpeg", "500002.jpeg"]
    assert all(a["destino_operacional"] == {"direccion": DIRECCION, "comuna": COMUNA} for a in nuevas)
    assert all(a["confirmado_por"] and a["ruta_operacional"]["estado_ruta"] == "RUTA_CALCULADA" for a in nuevas)
    destinos = json.loads((mundo["cat"] / "destinos_maestros.json").read_text(encoding="utf-8"))["destinos"]
    registrado = [d for d in destinos if d.get("direccion") == DIRECCION]
    assert len(registrado) == 1 and registrado[0]["estado_calidad"] == "CONFIRMADO"
    assert (registrado[0]["latitud"], registrado[0]["longitud"]) == (LAT, LON)
    assert registrado[0]["fuente"] == "COORDENADA_CANONICA_CONFIRMADA"
    from atlas_core.destino_operacional import proyectar_destino
    for f in _filas(mundo["dataset"]):
        if f["archivo"] in ("500001.jpeg", "500002.jpeg"):
            assert proyectar_destino(f, ledger)["distancia_km"] == "31.5"


def test_punto_fuera_de_la_comuna_se_rechaza(mundo, ruta, monkeypatch):
    monkeypatch.setattr(udh, "territorio", lambda *a: udh.TERRITORIO_FUERA)
    decision_id, _ = _destino_confirmado(mundo, ["500001.jpeg"])
    r = _operador(mundo["raiz"]).atender("t", f"@revision:{decision_id} {LAT}, {LON}")
    assert r["estado"] == "RECHAZADA" and "no está en SAN BERNARDO" in r["mensaje"], r
    assert ruta == []


def test_punto_fuera_de_chile_se_rechaza(mundo, ruta):
    decision_id, _ = _destino_confirmado(mundo, ["500001.jpeg"])
    r = _operador(mundo["raiz"]).atender("t", f"@revision:{decision_id} -12.0464, -77.0428")
    assert r["estado"] == "RECHAZADA" and "Chile" in r["mensaje"], r


def test_coordenada_imprecisa_y_enlace_corto_explican_que_hacer(mundo, ruta):
    decision_id, _ = _destino_confirmado(mundo, ["500001.jpeg"])
    b1 = _operador(mundo["raiz"])
    r = b1.atender("t", f"@revision:{decision_id} -33.59, -70.70")
    assert r["estado"] == "ACLARACION_REQUERIDA" and "4 decimales" in r["mensaje"]
    r = b1.atender("t", f"@revision:{decision_id} https://maps.app.goo.gl/AbCdEf123")
    assert r["estado"] == "ACLARACION_REQUERIDA" and "enlace corto" in r["mensaje"]


def test_destino_con_varias_ubicaciones_exige_elegir(mundo, ruta, monkeypatch):
    class _P:
        def __init__(self, i, lat, lon):
            self.destino_id, self.latitud, self.longitud = i, lat, lon
    monkeypatch.setattr(udh, "puntos_registrados", lambda *a: [_P("a", -33.59, -70.70), _P("b", -33.60, -70.71)])
    decision_id, _ = _destino_confirmado(mundo, ["500001.jpeg"])
    r = _operador(mundo["raiz"]).atender("t", f"@revision:{decision_id} {LAT}, {LON}")
    assert r["estado"] == "RECHAZADA" and "«es la 1»" in r["mensaje"], r


def test_punto_registrado_distinto_se_reemplaza_y_se_avisa(mundo, ruta, monkeypatch):
    class _P:
        destino_id, latitud, longitud = "x", -33.50, -70.70
    monkeypatch.setattr(udh, "puntos_registrados", lambda *a: [_P()])
    decision_id, _ = _destino_confirmado(mundo, ["500001.jpeg"])
    r = _operador(mundo["raiz"]).atender("t", f"@revision:{decision_id} {LAT}, {LON}")
    assert r["estado"] == "PREVIEW_PENDIENTE" and "Reemplaza el punto" in r["mensaje"], r


def test_mismo_punto_ya_registrado_no_propone_nada(mundo, ruta, monkeypatch):
    class _P:
        destino_id, latitud, longitud = "x", LAT, LON
    monkeypatch.setattr(udh, "puntos_registrados", lambda *a: [_P()])
    decision_id, _ = _destino_confirmado(mundo, ["500001.jpeg"])
    r = _operador(mundo["raiz"]).atender("t", f"@revision:{decision_id} {LAT}, {LON}")
    assert r["estado"] == "RECHAZADA" and "ya está ubicado" in r["mensaje"], r


def test_eleccion_es_la_n_desde_la_tarjeta_usa_el_destino_vigente(mundo, ruta, monkeypatch):
    import atlas_core.destinos_duplicados_b1 as duplicados
    llamadas = []
    monkeypatch.setattr(duplicados, "proponer", lambda b1, est, conv, mencion, n, texto, **k: llamadas.append((mencion, n))
                        or {"estado": "PREVIEW_PENDIENTE", "mensaje": "propuesta"})
    decision_id, _ = _destino_confirmado(mundo, ["500001.jpeg"])
    b1 = _operador(mundo["raiz"])
    for texto in ("es la 2", "la ubicación correcta es la 2", "ubicación 2"):
        assert b1.atender("t", f"@revision:{decision_id} {texto}")["estado"] == "PREVIEW_PENDIENTE"
    assert llamadas == [(DIRECCION, 2)] * 3


def test_texto_sin_punto_ni_eleccion_sigue_la_interpretacion_general(mundo, ruta):
    decision_id, _ = _destino_confirmado(mundo, ["500001.jpeg"])
    r = _operador(mundo["raiz"]).atender("t", f"@revision:{decision_id} hola")
    assert r["estado"] == "ACLARACION_REQUERIDA"
    assert ruta == []


# ------------------------------------------------ clasificación del bloqueo

class _Punto:
    def __init__(self, i, lat, lon):
        self.destino_id, self.latitud, self.longitud, self.nombre_destino = i, lat, lon, i


def _clasificar(monkeypatch, motivo, puntos=(), fila=None, intento=None, cat=None):
    monkeypatch.setattr(udh, "puntos_registrados", lambda *a: list(puntos))
    fila = {"numero_guia": "500001", "planta_origen_id": "p1", "numero_transporte": "0000900001", **(fila or {})}
    return udh.clasificar_bloqueo_ruta(fila, {"direccion": DIRECCION, "comuna": COMUNA}, motivo,
                                       carpeta_catalogos=cat, intento=intento)


def test_varias_ubicaciones_muestran_candidatos_con_enlace(monkeypatch):
    b = _clasificar(monkeypatch, "SIN_CONEXION", [_Punto("a", -33.31, -70.73), _Punto("b", -33.31, -70.74)])
    assert b["bloqueo"] == udh.BLOQUEO_UBICACIONES and b["decision_operacional"]
    assert [c["numero"] for c in b["candidatos"]] == [1, 2]
    assert all(c["enlace"].startswith("https://www.google.com/maps/") for c in b["candidatos"])
    assert "es la 1" in b["acciones"]


def test_fallo_transitorio_es_tecnico_hasta_agotar_reintentos(monkeypatch):
    from atlas_core.reintento_rutas_pendientes import MAX_INTENTOS_TRANSITORIOS
    b = _clasificar(monkeypatch, "SIN_CONEXION", [_Punto("a", -33.31, -70.73)], intento={"intentos_transitorios": 1})
    assert b["bloqueo"] == udh.BLOQUEO_TECNICO and b["decision_operacional"] is False and not b["acciones"]
    b = _clasificar(monkeypatch, "SIN_CONEXION", [_Punto("a", -33.31, -70.73)],
                    intento={"intentos_transitorios": MAX_INTENTOS_TRANSITORIOS})
    assert b["decision_operacional"] is True and b["acciones"] == ["Recalcular ruta"]


def test_sin_punto_pide_enlace_de_google_maps(monkeypatch):
    b = _clasificar(monkeypatch, "GEOCODIFICACION_DIRECCION_NO_ENCONTRADA")
    assert b["bloqueo"] == udh.BLOQUEO_UBICACION and not b["recalcular_disponible"]
    assert "CAMINO%20LONQUEN" in b["enlace_busqueda"]


def test_origen_sin_transporte_pide_el_transporte(monkeypatch):
    b = _clasificar(monkeypatch, "PLANTA_ORIGEN_DESCONOCIDA", fila={"numero_transporte": "No encontrado", "planta_origen_id": ""})
    assert b["bloqueo"] == udh.BLOQUEO_ORIGEN and "transporte" in b["explicacion"]
    assert b["acciones"][0].startswith("El transporte de la guía 500001")


def test_destino_igual_a_la_planta_de_origen_se_senala(monkeypatch, tmp_path):
    (tmp_path / "plantas.json").write_text(json.dumps({"plantas": [
        {"planta_id": "p1", "nombre": "AZA COLINA", "direccion": "AV. PDTE. EDUARDO FREI MONTALVA 18500", "comuna": "COLINA"}]}),
        encoding="utf-8")
    monkeypatch.setattr(udh, "puntos_registrados", lambda *a: [])
    b = udh.clasificar_bloqueo_ruta({"numero_guia": "1", "planta_origen_id": "p1", "numero_transporte": "0000900001"},
                                    {"direccion": "PANAMERICANA NORTE 18500", "comuna": "COLINA"},
                                    "GEOCODIFICACION_DIRECCION_NO_ENCONTRADA", carpeta_catalogos=tmp_path)
    assert b["bloqueo"] == udh.BLOQUEO_ORIGEN and "AZA COLINA" in b["explicacion"]
    # Otra comuna o número: no se señala.
    b = udh.clasificar_bloqueo_ruta({"numero_guia": "1", "planta_origen_id": "p1", "numero_transporte": "0000900001"},
                                    {"direccion": "PANAMERICANA NORTE 18501", "comuna": "COLINA"},
                                    "GEOCODIFICACION_DIRECCION_NO_ENCONTRADA", carpeta_catalogos=tmp_path)
    assert b["bloqueo"] == udh.BLOQUEO_UBICACION


def test_tarjeta_de_ruta_admite_la_planta_de_origen_del_documento():
    from atlas_core.b1_operador import Intencion, ajustar_a_revision
    decision = {"decision_id": "d1", "tipo": "DESTINO_NO_RESUELTO", "campo": "despachar_a_crudo",
                "documento": {"numero_guia": "500001", "archivo": "500001.jpeg"},
                "contexto": {"revision_ruta_destino_confirmado": True}}
    intencion = Intencion("DECISION_APLICAR", {"accion_decision": "SELECCIONAR_OTRA_PLANTA"},
                          menciones={"guia_origen": "500001", "planta": "AZA RENCA"})
    assert ajustar_a_revision(intencion, decision, "la planta de origen es AZA RENCA", {"500001.jpeg"}) == ""
    assert "decision_id" not in intencion.parametros  # no aplica la tarjeta de ruta


# ------------------------------------------------ equipo de arrastre en B1

@pytest.mark.parametrize("texto, campo, valor", [
    ("Corrige el carro de la guía 500001 a JK1234", "patente_rampla", "JK1234"),
    ("Corrige la rampla de la guía 500001 a JK1234", "patente_rampla", "JK1234"),
    ("Corrige el semirremolque de la guía 500001 a JK1234", "patente_rampla", "JK1234"),
    ("Cambia la patente del carro de la guía 500001 por JK1234", "patente_rampla", "JK1234"),
    ("Corrige la patente del semirremolque de la guía 500001 a JK1234", "patente_rampla", "JK1234"),
    ("Corrige el tracto de la guía 500001 a KN5439", "patente_tracto", "KN5439"),
])
def test_carro_rampla_y_semirremolque_identifican_la_rampla(texto, campo, valor):
    from atlas_core.b1_operador import interpretar_determinista
    i = interpretar_determinista(texto)
    assert i.accion == "DOCUMENTO_CORREGIR_CAMPO" and i.parametros == {"numero_guia": "500001", "campo": campo, "valor": valor}


@pytest.mark.parametrize("texto", [
    "la patente de la guía 500001 es KN5439",          # sin decir tracto o rampla: ambiguo
    # Declarativas: ambiguas con el error documental AZA (patente impresa
    # frente a equipo operacional); se mantienen sin interpretar.
    "el carro de la guía 500001 es JK1234",
    "La patente de la rampla de la guía 500001 es JK1234",
    "el semirremolque de la guía 500001 es JK1234",
    "el carro de la guía 500001 es muy viejo y no sirve",
])
def test_equipo_ambiguo_o_sin_patente_no_se_interpreta(texto):
    from atlas_core.b1_operador import interpretar_determinista
    assert interpretar_determinista(texto) is None


@pytest.mark.parametrize("texto", ["el carro es JK1234", "la patente del carro es JK1234",
                                   "el semirremolque es JK1234", "la rampla es JK1234"])
def test_tarjeta_de_otro_dato_acepta_la_rampla_por_cualquier_nombre(texto):
    from atlas_core.b1_operador import instruccion_en_revision
    d = {"decision_id": "d", "tipo": "DESTINO_NO_RESUELTO", "campo": "despachar_a_crudo",
         "documento": {"numero_guia": "500001"}, "contexto": {}}
    assert instruccion_en_revision(d, texto) == "Corrige la rampla de la guía 500001 a JK1234"


# ------------------------------------------------ propuesta misma calle (464653)

def _catalogo_riesco(cat, *, comuna="LAS CONDES", lat=-33.404134, lon=-70.572061, extra=()):
    from atlas_core.catalogo_destinos import CatalogoDestinos, EstadoCalidadDestino
    c = CatalogoDestinos(cat / "destinos_maestros.json")
    c.crear(cliente_id="", nombre_destino="PDTE. RIESCO 5903", pais="CHILE", direccion="PDTE. RIESCO 5903, LAS CONDES, CHILE",
            comuna=comuna, fuente="TEST", latitud=lat, longitud=lon, estado_calidad=EstadoCalidadDestino.CONFIRMADO)
    for numero in extra:
        c.crear(cliente_id="", nombre_destino=f"PDTE. RIESCO {numero}", pais="CHILE", direccion=f"PDTE. RIESCO {numero}",
                comuna=comuna, fuente="TEST", latitud=lat + 0.01, longitud=lon, estado_calidad=EstadoCalidadDestino.CONFIRMADO)


def test_propone_el_destino_confirmado_de_la_misma_calle(mundo, monkeypatch):
    monkeypatch.setattr(udh, "territorio", lambda *a: udh.TERRITORIO_DENTRO)
    _catalogo_riesco(mundo["cat"])
    propuestas = udh.propuestas_misma_calle(mundo["cat"], "PDETE RIESCO 2903", "LAS CONDES")
    assert [p["direccion"] for p in propuestas] == ["PDTE. RIESCO 5903"]
    assert propuestas[0]["frase"] == "la dirección es PDTE. RIESCO 5903, LAS CONDES"
    assert propuestas[0]["enlace"].startswith("https://www.google.com/maps/")
    b = udh.clasificar_bloqueo_ruta({"numero_guia": "464653", "planta_origen_id": "p1", "numero_transporte": "0000352821"},
                                    {"direccion": "PDETE RIESCO 2903", "comuna": "LAS CONDES"},
                                    "MULTIPLES_UBICACIONES_DISPERSAS", carpeta_catalogos=mundo["cat"])
    assert b["acciones"][0] == "la dirección es PDTE. RIESCO 5903, LAS CONDES" and "5903" in b["explicacion"]


def test_no_propone_fuera_de_la_comuna_ni_otra_comuna_ni_calles_con_muchos_numeros(mundo, monkeypatch):
    monkeypatch.setattr(udh, "territorio", lambda *a: udh.TERRITORIO_FUERA)
    _catalogo_riesco(mundo["cat"])
    assert udh.propuestas_misma_calle(mundo["cat"], "PDETE RIESCO 2903", "LAS CONDES") == []  # punto fuera
    monkeypatch.setattr(udh, "territorio", lambda *a: udh.TERRITORIO_DENTRO)
    assert udh.propuestas_misma_calle(mundo["cat"], "PDETE RIESCO 2903", "VITACURA") == []    # otra comuna
    assert udh.propuestas_misma_calle(mundo["cat"], "APOQUINDO 2903", "LAS CONDES") == []     # otra calle


def test_calle_con_demasiados_numeros_no_es_una_propuesta(mundo, monkeypatch):
    monkeypatch.setattr(udh, "territorio", lambda *a: udh.TERRITORIO_DENTRO)
    _catalogo_riesco(mundo["cat"], extra=("1000", "2000", "3000"))
    assert udh.propuestas_misma_calle(mundo["cat"], "PDETE RIESCO 2903", "LAS CONDES") == []


def test_pdete_se_compara_como_presidente():
    from atlas_core.catalogo_destinos import forma_comparable_direccion
    assert forma_comparable_direccion("PDETE RIESCO 2903") == forma_comparable_direccion("PDTE. RIESCO 2903")
