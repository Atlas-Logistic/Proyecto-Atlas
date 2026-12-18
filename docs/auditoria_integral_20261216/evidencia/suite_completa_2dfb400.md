# Suite completa del Motor en `2dfb400` (auditoría 16/12/2026)

**Resultado: 244 fallidas, 8882 aprobadas, 3 omitidas, en 43 min 35 s.**

Se ejecutó `python -m pytest tests -q` en el worktree de auditoría, con `ATLAS_DATA_DIR` apuntando a una carpeta vacía y temporal (fuera de `G:`).

- Durante la corrida una prueba lanzó un `pip install paddlepaddle==3.3.1` real. Ese proceso hijo (PID 6616) se detuvo.
- La lista nominal de las 244 fallidas está en [`fallos_suite_completa_2dfb400.tsv`](fallos_suite_completa_2dfb400.tsv).

## Clasificación por firma del error

La clasificación se hizo automáticamente, leyendo el mensaje y la traza de cada caso en el JUnit XML. No se depuró caso por caso. La causa raíz sólo está comprobada para los 26 de la regresión de 85 archivos (ver [`../DIAGNOSTICO_26_FALLOS_REGRESION.md`](../DIAGNOSTICO_26_FALLOS_REGRESION.md)).

| Firma | Casos | Interpretación | Tipo |
|---|---:|---|---|
| A. Subproceso con código 77 (compuerta de identidad) | 124 | El hijo no hereda la carpeta temporal de la prueba: `conftest` retira `ATLAS_DATA_DIR`, el hijo autodetecta `G:\Mi unidad\Atlas` y la compuerta `exigir_identidad` lo detiene. Afecta sobre todo a `exclusion_local_bloqueo` (51) y `exclusion_local` (11). | Entorno/arnés: el equipo tiene identidad exigida |
| B. Ruta larga (`WinError 3`) | 11 | `shutil.copy2` en `_respaldar` falla con rutas de más de 260 caracteres (`LongPathsEnabled=0`). | Entorno (rutas del temporal de pytest) |
| C. Mock de bloques OCR | 6 | `procesamiento_masivo`: el doble de prueba no coincide con la firma actual. | Prueba desactualizada |
| F. Paddle/pip | 6 | Pruebas que instalan o arrancan Paddle real. | Entorno/red |
| P. Permiso | 1 | `lease_multiequipo`. | Entorno |
| Z. Aserción u otro | 96 | Detalle en la tabla siguiente. | Mixto |

Desglose secundario de los 96 Z (más 1 P), según el texto de la falla:

| Subfirma | Casos | Lectura |
|---|---:|---|
| `lote_B1_fallido` | 28 | El lote B1 termina con estado fallido. En los casos reproducidos, la causa fue la ruta larga de `_respaldar` (firma B) envuelta por la transacción del lote. Es probable que la mayoría sea la misma causa, pero no se comprobó uno por uno. |
| `tiempo` | 6 | Pruebas sensibles a la fecha u hora («ingresado hoy», ventanas de 7/30/90 días). |
| `rechazo_accion` | 3 | `PRECONDICION_FALLIDA`. Incluye `doble_confirmacion_y_reorden`, que pasa en `2aa84d7` y por lo tanto fue introducido en `2dfb400`. |
| `json_vacio` | 2 | La CLI de consulta no devuelve JSON. Es probable que se trate del subproceso detenido por la compuerta. |
| `subproceso_codigo` | 1 | `coexistencia_desktop_pull`. |
| otro | 57 | Sin firma reconocible. Incluye `atomicidad_lote_b1` (11), `reconciliacion_estado_derivado` (5), `consultas_atlas_e2e` (4), `escritor_global_cierre` (2), `m2_origen_mobile` y `cierre_tarjeta` (diagnosticados en el documento de los 26). |

## Conclusión operativa

- **Alrededor de 141 de los 244 fallos (A + B + F + P) se deben al equipo de prueba, no al código.** El arnés no aísla los subprocesos de la identidad exigida de OFICINA, y Windows tiene deshabilitadas las rutas largas. Con esos fallos la suite pierde valor como compuerta: un fallo real queda oculto entre ellos (riesgo R5 del inventario).
- Los casos con causa comprobada como defecto o cambio de comportamiento son los del documento de los 26: `d0f8bf2` para M2, y `doble_confirmacion` y `ruta_contradice_comuna` introducidos en `2dfb400`.
- **Lo restante (unos 100 casos Z) queda «sin evidencia suficiente»** para separar un defecto real de un efecto del entorno. Se recomienda repetir la suite con `LongPathsEnabled=1` o un `--basetemp` corto, y con subprocesos que hereden `ATLAS_DATA_DIR`, antes de atribuir defectos.
