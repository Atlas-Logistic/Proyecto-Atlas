# Coordinación — B1 correcciones, 2026-11-09

Trabajo aislado en `C:/Atlas/pruebas/b1-correcciones-generales-20261109/motor`, rama `feat/b1-correcciones-generales-20261109`, desde `4204163`. No modificar los worktrees de otros agentes ni datos operacionales.

- `d178377`: recupera el cambio focal de `e478c8b` y sus pruebas; conserva destino y ruta ante corrección de folio.
- `2a6b9ed`: distingue confirmación humana de B1 de una corrección automática al proyectar el destino.
- Verificación sintética: `tests/test_revision_sin_folio_p0.py` y `tests/test_acciones_operacionales.py`, 63 aprobadas.
- Prueba pendiente encontrada en `C:/Atlas/pruebas/revision-sin-folio-20261109/motor/tests/test_tarjeta_documental_sin_folio_p0.py`: tres casos fallan; las instrucciones desde tarjeta sin folio aún no se interpretan. Se conserva el original en su worktree.
- No habilitar ni desplegar escrituras generales de B1: falta identidad estable para todos los campos, conservar correcciones en cualquier orden y publicación coherente del dataset, ledger, bandeja y reporte ante fallos o pérdida del escritor. La restauración actual cubre la aplicación inicial pero los pasos posteriores ocurren fuera del bloque de recuperación; no demuestra publicación atómica para lectores ni recuperación ante interrupción.
- Pendiente: evitar revalidaciones y cambios operacionales por correcciones documentales, señalar rutas que requieran comprobación, implementar lenguaje natural y pruebas individuales y combinadas para los campos solicitados.

## Cierre focal: tarjeta documental sin folio

B1 identifica la tarjeta por archivo, transporte y fila vigente; admite folio, obra existente y destino con vista previa y confirmación. En este flujo conserva los estados y la ruta histórica y marca la ruta para comprobación ante un destino nuevo. Se probó el caso 0000369009 en tres órdenes, con cliente y original intactos, y el rechazo de identidades ambiguas. Las tres pruebas pendientes y las regresiones relacionadas aprobaron. La publicación coherente general sigue fuera de este componente; no se desplegó ni se escribieron datos productivos.

## Publicación B1: avance parcial, instalación bloqueada

Se registra de forma durable el inicio de las tres correcciones antes de escribir. Si el proceso se interrumpe, el token y nuevas correcciones documentales quedan bloqueados; también se rechazan confirmantes automáticos. Dos pruebas sintéticas cortan antes y después del ledger y comprueban que el reintento no duplica la decisión. Esto no recupera la publicación ni hace atómica la lectura de dataset, ledger, bandeja y reporte: permanecen pendientes la recuperación segura y el protocolo común de publicación y lectura. No instalar en CASA hasta resolver y probar esos puntos. El motor CASA seguía en `4204163`; no se pausó ni modificó PULL.

## Recuperación sin efectos

La marca de inicio conserva huellas de dataset, ledger, bandeja y estado del reporte, junto con la confirmación humana. La capa oficial puede reanudar, con la misma confirmación y comprobando nuevamente el preview, sólo si esas huellas siguen iguales y el token no está en el ledger. Si detecta una diferencia, no restaura ni aplica. Se probaron reinicios para folio, obra y destino, cambio ajeno y exclusión de un reintento concurrente. Las marcas anteriores a este cambio, sin huellas o confirmante, no se recuperan automáticamente. La recuperación de publicaciones parcialmente escritas y la coherencia de lectores todavía no están resueltas: no instalar ni ampliar campos.

## Prueba reproducible de publicación parcial

La reproducción original detuvo una corrección de folio después de escribir el CSV y antes del ledger, y mostró que un lector podía leer el folio nuevo y el ledger anterior.

## Protección de la lectura oficial B1

La capa de acciones usa el mismo bloqueo portable para sus lecturas de filas, decisiones, consultas y previews. `instantanea_documental` toma dataset, ledger y bandeja bajo una única adquisición. Un lector en otro proceso espera durante la escritura; tras un corte, una publicación sin terminar provoca un rechazo explícito. La espera tiene límite de tres segundos; el bloqueo huérfano usa la caducidad existente de seis horas y la marca de publicación sigue impidiendo lecturas parciales después de esa caducidad. Las pruebas con otro proceso y con terminación forzada son sintéticas. Lecturas directas de archivos por reportes, Desktop u otros consumidores no quedan protegidas; tampoco se ha implementado recuperación de escrituras parciales. No declarar resuelta la publicación completa ni instalar. No se modificaron CASA, PULL, Desktop, Mobile ni Worker.

## Inspección de interrupciones

La capa de acciones puede comparar las huellas previas y actuales de dataset, ledger, bandeja y estado del reporte, y verificar el token, la identidad documental, el valor y la confirmación humana en el ledger. Una diferencia sólo indica que el archivo cambió; no atribuye su autor ni autoriza sobrescribirlo. Se probaron cortes sintéticos antes y después del ledger, después de la bandeja y después del estado del reporte, además de folio, obra, destino y confirmación alterada. La recuperación sigue bloqueada si hay archivos modificados: falta identificar sin ambigüedad los cambios propios frente a concurrentes y completar o revertir cada etapa con seguridad. Los lectores directos siguen fuera del bloqueo; no declarar publicación coherente ni instalar.

## Recuperación parcial con reintento automático

Se recuperan seis escenarios sintéticos: corte tras confirmar y antes de modificar datos para folio, obra o destino (tres); corte tras el CSV y antes del ledger para folio u obra conservando estado (dos); y corte tras el ledger de destino sin recalcular ruta y antes del reporte (uno). Un reintento del mismo token conserva la confirmación original, comprueba huellas y resultado canónico, y reejecuta por la acción oficial; si el reporte falla, mantiene la marca y no registra aplicación definitiva. Para el CSV y el ledger se verifica byte por byte el resultado esperado y se restaura el respaldo sólo bajo el bloqueo de ese recurso. Se probaron reinicio en otro proceso, reintentos, conflicto ajeno, segundo corte tras restauración y generación de reporte real sintético.

Esto no cubre los cortes posteriores al ledger de folio u obra, la bandeja ya trasladada ni el estado de reporte ya publicado: siguen bloqueados ante diferencias. Los lectores directos de reportes y otros consumidores siguen fuera de `instantanea_documental`. No declarar completa la publicación coherente ni instalar.

## Recuperación tras ledger y bandeja

Folio y obra con ledger escrito, y folio con bandeja trasladada, se recuperan al reintentar el token si dataset, ledger y bandeja coinciden byte por byte con sus estados previos o el resultado canónico de esa operación, y el estado del reporte permanece sin cambio. Se verifican identidad, confirmante y valor; los respaldos se restauran bajo los locks locales de los recursos y la acción oficial vuelve a comprobar el preview. Se probaron cortes adicionales durante la restauración, reinicio, reintentos, conflictos ajenos y comparación con una ejecución sin corte.

El estado del reporte ya publicado **sigue bloqueado** para folio, obra y destino. Una prueba con generación real sintética interrumpe justo después de publicar ese estado y comprueba que el reintento no lo sobrescribe. No existe aún evidencia durable suficiente para atribuir ese estado al token sin confundirlo con una publicación concurrente. Los lectores directos de reportes siguen sin protección; no declarar completa la publicación coherente ni instalar.

## Reserva liberada — Motor: ingreso Desktop multiempresa (2026-11-19)

- Alcance reservado: contrato Motor para acciones capacidades e ingresar, validación contextual empresa/perfil, custodia y auditoría por lote, y pruebas sintéticas aisladas.
- Fuera de alcance: Desktop, Cloud, Mobile, PULL productivo, credenciales y datos CASA/OFICINA.
- Base documental: `2ae8738` (`feat/perfiles-documentales-20261118`). El contrato Desktop `37edd8b` no está disponible en este repositorio/remoto tras `git fetch`; se implementó una frontera compatible y se deja esta limitación explícita.
- Cierre: `f4b7775`; pruebas sintéticas aprobadas y rama respaldada en `origin/feat/motor-ingreso-multiempresa-20261119`.

## Reserva liberada — Motor: compatibilidad de ingreso MBT anterior (2026-11-19)

- Alcance reservado: normalización de solicitudes `ingresar` antiguas sin empresa/perfil y pruebas sintéticas de compatibilidad. No se modifican Desktop, OCR, reglas documentales, Mobile, Cloud ni PULL.
- Cierre: `12c630d`; pruebas aisladas aprobadas y respaldo remoto verificado.

## Reserva liberada — Desktop: acceso real de MBT con administrador único (2026-11-19)

- Alcance: rol administrador del acceso Desktop (`c258b92`), herramienta y procedimiento de activación/recuperación, pruebas con copias aisladas. Sin cambios en el código Motor.
- Cierre: Atlas-Viajes-Desktop `75d2398` (rama `feat/acceso-admin-mbt-20261119`, respaldada en origin). Preparado y validado, **no activado**: falta desplegar un Desktop con la rama y el alta por Javier (`docs/ACCESO_ADMIN_MBT_ACTIVACION_20261119.md`). Motor `918d629` y `f4b7775`+ compatibles con el ingreso MBT de la sesión (campo `usuario`).

## Reserva liberada — Desktop: instalable MBT con acceso administrador (2026-11-19)

- Alcance: integrar `75d2398` + `15f8799`, construir y probar el instalador en aislamiento. Sin cambios en el código Motor.
- Cierre: Atlas-Viajes-Desktop 1.4.5, build `a11dd01` (rama `release/desktop-mbt-acceso-20261119`, respaldada en origin). NO instalado ni activado. Compatible con Motor `b09bd28` y con el Estable instalado `918d629` (ingreso MBT real verificado con ambos). Con `918d629`, cuatro funciones de fichas de CASA (licencia automática, varias clases, corrección de fechas, revisión documental simple) requieren Motor actualizado.

## Reserva liberada — Motor OFICINA: actualización compatible Desktop 1.4.5 (2026-11-19)

- Alcance exclusivo: evaluar y preparar actualización del Motor de OFICINA desde `918d629` a la referencia multiempresa `b09bd28`; pruebas sintéticas de fichas y regresión de ingreso MBT heredado, OCR, viajes y B1; procedimiento de actualización y reversión.
- Prohibido: instalar, reiniciar o modificar el Motor real de OFICINA, y tocar CASA, Desktop, Mobile, Cloud, PULL o datos operacionales.
- Resultado: `918d629` es ancestro de `b09bd28`; se aprobaron 95 pruebas sintéticas focales de fichas/ingreso y 136 regresiones heredadas de OCR, viajes y B1. Procedimiento de actualización y reversión preparado en `docs/ACTUALIZACION_MOTOR_OFICINA_DESKTOP_1_4_5_20261119.md`. No se instaló, reinició ni modificó OFICINA ni datos operacionales.

## Reserva liberada — OFICINA: precondición de identidad MBT (2026-12-10)

- Alcance exclusivo: recuperar por custodia el registro confirmado `catalogos_privados/desktop_usuarios.json` desde `G:\Mi unidad\Atlas` hacia `C:\AtlasTrabajo\Atlas`. Sin altas, contraseñas, cambios de identidad, datos operacionales, Cloud, CASA, protocolo mínimo ni modificaciones del diario 9145.
- Cloud confirmado v3059 contiene la ruta con SHA-256 `5174fc293ff1d6f4da9abc930eaa90a30e2af43922f534e70b6a023b673d5a80`; la copia publicada tiene esa misma huella y declara `empresa_id=mbt`, `exigir_identidad=true`. La raíz de trabajo no tiene el archivo. La copia P0 se creó el 02/12 y el registro publicado fue posterior; `230b6af` sólo lo incorpora mediante alineación P0 bajo lease, no por réplica directa de Drive.
- La marca contiene 1671 archivos y la raíz de trabajo requiere alineación de 109 rutas. Se invocó el canal oficial `LeaseEscritorOperativo` + `CustodiaEstado.alinear`, sin procesar Mobile ni escribir manualmente; devolvió `ESCRITOR_LOCAL_OCUPADO` y no cambió nada.
- Bloqueo: el PULL programado mantiene el turno local desde 10:12, con los procesos del Motor y RapidOCR activos. El log conserva sólo la excepción conocida `.atlas_custodia/diarios/pc-b7804417-42c3-4be3-b8b1-9ea3db3ec36b/9145.json`. No se forzó su cierre. La evidencia archivada del diario conserva SHA-256 `8874c5256c1a81224722096227c4a08061ecdb4c08d6ab410d6d3842f0ced756`, con bloqueos permanentes `CONTENIDO_NO_CUSTODIADO` y `VERSION_POSTERIOR`.
- Continuación segura: esperar que PULL libere el turno o diagnosticar/cerrar ese ciclo por su procedimiento operativo; después ejecutar sólo la alineación P0 y exigir `--verificar` con 0 diferencias y la misma huella en ambas raíces. Reserva liberada.

## Reserva liberada — OFICINA: recuperación PULL y alineación P0 (2026-12-10)

- Se pausó temporalmente la programación de nuevos ciclos y luego se restituyó la tarea `Atlas Mobile - PULL Cloud a Motor` a su estado original (`Running`). Desktop permaneció cerrado.
- El ciclo iniciado a las 10:12 mantiene el proceso del Motor y su hijo RapidOCR, el turno local y el lease Cloud de OFICINA (época 10938); el lease sigue renovándose, pero el log no progresa más allá del aviso del diario 9145. La solicitud cooperativa de turno oficial se registró y agotó su espera sin cesión. No se eliminaron locks, no se liberó el lease a la fuerza ni se terminaron procesos.
- Durante ese ciclo la alineación P0 ya incorporó `catalogos_privados/desktop_usuarios.json` en `C:\AtlasTrabajo\Atlas` (10:19). Huella publicada y de trabajo: `5174fc293ff1d6f4da9abc930eaa90a30e2af43922f534e70b6a023b673d5a80`; el registro conserva `empresa_id=mbt` y `exigir_identidad=true`.
- Consulta de diarios Cloud: sólo permanece `9145.json` de CASA, SHA-256 `8874c5256c1a81224722096227c4a08061ecdb4c08d6ab410d6d3842f0ced756`, no vigente y con los bloqueos permanentes conocidos. No hay diario nuevo de OFICINA ni `pendiente.json` local.
- Bloqueo pendiente: no fue posible completar `--verificar` global con 0 diferencias ni observar un ciclo PULL terminado correctamente porque el escritor vivo sigue retenido y la comprobación quedó esperando Cloud. La recuperación segura exige que ese ciclo cierre por su procedimiento operativo; sólo entonces repetir `--verificar`, comprobar 0 diferencias y el siguiente ciclo correcto. Reserva liberada.

## Reserva liberada — P0 OFICINA: recuperación del PULL retenido (2026-12-10)

- Se pausaron nuevos ciclos y se identificó el árbol retenido: `wscript.exe` 18268 -> PowerShell 27628 -> Python Motor 12532 -> Python/RapidOCR 3576, iniciado entre 10:09 y 10:12. No registró actividad útil posterior al aviso de 9145.
- Antes de detenerlo se comprobó: no había `pendiente.json` ni `publicacion_pendiente.json` local, no existía diario remoto propio de OFICINA y Cloud sólo exponía el diario 9145 de CASA, intacto y no vigente. Por ello, y con autorización expresa, se detuvo exclusivamente ese árbol; no se borraron locks ni se forzó el lease. Cloud dejó expirar el lease 10938 de forma natural.
- La recuperación oficial P0 tomó la época 10940 y detectó el turno local abandonado. Quedó bloqueada en una conexión HTTPS a Cloud sin avance ni diario pendiente; se cerró ese segundo árbol sin operaciones no confirmadas. El lease 10940 queda para expiración natural; no fue revocado.
- La tarea PULL fue restaurada y está `Ready`; Desktop sigue cerrado. La identidad MBT permanece con igual SHA-256 en ambas raíces y 9145 no cambió.
- Bloqueo real: la comunicación Cloud de la alineación/verificación P0 permanece colgada, por lo que no es posible demostrar custodia global con 0 diferencias ni ejecutar/observar un ciclo PULL completo de código 0 sin una respuesta del servicio. No se modificaron datos, Cloud, CASA, credenciales ni protocolo mínimo. Reserva liberada.

## Reserva liberada — Desktop: distribución de la corrección PDF columna A (2026-12-10)

- Claude Code (OFICINA). Alcance exclusivo: verificar la exportación PDF del Desktop empaquetado `73e1d1a` (asar `EE0B2720`) en aislamiento sintético bajo `C:\Atlas\pruebas\mbt-pdf-combinacion-fecha-20261210`; publicar su ZIP en `G:\Mi unidad\Atlas_plataforma\distribucion\desktop\2026-12-10`; entregar ruta, commit y huellas a Codex para el kit acumulativo de OFICINA.
- Prohibido: instalar, modificar Motor o el exportador, intervenir el Desktop operativo, el kit de OFICINA o datos operacionales reales. No toca las entradas ni reservas de Codex.
- Exportación verificada desde el Desktop empaquetado en aislamiento (modo sintético `ATLAS_PRUEBA_ROOT`, LOCALAPPDATA propio, sin acceso, red cerrada): 46 viajes, 154 guías, 5 páginas; una sola celda «Fecha» combinada y con fecha en cada página, todas las guías presentes. Exportador sin cambios; no se repitieron las 87 pruebas.
- **Entrega a Codex para el kit acumulativo de OFICINA:**
  - ZIP privado `G:\Mi unidad\Atlas_plataforma\distribucion\desktop\2026-12-10\desktop-73e1d1a-ee0b2720.zip`, 8 762 786 bytes, SHA-256 `799ED4319C84B07D0C341AE883C3C9A7399154F43C69DEE3297BCD7A0FA6FCB9` (Drive id `1bEQniq5j6xRfdgTZ6KyvnbVRTbm_VUpZ`).
  - `resources/app.asar` `EE0B2720FDF170B357ED069FF8DBC480F8D4E3BEB53C0C6D7AC50D0172775E33`; `resources/app.asar.unpacked/src/consulta_python.py` `36B58BD4A5BFF4B2EE9C19C4C0DDB4CAE65F502B0648382CF782FC409CD90A75` (sin cambio).
  - Desktop: cambio funcional `73e1d1a` sobre `ec50547`; documentación `c98f2fd` en `origin/fix/mbt-pdf-combinacion-fecha-20261210` (verificado). Base de comparación: `desktop-ec50547-2e7e35fb.zip` (asar `2E7E35FB`). Frente a ella sólo cambia `src/exportacion_mbt_pdf.js`; otros 10 archivos difieren únicamente en fin de línea (CRLF del build limpio), idénticos al normalizar.
  - Para el kit: incorporar `EE0B2720` como destino Desktop y conservar el asar instalado en OFICINA como base de reversión; comprobar que el kit acepte el hash que OFICINA tenga instalado.
- Verificación: SHA-256 completo de la copia sincronizada y de una descarga independiente por la API de Drive, idénticos; `testzip` sin errores; permisos: sólo propietario, visibilidad `PRIVATE` en el archivo y en la carpeta.
- Sin instalación, sin cambios en Motor ni en el kit, sin intervenir el Desktop operativo ni datos reales. Documentación: `docs/MBT_PDF_COMBINACION_FECHA_20261210.md` (Desktop). Reserva liberada.

## Reserva liberada — Desktop: recordar múltiples usuarios y contraseñas (2026-12-10, apertura; ver cierre más abajo)

- Claude Code (OFICINA). Rama Desktop `feat/credenciales-recordadas-20261210` desde `c98f2fd` (conserva la corrección PDF), worktree `C:/Atlas/pruebas/desktop-credenciales-recordadas-20261210/desktop`; reserva también en `COORDINACION-SOLO-CONSULTA.md` de esa rama (`97ddaa8`).
- Sólo la pantalla de acceso del lanzador Desktop. No toca Motor, Cloud, Mobile, datos reales, el kit de Codex, la recuperación de OFICINA ni el Desktop instalado. Sin instalar.

## Reserva liberada — P0 OFICINA: descarga de objetos custodiados (2026-12-10)

- Claude Code (OFICINA). Rama Motor `fix/p0-descarga-objetos-20261210` (`311f562` + `949cbe4` sobre `230b6af`), respaldada y verificada en origin; worktree `C:/Atlas/pruebas/p0-descarga-objetos-20261210/motor`. Detalle: `docs/P0_DESCARGA_OBJETOS_CUSTODIADOS_20261210.md` de la rama.
- **Diagnóstico: lentitud del enlace, no bloqueo del Worker ni incompatibilidad.** Medido con curl (sólo lectura, sin lease): `GET objetos` con primer byte en 0,99 s (404 en 0,8 s), 200 sin `content-encoding` y con `Content-Length`, a ~95 KB/s; el propio Cloudflare entregó ~140 KB/s en el mismo enlace (hotspot 172.20.10.x). El handler de `33f90c4` (D1 → `R2.get` → stream) no retiene cabeceras. La compresión sólo afecta a subidas en `f638430` y no interviene. "Sin cabeceras en 10 s" vino de `Invoke-WebRequest -TimeoutSec 10`, que cubre todo el cuerpo (unos 35 s para 3,2 MB).
- **La alineación avanzaba**: los 43 archivos se restauraron entre 10:25 y 11:01, a 25–90 s por JPEG. Los procesos terminados durante el diagnóstico anterior estaban progresando. `reintentos_cloud.jsonl` muestra 4 pausas del enlace (`TimeoutError` / `RemoteDisconnected`) recuperadas al segundo intento, con 120 s de espera cada una.
- Estado real sin intervención: ciclo 10:51 con FIN 0 a las 11:26:54 (3 envíos Mobile procesados); ciclo 11:30 con FIN 0. `--verificar` (sólo lectura): v3113, 1684 archivos, **0 distintos**; sólo sigue abierto el diario 9145 conocido, intacto. La identidad MBT conserva `5174FC29…5A80`.
- Defecto corregido en el cliente Motor (no en Cloud): las descargas no tenían plazo total (el timeout era por socket), no reintentaban un cuerpo truncado y `alinear` no daba señal de avance. Ahora: plazo `60 s + bytes/8 KB/s` (tope 30 min), tamaño exacto, truncado y plazo vencido son transitorios con los reintentos existentes y luego cierre seguro, inactividad GET de 60 s (PUT conserva 120 s), avisos de inicio y fin en el log y `%LOCALAPPDATA%\Atlas\cache\estado_confirmado\alineacion_progreso.json`. Para diagnosticar: si `actualizado` avanza, **no terminar el ciclo**.
- Validación sintética: 12 pruebas nuevas, incluido un servidor HTTP real (goteo, pausa, corte); 10 fallan en `230b6af`. 23 archivos de regresión aprobados, salvo `test_heartbeat_renueva_mientras_el_pull_sigue_activo`, que falla igual en `230b6af` (temporización). Sobre CASA `f638430`: aplica con un conflicto trivial de imports y 60 pruebas aprobadas con `ATLAS_DATA_DIR` sintético. Protocolo y Worker sin cambios: es compatible con ambos equipos.
- Sin despliegue de Cloud ni Motor, sin modificar datos, instalaciones, PULL ni el diario 9145. La instalación requiere autorización (kit habitual). Reserva liberada.

## Reserva liberada — Desktop: recordar múltiples usuarios y contraseñas (2026-12-10)

- Claude Code (OFICINA). La rama Desktop `feat/credenciales-recordadas-20261210` quedó publicada y verificada en origin, en `b010c69`. El código está en `bc804ce`, sobre `c98f2fd`, y conserva la corrección PDF.
- La pantalla de acceso suma un selector de cuentas recordadas, «Recordar usuario», «Recordar contraseña» (voluntaria y desmarcada por defecto), «Quitar» y la última cuenta usada. No hay ingreso automático. Las contraseñas se cifran con `safeStorage`/DPAPI de forma local, en `%LOCALAPPDATA%\Atlas\acceso\cuentas_recordadas.json`, y siempre pasan por el verificador oficial. Si la cuenta se revocó o la contraseña cambió, la recordada se borra.
- Validación del Desktop empaquetado y aislado: 14/14 con dos empresas ficticias, incluidos reinicio, otro ejecutable, cambio de contraseña, revocación y quitar cuenta. Unitarias: 11/11 nuevas; la suite completa tiene las mismas 10 fallas que `c98f2fd`.
- **Paquete privado, NO instalado**:
  - Archivo `G:\Mi unidad\Atlas_plataforma\distribucion\desktop\2026-12-10\desktop-bc804ce-2a74d1fb.zip`, 8 872 959 bytes.
  - SHA-256 `3634BF48D56968B503DB5684704071AA8F3AFB5ED21DD8260B89359AFB56829F`, Drive id `1KlvV72SnQM_s7DEgxVmDLaAtbzaPUIis`, PRIVATE, solo propietario.
  - `resources/app.asar`: `2A74D1FB555D9648DDADE442DD701ACD6FA76F9ADF6C956806690268AFF4852E`.
  - `consulta_python.py`: `36B58BD4…0A75`, sin cambio.
- **No se incorporó al kit de Codex.** Si se decide incluirlo, reemplaza a `EE0B2720` porque lo contiene. No se tocó Motor, Cloud, Mobile, datos reales, el kit ni la recuperación de OFICINA. Ver `docs/CUENTAS_RECORDADAS_ACCESO_20261210.md` en Desktop.

## Reserva liberada — Consolidación Motor + Desktop (2026-12-10)

- Claude Code (OFICINA). Rama `integracion/consolidacion-motor-desktop-20261210`, publicada y verificada en origin en `6ab267e`. El código está en `5e5bef1` (árbol `8e2a07be…`) = `f638430` + `311f562` + `949cbe4` (cherry-picks `1443c55` y `5e5bef1`; el único conflicto fue de imports, `gzip` + `http.client`). Único archivo de código cambiado: `atlas_core/estado_confirmado.py` (blob SHA-256 `000FE054…3669`). Protocolo 3 y Worker sin cambio. Detalle completo y matriz de reversión: `docs/CONSOLIDACION_MOTOR_DESKTOP_20261210.md` de la rama.
- **Descargas:** `test_descarga_objetos_p0.py` 41/41 sobre el Motor consolidado (goteo, pausa, corte, truncado, progreso). En 25 archivos de regresión afectados, los resultados son idénticos a un worktree limpio de `f638430`: mismas 6 fallas y 2 errores preexistentes de entorno.
- **Credenciales recordadas con el Motor real** (`exigir_identidad=true` en dos empresas ficticias, aislamiento total): 13/13 con `scripts/validacion_consolidacion_20261210/validar_motor_desktop.js`. Abren sesión `usuarios_atlas.py` tanto la contraseña escrita como la recordada, y también otro ejecutable tras un reinicio. El cambio de contraseña y la revocación quedan rechazados. El rol `administrador` antiguo lo rechaza el Motor y no se recuerda. Desktop cierra la sesión Motor al salir. No queda ninguna contraseña en claro.
- **Separación de empresas:** sesiones Motor en carpetas distintas. Una sesión de MBT no vale en Norte ni al revés. El mismo usuario forma dos cuentas. Un cifrado trasplantado entre cuentas se rechaza y se borra.
- **ZIP:** descarga completa desde el servidor de Drive (API, sin `G:`). SHA-256 `3634BF48D56968B503DB5684704071AA8F3AFB5ED21DD8260B89359AFB56829F`, 8 872 959 bytes, `testzip` sin errores, asar `2A74D1FB…852E`, `consulta_python.py` `36B58BD4…0A75`, PRIVATE. Las pruebas usaron ese asar descargado.
- **Compatibilidad:** `bc804ce` = `ec50547` + PDF + acceso, sin cambios de contrato con el Motor. Funciona con el Motor integrado y con `f638430`.
- **Entrega a Codex (kit acumulativo CASA y OFICINA):**
  - Destino: Motor `5e5bef1` (o `6ab267e`) + asar `2A74D1FB`, que reemplaza a `EE0B2720`, `2E7E35FB` y `04AB6DD7`.
  - OFICINA hoy tiene Motor `230b6af` (sin `usuarios_atlas.py`) + asar `04AB6DD7` (sin pantalla de acceso). El registro publicado tiene `exigir_identidad=true`, con 1 usuario `administrador_empresa`. Con `2A74D1FB`, OFICINA pedirá acceso aunque no tenga `desktop_acceso.json`, y usará `carpetaProyectoPython` = `Proyecto-Atlas-Estable` con su `.venv`.
  - **Instalar el Motor antes que Desktop y abortar si el Motor no quedó en su lugar.** Desktop con acceso + Motor `230b6af` = `SIN_MOTOR`: nadie ingresa (verificado).
  - El kit debe aceptar como asar anterior `04AB6DD7` (OFICINA), `2E7E35FB` (CASA) o `EE0B2720`.
  - No tocar `%LOCALAPPDATA%\Atlas\acceso\`.
- **Reversión compatible con identidad activa** (verificada con `comprobar_reversion_identidad.js`):
  - Sólo Desktop: volver a `EE0B2720`/`2E7E35FB` conservando el Motor integrado.
  - Sólo Motor: volver a `f638430` conservando `2A74D1FB`.
  - Par de reversión con identidad para OFICINA: `f638430` + `2E7E35FB`.
  - **Nunca** dejar `230b6af` con un Desktop que tenga acceso.
  - La reversión total a `230b6af` + `04AB6DD7` funciona y coexiste con la custodia, pero apaga la identidad en OFICINA. Sólo como emergencia, y revirtiendo los dos juntos.
  - Después de cualquier reversión, exigir `--verificar` con 0 distintos y un PULL con FIN 0.
- No incluido porque no estaba en `f638430`: actualizador (`fix/p0-version-obligatoria-20261207`, `fix/p0-actualizador-accesos-20261207`), `db791c8` (cierre de diarios superados), `f9a840f` y las ramas `kit/*`.
- Sin cambios en el kit de Codex, las instalaciones operativas (asar `04AB6DD7` y Estable `230b6af` comprobados intactos), Cloud, Mobile, los datos reales, el protocolo mínimo ni el diario 9145. Reserva liberada.

## Reserva liberada — Instalación acumulativa OFICINA (2026-12-10; sustituida por la integral del 16/12)

- Claude Code (OFICINA). Alcance exclusivo: preparar y validar el kit acumulativo de OFICINA desde Motor `230b6af` + asar `04AB6DD7` hacia Motor `5e5bef1` + Desktop `bc804ce` (asar `2A74D1FB`), con el mecanismo del kit comercial; reversión con identidad hacia `f638430` + `2E7E35FB`; aplicarlo sólo en OFICINA tras superar las precondiciones.
- Prohibido: Cloud, Mobile, CASA, protocolo mínimo, diario 9145, altas/bajas/cambios de choferes, vehículos o cuentas reales. No toca las entradas de Codex.

## Reserva liberada — Codex OFICINA, búsqueda Desktop 95d47b7 (2026-12-15)

- Cierre exclusivo de la búsqueda de Codex en JAVO. Sin instalación ni publicación. Se conservan los dos worktrees y las huellas certificadas. Referencia local en C:/Atlas/kit-oficina-p0-integral-20261215/PUBLICACION_PENDIENTE_JAVO.md.
- Sin reserva pendiente de Codex para esta búsqueda. No altera las reservas de otros agentes.

## Reserva activa 16/12/2026 Codex OFICINA JAVO P0 integral
16/12/2026 Codex: reserva C:/Atlas/pruebas/oficina-integral-20261216 y kit-oficina-p0-integral-20261215, instalación y mantenimiento local JAVO. Sin CASA.

16/12/2026 Codex: reserva LIBERADA C:/Atlas/pruebas/oficina-integral-20261216 y kit-oficina-p0-integral-20261215. Cierre JAVO f15f7cd, instalación 2dfb400 + A9A0342E, mantenimiento local, retorno verificado. Preservar evidencias. Sin otras reservas afectadas.

## Reserva liberada — Claude Code OFICINA: comprobación posterior a la integral (16/12/2026)

- Sólo lectura, sin reinstalar ni repetir la intervención de Codex (f15f7cd, `origin/kit/oficina-p0-integral-20261215`). Estado `INSTALADA` 07:31:36; ASAR `A9A0342E…5922` y puente `36B58BD4…0A75` en la instalación; Estable en `2dfb400` sin cambios locales; acceso directo único `Atlas` → ejecutable instalado.
- El equipo estuvo suspendido de 07:41 a 09:35 (Kernel-Power 42/507); no hubo ciclos en ese intervalo. Primer ciclo al despertar: 09:42:24–09:42:59, FIN 0, sin errores. `--verificar`: v4040, 1.804 archivos, 0 distintos, único diario abierto 9145.
- Mantenimiento `C:\Atlas\mantenimiento-oficina-0b33c67`: OFICINA con `disco_archivo: null`, tarea a las 03:40 con `StartWhenAvailable`, sin rutas G: ni discos externos; aún sin primera ejecución programada.
- Se marcaron como liberadas las reservas de Claude Code del 10/12 que seguían como ACTIVA (credenciales recordadas, ya cerrada; instalación acumulativa, sustituida). Sin CASA, sin recompilar Desktop. Reserva liberada.

## Reserva LIBERADA — Claude Code OFICINA: P0 reprocesamiento de guías existentes con nuevas fotografías (16/12/2026)

- Rama Motor `feat/p0-reproceso-evidencia-fotografica-20261216` desde `2dfb400`; worktree `C:/Atlas/pruebas/p0-reproceso-evidencia-20261216/motor`. Independiente de la reserva de Codex `p0-compuerta-distribucion-20261216` (no se tocan sus archivos ni su worktree).
- Alcance: identidad documental frente a evidencia fotográfica en ingreso Desktop (`desktop_operacion.ingresar`, `procesamiento_masivo`) y Mobile (`mobile.py`), registro de relecturas/evidencia vigente, cierre B1 de contradicciones; pruebas sintéticas Desktop/Mobile cruzadas. Caso guía 493749.
- Prohibido: instalar, tocar OFICINA/CASA operativas, PULL, Cloud, Desktop instalado, datos reales (sólo lectura para el caso 493749).
- **Cierre (16/12/2026)**: commit Motor `ac70767` en `origin/feat/p0-reproceso-evidencia-fotografica-20261216` (verificado con `git ls-remote`), sobre `2dfb400`. Sólo Motor, sin migración. **No instalado**: queda para la compuerta de distribución de Codex.
  - Diseño, política por campo, trazabilidad, distribución y reversión: `docs/P0_REPROCESO_EVIDENCIA_FOTOGRAFICA_20261216.md` (en la rama).
  - Pruebas: 24 nuevas (`tests/test_reproceso_evidencia_fotografica_p0.py`) + relectura previa = 43/43. Regresión dirigida de 85 archivos: rama 26 fallos / 1544 aprobados = base `2dfb400` 26 / 1544, mismos fallos preexistentes.
  - Caso 493749: sólo existe la foto Mobile; la foto Desktop nunca se copió (Desktop la rechazó antes). En una copia aislada, el reingreso de la foto Mobile se reconoce como idéntica, sin OCR ni lote. Tras instalar, reingresar la foto Desktop real para validar la corrección.
  - Compatible con Desktop instalado `A9A0342E`: respuestas aditivas y motivos `*_EVIDENCIA_CONTRADICTORIA` con texto genérico. Reversión: `2dfb400`; antes, cerrar con B1 esos motivos si existen.
  - Worktree conservado para la distribución: `C:/Atlas/pruebas/p0-reproceso-evidencia-20261216/motor`. El worktree de base `.../base-2dfb400` sólo sirvió de comparación.

## Reserva ACTIVA — Claude Code OFICINA: auditoría integral de Atlas, sólo lectura (16/12/2026)

- Modo exclusivamente diagnóstico. Rama documental independiente `docs/auditoria-integral-20261216` desde `2dfb400`; worktree `C:/Atlas/pruebas/auditoria-integral-20261216/motor`. Sólo se publican documentos de auditoría.
- Alcance: inventario maestro de Motor, Desktop, Mobile, Cloud, PULL, OCR, B1, Revisión, viajes, informes, adicionales, catálogos, fichas, autenticación, multiempresa, sincronización, distribución y mantenimiento; diagnóstico de los 26 fallos preexistentes de la regresión y del contador ~670 revisiones al ingresar guías desde Desktop.
- Prohibido: corregir código, instalar, migrar, modificar datos operativos, PULL, Cloud, Desktop instalado, CASA; no se tocan worktrees ni archivos de Codex (`p0-compuerta-distribucion-20261216`, kits).

## Custodia — Claude Code OFICINA: WIP de Codex integración P0 publicación (16/12/2026)

- Codex agotó cupo a mitad de la integración (`C:/Atlas/pruebas/p0-integracion-publicacion-20261216/motor`, rama local `integracion/p0-compuerta-publicacion-20261216`, HEAD `8ce4723` sobre `2dfb400`). **La reserva de Codex sigue ACTIVA y no se alteró.**
- Respaldo remoto **NO VALIDADO / NO INSTALABLE**: `origin/wip/p0-integracion-publicacion-20261216-NO-VALIDADO-NO-INSTALABLE` → `af81619` (árbol) sobre `256cbe4` (índice) sobre `8ce4723`. Recuperación verificada desde clon limpio de GitHub.
- Recuperación exacta y huellas: `docs/CUSTODIA_WIP_P0_INTEGRACION_PUBLICACION_20261216.md`. Sin continuar ni corregir la integración; sin instalar ni publicar.

## Reserva LIBERADA — Claude Code OFICINA: auditoría integral de Atlas, sólo lectura (16/12/2026)

- Se cierra la reserva activa del mismo nombre. Documentación publicada en `origin/docs/auditoria-integral-20261216` → `ad9c075` (sobre `2dfb400`), carpeta `docs/auditoria_integral_20261216/`. Verificado con `ls-remote`.
- Contenido:
  - inventario maestro por componente y estado;
  - desarrollos publicados sin integrar (Motor 157 ramas, Desktop 36);
  - riesgos R1–R9 y prioridades;
  - diagnóstico de los 26 fallos de la regresión;
  - suite completa de `2dfb400`: 244 fallidas y 8882 aprobadas, de las cuales unas 141 son de entorno (identidad 77, ruta larga, pip);
  - contador de unas 670 lecturas de catálogo por ingreso, más custodia con 968 llamadas en 150 s;
  - lo no comprobado (N1–N13).
- Sin cambios de código, sin instalaciones, sin migraciones y sin datos operativos. No se tocó el trabajo de Codex ni su reserva.
- Restos en el equipo:
  - worktrees de sólo lectura en `C:/Atlas/pruebas/auditoria-integral-20261216/` (motor y base `2aa84d7`);
  - carpeta temporal `C:\bt_aud` (22 KB, borrable).
- «Diario de pendientes de Atlas»: no encontrado (ni en el repositorio, ni en Drive, ni en `G:`, ni en artifacts). El contraste queda pendiente de que Javier indique su ubicación.

## Reserva ACTIVA — Claude Code OFICINA: Diario de pendientes de Atlas, sólo documentación (16/12/2026)

- Se crea `docs/DIARIO_PENDIENTES_ATLAS.md` (registros P-001 a P-024) en la rama `docs/auditoria-integral-20261216`, contrastado con la auditoría `ad9c075`.
- Worktree: `C:/Atlas/pruebas/auditoria-integral-20261216/motor`.
- Sin correcciones de código, sin borrar ramas ni worktrees y sin tocar producción ni el trabajo de Codex.

## Reserva LIBERADA — Claude Code OFICINA: Diario de pendientes de Atlas (16/12/2026)

- Se cierra la reserva del mismo nombre. Publicado en `origin/docs/auditoria-integral-20261216` → `2b0785a`, verificado con `ls-remote`.
- `docs/DIARIO_PENDIENTES_ATLAS.md` contiene:
  - P-001 a P-024, con su estado por etapa, evidencia y prioridad propuesta;
  - V-001: alta de una cuenta Mobile desde Desktop el 16/12, sin confirmar todavía el primer inicio de sesión ni el primer envío del chofer;
  - corrección C-1: el Worker de producción ya tiene identidad administrativa (`/api/admin/sesion` responde 401), pero su versión y la aplicación de las migraciones 0013–0017 siguen sin trazar;
  - P-007 cerrado por confirmación de Javier.
- Adenda §9 en el inventario de la auditoría.
- Sin correcciones de código, sin borrar ramas ni worktrees y sin tocar producción. La única interacción con Cloud fueron 3 GET públicos sin credenciales.

## Reserva LIBERADA — Codex CASA, integración P0 del publicador (16/12/2026)

Se libera exclusivamente la reserva de `8ce4723` en
`C:/Atlas/pruebas/p0-integracion-publicacion-20261216`, mencionada en la
custodia de `742a1b7`. Recuperación exacta del índice y árbol verificada.
Integración en `origin/integracion/p0-compuerta-publicacion-20261216`,
commit `6085fd07e80cd0e4a526fc3d4e97196332997742` verificado con ls-remote,
sobre `2dfb400`, sin `ac70767`. Pasaron 108 pruebas y 5 subpruebas.
[Evidencia y límites](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/6085fd07e80cd0e4a526fc3d4e97196332997742/docs/DISTRIBUCION.md).
Sin instalación, publicación de producto ni cierre operativo. Se conserva
la rama WIP de custodia. La verificación operativa de Code sigue aparte.

16/12/2026 Codex CASA — Reserva ACTIVA solo docs/CERTIFICACION_OPERATIVA_P0_CASA_20261216.md en docs/certificacion-operativa-p0-casa-20261216, C:/Atlas/pruebas/cert-p0-casa-20261216, base 6085fd0. Diagnóstico de solo lectura, sin turno ni cambios operativos. Independiente de Code.

16/12/2026 Codex CASA — Reserva LIBERADA exclusivamente para el diagnóstico documental f1cf85a. Informe docs/CERTIFICACION_OPERATIVA_P0_CASA_20261216.md en origin/docs/certificacion-operativa-p0-casa-20261216, d095b109033d4cc7b2812c460e8a07c4e440129e verificado. Activación bloqueada por manifiesto certificado ausente en Drive y falta de garantía de exclusión de publicadores antiguos. Sin turno, publicación de producto ni cambios operativos. Reservas ajenas intactas.

16/12/2026 Codex CASA. Reserva activa P0 publicador certificado, rama feat/p0-promocion-motor-20261216 sobre 6085fd0 en C:/Atlas/pruebas/p0-promocion-motor-20261216/motor. Solo publicador, pruebas y documentación. Sin instalaciones ni producción.

16/12/2026 Codex CASA. Reserva a2fa0f2 LIBERADA exclusivamente para el publicador P0 en C:/Atlas/pruebas/p0-promocion-motor-20261216/motor. origin/feat/p0-promocion-motor-20261216 en 9ea97b34beed9520865b1a5631cfcf6856887607 verificado. Base 6085fd0. 144 pruebas y 5 subpruebas sintéticas aprobadas, incluidos Workers cb2c916 y 33f90c4 en local. Ver docs/PROMOCION_CERTIFICADA_P0.md en esa rama. Pendientes autoridad y activación. Sin cambios productivos ni instalación.
