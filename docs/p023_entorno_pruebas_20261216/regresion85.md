# Línea base de la suite del Motor (`2b0785a`)

> Corrida de la regresión dirigida de 85 archivos, anterior a las correcciones del arnés descritas en el [informe](README.md) §5. El fallo de `test_aislamiento_perfil_atlas` era del propio arnés y ya está corregido; los otros 10 son los no ambientales de la auditoría.

Generado 2026-12-16T15:36:17 por `scripts/pruebas_aisladas/linea_base.py clasificar`.

**11 fallidas, 0 con error, 1608 aprobadas, 1 omitidas.**

| Categoría | Casos |
|---|---:|
| NO_AMBIENTAL | 11 |

Accesos bloqueados por el arnés durante la corrida: ARCHIVO 5, INSTALACION 4, RED 5.

## Casos

| Prueba | Categoría | Causa conocida | Error |
|---|---|---|---|
| `tests/test_aislamiento_perfil_atlas.py::test_pytest_aisla_coleccion_fallbacks_y_bloquea_mutaciones_absolutas` | NO_AMBIENTAL |  | tests\test_aislamiento_perfil_atlas.py:106: AssertionError |
| `tests/test_b1_cierre_casos_p0.py::test_cierre_de_tarjeta_sobrevive_a_reconciliacion` | NO_AMBIENTAL | C prueba desactualizada (tarjeta de ruta pendiente de destino confirmado) P-017 | tests\test_b1_cierre_casos_p0.py:323: AssertionError |
| `tests/test_b1_destino_operacional.py::test_doble_confirmacion_y_reorden_no_duplican` | NO_AMBIENTAL | D introducido por 2dfb400 (idempotencia / catálogo de plantas) P-021 | tests\test_b1_destino_operacional.py:377: AssertionError |
| `tests/test_b1_destino_operacional.py::test_ruta_que_contradice_la_comuna_queda_pendiente` | NO_AMBIENTAL | D introducido por 2dfb400 (texto) P-022 | tests\test_b1_destino_operacional.py:351: AssertionError |
| `tests/test_m2_origen_mobile_b1_decisiones.py::test_ambiguedad_real_de_origen_desde_mobile_genera_decision_visible` | NO_AMBIENTAL | E defecto probable desde d0f8bf2 P-020 | tests\test_m2_origen_mobile_b1_decisiones.py:164: AssertionError |
| `tests/test_procesamiento_masivo.py::test_descubre_extensiones_permitidas_en_subcarpetas_y_ordena` | NO_AMBIENTAL | C prueba desactualizada (ingesta PDF) P-017 | tests\test_procesamiento_masivo.py:1378: AssertionError |
| `tests/test_procesamiento_masivo.py::test_procesar_archivo_fecha_global_valida_no_dispara_focal` | NO_AMBIENTAL | C prueba desactualizada (bloques OCR para validación geométrica) P-017 | C:\Users\corte\AppData\Local\Programs\Python\Python312\Lib\unittest\mock.py:910: AssertionError |
| `tests/test_procesamiento_masivo.py::test_procesar_archivo_fecha_no_corrige_si_bloques_no_se_cargaron_por_otro_campo` | NO_AMBIENTAL | C prueba desactualizada (bloques OCR para validación geométrica) P-017 | C:\Users\corte\AppData\Local\Programs\Python\Python312\Lib\unittest\mock.py:910: AssertionError |
| `tests/test_procesamiento_masivo.py::test_procesar_archivo_no_reemplaza_valores_lineales_correctos` | NO_AMBIENTAL | C prueba desactualizada (bloques OCR para validación geométrica) P-017 | C:\Users\corte\AppData\Local\Programs\Python\Python312\Lib\unittest\mock.py:910: AssertionError |
| `tests/test_procesamiento_masivo.py::test_procesar_archivo_preserva_chofer_lineal_limpio` | NO_AMBIENTAL | C prueba desactualizada (bloques OCR para validación geométrica) P-017 | C:\Users\corte\AppData\Local\Programs\Python\Python312\Lib\unittest\mock.py:910: AssertionError |
| `tests/test_procesamiento_masivo.py::test_procesar_archivo_sin_proveedor_usa_easyocr_directo_como_antes` | NO_AMBIENTAL | C prueba desactualizada (bloques OCR para validación geométrica) P-017 | C:\Users\corte\AppData\Local\Programs\Python\Python312\Lib\unittest\mock.py:910: AssertionError |
