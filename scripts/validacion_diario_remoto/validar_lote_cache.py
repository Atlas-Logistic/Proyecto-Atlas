"""P0 10/12/2026: confirmaciones de ficha B1 rechazadas por la caché de
geocodificación (493307 OFICINA; viaje 0000375705, guías 493358/493359,
CASA). Validación integral en Electron real. SOLO PRUEBA.

Mundo aislado: Worker real (copia del desplegado) sobre D1/R2 en memoria,
token de prueba, 127.0.0.1. Equipo X = Motor (commit indicado) + COPIA del
Atlas Viajes instalado (Desktop empaquetado, por CDP). La raíz parte de una
COPIA de la operación real de CASA (con su caché de geocodificación).
Única salida a Internet: la geocodificación ORS del Motor (como en
producción; sin ella no hay respuesta que memorizar y el defecto no se
manifiesta). Ninguna escritura sale del mundo de prueba.

  python validar_lote_cache.py <cloud_dir> <salida_dir> <desktop_base> <commit> <copia_raiz>

L1  Lote real de CASA (materiales + direcciones de 493358 y 493359) desde la
    ficha MIENTRAS el PULL real procesa envíos Mobile (que también
    geocodifican): aplicado entero, una vez, tiempo por etapa.
L2  Lote de 493307 (destino ya conocido en la caché + material).
L3  Conflicto operacional real (dataset cambiado por un escritor sin turno
    durante la preparación): bloqueado, nada aplicado, caché intacta.
L4  Final: caché = unión (nada perdido) y custodiada igual a la local, Drive
    = estado confirmado, sin duplicados ni diarios abiertos, Desktop muestra
    los valores.
"""
from __future__ import annotations

import csv
import io
import json
import os
import shutil
import sys
import time
from pathlib import Path

COMMIT, COPIA = sys.argv[4], Path(sys.argv[5])
CLAVE_ORS = os.environ.get("OPENROUTESERVICE_API_KEY", "")
sys.argv = sys.argv[:4] + [str(Path(sys.argv[2]) / "_sin_paquetes")]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar as v  # noqa: E402
import validar_integral as vi  # noqa: E402
import validar_pull as vp  # noqa: E402
import mundo_mbt  # noqa: E402
import threading  # noqa: E402

sys.path.insert(0, str(v.MOTOR))
from atlas_core.edicion_ficha_b1 import codificar_lote  # noqa: E402

DATASET = v.DATASET
REGISTRO = "operacion/actual/acciones_operacionales.json"
LEDGER = "operacion/actual/decisiones_aplicadas.json"
CACHE = "cache/geocodificacion/geocodificacion_cache.json"
DOCUMENTALES = (DATASET, LEDGER, "operacion/actual/decisiones_pendientes.json", REGISTRO,
                "operacion/actual/estado_operacion.json", CACHE)
M307 = "mobile/01dd4274-c266-4dde-a868-8ce286ee6306/original.jpg"
LOTE_CASA = [("493358.jpeg", "493358", "descripcion_material", "B HORMIGON 8MM 6M A630-420H (N)"),
             ("493359.jpeg", "493359", "descripcion_material", "B HORMIGON 12MM 6M A630-420H (N)"),
             ("493358.jpeg", "493358", "direccion_entrega", "CAMINO A MELIPILLA 1O800"),
             ("493358.jpeg", "493358", "localidad_entrega", "MAIPU"),
             ("493359.jpeg", "493359", "direccion_entrega", "CAMINO A MELIPILLA 1O800"),
             ("493359.jpeg", "493359", "localidad_entrega", "MAIPU")]
LOTE_493307 = [(M307, "493307", "direccion_entrega", "CAMINO A MELIPILLA 10800"),
               (M307, "493307", "localidad_entrega", "MAIPU"),
               (M307, "493307", "peso_kg", "25410")]
LOTE_CONFLICTO = [("493358.jpeg", "493358", "peso_kg", "11111"),
                  ("493359.jpeg", "493359", "direccion_entrega", "CAMINO A MELIPILLA 10800"),
                  ("493359.jpeg", "493359", "localidad_entrega", "MAIPU")]
REFERENCIA = "Edición integral de la ficha B1"


def b1(pc, conversacion: str, texto_: str) -> dict:
    """Como Desktop: window.atlasAPI.b1Atender por CDP (mismo auxiliar que validar_atomicidad_lote)."""
    r = pc.cdp(f"window.atlasAPI.b1Atender({json.dumps(conversacion)}, {json.dumps(texto_)}).then(r => JSON.stringify(r))")
    try:
        return json.loads(r.get("valor") or "{}") if not r.get("error") else {"error": r["error"]}
    except ValueError:
        return {"error": r.get("valor")}


def cuerpo(respuesta: dict) -> dict:
    for clave in ("resultado", "respuesta", "datos"):
        if isinstance(respuesta.get(clave), dict) and "estado" in respuesta[clave]:
            return respuesta[clave]
    return respuesta


def en_segundo_plano(funcion):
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
    return bool(condicion())


def texto(lote) -> str:
    return codificar_lote([{"archivo": a, "numero_guia": g, "campo": c, "valor": val} for a, g, c, val in lote])


def nube_json(worker, rel):
    return json.loads(vp.descargar(worker, worker.vigentes()[rel]))


def filas_cloud(worker) -> dict:
    return {f["numero_guia"]: f for f in vi.filas(vp.descargar(worker, worker.vigentes()[DATASET]))}


def tokens_ficha(worker) -> list[str]:
    return [a.get("token") for a in nube_json(worker, REGISTRO).get("auditoria", [])
            if a.get("resultado") == "APLICADA" and REFERENCIA.lower() in str(a.get("referencia", "")).lower()]


def destinos_cloud(worker) -> dict:
    salida = {}
    for a in nube_json(worker, LEDGER).get("aplicaciones", []):
        if a.get("tipo") == "DESTINO_OPERACIONAL_DOCUMENTO" and a.get("confirmado_por"):
            salida[str((a.get("documento") or {}).get("numero_guia"))] = a.get("destino_operacional")
    return salida


def claves_cache(datos: bytes | None) -> set[str]:
    try:
        return set(json.loads((datos or b"{}").decode("utf-8")).get("consultas", {}))
    except ValueError:
        return set()


def cache_local(pc) -> bytes | None:
    ruta = pc.L.joinpath(*CACHE.split("/"))
    return ruta.read_bytes() if ruta.is_file() else None


def resumen(r: dict) -> dict:
    res = r.get("resultado") or {}
    return {"estado": r.get("estado"), "mensaje": str(r.get("mensaje"))[:300], "aplicados": res.get("aplicados"),
            "tiempos_s": res.get("tiempos_s"), "fusion": (res.get("publicacion") or {}).get("derivados_fusionados")}


def confirmar(X, conv, lote) -> tuple[dict, dict, float]:
    inicio = time.monotonic()
    previa = cuerpo(b1(X, conv, texto(lote)))
    t_previa = time.monotonic() - inicio
    inicio = time.monotonic()
    conf = cuerpo(b1(X, conv, "sí")) if previa.get("estado") == "PREVIEW_PENDIENTE" else {}
    return previa, conf, {"vista_previa_s": round(t_previa, 1), "confirmar_s": round(time.monotonic() - inicio, 1)}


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
        # Disco de CASA al límite: la base Desktop se MUEVE al mundo (y vuelve al final), no se copia.
        copiar = vi.shutil.copytree
        vi.shutil.copytree = lambda s, d, *a, **k: (shutil.move(str(s), str(d)) if Path(s) == vi.DESKTOP_BASE
                                                    else copiar(s, d, *a, **k))
        try:
            X = vi.Instalacion("x", worker, origen, COMMIT)
        finally:
            vi.shutil.copytree = copiar
        shutil.copytree(Path(vi.RAPIDOCR).parents[1], X.local / "Atlas" / "runtime" / "rapidocr")
        X.env["ATLAS_IA_B1_OPERACIONAL"] = "0"
        X.env["OPENROUTESERVICE_API_KEY"] = CLAVE_ORS
        shutil.copytree(COPIA, X.D)
        codigo, r, salida = X.preparar()
        v.registrar("raíz de trabajo preparada desde la copia real de CASA", codigo == 0 and r and r["copiada"], r or salida)
        codigo, r, salida = X.py("-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(X.D), "--sembrar")
        v.registrar("custodia sembrada", codigo == 0 and r and r.get("sembrado"), r or salida)
        v.registrar("geocodificación ORS disponible para el Motor (como producción)", bool(CLAVE_ORS))
        cache_inicial = claves_cache(cache_local(X))
        # Nota: la siembra del mundo no custodia cache/* (en CASA sí está custodiada); se informa.
        v.registrar("la raíz trae la caché real de geocodificación", len(cache_inicial) > 100,
                    {"claves": len(cache_inicial), "custodiada_en_la_siembra": CACHE in worker.vigentes()})
        fuera_inicial = set(vi.drive_coherente(worker, X.D).get("fuera_de_la_marca") or [])
        base_tokens = set(tokens_ficha(worker))
        antes = filas_cloud(worker)
        v.registrar("valores de partida (materiales vacíos en 493358/493359)",
                    not antes["493358"]["descripcion_material"] and not antes["493359"]["descripcion_material"],
                    {g: antes[g]["descripcion_material"] for g in ("493358", "493359", "493307")})
        v.registrar("Desktop empaquetado abre conectado al Motor del commit", X.abrir_desktop(), COMMIT)

        # ----------------- L1 lote real de CASA durante el PULL con envíos
        vp.jpeg = lambda marcador: mundo_mbt.imagen_guia(marcador.split("-")[-1])
        envios = [f"envio-9007{i:02d}" for i in range(1, 7)]
        for envio in envios:
            vp.enviar_mobile(worker, envio)
        worker.avanzar(60)
        hilo_pull, salida_pull = en_segundo_plano(X.pull)
        time.sleep(8)
        previa, conf, t = confirmar(X, "p0-cache-casa", LOTE_CASA)
        hilo_pull.join(1800)
        codigo_pull, r_pull, s_pull = salida_pull.get("r") or (None, None, "")
        despues = filas_cloud(worker)
        destinos = destinos_cloud(worker)
        v.registrar("L1: vista previa del lote real (2 materiales + 2 destinos)",
                    previa.get("estado") == "PREVIEW_PENDIENTE", json.dumps(previa, ensure_ascii=False)[:500])
        v.registrar("L1: confirmado ENTERO durante el PULL (antes: «cambiaron... geocodificacion_cache.json»)",
                    conf.get("estado") == "EJECUTADA" and (conf.get("resultado") or {}).get("aplicados") == 4,
                    {**resumen(conf), **t})
        v.registrar("L1: materiales confirmados en Cloud",
                    despues["493358"]["descripcion_material"] == LOTE_CASA[0][3]
                    and despues["493359"]["descripcion_material"] == LOTE_CASA[1][3],
                    {g: despues[g]["descripcion_material"] for g in ("493358", "493359")})
        v.registrar("L1: destinos confirmados en Cloud",
                    all(destinos.get(g) == {"direccion": "CAMINO A MELIPILLA 1O800", "comuna": "MAIPU"}
                        for g in ("493358", "493359")), {g: destinos.get(g) for g in ("493358", "493359")})
        tokens = [x for x in tokens_ficha(worker) if x not in base_tokens]
        v.registrar("L1: 4 correcciones auditadas una sola vez", len(tokens) == len(set(tokens)) == 4, tokens)
        v.registrar("L1: tiempo real de confirmación desglosado por etapa",
                    bool((conf.get("resultado") or {}).get("tiempos_s")), {**t, **((conf.get("resultado") or {}).get("tiempos_s") or {})})
        worker.avanzar(60)
        codigo, r, salida = X.pull()
        transportes = [f["numero_transporte"] for f in vi.filas(vp.descargar(worker, worker.vigentes()[DATASET]))]
        v.registrar("L1: el PULL sigue: código 0 y cada envío confirmado una vez",
                    codigo == 0 and codigo_pull == 0 and all(transportes.count(f"000090{e[-4:]}") == 1 for e in envios),
                    {"pull_concurrente": codigo_pull, "cedido": (r_pull or {}).get("cedido_a_operador"),
                     "envios": {e: transportes.count(f"000090{e[-4:]}") for e in envios}, "salida": s_pull[-300:] if codigo_pull else ""})
        claves = claves_cache(cache_local(X))
        nueva = {k for k in claves if "1O800" in k}
        v.registrar("L1: caché = la previa + lo geocodificado por el lote y por el PULL (nada perdido)",
                    cache_inicial <= claves and bool(nueva), {"antes": len(cache_inicial), "despues": len(claves),
                                                             "nuevas": sorted(claves - cache_inicial)[:8]})

        # ----------------------------- L2 493307 (destino conocido + peso)
        worker.avanzar(60)
        previa, conf, t = confirmar(X, "p0-cache-493307", LOTE_493307)
        f307 = filas_cloud(worker)["493307"]
        v.registrar("L2: lote de 493307 (guía Mobile) confirmado entero",
                    conf.get("estado") == "EJECUTADA" and (conf.get("resultado") or {}).get("aplicados") == 2
                    and f307["peso_kg"] == "25410"
                    and destinos_cloud(worker).get("493307") == {"direccion": "CAMINO A MELIPILLA 10800", "comuna": "MAIPU"},
                    {**resumen(conf), **t, "previa": previa.get("estado")})

        # --------------------- L3 conflicto operacional real: bloqueado
        worker.avanzar(60)
        previa = cuerpo(b1(X, "p0-cache-conflicto", texto(LOTE_CONFLICTO)))
        nube_antes = {r: worker.vigentes().get(r) for r in DOCUMENTALES}
        registro_antes = {k: val for k, val in nube_json(worker, REGISTRO).items() if k != "previews"}
        dataset_local = X.L.joinpath(*DATASET.split("/"))
        original = dataset_local.read_bytes()
        lotes = X.local / "Atlas" / "cache" / "lotes_b1"
        hilo, salida_si = en_segundo_plano(lambda: b1(X, "p0-cache-conflicto", "sí"))
        preparando = esperar(lambda: any(lotes.glob("*/*/raiz/operacion/actual")), 600, 0.05)
        if preparando:
            # Un escritor SIN turno edita otra guía (válido como CSV) durante la preparación.
            filas = list(csv.DictReader(io.StringIO(original.decode("utf-8-sig"), newline=""), delimiter=";"))
            campos = list(filas[0])
            otra = next(f for f in filas if f["numero_guia"] not in ("493358", "493359", "493307"))
            otra["peso_kg"] = str(otra.get("peso_kg") or "") + "1"
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=campos, delimiter=";", lineterminator="\r\n")
            w.writeheader()
            w.writerows(filas)
            dataset_local.write_bytes(buf.getvalue().encode("utf-8-sig"))
        hilo.join(900)
        conf = cuerpo(salida_si.get("r") or {})
        nube_despues = {r: worker.vigentes().get(r) for r in DOCUMENTALES}
        v.registrar("L3: cambio operacional ajeno durante la preparación -> lote BLOQUEADO",
                    preparando and conf.get("estado") == "FALLIDA"
                    and "cambiaron mientras se preparaba" in str(conf.get("mensaje")) and DATASET in str(conf.get("mensaje")),
                    {**resumen(conf), "previa": previa.get("estado")})
        registro_despues = {k: val for k, val in nube_json(worker, REGISTRO).items() if k != "previews"}
        previas = {t: p.get("estado") for t, p in nube_json(worker, REGISTRO).get("previews", {}).items()
                   if p.get("referencia") == REFERENCIA and p.get("estado") == "PREVIEW"
                   and (p.get("entidad") or {}).get("numero_guia") in ("493358", "493359")}
        v.registrar("L3: nada aplicado en Cloud (dataset, ledger, bandeja, estado, caché; registro salvo vistas previas)",
                    all(nube_despues[r] == nube_antes[r] for r in DOCUMENTALES if r != REGISTRO)
                    and registro_despues == registro_antes,
                    {"cambiados": [r for r in DOCUMENTALES if nube_antes[r] != nube_despues[r]],
                     "vistas_previas_registradas_sin_aplicar": previas})
        dataset_local.write_bytes(original)  # se retira la escritura ajena (como haría la custodia)
        tokens = [x for x in tokens_ficha(worker) if x not in base_tokens]
        v.registrar("L3: sin auditoría nueva del lote bloqueado", len(tokens) == len(set(tokens)) == 6, len(tokens))

        # --------------------------------------------------------- L4 final
        worker.avanzar(60)
        codigo, r, salida = X.pull()
        v.registrar("L4: PULL posterior con código 0", codigo == 0, (r or {}).get("escritor_operativo") if r else salida[-400:])
        claves = claves_cache(cache_local(X))
        v.registrar("L4: caché custodiada = local y sin pérdidas",
                    worker.vigentes().get(CACHE) == vi.sha(X.L.joinpath(*CACHE.split("/"))) and cache_inicial <= claves,
                    {"local": len(claves)})
        archivos = [f["archivo"] for f in vi.filas(vp.descargar(worker, worker.vigentes()[DATASET]))]
        duplicados = sorted({a for a in archivos if archivos.count(a) > 1})
        v.registrar("L4: sin filas duplicadas en el dataset confirmado", not duplicados, duplicados[:10])
        abiertos = {rel: s for rel, s in worker.vigentes().items() if rel.startswith(".atlas_custodia/diarios/") and s}
        v.registrar("L4: ningún diario abierto", not abiertos, list(abiertos))
        dc = vi.drive_coherente(worker, X.D)
        nuevos_fuera = sorted(set(dc.get("fuera_de_la_marca") or []) - fuera_inicial)
        v.registrar("L4: Drive = estado confirmado (salvo lo que la siembra del mundo ya dejaba fuera)",
                    not dc.get("distintos") and not nuevos_fuera,
                    {"distintos": dc.get("distintos"), "nuevos_fuera": nuevos_fuera, "fuera_inicial": sorted(fuera_inicial)})
        X.refrescar()
        ficha = json.dumps(b1(X, "p0-cache-ficha", "ficha de la guía 493358"), ensure_ascii=False)
        v.registrar("L4: Desktop muestra los valores del lote", "B HORMIGON 8MM 6M" in ficha and "MELIPILLA" in ficha,
                    ficha[:600])
        restos = sorted(p.name for p in lotes.glob("*/*")) if lotes.is_dir() else []
        v.registrar("L4: sin copias de preparación abandonadas", not restos, restos)
    finally:
        if X is not None:
            X.cerrar_desktop()
            if X.app.is_dir() and not vi.DESKTOP_BASE.exists():
                shutil.move(str(X.app), str(vi.DESKTOP_BASE))
        worker.cerrar()
        (v.SALIDA / "validacion_lote_cache.json").write_text(
            json.dumps({"commit": COMMIT, "checks": v.CHECKS}, ensure_ascii=False, indent=2), encoding="utf-8")
    fallas = [c for c in v.CHECKS if not c["ok"]]
    print(f"{len(v.CHECKS) - len(fallas)}/{len(v.CHECKS)} checks aprobados", flush=True)
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
