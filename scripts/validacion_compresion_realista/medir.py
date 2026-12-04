"""Benchmark privado. Ejecutar solo con endpoints y rutas aisladas de prueba."""
from __future__ import annotations
import argparse, gzip, hashlib, json, os, shutil, sys, time, urllib.error, urllib.request
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument('--motor', required=True)
p.add_argument('--raiz-ensayo', required=True)
p.add_argument('--url', required=True)
p.add_argument('--variante', choices=['base','gzip'], required=True)
p.add_argument('--ronda', type=int, required=True)
a=p.parse_args()
base=Path(a.raiz_ensayo).resolve()
assert str(base).lower().startswith('c:\\t\\ac412')
assert a.url in {'https://atlas-p0-compr-base-20261204-ac412.1986jaar.workers.dev','https://atlas-p0-compr-20261204-ac412.1986jaar.workers.dev'}
os.environ['USERPROFILE']=str(base/'home')
os.environ['XDG_CONFIG_HOME']=str(base/'config')
os.environ['LOCALAPPDATA']=str(base/'local'/a.variante)
os.environ['APPDATA']=str(base/'roaming'/a.variante)
os.environ['TEMP']=os.environ['TMP']=str(base/'temp')
os.environ['ATLAS_EXCLUSION_RAICES']=str(base/'turnos'/a.variante)
for k in list(os.environ):
    if k.startswith('ATLAS_') and k != 'ATLAS_EXCLUSION_RAICES': del os.environ[k]
sys.path.insert(0,str(Path(a.motor).resolve()))
from atlas_core.estado_confirmado import ClienteEstado, CustodiaEstado, escrituras_ya_custodiadas
from atlas_core.escritor_operativo import LeaseEscritorOperativo
secret=(base/'token.txt').read_text(encoding='ascii').strip()
raiz=base/'mundos'/a.variante/'Atlas'; origen=base/'mundos'/a.variante/'fuente'
raiz.mkdir(parents=True,exist_ok=True); origen.mkdir(parents=True,exist_ok=True)
lista=['analisis_completo_guias.csv','acciones_operacionales.json','decisiones_aplicadas.json']
changes=[]
for name in lista:
    datos=(base/'snapshot'/name).read_bytes()+b'\n'*a.ronda
    src=origen/name; src.write_bytes(datos)
    dest=raiz/'operacion'/'actual'/name
    dest.parent.mkdir(parents=True,exist_ok=True)
    changes.append((dest,src))
metric={'variante':a.variante,'ronda':a.ronda,'compresion_s':0.0,'transferencia_s':0.0,'bytes_put':0,'puts':0}
cliente=ClienteEstado(a.url,secret,60)
original_crudo=cliente._crudo
def crudo(sha, **kw):
    start=time.perf_counter()
    try: return original_crudo(sha,**kw)
    finally:
        if kw.get('method')=='PUT':
            metric['transferencia_s']+=time.perf_counter()-start
            metric['bytes_put']+=len(kw.get('data') or b'')
            metric['puts']+=1
cliente._crudo=crudo
original_compress=gzip.compress
def comprimir(*args,**kw):
    start=time.perf_counter()
    try: return original_compress(*args,**kw)
    finally: metric['compresion_s']+=time.perf_counter()-start
gzip.compress=comprimir
lease=LeaseEscritorOperativo(base_url=a.url,token_motor=secret,escritor_id='pc-benchmark',heartbeat_segundos=30,margen_relevo_segundos=0,ruta_relevo=base/'mundos'/a.variante/'relevo.json')
lease.custodia=CustodiaEstado(raiz,cliente,carpeta_local=base/'mundos'/a.variante/'cache')
try:
    if not lease.adquirir(): raise RuntimeError('Lease rechazado: '+str(lease.motivo))
    start=time.perf_counter(); lease.custodia.custodiar_conjunto(changes); metric['custodia_s']=time.perf_counter()-start
    with escrituras_ya_custodiadas():
        for dest,src in changes: shutil.copyfile(src,dest)
    start=time.perf_counter(); result=lease.custodia.confirmar(lease); metric['confirmacion_s']=time.perf_counter()-start
    marca=cliente.manifiesto(); files={r:s for r,s,_ in marca.get('archivos',[])}
    for dest,src in changes:
        rel=dest.relative_to(raiz).as_posix(); sha=hashlib.sha256(src.read_bytes()).hexdigest()
        if files.get(rel)!=sha: raise RuntimeError('Verificacion de manifiesto fallo')
    metric['confirmados']=result['confirmados']; metric['version']=result['version']
finally:
    if lease.lease_token: lease.cerrar()
    gzip.compress=original_compress
out=base/'resultados'; out.mkdir(exist_ok=True)
(out/(a.variante+'-'+str(a.ronda)+'.json')).write_text(json.dumps(metric),encoding='utf-8')
print(json.dumps(metric))
