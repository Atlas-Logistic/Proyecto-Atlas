# Distribución P0 del 16 de diciembre de 2026

**Validación integral del candidato aprobada en aislamiento.** [manifiesto.json](manifiesto.json) se conserva en Git para revisión. Tiene 4126 bytes y SHA-256 `eec8915371570d12a750fae54f5f3b6cf8eb82e863c6c7e452084a386c63f281`. No tiene ID de publicación ni habilita instalación o cierre.

## Origen y alcance

Se usaron los cuatro ID del [informe de recuperación](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/35aca37f78c37afd7b5f27de0fe9b981e79a6deb/docs/RECUPERACION_DRIVE_20261216.md). Se recorrieron los padres hasta Mi unidad y se descargaron los originales con el conector de Drive, fuera del repositorio. Los tamaños y SHA-256 coinciden con el informe. El histórico de 1039 bytes (`03578f4849fe9008d3281317a3d0f3b02aac90c43e1d3cdc6bb3fba6cffa4dfe`) también coincide byte por byte con el del kit de OFICINA.

Se propone el identificador de entrega `P0-20261216-A9A0342E`. La fecha de la ficha sigue siendo 2026-12-15 porque identifica la carpeta del destino. Se conservaron las fichas de ZIP y contenido del histórico. La nota operativa antigua se reemplazó por fichas independientes. La versión 1.4.4 se leyó del package.json de cada ASAR. Los SHA completos de Desktop se resolvieron en GitHub desde los prefijos de los paquetes.

| Paquete de Drive | Motor | Desktop | Resultado de la lectura |
|---|---|---|---|
| 15/12 · destino común | 2dfb400 | 95d47b7 | ZIP y dos miembros conformes, incluido el formato Windows con directorio vacío |
| 11/12 · retorno CASA | 2aa84d7 | 08f5c92 | ZIP y dos miembros conformes |
| 10/12 · retorno OFICINA | 5e5bef1 | bc804ce | SHA remotos exactos, ZIP y dos miembros conformes |

Los tres motores declaran `NIVEL_CUSTODIA = 1` en atlas_core/actualizacion_atlas.py. Se fijó el mínimo en 1. Debe respetarse cualquier mínimo vigente superior. Los kits exigen identidad y escritor del equipo, fin del PULL, custodia sin diferencias y la excepción permanente exacta del diario 9145. No se comprobó el estado operativo ni el nivel publicado en Cloud.

## Validación con la compuerta a496cc9

Se ejecutó `atlas_core.distribucion.verificar` con P0-20261216-A9A0342E, integracion/p0-ruta-20261215, Motor 2dfb400 y nivel 1. Se adaptó en memoria únicamente el transporte de `descargar` para suministrar el candidato local y las descargas originales de Drive ya recuperadas, cotejando ID, fecha, nombre y SHA-256. La compuerta consultó GitHub y recuperó ambos kits en repositorios temporales. Se mantuvieron todas las validaciones de referencias, paquetes y procedimientos.

La ejecución terminó sin bloqueos. El paquete reconstruido de destino tiene 8890670 bytes y SHA-256 `4b0a00fc7e946a5059d96d8998ee9bf35a714903ce776918140f36fef21c221e`. Esta huella corresponde a la reconstrucción interna. Se conservan las huellas certificadas de los tres ZIP originales. Además se cotejaron los 16 valores de Motor, ZIP, ASAR y puente de destino y retorno en los dos actualizar.ps1.

## Respaldo obligatorio de CASA

La rama `entrega/p0-20261216/kit-casa-respaldo` apunta a [d768dcb8747c4965f1138b17b7b2daa6b0594416](https://github.com/Atlas-Logistic/Proyecto-Atlas/commit/d768dcb8747c4965f1138b17b7b2daa6b0594416), hijo directo de `39f284caa74bddc876db1f8db7e7fbd4144063fe`. Se verificaron ambas puntas remotas. El [kit histórico](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/39f284caa74bddc876db1f8db7e7fbd4144063fe/scripts/migracion_p0/ruta_20261215/respaldar.ps1#L16) tenía un destino fijo y dependía de un paso manual. El candidato solo cambia `commit_kit_casa`, `equipos.CASA.rama` y `equipos.CASA.commit`. Conserva respaldar.ps1 entre las dependencias.

Al aplicar, se exige una carpeta privada existente para los reportes mediante `-RaizRespaldoReportes`. Debe estar en un disco local o extraíble, fuera de los orígenes y sin enlaces. La actualización ejecuta respaldar.ps1 después de esperar el fin de actividad y antes de mover Motor o Desktop. Se verifica el comprobante por SHA-256 y se guarda su ubicación en el estado. Si el respaldo falla dentro de esa fase, el flujo registra ABORTADA_SIN_CAMBIOS y solicita la reanudación de las tareas previamente activas. El [LEEME del kit](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/d768dcb8747c4965f1138b17b7b2daa6b0594416/scripts/migracion_p0/ruta_20261215/LEEME.md) detalla la recuperación y la verificación de archivos.

### Ensayo aislado

Se ejecutó actualizar.ps1 en Windows PowerShell con raíces temporales marcadas SOLO_DATOS_SINTETICOS, un clon con origen local, los dos ZIP certificados de CASA, identidad y datos ficticios, `-SinTareas` y `-SinCloud`. Se inicializó el Desktop de prueba desde el ZIP de retorno. No se usaron los recursos instalados. Se comprobó la sintaxis de los tres scripts y se ampliaron los casos de validar.ps1. No se ejecutó ese arnés completo porque utiliza la instalación local y registra tareas programadas.

| Caso | Resultado observado |
|---|---|
| Sin carpeta, ruta relativa, inexistente o dentro de reportes | Aplicación bloqueada antes de cambiar la pareja original |
| Reporte llamado MANIFIESTO_SHA256.txt | Colisión rechazada y estado ABORTADA_SIN_CAMBIOS |
| Carpeta válida con espacios y reporte anidado con corchetes | SHA-256 del comprobante, catálogo, operación, reporte y ambos inventarios comprobados |
| ASAR de recuperación temporalmente ausente en la copia de ensayo | Reversión bloqueada |
| Revertir después de modificar datos sintéticos | Motor 2aa84d7, ASAR C4E48B9B y puente 36B58BD4 recuperados, cambio posterior intacto |
| Falla inducida tras reemplazar el ASAR de prueba | Recuperación automática de la misma pareja y estado RECUPERADA |

Pasaron las 31 pruebas de tests/test_distribucion.py. No se ensayó la gestión real de tareas, PULL ni custodia en producción.

## Referencias de entrega del retorno de OFICINA

En el [candidato anterior](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/c1bc4cb5ba79693bda924edae90b20c42ca602e5/docs/p0-20261216/README.md) las ramas de integración contenían los commits históricos, pero sus puntas eran distintas. Se crearon dos ramas permanentes de entrega. Deben conservarse en estos commits. Solo cambiaron `rama_motor` y `rama_desktop` de `equipos.OFICINA.retorno`.

| Repositorio | Rama de entrega | SHA remoto verificado |
|---|---|---|
| Proyecto-Atlas | [entrega/p0-20261216/retorno-oficina-motor-5e5bef1](https://github.com/Atlas-Logistic/Proyecto-Atlas/tree/entrega/p0-20261216/retorno-oficina-motor-5e5bef1) | `5e5bef1f659bbf931422c3aff906a0d27568a2db` |
| Atlas-Viajes-Desktop | [entrega/p0-20261216/retorno-oficina-desktop-bc804ce](https://github.com/Atlas-Logistic/Atlas-Viajes-Desktop/tree/entrega/p0-20261216/retorno-oficina-desktop-bc804ce) | `bc804ce1653f2cef27f4ac6b4eb3b5dc1a3bd49c` |

Se recuperó cada commit por SHA desde GitHub antes de crear las ramas. Después, git ls-remote y git fetch por nombre seguidos de rev-parse sobre FETCH_HEAD devolvieron los SHA completos de la tabla.

Antes de corregir CASA se validó OFICINA por separado. Pasaron `paquete` con `codigo` sin modificaciones y `procedimientos` con el kit remoto f15f7cd. Se reutilizaron las descargas reales de Drive tras comprobar sus huellas. La reconstrucción del retorno produjo 8872919 bytes con SHA-256 `bacab9dc19593e8cf313875b3ddccd4f6b52bc2842c00d4cf9a2974d62f2dc82`. La huella del ZIP certificado original se conserva en el manifiesto.

## Alcance del resultado

El candidato pasó la verificación previa a publicación. Quedan fuera del ensayo las credenciales del publicador, la distribución efectiva, el descriptor de Cloud y el cierre productivo. No hubo integración, instalación en equipos, publicación en Drive ni cambios en Cloud.
