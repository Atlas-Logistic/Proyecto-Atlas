"""P0 14/12/2026 -- consolidación de la ruta del viaje 0000370628.

Caso real (CASA ca8df09): 484834 y 484835 viajan en el mismo transporte AZA,
imprimen el mismo DESPACHAR A ("CERRO SAN LUIS 9890 B SANTIAGO [QUILICURA]"),
mismo cliente (RUT 50.234.350-5). Javier confirmó por catálogo la relación
obra/destino de 484835 (obra canónica "TORRES OCARANZA LTDA QUILICURA", alias
documental "...QUILICU" con el campo impreso cortado), y 484834 tiene destino
humano "CERRO SAN LUIS 9890", QUILICURA. Cada guía calculó su propia ruta (7,42
km) al mismo punto confirmado del catálogo, pero el viaje quedaba sin km:

* la agrupación para la ruta descartaba la identidad confirmada completa, y la
  obra cortada contradecía a la canónica de la hermana;
* la presentación exigía igualdad textual entre la identidad de 484835 y el
  destino humano de 484834 y mostraba dos entregas.

Nunca se agrupa por kilómetros: las pruebas con los mismos km y destinos
distintos siguen separadas.
"""
from types import SimpleNamespace as NS

from atlas_core.destino_operacional import proyectar_destino
from atlas_core.gestor_viajes import agrupar_viajes
from atlas_core.identidad_entrega_confirmada import identidades_confirmadas

IMPRESO = "CERRO SAN LUIS 9890 B SANTIAGO"
CANONICA = "TORRES OCARANZA LTDA QUILICURA"
CORTADA = "TORRES OCARANZA LTDA QUILICU"
PLANTA = "22429e82-82d7-4f00-ae06-0d4bf2403af4"
RUTA = dict(distancia_km="7.4191", duracion_min="9.045", proveedor_ruta="openrouteservice",
            estado_ruta="RUTA_CALCULADA", motivo_ruta="")


def _catalogo(monkeypatch, destino_catalogo=IMPRESO):
    import atlas_core.identidad_entrega_confirmada as m
    obra = NS(obra_id="o", cliente_id="c", nombre_canonico=CANONICA, aliases_documentales=(CORTADA,),
              estado="CONFIRMADA", estado_vigencia="ACTIVO")
    evidencia = NS(tipo="GUIA", identificador_fuente="484835", referencia_hash="dec", resultado="SOPORTA")
    relacion = NS(relacion_id="r", obra_id="o", destino_id="d", estado="CONFIRMADA",
                  fuente_confirmacion="CONFIRMACION_HUMANA", evidencias=[evidencia])
    destino = NS(destino_id="d", direccion=destino_catalogo, comuna="QUILICURA", estado_calidad="CONFIRMADO",
                 estado_vigencia="ACTIVO")
    monkeypatch.setattr(m, "CatalogoObrasDestinos",
                        lambda **kw: NS(listar_obras=lambda: [obra], listar_relaciones=lambda: [relacion]))
    monkeypatch.setattr(m, "CatalogoDestinos", lambda *a: NS(obtener=lambda i: destino if i == "d" else None))


def _caso(monkeypatch, *, destino_humano="CERRO SAN LUIS 9890", ruta_484835=RUTA, confirmar_484835=True):
    _catalogo(monkeypatch)
    base = dict(numero_transporte="0000370628", fecha="16-11-2026", chofer="LUIS REYES", cliente="TORRES OCARANZA LTDA",
                rut_cliente="50.234.350-5", patente_tracto="KN5439", patente_rampla="JF6468", localidad_entrega="QUILICURA",
                planta_origen_id=PLANTA)
    a = dict(base, archivo="484834.jpeg", numero_guia="484834", obra_destino=CANONICA,
             despachar_a_crudo=IMPRESO + " QUILICURA", direccion_entrega=IMPRESO + " QUILICURA", peso_kg="21063", **RUTA)
    b = dict(base, archivo="484835.jpeg", numero_guia="484835", obra_destino=CORTADA,
             despachar_a_crudo=IMPRESO, direccion_entrega=IMPRESO, peso_kg="6042", **ruta_484835)
    doc = lambda f: {k: f[k] for k in ("archivo", "numero_guia", "numero_transporte")}
    aplicaciones = [dict(tipo="DESTINO_OPERACIONAL_DOCUMENTO", documento=doc(a),
                         destino_operacional=dict(direccion=destino_humano, comuna="QUILICURA"),
                         ruta_operacional=dict(RUTA, latitud_entrega="-33.330986", longitud_entrega="-70.725284",
                                               comuna="QUILICURA", region_entrega="Metropolitana",
                                               planta_origen_id=PLANTA),
                         conservar_estado_operacional=False)]
    if confirmar_484835:
        aplicaciones.append(dict(tipo="DESTINO_SIN_CONFIRMAR", accion="CONFIRMAR", actor="JAVIER_DESKTOP", documento=doc(b),
                                 decision_id="dec", cliente_id="c", obra_id="o", relacion_id="r", destino_id="d",
                                 valor_documental=IMPRESO))
    return [a, b], {"aplicaciones": aplicaciones}


def _viaje(filas, ledger):
    identidades = identidades_confirmadas(filas, ledger, "unused")
    proyectadas = []
    for fila in filas:
        p = proyectar_destino(fila, ledger)
        if p != fila:
            p["_evidencia_documental_original"] = dict(fila)
        else:
            clave = tuple(fila[k] for k in ("archivo", "numero_guia", "numero_transporte"))
            if clave in identidades:
                p["_identidad_entrega_confirmada"] = identidades[clave]
        proyectadas.append(p)
    viajes = agrupar_viajes(proyectadas)[0]
    assert len(viajes) == 1
    return viajes[0]


def test_caso_real_una_entrega_con_los_km_del_destino_humano(monkeypatch):
    v = _viaje(*_caso(monkeypatch))
    assert len(v.entregas) == 1
    assert v.entregas[0]["numeros_guia"] == ["484834", "484835"]
    assert (v.distancia_km, v.estado_ruta) == ("7.4191", "RUTA_CALCULADA")
    assert v.entregas[0]["distancia_km"] == "7.4191"
    assert v.direccion_entrega == "CERRO SAN LUIS 9890"
    # Los documentos conservan su evidencia y su propia ruta.
    assert [d.obra_destino for d in v.documentos] == [CANONICA, CORTADA]
    assert [d.distancia_km for d in v.documentos] == ["7.4191", "7.4191"]


def test_mismo_texto_que_la_identidad_tambien_consolida(monkeypatch):
    v = _viaje(*_caso(monkeypatch, destino_humano=IMPRESO))
    assert len(v.entregas) == 1 and v.distancia_km == "7.4191"


def test_ruta_fallida_de_la_hermana_reunida_por_catalogo_no_se_oculta(monkeypatch):
    fallo = dict(distancia_km="", duracion_min="", proveedor_ruta="", estado_ruta="REQUIERE_REVISION",
                 motivo_ruta="GEOCODIFICACION_NUMERO_INCOMPATIBLE")
    v = _viaje(*_caso(monkeypatch, ruta_484835=fallo))
    assert len(v.entregas) == 1
    assert (v.distancia_km, v.estado_ruta) == ("", "REQUIERE_REVISION")
    assert v.motivo_ruta == "GEOCODIFICACION_NUMERO_INCOMPATIBLE"


def test_obra_cortada_sin_confirmacion_humana_sigue_separada(monkeypatch):
    v = _viaje(*_caso(monkeypatch, confirmar_484835=False))
    assert len(v.entregas) == 2
    assert v.distancia_km == ""


def test_destino_humano_incompatible_con_la_identidad_no_se_une(monkeypatch):
    v = _viaje(*_caso(monkeypatch, destino_humano="CERRO SAN LUIS 9990"))
    assert len(v.entregas) == 2
    assert v.distancia_km == ""


def _documental(guia, transporte, direccion, comuna, km, obra="OBRA UNO"):
    return dict(archivo=f"{guia}.jpeg", numero_guia=guia, numero_transporte=transporte, fecha="16-11-2026",
                chofer="LUIS REYES", cliente="CLIENTE UNO", rut_cliente="11.111.111-1", patente_tracto="KN5439",
                obra_destino=obra, despachar_a_crudo=direccion, direccion_entrega=direccion, localidad_entrega=comuna,
                **dict(RUTA, distancia_km=km))


def test_mismos_km_y_destinos_distintos_no_se_consolidan():
    filas = [_documental("1", "0000400001", "AVENIDA UNO 100", "QUILICURA", "7.4191"),
             _documental("2", "0000400001", "CALLE DOS 200", "QUILICURA", "7.4191")]
    v = agrupar_viajes(filas)[0][0]
    assert len(v.entregas) == 2
    assert v.distancia_km == ""


def test_viaje_con_entregas_reales_en_dos_comunas_conserva_su_estructura():
    filas = [_documental("1", "0000400002", "AVENIDA UNO 100", "QUILICURA", "7.4191"),
             _documental("2", "0000400002", "AVENIDA UNO 100", "QUILICURA", "7.4191"),
             _documental("3", "0000400002", "CAMINO TRES 300", "LAMPA", "21.5")]
    v = agrupar_viajes(filas)[0][0]
    assert sorted(e["numeros_guia"] for e in v.entregas) == [["1", "2"], ["3"]]
    assert {e["distancia_km"] for e in v.entregas} == {"7.4191", "21.5"}
    assert v.distancia_km == ""
