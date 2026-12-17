# Distribución P-026 + P-028 (17/12/2026) · PUBLICADA, SIN INSTALAR

Autorización de Javier (17/12): construir, publicar en la carpeta oficial de distribución de Drive, registrar y verificar. **No autoriza instalar, activar ni tocar datos operativos.** No se instaló nada en CASA ni en OFICINA. No hay alta en `CERTIFICADOS` (`atlas_core/distribucion.py`, de Codex) ni descriptor Cloud (`--publicar`).

## Versión

| Campo | Valor |
|---|---|
| Versión | `P028-20261217-9522512F` |
| Motor certificado | `5f884870bf8b083cd459bacf161f81469f7c7ba7`, rama `entrega/p028-20261217/motor`. Avance lineal sobre `2dfb400` (29bb150 P-026 fase 2 + 5f88487 P-028). Sin dependencias Python nuevas |
| Desktop certificado | `da177e7b16502f8fa343064077749936bcc94e17`, rama `entrega/p028-20261217/desktop`. Desciende de `95d47b7` |
| Base instalada (CASA y OFICINA) | Motor `2dfb400` + ASAR `A9A0342E` (= Desktop `95d47b7` exacto: 92 archivos iguales; sólo `package.json` difiere, reescrito por electron-builder; sin hotfixes fuera de git) |
| Retorno | La misma pareja: Motor `2dfb400` (rama `integracion/p0-ruta-20261215`) + ZIP `desktop-95d47b7-a9a0342e.zip` (`E9CB52A7…`, Drive `1FnYpYd8_7r_dxXuHPhxIKdnftMvYPBZ_`, carpeta `2026-12-15`, intacta) |
| Kit | Proyecto-Atlas rama `kit/p028-20261217` = `a316fc667fb318c7a15cf981a098deda6093619a`, carpeta `scripts/migracion_p0/p028_20261217/` (procedimiento completo en su `LEEME.md`) |

## Paquetes y huellas

| Archivo | Bytes | SHA-256 |
|---|---|---|
| `desktop-da177e7-9522512f.zip` | 8.895.488 | `5e5f862682edaebdf602a3bf06694ddc718be92fedb8b059d53db84331c47f8e` |
| └ `resources/app.asar` | 39.675.646 | `9522512fef99286f56ca957551b21927e28ef60cbdd7581d923c515580051b8f` |
| └ `resources/app.asar.unpacked/src/consulta_python.py` | | `36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75` (sin cambios) |
| `motor-2dfb400-5f88487.bundle` (requiere `2dfb400`) | 215.820 | `504edb989e03ea20a11067c7446a3986cef43cf7ea279dc34a95e4657583bfdb` |
| `kit-p028-20261217-a316fc6.zip` | 41.914 | `b81731ebc57e6bdca996f241d53b0d7dd8922e618a6dc4d1542d665e278904e8` |
| `manifiesto.json` | 5.030 | `fb043ae500a69b077a21d6d6c4dd5570d10b1c0114c23050eae7325c2eb44224` |
| `SHA256SUMS.txt` | 368 | `d7d6215b118d23f9b865f52164596611833edba536cd7a4d7b17f7d14ffc9592` |

Scripts del kit: `actualizar.ps1` `4faebb9c…`, `respaldar.ps1` `0cd5a8c3…`, `validar.ps1` `8e6939e8…`. Dependencias en el mismo commit: `oficina_acumulada/comun_oficina.ps1` `843fd0dc…` y `oficina_acumulada/manifiesto.json` `a6a9dbf7…`.

## Ubicaciones remotas (tres copias independientes)

1. **Drive** `Mi unidad/Atlas_plataforma/distribucion/desktop/2026-12-17/` (ID `1poDASUOIzJze0CXeuIKCvaW8jV7yBS4s`). El manifiesto se subió al final.

   | Archivo | ID de Drive |
   |---|---|
   | ZIP Desktop | `1Y6PxSI9DuMwu-Ji8jhzbAHPpYjSY1fr8` |
   | Bundle Motor | `1ta014Yk5Bbqv-feyRJNacfoQ3hRNZDfL` |
   | Kit | `1W1xWgoY4-t7x442NTS3_95XJd5lWswS4` |
   | `manifiesto.json` | `1cps04XALocT1GLzPEWsf0PC3n9J2muEe` |
   | `SHA256SUMS.txt` | `12GhapvdjkfpY7FoxxXVz6hb9TjMupiw-` |

2. **GitHub, Atlas-Viajes-Desktop (privado):** rama huérfana `distribucion/p028-20261217` = `26559b6c41105a5942480fe046de415b9bd39856`. Contiene los mismos seis archivos, con `.gitattributes` `* -text binary`.
3. **GitHub, ramas de código:** `entrega/p028-20261217/motor`, `entrega/p028-20261217/desktop` y `kit/p028-20261217`. Fueron verificadas con `ls-remote`.

Las distribuciones anteriores se conservan intactas: `2026-12-09`, `2026-12-10`, `2026-12-11` y `2026-12-15`.

## Verificación

- **Construcción determinista.**
  - `herramientas/construir_asar.py` reproduce `A9A0342E` byte a byte cuando no hay cambios.
  - El candidato reemplaza sólo los 4 archivos del diff `95d47b7..da177e7`. Cada uno es igual a `git show da177e7:<ruta>` en CRLF.
  - Tiene 3781 entradas: la base tiene 3780, más `src/revision_ruta_ui.js`.
- **Humo Electron 31.7.7, base contra candidato.**
  - Sin errores.
  - El módulo `AtlasRevisionRuta` está cargado.
  - La tarjeta de propuesta muestra «Usar esta dirección».
  - `network_policy.js` sólo deja pasar `https://www.google.com/maps/`.
- **Kit sintético (`validar.ps1`):** 50/50 en CASA y 50/50 en OFICINA. Cubre la simulación, paquetes equivocados o ausentes, la custodia pendiente, el respaldo, el PULL, la compuerta Motor antes que Desktop, la reversión y 4 fallos inyectados con recuperación a `2dfb400` + `A9A0342E`.
- **Descarga independiente desde Drive** (API de Drive, no G:), en `C:/Atlas/distribucion-20261217/verif-remota-drive`.
  - Tamaños exactos y `sha256sum -c` OK en los 4 archivos.
  - El `SHA256SUMS` de Drive es idéntico al local.
  - El ZIP contiene `9522512F` y `36B58BD4`; el ZIP de retorno, `E9CB52A7` con ASAR `A9A0342E`.
  - `git bundle verify` OK.
  - En el kit, `actualizar.ps1` = `4faebb9c`.
- **Descarga independiente desde GitHub:** un clon nuevo da `sha256sum -c` OK y el mismo manifiesto. Aplicado sobre un clon limpio en `2dfb400`, el bundle produce `5f88487`, igual a `origin/entrega/p028-20261217/motor`.
- **Simulación real en CASA** (`actualizar.ps1` sin `-Aplicar`, con los paquetes bajados de Drive y el kit clonado de GitHub): se detuvo en «Atlas Viajes está abierto», porque Javier estaba usando Desktop. No cambió nada.

## Compatibilidad e independencia de equipo

- **El kit admite CASA y OFICINA.** OFICINA sólo en el equipo `JAVO`, con comprobación de escritor.
  - CASA: `pc-b7804417-…`.
  - OFICINA: `pc-13570755-…`.
- Ambos equipos tienen hoy la misma base, `2dfb400` + `A9A0342E`. OFICINA quedó así el 16/12 con el kit `f15f7cd`.
- **Sin archivos exclusivos de un equipo.** Todo lo necesario está en Drive y en GitHub: paquetes, retorno, kit y bundle. El bundle sólo requiere `2dfb400`, que ya está en ambos Motores y en `origin`. Electron no cambia (31.7.7).
- **Defecto latente corregido en el kit de origen.** En la derivación desde `ruta_20261215`, `$EscritorOficina` se comparaba antes de asignarse, lo que habría bloqueado cualquier instalación real en OFICINA. El validador sintético no ejercita esa identidad real: se comprobará en la simulación real en OFICINA.
- **Patrón heredado registrado, sin cambiar.** `-like '?? *'`: en PowerShell, `?` es un comodín y también coincide con ` M`. Es inocuo porque antes se exigen cero cambios versionados.

## Precondiciones antes de instalar (cuando Javier lo autorice)

1. **CASA:** `C:\Atlas\Proyecto-Atlas\COORDINACION.md` tiene 46 líneas modificadas sin commit (entradas de Codex). El kit exige un árbol limpio («Hay cambios versionados ajenos»): Codex o Javier debe confirmarlas o guardarlas antes.
2. **Desktop cerrado** y PULL en reposo con código 0.
3. **Diario de custodia:** el único abierto debe ser el `9145` (permanente desde el 02/12). Cualquier diario abierto nuevo bloquea el kit.
4. **OFICINA:** simulación real pendiente, con `actualizar.ps1` sin `-Aplicar` en `JAVO`.
5. **Alta en `CERTIFICADOS`:** si se va a usar el canal de actualización, lo hace Codex. No es necesaria para el kit manual.

## Recuperación

- **En el kit:** `actualizar.ps1 -Equipo CASA|OFICINA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-P028` devuelve Motor `2dfb400` + ASAR `A9A0342E`. Usa el ZIP de retorno de la carpeta `2026-12-15` (`-PaqueteRecuperacion`) y el estado `actualizacion_p028_20261217.json`. Si una recuperación quedó interrumpida, se repite con `-Operacion Recuperar`. Ante cualquier falla durante la instalación, el kit vuelve solo a la pareja anterior.
- **Sin el kit:**
  - Motor: `git checkout 2dfb400` (rama `integracion/p0-ruta-20261215`).
  - Desktop: extraer `desktop-95d47b7-a9a0342e.zip` sobre `%LOCALAPPDATA%\Programs\Atlas Viajes\resources`, con Desktop cerrado y comprobando `A9A0342E`.
- **No forman parte de estos paquetes:** la equivalencia de transportes de 6 y 10 dígitos (guía 493929) y el filtrado del texto técnico en las tarjetas Mobile. Están en desarrollo en la rama `feat/p028-transporte-equivalente-20261217`, sin commit.

## Aviso de seguridad

El repositorio **Proyecto-Atlas es público**: la API de GitHub responde 200 sin autenticación. Las ramas `entrega/…/motor` y `kit/p028-20261217` son visibles para cualquiera. Ninguna contiene credenciales ni datos operativos. Atlas-Viajes-Desktop es privado.
