"""Prueba de relevo real: fase A termina sin cierre; fase B recupera."""
import argparse, json, os, shutil, sys
from pathlib import Path
p=argparse.ArgumentParser(); p.add_argument('fase',choices=['caer','recuperar']); a=p.parse_args()
base=Path(r'C:\t\ac412'); url='https://atlas-p0-compr-20261204-ac412.1986jaar.workers.dev'
os.environ.update(LOCALAPPDATA=str(base/'local'/'relevo'),APPDATA=str(base/'roaming'/'relevo'),TEMP=str(base/'temp'),TMP=str(base/'temp'))
os.environ['USERPROFILE']=str(base/'home')
os.environ['XDG_CONFIG_HOME']=str(base/'config')
for k in list(os.environ):
    if k.startswith('ATLAS_'): del os.environ[k]
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from atlas_core.estado_confirmado import ClienteEstado,CustodiaEstado
from atlas_core.escritor_operativo import LeaseEscritorOperativo
secret=(base/'token.txt').read_text(encoding='ascii').strip()
root_a=base/'mundos'/'gzip'/'Atlas'; root_b=base/'relevo'/'Atlas'; cache=base/'relevo'/'cache'
if a.fase=='caer':
    if root_b.exists(): raise RuntimeError('Raiz de relevo ya existe')
    shutil.copytree(root_a,root_b)
root=root_a if a.fase=='caer' else root_b
cliente=ClienteEstado(url,secret,60)
lease=LeaseEscritorOperativo(base_url=url,token_motor=secret,escritor_id='pc-benchmark' if a.fase=='caer' else 'pc-recuperacion',heartbeat_segundos=30,margen_relevo_segundos=0,ruta_relevo=base/'relevo'/('r-'+a.fase+'.json'))
lease.custodia=CustodiaEstado(root,cliente,carpeta_local=(base/'mundos'/'gzip'/'cache' if a.fase=='caer' else cache))
if not lease.adquirir(): raise RuntimeError('Lease rechazado: '+str(lease.motivo))
if a.fase=='caer':
    origen=base/'relevo'/'fuentes'; origen.mkdir(parents=True,exist_ok=True)
    cambios=[]
    for i in (1,2):
        src=origen/(str(i)+'.txt'); src.write_bytes(('PRUEBA DE RELEVO %d\n'%i).encode()*300)
        cambios.append((root/'operacion'/'actual'/('p0-relevo-%d.txt'%i),src))
    lease.custodia.custodiar_conjunto(cambios)
    (base/'relevo'/'turno.json').write_text(json.dumps({'diario':lease.custodia._diario}),encoding='utf-8')
    print('Diario remoto con dos contenidos custodiados; corte simulado',flush=True)
    os._exit(0)
try:
    diario=json.loads((base/'relevo'/'turno.json').read_text())['diario']
    previa=lease.custodia.recuperar_turno(lease,diario)
    assert previa['estado']=='RECUPERABLE',previa['estado']
    resultado=lease.custodia.recuperar_turno(lease,diario,aplicar=True)
    assert resultado['estado']=='RECUPERADO',resultado['estado']
    for i in (1,2):
        assert (root/'operacion'/'actual'/('p0-relevo-%d.txt'%i)).read_bytes()==(base/'relevo'/'fuentes'/(str(i)+'.txt')).read_bytes()
    repetido=lease.custodia.recuperar_turno(lease,diario,aplicar=True)
    assert repetido['estado']=='YA_CERRADO',repetido['estado']
    print('RECUPERABLE, RECUPERADO, ambos contenidos intactos, YA_CERRADO')
finally:
    lease.cerrar()
