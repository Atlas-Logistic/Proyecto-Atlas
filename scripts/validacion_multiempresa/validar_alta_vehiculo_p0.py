"""Alta autónoma de vehículos desde el Desktop EMPAQUETADO, con raíces P0 coexistentes (09/12/2026).

MBT en P0 (raíz publicada + raíz de trabajo) y Transportes Andes con
Atlas_empresas junto a la publicada; identidad exigida en ambas. Valida:

- inicio de sesión y custodia de ambas empresas;
- «Nuevo vehículo» desde el Desktop empaquetado: revisión sin escritura (formato,
  tipo, duplicados de la empresa), alta por el canal oficial (escritor oficial +
  VEHICULO_REGISTRAR) con actor real y auditoría, en la raíz de trabajo de MBT y
  publicada tal cual; tracto disponible de inmediato para «Nuevo chofer»;
- supervisor sin alta (PERMISO_DENEGADO), Andes valida y registra en SU catálogo;
- custodia con versión nueva y PULL de ambas empresas;
- acceso cruzado rechazado (alta_vehiculo.py con la sesión de una empresa sobre
  las raíces de la otra, publicada y de trabajo) sin cambiar nada.

    python scripts/validacion_multiempresa/validar_alta_vehiculo_p0.py <mundo> <checkout cloud> <checkout desktop> <carpeta del exe>

Mundo sintético, Worker real en proceso (D1/R2 locales, TLS local). Nunca toca
G:, el LOCALAPPDATA real ni Cloudflare. Escribe <mundo>/../evidencia/validacion_alta_vehiculo_p0.json.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar_alta_chofer_desktop as base  # noqa: E402  (mundo con vehículos; extrae <exe> de sys.argv)

va, vi, vc = base.va, base.vi, base.vc
registrar = vi.registrar
TRABAJO = va.MUNDO / "trabajo" / "Atlas"
OPERACIONALES = ("catalogos_privados/vehiculos.json", "operacion/actual/acciones_operacionales.json")
NUEVOS_MBT = {"BCDF12": "TRACTO", "GHJK56": "CAMION_RIGIDO"}
NUEVOS_ANDES = {"ANDE77": "CARRO"}

# Un vehículo de MBT detectado por OCR y todavía en revisión (OBSERVADO), sembrado antes de la custodia.
base.VEHICULOS["mbt"]["OBSV44"] = "CARRO"
_catalogo_original = base.catalogo_vehiculos


def _catalogo_con_observado(empresa: str) -> dict:
    catalogo = _catalogo_original(empresa)
    for v in catalogo["vehiculos"]:
        if v["patente_canonica"] == "OBSV44":
            v["estado_calidad"] = "OBSERVADO"
    return catalogo


base.catalogo_vehiculos = _catalogo_con_observado


def huellas(raiz: Path) -> dict[str, str | None]:
    return {r: vc.huella_archivo(raiz / r) for r in OPERACIONALES}


def vehiculos(raiz: Path) -> dict[str, dict]:
    return {v["patente_canonica"]: v for v in base.leer(raiz / "catalogos_privados" / "vehiculos.json")["vehiculos"]}


def auditoria(raiz: Path) -> list[tuple]:
    ruta = raiz / "operacion" / "actual" / "acciones_operacionales.json"
    if not ruta.is_file():
        return []
    return [(a.get("accion"), a.get("confirmado_por"), a.get("resultado"), (a.get("parametros") or {}).get("patente"))
            for a in base.leer(ruta).get("auditoria", [])]


def alta_registrada(raiz: Path, patente: str, tipo: str, actor: str) -> bool:
    v = vehiculos(raiz).get(patente) or {}
    evid = v.get("evidencias") or [{}]
    return (v.get("tipo") == tipo and v.get("estado_calidad") == "CONFIRMADO" and v.get("estado_vigencia") == "ACTIVO"
            and v.get("confirmado_por") == actor and v.get("procedencia") == "CONFIRMACION_HUMANA" and len(evid) == 1
            and evid[0].get("tipo") == "CONFIRMACION_HUMANA" and evid[0].get("actor_proceso") == actor
            and str(evid[0].get("identificador_fuente", "")).startswith("ACCION_OPERACIONAL:"))


def entorno(empresa: str, sesion: str | None = None) -> dict:
    env = va.env_mbt() if empresa == "mbt" else va.env_empresa(va.ANDES_ID, va.ANDES)
    env["ATLAS_CLOUD_MOBILE_URL"] = vi.W.url
    if sesion:
        env["ATLAS_SESION"] = sesion
    return env


def motor(empresa: str, *args: str, sesion: str | None = None) -> subprocess.CompletedProcess:
    return va.correr([va.PY, "-B", *args], entorno(empresa, sesion))


def alta_cli(empresa: str, sesion: str, raiz: Path, patente: str, tipo: str, *extra: str) -> subprocess.CompletedProcess:
    return motor(empresa, str(va.MOTOR / "alta_vehiculo.py"), "--raiz-atlas", str(raiz), "--patente", patente, "--tipo", tipo,
                 "--actor", "JAVIER_DESKTOP", *extra, sesion=sesion)


def rechazado(r: subprocess.CompletedProcess) -> bool:
    texto = r.stdout + r.stderr
    return r.returncode != 0 and any(c in texto for c in ("RAIZ_DE_OTRA_EMPRESA", "ACCESO_ENTRE_EMPRESAS"))


def codigo(r: subprocess.CompletedProcess) -> str:
    texto = r.stdout + r.stderr
    return next((c for c in ("RAIZ_DE_OTRA_EMPRESA", "ACCESO_ENTRE_EMPRESAS") if c in texto), "") or texto[-300:]


def main() -> int:
    va.EVIDENCIA.mkdir(parents=True, exist_ok=True)
    antes_reales = vc.reales()
    vi.preparar()
    evidencia_desktop = va.EVIDENCIA / "validacion_alta_vehiculo_p0_empaquetado.json"
    try:
        sa = vi.fase_plataforma()
        s = vi.fase_arranque(sa)
        rc, r = vi.ua("andes", "crear", "--usuario", "andes.sup", "--nombre", "Supervisor Andes", "--rol", "supervisor",
                      sesion=s["aa"], clave=base.CLAVE["andes.sup"])
        registrar("preparacion", "el administrador de Andes crea un supervisor", rc == 0, r)
        r = va.correr([va.PY, "-B", "-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(TRABAJO),
                       "--preparar-raiz-trabajo", str(va.MBT)], entorno("mbt"))
        registrar("mundo", "MBT en P0 (raiz_publicada.json) con Andes coexistiendo: Atlas_empresas presente junto a la publicada",
                  r.returncode == 0 and (va.LOCAL / "Atlas" / "raiz_publicada.json").is_file()
                  and (va.DRIVE / "Atlas_empresas" / va.ANDES_ID).is_dir() and (TRABAJO / "catalogos_privados").is_dir()
                  and vehiculos(TRABAJO)["OBSV44"]["estado_calidad"] == "OBSERVADO", (r.stdout[-300:], r.stderr[-300:]))

        # 1. Sesiones y custodia.
        rc_m, r_m = vi.ua("mbt", "iniciar-sesion", "--usuario", "mbt.admin", clave=base.CLAVE["mbt.admin"])
        rc_a, r_a = vi.ua("andes", "iniciar-sesion", "--usuario", "andes.admin", clave=base.CLAVE["andes.admin"])
        rc_s, r_s = vi.ua("andes", "iniciar-sesion", "--usuario", "andes.sup", clave=base.CLAVE["andes.sup"])
        ses_m, ses_a, ses_s = r_m.get("sesion"), r_a.get("sesion"), r_s.get("sesion")
        registrar("sesion", "inicio de sesión de mbt.admin (MBT en P0), andes.admin y andes.sup",
                  rc_m == 0 and rc_a == 0 and rc_s == 0 and all((ses_m, ses_a, ses_s)), (r_m.get("codigo"), r_a.get("codigo"), r_s.get("codigo")))
        c_m0, c_a0 = base.custodia("mbt", va.MBT), base.custodia("andes", va.ANDES)
        registrar("custodia", "custodia de MBT en P0 y de Andes antes del alta: distintos 0",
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
        script = va.DESKTOP / "scripts" / "validacion_alta_vehiculo" / "validar_empaquetado.js"
        config_andes = va.LOCAL / "Atlas" / "empresas" / va.ANDES_ID / "desktop_operacion.json"
        config_andes_bytes = config_andes.read_bytes()
        with open(va.EVIDENCIA / "validacion_alta_vehiculo_p0_empaquetado.log", "w", encoding="utf-8") as salida:
            p = subprocess.run(["node", str(script)], env={**os.environ, "ALTA_CONFIG": json.dumps(cfg)},
                               stdout=salida, stderr=subprocess.STDOUT, timeout=2400, cwd=va.DESKTOP)
        config_andes.write_bytes(config_andes_bytes)  # la configuración de equipo de Andes, como la dejó su alta
        desk = json.loads(evidencia_desktop.read_text(encoding="utf-8")) if evidencia_desktop.exists() else {}
        for paso in desk.get("evidencia", []):
            registrar("desktop", paso["paso"], True, {k: v for k, v in paso.items() if k != "paso"})
        registrar("desktop", "recorrido completo del Desktop empaquetado (MBT P0, supervisor y administrador de Andes)",
                  p.returncode == 0 and desk.get("ok") is True, desk.get("error", "")[-1500:])

        # 3. Lo escrito: raíz de trabajo de MBT, publicación y Andes.
        trab, aud_m = vehiculos(TRABAJO), auditoria(TRABAJO)
        registrar("alta", "raíz de trabajo de MBT: BCDF12 tracto y GHJK56 camión rígido CONFIRMADOS y ACTIVOS por mbt:mbt.admin, "
                  "evidencia CONFIRMACION_HUMANA de la acción oficial; el resto del catálogo intacto",
                  all(alta_registrada(TRABAJO, pt, tp, "mbt:mbt.admin") for pt, tp in NUEVOS_MBT.items())
                  and {k: v for k, v in trab.items() if k not in NUEVOS_MBT} == vehiculos_antes_m,
                  {k: (v.get("tipo"), v.get("estado_calidad"), v.get("confirmado_por")) for k, v in trab.items()})
        registrar("auditoria", "auditoría de MBT: sólo VEHICULO_REGISTRAR BCDF12 y GHJK56, APLICADA, confirmada por mbt:mbt.admin",
                  sorted(aud_m) == sorted([("VEHICULO_REGISTRAR", "mbt:mbt.admin", "APLICADA", pt) for pt in NUEVOS_MBT]), aud_m)
        despues_pub, despues_trab = huellas(va.MBT), huellas(TRABAJO)
        registrar("publicacion", "la publicada de MBT recibió exactamente lo confirmado (idéntica a la de trabajo)",
                  all(despues_trab[k] != antes_trab[k] for k in OPERACIONALES) and despues_pub == despues_trab,
                  {"antes": antes_pub, "publicada": despues_pub, "trabajo": despues_trab})
        andes_v, aud_a = vehiculos(va.ANDES), auditoria(va.ANDES)
        registrar("aislamiento", "Andes: sólo ANDE77 rampla por andes-prueba:andes.admin; ninguna patente nueva de MBT en Andes ni de Andes en MBT",
                  alta_registrada(va.ANDES, "ANDE77", "CARRO", f"{va.ANDES_ID}:andes.admin")
                  and {k: v for k, v in andes_v.items() if k != "ANDE77"} == vehiculos_antes_a
                  and not set(NUEVOS_MBT) & set(andes_v) and "ANDE77" not in trab and "ANDE77" not in vehiculos(va.MBT)
                  and aud_a == [("VEHICULO_REGISTRAR", f"{va.ANDES_ID}:andes.admin", "APLICADA", "ANDE77")],
                  {"andes": sorted(andes_v), "auditoria": aud_a})

        # 4. Custodia y PULL.
        c_m1, c_a1 = base.custodia("mbt", va.MBT), base.custodia("andes", va.ANDES)
        registrar("custodia", "custodia tras las altas: MBT y Andes con distintos 0 y versión nueva",
                  c_m1.get("distintos") == 0 and c_a1.get("distintos") == 0
                  and (c_m1.get("version") or 0) > (c_m0.get("version") or 0) and (c_a1.get("version") or 0) > (c_a0.get("version") or 0),
                  {"mbt": c_m1, "andes": c_a1})
        pulls = {e: motor(e, str(va.MOTOR / "sincronizar_mobile_cloud.py"), "--raiz-atlas", str(raiz), "--sin-procesar",
                          "--base-url", vi.W.url, "--consumidor", consumidor)
                 for e, raiz, consumidor in (("mbt", va.MBT, "pc-casa-sintetico"), ("andes", va.ANDES, "pc-andes-sintetico"))}
        registrar("pull", "PULL de MBT (sobre la publicada, como la tarea de CASA) y de Andes tras las altas: código 0",
                  all(x.returncode == 0 for x in pulls.values()), {k: (x.returncode, (x.stdout + x.stderr)[-400:]) for k, x in pulls.items()})
        registrar("pull", "el PULL conserva los vehículos dados de alta en cada empresa",
                  all(alta_registrada(TRABAJO, pt, tp, "mbt:mbt.admin") for pt, tp in NUEVOS_MBT.items())
                  and alta_registrada(va.ANDES, "ANDE77", "CARRO", f"{va.ANDES_ID}:andes.admin"))

        # 5. Canal del Motor directo: control positivo y rechazos.
        propio = alta_cli("andes", ses_a, va.ANDES, "ANDF88", "tracto", "--solo-validar")
        sup = alta_cli("andes", ses_s, va.ANDES, "ANDF88", "tracto")
        registrar("permisos", "con su sesión, andes.admin revisa en su raíz (control); andes.sup es rechazado por la puerta del Motor",
                  propio.returncode == 0 and '"VALIDO_SIN_ESCRIBIR"' in propio.stdout and sup.returncode != 0
                  and "PERMISO_DENEGADO" in sup.stdout + sup.stderr,
                  {"admin": propio.stdout[-300:], "sup": (sup.returncode, (sup.stdout + sup.stderr)[-300:])})
        mbt_pub, mbt_trab, andes_raiz = va.inventario(va.MBT), va.inventario(TRABAJO), va.inventario(va.ANDES)
        cruces = {
            "andes.admin → MBT trabajo (alta)": alta_cli("andes", ses_a, TRABAJO, "ANDF88", "tracto"),
            "andes.admin → MBT publicada (alta)": alta_cli("andes", ses_a, va.MBT, "ANDF88", "tracto"),
            "andes.admin → MBT trabajo (revisión)": alta_cli("andes", ses_a, TRABAJO, "ANDF88", "tracto", "--solo-validar"),
            "mbt.admin → Andes (alta)": alta_cli("mbt", ses_m, va.ANDES, "MBTX99", "tracto"),
            "mbt.admin → Andes (revisión)": alta_cli("mbt", ses_m, va.ANDES, "MBTX99", "tracto", "--solo-validar"),
        }
        registrar("cruce", "acceso cruzado rechazado en ambos sentidos (raíz publicada y de trabajo; revisión y alta)",
                  all(rechazado(x) for x in cruces.values()), {k: (x.returncode, codigo(x)) for k, x in cruces.items()})
        registrar("cruce", "los intentos cruzados y los rechazos no cambiaron nada en ninguna raíz",
                  va.inventario(va.MBT) == mbt_pub and va.inventario(TRABAJO) == mbt_trab and va.inventario(va.ANDES) == andes_raiz)
        sobrantes = sorted(str(x.relative_to(va.MBT)) for x in va.MBT.rglob("*")
                           if x.is_file() and (x.name.startswith(".atlas_lock_") or x.suffix == ".tmp"))
        registrar("publicacion", "sin locks ni temporales en la raíz publicada", not sobrantes, sobrantes)
    finally:
        vi.W.cerrar()
    registrar("preservacion", "registros y Desktop REALES (G:, asar instalado) idénticos antes y después (sólo lectura)",
              vc.reales() == antes_reales, {k: (v or "")[:12] for k, v in antes_reales.items()})
    fallas = [x for x in vi.resultados if not x["ok"]]
    git = lambda d: subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    estado = lambda d: subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    (va.EVIDENCIA / "validacion_alta_vehiculo_p0.json").write_text(json.dumps({
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "motor": git(va.MOTOR), "motor_sin_commit": estado(va.MOTOR),
        "cloud": git(va.CLOUD), "desktop": git(va.DESKTOP), "desktop_sin_commit": estado(va.DESKTOP),
        "asar_candidato": vc.huella_archivo(base.EXE_DIR / "resources" / "app.asar"),
        "total": len(vi.resultados), "fallas": len(fallas), "resultados": vi.resultados}, indent=1, ensure_ascii=False, default=str),
        encoding="utf-8")
    print(f"\n{len(vi.resultados) - len(fallas)}/{len(vi.resultados)} OK")
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
