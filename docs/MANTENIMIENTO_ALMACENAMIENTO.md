# Mantenimiento de almacenamiento (CASA / OFICINA)

`scripts/almacenamiento/mantenimiento_almacenamiento.py` aplica la política de la auditoría del 11/12/2026 (`C:\Atlas\pruebas\auditoria-almacenamiento-20261211\INFORME.md`).

- Usa sólo la biblioteca estándar y no importa `atlas_core`, de modo que la puerta de identidad del Motor no interviene.
- Corre igual en CASA y en OFICINA. Cada equipo actúa sólo sobre sus rutas locales.
- **Estado actual:** sólo simulación. La ejecución real existe y está probada en datos sintéticos, pero exige autorización explícita (ver «Ejecución real»).

## Uso

```powershell
$h='C:\Atlas\Proyecto-Atlas\scripts\almacenamiento\mantenimiento_almacenamiento.py'
python -I $h discos --equipo CASA                                          # disco de archivo: identidad y conexión
python -I $h plan   --equipo CASA --salida plan.json --md plan.md          # SIMULACIÓN: sólo lectura
```

`plan` no escribe nada fuera de `--salida`/`--md`:
- usa git con `--no-optional-locks` y sin fetch;
- no abre archivos del Motor ni de Desktop en modo escritura.

## Qué identifica y qué hace

| Clase | Origen | Acción |
|---|---|---|
| TEMPORAL | `C:\T\*`, `C:\tma\*`, `%TEMP%\{pytest-of-*, pip-*, tmp*, empresa-desktop-*, …}` con más de 2 días; `pt`, `pytest*`, `tmp*` dentro de pruebas | ELIMINAR |
| CACHE | `pip\cache`, `npm-cache\_cacache` sobre 1 GB | ELIMINAR (regenerable) |
| WORKTREE | worktrees git dentro de `pruebas` | RETIRAR_WORKTREE si están limpios y su HEAD está en una rama remota. ARCHIVAR_Y_RETIRAR si además tienen entradas sin seguimiento. En otro caso, CONSERVAR |
| CLON_GIT | clones independientes dentro de `pruebas` | ELIMINAR sólo si están limpios, sin stash, sin worktrees enlazados y con **todas** sus ramas en remoto |
| COPIA_PRIVADA_PRUEBA | carpetas de pruebas con `datos_privados`, `catalogos_privados` u `operacion/mobile/envios` | ELIMINAR, sin archivar por privacidad (el original vive en la raíz operacional). Retención mínima: 7 días sin actividad y reserva no activa |
| PAQUETE_DUPLICADO / PAQUETE_UNICO | carpetas de paquetes Desktop (`paquete`, `exe`, `candidato`, `electron`…) y `.asar`/`.zip` | ELIMINAR si el SHA-256 de su `app.asar` coincide con una copia conservada (distribución, instalación vigente u otra copia ya archivada). Si no, ARCHIVAR_Y_RETIRAR |
| EVIDENCIA_PRUEBA / ARCHIVOS_SUELTOS | resto de cada carpeta de pruebas | ARCHIVAR_Y_RETIRAR con más de 30 días sin actividad; en otro caso, CONSERVAR |
| RESPALDO_INSTALACION | `resources\app.asar.antes-*` | Se conservan los 3 más recientes. El resto: ELIMINAR si está en la distribución; si no, ARCHIVAR |
| RESPALDO_KIT | `%LOCALAPPDATA%\Atlas\respaldo-*` | Se conservan el de la instalación vigente, cualquiera referido por un kit no terminado y los 3 más recientes. El resto: ELIMINAR o ARCHIVAR, como arriba |
| RESPALDO_OPERACIONAL | `<raíz de trabajo>\respaldos\acciones_operacionales\<id>` | ARCHIVAR_Y_RETIRAR con más de 30 días, si no es de los 20 más recientes ni lo cita `operacion\actual\*.json` |
| DRIVE_REPORTES | `reportes\vigentes` publicados en G: que ya no están en la raíz de trabajo | INFORMATIVO: los retira el Motor bajo turno. Esta herramienta nunca escribe en Drive |
| ARCHIVO_INSTANTANEAS | `Atlas-respaldo-*` en el disco de archivo | INFORMATIVO: la retención de respaldos es una decisión humana |

## Protecciones

- **Reservas** (`COORDINACION.md`): cuenta la última entrada que *abre* (reserva) o *libera* cada carpeta `pruebas\<x>`.
  - Una liberación posterior que no repite la ruta se reconoce por el mismo agente y al menos dos palabras del título.
  - Las entradas que sólo mencionan la carpeta no cambian su estado.
  - Si el archivo no se puede leer o no tiene entradas, el plan se aborta (falla cerrado).
  - Reservas que no nombran su carpeta (o la escriben con otro formato) no se detectan; las protegen las dos reglas siguientes. **Al reservar, escribir siempre la ruta `C:/Atlas/pruebas/<carpeta>`.**
- **Actividad:** una carpeta de pruebas modificada en los últimos 7 días se conserva entera. Un temporal se conserva si tiene menos de 2 días.
- **Procesos:** se conserva toda carpeta que aparezca en la línea de comandos de un proceso vivo.
- **Git:** nunca se retira algo con cambios sin commit, con commits sin rama remota, bloqueado, con stash o con ramas locales sin remoto.
  - Los repos se descubren también por su `.git`, aunque no estén en la lista (Cloud, Mobile…).
  - Los junctions (`.venv`, `node_modules`) se quitan sin seguirlos antes de `git worktree remove`.
- **Rutas vetadas.** Ni candidatas ni contenedoras de candidatas:
  - raíz publicada (Drive);
  - raíz de trabajo, salvo los respaldos de acciones antiguos;
  - Motor instalado;
  - `%LOCALAPPDATA%\Atlas\{runtime, cache, acceso, logs}`: incluye la custodia local y los diarios pendientes, como el 9145;
  - `%APPDATA%\atlas-viajes-desktop` (sesión);
  - `app.asar` y `app.asar.unpacked` vigentes.
- **Credenciales:** los archivos con aspecto de credencial (`*token*`, `*secret*`, `*.pem`, `.env`, `cuentas_recordadas*`…) nunca se copian al archivo. El manifiesto los registra como omitidos.

## Disco de archivo

Se reconoce por **serie y GUID de volumen** (`equipos.json`), nunca por la letra.

| Equipo | Etiqueta | Serie de volumen | GUID de volumen | Disco físico |
|---|---|---|---|---|
| CASA | `HDDRespaldo` | `2C9D5761` | `{000246c6-0000-0000-0000-100000000000}` | WD My Book 1140, serie WCAWZ0993425 |
| OFICINA | — | — | — | Sin disco de archivo configurado |

- **Si el disco no está conectado:** las acciones ARCHIVAR_Y_RETIRAR quedan bloqueadas (no se copia ni se retira nada único). El resto del plan sigue siendo válido y Atlas no depende del disco en ningún momento.
- **Formato del archivo:** `Atlas-archivo\<equipo>\<fecha>\<ruta>.zip` más un `.json` con:
  - el SHA-256 de cada miembro y del zip;
  - las credenciales omitidas.
- **Verificación:** el zip se escribe como `.parcial` y se relee y verifica miembro a miembro. Sólo entonces se renombra y se retira el origen.

## Ejecución real (NO autorizada todavía)

```powershell
$env:ATLAS_ALMACENAMIENTO_APLICAR='1'
python -I $h aplicar --equipo CASA --plan plan.json --confirmo RETIRAR-<huella> --registro aplicado.json [--limite N]
```

- Sin `ATLAS_ALMACENAMIENTO_APLICAR=1` termina con código 3.
- La confirmación es la huella del plan, que se imprime al generarlo.
- **Validaciones previas:**
  - el plan es del mismo equipo y escritor y tiene menos de 24 h;
  - el plan **se recalcula** y sólo se ejecuta lo que sigue con la misma acción, sin crecer ni modificarse.
- **Cómo actúa:**
  - una reserva reabierta, un proceso nuevo o un commit local nuevo bloquea el elemento afectado;
  - los worktrees se retiran con `git worktree remove --force` y, al final, `git worktree prune`;
  - cada acción queda en el registro.

## Validación

`tests/test_mantenimiento_almacenamiento.py` (9 pruebas) monta un mundo sintético completo:
- un remoto bare con worktrees: limpio, sin push, sucio, y con entradas sin seguimiento y una credencial;
- un worktree de un repo no listado, un clon limpio y un clon con rama local;
- copias privadas, pytest, paquetes duplicados y únicos, evidencia y archivos sueltos;
- un junction hacia contenido que no debe tocarse;
- reservas activas y liberadas;
- temporales y cachés;
- `app.asar.antes-*`, kits con recuperación vigente, respaldos operacionales citados y antiguos;
- un diario 9145, credenciales y reportes publicados sobrantes;
- el disco de archivo bajo otra letra.

Las pruebas comprueban la clasificación, la identidad del disco, la ejecución (retiro con git, zip y manifiesto verificados, credencial omitida y huellas intactas de lo protegido, incluido el destino del junction), el caso sin disco, que se omite lo modificado tras el plan, una reserva reabierta, la lectura de reservas fuera de las rutas y la exigencia de habilitación explícita.

## Simulación real en CASA (11/12/2026)

`plan --equipo CASA`, solo lectura, 234 s, huella `1dc52ba69972`. El disco HDDRespaldo se reconoció por serie y GUID. Plan completo, con rutas, tamaños y motivos, en `C:\Atlas\pruebas\almacenamiento-20261211\simulacion-casa\plan.json` y `plan.md`.

| Acción | Elementos | Tamaño |
|---|---:|---:|
| ELIMINAR | 3880 | 67,49 GB |
| RETIRAR_WORKTREE | 271 | 4,73 GB |
| ARCHIVAR_Y_RETIRAR | 796 | 9,78 GB |
| CONSERVAR | 3072 | 23,28 GB |
| INFORMATIVO | 2 | 52,48 GB |

**Recuperable en C: 82,00 GB** (72,23 GB sin el disco de archivo).

Lo que más pesa:
- copias privadas en pruebas: 44,2 GB;
- temporales inactivos: 17,9 GB, de ellos 6,9 GB en `C:\tma\pytest-of-*`;
- evidencia antigua a archivar: 4,9 GB;
- worktrees limpios ya respaldados en el remoto: 4,7 GB;
- caché de pip: 2,9 GB;
- paquetes duplicados: 2,1 GB.

Lo que se conserva:
- las carpetas de los últimos 7 días y las carpetas con reserva activa (entre ellas las de Codex de hoy);
- 31 worktrees sucios, sin push o bloqueados;
- los `pip-unpack-*` de `%TEMP%`, con 1,8 días (< 2).

El sobrante en G: (1,12 GB) y las 36 carpetas `Atlas-respaldo-*` del disco (51,4 GB) se informan, pero no se tocan.

## Limpieza real en CASA (11/12/2026, autorizada por Javier)

Herramienta con dos correcciones detectadas al revisar el plan real, ambas con su prueba:

| Commit | Corrección |
|---|---|
| `7342a5e` | Los respaldos de acciones que siguen en G: se conservan: `estado_confirmado._traer_publicados` los copiaría de vuelta a la raíz de trabajo. Así la limpieza no toca `C:\AtlasTrabajo`. |
| `d942c7d` | Rutas de más de 260 caracteres: medición, archivo y borrado usan `\\?\`. Además, un zip sólo se retira si archivos + credenciales omitidas == archivos medidos. |

### Antes de ejecutar

- **Disco de archivo:** reconocido por serie `2C9D5761` y GUID.
- **Reservas:** la de Codex «VALIDACION REAL RUTAS CONFIRMADAS» (activa) quedó en CONSERVAR.
- **Git:** verificación independiente de los 271 worktrees y los 8 clones a retirar. Ninguno tenía cambios, stash ni commits fuera del remoto.
- **Línea base** (`verificar.ps1`):
  - huellas de `operacion/actual`, configuración, credenciales, registros de identidad, instalación vigente y recuperación del kit;
  - custodia: v3373, 0 distintos, único abierto 9145;
  - `quien-soy` → SIN_SESION;
  - últimos ciclos del PULL con FIN código 0.

### Ejecución

| Pasada | Plan | Hechos | Omitidos | Liberado |
|---|---|---:|---:|---:|
| 1 | `e9ce94d849ad` | 4941: 3876 eliminar, 794 archivar y retirar, 271 worktrees retirados con git | 4 (rutas > 260) | 80,30 GB |
| 2 (con `d942c7d`) | `227d4e7babae` | 541: las 4 copias pendientes, 535 temporales que cumplieron 2 días y 2 carpetas vacías | 0 | 0,34 GB |

- **C: libre:** 26,03 GB → 109,83 GB.
- **Archivo** en `D:\Atlas-archivo\CASA\2026-12-11` (`verificar_archivo.py`):
  - 794 zips, 3,16 GB;
  - 125.360 archivos verificados: SHA-256 del zip contra su manifiesto, CRC de cada miembro y lista de miembros;
  - 175 credenciales omitidas a propósito;
  - restauración real de 25 zips (260 archivos) idéntica a sus huellas;
  - 0 fallas.

### Después de ejecutar

- **Huellas:** 0 diferencias.
- **Conteos de la raíz de trabajo y de la caché:** idénticos (`datos_privados` 262, `operacion` 3309, `respaldos` 4707…).
- **Custodia:** v3373, 0 distintos, único abierto 9145.
- **Identidad:** `quien-soy` → SIN_SESION.
- **PULL:** los 20 ciclos de la ventana (11:46–12:24) terminaron con FIN código 0.
- **Motor y Desktop:** Motor `ce969ed`; asar `504A0387`; `consulta_python` `36B58BD4`.
- **Desktop instalado** (arnés `verificar_instalado.js` del kit):
  - 798 viajes;
  - B1 ok y Revisión ok;
  - Excel ok y PDF ok;
  - suspensión documental activa.
- **Estado final:** Atlas Viajes reabierto normalmente, sin puerto de depuración.

### Fuera de alcance

- Google Drive y OFICINA: no se tocaron.
- Lo que queda informado y no se ejecuta:
  - 1,12 GB de publicaciones sobrantes en G:, que se corrigen en el Motor;
  - 36 carpetas `Atlas-respaldo-*` en el disco (51,4 GB), cuya retención requiere decisión.

Evidencia completa (planes, registros y verificaciones) en `docs/evidencia_limpieza_casa_20261211/`.
