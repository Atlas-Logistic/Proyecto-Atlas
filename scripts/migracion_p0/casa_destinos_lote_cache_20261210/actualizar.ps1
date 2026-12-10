# CASA: Motor consolidado destinos equivalentes (8453717) + lote B1 con cache de geocodificacion (a0e5967). SOLO Motor; solo actua con -Aplicar.
# Mecanismo del kit p0_raices_casa (a973aa5). Base y recuperacion: Motor 5e5bef1. Destino: Motor 98aaf4c. Desktop 2A74D1FB (bc804ce) se exige antes y despues; nunca se copia.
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
Iniciar-Registro 'kit-destinos-lote-cache'
Cargar-Equipo
$lockPath=Join-Path $LocalAppData 'Atlas\actualizacion_destinos_lote_cache_20261210.lock'
try { $script:bloqueo=[IO.File]::Open($lockPath,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None) } catch { throw 'Ya hay una actualizacion destinos+lote cache en curso' }
if (($SinTareas -or $PruebaFalla) -and -not $Sintetico) { throw 'Opciones de prueba requieren SOLO_DATOS_SINTETICOS' }
if (-not $Sintetico) { if (($Equipo -eq 'CASA') -ne $EsCasa) { throw 'Equipo no coincide con CASA' } }
$MotorBueno='5e5bef1f659bbf931422c3aff906a0d27568a2db'
$MotorNuevo='98aaf4c26f25e18312b315e361923dfe7bf9e3bc'
$AsarInstalado='2a74d1fb555d9648ddade442dd701acd6fa76f9adf6c956806690268aff4852e'
$PyInstalado='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$RamaRemota='integracion/casa-destinos-lote-cache-20261210'
$Unpacked=Join-Path $Resources 'app.asar.unpacked\src\consulta_python.py'
$Estado=Join-Path $LocalAppData 'Atlas\actualizacion_destinos_lote_cache_20261210.json'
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
$Diario9145='.atlas_custodia/diarios/pc-b7804417-42c3-4be3-b8b1-9ea3db3ec36b/9145.json'
$Sha9145='8874c5256c1a81224722096227c4a08061ecdb4c08d6ab410d6d3842f0ced756'
# Mismo helper que casa_consolidada_20261210: PS 5.1 necesita tomar el Handle para que ExitCode no quede vacio.
function Python-Json([string[]]$argumentos, [int]$Segundos, [hashtable]$Entorno=@{}) {
 $salida=Join-Path $env:TEMP ('atlas-destinos-lote-' + [guid]::NewGuid().ToString('N'))
 $previos=@{}; foreach($k in $Entorno.Keys) { $previos[$k]=[Environment]::GetEnvironmentVariable($k,'Process'); [Environment]::SetEnvironmentVariable($k,$Entorno[$k],'Process') }
 try {
  $p=Start-Process -FilePath $Python -ArgumentList $argumentos -WorkingDirectory $Motor -NoNewWindow -PassThru -RedirectStandardOutput "$salida.out" -RedirectStandardError "$salida.err"
  $null=$p.Handle
  if (-not $p.WaitForExit($Segundos*1000)) { try { $p.Kill() } catch {}; return @{codigo=-1; json=$null; texto="SIN RESPUESTA en $Segundos s"} }
  $p.WaitForExit()
  $lineas=@((Get-Content -LiteralPath "$salida.out","$salida.err" -ErrorAction SilentlyContinue) | Where-Object { "$_".Trim().StartsWith('{') })
  $j=$null; if ($lineas.Count) { try { $j=$lineas[-1] | ConvertFrom-Json } catch {} }
  return @{codigo=$p.ExitCode; json=$j; texto=($lineas -join ' ')}
 } finally {
  foreach($k in $previos.Keys) { [Environment]::SetEnvironmentVariable($k,$previos[$k],'Process') }
  Remove-Item -LiteralPath "$salida.out","$salida.err" -ErrorAction SilentlyContinue
 }
}
function Contar([object]$v) { if ($null -eq $v) { return 0 }; if ($v -is [array]) { return $v.Count }; if ($v -is [int] -or $v -is [long]) { return [int]$v }; return @($v.PSObject.Properties).Count }
# Custodia con la CLI oficial clasificada (solo lectura): 0 distintos, unico diario abierto = 9145 exacto y permanente.
# Obligatoria en el equipo real; en ensayo SOLO_DATOS_SINTETICOS sin token se omite y se anota.
function Exigir-Custodia([string]$cuando) {
 if ($Sintetico -and -not $env:ATLAS_CLOUD_MOTOR_TOKEN) { Anotar "Custodia ${cuando}: OMITIDA (ensayo sintetico sin Cloud)"; return }
 $entorno=@{ATLAS_DATA_DIR=$RaizPublicada; LOCALAPPDATA=$LocalAppData}
 for ($i=1; $i -le 2; $i++) {
  $c=Python-Json @('-B','-X','utf8','-m','atlas_core.estado_confirmado','--verificar','--raiz-atlas',"`"$RaizTrabajo`"") 600 $entorno
  $abiertos=@($c.json.diarios_abiertos)
  if ($c.codigo -eq 0 -and $c.json -and (Contar $c.json.distintos) -eq 0 -and $abiertos.Count -eq 1 -and $abiertos[0] -eq $Diario9145) {
   $rev=Leer-Json (Join-Path $LocalAppData 'Atlas\cache\estado_confirmado\diarios_en_revision.json')
   $d=if ($rev) { $rev.$Diario9145 } else { $null }
   if (-not $d -or $d.sha256 -ne $Sha9145 -or $d.permanente -ne $true -or @($rev.PSObject.Properties).Count -ne 1) { throw "Custodia ${cuando}: 9145 no exacto/permanente en diarios_en_revision.json" }
   Anotar "Custodia ${cuando}: v$($c.json.version), $($c.json.archivos) archivos, 0 distintos; unico abierto 9145 exacto y permanente"
   return
  }
  Anotar "Custodia ${cuando} intento ${i}: codigo $($c.codigo) $($c.texto)"
 }
 throw "Custodia $cuando no verificada"
}
# Compuerta del Motor nuevo: identidad (CLI clasificada responde SIN_SESION, codigo 77) y codigo de ambas correcciones cargado.
function Compuerta-Motor {
 if ((Git rev-parse HEAD) -ne $MotorNuevo) { throw 'Motor nuevo no quedo en HEAD' }
 $q=Python-Json @('-B','-X','utf8','usuarios_atlas.py','quien-soy') 120 @{ATLAS_DATA_DIR=$RaizPublicada; LOCALAPPDATA=$LocalAppData}
 # Ensayo sintetico: su registro minimo responde REGISTRO_ILEGIBLE; basta la puerta activa (77). Equipo real: SIN_SESION exacto.
 $esperado=if ($Sintetico) { $q.codigo -eq 77 } else { $q.codigo -eq 77 -and $q.json -and $q.json.codigo -eq 'SIN_SESION' }
 if (-not $esperado) { throw "Identidad del Motor nuevo no responde como se espera: codigo $($q.codigo) $($q.texto)" }
 $lote=Get-Content -LiteralPath (Join-Path $Motor 'atlas_core\transaccion_lote.py') -Raw
 $dp=Get-Content -LiteralPath (Join-Path $Motor 'atlas_core\decisiones_pendientes.py') -Raw
 if ($lote -notmatch 'FUSIONABLES = \{"cache/geocodificacion/geocodificacion_cache\.json"' -or $dp -notmatch 'def fusionar_preguntas_destino_equivalentes') { throw 'El Motor instalado no contiene ambas correcciones' }
 Anotar 'Motor nuevo: quien-soy -> SIN_SESION (puerta e identidad operativas); lote con cache fusionable y destinos equivalentes presentes'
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
 if (-not $Aplicar) { Anotar 'SIMULACION: reversion a 5e5bef1 verificada; sin cambios'; exit 0 }
 if ($Confirmo -ne 'REVERTIR-DESTINOS-LOTE-CACHE') { throw 'Confirmacion incorrecta' }
 Pausar-Activas
 try {
  $antes=Huellas-Completas
  Recuperar-Motor $e
  if (@(Comparar-Huellas $antes (Huellas-Completas)).Count) { throw 'Datos cambiaron durante reversion' }
  $e.estado='REVERTIDA'; Escribir-Json $Estado $e
  Reanudar-Tareas $e
  Anotar 'REVERTIDA a 5e5bef1; Desktop permanece cerrado.'
 } catch { Mantener-Pausadas $e; $e.estado='REVERSION_FALLIDA'; Escribir-Json $Estado $e; Anotar 'REVERSION FALLIDA: Desktop cerrado; PULL pausado.'; throw }
 exit 0
}

if (Test-Path -LiteralPath $Estado) { throw 'Existe estado destinos+lote cache anterior: revisar o revertir antes de continuar' }
if ($actual -ne $MotorBueno) { throw 'Motor no coincide con base exacta 5e5bef1' }
$remoto=Git ls-remote --heads origin $RamaRemota
if (($remoto -split '\s+')[0] -ne $MotorNuevo) { throw 'Motor destino no coincide con remoto' }
[void](Git fetch --quiet origin $RamaRemota)
if ((Git rev-parse FETCH_HEAD) -ne $MotorNuevo -or -not (GitOk merge-base --is-ancestor $MotorBueno $MotorNuevo)) { throw 'Destino no es avance rapido verificado' }
$cambiados=@((Git diff --name-only $MotorBueno $MotorNuevo) -split "`n" | Where-Object { $_ })
Anotar ("Archivos del Motor que cambian: " + ($cambiados -join ', '))
if (-not $Aplicar) { Anotar 'SIMULACION: base, destino remoto, Desktop e identidad verificados; no se modifico nada'; exit 0 }
if ($Confirmo -ne 'ACTUALIZAR-DESTINOS-LOTE-CACHE') { throw 'Confirmacion incorrecta' }
Exigir-Custodia 'previa'
[void](Git branch ("respaldo/antes-destinos-lote-cache-"+(Get-Date -Format 'yyyyMMdd-HHmmss')) $actual)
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
 Compuerta-Motor
 Exigir-Custodia 'tras mover el Motor'
 if (@(Comparar-Huellas $antes (Huellas-Completas)).Count) { throw 'Datos cambiaron durante actualizacion' }
 $e.estado='INSTALADA'; Escribir-Json $Estado $e
 Reanudar-Tareas $e
 Anotar 'INSTALADA: Motor 98aaf4c verificado; Desktop 2A74D1FB intacto y cerrado.'
} catch {
 $errorOriginal=$_
 try {
  Recuperar-Motor $e
  if (@(Comparar-Huellas $antes (Huellas-Completas)).Count) { throw 'Datos cambiaron; tareas permanecen pausadas' }
  $e.estado='REVERTIDA'; Escribir-Json $Estado $e
  Reanudar-Tareas $e
  Anotar 'Falla: Motor devuelto a 5e5bef1, Desktop cerrado.'
 } catch { Mantener-Pausadas $e; $e.estado='REVERSION_FALLIDA'; Escribir-Json $Estado $e; Anotar 'REVERSION FALLIDA: Desktop cerrado; PULL pausado.'; throw }
 throw $errorOriginal
}
