"""Certificado de la distribución P0-20261220-A106831 (guías invisibles, P-036), sin red."""
from atlas_core import distribucion as d

VERSION = "P0-20261220-A106831"


def test_certificado_y_retorno_ad3d28a():
    m, h = d.certificado(VERSION)
    assert h == "28ee8f855b6dd98cd40c960954b7eb7f0d9fe9a75237b06909f072365310f500"
    base, _ = d.certificado("P0-20261219-AD3D28A")
    assert m["fecha"] == "2026-12-20" and "fecha_paquete" not in m
    assert m["commit_motor"] == "a1068315d24f4695139b123cb2d733262152ebe4"
    assert m["commit_desktop"] == "2b72f68389727f911485164260be74902cfe3c2a"
    hashes = {x["archivo"]: x["sha256"] for x in m["contenido"]}
    assert hashes["resources/app.asar"].startswith("e9f14749")
    # El puente Python de Desktop no cambia.
    assert hashes["resources/app.asar.unpacked/src/consulta_python.py"] == {
        x["archivo"]: x["sha256"] for x in base["contenido"]}["resources/app.asar.unpacked/src/consulta_python.py"]
    assert m["commit_kit_casa"] == m["equipos"]["CASA"]["commit"] == m["equipos"]["OFICINA"]["commit"]
    for equipo in ("CASA", "OFICINA"):
        kit = m["equipos"][equipo]
        assert kit["retorno"]["commit_motor"] == base["commit_motor"]
        assert kit["retorno"]["zip"] == base["zip"] and kit["retorno"]["fecha"] == "2026-12-18"
        assert kit["actualizar"] == "scripts/migracion_p0/p0_invisibles_20261220/actualizar.ps1"
    assert VERSION not in d.SIN_PRUEBA_DE_ARRANQUE


def test_no_altera_certificados_anteriores():
    assert d.CERTIFICADOS["P0-20261219-AD3D28A"][1].startswith("e948436b")
    assert d.CERTIFICADOS["P0-20261218-D0DEC55"][1].startswith("62a0aeca")
    assert d.CERTIFICADOS["P0-20261217-B813E0F"][1].startswith("ec439985")
    assert d.CERTIFICADOS["P0-20261216-A9A0342E"][1].startswith("eec89153")
