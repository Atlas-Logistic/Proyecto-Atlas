"""Alta de chofer desde Desktop en un equipo P0 (raíz publicada + raíz de trabajo), 09/12/2026.

Sólo lo que la validación integral (validar_alta_chofer_desktop.py, 44/44) no
cubrió: la redirección P0. Como en CASA, MBT tiene ``raiz_publicada.json``:
Desktop muestra y entrega la raíz PUBLICADA (Drive) y el Motor, al importar
``atlas_core``, opera sobre la raíz de TRABAJO local. Se comprueba que el
alta y la asignación de vehículos escriben en la de trabajo bajo el escritor
oficial y que la publicada recibe exactamente lo confirmado por Cloud.

    python scripts/validacion_multiempresa/validar_alta_chofer_p0.py <mundo> <checkout cloud> <checkout desktop> <carpeta del exe>

Mundo sintético (MBT ficticia), Worker real en proceso, Desktop empaquetado
por CDP (modo ``p0`` de validar_empaquetado.js). Nunca toca G:, el
LOCALAPPDATA real ni Cloudflare. Escribe <mundo>/../evidencia/validacion_alta_chofer_p0.json.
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
RUT = base.RUT_NUEVO_MBT
OPERACIONALES = ("catalogos_privados/choferes.json", "catalogos_privados/vehiculos.json",
                 "operacion/actual/acciones_operacionales.json")


def huellas(raiz: Path) -> dict[str, str | None]:
    return {r: vc.huella_archivo(raiz / r) for r in OPERACIONALES}


def main() -> int:
    va.EVIDENCIA.mkdir(parents=True, exist_ok=True)
    antes_reales = vc.reales()
    vi.preparar()
    evidencia_desktop = va.EVIDENCIA / "validacion_alta_chofer_p0_empaquetado.json"
    try:
        sa = vi.fase_plataforma()
        vi.fase_arranque(sa)
        # Como CASA: MBT sola (G:\Mi unidad\Atlas_empresas no existe). Con otra empresa junto a la raíz, la
        # puerta del Motor fija la guarda multiempresa sobre la raíz PUBLICADA antes de redirigir y rechaza la
        # de trabajo (RAIZ_DE_OTRA_EMPRESA, también en estado_confirmado --verificar): limitación previa del P0
        # multiempresa, fuera de este alcance. Andes (usada para crear la identidad del mundo) se aparta.
        (va.DRIVE / "Atlas_empresas").rename(va.MUNDO / "Atlas_empresas_apartada")
        registrar("p0", "MBT sola junto a su raíz publicada, como CASA (sin Atlas_empresas)", not (va.DRIVE / "Atlas_empresas").exists())
        # Equipo P0: raíz de trabajo local creada desde la publicada (procedimiento oficial de la migración).
        r = va.correr([va.PY, "-B", "-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(TRABAJO),
                       "--preparar-raiz-trabajo", str(va.MBT)], {**va.env_mbt(), "ATLAS_CLOUD_MOBILE_URL": vi.W.url})
        config = json.loads((va.LOCAL / "Atlas" / "raiz_publicada.json").read_text(encoding="utf-8")) \
            if (va.LOCAL / "Atlas" / "raiz_publicada.json").is_file() else {}
        registrar("p0", "raíz de trabajo preparada (copia de la publicada) y raiz_publicada.json en la carpeta local de MBT",
                  r.returncode == 0 and Path(config.get("raiz_trabajo", "")) == TRABAJO and Path(config.get("raiz_publicada", "")) == va.MBT,
                  (r.stdout[-300:], r.stderr[-300:]))
        registrar("p0", "registro de identidad idéntico en ambas raíces y exigencia activa",
                  vc.huella_archivo(va.MBT / "catalogos_privados" / "desktop_usuarios.json")
                  == vc.huella_archivo(TRABAJO / "catalogos_privados" / "desktop_usuarios.json"))
        c0 = base.custodia("mbt", va.MBT)
        registrar("p0", "custodia de partida: la raíz de trabajo coincide con Cloud (distintos 0)", c0.get("distintos") == 0, c0)
        antes_pub, antes_trab = huellas(va.MBT), huellas(TRABAJO)
        choferes_antes = base.leer(va.MBT / "catalogos_privados" / "choferes.json")

        cfg = {"exe": str(base.EXE_DIR / "Atlas Viajes.exe"), "mundo": str(va.MUNDO), "motor": str(va.MOTOR), "python": va.PY,
               "worker": vi.W.url, "cert": str(va.MUNDO / "tls" / "cert.pem"), "evidencia": str(evidencia_desktop),
               "cloud": {"mbt": va.CLOUD_MBT, "andes": va.ANDES_CLOUD}, "modo": "p0", "trabajo": str(TRABAJO),
               "tokens": {"mbt": va.TOKEN_MBT, "andes": json.loads(va.CREDENCIALES.read_text(encoding="utf-8"))[
                   f"ATLAS_CLOUD_MOTOR_TOKEN__{va.ANDES_ID.upper().replace('-', '_')}"]},
               "claves": {k: base.CLAVE[k] for k in ("mbt.admin", "andes.admin", "andes.sup")}}
        script = va.DESKTOP / "scripts" / "validacion_alta_chofer" / "validar_empaquetado.js"
        with open(va.EVIDENCIA / "validacion_alta_chofer_p0_empaquetado.log", "w", encoding="utf-8") as salida:
            p = subprocess.run(["node", str(script)], env={**os.environ, "ALTA_CONFIG": json.dumps(cfg)},
                               stdout=salida, stderr=subprocess.STDOUT, timeout=1800, cwd=va.DESKTOP)
        desk = json.loads(evidencia_desktop.read_text(encoding="utf-8")) if evidencia_desktop.exists() else {}
        for paso in desk.get("evidencia", []):
            registrar("desktop", paso["paso"], True, {k: v for k, v in paso.items() if k != "paso"})
        registrar("desktop", "recorrido P0 del Desktop empaquetado (vehículos, rechazos sin escribir, alta, ficha desde la publicada)",
                  p.returncode == 0 and desk.get("ok") is True, desk.get("error", "")[-1500:])

        # Escritura en la raíz de trabajo, bajo el escritor oficial y con la persona como actor.
        trab = base.leer(TRABAJO / "catalogos_privados" / "choferes.json")
        registrar("trabajo", "raíz de trabajo: choferes = los de antes + PEDRO NUEVO ROJAS",
                  trab == {**choferes_antes, RUT: {"nombre": "PEDRO NUEVO ROJAS", "activo": True}}, sorted(trab))
        asoc = base.asociaciones(TRABAJO)
        registrar("trabajo", "raíz de trabajo: TRAC11 y RAMP22 asociados por mbt:mbt.admin; INAC33 sin asociar",
                  asoc["TRAC11"] == [(RUT, "mbt:mbt.admin")] and asoc["RAMP22"] == [(RUT, "mbt:mbt.admin")] and asoc["INAC33"] == [], asoc)
        aud = base.auditoria_acciones(TRABAJO)
        registrar("trabajo", "raíz de trabajo: auditoría con dos CHOFER_ASIGNAR_VEHICULO confirmadas por mbt:mbt.admin",
                  sorted(aud) == sorted([("CHOFER_ASIGNAR_VEHICULO", "mbt:mbt.admin", ["TRAC11"]),
                                         ("CHOFER_ASIGNAR_VEHICULO", "mbt:mbt.admin", ["RAMP22"])]), aud)
        registrar("trabajo", "raíz de trabajo: ficha documental del chofer nuevo", RUT in base.fichas(TRABAJO), sorted(base.fichas(TRABAJO)))

        # La publicada recibió exactamente lo confirmado.
        despues_pub, despues_trab = huellas(va.MBT), huellas(TRABAJO)
        registrar("publicada", "los tres archivos operacionales cambiaron y la publicada es idéntica a la de trabajo",
                  all(despues_trab[k] != antes_trab[k] for k in OPERACIONALES) and despues_pub == despues_trab,
                  {"antes_publicada": antes_pub, "publicada": despues_pub, "trabajo": despues_trab})
        registrar("publicada", "la ficha documental llegó a la publicada (Desktop la lee de ahí)", RUT in base.fichas(va.MBT), sorted(base.fichas(va.MBT)))
        c1 = base.custodia("mbt", va.MBT)
        registrar("custodia", "custodia tras el alta: la raíz de trabajo coincide con Cloud (distintos 0)",
                  c1.get("distintos") == 0 and (c1.get("version") or 0) > (c0.get("version") or 0), {"antes": c0, "despues": c1})
        sobrantes = sorted(str(x.relative_to(va.MBT)) for x in va.MBT.rglob("*")
                           if x.is_file() and (x.name.startswith(".atlas_lock_") or x.suffix == ".tmp"))
        registrar("publicada", "sin locks ni temporales en la raíz publicada", not sobrantes, sobrantes)
    finally:
        vi.W.cerrar()
    registrar("preservacion", "registros y Desktop REALES (G:, asar instalado) idénticos antes y después (sólo lectura)",
              vc.reales() == antes_reales, {k: (v or "")[:12] for k, v in antes_reales.items()})
    fallas = [x for x in vi.resultados if not x["ok"]]
    git = lambda d: subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    estado = lambda d: subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    (va.EVIDENCIA / "validacion_alta_chofer_p0.json").write_text(json.dumps({
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "motor": git(va.MOTOR), "motor_sin_commit": estado(va.MOTOR),
        "cloud": git(va.CLOUD), "desktop": git(va.DESKTOP), "desktop_sin_commit": estado(va.DESKTOP),
        "asar_candidato": vc.huella_archivo(base.EXE_DIR / "resources" / "app.asar"),
        "total": len(vi.resultados), "fallas": len(fallas), "resultados": vi.resultados}, indent=1, ensure_ascii=False, default=str),
        encoding="utf-8")
    print(f"\n{len(vi.resultados) - len(fallas)}/{len(vi.resultados)} OK")
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
