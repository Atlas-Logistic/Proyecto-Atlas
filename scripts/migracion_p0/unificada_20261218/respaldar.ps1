# Respaldo de lectura previa a la ventana de instalacion. Basado en 845ff29.
param(
 [Parameter(Mandatory=$true)][ValidateSet('CASA','OFICINA')][string]$Equipo,
 [Parameter(Mandatory=$true)][string]$RaizRespaldoReportes,
 [string]$LocalAppData=$env:LOCALAPPDATA, [string]$DesktopDir='',
 [switch]$PruebaSintetica
)
$ErrorActionPreference='Stop'
if (-not $DesktopDir) { $DesktopDir=Join-Path $LocalAppData 'Programs\Atlas Viajes' }
. (Join-Path (Split-Path $PSScriptRoot -Parent) 'oficina_acumulada\comun_oficina.ps1')
Iniciar-Registro "respaldo-unificada-$($Equipo.ToLower())"
Cargar-Equipo
if ($PruebaSintetica.IsPresent -ne $Sintetico) { throw 'Entorno de respaldo incompatible' }
if (-not $Sintetico) {
 if ($Equipo -eq 'CASA' -and (-not $EsCasa -or $Escritor -ne $EscritorCasa)) { throw 'Se pidio CASA y este equipo no es CASA' }
 if ($Equipo -eq 'OFICINA' -and ($EsCasa -or $Escritor -ne 'pc-13570755-a42a-4f32-9e7e-de9ede1f3a7b')) { throw 'Se pidio OFICINA y este equipo no es OFICINA' }
}
if (@(Desktop-Abierto).Count -or @(Procesos-Motor).Count) { throw 'Esperar fin de operaciones y cierre normal' }
$unidad=[IO.Path]::GetPathRoot($RaizRespaldoReportes)
if ($unidad.Length -ne 3 -or $unidad -notmatch '^[a-z]:') { throw 'Indicar carpeta local absoluta para reportes' }
$carpeta=Get-Item -LiteralPath $RaizRespaldoReportes -Force
if ($carpeta -isnot [IO.DirectoryInfo] -or ([IO.DriveInfo]::new($carpeta.Root.FullName)).DriveType -notin 'Fixed','Removable') { throw 'Se requiere carpeta en disco local' }
for ($p=$carpeta; $p; $p=$p.Parent) {
 if ($p.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'No se admiten enlaces en la ruta de respaldo' }
 foreach ($ruta in $RaizTrabajo,$RaizPublicada,$Motor,$DesktopDir,$PSScriptRoot) {
  if ($p.FullName.TrimEnd('\') -eq [IO.Path]::GetFullPath($ruta).TrimEnd('\')) { throw 'Respaldo dentro de una raiz de origen' }
 }
}
$antes=Huellas-Datos
$id=(Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N')
$raizBackup=Join-Path $LocalAppData ('Atlas\respaldo-datos-unificada-' + $id)
New-Item -ItemType Directory -Path $raizBackup | Out-Null
function Respaldar-Reportes {
 $origen=Join-Path $RaizPublicada 'reportes\vigentes'
 $destino=Join-Path $carpeta.FullName ($id + '-reportes-vigentes')
 if (-not (Test-Path -LiteralPath $origen -PathType Container)) { throw 'No se puede verificar reportes/vigentes' }
 New-Item -ItemType Directory -Path $destino | Out-Null
 $entradas=@(Get-ChildItem -LiteralPath $origen -Recurse -Force)
 if (@($entradas | Where-Object { $_.LinkType -in 'SymbolicLink','Junction' }).Count) { throw 'Enlace en reportes/vigentes' }
 $archivos=@($entradas | Where-Object { -not $_.PSIsContainer })
 $bytes=0; $lineas=@()
 foreach($a in $archivos) {
  $rel=$a.FullName.Substring($origen.Length).TrimStart('\')
  if ($rel -eq 'MANIFIESTO_SHA256.txt') { throw 'Nombre reservado para el manifiesto de reportes' }
  $d=Join-Path $destino $rel
  New-Item -ItemType Directory -Force -Path (Split-Path $d -Parent) | Out-Null
  [IO.File]::Copy($a.FullName,$d,$false)
  $h=Huella $a.FullName
  if ((Huella $d) -ne $h) { throw "Respaldo de reportes no coincide: $rel" }
  $bytes+=$a.Length; $lineas+="$h  $rel"
 }
 $actuales=@(Get-ChildItem -LiteralPath $origen -Recurse -File -Force)
 if ($actuales.Count -ne $archivos.Count) { throw 'Cambio de inventario de reportes' }
 foreach ($a in $actuales) {
  $rel=$a.FullName.Substring($origen.Length).TrimStart('\')
  if ((Huella $a.FullName) -ne (Huella (Join-Path $destino $rel))) { throw "Cambio de reporte: $rel" }
 }
 [IO.File]::WriteAllLines((Join-Path $destino 'MANIFIESTO_SHA256.txt'), [string[]]$lineas)
 Anotar "Respaldo reportes/vigentes: $($archivos.Count) archivos, $bytes bytes, verificados en $destino"
 return @{destino=$destino; archivos=$archivos.Count; bytes=$bytes; sha256=Huella (Join-Path $destino 'MANIFIESTO_SHA256.txt')}
}
$respaldoCatalogo=Join-Path $raizBackup 'destinos_maestros.json'
Copy-Item -LiteralPath (Join-Path $RaizTrabajo 'catalogos_privados\destinos_maestros.json') -Destination $respaldoCatalogo
$respaldoOperacion=Join-Path $raizBackup 'operacion'
New-Item -ItemType Directory -Path $respaldoOperacion | Out-Null
$manifiestoOp=@()
if ((Huella $respaldoCatalogo) -ne (Huella (Join-Path $RaizTrabajo "catalogos_privados\destinos_maestros.json"))) { throw "Cambio de catalogo" }
foreach($rel in @($antes.Keys | Where-Object {$_ -notlike 'registro:*' -and $antes[$_] -ne 'ausente'} | ForEach-Object {"operacion\actual\$_"})) {
 $o=Join-Path $RaizTrabajo $rel
 if (-not (Test-Path -LiteralPath $o -PathType Leaf)) { throw "Falta archivo operacional a respaldar: $rel" }
 $d=Join-Path $respaldoOperacion $rel; New-Item -ItemType Directory -Force -Path (Split-Path $d -Parent) | Out-Null
 Copy-Item -LiteralPath $o -Destination $d
 if ((Huella $d) -ne $antes[(Split-Path $rel -Leaf)]) { throw "Respaldo operacional no coincide: $rel" }
 $manifiestoOp+="$(Huella $d)  $rel"
}
[IO.File]::WriteAllLines((Join-Path $respaldoOperacion 'MANIFIESTO_SHA256.txt'), [string[]]$manifiestoOp)
Anotar "Respaldo operacional (solo lectura de la raiz de trabajo): $($manifiestoOp.Count) archivos verificados en $respaldoOperacion"
$reporte=Respaldar-Reportes
if (@(Comparar-Huellas $antes (Huellas-Datos)).Count) { throw 'Cambio de datos durante respaldo. Repetir.' }
$catalogo=Huella $respaldoCatalogo
if ($catalogo -ne (Huella (Join-Path $RaizTrabajo 'catalogos_privados\destinos_maestros.json'))) { throw 'Cambio de catalogo durante respaldo' }
$comprobante=Join-Path $raizBackup 'verificacion.json'
Escribir-Json $comprobante @{datos=$antes;reportes=$reporte;catalogo_sha256=$catalogo;operacion_sha256=Huella (Join-Path $respaldoOperacion 'MANIFIESTO_SHA256.txt')}
return @{verificacion=$comprobante;sha256=Huella $comprobante}
