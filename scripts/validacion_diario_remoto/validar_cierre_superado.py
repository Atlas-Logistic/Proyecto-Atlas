"""Ensayo aislado: Worker local, diario superado y preflight real."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
import validar as v

v.MUNDO.mkdir(parents=True, exist_ok=False)
w = v.Worker()
try:
    a, b = v.MUNDO / 'a', v.MUNDO / 'b'
    ra, rb = a / 'Atlas', b / 'Atlas'
    ea, eb = v.entorno(w, a / 'local'), v.entorno(w, b / 'local')
    v.raiz_inicial(ra)
    code, result, error = v.cli(ea, '--raiz-atlas', str(ra), '--sembrar')
    assert code == 0, error
    shutil.copytree(ra, rb)
    proc = v.equipo(ea, 'trabajar', str(ra), '900003', esperar=False)
    linea = proc.stdout.readline().strip()
    assert linea.startswith('ESCRITO '), linea
    diario = json.loads(linea.split(' ', 1)[1])
    v.matar(proc)
    w.avanzar(11*60)
    turno, error = v.equipo(eb, 'turno_dataset', str(rb), '900004')
    assert turno, error
    w.avanzar(60)
    previo = w.vigentes()
    huella_local = v.sha_archivo(rb / v.DATASET)
    recursos = v.MUNDO / 'resources'; recursos.mkdir(); (recursos / 'app.asar').write_bytes(b'prueba')
    comando_preflight = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(v.MOTOR / 'scripts/migracion_p0/preflight.ps1'), '-Motor', str(v.MOTOR), '-Raiz', str(rb), '-RaizTrabajo', str(v.MUNDO / 'trabajo'), '-LocalAppData', eb['LOCALAPPDATA'], '-DesktopRecursos', str(recursos), '-Python', sys.executable]
    antes = subprocess.run(comando_preflight, env=eb, capture_output=True, text=True, timeout=120)
    assert antes.returncode != 0 and 'Diarios abiertos en Cloud' in antes.stdout, antes.stdout + antes.stderr
    def cierre(*args):
        r = subprocess.run([sys.executable, '-m', 'atlas_core.cierre_diario_superado', '--raiz-atlas', str(rb), '--diario', diario['diario'], *args], cwd=v.MOTOR, env=eb, capture_output=True, text=True, encoding='utf-8', timeout=120)
        return r
    r = cierre()
    assert r.returncode == 0, r.stderr
    previa = json.loads(r.stdout)
    assert any(x['estado'] == 'VERSION_POSTERIOR' for x in previa['rutas'])
    r = cierre('--huella-previa', previa['huella_previa'], '--autorizado-por', 'JAVIER', '--confirmacion', 'AUTORIZO CIERRE ADMINISTRATIVO')
    assert r.returncode == 0, r.stderr
    resultado = json.loads(r.stdout)
    despues = w.vigentes()
    assert despues[diario['diario']] is None
    assert despues[resultado['diario_preservado']] == diario['sha256']
    assert all(despues.get(k) == s for k, s in previo.items() if not k.startswith('.atlas_custodia/'))
    assert v.sha_archivo(rb / v.DATASET) == huella_local
    preflight = subprocess.run(comando_preflight, env=eb, capture_output=True, text=True, timeout=120)
    assert preflight.returncode == 0, preflight.stdout + preflight.stderr
    print(json.dumps({'estado': 'OK', 'cierre': resultado, 'preflight': preflight.stdout}, ensure_ascii=False))
finally:
    w.cerrar()
