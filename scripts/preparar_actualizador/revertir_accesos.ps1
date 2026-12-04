# Revierte los accesos respaldados por accesos.ps1, verificando cada copia.
param([Parameter(Mandatory)][string]$Respaldo, [switch]$Aplicar)
$ErrorActionPreference = 'Stop'
$items = Get-Content -LiteralPath (Join-Path $Respaldo 'accesos.json') -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($item in $items) {
    if (-not (Test-Path -LiteralPath $item.copia -PathType Leaf) -or (Get-FileHash -LiteralPath $item.copia -Algorithm SHA256).Hash -ne $item.sha256) { throw 'Respaldo ausente o alterado; no se restaura nada.' }
    if (-not (Test-Path -LiteralPath $item.original -PathType Leaf)) { throw 'Acceso original ausente; no se restaura nada.' }
    if (-not $item.convertido_sha256 -or (Get-FileHash -LiteralPath $item.original -Algorithm SHA256).Hash -ne $item.convertido_sha256) { throw 'Acceso cambiado desde la conversion; no se restaura nada.' }
}
if ($Aplicar) { foreach ($item in $items) { Copy-Item -LiteralPath $item.copia -Destination $item.original -Force } }
[pscustomobject]@{ modo = $(if ($Aplicar) {'restaurado'} else {'simulacion'}); cantidad = $items.Count } | ConvertTo-Json
