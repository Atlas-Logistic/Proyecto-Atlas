"""Validacion aislada con copia real y Desktop empaquetado. No imprime datos privados."""
import hashlib, json, os, shutil, sys, time, traceback
from pathlib import Path
BASE=Path(r'C:\Atlas\pruebas\rutas-reales-confirmadas-20261211')
CLOUD=Path(r'C:\Atlas\pruebas\consolidacion-cloud-20261207\cloud')
sys.argv=[__file__,str(CLOUD),str(BASE/'ejecucion-3'),str(BASE/'candidato'),'1ffd69c',str(BASE/'fixture'/'Atlas'),'tarjeta']
import validar_resolucion_tarjetas as t
v, vi, vp = t.v, t.vi, t.vp
FOLIOS=('493364','493358')
DIRECCIONES={'493364':'SANTA ISABEL 585, LAMPA','493358':'AVENIDA CAMINO A MELIPILLA 10800, MAIPU'}
MOTIVOS={'493364':'GEOCODIFICACION_CONTRADICE_COMUNA_CONFIRMADA','493358':'MULTIPLES_UBICACIONES_DISPERSAS'}

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def originales(ledger):
    return {g:[digest(a) for a in ledger['aplicaciones'] if a.get('tipo')=='DESTINO_OPERACIONAL_DOCUMENTO' and str((a.get('documento') or {}).get('numero_guia'))==g] for g in FOLIOS}
def ids_ruta(worker):
    data=t.nube_json(worker,t.PENDIENTES)
    return {g:[d['decision_id'] for d in data['decisiones'] if (d.get('contexto') or {}).get('revision_ruta_destino_confirmado') and str((d.get('documento') or {}).get('numero_guia'))==g] for g in FOLIOS}
def registrar(nombre, ok, detalle=None):
    v.registrar(nombre,ok,detalle)
    if not ok: raise AssertionError(nombre)

worker=pc=None
v.SALIDA.mkdir(parents=True,exist_ok=True)
try:
    assert not v.MUNDO.exists()
    v.MUNDO.mkdir(parents=True)
    worker=v.Worker(usuarios=[vp.CHOFER])
    assert worker.url.startswith('https://127.0.0.1:')
    pc=vi.Instalacion('real',worker,v.MOTOR,'1ffd69c')
    pc.env.update(ATLAS_IA_B1_OPERACIONAL='0', ATLAS_DATA_DIR=str(pc.D), ATLAS_CATALOGOS_DIR=str(pc.D/'catalogos_privados'))
    stage=pc.dir/'stage'/'Atlas'
    shutil.copytree(BASE/'fixture'/'Atlas',stage)
    pc.env.update(ATLAS_DATA_DIR=str(stage), ATLAS_CATALOGOS_DIR=str(stage/'catalogos_privados'))
    ledger_path=stage/t.LEDGER
    original=originales(json.loads(ledger_path.read_text(encoding='utf-8-sig')))
    registrar('Dos confirmaciones originales presentes',all(len(original[g])==1 for g in FOLIOS))
    before=hashlib.sha256(ledger_path.read_bytes()).hexdigest()
    code='''import json,sys
from pathlib import Path
from atlas_core.decisiones_pendientes import regenerar_decisiones_persistidas,generar_artefacto
r=Path(sys.argv[1]); actual=r/'operacion/actual'; p=actual/'decisiones_pendientes.json'
d=json.loads(p.read_text(encoding='utf-8-sig')); ds=regenerar_decisiones_persistidas(decisiones=d.get('decisiones',[]),carpeta_catalogos=r/'catalogos_privados',ruta_dataset=actual/'analisis_completo_guias.csv')
generar_artefacto(ruta_dataset=actual/'analisis_completo_guias.csv',carpeta_catalogos=r/'catalogos_privados',decisiones=ds)
print(json.dumps({'ok':True}))'''
    c,r,log=pc.py('-c',code,str(stage),timeout=300)
    registrar('Regeneracion aislada sin modificar ledger',c==0 and bool(r and r.get('ok')) and hashlib.sha256(ledger_path.read_bytes()).hexdigest()==before, {'codigo':c,'salida':log[-500:] if c else ''})
    shutil.copytree(stage,pc.D)
    pc.env.update(ATLAS_DATA_DIR=str(pc.D), ATLAS_CATALOGOS_DIR=str(pc.D/'catalogos_privados'))
    c,r,log=pc.preparar(); registrar('Copia de trabajo aislada preparada',c==0 and bool(r and r.get('copiada')),{'codigo':c})
    c,r,log=pc.py('-m','atlas_core.estado_confirmado','--raiz-atlas',str(pc.D),'--sembrar'); registrar('Custodia de prueba inicializada',c==0 and bool(r and r.get('sembrado')),{'codigo':c})
    ids=ids_ruta(worker)
    registrar('Una tarjeta por guia para rutas pendientes',all(len(ids[g])==1 for g in FOLIOS))
    ledger=t.nube_json(worker,t.LEDGER); registrar('Confirmaciones originales conservadas al publicar',originales(ledger)==original)
    pendiente=t.nube_json(worker,t.PENDIENTES)
    byid={d['decision_id']:d for d in pendiente['decisiones']}
    registrar('Las tarjetas conservan las causas reales',all(byid[ids[g][0]]['motivos'][0]==MOTIVOS[g] for g in FOLIOS))
    registrar('Desktop empaquetado abre',pc.abrir_desktop())
    t.js(pc,'window.__GUIA_DE = '+json.dumps({ids[g][0]:g for g in FOLIOS})+'; return true;')
    pantalla=t.bandeja_desktop(pc)
    registrar('Ambas tarjetas visibles en Desktop',all(ids[g][0] in pantalla.get('ids',[]) for g in FOLIOS))
    for g in FOLIOS:
        ident=ids[g][0]
        previa=t.tarjeta_enviar(pc,ident,DIRECCIONES[g])
        registrar(g+': B1 presenta vista previa',previa.get('estado')=='PREVIEW_PENDIENTE',{'estado':previa.get('estado'),'mensaje':str(previa.get('mensaje') or '')[:300]})
        fin=t.tarjeta_boton(pc,ident,'sí')
        registrar(g+': B1 aplica correccion',fin.get('estado')=='EJECUTADA',{'estado':fin.get('estado'),'ruta_pendiente':bool(fin.get('ruta_pendiente'))})
        time.sleep(3)
        destinos=t.nube_json(worker,t.LEDGER)
        after=originales(destinos)
        registrar(g+': asiento original preservado',all(all(h in after[x] for h in original[x]) for x in FOLIOS))
        vigente=t.destino_confirmado(worker,g)
        ruta=(vigente or {}).get('ruta') or {}
        try:
            km_positivos = float(ruta.get('distancia_km') or 0) > 0
        except (TypeError, ValueError):
            km_positivos = False
        valida = (ruta.get('estado_ruta') == 'RUTA_CALCULADA' and km_positivos
                  and ruta.get('comuna') == (vigente or {}).get('destino', {}).get('comuna'))
        nuevas=ids_ruta(worker)
        if valida:
            pantalla=t.esperar_bandeja_sin(pc,ident,90)
            registrar(g+': ruta valida y tarjeta desaparece',not nuevas[g] and ident not in pantalla.get('ids',[]),{'ruta_valida':True})
        else:
            registrar(g+': sin ruta valida permanece revision',len(nuevas[g])==1,{'ruta_valida':False,'motivo':ruta.get('motivo')})
    final=ids_ruta(worker)
    registrar('Ambas rutas resueltas sin tarjetas',all(not final[g] for g in FOLIOS))
except BaseException:
    v.CHECKS.append({'check':'excepcion','ok':False,'detalle':traceback.format_exc()[-3000:]})
    print('FALLA ejecucion; ver evidencia local',flush=True)
finally:
    if pc: pc.cerrar_desktop()
    if worker: worker.cerrar()
    (v.SALIDA/'resultado.json').write_text(json.dumps(v.CHECKS,ensure_ascii=False,indent=2),encoding='utf-8')
print('RESULTADO',sum(bool(x['ok']) for x in v.CHECKS),'/',len(v.CHECKS),flush=True)
raise SystemExit(1 if any(not x['ok'] for x in v.CHECKS) else 0)
