"""Resolución de destinos duplicados mediante B1 (P0 11/12/2026).

Réplicas sintéticas de los casos reales (sin datos productivos):

* SANTA ISABEL 585, LAMPA: dos registros CONFIRMADOS a 535 m.
* GALVARINO 8501, QUILICURA: uno PENDIENTE a ~3 km y uno confirmado; rutas
  publicadas hacia el punto equivocado.
* PDTE. RIESCO 5903, LAS CONDES: dos registros del MISMO punto.

B1 consulta, Javier elige la ubicación, B1 propone el lote completo y sólo
el «sí» lo aplica con acciones oficiales; nunca se fusiona por parecido de
nombre ni se tocan otros destinos o kilómetros.
"""
import csv
import hashlib
import json

import pytest

from atlas_core import destino_operacional
from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from atlas_core.b1_operador import OperadorB1, interpretar_determinista
from atlas_core.catalogo_destinos import CatalogoDestinos, EstadoCalidadDestino, destino_consolidado_en
from atlas_core.decisiones_pendientes import generar_artefacto
from atlas_core.destino_alcance_b1 import es_destino_con_alcance
from atlas_core.destinos_duplicados_b1 import interpretar_consulta, interpretar_eleccion
from atlas_core.procesamiento_masivo import COLUMNAS
from tests.test_acciones_operacionales import _EscritorDisponible, _fila, _registrar_obra, entorno  # noqa: F401

CONV = "destinos-duplicados"
A = (-33.310665, -70.737609)   # SANTA ISABEL 585: confirmación con evidencia documental
B = (-33.307635, -70.733135)   # SANTA ISABEL 585: decisión R6 posterior, a 535 m
P = (-33.370934, -70.716168)   # GALVARINO 8501 pendiente (en realidad GALVARINO 441)
H = (-33.342163, -70.70097)    # GALVARINO 8501 confirmado por Javier
RIESCO = (-33.404134, -70.572061)


def _sha(ruta):
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _catalogo(caso):
    return CatalogoDestinos(caso["cat"] / "destinos_maestros.json", ruta_clientes=caso["cat"] / "clientes.json")


def _crear(caso, direccion, comuna, punto, calidad="CONFIRMADO", fuente="CONFIRMACION_DESTINOS_D3_2026-08-11",
           observacion=""):
    return _catalogo(caso).crear(
        cliente_id="", pais="CHILE", nombre_destino=direccion.split(",")[0], direccion=direccion, comuna=comuna,
        region="METROPOLITANA", latitud=punto[0] if punto else None, longitud=punto[1] if punto else None,
        estado_calidad=EstadoCalidadDestino(calidad), fuente=fuente, observacion=observacion)


def _decision(guia, direccion, comuna, ruta, *, decision_id=None, destino_id=None, tipo=destino_operacional.TIPO):
    entrada = {"decision_id": decision_id or f"ACCION_OPERACIONAL:{guia}", "tipo": tipo,
               "accion": "CORREGIR_DESTINO_OPERACIONAL", "actor": "B1", "confirmado_por": "JAVIER_DESKTOP",
               "fecha": "2026-11-10T12:00:00+00:00",
               "documento": {"archivo": f"{guia}.jpeg", "numero_guia": guia, "numero_transporte": "0000900001"}}
    if tipo == destino_operacional.TIPO:
        entrada.update(destino_operacional={"direccion": direccion, "comuna": comuna}, ruta_operacional=ruta,
                       destino_anterior={"direccion": "", "comuna": ""}, conservar_estado_operacional=False)
    else:
        entrada.update(direccion_manual=direccion, comuna_manual=comuna, destino_id=destino_id)
    return entrada


def _ruta(punto, km):
    return {"latitud_entrega": str(punto[0]), "longitud_entrega": str(punto[1]), "distancia_km": km,
            "duracion_min": "9", "proveedor_ruta": "PRUEBA", "estado_ruta": "RUTA_CALCULADA",
            "comuna": "LAMPA", "planta_origen_id": "COLINA"}


def _escribir(caso, filas, ledger):
    with caso["dataset"].open("w", newline="", encoding="utf-8-sig") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";")
        escritor.writeheader()
        escritor.writerows(filas)
    (caso["actual"] / "decisiones_aplicadas.json").write_text(
        json.dumps({"schema_version": 1, "aplicaciones": ledger}), encoding="utf-8")
    generar_artefacto(ruta_dataset=caso["dataset"], carpeta_catalogos=caso["cat"], decisiones=[])


@pytest.fixture
def caso(entorno, monkeypatch):  # noqa: F811
    escritor = _EscritorDisponible()
    capa = CapaAccionesOperacionales(entorno["raiz"], fabrica_escritor=lambda: escritor)
    llamadas = []

    def ruta_hacia_ubicacion(planta_id, comuna, ubicacion, **_):
        llamadas.append((float(ubicacion["latitud_entrega"]), float(ubicacion["longitud_entrega"])))
        return {**{k: str(v) for k, v in ubicacion.items()}, "comuna": comuna, "planta_origen_id": planta_id,
                "coordenadas_confirmadas": True, "distancia_km": "5.0564", "duracion_min": "8",
                "proveedor_ruta": "PRUEBA", "estado_ruta": destino_operacional.RUTA_CALCULADA}
    monkeypatch.setattr(destino_operacional, "ruta_hacia_ubicacion", ruta_hacia_ubicacion)
    return {**entorno, "capa": capa, "escritor": escritor, "rutas": llamadas,
            "b1": OperadorB1(entorno["raiz"], usuario="JAVIER_DESKTOP", capa=capa)}


@pytest.fixture
def santa_isabel(caso):
    a = _crear(caso, "SANTA ISABEL 585, LAMPA, CHILE", "LAMPA", A,
               observacion="ACLARACION_UBICACION: bodega compartida; aquí sí se entrega.")
    b = _crear(caso, "SANTA ISABEL 585", "LAMPA", B, fuente="DECISION_HUMANA_R6:3c5a")
    distinto = _crear(caso, "SANTA ISABEL 585, PROVIDENCIA", "PROVIDENCIA", (-33.4470, -70.6300))
    otro = _crear(caso, "AV CENTRAL 8260, LO ESPEJO", "LO ESPEJO", (-33.522351, -70.697333))
    obra = _registrar_obra(caso["capa"], caso["cliente"].cliente_id, "ARMACERO MATCO SA")
    for destino in (a, b):
        vinculo = caso["capa"].previsualizar("OBRA_VINCULAR_DESTINO", {"obra_id": obra, "destino_id": destino.destino_id},
                                             actor="JAVIER")
        assert caso["capa"].ejecutar(vinculo["token"], actor="JAVIER", confirmado_por="JAVIER")["estado"] == "APLICADA"
    filas = [
        # Destino humano con ruta guardada hacia B (debe recalcularse si se elige A).
        _fila("484436", despachar_a_crudo="SANTA ISABEL 585 SANTIAGO LAMPA", planta_origen_id="COLINA"),
        # Destino humano con ruta guardada hacia A (no cambia si se elige A).
        _fila("484437", despachar_a_crudo="SANTA ISABEL SSS SANTIAGO LAVPA", planta_origen_id="COLINA"),
        # Destino humano con ruta pendiente (caso 493364).
        _fila("493364", despachar_a_crudo="SANTA ISABEL S85 SANTIAGO LAMPA", estado_ruta="REQUIERE_REVISION",
              planta_origen_id="COLINA"),
        # Decisión R6 que cita el registro B; ruta del documento a otro punto (caso 482458).
        _fila("482458", despachar_a_crudo="SANTA ISABEL 585", distancia_km="24.7765", localidad_entrega="LAMPA",
              planta_origen_id="COLINA"),
        # Cita el registro que se conserva pero sin punto guardado: sus km pueden
        # ser del punto equivocado (caso GALVARINO 482597), así que se recalcula.
        _fila("482597", despachar_a_crudo="SANTA ISABEL 585", distancia_km="7.7", localidad_entrega="LAMPA",
              planta_origen_id="COLINA"),
        # Rutas sólo desde el documento con los MISMOS km, desde la misma planta,
        # que una ruta con punto guardado (huella): 484902 llega a B (como
        # 484436) y se recalcula; 484903 llega a A (como 484437) y no cambia.
        _fila("484902", despachar_a_crudo="SANTA ISABEL 585 LAMPA", distancia_km="5.9000",
              localidad_entrega="Lampa", planta_origen_id="COLINA"),
        _fila("484903", despachar_a_crudo="SANTA ISABEL 585 LAMPA", distancia_km="5.0564",
              localidad_entrega="Lampa", planta_origen_id="COLINA"),
        # Ruta calculada sólo desde el documento: sin punto registrado, se conserva.
        _fila("482229", despachar_a_crudo="SANTA ISABEL 585 SANTIAGO LAMPA", distancia_km="6.5048",
              localidad_entrega="Lampa", planta_origen_id="COLINA"),
        # Misma calle y número en otra comuna: destino distinto.
        _fila("490001", despachar_a_crudo="SANTA ISABEL 585 PROVIDENCIA", distancia_km="12.1",
              localidad_entrega="Providencia", planta_origen_id="COLINA"),
        # Otro destino: nunca se toca.
        _fila("474172", despachar_a_crudo="AV, CENTRAL 8260", distancia_km="31.4", localidad_entrega="Lo Espejo",
              planta_origen_id="COLINA"),
    ]
    ledger = [
        _decision("484436", "SANTA ISABEL 585", "LAMPA", _ruta(B, "5.9")),
        _decision("484437", "SANTA ISABEL 585", "LAMPA", _ruta(A, "5.0564")),
        _decision("493364", "SANTA ISABEL 585 SANTIAGO", "LAMPA",
                  {"estado_ruta": "PENDIENTE", "motivo": "GEOCODIFICACION_CONTRADICE_COMUNA_CONFIRMADA"}),
        _decision("482458", "SANTA ISABEL 585", "LAMPA", None, decision_id="3c5a", destino_id=b.destino_id,
                  tipo="DESTINO_NO_RESUELTO"),
        _decision("482597", "SANTA ISABEL 585", "LAMPA", None, decision_id="9e07", destino_id=a.destino_id,
                  tipo="DESTINO_NO_RESUELTO"),
    ]
    _escribir(caso, filas, ledger)
    return {**caso, "a": a, "b": b, "distinto": distinto, "otro": otro, "obra": obra}


def _ledger(caso):
    return json.loads((caso["actual"] / "decisiones_aplicadas.json").read_text(encoding="utf-8"))["aplicaciones"]


def _filas(caso):
    with caso["dataset"].open(encoding="utf-8-sig", newline="") as archivo:
        return {f["numero_guia"]: f for f in csv.DictReader(archivo, delimiter=";")}


def _proyectadas(caso):
    ledger = {"aplicaciones": _ledger(caso)}
    return {g: destino_operacional.proyectar_destino(f, ledger) for g, f in _filas(caso).items()}


# ------------------------------------------------------------ interpretación


@pytest.mark.parametrize("texto, mencion", [
    ("destinos duplicados de SANTA ISABEL 585", "SANTA ISABEL 585"),
    ("Muéstrame las ubicaciones de GALVARINO 8501, Quilicura", "GALVARINO 8501, QUILICURA"),
    ("ubicaciones contradictorias del destino PDTE. RIESCO 5903", "PDTE. RIESCO 5903"),
    ("destinos duplicados", ""),
])
def test_consulta_se_reconoce(texto, mencion):
    assert interpretar_consulta(texto) == mencion


@pytest.mark.parametrize("texto, esperado", [
    ("la ubicación correcta de SANTA ISABEL 585 es la 1", ("SANTA ISABEL 585", 1)),
    ("La ubicacion de GALVARINO 8501 es la ubicación 2", ("GALVARINO 8501", 2)),
    ("para PDTE. RIESCO 5903 usa la ubicación 1", ("PDTE. RIESCO 5903", 1)),
    ("fusiona los duplicados de SANTA ISABEL 585 en la ubicación 2", ("SANTA ISABEL 585", 2)),
])
def test_eleccion_se_reconoce(texto, esperado):
    assert interpretar_eleccion(texto) == esperado


@pytest.mark.parametrize("texto", [
    "la coordenada del destino SANTA ISABEL 585 es -33.31, -70.73",
    "el destino de las guías 484834, 484835 es CERRO SAN LUIS 9890, QUILICURA",
    "la ubicación de SANTA ISABEL 585 es -33.307635, -70.733135",
])
def test_frases_existentes_no_cambian_de_significado(texto):
    assert interpretar_eleccion(texto) is None and interpretar_consulta(texto) is None
    assert interpretar_determinista(texto) is not None or es_destino_con_alcance(texto)


# ------------------------------------------------------------ consulta (solo lectura)


def test_consulta_presenta_ubicaciones_evidencia_y_guias_sin_escribir(santa_isabel):
    caso = santa_isabel
    huellas = {r: _sha(r) for r in (caso["dataset"], caso["cat"] / "destinos_maestros.json",
                                     caso["actual"] / "decisiones_aplicadas.json")}
    for respuesta in (caso["b1"].consultar("destinos duplicados de SANTA ISABEL 585"),
                      caso["b1"].atender(CONV, "destinos duplicados de SANTA ISABEL 585")):
        assert respuesta["estado"] == "RESULTADO_LECTURA", respuesta
        ubicaciones = respuesta["tablas"][0]["filas"]
        assert [f[0] for f in ubicaciones] == ["Ubicación 1", "Ubicación 2"]
        assert ubicaciones[0][1] == "-33.310665, -70.737609" and "bodega" not in ubicaciones[0][2]
        assert "confirmación de destinos" in ubicaciones[0][2] and "decisión humana en Revisión" in ubicaciones[1][2]
        assert "obra ARMACERO MATCO SA" in ubicaciones[0][2] and "obra ARMACERO MATCO SA" in ubicaciones[1][2]
        assert "535 m" in respuesta["mensaje"] and "Atlas no elige" in respuesta["mensaje"]
        # Mismo número en otra comuna = destino distinto; nunca se agrupa.
        assert "PROVIDENCIA" in respuesta["mensaje"] and "490001" in respuesta["mensaje"]
        guias = {f[0]: (f[1], f[2], f[3]) for f in respuesta["tablas"][1]["filas"]}
        assert guias == {
            "482458": ("24,78 km", "punto no registrado; su decisión cita uno de estos registros",
                       "decisión que cita el registro"),
            "482597": ("7,70 km", "punto no registrado; su decisión cita uno de estos registros",
                       "decisión que cita el registro"),
            "484436": ("5,90 km", "ubicación 2", "confirmado por persona"),
            "484437": ("5,06 km", "ubicación 1", "confirmado por persona"),
            "493364": ("sin km", "ruta pendiente", "confirmado por persona")}
        sin_punto = respuesta["tablas"][-1]
        assert sin_punto["filas"] == [
            ["5,06 km", "1", "ubicación 1 (mismos km desde la misma planta que la guía 484437)", "484903"],
            ["5,90 km", "1", "ubicación 2 (mismos km desde la misma planta que la guía 484436)", "484902"],
            ["6,50 km", "1", "no se puede saber: no se modifica", "482229"]]
    assert {r: _sha(r) for r in huellas} == huellas
    assert caso["b1"].pendiente(CONV) is None


def test_listado_general_solo_misma_calle_numero_y_comuna(santa_isabel):
    respuesta = santa_isabel["b1"].consultar("destinos duplicados")
    filas = respuesta["tablas"][0]["filas"]
    assert filas == [["SANTA ISABEL 585", "Lampa", "2", "2 ubicaciones (hasta 535 m)"]]


def test_misma_direccion_en_dos_comunas_pide_la_comuna(caso):
    _crear(caso, "VISTA CLARA 2351, CERRILLOS", "CERRILLOS", (-33.524258, -70.7149958))
    _crear(caso, "VISTA CLARA 2351, MAIPU", "MAIPU", (-33.51, -70.76))
    respuesta = caso["b1"].consultar("destinos duplicados de VISTA CLARA 2351")
    assert respuesta["estado"] == "ACLARACION_REQUERIDA" and "destinos distintos" in respuesta["mensaje"]
    assert caso["b1"].consultar("destinos duplicados de VISTA CLARA 2351, CERRILLOS")["mensaje"].startswith(
        "VISTA CLARA 2351 (Cerrillos) tiene un solo registro")


# ------------------------------------------------------------ propuesta y confirmación


def test_elegir_ubicacion_propone_lote_y_solo_el_si_aplica(santa_isabel):
    caso = santa_isabel
    b1 = caso["b1"]
    assert b1.consultar("la ubicación correcta de SANTA ISABEL 585 es la 1")["estado"] == "RECHAZADA"
    assert b1.consultar("la ubicación correcta de SANTA ISABEL 585 es la 1",
                        derivar_operacionales=True) == {"estado": "REQUIERE_OPERADOR"}
    antes = {r: _sha(r) for r in (caso["dataset"], caso["cat"] / "destinos_maestros.json",
                                  caso["actual"] / "decisiones_aplicadas.json")}
    preview = b1.atender(CONV, "la ubicación correcta de SANTA ISABEL 585 es la 1")
    assert preview["estado"] == "PREVIEW_PENDIENTE", preview
    assert {r: _sha(r) for r in antes} == antes  # la propuesta no escribe datos
    datos = preview["preview"]
    assert datos["guias_recalcular"] == ["482458", "482597", "484436", "484902", "493364"]
    assert datos["guias_sin_cambio"] == ["484437", "484903"]
    pasos = [f[0] for f in preview["tablas"][0]["filas"]]
    assert pasos == ["Registro duplicado", "Ruta", "Ruta", "Ruta", "Ruta", "Ruta"]  # obra ya vinculada a ambos
    assert "482229" not in str(datos) and "490001" not in str(datos) and "474172" not in str(datos)
    assert "se conservan sin cambios" in preview["mensaje"] and "¿Confirmas?" in preview["mensaje"]

    otro_antes = caso["otro"].a_dict()
    filas_antes = _filas(caso)
    ledger_antes = _ledger(caso)
    hecho = b1.atender(CONV, "sí")
    assert hecho["estado"] == "EJECUTADA", hecho
    assert "un solo registro vigente en la ubicación 1" in hecho["mensaje"]

    catalogo = {d.destino_id: d for d in _catalogo(caso).listar()}
    assert catalogo[caso["a"].destino_id] == caso["a"]                      # canónico intacto
    retirado = catalogo[caso["b"].destino_id]
    assert retirado.estado_vigencia == "INACTIVO" and destino_consolidado_en(retirado) == caso["a"].destino_id
    assert (retirado.latitud, retirado.longitud, retirado.fuente) == (B[0], B[1], "DECISION_HUMANA_R6:3c5a")
    assert "Ubicación elegida por persona (COORDENADAS_DISTANTES)" in retirado.observacion
    assert "a 535 m" in retirado.observacion
    assert catalogo[caso["distinto"].destino_id].estado_vigencia == "ACTIVO"  # otra comuna: intacto
    assert catalogo[caso["otro"].destino_id].a_dict() == otro_antes

    ledger = _ledger(caso)
    assert ledger[:len(ledger_antes)] == ledger_antes  # historial y confirmaciones originales intactos
    nuevas = ledger[len(ledger_antes):]
    assert sorted(e["documento"]["numero_guia"] for e in nuevas) == ["482458", "482597", "484436", "484902", "493364"]
    assert all(e["destino_operacional"] == {"direccion": "SANTA ISABEL 585", "comuna": "LAMPA"} for e in nuevas)
    assert {(float(e["ruta_operacional"]["latitud_entrega"]), float(e["ruta_operacional"]["longitud_entrega"]))
            for e in nuevas} == {A}
    assert set(caso["rutas"]) == {A}

    proyectadas = _proyectadas(caso)
    assert proyectadas["484436"]["distancia_km"] == "5.0564"
    assert proyectadas["484437"]["distancia_km"] == "5.0564"     # ya estaba ahí: misma decisión
    assert proyectadas["493364"]["estado_ruta"] == "RUTA_CALCULADA"
    filas = _filas(caso)
    assert proyectadas["484902"]["distancia_km"] == "5.0564"     # huella hacia B: recalculada a A
    for guia in ("482229", "484903", "490001", "474172"):  # sin punto atribuible, otra comuna, otro destino
        assert filas[guia]["distancia_km"] == filas_antes[guia]["distancia_km"]
        assert proyectadas[guia]["distancia_km"] == filas_antes[guia]["distancia_km"]
    tabla_rutas = hecho["tablas"][-1]
    assert tabla_rutas["columnas"] == ["Guía", "Km antes", "Km después"]
    assert ["484436", "5,90 km", "5,06 km"] in tabla_rutas["filas"]
    # Tras la fusión, «SANTA ISABEL 585» ya no es ambiguo y no queda nada que proponer.
    otra_vez = b1.atender(CONV, "la ubicación correcta de SANTA ISABEL 585 es la 1")
    assert otra_vez["estado"] == "ACLARACION_REQUERIDA" and "no hay duplicados" in otra_vez["mensaje"]
    assert b1.pendiente(CONV) is None
    assert b1.atender(CONV, "la ubicación correcta de SANTA ISABEL 585, LAMPA es la 1")["estado"] == "SIN_CAMBIOS"
    consulta = b1.consultar("destinos duplicados de SANTA ISABEL 585, LAMPA")
    assert consulta["mensaje"].startswith("SANTA ISABEL 585 (Lampa) tiene un solo registro")


def test_cancelar_no_deja_nada(santa_isabel):
    caso = santa_isabel
    antes = _sha(caso["cat"] / "destinos_maestros.json")
    assert caso["b1"].atender(CONV, "la ubicación correcta de SANTA ISABEL 585 es la 2")["estado"] == "PREVIEW_PENDIENTE"
    assert caso["b1"].atender(CONV, "no")["estado"] == "CANCELADA"
    assert caso["b1"].atender(CONV, "sí")["estado"] == "SIN_PREVIEW_PENDIENTE"
    assert _sha(caso["cat"] / "destinos_maestros.json") == antes


def test_ubicacion_inexistente_no_propone(santa_isabel):
    respuesta = santa_isabel["b1"].atender(CONV, "la ubicación correcta de SANTA ISABEL 585 es la 3")
    assert respuesta["estado"] == "ACLARACION_REQUERIDA" and "no existe la ubicación 3" in respuesta["mensaje"]
    assert santa_isabel["b1"].pendiente(CONV) is None


def test_elegir_la_ubicacion_del_registro_no_confirmado_conserva_historial(caso):
    """GALVARINO 8501: si Javier eligiera el punto del registro pendiente, el
    registro confirmado se conserva, se mueve a ese punto con nota y el
    pendiente se retira; ninguna observación previa se pierde."""
    h = _crear(caso, "GALVARINO 8501", "QUILICURA", H, fuente="DECISION_HUMANA_R6:9e07")
    p = _crear(caso, "GALVARINO 8501, QUILICURA, CHILE", "QUILICURA", P, calidad="PENDIENTE",
               fuente="REVERSION_DESTINOS_D3.1", observacion="REVERSION_D3.1: sin evidencia de despacho.")
    _escribir(caso, [_fila("484902", despachar_a_crudo="GALVARINO 8501 QUILICURA", distancia_km="13.1788",
                           localidad_entrega="Quilicura", planta_origen_id="COLINA")], [])
    consulta = caso["b1"].consultar("destinos duplicados de GALVARINO 8501")
    assert [f[0] for f in consulta["tablas"][0]["filas"]] == ["Ubicación 1", "Ubicación 2"]
    assert "pendiente" in consulta["tablas"][0]["filas"][1][2]
    preview = caso["b1"].atender(CONV, "la ubicación correcta de GALVARINO 8501 es la 2")
    assert preview["estado"] == "PREVIEW_PENDIENTE", preview
    assert [f[0] for f in preview["tablas"][0]["filas"]] == ["Registro duplicado", "Ubicación del destino"]
    assert caso["b1"].atender(CONV, "sí")["estado"] == "EJECUTADA"
    catalogo = {d.destino_id: d for d in _catalogo(caso).listar()}
    conservado, retirado = catalogo[h.destino_id], catalogo[p.destino_id]
    assert (conservado.latitud, conservado.longitud, conservado.estado_vigencia) == (P[0], P[1], "ACTIVO")
    assert f"coordenada_previa={H[0]},{H[1]}" in conservado.observacion
    assert retirado.estado_vigencia == "INACTIVO" and "REVERSION_D3.1" in retirado.observacion
    assert (retirado.latitud, retirado.longitud) == P


def test_mismo_punto_se_unifica_sin_eleccion_de_distancia(caso):
    """PDTE. RIESCO 5903: dos registros del mismo punto (duplicado real)."""
    primero = _crear(caso, "PDTE. RIESCO 5903, LAS CONDES, CHILE", "LAS CONDES", RIESCO,
                     fuente="CONFIRMACION_HUMANA_OBRAS_R2_2026-08-14")
    segundo = _crear(caso, "PDTE. RIESCO 5903", "LAS CONDES", RIESCO, fuente="DECISION_HUMANA_R6:c0c9")
    # 482378: su decisión cita el registro que se retira, pero ese registro está
    # en el mismo punto: su ruta ya llega a la ubicación elegida y no se toca.
    _escribir(caso, [_fila("482378", despachar_a_crudo="PDTE. RIESCO 5903", distancia_km="26.7231",
                           localidad_entrega="Las Condes", planta_origen_id="COLINA")],
              [_decision("482378", "PDTE. RIESCO 5903", "LAS CONDES", None, decision_id="c0c9",
                         destino_id=segundo.destino_id, tipo="DESTINO_NO_RESUELTO")])
    consulta = caso["b1"].consultar("destinos duplicados de PDTE. RIESCO 5903")
    assert "2 veces en el mismo punto" in consulta["mensaje"]
    preview = caso["b1"].atender(CONV, "para PDTE. RIESCO 5903 usa la ubicación 1")
    assert preview["estado"] == "PREVIEW_PENDIENTE", preview
    pendiente = caso["b1"].pendiente(CONV)
    assert len(pendiente["items"]) == 1
    parametros = pendiente["items"][0]["parametros"]
    assert pendiente["items"][0]["accion"] == "DESTINO_CONSOLIDAR_DUPLICADO"
    assert (parametros["destino_canonico_id"], parametros["destino_duplicado_id"]) == \
        (primero.destino_id, segundo.destino_id)
    assert "ubicacion_elegida" not in parametros  # mismo punto: la acción oficial lo admite sin elección
    assert preview["preview"]["guias_recalcular"] == [] and preview["preview"]["guias_sin_cambio"] == ["482378"]
    assert caso["b1"].atender(CONV, "sí")["estado"] == "EJECUTADA"
    assert caso["rutas"] == [] and _proyectadas(caso)["482378"]["distancia_km"] == "26.7231"
    assert destino_consolidado_en({d.destino_id: d for d in _catalogo(caso).listar()}[segundo.destino_id]) \
        == primero.destino_id


# ------------------------------------------------------------ acción oficial


def test_accion_solo_admite_distancia_con_ubicacion_elegida(caso):
    a = _crear(caso, "SANTA ISABEL 585, LAMPA, CHILE", "LAMPA", A)
    b = _crear(caso, "SANTA ISABEL 585", "LAMPA", B)
    otra = _crear(caso, "SANTA ISABEL 585, PROVIDENCIA", "PROVIDENCIA", A)
    capa = caso["capa"]
    sin = capa.previsualizar("DESTINO_CONSOLIDAR_DUPLICADO",
                             {"destino_canonico_id": a.destino_id, "destino_duplicado_id": b.destino_id}, actor="B1")
    assert sin["estado"] == "RECHAZADA" and sin["codigo"] == "AMBIGUEDAD_REQUIERE_HUMANO"
    con = capa.previsualizar("DESTINO_CONSOLIDAR_DUPLICADO", {"destino_canonico_id": a.destino_id,
                             "destino_duplicado_id": b.destino_id, "ubicacion_elegida": True}, actor="B1")
    assert con["estado"] == "PREVIEW" and any("queda sólo como historial" in c for c in con["consecuencias"])
    distinta = capa.previsualizar("DESTINO_CONSOLIDAR_DUPLICADO", {"destino_canonico_id": a.destino_id,
                                  "destino_duplicado_id": otra.destino_id, "ubicacion_elegida": True}, actor="B1")
    assert distinta["estado"] == "RECHAZADA"  # otra comuna nunca se fusiona, aunque se elija


def test_recalcular_ruta_vuelve_a_fijar_la_misma_direccion(santa_isabel):
    capa = santa_isabel["capa"]
    base = {"numero_guia": "484436", "direccion": "SANTA ISABEL 585", "comuna": "LAMPA"}
    assert capa.previsualizar("DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL", base, actor="B1")["estado"] == "SIN_CAMBIOS"
    forzada = capa.previsualizar("DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL", {**base, "recalcular_ruta": True},
                                 actor="B1")
    assert forzada["estado"] == "PREVIEW"
    assert any("la decisión anterior queda en el historial" in c for c in forzada["consecuencias"])


def test_km_iguales_hacia_dos_ubicaciones_no_se_atribuyen(santa_isabel):
    caso = santa_isabel
    filas = [_fila("500001", despachar_a_crudo="SANTA ISABEL 585", planta_origen_id="COLINA"),
             _fila("500002", despachar_a_crudo="SANTA ISABEL 585", planta_origen_id="COLINA"),
             _fila("500003", despachar_a_crudo="SANTA ISABEL 585 LAMPA", distancia_km="5.0", localidad_entrega="Lampa",
                   planta_origen_id="COLINA")]
    _escribir(caso, filas, [_decision("500001", "SANTA ISABEL 585", "LAMPA", _ruta(A, "5.0")),
                            _decision("500002", "SANTA ISABEL 585", "LAMPA", _ruta(B, "5.0"))])
    consulta = caso["b1"].consultar("destinos duplicados de SANTA ISABEL 585")
    assert consulta["tablas"][-1]["filas"] == [["5,00 km", "1", "no se puede saber: no se modifica", "500003"]]
    preview = caso["b1"].atender(CONV, "la ubicación correcta de SANTA ISABEL 585 es la 1")
    assert "500003" not in preview["preview"]["guias_recalcular"] and preview["preview"]["guias_recalcular"] == ["500002"]


def test_lote_pide_cada_recorrido_una_sola_vez_al_proveedor():
    from atlas_core.destinos_duplicados_b1 import _RutasDelLote
    from atlas_core.rutas.modelos import EstadoRuta

    class Resultado:
        def __init__(self, estado):
            self.estado = estado

    class Proveedor:
        nombre = "real"
        llamadas = 0
        estados = [EstadoRuta.REQUIERE_REVISION, EstadoRuta.RUTA_CALCULADA]

        def calcular_ruta(self, origen, destino, perfil):
            Proveedor.llamadas += 1
            return Resultado(self.estados.pop(0) if self.estados else EstadoRuta.RUTA_CALCULADA)

    rutas = _RutasDelLote(Proveedor())
    assert rutas.nombre == "real"
    assert rutas.calcular_ruta((1, 2), (3, 4), "driving-hgv").estado == EstadoRuta.REQUIERE_REVISION  # no se guarda
    for _ in range(5):
        assert rutas.calcular_ruta((1, 2), (3, 4), "driving-hgv").estado == EstadoRuta.RUTA_CALCULADA
    rutas.calcular_ruta((1, 2), (5, 6), "driving-hgv")
    assert Proveedor.llamadas == 3 and rutas.consultas == 3


def test_p028_lote_espacia_las_consultas_reales_en_tramos_por_minuto():
    """P-028: más de 60 consultas no se rechazan; se espacian (límite del proveedor)."""
    from atlas_core.destinos_duplicados_b1 import _RutasDelLote
    from atlas_core.rutas.modelos import EstadoRuta

    class Resultado:
        estado = EstadoRuta.RUTA_CALCULADA

    class Proveedor:
        llamadas = 0

        def calcular_ruta(self, origen, destino, perfil):
            Proveedor.llamadas += 1
            instantes.append(ahora[0])
            return Resultado()

    instantes = []
    ahora = [0.0]
    esperas = []

    def dormir(segundos):
        esperas.append(segundos)
        ahora[0] += segundos

    rutas = _RutasDelLote(Proveedor(), maximo_por_minuto=60, reloj=lambda: ahora[0], dormir=dormir)
    for i in range(130):
        rutas.calcular_ruta((1, 2), (3, i), "driving-hgv")
        ahora[0] += 0.1
    assert Proveedor.llamadas == 130
    # Nunca más de 60 consultas reales dentro de una ventana de 60 s.
    assert max(sum(1 for t in instantes if i <= t < i + 60) for i in instantes) <= 60
    assert instantes[-1] >= 120 and esperas and all(0 <= s <= 60.1 for s in esperas)


def test_p028_eleccion_con_mas_rutas_que_el_tramo_se_propone_completa(santa_isabel, monkeypatch):
    """P-028: el impacto completo se muestra y se confirma una sola vez."""
    import atlas_core.destinos_duplicados_b1 as duplicados
    monkeypatch.setattr(duplicados, "MAXIMO_RECALCULOS", 2)
    preview = santa_isabel["b1"].atender(CONV, "la ubicación correcta de SANTA ISABEL 585 es la 1")
    assert preview["estado"] == "PREVIEW_PENDIENTE", preview
    assert len(preview["preview"]["guias_recalcular"]) == 5
    assert "todo junto o nada" in preview["mensaje"] and "3 tramos" in preview["mensaje"]
    hecho = santa_isabel["b1"].atender(CONV, "sí")
    assert hecho["estado"] == "EJECUTADA", hecho
