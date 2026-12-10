"""Bloque PREGUNTAS DE DESTINO EQUIVALENTES -- caso real 493365.

Viaje 0000375707, guía 493365, ARMACERO MATCO SA, destino leído «SANTA ISABEL
SBS SANTIAGO LAMPA». Revisión de Atlas mostraba dos tarjetas «Destino»
idénticas para la misma guía. La causa está en Motor: dos detectores
independientes publican la misma duda humana, DESTINO_SIN_CONFIRMAR (relación
obra-destino) y DESTINO_NO_RESUELTO (ruta bloqueada,
MULTIPLES_UBICACIONES_DISPERSAS). La deduplicación existente sólo fusionaba
decisiones del mismo tipo, y Desktop también.

La corrección vive en el escritor único de la bandeja (`generar_artefacto`):
una sola tarjeta por duda, se conservan las tarjetas legítimamente distintas y,
una vez respondida la tarjeta de ruta, la equivalente no reaparece.
"""
from __future__ import annotations

import csv
import json
import socket

import pytest

from atlas_core.decisiones_pendientes import (
    ACCIONES_DESTINO_NO_RESUELTO,
    ACCIONES_DESTINO_SIN_CONFIRMAR,
    CAMPO_EQUIVALENTES_DESTINO,
    crear_decision,
    fusionar_preguntas_destino_equivalentes,
    generar_artefacto,
)
from atlas_core.procesamiento_masivo import COLUMNAS

ARCHIVO = "mobile/680f34d1-ded3-4ba6-a200-bdb75bfd6571/original.jpg"
GUIA = "493365"
TRANSPORTE = "0000375707"
DESTINO = "SANTA ISABEL SBS SANTIAGO LAMPA"
OBRA = "ARMACERO MATCO SA"
CLIENTE = "ARMACERO MATCO SA"
OBRA_ID = "07f102b8-f19c-4881-bc7d-2681b7851ed0"
CLIENTE_ID = "4b1f66bf-a883-4c0c-a5ea-481eac5b54ba"


def _relacion(*, archivo=ARCHIVO, guia=GUIA, transporte=TRANSPORTE, destino=DESTINO, obra=OBRA,
              cliente=CLIENTE, candidatos=()):
    """Forma exacta de `_decisiones_obra_para_cliente` (DESTINO_SIN_CONFIRMAR)."""
    return crear_decision(
        tipo="DESTINO_SIN_CONFIRMAR", entidad="RELACION_OBRA_DESTINO", archivo=archivo,
        numero_guia=guia, numero_transporte=transporte, campo="destino_entrega",
        valor_documental=destino, valor_normalizado=destino,
        identidad_resuelta={"entidad_id": OBRA_ID, "valor_canonico": obra},
        candidatos=candidatos, motivos=("OBRA_SIN_RELACION_CONFIRMADA_UNICA",),
        evidencias=({"tipo": "OBRA_IDENTIFICADA", "entidad_id": OBRA_ID},),
        acciones_permitidas=ACCIONES_DESTINO_SIN_CONFIRMAR,
        contexto={"cliente_id": CLIENTE_ID, "cliente_canonico": cliente, "obra_id": OBRA_ID,
                  "obra_canonica": obra, "destino_documental": destino},
    )


def _ruta(*, archivo=ARCHIVO, guia=GUIA, transporte=TRANSPORTE, destino=DESTINO, obra=OBRA,
          cliente=CLIENTE, obra_ausente=False, motivo="MULTIPLES_UBICACIONES_DISPERSAS"):
    """Forma exacta de `detectar_decision_destino_no_resuelto` (DESTINO_NO_RESUELTO)."""
    contexto = {"obra_canonica": obra, "cliente_canonico": cliente,
                "planta_origen_id": "22429e82-82d7-4f00-ae06-0d4bf2403af4", "comuna_sugerida": "Lampa"}
    if obra_ausente:
        contexto["obra_ausente"] = True
    return crear_decision(
        tipo="DESTINO_NO_RESUELTO", entidad="DESTINO", archivo=archivo, numero_guia=guia,
        numero_transporte=transporte, campo="despachar_a_crudo", valor_documental=destino,
        valor_normalizado="", identidad_resuelta=None, candidatos=(), motivos=(motivo,),
        evidencias=({"tipo": "RUTA_BLOQUEADA", "despachar_a_crudo": destino,
                     "motivo_ruta": f"{motivo}(4)", "planta_origen_nombre": "AZA COLINA"},),
        acciones_permitidas=ACCIONES_DESTINO_NO_RESUELTO, contexto=contexto,
    )


def _ledger(tmp_path, *aplicaciones):
    ruta = tmp_path / "decisiones_aplicadas.json"
    ruta.write_text(json.dumps({"aplicaciones": list(aplicaciones)}), encoding="utf-8")
    return ruta


def _respuesta_ruta(decision, accion, *, valor=None):
    return {"decision_id": decision["decision_id"], "tipo": "DESTINO_NO_RESUELTO", "accion": accion,
            "documento": decision["documento"],
            "valor_documental_anterior": decision["valor_documental"] if valor is None else valor}


def _tipos(decisiones):
    return sorted((d["documento"]["numero_guia"], d["tipo"]) for d in decisiones)


# --- Caso real -------------------------------------------------------------

def test_caso_real_493365_una_sola_decision_pendiente():
    relacion, ruta = _relacion(), _ruta()
    resultado = fusionar_preguntas_destino_equivalentes([relacion, ruta])
    assert [d["decision_id"] for d in resultado] == [ruta["decision_id"]]
    # La tarjeta que queda es la de ruta: su respuesta (REGISTRAR_DIRECCION)
    # registra la dirección y confirma la relación obra-destino.
    assert resultado[0][CAMPO_EQUIVALENTES_DESTINO] == [relacion["decision_id"]]
    # Identidad intacta: ningún decision_id cambia y la entrada no se muta.
    assert resultado[0]["decision_id"] == ruta["decision_id"]
    assert CAMPO_EQUIVALENTES_DESTINO not in ruta


def test_orden_inverso_y_idempotencia():
    relacion, ruta = _relacion(), _ruta()
    primera = fusionar_preguntas_destino_equivalentes([ruta, relacion])
    segunda = fusionar_preguntas_destino_equivalentes(primera + [relacion])
    assert primera == segunda
    assert len(segunda) == 1 and segunda[0][CAMPO_EQUIVALENTES_DESTINO] == [relacion["decision_id"]]


def test_texto_equivalente_tras_normalizacion_se_fusiona():
    relacion = _relacion(destino="  Santa Isabel SBS  Santiago Lampa ")
    resultado = fusionar_preguntas_destino_equivalentes([relacion, _ruta()])
    assert _tipos(resultado) == [(GUIA, "DESTINO_NO_RESUELTO")]


def test_varios_documentos_cada_uno_con_su_par():
    otra = dict(archivo="493368.jpeg", guia="493368", destino="CAMINO A MELIPILLA 1OBOO SANTIAGO MAIPU",
                obra="AMERICAN SCREW CHILE SPA", cliente="AMERICAN SCREW CHILE SPA")
    resultado = fusionar_preguntas_destino_equivalentes(
        [_relacion(), _ruta(), _relacion(**otra), _ruta(**otra)])
    assert _tipos(resultado) == [("493365", "DESTINO_NO_RESUELTO"), ("493368", "DESTINO_NO_RESUELTO")]


# --- Revisiones legítimamente distintas se conservan -------------------------

@pytest.mark.parametrize("cambio_relacion", [
    {"destino": "SANTA ISABEL 585 SANTIAGO LAMPA"},           # otro texto de destino
    {"obra": "OBRA ARMACERO LAMPA"},                          # otra obra
    {"cliente": "OTRO CLIENTE SA"},                           # otro cliente
    {"archivo": "493365.jpeg"},                               # otro documento con la misma guía
    {"transporte": "0000375708"},                             # otro transporte
    {"guia": "493366", "archivo": "493366.jpeg"},             # otra guía
    {"candidatos": ({"destino_id": "d1", "direccion": DESTINO},)},  # elige entre destinos conocidos
])
def test_preguntas_distintas_de_la_misma_guia_se_conservan(cambio_relacion):
    relacion, ruta = _relacion(**cambio_relacion), _ruta()
    resultado = fusionar_preguntas_destino_equivalentes([relacion, ruta])
    assert {d["decision_id"] for d in resultado} == {relacion["decision_id"], ruta["decision_id"]}
    assert all(CAMPO_EQUIVALENTES_DESTINO not in d for d in resultado)


def test_ruta_con_obra_ausente_no_absorbe_relacion():
    relacion, ruta = _relacion(), _ruta(obra_ausente=True)
    assert len(fusionar_preguntas_destino_equivalentes([relacion, ruta])) == 2


@pytest.mark.parametrize("ausente", ["", "No encontrado", "REVISAR", "Ilegible"])
def test_identidad_ausente_nunca_fusiona(ausente):
    assert len(fusionar_preguntas_destino_equivalentes([_relacion(destino=ausente), _ruta(destino=ausente)])) == 2
    assert len(fusionar_preguntas_destino_equivalentes([_relacion(obra=ausente), _ruta(obra=ausente)])) == 2


def test_otros_tipos_de_la_misma_guia_no_se_tocan():
    obra = crear_decision(
        tipo="OBRA_DESCONOCIDA", entidad="OBRA", archivo=ARCHIVO, numero_guia=GUIA,
        numero_transporte=TRANSPORTE, campo="obra_destino", valor_documental=DESTINO,
        valor_normalizado=DESTINO, identidad_resuelta=None, candidatos=(),
        motivos=("OBRA_NO_EXISTE_PARA_CLIENTE",), evidencias=(), acciones_permitidas=("REGISTRAR",),
        contexto={"cliente_canonico": CLIENTE})
    resultado = fusionar_preguntas_destino_equivalentes([obra, _relacion(), _ruta()])
    assert _tipos(resultado) == [(GUIA, "DESTINO_NO_RESUELTO"), (GUIA, "OBRA_DESCONOCIDA")]


def test_relacion_sola_sin_respuesta_previa_se_conserva(tmp_path):
    relacion = _relacion()
    assert fusionar_preguntas_destino_equivalentes([relacion], ruta_ledger=_ledger(tmp_path)) == [relacion]


# --- Al resolver no quedan equivalentes --------------------------------------

@pytest.mark.parametrize("accion", ["REGISTRAR_DIRECCION", "NO_PUEDO_DETERMINAR"])
def test_ruta_respondida_no_deja_relacion_equivalente(tmp_path, accion):
    """Casos reales 473187/474708: Javier respondió la tarjeta de ruta y
    minutos después tuvo que responder la de relación del mismo documento."""
    relacion, ruta = _relacion(), _ruta()
    ledger = _ledger(tmp_path, _respuesta_ruta(ruta, accion))
    assert fusionar_preguntas_destino_equivalentes([relacion], ruta_ledger=ledger) == []


def test_respuesta_sobre_otro_texto_no_retira_relacion(tmp_path):
    relacion, ruta = _relacion(), _ruta()
    ledger = _ledger(tmp_path, _respuesta_ruta(ruta, "REGISTRAR_DIRECCION", valor="OTRA CALLE 100 LAMPA"))
    assert fusionar_preguntas_destino_equivalentes([relacion], ruta_ledger=ledger) == [relacion]


def test_posponer_no_cierra_nada(tmp_path):
    relacion, ruta = _relacion(), _ruta()
    ledger = _ledger(tmp_path, _respuesta_ruta(ruta, "POSPONER"))
    assert [d["decision_id"] for d in fusionar_preguntas_destino_equivalentes([relacion], ruta_ledger=ledger)] \
        == [relacion["decision_id"]]


def test_ledger_ilegible_conserva_comportamiento(tmp_path):
    ruta_ledger = tmp_path / "decisiones_aplicadas.json"
    ruta_ledger.write_text("{no json", encoding="utf-8")
    relacion = _relacion()
    assert fusionar_preguntas_destino_equivalentes([relacion], ruta_ledger=ruta_ledger) == [relacion]


# --- Escritor único y aplicación real (raíz sintética) -----------------------

def _raiz_sintetica(tmp_path):
    raiz = tmp_path / "Atlas"
    catalogos = raiz / "catalogos_privados"; actual = raiz / "operacion" / "actual"
    for carpeta in (raiz / "reportes", catalogos, actual):
        carpeta.mkdir(parents=True)
    for nombre, contenido in {
        "clientes.json": {"version_formato": 1, "clientes": []}, "empresas.json": {},
        "vehiculos.json": {"version": 1, "vehiculos": []}, "plantas.json": {"plantas": []},
        "obras_destinos.json": {"version_formato": 1, "obras": [], "relaciones": []},
        "destinos_maestros.json": {"version_formato": 1, "destinos": []},
    }.items():
        (catalogos / nombre).write_text(json.dumps(contenido), encoding="utf-8")
    fila = {c: "" for c in COLUMNAS}
    fila.update({
        "archivo": ARCHIVO, "estado_procesamiento": "OK", "numero_guia": GUIA, "numero_transporte": TRANSPORTE,
        "fecha": "09/12/2026", "cliente": CLIENTE, "obra_destino": OBRA, "despachar_a_crudo": DESTINO,
        "planta_origen_id": "22429e82-82d7-4f00-ae06-0d4bf2403af4", "planta_origen_nombre": "AZA COLINA",
        "estado_ruta": "REQUIERE_REVISION", "motivo_ruta": "MULTIPLES_UBICACIONES_DISPERSAS(4)",
        "indicador_revision": "OK",
    })
    dataset = actual / "analisis_completo_guias.csv"
    with dataset.open("w", newline="", encoding="utf-8-sig") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, delimiter=";")
        escritor.writeheader(); escritor.writerow(fila)
    return raiz, catalogos, actual, dataset


def _bandeja(actual):
    return json.loads((actual / "decisiones_pendientes.json").read_text(encoding="utf-8"))["decisiones"]


def test_escritor_unico_publica_una_tarjeta(tmp_path):
    raiz, catalogos, actual, dataset = _raiz_sintetica(tmp_path)
    relacion, ruta = _relacion(), _ruta()
    artefacto = generar_artefacto(ruta_dataset=dataset, carpeta_catalogos=catalogos, decisiones=[relacion, ruta])
    assert [d["decision_id"] for d in artefacto["decisiones"]] == [ruta["decision_id"]]
    assert _bandeja(actual) == artefacto["decisiones"]


@pytest.mark.parametrize("accion,extra", [
    ("NO_PUEDO_DETERMINAR", {}),
    ("REGISTRAR_DIRECCION", {"direccion_manual": "SANTA ISABEL 585", "comuna_manual": "LAMPA"}),
])
def test_resolver_la_tarjeta_no_deja_equivalentes(tmp_path, monkeypatch, accion, extra):
    """Aplicación oficial sobre la tarjeta visible; la ruta sigue sin ubicarse
    (proveedor simulado sin red). Aunque un detector vuelva a producir la
    pregunta de relación, la bandeja no la publica."""
    def _sin_red(*_a, **_k):
        raise AssertionError("la prueba no debe usar la red")
    monkeypatch.setattr(socket.socket, "connect", _sin_red)
    from atlas_core.aplicacion_decisiones import aplicar_decision_obra
    from atlas_core.rutas.proveedor import ProveedorRutasSimulado

    raiz, catalogos, actual, dataset = _raiz_sintetica(tmp_path)
    relacion, ruta = _relacion(), _ruta()
    generar_artefacto(ruta_dataset=dataset, carpeta_catalogos=catalogos, decisiones=[relacion, ruta])
    assert len(_bandeja(actual)) == 1

    resultado = aplicar_decision_obra(
        raiz_atlas=raiz, decision_id=ruta["decision_id"], accion=accion,
        proveedor_rutas=ProveedorRutasSimulado(), proveedor_rutas_fallback=ProveedorRutasSimulado(), **extra)
    assert resultado["ok"] is True

    destino_guia = [d for d in _bandeja(actual) if d["documento"]["numero_guia"] == GUIA
                    and d["tipo"] in {"DESTINO_SIN_CONFIRMAR", "DESTINO_NO_RESUELTO"}]
    assert destino_guia == []
    # Re-detección posterior (reconciliación) de la pregunta de relación.
    generar_artefacto(ruta_dataset=dataset, carpeta_catalogos=catalogos, decisiones=_bandeja(actual) + [relacion])
    assert relacion["decision_id"] not in {d["decision_id"] for d in _bandeja(actual)}
