"""P-028 · Transporte con y sin ceros iniciales (caso real 493929, 17/12/2026).

Javier escribió el transporte 377119 en la tarjeta Mobile de la guía 493929.
El viaje existía como 0000377119 (guía 493928, mismo chofer) y Atlas
respondió que «no existe en la operación vigente y no tiene diez dígitos».
La tarjeta además mostraba un aviso técnico del diario de recuperación de
Cloud. Datos sintéticos en tmp_path; nunca la raíz real."""
from __future__ import annotations

import io
import json
import logging
import sys
from pathlib import Path

import pytest

import resolver_envio_mobile as resolver_mod
from atlas_core import numero_transporte as nt
from tests.test_resolver_envio_mobile_documento import (  # noqa: F401
    ARCHIVO, ENVIO, _assert_sin_cambios, _capa, _escribir, _filas, _sin_cambios, con_envio,
)
from tests.test_acciones_operacionales import _fila, entorno  # noqa: F401

RAIZ_CODIGO = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------ regla única

@pytest.mark.parametrize("escrito", ["377119", "0000377119", "00377119", " 377 119 ", "0000-377.119", "000377119"])
def test_con_o_sin_ceros_iniciales_es_el_mismo_transporte(escrito):
    assert nt.canonico(escrito) == "0000377119"
    assert nt.equivalentes(escrito, "0000377119")
    assert nt.clave(escrito) == nt.clave("0000377119")


@pytest.mark.parametrize("escrito", ["", "No encontrado", "0000000000", "37711", "0000037711", "00000377119",
                                     "37711900000", "377119X", "３７７１１９"])
def test_lo_que_no_es_un_transporte_completo_no_tiene_forma_canonica(escrito):
    assert nt.canonico(escrito) == ""
    assert not nt.equivalentes(escrito, escrito)
    assert nt.explicar_invalido(escrito)


def test_nunca_se_quitan_ni_agregan_digitos_significativos():
    assert not nt.equivalentes("377119", "3771190")
    assert not nt.equivalentes("377119", "0003771190")
    assert nt.canonico("1234567890") == "1234567890"


# ------------------------------------------------------------ Revisión → Envíos Mobile (resolver)

def test_493929_transporte_sin_ceros_se_une_al_viaje_existente(con_envio):
    """El viaje 0000900001 ya existe con otra guía del mismo chofer: «900001» lo encuentra."""
    e = con_envio
    r = resolver_mod.resolver(e["raiz"], ENVIO, "900001", capa=_capa(e))
    assert r["ok"] and r["documento_incorporado"] and not r["transporte_nuevo"]
    assert r["numero_transporte"] == "0000900001"
    filas = _filas(e)
    assert filas[ARCHIVO]["numero_transporte"] == "0000900001"
    assert {f["numero_transporte"] for f in filas.values()} == {"0000900001"}  # ningún viaje paralelo
    registro = json.loads((e["carpeta"] / "envio.json").read_text(encoding="utf-8"))
    assert registro["resultado_asociacion"]["numero_transporte"] == "0000900001"


def test_transporte_nuevo_sin_ceros_se_confirma_en_forma_canonica(con_envio):
    """Requisito 2: un transporte válido que aún no existe se confirma manualmente."""
    e = con_envio
    r = resolver_mod.resolver(e["raiz"], ENVIO, "377119", capa=_capa(e))
    assert r["ok"] and r["transporte_nuevo"] and r["numero_transporte"] == "0000377119"
    assert _filas(e)[ARCHIVO]["numero_transporte"] == "0000377119"


def test_equivalencia_conserva_la_validacion_de_chofer(con_envio):
    e = con_envio
    filas = list(_filas(e).values())
    for f in filas:
        if f["archivo"] == ARCHIVO:
            f["rut_chofer"], f["chofer"] = "15454297-3", "RODRIGO NAHUELÑIR"
    _escribir(e, filas)
    antes = _sin_cambios(e)
    with pytest.raises(ValueError, match="0000900001 pertenece a otro chofer"):
        resolver_mod.resolver(e["raiz"], ENVIO, "900001", capa=_capa(e))
    _assert_sin_cambios(e, antes)


def test_equivalencia_conserva_la_validacion_de_fecha(con_envio):
    """Antes de corregir la fecha de 493928 (17-11-2024), 493929 no podía unirse a su viaje."""
    e = con_envio
    filas = list(_filas(e).values())
    for f in filas:
        f["fecha"] = "17-11-2024" if f["archivo"] != ARCHIVO else "17-12-2026"
    _escribir(e, filas)
    antes = _sin_cambios(e)
    with pytest.raises(ValueError, match="es del 17-11-2024"):
        resolver_mod.resolver(e["raiz"], ENVIO, "900001", capa=_capa(e))
    _assert_sin_cambios(e, antes)


def test_duplicado_se_detecta_con_otra_escritura_y_sin_rutas_internas(con_envio):
    e = con_envio
    filas = list(_filas(e).values())
    filas.append(_fila("500003", archivo="mobile/0f0e0d0c-1111-2222-3333-444455556666/original.jpg",
                       numero_transporte="0000900005"))
    _escribir(e, filas)
    antes = _sin_cambios(e)
    with pytest.raises(ValueError) as error:
        resolver_mod.resolver(e["raiz"], ENVIO, "900005", capa=_capa(e))
    mensaje = str(error.value)
    assert "ya está registrada en el transporte 0000900005" in mensaje
    assert "mobile/" not in mensaje and ".jpg" not in mensaje and "0f0e0d0c" not in mensaje
    _assert_sin_cambios(e, antes)


# ------------------------------------------------------------ capa oficial (B1, ficha, lote, Revisión)

def test_capa_oficial_escribe_siempre_la_forma_canonica(con_envio):
    e = con_envio
    capa = _capa(e)
    preview = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": "500003", "campo": "NUMERO_TRANSPORTE",
                                                              "valor": "377119", "archivo": ARCHIVO}, actor="JAVIER")
    assert preview["estado"] == "PREVIEW", preview
    assert preview["valor_propuesto"] == {"numero_transporte": "0000377119"}


def test_capa_oficial_explica_un_numero_incompleto(con_envio):
    e = con_envio
    antes = _sin_cambios(e)
    r = _capa(e).previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": "500003", "campo": "NUMERO_TRANSPORTE",
                                                             "valor": "3771", "archivo": ARCHIVO}, actor="JAVIER")
    assert r["estado"] == "RECHAZADA" and r["codigo"] == "PARAMETRO_INVALIDO"
    assert "parece incompleto" in r["mensaje"]
    _assert_sin_cambios(e, antes)


# ------------------------------------------------------------ consolidación de viajes

def test_consolidacion_no_une_una_lectura_ocr_incompleta_con_otro_viaje():
    """Las filas del dataset vienen del OCR. «000377119» puede ser el
    0000377119 sin un cero o un transporte futuro 0001377119 sin su primer
    dígito: la agrupación nunca las une. Las personas escriben siempre la
    forma canónica (capa oficial), así que no hace falta unirlas."""
    from atlas_core.gestor_viajes import agrupar_viajes
    base = {"estado_procesamiento": "OK", "fecha": "17-12-2026", "chofer": "ANDRES TORRES",
            "rut_chofer": "13.447.789-K", "cliente": "ACEROS COX COMERCIAL SA"}
    filas = [{**base, "archivo": "a.jpg", "numero_guia": "493928", "numero_transporte": "0000377119"},
             {**base, "archivo": "b.jpg", "numero_guia": "493930", "numero_transporte": "000377119"}]
    viajes, _sin_transporte = agrupar_viajes(filas)
    assert {v.numero_transporte for v in viajes} == {"000377119", "0000377119"} and len(viajes) == 2


def test_no_encontrado_nunca_agrupa_viajes():
    from atlas_core.gestor_viajes import agrupar_viajes
    filas = [{"archivo": f"{g}.jpg", "estado_procesamiento": "OK", "numero_guia": g,
              "numero_transporte": "No encontrado", "fecha": "17-12-2026"} for g in ("493927", "493929")]
    viajes, sin_transporte = agrupar_viajes(filas)
    assert viajes == [] and len(sin_transporte) == 2


def test_viaje_id_no_cambia():
    from uuid import NAMESPACE_URL, uuid5
    from atlas_core.gestor_viajes import agrupar_viajes
    filas = [{"archivo": "a.jpg", "estado_procesamiento": "OK", "numero_guia": "1", "numero_transporte": "0000377119"},
             {"archivo": "c.jpg", "estado_procesamiento": "OK", "numero_guia": "2", "numero_transporte": "000036042"}]
    viajes, _sin_transporte = agrupar_viajes(filas)
    ids = {v.numero_transporte: v.viaje_id for v in viajes}
    assert ids["0000377119"] == str(uuid5(NAMESPACE_URL, "atlas:viaje:0000377119"))
    assert ids["000036042"] == str(uuid5(NAMESPACE_URL, "atlas:viaje:000036042"))


def test_confirmar_no_toma_una_lectura_ocr_incompleta_como_viaje_existente(con_envio):
    """Javier escribe 377119; en el dataset sólo hay una lectura OCR
    «000377119» de otra guía. No se une a ella: el transporte se trata como
    NUEVO (y en ese camino se exige el documento y se registra canónico)."""
    e = con_envio
    filas = list(_filas(e).values())
    filas.append(_fila("500009", archivo="otra.jpg", numero_transporte="000377119"))
    nuevo = resolver_mod.validar_transporte_destino(filas, _filas(e)[ARCHIVO], "377119", archivo=ARCHIVO)
    assert nuevo is True


@pytest.mark.parametrize("significativos", [6, 7, 8, 9, 10])
def test_guias_futuras_con_mas_cifras_conservan_la_equivalencia(significativos):
    """Series futuras: 7, 8… cifras significativas siguen la misma regla, y
    nunca se confunden con la serie actual de 6."""
    import random
    rnd = random.Random(significativos)
    for _ in range(200):
        n = str(rnd.randrange(10 ** (significativos - 1), 10 ** significativos))
        canon = n.zfill(10)
        assert nt.canonico(n) == canon and nt.canonico(canon) == canon
        assert nt.equivalentes(n, canon)
        if significativos > 6:
            assert not nt.equivalentes(n[1:], canon)  # perder el primer dígito nunca equivale
    assert nt.canonico("1" * 11) == ""  # más de 10 dígitos: nunca se recorta


# ------------------------------------------------------------ búsqueda B1

def test_busqueda_por_transporte_sin_ceros():
    from atlas_core.consultas_atlas import METRICA_COUNT_VIAJES, ConsultaAtlas, _fila_coincide
    viaje = {"numero_transporte": "0000377119", "transportes_aza": ""}
    assert _fila_coincide(viaje, ConsultaAtlas(METRICA_COUNT_VIAJES, {"numero_transporte": "377119"}), None)
    assert _fila_coincide(viaje, ConsultaAtlas(METRICA_COUNT_VIAJES, {"numero_transporte": "0000377119"}), None)
    assert not _fila_coincide(viaje, ConsultaAtlas(METRICA_COUNT_VIAJES, {"numero_transporte": "377118"}), None)


# ------------------------------------------------------------ tarjeta sin avisos técnicos

def test_cli_desktop_deja_en_stderr_solo_el_mensaje(tmp_path, monkeypatch):
    """El aviso «Estado confirmado: … diario(s) de recuperación abiertos en Cloud»
    va al registro técnico, no a la tarjeta."""
    import runpy
    import atlas_core.desktop_operacion as operacion

    def ejecutar_falso(_solicitud):
        logging.getLogger("atlas_core.estado_confirmado").warning(
            "Estado confirmado: %d diario(s) de recuperación abiertos en Cloud: %s", 1,
            [".atlas_custodia/diarios/pc-x/9145.json"])
        raise ValueError("El transporte 3771 parece incompleto.")

    monkeypatch.setattr(operacion, "ejecutar", ejecutar_falso)
    monkeypatch.setenv("ATLAS_DIAGNOSTICO_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))
    error = io.StringIO()
    monkeypatch.setattr(sys, "stderr", error)
    with pytest.raises(SystemExit) as salida:
        runpy.run_path(str(RAIZ_CODIGO / "desktop_operacion_cli.py"), run_name="__main__")
    assert salida.value.code == 1
    assert error.getvalue().strip() == "El transporte 3771 parece incompleto."
    registro = (tmp_path / "desktop_operacion.log").read_text(encoding="utf-8")
    assert "9145.json" in registro and "parece incompleto" in registro


# ------------------------------------------------------------ integridad única al unir a un viaje

from atlas_core import integridad_viaje as iv  # noqa: E402

_VIAJE = [{"numero_guia": "493928", "chofer": "ANDRES TORRES", "rut_chofer": "13.447.789-K", "fecha": "17-12-2026"}]


@pytest.mark.parametrize("guia, codigo, admitida, completa", [
    ({"numero_guia": "493929", "rut_chofer": "13447789-K", "fecha": "17-12-2026"}, "", True, True),
    ({"numero_guia": "1", "rut_chofer": "12.345.678-5", "fecha": "17-12-2026"}, iv.CHOFER_DISTINTO, False, False),
    ({"numero_guia": "1", "rut_chofer": "13.447.789-K", "fecha": "16-12-2026"}, iv.FECHA_DISTINTA, False, False),
    # Contradicción con un dato faltante: sigue siendo contradicción (nunca advertencia).
    ({"numero_guia": "1", "rut_chofer": "12.345.678-5", "fecha": ""}, iv.CHOFER_DISTINTO, False, False),
    ({"numero_guia": "493927", "chofer": "ADRES TIRRT", "rut_chofer": "No encontrado", "fecha": "No encontrado"},
     iv.SIN_CORROBORACION, True, False),
    ({"numero_guia": "1", "rut_chofer": "", "fecha": "17-12-2026"}, iv.FALTA_RUT, True, False),
    ({"numero_guia": "1", "rut_chofer": "13.447.789-K", "fecha": ""}, iv.FALTA_FECHA, True, False),
    (None, iv.SIN_CORROBORACION, True, False),  # envío sin documento leído
])
def test_regla_unica_de_integridad(guia, codigo, admitida, completa):
    """Contradicción: bloquea. Dato faltante: admitida sólo con confirmación
    humana (nunca `completa`, que es lo único que acepta un camino automático)."""
    v = iv.verificar_pertenencia(guia, _VIAJE, numero_transporte="0000377119")
    assert (v.codigo, v.admitida, v.completa) == (codigo, admitida, completa)


def test_falta_un_dato_da_advertencia_explicita():
    v = iv.verificar_pertenencia({"numero_guia": "1", "rut_chofer": "", "fecha": "17-12-2026"}, _VIAJE)
    assert v.admitida and not v.completa and v.faltantes == (iv.FALTA_RUT,)
    assert v.avisos == ("La guía 1 no tiene RUT del chofer legible: no se comprobó el chofer.",)
    assert "Revise el original" in v.mensaje and "sólo una persona puede confirmarlo" in v.mensaje


def test_viaje_sin_chofer_ni_fecha_tampoco_se_comprueba():
    v = iv.verificar_pertenencia({"numero_guia": "1", "rut_chofer": "13447789-K", "fecha": "17-12-2026"},
                                 [{"numero_guia": "2", "rut_chofer": "", "fecha": ""}])
    assert v.admitida and not v.completa and v.sin_corroboracion
    assert "El viaje no tiene RUT del chofer registrado" in v.avisos[0]


def test_transporte_nuevo_no_tiene_nada_que_contrastar():
    assert iv.verificar_pertenencia({"numero_guia": "1"}, []).completa


def test_mensaje_sin_corroboracion_explica_que_revisar():
    v = iv.verificar_pertenencia({"numero_guia": "493927", "rut_chofer": "No encontrado", "fecha": "No encontrado"},
                                 _VIAJE, numero_transporte="0000377119")
    assert "No se pudo comprobar el chofer y la fecha de la guía 493927" in v.mensaje
    assert "ANDRES TORRES" in v.mensaje and "17-12-2026" in v.mensaje and "Revise el original" in v.mensaje


def _registro_envio(e):
    return json.loads((e["carpeta"] / "envio.json").read_text(encoding="utf-8"))


def test_resolver_mobile_sin_chofer_ni_fecha_exige_segunda_confirmacion(con_envio):
    """Caso 493927: la guía sin RUT ni fecha no se une con un clic. La tarjeta
    muestra la advertencia (con el original a la vista) y sólo una segunda
    confirmación explícita con el mismo transporte la une."""
    e = con_envio
    filas = _filas(e)
    filas[ARCHIVO].update(rut_chofer="No encontrado", fecha="No encontrado")
    otras = [f for a, f in filas.items() if a != ARCHIVO]
    _escribir(e, list(filas.values()))
    dataset_antes = e["dataset"].read_bytes()
    transporte = otras[0]["numero_transporte"].lstrip("0")
    with pytest.raises(ValueError, match="No se pudo comprobar el chofer y la fecha de la guía 500003") as aviso:
        resolver_mod.resolver(e["raiz"], ENVIO, transporte, capa=_capa(e))
    assert "No se unió nada" in str(aviso.value) and f"({transporte})" in str(aviso.value)
    assert e["dataset"].read_bytes() == dataset_antes
    registro = _registro_envio(e)
    assert registro["estado"] == "REQUIERE_REVISION"
    assert registro["advertencia_integridad_mostrada"]["numero_transporte"] == otras[0]["numero_transporte"]
    r = resolver_mod.resolver(e["raiz"], ENVIO, transporte, capa=_capa(e))
    assert r["ok"] and r["numero_transporte"] == otras[0]["numero_transporte"]
    registro = _registro_envio(e)
    assert registro["estado"] == "ASOCIADO"
    assert "No se pudo comprobar" in registro["resultado_asociacion"]["advertencia_integridad_confirmada"]["advertencia"]


def test_resolver_mobile_contradiccion_nunca_se_confirma_con_un_segundo_clic(con_envio):
    e = con_envio
    filas = _filas(e)
    filas[ARCHIVO].update(rut_chofer="9.708.225-1")
    _escribir(e, list(filas.values()))
    antes = _sin_cambios(e)
    for _ in range(2):
        with pytest.raises(ValueError, match="pertenece a otro chofer"):
            resolver_mod.resolver(e["raiz"], ENVIO, "900001", capa=_capa(e))
    _assert_sin_cambios(e, antes)


def test_capa_oficial_sin_corroboracion_advierte_y_exige_confirmacion(entorno):
    from atlas_core.acciones_operacionales import CapaAccionesOperacionales
    from tests.test_acciones_operacionales import _entorno_transporte, _filas_dataset, _escribir_dataset
    _entorno_transporte(entorno)
    filas = _filas_dataset(entorno)
    filas["500001.jpeg"].update(rut_chofer="No encontrado", fecha="No encontrado")
    filas["500003.jpeg"].update(fecha="20-09-2026")
    _escribir_dataset(entorno, list(filas.values()))
    antes = entorno["dataset"].read_bytes()
    capa = CapaAccionesOperacionales(entorno["raiz"])
    p = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": "500001", "campo": "numero_transporte",
                                                        "valor": "900002"}, actor="JAVIER")
    assert p["estado"] == "PREVIEW", p
    advertencia = [c for c in p["consecuencias"] if c.startswith("ADVERTENCIA:")]
    assert advertencia and "No se pudo comprobar el chofer y la fecha" in advertencia[0]
    assert any("Original de la guía: 500001.jpeg" in c for c in p["consecuencias"])
    assert entorno["dataset"].read_bytes() == antes  # la vista previa no escribe
    # Sin confirmación humana explícita no se aplica.
    r = capa.ejecutar(p["token"], actor="B1", confirmado_por="")
    assert r["estado"] != "APLICADA" and entorno["dataset"].read_bytes() == antes


def test_capa_oficial_no_duplica_la_guia_en_el_viaje_destino(entorno):
    from atlas_core.acciones_operacionales import CapaAccionesOperacionales
    from tests.test_acciones_operacionales import _entorno_transporte, _filas_dataset, _escribir_dataset
    _entorno_transporte(entorno)
    filas = _filas_dataset(entorno)
    destino = next(f for f in filas.values() if f["numero_transporte"] == "0000900002")
    copia = dict(destino, archivo="copia-500001.jpeg", numero_guia="500001")
    _escribir_dataset(entorno, [*filas.values(), copia])
    capa = CapaAccionesOperacionales(entorno["raiz"])
    p = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": "500001", "archivo": "500001.jpeg", "campo": "numero_transporte",
                                                        "valor": "900002"}, actor="JAVIER")
    # Protección de duplicado ya existente en la capa (P-028 la conserva).
    assert p["estado"] == "RECHAZADA" and "ya existe la guía 500001 con transporte 0000900002" in p["mensaje"], p


def test_capa_oficial_rechaza_fecha_distinta_y_avisa_dato_faltante(entorno):
    from atlas_core.acciones_operacionales import CapaAccionesOperacionales
    from tests.test_acciones_operacionales import _entorno_transporte, _filas_dataset, _escribir_dataset
    _entorno_transporte(entorno)
    filas = _filas_dataset(entorno)
    filas["500001.jpeg"].update(fecha="19-09-2026")
    filas["500003.jpeg"].update(fecha="20-09-2026")
    _escribir_dataset(entorno, list(filas.values()))
    capa = CapaAccionesOperacionales(entorno["raiz"])
    p = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": "500001", "campo": "numero_transporte",
                                                        "valor": "900002"}, actor="JAVIER")
    assert p["estado"] == "RECHAZADA" and "es del 20-09-2026" in p["mensaje"], p
    filas["500001.jpeg"].update(fecha="No encontrado")
    _escribir_dataset(entorno, list(filas.values()))
    p = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": "500001", "campo": "numero_transporte",
                                                        "valor": "900002"}, actor="JAVIER")
    assert p["estado"] == "PREVIEW", p
    assert any("no tiene fecha legible" in c for c in p["consecuencias"])


def test_asociacion_automatica_no_une_chofer_distinto():
    from atlas_core.mobile import asociar_documento
    datos = {"numero_guia": "999990", "numero_transporte": "0000377119", "rut_chofer": "12.345.678-5",
             "fecha": "17-12-2026"}
    filas = [{"archivo": "a.jpg", "numero_guia": "493928", "numero_transporte": "0000377119", **_VIAJE[0]}]
    r = asociar_documento(datos, filas)
    assert r["estado"] == "PROPUESTA_REQUIERE_REVISION" and r["bloqueo_integridad"] == iv.CHOFER_DISTINTO


# ------------------------------------------------------------ caminos automáticos (negativos)

_FILA_VIAJE = {"archivo": "a.jpg", "numero_guia": "493928", "numero_transporte": "0000377119", **_VIAJE[0]}


def test_asociacion_automatica_por_folio_existente_de_otro_chofer_no_se_asocia():
    """Folio repetido: la fila de ese folio es de otro chofer. No es este documento."""
    from atlas_core.mobile import asociar_documento
    datos = {"numero_guia": "493928", "numero_transporte": "No encontrado", "rut_chofer": "9.708.225-1",
             "fecha": "17-12-2026"}
    r = asociar_documento(datos, [dict(_FILA_VIAJE)])
    assert r["estado"] == "PROPUESTA_REQUIERE_REVISION" and r["bloqueo_integridad"] == iv.CHOFER_DISTINTO


@pytest.mark.parametrize("datos_guia, viaje_extra, codigo", [
    ({"rut_chofer": "", "fecha": "17-12-2026"}, {}, iv.FALTA_RUT),
    ({"rut_chofer": "13447789-K", "fecha": "No encontrado"}, {}, iv.FALTA_FECHA),
    ({"rut_chofer": "No encontrado", "fecha": "No encontrado"}, {}, iv.SIN_CORROBORACION),
    ({"rut_chofer": "13447789-K", "fecha": "17-12-2026"}, {"rut_chofer": ""}, iv.FALTA_RUT),  # falta en el viaje
])
def test_asociacion_automatica_con_un_dato_faltante_va_a_revision(datos_guia, viaje_extra, codigo):
    from atlas_core.mobile import asociar_documento
    datos = {"numero_guia": "999990", "numero_transporte": "0000377119", **datos_guia}
    r = asociar_documento(datos, [{**_FILA_VIAJE, **viaje_extra}])
    assert r["estado"] == "PROPUESTA_REQUIERE_REVISION" and r["bloqueo_integridad"] == codigo
    assert r["numero_transporte"] == "" and "No se pudo comprobar" in r["motivo"]


def test_asociacion_automatica_por_tanda_con_dato_faltante_va_a_revision():
    from atlas_core.mobile import asociar_documento
    datos = {"numero_guia": "999990", "numero_transporte": "No encontrado", "rut_chofer": "13447789-K", "fecha": ""}
    r = asociar_documento(datos, [dict(_FILA_VIAJE)], candidatos_lote=["0000377119"])
    assert r["estado"] == "PROPUESTA_REQUIERE_REVISION" and r["bloqueo_integridad"] == iv.FALTA_FECHA


def test_asociacion_automatica_completa_se_asocia():
    from atlas_core.mobile import asociar_documento
    datos = {"numero_guia": "999990", "numero_transporte": "0000377119", "rut_chofer": "13.447.789-K",
             "fecha": "17-12-2026"}
    assert asociar_documento(datos, [dict(_FILA_VIAJE)])["estado"] == "ASOCIADO_AUTOMATICAMENTE"


@pytest.mark.parametrize("leido, aceptado", [
    ("0000377119", True), ("000377119", False), ("377119", False), ("00000036042", False),
    ("00002617521105", False), ("0000036042", False),
])
def test_reparador_solo_acepta_un_transporte_ocr_completo(leido, aceptado):
    from atlas_core.reprocesamiento_reparador import CAMPOS_REPARABLES
    assert CAMPOS_REPARABLES["numero_transporte"][1](leido) is aceptado


def _evidencia(*lineas):
    from atlas_core.reprocesamiento_reparador import EvidenciaOCR
    return EvidenciaOCR(lineas=tuple(lineas), bloques=())


@pytest.mark.parametrize("rut_guia, fecha_guia, se_repara", [
    ("13447789-K", "17-12-2026", True),
    ("9708225-1", "17-12-2026", False),       # contradicción
    ("No encontrado", "17-12-2026", False),   # falta el chofer
    ("13447789-K", "16-12-2026", False),      # otra fecha
])
def test_reparador_no_une_por_relectura_sin_integridad(rut_guia, fecha_guia, se_repara):
    from atlas_core.reprocesamiento_reparador import _reparar_campos_documento
    fila = {"archivo": "b.jpg", "numero_guia": "999990", "numero_transporte": "No encontrado",
            "rut_chofer": rut_guia, "fecha": fecha_guia, "motivos_revision_documento": "TRANSPORTE_AUSENTE"}
    cambios = _reparar_campos_documento(
        fila, {"numero_transporte": "0000377119"}, [], documento_degradado=False,
        evidencia_ocr=_evidencia("NRO. TRANSPORTE 0000377119"), filas_dataset=[dict(_FILA_VIAJE), fila])
    assert any(c.campo == "numero_transporte" for c in cambios) is se_repara


def test_ingreso_ocr_con_transporte_incompleto_va_a_revision_480728(monkeypatch, tmp_path):
    """480728: el OCR leyó «000036042» (un dígito tapado por un círculo). Nunca
    pasa a ser un transporte operativo propio: queda «No encontrado», con
    TRANSPORTE_AUSENTE (bloqueante, vía de corrección de siempre) y la lectura
    conservada como evidencia."""
    from atlas_core import procesamiento_masivo as pm
    from tests.test_trazabilidad_ocr import _configurar_ocr_simple, _datos_completos
    datos = _datos_completos()
    clave = next(k for k in datos if "transporte" in k.lower())
    datos[clave] = "000036042"
    _configurar_ocr_simple(monkeypatch, datos)
    fila = pm.procesar_archivo(tmp_path / "480728.jpg")
    assert fila["numero_transporte"] == "No encontrado"
    assert "TRANSPORTE_AUSENTE" in fila["motivos_revision_documento"].split(" | ")
    assert fila["indicador_revision"] == "REVISAR"
    assert json.loads(fila["metricas_procesamiento_json"])["transporte_leido_no_valido"] == "000036042"


def test_ingreso_ocr_con_transporte_completo_no_cambia(monkeypatch, tmp_path):
    from atlas_core import procesamiento_masivo as pm
    from tests.test_trazabilidad_ocr import _configurar_ocr_simple, _datos_completos
    datos = _datos_completos()
    clave = next(k for k in datos if "transporte" in k.lower())
    _configurar_ocr_simple(monkeypatch, datos)
    fila = pm.procesar_archivo(tmp_path / "g.jpg")
    assert fila["numero_transporte"] == datos[clave]
    assert "transporte_leido_no_valido" not in json.loads(fila["metricas_procesamiento_json"])


def test_mismo_viaje_sin_chofer_comprobado_no_rellena_el_transporte():
    from tests.test_corroboracion_mismo_viaje_475498 import OCR_475498, _caso
    sin_rut = [l for l in OCR_475498 if "9708225" not in l.replace(".", "").replace("-", "")]
    assert sin_rut != list(OCR_475498)
    corroborados, fila = _caso(ocr=sin_rut)
    assert corroborados == [] and fila["numero_transporte"] == "No encontrado"


@pytest.mark.parametrize("escrito, guardado, coincide", [
    ("377119", "0000377119", True), ("0000377119", "0000377119", True),
    ("377119", "000377119", False),      # lectura OCR incompleta: no es ese viaje
    ("36042", "000036042", True),        # heredado: se encuentra
    ("000036042", "000036042", True),
    ("36042", "0000360420", False),
    ("36042", "No encontrado", False), ("No encontrado", "No encontrado", False),
])
def test_busqueda_encuentra_heredados_sin_volverlos_validos(escrito, guardado, coincide):
    assert nt.coincide_en_busqueda(escrito, guardado) is coincide
    assert nt.canonico("000036042") == ""


def test_observacion_encuentra_un_transporte_heredado_por_como_se_lee(entorno):
    from atlas_core.acciones_operacionales import CapaAccionesOperacionales
    from tests.test_acciones_operacionales import _filas_dataset, _escribir_dataset
    filas = list(_filas_dataset(entorno).values())
    filas.append(_fila("480728", numero_transporte="000036042"))
    _escribir_dataset(entorno, filas)
    capa = CapaAccionesOperacionales(entorno["raiz"])
    p = capa.previsualizar("VIAJE_AGREGAR_OBSERVACION", {"transportes": ["36042"], "texto": "prueba"}, actor="JAVIER")
    assert p["estado"] == "PREVIEW", p
    assert "000036042" in json.dumps(p, ensure_ascii=False)


# ------------------------------------------------------------ 480728: transporte guardado inválido -> Revisión

def _fila_480728(**extra):
    return {"archivo": "480728.jpg", "numero_guia": "480728", "numero_transporte": "000036042",
            "estado_procesamiento": "OK", "estado_documental": "OK", **extra}


# P0 18/12 (494023): toda guía vigente sin transporte canónico tiene tarjeta
# (también ausente); antes quedaba invisible. Con letras no llega de la operación.
@pytest.mark.parametrize("transporte, alerta", [
    ("000036042", True), ("37253", True), ("00002617521105", True), ("T-1", False),
    ("0000377119", False), ("No encontrado", True), ("", True),
])
def test_transporte_guardado_invalido_se_detecta_sin_tocar_la_fila(transporte, alerta):
    from atlas_core.alertas_transporte import transporte_invalido
    fila = _fila_480728(numero_transporte=transporte)
    copia = dict(fila)
    assert (transporte_invalido(fila) is not None) is alerta
    assert fila == copia


def test_tarjeta_transporte_invalido_tiene_via_de_resolucion_y_se_retira_al_corregir():
    from atlas_core.alertas_transporte import actualizar_alertas_transporte
    from atlas_core.b1_operador import instruccion_en_revision
    from atlas_core.decisiones_pendientes import TIPOS_SOPORTADOS
    otra = {"decision_id": "x", "tipo": "PESO_NO_DISPONIBLE", "documento": {"archivo": "480728.jpg"}}
    [tarjeta] = [d for d in actualizar_alertas_transporte([_fila_480728()], [otra])
                 if d["tipo"] == "TRANSPORTE_INVALIDO"]
    assert tarjeta["tipo"] in TIPOS_SOPORTADOS and tarjeta["campo"] == "numero_transporte"
    assert tarjeta["motivos"] == ["TRANSPORTE_INCOMPLETO"] and tarjeta["valor_documental"] == "000036042"
    assert tarjeta["documento"]["archivo"] == "480728.jpg"   # el original se abre desde la tarjeta
    # Vía real: B1 en la propia tarjeta corrige el transporte por el canal oficial.
    assert instruccion_en_revision(tarjeta, "el transporte es 360424") == "El transporte de la guía 480728 es 360424"
    # Corregido el dato, la tarjeta se retira; las demás tarjetas se conservan.
    despues = actualizar_alertas_transporte([_fila_480728(numero_transporte="0000360424")], [tarjeta, otra])
    assert despues == [otra]
