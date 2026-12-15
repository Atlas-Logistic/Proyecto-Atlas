# Respaldo de lectura previa a la ventana de instalacion. Basado en 845ff29.
param([Parameter(Mandatory=$true)][ValidateSet('CASA')][string]$Equipo)
$ErrorActionPreference='Stop'
$LocalAppData=$env:LOCALAPPDATA
$DesktopDir=Join-Path $LocalAppData 'Programs\Atlas Viajes'
. (Join-Path (Split-Path $PSScriptRoot -Parent) 'oficina_acumulada\comun_oficina.ps1')
Iniciar-Registro "respaldo-p0-ruta-casa"
Cargar-Equipo
if ($Sintetico -or -not $EsCasa -or $Escritor -ne $EscritorCasa) { throw 'Solo CASA' }
if (@(Desktop-Abierto).Count -or @(Procesos-Motor).Count) { throw 'Esperar fin de operaciones y cierre normal' }
$antes=Huellas-Datos
$raizBackup=Join-Path $LocalAppData ('Atlas\respaldo-datos-ruta-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $raizBackup | Out-Null
function Respaldar-Reportes {
 $origen=Join-Path $RaizPublicada 'reportes\vigentes'
 $destino=if ($RespaldoReportes) { $RespaldoReportes } elseif ($Sintetico) { throw 'Mundo sintetico: indicar -RespaldoReportes' } else { 'D:\Atlas-archivo\CASA\' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-reportes-vigentes' }
 if (-not (Test-Path -LiteralPath (Split-Path (Split-Path $destino -Parent) -Qualifier))) { throw "Disco de respaldo no disponible: $destino" }
 if (Test-Path -LiteralPath $destino) { throw "El respaldo de reportes ya existe: $destino" }
 if (-not (Test-Path -LiteralPath $origen)) { Anotar 'Sin reportes/vigentes en la raiz publicada: nada que respaldar'; return @{destino=$destino; archivos=0; bytes=0} }
 New-Item -ItemType Directory -Force -Path $destino | Out-Null
 $archivos=@(Get-ChildItem -LiteralPath $origen -Recurse -File -Force)
 $bytes=0; $lineas=@()
 foreach($a in $archivos) {
  $rel=$a.FullName.Substring($origen.Length).TrimStart('\')
  $d=Join-Path $destino $rel
  New-Item -ItemType Directory -Force -Path (Split-Path $d -Parent) | Out-Null
  Copy-Item -LiteralPath $a.FullName -Destination $d -Force
  $h=Huella $a.FullName
  if ((Huella $d) -ne $h) { throw "Respaldo de reportes no coincide: $rel" }
  $bytes+=$a.Length; $lineas+="$h  $rel"
 }
 [IO.File]::WriteAllLines((Join-Path $destino 'MANIFIESTO_SHA256.txt'), [string[]]$lineas)
 Anotar "Respaldo reportes/vigentes: $($archivos.Count) archivos, $bytes bytes, verificados en $destino"
 return @{destino=$destino; archivos=$archivos.Count; bytes=$bytes}
}
$respaldoCatalogo=Join-Path $raizBackup 'destinos_maestros.json'
Copy-Item -LiteralPath (Join-Path $RaizTrabajo 'catalogos_privados\destinos_maestros.json') -Destination $respaldoCatalogo
$respaldoOperacion=Join-Path $raizBackup 'operacion'
New-Item -ItemType Directory -Path $respaldoOperacion | Out-Null
$manifiestoOp=@()
if ((Huella $respaldoCatalogo) -ne (Huella (Join-Path $RaizTrabajo "catalogos_privados\destinos_maestros.json"))) { throw "Cambio de catalogo" }
foreach($rel in @($antes.Keys | Where-Object {$_ -notlike 'registro:*' -and $antes[$_] -ne 'ausente'} | ForEach-Object {"operacion\actual\$_"})) {
 $o=Join-Path $RaizTrabajo $rel
 if (-not (Test-Path -LiteralPath $o -PathType Leaf)) { if ($Sintetico) { continue } else { throw "Falta archivo operacional a respaldar: $rel" } }
 $d=Join-Path $respaldoOperacion $rel; New-Item -ItemType Directory -Force -Path (Split-Path $d -Parent) | Out-Null
 Copy-Item -LiteralPath $o -Destination $d
 if ((Huella $d) -ne (Huella $o)) { throw "Respaldo operacional no coincide: $rel" }
 $manifiestoOp+="$(Huella $d)  $rel"
}
[IO.File]::WriteAllLines((Join-Path $respaldoOperacion 'MANIFIESTO_SHA256.txt'), [string[]]$manifiestoOp)
Anotar "Respaldo operacional (solo lectura de la raiz de trabajo): $($manifiestoOp.Count) archivos verificados en $respaldoOperacion"
$reporte=Respaldar-Reportes
if (@(Comparar-Huellas $antes (Huellas-Datos)).Count) { throw 'Cambio de datos durante respaldo. Repetir.' }
Escribir-Json (Join-Path $raizBackup 'verificacion.json') @{datos=$antes;reportes=$reporte}
