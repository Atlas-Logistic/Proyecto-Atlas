# Validacion aislada del kit OFICINA consolidada (mismo enfoque que comercial_acumulada\validar.ps1).
# Mundo SOLO_DATOS_SINTETICOS: repositorio clonado del Motor real, asar 04AB6DD7 y consulta_python CDD4F0F8
# copiados de la instalacion (solo lectura), tareas en \AtlasPruebaOficinaConsolidada\ que se eliminan al final.
param(
 [Parameter(Mandatory=$true)][string]$Base,
 [Parameter(Mandatory=$true)][string]$Repo,
 [Parameter(Mandatory=$true)][string]$Paquete,
 [Parameter(Mandatory=$true)][string]$PaqueteRecuperacion,
 [string]$Python=(Get-Command python).Source
)
$ErrorActionPreference='Stop'
if (-not $Base.StartsWith('C:\Atlas\pruebas\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Base fuera de C:\Atlas\pruebas' }
if (Test-Path $Base) { throw 'Base ya existe' }
New-Item -ItemType Directory -Path $Base | Out-Null
$kit=$PSScriptRoot
$realResources=Join-Path $env:LOCALAPPDATA 'Programs\Atlas Viajes\resources'
$asarReal=Join-Path $realResources 'app.asar'; $pyReal=Join-Path $realResources 'app.asar.unpacked\src\consulta_python.py'
$H=@{viejo='230b6af181cb13ea113140e4f3d70078763c0c5c'; nuevo='5e5bef1f659bbf931422c3aff906a0d27568a2db'; bueno='f6384306a88c6f46a2c6e2d861c9238fc212be99'; publicado='6ab267e68f0d70084632bc6b2ac4e5b179c8b31d'
 asarViejo='04AB6DD77645D2D853D9E3546D51BEF39C767E57D8A66D95E380F081AABCCF61'; pyViejo='CDD4F0F8DE5DB6B2EA8F7E565CE7A01BBF4FE793EB7A11BF5DB8779517ADC7C9'
 asarNuevo='2A74D1FB555D9648DDADE442DD701ACD6FA76F9ADF6C956806690268AFF4852E'; asarBueno='2E7E35FB90A753E40309B77F79DBF5C8C7E4D63BB1040541F37E07D6E756F76C'; py='36B58BD4A5BFF4B2EE9C19C4C0DDB4CAE65F502B0648382CF782FC409CD90A75'}
$asarAntes=(Get-FileHash $asarReal).Hash; $pyAntes=(Get-FileHash $pyReal).Hash
if ($asarAntes -ne $H.asarViejo -or $pyAntes -ne $H.pyViejo) { throw 'La instalacion real no esta en la base esperada: no se usa como insumo' }
$orig=Join-Path $Base 'origen.git'
git clone --quiet --bare --shared $Repo $orig 2>$null | Out-Null; if ($LASTEXITCODE) { throw 'clone bare' }
git -C $orig update-ref refs/heads/integracion/consolidacion-motor-desktop-20261210 $H.publicado
git -C $orig update-ref refs/heads/integracion/desasignacion-20261209 $H.bueno
$taskPath='\AtlasPruebaOficinaConsolidada\'
$tActiva='PULL sintetico activo'; $tInactiva='PULL sintetico deshabilitado'; $tAvance='PULL sintetico con avance'; $tDetenido='PULL sintetico sin avance'
if (Get-ScheduledTask -TaskPath $taskPath -ErrorAction SilentlyContinue) { throw 'Ya existe tarea en ruta de prueba' }
$world=Join-Path $Base 'OFICINA'; $motor=Join-Path $world 'motor'; $local=Join-Path $world 'local'; $desktop=Join-Path $world 'desktop'; $res=Join-Path $desktop 'resources'
$trabajo=Join-Path $world 'Unidad\trabajo'; $publicada=Join-Path $world 'Unidad\Atlas'
$logsPull=Join-Path $local 'Atlas\logs\pull_ciclos'; $cache=Join-Path $local 'Atlas\cache\estado_confirmado'
$estado=Join-Path $local 'Atlas\actualizacion_oficina_consolidada_20261210.json'
New-Item -ItemType Directory -Force "$local\Atlas", "$res\app.asar.unpacked\src", "$trabajo\operacion\actual", "$publicada\operacion\actual", "$trabajo\catalogos_privados", "$publicada\catalogos_privados", $logsPull, $cache | Out-Null
git clone --quiet --shared --no-checkout $orig $motor 2>$null | Out-Null; if ($LASTEXITCODE) { throw 'clone' }
git -C $motor checkout --quiet -b deploy/estable-oficina-20261125 $H.viejo 2>$null | Out-Null; if ($LASTEXITCODE) { throw 'checkout' }
Set-Content "$trabajo\SOLO_DATOS_SINTETICOS" 'test'
$identidad='{"version":1,"empresa_id":"mbt","exigir_identidad":true,"usuarios":[{"usuario":"sintetico.admin","nombre":"Sintetico","rol":"administrador_empresa","activo":true,"password_hash":"pbkdf2_sha256$1$AAAA$AAAA"}]}'
foreach($r in $trabajo,$publicada) { [IO.File]::WriteAllText("$r\catalogos_privados\desktop_usuarios.json",$identidad) }
[IO.File]::WriteAllText("$trabajo\operacion\actual\estado_operacion.json",'{"sintetico":true}')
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
$comun=@('-NoProfile','-ExecutionPolicy','Bypass','-File',"$kit\actualizar.ps1",'-LocalAppData',$local,'-DesktopDir',$desktop,'-FiltroTareas','^\\AtlasPruebaOficinaConsolidada\\','-SinCloud')
function Run([string[]]$extra) {
 $prev=$ErrorActionPreference; $ErrorActionPreference='Continue'
 $script:ultimaSalida=@(& powershell @comun @extra 2>&1 | ForEach-Object { "$_" }); $rc=$LASTEXITCODE
 $ErrorActionPreference=$prev; $script:ultimaSalida | Out-Host; return $rc
}
function Check($nombre,$ok) { $script:resultados+=[ordered]@{caso=$nombre;ok=[bool]$ok}; if (-not $ok) { throw "FALLA $nombre" }; Write-Host "OK $nombre" }
function Cabeza { git -C $motor rev-parse HEAD }
function HA { (Get-FileHash "$res\app.asar").Hash }
function HP { (Get-FileHash "$res\app.asar.unpacked\src\consulta_python.py").Hash }
function EstadoT($n) { (Get-ScheduledTask -TaskPath $taskPath -TaskName $n).State }
function Salida($texto) { ($script:ultimaSalida -join "`n") -match [regex]::Escape($texto) }
$accion=New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c exit 0'
Register-ScheduledTask -TaskPath $taskPath -TaskName $tActiva -Action $accion | Out-Null
Register-ScheduledTask -TaskPath $taskPath -TaskName $tInactiva -Action $accion | Out-Null
Disable-ScheduledTask -TaskPath $taskPath -TaskName $tInactiva | Out-Null
$P=@('-Paquete',$Paquete,'-PaqueteRecuperacion',$PaqueteRecuperacion)
try {
 Check 'simulacion verifica base, paquetes, remoto y sin pendientes' ((Run $P) -eq 0)
 Check 'simulacion no cambia nada' (((Cabeza) -eq $H.viejo) -and ((HA) -eq $H.asarViejo) -and -not (Test-Path $estado))
 Check 'sin paquete de recuperacion: se detiene' ((Run @('-Paquete',$Paquete)) -ne 0)
 Check 'paquete equivocado: se detiene' ((Run @('-Paquete',$PaqueteRecuperacion,'-PaqueteRecuperacion',$PaqueteRecuperacion)) -ne 0)
 Set-Content (Join-Path $cache 'pendiente.json') '{}'
 Check 'turno de custodia pendiente: se detiene' (((Run $P) -ne 0) -and (Salida 'pendiente.json'))
 Remove-Item (Join-Path $cache 'pendiente.json')
 Check 'confirmacion incorrecta: se detiene' ((Run ($P + @('-Aplicar','-Confirmo','INCORRECTA'))) -ne 0)
 Check 'confirmacion incorrecta: PULL intacto y sin cambios' (((EstadoT $tActiva) -ne 'Disabled') -and ((Cabeza) -eq $H.viejo) -and -not (Test-Path $estado))

 # Espera con avance: un PULL largo que sigue escribiendo su log NO se interpreta como bloqueo.
 $avance=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -Command `"1..20 | ForEach-Object { Add-Content -LiteralPath '$logsPull\pull_prueba_avance.log' -Value `$_; Start-Sleep -Seconds 5 }`""
 Register-ScheduledTask -TaskPath $taskPath -TaskName $tAvance -Action $avance | Out-Null
 Start-ScheduledTask -TaskPath $taskPath -TaskName $tAvance; Start-Sleep -Seconds 3
 Check 'PULL de prueba en ejecucion' ((EstadoT $tAvance) -eq 'Running')
 $t0=Get-Date
 $rc=Run ($P + @('-Aplicar','-Confirmo','ACTUALIZAR-OFICINA-CONSOLIDADA','-MinutosSinProgreso','1'))
 $espera=((Get-Date)-$t0).TotalSeconds
 Check 'espera mas de 1 min de PULL con avance y luego instala' (($rc -eq 0) -and ($espera -ge 75))
 Check 'destino Motor 5e5bef1 + asar 2A74D1FB + consulta_python 36B58BD4' (((Cabeza) -eq $H.nuevo) -and ((HA) -eq $H.asarNuevo) -and ((HP) -eq $H.py))
 $e=Get-Content $estado -Raw | ConvertFrom-Json
 Check 'estado INSTALADA con respaldos 04AB6DD7/CDD4F0F8 y recuperacion 2E7E35FB' (($e.estado -eq 'INSTALADA') -and ((Get-FileHash $e.asar_original).Hash -eq $H.asarViejo) -and ((Get-FileHash $e.python_original).Hash -eq $H.pyViejo) -and ((Get-FileHash $e.asar_recuperacion).Hash -eq $H.asarBueno))
 $texto=$script:ultimaSalida -join "`n"
 $iCompuerta=$texto.IndexOf('quien-soy -> SIN_SESION'); $iDesktop=$texto.IndexOf('Desktop en 2A74D1FB')
 Check 'Motor verificado (identidad real del Motor nuevo) antes de sustituir Desktop' (($iCompuerta -ge 0) -and ($iDesktop -gt $iCompuerta))
 Check 'rama de respaldo creada' ([bool](git -C $motor branch --list 'respaldo/antes-oficina-consolidada-*'))
 Check 'tareas: activas restituidas, deshabilitada sigue deshabilitada' (((EstadoT $tActiva) -ne 'Disabled') -and ((EstadoT $tAvance) -ne 'Disabled') -and ((EstadoT $tInactiva) -eq 'Disabled'))
 Check 'identidad intacta' ((Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash -eq $idHash)
 Check 'segunda instalacion bloqueada por estado' ((Run ($P + @('-Aplicar','-Confirmo','ACTUALIZAR-OFICINA-CONSOLIDADA'))) -ne 0)
 Check 'reversion simulada' ((Run @('-Operacion','Revertir')) -eq 0)
 Check 'reversion con confirmacion incorrecta: se detiene' ((Run @('-Operacion','Revertir','-Aplicar','-Confirmo','INCORRECTA')) -ne 0)
 Check 'reversion aplicada' ((Run @('-Operacion','Revertir','-Aplicar','-Confirmo','RECUPERAR-OFICINA-CONSOLIDADA')) -eq 0)
 Check 'reversion = f638430 + 2E7E35FB (nunca 230b6af)' (((Cabeza) -eq $H.bueno) -and ((HA) -eq $H.asarBueno) -and ((HP) -eq $H.py))
 Check 'reversion conserva identidad y tareas' (((Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash -eq $idHash) -and ((EstadoT $tActiva) -ne 'Disabled') -and ((EstadoT $tInactiva) -eq 'Disabled'))
 Unregister-ScheduledTask -TaskPath $taskPath -TaskName $tAvance -Confirm:$false

 # Sin avance: un PULL detenido aborta sin cambios y restituye las tareas.
 Restablecer
 $detenido=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -Command "Start-Sleep -Seconds 240"'
 Register-ScheduledTask -TaskPath $taskPath -TaskName $tDetenido -Action $detenido | Out-Null
 Start-ScheduledTask -TaskPath $taskPath -TaskName $tDetenido; Start-Sleep -Seconds 3
 $rc=Run ($P + @('-Aplicar','-Confirmo','ACTUALIZAR-OFICINA-CONSOLIDADA','-MinutosSinProgreso','1'))
 $e=Get-Content $estado -Raw | ConvertFrom-Json
 Check 'PULL sin avance: aborta sin cambios' (($rc -ne 0) -and ($e.estado -eq 'ABORTADA_SIN_CAMBIOS') -and ((Cabeza) -eq $H.viejo) -and ((HA) -eq $H.asarViejo) -and (Salida 'sin progreso'))
 Check 'PULL sin avance: tareas restituidas' (((EstadoT $tActiva) -ne 'Disabled') -and ((EstadoT $tDetenido) -ne 'Disabled') -and ((EstadoT $tInactiva) -eq 'Disabled'))
 Stop-ScheduledTask -TaskPath $taskPath -TaskName $tDetenido; Unregister-ScheduledTask -TaskPath $taskPath -TaskName $tDetenido -Confirm:$false
 Check 'tras abortar sin cambios se puede instalar' ((Run ($P + @('-Aplicar','-Confirmo','ACTUALIZAR-OFICINA-CONSOLIDADA'))) -eq 0)

 foreach($falla in @('despues_motor','compuerta_motor','despues_asar','fallar_recuperacion')) {
  Restablecer
  $rc=Run ($P + @('-Aplicar','-Confirmo','ACTUALIZAR-OFICINA-CONSOLIDADA','-PruebaFalla',$falla))
  Check "falla ${falla}: termina con error" ($rc -ne 0)
  if ($falla -in @('despues_motor','compuerta_motor')) { Check "falla ${falla}: Desktop 2A74D1FB nunca se instalo" (-not (Salida 'Desktop en 2A74D1FB')) }
  $e=Get-Content $estado -Raw | ConvertFrom-Json
  if ($falla -eq 'fallar_recuperacion') {
   Check 'recuperacion fallida queda registrada' ($e.estado -eq 'RECUPERACION_FALLIDA')
   Check 'recuperacion fallida mantiene PULL pausado' ((EstadoT $tActiva) -eq 'Disabled')
   Check 'reintento de recuperacion' ((Run @('-Operacion','Recuperar','-Aplicar','-Confirmo','RECUPERAR-OFICINA-CONSOLIDADA')) -eq 0)
  } else { Check "falla ${falla}: estado RECUPERADA" ($e.estado -eq 'RECUPERADA') }
  Check "falla ${falla}: queda f638430 + 2E7E35FB + 36B58BD4" (((Cabeza) -eq $H.bueno) -and ((HA) -eq $H.asarBueno) -and ((HP) -eq $H.py))
  Check "falla ${falla}: identidad intacta y PULL restituido" (((Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash -eq $idHash) -and ((EstadoT $tActiva) -ne 'Disabled'))
 }
 Check 'instalacion real intacta (asar y consulta_python)' (((Get-FileHash $asarReal).Hash -eq $asarAntes) -and ((Get-FileHash $pyReal).Hash -eq $pyAntes))
} finally {
 foreach($n in $tActiva,$tInactiva,$tAvance,$tDetenido) { Stop-ScheduledTask -TaskPath $taskPath -TaskName $n -ErrorAction SilentlyContinue; Unregister-ScheduledTask -TaskPath $taskPath -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue }
 $script:resultados | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $Base 'resultado.json') -Encoding UTF8
}
Write-Host "TODO OK: $(@($script:resultados).Count) comprobaciones. Resultado: $(Join-Path $Base 'resultado.json')"
