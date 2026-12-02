# CASA: P0 informe vigente publicado (Desktop sin viajes). Avance rápido del Motor instalado
# (cccd8ad) al commit corregido, con el PULL pausado, Desktop cerrado y sin
# procesos del Motor en curso. No escribe en Drive ni en datos operacionales.
# Respaldo remoto previo del commit instalado. Tolera SOLO COORDINACION.md
# modificado (notas de los agentes, el commit no lo toca).
param(
    [Parameter(Mandatory)][string]$Commit,
    [string]$Rama = 'fix/p0-informe-publicado-20261202',
    [string]$Esperado = 'cccd8ad122e9e4c44e3606bd59421936957a7315',
    [string]$Motor = 'C:\Atlas\Proyecto-Atlas',
    [switch]$Aplicar
)
. 'C:\Atlas\pruebas\diario-remoto-20261127\motor\scripts\migracion_p0\comun.ps1'
Iniciar-Registro $env:LOCALAPPDATA 'p0_informe_publicado_instalar'
$antes = Git $Motor rev-parse HEAD
Anotar "Motor $Motor en $antes -> $Commit ($(if ($Aplicar) {'APLICAR'} else {'SIMULACION'}))"
if ($antes -ne $Esperado) { throw "Motor instalado $antes distinto del esperado $Esperado." }
$cambios = @((Git $Motor status --porcelain --untracked-files=no) -split "`n" | Where-Object { $_ })
$ajenos = @($cambios | Where-Object { $_ -notmatch 'COORDINACION\.md$' })
if ($ajenos.Count) { throw "Motor con cambios sin commit: $($ajenos -join '; ')" }
# Sólo cuentan el Desktop instalado y los procesos del Motor instalado: los
# arneses de prueba (mundos en C:\Atlas\pruebas o C:\T) usan copias propias.
$desktopInstalado = Join-Path $env:LOCALAPPDATA 'Programs\Atlas Viajes'
function Procesos-MotorInstalado() {
    return @(Procesos-Motor | Where-Object { $_.CommandLine -match ([regex]::Escape($Motor + '\') + '(sincronizar_mobile_cloud|mantener_pendientes_tecnicos|desktop_operacion_cli|b1_operador_cli|actualizar_atlas)') })
}
if (@(Get-Process -Name 'Atlas Viajes' -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($desktopInstalado, [StringComparison]::OrdinalIgnoreCase) }).Count) {
    throw 'Atlas Viajes abierto: cerrar Desktop antes de instalar.'
}
Ejecutar $Aplicar "respaldo remoto origin/respaldo/antes-informe-publicado-casa-20261202 = $antes" {
    Git $Motor push --quiet origin "${antes}:refs/heads/respaldo/antes-informe-publicado-casa-20261202" | Out-Null
}
$tareas = @(Tareas-Pull)
Ejecutar $Aplicar "pausar $($tareas.Count) tarea(s) PULL" {
    foreach ($t in $tareas) { Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null; Anotar "Pausada: $($t.TaskName)" }
}
try {
    if ($Aplicar) {
        $limite = (Get-Date).AddMinutes(20)
        while (@(Procesos-MotorInstalado).Count) {
            if ((Get-Date) -gt $limite) { throw 'Proceso del Motor en curso tras 20 minutos.' }
            Start-Sleep -Seconds 5
        }
        Anotar 'Sin procesos del Motor en curso.'
    }
    Ejecutar $Aplicar "fast-forward a $Commit desde origin/$Rama" {
        Git $Motor fetch --quiet origin $Rama | Out-Null
        $remoto = Git $Motor rev-parse FETCH_HEAD
        Git $Motor merge-base --is-ancestor $Commit $remoto | Out-Null
        Git $Motor merge-base --is-ancestor HEAD $Commit | Out-Null
        Git $Motor merge --ff-only --quiet $Commit | Out-Null
        Anotar "Motor en $(Git $Motor rev-parse HEAD)"
    }
} finally {
    Ejecutar $Aplicar 'reactivar las tareas' {
        foreach ($t in $tareas) { Enable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null; Anotar "Reactivada: $($t.TaskName)" }
    }
}
