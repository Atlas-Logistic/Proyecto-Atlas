# Evidencia de infraestructura · 18/12/2026

## Alcance del dictamen

Corte probado e98d630e4f1333261d47ec43d0ed15380c33f75e. Regresión focal sobre Windows, Python 3.12.10 y pytest 9.1.1. Repositorios temporales y recursos sintéticos, sin servicio de actualización real. Las validaciones de salud de las transiciones usan sustitutos. El resultado cubre el código de infraestructura, sin certificar instalaciones ni la corrección operacional.

| Ejecución | Resultado |
|---|---|
| Base 011d98e, ocho archivos de regresión | 172 aprobadas y 5 subpruebas |
| Regresión ampliada, incluidos los 51 casos previos con expectativas corregidas | 268 aprobadas y 5 subpruebas |
| Lanzador PowerShell en modo SoloActualizar con procesos de prueba | 4 aprobadas |
| Repetición de seis cortes abruptos con aislamiento de hijos P-023 | 6 aprobadas, ya incluidas en las 268 |

Total del corte de infraestructura, 272 pruebas distintas y 5 subpruebas. No se suman la base ni las repeticiones. Sin fallos en los lotes finales. [Desglose por prueba](regresion.tsv) sin parámetros ni rutas personales. [Huellas de los resúmenes originales](salidas.sha256). Las salidas completas locales contienen metadatos del entorno y no se incluyen en la rama pública.

## Qué se comprobó

- Perfiles equivalentes a CASA y OFICINA. Avance legítimo y reinicio, descriptor anterior completo o sin Desktop, referencia de certificado, rama, nivel, tamaño o paquete inconsistentes, cambio durante preparación, origen no aprobado, falta de descriptor, objeto alterado y desconexión.
- Interrupciones simuladas tras respaldo, cambio de Motor, ASAR, retirada temporal del puente, sustitución de Desktop y registro. Recuperación antes de consultar Cloud, sin token, con nuevo intento y siguiente inicio. Bloqueo frente a respaldo alterado o diario ilegible.
- Terminación abrupta del intérprete con código 9 en tres puntos por sede. El proceso siguiente comprobó la restauración sin Cloud. La ejecución amplia protegió el proceso pytest con P-023. Se repitieron los seis cortes y se ejecutó el lote del lanzador con el entorno que extiende la protección a los hijos.
- Retorno explícito con certificado y aprobación sintética por equipo. Rechazo por equipo distinto, caducidad, destino alterado o ausencia de aprobación. Registro posterior, rechazo de reutilización y bloqueo de la versión retirada.
- Se mantuvo el rechazo del cambio lateral de ASAR. Se adaptó la prueba de salud al caso admitido de reparación del puente. Las cinco pruebas del canal que inicialmente fallaron se ajustaron para partir del contenido y commit de retorno declarados por su certificado sintético. Se conservó la verificación de origen.

## Límite detectado después

Las cuatro pruebas iniciales ejecutaban PowerShell con -File y RemoteSigned solo en el proceso temporal. Cubrían ausencia de red, bloqueo explícito, terminación abrupta y salida vacía. No detectaban el comportamiento de -Command usado por el acceso directo. En consecuencia, e98d630 por sí solo no sirve como destino de instalación. El [registro posterior](../lanzador-20261219/README.md) documenta la corrección del lanzador y la ampliación de pruebas. No se atribuyen esas ejecuciones a este ensayo.

## Reproducción en clon desechable

Seleccionar e98d630, Python de pruebas P-023 y un clon Cloud local con las revisiones de los ensayos de promoción. Indicar ese clon con ATLAS_TEST_CLOUD_REPO. Usar recursos temporales y ninguna credencial operativa. Desde el directorio del clon ejecutar estos dos lotes.

~~~powershell
python -m pytest -v tests/test_actualizacion_atlas.py tests/test_infra_actualizacion.py tests/test_canal_p0.py tests/test_distribucion.py tests/test_lector_drive.py tests/test_p0_f1.py tests/test_promocion_version.py tests/test_promocion_worker.py tests/test_p0_integral_regresiones.py docs/respaldo_unificada_20261218/ensayo_roles.py docs/respaldo_unificada_20261218/ensayo_descriptor.py
python -m pytest -v tests/test_infra_lanzador.py
~~~

En revisiones posteriores pueden cambiar los recuentos. Para el kit definitivo exigir también la prueba de acceso directo real, el sello local y las guardias de kits pendientes.
