# Actualización conjunta de Atlas · 18/12/2026

Corte de infraestructura e98d630 sobre 011d98e. No constituye una versión para instalar. [Auditoría pública](AUDITORIA.md) y [evidencia del laboratorio](EVIDENCIA.md).

## Vigencia después de la integración

El corte e98d630 es ancestro de ad3d28a. **No desplegar e98d630 aislado**. Las primeras cuatro pruebas del lanzador usaron -File y no detectaron el comportamiento de -Command en el acceso directo. Claude Code corrigió la lectura del código de salida en d77b92f. También añadió la comprobación de kits pendientes y el sello de instalación manual en 2bcbd3c. ad3d28a exige probar el acceso directo en la certificación de kits nuevos. Conservar los tres cambios. Ver [cierre del lanzador](../lanzador-20261219/README.md) y [Diario](../DIARIO_PENDIENTES_ATLAS.md).

El Diario de 12da63c registra instalación en CASA pendiente de validación de usuario, sin intervención en OFICINA ni promoción Cloud. Se verificó la genealogía remota, sin repetir la instalación ni las pruebas operacionales. P-035 permanece abierto. La ejecución directa del EXE elude el lanzador.

## Contrato de confianza

Cloud comunica el objetivo. El consumidor coteja la referencia de distribución con un manifiesto aprobado por una vía independiente. Acepta el catálogo de certificados existente o, para versiones nuevas, el blob exacto del manifiesto previamente autorizado en la referencia **local** refs/atlas/certificados/<sha256>. El hash se calcula sobre los bytes originales. Una versión del catálogo no puede ser sustituida por una referencia local. La validación remota completa y el alta del manifiesto preceden a esta operación. El actualizador no crea autorizaciones desde el descriptor.

Se comprueban versión, fecha, rama, commit, nivel, kit CASA y la presencia de OFICINA. Se exige el commit publicado, descendiente del instalado, y una base de retorno compatible con el Motor, ASAR y puente de origen. El paquete Cloud debe coincidir en tamaño y hash con el descriptor, ser reproducible y contener exactamente los dos archivos certificados. Se contrasta cada archivo con las huellas y tamaños del manifiesto antes del cambio. Con el mismo Motor solo se permite la reparación del puente manteniendo el ASAR certificado y respetando el sello del paquete si existe.

El anclaje local presupone un equipo administrado. No es una firma digital. Quien pueda sustituir código, referencias Git o registros locales forma parte del perímetro de confianza. Excluir refs/atlas de toda sincronización y publicación. No usar espejo para el repositorio instalado. La creación de anclajes debe pasar por un supervisor independiente con control de acceso y registro externo. En este corte únicamente se crearon anclajes de prueba en repositorios temporales. El alta automatizada y la protección administrativa de estos anclajes siguen pendientes. No se emitieron credenciales ni permisos reales.

## Retorno intencional

1. Determinar que el esquema y los datos posteriores admiten el retorno. Comprobar versión y copia de recuperación por equipo. Verificar que el Motor de destino incorpora el protocolo de recuperación y el lanzador protegido. Las versiones históricas sin el módulo de control no son destinos automáticos.
2. Certificar la pareja de destino y su descriptor exacto, comprobar ambas ramas y obtener aprobación independiente por equipo. El destino debe ser ancestro del actual. La promoción efectiva del descriptor se gestiona por separado.
3. La autorización JSON contiene equipo (nombre local exacto), aprobador, motivo, expira (ISO 8601 con zona), origen (SHA completo), rama_origen, paquete_origen (SHA-256 del ZIP reproducible instalado) y descriptor (SHA-256 del JSON canónico de destino). El supervisor debe verificarla y anclar sus bytes como blob en refs/atlas/retornos/<sha256>. El operador solicita el retorno con la opción --retorno-autorizado y esa huella. El arranque habitual no pasa esa opción.
4. Se crea una referencia de consumo de un solo uso bajo refs/atlas/consumidos y un registro retorno-<sha256>.json en el directorio de estado. Conservar el permiso, el resultado, el reflog y la evidencia de aprobación en custodia independiente. Ante una interrupción, conciliar antes de volver a autorizar. Un permiso consumido no se reutiliza. La versión retirada queda bloqueada y un nuevo avance requiere superar la revisión retirada.
5. La recuperación de una transacción incompleta restablece el último par previo verificado. No autoriza cambios de versión a petición de Cloud.

## Interrupciones e inicio

El actualizador bloquea el repositorio y el estado. Antes de reemplazar componentes vuelve a contrastar el origen y verifica la copia de recuperación. El diario se escribe por sustitución y conserva el registro anterior. Tras el reemplazo se comprueba el conjunto y se ejecuta la prueba de salud. Solo se da por terminada la operación al retirar el diario.

Si se corta el proceso, puede haber archivos de distinta versión en disco hasta el siguiente arranque. El lanzador oficial espera la recuperación antes de permitir abrir Desktop, incluso sin token o sin conexión. Si no se puede verificar el respaldo, el diario es ilegible o el árbol no concuerda, se bloquea la apertura y se conserva la evidencia. No borrar el diario ni forzar Git. Aislar la sede y conciliar con el responsable. Un corte durante Git, un disco dañado o una pérdida física de energía pueden exigir recuperación supervisada.

## Condiciones previas a la distribución unificada

- Incorporar este cambio junto con los demás commits certificados en una sola entrega. No instalar esta rama como paso intermedio. El consumidor anterior no adquiere las protecciones hasta recibir el código. Verificar durante la ventana el descriptor real y evitar cualquier primer arranque con un objetivo contradictorio.
- Probar el kit completo con el nuevo lanzador y una versión de retorno protegida. Verificar en cada equipo si el acceso directo, PULL, tareas y apertura directa de Electron pasan por la misma barrera. Coordinar todos los escritores y rutas alternativas antes de abrir operaciones. Este cambio protege el lanzador oficial, no intercepta ejecutables abiertos por otras vías.
- Certificar la rama de destino, la compatibilidad del publicador y la autoridad, el alta de certificados y el aprovisionamiento auditado de referencias privadas. Confirmar que el descriptor efectivo y el nivel son compatibles con la instalación y el retorno.
- En perfiles reales limpios verificar recuperación, reinicio y segundo arranque, permisos, estado local, espacio y salud real de Electron. Este ensayo no intervino las instalaciones. El caso operacional pendiente es responsabilidad exclusiva de Claude Code.
