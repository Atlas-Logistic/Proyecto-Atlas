"""Revisión independiente de la selección del periódico antes de aplicar. Sólo lectura (git ls-remote es lectura)."""
import collections, json, os, subprocess, sys
from pathlib import Path
sys.path.insert(0, os.path.join(os.environ["LOCALAPPDATA"], "Atlas", "herramientas", "almacenamiento"))
import mantenimiento_almacenamiento as ma  # noqa: E402
c = ma.contexto("CASA"); res = ma.reservas(c); ajenas = ma.menciones_ajenas(c)
r = json.load(open(sys.argv[1], encoding="utf-8"))
def g(ruta, *a):
    p = subprocess.run(["git", "--no-optional-locks", "-C", ruta, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout.strip()
problemas, por, remotos = [], collections.Counter(), {}
for e in r["elegidos"]:
    ruta = e["ruta"]; por[f'{e["clase"]}/{e["accion"]}'] += 1
    if ma.candidata_segura(c, ruta): problemas.append(("vetada", ruta))
    if any(ma.nombre_ajeno(c, x) for x in Path(ruta).parts): problemas.append(("nombre ajeno", ruta))
    if ma.mencionada(ruta, ajenas): problemas.append(("citada por otro agente", ruta))
    if ma.dentro(ruta, c["pruebas"]):
        top = Path(ruta).resolve().relative_to(Path(c["pruebas"]).resolve()).parts[0].lower()
        x = res.get(top)
        if not x or not x["liberada"] or x["agente"] != "Claude Code": problemas.append(("dueño", ruta, x and x["agente"]))
    if e["clase"] == "RESPALDO_KIT" and any(k in ruta for k in ("consolidada-rutas", "retencion-reportes", "consolidacion-entregas", "normalizacion-direcciones-v2")):
        problemas.append(("respaldo de reversión", ruta))
    if e["clase"] in ("WORKTREE", "CLON_GIT"):
        cod, st = g(ruta, "status", "--porcelain")
        sucio = [l for l in st.splitlines() if not l.startswith("??")]
        extra = [l for l in st.splitlines() if l.startswith("??") and not l.rstrip("/").endswith(".venv")]
        if cod or sucio or (extra and e["accion"] != ma.ARCHIVAR): problemas.append(("git sucio", ruta, st[:120]))
        cod, ramas = g(ruta, "branch", "-r", "--contains", "HEAD", "--format=%(refname:short) %(objectname)")
        ok = False
        for linea in ramas.splitlines():
            nombre, sha = linea.split()
            remoto, rama = nombre.split("/", 1)
            clave = (g(ruta, "rev-parse", "--git-common-dir")[1], remoto, rama)
            if clave not in remotos:
                remotos[clave] = g(ruta, "ls-remote", remoto, f"refs/heads/{rama}")[1].split("\t")[0]
            if remotos[clave] == sha:
                ok = True; break
        if not ok: problemas.append(("HEAD no verificado en GitHub", ruta))
print(json.dumps({"plan": r["plan"], "elegidos": len(r["elegidos"]), "bytes": sum(e["bytes"] for e in r["elegidos"]),
                  "por_clase": por, "remotos_consultados": len(remotos), "problemas": problemas}, ensure_ascii=False, indent=1))
sys.exit(1 if problemas else 0)
