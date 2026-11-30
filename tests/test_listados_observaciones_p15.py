"""P1.5: listados de viajes con observaciones (integración de be858f4) y rango
de fechas con meses por nombre («del 15 de octubre al 25 de noviembre»)."""
from datetime import date

import pytest

from atlas_core.consulta_adicionales import indexar_observaciones
from atlas_core.consultas_atlas import COLUMNA_OBSERVACIONES_LINEAS, COLUMNA_OBSERVACIONES_TEXTO, normalizar_texto_atlas
from atlas_core.interpretador_consultas import _filtros_periodo
from atlas_core.soporte_consultas import _filas_viaje_con_observacion, _fila_viaje

ANIO = str(date.today().year)


@pytest.mark.parametrize("texto,desde,hasta", [
    ("VIAJES DE LUIS VARAS DEL 15 DE OCTUBRE AL 25 DE NOVIEMBRE", f"{ANIO}-10-15", f"{ANIO}-11-25"),
    ("VIAJES DEL 15 AL 25 DE NOVIEMBRE", f"{ANIO}-11-15", f"{ANIO}-11-25"),
    ("VIAJES DESDE EL 1 DE OCTUBRE DE 2026 HASTA EL 30 DE NOVIEMBRE DE 2026", "2026-10-01", "2026-11-30"),
    ("VIAJES ENTRE EL 2 DE SEPTIEMBRE Y EL 9 DE SEPTIEMBRE 2026", "2026-09-02", "2026-09-09"),
    ("VIAJES DEL 15/10 AL 25/11", f"{ANIO}-10-15", f"{ANIO}-11-25"),
])
def test_rango_con_meses_por_nombre(texto, desde, hasta):
    assert _filtros_periodo(normalizar_texto_atlas(texto)) == {"fecha_desde": desde, "fecha_hasta": hasta}


def test_mes_suelto_sigue_siendo_el_mes_completo_y_rango_invertido_se_rechaza():
    assert _filtros_periodo("VIAJES DE OCTUBRE DE 2026") == {"fecha_desde": "2026-10-01", "fecha_hasta": "2026-10-31"}
    with pytest.raises(ValueError, match="posterior"):
        _filtros_periodo("VIAJES DEL 25 DE NOVIEMBRE AL 15 DE OCTUBRE")
    with pytest.raises(ValueError):
        _filtros_periodo("VIAJES DEL 31 DE NOVIEMBRE AL 2 DE DICIEMBRE")


def _viaje(vid, transporte, chofer="LUIS VARAS", fecha="21-10-2026"):
    return {"viaje_id": vid, "numero_transporte": transporte, "fecha": fecha, "choferes": chofer,
            "numeros_guia": "1", "clientes": "X"}


def _evento(eid, transporte, tipo, nota):
    return {"evento_id": eid, "estado": "ACTIVO", "numero_transporte": transporte, "tipo_evento": tipo,
            "naturaleza": "MARCA_VIAJE", "nota": nota}


def test_observacion_completa_sin_repetir_y_con_sus_lineas():
    viajes = [_viaje("a", "0000000001"), _viaje("b", "0000000002"), _viaje("c", "0000000003")]
    largo = "Se entrega en obra con grúa; " * 12 + "fin"
    eventos = [
        # El mismo texto del chofer quedó en la estadía y en la observación del envío.
        _evento("1", "0000000001", "TIENE_ESTADIA", "doble vuelta mas de 6 horas en cliente"),
        _evento("2", "0000000001", "OBSERVACION_OPERACIONAL", "Doble vuelta más de 6 horas en cliente"),
        _evento("3", "0000000002", "OBSERVACION_OPERACIONAL", "primer cliente\nreparto\n" + largo),
    ]
    filas, _ = indexar_observaciones(viajes, eventos)
    por = {f["numero_transporte"]: f for f in filas}
    assert por["0000000001"][COLUMNA_OBSERVACIONES_LINEAS] == ["doble vuelta mas de 6 horas en cliente"]
    assert por["0000000002"][COLUMNA_OBSERVACIONES_LINEAS] == ["primer cliente", "reparto", " ".join(largo.split())]
    assert por["0000000003"][COLUMNA_OBSERVACIONES_LINEAS] == []
    # La columna de siempre (consultas de observaciones/adicionales) no cambia.
    assert por["0000000001"][COLUMNA_OBSERVACIONES_TEXTO] == (
        "doble vuelta mas de 6 horas en cliente / Doble vuelta más de 6 horas en cliente")
    salida, con_columna = _filas_viaje_con_observacion(filas, _fila_viaje)
    assert con_columna
    assert salida[1][-1] == "primer cliente | reparto | " + " ".join(largo.split())
    assert salida[2][-1] == ""


def test_columna_observacion_solo_si_algun_viaje_la_tiene():
    filas, _ = indexar_observaciones([_viaje("a", "0000000001"), _viaje("b", "0000000002")], [])
    salida, con_columna = _filas_viaje_con_observacion(filas, _fila_viaje)
    assert not con_columna and all(len(f) == 5 for f in salida)
