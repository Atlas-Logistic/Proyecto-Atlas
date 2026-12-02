"""P0: HTTP 503 transitorio al RENOVAR el lease a mitad de la corrección de
peso desde la tarjeta de revisión (caso real 488781), en Electron real. SOLO
PRUEBA. Worker 00812c6 local con inyección de 503 SERVICIO_NO_DISPONIBLE en
/api/motor/escritor/renovar tras dejar pasar la comprobación inicial de la
sesión; copia de la operación real; PULL real; diario abierto como 9145.

  python validar_renovar_503.py <cloud_dir> <salida_dir> <desktop_base> <commit> <copia_raiz> <reproducir|validar>
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

COMMIT, COPIA, MODO = sys.argv[4], Path(sys.argv[5]), sys.argv[6]
sys.argv = sys.argv[:4] + [str(Path(sys.argv[2]) / "_sin_paquetes")]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar as v  # noqa: E402
import validar_integral as vi  # noqa: E402
import validar_pull as vp  # noqa: E402
import mundo_mbt  # noqa: E402
from validar_lease import leer, popen  # noqa: E402

DATASET = v.DATASET
REGISTRO = "operacion/actual/acciones_operacionales.json"
LEDGER = "operacion/actual/decisiones_aplicadas.json"
GUIA = "488781"


def b1(pc, conversacion, texto):
    r = pc.cdp(f"window.atlasAPI.b1Atender({json.dumps(conversacion)}, {json.dumps(texto)}).then(r => JSON.stringify(r))")
    try:
        return json.loads(r.get("valor") or "{}") if not r.get("error") else {"error": r["error"]}
    except ValueError:
        return {"error": r.get("valor")}


def comando(worker, linea):
    worker.p.stdin.write(linea + "\n")
    worker.p.stdin.flush()
    return worker.p.stdout.readline().strip()


def filas_cloud(worker):
    return vi.filas(vp.descargar(worker, worker.vigentes()[DATASET]))


def registro(worker):
    return json.loads(vp.descargar(worker, worker.vigentes()[REGISTRO]))


def marcas(worker):
    return [t for t, p in registro(worker)["previews"].items()
            if p.get("publicacion_iniciada") or p.get("confirmacion_recuperable")]


def asientos(worker):
    ledger = json.loads(vp.descargar(worker, worker.vigentes()[LEDGER]))["aplicaciones"]
    return sum(1 for a in ledger if str(a.get("decision_id", "")).startswith("ACCION_OPERACIONAL:")
               and a.get("campo") == "peso_kg" and (a.get("documento") or {}).get("numero_guia") == GUIA)


def auditadas(worker):
    return [a["resultado"] for a in registro(worker)["auditoria"]
            if a.get("accion") == "DOCUMENTO_CORREGIR_CAMPO" and (a.get("parametros") or {}).get("numero_guia") == GUIA]


def texto(r):
    return json.dumps(r, ensure_ascii=False)[:600]


def main() -> int:
    if v.MUNDO.exists():
        vi.borrar(v.MUNDO)
    v.MUNDO.mkdir(parents=True)
    worker = v.Worker(usuarios=[vp.CHOFER])
    X = None
    try:
        origen = v.MUNDO / "origin.git"
        vi.git(v.MUNDO, "clone", "-q", "--bare", "--shared", str(v.MOTOR), str(origen))
        X = vi.Instalacion("x", worker, origen, COMMIT)
        shutil.copytree(Path(vi.RAPIDOCR).parents[1], X.local / "Atlas" / "runtime" / "rapidocr")
        X.env["ATLAS_IA_B1_OPERACIONAL"] = "0"
        X.env.pop("OPENROUTESERVICE_API_KEY", None)
        shutil.copytree(COPIA, X.D)
        codigo, r, salida = X.preparar()
        v.registrar("raíz de trabajo preparada desde la copia real", codigo == 0 and r and r["copiada"], r or salida)
        codigo, r, salida = X.py("-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(X.D), "--sembrar")
        v.registrar("custodia sembrada", codigo == 0 and r and r.get("sembrado"), r or salida)
        escritor = (X.local / "Atlas" / "escritor_operativo_id.txt").read_text(encoding="utf-8").strip()
        raiz_c = v.MUNDO / "pc-c" / "Trabajo" / "Atlas"
        shutil.copytree(X.L, raiz_c)
        env_c = {**v.entorno(worker, v.MUNDO / "pc-c" / "local"), "ATLAS_ESCRITOR_ID": escritor}
        worker.avanzar(60)
        c = popen(env_c, "escritura_larga", str(raiz_c), "900003")
        abierto = leer(c, "ABIERTO")
        v.matar(c)
        diario_9145 = (abierto or {}).get("diario")
        worker.avanzar(11 * 60)
        codigo, r, salida = X.pull()
        sha_9145 = worker.vigentes().get(diario_9145)
        v.registrar("diario abierto en revisión como 9145", bool(sha_9145) and codigo == 0)
        v.registrar("Desktop real abre", X.abrir_desktop())
        decisiones = json.loads(X.cdp("window.atlasAPI.cargarDecisionesPendientes().then(r => JSON.stringify(r))").get("valor") or "{}")
        cont = (decisiones.get("decisionesPendientes") or {}).get("contenido") or {}
        cont = json.loads(cont) if isinstance(cont, str) else cont
        tarjeta = next((d for d in (cont.get("decisiones") or []) if d.get("tipo") == "PESO_NO_DISPONIBLE"
                        and (d.get("documento") or {}).get("numero_guia") == GUIA), None)
        v.registrar("tarjeta real de peso de 488781", tarjeta is not None)
        conv = f"revision-{tarjeta['decision_id']}"
        en = lambda t: f"@revision:{tarjeta['decision_id']} {t}"  # noqa: E731
        worker.avanzar(60)
        previa = b1(X, conv, en("17510"))
        v.registrar("vista previa 17510", previa.get("estado") == "PREVIEW_PENDIENTE", texto(previa))
        # Deja pasar la comprobación inicial de la sesión; 503 en la siguiente renovación
        # (latido o escritura sin contenido nuevo), en mitad de la corrección.
        v.registrar("Worker responderá 503 a UNA renovación a mitad de la corrección",
                    comando(worker, "fallar_renovar 1 1") == "FALLAR OK")
        worker.avanzar(60)
        si = b1(X, conv, en("sí"))
        fallas = comando(worker, "fallas_renovar")
        v.registrar("hubo una renovación con 503 durante la corrección", fallas.startswith("RENOVAR 1 "), fallas)
        peso = next((f["peso_kg"] for f in filas_cloud(worker) if f["numero_guia"] == GUIA), None)
        completa = (si.get("estado") == "EJECUTADA" and peso == "17510" and not marcas(worker)
                    and asientos(worker) == 1 and auditadas(worker) == ["APLICADA"])
        if MODO == "reproducir":
            v.registrar("REPRODUCIDO: un 503 al renovar corta la corrección (sin completar)", not completa,
                        {"respuesta": texto(si), "peso": peso, "marcas": marcas(worker), "asientos": asientos(worker),
                         "auditoria": auditadas(worker)})
            return 0
        v.registrar("con reintento: la corrección aplica completa pese al 503 al renovar", completa,
                    {"respuesta": texto(si), "peso": peso, "marcas": marcas(worker)})
        vp.jpeg = lambda marcador: mundo_mbt.imagen_guia(marcador.split("-")[-1])
        vp.enviar_mobile(worker, "envio-900801")
        worker.avanzar(3 * 60)
        codigo, r, salida = X.pull()
        rec = (r or {}).get("recuperacion_turnos", {})
        v.registrar("PULL continúa (código 0, envío una vez)", codigo == 0
                    and [f["numero_transporte"] for f in filas_cloud(worker)].count("0000900801") == 1,
                    (r or {}).get("confirmados") if r else salida)
        v.registrar("diario como 9145 intacto y en revisión", worker.vigentes().get(diario_9145) == sha_9145
                    and [e["diario"] for e in rec.get("en_revision", [])] == [diario_9145], rec)
        abiertos = {k for k, s in worker.vigentes().items() if k.startswith(".atlas_custodia/diarios/") and s}
        v.registrar("sin diarios abandonados", abiertos == {diario_9145}, sorted(abiertos))
        dc = vi.drive_coherente(worker, X.D)
        v.registrar("Drive = estado confirmado", dc["ok"], dc)
    finally:
        if X is not None:
            X.cerrar_desktop()
        worker.cerrar()
        (v.SALIDA / f"validacion_renovar_503_{MODO}.json").write_text(
            json.dumps({"commit": COMMIT, "modo": MODO, "checks": v.CHECKS}, ensure_ascii=False, indent=2), encoding="utf-8")
    fallas = [c for c in v.CHECKS if not c["ok"]]
    print(f"{len(v.CHECKS) - len(fallas)}/{len(v.CHECKS)} checks aprobados", flush=True)
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
