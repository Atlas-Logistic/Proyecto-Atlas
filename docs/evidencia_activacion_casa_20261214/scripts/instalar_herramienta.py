"""Instala la herramienta de almacenamiento FUERA del Motor desde un commit publicado (verifica contra los blobs)."""
import datetime, hashlib, json, os, subprocess, sys
from pathlib import Path
repo, commit = sys.argv[1], sys.argv[2]
d = Path(os.environ["LOCALAPPDATA"]) / "Atlas" / "herramientas" / "almacenamiento"
d.mkdir(parents=True, exist_ok=True)
arch = {}
for n in ("mantenimiento_almacenamiento.py", "equipos.json", "lanzar_periodico.vbs", "programar.ps1"):
    blob = subprocess.run(["git", "-C", repo, "show", f"{commit}:scripts/almacenamiento/{n}"], capture_output=True, check=True).stdout
    datos = blob.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n") if n.endswith((".vbs", ".ps1")) else blob
    tmp = d / (n + ".nuevo"); tmp.write_bytes(datos); os.replace(tmp, d / n)
    assert (d / n).read_bytes().replace(b"\r\n", b"\n") == blob.replace(b"\r\n", b"\n"), n
    arch[n] = hashlib.sha256(datos).hexdigest()
m = {"herramienta": "mantenimiento_almacenamiento", "commit": commit,
     "rama": "feat/mantenimiento-almacenamiento-automatico-20261214",
     "instalada_en": datetime.datetime.now().isoformat(timespec="seconds"),
     "python": str(Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Python" / "Python312" / "python.exe"),
     "archivos_sha256": arch, "fin_de_linea": ".vbs y .ps1 en CRLF; contenido normalizado idéntico al blob del commit",
     "nota": "Fuera del Motor: no lo modifica ni depende de su .venv. Estado en %LOCALAPPDATA%\\Atlas\\mantenimiento."}
(d / "instalacion.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(m, ensure_ascii=False, indent=1))
