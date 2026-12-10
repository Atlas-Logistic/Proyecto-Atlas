"""P0 10/12/2026: resolución de tarjetas de Revisión (viaje 0000375707, guía 493365;
guía 493368). Validación integral en Electron real (Desktop empaquetado). SOLO PRUEBA.

Mundo aislado: Worker real (copia del desplegado) sobre D1/R2 en memoria, token de
prueba, 127.0.0.1; Motor del commit indicado + COPIA del Desktop indicado, por CDP.
La raíz parte de una copia LIGERA de la operación real (sin originales). Única salida
a Internet: la geocodificación ORS del Motor (como en producción).

  python validar_resolucion_tarjetas.py <cloud_dir> <salida_dir> <desktop_base> <commit> <copia_raiz> <modo>

modo control    (Motor 98aaf4c + Desktop bc804ce) reproduce el defecto: la tarjeta acepta
                la vista previa pero «sí» responde «nada pendiente» y la tarjeta queda.
modo tarjeta    T1 dirección escrita sola en la tarjeta 493365 -> propuesta contextual ->
                «Sí, aplicar» -> datos, ruta, bandeja y contador; la tarjeta desaparece.
                T2 «sí» sin propuesta en 493368 -> explica que no se aplicó nada y qué falta.
                T3 ficha B1 de 493368: explica la revisión, se resuelve desde la ficha, la
                ficha se relee sin revisión y la bandeja queda vacía.
modo principal  P1 B1 principal corrige 493365 sin abrir la tarjeta -> la tarjeta se cierra.
                P2 botón «Registrar dirección» de la tarjeta 493368 -> se cierra.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

COMMIT, COPIA, MODO = sys.argv[4], Path(sys.argv[5]), sys.argv[6]
CLAVE_ORS = os.environ.get("OPENROUTESERVICE_API_KEY", "")
sys.argv = sys.argv[:4] + [str(Path(sys.argv[2]) / "_sin_paquetes")]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar as v  # noqa: E402
import validar_integral as vi  # noqa: E402
import validar_pull as vp  # noqa: E402

DATASET = v.DATASET
PENDIENTES = "operacion/actual/decisiones_pendientes.json"
LEDGER = "operacion/actual/decisiones_aplicadas.json"
REGISTRO = "operacion/actual/acciones_operacionales.json"
G365, G368 = "493365", "493368"
DIR365, DIR368 = "SANTA ISABEL 585, LAMPA", "CAMINO A MELIPILLA 10800, MAIPU"


def js(X, expresion: str):
    r = X.cdp(f"Promise.resolve((async () => {{ {expresion} }})()).then(r => JSON.stringify(r === undefined ? null : r))")
    if r.get("error"):
        return {"error_cdp": r["error"]}
    try:
        return json.loads(r.get("valor") or "null")
    except ValueError:
        return {"error_cdp": r.get("valor")}


def esperar(condicion, limite: float, paso: float = 1.0):
    fin = time.monotonic() + limite
    ultimo = None
    while time.monotonic() < fin:
        ultimo = condicion()
        if ultimo:
            return ultimo
        time.sleep(paso)
    return ultimo


def nube_json(worker, rel):
    return json.loads(vp.descargar(worker, worker.vigentes()[rel]))


def pendientes_cloud(worker) -> dict:
    datos = nube_json(worker, PENDIENTES)
    lista = datos.get("decisiones", datos) if isinstance(datos, dict) else datos
    return {str((d.get("documento") or {}).get("numero_guia")): d.get("decision_id")
            for d in lista if d.get("estado", "PENDIENTE") == "PENDIENTE"}


def fila_cloud(worker, guia) -> dict:
    return next((f for f in vi.filas(vp.descargar(worker, worker.vigentes()[DATASET])) if f["numero_guia"] == guia), {})


def destino_confirmado(worker, guia):
    for a in reversed(nube_json(worker, LEDGER).get("aplicaciones", [])):
        if a.get("tipo") == "DESTINO_OPERACIONAL_DOCUMENTO" and str((a.get("documento") or {}).get("numero_guia")) == guia:
            return {"destino": a.get("destino_operacional"), "confirmado_por": a.get("confirmado_por"),
                    "conservar": a.get("conservar_estado_operacional"), "ruta": a.get("ruta_operacional")}
    return None


def auditadas(worker) -> list:
    return [{"token": a.get("token"), "referencia": str(a.get("referencia"))[:80], "accion": a.get("accion")}
            for a in nube_json(worker, REGISTRO).get("auditoria", []) if a.get("resultado") == "APLICADA"]


def ruta(fila: dict) -> dict:
    """Lo leído del documento (la ruta operacional confirmada está en el ledger)."""
    return {k: fila.get(k) for k in ("distancia_km", "estado_ruta", "motivo_ruta") if k in fila}


def bandeja_desktop(X) -> dict:
    return js(X, """
      const ids = (DECISIONES_PENDIENTES_ACTUALES.decisiones || []).map(d => d.decision_id);
      const tarjetas = [...document.querySelectorAll('#revision-atlas article.decision-pendiente')].map(a => a.innerText.slice(0, 160));
      return { ids, tarjetas, badge: (document.getElementById('badge-revision-atlas') || {}).textContent || '' };""")


# ------------------------------------------------------------------ tarjeta
def tarjeta_enviar(X, decision_id: str, texto_: str, lugar: str = "revision") -> dict:
    """Escribe en la caja «Corregir con B1» (de la tarjeta enfocada en Revisión o de la ficha) y pulsa Enviar."""
    if lugar == "revision":
        js(X, f"abrirTarjetaEnRevision({json.dumps(decision_id)}); return true;")
        time.sleep(1)
    selector = (f"[data-b1-ficha-revision-zona={json.dumps(decision_id)}]" if lugar == "ficha"
                else "#revision-atlas article.decision-pendiente .revision-b1")
    r = js(X, f"""
      const zonas = [...document.querySelectorAll({json.dumps(selector)})];
      const zona = zonas.find(z => {json.dumps(lugar)} === 'ficha' || (z.closest('article') || z).innerText.includes(window.__GUIA_DE[{json.dumps(decision_id)}] || '###'));
      if (!zona) return {{ error: 'sin zona', zonas: zonas.length }};
      const entrada = zona.querySelector('.revision-b1-texto');
      entrada.value = {json.dumps(texto_)};
      zona.querySelector('.revision-b1-enviar').click();
      return {{ ok: true }};""")
    if not (r or {}).get("ok"):
        return {"error": r}
    return esperar_tarjeta(X, decision_id)


def esperar_tarjeta(X, decision_id: str, limite: float = 900) -> dict:
    time.sleep(1)
    final = esperar(lambda: js(X, f"""
      if (B1_TARJETAS_EN_CURSO.has({json.dumps(decision_id)})) return null;
      const r = B1_TARJETAS.get({json.dumps(decision_id)});
      return r ? {{ respuesta: r.respuesta }} : null;"""), limite)
    return (final or {}).get("respuesta") or {"error": "sin respuesta", "final": final}


def tarjeta_boton(X, decision_id: str, valor: str, lugar: str = "revision") -> dict:
    selector = (f"[data-b1-ficha-revision-zona={json.dumps(decision_id)}]" if lugar == "ficha"
                else "#revision-atlas article.decision-pendiente .revision-b1")
    r = js(X, f"""
      const zonas = [...document.querySelectorAll({json.dumps(selector)})];
      const zona = zonas.find(z => z.querySelector('[data-b1-tarjeta={json.dumps(valor)}]'));
      if (!zona) return {{ error: 'sin botón', zonas: zonas.length }};
      zona.querySelector('[data-b1-tarjeta={json.dumps(valor)}]').click();
      return {{ ok: true }};""")
    if not (r or {}).get("ok"):
        return {"error": r}
    return esperar_tarjeta(X, decision_id)


def esperar_bandeja_sin(X, decision_id: str, limite: float = 120) -> dict:
    return esperar(lambda: (lambda b: b if decision_id not in (b or {}).get("ids", [decision_id]) else None)(bandeja_desktop(X)),
                   limite) or bandeja_desktop(X)


# ------------------------------------------------------------- B1 principal
def principal(X, texto_: str, limite: float = 900) -> str:
    js(X, f"""
      const p = document.getElementById('consultas-pregunta');
      p.value = {json.dumps(texto_)};
      document.getElementById('consultas-form').requestSubmit();
      return true;""")
    time.sleep(2)
    esperar(lambda: js(X, "return !document.getElementById('consultas-boton').disabled;"), limite)
    time.sleep(1)
    return js(X, """return (document.getElementById('consultas-respuesta-principal').innerText || '')
                    + '\\n' + (document.getElementById('b1-detalle').innerText || '');""") or ""


def resumen(r: dict) -> dict:
    r = r or {}
    return {"estado": r.get("estado"), "aplicado": r.get("aplicado"), "mensaje": str(r.get("mensaje"))[:600],
            "revision_tarjeta": r.get("revision_tarjeta"), "ruta_pendiente": r.get("ruta_pendiente"),
            "error": r.get("error")}


# ------------------------------------------------------------------- modos
def modo_control(X, worker, ids):
    d365 = ids[G365]
    previa = tarjeta_enviar(X, d365, f"el destino es {DIR365}")
    v.registrar("C1: la tarjeta 493365 muestra la vista previa", previa.get("estado") == "PREVIEW_PENDIENTE", resumen(previa))
    conf = tarjeta_boton(X, d365, "sí")
    time.sleep(5)
    v.registrar("C2 (defecto reproducido): «sí» responde «nada pendiente» y no aplica",
                conf.get("estado") == "SIN_PREVIEW_PENDIENTE", resumen(conf))
    v.registrar("C3 (defecto reproducido): la tarjeta sigue pendiente en Cloud y en Desktop",
                G365 in pendientes_cloud(worker) and d365 in bandeja_desktop(X).get("ids", []),
                {"cloud": pendientes_cloud(worker), "desktop": bandeja_desktop(X)})


def modo_tarjeta(X, worker, ids):
    d365, d368 = ids[G365], ids[G368]
    base_audit = len(auditadas(worker))
    # T1 dirección escrita sola dentro de la tarjeta
    previa = tarjeta_enviar(X, d365, DIR365)
    v.registrar("T1: la dirección sola en la tarjeta 493365 genera una propuesta contextual",
                previa.get("estado") == "PREVIEW_PENDIENTE" and "493365" in str(previa.get("mensaje"))
                and "SANTA ISABEL 585" in str(previa.get("mensaje")).upper(), resumen(previa))
    conf = tarjeta_boton(X, d365, "sí")
    v.registrar("T1: «Sí, aplicar» ejecuta por el canal oficial",
                conf.get("estado") == "EJECUTADA" and (conf.get("revision_tarjeta") or {}).get("resuelta") is True,
                resumen(conf))
    b = esperar_bandeja_sin(X, d365)
    v.registrar("T1: la tarjeta desaparece de Revisión y el contador baja a 1 caso al instante",
                d365 not in b.get("ids", []) and not any(G365 in t for t in b.get("tarjetas", [])) and b.get("badge") == "1", b)
    # La ruta operacional vive en el ledger (el dataset conserva lo leído del documento).
    d = destino_confirmado(worker, G365) or {}
    v.registrar("T1: Cloud: destino confirmado por persona, ruta recalculada, bandeja sin la tarjeta",
                G365 not in pendientes_cloud(worker) and d.get("confirmado_por")
                and (d.get("ruta") or {}).get("estado_ruta") == "RUTA_CALCULADA"
                and float((d.get("ruta") or {}).get("distancia_km") or 0) > 0,
                {"destino": d, "pendientes": pendientes_cloud(worker)})
    v.registrar("T1: una auditoría nueva", len(auditadas(worker)) == base_audit + 1, auditadas(worker)[base_audit:])

    # T2 «sí» sin propuesta
    antes = {r: worker.vigentes().get(r) for r in (DATASET, LEDGER, PENDIENTES)}
    sin = tarjeta_enviar(X, d368, "sí")
    texto_visible = js(X, f"""return [...document.querySelectorAll('#revision-atlas .revision-b1-respuesta')]
                           .map(z => z.innerText).join(' | ');""")
    v.registrar("T2: «sí» sin propuesta en 493368 explica que no se aplicó nada y qué falta",
                sin.get("estado") == "SIN_PREVIEW_PENDIENTE" and sin.get("aplicado") is False
                and "No se aplicó" in str(sin.get("mensaje")) and "Falta" in str(sin.get("mensaje"))
                and "No se aplicó nada" in str(texto_visible), {**resumen(sin), "visible": str(texto_visible)[:400]})
    v.registrar("T2: nada cambió en Cloud", all(worker.vigentes().get(r) == h for r, h in antes.items()))

    # T3 ficha B1 de 493368
    principal(X, f"ficha de la guía {G368}")
    detalle = js(X, f"""
      const d = document.getElementById('b1-detalle');
      return {{ texto: d.innerText, zona: !!d.querySelector('[data-b1-ficha-revision-zona={json.dumps(d368)}]'),
               ir: !!d.querySelector('[data-b1-ficha-ir-revision={json.dumps(d368)}]') }};""") or {}
    v.registrar("T3: la ficha de 493368 explica la revisión (qué se leyó y qué falta) con resolución y acceso a la tarjeta",
                detalle.get("zona") and detalle.get("ir") and "Qué falta" in detalle.get("texto", "")
                and "revisión(es) pendiente(s)" not in detalle.get("texto", ""),
                {**{k: detalle.get(k) for k in ("zona", "ir")}, "texto": str(detalle.get("texto"))[:900]})
    js(X, f"document.querySelector('[data-b1-ficha-ir-revision={json.dumps(d368)}]').click(); return true;")
    time.sleep(1)
    abierta = js(X, """return { pestana: document.getElementById('vista-revision-atlas').style.display,
      tarjetas: [...document.querySelectorAll('#revision-atlas article.decision-pendiente')].map(a => a.innerText.slice(0, 120)) };""")
    v.registrar("T3: «Abrir en Revisión de Atlas» abre la tarjeta de 493368",
                abierta.get("pestana") == "block" and any(G368 in t for t in abierta.get("tarjetas", [])), abierta)
    js(X, "cambiarPestana('consultas'); return true;")
    previa = tarjeta_enviar(X, d368, DIR368, lugar="ficha")
    v.registrar("T3: desde la ficha, la dirección sola genera la propuesta", previa.get("estado") == "PREVIEW_PENDIENTE",
                resumen(previa))
    conf = tarjeta_boton(X, d368, "sí", lugar="ficha")
    v.registrar("T3: confirmada desde la ficha", conf.get("estado") == "EJECUTADA", resumen(conf))
    time.sleep(3)
    releida = esperar(lambda: (lambda d: d if d and not d.get("zona") else None)(js(X, """
      const d = document.getElementById('b1-detalle');
      return { texto: d.innerText, zona: !!d.querySelector('[data-b1-ficha-revision-zona]') };""")), 120) or {}
    b = esperar_bandeja_sin(X, d368)
    v.registrar("T3: la ficha se relee sin revisión pendiente y con el destino nuevo",
                releida.get("zona") is False and "MELIPILLA" in str(releida.get("texto")).upper(),
                str(releida.get("texto"))[:700])
    v.registrar("T3: bandeja y contador sin tarjetas (Desktop y Cloud)",
                not b.get("ids") and not b.get("tarjetas") and b.get("badge") == "" and not pendientes_cloud(worker),
                {"desktop": b, "cloud": pendientes_cloud(worker), "ruta": ruta(fila_cloud(worker, G368))})


def modo_principal(X, worker, ids):
    d365, d368 = ids[G365], ids[G368]
    texto_ = principal(X, f"el destino de la guía {G365} es {DIR365}")
    v.registrar("P1: B1 principal propone la corrección de 493365", "493365" in texto_ and "SANTA ISABEL" in texto_.upper(),
                texto_[:700])
    texto_ = principal(X, "sí")
    b = esperar_bandeja_sin(X, d365)
    d = destino_confirmado(worker, G365) or {}
    v.registrar("P1: confirmada en B1 principal, la tarjeta de 493365 se cierra (Desktop, contador y Cloud)",
                d365 not in b.get("ids", []) and b.get("badge") == "1" and G365 not in pendientes_cloud(worker)
                and d.get("confirmado_por") and (d.get("ruta") or {}).get("estado_ruta") == "RUTA_CALCULADA",
                {"respuesta": texto_[:600], "desktop": b, "cloud": pendientes_cloud(worker), "destino": d})
    # P2 botón «Registrar dirección»
    js(X, f"abrirTarjetaEnRevision({json.dumps(d368)}); return true;")
    time.sleep(1)
    calle, comuna = DIR368.split(", ")
    r = js(X, f"""
      const art = [...document.querySelectorAll('#revision-atlas article.decision-pendiente')].find(a => a.innerText.includes('{G368}'));
      if (!art) return {{ error: 'sin tarjeta' }};
      const radio = [...art.querySelectorAll('input[type=radio]')].find(i => i.value === 'REGISTRAR_DIRECCION');
      if (!radio) return {{ error: 'sin opción', opciones: [...art.querySelectorAll('input[type=radio]')].map(i => i.value) }};
      radio.click(); radio.dispatchEvent(new Event('change'));
      const dir = art.querySelector('.revision-input-direccion'); dir.value = {json.dumps(calle)}; dir.dispatchEvent(new Event('input'));
      const com = art.querySelector('.revision-input-comuna');
      if (com) {{ com.value = {json.dumps(comuna)}; com.dispatchEvent(new Event('input')); com.dispatchEvent(new Event('change')); }}
      const boton = [...art.querySelectorAll('button')].find(b => b.textContent.trim() === 'Aplicar decisión');
      if (!boton || boton.disabled) return {{ error: 'botón no disponible' }};
      boton.click();
      return {{ ok: true }};""")
    b = esperar_bandeja_sin(X, d368, 900)
    # Canal de la tarjeta (aplicar_decision_obra): la dirección y la ruta quedan en la fila de la guía.
    f = fila_cloud(worker, G368)
    v.registrar("P2: «Registrar dirección» de la tarjeta 493368 resuelve y la tarjeta se cierra (Desktop, contador y Cloud)",
                (r or {}).get("ok") and d368 not in b.get("ids", []) and b.get("badge") == "" and G368 not in pendientes_cloud(worker)
                and f.get("estado_ruta") == "RUTA_CALCULADA" and float(f.get("distancia_km") or 0) > 0,
                {"accion": r, "desktop": b, "cloud": pendientes_cloud(worker), "destino": destino_confirmado(worker, G368),
                 "ruta": ruta(fila_cloud(worker, G368))})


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
        X.env["ATLAS_IA_B1_OPERACIONAL"] = "0"
        X.env["OPENROUTESERVICE_API_KEY"] = CLAVE_ORS
        shutil.copytree(COPIA, X.D)
        codigo, r, salida = X.preparar()
        v.registrar("raíz de trabajo preparada desde la copia ligera real", codigo == 0 and r and r["copiada"], r or salida)
        codigo, r, salida = X.py("-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(X.D), "--sembrar")
        v.registrar("custodia sembrada", codigo == 0 and r and r.get("sembrado"), r or salida)
        ids = pendientes_cloud(worker)
        v.registrar("partida: tarjetas DESTINO_NO_RESUELTO de 493365 y 493368 pendientes", {G365, G368} <= set(ids), ids)
        v.registrar("Desktop empaquetado abre conectado al Motor del commit", X.abrir_desktop(), COMMIT)
        js(X, f"window.__GUIA_DE = {json.dumps({d: g for g, d in ids.items()})}; return true;")
        inicial = bandeja_desktop(X)
        v.registrar("Desktop muestra las dos tarjetas", {ids[G365], ids[G368]} <= set(inicial.get("ids", [])), inicial)
        {"control": modo_control, "tarjeta": modo_tarjeta, "principal": modo_principal}[MODO](X, worker, ids)
        abiertos = {rel: s for rel, s in worker.vigentes().items() if rel.startswith(".atlas_custodia/diarios/") and s}
        v.registrar("final: ningún diario abierto", not abiertos, list(abiertos))
    finally:
        if X is not None:
            X.cerrar_desktop()
        worker.cerrar()
        (v.SALIDA / f"validacion_resolucion_tarjetas_{MODO}.json").write_text(
            json.dumps({"commit": COMMIT, "modo": MODO, "checks": v.CHECKS}, ensure_ascii=False, indent=2), encoding="utf-8")
    fallas = [c for c in v.CHECKS if not c["ok"]]
    print(f"{len(v.CHECKS) - len(fallas)}/{len(v.CHECKS)} checks aprobados", flush=True)
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
