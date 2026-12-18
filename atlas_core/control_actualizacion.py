"""Confianza local independiente de Cloud. Las referencias privadas no se descargan."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
import platform
from pathlib import Path
import re
import subprocess

from . import actualizacion_atlas as aa


def exigir(ok, mensaje):
    if not ok:
        raise aa.ErrorActualizacion(mensaje)


@contextmanager
def exclusivo(estado):
    estado.mkdir(parents=True, exist_ok=True)
    with (estado / "actualizador.lock").open("a+b") as f:
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def anclaje(motor, clase, sha):
    """Blob aprobado fuera del canal de actualización, bajo refs/atlas, nunca origin."""
    exigir(re.fullmatch("[0-9a-f]{64}", sha), "huella inválida")
    ref = f"refs/atlas/{clase}/{sha}"
    r = subprocess.run(["git", "--no-replace-objects", "-C", str(motor), "cat-file", "blob", ref],
                       capture_output=True, timeout=15)
    exigir(r.returncode == 0 and aa._sha(r.stdout) == sha, "falta aprobación local de " + clase)
    return json.loads(r.stdout.decode("utf-8-sig"))


def certificado(motor, d):
    from . import distribucion
    ref = d["distribucion"]
    exigir(set(ref) == {"fecha", "drive_id", "sha256"}, "referencia incompleta")
    distribucion._id(ref["drive_id"])
    if d["version"] in distribucion.CERTIFICADOS:
        m, sha = distribucion.certificado(d["version"])
        exigir(sha == ref["sha256"], "certificado distinto")
    else:
        m = anclaje(motor, "certificados", ref["sha256"])
    exigir(m["version"] == d["version"] and m["fecha"] == ref["fecha"]
           and m["commit_motor"] == d["motor"]["commit"] and m["rama_motor"] == d["motor"]["rama"]
           and type(d["nivel_custodia_minimo"]) is int
           and 1 <= d["nivel_custodia_minimo"] == m["nivel_custodia_minimo"] <= aa.NIVEL_CUSTODIA
           and re.fullmatch("[0-9a-f]{40}", m["commit_desktop"])
           and re.fullmatch("[0-9a-f]{40}", m["commit_kit_casa"])
           and m["commit_kit_casa"] == m["equipos"]["CASA"]["commit"]
           and "OFICINA" in m["equipos"], "par o custodia no certificado")
    return m


# Estados finales de los kits de instalación (LOCALAPPDATA\Atlas\actualizacion_*.json): el equipo
# quedó en un par conocido. Cualquier otro (PREPARADA, EN_CURSO, MOTOR_VERIFICADO,
# RECUPERACION_FALLIDA, desconocido o ilegible) es una instalación sin cerrar.
KIT_CERRADO = frozenset({"INSTALADA", "RECUPERADA", "ABORTADA_SIN_CAMBIOS"})


def kits_cerrados(base):
    """El lanzador no abre Desktop sobre una instalación de kit a medias o con recuperación fallida."""
    for ruta in sorted(Path(base).glob("actualizacion_*.json")):
        try:
            estado = json.loads(ruta.read_text(encoding="utf-8-sig")).get("estado")
        except (OSError, ValueError, AttributeError):
            estado = None
        exigir(estado in KIT_CERRADO, f"kit de instalación sin cerrar: {ruta.name} ({estado or 'ilegible'})")


def sellar(app, manifiesto, sha):
    """Kit: registra el par instalado (Motor + Desktop) contra su certificado, como lo hace el
    actualizador al instalar. Desde entonces el arranque se bloquea si Motor o Desktop divergen."""
    exigir(re.fullmatch("[0-9a-f]{64}", sha or ""), "huella inválida")
    datos = Path(manifiesto).read_bytes()
    exigir(aa._sha(datos) == sha, "certificado distinto")
    m = json.loads(datos.decode("utf-8-sig"))
    exigir(app.recursos is not None and re.fullmatch("[0-9a-f]{40}", m["commit_motor"])
           and aa.commit_actual(app.motor) == m["commit_motor"], "Motor distinto del certificado")
    exigir(not aa._git(app.motor, "status", "--porcelain", "--untracked-files=no").stdout.strip(),
           "el Motor instalado tiene cambios sin commit")
    cotejar(app.recursos, m)
    paquete = aa.empaquetar_desktop(app.recursos)
    with exclusivo(app.estado):
        exigir(not app._diario.exists(), "queda una transacción pendiente")
        previo = app._leer(app._instalado, None) or {}
        registro = {"version": m["version"], "motor_commit": m["commit_motor"],
                    "desktop_paquete_sha256": aa._sha(paquete),
                    "desktop_puente_sha256": aa._sha((app.recursos / aa.PUENTE).read_bytes()),
                    "desktop_asar_sha256": aa._sha((app.recursos / aa.ASAR).read_bytes()),
                    "instalado_en": aa._ahora(), "par_verificado": True,
                    "retirado": previo.get("retirado"), "rama_retirada": previo.get("rama_retirada"),
                    "permiso": None, "instalado_por": "kit", "certificado_sha256": sha}
        app._escribir(app._instalado, registro)
    return {"estado": "SELLADA", "version": m["version"], "motor": m["commit_motor"],
            "desktop_paquete_sha256": registro["desktop_paquete_sha256"]}


def componentes(recursos):
    aa.verificar_asar(recursos / aa.ASAR)
    archivos = [aa.ASAR, aa.PUENTE.as_posix()]
    return [{"archivo": "resources/" + nombre, "bytes": len(datos), "sha256": aa._sha(datos)}
            for nombre in archivos for datos in [(recursos / nombre).read_bytes()]]


def cotejar(recursos, ficha):
    exigir(sorted(ficha["contenido"], key=lambda x: x["archivo"]) == componentes(recursos),
           "ASAR o puente no certificado")


def autorizar(app, d, origen, permiso):
    destino = d["motor"]["commit"]
    paquete = d["desktop"]
    exigir(app.recursos is not None and paquete and d.get("distribucion"),
           "se requiere el par certificado Motor y Desktop")
    exigir(re.fullmatch("[0-9a-f]{40}", destino)
           and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_./-]*", d["motor"]["rama"])
           and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}", d["version"])
           and type(paquete["bytes"]) is int and paquete["bytes"] > 0
           and re.fullmatch("[0-9a-f]{64}", paquete["paquete_sha256"]), "descriptor inválido")
    m = certificado(app.motor, d)
    aa.verificar_commit_publicado(app.motor, m["rama_motor"], destino)
    # Nunca volver a un árbol que no pueda recuperar nuestro diario.
    aa._git(app.motor, "cat-file", "-e", destino + ":atlas_core/control_actualizacion.py")
    if permiso is not None:
        p = anclaje(app.motor, "retornos", permiso)
        exigir(p["equipo"] == platform.node() and p["equipo"] and p["aprobador"].strip()
               and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_./-]*", p["rama_origen"])
               and p["motivo"].strip() and p["origen"] == origen and origen != destino
               and p["paquete_origen"] == aa._sha(aa.empaquetar_desktop(app.recursos))
               and p["descriptor"] == aa._sha(aa._serializar(d))
               and datetime.now(timezone.utc) < datetime.fromisoformat(p["expira"])
               and not (app.estado / ("retorno-" + permiso + ".json")).exists(),
               "retorno no autorizado, usado o vencido")
        aa.verificar_commit_publicado(app.motor, p["rama_origen"], origen)
        aa._git(app.motor, "merge-base", "--is-ancestor", destino, origen)
        return m, p
    if destino == origen:
        # Reparar el puente de un kit solo si el ASAR ya es el certificado.
        exigir(componentes(app.recursos)[0] == next(x for x in m["contenido"]
               if x["archivo"] == "resources/app.asar"), "cambio lateral de Desktop")
    else:
        aa._git(app.motor, "merge-base", "--is-ancestor", origen, destino)
        bases = [m["equipos"][sede]["retorno"] for sede in ("CASA", "OFICINA")]
        actual = componentes(app.recursos)
        exigir(any(f["commit_motor"] == origen and sorted(f["contenido"], key=lambda x: x["archivo"]) == actual
                   for f in bases), "origen no certificado para este salto")
    return m, None


def consumir(motor, permiso, autorizacion):
    # Creación condicional en el mismo repositorio. Cambiar la carpeta de estado
    # o perder el registro de usuario no vuelve a habilitar un permiso gastado.
    entrada = f"refs/atlas/retornos/{permiso}"
    ref = f"refs/atlas/consumidos/{permiso}"
    oid = aa._git(motor, "rev-parse", "--verify", entrada).stdout.strip()
    exigir(anclaje(motor, "retornos", permiso) == autorizacion, "autorización cambió")
    exigir(datetime.now(timezone.utc) < datetime.fromisoformat(autorizacion["expira"]), "permiso vencido")
    aa._git(motor, "update-ref", "--create-reflog", "-m", "Atlas retorno autorizado", ref, oid, "0"*40)
