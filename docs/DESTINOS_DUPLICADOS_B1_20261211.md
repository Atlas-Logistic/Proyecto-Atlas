# Resolución de destinos duplicados mediante B1 (11/12/2026)

Rama `feat/b1-destinos-duplicados-20261211`, sobre `integracion/consolidada-rutas-20261211` (c1a5959).
**Sin instalar.** Diagnóstico de partida: `docs/RECUPERACION_AGRUPADA_RUTAS_20261211.md`
(rama `docs/recuperacion-agrupada-rutas-20261211`, 692b6a2).

## Qué resuelve

Un mismo destino físico (misma calle, número y comuna) registrado más de una vez en
`destinos_maestros.json` deja guías sin ruta o con rutas hacia puntos contradictorios.
Casos de referencia:

| Caso | Registros | Distancia | Estado previo |
|---|---|---|---|
| SANTA ISABEL 585, Lampa | 51b4cd04 (D3, evidencia documental) / b45d6f2f (R6 21/10) | 535 m | ambos CONFIRMADOS; la acción oficial los rechazaba por distancia |
| GALVARINO 8501, Quilicura | 3cc01911 (R6 21/10) / 32d67fec (PENDIENTE, revertido D3.1) | 3,5 km | rutas publicadas hacia el punto equivocado (13,18 km) |
| PDTE. RIESCO 5903, Las Condes | e08d9b27 (R2 14/08) / b6e870b2 (R6 19/10) | mismo punto | duplicado real |

## Flujo en B1

1. **Consulta (solo lectura, también con B1 en modo consulta y bajo PULL):**
   - «destinos duplicados» → lista las direcciones registradas más de una vez en la misma comuna.
   - «destinos duplicados de SANTA ISABEL 585» (o «ubicaciones contradictorias de …») → muestra:
     - ubicaciones numeradas (registros a ≤150 m forman una ubicación), coordenada, registros con
       calidad, procedencia legible, fecha y obras vinculadas;
     - evidencia territorial INE (distancia al número según la base local);
     - guías con punto o decisión verificable y a qué ubicación llegan;
     - rutas calculadas desde el documento agrupadas por km (no guardan punto: no se modifican);
     - destinos con la misma calle y número en **otra comuna**: se informan como distintos, nunca se agrupan.
2. **Elección (Javier):** «la ubicación correcta de SANTA ISABEL 585 es la 1»
   (también «para X usa la ubicación N», «fusiona los duplicados de X en la ubicación N»,
   «X está en la ubicación N»). Atlas no elige nunca.
3. **Propuesta agrupada** (`PREVIEW_PENDIENTE`, sin escribir nada): registros que se retiran,
   ubicación del destino si se mueve, obras a vincular, guías cuya ruta se recalcula, guías
   que ya llegan y las que se conservan. Termina en «¿Confirmas? (sí / no)».
4. **«sí»:** se aplica como un único lote atómico (`edicion_ficha_b1.confirmar_lote`,
   `TransaccionLote`) con acciones oficiales; «no» cancela sin rastro.

## Acciones oficiales reutilizadas (sin sistema paralelo)

Orden del lote:

1. `DESTINO_CONSOLIDAR_DUPLICADO` por cada registro retirado. Nuevo parámetro opcional
   `ubicacion_elegida: true`, que solo levanta los motivos `COORDENADAS_DISTANTES` y
   `SIN_COORDENADAS`. Dirección distinta, comuna distinta o incierta y canónico no confirmado
   siguen rechazados aunque se elija. El retirado queda `INACTIVO`, conserva coordenada,
   fuente y calidad, y su observación agrega la nota de consolidación y la coordenada retirada.
2. `DESTINO_CONFIRMAR_COORDENADA` solo si el canónico no está en la ubicación elegida (Javier
   eligió el punto de un registro no confirmado). `confirmar_coordenada_canonica` ahora agrega
   `coordenada_previa=lat,lon` y conserva la observación anterior (antes la reemplazaba).
3. `OBRA_VINCULAR_DESTINO` para obras vinculadas solo a registros retirados.
4. `DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL` por guía a recalcular. Nuevo parámetro
   `recalcular_ruta: true`, que permite volver a fijar la misma dirección para recalcular la
   ruta hacia la ubicación vigente (antes era `SIN_CAMBIOS`). La decisión anterior queda en el
   ledger y la nueva se agrega.

Canónico: el registro CONFIRMADO de la ubicación elegida; si no hay, el CONFIRMADO más
antiguo, que se mueve al punto elegido. Sin ningún registro CONFIRMADO → rechazo.

## Qué guías se recalculan

| Situación | Acción |
|---|---|
| Ruta pendiente con destino humano o decisión que cita un registro del grupo | recalcular |
| Punto guardado a >150 m de la ubicación elegida | recalcular |
| Punto guardado a ≤150 m | ya llega: no se toca |
| Calculada sin punto pero su decisión cita un registro del grupo | recalcular, salvo que todo el grupo sea un único punto que no se mueve (RIESCO) |
| Calculada solo desde el documento (sin punto, sin cita) | se conserva y se informa agrupada por km |
| Pendiente sin decisión humana | queda al reintento automático del PULL (su huella incluye `destinos_maestros`) |
| Misma calle y número en otra comuna, u otro destino | nunca se toca |

La regla de la cita sin punto viene de GALVARINO: 482597/484096 citan el registro correcto
pero tienen los 13,18 km del punto equivocado. Una cita no prueba hacia qué punto se calculó.

Límite: 60 recálculos por propuesta; por encima, B1 rechaza sin cambiar nada.

## Archivos

- `atlas_core/destinos_duplicados_b1.py` (nuevo): interpretación, análisis, presentación, propuesta y confirmación.
- `atlas_core/b1_operador.py`: consulta en `_consultar`/`atender`, elección y confirmación (`FICHA_EDITAR` / `DESTINO_DUPLICADO`).
- `atlas_core/acciones_operacionales.py`: `ubicacion_elegida` y `recalcular_ruta`.
- `atlas_core/catalogo_destinos.py`: `MOTIVOS_RESOLUBLES_POR_ELECCION`, `distancia_entre_destinos_m`, historial en `confirmar_coordenada_canonica`.
- `atlas_core/edicion_ficha_b1.py`: filas de resultado con etiqueta propia (`_fila_resultado`).
- Desktop: sin cambios. Las tablas nuevas usan el contrato genérico `{tipo, resumen, columnas, filas}`.

## Pruebas

- `tests/test_destinos_duplicados_b1.py`: 21 pruebas sintéticas que replican los tres casos:
  - frases y no colisión con las de coordenada y destino por alcance;
  - consulta sin escritura (hashes);
  - comuna distinta;
  - propuesta sin escritura;
  - «sí» y «no»;
  - historial del ledger intacto;
  - otros destinos y km intactos;
  - elección del punto no confirmado;
  - mismo punto sin recálculo;
  - límites de la acción oficial.
- Suites relacionadas (26 archivos + nueva): 419 OK, 1 falla preexistente en c1a5959
  (`test_b1_choferes_estado_lote::test_bandeja_se_reconcilia_una_sola_vez`).
- Subconjunto amplio (218 archivos b1/destino/ruta/catálogo/revisión/decisión/obra/ficha/
  convergencia/pendiente): 3292 OK, 29 fallas, **idénticas en c1a5959**.

## Validación con casos reales aislados

Se usó una copia de `operacion/actual`, `catalogos_privados`, `cache` y `datos_privados/geografia`
en `C:\T\ddb\raiz`, con estas condiciones:
- sin token Cloud y con escritor simulado;
- con la red bloqueada (socket);
- con un proveedor de rutas simulado, que registra el punto pedido y devuelve km ficticios.

Producción no se tocó.

| Caso (elección) | Retirado | Rutas recalculadas | Ya llegan | Conservadas (sin punto) | Revisión |
|---|---|---|---|---|---|
| SANTA ISABEL 585 → ubicación 1 (51b4cd04) | b45d6f2f | 6: 473425, 482458, 485208, 485242, 493364, 493365 | 6 | 82 (65×6,50; 14×5,06; 3×24,78 km) | 23 → 18 tarjetas, 0 nuevas |
| GALVARINO 8501 → ubicación 1 (3cc01911) | 32d67fec | 6: 482597, 483576, 484096, 484396, 485469, 492926 | 3 | 54 | 18 → 15, 0 nuevas |
| PDTE. RIESCO 5903 → ubicación 1 (e08d9b27) | b6e870b2 | 0 | 2 | 31 | sin cambio |

En los tres casos:
- el catálogo cambió solo en el registro retirado (vigencia y nota agregada; coordenada,
  fuente y calidad intactas);
- el ledger conserva intactas sus 689 entradas previas (689 → 701);
- todas las rutas pedidas apuntan a la ubicación elegida;
- las rutas proyectadas que cambiaron son exactamente las guías propuestas.

El listado general encontró 12 direcciones duplicadas. Aparte de las tres de referencia
estaban HELSINSKI 5810 (2 ubicaciones a 17,4 km), 5 casos del mismo punto y 3 con un
registro sin coordenada.

Observaciones para Javier:
- los km reales tras confirmar los calcula el proveedor de rutas real en la instalación (aquí simulados);
- las 3 guías de SANTA ISABEL con 24,78 km sin punto guardado se conservan; si son erróneas se corrigen por guía;
- «93146» y «2484331» aparecen así en el dataset (folios leídos con error), no los genera esta función.

## Pendiente

Instalación en CASA/OFICINA (no autorizada en este encargo) y la confirmación real de Javier de cada caso.
