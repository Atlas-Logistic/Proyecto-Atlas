# Alta autonoma de vehiculos (CASA): solo actua con -Aplicar. Mecanismo del kit alta_chofer_casa (0761970).
# Base y recuperacion: Motor 9816a43 + Desktop C13B9D68. Destino: Motor 5e30e57 + Desktop 271C40F9.
param(
 [Parameter(Mandatory=$true)][ValidateSet('CASA')][string]$Equipo,
 [ValidateSet('Actualizar','Revertir','Recuperar')][string]$Operacion='Actualizar',
 [string]$Paquete='', [switch]$Aplicar, [string]$Confirmo='',
 [string]$LocalAppData=$env:LOCALAPPDATA, [string]$DesktopDir='',
 [switch]$SinTareas, [string]$FiltroTareas='',
 [ValidateSet('','despues_motor','despues_asar','recuperacion','fallar_recuperacion')][string]$PruebaFalla=''
)
$ErrorActionPreference='Stop'
if (-not $DesktopDir) { $DesktopDir=Join-Path $LocalAppData 'Programs\Atlas Viajes' }
$propio=$PSScriptRoot
. (Join-Path (Split-Path $propio -Parent) 'oficina_acumulada\comun_oficina.ps1')
Iniciar-Registro 'kit-alta-vehiculo'
Cargar-Equipo
$lockPath=Join-Path $LocalAppData 'Atlas\actualizacion_alta_vehiculo_20261209.lock'
try { $script:bloqueo=[IO.File]::Open($lockPath,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None) } catch { throw 'Ya hay una actualizacion de alta de vehiculos en curso' }
if (($SinTareas -or $FiltroTareas -or $PruebaFalla) -and -not $Sintetico) { throw 'Opciones de prueba requieren SOLO_DATOS_SINTETICOS' }
if (-not $Sintetico) {
 if (($Equipo -eq 'CASA') -ne $EsCasa) { throw 'Equipo no coincide con CASA/OFICINA' }
}
$MotorBueno='9816a43239f51b379bae1e4944f5675836575a3e'
$MotorNuevo='5e30e57db27718e04c5eab2fe0fda600e86130a8'
$AsarBueno='c13b9d68317747f7eb78ceda9898e93dbc822b94a9587c23e3390dbe1e720828'
$AsarNuevo='271c40f90d69e0ceca9c3f78056b2acf1edf7ffed6439ad90c60b94ac7dc0cab'
$PyBueno='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$PyNuevo='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$ZipHash='1f72a7c806dfba92fb42059678c5ca9a423d0de2bc2934fb678e6b01b2956210'
$RamaRemota='integracion/alta-vehiculo-20261209'
$Unpacked=Join-Path $Resources 'app.asar.unpacked\src\consulta_python.py'
$Estado=Join-Path $LocalAppData 'Atlas\actualizacion_alta_vehiculo_20261209.json'
function Exigir-Huella($p,$h) { if (-not (Test-Path -LiteralPath $p -PathType Leaf) -or (Huella $p) -ne $h) { throw "Archivo ausente o huella incorrecta: $p" } }
function Identidad-Activa {
 foreach($r in $Registros) { $j=Leer-Json $r; if (-not $j -or $j.empresa_id -ne 'mbt' -or $j.exigir_identidad -ne $true) { throw 'Identidad MBT no verificable o no activa en ambas raices' } }
 if ((Huella $Registros[0]) -ne (Huella $Registros[1])) { throw 'Registros de identidad difieren entre raices' }
}
# No se crea Atlas_empresas en produccion: si existiera, la instalacion se detiene (fuera de lo validado aqui).
function Sin-AtlasEmpresas { if (Test-Path -LiteralPath (Join-Path (Split-Path $RaizPublicada -Parent) 'Atlas_empresas')) { throw 'Existe Atlas_empresas junto a la raiz publicada: fuera del alcance de esta instalacion' } }
function Huellas-Comerciales {
 $h=Huellas-Datos
 $archivos=@(
  (Join-Path $LocalAppData 'Atlas\desktop_operacion.json'),
  (Join-Path $LocalAppData 'Atlas\raiz_publicada.json'),
  (Join-Path $LocalAppData 'Atlas\escritor_operativo_id.txt'),
  (Join-Path $LocalAppData 'Atlas\pull_autorizacion.json'),
  (Join-Path $LocalAppData 'Atlas\cache\estado_confirmado\diarios_en_revision.json'),
  (Join-Path $RaizTrabajo 'catalogos_privados\usuarios_mobile.json'),
  (Join-Path $RaizTrabajo 'catalogos_privados\choferes.json'),
  (Join-Path $RaizTrabajo 'catalogos_privados\vehiculos.json'),
  (Join-Path (Split-Path $RaizPublicada -Parent) 'Atlas_plataforma\usuarios_plataforma.json'),
  (Join-Path $DesktopDir 'config.json')
 )
 foreach($f in $archivos) { $h["config:$f"]=if(Test-Path -LiteralPath $f -PathType Leaf){Huella $f}else{'ausente'} }
 return $h
}
function Confirmar-Recuperacion($e) {
 Exigir-Huella $e.asar_recuperacion $AsarBueno
 Exigir-Huella $e.python_recuperacion $PyBueno
 if ((Git rev-parse $MotorBueno) -ne $MotorBueno) { throw 'Motor compatible no disponible' }
}
function Copiar-Verificado($origen,$destino,$hash) {
 Exigir-Huella $origen $hash
 $temp="$destino.alta-vehiculo-$PID.tmp"
 Copy-Item -LiteralPath $origen -Destination $temp -Force
 Exigir-Huella $temp $hash
 Move-Item -LiteralPath $temp -Destination $destino -Force
 Exigir-Huella $destino $hash
}
function Recuperar-Compatible($e) {
 Confirmar-Recuperacion $e
 if ($PruebaFalla -in @('recuperacion','fallar_recuperacion')) { throw 'PRUEBA: falla de recuperacion' }
 # Vuelve a la pareja instalada antes: Motor 9816a43 + Desktop C13B9D68 (identidad MBT activa).
 Mover-Motor $MotorBueno $e.rama
 Copiar-Verificado $e.python_recuperacion $Unpacked $PyBueno
 Copiar-Verificado $e.asar_recuperacion $Asar $AsarBueno
 if ((Git rev-parse HEAD) -ne $MotorBueno) { throw 'Motor de recuperacion incorrecto' }
 Identidad-Activa
}
function Mantener-Pausadas($e) {
 foreach($t in $e.tareas) { if (-not $SinTareas) { try { Disable-ScheduledTask -TaskPath $t.ruta -TaskName $t.nombre | Out-Null } catch { Anotar "ERROR al pausar tarea: $($t.nombre)" } } }
}
function Reanudar-Tareas($e) {
 foreach($t in $e.tareas) {
  if (-not $SinTareas) { Enable-ScheduledTask -TaskPath $t.ruta -TaskName $t.nombre | Out-Null; if ((Get-ScheduledTask -TaskPath $t.ruta -TaskName $t.nombre).State -eq 'Disabled') { throw "No se pudo reactivar tarea $($t.nombre)" } }
 }
}
# Al recuperar, primero cerrar y pausar incluso si la comprobacion posterior falla.
if ($Operacion -ne 'Actualizar' -and $Aplicar) {
 if ($Confirmo -ne 'RECUPERAR-ALTA-VEHICULO') { throw 'Confirmacion incorrecta' }
 [void](Cerrar-Desktop)
 $actualmenteActivas=@(Tareas-Atlas | Where-Object {$_.State -ne 'Disabled'})
 foreach($t in $actualmenteActivas) { Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null }
 Esperar-Tareas-Quietas $actualmenteActivas; Esperar-Motor-Libre
}
Identidad-Activa
if (@(Cambios-Versionados).Count) { throw 'Hay cambios versionados ajenos; resolver antes' }
$actual=Git rev-parse HEAD
$rama=Git rev-parse --abbrev-ref HEAD
if ($rama -eq 'HEAD') { $rama='' }
if ($Operacion -ne 'Actualizar') {
 $e=Leer-Json $Estado
 if (-not $e -or $e.motor -ne $Motor -or $e.equipo -ne $Equipo) { throw 'Falta estado de este equipo' }
 if ($actual -notin @($MotorNuevo,$MotorBueno)) { throw 'Motor no corresponde a estado recuperable' }
 Confirmar-Recuperacion $e
 if (-not $Aplicar) { Anotar 'SIMULACION: recuperacion compatible verificada; sin cambios'; exit 0 }
 if ($Confirmo -ne 'RECUPERAR-ALTA-VEHICULO') { throw 'Confirmacion incorrecta' }
 try {
  $antes=Huellas-Comerciales
  Recuperar-Compatible $e
  if (@(Comparar-Huellas $antes (Huellas-Comerciales)).Count) { throw 'Datos cambiaron durante recuperacion' }
  $e.estado='RECUPERADA'; Escribir-Json $Estado $e
  Reanudar-Tareas $e
  Anotar 'Recuperacion compatible completa; Desktop permanece cerrado.'
 } catch { Mantener-Pausadas $e; $e.estado='RECUPERACION_FALLIDA'; Escribir-Json $Estado $e; Anotar 'RECUPERACION FALLIDA: Desktop cerrado; se intento mantener PULL pausado.'; throw }
 exit 0
}
if (Test-Path -LiteralPath $Estado) { throw 'Existe estado de alta de vehiculos anterior: revisar o recuperar antes de continuar' }
Sin-AtlasEmpresas
$base=$MotorBueno
$baseAsar=$AsarBueno
if ($actual -ne $base) { throw 'Motor no coincide con base exacta' }
Exigir-Huella $Asar $baseAsar; Exigir-Huella $Unpacked $PyBueno
if (-not $Paquete) { throw 'Falta paquete ZIP' }; Exigir-Huella $Paquete $ZipHash
if ((Get-Item -LiteralPath $Exe).VersionInfo.ProductVersion -ne '31.7.7' -and -not $Sintetico) { throw 'Version de Electron no verificada' }
$remoto=Git ls-remote --heads origin $RamaRemota
if (($remoto -split '\s+')[0] -ne $MotorNuevo) { throw 'Motor destino no coincide con remoto' }
[void](Git fetch --quiet origin $RamaRemota)
if ((Git rev-parse FETCH_HEAD) -ne $MotorNuevo -or -not (GitOk merge-base --is-ancestor $base $MotorNuevo)) { throw 'Destino no es avance rapido verificado' }
if (-not $Aplicar) { Anotar 'SIMULACION: bases y ZIP verificados; no se modifico nada'; exit 0 }
if ($Confirmo -ne 'ACTUALIZAR-ALTA-VEHICULO') { throw 'Confirmacion incorrecta' }
$raizBackup=Join-Path $LocalAppData ('Atlas\respaldo-alta-vehiculo-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $raizBackup | Out-Null
$staging=Join-Path $raizBackup 'candidato'
Expand-Archive -LiteralPath $Paquete -DestinationPath $staging
$candAsar=Join-Path $staging 'resources\app.asar'; $candPy=Join-Path $staging 'resources\app.asar.unpacked\src\consulta_python.py'
Exigir-Huella $candAsar $AsarNuevo; Exigir-Huella $candPy $PyNuevo
$originalAsar=Join-Path $raizBackup 'original.asar'
Copy-Item -LiteralPath $Asar -Destination $originalAsar
Exigir-Huella $originalAsar $baseAsar
$recAsar=Join-Path $raizBackup 'recuperacion.asar'; $recPy=Join-Path $raizBackup 'recuperacion-consulta.py'
Copy-Item -LiteralPath $Unpacked -Destination $recPy
Copy-Item -LiteralPath $Asar -Destination $recAsar
Exigir-Huella $recAsar $AsarBueno; Exigir-Huella $recPy $PyBueno
[void](Git branch ("respaldo/antes-alta-vehiculo-"+(Get-Date -Format 'yyyyMMdd-HHmmss')) $actual)
$tareas=@(Tareas-Atlas | Where-Object {$_.State -ne 'Disabled'})
$e=[ordered]@{equipo=$Equipo; motor=$Motor; rama=$rama; motor_antes=$actual; estado='PREPARADA'; asar_original=$originalAsar; asar_recuperacion=$recAsar; python_recuperacion=$recPy; tareas=@($tareas | ForEach-Object {@{ruta=$_.TaskPath;nombre=$_.TaskName}})}
Escribir-Json $Estado $e
[void](Cerrar-Desktop)
foreach($t in $tareas) { Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null }
Esperar-Tareas-Quietas $tareas; Esperar-Motor-Libre
try {
 $e.estado='EN_CURSO'; Escribir-Json $Estado $e
 $antes=Huellas-Comerciales
 Mover-Motor $MotorNuevo $rama
 if ($PruebaFalla -in @('despues_motor','fallar_recuperacion')) { throw 'PRUEBA: falla tras Motor' }
 Copiar-Verificado $candPy $Unpacked $PyNuevo
 Copiar-Verificado $candAsar $Asar $AsarNuevo
 if ($PruebaFalla -eq 'despues_asar') { throw 'PRUEBA: falla tras Desktop' }
 Identidad-Activa
 if (@(Comparar-Huellas $antes (Huellas-Comerciales)).Count) { throw 'Datos cambiaron durante actualizacion' }
 $e.estado='INSTALADA'; Escribir-Json $Estado $e
 Reanudar-Tareas $e
 Anotar 'INSTALADA: Motor y Desktop verificados; Desktop permanece cerrado.'
} catch {
 $errorOriginal=$_
 try {
  Recuperar-Compatible $e
  if (@(Comparar-Huellas $antes (Huellas-Comerciales)).Count) { throw 'Datos cambiaron; tareas permanecen pausadas' }
  $e.estado='RECUPERADA'; Escribir-Json $Estado $e
  Reanudar-Tareas $e
  Anotar 'Falla: recuperacion compatible completa, Desktop cerrado.'
 } catch { Mantener-Pausadas $e; $e.estado='RECUPERACION_FALLIDA'; Escribir-Json $Estado $e; Anotar 'RECUPERACION FALLIDA: Desktop cerrado; se intento mantener PULL pausado.'; throw }
 throw $errorOriginal
}
