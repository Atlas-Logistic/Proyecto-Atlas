from tests.test_edicion_ficha_b1 import entorno, b1, cambio, filas, CONV
from atlas_core.edicion_ficha_b1 import codificar_lote


def test_interrupcion_segundo_cambio_no_publica_parcial(entorno, b1, monkeypatch):
    antes = filas(entorno)['500001'].copy()
    texto = codificar_lote([cambio('500001', 'peso_kg', '12000'),
                           cambio('500001', 'hora_entrada_aza', '07:12')])
    assert b1.atender(CONV, texto)['estado'] == 'PREVIEW_PENDIENTE'
    ejecutar = b1.capa.ejecutar
    llamadas = [0]

    def interrumpir(*args, **kwargs):
        llamadas[0] += 1
        if llamadas[0] == 2:
            return {'estado': 'FALLIDA', 'codigo': 'CORTE_SIMULADO'}
        return ejecutar(*args, **kwargs)

    monkeypatch.setattr(b1.capa, 'ejecutar', interrumpir)
    resultado = b1.atender(CONV, 'si')
    assert resultado['estado'] == 'FALLIDA'
    assert resultado['resultado']['aplicados'] == 0
    assert filas(entorno)['500001'] == antes
