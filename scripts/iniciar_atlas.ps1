# Inicio de Atlas con actualización automática (P0.5).
# 1. Actualiza Motor y Desktop a la versión publicada en la custodia Cloud
#    (con respaldo y vuelta atrás automática; ver actualizar_atlas.py).
# 2. Abre Desktop con lo que quede instalado, pase lo que pase en el paso 1.
# No escribe datos operacionales. Reemplazar el acceso directo por este
# script es un paso de instalación (no se hace aquí).
param(
    [string]$Config = (Join-Path $env:LOCALAPPDATA 'Atlas\desktop_operacion.json'),
    [string]$Desktop = (Join-Path $env:LOCALAPPDATA 'Programs\Atlas Viajes\Atlas Viajes.exe'),
    [switch]$SoloActualizar,
    [switch]$Reintentar
)
$ErrorActionPreference = 'Continue'
$logs = Join-Path $env:LOCALAPPDATA 'Atlas\logs'
New-Item -ItemType Directory -Path $logs -Force | Out-Null
$log = Join-Path $logs 'actualizacion_inicio.log'
function Anotar([string]$texto) { Add-Content -LiteralPath $log -Value "$(Get-Date -Format o) $texto" -Encoding UTF8 }

$bloquear = $false
$reintentoSolicitado = [bool]$Reintentar
do {
    $otraVez = $false
    try {
        $c = Get-Content -LiteralPath $Config -Raw -Encoding UTF8 | ConvertFrom-Json
        $motor = (Resolve-Path -LiteralPath $c.proyecto).Path
        $python = Join-Path $motor '.venv\Scripts\python.exe'
        if ($c.python) { $python = $c.python }
        Push-Location -LiteralPath $motor
        try {
            $desktopCompleto = [IO.Path]::GetFullPath($Desktop)
            $recursos = Join-Path (Split-Path -Parent $desktopCompleto) 'resources'
            $argumentos = @('-B', (Join-Path $motor 'actualizar_atlas.py'), '--desktop-recursos', $recursos, '--desktop-exe', $desktopCompleto, '--proceso-desktop', [IO.Path]::GetFileName($desktopCompleto))
            if ($reintentoSolicitado) { $argumentos += '--reintentar' }
            $salida = (& $python @argumentos 2>$null | Out-String).Trim()
            if ($LASTEXITCODE -ne 0) { throw "El actualizador termin? con código $LASTEXITCODE" }
        } finally { Pop-Location }
        Anotar "Actualización: $salida"
        $resultado = $salida | ConvertFrom-Json -ErrorAction Stop
        $bloquear = $resultado.actualizacion_obligatoria -eq $true
        if ($bloquear -and -not $SoloActualizar) {
            Add-Type -AssemblyName System.Windows.Forms
            $eleccion = [System.Windows.Forms.MessageBox]::Show('Atlas necesita una actualizaci?n obligatoria antes de operar. No se pudo completar. Compruebe la conexión y cierre otras ventanas de Atlas. ¿Desea reintentar?', 'Actualización obligatoria', 'RetryCancel', 'Warning')
            $otraVez = $eleccion -eq [System.Windows.Forms.DialogResult]::Retry
            $reintentoSolicitado = $otraVez
        }
    } catch {
        Anotar "Actualización no ejecutada: $($_.Exception.Message)"
        # Si ya se comprob? una incompatibilidad, una excepci?n posterior no la borra.
    }
} while ($otraVez)
if ($bloquear) { exit 2 }

if (-not $SoloActualizar) {
    # Electron arrancaría como Node si la variable viene heredada (VS Code).
    Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
    Start-Process -FilePath $Desktop
}
