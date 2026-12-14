# Verificacion SOLO LECTURA de CASA antes/despues del mantenimiento de almacenamiento (adaptado del 11/12).
# Escribe un JSON con huellas de datos operacionales, configuracion, credenciales, instalacion vigente,
# recuperacion del kit, custodia (--verificar), identidad (quien-soy), ultimo PULL y espacio libre.
param([Parameter(Mandatory=$true)][string]$Salida)
$ErrorActionPreference = 'Stop'
$LA = $env:LOCALAPPDATA
$cfg = Get-Content -LiteralPath (Join-Path $LA 'Atlas\desktop_operacion.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$Motor = [string]$cfg.proyecto
$Python = if ($cfg.python) { [string]$cfg.python } else { Join-Path $Motor '.venv\Scripts\python.exe' }
$raices = Get-Content -LiteralPath (Join-Path $LA 'Atlas\raiz_publicada.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$RT = [string]$raices.raiz_trabajo; $RP = [string]$raices.raiz_publicada
$Res = Join-Path $LA 'Programs\Atlas Viajes\resources'
function Get-HuellaCorta([string]$p) { if (Test-Path -LiteralPath $p -PathType Leaf) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.Substring(0,16) } else { 'ausente' } }
$h = [ordered]@{}
foreach ($n in 'analisis_completo_guias.csv','decisiones_aplicadas.json','decisiones_pendientes.json','pendientes_tecnicos.json',
               'agrupaciones_viaje.json','estado_operacion.json','eventos_operacionales.json','acciones_operacionales.json') {
    $h["actual:$n"] = Get-HuellaCorta (Join-Path $RT "operacion\actual\$n")
}
foreach ($f in @(
    (Join-Path $LA 'Atlas\desktop_operacion.json'), (Join-Path $LA 'Atlas\raiz_publicada.json'),
    (Join-Path $LA 'Atlas\escritor_operativo_id.txt'), (Join-Path $LA 'Atlas\pull_autorizacion.json'),
    (Join-Path $LA 'Atlas\cache\estado_confirmado\diarios_en_revision.json'),
    (Join-Path $RT 'catalogos_privados\usuarios_mobile.json'), (Join-Path $RT 'catalogos_privados\choferes.json'),
    (Join-Path $RT 'catalogos_privados\vehiculos.json'), (Join-Path $RT 'catalogos_privados\desktop_usuarios.json'),
    (Join-Path $RP 'catalogos_privados\desktop_usuarios.json'),
    (Join-Path $Res 'app.asar'), (Join-Path $Res 'app.asar.unpacked\src\consulta_python.py'),
    (Join-Path $LA 'Programs\Atlas Viajes\config.json'))) { $h["archivo:$f"] = Get-HuellaCorta $f }
# Reversion vigente: kit Desktop (consolidada rutas 11/12) y kit Motor (retencion de reportes 14/12)
$estado = Get-Content -LiteralPath (Join-Path $LA 'Atlas\actualizacion_consolidada_rutas_20261211.json') -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($k in 'asar_original','python_original','asar_recuperacion','python_recuperacion') { $h["kit_desktop:$k"] = Get-HuellaCorta ([string]$estado.$k) }
$motorKit = Get-Content -LiteralPath (Join-Path $LA 'Atlas\actualizacion_retencion_reportes_20261214.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$h['kit_motor:respaldo'] = (@(Get-ChildItem -LiteralPath ([string]$motorKit.respaldo) -Recurse -File -Force | Sort-Object FullName | ForEach-Object { "$($_.FullName)|$($_.Length)|$(Get-HuellaCorta $_.FullName)" }) -join "`n").GetHashCode()
# Conteos de carpetas operacionales (no se exige igualdad en las que el PULL renueva)
$conteos = [ordered]@{}
foreach ($d in @("$RT\datos_privados", "$RT\fichas_digitales", "$RT\backups", "$RT\respaldos", "$RT\catalogos_privados", "$RT\operacion", "$LA\Atlas\cache\estado_confirmado", "$LA\Atlas\acceso")) {
    $conteos[$d] = if (Test-Path -LiteralPath $d) { @(Get-ChildItem -LiteralPath $d -Recurse -File -Force -ErrorAction SilentlyContinue).Count } else { -1 }
}
function Invoke-PyJson([string[]]$a, [int]$s) {
    $o = Join-Path $env:TEMP ('atlas-limpieza-' + [guid]::NewGuid().ToString('N'))
    $prev = @{}; foreach ($k in 'ATLAS_DATA_DIR') { $prev[$k] = $env:ATLAS_DATA_DIR }
    $env:ATLAS_DATA_DIR = $RP
    try {
        $p = Start-Process -FilePath $Python -ArgumentList $a -WorkingDirectory $Motor -NoNewWindow -PassThru -RedirectStandardOutput "$o.out" -RedirectStandardError "$o.err"
        $null = $p.Handle
        if (-not $p.WaitForExit($s * 1000)) { try { $p.Kill() } catch {}; return @{codigo=-1; texto='SIN RESPUESTA'} }
        $t = ((Get-Content -LiteralPath "$o.out" -Raw -ErrorAction SilentlyContinue) + '').Trim()
        $j = $null; foreach ($l in ($t -split "`n" | Select-Object -Last 40)) { if ($l.Trim().StartsWith('{')) { try { $j = $l | ConvertFrom-Json } catch {} } }
        if (-not $j) { try { $j = $t | ConvertFrom-Json } catch {} }
        return @{codigo=$p.ExitCode; json=$j; texto=$t.Substring(0,[Math]::Min(400,$t.Length))}
    } finally { $env:ATLAS_DATA_DIR = $prev['ATLAS_DATA_DIR']; Remove-Item -LiteralPath "$o.out","$o.err" -ErrorAction SilentlyContinue }
}
if (-not $env:ATLAS_CLOUD_MOTOR_TOKEN) { $env:ATLAS_CLOUD_MOTOR_TOKEN = [Environment]::GetEnvironmentVariable('ATLAS_CLOUD_MOTOR_TOKEN','User') }
$c = Invoke-PyJson @('-B','-X','utf8','-m','atlas_core.estado_confirmado','--verificar','--raiz-atlas',"`"$RT`"") 600
$q = Invoke-PyJson @('-B','-X','utf8','usuarios_atlas.py','quien-soy') 120
$logs = Join-Path $LA 'Atlas\logs\pull_ciclos'
$pulls = @(Get-ChildItem -LiteralPath $logs -File -Filter 'pull_*.log' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 3)
$ultimos = @($pulls | ForEach-Object { $fin = (Get-Content -LiteralPath $_.FullName -Tail 15 | Select-String -Pattern 'FIN|CEDIDO' | Select-Object -Last 1); "$($_.Name) $($_.LastWriteTime.ToString('HH:mm:ss')) $fin" })
$git = (& git -C $Motor rev-parse HEAD) + ' ' + ((& git -C $Motor status --porcelain --untracked-files=no) -join ';')
$r = [ordered]@{
    momento = (Get-Date).ToString('s'); libre_c_gb = [math]::Round((Get-PSDrive C).Free/1GB,2)
    motor = $git; desktop_procesos = @(Get-Process -Name 'Atlas Viajes' -ErrorAction SilentlyContinue).Count
    custodia = @{codigo=$c.codigo; version=$c.json.version; archivos=$c.json.archivos; distintos=$c.json.distintos; diarios_abiertos=@($c.json.diarios_abiertos); texto=$(if ($c.json) { '' } else { $c.texto })}
    quien_soy = @{codigo=$q.codigo; resultado=$q.json.codigo}
    pull = $ultimos; huellas = $h; conteos = $conteos
}
[IO.File]::WriteAllText($Salida, ($r | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding($false)))
$r | ConvertTo-Json -Depth 3 | Select-Object -First 40


