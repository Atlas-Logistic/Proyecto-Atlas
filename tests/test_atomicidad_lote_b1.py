"""P0 atomicidad integral de la edición de la ficha B1 (sintético; Cloud y
escritor simulados, nunca credenciales ni datos productivos).

Un lote de correcciones se aplica completo o no se aplica: dataset, ledger,
auditoría y derivados (bandeja, reporte, estado_operacion) se publican en un
solo punto de confirmación; antes de él la raíz no cambia, después el lote
se completa entero aunque el proceso se corte, y un reintento no duplica.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from atlas_core import desktop_operacion
from atlas_core import escritor_operativo as eo
from atlas_core import estado_confirmado as ec
from atlas_core import transaccion_lote
from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from atlas_core.edicion_ficha_b1 import codificar_lote
from tests.test_edicion_ficha_b1 import CONV, b1, cambio, filas, ledger  # noqa: F401
from tests.test_acciones_operacionales import entorno  # noqa: F401
from tests.test_estado_confirmado import CloudFalsa

CUATRO = [("500001", "peso_kg", "12000"), ("500001", "hora_entrada_aza", "07:12"),
          ("500002", "peso_kg", "8000"), ("500002", "patente_rampla", "JF9575")]
ESPERADO = {("500001", "peso_kg"): "12000", ("500001", "hora_entrada_aza"): "07:12",
            ("500002", "peso_kg"): "8000", ("500002", "patente_rampla"): "JF9575"}


def _lote():
    return codificar_lote([cambio(g, c, v) for g, c, v in CUATRO])


def _sha(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _foto(raiz: Path) -> dict[str, str]:
    """Todo lo operacional de la raíz (excepto el estado conversacional de B1)."""
    salida = {}
    for ruta in sorted(raiz.rglob("*")):
        rel = ruta.relative_to(raiz).as_posix()
        if ruta.is_file() and not ruta.name.startswith(".atlas_lock_") and rel not in transaccion_lote.VOLATILES:
            salida[rel] = _sha(ruta)
    return salida


def _registro(entorno):  # noqa: F811
    return json.loads((entorno["actual"] / "acciones_operacionales.json").read_text(encoding="utf-8"))


def _aplicado(entorno) -> bool:  # noqa: F811
    f = filas(entorno)
    return all(f[g][c] == v for (g, c), v in ESPERADO.items())


def _ninguno(entorno, antes) -> bool:  # noqa: F811
    f = filas(entorno)
    return all(f[g][c] == antes[g][c] for (g, c) in ESPERADO)


def _sin_duplicados(entorno, tokens_esperados: int = 4) -> None:  # noqa: F811
    auditoria = [a for a in _registro(entorno)["auditoria"] if "ficha" in str(a.get("referencia", "")).lower()]
    tokens = [a["token"] for a in auditoria if a.get("resultado") == "APLICADA"]
    assert len(tokens) == len(set(tokens)) == tokens_esperados, tokens
    humanas = [a for a in ledger(entorno) if a.get("confirmado_por") == "JAVIER_DESKTOP"]
    assert len(humanas) == tokens_esperados, humanas


# ------------------------------------------------------- sin custodia (local)


def test_fallo_en_la_segunda_de_cuatro_no_aplica_ninguna(entorno, b1, monkeypatch):  # noqa: F811
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    antes, foto = filas(entorno), _foto(entorno["raiz"])
    original = CapaAccionesOperacionales.ejecutar
    llamadas = [0]

    def ejecutar(self, *args, **kwargs):
        llamadas[0] += 1
        if llamadas[0] == 2:
            return {"estado": "FALLIDA", "codigo": "CORTE_SIMULADO", "mensaje": "corte simulado"}
        return original(self, *args, **kwargs)

    monkeypatch.setattr(CapaAccionesOperacionales, "ejecutar", ejecutar)
    resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "FALLIDA" and resultado["resultado"]["aplicados"] == 0, resultado
    estados = [f[4] for f in resultado["tablas"][0]["filas"]]
    assert estados[0].startswith("No aplicado (el lote se revirtió") and "corte simulado" in estados[1]
    assert estados[2:] == ["No aplicado (lote detenido)"] * 2
    assert _ninguno(entorno, antes)
    assert _foto(entorno["raiz"]) == foto, "ni dataset, ledger, auditoría, bandeja, reporte ni respaldos cambian"
    assert not any(transaccion_lote.carpeta_transacciones(entorno["raiz"]).glob("*"))


def test_excepcion_dentro_de_una_accion_tampoco_deja_nada(entorno, b1, monkeypatch):  # noqa: F811
    """Fallo real del servicio en la 2ª acción (no un resultado simulado)."""
    import atlas_core.acciones_operacionales as acciones
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    antes, foto = filas(entorno), _foto(entorno["raiz"])
    original = acciones.CapaAccionesOperacionales._respaldar
    llamadas = [0]

    def respaldar(self, *args, **kwargs):
        llamadas[0] += 1
        if llamadas[0] == 2:
            raise OSError("disco lleno simulado")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(acciones.CapaAccionesOperacionales, "_respaldar", respaldar)
    resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "FALLIDA" and resultado["resultado"]["aplicados"] == 0, resultado
    assert _ninguno(entorno, antes) and _foto(entorno["raiz"]) == foto


def test_excepcion_en_los_derivados_del_lote_tampoco_deja_nada(entorno, b1, monkeypatch):  # noqa: F811
    """El reporte se genera una sola vez, sobre el estado final del lote: si
    esa generación conjunta falla, el lote completo se revierte."""
    import atlas_core.acciones_operacionales as acciones
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    antes, foto = filas(entorno), _foto(entorno["raiz"])

    def regenerar(self):
        raise OSError("disco lleno simulado")

    monkeypatch.setattr(acciones.CapaAccionesOperacionales, "_regenerar_reporte", regenerar)
    resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "FALLIDA" and resultado["resultado"]["aplicados"] == 0, resultado
    assert _ninguno(entorno, antes) and _foto(entorno["raiz"]) == foto
    assert not any(transaccion_lote.carpeta_transacciones(entorno["raiz"]).glob("*"))


def test_corte_del_proceso_durante_la_preparacion_no_deja_nada(entorno, b1, monkeypatch):  # noqa: F811
    import atlas_core.acciones_operacionales as acciones
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    antes, foto = filas(entorno), _foto(entorno["raiz"])
    escribir = acciones.escribir_json_atomico
    vistos = [0]

    def corte(ruta, contenido):
        if Path(ruta).name == "decisiones_aplicadas.json":
            vistos[0] += 1
            if vistos[0] == 2:
                raise SystemExit("proceso terminado")
        escribir(ruta, contenido)

    monkeypatch.setattr(acciones, "escribir_json_atomico", corte)
    with pytest.raises(SystemExit):
        b1.atender(CONV, "sí")
    monkeypatch.setattr(acciones, "escribir_json_atomico", escribir)
    assert _ninguno(entorno, antes) and _foto(entorno["raiz"]) == foto
    assert transaccion_lote.completar_pendientes(entorno["raiz"])["completadas"] == []


def test_lote_completo_publica_todo_junto_y_es_coherente(entorno, b1):  # noqa: F811
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "EJECUTADA" and resultado["resultado"]["aplicados"] == 4, resultado
    assert resultado["resultado"]["publicacion"]["modo"] == "DIARIO_LOCAL"
    assert _aplicado(entorno)
    _sin_duplicados(entorno)
    estado = json.loads((entorno["actual"] / "estado_operacion.json").read_text(encoding="utf-8"))
    assert (entorno["raiz"] / estado["reporte_vigente"] / "viajes.csv").is_file()
    assert estado["dataset_sha256"] == _sha(entorno["dataset"])
    for entrada in _registro(entorno)["auditoria"]:
        assert (entorno["raiz"] / entrada["respaldo"]).is_dir()  # respaldos publicados con el lote
    assert not any(transaccion_lote.carpeta_transacciones(entorno["raiz"]).glob("*"))


def test_corte_durante_la_publicacion_local_se_completa_sin_duplicar(entorno, b1, monkeypatch):  # noqa: F811
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    escritas = []

    def morir(rel):
        escritas.append(rel)
        if len(escritas) == 2:
            raise SystemExit("proceso terminado a mitad de la publicación")

    monkeypatch.setattr(transaccion_lote, "_antes_de_escribir", morir)
    with pytest.raises(SystemExit):
        b1.atender(CONV, "sí")
    monkeypatch.setattr(transaccion_lote, "_antes_de_escribir", None)
    assert not _aplicado(entorno), "la raíz quedó a mitad: el corte ocurrió tras confirmar"
    [pendiente] = [p for p in transaccion_lote.carpeta_transacciones(entorno["raiz"]).iterdir()]
    assert (pendiente / transaccion_lote.ARCHIVO_DIARIO).is_file()
    recuperado = transaccion_lote.completar_pendientes(entorno["raiz"])
    assert len(recuperado["completadas"]) == 1 and not recuperado["bloqueadas"]
    assert _aplicado(entorno)
    _sin_duplicados(entorno)
    assert transaccion_lote.completar_pendientes(entorno["raiz"])["completadas"] == []
    # La conversación quedó con el lote pendiente (el proceso murió antes de
    # cerrarla): reconfirmar no vuelve a aplicar nada.
    otra = b1.atender(CONV, "sí")
    assert otra["estado"] == "EJECUTADA" and otra["resultado"]["aplicados"] == 0, otra
    _sin_duplicados(entorno)
    # Y reenviar la misma ficha no tiene nada que confirmar.
    assert b1.atender(CONV, _lote())["estado"] == "SIN_CAMBIOS"


def test_recuperacion_local_no_pisa_un_cambio_ajeno(entorno, b1, monkeypatch):  # noqa: F811
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    monkeypatch.setattr(transaccion_lote, "_antes_de_escribir",
                        lambda rel: (_ for _ in ()).throw(SystemExit("corte")))
    with pytest.raises(SystemExit):
        b1.atender(CONV, "sí")
    monkeypatch.setattr(transaccion_lote, "_antes_de_escribir", None)
    entorno["dataset"].write_bytes(entorno["dataset"].read_bytes() + b"")  # igual: no es ajeno
    ajeno = entorno["actual"] / "decisiones_aplicadas.json"
    ajeno.write_text(json.dumps({"schema_version": 1, "aplicaciones": [{"decision_id": "otro"}]}), encoding="utf-8")
    r = transaccion_lote.completar_pendientes(entorno["raiz"])
    assert r["bloqueadas"] and "operacion/actual/decisiones_aplicadas.json" in r["bloqueadas"][0]["rutas"]
    assert json.loads(ajeno.read_text(encoding="utf-8"))["aplicaciones"] == [{"decision_id": "otro"}]


def test_cambio_durante_la_preparacion_descarta_el_lote(entorno, b1, monkeypatch):  # noqa: F811
    antes = filas(entorno)
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    validar = transaccion_lote.TransaccionLote.validar

    def otro_escritor(self, tokens):
        # Fuera de la ventana aislada (otro proceso, p. ej. un escritor sin turno).
        bandeja = self.raiz / "operacion" / "actual" / "decisiones_pendientes.json"
        bandeja.write_bytes(bandeja.read_bytes() + b" ")
        return validar(self, tokens)

    monkeypatch.setattr(transaccion_lote.TransaccionLote, "validar", otro_escritor)
    resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "FALLIDA" and "cambiaron mientras se preparaba" in resultado["mensaje"]
    assert _ninguno(entorno, antes)
    _sin_duplicados(entorno, 0)


def test_guardia_impide_escribir_en_la_raiz_durante_la_preparacion(entorno, tmp_path):  # noqa: F811
    t = transaccion_lote.TransaccionLote(entorno["raiz"])
    t.preparar()
    try:
        with t.aislada():
            with pytest.raises(PermissionError):
                (entorno["actual"] / "intruso.json").write_text("{}", encoding="utf-8")
            (t.copia / "operacion" / "actual" / "permitido.json").write_text("{}", encoding="utf-8")
            (tmp_path / "fuera.txt").write_text("x", encoding="utf-8")
        assert not (entorno["actual"] / "intruso.json").exists()
        (entorno["actual"] / "despues.json").write_text("{}", encoding="utf-8")  # fuera de la ventana: normal
    finally:
        t.descartar()


def test_validacion_rechaza_un_lote_incoherente_antes_de_publicar(entorno, b1, monkeypatch):  # noqa: F811
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    antes, foto = filas(entorno), _foto(entorno["raiz"])
    validar = transaccion_lote.TransaccionLote.validar

    def perder_documento(self, tokens):
        dataset = self.copia / "operacion" / "actual" / "analisis_completo_guias.csv"
        lineas = dataset.read_text(encoding="utf-8-sig").splitlines(keepends=True)
        dataset.write_text("".join(lineas[:-1]), encoding="utf-8-sig")
        return validar(self, tokens)

    monkeypatch.setattr(transaccion_lote.TransaccionLote, "validar", perder_documento)
    resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "FALLIDA" and "perdería 1" in resultado["mensaje"], resultado["mensaje"]
    assert _ninguno(entorno, antes) and _foto(entorno["raiz"]) == foto


# ------------------------------------------------- con custodia (Cloud falsa)


@pytest.fixture
def cloud(entorno, tmp_path, monkeypatch):  # noqa: F811
    """Cloud simulada con la raíz ya confirmada (semilla), como en producción."""
    nube = CloudFalsa()
    monkeypatch.setattr(eo, "_json", nube.json)
    monkeypatch.setattr(ec.ClienteEstado, "_crudo", lambda c, h, **kw: nube.crudo(c, h, **kw))
    semilla = _lease(entorno, tmp_path)
    assert semilla.adquirir(), semilla.motivo
    semilla.custodia.sembrar(semilla)
    semilla.cerrar()
    yield nube
    ec._activas.clear()


def _lease(entorno, tmp_path, escritor_id="pc-casa"):  # noqa: F811
    lease = eo.LeaseEscritorOperativo(base_url="https://cloud.test", token_motor="t", escritor_id=escritor_id,
                                      heartbeat_segundos=0, margen_relevo_segundos=0,
                                      ruta_relevo=tmp_path / f"{escritor_id}-relevo.json")
    lease.custodia = ec.CustodiaEstado(entorno["raiz"], ec.ClienteEstado("https://cloud.test", "t", 5),
                                       carpeta_local=tmp_path / f"{escritor_id}-local")
    return lease


class _Sesion:
    """Como desktop_operacion.sesion: el lease de la sesión es el escritor."""

    def __init__(self, lease):
        self.lease = lease

    def __enter__(self):
        assert self.lease.adquirir(), self.lease.motivo
        self._token = desktop_operacion._escritor_sesion.set(self.lease)
        return self.lease

    def __exit__(self, *exc):
        desktop_operacion._escritor_sesion.reset(self._token)
        if exc[0] is None:
            self.lease.cerrar()


def _morir(lease) -> None:
    """El proceso muere: sin confirmar ni liberar (el SO suelta el turno local)."""
    lease.custodia.detener()
    lease._soltar_turno()
    lease.lease_token = ""


def _manifiesto(nube) -> dict:
    datos = ec.ClienteEstado("https://cloud.test", "t", 5).manifiesto()
    return {rel: sha for rel, sha, _v in datos.get("archivos", [])}


def test_con_custodia_un_solo_diario_nombra_el_lote_completo_antes_de_escribir(entorno, b1, cloud, tmp_path,  # noqa: F811
                                                                              monkeypatch):
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    publicados = []
    original = ec.CustodiaEstado._publicar_diario

    def publicar(self, lease, rutas, contenido=None, pendientes=None, objetos=None):
        publicados.append((sorted(rutas), dict(contenido or {}), filas(entorno)["500001"]["peso_kg"]))
        return original(self, lease, rutas, contenido, pendientes, objetos)

    monkeypatch.setattr(ec.CustodiaEstado, "_publicar_diario", publicar)
    with _Sesion(_lease(entorno, tmp_path)):
        resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "EJECUTADA" and resultado["resultado"]["publicacion"]["modo"] == "CUSTODIA"
    dataset = "operacion/actual/analisis_completo_guias.csv"
    lote = ("operacion/actual/decisiones_aplicadas.json", "operacion/actual/acciones_operacionales.json",
            "operacion/actual/decisiones_pendientes.json", "operacion/actual/estado_operacion.json", dataset)
    # La primera publicación del diario que nombra CUALQUIER ruta del lote
    # las nombra TODAS: nunca hubo un diario con el lote a medias.
    primera = next(p for p in publicados if any(r in p[1] for r in lote))
    _rutas, contenido, peso_al_publicar = primera
    for rel in lote:
        assert rel in contenido, rel
    assert peso_al_publicar != "12000", "el diario se confirma antes de escribir la raíz"
    assert _aplicado(entorno)
    _sin_duplicados(entorno)
    manifiesto = _manifiesto(cloud)
    assert manifiesto[dataset] == _sha(entorno["dataset"])
    assert not [r for r, s in manifiesto.items() if r.startswith(ec.CARPETA_DIARIOS) and s], "diario cerrado"


def test_con_custodia_fallo_en_la_segunda_no_confirma_nada_en_cloud(entorno, b1, cloud, tmp_path,  # noqa: F811
                                                                    monkeypatch):
    antes, semilla = filas(entorno), _manifiesto(cloud)
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    original = CapaAccionesOperacionales.ejecutar
    llamadas = [0]

    def ejecutar(self, *args, **kwargs):
        llamadas[0] += 1
        if llamadas[0] == 2:
            return {"estado": "FALLIDA", "codigo": "CORTE_SIMULADO", "mensaje": "corte"}
        return original(self, *args, **kwargs)

    monkeypatch.setattr(CapaAccionesOperacionales, "ejecutar", ejecutar)
    with _Sesion(_lease(entorno, tmp_path)):
        resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "FALLIDA" and resultado["resultado"]["aplicados"] == 0
    assert _ninguno(entorno, antes)
    manifiesto = _manifiesto(cloud)
    for rel in ("operacion/actual/analisis_completo_guias.csv", "operacion/actual/decisiones_aplicadas.json",
                "operacion/actual/decisiones_pendientes.json"):
        assert manifiesto[rel] == semilla[rel], rel


def test_con_custodia_corte_tras_confirmar_se_recupera_completo_y_sin_duplicar(entorno, b1, cloud, tmp_path,  # noqa: F811
                                                                              monkeypatch):
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    lease = _lease(entorno, tmp_path)
    escritas = []

    def morir(rel):
        escritas.append(rel)
        if len(escritas) == 2:
            raise SystemExit("corte a mitad de la publicación")

    monkeypatch.setattr(transaccion_lote, "_antes_de_escribir", morir)
    sesion = _Sesion(lease)
    sesion.__enter__()
    with pytest.raises(SystemExit):
        b1.atender(CONV, "sí")
    desktop_operacion._escritor_sesion.reset(sesion._token)
    _morir(lease)
    monkeypatch.setattr(transaccion_lote, "_antes_de_escribir", None)
    assert not _aplicado(entorno), "raíz a medias tras el corte"
    cloud.avanzar(3)  # vence el lease del proceso muerto
    # Siguiente turno del mismo equipo (otra sesión Desktop o el PULL): la
    # alineación confirma el lote custodiado y restaura la raíz completa.
    siguiente = _lease(entorno, tmp_path)
    assert siguiente.adquirir(), siguiente.motivo
    assert siguiente.custodia.resumen["pendiente_confirmado"] >= 5
    siguiente.cerrar()
    assert _aplicado(entorno)
    _sin_duplicados(entorno)
    manifiesto = _manifiesto(cloud)
    assert manifiesto["operacion/actual/analisis_completo_guias.csv"] == _sha(entorno["dataset"])
    assert not [r for r, s in manifiesto.items() if r.startswith(ec.CARPETA_DIARIOS) and s]
    # Reintento de la persona: nada se vuelve a aplicar.
    with _Sesion(_lease(entorno, tmp_path)):
        otra = b1.atender(CONV, "sí")
    assert otra["estado"] == "EJECUTADA" and otra["resultado"]["aplicados"] == 0, otra
    _sin_duplicados(entorno)


def test_con_custodia_otro_equipo_recupera_el_lote_entero(entorno, b1, cloud, tmp_path, monkeypatch):  # noqa: F811
    """El equipo se pierde tras confirmar: el diario Cloud trae el lote
    completo y otro equipo, con su propia copia publicada, lo recupera
    entero (todo o nada) en su PULL."""
    import shutil
    with _Sesion(_lease(entorno, tmp_path)):
        assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    oficina_raiz = tmp_path / "oficina" / "AtlasCopia"
    shutil.copytree(entorno["raiz"], oficina_raiz)  # lo que Drive le publicó
    lease = _lease(entorno, tmp_path)
    monkeypatch.setattr(transaccion_lote, "_antes_de_escribir",
                        lambda rel: (_ for _ in ()).throw(SystemExit("corte")))
    sesion = _Sesion(lease)
    sesion.__enter__()
    with pytest.raises(SystemExit):
        b1.atender(CONV, "sí")
    desktop_operacion._escritor_sesion.reset(sesion._token)
    _morir(lease)
    monkeypatch.setattr(transaccion_lote, "_antes_de_escribir", None)
    diario = ec.ruta_diario("pc-casa", lease.epoca)
    registro = json.loads(cloud.objetos[_manifiesto(cloud)[diario]])
    for rel in ("operacion/actual/analisis_completo_guias.csv", "operacion/actual/decisiones_aplicadas.json",
                "operacion/actual/acciones_operacionales.json", "operacion/actual/estado_operacion.json"):
        assert rel in registro["contenido"], rel
    assert not registro["pendientes"]
    cloud.avanzar(15)
    oficina = {**entorno, "raiz": oficina_raiz, "actual": oficina_raiz / "operacion" / "actual",
               "dataset": oficina_raiz / "operacion" / "actual" / "analisis_completo_guias.csv"}
    lease_oficina = eo.LeaseEscritorOperativo(base_url="https://cloud.test", token_motor="t", escritor_id="pc-oficina",
                                              heartbeat_segundos=0, margen_relevo_segundos=0,
                                              ruta_relevo=tmp_path / "oficina-relevo.json")
    lease_oficina.custodia = ec.CustodiaEstado(oficina_raiz, ec.ClienteEstado("https://cloud.test", "t", 5),
                                               carpeta_local=tmp_path / "oficina-local")
    assert not _aplicado(oficina)
    assert lease_oficina.adquirir(), lease_oficina.motivo
    r = lease_oficina.custodia.recuperar_automaticamente(lease_oficina)
    assert [x["diario"] for x in r["recuperados"]] == [diario], r
    lease_oficina.cerrar()
    assert _aplicado(oficina)
    _sin_duplicados(oficina)
    assert not _manifiesto(cloud).get(diario), "diario cerrado junto con los datos"


def test_con_custodia_diario_ajeno_abierto_no_impide_ni_se_toca(entorno, b1, cloud, tmp_path):  # noqa: F811
    """Como el 9145: un diario abierto de otro turno, en revisión."""
    # Turno caído de otro escritor con una ruta sin contenido custodiado.
    cloud.avanzar(15)
    ajeno = _lease(entorno, tmp_path, "pc-viejo")
    assert ajeno.adquirir(), ajeno.motivo
    with open(entorno["actual"] / "nota_abierta.txt", "w", encoding="utf-8") as archivo:
        archivo.write("escritura directa sin punto de control")
    diario = ec.ruta_diario("pc-viejo", ajeno.epoca)
    _morir(ajeno)
    huella = _manifiesto(cloud)[diario]
    assert huella
    cloud.avanzar(15)
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    with _Sesion(_lease(entorno, tmp_path)):
        resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "EJECUTADA", resultado
    assert _aplicado(entorno)
    assert _manifiesto(cloud)[diario] == huella, "el diario ajeno sigue abierto e intacto"


# --------------------------------- respuesta perdida en el punto de confirmación

DATASET_REL = "operacion/actual/analisis_completo_guias.csv"


def _perder_respuesta(cloud, monkeypatch, *, registra: bool, sin_manifiesto: bool = False):
    """La confirmación del diario del lote no responde (corte de red):
    ``registra`` dice si Cloud alcanzó a registrarla."""
    original = cloud.json
    estado = {"hecho": False}

    def json_(base, ruta, token, **kw):
        body = kw.get("body") or {}
        if (not estado["hecho"] and ruta.endswith("/estado/confirmar") and any(
                str(r).startswith(ec.CARPETA_DIARIOS) and DATASET_REL.encode() in cloud.objetos.get(s or "", b"")
                for r, s in body.get("archivos", []))):
            estado["hecho"] = True
            if registra:
                original(base, ruta, token, **kw)
            raise eo.ErrorEscritorOperativo("tiempo de espera agotado (simulado)")
        if sin_manifiesto and estado["hecho"] and ruta.endswith(("/estado/manifiesto", "/estado/confirmar")):
            raise eo.ErrorEscritorOperativo("Cloud no responde (simulado)")
        return original(base, ruta, token, **kw)

    monkeypatch.setattr(eo, "_json", json_)
    return estado


def test_respuesta_perdida_con_lote_registrado_se_completa(entorno, b1, cloud, tmp_path, monkeypatch):  # noqa: F811
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    estado = _perder_respuesta(cloud, monkeypatch, registra=True)
    with _Sesion(_lease(entorno, tmp_path)):
        resultado = b1.atender(CONV, "sí")
    assert estado["hecho"]
    assert resultado["estado"] == "EJECUTADA", resultado
    assert _aplicado(entorno)
    _sin_duplicados(entorno)
    manifiesto = _manifiesto(cloud)
    assert manifiesto[DATASET_REL] == _sha(entorno["dataset"])
    assert not [r for r, s in manifiesto.items() if r.startswith(ec.CARPETA_DIARIOS) and s]


def test_respuesta_perdida_sin_registro_queda_descartado_para_siempre(entorno, b1, cloud, tmp_path,  # noqa: F811
                                                                      monkeypatch):
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    antes, semilla = filas(entorno), _manifiesto(cloud)
    estado = _perder_respuesta(cloud, monkeypatch, registra=False)
    with _Sesion(_lease(entorno, tmp_path)):
        resultado = b1.atender(CONV, "sí")
    assert estado["hecho"]
    assert resultado["estado"] == "FALLIDA" and resultado["resultado"]["aplicados"] == 0, resultado
    assert "no se aplicó nada" in resultado["mensaje"]
    assert _ninguno(entorno, antes)
    assert _manifiesto(cloud)[DATASET_REL] == semilla[DATASET_REL]
    # Ningún diario abierto con el lote: nada que una recuperación pudiera aplicar después.
    for rel, sha in _manifiesto(cloud).items():
        if rel.startswith(ec.CARPETA_DIARIOS) and sha:
            assert DATASET_REL not in json.loads(cloud.objetos[sha])["contenido"]


def test_respuesta_perdida_e_incierta_termina_todo_o_nada(entorno, b1, cloud, tmp_path, monkeypatch):  # noqa: F811
    with _Sesion(_lease(entorno, tmp_path)):  # como Desktop: la vista previa también en sesión
        assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    _perder_respuesta(cloud, monkeypatch, registra=True, sin_manifiesto=True)
    lease = _lease(entorno, tmp_path)
    with _Sesion(lease):
        resultado = b1.atender(CONV, "sí")
    assert resultado["estado"] == "FALLIDA" and resultado["codigo"] == "CONFIRMACION_INCIERTA", resultado
    assert "todo o nada" in resultado["mensaje"]
    assert "no se aplicó nada" not in resultado["mensaje"]
    monkeypatch.setattr(eo, "_json", cloud.json)  # Cloud vuelve
    cloud.avanzar(15)
    pull = _lease(entorno, tmp_path)  # el PULL de este equipo
    assert pull.adquirir(), pull.motivo
    # La alineación (antes de cualquier escritura del turno) lo completa.
    assert pull.custodia.resumen["pendiente_confirmado"] >= 1
    pull.cerrar()
    assert _aplicado(entorno), "registrado: se completó entero"
    assert not [r for r, s in _manifiesto(cloud).items() if r.startswith(ec.CARPETA_DIARIOS) and s]
    _sin_duplicados(entorno)


# ------------------------------- limitaciones resueltas en la integración (P0)


@pytest.fixture
def sin_espera(monkeypatch):
    monkeypatch.setattr(ec.ClienteEstado, "ESPERAS_REINTENTO", (0.0, 0.0, 0.0))
    monkeypatch.setattr(eo.LeaseEscritorOperativo, "ESPERAS_RENOVACION", (0.0, 0.0, 0.0))


def _inciertos(entorno):  # noqa: F811
    carpeta = transaccion_lote.carpeta_transacciones(entorno["raiz"]) / transaccion_lote.CARPETA_INCIERTOS
    return sorted(carpeta.glob("*.json")) if carpeta.is_dir() else []


def _abiertos(cloud):
    return sorted(r for r, s in _manifiesto(cloud).items() if r.startswith(ec.CARPETA_DIARIOS) and s)


def test_reenvio_temprano_tras_confirmacion_incierta_no_duplica_ni_abandona_diarios(entorno, b1, cloud, tmp_path,  # noqa: F811
                                                                                   monkeypatch, sin_espera):
    with _Sesion(_lease(entorno, tmp_path)):
        assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    _perder_respuesta(cloud, monkeypatch, registra=True, sin_manifiesto=True)
    with _Sesion(_lease(entorno, tmp_path)):
        incierto = b1.atender(CONV, "sí")
    assert incierto["codigo"] == "CONFIRMACION_INCIERTA", incierto
    assert len(_inciertos(entorno)) == 1 and not _aplicado(entorno)
    monkeypatch.setattr(eo, "_json", cloud.json)  # Cloud vuelve
    cloud.avanzar(3)
    # La persona reabre la ficha y reenvía ANTES de que el PULL recupere: la
    # alineación de su sesión (antes de escribir nada) completa el lote entero.
    with _Sesion(_lease(entorno, tmp_path)) as sesion:
        assert sesion.custodia.resumen["pendiente_confirmado"] >= 1
        reenvio = b1.atender("reenvio", _lote())
    assert reenvio["estado"] == "SIN_CAMBIOS", reenvio
    assert _aplicado(entorno)
    _sin_duplicados(entorno)  # 4 auditorías y 4 asientos: el lote original, una sola vez
    assert _abiertos(cloud) == [], "sin diarios abandonados"


def test_reenvio_sin_poder_resolver_el_incierto_no_aplica_nada(entorno, b1, cloud, tmp_path, monkeypatch,  # noqa: F811
                                                               sin_espera):
    with _Sesion(_lease(entorno, tmp_path)):
        assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    _perder_respuesta(cloud, monkeypatch, registra=True, sin_manifiesto=True)
    with _Sesion(_lease(entorno, tmp_path)):
        assert b1.atender(CONV, "sí")["codigo"] == "CONFIRMACION_INCIERTA"
    monkeypatch.setattr(eo, "_json", cloud.json)
    cloud.avanzar(3)
    antes = filas(entorno)
    assert b1.atender("reenvio", _lote())["estado"] == "PREVIEW_PENDIENTE"
    sin_sesion = b1.atender("reenvio", "sí")  # sin sesión/lease no hay cómo comprobar Cloud
    assert sin_sesion["estado"] == "FALLIDA" and "lote anterior" in sin_sesion["mensaje"], sin_sesion
    assert filas(entorno) == antes and len(_inciertos(entorno)) == 1
    # El próximo turno de este equipo (aquí el PULL) lo completa entero al alinear.
    pull = _lease(entorno, tmp_path)
    assert pull.adquirir(), pull.motivo
    assert pull.custodia.resumen["pendiente_confirmado"] >= 1
    pull.cerrar()
    assert _aplicado(entorno)
    with _Sesion(_lease(entorno, tmp_path)):
        assert b1.atender("otra", _lote())["estado"] == "SIN_CAMBIOS"
    _sin_duplicados(entorno)
    assert _abiertos(cloud) == []


def test_incierto_que_no_quedo_se_descarta_sin_aplicar_nada(entorno, b1, cloud, tmp_path, monkeypatch,  # noqa: F811
                                                            sin_espera):
    with _Sesion(_lease(entorno, tmp_path)):
        assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    antes = filas(entorno)
    _perder_respuesta(cloud, monkeypatch, registra=False, sin_manifiesto=True)
    with _Sesion(_lease(entorno, tmp_path)):
        assert b1.atender(CONV, "sí")["codigo"] == "CONFIRMACION_INCIERTA"
    monkeypatch.setattr(eo, "_json", cloud.json)
    cloud.avanzar(3)
    with _Sesion(_lease(entorno, tmp_path)) as sesion:
        assert sesion.custodia.resumen["pendiente_confirmado"] == 0
        assert b1.atender("reenvio", _lote())["estado"] == "PREVIEW_PENDIENTE"
        # (la confirmación del reenvío corre en otra sesión, como en Desktop)
    with _Sesion(_lease(entorno, tmp_path)):
        assert b1.atender("reenvio", "sí")["estado"] == "EJECUTADA"
    assert _aplicado(entorno) and filas(entorno) != antes
    _sin_duplicados(entorno)  # sólo el reenvío quedó auditado
    assert _abiertos(cloud) == [] and not _inciertos(entorno)


def test_corte_entre_bloques_de_confirmacion_se_completa_en_la_siguiente_alineacion(entorno, b1, cloud, tmp_path,  # noqa: F811
                                                                                   monkeypatch, sin_espera):
    """Más rutas que un bloque (LOTE_CONFIRMACION reducido): el proceso muere
    tras el primer bloque de datos. El diario local queda al día y la próxima
    alineación de ESTE equipo confirma el resto y cierra el diario."""
    monkeypatch.setattr(ec, "LOTE_CONFIRMACION", 2)
    assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    lease = _lease(entorno, tmp_path)
    sesion = _Sesion(lease)
    sesion.__enter__()
    assert b1.atender(CONV, "sí")["estado"] == "EJECUTADA"
    desktop_operacion._escritor_sesion.reset(sesion._token)
    original, bloques = ec.ClienteEstado.confirmar, []

    def confirmar(self, token, version, archivos):
        if any(not str(r).startswith(ec.CARPETA_DIARIOS) for r, _s in archivos):
            bloques.append([r for r, _s in archivos])
            if len(bloques) == 2:
                raise SystemExit("corte entre bloques")
        return original(self, token, version, archivos)

    monkeypatch.setattr(ec.ClienteEstado, "confirmar", confirmar)
    with pytest.raises(SystemExit):
        lease.custodia.confirmar(lease)
    _morir(lease)
    monkeypatch.setattr(ec.ClienteEstado, "confirmar", original)
    assert len(bloques) == 2 and _abiertos(cloud), "un bloque confirmado, diario aún abierto"
    pendiente = json.loads((tmp_path / "pc-casa-local" / "pendiente.json").read_text(encoding="utf-8"))
    assert not set(bloques[0]) & set(pendiente["rutas"]), "el diario local ya no nombra lo confirmado"
    cloud.avanzar(3)
    siguiente = _lease(entorno, tmp_path)
    assert siguiente.adquirir(), siguiente.motivo
    assert siguiente.custodia.resumen["pendiente_confirmado"] >= 1
    siguiente.cerrar()
    manifiesto = _manifiesto(cloud)
    assert manifiesto[DATASET_REL] == _sha(entorno["dataset"]) and _abiertos(cloud) == []
    assert _aplicado(entorno)
    _sin_duplicados(entorno)


def test_estado_operativo_va_en_el_ultimo_bloque_con_el_cierre_del_diario(tmp_path, monkeypatch):
    from tests.test_estado_confirmado import Equipo
    nube = CloudFalsa()
    monkeypatch.setattr(eo, "_json", nube.json)
    monkeypatch.setattr(ec.ClienteEstado, "_crudo", lambda c, h, **kw: nube.crudo(c, h, **kw))
    monkeypatch.setattr(ec, "LOTE_CONFIRMACION", 3)
    equipo = Equipo(tmp_path, "casa", nube)
    lease = equipo.lease()
    assert lease.adquirir(), lease.motivo
    for n in range(4):
        equipo.escribir(f"catalogos_privados/registro_relaciones_diario/s{n}.json", f"s{n}")
    for nombre in ("analisis_completo_guias.csv", "decisiones_aplicadas.json", "acciones_operacionales.json"):
        equipo.escribir(f"operacion/actual/{nombre}", nombre)
    bloques = []
    original = ec.ClienteEstado.confirmar

    def confirmar(self, token, version, archivos):
        if any(not str(r).startswith(ec.CARPETA_DIARIOS) for r, _s in archivos):
            bloques.append([r for r, _s in archivos])
        return original(self, token, version, archivos)

    monkeypatch.setattr(ec.ClienteEstado, "confirmar", confirmar)
    lease.cerrar()
    ec._activas.clear()
    assert len(bloques) >= 2, bloques
    ultimo = bloques[-1]
    assert ultimo, bloques
    assert all(r in ultimo for r in ("operacion/actual/analisis_completo_guias.csv",
                                     "operacion/actual/decisiones_aplicadas.json",
                                     "operacion/actual/acciones_operacionales.json"))
    assert any(r.startswith(ec.CARPETA_DIARIOS) for r in ultimo), "cierre del diario en el mismo bloque"
    assert not any(r.startswith("operacion/actual/") for b in bloques[:-1] for r in b)


def test_tras_confirmacion_incierta_otro_equipo_recupera_el_lote_entero(entorno, b1, cloud, tmp_path,  # noqa: F811
                                                                         monkeypatch, sin_espera):
    """CASA pierde la respuesta al confirmar (Cloud SÍ registró el lote) y no
    vuelve. OFICINA, con su propia copia publicada, recupera el lote entero
    en su PULL (todo o nada), sin duplicados ni diarios abiertos."""
    import shutil
    with _Sesion(_lease(entorno, tmp_path)):
        assert b1.atender(CONV, _lote())["estado"] == "PREVIEW_PENDIENTE"
    oficina_raiz = tmp_path / "oficina" / "AtlasCopia"
    shutil.copytree(entorno["raiz"], oficina_raiz)  # lo que Drive le publicó
    _perder_respuesta(cloud, monkeypatch, registra=True, sin_manifiesto=True)
    casa = _lease(entorno, tmp_path)
    sesion = _Sesion(casa)
    sesion.__enter__()
    assert b1.atender(CONV, "sí")["codigo"] == "CONFIRMACION_INCIERTA"
    desktop_operacion._escritor_sesion.reset(sesion._token)
    _morir(casa)  # CASA se pierde: nunca confirma ni vuelve
    monkeypatch.setattr(eo, "_json", cloud.json)
    cloud.avanzar(15)
    oficina = {**entorno, "raiz": oficina_raiz, "actual": oficina_raiz / "operacion" / "actual",
               "dataset": oficina_raiz / "operacion" / "actual" / "analisis_completo_guias.csv"}
    lease_oficina = eo.LeaseEscritorOperativo(base_url="https://cloud.test", token_motor="t", escritor_id="pc-oficina",
                                              heartbeat_segundos=0, margen_relevo_segundos=0,
                                              ruta_relevo=tmp_path / "oficina-relevo.json")
    lease_oficina.custodia = ec.CustodiaEstado(oficina_raiz, ec.ClienteEstado("https://cloud.test", "t", 5),
                                               carpeta_local=tmp_path / "oficina-local")
    assert not _aplicado(oficina)
    assert lease_oficina.adquirir(), lease_oficina.motivo
    r = lease_oficina.custodia.recuperar_automaticamente(lease_oficina)
    lease_oficina.cerrar()
    assert len(r["recuperados"]) == 1 and not r["en_revision"], r
    assert _aplicado(oficina)
    _sin_duplicados(oficina)
    assert _abiertos(cloud) == []
