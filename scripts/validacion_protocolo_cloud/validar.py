"""Cloud aislada: dos commits reales, nunca endpoints productivos."""
import json
import os
import subprocess
import sys
from pathlib import Path

MOTOR = Path(__file__).resolve().parents[2]
ANTIGUO = Path(sys.argv[1]).resolve()
CLOUD = Path(sys.argv[2]).resolve()
SALIDA = Path(sys.argv[3]).resolve()
if SALIDA.exists():
    raise SystemExit('La carpeta de salida debe ser nueva')
SALIDA.mkdir(parents=True)
sys.argv = [sys.argv[0], str(CLOUD), str(SALIDA)]
sys.path.insert(0, str(MOTOR / 'scripts' / 'validacion_diario_remoto'))
import validar as v

v.MUNDO.mkdir(parents=True)
w = v.Worker()
try:
    raiz = SALIDA / 'raiz'
    v.raiz_inicial(raiz)
    env = v.entorno(w, SALIDA / 'local')
    code, r, err = v.cli(env, '--raiz-atlas', str(raiz), '--sembrar')
    assert code == 0 and r and r.get('sembrado'), (r, err)
    w.p.stdin.write('sql UPDATE estado_operativo_marca SET protocolo_minimo = 3\n')
    w.p.stdin.flush()
    assert w.p.stdout.readline().startswith('SQL OK')
    antes = w.version()
    huellas = w.vigentes()
    dataset = (raiz / v.DATASET).read_bytes()
    env_old = dict(env, PYTHONPATH=str(ANTIGUO), LOCALAPPDATA=str(SALIDA / 'local-old'))
    script = MOTOR / 'scripts' / 'validacion_diario_remoto' / 'equipo.py'
    r_old = subprocess.run([sys.executable, str(script), 'turno_dataset', str(raiz), '900001'], cwd=ANTIGUO, env=env_old, capture_output=True, text=True, encoding='utf-8', timeout=120)
    assert 'ESCRITOR_PROTOCOLO_OBSOLETO' in r_old.stdout, (r_old.stdout, r_old.stderr)
    assert w.version() == antes and w.vigentes() == huellas and (raiz / v.DATASET).read_bytes() == dataset
    w.avanzar(60)
    r_new = subprocess.run([sys.executable, str(script), 'turno_dataset', str(raiz), '900002'], cwd=MOTOR, env=env, capture_output=True, text=True, encoding='utf-8', timeout=120)
    assert r_new.returncode == 0 and 'TURNO ' in r_new.stdout, (r_new.stdout, r_new.stderr)
    assert w.version() > antes and b'900002' in (raiz / v.DATASET).read_bytes()
    result = {'motor_antiguo': '5e3f3b9', 'motor_nuevo': '011cd312', 'protocolo_minimo': 3,
              'antiguo': r_old.stdout.strip(), 'nuevo': r_new.stdout.strip(), 'version_antes': antes,
              'version_despues': w.version()}
    (SALIDA / 'resultado.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))
finally:
    w.cerrar()
