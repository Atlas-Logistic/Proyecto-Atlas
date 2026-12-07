"""P0 07/12: vistas previas B1 desde Desktop real mientras PULL tiene el escritor. SOLO PRUEBA.

Mismo montaje que scripts/validacion_consulta_b1_pull: equipo aislado X con
Motor clonado en el commit indicado, Desktop = copia de un Atlas Viajes
empaquetado («antes» / «después»), raíz publicada D y de trabajo L propias,
LOCALAPPDATA propio y Worker real sobre D1/R2 en memoria en 127.0.0.1.
Datos 100 % sintéticos. Ninguna credencial real.

  python validar.py <cloud_dir> <salida_dir> <desktop_app_dir> <commit> <etiqueta> [envios_por_ciclo] [cierre]

A  Reposo: vista previa individual (peso) y múltiple (adicional a dos guías)
   y su cancelación, desde la ventana real (atlasAPI.b1Atender). D, L, la
   carpeta local (salvo cachés), Cloud y su versión quedan byte a byte iguales.
B  PULL real toma el turno con una ráfaga Mobile (OCR real); mientras lo
   retiene se piden vistas previas individuales y múltiples y se mide cada
   una desde la solicitud hasta que la vista previa llega a la ventana.
C  Tras PULL: confirmar con turno aplica (EJECUTADA, en Cloud); dos
   propuestas sobre el mismo valor: la segunda se rechaza (PREVIEW_OBSOLETO)
   sin aplicar; una propuesta de otra sesión Desktop no se confirma.

Modo ``cierre`` (P0 07/12, cierre funcional; ver validar_cierre.py): ficha
de un viaje de dos guías editada desde la ventana mientras PULL retiene el
escritor, propuestas obsoletas visibles con «Solicitar nueva vista previa» y
tiempos de confirmación por etapa.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import subprocess
import sys
import time
from pathlib import Path

COMMIT, ETIQUETA = sys.argv[4], sys.argv[5]
RAFAGA = int(sys.argv[6]) if len(sys.argv) > 6 else 6
MODO = sys.argv[7] if len(sys.argv) > 7 else "completo"
PREVIAS = [str(800000 + i) for i in range(900)] + ["900001", "900002"]
sys.argv = sys.argv[:4] + [str(Path(sys.argv[2]) / "_sin_paquetes")]
DIR_COEX = Path(__file__).resolve().parents[1] / "validacion_diario_remoto"
sys.path.insert(0, str(DIR_COEX))
import validar as v  # noqa: E402
import validar_integral as vi  # noqa: E402
import validar_pull as vp  # noqa: E402
import mundo_mbt  # noqa: E402
import validar_coexistencia  # noqa: E402
from validar_coexistencia import dueno_turno, enviar_rafaga, esperar_pull_con_turno, pull_fondo  # noqa: E402

validar_coexistencia.RAFAGA = RAFAGA

INDIVIDUAL = "En la guía {guia} el peso correcto es {peso} kg"
MULTIPLE = "Agrega un adicional de ${monto} por espera a las guías {a} y {b}"
DATASET = "operacion/actual/analisis_completo_guias.csv"
EXCLUIR_LOCAL = ("Atlas/cache/instantanea_b1/", "Atlas/cache/vistas_previas_b1/", "Atlas/logs/", "Atlas/runtime/")
MEDICIONES: list[dict] = []


def sha(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def huellas(raiz: Path, excluir: tuple[str, ...] = ()) -> dict[str, str]:
    salida = {}
    for p in sorted(raiz.rglob("*")):
        rel = p.relative_to(raiz).as_posix()
        if p.is_file() and not any(rel.startswith(e) for e in excluir):
            try:
                salida[rel] = sha(p)
            except OSError as error:
                salida[rel] = f"ILEGIBLE {error}"
    return salida


def diferencias(a: dict, b: dict) -> list[str]:
    return sorted(r for r in set(a) | set(b) if a.get(r) != b.get(r))


def version_cloud(worker) -> int:
    return max((f["version"] for f in worker.tabla("estado_operativo_archivos")), default=0)


def foto(X, worker) -> dict:
    return {"D": huellas(X.D), "L": huellas(X.L), "local": huellas(X.local, EXCLUIR_LOCAL),
            "cloud": worker.vigentes(), "version": version_cloud(worker)}


def comparar(antes: dict, despues: dict) -> dict:
    cambios = {k: diferencias(antes[k], despues[k]) for k in ("D", "L", "local", "cloud")}
    return {"ok": not any(cambios.values()) and antes["version"] == despues["version"],
            "cambios": {k: c[:6] for k, c in cambios.items()}, "version": [antes["version"], despues["version"]]}


def atender(X, conversacion: str, texto: str, fase: str, tipo: str) -> dict:
    con_turno_antes = "sincronizar_mobile_cloud" in dueno_turno(X)
    t = time.monotonic()
    r = X.cdp(f"window.atlasAPI.b1Atender({json.dumps(conversacion)}, {json.dumps(texto)}).then(r => JSON.stringify(r))")
    segundos = round(time.monotonic() - t, 2)
    try:
        valor = json.loads(r.get("valor") or "null") or {}
    except ValueError:
        valor = {"crudo": (r.get("valor") or "")[:300]}
    fila = {"fase": fase, "tipo": tipo, "conversacion": conversacion, "texto": texto, "segundos": segundos,
            "ok": valor.get("ok"), "estado": valor.get("estado"), "codigo": valor.get("codigo"),
            "mensaje": str(valor.get("mensaje") or valor.get("error") or r.get("error") or "")[:300],
            "vista_previa": valor.get("vista_previa"), "tiempos_operacion": valor.get("tiempos_operacion"),
            "pull_con_turno_al_pedir": con_turno_antes,
            "pull_con_turno_al_responder": "sincronizar_mobile_cloud" in dueno_turno(X)}
    MEDICIONES.append(fila)
    print(json.dumps(fila, ensure_ascii=False), flush=True)
    return fila


def peso(raiz: Path, guia: str) -> str | None:
    texto = (raiz / DATASET).read_text(encoding="utf-8-sig")
    for fila in csv.DictReader(io.StringIO(texto), delimiter=";"):
        if fila.get("numero_guia") == guia:
            return fila.get("peso_kg")
    return None


def main() -> int:
    if v.MUNDO.exists():
        vi.borrar(v.MUNDO)
    v.MUNDO.mkdir(parents=True)
    worker = v.Worker(usuarios=[vp.CHOFER])
    X = None
    procesos: list[subprocess.Popen] = []
    resumen: dict = {"etiqueta": ETIQUETA, "commit": COMMIT, "rafaga": RAFAGA}
    try:
        assert worker.url.startswith("https://127.0.0.1:")
        origen = v.MUNDO / "origin.git"
        vi.git(v.MUNDO, "clone", "-q", "--bare", "--shared", str(v.MOTOR), str(origen))
        X = vi.Instalacion("x", worker, origen, COMMIT)
        resumen["asar"] = sha(X.app / "resources" / "app.asar")[:8]
        v.registrar("X instalado en el commit bajo prueba", vi.git(X.motor, "rev-parse", "HEAD").startswith(COMMIT), COMMIT)
        import shutil
        shutil.copytree(Path(vi.RAPIDOCR).parents[1], X.local / "Atlas" / "runtime" / "rapidocr")
        mundo_mbt.construir(X.D, PREVIAS)
        codigo, r, salida = X.preparar()
        v.registrar("raíz de trabajo preparada fuera de Drive", codigo == 0 and r and r["copiada"], r or salida)
        codigo, r, salida = X.py("-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(X.D), "--sembrar")
        v.registrar("custodia sembrada", codigo == 0 and r and r.get("sembrado"), r or salida)
        codigo, r, salida = X.pull()
        v.registrar("PULL inicial sin envíos (alinea y deja la marca local)", codigo == 0, r or salida[-800:])
        vp.jpeg = lambda marcador: mundo_mbt.imagen_guia(marcador.split("-")[-1])
        v.registrar("Desktop real abre leyendo Drive", X.abrir_desktop(), X.dir.name)

        # ------------------------------------------------------ A reposo
        antes = foto(X, worker)
        a1 = atender(X, "vp-a-ind", INDIVIDUAL.format(guia="800001", peso="12.450"), "A_reposo", "individual")
        a2 = atender(X, "vp-a-mul", MULTIPLE.format(monto="15.000", a="900001", b="900002"), "A_reposo", "multiple")
        v.registrar("A: vista previa individual y múltiple en reposo",
                    a1["estado"] == "PREVIEW_PENDIENTE" and a2["estado"] == "PREVIEW_PENDIENTE",
                    [(m["tipo"], m["estado"], m["segundos"], m["mensaje"][:120]) for m in (a1, a2)])
        generadas = foto(X, worker)
        v.registrar("A: generar vistas previas no modifica Drive, raíz de trabajo, carpeta local ni Cloud",
                    comparar(antes, generadas)["ok"], comparar(antes, generadas))
        c1 = atender(X, "vp-a-ind", "no", "A_cancelar", "cancelar")
        c2 = atender(X, "vp-a-mul", "no", "A_cancelar", "cancelar")
        v.registrar("A: cancelar descarta la propuesta", c1["estado"] == "CANCELADA" and c2["estado"] == "CANCELADA",
                    [(m["estado"], m["segundos"]) for m in (c1, c2)])
        canceladas = foto(X, worker)
        v.registrar("A: cancelar no modifica Drive, raíz de trabajo, carpeta local ni Cloud",
                    comparar(antes, canceladas)["ok"], comparar(antes, canceladas))
        almacen = X.local / "Atlas" / "cache" / "vistas_previas_b1"
        resumen["propuestas_tras_cancelar"] = sorted(p.name for p in almacen.rglob("*.json")) if almacen.is_dir() else []

        # ------------------------------------------------- B PULL ocupado
        rafaga = enviar_rafaga(worker, 900301)
        worker.avanzar(60)
        p = pull_fondo(X)
        procesos.append(p)
        v.registrar("B: PULL real toma el turno con la ráfaga de envíos", esperar_pull_con_turno(X, p))
        i = 0
        while p.poll() is None and i < 8 and "sincronizar_mobile_cloud" in dueno_turno(X):
            if i % 2 == 0:
                atender(X, f"vp-b-ind-{i}", INDIVIDUAL.format(guia=str(800010 + i), peso="12.450"), "B_pull_ocupado", "individual")
            else:
                atender(X, f"vp-b-mul-{i}", MULTIPLE.format(monto="15.000", a=str(800100 + i), b=str(800200 + i)),
                        "B_pull_ocupado", "multiple")
            i += 1
            time.sleep(2)
        ocupado = [m for m in MEDICIONES if m["fase"] == "B_pull_ocupado"]
        con_turno = [m for m in ocupado if m["pull_con_turno_al_pedir"]]
        v.registrar("B: vistas previas pedidas mientras PULL retiene el turno (individuales y múltiples)",
                    len(con_turno) >= 4 and {m["tipo"] for m in con_turno} == {"individual", "multiple"},
                    {"total": len(ocupado), "con_turno_pull": len(con_turno)})
        v.registrar("B: cada vista previa aparece sin esperar el turno de PULL",
                    bool(con_turno) and all(m["estado"] == "PREVIEW_PENDIENTE" and m["pull_con_turno_al_responder"]
                                            for m in con_turno),
                    [(m["tipo"], m["estado"], m["segundos"], m["pull_con_turno_al_responder"], m["mensaje"][:100])
                     for m in ocupado])
        v.registrar("B: las vistas previas declaran el estado confirmado leído (sin turno)",
                    bool(con_turno) and all((m["vista_previa"] or {}).get("origen") == "SIN_TURNO" for m in con_turno),
                    [m["vista_previa"] for m in ocupado][:4])
        p.wait(timeout=1800)
        ciclo = vi_ultimo_ciclo(X)
        v.registrar("B: el ciclo PULL termina sin excepción", ciclo and not ciclo["excepcion"], ciclo)
        resumen["pull_envios_procesados"] = ciclo

        # ------------------------------------------------- C confirmar con turno
        ind = next((m for m in ocupado if m["tipo"] == "individual"), None)
        mul = next((m for m in ocupado if m["tipo"] == "multiple"), None)
        if ind:
            guia = ind["texto"].split("guía ")[1].split(" ")[0]
            version = version_cloud(worker)
            r = atender(X, ind["conversacion"], "sí", "C_confirmar", "confirmar_individual")
            v.registrar("C: confirmar la vista previa individual aplica con turno",
                        r["estado"] == "EJECUTADA" and float(peso(X.L, guia) or 0) == 12450
                        and version_cloud(worker) > version,
                        {"estado": r["estado"], "peso_L": peso(X.L, guia), "version": [version, version_cloud(worker)],
                         "mensaje": r["mensaje"][:160]})
        if mul:
            version = version_cloud(worker)
            r = atender(X, mul["conversacion"], "sí", "C_confirmar", "confirmar_multiple")
            v.registrar("C: confirmar la vista previa múltiple aplica con turno",
                        r["estado"] == "EJECUTADA" and version_cloud(worker) > version,
                        {"estado": r["estado"], "version": [version, version_cloud(worker)], "mensaje": r["mensaje"][:160]})
        # Dos propuestas sobre el mismo valor: la segunda queda obsoleta.
        x = atender(X, "vp-c-x", INDIVIDUAL.format(guia="800002", peso="11.111"), "C_obsoleta", "individual")
        y = atender(X, "vp-c-y", INDIVIDUAL.format(guia="800002", peso="22.222"), "C_obsoleta", "individual")
        rx = atender(X, "vp-c-x", "sí", "C_obsoleta", "confirmar_individual")
        version = version_cloud(worker)
        foto_y = foto(X, worker)
        ry = atender(X, "vp-c-y", "sí", "C_obsoleta", "confirmar_obsoleta")
        v.registrar("C: datos cambiados → la propuesta obsoleta se rechaza y pide nueva vista previa",
                    x["estado"] == y["estado"] == "PREVIEW_PENDIENTE" and rx["estado"] == "EJECUTADA"
                    and ry["estado"] == "PREVIEW_OBSOLETO" and float(peso(X.L, "800002") or 0) == 11111,
                    {"x": rx["estado"], "y": ry["estado"], "mensaje_y": ry["mensaje"][:200], "peso_L": peso(X.L, "800002")})
        publicadas = sorted({(f["version"], f["ruta"]) for f in worker.tabla("estado_operativo_archivos")
                             if f["version"] > version})
        # Confirmar exige turno: tomar el lease deja su registro de relevo en la
        # carpeta local (no es dato operacional). Todo lo demás, idéntico.
        tras = foto(X, worker)
        for f in (foto_y, tras):
            f["local"].pop("Atlas/escritor_operativo_relevo.json", None)
        rechazo = comparar(foto_y, tras)
        v.registrar("C: el rechazo no publica ni modifica datos (D, L, local, Cloud)", rechazo["ok"],
                    {**rechazo, "publicadas": publicadas[:12]})
        # Otra sesión Desktop (relanzar) no confirma una propuesta ajena.
        z = atender(X, "vp-c-z", INDIVIDUAL.format(guia="800003", peso="13.000"), "C_sesion", "individual")
        X.cerrar_desktop()
        v.registrar("C: Desktop relanzado (sesión nueva)", X.abrir_desktop(), X.dir.name)
        peso_z = peso(X.L, "800003")
        rz = atender(X, "vp-c-z", "sí", "C_sesion", "confirmar_otra_sesion")
        v.registrar("C: una propuesta de otra sesión no se confirma",
                    z["estado"] == "PREVIEW_PENDIENTE" and rz["estado"] != "EJECUTADA" and peso(X.L, "800003") == peso_z,
                    {"z": z["estado"], "confirmar": rz["estado"], "mensaje": rz["mensaje"][:160]})
        dc = vi.drive_coherente(worker, X.D)
        v.registrar("C: Drive = estado confirmado", dc["ok"], dc)
        resumen["rafaga"] = rafaga
    finally:
        for p in procesos:
            if p.poll() is None:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        if X is not None:
            X.cerrar_desktop()
        worker.cerrar()
        tiempos = {}
        for fase in ("A_reposo", "A_cancelar", "B_pull_ocupado", "C_confirmar", "C_obsoleta"):
            for tipo in ("individual", "multiple", "cancelar", "confirmar_individual", "confirmar_multiple"):
                s = sorted(m["segundos"] for m in MEDICIONES if m["fase"] == fase and m["tipo"] == tipo)
                if s:
                    tiempos[f"{fase}/{tipo}"] = {"n": len(s), "min": s[0], "mediana": s[len(s) // 2], "max": s[-1]}
        resumen["tiempos"] = tiempos
        (v.SALIDA / f"validacion_vista_previa_b1_pull_{ETIQUETA}.json").write_text(
            json.dumps({**resumen, "mediciones": MEDICIONES, "checks": v.CHECKS}, ensure_ascii=False, indent=2),
            encoding="utf-8")
    fallas = [c for c in v.CHECKS if not c["ok"]]
    print(json.dumps(resumen.get("tiempos"), ensure_ascii=False), flush=True)
    print(f"{len(v.CHECKS) - len(fallas)}/{len(v.CHECKS)} checks aprobados", flush=True)
    return 1 if fallas else 0


def vi_ultimo_ciclo(X):
    from validar_coexistencia import ultimo_ciclo
    return ultimo_ciclo(X)


if __name__ == "__main__":
    if MODO == "cierre":
        import validar_cierre
        raise SystemExit(validar_cierre.main(sys.modules[__name__]))
    raise SystemExit(main())
