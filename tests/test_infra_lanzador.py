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
