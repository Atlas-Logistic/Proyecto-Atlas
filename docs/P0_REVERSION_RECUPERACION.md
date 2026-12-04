# P0: reversion segura de recuperaciones

Base operativa bf8012c490d2dafe0c54e251935b7bf6c2529a72. Diagnostico y
reproducciones: fa4ea268ecbd9440c694e895cbb51330b612149b. Alcance: dos
defectos de la reversion; no modifica identidad, formato de diarios, Worker,
politica de compresion ni tratamiento de IncompleteRead como transitorio.

Al comenzar un relevo se conservan las referencias a todos los contenidos
esperados y diarios que deben cerrarse. Si falla una escritura, la reversion
verifica SHA-256 de cada respaldo descargado antes de sustituir la ruta. Si
la reversion falla, el turno queda bloqueado para nuevas escrituras y para
confirmacion; no se borran las referencias de recuperacion. El diario remoto
y el pendiente local conservan el lote y el diario original. En el siguiente
turno del mismo equipo la alineacion existente excluye las rutas de una
recuperacion que no esta completa, restaura o pone en cuarentena lo necesario,
y conserva el diario original para reintentarlo. Si una version posterior
cambio una ruta, la recuperacion se bloquea con VERSION_POSTERIOR.

La confirmacion exige que todas las rutas de la recuperacion coincidan con sus
huellas, y la recuperacion y confirmacion se serializan con un cerrojo
reentrante para que otro hilo no pueda confirmar durante una reversion. El
contenido del dataset anterior consultado para comprobar perdidas tambien se
verifica antes de interpretarlo. El mecanismo no introduce un nuevo formato de
diario ni cambia el contrato del Worker.

## Validacion

- Las dos variantes convertidas del diagnostico (IncompleteRead y cuerpo
  corto sin longitud) fallan en bf8012c sin la correccion y pasan corregidas.
  Prueban que el cierre no confirma cambios parciales, que el cuerpo corto no
  sustituye el respaldo, y que pendiente local y diario remoto conservan
  referencias del lote. El siguiente turno recupera el conjunto completo.
- Otras regresiones prueban una version posterior legitima de otro escritor,
  confirmacion intentada entre los dos archivos, cierre concurrente durante una
  reversion fallida, y recuperacion posterior por un tercer equipo tras cierre o caida simulada.
- Motor bf8012c con correccion: bateria focal 69/69 (custodia, diario,
  confirmacion por bloques, reintentos 503 y atomicidad de lotes); se agrego
  una prueba posterior del tercer equipo y el archivo focal completo paso 7/7.
- Compatibilidad: en un worktree de bf8012c con d910d97 aplicado y esta misma
  correccion, bateria focal 72/72; luego el archivo focal ampliado paso 7/7.
- Las pruebas de los cortes usan CloudFalsa y datos sinteticos. La comprobacion
  adicional con Worker 2dbec1e local y el arnes existente aprobo 23/23 en
  relevo entre equipos y VERSION_POSTERIOR; no inyecta el fallo combinado en
  un Worker Cloudflare remoto. Evidencia: C:/Atlas/pruebas/
  p0-reversion-recuperacion-20261204/ensayo-worker-final/validacion.json.

No se repitieron el diagnostico de IncompleteRead ni las mediciones de
rendimiento. No se instalaron ni desplegaron cambios, ni se intervino el diario
9145, protocolo 3, identidad MBT o archivos reservados por Code.
