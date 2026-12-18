# P-031 · Fallos de pruebas preexistentes: clasificación (17/12/2026)

Se registran como pendiente independiente. **Ninguno se da por aceptado sólo por ser anterior.**

## Cómo se comprobó que son anteriores

- **Motor.** Las mismas 53 pruebas fallan en tres árboles:
  - `1aa1401`, anterior a P-026 (worktree `C:/Atlas/pruebas/tarjetas13-20261217/base-prep026`);
  - `2e54473`, P-026 fase 1;
  - la rama P-026 + P-028.

  La lista exacta está en `base_fallidos.txt` y los rastreos en `base54_tb.txt`, ambos en `C:/Atlas/pruebas/tarjetas13-20261217/`. Una prueba 54.ª, `test_b1_universal_r7::test_todo_motivo_documental_conocido_tiene_clasificacion_explicita`, sí venía de P-026 fase 1: el motivo `FECHA_EMISION_ILEGIBLE` no estaba clasificado para IA. **Se corrigió** en `atlas_ia/registro_problemas.py`.
- **Desktop.** Fallan las mismas 9 pruebas en `95d47b7` limpio y en la rama P-028, con la misma lista de nombres. Las 19 informadas antes incluían 10 que fallaban sólo porque al worktree le faltaba `node_modules`; con un enlace a las dependencias instaladas, esas 10 pasan.

## Motor: 53 pruebas en 7 clases

| Clase | Pruebas | Causa comprobada | ¿Afecta una función operativa? |
|---|---|---|---|
| A. Entorno | `origen_v3_categoria_sin_candidato`, `r2_3_origen_eliminacion_categoria`, `r2_coherencia_revision_accionable` ×2, `paddle_arranque_seguro` (5) | Leen datos reales de G:, que el arnés P-023 bloquea a propósito, o lanzan Paddle, que el control de aplicaciones de Windows impide (WinError 4551) | No. Son pruebas de regresión sobre datos reales, no ejecutables en aislamiento |
| B. Fixture o arnés obsoleto | `metricas_duracion_reconciliacion` ×2, `reconciliacion_estado_derivado` ×5 («esquema incompatible»: dataset de prueba sin el encabezado oficial vigente); `lease_multiequipo`, `licencia_mobile_pendiente` (forma de diccionario cambiada); `b1_choferes_estado_lote` (lambda sin el parámetro nuevo `guias_objetivo`); `rut_cliente_v1` (orden de columnas); `procesamiento_masivo` ×6 y `trazabilidad_ocr` (los mocks esperan una llamada que hoy sí ocurre) (18) | El código cambió de contrato y la prueba no se actualizó | No según el rastreo, pero estas pruebas no cubren su función mientras sigan rotas |
| C. Cambio deliberado no reflejado en la prueba | `decisiones_pendientes` ×3, `falso_ok_obra_destino_p1` (4) | Bisección: `a5f0d21` (28/09, «exigir anclas completas para truncamientos OCR») dejó de crear `DESTINO_SIN_CONFIRMAR` cuando la guía no tiene DESPACHAR A, porque esa tarjeta no se puede responder. Las pruebas siguen esperando la tarjeta. La bisección se hizo sobre una prueba; las otras 3 comparten el mismo escenario sin DESPACHAR A | No: comportamiento intencional. Esas guías siguen por la ruta y la tarjeta de destino (P-028) |
| D. Defectos ya registrados | `b1_destino_operacional` ×2 y `b1_operador_destino` (P-021, P-022); `m2_origen_mobile_b1_decisiones` (P-020) (4) | Ver sus registros | **Sí.** Ya son pendientes propios |
| E. Posible defecto funcional en Revisión o B1 (investigar) | `chofer_sin_corroborar_resolucion` (no publica `CHOFER_DESCONOCIDO` con catálogo vacío; causa: `280d325`, 24/09, ver «Reclasificación P0»); `reconciliacion_global_r13` y `resolucion_r18` (una `DESTINO_NO_RESUELTO` hermana no se retira sola); `cierre_quirurgico_revisiones` y `registro_direccion_contexto_territorial` (dirección registrada que vuelve vacía); `b1_cierre_casos_p0` (el cierre de una tarjeta no sobrevive a la reconciliación); `resolucion_tarjetas_revision_p0` (texto); `destinos_confirmacion_r34` («CONTEXTO ANTIGUO»); `obra_destino_etiqueta_propietaria_474708`; `expediente_digital_desktop` (`NoneType.lower`) (10) | Causas comprobadas el 17/12 en 5 de 10 (ver «Reclasificación P0») | **Posiblemente sí.** Tocan el requisito 9 de P-028 (ninguna tarjeta desaparece ni se cierra en falso) en caminos que P-028 no cambió: chofer desconocido, retiro de hermanas y persistencia del cierre |
| F. Consultas B1 sin resultados | `consultas_atlas_p0_caso_b` ×4, `eventos_enriquecimiento_dimensiones` ×3, `responder_consulta_atlas` ×2 (9) | Devuelven `SIN_RESULTADOS` o 0. Varias usan ventanas relativas («hoy», 7/30/90 días); la hipótesis es que las fechas de sus fixtures envejecieron. **Sin comprobar** | Posiblemente: si no es la fecha, B1 respondería «no encontré» a consultas válidas |
| G. Custodia en modo rotativo | `cierre_diario_rotativo_p0` ×3 (3) | La guardia de `c3048f5` (`estado_confirmado.py`: «renombrar directorios custodiados no es recuperable») impide la rotación de publicaciones | No hoy: producción está en modo instantáneas (no existe `publicacion_rotativa.json` en G:). **Impide activar el modo rotativo** |

## Reclasificación P0 (17/12, pedido de Javier)

Criterio de Javier: es **P0** dentro de P-031 todo defecto que pueda provocar **pérdida silenciosa de tarjetas, omisión de incidencias o cierres incorrectos**. Cada fallo de las clases E y F se volvió a correr en `2e54473` (base aislada, sin red ni datos reales) para leer la aserción exacta.

| Prueba | Qué pasa de verdad | ¿Pérdida, omisión o cierre incorrecto? | Prioridad |
|---|---|---|---|
| `chofer_sin_corroborar_resolucion` (`CHOFER_DESCONOCIDO`) | **Causa comprobada.** `280d325` (24/09, «Fix P0 (Codex): destino no confirmado…») agregó a `detectar_decisiones_documento` la condición `if choferes and not corroborado and not por_rut`. Con un catálogo de choferes **vacío** no se publica ninguna tarjeta y la fila queda con `CHOFER_SIN_CORROBORAR` sin salida humana. La prueba usa justamente un catálogo vacío. Con un catálogo con un solo chofer distinto, la tarjeta `CHOFER_DESCONOCIDO` **sí** se publica (comprobado). La bisección anterior a `d040bea` (restauración del 23/09) detectó otro fallo: en `d040bea` la tarjeta sí se publica y la prueba cae después, en `reporte_viajes` (`KeyError: fecha_ingesta`), algo ya resuelto. La restauración no es la causa | **Sí, latente.** Omisión silenciosa cuando el catálogo está vacío: **empresa nueva (multiempresa, P-008)**, la primera vez que aparece un chofer desconocido. **Sin efecto real hoy:** el catálogo MBT de G: tiene 34 choferes y el dataset vigente no tiene filas `CHOFER_SIN_CORROBORAR` (lectura del 17/12) | **P0** (antes de dar de alta otra empresa) |
| `b1_cierre_casos_p0` | Tras corregir el folio desde la tarjeta, la `DESTINO_NO_RESUELTO` se retira. La reconciliación de la guía la **vuelve a publicar** | No: la tarjeta reaparece, no se pierde. Es una pregunta repetida | P1 |
| `reconciliacion_global_r13`, `resolucion_r18` | Una `DESTINO_NO_RESUELTO` hermana (472238, 460807) **sigue** en la bandeja después de confirmar la familia | No: es una tarjeta de más, no de menos. Riesgo menor: responderla sobre un contexto ya resuelto | P1 |
| `cierre_quirurgico_revisiones`, `registro_direccion_contexto_territorial` | Al registrar una dirección por `REGISTRAR_DIRECCION` y no obtener ruta, `direccion_entrega` del dataset queda **vacía** (se esperaba «URUGUAY 15» / «LAS VIOLETAS 55»). El destino sí queda confirmado en el catálogo y la tarjeta sigue abierta. Coincide con `280d325`: sólo `RUTA_CALCULADA` publica la dirección operacional | No se cierra en falso ni se pierde la tarjeta. Pero la respuesta humana **no se ve en la fila** mientras no haya ruta, y la tarjeta puede volver a pedirla. **Requiere decisión:** si la dirección confirmada por una persona debe verse aunque no haya ruta | P1 (vigilar) |
| `resolucion_tarjetas_revision_p0`, `destinos_confirmacion_r34`, `obra_destino_etiqueta_propietaria_474708`, `expediente_digital_desktop` | Sin investigar individualmente (redacción, «CONTEXTO ANTIGUO», etiqueta propietaria, `NoneType.lower`) | No evaluado | P1, a investigar |
| F: `consultas_atlas_p0_caso_b` ×4 | **Causa comprobada.** El fixture fija «hoy» en el 21/09/2026 (`_HOY`), y `responder_consulta_atlas` usa el reloj real, sin inyección de fecha. «Ingresadas hoy» compara con el 17/12 y no encuentra nada | No: es una prueba envejecida, no un defecto de consulta | P2 (fijar el reloj en la prueba) |
| F: `eventos_enriquecimiento_dimensiones` ×3, `responder_consulta_atlas` ×2 | Mismo patrón (ventanas 7/30/90 días, «trabajaron»). **Sin comprobar** una por una | Probablemente no | P2, tras comprobarlo |

**Resultado:** un único P0 dentro de P-031, `CHOFER_DESCONOCIDO` con catálogo vacío. Es latente y no afecta a MBT hoy, pero hay que corregirlo antes de dar de alta otra empresa. Arreglo propuesto, **sin desarrollar**: con el catálogo vacío pero legible, publicar `CHOFER_DESCONOCIDO`. Con el catálogo ilegible, seguir sin publicar, pero registrar el motivo para que la falta de tarjeta no quede en silencio.

## Desktop: 9 pruebas, todas por arnés o ruta

| Prueba | Causa | Comprobación |
|---|---|---|
| Orden de exportación MBT ×4 (`exportacion_mbt_orden_vista`) | El sandbox de la prueba no declara `OBSERVACIONES_CANONICAS`, una global que `renderTabla` usa desde `fa2a002` (declarada en `atlas_viajes.html` con `let`) | Con la global añadida al sandbox, **6/6 pasan**: Excel y PDF respetan el orden de pantalla |
| «operaciones … 'en curso'» (`refresco_operacion`) | `conMutacionEnCurso` usa `window`, que el sandbox no define | Con `window: {}`, **pasa**: el contador vuelve a 0 incluso ante un fallo |
| «existen los 3 CLI delgados» | La prueba busca `../Proyecto-Atlas` relativo al worktree | Los 3 archivos existen en `C:/Atlas/Proyecto-Atlas`. Falla sólo fuera del repositorio principal |
| «candidato conserva identidad…» | Espera la versión 1.4.4 del empaquetado | Expectativa de versión, sin efecto en la ejecución |
| «nota adicional inicia colapsada», «ya no existe el selector Tabla/Por chofer» | Expresiones regulares sobre el código fuente que el código ya no tiene | Obsoletas |

## Efecto sobre la certificación de P-026 y P-028

- **El conjunto de fallos no cambió.** La rama no agrega ni quita fallos frente a `1aa1401` (Motor) y `95d47b7` (Desktop). Ver `regresion.md`.
- **Las funciones nuevas tienen pruebas propias que pasan.** Clases C, D, F y G no tocan el código de P-026/P-028.
- **Límite de la certificación (clase E).** Los caminos de la clase E (tarjeta `CHOFER_DESCONOCIDO`, retiro de `DESTINO_NO_RESUELTO` hermanas, persistencia del cierre de tarjeta y la dirección registrada) **no quedan certificados** por esta entrega. La garantía «ninguna tarjeta desaparece ni se cierra en falso» de P-028 vale para las tarjetas de ruta, de documento sin lectura y de destino, que sí tienen pruebas nuevas. No vale todavía para esos caminos.
- **Prioridad de P-031 (actualizada el 17/12):** P0 sólo para `CHOFER_DESCONOCIDO` con catálogo vacío (ver «Reclasificación P0»). El resto es P1 o P2: primero la clase E restante, luego B y C (actualizar pruebas), F (relojes de fixture) y G antes de cualquier activación del modo rotativo.
