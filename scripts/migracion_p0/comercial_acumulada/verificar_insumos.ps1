# Comprobación de insumos; no instala, no abre Atlas y no modifica datos.
param(
    [Parameter(Mandatory=$true)][ValidateSet('CASA','OFICINA')][string]$Equipo,
    [Parameter(Mandatory=$true)][string]$Motor,
    [Parameter(Mandatory=$true)][string]$Resources,
    [Parameter(Mandatory=$true)][string]$Candidato,
    [Parameter(Mandatory=$true)][string]$CandidatoUnpacked
)
$ErrorActionPreference = 'Stop'
$expectedMotor = if ($Equipo -eq 'CASA') { 'bf8012c490d2dafe0c54e251935b7bf6c2529a72' } else { '230b6af181cb13ea113140e4f3d70078763c0c5c' }
$expectedAsar = if ($Equipo -eq 'CASA') { 'a47ee184cfad6296cf13fc759e2c0824797f2d0be6b2b34fa88e7b57434b0ef1' } else { '04ab6dd77645d2d853d9e3546d51bef39c767e57d8a66d95e380f081aabccf61' }
$esperadoCandidato = 'b10bec00227643e8fb4190fcce614dc6e4413edb5ecad44affd8d451fef81571'
$esperadoPython = '36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
function CheckHash([string]$path, [string]$expected) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "No existe: $path" }
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw "Huella distinta: $path" }
}
$head = (& git -C $Motor rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $head -ne $expectedMotor) { throw "Motor distinto de la base conocida de $Equipo" }
CheckHash (Join-Path $Resources 'app.asar') $expectedAsar
CheckHash $Candidato $esperadoCandidato
CheckHash $CandidatoUnpacked $esperadoPython
$actualUnpacked = Join-Path $Resources 'app.asar.unpacked\src\consulta_python.py'
if (-not (Test-Path -LiteralPath $actualUnpacked -PathType Leaf)) { throw "Falta desempaquetado instalado: $actualUnpacked" }
Write-Host "Bases e insumos de $Equipo coinciden. Esta comprobacion no autoriza ni realiza instalacion."
