"""P0 18/12 (guía 494023) -- ninguna guía ingresada queda invisible.

494023 se procesó y se guardó, pero su transporte se leyó con un dígito de
menos, la regla P-028 lo descartó y la guía no apareció en ninguna pantalla.
Estas pruebas fijan la solución general (requisitos de Javier):

1/2. toda guía vigente sin transporte confiable tiene tarjeta en Revisión, sin
     corte de fecha, y ninguna regeneración la pierde;
3.   la lectura OCR original (aunque descartada) se conserva y se muestra;
4.   B1 corrige desde la tarjeta con vista previa y confirmación;
5.   viajes candidatos explicados, nunca asociados solos;
6.   correlativas con transporte a un dígito o fechas contradictorias;
8.   categoría individual de cada imagen ingresada;
9.   invariante: ninguna fila en revisión sin representación visible.

Sólo datos sintéticos."""
from __future__ import annotations

import json

import pytest

from atlas_core import documentos_sin_lectura as dsl
from atlas_core import visibilidad_documentos as vis
from atlas_core.b1_operador import OperadorB1, _confirmacion_lectura, instruccion_en_revision
from atlas_core.decisiones_pendientes import TIPOS_SOPORTADOS, crear_decision, regenerar_decisiones_persistidas
from atlas_core.revalidacion_documental import reconciliar_bandeja_decisiones
from atlas_core.sugerencias_transporte import candidatos_viaje, compatible_con_lectura
from tests.test_acciones_operacionales import COLUMNAS, _fila, entorno  # noqa: F401 -- fixture compartida
from tests.test_b1_fecha_emision import _bandeja, _escribir, _filas, _ledger


def _fila_494023(**extra):
    """Forma real de la fila 494023 (18/12): transporte descartado."""
    fila = {c: "" for c in COLUMNAS}
    fila.update({
        "archivo": "494023.jpeg", "estado_procesamiento": "OK", "numero_guia": "494023",
        "numero_transporte": "No encontrado", "fecha": "10-12-2026", "chofer": "No encontrado",
        "rut_chofer": "No encontrado", "cliente": "ARHACEROHATCOA", "patente_tracto": "AL1879",
        "indicador_revision": "REVISAR", "estado_documental": "REQUIERE_REVISION",
        "estado_operacional": "REQUIERE_REVISION", "fecha_ingesta_utc": "2026-12-18T17:48:34+00:00",
        "motivos_revision_documento": "CLIENTE_SIN_CORROBORAR | TRANSPORTE_AUSENTE | CHOFER_AUSENTE",
        "metricas_procesamiento_json": json.dumps({"transporte_leido_no_valido": "000037729"}),
    })
    fila.update(extra)
    return fila


def _fila_494024(**extra):
    fila = {c: "" for c in COLUMNAS}
    fila.update({
        "archivo": "494024.jpeg", "estado_procesamiento": "OK", "numero_guia": "494024",
        "numero_transporte": "0000379298", "fecha": "18-12-2026", "chofer": "ANDRES TORRES",
        "rut_chofer": "13.447.789-K", "cliente": "ARMACERO MATCO SA", "patente_tracto": "AL1879",
        "estado_documental": "REQUIERE_REVISION", "estado_operacional": "REQUIERE_REVISION",
        "fecha_ingesta_utc": "2026-12-18T17:48:56+00:00"})
    fila.update(extra)
    return fila


def _fila_493991(**extra):
    fila = {c: "" for c in COLUMNAS}
    fila.update({
        "archivo": "493991.jpeg", "estado_procesamiento": "OK", "numero_guia": "493991",
        "numero_transporte": "0000377299", "fecha": "18-12-2026", "chofer": "SALOMON PIZARRO",
        "rut_chofer": "18091588-5", "cliente": "EBEMA SA", "patente_tracto": "TG8925",
        "estado_documental": "OK", "estado_operacional": "OK"})
    fila.update(extra)
    return fila


def _de_tipo(decisiones, tipo, archivo=None):
    return [d for d in decisiones if d.get("tipo") == tipo
            and (archivo is None or (d.get("documento") or {}).get("archivo") == archivo)]


HOY = __import__("datetime").date(2026, 12, 18)

# ------------------------------------------------------------------ requisito 2


@pytest.mark.parametrize("extra, motivo", [
    ({}, vis.MOTIVO_TRANSPORTE_DESCARTADO),
    ({"metricas_procesamiento_json": "{}"}, vis.MOTIVO_TRANSPORTE_NO_LEIDO),
    ({"metricas_procesamiento_json": "{}", "numero_transporte": ""}, vis.MOTIVO_TRANSPORTE_NO_LEIDO),
    ({"metricas_procesamiento_json": "{}", "motivos_revision_documento": "TRANSPORTE_AUSENTE_SIN_ETIQUETA"},
     vis.MOTIVO_TRANSPORTE_SIN_ETIQUETA),
    ({"numero_transporte": "000036042"}, vis.MOTIVO_TRANSPORTE_INCOMPLETO),
    ({"numero_transporte": "T-1"}, None),                # letras: sólo datos sintéticos (P-028)
    ({"numero_transporte": "0000377298"}, None),
    ({"estado_procesamiento": "SUPERADO"}, None),
    ({"estado_procesamiento": "ERROR"}, None),          # es de DOCUMENTO_SIN_LECTURA
    ({"numero_guia": "No encontrado"}, None),           # es de DOCUMENTO_SIN_LECTURA
])
def test_toda_guia_vigente_sin_transporte_confiable_tiene_motivo(extra, motivo):
    aviso = vis.aviso_transporte(_fila_494023(**extra))
    assert (aviso or {}).get("motivo") == motivo


def test_494023_tiene_tarjeta_con_la_lectura_descartada_y_sin_proponer_valor():
    filas = [_fila_494023(), _fila_494024(), _fila_493991()]
    [tarjeta] = _de_tipo(vis.detectar_tarjetas(filas, hoy=HOY), vis.TIPO_TRANSPORTE)
    assert tarjeta["tipo"] in TIPOS_SOPORTADOS
    assert tarjeta["documento"] == {"archivo": "494023.jpeg", "numero_guia": "494023",
                                    "numero_transporte": "No encontrado"}
    assert tarjeta["motivos"] == [vis.MOTIVO_TRANSPORTE_DESCARTADO]
    # Requisito 3: la lectura original se conserva y se muestra.
    assert tarjeta["valor_documental"] == "000037729"
    assert {"tipo": "LECTURA_OCR_DESCARTADA", "valor": "000037729"} in tarjeta["evidencias"]
    assert tarjeta["contexto"]["lectura_ocr"] == {"numero_transporte": "000037729"}
    # Nunca completa la lectura ni elige un viaje por su cuenta.
    assert tarjeta["valor_normalizado"] == "" and tarjeta["candidatos"] == []
    assert tarjeta["acciones_permitidas"] == ["POSPONER"]
    assert tarjeta["contexto"]["guia_historica"] is False


def test_la_tarjeta_incompleta_conserva_la_identidad_de_p028():
    """Una tarjeta TRANSPORTE_INVALIDO ya publicada (480728) no reaparece como nueva."""
    fila = _fila_494023(archivo="480728.jpg", numero_guia="480728", numero_transporte="000036042",
                        metricas_procesamiento_json="{}")
    [tarjeta] = _de_tipo(vis.detectar_tarjetas([fila], hoy=HOY), vis.TIPO_TRANSPORTE)
    previa = crear_decision(
        tipo="TRANSPORTE_INVALIDO", entidad="DOCUMENTO", archivo="480728.jpg", numero_guia="480728",
        numero_transporte="000036042", campo="numero_transporte", valor_documental="000036042",
        valor_normalizado="", identidad_resuelta=None, candidatos=[], motivos=["TRANSPORTE_INCOMPLETO"],
        evidencias=[{"tipo": "TRANSPORTE_LEIDO_NO_VALIDO", "valor": "000036042"}], acciones_permitidas=["POSPONER"])
    assert tarjeta["decision_id"] == previa["decision_id"]


@pytest.mark.parametrize("guia, ingreso, fecha", [
    ("472126", "2026-08-19T10:00:00+00:00", "19-08-2026"),
    ("482813", "2026-10-23T10:00:00+00:00", "23-10-2026"),
])
def test_guias_historicas_reciben_tarjeta_sin_corte_de_fecha(guia, ingreso, fecha):
    """Requisito 10: el corte del 28/10 no impide localizar documentos invisibles;
    la tarjeta advierte que es de un período anterior."""
    fila = _fila_494023(archivo=f"{guia}.jpeg", numero_guia=guia, fecha=fecha, fecha_ingesta_utc=ingreso,
                        metricas_procesamiento_json="{}")
    [tarjeta] = _de_tipo(vis.detectar_tarjetas([fila], hoy=HOY), vis.TIPO_TRANSPORTE)
    assert tarjeta["contexto"]["guia_historica"] is True
    assert tarjeta["motivos"] == [vis.MOTIVO_TRANSPORTE_NO_LEIDO]


# ------------------------------------------------------------------ requisito 5


def test_candidatos_explicados_y_contradicciones_visibles():
    filas = [_fila_494023(), _fila_494024(), _fila_493991()]
    candidatos = candidatos_viaje(filas[0], filas, lectura_ocr="000037729")
    por_transporte = {c["numero_transporte"]: c for c in candidatos}
    primero = candidatos[0]
    assert primero["numero_transporte"] == "0000379298"
    assert {"FOLIO_CORRELATIVO", "PATENTE", "CLIENTE"} <= set(primero["senales"])
    # P-036 fase 2: la lectura OCR «000037729» no es compatible con 0000379298
    # (sólo con 0000377298/0000377299): es una contradicción visible.
    assert primero["conflictos"] == ["NO_COINCIDE_CON_LECTURA_OCR", "OTRA_FECHA"]
    assert primero["nivel"] == "DUDOSO"
    # 0000377299 es compatible con la lectura parcial, pero es otro camión: nunca segura.
    lejano = por_transporte["0000377299"]
    assert "LECTURA_PARCIAL" in lejano["senales"] and "OTRA_PATENTE" in lejano["conflictos"]
    assert lejano["nivel"] == "DUDOSO" and lejano["puntaje"] < primero["puntaje"]


@pytest.mark.parametrize("lectura, transporte, compatible", [
    ("000037729", "0000377299", True), ("000037729", "0000377298", True), ("000037729", "0000379298", False),
    ("000037729", "0000037729", True), ("37729", "0000377290", True), ("000036042", "0000360424", True),
    ("000036042", "0000361042", True), ("000036042", "0000370042", False), ("", "0000377298", False), ("ABC", "0000377298", False),
])
def test_compatibilidad_con_lectura_parcial_sin_completarla(lectura, transporte, compatible):
    assert compatible_con_lectura(lectura, transporte) is compatible


def test_sin_senales_suficientes_no_hay_candidato():
    otra = _fila_493991(numero_guia="480000", archivo="480000.jpeg", fecha="01-01-2026")
    assert candidatos_viaje(_fila_494023(), [_fila_494023(), otra], lectura_ocr="") == []


# ------------------------------------------------------------------ requisito 6


def test_correlativas_con_fecha_contradictoria_son_una_discrepancia_de_ambas_guias():
    # P-036 fase 2: UNA tarjeta por discrepancia (antes una por guía), con las dos guías.
    [tarjeta] = _de_tipo(vis.detectar_tarjetas([_fila_494023(), _fila_494024()], hoy=HOY), vis.TIPO_INCONSISTENCIA)
    assert (tarjeta["documento"]["numero_guia"], tarjeta["campo"], tarjeta["valor_documental"]) == (
        "494023", "fecha", "10-12-2026")
    assert tarjeta["motivos"] == [vis.MOTIVO_FECHA_CORRELATIVA]
    assert [(d["numero_guia"], d["valor"]) for d in tarjeta["contexto"]["documentos_involucrados"]] == [
        ("494023", "10-12-2026"), ("494024", "18-12-2026")]
    assert tarjeta["contexto"]["guias_sin_respaldo"] == ["494023", "494024"]


def test_transporte_que_difiere_en_un_digito_de_su_correlativa():
    filas = [_fila_494023(numero_transporte="0000377298", fecha="18-12-2026"), _fila_494024()]
    [tarjeta] = _de_tipo(vis.detectar_tarjetas(filas, hoy=HOY), vis.TIPO_INCONSISTENCIA)
    assert {d["numero_guia"] for d in tarjeta["contexto"]["documentos_involucrados"]} == {"494023", "494024"}
    assert tarjeta["motivos"] == [vis.MOTIVO_TRANSPORTE_UN_DIGITO]


def test_la_discrepancia_sigue_mientras_una_lectura_no_este_respaldada():
    filas = [_fila_494023(numero_transporte="0000377298", fecha="18-12-2026"), _fila_494024()]
    ledger = [{"tipo": "CORRECCION_DOCUMENTAL_OPERADOR", "campo": "numero_transporte", "actor": "B1",
               "confirmado_por": "mbt:admin.mbt", "valor_corregido": "0000377298",
               "documento": {"archivo": "494023.jpeg"}}]
    [tarjeta] = _de_tipo(vis.detectar_tarjetas(filas, aplicaciones=ledger, hoy=HOY), vis.TIPO_INCONSISTENCIA)
    # La identidad no cambia al respaldar una lectura: sigue anclada en el menor folio.
    assert tarjeta["documento"]["numero_guia"] == "494023"
    assert tarjeta["contexto"]["guias_sin_respaldo"] == ["494024"]
    assert tarjeta["contexto"]["documentos_involucrados"][0]["respaldada_por_persona"] is True
    # Una confirmación humana de la otra lectura cierra el aviso.
    ledger.append({"tipo": vis.TIPO_LEDGER_CONFIRMACION, "campo": "numero_transporte", "actor": "B1",
                   "confirmado_por": "mbt:admin.mbt", "valor_confirmado": "0000379298",
                   "documento": {"archivo": "494024.jpeg"}})
    assert not _de_tipo(vis.detectar_tarjetas(filas, aplicaciones=ledger, hoy=HOY), vis.TIPO_INCONSISTENCIA)


def test_una_confirmacion_automatica_no_respalda_nada():
    filas = [_fila_494023(fecha="18-12-2026", numero_transporte="0000377298"), _fila_494024()]
    ledger = [{"tipo": vis.TIPO_LEDGER_CONFIRMACION, "campo": "numero_transporte", "actor": "ATLAS_AUTOMATICO",
               "valor_confirmado": "0000379298", "documento": {"archivo": "494024.jpeg"}}]
    [tarjeta] = _de_tipo(vis.detectar_tarjetas(filas, aplicaciones=ledger, hoy=HOY), vis.TIPO_INCONSISTENCIA)
    assert tarjeta["contexto"]["guias_sin_respaldo"] == ["494023", "494024"]


@pytest.mark.parametrize("cambios", [
    {"patente_tracto": "TG8925"},             # otro camión: no son correlativas del mismo viaje
    {"numero_guia": "494030", "archivo": "494030.jpeg"},  # a más de 3 folios
])
def test_sin_mismo_tracto_o_lejos_en_folio_no_hay_aviso(cambios):
    filas = [_fila_494023(fecha="10-12-2026"), _fila_494024(**cambios)]
    assert not _de_tipo(vis.detectar_tarjetas(filas, hoy=HOY), vis.TIPO_INCONSISTENCIA)


# ------------------------------------------------------------------ requisito 3


def test_texto_ocr_junto_a_las_etiquetas_se_muestra_tal_cual(tmp_path):
    from atlas_core.trazabilidad_ocr import ruta_traza_ocr

    def bloque(texto, x0, y0, x1, y1):
        return {"texto": texto, "bounding_box": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], "confianza": 0.9}
    bloques = [bloque("HORA SALIDA", 418, 554, 485, 568), bloque("1316105", 525, 553, 571, 569),
               bloque("Nro.TRANSPORTE", 418, 564, 495, 578), bloque("000037729", 527, 565, 581, 578),
               bloque("FECHA DE EMISION", 120, 488, 205, 506), bloque("10-12-2026", 254, 494, 310, 506),
               bloque("ORDEN DE COMPRA", 417, 494, 499, 507)]
    carpeta = tmp_path / "operacion" / "trazas_ocr"
    carpeta.mkdir(parents=True)
    ruta_traza_ocr(carpeta, "494023.jpeg").write_text(json.dumps({
        "schema_version": 2, "imagen": {"referencia": "494023.jpeg"},
        "ocr": {"lineas": [b["texto"] for b in bloques], "bloques": bloques, "estado_bloques": "DISPONIBLES"},
    }), encoding="utf-8")
    lectura = vis.lectura_ocr_documento(tmp_path, "494023.jpeg")
    assert lectura["numero_transporte"] == ["000037729"]      # sin la hora del renglón de arriba
    assert lectura["fecha"] == ["10-12-2026"]                 # sin el rótulo vecino
    assert vis.lectura_ocr_documento(tmp_path, "otra.jpeg") == {}


# ------------------------------------------------------------------ requisito 9


def test_invariante_ninguna_fila_en_revision_sin_representacion():
    filas = [_fila_494023(), _fila_494024(), _fila_493991(),
             {**_fila_494023(), "archivo": "x.jpeg", "estado_procesamiento": "ERROR", "numero_guia": ""},
             {**_fila_494023(), "archivo": "s.jpeg", "estado_procesamiento": "SUPERADO", "numero_guia": ""}]
    huerfanas = vis.documentos_sin_representacion(filas, [])
    assert {h["archivo"] for h in huerfanas} == {"494023.jpeg", "x.jpeg"}  # 494024 está en un viaje
    tarjetas = vis.detectar_tarjetas(filas, hoy=HOY) + dsl.detectar_decisiones(filas)
    assert vis.documentos_sin_representacion(filas, tarjetas) == []


# ------------------------------------------------------- regeneración y bandeja


@pytest.fixture
def con_494023(entorno):
    filas = _filas(entorno) + [_fila_494023(patente_tracto="KN5439")]
    _escribir(entorno, filas)
    return entorno


def test_ninguna_regeneracion_pierde_la_tarjeta(con_494023):
    e = con_494023
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"])
    [tarjeta] = _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE)
    # Una reconciliación con alcance en OTRA guía no la toca.
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"], guias_objetivo={"500001"})
    assert [t["decision_id"] for t in _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE)] == [tarjeta["decision_id"]]
    # Ni la regeneración genérica sin decisiones previas.
    regeneradas = regenerar_decisiones_persistidas(
        decisiones=[], carpeta_catalogos=e["raiz"] / "catalogos_privados", ruta_dataset=e["dataset"])
    assert [d["decision_id"] for d in _de_tipo(regeneradas, vis.TIPO_TRANSPORTE)] == [tarjeta["decision_id"]]
    # La red de seguridad no duplica.
    vis.reconciliar_bandeja(raiz_atlas=e["raiz"])
    ids = [d["decision_id"] for d in _bandeja(e)]
    assert len(ids) == len(set(ids))


def test_red_de_seguridad_publica_sin_alcance_y_retira_lo_resuelto(con_494023):
    e = con_494023
    error = {**_fila_494023(), "archivo": "ilegible.jpeg", "numero_guia": "", "estado_procesamiento": "ERROR",
             "error": "OCR falló"}
    _escribir(e, _filas(e) + [error])
    resultado = vis.reconciliar_bandeja(raiz_atlas=e["raiz"])
    assert resultado["cambio"] is True
    assert _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "494023.jpeg")
    assert _de_tipo(_bandeja(e), dsl.TIPO_DECISION, "ilegible.jpeg")
    assert vis.documentos_sin_representacion(_filas(e), _bandeja(e)) == []
    assert vis.reconciliar_bandeja(raiz_atlas=e["raiz"])["cambio"] is False  # idempotente
    _escribir(e, [f if f["archivo"] != "494023.jpeg" else {**f, "numero_transporte": "0000900777"}
                  for f in _filas(e)])
    vis.reconciliar_bandeja(raiz_atlas=e["raiz"])
    assert not _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "494023.jpeg")

def _pull_visibilidad(raiz, monkeypatch, reintento=lambda **k: {}):
    import sincronizar_mobile_cloud as smc
    monkeypatch.setattr(smc, "sincronizar_envios_cloud", lambda *a, **k: {"confirmados": []})
    for funcion in ("sincronizar_licencias_cloud", "extraer_licencias_pendientes", "identificar_patentes_documentos",
                    "extraer_vencimientos_vehiculos", "publicar_asignaciones_cloud"):
        monkeypatch.setattr(smc, funcion, lambda *a, **k: {"ok": True})
    # Por ruta de importación: el PULL importa estas funciones al vuelo.
    monkeypatch.setattr("atlas_core.recuperacion_incremental.ejecutar_en_ciclo_pull", lambda **k: {})
    monkeypatch.setattr("atlas_core.reintento_rutas_pendientes.ejecutar_en_ciclo_pull", reintento)
    monkeypatch.delenv("ATLAS_PULL_AUTORIZACION", raising=False)
    escritor = type("E", (), {"vigente": True, "__init__": lambda s, **k: None, "__enter__": lambda s: s,
                              "__exit__": lambda s, *a: None, "adquirir": lambda s: True})
    repositorio = type("Repositorio", (), {"raiz_atlas": raiz})()
    return smc.ejecutar_pull_con_escritor(
        base_url="https://cloud.falsa", token_motor="x", consumidor="pc", repositorio=repositorio, timeout=1,
        procesar=True, dataset=None, carpeta_catalogos=None, fabrica_escritor=escritor)


def test_ciclo_pull_publica_las_tarjetas_de_guias_ya_existentes(con_494023, monkeypatch):
    """Al instalar, las guías invisibles ya existentes (472126, 482187, …)
    reciben tarjeta en el siguiente ciclo PULL, sin esperar un ingreso."""
    e = con_494023
    assert not _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE)
    resultado = _pull_visibilidad(e["raiz"], monkeypatch)
    assert resultado["visibilidad_documentos"]["cambio"] is True
    assert _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "494023.jpeg")
    assert vis.documentos_sin_representacion(_filas(e), _bandeja(e)) == []
    # Sin cambios el ciclo no reescribe la bandeja ni informa nada.
    assert "visibilidad_documentos" not in _pull_visibilidad(e["raiz"], monkeypatch)


def test_ciclo_pull_cede_la_fase_de_visibilidad_al_operador(con_494023, monkeypatch):
    from atlas_core import exclusion_local as el
    e = con_494023
    solicitud = el.SolicitudTurno(e["raiz"])
    try:
        # El operador Desktop pide el turno durante la fase anterior.
        resultado = _pull_visibilidad(e["raiz"], monkeypatch, reintento=lambda **k: (solicitud.registrar(), {})[1])
    finally:
        solicitud.retirar()
    assert "visibilidad_documentos" not in resultado
    assert resultado["cedido_a_operador"] == {"fase": "visibilidad_documentos"}
    assert not _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE)


def test_falla_de_visibilidad_no_corta_el_ciclo_pull(con_494023, monkeypatch):
    monkeypatch.setattr(vis, "reconciliar_bandeja", lambda **k: (_ for _ in ()).throw(OSError("disco")))
    resultado = _pull_visibilidad(con_494023["raiz"], monkeypatch)
    assert "OSError" in resultado["visibilidad_documentos"]["motivo"]


# ------------------------------------------------------------- B1 en la tarjeta


def test_b1_escribe_el_transporte_desde_la_tarjeta_con_vista_previa(con_494023):
    e = con_494023
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"])
    [tarjeta] = _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE)
    assert instruccion_en_revision(tarjeta, "el transporte es 0000900777") == \
        "El transporte de la guía 494023 es 0000900777"
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    previo = b1.atender("p0inv", f"@revision:{tarjeta['decision_id']} el transporte es 0000900777")
    assert previo["estado"] == "PREVIEW_PENDIENTE", previo
    assert next(f for f in _filas(e) if f["archivo"] == "494023.jpeg")["numero_transporte"] == "No encontrado"
    assert b1.atender("p0inv", "si")["estado"] == "EJECUTADA"
    fila = next(f for f in _filas(e) if f["archivo"] == "494023.jpeg")
    assert fila["numero_transporte"] == "0000900777"
    assert not _de_tipo(_bandeja(e), vis.TIPO_TRANSPORTE, "494023.jpeg")


def test_b1_confirma_una_lectura_correlativa_sin_cambiar_el_dato(entorno):
    e = entorno
    filas = [f for f in _filas(e)] + [_fila("500003", numero_transporte="0000900011")]
    _escribir(e, filas)
    reconciliar_bandeja_decisiones(raiz_atlas=e["raiz"])
    tarjetas = _de_tipo(_bandeja(e), vis.TIPO_INCONSISTENCIA)
    [tarjeta] = [t for t in tarjetas
                 if "500003" in {d["numero_guia"] for d in t["contexto"]["documentos_involucrados"]}]
    b1 = OperadorB1(e["raiz"], usuario="JAVIER")
    # P-036 fase 2: con dos lecturas sin respaldo, «es correcto» es ambiguo.
    ambiguo = b1.atender("p0conf", f"@revision:{tarjeta['decision_id']} es correcto")
    assert ambiguo["estado"] == "ACLARACION_REQUERIDA" and "ambas son correctas" in ambiguo["mensaje"]
    previo = b1.atender("p0conf", f"@revision:{tarjeta['decision_id']} la guía 500003 es correcta")
    assert previo["estado"] == "PREVIEW_PENDIENTE", previo
    assert "no se cambia el dato" in previo["mensaje"]
    assert "el transporte 0000900011 de la guía 500003 es correcto" in previo["mensaje"]
    assert b1.atender("p0conf", "si")["estado"] == "EJECUTADA"
    assert next(f for f in _filas(e) if f["numero_guia"] == "500003")["numero_transporte"] == "0000900011"
    [confirmacion] = [a for a in _ledger(e) if a.get("tipo") == vis.TIPO_LEDGER_CONFIRMACION]
    assert confirmacion["valor_confirmado"] == "0000900011" and confirmacion["confirmado_por"]
    restantes = _de_tipo(_bandeja(e), vis.TIPO_INCONSISTENCIA)
    # La correlativa no respaldada sigue avisada, ahora frente a un valor confirmado.
    assert restantes and all("500003" not in t["contexto"]["guias_sin_respaldo"] for t in restantes)


def test_un_transporte_incompleto_nunca_se_confirma():
    tarjeta = {"tipo": "LECTURA_INCONSISTENTE", "campo": "fecha", "valor_documental": "18-12-2026",
               "documento": {"archivo": "494024.jpeg", "numero_guia": "494024"}}
    assert _confirmacion_lectura(tarjeta, "es correcto").accion == "DOCUMENTO_CONFIRMAR_LECTURA"
    assert _confirmacion_lectura(tarjeta, "la fecha es 18-12-2026") is None   # eso es una corrección
    assert _confirmacion_lectura({**tarjeta, "tipo": "TRANSPORTE_INVALIDO"}, "es correcto") is None


# ------------------------------------------------------------------ requisito 8


@pytest.mark.parametrize("resultado, fila, tarjetas, categoria", [
    ({"archivo": "a.jpeg", "encontrado": True, "sin_transporte": False},
     {"estado_procesamiento": "OK", "estado_documental": "OK", "estado_operacional": "OK"}, {}, "CORRECTO"),
    ({"archivo": "a.jpeg", "encontrado": True, "sin_transporte": True},
     {"estado_procesamiento": "OK", "estado_documental": "REQUIERE_REVISION"}, {"a.jpeg": ["TRANSPORTE_INVALIDO"]},
     "REVISION"),
    ({"archivo": "a.jpeg", "encontrado": True}, {"estado_procesamiento": "ERROR", "error": "OCR"},
     {"a.jpeg": ["DOCUMENTO_SIN_LECTURA"]}, "ERROR"),
    ({"archivo": "a.jpeg", "encontrado": True, "relectura": {"resultado": "RECHAZADA"}},
     {"estado_procesamiento": "OK"}, {}, "DUPLICADO"),
    ({"archivo": "a.jpeg", "encontrado": False}, None, {}, "ERROR"),
])
def test_categoria_individual_de_cada_imagen(resultado, fila, tarjetas, categoria):
    import resumen_procesamiento_desktop as resumen
    resumen._clasificar(resultado, fila, tarjetas)
    assert resultado["categoria"] == categoria
    assert resultado["tarjetas_revision"] == tarjetas.get("a.jpeg", [])
