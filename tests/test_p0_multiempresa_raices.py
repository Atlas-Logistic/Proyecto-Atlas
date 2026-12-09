"""P0 (raíz publicada + raíz de trabajo) con varias empresas: raíces autorizadas por empresa.

La puerta multiempresa corre al importar ``atlas_core``, ANTES de la redirección
P0: la guarda debe reconocer como propia la raíz de trabajo declarada por la
propia empresa (su ``raiz_publicada.json``) y vetar las raíces de trabajo de las
demás. Cada caso corre en un proceso propio (la guarda es irreversible).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import atlas_core.aislamiento_empresas as ae
from tests.test_aislamiento_empresas import mundo  # noqa: F401
from tests.test_multiempresa_integracion import MOTOR, NORTE, SUR, _entorno

PRELUDIO = textwrap.dedent("""\
    import os, sys, json
    from pathlib import Path
    import atlas_core
    import atlas_core.aislamiento_empresas as ae
    R = {k: Path(v) for k, v in json.loads(sys.argv[1]).items()}
    def vetado(f, codigo="ACCESO_ENTRE_EMPRESAS"):
        try:
            f()
        except ae.ErrorAislamiento as e:
            assert e.codigo == codigo, e.codigo
            return
        raise SystemExit("NO VETADO")
    def sondas(raiz):
        m = raiz / "catalogos_privados" / "choferes.json"
        for f in (lambda: os.stat(m), lambda: os.path.exists(m), lambda: open(m).read(), lambda: Path(m).write_text("x"),
                  lambda: list(Path(raiz).iterdir()), lambda: (raiz / "nuevo.txt").write_text("x")):
            vetado(f)
    """)


def _configurar(local: Path, empresa: str | None, publicada: Path, trabajo: Path) -> None:
    carpeta = local / "Atlas" if empresa is None else local / "Atlas" / "empresas" / empresa
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "raiz_publicada.json").write_text(json.dumps({"raiz_trabajo": str(trabajo), "raiz_publicada": str(publicada)}),
                                                 encoding="utf-8")


@pytest.fixture
def p0(mundo, tmp_path):  # noqa: F811 - fixture importada
    """MBT y Norte en P0 (cada una con su raíz de trabajo local); Sur sin P0. Atlas_empresas presente."""
    mbt, a, b = mundo
    local = Path(os.environ["LOCALAPPDATA"])
    trabajo = tmp_path / "AtlasTrabajo"
    t_mbt = trabajo / "Atlas"
    t_norte = trabajo / ae.CARPETA_EMPRESAS / NORTE
    shutil.copytree(mbt, t_mbt)
    shutil.copytree(a.raiz, t_norte)
    _configurar(local, None, mbt, t_mbt)
    _configurar(local, NORTE, a.raiz, t_norte)
    assert (mbt.parent / ae.CARPETA_EMPRESAS).is_dir()
    rutas = {"mbt": mbt, "norte": a.raiz, "sur": b.raiz, "t_mbt": t_mbt, "t_norte": t_norte, "local": local}
    return mundo, rutas


def _correr(mundo, empresa, rutas, cuerpo) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", PRELUDIO + textwrap.dedent(cuerpo), json.dumps({k: str(v) for k, v in rutas.items()})],
                          capture_output=True, text=True, env=_entorno(mundo, empresa), cwd=MOTOR, timeout=180)


def _ok(r: subprocess.CompletedProcess) -> str:
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


def test_mbt_p0_con_otras_empresas_opera_en_su_raiz_de_trabajo(p0):
    mundo, rutas = p0
    salida = _ok(_correr(mundo, None, rutas, """
        assert Path(os.environ["ATLAS_DATA_DIR"]) == R["t_mbt"], os.environ["ATLAS_DATA_DIR"]
        assert ae._guarda is not None and ae._guarda["empresa_id"] == "mbt"
        ae.exigir_raiz_de_proceso(R["t_mbt"])        # la de trabajo propia
        ae.exigir_raiz_de_proceso(R["mbt"])          # la publicada propia, como siempre
        for ajena in ("norte", "sur", "t_norte"):
            vetado(lambda: ae.exigir_raiz_de_proceso(R[ajena]), "RAIZ_DE_OTRA_EMPRESA")
        from atlas_core.exclusion_local import TurnoEscritura
        with TurnoEscritura(R["t_mbt"]):
            (R["t_mbt"] / "operacion" / "actual" / "escrito.txt").write_text("mbt")
        for ajena in ("norte", "sur", "t_norte"):
            sondas(R[ajena])
        print("OK")
    """))
    assert salida.strip() == "OK"


def test_otra_empresa_p0_opera_en_su_raiz_de_trabajo_y_no_ve_la_de_mbt(p0):
    mundo, rutas = p0
    salida = _ok(_correr(mundo, NORTE, rutas, """
        assert Path(os.environ["ATLAS_DATA_DIR"]) == R["t_norte"], os.environ["ATLAS_DATA_DIR"]
        ae.exigir_raiz_de_proceso(R["t_norte"])
        ae.exigir_raiz_de_proceso(R["norte"])
        for ajena in ("mbt", "t_mbt", "sur"):
            vetado(lambda: ae.exigir_raiz_de_proceso(R[ajena]), "RAIZ_DE_OTRA_EMPRESA")
        from atlas_core.exclusion_local import TurnoEscritura
        with TurnoEscritura(R["t_norte"]):
            (R["t_norte"] / "catalogos_privados" / "escrito.txt").write_text("norte")
        for ajena in ("mbt", "t_mbt", "sur"):
            sondas(R[ajena])
        print("OK")
    """))
    assert salida.strip() == "OK"


def test_empresa_sin_p0_no_ve_las_raices_de_trabajo_ajenas(p0):
    mundo, rutas = p0
    salida = _ok(_correr(mundo, SUR, rutas, """
        assert Path(os.environ["ATLAS_DATA_DIR"]) == R["sur"]
        ae.exigir_raiz_de_proceso(R["sur"])
        for ajena in ("t_mbt", "t_norte"):
            vetado(lambda: ae.exigir_raiz_de_proceso(R[ajena]), "RAIZ_DE_OTRA_EMPRESA")
            sondas(R[ajena])
        print("OK")
    """))
    assert salida.strip() == "OK"


@pytest.mark.parametrize("empresa, destino", [
    (None, "norte"),      # MBT declara como trabajo la raíz de otra empresa
    (None, "t_norte"),    # ... o la de trabajo de otra empresa
    (NORTE, "mbt"),       # otra empresa declara la raíz publicada de MBT
    (NORTE, "t_mbt"),     # ... o la de trabajo de MBT
    (NORTE, "local"),     # ... o la carpeta local de MBT (donde viven sus credenciales y estado)
])
def test_raiz_de_trabajo_que_invade_lo_ajeno_falla_cerrado(p0, empresa, destino):
    mundo, rutas = p0
    publicada = rutas["mbt"] if empresa is None else rutas["norte"]
    _configurar(rutas["local"], empresa, publicada, rutas[destino])
    r = _correr(mundo, empresa, rutas, "print('ARRANCO')")
    assert r.returncode != 0 and "ARRANCO" not in r.stdout
    assert "RAIZ_TRABAJO_INVALIDA" in r.stderr, r.stderr[-800:]


def test_configuracion_de_otra_raiz_publicada_no_autoriza_nada(p0):
    """Un raiz_publicada.json que no corresponde a la raíz de la empresa no se redirige ni se acepta."""
    mundo, rutas = p0
    otra = rutas["local"].parent / "otra_publicada"
    otra.mkdir()
    _configurar(rutas["local"], NORTE, otra, rutas["t_norte"])
    salida = _ok(_correr(mundo, NORTE, rutas, """
        assert Path(os.environ["ATLAS_DATA_DIR"]) == R["norte"]
        vetado(lambda: ae.exigir_raiz_de_proceso(R["t_norte"]), "RAIZ_DE_OTRA_EMPRESA")
        print("OK")
    """))
    assert salida.strip() == "OK"


def test_mbt_sin_otras_empresas_sigue_sin_guarda(tmp_path, monkeypatch):
    """Como CASA hoy: MBT sola en P0 no activa la guarda (no cambia nada)."""
    local = tmp_path / "local"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    mbt = tmp_path / "Mi unidad" / "Atlas"
    (mbt / "operacion" / "actual").mkdir(parents=True)
    t_mbt = tmp_path / "AtlasTrabajo" / "Atlas"
    shutil.copytree(mbt, t_mbt)
    _configurar(local, None, mbt, t_mbt)
    env = {k: v for k, v in os.environ.items() if not k.startswith("ATLAS_")}
    env.update(PYTHONPATH=str(MOTOR), ATLAS_DATA_DIR=str(mbt), LOCALAPPDATA=str(local))
    r = subprocess.run([sys.executable, "-c", "import os, atlas_core, atlas_core.aislamiento_empresas as ae;"
                        "print(ae._guarda is None, os.environ['ATLAS_DATA_DIR'])"],
                       capture_output=True, text=True, env=env, cwd=MOTOR, timeout=120)
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["True", str(t_mbt)]
