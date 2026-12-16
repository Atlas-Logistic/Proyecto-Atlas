# Comun a actualizar_oficina.ps1, revertir_oficina.ps1 y verificar_oficina.ps1 (dot-source).
# OFICINA ya migrada al P0 (02/12): Motor en el repositorio de desktop_operacion.json (Proyecto-Atlas-Estable),
# raiz de trabajo C:\AtlasTrabajo\Atlas y G: como raiz publicada (raiz_publicada.json). Este kit NO migra.
$ErrorActionPreference = 'Stop'
$Kit = $PSScriptRoot
$Manifiesto = Get-Content -LiteralPath (Join-Path $Kit 'manifiesto.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$MotorBase = $Manifiesto.motor_base_verificado
$MotorDestino = $Manifiesto.motor_destino
$RamaDestino = $Manifiesto.motor_rama_destino
$AsarDestino = $Manifiesto.asar_salida_sha256
$GuidCasa = '0fb5d7fa-4e1a-44ed-b103-2b8f9e189150'
$EscritorCasa = 'pc-b7804417-42c3-4be3-b8b1-9ea3db3ec36b'

function Iniciar-Registro([string]$Nombre) {
    $dir = Join-Path $LocalAppData 'Atlas\logs'
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
    $script:Log = Join-Path $dir ("$Nombre-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
}
function Anotar([string]$texto) {
    $linea = "[$(Get-Date -Format 'HH:mm:ss')] $texto"
    if ($script:Log) { Add-Content -LiteralPath $script:Log -Value $linea -Encoding UTF8 }
    Write-Host $linea
}
function Leer-Json([string]$ruta) {
    if (-not (Test-Path -LiteralPath $ruta)) { return $null }
    return (Get-Content -LiteralPath $ruta -Raw -Encoding UTF8 | ConvertFrom-Json)
}
function Escribir-Json([string]$ruta, $objeto) {
    New-Item -ItemType Directory -Path (Split-Path -Parent $ruta) -Force | Out-Null
    $tmp = "$ruta.$PID.tmp"
    [IO.File]::WriteAllText($tmp, ($objeto | ConvertTo-Json -Depth 8), (New-Object Text.UTF8Encoding($false)))
    Move-Item -LiteralPath $tmp -Destination $ruta -Force
}
function Huella([string]$ruta) { (Get-FileHash -LiteralPath $ruta -Algorithm SHA256).Hash.ToLowerInvariant() }
function Corto([string]$h) { if ($h) { $h.Substring(0, [Math]::Min(8, $h.Length)).ToUpperInvariant() } else { '?' } }

# git en PS 5.1: el stderr de un nativo no debe abortar; se juzga por el codigo de salida.
function Git {
    $git = (Get-Command git -ErrorAction SilentlyContinue).Source
    if (-not $git) { $git = 'C:\Program Files\Git\cmd\git.exe' }
    $previa = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { $salida = & $git -C $Motor @args 2>&1 | ForEach-Object { "$_" } }
    finally { $ErrorActionPreference = $previa }
    if ($LASTEXITCODE -ne 0) { throw "git $($args -join ' '): $($salida -join ' ')" }
    return (($salida | Where-Object { $_ -notmatch '^(warning|hint):' }) -join "`n").Trim()
}
function GitOk { try { [void](Git @args); $true } catch { $false } }

# --- Equipo -------------------------------------------------------------------------------------------
function Cargar-Equipo {
    $script:Config = Leer-Json (Join-Path $LocalAppData 'Atlas\desktop_operacion.json')
    if (-not $Config -or -not $Config.proyecto) { throw "Sin $LocalAppData\Atlas\desktop_operacion.json con 'proyecto': no es un equipo Atlas configurado." }
    $script:Motor = [string]$Config.proyecto
    $script:Python = if ($Config.python) { [string]$Config.python } else { Join-Path $Motor '.venv\Scripts\python.exe' }
    if (-not (Test-Path -LiteralPath (Join-Path $Motor '.git'))) { throw "Motor $Motor no es un repositorio git." }
    if (-not (Test-Path -LiteralPath $Python)) { throw "Python del Motor no encontrado: $Python" }
    $raices = Leer-Json (Join-Path $LocalAppData 'Atlas\raiz_publicada.json')
    if (-not $raices -or -not $raices.raiz_trabajo -or -not $raices.raiz_publicada) {
        throw 'Equipo SIN migrar al P0 (falta raiz_publicada.json). Este kit no migra: ver scripts/migracion_p0/OFICINA_PENDIENTE.md.'
    }
    $script:RaizTrabajo = [string]$raices.raiz_trabajo
    $script:RaizPublicada = [string]$raices.raiz_publicada
    foreach ($r in @($RaizTrabajo, $RaizPublicada)) { if (-not (Test-Path -LiteralPath (Join-Path $r 'operacion\actual'))) { throw "Raiz sin operacion\actual: $r" } }
    $script:Sintetico = Test-Path -LiteralPath (Join-Path $RaizTrabajo 'SOLO_DATOS_SINTETICOS')
    $idFile = Join-Path $LocalAppData 'Atlas\escritor_operativo_id.txt'
    $script:Escritor = if (Test-Path -LiteralPath $idFile) { (Get-Content -LiteralPath $idFile -Raw).Trim() } else { '' }
    $guidRegistro = try { (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Cryptography' -Name MachineGuid).MachineGuid } catch { '' }
    $script:EsCasa = ($Config.machine_guid -eq $GuidCasa) -or ($Escritor -eq $EscritorCasa) -or (($guidRegistro -eq $GuidCasa) -and -not $Sintetico)
    $script:Resources = Join-Path $DesktopDir 'resources'
    $script:Asar = Join-Path $Resources 'app.asar'
    $script:Exe = Join-Path $DesktopDir 'Atlas Viajes.exe'
    $script:RutaEstado = Join-Path $LocalAppData 'Atlas\actualizacion_oficina_mbt_identidad.json'
    $script:Registros = @((Join-Path $RaizPublicada 'catalogos_privados\desktop_usuarios.json'), (Join-Path $RaizTrabajo 'catalogos_privados\desktop_usuarios.json'))
}

function Estado-Exigencia {
    foreach ($r in $Registros) {
        $j = Leer-Json $r
        if ($j -and $j.exigir_identidad -eq $true) { return "ACTIVA ($r)" }
    }
    if (@($Registros | Where-Object { Test-Path -LiteralPath $_ }).Count) { return 'registro presente, exigencia inactiva' }
    'sin registro (inactiva)'
}

# --- Procesos y tareas ----------------------------------------------------------------------------------
function Desktop-Abierto {
    @(Get-Process -Name 'Atlas Viajes' -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path -ieq $Exe })
}
function Cerrar-Desktop {
    $abiertos = @(Desktop-Abierto)
    if (-not $abiertos.Count) { return $false }
    $abiertos | Where-Object { $_.MainWindowHandle -ne [IntPtr]::Zero } | ForEach-Object { [void]$_.CloseMainWindow() }
    $limite = (Get-Date).AddSeconds(45)
    while (@(Desktop-Abierto).Count -and (Get-Date) -lt $limite) { Start-Sleep -Milliseconds 500 }
    if (@(Desktop-Abierto).Count) { throw 'Atlas Viajes no se cerro: cerrarlo a mano (sin operaciones en curso) y repetir.' }
    return $true
}
# Solo procesos del Motor de ESTE equipo (linea de comandos con la ruta del repositorio), nunca este script.
function Procesos-Motor {
    $ruta = [regex]::Escape($Motor.TrimEnd('\') + '\')
    @(Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and $_.CommandLine -match $ruta -and $_.Name -match '(?i)^(python|pythonw|powershell|pwsh)' })
}
function Esperar-Motor-Libre([int]$Minutos = 20) {
    $fin = (Get-Date).AddMinutes($Minutos)
    while (@(Procesos-Motor).Count) {
        if ((Get-Date) -gt $fin) { throw "Proceso del Motor en curso tras $Minutos minutos: $((Procesos-Motor | ForEach-Object { $_.ProcessId }) -join ', ')" }
        Start-Sleep -Seconds 5
    }
}
# Mismo criterio que scripts/migracion_p0/comun.ps1 (Tareas-Pull); -FiltroTareas lo restringe (pruebas aisladas).
function Tareas-Atlas {
    if ($SinTareas) { return @() }
    @(Get-ScheduledTask | Where-Object {
        if ($FiltroTareas) { return (($_.TaskPath + $_.TaskName) -match $FiltroTareas) }
        $_.TaskName -match '(?i)atlas.*pull|pull.*atlas|atlas.*mantenimiento' -or
            ($_.Actions.Arguments -join ' ') -match '(?i)pull_cloud|sincronizar_mobile|pull_pc_nuevo|mantenimiento_pendientes'
    })
}
function Esperar-Tareas-Quietas([object[]]$tareas, [int]$Minutos = 20) {
    $fin = (Get-Date).AddMinutes($Minutos)
    foreach ($t in $tareas) {
        while ((Get-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName).State -eq 'Running') {
            if ((Get-Date) -gt $fin) { throw "Tarea $($t.TaskName) sigue en ejecucion tras $Minutos minutos" }
            Start-Sleep -Seconds 5
        }
    }
}

# --- Datos ----------------------------------------------------------------------------------------------
# Lo que NI la actualizacion NI la reversion deben tocar: estado operacional de la raiz de trabajo (solo la
# escribe el Motor de este equipo, detenido durante la ventana) y los registros de usuarios. G: puede cambiar
# por la otra PC via Drive: se informa, no se exige.
function Huellas-Datos {
    $h = [ordered]@{}
    $actual = Join-Path $RaizTrabajo 'operacion\actual'
    foreach ($n in 'analisis_completo_guias.csv', 'decisiones_aplicadas.json', 'decisiones_pendientes.json', 'pendientes_tecnicos.json',
                   'agrupaciones_viaje.json', 'estado_operacion.json', 'eventos_operacionales.json', 'acciones_operacionales.json') {
        $f = Join-Path $actual $n
        $h[$n] = if (Test-Path -LiteralPath $f) { Huella $f } else { 'ausente' }
    }
    foreach ($r in $Registros) { $h["registro:$r"] = if (Test-Path -LiteralPath $r) { Huella $r } else { 'ausente' } }
    $h
}
function Comparar-Huellas($a, $b) { @($a.Keys | Where-Object { "$($a[$_])" -ne "$($b[$_])" }) }

# --- Motor ----------------------------------------------------------------------------------------------
function Cambios-Versionados {
    @((Git status --porcelain --untracked-files=no) -split "`n" | Where-Object { $_ -and $_ -notmatch 'COORDINACION\.md$' })
}
# COORDINACION.md puede llevar notas locales sin commit (agregadas al final) y los commits nuevos tambien lo
# modifican: se respalda, se restaura la version del commit, se mueve HEAD y se reagregan las notas al final.
function Con-Coordinacion-Local([scriptblock]$cambio) {
    $ruta = Join-Path $Motor 'COORDINACION.md'
    if (-not (Test-Path -LiteralPath $ruta)) { & $cambio; return }
    $utf8 = New-Object Text.UTF8Encoding($false)
    $leer = { ([IO.File]::ReadAllText($ruta, $utf8)) -replace "`r`n", "`n" }
    $copia = Join-Path $LocalAppData ('Atlas\COORDINACION.local-' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.md')
    Copy-Item -LiteralPath $ruta -Destination $copia
    $local = & $leer
    [void](Git checkout --quiet -- COORDINACION.md)
    $base = (& $leer).TrimEnd("`n")
    if ($local.TrimEnd("`n") -eq $base) { & $cambio; return }
    if (-not $local.StartsWith($base)) { Copy-Item -LiteralPath $copia -Destination $ruta -Force; throw "COORDINACION.md local no es un agregado al final (copia en $copia): revisar a mano" }
    $extra = $local.Substring($base.Length)
    Anotar "COORDINACION.md con notas locales: respaldado en $copia"
    try { & $cambio }
    finally {
        $nueva = (& $leer).TrimEnd("`n")
        $b = [IO.File]::ReadAllBytes($ruta); $bom = ($b.Length -ge 3 -and $b[0] -eq 0xEF -and $b[1] -eq 0xBB -and $b[2] -eq 0xBF)
        $texto = $nueva + $extra
        # Respeta el fin de linea con que git dejo el archivo (CRLF con core.autocrlf=true)
        if ([IO.File]::ReadAllText($ruta, $utf8).Contains("`r`n")) { $texto = $texto -replace "`n", "`r`n" }
        [IO.File]::WriteAllText($ruta, $texto, (New-Object Text.UTF8Encoding($bom)))
        Anotar 'Notas locales de COORDINACION.md reaplicadas'
    }
}
function Mover-Motor([string]$commit, [string]$rama) {
    Con-Coordinacion-Local {
        if ($rama) {
            $actual = Git rev-parse --abbrev-ref HEAD
            if ($actual -ne $rama) { throw "Motor en la rama $actual, se esperaba $rama" }
            [void](Git reset --keep $commit)
        } else { [void](Git checkout --quiet --detach $commit) }
    }
    if ((Git rev-parse HEAD) -ne $commit) { throw "Motor no quedo en $commit" }
}
function Probar-Imports {
    Push-Location -LiteralPath $Motor
    try {
        $previa = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        $imp = & $Python -B -c "from atlas_core import identidad as i; import activacion_identidad_mbt, usuarios_atlas, desktop_operacion_cli, sincronizar_mobile_cloud, atlas_core.b1_operador; print(i.ROL_ADMIN, all(e in i.CAPACIDADES for e in ('activacion_identidad_mbt.py', 'autorizacion_pull.py', 'actualizar_atlas.py', 'rapidocr_worker.py')))" 2>&1 | ForEach-Object { "$_" }
        $codigo = $LASTEXITCODE; $ErrorActionPreference = $previa
    } finally { Pop-Location }
    if ($codigo -ne 0 -or ($imp | Select-Object -Last 1) -ne 'administrador_empresa True') { throw "Imports del Motor fallan: $($imp -join ' | ')" }
    ($imp | Select-Object -Last 1)
}
# Lectura (no escribe): estado del asistente y custodia. Cada una con su propio limite de tiempo.
function Ejecutar-Python([string[]]$argumentos, [int]$Segundos = 180) {
    $salida = Join-Path $env:TEMP ("atlas-oficina-" + [guid]::NewGuid().ToString('N') + '.txt')
    $p = Start-Process -FilePath $Python -ArgumentList $argumentos -WorkingDirectory $Motor -NoNewWindow -PassThru `
        -RedirectStandardOutput $salida -RedirectStandardError "$salida.err"
    if (-not $p.WaitForExit($Segundos * 1000)) { try { $p.Kill() } catch {}; return "SIN RESPUESTA en $Segundos s" }
    $texto = ((Get-Content -LiteralPath $salida -Raw -ErrorAction SilentlyContinue) + '').Trim()
    if (-not $texto) { $texto = ((Get-Content -LiteralPath "$salida.err" -Raw -ErrorAction SilentlyContinue) + '').Trim() }
    Remove-Item -LiteralPath $salida, "$salida.err" -ErrorAction SilentlyContinue
    "codigo $($p.ExitCode): $texto"
}
function Estado-Asistente { Ejecutar-Python @('-B', '-X', 'utf8', 'activacion_identidad_mbt.py', 'estado', '--desktop-asar', "`"$Asar`"") 120 }
function Custodia([string]$raiz) { Ejecutar-Python @('-B', '-X', 'utf8', '-m', 'atlas_core.estado_confirmado', '--verificar', '--raiz-atlas', "`"$raiz`"") 300 }
