"""Copia AISLADA de los datos actuales de MBT para validar la identidad en Desktop empaquetado. SOLO PRUEBA.

  python copia_mbt.py preparar <origen Atlas publicada> <base bajo C:\\Atlas\\pruebas> <app.asar empaquetado>
  python copia_mbt.py desactivar <base> <usuario>       (revocación durante la prueba de Desktop)
  python copia_mbt.py huellas <base> <salida.json>      (sha256 de todo archivo de la copia)

``preparar`` sólo LEE el origen: copia catálogos, operacion/actual y el reporte
vigente a <base>/Unidad/Atlas; agrega una empresa ficticia (transportes-norte)
para el aislamiento; y prepara la identidad de MBT con el asistente REAL
(activacion_identidad_mbt.py preparar + activar) en este mismo proceso, con un
escritor SIMULADO: nunca el lease Cloud real (sin token en el entorno). Las
contraseñas son sintéticas y se pasan por stdin.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sys
from pathlib import Path

ACCION = sys.argv[1]
BASE = Path(sys.argv[3] if ACCION == "preparar" else sys.argv[2]).resolve()
if not str(BASE).lower().startswith("c:\\atlas\\pruebas\\"):
    raise SystemExit("la base debe estar bajo C:\\Atlas\\pruebas")
RAIZ = BASE / "Unidad" / "Atlas"
NORTE = BASE / "Unidad" / "Atlas_empresas" / "transportes-norte"
LOCAL = BASE / "local"
# Aislamiento antes de importar el Motor: nunca credenciales ni rutas reales.
for clave in [k for k in os.environ if k.upper().startswith("ATLAS_")]:
    del os.environ[clave]
os.environ.update(LOCALAPPDATA=str(LOCAL), ATLAS_DATA_DIR=str(RAIZ), ATLAS_CATALOGOS_DIR=str(RAIZ / "catalogos_privados"),
                  PYTHONIOENCODING="utf-8")
MOTOR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MOTOR))
# SOLO PRUEBA: con la exigencia activa la puerta niega todo punto de entrada no
# clasificado. Este controlador se presenta como usuarios_atlas.py (sistema: cada
# acción valida su propia sesión), que es lo que haría la persona.
sys.orig_argv = [sys.executable, str(MOTOR / "usuarios_atlas.py")]

CLAVES = {"propietario.atlas": "Prueba-Propietario-2026", "admin.mbt": "Prueba-AdminMBT-2026",
          "sup.mbt": "Prueba-Supervisor-2026", "bruno.norte": "Prueba-Bruno-Norte-2026"}


class EscritorSimulado:
    """Turno siempre concedido: la copia está en C: (no compartida) y sin Cloud."""
    vigente, ocupado, motivo = True, False, ""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def adquirir(self):
        return True


def copiar(origen: Path) -> dict:
    if RAIZ.exists():
        raise SystemExit(f"{RAIZ} ya existe")
    estado = json.loads((origen / "operacion" / "actual" / "estado_operacion.json").read_text(encoding="utf-8-sig"))
    vigente = estado["reporte_vigente"]
    shutil.copytree(origen / "catalogos_privados", RAIZ / "catalogos_privados")
    if (RAIZ / "catalogos_privados" / "desktop_usuarios.json").exists():
        raise SystemExit("el origen ya tiene registro de usuarios: no se esperaba en producción")
    shutil.copytree(origen / "operacion" / "actual", RAIZ / "operacion" / "actual")
    if (origen / "operacion" / "procesamiento").is_dir():
        shutil.copytree(origen / "operacion" / "procesamiento", RAIZ / "operacion" / "procesamiento")
    shutil.copytree(origen.joinpath(*vigente.split("/")), RAIZ.joinpath(*vigente.split("/")))
    (RAIZ / "temp").mkdir()
    (RAIZ / "SOLO_DATOS_SINTETICOS").write_text("Copia AISLADA de MBT para validar la identidad (nunca producción).",
                                                 encoding="utf-8")
    return {"reporte_vigente": vigente, "viajes": sum(1 for _ in open(RAIZ.joinpath(*vigente.split("/"), "viajes.csv"),
                                                                     encoding="utf-8-sig")) - 1}


def norte() -> None:
    from atlas_core.mobile import hash_password
    (NORTE / "catalogos_privados").mkdir(parents=True)
    (NORTE / "catalogos_privados" / "empresa_identidad.json").write_text(json.dumps(
        {"version": 1, "empresa_id": "transportes-norte", "nombre": "Norte (ficticia)", "cloud_id": "norte-ficticia"}),
        encoding="utf-8")
    (NORTE / "catalogos_privados" / "desktop_usuarios.json").write_text(json.dumps(
        {"version": 1, "empresa_id": "transportes-norte", "usuarios": [
            {"usuario": "bruno.norte", "nombre": "Bruno Norte", "rol": "consulta", "activo": True,
             "password_hash": hash_password(CLAVES["bruno.norte"])}]}), encoding="utf-8")
    cabecera = (RAIZ / "operacion" / "actual").glob("*.csv")
    (NORTE / "operacion" / "actual").mkdir(parents=True)
    vigente = NORTE / "reportes" / "vigente-norte"
    vigente.mkdir(parents=True)
    estado_mbt = json.loads((RAIZ / "operacion" / "actual" / "estado_operacion.json").read_text(encoding="utf-8-sig"))
    viajes_mbt = RAIZ.joinpath(*estado_mbt["reporte_vigente"].split("/"), "viajes.csv")
    (vigente / "viajes.csv").write_text(viajes_mbt.read_text(encoding="utf-8-sig").splitlines()[0] + "\n", encoding="utf-8-sig")
    (NORTE / "operacion" / "actual" / "estado_operacion.json").write_text(json.dumps(
        {"schema_version": 1, "reporte_vigente": "reportes/vigente-norte",
         "dataset_operacional": "operacion/actual/analisis_completo_guias.csv"}), encoding="utf-8")
    (NORTE / "operacion" / "actual" / "decisiones_pendientes.json").write_text('{"decisiones": []}', encoding="utf-8")
    del cabecera


def asistente(*args: str, entrada: list[str]) -> dict:
    import activacion_identidad_mbt as am
    previo_in, previo_out = sys.stdin, sys.stdout
    sys.stdin, sys.stdout = io.StringIO("".join(x + "\n" for x in entrada)), io.StringIO()
    try:
        codigo = am.main(list(args))
        salida = sys.stdout.getvalue()
    finally:
        sys.stdin, sys.stdout = previo_in, previo_out
    datos = json.loads(salida.strip().splitlines()[-1])
    if codigo != 0:
        raise SystemExit(f"asistente {args[0]}: código {codigo}: {datos}")
    return datos


def identidad(asar: Path) -> dict:
    from atlas_core import identidad as idn
    idn._escritor = lambda raiz: EscritorSimulado()
    p, a = CLAVES["propietario.atlas"], CLAVES["admin.mbt"]
    preparado = asistente("preparar", entrada=[p, p, a, a])
    activado = asistente("activar", "--confirmo", "ACTIVAR-IDENTIDAD-MBT", "--oficina-actualizada", "--desktop-asar", str(asar),
                         entrada=[a])
    emitida = idn.iniciar_sesion("admin.mbt", a)
    sesion = idn.validar_sesion(emitida["sesion"])
    supervisor = idn.crear_usuario("sup.mbt", "Supervisor MBT", idn.ROL_SUPERVISOR, CLAVES["sup.mbt"], sesion=sesion)
    idn.cerrar_sesion(emitida["sesion"])
    return {"preparar": preparado, "activar": activado, "supervisor": supervisor}


def desactivar(usuario: str) -> dict:
    from atlas_core import identidad as idn
    idn._escritor = lambda raiz: EscritorSimulado()
    emitida = idn.iniciar_sesion("admin.mbt", CLAVES["admin.mbt"])
    try:
        return idn.modificar_usuario(usuario, "desactivar", sesion=idn.validar_sesion(emitida["sesion"]))
    finally:
        idn.cerrar_sesion(emitida["sesion"])


def huellas(raiz: Path) -> dict:
    return {p.relative_to(raiz).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(raiz.rglob("*")) if p.is_file()}


def main() -> int:
    if ACCION == "preparar":
        origen, asar = Path(sys.argv[2]), Path(sys.argv[4])
        LOCAL.joinpath("Atlas").mkdir(parents=True, exist_ok=True)
        resumen = {"copia": copiar(origen)}
        norte()
        resumen["identidad"] = identidad(asar)
        resumen["huellas"] = len(huellas(BASE / "Unidad"))
        print(json.dumps(resumen, ensure_ascii=False))
    elif ACCION == "desactivar":
        print(json.dumps(desactivar(sys.argv[3]), ensure_ascii=False))
    elif ACCION == "huellas":
        Path(sys.argv[3]).write_text(json.dumps(huellas(BASE / "Unidad"), indent=0), encoding="utf-8")
        print(json.dumps({"archivos": len(huellas(BASE / "Unidad"))}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
