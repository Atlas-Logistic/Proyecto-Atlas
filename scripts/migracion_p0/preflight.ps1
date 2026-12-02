# Comprobacion previa de la migracion P0, SOLO LECTURA. Codigo 0 = listo.
# Verifica: Motor instalado limpio y en el commit esperado, sin procesos del
# Motor en curso, custodia Cloud alineada (0 distintos), sin diarios abiertos,
# Desktop presente y espacio para la raiz de trabajo.
# La custodia se verifica con verificar_preflight_p0.py y el atlas_core del
# Motor DESTINO (-CodigoVerificador), no con el Motor instalado: uno anterior a
# P0.1 cuenta los diarios como archivos distintos. Excepcion controlada: un
# unico diario ajeno en revision permanente, por ruta exacta y SHA-256 completo
# (-DiarioAceptado / -DiarioAceptadoSha256); cualquier otra diferencia bloquea.
param(
    [Parameter(Mandatory)][string]$Motor,
    [Parameter(Mandatory)][string]$Raiz,              # raiz actual (Drive): G:\Mi unidad\Atlas
    [Parameter(Mandatory)][string]$RaizTrabajo,       # destino local: p. ej. C:\AtlasTrabajo\Atlas
    [string]$CommitEsperado = '',                     # commit instalado antes de migrar
    [string]$LocalAppData = $env:LOCALAPPDATA,
    [string]$DesktopRecursos = (Join-Path $env:LOCALAPPDATA 'Programs\Atlas Viajes\resources'),
    [string]$Python = '',
    [Parameter(Mandatory)][string]$CodigoVerificador, # carpeta con el atlas_core del commit destino
    [string]$DiarioAceptado = '',                     # .atlas_custodia/diarios/<escritor>/<epoca>.json
    [string]$DiarioAceptadoSha256 = ''                # SHA-256 completo de ese diario en Cloud
)
. (Join-Path $PSScriptRoot 'comun.ps1')
Iniciar-Registro $LocalAppData 'migracion_p0_preflight'
$fallas = @()
if (-not $Python) { $Python = Join-Path $Motor '.venv\Scripts\python.exe' }

$head = Git $Motor rev-parse HEAD
Anotar "Motor $Motor en $head"
if ($CommitEsperado -and $head -ne $CommitEsperado) { $fallas += "Motor en $head, se esperaba $CommitEsperado" }
if (Git $Motor status --porcelain --untracked-files=no) { $fallas += 'Motor con cambios sin commit' }
$procesos = @(Procesos-Motor)
if ($procesos.Count) { $fallas += "Procesos del Motor en curso: $($procesos.Count)" }
if (-not (Test-Path -LiteralPath $Raiz)) { $fallas += "Raiz $Raiz no disponible" }
if (Test-Path -LiteralPath $RaizTrabajo) {
    if (@(Get-ChildItem -LiteralPath $RaizTrabajo -Force).Count) { $fallas += "La raiz de trabajo $RaizTrabajo ya existe y no esta vacia" }
}
$unidad = (Split-Path -Qualifier $RaizTrabajo).TrimEnd(':')
$libre = (Get-PSDrive -Name $unidad).Free
Anotar "Espacio libre en ${unidad}: $([math]::Round($libre/1GB,1)) GB"
if ($libre -lt 5GB) { $fallas += 'Menos de 5 GB libres para la raiz de trabajo' }
if (-not (Test-Path -LiteralPath (Join-Path $DesktopRecursos 'app.asar'))) { $fallas += "Desktop sin app.asar en $DesktopRecursos" }
if (-not $env:ATLAS_CLOUD_MOTOR_TOKEN) { $fallas += 'Sin ATLAS_CLOUD_MOTOR_TOKEN: no se puede verificar la custodia' }
else {
    if ([bool]$DiarioAceptado -ne [bool]$DiarioAceptadoSha256) { $fallas += 'Excepcion incompleta: -DiarioAceptado y -DiarioAceptadoSha256 van juntos' }
    if ($DiarioAceptado) { Anotar "Excepcion controlada solicitada: $DiarioAceptado sha256 $DiarioAceptadoSha256" }
    $verificador = Join-Path $PSScriptRoot 'verificar_preflight_p0.py'
    $argumentos = @('-I', '-B', '-X', 'utf8', $verificador, '--codigo', $CodigoVerificador, '--raiz', $Raiz)
    if ($DiarioAceptado) { $argumentos += @('--diario-aceptado', $DiarioAceptado, '--sha256-aceptado', $DiarioAceptadoSha256) }
    $codificacion = [Console]::OutputEncoding
    try {
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
        $v = (& $Python @argumentos 2>$null | Out-String).Trim()
        $codigoVerificador = $LASTEXITCODE
        Anotar "Custodia (verificador $CodigoVerificador): $v"
        $j = $v | ConvertFrom-Json
        foreach ($f in @($j.fallas)) { if ($f) { $fallas += $f } }
        if ($codigoVerificador -ne 0 -or -not $j.listo) {
            if (-not @($j.fallas).Count) { $fallas += "Verificador de custodia termino con codigo $codigoVerificador" }
        } elseif ($j.diario_aceptado) {
            Anotar "Diario en revision permanente aceptado (intacto): $($j.diario_aceptado.ruta) $($j.diario_aceptado.sha256) bloqueos $(@($j.diario_aceptado.bloqueos) -join ',')"
        }
    } catch { $fallas += "Verificacion de custodia fallida: $($_.Exception.Message)" }
    finally { [Console]::OutputEncoding = $codificacion }
}
if ($fallas.Count) { foreach ($f in $fallas) { Anotar "NO LISTO: $f" }; exit 1 }
Anotar 'LISTO para migrar'
exit 0
