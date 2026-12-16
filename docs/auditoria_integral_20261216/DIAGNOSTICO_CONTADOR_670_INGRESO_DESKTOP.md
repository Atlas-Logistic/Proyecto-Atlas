# Diagnóstico: el contador de ~670 «revisiones» al ingresar guías desde Desktop

Fecha: 16/12/2026. Modo: sólo lectura. Base: Motor `2dfb400` y Desktop `95d47b7` (ASAR `A9A0342E`). Es lo instalado en CASA desde el 15/12 a las 14:48 y en OFICINA desde el 16/12 a las 07:31.

## Conclusión

1. **Qué representa.** Las ~670 son **lecturas y validaciones repetidas de los catálogos de obras y destinos** dentro de un solo ingreso manual: `CatalogoObrasDestinos._leer` y `CatalogoDestinos._leer`. No son revisiones de guías ni tarjetas de Revisión. Las genera la reconciliación focal y la regeneración de la bandeja de decisiones, y no dependen de cuántas guías se ingresan.
2. **Hay procesamiento global innecesario.** Cada lectura relee y vuelve a parsear el catálogo **completo**: `obras_destinos.json` (516 KB) más los archivos de los que depende. También calcula dos veces el SHA-256 de esos archivos para la caché de validación. La caché `a520d47` sólo evita **repetir la validación**: la lectura, el parseo y la construcción de objetos siguen ocurriendo en cada consulta. Con perfilador, eso suma unos 26 s por ingreso.
3. **No hay en el código instalado ningún contador visible que muestre ese número.** Desktop `95d47b7` sólo dibuja dos cosas durante un ingreso: el estado por guía, a partir de líneas `[i/N]` donde N es la cantidad de archivos nuevos, y las etapas `ATLAS_PROGRESO`, que no llevan cifras. El número 670/671 aparece en la medición del P0 de rendimiento del 14/12, no en la interfaz. Si se vio una cifra parecida en pantalla, su origen exacto **no se pudo comprobar** (ver «Sin comprobar»).
4. **Otro costo global, medido hoy y mayor.** En el ingreso real de OFICINA del 16/12 a las 10:26 (2 guías, 325 s), la custodia Cloud se llevó 196 s. De ellos, **150 s fueron 968 llamadas al diario remoto** (`custodia_cloud.diario`).

## Evidencia

### A. Las ~670 lecturas de catálogo (medición previa, código vigente)

- `origin/perf/p0-ingreso-manual-20261214:docs/P0_RENDIMIENTO_INGRESO_MANUAL_20261214.md`, §2: «`catalogo_obras_destinos._leer` 671 veces, unos 26 s con perfilador. Es la siguiente candidata, no tocada aquí». En §6: «Lectura repetida de catálogos (`catalogo_obras_destinos._leer` y `catalogo_destinos._leer`, unas 670 lecturas y validaciones por ingreso)».
- Esa medición se hizo sobre `cee17d7`, que es ancestro de `2dfb400`. Entre `cee17d7` y `2dfb400` **no hay commits** sobre `atlas_core/catalogo_obras_destinos.py`, `catalogo_destinos.py` ni `cache_validacion_catalogos.py` (`git log cee17d7..2dfb400 -- …` vacío). Por lo tanto el comportamiento medido sigue en producción.
- En `atlas_core/cache_validacion_catalogos.py` (docstring), la caché recuerda sólo **que** un contenido ya se validó. «La lectura, el parseo y la construcción de objetos siguen haciéndose en cada llamada».
- En `atlas_core/catalogo_destinos.py:1532` (`_leer`), cada llamada hace tres cosas: `huella_contenido` (lee y calcula el SHA del archivo), `json.load` y una segunda `huella_contenido` para comprobar estabilidad.
- `atlas_core/catalogo_obras_destinos.py:941` sigue el mismo patrón sobre tres archivos.
- Tamaños actuales en `G:/Mi unidad/Atlas/catalogos_privados`: `obras_destinos.json` 516 KB, `destinos_maestros.json` 153 KB y `registro_relaciones_operacionales.json` 1.041 KB.
- La misma medición registra otras dos repeticiones: 4 llamadas a `regenerar_decisiones_persistidas` (~15 s tras la memoización) y un segundo arranque del worker RapidOCR para la recuperación focal de material.

### B. Custodia Cloud: 968 llamadas al diario en un ingreso de 2 guías (medición real de hoy)

`%LOCALAPPDATA%\Atlas\diagnostico\ingreso_tiempos.jsonl` de OFICINA, única línea:

| Campo | Valor |
|---|---|
| registrado_en | 2026-12-16T10:26:02-03:00 |
| archivos | 493776.jpeg, 493775.jpeg (cantidad 2, sin error) |
| total | 324,98 s |
| custodia_cloud | 195,85 s: diario 150,13 s (**968 veces**), confirmar 36,42 s (2), alinear 9,30 s (1) |
| revalidación | 52,39 s: bandeja de decisiones 30,94 s (4 veces), reconciliación focal 21,45 s |
| OCR | 26,28 s: inicialización 4,87 s (3 veces), lectura 21,41 s |
| otros | reporte 8,39 s; persistencia de `estado_operacion` 11,60 s; espera de turno 1,91 s |

Mecanismo, en `atlas_core/estado_confirmado.py`:

- `sys.addaudithook(_auditar)` (l. 691) intercepta **cada** evento de escritura dentro de la raíz custodiada: `open` en escritura, `os.rename`, `os.remove` y `os.truncate`. Cada evento llama a `custodia.anotar(...)` (l. 657).
- `anotar` (l. 1261-1326) ejecuta dos pasos en cada evento:
  - `_exigir_contenido_esperado`, que relee y calcula la huella del archivo local;
  - una ida y vuelta a Cloud. Si hay algo nuevo, publica el diario completo (`_publicar_diario`). Si no, renueva el lease (`_exigir_lease_en_servidor`, l. 1435): «Nada nuevo que publicar: igual se consulta al servidor».
- En la raíz de trabajo sólo cambiaron **25 archivos** durante ese ingreso, según el `LastWriteTime` entre 10:20:30 y 10:31:30. Esos 25 archivos recibieron 968 anotaciones: cada archivo se escribe muchas veces (temporal + replace, varias regeneraciones del dataset y de la bandeja), y cada escritura cuesta una ida y vuelta de unos 155 ms.

### C. Lo que se descartó

| Hipótesis | Resultado | Evidencia |
|---|---|---|
| El contador `[i/N]` del ingreso | N = archivos nuevos del lote | `procesamiento_masivo.py:6875` es el único emisor `[n/m]` del Motor. `desktop_operacion.ingresar` (l. 303-372) copia sólo las guías nuevas a `operacion/entradas/<marca>`. |
| La pestaña «Revisión de Atlas» | Hoy suma 14 tarjetas y los casos Mobile, lejos de 670 | `atlas_viajes.html` (`actualizarContadorRevisionAtlas`). `decisiones_pendientes.json`: 14 `DESTINO_NO_RESUELTO`. Mobile: 516 envíos (485 ASOCIADO, 29 REQUIERE_REVISION, 2 PENDIENTE_ASOCIACION). |
| Viajes o documentos en revisión | 18 viajes, 44 documentos REVISAR, 116 documentos con estado operacional REQUIERE_REVISION | `resumen_viajes.md` del informe vigente v26 y `analisis_completo_guias.csv` (979 filas) |
| Telemetría `ATLAS_PROGRESO` | Sólo códigos de etapa, sin cifras | `atlas_core/progreso_operacion.py` |
| Desktop lanza la reconciliación global tras el ingreso | No: lee el informe focal | `main.js` de `95d47b7`, `completarIngestaDesktop`, comentario explícito |

## Procesamiento global innecesario identificado

| # | Dónde | Qué se repite | Costo medido | Estado |
|---|---|---|---|---|
| G1 | Catálogos obras/destinos (`_leer`) | ~670 lecturas y parseos completos, más 2 SHA por lectura, en cada ingreso | ~26 s con perfilador | Pendiente, sin implementar. La medición del 14/12 la propone como siguiente candidata. |
| G2 | Custodia: diario por evento de escritura | 968 anotaciones remotas para 25 archivos | 150 s reales en OFICINA (10:26) | Pendiente. Riesgo P0 por la latencia del enlace (ver `P0_DESCARGA_OBJETOS_CUSTODIADOS_20261210.md`). |
| G3 | Bandeja de decisiones | 4 regeneraciones por ingreso | 30,9 s reales (10:26) | Pendiente |
| G4 | Mobile: reconciliación de la bandeja **sin alcance** tras publicar una tarjeta (`mobile.py`, `d0f8bf2`) | `reconciliar_bandeja_decisiones(raiz_atlas=…)` sin `guias_objetivo` en cada envío que publica tarjeta | No medido | Además causa el defecto de la tarjeta de origen Mobile (ver el diagnóstico de los 26 fallos, F-M2) |
| G5 | Reconciliación «FOCAL» con `guias_objetivo` vacío | Batería completa: 157,8 s el 26/11 13:31, 293,4 s el 26/11 19:41 y 217,6 s el 16/12 10:26 UTC | `reconciliacion_tiempos.jsonl` de OFICINA | Sin comprobar quién la invoca (el registro no guarda el llamador) |

## Sin comprobar

- Que la cifra que vio el usuario en pantalla sea exactamente esta. El Desktop instalado no tiene código que la muestre. Puede haberse leído en la medición del 14/12 o en otra vista, como el registro de Drive para escritorio o una consola. Para cerrarlo hace falta una captura de pantalla o el texto exacto.
- El número de lecturas de catálogo en un ingreso **actual**: la medición es sobre `cee17d7` con una copia de CASA. Repetirla en OFICINA exige copiar la raíz de trabajo y no se hizo, por ser intrusivo.
- El reparto de las 968 anotaciones entre publicaciones de diario y renovaciones de lease: `medicion_etapas` no las separa.
