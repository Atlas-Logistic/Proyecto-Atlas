"""Certificado de la distribución del lanzador P0-20261219-AD3D28A (sin red)."""
from atlas_core import distribucion as d

VERSION = "P0-20261219-AD3D28A"


def test_lanzador_certificado_y_retorno_d0dec55():
    m, h = d.certificado(VERSION)
    assert h == "e948436bc9d7cfef8169299355c9e936789c325f38d477a5a834dd97b2cce76a"
    base, _ = d.certificado("P0-20261218-D0DEC55")
    assert (m["fecha"], m["fecha_paquete"]) == ("2026-12-19", "2026-12-18")
    assert m["commit_motor"] == "ad3d28a63b83f3722749e13804634a4fcc75c8a8"
    # Mismo Desktop que D0DEC55: ZIP, contenido y Drive del ZIP reutilizados.
    for campo in ("commit_desktop", "zip", "contenido", "drive_id", "rama_desktop", "desktop"):
        assert m[campo] == base[campo]
    assert m["commit_kit_casa"] == m["equipos"]["CASA"]["commit"] == m["equipos"]["OFICINA"]["commit"]
    for equipo in ("CASA", "OFICINA"):
        kit = m["equipos"][equipo]
        assert kit["retorno"]["commit_motor"] == base["commit_motor"]
        assert kit["retorno"]["zip"] == base["zip"] and kit["retorno"]["fecha"] == "2026-12-18"
        assert kit["actualizar"] == "scripts/migracion_p0/lanzador_20261219/actualizar.ps1"
    assert VERSION not in d.SIN_PRUEBA_DE_ARRANQUE


def test_lanzador_no_altera_certificados_anteriores():
    assert d.CERTIFICADOS["P0-20261218-D0DEC55"][1].startswith("62a0aeca")
    assert d.CERTIFICADOS["P0-20261217-B813E0F"][1].startswith("ec439985")
    assert d.CERTIFICADOS["P0-20261216-A9A0342E"][1].startswith("eec89153")
