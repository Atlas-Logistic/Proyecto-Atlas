# Abre el Desktop INSTALADO (igual que el lanzador: sin ATLAS_DATA_DIR), verifica por
# CDP si cargó solo el informe vigente y lo cierra limpio: espera a que no haya un
# proceso del Motor lanzado por Desktop y cierra la ventana (nunca mata procesos).
param([Parameter(Mandatory)][string]$Etiqueta, [int]$Puerto = 9333)
$ErrorActionPreference = 'Stop'
$dir = 'C:\Atlas\pruebas\p0-informe-publicado-20261202\evidencia'
New-Item -ItemType Directory -Force $dir | Out-Null
$exe = Join-Path $env:LOCALAPPDATA 'Programs\Atlas Viajes\Atlas Viajes.exe'
if (@(Get-Process -Name 'Atlas Viajes' -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }).Count) { throw 'Atlas Viajes INSTALADO ya está abierto.' }
Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
Remove-Item Env:ATLAS_DATA_DIR -ErrorAction SilentlyContinue
$p = Start-Process -FilePath $exe -ArgumentList "--remote-debugging-port=$Puerto" -PassThru
"$(Get-Date -Format o) abierto pid $($p.Id)"
& node C:\Atlas\pruebas\p0-informe-publicado-20261202\verificar_carga.js $Puerto (Join-Path $dir "$Etiqueta.json")
$codigo = $LASTEXITCODE
function Motor-Desktop { @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match 'desktop_operacion_cli' -and $_.CommandLine -match [regex]::Escape('C:\Atlas\Proyecto-Atlas') }) }
$limite = (Get-Date).AddMinutes(10)
while ((Motor-Desktop).Count -and (Get-Date) -lt $limite) { Start-Sleep -Seconds 3 }
if ((Motor-Desktop).Count) { "AVISO: Motor de Desktop sigue en curso; Desktop queda ABIERTO"; exit $codigo }
Start-Sleep -Seconds 3
$cerrar = "const ws=new WebSocket((await (await fetch('http://127.0.0.1:$Puerto/json')).json()).find(o=>o.type==='page'&&/atlas_viajes/.test(o.url)).webSocketDebuggerUrl);await new Promise(r=>ws.onopen=r);ws.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression:'window.close()'}}));await new Promise(r=>setTimeout(r,1500));process.exit(0)"
& node --input-type=module -e $cerrar
$p.WaitForExit(60000) | Out-Null
"$(Get-Date -Format o) cerrado: $($p.HasExited) codigo_verificacion $codigo"
exit $codigo
