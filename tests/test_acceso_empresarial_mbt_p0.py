"""Acceso empresarial MBT con el CLI y raíces multiempresa sintéticas."""
import json
import subprocess
import sys

from atlas_core.mobile import hash_password
from tests.test_aislamiento_empresas import mundo  # noqa: F401
from tests.test_multiempresa_integracion import MOTOR, NORTE, _entorno


def _cli(env, *args, password=None, sesion=None):
    e = dict(env)
    e['PYTHONIOENCODING'] = 'utf-8'
    if sesion:
        e['ATLAS_SESION'] = sesion
    p = subprocess.run([sys.executable, '-B', str(MOTOR / 'usuarios_atlas.py'), *args],
                       input=(password + '\n') if password is not None else None,
                       capture_output=True, text=True, encoding='utf-8', env=e, cwd=MOTOR, timeout=60)
    return p.returncode, json.loads(p.stdout)


def test_cuenta_mbt_existente_ingreso_cierre_y_aislamiento(mundo):
    mbt, norte, _sur = mundo
    registro = {'version': 1, 'empresa_id': 'mbt', 'exigir_identidad': True,
                'usuarios': [{'usuario': 'admin.mbt', 'nombre': 'Admin MBT',
                              'rol': 'administrador_empresa', 'activo': True,
                              'credencial_version': 1, 'password_hash': hash_password('clave-ficticia-mbt-2026')}],
                'auditoria': []}
    ruta = mbt / 'catalogos_privados' / 'desktop_usuarios.json'
    ruta.write_text(json.dumps(registro), encoding='utf-8')
    antes = ruta.read_bytes()
    env = _entorno(mundo, None)
    ajeno = _entorno(mundo, NORTE)
    codigo, ingreso = _cli(env, 'iniciar-sesion', '--usuario', 'admin.mbt', password='clave-ficticia-mbt-2026')
    assert codigo == 0 and ingreso['empresa_id'] == 'mbt' and ingreso['rol'] == 'administrador_empresa'
    secreto = ingreso['sesion']
    codigo, identidad = _cli(env, 'quien-soy', sesion=secreto)
    assert codigo == 0 and identidad['usuario'] == 'admin.mbt'
    codigo, rechazo = _cli(ajeno, 'quien-soy', sesion=secreto)
    assert codigo == 77 and rechazo['codigo'] in ('SESION_INVALIDA', 'SESION_DE_OTRA_EMPRESA')
    codigo, rechazo = _cli(ajeno, 'iniciar-sesion', '--usuario', 'admin.mbt', password='clave-ficticia-mbt-2026')
    assert codigo == 77 and rechazo['codigo'] == 'CREDENCIALES_INVALIDAS'
    codigo, salida = _cli(env, 'cerrar-sesion', sesion=secreto)
    assert codigo == 0 and salida['cerrada'] is True
    codigo, rechazo = _cli(env, 'quien-soy', sesion=secreto)
    assert codigo == 77 and rechazo['codigo'] == 'SESION_INVALIDA'
    assert ruta.read_bytes() == antes


from tests.test_identidad_cloud import mundo as mundo_identidad  # noqa: F401,E402
from atlas_core import identidad as idn  # noqa: E402
import pytest  # noqa: E402


def test_restablecer_cuenta_existente_sin_duplicar_y_revocar_sesion(mundo_identidad):
    registro = mundo_identidad['registro']
    registro['usuarios'].append({'usuario': 'admin.mbt', 'nombre': 'Admin MBT',
                                 'rol': idn.ROL_ADMIN, 'activo': True, 'credencial_version': 1,
                                 'password_hash': hash_password('clave-ficticia-anterior')})
    anterior = idn.iniciar_sesion('admin.mbt', 'clave-ficticia-anterior')['sesion']
    admin = idn.validar_sesion(anterior)
    idn.modificar_usuario('admin.mbt', 'restablecer', password='clave-ficticia-nueva', sesion=admin)
    assert len(registro['usuarios']) == 1
    with pytest.raises(idn.ErrorIdentidad) as exc:
        idn.validar_sesion(anterior)
    assert exc.value.codigo == 'SESION_REVOCADA'
    with pytest.raises(idn.ErrorIdentidad):
        idn.iniciar_sesion('admin.mbt', 'clave-ficticia-anterior')
    nueva = idn.iniciar_sesion('admin.mbt', 'clave-ficticia-nueva')['sesion']
    assert idn.exigir(idn.GESTIONAR, idn.validar_sesion(nueva))['rol'] == idn.ROL_ADMIN
    assert idn.cerrar_sesion(nueva)
