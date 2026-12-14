# Validacion aislada del kit transporte nuevo Mobile (14/12/2026, SOLO CASA, SOLO MOTOR): validar.ps1 del kit retencion
# de reportes con base CASA cee17d7 + C4E48B9B y destino fix/p0-transporte-nuevo-mobile + C4E48B9B (Desktop no cambia), mas el respaldo
# verificado de reportes/vigentes de la raiz publicada. Mundo SOLO_DATOS_SINTETICOS: repositorio clonado del Motor real,
# asar C4E48B9B y consulta_python 36B58BD4 copiados de la instalacion real (solo lectura), tareas en
# \AtlasPruebaTransporteNuevoMobile\ que se eliminan al final.
param(
 [Parameter(Mandatory=$true)][ValidateSet('CASA')][string]$Equipo,
 [Parameter(Mandatory=$true)][string]$Base,
 [Parameter(Mandatory=$true)][string]$Repo,
 [string]$Python=(Get-Command python).Source
)
$ErrorActionPreference='Stop'
if (-not $Base.StartsWith('C:\Atlas\pruebas\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Base fuera de C:\Atlas\pruebas' }
if (Test-Path $Base) { throw 'Base ya existe' }
New-Item -ItemType Directory -Path $Base | Out-Null
$kit=$PSScriptRoot
$realResources=Join-Path $env:LOCALAPPDATA 'Programs\Atlas Viajes\resources'
$asarReal=Join-Path $realResources 'app.asar'; $pyReal=Join-Path $realResources 'app.asar.unpacked\src\consulta_python.py'
$viejo='cee17d7369ff55fde26439ac7c3ac763c8fad9cc'
$H=@{viejo=$viejo; nuevo='2df493c7aa88e437f23d61ebfa7c362790a3bef4'; bueno=$viejo; publicado='2df493c7aa88e437f23d61ebfa7c362790a3bef4'
 asar='C4E48B9B0113CBCE735503A838EF83FBB656DE8A3450EDAEFB21560B12C932FA'; py='36B58BD4A5BFF4B2EE9C19C4C0DDB4CAE65F502B0648382CF782FC409CD90A75'}
$asarAntes=(Get-FileHash $asarReal).Hash; $pyAntes=(Get-FileHash $pyReal).Hash
if ($asarAntes -ne $H.asar -or $pyAntes -ne $H.py) { throw 'La instalacion real no esta en la base esperada: no se usa como insumo' }
$orig=Join-Path $Base 'origen.git'
git clone --quiet --bare --shared $Repo $orig 2>$null | Out-Null; if ($LASTEXITCODE) { throw 'clone bare' }
git -C $orig update-ref refs/heads/fix/p0-transporte-nuevo-mobile-20261214 $H.publicado
git -C $orig update-ref refs/heads/integracion/retencion-reportes-20261214 $H.bueno
$taskPath='\AtlasPruebaTransporteNuevoMobile\'
$tActiva='PULL sintetico activo'; $tInactiva='PULL sintetico deshabilitado'; $tAvance='PULL sintetico con avance'; $tDetenido='PULL sintetico sin avance'
if (Get-ScheduledTask -TaskPath $taskPath -ErrorAction SilentlyContinue) { throw 'Ya existe tarea en ruta de prueba' }
$world=Join-Path $Base $Equipo; $motor=Join-Path $world 'motor'; $local=Join-Path $world 'local'; $desktop=Join-Path $world 'desktop'; $res=Join-Path $desktop 'resources'
$trabajo=Join-Path $world 'Unidad\trabajo'; $publicada=Join-Path $world 'Unidad\Atlas'
$logsPull=Join-Path $local 'Atlas\logs\pull_ciclos'; $cache=Join-Path $local 'Atlas\cache\estado_confirmado'
$estado=Join-Path $local 'Atlas\actualizacion_transporte_nuevo_mobile_20261214.json'
New-Item -ItemType Directory -Force "$local\Atlas", "$res\app.asar.unpacked\src", "$trabajo\operacion\actual", "$publicada\operacion\actual", "$trabajo\catalogos_privados", "$publicada\catalogos_privados", $logsPull, $cache | Out-Null
git clone --quiet --shared --no-checkout $orig $motor 2>$null | Out-Null; if ($LASTEXITCODE) { throw 'clone' }
git -C $motor checkout --quiet -B equipo/base-sintetica $H.viejo 2>$null | Out-Null; if ($LASTEXITCODE) { throw 'checkout' }
Set-Content "$trabajo\SOLO_DATOS_SINTETICOS" 'test'
$identidad='{"version":1,"empresa_id":"mbt","exigir_identidad":true,"usuarios":[{"usuario":"sintetico.admin","nombre":"Sintetico","rol":"administrador_empresa","activo":true,"password_hash":"pbkdf2_sha256$1$AAAA$AAAA"}]}'
foreach($r in $trabajo,$publicada) { [IO.File]::WriteAllText("$r\catalogos_privados\desktop_usuarios.json",$identidad) }
[IO.File]::WriteAllText("$trabajo\catalogos_privados\destinos_maestros.json",'{"destinos":[]}')
[IO.File]::WriteAllText("$trabajo\operacion\actual\estado_operacion.json",'{"sintetico":true}')
foreach($n in 'r1','r2') { New-Item -ItemType Directory -Force "$publicada\reportes\vigentes\$n" | Out-Null; [IO.File]::WriteAllText("$publicada\reportes\vigentes\$n\viajes.csv","sintetico $n") }
$respaldos=Join-Path $Base 'respaldos'
$script:nRespaldo=0
@{proyecto=$motor;python=$Python;machine_guid='prueba'} | ConvertTo-Json | Set-Content "$local\Atlas\desktop_operacion.json" -Encoding UTF8
@{raiz_trabajo=$trabajo;raiz_publicada=$publicada} | ConvertTo-Json | Set-Content "$local\Atlas\raiz_publicada.json" -Encoding UTF8
Set-Content "$local\Atlas\escritor_operativo_id.txt" 'pc-prueba'
Set-Content "$desktop\Atlas Viajes.exe" 'sintetico'
function Restablecer {
 git -C $motor reset --quiet --keep $H.viejo 2>$null | Out-Null; if ($LASTEXITCODE) { throw 'reset del mundo sintetico' }
 Copy-Item $asarReal "$res\app.asar" -Force; Copy-Item $pyReal "$res\app.asar.unpacked\src\consulta_python.py" -Force
 Remove-Item $estado -Force -ErrorAction SilentlyContinue
}
Restablecer
$idHash=(Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash
$script:resultados=@()
$comun=@('-NoProfile','-ExecutionPolicy','Bypass','-File',"$kit\actualizar.ps1",'-Equipo',$Equipo,'-LocalAppData',$local,'-DesktopDir',$desktop,'-FiltroTareas','^\\AtlasPruebaTransporteNuevoMobile\\','-SinCloud')
function Run([string[]]$extra) {
 $prev=$ErrorActionPreference; $ErrorActionPreference='Continue'
 $script:nRespaldo++; $r=@('-RespaldoReportes',(Join-Path $respaldos "r$($script:nRespaldo)"))
 $script:ultimaSalida=@(& powershell @comun @extra @r 2>&1 | ForEach-Object { "$_" }); $rc=$LASTEXITCODE
 $ErrorActionPreference=$prev; $script:ultimaSalida | Out-Host; return $rc
}
function Check($nombre,$ok) { $script:resultados+=[ordered]@{caso=$nombre;ok=[bool]$ok}; if (-not $ok) { throw "FALLA $nombre" }; Write-Host "OK $nombre" }
function Cabeza { git -C $motor rev-parse HEAD }
function HA { (Get-FileHash "$res\app.asar").Hash }
function HP { (Get-FileHash "$res\app.asar.unpacked\src\consulta_python.py").Hash }
function DesktopIgual { ((HA) -eq $H.asar) -and ((HP) -eq $H.py) }
function EstadoT($n) { (Get-ScheduledTask -TaskPath $taskPath -TaskName $n).State }
function Salida($texto) { ($script:ultimaSalida -join "`n") -match [regex]::Escape($texto) }
$accion=New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c exit 0'
Register-ScheduledTask -TaskPath $taskPath -TaskName $tActiva -Action $accion | Out-Null
Register-ScheduledTask -TaskPath $taskPath -TaskName $tInactiva -Action $accion | Out-Null
Disable-ScheduledTask -TaskPath $taskPath -TaskName $tInactiva | Out-Null
$OK=@('-Aplicar','-Confirmo','ACTUALIZAR-TRANSPORTE-NUEVO-MOBILE')
try {
 Check 'simulacion verifica base, Desktop fijo, remoto y sin pendientes' ((Run @()) -eq 0)
 Check 'simulacion no cambia nada' (((Cabeza) -eq $H.viejo) -and (DesktopIgual) -and -not (Test-Path $estado))
 Copy-Item "$res\app.asar" "$Base\asar.bak" -Force; Add-Content "$res\app.asar" 'x'
 Check 'asar distinto de C4E48B9B: se detiene' (((Run @()) -ne 0) -and (Salida 'huella incorrecta'))
 Copy-Item "$Base\asar.bak" "$res\app.asar" -Force
 Set-Content (Join-Path $cache 'pendiente.json') '{}'
 Check 'turno de custodia pendiente: se detiene' (((Run @()) -ne 0) -and (Salida 'pendiente.json'))
 Remove-Item (Join-Path $cache 'pendiente.json')
 Check 'confirmacion incorrecta: se detiene' ((Run @('-Aplicar','-Confirmo','INCORRECTA')) -ne 0)
 Check 'confirmacion incorrecta: PULL intacto y sin cambios' (((EstadoT $tActiva) -ne 'Disabled') -and ((Cabeza) -eq $H.viejo) -and -not (Test-Path $estado))

 # Espera con avance: un PULL largo que sigue escribiendo su log NO se interpreta como bloqueo.
 $avance=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -Command `"1..20 | ForEach-Object { Add-Content -LiteralPath '$logsPull\pull_prueba_avance.log' -Value `$_; Start-Sleep -Seconds 5 }`""
 Register-ScheduledTask -TaskPath $taskPath -TaskName $tAvance -Action $avance | Out-Null
 Start-ScheduledTask -TaskPath $taskPath -TaskName $tAvance; Start-Sleep -Seconds 3
 Check 'PULL de prueba en ejecucion' ((EstadoT $tAvance) -eq 'Running')
 $t0=Get-Date
 $rc=Run ($OK + @('-MinutosSinProgreso','1'))
 $espera=((Get-Date)-$t0).TotalSeconds
 Check 'espera mas de 1 min de PULL con avance y luego instala' (($rc -eq 0) -and ($espera -ge 75))
 Check 'destino Motor cee17d7 con Desktop C4E48B9B + 36B58BD4 intacto' (((Cabeza) -eq $H.nuevo) -and (DesktopIgual))
 $e=Get-Content $estado -Raw | ConvertFrom-Json
 Check 'estado INSTALADA con respaldo del catalogo de destinos' (($e.estado -eq 'INSTALADA') -and (Test-Path (Join-Path $e.respaldo 'destinos_maestros.json')))
 $rr=$e.respaldo_reportes.destino
 Check 'respaldo de reportes/vigentes verificado (2 archivos + manifiesto SHA-256)' (($e.respaldo_reportes.archivos -eq 2) -and ((Get-Content (Join-Path $rr 'r2\viajes.csv') -Raw).Trim() -eq 'sintetico r2') -and (@(Get-Content (Join-Path $rr 'MANIFIESTO_SHA256.txt')).Count -eq 2))
 Check 'raiz publicada intacta tras respaldo' (@(Get-ChildItem "$publicada\reportes\vigentes" -Recurse -File).Count -eq 2)
 Check 'compuerta del Motor nuevo (identidad + marcas de codigo)' ((Salida 'quien-soy -> SIN_SESION') -and (Salida 'transporte nuevo Mobile presentes') -and (Salida 'Respaldo operacional'))
 Check 'rama de respaldo creada' ([bool](git -C $motor branch --list 'respaldo/antes-transporte-nuevo-mobile-*'))
 Check 'tareas: activas restituidas, deshabilitada sigue deshabilitada' (((EstadoT $tActiva) -ne 'Disabled') -and ((EstadoT $tAvance) -ne 'Disabled') -and ((EstadoT $tInactiva) -eq 'Disabled'))
 Check 'identidad intacta' ((Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash -eq $idHash)
 Check 'segunda instalacion bloqueada por estado' ((Run $OK) -ne 0)
 Check 'reversion simulada' ((Run @('-Operacion','Revertir')) -eq 0)
 Check 'reversion simulada no cambia nada' (((Cabeza) -eq $H.nuevo) -and (DesktopIgual))
 Check 'reversion con confirmacion incorrecta: se detiene' ((Run @('-Operacion','Revertir','-Aplicar','-Confirmo','INCORRECTA')) -ne 0)
 Check 'reversion aplicada' ((Run @('-Operacion','Revertir','-Aplicar','-Confirmo','RECUPERAR-TRANSPORTE-NUEVO-MOBILE')) -eq 0)
 Check "reversion = base $Equipo cee17d7 + C4E48B9B" (((Cabeza) -eq $H.bueno) -and (DesktopIgual))
 Check 'reversion conserva identidad y tareas' (((Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash -eq $idHash) -and ((EstadoT $tActiva) -ne 'Disabled') -and ((EstadoT $tInactiva) -eq 'Disabled'))
 Unregister-ScheduledTask -TaskPath $taskPath -TaskName $tAvance -Confirm:$false

 # Sin avance: un PULL detenido aborta sin cambios y restituye las tareas.
 Restablecer
 $detenido=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -Command "Start-Sleep -Seconds 240"'
 Register-ScheduledTask -TaskPath $taskPath -TaskName $tDetenido -Action $detenido | Out-Null
 Start-ScheduledTask -TaskPath $taskPath -TaskName $tDetenido; Start-Sleep -Seconds 3
 $rc=Run ($OK + @('-MinutosSinProgreso','1'))
 $e=Get-Content $estado -Raw | ConvertFrom-Json
 Check 'PULL sin avance: aborta sin cambios' (($rc -ne 0) -and ($e.estado -eq 'ABORTADA_SIN_CAMBIOS') -and ((Cabeza) -eq $H.viejo) -and (DesktopIgual) -and (Salida 'sin progreso'))
 Check 'PULL sin avance: tareas restituidas' (((EstadoT $tActiva) -ne 'Disabled') -and ((EstadoT $tDetenido) -ne 'Disabled') -and ((EstadoT $tInactiva) -eq 'Disabled'))
 Stop-ScheduledTask -TaskPath $taskPath -TaskName $tDetenido; Unregister-ScheduledTask -TaskPath $taskPath -TaskName $tDetenido -Confirm:$false
 Check 'tras abortar sin cambios se puede instalar' ((Run $OK) -eq 0)

 foreach($falla in @('despues_motor','compuerta_motor','antes_de_cerrar','fallar_recuperacion')) {
  Restablecer
  $rc=Run ($OK + @('-PruebaFalla',$falla))
  Check "falla ${falla}: termina con error" ($rc -ne 0)
  $e=Get-Content $estado -Raw | ConvertFrom-Json
  if ($falla -eq 'fallar_recuperacion') {
   Check 'recuperacion fallida queda registrada' ($e.estado -eq 'RECUPERACION_FALLIDA')
   Check 'recuperacion fallida mantiene PULL pausado' ((EstadoT $tActiva) -eq 'Disabled')
   Check 'reintento de recuperacion' ((Run @('-Operacion','Recuperar','-Aplicar','-Confirmo','RECUPERAR-TRANSPORTE-NUEVO-MOBILE')) -eq 0)
  } else { Check "falla ${falla}: estado RECUPERADA" ($e.estado -eq 'RECUPERADA') }
  Check "falla ${falla}: queda base $Equipo cee17d7 + C4E48B9B + 36B58BD4" (((Cabeza) -eq $H.bueno) -and (DesktopIgual))
  Check "falla ${falla}: identidad intacta y PULL restituido" (((Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash -eq $idHash) -and ((EstadoT $tActiva) -ne 'Disabled'))
 }
 Check 'instalacion real intacta (asar y consulta_python)' (((Get-FileHash $asarReal).Hash -eq $asarAntes) -and ((Get-FileHash $pyReal).Hash -eq $pyAntes))
} finally {
 foreach($n in $tActiva,$tInactiva,$tAvance,$tDetenido) { Stop-ScheduledTask -TaskPath $taskPath -TaskName $n -ErrorAction SilentlyContinue; Unregister-ScheduledTask -TaskPath $taskPath -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue }
 $script:resultados | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $Base 'resultado.json') -Encoding UTF8
}
Write-Host "TODO OK: $(@($script:resultados).Count) comprobaciones. Resultado: $(Join-Path $Base 'resultado.json')"
