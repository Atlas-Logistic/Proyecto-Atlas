# Mantenimiento de almacenamiento (CASA / OFICINA)

`scripts/almacenamiento/mantenimiento_almacenamiento.py` aplica la política de la auditoría del 11/12/2026 (`C:\Atlas\pruebas\auditoria-almacenamiento-20261211\INFORME.md`).

- Usa sólo la biblioteca estándar y no importa `atlas_core`, de modo que la puerta de identidad del Motor no interviene.
- Corre igual en CASA y en OFICINA. Cada equipo actúa sólo sobre sus rutas locales.
- **Estado actual (14/12/2026, v2):** sólo simulación. La ejecución real, el mantenimiento periódico y el cierre de trabajos existen y están probados en datos sintéticos, pero exigen autorización explícita. No hay tarea programada registrada ni equipo habilitado.

## Uso

```powershell
$h='C:\Atlas\Proyecto-Atlas\scripts\almacenamiento\mantenimiento_almacenamiento.py'
python -I $h discos --equipo CASA                                          # disco de archivo: identidad y conexión
python -I $h plan   --equipo CASA --salida plan.json --md plan.md          # SIMULACIÓN: sólo lectura
python -I $h periodico --equipo CASA [--salida <carpeta>]                   # mantenimiento periódico (simula)
python -I $h cerrar-trabajo --equipo CASA --carpeta C:\Atlas\pruebas\<x> --agente "Claude Code" --salida cierre.json [--md cierre.md]
python -I $h estado --equipo CASA                                          # habilitación, diario pendiente, bloqueo, último periódico
```

`plan` no escribe nada fuera de `--salida`/`--md`:
- usa git con `--no-optional-locks` y sin fetch;
- no abre archivos del Motor ni de Desktop en modo escritura.

## Qué identifica y qué hace

| Clase | Origen | Acción |
|---|---|---|
| ENTORNO_SINTETICO | carpeta con la marca `SOLO_DATOS_SINTETICOS` en ella o un nivel debajo (`<mundo>\Atlas\SOLO_DATOS_SINTETICOS`) y sin worktrees de un repositorio de fuera | ELIMINAR (regenerable por su arnés). Si la marca está más abajo, la carpeta se recorre y se clasifica por partes: la evidencia junto a los mundos no se arrastra |
| CARPETA_VACIA | carpeta directa de `pruebas` vacía desde hace 7 días (o al cerrar el trabajo) | ELIMINAR |
| RETIRO_INTERRUMPIDO | `.<nombre>.atlas_retiro-<id>` que no figura en el diario | ELIMINAR (sólo esta herramienta crea ese nombre) |
| TEMPORAL | `C:\T\*`, `C:\tma\*`, `%TEMP%\{pytest-of-*, pip-*, tmp*, empresa-desktop-*, …}` con más de 2 días; `pt`, `pytest*`, `tmp*` dentro de pruebas | ELIMINAR |
| CACHE | `pip\cache`, `npm-cache\_cacache` sobre 1 GB | ELIMINAR (regenerable) |
| WORKTREE | worktrees git dentro de `pruebas` | RETIRAR_WORKTREE si están limpios y su HEAD está en una rama remota. ARCHIVAR_Y_RETIRAR si además tienen entradas sin seguimiento. En otro caso, CONSERVAR |
| CLON_GIT | clones independientes dentro de `pruebas` | ELIMINAR sólo si están limpios, sin stash, sin worktrees enlazados y con **todas** sus ramas en remoto |
| COPIA_PRIVADA_PRUEBA | carpetas de pruebas con `datos_privados`, `catalogos_privados` u `operacion/mobile/envios` | ELIMINAR, sin archivar por privacidad (el original vive en la raíz operacional). Retención mínima: 7 días sin actividad y reserva no activa |
| PAQUETE_DUPLICADO / PAQUETE_UNICO | carpetas de paquetes Desktop (`paquete`, `exe`, `candidato`, `electron`…) y `.asar`/`.zip` | ELIMINAR si el SHA-256 de su `app.asar` coincide con una copia conservada (distribución, instalación vigente u otra copia ya archivada). Si no, ARCHIVAR_Y_RETIRAR |
| EVIDENCIA_PRUEBA / ARCHIVOS_SUELTOS | resto de cada carpeta de pruebas | ARCHIVAR_Y_RETIRAR con más de 30 días sin actividad; en otro caso, CONSERVAR |
| RESPALDO_INSTALACION | `resources\app.asar.antes-*` | Se conservan los 3 más recientes. El resto: ELIMINAR si está en la distribución; si no, ARCHIVAR |
| RESPALDO_KIT | `%LOCALAPPDATA%\Atlas\respaldo-*` | Se conservan la reversión vigente **de cada componente** (el último kit Desktop, con `asar_*`, y el último kit Motor, con `python_*` o `respaldo`), cualquiera referido por un kit no terminado y los 3 más recientes. El resto: ELIMINAR o ARCHIVAR, como arriba |
| RESPALDO_OPERACIONAL | `<raíz de trabajo>\respaldos\acciones_operacionales\<id>` | ARCHIVAR_Y_RETIRAR con más de 30 días, si no es de los 20 más recientes ni lo cita `operacion\actual\*.json` |
| DRIVE_REPORTES | `reportes\vigentes` publicados en G: que ya no están en la raíz de trabajo | INFORMATIVO: los retira el Motor bajo turno. Esta herramienta nunca escribe en Drive |
| ARCHIVO_INSTANTANEAS | `Atlas-respaldo-*` en el disco de archivo | INFORMATIVO: la retención de respaldos es una decisión humana |

## Protecciones

- **Reservas** (`COORDINACION.md`): cuenta la última entrada que *abre* (reserva) o *libera* cada carpeta `pruebas\<x>`.
  - Una liberación posterior que no repite la ruta se reconoce por el mismo agente y al menos dos palabras del título.
  - Las entradas que sólo mencionan la carpeta no cambian su estado.
  - El agente se lee también con hora (`14/12/2026 13:05 Claude Code: …`); antes de v2 esa forma dejaba la reserva como activa.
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
  - cada retiro se anota en el diario **antes** de ocurrir y se hace en dos pasos (ver «Interrupción y reanudación»);
  - los worktrees se apartan igual que cualquier carpeta y su registro se quita con `git worktree prune --expire now`;
  - una sola ejecución a la vez (`bloqueo.json`; el de un proceso muerto se recupera);
  - cada acción queda en el registro.

## Interrupción y reanudación

Estado de la herramienta en `%LOCALAPPDATA%\Atlas\mantenimiento\` (sólo con ejecución real): `diario.jsonl`, `bloqueo.json`, `habilitacion.json` y los informes del periódico.

1. Se anota `inicio` (fsync) con la ruta y su lápida `.<nombre>.atlas_retiro-<id>`, en la misma carpeta.
2. Renombre atómico a la lápida. Si un proceso tiene algo abierto dentro, Windows lo rechaza: el elemento se omite **sin tocar nada** («en uso»).
3. Se anota `apartado`, se borra la lápida (junctions sin seguirlos) y se anota `hecho`.

La siguiente ejecución (aplicar o periódico) empieza completando el diario: borra las lápidas pendientes y marca como `revertido` lo que no llegó a apartarse, que sigue intacto y el plan vuelve a evaluar. Un zip a medio escribir (`.zip.parcial`) se descarta; un zip ya escrito cuyo manifiesto coincide con el contenido actual se reutiliza, no se duplica. El diario se rota a `diario.anterior.jsonl` al pasar de 5 MB sin pendientes.

## Mantenimiento periódico

`periodico` reanuda lo interrumpido, recalcula el plan completo con todas las protecciones y aplica **sólo** las clases automáticas: temporales, cachés, worktrees y clones respaldados, entornos sintéticos, copias privadas de pruebas, paquetes, evidencia y archivos sueltos de más de 30 días, respaldos de instalación y de kit superados, carpetas vacías y lápidas. Los respaldos de acciones de la raíz de trabajo nunca se retiran solos: quedan «en espera» de un plan confirmado.

- **Simula** salvo que concurran las tres cosas: `--aplicar`, `ATLAS_ALMACENAMIENTO_APLICAR=1` y la habilitación del equipo por una persona:

  ```powershell
  python -I $h habilitar --equipo CASA --modo aplicar --confirmo HABILITAR-CASA --por <nombre>
  python -I $h habilitar --equipo CASA --modo simulacion --por <nombre>     # deshabilitar
  ```

  La habilitación queda ligada al equipo y a su escritor: copiada a otro equipo no vale.
- **Sin disco de archivo** lo que exige archivo queda «en espera» y el resto sigue. Atlas no depende del disco ni de esta herramienta.
- Límite de 500 elementos por ejecución.
- Informe en `ultimo_periodico.json`, `ultimo_plan.json/.md` y una línea por ejecución en `periodico.log`.
- **Tarea programada:** `scripts/almacenamiento/programar.ps1 -Equipo CASA` sólo muestra la definición. Con `-Registrar` crea «Atlas Mantenimiento almacenamiento» (diaria 03:40, usuario actual, sin contraseña; simula). Con `-Aplicar` además pasa `--aplicar` y la variable. Con `-Quitar` la elimina. Requiere que el Motor instalado tenga esta versión de la herramienta. **No está registrada.**

## Cierre de un trabajo técnico

`cerrar-trabajo --carpeta C:\Atlas\pruebas\<x> --agente <agente>` planifica la limpieza de **una** carpeta al terminar el trabajo, sin esperar los 7 días. Exige:
- la reserva **LIBERADA** en `COORDINACION.md`, y que sea del mismo agente (otro agente puede reutilizar su entorno sintético);
- ningún proceso usando la carpeta;
- 10 minutos sin modificaciones.

Si algo falla, el plan sólo contiene la carpeta en CONSERVAR con los motivos. Si no, retira lo regenerable y lo respaldado en git (worktrees limpios y en remoto, entornos sintéticos, temporales, copias privadas, paquetes duplicados) y **conserva la evidencia** y los archivos sueltos. Se ejecuta con `aplicar --plan cierre.json --confirmo RETIRAR-<huella>`, que recalcula el cierre con las mismas exigencias.

Al terminar un trabajo: liberar la reserva, esperar 10 minutos, generar el cierre, revisarlo y aplicarlo (cuando la ejecución real esté autorizada).

## Validación

`tests/test_mantenimiento_almacenamiento.py` (25 pruebas; 9 de v1) monta un mundo sintético completo:
- un remoto bare con worktrees: limpio, sin push, sucio, y con entradas sin seguimiento y una credencial;
- un worktree de un repo no listado, un clon limpio y un clon con rama local;
- copias privadas, pytest, paquetes duplicados y únicos, evidencia y archivos sueltos;
- un junction hacia contenido que no debe tocarse;
- reservas activas y liberadas;
- temporales y cachés;
- `app.asar.antes-*`, kits con recuperación vigente, respaldos operacionales citados y antiguos;
- un diario 9145, credenciales y reportes publicados sobrantes;
- el disco de archivo bajo otra letra.

Las pruebas de v2 añaden: reversión vigente de kits sólo-Motor y Desktop; entornos sintéticos (también junto a evidencia y junto a un worktree real sin publicar); que plan, periódico y cierre en simulación no cambian ni un archivo ni crean estado; habilitación (variable, equipo, escritor y deshabilitar); periódico real que retira sólo lo automático y deja intacto lo protegido (reserva de Codex, raíz de trabajo, custodia/9145, credenciales, Drive, instalación); periódico sin disco; interrupción en 5 puntos (antes de apartar, antes de borrar, a mitad del borrado, a mitad del zip y tras el zip) con bloqueo abandonado y reanudación completa, sin lápidas, sin `.parcial` y sin zips duplicados; bloqueo con otra ejecución viva; carpeta con un archivo abierto que no se toca; reglas del cierre (reserva activa, de otro agente, sin reserva, trabajo reciente, carpeta no directa, evidencia conservada); agente con hora; CLI `periodico`, `cerrar-trabajo` y `estado`.

Las pruebas de v1 comprueban la clasificación, la identidad del disco, la ejecución (retiro con git, zip y manifiesto verificados, credencial omitida y huellas intactas de lo protegido, incluido el destino del junction), el caso sin disco, que se omite lo modificado tras el plan, una reserva reabierta, la lectura de reservas fuera de las rutas y la exigencia de habilitación explícita.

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

## Simulación real en CASA (14/12/2026, v2)

Motor instalado `cee17d7`, herramienta v2 desde su worktree, sólo lectura. HDDRespaldo reconocido en `D:` por serie y GUID. No se creó `%LOCALAPPDATA%\Atlas\mantenimiento` (la simulación no deja estado). Evidencia en `docs/evidencia_simulacion_casa_20261214/`.

`plan` (huella `ac74a5547290`, 39 s; 157 s en frío):

| Acción | Elementos | Tamaño |
|---|---:|---:|
| ELIMINAR | 1638 | 2,46 GB |
| RETIRAR_WORKTREE | 12 | 0,22 GB |
| ARCHIVAR_Y_RETIRAR | 74 | 1,76 GB |
| CONSERVAR | 919 | 19,57 GB |
| INFORMATIVO | 2 | 52,62 GB |

**Recuperable en C: 4,43 GB** (2,67 GB sin el disco de archivo): 1626 temporales (2,09 GB), evidencia de más de 30 días a archivar (1,45 GB), 3 respaldos de kit Desktop cuyo asar está en la distribución (0,33 GB), un paquete único a archivar (0,29 GB), 12 worktrees limpios y en remoto (0,22 GB), 7 copias privadas (0,03 GB), 1 entorno sintético y 1 carpeta vacía.

`periodico` (simulación): las 1724 acciones ejecutables son de clases automáticas, 0 en espera (el disco estaba conectado y no hay respaldos operacionales candidatos).

Protegido:
- 102 carpetas con reserva activa (7,12 GB), entre ellas la de este trabajo;
- 43 con actividad en los últimos 7 días (7,11 GB), entre ellas `acceso-integral-desktop-20261214` de Codex;
- 22 worktrees/clones con commits fuera del remoto y 13 con cambios sin commit;
- la reversión vigente de Desktop (`respaldo-consolidada-rutas-20261211-154641`, asar `504A0387`) y de Motor (`respaldo-retencion-reportes-20261214-135146`); sin la corrección de v2 la de Motor no estaba protegida;
- 433 respaldos operacionales (1,45 GB), evidencia de menos de 30 días (1,61 GB), los 3 asar previos más recientes;
- fijas: raíz de trabajo, Drive, custodia y diario 9145, credenciales, runtimes OCR, Motor instalado e instalación Desktop vigente.

`cerrar-trabajo --agente "Claude Code"`:

| Carpeta | Resultado |
|---|---|
| `retencion-instalacion-20261214` (liberada, vacía) | ELIMINAR la carpeta vacía |
| `consolidacion-entregas-20261214` (liberada) | sólo queda evidencia (`scripts`): CONSERVAR |
| `acceso-integral-desktop-20261214` (liberada por Codex) | rechazado: la reserva es de Codex |
| `mantenimiento-almacenamiento-20261214` (este trabajo) | rechazado: reserva activa, proceso en ejecución y modificada hace 0 min |

Sin cambios: Drive, OFICINA, la raíz de trabajo y las carpetas de Codex no se tocaron; ninguna eliminación real; ninguna tarea programada registrada.
