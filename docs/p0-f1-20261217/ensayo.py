"""Certificacion sin acceso a Cloud operativo. Solo GitHub de lectura y ZIP suministrado."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

VERSION = "P0-20261217-B813E0F"
REPO = Path(__file__).resolve().parents[2]
URL = "https://github.com/Atlas-Logistic/Proyecto-Atlas.git"
SHA = "4b0a00fc7e946a5059d96d8998ee9bf35a714903ce776918140f36fef21c221e"


def exigir(ok, motivo):
    if not ok:
        raise ValueError(motivo)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], timeout=150).decode().strip()


# Este proceso carga el consumidor del clon desechable, incluida la primera version anterior.
CLIENTE = """
from pathlib import Path
from atlas_core import actualizacion_atlas as aa
import json, sys
base=Path.cwd().parent
descriptor=(base/"descriptor.json").read_bytes()
d=json.loads(descriptor)
class Objetos:
    def manifiesto(self):
        return {"version":1, "archivos":[[aa.RUTA_DESCRIPTOR,aa._sha(descriptor),1]]}
    def descargar(self,h):
        if h==aa._sha(descriptor):
            return descriptor
        if h==d["desktop"]["paquete_sha256"]:
            return (base/"paquete.zip").read_bytes()
        raise ValueError("objeto")
a=aa.Actualizador(motor=Path.cwd(), recursos=base/"resources", estado=base/"estado",
                  cliente=Objetos(), proceso_desktop="", desktop_exe=None)
print(json.dumps(a.actualizar()))
"""


def ensayo(tmp, original, retornos):
    for k in list(os.environ):
        if k.startswith("ATLAS_"):
            del os.environ[k]
    datos = tmp / "datos"
    datos.mkdir()
    os.environ.update(ATLAS_DATA_DIR=str(datos), ATLAS_RAIZ_MBT=str(datos), LOCALAPPDATA=str(tmp),
                      SOLO_DATOS_SINTETICOS="1", GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1")
    sys.path.insert(0, str(REPO))
    from atlas_core import distribucion as d, actualizacion_atlas as aa
    m, h = d.certificado(VERSION)
    viejo = m["equipos"]["CASA"]["retorno"]
    b = original.read_bytes()
    d.comprobar(b, m["zip"])
    def copia(i, fecha, nombre):
        exigir((i, fecha, nombre) == (m["drive_id"], m["fecha_paquete"], m["zip"]["archivo"]), "ZIP inesperado")
        return b
    d.descargar = copia
    resultado = d.validar_candidato(VERSION)
    exigir(resultado["paquete_sha256"] == SHA, "paquete normalizado")
    print(json.dumps(resultado), flush=True)
    with zipfile.ZipFile(original) as z:
        for item in m["contenido"]:
            ruta = tmp / item["archivo"]
            ruta.parent.mkdir(parents=True, exist_ok=True)
            contenido = z.read(next(i for i in z.infolist() if i.filename.replace(chr(92), "/")==item["archivo"]))
            d.comprobar(contenido, item)
            ruta.write_bytes(contenido)
    paquete = aa.empaquetar_desktop(tmp / "resources")
    exigir(sha(paquete) == SHA, "recursos")
    (tmp / "paquete.zip").write_bytes(paquete)
    # Origen privado local para que el consumidor no use identidad ni red.
    bare = tmp / "origen.git"
    git(tmp, "init", "-q", "--bare", str(bare))
    for f in (m, viejo):
        ref = "refs/heads/" + f["rama_motor"]
        git(bare, "fetch", "-q", "--no-tags", "--depth=12", URL, ref + ":" + ref)
        exigir(git(bare, "rev-parse", ref) == f["commit_motor"], "punta")
    for pc, kit in m["equipos"].items():
        archivo = kit["archivo_retorno"]
        ruta = retornos / archivo["archivo"]
        d.comprobar(ruta.read_bytes(), archivo)
        with zipfile.ZipFile(ruta) as z:
            ficha = json.loads(z.read("ficha.json"))
            exigir(ficha["equipo"] == pc and ficha["motor"] == viejo["commit_motor"], "retorno")
            exigir(z.read(m["zip"]["archivo"]) == b and z.testzip() is None, "ZIP interno")
            arbol = subprocess.check_output(["git", "-C", str(bare), "ls-tree", "-rz", ficha["motor"]])
            for fila in arbol.split(bytes(1))[:-1]:
                meta, nombre = fila.split(b"\t", 1)
                blob = z.read("motor/" + nombre.decode())
                oid = hashlib.sha1(b"blob " + str(len(blob)).encode() + bytes(1) + blob).hexdigest()
                exigir(oid == meta.split()[2].decode(), "arbol de retorno")
        print(pc, "retorno verificado", flush=True)
    motor = tmp / "motor"
    git(tmp, "clone", "-q", "--no-local", "-b", viejo["rama_motor"], str(bare), str(motor))
    git(motor, "switch", "-q", "--detach")
    perfil = datos / "testigo.txt"
    perfil.write_bytes(b"solo sintetico")
    env = {k:v for k,v in os.environ.items() if k.upper() in (
        "SYSTEMROOT","PATH","PATHEXT","COMSPEC","WINDIR","TEMP","TMP","LOCALAPPDATA","ATLAS_DATA_DIR",
        "ATLAS_RAIZ_MBT","SOLO_DATOS_SINTETICOS","GIT_TERMINAL_PROMPT","GIT_NO_REPLACE_OBJECTS")}
    env.update(USERPROFILE=str(tmp), HOME=str(tmp), PYTHONUTF8="1", TEMP=str(tmp), TMP=str(tmp))
    for f, esperado in [(m,"ACTUALIZADA"),(m,"AL_DIA"),(viejo,"ACTUALIZADA"),(viejo,"AL_DIA")]:
        desc = dict(tipo=aa.TIPO_DESCRIPTOR, formato=1, version=VERSION if f is m else "RETORNO-SINTETICO",
                    nivel_custodia_minimo=1, motor=dict(rama=f["rama_motor"], commit=f["commit_motor"]),
                    desktop=dict(paquete_sha256=SHA, bytes=len(paquete)),
                    distribucion=dict(sha256=h if f is m else d.certificado("P0-20261216-A9A0342E")[1],
                                      drive_id="simulado-f1", fecha=f["fecha"]))
        (tmp / "descriptor.json").write_bytes(aa._serializar(desc))
        salida = subprocess.check_output([sys.executable,"-B","-c",CLIENTE],cwd=motor,env=env,timeout=350)
        r = json.loads(salida.splitlines()[-1])
        print(r, flush=True)
        exigir(r["estado"] == esperado and git(motor,"rev-parse","HEAD") == f["commit_motor"], "transicion")
        exigir(aa.empaquetar_desktop(tmp / "resources") == paquete, "Desktop alterado")
        exigir(perfil.read_bytes() == b"solo sintetico", "testigo alterado")
        exigir(not (tmp/"estado"/"actualizacion_en_curso.json").exists(), "diario inconcluso")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temporal:
        ensayo(Path(temporal), Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
