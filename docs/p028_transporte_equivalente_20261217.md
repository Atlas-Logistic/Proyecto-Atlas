# P-028 · Transporte con y sin ceros iniciales (guía 493929), 17/12/2026

Estado: **desarrollado, probado y certificado en entorno aislado (código definitivo, ver «Validación»). No instalado ni activado.**
No se modificó ningún dato operativo.

## Caso real

- 493929 llegó por Mobile a las 14:31 (envío `73acea3a`, chofer ANDRES TORRES). La foto está degradada y el OCR no leyó el transporte («No encontrado»).
- Su guía hermana, 493928 (envío `e036a6bb`, mismo chofer, mismo destino CAMINO LO RUIZ 2901, RENCA), ya está en el viaje **0000377119**. Javier la corrigió completa desde la ficha B1 a las 14:44.
- En Revisión → «Guías móviles sin asociación», Javier escribió **377119** y pulsó «Confirmar viaje».

## Causa del rechazo

`resolver_envio_mobile.validar_transporte_destino` comparaba el texto escrito con el del dataset carácter por carácter:

1. «377119» ≠ «0000377119», así que concluía «no existe en la operación vigente».
2. Por eso trataba el número como transporte nuevo, y uno nuevo exigía `\d{10}`: se rechazaba «por no tener diez dígitos».

La misma regla literal estaba en B1 (`b1_operador`, «exactamente 10 dígitos… No completo ni quito ceros»), en la asociación automática Mobile, en la consulta B1 por transporte y en la consolidación de viajes.

Comprobación sobre el dataset real, en sólo lectura y con la función pura (antes del cierre):

| Código | «377119» | «0000377119» |
|---|---|---|
| Instalado 2dfb400 | RECHAZO | aceptado (viaje existente) |
| Esta rama | aceptado (viaje existente) | aceptado (viaje existente) |

**Hoy, sin instalar nada, escribir 0000377119 en la tarjeta ya une 493929 al viaje.**

## El diario de recuperación «abierto en Cloud»

- **Qué es:** `.atlas_custodia/diarios/pc-b7804417-…/9145.json`, del escritor CASA, época 9145. Es el mismo diario del incidente del 02/12 (guía 488781, 503 de R2).
- **Estado:** está en `cache/estado_confirmado/diarios_en_revision.json` como `permanente`, con el bloqueo `CONTENIDO_NO_CUSTODIADO` (`operacion/actual`, `catalogos_privados/registro_relaciones_diario`). Cada ciclo PULL lo informa en `recuperacion_turnos.en_revision` y lo omite. Comprobado otra vez a las 15:34 del 17/12: el manifiesto Cloud v4463 tiene un único diario (este, huella `8874c525…`, la misma del 16/12) y el ciclo PULL de las 15:34 terminó con código 0.
- **Impacto:** ninguno en datos ni en el rechazo. Ni B1 ni las tarjetas lo consultan. No es nuevo ni se relaciona con 493929.
- **Por qué apareció en la tarjeta:**
  - `EstadoConfirmado` registra en cada turno el aviso `log.warning("Estado confirmado: %d diario(s) de recuperación abiertos en Cloud: %s")`.
  - `desktop_operacion_cli` no configuraba el logging, así que el aviso salía a stderr por el manejador de último recurso de Python.
  - Desktop (`src/operacion_desktop.js`) muestra el stderr completo cuando el Motor falla. La tarjeta mostró así la línea técnica, con la ruta y el `.json`, seguida del rechazo real.
- **Decisión pendiente (no técnica):** cerrar ese diario exige revisar el contenido no custodiado del 02/12. Queda fuera de este cambio y no se tocó.

## «Estado confirmado» frente al rechazo

No hay contradicción en los datos. «Estado confirmado:» es el prefijo de un mensaje técnico del módulo de custodia (`estado_confirmado.py`): significa que la copia local coincidía con la última versión confirmada en Cloud al iniciar el turno. No se refiere al transporte ni a la guía. Leído junto al rechazo parecía que la operación se confirmaba y luego se rechazaba.

## Otras tarjetas afectadas por la misma validación (17/12, 14:50)

- **Envíos Mobile pendientes con documento y transporte «No encontrado»:**
  - 493929 y 493927: ambos de ANDRES TORRES, probablemente del mismo viaje 0000377119.
  - 492111: el transporte se lee mal también en el original («0000372 53?»), pendiente de Javier desde el 14/12.
  - A cualquiera de ellos, escribir el número sin ceros lo rechazaba.
- **Envíos Mobile pendientes sin documento leído (10):** sólo pueden ir a un transporte existente; escrito sin ceros, también se rechazaba.
- **Tarjetas de Revisión de documentos sin transporte:**
  - DESTINO_NO_RESUELTO de 484649, 493929 y 493927;
  - CHOFER_DESCONOCIDO y ORIGEN_NO_CONFIRMADO de 493927.
  - Si el transporte se corregía desde B1 sin ceros, B1 lo rechazaba («exactamente 10 dígitos»).
- **Dato anómalo, fuera de este cambio:** la guía 480728 tiene en el dataset el transporte de 9 dígitos `000036042` (5 significativos). Le falta un dígito real y no se completa. No es un número válido y conserva su propio viaje.

## Qué cambia

Hay una regla única, en `atlas_core/numero_transporte.py`:

- **Equivalencia:** con o sin ceros a la izquierda es el mismo transporte.
- **Forma canónica:** 10 dígitos (`0000377119`). Es el contrato vigente: el dataset, los informes y Desktop la usan hoy (ver «Presentación»).
- **Validez:**
  - como máximo 10 dígitos en total;
  - al menos 6 dígitos significativos;
  - se admiten espacios, puntos y guiones entre los dígitos.
- **Lo que nunca hace:** quitar o agregar un dígito significativo, ni normalizar una lectura OCR. Un número incompleto («3771») o con dígitos de más («00000377119») se explica a la persona y no se corrige nada.

### Dónde se aplica la equivalencia: sólo a lo que escribe una persona

Decisión del cierre (17/12, Claude Code, tras el traspaso). La equivalencia se aplica a lo que **escribe una persona**:

- la confirmación Mobile en Desktop;
- B1, en el chat y en las tarjetas;
- la ficha y el lote B1;
- las búsquedas.

Lo escrito se lleva a la forma canónica y se compara **exacto** con el dato guardado. **No se aplica a lecturas OCR.**

- **Por qué.** Las filas del dataset y la asociación automática Mobile vienen del OCR. Una lectura «000377119» puede ser el 0000377119 sin un cero. También puede ser un transporte futuro de 7 cifras, «0001377119», sin su primer dígito. Equivaler por ceros la uniría sola a OTRO viaje real.
- **Qué hace falta para que funcione.** Como toda corrección humana se guarda en forma canónica, el dataset queda siempre canónico. Al compararlo exacto no hace falta unir escrituras.
- **Situación real.** En el dataset real del 17/12 (991 guías), ningún transporte está escrito de dos formas.

| Canal | Cambio |
|---|---|
| Revisión → Envíos Mobile («Confirmar viaje») | `resolver_envio_mobile.py`: lo escrito («377119») se lleva a la forma canónica y se busca exacto. Un transporte que aún no existe se confirma como viaje nuevo, en forma canónica: exige el documento leído y que la guía no esté ya en otro transporte. Se mantienen las validaciones de chofer y fecha distintos. El mensaje de duplicado ya no muestra la ruta interna del archivo. |
| B1 (chat y tarjetas) | `b1_operador.py`: «el transporte es 377119» propone 0000377119, con vista previa y confirmación. «Guía N del transporte T» y «folio por transporte» buscan exacto la forma canónica. |
| Capa oficial (ficha B1, lote, Revisión, Mobile) | `acciones_operacionales.py`. DOCUMENTO_CORREGIR_CAMPO lleva todo transporte a la forma canónica antes de validar, y busca exacto el viaje destino. Las guardas de eventos y agrupaciones siguen tolerantes a la escritura, porque bloquear de más es lo seguro. La observación de viaje ya existía con ceros quitados en ambos lados: ahora busca exacto la forma canónica. |
| Búsquedas B1 | `consultas_atlas.py` (filtro por transporte, exacto a la forma canónica) y `aprobaciones_incidencias.py` (transportes pedidos en forma canónica). |
| Mobile automático (OCR) | Sin equivalencia (`mobile.py`): una lectura que no tiene exactamente la forma del viaje queda SIN_ASOCIACION, para una persona. Se agrega la regla de integridad (ver «Integridad»). |
| Consolidación de viajes | **Sin cambio** (`gestor_viajes.py`): las filas OCR no se unen por equivalencia. |
| OCR | Sin equivalencia. El patrón de lectura no cambia, pero una lectura que no es un transporte completo ya no se guarda como transporte (ver «Integridad»: ingreso OCR y reparador). Las verificaciones estrictas de 10 dígitos sobre lecturas OCR se mantienen. |
| Tarjetas sin textos técnicos | `desktop_operacion_cli.py`: el registro técnico va a `logs/desktop_operacion.log` (se escribe al terminar, fuera de la sesión de escritura) y stderr lleva sólo el mensaje. Desktop (`src/operacion_desktop.js`) filtra además avisos de log, trazas, rutas, `.json` e identificadores de envío, y conserva el texto completo en `error.detalle`. |

### Presentación (decisión de Javier del 17/12)

- **Se guarda** siempre la forma canónica de 10 dígitos (dataset, claves de viaje, ledger, eventos, búsquedas).
- **Se muestra** sin los ceros iniciales (`0000377119` → `377119`): Excel y PDF MBT (`exportacion_mbt_excel.js`, `transporteVisible`; el PDF sale del mismo libro), tabla y detalle de viajes, tabla de incidencias, mensajes de relectura y fusión (`atlas_viajes.html`) y cabecera de la ficha B1 (`b1_ficha_consulta.js`).
- Un valor que no es canónico (heredado, «No encontrado») se muestra tal cual.
- La «Lectura OCR» de la tarjeta Mobile queda literal: es evidencia, no un transporte confirmado.
- Las claves internas de Desktop (`data-transporte`, filtros, agrupación) no cambian.

### Pruebas actualizadas (decisión de Javier del 17/12)

- `test_b1_campos_documentales` («371852 se rechaza»).
- `test_resolver_envio_mobile_documento` («376322 se rechaza»).
- `test_acciones_operacionales`: «0000 900002» pasa a ser la forma canónica.
- `test_mobile_asociacion_v2`: **se conserva** la prueba original («000355419 nunca se confunde con 0000355419»), porque el OCR sigue estricto. Se agregan:
  - una lectura sin un dígito no se asocia sola;
  - una lectura con 5 dígitos significativos no se completa;
  - «No encontrado» nunca asocia.

### Pruebas nuevas

- `tests/test_p028_transporte_equivalente.py` (pruebas parametrizadas incluidas, más de 100 casos):
  - regla canónica, caso 493929, transporte nuevo, duplicado sin rutas internas, número incompleto explicado;
  - una lectura OCR incompleta no se une a otro viaje (agrupación y confirmación); «No encontrado» nunca agrupa; el `viaje_id` no cambia;
  - guías futuras de 6 a 10 cifras significativas (200 números al azar por longitud);
  - regla de integridad: contradicción, contradicción con un dato faltante (sigue bloqueando), faltantes, viaje sin datos, envío sin documento;
  - resolutor: segunda confirmación con datos faltantes; una contradicción nunca se confirma con un segundo clic;
  - capa: advertencia + original + confirmación humana; duplicado en el viaje destino;
  - **negativas por camino automático**: folio repetido de otro chofer, dato faltante en la guía o en el viaje, respaldo por tanda, reparador (sólo transporte completo; sin integridad no repara), ingreso OCR de 480728 (queda «No encontrado» con `TRANSPORTE_AUSENTE` y la lectura como evidencia), MISMO_VIAJE sin chofer comprobado;
  - búsqueda y observación de transportes heredados;
  - tarjeta `TRANSPORTE_INVALIDO`: se detecta sin tocar la fila, B1 la resuelve en la tarjeta y se retira al corregir;
  - tarjeta sin avisos técnicos.
- `tests/test_acciones_operacionales.py`, 3 pruebas nuevas: B1 confirma un transporte que aún no existe (`912345` → `0000912345`); una fila OCR «000900002» no es el viaje destino 0000900002; «No encontrado» se rechaza.
- Desktop: `test/p028_transporte_visible.test.js` (presentación sin ceros), `test/tarjetas_campos_ausentes.test.js` (tarjeta `TRANSPORTE_INVALIDO`) y `test/p028_mensaje_tarjeta.test.js`. Las pruebas de MBT, tabla de viajes, ficha B1, relectura, fusión e incidencias esperan ahora el transporte sin ceros y cargan el ayudante real.

## Integridad al unir una guía a un viaje: regla única

Pedido de Javier (17/12): centralizar las validaciones de integridad en **todo** camino que crea, completa, modifica o asocia el transporte de una guía, sin vías alternativas. La regla está en `atlas_core/integridad_viaje.py` (`verificar_pertenencia`, pura). Compara el RUT del chofer y la fecha de la guía con los del viaje y da uno de tres resultados, nunca intercambiables:

| Resultado | Camino humano (con vista previa) | Camino automático |
|---|---|---|
| **Contradicción** (los dos RUT o las dos fechas son válidos y distintos) | Bloquea. Nunca se degrada a advertencia | Bloquea: `PROPUESTA_REQUIERE_REVISION` |
| **Datos faltantes** (la guía o el viaje no tienen RUT o fecha legibles, o no hay documento leído) | Advertencia comprensible, acceso al original y confirmación explícita | Nunca une: queda para una persona, con el motivo |
| **Completa** (chofer y fecha comprobados) | Se une | Se une |

| Camino | Cómo aplica la regla |
|---|---|
| Capa oficial `DOCUMENTO_CORREGIR_CAMPO` de transporte (B1, ficha, lote, Revisión) | La contradicción es `PRECONDICION_FALLIDA`. Si faltan datos, la vista previa empieza con «ADVERTENCIA: …», lista lo que no se comprobó e indica el original de la guía. Sólo la confirmación humana explícita aplica (la capa rechaza confirmantes no humanos). Se conserva la protección de duplicado de la capa («ya existe la guía N con transporte T») |
| «Confirmar viaje» de un envío Mobile en Desktop (`resolver_envio_mobile`) | La contradicción se rechaza siempre, también al reintentar. Si faltan datos, o si el envío no tiene documento leído, el primer clic no une nada: muestra la advertencia en la tarjeta (con el original) y la deja registrada. Sólo un segundo «Confirmar» con el mismo transporte, sobre la misma advertencia, une el envío; la advertencia confirmada queda en `resultado_asociacion.advertencia_integridad_confirmada`. Un botón propio exigiría tocar `main.js`, que está reservado |
| Asociación automática Mobile: por transporte leído, por folio ya existente y por respaldo de tanda (`mobile.asociar_documento`) | Sólo «completa» asocia. Por folio se compara también con la fila de ese folio: un folio repetido de otro chofer o de otra fecha no es este documento |
| Reproceso OCR del reparador: rescate de fila nueva y `_reparar_campos_documento` (también `revalidar_documentos_por_transporte`) | El transporte releído debe ser ya canónico (10 dígitos; antes bastaba `\d{6,}`), la guía no puede estar ya en ese viaje y la unión debe ser «completa». Si no, el transporte no se toca y la guía sigue en Revisión |
| Ingreso OCR (`procesamiento_masivo`) | Una lectura que no es un transporte completo («000036042»; el patrón admite de 8 a 14 dígitos) nunca pasa a ser transporte operativo: queda «No encontrado» con `TRANSPORTE_AUSENTE` (bloqueante, con su vía de corrección de siempre) y la lectura se conserva como evidencia en `metricas_procesamiento_json.transporte_leido_no_valido` |
| Relleno por guías hermanas MISMO_VIAJE (`procesamiento_masivo`) | La fecha ya debía coincidir. Ahora también se exige el chofer comprobado por la propia guía (su RUT, en el campo o en su texto OCR) y que la regla no encuentre contradicción |

Se distinguen así cuatro estados del transporte: **lectura OCR** (evidencia, puede ser dudosa), **candidato** (propuesta en Revisión), **confirmado** (escrito o confirmado por una persona, canónico) y **asociación definitiva** (sólo con integridad completa, o con confirmación humana explícita si faltan datos).

### Transportes guardados inválidos: tarjeta en Revisión (caso 480728)

La guía 480728 figuraba OK con el transporte `000036042`. Sin modificar el dato, una señal nueva (`atlas_core/alertas_transporte.py`, mismo patrón que FECHA_SOSPECHOSA) publica en Revisión una tarjeta `TRANSPORTE_INVALIDO` (motivo `TRANSPORTE_INCOMPLETO`) por cada guía procesada cuyo transporte guardado es numérico pero no es canónico (un valor con letras no llega desde la operación: el OCR sólo lee dígitos y B1 y la capa rechazan letras):

- muestra el valor leído y da acceso a la guía original;
- se resuelve con «Corregir con B1» en la misma tarjeta («el transporte es 360424»): vista previa, confirmación y auditoría del canal oficial;
- se retira sola cuando el transporte guardado pasa a ser válido;
- «No encontrado» no la genera (ya lo marca `TRANSPORTE_AUSENTE`).

En el dataset real (17/12) sólo 480728 la recibe. Se publica en el siguiente ciclo de reconciliación del Motor instalado: hasta instalar, la fila sigue como está.

### Transportes heredados en búsquedas y observaciones

`numero_transporte.coincide_en_busqueda`: lo escrito válido se busca exacto en su forma canónica; lo escrito no válido («36042») encuentra sólo valores guardados que tampoco son canónicos y tienen los mismos dígitos («000036042»). Encontrarlo no lo vuelve válido ni lo une a otro viaje. Se usa en la consulta B1 por transporte y en «agregar observación al viaje» (sólo si el heredado es único). Los caminos que escriben o asocian siguen exactos.

### Pruebas previas ajustadas por la regla automática

Las pruebas de Mobile unían guías sintéticas sin RUT ni fecha. Con la regla, esas uniones automáticas ya no ocurren, así que a las pruebas que verifican una asociación legítima se les agregó el mismo chofer y la misma fecha en la guía y en el viaje (`test_mobile_respaldo_lote`, `_historial_por_lote`, `_contrato_v2`, `_guias_v1`, `_m1`, `_observacion_chofer`, `_reenvio_ya_registrado`, `_bloqueo_concurrencia`, `_asociacion_v2`, `_alcance_causal_p0`, `test_cloud_mobile_sync_cliente`, `test_resolver_envio_mobile_documento`). Lo que cada prueba protege no cambia. Dos pasan a fijar el comportamiento nuevo:

- `test_regresion_472593_fixture_fiel`: la lectura real de 472593 no trae fecha, así que la reevaluación ya no la asocia sola (queda en Revisión con el motivo); con la fecha legible sí la asocia.
- `test_envio_sin_documento_conserva_la_asociacion_de_observacion`: el primer clic advierte y no une; el segundo une y registra la advertencia confirmada.

## Casos reales certificados (código definitivo, copia del dataset del 17/12, sin escribir)

Evidencia: `C:/Atlas/pruebas/tarjetas13-20261217/casos_reales_transporte_final.txt`. La copia se tomó de G: y la huella de G: era la misma al terminar (`f6d6cd39…`): no se modificó ningún dato.

| Caso | Datos vigentes | Resultado con el código definitivo |
|---|---|---|
| 493928 | 0000377119, ANDRES TORRES, 13.447.789-K, 17-12-2026, OK | Es el viaje al que pertenece 493929 |
| 493929 | «No encontrado», mismo chofer, RUT y fecha | «377119» y «0000377119» → se une al viaje 0000377119 con un clic (chofer y fecha comprobados). La capa da integridad completa |
| 493927 | «No encontrado», chofer «ADRES TIRRT», sin RUT ni fecha | «377119» → **no se une con un clic**: advertencia «No se pudo comprobar el chofer y la fecha de la guía 493927 frente al transporte 0000377119 (el viaje es de chofer ANDRES TORRES; fecha 17-12-2026)…». Javier decide con el original: completa los datos o confirma por segunda vez. Por la capa: vista previa con ADVERTENCIA |
| 492111 | «No encontrado» (original «0000372 53?») | «37253» y «0000037253» se rechazan como incompletos. La asociación automática queda `SIN_ASOCIACION` |
| 480728 | `000036042`, OK | Sin forma canónica; el reparador y el ingreso no lo aceptan. Recibe la tarjeta `TRANSPORTE_INVALIDO` (única en todo el dataset). «36042» lo encuentra en búsquedas. Conserva su propio viaje |
| 480715 | `2617521105` (colada), REQUIERE_REVISION | Tiene 10 dígitos: la regla no puede distinguirlo de un transporte. Viaje propio, separado de 0000361121 (480716 a 480721). **Pendiente aparte** |

## Cumplimiento de lo pedido por Javier (17/12)

| # | Requisito | Estado |
|---|---|---|
| 1 | Equivalencia sólo para lo que escribe o confirma una persona | Cumplido. Lo escrito se lleva a la forma canónica y se compara exacto |
| 2 | Nunca normalizar OCR ambiguo | Cumplido: asociación automática, consolidación, reparador e ingreso exigen 10 dígitos tal cual |
| 3 | Forma canónica en Revisión, B1, ficha, lote y Mobile | Cumplido (capa oficial, B1 y resolutor) |
| 4 | La consolidación no separa equivalentes confirmados; los incompletos quedan separados y en Revisión | Cumplido: lo confirmado se guarda canónico (una sola escritura); los incompletos conservan su viaje y van a Revisión (`TRANSPORTE_AUSENTE` al ingresar, tarjeta `TRANSPORTE_INVALIDO` para los guardados) |
| 5 | Integridad centralizada en todos los caminos; faltantes con advertencia, original y confirmación humana; lo automático no la evita | Cumplido en los siete caminos de la sección «Integridad». La contradicción bloquea siempre |
| 6 | Certificar 493928, 493929, 493927, 492111, 480728 y 480715 sin tocar datos | Cumplido (tabla anterior) |
| 7 | MBT sin ceros, forma canónica guardada | Cumplido (ver «Presentación») |
| 8 | Pendientes aparte: diario Cloud 02/12 (488781) y colada de 480715 | Registrados aparte; sin cambios aquí |
| 9 | Conservar las protecciones de las pruebas y probar que ningún camino evita la integridad | Cumplido: protecciones conservadas (ver «Pruebas previas ajustadas») y pruebas negativas por camino |
| 10 | Regresión aislada del código definitivo, comparación, certificación, commit, push, verificación remota, Diario y liberación | Ver «Validación» y el registro de cierre |

## Riesgos revisados

| Riesgo | Resultado |
|---|---|
| Unir dos viajes distintos | Descartado. La agrupación y la asociación automática no usan la equivalencia. En el dataset real ningún transporte está escrito de dos formas |
| «No encontrado» asocia o agrupa | Descartado (pruebas en resolutor, B1, asociación automática y agrupación) |
| Una lectura OCR incompleta se vuelve un viaje | Cerrado: el ingreso y el reparador ya no la guardan como transporte; las guardadas antes reciben tarjeta |
| Guías futuras (series de 7 o más cifras) | Cubierto: misma regla hasta 10 dígitos; perder un dígito nunca lleva a otro viaje |
| Chofer o fecha faltantes | Cubierto en todos los caminos. Efecto real: en Mobile, 452 de 462 guías tienen RUT y fecha; las demás quedarán para una persona en vez de unirse solas |
| Folio repetido | La asociación por folio compara chofer y fecha con la fila de ese folio |
| Confirmación de un clic con datos faltantes | Requiere un segundo «Confirmar» sobre la misma advertencia. La advertencia mostrada queda en el `envio.json` aunque no se una nada (no es dato operativo del viaje) |
| Mensaje de Desktop | `mensajeParaPersona` descarta líneas técnicas; el texto completo queda en `error.detalle` |
| Número de colada con 10 dígitos (480715) | No detectable por formato. Pendiente aparte, sin reconocimiento semántico de coladas |

## Guías 480728 y 480715 (diagnóstico; datos sin corregir)

- **480728** (`000036042`, JOSE LAZCANO, ND6443, 29-09-2026). En el original, un círculo a mano tapa una cifra de «Nro. TRANSPORTE» («000036?42»). Las guías del mismo día van de 0000360901 a 0000361264. **No hay evidencia para completar el dígito**: no se corrige. Con este cambio recibe la tarjeta `TRANSPORTE_INVALIDO` para que Javier lo lea en el original.
- **480715** (`2617521105`): número de **colada** leído como transporte; las hermanas 480716 a 480721 (CARLOS SIMON, VP8521) tienen 0000361121. Pendiente aparte.

## Validación

- **Motor, regresión completa del código definitivo** (venv P-023, sin red, comando certificado de `5f88487`): 9204 aprobadas, 54 fallidas, 1 error de colección (`test_consultas_atlas_e2e`, ya en la base), 3 omitidas. Evidencia: `C:/Atlas/pruebas/tarjetas13-20261217/regr_transporte_final.txt`.
- **Comparación con la línea base** (`base_fallidos.txt`, la misma de la certificación `5f88487`): mismo número de fallos y ningún fallo nuevo atribuible a P-028.
  - Desaparece `test_b1_universal_r7::test_todo_motivo_documental_conocido_tiene_clasificacion_explicita`.
  - Aparece `test_trazabilidad_ocr::test_traza_no_cambia_campos_finales_extraidos`. Es **intermitente y previa**: compara `fecha_ingesta_utc` (hora real, en microsegundos) entre dos llamadas seguidas. En `5f88487` falló 5 de 10 veces aisladas y en esta rama 8 de 10. Va a P-031.
- **Verificación independiente** (otra sesión de Claude Code, sólo lectura): conforme en los siete caminos, los seis casos, la presentación y la búsqueda heredada. Sus dos observaciones se aplicaron antes de esta regresión: una prueba negativa propia para el rescate de fila nueva del reparador y un aviso en el log si no se puede evaluar la tarjeta.
- **Desktop, suite completa:** 1749 pruebas, 9 fallos con los mismos nombres que la certificación de `da177e7` (comparación exacta). Evidencia: `desktop_transporte_final.txt`.
- **Casos reales:** ver la sección «Casos reales certificados».
