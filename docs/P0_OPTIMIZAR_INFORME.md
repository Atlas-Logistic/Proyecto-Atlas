# P0: optimizar la generación del informe de viajes

- **Base:** Motor `827fb91`.
- **Rama:** `perf/p0-informe-20261203`.
- **Instalación:** no instalado.
- **Alcance:** solo el generador del informe. No toca el PULL, el arbitraje de turnos, Desktop ni los datos operacionales.

## Diagnóstico

Se perfiló `generar_reporte_viajes` con cProfile sobre el dataset real
copiado del caso 492926 (923 guías, 770 viajes). La generación tardó 81 s bajo el
perfilador, unos 25 s sin él. Encontramos estas repeticiones dentro de una misma generación:

| Repetición | Costo bajo cProfile |
|---|---|
| `convergencia_vehiculo` (1424 llamadas) releía el ledger (`decisiones_aplicadas.json`) y el catálogo de vehículos en cada patente, y recorría todas las filas del dataset para quedarse con las de un RUT | 32,6 s |
| `Viaje.a_dict` volvía a agrupar las entregas unas 18 veces por viaje (`_entregas_para_ruta` 13 957 veces; `_bloque_routing_consolidado` 6742) | 22,3 s |
| `destino_vigente` recorría el ledger completo por cada fila | 7,7 s |
| `identidades_confirmadas` también recorría el ledger completo por cada fila | 4,9 s |
| La normalización difusa del nombre de chofer se repetía para nombres ya resueltos | 3,8 s |

## Cambios

Cada reutilización vive dentro de una sola generación y nada se guarda entre operaciones. La generación siguiente vuelve a leer todo.

- **`reporte_viajes._resolver_patente_contextual`.** El resolver se crea una vez por generación. La primera vez que se necesita la convergencia, carga el catálogo de vehículos homologables y el ledger, y agrupa las filas por RUT normalizado. Del ledger conserva solo las decisiones `VEHICULO_DESCONOCIDO`, que son las únicas que usa la convergencia. Si el catálogo no se puede leer, se recurre al comportamiento anterior.
- **`evidencia_dominios.convergencia_vehiculo`.** Recibe dos argumentos opcionales, `vehiculos_homologables` y `decisiones_aplicadas`. Si no se pasan, lee de disco como siempre. La función ya usaba solo las filas del mismo RUT normalizado, así que entregarle ese subconjunto da exactamente el mismo resultado.
- **`gestor_viajes.Viaje._derivado`.**
  - Calcula una sola vez por conjunto de documentos las entregas para la ruta, los documentos de destino y el bloque de ruta consolidado.
  - La clave es la identidad de cada `DocumentoViaje`, que es inmutable; si la lista de documentos cambia, el valor se recalcula.
  - La memoria no es un campo del dataclass, así que la igualdad y la representación del viaje no cambian.
- **`destino_operacional.archivos_con_destino_decidido`.** Calcula, una vez por ledger, el conjunto de archivos con alguna decisión de destino. Un archivo fuera de ese conjunto no puede tener destino vigente, así que `destino_vigente` devuelve `None` sin recorrer el ledger. Los argumentos nuevos son opcionales y los demás llamadores no cambian.
- **`identidad_entrega_confirmada.identidades_confirmadas`.** Las entradas del ledger se agrupan por identidad documental, en el mismo orden inverso y con el mismo filtro de antes.
- **Normalizador de chofer del informe.** Guarda el resultado por nombre dentro de la generación; el catálogo ya se cargaba una sola vez.

## Equivalencia

- **Informe completo.** Arnés `scripts/validacion_informe/generar.py` y `comparar.py`. Se generó el informe con la base y con el candidato sobre cuatro raíces copiadas: 492926 antes y después de sus correcciones, y 485469 antes y después de su lote. En los cuatro casos, `viajes.csv`, `documentos_sin_transporte.csv`, `clientes_no_reconocidos.csv` y `resumen_viajes.md` son idénticos byte a byte, una vez quitadas las marcas de tiempo de generación. El manifiesto también es igual, salvo los hash de archivos, que cambian con esas marcas.
- **Correcciones completas.** Arnés `scripts/validacion_redundancia_correcciones/medir.py` y `comparar.py`. Dataset, ledger, bandeja, pendientes técnicos y viajes del reporte vigente quedan iguales. Resultado: 0 diferencias en 492926 (3 corridas) y en el lote 485469 (1 corrida).
- **PDF y Excel.** Desktop los produce a partir de estos archivos, que no cambian.

## Medición

Todas las mediciones se hicieron en copias aisladas, sin token ni URL de Cloud, con escritor simulado y proxy inválido.

### Generación del informe

Dos generaciones por raíz:

| Raíz | Base 827fb91 | Candidato |
|---|---|---|
| 492926 antes de corregir | 26,2 / 24,9 s | 4,4 / 3,9 s |
| 485469 antes de corregir | 25,7 / 24,7 s | 4,2 / 3,8 s |
| 492926 corregida | 25,4 / 24,8 s | 4,2 / 3,9 s |
| 485469 corregida | 25,4 / 25,2 s | 4,2 / 3,9 s |

### Correcciones individuales de 492926

Destino desde Revisión y, a continuación, material. Tres corridas:

| Paso | Base | Candidato |
|---|---|---|
| Confirmar destino | 33,3 / 34,1 / 34,0 s | 12,8 / 12,7 / 12,5 s |
| · reporte | 25,0 / 26,1 / 25,9 s | 4,5 / 4,5 / 4,5 s |
| Confirmar material | 32,5 / 32,8 / 32,8 s | 11,2 / 12,0 / 11,9 s |
| · reporte | 25,3 / 25,6 / 25,6 s | 4,2 / 4,6 / 4,4 s |
| Vistas previas | 0,22–0,36 s | 0,23–0,35 s |

### Lote 485469 (5 acciones, 1 reporte)

La confirmación pasa de 40,1 s a 18,4 s.

## Pruebas

- **Nuevas** (`tests/test_p0_informe_generacion.py`, 5 pruebas):
  - la convergencia con insumos precargados es igual a la que los lee de disco;
  - el ledger se lee una vez por generación y otra vez en la siguiente;
  - un cambio del ledger entre dos generaciones aparece en el informe;
  - el índice de destino no cambia `destino_vigente`, incluso con una corrección de folio;
  - los derivados del viaje se recalculan cuando cambian sus documentos.
- **Regresión focal:** 98 archivos que tocan el generador, la convergencia, los destinos, las entregas y la agrupación de viajes. Resultado: 1393 aprobadas y 9 fallos. Los mismos 9 fallan en la base (`test_metricas_duracion_reconciliacion` 2, `test_r2_coherencia_revision_accionable` 2, `test_reconciliacion_estado_derivado` 5); no hay fallos nuevos.

## Pendiente (fuera de alcance)

- **Tiempo restante de cada corrección (~12 s).**
  - El informe tarda unos 4 s.
  - La reconciliación de la bandeja, unos 5 s.
  - El resto se reparte entre la revalidación y la aplicación.
  - Optimizar la reconciliación sería otro encargo.
- **Espera de la sesión Desktop por el PULL.** No se tocó: está reservada para Codex.
