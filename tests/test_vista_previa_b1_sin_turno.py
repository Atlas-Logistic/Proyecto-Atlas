"""P0 07/12: vistas previas B1 sin turno sobre el estado confirmado.

Sólo fixtures sintéticas (sin token ni red): la propuesta se calcula en una
mesa desechable, se guarda por empresa/usuario/sesión fuera de la raíz y se
confirma únicamente con turno, revalidando contra los datos vigentes."""
from __future__ import annotations

import csv
import hashlib
import json
import os

import pytest

import b1_operador_cli
from atlas_core import vista_previa_b1 as vp
from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from atlas_core.b1_operador import OperadorB1
from atlas_core.procesamiento_masivo import COLUMNAS
from tests.test_acciones_operacionales import entorno  # noqa: F401 -- fixture compartida

ACTOR = "JAVIER_DESKTOP"
SESION = "s-0001"
PESO = "En la guía 500001 el peso correcto es 12.450 kg"
ADICIONAL = "Agrega un adicional de $15.000 por espera a las guías 500001 y 500002"


class Escritor:
    vigente = True

    def adquirir(self):
        return True

    def cerrar(self):
        pass


def _huellas(raiz):
    return {p.relative_to(raiz).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(raiz.rglob("*")) if p.is_file()}


def _filas(dataset):
    with dataset.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def _escribir(dataset, filas):
    with dataset.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS, delimiter=";")
        w.writeheader()
        w.writerows(filas)


@pytest.fixture
def mundo(entorno, tmp_path, monkeypatch):
    """Raíz sintética con marca confirmada local (lo que deja la custodia)."""
    local = tmp_path / "local"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    for clave in list(os.environ):
        if "TOKEN" in clave or clave.startswith("ATLAS_CLOUD") or clave in ("ATLAS_DATA_DIR", "ATLAS_CATALOGOS_DIR"):
            monkeypatch.delenv(clave)
    raiz = entorno["raiz"]
    dataset = entorno["dataset"]
    (entorno["actual"] / "estado_operacion.json").write_text(json.dumps({"schema_version": 1}), encoding="utf-8")

    def confirmar(version=[0]):
        version[0] += 1
        carpeta = local / "Atlas" / "cache" / "estado_confirmado"
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / "manifiesto.json").write_text(json.dumps({"version": version[0], "archivos": _huellas(raiz)}))
        return version[0]

    confirmar()
    entorno.update(local=local, confirmar=confirmar, dataset=dataset)
    return entorno


def _operador(raiz, usuario=ACTOR):
    return OperadorB1(raiz, usuario=usuario, capa=CapaAccionesOperacionales(raiz, fabrica_escritor=lambda: Escritor()))


def _confirmar_con_turno(raiz, texto="sí", *, conversacion="c", sesion=SESION, usuario=ACTOR):
    """Lo que hace b1_operador_cli con turno y --sesion."""
    operador = _operador(raiz, usuario)
    propia = vp.importar_propuesta(operador, conversacion, texto, sesion=sesion)
    if propia is not None and propia.get("obsoleta"):
        return vp.rechazo_obsoleta(propia["obsoleta"])
    respuesta = operador.atender(conversacion, texto)
    if propia is not None:
        respuesta = vp.cerrar_importada(operador, conversacion, propia, respuesta, sesion=sesion)
    return respuesta


def _previa(mundo, texto, conversacion="c", **k):
    return vp.previsualizar(mundo["raiz"], conversacion, texto, actor=k.get("actor", ACTOR), sesion=k.get("sesion", SESION))


def test_vista_previa_individual_sin_turno_no_toca_la_raiz(mundo):
    antes = _huellas(mundo["raiz"])
    r = _previa(mundo, PESO)
    assert r["estado"] == "PREVIEW_PENDIENTE", r
    assert r["vista_previa"]["origen"] == "SIN_TURNO" and r["vista_previa"]["version"] == 1
    assert _huellas(mundo["raiz"]) == antes
    propia = vp.leer_propuesta(mundo["raiz"], ACTOR, SESION, "c")
    assert propia and propia["previews"] and propia["version_confirmada"] == 1
    assert vp.ruta_propuesta(mundo["raiz"], ACTOR, SESION, "c").is_relative_to(mundo["local"])
    assert not list((vp.carpeta_almacen(mundo["raiz"]) / "_mesas").iterdir())  # mesa desechada


def test_vista_previa_multiple_sin_turno(mundo):
    antes = _huellas(mundo["raiz"])
    r = _previa(mundo, ADICIONAL)
    assert r["estado"] == "PREVIEW_PENDIENTE", r
    assert "500001" in json.dumps(r) and "500002" in json.dumps(r)
    assert _huellas(mundo["raiz"]) == antes
    assert vp.leer_propuesta(mundo["raiz"], ACTOR, SESION, "c")["previews"]


def test_propuesta_aislada_por_usuario_sesion_y_empresa(mundo):
    _previa(mundo, PESO)
    raiz = mundo["raiz"]
    assert vp.leer_propuesta(raiz, "OTRO_USUARIO", SESION, "c") is None
    assert vp.leer_propuesta(raiz, ACTOR, "s-otra", "c") is None
    ruta = vp.ruta_propuesta(raiz, ACTOR, SESION, "c")
    assert ACTOR not in str(ruta)  # el usuario no forma rutas
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    ruta.write_text(json.dumps({**datos, "empresa_id": "otra-empresa"}), encoding="utf-8")
    assert vp.leer_propuesta(raiz, ACTOR, SESION, "c") is None
    with pytest.raises(ValueError):
        vp.ruta_propuesta(raiz, ACTOR, "../x", "c")


def test_otra_sesion_no_puede_confirmar(mundo):
    _previa(mundo, PESO)
    antes = _huellas(mundo["raiz"])
    r = _confirmar_con_turno(mundo["raiz"], sesion="s-otra")
    assert r["estado"] == "SIN_PREVIEW_PENDIENTE", r
    rel = mundo["dataset"].relative_to(mundo["raiz"]).as_posix()
    assert _huellas(mundo["raiz"])[rel] == antes[rel]
    r = _confirmar_con_turno(mundo["raiz"], usuario="OTRO_USUARIO")
    assert r["estado"] == "SIN_PREVIEW_PENDIENTE", r
    assert vp.leer_propuesta(mundo["raiz"], ACTOR, SESION, "c")  # sigue siendo sólo del dueño


def test_cancelar_sin_turno_descarta_sin_tocar_nada(mundo):
    _previa(mundo, PESO)
    antes = _huellas(mundo["raiz"])
    r = _previa(mundo, "no")
    assert r["estado"] == "CANCELADA" and r["vista_previa"]["origen"] == "SIN_TURNO"
    assert vp.leer_propuesta(mundo["raiz"], ACTOR, SESION, "c") is None
    assert _huellas(mundo["raiz"]) == antes
    # Sin propuesta propia la cancelación va al canal con turno (puede haber un pendiente antiguo).
    assert _previa(mundo, "no")["estado"] == "REQUIERE_TURNO"


def test_confirmacion_requiere_turno_y_aplica(mundo):
    _previa(mundo, PESO)
    assert _previa(mundo, "sí") == {"estado": "REQUIERE_TURNO", "motivo": "CONFIRMACION"}
    r = _confirmar_con_turno(mundo["raiz"])
    assert r["estado"] == "EJECUTADA", json.dumps(r, ensure_ascii=True, default=str)[:3000]
    fila = next(f for f in _filas(mundo["dataset"]) if f["numero_guia"] == "500001")
    assert float(fila["peso_kg"]) == 12450
    assert vp.leer_propuesta(mundo["raiz"], ACTOR, SESION, "c") is None  # consumida


def test_confirmacion_multiple_aplica(mundo):
    _previa(mundo, ADICIONAL)
    r = _confirmar_con_turno(mundo["raiz"])
    assert r["estado"] == "EJECUTADA", json.dumps(r, ensure_ascii=True, default=str)[:3000]


def test_datos_cambiados_rechazan_la_propuesta_obsoleta(mundo):
    _previa(mundo, PESO)
    filas = _filas(mundo["dataset"])
    for f in filas:
        if f["numero_guia"] == "500001":
            f["peso_kg"] = "9999"  # otra corrección llegó antes de confirmar
    _escribir(mundo["dataset"], filas)
    antes = _huellas(mundo["raiz"])
    r = _confirmar_con_turno(mundo["raiz"])
    assert r["estado"] == "PREVIEW_OBSOLETO" and r["ejecutado"] is False, r
    assert "nueva vista previa" in r["mensaje"]
    assert next(f for f in _filas(mundo["dataset"]) if f["numero_guia"] == "500001")["peso_kg"] == "9999"
    # Revalidada bajo turno sin escribir: la raíz queda byte a byte igual (nada que publicar).
    assert _huellas(mundo["raiz"]) == antes
    assert vp.leer_propuesta(mundo["raiz"], ACTOR, SESION, "c") is None
    # No queda nada pendiente para confirmar a ciegas.
    assert _confirmar_con_turno(mundo["raiz"])["estado"] == "SIN_PREVIEW_PENDIENTE"


def test_propuesta_expirada_se_rechaza_sin_escribir(mundo):
    _previa(mundo, PESO)
    ruta = vp.ruta_propuesta(mundo["raiz"], ACTOR, SESION, "c")
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    for preview in datos["previews"].values():
        preview["expira_en"] = "2000-01-01T00:00:00+00:00"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    antes = _huellas(mundo["raiz"])
    r = _confirmar_con_turno(mundo["raiz"])
    assert r["estado"] == "PREVIEW_OBSOLETO" and "expiró" in r["mensaje"], r
    assert _huellas(mundo["raiz"]) == antes


def test_instruccion_nueva_con_turno_reemplaza_la_propuesta(mundo):
    _previa(mundo, PESO)
    _confirmar_con_turno(mundo["raiz"], "En la guía 500002 el peso correcto es 9.000 kg")
    assert vp.leer_propuesta(mundo["raiz"], ACTOR, SESION, "c") is None


def test_vista_previa_no_lee_la_raiz_viva(mundo, monkeypatch):
    raiz = mundo["raiz"]
    original = OperadorB1.atender

    def atender(self, conversacion, texto):
        (raiz / "operacion" / "actual" / "analisis_completo_guias.csv").read_bytes()
        return original(self, conversacion, texto)
    monkeypatch.setattr(OperadorB1, "atender", atender)
    r = _previa(mundo, PESO)
    assert r["estado"] == "REQUIERE_TURNO"
    assert vp.leer_propuesta(raiz, ACTOR, SESION, "c") is None


def test_sin_estado_confirmado_el_cli_deriva_al_turno(mundo, capsys):
    (mundo["local"] / "Atlas" / "cache" / "estado_confirmado" / "manifiesto.json").unlink()
    assert b1_operador_cli.main(["--raiz-atlas", str(mundo["raiz"]), "--conversacion", "c", "--texto", PESO,
                                 "--usuario", ACTOR, "--sesion", SESION, "--vista-previa-confirmada"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["estado"] == "REQUIERE_TURNO" and r["motivo"] == "ESTADO_NO_VERIFICADO"


def test_canal_desktop_vista_previa_sin_lease(mundo):
    from atlas_core import desktop_operacion
    antes = _huellas(mundo["raiz"])
    script = str(desktop_operacion.RAIZ_CODIGO / "b1_operador_cli.py")
    argumentos = [script, "--raiz-atlas", str(mundo["raiz"]), "--conversacion", "c", "--texto", PESO,
                  "--usuario", ACTOR, "--sesion", SESION, "--vista-previa-confirmada"]
    r = desktop_operacion.ejecutar({"accion": "vista_previa", "raiz": str(mundo["raiz"]), "argumentos": argumentos})
    assert r["ok"] and json.loads(r["salida"])["estado"] == "PREVIEW_PENDIENTE", r
    assert _huellas(mundo["raiz"]) == antes
    with pytest.raises(PermissionError):
        desktop_operacion.ejecutar({"accion": "vista_previa", "raiz": str(mundo["raiz"]), "argumentos": argumentos[:-1]})
    with pytest.raises(PermissionError):
        desktop_operacion.ejecutar({"accion": "vista_previa", "raiz": str(mundo["raiz"]),
                                    "argumentos": [str(desktop_operacion.RAIZ_CODIGO / "generar_reporte_viajes.py"),
                                                   "--sesion", "x", "--vista-previa-confirmada"]})


def test_lote_ficha(mundo):
    from atlas_core.edicion_ficha_b1 import codificar_lote
    lote = codificar_lote([{"archivo": "500001.jpeg", "numero_guia": "500001", "campo": "peso_kg", "valor": "12000"},
                           {"archivo": "500002.jpeg", "numero_guia": "500002", "campo": "peso_kg", "valor": "13000"}])
    antes = _huellas(mundo["raiz"])
    r = _previa(mundo, lote)
    assert r["estado"] == "PREVIEW_PENDIENTE", r
    assert _huellas(mundo["raiz"]) == antes
    assert len(vp.leer_propuesta(mundo["raiz"], ACTOR, SESION, "c")["previews"]) == 2
    r = _confirmar_con_turno(mundo["raiz"])
    assert r["estado"] == "EJECUTADA", json.dumps(r, ensure_ascii=True, default=str)[:3000]
    pesos = {f["numero_guia"]: float(f["peso_kg"]) for f in _filas(mundo["dataset"])}
    assert pesos == {"500001": 12000, "500002": 13000}
