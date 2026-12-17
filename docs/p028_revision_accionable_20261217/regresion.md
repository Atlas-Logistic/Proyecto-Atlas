# Regresión Motor P-026 fase 2 + P-028 (17/12/2026)

## Resultado

```
53 failed, 9101 passed, 3 skipped, 2 deselected, 1 error, 5 subtests passed in 1679.68s
```

- **53 fallos.** Son exactamente los 53 de la base anterior a P-026 (`1aa1401`), sin ninguno nuevo. Clasificación en [fallos_preexistentes.md](fallos_preexistentes.md) (P-031).
- **1 error de recolección.** `tests/test_consultas_atlas_e2e.py` lee datos reales de G:, que el arnés P-023 bloquea. Se reproduce igual en `1aa1401`; es el error de recolección que la línea base de P-017 ya registraba.
- **Ya no falla.** `test_b1_universal_r7::test_todo_motivo_documental_conocido_tiene_clasificacion_explicita` venía de P-026 fase 1 (`FECHA_EMISION_ILEGIBLE` sin clasificación IA) y quedó corregido.

## Comando

Se ejecutó en el worktree `C:/Atlas/pruebas/p026-ocr-revision-20261217/motor`, con el venv de pruebas P-023:

```
env -u ATLAS_CLOUD_MOTOR_TOKEN HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 \
    NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost \
  python -m pytest tests -q -p no:cacheprovider --continue-on-collection-errors \
    --ignore=tests/test_paddle_runtime.py --ignore=tests/test_ocr_provider.py \
    --deselect tests/test_mobile_guias_v1.py::test_e2e_http_real_con_procesamiento_automatico_y_reintento_sin_duplicar \
    --deselect tests/test_expediente_digital_desktop.py::test_escritor_custodia_el_original
```

- **Los ignorados y deseleccionados** lanzan un `pip install` real de Paddle y quedan colgados, tanto en la base como aquí.
- **`NO_PROXY` es necesario.** Una primera corrida sin él dio 35 fallos falsos en las pruebas con servidor HTTP local (Mobile, descarga de objetos): el proxy de bloqueo también desviaba `127.0.0.1`. Esas 110 pruebas pasan con el localhost excluido.

## Lo que la primera corrida sí detectó, y se corrigió

5 fallos reales de esta rama:

1. **`test_b1_error_documental_patente::test_ambigua_o_incompatible_no_prepara`** y **`test_edicion_ficha_b1::test_lenguaje_natural_no_interpreta_formas_ambiguas_o_compuestas`**.
   - La forma declarativa nueva «la patente de la rampla de la guía N es X» se estaba interpretando, y es ambigua con el error documental AZA.
   - **Corrección:** se quitó la forma declarativa. «Carro» y «semirremolque» quedan como sinónimos de rampla en la forma imperativa y en la tarjeta. La protección existente se conserva.
2. **`test_b1_revision_tarjetas`** (3 casos). La tarjeta de peso debía rechazar «el cliente es …», «la rampla es …» y «corrige la rampla de la guía … a …». El requisito 1 de P-028 cambió esa regla a propósito: una tarjeta admite otro dato nombrado de la **misma** guía, con vista previa y confirmación.
   - Las pruebas se actualizaron a la regla nueva.
   - Se agregó `test_otro_dato_desde_la_tarjeta_pasa_por_vista_previa_y_no_cierra_en_falso`: vista previa, mensaje de que la tarjeta sólo se cierra si su problema queda resuelto, y nada escrito al cancelar.
   - Siguen rechazados el texto libre y las instrucciones de otra guía.

Tras corregir, las suites afectadas dan 160/160 (`test_b1_revision_tarjetas`, `test_p028_ubicar_destino`, `test_b1_error_documental_patente`, `test_edicion_ficha_b1`, `test_b1_patente_tipo_vehiculo` y `test_b1_operador`) antes de la corrida final.

## Desktop

Rama `feat/p028-revision-accionable-20261217` (`da177e7`), `node --test test/*.test.js`: **1740 pruebas y 9 fallos**. Son los mismos 9 nombres que en `95d47b7` limpio, todos de arnés o de ruta (ver P-031).
