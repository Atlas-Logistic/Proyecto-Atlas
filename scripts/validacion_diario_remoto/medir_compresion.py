"""Mide PUT aislado sobre Worker local; no usa datos ni red productivos."""
import gzip, hashlib, importlib.util, json, os, random, ssl, sys, time, urllib.request
from pathlib import Path
raiz = Path(__file__).resolve().parents[2]
cloud, salida = sys.argv[1:3]
sys.argv = [sys.argv[0], cloud, salida]
spec = importlib.util.spec_from_file_location('validar', raiz/'scripts/validacion_diario_remoto/validar.py')
v = importlib.util.module_from_spec(spec); spec.loader.exec_module(v)
sys.path.insert(0, str(raiz))
from atlas_core.estado_confirmado import ClienteEstado
muestras = {'dataset': 5897851, 'acciones': 1321805, 'ledger': 752403}
def generar(n, semilla):
    rng = random.Random(semilla)
    filas = []
    largo = 0
    while largo < n:
        fila = ('2026-12-%02d,GUIA-%06d,TRANSPORTE-%08d,CONFIRMADO,%d,PRUEBA\n' %
                (rng.randint(1,28), rng.randrange(1000000), rng.randrange(100000000), rng.randrange(40000))).encode()
        filas.append(fila); largo += len(fila)
    return b''.join(filas)[:n]
resultados = []
for modo in ('original', 'gzip'):
    v.MUNDO = Path(salida)/modo
    v.MUNDO.mkdir(parents=True, exist_ok=True)
    os.environ['LOCALAPPDATA'] = str(v.MUNDO / 'local')
    w = v.Worker()
    try:
        os.environ['SSL_CERT_FILE'] = str(w.cert)
        urllib.request.install_opener(urllib.request.build_opener(urllib.request.HTTPSHandler(context=w.ssl)))
        q = urllib.request.Request(w.url+'/api/motor/escritor/adquirir', method='POST',
            data=json.dumps({'escritor_id':'benchmark','protocolo':3}).encode(),
            headers={'Authorization':'Bearer '+v.TOKEN,'Content-Type':'application/json'})
        with urllib.request.urlopen(q, context=w.ssl) as r: lease=json.load(r)['lease_token']
        cliente = ClienteEstado(w.url, v.TOKEN, 30)
        for nombre, n in muestras.items():
            for ronda in range(3):
                datos = generar(n, ronda + 1)
                huella = hashlib.sha256(datos).hexdigest()
                inicio = time.perf_counter()
                if modo == 'original': cliente._crudo(huella, method='PUT', data=datos, lease_token=lease)
                else: cliente.subir(huella, datos, lease)
                elapsed = time.perf_counter()-inicio
                assert cliente.descargar(huella) == datos
                resultados.append({'archivo':nombre,'ronda':ronda+1,'modo':modo,'sha256':huella,
                    'bytes_original':n,'bytes_transferidos':n if modo=='original' else len(gzip.compress(datos,compresslevel=6,mtime=0)),
                    'segundos':elapsed})
    finally:
        w.p.terminate(); w.p.wait(timeout=10)
Path(salida,'medicion.json').write_text(json.dumps(resultados,indent=2),encoding='utf-8')
print(json.dumps(resultados))
