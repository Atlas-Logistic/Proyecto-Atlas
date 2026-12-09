param([Parameter(Mandatory=$true)][string]$Base)
$ErrorActionPreference='Stop'
if (-not $Base.StartsWith('C:\Atlas\pruebas\kit-comercial-20261209\', [StringComparison]::OrdinalIgnoreCase)) {throw 'Base fuera de pruebas'}
if (Test-Path $Base) {throw 'Base ya existe'}
New-Item -ItemType Directory -Path $Base | Out-Null
$kit=$PSScriptRoot
$source='C:\Atlas\pruebas\kit-comercial-20261209\motor'
$orig=Join-Path $Base 'origen.git'
git clone --quiet --bare --shared $source $orig 2>$null | Out-Null
if ($LASTEXITCODE) {throw 'clone bare'}
git -C $orig update-ref refs/heads/integracion/motor-comercial-20261207 c23d52c4a77c9567bc96ddeff2e69841404a81e5
$py=(Get-Command python).Source
$pkg='C:\Atlas\pruebas\kit-comercial-20261209\desktop-a2e7daf-b10bec00.zip'
$realResources=Join-Path $env:LOCALAPPDATA 'Programs\Atlas Viajes\resources'
$testResults=@()
$taskPath='\AtlasPruebaComercial\'
$taskActive='PULL sintetico activo'
$taskDisabled='PULL sintetico deshabilitado'
if (Get-ScheduledTask -TaskPath $taskPath -ErrorAction SilentlyContinue) { throw 'Ya existe tarea en ruta de prueba' }
$action=New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c exit 0'
Register-ScheduledTask -TaskPath $taskPath -TaskName $taskActive -Action $action | Out-Null
Register-ScheduledTask -TaskPath $taskPath -TaskName $taskDisabled -Action $action | Out-Null
Disable-ScheduledTask -TaskPath $taskPath -TaskName $taskDisabled | Out-Null
try {
foreach($pc in @('CASA','OFICINA')) {
 $world=Join-Path $Base $pc; $motor=Join-Path $world 'motor'; $local=Join-Path $world 'local'; $desktop=Join-Path $world 'desktop'; $res=Join-Path $desktop 'resources'; $trabajo=Join-Path $world 'trabajo'; $publicada=Join-Path $world 'publicada'
 New-Item -ItemType Directory -Force "$local\Atlas", "$res\app.asar.unpacked\src", "$trabajo\operacion\actual", "$publicada\operacion\actual", "$trabajo\catalogos_privados", "$publicada\catalogos_privados" | Out-Null
 git clone --quiet --shared --no-checkout $orig $motor 2>$null | Out-Null
 if ($LASTEXITCODE) {throw 'clone'}
 $head=if($pc -eq 'CASA'){'bf8012c'}else{'230b6af'}
 git -C $motor checkout --quiet -b "prueba/$pc" $head 2>$null | Out-Null
 if ($LASTEXITCODE) {throw 'checkout'}
 Set-Content "$trabajo\SOLO_DATOS_SINTETICOS" 'test'
 $identity='{"empresa_id":"mbt","exigir_identidad":true,"usuarios":[{"usuario":"sintetico"}]}'
 [IO.File]::WriteAllText("$trabajo\catalogos_privados\desktop_usuarios.json",$identity)
 [IO.File]::WriteAllText("$publicada\catalogos_privados\desktop_usuarios.json",$identity)
 [IO.File]::WriteAllText("$trabajo\operacion\actual\estado_operacion.json",'{"sintetico":true}')
 @{proyecto=$motor;python=$py;machine_guid='prueba'} | ConvertTo-Json | Set-Content "$local\Atlas\desktop_operacion.json" -Encoding UTF8
 @{raiz_trabajo=$trabajo;raiz_publicada=$publicada} | ConvertTo-Json | Set-Content "$local\Atlas\raiz_publicada.json" -Encoding UTF8
 Set-Content "$local\Atlas\escritor_operativo_id.txt" 'pc-prueba'
 Set-Content "$desktop\Atlas Viajes.exe" 'sintetico'
 $asar=if($pc -eq 'CASA'){'app.asar'}else{'app.asar.antes-casa-consolidada-20261203'}
 Copy-Item "$realResources\$asar" "$res\app.asar"
 Copy-Item "$realResources\app.asar.unpacked\src\consulta_python.py" "$res\app.asar.unpacked\src\consulta_python.py"
 $origHash=(Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash
 $params=@('-NoProfile','-ExecutionPolicy','Bypass','-File',"$kit\actualizar.ps1",'-Equipo',$pc,'-LocalAppData',$local,'-DesktopDir',$desktop,'-FiltroTareas','^\\AtlasPruebaComercial\\')
 function Run([string[]]$extra) { $prev=$ErrorActionPreference; $ErrorActionPreference="Continue"; & powershell @params @extra 2>&1 | Out-Host; $rc=$LASTEXITCODE; $ErrorActionPreference=$prev; return $rc }
 function Check($name,$ok) { $script:testResults+=@{caso="$pc $name";ok=[bool]$ok}; if(-not $ok){throw "FALLA $pc $name"}; Write-Host "OK $pc $name" }
 Check 'simulacion' ((Run @('-Paquete',$pkg)) -eq 0)
 Check 'actualizacion' ((Run @('-Paquete',$pkg,'-Aplicar','-Confirmo','ACTUALIZAR-COMERCIAL')) -eq 0)
 Check 'destino' (((git -C $motor rev-parse HEAD) -eq 'c23d52c4a77c9567bc96ddeff2e69841404a81e5') -and ((Get-FileHash "$res\app.asar").Hash -eq 'B10BEC00227643E8FB4190FCCE614DC6E4413EDB5ECAD44AFFD8D451FEF81571'))
 Check 'confirmacion incorrecta rechazada' ((Run @('-Operacion','Revertir','-Aplicar','-Confirmo','INCORRECTA')) -ne 0)
 Check 'confirmacion incorrecta conserva PULL' ((Get-ScheduledTask -TaskPath $taskPath -TaskName $taskActive).State -ne 'Disabled')
 Check 'reversion' ((Run @('-Operacion','Revertir','-Aplicar','-Confirmo','RECUPERAR-COMERCIAL')) -eq 0)
 Check 'version compatible' (((git -C $motor rev-parse HEAD) -eq 'bf8012c490d2dafe0c54e251935b7bf6c2529a72') -and ((Get-FileHash "$res\app.asar").Hash -eq 'A47EE184CFAD6296CF13FC759E2C0824797F2D0BE6B2B34FA88E7B57434B0EF1'))
 Check 'identidad intacta' ((Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash -eq $origHash)
 Check 'estados de tareas originales' (((Get-ScheduledTask -TaskPath $taskPath -TaskName $taskActive).State -ne 'Disabled') -and ((Get-ScheduledTask -TaskPath $taskPath -TaskName $taskDisabled).State -eq 'Disabled'))
 # Restablecer sólo el mundo de pruebas a su base conocida, para cada falla inyectada.
 foreach($falla in @('despues_motor','despues_asar','fallar_recuperacion')) {
  git -C $motor reset --keep $head 2>$null | Out-Null
  if ($LASTEXITCODE) {throw 'reset de mundo sintetico'}
  Copy-Item "$realResources\$asar" "$res\app.asar" -Force
  Copy-Item "$realResources\app.asar.unpacked\src\consulta_python.py" "$res\app.asar.unpacked\src\consulta_python.py" -Force
  Remove-Item "$local\Atlas\actualizacion_comercial_20261209.json" -Force
  $rc=Run @('-Paquete',$pkg,'-Aplicar','-Confirmo','ACTUALIZAR-COMERCIAL','-PruebaFalla',$falla)
  Check "inyectar $falla" ($rc -ne 0)
  $state=Get-Content "$local\Atlas\actualizacion_comercial_20261209.json" -Raw | ConvertFrom-Json
  if ($falla -eq 'fallar_recuperacion') {
   Check 'recuperacion fallida queda bloqueada' ($state.estado -eq 'RECUPERACION_FALLIDA')
   Check 'PULL queda pausado si recuperacion falla' ((Get-ScheduledTask -TaskPath $taskPath -TaskName $taskActive).State -eq 'Disabled')
   Check 'reintentar recuperacion' ((Run @('-Operacion','Recuperar','-Aplicar','-Confirmo','RECUPERAR-COMERCIAL')) -eq 0)
  }
  Check "falla $falla deja version compatible" (((git -C $motor rev-parse HEAD) -eq 'bf8012c490d2dafe0c54e251935b7bf6c2529a72') -and ((Get-FileHash "$res\app.asar").Hash -eq 'A47EE184CFAD6296CF13FC759E2C0824797F2D0BE6B2B34FA88E7B57434B0EF1') -and ((Get-FileHash "$res\app.asar.unpacked\src\consulta_python.py").Hash -eq '43F37C7353287AECE508FE2597FE9591EF4414EAEF20AB73FE44B3677DE1F83B'))
  Check "falla $falla conserva identidad" ((Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash -eq $origHash)
 }
}
} finally {
 Unregister-ScheduledTask -TaskPath $taskPath -TaskName $taskActive -Confirm:$false -ErrorAction SilentlyContinue
 Unregister-ScheduledTask -TaskPath $taskPath -TaskName $taskDisabled -Confirm:$false -ErrorAction SilentlyContinue
}
$testResults | ConvertTo-Json -Depth 5 | Set-Content "$Base\resultado.json" -Encoding UTF8
