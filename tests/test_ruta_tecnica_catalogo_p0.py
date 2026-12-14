
from test_parches_territoriales_catalogo import _sembrar, base
from atlas_core.revalidacion_documental import revalidar_ruta_con_destino_confirmado_en_catalogo_sin_ocr


def test_recuperacion_catalogo_conserva_ruta_y_decisiones(tmp_path, monkeypatch):
    import atlas_core.rutas.destino_entrega as de
    direccion = "CALLE SINTETICA 262"
    proveedor = base._proveedor_direccion_valida(direccion, distancia=520.48)
    entorno = _sembrar(tmp_path, direccion, proveedor, coordenadas=(-36.82, -73.05))
    monkeypatch.setattr(de, "coordenada_de_destino_fuera_de_su_comuna", lambda *_: "")
    antes = {f["numero_guia"]: f for f in base._leer_csv(entorno["dataset"])}
    protegidos = [p for p in entorno["actual"].glob("*.json")]
    huellas = {p: p.read_bytes() for p in protegidos}
    resultado = revalidar_ruta_con_destino_confirmado_en_catalogo_sin_ocr(
        ruta_dataset=entorno["dataset"], carpeta_catalogos=entorno["catalogos"],
        proveedor_rutas=proveedor, proveedor_rutas_fallback=proveedor, guias_objetivo={"2"})
    despues = {f["numero_guia"]: f for f in base._leer_csv(entorno["dataset"])}
    assert resultado["guias_actualizadas"] == ["2"]
    assert despues["2"]["estado_ruta"] == "RUTA_CALCULADA"
    assert float(despues["2"]["distancia_km"]) == 520.48
    assert despues["1"] == antes["1"]
    assert {p: p.read_bytes() for p in protegidos} == huellas
