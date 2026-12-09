"""Desasignación de vehículos desde el Desktop EMPAQUETADO, con raíces P0 coexistentes (09/12/2026).

MBT en P0 (raíz publicada + raíz de trabajo) y Transportes Andes con
Atlas_empresas junto a la publicada; identidad exigida en ambas. Antes de la
custodia se siembran asignaciones humanas del 01/12 (LUIS: TRAC11 + RAMP22;
ANA en Andes: ANDT55 + ANDR66). Valida:

- desde el Desktop empaquetado (validar_empaquetado.js de
  scripts/validacion_desasignacion): retiro de tracto, rampla y camión rígido
  con revisión previa y confirmación; cambio de tracto + rampla a camión rígido
  y de vuelta; el vehículo liberado se asigna a otro chofer; el chofer queda sin
  vehículo; supervisor sin acceso; Andes aislada y con su propio retiro;
- lo escrito: evidencias append-only (nada se borra, vehículos activos con su
  historial), auditoría de las acciones oficiales con la persona real,
  asignaciones vigentes y publicación a Mobile (las que el PULL envía), raíz de
  trabajo publicada tal cual;
- custodia con versión nueva y PULL de ambas empresas;
- canal del Motor directo: supervisor rechazado y acceso cruzado rechazado sin
  cambiar nada;
- viaje histórico: una guía de LUIS del 05/12 (con TRAC11 vigente) conserva su
  equipo en el informe regenerado después de los retiros (copias de la raíz).

    python scripts/validacion_multiempresa/validar_desasignacion_p0.py <mundo> <checkout cloud> <checkout desktop> <carpeta del exe>

Mundo sintético, Worker real en proceso (D1/R2 locales, TLS local). Nunca toca
G:, el LOCALAPPDATA real ni Cloudflare. Escribe <mundo>/../evidencia/validacion_desasignacion_p0.json.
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
LUIS, ROSA, ANA = "123456785", "140000000", "116405008"
ACTOR_MBT, ACTOR_ANDES = "mbt:mbt.admin", f"{va.ANDES_ID}:andes.admin"
SEMILLA = "2026-12-01T12:00:00+00:00"
base.VEHICULOS["mbt"].update({"TRAC12": "TRACTO", "RAMP23": "CARRO", "RIGD70": "CAMION_RIGIDO"})
SEMBRADAS = {"mbt": {"TRAC11": LUIS, "RAMP22": LUIS}, va.ANDES_ID: {"ANDT55": ANA, "ANDR66": ANA}}


def _sembrar(ruta: Path, asignaciones: dict[str, str]) -> None:
    """Asignaciones humanas previas (01/12), como las reales: evidencia CONFIRMACION_HUMANA con rut_chofer_asociado."""
    catalogo = json.loads(ruta.read_text(encoding="utf-8"))
    for v in catalogo["vehiculos"]:
        rut = asignaciones.get(v["patente_canonica"])
        if rut:
            v["evidencias"].append({
                "tipo": "CONFIRMACION_HUMANA", "identificador_fuente": "SEMILLA_PRUEBA_ASIGNACION", "referencia_hash": "",
                "campos_observados": {"patente": v["patente_canonica"], "tipo": v["tipo"], "observacion": "",
                                      "rut_chofer_asociado": rut},
                "fecha": SEMILLA, "actor_proceso": "JAVIER", "resultado": "SOPORTA"})
    ruta.write_text(json.dumps(catalogo, indent=1), encoding="utf-8")


def preparar_con_asignaciones() -> None:
    base.preparar_con_vehiculos()
    _sembrar(va.MBT / "catalogos_privados" / "vehiculos.json", SEMBRADAS["mbt"])
    _sembrar(va.MUNDO / "iniciales_andes" / "vehiculos.json", SEMBRADAS[va.ANDES_ID])
    ruta = va.MBT / "catalogos_privados" / "choferes.json"
    choferes = json.loads(ruta.read_text(encoding="utf-8"))
    choferes[ROSA] = {"nombre": "ROSA RETIRO SOTO", "rut": "14.000.000-0", "aliases": [], "activo": True}
    ruta.write_text(json.dumps(choferes, indent=1, ensure_ascii=False), encoding="utf-8")


va.preparar = preparar_con_asignaciones


def huellas(raiz: Path) -> dict[str, str | None]:
    return {r: vc.huella_archivo(raiz / r) for r in OPERACIONALES}


def vehiculos(raiz: Path) -> dict[str, dict]:
    return {v["patente_canonica"]: v for v in base.leer(raiz / "catalogos_privados" / "vehiculos.json")["vehiculos"]}


def humanas(v: dict) -> list[dict]:
    return [e for e in v.get("evidencias", []) if e.get("tipo") == "CONFIRMACION_HUMANA"]


def eventos(v: dict) -> list[tuple[str, str, str]]:
    """``(ASIGNA|RETIRA, rut, actor)`` de las confirmaciones humanas, en orden."""
    salida = []
    for e in humanas(v):
        c = e.get("campos_observados") or {}
        if c.get("rut_chofer_asociado"):
            salida.append(("ASIGNA", c["rut_chofer_asociado"], e.get("actor_proceso")))
        elif c.get("operacion") == "DESASIGNACION_CHOFER":
            salida.append(("RETIRA", c.get("rut_chofer_liberado"), e.get("actor_proceso")))
    return salida


def auditoria(raiz: Path) -> list[tuple]:
    ruta = raiz / "operacion" / "actual" / "acciones_operacionales.json"
    if not ruta.is_file():
        return []
    return [(a.get("accion"), a.get("confirmado_por"), a.get("resultado"), (a.get("parametros") or {}).get("patente"))
            for a in base.leer(ruta).get("auditoria", [])]


def entorno(empresa: str, sesion: str | None = None) -> dict:
    env = va.env_mbt() if empresa == "mbt" else va.env_empresa(va.ANDES_ID, va.ANDES)
    env["ATLAS_CLOUD_MOBILE_URL"] = vi.W.url
    if sesion:
        env["ATLAS_SESION"] = sesion
    return env


def motor(empresa: str, *args: str, sesion: str | None = None) -> subprocess.CompletedProcess:
    return va.correr([va.PY, "-B", *args], entorno(empresa, sesion))


def retirar_cli(empresa: str, sesion: str, raiz: Path, chofer: str, patente: str, *extra: str) -> subprocess.CompletedProcess:
    return motor(empresa, str(va.MOTOR / "asignar_vehiculo_chofer.py"), "--raiz-atlas", str(raiz), "--chofer", chofer,
                 "--patente", patente, "--desasignar", "--actor", "JAVIER_DESKTOP", *extra, sesion=sesion)


def rechazado(r: subprocess.CompletedProcess) -> bool:
    texto = r.stdout + r.stderr
    return r.returncode != 0 and any(c in texto for c in ("RAIZ_DE_OTRA_EMPRESA", "ACCESO_ENTRE_EMPRESAS"))


def codigo(r: subprocess.CompletedProcess) -> str:
    texto = r.stdout + r.stderr
    return next((c for c in ("RAIZ_DE_OTRA_EMPRESA", "ACCESO_ENTRE_EMPRESAS") if c in texto), "") or texto[-300:]


def aislado(copia: Path, *args: str) -> dict:
    """Proceso aparte y aislado sobre una COPIA (sin sesión ni registro de empresas, como la base)."""
    local = copia.parent / "local_aislado"
    local.mkdir(parents=True, exist_ok=True)
    env = {**va.base_env(), "PYTHONPATH": str(va.MOTOR), "ATLAS_DATA_DIR": str(copia), "LOCALAPPDATA": str(local),
           "ATLAS_EXCLUSION_RAICES": ""}
    r = va.correr([va.PY, "-B", *args], env)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return {"error": (r.stdout + r.stderr)[-1500:]}


def copiar_catalogos(origen: Path, nombre: str) -> Path:
    copia = va.MUNDO / nombre / "Atlas"
    shutil.rmtree(copia.parent, ignore_errors=True)
    # Sin el registro de identidad ni las cuentas Mobile: la copia no es una raíz de empresa con identidad exigida.
    shutil.copytree(origen / "catalogos_privados", copia / "catalogos_privados",
                    ignore=shutil.ignore_patterns("desktop_usuarios.json", "usuarios_mobile.json"))
    return copia


PUBLICABLES = ("import json,sys\nfrom atlas_core.cloud_asignaciones_vehiculo import asignaciones_publicables_por_rol\n"
               "print(json.dumps(asignaciones_publicables_por_rol(sys.argv[1])))")
INFORME = str(Path(__file__).resolve().parent / "informe_desasignacion.py")


def main() -> int:
    va.EVIDENCIA.mkdir(parents=True, exist_ok=True)
    antes_reales = vc.reales()
    vi.preparar()
    evidencia_desktop = va.EVIDENCIA / "validacion_desasignacion_p0_empaquetado.json"
    try:
        sa = vi.fase_plataforma()
        s = vi.fase_arranque(sa)
        rc, r = vi.ua("andes", "crear", "--usuario", "andes.sup", "--nombre", "Supervisor Andes", "--rol", "supervisor",
                      sesion=s["aa"], clave=base.CLAVE["andes.sup"])
        registrar("preparacion", "el administrador de Andes crea un supervisor", rc == 0, r)
        r = va.correr([va.PY, "-B", "-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(TRABAJO),
                       "--preparar-raiz-trabajo", str(va.MBT)], entorno("mbt"))
        trab0, andes0 = vehiculos(TRABAJO), vehiculos(va.ANDES)
        registrar("mundo", "MBT en P0 con Andes coexistiendo; asignaciones previas del 01/12: LUIS con TRAC11 + RAMP22, ANA con "
                  "ANDT55 + ANDR66; TRAC12, RAMP23 y el rígido RIGD70 libres; ROSA sin vehículo",
                  r.returncode == 0 and (va.LOCAL / "Atlas" / "raiz_publicada.json").is_file()
                  and (va.DRIVE / "Atlas_empresas" / va.ANDES_ID).is_dir()
                  and all(eventos(trab0[p]) == [("ASIGNA", LUIS, "JAVIER")] for p in ("TRAC11", "RAMP22"))
                  and all(not eventos(trab0[p]) for p in ("TRAC12", "RAMP23", "RIGD70"))
                  and all(eventos(andes0[p]) == [("ASIGNA", ANA, "JAVIER")] for p in ("ANDT55", "ANDR66")),
                  {p: eventos(v) for p, v in trab0.items()} | {"salida": r.stderr[-300:]})

        # 1. Sesiones y custodia.
        rc_m, r_m = vi.ua("mbt", "iniciar-sesion", "--usuario", "mbt.admin", clave=base.CLAVE["mbt.admin"])
        rc_a, r_a = vi.ua("andes", "iniciar-sesion", "--usuario", "andes.admin", clave=base.CLAVE["andes.admin"])
        rc_s, r_s = vi.ua("andes", "iniciar-sesion", "--usuario", "andes.sup", clave=base.CLAVE["andes.sup"])
        ses_m, ses_a, ses_s = r_m.get("sesion"), r_a.get("sesion"), r_s.get("sesion")
        registrar("sesion", "inicio de sesión de mbt.admin (MBT en P0), andes.admin y andes.sup",
                  rc_m == 0 and rc_a == 0 and rc_s == 0 and all((ses_m, ses_a, ses_s)), (r_m.get("codigo"), r_a.get("codigo"), r_s.get("codigo")))
        c_m0, c_a0 = base.custodia("mbt", va.MBT), base.custodia("andes", va.ANDES)
        registrar("custodia", "custodia de MBT en P0 y de Andes antes de retirar: distintos 0",
                  c_m0.get("distintos") == 0 and c_a0.get("distintos") == 0, {"mbt": c_m0, "andes": c_a0})

        # 2. Viaje histórico ANTES: guía de LUIS del 05/12 con el tracto leído con un carácter cercano (TRAC17).
        copia_antes = copiar_catalogos(TRABAJO, "copia_historica_antes")
        hist_antes = aislado(copia_antes, INFORME, "procesar", str(copia_antes), LUIS, "LUIS MBTMARCA REYES", "TRAC17", "RAMP22", "05-12-2026")
        viaje = lambda r: (r.get("viajes") or [{}])[0]  # noqa: E731
        registrar("historico", "antes de retirar: la guía de LUIS del 05/12 (tracto leído TRAC17) queda en el informe con su equipo "
                  "vigente TRAC11 + RAMP22",
                  (hist_antes.get("fila") or {}).get("patente_tracto") == "TRAC17"
                  and viaje(hist_antes).get("patentes_tracto") == "TRAC11" and viaje(hist_antes).get("patentes_rampla") == "RAMP22",
                  hist_antes)

        # 3. Desktop empaquetado.
        antes_pub, antes_trab = huellas(va.MBT), huellas(TRABAJO)
        cfg = {"exe": str(base.EXE_DIR / "Atlas Viajes.exe"), "mundo": str(va.MUNDO), "motor": str(va.MOTOR), "python": va.PY,
               "worker": vi.W.url, "cert": str(va.MUNDO / "tls" / "cert.pem"), "evidencia": str(evidencia_desktop),
               "trabajo": str(TRABAJO),
               "tokens": {"mbt": va.TOKEN_MBT, "andes": json.loads(va.CREDENCIALES.read_text(encoding="utf-8"))[
                   f"ATLAS_CLOUD_MOTOR_TOKEN__{va.ANDES_ID.upper().replace('-', '_')}"]},
               "claves": {k: base.CLAVE[k] for k in ("mbt.admin", "andes.admin", "andes.sup")}}
        script = va.DESKTOP / "scripts" / "validacion_desasignacion" / "validar_empaquetado.js"
        config_andes = va.LOCAL / "Atlas" / "empresas" / va.ANDES_ID / "desktop_operacion.json"
        config_andes_bytes = config_andes.read_bytes()
        with open(va.EVIDENCIA / "validacion_desasignacion_p0_empaquetado.log", "w", encoding="utf-8") as salida:
            p = subprocess.run(["node", str(script)], env={**os.environ, "ALTA_CONFIG": json.dumps(cfg)},
                               stdout=salida, stderr=subprocess.STDOUT, timeout=3600, cwd=va.DESKTOP)
        config_andes.write_bytes(config_andes_bytes)
        desk = json.loads(evidencia_desktop.read_text(encoding="utf-8")) if evidencia_desktop.exists() else {}
        for paso in desk.get("evidencia", []):
            registrar("desktop", paso["paso"], True, {k: v for k, v in paso.items() if k != "paso"})
        registrar("desktop", "recorrido completo del Desktop empaquetado (MBT P0, supervisor y administrador de Andes)",
                  p.returncode == 0 and desk.get("ok") is True, desk.get("error", "")[-1500:])

        # 4. Lo escrito en MBT (raíz de trabajo) y su publicación.
        trab, aud_m = vehiculos(TRABAJO), auditoria(TRABAJO)
        esperados = {
            "TRAC11": [("ASIGNA", LUIS, "JAVIER"), ("RETIRA", LUIS, ACTOR_MBT), ("ASIGNA", ROSA, ACTOR_MBT)],
            "RAMP22": [("ASIGNA", LUIS, "JAVIER"), ("RETIRA", LUIS, ACTOR_MBT)],
            "RIGD70": [("ASIGNA", LUIS, ACTOR_MBT), ("RETIRA", LUIS, ACTOR_MBT)],
            "TRAC12": [("ASIGNA", LUIS, ACTOR_MBT)], "RAMP23": [("ASIGNA", LUIS, ACTOR_MBT)],
        }
        registrar("historial", "evidencias append-only: TRAC11 retirado de LUIS y asignado a ROSA; RAMP22 retirado (libre); "
                  "RIGD70 asignado y retirado; TRAC12 + RAMP23 a LUIS; todo por mbt:mbt.admin",
                  all(eventos(trab[pt]) == ev for pt, ev in esperados.items()), {pt: eventos(trab[pt]) for pt in esperados})
        registrar("historial", "nada se borra: mismos vehículos, mismos id, tipo y estado (CONFIRMADO, ACTIVO), evidencias previas "
                  "intactas como prefijo; los no tocados, idénticos",
                  set(trab) == set(trab0)
                  and all(trab[pt]["vehiculo_id"] == trab0[pt]["vehiculo_id"] and trab[pt]["tipo"] == trab0[pt]["tipo"]
                          and (trab[pt]["estado_calidad"], trab[pt]["estado_vigencia"]) == ("CONFIRMADO", "ACTIVO")
                          and trab[pt]["evidencias"][:len(trab0[pt]["evidencias"])] == trab0[pt]["evidencias"] for pt in esperados)
                  and {k: v for k, v in trab.items() if k not in esperados} == {k: v for k, v in trab0.items() if k not in esperados},
                  {pt: (trab[pt]["tipo"], trab[pt]["estado_vigencia"], len(trab[pt]["evidencias"])) for pt in esperados})
        esperada = sorted([("CHOFER_DESASIGNAR_VEHICULO", ACTOR_MBT, "APLICADA", pt) for pt in ("TRAC11", "RAMP22", "RIGD70")]
                          + [("CHOFER_ASIGNAR_VEHICULO", ACTOR_MBT, "APLICADA", pt) for pt in ("RIGD70", "TRAC12", "RAMP23", "TRAC11")])
        registrar("auditoria", "auditoría de MBT: 3 retiros (CHOFER_DESASIGNAR_VEHICULO) y 4 asignaciones, APLICADA, confirmadas "
                  "por mbt:mbt.admin; ningún rechazo dejó registro", sorted(aud_m) == esperada, aud_m)
        despues_pub, despues_trab = huellas(va.MBT), huellas(TRABAJO)
        registrar("publicacion", "la publicada de MBT recibió exactamente lo confirmado (idéntica a la de trabajo); choferes intactos",
                  despues_trab["catalogos_privados/vehiculos.json"] != antes_trab["catalogos_privados/vehiculos.json"]
                  and despues_pub == despues_trab
                  and despues_trab["catalogos_privados/choferes.json"] == antes_trab["catalogos_privados/choferes.json"],
                  {"antes": antes_pub, "publicada": despues_pub, "trabajo": despues_trab})
        copia_pub = copiar_catalogos(TRABAJO, "copia_publicables")
        pub = aislado(copia_pub, "-c", PUBLICABLES, str(copia_pub))
        registrar("mobile", "asignaciones que el PULL publica a Mobile: LUIS TRAC12 + RAMP23, ROSA TRAC11; RAMP22 y RIGD70 ya no se publican",
                  pub == {"tracto": sorted([{"chofer_id": LUIS, "patente": "TRAC12"}, {"chofer_id": ROSA, "patente": "TRAC11"}],
                                           key=lambda x: x["chofer_id"]),
                          "rampla": [{"chofer_id": LUIS, "patente": "RAMP23"}]}, pub)
        andes_v, aud_a = vehiculos(va.ANDES), auditoria(va.ANDES)
        registrar("aislamiento", "Andes: sólo ANDR66 retirado de ANA por andes-prueba:andes.admin (sigue activo); ANDT55 sigue con ANA; "
                  "ningún vehículo de MBT en Andes",
                  eventos(andes_v["ANDR66"]) == [("ASIGNA", ANA, "JAVIER"), ("RETIRA", ANA, ACTOR_ANDES)]
                  and andes_v["ANDR66"]["estado_vigencia"] == "ACTIVO"
                  and {k: v for k, v in andes_v.items() if k != "ANDR66"} == {k: v for k, v in andes0.items() if k != "ANDR66"}
                  and not set(esperados) & set(andes_v)
                  and aud_a == [("CHOFER_DESASIGNAR_VEHICULO", ACTOR_ANDES, "APLICADA", "ANDR66")],
                  {"andes": {k: eventos(v) for k, v in andes_v.items()}, "auditoria": aud_a})

        # 5. Custodia y PULL.
        c_m1, c_a1 = base.custodia("mbt", va.MBT), base.custodia("andes", va.ANDES)
        registrar("custodia", "custodia tras los retiros: MBT y Andes con distintos 0 y versión nueva",
                  c_m1.get("distintos") == 0 and c_a1.get("distintos") == 0
                  and (c_m1.get("version") or 0) > (c_m0.get("version") or 0) and (c_a1.get("version") or 0) > (c_a0.get("version") or 0),
                  {"mbt": c_m1, "andes": c_a1})
        pulls = {e: motor(e, str(va.MOTOR / "sincronizar_mobile_cloud.py"), "--raiz-atlas", str(raiz), "--sin-procesar",
                          "--base-url", vi.W.url, "--consumidor", consumidor)
                 for e, raiz, consumidor in (("mbt", va.MBT, "pc-casa-sintetico"), ("andes", va.ANDES, "pc-andes-sintetico"))}
        registrar("pull", "PULL de MBT (sobre la publicada, como la tarea de CASA) y de Andes tras retirar: código 0",
                  all(x.returncode == 0 for x in pulls.values()), {k: (x.returncode, (x.stdout + x.stderr)[-600:]) for k, x in pulls.items()})
        trab2 = vehiculos(TRABAJO)
        registrar("pull", "el PULL conserva los retiros y las asignaciones de cada empresa",
                  all(eventos(trab2[pt]) == ev for pt, ev in esperados.items())
                  and eventos(vehiculos(va.ANDES)["ANDR66"])[-1] == ("RETIRA", ANA, ACTOR_ANDES))

        # 6. Canal del Motor directo: supervisor y acceso cruzado.
        mbt_pub, mbt_trab, andes_raiz = va.inventario(va.MBT), va.inventario(TRABAJO), va.inventario(va.ANDES)
        propio = retirar_cli("andes", ses_a, va.ANDES, ANA, "ANDT55", "--solo-validar")
        sup = retirar_cli("andes", ses_s, va.ANDES, ANA, "ANDT55")
        registrar("permisos", "con su sesión, andes.admin revisa el retiro de ANDT55 (control); andes.sup es rechazado por la puerta del Motor",
                  propio.returncode == 0 and '"VALIDO_SIN_ESCRIBIR"' in propio.stdout and sup.returncode != 0
                  and "PERMISO_DENEGADO" in sup.stdout + sup.stderr,
                  {"admin": propio.stdout[-300:], "sup": (sup.returncode, (sup.stdout + sup.stderr)[-300:])})
        cruces = {
            "andes.admin → MBT trabajo (retiro)": retirar_cli("andes", ses_a, TRABAJO, LUIS, "TRAC12"),
            "andes.admin → MBT publicada (retiro)": retirar_cli("andes", ses_a, va.MBT, LUIS, "TRAC12"),
            "andes.admin → MBT trabajo (revisión)": retirar_cli("andes", ses_a, TRABAJO, LUIS, "TRAC12", "--solo-validar"),
            "mbt.admin → Andes (retiro)": retirar_cli("mbt", ses_m, va.ANDES, ANA, "ANDT55"),
            "mbt.admin → Andes (revisión)": retirar_cli("mbt", ses_m, va.ANDES, ANA, "ANDT55", "--solo-validar"),
        }
        registrar("cruce", "acceso cruzado rechazado en ambos sentidos (raíz publicada y de trabajo; revisión y retiro)",
                  all(rechazado(x) for x in cruces.values()), {k: (x.returncode, codigo(x)) for k, x in cruces.items()})
        registrar("cruce", "los intentos cruzados y los rechazos no cambiaron nada en ninguna raíz",
                  va.inventario(va.MBT) == mbt_pub and va.inventario(TRABAJO) == mbt_trab and va.inventario(va.ANDES) == andes_raiz)
        sobrantes = sorted(str(x.relative_to(va.MBT)) for x in va.MBT.rglob("*")
                           if x.is_file() and (x.name.startswith(".atlas_lock_") or x.suffix == ".tmp"))
        registrar("publicacion", "sin locks ni temporales en la raíz publicada", not sobrantes, sobrantes)

        # 7. Viaje histórico DESPUÉS: el mismo dataset, informe regenerado con los catálogos posteriores.
        copia_despues = copiar_catalogos(TRABAJO, "copia_historica_despues")
        hist_despues = aislado(copia_despues, INFORME, "informe", str(copia_despues), str(hist_antes.get("dataset", "")), "despues")
        registrar("historico", "después de retirar TRAC11 y RAMP22 (y de asignar TRAC12 + RAMP23 a LUIS hoy), el informe regenerado "
                  "de la guía del 05/12 conserva TRAC11 + RAMP22: los retiros no cambian viajes históricos",
                  viaje(hist_despues).get("patentes_tracto") == "TRAC11" and viaje(hist_despues).get("patentes_rampla") == "RAMP22"
                  and hist_despues.get("viajes") == hist_antes.get("viajes"),
                  {"antes": hist_antes.get("viajes"), "despues": hist_despues})
        registrar("historico", "las copias no tocaron la raíz de trabajo ni la publicada",
                  va.inventario(TRABAJO) == mbt_trab and va.inventario(va.MBT) == mbt_pub)
    finally:
        vi.W.cerrar()
    registrar("preservacion", "registros y Desktop REALES (G:, asar instalado) idénticos antes y después (sólo lectura)",
              vc.reales() == antes_reales, {k: (v or "")[:12] for k, v in antes_reales.items()})
    fallas = [x for x in vi.resultados if not x["ok"]]
    git = lambda d: subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    estado = lambda d: subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    (va.EVIDENCIA / "validacion_desasignacion_p0.json").write_text(json.dumps({
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "motor": git(va.MOTOR), "motor_sin_commit": estado(va.MOTOR),
        "cloud": git(va.CLOUD), "desktop": git(va.DESKTOP), "desktop_sin_commit": estado(va.DESKTOP),
        "asar_candidato": vc.huella_archivo(base.EXE_DIR / "resources" / "app.asar"),
        "total": len(vi.resultados), "fallas": len(fallas), "resultados": vi.resultados}, indent=1, ensure_ascii=False, default=str),
        encoding="utf-8")
    print(f"\n{len(vi.resultados) - len(fallas)}/{len(vi.resultados)} OK")
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
