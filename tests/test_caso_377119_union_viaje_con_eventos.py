"""Caso real 0000377119 (18/12/2026): un viaje, tres guías (493927, 493928, 493929).

Javier no podía unir 493927 y 493929 al viaje de 493928 porque ese viaje
tenía un evento operacional activo: la observación del chofer «ADICIONAL DE
30.OOO POR CARGA EN VERSALLES». Cualquier evento del viaje destino bloqueaba
la unión, aunque AGREGAR una guía no altera el evento (se une al viaje por
transporte y `viaje_id`, que no cambian). Ahora:

- agregar una guía a un viaje con eventos de vínculo consistente se permite;
  cada evento se conserva íntegro y sólo amplía su lista de guías, en la
  misma transacción y con historial reversible;
- SACAR una guía de un viaje con eventos sigue bloqueado;
- un evento de vínculo inconsistente sigue bloqueando;
- si un evento cambia entre la vista previa y la confirmación, no se aplica nada.

Además, el informe MBT mostraba el chofer leído por el OCR («ADRES TIRRT»)
aunque Javier lo había corregido a ANDRES TORRES: el chofer corregido se
publica ahora por documento. Datos sintéticos en tmp_path; nunca la raíz real.
"""
from __future__ import annotations

import json

from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from tests.test_acciones_operacionales import (  # noqa: F401
    T_ANTERIOR, T_NUEVO, _entorno_transporte, _escribir_dataset, _fila, _filas_dataset, _preview_transporte,
    _sha, _sin_mantenimiento_real, entorno,
)

NOTA = "ADICIONAL DE 30.OOO POR CARGA EN VERSALLES"


def _evento(transporte=T_NUEVO, guias=("500003",), **extra):
    evento = {
        "evento_id": "ev-377119", "version": 1, "contexto_empresarial": "__SIN_ASIGNAR__",
        "tipo_evento": "OBSERVACION_OPERACIONAL", "naturaleza": "MARCA_VIAJE",
        "numero_transporte": transporte, "viaje_id": "v-1", "numeros_guia": list(guias),
        "fecha_operacional": "2024-11-17", "snapshot": {"chofer": "", "patentes_tracto": ["AL1679"]},
        "nota": NOTA, "estado": "ACTIVO", "estado_gestion": None, "estado_incidencia": None,
        "monto_solicitado": None, "monto_aprobado": None, "vinculo_completo": True,
        "motivo_vinculo_incompleto": "", "procedencias": [{"origen": "MOBILE:chofer", "referencia": "ENVIO_MOBILE:x"}],
        "clave_idempotencia": "k1", "historial": [{"accion": "CREADO"}],
    }
    evento.update(extra)
    return evento


def _con_eventos(entorno, *eventos):
    ruta = entorno["actual"] / "eventos_operacionales.json"
    ruta.write_text(json.dumps({"schema_version": 1, "revision": 1, "eventos": list(eventos),
                                "revisiones_incidencias": []}), encoding="utf-8")
    return ruta


def _misma_fecha(entorno, fecha="20-09-2026"):
    filas = _filas_dataset(entorno)
    for archivo in ("500001.jpeg", "500003.jpeg"):
        filas[archivo]["fecha"] = fecha
    _escribir_dataset(entorno, list(filas.values()))


def test_agregar_guia_a_viaje_con_observacion_la_conserva_y_amplia_su_vinculo(entorno, monkeypatch):
    _entorno_transporte(entorno)
    _misma_fecha(entorno)
    ruta = _con_eventos(entorno, _evento())
    _sin_mantenimiento_real(monkeypatch)
    capa = CapaAccionesOperacionales(entorno["raiz"])

    p = _preview_transporte(capa, valor="900002")
    assert p["estado"] == "PREVIEW", p
    texto = "\n".join(p["consecuencias"])
    assert f"conserva la observación («{NOTA}»)" in texto
    assert "la guía 500001 se agrega a sus guías (500003, 500001)" in texto
    assert "pasa de 2024-11-17 a 2026-09-20" in texto
    assert json.loads(ruta.read_text(encoding="utf-8"))["eventos"][0]["numeros_guia"] == ["500003"]  # preview no escribe

    r = capa.ejecutar(p["token"], actor="JAVIER", confirmado_por="JAVIER")
    assert r["estado"] == "APLICADA", r
    assert _filas_dataset(entorno)["500001.jpeg"]["numero_transporte"] == T_NUEVO
    evento = json.loads(ruta.read_text(encoding="utf-8"))["eventos"][0]
    # Lo que el evento ES no cambia.
    for campo in ("evento_id", "nota", "estado", "tipo_evento", "numero_transporte", "viaje_id",
                  "monto_solicitado", "monto_aprobado", "procedencias", "clave_idempotencia", "snapshot"):
        assert evento[campo] == _evento()[campo], campo
    # Sólo se amplía su vínculo, con historial reversible.
    assert evento["numeros_guia"] == ["500003", "500001"]
    assert evento["fecha_operacional"] == "2026-09-20"
    assert evento["version"] == 2
    ultimo = evento["historial"][-1]
    assert ultimo["accion"] == "VINCULO_AMPLIADO"
    assert ultimo["detalle"]["numeros_guia"] == {"antes": ["500003"], "despues": ["500003", "500001"]}
    assert ultimo["detalle"]["fecha_operacional"] == {"antes": "2024-11-17", "despues": "2026-09-20"}


def test_regla_general_incidencia_aprobada_y_observacion_se_conservan_al_agregar_dos_guias(entorno, monkeypatch):
    """No es una regla para 377119: cualquier viaje, cualquier evento de viaje
    (aquí una estadía ya APROBADA con montos y una observación), y varias guías
    agregadas en pasos sucesivos. La aprobación, los montos y la nota no cambian."""
    _entorno_transporte(entorno)
    filas = _filas_dataset(entorno)
    for archivo in ("500001.jpeg", "500002.jpeg", "500003.jpeg"):
        filas[archivo]["fecha"] = "20-09-2026"
    _escribir_dataset(entorno, list(filas.values()))
    estadia = _evento(evento_id="ev-estadia", tipo_evento="TIENE_ESTADIA", nota="ESTADIA 3 HORAS",
                      estado_gestion="APROBADA", monto_solicitado=50000, monto_aprobado=45000,
                      aprobaciones={"ESTADIA": {"estado": "APROBADO", "resuelto_por": "JAVIER"}},
                      clave_idempotencia="k-estadia", fecha_operacional="2026-09-20")
    observacion = _evento(evento_id="ev-obs", clave_idempotencia="k-obs", fecha_operacional="2026-09-20")
    ruta = _con_eventos(entorno, estadia, observacion)
    _sin_mantenimiento_real(monkeypatch)
    capa = CapaAccionesOperacionales(entorno["raiz"])

    for guia, esperado in (("500001", ["500003", "500001"]), ("500002", ["500003", "500001", "500002"])):
        p = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": guia, "campo": "numero_transporte",
                               "valor": T_NUEVO}, actor="JAVIER")
        assert p["estado"] == "PREVIEW", p
        assert capa.ejecutar(p["token"], actor="JAVIER", confirmado_por="JAVIER")["estado"] == "APLICADA"
        eventos = {e["evento_id"]: e for e in json.loads(ruta.read_text(encoding="utf-8"))["eventos"]}
        for original in (estadia, observacion):
            actual = eventos[original["evento_id"]]
            assert actual["numeros_guia"] == esperado
            for campo, valor in original.items():
                if campo not in ("numeros_guia", "version", "historial", "actualizado_en"):
                    assert actual[campo] == valor, (original["evento_id"], campo)
            assert actual["historial"][:1] == original["historial"]
    assert {g: f["numero_transporte"] for g, f in _filas_dataset(entorno).items()} == {
        "500001.jpeg": T_NUEVO, "500002.jpeg": T_NUEVO, "500003.jpeg": T_NUEVO}


def test_fecha_del_evento_no_cambia_si_las_guias_no_coinciden_en_una_fecha(entorno, monkeypatch):
    _entorno_transporte(entorno)
    filas = _filas_dataset(entorno)
    filas["500001.jpeg"]["fecha"] = "No encontrado"   # falta: la persona confirma con advertencia
    filas["500003.jpeg"]["fecha"] = "20-09-2026"
    _escribir_dataset(entorno, list(filas.values()))
    ruta = _con_eventos(entorno, _evento(fecha_operacional="2026-09-20"))
    _sin_mantenimiento_real(monkeypatch)
    capa = CapaAccionesOperacionales(entorno["raiz"])
    p = _preview_transporte(capa)
    assert p["estado"] == "PREVIEW", p
    assert any(c.startswith("ADVERTENCIA:") for c in p["consecuencias"])
    assert not any("La fecha de la observación pasa" in c for c in p["consecuencias"])
    assert capa.ejecutar(p["token"], actor="JAVIER", confirmado_por="JAVIER")["estado"] == "APLICADA"
    evento = json.loads(ruta.read_text(encoding="utf-8"))["eventos"][0]
    assert evento["fecha_operacional"] == "2026-09-20" and evento["numeros_guia"] == ["500003", "500001"]


def test_sacar_una_guia_de_un_viaje_con_eventos_sigue_bloqueado(entorno):
    _entorno_transporte(entorno)
    _con_eventos(entorno, _evento(transporte=T_ANTERIOR, guias=("500001", "500002")))
    huella = _sha(entorno["dataset"])
    r = _preview_transporte(CapaAccionesOperacionales(entorno["raiz"]))
    assert r["codigo"] == "PRECONDICION_FALLIDA" and T_ANTERIOR in r["mensaje"] and "evento" in r["mensaje"], r
    assert _sha(entorno["dataset"]) == huella


def test_evento_con_vinculo_inconsistente_sigue_bloqueando(entorno):
    _entorno_transporte(entorno)
    capa = CapaAccionesOperacionales(entorno["raiz"])
    huella = _sha(entorno["dataset"])
    for evento in (_evento(vinculo_completo=False), _evento(guias=("500003", "999999")),
                   _evento(numeros_guia=None), _evento(naturaleza="OTRA")):
        _con_eventos(entorno, evento)
        r = _preview_transporte(capa)
        assert r["codigo"] == "PRECONDICION_FALLIDA" and "no está vinculado de forma consistente" in r["mensaje"], r
    assert _sha(entorno["dataset"]) == huella


def test_evento_cambiado_tras_la_vista_previa_no_aplica_nada(entorno, monkeypatch):
    _entorno_transporte(entorno)
    _misma_fecha(entorno)
    ruta = _con_eventos(entorno, _evento())
    _sin_mantenimiento_real(monkeypatch)
    capa = CapaAccionesOperacionales(entorno["raiz"])
    p = _preview_transporte(capa)
    assert p["estado"] == "PREVIEW", p
    # Otra persona edita la observación antes del «sí».
    _con_eventos(entorno, _evento(version=2, nota=NOTA + "\nOTRA LÍNEA"))
    antes_eventos, antes_dataset = ruta.read_bytes(), _sha(entorno["dataset"])
    r = capa.ejecutar(p["token"], actor="JAVIER", confirmado_por="JAVIER")
    assert r["estado"] != "APLICADA", r
    assert ruta.read_bytes() == antes_eventos and _sha(entorno["dataset"]) == antes_dataset


def test_fallo_al_ampliar_el_evento_tras_escribir_el_dataset_restaura_todo(entorno, monkeypatch):
    """Interrupción entre escrituras: el dataset y el ledger ya se escribieron
    cuando falla la ampliación del evento. La capa restaura los cuatro archivos
    declarados; no queda una guía unida con el evento sin ampliar."""
    import atlas_core.registro_eventos_operacionales as registro

    _entorno_transporte(entorno)
    _misma_fecha(entorno)
    ruta = _con_eventos(entorno, _evento())
    _sin_mantenimiento_real(monkeypatch)
    capa = CapaAccionesOperacionales(entorno["raiz"])
    p = _preview_transporte(capa)
    assert p["estado"] == "PREVIEW", p
    ledger = entorno["actual"] / "decisiones_aplicadas.json"
    bandeja = entorno["actual"] / "decisiones_pendientes.json"
    antes = {r: (r.read_bytes() if r.exists() else None) for r in (entorno["dataset"], ruta, ledger, bandeja)}
    escrito = {}

    def falla(**kwargs):
        escrito["dataset"] = _filas_dataset(entorno)["500001.jpeg"]["numero_transporte"]
        raise OSError("corte simulado entre escrituras")

    monkeypatch.setattr(registro, "ampliar_vinculo_eventos", falla)
    r = capa.ejecutar(p["token"], actor="JAVIER", confirmado_por="JAVIER")
    assert r["estado"] != "APLICADA", r
    assert escrito["dataset"] == T_NUEVO  # el fallo ocurrió con el dataset ya escrito
    for archivo, contenido in antes.items():
        assert (archivo.read_bytes() if archivo.exists() else None) == contenido, archivo.name


def test_agrupacion_activa_del_viaje_destino_sigue_bloqueando_aunque_el_evento_sea_consistente(entorno):
    from atlas_core.agrupacion_viajes import SCHEMA_VERSION as SCHEMA_AGRUPACION
    _entorno_transporte(entorno)
    _con_eventos(entorno, _evento())
    (entorno["actual"] / "agrupaciones_viaje.json").write_text(json.dumps({
        "schema_version": SCHEMA_AGRUPACION,
        "agrupaciones": [{"agrupacion_id": "g1", "estado": "ACTIVA", "transportes": [T_NUEVO, "0000900009"]}],
    }), encoding="utf-8")
    r = _preview_transporte(CapaAccionesOperacionales(entorno["raiz"]))
    assert r["codigo"] == "PRECONDICION_FALLIDA" and "agrupación" in r["mensaje"], r


def test_contradiccion_de_chofer_sigue_bloqueando_aunque_el_viaje_tenga_eventos(entorno):
    _entorno_transporte(entorno)
    filas = _filas_dataset(entorno)
    filas["500003.jpeg"].update(chofer="OTRO CHOFER", rut_chofer="11.111.111-1")
    _escribir_dataset(entorno, list(filas.values()))
    _con_eventos(entorno, _evento())
    r = _preview_transporte(CapaAccionesOperacionales(entorno["raiz"]))
    assert r["codigo"] == "PRECONDICION_FALLIDA", r


# ------------------------------------------------ informe MBT: chofer corregido

def _viaje(choferes=None):
    from atlas_core.gestor_viajes import agrupar_viajes
    filas = [
        _fila("493927", numero_transporte="0000377119", chofer="ADRES TIRRT", rut_chofer="No encontrado"),
        _fila("493928", numero_transporte="0000377119", chofer="ANDRES TORRES", rut_chofer="13.447.789-K"),
    ]
    viajes, _ = agrupar_viajes(filas, choferes_operacionales=choferes or {})
    assert len(viajes) == 1
    return viajes[0]


def test_documentos_operacionales_publican_el_chofer_corregido_por_una_persona():
    viaje = _viaje({"493927.jpeg": {"nombre": "ANDRES TORRES", "rut": "13.447.789-K"}})
    por_guia = {d["numero_guia"]: d for d in viaje.documentos_operacionales}
    assert por_guia["493927"]["chofer"] == "ANDRES TORRES"
    assert por_guia["493927"]["rut_chofer"] == "13.447.789-K"
    # La guía sin corrección no publica chofer operacional: el informe usa su lectura.
    assert "chofer" not in por_guia["493928"]
    # La evidencia impresa se conserva tal cual.
    evidencia = {e["numero_guia"]: e for e in viaje.a_dict()["evidencias_documentos"]}
    assert evidencia["493927"]["chofer"] == "ADRES TIRRT"


def test_sin_correccion_humana_no_se_publica_chofer_operacional():
    viaje = _viaje()
    assert all("chofer" not in d for d in viaje.documentos_operacionales)


# ------------------- envío Mobile ya procesado: su fila vigente manda (493928)

def _ocr_493928():
    # Lectura ORIGINAL guardada en el envío (antes de las correcciones de Javier).
    return {"numero_guia": "493928", "numero_transporte": "0000377119", "fecha": "17-11-2024",
            "chofer": "No encontrado", "rut_chofer": "No encontrado"}


def _fila_vigente(guia, **extra):
    fila = {"archivo": f"mobile/{guia}/original.jpg", "numero_guia": guia, "numero_transporte": "0000377119",
            "fecha": "17-12-2026", "chofer": "ANDRES TORRES", "rut_chofer": "13.447.789-K"}
    fila.update(extra)
    return fila


def test_reevaluar_envio_usa_la_fila_corregida_y_no_la_lectura_ocr_original():
    from atlas_core.mobile import asociar_documento
    hermana = [_fila_vigente("493929")]
    # Sin la fila vigente (comportamiento de 3c10547): un envío ya asociado se degradaba.
    sin_fila = asociar_documento(_ocr_493928(), hermana)
    assert sin_fila["estado"] == "PROPUESTA_REQUIERE_REVISION" and sin_fila["bloqueo_integridad"] == "FECHA_DISTINTA"
    con_fila = asociar_documento(_ocr_493928(), hermana, fila_documento=_fila_vigente("493928"))
    assert con_fila["estado"] == "ASOCIADO_AUTOMATICAMENTE" and con_fila["numero_transporte"] == "0000377119", con_fila


def test_reevaluar_envio_con_contradiccion_real_en_la_fila_vigente_sigue_en_revision():
    from atlas_core.mobile import asociar_documento
    hermana = [_fila_vigente("493929")]
    otra_fecha = asociar_documento(_ocr_493928(), hermana, fila_documento=_fila_vigente("493928", fecha="18-12-2026"))
    assert otra_fecha["estado"] == "PROPUESTA_REQUIERE_REVISION" and otra_fecha["bloqueo_integridad"] == "FECHA_DISTINTA"
    otro_chofer = asociar_documento(_ocr_493928(), hermana,
                                    fila_documento=_fila_vigente("493928", chofer="OTRO", rut_chofer="11.111.111-1"))
    assert otro_chofer["estado"] == "PROPUESTA_REQUIERE_REVISION" and otro_chofer["bloqueo_integridad"] == "CHOFER_DISTINTO"


def test_fila_vigente_sin_datos_no_completa_lo_que_falta():
    from atlas_core.mobile import asociar_documento
    r = asociar_documento(_ocr_493928() | {"fecha": "No encontrado"}, [_fila_vigente("493929")],
                          fila_documento=_fila_vigente("493928", fecha="No encontrado", rut_chofer="No encontrado"))
    assert r["estado"] == "PROPUESTA_REQUIERE_REVISION", r
