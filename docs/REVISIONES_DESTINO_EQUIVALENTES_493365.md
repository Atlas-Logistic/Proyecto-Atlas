# Revisiones duplicadas de destino (10/12/2026)

## Caso real

- Viaje 0000375707, guía 493365, cliente y obra ARMACERO MATCO SA.
- El destino leído es «SANTA ISABEL SBS SANTIAGO LAMPA» y la ruta está en REQUIERE_REVISION con MULTIPLES_UBICACIONES_DISPERSAS(4).
- Revisión de Atlas mostraba dos tarjetas «Destino» aparentemente idénticas para la misma guía.
- La bandeja instalada del 10/12 tenía 4 tarjetas, pero solo 2 dudas reales. La guía 493368 (AMERICAN SCREW CHILE SPA, «CAMINO A MELIPILLA 1OBOO SANTIAGO MAIPU») tenía el mismo par.

## Dónde nace la duplicación: en Motor

Hay dos detectores independientes que publican la misma duda humana sobre el mismo documento:

| Tarjeta | Detector | Qué pregunta | Acción principal |
|---|---|---|---|
| DESTINO_SIN_CONFIRMAR (`campo=destino_entrega`) | `_decisiones_obra_para_cliente` (la obra no tiene una relación confirmada única) | ¿Es este el destino de la obra? | CONFIRMAR |
| DESTINO_NO_RESUELTO (`campo=despachar_a_crudo`) | `detectar_decision_destino_no_resuelto` (ruta bloqueada) | ¿Cuál es la dirección real? | REGISTRAR_DIRECCION |

REGISTRAR_DIRECCION valida la dirección. Si la ruta se calcula, deja CONFIRMADA la misma relación obra-destino que pide la otra tarjeta. B1 ya trataba `destino_entrega` y `despachar_a_crudo` como el mismo destino operacional.

La deduplicación que existía no cubría este caso:
- Motor (`_regenerar_decisiones_persistidas`) solo fusiona DESTINO_NO_RESUELTO con DESTINO_NO_RESUELTO.
- Desktop (`claveDeduplicacionRevision`) solo agrupa decisiones del mismo tipo.

La generación de revisiones publica las dos tarjetas y Desktop las muestra tal como las recibe. Desktop no es el origen del problema.

En el ledger real se ve el efecto: 7 guías recibieron respuesta a las dos tarjetas. En 473187 y 474708, Javier respondió la de ruta y, minutos después, tuvo que responder también la de relación.

## Corrección

Está en el escritor único de la bandeja (`_generar_artefacto_sin_lock`), mediante `fusionar_preguntas_destino_equivalentes`. Como todas las rutas publican por ahí, cubre detección, regeneración, aplicación, lote y B1.

- **Equivalencia estricta.** Solo se fusionan un DESTINO_SIN_CONFIRMAR y un DESTINO_NO_RESUELTO que cumplan todo lo siguiente:
  - mismo documento (archivo, guía y transporte);
  - mismo cliente y misma obra;
  - mismo texto de destino, comparado normalizado y exacto, nunca de forma difusa;
  - DESTINO_SIN_CONFIRMAR sin candidatos;
  - DESTINO_NO_RESUELTO sin `obra_ausente`.
- **Qué se publica.** Se publica DESTINO_NO_RESUELTO, porque su respuesta resuelve ambas preguntas. La tarjeta absorbida queda anotada en `decisiones_equivalentes`, un campo nuevo que Desktop ignora. Ningún `decision_id` cambia.
- **Qué se conserva.** Se mantienen las tarjetas legítimamente distintas, aunque sean de la misma guía:
  - otro texto, obra, cliente, archivo o transporte;
  - una relación con candidatos;
  - una ruta con obra ausente;
  - otros tipos, como OBRA_DESCONOCIDA.
- **Al resolver.** Si el ledger tiene REGISTRAR_DIRECCION o NO_PUEDO_DETERMINAR para la tarjeta de ruta del mismo archivo, guía y texto (`valor_documental_anterior`), la relación equivalente no vuelve a publicarse, aunque un detector la produzca otra vez. POSPONER no cierra nada.
- **Contadores.** Desktop cuenta desde la bandeja, así que el contador baja solo.
- **Sin cambios** en Desktop, aplicación de decisiones, catálogos, custodia ni datos.

## Validación

Entorno: copia aislada de la raíz de trabajo en `C:/Atlas/pruebas/revisiones-duplicadas-destino-20261210`, sin el registro de usuarios y con `LOCALAPPDATA` y `ATLAS_DATA_DIR` propios.

- **`scripts/reproducir_493365.py <motor> <raiz> <salida>`.** Ejecuta los dos detectores reales sobre la fila de 493365 y luego regenera y publica la bandeja.
  - Control 5e5bef1: los detectores producen `8d4e954d…` (relación) y `bd004439…` (ruta). Se publican 4 tarjetas.
  - Rama: se publican 2 tarjetas, `bd004439…` con `decisiones_equivalentes=[8d4e954d…]` y la de 493368.
- **`scripts/contar_desktop.js`.** Usa las funciones del módulo de Desktop bc804ce.
  - Control: «4 decisiones pendientes · 4 destinos», con dos tarjetas por guía.
  - Rama: «2 decisiones pendientes · 2 destinos», con una tarjeta por guía.
- **`tests/test_preguntas_destino_equivalentes_493365.py` (26 pruebas).** Cubre:
  - el caso real;
  - el orden y la idempotencia;
  - la normalización;
  - dos documentos;
  - siete variantes distintas que se conservan;
  - obra ausente, valores centinela y otros tipos;
  - la respuesta en el ledger (REGISTRAR_DIRECCION, NO_PUEDO_DETERMINAR, otro texto, POSPONER y ledger ilegible);
  - el escritor único;
  - la aplicación oficial real con un proveedor simulado sin red. Al resolver no queda ninguna equivalente, ni siquiera si se vuelve a detectar.
- **Regresión del subconjunto de destino/bandeja (180 archivos, entorno aislado).**
  - Control 5e5bef1: 42 fallos y 2558 pruebas correctas.
  - Rama: 42 fallos y 2584 pruebas correctas.
  - Los 42 fallos son los mismos en ambos y ya existían antes. La rama no introduce ninguno.

No se confirmó ningún destino real, no se modificaron datos operacionales, no se investigó la 493307 y no se instaló nada.
