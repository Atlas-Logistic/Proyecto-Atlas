# SOLO PRUEBA (CASA): valida actualizar/revertir/verificar_oficina.ps1 sobre una OFICINA SIMULADA y AISLADA.
#   powershell -NoProfile -ExecutionPolicy Bypass -File validar_aislado.ps1 -Base C:\Atlas\pruebas\<carpeta>\sim
# OFICINA simulada: clon del Motor en 230b6af con notas locales en COORDINACION.md, "origin" = repositorio bare local
# con integracion/casa-mbt-identidad-20261204 = bf8012c, copia del Desktop instalado con app.asar 04AB6DD7, copias de
# los datos con SOLO_DATOS_SINTETICOS (raiz publicada + raiz de trabajo P0), tarea programada ficticia en
# \AtlasPruebaOficina\, LOCALAPPDATA/APPDATA/TEMP propios, SIN token ni credenciales y sin red (proxy muerto).
# Nada de produccion se escribe: se comprueba al final (asar, Motor, estado, tareas y procesos reales).
param(
    [Parameter(Mandatory)][string]$Base,
    [string]$MotorReal = 'C:\Atlas\Proyecto-Atlas',
    [string]$DatosReales = 'C:\AtlasTrabajo\Atlas',
    [int]$Puerto = 9655
)
$ErrorActionPreference = 'Stop'
$Base = [IO.Path]::GetFullPath($Base)
if (-not $Base.ToLowerInvariant().StartsWith('c:\atlas\pruebas\')) { throw 'La base debe estar bajo C:\Atlas\pruebas' }
if (Test-Path -LiteralPath $Base) { throw "$Base ya existe: usar una carpeta nueva" }
$kit = Split-Path -Parent $PSScriptRoot
$realLocal = $env:LOCALAPPDATA
$realDesktop = Join-Path $realLocal 'Programs\Atlas Viajes'
$git = (Get-Command git).Source
$resultados = New-Object System.Collections.ArrayList
$evid = Join-Path $Base 'evidencia'
function Sha([string]$r) { (Get-FileHash -LiteralPath $r -Algorithm SHA256).Hash.ToLowerInvariant() }
function G { $p = $ErrorActionPreference; $ErrorActionPreference = 'Continue'; try { $o = & $git @args 2>&1 | ForEach-Object { "$_" } } finally { $ErrorActionPreference = $p }; if ($LASTEXITCODE) { throw "git $($args -join ' '): $o" }; ($o -join "`n").Trim() }
function Caso([string]$nombre, [bool]$ok, [string]$detalle = '') {
    [void]$resultados.Add([ordered]@{ caso = $nombre; ok = $ok; detalle = $detalle })
    Write-Host ("{0} {1} {2}" -f $(if ($ok) { 'OK  ' } else { 'FALLA' }), $nombre, $detalle)
}

# ---------------------------------------------------------------- produccion antes (solo lectura)
$tareasReales = { @(Get-ScheduledTask | Where-Object { $_.TaskPath -notlike '\AtlasPruebaOficina\*' } | ForEach-Object { "$($_.TaskPath)$($_.TaskName)=$($_.State)" }) -join '|' }
$prod = [ordered]@{
    asar = Sha (Join-Path $realDesktop 'resources\app.asar')
    motor = (G -C $MotorReal rev-parse HEAD)
    motorStatus = (G -C $MotorReal status --porcelain --untracked-files=no)
    estadoReal = Test-Path -LiteralPath (Join-Path $realLocal 'Atlas\actualizacion_oficina_mbt_identidad.json')
    tareas = (& $tareasReales)
    desktopPids = (@(Get-Process -Name 'Atlas Viajes' -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$realDesktop*" } | ForEach-Object Id | Sort-Object) -join ',')
}
if ($prod.estadoReal) { throw 'Produccion ya tiene un estado de actualizacion OFICINA: no se esperaba en CASA' }

# ---------------------------------------------------------------- OFICINA simulada
New-Item -ItemType Directory -Path $Base, $evid, "$Base\temp", "$Base\roaming", "$Base\userdata" -Force | Out-Null
$motor = Join-Path $Base 'Proyecto-Atlas-Estable'
$origen = Join-Path $Base 'origen.git'
$local = Join-Path $Base 'local'
$desk = Join-Path $local 'Programs\Atlas Viajes'
$publicada = Join-Path $Base 'Unidad\Atlas'
$trabajo = Join-Path $Base 'AtlasTrabajo\Atlas'
$m = Get-Content -LiteralPath (Join-Path $kit 'manifiesto.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$base230 = $m.motor_base_verificado; $destino = $m.motor_destino
[void](G clone --quiet --bare --shared $MotorReal $origen)
[void](G -C $origen update-ref "refs/heads/$($m.motor_rama_destino)" $destino)
[void](G clone --quiet --shared --no-checkout $MotorReal $motor)
[void](G -C $motor remote set-url origin $origen)
[void](G -C $motor checkout --quiet -b oficina/p0-20261202 $base230)
cmd /c mklink /J "$motor\.venv" "$MotorReal\.venv" | Out-Null
$notas = "`r`n`r`n## Nota local OFICINA (SIMULADA, sin commit)`r`n`r`nLinea agregada al final para comprobar que se conserva.`r`n"  # CRLF como el checkout con core.autocrlf=true
[IO.File]::AppendAllText((Join-Path $motor 'COORDINACION.md'), $notas, (New-Object Text.UTF8Encoding($false)))
$coordAntes = [IO.File]::ReadAllText((Join-Path $motor 'COORDINACION.md'))

New-Item -ItemType Directory -Path "$local\Atlas", $desk -Force | Out-Null
Get-ChildItem -LiteralPath $realDesktop -Force | Where-Object { $_.Name -ne 'resources' } | Copy-Item -Destination $desk -Recurse
New-Item -ItemType Directory -Path "$desk\resources" | Out-Null
Get-ChildItem -LiteralPath "$realDesktop\resources" -Force | Where-Object { $_.Name -notlike 'app.asar*' } | Copy-Item -Destination "$desk\resources" -Recurse
Copy-Item -LiteralPath "$realDesktop\resources\app.asar.unpacked" -Destination "$desk\resources" -Recurse
Copy-Item -LiteralPath "$realDesktop\resources\app.asar.antes-casa-consolidada-20261203" -Destination "$desk\resources\app.asar"
$asar04 = Sha "$desk\resources\app.asar"
if ($asar04 -notlike '04ab6dd7*') { throw "copia del asar no es 04AB6DD7: $asar04" }

foreach ($raiz in $publicada, $trabajo) {
    New-Item -ItemType Directory -Path "$raiz\operacion", "$raiz\reportes\vigentes", "$raiz\temp" -Force | Out-Null
    Copy-Item -LiteralPath "$DatosReales\catalogos_privados" -Destination $raiz -Recurse
    Copy-Item -LiteralPath "$DatosReales\operacion\actual" -Destination "$raiz\operacion" -Recurse
    $vig = (Get-Content -LiteralPath "$DatosReales\operacion\actual\estado_operacion.json" -Raw -Encoding UTF8 | ConvertFrom-Json).reporte_vigente
    Copy-Item -LiteralPath (Join-Path $DatosReales $vig) -Destination (Join-Path $raiz 'reportes\vigentes') -Recurse
    Copy-Item -LiteralPath "$DatosReales\reportes\vigentes\publicacion.json" -Destination "$raiz\reportes\vigentes"
    Set-Content -LiteralPath "$raiz\SOLO_DATOS_SINTETICOS" -Value 'Copia AISLADA para validar la actualizacion acumulada de OFICINA (nunca produccion).'
    if (Test-Path "$raiz\catalogos_privados\desktop_usuarios.json") { throw 'los datos copiados ya tienen registro de usuarios' }
}
$py = Join-Path $motor '.venv\Scripts\python.exe'
$cfgOperacion = Join-Path $local 'Atlas\desktop_operacion.json'
@{ habilitada = $true; autorizada = $true; proyecto = $motor; python = $py; raiz = $publicada; equipo = 'OFICINA-SIMULADA'; machine_guid = '00000000-0000-0000-0000-0000000f1c1a' } | ConvertTo-Json | Set-Content -LiteralPath $cfgOperacion -Encoding ASCII
@{ raiz_trabajo = $trabajo; raiz_publicada = $publicada } | ConvertTo-Json | Set-Content -LiteralPath "$local\Atlas\raiz_publicada.json" -Encoding ASCII
Set-Content -LiteralPath "$local\Atlas\escritor_operativo_id.txt" -Value 'pc-simulada-oficina' -Encoding ASCII -NoNewline
@{ carpetaProyectoPython = $motor; carpetaReportes = "$publicada\reportes"; carpetaCatalogos = "$publicada\catalogos_privados" } | ConvertTo-Json | Set-Content -LiteralPath "$Base\userdata\config_usuario.json" -Encoding ASCII
@{ carpetaProyectoPython = $motor } | ConvertTo-Json | Set-Content -LiteralPath "$Base\config.json" -Encoding ASCII

# Tarea programada ficticia (PULL simulado): corre cada minuto un cmd que termina con 0.
$tPath = '\AtlasPruebaOficina\'; $tName = 'PULL simulado'
Unregister-ScheduledTask -TaskPath $tPath -TaskName $tName -Confirm:$false -ErrorAction SilentlyContinue
$trig = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1) -RepetitionDuration (New-TimeSpan -Hours 3)
Register-ScheduledTask -TaskPath $tPath -TaskName $tName -Action (New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c exit 0') -Trigger $trig | Out-Null
try {

# Entorno aislado para todo proceso hijo (scripts del kit, Motor, Desktop): sin credenciales ni rutas reales.
Get-ChildItem Env: | Where-Object { $_.Name -match '(?i)TOKEN|SECRET|API_KEY|CREDENTIAL|PASSWORD|^ATLAS_|^ELECTRON_|^OPENROUTE|^GOOGLE_|^CLOUDFLARE|^NODE_OPTIONS$|PROXY$' } | ForEach-Object { Remove-Item "Env:$($_.Name)" }
$env:LOCALAPPDATA = $local; $env:APPDATA = "$Base\roaming"; $env:TEMP = "$Base\temp"; $env:TMP = "$Base\temp"
$env:ATLAS_DATA_DIR = $publicada; $env:ATLAS_USER_DATA_PATH = "$Base\userdata"; $env:ATLAS_CONFIG_PATH = "$Base\config.json"
$env:ATLAS_OPERACION_CONFIG = $cfgOperacion; $env:ATLAS_PYTHON = $py; $env:ATLAS_DISABLE_UPDATER = '1'
$env:HTTP_PROXY = 'http://127.0.0.1:9'; $env:HTTPS_PROXY = 'http://127.0.0.1:9'; $env:NO_PROXY = '127.0.0.1,localhost'

$comun = @('-FiltroTareas', '^\\AtlasPruebaOficina\\', '-PuertoVerificacion', "$Puerto")
function Correr([string]$script, [string[]]$extra, [string]$etiqueta) {
    $salida = Join-Path $evid "$etiqueta.txt"
    $p = Start-Process powershell.exe -ArgumentList (@('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$(Join-Path $kit $script)`"") + $extra) `
        -NoNewWindow -PassThru -RedirectStandardOutput $salida -RedirectStandardError "$salida.err"
    $null = $p.Handle; $p.WaitForExit()  # Handle: sin el, ExitCode queda vacio en PS 5.1; sin -Wait: en PS 5.1 -Wait espera tambien al Desktop que el kit reabre
    $texto = (Get-Content -LiteralPath $salida -Raw) + (Get-Content -LiteralPath "$salida.err" -Raw)
    [pscustomobject]@{ codigo = $p.ExitCode; texto = $texto }
}
function Estado {
    [ordered]@{ motor = (G -C $motor rev-parse HEAD); asar = (Sha "$desk\resources\app.asar"); coord = [IO.File]::ReadAllText((Join-Path $motor 'COORDINACION.md'))
        tarea = (Get-ScheduledTask -TaskPath $tPath -TaskName $tName).State; datos = (Get-ChildItem "$trabajo\operacion\actual" -File | ForEach-Object { "$($_.Name)=$(Sha $_.FullName)" }) -join '|'
        sucio = (G -C $motor status --porcelain --untracked-files=no) }
}
function CerrarSim { Get-Process -Name 'Atlas Viajes' -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$desk*" } | Stop-Process -Force; Start-Sleep -Seconds 2 }
$inicial = Estado
$datos0 = $inicial.datos
Caso 'preparacion' ($inicial.motor -eq $base230 -and $inicial.asar -like '04ab6dd7*' -and $inicial.coord.EndsWith($notas)) "Motor $($inicial.motor.Substring(0,7)), asar 04AB6DD7, notas locales en COORDINACION.md"

# ---------------------------------------------------------------- reconstruccion del asar
foreach ($par in @(@('04AB6DD7', "$desk\resources\app.asar"), @('A6CE4580', "$realDesktop\resources\app.asar.antes-p1-ficha-materiales-20261204"), @('BECDFEC4', "$realDesktop\resources\app.asar.antes-mbt-identidad-20261204"))) {
    $copia = Join-Path $Base "temp\entrada-$($par[0]).asar"; Copy-Item -LiteralPath $par[1] -Destination $copia
    $o = & $py -I -B (Join-Path $kit 'reconstruir_asar.py') --entrada $copia --salida "$copia.salida" 2>&1 | Out-String
    Caso "reconstruir desde $($par[0])" ((Test-Path "$copia.salida") -and (Sha "$copia.salida") -eq $m.asar_salida_sha256 -and (Sha $copia) -eq (Sha $par[1])) ($o.Trim() -replace '"candidato".*$', '')
    Remove-Item "$copia.salida", $copia
}
$copia = Join-Path $Base 'temp\entrada-E2C7E61B.asar'; Copy-Item "$realDesktop\resources\app.asar.antes-p0-20261127-133053" $copia
$o = & $py -I -B (Join-Path $kit 'reconstruir_asar.py') --entrada $copia --salida "$copia.salida" 2>&1 | Out-String
Caso 'entrada no admitida (E2C7E61B) rechazada' ($LASTEXITCODE -eq 2 -and -not (Test-Path "$copia.salida") -and $o -match 'ENTRADA_NO_ADMITIDA') ''
Remove-Item $copia
$kitAlterado = Join-Path $Base 'temp\kit-alterado'; Copy-Item -LiteralPath $kit -Destination $kitAlterado -Recurse
$blob = Get-ChildItem "$kitAlterado\contenidos" | Select-Object -First 1; $b = [IO.File]::ReadAllBytes($blob.FullName); $b[0] = $b[0] -bxor 1; [IO.File]::WriteAllBytes($blob.FullName, $b)
$copia = Join-Path $Base 'temp\entrada.asar'; Copy-Item "$desk\resources\app.asar" $copia
$o = & $py -I -B "$kitAlterado\reconstruir_asar.py" --entrada $copia --salida "$copia.salida" 2>&1 | Out-String
Caso 'contenido del kit alterado rechazado' ($LASTEXITCODE -eq 2 -and -not (Test-Path "$copia.salida")) ($o.Trim())
Remove-Item -Recurse $kitAlterado, $copia

# ---------------------------------------------------------------- simulacion y frase
$r = Correr 'actualizar_oficina.ps1' $comun 'simulacion'
$e = Estado
Caso 'simulacion sin cambios' ($r.codigo -eq 0 -and $r.texto -match 'SIMULACION terminada' -and $r.texto -match 'Candidato reconstruido y verificado: A47EE184' -and "$($e.motor)$($e.asar)$($e.coord)$($e.datos)" -eq "$($inicial.motor)$($inicial.asar)$($inicial.coord)$($inicial.datos)") "codigo $($r.codigo)"
$r = Correr 'actualizar_oficina.ps1' ($comun + @('-Aplicar', '-Confirmo', 'OTRA')) 'frase-incorrecta'
$e = Estado
Caso 'frase incorrecta rechazada' ($r.codigo -ne 0 -and $r.texto -match 'Frase de confirmacion incorrecta' -and $e.motor -eq $base230 -and $e.asar -eq $inicial.asar) ''

# ---------------------------------------------------------------- guardas
$cfg = Get-Content $cfgOperacion -Raw | ConvertFrom-Json; $cfg.machine_guid = '0fb5d7fa-4e1a-44ed-b103-2b8f9e189150'; $cfg | ConvertTo-Json | Set-Content $cfgOperacion -Encoding ASCII
$r = Correr 'actualizar_oficina.ps1' $comun 'guarda-casa'
Caso 'guarda: se niega en CASA' ($r.codigo -ne 0 -and $r.texto -match 'Este equipo es CASA') ''
$cfg.machine_guid = '00000000-0000-0000-0000-0000000f1c1a'; $cfg | ConvertTo-Json | Set-Content $cfgOperacion -Encoding ASCII
$reg = "$publicada\catalogos_privados\desktop_usuarios.json"
'{"version":1,"empresa_id":"mbt","exigir_identidad":true,"usuarios":[]}' | Set-Content $reg -Encoding ASCII
$r = Correr 'actualizar_oficina.ps1' $comun 'guarda-identidad-activa'
Caso 'guarda: identidad ya activa' ($r.codigo -ne 0 -and $r.texto -match 'identidad ya esta ACTIVA') ''
Remove-Item $reg
$r = Correr 'actualizar_oficina.ps1' ($comun + @('-EscritorEsperado', 'pc-13570755-a42a-4f32-9e7e-de9ede1f3a7b')) 'guarda-escritor'
Caso 'guarda: escritor distinto del esperado' ($r.codigo -ne 0 -and $r.texto -match 'distinto del esperado') ''
[IO.File]::AppendAllText("$motor\atlas_core\__init__.py", "`n# cambio local sin commit`n")
$r = Correr 'actualizar_oficina.ps1' $comun 'guarda-cambios'
Caso 'guarda: cambios sin commit en el Motor' ($r.codigo -ne 0 -and $r.texto -match 'cambios sin commit') ''
[void](G -C $motor checkout -- atlas_core/__init__.py)

# ---------------------------------------------------------------- fallas con restauracion automatica
foreach ($falla in 'imports', 'desktop', 'datos') {
    $r = Correr 'actualizar_oficina.ps1' ($comun + @('-Aplicar', '-Confirmo', 'ACTUALIZAR-OFICINA-MBT-IDENTIDAD', '-PruebaFalla', $falla, '-SinEsperarPull')) "falla-$falla"
    if ($falla -eq 'datos') {
        $f = "$trabajo\operacion\actual\estado_operacion.json"; $t = [IO.File]::ReadAllText($f); [IO.File]::WriteAllText($f, $t.Substring(0, $t.Length - 3), (New-Object Text.UTF8Encoding($false)))
    }
    $e = Estado
    $est = Get-Content "$local\Atlas\actualizacion_oficina_mbt_identidad.json" -Raw | ConvertFrom-Json
    Caso "falla '$falla': todo restaurado" ($r.codigo -ne 0 -and $e.motor -eq $base230 -and $e.asar -eq $inicial.asar -and $e.coord -eq $coordAntes -and $e.tarea -ne 'Disabled' -and $e.datos -eq $datos0 -and $e.sucio -eq $inicial.sucio -and $est.estado -eq 'FALLIDA_RESTAURADA') "estado=$($est.estado) tarea=$($e.tarea) git=[$($e.sucio)] motor=$($e.motor.Substring(0,7)) asar=$($e.asar.Substring(0,8)) coord=$($e.coord -eq $coordAntes) datos=$($e.datos -eq $datos0) codigo=$($r.codigo)"
}

# ---------------------------------------------------------------- actualizacion completa
$r = Correr 'actualizar_oficina.ps1' ($comun + @('-Aplicar', '-Confirmo', 'ACTUALIZAR-OFICINA-MBT-IDENTIDAD')) 'aplicar'
CerrarSim
$e = Estado
$est = Get-Content "$local\Atlas\actualizacion_oficina_mbt_identidad.json" -Raw | ConvertFrom-Json
$verif = Get-ChildItem "$local\Atlas\logs" -Filter 'verificacion-desktop-oficina-*.json' | Where-Object { $_.Extension -eq '.json' } | Sort-Object LastWriteTime | Select-Object -Last 1
$vd = if ($verif) { Get-Content $verif.FullName -Raw | ConvertFrom-Json } else { $null }
Caso 'actualizacion aplicada' ($r.codigo -eq 0 -and $e.motor -eq $destino -and $e.asar -eq $m.asar_salida_sha256 -and $e.tarea -ne 'Disabled' -and $e.datos -eq $datos0 -and $e.sucio -eq $inicial.sucio -and $est.estado -eq 'INSTALADA') "codigo $($r.codigo) estado=$($est.estado)"
Caso 'notas locales de COORDINACION.md conservadas' ($e.coord.EndsWith($notas) -and $e.coord -ne $coordAntes) ''
Caso 'Desktop actualizado verificado por CDP (B1, Revision, Excel, PDF, sin pedir usuario)' ($vd -and $vd.viajes -gt 0 -and $vd.b1.ok -and $vd.revision.ok -and $vd.excel.bytes -gt 5000 -and $vd.pdf -and $vd.pdfCerrada -and -not $vd.accesoVisible -and $vd.soloConsulta -eq $false) ($(if ($vd) { "viajes=$($vd.viajes) b1=$($vd.b1.ms)ms excel=$($vd.excel.bytes)B pdf='$($vd.pdf)'" } else { 'sin json' }))
Caso 'asistente: exigencia inactiva y Desktop admite acceso' ($r.texto -match '"exigir_identidad"\s*:\s*false' -and $r.texto -match '"desktop_instalado_admite_acceso"\s*:\s*true') ''
Caso 'primer ciclo de la tarea PULL tras reactivar' ($r.texto -match 'Primer ciclo PULL tras actualizar: codigo 0') ''
Caso 'sin usuarios creados' (-not (Test-Path "$publicada\catalogos_privados\desktop_usuarios.json") -and -not (Test-Path "$trabajo\catalogos_privados\desktop_usuarios.json")) ''
$r = Correr 'actualizar_oficina.ps1' ($comun + @('-Aplicar', '-Confirmo', 'ACTUALIZAR-OFICINA-MBT-IDENTIDAD')) 'repetir'
Caso 'repetir: nada que hacer' ($r.codigo -eq 0 -and $r.texto -match 'nada que hacer') ''
$r = Correr 'verificar_oficina.ps1' @('-FiltroTareas', '^\\AtlasPruebaOficina\\', '-SinCustodia') 'verificar-actualizada'
Caso 'verificar_oficina: en destino' ($r.codigo -eq 0 -and $r.texto -match 'OFICINA en Motor bf8012c') ''

# ---------------------------------------------------------------- reversion
$reg = "$trabajo\catalogos_privados\desktop_usuarios.json"
'{"version":1,"empresa_id":"mbt","exigir_identidad":true,"usuarios":[]}' | Set-Content $reg -Encoding ASCII
$r = Correr 'revertir_oficina.ps1' @('-Confirmo', 'REVERTIR-OFICINA-MBT-IDENTIDAD', '-FiltroTareas', '^\\AtlasPruebaOficina\\') 'revertir-con-identidad-activa'
Caso 'revertir se niega con identidad activa' ($r.codigo -ne 0 -and $r.texto -match 'Identidad ACTIVA' -and (Estado).motor -eq $destino) ''
Remove-Item $reg
$r = Correr 'revertir_oficina.ps1' @('-FiltroTareas', '^\\AtlasPruebaOficina\\') 'revertir-simulacion'
Caso 'revertir simulacion sin cambios' ($r.codigo -eq 0 -and $r.texto -match 'SIMULACION' -and (Estado).motor -eq $destino) ''
$r = Correr 'revertir_oficina.ps1' @('-Confirmo', 'REVERTIR-OFICINA-MBT-IDENTIDAD', '-SoloDesktop', '-FiltroTareas', '^\\AtlasPruebaOficina\\') 'revertir-solo-desktop'
CerrarSim
$e = Estado
Caso 'revertir solo Desktop' ($r.codigo -eq 0 -and $e.asar -eq $inicial.asar -and $e.motor -eq $destino -and $e.datos -eq $datos0) ''
$r = Correr 'revertir_oficina.ps1' @('-Confirmo', 'REVERTIR-OFICINA-MBT-IDENTIDAD', '-FiltroTareas', '^\\AtlasPruebaOficina\\') 'revertir-todo'
CerrarSim
$e = Estado
$est = Get-Content "$local\Atlas\actualizacion_oficina_mbt_identidad.json" -Raw | ConvertFrom-Json
Caso 'revertir completo: 230b6af + 04AB6DD7, notas y datos intactos' ($r.codigo -eq 0 -and $e.motor -eq $base230 -and $e.asar -eq $inicial.asar -and $e.coord -eq $coordAntes -and $e.datos -eq $datos0 -and $e.tarea -ne 'Disabled' -and $e.sucio -eq $inicial.sucio -and $est.estado -eq 'REVERTIDA') "estado=$($est.estado)"
$r = Correr 'actualizar_oficina.ps1' ($comun + @('-Aplicar', '-Confirmo', 'ACTUALIZAR-OFICINA-MBT-IDENTIDAD', '-SinVerificarDesktop', '-SinEsperarPull')) 'reaplicar'
$e = Estado
Caso 'reaplicar tras revertir' ($r.codigo -eq 0 -and $e.motor -eq $destino -and $e.asar -eq $m.asar_salida_sha256 -and $e.coord.EndsWith($notas)) ''

# ---------------------------------------------------------------- produccion intacta y limpieza
Unregister-ScheduledTask -TaskPath $tPath -TaskName $tName -Confirm:$false
CerrarSim
$env:LOCALAPPDATA = $realLocal
$despues = [ordered]@{
    asar = Sha (Join-Path $realDesktop 'resources\app.asar'); motor = (G -C $MotorReal rev-parse HEAD); motorStatus = (G -C $MotorReal status --porcelain --untracked-files=no)
    estadoReal = Test-Path -LiteralPath (Join-Path $realLocal 'Atlas\actualizacion_oficina_mbt_identidad.json'); tareas = (& $tareasReales)
    desktopPids = (@(Get-Process -Name 'Atlas Viajes' -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$realDesktop*" } | ForEach-Object Id | Sort-Object) -join ',')
}
$difProd = @($prod.Keys | Where-Object { "$($prod[$_])" -ne "$($despues[$_])" })
Caso 'produccion intacta (asar, Motor, estado, tareas, Desktop real)' (-not $difProd.Count) ($difProd -join ', ')
$ok = -not @($resultados | Where-Object { -not $_.ok }).Count
[IO.File]::WriteAllText((Join-Path $evid 'resultado.json'), (@{ fecha = (Get-Date -Format o); ok = $ok; casos = $resultados } | ConvertTo-Json -Depth 5), (New-Object Text.UTF8Encoding($false)))
Write-Host ("RESULTADO: {0}/{1} casos OK" -f @($resultados | Where-Object { $_.ok }).Count, $resultados.Count)
} finally {
    # Siempre: tarea ficticia fuera, Desktop simulado cerrado y el junction .venv retirado SIN tocar el .venv real.
    Unregister-ScheduledTask -TaskPath $tPath -TaskName $tName -Confirm:$false -ErrorAction SilentlyContinue
    Get-Process -Name 'Atlas Viajes' -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$desk*" } | Stop-Process -Force -ErrorAction SilentlyContinue
    if (Test-Path -LiteralPath "$motor\.venv") { cmd /c rmdir "$motor\.venv" | Out-Null }
}
if (-not $ok) { exit 1 }
