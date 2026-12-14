import json, os, subprocess, sys
from pathlib import Path
base = Path(r'C:\Atlas\pruebas\acceso-integral-desktop-20261214')
motor = base / 'motor'
sys.argv = [__file__, str(base/'mundo'), r'C:\Atlas\pruebas\consolidacion-cloud-20261207\cloud', str(base/'desktop')]
sys.path.insert(0, str(motor/'scripts'/'validacion_multiempresa'))
import validar_alta as va
va.LOCAL = base/'ciclo_local'
va.LOCAL.mkdir(exist_ok=True)
w = va.Worker({})
try:
    env = va.env_mbt()
    env.update(ATLAS_CLOUD_MOBILE_URL=w.url, ATLAS_DATA_DIR=str(va.MBT), PYTHONPATH=str(motor))
    r = va.correr([sys.executable, '-B', '-m', 'atlas_core.estado_confirmado', '--raiz-atlas', str(va.MBT), '--sembrar'], env)
    print('SIEMBRA', r.returncode, (r.stdout+r.stderr)[-1200:], flush=True)
    if r.returncode: raise SystemExit(1)
    def u(*args, sesion='', password=''):
        e = dict(env)
        if sesion: e['ATLAS_SESION'] = sesion
        p=va.correr([sys.executable,'-B',str(motor/'usuarios_atlas.py'),*args],e,entrada=password+'\n')
        return p.returncode, json.loads(p.stdout.strip().splitlines()[-1])
    rc, ses = u('iniciar-sesion','--usuario','mbt.admin',password='clave-mbt-admin-1')
    assert rc == 0, (rc,ses)
    rc, resultado = u('restablecer-contrasena','--usuario','mbt.admin',sesion=ses['sesion'],password='Clave-ciclo-sintetica-2026')
    print('RESTABLECER', rc, resultado.get('resultado'), resultado.get('codigo'), flush=True)
    assert rc == 0
finally:
    w.cerrar()
