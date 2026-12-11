# P0 11/12/2026: material ausente o incompleto en guías Mobile

Rama `fix/material-mobile-20261211` sobre el Motor CASA 98aaf4c. **Sin instalar.**

## Caso

Guía 493386 (envío Mobile 69efdc62, EBEMA SA, transporte 0000375724), recibida el 11/12 a las 08:58.
- La imagen original dice «ALAMBRON 5,5MM AZA 1006 (N)».
- En el dataset quedó «ALAMBRON», con `indicador_revision` OK.
- La ficha del envío Mobile muestra el material vacío y `MATERIAL_AUSENTE`.

## Cadena reconstruida (trazas reales)

1. **Ingesta, 11:58 UTC.** RapidOCR leyó la fila completa: `ALAMBRON5,5MMAZA 1006(N)`.
   - `extraer_descripcion_material` no separa la familia del diámetro. La regla de 41006f2 sólo admite un diámetro entero seguido de no-letra o de `SAE`; aquí el diámetro es decimal y la marca AZA va pegada.
   - Se descarta la partida → `MATERIAL_AUSENTE`.
2. **Recuperación automática, 12:08 UTC.** Relee la imagen completa con el mismo resultado y pasa a la relectura focal.
3. **Relectura focal, 12:09 UTC.**
   - En el recorte, RapidOCR entregó la fila palabra por palabra: `ALAMBRON`, `5,5MM`, `AZA`, `1006`, `(N)`.
   - El extractor conserva sólo la línea `ALAMBRON`. Las cuatro variantes coinciden en eso, así que el consenso la publica como RECUPERADO.
   - Se quita `MATERIAL_AUSENTE` y la guía queda OK con un material incompleto.

## Mobile y Desktop

Se procesó la misma imagen con RapidOCR por la vía Mobile (`mobile/<envío>/original.jpg`) y por la vía Desktop (`entradas/lote/493386.jpeg`), en un directorio aislado y sin red. El resultado es idéntico: el canal no influye.

## ¿Regresión?

No hay regresión de código. El extractor de octubre, el de 2c5181c~1, el de 41006f2~1, el de 41006f2 y el de 98aaf4c devuelven todos vacío con esta traza. El runtime de RapidOCR (rapidocr_onnxruntime 1.4.4) no cambia desde el 21/10.

Es una variante de lectura OCR no cubierta. Ya ocurrió en 492162 (25/11, «ALAMBRON7,5MMAZA»), que hoy está corregida en el dataset. La relectura focal truncada es un defecto preexistente desde su creación: 482341, 482342, 482953, 482995, 483576, 484945, 488503.

## Corrección

- **`procesamiento_masivo.extraer_descripcion_material`.** `ALAMBRON` pegado a un diámetro (entero o decimal) seguido de `MM` se separa con un espacio. El resto queda como lo leyó el OCR, con la misma forma `ALAMBRON 5,5MMAZA 1006(N)` ya publicada en 492900.
- **`revalidacion_documental._material_desde_descripcion_focal`.** El consenso focal se abstiene en dos casos:
  - `LECTURA_FOCAL_FRAGMENTADA`: entre una línea de material y el cierre «Coladas» (o la partida siguiente) quedan restos que el extractor descartó. Se toleran «(N)» suelto y números sueltos.
  - `LECTURA_FOCAL_FAMILIA_SIN_DETALLE`: alguna partida consensuada es sólo la familia (HORMIGON, ALAMBRON, B HORMIGON…).

  La abstención conserva `MATERIAL_AUSENTE`: la guía queda para revisión humana y no se inventa material. La traza focal registra lo leído.

## Validación

- **Pruebas nuevas:** `tests/test_material_mobile_alambron_493386.py`, con líneas OCR reales de 493386 y lecturas focales reales de 482341/483576/484945/488503/493386 y de 474993/483552/484293.
- **Barrido del extractor** sobre las 614 trazas OCR reales: cambian sólo 493386 (vacío → `ALAMBRON 5,5MMAZA 1006(N)`) y 492162 (vacío → `ALAMBRON 7,5MMAZA1006(N)`, ya corregida a mano).
- **Regla focal** sobre las 37 trazas focales reales: rechaza las 8 recuperaciones truncadas y conserva la única legítima (474993).
- **OCR real (RapidOCR) sobre imágenes reales:**
  - 493386 recupera la fila completa por las vías Mobile y Desktop.
  - Las 12 guías Mobile recientes ya correctas (493197 a 493406, 488925) conservan su material idéntico.
  - Recuperación focal simulada en una raíz copiada:

    | Guía | Base | Rama |
    |---|---|---|
    | 493386 | «ALAMBRON» (reproduce producción) | fila completa sin focal |
    | 484945 | «HORMIGON» | abstención |
    | 483576 | «B HORMIGON 25MM» | abstención |

- **Regresión del subconjunto** (130 archivos de material, focal, extractor, procesamiento, Mobile, revalidación, recuperación, OCR y traza, sin las pruebas que lanzan pip):

  | Árbol | Aprobadas | Fallas |
  |---|---|---|
  | Rama | 1881 | 16 |
  | Control 98aaf4c | 1844 | 17 |

  Las 16 de la rama son preexistentes. La falla extra del control es la intermitente conocida `test_mobile_historial_por_lote`.

Scripts de diagnóstico y simulación (fuera del repositorio): `C:/Atlas/pruebas/material-mobile-20261211`.
- `compara.py`: vía Mobile contra vía Desktop.
- `lote_real.py`: OCR real sobre imágenes.
- `sim_focal.py`: recuperación sobre una raíz copiada.
- `barrido.py`: extractor base contra rama sobre las trazas.
- `eval_fragmento.py`: regla focal sobre las trazas focales.

## Guías a recuperar (no se modificó ningún dato real)

| Guía | Canal | Dataset hoy | Imagen original |
|---|---|---|---|
| 493386 | Mobile 69efdc62 | `ALAMBRON` (OK) | ALAMBRON 5,5MM AZA 1006 (N) |
| 484945 | Mobile 63c9d308 | `HORMIGON` (OK) | B HORMIGON 8MM 6M A630-420H (N) |
| 483576 | Mobile 94a1fd62 | `B HORMIGON 25MM` (OK) | B HORMIGON 25MM 9M A630-420H (N) \| B HORMIGON 22MM 9M A630-420H (N) |
| 482506 | Desktop | `ALAMBRON` (OK) | traza: `ALAMBRON` / `11,5MM AZA 1006 (N)` en dos líneas (defecto del OCR completo, no corregido aquí) |

Las filas existentes no se reprocesan solas: la versión de la capacidad MATERIAL no se sube. La acción «Recuperar material» exige `MATERIAL_AUSENTE`, así que estas filas, que hoy están en OK con texto, requieren una corrección de material por B1 o una recuperación dirigida.

## Residual conocido

`extraer_descripcion_material` sobre el OCR completo sigue aceptando una familia sola cuando el OCR parte la fila en dos líneas (482506, Desktop, 19/10). No se tocó para no ampliar el alcance.
