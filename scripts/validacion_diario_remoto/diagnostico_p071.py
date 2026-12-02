"""Reproduce una ingesta manual sintética en Electron y cuenta informes.

Uso: python diagnostico_p071.py CLOUD SALIDA DESKTOP COPIA COMMIT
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
        pc = vi.Instalacion('x', worker, origin, sys.argv[5])
        shutil.copytree(Path(vi.RAPIDOCR).parents[1], pc.local / 'Atlas' / 'runtime' / 'rapidocr')
        pc.env['ATLAS_IA_B1_OPERACIONAL'] = '0'
        pc.env.pop('OPENROUTESERVICE_API_KEY', None)
        shutil.copytree(Path(sys.argv[4]), pc.D)
        code, result, output = pc.preparar()
        assert code == 0 and result and result['copiada'], output
        code, result, output = pc.py('-m', 'atlas_core.estado_confirmado', '--raiz-atlas', str(pc.D), '--sembrar')
        assert code == 0 and result and result.get('sembrado'), output
        # La semilla de producción es parcial. Para la comparación se confirma
        # también el resto de la copia, exclusivamente en este Worker local.
        preparar = v.MUNDO / 'confirmar_copia.py'
        preparar.write_text('''import json,sys\nfrom pathlib import Path\nfrom atlas_core.escritor_operativo import lease_desde_entorno\nfrom atlas_core.estado_confirmado import rastreable\nr=Path(sys.argv[1])\nl=lease_desde_entorno(raiz=r)\nwith l:\n assert l.adquirir()\n rutas=[p.relative_to(r).as_posix() for p in r.rglob("*") if p.is_file() and rastreable(p.relative_to(r).as_posix())]\n resultado=l.custodia._confirmar_rutas(l,rutas)\n print(json.dumps({"confirmados":len(resultado)}))\n''', encoding='utf-8')
        code, result, output = pc.py(str(preparar), str(pc.L))
        assert code == 0 and result is not None, output
        inicial = vi.drive_coherente(worker, pc.D)
        assert inicial['ok'], f'La copia inicial no coincide con la marca: {inicial}'
        assert pc.abrir_desktop(), 'Electron no inició'
        # Sólo instrumenta el clon efímero del proceso manual, nunca el Motor instalado.
        cli = pc.motor / 'desktop_operacion_cli.py'
        original = cli.read_text(encoding='utf-8')
        probe = '''\nimport sys as _s, time as _t, json as _j, os as _o\n_p = _o.environ.get("ATLAS_P071_PRUEBA")\n_nombres = {"_adquirir_con_espera", "ingresar", "procesar_carpeta", "procesar_archivo", "reconciliar_estado_derivado", "generar_reporte_viajes", "_cerrar_custodia", "confirmar", "_publicar_bajo_turno"}\ndef _perfil(frame, event, arg):\n    if event in ("call", "return") and frame.f_code.co_name in _nombres and "atlas_core" in frame.f_code.co_filename:\n        caller = frame.f_back\n        with open(_p, "a", encoding="utf-8") as f: f.write(_j.dumps({"evento":event,"ns":_t.monotonic_ns(),"funcion":frame.f_code.co_name,"archivo":frame.f_code.co_filename,"llamador":caller.f_code.co_filename if caller else None})+"\\n")\n_s.setprofile(_perfil)\n'''
        # Sonda por envolturas: no intercepta cada llamada interna de Python.
        probe = '''\nimport os as _o, time as _t, json as _j, functools as _f, inspect as _i\nimport atlas_core.desktop_operacion as _d\nimport atlas_core.procesamiento_masivo as _m\nimport atlas_core.reconciliacion_estado_derivado as _r\nimport atlas_core.reporte_viajes as _v\nimport atlas_core.estado_confirmado as _e\nimport atlas_core.escritor_operativo as _w\n_p = _o.environ["ATLAS_P071_PRUEBA"]\ndef _wrap(obj, nombre):\n    original = getattr(obj, nombre)\n    @_f.wraps(original)\n    def wrapper(*args, **kwargs):\n        caller = _i.currentframe().f_back.f_code.co_filename\n        inicio = _t.monotonic_ns()\n        try: return original(*args, **kwargs)\n        finally:\n            fin = _t.monotonic_ns()\n            with open(_p, "a", encoding="utf-8") as f:\n                f.write(_j.dumps({"funcion":nombre,"inicio_ns":inicio,"fin_ns":fin,"llamador":caller})+"\\n")\n    setattr(obj, nombre, wrapper)\nfor _obj, _names in [(_d, ("_adquirir_con_espera", "ingresar")), (_m, ("procesar_archivo", "procesar_carpeta")), (_r, ("reconciliar_estado_derivado", "generar_reporte_viajes")), (_v, ("generar_reporte_viajes",)), (_e.CustodiaEstado, ("confirmar", "_publicar_bajo_turno")), (_e.ClienteEstado, ("confirmar",)), (_w.LeaseEscritorOperativo, ("_cerrar_custodia",))]:\n    for _name in _names: _wrap(_obj, _name)\n'''
        probe = 'import sys as _sys, pathlib as _pathlib\n_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))\n' + probe
        # Se modifica exclusivamente el CLI del clon aislado.
        cli.write_text(probe + original, encoding='utf-8')
        # Electron hereda el entorno al arrancar; reiniciar sólo la copia aislada.
        pc.cerrar_desktop()
        perfil_path = pc.local / 'Atlas' / 'cache' / 'p071_perfil.jsonl'
        perfil_path.parent.mkdir(parents=True, exist_ok=True)
        pc.env['ATLAS_P071_PRUEBA'] = str(perfil_path)
        assert pc.abrir_desktop(), 'Electron aislado no reinició'
        entrada = v.SALIDA / '990401.jpg'
        entrada.write_bytes(mundo_mbt.imagen_guia('990401'))
        worker.avanzar(60)
        start = time.monotonic()
        response = pc.cdp(f'window.atlasAPI.procesarImagenes([{json.dumps(str(entrada))}]).then(r => JSON.stringify(r))')
        elapsed = time.monotonic() - start
        refresco_inicio = time.monotonic()
        refresco = pc.cdp('intentarCargaAutomatica(true).then(() => "ok")')
        refresco_seg = time.monotonic() - refresco_inicio
        perfil = perfil_path.read_text(encoding='utf-8').splitlines() if perfil_path.exists() else []
        filas = vi.filas((pc.D / vi.DATASET).read_bytes())
        fila_nueva = next((f for f in filas if f.get('numero_transporte') == '0000990401'), {})
        result = {'segundos': elapsed, 'respuesta': response, 'perfil': [json.loads(x) for x in perfil],
                  'metricas_documento': json.loads(fila_nueva.get('metricas_procesamiento_json') or '{}'),
                  'refresco_seg': refresco_seg, 'refresco': refresco,
                  'apariciones': sum(f.get('numero_transporte') == '0000990401' for f in filas),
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
