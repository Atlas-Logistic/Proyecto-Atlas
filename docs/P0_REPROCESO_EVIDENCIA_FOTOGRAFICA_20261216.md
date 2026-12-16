# P0 — Reprocesamiento de guías existentes con nuevas fotografías (16/12/2026)

Rama `feat/p0-reproceso-evidencia-fotografica-20261216`, desde Motor `2dfb400` (base operacional vigente). Sólo Motor; Desktop, Cloud, Mobile PWA y PULL sin cambios. **No instalado.**

## Problema (caso real 493749)

La guía 493749 entró por Mobile (envío `29179d42…`, fila `mobile/29179d42-…/original.jpg`). Al ingresar desde Desktop una foto de mejor calidad, `desktop_operacion.ingresar` la descartaba antes de copiarla: el nombre `493749.jpg` coincidía con una guía registrada, sin mirar el contenido. Además, aunque se hubiera procesado, la relectura existente (caso 474699) sólo se activaba si la foto tenía el mismo `archivo` que la fila; con otro nombre terminaba como «reingesta omitida».

## Principio

- **Identidad documental**: la guía (y su transporte), registrada una sola vez en el dataset.
- **Evidencia fotográfica**: cada foto, identificada por el SHA-256 de sus bytes.

Una foto nueva nunca crea otra guía, transporte ni viaje si su guía ya existe. Una foto idéntica (mismos bytes) nunca vuelve a pasar por OCR. Una foto distinta se lee con el pipeline de siempre y se contrasta campo a campo con la extracción vigente.

## Política común (Desktop y Mobile)

`procesamiento_masivo.evaluar_nueva_evidencia` = política de relectura existente (`_evaluar_relectura`) + contraste por campo (`atlas_core/reproceso_evidencia.py`):

| Vigente | Nueva | Resultado |
|---|---|---|
| ausente o en duda | confiable | se corrige o recupera (evidencia concluyente) |
| confiable | igual, o texto equivalente (≥ 0,9, variación OCR menor) | se conserva el vigente |
| confiable | distinta y confiable | **CONTRADICCIÓN**: nada cambia y el documento va a Revisión |
| confiable | distinta y dudosa | `EVIDENCIA_NO_CONCLUYENTE`: nada cambia |
| campo con decisión humana (ledger) | cualquiera | nunca se contrasta ni se reemplaza |

«Confiable» significa: presente, documento no degradado, sin motivo de duda propio, y formato o dígito verificador válidos. En el caso de la fecha, además, no puede ser posterior a la recepción. Además:

- Una foto que agrega motivos de duda nunca reemplaza a la vigente (`EVIDENCIA_PEOR:MOTIVOS_NUEVOS`).
- Una foto con otro nombre y un reenvío Mobile deben corregir algo para promoverse (`SIN_MEJORA`).
- Con la misma guía, un transporte distinto que el OCR no explica es una contradicción de transporte (registro: `IDENTIDAD_DISTINTA:CONTRADICCION_TRANSPORTE`, motivo `TRANSPORTE_EVIDENCIA_CONTRADICTORIA`). Si el transporte nuevo es de otro documento, sigue siendo `IDENTIDAD_DISTINTA` a secas.
- Fecha: si ambas lecturas son confiables y sólo una cae entre 1 día después y 45 días antes de la recepción, esa gana (año o mes mal leído). Si la plausible es la vigente, la nueva es no concluyente.
- Una foto estrictamente mejor (`_relectura_mejor`: resuelve dudas sin agregar ninguna) corrige el texto libre distinto de la anterior (caso 474699). Los campos estructurados (RUT, patentes, peso) siguen exigiendo concordancia.
- Una foto con otro nombre que no se aprovecha cuenta como `reingestas_omitidas`, como antes.

`RELECTURA_REGLAS_VERSION` pasa de 2 a 3. Las fotos rechazadas con reglas anteriores se reevalúan si vuelven a ingresar.

## Revisión de contradicciones

Se agrega un motivo por campo, con el prefijo que ya marca ese campo «en duda»: `CHOFER_EVIDENCIA_CONTRADICTORIA`, `PESO_EVIDENCIA_CONTRADICTORIA`, `TRANSPORTE_EVIDENCIA_CONTRADICTORIA`, `PATENTE_RAMPLA_EVIDENCIA_CONTRADICTORIA`, etc. Es bloqueante: el documento queda `REVISAR` y los valores no cambian. Desktop ya lo muestra con su texto genérico («Chofer evidencia contradictoria»), sin cambios en Desktop.

La contradicción se cierra por tres vías:

- **B1, confirmar el valor vigente**: `DOCUMENTO_CORREGIR_CAMPO` con el mismo valor, o `DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER` con la identidad vigente. Retira sólo ese motivo y registra en el ledger la confirmación humana (`motivo: CONFIRMA_VALOR_ANTE_EVIDENCIA_CONTRADICTORIA`). Ninguna foto posterior la revierte.
- **B1, corregir al otro valor**: la reparación focal retira el motivo; se añadió a `_MOTIVOS_POR_CAMPO_FOCAL_CONOCIDO`.
- **Una tercera foto concluyente**: con el motivo, el campo pasa a estar «en duda» y puede corregirse.

El documento con contradicción entra a la reconciliación focal del lote (`resumen["archivos_con_contradiccion"]`, consumido por `analizar_guias_masivo.py`). No pasa a la IA operacional: lo decide una persona.

## Trazabilidad y originales

- Ninguna foto se borra. Desktop la deja en `operacion/entradas/<lote>/<nombre>` y Mobile en `operacion/mobile/envios/<id>/`.
- `relecturas_documentales.json` registra cada evaluación bajo el `archivo` canónico, con el resultado, el motivo, los cambios por campo, los campos conservados, las contradicciones y `evidencia_foto` (`nombre`, `lote`, `ruta_relativa`).
- Si la foto se promueve, `vigente.ruta_relativa` la convierte en la evidencia del documento. `resolver_ruta_evidencia` la usa también para documentos nacidos en Mobile. La traza OCR anterior se conserva como `--anterior-<sha>`.

## Fotos idénticas

`reproceso_evidencia.huellas_evidencia_conocidas` arma el índice SHA-256 → documento canónico sólo con lo que ya existe:

- el registro de relecturas;
- los manifiestos de ingesta Desktop: el lote más antiguo con ese nombre es la evidencia original;
- los envíos Mobile con fila propia.

Se usa en tres puntos:

- `desktop_operacion.ingresar`: omite sólo los bytes ya evaluados, con `foto_identica: true` y `archivo_canonico`.
- `procesar_carpeta`: antes del OCR.
- `procesar_envio_mobile`: sin OCR ni IA; el envío queda asociado con `relectura_documento.motivo = FOTO_IDENTICA`.

En la copia de datos de OFICINA, el índice cubre 854 fotos y se arma en 0,8 s, una vez por lote o por envío.

## Respuestas nuevas (aditivas, compatibles con el Desktop instalado)

- `ingresar` agrega `reprocesos` (por foto: documento, resultado, motivo, campos corregidos y contradicciones) y, en `existentes`, `foto_identica` y `archivo_canonico`.
- `resumen_procesamiento_desktop resumen`: una foto con otro nombre devuelve la fila del documento con `evidencia_de` y `relectura`, en lugar de `encontrado: false`.

## Validación

- `tests/test_reproceso_evidencia_fotografica_p0.py`: 24 pruebas sintéticas. Cubren la política por campo y la foto mejor en Desktop, con otro nombre y con `493749.jpg`, sobre una guía nacida en Mobile. También cubren:
  - la foto idéntica sin OCR;
  - una foto ya evaluada en otro lote;
  - las contradicciones de chofer y de transporte;
  - las confirmaciones humanas;
  - las fotos peor, no concluyente o sin guía legible;
  - una guía leída distinta del nombre;
  - una guía nueva;
  - la compuerta de `ingresar`;
  - Mobile sobre una guía de Desktop (mejor, contradicción, idéntica);
  - el reenvío Mobile idéntico;
  - el cruce Mobile → Desktop → Mobile;
  - el cierre B1 por las tres acciones.
- Las 24 pruebas nuevas y las de relectura previas (474699 y reenvío Mobile 475498) pasan: 43 de 43.
- Regresión dirigida (85 archivos de relectura, Mobile, B1, Desktop, PDF, reparación y revalidación): rama 26 fallos / 1544 aprobados; worktree limpio de `2dfb400`, 26 / 1544. Son los mismos 26 fallos preexistentes: ninguna regresión nueva.
- Pruebas existentes ajustadas, con su motivo:
  - `test_mobile_asociacion_v2`, `test_mobile_historial_por_lote` y `test_mobile_respaldo_lote`: usaban los mismos bytes `b"foto"` para envíos de documentos distintos. Ahora la foto idéntica asocia al mismo documento, así que cada envío lleva bytes propios.
  - `test_relectura_identidad_releida`: reglas 2 → 3. Dos transportes confiables distintos para la misma guía ahora agregan `TRANSPORTE_EVIDENCIA_CONTRADICTORIA`; la extracción vigente sigue sin cambios.
- **Caso 493749**: sólo existe la foto Mobile. La foto Desktop nunca se copió (Desktop la rechazó antes) y no está en este equipo ni en Drive. Sobre una copia aislada de los datos de OFICINA, el reingreso Desktop de la foto Mobile se reconoce como idéntica: sin OCR, sin lote y con el dataset intacto. La corrección con la segunda foto queda cubierta por las pruebas sintéticas. Se podrá validar con la foto real cuando esté disponible: basta reingresarla en Desktop tras instalar.

## Distribución (pendiente, a cargo de la compuerta de Codex)

- Sólo Motor. Basta el commit de esta rama sobre `2dfb400`, sin migración de datos. El primer uso crea las claves nuevas del registro de relecturas.
- Desktop instalado (asar `A9A0342E`) compatible: los campos nuevos son aditivos y los motivos nuevos se muestran con el texto genérico.
- Reversión: volver a `2dfb400`. Los motivos `*_EVIDENCIA_CONTRADICTORIA` ya escritos quedarían como motivos bloqueantes sin cierre automático. Antes de revertir, cerrarlos con B1 o retirarlos.
