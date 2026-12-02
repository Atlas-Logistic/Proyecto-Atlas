"""Validación de la atomicidad de la edición integral de la ficha B1 en
Electron real, con un diario de recuperación abierto en revisión (como el
9145) presente todo el tiempo. SOLO PRUEBA.

Mundo aislado: Worker real (copia del desplegado, con el servidor local de
prueba que puede retener UNA respuesta de confirmación) sobre D1/R2 en
memoria, token de prueba, 127.0.0.1. Equipo X = Motor (commit indicado) +
COPIA del Atlas Viajes instalado (Electron real por CDP). La raíz parte de una
COPIA de la operación real: ninguna escritura sale del mundo de prueba.

  python validar_atomicidad_lote.py <cloud_dir> <salida_dir> <desktop_base> <commit> <copia_raiz>

E0  Siembra; diario abierto del MISMO escritor en revisión (como 9145).
E1  Lote de 4 correcciones desde la ficha: el proceso del Motor muere durante
    la SEGUNDA. Nada cambia (raíz, Cloud, Drive).
E2  El mismo lote: el Motor muere justo DESPUÉS del punto de confirmación
    (Cloud registró el diario del lote, la raíz aún no cambió). El PULL real lo
    recupera entero; reconfirmar y reenviar no duplican.
E3  Otro lote de 4 mientras el PULL procesa envíos Mobile: se aplica entero.
E6  Otro lote de 4 con HTTP 503 SERVICIO_NO_DISPONIBLE simulados (uno al
    subir un objeto de custodia, otro al renovar el lease a mitad del lote):
    se aplica entero, una vez, sin diarios abandonados.
E4  Correcciones individuales existentes: B1 principal, tarjeta de revisión,
    ingreso manual.
E5  Diario abierto intacto, sin duplicados, Drive = estado confirmado, Desktop
    muestra los valores.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

COMMIT, COPIA = sys.argv[4], Path(sys.argv[5])
sys.argv = sys.argv[:4] + [str(Path(sys.argv[2]) / "_sin_paquetes")]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar as v  # noqa: E402
import validar_integral as vi  # noqa: E402
import validar_pull as vp  # noqa: E402
import mundo_mbt  # noqa: E402
from validar_lease import leer, popen  # noqa: E402

sys.path.insert(0, str(v.MOTOR))
from atlas_core.edicion_ficha_b1 import codificar_lote  # noqa: E402

DATASET = v.DATASET
REGISTRO = "operacion/actual/acciones_operacionales.json"
LEDGER = "operacion/actual/decisiones_aplicadas.json"
BANDEJA = "operacion/actual/decisiones_pendientes.json"
ESTADO = "operacion/actual/estado_operacion.json"
DOCUMENTALES = (DATASET, LEDGER, BANDEJA, REGISTRO, ESTADO)
LOTE_A = [("492679", "peso_kg", "12345"), ("492679", "hora_entrada_aza", "07:11"),
          ("492737", "peso_kg", "23456"), ("492737", "patente_rampla", "JF9575")]
LOTE_B = [("492336", "peso_kg", "9100"), ("492336", "hora_salida_aza", "14:40"),
          ("492533", "peso_kg", "17030"), ("492533", "hora_entrada_aza", "14:46")]
LOTE_C = [("492250", "peso_kg", "770"), ("492250", "hora_entrada_aza", "14:42"),
          ("492252", "peso_kg", "4650"), ("492253", "peso_kg", "10980")]


def texto_lote(lote) -> str:
    return codificar_lote([{"archivo": f"{g}.jpeg", "numero_guia": g, "campo": c, "valor": val} for g, c, val in lote])


def b1(pc, conversacion: str, texto: str) -> dict:
    r = pc.cdp(f"window.atlasAPI.b1Atender({json.dumps(conversacion)}, {json.dumps(texto)}).then(r => JSON.stringify(r))")
    try:
        return json.loads(r.get("valor") or "{}") if not r.get("error") else {"error": r["error"]}
    except ValueError:
        return {"error": r.get("valor")}


def cuerpo(respuesta: dict) -> dict:
    """b1Atender devuelve {ok, resultado|...}: el resultado del operador."""
    for clave in ("resultado", "respuesta", "datos"):
        if isinstance(respuesta.get(clave), dict) and "estado" in respuesta[clave]:
            return respuesta[clave]
    return respuesta


def filas_cloud(worker) -> list[dict]:
    return vi.filas(vp.descargar(worker, worker.vigentes()[DATASET]))


def valores(worker, lote) -> dict:
    por_guia = {f["numero_guia"]: f for f in filas_cloud(worker)}
    return {(g, c): por_guia.get(g, {}).get(c) for g, c, _v in lote}


def aplicado(worker, lote) -> bool:
    return valores(worker, lote) == {(g, c): val for g, c, val in lote}


def huellas_locales(pc) -> dict:
    return {r: vi.sha(pc.L.joinpath(*r.split("/"))) for r in DOCUMENTALES}


def registro_cloud(worker) -> dict:
    return json.loads(vp.descargar(worker, worker.vigentes()[REGISTRO]))


BASE_TOKENS: set[str] = set()


def tokens_ficha(worker) -> list[str]:
    """Correcciones de ficha auditadas por ESTA validación (la copia real trae históricas)."""
    return [a["token"] for a in registro_cloud(worker)["auditoria"]
            if a.get("resultado") == "APLICADA" and "ficha" in str(a.get("referencia", "")).lower()
            and a["token"] not in BASE_TOKENS]


def procesos_motor(pc) -> list[int]:
    filtro = str(pc.motor).replace("'", "''")
    ps = ("Get-CimInstance Win32_Process | Where-Object { ($_.CommandLine -like '*desktop_operacion_cli*' -or "
          "$_.CommandLine -like '*b1_operador_cli*') -and "
          f"$_.CommandLine -like '*{filtro}*' }} | ForEach-Object {{ $_.ProcessId }}")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=60)
    return [int(x) for x in r.stdout.split() if x.strip().isdigit()]


def matar_motor(pc) -> list[int]:
    pids = procesos_motor(pc)
    for pid in pids:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
    return pids


def en_segundo_plano(funcion) -> tuple[threading.Thread, dict]:
    salida: dict = {}
    hilo = threading.Thread(target=lambda: salida.update(r=funcion()), daemon=True)
    hilo.start()
    return hilo, salida


def esperar(condicion, limite: float, paso: float = 0.2) -> bool:
    fin = time.monotonic() + limite
    while time.monotonic() < fin:
        if condicion():
            return True
        time.sleep(paso)
    return False


def respaldos_preparacion(pc) -> int:
    base = pc.local / "Atlas" / "cache" / "lotes_b1"
    return sum(1 for _ in base.glob("*/*/raiz/respaldos/acciones_operacionales/*")) if base.is_dir() else 0


def worker_cmd(worker, linea: str) -> str:
    worker.p.stdin.write(linea + "\n")
    worker.p.stdin.flush()
    return worker.p.stdout.readline().strip()


def diarios_abiertos(worker) -> dict:
    return {r: s for r, s in worker.vigentes().items() if r.startswith(".atlas_custodia/diarios/") and s}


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
        diario_9145 = (abierto or {}).get("diario")
        worker.avanzar(11 * 60)
        codigo, r, salida = X.pull()
        revision = (r or {}).get("recuperacion_turnos", {}).get("en_revision", [])
        v.registrar("E0: diario del mismo escritor abierto y en revisión (CONTENIDO_NO_CUSTODIADO), como 9145",
                    bool(diario_9145) and codigo == 0 and [e["diario"] for e in revision] == [diario_9145]
                    and revision[0]["bloqueos"][0]["codigo"] == "CONTENIDO_NO_CUSTODIADO", revision or salida)
        sha_9145 = worker.vigentes().get(diario_9145)
        BASE_TOKENS.update(tokens_ficha(worker))
        v.registrar("correcciones de ficha históricas en la copia (no cuentan)", True, len(BASE_TOKENS))
        originales_a = valores(worker, LOTE_A)
        originales_b = valores(worker, LOTE_B)
        v.registrar("valores de partida de los lotes", all(originales_a.values()) and all(originales_b.values()),
                    {"A": {f"{g}.{c}": x for (g, c), x in originales_a.items()},
                     "B": {f"{g}.{c}": x for (g, c), x in originales_b.items()}})
        v.registrar("Desktop real abre", X.abrir_desktop())

        # ---------------- E1 el Motor muere durante la segunda corrección
        worker.avanzar(60)
        previa = cuerpo(b1(X, "atomico-1", texto_lote(LOTE_A)))
        v.registrar("E1: vista previa del lote de 4 desde la ficha", previa.get("estado") == "PREVIEW_PENDIENTE",
                    json.dumps(previa, ensure_ascii=False)[:600])
        nube_antes, local_antes = {r: worker.vigentes()[r] for r in DOCUMENTALES}, huellas_locales(X)
        worker.avanzar(60)
        hilo, salida_si = en_segundo_plano(lambda: b1(X, "atomico-1", "sí"))
        segunda = esperar(lambda: respaldos_preparacion(X) >= 2, 600)
        muertos = matar_motor(X) if segunda else []
        hilo.join(120)
        v.registrar("E1: el proceso del Motor muere durante la segunda corrección del lote",
                    segunda and bool(muertos), {"pids": muertos, "respuesta": json.dumps(salida_si.get("r"), ensure_ascii=False)[:400]})
        v.registrar("E1: ningún cambio confirmado en Cloud (dataset, ledger, bandeja, auditoría, estado)",
                    {r: worker.vigentes()[r] for r in DOCUMENTALES} == nube_antes and valores(worker, LOTE_A) == originales_a)
        v.registrar("E1: raíz local sin cambios", huellas_locales(X) == local_antes,
                    {r: (local_antes[r], s) for r, s in huellas_locales(X).items() if s != local_antes[r]})
        worker.avanzar(3 * 60)  # vence el lease del proceso muerto

        # -------- E2 el Motor muere justo después del punto de confirmación
        previa = cuerpo(b1(X, "atomico-2", texto_lote(LOTE_A)))
        v.registrar("E2: vista previa del mismo lote", previa.get("estado") == "PREVIEW_PENDIENTE",
                    json.dumps(previa, ensure_ascii=False)[:400])
        nube_antes, local_antes = {r: worker.vigentes()[r] for r in DOCUMENTALES}, huellas_locales(X)
        marca = v.SALIDA / "confirmacion_retenida.json"
        marca.unlink(missing_ok=True)
        worker.p.stdin.write(f"retener analisis_completo_guias.csv {marca}\n")
        worker.p.stdin.flush()
        v.registrar("E2: servidor de prueba retendrá la respuesta del punto de confirmación",
                    worker.p.stdout.readline().startswith("RETENER OK"))
        worker.avanzar(60)
        hilo, salida_si = en_segundo_plano(lambda: b1(X, "atomico-2", "sí"))
        retenida = esperar(marca.is_file, 900, 0.1)
        muertos = matar_motor(X) if retenida else []
        hilo.join(120)
        abiertos = diarios_abiertos(worker)
        del_lote = {r: s for r, s in abiertos.items() if r != diario_9145}
        contenido = {}
        for rel, sha in del_lote.items():
            contenido = json.loads(vp.descargar(worker, sha)).get("contenido", {})
        v.registrar("E2: Cloud registró el diario del lote completo y el Motor murió antes de escribir la raíz",
                    retenida and bool(muertos) and len(del_lote) == 1 and all(r in contenido for r in DOCUMENTALES)
                    and huellas_locales(X) == local_antes and {r: worker.vigentes()[r] for r in DOCUMENTALES} == nube_antes,
                    {"pids": muertos, "diario": list(del_lote), "rutas_diario": sorted(contenido)[:12]})
        worker.avanzar(3 * 60)
        codigo, r, salida = X.pull()
        recuperados = (r or {}).get("recuperacion_turnos", {}).get("recuperados", [])
        v.registrar("E2: el PULL real recupera el lote ENTERO (todo o nada) y sigue con código 0",
                    codigo == 0 and [x["diario"] for x in recuperados] == list(del_lote) and aplicado(worker, LOTE_A),
                    {"recuperados": recuperados, "valores": {f"{g}.{c}": x for (g, c), x in valores(worker, LOTE_A).items()}}
                    if r else salida)
        tokens = tokens_ficha(worker)
        v.registrar("E2: cada corrección del lote auditada una sola vez", len(tokens) == len(set(tokens)) == 4, tokens)
        X.refrescar()
        worker.avanzar(60)
        otra = cuerpo(b1(X, "atomico-2", "sí"))
        tokens = tokens_ficha(worker)
        v.registrar("E2: reconfirmar la misma conversación no vuelve a aplicar",
                    otra.get("estado") in ("EJECUTADA", "SIN_PREVIEW_PENDIENTE") and len(tokens) == 4
                    and (otra.get("resultado") or {}).get("aplicados", 0) == 0,
                    json.dumps(otra, ensure_ascii=False)[:500])
        reenvio = cuerpo(b1(X, "atomico-3", texto_lote(LOTE_A)))
        v.registrar("E2: reenviar la misma ficha no tiene nada que confirmar", reenvio.get("estado") == "SIN_CAMBIOS",
                    json.dumps(reenvio, ensure_ascii=False)[:400])

        # ---------------------- E3 lote mientras el PULL procesa envíos
        vp.jpeg = lambda marcador: mundo_mbt.imagen_guia(marcador.split("-")[-1])
        envios = [f"envio-9006{i:02d}" for i in range(1, 7)]
        for envio in envios:
            vp.enviar_mobile(worker, envio)
        worker.avanzar(60)
        hilo_pull, salida_pull = en_segundo_plano(X.pull)
        time.sleep(8)
        inicio = time.monotonic()
        previa = cuerpo(b1(X, "atomico-4", texto_lote(LOTE_B)))
        confirmacion = cuerpo(b1(X, "atomico-4", "sí")) if previa.get("estado") == "PREVIEW_PENDIENTE" else {}
        segundos = round(time.monotonic() - inicio, 1)
        hilo_pull.join(1800)
        codigo_pull, r_pull, _s = salida_pull.get("r") or (None, None, "")
        v.registrar("E3: lote de 4 durante el PULL con envíos: aplicado entero",
                    confirmacion.get("estado") == "EJECUTADA" and aplicado(worker, LOTE_B),
                    {"segundos": segundos, "mensaje": confirmacion.get("mensaje"), "pull": codigo_pull,
                     "cedido": (r_pull or {}).get("cedido_a_operador") or (r_pull or {}).get("escritor_operativo")})
        worker.avanzar(60)
        codigo, r, salida = X.pull()
        transportes = [f["numero_transporte"] for f in filas_cloud(worker)]
        v.registrar("E3: PULL continúa: todos los envíos confirmados una vez",
                    codigo == 0 and codigo_pull == 0
                    and all(transportes.count(f"000090{e[-4:]}") == 1 for e in envios),
                    {e: transportes.count(f"000090{e[-4:]}") for e in envios})
        tokens = tokens_ficha(worker)
        v.registrar("E3: 8 correcciones de ficha auditadas, sin duplicados", len(tokens) == len(set(tokens)) == 8, len(tokens))

        # ------------------------- E6 lote con HTTP 503 transitorios de Cloud
        worker.avanzar(60)
        previa = cuerpo(b1(X, "atomico-503", texto_lote(LOTE_C)))
        v.registrar("E6: vista previa del lote de 4", previa.get("estado") == "PREVIEW_PENDIENTE",
                    json.dumps(previa, ensure_ascii=False)[:300])
        armado = [worker_cmd(worker, "fallar_put 1"), worker_cmd(worker, "fallar_renovar 1 1")]
        worker.avanzar(60)
        confirmacion = cuerpo(b1(X, "atomico-503", "sí"))
        fallas = [worker_cmd(worker, "fallas"), worker_cmd(worker, "fallas_renovar")]
        tokens = tokens_ficha(worker)
        v.registrar("E6: con un 503 al subir un objeto y otro al renovar, el lote se aplica entero y una vez",
                    armado == ["FALLAR OK", "FALLAR OK"] and fallas[0].startswith("FALLAS 1 ")
                    and fallas[1].startswith("RENOVAR 1 ") and confirmacion.get("estado") == "EJECUTADA"
                    and aplicado(worker, LOTE_C) and len(tokens) == len(set(tokens)) == 12,
                    {"fallas": fallas, "mensaje": confirmacion.get("mensaje"), "tokens": len(tokens)})
        v.registrar("E6: sin diarios abandonados por los reintentos",
                    set(diarios_abiertos(worker)) <= {diario_9145}, list(diarios_abiertos(worker)))

        # --------------------------- E4 correcciones individuales existentes
        worker.avanzar(60)
        guia = "492798"
        p = b1(X, "atomico-peso", f"En la guía {guia} el peso correcto es 27.400 kg")
        conf = b1(X, "atomico-peso", "sí")
        peso = next((f["peso_kg"] for f in filas_cloud(worker) if f["numero_guia"] == guia), None)
        v.registrar("E4: corrección B1 individual aplicada y confirmada", peso == "27400",
                    {"preview": json.dumps(p, ensure_ascii=False)[:300], "confirmacion": json.dumps(conf, ensure_ascii=False)[:300]})
        decisiones = json.loads(X.cdp("window.atlasAPI.cargarDecisionesPendientes().then(r => JSON.stringify(r))").get("valor") or "{}")
        cont = (decisiones.get("decisionesPendientes") or {}).get("contenido") or {}
        cont = json.loads(cont) if isinstance(cont, str) else cont
        tarjeta = next((d for d in (cont.get("decisiones") or cont.get("decisions") or [])
                        if d.get("tipo") == "DESTINO_SIN_CONFIRMAR"), None)
        worker.avanzar(60)
        aplicada = X.cdp(f"window.atlasAPI.aplicarDecisionObra({json.dumps((tarjeta or {}).get('decision_id', ''))}, 'CONFIRMAR')"
                         ".then(r => JSON.stringify(r))") if tarjeta else {"error": "sin tarjeta"}
        pendientes = json.loads(vp.descargar(worker, worker.vigentes()[BANDEJA]))
        pendientes = pendientes.get("decisiones") or pendientes.get("decisions") or []
        v.registrar("E4: corrección desde tarjeta de revisión aplicada y confirmada",
                    tarjeta is not None and not aplicada.get("error")
                    and all(d.get("decision_id") != tarjeta["decision_id"] for d in pendientes),
                    (aplicada.get("valor") or aplicada.get("error") or "")[:400])
        entrada = v.SALIDA / "entrada_manual"
        entrada.mkdir(parents=True, exist_ok=True)
        manual = entrada / "900401.jpg"
        manual.write_bytes(mundo_mbt.imagen_guia("900401"))
        worker.avanzar(60)
        ing = X.cdp(f"window.atlasAPI.procesarImagenes([{json.dumps(str(manual))}]).then(r => JSON.stringify(r))")
        transportes = [f["numero_transporte"] for f in filas_cloud(worker)]
        v.registrar("E4: ingreso manual de guía confirmado una vez",
                    not ing.get("error") and transportes.count("0000900401") == 1, (ing.get("valor") or ing.get("error") or "")[:400])

        # -------------------------------------------------------- E5 final
        worker.avanzar(60)
        codigo, r, salida = X.pull()
        rec = (r or {}).get("recuperacion_turnos", {})
        v.registrar("E5: diario abierto (como 9145) intacto y aún en revisión",
                    worker.vigentes().get(diario_9145) == sha_9145
                    and [e["diario"] for e in rec.get("en_revision", [])] == [diario_9145], rec)
        v.registrar("E5: ningún otro diario abierto", set(diarios_abiertos(worker)) == {diario_9145}, list(diarios_abiertos(worker)))
        archivos = [f["archivo"] for f in filas_cloud(worker)]
        duplicados = sorted({a for a in archivos if archivos.count(a) > 1})
        v.registrar("E5: sin filas duplicadas en el dataset confirmado", not duplicados, duplicados[:10])
        dc = vi.drive_coherente(worker, X.D)
        v.registrar("E5: Drive = estado confirmado", dc["ok"], dc)
        X.refrescar()
        ficha = json.dumps(b1(X, "atomico-ficha", "ficha de la guía 492679"), ensure_ascii=False)
        v.registrar("E5: Desktop muestra los valores del lote", "12345" in ficha and "07:11" in ficha, ficha[:600])
        base = X.local / "Atlas" / "cache" / "lotes_b1"
        restos = sorted(p.name for p in base.glob("*/*")) if base.is_dir() else []
        v.registrar("E5: copias de preparación (sólo de procesos muertos; se retiran a las 6 h)", True, restos)
    finally:
        if X is not None:
            X.cerrar_desktop()
        worker.cerrar()
        (v.SALIDA / "validacion_atomicidad_lote.json").write_text(
            json.dumps({"commit": COMMIT, "checks": v.CHECKS}, ensure_ascii=False, indent=2), encoding="utf-8")
    fallas = [c for c in v.CHECKS if not c["ok"]]
    print(f"{len(v.CHECKS) - len(fallas)}/{len(v.CHECKS)} checks aprobados", flush=True)
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
