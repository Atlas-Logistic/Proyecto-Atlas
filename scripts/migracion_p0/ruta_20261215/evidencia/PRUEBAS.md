# Validación de rutas en CASA

181 pruebas de Motor y 278 de Desktop pasaron sin omisiones. Se ejecutaron las de Desktop con el Motor candidato en una copia del árbol publicado. La prueba anterior de B1 necesitaba simular el indicador de progreso al confirmar. Las pruebas nuevas verifican la selección individual y conjunta, cancelación de dobles clics, historia, confirmaciones, actualización del motivo y segundo intento.

Se copiaron con fechas y sin reescribir las huellas el estado operacional actual, los catálogos, las cachés de ruta y geocodificación y el reporte vigente. Se usó LOCALAPPDATA separado y un escritor de prueba sin publicación real. No se modificaron guías para provocar un resultado favorable. La primera copia contenía 807 viajes y la segunda 810. Los siete intentos en cada copia conservaron las trece tarjetas. No hubo diferencias de kilometraje entre los informes de entrada y salida. Las demás guías quedaron fuera del cálculo. La ruta válida y el cierre se probaron con proveedor simulado y dos guías de destino inequívoco.

| Guías | Resultado en la segunda copia |
| --- | --- |
| 473425, 485208, 485242, 493364, 493365 | Dos ubicaciones a 535 m. Tres tablas de destinos duplicados, sin selección ni fusión |
| 484649 | Requiere planta de origen |
| 464699, 472541, 485038, 488503 | Dirección no encontrada por el proveedor |
| 464746 | Ubicación demasiado genérica |
| 464653 | Tres ubicaciones dispersas |
| 473638 | La comuna encontrada contradice la confirmada |

En la segunda copia, el SHA-256 de entrada del dataset fue 5eb63f3e5ce95fa69f62b007faf216820e55f666556763bb6ced753a1cda29d1. El registro de decisiones conservó 6ba23bf925a5f8e5bd6c90a15396f55a6e021051dc677c60521779c8c3adcad1 y los destinos maestros 48917777d1b58d9585a9344361472665c54d452cb87e0e3ad6522379ebae77c3. Durante esa prueba hubo un ingreso independiente en CASA. Se volvió a comparar con la copia posterior de 811 viajes y 17 tarjetas. Las 13 tarjetas de ruta eran idénticas y las fechas y huellas de la nueva copia coincidían con CASA.

El paquete conserva el inventario y la modalidad de empaquetado de las 3780 entradas del ASAR anterior. Solo cambian src/atlas_viajes.html y src/decisiones_pendientes_ui.js. Electron 31.7.7 ejecutó el componente de Revisión y la lógica B1 extraídos del ASAR candidato con el CLI real sobre una copia aislada. Se validaron dos consultas ambiguas, una planta desconocida y una propuesta confirmable sin aplicarla.
