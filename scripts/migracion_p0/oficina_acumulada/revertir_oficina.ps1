# Revierte la actualizacion acumulada de OFICINA usando el estado que dejo actualizar_oficina.ps1
# (%LOCALAPPDATA%\Atlas\actualizacion_oficina_mbt_identidad.json): Motor de vuelta al commit anterior (230b6af) y
# app.asar al respaldo (04AB6DD7). No toca datos operacionales, usuarios, diario 9145 ni protocolo 3.
#   powershell -NoProfile -ExecutionPolicy Bypass -File revertir_oficina.ps1                                    (SIMULACION)
#   powershell -NoProfile -ExecutionPolicy Bypass -File revertir_oficina.ps1 -Confirmo REVERTIR-OFICINA-MBT-IDENTIDAD [-SoloDesktop]
# Se niega si la identidad de MBT ya esta ACTIVA: el Motor anterior no la conoce y dejaria entrar sin usuario.
# En ese caso, primero desactivarla con el asistente (activacion_identidad_mbt.cmd -> desactivar).
param(
    [string]$Confirmo = '',
    [switch]$SoloDesktop,
    [string]$LocalAppData = $env:LOCALAPPDATA,
    [string]$DesktopDir = '',
    [switch]$SinTareas,
    [string]$FiltroTareas = ''
)
if (-not $DesktopDir) { $DesktopDir = Join-Path $LocalAppData 'Programs\Atlas Viajes' }
. (Join-Path $PSScriptRoot 'comun_oficina.ps1')
Iniciar-Registro 'reversion-oficina-mbt-identidad'
Cargar-Equipo
if ($EsCasa) { throw 'Este equipo es CASA: para CASA usar su propio revertir.ps1 (C:\Atlas\pruebas\casa-mbt-identidad-20261204\instalacion).' }
$e = Leer-Json $RutaEstado
if (-not $e -or $e.estado -ne 'INSTALADA') { throw "Sin actualizacion INSTALADA registrada en $RutaEstado$(if ($e) {" (estado $($e.estado))"})" }
if ($e.motor -ne $Motor) { throw "El estado se refiere al Motor $($e.motor), no a $Motor" }
$exigencia = Estado-Exigencia
if ($exigencia -like 'ACTIVA*') { throw "Identidad ACTIVA ($exigencia): desactivarla primero con el asistente; revertir el Motor la saltaria." }
$head = Git rev-parse HEAD
$asarAhora = Huella $Asar
$revertirMotor = (-not $SoloDesktop) -and ($head -ne $e.motor_antes)
$revertirAsar = ($asarAhora -ne $e.asar_antes)
if ($revertirMotor -and $head -ne $e.motor_destino) { throw "Motor en ${head}: no es el instalado ($($e.motor_destino)). Pedir revision." }
if ($revertirAsar) {
    if ($asarAhora -ne $e.asar_destino) { throw "app.asar $(Corto $asarAhora) no es el instalado ($(Corto $e.asar_destino)). Pedir revision." }
    if (-not $e.asar_respaldo -or -not (Test-Path -LiteralPath $e.asar_respaldo) -or (Huella $e.asar_respaldo) -ne $e.asar_antes) { throw "Respaldo $($e.asar_respaldo) ausente o distinto de $(Corto $e.asar_antes)" }
}
$ajenos = @(Cambios-Versionados)
if ($revertirMotor -and $ajenos.Count) { throw "Motor con cambios sin commit: $($ajenos -join '; ')" }
Anotar "Reversion: Motor $head -> $(if ($revertirMotor) { $e.motor_antes } else { 'sin cambio' }); app.asar $(Corto $asarAhora) -> $(if ($revertirAsar) { Corto $e.asar_antes } else { 'sin cambio' })"
if (-not $revertirMotor -and -not $revertirAsar) { Anotar 'Nada que revertir.'; exit 0 }
if ($Confirmo -ne 'REVERTIR-OFICINA-MBT-IDENTIDAD') { Anotar 'SIMULACION: nada modificado. Repetir con -Confirmo REVERTIR-OFICINA-MBT-IDENTIDAD.'; exit 0 }

$tareas = @(Tareas-Atlas | Where-Object { $_.State -ne 'Disabled' })
$pausadas = @()
try {
    $cerrado = Cerrar-Desktop
    Esperar-Tareas-Quietas $tareas
    foreach ($t in $tareas) { Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null; $pausadas += $t; Anotar "Pausada: $($t.TaskName)" }
    Esperar-Motor-Libre
    $antes = Huellas-Datos
    if ($revertirAsar) { Copy-Item -LiteralPath $e.asar_respaldo -Destination $Asar -Force; if ((Huella $Asar) -ne $e.asar_antes) { throw 'app.asar restaurado no coincide' }; Anotar "app.asar restaurado: $(Corto $e.asar_antes)" }
    if ($revertirMotor) { Mover-Motor $e.motor_antes $e.rama; Anotar "Motor restaurado: $($e.motor_antes)" }
    $dif = @(Comparar-Huellas $antes (Huellas-Datos))
    if ($dif.Count) { throw "Datos cambiaron durante la reversion: $($dif -join ', ')" }
} finally {
    foreach ($t in $pausadas) { Enable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null; Anotar "Reactivada: $($t.TaskName)" }
}
$e.estado = $(if ($SoloDesktop -and $head -ne $e.motor_antes) { 'INSTALADA' } else { 'REVERTIDA' })
if ($e.estado -eq 'INSTALADA') { $e | Add-Member -Force -NotePropertyName desktop_revertido -NotePropertyValue (Get-Date -Format o) }
else { $e | Add-Member -Force -NotePropertyName revertida -NotePropertyValue (Get-Date -Format o) }
Escribir-Json $RutaEstado $e
if ($cerrado) { Start-Process -FilePath $Exe -WorkingDirectory $DesktopDir | Out-Null; Anotar 'Desktop reabierto.' }
Anotar "Reversion terminada (estado $($e.estado)). Datos intactos."
