"""Simulación AISLADA (14/12/2026) de «Confirmar viaje» en Revisión para un envío Mobile con transporte nuevo.
Uso: simular_confirmacion.py <copia> <motor> <envio_id> <transporte> <salida.json> <raiz_real>
Ejecuta resolver_envio_mobile.resolver (mismo código que Desktop) sobre la COPIA, sin token Cloud y con un
escritor simulado (nunca el lease real); al final comprueba que la raíz real no cambió."""
import csv, hashlib, json, os, sys
from pathlib import Path

csv.field_size_limit(10**9)
COPIA, MOTOR = Path(sys.argv[1]), sys.argv[2]
ENVIO, TRANSPORTE, SALIDA, REAL = sys.argv[3], sys.argv[4], Path(sys.argv[5]), Path(sys.argv[6])
assert "pruebas" in str(COPIA).lower() and COPIA.resolve() != REAL.resolve(), COPIA
assert not os.environ.get("ATLAS_CLOUD_MOTOR_TOKEN"), "sin token Cloud"
sys.path.insert(0, MOTOR)
VIGILADOS = ("operacion/actual/analisis_completo_guias.csv", "operacion/actual/decisiones_aplicadas.json",
             "operacion/actual/decisiones_pendientes.json", "operacion/actual/estado_operacion.json",
             f"operacion/mobile/envios/{ENVIO}/envio.json")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
huellas = lambda r: {p: sha(r / p) for p in VIGILADOS}
A = COPIA / "operacion" / "actual"


def medir():
    est = json.loads((A / "estado_operacion.json").read_text(encoding="utf-8"))
    viajes = list(csv.DictReader(open(COPIA / est["reporte_vigente"] / "viajes.csv", encoding="utf-8-sig"), delimiter=";"))
    tar = json.loads((A / "decisiones_pendientes.json").read_text(encoding="utf-8")).get("decisiones") or []
    envio = json.loads((COPIA / "operacion/mobile/envios" / ENVIO / "envio.json").read_text(encoding="utf-8"))
    filas = list(csv.DictReader(open(A / "analisis_completo_guias.csv", encoding="utf-8-sig"), delimiter=";"))
    return {"reporte": est["reporte_vigente"], "viajes": {v["viaje_id"]: v for v in viajes},
            "tarjetas": sorted(f"{(d.get('documento') or {}).get('numero_guia')}:{d.get('tipo')}" for d in tar
                               if d.get("estado") == "PENDIENTE"),
            "envio_estado": envio.get("estado"), "asociacion": envio.get("resultado_asociacion"),
            "filas": {f["archivo"]: f for f in filas}}


class EscritorSimulado:
    vigente = True

    def adquirir(self):
        return True

    def cerrar(self):
        pass


real0 = huellas(REAL)
antes = medir()
import resolver_envio_mobile as rm  # noqa: E402
from atlas_core.acciones_operacionales import CapaAccionesOperacionales  # noqa: E402

capa = CapaAccionesOperacionales(COPIA, fabrica_escritor=lambda: EscritorSimulado())
try:
    resultado = rm.resolver(COPIA, ENVIO, TRANSPORTE, capa=capa)
except ValueError as error:
    resultado = {"ok": False, "error": str(error)}
despues = medir()
assert huellas(REAL) == real0, "LA RAIZ REAL CAMBIO"
filas_cambiadas = {a: {k: [antes["filas"].get(a, {}).get(k), v] for k, v in f.items()
                       if antes["filas"].get(a, {}).get(k) != v and k != "metricas_procesamiento_json"}
                   for a, f in despues["filas"].items() if antes["filas"].get(a) != f}
claves = ("numero_transporte", "fecha", "estado", "numeros_guia", "choferes", "ruts_chofer", "patentes_tracto",
          "patentes_rampla", "clientes", "obras_destino", "distancia_km", "cantidad_documentos")
viajes_cambiados = {k: {c: [(antes["viajes"].get(k) or {}).get(c), v.get(c)] for c in claves
                        if (antes["viajes"].get(k) or {}).get(c) != v.get(c)}
                    for k, v in despues["viajes"].items() if antes["viajes"].get(k) != v}
viajes_desaparecidos = sorted(set(antes["viajes"]) - set(despues["viajes"]))
res = {"resultado": resultado, "reporte": [antes["reporte"], despues["reporte"]],
       "viajes": [len(antes["viajes"]), len(despues["viajes"])], "viajes_cambiados": viajes_cambiados,
       "viajes_desaparecidos": viajes_desaparecidos, "filas_cambiadas": filas_cambiadas,
       "tarjetas_antes": antes["tarjetas"], "tarjetas_despues": despues["tarjetas"],
       "envio": [antes["envio_estado"], despues["envio_estado"], despues["asociacion"]],
       "raiz_real_intacta": True}
SALIDA.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps({k: res[k] for k in ("resultado", "reporte", "viajes", "viajes_desaparecidos", "envio")},
                 ensure_ascii=False, default=str)[:3000])
print("filas cambiadas:", list(filas_cambiadas))
print("viajes cambiados:", json.dumps(viajes_cambiados, ensure_ascii=False)[:3000])
print("tarjetas:", len(antes["tarjetas"]), "->", len(despues["tarjetas"]),
      "retiradas", sorted(set(antes["tarjetas"]) - set(despues["tarjetas"])),
      "nuevas", sorted(set(despues["tarjetas"]) - set(antes["tarjetas"])))
