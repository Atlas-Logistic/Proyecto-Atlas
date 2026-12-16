# Distribución P0 del 16 de diciembre de 2026

**Retorno de OFICINA verificado. El candidato sigue bloqueado por CASA.** [manifiesto.json](manifiesto.json) se conserva en Git para revisión. Tiene 4109 bytes y SHA-256 `49f6a97ead904af8badbfd6fbcf30b04296252af994522b65080cada2d937bd9`. No tiene ID de publicación ni habilita instalación o cierre.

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

Se invocó `atlas_core.distribucion.verificar` con la versión propuesta, la rama integracion/p0-ruta-20261215, el Motor 2dfb400 completo y nivel 1. Solo se adaptó en memoria el transporte de `descargar`. La referencia local del candidato entregó los bytes anteriores y cada solicitud de ZIP exigió el ID, la fecha, el nombre y el SHA-256 de la descarga remota. Este ensayo no acredita las credenciales del publicador. Se mantuvieron los controles Git, de contenido y de procedimientos. No se ejecutaron los instaladores.

La verificación pasó el destino y el retorno de CASA. Se detuvo en [respaldar.ps1, línea 16](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/39f284caa74bddc876db1f8db7e7fbd4144063fe/scripts/migracion_p0/ruta_20261215/respaldar.ps1#L16) por la ruta absoluta predeterminada `D:\Atlas-archivo\CASA\`. El LEEME de CASA requiere ese respaldo antes de aplicar. Se mantuvo la dependencia. Ambos kits incluyen además comun_oficina.ps1 y el manifiesto de oficina_acumulada que este carga.

Se contrastaron por separado los dos actualizar.ps1 con los cuatro pares de destino y retorno. Coincidieron los 16 valores de Motor, ZIP, ASAR y puente. Se consultaron las ramas de los kits 39f284c y f15f7cd y se recuperaron sus archivos desde GitHub.

## Referencias de entrega del retorno de OFICINA

En el [candidato anterior](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/c1bc4cb5ba79693bda924edae90b20c42ca602e5/docs/p0-20261216/README.md) las ramas de integración contenían los commits históricos, pero sus puntas eran distintas. Se crearon dos ramas permanentes de entrega. Deben conservarse en estos commits. Solo cambiaron `rama_motor` y `rama_desktop` de `equipos.OFICINA.retorno`.

| Repositorio | Rama de entrega | SHA remoto verificado |
|---|---|---|
| Proyecto-Atlas | [entrega/p0-20261216/retorno-oficina-motor-5e5bef1](https://github.com/Atlas-Logistic/Proyecto-Atlas/tree/entrega/p0-20261216/retorno-oficina-motor-5e5bef1) | `5e5bef1f659bbf931422c3aff906a0d27568a2db` |
| Atlas-Viajes-Desktop | [entrega/p0-20261216/retorno-oficina-desktop-bc804ce](https://github.com/Atlas-Logistic/Atlas-Viajes-Desktop/tree/entrega/p0-20261216/retorno-oficina-desktop-bc804ce) | `bc804ce1653f2cef27f4ac6b4eb3b5dc1a3bd49c` |

Se recuperó cada commit por SHA desde GitHub antes de crear las ramas. Después, git ls-remote y git fetch por nombre seguidos de rev-parse sobre FETCH_HEAD devolvieron los SHA completos de la tabla.

Se validó OFICINA por separado porque la verificación conjunta se detiene antes en CASA. Pasaron `paquete` con `codigo` sin modificaciones y `procedimientos` con el kit remoto f15f7cd. Se reutilizaron las descargas reales de Drive tras comprobar sus huellas. La reconstrucción del retorno produjo 8872919 bytes con SHA-256 `bacab9dc19593e8cf313875b3ddccd4f6b52bc2842c00d4cf9a2974d62f2dc82`. La huella del ZIP certificado original se conserva en el manifiesto.

## Condición pendiente

La nueva ejecución de `verificar` confirmó el bloqueo independiente de CASA en respaldar.ps1. Las 31 pruebas de tests/test_distribucion.py pasaron en aislamiento. No se cambiaron kits ni archivos de Drive. Sin integración, instalación ni operaciones de Cloud.
