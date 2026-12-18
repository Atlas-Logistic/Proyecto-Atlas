"""Certificación de versiones a partir de GitHub, Drive privado y custodia Cloud."""
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile
import urllib.request
import zipfile

from . import actualizacion_atlas as aa

# La autorización procede del certificado revisado en Git, nunca de los argumentos del publicador.
CERTIFICADOS = {
    "P0-20261221-8D378D7": (
        Path(__file__).resolve().parents[1] / "docs/p036-fase2-20261221/manifiesto.json",
        "8406394aab23f792182e760a0064d5ab0adb156b0dcc95922880bf221a2106eb",
    ),
    "P0-20261220-A106831": (
        Path(__file__).resolve().parents[1] / "docs/p0-invisibles-20261220/manifiesto.json",
        "28ee8f855b6dd98cd40c960954b7eb7f0d9fe9a75237b06909f072365310f500",
    ),
    "P0-20261219-AD3D28A": (
        Path(__file__).resolve().parents[1] / "docs/lanzador-20261219/manifiesto.json",
        "e948436bc9d7cfef8169299355c9e936789c325f38d477a5a834dd97b2cce76a",
    ),
    "P0-20261218-D0DEC55": (
        Path(__file__).resolve().parents[1] / "docs/unificada-20261218/manifiesto.json",
        "62a0aecaac94faf5d8a5058c2ad650adc6a87b091d3e2db0052d6004bed30922",
    ),
    "P0-20261217-B813E0F": (
        Path(__file__).resolve().parents[1] / "docs/p0-f1-20261217/manifiesto.json",
        "ec439985fbccc393f0628b57393121c262d65f3589ef6ff5d0bab19d9663d4ba",
    ),
    "P0-20261216-A9A0342E": (
        Path(__file__).resolve().parents[1] / "docs/p0-20261216/manifiesto.json",
        "eec8915371570d12a750fae54f5f3b6cf8eb82e863c6c7e452084a386c63f281",
    ),
}


# Versiones certificadas antes de exigir la prueba de arranque por el acceso directo oficial.
SIN_PRUEBA_DE_ARRANQUE = frozenset({"P0-20261216-A9A0342E", "P0-20261217-B813E0F", "P0-20261218-D0DEC55"})


def exigir(ok, motivo):
    if not ok:
        raise aa.ErrorActualizacion("Distribución bloqueada: " + motivo)


def certificado(version):
    exigir(version in CERTIFICADOS, "versión sin certificación")
    ruta, huella = CERTIFICADOS[version]
    datos = ruta.read_bytes()
    exigir(aa._sha(datos) == huella, "certificado local alterado")
    m = json.loads(datos.decode("utf-8-sig"))
    exigir(m["version"] == version and m["nivel_custodia_minimo"] in range(1, aa.NIVEL_CUSTODIA + 1),
           "versión o nivel de custodia del certificado")
    exigir(m["commit_kit_casa"] == m["equipos"]["CASA"]["commit"], "kit CASA contradictorio")
    return m, huella


def _id(valor):
    exigir(re.fullmatch(r"[A-Za-z0-9_-]{10,160}", valor), "ID Drive inválido")
    return valor


def _drive(ident, consulta):
    token = os.environ.get("ATLAS_DRIVE_TOKEN", "").strip()
    exigir(token, "falta acceso de lectura a Drive")
    req = urllib.request.Request("https://www.googleapis.com/drive/v3/files/" + ident + "?" + consulta,
                                 headers={"Authorization": "Bearer " + token, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=60) as r:
        datos = r.read(128 * 1024**2 + 1)
    exigir(len(datos) <= 128 * 1024**2, "objeto demasiado grande")
    return datos


def descargar(ident, fecha, nombre):
    modo = os.environ.get("ATLAS_DRIVE_MODO", "propietario")
    if modo == "compartido":
        from .lector_drive import descargar as leer_compartido
        return leer_compartido(ident, fecha, nombre)
    exigir(modo == "propietario" and "ATLAS_DRIVE_LECTOR_TOKEN" not in os.environ, "modo Drive incompatible")
    actual = _id(ident)
    for esperado in (nombre, fecha, "desktop", "distribucion", "Atlas_plataforma"):
        meta = json.loads(_drive(actual, "fields=name,parents,trashed"))
        exigir(not meta["trashed"] and meta["name"] == esperado and len(meta["parents"]) == 1,
               "fuera del canal oficial de Drive: " + esperado)
        actual = _id(meta["parents"][0])
    exigir(actual == json.loads(_drive("root", "fields=id"))["id"], "raíz de Drive incorrecta")
    return _drive(ident, "alt=media")


def comprobar(datos, ficha):
    exigir(datos and len(datos) == ficha["bytes"] and hashlib.sha256(datos).hexdigest() == ficha["sha256"],
           "tamaño o SHA-256 incorrecto: " + ficha["archivo"])


def _entorno_git():
    secretos = {"ATLAS_DRIVE_TOKEN", "ATLAS_DRIVE_LECTOR_TOKEN", "ATLAS_CLOUD_MOTOR_TOKEN", "ATLAS_PROMOCION_TOKEN"}
    return {k: v for k, v in os.environ.items() if k.upper() not in secretos}


def codigo(repo, rama, sha):
    exigir(re.fullmatch("[0-9a-f]{40}", sha) and re.fullmatch(r"[a-zA-Z0-9_./-]+", rama), "referencia Git inválida")
    url = "https://github.com/Atlas-Logistic/" + repo + ".git"
    ref = "refs/heads/" + rama
    r = subprocess.run(["git", "ls-remote", "--exit-code", url, ref], capture_output=True, env=_entorno_git(), timeout=60)
    exigir(r.returncode == 0 and r.stdout.decode().split() == [sha, ref], "SHA remoto distinto: " + repo + "/" + rama)


def _miembros_zip(zip_, rutas):
    # Comparación exacta, sin resolver segmentos ni descartar barras repetidas.
    directorios = {p.as_posix() for ruta in rutas for p in PurePosixPath(ruta).parents if p.parts}
    vistos = set()
    archivos = {}
    for info in zip_.infolist():
        # filename puede venir normalizado por el sistema o truncado en un NUL.
        nombre = info.orig_filename.replace("\\", "/")
        ruta = nombre.removesuffix("/")
        exigir(ruta not in vistos, "ruta ZIP duplicada")
        vistos.add(ruta)
        if nombre.endswith("/"):
            exigir(ruta in directorios and info.file_size == 0, "directorio ZIP inesperado")
        else:
            exigir(ruta in rutas, "archivo ZIP inesperado")
            archivos[ruta] = info
    exigir(archivos.keys() == rutas, "ZIP incompleto")
    return archivos


def paquete(ficha, fecha):
    codigo("Proyecto-Atlas", ficha["rama_motor"], ficha["commit_motor"])
    codigo("Atlas-Viajes-Desktop", ficha["rama_desktop"], ficha["commit_desktop"])
    exigir(re.fullmatch(r"\d+\.\d+\.\d+([-.][\w.-]+)?", ficha["desktop"]), "versión Desktop")
    z = ficha["zip"]
    exigir(re.fullmatch(r"[\w.-]+\.zip", z["archivo"]), "nombre de paquete")
    datos = descargar(ficha["drive_id"], fecha, z["archivo"])
    comprobar(datos, z)
    rutas = {"resources/app.asar", "resources/app.asar.unpacked/src/consulta_python.py"}
    exigir(len(ficha["contenido"]) == 2 and {x["archivo"] for x in ficha["contenido"]} == rutas, "contenido incompleto")
    with zipfile.ZipFile(io.BytesIO(datos)) as zip_, tempfile.TemporaryDirectory() as tmp:
        miembros = _miembros_zip(zip_, rutas)
        for x in ficha["contenido"]:
            nombre = x["archivo"]
            info = miembros[nombre]
            exigir(info.file_size <= 256 * 1024**2, "miembro demasiado grande")
            contenido = zip_.read(info)
            comprobar(contenido, x)
            ruta = Path(tmp) / nombre
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(contenido)
        return aa.empaquetar_desktop(Path(tmp) / "resources")


def recuperar_kit(kit):
    rama, sha = kit["rama"], kit["commit"]
    codigo("Proyecto-Atlas", rama, sha)
    with tempfile.TemporaryDirectory() as tmp:
        def git(*args):
            return subprocess.run(["git", "-C", tmp, *args], capture_output=True, env=_entorno_git(), timeout=120, check=True).stdout

        git("init", "--bare", "--quiet")
        git("fetch", "--depth=1", "--no-tags", "https://github.com/Atlas-Logistic/Proyecto-Atlas.git",
            "refs/heads/" + rama)
        exigir(git("rev-parse", "FETCH_HEAD").decode().strip() == sha, "kit cambió durante descarga")
        archivos = {}
        for ruta in [kit["actualizar"], kit["instrucciones"], *kit["dependencias"]]:
            exigir(re.fullmatch(r"scripts/migracion_p0/[\w./-]+", ruta) and ".." not in ruta.split("/"),
                   "dependencia fuera del kit")
            exigir(git("ls-tree", sha, "--", ruta).startswith(b"100644 blob "), "dependencia no recuperable")
            archivos[ruta] = git("show", sha + ":" + ruta).decode("utf-8-sig").lower()
            exigir(archivos[ruta].strip(), "archivo vacío")
        return archivos


def procedimientos(equipo, kit, destino):
    archivos = recuperar_kit(kit)
    script = archivos[kit["actualizar"]]
    for ruta, texto in archivos.items():
        if ruta.endswith(".ps1"):
            codigo_ps = "\n".join(l for l in texto.splitlines() if not l.lstrip().startswith("#"))
            codigo_ps = codigo_ps.replace(r"c:\program files\git\cmd\git.exe", "git")
            exigir(not re.search(r"(?i)(?:\b[a-z]:[\\/]|\\\\[^\\]+\\|file://)", codigo_ps),
                   equipo + ": referencia absoluta en " + ruta)
    exigir(kit["actualizar"].endswith(".ps1") and kit["instrucciones"].endswith(".md")
           and all(x in script for x in (equipo.lower(), "actualizar", "revertir", "paqueterecuperacion"))
           and "revertir" in archivos[kit["instrucciones"]], equipo + ": procedimiento incompleto")
    # Desde el 18/12/2026 (P0-20261218-D0DEC55 no abría por el acceso directo y sus 100 comprobaciones no
    # lo detectaron): el kit prueba el arranque real por el acceso directo oficial antes de dar por instalada.
    if destino.get("version") not in SIN_PRUEBA_DE_ARRANQUE:
        exigir("probar-accesodirecto" in script and "acceso directo" in archivos[kit["instrucciones"]],
               equipo + ": falta la prueba de arranque por el acceso directo oficial")
    for rol, ficha in (("nuevo", destino), ("viejo", kit["retorno"])):
        variable = "ziphash" if rol == "nuevo" else "ziprechash"
        patron_zip = rf"""(?m)^\s*\${variable}\s*=\s*['"]([0-9a-f]+)['"]"""
        exigir(re.findall(patron_zip, script) == [ficha["zip"]["sha256"]], equipo + ": ZIP incompatible en " + variable)
        hashes = {x["archivo"]: x["sha256"] for x in ficha["contenido"]}
        for campo, valor in (("motor", ficha["commit_motor"]), ("asar", hashes["resources/app.asar"]),
                             ("py", hashes["resources/app.asar.unpacked/src/consulta_python.py"])):
            patron = rf"""(?m)^\s*\${campo}{rol}\s*=\s*['"]([0-9a-f]+)['"]"""
            exigir(re.findall(patron, script) == [valor], equipo + ": kit incompatible en " + campo + rol)
    # El lanzador del Motor instalado no es un auxiliar del kit: la prueba de arranque lo exige comprobar.
    for nombre in re.findall(r"""[\w.-]+\.ps1(?=['"])""", re.sub(r"scripts[\\/]+iniciar_atlas\.ps1", "", script)):
        exigir(any(r.lower().endswith("/" + nombre) for r in archivos), "auxiliar ausente: " + nombre)


def verificar(ref, version, rama, commit, nivel, local=None):
    """Publicación y cierre requieren siempre la copia remota del certificado."""
    m, huella = certificado(version)
    exigir(set(ref) == {"fecha", "drive_id", "sha256"}, "referencia de manifiesto inesperada")
    fecha = ref["fecha"]
    exigir(ref["sha256"] == huella and fecha == m["fecha"], "referencia distinta del certificado")
    exigir(type(nivel) is int and (rama, commit, nivel) == (m["rama_motor"], m["commit_motor"], m["nivel_custodia_minimo"]),
           "Motor o custodia distintos del certificado")
    datos = descargar(ref["drive_id"], fecha, "manifiesto.json")
    exigir(aa._sha(datos) == huella, "SHA-256 del manifiesto")
    return _verificar_contenido(m, local)


def _verificar_contenido(m, local):
    fecha, commit = m["fecha"], m["commit_motor"]
    exigir(re.fullmatch(r"\d{4}-\d\d-\d\d", fecha), "fecha inválida")
    # Solo el certificado anclado en Git puede reutilizar un ZIP de otra fecha.
    fecha_zip = m.get("fecha_paquete", fecha)
    exigir(isinstance(fecha_zip, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", fecha_zip)
           and fecha_zip <= fecha, "fecha del paquete inválida")
    destino = paquete(m, fecha_zip)
    if local is not None:
        exigir(destino == local, "Desktop local distinto del certificado")
    for equipo in ("CASA", "OFICINA"):
        kit = m["equipos"][equipo]
        base = kit["retorno"]
        exigir((base["commit_motor"], base["commit_desktop"]) != (commit, m["commit_desktop"]), "sin reversión")
        exigir(re.fullmatch(r"\d{4}-\d\d-\d\d", base["fecha"]), "fecha de retorno inválida")
        paquete(base, base["fecha"])
        procedimientos(equipo, kit, m)
    return destino


def validar_candidato(version, local=None, *, manifiesto_drive=None):
    """Sin turno. Si se indica el ID se exige la misma verificación que al publicar."""
    m, huella = certificado(version)
    if manifiesto_drive is None:
        destino = _verificar_contenido(m, local)
    else:
        ref = dict(fecha=m["fecha"], sha256=huella, drive_id=_id(manifiesto_drive))
        destino = verificar(ref, version, m["rama_motor"], m["commit_motor"], m["nivel_custodia_minimo"], local)
    return {"estado": "VALIDADA", "version": version, "manifiesto_sha256": huella,
            "manifiesto_remoto": "VERIFICADO" if manifiesto_drive is not None else "SIN_COMPROBAR",
            "manifiesto_drive": manifiesto_drive, "paquete_bytes": len(destino),
            "motor": m["commit_motor"], "paquete_sha256": aa._sha(destino),
            "publicacion": "NO_EJECUTADA", "instalacion": "NO_EJECUTADA", "cierre": "NO_EJECUTADO"}


def cerrar(cliente, version, sha):
    def vigente():
        archivos = {r: h for r, h, _ in cliente.manifiesto()["archivos"]}
        exigir(archivos.get(aa.RUTA_DESCRIPTOR) == sha, "descriptor no vigente")
        return archivos

    d = aa.leer_descriptor(vigente(), cliente.descargar)
    exigir(d and d["version"] == version and d.get("distribucion") and d["desktop"], "publicación incompleta")
    destino = verificar(d["distribucion"], version, d["motor"]["rama"], d["motor"]["commit"], d["nivel_custodia_minimo"])
    h = d["desktop"]["paquete_sha256"]
    exigir(aa._sha(destino) == h and len(destino) == d["desktop"]["bytes"] and cliente.descargar(h) == destino,
           "paquete Cloud ausente o divergente")
    vigente()
    return {"estado": "CIERRE_VERIFICADO", "distribucion": "VERIFICADA", "version": version,
            "descriptor": sha, "manifiesto": d["distribucion"],
            "verificada_en": aa._ahora(), "equipos": {e: {"instalacion": "SIN_ACREDITAR", "validacion": "SIN_ACREDITAR"}
                                                    for e in ("CASA", "OFICINA")}}
