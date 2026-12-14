"""Prepara una raíz aislada para medir un ingreso manual real.

Uso: python preparar.py <raiz_base> <local_base> <destino> <guia> [<guia> ...]

- Copia <raiz_base> (copia ya aislada de la raíz de trabajo) a <destino>/raiz
  y <local_base> (LOCALAPPDATA falso con runtime RapidOCR y caché) a
  <destino>/local, con robocopy.
- Quita del dataset copiado las filas de las guías indicadas y sus trazas
  OCR, para que el ingreso las procese como nuevas (como el día real).
Nunca toca la raíz de trabajo ni Drive: rechaza destinos fuera de C:/Atlas/pruebas.
"""
import csv
import json
import subprocess
import sys
from pathlib import Path


def robocopy(origen: Path, destino: Path) -> None:
    r = subprocess.run(['robocopy', str(origen), str(destino), '/E', '/COPY:DAT', '/DCOPY:T',
                        '/R:1', '/W:1', '/MT:8', '/NFL', '/NDL', '/NP', '/NJH', '/NJS'],
                       capture_output=True, text=True)
    if r.returncode >= 8:
        raise RuntimeError(f'robocopy {origen} -> {destino} falló ({r.returncode}): {r.stdout[-2000:]}')


def main() -> None:
    base, local_base, destino = (Path(a).resolve() for a in sys.argv[1:4])
    guias = set(sys.argv[4:])
    if not str(destino).lower().startswith('c:\\atlas\\pruebas\\'):
        raise SystemExit('Destino fuera de C:/Atlas/pruebas: no se prepara.')
    if destino.exists():
        raise SystemExit('El destino debe ser nuevo.')
    raiz, local = destino / 'raiz', destino / 'local'
    robocopy(base, raiz)
    robocopy(local_base, local)
    csv.field_size_limit(2**31 - 1)
    dataset = raiz / 'operacion' / 'actual' / 'analisis_completo_guias.csv'
    with dataset.open(encoding='utf-8-sig', newline='') as f:
        lector = csv.DictReader(f, delimiter=';')
        campos, filas = lector.fieldnames, list(lector)

    def es_objetivo(fila):
        archivo = (fila.get('archivo') or '').split('::', 1)[0]
        return (fila.get('numero_guia') or '').strip() in guias or Path(archivo).stem in guias

    quedan = [f for f in filas if not es_objetivo(f)]
    with dataset.open('w', encoding='utf-8-sig', newline='') as f:
        escritor = csv.DictWriter(f, fieldnames=campos, delimiter=';')
        escritor.writeheader()
        escritor.writerows(quedan)
    trazas = [p for p in (raiz / 'operacion' / 'trazas_ocr').rglob('*.json')
              if p.name.split('--', 1)[0] in guias]
    for p in trazas:
        p.unlink()
    # La puerta de identidad (milisegundos) exige una sesión real: en la copia
    # aislada se desactiva para que el arnés entre sin credenciales.
    registro = raiz / 'catalogos_privados' / 'desktop_usuarios.json'
    if registro.is_file():
        datos = json.loads(registro.read_text(encoding='utf-8'))
        datos['exigir_identidad'] = False
        registro.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({'raiz': str(raiz), 'local': str(local), 'filas_quitadas': len(filas) - len(quedan),
                      'trazas_quitadas': len(trazas)}))


if __name__ == '__main__':
    main()
