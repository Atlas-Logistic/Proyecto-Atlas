# OFICINA: migración P0 + coexistencia Desktop-PULL + cierre de publicaciones interrumpidas + reintentos Cloud del diario y de la renovación del lease + ficha B1 (P1.1, P1.2) + adicionales (P1.3) + aprobaciones (P1.4) + listados con observaciones (P1.5) + comunas y direcciones de entrega (P1.6) pendiente

CASA quedó así el 02/12/2026:

- **Motor `230b6af181cb13ea113140e4f3d70078763c0c5c`**, rama `fix/p0-atomicidad-integracion-20261202` = `a14b094` (informe vigente publicado antes del manifiesto, sobre `cccd8ad`) + atomicidad de la ficha B1 (lote todo o nada con un solo punto de confirmación; confirmación incierta resuelta en la siguiente alineación; con más de 50 rutas el estado operativo va en el último bloque y Drive se publica junto al final) + corrección de destino B1 por varias guías, viaje o transporte (`c933248`): un lote de la acción oficial con una sola confirmación; un viaje con otra dirección conocida no se une sin nombrar las guías. Un 503 transitorio al renovar el lease ya no lo da por perdido (reintento acotado 0,5/1,5/4 s solo ante fallos transitorios; un 409 lo sigue perdiendo al primer intento). Incluye además reintentos acotados e idempotentes ante fallas transitorias de Cloud (HTTP 503/502/504/429, red) al persistir el diario de custodia y la compleción de correcciones de campo interrumpidas tras su asiento (`acciones_operacionales_cli.py completar-publicacion`), el cierre auditado, sin reaplicar, de publicaciones documentales interrumpidas cuyo efecto ya está confirmado (`acciones_operacionales_cli.py cerrar-publicacion`), la coexistencia Desktop-PULL (la sesión Desktop registra una solicitud de turno y PULL cede entre envíos y entre fases, sin perder ni duplicar envíos), el reintento seguro de recepcion Mobile tras cortes, el P0 estructural de `d8059905` sin cambios, la ficha integral B1 (P1.1), su edición (P1.2), los adicionales por lenguaje natural (P1.3), las aprobaciones de incidencias (P1.4), los listados de viajes con observaciones (P1.5) y la resolución de comunas y direcciones de entrega (P1.6, solo Motor).
- **Desktop `app.asar` 04AB6DD7…** (Desktop `df842c9`, sin cambios en P1.6), armado con el parche determinista de `scripts/migracion_p0/desktop_p1`. Produce los mismos bytes partiendo del `app.asar` E2C7E61B (Desktop `2914483`, el que tiene OFICINA), 38DBCEDE (`3f23a1a`), 1F497F65 (`afc65f6`) o 65D27EAD (`0e06c63`, el anterior de CASA).

OFICINA debe instalar **exactamente ese Motor**, no la punta de la rama, que además tiene este documento y el kit de Desktop. Después instala el mismo `app.asar`.

## Estado OFICINA 02/12/2026 (20:38): MIGRADA

- Motor `230b6af` en `Proyecto-Atlas-Estable` (respaldo `origin/respaldo/antes-p0-oficina-20261202-194736` = `b0b42e4`), raíz de trabajo `C:\AtlasTrabajo\Atlas` (G: = raíz publicada), Desktop `app.asar` 04AB6DD7 (respaldos `app.asar.antes-p0-20261202-194736` y `app.asar.antes-p1-20261202-202208` = E2C7E61B). Instalado con la excepción controlada del diario 9145 (kit `fix/kit-oficina-excepcion-9145-20261202`).
- Validado: lanzador `SIN_VERSION_PUBLICADA`; Desktop con `viajes.csv (cargado automáticamente) · 767 viajes`; B1 ficha 492806 y «viajes de ayer» (9 viajes) en solo lectura, sin confirmar nada; custodia v2218 con 0 distintos en G: y en la raíz de trabajo, 9145 intacto (8874c525…); PULL habilitado tras validar: ciclos 20:31 y 20:36 con código 0, 9145 en revisión permanente.
- Diario 9145 sin modificar ni cerrar; guía 485469 sin corregir; protocolo 3 sin activar.
- Avisos: (1) el acceso `Atlas.lnk` del escritorio abre el exe directo (el instalador sólo redirige `Atlas Viajes.lnk`); sin riesgo de escritura ya migrado, pero no pasa por la actualización automática. (2) Desktop muestra «Hay una actualización disponible · Reiniciar ahora» (electron-updater, GitHub Atlas-Viajes-Desktop): **no pulsar**, reemplazaría el asar 04AB6DD7 por el build publicado. Cerrar Atlas no instala nada (`autoInstallOnAppQuit = false`).

## Hasta migrar: OFICINA no escribe

- **Al encender OFICINA**, antes de abrir Atlas, deshabilitar su tarea PULL. El Motor anterior escribiría directo en G:.
- **No abrir Atlas en OFICINA.** El acceso directo del escritorio puede venir de CASA por OneDrive: en un equipo sin migrar abre Atlas como antes, y eso permitiría escribir.
- **El protocolo 3 sigue sin activar** (decisión de Javier). Es la única barrera técnica que impediría escribir a un Motor anterior.

## Instalación (en OFICINA)

```powershell
# El repositorio del Motor de ESTE equipo (en OFICINA no es C:\Atlas\Proyecto-Atlas sino Proyecto-Atlas-Estable).
$repo = (Get-Content "$env:LOCALAPPDATA\Atlas\desktop_operacion.json" -Raw | ConvertFrom-Json).proyecto
git -C $repo fetch origin fix/kit-oficina-excepcion-9145-20261202 fix/p0-atomicidad-integracion-20261202
git -C $repo worktree add --detach C:\Atlas\migracion-p0 origin/fix/kit-oficina-excepcion-9145-20261202
$i = 'C:\Atlas\migracion-p0\scripts\migracion_p0\instalar_equipo.ps1'
$motor = '230b6af181cb13ea113140e4f3d70078763c0c5c'
# Excepción controlada (autorizada por Javier el 02/12): SOLO este diario, intacto y en revisión permanente.
$diario = '.atlas_custodia/diarios/pc-b7804417-42c3-4be3-b8b1-9ea3db3ec36b/9145.json'
$sha = '8874c5256c1a81224722096227c4a08061ecdb4c08d6ab410d6d3842f0ced756'
# 0) Antes de empezar: la tarea PULL deshabilitada (si ya lo estaba, el instalador la deja así).
# 1) Simulación: identifica el equipo (escritor pc-13570755-...), extrae y comprueba el atlas_core de $motor y corre el preflight con él.
powershell -NoProfile -ExecutionPolicy Bypass -File $i -Equipo OFICINA -Commit $motor -Rama fix/p0-atomicidad-integracion-20261202 -DiarioAceptado $diario -DiarioAceptadoSha256 $sha
# 2) Si el preflight dice LISTO y el escritor y los accesos directos son los esperados: aplicar exigiendo el escritor completo.
powershell -NoProfile -ExecutionPolicy Bypass -File $i -Equipo OFICINA -Commit $motor -Rama fix/p0-atomicidad-integracion-20261202 -DiarioAceptado $diario -DiarioAceptadoSha256 $sha -EscritorEsperado <escritor de la simulación> -Aplicar
# 3) Desktop: simulación y luego aplicar (toma el Python del Motor de desktop_operacion.json). Exige app.asar E2C7E61B, 38DBCEDE, 1F497F65 o 65D27EAD.
$d = 'C:\Atlas\migracion-p0\scripts\migracion_p0\desktop_p1\instalar_desktop.ps1'
powershell -NoProfile -ExecutionPolicy Bypass -File $d
powershell -NoProfile -ExecutionPolicy Bypass -File $d -Aplicar
# 4) Validar (Desktop con viajes cargados, B1, custodia) y SOLO entonces habilitar el PULL:
#    Enable-ScheduledTask -TaskPath '\Atlas\' -TaskName 'Atlas Mobile - PULL Cloud a Motor'
git -C $repo worktree remove C:\Atlas\migracion-p0
```

### Excepción controlada del preflight (diario 9145)

El diario `pc-b7804417-…/9145.json` (turno CASA 01/12, base v1498) quedó en revisión permanente: `recuperar_turno` lo bloquea por `VERSION_POSTERIOR` y `CONTENIDO_NO_CUSTODIADO`, y ningún comando lo cierra sin recuperarlo. Contiene las 4 correcciones B1 de la guía 485469, que **no** están en Cloud; quedan sin aplicar por decisión de Javier. La migración no toca el diario ni la guía.

- La custodia se verifica con `verificar_preflight_p0.py` usando el `atlas_core` del commit destino (extraído con `git archive` y comprobado archivo por archivo contra git), no con el Motor instalado: `b0b42e4` no conoce los diarios y los cuenta como un archivo distinto.
- LISTO sólo con: una misma versión del manifiesto, 0 distintos operacionales, sin `pendiente.json`, y como único diario abierto el aceptado, con la misma ruta y el SHA-256 completo, íntegro, no vigente, sin `cierra`/`recuperacion` y con todos sus bloqueos permanentes. Otro diario, otra huella, el diario cerrado o recuperable, o cualquier diferencia: NO LISTO.
- Arnés: `python -I -B scripts\migracion_p0\pruebas\validar_excepcion_preflight.py --codigo <atlas_core de 230b6af>` (24 casos).


El instalador del Motor hace lo mismo que en CASA:

- respalda el Motor (rama remota), la configuración local, `app.asar` y los accesos directos;
- guarda en stash los cambios locales sin commit;
- cierra Atlas, espera el preflight (0 distintos, sin diarios) y pausa el PULL;
- actualiza el Motor (avance rápido) y crea la raíz de trabajo `C:\AtlasTrabajo\Atlas` (copia de G:, unos 5 GB);
- reactiva el PULL, redirige los accesos directos y verifica el primer ciclo y la custodia.

El de Desktop arma el candidato desde el `app.asar` instalado y exige el SHA-256 de CASA (04AB6DD7…). Respalda el anterior en `resources\app.asar.antes-p1-<fecha>` y lo restaura ante cualquier falla. No toca datos ni el Motor.

**Si el Desktop de OFICINA no es E2C7E61B, 38DBCEDE, 1F497F65 ni 65D27EAD**, el script se detiene sin cambiar nada. En ese caso hay que pedir revisión: el Motor nuevo funciona con el Desktop anterior, solo que sin la ficha integral, el ajuste de incidencias de P1.3, el panel de aprobaciones de P1.4 ni el título del listado PDF de P1.5.

Si falla el Motor: `revertir_equipo.ps1 -Aplicar` desde el mismo worktree (ver PLAN_MIGRACION_P0.md). Para volver atrás solo Desktop: copiar el respaldo `app.asar.antes-p1-<fecha>` sobre `app.asar` con Atlas cerrado.

## Después de OFICINA (con ambos equipos verificados)

1. `protocolo_d1.ps1 -Nivel 3` en simulación y luego con `-Aplicar`, desde el repositorio Cloud con wrangler.
2. Publicar la primera versión desde CASA (PLAN_MIGRACION_P0.md, paso 5).
3. Antes del paso 2: en CASA, `C:\Atlas\Proyecto-Atlas` no debe tener cambios sin commit en archivos versionados. La actualización automática y `revertir_equipo.ps1` se niegan a actuar si los hay.

## Verificación de referencia (CASA, 27/11 y 30/11)

- Ciclos PULL con código 0, con la raíz redirigida a `C:\AtlasTrabajo\Atlas`.
- Custodia: 0 distintos y sin diarios abiertos.
- Ingreso manual real de 2 guías desde Desktop por el camino P0, publicado en G: y confirmado.
- Consulta B1 de solo lectura sobre G:; ficha integral por guía y transporte con navegación, original y exportaciones (P1.1 y P1.2).
- El lanzador `iniciar_atlas.ps1` responde `SIN_VERSION_PUBLICADA`.
- P1.3 (30/11): en el Desktop instalado, con datos reales, las tres frases de adicionales (Portezuelo 483732/483934; Versalles 482634, declarativa y como orden) llegan a la vista previa de VIAJE_AGREGAR_OBSERVACION, una vez por viaje, y se cancelan sin cambios.
- P1.4 (30/11): Motor `d71eab3` + `app.asar` 65D27EAD. Aprobaciones de incidencias desde B1 (panel y lenguaje natural), con vista previa y confirmación; las cinco estadías históricas sin aprobación explícita siguen pendientes. Ver la verificación del instalado en COORDINACION.md.
- P1.5 (30/11): Motor `07952a6` + `app.asar` 04AB6DD7. Listados de viajes con observaciones completas (rango «del 15 de octubre al 25 de noviembre»), agrupados por chofer y en orden cronológico; PDF fiel al listado visible. Ver COORDINACION.md.
- Destino B1 por alcance (02/12): Motor `cccd8ad` = `4ab6d44` + `c933248` (Desktop sin cambios; el asar 04AB6DD7 ya muestra la tabla y «Sí, aplicar»). «El destino de la(s) guía(s) A, B / del viaje T / del transporte T es DIRECCIÓN, COMUNA» prepara una corrección oficial por documento, con guía, valor anterior y nuevo, y las guías del mismo viaje que no cambian; si el viaje tiene guías con otra calle/número no prepara nada y pide nombrar las guías. Arnés: `scripts/validacion_destino_b1`. Ver COORDINACION.md.
- Reintentos Cloud del diario (02/12): Motor `923f85b` (Desktop sin cambios). Un 503 aislado de Cloud al subir el diario ya no detiene una corrección B1: se reintenta hasta 3 veces (≈6 s) y la confirmación relee la marca antes de repetir. Si aun así queda «lectura detenida» y el token tiene asiento en el ledger, `completar-publicacion --token <t>` muestra la previa (no escribe) y pide autorización antes de `--aplicar`; sin asiento, usar `cerrar-publicacion`. Los reintentos quedan en `%LOCALAPPDATA%\Atlas\cache\estado_confirmado\reintentos_cloud.jsonl` con su `correlacion_id`. Ver COORDINACION.md.
- Estado CASA 02/12 (14:03): Motor `923f85b` INSTALADO (respaldo `origin/respaldo/antes-diario-503-casa-20261202` = `156afda`). La corrección 06c5c060 (guía 488781, peso 17510) quedó completada y auditada en CASA y su resultado ya está en Cloud: OFICINA no debe repetirla, la recibe al alinearse. Worker Cloud `dd8b61e` (versión `818dd464`, PWA 0.17.23 sin cambios) con registro persistente (Workers Logs, 7 días, invocation_logs desactivado): cada solicitud del Motor a estado/escritor deja `atlas_worker_solicitud` y cada falla `atlas_worker_excepcion`, ambos con `correlacion_id`; la respuesta trae la cabecera `x-atlas-correlation-id`, que el Motor guarda en `reintentos_cloud.jsonl`. Un 503 SIN esa cabecera no salió del código del Worker (plataforma Cloudflare). OFICINA no despliega nada del Worker. Diario 9145 sigue intacto (sólo aviso).
- Cierre de publicación interrumpida (02/12): Motor `156afda`. En CASA se cerró la publicación d236fae0 (guía 492737) con efecto ya confirmado; el registro de acciones es compartido, así que OFICINA no necesita repetirlo. Si OFICINA viera «lectura detenida: publicación documental incompleta», revisar con `cerrar-publicacion --token <t>` (previa, no escribe) y pedir autorización antes de `--aplicar`. El diario 9145 sigue abierto en revisión: no bloquea operaciones, pero el preflight de migración de OFICINA se detiene mientras exista (ver COORDINACION.md).
- Coexistencia Desktop-PULL (02/12): Motor `a23d3bc` (Desktop sin cambios, `app.asar` 04AB6DD7). Con un PULL largo en curso, la corrección B1 y el ingreso manual desde Desktop ya no fallan a los 150 s: PULL termina y confirma el envío en curso y cede el turno; el resto de la cola entra en el ciclo siguiente. Un ciclo PULL que cede termina con `"escritor_operativo": "CEDIDO"` o `"cedido_a_operador"` y código 0: es normal. Ver COORDINACION.md.
- P1.6 (30/11): Motor `f55eda4` (Desktop sin cambios, `app.asar` 04AB6DD7). DESPACHAR A se resuelve sobre una lectura operable: campos pegados en los bordes (FECHA, RUT, RUT CHOFER, RETIRA, PATENTE, CARRO) recortados y comuna OCR de la cola reparada (OUILICURA, CERAILLOS); el texto documental no cambia. Ver COORDINACION.md.
- Renovación del lease ante 503 (02/12): Motor `4ab6d44` INSTALADO en CASA 14:55 (respaldo `origin/respaldo/antes-renovar-lease-casa-20261202` = `923f85b`). Verificado en producción: corrección B1 real de Javier (guía 492806, material «ROLLO HORMIGON 8MM A630-420H (N)», token 2816a07b) persistida una vez en raíz de trabajo, G:, ledger, informe vigente y Cloud (custodia v2181, 0 distintos); PULL código 0; diario 9145 intacto. OFICINA instala exactamente `4ab6d44`.
- Atomicidad B1 integrada (02/12): Motor `230b6af` INSTALADO en CASA 18:1x (respaldo `origin/respaldo/antes-atomicidad-casa-20261202` = `a14b094`). Verificado: PULL 18:22/18:26 código 0, custodia v2218 0 distintos (solo 9145, intacto), Desktop abre con el informe cargado, B1 ficha y vista previa de lote (cancelada) por el canal Desktop sin cambios de datos. OFICINA instala exactamente `230b6af` (incluye `a14b094`, que solo actúa con raíz publicada: junto con su migración P0).
