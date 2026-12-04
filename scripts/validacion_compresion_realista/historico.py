"""Cliente historico lee objetos del Worker candidato; no imprime datos."""
import json, os, sys
from pathlib import Path
base=Path(r'C:\t\ac412')
os.environ.update(LOCALAPPDATA=str(base/'local'/'historico'), APPDATA=str(base/'roaming'/'historico'), TEMP=str(base/'temp'), TMP=str(base/'temp'))
os.environ['USERPROFILE']=str(base/'home')
os.environ['XDG_CONFIG_HOME']=str(base/'config')
for k in list(os.environ):
    if k.startswith('ATLAS_'): del os.environ[k]
sys.path.insert(0,r'C:\Atlas\pruebas\p0-compresion-20261204\base')
from atlas_core.estado_confirmado import ClienteEstado
cliente=ClienteEstado('https://atlas-p0-compr-20261204-ac412.1986jaar.workers.dev',(base/'token.txt').read_text().strip(),60)
files={r:s for r,s,_ in cliente.manifiesto()['archivos']}
result=[]
for name in ['analisis_completo_guias.csv','acciones_operacionales.json','decisiones_aplicadas.json']:
    rel='operacion/actual/'+name
    esperado=(base/'mundos'/'gzip'/'Atlas'/'operacion'/'actual'/name).read_bytes()
    try:
        obtenido=cliente.descargar(files[rel])
        result.append({'archivo':name,'igual':obtenido==esperado,'error':None})
    except Exception as error:
        result.append({'archivo':name,'igual':False,'error':type(error).__name__})
(base/'resultados'/'historico.json').write_text(json.dumps(result),encoding='utf-8')
print(json.dumps(result))
