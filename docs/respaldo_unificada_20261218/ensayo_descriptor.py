"""Ensayo del arranque en Git temporal y recursos sintéticos. Sin acceso a Cloud."""
from unittest.mock import patch

import pytest
from tests import test_actualizacion_atlas as modelo


@pytest.mark.parametrize("sede", ["CASA", "OFICINA"])
@pytest.mark.parametrize("escenario", ["ausente", "sin_red", "igual", "anterior", "solo_motor"])
def test_descriptor(sede, escenario):
    caso = modelo.Actualizacion()
    caso.setUp()
    try:
        app = caso.actualizador()
        inicial = caso.instalado()
        paquete_base = modelo.aa.empaquetar_desktop(caso.recursos)
        caso.cliente.publicar("nuevo", caso.c2, paquete=caso.paquete)
        assert app.actualizar()["estado"] == "ACTUALIZADA"
        nuevo = caso.instalado()
        assert nuevo[:2] == (caso.c2, caso.asar_v2)
        if escenario == "ausente":
            caso.cliente.archivos.clear()
            assert app.actualizar()["estado"] == "SIN_VERSION_PUBLICADA"
        elif escenario == "sin_red":
            with patch.object(caso.cliente, "manifiesto", side_effect=OSError("sin red")):
                assert app.actualizar()["estado"] == "SIN_VERIFICAR"
        elif escenario == "igual":
            assert app.actualizar()["estado"] == "AL_DIA"
        else:
            caso.cliente.publicar("anterior", caso.c1,
                                  paquete=paquete_base if escenario == "anterior" else None)
            assert app.actualizar()["estado"] == "ACTUALIZADA"
            esperado = inicial if escenario == "anterior" else (caso.c1, *nuevo[1:])
            assert caso.instalado() == esperado
            return
        assert caso.instalado() == nuevo
    finally:
        caso.tearDown()
