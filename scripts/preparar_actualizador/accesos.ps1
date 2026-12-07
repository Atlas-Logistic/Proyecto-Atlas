# Inventario y redireccion de accesos directos al ejecutable instalado.
# Por defecto solo informa; -Aplicar requiere un directorio nuevo de respaldo.
param(
    [Parameter(Mandatory)][string]$Motor,
    [Parameter(Mandatory)][string]$Desktop,
    [string[]]$DesktopAlternativos = @(),
    [string[]]$Carpetas = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('CommonDesktopDirectory'), [Environment]::GetFolderPath('CommonPrograms')),
    [string]$Respaldo = '',
    [switch]$Aplicar
)
$ErrorActionPreference = 'Stop'
$exe = [IO.Path]::GetFullPath($Desktop)
$destinos = @($exe) + @($DesktopAlternativos | ForEach-Object { [IO.Path]::GetFullPath($_) })
$inicio = [IO.Path]::GetFullPath((Join-Path $Motor 'scripts\iniciar_atlas.ps1'))
if (-not (Test-Path -LiteralPath $exe -PathType Leaf) -or -not (Test-Path -LiteralPath $inicio -PathType Leaf)) { throw 'Falta Desktop o el launcher.' }
$shell = New-Object -ComObject WScript.Shell
$encontrados = @()
foreach ($carpeta in ($Carpetas | Select-Object -Unique)) {
    if (-not $carpeta -or -not (Test-Path -LiteralPath $carpeta -PathType Container)) { continue }
    foreach ($archivo in @(Get-ChildItem -LiteralPath $carpeta -Filter '*.lnk' -File -Recurse -ErrorAction Stop)) {
        $acceso = $shell.CreateShortcut($archivo.FullName)
        if (@($destinos | Where-Object { [string]::Equals($acceso.TargetPath, $_, [StringComparison]::OrdinalIgnoreCase) }).Count -gt 0) {
            if ($acceso.Arguments) { throw "Acceso con argumentos requiere revision manual: $($archivo.FullName)" }
            $encontrados += $archivo.FullName
        }
    }
}
$encontrados = @($encontrados | Sort-Object -Unique)
if ($Aplicar -and $encontrados.Count) {
    if (-not $Respaldo -or (Test-Path -LiteralPath $Respaldo)) { throw 'Indique un directorio de respaldo nuevo.' }
    New-Item -ItemType Directory -Path $Respaldo -ErrorAction Stop | Out-Null
    $copias = @(); $i = 0
    foreach ($ruta in $encontrados) {
        $copia = Join-Path $Respaldo (('{0:D4}.lnk' -f $i)); $i++
        Copy-Item -LiteralPath $ruta -Destination $copia -ErrorAction Stop
        $copias += @{ original = $ruta; copia = $copia; sha256 = (Get-FileHash -LiteralPath $copia -Algorithm SHA256).Hash }
    }
    $manifiesto = Join-Path $Respaldo 'accesos.json'
    ConvertTo-Json -InputObject @($copias) -Depth 4 | Set-Content -LiteralPath $manifiesto -Encoding UTF8
    try {
        foreach ($ruta in $encontrados) {
            $acceso = $shell.CreateShortcut($ruta)
            $acceso.TargetPath = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
            $acceso.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$inicio`" -Desktop `"$exe`""
            $acceso.IconLocation = $exe
            $acceso.WorkingDirectory = [IO.Path]::GetFullPath($Motor)
            $acceso.Save()
            $verificar = $shell.CreateShortcut($ruta)
            if ($verificar.Arguments -ne $acceso.Arguments -or $verificar.TargetPath -ne $acceso.TargetPath) { throw "No se pudo verificar $ruta" }
        }
        foreach ($item in $copias) { $item.convertido_sha256 = (Get-FileHash -LiteralPath $item.original -Algorithm SHA256).Hash }
        ConvertTo-Json -InputObject @($copias) -Depth 4 | Set-Content -LiteralPath $manifiesto -Encoding UTF8
    } catch {
        foreach ($item in $copias) { Copy-Item -LiteralPath $item.copia -Destination $item.original -Force }
        throw
    }
}
[pscustomobject]@{ modo = $(if ($Aplicar) {'aplicado'} else {'simulacion'}); accesos = $encontrados; respaldo = $Respaldo } | ConvertTo-Json -Depth 4
