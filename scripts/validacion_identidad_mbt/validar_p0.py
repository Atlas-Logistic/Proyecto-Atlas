"""Validación de la activación de MBT con identidad en dos equipos (CASA y OFICINA). SOLO PRUEBA.

Reutiliza el arnés P0 (scripts/validacion_diario_remoto): cada equipo tiene
Motor = clon git real del commit validado, raíz publicada D ("Drive", protegida
por la guardia como G:), raíz de trabajo L y LOCALAPPDATA propios. Worker real
sobre D1/R2 en memoria con token de prueba y URL 127.0.0.1: nunca Cloud
productiva. Datos 100 % sintéticos (MBTMARCA). Contraseñas sintéticas por
stdin (el asistente las pide ocultas en consola).

  python validar_p0.py <cloud_dir> <salida_dir>

Verifica: preparar (propietario + admin.mbt) escribe el registro con el escritor
oficial en la raíz de trabajo y lo custodia; OFICINA lo recibe por la custodia
(PULL) y acepta la MISMA contraseña; activar exige Desktop que pida usuario,
comprueba la puerta y propaga la exigencia a OFICINA; procesos de sistema
(PULL) siguen sin sesión; el propietario no opera; reposición del
administrador; desactivar vuelve atrás; ningún secreto queda en disco.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

CLOUD, SALIDA = sys.argv[1], sys.argv[2]
VALIDACION = Path(__file__).resolve().parents[1] / "validacion_diario_remoto"
VACIO = Path(SALIDA) / "_sin_desktop"
VACIO.mkdir(parents=True, exist_ok=True)
sys.argv = [sys.argv[0], CLOUD, SALIDA, str(VACIO), str(VACIO)]
sys.path.insert(0, str(VALIDACION))
import validar as v  # noqa: E402
import validar_integral as vi  # noqa: E402
import mundo_mbt  # noqa: E402

PROPIETARIO, ADMIN, ADMIN2 = "propietario.atlas", "admin.mbt", "admin2.mbt"
# Sintéticas, sólo para esta prueba (nunca credenciales reales).
CLAVE_PROPIETARIO = "Prueba-Propietario-2026"
CLAVE_ADMIN = "Prueba-AdminMBT-2026"
CLAVE_ADMIN2 = "Prueba-AdminMBT2-2026"
REGISTRO = "catalogos_privados/desktop_usuarios.json"


def asistente(pc, *args: str, entrada: list[str] = (), asar: Path | None = None) -> tuple[int, dict | None, str]:
    env = {**pc.env, "ATLAS_DATA_DIR": str(pc.D), "ATLAS_CATALOGOS_DIR": str(pc.D / "catalogos_privados")}
    comando = [str(vi.VENV / "Scripts" / "python.exe"), "-B", "activacion_identidad_mbt.py", *args]
    if asar is not None:
        comando += ["--desktop-asar", str(asar)]
    r = subprocess.run(comando, cwd=pc.motor, env=env, input="".join(x + "\n" for x in entrada), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=900)
    linea = (r.stdout.strip().splitlines() or [""])[-1]
    try:
        return r.returncode, json.loads(linea), r.stderr[-2000:]
    except ValueError:
        return r.returncode, None, (r.stdout + r.stderr)[-2000:]


def motor(pc, script: str, *args: str, sesion: str | None = None, entrada: str | None = None) -> tuple[int, dict | None, str]:
    env = {**pc.env, "ATLAS_DATA_DIR": str(pc.D), "ATLAS_CATALOGOS_DIR": str(pc.D / "catalogos_privados")}
    env.pop("ATLAS_SESION", None)
    if sesion:
        env["ATLAS_SESION"] = sesion
    r = subprocess.run([str(vi.VENV / "Scripts" / "python.exe"), "-B", script, *args], cwd=pc.motor, env=env, input=entrada,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    lineas = [l for l in (r.stdout + "\n" + r.stderr).splitlines() if l.strip().startswith("{")]
    datos = None
    for linea in reversed(lineas):
        try:
            datos = json.loads(linea)
            break
        except ValueError:
            continue
    return r.returncode, datos, (r.stdout + r.stderr)[-1500:]


def registro(raiz: Path) -> dict | None:
    ruta = raiz.joinpath(*REGISTRO.split("/"))
    return json.loads(ruta.read_text(encoding="utf-8-sig")) if ruta.is_file() else None


def replicar_drive(desde, hacia) -> None:
    """Drive compartido: lo publicado (y Atlas_plataforma, hermana de la raíz) llega al otro equipo."""
    shutil.copytree(desde.dir / "Drive", hacia.dir / "Drive", dirs_exist_ok=True)


def secretos_en_disco(raiz: Path) -> list[str]:
    claves = [c.encode() for c in (CLAVE_PROPIETARIO, CLAVE_ADMIN, CLAVE_ADMIN2, "Prueba-Supervisor-2026", "Prueba-Supervisora-2026")]
    hallados = []
    for p in raiz.rglob("*"):
        if p.is_file() and p.stat().st_size < 50_000_000:
            try:
                datos = p.read_bytes()
            except OSError:
                continue
            if any(c in datos for c in claves):
                hallados.append(str(p))
    return hallados


def main() -> int:
    if v.MUNDO.exists():
        vi.borrar(v.MUNDO)
    v.MUNDO.mkdir(parents=True)
    worker = v.Worker()
    casa = oficina = None
    try:
        commit = vi.git(v.MOTOR, "rev-parse", "HEAD")
        origen = v.MUNDO / "origin.git"
        vi.git(v.MUNDO, "clone", "-q", "--bare", "--shared", str(v.MOTOR), str(origen))
        casa, oficina = vi.Instalacion("casa", worker, origen, commit), vi.Instalacion("oficina", worker, origen, commit)
        mundo_mbt.construir(casa.D, ["900001", "900002"])
        shutil.copytree(casa.D, oficina.D)
        for pc in (casa, oficina):
            codigo, r, salida = pc.preparar()
            v.registrar(f"{pc.nombre.upper()}: raíz de trabajo fuera de Drive", codigo == 0 and r and r["copiada"], r or salida)
        codigo, r, salida = casa.py("-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(casa.D), "--sembrar")
        v.registrar("CASA siembra la custodia", codigo == 0 and r and r.get("sembrado"), r or salida)
        asar_sin = v.MUNDO / "asar_sin_acceso" / "app.asar"
        asar_con = v.MUNDO / "asar_con_acceso" / "app.asar"
        for ruta, texto in ((asar_sin, b"main.js resolverArranque"), (asar_con, b"... configuracionExigidaPorEmpresa ...")):
            ruta.parent.mkdir(parents=True)
            ruta.write_bytes(texto)

        # ------------------------------------------------ 0. MBT intacta
        codigo, r, _ = motor(casa, "b1_consulta_cli.py", "--help")
        v.registrar("Sin registro: la puerta no cambia nada (consulta sin sesión pasa)", codigo == 0, codigo)
        codigo, r, salida = asistente(casa, "estado", asar=asar_con)
        v.registrar("estado: sin registro, sin propietario, sin exigencia", codigo == 0 and r and not r["registro_existe"]
                    and not r["plataforma_existe"] and r["exigir_identidad"] is False and r["escritor_cloud"]
                    and r["registro"].lower().startswith(str(casa.D).lower()), r or salida)

        # ------------------------------------------------ 1. preparar en CASA
        codigo, r, salida = asistente(casa, "preparar", entrada=["corta", CLAVE_PROPIETARIO, CLAVE_PROPIETARIO,
                                                                 CLAVE_PROPIETARIO, CLAVE_ADMIN, CLAVE_ADMIN])
        v.registrar("preparar rechaza la contraseña corta y la igual a la del propietario; crea propietario y admin.mbt",
                    codigo == 0 and r and r["hechos"] == ["PROPIETARIO_CREADO", "ADMINISTRADOR_CREADO", "INGRESO_ADMINISTRADOR_VERIFICADO"]
                    and r["exigir_identidad"] is False and "al menos 12" in salida and "distinta de la contraseña del propietario" in salida,
                    r or salida)
        reg = registro(casa.L)
        cuenta = next((u for u in (reg or {}).get("usuarios", []) if u["usuario"] == ADMIN), {})
        v.registrar("Registro en la raíz de TRABAJO: admin.mbt administrador_empresa, hash pbkdf2, auditoría del propietario",
                    cuenta.get("rol") == "administrador_empresa" and cuenta.get("password_hash", "").startswith("pbkdf2_sha256$")
                    and reg["exigir_identidad"] is False and reg["auditoria"][-1]["actor"] == f"plataforma:{PROPIETARIO}", reg)
        vig = worker.vigentes()
        v.registrar("Registro custodiado en Cloud (misma huella que la raíz de trabajo)",
                    vig.get(REGISTRO) == vi.sha(casa.L / REGISTRO), vig.get(REGISTRO))
        v.registrar("Drive de CASA recibe el registro confirmado (no escritura directa previa)",
                    vi.sha(casa.D / REGISTRO) == vig.get(REGISTRO), vi.sha(casa.D / REGISTRO))
        plataforma = casa.dir / "Drive" / "Atlas_plataforma" / "usuarios_plataforma.json"
        v.registrar("Propietario de Atlas fuera de la empresa, junto a la raíz COMPARTIDA (Drive)",
                    plataforma.is_file() and json.loads(plataforma.read_text(encoding="utf-8"))["usuarios"][0]["rol"]
                    == "superadministrador_atlas" and not (casa.dir / "Trabajo" / "Atlas_plataforma").exists(), str(plataforma))
        codigo, r, _ = asistente(casa, "preparar", entrada=[CLAVE_PROPIETARIO])
        v.registrar("preparar repetido: no crea un segundo administrador", codigo == 0 and r and r["hechos"] == ["ADMINISTRADOR_YA_EXISTIA"], r)

        # ------------------------------- 2. OFICINA recibe las credenciales
        replicar_drive(casa, oficina)
        codigo, r, salida = oficina.pull()
        v.registrar("PULL real de OFICINA (código 0) alinea su raíz de trabajo desde Cloud", codigo == 0, (r or {}).get("resultado") if r else salida)
        v.registrar("OFICINA lee el registro confirmado (Drive), sin configurar nada en el equipo",
                    vi.sha(oficina.D / REGISTRO) == worker.vigentes().get(REGISTRO), vi.sha(oficina.D / REGISTRO))
        codigo, r, _ = asistente(oficina, "verificar", "--usuario", ADMIN, entrada=[CLAVE_ADMIN])
        v.registrar("OFICINA acepta la contraseña de admin.mbt definida en CASA", codigo == 0 and r and r["rol"] == "administrador_empresa", r)
        codigo, r, _ = asistente(oficina, "verificar", "--usuario", ADMIN, entrada=["Otra-Clave-Erronea-1"])
        v.registrar("Contraseña errónea: denegada (77), sin detalle de cuál falló", codigo == 77 and r["codigo"] == "CREDENCIALES_INVALIDAS", r)

        # ------------------------------------------------ 3. activar en CASA
        codigo, r, _ = asistente(casa, "activar", "--confirmo", "ACTIVAR-IDENTIDAD-MBT", "--oficina-actualizada",
                                 entrada=[CLAVE_ADMIN], asar=asar_sin)
        v.registrar("activar se niega si el Desktop instalado no pide usuario (no deja a Javier fuera)",
                    codigo == 3 and r and "Desktop" in r["detalle"] and registro(casa.L)["exigir_identidad"] is False, r)
        codigo, r, _ = asistente(casa, "activar", "--confirmo", "ACTIVAR-IDENTIDAD-MBT", entrada=[CLAVE_ADMIN], asar=asar_con)
        v.registrar("activar exige confirmar que OFICINA está actualizada", codigo == 3 and "oficina" in r["detalle"].lower(), r)
        codigo, r, _ = asistente(casa, "activar", "--confirmo", "ACTIVAR-IDENTIDAD-MBT", "--oficina-actualizada",
                                 entrada=[CLAVE_PROPIETARIO], asar=asar_con, )
        v.registrar("El propietario no puede activar con su contraseña en admin.mbt", codigo == 77 and registro(casa.L)["exigir_identidad"] is False, r)
        codigo, r, salida = asistente(casa, "activar", "--confirmo", "ACTIVAR-IDENTIDAD-MBT", "--oficina-actualizada",
                                      entrada=[CLAVE_ADMIN], asar=asar_con)
        v.registrar("activar: exigencia activa y comprobada con la puerta real (sin sesión 77, con sesión 0)",
                    codigo == 0 and r and r["resultado"] == "ACTIVADA" and r["puerta"] == {"sin_sesion": 77, "con_sesion": 0}, r or salida)
        v.registrar("Exigencia custodiada en Cloud", vi.sha(casa.L / REGISTRO) == worker.vigentes().get(REGISTRO)
                    and registro(casa.L)["exigir_identidad"] is True)

        # --------------------------------- 4. operación con la exigencia
        codigo, r, _ = motor(casa, "b1_consulta_cli.py", "--help")
        v.registrar("CASA: proceso del Motor sin sesión → 77 SIN_SESION", codigo == 77 and r and r.get("error") == "SIN_SESION", r)
        codigo, r, _ = motor(casa, "usuarios_atlas.py", "iniciar-sesion", "--usuario", ADMIN, entrada=CLAVE_ADMIN + "\n")
        sesion_admin = (r or {}).get("sesion")
        v.registrar("CASA: admin.mbt inicia sesión en el Motor", codigo == 0 and bool(sesion_admin), {k: x for k, x in (r or {}).items() if k != "sesion"})
        codigo, r, _ = motor(casa, "b1_consulta_cli.py", "--help", sesion=sesion_admin)
        v.registrar("CASA: con la sesión del administrador el proceso pasa", codigo == 0, codigo)
        codigo, r, _ = motor(casa, "usuarios_atlas.py", "iniciar-sesion", "--usuario", PROPIETARIO, "--plataforma",
                             entrada=CLAVE_PROPIETARIO + "\n")
        sesion_prop = (r or {}).get("sesion")
        codigo, r, _ = motor(casa, "b1_consulta_cli.py", "--help", sesion=sesion_prop)
        v.registrar("Separación: el propietario de Atlas no opera MBT (77 PERMISO_DENEGADO)",
                    codigo == 77 and r and r.get("error") == "PERMISO_DENEGADO", r)
        codigo, r, _ = motor(casa, "usuarios_atlas.py", "crear", "--usuario", "otro.admin", "--nombre", "Otro", "--rol",
                             "administrador_empresa", sesion=sesion_prop, entrada="Prueba-Otro-Admin-2026\n")
        v.registrar("Separación: el propietario no crea otro administrador mientras admin.mbt esté activo",
                    codigo == 77 and r and r.get("codigo") == "PERMISO_DENEGADO", r)
        codigo, r, _ = motor(casa, "usuarios_atlas.py", "crear", "--usuario", "luis.sup", "--nombre", "Luis", "--rol",
                             "supervisor", sesion=sesion_admin, entrada="Prueba-Supervisor-2026\n")
        v.registrar("admin.mbt crea un supervisor de MBT (escritor oficial, custodia)", codigo == 0 and r and r.get("resultado") == "CREADO", r)
        codigo, r, salida = casa.pull()
        v.registrar("PULL real de CASA con la exigencia: proceso de sistema, código 0", codigo == 0, salida[-300:] if codigo else None)
        replicar_drive(casa, oficina)
        codigo, r, salida = oficina.pull()
        v.registrar("PULL real de OFICINA con la exigencia: código 0", codigo == 0, salida[-300:] if codigo else None)
        reg_oficina = registro(oficina.D)
        v.registrar("OFICINA recibe la exigencia y el supervisor por la custodia", reg_oficina["exigir_identidad"] is True
                    and any(u["usuario"] == "luis.sup" for u in reg_oficina["usuarios"]), [u["usuario"] for u in reg_oficina["usuarios"]])
        codigo, r, _ = motor(oficina, "b1_consulta_cli.py", "--help")
        v.registrar("OFICINA: sin sesión → 77", codigo == 77, r)
        codigo, r, _ = motor(oficina, "b1_consulta_cli.py", "--help", sesion=sesion_admin)
        v.registrar("OFICINA: una sesión abierta en CASA no vale en OFICINA (sesiones por equipo)", codigo == 77, r)
        codigo, r, _ = motor(oficina, "usuarios_atlas.py", "iniciar-sesion", "--usuario", ADMIN, entrada=CLAVE_ADMIN + "\n")
        sesion_oficina = (r or {}).get("sesion")
        codigo2, _r2, _ = motor(oficina, "b1_consulta_cli.py", "--help", sesion=sesion_oficina)
        v.registrar("OFICINA: admin.mbt ingresa con la misma contraseña y opera", codigo == 0 and codigo2 == 0, (codigo, codigo2))
        worker.avanzar(11 * 60)  # prioridad del último escritor (CASA) en el lease: 10 min
        codigo, r, _ = motor(oficina, "usuarios_atlas.py", "crear", "--usuario", "ana.sup", "--nombre", "Ana", "--rol",
                             "supervisor", sesion=sesion_oficina, entrada="Prueba-Supervisora-2026\n")
        usuarios_cloud = json.loads(__import__("validar_pull").descargar(worker, worker.vigentes()[REGISTRO]))["usuarios"]
        v.registrar("OFICINA escribe con su escritor oficial (turno alineado con Cloud): conserva luis.sup y agrega ana.sup",
                    codigo == 0 and {u["usuario"] for u in usuarios_cloud} >= {ADMIN, "luis.sup", "ana.sup"}, r)
        replicar_drive(oficina, casa)
        codigo, r, _ = motor(casa, "usuarios_atlas.py", "iniciar-sesion", "--usuario", "ana.sup", entrada="Prueba-Supervisora-2026\n")
        v.registrar("CASA reconoce a ana.sup (creada en OFICINA) en cuanto Drive la recibe", codigo == 0 and r and r.get("rol") == "supervisor",
                    {k: x for k, x in (r or {}).items() if k != "sesion"})
        codigo, r, _ = motor(casa, "usuarios_atlas.py", "cerrar-sesion", sesion=sesion_admin)
        codigo2, r2, _ = motor(casa, "b1_consulta_cli.py", "--help", sesion=sesion_admin)
        v.registrar("Cerrar sesión revoca en el acto (la misma sesión → 77)", codigo == 0 and r.get("cerrada") is True and codigo2 == 77, r2)

        # ------------------------- 5. recuperación: contraseña olvidada
        worker.avanzar(11 * 60)  # ahora la prioridad es de OFICINA (escribió ana.sup)
        codigo, r, salida = asistente(casa, "reponer-administrador", "--admin", ADMIN2, "--desactivar-anterior", ADMIN,
                                      "--nombre-admin", "Administrador MBT", entrada=[CLAVE_PROPIETARIO, CLAVE_ADMIN2, CLAVE_ADMIN2])
        v.registrar("Contraseña de admin.mbt olvidada: el propietario lo desactiva y crea admin2.mbt (verificado)",
                    codigo == 0 and r and r["hechos"] == [f"DESACTIVADO:{ADMIN}", f"CREADO:{ADMIN2}", "INGRESO_VERIFICADO"], r or salida)
        replicar_drive(casa, oficina)
        oficina.pull()
        codigo, r, _ = motor(oficina, "b1_consulta_cli.py", "--help", sesion=sesion_oficina)
        v.registrar("OFICINA: sesión de admin.mbt revocada tras recibir la desactivación (77 SESION_REVOCADA)",
                    codigo == 77 and r and r.get("error") == "SESION_REVOCADA", r)

        # ------------------------------------------------ 6. desactivar
        codigo, r, salida = asistente(casa, "desactivar", "--confirmo", "DESACTIVAR-IDENTIDAD-MBT", "--usuario", ADMIN2,
                                      entrada=[CLAVE_ADMIN2])
        v.registrar("desactivar (admin2.mbt): sin exigencia, la puerta deja pasar sin sesión",
                    codigo == 0 and r and r["resultado"] == "DESACTIVADA" and r["puerta_sin_sesion"] == 0, r or salida)
        replicar_drive(casa, oficina)
        codigo, r, _ = oficina.pull()
        codigo2, _r, _ = motor(oficina, "b1_consulta_cli.py", "--help")
        v.registrar("OFICINA vuelve a operar sin sesión tras recibir la desactivación", codigo == 0 and codigo2 == 0, (codigo, codigo2))
        sesion_dir = casa.local / "Atlas" / "identidad" / "sesiones"
        v.registrar("CASA y OFICINA: Drive coherente y registro idéntico al confirmado",
                    vi.sha(casa.D / REGISTRO) == vi.sha(oficina.D / REGISTRO) == worker.vigentes().get(REGISTRO))

        # ------------------------------------------------ 7. secretos
        hallados = [h for pc in (casa, oficina) for d in ("Drive", "Trabajo", "local") for h in secretos_en_disco(pc.dir / d)]
        v.registrar("Ninguna contraseña en disco (raíces, Drive, LOCALAPPDATA, logs, custodia local)", hallados == [], hallados)
        sesiones = list((casa.local / "Atlas" / "identidad" / "sesiones").glob("*.json"))
        v.registrar("Sesiones en disco sólo como huella sha256 (64 hex)", all(len(p.stem) == 64 for p in sesiones), len(sesiones))
        for pc in (casa, oficina):
            dc = vi.drive_coherente(worker, pc.D)
            v.registrar(f"Drive de {pc.nombre.upper()} = estado confirmado", dc["ok"], dc)
    finally:
        worker.cerrar()
    fallas = [c["check"] for c in v.CHECKS if not c["ok"]]
    resultado = {"commit": vi.git(v.MOTOR, "rev-parse", "HEAD"), "aprobadas": len(v.CHECKS) - len(fallas),
                 "total": len(v.CHECKS), "fallas": fallas, "verificaciones": v.CHECKS}
    (Path(SALIDA) / "resultado_p0.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"{resultado['aprobadas']}/{resultado['total']}", flush=True)
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
