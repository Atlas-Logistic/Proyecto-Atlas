"""Deriva el kit UNIFICADA 20261218 (CASA y OFICINA) del kit P-028 a316fc6 (misma base
2dfb400 + A9A0342E) con sustituciones explicitas; falla si queda un identificador viejo."""
import io, sys
from pathlib import Path
origen, destino = Path(sys.argv[1]), Path(sys.argv[2])
M_OLD = '5f884870bf8b083cd459bacf161f81469f7c7ba7'
M_NEW = sys.argv[3]  # commit Motor certificado (40 hex)
assert len(M_NEW) == 40
A_OLD = '9522512fef99286f56ca957551b21927e28ef60cbdd7581d923c515580051b8f'
A_NEW = 'd6bfafe0e210e29414735c2b271a3221215d880913160c56918856847c7eac45'
Z_OLD = '5e5f862682edaebdf602a3bf06694ddc718be92fedb8b059d53db84331c47f8e'
Z_NEW = '0673aed40a280f97fbbd25f9571ae89d71f3f7c0fc6d14d42281bb3220b22f02'
D_OLD, D_NEW = 'da177e7b16502f8fa343064077749936bcc94e17', '16b3bf074fe8baa6570927ed272e5ee13f513fcd'

def leer(n): return io.open(origen / n, encoding='utf-8-sig', newline='').read()
def escribir(n, s): io.open(destino / n, 'w', encoding='utf-8-sig', newline='').write(s)
def sust(s, pares, nombre):
    for a, b in pares:
        if a not in s: raise SystemExit(f'{nombre}: no se encontro {a[:70]!r}')
        s = s.replace(a, b)
    return s
def comunes(s):
    for a, b in [(M_OLD, M_NEW), (M_OLD.upper(), M_NEW.upper()), (A_OLD, A_NEW), (A_OLD.upper(), A_NEW.upper()),
                 (Z_OLD, Z_NEW), (D_OLD, D_NEW),
                 ('5f88487', M_NEW[:7]), ('9522512F', 'D6BFAFE0'), ('9522512f', 'd6bfafe0'), ('da177e7', '16b3bf0'),
                 ('entrega/p028-20261217/', 'entrega/unificada-20261218/'),
                 ('p028_20261217', 'unificada_20261218'), ('desktop-16b3bf0-d6bfafe0', 'desktop-16b3bf0-d6bfafe0'),
                 ('AtlasPruebaP028', 'AtlasPruebaUnificada'),
                 ('ACTUALIZAR-P028', 'ACTUALIZAR-UNIFICADA'), ('RECUPERAR-P028', 'RECUPERAR-UNIFICADA'),
                 ('p028-', 'unificada-')]:
        s = s.replace(a, b)
    return s
VIEJOS = [M_OLD, M_OLD.upper(), '5f88487', '9522512', A_OLD, Z_OLD, 'da177e7', 'p028', 'P028']

s = leer('actualizar.ps1')
s = sust(s, [
 ('# P-026 fase 2 + P-028 (Revision accionable). CASA y OFICINA. Kit derivado de ruta_20261215 (d768dcb).',
  '# Distribucion UNIFICADA 20261218: F1 + actualizador protegido + P-026/P-028 + transportes + 377119. CASA y OFICINA.\r\n'
  '# Kit derivado de p028_20261217 (a316fc6), a su vez de ruta_20261215 (d768dcb).'),
 ('Destino: Motor 5f88487 + Desktop da177e7 (ASAR 9522512F).', f'Destino: Motor {M_NEW[:7]} + Desktop 16b3bf0 (ASAR D6BFAFE0).'),
 ("@('atlas_core\\destinos_duplicados_b1.py','def _esperar_turno'))",
  "@('atlas_core\\destinos_duplicados_b1.py','def _esperar_turno'),\r\n"
  "  @('atlas_core\\control_actualizacion.py','def certificado'),@('atlas_core\\numero_transporte.py','def'),@('atlas_core\\integridad_viaje.py','def'),@('atlas_core\\registro_eventos_operacionales.py','VINCULO_AMPLIADO'))"),
 ("Anotar 'Motor nuevo: base 2dfb400 + P-026 (documentos sin lectura) + P-028 (bloqueo de ruta, ubicar destino, lotes por tramos) presentes'",
  "Anotar 'Motor nuevo: base 2dfb400 + F1 + actualizador protegido + P-026 + P-028 (ruta, transportes, integridad, 377119) presentes'"),
], 'actualizar.ps1')
s = comunes(s).replace('Kit derivado de unificada_20261218 (a316fc6)', 'Kit derivado de p028_20261217 (a316fc6)')
t = s.replace('Kit derivado de p028_20261217', '')
q = [v for v in VIEJOS if v in t]
if q: raise SystemExit(f'actualizar.ps1 conserva identificadores viejos: {q}')
escribir('actualizar.ps1', s)

r = comunes(leer('respaldar.ps1'))
q = [v for v in VIEJOS if v in r]
if q: raise SystemExit(f'respaldar.ps1 conserva: {q}')
escribir('respaldar.ps1', r)

v = leer('validar.ps1')
v = sust(v, [('# Validacion aislada del kit P-026 fase 2 + P-028 (CASA u OFICINA).',
              '# Validacion aislada del kit UNIFICADA 20261218 (CASA u OFICINA). Derivado del kit p028_20261217 (a316fc6).')], 'validar.ps1')
v = comunes(v).replace('Derivado del kit unificada_20261218 (a316fc6)', 'Derivado del kit p028_20261217 (a316fc6)')
t = v.replace('Derivado del kit p028_20261217', '')
q = [x for x in VIEJOS if x in t]
if q: raise SystemExit(f'validar.ps1 conserva: {q}')
escribir('validar.ps1', v)
print('ok')
