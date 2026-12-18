"""Comprueba el lanzador PowerShell sin abrir Electron ni contactar Cloud."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.skipif(os.name != "nt", reason="Lanzador Windows")
@pytest.mark.parametrize(("salida", "codigo"), [
    ("print('SIN_VERIFICAR')", 0),
    ("print('ARRANQUE_BLOQUEADO'); raise SystemExit(2)", 2),
    ("raise SystemExit(9)", 2),
    ("pass", 2),
])
def test_lanzador_aislado(tmp_path, salida, codigo):
    script = Path(__file__).resolve().parents[1] / "scripts/iniciar_atlas.ps1"
    ruta = tmp_path / "config.json"
    ruta.write_text(json.dumps(dict(proyecto=str(tmp_path), python=sys.executable)), encoding="utf8")
    (tmp_path / "actualizar_atlas.py").write_text(salida, encoding="utf8")
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "TEMP", "TMP", "ATLAS_PRUEBAS_AISLAMIENTO"}}
    env.update(LOCALAPPDATA=str(tmp_path), USERPROFILE=str(tmp_path), HOME=str(tmp_path))
    prueba = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive",
                             "-ExecutionPolicy", "RemoteSigned", "-File",
                             str(script), "-Config", str(ruta), "-SoloActualizar"],
                            cwd=tmp_path, env=env, capture_output=True, timeout=30)
    assert prueba.returncode == codigo, prueba.stderr[-300:]
    assert (tmp_path / "Atlas/logs/actualizacion_inicio.log").exists()


@pytest.mark.skipif(os.name != "nt", reason="Lanzador Windows")
@pytest.mark.parametrize(("salida", "bloquea"), [
    ("print('SIN_VERSION_PUBLICADA')", False),
    ("print('ARRANQUE_BLOQUEADO'); raise SystemExit(2)", True),
    ("raise SystemExit(9)", True),
    ("pass", True),
])
def test_lanzador_como_acceso_directo(tmp_path, salida, bloquea):
    """El acceso directo oficial invoca el lanzador con -Command "& 'script'" (no -File).
    Con -Command, asignar $LASTEXITCODE en el script creaba una variable local que ocultaba el
    código real de Python: el lanzador bloqueaba siempre la apertura (CASA, 18/12/2026)."""
    script = Path(__file__).resolve().parents[1] / "scripts/iniciar_atlas.ps1"
    ruta = tmp_path / "config.json"
    ruta.write_text(json.dumps(dict(proyecto=str(tmp_path), python=sys.executable)), encoding="utf8")
    (tmp_path / "actualizar_atlas.py").write_text(salida, encoding="utf8")
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "TEMP", "TMP", "ATLAS_PRUEBAS_AISLAMIENTO"}}
    env.update(LOCALAPPDATA=str(tmp_path), USERPROFILE=str(tmp_path), HOME=str(tmp_path))
    orden = (f"if (Test-Path -LiteralPath '{script}') {{ & '{script}' -Config '{ruta}' -SoloActualizar; "
             "exit $LASTEXITCODE }")
    prueba = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                             "-Command", orden], cwd=tmp_path, env=env, capture_output=True, timeout=30)
    registro = (tmp_path / "Atlas/logs/actualizacion_inicio.log").read_text(encoding="utf-8-sig")
    assert ("Actualización no ejecutada" in registro) is bloquea, registro
    assert (prueba.returncode != 0) is bloquea, prueba.stderr[-300:]
