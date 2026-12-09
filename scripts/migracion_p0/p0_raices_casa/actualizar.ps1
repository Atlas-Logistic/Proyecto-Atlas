# Correccion P0 multiempresa (CASA): SOLO Motor; solo actua con -Aplicar. Mecanismo del kit alta_chofer_casa (0761970).
# Base y recuperacion: Motor b6f2220. Destino: Motor 9816a43. Desktop C13B9D68 se exige antes y despues; nunca se copia.
param(
 [Parameter(Mandatory=$true)][ValidateSet('CASA')][string]$Equipo,
 [ValidateSet('Actualizar','Revertir')][string]$Operacion='Actualizar',
 [switch]$Aplicar, [string]$Confirmo='',
 [string]$LocalAppData=$env:LOCALAPPDATA, [string]$DesktopDir='',
 [switch]$SinTareas,
 [ValidateSet('','despues_motor','recuperacion')][string]$PruebaFalla=''
)
$ErrorActionPreference='Stop'
if (-not $DesktopDir) { $DesktopDir=Join-Path $LocalAppData 'Programs\Atlas Viajes' }
$propio=$PSScriptRoot
. (Join-Path (Split-Path $propio -Parent) 'oficina_acumulada\comun_oficina.ps1')
Iniciar-Registro 'kit-p0-raices'
Cargar-Equipo
$lockPath=Join-Path $LocalAppData 'Atlas\actualizacion_p0_raices_20261209.lock'
try { $script:bloqueo=[IO.File]::Open($lockPath,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None) } catch { throw 'Ya hay una actualizacion P0 raices en curso' }
if (($SinTareas -or $PruebaFalla) -and -not $Sintetico) { throw 'Opciones de prueba requieren SOLO_DATOS_SINTETICOS' }
if (-not $Sintetico) { if (($Equipo -eq 'CASA') -ne $EsCasa) { throw 'Equipo no coincide con CASA' } }
$MotorBueno='b6f22207bd9eff024c258fe6cf918d488ae73ec5'
$MotorNuevo='9816a43239f51b379bae1e4944f5675836575a3e'
$AsarInstalado='c13b9d68317747f7eb78ceda9898e93dbc822b94a9587c23e3390dbe1e720828'
$PyInstalado='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$RamaRemota='integracion/p0-multiempresa-raices-20261209'
$Unpacked=Join-Path $Resources 'app.asar.unpacked\src\consulta_python.py'
$Estado=Join-Path $LocalAppData 'Atlas\actualizacion_p0_raices_20261209.json'
function Exigir-Huella($p,$h) { if (-not (Test-Path -LiteralPath $p -PathType Leaf) -or (Huella $p) -ne $h) { throw "Archivo ausente o huella incorrecta: $p" } }
function Exigir-Desktop { Exigir-Huella $Asar $AsarInstalado; Exigir-Huella $Unpacked $PyInstalado }
function Identidad-Activa {
 foreach($r in $Registros) { $j=Leer-Json $r; if (-not $j -or $j.empresa_id -ne 'mbt' -or $j.exigir_identidad -ne $true) { throw 'Identidad MBT no verificable o no activa en ambas raices' } }
 if ((Huella $Registros[0]) -ne (Huella $Registros[1])) { throw 'Registros de identidad difieren entre raices' }
}
# No se crea Atlas_empresas en produccion: si existiera, la instalacion se detiene (fuera de lo validado aqui).
function Sin-AtlasEmpresas { if (Test-Path -LiteralPath (Join-Path (Split-Path $RaizPublicada -Parent) 'Atlas_empresas')) { throw 'Existe Atlas_empresas junto a la raiz publicada: fuera del alcance de esta instalacion' } }
function Huellas-Completas {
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
  (Join-Path $DesktopDir 'config.json'), $Asar, $Unpacked
 )
 foreach($f in $archivos) { $h["config:$f"]=if(Test-Path -LiteralPath $f -PathType Leaf){Huella $f}else{'ausente'} }
 return $h
}
function Recuperar-Motor($e) {
 if ($PruebaFalla -eq 'recuperacion') { throw 'PRUEBA: falla de recuperacion' }
 if ((Git rev-parse $MotorBueno) -ne $MotorBueno) { throw 'Motor de recuperacion no disponible' }
 Mover-Motor $MotorBueno $e.rama
 if ((Git rev-parse HEAD) -ne $MotorBueno) { throw 'Motor de recuperacion incorrecto' }
 Exigir-Desktop; Identidad-Activa
}
function Mantener-Pausadas($e) { foreach($t in $e.tareas) { if (-not $SinTareas) { try { Disable-ScheduledTask -TaskPath $t.ruta -TaskName $t.nombre | Out-Null } catch { Anotar "ERROR al pausar tarea: $($t.nombre)" } } } }
function Reanudar-Tareas($e) {
 foreach($t in $e.tareas) { if (-not $SinTareas) { Enable-ScheduledTask -TaskPath $t.ruta -TaskName $t.nombre | Out-Null; if ((Get-ScheduledTask -TaskPath $t.ruta -TaskName $t.nombre).State -eq 'Disabled') { throw "No se pudo reactivar tarea $($t.nombre)" } } }
}
function Pausar-Activas {
 [void](Cerrar-Desktop)
 $activas=@(Tareas-Atlas | Where-Object {$_.State -ne 'Disabled'})
 foreach($t in $activas) { Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null }
 Esperar-Tareas-Quietas $activas; Esperar-Motor-Libre
}

Identidad-Activa; Sin-AtlasEmpresas; Exigir-Desktop
if (@(Cambios-Versionados).Count) { throw 'Hay cambios versionados ajenos; resolver antes' }
$actual=Git rev-parse HEAD
$rama=Git rev-parse --abbrev-ref HEAD
if ($rama -eq 'HEAD') { $rama='' }

if ($Operacion -eq 'Revertir') {
 $e=Leer-Json $Estado
 if (-not $e -or $e.motor -ne $Motor -or $e.equipo -ne $Equipo) { throw 'Falta estado de este equipo' }
 if ($actual -notin @($MotorNuevo,$MotorBueno)) { throw 'Motor no corresponde a estado recuperable' }
 if ((Git rev-parse $MotorBueno) -ne $MotorBueno) { throw 'Motor de recuperacion no disponible' }
 if (-not $Aplicar) { Anotar 'SIMULACION: reversion a b6f2220 verificada; sin cambios'; exit 0 }
 if ($Confirmo -ne 'REVERTIR-P0-RAICES') { throw 'Confirmacion incorrecta' }
 Pausar-Activas
 try {
  $antes=Huellas-Completas
  Recuperar-Motor $e
  if (@(Comparar-Huellas $antes (Huellas-Completas)).Count) { throw 'Datos cambiaron durante reversion' }
  $e.estado='REVERTIDA'; Escribir-Json $Estado $e
  Reanudar-Tareas $e
  Anotar 'REVERTIDA a b6f2220; Desktop permanece cerrado.'
 } catch { Mantener-Pausadas $e; $e.estado='REVERSION_FALLIDA'; Escribir-Json $Estado $e; Anotar 'REVERSION FALLIDA: Desktop cerrado; PULL pausado.'; throw }
 exit 0
}

if (Test-Path -LiteralPath $Estado) { throw 'Existe estado P0 raices anterior: revisar o revertir antes de continuar' }
if ($actual -ne $MotorBueno) { throw 'Motor no coincide con base exacta b6f2220' }
$remoto=Git ls-remote --heads origin $RamaRemota
if (($remoto -split '\s+')[0] -ne $MotorNuevo) { throw 'Motor destino no coincide con remoto' }
[void](Git fetch --quiet origin $RamaRemota)
if ((Git rev-parse FETCH_HEAD) -ne $MotorNuevo -or -not (GitOk merge-base --is-ancestor $MotorBueno $MotorNuevo)) { throw 'Destino no es avance rapido verificado' }
$cambiados=@((Git diff --name-only $MotorBueno $MotorNuevo) -split "`n" | Where-Object { $_ })
Anotar ("Archivos del Motor que cambian: " + ($cambiados -join ', '))
if (-not $Aplicar) { Anotar 'SIMULACION: base, destino remoto, Desktop e identidad verificados; no se modifico nada'; exit 0 }
if ($Confirmo -ne 'ACTUALIZAR-P0-RAICES') { throw 'Confirmacion incorrecta' }
[void](Git branch ("respaldo/antes-p0-raices-"+(Get-Date -Format 'yyyyMMdd-HHmmss')) $actual)
$tareas=@(Tareas-Atlas | Where-Object {$_.State -ne 'Disabled'})
$e=[ordered]@{equipo=$Equipo; motor=$Motor; rama=$rama; motor_antes=$actual; motor_destino=$MotorNuevo; asar=$AsarInstalado; estado='PREPARADA'; tareas=@($tareas | ForEach-Object {@{ruta=$_.TaskPath;nombre=$_.TaskName}})}
Escribir-Json $Estado $e
[void](Cerrar-Desktop)
foreach($t in $tareas) { if (-not $SinTareas) { Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null } }
Esperar-Tareas-Quietas $tareas; Esperar-Motor-Libre
try {
 $e.estado='EN_CURSO'; Escribir-Json $Estado $e
 $antes=Huellas-Completas
 Mover-Motor $MotorNuevo $rama
 if ($PruebaFalla -eq 'despues_motor') { throw 'PRUEBA: falla tras Motor' }
 Exigir-Desktop; Identidad-Activa
 if (@(Comparar-Huellas $antes (Huellas-Completas)).Count) { throw 'Datos cambiaron durante actualizacion' }
 $e.estado='INSTALADA'; Escribir-Json $Estado $e
 Reanudar-Tareas $e
 Anotar 'INSTALADA: Motor 9816a43 verificado; Desktop C13B9D68 intacto y cerrado.'
} catch {
 $errorOriginal=$_
 try {
  Recuperar-Motor $e
  if (@(Comparar-Huellas $antes (Huellas-Completas)).Count) { throw 'Datos cambiaron; tareas permanecen pausadas' }
  $e.estado='REVERTIDA'; Escribir-Json $Estado $e
  Reanudar-Tareas $e
  Anotar 'Falla: Motor devuelto a b6f2220, Desktop cerrado.'
 } catch { Mantener-Pausadas $e; $e.estado='REVERSION_FALLIDA'; Escribir-Json $Estado $e; Anotar 'REVERSION FALLIDA: Desktop cerrado; PULL pausado.'; throw }
 throw $errorOriginal
}
