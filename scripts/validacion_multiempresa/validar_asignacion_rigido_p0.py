"""Asignación de camiones rígidos desde el Desktop EMPAQUETADO, con raíces P0 coexistentes (09/12/2026).

MBT en P0 (raíz publicada + raíz de trabajo) y Transportes Andes con
Atlas_empresas junto a la publicada; identidad exigida en ambas. Valida:

- inicio de sesión y custodia de ambas empresas;
- desde el Desktop empaquetado (validar_empaquetado.js): ficha de un chofer
  existente sin vehículo (caso Toledo) recibe un tracto heredado sin confirmar
  (LEGR63, como BKYK63) como camión rígido; «Nuevo chofer» con camión rígido y
  con tracto + rampla; combinaciones incompatibles y un tracto confirmado por una
  persona, rechazados sin escribir; supervisor sin acceso; Andes aislada;
- lo escrito: tipo confirmado con evidencia append-only (id, alias y evidencias
  previas intactos), asociaciones con actor real, auditoría de la acción
  oficial, raíz de trabajo publicada tal cual; Andes sólo en su catálogo;
- custodia con versión nueva y PULL de ambas empresas;
- canal del Motor directo: «Nuevo chofer» rígido + rampla rechazado por el Motor,
  supervisor rechazado, acceso cruzado rechazado sin cambiar nada;
- una guía del chofer con el camión rígido, procesada (OCR simulado) sobre una
  COPIA de la raíz de trabajo, no exige rampla y llega al informe de viajes.

    python scripts/validacion_multiempresa/validar_asignacion_rigido_p0.py <mundo> <checkout cloud> <checkout desktop> <carpeta del exe>

Mundo sintético, Worker real en proceso (D1/R2 locales, TLS local). Nunca toca
G:, el LOCALAPPDATA real ni Cloudflare. Escribe <mundo>/../evidencia/validacion_asignacion_rigido_p0.json.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar_alta_chofer_desktop as base  # noqa: E402  (mundo con vehículos; extrae <exe> de sys.argv)

va, vi, vc = base.va, base.vi, base.vc
registrar = vi.registrar
TRABAJO = va.MUNDO / "trabajo" / "Atlas"
OPERACIONALES = ("catalogos_privados/vehiculos.json", "catalogos_privados/choferes.json", "operacion/actual/acciones_operacionales.json")
LUIS, ROSA, TOMAS, ANA = "123456785", "140000000", "150000009", "116405008"
ACTOR_MBT, ACTOR_ANDES = "mbt:mbt.admin", f"{va.ANDES_ID}:andes.admin"
# LEGR63: tracto heredado del catálogo antiguo que nadie confirmó (como BKYK63); RIGD70: camión rígido.
base.VEHICULOS["mbt"].update({"LEGR63": "TRACTO", "RIGD70": "CAMION_RIGIDO"})
ASIGNADAS_MBT = {"LEGR63": LUIS, "RIGD70": ROSA, "TRAC11": TOMAS, "RAMP22": TOMAS}


def huellas(raiz: Path) -> dict[str, str | None]:
    return {r: vc.huella_archivo(raiz / r) for r in OPERACIONALES}


def vehiculos(raiz: Path) -> dict[str, dict]:
    return {v["patente_canonica"]: v for v in base.leer(raiz / "catalogos_privados" / "vehiculos.json")["vehiculos"]}


def humanas(v: dict) -> list[dict]:
    return [e for e in v.get("evidencias", []) if e.get("tipo") == "CONFIRMACION_HUMANA"]


def auditoria(raiz: Path) -> list[tuple]:
    ruta = raiz / "operacion" / "actual" / "acciones_operacionales.json"
    if not ruta.is_file():
        return []
    return [(a.get("accion"), a.get("confirmado_por"), a.get("resultado"), (a.get("parametros") or {}).get("patente"),
             (a.get("parametros") or {}).get("rol"))
            for a in base.leer(ruta).get("auditoria", [])]


def asociado(v: dict, rut: str, actor: str) -> bool:
    ultima = (humanas(v) or [{}])[-1]
    return (ultima.get("actor_proceso") == actor and (ultima.get("campos_observados") or {}).get("rut_chofer_asociado") == rut
            and str(ultima.get("identificador_fuente", "")).startswith("ACCION_OPERACIONAL:"))


def entorno(empresa: str, sesion: str | None = None) -> dict:
    env = va.env_mbt() if empresa == "mbt" else va.env_empresa(va.ANDES_ID, va.ANDES)
    env["ATLAS_CLOUD_MOBILE_URL"] = vi.W.url
    if sesion:
        env["ATLAS_SESION"] = sesion
    return env


def motor(empresa: str, *args: str, sesion: str | None = None) -> subprocess.CompletedProcess:
    return va.correr([va.PY, "-B", *args], entorno(empresa, sesion))


def asignar_cli(empresa: str, sesion: str, raiz: Path, chofer: str, patente: str, rol: str, *extra: str) -> subprocess.CompletedProcess:
    return motor(empresa, str(va.MOTOR / "asignar_vehiculo_chofer.py"), "--raiz-atlas", str(raiz), "--chofer", chofer,
                 "--patente", patente, "--rol", rol, "--actor", "JAVIER_DESKTOP", *extra, sesion=sesion)


def rechazado(r: subprocess.CompletedProcess) -> bool:
    texto = r.stdout + r.stderr
    return r.returncode != 0 and any(c in texto for c in ("RAIZ_DE_OTRA_EMPRESA", "ACCESO_ENTRE_EMPRESAS"))


def codigo(r: subprocess.CompletedProcess) -> str:
    texto = r.stdout + r.stderr
    return next((c for c in ("RAIZ_DE_OTRA_EMPRESA", "ACCESO_ENTRE_EMPRESAS") if c in texto), "") or texto[-300:]


def guia(raiz_copia: Path, rut: str, nombre: str, patente: str, lectura: str) -> dict:
    """La guía se procesa en un proceso aparte y aislado sobre la copia (como el constructor de catálogos de
    la base: sin sesión ni registro de empresas; la puerta de identidad no clasifica scripts de prueba)."""
    aislado = raiz_copia.parent / "local_aislado"
    aislado.mkdir(parents=True, exist_ok=True)
    env = {**va.base_env(), "PYTHONPATH": str(va.MOTOR), "ATLAS_DATA_DIR": str(raiz_copia), "LOCALAPPDATA": str(aislado),
           "ATLAS_EXCLUSION_RAICES": ""}
    r = va.correr([va.PY, "-B", str(va.MOTOR / "scripts" / "validacion_multiempresa" / "guia_camion_rigido.py"),
                   str(raiz_copia), rut, nombre, patente, lectura], env)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return {"error": (r.stdout + r.stderr)[-1200:]}


def main() -> int:
    va.EVIDENCIA.mkdir(parents=True, exist_ok=True)
    antes_reales = vc.reales()
    vi.preparar()
    evidencia_desktop = va.EVIDENCIA / "validacion_asignacion_rigido_p0_empaquetado.json"
    try:
        sa = vi.fase_plataforma()
        s = vi.fase_arranque(sa)
        rc, r = vi.ua("andes", "crear", "--usuario", "andes.sup", "--nombre", "Supervisor Andes", "--rol", "supervisor",
                      sesion=s["aa"], clave=base.CLAVE["andes.sup"])
        registrar("preparacion", "el administrador de Andes crea un supervisor", rc == 0, r)
        r = va.correr([va.PY, "-B", "-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(TRABAJO),
                       "--preparar-raiz-trabajo", str(va.MBT)], entorno("mbt"))
        legr = vehiculos(TRABAJO).get("LEGR63", {})
        registrar("mundo", "MBT en P0 con Andes coexistiendo; LEGR63 tracto heredado sin confirmar (como BKYK63) y RIGD70 camión rígido",
                  r.returncode == 0 and (va.LOCAL / "Atlas" / "raiz_publicada.json").is_file()
                  and (va.DRIVE / "Atlas_empresas" / va.ANDES_ID).is_dir()
                  and legr.get("tipo") == "TRACTO" and legr.get("procedencia") == "CATALOGO_LEGACY" and not legr.get("confirmado_por")
                  and not humanas(legr) and vehiculos(TRABAJO)["RIGD70"]["tipo"] == "CAMION_RIGIDO",
                  {"legr63": {k: legr.get(k) for k in ("tipo", "procedencia", "confirmado_por")}, "salida": r.stderr[-300:]})

        # 1. Sesiones y custodia.
        rc_m, r_m = vi.ua("mbt", "iniciar-sesion", "--usuario", "mbt.admin", clave=base.CLAVE["mbt.admin"])
        rc_a, r_a = vi.ua("andes", "iniciar-sesion", "--usuario", "andes.admin", clave=base.CLAVE["andes.admin"])
        rc_s, r_s = vi.ua("andes", "iniciar-sesion", "--usuario", "andes.sup", clave=base.CLAVE["andes.sup"])
        ses_m, ses_a, ses_s = r_m.get("sesion"), r_a.get("sesion"), r_s.get("sesion")
        registrar("sesion", "inicio de sesión de mbt.admin (MBT en P0), andes.admin y andes.sup",
                  rc_m == 0 and rc_a == 0 and rc_s == 0 and all((ses_m, ses_a, ses_s)), (r_m.get("codigo"), r_a.get("codigo"), r_s.get("codigo")))
        c_m0, c_a0 = base.custodia("mbt", va.MBT), base.custodia("andes", va.ANDES)
        registrar("custodia", "custodia de MBT en P0 y de Andes antes de asignar: distintos 0",
                  c_m0.get("distintos") == 0 and c_a0.get("distintos") == 0, {"mbt": c_m0, "andes": c_a0})

        # 2. Desktop empaquetado.
        antes_pub, antes_trab = huellas(va.MBT), huellas(TRABAJO)
        vehiculos_antes_m, vehiculos_antes_a = vehiculos(TRABAJO), vehiculos(va.ANDES)
        cfg = {"exe": str(base.EXE_DIR / "Atlas Viajes.exe"), "mundo": str(va.MUNDO), "motor": str(va.MOTOR), "python": va.PY,
               "worker": vi.W.url, "cert": str(va.MUNDO / "tls" / "cert.pem"), "evidencia": str(evidencia_desktop),
               "trabajo": str(TRABAJO),
               "tokens": {"mbt": va.TOKEN_MBT, "andes": json.loads(va.CREDENCIALES.read_text(encoding="utf-8"))[
                   f"ATLAS_CLOUD_MOTOR_TOKEN__{va.ANDES_ID.upper().replace('-', '_')}"]},
               "claves": {k: base.CLAVE[k] for k in ("mbt.admin", "andes.admin", "andes.sup")}}
        script = va.DESKTOP / "scripts" / "validacion_asignacion_rigido" / "validar_empaquetado.js"
        config_andes = va.LOCAL / "Atlas" / "empresas" / va.ANDES_ID / "desktop_operacion.json"
        config_andes_bytes = config_andes.read_bytes()
        with open(va.EVIDENCIA / "validacion_asignacion_rigido_p0_empaquetado.log", "w", encoding="utf-8") as salida:
            p = subprocess.run(["node", str(script)], env={**os.environ, "ALTA_CONFIG": json.dumps(cfg)},
                               stdout=salida, stderr=subprocess.STDOUT, timeout=3000, cwd=va.DESKTOP)
        config_andes.write_bytes(config_andes_bytes)
        desk = json.loads(evidencia_desktop.read_text(encoding="utf-8")) if evidencia_desktop.exists() else {}
        for paso in desk.get("evidencia", []):
            registrar("desktop", paso["paso"], True, {k: v for k, v in paso.items() if k != "paso"})
        registrar("desktop", "recorrido completo del Desktop empaquetado (MBT P0, supervisor y administrador de Andes)",
                  p.returncode == 0 and desk.get("ok") is True, desk.get("error", "")[-1500:])

        # 3. Lo escrito en MBT (raíz de trabajo) y su publicación.
        trab, aud_m = vehiculos(TRABAJO), auditoria(TRABAJO)
        legr, antes_legr = trab.get("LEGR63", {}), vehiculos_antes_m["LEGR63"]
        evid = legr.get("evidencias", [])
        reclasificacion = (humanas(legr) or [{}])[0].get("campos_observados") or {}
        registrar("tipo", "LEGR63 confirmado como CAMION_RIGIDO por mbt:mbt.admin: mismo id, alias y evidencias previas; "
                  "se agregan la confirmación del tipo y la asociación (append-only)",
                  legr.get("tipo") == "CAMION_RIGIDO" and legr.get("confirmado_por") == ACTOR_MBT and legr.get("fecha_confirmacion")
                  and legr.get("vehiculo_id") == antes_legr.get("vehiculo_id") and legr.get("aliases") == antes_legr.get("aliases")
                  and legr.get("procedencia") == antes_legr.get("procedencia")
                  and evid[:len(antes_legr["evidencias"])] == antes_legr["evidencias"] and len(evid) == len(antes_legr["evidencias"]) + 2
                  and reclasificacion.get("tipo") == "CAMION_RIGIDO" and reclasificacion.get("tipo_anterior") == "TRACTO"
                  and asociado(legr, LUIS, ACTOR_MBT),
                  {"tipo": legr.get("tipo"), "confirmado_por": legr.get("confirmado_por"), "evidencias": len(evid), "reclasificacion": reclasificacion})
        registrar("asignacion", "asociaciones vigentes: LEGR63→LUIS (ficha), RIGD70→ROSA, TRAC11+RAMP22→TOMAS («Nuevo chofer»), "
                  "por mbt:mbt.admin; TRAC11 sigue TRACTO, RIGD70 sigue CAMION_RIGIDO; el resto del catálogo intacto",
                  all(asociado(trab[pt], rut, ACTOR_MBT) for pt, rut in ASIGNADAS_MBT.items())
                  and trab["TRAC11"]["tipo"] == "TRACTO" and trab["RIGD70"]["tipo"] == "CAMION_RIGIDO" and trab["RAMP22"]["tipo"] == "CARRO"
                  and {k: v for k, v in trab.items() if k not in ASIGNADAS_MBT} == {k: v for k, v in vehiculos_antes_m.items() if k not in ASIGNADAS_MBT},
                  {k: (v.get("tipo"), [(e.get("campos_observados") or {}).get("rut_chofer_asociado") for e in humanas(v)]) for k, v in trab.items()})
        choferes_m = base.leer(TRABAJO / "catalogos_privados" / "choferes.json")
        registrar("asignacion", "choferes nuevos ROSA y TOMAS registrados; LUIS intacto",
                  ROSA in choferes_m and TOMAS in choferes_m and choferes_m.get(LUIS, {}).get("nombre") == "LUIS MBTMARCA REYES", sorted(choferes_m))
        esperada = sorted([("CHOFER_ASIGNAR_VEHICULO", ACTOR_MBT, "APLICADA", pt, rol) for pt, rol in
                           (("LEGR63", "CAMION_RIGIDO"), ("RIGD70", "CAMION_RIGIDO"), ("TRAC11", "TRACTO"), ("RAMP22", "RAMPLA"))])
        registrar("auditoria", "auditoría de MBT: sólo CHOFER_ASIGNAR_VEHICULO (LEGR63 y RIGD70 como camión rígido, TRAC11, RAMP22), "
                  "APLICADA, confirmada por mbt:mbt.admin; ningún rechazo dejó registro", sorted(aud_m) == esperada, aud_m)
        despues_pub, despues_trab = huellas(va.MBT), huellas(TRABAJO)
        registrar("publicacion", "la publicada de MBT recibió exactamente lo confirmado (idéntica a la de trabajo)",
                  all(despues_trab[k] != antes_trab[k] for k in OPERACIONALES) and despues_pub == despues_trab,
                  {"antes": antes_pub, "publicada": despues_pub, "trabajo": despues_trab})
        andes_v, aud_a = vehiculos(va.ANDES), auditoria(va.ANDES)
        registrar("aislamiento", "Andes: sólo ANDT55→ANA como tracto (sigue TRACTO) por andes-prueba:andes.admin; ningún vehículo de MBT en Andes",
                  asociado(andes_v["ANDT55"], ANA, ACTOR_ANDES) and andes_v["ANDT55"]["tipo"] == "TRACTO"
                  and {k: v for k, v in andes_v.items() if k != "ANDT55"} == {k: v for k, v in vehiculos_antes_a.items() if k != "ANDT55"}
                  and not set(ASIGNADAS_MBT) & set(andes_v)
                  and aud_a == [("CHOFER_ASIGNAR_VEHICULO", ACTOR_ANDES, "APLICADA", "ANDT55", "TRACTO")],
                  {"andes": sorted(andes_v), "auditoria": aud_a})

        # 4. Custodia y PULL.
        c_m1, c_a1 = base.custodia("mbt", va.MBT), base.custodia("andes", va.ANDES)
        registrar("custodia", "custodia tras las asignaciones: MBT y Andes con distintos 0 y versión nueva",
                  c_m1.get("distintos") == 0 and c_a1.get("distintos") == 0
                  and (c_m1.get("version") or 0) > (c_m0.get("version") or 0) and (c_a1.get("version") or 0) > (c_a0.get("version") or 0),
                  {"mbt": c_m1, "andes": c_a1})
        pulls = {e: motor(e, str(va.MOTOR / "sincronizar_mobile_cloud.py"), "--raiz-atlas", str(raiz), "--sin-procesar",
                          "--base-url", vi.W.url, "--consumidor", consumidor)
                 for e, raiz, consumidor in (("mbt", va.MBT, "pc-casa-sintetico"), ("andes", va.ANDES, "pc-andes-sintetico"))}
        registrar("pull", "PULL de MBT (sobre la publicada, como la tarea de CASA) y de Andes tras asignar: código 0",
                  all(x.returncode == 0 for x in pulls.values()), {k: (x.returncode, (x.stdout + x.stderr)[-400:]) for k, x in pulls.items()})
        trab2 = vehiculos(TRABAJO)
        registrar("pull", "el PULL conserva el tipo confirmado y las asignaciones de cada empresa",
                  trab2["LEGR63"]["tipo"] == "CAMION_RIGIDO" and all(asociado(trab2[pt], rut, ACTOR_MBT) for pt, rut in ASIGNADAS_MBT.items())
                  and asociado(vehiculos(va.ANDES)["ANDT55"], ANA, ACTOR_ANDES))

        # 5. Canal del Motor directo: rígido + rampla en «Nuevo chofer», permisos y acceso cruzado.
        mbt_pub, mbt_trab, andes_raiz = va.inventario(va.MBT), va.inventario(TRABAJO), va.inventario(va.ANDES)
        combinado = motor("mbt", str(va.MOTOR / "alta_chofer_mobile.py"), "--raiz-atlas", str(va.MBT), "--rut", "13.500.000-0",
                          "--nombre", "OTRO RIGIDO PRUEBA", "--solo-chofer", "--camion-rigido", "RIGD70", "--rampla", "RAMP22",
                          "--actor", "JAVIER_DESKTOP", "--solo-validar", sesion=ses_m)
        registrar("combinacion", "el Motor rechaza «Nuevo chofer» con camión rígido + rampla (COMBINACION_INCOMPATIBLE)",
                  combinado.returncode != 0 and "COMBINACION_INCOMPATIBLE" in combinado.stdout, combinado.stdout[-300:])
        propio = asignar_cli("andes", ses_a, va.ANDES, ANA, "ANDR66", "rampla", "--solo-validar")
        sup = asignar_cli("andes", ses_s, va.ANDES, ANA, "ANDR66", "rampla")
        registrar("permisos", "con su sesión, andes.admin revisa en su raíz (control); andes.sup es rechazado por la puerta del Motor",
                  propio.returncode == 0 and '"VALIDO_SIN_ESCRIBIR"' in propio.stdout and sup.returncode != 0
                  and "PERMISO_DENEGADO" in sup.stdout + sup.stderr,
                  {"admin": propio.stdout[-300:], "sup": (sup.returncode, (sup.stdout + sup.stderr)[-300:])})
        cruces = {
            "andes.admin → MBT trabajo (asignación)": asignar_cli("andes", ses_a, TRABAJO, LUIS, "RIGD70", "camion_rigido"),
            "andes.admin → MBT publicada (asignación)": asignar_cli("andes", ses_a, va.MBT, LUIS, "RIGD70", "camion_rigido"),
            "andes.admin → MBT trabajo (revisión)": asignar_cli("andes", ses_a, TRABAJO, LUIS, "RIGD70", "camion_rigido", "--solo-validar"),
            "mbt.admin → Andes (asignación)": asignar_cli("mbt", ses_m, va.ANDES, ANA, "ANDR66", "rampla"),
            "mbt.admin → Andes (revisión)": asignar_cli("mbt", ses_m, va.ANDES, ANA, "ANDR66", "rampla", "--solo-validar"),
        }
        registrar("cruce", "acceso cruzado rechazado en ambos sentidos (raíz publicada y de trabajo; revisión y asignación)",
                  all(rechazado(x) for x in cruces.values()), {k: (x.returncode, codigo(x)) for k, x in cruces.items()})
        registrar("cruce", "los intentos cruzados, el combinado y los rechazos no cambiaron nada en ninguna raíz",
                  va.inventario(va.MBT) == mbt_pub and va.inventario(TRABAJO) == mbt_trab and va.inventario(va.ANDES) == andes_raiz)
        sobrantes = sorted(str(x.relative_to(va.MBT)) for x in va.MBT.rglob("*")
                           if x.is_file() and (x.name.startswith(".atlas_lock_") or x.suffix == ".tmp"))
        registrar("publicacion", "sin locks ni temporales en la raíz publicada", not sobrantes, sobrantes)

        # 6. Guía del chofer con camión rígido, sobre una COPIA de la raíz de trabajo (nunca la de la prueba).
        copia = va.MUNDO / "copia_guia" / "Atlas"
        shutil.rmtree(copia.parent, ignore_errors=True)
        # Sólo los catálogos que lee el procesamiento: sin el registro de identidad (desktop_usuarios.json)
        # ni las cuentas Mobile, la copia no es una raíz de empresa con identidad exigida.
        shutil.copytree(TRABAJO / "catalogos_privados", copia / "catalogos_privados",
                        ignore=shutil.ignore_patterns("desktop_usuarios.json", "usuarios_mobile.json"))
        resultados = {lectura: guia(copia, LUIS, "LUIS MBTMARCA REYES", "LEGR63", lectura) for lectura in ("LEGR63", "LEGR68")}
        exacta, cercana = resultados["LEGR63"], resultados["LEGR68"]
        viaje = lambda r: (r.get("viajes") or [{}])[0]  # noqa: E731
        registrar("guia", "guía del chofer con camión rígido (lectura exacta): procesada sin exigir rampla y en el informe de viajes "
                  "con LEGR63 en el campo del tracto y sin rampla",
                  exacta.get("sin_rampla_exigida") is True and not exacta.get("decisiones") and not exacta.get("equipo_vigente")
                  and viaje(exacta).get("patentes_tracto") == "LEGR63" and viaje(exacta).get("patentes_rampla") == ""
                  and viaje(exacta).get("ruts_chofer") == "12.345.678-5", exacta)
        registrar("guia", "lectura OCR cercana (LEGR68): la asignación vigente la corrige a LEGR63; la rampla ausente queda ausente",
                  cercana.get("sin_rampla_exigida") is True
                  and cercana.get("equipo_vigente") == {"patente_tracto": {"valor_documental": "LEGR68", "valor_operacional": "LEGR63",
                                                                           "motivo": "LECTURA_OCR_CERCANA"}}
                  and viaje(cercana).get("patentes_tracto") == "LEGR63" and viaje(cercana).get("patentes_rampla") == "", cercana)
        registrar("guia", "procesar la guía no tocó la raíz de trabajo ni la publicada",
                  va.inventario(TRABAJO) == mbt_trab and va.inventario(va.MBT) == mbt_pub)
    finally:
        vi.W.cerrar()
    registrar("preservacion", "registros y Desktop REALES (G:, asar instalado) idénticos antes y después (sólo lectura)",
              vc.reales() == antes_reales, {k: (v or "")[:12] for k, v in antes_reales.items()})
    fallas = [x for x in vi.resultados if not x["ok"]]
    git = lambda d: subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    estado = lambda d: subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    (va.EVIDENCIA / "validacion_asignacion_rigido_p0.json").write_text(json.dumps({
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "motor": git(va.MOTOR), "motor_sin_commit": estado(va.MOTOR),
        "cloud": git(va.CLOUD), "desktop": git(va.DESKTOP), "desktop_sin_commit": estado(va.DESKTOP),
        "asar_candidato": vc.huella_archivo(base.EXE_DIR / "resources" / "app.asar"),
        "total": len(vi.resultados), "fallas": len(fallas), "resultados": vi.resultados}, indent=1, ensure_ascii=False, default=str),
        encoding="utf-8")
    print(f"\n{len(vi.resultados) - len(fallas)}/{len(vi.resultados)} OK")
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
