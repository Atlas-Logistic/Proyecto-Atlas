"""P0 11/12/2026: material ausente en guías Mobile (493386). Validación en Electron real. SOLO PRUEBA.

Mundo aislado igual que validar_lote_cache: Worker real (copia del desplegado) sobre
D1/R2 en memoria, token de prueba, 127.0.0.1; Motor del commit indicado + COPIA del
Desktop indicado, por CDP; PULL real (lanzador pull_pc_nuevo.ps1) con RapidOCR real.
La raíz parte de una copia de la operación real que todavía no contiene las guías
enviadas. Las imágenes son las originales reales, leídas sin modificarlas.

  python validar_material_mobile.py <cloud_dir> <salida_dir> <desktop_base> <commit> <copia_raiz> <img_493386> <img_493406>

M1  493386 (ALAMBRON 5,5MM AZA 1006 (N), leída «ALAMBRON5,5MMAZA 1006(N)») llega por
    Mobile: el PULL la confirma con el material completo y sin MATERIAL_AUSENTE.
M2  493406 (dos partidas, ya correcta antes): conserva sus dos materiales.
M3  Ninguna fila previa del dataset confirmado cambia su material; sin duplicados;
    PULL siguiente con código 0 y ningún diario abierto.
M4  Desktop empaquetado muestra el material de 493386 en la ficha B1.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

COMMIT, COPIA = sys.argv[4], Path(sys.argv[5])
IMAGENES = {"envio-mat-493386": Path(sys.argv[6]), "envio-mat-493406": Path(sys.argv[7])}
CLAVE_ORS = os.environ.get("OPENROUTESERVICE_API_KEY", "")
sys.argv = sys.argv[:4] + [str(Path(sys.argv[2]) / "_sin_paquetes")]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar as v  # noqa: E402
import validar_integral as vi  # noqa: E402
import validar_pull as vp  # noqa: E402

DATASET = v.DATASET
ESPERADOS = {
    "493386": ["ALAMBRON 5,5MMAZA 1006(N)"],
    "493406": ["B HORMIGON 22MM 11M A630-420H (N)", "ROLLO HORMIGON 16MM A630-420H (N)"],
}


def b1(pc, conversacion: str, texto_: str) -> dict:
    """Como Desktop: window.atlasAPI.b1Atender por CDP (mismo auxiliar que validar_lote_cache)."""
    r = pc.cdp(f"window.atlasAPI.b1Atender({json.dumps(conversacion)}, {json.dumps(texto_)}).then(r => JSON.stringify(r))")
    try:
        return json.loads(r.get("valor") or "{}") if not r.get("error") else {"error": r["error"]}
    except ValueError:
        return {"error": r.get("valor")}


def filas_cloud(worker) -> list[dict]:
    return vi.filas(vp.descargar(worker, worker.vigentes()[DATASET]))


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
        v.registrar("raíz de trabajo preparada desde la copia real", codigo == 0 and r and r["copiada"], r or salida)
        codigo, r, salida = X.py("-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(X.D), "--sembrar")
        v.registrar("custodia sembrada", codigo == 0 and r and r.get("sembrado"), r or salida)
        previas = filas_cloud(worker)
        antes = {f["archivo"]: f["descripcion_material"] for f in previas}
        v.registrar("las guías enviadas no existen todavía en la copia",
                    not [f for f in previas if f["numero_guia"] in ESPERADOS], {"filas": len(antes)})
        v.registrar("Desktop empaquetado abre conectado al Motor del commit", X.abrir_desktop(), COMMIT)

        vp.jpeg = lambda envio_id: IMAGENES[envio_id].read_bytes()
        estados = {e: vp.enviar_mobile(worker, e) for e in IMAGENES}
        v.registrar("envíos Mobile reales aceptados por el Worker", all(s in (200, 201, 202) for s in estados.values()), estados)
        worker.avanzar(60)
        codigo, r, salida = X.pull()
        v.registrar("PULL con OCR real: código 0", codigo == 0, (r or {}).get("escritor_operativo") if r else salida[-600:])
        despues = filas_cloud(worker)
        por_guia = {f["numero_guia"]: f for f in despues if f["archivo"] not in antes}
        for guia, materiales in ESPERADOS.items():
            fila = por_guia.get(guia) or {}
            items = [x.strip() for x in fila.get("descripcion_material", "").split("|") if x.strip()]
            v.registrar(f"M: {guia} confirmada en Cloud con su material completo",
                        items == materiales and "MATERIAL_AUSENTE" not in fila.get("motivos_revision_documento", ""),
                        {k: fila.get(k) for k in ("archivo", "descripcion_material", "tipo_carga",
                                                   "motivos_revision_documento", "indicador_revision")})
        cambiados = {a: (m, next((f["descripcion_material"] for f in despues if f["archivo"] == a), None))
                     for a, m in antes.items()}
        cambiados = {a: par for a, par in cambiados.items() if par[0] != par[1]}
        v.registrar("M3: ninguna fila previa cambia ni pierde su material", not cambiados, dict(list(cambiados.items())[:10]))
        archivos = [f["archivo"] for f in despues]
        duplicados = sorted({a for a in archivos if archivos.count(a) > 1})
        v.registrar("M3: sin filas duplicadas; una fila por envío", not duplicados and len(despues) == len(antes) + 2,
                    {"duplicados": duplicados[:10], "antes": len(antes), "despues": len(despues)})
        worker.avanzar(60)
        codigo, r, salida = X.pull()
        v.registrar("M3: PULL siguiente con código 0", codigo == 0, (r or {}).get("escritor_operativo") if r else salida[-400:])
        abiertos = {rel: s for rel, s in worker.vigentes().items() if rel.startswith(".atlas_custodia/diarios/") and s}
        v.registrar("M3: ningún diario abierto", not abiertos, list(abiertos))
        X.refrescar()
        ficha = json.dumps(b1(X, "p0-material-ficha", "ficha de la guía 493386"), ensure_ascii=False)
        v.registrar("M4: Desktop muestra el material de 493386 en la ficha B1", "ALAMBRON 5,5MM" in ficha, ficha[:600])
    finally:
        if X is not None:
            X.cerrar_desktop()
            if X.app.is_dir() and not vi.DESKTOP_BASE.exists():
                shutil.move(str(X.app), str(vi.DESKTOP_BASE))
        worker.cerrar()
        (v.SALIDA / "validacion_material_mobile.json").write_text(
            json.dumps({"commit": COMMIT, "checks": v.CHECKS}, ensure_ascii=False, indent=2), encoding="utf-8")
    fallas = [c for c in v.CHECKS if not c["ok"]]
    print(f"{len(v.CHECKS) - len(fallas)}/{len(v.CHECKS)} checks aprobados", flush=True)
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
