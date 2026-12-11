"""Validacion aislada combinada: Desktop empaquetado, Motor integrado, datos sinteticos."""
import hashlib, json, os, sys, time, traceback
from pathlib import Path
sys.argv=[__file__,r'C:\Atlas\pruebas\consolidacion-cloud-20261207\cloud',r'C:\Atlas\pruebas\integracion-suspension-20261211\ejecucion',r'C:\Atlas\pruebas\integracion-suspension-20261211\candidato',r'C:\Atlas\pruebas\integracion-suspension-20261211\sin-paquetes']
import validar as v
import validar_integral as vi
import validar_pull as vp
import mundo_mbt
sys.argv += ['fixture', 'tarjeta']
import validar_resolucion_tarjetas as tarjetas
from atlas_core.decisiones_pendientes import crear_decision, generar_artefacto
import csv
SALIDA=v.SALIDA; SALIDA.mkdir(parents=True,exist_ok=True)
worker=pc=None
try:
    if v.MUNDO.exists(): vi.borrar(v.MUNDO)
    v.MUNDO.mkdir(parents=True,exist_ok=False)
    worker=v.Worker(usuarios=[vp.CHOFER])
    assert worker.url.startswith('https://127.0.0.1:')
    pc=vi.Instalacion('x',worker,v.MOTOR,'8f711b5')
    pc.env['ATLAS_IA_B1_OPERACIONAL']='0'
    mundo_mbt.construir(pc.D,['900001','900002'])
    dataset=pc.D/v.DATASET
    with dataset.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f,delimiter=';'); names=reader.fieldnames; filas=list(reader)
    filas[0].update(despachar_a_crudo='SANTA ISABEL SBS SANTIAGO LAMPA',estado_ruta='REQUIERE_REVISION',motivo_ruta='MULTIPLES_UBICACIONES_DISPERSAS(4)',distancia_km='')
    with dataset.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=names,delimiter=';'); w.writeheader(); w.writerows(filas)
    dec=crear_decision(tipo='DESTINO_NO_RESUELTO',entidad='DESTINO',archivo='900001.jpeg',numero_guia='900001',numero_transporte='0000900001',campo='despachar_a_crudo',valor_documental='SANTA ISABEL SBS SANTIAGO LAMPA',valor_normalizado='',identidad_resuelta=None,candidatos=(),motivos=('MULTIPLES_UBICACIONES_DISPERSAS',),evidencias=(),acciones_permitidas=('REGISTRAR_DIRECCION','NO_PUEDO_DETERMINAR','POSPONER'),contexto={'comuna_sugerida':'Lampa'})
    generar_artefacto(ruta_dataset=dataset,carpeta_catalogos=pc.D/'catalogos_privados',decisiones=[dec])
    manifest=pc.D/'operacion/actual/estado_operacion.json'
    estado=json.loads(manifest.read_text(encoding='utf8')); estado['decisiones_pendientes']='operacion/actual/decisiones_pendientes.json'; manifest.write_text(json.dumps(estado),encoding='utf8')
    history=pc.D/'catalogos_privados/incidencias_documentales.json'
    history.write_text(json.dumps({'version_formato':1,'incidencias':[{'incidencia_id':'sintetico','clasificacion':'DOCUMENTAL_CONFIRMADA','valor_documental':'X','valor_canonico':'Y'}]}),encoding='utf8')
    sha=lambda: hashlib.sha256(history.read_bytes()).hexdigest()
    before=sha()
    c,r,log=pc.preparar(); v.registrar('raiz sintetica preparada',c==0 and r and r.get('copiada'),r or log)
    c,r,log=pc.py('-m','atlas_core.estado_confirmado','--raiz-atlas',str(pc.D),'--sembrar'); v.registrar('custodia local sembrada',c==0 and r and r.get('sembrado'),r or log)
    ok=pc.abrir_desktop(); v.registrar('Desktop empaquetado abre con Motor integrado',ok); assert ok
    js=tarjetas.js
    ui=js(pc,"""const t=document.getElementById('tab-incidencias'); cambiarPestana('consultas-atlas'); cambiarPestana('incidencias'); return {hidden:t.hidden, display:getComputedStyle(t).display, vista:document.getElementById('vista-incidencias').style.display};""")
    v.registrar('pestana documental oculta y navegacion bloqueada',ui.get('hidden') and ui.get('display')=='none' and ui.get('vista')=='none',ui)
    q=js(pc,"""const x=await window.atlasAPI.consultarAtlas('Cuantas incidencias documentales hay', RUTA_VIAJES_ACTUAL); return x;""")
    v.registrar('consulta documental suspendida por el canal Desktop',q.get('estado')=='FUENTE_NO_DISPONIBLE' and 'suspendidas' in q.get('texto_respuesta','').lower(),q)
    screen=js(pc,"""await ejecutarConsulta('Cuantas incidencias documentales hay'); return {principal:document.getElementById('consultas-respuesta-principal').innerText,error:document.getElementById('consultas-error').innerText};""")
    v.registrar('consulta documental B1 muestra suspension', 'suspendid' in json.dumps(screen,ensure_ascii=False).lower(),screen)
    js(pc,f"window.__GUIA_DE = {json.dumps({dec['decision_id']:'900001'})}; return true;")
    b=tarjetas.bandeja_desktop(pc); v.registrar('tarjeta sintetica visible en Revision',dec['decision_id'] in b.get('ids',[]),b)
    previa=tarjetas.tarjeta_enviar(pc,dec['decision_id'],'SANTA ISABEL 585, LAMPA')
    v.registrar('tarjeta genera vista previa por B1',previa.get('estado')=='PREVIEW_PENDIENTE',tarjetas.resumen(previa))
    conf=tarjetas.tarjeta_boton(pc,dec['decision_id'],'sí')
    v.registrar('confirmacion de tarjeta se ejecuta',conf.get('estado')=='EJECUTADA',tarjetas.resumen(conf))
    b=tarjetas.esperar_bandeja_sin(pc,dec['decision_id'],60)
    v.registrar('tarjeta resuelta desaparece de Revision',conf.get('estado')=='EJECUTADA' and dec['decision_id'] not in b.get('ids',[]),b)
    v.registrar('historial documental sin modificar',sha()==before,{'antes':before,'despues':sha()})
except BaseException:
    v.registrar('ejecucion sin excepcion',False,traceback.format_exc())
finally:
    if pc: pc.cerrar_desktop()
    if worker: worker.cerrar()
    (SALIDA/'resultado.json').write_text(json.dumps(v.CHECKS,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(v.CHECKS,ensure_ascii=False),flush=True)
raise SystemExit(1 if any(not x['ok'] for x in v.CHECKS) else 0)

