"""Regresión P0.3 (Codex, 01/12): un fallo en la segunda corrección de un
lote de la ficha no debe dejar publicada la primera."""
from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from atlas_core.edicion_ficha_b1 import codificar_lote
from tests.test_edicion_ficha_b1 import entorno, b1, cambio, filas, CONV  # noqa: F401


def test_interrupcion_segundo_cambio_no_publica_parcial(entorno, b1, monkeypatch):  # noqa: F811
    antes = filas(entorno)['500001'].copy()
    texto = codificar_lote([cambio('500001', 'peso_kg', '12000'),
                            cambio('500001', 'hora_entrada_aza', '07:12')])
    assert b1.atender(CONV, texto)['estado'] == 'PREVIEW_PENDIENTE'
    # El lote corre en la copia aislada de la transacción: se intercepta la
    # capa de esa copia (la clase), no sólo la de la raíz.
    ejecutar = CapaAccionesOperacionales.ejecutar
    llamadas = [0]

    def interrumpir(self, *args, **kwargs):
        llamadas[0] += 1
        if llamadas[0] == 2:
            return {'estado': 'FALLIDA', 'codigo': 'CORTE_SIMULADO'}
        return ejecutar(self, *args, **kwargs)

    monkeypatch.setattr(CapaAccionesOperacionales, 'ejecutar', interrumpir)
    resultado = b1.atender(CONV, 'si')
    assert resultado['estado'] == 'FALLIDA'
    assert resultado['resultado']['aplicados'] == 0
    assert filas(entorno)['500001'] == antes
