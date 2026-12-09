"""Validación del ALTA AUTÓNOMA DE CHOFERES desde Atlas Desktop (09/12/2026).

El administrador de una empresa incorpora un chofer nuevo íntegramente desde
Catálogos › Choferes: nombre y RUT, tracto y rampla existentes, alta por el
mecanismo oficial del Motor (``alta_chofer_mobile.py --solo-chofer`` con
``--tracto``/``--rampla``, que aplica CHOFER_ASIGNAR_VEHICULO en el mismo turno)
y, en la ficha que se abre, la cuenta Mobile con la sección existente.

Reutiliza el mundo sintético de validar_cuentas_mobile_desktop.py (MBT ficticia
+ Transportes Andes ficticia, exigencia de identidad activada, Worker REAL en
proceso sobre D1/R2 locales, TLS local) y siembra vehículos confirmados en
cada empresa ANTES de su custodia. Maneja el Desktop EMPAQUETADO por CDP
(``<desktop>/scripts/validacion_alta_chofer/validar_empaquetado.js``).

    python scripts/validacion_multiempresa/validar_alta_chofer_desktop.py <mundo> <checkout cloud> <checkout desktop> <carpeta del exe>

Nunca toca G:, el LOCALAPPDATA real, Cloudflare ni MBT real (sólo calcula
huellas de lectura de los registros reales). Escribe
<mundo>/../evidencia/validacion_alta_chofer_desktop.json; sale 1 si algo falla.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# Este import extrae <carpeta del exe> de sys.argv[4] y deja el Worker con secreto administrativo y sin cuentas MBT.
import validar_cuentas_mobile_desktop as vc  # noqa: E402
import validar_alta as va  # noqa: E402
import validar_identidad as vi  # noqa: E402

EXE_DIR = vc.EXE_DIR

registrar = vi.registrar
CLAVE = vc.CLAVE
RUT_NUEVO_MBT = "151234569"   # Pedro Nuevo Rojas: alta en MBT ficticia y, el mismo RUT, en Andes
VEHICULOS = {
    "mbt": {"TRAC11": "TRACTO", "RAMP22": "CARRO", "INAC33": "TRACTO"},
    va.ANDES_ID: {"ANDT55": "TRACTO", "ANDR66": "CARRO"},
}
INACTIVOS = {"INAC33"}


def catalogo_vehiculos(empresa: str) -> dict:
    """Catálogo V1 construido por el propio Motor (migrar_v0_a_v1) en un proceso aislado (raíz temporal vacía)."""
    import tempfile
    with tempfile.TemporaryDirectory(dir=va.MUNDO) as vacio:
        codigo = ("import json,sys\n"
                  "from datetime import datetime,timezone\n"
                  "from atlas_core.catalogo_vehiculos import migrar_v0_a_v1\n"
                  "v=json.loads(sys.stdin.read())\n"
                  "print(json.dumps(migrar_v0_a_v1({p:{'tipo':t,'alias':[]} for p,t in v.items()},"
                  "fecha=datetime(2026,12,1,tzinfo=timezone.utc))))")
        env = {**va.base_env(), "PYTHONPATH": str(va.MOTOR), "ATLAS_DATA_DIR": vacio, "LOCALAPPDATA": vacio, "ATLAS_EXCLUSION_RAICES": ""}
        r = va.correr([va.PY, "-B", "-c", codigo], env, entrada=json.dumps(VEHICULOS[empresa]))
        if r.returncode != 0:
            raise RuntimeError("no se pudo construir el catálogo de vehículos: " + r.stderr[-600:])
        catalogo = json.loads(r.stdout.strip().splitlines()[-1])
    for v in catalogo["vehiculos"]:
        if v["patente_canonica"] in INACTIVOS:
            v["estado_vigencia"] = "INACTIVO"
    return catalogo


_preparar_original = va.preparar


def preparar_con_vehiculos() -> None:
    """El mundo de siempre + vehículos confirmados de cada empresa, antes de su custodia y de su alta."""
    _preparar_original()
    (va.MBT / "catalogos_privados" / "vehiculos.json").write_text(json.dumps(catalogo_vehiculos("mbt"), indent=1), encoding="utf-8")
    (va.MUNDO / "iniciales_andes" / "vehiculos.json").write_text(json.dumps(catalogo_vehiculos(va.ANDES_ID), indent=1), encoding="utf-8")


va.preparar = preparar_con_vehiculos


def leer(ruta: Path) -> dict:
    return json.loads(ruta.read_text(encoding="utf-8"))


def asociaciones(raiz: Path) -> dict[str, list[tuple[str, str]]]:
    """Evidencias de confirmación humana por patente (lectura directa del JSON: sin importar el Motor aquí)."""
    catalogo = leer(raiz / "catalogos_privados" / "vehiculos.json")
    return {v["patente_canonica"]: [((e.get("campos_observados") or {}).get("rut_chofer_asociado", ""), e.get("actor_proceso"))
                                    for e in v.get("evidencias", []) if e.get("tipo") == "CONFIRMACION_HUMANA"]
            for v in catalogo["vehiculos"]}


def fichas(raiz: Path) -> set[str]:
    """Referencias de catálogo con ficha documental en el almacén de la empresa."""
    refs: set[str] = set()
    for almacen in (raiz / "fichas_digitales").glob("*/fichas_documentales.json"):
        refs.update(r for f in leer(almacen).get("choferes", []) for r in f.get("referencias_catalogo", []))
    return refs


def auditoria_acciones(raiz: Path) -> list[tuple]:
    ruta = raiz / "operacion" / "actual" / "acciones_operacionales.json"
    if not ruta.is_file():
        return []
    patentes = {p for empresa in VEHICULOS.values() for p in empresa}
    return [(a.get("accion"), a.get("confirmado_por"), sorted(p for p in patentes if p in json.dumps(a)))
            for a in leer(ruta).get("auditoria", [])]


def custodia(empresa: str, raiz: Path) -> dict:
    env = (va.env_mbt() if empresa == "mbt" else va.env_empresa(va.ANDES_ID, raiz))
    r = va.correr([va.PY, "-B", "-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(raiz), "--verificar"],
                  {**env, "ATLAS_CLOUD_MOBILE_URL": vi.W.url})
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return {"error": r.stderr[-400:]}


def main() -> int:
    va.EVIDENCIA.mkdir(parents=True, exist_ok=True)
    antes_reales = vc.reales()
    vi.preparar()
    evidencia_desktop = va.EVIDENCIA / "validacion_alta_chofer_empaquetado.json"
    try:
        sa = vi.fase_plataforma()
        s = vi.fase_arranque(sa)
        rc, r = vi.ua("andes", "crear", "--usuario", "andes.sup", "--nombre", "Supervisor Andes", "--rol", "supervisor",
                      sesion=s["aa"], clave=CLAVE["andes.sup"])
        registrar("preparacion", "el administrador de Andes crea un supervisor", rc == 0, r)
        registrar("preparacion", "vehículos confirmados sembrados antes de la custodia en ambas empresas",
                  set(asociaciones(va.MBT)) == set(VEHICULOS["mbt"]) and set(asociaciones(va.ANDES)) == set(VEHICULOS[va.ANDES_ID]),
                  {"mbt": sorted(asociaciones(va.MBT)), "andes": sorted(asociaciones(va.ANDES))})
        antes = {e: {"choferes": leer(raiz / "catalogos_privados" / "choferes.json"),
                     "usuarios_mobile": leer(raiz / "catalogos_privados" / "usuarios_mobile.json")}
                 for e, raiz in (("mbt", va.MBT), ("andes", va.ANDES))}
        tokens = {"mbt": va.TOKEN_MBT, "andes": json.loads(va.CREDENCIALES.read_text(encoding="utf-8"))[
            f"ATLAS_CLOUD_MOTOR_TOKEN__{va.ANDES_ID.upper().replace('-', '_')}"]}
        config = {"exe": str(EXE_DIR / "Atlas Viajes.exe"), "mundo": str(va.MUNDO), "motor": str(va.MOTOR), "python": va.PY,
                  "worker": vi.W.url, "cert": str(va.MUNDO / "tls" / "cert.pem"), "evidencia": str(evidencia_desktop),
                  "cloud": {"mbt": va.CLOUD_MBT, "andes": va.ANDES_CLOUD}, "tokens": tokens,
                  "claves": {k: CLAVE[k] for k in ("mbt.admin", "andes.admin", "andes.sup")}}
        script = va.DESKTOP / "scripts" / "validacion_alta_chofer" / "validar_empaquetado.js"
        log = va.EVIDENCIA / "validacion_alta_chofer_empaquetado.log"
        with open(log, "w", encoding="utf-8") as salida:
            p = subprocess.run(["node", str(script)], env={**os.environ, "ALTA_CONFIG": json.dumps(config)},
                               stdout=salida, stderr=subprocess.STDOUT, timeout=2400, cwd=va.DESKTOP)
        desk = json.loads(evidencia_desktop.read_text(encoding="utf-8")) if evidencia_desktop.exists() else {}
        for paso in desk.get("evidencia", []):
            registrar("desktop", paso["paso"], True, {k: v for k, v in paso.items() if k != "paso"})
        registrar("desktop", "recorrido completo del Desktop empaquetado (alta, vehículos, ficha, cuenta Mobile, permisos, aislamiento)",
                  p.returncode == 0 and desk.get("ok") is True, desk.get("error", "")[-1500:])

        # Catálogos: sólo el chofer nuevo, con su ficha; nada más cambia; nada cruzado.
        mbt_ch, andes_ch = leer(va.MBT / "catalogos_privados" / "choferes.json"), leer(va.ANDES / "catalogos_privados" / "choferes.json")
        registrar("catalogo", "MBT ficticia: choferes = los de antes + PEDRO NUEVO ROJAS activo (un solo registro nuevo)",
                  mbt_ch == {**antes["mbt"]["choferes"], RUT_NUEVO_MBT: {"nombre": "PEDRO NUEVO ROJAS", "activo": True}}, sorted(mbt_ch))
        registrar("catalogo", "Andes: choferes = los de antes + el mismo RUT dado de alta por su administrador (identidad por empresa)",
                  andes_ch == {**antes["andes"]["choferes"], RUT_NUEVO_MBT: {"nombre": "PEDRO NUEVO ROJAS", "activo": True}}, sorted(andes_ch))
        registrar("catalogo", "ninguna credencial Mobile local nueva (usuarios_mobile.json intacto en ambas empresas: D1 es la autoridad)",
                  leer(va.MBT / "catalogos_privados" / "usuarios_mobile.json") == antes["mbt"]["usuarios_mobile"]
                  and leer(va.ANDES / "catalogos_privados" / "usuarios_mobile.json") == antes["andes"]["usuarios_mobile"])
        registrar("catalogo", "ficha documental del chofer nuevo creada por el canal oficial en cada empresa",
                  RUT_NUEVO_MBT in fichas(va.MBT) and RUT_NUEVO_MBT in fichas(va.ANDES),
                  {"mbt": sorted(fichas(va.MBT)), "andes": sorted(fichas(va.ANDES))})

        # Vehículos: la acción oficial, con la persona como actor, sólo con vehículos de la empresa.
        am, aa = asociaciones(va.MBT), asociaciones(va.ANDES)
        registrar("vehiculos", "MBT: TRAC11 y RAMP22 asociados al chofer nuevo por mbt:mbt.admin; INAC33 sin asociar",
                  am["TRAC11"] == [(RUT_NUEVO_MBT, "mbt:mbt.admin")] and am["RAMP22"] == [(RUT_NUEVO_MBT, "mbt:mbt.admin")]
                  and am["INAC33"] == [], am)
        registrar("vehiculos", "Andes: ANDT55 asociado por andes-prueba:andes.admin; ANDR66 sin asociar (alta sólo con tracto)",
                  aa["ANDT55"] == [(RUT_NUEVO_MBT, f"{va.ANDES_ID}:andes.admin")] and aa["ANDR66"] == [], aa)
        aud_m, aud_a = auditoria_acciones(va.MBT), auditoria_acciones(va.ANDES)
        registrar("auditoria", "registro de acciones de MBT: dos CHOFER_ASIGNAR_VEHICULO confirmadas por mbt:mbt.admin",
                  sorted(aud_m) == sorted([("CHOFER_ASIGNAR_VEHICULO", "mbt:mbt.admin", ["TRAC11"]),
                                           ("CHOFER_ASIGNAR_VEHICULO", "mbt:mbt.admin", ["RAMP22"])]), aud_m)
        registrar("auditoria", "registro de acciones de Andes: una asignación de su administrador; nada de MBT",
                  aud_a == [("CHOFER_ASIGNAR_VEHICULO", f"{va.ANDES_ID}:andes.admin", ["ANDT55"])], aud_a)

        # Custodia: lo escrito quedó confirmado en Cloud (sin diferencias locales).
        for empresa, raiz in (("mbt", va.MBT), ("andes", va.ANDES)):
            c = custodia(empresa, raiz)
            registrar("custodia", f"{empresa}: custodia confirmada tras el alta (distintos 0)", c.get("distintos") == 0, c)

        # D1: la cuenta Mobile creada desde la ficha, en su empresa, con auditoría.
        mobile = {(u["empresa_id"], u["nombre_usuario"]): u for u in vi.W.tabla("mobile_usuarios_cloud")}
        registrar("d1", "cuenta Mobile pedro.nuevo creada en MBT para el chofer nuevo; Andes conserva sólo las suyas",
                  (va.CLOUD_MBT, "pedro.nuevo") in mobile and mobile[(va.CLOUD_MBT, "pedro.nuevo")]["chofer_id"] == RUT_NUEVO_MBT
                  and sorted(k for k in mobile if k[0] == va.ANDES_CLOUD) == [(va.ANDES_CLOUD, "andes.ana"), (va.ANDES_CLOUD, "andes.luis")],
                  sorted(mobile))
        auditoria = sorted((a["empresa_id"], a["actor"], a["accion"], a["nombre_usuario"]) for a in vi.W.tabla("admin_auditoria_mobile"))
        registrar("d1", "auditoría D1: CREAR pedro.nuevo por mbt.admin en MBT; ninguna otra acción",
                  auditoria == [(va.CLOUD_MBT, "mbt.admin", "CREAR", "pedro.nuevo")], auditoria)
        registrar("secretos", "ninguna contraseña de administrador ni de chofer en el mundo",
                  not any(va.buscar(va.MUNDO, x, (va.MUNDO / "evidencia",)) for x in
                          (CLAVE["andes.admin"], CLAVE["mbt.admin"], CLAVE["andes.sup"], "clave-pedro-nuevo-1")))
    finally:
        vi.W.cerrar()
    registrar("preservacion", "registros y Desktop REALES (propietario, MBT en G:, asar instalado) idénticos antes y después (sólo lectura)",
              vc.reales() == antes_reales, {k: (v or "")[:12] for k, v in antes_reales.items()})
    fallas = [r for r in vi.resultados if not r["ok"]]
    git = lambda d: subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    estado = lambda d: subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    (va.EVIDENCIA / "validacion_alta_chofer_desktop.json").write_text(json.dumps({
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "motor": git(va.MOTOR), "motor_sin_commit": estado(va.MOTOR),
        "cloud": git(va.CLOUD), "desktop": git(va.DESKTOP), "desktop_sin_commit": estado(va.DESKTOP),
        "asar_candidato": vc.huella_archivo(EXE_DIR / "resources" / "app.asar"),
        "total": len(vi.resultados), "fallas": len(fallas), "resultados": vi.resultados}, indent=1, ensure_ascii=False, default=str),
        encoding="utf-8")
    print(f"\n{len(vi.resultados) - len(fallas)}/{len(vi.resultados)} OK")
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
