"""Certificado de la distribución unificada 20261218 (sin red)."""
from atlas_core import distribucion as d

VERSION = "P0-20261218-D0DEC55"


def test_unificada_certificado_y_retorno_f1():
    m, h = d.certificado(VERSION)
    assert h == "62a0aecaac94faf5d8a5058c2ad650adc6a87b091d3e2db0052d6004bed30922"
    f1, _ = d.certificado("P0-20261217-B813E0F")
    assert m["fecha"] == "2026-12-18" and "fecha_paquete" not in m
    assert m["commit_motor"] == "d0dec552940de56372c19286faa3b925ea2f1075"
    assert m["commit_desktop"] == "16b3bf074fe8baa6570927ed272e5ee13f513fcd"
    assert {x["archivo"]: x["sha256"][:8] for x in m["contenido"]} == {
        "resources/app.asar": "d6bfafe0", "resources/app.asar.unpacked/src/consulta_python.py": "36b58bd4"}
    assert m["commit_kit_casa"] == m["equipos"]["CASA"]["commit"] == m["equipos"]["OFICINA"]["commit"]
    for equipo in ("CASA", "OFICINA"):
        kit = m["equipos"][equipo]
        # Mismo retorno que F1: la base instalada en ambos equipos (2dfb400 + A9A0342E).
        assert kit["retorno"] == f1["equipos"][equipo]["retorno"]
        assert kit["archivo_retorno"] == f1["equipos"][equipo]["archivo_retorno"]
        assert (kit["retorno"]["commit_motor"], kit["retorno"]["commit_desktop"]) != (m["commit_motor"], m["commit_desktop"])
        assert kit["actualizar"].startswith("scripts/migracion_p0/unificada_20261218/")


def test_unificada_no_altera_certificados_anteriores():
    assert d.CERTIFICADOS["P0-20261217-B813E0F"][1].startswith("ec439985")
    assert d.CERTIFICADOS["P0-20261216-A9A0342E"][1].startswith("eec89153")
