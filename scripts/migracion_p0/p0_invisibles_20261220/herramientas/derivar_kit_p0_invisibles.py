"""Deriva actualizar.ps1, respaldar.ps1 y validar.ps1 del kit P0 GUIAS INVISIBLES 20261220 a partir del
kit LANZADOR 20261219 (8b10c09), con sustituciones explicitas; falla si una sustitucion no aparece
exactamente una vez o si queda un identificador del destino viejo.

    python -I derivar_kit_p0_invisibles.py <carpeta lanzador_20261219> <carpeta p0_invisibles_20261220> <commit Motor>

Base = retorno: P0-20261219-AD3D28A (Motor ad3d28a + Desktop 16b3bf0, ASAR D6BFAFE0), instalada en CASA el
18/12/2026. Destino: Motor <commit> + Desktop 2b72f68 (ASAR E9F14749, consulta_python sin cambios).
Se conservan intactos: sello del par, guardia de kits, prueba de arranque por el acceso directo oficial,
preflight de custodia y 9145, compuerta del Motor (solo se agregan marcas) y recuperacion a la base exacta."""
import io
import sys
from pathlib import Path

origen, destino, M_NEW = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
assert len(M_NEW) == 40 and M_NEW == M_NEW.lower()
M7 = M_NEW[:7]
FECHA = "2026-12-20"
VERSION = f"P0-20261220-{M7.upper()}"
M_AD = "ad3d28a63b83f3722749e13804634a4fcc75c8a8"
M_D0 = "d0dec552940de56372c19286faa3b925ea2f1075"
A_D6 = "d6bfafe0e210e29414735c2b271a3221215d880913160c56918856847c7eac45"
A_E9 = "e9f1474910368602bdf64ebad3dbf6f98165c817d6404ff4b917c661a14973d0"
Z_D6 = "0673aed40a280f97fbbd25f9571ae89d71f3f7c0fc6d14d42281bb3220b22f02"
Z_F4 = "f412646fa7ba7ebc1479c3fe5ced47f577acdc8b67920f433fcfb42ef8aa629b"
ZIP_NUEVO = "desktop-2b72f68-e9f14749.zip"
# Manifiesto de AD3D28A en Drive (distribucion/desktop/2026-12-19), verificado por descarga el 18/12/2026.
DRIVE_AD = "1nAKD0Rl20ritGq1-0aUUHADoI3dfY009"
SHA_AD = "e948436bc9d7cfef8169299355c9e936789c325f38d477a5a834dd97b2cce76a"


def leer(n):
    return io.open(origen / n, encoding="utf-8-sig", newline="").read()


def escribir(n, s, bom=True):
    io.open(destino / n, "w", encoding="utf-8-sig" if bom else "utf-8", newline="").write(s)


def sust(s, pares, nombre):
    for a, b in pares:
        if s.count(a) != 1:
            raise SystemExit(f"{nombre}: {s.count(a)} apariciones de {a[:80]!r}")
        s = s.replace(a, b)
    return s


s = leer("actualizar.ps1")
s = sust(s, [
    ("# Distribucion LANZADOR 20261219 (P0-20261219-AD3D28A): correccion del arranque por el acceso directo oficial,\r\n"
     "# guardia de kits sin cerrar y sello del par instalado. CASA (y OFICINA una vez en la base). Sin cambios de Desktop.\r\n"
     "# Kit derivado de unificada_20261218 (c61584f) por herramientas/derivar_kit_lanzador.py.\r\n"
     "# Base = retorno: Motor d0dec55 + Desktop 16b3bf0 (ASAR D6BFAFE0), instalada en CASA el 18/12/2026.\r\n"
     "# Destino: Motor ad3d28a + el mismo Desktop. Recuperacion automatica y manual: la base exacta.\r\n",
     f"# Distribucion P0 GUIAS INVISIBLES 20261220 ({VERSION}): ninguna guia ingresada queda invisible (P-036, 494023).\r\n"
     "# Tarjetas de Revision para transporte ausente/invalido y lecturas inconsistentes, resultado por imagen en Desktop.\r\n"
     "# Kit derivado de lanzador_20261219 (8b10c09) por herramientas/derivar_kit_p0_invisibles.py.\r\n"
     "# Base = retorno: Motor ad3d28a + Desktop 16b3bf0 (ASAR D6BFAFE0), P0-20261219-AD3D28A, CASA 18/12/2026.\r\n"
     f"# Destino: Motor {M7} + Desktop 2b72f68 (ASAR E9F14749). Recuperacion automatica y manual: la base exacta.\r\n"),
    ('Iniciar-Registro "kit-lanzador-$($Equipo.ToLower())"', 'Iniciar-Registro "kit-p0-invisibles-$($Equipo.ToLower())"'),
    ("'Atlas\\actualizacion_lanzador_20261219.lock'", "'Atlas\\actualizacion_p0_invisibles_20261220.lock'"),
    ("# Base = recuperacion: Motor d0dec55 + ASAR D6BFAFE0 (distribucion P0-20261218-D0DEC55, CASA 18/12).\r\n"
     f"$MotorViejo='{M_D0}'\r\n"
     f"$RamaBueno='entrega/unificada-20261218/motor'; $PublicadoBueno='{M_D0}'",
     "# Base = recuperacion: Motor ad3d28a + ASAR D6BFAFE0 (distribucion P0-20261219-AD3D28A, CASA 18/12).\r\n"
     f"$MotorViejo='{M_AD}'\r\n"
     f"$RamaBueno='entrega/lanzador-20261219/motor'; $PublicadoBueno='{M_AD}'"),
    (f"$MotorNuevo='{M_AD}'\r\n$MotorPublicado='{M_AD}'\r\n$RamaRemota='entrega/lanzador-20261219/motor'\r\n"
     "$Version='P0-20261219-AD3D28A'",
     f"$MotorNuevo='{M_NEW}'\r\n$MotorPublicado='{M_NEW}'\r\n$RamaRemota='entrega/p0-invisibles-20261220/motor'\r\n"
     f"$Version='{VERSION}'"),
    (f"$AsarNuevo='{A_D6}'", f"$AsarNuevo='{A_E9}'"),
    (f"$ZipHash='{Z_D6}'", f"$ZipHash='{Z_F4}'"),
    ("'Atlas\\actualizacion_lanzador_20261219.json'", "'Atlas\\actualizacion_p0_invisibles_20261220.json'"),
    ("$Confirmacion='ACTUALIZAR-LANZADOR'\r\n$ConfirmacionRecuperar='RECUPERAR-LANZADOR'",
     "$Confirmacion='ACTUALIZAR-P0-INVISIBLES'\r\n$ConfirmacionRecuperar='RECUPERAR-P0-INVISIBLES'"),
    (' $temp="$destino.lanzador-$PID.tmp"', ' $temp="$destino.p0-invisibles-$PID.tmp"'),
    ("$salida=Join-Path $env:TEMP ('atlas-lanzador-' + [guid]::NewGuid().ToString('N'))",
     "$salida=Join-Path $env:TEMP ('atlas-p0-invisibles-' + [guid]::NewGuid().ToString('N'))"),
    ("@('atlas_core\\distribucion.py','SIN_PRUEBA_DE_ARRANQUE'))",
     "@('atlas_core\\distribucion.py','SIN_PRUEBA_DE_ARRANQUE'),\r\n"
     "  @('atlas_core\\visibilidad_documentos.py','def reconciliar_bandeja_segura'),@('atlas_core\\sugerencias_transporte.py','def candidatos_viaje'),@('sincronizar_mobile_cloud.py','visibilidad_documentos'),@('atlas_core\\acciones_operacionales.py','DOCUMENTO_CONFIRMAR_LECTURA'),@('resumen_procesamiento_desktop.py','DUPLICADO'))"),
    ("Anotar 'Motor nuevo: base d0dec55 (F1, actualizador protegido, P-026, P-028, 377119) + lanzador corregido + guardia de kits + sello presentes'",
     "Anotar 'Motor nuevo: base ad3d28a (F1, actualizador protegido, P-026, P-028, 377119, lanzador, guardia de kits, sello) + guias invisibles P-036 presentes'"),
    ("if (-not $Paquete) { throw 'Falta -Paquete (desktop-16b3bf0-d6bfafe0.zip)' }",
     f"if (-not $Paquete) {{ throw 'Falta -Paquete ({ZIP_NUEVO})' }}"),
    ("if (-not (GitOk merge-base --is-ancestor $MotorNuevo $MotorPublicado)) { throw 'ad3d28a no esta en la rama publicada' }",
     f"if (-not (GitOk merge-base --is-ancestor $MotorNuevo $MotorPublicado)) {{ throw '{M7} no esta en la rama publicada' }}"),
    ("remoto ad3d28a / $($PublicadoBueno.Substring(0,7)) ($RamaBueno)",
     f"remoto {M7} / $($PublicadoBueno.Substring(0,7)) ($RamaBueno)"),
    ("$raizBackup=Join-Path $LocalAppData ('Atlas\\respaldo-lanzador-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))",
     "$raizBackup=Join-Path $LocalAppData ('Atlas\\respaldo-p0-invisibles-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))"),
    ("$respaldoRama='respaldo/antes-lanzador-' + (Get-Date -Format 'yyyyMMdd-HHmmss')",
     "$respaldoRama='respaldo/antes-p0-invisibles-' + (Get-Date -Format 'yyyyMMdd-HHmmss')"),
    (" Anotar 'Motor en ad3d28a'", f" Anotar 'Motor en {M7}'"),
    (" Anotar 'Desktop en D6BFAFE0 (16b3bf0)'", " Anotar 'Desktop en E9F14749 (2b72f68)'"),
    (" Anotar 'INSTALADA: Motor ad3d28a verificado antes de Desktop D6BFAFE0; par sellado; Desktop abierto por el acceso directo oficial; tareas restituidas.'",
     f" Anotar 'INSTALADA: Motor {M7} verificado antes de Desktop E9F14749; par sellado; Desktop abierto por el acceso directo oficial; tareas restituidas.'"),
], "actualizar.ps1")
restos = [v for v in (M_D0, "d0dec55", "D0DEC55", "unificada", "actualizacion_lanzador", "LANZADOR", "kit-lanzador",
                      "respaldo-lanzador", "ad3d28a verificado", "Motor en ad3d28a", Z_D6[:12] + "x")
          if v in s]
if restos:
    raise SystemExit(f"actualizar.ps1 conserva identificadores viejos: {restos}")
# ZipRecHash y AsarViejo/AsarBueno siguen siendo los de la base D6BFAFE0; el ZIP nuevo solo en ZipHash.
assert s.count(Z_D6) == 1 and s.count(Z_F4) == 1 and s.count(A_E9) == 1 and s.count(M_NEW) == 2
escribir("actualizar.ps1", s)

r = leer("respaldar.ps1")
r = sust(r, [
    ('Iniciar-Registro "respaldo-lanzador-$($Equipo.ToLower())"', 'Iniciar-Registro "respaldo-p0-invisibles-$($Equipo.ToLower())"'),
    ("$raizBackup=Join-Path $LocalAppData ('Atlas\\respaldo-datos-lanzador-' + $id)",
     "$raizBackup=Join-Path $LocalAppData ('Atlas\\respaldo-datos-p0-invisibles-' + $id)"),
], "respaldar.ps1")
if "lanzador" in r.lower():
    raise SystemExit("respaldar.ps1 conserva 'lanzador'")
escribir("respaldar.ps1", r)

v = leer("validar.ps1")
v = sust(v, [
    ("# Validacion aislada del kit LANZADOR 20261219 (CASA u OFICINA). Derivada de unificada_20261218 (c61584f).",
     "# Validacion aislada del kit P0 GUIAS INVISIBLES 20261220 (CASA u OFICINA). Derivada de lanzador_20261219 (8b10c09)."),
    ("$estado=Join-Path $local 'Atlas\\actualizacion_lanzador_20261219.json'",
     "$estado=Join-Path $local 'Atlas\\actualizacion_p0_invisibles_20261220.json'"),
    ("$A=@('-Aplicar','-Confirmo','ACTUALIZAR-LANZADOR',", "$A=@('-Aplicar','-Confirmo','ACTUALIZAR-P0-INVISIBLES',"),
    ("$iDesktop=$texto.IndexOf('Desktop en D6BFAFE0')", "$iDesktop=$texto.IndexOf('Desktop en E9F14749')"),
    ("branch --list 'respaldo/antes-lanzador-*'", "branch --list 'respaldo/antes-p0-invisibles-*'"),
    ("(Run @('-Operacion','Revertir','-Aplicar','-Confirmo','RECUPERAR-LANZADOR'))",
     "(Run @('-Operacion','Revertir','-Aplicar','-Confirmo','RECUPERAR-P0-INVISIBLES'))"),
    ("(-not (Salida 'Desktop en D6BFAFE0'))", "(-not (Salida 'Desktop en E9F14749'))"),
    ("(Run @('-Operacion','Recuperar','-Aplicar','-Confirmo','RECUPERAR-LANZADOR'))",
     "(Run @('-Operacion','Recuperar','-Aplicar','-Confirmo','RECUPERAR-P0-INVISIBLES'))"),
    ("@('-Aplicar','-Confirmo','ACTUALIZAR-LANZADOR','-SegundosArranque','20')",
     "@('-Aplicar','-Confirmo','ACTUALIZAR-P0-INVISIBLES','-SegundosArranque','20')"),
    ("$previo=@{version='P0-20261218-D0DEC55'; rama=$H.ramaBueno; commit=$H.bueno; fecha='2026-12-18'; "
     "drive='1FiMYictG1UZmOq4oPnruhk5JLNMX23nl'; sha='62a0aecaac94faf5d8a5058c2ad650adc6a87b091d3e2db0052d6004bed30922'}",
     f"$previo=@{{version='P0-20261219-AD3D28A'; rama=$H.ramaBueno; commit=$H.bueno; fecha='2026-12-19'; "
     f"drive='{DRIVE_AD}'; sha='{SHA_AD}'}}"),
    # Desde este kit el destino trae OTRO Desktop: el manifiesto sintetico declara el tamano real del ASAR nuevo
    # (el sello compara bytes y SHA-256 con los recursos instalados), leido del propio paquete.
    ("# Manifiesto sintetico con los mismos campos que el kit coteja.\r\n",
     "# Manifiesto sintetico con los mismos campos que el kit coteja (tamano del ASAR nuevo leido del paquete).\r\n"
     "Add-Type -AssemblyName System.IO.Compression.FileSystem\r\n"
     "$zipNuevo=[IO.Compression.ZipFile]::OpenRead($Paquete)\r\n"
     "try { $bytesAsarNuevo=@($zipNuevo.Entries | Where-Object { ($_.FullName -replace '\\\\','/') -eq 'resources/app.asar' })[0].Length } finally { $zipNuevo.Dispose() }\r\n"
     "if (-not $bytesAsarNuevo) { throw 'El paquete no contiene resources/app.asar' }\r\n"),
    ("[ordered]@{archivo='resources/app.asar'; bytes=(Get-Item $asarReal).Length; sha256=$H.asarNuevo.ToLower()}",
     "[ordered]@{archivo='resources/app.asar'; bytes=$bytesAsarNuevo; sha256=$H.asarNuevo.ToLower()}"),
    # Retroceso local real de este salto: volver al ASAR de la base (D6BFAFE0, el instalado hoy). Luego se
    # restituye el ASAR que dejo el kit (antes se copiaba el real, que coincidia con el destino).
    (" $asarAnterior=@(Get-ChildItem $realResources -Filter 'app.asar.antes-*' | Sort-Object LastWriteTime -Descending)[0].FullName\r\n"
     " Copy-Item $asarAnterior \"$res\\app.asar\" -Force\r\n",
     " $asarInstalado=Join-Path $world 'app.asar.instalado'; Copy-Item \"$res\\app.asar\" $asarInstalado -Force\r\n"
     " if ((Get-FileHash $asarInstalado).Hash -ne $H.asarNuevo) { throw 'El mundo no tiene el ASAR nuevo antes del ensayo de retroceso' }\r\n"
     " Copy-Item $asarReal \"$res\\app.asar\" -Force\r\n"),
    (" Check 'acceso directo: retroceso local de Desktop (ASAR anterior) NO abre' (Bloquea 'divergente')\r\n"
     " Copy-Item $asarReal \"$res\\app.asar\" -Force\r\n",
     " Check 'acceso directo: retroceso local de Desktop (ASAR de la base) NO abre' (Bloquea 'divergente')\r\n"
     " Copy-Item $asarInstalado \"$res\\app.asar\" -Force\r\n"),
], "validar.ps1")
if any(x in v for x in ("LANZADOR", "actualizacion_lanzador", "D0DEC55", "D6BFAFE0'", "antes-lanzador")):
    raise SystemExit("validar.ps1 conserva identificadores viejos")
escribir("validar.ps1", v, bom=False)
print("OK", VERSION, FECHA)
