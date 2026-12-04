# P0 — Corrección de RUT confirmada sin resultado visible (04/12/2026)

## Caso real (CASA)

- Transporte 0000373363, guías 492407 y 492408, chofer RODRIGO NAHUELÑIR.
- Desde la ficha B1, Javier corrigió el chofer y el RUT de la 492408 (antes «No encontrado» y 1545428-8) con «Aplicar a todas las guías».
- Desktop informó «1 de 1 cambio aplicado… se recalcularon el viaje…» unos 75 s después.
- El viaje siguió mostrando los RUT 1545428-8 | 15454297-3 y los motivos CONFLICTO_RUT_CHOFER y documento en revisión (Chofer ausente).

## Qué quedó en los datos (lectura, sin modificar nada)

| Fuente | Resultado |
|---|---|
| Auditoría (`acciones_operacionales.json`) | Un asiento, DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER de la 492408 (token 88673cfc…), APLICADA a las 11:15:05Z. En `derivados_lote`: `reporte: null`, `reconciliacion: null` y revalidación SIN_ELEGIBLES. |
| Alcance | Correcto. La 492407 ya tenía ese chofer y ese RUT (leído como 15454297-3). Desktop compara el RUT sin formato (`igualCampo`), así que no la envía. |
| Dataset | Ambas guías tienen RODRIGO NAHUELÑIR. La 492407 conserva 15454297-3 y la 492408 quedó con 15.454.297-3 (forma del catálogo). Las dos están en OK y sin motivos. |
| Correcciones humanas (ledger) | Dos asientos CORREGIR_IDENTIDAD_CHOFER (chofer y rut_chofer). |
| Mobile | El envío 7d85e42f pasó de REQUIERE_REVISION a ASOCIADO. |
| Informe vigente | `accion_operacional_20261204_111023_828897`, generado 5 minutos **antes** de la corrección. No se regeneró. |
| Desktop | Recargó (11:16:17Z) el mismo `viajes.csv`, que todavía mostraba REQUIERE_REVISION con los dos RUT. Al releer la ficha, la 492408 aparece con RUT «En conflicto: 15.454.297-3 (Extracción) / 1545428-8 (Desktop)». |

## Causas

1. **La acción de identidad de chofer no regeneraba el reporte.** `_aplicar_documento_corregir_chofer` no pedía `regenerar_reporte`. Venía del diseño de octubre (88b50f8), que decía «no se regenera el reporte». Es la única corrección documental en esa situación. Dentro del lote de ficha esto deja `derivados_lote.reporte = None`. El mensaje de Desktop, en cambio, dice «se recalcularon el viaje…». Desktop y la ficha leen el viaje desde el reporte, así que nada visible cambió.
2. **El viaje deduplicaba el RUT por texto literal.** `Viaje.ruts_chofer` usaba `_valores_unicos`, que trata a «15454297-3» y «15.454.297-3» como dos valores distintos. El motivo CONFLICTO_RUT_CHOFER ya los comparaba normalizados (`_valores_compatibles_rut`), y la ficha también. Con solo la causa 1 corregida, el viaje habría quedado sin motivos pero con dos RUT. Sobre el mismo dataset, **47 de 771 viajes** mostraban el mismo RUT dos veces.

## Corrección (Motor, rama fix/p0-rut-confirmado-20261204 desde 2207cb5)

- `acciones_operacionales._aplicar_documento_corregir_chofer` devuelve `regenerar_reporte: True`. Dentro del lote de ficha se acumula y corre UNA vez (P0 redundancia 827fb91 se conserva). Sigue sin reconciliar la bandeja global. La consecuencia visible en la vista previa se actualizó.
- `gestor_viajes._valores_unicos_rut` usa la misma clave que el conflicto (`normalizar_rut`, o el texto si no tiene forma de RUT). Entre formas equivalentes publica la menor por `_clave_normalizada`, que es la forma con puntos del catálogo. El resultado no depende del orden de las guías.
- No toca Desktop, `desktop_operacion.py`, el generador de informes (2207cb5) ni la custodia.

## Dónde se fueron los 75 segundos

Línea de tiempo real (hora local, a partir de los mtime de la raíz de trabajo y de `LOCALAPPDATA\Atlas\cache`):

| Hora | Hecho |
|---|---|
| 08:14:06–08:14:14 | Termina el PULL (ningún envío nuevo). |
| ≈08:15:02 | Clic en «Confirmar cambios» (75 s antes de la recarga). |
| 08:15:03.8 | `transaccion.preparar`: crea la copia aislada en `cache\lotes_b1`. |
| 08:15:05.1 | Acción aplicada en la copia (timestamp de auditoría). |
| 08:16:03.3 | Dataset, registro, ledger y envío escritos en la raíz. |
| 08:16:03.5 | Copia descartada. |
| 08:16:11.1 | Cierre del turno (lock de exclusión). |
| 08:16:17.9 | Desktop termina de recargar. |

La misma corrección, reproducida en una copia aislada sin Cloud, tarda 4,7 s con 2207cb5: preparar 1,1 s, acción 0,5 s, derivados 2,1 s (de ellos, revalidación 1,8 s), validar 0,2 s y publicar 0,7 s. Por lo tanto, unos **55 s** de los 58 s entre «aplicada» y «escrita» corresponden a la publicación custodiada. `custodiar_conjunto` sube a R2, en secuencia y antes de escribir, el contenido completo de cada archivo cambiado: dataset de 5,9 MB, registro de 1,3 MB, ledger de 0,75 MB y envío, unos 8 MB en total. Después confirma el diario. Las otras dos correcciones del mismo día siguen el mismo patrón, con distintos derivados: destino 492970, aplicada 11:04:55Z y reporte publicado 11:05:37Z (42 s); material 492970, aplicada 11:09:32Z y reporte publicado 11:10:23Z (51 s). No hubo reintentos Cloud en esa ventana (`reintentos_cloud.jsonl`). Se suman unos 8 s de cierre de turno y unos 4 s de recarga de Desktop.

Es una inferencia: no hay registro de cada subida. Pero es la única etapa que no existe en la reproducción aislada y depende solo del tamaño de lo que se custodia. La corrección agrega la regeneración del reporte (unos 4–5 s locales). El reporte es «publicable», es decir, se copia y no se custodia, así que no suma subidas grandes. **Seguimiento sugerido**, fuera de este encargo porque toca el contrato Cloud: comprimir los objetos antes de subirlos (un CSV de 5,9 MB comprime 8–10×) o subir los archivos grandes en paralelo.

## Validación

- **Reproducción aislada.** `scripts/validacion_rut_confirmado/medir.py`, sobre el fixture del estado real previo: dataset y ledger del respaldo 20261204_111505, registro sin el asiento y envío sin su convergencia.
  - 2207cb5: viaje REQUIERE_REVISION, `1545428-8 | 15454297-3`, mismos motivos, `reporte: null`. Igual al caso real.
  - Candidato: viaje CONFIRMADO, `15.454.297-3`, sin motivos, reporte regenerado una vez, ficha de ambas guías en OK.
- **Electron empaquetado.** `scripts/validacion_rut_confirmado/validar_empaquetado.mjs` usa el `win-unpacked` con asar A6CE4580 (= instalado CASA), manejado por DOM vía CDP:
  1. abrir la ficha del transporte, ir a la 492408 y pulsar «Editar ficha»;
  2. elegir el chofer (el RUT 15.454.297-3 se completa desde el catálogo) y marcar «Aplicar a todas las guías» en chofer y RUT;
  3. revisar (una fila: 492408) y confirmar.
  - Con 2207cb5, Desktop sigue mostrando REQUIERE_REVISION con los dos RUT, y la ficha marca la 492408 en conflicto.
  - Con el candidato (15,8 s sin Cloud), el `viajes.csv` que carga Desktop muestra CONFIRMADO, sin motivos y `15.454.297-3`, y la ficha releída tiene ambas guías en OK.
- **Informe completo** sobre el mismo dataset, base contra candidato: 771 viajes. Solo cambia `ruts_chofer` en 47 viajes, todos con el mismo RUT en dos formatos. Ningún estado ni motivo cambia.
- **Pruebas.** `tests/test_p0_rut_confirmado_20261204.py` tiene 3 casos: lote de ficha, acción individual y deduplicación. Cada corrección es necesaria por separado: sin la primera fallan 2 y sin la segunda fallan 2. Se ajustó `test_corregir_identidad_documental_chofer_activa_es_focal_y_auditable`, que fijaba `reporte is None`.

## Caso real tras instalar

No hace falta repetir la corrección: el dataset ya está bien. El viaje 0000373363 se verá bien en la **próxima regeneración del reporte**, sea por cualquier corrección B1 o por un PULL que procese guías. Incluso con 2207cb5 esa regeneración ya quitaría los motivos, porque el conflicto se compara normalizado, pero seguiría mostrando dos RUT hasta instalar esta corrección.
