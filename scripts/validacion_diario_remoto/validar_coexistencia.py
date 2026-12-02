"""Validación P0 coexistencia Desktop-PULL con componentes REALES. SOLO PRUEBA.

Un equipo aislado X: Motor = clon git del commit indicado (.venv del Motor
instalado), Desktop = copia del Atlas Viajes instalado (Electron real por
CDP), raíz publicada D y raíz de trabajo L propias, LOCALAPPDATA propio.
Worker real (commit desplegado) sobre D1/R2 en memoria, token de prueba
y URL 127.0.0.1: nunca Cloud productiva. Datos 100 % sintéticos (MBTMARCA).

  python validar_coexistencia.py <cloud_dir> <salida_dir> <desktop_base> <commit> [envios_por_ciclo]

E1  PULL real (lanzador pull_pc_nuevo.ps1) procesa una ráfaga de envíos
    Mobile con OCR real y retiene el turno; mientras tanto, desde la
    ventana real: corrección B1 individual (vista previa + "sí").
E2  Otra ráfaga; mientras PULL la procesa, ingreso manual de una guía
    desde la ventana real (atlasAPI.procesarImagenes).
E3  Ciclos PULL hasta vaciar la cola: cada envío confirmado una vez, cada
    guía una vez en el dataset confirmado, la corrección y el ingreso
    manual publicados, Drive = estado confirmado.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

COMMIT = sys.argv[4]
RAFAGA = int(sys.argv[5]) if len(sys.argv) > 5 else 6
# Tamaño de CASA (921 filas el 01/12): la regeneración del reporte por envío
# dura lo mismo que en producción.
PREVIAS = [str(800000 + i) for i in range(900)] + ["900001", "900002"]
sys.argv = sys.argv[:4] + [str(Path(sys.argv[2]) / "_sin_paquetes")]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar as v  # noqa: E402
import validar_integral as vi  # noqa: E402
import validar_pull as vp  # noqa: E402
import mundo_mbt  # noqa: E402

DATASET = v.DATASET
TIEMPOS: dict = {}


def pull_fondo(pc: vi.Instalacion) -> subprocess.Popen:
    """Como la tarea programada (lanzador real), en segundo plano."""
    from datetime import datetime, timedelta, timezone
    autorizacion = pc.local / "Atlas" / "pull_autorizacion.json"
    autorizacion.write_text(json.dumps({"autor": "Javier", "exclusividad_verificada": True, "modo": "temporal",
                                        "habilitada": True, "revocada": False,
                                        "vence_utc": (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()}),
                            encoding="utf-8")
    env = {k: val for k, val in pc.env.items() if k not in ("ATLAS_DATA_DIR", "ATLAS_CATALOGOS_DIR", "PYTHONPATH")}
    return subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                             str(pc.motor / "scripts" / "pull_pc_nuevo.ps1"), "-Config", str(pc.config_operacion),
                             "-Autorizacion", str(autorizacion)], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def ultimo_ciclo(pc: vi.Instalacion) -> dict | None:
    carpeta = pc.local / "Atlas" / "logs" / "pull_ciclos"
    archivos = sorted(carpeta.glob("pull_*.log"), key=lambda p: p.stat().st_mtime) if carpeta.is_dir() else []
    if not archivos:
        return None
    texto = archivos[-1].read_text(encoding="utf-8", errors="replace")
    inicio = texto.find("\n{")
    datos = None
    if inicio >= 0:
        try:
            datos = json.JSONDecoder().raw_decode(texto[inicio + 1:])[0]
        except ValueError:
            datos = None
    fin = "### FIN" in texto
    codigo = None
    if fin:
        try:
            codigo = json.loads(texto.split("### FIN", 1)[1].strip().splitlines()[0]).get("codigo")
        except (ValueError, IndexError):
            codigo = None
    return {"archivo": archivos[-1].name, "resultado": datos, "codigo": codigo, "excepcion": "### EXCEPCION" in texto}


def dueno_turno(pc: vi.Instalacion) -> str:
    """Proceso que posee el turno local (el archivo guarda su línea de comando)."""
    for archivo in (pc.local / "Atlas" / "cache" / "exclusion_local").glob("turno_*.lock"):
        try:
            texto = archivo.read_bytes()[:4096].decode("utf-8", "replace")
        except OSError:
            continue
        if texto.strip():
            return texto
    return ""


def esperar_pull_con_turno(pc: vi.Instalacion, proceso: subprocess.Popen, limite: float = 240) -> bool:
    fin = time.monotonic() + limite
    while time.monotonic() < fin and proceso.poll() is None:
        if "sincronizar_mobile_cloud" in dueno_turno(pc):
            return True
        time.sleep(0.5)
    return False


def envios_cloud(worker) -> dict[str, dict]:
    return {f["envio_id"]: f for f in worker.tabla("envios_cloud")}


def transportes_confirmados(worker) -> list[str]:
    return [f["numero_transporte"] for f in vi.filas(vp.descargar(worker, worker.vigentes()[DATASET]))]


def enviar_rafaga(worker, inicio: int) -> list[str]:
    ids = [f"envio-{inicio + i}" for i in range(RAFAGA)]
    for envio_id in ids:
        if vp.enviar_mobile(worker, envio_id) != 200:
            raise RuntimeError("envío Mobile rechazado: " + envio_id)
    return ids


def main() -> int:
    if v.MUNDO.exists():
        vi.borrar(v.MUNDO)
    v.MUNDO.mkdir(parents=True)
    worker = v.Worker(usuarios=[vp.CHOFER])
    X = None
    procesos: list[subprocess.Popen] = []
    try:
        assert worker.url.startswith("https://127.0.0.1:")
        origen = v.MUNDO / "origin.git"
        vi.git(v.MUNDO, "clone", "-q", "--bare", "--shared", str(v.MOTOR), str(origen))
        X = vi.Instalacion("x", worker, origen, COMMIT)
        v.registrar("X instalado en el commit bajo prueba", vi.git(X.motor, "rev-parse", "HEAD").startswith(COMMIT), COMMIT)
        # Runtime RapidOCR del ingreso manual: COPIA real (como en CASA). Un
        # junction cambiaría la ruta resuelta y la auditoría de Desktop, que
        # compara el intérprete exacto, rechazaría el worker OCR.
        import shutil
        shutil.copytree(Path(vi.RAPIDOCR).parents[1], X.local / "Atlas" / "runtime" / "rapidocr")
        mundo_mbt.construir(X.D, PREVIAS)
        codigo, r, salida = X.preparar()
        v.registrar("raíz de trabajo preparada fuera de Drive", codigo == 0 and r and r["copiada"], r or salida)
        codigo, r, salida = X.py("-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(X.D), "--sembrar")
        v.registrar("custodia sembrada", codigo == 0 and r and r.get("sembrado"), r or salida)
        vp.jpeg = lambda marcador: mundo_mbt.imagen_guia(marcador.split("-")[-1])
        v.registrar("Desktop real abre leyendo Drive", X.abrir_desktop(), X.dir.name)

        # ------------------------------------------- E1 B1 durante PULL largo
        rafaga1 = enviar_rafaga(worker, 900301)
        worker.avanzar(60)
        p = pull_fondo(X)
        procesos.append(p)
        v.registrar("E1: PULL real toma el turno con la ráfaga de envíos", esperar_pull_con_turno(X, p))
        t = time.monotonic()
        prev = X.cdp("window.atlasAPI.b1Atender('coex-peso', 'En la guía 900001 el peso correcto es 12.450 kg')")
        TIEMPOS["b1_vista_previa_s"] = round(time.monotonic() - t, 1)
        pv = prev.get("valor") or {}
        t = time.monotonic()
        conf = X.cdp("window.atlasAPI.b1Atender('coex-peso', 'sí')")
        TIEMPOS["b1_confirmacion_s"] = round(time.monotonic() - t, 1)
        cv = conf.get("valor") or {}
        TIEMPOS["e1_pull_vivo_tras_b1"] = p.poll() is None
        v.registrar("E1: B1 desde la ventana real responde sin error del escritor",
                    pv.get("ok") is not False and cv.get("ok") is not False and "ocupado" not in json.dumps([pv, cv]).lower(),
                    {"vista_previa": json.dumps(pv, ensure_ascii=False)[:700], "confirmacion": json.dumps(cv, ensure_ascii=False)[:700],
                     "tiempos": dict(TIEMPOS)})
        p.wait(timeout=1800)
        ciclo1 = ultimo_ciclo(X)
        v.registrar("E1: el ciclo PULL termina sin excepción", ciclo1 and not ciclo1["excepcion"], ciclo1)
        peso = next((f["peso_kg"] for f in vi.filas(vp.descargar(worker, worker.vigentes()[DATASET]))
                     if f["numero_guia"] == "900001"), None)
        v.registrar("E1: corrección B1 confirmada en Cloud (peso 12450)", peso == "12450", peso)

        # ---------------------------------- E2 ingreso manual durante PULL largo
        entrada = v.SALIDA / "entrada_manual"
        entrada.mkdir(parents=True, exist_ok=True)
        manual = entrada / "900401.jpg"
        manual.write_bytes(mundo_mbt.imagen_guia("900401"))
        rafaga2 = enviar_rafaga(worker, 900501)
        worker.avanzar(60)
        p = pull_fondo(X)
        procesos.append(p)
        v.registrar("E2: PULL real toma el turno con otra ráfaga", esperar_pull_con_turno(X, p))
        t = time.monotonic()
        ing = X.cdp(f"window.atlasAPI.procesarImagenes([{json.dumps(str(manual))}]).then(r => JSON.stringify(r))")
        TIEMPOS["ingreso_manual_s"] = round(time.monotonic() - t, 1)
        TIEMPOS["e2_pull_vivo_tras_ingreso"] = p.poll() is None
        v.registrar("E2: ingreso manual desde la ventana real termina sin error del escritor",
                    not ing.get("error") and '"ok":true' in (ing.get("valor") or ""),
                    {"respuesta": (ing.get("valor") or ing.get("error") or "")[:900], "segundos": TIEMPOS["ingreso_manual_s"]})
        p.wait(timeout=1800)
        ciclo2 = ultimo_ciclo(X)
        v.registrar("E2: el ciclo PULL termina sin excepción", ciclo2 and not ciclo2["excepcion"], ciclo2)

        # ---------------------------- E3 drenaje, persistencia y duplicados
        esperados = set(rafaga1) | set(rafaga2)
        for _ in range(8):
            estados = envios_cloud(worker)
            if all(estados.get(e, {}).get("consumo_estado") == "COMPLETADO" for e in esperados):
                break
            worker.avanzar(15 * 60)  # vencen leases de envíos que quedaron sin confirmar
            codigo, r, salida = X.pull()
        estados = envios_cloud(worker)
        no_completos = {e: estados.get(e, {}).get("consumo_estado") for e in esperados
                        if estados.get(e, {}).get("consumo_estado") != "COMPLETADO"}
        v.registrar("E3: todos los envíos Mobile confirmados en Cloud", not no_completos, no_completos)
        guias = transportes_confirmados(worker)
        esperadas = ["0000" + g for g in [e.split("-")[-1] for e in sorted(esperados)] + PREVIAS + ["900401"]]
        faltan = [g for g in esperadas if g not in guias]
        duplicadas = sorted({g for g in guias if g and g != "No encontrado" and guias.count(g) > 1})
        v.registrar("E3: cada guía (Mobile, manual y previas) una sola vez en el dataset confirmado",
                    not faltan and not duplicadas, {"faltan": faltan, "duplicadas": duplicadas, "total": len(guias)})
        peso = next((f["peso_kg"] for f in vi.filas(vp.descargar(worker, worker.vigentes()[DATASET]))
                     if f["numero_guia"] == "900001"), None)
        v.registrar("E3: la corrección B1 persiste tras los ciclos PULL posteriores", peso == "12450", peso)
        X.refrescar()
        datos = X.datos_desktop()
        v.registrar("E3: Desktop muestra la guía manual y la corrección", "0000900401" in datos and "12450" in datos)
        dc = vi.drive_coherente(worker, X.D)
        v.registrar("E3: Drive = estado confirmado", dc["ok"], dc)
    finally:
        for p in procesos:
            if p.poll() is None:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        if X is not None:
            X.cerrar_desktop()
        worker.cerrar()
        (v.SALIDA / "validacion_coexistencia.json").write_text(
            json.dumps({"commit": COMMIT, "rafaga": RAFAGA, "tiempos": TIEMPOS, "checks": v.CHECKS},
                       ensure_ascii=False, indent=2), encoding="utf-8")
    fallas = [c for c in v.CHECKS if not c["ok"]]
    print(f"{len(v.CHECKS) - len(fallas)}/{len(v.CHECKS)} checks aprobados", flush=True)
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
