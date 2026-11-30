"""P1.4: gestión de aprobaciones de incidencias desde B1 sobre las incidencias
existentes del viaje (sin sistema paralelo), con reglas por empresa."""
import base64
import csv
import json
from datetime import date

import pytest

from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from atlas_core.aprobaciones_incidencias import (
    PREFIJO_DECISION, PREFIJO_LISTADO, ReglasAprobacionInvalidas, cargar_reglas, filtrar, listar_aprobaciones,
    responder_aprobaciones,
)
from atlas_core.b1_operador import OperadorB1
from atlas_core.procesamiento_masivo import COLUMNAS
from atlas_core.registro_eventos_operacionales import leer_eventos_operacionales, registrar_evento


class Escritor:
    vigente = True

    def adquirir(self):
        return True

    def cerrar(self):
        pass


def _enriquecimiento(chofer, fecha, guias):
    return {"viaje_id": "", "numeros_guia": guias, "fecha_operacional": fecha,
            "snapshot": {"chofer": chofer}, "vinculo_completo": True, "motivo_vinculo_incompleto": ""}


GUIAS = [("100001", "0000000001"), ("100002", "0000000002"), ("100003", "0000000003"), ("100004", "0000000004"),
         ("100005", "0000000005"), ("100006", "0000000006"), ("100007", "0000000007"), ("100008", "0000000008")]


@pytest.fixture
def raiz(tmp_path):
    raiz = tmp_path / "Atlas"
    actual = raiz / "operacion" / "actual"
    actual.mkdir(parents=True)
    (raiz / "catalogos_privados").mkdir()
    with (actual / "analisis_completo_guias.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS, delimiter=";")
        w.writeheader()
        for guia, transporte in GUIAS:
            fila = {c: "" for c in COLUMNAS}
            fila.update(archivo=guia + ".jpg", numero_guia=guia, numero_transporte=transporte)
            w.writerow(fila)
    # Viaje físico agrupado: 0000000007 (principal) + 0000000008.
    (actual / "agrupaciones_viaje.json").write_text(json.dumps({"schema_version": 1, "agrupaciones": [{
        "agrupacion_id": "a1", "estado": "ACTIVA", "tipo": "VIAJE_FISICO_MULTITRANSPORTE",
        "transportes": ["0000000007", "0000000008"], "transporte_principal": "0000000007",
        "guias": ["100007", "100008"]}]}), encoding="utf-8")
    ev = lambda **k: registrar_evento(raiz=raiz, origen=k.pop("origen", "JAVIER_DESKTOP"), **k)  # noqa: E731
    # 1: estadía en espera (Mobile) - pendiente.
    ev(tipo_evento="TIENE_ESTADIA", numero_transporte="0000000001", nota="EL CHOFER ESPERA QUE LE AUTORICEN ESTADÍA",
       estado_incidencia="ESPERA_ESTADIA", origen="MOBILE:1", enriquecimiento=_enriquecimiento("ANA PEREZ", "2026-11-03", ["100001"]))
    # 2: estadía con nota de "guía firmada" pero SIN estado registrado: no se infiere.
    ev(tipo_evento="TIENE_ESTADIA", numero_transporte="0000000002",
       nota="ESTE VIAJE TIENE ESTADIA, SE ENVIO GUÍA FIRMADA AL CORREO",
       enriquecimiento=_enriquecimiento("BRUNO SOTO", "2026-10-20", ["100002"]))
    # 3: estadía ya aprobada por una persona en Desktop (registro previo).
    ev(tipo_evento="TIENE_ESTADIA", numero_transporte="0000000003", estado_gestion="APROBADA",
       enriquecimiento=_enriquecimiento("ANA PEREZ", "2026-11-10", ["100003"]))
    # 4: doble vuelta + estadía en el mismo viaje (compensable).
    ev(tipo_evento="DOBLE_VUELTA", numero_transporte="0000000004", nota="DOBLE VUELTA MAS REPARTO",
       enriquecimiento=_enriquecimiento("CARLOS DIAZ", "2026-11-12", ["100004"]))
    ev(tipo_evento="TIENE_ESTADIA", numero_transporte="0000000004", estado_incidencia="ESPERA_ESTADIA",
       enriquecimiento=_enriquecimiento("CARLOS DIAZ", "2026-11-12", ["100004"]))
    # 5: devolución y carga en Portezuelo: siempre aprobadas por regla.
    ev(tipo_evento="DEVOLUCION_TOTAL", numero_transporte="0000000005",
       enriquecimiento=_enriquecimiento("BRUNO SOTO", "2026-11-14", ["100005"]))
    ev(tipo_evento="OBSERVACION_OPERACIONAL", numero_transporte="0000000005",
       nota="ESTE VIAJE TIENE ADICIONAL DE $30.000 POR CARGA EN PORTEZUELO",
       enriquecimiento=_enriquecimiento("BRUNO SOTO", "2026-11-14", ["100005"]))
    # 6: doble vuelta registrada como adicional canónico (línea de la observación).
    ev(tipo_evento="OBSERVACION_OPERACIONAL", numero_transporte="0000000006",
       nota="CARGA LISTA A LAS 9\nESTE VIAJE TIENE ADICIONAL DE $15.000 POR SEGUNDA VUELTA DEL VIERNES 23/10/2026",
       enriquecimiento=_enriquecimiento("DIANA ROJAS", "2026-10-23", ["100006"]))
    # 7/8: viaje agrupado: doble vuelta en el principal, estadía en el otro transporte.
    ev(tipo_evento="DOBLE_VUELTA", numero_transporte="0000000007",
       enriquecimiento=_enriquecimiento("ELISA MORA", "2026-11-20", ["100007"]))
    ev(tipo_evento="TIENE_ESTADIA", numero_transporte="0000000008", estado_incidencia="ESPERA_ESTADIA",
       enriquecimiento=_enriquecimiento("ELISA MORA", "2026-11-20", ["100008"]))
    return raiz


def operador(raiz):
    return OperadorB1(raiz, usuario="JAVIER_DESKTOP",
                      capa=CapaAccionesOperacionales(raiz, fabrica_escritor=lambda: Escritor()))


def _b64(datos):
    return base64.b64encode(json.dumps(datos).encode("utf-8")).decode("ascii")


def decidir(b1, transporte, categoria, decision, observacion="", compensar=False):
    turno = PREFIJO_DECISION + _b64({"numero_transporte": transporte, "categoria": categoria, "decision": decision,
                                     "observacion": observacion, "compensar_con_estadia": compensar})
    assert b1.consultar(turno, derivar_operacionales=True)["estado"] == "REQUIERE_OPERADOR"
    return b1.atender("c1", turno)


def items(raiz):
    return {i["id"]: i for i in listar_aprobaciones(raiz)}


def eventos(raiz):
    return {(e["numero_transporte"], e["tipo_evento"]): e for e in leer_eventos_operacionales(raiz=raiz)["eventos"]}


def test_estados_derivados_y_reglas_mbt(raiz):
    todos = items(raiz)
    assert todos["0000000001|ESTADIA"]["estado"] == "PENDIENTE"
    # Una nota que menciona guía firmada no es una aprobación: queda pendiente con antecedente.
    assert todos["0000000002|ESTADIA"]["estado"] == "PENDIENTE"
    assert "no hay decisión registrada" in todos["0000000002|ESTADIA"]["antecedente"]
    assert (todos["0000000003|ESTADIA"]["estado"], todos["0000000003|ESTADIA"]["origen_estado"]) == (
        "APROBADO", "REGISTRO_PREVIO")
    assert todos["0000000005|DEVOLUCION"]["estado"] == "APROBADO"
    assert todos["0000000005|DEVOLUCION"]["origen_estado"] == "REGLA"
    assert not todos["0000000005|CARGA_VERSALLES_PORTEZUELO"]["decidible"]
    assert todos["0000000006|DOBLE_VUELTA"]["estado"] == "PENDIENTE"
    # El texto libre (CARGA LISTA A LAS 9, nota del chofer) nunca crea incidencias.
    assert todos["0000000006|DOBLE_VUELTA"]["observaciones"] == [
        "ESTE VIAJE TIENE ADICIONAL DE $15.000 POR SEGUNDA VUELTA DEL VIERNES 23/10/2026"]
    pendientes = {i["id"] for i in filtrar(list(todos.values()), estado="PENDIENTE")}
    assert not {i for i in pendientes if "DEVOLUCION" in i or "CARGA" in i}


def test_listado_b1_y_filtros(raiz):
    b1 = operador(raiz)
    r = b1.consultar("aprobaciones pendientes")
    assert r["estado"] == "APROBACIONES"
    assert r["aprobaciones"]["conteos"]["PENDIENTE"] == 7
    assert all(i["estado"] == "PENDIENTE" for i in r["aprobaciones"]["items"])
    assert responder_aprobaciones(raiz, "estadías pendientes de octubre", hoy=date(2026, 11, 30))[
        "aprobaciones"]["items"][0]["numero_transporte"] == "0000000002"
    r = responder_aprobaciones(raiz, "dobles vueltas pendientes de Carlos Diaz")
    assert [i["id"] for i in r["aprobaciones"]["items"]] == ["0000000004|DOBLE_VUELTA"]
    filtros = PREFIJO_LISTADO + _b64({"estado": "APROBADO", "categoria": "DEVOLUCION", "desde": "2026-11-01",
                                      "hasta": "2026-11-30", "chofer": "bruno"})
    r = b1.atender("c1", filtros)
    assert [i["id"] for i in r["aprobaciones"]["items"]] == ["0000000005|DEVOLUCION"]
    # Una orden con número de guía no se confunde con el listado.
    assert responder_aprobaciones(raiz, "la guía 100001 espera autorización de estadía") is None


def test_aprobar_con_observacion_conserva_original_e_historial(raiz):
    b1 = operador(raiz)
    antes = eventos(raiz)[("0000000001", "TIENE_ESTADIA")]
    r = decidir(b1, "0000000001", "ESTADIA", "APROBADO", "Aprobada por correo de AZA del 03/11")
    assert r["estado"] == "PREVIEW_PENDIENTE"
    assert r["tablas"][0]["filas"][0][2:4] == ["Pendiente", "Aprobado"]
    assert eventos(raiz)[("0000000001", "TIENE_ESTADIA")] == antes, "la vista previa no escribe"
    assert b1.atender("c1", "sí")["estado"] == "EJECUTADA"
    e = eventos(raiz)[("0000000001", "TIENE_ESTADIA")]
    assert e["nota"] == antes["nota"]
    assert (e["estado_gestion"], e["estado_incidencia"]) == ("APROBADA", "ESTADIA_APROBADA")
    resolucion = e["aprobaciones"]["ESTADIA"]
    assert resolucion["resuelto_por"] == "JAVIER_DESKTOP" and resolucion["resuelto_en"]
    assert resolucion["observacion"] == "Aprobada por correo de AZA del 03/11"
    assert e["historial"][-1]["accion"] == "APROBACION_RESUELTA"
    # Cambiar la decisión conserva la anterior en el historial.
    decidir(b1, "0000000001", "ESTADIA", "RECHAZADO", "AZA lo rechaza")
    assert b1.atender("c1", "sí")["estado"] == "EJECUTADA"
    e = eventos(raiz)[("0000000001", "TIENE_ESTADIA")]
    assert (e["estado_gestion"], e["estado_incidencia"]) == ("RECHAZADA", "ESTADIA_RECHAZADA")
    assert e["aprobaciones"]["ESTADIA"]["historial"][-1]["estado"] == "APROBADO"
    item = items(raiz)["0000000001|ESTADIA"]
    assert (item["estado"], item["origen_estado"]) == ("RECHAZADO", "B1")
    assert item["historial"][-1]["observacion"] == "Aprobada por correo de AZA del 03/11"


def test_no_hacer_nada_sin_confirmar_y_misma_decision(raiz):
    b1 = operador(raiz)
    decidir(b1, "0000000002", "ESTADIA", "APROBADO")
    assert b1.atender("c1", "no")["estado"] == "CANCELADA"
    assert items(raiz)["0000000002|ESTADIA"]["estado"] == "PENDIENTE"
    decidir(b1, "0000000002", "ESTADIA", "APROBADO")
    b1.atender("c1", "sí")
    assert decidir(b1, "0000000002", "ESTADIA", "APROBADO")["estado"] == "SIN_CAMBIOS"


def test_regla_siempre_aprobada_y_sin_incidencia_no_se_decide(raiz):
    b1 = operador(raiz)
    r = decidir(b1, "0000000005", "DEVOLUCION", "RECHAZADO")
    assert r["estado"] == "RECHAZADA" and "por regla" in r["mensaje"]
    r = decidir(b1, "0000000003", "DOBLE_VUELTA", "APROBADO")
    assert r["estado"] == "RECHAZADA" and "no se crea" in r["mensaje"]
    assert b1.pendiente("c1") is None


def test_doble_vuelta_compensada_con_estadia_un_solo_cobro(raiz):
    b1 = operador(raiz)
    r = decidir(b1, "0000000004", "DOBLE_VUELTA", "APROBADO", "Se paga como estadía", compensar=True)
    assert r["estado"] == "PREVIEW_PENDIENTE"
    assert len(r["tablas"][0]["filas"]) == 2 and "sin cobro aparte" in r["tablas"][0]["filas"][0][3]
    assert b1.atender("c1", "sí")["estado"] == "EJECUTADA"
    todos = items(raiz)
    dv, es = todos["0000000004|DOBLE_VUELTA"], todos["0000000004|ESTADIA"]
    assert dv["estado"] == es["estado"] == "APROBADO"
    assert dv["resolucion"]["compensacion"]["evento_id"] == es["evento_id"]
    assert es["resolucion"]["compensa"]["evento_id"] == dv["evento_id"]
    assert dv["resolucion"]["resolucion_id"] == es["resolucion"]["resolucion_id"]
    # La estadía vinculada no se cambia sola.
    r = decidir(b1, "0000000004", "ESTADIA", "RECHAZADO")
    assert r["estado"] == "RECHAZADA" and "compensa la doble vuelta" in r["mensaje"]
    # Resolver la doble vuelta de otra forma retira el vínculo; la estadía conserva su aprobación.
    decidir(b1, "0000000004", "DOBLE_VUELTA", "RECHAZADO", "AZA no reconoce la doble vuelta")
    assert b1.atender("c1", "sí")["estado"] == "EJECUTADA"
    todos = items(raiz)
    assert todos["0000000004|DOBLE_VUELTA"]["estado"] == "RECHAZADO"
    assert todos["0000000004|ESTADIA"]["estado"] == "APROBADO"
    assert "compensa" not in todos["0000000004|ESTADIA"]["resolucion"]


def test_compensacion_en_viaje_agrupado_y_sin_estadia(raiz):
    b1 = operador(raiz)
    decidir(b1, "0000000007", "DOBLE_VUELTA", "APROBADO", compensar=True)
    assert b1.atender("c1", "sí")["estado"] == "EJECUTADA"
    assert items(raiz)["0000000008|ESTADIA"]["resolucion"]["compensa"]["numero_transporte"] == "0000000007"
    r = decidir(b1, "0000000006", "DOBLE_VUELTA", "APROBADO", compensar=True)
    assert r["estado"] == "RECHAZADA" and "no tiene una estadía" in r["mensaje"]
    r = decidir(b1, "0000000004", "DOBLE_VUELTA", "RECHAZADO", compensar=True)
    assert r["estado"] == "RECHAZADA"


def test_doble_vuelta_de_adicional_no_marca_la_observacion_entera(raiz):
    b1 = operador(raiz)
    antes = eventos(raiz)[("0000000006", "OBSERVACION_OPERACIONAL")]
    decidir(b1, "0000000006", "DOBLE_VUELTA", "APROBADO")
    assert b1.atender("c1", "sí")["estado"] == "EJECUTADA"
    e = eventos(raiz)[("0000000006", "OBSERVACION_OPERACIONAL")]
    assert e["nota"] == antes["nota"] and e.get("estado_gestion") == antes.get("estado_gestion")
    assert e["aprobaciones"]["DOBLE_VUELTA"]["estado"] == "APROBADO"
    assert items(raiz)["0000000006|DOBLE_VUELTA"]["estado"] == "APROBADO"


def test_reglas_configurables_por_empresa(raiz):
    assert cargar_reglas(raiz)["empresa"] == "mbt"
    ruta = raiz / "catalogos_privados" / "reglas_aprobacion_incidencias.json"
    ruta.write_text(json.dumps({"schema_version": 1, "categorias": {
        "ESTADIA": {"etiqueta": "Estadía", "politica": "REQUIERE_AUTORIZACION", "tipos_evento": ["TIENE_ESTADIA"]},
        "DEVOLUCION": {"etiqueta": "Devolución", "politica": "REQUIERE_AUTORIZACION",
                       "tipos_evento": ["DEVOLUCION_TOTAL", "DEVOLUCION_PARCIAL"]}}}), encoding="utf-8")
    todos = items(raiz)
    assert todos["0000000005|DEVOLUCION"]["estado"] == "PENDIENTE"
    assert not any(i.endswith("DOBLE_VUELTA") for i in todos)
    ruta.write_text(json.dumps({"schema_version": 1, "categorias": {"X": {"politica": "OTRA"}}}), encoding="utf-8")
    with pytest.raises(ReglasAprobacionInvalidas):
        cargar_reglas(raiz)
    assert operador(raiz).consultar("aprobaciones pendientes")["estado"] == "RECHAZADA"


# --------------------------------------------------------------- cierre P1.4


def test_retiro_fuera_de_aza_aprobado_por_regla_sin_extender_a_otros(raiz):
    registrar_evento(raiz=raiz, tipo_evento="OBSERVACION_OPERACIONAL", numero_transporte="0000000003", origen="T",
                     nota="ESTE VIAJE TIENE ADICIONAL DE 30.000 POR RETIRO FUERA DE AZA")
    registrar_evento(raiz=raiz, tipo_evento="OBSERVACION_OPERACIONAL", numero_transporte="0000000002", origen="T",
                     nota="ESTE VIAJE TIENE ADICIONAL DE $30.000 POR RETIRO DE MATERIALES FUERA DE AZA\n"
                          "ESTE VIAJE TIENE ADICIONAL DE $20.000 POR ESPERA EN OBRA FUERA DE AZA")
    registrar_evento(raiz=raiz, tipo_evento="OBSERVACION_OPERACIONAL", numero_transporte="0000000001", origen="T",
                     nota="CON RETIRO DE MATERIAL AFUERA DE AZA")  # texto libre del chofer
    todos = items(raiz)
    for transporte in ("0000000003", "0000000002"):
        item = todos[f"{transporte}|RETIRO_FUERA_DE_AZA"]
        assert (item["estado"], item["origen_estado"], item["decidible"]) == ("APROBADO", "REGLA", False)
    assert todos["0000000002|RETIRO_FUERA_DE_AZA"]["observaciones"] == [
        "ESTE VIAJE TIENE ADICIONAL DE $30.000 POR RETIRO DE MATERIALES FUERA DE AZA"]
    assert "0000000001|RETIRO_FUERA_DE_AZA" not in todos
    assert not [i for i in todos if i.startswith("0000000002|") and i.split("|")[1] not in ("ESTADIA", "RETIRO_FUERA_DE_AZA")]


def natural(b1, frase):
    assert b1.consultar(frase, derivar_operacionales=True)["estado"] == "REQUIERE_OPERADOR"
    return b1.atender("c1", frase)


def test_lenguaje_natural_tres_formas_con_vista_previa_y_confirmacion(raiz):
    b1 = operador(raiz)
    r = natural(b1, "Aprueba la estadía del viaje 0000000001")
    assert r["estado"] == "PREVIEW_PENDIENTE" and r["accion"] == "INCIDENCIA_RESOLVER_APROBACION"
    assert [f[0] for f in r["tablas"][0]["filas"]] == ["0000000001"]
    assert items(raiz)["0000000001|ESTADIA"]["estado"] == "PENDIENTE", "la vista previa no escribe"
    assert b1.atender("c1", "sí")["estado"] == "EJECUTADA"
    assert items(raiz)["0000000001|ESTADIA"]["resolucion"]["resuelto_por"] == "JAVIER_DESKTOP"

    r = natural(b1, "Rechaza la doble vuelta de la guía 100006, observación: AZA no reconoce la segunda vuelta")
    assert r["estado"] == "PREVIEW_PENDIENTE"
    assert r["tablas"][0]["filas"][0][4] == "AZA no reconoce la segunda vuelta"
    assert b1.atender("c1", "sí")["estado"] == "EJECUTADA"
    assert items(raiz)["0000000006|DOBLE_VUELTA"]["estado"] == "RECHAZADO"

    antes = leer_eventos_operacionales(raiz=raiz)["revision"]
    r = natural(b1, "Aprueba las estadías de las guías 100002 e 100008")
    assert r["estado"] == "PREVIEW_PENDIENTE"
    assert [f[0] for f in r["tablas"][0]["filas"]] == ["0000000002", "0000000008"]
    assert b1.atender("c1", "sí")["estado"] == "EJECUTADA"
    todos = items(raiz)
    assert todos["0000000002|ESTADIA"]["estado"] == todos["0000000008|ESTADIA"]["estado"] == "APROBADO"
    assert todos["0000000002|ESTADIA"]["resolucion"]["resolucion_id"] == todos["0000000008|ESTADIA"]["resolucion"]["resolucion_id"]
    assert leer_eventos_operacionales(raiz=raiz)["revision"] == antes + 1, "una sola escritura atómica"


def test_lenguaje_natural_compensacion_y_numero_de_guia_como_viaje(raiz):
    b1 = operador(raiz)
    r = natural(b1, "Aprueba la doble vuelta del viaje 100004 compensada con la estadía")
    assert r["estado"] == "PREVIEW_PENDIENTE" and len(r["tablas"][0]["filas"]) == 2
    assert b1.atender("c1", "sí")["estado"] == "EJECUTADA"
    assert items(raiz)["0000000004|ESTADIA"]["resolucion"]["compensa"]["numero_transporte"] == "0000000004"


@pytest.mark.parametrize("frase,esperado", [
    ("Aprueba la estadía del viaje 0000000006", "no tiene una estadía registrada"),
    ("Aprueba la estadía", "indica el viaje o la guía"),
    ("Aprueba las estadías de las guías 100001 y 999999", "la guía 999999 no tiene una estadía"),
    ("Aprueba la estadía del viaje 1 y la doble vuelta del 2", "una orden por tipo"),
    ("Rechaza la doble vuelta del viaje 0000000004 compensada con la estadía", "UNA doble vuelta compensada"),
])
def test_lenguaje_natural_sin_identificacion_inequivoca_no_prepara_nada(raiz, frase, esperado):
    b1 = operador(raiz)
    antes = leer_eventos_operacionales(raiz=raiz)
    r = natural(b1, frase)
    assert r["estado"] == "ACLARACION_REQUERIDA" and esperado in r["mensaje"], r
    assert b1.pendiente("c1") is None
    assert leer_eventos_operacionales(raiz=raiz) == antes


def test_lenguaje_natural_ambiguo_en_viaje_agrupado(raiz):
    # Dos estadías en el mismo viaje físico: «el viaje 0000000007» no elige por la persona.
    registrar_evento(raiz=raiz, tipo_evento="TIENE_ESTADIA", numero_transporte="0000000007", origen="T",
                     estado_incidencia="ESPERA_ESTADIA")
    r = natural(operador(raiz), "Aprueba la estadía del viaje 0000000007")
    assert r["estado"] == "ACLARACION_REQUERIDA" and "más de una estadía" in r["mensaje"]


def test_decisiones_persisten_tras_reiniciar_y_historicas_siguen_pendientes(raiz):
    b1 = operador(raiz)
    decidir(b1, "0000000001", "ESTADIA", "APROBADO", "correo AZA")
    b1.atender("c1", "sí")
    # «Reinicio»: capa, operador y lecturas nuevas sobre la misma raíz.
    otro = operador(raiz)
    r = otro.consultar(PREFIJO_LISTADO + _b64({"estado": "APROBADO", "categoria": "ESTADIA"}))
    vigente = {i["id"]: i for i in r["aprobaciones"]["items"]}["0000000001|ESTADIA"]
    assert vigente["resolucion"]["observacion"] == "correo AZA"
    pendientes = {i["id"]: i for i in otro.consultar("aprobaciones pendientes")["aprobaciones"]["items"]}
    assert "0000000002|ESTADIA" in pendientes and pendientes["0000000002|ESTADIA"]["antecedente"]
