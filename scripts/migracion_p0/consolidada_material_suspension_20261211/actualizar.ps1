# Consolidada 11/12/2026 (CASA u OFICINA): Motor integracion/consolidada-material-suspension-20261211 (ce969ed =
# a0b4d93 tarjetas 9e55071 + suspension dd656c2, + materiales bb32a61) + Desktop e9632bc (asar 504A0387).
# Mecanismo del kit casa_consolidada_20261210 (OFICINA consolidada 26eb583) sin cambios: precondiciones en la ventana
# (PULL quieto con progreso y ultimo ciclo FIN 0, sin pendientes, custodia 0 + 9145 exacto), Motor, compuerta del
# Motor (identidad + codigo de las tres correcciones + custodia con el Motor nuevo) y recien entonces Desktop.
# Base exacta = recuperacion: CASA 98aaf4c + 2A74D1FB; OFICINA 5e5bef1 + 2A74D1FB. Solo actua con -Aplicar.
param(
 [Parameter(Mandatory=$true)][ValidateSet('CASA','OFICINA')][string]$Equipo,
 [ValidateSet('Actualizar','Revertir','Recuperar')][string]$Operacion='Actualizar',
 [string]$Paquete='', [string]$PaqueteRecuperacion='', [switch]$Aplicar, [string]$Confirmo='',
 [string]$LocalAppData=$env:LOCALAPPDATA, [string]$DesktopDir='',
 [switch]$SinTareas, [string]$FiltroTareas='', [switch]$SinCloud,
 [ValidateSet('','despues_motor','compuerta_motor','despues_asar','recuperacion','fallar_recuperacion')][string]$PruebaFalla='',
 [int]$MinutosSinProgreso=15, [int]$MinutosMaximos=90
)
$ErrorActionPreference='Stop'
if (-not $DesktopDir) { $DesktopDir=Join-Path $LocalAppData 'Programs\Atlas Viajes' }
$propio=$PSScriptRoot
. (Join-Path (Split-Path $propio -Parent) 'oficina_acumulada\comun_oficina.ps1')
Iniciar-Registro "kit-consolidada-material-suspension-$($Equipo.ToLower())"
Cargar-Equipo
$lockPath=Join-Path $LocalAppData 'Atlas\actualizacion_consolidada_material_suspension_20261211.lock'
try { $script:bloqueo=[IO.File]::Open($lockPath,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None) } catch { throw 'Ya hay una actualizacion consolidada en curso' }
if (($SinTareas -or $FiltroTareas -or $PruebaFalla -or $SinCloud) -and -not $Sintetico) { throw 'Opciones de prueba requieren SOLO_DATOS_SINTETICOS' }
if (-not $Sintetico) {
 if ($Equipo -eq 'CASA') {
  if (-not $EsCasa) { throw 'Se pidio -Equipo CASA pero este equipo no es CASA' }
  if ($Escritor -ne $EscritorCasa) { throw 'Escritor CASA no coincide' }
 } else {
  if ($EsCasa) { throw 'Se pidio -Equipo OFICINA pero este equipo es CASA' }
  if ($Escritor -ne $EscritorOficina) { throw 'Escritor OFICINA no coincide' }
 }
}
$EscritorOficina='pc-13570755-a42a-4f32-9e7e-de9ede1f3a7b'
if ($Equipo -eq 'CASA') {
 $MotorViejo='98aaf4c26f25e18312b315e361923dfe7bf9e3bc'  # base CASA = recuperacion (instalada 10/12 17:01)
 $RamaBueno='integracion/casa-destinos-lote-cache-20261210'; $PublicadoBueno='98aaf4c26f25e18312b315e361923dfe7bf9e3bc'
} else {
 $MotorViejo='5e5bef1f659bbf931422c3aff906a0d27568a2db'  # base OFICINA = recuperacion
 $RamaBueno='integracion/consolidacion-motor-desktop-20261210'; $PublicadoBueno='6ab267e68f0d70084632bc6b2ac4e5b179c8b31d'
}
$MotorBueno=$MotorViejo
$MotorNuevo='ce969ede64ab7c915f2bc01cb55bab9b75fd5994'
$MotorPublicado='ce969ede64ab7c915f2bc01cb55bab9b75fd5994'
$RamaRemota='integracion/consolidada-material-suspension-20261211'
$AsarViejo='2a74d1fb555d9648ddade442dd701acd6fa76f9adf6c956806690268aff4852e'
$PyViejo='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$AsarNuevo='504a0387e913e002a9c5676250a7d8cbd2622a253cb19e1fd0593efb7c091feb'
$PyNuevo='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$AsarBueno='2a74d1fb555d9648ddade442dd701acd6fa76f9adf6c956806690268aff4852e'
$PyBueno='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$ZipHash='ccd6cbdffcfc6a9d4b41dcdc8fdb9486cb9d278e6cbdea2386cd26c6d045bbd3'
$ZipRecHash='3634bf48d56968b503db5684704071aa8f3afb5ed21dd8260b89359afb56829f'
$MB=$MotorBueno.Substring(0,7)
$Diario9145='.atlas_custodia/diarios/pc-b7804417-42c3-4be3-b8b1-9ea3db3ec36b/9145.json'
$Sha9145='8874c5256c1a81224722096227c4a08061ecdb4c08d6ab410d6d3842f0ced756'
$Unpacked=Join-Path $Resources 'app.asar.unpacked\src\consulta_python.py'
$Estado=Join-Path $LocalAppData 'Atlas\actualizacion_consolidada_material_suspension_20261211.json'
$CacheCustodia=Join-Path $LocalAppData 'Atlas\cache\estado_confirmado'
$Confirmacion='ACTUALIZAR-CONSOLIDADA-MATERIAL-SUSPENSION'
$ConfirmacionRecuperar='RECUPERAR-CONSOLIDADA-MATERIAL-SUSPENSION'

function Exigir-Huella($p,$h) { if (-not (Test-Path -LiteralPath $p -PathType Leaf) -or (Huella $p) -ne $h) { throw "Archivo ausente o huella incorrecta: $p" } }
function Identidad-Activa {
 foreach($r in $Registros) { $j=Leer-Json $r; if (-not $j -or $j.empresa_id -ne 'mbt' -or $j.exigir_identidad -ne $true) { throw 'Identidad MBT no verificable o no activa en ambas raices' } }
 if ((Huella $Registros[0]) -ne (Huella $Registros[1])) { throw 'Registros de identidad difieren entre raices' }
}
function Huellas-Kit {
 $h=Huellas-Datos
 $archivos=@(
  (Join-Path $LocalAppData 'Atlas\desktop_operacion.json'),
  (Join-Path $LocalAppData 'Atlas\raiz_publicada.json'),
  (Join-Path $LocalAppData 'Atlas\escritor_operativo_id.txt'),
  (Join-Path $LocalAppData 'Atlas\pull_autorizacion.json'),
  (Join-Path $CacheCustodia 'diarios_en_revision.json'),
  (Join-Path $RaizTrabajo 'catalogos_privados\usuarios_mobile.json'),
  (Join-Path $RaizTrabajo 'catalogos_privados\choferes.json'),
  (Join-Path $RaizTrabajo 'catalogos_privados\vehiculos.json'),
  (Join-Path (Split-Path $RaizPublicada -Parent) 'Atlas_plataforma\usuarios_plataforma.json'),
  (Join-Path $DesktopDir 'config.json')
 )
 foreach($f in $archivos) { $h["config:$f"]=if(Test-Path -LiteralPath $f -PathType Leaf){Huella $f}else{'ausente'} }
 return $h
}
function Copiar-Verificado($origen,$destino,$hash) {
 Exigir-Huella $origen $hash
 $temp="$destino.consolidada-ms-$PID.tmp"
 Copy-Item -LiteralPath $origen -Destination $temp -Force
 Exigir-Huella $temp $hash
 Move-Item -LiteralPath $temp -Destination $destino -Force
 Exigir-Huella $destino $hash
}
function Confirmar-Recuperacion($e) {
 Exigir-Huella $e.asar_recuperacion $AsarBueno
 Exigir-Huella $e.python_recuperacion $PyBueno
 if ((Git rev-parse "$MotorBueno^{commit}") -ne $MotorBueno) { throw "Motor de recuperacion $MB no disponible" }
}
function Recuperar-Compatible($e) {
 Confirmar-Recuperacion $e
 if ($PruebaFalla -in @('recuperacion','fallar_recuperacion')) { throw 'PRUEBA: falla de recuperacion' }
 # Pareja compatible con identidad activa: la base exacta del equipo (Motor $MotorBueno + Desktop 2A74D1FB).
 Mover-Motor $MotorBueno $e.rama
 Copiar-Verificado $e.python_recuperacion $Unpacked $PyBueno
 Copiar-Verificado $e.asar_recuperacion $Asar $AsarBueno
 if ((Git rev-parse HEAD) -ne $MotorBueno) { throw 'Motor de recuperacion incorrecto' }
 Identidad-Activa
}
function Mantener-Pausadas($e) {
 foreach($t in $e.tareas) { if (-not $SinTareas) { try { Disable-ScheduledTask -TaskPath $t.ruta -TaskName $t.nombre | Out-Null } catch { Anotar "ERROR al pausar tarea: $($t.nombre)" } } }
}
function Reanudar-Tareas($e) {
 foreach($t in $e.tareas) {
  if (-not $SinTareas) { Enable-ScheduledTask -TaskPath $t.ruta -TaskName $t.nombre | Out-Null; if ((Get-ScheduledTask -TaskPath $t.ruta -TaskName $t.nombre).State -eq 'Disabled') { throw "No se pudo reactivar tarea $($t.nombre)" } }
 }
}
# Senal de avance del PULL: log del ciclo, avance de alineacion, reintentos y envios restaurados.
function Firma-Progreso {
 $partes=@()
 $logs=Join-Path $LocalAppData 'Atlas\logs\pull_ciclos'
 $ultimo=Get-ChildItem -LiteralPath $logs -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
 if ($ultimo) { $partes+="$($ultimo.Name):$($ultimo.Length):$($ultimo.LastWriteTimeUtc.Ticks)" }
 foreach($f in @((Join-Path $CacheCustodia 'alineacion_progreso.json'),(Join-Path $CacheCustodia 'reintentos_cloud.jsonl'))) {
  $i=Get-Item -LiteralPath $f -ErrorAction SilentlyContinue; if ($i) { $partes+="$($i.Name):$($i.Length):$($i.LastWriteTimeUtc.Ticks)" }
 }
 $envios=Get-Item -LiteralPath (Join-Path $RaizTrabajo 'operacion\mobile\envios') -ErrorAction SilentlyContinue
 if ($envios) { $partes+="envios:$($envios.LastWriteTimeUtc.Ticks)" }
 $partes -join '|'
}
# Espera a que el PULL y el Motor terminen. Una espera larga NO es bloqueo mientras haya avance:
# solo se aborta tras $MinutosSinProgreso sin ninguna senal nueva, o al superar $MinutosMaximos.
function Esperar-Quieto($tareas) {
 $inicio=Get-Date; $firma=Firma-Progreso; $ultimoAvance=Get-Date; $aviso=Get-Date
 while ($true) {
  $corriendo=@($tareas | Where-Object { (Get-ScheduledTask -TaskPath $_.TaskPath -TaskName $_.TaskName).State -eq 'Running' })
  $procesos=@(Procesos-Motor)
  if (-not $corriendo.Count -and -not $procesos.Count) { return }
  $nueva=Firma-Progreso
  if ($nueva -ne $firma) { $firma=$nueva; $ultimoAvance=Get-Date }
  if (((Get-Date)-$aviso).TotalSeconds -ge 60) { $aviso=Get-Date; Anotar "Esperando PULL/Motor ($($corriendo.Count) tarea(s), $($procesos.Count) proceso(s)); ultimo avance hace $([int]((Get-Date)-$ultimoAvance).TotalSeconds) s" }
  if (((Get-Date)-$ultimoAvance).TotalMinutes -ge $MinutosSinProgreso) { throw "PULL sin progreso durante $MinutosSinProgreso min: diagnosticar por el procedimiento operativo (no terminar procesos desde el kit)" }
  if (((Get-Date)-$inicio).TotalMinutes -ge $MinutosMaximos) { throw "PULL sigue avanzando tras $MinutosMaximos min: reintentar mas tarde" }
  Start-Sleep -Seconds 10
 }
}
function Sin-Pendientes {
 foreach($n in 'pendiente.json','publicacion_pendiente.json') { if (Test-Path -LiteralPath (Join-Path $CacheCustodia $n)) { throw "Operacion pendiente de custodia: $n (dejar que el PULL la cierre)" } }
}
function Token-Cloud {
 if (-not $env:ATLAS_CLOUD_MOTOR_TOKEN) { $env:ATLAS_CLOUD_MOTOR_TOKEN=[Environment]::GetEnvironmentVariable('ATLAS_CLOUD_MOTOR_TOKEN','User') }
 if (-not $env:ATLAS_CLOUD_MOTOR_TOKEN) { throw 'Sin ATLAS_CLOUD_MOTOR_TOKEN: no se puede verificar la custodia' }
}
# Proceso Python con limite de tiempo; devuelve @{codigo; json} con la ultima linea JSON de stdout.
function Python-Json([string[]]$argumentos, [int]$Segundos, [hashtable]$Entorno=@{}) {
 $salida=Join-Path $env:TEMP ('atlas-consolidada-ms-' + [guid]::NewGuid().ToString('N'))
 $previos=@{}; foreach($k in $Entorno.Keys) { $previos[$k]=[Environment]::GetEnvironmentVariable($k,'Process'); [Environment]::SetEnvironmentVariable($k,$Entorno[$k],'Process') }
 try {
  $p=Start-Process -FilePath $Python -ArgumentList $argumentos -WorkingDirectory $Motor -NoNewWindow -PassThru -RedirectStandardOutput "$salida.out" -RedirectStandardError "$salida.err"
  $null=$p.Handle  # PS 5.1: sin tomar el handle al iniciar, ExitCode queda vacio
  if (-not $p.WaitForExit($Segundos*1000)) { try { $p.Kill() } catch {}; return @{codigo=-1; json=$null; texto="SIN RESPUESTA en $Segundos s"} }
  $p.WaitForExit()
  $lineas=@((Get-Content -LiteralPath "$salida.out","$salida.err" -ErrorAction SilentlyContinue) | Where-Object { "$_".Trim().StartsWith('{') })
  $j=$null; if ($lineas.Count) { try { $j=$lineas[-1] | ConvertFrom-Json } catch {} }
  return @{codigo=$p.ExitCode; json=$j; texto=($lineas -join ' ')}
 } finally {
  foreach($k in $previos.Keys) { [Environment]::SetEnvironmentVariable($k,$previos[$k],'Process') }
  Remove-Item -LiteralPath "$salida.out","$salida.err" -ErrorAction SilentlyContinue
 }
}
function Contar([object]$v) { if ($null -eq $v) { return 0 }; if ($v -is [array]) { return $v.Count }; if ($v -is [int] -or $v -is [long]) { return [int]$v }; return @($v.PSObject.Properties).Count }
# Precondicion CASA de custodia con la excepcion EXACTA del 9145. En OFICINA se usaba verificar_preflight_p0.py con el
# Motor 230b6af (sin puerta); los Motores base (98aaf4c CASA, 5e5bef1 OFICINA) ya tienen identidad activa y veta ese script
# (ENTRADA_NO_CLASIFICADA, codigo 77). Se usa la CLI oficial clasificada SISTEMA (-m atlas_core.estado_confirmado
# --verificar, solo lectura): 0 distintos y unico diario abierto = 9145. La huella exacta y la clasificacion PERMANENTE
# del 9145 se leen de diarios_en_revision.json, que el PULL de este mismo Motor reescribe en cada ciclo desde Cloud.
function Ultimo-Ciclo-Pull {
 $logs=Join-Path $LocalAppData 'Atlas\logs\pull_ciclos'
 $todos=@(Get-ChildItem -LiteralPath $logs -File -Filter 'pull_*.log' -ErrorAction SilentlyContinue | Sort-Object LastWriteTimeUtc -Descending)
 if (-not $todos.Count) { throw 'Sin registro de ciclos PULL' }
 $ultimo=$todos[0]
 $fin=@(Get-Content -LiteralPath $ultimo.FullName -Encoding UTF8 | Where-Object { $_ -like '### FIN *' })
 # Solo en la simulacion (sin -Aplicar) un ciclo en curso no es falla: se evalua el ultimo terminado.
 # En la ventana el PULL ya esta quieto y el ultimo ciclo debe tener FIN.
 if (-not $fin.Count -and -not $Aplicar -and $todos.Count -gt 1) {
  Anotar "Ciclo PULL en curso ($($ultimo.Name)); se evalua el ultimo terminado"
  $ultimo=$todos[1]; $fin=@(Get-Content -LiteralPath $ultimo.FullName -Encoding UTF8 | Where-Object { $_ -like '### FIN *' })
 }
 if (-not $fin.Count) { throw "Ultimo ciclo PULL sin FIN: $($ultimo.Name)" }
 $j=($fin[-1] -replace '^### FIN\s*','') | ConvertFrom-Json
 if ($j.codigo -ne 0) { throw "Ultimo ciclo PULL termino con codigo $($j.codigo): $($ultimo.Name)" }
 Anotar "Ultimo ciclo PULL $($ultimo.Name): FIN codigo 0 ($($j.en))"
}
function Preflight-9145 {
 if ($SinCloud) { Anotar 'PRUEBA: custodia y 9145 no consultados (-SinCloud)'; return }
 Token-Cloud
 Ultimo-Ciclo-Pull
 $entorno=@{ATLAS_DATA_DIR=$RaizPublicada; LOCALAPPDATA=$LocalAppData}
 $r=Python-Json @('-B','-X','utf8','-m','atlas_core.estado_confirmado','--verificar','--raiz-atlas',"`"$RaizTrabajo`"") 600 $entorno
 $j=$r.json
 $abiertos=@($j.diarios_abiertos)
 if ($r.codigo -ne 0 -or -not $j -or (Contar $j.distintos) -ne 0 -or $abiertos.Count -ne 1 -or $abiertos[0] -ne $Diario9145) { throw "Custodia/9145 NO LISTO: codigo $($r.codigo) $($r.texto)" }
 $rev=Leer-Json (Join-Path $CacheCustodia 'diarios_en_revision.json')
 $d=if ($rev) { $rev.$Diario9145 } else { $null }
 if (-not $d -or $d.sha256 -ne $Sha9145 -or $d.permanente -ne $true -or @($rev.PSObject.Properties).Count -ne 1) { throw '9145 no esta exacto y permanente en diarios_en_revision.json' }
 Anotar "Custodia v$($j.version): $($j.archivos) archivos, 0 distintos; abiertos: $($abiertos -join ', '); 9145 exacto, permanente, bloqueos $(@($d.bloqueos | ForEach-Object { $_.codigo }) -join '+')"
 return $j
}
# Compuerta del Motor nuevo, ANTES de sustituir Desktop: identidad (CLI clasificada SISTEMA responde SIN_SESION),
# codigo nuevo cargado y custodia oficial con 0 distintos usando el cliente de descargas nuevo.
function Compuerta-Motor {
 if ((Git rev-parse HEAD) -ne $MotorNuevo) { throw 'Motor nuevo no quedo en HEAD' }
 $entorno=@{ATLAS_DATA_DIR=$RaizPublicada; LOCALAPPDATA=$LocalAppData}
 $q=Python-Json @('-B','-X','utf8','usuarios_atlas.py','quien-soy') 120 $entorno
 $esperado=if ($Sintetico) { $q.codigo -eq 77 } else { $q.codigo -eq 77 -and $q.json -and $q.json.codigo -eq 'SIN_SESION' }
 if (-not $esperado) { throw "Identidad del Motor nuevo no responde como se espera: codigo $($q.codigo) $($q.texto)" }
 Anotar 'Motor nuevo: usuarios_atlas.py quien-soy -> SIN_SESION (puerta e identidad operativas)'
 $codigoNuevo=Get-Content -LiteralPath (Join-Path $Motor 'atlas_core\estado_confirmado.py') -Raw
 if ($codigoNuevo -notmatch 'INACTIVIDAD_DESCARGA = 60\.0' -or $codigoNuevo -notmatch 'class _AvanceAlineacion') { throw 'El Motor instalado no contiene la correccion de descargas' }
 $marcas=@(@('atlas_core\revalidacion_documental.py','def _lectura_focal_fragmentada'),@('atlas_core\vista_previa_b1.py','separar_contexto_revision'),@('atlas_core\responder_consulta_atlas.py','def respuesta_incidencias_suspendida'))
 foreach($m in $marcas) { if ((Get-Content -LiteralPath (Join-Path $Motor $m[0]) -Raw) -notmatch [regex]::Escape($m[1])) { throw "El Motor instalado no contiene $($m[1])" } }
 Anotar 'Motor nuevo: materiales (focal fragmentada), tarjetas (contexto de revision) y suspension documental presentes'
 if ($SinCloud) { Anotar 'PRUEBA: custodia con Motor nuevo no consultada (-SinCloud)'; return }
 Token-Cloud
 for ($i=1; $i -le 2; $i++) {
  $c=Python-Json @('-B','-X','utf8','-m','atlas_core.estado_confirmado','--verificar','--raiz-atlas',"`"$RaizTrabajo`"") 600 $entorno
  if ($c.codigo -eq 0 -and $c.json -and (Contar $c.json.distintos) -eq 0) { Anotar "Motor nuevo: custodia v$($c.json.version) con 0 distintos"; return }
  Anotar "Motor nuevo: custodia intento $i sin confirmar ($($c.codigo)): $($c.texto)"
 }
 throw 'Motor nuevo: custodia no verificada con 0 distintos'
}

# --- Revertir / Recuperar ---------------------------------------------------------------------------------
if ($Operacion -ne 'Actualizar' -and $Aplicar) {
 if ($Confirmo -ne $ConfirmacionRecuperar) { throw 'Confirmacion incorrecta' }
 [void](Cerrar-Desktop)
 $actualmenteActivas=@(Tareas-Atlas | Where-Object {$_.State -ne 'Disabled'})
 foreach($t in $actualmenteActivas) { Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null }
 Esperar-Quieto $actualmenteActivas
}
Identidad-Activa
if (@(Cambios-Versionados).Count) { throw 'Hay cambios versionados ajenos; resolver antes' }
$actual=Git rev-parse HEAD
$rama=Git rev-parse --abbrev-ref HEAD
if ($rama -eq 'HEAD') { $rama='' }
if ($Operacion -ne 'Actualizar') {
 $e=Leer-Json $Estado
 if (-not $e -or $e.motor -ne $Motor -or $e.equipo -ne $Equipo -or $e.estado -eq 'ABORTADA_SIN_CAMBIOS') { throw 'Falta estado de una instalacion de este equipo' }
 if ($actual -notin @($MotorNuevo,$MotorBueno,$MotorViejo)) { throw 'Motor no corresponde a estado recuperable' }
 Confirmar-Recuperacion $e
 if (-not $Aplicar) { Anotar "SIMULACION: recuperacion compatible ($MB + 2A74D1FB) verificada; sin cambios"; exit 0 }
 try {
  $antes=Huellas-Kit
  Recuperar-Compatible $e
  if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron durante recuperacion' }
  $e.estado='RECUPERADA'; Escribir-Json $Estado $e
  Reanudar-Tareas $e
  Anotar "Recuperacion compatible completa ($MB + 2A74D1FB); Desktop permanece cerrado."
 } catch { Mantener-Pausadas $e; $e.estado='RECUPERACION_FALLIDA'; Escribir-Json $Estado $e; Anotar 'RECUPERACION FALLIDA: Desktop cerrado; se intento mantener PULL pausado.'; throw }
 exit 0
}

# --- Actualizar: comprobaciones sin cambios (tambien en simulacion) --------------------------------------
$previo=Leer-Json $Estado
if ($previo -and $previo.estado -ne 'ABORTADA_SIN_CAMBIOS') { throw "Existe estado de instalacion anterior ($($previo.estado)): revisar o recuperar antes de continuar" }
if (@(Desktop-Abierto).Count) { throw 'Atlas Viajes esta abierto: cerrarlo (sin operaciones en curso) y repetir' }
if ($actual -ne $MotorViejo) { throw "Motor no coincide con la base exacta $Equipo $MB" }
Exigir-Huella $Asar $AsarViejo; Exigir-Huella $Unpacked $PyViejo
if (-not $Paquete) { throw 'Falta -Paquete (desktop-e9632bc-504a0387.zip)' }; Exigir-Huella $Paquete $ZipHash
if (-not $PaqueteRecuperacion) { throw 'Falta -PaqueteRecuperacion (desktop-bc804ce-2a74d1fb.zip)' }; Exigir-Huella $PaqueteRecuperacion $ZipRecHash
if ((Get-Item -LiteralPath $Exe).VersionInfo.ProductVersion -ne '31.7.7' -and -not $Sintetico) { throw 'Version de Electron no verificada' }
if (Test-Path -LiteralPath (Join-Path (Split-Path $RaizPublicada -Parent) 'Atlas_empresas')) { throw 'Existe Atlas_empresas junto a la raiz publicada: fuera del alcance validado' }
foreach($par in @(@($RamaRemota,$MotorPublicado),@($RamaBueno,$PublicadoBueno))) {
 $remoto=Git ls-remote --heads origin $par[0]
 if (($remoto -split '\s+')[0] -ne $par[1]) { throw "Rama remota $($par[0]) no esta en $($par[1])" }
 [void](Git fetch --quiet origin $par[0])
 if ((Git rev-parse FETCH_HEAD) -ne $par[1]) { throw "Fetch de $($par[0]) no coincide" }
}
if (-not (GitOk merge-base --is-ancestor $MotorNuevo $MotorPublicado)) { throw 'ce969ed no esta en la rama publicada' }
if (-not (GitOk merge-base --is-ancestor $MotorBueno $PublicadoBueno)) { throw "Recuperacion $MB no esta en la rama remota $RamaBueno" }
if (-not (GitOk merge-base --is-ancestor $MotorViejo $MotorNuevo) -or -not (GitOk merge-base --is-ancestor $MotorBueno $MotorNuevo)) { throw 'Destino no es avance rapido verificado' }
$sinSeguimiento=@((Git status --porcelain --untracked-files=all) -split "`n" | Where-Object { $_ -like '?? *' } | ForEach-Object { $_.Substring(3) })
foreach($c in @($MotorNuevo,$MotorBueno)) {
 $arbol=@((Git ls-tree -r --name-only $c) -split "`n")
 $choques=@($sinSeguimiento | Where-Object { $arbol -contains $_ })
 if ($choques.Count) { throw "Archivos sin seguimiento que $c sobrescribiria: $($choques -join ', ')" }
}
Sin-Pendientes
$tareasInfo=@(Tareas-Atlas | ForEach-Object { "$($_.TaskName)=$($_.State)" }) -join '; '
Anotar "Equipo $Equipo; base $MB + 2A74D1FB + 36B58BD4; paquetes verificados; remoto ce969ed / $($PublicadoBueno.Substring(0,7)) ($RamaBueno); tareas: $tareasInfo"
[void](Preflight-9145)
if (-not $Aplicar) { Anotar 'SIMULACION: precondiciones verificadas; no se modifico nada'; exit 0 }
if ($Confirmo -ne $Confirmacion) { throw 'Confirmacion incorrecta' }

# --- Preparacion (sin tocar Motor ni Desktop) --------------------------------------------------------------
$raizBackup=Join-Path $LocalAppData ('Atlas\respaldo-consolidada-material-suspension-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $raizBackup | Out-Null
$staging=Join-Path $raizBackup 'candidato'; $stagingRec=Join-Path $raizBackup 'recuperacion-bc804ce'
Expand-Archive -LiteralPath $Paquete -DestinationPath $staging
Expand-Archive -LiteralPath $PaqueteRecuperacion -DestinationPath $stagingRec
$candAsar=Join-Path $staging 'resources\app.asar'; $candPy=Join-Path $staging 'resources\app.asar.unpacked\src\consulta_python.py'
Exigir-Huella $candAsar $AsarNuevo; Exigir-Huella $candPy $PyNuevo
$recAsar=Join-Path $stagingRec 'resources\app.asar'; $recPy=Join-Path $stagingRec 'resources\app.asar.unpacked\src\consulta_python.py'
Exigir-Huella $recAsar $AsarBueno; Exigir-Huella $recPy $PyBueno
$originalAsar=Join-Path $raizBackup 'original-2a74d1fb.asar'; $originalPy=Join-Path $raizBackup 'original-consulta_python-36b58bd4.py'
Copy-Item -LiteralPath $Asar -Destination $originalAsar; Copy-Item -LiteralPath $Unpacked -Destination $originalPy
Exigir-Huella $originalAsar $AsarViejo; Exigir-Huella $originalPy $PyViejo
$respaldoRama='respaldo/antes-consolidada-material-suspension-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
[void](Git branch $respaldoRama $actual)
$tareas=@(Tareas-Atlas | Where-Object {$_.State -ne 'Disabled'})
$e=[ordered]@{equipo=$Equipo; motor=$Motor; rama=$rama; motor_antes=$actual; rama_respaldo=$respaldoRama; estado='PREPARADA'
 asar_original=$originalAsar; python_original=$originalPy; asar_recuperacion=$recAsar; python_recuperacion=$recPy
 tareas=@($tareas | ForEach-Object {@{ruta=$_.TaskPath;nombre=$_.TaskName}}); log=$script:Log}
Escribir-Json $Estado $e
foreach($t in $tareas) { Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null }
Anotar "Tareas pausadas: $(@($tareas | ForEach-Object { $_.TaskName }) -join ', ')"
try {
 Esperar-Quieto $tareas
 if (@(Desktop-Abierto).Count) { throw 'Atlas Viajes se abrio durante la espera' }
 Sin-Pendientes
 Identidad-Activa
 $e.preflight=Preflight-9145
} catch {
 # Nada se modifico: se restituyen las tareas y se deja constancia.
 $e.estado='ABORTADA_SIN_CAMBIOS'; $e.motivo="$_"; Escribir-Json $Estado $e
 Reanudar-Tareas $e
 Anotar "ABORTADA SIN CAMBIOS: $_ (tareas restituidas)"
 throw
}

# --- Instalacion: Motor, compuerta del Motor, Desktop --------------------------------------------------------
try {
 $e.estado='EN_CURSO'; Escribir-Json $Estado $e
 $antes=Huellas-Kit
 Mover-Motor $MotorNuevo $rama
 Anotar 'Motor en ce969ed'
 if ($PruebaFalla -in @('despues_motor','fallar_recuperacion')) { throw 'PRUEBA: falla tras Motor' }
 Compuerta-Motor
 if ($PruebaFalla -eq 'compuerta_motor') { throw 'PRUEBA: compuerta del Motor' }
 if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron durante la verificacion del Motor' }
 $e.estado='MOTOR_VERIFICADO'; Escribir-Json $Estado $e
 if (@(Desktop-Abierto).Count) { throw 'Atlas Viajes se abrio durante la instalacion' }
 Copiar-Verificado $candPy $Unpacked $PyNuevo
 Copiar-Verificado $candAsar $Asar $AsarNuevo
 Anotar 'Desktop en 504A0387 (e9632bc)'
 if ($PruebaFalla -eq 'despues_asar') { throw 'PRUEBA: falla tras Desktop' }
 Identidad-Activa
 if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron durante actualizacion' }
 $e.estado='INSTALADA'; $e.instalada_en=(Get-Date).ToString('s'); Escribir-Json $Estado $e
 Reanudar-Tareas $e
 Anotar 'INSTALADA: Motor ce969ed verificado antes de Desktop 504A0387; tareas restituidas; Desktop permanece cerrado.'
} catch {
 $errorOriginal=$_
 Anotar "FALLA: $errorOriginal -> recuperacion compatible $MB + 2A74D1FB"
 try {
  Recuperar-Compatible $e
  if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron; tareas permanecen pausadas' }
  $e.estado='RECUPERADA'; Escribir-Json $Estado $e
  Reanudar-Tareas $e
  Anotar "Falla: recuperacion compatible completa ($MB + 2A74D1FB), Desktop cerrado."
 } catch { Mantener-Pausadas $e; $e.estado='RECUPERACION_FALLIDA'; Escribir-Json $Estado $e; Anotar 'RECUPERACION FALLIDA: Desktop cerrado; se intento mantener PULL pausado.'; throw }
 throw $errorOriginal
}
