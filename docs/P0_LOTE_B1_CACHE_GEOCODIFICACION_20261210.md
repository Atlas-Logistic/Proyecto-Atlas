# P0 10/12/2026 — Confirmaciones B1 rechazadas por la caché de geocodificación

Rama `fix/b1-lote-cache-concurrente-20261210`, sobre Motor 5e5bef1 (instalado en CASA y OFICINA). Desktop bc804ce no cambia. **Sin instalar.**

## Casos reales

| Equipo | Lote | Resultado |
|---|---|---|
| OFICINA | guía 493307 (Mobile, viaje 0000375469) | falló tras 72 s |
| CASA | viaje 0000375705, guías 493358 y 493359: 2 materiales + 2 destinos (`CAMINO A MELIPILLA 1O800`, MAIPU) | falló tras 51 s: «Los datos cambiaron mientras se preparaba el lote (cache/geocodificacion/geocodificacion_cache.json). Lote revertido completo.» |

## Quién modificaba la caché y por qué invalidaba el lote

**Nadie más la modificaba.** El propio lote la «creaba» en su copia:

1. `TransaccionLote.preparar` copiaba solo `operacion/actual`, `catalogos_privados`, `reportes/vigentes/publicacion.json` y los envíos Mobile del lote. La caché (`<raíz>/cache/geocodificacion/geocodificacion_cache.json`, custodiada) quedaba fuera.
2. Corregir un destino (`DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL`) recalcula la ruta con el proveedor ORS y su caché bajo `carpeta_catalogos.parent`. Dentro del lote, esa raíz es la COPIA. Como la copia no tenía caché, toda dirección se consultaba de nuevo por red, aunque la raíz real ya la conociera, y la respuesta se memorizaba creando el archivo en la copia.
3. `publicar` exige que todo archivo nuevo de la copia no exista en la raíz real (`aparecidos`). La caché siempre existe en CASA y en OFICINA, así que el lote se descartaba **siempre que corrigiera un destino**.

Evidencia:

- **CASA.** Las vistas previas del lote son de 15:02:59 y el último cambio de la caché real es de 14:25:19. Durante la preparación no hubo ninguna escritura en la caché real.
- **Copia aislada sin PULL ni otro proceso.** El mismo lote produce exactamente el mismo mensaje. La sonda de `publicar` muestra que el único archivo «nuevo» es la caché.
- **El PULL no podía intervenir.** Dentro de la sesión Desktop, el lote usa el escritor de la sesión durante toda la preparación (`_escritor_del_lote`), así que bajo custodia ningún otro proceso escribe la caché en ese intervalo.

### ¿Comparten causa raíz los dos incidentes?

Sí, con una salvedad. No hay registros de OFICINA disponibles en CASA ni en Drive (ni previews ni auditoría de 493307), así que no se sabe qué campo se corrigió allí. En la copia:

- un lote de destino de 493307 falla con el mismo mensaje, **aunque su dirección `CAMINO A MELIPILLA 10800 MAIPU` ya está en la caché real**: la copia vacía la vuelve a consultar;
- uno solo de material se aplica.

Además, 493307 tiene el mismo destino que 493358 y 493359. Conclusión: con el Motor 5e5bef1, toda confirmación de ficha que incluya un destino falla en ambos equipos por esta causa.

## Corrección (`atlas_core/transaccion_lote.py`)

- **Derivados fusionables.** `FUSIONABLES = {"cache/geocodificacion/geocodificacion_cache.json": "geocodificacion"}`.
  - `preparar` los copia, así las consultas aciertan como en la raíz y no se repite red.
  - Se registra su base (huella y contenido) fuera de `base`, por lo que no participan de la comparación de conflictos.
- **`publicar`.** Con el lock de acciones tomado y tras la comparación de conflictos, que no cambia, `_fusionar_derivados`:
  - toma el lock de sesión de la caché (el mismo de `RepositorioCacheGeocodificacion.guardar`, con espera breve);
  - lee la caché real **vigente**;
  - agrega solo las entradas que el lote creó o refrescó. Una entrada que la raíz cambió por su cuenta se conserva (`fusionar_entradas`);
  - prepara el resultado fuera de la raíz y lo suma a las rutas del lote.

  El conjunto viaja en el **mismo punto de confirmación** (`custodiar_conjunto` o diario local) y se escribe con el lock aún tomado, así que no hay actualización perdida. Si el lock sigue ocupado, la caché se omite (`OMITIDO_LOCK_OCUPADO`): es una memoria y el lote no depende de ella.
- **Recuperación local** (`completar_pendientes`). El diario marca `fusionables`; un corte tras confirmar se completa fusionando con la caché de ese momento, sin bloquear el lote por un cambio ajeno en la caché.
- **`RepositorioCacheGeocodificacion.guardar`.** Con el lock ocupado espera hasta 2 s y, si sigue ocupado, no memoriza esa respuesta (se volverá a consultar) en vez de lanzar `SesionOcupadaError` en medio de una geocodificación.
- **`edicion_ficha_b1.confirmar_lote`.** La respuesta incluye `resultado.tiempos_s` con el tiempo real por etapa: `recuperacion_previa`, `escritor`, `preparar_copia`, `acciones`, `derivados_y_reporte`, `validar`, `confirmar_y_publicar` y `total`. También se registra en el log.

### Lo que NO cambia

- **Atomicidad.** Siguen igual la validación completa y el punto de confirmación único. La caché fusionada forma parte del mismo diario.
- **Protección contra cambios operacionales concurrentes.** Todo archivo copiado en `base` sigue exigiendo la huella exacta, y un archivo nuevo que aparece en la raíz sigue bloqueando. Solo la caché, que no es estado operacional, se fusiona.
- **Guardia.** Durante la preparación, la escritura de la raíz real (caché incluida) sigue prohibida para el proceso que prepara.
- **Aislamiento multiempresa.** Las rutas son relativas a la raíz de la empresa del lote, y los locks y la copia son los de esa raíz.
- **Custodia.** La caché ya era custodiada; ahora entra en el diario del lote en vez de abortarlo.
- **Correcciones anteriores** (8453717, revisiones duplicadas de destino; P0 503, redundancia, atomicidad): son independientes, no se tocan esos archivos.
- **Tiempos de espera.** No se aumentaron.
- **Mensaje de error.** No se cambió.

## Validación

Los resultados están en `C:/Atlas/pruebas/b1-lote-cache-20261210/RESULTADO.md`.
