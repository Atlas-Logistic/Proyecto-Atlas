param([ValidateSet('', 'estado', 'preparar', 'verificar', 'activar', 'desactivar', 'reponer-administrador')][string]$Accion = '')
# Identidad de MBT como primer cliente de Atlas (docs\ACTIVACION_IDENTIDAD_MBT.md).
# Las contrasenas SOLO se escriben cuando Python las pide (no se muestran); nunca pasan por
# este script, argumentos, archivos ni registros. Mismo entorno que el lanzador del PULL.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$motor = $PSScriptRoot
$py = Join-Path $motor '.venv\Scripts\python.exe'
$config = Join-Path $env:LOCALAPPDATA 'Atlas\desktop_operacion.json'

function Fin([string]$t, [int]$codigo) {
  Write-Host ''; Write-Host $t -ForegroundColor $(if ($codigo) { 'Red' } else { 'Green' })
  Read-Host 'Pulse Enter para cerrar' | Out-Null; exit $codigo
}

try {
  Write-Host 'ATLAS - Identidad de MBT (primer cliente)' -ForegroundColor Cyan
  if (!(Test-Path -LiteralPath $py)) { throw "No existe $py" }
  $c = Get-Content -LiteralPath $config -Raw -Encoding UTF8 | ConvertFrom-Json
  $raiz = [string]$c.raiz
  if (!$raiz -or !(Test-Path -LiteralPath (Join-Path $raiz 'catalogos_privados'))) { throw "Raiz Atlas no disponible: '$raiz'" }
  $env:ATLAS_OPERACION_CONFIG = $config; $env:ATLAS_DATA_DIR = $raiz
  $env:ATLAS_CATALOGOS_DIR = Join-Path $raiz 'catalogos_privados'; $env:PYTHONIOENCODING = 'utf-8'
  Remove-Item Env:ATLAS_SESION -ErrorAction SilentlyContinue
  if (!$Accion) {
    Write-Host ''
    Write-Host '  1) estado                 (solo lectura)'
    Write-Host '  2) preparar               propietario de Atlas + admin.mbt (NO activa)'
    Write-Host '  3) verificar              comprobar la contrasena de admin.mbt'
    Write-Host '  4) activar                inicio de sesion obligatorio en CASA y OFICINA'
    Write-Host '  5) desactivar             volver a Atlas sin inicio de sesion'
    Write-Host '  6) reponer-administrador  contrasena de admin.mbt olvidada (propietario)'
    $Accion = @{ '1' = 'estado'; '2' = 'preparar'; '3' = 'verificar'; '4' = 'activar'; '5' = 'desactivar'; '6' = 'reponer-administrador' }["$(Read-Host 'Paso')".Trim()]
    if (!$Accion) { Fin 'Sin cambios.' 0 }
  }
  $a = @('-B', (Join-Path $motor 'activacion_identidad_mbt.py'), $Accion)
  if ($Accion -eq 'activar') {
    Write-Host 'Activar exige: Desktop con acceso instalado en CASA y en OFICINA, y el Motor con identidad en ambos.' -ForegroundColor Yellow
    if ("$(Read-Host 'OFICINA ya esta actualizada? Escriba SI')".Trim() -ine 'SI') { Fin 'No se activo nada.' 3 }
    $a += @('--confirmo', "$(Read-Host 'Escriba ACTIVAR-IDENTIDAD-MBT')".Trim(), '--oficina-actualizada')
  } elseif ($Accion -eq 'desactivar') {
    $a += @('--confirmo', "$(Read-Host 'Escriba DESACTIVAR-IDENTIDAD-MBT')".Trim())
  } elseif ($Accion -eq 'reponer-administrador') {
    $a += @('--admin', "$(Read-Host 'Usuario del NUEVO administrador (ej. admin2.mbt)')".Trim())
    $anterior = "$(Read-Host 'Administrador a desactivar (Enter si no hay ninguno activo)')".Trim()
    if ($anterior) { $a += @('--desactivar-anterior', $anterior) }
  }
  $ErrorActionPreference = 'Continue'
  $linea = & $py @a | Select-Object -Last 1
  $codigo = $LASTEXITCODE
  $ErrorActionPreference = 'Stop'
  try { $r = $linea | ConvertFrom-Json; Write-Host ($r | ConvertTo-Json -Depth 6) } catch { Write-Host "$linea" }
  Fin $(if ($codigo) { "Termino con codigo $codigo (ver detalle arriba)." } else { 'Listo.' }) $codigo
} catch {
  Fin "ERROR: $($_.Exception.Message)" 2
}
