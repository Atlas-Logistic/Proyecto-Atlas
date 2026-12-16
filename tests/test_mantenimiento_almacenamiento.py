"""Herramienta de mantenimiento de almacenamiento: mundo sintético completo (sin rutas reales)."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

# La herramienta no usa atlas_core, pero el conftest compartido lo importa en cada prueba tras quitar
# ATLAS_DATA_DIR; importarlo aquí, en la recolección, lo deja ligado a la raíz sintética como en el resto de la suite.
import atlas_core  # noqa: E402,F401

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO / "scripts" / "almacenamiento"))
import mantenimiento_almacenamiento as ma  # noqa: E402

VIEJO = time.time() - 60 * 86400
SERIE, GUID = "2C9D5761", "{000246c6-0000-0000-0000-100000000000}"
GIT = ["git", "-c", "user.name=prueba", "-c", "user.email=prueba@example.invalid", "-c", "init.defaultBranch=main",
       "-c", "core.autocrlf=false"]


def sh(*args, cwd=None):
    subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True)


def escribir(p: Path, contenido: str | bytes = "x"):
    p.parent.mkdir(parents=True, exist_ok=True)
    (p.write_bytes if isinstance(contenido, bytes) else p.write_text)(contenido)
    return p


def envejecer(ruta: Path, t=VIEJO):
    for d, _ds, fs in os.walk(ruta, topdown=False, followlinks=False):
        for f in fs:
            p = Path(d) / f
            if not ma.es_reparse(p):
                os.utime(p, (t, t))
        if not ma.es_reparse(Path(d)):
            os.utime(d, (t, t))


def huella_arbol(ruta: Path) -> dict:
    return {str(p.relative_to(ruta)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(ruta.rglob("*")) if p.is_file()}


def junction(enlace: Path, destino: Path):
    subprocess.run(["cmd", "/c", "mklink", "/J", str(enlace), str(destino)], check=True, capture_output=True)


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    monkeypatch.setenv("SOLO_DATOS_SINTETICOS", "1")
    b = tmp_path
    pruebas, local, trabajo, publicada = b / "pruebas", b / "local" / "Atlas", b / "trabajo", b / "publicada"
    disco = b / "discoE"
    disco.mkdir()
    asar_dist = b"ASAR-DISTRIBUIDO" * 1000
    asar_unico = b"ASAR-UNICO" * 1000
    # distribución con un paquete conocido
    dist = b / "distribucion-20261211"
    dist.mkdir()
    with zipfile.ZipFile(dist / "desktop-x.zip", "w") as zf:
        zf.writestr("resources/app.asar", asar_dist)
    # repos: remoto bare + principal + otro repo fuera de la lista
    remoto, repo, otro = b / "remoto.git", b / "repo", b / "otro"
    sh("init", "--bare", str(remoto))
    sh("init", str(repo))
    escribir(repo / "a.txt", "base")
    sh("add", ".", cwd=repo); sh("commit", "-m", "base", cwd=repo)
    sh("remote", "add", "origin", str(remoto), cwd=repo); sh("push", "origin", "main", cwd=repo)
    sh("fetch", "origin", cwd=repo)
    lib = pruebas / "liberada-20261101"
    sh("worktree", "add", "--detach", str(lib / "limpio"), "main", cwd=repo)
    sh("worktree", "add", "-b", "sin-push", str(lib / "sinpush"), "main", cwd=repo)
    escribir(lib / "sinpush" / "b.txt", "nuevo"); sh("add", ".", cwd=lib / "sinpush"); sh("commit", "-m", "local", cwd=lib / "sinpush")
    sh("worktree", "add", "--detach", str(lib / "sucio"), "main", cwd=repo)
    escribir(lib / "sucio" / "a.txt", "modificado")
    sh("worktree", "add", "--detach", str(lib / "conextra"), "main", cwd=repo)
    escribir(lib / "conextra" / "evidencia" / "resultado.json", "{}")
    escribir(lib / "conextra" / "token_cloud.txt", "SECRETO")
    # junction dentro del worktree limpio hacia algo que NO debe tocarse
    externo = escribir(b / "externo" / "importante.txt", "no borrar").parent
    if os.name == "nt":
        junction(lib / "limpio" / ".venv", externo)
    sh("init", str(otro)); escribir(otro / "o.txt", "o"); sh("add", ".", cwd=otro); sh("commit", "-m", "o", cwd=otro)
    sh("worktree", "add", "-b", "otra", str(lib / "otro-wt"), cwd=otro)  # sin remoto: debe protegerse
    sh("clone", str(remoto), str(lib / "clon"))
    sh("clone", str(remoto), str(lib / "clon-sucio"))
    sh("checkout", "-b", "local-sin-push", cwd=lib / "clon-sucio")
    escribir(lib / "clon-sucio" / "c.txt", "c"); sh("add", ".", cwd=lib / "clon-sucio"); sh("commit", "-m", "c", cwd=lib / "clon-sucio")
    escribir(lib / "sim" / "datos_privados" / "geografia.json", "privado")
    escribir(lib / "pt" / "basura.txt", "pytest")
    escribir(lib / "paquete" / "resources" / "app.asar", asar_dist)
    escribir(lib / "candidato" / "resources" / "app.asar", asar_unico)
    escribir(lib / "evidencia" / "informe.md", "evidencia")
    escribir(lib / "notas.md", "nota suelta")
    escribir(pruebas / "activa-20261201" / "mbt" / "datos_privados" / "x.json", "privado")
    escribir(pruebas / "reciente-20261211" / "copia" / "datos_privados" / "x.json", "privado")
    escribir(pruebas / "sin-reserva" / "pt" / "x.txt", "x")
    # temporales
    tmp_sis = b / "TEMP"
    escribir(tmp_sis / "pytest-of-x" / "a.txt", "t")
    escribir(tmp_sis / "pip-unpack-123" / "a.whl", "w")
    escribir(tmp_sis / "otra-cosa" / "a.txt", "no es patrón")
    escribir(tmp_sis / "claude" / "s" / "a.txt", "sesión")
    escribir(b / "T" / "viejo" / "a.txt", "viejo")
    escribir(b / "T" / "nuevo" / "a.txt", "nuevo")
    (b / "T" / "vacio-nuevo").mkdir()  # recién creada por un proceso: aún sin archivos
    (b / "T" / "vacio-viejo").mkdir()
    os.utime(b / "T" / "vacio-viejo", (VIEJO, VIEJO))
    cache_pip = escribir(b / "pip" / "cache" / "x.bin", b"0" * 4096).parent
    # instalación Desktop
    res = b / "Programs" / "Atlas Viajes" / "resources"
    escribir(res / "app.asar", b"VIGENTE")
    escribir(res / "app.asar.unpacked" / "src" / "consulta_python.py", "py")
    for i, contenido in enumerate([b"A1", b"A2", b"A3", asar_dist, b"ASAR-VIEJO-UNICO"]):
        p = escribir(res / f"app.asar.antes-{i}", contenido)
        os.utime(p, (VIEJO + (10 - i) * 1000, VIEJO + (10 - i) * 1000))
    # local Atlas: escritor, kits, respaldos, custodia
    escribir(local / "escritor_operativo_id.txt", "pc-b7804417-42c3-4be3-b8b1-9ea3db3ec36b")
    for i in range(5):
        r = local / f"respaldo-kit{i}"
        escribir(r / "original.asar", asar_dist if i == 4 else f"kit{i}".encode())
        os.utime(r, (VIEJO + (10 - i) * 1000,) * 2)
    escribir(local / "actualizacion_vigente.json", json.dumps({
        "estado": "INSTALADA", "instalada_en": "2026-12-11T10:45:42",
        "asar_original": str(local / "respaldo-kit3" / "original.asar")}))
    escribir(local / "actualizacion_vieja.json", json.dumps({
        "estado": "INSTALADA", "instalada_en": "2026-12-01T10:00:00",
        "asar_original": str(local / "respaldo-kit4" / "original.asar")}))
    escribir(local / "cache" / "estado_confirmado" / "diarios" / "9145.json", "pendiente")
    escribir(local / "acceso" / "cuentas.json", "credenciales")
    # raíz de trabajo
    acc = trabajo / "respaldos" / "acciones_operacionales"
    for nombre in ("20261001_100000_aaaa", "20261002_100000_bbbb", "20261210_100000_cccc", "20261003_100000_dddd"):
        escribir(acc / nombre / "dataset.csv", "d")
    escribir(publicada / "respaldos" / "acciones_operacionales" / "20261003_100000_dddd" / "dataset.csv", "d")
    escribir(trabajo / "operacion" / "actual" / "acciones_operacionales.json", json.dumps({"respaldo": "20261002_100000_bbbb"}))
    escribir(trabajo / "operacion" / "mobile" / "envios" / "e1" / "original.jpg", b"jpg")
    escribir(trabajo / "reportes" / "vigentes" / "rep_6" / "viajes.csv", "v")
    for i in range(3):
        escribir(publicada / "reportes" / "vigentes" / f"rep_{i}" / "viajes.csv", "v")
    escribir(publicada / "reportes" / "vigentes" / "rep_6" / "viajes.csv", "v")
    escribir(b / "COORDINACION.md",
             "10/12/2026 Claude Code: reserva X C:/Atlas/pruebas/liberada-20261101/motor\n"
             "10/12/2026 Claude Code: reserva X LIBERADA pruebas/liberada-20261101\n"
             "11/12/2026 Codex: reserva Y C:/Atlas/pruebas/activa-20261201 en curso\n")
    for p in (pruebas, tmp_sis, b / "T" / "viejo", cache_pip, acc, local / "respaldo-kit4"):
        envejecer(p)
    for p in (b / "T" / "nuevo", pruebas / "reciente-20261211"):
        envejecer(p, time.time())
    config = {
        "pruebas": str(pruebas), "temporales": [str(b / "T"), str(tmp_sis)], "temp_sistema": str(tmp_sis),
        "temporales_excluir": [str(tmp_sis / "claude")], "caches": [str(cache_pip)], "umbral_cache_bytes": 1024,
        "desktop_resources": str(res), "local_atlas": str(local), "raiz_trabajo": str(trabajo),
        "raiz_publicada": str(publicada), "motor_instalado": str(b / "motor-instalado"), "repos": [str(repo)],
        "coordinacion": str(b / "COORDINACION.md"), "distribuciones": [str(b / "distribucion-*")],
        "conservar_respaldos_operacionales": 1,
        "discos_simulados": [{"raiz": str(disco), "etiqueta": "HDDRespaldo", "serie_volumen": SERIE,
                              "guid_volumen": GUID, "sistema": "NTFS"}],
    }
    return {"b": b, "config": config, "lib": lib, "repo": repo, "otro": otro, "externo": externo, "disco": disco,
            "local": local, "trabajo": trabajo, "publicada": publicada, "res": res, "pruebas": pruebas}


def plan_de(m, **cambios):
    c = ma.contexto("CASA", {**m["config"], **cambios})
    return ma.construir_plan(c)


def por_ruta(plan):
    return {Path(e["ruta"]).resolve(): e for e in plan["elementos"]}


def accion(plan, ruta):
    e = por_ruta(plan).get(Path(ruta).resolve())
    return e and e["accion"]


def test_plan_clasifica_y_protege(mundo):
    m, lib = mundo, mundo["lib"]
    plan = plan_de(m)
    assert accion(plan, lib / "limpio") == ma.RETIRAR_WORKTREE
    assert accion(plan, lib / "sinpush") == ma.CONSERVAR
    assert "sin respaldo" in por_ruta(plan)[(lib / "sinpush").resolve()]["motivo"]
    assert accion(plan, lib / "sucio") == ma.CONSERVAR
    assert accion(plan, lib / "conextra") == ma.ARCHIVAR
    assert accion(plan, lib / "otro-wt") == ma.CONSERVAR  # repo fuera de la lista, descubierto por su .git
    assert accion(plan, lib / "clon") == ma.ELIMINAR
    assert accion(plan, lib / "clon-sucio") == ma.CONSERVAR
    assert accion(plan, lib / "sim") == ma.ELIMINAR and por_ruta(plan)[(lib / "sim").resolve()]["clase"] == "COPIA_PRIVADA_PRUEBA"
    assert accion(plan, lib / "pt") == ma.ELIMINAR
    assert accion(plan, lib / "paquete") == ma.CONSERVAR  # su asar existe en la distribución
    assert accion(plan, lib / "candidato") == ma.CONSERVAR
    assert accion(plan, lib / "evidencia") == ma.ARCHIVAR
    assert accion(plan, lib) == ma.ARCHIVAR  # archivos sueltos (notas.md)
    assert accion(plan, m["pruebas"] / "activa-20261201") == ma.CONSERVAR
    assert accion(plan, m["pruebas"] / "reciente-20261211") == ma.CONSERVAR
    # sin reserva registrada: dueño desconocido, se conserva entera (v3)
    assert accion(plan, m["pruebas"] / "sin-reserva") == ma.CONSERVAR
    assert accion(plan, m["pruebas"] / "sin-reserva" / "pt") is None
    tmp = m["b"] / "TEMP"
    assert accion(plan, tmp / "pytest-of-x") == ma.ELIMINAR
    assert accion(plan, tmp / "pip-unpack-123") == ma.ELIMINAR
    assert accion(plan, tmp / "otra-cosa") is None and accion(plan, tmp / "claude") is None
    assert accion(plan, m["b"] / "T" / "viejo") == ma.ELIMINAR
    assert accion(plan, m["b"] / "T" / "nuevo") == ma.CONSERVAR
    assert accion(plan, m["b"] / "T" / "vacio-nuevo") == ma.CONSERVAR
    assert accion(plan, m["b"] / "T" / "vacio-viejo") == ma.ELIMINAR
    assert accion(plan, m["b"] / "pip" / "cache") == ma.ELIMINAR
    res = m["res"]
    assert [accion(plan, res / f"app.asar.antes-{i}") for i in range(5)] == [
        ma.CONSERVAR] * 5
    assert accion(plan, res / "app.asar") is None
    local = m["local"]
    assert accion(plan, local / "respaldo-kit3") == ma.CONSERVAR  # recuperación de la instalación vigente
    assert accion(plan, local / "respaldo-kit4") == ma.CONSERVAR  # superado; asar en distribución
    acc = m["trabajo"] / "respaldos" / "acciones_operacionales"
    assert accion(plan, acc / "20261001_100000_aaaa") == ma.ARCHIVAR
    assert accion(plan, acc / "20261002_100000_bbbb") == ma.CONSERVAR  # referenciado
    assert accion(plan, acc / "20261210_100000_cccc") is None  # dentro de la retención
    assert accion(plan, acc / "20261003_100000_dddd") == ma.CONSERVAR  # sigue en G:: el PULL lo traería de vuelta
    assert accion(plan, m["publicada"] / "reportes" / "vigentes") == ma.INFORMATIVO
    ejecutables = [e for e in plan["elementos"] if e["accion"] in ma.EJECUTABLES]
    for e in ejecutables:
        assert ma.candidata_segura(ma.contexto("CASA", m["config"]), e["ruta"]) is None, e["ruta"]
        for protegido in (m["trabajo"] / "operacion", m["local"] / "cache", m["local"] / "acceso", m["publicada"]):
            assert not ma.dentro(protegido, e["ruta"]), e["ruta"]
    assert plan["disco_archivo"]["raiz"] == str(m["disco"])
    assert plan["recuperable_bytes"] > plan["recuperable_sin_disco_bytes"] > 0
    texto = ma.informe_md(plan)
    assert "SIMULACIÓN" in texto and plan["huella"] in texto


def test_disco_se_reconoce_por_identidad_no_por_letra(mundo):
    m = mundo
    otro = dict(m["config"]["discos_simulados"][0], raiz="Z:\\", guid_volumen="{ffffffff-0000-0000-0000-000000000000}")
    plan = plan_de(m, discos_simulados=[otro])  # misma serie, GUID distinto: no es el disco
    assert plan["disco_archivo"] is None
    bloqueados = [e for e in plan["elementos"] if e["accion"] == ma.ARCHIVAR]
    assert bloqueados and all("no conectado" in e["bloqueo"] for e in bloqueados)
    assert plan["recuperable_bytes"] == plan["recuperable_sin_disco_bytes"]
    letra = dict(m["config"]["discos_simulados"][0], raiz=str(m["disco"]))
    assert plan_de(m, discos_simulados=[otro, letra])["disco_archivo"]["raiz"] == str(m["disco"])


def test_aplicar_retira_archiva_verifica_y_conserva_lo_protegido(mundo, tmp_path):
    m, lib = mundo, mundo["lib"]
    protegidos = {p: huella_arbol(p) for p in (m["trabajo"] / "operacion", m["local"] / "cache", m["local"] / "acceso",
                                               m["publicada"], m["externo"])}
    c = ma.contexto("CASA", m["config"])
    plan = ma.construir_plan(c)
    with pytest.raises(SystemExit):
        ma.aplicar(c, plan, "RETIRAR-equivocado", 1000)
    r = ma.aplicar(c, plan, f"RETIRAR-{plan['huella']}", 1000)
    assert not [o for o in r["omitidos"] if o["motivo"].startswith("error")], r["omitidos"]
    for p, h in protegidos.items():
        assert huella_arbol(p) == h, p  # incluye el destino del junction y el diario 9145
    _, lista = ma.git(m["repo"], "worktree", "list")
    assert "limpio" not in lista and "conextra" not in lista and not (lib / "limpio").exists()
    for queda in ("sinpush", "sucio", "otro-wt", "clon-sucio"):
        assert (lib / queda).exists(), queda
    for va in ("sim", "pt", "clon", "evidencia", "notas.md"):
        assert not (lib / va).exists(), va
    assert (m["pruebas"] / "activa-20261201" / "mbt").exists()
    assert (m["res"] / "app.asar").exists() and (m["res"] / "app.asar.antes-0").exists()
    assert (m["res"] / "app.asar.antes-3").exists() and (m["res"] / "app.asar.antes-4").exists()
    assert (m["local"] / "respaldo-kit3").exists() and (m["local"] / "respaldo-kit4").exists()
    zips = list(ma.largo(m["disco"] / "Atlas-archivo" / "CASA").rglob("*.zip"))
    assert len(zips) == 4  # conextra, evidencia, sueltos, respaldo operacional
    assert all((lib / d / "resources" / "app.asar").exists() for d in ("paquete", "candidato"))
    for z in zips:
        man = json.loads(z.with_suffix(".json").read_text(encoding="utf-8"))
        assert man["zip_sha256"] == hashlib.sha256(z.read_bytes()).hexdigest()
        with zipfile.ZipFile(z) as zf:
            assert not [n for n in zf.namelist() if "token" in n.lower()]
            for n, h in man["miembros"].items():
                assert hashlib.sha256(zf.read(n)).hexdigest() == h
    extra = next(z for z in zips if "conextra" in z.name)
    assert any("token_cloud" in o for o in json.loads(extra.with_suffix(".json").read_text(encoding="utf-8"))["omitidos_credenciales"])
    assert r["liberado_bytes"] > 0


def test_aplicar_sin_disco_no_archiva_ni_retira_lo_unico(mundo):
    m, lib = mundo, mundo["lib"]
    c = ma.contexto("CASA", {**m["config"], "discos_simulados": [{"raiz": "Q:\\", "serie_volumen": "00000000",
                                                                  "guid_volumen": "{0}", "etiqueta": "x"}]})
    plan = ma.construir_plan(c)
    r = ma.aplicar(c, plan, f"RETIRAR-{plan['huella']}", 1000)
    assert (lib / "candidato").exists() and (lib / "evidencia").exists() and (lib / "conextra").exists()
    assert any("disco de archivo no conectado" in o["motivo"] for o in r["omitidos"])
    assert not (lib / "sim").exists() and not (lib / "limpio").exists()


def test_aplicar_omite_lo_modificado_despues_del_plan(mundo):
    m, lib = mundo, mundo["lib"]
    c = ma.contexto("CASA", m["config"])
    plan = ma.construir_plan(c)
    escribir(lib / "evidencia" / "nuevo.bin", b"1" * (3 * 2**20))
    r = ma.aplicar(c, plan, f"RETIRAR-{plan['huella']}", 1000)
    assert (lib / "evidencia" / "nuevo.bin").exists()
    assert any(Path(o["ruta"]).name == "evidencia" for o in r["omitidos"])


def test_reserva_se_lee_fuera_de_las_rutas(mundo):
    m = mundo
    c = ma.contexto("CASA", m["config"])
    with open(m["b"] / "COORDINACION.md", "a", encoding="utf-8") as f:
        f.write("11/12/2026 Code: reserva Z retomada C:/Atlas/pruebas/liberada-20261101\n")
    assert ma.reservas(c)["liberada-20261101"]["liberada"] is False
    with open(m["b"] / "COORDINACION.md", "a", encoding="utf-8") as f:
        f.write("11/12/2026 Code: reserva Z LIBERADA. Worktree C:/Atlas/pruebas/liberada-20261101/motor retirado\n")
    assert ma.reservas(c)["liberada-20261101"]["liberada"] is True


def test_reserva_agente_con_hora_y_liberacion_por_titulo(mundo):
    m = mundo
    c = ma.contexto("CASA", m["config"])
    with open(m["b"] / "COORDINACION.md", "a", encoding="utf-8") as f:
        f.write("12/12/2026 Claude Code: reserva P0 CONSOLIDACION DE RUTAS DEL VIAJE C:/Atlas/pruebas/ruta-x/motor\n"
                "12/12/2026 13:05 Claude Code: LIBERADA la reserva P0 CONSOLIDACION DE RUTAS DEL VIAJE.\n"
                "- Scripts en C:/Atlas/pruebas/ruta-y/scripts.\n")
    r = ma.reservas(c)
    assert r["ruta-x"]["liberada"] is True  # por título: misma reserva y mismo agente pese a la hora
    assert r["ruta-y"]["liberada"] is True and r["ruta-y"]["agente"] == "Claude Code"
    assert r["activa-20261201"]["agente"] == "Codex"


def test_reserva_reactivada_bloquea_al_aplicar(mundo):
    m, lib = mundo, mundo["lib"]
    c = ma.contexto("CASA", m["config"])
    plan = ma.construir_plan(c)
    with open(m["b"] / "COORDINACION.md", "a", encoding="utf-8") as f:
        f.write("11/12/2026 Code: reserva Z retomada C:/Atlas/pruebas/liberada-20261101\n")
    r = ma.aplicar(c, plan, f"RETIRAR-{plan['huella']}", 1000)
    assert not r["hechos"] or all(not ma.dentro(h["ruta"], lib) for h in r["hechos"])
    assert (lib / "sim").exists() and (lib / "limpio").exists()


def test_cli_real_exige_habilitacion_explicita(mundo, monkeypatch, tmp_path):
    monkeypatch.delenv("SOLO_DATOS_SINTETICOS")
    monkeypatch.delenv("ATLAS_ALMACENAMIENTO_APLICAR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "vacio"))
    plan = escribir(tmp_path / "plan.json", json.dumps({"equipo": "CASA", "huella": "x"}))
    assert ma.main(["aplicar", "--equipo", "CASA", "--plan", str(plan), "--confirmo", "RETIRAR-x",
                    "--registro", str(tmp_path / "r.json")]) == 3
    with pytest.raises(SystemExit):
        ma.main(["plan", "--equipo", "CASA", "--config", str(plan), "--salida", str(tmp_path / "p.json")])



@pytest.mark.skipif(os.name != "nt", reason="límite de 260 caracteres de Windows")
def test_rutas_largas_se_miden_archivan_y_borran_completas(tmp_path):
    # CASA 11/12: copias de datos privados con rutas > 260 quedaron a medio borrar (WinError 3).
    profunda = tmp_path / "copia" / "/".join(["segmento_de_ruta_larga_%02d" % i for i in range(12)])
    archivo = ma.largo(profunda / "estado_local_historico.json")
    os.makedirs(archivo.parent, exist_ok=True)
    archivo.write_bytes(b"x" * 100)
    (tmp_path / "copia" / "corto.txt").write_text("c")
    assert len(ma.corto(str(archivo))) > 260
    assert ma.medir(tmp_path / "copia")["archivos"] == 2
    disco = {"raiz": str(tmp_path / "disco")}
    plan = {"equipo": "CASA", "generado": "2026-12-11T12:00:00", "huella": "abc"}
    zip_ = ma.archivar({"ruta": str(tmp_path / "copia")}, disco, plan, [])
    with zipfile.ZipFile(zip_) as zf:
        assert len(zf.namelist()) == 2
    registro = []
    ma.borrar_arbol(tmp_path / "copia", registro)
    assert not (tmp_path / "copia").exists()


# ================================================================================ mantenimiento automático (v2)
def contexto_de(m, **cambios):
    return ma.contexto("CASA", {**m["config"], **cambios})


def sin_disco(m):
    return {"discos_simulados": [{"raiz": "Q:\\", "serie_volumen": "00000000", "guid_volumen": "{0}", "etiqueta": "x"}]}


def mundo_sintetico(base: Path, remoto_ajeno: Path):
    """Mundo de validación de un kit: marca, raíz Atlas sintética, remoto bare propio y un clon con commit local."""
    escribir(base / "Atlas" / ma.MARCA_SINTETICA, "1")
    escribir(base / "Atlas" / "operacion" / "dataset.csv", "sintetico")
    sh("clone", "--bare", str(remoto_ajeno), str(base / "remoto.git"))
    sh("clone", str(base / "remoto.git"), str(base / "clon"))
    escribir(base / "clon" / "local.txt", "x"); sh("add", ".", cwd=base / "clon"); sh("commit", "-m", "local", cwd=base / "clon")
    return base


def lapidas(raiz: Path) -> list[Path]:
    return [p for p in raiz.rglob("*") if ma.SUFIJO_RETIRO in p.name]


def instantanea(raiz: Path, excluir: Path) -> dict:
    res = {}
    for d, ds, fs in os.walk(raiz, followlinks=False):
        if ma.dentro(d, excluir):
            continue
        ds[:] = [x for x in ds if not ma.es_reparse(Path(d) / x)]
        for f in fs:
            p = Path(d) / f
            st = p.stat()
            res[str(p)] = (st.st_size, st.st_mtime_ns)
    return res


def test_kits_solo_motor_y_desktop_protegen_su_reversion(mundo):
    m, local = mundo, mundo["local"]
    motor = escribir(local / "respaldo-motor-retencion" / "proyecto" / "atlas_core.py", "motor previo").parent.parent
    os.utime(motor, (VIEJO - 5000, VIEJO - 5000))  # el más antiguo: fuera de los 3 conservados por cantidad
    escribir(local / "actualizacion_motor_nuevo.json", json.dumps({  # kit sólo-Motor, más nuevo que el Desktop
        "estado": "INSTALADA", "instalada_en": "2026-12-14T13:58:41", "motor": str(m["b"] / "motor-instalado"),
        "respaldo": str(motor), "respaldo_reportes": {"destino": "D:\\Atlas-archivo\\CASA\\x"}}))
    plan = plan_de(m)
    assert accion(plan, motor) == ma.CONSERVAR, por_ruta(plan).get(motor.resolve())
    assert accion(plan, local / "respaldo-kit3") == ma.CONSERVAR  # reversión Desktop vigente sigue protegida
    motivos = " ".join(p["motivo"] for p in plan["protecciones"])
    assert "actualizacion_motor_nuevo.json" in motivos and "actualizacion_vigente.json" in motivos


def test_entornos_sinteticos_se_retiran_sin_arrastrar_evidencia_ni_repos_reales(mundo):
    m, lib = mundo, mundo["lib"]
    remoto = m["b"] / "remoto.git"
    mundo_sintetico(lib / "validar-kit", remoto)
    mundo_sintetico(lib / "ev" / "mundo-1", remoto)
    escribir(lib / "ev" / "resultado.json", "{}")  # evidencia junto a los mundos: se conserva por partes
    # Marca dentro de una carpeta que aloja un worktree del repositorio REAL con trabajo sin publicar: no es sintético.
    sh("worktree", "add", "-b", "real-sin-push", str(lib / "mixto" / "motor"), "main", cwd=m["repo"])
    escribir(lib / "mixto" / "motor" / "n.txt", "n"); sh("add", ".", cwd=lib / "mixto" / "motor")
    sh("commit", "-m", "n", cwd=lib / "mixto" / "motor")
    escribir(lib / "mixto" / "Atlas" / ma.MARCA_SINTETICA, "1")
    envejecer(m["pruebas"])
    plan = plan_de(m)
    e = por_ruta(plan)
    assert e[(lib / "validar-kit").resolve()]["clase"] == "ENTORNO_SINTETICO"
    assert accion(plan, lib / "validar-kit") == ma.ELIMINAR
    assert accion(plan, lib / "ev" / "mundo-1") == ma.ELIMINAR
    assert accion(plan, lib / "ev") == ma.ARCHIVAR and e[(lib / "ev").resolve()]["clase"] == "ARCHIVOS_SUELTOS"
    assert accion(plan, lib / "mixto" / "motor") == ma.CONSERVAR
    assert accion(plan, lib / "mixto") != ma.ELIMINAR
    c = contexto_de(m)
    ma.habilitar(c, "aplicar", "HABILITAR-CASA", "prueba")
    r = ma.periodico(c, True, m["b"] / "informe")
    assert not (lib / "validar-kit").exists() and not (lib / "ev" / "mundo-1").exists()
    assert (lib / "mixto" / "motor" / "n.txt").exists()
    assert not [o for o in r["omitidos"] if o["motivo"].startswith("error")], r["omitidos"]


def test_simulaciones_no_modifican_nada(mundo):
    m = mundo
    antes = instantanea(m["b"], m["b"] / "informe")
    c = contexto_de(m)
    plan = ma.construir_plan(c)
    r = ma.periodico(c, True, m["b"] / "informe")  # pide aplicar, pero el equipo no está habilitado
    assert r["modo"] == "SIMULACION" and "no habilitado" in r["motivo_modo"]
    m2 = m["b"] / "pruebas" / "liberada-20261101"
    cierre = ma.construir_plan_cierre(c, m2, "Claude Code")
    assert instantanea(m["b"], m["b"] / "informe") == antes
    assert not (Path(c["mantenimiento"]) / "diario.jsonl").exists()
    assert r["automatico"]["elementos"] > 0 and plan["recuperable_bytes"] > 0 and cierre["elementos"]
    informe = json.loads((m["b"] / "informe" / "ultimo_periodico.json").read_text(encoding="utf-8"))
    assert informe["modo"] == "SIMULACION" and informe["elegidos"]


def test_periodico_real_exige_habilitacion_y_variable(mundo, monkeypatch):
    m, lib = mundo, mundo["lib"]
    c = contexto_de(m)
    with pytest.raises(SystemExit):
        ma.habilitar(c, "aplicar", "HABILITAR-OFICINA", "prueba")
    plan_falso = {"huella": "x", "elementos": [], "protecciones": [], "disco_archivo": None, "equipo": "CASA",
                  "generado": "2026-12-14T00:00:00", "resumen": {}, "recuperable_bytes": 0, "recuperable_sin_disco_bytes": 0}
    ejecutados = []
    monkeypatch.setattr(ma, "construir_plan", lambda c: plan_falso)
    monkeypatch.setattr(ma, "ejecutar", lambda *a, **k: ejecutados.append(1) or
                        {"hechos": [], "omitidos": [], "liberado_bytes": 0})
    monkeypatch.delenv("SOLO_DATOS_SINTETICOS")  # fuera del modo sintético cuenta la variable de entorno
    monkeypatch.delenv("ATLAS_ALMACENAMIENTO_APLICAR", raising=False)
    salida = m["b"] / "informe"
    assert ma.periodico(c, True, salida)["motivo_modo"].startswith("equipo no habilitado") and not ejecutados
    ma.habilitar(c, "aplicar", "HABILITAR-CASA", "prueba")
    assert ma.periodico(c, True, salida)["motivo_modo"] == "falta ATLAS_ALMACENAMIENTO_APLICAR=1" and not ejecutados
    assert ma.periodico(c, False, salida)["modo"] == "SIMULACION" and not ejecutados
    monkeypatch.setenv("ATLAS_ALMACENAMIENTO_APLICAR", "1")
    assert ma.periodico(c, True, salida)["modo"] == "APLICAR" and ejecutados == [1]
    ma.habilitar(c, "simulacion", "", "prueba")  # deshabilitar
    assert ma.periodico(c, True, salida)["modo"] == "SIMULACION" and ejecutados == [1]
    # Otro escritor (equipo clonado u OFICINA con la carpeta copiada): la habilitación no vale.
    ma.habilitar(c, "aplicar", "HABILITAR-CASA", "prueba")
    c["escritor_local"] = "pc-otro"
    assert ma.periodico(c, True, salida)["modo"] == "SIMULACION" and ejecutados == [1]
    assert (lib / "limpio").exists()


def test_periodico_aplica_solo_lo_automatico_y_protege_lo_demas(mundo):
    m, lib = mundo, mundo["lib"]
    protegidos = {p: huella_arbol(p) for p in (m["trabajo"] / "operacion", m["local"] / "cache", m["local"] / "acceso",
                                               m["publicada"], m["externo"], m["res"] / "app.asar.unpacked")}
    c = contexto_de(m)
    ma.habilitar(c, "aplicar", "HABILITAR-CASA", "prueba")
    r = ma.periodico(c, True, m["b"] / "informe")
    assert r["modo"] == "APLICAR"
    assert not [o for o in r["omitidos"] if o["motivo"].startswith("error")], r["omitidos"]
    for p, h in protegidos.items():
        assert huella_arbol(p) == h, p
    assert (m["res"] / "app.asar").read_bytes() == b"VIGENTE"
    for va in ("limpio", "sim", "pt", "clon", "evidencia", "conextra"):
        assert not (lib / va).exists(), va
    for queda in ("sinpush", "sucio", "otro-wt", "clon-sucio"):
        assert (lib / queda).exists(), queda
    assert (m["pruebas"] / "activa-20261201" / "mbt" / "datos_privados" / "x.json").exists()  # reserva de Codex
    assert (m["pruebas"] / "reciente-20261211").exists()
    # Los respaldos de acciones de la raíz de trabajo nunca se retiran solos.
    assert (m["trabajo"] / "respaldos" / "acciones_operacionales" / "20261001_100000_aaaa").exists()
    assert any(e["clase"] == "RESPALDO_OPERACIONAL" for e in
               json.loads((m["b"] / "informe" / "ultimo_periodico.json").read_text(encoding="utf-8"))["en_espera_detalle"])
    assert not lapidas(m["b"]) and not ma.Diario(c).pendientes()
    assert not (Path(c["mantenimiento"]) / "bloqueo.json").exists()


def test_periodico_sin_disco_no_depende_del_archivo(mundo):
    m, lib = mundo, mundo["lib"]
    c = contexto_de(m, **sin_disco(m))
    ma.habilitar(c, "aplicar", "HABILITAR-CASA", "prueba")
    r = ma.periodico(c, True, m["b"] / "informe")
    assert r["disco_archivo"] is False and r["modo"] == "APLICAR"
    assert not [o for o in r["omitidos"] if o["motivo"].startswith("error")]
    for queda in ("candidato", "evidencia", "conextra", "notas.md"):  # requieren archivo: esperan
        assert (lib / queda).exists(), queda
    for va in ("limpio", "sim", "pt", "clon"):
        assert not (lib / va).exists(), va
    assert r["en_espera"]["elementos"] > 0


@pytest.mark.parametrize("punto", ["antes_apartar", "antes_borrar", "durante_borrado", "durante_archivo", "tras_archivo"])
def test_interrupcion_y_reanudacion(mundo, monkeypatch, punto):
    m, lib = mundo, mundo["lib"]
    protegidos = {p: huella_arbol(p) for p in (m["trabajo"] / "operacion", m["local"] / "cache", m["externo"])}
    c = contexto_de(m)
    ma.habilitar(c, "aplicar", "HABILITAR-CASA", "prueba")
    monkeypatch.setattr(ma, "_PUNTO_INTERRUPCION", punto)
    with pytest.raises(ma.Interrupcion):
        ma.periodico(c, True, m["b"] / "informe")
    # Muerte real: el bloqueo quedaría en disco con un pid que ya no existe.
    muerto = subprocess.run([sys.executable, "-c", "import os;print(os.getpid())"], capture_output=True, text=True)
    escribir(Path(c["mantenimiento"]) / "bloqueo.json", json.dumps({"pid": int(muerto.stdout), "t": time.time()}))
    pendientes = ma.Diario(c).pendientes()
    if punto in ("antes_borrar", "durante_borrado"):
        assert lapidas(m["b"]) and pendientes
    monkeypatch.setattr(ma, "_PUNTO_INTERRUPCION", None)
    r = ma.periodico(contexto_de(m), True, m["b"] / "informe")
    assert not [o for o in r["omitidos"] if o["motivo"].startswith("error")], r["omitidos"]
    if punto in ("antes_borrar", "durante_borrado"):
        assert r["reanudado"]["completados"]
    assert not lapidas(m["b"]), lapidas(m["b"])
    assert not ma.Diario(c).pendientes()
    for va in ("limpio", "sim", "pt", "clon", "evidencia", "conextra"):
        assert not (lib / va).exists(), va
    _, lista = ma.git(m["repo"], "worktree", "list", "--porcelain")
    assert "limpio" not in lista
    for p, h in protegidos.items():
        assert huella_arbol(p) == h, p
    zips = list(ma.largo(m["disco"] / "Atlas-archivo" / "CASA").rglob("*.zip"))
    assert not list((m["disco"] / "Atlas-archivo").rglob("*.parcial"))
    origenes = [json.loads(z.with_suffix(".json").read_text(encoding="utf-8"))["origen"] for z in zips]
    assert len(origenes) == len(set(origenes)), origenes  # un archivo por origen: nada se archivó dos veces
    for z in zips:
        man = json.loads(z.with_suffix(".json").read_text(encoding="utf-8"))
        assert man["zip_sha256"] == hashlib.sha256(z.read_bytes()).hexdigest()


def test_bloqueo_impide_ejecuciones_simultaneas(mundo):
    c = contexto_de(mundo)
    escribir(Path(c["mantenimiento"]) / "bloqueo.json", json.dumps({"pid": os.getpid(), "t": time.time()}))
    ma.habilitar(c, "aplicar", "HABILITAR-CASA", "prueba")
    with pytest.raises(SystemExit, match="Otra ejecución"):
        ma.periodico(c, True, mundo["b"] / "informe")
    assert (mundo["lib"] / "limpio").exists()


@pytest.mark.skipif(os.name != "nt", reason="el bloqueo por archivo abierto es de Windows")
def test_carpeta_en_uso_no_se_toca(mundo):
    m, lib = mundo, mundo["lib"]
    c = contexto_de(m)
    ma.habilitar(c, "aplicar", "HABILITAR-CASA", "prueba")
    with open(lib / "pt" / "basura.txt", "rb"):
        r = ma.periodico(c, True, m["b"] / "informe")
    assert (lib / "pt" / "basura.txt").read_text() == "pytest"
    assert any(Path(o["ruta"]).name == "pt" and "en uso" in o["motivo"] for o in r["omitidos"]), r["omitidos"]
    assert not lapidas(m["b"]) and not ma.Diario(c).pendientes()


def test_cerrar_trabajo_reglas(mundo):
    m, lib = mundo, mundo["lib"]
    remoto = m["b"] / "remoto.git"
    mundo_sintetico(lib / "validar-kit", remoto)
    envejecer(m["pruebas"], time.time() - 3600)  # terminado hace una hora: sin los 7 días de inactividad
    c = contexto_de(m)
    plan = ma.construir_plan(c)
    assert accion(plan, lib) == ma.CONSERVAR and "retención mínima" in por_ruta(plan)[lib.resolve()]["motivo"]
    cierre = ma.construir_plan_cierre(c, lib, "Claude Code")
    assert not cierre["rechazos"]
    assert accion(cierre, lib / "limpio") == ma.RETIRAR_WORKTREE
    assert accion(cierre, lib / "validar-kit") == ma.ELIMINAR
    assert accion(cierre, lib / "sim") == ma.ELIMINAR and accion(cierre, lib / "pt") == ma.ELIMINAR
    assert accion(cierre, lib / "sinpush") == ma.CONSERVAR and accion(cierre, lib / "sucio") == ma.CONSERVAR
    assert accion(cierre, lib / "clon-sucio") == ma.CONSERVAR
    assert accion(cierre, lib / "evidencia") == ma.CONSERVAR and accion(cierre, lib) == ma.CONSERVAR  # evidencia queda
    # reserva activa (de Codex), sin reserva y trabajo reciente: rechazado, nada ejecutable
    for carpeta, texto in ((m["pruebas"] / "activa-20261201", "ACTIVA"), (m["pruebas"] / "sin-reserva", "sin reserva")):
        rc = ma.construir_plan_cierre(c, carpeta, "Claude Code")
        assert any(texto in x for x in rc["rechazos"]) and not [e for e in rc["elementos"] if e["accion"] in ma.EJECUTABLES]
    # la reserva de otro agente, aunque esté liberada, sólo la cierra ese agente (puede reutilizar su entorno)
    rc = ma.construir_plan_cierre(c, lib, "Codex")
    assert any("sólo su agente" in x for x in rc["rechazos"]), rc["rechazos"]
    (m["pruebas"] / "vacia-vieja").mkdir()
    os.utime(m["pruebas"] / "vacia-vieja", (VIEJO, VIEJO))
    (m["pruebas"] / "vacia-nueva").mkdir()
    (m["pruebas"] / "vacia-sin-dueno").mkdir()
    os.utime(m["pruebas"] / "vacia-sin-dueno", (VIEJO, VIEJO))
    with open(m["b"] / "COORDINACION.md", "a", encoding="utf-8") as f:
        f.write("12/12/2026 Claude Code: reserva V C:/Atlas/pruebas/vacia-vieja y C:/Atlas/pruebas/vacia-nueva\n"
                "12/12/2026 Claude Code: reserva V LIBERADA C:/Atlas/pruebas/vacia-vieja C:/Atlas/pruebas/vacia-nueva\n")
    general = ma.construir_plan(c)
    assert accion(general, m["pruebas"] / "vacia-vieja") == ma.ELIMINAR
    assert accion(general, m["pruebas"] / "vacia-nueva") is None
    assert accion(general, m["pruebas"] / "vacia-sin-dueno") == ma.CONSERVAR
    escribir(lib / "evidencia" / "ultimo.txt", "recién escrito")
    rc = ma.construir_plan_cierre(contexto_de(m), lib, "Claude Code")
    assert any("trabajo aún en curso" in x for x in rc["rechazos"])
    with pytest.raises(SystemExit):
        ma.construir_plan_cierre(c, lib / "limpio", "Claude Code")  # sólo carpetas directas de pruebas
    # aplicar el cierre confirmado (sintético)
    os.utime(lib / "evidencia" / "ultimo.txt", (time.time() - 3600,) * 2)
    os.utime(lib / "evidencia", (time.time() - 3600,) * 2)
    c = contexto_de(m)
    cierre = ma.construir_plan_cierre(c, lib, "Claude Code")
    r = ma.aplicar(c, cierre, f"RETIRAR-{cierre['huella']}", 1000)
    assert not [o for o in r["omitidos"] if o["motivo"].startswith("error")], r["omitidos"]
    assert not (lib / "limpio").exists() and not (lib / "validar-kit").exists() and not (lib / "sim").exists()
    assert (lib / "evidencia" / "informe.md").exists() and (lib / "notas.md").exists() and (lib / "sinpush").exists()


def test_cli_periodico_y_estado(mundo, tmp_path, capsys):
    m = mundo
    cfg = escribir(tmp_path / "cfg.json", json.dumps(m["config"]))
    assert ma.main(["periodico", "--equipo", "CASA", "--config", str(cfg), "--salida", str(tmp_path / "inf")]) == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida["modo"] == "SIMULACION" and (tmp_path / "inf" / "ultimo_plan.md").exists()
    assert ma.main(["cerrar-trabajo", "--equipo", "CASA", "--config", str(cfg), "--carpeta", str(m["lib"]), "--agente", "Claude Code",
                    "--salida", str(tmp_path / "cierre.json")]) == 0
    capsys.readouterr()
    assert ma.main(["estado", "--equipo", "CASA", "--config", str(cfg)]) == 0
    estado = json.loads(capsys.readouterr().out)
    assert estado["habilitacion"]["modo"] == "simulacion" and estado["pendientes"] == []


def test_entornos_de_codex_y_sin_dueno_se_conservan_integros(mundo):
    m = mundo
    remoto = m["b"] / "remoto.git"
    cx = m["pruebas"] / "trabajo-ajeno-20261201"
    sh("worktree", "add", "--detach", str(cx / "motor"), "main", cwd=m["repo"])  # limpio y en remoto
    mundo_sintetico(cx / "mundo", remoto)
    escribir(cx / "pt" / "x.txt", "x")
    escribir(cx / "copia" / "datos_privados" / "x.json", "privado")
    escribir(m["b"] / "T" / "entorno-codex" / "a.txt", "reutilizable")
    escribir(m["b"] / "T" / "huerfano" / "a.txt", "viejo")
    t_sint = str(m["b"] / "T").replace("\\", "/")  # COORDINACION escribe rutas con «/» o «\\»
    with open(m["b"] / "COORDINACION.md", "a", encoding="utf-8") as f:
        f.write(f"12/12/2026 Codex: reserva W C:/Atlas/pruebas/trabajo-ajeno-20261201 usa {t_sint.upper()}/entorno-codex\n"
                "12/12/2026 13:00 Codex: reserva W LIBERADA C:/Atlas/pruebas/trabajo-ajeno-20261201\n"
                f"12/12/2026 Claude Code: nota sobre {t_sint}/huerfano\n")
    t = m["config"]["temporales"][0]
    for p in (cx, Path(t) / "entorno-codex", Path(t) / "huerfano"):
        envejecer(p)
    c = ma.contexto("CASA", {**m["config"], "temporales": [str(m["b"] / "T")] + m["config"]["temporales"][1:]})
    plan = ma.construir_plan(c)
    e = por_ruta(plan)[cx.resolve()]
    assert e["accion"] == ma.CONSERVAR and "entorno de Codex" in e["motivo"]
    assert not [x for x in plan["elementos"] if ma.dentro(x["ruta"], cx) and x["accion"] in ma.EJECUTABLES]
    assert accion(plan, m["b"] / "T" / "entorno-codex") == ma.CONSERVAR
    assert accion(plan, m["b"] / "T" / "huerfano") == ma.ELIMINAR  # citada sólo por Claude Code
    antes = huella_arbol(cx / "mundo")
    ma.habilitar(c, "aplicar", "HABILITAR-CASA", "prueba")
    r = ma.periodico(c, True, m["b"] / "informe")
    assert not [o for o in r["omitidos"] if o["motivo"].startswith("error")], r["omitidos"]
    assert (cx / "motor" / "a.txt").exists() and (cx / "pt").exists() and (cx / "copia").exists()
    assert huella_arbol(cx / "mundo") == antes and (m["b"] / "T" / "entorno-codex").exists()
    assert (m["pruebas"] / "sin-reserva" / "pt").exists() and not (m["b"] / "T" / "huerfano").exists()
    # Codex sí puede cerrar su propio trabajo
    cierre = ma.construir_plan_cierre(ma.contexto("CASA", m["config"]), cx, "Codex")
    assert not cierre["rechazos"] and accion(cierre, cx / "mundo") == ma.ELIMINAR
    assert accion(cierre, cx / "motor") == ma.RETIRAR_WORKTREE


def test_lo_que_por_nombre_es_de_codex_no_se_toca(mundo):
    m, lib = mundo, mundo["lib"]
    escribir(lib / "respaldo-codex" / "codex-sin-commit.patch", "trabajo de Codex")
    escribir(lib / "codex-avance.patch", "parche")
    escribir(lib / "limpio" / "codex_huellas.txt", "sin seguimiento")
    escribir(m["pruebas"] / "entorno-codex-20261101" / "x.txt", "x")
    with open(m["b"] / "COORDINACION.md", "a", encoding="utf-8") as f:
        f.write("12/12/2026 Claude Code: reserva Q LIBERADA C:/Atlas/pruebas/entorno-codex-20261101\n")
    envejecer(m["pruebas"])
    c = contexto_de(m)
    plan = ma.construir_plan(c)
    assert accion(plan, lib / "respaldo-codex") == ma.CONSERVAR
    assert accion(plan, lib / "limpio") == ma.CONSERVAR
    assert accion(plan, m["pruebas"] / "entorno-codex-20261101") == ma.CONSERVAR
    sueltos = por_ruta(plan)[lib.resolve()]
    assert sueltos["clase"] == "ARCHIVOS_SUELTOS" and "codex-avance.patch" not in sueltos["solo_archivos"]
    ma.habilitar(c, "aplicar", "HABILITAR-CASA", "prueba")
    r = ma.periodico(c, True, m["b"] / "informe")
    assert not [o for o in r["omitidos"] if o["motivo"].startswith("error")], r["omitidos"]
    assert (lib / "respaldo-codex" / "codex-sin-commit.patch").exists() and (lib / "codex-avance.patch").exists()
    assert (lib / "limpio" / "codex_huellas.txt").exists() and not (lib / "notas.md").exists()


def test_artefacto_anidado_bloquea_retiro_y_reanudacion(tmp_path):
    carpeta = tmp_path / "temporal"
    archivo = escribir(carpeta / "profundo" / "desktop.zip", b"unico")
    pl = ma.Plan({})
    assert pl.agregar(carpeta, "TEMPORAL", ma.ELIMINAR, "prueba")["accion"] == ma.CONSERVAR
    lapida = ma.lapida_de(carpeta, "prueba")
    carpeta.rename(lapida)
    with pytest.raises(ma.Omitido):
        ma.terminar_retiro(lapida, None, [])
    assert (lapida / archivo.relative_to(carpeta)).read_bytes() == b"unico"
