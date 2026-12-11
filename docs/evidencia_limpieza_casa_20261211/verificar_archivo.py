import hashlib, json, random, sys, zipfile, tempfile, shutil
from pathlib import Path
base = Path(r'D:\Atlas-archivo\CASA')
manifs = sorted(base.rglob('*.json'))
def sha(p):
    h = hashlib.sha256()
    with open('\\\\?\\' + str(p), 'rb') as f:
        for b in iter(lambda: f.read(2**22), b''): h.update(b)
    return h.hexdigest()
malos, total_zip, miembros, cred = [], 0, 0, 0
for m in manifs:
    j = json.loads(Path('\\\\?\\' + str(m)).read_text(encoding='utf-8'))
    z = m.with_suffix('.zip'); total_zip += Path('\\\\?\\' + str(z)).stat().st_size
    if sha(z) != j['zip_sha256']: malos.append((str(z), 'zip_sha256')); continue
    with zipfile.ZipFile('\\\\?\\' + str(z)) as zf:
        if zf.testzip() is not None: malos.append((str(z), 'crc')); continue
        if set(zf.namelist()) != set(j['miembros']): malos.append((str(z), 'miembros'))
    miembros += len(j['miembros']); cred += len(j.get('omitidos_credenciales', []))
random.seed(11); muestra = random.sample(manifs, min(25, len(manifs)))
restaurados = 0
for m in muestra:
    j = json.loads(Path('\\\\?\\' + str(m)).read_text(encoding='utf-8'))
    t = Path(tempfile.mkdtemp(dir=r'C:\T\alm2'))
    with zipfile.ZipFile('\\\\?\\' + str(m.with_suffix('.zip'))) as zf: zf.extractall('\\\\?\\' + str(t))
    for n, h in j['miembros'].items():
        if sha(t / n) != h: malos.append((str(m), 'restauracion ' + n))
        restaurados += 1
    shutil.rmtree('\\\\?\\' + str(t))
print(json.dumps({'zips': len(manifs), 'bytes_zip': total_zip, 'miembros': miembros, 'credenciales_omitidas': cred,
                  'muestra_restaurada': len(muestra), 'archivos_restaurados': restaurados, 'fallas': malos[:20]}, ensure_ascii=False))
