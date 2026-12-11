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
             "10/12/2026 Code: reserva X C:/Atlas/pruebas/liberada-20261101/motor\n"
             "10/12/2026 Code: reserva X LIBERADA pruebas/liberada-20261101\n"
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
    assert accion(plan, lib / "paquete") == ma.ELIMINAR  # su asar existe en la distribución
    assert accion(plan, lib / "candidato") == ma.ARCHIVAR
    assert accion(plan, lib / "evidencia") == ma.ARCHIVAR
    assert accion(plan, lib) == ma.ARCHIVAR  # archivos sueltos (notas.md)
    assert accion(plan, m["pruebas"] / "activa-20261201") == ma.CONSERVAR
    assert accion(plan, m["pruebas"] / "reciente-20261211") == ma.CONSERVAR
    assert accion(plan, m["pruebas"] / "sin-reserva" / "pt") == ma.ELIMINAR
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
        ma.CONSERVAR, ma.CONSERVAR, ma.CONSERVAR, ma.ELIMINAR, ma.ARCHIVAR]
    assert accion(plan, res / "app.asar") is None
    local = m["local"]
    assert accion(plan, local / "respaldo-kit3") == ma.CONSERVAR  # recuperación de la instalación vigente
    assert accion(plan, local / "respaldo-kit4") == ma.ELIMINAR  # superado; asar en distribución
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
    for va in ("sim", "pt", "paquete", "clon", "candidato", "evidencia", "notas.md"):
        assert not (lib / va).exists(), va
    assert (m["pruebas"] / "activa-20261201" / "mbt").exists()
    assert (m["res"] / "app.asar").exists() and (m["res"] / "app.asar.antes-0").exists()
    assert not (m["res"] / "app.asar.antes-3").exists() and not (m["res"] / "app.asar.antes-4").exists()
    assert (m["local"] / "respaldo-kit3").exists() and not (m["local"] / "respaldo-kit4").exists()
    zips = list((m["disco"] / "Atlas-archivo" / "CASA").rglob("*.zip"))
    assert len(zips) == 6  # conextra, candidato, evidencia, sueltos, asar viejo, respaldo operacional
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
