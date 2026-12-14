<#
.SYNOPSIS
  Tarea programada del mantenimiento periódico de almacenamiento de Atlas (CASA / OFICINA).

.DESCRIPTION
  Sin -Registrar sólo MUESTRA la tarea que crearía (no cambia nada).
  -Registrar crea o actualiza la tarea "Atlas Mantenimiento almacenamiento" para el usuario actual
  (sólo con sesión iniciada; no guarda contraseñas). Por defecto la tarea SIMULA: escribe el informe en
  %LOCALAPPDATA%\Atlas\mantenimiento\ultimo_periodico.json y no retira nada.
  -Aplicar hace que la tarea pase --aplicar y ATLAS_ALMACENAMIENTO_APLICAR=1; aun así no retira nada
  mientras el equipo no esté habilitado por una persona:
      python -I mantenimiento_almacenamiento.py habilitar --equipo CASA --modo aplicar --confirmo HABILITAR-CASA --por <nombre>
  -Quitar elimina la tarea. Ninguna opción toca datos de Atlas; el disco de archivo no es requisito.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File programar.ps1 -Equipo CASA                # ver la definición
  powershell -ExecutionPolicy Bypass -File programar.ps1 -Equipo CASA -Registrar     # registrar (simulación)
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet('CASA', 'OFICINA')][string]$Equipo,
    [string]$Python = 'C:\Atlas\Proyecto-Atlas\.venv\Scripts\python.exe',
    [string]$Script = 'C:\Atlas\Proyecto-Atlas\scripts\almacenamiento\mantenimiento_almacenamiento.py',
    [string]$Hora = '03:40',
    [switch]$Aplicar,
    [switch]$Registrar,
    [switch]$Quitar
)
$ErrorActionPreference = 'Stop'
$nombre = 'Atlas Mantenimiento almacenamiento'

if ($Quitar) {
    if (Get-ScheduledTask -TaskName $nombre -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $nombre -Confirm:$false
        Write-Output "Tarea '$nombre' eliminada."
    } else {
        Write-Output "La tarea '$nombre' no existe."
    }
    exit 0
}

foreach ($p in @($Python, $Script)) {
    if (-not (Test-Path -LiteralPath $p)) { throw "No existe: $p" }
}
$orden = "`"$Python`" -I `"$Script`" periodico --equipo $Equipo"
if ($Aplicar) {
    $orden = "set ATLAS_ALMACENAMIENTO_APLICAR=1&& $orden --aplicar"
}
$argumentos = "/d /c `"$orden`""
$accion = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\cmd.exe" -Argument $argumentos
$disparador = New-ScheduledTaskTrigger -Daily -At $Hora
$ajustes = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 3) -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Write-Output "Tarea:      $nombre"
Write-Output "Hora:       diaria $Hora (si el equipo estaba apagado, al encender)"
Write-Output "Ejecuta:    cmd.exe $argumentos"
Write-Output ("Modo:       " + $(if ($Aplicar) { 'aplicar SI el equipo está habilitado (si no, simula)' } else { 'simulación' }))

if (-not $Registrar) {
    Write-Output 'Nada registrado (añadir -Registrar para crear la tarea).'
    exit 0
}
Register-ScheduledTask -TaskName $nombre -Action $accion -Trigger $disparador -Settings $ajustes -Principal $principal `
    -Description 'Atlas: mantenimiento periódico de almacenamiento local (scripts/almacenamiento). Ver docs/MANTENIMIENTO_ALMACENAMIENTO.md' `
    -Force | Out-Null
Write-Output "Tarea '$nombre' registrada."
