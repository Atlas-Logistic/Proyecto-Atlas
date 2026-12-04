# Verificacion SOLO LECTURA de OFICINA (antes o despues de actualizar): versiones, respaldo, identidad, tareas PULL,
# custodia en ambas raices. No escribe nada (salvo su log en %LOCALAPPDATA%\Atlas\logs).
#   powershell -NoProfile -ExecutionPolicy Bypass -File verificar_oficina.ps1 [-SinCustodia]
param([string]$LocalAppData = $env:LOCALAPPDATA, [string]$DesktopDir = '', [switch]$SinCustodia, [switch]$SinTareas, [string]$FiltroTareas = '')
if (-not $DesktopDir) { $DesktopDir = Join-Path $LocalAppData 'Programs\Atlas Viajes' }
. (Join-Path $PSScriptRoot 'comun_oficina.ps1')
Iniciar-Registro 'verificacion-oficina-mbt-identidad'
Cargar-Equipo
$head = Git rev-parse HEAD
$hashAsar = Huella $Asar
$ok = ($head -eq $MotorDestino) -and ($hashAsar -eq $AsarDestino)
Anotar "Equipo: escritor=$Escritor$(if ($EsCasa) {' (CASA)'}) Motor=$Motor"
Anotar "Motor: $head $(if ($head -eq $MotorDestino) {'= destino'} elseif ($head -eq $MotorBase) {'= base 230b6af (sin actualizar)'} else {'(otro)'})"
Anotar "app.asar: $(Corto $asar) $(if ($hashAsar -eq $AsarDestino) {'= destino'} else {'(no es A47EE184)'}); exe $((Get-Item -LiteralPath $Exe).VersionInfo.ProductVersion)"
$e = Leer-Json $RutaEstado
if ($e) { Anotar "Estado registrado: $($e.estado) ($($e.fecha)); respaldo asar $($e.asar_respaldo) existe=$(if ($e.asar_respaldo) { Test-Path -LiteralPath $e.asar_respaldo } else { 'n/a' }); rama local $($e.rama_respaldo_local)" }
Anotar "Identidad: $(Estado-Exigencia)"
Anotar "Asistente (estado): $(Estado-Asistente)"
foreach ($t in @(Tareas-Atlas)) { $i = Get-ScheduledTaskInfo -TaskPath $t.TaskPath -TaskName $t.TaskName; Anotar "Tarea $($t.TaskName): $($t.State), ultimo $($i.LastRunTime) codigo $($i.LastTaskResult)" }
if (-not $SinCustodia) { foreach ($raiz in @($RaizPublicada, $RaizTrabajo)) { Anotar "Custodia ($raiz): $(Custodia $raiz)" } }
Anotar "Desktop abierto: $(@(Desktop-Abierto).Count) proceso(s)"
if (-not $ok) { Anotar 'OFICINA NO esta en la version de destino.'; exit 1 }
Anotar 'OFICINA en Motor bf8012c + app.asar A47EE184.'
