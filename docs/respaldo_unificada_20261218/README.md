# Respaldo y recuperación de la integración preliminar · 18/12/2026

Corte de laboratorio [149fa37](https://github.com/Atlas-Logistic/Proyecto-Atlas/commit/149fa37f0a0445daf429c3ad216ddfebe6d28c82), [controles 8846067](../UNIFICADA_20261218.md) y Diario acumulado desde 18a4b19. No instalar desde esta rama. Claude Code conserva en exclusiva el desarrollo y certificación de la corrección operacional pendiente. No se repitieron sus pruebas.

## Recuperación en otro computador

Usar un directorio nuevo, Git, Python 3.12 y una sesión Git ya autorizada para Desktop. Motor es público. Los registros originales y ZIP se conservan por separado en [Desktop db38a62](https://github.com/Atlas-Logistic/Atlas-Viajes-Desktop/tree/db38a629afdfa9967c1ef129dc819f6de07f5650). No se necesitan Drive, PULL, dependencias de Atlas ni archivos del computador de origen para esta comprobación.

~~~powershell
git clone --single-branch --no-tags -b integracion/preliminar-unificada-20261218 https://github.com/Atlas-Logistic/Proyecto-Atlas.git motor
git clone --single-branch --no-tags --depth 1 -b respaldo/unificada-20261218 https://github.com/Atlas-Logistic/Atlas-Viajes-Desktop.git archivo
git -C archivo rev-parse HEAD
python motor/scripts/verificar_respaldo_20261218.py archivo
python motor/scripts/unificada_20261218.py archivo/retornos copias-verificadas
~~~

Detenerse ante errores o si el SHA de archivo difiere del enlace. No mezclar sedes. El comprobador contrasta los TXT con el commit fijado, los certificados con el corte, ambos ZIP con F1 y cada archivo Motor con el árbol de 2dfb400. Deben salir 565 pruebas y 1123 blobs en cada sede. El último comando crea un directorio nuevo y rechaza sobrescrituras. No ejecuta el kit.

| Registro UTF-16LE | Aprobadas | SHA-256 |
|---|---:|---|
| regresion.txt | 365 y 5 subpruebas aparte | ddba5e95be2164709dbe85e9666ee3b3e23dddfc57034141eb7a312c13542f58 |
| asociaciones.txt | 156 | f06d8d8574304c7e45432b65da66fee785a96a57a5efd87a8861238ffd7becd6 |
| contrato.txt | 12 | 34b50ae1fd45a058b97497fa7a9e6fee0dc3313f6fae1bf67903aa891c218c47 |
| desktop.txt | 32 | faccc4ccd3551fdbcace52f1f0997872fe06c51d9b86af51c021c736d383ac46 |

Los TXT de pytest son resúmenes originales, sin un listado individual de casos. Los ZIP de código y recursos vuelven a la base prevista con Motor 2dfb400 y Desktop 95d47b7. No recuperan datos ni sustituyen el futuro kit de reversión.

## Compatibilidad de arranque

[51 pruebas adicionales](resultado_sintetico.txt) ejecutadas en laboratorio. Se pueden repetir desde Motor con Python y las dependencias de pruebas existentes mediante «python -m pytest -q docs/respaldo_unificada_20261218/ensayo_descriptor.py docs/respaldo_unificada_20261218/ensayo_roles.py». Diez casos con dos perfiles temporales, repositorios Git sintéticos, cliente de prueba y salud simulada. Un resultado positivo también puede confirmar un riesgo.

| Descriptor simulado tras actualizar | Resultado del actualizador |
|---|---|
| Ausente | SIN_VERSION_PUBLICADA, conserva el par |
| Sin red | SIN_VERIFICAR, conserva el par sin acreditar compatibilidad |
| Igual | AL_DIA |
| Anterior con ambos componentes | ACTUALIZADA, retrocede ambos |
| Anterior de Motor solo | ACTUALIZADA, combina Motor anterior con Desktop nuevo |

La comprobación de publicación acepta ancestros de la rama. El nivel de custodia por sí solo no evita el retroceso. Antes de cada intervención y del retorno, comprobar con lectura autorizada el manifiesto vigente, huella del descriptor y referencia al certificado, Motor, paquete Desktop, nivel y versión. Si falta evidencia, hay deriva o el descriptor contradice el destino, detenerse. Si se confirma ausencia, ensayar también la primera publicación posterior. No retirar el descriptor ni desconectar la red como solución.

## Protocolo por sede

1. Preparar en CASA y OFICINA por separado una copia verificada fuera de la instalación. Registrar equipo, HEAD limpio, ASAR, puente, estado del diario de actualización y versión. Preservar cambios locales antes de intervenir. Si la base difiere, rehacer y certificar su retorno.
2. Probar primero en dos perfiles desechables sin caché. Ensayar un salto directo, rechazo de componentes cruzados y de ZIP truncado, interrupción antes y después del reemplazo, recuperación tras reinicio, segundo arranque y retorno. Verificar el descriptor en ambos sentidos. Confirmar que ningún proceso de la versión vieja escribe durante la transición.
3. Solo con autorización posterior y kit certificado, coordinar una única ventana, CASA primero, OFICINA después. Si falla CASA, no avanzar a OFICINA. Mantener suspendidas las escrituras hasta verificar ambos pares, primer y segundo arranque y compatibilidad del turno.
4. Ante fallo preservar diario y evidencia. Si hay operación interrumpida, conciliar antes de reintentar. Revertir con el kit de la sede solo si el descriptor, el esquema de datos y el historial son compatibles. Si no lo son, detener y escalar. No restaurar datos encima de nuevas operaciones.

## Separación e infraestructura

Las otras 41 pruebas ejercitan una propuesta de cinco identidades separadas, rechazo de identidades compartidas y de funciones cruzadas. Son etiquetas del modelo local. Falta comprobar permisos efectivos, grupos, credenciales y procesos reales.

- Lector independiente con acceso de lectura a la carpeta, federación del supervisor y token temporal de 15 minutos en memoria. Ensayar caducidad y nueva emisión sin usar credenciales personales. Depositante con acceso de depósito y sin firma.
- Publicador autorizado para solicitar promoción, PULL limitado a sincronización y autoridad externa con firma de un solo uso. No transmitir credenciales de un proceso a otro. El publicador 9ea97b3 reconoce únicamente P0-20261216-A9A0342E. Revisar y probar el nuevo anclaje antes de utilizar el canal autónomo. No modificar el certificado anterior.
- El 18/12 el GET público de version.json devolvió PWA 0.17.23 fuente 8f10a61. Wrangler sin sesión y navegador administrativo inaccesible. Sigue pendiente comprobar versión efectiva del Worker, tráfico, módulos compilados, enlaces y garantía de protección del descriptor frente a publicación general. Comparar con 827ff71 y retorno protegido fab6c42. Validar escrituras negativas únicamente en laboratorio. Sin acceso administrativo no se acredita el despliegue actual.
- La vía supervisada puede prepararse mientras se resuelve IAM. Requiere igualmente conformidad del descriptor real y certificación del par definitivo. No se ha activado ningún canal.
