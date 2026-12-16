"""P-023 · Línea base reproducible de la suite del Motor.

Subcomandos:

``ejecutar``
    Corre pytest con el venv de pruebas aislado, prioridad baja, JUnit XML y
    registro de bloqueos del arnés. No instala nada.
``clasificar``
    Lee el JUnit XML (+ registro de bloqueos + clasificación conocida) y
    escribe ``<nombre>.json`` y ``<nombre>.md`` con cada fallo clasificado.
``repetir``
    Vuelve a correr sólo los fallos de una clasificación y marca
    ``INTERMITENTE`` los que pasan la segunda vez.
``comparar``
    Compara una clasificación nueva contra una línea base: fallos nuevos,
    resueltos y cambios de categoría. Sale con código 1 si hay fallos nuevos.

Categorías (orden de precedencia):

- ``BLOQUEO_P023_<TIPO>``: el fallo muestra la marca ``P-023 [TIPO]``: el
  arnés impidió un acceso real (archivo, red, instalación) y eso hizo fallar
  la prueba, que dependía de algo real. Los bloqueos registrados durante una
  prueba que falla por OTRA razón se informan en ``bloqueos_en_prueba`` sin
  cambiar su categoría.
- ``ENTORNO_IDENTIDAD``: salida 77 / ``SIN_SESION`` / ``ENTRADA_NO_CLASIFICADA``.
- ``ENTORNO_RUTA_LARGA``: ``WinError 3``/``206`` en rutas > 240 caracteres.
- ``ENTORNO_DEPENDENCIA``: módulo o runtime opcional ausente (OCR, etc.).
- ``ENTORNO_PERMISO``: archivo en uso / acceso denegado del sistema.
- ``NO_AMBIENTAL``: ninguna firma de entorno. Defecto real **o** prueba
  desactualizada; ``clasificacion_conocida.json`` aporta la causa comprobada
  cuando existe (auditoría 16/12).

Las firmas son textuales: una categoría de entorno es una hipótesis
respaldada por el mensaje, no una prueba de causa. Lo que no tiene firma
queda NO_AMBIENTAL, nunca se descarta.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CONOCIDOS = Path(__file__).with_name("clasificacion_conocida.json")

FIRMAS = [
    ("ENTORNO_IDENTIDAD", re.compile(
        r"ENTRADA_NO_CLASIFICADA|\"SIN_SESION\"|SystemExit: 77|returncode[^\n]{0,40}\b77\b|"
        r"\b77 ?(?:==|!=) ?0\b|exit (?:status|code) 77|SALIDA_DENEGADO")),
    ("ENTORNO_RUTA_LARGA", re.compile(r"\[WinError (?:3|206)\]")),
    ("ENTORNO_DEPENDENCIA", re.compile(
        r"No module named '?(?:paddle|paddleocr|rapidocr|onnxruntime|easyocr|fitz|pypdfium2|cv2)|"
        r"runtime de PaddleOCR|PaddleOCR DLL|DLL load failed")),
    ("ENTORNO_PERMISO", re.compile(r"\[WinError (?:5|32|33)\]")),
]
PATRON_BLOQUEO = re.compile(r"P-023 \[([A-Z]+)\]")
SIN_PRUEBA = "<fuera de prueba>"


# --------------------------------------------------------------- ejecución
def _python_venv(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def ejecutar(args) -> int:
    salida = Path(args.salida).resolve()
    salida.mkdir(parents=True, exist_ok=True)
    python = _python_venv(Path(args.venv).resolve())
    if not python.is_file():
        raise SystemExit(f"No existe el venv de pruebas: {python} (ver preparar_entorno.py)")
    junit = salida / f"{args.nombre}.xml"
    registro = salida / f"{args.nombre}_bloqueos.jsonl"
    log = salida / f"{args.nombre}.log"
    if registro.exists():
        registro.unlink()
    # --continue-on-collection-errors: un módulo que no se puede recolectar
    # (p. ej. porque lee datos reales y el arnés lo bloquea) queda como ERROR
    # en el informe, sin interrumpir el resto de la suite.
    comando = [str(python), "-B", "-m", "pytest", *(args.objetivos or ["tests"]), "-q", "-p", "no:cacheprovider",
               "-rfE", "--continue-on-collection-errors", f"--junitxml={junit}", "-o", "junit_family=xunit2",
               *args.pytest_extra]
    entorno = dict(os.environ)
    entorno["ATLAS_PRUEBAS_REGISTRO"] = str(registro)
    if args.sin_escritura:
        entorno["ATLAS_PRUEBAS_SIN_ESCRITURA"] = os.pathsep.join(args.sin_escritura)
    banderas = 0x00004000 if os.name == "nt" else 0  # BELOW_NORMAL_PRIORITY_CLASS
    inicio = time.time()
    with open(log, "w", encoding="utf-8", errors="replace") as archivo:
        archivo.write("# " + " ".join(comando) + "\n")
        archivo.flush()
        proceso = subprocess.Popen(comando, cwd=str(RAIZ), env=entorno, stdout=archivo, stderr=subprocess.STDOUT,
                                   creationflags=banderas)
        try:
            codigo = proceso.wait(timeout=args.timeout or None)
        except subprocess.TimeoutExpired:
            proceso.kill()
            codigo = -9
    meta = {"comando": comando, "codigo": codigo, "segundos": round(time.time() - inicio, 1),
            "junit": str(junit), "registro": str(registro), "log": str(log),
            "commit": _git("rev-parse", "HEAD"), "inicio": datetime.fromtimestamp(inicio).isoformat()}
    (salida / f"{args.nombre}_ejecucion.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1),
                                                         encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    return 0 if codigo in (0, 1) else codigo


def _git(*args) -> str:
    try:
        return subprocess.run(["git", *args], cwd=str(RAIZ), capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


# ------------------------------------------------------------ clasificación
def _nodeid(caso: ET.Element) -> str:
    clase = caso.get("classname", "")
    archivo = caso.get("file")
    if not clase and not archivo:
        # Error de recolección: pytest lo registra con name="tests.test_x".
        return caso.get("name", "").replace(".", "/") + ".py::<recoleccion>"
    if not archivo:
        partes = clase.split(".")
        # tests.test_x[.Clase] -> tests/test_x.py[::Clase]
        indice = next((i for i, p in enumerate(partes) if p.startswith("test_")), len(partes) - 1)
        archivo = "/".join(partes[: indice + 1]) + ".py"
        resto = partes[indice + 1:]
    else:
        resto = []
    return "::".join([archivo.replace("\\", "/"), *resto, caso.get("name", "")])


def leer_junit(ruta: Path, ejecutados: set | None = None) -> tuple[dict[str, dict], Counter]:
    arbol = ET.parse(ruta)
    resultados: dict[str, dict] = {}
    totales = Counter()
    for caso in arbol.iter("testcase"):
        nodo = _nodeid(caso)
        if ejecutados is not None:
            ejecutados.add(nodo)
        estado, texto = "passed", ""
        for etiqueta in ("failure", "error", "skipped"):
            elemento = caso.find(etiqueta)
            if elemento is not None:
                estado = {"failure": "failed", "error": "error", "skipped": "skipped"}[etiqueta]
                texto = (elemento.get("message") or "") + "\n" + (elemento.text or "")
                break
        totales[estado] += 1
        if estado in ("failed", "error"):
            resultados[nodo] = {"estado": estado, "texto": texto}
    return resultados, totales


def leer_bloqueos(ruta: Path | None) -> dict[str, Counter]:
    por_prueba: dict[str, Counter] = {}
    if not ruta or not ruta.is_file():
        return por_prueba
    for linea in ruta.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            evento = json.loads(linea)
        except ValueError:
            continue
        # Un bloqueo fuera de toda prueba (recolección de un módulo, arranque o
        # cierre del proceso) también cuenta: es justo el que más se esconde.
        prueba = re.sub(r" \((?:setup|call|teardown)\)$", "", evento.get("prueba") or "") or SIN_PRUEBA
        por_prueba.setdefault(prueba, Counter())[evento.get("tipo", "?")] += 1
    return por_prueba


def clasificar_texto(texto: str) -> tuple[str, str]:
    """La categoría sale SÓLO del texto del fallo. Que el arnés haya
    bloqueado algo durante la prueba no prueba que esa sea la causa (p. ej.
    una prueba que cae a su respaldo y falla por otra aserción): eso se
    informa aparte como ``bloqueos_en_prueba``."""
    marca = PATRON_BLOQUEO.search(texto)
    if marca:
        return f"BLOQUEO_P023_{marca.group(1)}", marca.group(0)
    for categoria, patron in FIRMAS:
        coincidencia = patron.search(texto)
        if coincidencia:
            return categoria, coincidencia.group(0)[:120]
    return "NO_AMBIENTAL", ""


def _resumen_error(texto: str) -> str:
    lineas = [l.strip() for l in texto.splitlines() if l.strip()]
    for linea in reversed(lineas):
        if linea.startswith("E ") or "Error" in linea or "assert" in linea:
            return linea[:240]
    return (lineas[0] if lineas else "")[:240]


def clasificar(args) -> int:
    resultados, totales = leer_junit(Path(args.junit))
    bloqueos = leer_bloqueos(Path(args.bloqueos) if args.bloqueos else None)
    conocidos = json.loads(CONOCIDOS.read_text(encoding="utf-8")) if CONOCIDOS.is_file() else {}
    casos = []
    for nodo in sorted(resultados):
        dato = resultados[nodo]
        categoria, firma = clasificar_texto(dato["texto"])
        conocido = conocidos.get("casos", {}).get(nodo)
        casos.append({
            "nodeid": nodo, "estado": dato["estado"], "categoria": categoria, "firma": firma,
            "conocido": conocido, "error": _resumen_error(dato["texto"]),
            "bloqueos_en_prueba": dict(bloqueos.get(nodo, {})),
        })
    salida = Path(args.salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    datos = {
        "version": 1, "generado": datetime.now().isoformat(timespec="seconds"), "commit": _git("rev-parse", "HEAD"),
        "junit": str(args.junit), "totales": dict(totales),
        "categorias": dict(Counter(c["categoria"] for c in casos)),
        "bloqueos_por_tipo": dict(sum(bloqueos.values(), Counter())),
        "bloqueos_fuera_de_prueba": dict(bloqueos.get(SIN_PRUEBA, {})),
        "casos": casos,
    }
    salida.with_suffix(".json").write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    salida.with_suffix(".md").write_text(_markdown(datos), encoding="utf-8")
    print(json.dumps({k: datos[k] for k in ("totales", "categorias", "bloqueos_por_tipo")}, ensure_ascii=False))
    return 0


def _markdown(datos: dict) -> str:
    t = datos["totales"]
    lineas = [
        f"# Línea base de la suite del Motor (`{datos['commit'][:7]}`)", "",
        f"Generado {datos['generado']} por `scripts/pruebas_aisladas/linea_base.py clasificar`.", "",
        f"**{t.get('failed', 0)} fallidas, {t.get('error', 0)} con error, {t.get('passed', 0)} aprobadas, "
        f"{t.get('skipped', 0)} omitidas.**", "",
        "| Categoría | Casos |", "|---|---:|",
    ]
    for categoria, n in sorted(datos["categorias"].items(), key=lambda x: (-x[1], x[0])):
        lineas.append(f"| {categoria} | {n} |")
    if datos.get("bloqueos_por_tipo"):
        lineas += ["", "Accesos bloqueados por el arnés durante la corrida: "
                   + ", ".join(f"{k} {v}" for k, v in sorted(datos["bloqueos_por_tipo"].items())) + "."]
    if datos.get("bloqueos_fuera_de_prueba"):
        lineas += ["", "De ellos, fuera de toda prueba (recolección, arranque o cierre del proceso): "
                   + ", ".join(f"{k} {v}" for k, v in sorted(datos["bloqueos_fuera_de_prueba"].items())) + "."]
    if datos.get("repeticion"):
        lineas += ["", "Repetición de los fallos, uno por uno: "
                   + ", ".join(f"{k} {v}" for k, v in sorted(datos["repeticion"].items())) + "."]
    lineas += ["", "## Casos", "",
               "| Prueba | Categoría | Repetición | Causa conocida | Bloqueos durante la prueba | Error |",
               "|---|---|---|---|---|---|"]
    for caso in datos["casos"]:
        conocido = caso.get("conocido") or {}
        causa = f"{conocido.get('clase', '')} {conocido.get('pendiente', '')}".strip()
        error = caso["error"].replace("|", "\\|")
        bloqueos = ", ".join(f"{k} {v}" for k, v in sorted((caso.get("bloqueos_en_prueba") or {}).items()))
        lineas.append(f"| `{caso['nodeid']}` | {caso['categoria']} | {caso.get('repeticion', '')} | {causa} "
                      f"| {bloqueos} | {error} |")
    return "\n".join(lineas) + "\n"


# ------------------------------------------------------------- repetición
def repetir(args) -> int:
    ruta = Path(args.clasificacion)
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    # Un error de recolección se repite pidiendo su archivo.
    nodos = sorted({c["nodeid"].split("::<recoleccion>")[0] for c in datos["casos"]})
    if not nodos:
        print("sin fallos que repetir")
        return 0
    lista = ruta.with_name(ruta.stem + "_repeticion_ids.txt")
    lista.write_text("\n".join(nodos) + "\n", encoding="utf-8")
    nombre = ruta.stem + "_repeticion"
    sub = argparse.Namespace(salida=str(ruta.parent), venv=args.venv, nombre=nombre, objetivos=nodos,
                             pytest_extra=[], sin_escritura=args.sin_escritura, timeout=args.timeout)
    ejecutar(sub)
    ejecutados: set[str] = set()
    junit = ruta.parent / f"{nombre}.xml"
    segunda, _ = leer_junit(junit, ejecutados) if junit.is_file() else ({}, Counter())
    for caso in datos["casos"]:
        if caso["nodeid"] in segunda:
            caso["repeticion"] = "REPRODUCIDO"
        elif caso["nodeid"] in ejecutados:
            caso["repeticion"] = "INTERMITENTE"  # se ejecutó y pasó
        else:
            caso["repeticion"] = "NO_EJECUTADO"
    datos["repeticion"] = dict(Counter(c["repeticion"] for c in datos["casos"]))
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    ruta.with_suffix(".md").write_text(_markdown(datos), encoding="utf-8")
    print(json.dumps(datos["repeticion"]))
    return 0


# ------------------------------------------------------------- comparación
def comparar(args) -> int:
    base = {c["nodeid"]: c for c in json.loads(Path(args.base).read_text(encoding="utf-8"))["casos"]}
    nueva = {c["nodeid"]: c for c in json.loads(Path(args.nueva).read_text(encoding="utf-8"))["casos"]}
    nuevos = sorted(set(nueva) - set(base))
    resueltos = sorted(set(base) - set(nueva))
    cambios = sorted(n for n in set(base) & set(nueva) if base[n]["categoria"] != nueva[n]["categoria"])
    informe = {
        "nuevos": [{"nodeid": n, "categoria": nueva[n]["categoria"], "error": nueva[n]["error"]} for n in nuevos],
        "resueltos": resueltos,
        "cambio_categoria": [{"nodeid": n, "antes": base[n]["categoria"], "ahora": nueva[n]["categoria"]}
                             for n in cambios],
    }
    print(json.dumps(informe, ensure_ascii=False, indent=1))
    return 1 if nuevos else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="orden", required=True)

    e = sub.add_parser("ejecutar")
    e.add_argument("--venv", required=True)
    e.add_argument("--salida", required=True)
    e.add_argument("--nombre", default="suite")
    e.add_argument("--sin-escritura", action="append", default=[],
                   help="carpeta de código instalado que ninguna prueba puede escribir (repetible)")
    e.add_argument("--timeout", type=int, default=0, help="segundos para toda la corrida (0 = sin límite)")
    e.add_argument("objetivos", nargs="*", help="archivos o ids (por defecto: tests)")
    e.add_argument("--pytest", dest="pytest_extra", action="append", default=[], help="argumento extra de pytest")
    e.set_defaults(func=ejecutar)

    c = sub.add_parser("clasificar")
    c.add_argument("--junit", required=True)
    c.add_argument("--bloqueos")
    c.add_argument("--salida", required=True, help="ruta sin extensión: escribe .json y .md")
    c.set_defaults(func=clasificar)

    r = sub.add_parser("repetir")
    r.add_argument("--clasificacion", required=True)
    r.add_argument("--venv", required=True)
    r.add_argument("--sin-escritura", action="append", default=[])
    r.add_argument("--timeout", type=int, default=0)
    r.set_defaults(func=repetir)

    k = sub.add_parser("comparar")
    k.add_argument("--base", required=True)
    k.add_argument("--nueva", required=True)
    k.set_defaults(func=comparar)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
