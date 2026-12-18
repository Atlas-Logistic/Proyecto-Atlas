# Distribucion P-036 FASE 2 20261221 (P0-20261221-8D378D7): tarjetas de discrepancia sin suposiciones, exclusion y espera
# reversibles, folio corregible, sugerencias explicadas, navegacion caso/decision y aviso de B1 en Revision.
# Kit derivado de p0_invisibles_20261220 (b747a79) por herramientas/derivar_kit_p036_fase2.py.
# Base = retorno: Motor a106831 + Desktop 2b72f68 (ASAR E9F14749), P0-20261220-A106831, CASA 18/12/2026.
# Destino: Motor 8d378d7 + Desktop c104a0e (ASAR A57709F4). Recuperacion automatica y manual: la base exacta.
# Desde este kit, la instalacion termina abriendo Desktop por el acceso directo oficial (Probar-AccesoDirecto).
param(
 [Parameter(Mandatory=$true)][ValidateSet('CASA','OFICINA')][string]$Equipo,
 [ValidateSet('Actualizar','Revertir','Recuperar')][string]$Operacion='Actualizar',
 [string]$Paquete='', [string]$PaqueteRecuperacion='', [switch]$Aplicar, [string]$Confirmo='',
 [string]$LocalAppData=$env:LOCALAPPDATA, [string]$DesktopDir='',
 [switch]$SinTareas, [string]$FiltroTareas='', [switch]$SinCloud,
 [ValidateSet('','despues_motor','compuerta_motor','despues_asar','despues_sello','recuperacion','fallar_recuperacion')][string]$PruebaFalla='',
 [int]$MinutosSinProgreso=15, [int]$MinutosMaximos=90,
 [string]$RaizRespaldoReportes='',
 [string]$ManifiestoDistribucion='',
 # Solo pruebas sinteticas: acceso directo del mundo sintetico (por defecto, el oficial del menu Inicio).
 [string]$AccesoDirecto='', [int]$SegundosArranque=120
)
$ErrorActionPreference='Stop'
if (-not $DesktopDir) { $DesktopDir=Join-Path $LocalAppData 'Programs\Atlas Viajes' }
$propio=$PSScriptRoot
. (Join-Path (Split-Path $propio -Parent) 'oficina_acumulada\comun_oficina.ps1')
Iniciar-Registro "kit-p036-fase2-$($Equipo.ToLower())"
Cargar-Equipo
$lockPath=Join-Path $LocalAppData 'Atlas\actualizacion_p036_fase2_20261221.lock'
try { $script:bloqueo=[IO.File]::Open($lockPath,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None) } catch { throw 'Ya hay una actualizacion consolidada en curso' }
if (($SinTareas -or $FiltroTareas -or $PruebaFalla -or $SinCloud -or $AccesoDirecto) -and -not $Sintetico) { throw 'Opciones de prueba requieren SOLO_DATOS_SINTETICOS' }
# Antes de comprobar el escritor (el kit de origen lo asignaba despues; inocuo alli porque OFICINA estaba vetada).
$EscritorOficina='pc-13570755-a42a-4f32-9e7e-de9ede1f3a7b'
if (-not $Sintetico) {
 if ($Equipo -eq 'CASA') {
  if (-not $EsCasa) { throw 'Se pidio -Equipo CASA pero este equipo no es CASA' }
  if ($Escritor -ne $EscritorCasa) { throw 'Escritor CASA no coincide' }
 } else {
  if ($EsCasa) { throw 'Se pidio -Equipo OFICINA pero este equipo es CASA' }
  if ($Escritor -ne $EscritorOficina) { throw 'Escritor OFICINA no coincide' }
 }
}
if (-not $Sintetico -and $Equipo -eq 'OFICINA' -and $env:COMPUTERNAME -ne 'JAVO') { throw 'OFICINA: solo el equipo JAVO' }
# Base = recuperacion: Motor a106831 + ASAR E9F14749 (distribucion P0-20261220-A106831, CASA 18/12).
$MotorViejo='a1068315d24f4695139b123cb2d733262152ebe4'
$RamaBueno='entrega/p0-invisibles-20261220/motor'; $PublicadoBueno='a1068315d24f4695139b123cb2d733262152ebe4'
$MotorBueno=$MotorViejo
$MotorNuevo='8d378d7ed97e9e274a6714817ae4788b9d76f6bb'
$MotorPublicado='8d378d7ed97e9e274a6714817ae4788b9d76f6bb'
$RamaRemota='entrega/p036-fase2-20261221/motor'
$Version='P0-20261221-8D378D7'
$AsarViejo='e9f1474910368602bdf64ebad3dbf6f98165c817d6404ff4b917c661a14973d0'
$PyViejo='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$AsarNuevo='a57709f40813fdfeee095833862b3f58f7733f45701660c0d01ba6da67487315'
$PyNuevo='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$AsarBueno='e9f1474910368602bdf64ebad3dbf6f98165c817d6404ff4b917c661a14973d0'
$PyBueno='36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75'
$ZipHash='19d53e9e3f32c51e3ccbface7f6e08bd7591c590fd1d61c57c467b906f4191c1'
$ZipRecHash='f412646fa7ba7ebc1479c3fe5ced47f577acdc8b67920f433fcfb42ef8aa629b'
$MB=$MotorBueno.Substring(0,7)
$Diario9145='.atlas_custodia/diarios/pc-b7804417-42c3-4be3-b8b1-9ea3db3ec36b/9145.json'
$Sha9145='8874c5256c1a81224722096227c4a08061ecdb4c08d6ab410d6d3842f0ced756'
$Unpacked=Join-Path $Resources 'app.asar.unpacked\src\consulta_python.py'
$Estado=Join-Path $LocalAppData 'Atlas\actualizacion_p036_fase2_20261221.json'
$CacheCustodia=Join-Path $LocalAppData 'Atlas\cache\estado_confirmado'
$Confirmacion='ACTUALIZAR-P036-FASE2'
$ConfirmacionRecuperar='RECUPERAR-P036-FASE2'
$SelloRuta=Join-Path $LocalAppData 'Atlas\actualizacion\version_instalada.json'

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
 $temp="$destino.p036-fase2-$PID.tmp"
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
 # Pareja compatible con identidad activa: la base exacta del equipo (Motor $MotorBueno + Desktop E9F14749).
 Mover-Motor $MotorBueno $e.rama
 Copiar-Verificado $e.python_recuperacion $Unpacked $PyBueno
 Copiar-Verificado $e.asar_recuperacion $Asar $AsarBueno
 # El sello del par nuevo bloquearia el arranque de la base: se deja el sello previo (o ninguno).
 Restaurar-Sello $e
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
 $salida=Join-Path $env:TEMP ('atlas-p036-fase2-' + [guid]::NewGuid().ToString('N'))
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
 $marcas=@(@('atlas_core\acciones_operacionales.py','def _aplicar_recalcular_ruta'),@('atlas_core\b1_operador.py','DOCUMENTO_RECALCULAR_RUTA'),@('atlas_core\desktop_operacion.py','ingreso_tiempos.jsonl'),@('atlas_core\revalidacion_documental.py','def _lectura_focal_fragmentada'),@('atlas_core\vista_previa_b1.py','separar_contexto_revision'),@('atlas_core\responder_consulta_atlas.py','def respuesta_incidencias_suspendida'),
  @('atlas_core\reintento_rutas_pendientes.py','class ReintentoCedido'),@('atlas_core\transaccion_lote.py','def raiz_real_de_copia'),@('atlas_core\decisiones_pendientes.py','def _revisiones_ruta_destino_confirmado'),@('sincronizar_mobile_cloud.py','reintento_rutas_pendientes'),
  @('atlas_core\ubicacion_destino_humano.py','def clasificar_bloqueo_ruta'),@('atlas_core\acciones_operacionales.py','DOCUMENTO_UBICAR_DESTINO'),@('atlas_core\documentos_sin_lectura.py','DOCUMENTO_SIN_LECTURA'),@('atlas_core\destinos_duplicados_b1.py','def _esperar_turno'),
  @('atlas_core\control_actualizacion.py','def certificado'),@('atlas_core\numero_transporte.py','def'),@('atlas_core\integridad_viaje.py','def'),@('atlas_core\registro_eventos_operacionales.py','VINCULO_AMPLIADO'),
  @('scripts\iniciar_atlas.ps1','$global:LASTEXITCODE = -1'),@('atlas_core\control_actualizacion.py','def kits_cerrados'),@('atlas_core\control_actualizacion.py','def sellar'),@('actualizar_atlas.py','control.kits_cerrados(base_local())'),@('atlas_core\distribucion.py','SIN_PRUEBA_DE_ARRANQUE'),
  @('atlas_core\visibilidad_documentos.py','def reconciliar_bandeja_segura'),@('atlas_core\sugerencias_transporte.py','def candidatos_viaje'),@('sincronizar_mobile_cloud.py','visibilidad_documentos'),@('atlas_core\acciones_operacionales.py','DOCUMENTO_CONFIRMAR_LECTURA'),@('resumen_procesamiento_desktop.py','DUPLICADO'),
  @('atlas_core\acciones_operacionales.py','DOCUMENTO_EXCLUIR_OPERACION'),@('atlas_core\acciones_operacionales.py','DOCUMENTO_ESPERA_INFORMACION_EXTERNA'),@('atlas_core\visibilidad_documentos.py','def ampliar_alcance'),@('atlas_core\b1_operador.py','def _revision_varios_datos'),@('atlas_core\investigacion_documental.py','EXCLUIDA_DE_OPERACION'))
 foreach($m in $marcas) { if ((Get-Content -LiteralPath (Join-Path $Motor $m[0]) -Raw) -notmatch [regex]::Escape($m[1])) { throw "El Motor instalado no contiene $($m[1])" } }
 Anotar 'Motor nuevo: base a106831 (F1, actualizador protegido, P-026, P-028, 377119, lanzador, guardia de kits, sello, guias invisibles P-036) + P-036 fase 2 presentes'
 if ($SinCloud) { Anotar 'PRUEBA: custodia con Motor nuevo no consultada (-SinCloud)'; return }
 Token-Cloud
 for ($i=1; $i -le 2; $i++) {
  $c=Python-Json @('-B','-X','utf8','-m','atlas_core.estado_confirmado','--verificar','--raiz-atlas',"`"$RaizTrabajo`"") 600 $entorno
  if ($c.codigo -eq 0 -and $c.json -and (Contar $c.json.distintos) -eq 0) { Anotar "Motor nuevo: custodia v$($c.json.version) con 0 distintos"; return }
  Anotar "Motor nuevo: custodia intento $i sin confirmar ($($c.codigo)): $($c.texto)"
 }
 throw 'Motor nuevo: custodia no verificada con 0 distintos'
}

# Misma regla que el lanzador (control_actualizacion.kits_cerrados): ningun otro kit a medias o con recuperacion fallida.
function Kits-Cerrados {
 foreach($f in @(Get-ChildItem -LiteralPath (Join-Path $LocalAppData 'Atlas') -File -Filter 'actualizacion_*.json' -ErrorAction SilentlyContinue)) {
  if ($f.FullName -ieq $Estado) { continue }
  $j=Leer-Json $f.FullName
  if (-not $j -or $j.estado -notin @('INSTALADA','RECUPERADA','ABORTADA_SIN_CAMBIOS')) { throw "Kit sin cerrar: $($f.Name) ($(if ($j) { $j.estado } else { 'ilegible' })). Resolver antes de instalar." }
 }
}
# El manifiesto descargado de Drive debe describir exactamente este salto; su huella queda en el sello.
function Verificar-Manifiesto {
 if (-not $ManifiestoDistribucion) { throw 'Falta -ManifiestoDistribucion (manifiesto.json de la distribucion, carpeta de Drive)' }
 $m=Get-Content -LiteralPath $ManifiestoDistribucion -Raw -Encoding UTF8 | ConvertFrom-Json
 $c=@{}; foreach($x in @($m.contenido)) { $c[$x.archivo]=$x.sha256 }
 $ret=$m.equipos.$Equipo.retorno
 if ($m.version -ne $Version -or $m.commit_motor -ne $MotorNuevo -or $m.zip.sha256 -ne $ZipHash -or $c['resources/app.asar'] -ne $AsarNuevo -or $c['resources/app.asar.unpacked/src/consulta_python.py'] -ne $PyNuevo -or -not $ret -or $ret.commit_motor -ne $MotorBueno -or $ret.zip.sha256 -ne $ZipRecHash) { throw "Manifiesto no corresponde a $Version ($Equipo)" }
 return (Huella $ManifiestoDistribucion)
}
# Sello del par instalado (actualizar_atlas.py --sellar-instalacion): el lanzador bloquea un retroceso local.
function Sellar-Par($e) {
 $entorno=@{ATLAS_DATA_DIR=$RaizPublicada; LOCALAPPDATA=$LocalAppData}
 $s=Python-Json @('-B','-X','utf8','actualizar_atlas.py','--sellar-instalacion',"`"$ManifiestoDistribucion`"",'--sha256',$e.manifiesto_sha256,'--desktop-recursos',"`"$Resources`"") 300 $entorno
 if ($s.codigo -ne 0 -or -not $s.json -or $s.json.estado -ne 'SELLADA' -or $s.json.motor -ne $MotorNuevo) { throw "Sello del par instalado fallido: codigo $($s.codigo) $($s.texto)" }
 Anotar "Par sellado ($Version): Motor $($MotorNuevo.Substring(0,7)) + paquete Desktop $(Corto $s.json.desktop_paquete_sha256)"
}
function Restaurar-Sello($e) {
 if ($e.sello_previo) { Copy-Item -LiteralPath $e.sello_previo -Destination $SelloRuta -Force; return }
 Remove-Item -LiteralPath $SelloRuta -Force -ErrorAction SilentlyContinue
 if (Test-Path -LiteralPath $SelloRuta) { throw 'No se pudo retirar el sello del par' }
}
function Ruta-AccesoDirecto {
 if ($AccesoDirecto) { return $AccesoDirecto }
 if ($Sintetico) { throw 'Mundo sintetico: indicar -AccesoDirecto (nunca el oficial)' }
 Join-Path ([Environment]::GetFolderPath('Programs')) 'Atlas Viajes.lnk'
}
# El acceso directo debe invocar el lanzador del Motor instalado con -Command (forma oficial).
function Verificar-AccesoDirecto {
 $lnk=Ruta-AccesoDirecto
 if (-not (Test-Path -LiteralPath $lnk -PathType Leaf)) { throw "Acceso directo oficial ausente: $lnk" }
 $l=(New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
 $lanzador=Join-Path $Motor 'scripts\iniciar_atlas.ps1'
 if ((Split-Path -Leaf $l.TargetPath) -ine 'powershell.exe' -or $l.Arguments -notmatch '(?i)-Command' -or $l.Arguments.IndexOf("& '$lanzador'",[StringComparison]::OrdinalIgnoreCase) -lt 0) { throw "El acceso directo no invoca el lanzador del Motor instalado: $($l.TargetPath) $($l.Arguments)" }
 return $lnk
}
# Prueba obligatoria (18/12/2026): abrir Desktop por el acceso directo oficial con el Shell de Windows
# (explorer.exe resuelve el .lnk como un doble clic) y comprobar lo que efectivamente se ejecuto:
# la linea 'Actualizacion:' del registro de inicio con el commit del Motor que corrio, y la ventana de Desktop.
function Probar-AccesoDirecto {
 $lnk=Verificar-AccesoDirecto
 if (@(Desktop-Abierto).Count) { throw 'Atlas Viajes ya estaba abierto: la prueba exige abrirlo desde el acceso directo' }
 $log=Join-Path $LocalAppData 'Atlas\logs\actualizacion_inicio.log'
 $previas=@(if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log -Encoding UTF8 }).Count
 $marcas=Join-Path $DesktopDir 'arranques_prueba.jsonl'   # solo el ejecutable sintetico la escribe
 $marcasPrevias=@(if (Test-Path -LiteralPath $marcas) { Get-Content -LiteralPath $marcas }).Count
 $asarAntes=Huella $Asar
 $t0=Get-Date
 Anotar "Prueba de arranque por el acceso directo: $lnk"
 Start-Process -FilePath (Join-Path $env:WINDIR 'explorer.exe') -ArgumentList "`"$lnk`""
 $limite=$t0.AddSeconds($SegundosArranque); $proceso=$null; $nuevas=@()
 while ((Get-Date) -lt $limite) {
  Start-Sleep -Milliseconds 500
  $nuevas=@(if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log -Encoding UTF8 | Select-Object -Skip $previas })
  if (@($nuevas | Where-Object { $_ -match 'no ejecutada' }).Count) { break }
  if ($Sintetico) {
   $m=@(if (Test-Path -LiteralPath $marcas) { Get-Content -LiteralPath $marcas | Select-Object -Skip $marcasPrevias })
   if ($m.Count) { $proceso=$m[-1] | ConvertFrom-Json; break }
  } else {
   $proceso=@(Desktop-Abierto | Where-Object { $_.StartTime -ge $t0.AddSeconds(-2) -and $_.MainWindowHandle -ne [IntPtr]::Zero }) | Select-Object -First 1
   if ($proceso) { break }
  }
 }
 foreach($linea in $nuevas) { Anotar "  inicio: $linea" }
 $act=@($nuevas | Where-Object { $_ -match 'Actualizaci.{1,2}n: \{' }) | Select-Object -Last 1
 if (@($nuevas | Where-Object { $_ -match 'no ejecutada' }).Count -or -not $act) { throw 'Prueba de arranque: el lanzador no abrio Desktop (ver registro de inicio)' }
 $j=($act -replace '^.*?Actualizaci.{1,2}n: ','') | ConvertFrom-Json
 if ($j.motor_antes -ne $MotorNuevo -or $j.estado -notin @('SIN_VERSION_PUBLICADA','SIN_VERIFICAR')) { throw "Prueba de arranque: corrio otro Motor o un estado inesperado: $act" }
 if (-not $proceso) { throw "Prueba de arranque: Desktop no abrio su ventana en $SegundosArranque s" }
 if ((Huella $Asar) -ne $asarAntes -or $asarAntes -ne $AsarNuevo -or (Git rev-parse HEAD) -ne $MotorNuevo) { throw 'Prueba de arranque: Motor o Desktop cambiaron durante el arranque' }
 $r=[ordered]@{acceso_directo=$lnk; estado=$j.estado; motor=$j.motor_antes; asar=$asarAntes}
 if ($Sintetico) { $r.desktop_pid=$proceso.pid; $r.desktop=$proceso.exe } else { $r.desktop_pid=$proceso.Id; $r.desktop=$proceso.Path; $r.inicio=$proceso.StartTime.ToString('s'); $r.ventana=$proceso.MainWindowTitle }
 Anotar "Arranque por el acceso directo: Motor $($j.motor_antes.Substring(0,7)) ($($j.estado)); Desktop PID $($r.desktop_pid) $($r.desktop) con ASAR $(Corto $asarAntes)"
 return $r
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
 if (-not $Aplicar) { Anotar "SIMULACION: recuperacion compatible ($MB + E9F14749) verificada; sin cambios"; exit 0 }
 try {
  $antes=Huellas-Kit
  Recuperar-Compatible $e
  if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron durante recuperacion' }
  $e.estado='RECUPERADA'; Escribir-Json $Estado $e
  Reanudar-Tareas $e
  Anotar "Recuperacion compatible completa ($MB + E9F14749); Desktop permanece cerrado."
 } catch { Mantener-Pausadas $e; $e.estado='RECUPERACION_FALLIDA'; Escribir-Json $Estado $e; Anotar 'RECUPERACION FALLIDA: Desktop cerrado; se intento mantener PULL pausado.'; throw }
 exit 0
}

# --- Actualizar: comprobaciones sin cambios (tambien en simulacion) --------------------------------------
$previo=Leer-Json $Estado
if ($previo -and $previo.estado -ne 'ABORTADA_SIN_CAMBIOS') { throw "Existe estado de instalacion anterior ($($previo.estado)): revisar o recuperar antes de continuar" }
if (@(Desktop-Abierto).Count) { throw 'Atlas Viajes esta abierto: cerrarlo (sin operaciones en curso) y repetir' }
if ($actual -ne $MotorViejo) { throw "Motor no coincide con la base exacta $Equipo $MB" }
Exigir-Huella $Asar $AsarViejo; Exigir-Huella $Unpacked $PyViejo
if (-not $Paquete) { throw 'Falta -Paquete (desktop-c104a0e-a57709f4.zip)' }; Exigir-Huella $Paquete $ZipHash
if (-not $PaqueteRecuperacion) { throw 'Falta -PaqueteRecuperacion (desktop-2b72f68-e9f14749.zip, el mismo de la base)' }; Exigir-Huella $PaqueteRecuperacion $ZipRecHash
$hashManifiesto=Verificar-Manifiesto
Kits-Cerrados
[void](Verificar-AccesoDirecto)
if ((Get-Item -LiteralPath $Exe).VersionInfo.ProductVersion -ne '31.7.7' -and -not $Sintetico) { throw 'Version de Electron no verificada' }
if (Test-Path -LiteralPath (Join-Path (Split-Path $RaizPublicada -Parent) 'Atlas_empresas')) { throw 'Existe Atlas_empresas junto a la raiz publicada: fuera del alcance validado' }
foreach($par in @(@($RamaRemota,$MotorPublicado),@($RamaBueno,$PublicadoBueno))) {
 $remoto=Git ls-remote --heads origin $par[0]
 if (($remoto -split '\s+')[0] -ne $par[1]) { throw "Rama remota $($par[0]) no esta en $($par[1])" }
 [void](Git fetch --quiet origin $par[0])
 if ((Git rev-parse FETCH_HEAD) -ne $par[1]) { throw "Fetch de $($par[0]) no coincide" }
}
if (-not (GitOk merge-base --is-ancestor $MotorNuevo $MotorPublicado)) { throw '8d378d7 no esta en la rama publicada' }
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
Anotar "Equipo $Equipo; base $MB + E9F14749 + 36B58BD4; paquetes y manifiesto $Version verificados; acceso directo oficial verificado; remoto 8d378d7 / $($PublicadoBueno.Substring(0,7)) ($RamaBueno); tareas: $tareasInfo"
[void](Preflight-9145)
if (-not $Aplicar) { Anotar 'SIMULACION: precondiciones verificadas; no se modifico nada'; exit 0 }
if ($Confirmo -ne $Confirmacion) { throw 'Confirmacion incorrecta' }
if (-not $RaizRespaldoReportes) { throw 'Falta -RaizRespaldoReportes para actualizar' }

# --- Preparacion (sin tocar Motor ni Desktop) --------------------------------------------------------------
$raizBackup=Join-Path $LocalAppData ('Atlas\respaldo-p036-fase2-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $raizBackup | Out-Null
$staging=Join-Path $raizBackup 'candidato'; $stagingRec=Join-Path $raizBackup 'recuperacion-2b72f68'
Expand-Archive -LiteralPath $Paquete -DestinationPath $staging
Expand-Archive -LiteralPath $PaqueteRecuperacion -DestinationPath $stagingRec
$candAsar=Join-Path $staging 'resources\app.asar'; $candPy=Join-Path $staging 'resources\app.asar.unpacked\src\consulta_python.py'
Exigir-Huella $candAsar $AsarNuevo; Exigir-Huella $candPy $PyNuevo
$recAsar=Join-Path $stagingRec 'resources\app.asar'; $recPy=Join-Path $stagingRec 'resources\app.asar.unpacked\src\consulta_python.py'
Exigir-Huella $recAsar $AsarBueno; Exigir-Huella $recPy $PyBueno
$originalAsar=Join-Path $raizBackup 'original-e9f14749.asar'; $originalPy=Join-Path $raizBackup 'original-consulta_python-36b58bd4.py'
Copy-Item -LiteralPath $Asar -Destination $originalAsar; Copy-Item -LiteralPath $Unpacked -Destination $originalPy
Exigir-Huella $originalAsar $AsarViejo; Exigir-Huella $originalPy $PyViejo
$respaldoRama='respaldo/antes-p036-fase2-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$selloPrevio=''
if (Test-Path -LiteralPath $SelloRuta) {
 $selloPrevio=Join-Path $raizBackup 'version_instalada.previa.json'
 Copy-Item -LiteralPath $SelloRuta -Destination $selloPrevio
 if ((Huella $selloPrevio) -ne (Huella $SelloRuta)) { throw 'Respaldo del sello previo no verificado' }
}
[void](Git branch $respaldoRama $actual)
$tareas=@(Tareas-Atlas | Where-Object {$_.State -ne 'Disabled'})
$e=[ordered]@{equipo=$Equipo; motor=$Motor; rama=$rama; motor_antes=$actual; rama_respaldo=$respaldoRama; estado='PREPARADA'
 asar_original=$originalAsar; python_original=$originalPy; asar_recuperacion=$recAsar; python_recuperacion=$recPy
 tareas=@($tareas | ForEach-Object {@{ruta=$_.TaskPath;nombre=$_.TaskName}}); log=$script:Log
 version=$Version; manifiesto=$ManifiestoDistribucion; manifiesto_sha256=$hashManifiesto; sello_previo=$selloPrevio}
Escribir-Json $Estado $e
foreach($t in $tareas) { Disable-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName | Out-Null }
Anotar "Tareas pausadas: $(@($tareas | ForEach-Object { $_.TaskName }) -join ', ')"
try {
 Esperar-Quieto $tareas
 if (@(Desktop-Abierto).Count) { throw 'Atlas Viajes se abrio durante la espera' }
 Sin-Pendientes
 Identidad-Activa
 $e.preflight=Preflight-9145
 # Con PULL quieto, exigir una copia nueva antes de mover Motor o Desktop.
 $copia = & (Join-Path $propio 'respaldar.ps1') -Equipo $Equipo -LocalAppData $LocalAppData -DesktopDir $DesktopDir -RaizRespaldoReportes $RaizRespaldoReportes -PruebaSintetica:$Sintetico
 if ($copia -isnot [hashtable] -or -not $copia.verificacion -or -not $copia.sha256) { throw 'Falta comprobante de respaldo' }
 Exigir-Huella $copia.verificacion $copia.sha256
 $e.respaldo_datos=$copia
 Anotar "Respaldo verificado: $($copia.verificacion)"
 if (@(Desktop-Abierto).Count -or @(Procesos-Motor).Count) { throw 'Actividad durante el respaldo' }
 Sin-Pendientes
 Identidad-Activa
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
 Anotar 'Motor en 8d378d7'
 if ($PruebaFalla -in @('despues_motor','fallar_recuperacion')) { throw 'PRUEBA: falla tras Motor' }
 Compuerta-Motor
 if ($PruebaFalla -eq 'compuerta_motor') { throw 'PRUEBA: compuerta del Motor' }
 if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron durante la verificacion del Motor' }
 $e.estado='MOTOR_VERIFICADO'; Escribir-Json $Estado $e
 if (@(Desktop-Abierto).Count) { throw 'Atlas Viajes se abrio durante la instalacion' }
 Copiar-Verificado $candPy $Unpacked $PyNuevo
 Copiar-Verificado $candAsar $Asar $AsarNuevo
 Anotar 'Desktop en A57709F4 (c104a0e)'
 if ($PruebaFalla -eq 'despues_asar') { throw 'PRUEBA: falla tras Desktop' }
 Identidad-Activa
 if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron durante actualizacion' }
 Sellar-Par $e
 if ($PruebaFalla -eq 'despues_sello') { throw 'PRUEBA: falla tras sellar' }
 $e.estado='INSTALADA'; $e.instalada_en=(Get-Date).ToString('s'); Escribir-Json $Estado $e
 # Con INSTALADA escrita (la guardia del lanzador exige kits cerrados) y el PULL aun pausado.
 $e.arranque=Probar-AccesoDirecto; Escribir-Json $Estado $e
 Reanudar-Tareas $e
 Anotar 'INSTALADA: Motor 8d378d7 verificado antes de Desktop A57709F4; par sellado; Desktop abierto por el acceso directo oficial; tareas restituidas.'
} catch {
 $errorOriginal=$_
 Anotar "FALLA: $errorOriginal -> recuperacion compatible $MB + E9F14749"
 try {
  # La prueba de arranque pudo dejar Desktop abierto: se cierra antes de recuperar.
  if (@(Desktop-Abierto).Count) { [void](Cerrar-Desktop) }
  Recuperar-Compatible $e
  if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron; tareas permanecen pausadas' }
  $e.estado='RECUPERADA'; Escribir-Json $Estado $e
  Reanudar-Tareas $e
  Anotar "Falla: recuperacion compatible completa ($MB + E9F14749), Desktop cerrado."
 } catch { Mantener-Pausadas $e; $e.estado='RECUPERACION_FALLIDA'; Escribir-Json $Estado $e; Anotar 'RECUPERACION FALLIDA: Desktop cerrado; se intento mantener PULL pausado.'; throw }
 throw $errorOriginal
}
