"""Incorporación COMPLETA de una segunda empresa ficticia (consolidación Motor comercial, 07/12/2026).

Un solo recorrido, con el Motor de este checkout y el Worker del checkout Cloud
indicado (p. ej. 73145e4 + autoridad D1), en un mundo sintético local:

  1. el propietario de Atlas crea la empresa con el asistente guiado
     (alta_empresa.py --guiado): registro, credencial Motor, Cloud, custodia y
     administrador inicial;
  2. el administrador inicia sesión en su empresa (camino de Desktop) y en Cloud;
  3. alta del chofer: el chofer entra al catálogo de la empresa
     (alta_chofer_mobile.py --solo-chofer, bajo el escritor) y su cuenta Mobile la
     crea el administrador (usuarios_atlas.py mobile-crear = lo que hace la ficha
     del chofer en Desktop);
  4. el chofer inicia sesión en Mobile y envía una guía; el PULL de ESA empresa la
     recibe en SU raíz (MBT envía otra con el mismo envio_id y no se cruzan);
  5. los mecanismos heredados no sobrescriben la cuenta administrada
     (migrar_usuario_mobile_cloud.py UPSERT / --reactivar / cuenta paralela,
     usuarios_atlas.py reactivar-chofer, SQL directo), y el administrador sigue
     gestionándola;
  6. MBT ficticia intacta y su cuenta Mobile heredada sigue igual.

    python scripts/validacion_multiempresa/validar_incorporacion_empresa.py <mundo> <checkout cloud> <checkout desktop>

Nunca toca G:, el LOCALAPPDATA ni el registro reales, Cloudflare ni MBT real (sólo
calcula huellas de lectura de los registros reales). No activa la identidad de
MBT. Escribe <mundo>/../evidencia/validacion_incorporacion_empresa.json; sale 1 si
algo falla.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar_alta_guiada as vg  # noqa: E402  (lee <mundo> <cloud> <desktop> de sys.argv)

MOTOR, MUNDO, CLOUD, PY = vg.MOTOR, vg.MUNDO, vg.CLOUD, vg.PY
EVIDENCIA = vg.EVIDENCIA
SUR = ("Transportes Sur Ficticia", "transportes-sur-ficticia", "Sur-Admin-Ficticio-2026")
SUR_ID, SUR_CLOUD, SUR_ADMIN = SUR[1], f"cloud-{SUR[1]}", f"admin.{SUR[1]}"
RAIZ_SUR = vg.EMPRESAS / SUR_ID
CHOFER = {"rut": "11.640.500-8", "id": "116405008", "nombre": "PEDRO SURMARCA ROJAS", "usuario": "sur.pedro"}
CLAVES = {"chofer": "Pedro-Sur-Mobile-1", "chofer_legado": "Pedro-Legado-Vieja-1", "paralela": "Pedro-Paralela-1",
          "mbt_chofer": "Luis-MBT-Mobile-1"}
SECRETO_ADMIN = "secreto-admin-ficticio-" + "fedcba9876543210" * 2
ENVIO_ID = "guia-incorporacion-910001"
ASAR_REAL = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Atlas Viajes" / "resources" / "app.asar"  # antes de aislar el entorno
registrar, resultados = vg.registrar, vg.resultados


class Worker(vg.Worker):
    """El Worker del arnés guiado (secreto de tokens en caliente) con la identidad
    administrativa configurada, como quedaría tras el despliegue consolidado."""

    def __init__(self) -> None:  # noqa: D401 - mismo contrato que vg.Worker
        self.ssl = ssl.create_default_context(cafile=str(MUNDO / "tls" / "cert.pem"))
        config = MUNDO / "worker.json"
        config.write_text(json.dumps({
            "env": {"CLOUD_MOTOR_AUTH_SECRET": vg.TOKEN_MBT, "CLOUD_MOTOR_EMPRESA_ID": vg.CLOUD_MBT,
                    "CLOUD_MOBILE_AUTH_SECRET": "secreto-mobile-ficticio", "CLOUD_ADMIN_AUTH_SECRET": SECRETO_ADMIN},
            "archivo_tokens": str(vg.SECRETO),
            "tls": {"cert": str(MUNDO / "tls" / "cert.pem"), "key": str(MUNDO / "tls" / "key.pem")}}), encoding="utf-8")
        self.log = MUNDO / "worker.log"  # a archivo: una tubería sin leer bloquearía al Worker
        self.p = subprocess.Popen(["node", str(vg.AQUI / "servidor_secreto.mjs"), str(CLOUD), str(config)],
                                  stdout=self.log.open("w"), stderr=subprocess.STDOUT)
        listo: list[str] = []
        for _ in range(300):
            listo = [l for l in self.log.read_text(errors="replace").splitlines() if l.startswith("LISTO ")]
            if listo or self.p.poll() is not None:
                break
            time.sleep(0.1)
        if not listo:
            raise RuntimeError("Worker local no inició: " + self.log.read_text(errors="replace")[-1500:])
        self.url = f"https://127.0.0.1:{listo[0].split()[1]}"

    def pedir(self, metodo: str, ruta: str, token: str | None = None, cuerpo: bytes | None = None,
              tipo: str = "application/json") -> tuple[int, bytes]:
        h = {"content-type": tipo, **({"authorization": f"Bearer {token}"} if token else {})}
        req = urllib.request.Request(self.url + ruta, data=cuerpo, method=metodo, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=60, context=self.ssl) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def json(self, metodo: str, ruta: str, token: str | None = None, cuerpo: dict | None = None) -> tuple[int, object]:
        s, b = self.pedir(metodo, ruta, token, None if cuerpo is None else json.dumps(cuerpo).encode())
        try:
            return s, json.loads(b or b"null")
        except ValueError:
            return s, b.decode("utf-8", "replace")

    def sql(self, sql: str) -> tuple[int, object]:
        return self.json("POST", "/__prueba/d1", cuerpo={"sql": sql})


W: Worker


# ------------------------------------------------------------------ ayudas
def env_sur(**extra) -> dict[str, str]:
    env = vg.env_empresa(SUR_ID)
    env.pop("ATLAS_SESION", None)
    env.pop("ATLAS_SESION_CLOUD", None)
    env.update(ATLAS_CLOUD_MOBILE_URL=W.url, **extra)
    return env


def salida_json(r: subprocess.CompletedProcess) -> dict:
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"_salida": (r.stdout + r.stderr)[-900:]}


def ua(*args: str, sesion_cloud: str | None = None, clave: str | None = None, **extra) -> tuple[int, dict]:
    env = env_sur(**extra)
    if sesion_cloud:
        env["ATLAS_SESION_CLOUD"] = sesion_cloud
    r = vg.correr([PY, "-B", str(MOTOR / "usuarios_atlas.py"), *args], env, entrada=(clave + "\n") if clave is not None else "")
    return r.returncode, salida_json(r)


def hash_cloud(password: str) -> str:
    """Formato que acepta el Worker (pbkdf2_sha256 de 100.000 iteraciones), como el canal heredado."""
    sal = secrets.token_bytes(16)
    b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")  # noqa: E731
    return f"pbkdf2_sha256$100000${b64(sal)}${b64(hashlib.pbkdf2_hmac('sha256', password.encode(), sal, 100000, 32))}"


def cuenta_d1(usuario: str) -> dict:
    filas = [f for f in W.tabla("mobile_usuarios_cloud") if f["nombre_usuario"] == usuario]
    return filas[0] if len(filas) == 1 else {"_filas": len(filas)}


def cuentas_chofer(empresa: str, chofer_id: str) -> list[str]:
    return sorted(f["nombre_usuario"] for f in W.tabla("mobile_usuarios_cloud")
                  if f["empresa_id"] == empresa and f["chofer_id"].replace(".", "").replace("-", "").upper() == chofer_id)


def login_mobile(usuario: str, clave: str) -> tuple[int, str]:
    s, b = W.json("POST", "/api/mobile/login", cuerpo={"usuario": usuario, "password": clave})
    return s, (b.get("token", "") if isinstance(b, dict) else "")


def enviar_guia(token: str, marcador: str) -> int:
    com = f"GUIA SINTETICA {marcador}".encode()
    jpeg = (b"\xff\xd8\xff\xfe" + (len(com) + 2).to_bytes(2, "big") + com + bytes.fromhex("ffdb004300") + bytes(range(1, 65))
            + bytes.fromhex("ffc0000b080001000101011100ffc4001f0000010501010101010100000000000000000102030405060708090a0bffda0008010100003f00d2cf20ffd9"))
    limite = "----atlas" + uuid.uuid4().hex
    campos = {"envio_id": ENVIO_ID, "observacion": f"obs {marcador}", "planta_origen_informada": "AZA_COLINA",
              "capturado_en": "2026-12-07T10:00:00Z"}
    cuerpo = b"".join([f'--{limite}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in campos.items()]
                      + [f'--{limite}\r\nContent-Disposition: form-data; name="imagen"; filename="g.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode()
                         + jpeg + b"\r\n", f"--{limite}--\r\n".encode()])
    return W.pedir("POST", "/api/mobile/envios", token, cuerpo, f"multipart/form-data; boundary={limite}")[0]


def migrar(usuario: str, *opciones: str, cuentas_locales: dict | None = None, clave: str | None = None) -> subprocess.CompletedProcess:
    """El canal heredado (Atlas-Mobile-Cloud/scripts/migrar_usuario_mobile_cloud.py) con un espejo local
    usuarios_mobile.json PROPIO de la prueba (como el de un equipo con el procedimiento antiguo)."""
    espejo = MUNDO / f"usuarios_mobile_heredado_{uuid.uuid4().hex[:6]}.json"
    espejo.write_text(json.dumps({"schema_version": 1, "usuarios": cuentas_locales or {}}), encoding="utf-8")
    cmd = [PY, "-B", str(CLOUD / "scripts" / "migrar_usuario_mobile_cloud.py"), "--usuario", usuario, "--empresa-id", SUR_CLOUD,
           "--usuarios-json", str(espejo), "--choferes-json", str(RAIZ_SUR / "catalogos_privados" / "choferes.json"),
           "--d1-local", W.url, "--url-login", f"{W.url}/api/mobile/login", *opciones]
    if clave is not None:
        cmd.append("--password-stdin")
    r = vg.correr(cmd, env_sur(ATLAS_MOTOR_DIR=str(MOTOR)), entrada=(clave + "\n") if clave is not None else "")
    espejo.unlink()
    return r


def huella_archivo(ruta: Path) -> str | None:
    try:
        return hashlib.sha256(ruta.read_bytes()).hexdigest()
    except OSError:
        return None


def reales() -> dict:
    """Huellas (sólo lectura) de los registros y del Desktop REALES: deben quedar idénticas."""
    drive = Path("G:/Mi unidad")
    return {"plataforma": huella_archivo(drive / "Atlas_plataforma" / "usuarios_plataforma.json"),
            "mbt_usuarios": huella_archivo(drive / "Atlas" / "catalogos_privados" / "desktop_usuarios.json"),
            "mbt_choferes": huella_archivo(drive / "Atlas" / "catalogos_privados" / "choferes.json"),
            "mbt_usuarios_mobile": huella_archivo(drive / "Atlas" / "catalogos_privados" / "usuarios_mobile.json"),
            "asar_instalado": huella_archivo(ASAR_REAL)}


# ------------------------------------------------------------------ fases
def fase_mbt_heredada() -> None:
    """MBT ficticia con una cuenta Mobile creada por el canal heredado (como las 18 reales)."""
    s, r = W.sql("INSERT INTO mobile_usuarios_cloud (usuario_id, empresa_id, chofer_id, nombre_usuario, nombre_chofer, password_hash, "
                 f"activo, creado_en) VALUES ('u-mbt-luis', '{vg.CLOUD_MBT}', '123456785', 'mbt.luis', 'LUIS MBTMARCA REYES', "
                 f"'{hash_cloud(CLAVES['mbt_chofer'])}', 1, '2026-11-01T00:00:00.000Z')")
    registrar("preparacion", "MBT ficticia: cuenta Mobile heredada (gestion_admin 0) que entra como hoy",
              s == 200 and login_mobile("mbt.luis", CLAVES["mbt_chofer"])[0] == 200
              and cuenta_d1("mbt.luis").get("gestion_admin") == 0, (s, r))


def fase_alta(mbt_antes: dict) -> None:
    rc, salida = vg.guiado(W, vg.nueva(SUR, vg.CLAVE_PROP, SUR[2], SUR[2]))
    reg = vg.registro(SUR_ID)
    registrar("alta", "el propietario crea la empresa con el asistente guiado: código 0, administrador y verificación",
              rc == 0 and "[HECHO     ] administrador" in salida and "LISTO." in salida, (rc, salida[-1500:]))
    registrar("alta", "registro de la empresa: sólo su administrador, exigencia desactivada",
              [(u["usuario"], u["rol"], u["activo"]) for u in reg.get("usuarios", [])] == [(SUR_ADMIN, "administrador_empresa", True)]
              and reg.get("exigir_identidad") is False, reg.get("usuarios"))
    registrar("cloud", "el Worker reconoce la credencial Motor de la empresa (y la de MBT sigue)",
              W.estado(vg.token(SUR_ID)) == 200 and W.estado(vg.TOKEN_MBT) == 200)
    registrar("custodia", "custodia Cloud de la empresa sembrada bajo su identificador Cloud",
              SUR_CLOUD in {m["empresa_id"] for m in W.tabla("estado_operativo_marca")})
    registrar("aislamiento", "MBT ficticia byte a byte idéntica tras el alta", vg.huellas(vg.MBT) == mbt_antes)


def fase_ingreso() -> str:
    env = env_sur()
    local = vg.ingreso(env, SUR_ADMIN, SUR[2])
    registrar("ingreso", "el administrador entra a su empresa por el camino de Desktop",
              local == {"codigo": 0, "rol": "administrador_empresa", "empresa": SUR_ID, "error": None}, local)
    rc, r = ua("iniciar-sesion-cloud", "--usuario", SUR_ADMIN, clave=SUR[2])
    sesion = r.get("sesion_cloud", "") if rc == 0 else ""
    registrar("ingreso", "el administrador creado por el asistente inicia sesión administrativa en Cloud (sin habilitarla aparte)",
              bool(sesion), (rc, r))
    rc, quien = ua("quien-soy-cloud", sesion_cloud=sesion)
    registrar("ingreso", "Cloud lo identifica como administrador de SU empresa",
              rc == 0 and quien.get("empresa_id") == SUR_CLOUD and quien.get("rol") == "administrador_empresa"
              and quien.get("usuario") == SUR_ADMIN, quien)
    s, b = W.json("POST", "/api/admin/sesion", cuerpo={"empresa_id": vg.CLOUD_MBT, "usuario": SUR_ADMIN, "password": SUR[2]})
    registrar("ingreso", "con la misma contraseña no obtiene sesión en MBT", s == 401, (s, b))
    return sesion


def fase_chofer(sesion: str) -> str:
    choferes_antes = (RAIZ_SUR / "catalogos_privados" / "choferes.json").read_bytes()
    espejo_antes = (RAIZ_SUR / "catalogos_privados" / "usuarios_mobile.json").read_bytes()
    r = vg.correr([PY, "-B", str(MOTOR / "alta_chofer_mobile.py"), "--raiz-atlas", str(RAIZ_SUR), "--rut", CHOFER["rut"],
                   "--nombre", CHOFER["nombre"], "--empresa", SUR_CLOUD, "--solo-chofer"], env_sur())
    resultado = salida_json(r)
    choferes = json.loads((RAIZ_SUR / "catalogos_privados" / "choferes.json").read_text(encoding="utf-8"))
    registrar("chofer", "el chofer entra al catálogo de la empresa bajo el escritor, sin usuario ni contraseña locales",
              r.returncode == 0 and resultado.get("resultado") == "ALTA_APLICADA" and resultado.get("modo") == "SOLO_CHOFER"
              and choferes.get(CHOFER["id"]) == {"nombre": CHOFER["nombre"], "activo": True}
              and (RAIZ_SUR / "catalogos_privados" / "usuarios_mobile.json").read_bytes() == espejo_antes
              and choferes_antes != (RAIZ_SUR / "catalogos_privados" / "choferes.json").read_bytes(), (r.returncode, resultado))
    rc, r = ua("mobile-crear", "--usuario", CHOFER["usuario"], "--chofer", CHOFER["id"], sesion_cloud=sesion, clave=CLAVES["chofer"])
    fila = cuenta_d1(CHOFER["usuario"])
    registrar("chofer", "el administrador crea la cuenta Mobile del chofer en Cloud (lo que hace la ficha del chofer en Desktop)",
              rc == 0 and fila.get("empresa_id") == SUR_CLOUD and fila.get("chofer_id") == CHOFER["id"]
              and fila.get("activo") == 1 and fila.get("gestion_admin") == 1, (rc, r, fila))
    registrar("chofer", "el espejo local usuarios_mobile.json no se escribe: D1 es la autoridad",
              (RAIZ_SUR / "catalogos_privados" / "usuarios_mobile.json").read_bytes() == espejo_antes)
    auditoria = [(a["empresa_id"], a["actor"], a["accion"], a["nombre_usuario"]) for a in W.tabla("admin_auditoria_mobile")]
    registrar("chofer", "el alta queda auditada en D1 con el administrador como actor",
              auditoria == [(SUR_CLOUD, SUR_ADMIN, "CREAR", CHOFER["usuario"])], auditoria)
    return fila.get("usuario_id", "")


def fase_guia(mbt_antes: dict) -> None:
    s, token = login_mobile(CHOFER["usuario"], CLAVES["chofer"])
    envio = enviar_guia(token, "SURMARCA") if token else 0
    registrar("mobile", "el chofer inicia sesión en Mobile y envía una guía", s == 200 and envio == 200, (s, envio))
    s2, token_mbt = login_mobile("mbt.luis", CLAVES["mbt_chofer"])
    registrar("mobile", "el chofer de MBT envía otra guía con el MISMO envio_id",
              s2 == 200 and enviar_guia(token_mbt, "MBTMARCA") == 200)
    # Decisión humana aparte (el asistente la deja OMITIDA): autorización PULL temporal de la empresa,
    # repitiendo el alta con el plan que guardó el asistente. Sin tarea programada.
    plan = vg.LOCAL / "Atlas" / "empresas" / SUR_ID / "alta" / "plan.json"
    informe = EVIDENCIA / "autorizacion_pull_informe.json"
    r = vg.correr([PY, "-B", str(MOTOR / "alta_empresa.py"), "--plan", str(plan), "--raiz-mbt", str(vg.MBT),
                   "--credenciales", f"archivo:{vg.CREDENCIALES}", "--cloud-url", W.url, "--cloud-repo", str(MUNDO),
                   "--registrar-secreto", f"comando:{vg.AQUI / 'secreto_prueba.py'}", "--autorizar-pull-horas", "1",
                   "--informe", str(informe)], vg.base_env())
    pasos = {p["paso"]: p.get("estado") for p in json.loads(informe.read_text(encoding="utf-8")).get("pasos", [])} if informe.is_file() else {}
    registrar("mobile", "autorización PULL temporal de la empresa (decisión humana, sin tarea programada)",
              r.returncode == 0 and pasos.get("pull-autorizacion") == "HECHO" and pasos.get("pull-tarea") == "OMITIDO",
              (r.returncode, pasos, (r.stdout + r.stderr)[-600:]))
    r = vg.correr([PY, "-B", str(MOTOR / "sincronizar_mobile_cloud.py"), "--sin-procesar", "--base-url", W.url,
                   "--consumidor", "pc-sur"], env_sur())
    carpeta = RAIZ_SUR / "operacion" / "mobile" / "envios" / ENVIO_ID
    original = next(iter(carpeta.glob("original.*")), None) if carpeta.is_dir() else None
    contenido = original.read_bytes() if original else b""
    registrar("mobile", "el PULL de la empresa recibe SU guía en SU raíz (y no la de MBT)",
              r.returncode == 0 and b"SURMARCA" in contenido and b"MBTMARCA" not in contenido,
              (r.returncode, (r.stdout + r.stderr)[-1200:]))
    envios = {f'{e["empresa_id"]}/{e["envio_id"]}': e["estado"] for e in W.tabla("envios_cloud")}
    registrar("mobile", "en Cloud cada guía queda bajo su empresa (mismo envio_id, dos filas) y la de MBT sigue pendiente para MBT",
              sorted(envios) == sorted([f"{vg.CLOUD_MBT}/{ENVIO_ID}", f"{SUR_CLOUD}/{ENVIO_ID}"])
              and envios[f"{vg.CLOUD_MBT}/{ENVIO_ID}"] == "RECIBIDO", envios)
    registrar("aislamiento", "MBT ficticia byte a byte idéntica tras el PULL de la empresa", vg.huellas(vg.MBT) == mbt_antes)


def fase_heredados(sesion: str, usuario_id: str) -> None:
    rc, r = ua("mobile-deshabilitar", "--usuario-id", usuario_id, sesion_cloud=sesion)
    registrar("autoridad", "el administrador deshabilita la cuenta: el chofer ya no entra",
              rc == 0 and login_mobile(CHOFER["usuario"], CLAVES["chofer"])[0] == 401, (rc, r))
    referencia = {k: cuenta_d1(CHOFER["usuario"]).get(k) for k in ("activo", "gestion_admin", "gestion_version", "tokens_validos_desde")}
    hash_legado = __import__("atlas_core.mobile", fromlist=["hash_password"]).hash_password(CLAVES["chofer_legado"])
    intentos = {
        "migrar UPSERT con la contraseña del espejo local": migrar(
            CHOFER["usuario"], "--aplicar", cuentas_locales={CHOFER["usuario"]: {"chofer_id": CHOFER["id"], "password_hash": hash_legado}},
            clave=CLAVES["chofer_legado"]),
        "migrar --reactivar": migrar(CHOFER["usuario"], "--reactivar"),
        "migrar UPSERT de una cuenta PARALELA para el mismo chofer": migrar(
            "sur.pedro.paralelo", "--aplicar", cuentas_locales={"sur.pedro.paralelo": {
                "chofer_id": CHOFER["rut"], "password_hash": __import__("atlas_core.mobile", fromlist=["hash_password"]).hash_password(
                    CLAVES["paralela"])}}, clave=CLAVES["paralela"]),
    }
    for nombre, r in intentos.items():
        texto = r.stdout + r.stderr
        registrar("autoridad", f"heredado rechazado sin cambios: {nombre}",
                  r.returncode != 0 and "administrador de la empresa" in texto
                  and {k: cuenta_d1(CHOFER["usuario"]).get(k) for k in referencia} == referencia
                  and cuentas_chofer(SUR_CLOUD, CHOFER["id"]) == [CHOFER["usuario"]], (r.returncode, texto[-600:]))
    rc, r = ua("iniciar-sesion", "--usuario", SUR_ADMIN, clave=SUR[2])
    rc, r = ua("reactivar-chofer", "--usuario", CHOFER["usuario"], "--cloud-repo", str(CLOUD), "--d1", f"local:{W.url}",
               ATLAS_SESION=r.get("sesion", ""))
    registrar("autoridad", "usuarios_atlas.py reactivar-chofer (canal heredado del Motor) no reactiva la cuenta",
              rc != 0 and {k: cuenta_d1(CHOFER["usuario"]).get(k) for k in referencia} == referencia, (rc, r))
    # Aunque el espejo local tuviera la cuenta (equipo con el procedimiento antiguo), D1 la rechaza:
    espejo = RAIZ_SUR / "catalogos_privados" / "usuarios_mobile.json"
    original = espejo.read_bytes()
    turno = __import__("atlas_core.exclusion_local", fromlist=["TurnoEscritura"]).TurnoEscritura
    aislado = vg.base_env()  # este proceso: LOCALAPPDATA y raíces del mundo sintético, nunca los reales
    os.environ.update(LOCALAPPDATA=aislado["LOCALAPPDATA"], ATLAS_EXCLUSION_RAICES=aislado["ATLAS_EXCLUSION_RAICES"])
    with turno(RAIZ_SUR) as t:  # preparación de la prueba bajo turno local, como cualquier escritor
        assert t.vigente
        espejo.write_text(json.dumps({"schema_version": 1, "usuarios": {CHOFER["usuario"]: {
            "chofer_id": CHOFER["id"], "password_hash": hash_legado, "activo": False}}}), encoding="utf-8")
    rc, r = ua("iniciar-sesion", "--usuario", SUR_ADMIN, clave=SUR[2])
    rc, r = ua("reactivar-chofer", "--usuario", CHOFER["usuario"], "--cloud-repo", str(CLOUD), "--d1", f"local:{W.url}",
               ATLAS_SESION=r.get("sesion", ""))
    registrar("autoridad", "reactivar-chofer con el espejo local poblado: D1 rechaza (CUENTA_ADMINISTRADA) y el espejo no cambia",
              rc != 0 and "administrador de la empresa" in json.dumps(r, ensure_ascii=False)
              and {k: cuenta_d1(CHOFER["usuario"]).get(k) for k in referencia} == referencia
              and json.loads(espejo.read_text(encoding="utf-8"))["usuarios"][CHOFER["usuario"]]["activo"] is False, (rc, r))
    with turno(RAIZ_SUR) as t:
        assert t.vigente
        espejo.write_bytes(original)
    s, b = W.sql(f"DELETE FROM mobile_usuarios_cloud WHERE usuario_id = '{usuario_id}'")
    registrar("autoridad", "SQL directo (wrangler d1 execute) no la borra", s == 500 and "CUENTA_ADMINISTRADA_EN_CLOUD" in json.dumps(b)
              and cuenta_d1(CHOFER["usuario"]).get("usuario_id") == usuario_id, (s, str(b)[:300]))
    registrar("autoridad", "ninguna contraseña heredada entra",
              all(login_mobile(u, c)[0] == 401 for u, c in ((CHOFER["usuario"], CLAVES["chofer_legado"]),
                                                             (CHOFER["usuario"], CLAVES["chofer"]),
                                                             ("sur.pedro.paralelo", CLAVES["paralela"]))))
    rc, r = ua("mobile-habilitar", "--usuario-id", usuario_id, sesion_cloud=sesion)
    fila = cuenta_d1(CHOFER["usuario"])
    registrar("autoridad", "el administrador la habilita otra vez: entra con SU contraseña y la heredada sigue sin entrar",
              rc == 0 and login_mobile(CHOFER["usuario"], CLAVES["chofer"])[0] == 200
              and login_mobile(CHOFER["usuario"], CLAVES["chofer_legado"])[0] == 401
              and fila.get("gestion_version", 0) > referencia["gestion_version"], (rc, r, fila))
    auditoria = [a["accion"] for a in W.tabla("admin_auditoria_mobile") if a["empresa_id"] == SUR_CLOUD]
    registrar("autoridad", "auditoría D1: CREAR, DESHABILITAR, HABILITAR (ningún cambio heredado)",
              auditoria == ["CREAR", "DESHABILITAR", "HABILITAR"], auditoria)


def fase_mbt_final(mbt_antes: dict) -> None:
    fila = cuenta_d1("mbt.luis")
    registrar("mbt", "la cuenta Mobile heredada de MBT sigue igual (gestion_admin 0, activa) y entra",
              fila.get("gestion_admin") == 0 and fila.get("activo") == 1 and login_mobile("mbt.luis", CLAVES["mbt_chofer"])[0] == 200, fila)
    registrar("aislamiento", "MBT ficticia byte a byte idéntica al final (identidad de MBT sin activar)",
              vg.huellas(vg.MBT) == mbt_antes and json.loads((vg.MBT / "catalogos_privados" / "desktop_usuarios.json")
                                                             .read_text(encoding="utf-8")).get("exigir_identidad") is False)
    local = vg.LOCAL / "Atlas"
    cruces = {"SURMARCA en MBT": [str(p) for p in vg.MBT.rglob("*") if p.is_file() and b"SURMARCA" in p.read_bytes()],
              "MBTMARCA en la empresa": [str(p) for p in RAIZ_SUR.rglob("*") if p.is_file() and b"MBTMARCA" in p.read_bytes()],
              "SURMARCA en LocalAppData de MBT": [str(p) for p in local.rglob("*") if p.is_file() and b"SURMARCA" in p.read_bytes()
                                                  and "empresas" not in p.relative_to(local).parts]}
    registrar("aislamiento", "ningún dato de una empresa en la raíz de la otra", not any(cruces.values()), cruces)


def fase_secretos() -> None:
    claves = [vg.CLAVE_PROP, vg.CLAVE_ADMIN_MBT, SUR[2], *CLAVES.values()]
    hallados = {c: [str(p.relative_to(MUNDO)) for p in MUNDO.rglob("*") if p.is_file() and c.encode() in p.read_bytes()]
                for c in claves}
    registrar("secretos", "ninguna contraseña en disco (drive, LocalAppData, informes, registros)", not any(hallados.values()), hallados)


def main() -> int:
    global W
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    antes_reales = reales()
    vg.preparar()
    mbt_antes = vg.huellas(vg.MBT)
    W = Worker()
    try:
        fase_mbt_heredada()
        fase_alta(mbt_antes)
        sesion = fase_ingreso()
        usuario_id = fase_chofer(sesion)
        fase_guia(mbt_antes)
        fase_heredados(sesion, usuario_id)
        fase_mbt_final(mbt_antes)
        fase_secretos()
    finally:
        W.cerrar()
    registrar("preservacion", "registros y Desktop REALES (propietario, MBT en G:, asar instalado) idénticos antes y después (sólo lectura)",
              reales() == antes_reales, {k: (v or "")[:12] for k, v in antes_reales.items()})
    EVIDENCIA.mkdir(parents=True, exist_ok=True)
    git = lambda d: subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    total, ok = len(resultados), sum(r["ok"] for r in resultados)
    (EVIDENCIA / "validacion_incorporacion_empresa.json").write_text(json.dumps(
        {"fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "motor": git(MOTOR), "cloud": git(CLOUD), "total": total, "ok": ok,
         "resultados": resultados}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\n{ok}/{total} verificaciones")
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
