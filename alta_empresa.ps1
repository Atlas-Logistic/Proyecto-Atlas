# Alta de una empresa nueva en Atlas (docs\ALTA_EMPRESA.md): asistente guiado.
# Las contrasenas SOLO se escriben cuando Python las pide (no se muestran); nunca pasan por
# este script, argumentos, archivos ni registros. MBT y las demas empresas no se modifican.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$motor = $PSScriptRoot
$py = Join-Path $motor '.venv\Scripts\python.exe'
$config = Join-Path $env:LOCALAPPDATA 'Atlas\desktop_operacion.json'

function Fin([string]$t, [int]$codigo) {
  Write-Host ''; Write-Host $t -ForegroundColor $(if ($codigo -eq 0) { 'Green' } elseif ($codigo -eq 3) { 'Yellow' } else { 'Red' })
  Read-Host 'Pulse Enter para cerrar' | Out-Null; exit $codigo
}

try {
  Write-Host 'ATLAS - Alta de una empresa nueva' -ForegroundColor Cyan
  if (!(Test-Path -LiteralPath $py)) { throw "No existe $py" }
  $c = Get-Content -LiteralPath $config -Raw -Encoding UTF8 | ConvertFrom-Json
  $raiz = [string]$c.raiz
  if (!$raiz -or !(Test-Path -LiteralPath (Join-Path $raiz 'catalogos_privados'))) { throw "Raiz Atlas no disponible: '$raiz'" }
  # El alta no hereda nada de MBT: cada paso corre con el entorno de la empresa nueva.
  Get-ChildItem Env: | Where-Object { $_.Name -like 'ATLAS_*' } | ForEach-Object { Remove-Item "Env:$($_.Name)" }
  $env:PYTHONIOENCODING = 'utf-8'
  $ErrorActionPreference = 'Continue'
  & $py -B (Join-Path $motor 'alta_empresa.py') --guiado --raiz-mbt $raiz
  $codigo = $LASTEXITCODE
  $ErrorActionPreference = 'Stop'
  Fin $(switch ($codigo) { 0 { 'Terminado.' } 3 { 'Pendiente: vuelva a abrir el asistente despues.' } default { "Termino con codigo $codigo (ver detalle arriba)." } }) $codigo
} catch {
  Fin "ERROR: $($_.Exception.Message)" 2
}
