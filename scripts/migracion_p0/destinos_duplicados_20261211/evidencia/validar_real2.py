"""Validación final sobre copia aislada con proveedores REALES (ORS) de rutas.

Sin token Cloud, escritor simulado, ATLAS_DATA_DIR vacío. Uso:
  python validar_real2.py <motor> <raiz_copia> <principal|atomicidad> <salida.json>
"""
import csv, dataclasses, hashlib, json, sys, time
from pathlib import Path
motor, raiz, modo, salida = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
sys.path.insert(0, str(motor))
csv.field_size_limit(10**9)
from atlas_core import acciones_operacionales as ao, destino_operacional
from atlas_core.acciones_operacionales import CapaAccionesOperacionales
from atlas_core.b1_operador import OperadorB1
from atlas_core.rutas import openrouteservice
from tests.test_acciones_operacionales import _EscritorDisponible

LLAMADAS_ORS = {"n": 0}
_original = openrouteservice.OpenRouteService.calcular_ruta
def _contar(self, *a, **k):
    LLAMADAS_ORS["n"] += 1
    return _original(self, *a, **k)
openrouteservice.OpenRouteService.calcular_ruta = _contar

act, cat = raiz / "operacion/actual", raiz / "catalogos_privados"
DATOS = [act / "analisis_completo_guias.csv", act / "decisiones_aplicadas.json", act / "decisiones_pendientes.json",
         act / "agrupaciones_viaje.json", act / "pendientes_tecnicos.json", cat / "destinos_maestros.json",
         cat / "obras_maestras.json", cat / "relaciones_obra_destino.json"]

def huellas():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None for p in DATOS}

def leer(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def filas():
    return list(csv.DictReader(open(act / "analisis_completo_guias.csv", encoding="utf-8-sig"), delimiter=";"))

def proyeccion():
    led = leer(act / "decisiones_aplicadas.json")
    r = {}
    for f in filas():
        v = destino_operacional.proyectar_destino(f, led)
        r[f["archivo"]] = {"guia": f["numero_guia"], "km": v.get("distancia_km") or "", "estado": v.get("estado_ruta") or "",
                           "lat": str(v.get("latitud_entrega") or ""), "lon": str(v.get("longitud_entrega") or "")}
    return r

def catalogo():
    d = leer(cat / "destinos_maestros.json")
    d = d.get("destinos", d) if isinstance(d, dict) else d
    return {x["destino_id"]: x for x in d}

def tarjetas():
    from collections import Counter
    p = leer(act / "decisiones_pendientes.json")
    return Counter((d["documento"].get("archivo"), d.get("tipo")) for d in p.get("decisiones") or []
                   if d.get("estado") == "PENDIENTE")

escritor = _EscritorDisponible()
capa = CapaAccionesOperacionales(raiz, fabrica_escritor=lambda: escritor)
b1 = OperadorB1(raiz, usuario="JAVIER_DESKTOP", capa=capa)
informe = {"modo": modo, "casos": []}

def ubicacion_de(consulta, lat):
    return next(int(f[0].split()[-1]) for f in consulta["tablas"][0]["filas"] if f[1].startswith(lat))

def caso(mencion, lat, conv, *, cancelar_antes=False, fallar_en=None):
    r = {"caso": mencion}
    cons = b1.consultar(f"destinos duplicados de {mencion}")
    r["consulta"] = {"estado": cons["estado"], "mensaje": cons["mensaje"], "tablas": cons.get("tablas")}
    numero = ubicacion_de(cons, lat)
    r["ubicacion_elegida"] = numero
    texto = f"la ubicación correcta de {mencion} es la {numero}"
    if cancelar_antes:
        antes = huellas()
        p = b1.atender(conv, texto)
        no = b1.atender(conv, "no")
        r["cancelacion"] = {"preview": p["estado"], "respuesta": no["estado"], "datos_intactos": huellas() == antes,
                            "si_tras_no": b1.atender(conv, "sí")["estado"]}
    antes_h, antes_p, antes_c, antes_l, antes_t = huellas(), proyeccion(), catalogo(), leer(act / "decisiones_aplicadas.json")["aplicaciones"], tarjetas()
    t0 = time.time()
    prop = b1.atender(conv, texto)
    r["propuesta"] = {"estado": prop["estado"], "mensaje": prop["mensaje"], "preview": prop.get("preview"),
                      "segundos": round(time.time() - t0, 1), "datos_intactos": huellas() == antes_h}
    if prop["estado"] != "PREVIEW_PENDIENTE":
        informe["casos"].append(r); return
    restaurar = None
    if fallar_en is not None:
        definicion = ao.ACCIONES["DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"]
        cuenta = {"n": 0}
        def aplicar(ctx, p, plan, actor, _orig=definicion.aplicar):
            cuenta["n"] += 1
            if cuenta["n"] == fallar_en:
                raise OSError("FALLA INYECTADA EN VALIDACION (atomicidad)")
            return _orig(ctx, p, plan, actor)
        ao.ACCIONES["DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"] = dataclasses.replace(definicion, aplicar=aplicar)
        restaurar = definicion
    LLAMADAS_ORS["n"] = 0
    t0 = time.time()
    try:
        hecho = b1.atender(conv, "sí")
    finally:
        if restaurar is not None:
            ao.ACCIONES["DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"] = restaurar
    r["confirmacion"] = {"estado": hecho["estado"], "mensaje": hecho.get("mensaje"), "tablas": hecho.get("tablas"),
                         "segundos": round(time.time() - t0, 1), "llamadas_ors_reales": LLAMADAS_ORS["n"]}
    despues_p, despues_c, ledger, despues_t = proyeccion(), catalogo(), leer(act / "decisiones_aplicadas.json")["aplicaciones"], tarjetas()
    r["datos_intactos_tras_confirmar"] = huellas() == antes_h
    r["ledger"] = {"antes": len(antes_l), "despues": len(ledger), "prefijo_intacto": ledger[:len(antes_l)] == antes_l}
    r["catalogo_cambios"] = {k[:8]: {c: [antes_c[k].get(c), v.get(c)] for c in v if antes_c[k].get(c) != v.get(c)}
                             for k, v in despues_c.items() if antes_c.get(k) != v}
    cambiadas = {a: (antes_p[a], despues_p[a]) for a in despues_p if antes_p.get(a) != despues_p[a]}
    r["rutas_cambiadas"] = [{"guia": v[0]["guia"], "archivo": a, "km_antes": v[0]["km"], "km_despues": v[1]["km"],
                             "estado_despues": v[1]["estado"], "punto_despues": f"{v[1]['lat']},{v[1]['lon']}"}
                            for a, v in sorted(cambiadas.items(), key=lambda kv: kv[1][0]["guia"])]
    recalc = set(prop["preview"]["guias_recalcular"])
    r["rutas_cambiadas_fuera_de_propuesta"] = sorted({v["guia"] for v in r["rutas_cambiadas"]} - recalc)
    r["propuestas_sin_cambio_de_ruta"] = sorted(recalc - {v["guia"] for v in r["rutas_cambiadas"]})
    r["revision"] = {"antes": sum(antes_t.values()), "despues": sum(despues_t.values()),
                     "cerradas": sorted(f"{a}:{t}" for (a, t) in antes_t - despues_t),
                     "nuevas": sorted(f"{a}:{t}" for (a, t) in despues_t - antes_t)}
    informe["casos"].append(r)

if modo == "principal":
    caso("SANTA ISABEL 585", "-33.310665", "val-si", cancelar_antes=True)
    caso("GALVARINO 8501", "-33.342163", "val-ga")
    caso("PDTE. RIESCO 5903", "-33.404134", "val-ri")
    informe["listado_final"] = b1.consultar("destinos duplicados")
else:
    caso("GALVARINO 8501", "-33.342163", "val-at", fallar_en=20)
salida.write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
for c in informe["casos"]:
    print("==", c["caso"], "ubicación", c.get("ubicacion_elegida"))
    if "cancelacion" in c: print("  cancelación:", c["cancelacion"])
    print("  propuesta:", c["propuesta"]["estado"], c["propuesta"]["segundos"], "s, datos intactos:", c["propuesta"]["datos_intactos"])
    if "confirmacion" in c:
        k = c["confirmacion"]
        print("  confirmación:", k["estado"], k["segundos"], "s, llamadas ORS reales:", k["llamadas_ors_reales"])
        print("  ", (k["mensaje"] or "")[:300])
        print("  ledger:", c["ledger"], "| catálogo:", list(c["catalogo_cambios"]))
        from collections import Counter
        print("  rutas cambiadas:", len(c["rutas_cambiadas"]), Counter((v["km_antes"], v["km_despues"], v["estado_despues"]) for v in c["rutas_cambiadas"]))
        print("  fuera de propuesta:", c["rutas_cambiadas_fuera_de_propuesta"], "| propuestas sin cambio:", c["propuestas_sin_cambio_de_ruta"])
        print("  revisión:", c["revision"]["antes"], "->", c["revision"]["despues"], "nuevas:", c["revision"]["nuevas"])
        print("  datos intactos tras confirmar:", c["datos_intactos_tras_confirmar"])
