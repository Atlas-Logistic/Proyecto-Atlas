"""P0 07/12 cierre funcional de vistas previas B1. SOLO PRUEBA, datos sintéticos.

Modo ``cierre`` de validar.py (mismo montaje: equipo aislado, Motor clonado,
Desktop empaquetado real por CDP, PULL real con OCR, Worker local):

F  Mientras PULL retiene el escritor: desde la VENTANA (clics y campos reales)
   se abre la ficha de un viaje de dos guías, se editan tres campos de las dos
   guías y «Revisar cambios» muestra la revisión sin esperar el turno. Luego
   «Confirmar cambios» espera el turno (PULL cede tras el envío en curso),
   aplica y la ficha se relee con los valores nuevos.
T  Confirmaciones en reposo (individual, múltiple, ficha): cada una declara
   cuánto fue espera del turno, aplicación, informe, custodia Cloud y
   liberación (Motor) y cada tramo de Desktop. Sólo se mide.
O  Propuesta obsoleta en el panel B1 y en la ficha: la ventana la muestra como
   «Vista previa obsoleta · no se aplicó nada», no publica nada, y «Solicitar
   nueva vista previa» trae una vista previa vigente que sí se aplica.
"""
from __future__ import annotations

import json
import re
import subprocess
import time

VIAJE_F = ("800500", "800501")  # mismo transporte: un viaje de dos guías
VIAJE_O = ("800600", "800601")
ETIQUETA_OBSOLETA = "Vista previa obsoleta · no se aplicó nada"

ESPERAR_JS = """
const esperar = async (cond, ms = 900000) => {
  const fin = Date.now() + ms;
  while (Date.now() < fin) { try { if (cond()) return true; } catch (_) {} await new Promise(r => setTimeout(r, 100)); }
  return false;
};"""

ESTADO_FICHA_JS = """({
  hay: !!B1_FICHA, ocupada: B1_FICHA_OCUPADA, guias: B1_FICHA ? B1_FICHA.ficha.guias.map(g => g.documento.numero_guia) : [],
  edicion: !!(B1_FICHA && B1_FICHA.ficha.edicion && B1_FICHA.ficha.edicion.disponible),
  editando: !!(B1_FICHA && B1_FICHA.editando), revision: !!(B1_FICHA && B1_FICHA.revision),
  estado_revision: B1_FICHA && B1_FICHA.revision ? B1_FICHA.revision.respuesta.estado : null,
  vista_previa: B1_FICHA && B1_FICHA.revision ? (B1_FICHA.revision.respuesta.vista_previa || null) : null,
  aviso: B1_FICHA && B1_FICHA.aviso ? { tipo: B1_FICHA.aviso.tipo, obsoleta: !!B1_FICHA.aviso.obsoleta,
    mensaje: B1_FICHA.aviso.mensaje, estado: B1_FICHA.aviso.respuesta ? B1_FICHA.aviso.respuesta.estado : null,
    tiempos: B1_FICHA.aviso.respuesta ? (B1_FICHA.aviso.respuesta.tiempos_operacion || null) : null } : null,
  pendientes: B1_FICHA ? window.AtlasB1Ficha.cambiosPendientes(B1_FICHA).length : 0,
  etiqueta: document.getElementById('b1-estado').textContent,
  texto: document.getElementById('b1-detalle').innerText.slice(0, 1500),
  progreso: (document.getElementById('procesamiento-correccion-etapa') || {}).textContent || '',
  boton_nueva: !!document.querySelector('#b1-detalle [data-b1-ficha-nueva-vista]'),
  boton_confirmar: !!document.querySelector('#b1-detalle [data-b1-ficha-confirmar]'),
})"""


def js(X, cuerpo: str) -> dict:
    """Ejecuta ``cuerpo`` (async) en la ventana; devuelve su valor JSON."""
    r = X.cdp(f"(async () => {{ {ESPERAR_JS}\n{cuerpo}\n }})().then(v => JSON.stringify(v))")
    if r.get("error"):
        return {"error": r["error"]}
    try:
        return json.loads(r.get("valor") or "null") or {}
    except ValueError:
        return {"error": (r.get("valor") or "")[:300]}


def abrir_ficha(X, transporte: str) -> dict:
    return js(X, f"""
      const t = Date.now();
      await ejecutarConsulta({json.dumps('ficha del transporte ' + transporte)});
      await esperar(() => B1_FICHA && !B1_FICHA_OCUPADA, 120000);
      return {{ segundos: (Date.now() - t) / 1000, ...{ESTADO_FICHA_JS} }};""")


def editar_ficha(X, valores: list[tuple[int, str, str]]) -> dict:
    """Clic «Editar ficha»; por cada (índice de guía, campo, valor) navega con
    Anterior/Siguiente y escribe en el campo (evento input real)."""
    pasos = json.dumps(valores)
    return js(X, f"""
      const detalle = document.getElementById('b1-detalle');
      if (!B1_FICHA.editando) detalle.querySelector('[data-b1-ficha-editar]').click();
      for (const [indice, campo, valor] of {pasos}) {{
        while (B1_FICHA.indice !== indice) {{
          detalle.querySelector(`[data-b1-ficha-nav="${{indice > B1_FICHA.indice ? 1 : -1}}"]`).click();
        }}
        const entrada = detalle.querySelector(`[data-ficha-input][data-campo="${{campo}}"]`);
        entrada.value = valor;
        entrada.dispatchEvent(new Event('input', {{ bubbles: true }}));
      }}
      return {{ contador: (detalle.querySelector('[data-ficha-pendientes]') || {{}}).textContent || '', ...{ESTADO_FICHA_JS} }};""")


def clic_ficha(X, selector: str, listo: str) -> dict:
    """Clic en un botón de la ficha y espera a que la ventana termine (``listo``)."""
    return js(X, f"""
      const t = Date.now();
      const antes = B1_FICHA;
      document.querySelector('#b1-detalle {selector}').click();
      await esperar(() => B1_FICHA !== antes && !B1_FICHA_OCUPADA && ({listo}));
      return {{ segundos: (Date.now() - t) / 1000, ...{ESTADO_FICHA_JS} }};""")


ESTADO_PANEL_JS = """({
  etiqueta: document.getElementById('b1-estado').textContent,
  mensaje: document.getElementById('b1-mensaje').textContent,
  detalle: document.getElementById('b1-detalle').innerText.slice(0, 800),
  confirmar: getComputedStyle(document.getElementById('b1-confirmar')).display !== 'none'
    && getComputedStyle(document.getElementById('b1-acciones')).display !== 'none',
  nueva: getComputedStyle(document.getElementById('b1-nueva-vista-previa') || document.body).display !== 'none'
    && !!document.getElementById('b1-nueva-vista-previa')
    && getComputedStyle(document.getElementById('b1-acciones')).display !== 'none',
  progreso: (document.getElementById('procesamiento-correccion-etapa') || {}).textContent || '',
  pregunta: document.getElementById('consultas-pregunta').value,
})"""


def panel(X, accion: str) -> dict:
    """``accion``: JS que dispara el turno en el panel B1; espera a que termine."""
    return js(X, f"""
      const t = Date.now();
      const etiqueta = document.getElementById('b1-estado').textContent;
      const boton = document.getElementById('consultas-boton');
      {accion};
      await new Promise(r => setTimeout(r, 200));
      await esperar(() => !boton.disabled && !window.AtlasProcesamientoCorrecciones.activo);
      return {{ segundos: (Date.now() - t) / 1000, ...{ESTADO_PANEL_JS} }};""")


def main(h) -> int:
    v, vi, vp, mundo_mbt = h.v, h.vi, h.vp, h.mundo_mbt
    from validar_coexistencia import dueno_turno, enviar_rafaga, esperar_pull_con_turno, pull_fondo, ultimo_ciclo

    # Dos viajes de dos guías (mismo transporte) en el mundo sintético.
    fila_original = mundo_mbt.fila

    def fila(guia, peso="28000"):
        f = fila_original(guia, peso)
        for par in (VIAJE_F, VIAJE_O):
            if guia in par:
                f["numero_transporte"] = "0000" + par[0]
        return f
    mundo_mbt.fila = fila

    if v.MUNDO.exists():
        vi.borrar(v.MUNDO)
    v.MUNDO.mkdir(parents=True)
    worker = v.Worker(usuarios=[vp.CHOFER])
    X = None
    procesos: list[subprocess.Popen] = []
    resumen: dict = {"etiqueta": h.ETIQUETA, "commit": h.COMMIT, "rafaga": h.RAFAGA, "modo": "cierre"}
    confirmaciones: list[dict] = []
    pasos: list[dict] = []

    def paso(nombre, r):
        r = {"paso": nombre, **r}
        pasos.append(r)
        print(json.dumps({k: r.get(k) for k in ("paso", "segundos", "etiqueta", "estado_revision", "aviso", "pendientes",
                                                "error", "nueva", "confirmar")}, ensure_ascii=False, default=str)[:900],
              flush=True)
        return r

    def confirmacion(origen, tiempos, segundos_ui, estado, pull_al_pedir):
        confirmaciones.append({"origen": origen, "estado": estado, "segundos_ventana": segundos_ui,
                               "pull_con_turno_al_pedir": pull_al_pedir, "tiempos": tiempos})

    try:
        assert worker.url.startswith("https://127.0.0.1:")
        origen = v.MUNDO / "origin.git"
        vi.git(v.MUNDO, "clone", "-q", "--bare", "--shared", str(v.MOTOR), str(origen))
        X = vi.Instalacion("x", worker, origen, h.COMMIT)
        resumen["asar"] = h.sha(X.app / "resources" / "app.asar")[:8]
        v.registrar("X instalado en el commit bajo prueba", vi.git(X.motor, "rev-parse", "HEAD").startswith(h.COMMIT), h.COMMIT)
        import shutil
        shutil.copytree(__import__("pathlib").Path(vi.RAPIDOCR).parents[1], X.local / "Atlas" / "runtime" / "rapidocr")
        mundo_mbt.construir(X.D, h.PREVIAS)
        codigo, r, salida = X.preparar()
        v.registrar("raíz de trabajo preparada fuera de Drive", codigo == 0 and r and r["copiada"], r or salida)
        codigo, r, salida = X.py("-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(X.D), "--sembrar")
        v.registrar("custodia sembrada", codigo == 0 and r and r.get("sembrado"), r or salida)
        codigo, r, salida = X.pull()
        v.registrar("PULL inicial sin envíos (alinea y deja la marca local)", codigo == 0, r or salida[-800:])
        vp.jpeg = lambda marcador: mundo_mbt.imagen_guia(marcador.split("-")[-1])
        v.registrar("Desktop real abre leyendo Drive", X.abrir_desktop(), X.dir.name)

        # ---------------------------------------- F ficha mientras PULL escribe
        rafaga = enviar_rafaga(worker, 900301)
        worker.avanzar(60)
        p = pull_fondo(X)
        procesos.append(p)
        v.registrar("F: PULL real toma el turno con la ráfaga de envíos", esperar_pull_con_turno(X, p))
        f1 = paso("F_abrir_ficha", abrir_ficha(X, "0000" + VIAJE_F[0]))
        f1["pull_con_turno"] = "sincronizar_mobile_cloud" in dueno_turno(X)
        v.registrar("F: la ficha del viaje (2 guías, editable) se abre mientras PULL tiene el escritor",
                    f1.get("guias") == list(VIAJE_F) and f1.get("edicion") and f1["pull_con_turno"],
                    {k: f1.get(k) for k in ("segundos", "guias", "edicion", "pull_con_turno", "error", "etiqueta")})
        f2 = paso("F_editar", editar_ficha(X, [(0, "peso_kg", "15000"), (0, "descripcion_material", "ARIDO CIERRE MBTMARCA"),
                                               (1, "peso_kg", "16000")]))
        pull_al_pedir = "sincronizar_mobile_cloud" in dueno_turno(X)
        f3 = paso("F_revisar", clic_ficha(X, "[data-b1-ficha-revisar]", "B1_FICHA.revision || B1_FICHA.aviso"))
        f3["pull_al_pedir"] = pull_al_pedir
        f3["pull_al_responder"] = "sincronizar_mobile_cloud" in dueno_turno(X)
        v.registrar("F: edición múltiple (3 cambios en 2 guías) → revisión en la ventana sin esperar el turno de PULL",
                    f2.get("contador") == "3 cambios pendientes" and f3.get("estado_revision") == "PREVIEW_PENDIENTE"
                    and (f3.get("vista_previa") or {}).get("origen") == "SIN_TURNO" and pull_al_pedir and f3["pull_al_responder"]
                    and "Revisa los cambios antes de confirmar" in (f3.get("texto") or "") and f3.get("boton_confirmar"),
                    {"contador": f2.get("contador"), **{k: f3.get(k) for k in ("segundos", "estado_revision", "vista_previa",
                                                                                "pull_al_pedir", "pull_al_responder", "error")},
                     "texto": (f3.get("texto") or "")[:400]})
        version = h.version_cloud(worker)
        pull_al_pedir = "sincronizar_mobile_cloud" in dueno_turno(X)
        f4 = paso("F_confirmar", clic_ficha(X, "[data-b1-ficha-confirmar]", "B1_FICHA.aviso"))
        aviso = f4.get("aviso") or {}
        confirmacion("ficha_durante_pull", aviso.get("tiempos"), f4.get("segundos"), aviso.get("estado"), pull_al_pedir)
        pesos = {g: h.peso(X.L, g) for g in VIAJE_F}
        v.registrar("F: «Confirmar cambios» durante PULL espera el turno, aplica las 3 correcciones y relee la ficha",
                    pull_al_pedir and aviso.get("estado") == "EJECUTADA" and aviso.get("tipo") == "ok"
                    and {g: float(x or 0) for g, x in pesos.items()} == {VIAJE_F[0]: 15000, VIAJE_F[1]: 16000}
                    and material(h, X.L, VIAJE_F[0]) == "ARIDO CIERRE MBTMARCA" and h.version_cloud(worker) > version
                    and f4.get("etiqueta") == "Ficha · actualizada" and f4.get("progreso") == "Cambios confirmados",
                    {"pesos_L": pesos, "material_L": material(h, X.L, VIAJE_F[0]), "version": [version, h.version_cloud(worker)],
                     **{k: f4.get(k) for k in ("segundos", "etiqueta", "progreso", "error")}, "aviso": {**aviso, "tiempos": None},
                     "espera_turno": ((aviso.get("tiempos") or {}).get("motor") or {}).get("etapas", {}).get("espera_turno")})
        p.wait(timeout=1800)
        ciclo = ultimo_ciclo(X)
        v.registrar("F: el ciclo PULL termina sin excepción", ciclo and not ciclo["excepcion"], ciclo)
        resumen["pull"] = ciclo
        resumen["rafaga"] = rafaga

        # ------------------------------------------------- T confirmaciones en reposo
        for tipo, texto, conv in (("individual", h.INDIVIDUAL.format(guia="800010", peso="12.450"), "vp-t-ind"),
                                  ("multiple", h.MULTIPLE.format(monto="15.000", a="800011", b="800012"), "vp-t-mul")):
            a = h.atender(X, conv, texto, "T_reposo", tipo)
            c = h.atender(X, conv, "sí", "T_reposo", "confirmar_" + tipo)
            confirmacion(tipo + "_reposo", c.get("tiempos_operacion"), c["segundos"], c["estado"], False)
            v.registrar(f"T: confirmar {tipo} en reposo aplica y declara sus etapas",
                        a["estado"] == "PREVIEW_PENDIENTE" and c["estado"] == "EJECUTADA" and etapas_ok(c.get("tiempos_operacion")),
                        {"estado": c["estado"], "segundos": c["segundos"], "tiempos": c.get("tiempos_operacion")})
        # Ficha en reposo (mismo flujo de ventana, sin PULL).
        abrir_ficha(X, "0000" + VIAJE_F[0])
        editar_ficha(X, [(0, "peso_kg", "17000"), (1, "peso_kg", "18000")])
        r = clic_ficha(X, "[data-b1-ficha-revisar]", "B1_FICHA.revision || B1_FICHA.aviso")
        r = paso("T_ficha_confirmar", clic_ficha(X, "[data-b1-ficha-confirmar]", "B1_FICHA.aviso")) \
            if r.get("estado_revision") == "PREVIEW_PENDIENTE" else paso("T_ficha_revisar", r)
        aviso = r.get("aviso") or {}
        confirmacion("ficha_reposo", aviso.get("tiempos"), r.get("segundos"), aviso.get("estado"), False)
        v.registrar("T: confirmar desde la ficha en reposo aplica y declara sus etapas",
                    aviso.get("estado") == "EJECUTADA" and etapas_ok(aviso.get("tiempos")),
                    {"segundos": r.get("segundos"), "tiempos": aviso.get("tiempos")})

        # ------------------------------------------------- O obsoletas visibles
        guia = "800002"
        o1 = paso("O_panel_preview", panel(X, f"ejecutarConsulta({json.dumps(h.INDIVIDUAL.format(guia=guia, peso='22.222'))})"))
        h.atender(X, "vp-o-otra", h.INDIVIDUAL.format(guia=guia, peso="11.111"), "O_otra", "individual")
        h.atender(X, "vp-o-otra", "sí", "O_otra", "confirmar_individual")
        version = h.version_cloud(worker)
        foto = h.foto(X, worker)
        o2 = paso("O_panel_confirmar", panel(X, "document.getElementById('b1-confirmar').click()"))
        tras = h.foto(X, worker)
        for f in (foto, tras):
            f["local"].pop("Atlas/escritor_operativo_relevo.json", None)
        rechazo = h.comparar(foto, tras)
        v.registrar("O: panel B1 — la propuesta obsoleta se ve como tal, sin «Sí, aplicar», y no publica nada",
                    o1.get("confirmar") and o2.get("etiqueta") == ETIQUETA_OBSOLETA and o2.get("nueva") and not o2.get("confirmar")
                    and "Solicita una nueva vista previa" in (o2.get("mensaje") or "") and rechazo["ok"]
                    and float(h.peso(X.L, guia) or 0) == 11111 and o2.get("progreso") == ETIQUETA_OBSOLETA,
                    {"preview": {k: o1.get(k) for k in ("etiqueta", "confirmar")},
                     "obsoleta": {k: o2.get(k) for k in ("etiqueta", "mensaje", "nueva", "confirmar", "progreso", "segundos")},
                     "rechazo": rechazo, "peso_L": h.peso(X.L, guia)})
        o3 = paso("O_panel_nueva", panel(X, "document.getElementById('b1-nueva-vista-previa').click()"))
        o4 = paso("O_panel_aplicar", panel(X, "document.getElementById('b1-confirmar').click()"))
        v.registrar("O: panel B1 — «Solicitar nueva vista previa» trae una vigente que sí se aplica",
                    o3.get("etiqueta") == "Preview · requiere tu confirmación" and o3.get("confirmar") and not o3.get("nueva")
                    and re.search(r"11[.,]?111", o3.get("detalle") or "") and o4.get("etiqueta") == "Aplicado"
                    and float(h.peso(X.L, guia) or 0) == 22222 and h.version_cloud(worker) > version,
                    {"nueva": {k: o3.get(k) for k in ("etiqueta", "mensaje", "detalle", "pregunta", "segundos")},
                     "aplicar": {k: o4.get(k) for k in ("etiqueta", "segundos")}, "peso_L": h.peso(X.L, guia)})
        # Ficha: otra corrección cambia el peso de la primera guía entre la revisión y la confirmación.
        abrir_ficha(X, "0000" + VIAJE_O[0])
        editar_ficha(X, [(0, "peso_kg", "19000"), (1, "peso_kg", "20000")])
        clic_ficha(X, "[data-b1-ficha-revisar]", "B1_FICHA.revision || B1_FICHA.aviso")
        h.atender(X, "vp-o-ficha", h.INDIVIDUAL.format(guia=VIAJE_O[0], peso="21.000"), "O_otra", "individual")
        h.atender(X, "vp-o-ficha", "sí", "O_otra", "confirmar_individual")
        foto = h.foto(X, worker)
        o5 = paso("O_ficha_confirmar", clic_ficha(X, "[data-b1-ficha-confirmar]", "B1_FICHA.aviso"))
        tras = h.foto(X, worker)
        for f in (foto, tras):
            f["local"].pop("Atlas/escritor_operativo_relevo.json", None)
        rechazo = h.comparar(foto, tras)
        aviso = o5.get("aviso") or {}
        v.registrar("O: ficha — la obsoleta se ve como tal, conserva los valores escritos y no publica nada",
                    aviso.get("obsoleta") and o5.get("boton_nueva") and not o5.get("boton_confirmar") and o5.get("editando")
                    and o5.get("pendientes") == 2 and o5.get("etiqueta") == "Ficha · vista previa obsoleta"
                    and ETIQUETA_OBSOLETA in (o5.get("texto") or "") and rechazo["ok"]
                    and float(h.peso(X.L, VIAJE_O[0]) or 0) == 21000 and o5.get("progreso") == ETIQUETA_OBSOLETA,
                    {**{k: o5.get(k) for k in ("etiqueta", "boton_nueva", "boton_confirmar", "editando", "pendientes",
                                               "progreso", "segundos")}, "aviso": {**aviso, "tiempos": None},
                     "texto": (o5.get("texto") or "")[:300], "rechazo": rechazo})
        o6 = paso("O_ficha_nueva", clic_ficha(X, "[data-b1-ficha-nueva-vista]", "B1_FICHA.revision || B1_FICHA.aviso"))
        o7 = paso("O_ficha_aplicar", clic_ficha(X, "[data-b1-ficha-confirmar]", "B1_FICHA.aviso")) \
            if o6.get("estado_revision") == "PREVIEW_PENDIENTE" else {}
        v.registrar("O: ficha — «Solicitar nueva vista previa» relee la ficha, muestra la revisión vigente y se aplica",
                    o6.get("estado_revision") == "PREVIEW_PENDIENTE" and re.search(r"21[.,]?000", o6.get("texto") or "")
                    and (o7.get("aviso") or {}).get("estado") == "EJECUTADA"
                    and {g: float(h.peso(X.L, g) or 0) for g in VIAJE_O} == {VIAJE_O[0]: 19000, VIAJE_O[1]: 20000},
                    {"nueva": {k: o6.get(k) for k in ("estado_revision", "segundos", "error")}, "texto": (o6.get("texto") or "")[:400],
                     "aplicar": (o7.get("aviso") or {}).get("estado"), "pesos_L": {g: h.peso(X.L, g) for g in VIAJE_O}})
        v.registrar("T: toda confirmación aplicada declara etapas del Motor que suman su total",
                    bool(confirmaciones) and all(etapas_ok(c["tiempos"]) for c in confirmaciones if c["estado"] == "EJECUTADA"),
                    [(c["origen"], c["estado"], c["segundos_ventana"], ((c["tiempos"] or {}).get("motor") or {}).get("total"))
                     for c in confirmaciones])
        dc = vi.drive_coherente(worker, X.D)
        v.registrar("Drive = estado confirmado", dc["ok"], dc)
    finally:
        for p in procesos:
            if p.poll() is None:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        if X is not None:
            X.cerrar_desktop()
        worker.cerrar()
        resumen["confirmaciones"] = confirmaciones
        resumen["tabla_tiempos"] = tabla(confirmaciones)
        (v.SALIDA / f"validacion_vista_previa_b1_cierre_{h.ETIQUETA}.json").write_text(
            json.dumps({**resumen, "pasos": pasos, "mediciones": h.MEDICIONES, "checks": v.CHECKS},
                       ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    fallas = [c for c in v.CHECKS if not c["ok"]]
    print(json.dumps(resumen["tabla_tiempos"], ensure_ascii=False, indent=1), flush=True)
    print(f"{len(v.CHECKS) - len(fallas)}/{len(v.CHECKS)} checks aprobados", flush=True)
    return 1 if fallas else 0


def material(h, raiz, guia: str) -> str | None:
    import csv
    import io
    texto = (raiz / h.DATASET).read_text(encoding="utf-8-sig")
    return next((f.get("descripcion_material") for f in csv.DictReader(io.StringIO(texto), delimiter=";")
                 if f.get("numero_guia") == guia), None)


def etapas_ok(tiempos) -> bool:
    motor = (tiempos or {}).get("motor") or {}
    etapas = motor.get("etapas") or {}
    desktop = (tiempos or {}).get("desktop") or {}
    return (bool(etapas) and abs(sum(etapas.values()) - motor.get("total", -1)) <= 0.01 * len(etapas)
            and desktop.get("turno", 0) >= motor.get("total", 0))


def tabla(confirmaciones: list[dict]) -> list[dict]:
    filas = []
    for c in confirmaciones:
        motor = ((c.get("tiempos") or {}).get("motor") or {})
        desktop = ((c.get("tiempos") or {}).get("desktop") or {})
        e = motor.get("etapas") or {}
        filas.append({"origen": c["origen"], "estado": c["estado"], "ventana_s": c.get("segundos_ventana"),
                      "ipc_total_s": desktop.get("total"), "consulta_s": desktop.get("consulta"),
                      "intento_sin_turno_s": desktop.get("vista_previa"), "proceso_con_turno_s": desktop.get("turno"),
                      "motor_total_s": motor.get("total"), **{f"{k}_s": e.get(k) for k in e},
                      "custodia_detalle": motor.get("detalle")})
    return filas
