# P0 transporte nuevo Mobile 14/12/2026 (SOLO CASA, SOLO MOTOR): Motor fix/p0-transporte-nuevo-mobile-20261214
# (= cee17d7 + resolver_envio_mobile: «Confirmar viaje» de Revision acepta un transporte NUEVO de 10 digitos cuando el
# envio tiene documento, con protecciones contra duplicados y asociacion a viaje de otro chofer/fecha; caso 493585).
# Desktop NO cambia: asar C4E48B9B y consulta_python 36B58BD4 se verifican antes y despues. Mismo mecanismo del kit
# retencion de reportes (882b910): pausa y espera del PULL, respaldo verificado de G:/reportes/vigentes en D:, respaldo
# de los archivos operacionales que tocara la recuperacion, compuerta del Motor y recuperacion automatica.
# Base exacta = recuperacion: CASA cee17d7 + C4E48B9B (rama integracion/retencion-reportes-20261214). OFICINA no
# autorizada. Solo actua con -Aplicar.
param(
 [Parameter(Mandatory=$true)][ValidateSet('CASA')][string]$Equipo,
 [ValidateSet('Actualizar','Revertir','Recuperar')][string]$Operacion='Actualizar',
 [switch]$Aplicar, [string]$Confirmo='',
 [string]$LocalAppData=$env:LOCALAPPDATA, [string]$DesktopDir='',
 [switch]$SinTareas, [string]$FiltroTareas='', [switch]$SinCloud,
 [ValidateSet('','despues_motor','compuerta_motor','antes_de_cerrar','recuperacion','fallar_recuperacion')][string]$PruebaFalla='',
 [int]$MinutosSinProgreso=15, [int]$MinutosMaximos=90, [string]$RespaldoReportes=''
)
$ErrorActionPreference='Stop'
if (-not $DesktopDir) { $DesktopDir=Join-Path $LocalAppData 'Programs\Atlas Viajes' }
$propio=$PSScriptRoot
. (Join-Path (Split-Path $propio -Parent) 'oficina_acumulada\comun_oficina.ps1')
Iniciar-Registro "kit-transporte-nuevo-mobile-$($Equipo.ToLower())"
Cargar-Equipo
$lockPath=Join-Path $LocalAppData 'Atlas\actualizacion_transporte_nuevo_mobile_20261214.lock'
try { $script:bloqueo=[IO.File]::Open($lockPath,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None) } catch { throw 'Ya hay una actualizacion de transporte nuevo Mobile en curso' }
if (($SinTareas -or $FiltroTareas -or $PruebaFalla -or $SinCloud) -and -not $Sintetico) { throw 'Opciones de prueba requieren SOLO_DATOS_SINTETICOS' }
if (-not $Sintetico) {
 if (-not $EsCasa) { throw 'Se pidio -Equipo CASA pero este equipo no es CASA' }
 if ($Escritor -ne $EscritorCasa) { throw 'Escritor CASA no coincide' }
}
$MotorViejo='cee17d7369ff55fde26439ac7c3ac763c8fad9cc'  # base CASA = recuperacion (instalada 14/12 12:59, kit consolidacion de entregas)
$RamaBueno='integracion/retencion-reportes-20261214'; $PublicadoBueno=$MotorViejo
$MotorBueno=$MotorViejo
$MotorNuevo='2df493c7aa88e437f23d61ebfa7c362790a3bef4'
$MotorPublicado=$MotorNuevo
$RamaRemota='fix/p0-transporte-nuevo-mobile-20261214'
$AsarFijo='c4e48b9b0113cbce735503a838ef83fbb656de8a3450edaefb21560b12c932fa'
$PyFijo='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$MB=$MotorBueno.Substring(0,7)
$Diario9145='.atlas_custodia/diarios/pc-b7804417-42c3-4be3-b8b1-9ea3db3ec36b/9145.json'
$Sha9145='8874c5256c1a81224722096227c4a08061ecdb4c08d6ab410d6d3842f0ced756'
$Unpacked=Join-Path $Resources 'app.asar.unpacked\src\consulta_python.py'
$Estado=Join-Path $LocalAppData 'Atlas\actualizacion_transporte_nuevo_mobile_20261214.json'
$CacheCustodia=Join-Path $LocalAppData 'Atlas\cache\estado_confirmado'
$Confirmacion='ACTUALIZAR-TRANSPORTE-NUEVO-MOBILE'
$ConfirmacionRecuperar='RECUPERAR-TRANSPORTE-NUEVO-MOBILE'

function Exigir-Huella($p,$h) { if (-not (Test-Path -LiteralPath $p -PathType Leaf) -or (Huella $p) -ne $h) { throw "Archivo ausente o huella incorrecta: $p" } }
function Desktop-Fijo { Exigir-Huella $Asar $AsarFijo; Exigir-Huella $Unpacked $PyFijo }
function Identidad-Activa {
 foreach($r in $Registros) { $j=Leer-Json $r; if (-not $j -or $j.empresa_id -ne 'mbt' -or $j.exigir_identidad -ne $true) { throw 'Identidad MBT no verificable o no activa en ambas raices' } }
 if ((Huella $Registros[0]) -ne (Huella $Registros[1])) { throw 'Registros de identidad difieren entre raices' }
}
function Huellas-Kit {
 $h=Huellas-Datos
 $archivos=@(
  (Join-Path $LocalAppData 'Atlas\desktop_operacion.json'),
  (Join-Path $LocalAppData 'Atlas\raiz_publicada.json'),
  (Join-Path $LocalAppData 'Atlas\escritor_operativo_id.txt'),
  (Join-Path $LocalAppData 'Atlas\pull_autorizacion.json'),
  (Join-Path $CacheCustodia 'diarios_en_revision.json'),
  (Join-Path $RaizTrabajo 'catalogos_privados\usuarios_mobile.json'),
  (Join-Path $RaizTrabajo 'catalogos_privados\choferes.json'),
  (Join-Path $RaizTrabajo 'catalogos_privados\vehiculos.json'),
  (Join-Path $RaizTrabajo 'catalogos_privados\destinos_maestros.json'),
  (Join-Path (Split-Path $RaizPublicada -Parent) 'Atlas_plataforma\usuarios_plataforma.json'),
  (Join-Path $DesktopDir 'config.json'),
  $Asar, $Unpacked
 )
 foreach($f in $archivos) { $h["config:$f"]=if(Test-Path -LiteralPath $f -PathType Leaf){Huella $f}else{'ausente'} }
 return $h
}
function Confirmar-Recuperacion {
 if ((Git rev-parse "$MotorBueno^{commit}") -ne $MotorBueno) { throw "Motor de recuperacion $MB no disponible" }
 Desktop-Fijo
}
function Recuperar-Compatible($e) {
 Confirmar-Recuperacion
 if ($PruebaFalla -in @('recuperacion','fallar_recuperacion')) { throw 'PRUEBA: falla de recuperacion' }
 # Pareja compatible con identidad activa: la base exacta (Motor cee17d7 + Desktop C4E48B9B, que nunca se toca).
 # El registro de bajas queda como archivo custodiado inerte para cee17d7 (convivencia probada).
 Mover-Motor $MotorBueno $e.rama
 if ((Git rev-parse HEAD) -ne $MotorBueno) { throw 'Motor de recuperacion incorrecto' }
 Desktop-Fijo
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
function Firma-Progreso {
 $partes=@()
 $logs=Join-Path $LocalAppData 'Atlas\logs\pull_ciclos'
 $ultimo=Get-ChildItem -LiteralPath $logs -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
 if ($ultimo) { $partes+="$($ultimo.Name):$($ultimo.Length):$($ultimo.LastWriteTimeUtc.Ticks)" }
 foreach($f in @((Join-Path $CacheCustodia 'alineacion_progreso.json'),(Join-Path $CacheCustodia 'reintentos_cloud.jsonl'))) {
  $i=Get-Item -LiteralPath $f -ErrorAction SilentlyContinue; if ($i) { $partes+="$($i.Name):$($i.Length):$($i.LastWriteTimeUtc.Ticks)" }
 }
 $envios=Get-Item -LiteralPath (Join-Path $RaizTrabajo 'operacion\mobile\envios') -ErrorAction SilentlyContinue
 if ($envios) { $partes+="envios:$($envios.LastWriteTimeUtc.Ticks)" }
 $partes -join '|'
}
function Esperar-Quieto($tareas) {
 $inicio=Get-Date; $firma=Firma-Progreso; $ultimoAvance=Get-Date; $aviso=Get-Date
 while ($true) {
  $corriendo=@($tareas | Where-Object { (Get-ScheduledTask -TaskPath $_.TaskPath -TaskName $_.TaskName).State -eq 'Running' })
  $procesos=@(Procesos-Motor)
  if (-not $corriendo.Count -and -not $procesos.Count) { return }
  $nueva=Firma-Progreso
  if ($nueva -ne $firma) { $firma=$nueva; $ultimoAvance=Get-Date }
  if (((Get-Date)-$aviso).TotalSeconds -ge 60) { $aviso=Get-Date; Anotar "Esperando PULL/Motor ($($corriendo.Count) tarea(s), $($procesos.Count) proceso(s)); ultimo avance hace $([int]((Get-Date)-$ultimoAvance).TotalSeconds) s" }
  if (((Get-Date)-$ultimoAvance).TotalMinutes -ge $MinutosSinProgreso) { throw "PULL sin progreso durante $MinutosSinProgreso min: diagnosticar por el procedimiento operativo (no terminar procesos desde el kit)" }
  if (((Get-Date)-$inicio).TotalMinutes -ge $MinutosMaximos) { throw "PULL sigue avanzando tras $MinutosMaximos min: reintentar mas tarde" }
  Start-Sleep -Seconds 10
 }
}
function Sin-Pendientes {
 foreach($n in 'pendiente.json','publicacion_pendiente.json') { if (Test-Path -LiteralPath (Join-Path $CacheCustodia $n)) { throw "Operacion pendiente de custodia: $n (dejar que el PULL la cierre)" } }
}
function Token-Cloud {
 if (-not $env:ATLAS_CLOUD_MOTOR_TOKEN) { $env:ATLAS_CLOUD_MOTOR_TOKEN=[Environment]::GetEnvironmentVariable('ATLAS_CLOUD_MOTOR_TOKEN','User') }
 if (-not $env:ATLAS_CLOUD_MOTOR_TOKEN) { throw 'Sin ATLAS_CLOUD_MOTOR_TOKEN: no se puede verificar la custodia' }
}
function Python-Json([string[]]$argumentos, [int]$Segundos, [hashtable]$Entorno=@{}) {
 $salida=Join-Path $env:TEMP ('atlas-transporte-nuevo-mobile-' + [guid]::NewGuid().ToString('N'))
 $previos=@{}; foreach($k in $Entorno.Keys) { $previos[$k]=[Environment]::GetEnvironmentVariable($k,'Process'); [Environment]::SetEnvironmentVariable($k,$Entorno[$k],'Process') }
 try {
  $p=Start-Process -FilePath $Python -ArgumentList $argumentos -WorkingDirectory $Motor -NoNewWindow -PassThru -RedirectStandardOutput "$salida.out" -RedirectStandardError "$salida.err"
  $null=$p.Handle  # PS 5.1: sin tomar el handle al iniciar, ExitCode queda vacio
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
function Ultimo-Ciclo-Pull {
 $logs=Join-Path $LocalAppData 'Atlas\logs\pull_ciclos'
 $todos=@(Get-ChildItem -LiteralPath $logs -File -Filter 'pull_*.log' -ErrorAction SilentlyContinue | Sort-Object LastWriteTimeUtc -Descending)
 if (-not $todos.Count) { throw 'Sin registro de ciclos PULL' }
 $ultimo=$todos[0]
 $fin=@(Get-Content -LiteralPath $ultimo.FullName -Encoding UTF8 | Where-Object { $_ -like '### FIN *' })
 if (-not $fin.Count -and -not $Aplicar -and $todos.Count -gt 1) {
  Anotar "Ciclo PULL en curso ($($ultimo.Name)); se evalua el ultimo terminado"
  $ultimo=$todos[1]; $fin=@(Get-Content -LiteralPath $ultimo.FullName -Encoding UTF8 | Where-Object { $_ -like '### FIN *' })
 }
 if (-not $fin.Count) { throw "Ultimo ciclo PULL sin FIN: $($ultimo.Name)" }
 $j=($fin[-1] -replace '^### FIN\s*','') | ConvertFrom-Json
 if ($j.codigo -ne 0) { throw "Ultimo ciclo PULL termino con codigo $($j.codigo): $($ultimo.Name)" }
 Anotar "Ultimo ciclo PULL $($ultimo.Name): FIN codigo 0 ($($j.en))"
}
function Preflight-9145 {
 if ($SinCloud) { Anotar 'PRUEBA: custodia y 9145 no consultados (-SinCloud)'; return }
 Token-Cloud
 Ultimo-Ciclo-Pull
 $entorno=@{ATLAS_DATA_DIR=$RaizPublicada; LOCALAPPDATA=$LocalAppData}
 $r=Python-Json @('-B','-X','utf8','-m','atlas_core.estado_confirmado','--verificar','--raiz-atlas',"`"$RaizTrabajo`"") 600 $entorno
 $j=$r.json
 $abiertos=@($j.diarios_abiertos)
 if ($r.codigo -ne 0 -or -not $j -or (Contar $j.distintos) -ne 0 -or $abiertos.Count -ne 1 -or $abiertos[0] -ne $Diario9145) { throw "Custodia/9145 NO LISTO: codigo $($r.codigo) $($r.texto)" }
 $rev=Leer-Json (Join-Path $CacheCustodia 'diarios_en_revision.json')
 $d=if ($rev) { $rev.$Diario9145 } else { $null }
 if (-not $d -or $d.sha256 -ne $Sha9145 -or $d.permanente -ne $true -or @($rev.PSObject.Properties).Count -ne 1) { throw '9145 no esta exacto y permanente en diarios_en_revision.json' }
 Anotar "Custodia v$($j.version): $($j.archivos) archivos, 0 distintos; abiertos: $($abiertos -join ', '); 9145 exacto, permanente, bloqueos $(@($d.bloqueos | ForEach-Object { $_.codigo }) -join '+')"
 return $j
}
# Compuerta del Motor nuevo: identidad (CLI clasificada SISTEMA responde SIN_SESION), codigo nuevo cargado y custodia
# oficial con 0 distintos usando el Motor nuevo.
function Compuerta-Motor {
 if ((Git rev-parse HEAD) -ne $MotorNuevo) { throw 'Motor nuevo no quedo en HEAD' }
 $entorno=@{ATLAS_DATA_DIR=$RaizPublicada; LOCALAPPDATA=$LocalAppData}
 $q=Python-Json @('-B','-X','utf8','usuarios_atlas.py','quien-soy') 120 $entorno
 $esperado=if ($Sintetico) { $q.codigo -eq 77 } else { $q.codigo -eq 77 -and $q.json -and $q.json.codigo -eq 'SIN_SESION' }
 if (-not $esperado) { throw "Identidad del Motor nuevo no responde como se espera: codigo $($q.codigo) $($q.texto)" }
 Anotar 'Motor nuevo: usuarios_atlas.py quien-soy -> SIN_SESION (puerta e identidad operativas)'
 $marcas=@(@('atlas_core\retencion_reportes.py','LIMITE_POR_TURNO = 5'),
  @('atlas_core\reintento_rutas_pendientes.py','VERSION = 2'),
  @('resolver_envio_mobile.py','def validar_transporte_destino('),
  @('resolver_envio_mobile.py','reasociado_por_esta_correccion = bool(correccion)'),
  @('resolver_envio_mobile.py','"transporte_nuevo": transporte_nuevo,'))
 foreach($m in $marcas) { if ((Get-Content -LiteralPath (Join-Path $Motor $m[0]) -Raw -Encoding UTF8) -notmatch [regex]::Escape($m[1])) { throw "El Motor instalado no contiene $($m[1])" } }
 Anotar 'Motor nuevo: base cee17d7 (retencion de reportes) + transporte nuevo Mobile presentes'
 if ($SinCloud) { Anotar 'PRUEBA: custodia con Motor nuevo no consultada (-SinCloud)'; return }
 Token-Cloud
 for ($i=1; $i -le 2; $i++) {
  $c=Python-Json @('-B','-X','utf8','-m','atlas_core.estado_confirmado','--verificar','--raiz-atlas',"`"$RaizTrabajo`"") 600 $entorno
  if ($c.codigo -eq 0 -and $c.json -and (Contar $c.json.distintos) -eq 0) { Anotar "Motor nuevo: custodia v$($c.json.version) con 0 distintos"; return }
  Anotar "Motor nuevo: custodia intento $i sin confirmar ($($c.codigo)): $($c.texto)"
 }
 throw 'Motor nuevo: custodia no verificada con 0 distintos'
}

# Copia verificada (SHA-256 archivo por archivo) de la raiz publicada reportes/vigentes en el disco de archivo, con el
# PULL ya pausado y quieto: las bajas automaticas posteriores son recuperables desde aqui. Solo lee Drive.
function Respaldar-Reportes {
 $origen=Join-Path $RaizPublicada 'reportes\vigentes'
 $destino=if ($RespaldoReportes) { $RespaldoReportes } elseif ($Sintetico) { throw 'Mundo sintetico: indicar -RespaldoReportes' } else { 'D:\Atlas-archivo\CASA\' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-reportes-vigentes' }
 if (-not (Test-Path -LiteralPath (Split-Path (Split-Path $destino -Parent) -Qualifier))) { throw "Disco de respaldo no disponible: $destino" }
 if (Test-Path -LiteralPath $destino) { throw "El respaldo de reportes ya existe: $destino" }
 if (-not (Test-Path -LiteralPath $origen)) { Anotar 'Sin reportes/vigentes en la raiz publicada: nada que respaldar'; return @{destino=$destino; archivos=0; bytes=0} }
 New-Item -ItemType Directory -Force -Path $destino | Out-Null
 $archivos=@(Get-ChildItem -LiteralPath $origen -Recurse -File -Force)
 $bytes=0; $lineas=@()
 foreach($a in $archivos) {
  $rel=$a.FullName.Substring($origen.Length).TrimStart('\')
  $d=Join-Path $destino $rel
  New-Item -ItemType Directory -Force -Path (Split-Path $d -Parent) | Out-Null
  Copy-Item -LiteralPath $a.FullName -Destination $d -Force
  $h=Huella $a.FullName
  if ((Huella $d) -ne $h) { throw "Respaldo de reportes no coincide: $rel" }
  $bytes+=$a.Length; $lineas+="$h  $rel"
 }
 [IO.File]::WriteAllLines((Join-Path $destino 'MANIFIESTO_SHA256.txt'), [string[]]$lineas)
 Anotar "Respaldo reportes/vigentes: $($archivos.Count) archivos, $bytes bytes, verificados en $destino"
 return @{destino=$destino; archivos=$archivos.Count; bytes=$bytes}
}

# --- Revertir / Recuperar ---------------------------------------------------------------------------------
if ($Operacion -ne 'Actualizar' -and $Aplicar) {
 if ($Confirmo -ne $ConfirmacionRecuperar) { throw 'Confirmacion incorrecta' }
 [void](Cerrar-Desktop)
 $actualmenteActivas=@(Tareas-Atlas | Where-Object {$_.State -ne 'Disabled'})
 foreach($t in $actualmenteActivas) { Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null }
 Esperar-Quieto $actualmenteActivas
}
Identidad-Activa
if (@(Cambios-Versionados).Count) { throw 'Hay cambios versionados ajenos; resolver antes' }
$actual=Git rev-parse HEAD
$rama=Git rev-parse --abbrev-ref HEAD
if ($rama -eq 'HEAD') { $rama='' }
if ($Operacion -ne 'Actualizar') {
 $e=Leer-Json $Estado
 if (-not $e -or $e.motor -ne $Motor -or $e.equipo -ne $Equipo -or $e.estado -eq 'ABORTADA_SIN_CAMBIOS') { throw 'Falta estado de una instalacion de este equipo' }
 if ($actual -notin @($MotorNuevo,$MotorBueno)) { throw 'Motor no corresponde a estado recuperable' }
 Confirmar-Recuperacion
 if (-not $Aplicar) { Anotar "SIMULACION: recuperacion compatible ($MB + C4E48B9B) verificada; sin cambios"; exit 0 }
 try {
  $antes=Huellas-Kit
  Recuperar-Compatible $e
  if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron durante recuperacion' }
  $e.estado='RECUPERADA'; Escribir-Json $Estado $e
  Reanudar-Tareas $e
  Anotar "Recuperacion compatible completa ($MB + C4E48B9B); Desktop permanece cerrado."
 } catch { Mantener-Pausadas $e; $e.estado='RECUPERACION_FALLIDA'; Escribir-Json $Estado $e; Anotar 'RECUPERACION FALLIDA: Desktop cerrado; se intento mantener PULL pausado.'; throw }
 exit 0
}

# --- Actualizar: comprobaciones sin cambios (tambien en simulacion) --------------------------------------
$previo=Leer-Json $Estado
if ($previo -and $previo.estado -ne 'ABORTADA_SIN_CAMBIOS') { throw "Existe estado de instalacion anterior ($($previo.estado)): revisar o recuperar antes de continuar" }
if (@(Desktop-Abierto).Count) { throw 'Atlas Viajes esta abierto: cerrarlo (sin operaciones en curso) y repetir' }
if ($actual -ne $MotorViejo) { throw "Motor no coincide con la base exacta $Equipo $MB" }
Desktop-Fijo
if ((Get-Item -LiteralPath $Exe).VersionInfo.ProductVersion -ne '31.7.7' -and -not $Sintetico) { throw 'Version de Electron no verificada' }
if (Test-Path -LiteralPath (Join-Path (Split-Path $RaizPublicada -Parent) 'Atlas_empresas')) { throw 'Existe Atlas_empresas junto a la raiz publicada: fuera del alcance validado' }
foreach($par in @(@($RamaRemota,$MotorPublicado),@($RamaBueno,$PublicadoBueno))) {
 $remoto=Git ls-remote --heads origin $par[0]
 if (($remoto -split '\s+')[0] -ne $par[1]) { throw "Rama remota $($par[0]) no esta en $($par[1])" }
 [void](Git fetch --quiet origin $par[0])
 if ((Git rev-parse FETCH_HEAD) -ne $par[1]) { throw "Fetch de $($par[0]) no coincide" }
}
if (-not (GitOk merge-base --is-ancestor $MotorNuevo $MotorPublicado)) { throw "$($MotorNuevo.Substring(0,7)) no esta en la rama publicada" }
if (-not (GitOk merge-base --is-ancestor $MotorBueno $PublicadoBueno)) { throw "Recuperacion $MB no esta en la rama remota $RamaBueno" }
if (-not (GitOk merge-base --is-ancestor $MotorViejo $MotorNuevo)) { throw 'Destino no es avance rapido verificado' }
$sinSeguimiento=@((Git status --porcelain --untracked-files=all) -split "`n" | Where-Object { $_ -like '?? *' } | ForEach-Object { $_.Substring(3) })
foreach($c in @($MotorNuevo,$MotorBueno)) {
 $arbol=@((Git ls-tree -r --name-only $c) -split "`n")
 $choques=@($sinSeguimiento | Where-Object { $arbol -contains $_ })
 if ($choques.Count) { throw "Archivos sin seguimiento que $c sobrescribiria: $($choques -join ', ')" }
}
Sin-Pendientes
$tareasInfo=@(Tareas-Atlas | ForEach-Object { "$($_.TaskName)=$($_.State)" }) -join '; '
Anotar "Equipo $Equipo; base $MB + C4E48B9B + 36B58BD4 (Desktop no cambia); remoto $($MotorPublicado.Substring(0,7)) / $($PublicadoBueno.Substring(0,7)) ($RamaBueno); tareas: $tareasInfo"
[void](Preflight-9145)
if (-not $Aplicar) { Anotar 'SIMULACION: precondiciones verificadas; no se modifico nada'; exit 0 }
if ($Confirmo -ne $Confirmacion) { throw 'Confirmacion incorrecta' }

# --- Preparacion (sin tocar el Motor) ----------------------------------------------------------------------
$raizBackup=Join-Path $LocalAppData ('Atlas\respaldo-transporte-nuevo-mobile-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $raizBackup | Out-Null
$respaldoCatalogo=Join-Path $raizBackup 'destinos_maestros.json'
Copy-Item -LiteralPath (Join-Path $RaizTrabajo 'catalogos_privados\destinos_maestros.json') -Destination $respaldoCatalogo
$respaldoOperacion=Join-Path $raizBackup 'operacion'
New-Item -ItemType Directory -Path $respaldoOperacion | Out-Null
$manifiestoOp=@()
foreach($rel in @('operacion\actual\analisis_completo_guias.csv','operacion\actual\decisiones_aplicadas.json','operacion\actual\decisiones_pendientes.json','operacion\actual\acciones_operacionales.json','operacion\actual\estado_operacion.json','operacion\mobile\envios\f43c4caf-9e40-4a4d-822f-48368c4b024e\envio.json','operacion\mobile\envios\7cf1228c-5a1b-4a28-8a3b-677758b6330d\envio.json')) {
 $o=Join-Path $RaizTrabajo $rel
 if (-not (Test-Path -LiteralPath $o -PathType Leaf)) { if ($Sintetico) { continue } else { throw "Falta archivo operacional a respaldar: $rel" } }
 $d=Join-Path $respaldoOperacion $rel; New-Item -ItemType Directory -Force -Path (Split-Path $d -Parent) | Out-Null
 Copy-Item -LiteralPath $o -Destination $d
 if ((Huella $d) -ne (Huella $o)) { throw "Respaldo operacional no coincide: $rel" }
 $manifiestoOp+="$(Huella $d)  $rel"
}
[IO.File]::WriteAllLines((Join-Path $respaldoOperacion 'MANIFIESTO_SHA256.txt'), [string[]]$manifiestoOp)
Anotar "Respaldo operacional (solo lectura de la raiz de trabajo): $($manifiestoOp.Count) archivos verificados en $respaldoOperacion"
$respaldoRama='respaldo/antes-transporte-nuevo-mobile-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
[void](Git branch $respaldoRama $actual)
$tareas=@(Tareas-Atlas | Where-Object {$_.State -ne 'Disabled'})
$e=[ordered]@{equipo=$Equipo; motor=$Motor; rama=$rama; motor_antes=$actual; rama_respaldo=$respaldoRama; estado='PREPARADA'
 respaldo=$raizBackup; asar=$AsarFijo; python=$PyFijo
 tareas=@($tareas | ForEach-Object {@{ruta=$_.TaskPath;nombre=$_.TaskName}}); log=$script:Log}
Escribir-Json $Estado $e
foreach($t in $tareas) { Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null }
Anotar "Tareas pausadas: $(@($tareas | ForEach-Object { $_.TaskName }) -join ', ')"
try {
 Esperar-Quieto $tareas
 if (@(Desktop-Abierto).Count) { throw 'Atlas Viajes se abrio durante la espera' }
 Sin-Pendientes
 Identidad-Activa
 $e.preflight=Preflight-9145
 $e.respaldo_reportes=Respaldar-Reportes
 Escribir-Json $Estado $e
} catch {
 $e.estado='ABORTADA_SIN_CAMBIOS'; $e.motivo="$_"; Escribir-Json $Estado $e
 Reanudar-Tareas $e
 Anotar "ABORTADA SIN CAMBIOS: $_ (tareas restituidas)"
 throw
}

# --- Instalacion: Motor y compuerta del Motor (Desktop no cambia) ----------------------------------------
try {
 $e.estado='EN_CURSO'; Escribir-Json $Estado $e
 $antes=Huellas-Kit
 Mover-Motor $MotorNuevo $rama
 Anotar "Motor en $($MotorNuevo.Substring(0,7))"
 if ($PruebaFalla -in @('despues_motor','fallar_recuperacion')) { throw 'PRUEBA: falla tras Motor' }
 Compuerta-Motor
 if ($PruebaFalla -eq 'compuerta_motor') { throw 'PRUEBA: compuerta del Motor' }
 Desktop-Fijo
 Identidad-Activa
 if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron durante la actualizacion' }
 if ($PruebaFalla -eq 'antes_de_cerrar') { throw 'PRUEBA: falla antes de cerrar la instalacion' }
 $e.estado='INSTALADA'; $e.instalada_en=(Get-Date).ToString('s'); Escribir-Json $Estado $e
 Reanudar-Tareas $e
 Anotar "INSTALADA: Motor $($MotorNuevo.Substring(0,7)) verificado; Desktop C4E48B9B intacto; tareas restituidas; Desktop permanece cerrado."
} catch {
 $errorOriginal=$_
 Anotar "FALLA: $errorOriginal -> recuperacion compatible $MB + C4E48B9B"
 try {
  Recuperar-Compatible $e
  if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron; tareas permanecen pausadas' }
  $e.estado='RECUPERADA'; Escribir-Json $Estado $e
  Reanudar-Tareas $e
  Anotar "Falla: recuperacion compatible completa ($MB + C4E48B9B), Desktop cerrado."
 } catch { Mantener-Pausadas $e; $e.estado='RECUPERACION_FALLIDA'; Escribir-Json $Estado $e; Anotar 'RECUPERACION FALLIDA: Desktop cerrado; se intento mantener PULL pausado.'; throw }
 throw $errorOriginal
}
