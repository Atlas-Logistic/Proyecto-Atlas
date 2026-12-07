"""Validación del ALTA AUTÓNOMA DE CHOFERES MOBILE desde Atlas Desktop (07/12/2026).

El administrador de cada empresa crea, deshabilita, habilita y restablece las
cuentas Mobile de SUS choferes desde la ficha del chofer, con la sesión
administrativa Cloud (Cloud 43cf245 + cuentas Mobile) y ``exigirAdmin``; sin
Wrangler, sin comandos y sin el propietario de Atlas.

Reutiliza el mundo sintético de validar_identidad.py (MBT ficticia + Transportes
Andes ficticia dadas de alta con el procedimiento existente, exigencia de
identidad activada, Worker REAL en proceso sobre D1/R2 locales, TLS local) y
deja el Worker arriba mientras el Desktop EMPAQUETADO se maneja por CDP
(``<desktop>/scripts/validacion_cuentas_mobile/validar_empaquetado.js``).

    python scripts/validacion_multiempresa/validar_cuentas_mobile_desktop.py <mundo> <checkout cloud> <checkout desktop> <carpeta del exe>

En MBT ficticia el chofer (mismo RUT que andes.luis) parte SIN cuenta Mobile:
la crea su administrador desde Desktop. Nunca toca G:, el LOCALAPPDATA real,
Cloudflare ni MBT real (sólo calcula huellas de lectura de los registros
reales). Escribe <mundo>/../evidencia/validacion_cuentas_mobile_desktop.json;
sale 1 si algo falla.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

EXE_DIR = Path(sys.argv.pop(4)).resolve()  # antes de importar: validar_alta lee sys.argv[1:4]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar_alta as va  # noqa: E402
import validar_identidad as vi  # noqa: E402

SECRETO_ADMIN = "secreto-admin-ficticio-" + "0123456789abcdef" * 2
CLAVE = {**vi.CLAVE, **va.CLAVES}
registrar = vi.registrar


class WorkerCuentas(va.Worker):
    """El Worker local de los arneses, con el secreto administrativo propio y
    SIN cuentas Mobile sembradas: en MBT ficticia las crea su administrador."""

    def __init__(self, tokens: dict[str, str]) -> None:  # noqa: D401 - mismo contrato que va.Worker
        import ssl
        self.ssl = ssl.create_default_context(cafile=str(va.MUNDO / "tls" / "cert.pem"))
        config = va.MUNDO / f"worker_{uuid.uuid4().hex[:6]}.json"
        config.write_text(json.dumps({
            "env": {"CLOUD_MOTOR_AUTH_SECRET": va.TOKEN_MBT, "CLOUD_MOTOR_EMPRESA_ID": va.CLOUD_MBT,
                    "CLOUD_MOBILE_AUTH_SECRET": "secreto-mobile-ficticio", "CLOUD_MOTOR_TOKENS_JSON": json.dumps(tokens),
                    "CLOUD_ADMIN_AUTH_SECRET": SECRETO_ADMIN},
            "usuarios": [],
            "tls": {"cert": str(va.MUNDO / "tls" / "cert.pem"), "key": str(va.MUNDO / "tls" / "key.pem")}}), encoding="utf-8")
        self._log = open(va.MUNDO / f"{config.stem}.log", "w", encoding="utf-8")
        self.p = subprocess.Popen(["node", str(va.CLOUD / "test" / "servidor_local.js"), str(config)], stdout=subprocess.PIPE,
                                  stderr=self._log, text=True, cwd=va.CLOUD)
        linea = self.p.stdout.readline().strip()
        if not linea.startswith("LISTO "):
            raise RuntimeError("Worker local no inició: " + linea)
        self.url = f"https://127.0.0.1:{linea.split()[1]}"


va.Worker = WorkerCuentas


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
            "asar_instalado": huella_archivo(Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Atlas Viajes" / "resources" / "app.asar")}


def main() -> int:
    va.EVIDENCIA.mkdir(parents=True, exist_ok=True)
    antes_reales = reales()
    vi.preparar()
    evidencia_desktop = va.EVIDENCIA / "validacion_cuentas_mobile_empaquetado.json"
    try:
        sa = vi.fase_plataforma()
        s = vi.fase_arranque(sa)
        rc, r = vi.ua("andes", "crear", "--usuario", "andes.sup", "--nombre", "Supervisor Andes", "--rol", "supervisor",
                      sesion=s["aa"], clave=CLAVE["andes.sup"])
        registrar("preparacion", "el administrador de Andes crea un supervisor (con acceso Cloud por ser cuenta nueva)",
                  rc == 0 and r.get("cuenta", {}).get("acceso_cloud") is True, r)
        mobile = vi.W.tabla("mobile_usuarios_cloud")
        registrar("preparacion", "D1 de partida: Andes con andes.luis/andes.ana (alta); MBT ficticia sin cuentas Mobile",
                  sorted((u["empresa_id"], u["nombre_usuario"]) for u in mobile)
                  == [(va.ANDES_CLOUD, "andes.ana"), (va.ANDES_CLOUD, "andes.luis")], [(u["empresa_id"], u["nombre_usuario"]) for u in mobile])
        # Desktop empaquetado por CDP, con el Worker arriba.
        config = {"exe": str(EXE_DIR / "Atlas Viajes.exe"), "mundo": str(va.MUNDO), "motor": str(va.MOTOR), "python": va.PY,
                  "worker": vi.W.url, "cert": str(va.MUNDO / "tls" / "cert.pem"), "evidencia": str(evidencia_desktop),
                  "cloud": {"mbt": va.CLOUD_MBT, "andes": va.ANDES_CLOUD},
                  "claves": {k: CLAVE[k] for k in ("mbt.admin", "andes.admin", "andes.sup", "andes.luis", "andes.ana")}}
        script = va.DESKTOP / "scripts" / "validacion_cuentas_mobile" / "validar_empaquetado.js"
        log = va.EVIDENCIA / "validacion_cuentas_mobile_empaquetado.log"
        with open(log, "w", encoding="utf-8") as salida:
            p = subprocess.run(["node", str(script)], env={**os.environ, "CUENTAS_CONFIG": json.dumps(config)},
                               stdout=salida, stderr=subprocess.STDOUT, timeout=1800, cwd=va.DESKTOP)
        desk = json.loads(evidencia_desktop.read_text(encoding="utf-8")) if evidencia_desktop.exists() else {}
        for paso in desk.get("evidencia", []):
            registrar("desktop", paso["paso"], True, {k: v for k, v in paso.items() if k != "paso"})
        registrar("desktop", "recorrido completo del Desktop empaquetado (crear, deshabilitar, habilitar, restablecer, aislamiento, supervisor)",
                  p.returncode == 0 and desk.get("ok") is True, desk.get("error", "")[-1500:])

        # D1: estado final y auditoría con la persona y la empresa de cada acción.
        mobile = {(u["empresa_id"], u["nombre_usuario"]): u for u in vi.W.tabla("mobile_usuarios_cloud")}
        registrar("d1", "estado final: mbt.luis creada en MBT para el chofer 123456785; Andes conserva las suyas; nada cruzado",
                  sorted(mobile) == sorted([(va.CLOUD_MBT, "mbt.luis"), (va.ANDES_CLOUD, "andes.ana"), (va.ANDES_CLOUD, "andes.luis")])
                  and mobile[(va.CLOUD_MBT, "mbt.luis")]["chofer_id"] == "123456785"
                  and all(int(u["activo"]) == 1 for u in mobile.values()), sorted(mobile))
        auditoria = vi.W.tabla("admin_auditoria_mobile")
        hechos = sorted((a["empresa_id"], a["actor"], a["rol_actor"], a["accion"], a["nombre_usuario"]) for a in auditoria)
        esperado = sorted([(va.ANDES_CLOUD, "andes.admin", "administrador_empresa", accion, "andes.luis")
                           for accion in ("DESHABILITAR", "HABILITAR", "RESTABLECER")]
                          + [(va.CLOUD_MBT, "mbt.admin", "administrador_empresa", "CREAR", "mbt.luis")])
        registrar("auditoria", "cada alta y revocación queda auditada en D1 con actor, rol, sesión y empresa; ninguna del supervisor ni cruzada",
                  hechos == esperado and all(a["sesion_id"] for a in auditoria), hechos)
        sesiones = vi.W.tabla("mobile_sesiones")
        motivos = sorted({f["motivo_revocacion"] for f in sesiones if f.get("revocada_en")})
        registrar("auditoria", "las sesiones Mobile revocadas registran el motivo administrativo",
                  {"ADMIN_DESHABILITAR", "ADMIN_RESTABLECER"} <= set(motivos), motivos)
        registrar("secretos", "ninguna contraseña de administrador ni de chofer en el mundo",
                  not any(va.buscar(va.MUNDO, x, (va.MUNDO / "evidencia",)) for x in (CLAVE["andes.admin"], CLAVE["mbt.admin"], "clave-mbt-luis-1",
                                                                                     "clave-andes-luis-2")))
    finally:
        vi.W.cerrar()
    registrar("preservacion", "registros y Desktop REALES (propietario, MBT en G:, asar instalado) idénticos antes y después (sólo lectura)",
              reales() == antes_reales, {k: (v or "")[:12] for k, v in antes_reales.items()})
    diff = subprocess.run(["git", "diff", "--name-only", "079517d", "--", "alta_empresa.py", "alta_empresa.cmd", "alta_empresa.ps1",
                           "atlas_core/alta_empresa.py"], capture_output=True, text=True, cwd=va.MOTOR).stdout.strip()
    registrar("preservacion", "asistente de alta 079517d sin cambios", diff == "", diff)
    fallas = [r for r in vi.resultados if not r["ok"]]
    git = lambda d: subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    (va.EVIDENCIA / "validacion_cuentas_mobile_desktop.json").write_text(json.dumps({
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "motor": git(va.MOTOR), "cloud": git(va.CLOUD), "desktop": git(va.DESKTOP),
        "asar_candidato": (huella_archivo(EXE_DIR / "resources" / "app.asar") or "")[:16],
        "total": len(vi.resultados), "fallas": len(fallas), "resultados": vi.resultados}, indent=1, ensure_ascii=False, default=str),
        encoding="utf-8")
    print(f"\n{len(vi.resultados) - len(fallas)}/{len(vi.resultados)} OK")
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
