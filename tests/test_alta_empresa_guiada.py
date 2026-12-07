"""Alta guiada: registro del token en el secreto del Worker sin perder empresas e identificador sugerido.

El orquestador (alta_empresa.py) no importa atlas_core; aquí se prueba su lógica
con un `secreto` simulado (nunca wrangler ni Cloudflare). El flujo completo está
en scripts/validacion_multiempresa/validar_alta_guiada.py.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import pytest

import alta_empresa as ae_alta

HUELLA = "a" * 64


class Cloudflare:
    """Secreto simulado: lo que `wrangler secret list|put` vería y haría."""

    def __init__(self, existe: bool = False, falla_put: bool = False) -> None:
        self.existe, self.falla_put, self.puestos = existe, falla_put, []

    def __call__(self, accion: str, entrada: str | None = None) -> subprocess.CompletedProcess:
        if accion == "list":
            nombres = [{"name": "CLOUD_MOTOR_AUTH_SECRET"}] + ([{"name": ae_alta.SECRETO_WORKER}] if self.existe else [])
            return subprocess.CompletedProcess([], 0, json.dumps(nombres), "")
        if accion == "put":
            if self.falla_put:
                return subprocess.CompletedProcess([], 1, "", "Authentication error")
            self.puestos.append(json.loads(entrada))
            self.existe = True
            return subprocess.CompletedProcess([], 0, "Success", "")
        raise AssertionError(accion)


def alta(tmp_path: Path, nube: Cloudflare) -> ae_alta.Alta:
    a = object.__new__(ae_alta.Alta)
    a.args = argparse.Namespace(espera_cloud=0)
    a.guiado = False
    a.plan = {"cloud_id": "cloud-andes"}
    a.raiz_mbt = tmp_path / "drive" / "Atlas"
    a.secreto = nube
    a.paso_motor = lambda paso, *x, **y: {"estado": "YA_ESTABA"}
    return a


def mapa(tmp_path: Path) -> dict:
    ruta = tmp_path / "drive" / "Atlas_plataforma" / "cloud_motor_tokens.json"
    return json.loads(ruta.read_text(encoding="utf-8"))["tokens"] if ruta.is_file() else None


def test_primer_registro_crea_mapa_y_secreto(tmp_path):
    nube = Cloudflare()
    r = alta(tmp_path, nube).registrar_cloud({HUELLA: "cloud-andes"})
    assert r["estado"] == "HECHO"
    assert nube.puestos == [{HUELLA: "cloud-andes"}] and mapa(tmp_path) == {HUELLA: "cloud-andes"}


def test_conserva_las_empresas_del_mapa(tmp_path):
    previo = {"b" * 64: "cloud-cordillera"}
    ruta = tmp_path / "drive" / "Atlas_plataforma" / "cloud_motor_tokens.json"
    ruta.parent.mkdir(parents=True)
    ruta.write_text(json.dumps({"version": 1, "tokens": previo}), encoding="utf-8")
    nube = Cloudflare(existe=True)
    assert alta(tmp_path, nube).registrar_cloud({HUELLA: "cloud-andes"})["estado"] == "HECHO"
    assert nube.puestos == [{**previo, HUELLA: "cloud-andes"}]


def test_secreto_existente_sin_mapa_no_se_toca(tmp_path):
    nube = Cloudflare(existe=True)
    r = alta(tmp_path, nube).registrar_cloud({HUELLA: "cloud-andes"})
    assert (r["estado"], r["codigo"]) == ("PENDIENTE", "SECRETO_SIN_RESPALDO")
    assert nube.puestos == [] and mapa(tmp_path) is None


def test_el_mapa_se_escribe_antes_que_el_secreto(tmp_path):
    """Si Cloudflare rechaza el put, el mapa ya tiene la huella: el próximo intento la incluye."""
    nube = Cloudflare(falla_put=True)
    r = alta(tmp_path, nube).registrar_cloud({HUELLA: "cloud-andes"})
    assert (r["estado"], r["codigo"]) == ("PENDIENTE", "CLOUDFLARE_NO_ACEPTO")
    assert mapa(tmp_path) == {HUELLA: "cloud-andes"}


def test_huella_de_otra_empresa_se_rechaza(tmp_path):
    ruta = tmp_path / "drive" / "Atlas_plataforma" / "cloud_motor_tokens.json"
    ruta.parent.mkdir(parents=True)
    ruta.write_text(json.dumps({"version": 1, "tokens": {HUELLA: "cloud-otra"}}), encoding="utf-8")
    nube = Cloudflare(existe=True)
    r = alta(tmp_path, nube).registrar_cloud({HUELLA: "cloud-andes"})
    assert (r["estado"], r["codigo"]) == ("ERROR", "HUELLA_DE_OTRA_EMPRESA") and nube.puestos == []


@pytest.mark.parametrize("nombre, esperado", [
    ("Transportes Andes", "transportes-andes"),
    ("Transportes Ñuñoa & Cía.", "transportes-nunoa-cia"),
    ("  Logística   Sur  S.A. ", "logistica-sur-s-a"),
])
def test_identificador_sugerido(nombre, esperado):
    sugerido = ae_alta._sugerir_id(nombre)
    assert sugerido == esperado and ae_alta.PATRON_ID.fullmatch(sugerido)
