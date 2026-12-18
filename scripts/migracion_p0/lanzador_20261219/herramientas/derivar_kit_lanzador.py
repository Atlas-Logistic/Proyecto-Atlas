"""Deriva actualizar.ps1 y respaldar.ps1 del kit LANZADOR 20261219 a partir del kit UNIFICADA
20261218 (c61584f), con sustituciones explicitas; falla si queda un identificador de la base vieja.

    python -I derivar_kit_lanzador.py <carpeta unificada_20261218> <carpeta lanzador_20261219> <commit Motor>

Base = retorno: Motor d0dec55 + ASAR D6BFAFE0 (instalada en CASA el 18/12). Destino: Motor <commit>
con el mismo Desktop. Agrega el sello del par y la prueba de arranque por el acceso directo oficial."""
import io
import sys
from pathlib import Path

origen, destino, M_NEW = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
assert len(M_NEW) == 40 and M_NEW == M_NEW.lower()
M7 = M_NEW[:7]
VERSION = f"P0-20261219-{M7.upper()}"
M_D0 = "d0dec552940de56372c19286faa3b925ea2f1075"
M_2D = "2dfb400c1322c0965b1ea2960d266814051e0843"
A_D6 = "d6bfafe0e210e29414735c2b271a3221215d880913160c56918856847c7eac45"
A_A9 = "a9a0342e340fdd5873f30b619022017412d7fdf77bbe1a92d132ef28c3695922"
Z_D6 = "0673aed40a280f97fbbd25f9571ae89d71f3f7c0fc6d14d42281bb3220b22f02"
Z_A9 = "e9cb52a7f44795d09b6b310b301f22700c21026e9cf7014141d81ebd2fedb042"


def leer(n):
    return io.open(origen / n, encoding="utf-8-sig", newline="").read()


def escribir(n, s):
    io.open(destino / n, "w", encoding="utf-8-sig", newline="").write(s)


def sust(s, pares, nombre):
    for a, b in pares:
        if s.count(a) != 1:
            raise SystemExit(f"{nombre}: {s.count(a)} apariciones de {a[:80]!r}")
        s = s.replace(a, b)
    return s


N = "\r\n"
s = leer("actualizar.ps1")
s = sust(s, [
    ("# Distribucion UNIFICADA 20261218: F1 + actualizador protegido + P-026/P-028 + transportes + 377119. CASA y OFICINA.\r\n"
     "# Kit derivado de p028_20261217 (a316fc6), a su vez de ruta_20261215 (d768dcb).\r\n"
     "# Base comun de ambos equipos: Motor 2dfb400 + Desktop 95d47b7 (ASAR A9A0342E), instalada en CASA el 15/12\r\n"
     "# y en OFICINA (JAVO) el 16/12. Destino: Motor d0dec55 + Desktop 16b3bf0 (ASAR D6BFAFE0).\r\n"
     "# Recuperacion automatica y manual: la misma base (Motor 2dfb400 + ASAR A9A0342E).",
     f"# Distribucion LANZADOR 20261219 ({VERSION}): correccion del arranque por el acceso directo oficial,\r\n"
     "# guardia de kits sin cerrar y sello del par instalado. CASA (y OFICINA una vez en la base). Sin cambios de Desktop.\r\n"
     "# Kit derivado de unificada_20261218 (c61584f) por herramientas/derivar_kit_lanzador.py.\r\n"
     f"# Base = retorno: Motor d0dec55 + Desktop 16b3bf0 (ASAR D6BFAFE0), instalada en CASA el 18/12/2026.\r\n"
     f"# Destino: Motor {M7} + el mismo Desktop. Recuperacion automatica y manual: la base exacta.\r\n"
     "# Desde este kit, la instalacion termina abriendo Desktop por el acceso directo oficial (Probar-AccesoDirecto)."),
    ("[ValidateSet('','despues_motor','compuerta_motor','despues_asar','recuperacion','fallar_recuperacion')][string]$PruebaFalla='',",
     "[ValidateSet('','despues_motor','compuerta_motor','despues_asar','despues_sello','recuperacion','fallar_recuperacion')][string]$PruebaFalla='',"),
    (" [string]$RaizRespaldoReportes=''\r\n)",
     " [string]$RaizRespaldoReportes='',\r\n"
     " [string]$ManifiestoDistribucion='',\r\n"
     " # Solo pruebas sinteticas: acceso directo del mundo sintetico (por defecto, el oficial del menu Inicio).\r\n"
     " [string]$AccesoDirecto='', [int]$SegundosArranque=120\r\n)"),
    ('Iniciar-Registro "kit-unificada-$($Equipo.ToLower())"', 'Iniciar-Registro "kit-lanzador-$($Equipo.ToLower())"'),
    ("'Atlas\\actualizacion_unificada_20261218.lock'", "'Atlas\\actualizacion_lanzador_20261219.lock'"),
    ("if (($SinTareas -or $FiltroTareas -or $PruebaFalla -or $SinCloud) -and -not $Sintetico)",
     "if (($SinTareas -or $FiltroTareas -or $PruebaFalla -or $SinCloud -or $AccesoDirecto) -and -not $Sintetico)"),
    ("# Base comun = recuperacion: CASA (15/12) y OFICINA JAVO (16/12) estan en Motor 2dfb400 + ASAR A9A0342E.\r\n"
     "$MotorViejo='2dfb400c1322c0965b1ea2960d266814051e0843'\r\n"
     "$RamaBueno='integracion/p0-ruta-20261215'; $PublicadoBueno='2dfb400c1322c0965b1ea2960d266814051e0843'",
     "# Base = recuperacion: Motor d0dec55 + ASAR D6BFAFE0 (distribucion P0-20261218-D0DEC55, CASA 18/12).\r\n"
     f"$MotorViejo='{M_D0}'\r\n"
     f"$RamaBueno='entrega/unificada-20261218/motor'; $PublicadoBueno='{M_D0}'"),
    (f"$MotorNuevo='{M_D0}'\r\n$MotorPublicado='{M_D0}'\r\n$RamaRemota='entrega/unificada-20261218/motor'",
     f"$MotorNuevo='{M_NEW}'\r\n$MotorPublicado='{M_NEW}'\r\n$RamaRemota='entrega/lanzador-20261219/motor'\r\n"
     f"$Version='{VERSION}'"),
    (f"$AsarViejo='{A_A9}'", f"$AsarViejo='{A_D6}'"),
    (f"$AsarBueno='{A_A9}'", f"$AsarBueno='{A_D6}'"),
    (f"$ZipRecHash='{Z_A9}'", f"$ZipRecHash='{Z_D6}'"),
    ("'Atlas\\actualizacion_unificada_20261218.json'", "'Atlas\\actualizacion_lanzador_20261219.json'"),
    ("$Confirmacion='ACTUALIZAR-UNIFICADA'\r\n$ConfirmacionRecuperar='RECUPERAR-UNIFICADA'",
     "$Confirmacion='ACTUALIZAR-LANZADOR'\r\n$ConfirmacionRecuperar='RECUPERAR-LANZADOR'\r\n"
     "$SelloRuta=Join-Path $LocalAppData 'Atlas\\actualizacion\\version_instalada.json'"),
    (' $temp="$destino.unificada-$PID.tmp"', ' $temp="$destino.lanzador-$PID.tmp"'),
    (" # Pareja compatible con identidad activa: la base exacta del equipo (Motor $MotorBueno + Desktop A9A0342E).\r\n"
     " Mover-Motor $MotorBueno $e.rama\r\n"
     " Copiar-Verificado $e.python_recuperacion $Unpacked $PyBueno\r\n"
     " Copiar-Verificado $e.asar_recuperacion $Asar $AsarBueno\r\n",
     " # Pareja compatible con identidad activa: la base exacta del equipo (Motor $MotorBueno + Desktop D6BFAFE0).\r\n"
     " Mover-Motor $MotorBueno $e.rama\r\n"
     " Copiar-Verificado $e.python_recuperacion $Unpacked $PyBueno\r\n"
     " Copiar-Verificado $e.asar_recuperacion $Asar $AsarBueno\r\n"
     " # El sello del par nuevo bloquearia el arranque de la base: se deja el sello previo (o ninguno).\r\n"
     " Restaurar-Sello $e\r\n"),
    ("$salida=Join-Path $env:TEMP ('atlas-unificada-' + [guid]::NewGuid().ToString('N'))",
     "$salida=Join-Path $env:TEMP ('atlas-lanzador-' + [guid]::NewGuid().ToString('N'))"),
    ("  @('atlas_core\\control_actualizacion.py','def certificado'),@('atlas_core\\numero_transporte.py','def'),@('atlas_core\\integridad_viaje.py','def'),@('atlas_core\\registro_eventos_operacionales.py','VINCULO_AMPLIADO'))",
     "  @('atlas_core\\control_actualizacion.py','def certificado'),@('atlas_core\\numero_transporte.py','def'),@('atlas_core\\integridad_viaje.py','def'),@('atlas_core\\registro_eventos_operacionales.py','VINCULO_AMPLIADO'),\r\n"
     "  @('scripts\\iniciar_atlas.ps1','$global:LASTEXITCODE = -1'),@('atlas_core\\control_actualizacion.py','def kits_cerrados'),@('atlas_core\\control_actualizacion.py','def sellar'),@('actualizar_atlas.py','control.kits_cerrados(base_local())'),@('atlas_core\\distribucion.py','SIN_PRUEBA_DE_ARRANQUE'))"),
    ("Anotar 'Motor nuevo: base 2dfb400 + F1 + actualizador protegido + P-026 + P-028 (ruta, transportes, integridad, 377119) presentes'",
     "Anotar 'Motor nuevo: base d0dec55 (F1, actualizador protegido, P-026, P-028, 377119) + lanzador corregido + guardia de kits + sello presentes'"),
    ("# --- Revertir / Recuperar ----",
     "# Misma regla que el lanzador (control_actualizacion.kits_cerrados): ningun otro kit a medias o con recuperacion fallida.\r\n"
     "function Kits-Cerrados {\r\n"
     " foreach($f in @(Get-ChildItem -LiteralPath (Join-Path $LocalAppData 'Atlas') -File -Filter 'actualizacion_*.json' -ErrorAction SilentlyContinue)) {\r\n"
     "  if ($f.FullName -ieq $Estado) { continue }\r\n"
     "  $j=Leer-Json $f.FullName\r\n"
     "  if (-not $j -or $j.estado -notin @('INSTALADA','RECUPERADA','ABORTADA_SIN_CAMBIOS')) { throw \"Kit sin cerrar: $($f.Name) ($(if ($j) { $j.estado } else { 'ilegible' })). Resolver antes de instalar.\" }\r\n"
     " }\r\n"
     "}\r\n"
     "# El manifiesto descargado de Drive debe describir exactamente este salto; su huella queda en el sello.\r\n"
     "function Verificar-Manifiesto {\r\n"
     " if (-not $ManifiestoDistribucion) { throw 'Falta -ManifiestoDistribucion (manifiesto.json de la distribucion, carpeta de Drive)' }\r\n"
     " $m=Get-Content -LiteralPath $ManifiestoDistribucion -Raw -Encoding UTF8 | ConvertFrom-Json\r\n"
     " $c=@{}; foreach($x in @($m.contenido)) { $c[$x.archivo]=$x.sha256 }\r\n"
     " $ret=$m.equipos.$Equipo.retorno\r\n"
     " if ($m.version -ne $Version -or $m.commit_motor -ne $MotorNuevo -or $m.zip.sha256 -ne $ZipHash -or $c['resources/app.asar'] -ne $AsarNuevo -or $c['resources/app.asar.unpacked/src/consulta_python.py'] -ne $PyNuevo -or -not $ret -or $ret.commit_motor -ne $MotorBueno -or $ret.zip.sha256 -ne $ZipRecHash) { throw \"Manifiesto no corresponde a $Version ($Equipo)\" }\r\n"
     " return (Huella $ManifiestoDistribucion)\r\n"
     "}\r\n"
     "# Sello del par instalado (actualizar_atlas.py --sellar-instalacion): el lanzador bloquea un retroceso local.\r\n"
     "function Sellar-Par($e) {\r\n"
     " $entorno=@{ATLAS_DATA_DIR=$RaizPublicada; LOCALAPPDATA=$LocalAppData}\r\n"
     " $s=Python-Json @('-B','-X','utf8','actualizar_atlas.py','--sellar-instalacion',\"`\"$ManifiestoDistribucion`\"\",'--sha256',$e.manifiesto_sha256,'--desktop-recursos',\"`\"$Resources`\"\") 300 $entorno\r\n"
     " if ($s.codigo -ne 0 -or -not $s.json -or $s.json.estado -ne 'SELLADA' -or $s.json.motor -ne $MotorNuevo) { throw \"Sello del par instalado fallido: codigo $($s.codigo) $($s.texto)\" }\r\n"
     " Anotar \"Par sellado ($Version): Motor $($MotorNuevo.Substring(0,7)) + paquete Desktop $(Corto $s.json.desktop_paquete_sha256)\"\r\n"
     "}\r\n"
     "function Restaurar-Sello($e) {\r\n"
     " if ($e.sello_previo) { Copy-Item -LiteralPath $e.sello_previo -Destination $SelloRuta -Force; return }\r\n"
     " Remove-Item -LiteralPath $SelloRuta -Force -ErrorAction SilentlyContinue\r\n"
     " if (Test-Path -LiteralPath $SelloRuta) { throw 'No se pudo retirar el sello del par' }\r\n"
     "}\r\n"
     "function Ruta-AccesoDirecto {\r\n"
     " if ($AccesoDirecto) { return $AccesoDirecto }\r\n"
     " if ($Sintetico) { throw 'Mundo sintetico: indicar -AccesoDirecto (nunca el oficial)' }\r\n"
     " Join-Path ([Environment]::GetFolderPath('Programs')) 'Atlas Viajes.lnk'\r\n"
     "}\r\n"
     "# El acceso directo debe invocar el lanzador del Motor instalado con -Command (forma oficial).\r\n"
     "function Verificar-AccesoDirecto {\r\n"
     " $lnk=Ruta-AccesoDirecto\r\n"
     " if (-not (Test-Path -LiteralPath $lnk -PathType Leaf)) { throw \"Acceso directo oficial ausente: $lnk\" }\r\n"
     " $l=(New-Object -ComObject WScript.Shell).CreateShortcut($lnk)\r\n"
     " $lanzador=Join-Path $Motor 'scripts\\iniciar_atlas.ps1'\r\n"
     " if ((Split-Path -Leaf $l.TargetPath) -ine 'powershell.exe' -or $l.Arguments -notmatch '(?i)-Command' -or $l.Arguments.IndexOf(\"& '$lanzador'\",[StringComparison]::OrdinalIgnoreCase) -lt 0) { throw \"El acceso directo no invoca el lanzador del Motor instalado: $($l.TargetPath) $($l.Arguments)\" }\r\n"
     " return $lnk\r\n"
     "}\r\n"
     "# Prueba obligatoria (18/12/2026): abrir Desktop por el acceso directo oficial con el Shell de Windows\r\n"
     "# (explorer.exe resuelve el .lnk como un doble clic) y comprobar lo que efectivamente se ejecuto:\r\n"
     "# la linea 'Actualizacion:' del registro de inicio con el commit del Motor que corrio, y la ventana de Desktop.\r\n"
     "function Probar-AccesoDirecto {\r\n"
     " $lnk=Verificar-AccesoDirecto\r\n"
     " if (@(Desktop-Abierto).Count) { throw 'Atlas Viajes ya estaba abierto: la prueba exige abrirlo desde el acceso directo' }\r\n"
     " $log=Join-Path $LocalAppData 'Atlas\\logs\\actualizacion_inicio.log'\r\n"
     " $previas=@(if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log -Encoding UTF8 }).Count\r\n"
     " $marcas=Join-Path $DesktopDir 'arranques_prueba.jsonl'   # solo el ejecutable sintetico la escribe\r\n"
     " $marcasPrevias=@(if (Test-Path -LiteralPath $marcas) { Get-Content -LiteralPath $marcas }).Count\r\n"
     " $asarAntes=Huella $Asar\r\n"
     " $t0=Get-Date\r\n"
     " Anotar \"Prueba de arranque por el acceso directo: $lnk\"\r\n"
     " Start-Process -FilePath (Join-Path $env:WINDIR 'explorer.exe') -ArgumentList \"`\"$lnk`\"\"\r\n"
     " $limite=$t0.AddSeconds($SegundosArranque); $proceso=$null; $nuevas=@()\r\n"
     " while ((Get-Date) -lt $limite) {\r\n"
     "  Start-Sleep -Milliseconds 500\r\n"
     "  $nuevas=@(if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log -Encoding UTF8 | Select-Object -Skip $previas })\r\n"
     "  if (@($nuevas | Where-Object { $_ -match 'no ejecutada' }).Count) { break }\r\n"
     "  if ($Sintetico) {\r\n"
     "   $m=@(if (Test-Path -LiteralPath $marcas) { Get-Content -LiteralPath $marcas | Select-Object -Skip $marcasPrevias })\r\n"
     "   if ($m.Count) { $proceso=$m[-1] | ConvertFrom-Json; break }\r\n"
     "  } else {\r\n"
     "   $proceso=@(Desktop-Abierto | Where-Object { $_.StartTime -ge $t0.AddSeconds(-2) -and $_.MainWindowHandle -ne [IntPtr]::Zero }) | Select-Object -First 1\r\n"
     "   if ($proceso) { break }\r\n"
     "  }\r\n"
     " }\r\n"
     " foreach($linea in $nuevas) { Anotar \"  inicio: $linea\" }\r\n"
     " $act=@($nuevas | Where-Object { $_ -match 'Actualizaci.{1,2}n: \\{' }) | Select-Object -Last 1\r\n"
     " if (@($nuevas | Where-Object { $_ -match 'no ejecutada' }).Count -or -not $act) { throw 'Prueba de arranque: el lanzador no abrio Desktop (ver registro de inicio)' }\r\n"
     " $j=($act -replace '^.*?Actualizaci.{1,2}n: ','') | ConvertFrom-Json\r\n"
     " if ($j.motor_antes -ne $MotorNuevo -or $j.estado -notin @('SIN_VERSION_PUBLICADA','SIN_VERIFICAR')) { throw \"Prueba de arranque: corrio otro Motor o un estado inesperado: $act\" }\r\n"
     " if (-not $proceso) { throw \"Prueba de arranque: Desktop no abrio su ventana en $SegundosArranque s\" }\r\n"
     " if ((Huella $Asar) -ne $asarAntes -or $asarAntes -ne $AsarNuevo -or (Git rev-parse HEAD) -ne $MotorNuevo) { throw 'Prueba de arranque: Motor o Desktop cambiaron durante el arranque' }\r\n"
     " $r=[ordered]@{acceso_directo=$lnk; estado=$j.estado; motor=$j.motor_antes; asar=$asarAntes}\r\n"
     " if ($Sintetico) { $r.desktop_pid=$proceso.pid; $r.desktop=$proceso.exe } else { $r.desktop_pid=$proceso.Id; $r.desktop=$proceso.Path; $r.inicio=$proceso.StartTime.ToString('s'); $r.ventana=$proceso.MainWindowTitle }\r\n"
     " Anotar \"Arranque por el acceso directo: Motor $($j.motor_antes.Substring(0,7)) ($($j.estado)); Desktop PID $($r.desktop_pid) $($r.desktop) con ASAR $(Corto $asarAntes)\"\r\n"
     " return $r\r\n"
     "}\r\n"
     "\r\n"
     "# --- Revertir / Recuperar ----"),
    ("if (-not $Paquete) { throw 'Falta -Paquete (desktop-16b3bf0-d6bfafe0.zip)' }; Exigir-Huella $Paquete $ZipHash\r\n"
     "if (-not $PaqueteRecuperacion) { throw 'Falta -PaqueteRecuperacion (desktop-95d47b7-a9a0342e.zip)' }; Exigir-Huella $PaqueteRecuperacion $ZipRecHash",
     "if (-not $Paquete) { throw 'Falta -Paquete (desktop-16b3bf0-d6bfafe0.zip)' }; Exigir-Huella $Paquete $ZipHash\r\n"
     "if (-not $PaqueteRecuperacion) { throw 'Falta -PaqueteRecuperacion (desktop-16b3bf0-d6bfafe0.zip, el mismo de la base)' }; Exigir-Huella $PaqueteRecuperacion $ZipRecHash\r\n"
     "$hashManifiesto=Verificar-Manifiesto\r\n"
     "Kits-Cerrados\r\n"
     "[void](Verificar-AccesoDirecto)"),
    ("if (-not (GitOk merge-base --is-ancestor $MotorNuevo $MotorPublicado)) { throw 'd0dec55 no esta en la rama publicada' }",
     f"if (-not (GitOk merge-base --is-ancestor $MotorNuevo $MotorPublicado)) {{ throw '{M7} no esta en la rama publicada' }}"),
    ('Anotar "Equipo $Equipo; base $MB + A9A0342E + 36B58BD4; paquetes verificados; remoto d0dec55 / $($PublicadoBueno.Substring(0,7)) ($RamaBueno); tareas: $tareasInfo"',
     f'Anotar "Equipo $Equipo; base $MB + D6BFAFE0 + 36B58BD4; paquetes y manifiesto $Version verificados; acceso directo oficial verificado; remoto {M7} / $($PublicadoBueno.Substring(0,7)) ($RamaBueno); tareas: $tareasInfo"'),
    ("$raizBackup=Join-Path $LocalAppData ('Atlas\\respaldo-unificada-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))",
     "$raizBackup=Join-Path $LocalAppData ('Atlas\\respaldo-lanzador-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))"),
    ("$staging=Join-Path $raizBackup 'candidato'; $stagingRec=Join-Path $raizBackup 'recuperacion-95d47b7'",
     "$staging=Join-Path $raizBackup 'candidato'; $stagingRec=Join-Path $raizBackup 'recuperacion-16b3bf0'"),
    ("$originalAsar=Join-Path $raizBackup 'original-a9a0342e.asar'",
     "$originalAsar=Join-Path $raizBackup 'original-d6bfafe0.asar'"),
    ("$respaldoRama='respaldo/antes-unificada-' + (Get-Date -Format 'yyyyMMdd-HHmmss')",
     "$respaldoRama='respaldo/antes-lanzador-' + (Get-Date -Format 'yyyyMMdd-HHmmss')\r\n"
     "$selloPrevio=''\r\n"
     "if (Test-Path -LiteralPath $SelloRuta) {\r\n"
     " $selloPrevio=Join-Path $raizBackup 'version_instalada.previa.json'\r\n"
     " Copy-Item -LiteralPath $SelloRuta -Destination $selloPrevio\r\n"
     " if ((Huella $selloPrevio) -ne (Huella $SelloRuta)) { throw 'Respaldo del sello previo no verificado' }\r\n"
     "}"),
    (" tareas=@($tareas | ForEach-Object {@{ruta=$_.TaskPath;nombre=$_.TaskName}}); log=$script:Log}",
     " tareas=@($tareas | ForEach-Object {@{ruta=$_.TaskPath;nombre=$_.TaskName}}); log=$script:Log\r\n"
     " version=$Version; manifiesto=$ManifiestoDistribucion; manifiesto_sha256=$hashManifiesto; sello_previo=$selloPrevio}"),
    (" Anotar 'Motor en d0dec55'", f" Anotar 'Motor en {M7}'"),
    (" if ($PruebaFalla -eq 'despues_asar') { throw 'PRUEBA: falla tras Desktop' }\r\n"
     " Identidad-Activa\r\n"
     " if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron durante actualizacion' }\r\n"
     " $e.estado='INSTALADA'; $e.instalada_en=(Get-Date).ToString('s'); Escribir-Json $Estado $e\r\n"
     " Reanudar-Tareas $e\r\n"
     " Anotar 'INSTALADA: Motor d0dec55 verificado antes de Desktop D6BFAFE0; tareas restituidas; Desktop permanece cerrado.'",
     " if ($PruebaFalla -eq 'despues_asar') { throw 'PRUEBA: falla tras Desktop' }\r\n"
     " Identidad-Activa\r\n"
     " if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron durante actualizacion' }\r\n"
     " Sellar-Par $e\r\n"
     " if ($PruebaFalla -eq 'despues_sello') { throw 'PRUEBA: falla tras sellar' }\r\n"
     " $e.estado='INSTALADA'; $e.instalada_en=(Get-Date).ToString('s'); Escribir-Json $Estado $e\r\n"
     " # Con INSTALADA escrita (la guardia del lanzador exige kits cerrados) y el PULL aun pausado.\r\n"
     " $e.arranque=Probar-AccesoDirecto; Escribir-Json $Estado $e\r\n"
     " Reanudar-Tareas $e\r\n"
     f" Anotar 'INSTALADA: Motor {M7} verificado antes de Desktop D6BFAFE0; par sellado; Desktop abierto por el acceso directo oficial; tareas restituidas.'"),
    (" try {\r\n  Recuperar-Compatible $e\r\n  if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron; tareas permanecen pausadas' }",
     " try {\r\n  # La prueba de arranque pudo dejar Desktop abierto: se cierra antes de recuperar.\r\n"
     "  if (@(Desktop-Abierto).Count) { [void](Cerrar-Desktop) }\r\n"
     "  Recuperar-Compatible $e\r\n  if (@(Comparar-Huellas $antes (Huellas-Kit)).Count) { throw 'Datos cambiaron; tareas permanecen pausadas' }"),
], "actualizar.ps1")
s = s.replace("A9A0342E", "D6BFAFE0")
restos = [v for v in (M_D0[:7] + "x", M_2D, M_2D[:7], A_A9, Z_A9, "a9a0342e", "95d47b7", "unificada", "UNIFICADA", "d0dec55 verificado")
          if v in s]
# d0dec55 aparece a proposito como base ($MotorViejo, comentarios); 2dfb400 solo en comentarios heredados.
restos = [v for v in restos if not (v == M_2D[:7] and all("2dfb400" not in l or l.lstrip().startswith("#")
                                                          for l in s.splitlines()))]
restos = [v for v in restos if v not in ("unificada",) or "unificada" in s.replace("unificada_20261218", "").replace("entrega/unificada-20261218", "")]
if restos:
    raise SystemExit(f"actualizar.ps1 conserva identificadores viejos: {restos}")
escribir("actualizar.ps1", s)

r = leer("respaldar.ps1")
r = sust(r, [
    ('Iniciar-Registro "respaldo-unificada-$($Equipo.ToLower())"', 'Iniciar-Registro "respaldo-lanzador-$($Equipo.ToLower())"'),
    ("$raizBackup=Join-Path $LocalAppData ('Atlas\\respaldo-datos-unificada-' + $id)",
     "$raizBackup=Join-Path $LocalAppData ('Atlas\\respaldo-datos-lanzador-' + $id)"),
], "respaldar.ps1")
if "unificada" in r.lower().replace("unificada_20261218", ""):
    raise SystemExit("respaldar.ps1 conserva 'unificada'")
escribir("respaldar.ps1", r)
print("OK", VERSION)
