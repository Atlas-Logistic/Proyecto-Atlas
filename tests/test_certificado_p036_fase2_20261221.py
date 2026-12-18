"""Certificado de la distribución P0-20261221-8D378D7 (P-036 fase 2), sin red."""
from atlas_core import distribucion as d

VERSION = "P0-20261221-8D378D7"


def test_certificado_y_retorno_a106831():
    m, h = d.certificado(VERSION)
    assert h == "8406394aab23f792182e760a0064d5ab0adb156b0dcc95922880bf221a2106eb"
    base, _ = d.certificado("P0-20261220-A106831")
    assert m["fecha"] == "2026-12-21" and "fecha_paquete" not in m
    assert m["commit_motor"] == "8d378d7ed97e9e274a6714817ae4788b9d76f6bb"
    assert m["commit_desktop"] == "c104a0efb9242693ef5ad14443e19959f9f048b6"
    assert m["rama_motor"] == "entrega/p036-fase2-20261221/motor"
    hashes = {x["archivo"]: x["sha256"] for x in m["contenido"]}
    assert hashes["resources/app.asar"].startswith("a57709f4")
    # El puente Python de Desktop no cambia.
    assert hashes["resources/app.asar.unpacked/src/consulta_python.py"] == {
        x["archivo"]: x["sha256"] for x in base["contenido"]}["resources/app.asar.unpacked/src/consulta_python.py"]
    assert m["commit_kit_casa"] == m["equipos"]["CASA"]["commit"] == m["equipos"]["OFICINA"]["commit"]
    assert m["commit_kit_casa"] == "a0d5505eaddd42de2903045fb98a6445caf508e1"
    for equipo in ("CASA", "OFICINA"):
        kit = m["equipos"][equipo]
        assert kit["retorno"]["commit_motor"] == base["commit_motor"] == "a1068315d24f4695139b123cb2d733262152ebe4"
        assert kit["retorno"]["zip"] == base["zip"] and kit["retorno"]["fecha"] == "2026-12-20"
        assert kit["retorno"]["zip"]["sha256"].startswith("f412646f")
        assert kit["actualizar"] == "scripts/migracion_p0/p036_fase2_20261221/actualizar.ps1"
    assert VERSION not in d.SIN_PRUEBA_DE_ARRANQUE


def test_no_altera_certificados_anteriores():
    assert d.CERTIFICADOS["P0-20261220-A106831"][1].startswith("28ee8f85")
    assert d.CERTIFICADOS["P0-20261219-AD3D28A"][1].startswith("e948436b")
    assert d.CERTIFICADOS["P0-20261218-D0DEC55"][1].startswith("62a0aeca")
    assert d.CERTIFICADOS["P0-20261217-B813E0F"][1].startswith("ec439985")
    assert d.CERTIFICADOS["P0-20261216-A9A0342E"][1].startswith("eec89153")
