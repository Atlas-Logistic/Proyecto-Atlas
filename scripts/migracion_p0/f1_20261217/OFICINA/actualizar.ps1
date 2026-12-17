# Solo materializa un paquete privado, nunca instala ni cambia el equipo.
param(
 [Parameter(Mandatory=$true)][ValidateSet('Actualizar','Revertir')][string]$Operacion,
 [Parameter(Mandatory=$true)][string]$PaqueteRecuperacion,
 [Parameter(Mandatory=$true)][string]$Salida
)
$ErrorActionPreference='Stop'
$Equipo='OFICINA'
$MotorViejo='2dfb400c1322c0965b1ea2960d266814051e0843'
$MotorNuevo='b813e0fc8e78bf3a78acd40ffc830c957705f783'
$AsarViejo='a9a0342e340fdd5873f30b619022017412d7fdf77bbe1a92d132ef28c3695922'
$AsarNuevo='a9a0342e340fdd5873f30b619022017412d7fdf77bbe1a92d132ef28c3695922'
$PyViejo='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$PyNuevo='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$ZipHash='e9cb52a7f44795d09b6b310b301f22700c21026e9cf7014141d81ebd2fedb042'
$ZipRecHash='e9cb52a7f44795d09b6b310b301f22700c21026e9cf7014141d81ebd2fedb042'
if ($Operacion -eq 'Revertir') {
 $motor=$MotorViejo; $zip=$ZipRecHash; $asar=$AsarViejo; $puente=$PyViejo
} else {
 $motor=$MotorNuevo; $zip=$ZipHash; $asar=$AsarNuevo; $puente=$PyNuevo
}
if ((Get-FileHash -LiteralPath $PaqueteRecuperacion -Algorithm SHA256).Hash -ne $zip) {throw 'ZIP divergente'}
$scriptKit=Join-Path (Split-Path $PSScriptRoot -Parent) 'preparar.py'
$raw = & python -I -B $scriptKit $Equipo $Operacion $PaqueteRecuperacion $Salida
if ($LASTEXITCODE -ne 0) {throw 'Fallo del kit'}
$r=$raw | ConvertFrom-Json
if ($r.motor -ne $motor -or $r.asar -ne $asar -or $r.puente -ne $puente -or
    $r.zip_sha256 -ne $zip -or $r.equipo -ne $Equipo -or $r.operacion -ne $Operacion -or
    (Get-FileHash -LiteralPath $Salida -Algorithm SHA256).Hash -ne $r.sha256) {throw 'Paquete divergente'}
$raw
