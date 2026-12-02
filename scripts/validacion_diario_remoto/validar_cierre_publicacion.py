"""Validación del cierre auditado de una publicación interrumpida (caso real
d236fae0, guía 492737) con un diario de recuperación abierto en revisión
(como el 9145) presente a la vez. SOLO PRUEBA.

Mundo aislado: Worker real (commit desplegado) sobre D1/R2 en memoria,
token de prueba, 127.0.0.1. Equipo X = Motor (commit indicado) + COPIA del
Atlas Viajes instalado (Electron real por CDP). La raíz publicada parte de
una COPIA de la operación real (operación/actual, catálogos, reporte vigente
y respaldo del token): ninguna escritura sale del mundo de prueba.

  python validar_cierre_publicacion.py <cloud_dir> <salida_dir> <desktop_base> <commit> <copia_raiz> <token>

E0  Siembra; un turno del MISMO escritor escribe sin custodiar y muere: su
    diario queda abierto y en revisión (CONTENIDO_NO_CUSTODIADO).
E1  Con la publicación interrumpida, B1 (consulta) está detenido.
E2  Cierre por el canal Desktop (desktop_operacion_cli): previa y cierre con
    confirmación humana; sólo cambia el registro de acciones.
E3  Desde la ventana real: consulta B1, corrección B1 principal, corrección
    desde tarjeta de revisión e ingreso manual. PULL con envíos Mobile.
E4  Diario abierto intacto, sin duplicados, Drive = estado confirmado.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

COMMIT, COPIA, TOKEN_CIERRE = sys.argv[4], Path(sys.argv[5]), sys.argv[6]
sys.argv = sys.argv[:4] + [str(Path(sys.argv[2]) / "_sin_paquetes")]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar as v  # noqa: E402
import validar_integral as vi  # noqa: E402
import validar_pull as vp  # noqa: E402
import mundo_mbt  # noqa: E402
from validar_lease import leer, popen  # noqa: E402

DATASET = v.DATASET
REGISTRO = "operacion/actual/acciones_operacionales.json"
DOCUMENTALES = (DATASET, "operacion/actual/decisiones_aplicadas.json", "operacion/actual/decisiones_pendientes.json")


def canal_desktop(pc: vi.Instalacion, argumentos: list[str]) -> dict:
    """Como Desktop: desktop_operacion_cli.py con la solicitud por stdin."""
    env = {**pc.env, "ATLAS_DATA_DIR": str(pc.D), "ATLAS_CATALOGOS_DIR": str(pc.D / "catalogos_privados"),
           "PYTHONIOENCODING": "utf-8"}
    env.pop("PYTHONPATH", None)
    solicitud = {"accion": "script", "raiz": str(pc.D), "argumentos": argumentos}
    r = subprocess.run([str(vi.VENV / "Scripts" / "python.exe"), "-I", "-X", "utf8", "-B", "-u",
                        str(pc.motor / "desktop_operacion_cli.py")], cwd=pc.motor, env=env, input=json.dumps(solicitud),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    try:
        salida = json.loads(r.stdout.strip().splitlines()[-1])
        return json.loads(salida["salida"].strip().splitlines()[-1])
    except (ValueError, IndexError, KeyError):
        return {"error": (r.stdout + r.stderr)[-1500:], "codigo_proceso": r.returncode}


def registro_cloud(worker) -> dict:
    return json.loads(vp.descargar(worker, worker.vigentes()[REGISTRO]))


def filas_cloud(worker) -> list[dict]:
    return vi.filas(vp.descargar(worker, worker.vigentes()[DATASET]))


def b1(pc, conversacion: str, texto: str) -> dict:
    r = pc.cdp(f"window.atlasAPI.b1Atender({json.dumps(conversacion)}, {json.dumps(texto)}).then(r => JSON.stringify(r))")
    try:
        return json.loads(r.get("valor") or "{}") if not r.get("error") else {"error": r["error"]}
    except ValueError:
        return {"error": r.get("valor")}


def main() -> int:
    if v.MUNDO.exists():
        vi.borrar(v.MUNDO)
    v.MUNDO.mkdir(parents=True)
    worker = v.Worker(usuarios=[vp.CHOFER])
    X = None
    try:
        assert worker.url.startswith("https://127.0.0.1:")
        origen = v.MUNDO / "origin.git"
        vi.git(v.MUNDO, "clone", "-q", "--bare", "--shared", str(v.MOTOR), str(origen))
        X = vi.Instalacion("x", worker, origen, COMMIT)
        shutil.copytree(Path(vi.RAPIDOCR).parents[1], X.local / "Atlas" / "runtime" / "rapidocr")
        # Datos copiados: ningún proveedor externo (IA de B1, geocodificador).
        X.env["ATLAS_IA_B1_OPERACIONAL"] = "0"
        X.env.pop("OPENROUTESERVICE_API_KEY", None)
        shutil.copytree(COPIA, X.D)
        codigo, r, salida = X.preparar()
        v.registrar("raíz de trabajo preparada desde la copia real", codigo == 0 and r and r["copiada"], r or salida)
        codigo, r, salida = X.py("-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(X.D), "--sembrar")
        v.registrar("custodia sembrada", codigo == 0 and r and r.get("sembrado"), r or salida)

        # ------------------------- E0 diario abierto del MISMO escritor
        escritor = (X.local / "Atlas" / "escritor_operativo_id.txt").read_text(encoding="utf-8").strip()
        raiz_c = v.MUNDO / "pc-c" / "Trabajo" / "Atlas"
        shutil.copytree(X.L, raiz_c)
        env_c = {**v.entorno(worker, v.MUNDO / "pc-c" / "local"), "ATLAS_ESCRITOR_ID": escritor}
        worker.avanzar(60)
        c = popen(env_c, "escritura_larga", str(raiz_c), "900003")
        abierto = leer(c, "ABIERTO")
        v.matar(c)
        diario = (abierto or {}).get("diario")
        worker.avanzar(11 * 60)
        codigo, r, salida = X.pull()
        rec = (r or {}).get("recuperacion_turnos", {})
        revision = rec.get("en_revision", [])
        v.registrar("E0: diario del mismo escritor abierto y en revisión (CONTENIDO_NO_CUSTODIADO), como 9145",
                    diario and diario.startswith(f".atlas_custodia/diarios/{escritor}/") and codigo == 0
                    and [e["diario"] for e in revision] == [diario]
                    and revision[0]["bloqueos"][0]["codigo"] == "CONTENIDO_NO_CUSTODIADO", rec or salida)
        sha_diario = worker.vigentes().get(diario)
        registro = registro_cloud(worker)
        v.registrar("E0: la publicación interrumpida real está en el estado confirmado",
                    (registro["previews"].get(TOKEN_CIERRE) or {}).get("publicacion_iniciada") is not None)

        # -------------------------------------- E1 B1 detenido por la marca
        v.registrar("Desktop real abre", X.abrir_desktop())
        consulta = b1(X, "cierre-consulta-1", "ficha de la guía 492737")
        v.registrar("E1: con la publicación interrumpida, la consulta B1 (ficha) se detiene",
                    "PUBLICACION_INCOMPLETA" in json.dumps(consulta, ensure_ascii=False), consulta)
        operador = b1(X, "cierre-obra-1", "La obra de la guía 492737 es PRODALAM SA CORONEL")
        v.registrar("E1: la corrección B1 de 492737 se detiene igual que en CASA (causa reproducida)",
                    "publicación documental incompleta" in json.dumps(operador, ensure_ascii=False), operador)

        # ------------------------------------- E2 cierre por el canal Desktop
        antes = {r: worker.vigentes()[r] for r in DOCUMENTALES}
        worker.avanzar(60)
        previa = canal_desktop(X, ["acciones_operacionales_cli.py", "--raiz-atlas", str(X.D), "cerrar-publicacion",
                                   "--token", TOKEN_CIERRE])
        v.registrar("E2: previa del cierre verifica el efecto completo", previa.get("estado") == "CIERRE_VERIFICABLE",
                    previa)
        sin_confirmar = canal_desktop(X, ["acciones_operacionales_cli.py", "--raiz-atlas", str(X.D), "cerrar-publicacion",
                                          "--token", TOKEN_CIERRE, "--aplicar"])
        v.registrar("E2: sin confirmación humana no se cierra",
                    TOKEN_CIERRE in registro_cloud(worker)["previews"], sin_confirmar)
        worker.avanzar(60)
        cierre = canal_desktop(X, ["acciones_operacionales_cli.py", "--raiz-atlas", str(X.D), "cerrar-publicacion",
                                   "--token", TOKEN_CIERRE, "--confirmado-por", "JAVIER", "--aplicar",
                                   "--motivo", "efecto confirmado por la decisión REGISTRAR de Javier (01/12 15:17)"])
        registro = registro_cloud(worker)
        cierres = [x for x in registro.get("cierres_publicacion", []) if x.get("token") == TOKEN_CIERRE]
        v.registrar("E2: cierre confirmado en Cloud, sin reaplicar ni auditar la acción original",
                    cierre.get("estado") == "CERRADA_SIN_REAPLICAR" and len(cierres) == 1
                    and cierres[0]["accion_original_aplicada"] is False and TOKEN_CIERRE not in registro["previews"]
                    and not any(a.get("token") == TOKEN_CIERRE for a in registro["auditoria"]), cierre)
        v.registrar("E2: dataset, ledger y bandeja confirmados sin cambios por el cierre",
                    {r: worker.vigentes()[r] for r in DOCUMENTALES} == antes)

        # ------------------------------------------ E3 operación desde Desktop
        X.refrescar()
        consulta = b1(X, "cierre-consulta-2", "ficha de la guía 492737")
        texto = json.dumps(consulta, ensure_ascii=False)
        v.registrar("E3: consulta B1 (ficha 492737) responde con la obra confirmada",
                    consulta.get("ok") is not False and "INCOMPLETA" not in texto and "PRODALAM SA CORONEL" in texto, texto[:800])
        operador = b1(X, "cierre-obra-2", "La obra de la guía 492737 es PRODALAM SA CORONEL")
        texto = json.dumps(operador, ensure_ascii=False)
        v.registrar("E3: la corrección B1 de la obra de 492737 ya no se detiene (sin cambios: ya vigente)",
                    operador.get("ok") is not False and "incompleta" not in texto.lower(), texto[:800])
        worker.avanzar(60)
        guia = "492679"
        p = b1(X, "cierre-peso", f"En la guía {guia} el peso correcto es 12.450 kg")
        conf = b1(X, "cierre-peso", "sí")
        peso = next((f["peso_kg"] for f in filas_cloud(worker) if f["numero_guia"] == guia), None)
        v.registrar("E3: corrección B1 principal aplicada y confirmada en Cloud",
                    peso == "12450" and conf.get("ok") is not False,
                    {"preview": json.dumps(p, ensure_ascii=False)[:500], "confirmacion": json.dumps(conf, ensure_ascii=False)[:500], "peso": peso})
        auditoria = registro_cloud(worker)["auditoria"]
        tokens = [a.get("token") for a in auditoria]
        v.registrar("E3: auditoría sin duplicados", len(tokens) == len(set(tokens)), len(tokens))
        decisiones = json.loads(X.cdp("window.atlasAPI.cargarDecisionesPendientes().then(r => JSON.stringify(r))").get("valor") or "{}")
        contenido = (decisiones.get("decisionesPendientes") or {}).get("contenido") or {}
        contenido = json.loads(contenido) if isinstance(contenido, str) else contenido
        lista = contenido.get("decisiones") or contenido.get("decisions") or []
        tarjeta = next((d for d in lista if d.get("tipo") == "DESTINO_SIN_CONFIRMAR"), None)
        worker.avanzar(60)
        aplicada = X.cdp(f"window.atlasAPI.aplicarDecisionObra({json.dumps((tarjeta or {}).get('decision_id', ''))}, 'CONFIRMAR')"
                         ".then(r => JSON.stringify(r))") if tarjeta else {"error": "sin tarjeta"}
        pendientes = json.loads(vp.descargar(worker, worker.vigentes()["operacion/actual/decisiones_pendientes.json"]))
        pendientes = pendientes.get("decisiones") or pendientes.get("decisions") or []
        v.registrar("E3: corrección desde tarjeta de revisión aplicada y confirmada",
                    tarjeta is not None and not aplicada.get("error")
                    and all(d.get("decision_id") != tarjeta["decision_id"] for d in pendientes),
                    {"tarjeta": (tarjeta or {}).get("decision_id"), "respuesta": (aplicada.get("valor") or aplicada.get("error") or "")[:600]})
        entrada = v.SALIDA / "entrada_manual"
        entrada.mkdir(parents=True, exist_ok=True)
        manual = entrada / "900401.jpg"
        manual.write_bytes(mundo_mbt.imagen_guia("900401"))
        worker.avanzar(60)
        ing = X.cdp(f"window.atlasAPI.procesarImagenes([{json.dumps(str(manual))}]).then(r => JSON.stringify(r))")
        transportes = [f["numero_transporte"] for f in filas_cloud(worker)]
        v.registrar("E3: ingreso manual de guía confirmado una vez",
                    not ing.get("error") and transportes.count("0000900401") == 1,
                    (ing.get("valor") or ing.get("error") or "")[:600])
        vp.jpeg = lambda marcador: mundo_mbt.imagen_guia(marcador.split("-")[-1])
        for envio in ("envio-900501", "envio-900502"):
            vp.enviar_mobile(worker, envio)
        worker.avanzar(60)
        codigo, r, salida = X.pull()
        transportes = [f["numero_transporte"] for f in filas_cloud(worker)]
        v.registrar("E3: PULL con envíos Mobile continúa (código 0, confirmados una vez)",
                    codigo == 0 and sorted((r or {}).get("confirmados") or []) == ["envio-900501", "envio-900502"]
                    and transportes.count("0000900501") == 1 and transportes.count("0000900502") == 1,
                    (r or {}).get("confirmados") if r else salida)

        # -------------------------------------------------------- E4 final
        rec = (r or {}).get("recuperacion_turnos", {})
        v.registrar("E4: diario abierto intacto y aún en revisión (no se adopta ni se anula)",
                    worker.vigentes().get(diario) == sha_diario and [e["diario"] for e in rec.get("en_revision", [])] == [diario],
                    rec)
        archivos = [f["archivo"] for f in filas_cloud(worker)]
        duplicados = sorted({a for a in archivos if archivos.count(a) > 1})
        v.registrar("E4: sin filas duplicadas en el dataset confirmado", not duplicados, duplicados[:10])
        dc = vi.drive_coherente(worker, X.D)
        v.registrar("E4: Drive = estado confirmado", dc["ok"], dc)
    finally:
        if X is not None:
            X.cerrar_desktop()
        worker.cerrar()
        (v.SALIDA / "validacion_cierre_publicacion.json").write_text(
            json.dumps({"commit": COMMIT, "checks": v.CHECKS}, ensure_ascii=False, indent=2), encoding="utf-8")
    fallas = [c for c in v.CHECKS if not c["ok"]]
    print(f"{len(v.CHECKS) - len(fallas)}/{len(v.CHECKS)} checks aprobados", flush=True)
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
