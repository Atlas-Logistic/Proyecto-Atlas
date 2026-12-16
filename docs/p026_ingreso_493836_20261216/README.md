# P-026 · Respaldo del diagnóstico de la guía 493836 (16/12/2026)

Contiene solo los scripts del diagnóstico y de la simulación. Las fotos, el dataset y los resultados se quedan en CASA, en `C:\Atlas\pruebas\r493836-20261216`, porque son datos operacionales. El registro completo del caso está en `docs/DIARIO_PENDIENTES_ATLAS.md`, pendiente P-026.

Todos los scripts trabajan sobre una réplica aislada. Exigen copiar antes los catálogos y la foto, o una copia mínima de la raíz con `exigir_identidad=False` solo en la copia. Corren sin `ATLAS_CLOUD_MOTOR_TOKEN` y con el proxy `127.0.0.1:9`, así que no tienen red. La escritura usa un escritor simulado. No son código de producto.

| Script | Qué hace |
|---|---|
| `leer_foto.py <réplica> manual\|rapidocr <salida.json>` | Lee la foto con `procesar_archivo` usando el proveedor manual o RapidOCR normal |
| `leer_foto_fecha_humana.py` | Hace lo mismo con el proveedor manual, pero cambia la fecha por `16-12-2026` cuando todas las relecturas focales leen `1-12-2026`. Sirve solo para diagnóstico |
| `simular_lote.py <fixture> <salida> <etiqueta> <valores.json> uno\|dos\|capa` | Simula la recuperación de varias formas: con un lote `@ficha-lote` de B1, o con `DOCUMENTO_RECUPERAR_NUMERO_GUIA` seguido de ese lote (fase `capa`; `SIM_OCR` elige el OCR) |

Los valores preliminares de la simulación incluyen datos personales, así que no se publican: quedaron solo en CASA, en `C:\Atlas\pruebas\r493836-20261216\valores_propuestos.json`. Además **no son válidos**, porque el transporte correcto es 0000376565, no 0000376585. No se aplicaron.

## Resultados

- La foto se ingresó por Desktop (720 × 1280, 79 KB, SHA-256 `db85db01…`).
  - Con el proveedor manual falla siempre: las cuatro relecturas focales leen `1-12-2026`.
  - Con RapidOCR normal, o con la fecha cambiada a mano, el documento queda degradado: no aparecen el transporte, el chofer, las patentes ni las horas.
- `@ficha-lote` sobre la fila ERROR: se rechaza, con `numero_guia: vacío` en los 15 cambios.
- `DOCUMENTO_RECUPERAR_NUMERO_GUIA`:
  - con EasyOCR, no puede descargar los modelos;
  - con RapidOCR lee 493836, pero en ese momento la guía ya estaba en el dataset por Mobile (`NUMERO_DE_OTRO_DOCUMENTO`).
