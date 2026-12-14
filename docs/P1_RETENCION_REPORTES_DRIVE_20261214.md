# P1 — Retención segura de reportes históricos en Drive (14/12/2026)

Base: Motor 218e3ca (instalado en CASA). Rama `feat/retencion-reportes-drive-20261214`.
Parte del diagnóstico de Codex (`fix/retencion-reportes-drive-20261211`, 87085fd), sin repetir la auditoría.
**Sin instalar. No se borró nada real en Drive.**

## Problema

`podar_vigentes` poda `reportes/vigentes` en la raíz de trabajo, pero la raíz publicada (G:) nunca recibía esas bajas:

- `CustodiaEstado.anotar` descarta los borrados de `reportes/`;
- `_publicar_no_custodiados` sólo copia;
- `_traer_publicados` copia lo que falte, sin conciliar eliminaciones.

Estado real de CASA el 14/12: 165 publicaciones rotativas en G: frente a 6 locales.

## Protocolo de bajas

Módulo `atlas_core/retencion_reportes.py`.

1. **Registro antes de borrar.** Toda baja se anota en `operacion/retencion/bajas_reportes.json` (raíz de trabajo) ANTES de borrar.
   - Es una ruta custodiada: el hook sube su contenido a Cloud antes de escribirla, y el turno la confirma junto con el resto.
   - Si el registro no se puede escribir (sin espacio, turno perdido, registro ilegible o de otra empresa), no se borra nada.
2. **Borrado en Drive sólo con el registro confirmado.** La custodia borra en G: únicamente lo que nombra un registro cuya huella local coincide con la de la marca Cloud.
   - Ocurre bajo `_turno_publicada` y con lease vigente, en dos momentos: al alinear (antes de traer y publicar, para liberar espacio primero) y al confirmar (las bajas recién confirmadas).
   - Un registro no confirmado (turno caído) nunca borra en Drive. El relevo lo devuelve a la versión confirmada.
3. **Ni republicar ni recuperar.**
   - `_publicar_no_custodiados` omite las carpetas dadas de baja.
   - `_traer_publicados` no las trae, ni tampoco las carpetas apartadas `.*.atlas_baja.tmp`.
   - El registro viaja por Cloud, no por Drive. Por eso OFICINA lo conoce aunque Drive aún no le haya replicado el borrado de CASA, y aplica la baja en su propia vista de Drive.
4. **Política de rotación reutilizada.** Se usan `conservar` de `reportes/vigentes/publicacion.json` y el marcador `publicacion_rotativa.json`.
   - La poda local registra sus bajas y Drive queda igual que la raíz de trabajo.
   - Las carpetas que sólo existen en Drive (el atraso) se evalúan con las mismas reglas, más una antigüedad mínima de 24 h, porque otro equipo puede seguir subiéndolas.
5. **Protecciones.** Nunca se borra:
   - el vigente, ya sea el del manifiesto publicado o el de trabajo; si un manifiesto es ilegible, no se borra nada;
   - las `conservar` publicaciones más recientes;
   - las que tienen menos de 24 h;
   - las que no tienen marcador;
   - las que tienen el marcador sin captura (su evidencia sólo existe ahí);
   - las capturadas cuya evidencia no está en el registro de relaciones vigente (verificación de sólo lectura);
   - las del turno en curso o pendientes de publicar, y las capturadas en el mismo proceso;
   - nada mientras el turno recupera un diario ajeno o tiene una reversión incompleta;
   - nada fuera de `reportes/vigentes/<carpeta>`: nombres validados, sin enlaces, padre verificado.

   Las rutas de custodia (`.atlas_custodia`, diario 9145) no son candidatas por construcción. Tampoco se tocan los snapshots históricos de primer nivel (`reportes/<carpeta>`), que son la fuente del lector histórico de relaciones.
6. **Interrupciones.** Cada carpeta se renombra a `.<carpeta>.atlas_baja.tmp` y después se borra. Lo que quede a medias se completa en la siguiente alineación o confirmación, porque el proceso es idempotente.
7. **Sin bloqueo.** Ningún fallo de retención sale hacia la operación: la carpeta queda para el turno siguiente.
   - Si Drive se queda sin espacio al publicar el reporte vigente, la custodia aplica las bajas confirmadas y reintenta una vez.
   - Si el turno de G: está ocupado, la publicación y la retención quedan pendientes, como antes.
8. **Ritmo.** Se evalúan como máximo 5 candidatas de Drive por turno (`LIMITE_POR_TURNO`). Cada una lee su `viajes.csv` desde Drive, a ~1,7 s por carpeta en la simulación real.
9. **Compactación.** Una baja se olvida 7 días después de registrada (`GRACIA_REGISTRO`), y sólo cuando su carpeta ya no existe ni en trabajo ni en Drive. Si una carpeta reaparece (un equipo desconectado la vuelve a subir), vuelve a ser candidata.
10. **Multiempresa.** El registro es de la raíz (cada empresa tiene la suya) y lleva `empresa_id`. Un registro de otra empresa se ignora y nunca se reemplaza.

Compatibilidad con un Motor anterior (OFICINA sin actualizar):

- no conoce el registro, pero tampoco puede republicar carpetas antiguas, porque sólo publica lo que escribe su turno y el vigente;
- no trae carpetas dentro de `reportes/vigentes`, que ya existe en su raíz;
- sólo restaura el archivo del registro como un dato custodiado más.

## Cambios

- `atlas_core/retencion_reportes.py` (nuevo): registro, evaluación, bajas, simulación.
- `atlas_core/publicacion_reportes.py`: `podar_vigentes` registra antes de borrar. Con turno, también registra las candidatas de Drive (`_publicada_del_turno`).
- `atlas_core/estado_confirmado.py`:
  - `_aplicar_retencion` / `_retencion_bajo_turno`, con aplicación al alinear y al confirmar;
  - filtros en `_publicar_no_custodiados` y `_traer_publicados`;
  - reintento por falta de espacio en `_publicar_bajo_turno`.
- `publicacion_reportes.py` (CLI): `--simular-retencion [--raiz-publicada] [--detalle]`.
  - Es de sólo lectura.
  - Sin `--raiz-publicada` usa la configurada. Si el valor indicado fue redirigido a la raíz de trabajo (`redirigir_proceso`), se reconoce y se usa la publicada configurada.
- `tests/test_retencion_reportes_drive.py` (20 pruebas): dos equipos aislados (CASA/OFICINA), Cloud simulado y Drive replicado a mano.
  - Atraso.
  - Antigüedad mínima.
  - Sin registro no se borra.
  - Registro no confirmado.
  - Interrupción y reanudación.
  - Sincronización tardía y reaparición.
  - No republicar.
  - Vigente y manifiesto ilegible.
  - Sin marcador o sin evidencia.
  - Custodia/diarios y recuperación en curso.
  - Turno de G: ocupado.
  - Alternancia CASA/OFICINA.
  - Concurrencia por lease.
  - Drive sin espacio.
  - Drive ilegible: la poda local sigue registrada.
  - Compactación.
  - Multiempresa.
  - Rutas inválidas.
  - Simulación.
  - CLI.

## Simulación real (sólo lectura, 14/12/2026 ~16:30)

Condiciones de la simulación:

- Raíz de trabajo: copia aislada con fechas conservadas (`cp -p`) de `estado_operacion.json`, `reportes/vigentes` y el registro de relaciones de `C:\AtlasTrabajo\Atlas`.
- Raíz publicada: `G:\Mi unidad\Atlas`, sólo lectura.
- Entorno: `ATLAS_DATA_DIR` sintético, sin token Cloud.

```
publicacion_reportes.py --raiz <copia> --simular-retencion --detalle
```

| Concepto | Valor |
|---|---|
| Carpetas en `G:/reportes/vigentes` | 165 |
| Candidatas a baja | **140** |
| Archivos recuperables | **840** |
| Espacio recuperable | **1 262 359 227 bytes (1 203,9 MB)** |
| Protegidas: vigente | 1 |
| Protegidas: recientes | 2 |
| Protegidas: < 24 h | 20 |
| Protegidas: sin marcador | 2 (`accion_operacional_20261110_162733_284510`, `reporte_mobile_20261201_173118_413047`, retenidas también en la raíz de trabajo) |
| Sin evidencia en el registro | 0 |
| Turnos con publicación necesarios (5 por turno) | 28 (menos de un día de operación normal) |
| Duración de la simulación completa | 237 s |

Rango de las candidatas: de `reporte_mobile_20261127_152205_727249` a `reporte_desktop_reconciliado_v26_20261211_191814_289136`, a razón de ~9 MB y 6 archivos por carpeta.

Fuera del alcance: los 48 snapshots históricos de primer nivel `G:/reportes/<carpeta>` y `reportes/historicos`. Son la fuente del lector histórico, y la poda rotativa nunca los tocó.

## Validación

- Pruebas nuevas: 20/20.
- Pruebas base de publicación y custodia (`test_p0_informe_publicado`, `test_publicacion_reportes_p0`, `test_raiz_trabajo_aislada`, `test_estado_confirmado`): 42/42.
- Regresión amplia (selección de 266 archivos; excluidos los que instalan paddle):
  - base 218e3ca: 41 fallos, 3962 correctas;
  - rama: 41 fallos, idénticos uno a uno, y 3981 correctas (+19 nuevas);
  - tras los últimos ajustes, se repitieron los 19 archivos que tocan publicación y custodia: 13 fallos, todos de la base, y 348 correctas.

Todo con `ATLAS_DATA_DIR` sintético y sin token Cloud.

## Instalación (pendiente, no ejecutada)

Sólo Motor, y debe instalarse en ambos equipos. CASA primero; OFICINA cuando corresponda: un Motor anterior es compatible, pero no aplica las bajas en su vista de Drive.

Tras instalar, la retención actúa sola en los turnos que publican un reporte y en cada alineación del PULL. No hace falta ninguna limpieza manual.

Para verificar, repetir la simulación en el equipo: `bajas_registradas_pendientes_en_publicada` debe tender a 0 y `carpetas_publicadas` a ~3 + las últimas 24 h.

Reversión: volver al Motor anterior. El registro queda como un archivo custodiado inerte, y las carpetas ya borradas no son necesarias (su evidencia está en el registro de relaciones).

## Cierre previo a la instalación (14/12/2026)

Se agregaron 4 pruebas en `ConvivenciaOficina`, con Drive modelado como espejo bidireccional (`DriveEspejo`). Cada equipo sube sus altas, modificaciones y bajas, y recibe las del servidor. Una baja remota no borra un archivo modificado localmente. Un equipo sin sincronizar equivale a uno desconectado.

| Escenario | Resultado |
|---|---|
| CASA con Motor nuevo y OFICINA con Motor anterior. OFICINA opera antes de que Drive le replique las bajas, con su `reportes/vigentes` perdido (trae todo desde su Drive desactualizado) y publica 6 reportes. | Ninguna carpeta dada de baja vuelve al servidor de Drive, a ninguna vista G:, ni a la raíz de trabajo de CASA. El vigente está publicado. |
| OFICINA (Motor nuevo) desconectada 9 días con copias locales y Drive desactualizado. CASA compacta el registro (bajas olvidadas). OFICINA reconecta y el PULL corre antes que Drive. | Sin reaparición: las copias viejas de OFICINA no se suben, porque Drive no tiene cambios locales que subir. |
| Lo mismo con OFICINA en Motor anterior. | Sin reaparición. |
| Fuera del Motor: un cliente Drive que pierde su caché vuelve a subir copias viejas después de compactar. | Son candidatas comunes otra vez (marcador, antigüedad y evidencia). Salen de Drive en los turnos siguientes con el límite por turno, y nunca entran a la raíz de trabajo de CASA. |

**Emulación del Motor anterior** (`motor_anterior()`). Anula exactamente los caminos que agrega d348adc:

- poda local sin registro;
- `_aplicar_retencion` y `_retencion_bajo_turno` vacíos;
- publicar y traer sin filtro de bajas.

La única diferencia residual con 218e3ca: el Motor anterior podría copiar a su raíz local una carpeta apartada `.X.atlas_baja.tmp`, si existe en su Drive justo en ese momento y su `reportes/vigentes` local falta. Sólo es local y nunca se publica, porque el Motor anterior sólo publica lo que escribe su turno y el vigente.

**Conclusión:** la convivencia con OFICINA en el Motor anterior es segura. No hay riesgo demostrado y no fue necesario corregir código. La eliminación se instala habilitada en CASA.
