"""Verifica los zips archivados en una fecha: SHA-256 del zip, CRC, miembros y restauración completa. Sólo lectura en D:."""
import hashlib, json, shutil, sys, tempfile, zipfile
from pathlib import Path
base = Path(sys.argv[1])  # p. ej. D:\Atlas-archivo\CASA\2026-12-14
def L(p): return "\\\\?\\" + str(p)
def sha(p):
    h = hashlib.sha256()
    with open(L(p), "rb") as f:
        for b in iter(lambda: f.read(2**22), b""): h.update(b)
    return h.hexdigest()
malos, total, miembros, cred, restaurados = [], 0, 0, 0, 0
manifs = sorted(base.glob("*.json"))
for m in manifs:
    j = json.loads(Path(L(m)).read_text(encoding="utf-8")); z = m.with_suffix(".zip"); total += Path(L(z)).stat().st_size
    if sha(z) != j["zip_sha256"]: malos.append((z.name, "zip_sha256")); continue
    with zipfile.ZipFile(L(z)) as zf:
        if zf.testzip() is not None: malos.append((z.name, "crc")); continue
        if set(zf.namelist()) != set(j["miembros"]): malos.append((z.name, "miembros")); continue
        t = Path(tempfile.mkdtemp(dir=sys.argv[2]))
        zf.extractall(L(t))
    for n, h in j["miembros"].items():
        if sha(t / n) != h: malos.append((z.name, "restauracion " + n))
        restaurados += 1
    shutil.rmtree(L(t))
    miembros += len(j["miembros"]); cred += len(j.get("omitidos_credenciales", []))
print(json.dumps({"carpeta": str(base), "zips": len(manifs), "bytes_zip": total, "miembros": miembros,
                  "credenciales_omitidas": cred, "archivos_restaurados": restaurados, "fallas": malos[:20]}, ensure_ascii=False))
