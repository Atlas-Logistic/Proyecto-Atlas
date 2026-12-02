"""Reproduce una ingesta manual sintética en Electron y cuenta informes.

Uso: python diagnostico_p071.py CLOUD SALIDA DESKTOP
SALIDA debe ser un directorio nuevo y exclusivo de esta prueba.
"""
import json
import shutil
import sys
import time
from pathlib import Path

sys.argv.append(str(Path(sys.argv[2]) / '_sin_paquetes'))
import validar as v
import validar_integral as vi
import mundo_mbt


def main():
    if v.SALIDA.exists():
        raise RuntimeError('La salida debe ser nueva; no se borra nada')
    v.MUNDO.mkdir(parents=True)
    worker = v.Worker(usuarios=[])
    pc = None
    try:
        assert worker.url.startswith('https://127.0.0.1:')
        origin = v.MUNDO / 'origin.git'
        vi.git(v.MUNDO, 'clone', '-q', '--bare', '--shared', str(v.MOTOR), str(origin))
        pc = vi.Instalacion('x', worker, origin, '156afdab2abff91f3f022a456cd5d111dabaf7f1')
        shutil.copytree(Path(vi.RAPIDOCR).parents[1], pc.local / 'Atlas' / 'runtime' / 'rapidocr')
        pc.env['ATLAS_IA_B1_OPERACIONAL'] = '0'
        pc.env.pop('OPENROUTESERVICE_API_KEY', None)
        mundo_mbt.construir(pc.D, ['900001', '900002'])
        code, result, output = pc.preparar()
        assert code == 0 and result and result['copiada'], output
        code, result, output = pc.py('-m', 'atlas_core.estado_confirmado', '--raiz-atlas', str(pc.D), '--sembrar')
        assert code == 0 and result and result.get('sembrado'), output
        assert pc.abrir_desktop(), 'Electron no inició'
        # Sólo instrumenta el clon efímero del proceso manual, nunca el Motor instalado.
        cli = pc.motor / 'desktop_operacion_cli.py'
        original = cli.read_text(encoding='utf-8')
        probe = '''\nimport sys as _s, time as _t, json as _j, os as _o\n_p = _o.environ.get("ATLAS_P071_PRUEBA")\ndef _perfil(frame, event, arg):\n    if event in ("call", "return") and frame.f_code.co_name == "generar_reporte_viajes" and frame.f_code.co_filename.endswith("reporte_viajes.py"):\n        caller = frame.f_back\n        with open(_p, "a", encoding="utf-8") as f: f.write(_j.dumps({"evento":event,"ns":_t.monotonic_ns(),"archivo":frame.f_code.co_filename,"llamador":caller.f_code.co_filename if caller else None})+"\\n")\n_s.setprofile(_perfil)\n'''
        # El docstring debe seguir primero.
        cli.write_text(probe + original, encoding='utf-8')
        # Electron hereda el entorno al arrancar; reiniciar sólo la copia aislada.
        pc.cerrar_desktop()
        perfil_path = pc.local / 'Atlas' / 'cache' / 'p071_perfil.jsonl'
        perfil_path.parent.mkdir(parents=True, exist_ok=True)
        pc.env['ATLAS_P071_PRUEBA'] = str(perfil_path)
        assert pc.abrir_desktop(), 'Electron aislado no reinició'
        entrada = v.SALIDA / '900401.jpg'
        entrada.write_bytes(mundo_mbt.imagen_guia('900401'))
        worker.avanzar(60)
        start = time.monotonic()
        response = pc.cdp(f'window.atlasAPI.procesarImagenes([{json.dumps(str(entrada))}]).then(r => JSON.stringify(r))')
        elapsed = time.monotonic() - start
        perfil = perfil_path.read_text(encoding='utf-8').splitlines() if perfil_path.exists() else []
        filas = vi.filas((pc.D / vi.DATASET).read_bytes())
        result = {'segundos': elapsed, 'respuesta': response, 'perfil': [json.loads(x) for x in perfil],
                  'apariciones': sum(f.get('numero_transporte') == '0000900401' for f in filas),
                  'drive_confirmado': vi.drive_coherente(worker, pc.D)}
        (v.SALIDA / 'resultado.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False))
        if response.get('error') or result['apariciones'] != 1 or not result['drive_confirmado']['ok']:
            raise RuntimeError('El ensayo no confirmó una única guía en el estado publicado')
    finally:
        if pc: pc.cerrar_desktop()
        worker.cerrar()


if __name__ == '__main__':
    main()
