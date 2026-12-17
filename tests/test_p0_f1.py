"""Pruebas nuevas de la separación entre fecha del certificado y ZIP."""
import pytest

from atlas_core import distribucion as d
from tests.test_distribucion import remoto  # noqa: F401


def test_f1_anclajes_y_retornos():
    anterior, h = d.certificado("P0-20261216-A9A0342E")
    assert h == "eec8915371570d12a750fae54f5f3b6cf8eb82e863c6c7e452084a386c63f281"
    m, _ = d.certificado("P0-20261217-B813E0F")
    assert m["fecha_paquete"] == anterior["fecha"] < m["fecha"]
    assert m["commit_motor"] != anterior["commit_motor"]
    for clave in ("commit_desktop", "zip", "contenido", "drive_id", "nivel_custodia_minimo"):
        assert m[clave] == anterior[clave]
    for equipo, kit in m["equipos"].items():
        assert all(v == anterior[k] for k, v in kit["retorno"].items())
        assert kit["archivo_retorno"]["archivo"] == f"retorno-{equipo}.zip"


def test_f1_fechas_independientes(remoto, monkeypatch):
    remoto.m["fecha_paquete"] = "2026-12-15"
    remoto.fijar()
    lecturas = []
    def descargar(i, fecha, nombre):
        lecturas.append((i, fecha))
        return remoto.drive[i]
    monkeypatch.setattr(d, "descargar", descargar)
    d.validar_candidato("v2", manifiesto_drive="manifiesto")
    assert lecturas == [("manifiesto", "2026-12-16"), ("2", "2026-12-15"),
                        ("1", "2026-12-16"), ("3", "2026-12-16")]


@pytest.mark.parametrize("fecha", ["2026-12-17", "../otro", None])
def test_f1_rechaza_fecha_invalida(remoto, fecha):
    remoto.m["fecha_paquete"] = fecha
    remoto.fijar()
    with pytest.raises(d.aa.ErrorActualizacion, match="fecha del paquete"):
        d.validar_candidato("v2")
