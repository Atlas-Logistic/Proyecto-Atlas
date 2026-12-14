"""Huellas (ruta relativa, tamaño, mtime) de todo lo que el mantenimiento debe dejar intacto. Sólo lectura."""
import hashlib, json, os, sys, time
from pathlib import Path
sys.path.insert(0, os.path.join(os.environ["LOCALAPPDATA"], "Atlas", "herramientas", "almacenamiento"))
import mantenimiento_almacenamiento as ma  # noqa: E402

def arbol(raiz: Path) -> dict:
    h, n, b, rec = hashlib.sha256(), 0, 0, 0.0
    for d, ds, fs in os.walk(ma.largo(raiz), followlinks=False):
        ds[:] = sorted(x for x in ds if not ma.es_reparse(Path(d) / x))
        for f in sorted(fs):
            p = Path(d) / f
            try:
                st = p.lstat()
            except OSError:
                continue
            rel = ma.corto(str(p))[len(str(raiz)):]
            h.update(f"{rel}|{st.st_size}|{st.st_mtime_ns}\n".encode("utf-8", "replace"))
            n += 1; b += st.st_size; rec = max(rec, st.st_mtime)
    return {"huella": h.hexdigest()[:16], "archivos": n, "bytes": b,
            "reciente": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(rec)) if rec else ""}

c = ma.contexto("CASA")
res = ma.reservas(c)
salida = {"momento": time.strftime("%Y-%m-%dT%H:%M:%S"), "pruebas": {}, "locales": {}, "archivos": {}}
for carpeta in sorted(p for p in Path(c["pruebas"]).iterdir() if p.is_dir() and not ma.es_reparse(p)):
    r = res.get(carpeta.name.lower())
    motivo = ("sin reserva" if not r else "reserva activa" if not r["liberada"] else
              None if r.get("agente") in c["agentes_limpieza_automatica"] else f"de {r.get('agente') or 'agente?'}")
    if motivo:
        salida["pruebas"][carpeta.name] = {"motivo": motivo, **arbol(carpeta)}
la = Path(c["local_atlas"])
for p in sorted(la.glob("respaldo-*")) + [la / "cache", la / "acceso", la / "runtime"]:
    if p.is_dir():
        salida["locales"][p.name] = arbol(p)
rt = Path(c["raiz_trabajo"])
for p in [rt / "operacion" / "actual", rt / "catalogos_privados", rt / "respaldos"]:
    salida["locales"][str(p)] = arbol(p)
for f in sorted(la.glob("actualizacion_*.json")) + [la / "desktop_operacion.json", la / "raiz_publicada.json", la / "escritor_operativo_id.txt", la / "pull_autorizacion.json"]:
    salida["archivos"][str(f)] = hashlib.sha256(f.read_bytes()).hexdigest()[:16]
json.dump(salida, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps({"pruebas_protegidas": len(salida["pruebas"]), "locales": len(salida["locales"]),
                  "archivos": len(salida["archivos"])}, ensure_ascii=False))
