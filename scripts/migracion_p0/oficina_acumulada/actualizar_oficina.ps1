# Actualizacion ACUMULADA de OFICINA (ya migrada al P0 el 02/12: Motor 230b6af + app.asar 04AB6DD7) hasta lo instalado
# en CASA el 04/12: Motor bf8012c (consolidada 2207cb5, RUT dcb6dbd, P1 ficha 1aacffa e identidad MBT INACTIVA) y
# app.asar A47EE184 (Desktop 73ecef4). No migra, no crea usuarios, no activa la identidad ni el protocolo 3, no toca
# el diario 9145 ni datos operacionales.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File actualizar_oficina.ps1                       (SIMULACION)
#   powershell -NoProfile -ExecutionPolicy Bypass -File actualizar_oficina.ps1 -Aplicar -Confirmo ACTUALIZAR-OFICINA-MBT-IDENTIDAD
#
# Orden: precondiciones -> candidato A47EE184 reconstruido y verificado -> [Aplicar] estado y rama local de respaldo
# -> Desktop cerrado -> tareas PULL quietas y pausadas -> sin procesos del Motor -> huellas de datos -> Motor avance
# rapido a bf8012c (notas locales de COORDINACION.md conservadas) -> imports -> respaldo y cambio de app.asar ->
# huellas iguales -> tareas reactivadas -> Desktop abierto y verificado por CDP (solo lectura) -> asistente,
# custodia y primer ciclo PULL. Ante una falla antes de reactivar: Motor y app.asar anteriores restaurados.
# Revertir despues: revertir_oficina.ps1 -Confirmo REVERTIR-OFICINA-MBT-IDENTIDAD [-SoloDesktop]
param(
    [switch]$Aplicar,
    [string]$Confirmo = '',
    [string]$LocalAppData = $env:LOCALAPPDATA,
    [string]$DesktopDir = '',
    [string]$EscritorEsperado = '',       # p.ej. pc-13570755-...: si se indica, se exige
    [switch]$AceptarExeDistinto,          # el exe de Atlas Viajes no es 31.7.7 como en CASA (pedir revision antes)
    [switch]$SinTareas,                   # pruebas: no tocar tareas programadas
    [string]$FiltroTareas = '',           # pruebas: solo tareas cuyo TaskPath+TaskName coincide
    [switch]$SinVerificarDesktop,
    [switch]$SinEsperarPull,
    [int]$PuertoVerificacion = 9555,
    [ValidateSet('', 'imports', 'desktop', 'datos')][string]$PruebaFalla = ''   # solo con datos sinteticos
)
if (-not $DesktopDir) { $DesktopDir = Join-Path $LocalAppData 'Programs\Atlas Viajes' }
. (Join-Path $PSScriptRoot 'comun_oficina.ps1')
Iniciar-Registro 'actualizacion-oficina-mbt-identidad'
Cargar-Equipo
if ($PruebaFalla -and -not $Sintetico) { throw '-PruebaFalla solo se admite con datos sinteticos (SOLO_DATOS_SINTETICOS).' }
Anotar "Actualizacion acumulada OFICINA -> Motor $(Corto $MotorDestino) + app.asar $(Corto $AsarDestino). Modo: $(if ($Aplicar) {'APLICAR'} else {'SIMULACION'})"
Anotar "Equipo: escritor=$Escritor machine_guid=$($Config.machine_guid) Motor=$Motor Python=$Python"
Anotar "Raices: trabajo=$RaizTrabajo publicada=$RaizPublicada$(if ($Sintetico) {' (DATOS SINTETICOS)'})"

# ---------------------------------------------------------------- precondiciones (solo lectura)
if ($EsCasa) { throw 'Este equipo es CASA: ya tiene esta version instalada. El kit es solo para OFICINA.' }
if ($EscritorEsperado -and $Escritor -ne $EscritorEsperado) { throw "Escritor $Escritor distinto del esperado $EscritorEsperado" }
$head = Git rev-parse HEAD
$rama = Git rev-parse --abbrev-ref HEAD
if ($rama -eq 'HEAD') { $rama = '' }
$motorListo = ($head -eq $MotorDestino)
if (-not $motorListo) {
    if (-not (GitOk merge-base --is-ancestor $MotorBase $head)) { throw "Motor en ${head}: no contiene la base verificada de OFICINA $MotorBase. Pedir revision." }
    if (-not (GitOk merge-base --is-ancestor $head $MotorDestino)) { throw "Motor en ${head}: no es antecesor de $MotorDestino (avance rapido imposible). Pedir revision." }
}
[void](Git fetch --quiet origin $RamaDestino)
if ((Git rev-parse FETCH_HEAD) -ne $MotorDestino) { throw "origin/$RamaDestino no es $MotorDestino" }
$ajenos = @(Cambios-Versionados)
if ($ajenos.Count) { throw "Motor con cambios sin commit en archivos versionados: $($ajenos -join '; '). Resolver antes." }
Anotar "Motor: $head$(if ($rama) {" (rama $rama)"} else {' (sin rama)'}) -> $MotorDestino $(if ($motorListo) {'[YA ACTUALIZADO]'} else {'[avance rapido]'}); origin/$RamaDestino verificado"

if (-not (Test-Path -LiteralPath $Asar)) { throw "No existe $Asar" }
$asarAntes = Huella $Asar
$desktopListo = ($asarAntes -eq $AsarDestino)
$version = (Get-Item -LiteralPath $Exe).VersionInfo.ProductVersion
if ($version -ne $Manifiesto.exe_casa.version -and -not $AceptarExeDistinto) {
    throw "Atlas Viajes.exe version $version (CASA: $($Manifiesto.exe_casa.version)). El app.asar de CASA se valido con 31.7.7: pedir revision (o -AceptarExeDistinto)."
}
Anotar "Desktop: exe $version; app.asar $(Corto $asarAntes)$(if ($desktopListo) {' [YA ACTUALIZADO]'})"
$candidato = ''
if (-not $desktopListo) {
    $trabajo = Join-Path $env:TEMP ('atlas-oficina-acumulada-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    New-Item -ItemType Directory -Path $trabajo | Out-Null
    $copia = Join-Path $trabajo 'app-instalado.asar'
    $candidato = Join-Path $trabajo 'app.asar'
    Copy-Item -LiteralPath $Asar -Destination $copia
    $previa = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $r = & $Python -I -B -X utf8 (Join-Path $Kit 'reconstruir_asar.py') --entrada $copia --salida $candidato --comprobar-desempaquetados (Join-Path $Resources 'app.asar.unpacked') 2>&1 | ForEach-Object { "$_" }
    $codigo = $LASTEXITCODE; $ErrorActionPreference = $previa
    Remove-Item -LiteralPath $copia -ErrorAction SilentlyContinue
    if ($codigo -ne 0) { throw "No se pudo reconstruir A47EE184 desde este app.asar: $($r -join ' ')" }
    if ((Huella $candidato) -ne $AsarDestino) { throw 'Candidato con SHA-256 distinto del de CASA' }
    Anotar "Candidato reconstruido y verificado: $(Corto $AsarDestino) ($(($r | Select-Object -Last 1)))"
}
$exigencia = Estado-Exigencia
if ($exigencia -like 'ACTIVA*') { throw "La identidad ya esta ACTIVA ($exigencia): no se actualiza sobre una activacion." }
Anotar "Identidad: $exigencia"
$tareas = @(Tareas-Atlas)
Anotar "Tareas: $(if ($tareas.Count) { ($tareas | ForEach-Object { "$($_.TaskPath)$($_.TaskName)=$($_.State)" }) -join '; ' } else { 'ninguna' })"
Anotar "Desktop abierto: $(@(Desktop-Abierto).Count) proceso(s); procesos del Motor: $(@(Procesos-Motor).Count)"
$pendiente = Join-Path $LocalAppData 'Atlas\cache\estado_confirmado\pendiente.json'
if (Test-Path -LiteralPath $pendiente) { Anotar "AVISO: hay un turno local sin confirmar ($pendiente); el Motor lo completa en su siguiente alineacion. No se toca." }
if ($motorListo -and $desktopListo) { Anotar 'OFICINA ya tiene Motor y Desktop de destino: nada que hacer.'; exit 0 }
if (-not $Aplicar) { Anotar 'SIMULACION terminada: nada modificado. Repetir con -Aplicar -Confirmo ACTUALIZAR-OFICINA-MBT-IDENTIDAD.'; exit 0 }
if ($Confirmo -ne 'ACTUALIZAR-OFICINA-MBT-IDENTIDAD') { throw 'Frase de confirmacion incorrecta' }

# ---------------------------------------------------------------- aplicar
$fecha = Get-Date -Format 'yyyyMMdd-HHmmss'
$ramaRespaldo = "respaldo/antes-oficina-mbt-identidad-$fecha"
[void](Git branch $ramaRespaldo $head)
$respaldoAsar = Join-Path $Resources "app.asar.antes-mbt-identidad-$fecha"
$estado = [ordered]@{
    fecha = $fecha; estado = 'EN_CURSO'; motor = $Motor; python = $Python; rama = $rama; motor_antes = $head; motor_destino = $MotorDestino
    rama_respaldo_local = $ramaRespaldo; asar = $Asar; asar_antes = $asarAntes; asar_destino = $AsarDestino
    asar_respaldo = $(if ($desktopListo) { '' } else { $respaldoAsar }); log = $script:Log
    tareas = @($tareas | Where-Object { $_.State -ne 'Disabled' } | ForEach-Object { [ordered]@{ ruta = $_.TaskPath; nombre = $_.TaskName } })
}
Escribir-Json $RutaEstado $estado
Anotar "Respaldo Motor: rama local $ramaRespaldo = $head (tambien contenida en origin/$RamaDestino)"

$pausadas = @(); $motorMovido = $false; $asarCambiado = $false; $cerrado = $false
try {
    $cerrado = Cerrar-Desktop
    Anotar "Desktop cerrado: $cerrado"
    $activas = @($tareas | Where-Object { $_.State -ne 'Disabled' })
    Esperar-Tareas-Quietas $activas
    foreach ($t in $activas) { Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null; $pausadas += $t; Anotar "Pausada: $($t.TaskName)" }
    Esperar-Motor-Libre
    $antes = Huellas-Datos
    Anotar "Sin procesos del Motor. Huellas tomadas ($($antes.Count) entradas)."
    if (-not $motorListo) {
        $motorMovido = $true
        Mover-Motor $MotorDestino $rama
        Anotar "Motor en $MotorDestino"
    }
    if ($PruebaFalla -eq 'imports') { throw 'PRUEBA: falla simulada en imports' }
    Anotar "Imports OK: $(Probar-Imports)"
    if (-not $desktopListo) {
        Copy-Item -LiteralPath $Asar -Destination $respaldoAsar
        if ((Huella $respaldoAsar) -ne $asarAntes) { throw 'Respaldo del app.asar incorrecto' }
        Anotar "Respaldo app.asar: $respaldoAsar ($(Corto $asarAntes))"
        $asarCambiado = $true
        Copy-Item -LiteralPath $candidato -Destination $Asar -Force
        if ((Huella $Asar) -ne $AsarDestino) { throw 'El app.asar instalado no coincide con el candidato' }
        Anotar "app.asar instalado: $(Corto $AsarDestino)"
    }
    if ($PruebaFalla -eq 'desktop') { throw 'PRUEBA: falla simulada tras instalar el app.asar' }
    if ($PruebaFalla -eq 'datos') { Add-Content -LiteralPath (Join-Path $RaizTrabajo 'operacion\actual\estado_operacion.json') -Value ' ' }
    $despues = Huellas-Datos
    $dif = @(Comparar-Huellas $antes $despues)
    if ($dif.Count) { throw "Datos cambiaron durante la actualizacion: $($dif -join ', ')" }
    Anotar 'Datos operacionales de la raiz de trabajo y registros de usuarios intactos.'
} catch {
    $err = $_
    Anotar "FALLA: $err"
    if ($asarCambiado) { Copy-Item -LiteralPath $respaldoAsar -Destination $Asar -Force; Anotar "app.asar anterior restaurado ($(Corto (Huella $Asar)))" }
    if ($motorMovido -and (Git rev-parse HEAD) -ne $head) { Mover-Motor $head $rama; Anotar "Motor restaurado a $head" }
    foreach ($t in $pausadas) { Enable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null; Anotar "Reactivada: $($t.TaskName)" }
    $estado.estado = 'FALLIDA_RESTAURADA'; $estado.error = "$err"; Escribir-Json $RutaEstado $estado
    if ($PruebaFalla -eq 'datos') { Anotar 'PRUEBA: la marca de datos sinteticos queda para el arnes.' }
    if ($cerrado -and -not $SinVerificarDesktop) { Start-Process -FilePath $Exe -WorkingDirectory $DesktopDir | Out-Null; Anotar 'Desktop reabierto (version anterior).' }
    throw $err
}
foreach ($t in $pausadas) {
    for ($i = 1; $i -le 3; $i++) { Enable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null; if ((Get-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName).State -ne 'Disabled') { break }; Start-Sleep -Seconds 2 }
    Anotar "Reactivada: $($t.TaskName) estado=$((Get-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName).State)"
}
$reactivacion = Get-Date
$estado.estado = 'INSTALADA'; $estado.instalada = (Get-Date -Format o); Escribir-Json $RutaEstado $estado
Anotar "INSTALADA: Motor $MotorDestino + app.asar $(Corto $AsarDestino). Revertir: revertir_oficina.ps1 -Confirmo REVERTIR-OFICINA-MBT-IDENTIDAD"

# ---------------------------------------------------------------- verificacion (solo lectura)
$fallas = @()
# El puerto debe estar libre: si otro proceso lo usa, la verificacion hablaria con el (no con este Desktop).
$puertoLibre = $true
try { $l = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $PuertoVerificacion); $l.Start(); $l.Stop() } catch { $puertoLibre = $false }
if (-not $SinVerificarDesktop -and -not $puertoLibre) { Anotar "AVISO: puerto $PuertoVerificacion ocupado; verificacion de Desktop omitida (repetir con -PuertoVerificacion libre o revisar a mano)."; $fallas += 'Desktop (puerto ocupado)' }
if (-not $SinVerificarDesktop -and $puertoLibre) {
    Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
    $salidaJson = Join-Path $LocalAppData "Atlas\logs\verificacion-desktop-oficina-$fecha.json"
    $p = Start-Process -FilePath $Exe -ArgumentList "--remote-debugging-port=$PuertoVerificacion" -WorkingDirectory $DesktopDir -PassThru
    Anotar "Desktop abierto para verificar (PID $($p.Id), CDP local 127.0.0.1:$PuertoVerificacion)"
    $env:ELECTRON_RUN_AS_NODE = '1'
    try {
        $v = Start-Process -FilePath $Exe -ArgumentList @("`"$(Join-Path $Kit 'verificar_desktop.js')`"", $PuertoVerificacion, "`"$salidaJson`"") -NoNewWindow -Wait -PassThru `
            -RedirectStandardOutput "$salidaJson.out" -RedirectStandardError "$salidaJson.err"
    } finally { Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue }
    $texto = ((Get-Content -LiteralPath "$salidaJson.out" -Raw -ErrorAction SilentlyContinue) + (Get-Content -LiteralPath "$salidaJson.err" -Raw -ErrorAction SilentlyContinue)).Trim()
    Anotar "Verificacion Desktop (codigo $($v.ExitCode)): $($texto -replace '\s+', ' ')"
    if ($v.ExitCode -ne 0) { $fallas += 'Desktop' }
    # La sesion de verificacion se cierra y Atlas queda abierto como siempre (sin puerto de depuracion).
    try { [void](Cerrar-Desktop); Start-Process -FilePath $Exe -WorkingDirectory $DesktopDir | Out-Null; Anotar 'Desktop reabierto normalmente.' }
    catch { Anotar "AVISO: $_ (Atlas queda abierto con la sesion de verificacion)" }
}
$asistente = Estado-Asistente
Anotar "Asistente de identidad (estado): $asistente"
if ($asistente -notmatch '"exigir_identidad"\s*:\s*false' -or $asistente -notmatch '"desktop_instalado_admite_acceso"\s*:\s*true') { $fallas += 'asistente' }
foreach ($raiz in @($RaizPublicada, $RaizTrabajo)) { Anotar "Custodia ($raiz): $(Custodia $raiz)" }
$conPull = @($pausadas | Where-Object { $_.TaskName -match '(?i)pull' -or ($_.Actions.Arguments -join ' ') -match '(?i)pull' })
if ($conPull.Count -and -not $SinEsperarPull) {
    $t = $conPull[0]; $fin = (Get-Date).AddMinutes(12)
    do { Start-Sleep -Seconds 15; $info = Get-ScheduledTaskInfo -TaskPath $t.TaskPath -TaskName $t.TaskName; $st = (Get-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName).State }
    while ((($info.LastRunTime -lt $reactivacion) -or $st -eq 'Running') -and (Get-Date) -lt $fin)
    $res = if ($info.LastRunTime -ge $reactivacion -and $st -ne 'Running') { "codigo $($info.LastTaskResult) ($($info.LastRunTime))" } else { 'sin ciclo completo en 12 min: revisar con verificar_oficina.ps1' }
    Anotar "Primer ciclo PULL tras actualizar: $res"
    if ($info.LastRunTime -ge $reactivacion -and $st -ne 'Running' -and $info.LastTaskResult -notin 0, 1) { $fallas += 'PULL' }
}
if ($fallas.Count) { Anotar "REVISAR: $($fallas -join ', ') (la instalacion quedo hecha; ver log $script:Log)"; exit 2 }
Anotar 'Actualizacion OFICINA verificada. NO activar la identidad desde aqui: Javier la activa con el asistente cuando ambas PCs esten al dia.'
