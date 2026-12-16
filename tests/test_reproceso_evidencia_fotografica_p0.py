"""P0 16/12/2026 -- reprocesamiento de guías existentes con nuevas fotografías.

Caso real 493749: la guía entró por Mobile y una foto de mejor calidad
ingresada desde Desktop se descartaba como «ya registrada» sin mirarla.
Identidad documental (la guía) != evidencia fotográfica (los bytes de cada
foto). Datos sintéticos; ningún acceso a G:, OFICINA ni CASA.
"""
from __future__ import annotations

import csv
import hashlib
import json
import uuid

import pytest

import atlas_core.mobile as mobile
from atlas_core import desktop_operacion
from atlas_core.evidencia_documental import leer_registro_relecturas, resolver_ruta_evidencia
from atlas_core.gestor_viajes import agrupar_viajes
from atlas_core.mobile import RepositorioEnviosMobile, procesar_envio_mobile
from atlas_core.procesamiento_masivo import COLUMNAS, procesar_carpeta
from atlas_core.reproceso_evidencia import (
    comparar_evidencias, huellas_evidencia_conocidas, motivo_contradiccion, valor_confiable,
)

GUIA, TRANSPORTE = "493749", "0000376612"
ENVIO = "29179d42-bdea-47f6-b0c6-01c5c08e5968"
ARCHIVO_MOBILE = f"mobile/{ENVIO}/original.jpg"

VIGENTE = {
    "numero_guia": GUIA, "numero_transporte": TRANSPORTE, "fecha": "15-12-2026",
    "chofer": "RODRIGO NAHUELÑIR", "rut_chofer": "", "cliente": "EBEMA SA", "rut_cliente": "83.585.400-0",
    "obra_destino": "EBEMA SA", "despachar_a_crudo": "GALVARINO 8501 QUILICURA",
    "patente_tracto": "SB6486", "patente_rampla": "JF42B8", "peso_kg": "No encontrado",
    "descripcion_material": "ROLLO HORMIGON 12MM A630-420H (N)", "tipo_carga": "ROLLOS",
    "motivos_revision_documento": "PATENTE_SIN_HOMOLOGAR", "indicador_revision": "REVISAR",
    "estado_documental": "REQUIERE_REVISION", "estado_procesamiento": "OK",
}
EXTRACCIONES = {
    b"foto-mobile": dict(VIGENTE),
    # Foto mejor: patente y peso legibles; el chofer sale sin tilde (misma lectura).
    b"foto-desktop-mejor": {**VIGENTE, "patente_rampla": "JF4288", "peso_kg": "9540", "chofer": "RODRIGO NAHUELNIR",
                            "motivos_revision_documento": "", "indicador_revision": "OK", "estado_documental": "OK"},
    # Dos valores confiables distintos para el chofer: contradicción real.
    b"foto-contradice": {**VIGENTE, "chofer": "JUAN PEREZ SOTO"},
    b"foto-contradice-transporte": {**VIGENTE, "numero_transporte": "0000376999"},
    b"foto-peor": {**VIGENTE, "motivos_revision_documento": "PATENTE_SIN_HOMOLOGAR | DOCUMENTO_DEGRADADO"},
    b"foto-dudosa": {**VIGENTE, "chofer": "JUAN PEREZ",
                     "motivos_revision_documento": "PATENTE_SIN_HOMOLOGAR | CHOFER_SIN_CORROBORAR"},
    b"foto-sin-guia": {**VIGENTE, "numero_guia": "No encontrado"},
    b"foto-guia-nueva": {**VIGENTE, "numero_guia": "499999", "numero_transporte": "0000377000",
                         "motivos_revision_documento": ""},
}


def _sha(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def _fila(**valores):
    fila = {c: "" for c in COLUMNAS}
    fila.update(valores)
    return fila


def _leer(dataset):
    with dataset.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def _escribir(dataset, filas):
    with dataset.open("w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUMNAS, delimiter=";")
        escritor.writeheader()
        escritor.writerows(filas)


def _hermana():
    return _fila(archivo="470000.jpeg", estado_procesamiento="OK", numero_guia="470000",
                 numero_transporte="0000388888", tipo_carga="BARRAS", cliente="OTRO CLIENTE")


class _Procesador:
    def __init__(self):
        self.llamadas: list[bytes] = []

    def __call__(self, ruta):
        contenido = ruta.read_bytes()
        self.llamadas.append(contenido)
        return dict(EXTRACCIONES[contenido])


def _atlas(tmp_path, *, origen="MOBILE"):
    """Guía 493749 ya registrada desde Mobile (caso real) o desde Desktop."""
    raiz = tmp_path / "Atlas"
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    dataset.parent.mkdir(parents=True)
    if origen == "MOBILE":
        archivo = ARCHIVO_MOBILE
        carpeta = raiz / "operacion" / "mobile" / "envios" / ENVIO
        carpeta.mkdir(parents=True)
        (carpeta / "original.jpg").write_bytes(b"foto-mobile")
        (carpeta / "envio.json").write_text(json.dumps({
            "envio_id": ENVIO, "foto_original": "original.jpg", "imagen_sha256": _sha(b"foto-mobile"),
            "archivo_dataset": archivo, "estado": "ASOCIADO"}), encoding="utf-8")
    else:
        archivo = f"{GUIA}.jpeg"
        lote = raiz / "operacion" / "entradas" / "20261215_100000_aaaaaaaa"
        lote.mkdir(parents=True)
        (lote / archivo).write_bytes(b"foto-mobile")
        manifiestos = dataset.parent / "manifiestos_ingesta"
        manifiestos.mkdir()
        (manifiestos / f"{lote.name}.json").write_text(json.dumps({"schema_version": 1, "lote": lote.name, "seleccion": [
            {"nombre_archivo": archivo, "sha256": _sha(b"foto-mobile")}]}), encoding="utf-8")
    vigente = _fila(**VIGENTE, archivo=archivo, fecha_ingesta_utc="2026-12-15T19:33:05+00:00")
    _escribir(dataset, [_hermana(), vigente])
    return raiz, dataset, archivo


def _arrastrar(raiz, dataset, lote, nombre, contenido, procesador, **kwargs):
    carpeta = raiz / "operacion" / "entradas" / lote
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / nombre).write_bytes(contenido)
    return procesar_carpeta(carpeta, dataset, procesador=procesador, orquestador_ia=object(), **kwargs)


def _vigente(dataset, archivo):
    [fila] = [f for f in _leer(dataset) if f["archivo"] == archivo]
    return fila


# ------------------------------------------------------------ política por campo


def test_comparacion_por_campo_distingue_correccion_contradiccion_y_equivalencia():
    vigente = _fila(**VIGENTE, fecha_ingesta_utc="2026-12-15T19:33:05+00:00")
    mejor = comparar_evidencias(vigente, EXTRACCIONES[b"foto-desktop-mejor"])
    assert mejor.contradicciones == {} and mejor.no_concluyentes == {}
    assert mejor.corregibles == {"patente_rampla": ["JF42B8", "JF4288"], "peso_kg": ["No encontrado", "9540"]}
    assert mejor.conservar == {"chofer": "RODRIGO NAHUELÑIR"}
    contradice = comparar_evidencias(vigente, EXTRACCIONES[b"foto-contradice"])
    assert contradice.contradicciones == {"chofer": ["RODRIGO NAHUELÑIR", "JUAN PEREZ SOTO"]}
    # Un campo fijado por una persona nunca se contrasta.
    assert comparar_evidencias(vigente, EXTRACCIONES[b"foto-contradice"],
                               campos_con_decision_humana={"chofer"}).contradicciones == {}
    # Fecha posterior a la recepción o documento degradado: no es un valor confiable.
    assert not valor_confiable({**vigente, "fecha": "16-09-2028"}, "fecha")
    assert not valor_confiable({**vigente, "motivos_revision_documento": "DOCUMENTO_DEGRADADO"}, "chofer")
    assert valor_confiable(vigente, "chofer")


# ------------------------------------------------------------ Desktop sobre guía nacida en Mobile


@pytest.mark.parametrize("nombre", ["IMG_2033.jpg", f"{GUIA}.jpg"])
def test_desktop_foto_mejor_de_guia_registrada_en_mobile_corrige_sin_duplicar(tmp_path, nombre):
    raiz, dataset, archivo = _atlas(tmp_path)
    antes = _leer(dataset)
    viajes_antes, _ = agrupar_viajes(antes)
    procesador = _Procesador()

    resumen = _arrastrar(raiz, dataset, "20261216_090000_bbbbbbbb", nombre, b"foto-desktop-mejor", procesador)

    filas = _leer(dataset)
    assert [f["archivo"] for f in filas] == ["470000.jpeg", archivo]  # sin fila ni guía nueva
    assert filas[0] == antes[0]
    fila = filas[1]
    assert (fila["patente_rampla"], fila["peso_kg"]) == ("JF4288", "9540")  # errores OCR corregidos
    assert fila["chofer"] == "RODRIGO NAHUELÑIR"  # variante OCR equivalente: no degrada
    assert fila["motivos_revision_documento"] == ""
    assert fila["fecha_ingesta_utc"] == "2026-12-15T19:33:05+00:00"
    viajes, _ = agrupar_viajes(filas)
    assert len(viajes) == len(viajes_antes)  # ni transporte ni viaje duplicados
    assert procesador.llamadas == [b"foto-desktop-mejor"]
    assert resumen["archivos_procesados_ahora"] == [archivo]
    [relectura] = resumen["relecturas"]
    assert (relectura["archivo"], relectura["resultado"]) == (archivo, "PROMOVIDA")
    assert relectura["evidencia_foto"]["nombre"] == nombre
    assert sorted(relectura["cambios"]) == ["patente_rampla", "peso_kg"]
    # Originales conservados; la evidencia vigente pasa a ser la foto Desktop.
    documento = leer_registro_relecturas(raiz)["documentos"][archivo]
    assert documento["vigente"]["ruta_relativa"] == f"operacion/entradas/20261216_090000_bbbbbbbb/{nombre}"
    assert resolver_ruta_evidencia(raiz, archivo).ruta.read_bytes() == b"foto-desktop-mejor"
    assert (raiz / "operacion" / "mobile" / "envios" / ENVIO / "original.jpg").read_bytes() == b"foto-mobile"
    assert documento["historial"][0]["anterior"]["sha256"] == _sha(b"foto-mobile")


def test_foto_identica_no_pasa_por_ocr_ni_cambia_nada(tmp_path):
    raiz, dataset, archivo = _atlas(tmp_path)
    antes = dataset.read_bytes()
    procesador = _Procesador()

    resumen = _arrastrar(raiz, dataset, "20261216_090000_bbbbbbbb", f"{GUIA}.jpg", b"foto-mobile", procesador)

    assert procesador.llamadas == []
    assert resumen["fotos_identicas"] == [
        {"archivo": f"{GUIA}.jpg", "archivo_canonico": archivo, "sha256": _sha(b"foto-mobile")}]
    assert resumen["omitidos"] == 1 and resumen["procesados"] == 0
    assert dataset.read_bytes() == antes
    assert not (raiz / "operacion" / "relecturas_documentales.json").exists()


def test_foto_ya_evaluada_no_se_reprocesa_en_otro_lote(tmp_path):
    raiz, dataset, _ = _atlas(tmp_path)
    procesador = _Procesador()
    _arrastrar(raiz, dataset, "20261216_090000_bbbbbbbb", "IMG_2033.jpg", b"foto-desktop-mejor", procesador)
    _arrastrar(raiz, dataset, "20261216_090100_cccccccc", "IMG_2034.jpg", b"foto-contradice", procesador)
    tras = dataset.read_bytes()

    for lote, nombre, contenido in (("20261216_100000_dddddddd", "copia.jpg", b"foto-desktop-mejor"),
                                    ("20261216_100100_eeeeeeee", f"{GUIA}.jpg", b"foto-contradice")):
        resumen = _arrastrar(raiz, dataset, lote, nombre, contenido, procesador)
        assert resumen["relecturas"] == [] and len(resumen["fotos_identicas"]) == 1
    assert procesador.llamadas == [b"foto-desktop-mejor", b"foto-contradice"]
    assert dataset.read_bytes() == tras


def test_contradiccion_va_a_revision_sin_cambiar_valores(tmp_path):
    raiz, dataset, archivo = _atlas(tmp_path)
    antes = _vigente(dataset, archivo)

    resumen = _arrastrar(raiz, dataset, "20261216_090000_bbbbbbbb", "IMG_2033.jpg", b"foto-contradice", _Procesador())

    fila = _vigente(dataset, archivo)
    assert {c: fila[c] for c in VIGENTE if c not in {"motivos_revision_documento"}} == \
        {c: antes[c] for c in VIGENTE if c not in {"motivos_revision_documento"}}
    assert fila["motivos_revision_documento"] == "CHOFER_EVIDENCIA_CONTRADICTORIA | PATENTE_SIN_HOMOLOGAR"
    assert (fila["indicador_revision"], fila["estado_documental"]) == ("REVISAR", "REQUIERE_REVISION")
    assert len(_leer(dataset)) == 2
    assert resumen["archivos_procesados_ahora"] == []  # nunca a la IA operacional
    assert resumen["archivos_con_contradiccion"] == [archivo]  # su viaje se reconcilia y se publica
    [relectura] = resumen["relecturas"]
    assert relectura["resultado"] == "RECHAZADA" and relectura["motivo"] == "CONTRADICCION:chofer"
    assert relectura["contradicciones"] == {"chofer": ["RODRIGO NAHUELÑIR", "JUAN PEREZ SOTO"]}
    documento = leer_registro_relecturas(raiz)["documentos"][archivo]
    assert documento["vigente"] is None
    assert resolver_ruta_evidencia(raiz, archivo).ruta.read_bytes() == b"foto-mobile"
    assert (raiz / "operacion" / "entradas" / "20261216_090000_bbbbbbbb" / "IMG_2033.jpg").is_file()


def test_contradiccion_de_transporte_no_crea_otro_viaje(tmp_path):
    raiz, dataset, archivo = _atlas(tmp_path)
    resumen = _arrastrar(raiz, dataset, "20261216_090000_bbbbbbbb", f"{GUIA}.jpg",
                         b"foto-contradice-transporte", _Procesador())
    fila = _vigente(dataset, archivo)
    assert fila["numero_transporte"] == TRANSPORTE and len(_leer(dataset)) == 2
    assert motivo_contradiccion("numero_transporte") in fila["motivos_revision_documento"]
    assert resumen["relecturas"][0]["contradicciones"] == {"numero_transporte": [TRANSPORTE, "0000376999"]}


def test_confirmaciones_humanas_se_preservan(tmp_path):
    raiz, dataset, archivo = _atlas(tmp_path)
    (dataset.parent / "decisiones_aplicadas.json").write_text(json.dumps({"aplicaciones": [
        {"documento": {"archivo": archivo, "numero_guia": GUIA}, "campo": "chofer", "actor": "JAVIER"},
        {"documento": {"archivo": archivo, "numero_guia": GUIA}, "campo": "patente_rampla", "actor": "JAVIER"},
    ]}), encoding="utf-8")

    contradice = _arrastrar(raiz, dataset, "20261216_090000_bbbbbbbb", "a.jpg", b"foto-contradice", _Procesador())
    fila = _vigente(dataset, archivo)
    assert fila["chofer"] == "RODRIGO NAHUELÑIR"
    assert "EVIDENCIA_CONTRADICTORIA" not in fila["motivos_revision_documento"]  # lo confirmado no se discute
    assert contradice["relecturas"][0]["motivo"] == "SIN_MEJORA"

    _arrastrar(raiz, dataset, "20261216_090100_cccccccc", "b.jpg", b"foto-desktop-mejor", _Procesador())
    fila = _vigente(dataset, archivo)
    assert fila["patente_rampla"] == "JF42B8"  # el ledger gana
    assert fila["peso_kg"] == "9540"  # lo faltante sí se recupera


@pytest.mark.parametrize("contenido, nombre, motivo", [
    (b"foto-peor", "IMG_1.jpg", "EVIDENCIA_PEOR:DOCUMENTO_DEGRADADO"),
    (b"foto-dudosa", "IMG_2.jpg", "EVIDENCIA_NO_CONCLUYENTE:chofer"),
    # Sin guía legible: el nombre <guía>.jpg indica el documento; nunca una fila nueva.
    (b"foto-sin-guia", f"{GUIA}.jpg", "NO_IDENTIFICABLE"),
])
def test_evidencia_peor_o_no_concluyente_no_degrada(tmp_path, contenido, nombre, motivo):
    raiz, dataset, archivo = _atlas(tmp_path)
    antes = dataset.read_bytes()
    resumen = _arrastrar(raiz, dataset, "20261216_090000_bbbbbbbb", nombre, contenido, _Procesador())
    assert dataset.read_bytes() == antes
    [relectura] = resumen["relecturas"]
    assert (relectura["archivo"], relectura["resultado"], relectura["motivo"]) == (archivo, "RECHAZADA", motivo)
    assert resumen["archivos_procesados_ahora"] == []


def test_guia_leida_distinta_del_nombre_no_se_asigna(tmp_path):
    raiz, dataset, _ = _atlas(tmp_path)
    antes = dataset.read_bytes()
    resumen = _arrastrar(raiz, dataset, "20261216_090000_bbbbbbbb", "470000.jpg", b"foto-desktop-mejor", _Procesador())
    assert dataset.read_bytes() == antes
    assert resumen["evidencias_sin_identidad"][0]["motivo"] == "GUIA_LEIDA_DISTINTA_DEL_NOMBRE"


def test_guia_nueva_sigue_creando_su_fila(tmp_path):
    raiz, dataset, _ = _atlas(tmp_path)
    resumen = _arrastrar(raiz, dataset, "20261216_090000_bbbbbbbb", "IMG_9.jpg", b"foto-guia-nueva", _Procesador())
    assert [f["numero_guia"] for f in _leer(dataset)] == ["470000", GUIA, "499999"]
    assert resumen["relecturas"] == []


def test_reprocesos_del_lote_para_desktop(tmp_path):
    raiz, dataset, archivo = _atlas(tmp_path)
    _arrastrar(raiz, dataset, "20261216_090000_bbbbbbbb", "IMG_2033.jpg", b"foto-contradice", _Procesador())
    [reproceso] = desktop_operacion._reprocesos_del_lote(raiz, "20261216_090000_bbbbbbbb")
    assert (reproceso["archivo"], reproceso["documento"], reproceso["resultado"]) == ("IMG_2033.jpg", archivo, "RECHAZADA")
    assert reproceso["contradicciones"] == {"chofer": ["RODRIGO NAHUELÑIR", "JUAN PEREZ SOTO"]}


# ------------------------------------------------------------ compuerta de ingreso Desktop


class _CliLlamado(Exception):
    pass


def _ingresar(monkeypatch, raiz, ruta):
    monkeypatch.setattr("atlas_core.fuente_catalogos.validar_fuente_catalogos", lambda _c: None)

    def cli(_argumentos):
        raise _CliLlamado()

    monkeypatch.setattr(desktop_operacion, "_cli", cli)
    return desktop_operacion.ingresar(raiz, [ruta], lambda: None)


def test_ingresar_desktop_omite_solo_bytes_ya_evaluados(tmp_path, monkeypatch):
    raiz, _, archivo = _atlas(tmp_path)
    origen = tmp_path / "seleccion"
    origen.mkdir()
    identica = origen / f"{GUIA}.jpg"
    identica.write_bytes(b"foto-mobile")

    resultado = _ingresar(monkeypatch, raiz, identica)
    assert resultado["cantidad"] == 0
    [existente] = resultado["existentes"]
    assert (existente["numero_guia"], existente["foto_identica"], existente["archivo_canonico"]) == (GUIA, True, archivo)


def test_ingresar_desktop_procesa_otra_foto_de_guia_registrada(tmp_path, monkeypatch):
    raiz, _, _ = _atlas(tmp_path)
    origen = tmp_path / "seleccion"
    origen.mkdir()
    distinta = origen / f"{GUIA}.jpg"
    distinta.write_bytes(b"foto-desktop-mejor")

    with pytest.raises(_CliLlamado):  # pasa al procesamiento en vez de «ya registrada»
        _ingresar(monkeypatch, raiz, distinta)
    copiadas = list((raiz / "operacion" / "entradas").glob(f"*/{GUIA}.jpg"))
    assert [c.read_bytes() for c in copiadas] == [b"foto-desktop-mejor"]


# ------------------------------------------------------------ Mobile sobre guía nacida en Desktop


def _envio(raiz, contenido):
    repo = RepositorioEnviosMobile(raiz)
    envio_id = str(uuid.uuid4())
    repo.recibir(envio_id=envio_id, imagen=contenido, mime="image/jpeg", metadata={"chofer_id": "chofer-prueba-javier", "planta_origen_informada": "AZA_COLINA"})
    return repo, envio_id


def _procesar_mobile(monkeypatch, repo, envio_id, dataset, *, ocr=True):
    def procesar(imagen, **_kw):
        if not ocr:
            raise AssertionError("una foto idéntica no debe pasar por OCR")
        return dict(EXTRACCIONES[imagen.read_bytes()])

    monkeypatch.setattr(mobile, "crear_proveedor_ocr", lambda: object())
    monkeypatch.setattr(mobile, "procesar_archivo", procesar)
    return procesar_envio_mobile(repo, envio_id, dataset=dataset, carpeta_catalogos=None)


def test_mobile_foto_mejor_de_guia_registrada_en_desktop(tmp_path, monkeypatch):
    raiz, dataset, archivo = _atlas(tmp_path, origen="DESKTOP")
    repo, envio_id = _envio(raiz, b"foto-desktop-mejor")

    registro = _procesar_mobile(monkeypatch, repo, envio_id, dataset)

    filas = _leer(dataset)
    assert [f["archivo"] for f in filas] == ["470000.jpeg", archivo]
    assert (filas[1]["patente_rampla"], filas[1]["peso_kg"], filas[1]["chofer"]) == ("JF4288", "9540", "RODRIGO NAHUELÑIR")
    assert registro["relectura_documento"]["promovida"] is True and registro["archivo_dataset"] == ""
    vigente = leer_registro_relecturas(raiz)["documentos"][archivo]["vigente"]
    assert vigente["ruta_relativa"] == f"operacion/mobile/envios/{envio_id}/original.jpg"
    assert resolver_ruta_evidencia(raiz, archivo).ruta.read_bytes() == b"foto-desktop-mejor"
    assert (raiz / "operacion" / "entradas" / "20261215_100000_aaaaaaaa" / archivo).read_bytes() == b"foto-mobile"


def test_mobile_contradiccion_va_a_revision(tmp_path, monkeypatch):
    raiz, dataset, archivo = _atlas(tmp_path, origen="DESKTOP")
    repo, envio_id = _envio(raiz, b"foto-contradice")

    registro = _procesar_mobile(monkeypatch, repo, envio_id, dataset)

    fila = _vigente(dataset, archivo)
    assert fila["chofer"] == "RODRIGO NAHUELÑIR" and len(_leer(dataset)) == 2
    assert "CHOFER_EVIDENCIA_CONTRADICTORIA" in fila["motivos_revision_documento"]
    assert registro["relectura_documento"]["requiere_revision"] is True
    assert registro["relectura_documento"]["contradicciones"] == {"chofer": ["RODRIGO NAHUELÑIR", "JUAN PEREZ SOTO"]}


def test_mobile_foto_identica_a_la_de_desktop_no_pasa_por_ocr(tmp_path, monkeypatch):
    raiz, dataset, archivo = _atlas(tmp_path, origen="DESKTOP")
    antes = dataset.read_bytes()
    repo, envio_id = _envio(raiz, b"foto-mobile")

    registro = _procesar_mobile(monkeypatch, repo, envio_id, dataset, ocr=False)

    assert registro["estado"] != "ERROR", registro.get("error")
    assert registro["relectura_documento"]["motivo"] == "FOTO_IDENTICA"
    assert registro["relectura_documento"]["archivo_canonico"] == archivo
    assert registro["resultado_asociacion"]["documento_ya_existe"] is True
    assert dataset.read_bytes() == antes


def test_mobile_reenvio_identico_de_guia_mobile_no_pasa_por_ocr(tmp_path, monkeypatch):
    raiz, dataset, archivo = _atlas(tmp_path)
    antes = dataset.read_bytes()
    repo, envio_id = _envio(raiz, b"foto-mobile")
    registro = _procesar_mobile(monkeypatch, repo, envio_id, dataset, ocr=False)
    assert registro["relectura_documento"]["motivo"] == "FOTO_IDENTICA"
    assert dataset.read_bytes() == antes
    # La huella del envío propio nunca se toma como evidencia de otro documento.
    assert huellas_evidencia_conocidas(raiz, version_reglas=3, excluir_archivo=archivo) == {}


def test_ingresos_cruzados_mobile_desktop_mobile(tmp_path, monkeypatch):
    """Mobile crea la guía, Desktop la corrige con otra foto y un reenvío
    Mobile posterior que contradice lo corregido va a Revisión: una sola
    fila en todo momento."""
    raiz, dataset, archivo = _atlas(tmp_path)
    _arrastrar(raiz, dataset, "20261216_090000_bbbbbbbb", "IMG_2033.jpg", b"foto-desktop-mejor", _Procesador())
    repo, envio_id = _envio(raiz, b"foto-contradice")
    registro = _procesar_mobile(monkeypatch, repo, envio_id, dataset)
    filas = [f for f in _leer(dataset) if f["numero_guia"] == GUIA]
    assert len(filas) == 1 and filas[0]["archivo"] == archivo
    assert (filas[0]["patente_rampla"], filas[0]["peso_kg"]) == ("JF4288", "9540")
    assert "CHOFER_EVIDENCIA_CONTRADICTORIA" in filas[0]["motivos_revision_documento"]
    assert registro["relectura_documento"]["requiere_revision"] is True
    historial = leer_registro_relecturas(raiz)["documentos"][archivo]["historial"]
    assert [h["resultado"] for h in historial] == ["PROMOVIDA", "RECHAZADA"]


# ------------------------------------------------------------ cierre en Revisión (B1)

from atlas_core.acciones_operacionales import CapaAccionesOperacionales, TIPO_LEDGER_CORRECCION  # noqa: E402
from tests.test_acciones_operacionales import RUT_ACTIVO, entorno  # noqa: E402,F401 -- fixture compartida


def _marcar_contradiccion(entorno, campo, **valores):
    filas = _leer(entorno["dataset"])
    for fila in filas:
        if fila["numero_guia"] == "500001":
            fila.update(valores, motivos_revision_documento=motivo_contradiccion(campo), indicador_revision="REVISAR",
                        estado_documental="REQUIERE_REVISION", estado_operacional="REQUIERE_REVISION")
    _escribir(entorno["dataset"], filas)


def _fila_b1(entorno):
    return next(f for f in _leer(entorno["dataset"]) if f["numero_guia"] == "500001")


def _ledger_b1(entorno):
    return json.loads((entorno["actual"] / "decisiones_aplicadas.json").read_text(encoding="utf-8"))["aplicaciones"]


def test_b1_confirma_la_identidad_vigente_y_cierra_la_contradiccion(entorno):
    capa = CapaAccionesOperacionales(entorno["raiz"])
    parametros = {"numero_guia": "500001", "chofer": "LUIS REYES", "rut_chofer": RUT_ACTIVO}
    canonico = capa.previsualizar("DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER", parametros, actor="B1", origen="B1")
    _marcar_contradiccion(entorno, "chofer", rut_chofer=canonico["valor_propuesto"]["rut_chofer"])
    antes = _fila_b1(entorno)

    p = capa.previsualizar("DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER", parametros, actor="B1", origen="B1")
    assert p["estado"] == "PREVIEW", p
    r = capa.ejecutar(p["token"], actor="B1", origen="B1", confirmado_por="JAVIER")
    assert r["estado"] == "APLICADA", r
    fila = _fila_b1(entorno)
    assert (fila["chofer"], fila["rut_chofer"]) == (antes["chofer"], antes["rut_chofer"])  # valores intactos
    assert "EVIDENCIA_CONTRADICTORIA" not in fila["motivos_revision_documento"]
    proteccion = {a["campo"]: a for a in _ledger_b1(entorno) if a["tipo"] == TIPO_LEDGER_CORRECCION}
    assert (proteccion["chofer"]["valor_corregido"], proteccion["chofer"]["confirmado_por"]) == ("LUIS REYES", "JAVIER")
    assert proteccion["rut_chofer"]["motivo"] == "CONFIRMA_VALOR_ANTE_EVIDENCIA_CONTRADICTORIA"
    # Cerrada la contradicción, repetirlo ya no es un cambio.
    otra = capa.previsualizar("DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER", parametros, actor="B1", origen="B1")
    assert otra["estado"] != "PREVIEW", otra


def test_b1_corrige_la_identidad_y_cierra_la_contradiccion_de_ambos_campos(entorno):
    _marcar_contradiccion(entorno, "chofer", rut_chofer="12.345.678-5")
    capa = CapaAccionesOperacionales(entorno["raiz"])
    p = capa.previsualizar("DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER",
                           {"numero_guia": "500001", "chofer": "LUIS REYES", "rut_chofer": RUT_ACTIVO},
                           actor="B1", origen="B1")
    assert p["estado"] == "PREVIEW", p
    assert capa.ejecutar(p["token"], actor="B1", origen="B1", confirmado_por="JAVIER")["estado"] == "APLICADA"
    assert "EVIDENCIA_CONTRADICTORIA" not in _fila_b1(entorno)["motivos_revision_documento"]


def test_b1_corrige_el_campo_y_cierra_la_contradiccion(entorno):
    _marcar_contradiccion(entorno, "peso_kg", peso_kg="9540")
    capa = CapaAccionesOperacionales(entorno["raiz"])
    p = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": "500001", "campo": "peso_kg", "valor": "9450"},
                           actor="B1", origen="B1")
    assert p["estado"] == "PREVIEW", p
    assert capa.ejecutar(p["token"], actor="B1", origen="B1", confirmado_por="JAVIER")["estado"] == "APLICADA"
    fila = _fila_b1(entorno)
    assert fila["peso_kg"] == "9450"
    assert "EVIDENCIA_CONTRADICTORIA" not in fila["motivos_revision_documento"]
