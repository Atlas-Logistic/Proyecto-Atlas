"""P0 503 (caso real 488781, 02/12/2026): un HTTP 503 aislado del Worker al
subir un objeto de custodia abortaba la corrección de peso desde la tarjeta
de revisión después de asentarla, y dejaba la publicación bloqueada sin que
el reintento de la misma tarjeta pudiera completarla. Cloud y escritor
simulados; nunca credenciales ni datos productivos."""
from __future__ import annotations

import csv
import json

import pytest

from atlas_core import desktop_operacion
from atlas_core import escritor_operativo as eo
from atlas_core import estado_confirmado as ec
from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from atlas_core.b1_operador import OperadorB1
from tests.test_acciones_operacionales import entorno  # noqa: F401
from tests.test_b1_revision_tarjetas import GUIA, _en, _filas, tarjetas  # noqa: F401
from tests.test_estado_confirmado import CloudFalsa


def _transitorio(texto="HTTP Error 503: Service Unavailable"):
    return eo.ErrorEscritorOperativo(f"Cloud estado PUT objeto: {texto}", transitorio=True)


@pytest.fixture
def sin_espera(monkeypatch):
    monkeypatch.setattr(eo, "_dormir_reintento", lambda _s: None)


class Nube:
    """CloudFalsa con fallos inyectables en PUT de objetos."""

    def __init__(self, monkeypatch):
        self.cloud = CloudFalsa()
        self.fallar_put = 0           # próximos PUT que responden 503
        self.fallar_tras = None       # tras subir un objeto que contiene esto, 503 persistente
        self.caido = False
        self.puts = 0
        monkeypatch.setattr(eo, "_json", self.cloud.json)
        monkeypatch.setattr(ec.ClienteEstado, "_crudo", lambda c, h, **kw: self.crudo(c, h, **kw))

    def crudo(self, cliente, huella, *, method, data=None, lease_token=""):
        if method == "PUT":
            self.puts += 1
            if self.caido or self.fallar_put > 0:
                self.fallar_put = max(0, self.fallar_put - 1)
                raise _transitorio()
            r = self.cloud.crudo(cliente, huella, method=method, data=data, lease_token=lease_token)
            if self.fallar_tras and self.fallar_tras in data:
                self.caido = True
            return r
        return self.cloud.crudo(cliente, huella, method=method, data=data, lease_token=lease_token)

    def manifiesto(self):
        datos = self.cloud.json("", "/api/motor/estado/manifiesto", "t")
        return {r: s for r, s, _v in datos["archivos"]}


def _lease(raiz, tmp_path, escritor_id="pc-casa"):
    lease = eo.LeaseEscritorOperativo(base_url="https://cloud.test", token_motor="t", escritor_id=escritor_id,
                                      heartbeat_segundos=0, margen_relevo_segundos=0,
                                      ruta_relevo=tmp_path / f"{escritor_id}-relevo.json")
    lease.custodia = ec.CustodiaEstado(raiz, ec.ClienteEstado("https://cloud.test", "t", 5),
                                       carpeta_local=tmp_path / f"{escritor_id}-local")
    return lease


class Sesion:
    """Como desktop_operacion.sesion: el lease es el escritor de la sesión y se
    cierra (confirmando) aunque la operación falle."""

    def __init__(self, raiz, tmp_path):
        self.lease = _lease(raiz, tmp_path)

    def __enter__(self):
        assert self.lease.adquirir(), self.lease.motivo
        self._token = desktop_operacion._escritor_sesion.set(self.lease)
        return self.lease

    def __exit__(self, *exc):
        desktop_operacion._escritor_sesion.reset(self._token)
        self.lease.cerrar()
        return False


@pytest.fixture
def nube(tarjetas, tmp_path, monkeypatch, sin_espera):  # noqa: F811
    n = Nube(monkeypatch)
    semilla = _lease(tarjetas["raiz"], tmp_path)
    assert semilla.adquirir(), semilla.motivo
    semilla.custodia.sembrar(semilla)
    semilla.cerrar()
    yield n
    ec._activas.clear()


def _registro(t):
    return json.loads((t["actual"] / "acciones_operacionales.json").read_text(encoding="utf-8"))


def _marcas(t):
    return [k for k, p in _registro(t)["previews"].items()
            if p.get("publicacion_iniciada") or p.get("confirmacion_recuperable")]


def _asientos_peso(t):
    ledger = json.loads((t["actual"] / "decisiones_aplicadas.json").read_text(encoding="utf-8"))["aplicaciones"]
    return [a for a in ledger if a.get("campo") == "peso_kg" and a.get("confirmado_por") == "JAVIER_DESKTOP"]


def _peso(t):
    return next(f for f in _filas(t) if f["numero_guia"] == GUIA)["peso_kg"]


def _preview_tarjeta(t, tmp_path):
    b1 = OperadorB1(t["raiz"], usuario="JAVIER_DESKTOP")
    conv = f"revision-{t['peso']}"
    with Sesion(t["raiz"], tmp_path):
        preview = b1.atender(conv, _en(t["peso"], "el peso correcto es 17.510 kg"))
    assert preview["estado"] == "PREVIEW_PENDIENTE", preview
    return b1, conv


# ------------------------------------------------------------ flujo de la tarjeta


def test_503_aislado_al_subir_objeto_se_reintenta_y_la_tarjeta_aplica(tarjetas, nube, tmp_path):  # noqa: F811
    b1, conv = _preview_tarjeta(tarjetas, tmp_path)
    nube.fallar_put = 2  # como el incidente: PUT objeto -> 503 Service Unavailable
    with Sesion(tarjetas["raiz"], tmp_path):
        resultado = b1.atender(conv, _en(tarjetas["peso"], "sí"))
    assert resultado["estado"] == "EJECUTADA", resultado
    assert _peso(tarjetas) == "17510" and len(_asientos_peso(tarjetas)) == 1
    assert not _marcas(tarjetas)
    auditadas = [a for a in _registro(tarjetas)["auditoria"] if a.get("accion") == "DOCUMENTO_CORREGIR_CAMPO"]
    assert [a["resultado"] for a in auditadas] == ["APLICADA"]
    manifiesto = nube.manifiesto()
    assert manifiesto["operacion/actual/analisis_completo_guias.csv"] == ec.sha256_archivo(tarjetas["dataset"])
    assert not [r for r, s in manifiesto.items() if r.startswith(ec.CARPETA_DIARIOS) and s], "sin diarios abiertos"


def test_503_persistente_tras_asentar_deja_marca_y_el_reintento_de_la_tarjeta_la_completa(tarjetas, nube, tmp_path):  # noqa: F811
    """Reproduce el incidente: Cloud cae justo después de registrar el intento
    de reporte (la corrección ya está en dataset y ledger). Luego el PULL sigue
    escribiendo. Al volver Cloud, el «sí» de la misma tarjeta completa la
    publicación: un solo asiento, una sola auditoría, sin reaplicar."""
    b1, conv = _preview_tarjeta(tarjetas, tmp_path)
    nube.fallar_tras = b'"reporte_intento"'
    with pytest.raises(ec.EstadoNoVerificado):
        with Sesion(tarjetas["raiz"], tmp_path):
            b1.atender(conv, _en(tarjetas["peso"], "sí"))
    nube.caido = False
    nube.fallar_tras = None
    nube.cloud.avanzar(3)
    assert _marcas(tarjetas), "publicación interrumpida, como 06c5c060"
    assert len(_asientos_peso(tarjetas)) == 1 and _peso(tarjetas) == "17510"
    capa = CapaAccionesOperacionales(tarjetas["raiz"])
    assert capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": GUIA, "campo": "peso_kg", "valor": "1"},
                              actor="B1", origen="B1")["codigo"] == "PUBLICACION_INCOMPLETA"
    # Otro escritor (el PULL) cambia después la raíz: dataset y estado_operacion.
    with Sesion(tarjetas["raiz"], tmp_path):
        filas = _filas(tarjetas)
        filas.append({**filas[0], "archivo": "mobile/otro/original.jpg", "numero_guia": "599999"})
        with tarjetas["dataset"].open("w", encoding="utf-8-sig", newline="") as archivo:
            w = csv.DictWriter(archivo, fieldnames=list(filas[0]), delimiter=";")
            w.writeheader()
            w.writerows(filas)
        (tarjetas["actual"] / "estado_operacion.json").write_text(json.dumps({"reporte_vigente": "x"}), encoding="utf-8")
    with Sesion(tarjetas["raiz"], tmp_path):
        reintento = b1.atender(conv, _en(tarjetas["peso"], "sí"))
    assert reintento["estado"] == "EJECUTADA", reintento
    assert not _marcas(tarjetas)
    assert len(_asientos_peso(tarjetas)) == 1, "nunca se reaplica"
    auditadas = [a for a in _registro(tarjetas)["auditoria"] if a.get("accion") == "DOCUMENTO_CORREGIR_CAMPO"]
    assert [a["resultado"] for a in auditadas] == ["APLICADA"]
    assert auditadas[0]["resultado_publico"].get("recuperada_tras_corte") is True
    assert "599999" in {f["numero_guia"] for f in _filas(tarjetas)}, "lo del otro escritor se conserva"
    with Sesion(tarjetas["raiz"], tmp_path):
        nueva = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", {"numero_guia": GUIA, "campo": "peso_kg", "valor": "1"},
                                   actor="B1", origen="B1")
    assert nueva["estado"] == "PREVIEW", "B1 vuelve a corregir"
    manifiesto = nube.manifiesto()
    assert not [r for r, s in manifiesto.items() if r.startswith(ec.CARPETA_DIARIOS) and s], "sin diarios abandonados"


def test_asiento_cuyo_valor_cambio_despues_sigue_bloqueado(tarjetas, nube, tmp_path):  # noqa: F811
    b1, conv = _preview_tarjeta(tarjetas, tmp_path)
    nube.fallar_tras = b'"reporte_intento"'
    with pytest.raises(ec.EstadoNoVerificado):
        with Sesion(tarjetas["raiz"], tmp_path):
            b1.atender(conv, _en(tarjetas["peso"], "sí"))
    nube.caido, nube.fallar_tras = False, None
    nube.cloud.avanzar(3)
    with Sesion(tarjetas["raiz"], tmp_path):
        filas = _filas(tarjetas)
        for f in filas:
            if f["numero_guia"] == GUIA:
                f["peso_kg"] = "999"
        with tarjetas["dataset"].open("w", encoding="utf-8-sig", newline="") as archivo:
            w = csv.DictWriter(archivo, fieldnames=list(filas[0]), delimiter=";")
            w.writeheader()
            w.writerows(filas)
    with Sesion(tarjetas["raiz"], tmp_path):
        reintento = b1.atender(conv, _en(tarjetas["peso"], "sí"))
    assert reintento["estado"] != "EJECUTADA" and "ya no está vigente" in json.dumps(reintento, ensure_ascii=False)
    assert _marcas(tarjetas) and _peso(tarjetas) == "999"


# ------------------------------------------------------------ cliente Cloud


def test_confirmacion_con_respuesta_perdida_que_si_quedo_no_se_repite(sin_espera, monkeypatch):
    nube = CloudFalsa()
    lease = {"lease_token": None}
    monkeypatch.setattr(ec.ClienteEstado, "_crudo", lambda c, h, **kw: nube.crudo(c, h, **kw))
    r = nube.json("", "/api/motor/escritor/adquirir", "t", method="POST", body={"escritor_id": "pc", "protocolo": 3})
    lease["lease_token"] = r["lease_token"]
    nube.objetos["a" * 64] = b"x"
    llamadas = []

    def json_(base, ruta, token, **kw):
        if ruta.endswith("/estado/confirmar"):
            llamadas.append(ruta)
            if len(llamadas) == 1:
                nube.json(base, ruta, token, **kw)  # Cloud lo registra...
                raise _transitorio("timed out")      # ...pero la respuesta se pierde
        return nube.json(base, ruta, token, **kw)

    monkeypatch.setattr(eo, "_json", json_)
    cliente = ec.ClienteEstado("https://cloud.test", "t", 5)
    assert cliente.confirmar(lease["lease_token"], 0, [["operacion/actual/x.json", "a" * 64]]) == 1
    assert len(llamadas) == 1 and nube.marca["version"] == 1, "verificado en el manifiesto, no repetido"


def test_confirmacion_que_no_quedo_se_repite_una_vez_por_el_cas(sin_espera, monkeypatch):
    nube = CloudFalsa()
    r = nube.json("", "/api/motor/escritor/adquirir", "t", method="POST", body={"escritor_id": "pc", "protocolo": 3})
    nube.objetos["a" * 64] = b"x"
    llamadas = []

    def json_(base, ruta, token, **kw):
        if ruta.endswith("/estado/confirmar"):
            llamadas.append(ruta)
            if len(llamadas) == 1:
                raise _transitorio()
        return nube.json(base, ruta, token, **kw)

    monkeypatch.setattr(eo, "_json", json_)
    cliente = ec.ClienteEstado("https://cloud.test", "t", 5)
    assert cliente.confirmar(r["lease_token"], 0, [["operacion/actual/x.json", "a" * 64]]) == 1
    assert len(llamadas) == 2 and nube.marca["version"] == 1


def test_errores_firmes_no_se_reintentan_y_los_transitorios_se_acotan(sin_espera, monkeypatch):
    cliente = ec.ClienteEstado("https://cloud.test", "t", 5)
    intentos = []

    def firme(c, h, **kw):
        intentos.append(1)
        raise eo.ErrorEscritorOperativo("HTTP Error 409: Conflict")

    monkeypatch.setattr(ec.ClienteEstado, "_crudo", firme)
    with pytest.raises(eo.ErrorEscritorOperativo):
        cliente.subir("a" * 64, b"x", "lease")
    assert len(intentos) == 1
    intentos.clear()

    def caido(c, h, **kw):
        intentos.append(1)
        raise _transitorio()

    monkeypatch.setattr(ec.ClienteEstado, "_crudo", caido)
    with pytest.raises(eo.ErrorEscritorOperativo):
        cliente.subir("a" * 64, b"x", "lease")
    assert len(intentos) == len(eo.ESPERAS_REINTENTO_SEGUNDOS) + 1


def test_un_503_al_renovar_no_da_el_lease_por_perdido(sin_espera, monkeypatch, tmp_path):
    nube = CloudFalsa()
    fallas = [1]

    def json_(base, ruta, token, **kw):
        if ruta.endswith("/escritor/renovar") and fallas:
            fallas.pop()
            raise eo.ErrorEscritorOperativo("HTTP Error 503", transitorio=True)
        return nube.json(base, ruta, token, **kw)

    monkeypatch.setattr(eo, "_json", json_)
    lease = eo.LeaseEscritorOperativo(base_url="https://cloud.test", token_motor="t", escritor_id="pc",
                                      heartbeat_segundos=0, margen_relevo_segundos=0, ruta_relevo=tmp_path / "r.json")
    assert lease.adquirir()
    assert lease.renovar() and lease.vigente
    lease.cerrar()
