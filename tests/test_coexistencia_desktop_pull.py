"""P0 coexistencia Desktop-PULL: el operador que espera el turno registra una
solicitud; PULL la atiende en puntos seguros sin perder ni duplicar envíos.

Procesos REALES para el bloqueo del sistema operativo; Worker simulado
(semántica D1) y OCR simulado para la pasada. Nunca G:, Cloud real ni OCR."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from atlas_core import desktop_operacion as do
from atlas_core import exclusion_local as el
from tests.test_cloud_mobile_recepcion_intercalada import LEASE_SEGUNDOS, Entorno

MOTOR = Path(__file__).resolve().parents[1]
A, B, C = (f"envio-{letra}-0001" for letra in "abc")


@pytest.fixture(autouse=True)
def local_aislado(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    return tmp_path / "local"


def _proceso(tmp_path: Path, codigo: str) -> subprocess.Popen:
    listo = tmp_path / f"listo-{time.monotonic_ns()}"
    script = (
        "import sys, time, pathlib; sys.path.insert(0, r'%s')\n"
        "from atlas_core import exclusion_local as el\n%s\n"
        "pathlib.Path(r'%s').write_text('ok')\ntime.sleep(120)\n" % (MOTOR, codigo, listo))
    p = subprocess.Popen([sys.executable, "-c", script], env={**__import__("os").environ})
    fin = time.monotonic() + 30
    while not listo.exists():
        assert p.poll() is None and time.monotonic() < fin, "el proceso auxiliar no quedó listo"
        time.sleep(0.05)
    return p


def _matar(p: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    p.wait(timeout=30)


# ------------------------------------------------------------ solicitud

def test_solicitud_visible_para_otro_proceso_y_retirada_al_morir(tmp_path):
    raiz = tmp_path / "raiz"
    assert not el.hay_solicitud_turno(raiz)
    p = _proceso(tmp_path, f"s = el.SolicitudTurno(r'{raiz}'); assert s.registrar()")
    try:
        assert el.hay_solicitud_turno(raiz)
        assert not el.hay_solicitud_turno(tmp_path / "otra")  # por raíz
    finally:
        _matar(p)
    # Operador caído: el sistema operativo retira la solicitud; PULL no queda detenido.
    assert not el.hay_solicitud_turno(raiz)


def test_solicitud_retirada_explicitamente_y_consulta_no_la_roba(tmp_path):
    raiz = tmp_path / "raiz"
    solicitud = el.SolicitudTurno(raiz)
    assert solicitud.registrar() and solicitud.registrar()  # idempotente
    for _ in range(20):  # consultar no retira ni toma la solicitud
        assert el.hay_solicitud_turno(raiz)
    assert solicitud.registrada
    solicitud.retirar()
    assert not el.hay_solicitud_turno(raiz)
    solicitud.retirar()  # idempotente


def test_dueno_turno_identifica_al_proceso(tmp_path):
    raiz = tmp_path / "raiz"
    assert el.dueno_turno(raiz) is None
    turno = el.TurnoEscritura(raiz)
    assert turno.adquirir()
    try:
        assert el.dueno_turno(raiz)["pid"] == __import__("os").getpid()
    finally:
        turno.soltar()
    assert el.dueno_turno(raiz) is None


# ------------------------------------------------------ espera de Desktop

class _EscritorLocalOcupado:
    """Turno local ocupado durante `intentos` intentos."""

    def __init__(self, intentos: int, alcanzar=None) -> None:
        self.pendientes, self.intentos, self.ocupado, self.motivo = intentos, 0, False, ""
        self.alcanzar = alcanzar

    def adquirir(self) -> bool:
        self.intentos += 1
        if self.alcanzar is not None:
            self.alcanzar(self)
        if self.pendientes:
            self.pendientes -= 1
            self.ocupado, self.motivo = True, el.CODIGO_OCUPADO
            return False
        self.ocupado, self.motivo = False, ""
        return True


def _reloj(monkeypatch):
    ahora = [0.0]
    monkeypatch.setattr(do, "_reloj", lambda: ahora[0])
    monkeypatch.setattr(do, "_dormir", lambda s: ahora.__setitem__(0, ahora[0] + s))
    return ahora


def test_desktop_registra_solicitud_mientras_espera_y_la_retira(tmp_path, monkeypatch):
    raiz = tmp_path / "raiz"
    _reloj(monkeypatch)
    vistas = []
    escritor = _EscritorLocalOcupado(5, alcanzar=lambda e: vistas.append(el.hay_solicitud_turno(raiz)))
    assert do._adquirir_con_espera(escritor, raiz)
    assert vistas[0] is False and all(vistas[1:])  # registrada tras el primer rechazo
    assert not el.hay_solicitud_turno(raiz)  # retirada al obtener el turno


def test_desktop_espera_la_cesion_de_pull_mas_alla_de_la_cota_general(tmp_path, monkeypatch):
    raiz = tmp_path / "raiz"
    ahora = _reloj(monkeypatch)
    monkeypatch.setattr(do, "_dueno_es_pull", lambda _r: True)
    escritor = _EscritorLocalOcupado(300)  # PULL termina un envío en curso (~5 min)
    assert do._adquirir_con_espera(escritor, raiz)
    assert ahora[0] == 300 * do.INTERVALO_TURNO_LOCAL_SEGUNDOS > do.ESPERA_ESCRITOR_OCUPADO_SEGUNDOS


def test_desktop_nunca_espera_indefinidamente(tmp_path, monkeypatch):
    raiz = tmp_path / "raiz"
    ahora = _reloj(monkeypatch)
    monkeypatch.setattr(do, "_dueno_es_pull", lambda _r: True)
    assert not do._adquirir_con_espera(_EscritorLocalOcupado(10 ** 6), raiz)
    assert ahora[0] == do.ESPERA_CESION_PULL_SEGUNDOS
    assert not el.hay_solicitud_turno(raiz)
    ahora[0] = 0.0
    monkeypatch.setattr(do, "_dueno_es_pull", lambda _r: False)  # otro dueño: cota anterior
    assert not do._adquirir_con_espera(_EscritorLocalOcupado(10 ** 6), raiz)
    assert ahora[0] == do.ESPERA_ESCRITOR_OCUPADO_SEGUNDOS


def test_dueno_es_pull_por_linea_de_comando(tmp_path, monkeypatch):
    raiz = tmp_path / "raiz"
    monkeypatch.setattr(sys, "argv", [r"C:\Atlas\Proyecto-Atlas\sincronizar_mobile_cloud.py", "--raiz-atlas"])
    turno = el.TurnoEscritura(raiz)
    assert turno.adquirir()
    try:
        assert do._dueno_es_pull(raiz)
    finally:
        turno.soltar()
    monkeypatch.setattr(sys, "argv", [r"C:\Atlas\Proyecto-Atlas\desktop_operacion_cli.py"])
    assert turno.adquirir()
    try:
        assert not do._dueno_es_pull(raiz)
    finally:
        turno.soltar()


# ------------------------------------------------------ pasada PULL

def _ejecutar_pull(raiz, monkeypatch, fases: list[str], fabrica=None):
    import sincronizar_mobile_cloud as smc

    def fase(nombre):
        def paso(*_a, **k):
            fases.append(nombre)
            if nombre == "envios":
                assert callable(k.get("debe_ceder"))
                return {"confirmados": [], "cedido": bool(k["debe_ceder"]())}
            return {"ok": True}
        return paso

    for nombre, funcion in [("envios", "sincronizar_envios_cloud"), ("licencias", "sincronizar_licencias_cloud"),
                            ("extraccion", "extraer_licencias_pendientes"),
                            ("patentes", "identificar_patentes_documentos"),
                            ("vencimientos", "extraer_vencimientos_vehiculos"),
                            ("asignaciones", "publicar_asignaciones_cloud")]:
        monkeypatch.setattr(smc, funcion, fase(nombre))
    monkeypatch.delenv("ATLAS_PULL_AUTORIZACION", raising=False)

    class Escritor:
        vigente = True
        abierto = False

        def __init__(self, **_k):
            Escritor.abierto = True

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            pass

        def adquirir(self):
            return True

    repositorio = type("Repositorio", (), {"raiz_atlas": raiz})()
    resultado = smc.ejecutar_pull_con_escritor(
        base_url="https://cloud.falsa", token_motor="x", consumidor="pc", repositorio=repositorio, timeout=1,
        procesar=True, dataset=None, carpeta_catalogos=None, fabrica_escritor=fabrica or Escritor)
    return resultado, Escritor


def test_pull_no_inicia_ni_pide_lease_con_operador_esperando(tmp_path, monkeypatch):
    raiz = tmp_path / "raiz"
    fases: list[str] = []
    with el.SolicitudTurno(raiz) as solicitud:
        assert solicitud.registrar()
        resultado, escritor = _ejecutar_pull(raiz, monkeypatch, fases)
    assert resultado["escritor_operativo"] == "CEDIDO" and fases == [] and not escritor.abierto


def test_pull_cede_entre_fases_y_omite_las_siguientes(tmp_path, monkeypatch):
    raiz = tmp_path / "raiz"
    fases: list[str] = []
    solicitud = el.SolicitudTurno(raiz)
    import sincronizar_mobile_cloud as smc
    resultado, _ = _ejecutar_pull(raiz, monkeypatch, fases)
    assert fases == ["envios", "licencias", "extraccion", "patentes", "vencimientos", "asignaciones"]
    assert "cedido_a_operador" not in resultado

    fases.clear()
    licencias = smc.sincronizar_licencias_cloud

    def licencias_y_llega_operador(*a, **k):
        salida = licencias(*a, **k)
        solicitud.registrar()  # el operador llega durante esta fase
        return salida

    monkeypatch.setattr(smc, "sincronizar_licencias_cloud", licencias_y_llega_operador)
    try:
        repositorio = type("Repositorio", (), {"raiz_atlas": raiz})()
        resultado = smc.ejecutar_pull_con_escritor(
            base_url="https://cloud.falsa", token_motor="x", consumidor="pc", repositorio=repositorio, timeout=1,
            procesar=True, dataset=None, carpeta_catalogos=None,
            fabrica_escritor=type("E", (), {"vigente": True, "__init__": lambda s, **k: None,
                                             "__enter__": lambda s: s, "__exit__": lambda s, *a: None,
                                             "adquirir": lambda s: True}))
    finally:
        solicitud.retirar()
    assert fases == ["envios", "licencias"]
    assert resultado["cedido_a_operador"] == {"fase": "extraccion_licencias"}


def test_main_cedido_es_estado_normal(monkeypatch, capsys):
    import sincronizar_mobile_cloud as smc
    monkeypatch.setattr(smc, "ejecutar_pull_con_escritor",
                        lambda **_k: {"escritor_operativo": "CEDIDO", "motivo": "SOLICITUD_OPERADOR",
                                      "encontrados": 0, "confirmados": []})
    monkeypatch.setattr(smc, "resolver_raiz_atlas", lambda _r: Path("C:/raiz-prueba"))
    monkeypatch.setattr("atlas_core.aislamiento_empresas.exigir_raiz_de_proceso", lambda _r: None)
    monkeypatch.setattr(smc, "leer_estado_operacion", lambda **_k: {})
    monkeypatch.setattr(sys, "argv", ["sincronizar_mobile_cloud.py", "--token", "x"])
    smc.main()  # sin SystemExit(1)
    assert json.loads(capsys.readouterr().out)["escritor_operativo"] == "CEDIDO"


# -------------------------------------- cesión entre envíos (sin pérdida)

def test_cede_tras_confirmar_el_envio_en_curso_y_el_resto_se_procesa_despues(tmp_path, monkeypatch):
    entorno = Entorno(tmp_path / "raiz", monkeypatch)
    for envio_id in (A, B, C):
        entorno.worker.agregar(envio_id)
    operador = {"esperando": False}
    entorno.durante_ocr[A] = lambda: operador.update(esperando=True)  # llega a mitad del OCR de A

    resultado = cloud_pull(entorno, debe_ceder=lambda: operador["esperando"])

    assert resultado["cedido"] is True
    assert resultado["confirmados"] == [A]  # A termina y se confirma: nunca a medias
    assert entorno.ocr == [A]
    assert entorno.checkpoint(A) == "RECONCILIADO"
    assert entorno.worker.envios[B]["estado"] != "COMPLETADO"
    assert resultado["reconciliacion_bandeja"] is None

    # Operador atendido; ciclo siguiente tras vencer los leases no confirmados.
    operador["esperando"] = False
    entorno.worker.ahora += LEASE_SEGUNDOS + 1
    segundo = cloud_pull(entorno, debe_ceder=lambda: operador["esperando"])
    assert sorted(segundo["confirmados"]) == [B, C] and segundo["cedido"] is False
    assert sorted(entorno.ocr) == [A, B, C]  # un OCR por envío
    assert [e for e, _t in entorno.worker.confirmaciones] .count(A) == 1
    assert all(entorno.worker.envios[e]["estado"] == "COMPLETADO" for e in (A, B, C))


def test_operador_esperando_antes_de_recibir_no_toma_leases(tmp_path, monkeypatch):
    entorno = Entorno(tmp_path / "raiz", monkeypatch)
    entorno.worker.agregar(A)
    resultado = cloud_pull(entorno, debe_ceder=lambda: True)
    assert resultado["cedido"] is True and resultado["leaseados"] == [] and entorno.ocr == []
    assert entorno.worker.envios[A]["estado"] == "PENDIENTE"


def test_fallo_del_aviso_de_cesion_no_corta_la_pasada(tmp_path, monkeypatch):
    entorno = Entorno(tmp_path / "raiz", monkeypatch)
    entorno.worker.agregar(A)

    def roto():
        raise OSError("aviso no disponible")

    resultado = cloud_pull(entorno, debe_ceder=roto)
    assert resultado["confirmados"] == [A] and resultado["cedido"] is False


def cloud_pull(entorno: Entorno, *, debe_ceder):
    from atlas_core import cloud_mobile_sync_cliente as cloud
    return cloud.sincronizar_envios_cloud(
        base_url="https://cloud.test", token_motor="t", consumidor="motor-prueba", repositorio=entorno.repo,
        timeout=1, procesar=True, dataset=None, carpeta_catalogos=None, lease_heartbeat_segundos=0,
        debe_ceder=debe_ceder)
