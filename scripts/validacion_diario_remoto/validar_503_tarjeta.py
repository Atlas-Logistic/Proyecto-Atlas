"""P0 503: corrección de peso desde la tarjeta de revisión (caso real 488781,
tarjeta 8303ce43…) con HTTP 503 del Worker al subir objetos de custodia, en
Electron real. SOLO PRUEBA.

Mundo aislado: Worker 00812c6 local (servidor de prueba que puede responder
503 {"error":"SERVICIO_NO_DISPONIBLE"} a PUT de objetos, igual que el Worker
real), copia de la operación real, PULL real, diario abierto como el 9145.

  python validar_503_tarjeta.py <cloud_dir> <salida_dir> <desktop_base> <commit> <copia_raiz> <reproducir|validar>

reproducir  Un 503 aislado justo después del intento de reporte deja la
            publicación interrumpida; tras un PULL el «sí» no la completa.
validar     El mismo 503 aislado se reintenta: la tarjeta aplica completa.
            Un 503 persistente en otra corrección deja la marca; tras un PULL,
            el «sí» de la misma conversación la completa sin reaplicar.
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
TARJETA_GUIA = "488781"


def b1(pc, conversacion: str, texto: str) -> dict:
    r = pc.cdp(f"window.atlasAPI.b1Atender({json.dumps(conversacion)}, {json.dumps(texto)}).then(r => JSON.stringify(r))")
    try:
        return json.loads(r.get("valor") or "{}") if not r.get("error") else {"error": r["error"]}
    except ValueError:
        return {"error": r.get("valor")}


def comando(worker, linea: str) -> str:
    worker.p.stdin.write(linea + "\n")
    worker.p.stdin.flush()
    return worker.p.stdout.readline().strip()


def filas_cloud(worker) -> list[dict]:
    return vi.filas(vp.descargar(worker, worker.vigentes()[DATASET]))


def peso(worker, guia: str):
    return next((f["peso_kg"] for f in filas_cloud(worker) if f["numero_guia"] == guia), None)


def registro(worker) -> dict:
    return json.loads(vp.descargar(worker, worker.vigentes()[REGISTRO]))


def marcas(worker) -> list[str]:
    return [t for t, p in registro(worker)["previews"].items()
            if p.get("publicacion_iniciada") or p.get("confirmacion_recuperable")]


def asientos(worker, guia: str, campo: str = "peso_kg") -> int:
    ledger = json.loads(vp.descargar(worker, worker.vigentes()[LEDGER]))["aplicaciones"]
    return sum(1 for a in ledger if str(a.get("decision_id", "")).startswith("ACCION_OPERACIONAL:")
               and a.get("campo") == campo and (a.get("documento") or {}).get("numero_guia") == guia)


def auditadas(worker, guia: str) -> list[str]:
    return [a["resultado"] for a in registro(worker)["auditoria"]
            if a.get("accion") == "DOCUMENTO_CORREGIR_CAMPO" and (a.get("parametros") or {}).get("numero_guia") == guia
            and (a.get("parametros") or {}).get("campo", "").lower() == "peso_kg"]


def token_pendiente(worker, guia: str) -> str:
    return next(t for t, p in registro(worker)["previews"].items() if p.get("estado") == "PREVIEW"
                and (p.get("parametros") or {}).get("numero_guia") == guia
                and str((p.get("parametros") or {}).get("campo", "")).lower() == "peso_kg")


def fallar_auditoria(worker, token: str, veces: int) -> bool:
    """503 en la subida que lleva la auditoría de este token (como CASA 13:16Z:
    el único 503 del día cayó al escribir la auditoría)."""
    return comando(worker, f'fallar_put_si "token":\s"{token}",\s+"idempotency_key" {veces}') == "FALLAR OK"


def diarios_abiertos(worker) -> dict:
    return {r: s for r, s in worker.vigentes().items() if r.startswith(".atlas_custodia/diarios/") and s}


def texto(r) -> str:
    return json.dumps(r, ensure_ascii=False)[:500]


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
        v.registrar("diario abierto en revisión como 9145", bool(diario_9145) and bool(sha_9145) and codigo == 0)
        v.registrar("Desktop real abre", X.abrir_desktop())
        decisiones = json.loads(X.cdp("window.atlasAPI.cargarDecisionesPendientes().then(r => JSON.stringify(r))").get("valor") or "{}")
        cont = (decisiones.get("decisionesPendientes") or {}).get("contenido") or {}
        cont = json.loads(cont) if isinstance(cont, str) else cont
        tarjeta = next((d for d in (cont.get("decisiones") or []) if d.get("tipo") == "PESO_NO_DISPONIBLE"
                        and (d.get("documento") or {}).get("numero_guia") == TARJETA_GUIA), None)
        v.registrar("tarjeta real de peso de 488781 visible en Desktop", tarjeta is not None,
                    (tarjeta or {}).get("decision_id"))
        conv = f"revision-{tarjeta['decision_id']}"
        en = lambda t: f"@revision:{tarjeta['decision_id']} {t}"  # noqa: E731
        worker.avanzar(60)
        previa = b1(X, conv, en("17510"))
        v.registrar("tarjeta: vista previa del peso 17510", previa.get("estado") == "PREVIEW_PENDIENTE", texto(previa))

        # Un 503 aislado al subir la auditoría de la corrección (como CASA 13:16Z).
        v.registrar("Worker responderá UN 503 al subir la auditoría de la corrección",
                    fallar_auditoria(worker, token_pendiente(worker, TARJETA_GUIA), 1))
        worker.avanzar(60)
        si = b1(X, conv, en("sí"))
        fallas = comando(worker, "fallas")
        if MODO == "reproducir":
            v.registrar("REPRODUCIDO: con un solo 503 la confirmación falla y queda la publicación interrumpida",
                        fallas.startswith("FALLAS 1 ") and bool(marcas(worker)) and asientos(worker, TARJETA_GUIA) == 1
                        and auditadas(worker, TARJETA_GUIA) == [],
                        {"fallas": fallas, "respuesta": texto(si), "marcas": marcas(worker)})
            consulta = b1(X, "consulta-ficha", "ficha de la guía 492679")
            v.registrar("REPRODUCIDO: B1 detenido (PUBLICACION_INCOMPLETA)", "INCOMPLETA" in texto(consulta).upper(),
                        texto(consulta))
            worker.avanzar(3 * 60)
            vp.jpeg = lambda marcador: mundo_mbt.imagen_guia(marcador.split("-")[-1])
            vp.enviar_mobile(worker, "envio-900702")  # como en CASA: el PULL sigue procesando envíos
            codigo, r, salida = X.pull()
            v.registrar("REPRODUCIDO: el PULL siguió escribiendo después del corte",
                        codigo == 0 and [f["numero_transporte"] for f in filas_cloud(worker)].count("0000900702") == 1)
            worker.avanzar(60)
            otra = b1(X, conv, en("sí"))
            v.registrar("REPRODUCIDO: tras el PULL, el «sí» de la tarjeta no completa la publicación",
                        bool(marcas(worker)) and "no verificable" in texto(otra), texto(otra))
            return 0
        v.registrar("503 aislado absorbido por el reintento: la tarjeta aplica completa",
                    fallas.startswith("FALLAS 1") and si.get("estado") == "EJECUTADA" and peso(worker, TARJETA_GUIA) == "17510"
                    and not marcas(worker) and asientos(worker, TARJETA_GUIA) == 1
                    and auditadas(worker, TARJETA_GUIA) == ["APLICADA"],
                    {"fallas": fallas, "respuesta": texto(si)})

        # 503 persistente (más que los reintentos) en otra corrección: queda la marca.
        guia = "492679"
        conv2 = "b1-peso-503"
        worker.avanzar(60)
        previa = b1(X, conv2, f"En la guía {guia} el peso correcto es 12.450 kg")
        v.registrar("B1: vista previa de otra corrección de peso", previa.get("estado") == "PREVIEW_PENDIENTE", texto(previa))
        fallar_auditoria(worker, token_pendiente(worker, guia), 200)
        worker.avanzar(60)
        si = b1(X, conv2, "sí")
        comando(worker, "fallar_put 0")
        v.registrar("503 persistente: la corrección queda asentada con la publicación interrumpida (sin escribir sin respaldo)",
                    bool(marcas(worker)) and asientos(worker, guia) == 1 and auditadas(worker, guia) == [],
                    {"respuesta": texto(si), "marcas": marcas(worker)})
        worker.avanzar(3 * 60)
        vp.jpeg = lambda marcador: mundo_mbt.imagen_guia(marcador.split("-")[-1])
        vp.enviar_mobile(worker, "envio-900701")
        codigo, r, salida = X.pull()
        v.registrar("PULL continúa (código 0) y escribe después del corte", codigo == 0
                    and [f["numero_transporte"] for f in filas_cloud(worker)].count("0000900701") == 1,
                    (r or {}).get("confirmados") if r else salida)
        worker.avanzar(60)
        reintento = b1(X, conv2, "sí")
        v.registrar("el «sí» de la misma conversación completa la publicación sin reaplicar",
                    reintento.get("estado") == "EJECUTADA" and not marcas(worker) and asientos(worker, guia) == 1
                    and auditadas(worker, guia) == ["APLICADA"] and peso(worker, guia) == "12450", texto(reintento))
        otra = b1(X, conv2, "sí")
        v.registrar("reconfirmar no duplica", asientos(worker, guia) == 1 and auditadas(worker, guia) == ["APLICADA"], texto(otra))
        X.refrescar()
        consulta = b1(X, "consulta-ficha", f"ficha de la guía {guia}")
        completo = json.dumps(consulta, ensure_ascii=False)
        v.registrar("B1 vuelve a consultar (sin bloqueo) y muestra el valor",
                    consulta.get("estado") == "FICHA" and ("12450" in completo or "12.450" in completo), texto(consulta))
        worker.avanzar(60)
        codigo, r, salida = X.pull()
        rec = (r or {}).get("recuperacion_turnos", {})
        v.registrar("diario como 9145 intacto y en revisión", worker.vigentes().get(diario_9145) == sha_9145
                    and [e["diario"] for e in rec.get("en_revision", [])] == [diario_9145], rec)
        v.registrar("sin diarios abandonados por los reintentos", set(diarios_abiertos(worker)) == {diario_9145},
                    list(diarios_abiertos(worker)))
        archivos = [f["archivo"] for f in filas_cloud(worker)]
        v.registrar("sin filas duplicadas", len(archivos) == len(set(archivos)))
        dc = vi.drive_coherente(worker, X.D)
        v.registrar("Drive = estado confirmado", dc["ok"], dc)
    finally:
        if X is not None:
            X.cerrar_desktop()
        worker.cerrar()
        (v.SALIDA / f"validacion_503_{MODO}.json").write_text(
            json.dumps({"commit": COMMIT, "modo": MODO, "checks": v.CHECKS}, ensure_ascii=False, indent=2), encoding="utf-8")
    fallas = [c for c in v.CHECKS if not c["ok"]]
    print(f"{len(v.CHECKS) - len(fallas)}/{len(v.CHECKS)} checks aprobados", flush=True)
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
