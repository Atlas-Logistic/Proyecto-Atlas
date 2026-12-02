"""Verificación de custodia del preflight P0, SOLO LECTURA, con el código del Motor DESTINO.

Se ejecuta con el ``atlas_core`` del commit que se va a instalar (``--codigo``), no
con el del Motor instalado: un Motor anterior a P0.1 no conoce los diarios y los
cuenta como archivos distintos. Sólo lee Cloud (manifiesto y objetos por huella) y
la raíz local; no toma lease ni escribe.

LISTO (código 0) exige, sobre UNA misma versión del manifiesto:
  - 0 archivos operacionales distintos (``verificar_sin_escribir`` del Motor destino);
  - sin turno local sin confirmar (``pendiente.json``);
  - ningún diario abierto en Cloud, salvo el diario ACEPTADO, identificado por ruta
    exacta y SHA-256 completo, y sólo si sigue intacto (misma huella, contenido
    íntegro), no vigente, sin recuperaciones encadenadas y clasificado en revisión
    PERMANENTE por las mismas reglas de ``recuperar_turno`` (todos sus bloqueos en
    ``BLOQUEOS_PERMANENTES``). Un diario así nunca se recuperará solo: la migración
    no lo toca y el PULL lo deja en revisión.
Cualquier otra situación (otro diario, otra huella, diario aceptado ya cerrado o
recuperable, manifiesto cambiando, error de lectura) es NO LISTO (código 1).

Salida: una línea JSON con el detalle.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def clasificar_diario(ec, rel: str, sha: str, version: int, remoto: dict, version_publicacion: int, descargar) -> dict:
    """Bloqueos que ``recuperar_turno`` (Motor destino) daría a este diario, sin
    lease ni copia local. Lanza ``ec.EstadoNoVerificado`` si el diario no es íntegro."""
    diario = ec.interpretar_diario(rel, descargar(sha), sha)
    bloqueos: list[str] = []
    if diario["formato"] != ec.FORMATO_DIARIO:
        bloqueos.append("DIARIO_SIN_CONTENIDO")
    else:
        if diario["version_base"] > version:
            bloqueos.append("VERSION_INCOMPATIBLE")
        if diario["pendientes"]:
            bloqueos.append("CONTENIDO_NO_CUSTODIADO")
        contenido, base = diario["contenido"], diario["huellas_base"]
        actuales = ec.operacionales(remoto)
        if any(contenido.get(r, "ausente") != s and actuales.get(r) != s for r, s in diario["recuperacion"].items()):
            bloqueos.append("RECUPERACION_INTERRUMPIDA")
        for r in diario["rutas"]:
            actual = actuales.get(r)
            if not (r in contenido and actual == contenido[r]) and actual != base[r]:
                bloqueos.append("VERSION_POSTERIOR")
                break
    return {"diario": diario, "bloqueos": bloqueos, "vigente": int(version_publicacion) == int(version)}


def evaluar(ec, *, verificacion: dict, datos: dict, descargar, pendientes_locales: list[str],
            diario_aceptado: str = "", sha_aceptado: str = "") -> dict:
    """Decisión pura: ``verificacion`` es la salida de ``verificar_sin_escribir`` y
    ``datos`` el manifiesto leído después; ambos deben ser la misma versión."""
    fallas: list[str] = []
    version = int(datos.get("version", -1))
    if int(verificacion.get("version", -2)) != version:
        fallas.append(f"El manifiesto Cloud cambió durante la verificación ({verificacion.get('version')} -> {version})")
    if verificacion.get("distintos") != 0:
        fallas.append(f"Custodia con {verificacion.get('distintos')} archivo(s) operacionales distintos de Cloud: {verificacion.get('ejemplos')}")
    for p in pendientes_locales:
        fallas.append(f"Turno local sin confirmar: {p}")
    remoto = {r: s for r, s, _v in datos.get("archivos", [])}
    vpub = {r: v for r, _s, v in datos.get("archivos", [])}
    abiertos = sorted(r for r, s in remoto.items() if s and r.startswith(ec.CARPETA_DIARIOS + "/"))
    if sorted(verificacion.get("diarios_abiertos") or []) != abiertos:
        fallas.append("Los diarios abiertos difieren entre lecturas del manifiesto")
    aceptado = None
    if diario_aceptado or sha_aceptado:
        if not (diario_aceptado.startswith(ec.CARPETA_DIARIOS + "/") and SHA_RE.match(sha_aceptado or "")):
            fallas.append("Excepción mal formada: requiere ruta de diario exacta y SHA-256 completo (64 hex minúsculas)")
            diario_aceptado = sha_aceptado = ""
        elif diario_aceptado not in abiertos:
            fallas.append(f"El diario aceptado {diario_aceptado} ya no está abierto en Cloud: la excepción no aplica, revisar")
    for rel in abiertos:
        if not diario_aceptado or rel != diario_aceptado:
            fallas.append(f"Diario abierto en Cloud no aceptado: {rel}")
            continue
        if remoto[rel] != sha_aceptado:
            fallas.append(f"El diario aceptado cambió: huella {remoto[rel]} (se aceptó {sha_aceptado})")
            continue
        try:
            c = clasificar_diario(ec, rel, remoto[rel], version, remoto, vpub[rel], descargar)
        except Exception as error:  # noqa: BLE001 - ilegible, corrupto o Cloud caído: falla cerrado
            fallas.append(f"Diario aceptado no verificable: {type(error).__name__}: {error}")
            continue
        d = c["diario"]
        aceptado = {"ruta": rel, "sha256": remoto[rel], "escritor_id": d["escritor_id"], "epoca": d["epoca"],
                    "version_base": d["version_base"], "version_publicacion": vpub[rel], "bloqueos": c["bloqueos"]}
        if c["vigente"]:
            fallas.append("El diario aceptado está vigente (nadie confirmó después): no es un turno superado")
        if d.get("cierra") or d.get("recuperacion"):
            fallas.append("El diario aceptado encadena recuperaciones de otros diarios")
        if not c["bloqueos"]:
            fallas.append("El diario aceptado es RECUPERABLE: debe recuperarse, no exceptuarse")
        elif not set(c["bloqueos"]) <= set(ec.BLOQUEOS_PERMANENTES):
            fallas.append(f"El diario aceptado no está en revisión permanente: {c['bloqueos']}")
    return {"listo": not fallas, "version": version, "protocolo_minimo": datos.get("protocolo_minimo"),
            "archivos": verificacion.get("archivos"), "distintos": verificacion.get("distintos"),
            "diarios_abiertos": abiertos, "diario_aceptado": aceptado, "fallas": fallas}


def pendientes_locales(ec) -> list[str]:
    """``pendiente.json`` del Motor destino y de la ubicación legada de MBT."""
    candidatos = {Path(ec.ruta_local()) / "pendiente.json"}
    base = os.environ.get("LOCALAPPDATA")
    if base:
        candidatos.add(Path(base) / "Atlas" / "cache" / "estado_confirmado" / "pendiente.json")
    return sorted(str(p) for p in candidatos if p.exists())


def main(argv=None, *, cliente=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--codigo", required=True, help="Carpeta con el atlas_core del Motor destino")
    parser.add_argument("--raiz", required=True, help="Raíz local a comparar (la actual, p. ej. G:\\Mi unidad\\Atlas)")
    parser.add_argument("--diario-aceptado", default="")
    parser.add_argument("--sha256-aceptado", default="")
    args = parser.parse_args(argv)
    codigo = str(Path(args.codigo).resolve())
    if not (Path(codigo) / "atlas_core" / "estado_confirmado.py").is_file():
        print(json.dumps({"listo": False, "fallas": [f"Sin atlas_core en {codigo}"]}, ensure_ascii=False))
        return 1
    sys.path.insert(0, codigo)
    from atlas_core import estado_confirmado as ec
    if not str(Path(ec.__file__).resolve()).startswith(codigo):
        print(json.dumps({"listo": False, "fallas": [f"atlas_core cargado desde {ec.__file__}, no desde {codigo}"]}, ensure_ascii=False))
        return 1
    try:
        if cliente is None:
            from atlas_core.escritor_operativo import URL_CLOUD_POR_DEFECTO
            token = os.environ.get("ATLAS_CLOUD_MOTOR_TOKEN", "").strip()
            if not token:
                raise RuntimeError("Sin ATLAS_CLOUD_MOTOR_TOKEN: no se puede verificar la custodia")
            cliente = ec.ClienteEstado(os.environ.get("ATLAS_CLOUD_MOBILE_URL", "").strip() or URL_CLOUD_POR_DEFECTO, token, 60.0)
        verificacion = ec.verificar_sin_escribir(args.raiz, cliente)
        datos = cliente.manifiesto()
        resultado = evaluar(ec, verificacion=verificacion, datos=datos, descargar=cliente.descargar,
                            pendientes_locales=pendientes_locales(ec),
                            diario_aceptado=args.diario_aceptado, sha_aceptado=args.sha256_aceptado.lower())
    except Exception as error:  # noqa: BLE001 - cualquier error es NO LISTO
        resultado = {"listo": False, "fallas": [f"Verificación de custodia fallida: {type(error).__name__}: {error}"]}
    print(json.dumps(resultado, ensure_ascii=False))
    return 0 if resultado["listo"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
