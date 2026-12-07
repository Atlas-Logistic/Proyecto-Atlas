# Preparación del actualizador propio

El lanzador `scripts/iniciar_atlas.ps1` consulta el descriptor mediante `actualizar_atlas.py`, y abre Desktop después de intentar actualizar. La publicación y el protocolo existente no se activan con esta preparación.

`accesos.ps1` inventaría recursivamente los accesos `.lnk` cuyo destino es exactamente el ejecutable indicado, con cualquier nombre, en Escritorio y Programas del usuario y comunes. Por defecto solo informa. En una futura activación, ejecutar con `-Motor`, `-Desktop`, `-Respaldo` (carpeta nueva) y `-Aplicar` redirige todos los encontrados al lanzador, guardando copias y huellas. Si un acceso tiene argumentos, se detiene antes de cambiar cualquiera. La restauración se prepara con `revertir_accesos.ps1 -Respaldo ...`; `-Aplicar` restaura solo si todos los respaldos y accesos convertidos conservan sus huellas.

Revisar el inventario en cada equipo y sus permisos antes de activar. Los accesos anclados, accesos fuera de las carpetas exploradas, otros ejecutables y arranques directos no se interceptan: deben identificarse y resolverse por separado. Se pueden proporcionar carpetas adicionales con `-Carpetas`. No se modificaron accesos de CASA ni OFICINA.

La prueba `tests/test_preparar_actualizador_accesos.py` usa accesos Windows reales temporales; `tests/test_actualizacion_atlas.py` usa repositorios Git locales, paquetes y custodia simulada para detección, respaldo, actualización y reversión. No demuestra publicación ni despliegue de una versión operativa.

`-Desktop` identifica el ejecutable can?nico que abrir? el lanzador; `-DesktopAlternativos` permite incluir rutas adicionales identificadas en el inventario del equipo. La selecci?n compara rutas de destino, nunca nombres de accesos: no descubre autom?ticamente copias desconocidas ni intercepta ejecuci?n directa. Revisar tambi?n accesos anclados y ubicaciones omitidas. El lanzador existente intenta actualizar y, si no puede, abre la instalaci?n disponible: esta preparaci?n no garantiza que una versi?n vigente est? disponible sin conexi?n o tras un fallo. No ejecutar `-Aplicar` en equipos reales hasta completar la instalaci?n y validaci?n autorizadas.
