"""Deriva actualizar.ps1, respaldar.ps1 y validar.ps1 del kit P-036 FASE 2 20261221 a partir del kit
P0 GUIAS INVISIBLES 20261220 (b747a79), con sustituciones explicitas; falla si una sustitucion no aparece el
numero de veces esperado o si queda un identificador del destino o de la base viejos.

    python -I derivar_kit_p036_fase2.py <carpeta p0_invisibles_20261220> <carpeta p036_fase2_20261221> \
        <commit Motor> <commit Desktop> <sha256 ASAR nuevo> <sha256 ZIP nuevo>

Base = retorno: P0-20261220-A106831 (Motor a106831 + Desktop 2b72f68, ASAR E9F14749), instalada en CASA el
18/12/2026. Destino: Motor <commit> + Desktop <commit> (ASAR nuevo, consulta_python sin cambios).
Se conservan intactos: sello del par, guardia de kits, prueba de arranque por el acceso directo oficial,
preflight de custodia y 9145, compuerta del Motor (solo se agregan marcas) y recuperacion a la base exacta."""
import io
import sys
from pathlib import Path

origen, destino = Path(sys.argv[1]), Path(sys.argv[2])
M_NEW, D_NEW, A_NEW, Z_NEW = sys.argv[3], sys.argv[4], sys.argv[5].lower(), sys.argv[6].lower()
assert len(M_NEW) == 40 and M_NEW == M_NEW.lower() and len(D_NEW) == 40 and len(A_NEW) == 64 and len(Z_NEW) == 64
M7, D7, A8 = M_NEW[:7], D_NEW[:7], A_NEW[:8].upper()
FECHA = "2026-12-21"
VERSION = f"P0-20261221-{M7.upper()}"
M_A1 = "a1068315d24f4695139b123cb2d733262152ebe4"
M_AD = "ad3d28a63b83f3722749e13804634a4fcc75c8a8"
A_D6 = "d6bfafe0e210e29414735c2b271a3221215d880913160c56918856847c7eac45"
A_E9 = "e9f1474910368602bdf64ebad3dbf6f98165c817d6404ff4b917c661a14973d0"
Z_D6 = "0673aed40a280f97fbbd25f9571ae89d71f3f7c0fc6d14d42281bb3220b22f02"
Z_F4 = "f412646fa7ba7ebc1479c3fe5ced47f577acdc8b67920f433fcfb42ef8aa629b"
ZIP_BASE = "desktop-2b72f68-e9f14749.zip"
ZIP_NUEVO = f"desktop-{D7}-{A_NEW[:8]}.zip"
# Manifiesto de A106831 en Drive (distribucion/desktop/2026-12-20), verificado por descarga el 18/12/2026.
DRIVE_A1 = "1Bsbbbxke5i8ujLIvxsOJvwQL86FcS2at"
SHA_A1 = "28ee8f855b6dd98cd40c960954b7eb7f0d9fe9a75237b06909f072365310f500"


def leer(n):
    return io.open(origen / n, encoding="utf-8-sig", newline="").read()


def escribir(n, s, bom=True):
    io.open(destino / n, "w", encoding="utf-8-sig" if bom else "utf-8", newline="").write(s)


def sust(s, pares, nombre):
    for par in pares:
        a, b = par[0], par[1]
        veces = par[2] if len(par) > 2 else 1
        if s.count(a) != veces:
            raise SystemExit(f"{nombre}: {s.count(a)} apariciones (se esperaban {veces}) de {a[:80]!r}")
        s = s.replace(a, b)
    return s


s = leer("actualizar.ps1")
s = sust(s, [
    ("# Distribucion P0 GUIAS INVISIBLES 20261220 (P0-20261220-A106831): ninguna guia ingresada queda invisible (P-036, 494023).\r\n"
     "# Tarjetas de Revision para transporte ausente/invalido y lecturas inconsistentes, resultado por imagen en Desktop.\r\n"
     "# Kit derivado de lanzador_20261219 (8b10c09) por herramientas/derivar_kit_p0_invisibles.py.\r\n"
     "# Base = retorno: Motor ad3d28a + Desktop 16b3bf0 (ASAR D6BFAFE0), P0-20261219-AD3D28A, CASA 18/12/2026.\r\n"
     "# Destino: Motor a106831 + Desktop 2b72f68 (ASAR E9F14749). Recuperacion automatica y manual: la base exacta.\r\n",
     f"# Distribucion P-036 FASE 2 20261221 ({VERSION}): tarjetas de discrepancia sin suposiciones, exclusion y espera\r\n"
     "# reversibles, folio corregible, sugerencias explicadas, navegacion caso/decision y aviso de B1 en Revision.\r\n"
     "# Kit derivado de p0_invisibles_20261220 (b747a79) por herramientas/derivar_kit_p036_fase2.py.\r\n"
     "# Base = retorno: Motor a106831 + Desktop 2b72f68 (ASAR E9F14749), P0-20261220-A106831, CASA 18/12/2026.\r\n"
     f"# Destino: Motor {M7} + Desktop {D7} (ASAR {A8}). Recuperacion automatica y manual: la base exacta.\r\n"),
    ('Iniciar-Registro "kit-p0-invisibles-$($Equipo.ToLower())"', 'Iniciar-Registro "kit-p036-fase2-$($Equipo.ToLower())"'),
    ("'Atlas\\actualizacion_p0_invisibles_20261220.lock'", "'Atlas\\actualizacion_p036_fase2_20261221.lock'"),
    ("# Base = recuperacion: Motor ad3d28a + ASAR D6BFAFE0 (distribucion P0-20261219-AD3D28A, CASA 18/12).\r\n"
     f"$MotorViejo='{M_AD}'\r\n"
     f"$RamaBueno='entrega/lanzador-20261219/motor'; $PublicadoBueno='{M_AD}'",
     "# Base = recuperacion: Motor a106831 + ASAR E9F14749 (distribucion P0-20261220-A106831, CASA 18/12).\r\n"
     f"$MotorViejo='{M_A1}'\r\n"
     f"$RamaBueno='entrega/p0-invisibles-20261220/motor'; $PublicadoBueno='{M_A1}'"),
    (f"$MotorNuevo='{M_A1}'\r\n$MotorPublicado='{M_A1}'\r\n$RamaRemota='entrega/p0-invisibles-20261220/motor'\r\n"
     "$Version='P0-20261220-A106831'",
     f"$MotorNuevo='{M_NEW}'\r\n$MotorPublicado='{M_NEW}'\r\n$RamaRemota='entrega/p036-fase2-20261221/motor'\r\n"
     f"$Version='{VERSION}'"),
    (f"$AsarViejo='{A_D6}'", f"$AsarViejo='{A_E9}'"),
    (f"$AsarNuevo='{A_E9}'", f"$AsarNuevo='{A_NEW}'"),
    (f"$AsarBueno='{A_D6}'", f"$AsarBueno='{A_E9}'"),
    (f"$ZipHash='{Z_F4}'", f"$ZipHash='{Z_NEW}'"),
    (f"$ZipRecHash='{Z_D6}'", f"$ZipRecHash='{Z_F4}'"),
    ("'Atlas\\actualizacion_p0_invisibles_20261220.json'", "'Atlas\\actualizacion_p036_fase2_20261221.json'"),
    ("$Confirmacion='ACTUALIZAR-P0-INVISIBLES'\r\n$ConfirmacionRecuperar='RECUPERAR-P0-INVISIBLES'",
     "$Confirmacion='ACTUALIZAR-P036-FASE2'\r\n$ConfirmacionRecuperar='RECUPERAR-P036-FASE2'"),
    (' $temp="$destino.p0-invisibles-$PID.tmp"', ' $temp="$destino.p036-fase2-$PID.tmp"'),
    ("$salida=Join-Path $env:TEMP ('atlas-p0-invisibles-' + [guid]::NewGuid().ToString('N'))",
     "$salida=Join-Path $env:TEMP ('atlas-p036-fase2-' + [guid]::NewGuid().ToString('N'))"),
    ("@('resumen_procesamiento_desktop.py','DUPLICADO'))",
     "@('resumen_procesamiento_desktop.py','DUPLICADO'),\r\n"
     "  @('atlas_core\\acciones_operacionales.py','DOCUMENTO_EXCLUIR_OPERACION'),@('atlas_core\\acciones_operacionales.py','DOCUMENTO_ESPERA_INFORMACION_EXTERNA'),@('atlas_core\\visibilidad_documentos.py','def ampliar_alcance'),@('atlas_core\\b1_operador.py','def _revision_varios_datos'),@('atlas_core\\investigacion_documental.py','EXCLUIDA_DE_OPERACION'))"),
    ("Anotar 'Motor nuevo: base ad3d28a (F1, actualizador protegido, P-026, P-028, 377119, lanzador, guardia de kits, sello) + guias invisibles P-036 presentes'",
     "Anotar 'Motor nuevo: base a106831 (F1, actualizador protegido, P-026, P-028, 377119, lanzador, guardia de kits, sello, guias invisibles P-036) + P-036 fase 2 presentes'"),
    (f"if (-not $Paquete) {{ throw 'Falta -Paquete ({ZIP_BASE})' }}",
     f"if (-not $Paquete) {{ throw 'Falta -Paquete ({ZIP_NUEVO})' }}"),
    ("throw 'Falta -PaqueteRecuperacion (desktop-16b3bf0-d6bfafe0.zip, el mismo de la base)'",
     f"throw 'Falta -PaqueteRecuperacion ({ZIP_BASE}, el mismo de la base)'"),
    ("{ throw 'a106831 no esta en la rama publicada' }", f"{{ throw '{M7} no esta en la rama publicada' }}"),
    ("remoto a106831 / $($PublicadoBueno.Substring(0,7)) ($RamaBueno)",
     f"remoto {M7} / $($PublicadoBueno.Substring(0,7)) ($RamaBueno)"),
    ("$stagingRec=Join-Path $raizBackup 'recuperacion-16b3bf0'", "$stagingRec=Join-Path $raizBackup 'recuperacion-2b72f68'"),
    ("$originalAsar=Join-Path $raizBackup 'original-d6bfafe0.asar'", "$originalAsar=Join-Path $raizBackup 'original-e9f14749.asar'"),
    ("$raizBackup=Join-Path $LocalAppData ('Atlas\\respaldo-p0-invisibles-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))",
     "$raizBackup=Join-Path $LocalAppData ('Atlas\\respaldo-p036-fase2-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))"),
    ("$respaldoRama='respaldo/antes-p0-invisibles-' + (Get-Date -Format 'yyyyMMdd-HHmmss')",
     "$respaldoRama='respaldo/antes-p036-fase2-' + (Get-Date -Format 'yyyyMMdd-HHmmss')"),
    (" Anotar 'Motor en a106831'", f" Anotar 'Motor en {M7}'"),
    (" Anotar 'Desktop en E9F14749 (2b72f68)'", f" Anotar 'Desktop en {A8} ({D7})'"),
    (" Anotar 'INSTALADA: Motor a106831 verificado antes de Desktop E9F14749; par sellado; Desktop abierto por el acceso directo oficial; tareas restituidas.'",
     f" Anotar 'INSTALADA: Motor {M7} verificado antes de Desktop {A8}; par sellado; Desktop abierto por el acceso directo oficial; tareas restituidas.'"),
    # Mensajes que nombran la base (D6BFAFE0) pasan a la base nueva (E9F14749).
    ("(Motor $MotorBueno + Desktop D6BFAFE0)", "(Motor $MotorBueno + Desktop E9F14749)"),
    ("($MB + D6BFAFE0)", "($MB + E9F14749)", 3),
    ("base $MB + D6BFAFE0 + 36B58BD4", "base $MB + E9F14749 + 36B58BD4"),
    ("recuperacion compatible $MB + D6BFAFE0", "recuperacion compatible $MB + E9F14749"),
], "actualizar.ps1")
restos = [v for v in (M_AD, "ad3d28a", "AD3D28A", "D6BFAFE0", "d6bfafe0", "16b3bf0", "kit-p0-invisibles", "respaldo-p0-invisibles",
                      "antes-p0-invisibles", "actualizacion_p0_invisibles", "atlas-p0-invisibles", ".p0-invisibles-",
                      "P0-INVISIBLES", "GUIAS INVISIBLES 20261220", "Motor en a106831", Z_D6, A_D6) if v in s]
# Legitimos: la rama de la base (recuperacion) y la cabecera que nombra el kit de origen.
if s.count("p0-invisibles") != 1 or s.count("entrega/p0-invisibles-20261220/motor") != 1 or s.count("p0_invisibles") != 1:
    restos.append("p0-invisibles fuera de la rama de la base / cabecera")
if restos:
    raise SystemExit(f"actualizar.ps1 conserva identificadores viejos: {restos}")
assert s.count(Z_F4) == 1 and s.count(Z_NEW) == 1 and s.count(A_NEW) == 1 and s.count(A_E9) == 2
assert s.count(M_NEW) == 2 and s.count(M_A1) == 2
escribir("actualizar.ps1", s)

r = leer("respaldar.ps1")
r = sust(r, [
    ('Iniciar-Registro "respaldo-p0-invisibles-$($Equipo.ToLower())"', 'Iniciar-Registro "respaldo-p036-fase2-$($Equipo.ToLower())"'),
    ("$raizBackup=Join-Path $LocalAppData ('Atlas\\respaldo-datos-p0-invisibles-' + $id)",
     "$raizBackup=Join-Path $LocalAppData ('Atlas\\respaldo-datos-p036-fase2-' + $id)"),
], "respaldar.ps1")
if "invisibles" in r.lower():
    raise SystemExit("respaldar.ps1 conserva 'invisibles'")
escribir("respaldar.ps1", r)

v = leer("validar.ps1")
v = sust(v, [
    ("# Validacion aislada del kit P0 GUIAS INVISIBLES 20261220 (CASA u OFICINA). Derivada de lanzador_20261219 (8b10c09).",
     "# Validacion aislada del kit P-036 FASE 2 20261221 (CASA u OFICINA). Derivada de p0_invisibles_20261220 (b747a79)."),
    ("$estado=Join-Path $local 'Atlas\\actualizacion_p0_invisibles_20261220.json'",
     "$estado=Join-Path $local 'Atlas\\actualizacion_p036_fase2_20261221.json'"),
    ("'ACTUALIZAR-P0-INVISIBLES'", "'ACTUALIZAR-P036-FASE2'", 2),
    ("'RECUPERAR-P0-INVISIBLES'", "'RECUPERAR-P036-FASE2'", 2),
    ("'Desktop en E9F14749'", f"'Desktop en {A8}'", 2),
    ("branch --list 'respaldo/antes-p0-invisibles-*'", "branch --list 'respaldo/antes-p036-fase2-*'"),
    ("$previo=@{version='P0-20261219-AD3D28A'; rama=$H.ramaBueno; commit=$H.bueno; fecha='2026-12-19'; "
     "drive='1nAKD0Rl20ritGq1-0aUUHADoI3dfY009'; sha='e948436bc9d7cfef8169299355c9e936789c325f38d477a5a834dd97b2cce76a'}",
     f"$previo=@{{version='P0-20261220-A106831'; rama=$H.ramaBueno; commit=$H.bueno; fecha='2026-12-20'; "
     f"drive='{DRIVE_A1}'; sha='{SHA_A1}'}}"),
    # El certificado de A106831 no esta en la historia del Motor nuevo: el ensayo del descriptor anterior se
    # divide en sin aprobacion local (compuerta de certificado) y con el certificado anclado (merge-base).
    (" Lanzar $lnkCloud\r\n Check 'Cloud con descriptor anterior: NO_APLICADA (retroceso rechazado) y abre el par vigente sin cambios' ((Abre) -and ($script:arranque.json.estado -eq 'NO_APLICADA') -and ($script:arranque.json.detalle -match 'merge-base') -and ((Cabeza) -eq $H.nuevo) -and ((HA) -eq $H.asarNuevo) -and ((Get-FileHash $sello).Hash -eq $selloAntes))\r\n",
     ' Lanzar $lnkCloud\r\n # El certificado de P0-20261220-A106831 no esta en la historia de 8d378d7 (vive en el commit de certificacion\r\n # posterior), asi que sin aprobacion local el descriptor anterior se rechaza ya en la compuerta de certificado.\r\n Check \'Cloud con descriptor anterior sin aprobacion local: NO_APLICADA y abre el par vigente sin cambios\' ((Abre) -and ($script:arranque.json.estado -eq \'NO_APLICADA\') -and ($script:arranque.json.detalle -match \'aprobaci.n local de certificados\') -and ((Cabeza) -eq $H.nuevo) -and ((HA) -eq $H.asarNuevo) -and ((Get-FileHash $sello).Hash -eq $selloAntes))\r\n # Con el certificado anterior aprobado localmente (refs/atlas/certificados, el ancla oficial) el descriptor pasa\r\n # la compuerta de certificado y lo detiene el control de retroceso (merge-base).\r\n $manPrevio=Join-Path $kit \'herramientas\\manifiesto_P0-20261220-A106831.json\'\r\n if ((Get-FileHash $manPrevio).Hash.ToLower() -ne $previo.sha) { throw \'Manifiesto anterior del kit con huella incorrecta\' }\r\n $blobPrevio=(git -C $motor hash-object -w --no-filters $manPrevio).Trim()\r\n git -C $motor update-ref "refs/atlas/certificados/$($previo.sha)" $blobPrevio\r\n if ($LASTEXITCODE -ne 0) { throw \'No se pudo anclar el certificado anterior en el mundo de prueba\' }\r\n Lanzar $lnkCloud\r\n Check \'Cloud con descriptor anterior aprobado: NO_APLICADA (retroceso rechazado) y abre el par vigente sin cambios\' ((Abre) -and ($script:arranque.json.estado -eq \'NO_APLICADA\') -and ($script:arranque.json.detalle -match \'merge-base\') -and ((Cabeza) -eq $H.nuevo) -and ((HA) -eq $H.asarNuevo) -and ((Get-FileHash $sello).Hash -eq $selloAntes))\r\n'),
], "validar.ps1")
if any(x in v for x in ("INVISIBLES", "p0-invisibles", "AD3D28A", "E9F14749'", "1nAKD0R")) or v.count("p0_invisibles") != 1:
    raise SystemExit("validar.ps1 conserva identificadores viejos")
escribir("validar.ps1", v, bom=False)
print("OK", VERSION, FECHA, ZIP_NUEVO)
