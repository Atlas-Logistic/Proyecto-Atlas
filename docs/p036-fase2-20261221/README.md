# Certificación P0-20261221-8D378D7 · P-036 fase 2: Revisión y B1 sin suposiciones

**Autorizada para CASA** (Javier, 18/12/2026), con su ventana y su confirmación. OFICINA y Cloud no están autorizados. **P-036 no se cierra** hasta la validación de Javier en Desktop.

| | Base = retorno (P0-20261220-A106831) | Destino |
|---|---|---|
| Motor | `a1068315d24f4695139b123cb2d733262152ebe4` · `entrega/p0-invisibles-20261220/motor` | `8d378d7` · `entrega/p036-fase2-20261221/motor` |
| Desktop | `2b72f68` · ASAR `e9f14749…` · puente `36b58bd4…` | `c104a0e` · ASAR `a57709f4…` · mismo puente |
| ZIP | `desktop-2b72f68-e9f14749.zip` · `f412646f…` (Drive `2026-12-20/`) | `desktop-c104a0e-a57709f4.zip` · `19d53e9e…` (Drive `2026-12-21/`) |
| Kit | `kit/p0-invisibles-20261220` · `b747a79` | `kit/p036-fase2-20261221` · `a0d5505` |

Manifiesto: `manifiesto.json` · sha256 `8406394aab23f792182e760a0064d5ab0adb156b0dcc95922880bf221a2106eb`, registrado en `atlas_core/distribucion.CERTIFICADOS`. Drive `2026-12-21/`: manifiesto `1tfwrvOJA70J5h1efJfPA7_or_poL3Z6t`, ZIP `1hqlbmNzMVh0e13JEBFcUuFx_i8El9psV`, kit `16KM6J3PYWRRCiKInR6M7elmBZQR5HnfL` (`689c7234…`), bundle `13J_0JFfcpkR9oNz5ZU9mK5ePD7czkU1S` (`31fe898c…`) y `SHA256SUMS.txt`. Todos verificados por descarga. Prueba: `tests/test_certificado_p036_fase2_20261221.py`.

## 1. Arquitectura revisada antes de desarrollar

Revisión resuelve cada tarjeta por dos caminos que ya existían:

- los botones clásicos, a través de `aplicacion_decisiones`;
- B1 (`@revision:<id>`), a través de `acciones_operacionales`, con vista previa, «sí», ledger `decisiones_aplicadas.json` y auditoría.

**No se creó ningún sistema paralelo:**

| Requisito | Mecanismo existente reutilizado |
|---|---|
| 1, 2 | `visibilidad_documentos` publica **una** tarjeta por discrepancia: un componente conexo de guías correlativas que se contradicen. La tarjeta lleva `documentos_involucrados`. B1 cambia la vista a la guía nombrada (mismo `decision_id`) y usa las acciones de siempre. La regeneración con alcance (`reconciliar_bandeja_decisiones`, `regenerar_decisiones_persistidas`) amplía el alcance a las guías de la misma tarjeta. |
| 2 | `DOCUMENTO_CONFIRMAR_LECTURA` acepta varias guías y registra una entrada de ledger por guía, con `confirmacion_conjunta`. |
| 3 | `investigacion_documental`, el registro reversible que la bandeja, la regeneración y las acciones ya respetaban. Se agrega la clase `EXCLUIDA_DE_OPERACION` y las acciones `DOCUMENTO_EXCLUIR_OPERACION` / `DOCUMENTO_REINCORPORAR_OPERACION`, con ledger. |
| 4 | `DOCUMENTO_CORREGIR_NUMERO_GUIA`. Traslada las tarjetas de visibilidad del mismo archivo, y las demás tarjetas pendientes conservan su protección. |
| 5 | Acción `DOCUMENTO_ESPERA_INFORMACION_EXTERNA` con ledger. Registra la incidencia `TRANSPORTE_AUSENTE_DOCUMENTAL` del catálogo de incidencias. |
| 6 | `sugerencias_transporte`: pesos, nivel, detalle, y el conflicto con la lectura OCR. |
| 10 | El lote atómico de la ficha B1 (`edicion_ficha_b1.previsualizar_cambios` / `confirmar_lote`): una vista previa, todo o nada. |

## 2. Certificación sobre copias aisladas con los casos reales

**Copias.**
- `maestra_actual`: copia de `C:\AtlasTrabajo\Atlas` de las 16:51, con la discrepancia 482263/482264 todavía abierta.
- `maestra_fase2`: copia de las 18:34, tomada sin bloqueos de escritura activos y con huellas estables antes y después.
- Una primera copia de las 18:27 se descartó porque se tomó con un bloqueo de escritura real activo.

**Programas.** Los mismos que usa Desktop:
- `b1_consulta_cli`, a través de `src/consulta_python.py`;
- `b1_operador_cli`, por el canal `desktop_operacion_cli.py` (vista previa sin turno y turno);
- la fase PULL `visibilidad_documentos`.

**Aislamiento.** Sin token Cloud, sin red y con `ATLAS_DATA_DIR` en una carpeta vacía. El usuario de los turnos es `CERTIFICACION_COPIA`: **ninguna decisión queda a nombre de Javier.** Script: `certificacion/cert_fase2.py`.

| Escenario | Resultado |
|---|---|
| A · 482263/482264 (16:51) | **Una** tarjeta, anclada en 482263, con las dos guías. «la fecha de emisión de la guía 482264 es 14-10-2026» → vista previa de **482264** → «sí» → EJECUTADA. 482263 no cambia. La tarjeta se retira y el PULL no la reabre. |
| B · «ambas son correctas» | «es correcto» sin guía → ACLARACIÓN («indica cuál… o ambas son correctas»). «ambas son correctas, la diferencia es legítima» → vista previa → «sí» → 2 entradas `DOCUMENTO_CONFIRMAR_LECTURA` con `confirmacion_conjunta`. Dataset sin cambios, tarjeta cerrada, el PULL no la reabre. |
| C · PULL sobre el estado vigente | FIN 0. Solo cambia la bandeja (dataset, ledger, eventos, estado, catálogos y reportes idénticos): 21 decisiones en 19 casos, porque 475723/475724 pasa de 2 tarjetas a 1. Un segundo ciclo da los mismos ids. |
| D · 475723/475724 | «la guía 475723 es correcta» → la tarjeta sigue, con 475724 sin respaldo. Un dato sin guía → ACLARACIÓN «esta tarjeta reúne las guías 475723, 475724…», también en varios datos, y las filas no cambian. Con la guía nombrada, «la fecha de emisión de la guía 475724 es …; el peso de la guía 475724 es …» da **una** vista previa (lote) → «sí» → la tarjeta se cierra. |
| E · 82187 → 482187 | «el folio es 482187» → EJECUTADA. La tarjeta se traslada a 482187 y 82187 desaparece. |
| F · 484649 sin transporte impreso | «no tiene transporte impreso, pendiente de información externa; se consulta a la obra» → EJECUTADA, con ledger e incidencia `TRANSPORTE_AUSENTE_DOCUMENTAL`. La tarjeta sigue, marcada en espera, y no se inventa ningún transporte. «ya no espera información externa» → EJECUTADA. En 480728 (OCR «000036042»), la misma frase se RECHAZA: es un error de lectura. |
| G · 472126 histórica | Sin motivo → RECHAZADA. Con motivo → EJECUTADA: retención `EXCLUIDA_DE_OPERACION` y ledger. La tarjeta sale y el PULL no la reabre. «muestra las guías excluidas» → 1. «reincorpora la guía 472126» → EJECUTADA y la tarjeta vuelve. Excluir 475723, que está en el viaje 0000363522, se RECHAZA. Dataset sin cambios. |
| Sugerencias reales | 472126, 480728 y 484649: todas las sugerencias son DUDOSAS, con «A favor» (chofer, patente, cliente) y «En contra» (la fecha del viaje y, en 480728, la lectura OCR «000036042»). 482813 y 492111: una POSIBLE en primer lugar y las demás DUDOSAS. Ninguna se aplica sola. |
| Invariante y 377119 | **0 guías sin representación** en todos los escenarios: las excluidas cuentan como representadas por su registro. 377119 es idéntico a la copia maestra en todos. |

**Hallazgos de la certificación, corregidos en `8d378d7`.**
1. En una tarjeta de varias guías, un dato sin guía se aplicaba a la titular. Era el mismo defecto de 482263/482264, ahora por texto libre. Ahora pide indicar la guía.
2. «…información externa; motivo» se tomaba como varios datos por el «;».

**Desktop visual.** Electron sobre el ASAR candidato, con las bandejas reales publicadas por el Motor nuevo.
- El encabezado dice «Guías 482263 · 482264», sin «Fecha guardada» de la titular. Cada guía tiene su «Ver guía original» y sus botones.
- Los atajos solo rellenan B1 (`enviados: []`).
- La cabecera muestra «19 casos · 21 decisiones pendientes…».
- Hallazgo: el encabezado anclado en la titular se corrigió en `c104a0e`.

## 3. Protecciones de infraestructura y correcciones anteriores

**Motor.** El diff `a106831..8d378d7` toca solo:
- `atlas_core/`: `visibilidad_documentos`, `sugerencias_transporte`, `b1_operador`, `acciones_operacionales`, `investigacion_documental`, `consulta_revisiones_b1`, `decisiones_pendientes` y `revalidacion_documental`;
- sus pruebas.

No toca `scripts/`, `actualizar_atlas.py`, el canal, `control_actualizacion`, `distribucion`, `aislamiento_empresas`, `estado_confirmado`, `lector_drive`, `numero_transporte`, `integridad_viaje`, `registro_eventos_operacionales` ni `transaccion_lote`.

**Desktop.** Solo cambian `src/atlas_viajes.html` y `src/decisiones_pendientes_ui.js`. El conjunto de entradas del ASAR es idéntico al de E9F14749, el puente no cambia y los 5 archivos reservados quedan intactos.

**Kit.** Derivado de `b747a79` con sustituciones verificadas. Conserva:
- el sello del par;
- la guardia de kits;
- la prueba de arranque por el acceso directo oficial;
- la custodia y el diario 9145;
- el respaldo;
- la recuperación a la base exacta.

La compuerta del Motor agrega las marcas de la fase 2.

| Validación | Resultado |
|---|---|
| Pruebas P-036 (fases 1 y 2) + edición de ficha | 84 aprobadas. |
| Suites Motor relacionadas (82 archivos) | 1599 aprobadas, 14 fallos, **los 14 también fallan en `a106831`**. |
| Regresión completa del Motor (P-023) | 9.571 aprobadas, 55 fallos y 1 error. Contra `linea_base_2dfb400.json`: **1 nuevo**, 0 resueltos, 0 cambios de categoría. El nuevo es `test_mobile_historial_por_lote::test_hermano_que_converge_en_la_misma_pasada_cuenta_para_los_siguientes`, un fallo intermitente anterior al cambio. `mobile.py` y la prueba no están en el diff. En aislamiento falla 1/15 en el destino y **2/30 en la base `a106831`**. Causa: `historial()` ordena solo por `recibido_en`, y los empates siguen el orden del listado de carpetas (uuid). El `test_alta_empresa_proceso` intermitente de la fase 1 pasa. |
| Desktop (`node --test`) | Los mismos 9 fallos que la base. Un décimo fallo (`contadores_viajes_accionables`) venía de un CRLF perdido en la copia de trabajo, no en el contenido versionado; con la copia restaurada desde git pasa. |
| `validar.ps1` (18/12, Desktop real cerrado) | **CASA 76/76 y OFICINA 76/76**, en mundos sintéticos aislados. La instalación real queda intacta. Evidencia en `evidencia/` del kit. El ensayo del Cloud con el descriptor anterior tiene dos pasos. Sin aprobación local, el Motor rechaza el descriptor en la compuerta de certificado: el certificado A106831 no está en la historia de 8d378d7. Con el certificado anclado en `refs/atlas/certificados`, lo rechaza el control de retroceso (merge-base). Hubo dos corridas fallidas antes de las definitivas, documentadas en el LEEME del kit: la del ensayo anterior y una en que explorer no lanzó el acceso directo. |
| `validar_candidato` (GitHub real; Drive con copias verificadas por descarga) | **VALIDADA**, manifiesto remoto VERIFICADO. Paquete sellado `1accd880…`, Motor `8d378d7`. |
| Certificados (`test_certificado*`, `test_distribucion*`) | 65 aprobadas. |

## 4. Pendiente

- Instalación en CASA (Desktop cerrado, ventana y confirmación de Javier), PULL con FIN 0 y validación de Javier en Desktop.
- Lo que decide Javier: las tarjetas vigentes, entre ellas 475723/475724, las históricas y 480728/484649. El kit no corrige ningún dato.
