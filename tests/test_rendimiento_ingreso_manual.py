"""P0 14/12 -- rendimiento del ingreso manual (caso real 493609, 278 s).

1. La normalización territorial memoiza la decisión por (texto normalizado,
   nivel): mismas decisiones que el cálculo directo, conservando el texto
   original de cada llamador, con cota de memoria.
2. El ingreso manual declara sus tiempos por etapa y los anota en un
   diagnóstico local, sin alterar el resultado ni los errores.
"""
import json

import pytest

from atlas_core import desktop_operacion
from atlas_core.geografia import motor as motor_geo
from atlas_core.geografia.modelos import EstadoNormalizacion, UnidadAdministrativa
from atlas_core.medicion_etapas import en_etapa
from atlas_core.territorio_chile import _GEOGRAFIA, normalizar_comuna


TEXTOS = [
    "Ñuñoa", "  ñuñoa ", "NUNOA", "Nunoa.", "Providencia", "PROVIDENSIA", "Prov idencia",
    "Las Condes", "LAS CONDES 7550000", "Santiago", "Stgo", "San Bernardo", "San Bernado",
    "Puente Alto", "PUENTE ALTO RM", "Maipu", "Maipú", "Quilicura", "Colina", "Lampa",
    "Calle", "AV", "", "   ", "xx", "Estación Central", "Estacion Centrl", "Vitacura",
    "Lo Barnechea", "Huechuraba", "La Florida", "Florida", "Peñalolén", "Penalolen",
    "Mejillones", "Antofagasta", "Región Metropolitana", "Metropolitana", "Valparaíso",
]


def _directa(m, texto, nivel):
    original = str(texto or "").strip()
    return m._decidir(original, motor_geo.texto_normalizado(original), nivel)


def _clave(r):
    return (r.estado, r.valor_original, r.unidad, r.similitud)


@pytest.mark.parametrize("nivel", [None, 1, 2, 3])
def test_memoizada_igual_a_directa_y_conserva_original(nivel):
    m = _GEOGRAFIA.motor
    m._decisiones.clear()
    for _ in range(2):  # la segunda vuelta sale toda de la memoria
        for texto in TEXTOS:
            assert _clave(m.normalizar(texto, nivel)) == _clave(_directa(m, texto, nivel)), texto
    # mismo texto normalizado, distinto original: cada llamador recibe el suyo
    a, b = m.normalizar("ñuñoa", 3), m.normalizar("  NUNOA ", 3)
    assert a.valor_original == "ñuñoa" and b.valor_original == "NUNOA"
    assert a.unidad == b.unidad and a.estado == b.estado


def test_normalizar_comuna_sigue_igual_con_memoria():
    _GEOGRAFIA.motor._decisiones.clear()
    primera = [normalizar_comuna(t) for t in TEXTOS]
    segunda = [normalizar_comuna(t) for t in TEXTOS]
    assert primera == segunda
    assert any(r.estado == "NORMALIZADA_SEGURA" for r in primera)
    assert any(r.estado == "EXACTA" for r in primera)


def test_memoria_acotada_sin_cambiar_decisiones(monkeypatch):
    monkeypatch.setattr(motor_geo, "MAXIMO_DECISIONES_MEMOIZADAS", 5)
    m = _GEOGRAFIA.motor
    m._decisiones.clear()
    for texto in TEXTOS * 2:
        assert _clave(m.normalizar(texto, 3)) == _clave(_directa(m, texto, 3))
        assert len(m._decisiones) <= 5


def test_memoria_es_por_motor():
    def unidad(codigo, nombre):
        return UnidadAdministrativa("CL", 3, codigo, None, nombre, motor_geo.texto_normalizado(nombre))

    uno = motor_geo.MotorNormalizacion([unidad("1", "Colina")])
    otro = motor_geo.MotorNormalizacion([unidad("2", "Colinas Altas")])
    assert uno.normalizar("COLINA").estado == EstadoNormalizacion.EXACTA
    assert otro.normalizar("COLINA").estado != EstadoNormalizacion.EXACTA


@en_etapa("ocr.lectura")
def _ocr_falso():
    return "texto"


@en_etapa("revalidacion.reconciliacion_focal")
def _reconciliar_falso():
    return _ocr_falso()


def test_ingreso_declara_tiempos_y_anota_diagnostico(monkeypatch, tmp_path):
    monkeypatch.setenv("ATLAS_DIAGNOSTICO_DIR", str(tmp_path))

    def ingreso(solicitud):
        _reconciliar_falso()
        return {"ok": True, "cantidad": 1, "lote": "x"}

    monkeypatch.setattr(desktop_operacion, "_ejecutar_en_vista", ingreso)
    resultado = desktop_operacion.ejecutar({"accion": "ingresar", "raiz": "x", "archivos": [r"C:\a\493609.jpeg"]})
    assert resultado["ok"] is True and resultado["lote"] == "x"
    etapas = resultado["tiempos"]["etapas"]
    assert "ocr" in etapas and "revalidacion" in etapas
    assert resultado["tiempos"]["veces"]["ocr.lectura"] == 1
    linea = json.loads((tmp_path / "ingreso_tiempos.jsonl").read_text(encoding="utf-8").strip())
    assert linea["archivos"] == ["493609.jpeg"] and linea["cantidad"] == 1 and linea["error"] is None
    assert linea["tiempos"]["veces"]["revalidacion.reconciliacion_focal"] == 1


def test_ingreso_fallido_anota_y_propaga(monkeypatch, tmp_path):
    monkeypatch.setenv("ATLAS_DIAGNOSTICO_DIR", str(tmp_path))

    def ingreso(solicitud):
        raise PermissionError("Escritor ocupado")

    monkeypatch.setattr(desktop_operacion, "_ejecutar_en_vista", ingreso)
    with pytest.raises(PermissionError, match="Escritor ocupado"):
        desktop_operacion.ejecutar({"accion": "ingresar", "raiz": "x", "archivos": ["a.jpeg"]})
    linea = json.loads((tmp_path / "ingreso_tiempos.jsonl").read_text(encoding="utf-8").strip())
    assert linea["error"] == "PermissionError"


def test_diagnostico_ilegible_no_altera_el_ingreso(monkeypatch, tmp_path):
    bloqueo = tmp_path / "archivo"
    bloqueo.write_text("x", encoding="utf-8")
    monkeypatch.setenv("ATLAS_DIAGNOSTICO_DIR", str(bloqueo / "no_puede"))  # padre es un archivo
    monkeypatch.setattr(desktop_operacion, "_ejecutar_en_vista", lambda s: {"ok": True, "cantidad": 0})
    resultado = desktop_operacion.ejecutar({"accion": "ingresar", "raiz": "x", "archivos": []})
    assert resultado["ok"] is True and "tiempos" in resultado


# --- reutilización exacta de lecturas OCR dentro de un ingreso manual ---

from tests.test_ocr_provider import _preparar_proveedor_rapidocr  # noqa: E402
from atlas_core import ocr_provider  # noqa: E402


def _respuesta(texto):
    return json.dumps({"ok": True, "resultado": [[[[0, 0], [10, 0], [10, 10], [0, 10]], texto, 0.9]]}) + "\n"


def _enviados_bloques(proceso):
    return sum('"op": "bloques"' in e for e in proceso._enviado)


def test_dentro_del_ingreso_otro_proveedor_reutiliza_la_misma_imagen(monkeypatch, tmp_path):
    imagen = tmp_path / "493609.jpeg"
    imagen.write_bytes(b"imagen-real")
    uno, proceso = _preparar_proveedor_rapidocr(monkeypatch, respuestas=[_respuesta("GUIA 493609")])
    with ocr_provider.reutilizar_resultados_ocr():
        assert uno.leer_texto(imagen) == ["GUIA 493609"]
        otro = ocr_provider.RapidOCRProvider(ruta_python=uno._ruta_python)  # p. ej. recuperación de material
        assert otro.leer_texto(imagen) == ["GUIA 493609"]
        assert otro.leer_bloques(imagen)[0].texto == "GUIA 493609"
    assert _enviados_bloques(proceso) == 1
    assert not ocr_provider._resultados_reutilizables  # se vacía al terminar el ingreso


def test_contenido_distinto_o_fuera_del_ingreso_vuelve_a_leer(monkeypatch, tmp_path):
    imagen = tmp_path / "g.jpeg"
    imagen.write_bytes(b"v1")
    prov, proceso = _preparar_proveedor_rapidocr(
        monkeypatch, respuestas=[_respuesta("A"), _respuesta("B"), _respuesta("C"), _respuesta("D")])

    def texto(**kw):
        return prov._comando(ruta=str(imagen), **kw)[0][1]

    with ocr_provider.reutilizar_resultados_ocr():
        assert texto(op="bloques") == "A"
        assert texto(op="bloques") == "A"  # mismos bytes: reutilizada
        imagen.write_bytes(b"v2")  # mismo nombre, otros bytes: nunca se reutiliza
        assert texto(op="bloques") == "B"
        assert texto(op="focal", caja=[0, 0, 5, 5]) == "C"  # otra operación tampoco
    assert texto(op="bloques") == "D"  # fuera de un ingreso no hay reutilización
    assert _enviados_bloques(proceso) == 3


def test_resultado_reutilizado_es_un_objeto_nuevo(monkeypatch, tmp_path):
    imagen = tmp_path / "g.jpeg"
    imagen.write_bytes(b"x")
    prov, _ = _preparar_proveedor_rapidocr(monkeypatch, respuestas=[_respuesta("A")])
    with ocr_provider.reutilizar_resultados_ocr():
        primero = prov._comando(op="bloques", ruta=str(imagen))
        primero[0][1] = "MUTADO"
        assert prov._comando(op="bloques", ruta=str(imagen))[0][1] == "A"


def test_error_del_worker_no_se_memoriza(monkeypatch, tmp_path):
    imagen = tmp_path / "g.jpeg"
    imagen.write_bytes(b"x")
    falla = json.dumps({"ok": False, "error": "ValueError: imagen ilegible"}) + "\n"
    prov, _ = _preparar_proveedor_rapidocr(monkeypatch, respuestas=[falla, _respuesta("A")])
    with ocr_provider.reutilizar_resultados_ocr():
        with pytest.raises(RuntimeError, match="ilegible"):
            prov.leer_texto(imagen)
        assert prov.leer_texto(imagen) == ["A"]


def test_memoria_ocr_acotada(monkeypatch, tmp_path):
    monkeypatch.setattr(ocr_provider, "MAXIMO_RESULTADOS_OCR_REUTILIZABLES", 2)
    rutas = []
    for i in range(3):
        r = tmp_path / f"{i}.jpeg"
        r.write_bytes(bytes([i]))
        rutas.append(r)
    prov, proceso = _preparar_proveedor_rapidocr(
        monkeypatch, respuestas=[_respuesta(str(i)) for i in range(4)])
    with ocr_provider.reutilizar_resultados_ocr():
        for r in rutas:
            prov._comando(op="bloques", ruta=str(r))
        assert len(ocr_provider._resultados_reutilizables) == 2
        assert prov._comando(op="bloques", ruta=str(rutas[0]))[0][1] == "3"  # la más antigua salió
