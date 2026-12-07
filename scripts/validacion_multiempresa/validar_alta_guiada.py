"""Validación del ALTA GUIADA (alta_empresa.py --guiado), 07/12/2026.

El propietario de Atlas crea una empresa y su administrador inicial respondiendo
preguntas: sin editar archivos ni ejecutar comandos. Mundo sintético local:

  * MBT ficticia con su registro de identidad (admin.mbt) y el propietario de
    Atlas en <drive>/Atlas_plataforma; raíces tratadas como Drive (turno exigido).
  * Worker de PRODUCCIÓN (código del checkout indicado, p. ej. dd8b61e) en proceso
    sobre D1/R2 en memoria (servidor_secreto.mjs); el secreto CLOUD_MOTOR_TOKENS_JSON
    lo cambia secreto_prueba.py, sustituto de `wrangler secret`.
  * Empresas ficticias: Transportes Andes Guiada, Cordillera Guiada, Pirata Guiada.

    python scripts/validacion_multiempresa/validar_alta_guiada.py <mundo> <checkout cloud> <checkout desktop>

Nunca toca G:, el LOCALAPPDATA ni el registro reales, Cloudflare ni MBT real.
Escribe <mundo>/../evidencia/validacion_alta_guiada.json; sale 1 si algo falla.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

MOTOR = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
MUNDO = Path(sys.argv[1]).resolve()
CLOUD = Path(sys.argv[2]).resolve()
DESKTOP = Path(sys.argv[3]).resolve()
EVIDENCIA = MUNDO.parent / "evidencia"
PY = sys.executable

DRIVE = MUNDO / "drive"
MBT = DRIVE / "Atlas"
EMPRESAS = DRIVE / "Atlas_empresas"
PLATAFORMA = DRIVE / "Atlas_plataforma" / "usuarios_plataforma.json"
MAPA = DRIVE / "Atlas_plataforma" / "cloud_motor_tokens.json"
LOCAL = MUNDO / "LocalAppData"
CREDENCIALES = MUNDO / "credenciales_prueba.json"
SECRETO, SECRETO_LOG = MUNDO / "secreto_worker.json", MUNDO / "secreto_llamadas.log"
CLOUD_MBT, TOKEN_MBT = "empresa-prueba-javier", "token-motor-mbt-ficticio"
CLAVE_PROP, CLAVE_ADMIN_MBT = "Propietario-Ficticio-2026", "AdminMBT-Ficticio-2026"
ANDES = ("Transportes Andes Guiada", "transportes-andes-guiada", "Andes-Admin-Ficticio-26")
CORD = ("Cordillera Guiada", "cordillera-guiada", "Cordillera-Admin-Fict-26")
PIRATA = ("Pirata Guiada", "pirata-guiada", "Pirata-Admin-Ficticio-26")
RAICES = [MBT] + [EMPRESAS / e[1] for e in (ANDES, CORD, PIRATA)]

resultados: list[dict] = []


def registrar(etapa: str, prueba: str, ok: bool, detalle: object = "") -> None:
    resultados.append({"etapa": etapa, "prueba": prueba, "ok": bool(ok), "detalle": detalle})
    print(("OK   " if ok else "FALLA") + f" [{etapa}] {prueba}" + ("" if ok else f" :: {str(detalle)[:900]}"), flush=True)


def base_env(**extra) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ATLAS_", "OPENROUTER", "CLOUD_", "PRUEBA_"))}
    env.update(LOCALAPPDATA=str(LOCAL), PYTHONIOENCODING="utf-8", PYTHONUTF8="1", SSL_CERT_FILE=str(MUNDO / "tls" / "cert.pem"),
               ATLAS_EXCLUSION_RAICES=os.pathsep.join(map(str, RAICES)),
               PRUEBA_SECRETO=str(SECRETO), PRUEBA_SECRETO_LOG=str(SECRETO_LOG), **extra)
    return env


def env_empresa(empresa: str) -> dict[str, str]:
    variable = f"ATLAS_CLOUD_MOTOR_TOKEN__{empresa.upper().replace('-', '_')}"
    env = base_env(PYTHONPATH=str(MOTOR), ATLAS_EMPRESA_ID=empresa, ATLAS_RAIZ_MBT=str(MBT), ATLAS_DATA_DIR=str(EMPRESAS / empresa))
    env[variable] = json.loads(CREDENCIALES.read_text(encoding="utf-8")).get(variable, "") if CREDENCIALES.is_file() else ""
    return env


def env_mbt() -> dict[str, str]:
    return base_env(PYTHONPATH=str(MOTOR), ATLAS_DATA_DIR=str(MBT), ATLAS_CLOUD_MOTOR_TOKEN=TOKEN_MBT)


def correr(cmd: list[str], env: dict, entrada: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, input=entrada, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=MOTOR, timeout=900)


def huellas(raiz: Path) -> dict[str, str]:
    return {p.relative_to(raiz).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(raiz.rglob("*")) if p.is_file()} if raiz.exists() else {}


def llamadas() -> list[str]:
    return SECRETO_LOG.read_text(encoding="utf-8").split() if SECRETO_LOG.is_file() else []


# ------------------------------------------------------------------ mundo
def preparar() -> None:
    if MUNDO.exists():
        shutil.rmtree(MUNDO)
    cat = MBT / "catalogos_privados"
    cat.mkdir(parents=True)
    (MBT / "operacion" / "actual").mkdir(parents=True)
    (LOCAL / "Atlas").mkdir(parents=True)
    (cat / "choferes.json").write_text(json.dumps({"123456785": {"nombre": "LUIS MBTMARCA REYES", "activo": True}}), encoding="utf-8")
    (cat / "usuarios_mobile.json").write_text(json.dumps({"schema_version": 1, "usuarios": {}}), encoding="utf-8")
    (MBT / "operacion" / "actual" / "estado.json").write_text(json.dumps({"marcador": "MBTMARCA"}), encoding="utf-8")
    (LOCAL / "Atlas" / "desktop_operacion.json").write_text(json.dumps({"raiz": str(MBT)}), encoding="utf-8")
    sys.path.insert(0, str(MOTOR))
    from atlas_core.mobile import hash_password  # sólo el formato de hash; no abre contexto de empresa
    (cat / "desktop_usuarios.json").write_text(json.dumps({
        "version": 1, "empresa_id": "mbt", "exigir_identidad": False, "auditoria": [],
        "usuarios": [{"usuario": "admin.mbt", "nombre": "Administrador MBT", "rol": "administrador_empresa", "activo": True,
                      "password_hash": hash_password(CLAVE_ADMIN_MBT), "credencial_version": 1}]}), encoding="utf-8")
    r = correr([PY, "-B", str(MOTOR / "usuarios_atlas.py"), "plataforma-inicializar", "--usuario", "propietario.atlas",
                "--nombre", "Propietario de Atlas"], env_mbt(), entrada=CLAVE_PROP + "\n")
    if r.returncode != 0 or not PLATAFORMA.is_file():
        raise RuntimeError("no se creó el propietario sintético: " + r.stdout + r.stderr)
    tls = MUNDO / "tls"
    tls.mkdir()
    openssl = next(p for p in (shutil.which("openssl"), r"C:\Program Files\Git\usr\bin\openssl.exe") if p and Path(p).is_file())
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=127.0.0.1",
                    "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", str(tls / "key.pem"), "-out", str(tls / "cert.pem")],
                   check=True, capture_output=True)


class Worker:
    def __init__(self) -> None:
        self.ssl = ssl.create_default_context(cafile=str(MUNDO / "tls" / "cert.pem"))
        config = MUNDO / "worker.json"
        config.write_text(json.dumps({
            "env": {"CLOUD_MOTOR_AUTH_SECRET": TOKEN_MBT, "CLOUD_MOTOR_EMPRESA_ID": CLOUD_MBT,
                    "CLOUD_MOBILE_AUTH_SECRET": "secreto-mobile-ficticio"},
            "archivo_tokens": str(SECRETO),
            "tls": {"cert": str(MUNDO / "tls" / "cert.pem"), "key": str(MUNDO / "tls" / "key.pem")}}), encoding="utf-8")
        # Salida a archivo: el Worker registra cada petición y una tubería sin leer lo bloquearía.
        self.log = MUNDO / "worker.log"
        self.p = subprocess.Popen(["node", str(AQUI / "servidor_secreto.mjs"), str(CLOUD), str(config)],
                                  stdout=self.log.open("w"), stderr=subprocess.STDOUT)
        import time
        for _ in range(300):
            listo = [l for l in self.log.read_text(errors="replace").splitlines() if l.startswith("LISTO ")]
            if listo or self.p.poll() is not None:
                break
            time.sleep(0.1)
        if not listo:
            raise RuntimeError("Worker local no inició: " + self.log.read_text(errors="replace")[-1500:])
        self.url = f"https://127.0.0.1:{listo[0].split()[1]}"

    def estado(self, token: str) -> int:
        req = urllib.request.Request(self.url + "/api/motor/estado/manifiesto", headers={"authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=30, context=self.ssl) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def tabla(self, nombre: str) -> list:
        with urllib.request.urlopen(self.url + f"/__prueba/tabla/{nombre}", timeout=30, context=self.ssl) as r:
            return json.loads(r.read())

    def cerrar(self) -> None:
        self.p.kill()


def guiado(w: Worker, respuestas: list[str], **extra) -> tuple[int, str]:
    """El asistente, con las respuestas que escribiría el propietario (una por línea)."""
    cmd = [PY, "-B", str(MOTOR / "alta_empresa.py"), "--guiado", "--raiz-mbt", str(MBT),
           "--credenciales", f"archivo:{CREDENCIALES}", "--cloud-url", w.url, "--cloud-repo", str(MUNDO),
           "--registrar-secreto", f"comando:{AQUI / 'secreto_prueba.py'}", "--espera-cloud", "10"]
    EVIDENCIA.mkdir(parents=True, exist_ok=True)
    n = len(list(EVIDENCIA.glob("asistente_*.txt"))) + 1
    informe = EVIDENCIA / f"asistente_{n:02d}_informe.json"
    r = correr(cmd + ["--informe", str(informe)], base_env(**extra), entrada="\n".join(respuestas) + "\n")
    (EVIDENCIA / f"asistente_{n:02d}.txt").write_text(f"codigo de salida {r.returncode}\n\n{r.stdout}{r.stderr}", encoding="utf-8")
    pasos = json.loads(informe.read_text(encoding="utf-8")).get("pasos", []) if informe.is_file() else []
    CODIGOS[:] = [p.get("codigo") for p in pasos if p.get("codigo")]
    return r.returncode, r.stdout + r.stderr


CODIGOS: list[str] = []  # códigos técnicos del último informe (no se muestran al propietario)


def nueva(empresa: tuple, *claves: str) -> list[str]:
    """Primera vez: nombre, identificador (sugerido), usuario y nombre del admin (sugeridos), CREAR, claves."""
    return [empresa[0], "", "", "", "CREAR", *claves]


def retomar(empresa: tuple, *claves: str) -> list[str]:
    return [empresa[0], "", "CREAR", *claves]


def token(empresa: str) -> str:
    return json.loads(CREDENCIALES.read_text(encoding="utf-8"))[f"ATLAS_CLOUD_MOTOR_TOKEN__{empresa.upper().replace('-', '_')}"]


def registro(empresa: str) -> dict:
    ruta = EMPRESAS / empresa / "catalogos_privados" / "desktop_usuarios.json"
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.is_file() else {}


def ingreso(env: dict, usuario: str, clave: str, *plataforma: str) -> dict:
    """Mismo camino que Desktop: usuarios_atlas.py iniciar-sesion (contraseña por stdin)."""
    r = correr([PY, "-B", str(MOTOR / "usuarios_atlas.py"), "iniciar-sesion", "--usuario", usuario, *plataforma], env,
               entrada=clave + "\n")
    try:
        salida = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        salida = {"error": (r.stderr or r.stdout)[-300:]}
    if salida.get("sesion"):
        correr([PY, "-B", str(MOTOR / "usuarios_atlas.py"), "cerrar-sesion"], {**env, "ATLAS_SESION": salida["sesion"]})
    return {"codigo": r.returncode, "rol": salida.get("rol"), "empresa": salida.get("empresa_id"),
            "error": salida.get("codigo") or salida.get("error")}


# ----------------------------------------------------------------- fases
def fase_cancelar(w: Worker) -> None:
    rc, salida = guiado(w, [ANDES[0], "", "", "", "no"])
    registrar("cancelar", "sin escribir CREAR no se crea nada (ni empresa, ni plan, ni credencial, ni Cloud)",
              rc == 0 and not EMPRESAS.exists() and not (LOCAL / "Atlas" / "empresas").exists()
              and not CREDENCIALES.exists() and not llamadas(), (rc, salida[-800:]))
    rc, salida = guiado(w, ["MBT", "mbt"])
    registrar("cancelar", "el identificador mbt se rechaza sin escribir nada", rc == 2 and not EMPRESAS.exists(), (rc, salida[-500:]))


def fase_cloudflare_caido(w: Worker) -> None:
    rc, salida = guiado(w, nueva(ANDES), PRUEBA_SECRETO_FALLA="list")
    reg = registro(ANDES[1])
    registrar("cloud", "Cloudflare sin sesión: queda PENDIENTE (3), empresa registrada, sin administrador ni secreto",
              rc == 3 and (EMPRESAS / ANDES[1] / "catalogos_privados" / "empresa_identidad.json").is_file()
              and not reg.get("usuarios") and not SECRETO.exists() and not MAPA.exists() and "CLOUDFLARE_NO_DISPONIBLE" in CODIGOS,
              (rc, salida[-1200:]))
    registrar("cloud", "el propietario puede rehusar abrir el navegador; el aviso es repetir el asistente, sin comandos técnicos",
              "¿Abrir el navegador" in salida and "Vuelva a abrir este asistente" in salida and "login" not in llamadas()
              and not any(t in salida for t in TECNICOS), salida[-900:])


TECNICOS = ("--", "CLOUD_MOTOR_TOKENS_JSON", "wrangler", "secret put", "PASO HUMANO")


def fase_propietario_errado(w: Worker) -> None:
    rc, salida = guiado(w, retomar(ANDES, "SI", "clave-equivocada-xyz", ANDES[2], ANDES[2]), PRUEBA_SECRETO_FALLA="list")
    registrar("cloud", "al repetir, acepta iniciar sesión en Cloudflare y el asistente registra la empresa; Cloud la reconoce",
              llamadas().count("login") == 1
              and json.loads(SECRETO.read_text(encoding="utf-8")) == {hashlib.sha256(token(ANDES[1]).encode()).hexdigest(): f"cloud-{ANDES[1]}"}
              and w.estado(token(ANDES[1])) == 200 and "[HECHO     ] cloud-registro" in salida, (rc, salida[-1200:]))
    registrar("administrador", "contraseña del propietario errónea: se detiene (2) y no crea administrador",
              rc == 2 and not registro(ANDES[1]).get("usuarios") and "CREDENCIALES_INVALIDAS" in CODIGOS, (rc, salida[-1200:]))


def fase_completa(w: Worker, mbt_antes: dict, plataforma_antes: str) -> None:
    rc, salida = guiado(w, retomar(ANDES, CLAVE_PROP, ANDES[2], ANDES[2]))
    reg = registro(ANDES[1])
    admin = f"admin.{ANDES[1]}"
    registrar("alta", "repetición completa: código 0 con administrador creado y verificación final",
              rc == 0 and "[HECHO     ] administrador" in salida and "[YA_ESTABA ] verificar" in salida and "LISTO." in salida,
              (rc, salida[-1500:]))
    registrar("alta", "lo que ve el propietario no contiene opciones de consola ni nombres de secretos",
              not any(t in salida for t in TECNICOS), [t for t in TECNICOS if t in salida])
    usuarios = [(u["usuario"], u["rol"], u["activo"]) for u in reg.get("usuarios", [])]
    registrar("administrador", "registro de la empresa: sólo su administrador, exigencia DESACTIVADA, auditado por el propietario",
              usuarios == [(admin, "administrador_empresa", True)] and reg.get("exigir_identidad") is False
              and reg.get("empresa_id") == ANDES[1]
              and [a.get("actor") for a in reg.get("auditoria", [])] == ["plataforma:propietario.atlas"], reg.get("auditoria"))
    registrar("administrador", "propietario y administrador separados: el propietario no queda en la empresa ni el admin en la plataforma",
              all(u["usuario"] != "propietario.atlas" for u in reg["usuarios"])
              and [u["usuario"] for u in json.loads(PLATAFORMA.read_text(encoding="utf-8"))["usuarios"]] == ["propietario.atlas"]
              and hashlib.sha256(PLATAFORMA.read_bytes()).hexdigest() == plataforma_antes, usuarios)
    env = env_empresa(ANDES[1])
    registrar("ingreso", "el administrador entra a su empresa por el camino de Desktop (usuarios_atlas iniciar-sesion)",
              ingreso(env, admin, ANDES[2]) == {"codigo": 0, "rol": "administrador_empresa", "empresa": ANDES[1], "error": None},
              ingreso(env, admin, ANDES[2]))
    rechazos = {"admin_en_mbt": ingreso(env_mbt(), admin, ANDES[2]),
                "admin_mbt_en_empresa": ingreso(env, "admin.mbt", CLAVE_ADMIN_MBT),
                "propietario_como_usuario": ingreso(env, "propietario.atlas", CLAVE_PROP)}
    registrar("ingreso", "rechazos: el admin nuevo no entra a MBT, admin.mbt no entra a la empresa, el propietario no opera",
              all(r["codigo"] != 0 and r["rol"] is None for r in rechazos.values()), rechazos)
    marca = json.loads((EMPRESAS / ANDES[1] / "catalogos_privados" / "empresa_identidad.json").read_text(encoding="utf-8"))
    registrar("registro", "marca de la empresa con el nombre escrito y los identificadores sugeridos",
              (marca.get("empresa_id"), marca.get("nombre"), marca.get("cloud_id")) == (ANDES[1], ANDES[0], f"cloud-{ANDES[1]}"), marca)
    registrar("cloud", "MBT sigue reconocida por el Worker con su secreto propio", w.estado(TOKEN_MBT) == 200)
    marcas = {m["empresa_id"] for m in w.tabla("estado_operativo_marca")}
    registrar("custodia", "custodia Cloud de la empresa sembrada bajo su propio identificador Cloud",
              f"cloud-{ANDES[1]}" in marcas, sorted(marcas))
    r = correr(["node", "-e", f"const e=require({json.dumps(str(DESKTOP / 'src' / 'empresa_desktop.js'))});"
                f"console.log(JSON.stringify(e.listarEmpresas({json.dumps(str(MBT))})))"], base_env())
    lista = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else r.stderr
    registrar("desktop", "Desktop instalado (empresa_desktop.listarEmpresas) ofrece MBT y la empresa nueva",
              lista == [{"id": "mbt", "nombre": "MBT"}, {"id": ANDES[1], "nombre": ANDES[0]}], lista)
    registrar("aislamiento", "MBT ficticia byte a byte idéntica (incluido su registro de identidad)", huellas(MBT) == mbt_antes)


def fase_idempotente(w: Worker) -> None:
    antes, puts = huellas(EMPRESAS / ANDES[1] / "catalogos_privados"), llamadas().count("put")
    rc, salida = guiado(w, retomar(ANDES))  # sin contraseñas: no debe pedirlas
    registrar("idempotencia", "tercera vez: código 0, nada nuevo, sin pedir contraseñas ni tocar el secreto",
              rc == 0 and "[HECHO" not in salida and "Contraseña" not in salida and llamadas().count("put") == puts
              and huellas(EMPRESAS / ANDES[1] / "catalogos_privados") == antes, (rc, salida[-1200:]))


def fase_tercera(w: Worker) -> None:
    rc, salida = guiado(w, nueva(CORD, CLAVE_PROP, CORD[2], CORD[2]))
    mapa = json.loads(SECRETO.read_text(encoding="utf-8"))
    registrar("tercera", "otra empresa: alta completa y el secreto conserva la entrada de la anterior",
              rc == 0 and sorted(mapa.values()) == sorted([f"cloud-{ANDES[1]}", f"cloud-{CORD[1]}"])
              and w.estado(token(ANDES[1])) == 200 and w.estado(token(CORD[1])) == 200 and w.estado(TOKEN_MBT) == 200,
              (rc, mapa, salida[-1000:]))
    plan = LOCAL / "Atlas" / "empresas" / ANDES[1] / "alta" / "plan.json"
    plan.rename(plan.with_suffix(".otro_equipo"))  # como en un equipo que no hizo el alta
    antes = huellas(EMPRESAS / ANDES[1])
    rc, salida = guiado(w, ["Otra Andes", ANDES[1], "", "", "CREAR"])
    plan.with_suffix(".otro_equipo").rename(plan)
    registrar("tercera", "una empresa existente no se da de alta otra vez desde un equipo sin su plan (2, nada escrito)",
              rc == 2 and "ya existe" in salida and huellas(EMPRESAS / ANDES[1]) == antes, (rc, salida[-600:]))


def fase_sin_respaldo(w: Worker) -> None:
    secreto_antes = SECRETO.read_text(encoding="utf-8")
    MAPA.rename(MAPA.with_suffix(".retirado"))
    rc, salida = guiado(w, nueva(PIRATA, CLAVE_PROP, PIRATA[2], PIRATA[2]))
    registrar("guarda", "secreto existente sin mapa de huellas: no se reemplaza (PENDIENTE 3), las empresas siguen reconocidas",
              rc == 3 and "SECRETO_SIN_RESPALDO" in CODIGOS and "requiere asistencia técnica" in salida
              and SECRETO.read_text(encoding="utf-8") == secreto_antes
              and w.estado(token(ANDES[1])) == 200 and w.estado(token(CORD[1])) == 200 and not registro(PIRATA[1]).get("usuarios"),
              (rc, salida[-1000:]))


def fase_barrido() -> None:
    claves = [CLAVE_PROP, CLAVE_ADMIN_MBT, ANDES[2], CORD[2], PIRATA[2], "clave-equivocada-xyz"]
    hallados = {c: [str(p.relative_to(MUNDO)) for p in MUNDO.rglob("*") if p.is_file() and c.encode() in p.read_bytes()]
                for c in claves}
    registrar("secretos", "ninguna contraseña en disco (drive, LocalAppData, informes, registros)",
              not any(hallados.values()), hallados)
    tokens = json.loads(CREDENCIALES.read_text(encoding="utf-8")).values()
    en_drive = [str(p) for p in DRIVE.rglob("*") if p.is_file() and any(t.encode() in p.read_bytes() for t in tokens)]
    registrar("secretos", "ningún token Motor en las carpetas sincronizadas (sólo su huella sha256)", not en_drive, en_drive)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    preparar()
    mbt_antes = huellas(MBT)
    plataforma_antes = hashlib.sha256(PLATAFORMA.read_bytes()).hexdigest()
    w = Worker()
    try:
        fase_cancelar(w)
        fase_cloudflare_caido(w)
        fase_propietario_errado(w)
        fase_completa(w, mbt_antes, plataforma_antes)
        fase_idempotente(w)
        fase_tercera(w)
        fase_sin_respaldo(w)
        fase_barrido()
        registrar("aislamiento", "MBT ficticia byte a byte idéntica al final", huellas(MBT) == mbt_antes)
    finally:
        w.cerrar()
    EVIDENCIA.mkdir(parents=True, exist_ok=True)
    total, ok = len(resultados), sum(r["ok"] for r in resultados)
    (EVIDENCIA / "validacion_alta_guiada.json").write_text(json.dumps(
        {"motor": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=MOTOR).stdout.strip(),
         "cloud": str(CLOUD), "desktop": str(DESKTOP), "total": total, "ok": ok, "resultados": resultados},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{ok}/{total} verificaciones")
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
