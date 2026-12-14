# P0 — Rendimiento del ingreso manual de guías (14/12/2026)

Caso real: guía **493609**, ingresada desde Desktop en CASA el 14/12 a las 16:52:57. Desktop midió **278.334 ms** (`diagnostico_tiempos_post_guardado.jsonl`). El rango habitual observado va de 173 a 401 s por imagen. Base: Motor **cee17d7** (instalado en CASA).

## 1. Cómo se midió

- Copia aislada de la raíz de trabajo (`C:\AtlasTrabajo\Atlas`, sin `respaldos/` ni `backups/`) y un `LOCALAPPDATA` falso, con una copia del runtime RapidOCR y de la caché. Así ninguna corrida escribe en la caché real ni en `raiz_publicada.json`.
- Sin credenciales Cloud. La raíz bajo `C:\Atlas\pruebas` no es compartida, así que la sesión no pide lease: espera de turno y custodia Cloud quedan fuera de la medición.
- En cada corrida se quitan del dataset copiado la fila y las trazas de la guía, para procesarla como nueva, igual que el día real. La puerta de identidad se desactiva **solo en la copia**; cuesta milisegundos.
- Camino medido: el mismo de Desktop, `desktop_operacion` `ingresar`. Recorre snapshot → analizador con RapidOCR manual → bandeja → reconciliación focal → resumen.
- Imágenes reales: 493609, 493556, 493297, 493358 y 493359 (ingresos manuales del 10/12 y del 14/12).
- Cada guía usa dos copias frescas e idénticas, una por Motor:
  - **ronda 2** en orden base → nuevo;
  - **ronda 3** en orden nuevo → base, con `PYTHONHASHSEED=0`.
- Tras cada par se comparan los resultados: todas las filas del dataset, `decisiones_pendientes.json`, el `viajes.csv` vigente y la traza OCR. Se ignoran solo marcas de tiempo, el identificador de lote y las métricas de segundos.
- Arnés: `scripts/validacion_ingreso_manual/` (`preparar.py`, `medir.py [--perfil] [--canal]`, `comparar_resultados.py`, `comparar_lote.sh`).

## 2. Dónde se va el tiempo (base cee17d7, 493609)

Medición con cProfile (infla el código Python). Total: 174 s.

| Etapa | Tiempo | Detalle |
|---|---|---|
| Reconciliación focal | 133,7 s | Incluye geocodificación/rutas desde caché, bandeja e informe. |
| Normalización territorial | 62 s acumulados | `geografia.motor.normalizar`: 4.884 llamadas, 971.679 comparaciones difusas `difflib.SequenceMatcher.ratio`. Solo 1.062 textos distintos entre 9.589 textos reales. |
| `regenerar_decisiones_persistidas` | 89,6 s | 4 llamadas. Domina `detectar_decision_destino_no_resuelto` → `_comuna_documental_inequivoca` → `normalizar_comuna`. |
| Lectura OCR | 30,3 s | 6 comandos al worker. |
| Análisis documental del archivo | 14,5 s | `procesar_archivo` (incluye su OCR). |

En la recuperación de material dentro de la reconciliación hay 2 lecturas OCR completas de la **misma imagen**:

- `reprocesar_material_focal_desde_imagen_original` crea **otro** proveedor RapidOCR, con un worker y una carga de modelos nuevos.
- Ese proveedor vuelve a leer completa la imagen que el ingreso acababa de leer. La relectura cuesta unos 10 s y aparece en las guías con `MATERIAL_AUSENTE` (4 de 5 en la muestra).

Lo que no pesa (por debajo de 1 s cada uno): lectura/preparación de imagen, orientación (lectura original legible: sin pasadas extra), extracción/parsing, persistencia del CSV y de `estado_operacion.json`.

### Inicializaciones repetidas y dobles validaciones observadas

- **Worker RapidOCR**: 2 arranques por ingreso con material ausente, uno del ingreso y otro de la recuperación focal; cada uno cuesta 2–3 s. El segundo sigue siendo necesario para los recortes focales (imágenes nuevas).
- **Relectura OCR completa de la misma imagen**: eliminada (ver 3.2).
- **Normalización de la misma comuna miles de veces**: eliminada (ver 3.1).
- **Catálogos de obras/destinos releídos**: `catalogo_obras_destinos._leer` 671 veces, unos 26 s con perfilador. Es la siguiente candidata, no tocada aquí: requiere invalidación por generación y concurrencia con otros escritores.
- La reconciliación focal no se duplica: Desktop ya no lanza la reconciliación global (corregido antes).

## 3. Optimizaciones implementadas

### 3.1 Memoización exacta de la normalización territorial (mayor impacto)

`atlas_core/geografia/motor.py`: `MotorNormalizacion.normalizar` memoiza la decisión (estado, unidad, similitud) por `(texto_normalizado, nivel)`.

- La decisión depende solo de esos dos valores, y las unidades de un motor son inmutables después de construirlo.
- El texto original de cada llamador se conserva siempre, porque el resultado se reconstruye por llamada.
- La memoria tiene una cota de 20.000 decisiones y se vacía al llegar a ella (procesos largos como PULL).
- Equivalencia comprobada: 9.589 textos reales del dataset en 4 niveles dan **0 diferencias** entre memoizado y cálculo directo (38.356 comparaciones).

### 3.2 Reutilización exacta de la lectura OCR dentro de un ingreso

En `atlas_core/ocr_provider.py`, `RapidOCRProvider._comando` reutiliza la respuesta del worker solo dentro de `reutilizar_resultados_ocr()`. Ese contexto lo abre únicamente `desktop_operacion` durante `ingresar`, y la memoria se vacía al salir.

- La respuesta se reutiliza solo si coinciden intérprete, script del worker, operación, parámetros y **SHA-256 del contenido** del archivo. Si la imagen cambia, se vuelve a leer.
- Se guarda la línea JSON del worker y se decodifica de nuevo en cada uso, así que cada llamador recibe objetos nuevos.
- Los errores del worker no se memorizan. Hay una cota de 16 respuestas.
- Fuera de un ingreso manual (PULL, otras acciones, pruebas) no cambia nada.

### 3.3 Instrumentación permanente por etapas (solo mide)

- `desktop_operacion.ejecutar` mide también `ingresar` y devuelve `tiempos`, con el mismo formato que las acciones con turno.
- Escribe una línea en `%LOCALAPPDATA%\Atlas\diagnostico\ingreso_tiempos.jsonl`.
  - La escribe después de cerrar la sesión: el gancho de auditoría no admite esa ruta durante la escritura, y por eso los ingresos manuales no dejaban tiempos.
  - Es best-effort: nunca altera el resultado ni los errores.
- Etapas:
  - `ocr.inicializacion`, `ocr.lectura`;
  - `imagen.preparacion`, `imagen.orientacion`;
  - `extraccion.documental`;
  - `revalidacion.reconciliacion_focal`, `revalidacion.bandeja_decisiones`;
  - `geo.openrouteservice`, `geo.nominatim` (HTTP real);
  - `reporte.viajes`, `persistencia.estado_operacion`;
  - ya existentes: `espera_turno`, `custodia_cloud.*`, `liberacion_turno`.
- Ejemplo real (réplica 493609, canal completo): total 61,9 s.
  - ocr 24,1 (inicialización 2,8 + lectura 21,3);
  - revalidación 28,8 (bandeja 14,7 + reconciliación 14,1);
  - informe 4,0; persistencia 0,7; imagen 0,04; extracción 0,8.

## 4. Antes y después (mismas imágenes, copias idénticas)

| Ronda | Guía | Base (s) | Nuevo (s) | Δ | Reconciliación focal (s) | OCR (s) |
|---|---|---|---|---|---|---|
| r2 | 493609 | 87.2 | 57.7 | -34% | 65.4 → 38.5 | 31.1 → 19.6 |
| r2 | 493556 | 78.6 | 54.6 | -30% | 56.2 → 35.0 | 23.6 → 14.2 |
| r2 | 493297 | 62.3 | 47.6 | -24% | 39.1 → 25.0 | 10.7 → 11.4 |
| r2 | 493358 | 81.0 | 53.6 | -34% | 59.7 → 35.9 | 27.2 → 15.7 |
| r2 | 493359 | 83.7 | 61.0 | -27% | 61.0 → 40.7 | 29.1 → 20.0 |
| r3 | 493609 | 84.3 | 60.5 | -28% | 61.8 → 40.4 | 30.1 → 20.5 |
| r3 | 493556 | 84.8 | 55.0 | -35% | 61.8 → 33.9 | 24.7 → 15.4 |
| r3 | 493297 | 67.4 | 49.5 | -26% | 41.5 → 28.2 | 12.9 → 10.2 |
| r3 | 493358 | 79.2 | 63.4 | -20% | 57.6 → 38.4 | 25.5 → 22.2 |
| r3 | 493359 | 91.3 | 68.6 | -25% | 67.7 → 44.3 | 33.5 → 23.7 |

- **Media: 80,0 → 57,2 s (−28,5 %)**; mediana 82,3 → 56,4 s. Reconciliación focal media: 57,2 → 36,0 s. OCR medio: 24,8 → 17,3 s.
- Resultados: **0 diferencias en las 5 guías en la ronda 3**. En la ronda 2, 3 guías dieron 0 diferencias. En las otras 2, la única diferencia fue el **orden** de `resultado_atlas_ia_json`, que es preexistente: `detectar_problemas_elegibles` recorre un `set` de motivos, cuyo orden depende de `PYTHONHASHSEED`.
- Calidad OCR intacta: el modelo, las variantes, los recortes y el consenso focal no cambian. Una reutilización entrega la respuesta idéntica del mismo worker a los mismos bytes.
- Controles intactos: lease, auditoría, custodia, puerta de identidad y validaciones documentales no cambian.

### Por qué CASA tardó 278 s y la réplica ~85 s

- En CASA el turno se tomó al instante: el lote `20261214_165257` coincide con el inicio en Desktop. Aun así, la traza OCR se escribió a los ~124 s, contra ~35 s en la réplica.
- Esa tarde el equipo estaba cargado: había un escritor local activo desde las 16:50 (PULL rechazado con `ESCRITOR_LOCAL_OCUPADO`), además de la sesión de mantenimiento de almacenamiento.
- La réplica excluye la custodia Cloud y Drive.
- El ahorro medido es tiempo de CPU del propio ingreso, así que también se aplica con el equipo cargado.
- Con `ingreso_tiempos.jsonl`, el próximo ingreso real mostrará espera de turno, custodia Cloud y cada etapa por separado.

## 5. Pruebas

- `tests/test_rendimiento_ingreso_manual.py` (15 pruebas):
  - memoización igual al cálculo directo, conservación del texto original, cota de memoria y memoria por motor;
  - el ingreso declara tiempos y anota el diagnóstico, también cuando falla; un diagnóstico ilegible no altera el ingreso;
  - reutilización OCR entre proveedores dentro del ingreso; contenido distinto u otra operación vuelven a leer; fuera del ingreso no se reutiliza; se entregan objetos nuevos; los errores no se memorizan; hay cota de respuestas.
- Ajustadas al nuevo contrato (el ingreso ahora declara `tiempos`): `tests/test_medicion_etapas.py` y `tests/test_ocr_manual_p0.py`.
- Regresión amplia (`pytest tests`, ~9.100 pruebas), base y rama en el mismo entorno: raíz vacía, sin credenciales, `PYTHONHASHSEED=0`, excluidos los disparadores de pip real.
  - Base cee17d7: 179 fallos, todos preexistentes del entorno.
  - Rama: el mismo conjunto, más 2 pruebas léxicas de geografía (`test_geografia_g1b`/`g1c`: el núcleo genérico no debe nombrar conceptos chilenos). Ya están corregidas: el comentario decía «comuna».
  - `test_trazabilidad_ocr::test_traza_no_cambia_campos_finales_extraidos` es intermitente en ambas: 5/12 fallos en la base y 6/12 en la rama. Compara `fecha_ingesta_utc` de dos ejecuciones con `datetime.now()`.
- Pruebas focales: 129/129 (`test_rendimiento_ingreso_manual`, `test_medicion_etapas`, `test_ocr_provider`, `test_ocr_manual_p0`, `test_geografia_g1b/g1c`, `test_desktop_operacion*`).

## 6. Siguiente paso sugerido (no implementado)

- Lectura repetida de catálogos (`catalogo_obras_destinos._leer` y `catalogo_destinos._leer`, unas 670 lecturas y validaciones por ingreso).
- Las 4 regeneraciones de la bandeja (`regenerar_decisiones_persistidas`), que todavía suman ~15 s.
