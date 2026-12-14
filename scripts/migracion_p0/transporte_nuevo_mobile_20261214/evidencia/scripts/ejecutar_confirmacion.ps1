param([Parameter(Mandatory=$true)][int]$Puerto, [string]$Confirmo,
      [string]$Envio='f43c4caf-9e40-4a4d-822f-48368c4b024e', [string]$Transporte='0000376322', [string]$Guia='493585')
# P0 14/12/2026: recuperación de la guía Mobile 493585 por el canal OFICIAL de Revisión del Desktop REAL (botón
# «Confirmar viaje» de la tarjeta del envío) tras instalar Motor 2df493c. Ejecutor: agente Claude Code.
# Orden: precondiciones (solo lectura) -> guardia + PULL pausado -> Motor libre -> respaldo antes -> clic en el botón de
# la tarjeta del envío, con el número verificado en el original -> respaldo después -> PULL reactivado.
# Sin -Confirmo "CONFIRMAR-$Guia-$Transporte": solo precondiciones.
$ErrorActionPreference='Stop'
$root='C:\Atlas\pruebas\p0-transporte-nuevo-mobile-20261214'
$real=Join-Path $root "real\$Guia"
$atlas='C:\AtlasTrabajo\Atlas'
$motor='C:\Atlas\Proyecto-Atlas'
$asar="$env:LOCALAPPDATA\Programs\Atlas Viajes\resources\app.asar"
$tareaPull='Atlas PULL PC nuevo - DESHABILITADO'
$cdp='C:\Atlas\pruebas\resolucion-tarjetas-rutas-20261214\scripts\cdp_eval.mjs'
$archivos=@('operacion\actual\analisis_completo_guias.csv','operacion\actual\decisiones_aplicadas.json','operacion\actual\decisiones_pendientes.json',
  'operacion\actual\acciones_operacionales.json','operacion\actual\estado_operacion.json',"operacion\mobile\envios\$Envio\envio.json")
New-Item -ItemType Directory -Force $real | Out-Null
function Paso($t) { $l="[$(Get-Date -Format HH:mm:ss)] $t"; Write-Output $l; Add-Content -LiteralPath "$real\ejecucion.log" $l -Encoding UTF8 }
function ProcesosMotor { @(Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.Name -match '(?i)^python' -and $_.CommandLine -and $_.CommandLine -match [regex]::Escape($motor + '\') }) }
function Respaldo($dest) {
  New-Item -ItemType Directory -Force $dest | Out-Null
  $lineas=foreach ($a in $archivos) { $o=Join-Path $atlas $a; $d=Join-Path $dest (Split-Path $a -Leaf); Copy-Item -LiteralPath $o -Destination $d -Force
    "$((Get-FileHash -LiteralPath $d -Algorithm SHA256).Hash)  $a" }
  [IO.File]::WriteAllLines((Join-Path $dest 'SHA256SUMS.txt'), [string[]]$lineas)
}
function Eval($expr) { $s=& node $cdp $Puerto 'atlas_viajes\.html' $expr; if ($LASTEXITCODE) { throw "CDP código $LASTEXITCODE" }; return $s }

# ---- Precondiciones (solo lectura) ----
$head=(git -C $motor rev-parse --short HEAD).Trim()
if ($head -ne '2df493c') { throw "Motor instalado $head distinto de 2df493c" }
if (!(Get-FileHash $asar).Hash.StartsWith('C4E48B9B')) { throw 'app.asar distinto de C4E48B9B' }
$e=Get-Content -LiteralPath (Join-Path $atlas "operacion\mobile\envios\$Envio\envio.json") -Raw -Encoding UTF8 | ConvertFrom-Json
if ($e.estado -ne 'REQUIERE_REVISION' -or $e.datos_ocr.numero_guia -ne $Guia) { throw "Envío $Envio no está pendiente o no es la guía $Guia ($($e.estado))" }
$filas=@(Import-Csv -LiteralPath (Join-Path $atlas 'operacion\actual\analisis_completo_guias.csv') -Delimiter ';' -Encoding UTF8)
$fila=@($filas | Where-Object { $_.archivo -eq "mobile/$Envio/original.jpg" })
if ($fila.Count -ne 1 -or $fila[0].numero_transporte -ne 'No encontrado') { throw 'La fila del documento no está como se diagnosticó' }
if (@($filas | Where-Object { $_.numero_transporte -eq $Transporte }).Count) { throw "El transporte $Transporte ya existe: revisar antes de seguir" }
if (@($filas | Where-Object { $_.numero_guia -eq $Guia }).Count -ne 1) { throw "La guía $Guia aparece más de una vez" }
$pag=(Invoke-RestMethod "http://127.0.0.1:$Puerto/json") | Where-Object { $_.type -eq 'page' -and $_.url -match 'atlas_viajes\.html' }
if (!$pag) { throw "Sin ventana principal del Desktop en CDP $Puerto" }
$t=Get-ScheduledTask -TaskName $tareaPull
if ($t.State -eq 'Disabled') { throw 'La tarea PULL ya estaba deshabilitada: revisar antes de seguir' }
Paso "Precondiciones OK: Motor $head, asar C4E48B9B, envío $Envio pendiente, guía $Guia sin transporte, $Transporte libre, CDP $Puerto, PULL $($t.State)"
if ($Confirmo -ne "CONFIRMAR-$Guia-$Transporte") { Paso 'SIMULACION: nada modificado'; return }

Remove-Item -LiteralPath "$real\guardia.fin" -ErrorAction SilentlyContinue
Copy-Item 'C:\Atlas\pruebas\entregas-variantes-ocr-20261124\instalacion\guardia_pull.ps1' "$real\guardia_pull.ps1" -Force
$guardia=Start-Process powershell.exe -WindowStyle Hidden -PassThru -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File',"`"$real\guardia_pull.ps1`"",'-TaskName',"`"$tareaPull`"",'-InstaladorPid',$PID,'-MaxMinutos','30')
$fin=(Get-Date).AddSeconds(20)
while (!(Select-String -LiteralPath "$real\guardia.log" -Pattern "guardia inicio pid=$($guardia.Id)" -Quiet -ErrorAction SilentlyContinue)) {
  if ((Get-Date) -gt $fin) { throw 'La guardia de PULL no confirmó su inicio' }; Start-Sleep -Milliseconds 500 }
Paso "Guardia PULL activa PID=$($guardia.Id)"
$falla=$null
try {
  Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $tareaPull | Out-Null; Paso 'PULL pausado'
  $fin=(Get-Date).AddMinutes(20)
  while ((ProcesosMotor).Count) { if ((Get-Date) -gt $fin) { throw 'Motor ocupado tras 20 min' }; Start-Sleep -Seconds 5 }
  Paso 'Motor libre'
  Respaldo "$real\antes"; Paso "Respaldo antes: $real\antes"
  # Mismo botón que usa la persona: se muestra la tarjeta del envío, se escribe el número y se pulsa «Confirmar viaje».
  $expr=@"
(async()=>{
  await cargarRevisionMobile();
  const i=GUIAS_MOBILE_PENDIENTES.findIndex(e=>e.envio_id==='$Envio');
  if(i<0) return {ok:false,error:'tarjeta del envío no encontrada'};
  indiceGuiaMobileActual=i; pintarGuiaMobileActual();
  const t=document.querySelector('#revision-mobile [data-envio-mobile="$Envio"]');
  if(!t) return {ok:false,error:'tarjeta no visible'};
  t.querySelector('.mobile-transporte').value='$Transporte';
  t.querySelector('.mobile-confirmar').click();
  const s=t.querySelector('.revision-resultado');
  for(let k=0;k<1200&&!(s.textContent||'').trim();k++) await new Promise(r=>setTimeout(r,250));
  return {ok:/^Asociaci.n confirmada\.$/.test((s.textContent||'').trim()), resultado:(s.textContent||'').trim()};
})()
"@
  $r=Eval $expr
  Paso "Resultado del botón: $r"
  $fin=(Get-Date).AddMinutes(5)
  while ((ProcesosMotor).Count) { if ((Get-Date) -gt $fin) { break }; Start-Sleep -Seconds 3 }
  Respaldo "$real\despues"; Paso "Respaldo después: $real\despues"
  if (-not ($r -match '"ok":true')) { throw "La confirmación no terminó bien: $r" }
} catch { Paso "FALLA: $_"; $falla=$_ }
finally {
  for ($i=1; $i -le 3; $i++) { Enable-ScheduledTask -TaskPath $t.TaskPath -TaskName $tareaPull | Out-Null; if ((Get-ScheduledTask -TaskName $tareaPull).State -ne 'Disabled') { break }; Start-Sleep -Seconds 2 }
  Paso "PULL reactivado: $((Get-ScheduledTask -TaskName $tareaPull).State)"
  Set-Content -LiteralPath "$real\guardia.fin" (Get-Date -Format o)
}
if ($falla) { throw $falla }
