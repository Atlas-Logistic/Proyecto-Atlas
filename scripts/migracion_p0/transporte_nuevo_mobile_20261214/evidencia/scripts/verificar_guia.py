"""Verificación SOLO LECTURA de que una guía Mobile quedó en el reporte diario (trabajo y raíz publicada G:).
Uso: verificar_guia.py <guia> <transporte> <envio_id> [salida.json]"""
import csv, hashlib, json, sys
from pathlib import Path

csv.field_size_limit(10**9)
GUIA, TRANSPORTE, ENVIO = sys.argv[1:4]
SALIDA = Path(sys.argv[4]) if len(sys.argv) > 4 else None
RAICES = {"trabajo": Path(r"C:\AtlasTrabajo\Atlas"), "publicada": Path(r"G:\Mi unidad\Atlas")}
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def leer(raiz: Path) -> dict:
    a = raiz / "operacion" / "actual"
    est = json.loads((a / "estado_operacion.json").read_text(encoding="utf-8"))
    rep = raiz / est["reporte_vigente"]
    viajes = [v for v in csv.DictReader(open(rep / "viajes.csv", encoding="utf-8-sig"), delimiter=";")
              if GUIA in (v.get("numeros_guia") or "").split(" | ") or GUIA in (v.get("numeros_guia") or "")]
    sin_t = (rep / "documentos_sin_transporte.csv").read_text(encoding="utf-8-sig")
    filas = [f for f in csv.DictReader(open(a / "analisis_completo_guias.csv", encoding="utf-8-sig"), delimiter=";")
             if f.get("numero_guia") == GUIA]
    envio = json.loads((raiz / "operacion/mobile/envios" / ENVIO / "envio.json").read_text(encoding="utf-8"))
    return {
        "reporte_vigente": est["reporte_vigente"],
        "viajes": [{k: v.get(k) for k in ("viaje_id", "numero_transporte", "fecha", "estado", "motivos_revision",
                                          "numeros_guia", "choferes", "ruts_chofer", "patentes_tracto",
                                          "patentes_rampla", "clientes", "obras_destino", "distancia_km")} for v in viajes],
        "en_documentos_sin_transporte": GUIA in sin_t,
        "filas_dataset": [{k: f.get(k) for k in ("archivo", "numero_transporte", "fecha", "chofer", "rut_chofer",
                                                  "indicador_revision", "motivos_revision_documento")} for f in filas],
        "envio": {"estado": envio.get("estado"), "asociacion": envio.get("resultado_asociacion")},
        "sha_dataset": sha(a / "analisis_completo_guias.csv"),
        "sha_viajes": sha(rep / "viajes.csv"),
    }


res = {}
for nombre, raiz in RAICES.items():
    try:
        res[nombre] = leer(raiz)
    except Exception as error:  # noqa: BLE001 - se informa, no se corrige
        res[nombre] = {"error": f"{type(error).__name__}: {error}"}
ok = {}
for nombre, r in res.items():
    v = r.get("viajes") or []
    ok[nombre] = (len(v) == 1 and v[0]["numero_transporte"] == TRANSPORTE and not r.get("en_documentos_sin_transporte")
                  and len(r.get("filas_dataset") or []) == 1 and r["filas_dataset"][0]["numero_transporte"] == TRANSPORTE
                  and r["envio"]["estado"] == "ASOCIADO")
res["ok"] = ok
res["trabajo_igual_publicada"] = (res["trabajo"].get("sha_dataset") == res["publicada"].get("sha_dataset")
                                  and res["trabajo"].get("sha_viajes") == res["publicada"].get("sha_viajes"))
texto = json.dumps(res, ensure_ascii=False, indent=1)
if SALIDA:
    SALIDA.write_text(texto, encoding="utf-8")
print(texto)
