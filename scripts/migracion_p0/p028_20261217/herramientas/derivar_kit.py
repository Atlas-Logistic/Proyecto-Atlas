"""Deriva el kit P-028 (CASA y OFICINA) del kit ruta_20261215 (d768dcb) con
sustituciones explícitas y verifica que no quede ningún identificador viejo."""
import io, re, sys
from pathlib import Path
origen, destino = Path(sys.argv[1]), Path(sys.argv[2])
M_VIEJO = '2dfb400c1322c0965b1ea2960d266814051e0843'
M_NUEVO = '5f884870bf8b083cd459bacf161f81469f7c7ba7'
A_VIEJO = 'a9a0342e340fdd5873f30b619022017412d7fdf77bbe1a92d132ef28c3695922'
A_NUEVO = '9522512fef99286f56ca957551b21927e28ef60cbdd7581d923c515580051b8f'
Z_NUEVO = '5e5f862682edaebdf602a3bf06694ddc718be92fedb8b059d53db84331c47f8e'
Z_REC = 'e9cb52a7f44795d09b6b310b301f22700c21026e9cf7014141d81ebd2fedb042'
PY = '36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'

def leer(n):
    return io.open(origen / n, encoding='utf-8-sig', newline='').read()

def sust(s, pares, nombre):
    for a, b in pares:
        if a not in s:
            raise SystemExit(f'{nombre}: no se encontró: {a[:80]!r}')
        s = s.replace(a, b)
    return s

# ------------------------------------------------------------------ actualizar.ps1
s = leer('actualizar.ps1')
s = sust(s, [
 ('# P0 Recalcular ruta. Solo CASA. Kit derivado de ruta_20261215 (5716240).',
  '# P-026 fase 2 + P-028 (Revision accionable). CASA y OFICINA. Kit derivado de ruta_20261215 (d768dcb).\r\n'
  '# Base comun de ambos equipos: Motor 2dfb400 + Desktop 95d47b7 (ASAR A9A0342E), instalada en CASA el 15/12\r\n'
  '# y en OFICINA (JAVO) el 16/12. Destino: Motor 5f88487 + Desktop da177e7 (ASAR 9522512F).\r\n'
  '# Recuperacion automatica y manual: la misma base (Motor 2dfb400 + ASAR A9A0342E).'),
 ("[Parameter(Mandatory=$true)][ValidateSet('CASA')][string]$Equipo,", "[Parameter(Mandatory=$true)][ValidateSet('CASA','OFICINA')][string]$Equipo,"),
 ('Iniciar-Registro "kit-p0-ruta-$($Equipo.ToLower())"', 'Iniciar-Registro "kit-p028-$($Equipo.ToLower())"'),
 ("'Atlas\\actualizacion_ruta_20261215.lock'", "'Atlas\\actualizacion_p028_20261217.lock'"),
 ("""if ($Equipo -eq 'CASA') {
 $MotorViejo='2aa84d7e5b298b2a65069157af157d8f965db73f'  # base CASA = recuperacion (instalada 15/12 09:25)
 $RamaBueno='integracion/p0-ingreso-manual-20261215'; $PublicadoBueno='2aa84d7e5b298b2a65069157af157d8f965db73f'
} else { throw 'OFICINA no esta autorizada para esta consolidacion' }""".replace('\n', '\r\n'),
  f"""if (-not $Sintetico -and $Equipo -eq 'OFICINA' -and $env:COMPUTERNAME -ne 'JAVO') {{ throw 'OFICINA: solo el equipo JAVO' }}
# Base comun = recuperacion: CASA (15/12) y OFICINA JAVO (16/12) estan en Motor 2dfb400 + ASAR A9A0342E.
$MotorViejo='{M_VIEJO}'
$RamaBueno='integracion/p0-ruta-20261215'; $PublicadoBueno='{M_VIEJO}'""".replace('\n', '\r\n')),
 (f"$MotorNuevo='{M_VIEJO}'", f"$MotorNuevo='{M_NUEVO}'"),
 (f"$MotorPublicado='{M_VIEJO}'", f"$MotorPublicado='{M_NUEVO}'"),
 ("$RamaRemota='integracion/p0-ruta-20261215'", "$RamaRemota='entrega/p028-20261217/motor'"),
 ("$AsarViejo='c4e48b9b0113cbce735503a838ef83fbb656de8a3450edaefb21560b12c932fa'", f"$AsarViejo='{A_VIEJO}'"),
 (f"$AsarNuevo='{A_VIEJO}'", f"$AsarNuevo='{A_NUEVO}'"),
 ("$AsarBueno='c4e48b9b0113cbce735503a838ef83fbb656de8a3450edaefb21560b12c932fa'", f"$AsarBueno='{A_VIEJO}'"),
 (f"$ZipHash='{Z_REC}'", f"$ZipHash='{Z_NUEVO}'"),
 ("$ZipRecHash='81f4d1ca82acd94bc18e1fc312e9208a87d5013bf50e509deb5889be229c4e84'", f"$ZipRecHash='{Z_REC}'"),
 ("'Atlas\\actualizacion_ruta_20261215.json'", "'Atlas\\actualizacion_p028_20261217.json'"),
 ("$Confirmacion='ACTUALIZAR-P0-RUTA'", "$Confirmacion='ACTUALIZAR-P028'"),
 ("$ConfirmacionRecuperar='RECUPERAR-P0-RUTA'", "$ConfirmacionRecuperar='RECUPERAR-P028'"),
 ('$temp="$destino.p0-ruta-$PID.tmp"', '$temp="$destino.p028-$PID.tmp"'),
 ("('atlas-p0-ruta-' + [guid]", "('atlas-p028-' + [guid]"),
 ("@('sincronizar_mobile_cloud.py','reintento_rutas_pendientes'))",
  "@('sincronizar_mobile_cloud.py','reintento_rutas_pendientes'),\r\n"
  "  @('atlas_core\\ubicacion_destino_humano.py','def clasificar_bloqueo_ruta'),@('atlas_core\\acciones_operacionales.py','DOCUMENTO_UBICAR_DESTINO'),@('atlas_core\\documentos_sin_lectura.py','DOCUMENTO_SIN_LECTURA'),@('atlas_core\\destinos_duplicados_b1.py','def _esperar_turno'))"),
 ("Anotar 'Motor nuevo: materiales, tarjetas, suspension, reintento de rutas (con cesion), base INE en lotes y tarjetas de ruta de destinos confirmados presentes'",
  "Anotar 'Motor nuevo: base 2dfb400 + P-026 (documentos sin lectura) + P-028 (bloqueo de ruta, ubicar destino, lotes por tramos) presentes'"),
 ("throw '2dfb400 no esta en la rama publicada'", "throw '5f88487 no esta en la rama publicada'"),
 ("throw 'Falta -Paquete (desktop-95d47b7-a9a0342e.zip)'", "throw 'Falta -Paquete (desktop-da177e7-9522512f.zip)'"),
 ("throw 'Falta -PaqueteRecuperacion (desktop-08f5c92-c4e48b9b.zip)'", "throw 'Falta -PaqueteRecuperacion (desktop-95d47b7-a9a0342e.zip)'"),
 ('Anotar "Equipo $Equipo; base $MB + C4E48B9B + 36B58BD4; paquetes verificados; remoto 2dfb400 / $($PublicadoBueno.Substring(0,7)) ($RamaBueno); tareas: $tareasInfo"',
  'Anotar "Equipo $Equipo; base $MB + A9A0342E + 36B58BD4; paquetes verificados; remoto 5f88487 / $($PublicadoBueno.Substring(0,7)) ($RamaBueno); tareas: $tareasInfo"'),
 ("('Atlas\\respaldo-p0-ruta-' + (Get-Date", "('Atlas\\respaldo-p028-' + (Get-Date"),
 ("$stagingRec=Join-Path $raizBackup 'recuperacion-08f5c92'", "$stagingRec=Join-Path $raizBackup 'recuperacion-95d47b7'"),
 ("$originalAsar=Join-Path $raizBackup 'original-c4e48b9b.asar'", "$originalAsar=Join-Path $raizBackup 'original-a9a0342e.asar'"),
 ("$respaldoRama='respaldo/antes-p0-ruta-' +", "$respaldoRama='respaldo/antes-p028-' +"),
 ("Anotar 'Motor en 2dfb400'", "Anotar 'Motor en 5f88487'"),
 ("Anotar 'Desktop en A9A0342E (95d47b7)'", "Anotar 'Desktop en 9522512F (da177e7)'"),
 ("Anotar 'INSTALADA: Motor 2dfb400 verificado antes de Desktop A9A0342E; tareas restituidas; Desktop permanece cerrado.'",
  "Anotar 'INSTALADA: Motor 5f88487 verificado antes de Desktop 9522512F; tareas restituidas; Desktop permanece cerrado.'"),
], 'actualizar.ps1')
s = s.replace('C4E48B9B', 'A9A0342E')   # mensajes de recuperacion: la base ahora es A9A0342E
# Defecto latente del kit de origen: $EscritorOficina se asignaba DESPUES de compararlo (inocuo
# alli porque OFICINA estaba vetada). Aqui OFICINA esta admitida: se asigna antes de la comparacion.
lin = "$EscritorOficina='pc-13570755-a42a-4f32-9e7e-de9ede1f3a7b'\r\n"
ancla = "if (-not $Sintetico) {\r\n if ($Equipo -eq 'CASA') {"
assert s.count(lin) == 1 and s.count(ancla) == 1 and s.index(lin) > s.index(ancla)
s = s.replace(lin, '').replace(ancla, "# Antes de comprobar el escritor (el kit de origen lo asignaba despues; inocuo alli porque OFICINA estaba vetada).\r\n" + lin + ancla)
viejos = ['2aa84d7', 'c4e48b9b', 'C4E48B9B', '08f5c92', 'ruta_20261215', 'p0-ruta', 'P0-RUTA', 'p0-ingreso-manual', '81f4d1ca']
permitidos = ['Kit derivado de ruta_20261215 (d768dcb)', "'integracion/p0-ruta-20261215'"]  # origen del kit y rama real de 2dfb400
t = s
for x in permitidos: t = t.replace(x, '')
quedan = [v for v in viejos if v in t]
if quedan: raise SystemExit(f'actualizar.ps1 conserva identificadores viejos: {quedan}')
io.open(destino / 'actualizar.ps1', 'w', encoding='utf-8-sig', newline='').write(s)

# ------------------------------------------------------------------ respaldar.ps1
r = leer('respaldar.ps1')
r = sust(r, [
 ("[Parameter(Mandatory=$true)][ValidateSet('CASA')][string]$Equipo,", "[Parameter(Mandatory=$true)][ValidateSet('CASA','OFICINA')][string]$Equipo,"),
 ('Iniciar-Registro "respaldo-p0-ruta-casa"', 'Iniciar-Registro "respaldo-p028-$($Equipo.ToLower())"'),
 ("if (-not $Sintetico -and (-not $EsCasa -or $Escritor -ne $EscritorCasa)) { throw 'Solo CASA' }",
  "if (-not $Sintetico) {\r\n if ($Equipo -eq 'CASA' -and (-not $EsCasa -or $Escritor -ne $EscritorCasa)) { throw 'Se pidio CASA y este equipo no es CASA' }\r\n"
  " if ($Equipo -eq 'OFICINA' -and ($EsCasa -or $Escritor -ne 'pc-13570755-a42a-4f32-9e7e-de9ede1f3a7b')) { throw 'Se pidio OFICINA y este equipo no es OFICINA' }\r\n}"),
 ("('Atlas\\respaldo-datos-ruta-' + $id)", "('Atlas\\respaldo-datos-p028-' + $id)"),
], 'respaldar.ps1')
quedan = [v for v in viejos if v in r]
if quedan: raise SystemExit(f'respaldar.ps1 conserva identificadores viejos: {quedan}')
io.open(destino / 'respaldar.ps1', 'w', encoding='utf-8-sig', newline='').write(r)
print('ok')

# ------------------------------------------------------------------ validar.ps1
# En el kit de origen A9A0342E/2dfb400 eran el DESTINO y C4E48B9B/2aa84d7 la BASE.
# Aquí la base es A9A0342E/2dfb400 y el destino 9522512F/5f88487: se usan marcadores
# intermedios para no confundir ambos papeles.
v = leer('validar.ps1')
A9_FULL = 'A9A0342E340FDD5873F30B619022017412D7FDF77BBE1A92D132EF28C3695922'
C4_FULL = 'C4E48B9B0113CBCE735503A838EF83FBB656DE8A3450EDAEFB21560B12C932FA'
v = sust(v, [
 ('# P0 Recalcular ruta. Solo CASA. Kit derivado de ruta_20261215 (5716240).',
  '# Validacion aislada del kit P-026 fase 2 + P-028 (CASA u OFICINA). Derivado de ruta_20261215 (d768dcb).'),
 ("[Parameter(Mandatory=$true)][ValidateSet('CASA')][string]$Equipo,", "[Parameter(Mandatory=$true)][ValidateSet('CASA','OFICINA')][string]$Equipo,"),
 ("$viejo='2aa84d7e5b298b2a65069157af157d8f965db73f'", f"$viejo='{M_VIEJO}'"),
 (f"nuevo='{M_VIEJO}'; bueno=$viejo; publicado='{M_VIEJO}'", f"nuevo='{M_NUEVO}'; bueno=$viejo; publicado='{M_NUEVO}'"),
 (f"asarNuevo='{A9_FULL}'", f"asarNuevo='{A_NUEVO.upper()}'"),
 (f"asarViejo='{C4_FULL}'", f"asarViejo='{A9_FULL}'"),
 (f"asarBueno='{C4_FULL}'", f"asarBueno='{A9_FULL}'"),
 ('git -C $orig update-ref refs/heads/integracion/p0-ruta-20261215 $H.publicado', 'git -C $orig update-ref refs/heads/entrega/p028-20261217/motor $H.publicado'),
 ('git -C $orig update-ref refs/heads/integracion/p0-ingreso-manual-20261215 $H.bueno', 'git -C $orig update-ref refs/heads/integracion/p0-ruta-20261215 $H.bueno'),
 ("$taskPath='\\AtlasPruebaRutaP0\\'", "$taskPath='\\AtlasPruebaP028\\'"),
 ("'^\\\\AtlasPruebaRutaP0\\\\'", "'^\\\\AtlasPruebaP028\\\\'"),
 ("'Atlas\\actualizacion_ruta_20261215.json'", "'Atlas\\actualizacion_p028_20261217.json'"),
 ("'respaldo/antes-p0-ruta-*'", "'respaldo/antes-p028-*'"),
 ("'Motor en 2dfb400'", "'Motor en 5f88487'"),
], 'validar.ps1')
v = v.replace('ACTUALIZAR-P0-RUTA', 'ACTUALIZAR-P028').replace('RECUPERAR-P0-RUTA', 'RECUPERAR-P028')
v = v.replace(A9_FULL, '@@A9FULL@@').replace(A_NUEVO.upper(), '@@NUFULL@@')  # huellas completas: intactas
v = v.replace('A9A0342E', '@@NUEVO@@').replace('C4E48B9B', 'A9A0342E').replace('@@NUEVO@@', '9522512F')
v = v.replace('@@A9FULL@@', A9_FULL).replace('@@NUFULL@@', A_NUEVO.upper())
assert v.count(A9_FULL) == 2 and v.count(A_NUEVO.upper()) == 1, 'huellas del validador'
v = v.replace('destino Motor 2dfb400', 'destino Motor 5f88487')
t = v.replace('Derivado de ruta_20261215 (d768dcb)', '').replace('refs/heads/integracion/p0-ruta-20261215', '')
quedan = [x for x in viejos + ['RutaP0', '2dfb400 +'] if x in t]
if quedan: raise SystemExit(f'validar.ps1 conserva identificadores viejos: {quedan}')
io.open(destino / 'validar.ps1', 'w', encoding='utf-8-sig', newline='').write(v)
print('ok validar')
