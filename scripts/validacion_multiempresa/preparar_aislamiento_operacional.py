"""Datos estrictamente sintéticos para aislamiento de dos empresas."""
import csv, json, os, subprocess, sys
from pathlib import Path
MOTOR = Path(__file__).resolve().parents[2]
BASE = Path(r'C:\Atlas\pruebas\acceso-integral-desktop-20261214\operacional')
BASE.mkdir(exist_ok=True)
assert not any(BASE.iterdir()), 'No sobrescribir un mundo existente'
sys.path.insert(0, str(MOTOR))
sys.path.insert(0, str(MOTOR / 'scripts' / 'validacion_diario_remoto'))
import mundo_mbt as mundo
from atlas_core.procesamiento_masivo import COLUMNAS
from atlas_core.decisiones_pendientes import crear_decision, generar_artefacto

for marca, guia in [('ALFAMARCA','910011'),('BETAMARCA','920022')]:
    raiz=BASE/marca
    cat=raiz/'catalogos_privados'; cat.mkdir(parents=True)
    actual=raiz/'operacion'/'actual'; actual.mkdir(parents=True)
    for nombre, contenido in {'clientes.json':{'version_formato':1,'clientes':[]},'empresas.json':{},'choferes.json':{},'vehiculos.json':{},'obras_destinos.json':{'version_formato':1,'obras':[],'relaciones':[]},'destinos_maestros.json':{'version_formato':1,'destinos':[]}}.items():
        (cat/nombre).write_text(json.dumps(contenido),encoding='utf-8')
    mundo.M=marca
    fila=mundo.fila(guia)
    dataset=actual/'analisis_completo_guias.csv'
    with dataset.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=COLUMNAS,delimiter=';');w.writeheader();w.writerow(fila)
    (actual/'decisiones_aplicadas.json').write_text('{"schema_version":1,"aplicaciones":[]}',encoding='utf-8')
    d=crear_decision(tipo='VEHICULO_DESCONOCIDO',entidad='VEHICULO',archivo=guia+'.jpeg',numero_guia=guia,numero_transporte='0000'+guia,campo='patente_tracto',valor_documental=marca,valor_normalizado=marca,identidad_resuelta=None,candidatos=(),motivos=('SIN_CANDIDATO',),evidencias=({'tipo':'OCR_DOCUMENTAL'},),acciones_permitidas=('POSPONER',))
    generar_artefacto(ruta_dataset=dataset,carpeta_catalogos=cat,decisiones=[d])
    env={k:v for k,v in os.environ.items() if not k.startswith('ATLAS_')}
    env.update(ATLAS_DATA_DIR=str(raiz),LOCALAPPDATA=str(BASE/'local'),PYTHONIOENCODING='utf-8')
    out=raiz/'reportes'/'vigente-inicial'
    p=subprocess.run([sys.executable,'-B',str(MOTOR/'generar_reporte_viajes.py'),str(dataset),str(out),'--catalogos',str(cat)],cwd=MOTOR,env=env,capture_output=True,text=True,encoding='utf-8')
    if p.returncode or not (out/'viajes.csv').is_file(): raise RuntimeError(f'{marca}: {p.returncode} {p.stderr[-1000:]}')
    print(marca,guia,'reporte y decisión sintéticos preparados')
