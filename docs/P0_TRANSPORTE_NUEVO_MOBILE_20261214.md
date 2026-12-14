# P0 — Guía Mobile de un transporte nuevo, omitida del reporte (14/12/2026)

## Caso real

| Dato | Valor |
|---|---|
| Guía | 493585 |
| Chofer | RODRIGO NAHUELÑIR (15454297-3), envío Mobile `f43c4caf-9e40-4a4d-822f-48368c4b024e` |
| Recepción | 14/12/2026 12:59 (local) |
| Transporte impreso | **0000376322** (tinta tenue; verificado en `original.jpg`) |
| Lectura OCR | transporte «No encontrado» → `TRANSPORTE_AUSENTE`, envío `REQUIERE_REVISION` |

La fila del documento existía en el dataset y la foto estaba conservada, pero al no tener transporte la guía figuraba solo en
`documentos_sin_transporte.csv`, fuera de `viajes.csv`. En Revisión, «Confirmar viaje» con 0000376322 respondía
«El transporte indicado no existe en la operación vigente».

## Causa

`resolver_envio_mobile.resolver` exigía que el transporte ya existiera en alguna fila del dataset. Era razonable cuando la
confirmación solo marcaba el envío. Desde 48d6096 (26/11) la confirmación incorpora el documento por el canal oficial
(`DOCUMENTO_CORREGIR_CAMPO numero_transporte`), y ese canal acepta un transporte sin guías: crea el viaje. El filtro previo
bloqueaba justo el caso del primer documento de un transporte, el más frecuente cuando el OCR no lee el número.

Además, la propia corrección reconcilia los envíos Mobile de la guía y puede dejar el envío en `ASOCIADO` antes de que
`resolver` escriba la asociación manual. `resolver` lo interpretaba como un cambio ajeno y respondía «El envío ya no está
pendiente de revisión» aunque la corrección se había aplicado (también con transportes existentes desde 48d6096).

## Corrección (`resolver_envio_mobile.py`)

`validar_transporte_destino` decide antes de escribir nada:

- **Transporte nuevo (sin guías en la operación):** se acepta si el número tiene el formato AZA de 10 dígitos (no
  `0000000000`) y el envío tiene documento leído en el dataset. La corrección oficial crea el viaje. Sin documento se
  rechaza: no hay guía que incorporar y la asociación no crearía nada.
- **Duplicados:** si la misma guía ya está en otro documento con transporte válido, se rechaza (nuevo o existente).
- **Asociación incorrecta:** si el transporte existe y su viaje es de otro chofer (RUT) o de otra fecha de emisión, se
  rechaza con ambos datos a la vista.
- Se conservan las reglas de 48d6096: nunca se mueve en silencio una guía que ya tiene otro transporte válido; si el canal
  oficial rechaza, el envío sigue pendiente y nada cambia.
- Si el envío pasó a `ASOCIADO` por la reconciliación de esta misma corrección, se completa el registro
  `ASOCIADO_MANUALMENTE` (con `transporte_nuevo`); cualquier otro cambio de estado se sigue rechazando.

Desktop no cambia: ya enviaba el número escrito en la tarjeta y muestra el mensaje del Motor.

## Validación

- `tests/test_resolver_envio_mobile_documento.py`: 19 pruebas (viaje nuevo, espacios, formatos no confiables, sin documento,
  duplicado, otro chofer, otra fecha, mismo chofer/fecha, reasociación por la propia corrección, cambio ajeno de estado).
- Simulación sobre copia real de CASA (`scripts/simular_confirmacion.py` del caso, sin token Cloud, escritor simulado):
  - código instalado `cee17d7`: reproduce el rechazo, nada cambia;
  - corregido: `ok`, 1 fila cambiada (transporte, indicador OK, sin `TRANSPORTE_AUSENTE`), viajes 804 → 805, nuevo viaje
    0000376322 · 14-12-2026 · CONFIRMADO · NAHUELÑIR · SB6486/JF4288 · ARMACERO MATCO SA · 5,0564 km; ningún otro viaje
    cambia salvo `fecha_creacion`; 493585 sale de `documentos_sin_transporte.csv`; sin tarjetas nuevas; raíz real intacta;
  - protecciones con 492111: 0000372555 (SALOMÓN PIZARRO) rechazado por otro chofer; «372539» rechazado por formato.

## Barrido de otros envíos

De 508 envíos, solo dos tienen documento en el dataset y transporte inválido, y por tanto faltan en `viajes.csv`:

- **493585** (este caso): recuperable con 0000376322.
- **492111** (envío `7cf1228c`, NAHUELÑIR, 24/11): el original se lee «0000372 53?», con los dos últimos dígitos
  ilegibles (9 o 7). Ninguno de los candidatos existe en la operación. Requiere que una persona confirme el número en el
  papel; Atlas no lo deduce.

Los otros 28 envíos pendientes ya tienen transporte válido en su fila o no tienen documento (foto ilegible): otra causa.
