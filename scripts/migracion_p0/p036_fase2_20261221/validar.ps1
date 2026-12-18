# Validacion aislada del kit P-036 FASE 2 20261221 (CASA u OFICINA). Derivada de p0_invisibles_20261220 (b747a79).
# Novedad (18/12/2026): el mundo sintetico tiene un acceso directo con el formato del oficial y un
# "Atlas Viajes.exe" compilado que deja constancia de cada arranque. Los arranques se hacen con el Shell
# de Windows (explorer.exe abre el .lnk como un doble clic), no invocando el script directamente.
param(
 [Parameter(Mandatory=$true)][ValidateSet('CASA','OFICINA')][string]$Equipo,
 [Parameter(Mandatory=$true)][string]$Base,
 [Parameter(Mandatory=$true)][string]$Repo,
 [Parameter(Mandatory=$true)][string]$Paquete,
 [Parameter(Mandatory=$true)][string]$PaqueteRecuperacion,
 [string]$Python=(Get-Command python).Source,
 [int]$Puerto=48443
)
$ErrorActionPreference='Stop'
if (-not $Base.StartsWith('C:\Atlas\pruebas\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Base fuera de C:\Atlas\pruebas' }
if (Test-Path $Base) { throw 'Base ya existe' }
if (Get-Process -Name 'Atlas Viajes' -ErrorAction SilentlyContinue) { throw 'Cerrar Atlas Viajes: el actualizador sintetico lo detecta por nombre de proceso' }
New-Item -ItemType Directory -Path $Base | Out-Null
$kit=$PSScriptRoot
$kitTexto=Get-Content -LiteralPath "$kit\actualizar.ps1" -Raw -Encoding UTF8
function Var($n) { $v=[regex]::Match($kitTexto, "(?m)^\`$$n='([^']+)'").Groups[1].Value; if (-not $v) { throw "Variable $n ausente en actualizar.ps1" }; $v }
$realResources=Join-Path $env:LOCALAPPDATA 'Programs\Atlas Viajes\resources'
$asarReal=Join-Path $realResources 'app.asar'; $pyReal=Join-Path $realResources 'app.asar.unpacked\src\consulta_python.py'
$lnkOficial=Join-Path ([Environment]::GetFolderPath('Programs')) 'Atlas Viajes.lnk'
$logReal=Join-Path $env:LOCALAPPDATA 'Atlas\logs\actualizacion_inicio.log'
$H=@{viejo=(Var MotorViejo); nuevo=(Var MotorNuevo); bueno=(Var MotorViejo); publicado=(Var MotorPublicado)
 asarViejo=(Var AsarViejo).ToUpper(); pyViejo=(Var PyViejo).ToUpper(); asarNuevo=(Var AsarNuevo).ToUpper(); asarBueno=(Var AsarBueno).ToUpper(); py=(Var PyNuevo).ToUpper()
 version=(Var Version); rama=(Var RamaRemota); ramaBueno=(Var RamaBueno); zip=(Var ZipHash); zipRec=(Var ZipRecHash)}
$N7=$H.nuevo.Substring(0,7)
$asarAntes=(Get-FileHash $asarReal).Hash; $pyAntes=(Get-FileHash $pyReal).Hash
$lnkAntes=(Get-FileHash $lnkOficial).Hash; $logAntes=(Get-FileHash $logReal).Hash
if ($asarAntes -ne $H.asarViejo -or $pyAntes -ne $H.pyViejo) { throw 'La instalacion real no esta en la base esperada: no se usa como insumo' }
$orig=Join-Path $Base 'origen.git'
git clone --quiet --bare --shared $Repo $orig 2>$null | Out-Null; if ($LASTEXITCODE) { throw 'clone bare' }
git -C $orig update-ref "refs/heads/$($H.rama)" $H.publicado
git -C $orig update-ref "refs/heads/$($H.ramaBueno)" $H.bueno
$taskPath='\AtlasPruebaLanzador\'
$tActiva='PULL sintetico activo'; $tInactiva='PULL sintetico deshabilitado'; $tAvance='PULL sintetico con avance'; $tDetenido='PULL sintetico sin avance'
if (Get-ScheduledTask -TaskPath $taskPath -ErrorAction SilentlyContinue) { throw 'Ya existe tarea en ruta de prueba' }
$world=Join-Path $Base $Equipo; $motor=Join-Path $world 'motor'; $local=Join-Path $world 'local'
# Desktop en la ruta por defecto del lanzador y del actualizador (LOCALAPPDATA\Programs\Atlas Viajes).
$desktop=Join-Path $local 'Programs\Atlas Viajes'; $res=Join-Path $desktop 'resources'; $exe=Join-Path $desktop 'Atlas Viajes.exe'
$marcas=Join-Path $desktop 'arranques_prueba.jsonl'
$trabajo=Join-Path $world 'Unidad\trabajo'; $publicada=Join-Path $world 'Unidad\Atlas'
$logsPull=Join-Path $local 'Atlas\logs\pull_ciclos'; $cache=Join-Path $local 'Atlas\cache\estado_confirmado'
$estado=Join-Path $local 'Atlas\actualizacion_p036_fase2_20261221.json'
$sello=Join-Path $local 'Atlas\actualizacion\version_instalada.json'
$logInicio=Join-Path $local 'Atlas\logs\actualizacion_inicio.log'
New-Item -ItemType Directory -Force "$local\Atlas", "$res\app.asar.unpacked\src", "$trabajo\operacion\actual", "$publicada\operacion\actual", "$trabajo\catalogos_privados", "$publicada\catalogos_privados", $logsPull, $cache | Out-Null
git clone --quiet --shared --no-checkout $orig $motor 2>$null | Out-Null; if ($LASTEXITCODE) { throw 'clone' }
git -C $motor checkout --quiet -B equipo/base-sintetica $H.viejo 2>$null | Out-Null; if ($LASTEXITCODE) { throw 'checkout' }
Set-Content "$trabajo\SOLO_DATOS_SINTETICOS" 'test'
Set-Content "$trabajo\catalogos_privados\destinos_maestros.json" '{}'
New-Item -ItemType Directory "$publicada\reportes\vigentes","$world\respaldo" | Out-Null
Set-Content "$publicada\reportes\vigentes\ejemplo.txt" 'prueba'
$identidad='{"version":1,"empresa_id":"mbt","exigir_identidad":true,"usuarios":[{"usuario":"sintetico.admin","nombre":"Sintetico","rol":"administrador_empresa","activo":true,"password_hash":"pbkdf2_sha256$1$AAAA$AAAA"}]}'
foreach($r in $trabajo,$publicada) { [IO.File]::WriteAllText("$r\catalogos_privados\desktop_usuarios.json",$identidad) }
[IO.File]::WriteAllText("$trabajo\operacion\actual\estado_operacion.json",'{"sintetico":true}')
$configSintetica=@{proyecto=$motor;python=$Python;machine_guid='prueba'} | ConvertTo-Json
Set-Content "$local\Atlas\desktop_operacion.json" $configSintetica -Encoding UTF8
@{raiz_trabajo=$trabajo;raiz_publicada=$publicada} | ConvertTo-Json | Set-Content "$local\Atlas\raiz_publicada.json" -Encoding UTF8
Set-Content "$local\Atlas\escritor_operativo_id.txt" 'pc-prueba'
# Ejecutable de prueba compilado (no Electron): deja constancia del arranque y termina.
$csc=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $csc /nologo /target:winexe "/out:$exe" "$kit\herramientas\ejecutable_prueba.cs" | Out-Host
if ($LASTEXITCODE -or -not (Test-Path $exe)) { throw 'No se pudo compilar el ejecutable de prueba' }
$exeMudo=Join-Path $world 'Atlas Viajes mudo.exe'
& $csc /nologo /target:winexe /define:MUDO "/out:$exeMudo" "$kit\herramientas\ejecutable_prueba.cs" | Out-Host
if ($LASTEXITCODE -or -not (Test-Path $exeMudo)) { throw 'No se pudo compilar el ejecutable mudo' }
# Manifiesto sintetico con los mismos campos que el kit coteja (tamano del ASAR nuevo leido del paquete).
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zipNuevo=[IO.Compression.ZipFile]::OpenRead($Paquete)
try { $bytesAsarNuevo=@($zipNuevo.Entries | Where-Object { ($_.FullName -replace '\\','/') -eq 'resources/app.asar' })[0].Length } finally { $zipNuevo.Dispose() }
if (-not $bytesAsarNuevo) { throw 'El paquete no contiene resources/app.asar' }
$manifiesto=Join-Path $world 'manifiesto.json'
[ordered]@{version=$H.version; commit_motor=$H.nuevo; zip=@{sha256=$H.zip}
 contenido=@([ordered]@{archivo='resources/app.asar'; bytes=$bytesAsarNuevo; sha256=$H.asarNuevo.ToLower()}, [ordered]@{archivo='resources/app.asar.unpacked/src/consulta_python.py'; bytes=(Get-Item $pyReal).Length; sha256=$H.py.ToLower()})
 equipos=@{$Equipo=@{retorno=@{commit_motor=$H.bueno; zip=@{sha256=$H.zipRec}}}}} | ConvertTo-Json -Depth 6 | Set-Content $manifiesto -Encoding UTF8
# Accesos directos sinteticos con el formato del oficial (-Command "& 'iniciar_atlas.ps1'").
$lanzador=Join-Path $motor 'scripts\iniciar_atlas.ps1'
$certDir=Join-Path $world 'cloud'; New-Item -ItemType Directory $certDir | Out-Null
$cert=Join-Path $certDir 'cert.pem'; $clave=Join-Path $certDir 'clave.pem'
function Crear-Lnk($ruta, [string]$entorno) {
 $l=(New-Object -ComObject WScript.Shell).CreateShortcut($ruta)
 $l.TargetPath=Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
 $pre='$env:LOCALAPPDATA=''' + $local + '''; Remove-Item Env:ATLAS_CLOUD_MOTOR_TOKEN,Env:ATLAS_CLOUD_MOBILE_URL,Env:SSL_CERT_FILE -ErrorAction SilentlyContinue; ' + $entorno
 $l.Arguments='-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -Command "' + $pre + "if (Test-Path -LiteralPath '$lanzador') { & '$lanzador' " + '} else { Start-Process -FilePath \"$env:LOCALAPPDATA\Programs\Atlas Viajes\Atlas Viajes.exe\" }"'
 $l.WorkingDirectory=$motor; $l.WindowStyle=1; $l.Save()
 return $ruta
}
$lnk=Crear-Lnk (Join-Path $world 'Atlas Viajes.lnk') ''
$lnkCloud=Crear-Lnk (Join-Path $world 'Atlas Viajes (Cloud falso).lnk') ('$env:ATLAS_CLOUD_MOTOR_TOKEN=''sintetico''; $env:ATLAS_CLOUD_MOBILE_URL=''https://127.0.0.1:' + $Puerto + '''; $env:SSL_CERT_FILE=''' + $cert + '''; ')
$lnkAjeno=Join-Path $world 'Ajeno.lnk'; $a=(New-Object -ComObject WScript.Shell).CreateShortcut($lnkAjeno); $a.TargetPath=$exe; $a.Save()
function Restablecer {
 git -C $motor reset --quiet --keep $H.viejo 2>$null | Out-Null; if ($LASTEXITCODE) { throw 'reset del mundo sintetico' }
 Copy-Item $asarReal "$res\app.asar" -Force; Copy-Item $pyReal "$res\app.asar.unpacked\src\consulta_python.py" -Force
 Remove-Item $estado,$sello -Force -ErrorAction SilentlyContinue
}
Restablecer
$idHash=(Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash
$script:resultados=@()
$comun=@('-NoProfile','-ExecutionPolicy','Bypass','-File',"$kit\actualizar.ps1",'-Equipo',$Equipo,'-LocalAppData',$local,'-DesktopDir',$desktop,'-FiltroTareas','^\\AtlasPruebaLanzador\\','-SinCloud','-AccesoDirecto',$lnk)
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
function Contar-Lineas($f) { @(if (Test-Path -LiteralPath $f) { Get-Content -LiteralPath $f -Encoding UTF8 }).Count }
# Arranque real por el Shell de Windows; resultado: abrio (el ejecutable dejo constancia) o bloqueo (registro de inicio).
function Lanzar($acceso, [int]$Segundos=60) {
 $prevLog=Contar-Lineas $logInicio; $prevM=Contar-Lineas $marcas
 Start-Process -FilePath (Join-Path $env:WINDIR 'explorer.exe') -ArgumentList "`"$acceso`""
 $limite=(Get-Date).AddSeconds($Segundos); $abrio=$false; $bloqueo=$false
 while ((Get-Date) -lt $limite -and -not ($abrio -or $bloqueo)) {
  Start-Sleep -Milliseconds 500
  $lineas=@(if (Test-Path $logInicio) { Get-Content $logInicio -Encoding UTF8 | Select-Object -Skip $prevLog })
  $abrio=(Contar-Lineas $marcas) -gt $prevM
  $bloqueo=@($lineas | Where-Object { $_ -match 'no ejecutada' }).Count -gt 0
 }
 Start-Sleep -Seconds 2   # un bloqueo no debe ir seguido de una apertura tardia
 $script:arranque=@{abrio=((Contar-Lineas $marcas) -gt $prevM); bloqueo=$bloqueo
  lineas=@(if (Test-Path $logInicio) { Get-Content $logInicio -Encoding UTF8 | Select-Object -Skip $prevLog })}
 $script:arranque.lineas | ForEach-Object { Write-Host "   inicio: $_" }
 $act=@($script:arranque.lineas | Where-Object { $_ -match 'Actualizaci.{1,2}n: \{' }) | Select-Object -Last 1
 $script:arranque.json=if ($act) { ($act -replace '^.*?Actualizaci.{1,2}n: ','') | ConvertFrom-Json } else { $null }
}
function Abre { $script:arranque.abrio -and -not $script:arranque.bloqueo }
function Bloquea([string]$motivo) { $script:arranque.bloqueo -and -not $script:arranque.abrio -and ((-not $motivo) -or (($script:arranque.lineas -join "`n") -match $motivo)) }
$accion=New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c exit 0'
Register-ScheduledTask -TaskPath $taskPath -TaskName $tActiva -Action $accion | Out-Null
Register-ScheduledTask -TaskPath $taskPath -TaskName $tInactiva -Action $accion | Out-Null
Disable-ScheduledTask -TaskPath $taskPath -TaskName $tInactiva | Out-Null
$P=@('-Paquete',$Paquete,'-PaqueteRecuperacion',$PaqueteRecuperacion,'-RaizRespaldoReportes',"$world\respaldo",'-ManifiestoDistribucion',$manifiesto)
$A=@('-Aplicar','-Confirmo','ACTUALIZAR-P036-FASE2','-SegundosArranque','60')
$servidor=$null
try {
 Check 'simulacion verifica base, paquetes, manifiesto, acceso directo y sin pendientes' ((Run $P) -eq 0)
 Check 'simulacion no cambia nada' (((Cabeza) -eq $H.viejo) -and ((HA) -eq $H.asarViejo) -and -not (Test-Path $estado) -and -not (Test-Path $sello))
 Check 'sin paquete de recuperacion: se detiene' ((Run @('-Paquete',$Paquete,'-ManifiestoDistribucion',$manifiesto)) -ne 0)
 Check 'paquete equivocado: se detiene' ((Run @('-Paquete',$manifiesto,'-PaqueteRecuperacion',$PaqueteRecuperacion,'-ManifiestoDistribucion',$manifiesto)) -ne 0)
 Check 'sin manifiesto: se detiene' (((Run @('-Paquete',$Paquete,'-PaqueteRecuperacion',$PaqueteRecuperacion)) -ne 0) -and (Salida 'Falta -ManifiestoDistribucion'))
 $otro=Join-Path $world 'manifiesto-otro.json'; (Get-Content $manifiesto -Raw) -replace [regex]::Escape($H.version),'P0-OTRA' | Set-Content $otro -Encoding UTF8
 Check 'manifiesto de otra version: se detiene' (((Run @('-Paquete',$Paquete,'-PaqueteRecuperacion',$PaqueteRecuperacion,'-ManifiestoDistribucion',$otro)) -ne 0) -and (Salida 'Manifiesto no corresponde'))
 Set-Content "$local\Atlas\actualizacion_otro_kit.json" '{"estado":"EN_CURSO"}'
 Check 'otro kit sin cerrar: se detiene' (((Run $P) -ne 0) -and (Salida 'Kit sin cerrar'))
 Remove-Item "$local\Atlas\actualizacion_otro_kit.json"
 $comunAjeno=$comun.Clone(); $comunAjeno[[array]::IndexOf($comunAjeno,$lnk)]=$lnkAjeno
 $prev=$ErrorActionPreference; $ErrorActionPreference='Continue'; $script:ultimaSalida=@(& powershell @comunAjeno @P 2>&1 | ForEach-Object { "$_" }); $rc=$LASTEXITCODE; $ErrorActionPreference=$prev
 Check 'acceso directo que no invoca el lanzador: se detiene' (($rc -ne 0) -and (Salida 'no invoca el lanzador'))
 Set-Content (Join-Path $cache 'pendiente.json') '{}'
 Check 'turno de custodia pendiente: se detiene' (((Run $P) -ne 0) -and (Salida 'pendiente.json'))
 Remove-Item (Join-Path $cache 'pendiente.json')
 Check 'confirmacion incorrecta: se detiene' ((Run ($P + @('-Aplicar','-Confirmo','INCORRECTA','-SegundosArranque','60'))) -ne 0)
 Check 'confirmacion incorrecta: PULL intacto y sin cambios' (((EstadoT $tActiva) -ne 'Disabled') -and ((Cabeza) -eq $H.viejo) -and -not (Test-Path $estado))
 $sinRaiz=@('-Paquete',$Paquete,'-PaqueteRecuperacion',$PaqueteRecuperacion,'-ManifiestoDistribucion',$manifiesto) + $A
 Check 'sin destino de respaldo: bloqueado' (((Run $sinRaiz) -ne 0) -and (Salida 'Falta -RaizRespaldoReportes') -and -not (Test-Path $estado))
 $rc=Run ($sinRaiz + @('-RaizRespaldoReportes',"$publicada\reportes"))
 $e=Get-Content $estado -Raw | ConvertFrom-Json
 Check 'respaldo solapado: aborta sin cambios' (($rc -ne 0) -and (Salida 'Respaldo dentro') -and ($e.estado -eq 'ABORTADA_SIN_CAMBIOS') -and ((Cabeza) -eq $H.viejo) -and ((HA) -eq $H.asarViejo))
 Check 'respaldo fallido: tareas restituidas' (((EstadoT $tActiva) -ne 'Disabled') -and ((EstadoT $tInactiva) -eq 'Disabled'))

 # Espera con avance: un PULL largo que sigue escribiendo su log NO se interpreta como bloqueo.
 $avance=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -Command `"1..20 | ForEach-Object { Add-Content -LiteralPath '$logsPull\pull_prueba_avance.log' -Value `$_; Start-Sleep -Seconds 5 }`""
 Register-ScheduledTask -TaskPath $taskPath -TaskName $tAvance -Action $avance | Out-Null
 Start-ScheduledTask -TaskPath $taskPath -TaskName $tAvance; Start-Sleep -Seconds 3
 Check 'PULL de prueba en ejecucion' ((EstadoT $tAvance) -eq 'Running')
 $t0=Get-Date; $m0=Contar-Lineas $marcas
 $rc=Run ($P + $A + @('-MinutosSinProgreso','1'))
 $espera=((Get-Date)-$t0).TotalSeconds
 Check 'espera mas de 1 min de PULL con avance y luego instala' (($rc -eq 0) -and ($espera -ge 75))
 Check "destino Motor $N7 + asar $($H.asarNuevo.Substring(0,8)) + consulta_python $($H.py.Substring(0,8))" (((Cabeza) -eq $H.nuevo) -and ((HA) -eq $H.asarNuevo) -and ((HP) -eq $H.py))
 $e=Get-Content $estado -Raw | ConvertFrom-Json
 Check 'estado INSTALADA con respaldos de la base y recuperacion' (($e.estado -eq 'INSTALADA') -and ((Get-FileHash $e.asar_original).Hash -eq $H.asarViejo) -and ((Get-FileHash $e.python_original).Hash -eq $H.pyViejo) -and ((Get-FileHash $e.asar_recuperacion).Hash -eq $H.asarBueno))
 $s=Get-Content $sello -Raw | ConvertFrom-Json
 Check 'par sellado: Motor nuevo, ASAR y manifiesto' ($s.par_verificado -and ($s.motor_commit -eq $H.nuevo) -and ($s.desktop_asar_sha256 -eq $H.asarNuevo.ToLower()) -and ($s.version -eq $H.version) -and ($s.certificado_sha256 -eq (Get-FileHash $manifiesto).Hash.ToLower()))
 Check 'el kit abrio Desktop por el acceso directo: Motor nuevo ejecutado, una sola apertura' (($e.arranque.motor -eq $H.nuevo) -and ($e.arranque.estado -eq 'SIN_VERIFICAR') -and ($e.arranque.desktop -ieq $exe) -and ((Contar-Lineas $marcas) -eq $m0 + 1))
 $texto=$script:ultimaSalida -join "`n"
 $iCompuerta=$texto.IndexOf('quien-soy -> SIN_SESION'); $iDesktop=$texto.IndexOf('Desktop en A57709F4'); $iSello=$texto.IndexOf('Par sellado'); $iArranque=$texto.IndexOf('Arranque por el acceso directo')
 $recibo=$e.respaldo_datos
 $copia=Get-Content -LiteralPath $recibo.verificacion -Raw -Encoding UTF8 | ConvertFrom-Json
 Check 'respaldo verificado antes de Motor' (($texto.IndexOf('Respaldo verificado:') -ge 0) -and ($texto.IndexOf("Motor en $N7") -gt $texto.IndexOf('Respaldo verificado:')) -and ((Get-FileHash -LiteralPath $recibo.verificacion).Hash -eq $recibo.sha256))
 Check 'reporte recuperable' ((Get-FileHash (Join-Path $copia.reportes.destino 'ejemplo.txt')).Hash -eq (Get-FileHash "$publicada\reportes\vigentes\ejemplo.txt").Hash)
 Check 'orden: compuerta del Motor, Desktop, sello, arranque por acceso directo' (($iCompuerta -ge 0) -and ($iDesktop -gt $iCompuerta) -and ($iSello -gt $iDesktop) -and ($iArranque -gt $iSello))
 Check 'rama de respaldo creada' ([bool](git -C $motor branch --list 'respaldo/antes-p036-fase2-*'))
 Check 'tareas: activas restituidas, deshabilitada sigue deshabilitada' (((EstadoT $tActiva) -ne 'Disabled') -and ((EstadoT $tAvance) -ne 'Disabled') -and ((EstadoT $tInactiva) -eq 'Disabled'))
 Check 'identidad intacta' ((Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash -eq $idHash)
 Check 'segunda instalacion bloqueada por estado' ((Run ($P + $A)) -ne 0)
 Check 'reversion simulada' ((Run @('-Operacion','Revertir')) -eq 0)
 Check 'reversion con confirmacion incorrecta: se detiene' ((Run @('-Operacion','Revertir','-Aplicar','-Confirmo','INCORRECTA')) -ne 0)
 Check 'reversion aplicada' ((Run @('-Operacion','Revertir','-Aplicar','-Confirmo','RECUPERAR-P036-FASE2')) -eq 0)
 Check "reversion = base $Equipo + $($H.asarBueno.Substring(0,8)) y sin sello del par nuevo" (((Cabeza) -eq $H.bueno) -and ((HA) -eq $H.asarBueno) -and ((HP) -eq $H.py) -and -not (Test-Path $sello))
 Check 'reversion conserva identidad y tareas' (((Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash -eq $idHash) -and ((EstadoT $tActiva) -ne 'Disabled') -and ((EstadoT $tInactiva) -eq 'Disabled'))
 Unregister-ScheduledTask -TaskPath $taskPath -TaskName $tAvance -Confirm:$false

 # Sin avance: un PULL detenido aborta sin cambios y restituye las tareas.
 Restablecer
 $detenido=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -Command "Start-Sleep -Seconds 240"'
 Register-ScheduledTask -TaskPath $taskPath -TaskName $tDetenido -Action $detenido | Out-Null
 Start-ScheduledTask -TaskPath $taskPath -TaskName $tDetenido; Start-Sleep -Seconds 3
 $rc=Run ($P + $A + @('-MinutosSinProgreso','1'))
 $e=Get-Content $estado -Raw | ConvertFrom-Json
 Check 'PULL sin avance: aborta sin cambios' (($rc -ne 0) -and ($e.estado -eq 'ABORTADA_SIN_CAMBIOS') -and ((Cabeza) -eq $H.viejo) -and ((HA) -eq $H.asarViejo) -and (Salida 'sin progreso'))
 Check 'PULL sin avance: tareas restituidas' (((EstadoT $tActiva) -ne 'Disabled') -and ((EstadoT $tDetenido) -ne 'Disabled') -and ((EstadoT $tInactiva) -eq 'Disabled'))
 Stop-ScheduledTask -TaskPath $taskPath -TaskName $tDetenido; Unregister-ScheduledTask -TaskPath $taskPath -TaskName $tDetenido -Confirm:$false
 Check 'tras abortar sin cambios se puede instalar' ((Run ($P + $A)) -eq 0)

 foreach($falla in @('despues_motor','compuerta_motor','despues_asar','despues_sello','fallar_recuperacion')) {
  Restablecer
  $rc=Run ($P + $A + @('-PruebaFalla',$falla))
  Check "falla ${falla}: termina con error" ($rc -ne 0)
  if ($falla -in @('despues_motor','compuerta_motor')) { Check "falla ${falla}: Desktop nunca se instalo" (-not (Salida 'Desktop en A57709F4')) }
  $e=Get-Content $estado -Raw | ConvertFrom-Json
  if ($falla -eq 'fallar_recuperacion') {
   Check 'recuperacion fallida queda registrada' ($e.estado -eq 'RECUPERACION_FALLIDA')
   Check 'recuperacion fallida mantiene PULL pausado' ((EstadoT $tActiva) -eq 'Disabled')
   Lanzar $lnk
   Check 'recuperacion fallida: el acceso directo NO abre Desktop' (Bloquea 'sin cerrar')
   Check 'reintento de recuperacion' ((Run @('-Operacion','Recuperar','-Aplicar','-Confirmo','RECUPERAR-P036-FASE2')) -eq 0)
  } else { Check "falla ${falla}: estado RECUPERADA" ($e.estado -eq 'RECUPERADA') }
  Check "falla ${falla}: queda la base $Equipo, sin sello del par nuevo" (((Cabeza) -eq $H.bueno) -and ((HA) -eq $H.asarBueno) -and ((HP) -eq $H.py) -and -not (Test-Path $sello))
  Check "falla ${falla}: identidad intacta y PULL restituido" (((Get-FileHash "$trabajo\catalogos_privados\desktop_usuarios.json").Hash -eq $idHash) -and ((EstadoT $tActiva) -ne 'Disabled'))
 }

 # La prueba de arranque es parte de la instalacion: si Desktop termina al arrancar sin abrir, se recupera la base.
 Restablecer
 Move-Item $exe "$exe.apartado"; Copy-Item $exeMudo $exe
 $rc=Run ($P + @('-Aplicar','-Confirmo','ACTUALIZAR-P036-FASE2','-SegundosArranque','20'))
 Remove-Item $exe; Move-Item "$exe.apartado" $exe
 $e=Get-Content $estado -Raw | ConvertFrom-Json
 Check 'Desktop no abre en la prueba de arranque: la instalacion falla y recupera la base sin sello' (($rc -ne 0) -and (Salida 'Prueba de arranque') -and ($e.estado -eq 'RECUPERADA') -and ((Cabeza) -eq $H.bueno) -and ((HA) -eq $H.asarBueno) -and -not (Test-Path $sello) -and ((EstadoT $tActiva) -ne 'Disabled'))

 # --- Arranques por el acceso directo sobre la version instalada y sellada ---------------------------------
 Restablecer
 Check 'instalacion limpia para los arranques' ((Run ($P + $A)) -eq 0)
 Lanzar $lnk
 Check 'acceso directo: abre Desktop con el Motor instalado' ((Abre) -and ($script:arranque.json.motor_antes -eq $H.nuevo) -and ($script:arranque.json.estado -eq 'SIN_VERIFICAR'))
 foreach($caso in @(@('EN_CURSO','instalacion incompleta'),@('PREPARADA','instalacion preparada sin terminar'),@('RECUPERACION_FALLIDA','recuperacion fallida'))) {
  Set-Content "$local\Atlas\actualizacion_prueba_kit.json" ('{"estado":"' + $caso[0] + '"}')
  Lanzar $lnk
  Check "acceso directo: kit con $($caso[1]) ($($caso[0])) NO abre" (Bloquea $caso[0])
 }
 Set-Content "$local\Atlas\actualizacion_prueba_kit.json" '{ilegible'
 Lanzar $lnk
 Check 'acceso directo: estado de kit ilegible NO abre' (Bloquea 'ilegible')
 Remove-Item "$local\Atlas\actualizacion_prueba_kit.json"
 Set-Content "$local\Atlas\actualizacion\actualizacion_en_curso.json" 'x'
 Lanzar $lnk
 Check 'acceso directo: transaccion del actualizador con diario ilegible (recuperacion imposible) NO abre' (Bloquea 'diario ilegible')
 Remove-Item "$local\Atlas\actualizacion\actualizacion_en_curso.json"
 $asarInstalado=Join-Path $world 'app.asar.instalado'; Copy-Item "$res\app.asar" $asarInstalado -Force
 if ((Get-FileHash $asarInstalado).Hash -ne $H.asarNuevo) { throw 'El mundo no tiene el ASAR nuevo antes del ensayo de retroceso' }
 Copy-Item $asarReal "$res\app.asar" -Force
 Lanzar $lnk
 Check 'acceso directo: retroceso local de Desktop (ASAR de la base) NO abre' (Bloquea 'divergente')
 Copy-Item $asarInstalado "$res\app.asar" -Force
 git -C $motor reset --quiet --keep $H.bueno 2>$null | Out-Null
 Lanzar $lnk
 Check 'acceso directo: retroceso local del Motor NO abre' ((Bloquea 'ARRANQUE_BLOQUEADO'))
 git -C $motor reset --quiet --keep $H.nuevo 2>$null | Out-Null
 $configRota=$configSintetica -replace [regex]::Escape(($Python -replace '\\','\\')),'C:\\no\\existe\\python.exe'
 Set-Content "$local\Atlas\desktop_operacion.json" $configRota -Encoding UTF8
 Lanzar $lnk
 Check 'acceso directo: actualizador no disponible NO abre' (Bloquea '')
 Set-Content "$local\Atlas\desktop_operacion.json" $configSintetica -Encoding UTF8
 # Cloud HTTPS falso (127.0.0.1, certificado propio): sin descriptor y con el descriptor certificado ANTERIOR.
 $openssl=Join-Path (Split-Path (Split-Path (Get-Command git).Source -Parent) -Parent) 'usr\bin\openssl.exe'
 $prevEA=$ErrorActionPreference; $ErrorActionPreference='Continue'
 & $openssl req -x509 -newkey rsa:2048 -nodes -keyout $clave -out $cert -days 2 -subj '/CN=127.0.0.1' -addext 'subjectAltName=IP:127.0.0.1' -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,digitalSignature,keyCertSign' 2>&1 | Out-Null
 $ErrorActionPreference=$prevEA
 if (-not (Test-Path $cert)) { throw 'No se pudo crear el certificado del Cloud falso' }
 $objetos=Join-Path $world 'cloud\objetos'; New-Item -ItemType Directory $objetos | Out-Null
 $servidor=Start-Process -FilePath $Python -ArgumentList @('-I',"`"$kit\herramientas\cloud_falso.py`"",'servir',$Puerto,"`"$cert`"","`"$clave`"","`"$objetos`"") -WindowStyle Hidden -PassThru
 Start-Sleep -Seconds 3
 Lanzar $lnkCloud
 Check 'Cloud sin descriptor: SIN_VERSION_PUBLICADA y abre (como CASA)' ((Abre) -and ($script:arranque.json.estado -eq 'SIN_VERSION_PUBLICADA') -and ($script:arranque.json.motor_antes -eq $H.nuevo))
 $previo=@{version='P0-20261220-A106831'; rama=$H.ramaBueno; commit=$H.bueno; fecha='2026-12-20'; drive='1Bsbbbxke5i8ujLIvxsOJvwQL86FcS2at'; sha='28ee8f855b6dd98cd40c960954b7eb7f0d9fe9a75237b06909f072365310f500'}
 & $Python -I "$kit\herramientas\cloud_falso.py" descriptor $objetos $previo.version $previo.rama $previo.commit $previo.fecha $previo.drive $previo.sha | Out-Host
 $selloAntes=(Get-FileHash $sello).Hash
 Lanzar $lnkCloud
 # El certificado de P0-20261220-A106831 no esta en la historia de 8d378d7 (vive en el commit de certificacion
 # posterior), asi que sin aprobacion local el descriptor anterior se rechaza ya en la compuerta de certificado.
 Check 'Cloud con descriptor anterior sin aprobacion local: NO_APLICADA y abre el par vigente sin cambios' ((Abre) -and ($script:arranque.json.estado -eq 'NO_APLICADA') -and ($script:arranque.json.detalle -match 'aprobaci.n local de certificados') -and ((Cabeza) -eq $H.nuevo) -and ((HA) -eq $H.asarNuevo) -and ((Get-FileHash $sello).Hash -eq $selloAntes))
 # Con el certificado anterior aprobado localmente (refs/atlas/certificados, el ancla oficial) el descriptor pasa
 # la compuerta de certificado y lo detiene el control de retroceso (merge-base).
 $manPrevio=Join-Path $kit 'herramientas\manifiesto_P0-20261220-A106831.json'
 if ((Get-FileHash $manPrevio).Hash.ToLower() -ne $previo.sha) { throw 'Manifiesto anterior del kit con huella incorrecta' }
 $blobPrevio=(git -C $motor hash-object -w --no-filters $manPrevio).Trim()
 git -C $motor update-ref "refs/atlas/certificados/$($previo.sha)" $blobPrevio
 if ($LASTEXITCODE -ne 0) { throw 'No se pudo anclar el certificado anterior en el mundo de prueba' }
 Lanzar $lnkCloud
 Check 'Cloud con descriptor anterior aprobado: NO_APLICADA (retroceso rechazado) y abre el par vigente sin cambios' ((Abre) -and ($script:arranque.json.estado -eq 'NO_APLICADA') -and ($script:arranque.json.detalle -match 'merge-base') -and ((Cabeza) -eq $H.nuevo) -and ((HA) -eq $H.asarNuevo) -and ((Get-FileHash $sello).Hash -eq $selloAntes))
 Lanzar $lnk
 Check 'acceso directo: vuelve a abrir tras los ensayos' ((Abre) -and ($script:arranque.json.motor_antes -eq $H.nuevo))
 Check 'instalacion real intacta (asar, consulta_python, acceso directo oficial y su registro de inicio)' (((Get-FileHash $asarReal).Hash -eq $asarAntes) -and ((Get-FileHash $pyReal).Hash -eq $pyAntes) -and ((Get-FileHash $lnkOficial).Hash -eq $lnkAntes) -and ((Get-FileHash $logReal).Hash -eq $logAntes))
} finally {
 if ($servidor) { Stop-Process -Id $servidor.Id -Force -ErrorAction SilentlyContinue }
 foreach($n in $tActiva,$tInactiva,$tAvance,$tDetenido) { Stop-ScheduledTask -TaskPath $taskPath -TaskName $n -ErrorAction SilentlyContinue; Unregister-ScheduledTask -TaskPath $taskPath -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue }
 $script:resultados | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $Base 'resultado.json') -Encoding UTF8
}
Write-Host "TODO OK: $(@($script:resultados).Count) comprobaciones. Resultado: $(Join-Path $Base 'resultado.json')"
