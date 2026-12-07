"""P0 07/12: consultas B1 desde Desktop real mientras PULL tiene el escritor. SOLO PRUEBA.

Un equipo aislado X (mismo montaje que validar_coexistencia.py): Motor = clon
del commit indicado, Desktop = copia de un Atlas Viajes empaquetado (el
instalado = «antes», el candidato = «después»), raíz publicada D y de trabajo
L propias, LOCALAPPDATA propio, Worker real sobre D1/R2 en memoria en
127.0.0.1. Datos 100 % sintéticos (MBTMARCA). Ninguna credencial real.

  python validar.py <cloud_dir> <salida_dir> <desktop_app_dir> <commit> <etiqueta> [envios_por_ciclo]

A  Reposo: cada consulta B1 desde la ventana real (atlasAPI.b1Atender) se
   mide; D, L, la carpeta local (salvo la instantánea), Cloud y leases quedan
   byte a byte iguales.
B  PULL real toma el turno con una ráfaga Mobile (OCR real); mientras lo
   retiene, se repiten consultas B1 y se mide cada una. Con lectura
   confirmada, cada respuesta declara la versión leída y esa instantánea se
   compara archivo por archivo con lo que Cloud confirmó en esa versión.
C  PULL termina: la consulta ve la versión nueva (guía de la ráfaga) y Drive
   sigue siendo exactamente el estado confirmado.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

COMMIT, ETIQUETA = sys.argv[4], sys.argv[5]
RAFAGA = int(sys.argv[6]) if len(sys.argv) > 6 else 6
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

CONSULTAS = ["Datos de la guía 900001", "Datos del transporte 0000900002", "Muéstrame los choferes activos",
             "aprobaciones pendientes", "Cuántas revisiones pendientes hay"]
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


def cloud_en_version(worker, version: int) -> dict[str, str | None]:
    mejor: dict[str, tuple] = {}
    for f in worker.tabla("estado_operativo_archivos"):
        if f["version"] <= version and (f["ruta"] not in mejor or f["version"] > mejor[f["ruta"]][1]):
            mejor[f["ruta"]] = (f["sha256"], f["version"])
    return {r: s for r, (s, _v) in mejor.items()}


def version_cloud(worker) -> int:
    return max((f["version"] for f in worker.tabla("estado_operativo_archivos")), default=0)


def consultar(X, texto: str, fase: str) -> dict:
    t = time.monotonic()
    r = X.cdp(f"window.atlasAPI.b1Atender('b1-consulta-pull', {json.dumps(texto)}).then(r => JSON.stringify(r))")
    segundos = round(time.monotonic() - t, 2)
    try:
        valor = json.loads(r.get("valor") or "null") or {}
    except ValueError:
        valor = {"crudo": (r.get("valor") or "")[:300]}
    fila = {"fase": fase, "texto": texto, "segundos": segundos, "ok": valor.get("ok"), "estado": valor.get("estado"),
            "codigo": valor.get("codigo"), "mensaje": str(valor.get("mensaje") or valor.get("error") or r.get("error") or "")[:240],
            "lectura": valor.get("lectura"), "pull_con_turno": "sincronizar_mobile_cloud" in dueno_turno(X)}
    MEDICIONES.append(fila)
    print(json.dumps(fila, ensure_ascii=False), flush=True)
    return fila


def instantanea_coincide_con_cloud(X, worker, lectura: dict | None) -> dict:
    """La copia leída es exactamente lo que Cloud confirmó en esa versión."""
    if not lectura or lectura.get("origen") != "CONFIRMADA":
        return {"ok": False, "motivo": "sin lectura confirmada", "lectura": lectura}
    carpeta = X.local / "Atlas" / "cache" / "instantanea_b1" / "mbt" / f"v{lectura['version']}"
    registro = json.loads((carpeta / "instantanea.json").read_text(encoding="utf-8"))
    cloud = cloud_en_version(worker, lectura["version"])
    distintos = [r for r, s in registro["archivos"].items() if cloud.get(r) != s]
    faltan = [r for r, s in cloud.items() if s and r.rpartition("/")[0] in ("operacion/actual", "catalogos_privados")
              and r not in registro["archivos"]]
    alterados = [r for r, s in registro["archivos"].items() if sha(carpeta / "atlas" / r) != s]
    estado = json.loads((carpeta / "atlas" / "operacion/actual/estado_operacion.json").read_text(encoding="utf-8"))
    coherente = estado.get("dataset_sha256") == registro["archivos"]["operacion/actual/analisis_completo_guias.csv"]
    return {"ok": not distintos and not faltan and not alterados and coherente, "version": lectura["version"],
            "archivos": len(registro["archivos"]), "distintos": distintos[:5], "faltan": faltan[:5],
            "alterados": alterados[:5], "reporte_coherente": coherente}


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
        # Lo que hace cada PULL al empezar: alinear la raíz de trabajo y dejar
        # la marca local (manifiesto confirmado) del equipo.
        codigo, r, salida = X.pull()
        v.registrar("PULL inicial sin envíos (alinea y deja la marca local)", codigo == 0, r or salida[-800:])
        vp.jpeg = lambda marcador: mundo_mbt.imagen_guia(marcador.split("-")[-1])
        v.registrar("Desktop real abre leyendo Drive", X.abrir_desktop(), X.dir.name)

        # ------------------------------------------------------ A reposo
        excluir_local = ("Atlas/cache/instantanea_b1/", "Atlas/logs/", "Atlas/runtime/")
        antes = {"D": huellas(X.D), "L": huellas(X.L), "local": huellas(X.local, excluir_local),
                 "cloud": worker.vigentes(), "version": version_cloud(worker)}
        for texto in CONSULTAS:
            consultar(X, texto, "A_reposo_primera")
        for texto in CONSULTAS:
            consultar(X, texto, "A_reposo")
        despues = {"D": huellas(X.D), "L": huellas(X.L), "local": huellas(X.local, excluir_local),
                   "cloud": worker.vigentes(), "version": version_cloud(worker)}
        cambios = {k: diferencias(antes[k], despues[k]) for k in ("D", "L", "local", "cloud")}
        v.registrar("A: consultas B1 no modifican Drive, raíz de trabajo, carpeta local ni Cloud",
                    not any(cambios.values()) and antes["version"] == despues["version"],
                    {"cambios": {k: c[:5] for k, c in cambios.items()}, "version": [antes["version"], despues["version"]]})
        reposo = [m for m in MEDICIONES if m["fase"] == "A_reposo"]
        v.registrar("A: consultas en reposo responden", all(m["ok"] is not False and m["estado"] for m in reposo),
                    [(m["texto"], m["estado"], m["segundos"]) for m in reposo])

        # ------------------------------------------------- B PULL ocupado
        rafaga = enviar_rafaga(worker, 900301)
        worker.avanzar(60)
        p = pull_fondo(X)
        procesos.append(p)
        v.registrar("B: PULL real toma el turno con la ráfaga de envíos", esperar_pull_con_turno(X, p))
        verificaciones = []
        i = 0
        while p.poll() is None and i < 15:
            fila = consultar(X, CONSULTAS[i % len(CONSULTAS)], "B_pull_ocupado")
            if fila["lectura"]:
                verificaciones.append(instantanea_coincide_con_cloud(X, worker, fila["lectura"]))
            i += 1
            time.sleep(2)
        ocupado = [m for m in MEDICIONES if m["fase"] == "B_pull_ocupado"]
        con_turno = [m for m in ocupado if m["pull_con_turno"]]
        v.registrar("B: consultas emitidas mientras PULL retiene el turno", len(con_turno) >= 3,
                    {"total": len(ocupado), "con_turno_pull": len(con_turno)})
        v.registrar("B: cada consulta responde (sin error ni escritor ocupado)",
                    all(m["ok"] is not False and m["estado"] not in (None, "FALLIDA") and m["codigo"] != "ESTADO_NO_VERIFICADO"
                        and "ocupado" not in m["mensaje"].lower() for m in ocupado),
                    [(m["texto"], m["estado"], m["codigo"], m["segundos"]) for m in ocupado])
        resumen["verificaciones_cloud"] = verificaciones
        v.registrar("B: cada lectura es exactamente un estado confirmado en Cloud (versión declarada)",
                    bool(verificaciones) and len(verificaciones) == len(ocupado) and all(x["ok"] for x in verificaciones),
                    verificaciones[-3:])
        p.wait(timeout=1800)
        ciclo = vi_ultimo_ciclo(X)
        v.registrar("B: el ciclo PULL termina sin excepción", ciclo and not ciclo["excepcion"], ciclo)

        # ------------------------------------------------- C tras PULL
        # Las guías Mobile sintéticas se identifican por transporte (OCR sin número de guía).
        transporte = "0000" + rafaga[0].split("-")[-1]
        fila = consultar(X, f"Datos del transporte {transporte}", "C_tras_pull")
        v.registrar("C: tras PULL la consulta ve el transporte nuevo de la ráfaga", fila["estado"] == "FICHA", fila)
        if fila["lectura"]:
            final = instantanea_coincide_con_cloud(X, worker, fila["lectura"])
            v.registrar("C: la lectura es la última versión confirmada en Cloud",
                        final["ok"] and fila["lectura"]["version"] == version_cloud(worker),
                        {**final, "version_cloud": version_cloud(worker)})
        dc = vi.drive_coherente(worker, X.D)
        v.registrar("C: Drive = estado confirmado", dc["ok"], dc)
    finally:
        for p in procesos:
            if p.poll() is None:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        if X is not None:
            X.cerrar_desktop()
        worker.cerrar()
        tiempos = {}
        for fase in ("A_reposo_primera", "A_reposo", "B_pull_ocupado", "C_tras_pull"):
            s = sorted(m["segundos"] for m in MEDICIONES if m["fase"] == fase)
            if s:
                tiempos[fase] = {"n": len(s), "min": s[0], "mediana": s[len(s) // 2], "max": s[-1]}
        resumen["tiempos"] = tiempos
        (v.SALIDA / f"validacion_consulta_b1_pull_{ETIQUETA}.json").write_text(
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
    raise SystemExit(main())
