"""P0 10/12/2026: lotes de ficha B1 rechazados por la caché de geocodificación
(guía 493307 en OFICINA; viaje 0000375705, guías 493358/493359, en CASA).

Causa: la caché ``cache/geocodificacion/geocodificacion_cache.json`` no se
copiaba a la preparación del lote; una corrección de dirección geocodificaba
en la copia, creaba ahí el archivo y, al publicar, ese archivo «aparecía» ya
existente en la raíz real: «los datos cambiaron mientras se preparaba el
lote», siempre, sin concurrencia alguna.

Sintético: geocodificación, Cloud y escritor simulados; nunca red ni datos
productivos. La geocodificación se simula como en producción: la ruta del
destino corregido escribe la caché bajo ``carpeta_catalogos.parent`` (la
copia del lote mientras se prepara).
"""
from __future__ import annotations

import contextlib
import json
from pathlib import Path

import pytest

from atlas_core import destino_operacional, transaccion_lote
from atlas_core import estado_confirmado as ec
from atlas_core.edicion_ficha_b1 import codificar_lote
from atlas_core.rutas.cache_geocodificacion import RepositorioCacheGeocodificacion
from atlas_core.rutas import cache_geocodificacion
from atlas_core.rutas.modelos import EstadoRuta, ResultadoGeocodificacion
from tests.test_acciones_operacionales import entorno  # noqa: F401
from tests.test_atomicidad_lote_b1 import _Sesion, _foto, _lease, _manifiesto, _registro, _sha, cloud  # noqa: F401
from tests.test_edicion_ficha_b1 import CONV, cambio, filas, ledger  # noqa: F401
from atlas_core.b1_operador import OperadorB1

CACHE = "cache/geocodificacion/geocodificacion_cache.json"
PROVEEDOR = ("openrouteservice", "v2:pais=CL")
# Materiales y direcciones de varias guías en un solo lote (como 0000375705).
LOTE = [("500001", "descripcion_material", "B HORMIGON 8MM 6M A630-420H (N)"),
        ("500002", "descripcion_material", "B HORMIGON 12MM 6M A630-420H (N)"),
        ("500001", "direccion_entrega", "CAMINO A MELIPILLA 1O800"), ("500001", "localidad_entrega", "MAIPU"),
        ("500002", "direccion_entrega", "CAMINO A MELIPILLA 1O800"), ("500002", "localidad_entrega", "MAIPU")]


def _texto():
    return codificar_lote([cambio(g, c, v) for g, c, v in LOTE])


def _resultado(motivo: str) -> ResultadoGeocodificacion:
    return ResultadoGeocodificacion(estado=EstadoRuta.REQUIERE_REVISION, motivo=motivo)


def _claves(raiz: Path) -> dict:
    ruta = raiz / CACHE
    return json.loads(ruta.read_text(encoding="utf-8"))["consultas"] if ruta.is_file() else {}


def _guardar(raiz: Path, direccion: str, motivo: str = "x") -> None:
    RepositorioCacheGeocodificacion(raiz_atlas=raiz).guardar(*PROVEEDOR, direccion, _resultado(motivo))


def _clave(direccion: str) -> str:
    return next(k for k in _claves_de(direccion))


def _claves_de(direccion: str):
    yield cache_geocodificacion._clave(*PROVEEDOR, direccion)


@contextlib.contextmanager
def _otro_proceso():
    """Escritura de OTRO proceso (PULL, otra sesión): la guardia del lote sólo
    rige para el proceso que prepara, así que se la salta como haría aquel."""
    transaccion_lote._hilo.dentro = True
    try:
        yield
    finally:
        transaccion_lote._hilo.dentro = False


@pytest.fixture
def geocodifica(entorno, monkeypatch):  # noqa: F811
    """La ruta del destino corregido geocodifica (y memoriza) como en producción;
    ``durante`` corre dentro de la preparación, tras la primera geocodificación."""
    llamadas = {"raices": [], "durante": None}

    def ruta(fila, direccion, comuna, *, carpeta_catalogos, **_):
        raiz = Path(carpeta_catalogos).parent
        llamadas["raices"].append(raiz)
        repo = RepositorioCacheGeocodificacion(raiz_atlas=raiz)
        if repo.buscar(*PROVEEDOR, f"{direccion} {comuna}") is None:
            _guardar(raiz, f"{direccion} {comuna}", "lote")
        if llamadas["durante"] is not None:
            durante, llamadas["durante"] = llamadas["durante"], None
            durante()
        return {"estado_ruta": destino_operacional.RUTA_CALCULADA, "distancia_km": "9.5", "duracion_min": "12",
                "proveedor_ruta": "PRUEBA", "comuna": comuna}

    monkeypatch.setattr(destino_operacional, "calcular_ruta_operacional", ruta)
    return llamadas


@pytest.fixture
def b1(entorno, geocodifica):  # noqa: F811
    return OperadorB1(entorno["raiz"], usuario="JAVIER_DESKTOP")


@pytest.fixture
def cache_real(entorno):  # noqa: F811
    """La raíz ya tiene caché (como CASA y OFICINA: 640 consultas)."""
    _guardar(entorno["raiz"], "AV PREVIA 100 SANTIAGO", "previa")
    return _claves(entorno["raiz"])


def _aplicado(entorno) -> bool:  # noqa: F811
    f = filas(entorno)
    destinos = [a for a in ledger(entorno) if a.get("tipo") == destino_operacional.TIPO]
    return (f["500001"]["descripcion_material"] == LOTE[0][2] and f["500002"]["descripcion_material"] == LOTE[1][2]
            and sorted(d["documento"]["numero_guia"] for d in destinos) == ["500001", "500002"]
            and all(d["destino_operacional"] == {"direccion": "CAMINO A MELIPILLA 1O800", "comuna": "MAIPU"}
                    for d in destinos))


def _sin_duplicados(entorno, esperados: int) -> None:  # noqa: F811
    tokens = [a["token"] for a in _registro(entorno)["auditoria"] if a.get("resultado") == "APLICADA"]
    assert len(tokens) == len(set(tokens)) == esperados, tokens


def _confirmar(b1):
    previa = b1.atender(CONV, _texto())
    assert previa["estado"] == "PREVIEW_PENDIENTE", previa
    return b1.atender(CONV, "sí")


# ---------------------------------------------------------------- causa raíz


def test_lote_de_materiales_y_direcciones_que_geocodifica_se_publica_completo(entorno, b1, cache_real,  # noqa: F811
                                                                              geocodifica):
    """Caso 0000375705: antes FALLIDA «cambiaron ... (cache/geocodificacion/...)»."""
    resultado = _confirmar(b1)
    assert resultado["estado"] == "EJECUTADA", resultado["mensaje"]
    assert resultado["resultado"]["aplicados"] == 4
    assert all(r != entorno["raiz"] for r in geocodifica["raices"]), "geocodificó en la copia del lote"
    assert _aplicado(entorno)
    _sin_duplicados(entorno, 4)
    claves = _claves(entorno["raiz"])
    assert set(cache_real) < set(claves) and claves[_clave("CAMINO A MELIPILLA 1O800 MAIPU")]["motivo"] == "lote"
    assert resultado["resultado"]["publicacion"]["derivados_fusionados"] == {CACHE: "FUSIONADO"}
    assert not any(transaccion_lote.carpeta_transacciones(entorno["raiz"]).glob("*"))
    tiempos = resultado["resultado"]["tiempos_s"]
    assert {"recuperacion_previa", "escritor", "preparar_copia", "acciones", "derivados_y_reporte", "validar",
            "confirmar_y_publicar", "total"} <= set(tiempos), tiempos


def test_la_copia_parte_de_la_cache_real_y_una_direccion_conocida_no_vuelve_a_consultar(entorno, b1,  # noqa: F811
                                                                                          geocodifica):
    """Caso 493307: su dirección ya estaba en la caché real; la copia vacía la
    hacía consultar de nuevo (y rechazar el lote)."""
    _guardar(entorno["raiz"], "CAMINO A MELIPILLA 1O800 MAIPU", "ya_conocida")
    antes = (entorno["raiz"] / CACHE).read_bytes()
    resultado = _confirmar(b1)
    assert resultado["estado"] == "EJECUTADA", resultado["mensaje"]
    assert (entorno["raiz"] / CACHE).read_bytes() == antes, "sin entradas nuevas la caché no se reescribe"
    assert resultado["resultado"]["publicacion"]["derivados_fusionados"] == {}


def test_raiz_sin_cache_previa_la_crea_con_el_lote(entorno, b1):  # noqa: F811
    assert not (entorno["raiz"] / CACHE).exists()
    resultado = _confirmar(b1)
    assert resultado["estado"] == "EJECUTADA", resultado["mensaje"]
    assert list(_claves(entorno["raiz"])) == [_clave("CAMINO A MELIPILLA 1O800 MAIPU")]


# -------------------------------------------- concurrencia legítima de caché


def test_otro_proceso_amplia_la_cache_durante_la_preparacion_y_se_conservan_ambas(entorno, b1, cache_real,  # noqa: F811
                                                                                  geocodifica):
    def pull_geocodifica():
        with _otro_proceso():
            _guardar(entorno["raiz"], "LOS PIRINEOS 200 QUILICURA", "pull")

    geocodifica["durante"] = pull_geocodifica
    resultado = _confirmar(b1)
    assert resultado["estado"] == "EJECUTADA", resultado["mensaje"]
    assert _aplicado(entorno)
    _sin_duplicados(entorno, 4)
    claves = _claves(entorno["raiz"])
    assert set(cache_real) <= set(claves)
    assert claves[_clave("LOS PIRINEOS 200 QUILICURA")]["motivo"] == "pull"
    assert claves[_clave("CAMINO A MELIPILLA 1O800 MAIPU")]["motivo"] == "lote"


def test_misma_consulta_cambiada_por_otro_proceso_conserva_la_de_la_raiz():
    base = {"version_formato": 1, "consultas": {"a": {"v": 1}}}
    final = {"version_formato": 1, "consultas": {"a": {"v": 2}, "b": {"v": 1}}}
    real = {"version_formato": 1, "consultas": {"a": {"v": 9}, "c": {"v": 1}}}
    fusion = transaccion_lote.fusionar_entradas(real, base, final)
    assert fusion["consultas"] == {"a": {"v": 9}, "b": {"v": 1}, "c": {"v": 1}}
    # Sin cambio ajeno, el refresco del lote sí se aplica.
    fusion = transaccion_lote.fusionar_entradas(base, base, final)
    assert fusion["consultas"] == {"a": {"v": 2}, "b": {"v": 1}}
    assert transaccion_lote.fusionar_entradas(real, base, base) is None


def test_cache_ocupada_por_otro_proceso_no_impide_el_lote(entorno, b1, cache_real, monkeypatch):  # noqa: F811
    monkeypatch.setattr(transaccion_lote, "ESPERA_LOCK_FUSION_SEGUNDOS", 0.2)
    assert b1.atender(CONV, _texto())["estado"] == "PREVIEW_PENDIENTE"
    lock = (entorno["raiz"] / CACHE).parent / ".atlas_lock_geocodificacion"
    lock.write_text("{}", encoding="utf-8")  # otro proceso lo sostiene (vigente)
    antes = (entorno["raiz"] / CACHE).read_bytes()
    try:
        resultado = b1.atender(CONV, "sí")
    finally:
        lock.unlink()
    assert resultado["estado"] == "EJECUTADA", resultado["mensaje"]
    assert _aplicado(entorno)
    assert resultado["resultado"]["publicacion"]["derivados_fusionados"] == {CACHE: "OMITIDO_LOCK_OCUPADO"}
    assert (entorno["raiz"] / CACHE).read_bytes() == antes


def test_guardar_con_la_cache_ocupada_no_falla_ni_escribe(tmp_path, monkeypatch):
    monkeypatch.setattr(cache_geocodificacion, "ESPERA_LOCK_SEGUNDOS", 0.1)
    repo = RepositorioCacheGeocodificacion(tmp_path / "geocodificacion_cache.json")
    (tmp_path / ".atlas_lock_geocodificacion").write_text("{}", encoding="utf-8")
    repo.guardar(*PROVEEDOR, "AV UNO 1", _resultado("x"))
    assert not repo.ruta.exists()
    (tmp_path / ".atlas_lock_geocodificacion").unlink()
    repo.guardar(*PROVEEDOR, "AV UNO 1", _resultado("x"))
    assert repo.buscar(*PROVEEDOR, "AV UNO 1") is not None


# ------------------------------------------- conflicto operacional real


@pytest.mark.parametrize("rel", ["operacion/actual/analisis_completo_guias.csv",
                                 "operacion/actual/decisiones_aplicadas.json",
                                 "catalogos_privados/obras_destinos.json"])
def test_cambio_operacional_ajeno_durante_la_preparacion_sigue_bloqueando(entorno, b1, cache_real,  # noqa: F811
                                                                          geocodifica, rel):
    antes = filas(entorno)

    def escritor_sin_turno():
        with _otro_proceso():
            ruta = entorno["raiz"] / rel
            if rel.endswith(".csv"):  # edición válida de OTRA guía (p. ej. un ingreso sin turno)
                texto = ruta.read_text(encoding="utf-8-sig").replace("OBRA OTRA", "OBRA OTRA BIS")
                ruta.write_text(texto, encoding="utf-8-sig")
            else:
                ruta.write_bytes(ruta.read_bytes() + b" ")

    geocodifica["durante"] = escritor_sin_turno
    assert b1.atender(CONV, _texto())["estado"] == "PREVIEW_PENDIENTE"
    foto = {k: v for k, v in _foto(entorno["raiz"]).items() if k != rel}
    resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "FALLIDA" and "cambiaron mientras se preparaba" in resultado["mensaje"]
    assert rel in resultado["mensaje"] and resultado["resultado"]["tiempos_s"]["total"] > 0
    assert filas(entorno)["500001"]["descripcion_material"] == antes["500001"]["descripcion_material"]
    assert {k: v for k, v in _foto(entorno["raiz"]).items() if k != rel} == foto, "nada parcial (caché incluida)"
    assert _claves(entorno["raiz"]) == cache_real
    _sin_duplicados(entorno, 0)


def test_guardia_sigue_impidiendo_escribir_la_cache_real_durante_la_preparacion(entorno, cache_real):  # noqa: F811
    t = transaccion_lote.TransaccionLote(entorno["raiz"])
    t.preparar()
    try:
        assert (t.copia / CACHE).read_bytes() == (entorno["raiz"] / CACHE).read_bytes()
        with t.aislada():
            with pytest.raises(PermissionError):
                (entorno["raiz"] / CACHE).write_text("{}", encoding="utf-8")
            _guardar(t.copia, "EN LA COPIA 1", "copia")
        assert _claves(entorno["raiz"]) == cache_real
    finally:
        t.descartar()


# ------------------------------------------------ cortes y recuperación local


def test_corte_tras_confirmar_localmente_completa_la_fusion_sin_bloquear(entorno, b1, cache_real,  # noqa: F811
                                                                          monkeypatch):
    assert b1.atender(CONV, _texto())["estado"] == "PREVIEW_PENDIENTE"
    monkeypatch.setattr(transaccion_lote, "_antes_de_escribir",
                        lambda rel: (_ for _ in ()).throw(SystemExit("corte")))
    with pytest.raises(SystemExit):
        b1.atender(CONV, "sí")
    monkeypatch.setattr(transaccion_lote, "_antes_de_escribir", None)
    assert not _aplicado(entorno)
    # Mientras tanto otro proceso amplía la caché: no es un conflicto.
    _guardar(entorno["raiz"], "LOS PIRINEOS 200 QUILICURA", "pull")
    recuperado = transaccion_lote.completar_pendientes(entorno["raiz"])
    assert len(recuperado["completadas"]) == 1 and not recuperado["bloqueadas"], recuperado
    assert _aplicado(entorno)
    _sin_duplicados(entorno, 4)
    claves = _claves(entorno["raiz"])
    assert {_clave("LOS PIRINEOS 200 QUILICURA"), _clave("CAMINO A MELIPILLA 1O800 MAIPU")} <= set(claves)
    assert set(cache_real) <= set(claves)
    assert transaccion_lote.completar_pendientes(entorno["raiz"])["completadas"] == []
    otra = b1.atender(CONV, "sí")
    assert otra["estado"] == "EJECUTADA" and otra["resultado"]["aplicados"] == 0, otra
    _sin_duplicados(entorno, 4)


# ------------------------------------------------------------ con custodia


def test_con_custodia_la_cache_fusionada_viaja_en_el_mismo_diario_que_el_lote(entorno, b1, cache_real, cloud,  # noqa: F811
                                                                              tmp_path, geocodifica, monkeypatch):
    publicados = []
    original = ec.CustodiaEstado._publicar_diario

    def publicar(self, lease, rutas, contenido=None, pendientes=None, objetos=None):
        publicados.append(dict(contenido or {}))
        return original(self, lease, rutas, contenido, pendientes, objetos)

    monkeypatch.setattr(ec.CustodiaEstado, "_publicar_diario", publicar)
    assert b1.atender(CONV, _texto())["estado"] == "PREVIEW_PENDIENTE"
    with _Sesion(_lease(entorno, tmp_path)):
        resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "EJECUTADA", resultado["mensaje"]
    assert resultado["resultado"]["publicacion"]["modo"] == "CUSTODIA"
    dataset = "operacion/actual/analisis_completo_guias.csv"
    primera = next(c for c in publicados if dataset in c)
    assert CACHE in primera, "la caché fusionada se confirma en el mismo punto que el lote"
    assert _aplicado(entorno)
    _sin_duplicados(entorno, 4)
    manifiesto = _manifiesto(cloud)
    assert manifiesto[CACHE] == _sha(entorno["raiz"] / CACHE)
    assert manifiesto[dataset] == _sha(entorno["dataset"])
    assert set(cache_real) < set(_claves(entorno["raiz"]))
