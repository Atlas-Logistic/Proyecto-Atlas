# Distribución P0 del 16 de diciembre de 2026

**Candidato bloqueado.** [manifiesto.json](manifiesto.json) se conserva en Git para revisión. Tiene 4095 bytes y SHA-256 `da1bded9c628175466f1810a1cb9c1c5773988841df3ae277352786c2a52e245`. No tiene ID de publicación ni habilita instalación o cierre.

## Origen y alcance

Se usaron los cuatro ID del [informe de recuperación](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/35aca37f78c37afd7b5f27de0fe9b981e79a6deb/docs/RECUPERACION_DRIVE_20261216.md). Se recorrieron los padres hasta Mi unidad y se descargaron los originales con el conector de Drive, fuera del repositorio. Los tamaños y SHA-256 coinciden con el informe. El histórico de 1039 bytes (`03578f4849fe9008d3281317a3d0f3b02aac90c43e1d3cdc6bb3fba6cffa4dfe`) también coincide byte por byte con el del kit de OFICINA.

Se propone el identificador de entrega `P0-20261216-A9A0342E`. La fecha de la ficha sigue siendo 2026-12-15 porque identifica la carpeta del destino. Se conservaron las fichas de ZIP y contenido del histórico. La nota operativa antigua se reemplazó por fichas independientes. La versión 1.4.4 se leyó del package.json de cada ASAR. Los SHA completos de Desktop se resolvieron en GitHub desde los prefijos de los paquetes.

| Paquete de Drive | Motor | Desktop | Resultado de la lectura |
|---|---|---|---|
| 15/12 · destino común | 2dfb400 | 95d47b7 | ZIP y dos miembros conformes, incluido el formato Windows con directorio vacío |
| 11/12 · retorno CASA | 2aa84d7 | 08f5c92 | ZIP y dos miembros conformes |
| 10/12 · retorno OFICINA | 5e5bef1 | bc804ce | ZIP y dos miembros conformes en diagnóstico independiente |

Los tres motores declaran `NIVEL_CUSTODIA = 1` en atlas_core/actualizacion_atlas.py. Se fijó el mínimo en 1. Debe respetarse cualquier mínimo vigente superior. Los kits exigen identidad y escritor del equipo, fin del PULL, custodia sin diferencias y la excepción permanente exacta del diario 9145. No se comprobó el estado operativo ni el nivel publicado en Cloud.

## Validación con la compuerta a496cc9

Se invocó `atlas_core.distribucion.verificar` con la versión propuesta, la rama integracion/p0-ruta-20261215, el Motor 2dfb400 completo y nivel 1. Solo se adaptó en memoria el transporte de `descargar`. La referencia local del candidato entregó los bytes anteriores y cada solicitud de ZIP exigió el ID, la fecha, el nombre y el SHA-256 de la descarga remota. Este ensayo no acredita las credenciales del publicador. Se mantuvieron los controles Git, de contenido y de procedimientos. No se ejecutaron los instaladores.

La verificación pasó el destino y el retorno de CASA. Se detuvo en [respaldar.ps1, línea 16](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/39f284caa74bddc876db1f8db7e7fbd4144063fe/scripts/migracion_p0/ruta_20261215/respaldar.ps1#L16) por la ruta absoluta predeterminada `D:\Atlas-archivo\CASA\`. El LEEME de CASA requiere ese respaldo antes de aplicar. Se mantuvo la dependencia. Ambos kits incluyen además comun_oficina.ps1 y el manifiesto de oficina_acumulada que este carga.

Se contrastaron por separado los dos actualizar.ps1 con los cuatro pares de destino y retorno. Coincidieron los 16 valores de Motor, ZIP, ASAR y puente. Se consultaron las ramas de los kits 39f284c y f15f7cd y se recuperaron sus archivos desde GitHub.

## Retorno de OFICINA

La prueba aislada de `procedimientos` de OFICINA pasó. En cambio, `codigo` rechazó ambas referencias por SHA remoto distinto. Ninguna rama enumerada con git ls-remote --heads apunta exactamente a los dos commits de retorno respectivos.

| Repositorio | Rama que contiene el retorno | Punta remota observada | Commit exigido |
|---|---|---|---|
| Proyecto-Atlas | integracion/consolidacion-motor-desktop-20261210 | 6ab267e68f0d70084632bc6b2ac4e5b179c8b31d | 5e5bef1f659bbf931422c3aff906a0d27568a2db |
| Atlas-Viajes-Desktop | integracion/consolidada-rutas-20261211 | 08f5c92d82df6fcc597128a8f586913efb9d2630 | bc804ce1653f2cef27f4ac6b4eb3b5dc1a3bd49c |

La rama Motor es la del kit. Para Desktop se seleccionó la rama verificada de 08f5c92 que también contiene bc804ce. Se comprobó la ascendencia en repositorios vacíos con fetch y merge-base --is-ancestor. Solo para diagnosticar el contenido de OFICINA se llamó a `paquete` usando esa prueba de ascendencia en lugar de la igualdad de punta. La lectura, los límites, las huellas y la reconstrucción pasaron. Esa prueba no acredita la igualdad que exige la compuerta. No se modificaron sus fuentes.

## Condiciones pendientes

Para aprobar se necesita resolver la ruta absoluta en el procedimiento certificado de CASA y disponer de referencias fijas para los dos SHA de OFICINA. Después habrá que repetir la verificación íntegra. Las 31 pruebas de tests/test_distribucion.py pasaron en aislamiento. No se crearon ramas de entrega, no se publicaron archivos en Drive y no se ejecutaron operaciones de Cloud, integración, instalación ni reversión.
