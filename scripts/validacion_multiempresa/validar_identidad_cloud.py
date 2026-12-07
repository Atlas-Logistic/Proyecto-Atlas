"""Validación de la IDENTIDAD ADMINISTRATIVA VERIFICABLE EN CLOUD (07/12/2026).

Reutiliza el mundo sintético de validar_identidad.py (MBT ficticia + Transportes
Andes ficticia dadas de alta con el procedimiento existente, Worker REAL en
proceso sobre D1/R2 locales, TLS local) y prueba sólo lo nuevo: el Worker
verifica identidad, empresa, rol, vigencia y revocación de una sesión
administrativa contra el registro de usuarios confirmado en la custodia de
cada empresa. Incluye una cuenta creada por el Motor anterior (079517d, sin
verificador) para la habilitación de cuentas existentes como las de MBT.

    python scripts/validacion_multiempresa/validar_identidad_cloud.py <mundo> <checkout cloud> <checkout desktop> <motor anterior>

Nunca toca G:, el LOCALAPPDATA real, Cloudflare ni MBT real (sólo calcula, de
lectura, huellas de los registros reales para demostrar que no cambian).
Escribe <mundo>/../evidencia/validacion_identidad_cloud.json; sale 1 si algo falla.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
import uuid
from pathlib import Path

MOTOR_ANTERIOR = Path(sys.argv.pop(4)).resolve()  # antes de importar: validar_alta lee sys.argv[1:4]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar_alta as va  # noqa: E402
import validar_identidad as vi  # noqa: E402

SECRETO_ADMIN = "secreto-admin-ficticio-" + "0123456789abcdef" * 2
CLOUD_ANDES, CLOUD_MBT = va.ANDES_CLOUD, va.CLOUD_MBT
CLAVE = {**vi.CLAVE, "mbt.antiguo": "clave-mbt-antiguo-1", "andes.sup.nueva": "clave-andes-sup-2"}
RUTA_REGISTRO = "catalogos_privados/desktop_usuarios.json"
registrar = vi.registrar


class WorkerAdmin(va.Worker):
    """El mismo Worker local de los arneses, con el secreto administrativo propio."""

    def __init__(self, tokens: dict[str, str]) -> None:  # noqa: D401 - mismo contrato que va.Worker
        import ssl
        self.ssl = ssl.create_default_context(cafile=str(va.MUNDO / "tls" / "cert.pem"))
        config = va.MUNDO / f"worker_{uuid.uuid4().hex[:6]}.json"
        config.write_text(json.dumps({
            "env": {"CLOUD_MOTOR_AUTH_SECRET": va.TOKEN_MBT, "CLOUD_MOTOR_EMPRESA_ID": CLOUD_MBT,
                    "CLOUD_MOBILE_AUTH_SECRET": "secreto-mobile-ficticio", "CLOUD_MOTOR_TOKENS_JSON": json.dumps(tokens),
                    "CLOUD_ADMIN_AUTH_SECRET": SECRETO_ADMIN},
            "usuarios": [{"usuario_id": "u-mbt-1", "empresa_id": CLOUD_MBT, "chofer_id": "123456785", "nombre_usuario": "mbt.luis",
                          "nombre_chofer": "LUIS MBTMARCA REYES", "password": "clave-mbt-1"}],
            "tls": {"cert": str(va.MUNDO / "tls" / "cert.pem"), "key": str(va.MUNDO / "tls" / "key.pem")}}), encoding="utf-8")
        # Registro a archivo, nunca a una tubería sin lector (bloquea node y vence TLS).
        self._log = open(va.MUNDO / f"{config.stem}.log", "w", encoding="utf-8")
        self.p = subprocess.Popen(["node", str(va.CLOUD / "test" / "servidor_local.js"), str(config)], stdout=subprocess.PIPE,
                                  stderr=self._log, text=True, cwd=va.CLOUD)
        linea = self.p.stdout.readline().strip()
        if not linea.startswith("LISTO "):
            raise RuntimeError("Worker local no inició: " + linea)
        self.url = f"https://127.0.0.1:{linea.split()[1]}"


va.Worker = WorkerAdmin


def W() -> va.Worker:
    return vi.W


def uc(empresa: str, *args: str, token: str | None = None, clave: str | None = None, motor: Path | None = None) -> tuple[int, dict]:
    """usuarios_atlas.py (del Motor nuevo o de otro) con la sesión Cloud en ATLAS_SESION_CLOUD."""
    env = vi.entorno(empresa, None)
    env.pop("ATLAS_SESION_CLOUD", None)
    if token:
        env["ATLAS_SESION_CLOUD"] = token
    r = va.correr([va.PY, "-B", str((motor or va.MOTOR) / "usuarios_atlas.py"), *args], env,
                  entrada=(clave + "\n") if clave is not None else "")
    try:
        return r.returncode, json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return r.returncode, {"_salida": (r.stdout + r.stderr)[-800:]}


def nube(empresa: str, usuario: str, clave: str) -> str:
    rc, r = uc(empresa, "iniciar-sesion-cloud", "--usuario", usuario, clave=clave)
    return r.get("sesion_cloud", "") if rc == 0 else ""


def directo(metodo: str, ruta: str, token: str | None = None, cuerpo: dict | None = None) -> tuple[int, dict]:
    return W().json(metodo, ruta, token, cuerpo)


def quien(token: str) -> tuple[int, dict]:
    return directo("GET", "/api/admin/sesion", token)


def mobile(token: str, empresa: str) -> tuple[int, dict]:
    return directo("GET", f"/api/admin/empresas/{empresa}/usuarios-mobile", token)


def cuenta(raiz: Path, usuario: str) -> dict:
    return next(u for u in vi.registro(raiz)["usuarios"] if u["usuario"] == usuario)


def confirmado(empresa_cloud: str) -> str | None:
    filas = [f for f in W().tabla("estado_operativo_archivos") if f["empresa_id"] == empresa_cloud and f["ruta"] == RUTA_REGISTRO]
    return max(filas, key=lambda f: f["version"])["sha256"] if filas else None


def huella_archivo(ruta: Path) -> str | None:
    try:
        return hashlib.sha256(ruta.read_bytes()).hexdigest()
    except OSError:
        return None


def reales() -> dict:
    """Huellas (sólo lectura) de los registros REALES: deben quedar idénticas."""
    drive = Path("G:/Mi unidad")
    return {"plataforma": huella_archivo(drive / "Atlas_plataforma" / "usuarios_plataforma.json"),
            "mbt": huella_archivo(drive / "Atlas" / "catalogos_privados" / "desktop_usuarios.json")}


# ------------------------------------------------------------------ fases
def fase_custodia() -> None:
    for raiz, empresa, nombre in ((va.ANDES, CLOUD_ANDES, "Andes"), (va.MBT, CLOUD_MBT, "MBT ficticia")):
        local = hashlib.sha256((raiz / "catalogos_privados" / "desktop_usuarios.json").read_bytes()).hexdigest()
        registrar("custodia", f"registro de usuarios de {nombre} confirmado en Cloud tal como está en el Motor (única autoridad)",
                  confirmado(empresa) == local, (confirmado(empresa), local))
    admin = cuenta(va.ANDES, "andes.admin")
    registrar("custodia", "cuenta creada con esta versión: hash local 200.000 intacto + verificador Cloud de 100.000",
              admin["password_hash"].startswith("pbkdf2_sha256$200000$")
              and admin["cloud_verificador"]["hash"].startswith("pbkdf2_sha256$100000$"), sorted(admin))


def fase_sesion_valida(s: dict) -> None:
    rc, r = uc("andes", "iniciar-sesion-cloud", "--usuario", "andes.admin", clave=CLAVE["andes.admin"])
    s["c_aa"] = r.get("sesion_cloud", "")
    registrar("sesion-valida", "administrador de Andes obtiene sesión Cloud desde el Motor (rol, empresa, 8 h)",
              rc == 0 and r.get("empresa_id") == CLOUD_ANDES and r.get("rol") == "administrador_empresa"
              and "usuarios.gestionar" in r.get("permisos", []), {k: v for k, v in r.items() if k != "sesion_cloud"})
    rc, r = uc("andes", "quien-soy-cloud", token=s["c_aa"])
    from datetime import datetime, timezone
    vence = (datetime.fromisoformat(r.get("expira_en", "1970-01-01T00:00:00Z").replace("Z", "+00:00"))
             - datetime.now(timezone.utc)).total_seconds()
    registrar("sesion-valida", "el Worker verifica identidad, empresa, rol, nombre y vigencia",
              rc == 0 and (r.get("usuario"), r.get("empresa_id"), r.get("rol")) == ("andes.admin", CLOUD_ANDES, "administrador_empresa")
              and r.get("nombre") == "Admin andes" and 7.9 * 3600 < vence <= 8 * 3600 + 5, (r, vence))
    rc, r = uc("andes", "usuarios-mobile-cloud", token=s["c_aa"])
    nombres = sorted(u["nombre_usuario"] for u in r.get("usuarios", []))
    registrar("sesion-valida", "con usuarios.gestionar lista las cuentas Mobile de SU empresa, sin hashes ni choferes de MBT",
              rc == 0 and nombres == ["andes.ana", "andes.luis"] and "pbkdf2" not in json.dumps(r), r)
    s["c_ma"] = nube("mbt", "mbt.admin", CLAVE["mbt.admin"])
    rc, r = mobile(s["c_ma"], CLOUD_MBT)
    registrar("sesion-valida", "administrador de MBT ficticia: sesión en su empresa y sólo sus choferes",
              rc == 200 and [u["nombre_usuario"] for u in r["usuarios"]] == ["mbt.luis"], r)
    registrar("sesion-valida", "ningún token Cloud ni contraseña queda escrito en el mundo (sólo en memoria del llamador)",
              not any(va.buscar(va.MUNDO, x, (va.MUNDO / "evidencia",)) for x in (s["c_aa"], s["c_ma"], CLAVE["andes.admin"])))


def fase_permisos(s: dict) -> None:
    for usuario, rol in (("andes.sup", "supervisor"), ("andes.admin2", "administrador_empresa")):
        rc, r = vi.ua("andes", "crear", "--usuario", usuario, "--nombre", usuario.upper(), "--rol", rol, sesion=s["aa"], clave=CLAVE[usuario])
        registrar("permisos", f"administrador de Andes crea {usuario} ({rol}) con el Motor; queda habilitado para Cloud",
                  rc == 0 and r.get("cuenta", {}).get("acceso_cloud") is True, r)
    s["c_sup"] = nube("andes", "andes.sup", CLAVE["andes.sup"])
    rc, r = quien(s["c_sup"])
    registrar("permisos", "el supervisor se identifica en Cloud con rol supervisor y sin usuarios.gestionar",
              rc == 200 and r.get("rol") == "supervisor" and "usuarios.gestionar" not in r.get("permisos", []), r)
    rc, r = uc("andes", "usuarios-mobile-cloud", token=s["c_sup"])
    registrar("permisos", "permisos insuficientes: el supervisor no gestiona usuarios en Cloud (PERMISO_DENEGADO)",
              rc == 77 and r.get("codigo") == "PERMISO_DENEGADO", r)


def fase_cruces(s: dict) -> None:
    rc, r = mobile(s["c_aa"], CLOUD_MBT)
    registrar("acceso-cruzado", "sesión del admin de Andes sobre MBT: EMPRESA_AJENA", rc == 403 and r.get("error") == "EMPRESA_AJENA", r)
    rc, r = mobile(s["c_ma"], CLOUD_ANDES)
    registrar("acceso-cruzado", "sesión del admin de MBT sobre Andes: EMPRESA_AJENA", rc == 403 and r.get("error") == "EMPRESA_AJENA", r)
    rc, r = directo("POST", "/api/admin/sesion", cuerpo={"empresa_id": CLOUD_MBT, "usuario": "andes.admin", "password": CLAVE["andes.admin"]})
    registrar("acceso-cruzado", "credenciales de Andes no abren sesión en MBT", rc == 401 and r.get("error") == "CREDENCIALES_INVALIDAS", r)
    # Homónimo: en Andes se crea otra cuenta llamada mbt.admin; no es la de MBT.
    rc0, _ = vi.ua("andes", "crear", "--usuario", "mbt.admin", "--nombre", "Homonimo", "--rol", "administrador_empresa", sesion=s["aa"],
                   clave="clave-homonimo-1")
    rc, r = directo("POST", "/api/admin/sesion", cuerpo={"empresa_id": CLOUD_MBT, "usuario": "mbt.admin", "password": "clave-homonimo-1"})
    homonimo = nube("andes", "mbt.admin", "clave-homonimo-1")
    registrar("acceso-cruzado", "un homónimo de Andes (mbt.admin) no entra a MBT y su sesión sólo vale en Andes",
              rc0 == 0 and rc == 401 and bool(homonimo) and mobile(homonimo, CLOUD_MBT)[1].get("error") == "EMPRESA_AJENA"
              and quien(homonimo)[1].get("empresa_id") == CLOUD_ANDES, r)
    for token, nombre in ((va.TOKEN_MBT, "token Motor de MBT"), (s.get("token_motor_andes", ""), "token Motor de Andes")):
        rc, r = quien(token) if token else (0, {})
        registrar("token-motor", f"el {nombre} no es identidad administrativa", bool(token) and rc == 401 and r.get("error") == "SESION_INVALIDA", r)
    _, tok = vi.mobile_login("andes.luis", va.CLAVES["andes.luis"])
    rc, r = quien(tok)
    registrar("token-motor", "un token Mobile de chofer tampoco es identidad administrativa", bool(tok) and rc == 401, r)
    rc, r = directo("POST", "/api/admin/sesion", cuerpo={"empresa_id": CLOUD_ANDES, "usuario": "andes.luis", "password": va.CLAVES["andes.luis"]})
    registrar("token-motor", "el chofer no obtiene sesión administrativa con su contraseña Mobile", rc == 401, r)


def fase_cuenta_existente(s: dict) -> None:
    """Cuenta creada por el Motor anterior (como admin.mbt de MBT real): sin verificador."""
    # El Motor anterior, con la sesión local del administrador de MBT.
    env = vi.entorno("mbt", s["ma"])
    r = va.correr([va.PY, "-B", str(MOTOR_ANTERIOR / "usuarios_atlas.py"), "crear", "--usuario", "mbt.antiguo", "--nombre",
                   "Supervisor anterior", "--rol", "supervisor"], env, entrada=CLAVE["mbt.antiguo"] + "\n")
    antes = cuenta(va.MBT, "mbt.antiguo") if r.returncode == 0 else {}
    registrar("cuenta-existente", "el Motor anterior (079517d) crea una cuenta sin verificador, custodiada igual",
              r.returncode == 0 and "cloud_verificador" not in antes, (r.stdout + r.stderr)[-400:])
    rc, r = uc("mbt", "iniciar-sesion-cloud", "--usuario", "mbt.antiguo", clave=CLAVE["mbt.antiguo"])
    rc2, r2 = directo("POST", "/api/admin/sesion", cuerpo={"empresa_id": CLOUD_MBT, "usuario": "mbt.antiguo", "password": CLAVE["mbt.antiguo"]})
    registrar("cuenta-existente", "sin habilitar: el Motor lo explica y el Worker la rechaza como credencial inválida",
              rc == 77 and r.get("codigo") == "ACCESO_CLOUD_NO_HABILITADO" and rc2 == 401, (r, r2))
    rc, r = uc("mbt", "habilitar-cloud", "--usuario", "mbt.antiguo", clave="clave-erronea-1")
    registrar("cuenta-existente", "habilitar con contraseña errónea: CREDENCIALES_INVALIDAS, nada escrito",
              rc == 77 and r.get("codigo") == "CREDENCIALES_INVALIDAS" and cuenta(va.MBT, "mbt.antiguo") == antes, r)
    rc, r = uc("mbt", "habilitar-cloud", "--usuario", "mbt.antiguo", clave=CLAVE["mbt.antiguo"])
    despues = cuenta(va.MBT, "mbt.antiguo")
    registrar("cuenta-existente", "la persona habilita su cuenta con su contraseña: sólo se agrega el verificador (hash, rol y credencial intactos)",
              rc == 0 and r.get("resultado") == "HABILITADO" and {k: v for k, v in despues.items() if k != "cloud_verificador"} == antes
              and confirmado(CLOUD_MBT) == hashlib.sha256((va.MBT / RUTA_REGISTRO).read_bytes()).hexdigest(), r)
    s["c_ant"] = nube("mbt", "mbt.antiguo", CLAVE["mbt.antiguo"])
    rc, r = quien(s["c_ant"])
    registrar("cuenta-existente", "habilitada: inicia sesión Cloud con su rol (supervisor de MBT)",
              rc == 200 and r.get("rol") == "supervisor" and r.get("empresa_id") == CLOUD_MBT, r)
    s["l_ant"] = vi.login("mbt", "mbt.antiguo", CLAVE["mbt.antiguo"])
    registrar("cuenta-existente", "su sesión local del Motor sigue funcionando igual", bool(s["l_ant"]))


def fase_expiracion(s: dict) -> None:
    token = nube("andes", "andes.admin", CLAVE["andes.admin"])
    sid = json.loads(__import__("base64").urlsafe_b64decode(token.split(".")[1] + "==")).get("sid")
    rc0, _ = quien(token)
    s_, r = W().json("POST", "/__prueba/d1", cuerpo={"sql": "UPDATE admin_sesiones SET expira_en = '2000-01-01T00:00:00.000Z' WHERE sesion_id = ?",
                                                    "params": [sid]})
    rc, r = quien(token)
    registrar("expiracion", "sesión vencida (8 h cumplidas en D1): SESION_EXPIRADA aunque la cuenta siga activa",
              rc0 == 200 and rc == 401 and r.get("error") == "SESION_EXPIRADA", r)
    rc, r = uc("andes", "quien-soy-cloud", token=token)
    registrar("expiracion", "el Motor recibe SESION_EXPIRADA como denegación (77)", rc == 77 and r.get("codigo") == "SESION_EXPIRADA", r)


def fase_revocacion(s: dict) -> None:
    otra = nube("andes", "andes.admin", CLAVE["andes.admin"])
    rc, r = uc("andes", "cerrar-sesion-cloud", token=otra)
    registrar("revocacion", "cerrar sesión Cloud: esa sesión queda revocada y la otra del mismo usuario sigue",
              rc == 0 and quien(otra)[1].get("error") == "SESION_REVOCADA" and quien(s["c_aa"])[0] == 200, r)
    rc, _ = vi.ua("andes", "desactivar", "--usuario", "andes.sup", sesion=s["aa"])
    r = quien(s["c_sup"])
    registrar("revocacion", "desactivar al supervisor en el Motor revoca al instante su sesión Cloud abierta",
              rc == 0 and r == (401, {"error": "SESION_REVOCADA"}), r)
    registrar("revocacion", "desactivado no obtiene sesión Cloud", not nube("andes", "andes.sup", CLAVE["andes.sup"]))
    vi.ua("andes", "reactivar", "--usuario", "andes.sup", sesion=s["aa"])
    nueva = nube("andes", "andes.sup", CLAVE["andes.sup"])
    registrar("revocacion", "reactivado: nueva sesión Cloud; la anterior sigue revocada",
              bool(nueva) and quien(s["c_sup"])[1].get("error") == "SESION_REVOCADA")
    rc, _ = vi.ua("andes", "restablecer-contrasena", "--usuario", "andes.sup", sesion=s["aa"], clave=CLAVE["andes.sup.nueva"])
    registrar("revocacion", "restablecer la contraseña revoca la sesión Cloud y la clave anterior deja de servir en Cloud",
              rc == 0 and quien(nueva)[1].get("error") == "SESION_REVOCADA" and not nube("andes", "andes.sup", CLAVE["andes.sup"])
              and bool(nube("andes", "andes.sup", CLAVE["andes.sup.nueva"])))
    c_aa2 = nube("andes", "andes.admin2", CLAVE["andes.admin2"])
    ok0 = mobile(c_aa2, CLOUD_ANDES)[0] == 200
    vi.ua("andes", "cambiar-rol", "--usuario", "andes.admin2", "--rol", "supervisor", sesion=s["aa"])
    degradado = nube("andes", "andes.admin2", CLAVE["andes.admin2"])
    registrar("revocacion", "bajar de rol al administrador revoca su sesión Cloud; la nueva ya no gestiona usuarios",
              ok0 and quien(c_aa2)[1].get("error") == "SESION_REVOCADA" and mobile(degradado, CLOUD_ANDES)[1].get("error") == "PERMISO_DENEGADO")
    # Motor anterior restablece una cuenta YA habilitada: no conoce el verificador.
    env = vi.entorno("mbt", s["ma"])
    r = va.correr([va.PY, "-B", str(MOTOR_ANTERIOR / "usuarios_atlas.py"), "restablecer-contrasena", "--usuario", "mbt.antiguo"],
                  env, entrada="clave-mbt-antiguo-2\n")
    registrar("revocacion", "contraseña restablecida por el Motor anterior: sesión Cloud revocada y ni la clave vieja ni la nueva entran hasta habilitar",
              r.returncode == 0 and quien(s["c_ant"])[1].get("error") == "SESION_REVOCADA"
              and directo("POST", "/api/admin/sesion", cuerpo={"empresa_id": CLOUD_MBT, "usuario": "mbt.antiguo", "password": CLAVE["mbt.antiguo"]})[0] == 401
              and uc("mbt", "iniciar-sesion-cloud", "--usuario", "mbt.antiguo", clave="clave-mbt-antiguo-2")[1].get("codigo") == "ACCESO_CLOUD_NO_HABILITADO",
              (r.stdout + r.stderr)[-300:])
    rc, _ = uc("mbt", "habilitar-cloud", "--usuario", "mbt.antiguo", clave="clave-mbt-antiguo-2")
    registrar("revocacion", "habilitada otra vez con la contraseña nueva, vuelve a entrar", rc == 0 and bool(nube("mbt", "mbt.antiguo", "clave-mbt-antiguo-2")))
    registrar("revocacion", "nada de lo anterior afecta a la sesión del admin de MBT", quien(s["c_ma"])[0] == 200)
    sesiones = W().tabla("admin_sesiones")
    registrar("auditoria", "cada sesión Cloud queda en D1 con su motivo de revocación (CERRADA / CUENTA_MODIFICADA)",
              {f["motivo_revocacion"] for f in sesiones if f["revocada_en"]} >= {"CERRADA", "CUENTA_MODIFICADA"}, len(sesiones))
    actores = {(a["actor"], a["accion"], a["usuario"]) for a in vi.registro(va.MBT)["auditoria"]}
    registrar("auditoria", "la habilitación queda auditada en el registro con la persona como actor",
              ("mbt:mbt.antiguo", "habilitar_acceso_cloud", "mbt.antiguo") in actores, sorted(actores)[-6:])


def main() -> int:
    va.EVIDENCIA.mkdir(parents=True, exist_ok=True)
    antes_reales = reales()
    vi.preparar()
    try:
        sa = vi.fase_plataforma()
        s = vi.fase_arranque(sa)
        s["token_motor_andes"] = json.loads(va.CREDENCIALES.read_text(encoding="utf-8")).get(
            f"ATLAS_CLOUD_MOTOR_TOKEN__{va.ANDES_ID.upper().replace('-', '_')}", "")
        fase_custodia()
        fase_sesion_valida(s)
        fase_permisos(s)
        fase_cruces(s)
        fase_cuenta_existente(s)
        fase_expiracion(s)
        fase_revocacion(s)
    finally:
        W().cerrar()
    registrar("preservacion", "registros REALES (propietario de Atlas y MBT en G:) idénticos antes y después (sólo lectura)",
              reales() == antes_reales, {k: (v or "")[:12] for k, v in antes_reales.items()})
    diff = subprocess.run(["git", "diff", "--name-only", "079517d", "--", "alta_empresa.py", "alta_empresa.cmd", "alta_empresa.ps1",
                           "atlas_core/alta_empresa.py"], capture_output=True, text=True, cwd=va.MOTOR).stdout.strip()
    registrar("preservacion", "asistente de alta 079517d sin cambios", diff == "", diff)
    fallas = [r for r in vi.resultados if not r["ok"]]
    (va.EVIDENCIA / "validacion_identidad_cloud.json").write_text(json.dumps({
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "motor": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=va.MOTOR).stdout.strip(),
        "motor_anterior": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=MOTOR_ANTERIOR).stdout.strip(),
        "cloud": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=va.CLOUD).stdout.strip(),
        "total": len(vi.resultados), "fallas": len(fallas), "resultados": vi.resultados}, indent=1, ensure_ascii=False, default=str),
        encoding="utf-8")
    print(f"\n{len(vi.resultados) - len(fallas)}/{len(vi.resultados)} OK")
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
