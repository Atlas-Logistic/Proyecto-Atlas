"""Verificador de la sesión administrativa en Cloud (cloud_verificador) en el registro único."""
from __future__ import annotations

import base64
import copy
import hashlib
import json
from types import SimpleNamespace

import pytest

from atlas_core import identidad as idn
from atlas_core import identidad_cloud as ic
from atlas_core.mobile import hash_password


def _worker_acepta(cuenta: dict, password: str) -> bool:
    """Réplica de verificadorVigente + validarPassword del Worker (src/worker.js)."""
    if not idn.verificador_cloud_vigente(cuenta):
        return False
    algoritmo, iteraciones, sal, digest = cuenta["cloud_verificador"]["hash"].split("$")
    if algoritmo != "pbkdf2_sha256" or not 100_000 <= int(iteraciones) <= 100_000:  # límite de Cloudflare
        return False
    calculado = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.urlsafe_b64decode(sal), int(iteraciones))
    return calculado == base64.urlsafe_b64decode(digest)


@pytest.fixture
def mundo(monkeypatch, tmp_path):
    estado = {"registro": {"version": 1, "empresa_id": "norte", "exigir_identidad": False, "usuarios": [], "auditoria": []},
              "escrituras": 0}
    ctx = SimpleNamespace(empresa_id="norte", cloud_id="cloud-norte", es_mbt=False)
    monkeypatch.setattr(idn, "contexto", lambda: ctx)
    monkeypatch.setattr(idn, "leer_registro", lambda _ctx, ruta=None: copy.deepcopy(estado["registro"]))
    monkeypatch.setattr(idn, "_cuenta_chofer", lambda _ctx, _u: None)
    monkeypatch.setattr(idn, "_dir_sesiones", lambda _t, _c: tmp_path / "sesiones")

    def con_escritor(_ctx, cambio, **_):
        nuevo, resultado = cambio(copy.deepcopy(estado["registro"]))
        estado["registro"] = json.loads(json.dumps(nuevo))
        estado["escrituras"] += 1
        return resultado
    monkeypatch.setattr(idn, "_con_escritor", con_escritor)
    return estado


ADMIN = {"tipo": "empresa", "empresa_id": "norte", "usuario": "norte.admin", "rol": idn.ROL_ADMIN}


def _cuenta(estado, usuario):
    return next(u for u in estado["registro"]["usuarios"] if u["usuario"] == usuario)


def test_crear_agrega_verificador_aceptado_por_el_worker(mundo):
    publica = idn.crear_usuario("norte.sup", "Sup Norte", idn.ROL_SUPERVISOR, "clave-sup-norte-1", sesion=ADMIN)
    cuenta = _cuenta(mundo, "norte.sup")
    assert cuenta["password_hash"].startswith("pbkdf2_sha256$200000$")  # el registro local no se debilita
    assert cuenta["cloud_verificador"]["hash"].startswith("pbkdf2_sha256$100000$")
    assert _worker_acepta(cuenta, "clave-sup-norte-1") and not _worker_acepta(cuenta, "otra-clave-1")
    assert publica["acceso_cloud"] is True
    assert "pbkdf2" not in json.dumps(publica)


@pytest.mark.parametrize("accion, extra", [("desactivar", {}), ("reactivar", {}), ("cambiar_rol", {"rol": idn.ROL_ADMIN})])
def test_modificar_sube_credencial_y_conserva_el_acceso(mundo, accion, extra):
    idn.crear_usuario("norte.sup", "Sup Norte", idn.ROL_SUPERVISOR, "clave-sup-norte-1", sesion=ADMIN)
    idn.modificar_usuario("norte.sup", accion, sesion=ADMIN, **extra)
    cuenta = _cuenta(mundo, "norte.sup")
    assert cuenta["credencial_version"] == 2  # revoca las sesiones Cloud abiertas (claim cv)
    assert cuenta["cloud_verificador"]["credencial_version"] == 2
    assert _worker_acepta(cuenta, "clave-sup-norte-1")


def test_restablecer_reemplaza_el_verificador(mundo):
    idn.crear_usuario("norte.sup", "Sup Norte", idn.ROL_SUPERVISOR, "clave-sup-norte-1", sesion=ADMIN)
    idn.modificar_usuario("norte.sup", "restablecer", password="clave-nueva-norte-2", sesion=ADMIN)
    cuenta = _cuenta(mundo, "norte.sup")
    assert _worker_acepta(cuenta, "clave-nueva-norte-2") and not _worker_acepta(cuenta, "clave-sup-norte-1")


def test_cambio_hecho_por_un_motor_anterior_invalida_el_verificador(mundo):
    """Un Motor sin esta versión restablece (hash nuevo, credencial + 1) sin tocar el verificador."""
    idn.crear_usuario("norte.sup", "Sup Norte", idn.ROL_SUPERVISOR, "clave-sup-norte-1", sesion=ADMIN)
    cuenta = _cuenta(mundo, "norte.sup")
    cuenta.update(password_hash=hash_password("clave-nueva-norte-2"), credencial_version=2)
    assert not _worker_acepta(cuenta, "clave-sup-norte-1")
    cuenta["cloud_verificador"]["credencial_version"] = 2  # aun forzando la versión, la huella no calza
    assert not _worker_acepta(cuenta, "clave-sup-norte-1")
    # Desactivar con un Motor anterior: credencial + 1 sin trasladar -> sin acceso hasta habilitar de nuevo.
    idn.crear_usuario("norte.sup2", "Sup 2", idn.ROL_SUPERVISOR, "clave-sup2-norte-1", sesion=ADMIN)
    otra = _cuenta(mundo, "norte.sup2")
    otra["credencial_version"] = 2
    assert not idn.verificador_cloud_vigente(otra)


def _cuenta_antigua(estado, usuario, rol, password, **extra):
    """Como admin.mbt: creada antes del verificador."""
    estado["registro"]["usuarios"].append({"usuario": usuario, "nombre": usuario, "rol": rol, "activo": True,
                                           "password_hash": hash_password(password), "credencial_version": 1, **extra})


def test_habilitar_cuenta_existente_con_su_propia_contrasena(mundo):
    _cuenta_antigua(mundo, "admin.mbt", idn.ROL_ADMIN, "clave-admin-mbt-1")
    antes = copy.deepcopy(_cuenta(mundo, "admin.mbt"))
    with pytest.raises(idn.ErrorIdentidad) as error:
        idn.habilitar_acceso_cloud("admin.mbt", "clave-erronea-1")
    assert error.value.codigo == "CREDENCIALES_INVALIDAS" and mundo["escrituras"] == 0
    r = idn.habilitar_acceso_cloud("Admin.MBT", "clave-admin-mbt-1")
    cuenta = _cuenta(mundo, "admin.mbt")
    assert r["resultado"] == "HABILITADO" and _worker_acepta(cuenta, "clave-admin-mbt-1")
    # Nada más cambia: ni contraseña, ni rol, ni credencial (no cierra sesiones locales).
    assert {k: v for k, v in cuenta.items() if k != "cloud_verificador"} == antes
    assert mundo["registro"]["auditoria"][-1]["accion"] == "habilitar_acceso_cloud"
    assert mundo["registro"]["auditoria"][-1]["actor"] == "norte:admin.mbt"
    assert idn.habilitar_acceso_cloud("admin.mbt", "clave-admin-mbt-1")["resultado"] == "YA_HABILITADO"
    assert mundo["escrituras"] == 1


@pytest.mark.parametrize("rol, extra", [(idn.ROL_CHOFER, {}), (idn.ROL_SUPERADMIN, {}), (idn.ROL_ADMIN, {"activo": False})])
def test_habilitar_no_aplica_a_choferes_superadmin_ni_inactivos(mundo, rol, extra):
    _cuenta_antigua(mundo, "cuenta.x", rol, "clave-cuenta-x-1", **extra)
    with pytest.raises(idn.ErrorIdentidad) as error:
        idn.habilitar_acceso_cloud("cuenta.x", "clave-cuenta-x-1")
    assert error.value.codigo == "CREDENCIALES_INVALIDAS" and mundo["escrituras"] == 0


def test_habilitar_espera_tras_cinco_fallos(mundo):
    _cuenta_antigua(mundo, "admin.mbt", idn.ROL_ADMIN, "clave-admin-mbt-1")
    codigos = []
    for _ in range(6):
        with pytest.raises(idn.ErrorIdentidad) as error:
            idn.habilitar_acceso_cloud("admin.mbt", "clave-erronea-1")
        codigos.append(error.value.codigo)
    assert codigos[-1] == "DEMASIADOS_INTENTOS"


def test_cliente_cloud_avisa_cuenta_no_habilitada_sin_llamar_a_cloud(mundo, monkeypatch):
    _cuenta_antigua(mundo, "admin.mbt", idn.ROL_ADMIN, "clave-admin-mbt-1")
    monkeypatch.setattr(ic, "_pedir", lambda *a, **k: pytest.fail("no debe llamar a Cloud"))
    with pytest.raises(idn.ErrorIdentidad) as error:
        ic.iniciar_sesion_cloud("admin.mbt", "clave-admin-mbt-1")
    assert error.value.codigo == "ACCESO_CLOUD_NO_HABILITADO"


def test_cliente_cloud_exige_https_y_resuelve_la_empresa(monkeypatch):
    monkeypatch.setenv("ATLAS_CLOUD_MOBILE_URL", "http://127.0.0.1:1")
    with pytest.raises(idn.ErrorIdentidad) as error:
        ic.url_base()
    assert error.value.codigo == "CLOUD_SIN_HTTPS"
    assert ic.empresa_cloud(SimpleNamespace(cloud_id=None, es_mbt=True)) == "empresa-prueba-javier"
    assert ic.empresa_cloud(SimpleNamespace(cloud_id="cloud-norte", es_mbt=False)) == "cloud-norte"
    assert ic.empresa_cloud(SimpleNamespace(cloud_id=None, es_mbt=False)) == ""


def test_cliente_cuentas_mobile_rutas_y_cuerpos(monkeypatch):
    llamadas = []
    monkeypatch.setattr(ic, "empresa_cloud", lambda ctx=None: "cloud norte")
    monkeypatch.setattr(ic, "_pedir", lambda metodo, ruta, **k: llamadas.append((metodo, ruta, k)) or {"ok": True})
    monkeypatch.setenv(ic.VARIABLE_SESION_CLOUD, "tok")
    ic.crear_usuario_mobile_cloud("luis.norte", "12.345.678-5", "clave-luis-1")
    ic.modificar_usuario_mobile_cloud("id/1", "deshabilitar")
    ic.modificar_usuario_mobile_cloud("id-2", "contrasena", "clave-nueva-1")
    assert llamadas == [
        ("POST", "/api/admin/empresas/cloud%20norte/usuarios-mobile",
         {"token": "tok", "cuerpo": {"nombre_usuario": "luis.norte", "chofer_id": "12.345.678-5", "password": "clave-luis-1"}}),
        ("POST", "/api/admin/empresas/cloud%20norte/usuarios-mobile/id%2F1/deshabilitar", {"token": "tok", "cuerpo": {}}),
        ("POST", "/api/admin/empresas/cloud%20norte/usuarios-mobile/id-2/contrasena", {"token": "tok", "cuerpo": {"password": "clave-nueva-1"}}),
    ]
    with pytest.raises(idn.ErrorIdentidad):
        ic.modificar_usuario_mobile_cloud("id-2", "borrar")
    monkeypatch.delenv(ic.VARIABLE_SESION_CLOUD)
    with pytest.raises(idn.ErrorIdentidad) as error:
        ic.crear_usuario_mobile_cloud("luis.norte", "12.345.678-5", "clave-luis-1")
    assert error.value.codigo == "SIN_SESION"
