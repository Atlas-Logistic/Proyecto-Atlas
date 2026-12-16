# Inventario maestro de Atlas: auditoría integral del 16/12/2026

Auditoría exclusivamente diagnóstica, de sólo lectura. Claude Code, en OFICINA (equipo JAVO). Reserva en `COORDINACION.md` (`ae520b1`).

No se corrigió código, no se instaló nada, no se ejecutaron migraciones y no se modificaron datos operativos. Los worktrees y reservas de Codex no se tocaron.

**Regla aplicada.** Una funcionalidad figura como «validada operativamente» sólo con evidencia de uso real: registro de acciones auditadas, datos vigentes, logs de ciclo o evidencia de instalación con casos reales. Que exista su código no basta.

Documentos de esta auditoría:

- este inventario;
- [Diagnóstico de los 26 fallos de la regresión](DIAGNOSTICO_26_FALLOS_REGRESION.md);
- [Diagnóstico del contador de ~670 al ingresar guías](DIAGNOSTICO_CONTADOR_670_INGRESO_DESKTOP.md);
- [Lo que no se pudo comprobar](NO_COMPROBADO.md);
- [`evidencia/`](evidencia/): ramas no integradas, regresión, suite completa y comandos.

## 1. Línea base verificada

| Componente | CASA | OFICINA | Evidencia |
|---|---|---|---|
| Motor | `2dfb400` desde 15/12 14:48 | `2dfb400` desde 16/12 07:31; Estable limpio (`git status` vacío) | CASA: `origin/kit/p0-ruta-20261215:scripts/migracion_p0/ruta_20261215/evidencia/CASA.md`. OFICINA: `git -C Proyecto-Atlas-Estable log -1` y `origin/kit/oficina-p0-integral-20261215` (`f15f7cd`). |
| Desktop | `95d47b7`, ASAR `A9A0342E` | `95d47b7`, ASAR `A9A0342E` (huella recalculada hoy) | `Get-FileHash …\Atlas Viajes\resources\app.asar` |
| Cloud Worker | Común: `818dd464` = código `dd8b61e` (observabilidad, 02/12) | ídem | Verificado el 07/12, en sólo lectura con wrangler, en `Atlas-Mobile-Cloud:docs/CONSOLIDACION_CLOUD_20261207.md` §1. **Después del 07/12, sin comprobar.** |
| PWA Mobile | Común: 0.17.23 (`8f10a61`) | ídem | Ídem |
| D1 | Migraciones 0001–0012 (la última, 0012, el 16/11) | ídem | Ídem |
| PULL | Activo según la evidencia del kit del 15/12 | Tarea `Atlas Mobile - PULL Cloud a Motor` cada ~5 min. Hoy: ciclos con FIN 0, salvo 3 con código 1 por `ESCRITOR_LOCAL_OCUPADO` (10:26 y 10:30, durante un ingreso Desktop; 11:20, sin atribuir) | `%LOCALAPPDATA%\Atlas\logs\pull_ciclos\*.log` |
| Custodia | v3889 el 15/12 | v4040, 1.804 archivos, 0 distintos (09:4x); diario 9145 abierto (permanente) | `COORDINACION.md` (comprobación posterior a la integral) |
| Identidad MBT | `exigir_identidad = True` desde 07/12 21:38 UTC (registro común en Drive) | ídem | Auditoría de `catalogos_privados/desktop_usuarios.json` (sólo campos no sensibles) |
| Mantenimiento de almacenamiento | Activo; tarea diaria; limpieza real del 11/12 | Tarea `Ready`, **nunca ejecutada**; primera ejecución el 17/12 a las 03:40 | `Get-ScheduledTaskInfo` (`LastRunTime` 1999 = nunca) |

Estado vivo de los datos (MBT, raíz publicada, 16/12 ~10:31):

- 979 documentos y 815 viajes: 726 confirmados, 18 en revisión y 71 pendientes por causa técnica.
- 14 decisiones pendientes, todas `DESTINO_NO_RESUELTO`.
- 28 pendientes técnicos, todos de `GEOCODIFICACION_ROUTING` y en espera de evidencia nueva.
- 516 envíos Mobile: 485 asociados, 29 en revisión y 2 pendientes de asociación.
- 788 decisiones aplicadas, 546 acciones auditadas, 205 eventos operacionales y 62 archivos en `fichas_digitales`.

## 2. Leyenda de estados

**D** desarrollada · **P** publicada en origin · **C** instalada en CASA · **O** instalada en OFICINA · **V** validada operativamente · **PAR** parcial · **DEF** defectuosa · **PEN** pendiente · **DIF** diferida · **SE** sin evidencia suficiente. «✓» = sí, «✗» = no, «?» = sin comprobar.

## 3. Inventario por funcionalidad

### 3.1 Ingreso, OCR y lectura documental

| Funcionalidad | D | P | C | O | V | Estado | Evidencia y observaciones |
|---|---|---|---|---|---|---|---|
| Ingreso manual Desktop bajo lease (`desktop_operacion.ingresar`) | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa y lenta | Ingreso real del 16/12 10:26 (493775, 493776): 325 s, sin error (`ingreso_tiempos.jsonl`) |
| Rendimiento del ingreso P0 (memoización territorial, reutilización OCR, medición por etapas; `2aa84d7`) | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa | Línea de tiempos real generada en OFICINA |
| Lecturas repetidas de catálogo (~670 por ingreso) | — | — | — | — | — | **PEN** (procesamiento global) | Ver el diagnóstico del contador (G1) |
| Custodia por evento de escritura en el ingreso (968 llamadas, 150 s) | — | — | — | — | — | **PEN** (riesgo P0 de latencia) | Ver el diagnóstico del contador (G2) |
| Reproceso de guías existentes con nuevas fotografías (`ac70767`) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no integrada | Pendiente de la compuerta de distribución de Codex; caso 493749 |
| RapidOCR en ingreso manual; Paddle/EasyOCR como respaldo | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa | Traza OCR del ingreso de hoy (`ocr.lectura` 21 s) |
| Ingesta PDF (páginas `archivo.pdf::pN`) | ✓ | ✓ | ✓ | ✓ | SE | Instalada | La prueba de extensiones quedó desactualizada (clase C) |
| Validaciones geométricas (obra, fecha, material por ítem) | ✓ | ✓ | ✓ | ✓ | SE | Instalada | Explican 5 pruebas desactualizadas (clase C) |
| Folio con cabecera OCR deformada (`058d982`, 18/11) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no integrada | 0/1 líneas en `2dfb400` |
| Filas de material omitidas, sólo métricas (`061e997`, 19/10) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no integrada | 0/8 líneas en `2dfb400` |
| Corrección sin OCR de destinos con etiqueta compuesta (`318e80c`, 02/11) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no integrada (ensayo) | 0/8 líneas en `2dfb400` |
| Perfiles documentales para la 2ª empresa (`2ae8738`, 18/11) e ingreso multiempresa (`f4b7775`, 19/11) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no integrada | `atlas_core/perfiles_documentales.py` e `ingreso_multiempresa.py` no existen en `2dfb400` |

### 3.2 Revisión, B1 y decisiones

| Funcionalidad | D | P | C | O | V | Estado | Evidencia y observaciones |
|---|---|---|---|---|---|---|---|
| Bandeja «Revisión de Atlas» (tarjetas agrupadas + casos Mobile) | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa | 14 tarjetas; contador actualizado en cada repintado (`1af8dd0`, en `95d47b7`) |
| Edición de ficha B1 por lotes, todo o nada (folio, peso, materiales, RUT) | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa, con riesgo latente | 230 `DOCUMENTO_CORREGIR_CAMPO`, el último el 15/12. Falla con rutas de más de 260 caracteres (clase B). |
| RUT de chofer/cliente en ficha B1 (`74b7ddb`, Motor) | ✓ | ✓ | ✓ | ✓ | SE | Instalada | Commit equivalente por patch en `2dfb400`. La rama Desktop `be6fdfe` no es ancestro de `95d47b7`, pero `b1_ficha_consulta.js` contiene la edición de RUT. |
| Destino operacional desde B1 | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa | 150 `DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL`, el último el 15/12 |
| Recalcular ruta desde B1 o Revisión (`2dfb400`) | ✓ | ✓ | ✓ | ✓ | ✓ (1 caso) | Operativa, con cambio de idempotencia | 1 `DOCUMENTO_RECALCULAR_RUTA` aplicado (493294, 15/12 20:42 UTC). 2 pruebas afectadas (clase D). |
| Tarjeta de ruta pendiente para destino confirmado | ✓ | ✓ | ✓ | ✓ | SE | Instalada | Explica 1 prueba desactualizada (clase C) |
| Contradicción de origen desde Mobile → tarjeta `ORIGEN_NO_CONFIRMADO` | ✓ | ✓ | ✓ | ✓ | ✗ | **DEF (probable)** | Regresión `d0f8bf2` del 05/10 (bisección). Diagnóstico de los 26 fallos, clase E. |
| Consultas B1 sobre el último estado confirmado y vista previa sin turno | ✓ | ✓ | ✓ | ✓ | SE | Instalada | Desktop `a9005a4`/`2d9b1ad` ancestros de `95d47b7`; Motor `_vista_previa` |
| Comunas por entrega en B1 (P1.6.1–P1.6.4: `7893f18`, `ddf71c2`, `52c3a77`, `1a43bf9`) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no integrada | `recuperacion_comuna_b1.py` no existe en `2dfb400`. Desktop `65eaab9` no es ancestro de `95d47b7`. |
| Incidencias documentales | ✓ | ✓ | ✓ | ✓ | — | **DIF** (suspendidas a propósito) | `dd656c2` en `2dfb400`. WIP de atribución en `07c984e`/`eb000d8`. |
| Observaciones en lote (B1) | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa | 10 `VIAJE_AGREGAR_OBSERVACION`, la última el 26/11 |
| Errores documentales AZA | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa (uso esporádico) | 4 confirmaciones, la última el 28/10 |

### 3.3 Viajes, rutas, informes y adicionales

| Funcionalidad | D | P | C | O | V | Estado | Evidencia y observaciones |
|---|---|---|---|---|---|---|---|
| Reconstrucción de viajes e informe vigente | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa | Informe `reporte_desktop_reconciliado_v26_20261216_132842_568651`: 815 viajes |
| Rutas y kilómetros (OpenRouteService con caché) | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa y parcial | 885 `RUTA_CALCULADA`, 69 `REQUIERE_REVISION`, 1 `SIN_CREDENCIAL`; 28 pendientes técnicos de geocodificación |
| Consolidación de entregas (`218e3ca`) y normalización de direcciones v2 (`ca8df09`) | ✓ | ✓ | ✓ | ✓ | ✓ (CASA) | Operativa | Kits del 14/12 con casos reales (viaje 0000370628, guía 463990) |
| Retención de reportes rotativos (`6d86b6a`) | ✓ | ✓ | ✓ | ✓ | ✓ CASA / SE OFICINA | Instalada | El kit de CASA verifica dos ciclos. En OFICINA, sin evidencia propia. |
| Adicionales por viaje (`b0b42e4`) | ✓ | ✓ | ✓ | ✓ | SE | Instalada | En la línea de `2dfb400` |
| Informe PDF MBT, fecha por bloque (Desktop `c98f2fd`) | ✓ | ✓ | ✓ | ✓ | SE | Instalada | Ancestro de `95d47b7`; sin evidencia de uso |
| Telemetría GPS para selección de vehículo | ✓ | ✓ | ✓ | ✓ | PAR | Parcial | `estado_telemetria`: 316 `SELECCIONADO`, 48 `SIN_HISTORICO`, 26 `VEHICULO_NO_ENCONTRADO`, 589 vacíos |
| Eventos operacionales | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa | 205 eventos (202 activos) |
| Optimización del informe (`37460d6`) y de las correcciones (`827fb91`) | ✓ | ✓ | ✓ | ✓ | SE | Instaladas | Equivalentes por patch o por líneas en `2dfb400` |

### 3.4 Catálogos y fichas digitales

| Funcionalidad | D | P | C | O | V | Estado | Evidencia y observaciones |
|---|---|---|---|---|---|---|---|
| Catálogos de clientes, destinos, obras y plantas | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa | Acciones `OBRA_*`, `DESTINO_*`; 3 `DESTINO_CONSOLIDAR_DUPLICADO` (el último el 14/12) |
| Caché de validación de catálogos (`a520d47`) | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa, insuficiente | No evita las ~670 relecturas (G1) |
| Alta y asignación de vehículos/choferes desde Desktop (`f638430`; Desktop `ea51d8e`, `ec50547`) | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa | 14 `CHOFER_ASIGNAR_VEHICULO`, el último el 11/12 |
| Fichas digitales: licencias, documentos de vehículo y rampla | ✓ | ✓ | ✓ | ✓ | PAR | Parcial | 62 archivos en `fichas_digitales/MBT`. El circuito Cloud de documentos depende de `DOCUMENTOS_FICHAS_HABILITADO` (sin comprobar). |
| Asociaciones de vehículos verificadas en fichas (`f2dc561`, 27/10) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no integrada | 0/8 líneas en `2dfb400` |
| Base geográfica local (importador OSM) | ✓ | ✓ | ? | ? | SE | SE | `importar_base_local_osm.py` existe; sin evidencia de uso productivo |

### 3.5 Mobile, Cloud, PULL y sincronización

| Funcionalidad | D | P | C | O | V | Estado | Evidencia y observaciones |
|---|---|---|---|---|---|---|---|
| Recepción Mobile → Cloud → PULL → Motor | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa | 516 envíos; ciclos PULL FIN 0 cada ~5 min |
| Transporte nuevo desde Revisión Mobile (`2df493c`) | ✓ | ✓ | ✓ | ✓ | ✓ CASA | Operativa | 493585 confirmada en 0000376322 (kit del 14/12) |
| PWA 0.17.23: captura integrada, documentos de rampla, emisiones | ✓ | ✓ | ✓ | ✓ | SE | En producción | `8c86c9d`, `a6313c9` y `0865aa1` son ancestros de `8f10a61` |
| Mobile 0.17.24: plantas por empresa (`94099ef`) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no desplegada | |
| Mobile 0.17.13: observación en MAYÚSCULAS (`d235a0f`) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no desplegada | No es ancestro de `8f10a61`; no hay `toUpperCase` en la PWA de producción |
| Plantas configurables por empresa (Motor `4b6ba30`, Cloud `fcc2051` con D1 0013, Mobile `94099ef`) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no integrada | `cloud_plantas_mobile.py` no existe en `2dfb400`; D1 llega hasta 0012 |
| Consolidación Cloud del 07/12: identidad administrativa, cuentas Mobile administradas, límite de intentos (0013–0017) | ✓ | ✓ | — | — | ✗ | Publicada, **no desplegada** | `integracion/cloud-consolidada-20261207` (`33f90c4`). Producción: «lo administrativo responde 503». |
| Cuenta Mobile del chofer gestionada desde su ficha (Desktop `80d46e2`) | ✓ | ✓ | ✓ | ✓ | ✗ | **PAR**: interfaz instalada, backend no desplegado | Depende de la consolidación Cloud |
| Transferencia comprimida de custodia (Motor `d910d97`; Worker `2dbec1e`) | ✓ | ✓ | Motor ✓ | Motor ✓ | ✗ | **PAR**: el Motor lo admite, pero el Worker de producción no | `2dbec1e` no está en `dd8b61e` |
| Descargas de objetos con 60 s de inactividad (`949cbe4`) | ✓ | ✓ | ✓ | ✓ | SE | Instalada | `INACTIVIDAD_DESCARGA = 60.0` en `2dfb400`, l. 116 |
| Cierre administrativo de diarios superados (`db791c8`) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no integrada | El diario 9145 sigue abierto con marca permanente |
| Cesión incremental del PULL antes de publicar un lote (`5efb54f`) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no integrada | `recuperacion_incremental.py` con 0/8 líneas |
| Motivo explícito cuando no se adquiere el escritor Cloud (`03b802f`); custodia acotada del PULL (`a6eda89`, 2/6 líneas); diagnóstico de reintentos (`7875e9f`) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicadas, no integradas (o parciales) | |
| Reconciliación de bandeja por envío Mobile **sin alcance focal** (`d0f8bf2`) | ✓ | ✓ | ✓ | ✓ | — | **DEF / global** | Diagnóstico del contador, G4 |

### 3.6 Autenticación, multiempresa, distribución y mantenimiento

| Funcionalidad | D | P | C | O | V | Estado | Evidencia y observaciones |
|---|---|---|---|---|---|---|---|
| Identidad y acceso Desktop (usuarios por empresa, `e1fa560`) | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa (exigida desde el 07/12) | Registro: `exigir_identidad = True`. Efecto colateral: 6 pruebas (clase A). |
| Cuentas recordadas (Desktop `bc804ce`) | ✓ | ✓ | ✓ | ✓ | SE | Instalada | Ancestro de `95d47b7` |
| Multiempresa: aislamiento de raíces y alta de empresa | ✓ | ✓ | ✓ | ✓ | ✗ | **PAR** | Sólo existe la empresa MBT. Falta el ingreso de guías de otra empresa (§3.1), las plantas (§3.5) y la parte Cloud. |
| Integración multiempresa conjunta (`f33a470`) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no integrada | 6 dependencias pendientes, según su propio documento |
| Distribución por kits y ramas `kit/*`, con retorno verificado | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa, manual | `kit/oficina-p0-integral-20261215`, `kit/p0-ruta-20261215` |
| Actualizador oficial y versión obligatoria (`2bf6960`, `8957eeb`, `1de28c9`) | ✓ | ✓ | ✗ | ✗ | ✗ | Publicada, no integrada | La distribución sigue siendo manual |
| Compuerta de distribución P0 (Codex) | en curso | ✓ | — | — | — | Reserva activa de Codex (no auditada por dentro) | `feat/p0-compuerta-distribucion-20261216` y el WIP de custodia `wip/p0-integracion-publicacion-20261216-NO-VALIDADO-NO-INSTALABLE` |
| Mantenimiento de almacenamiento | ✓ | ✓ (`2322d83`, `87a0e9d`) | ✓ | ✓ programado | ✓ CASA / ✗ OFICINA | Pendiente de su primera ejecución en OFICINA (17/12 03:40) | Fuera del Motor: `C:\Atlas\mantenimiento-oficina-0b33c67` |
| Mantenimiento de pendientes técnicos | ✓ | ✓ | ✓ | ✓ | ✓ | Operativa | `pendientes_tecnicos.json` actualizado el 16/12 a las 13:28 UTC |

## 4. Desarrollos publicados no integrados

Hay 194 ramas de origin con commits que no están en `2dfb400`. De ellas, 157 tienen cambios en código o scripts. La mayoría son ramas `kit/*` y `docs/*`, que contienen herramientas de distribución y evidencia, no funciones del Motor. Las funciones verificadas como **ausentes** de producción, comprobando archivos nuevos y líneas añadidas, están en las tablas de §3 y en [`evidencia/ramas_motor_no_integradas.md`](evidencia/ramas_motor_no_integradas.md).

**Advertencia de método.** «No ser ancestro» no implica estar ausente. Por ejemplo, `949cbe4`, `74b7ddb`, `96ecb05`, `37460d6`, `6a98af3`, `d910d97`, `42c704c`, `dd656c2`, `827fb91` y `e1fa560` sí están en `2dfb400`, por cherry-pick o reintegración. Cada caso se contrastó por asunto, patch-id, archivos y líneas.

Desktop: 36 ramas con código no equivalente a `95d47b7`. Las relevantes son las comunas B1 (`65eaab9`), el campo de materiales ampliado (`0b1b21b`), la identidad multiempresa en Desktop (`3a181d4`) y la prueba de refresco Mobile (`437855a`, sólo evidencia).

## 5. Duplicidades, componentes obsoletos y deuda técnica

| Tipo | Hallazgo | Evidencia |
|---|---|---|
| Duplicidad | Hay varias ramas por función: `feat/plantas-empresas-20261126` y `feat/plantas-configurables-20261125` apuntan al mismo `dc29287`; las comunas tienen 4 ramas encadenadas; hay ramas `respaldo/*` idénticas a `feat/*` en Mobile y Desktop | `evidencia/ramas_motor_no_integradas.md` |
| Duplicidad | Dos reconciliaciones de la bandeja por envío Mobile: la publicación más la pasada global de `d0f8bf2` | `mobile.py` |
| Obsoleto | 64 worktrees locales en OFICINA antes de esta auditoría (66 con los dos suyos), muchos sobre commits de octubre ya superados (`_wt_*`, `C:/Atlas/wt-*`) | `git worktree list` |
| Obsoleto | 25 ramas de agosto (`feature-*`, `hotfix-*`, de 39 a 55 commits cada una) nunca integradas | `evidencia/ramas_motor_no_integradas.md` |
| Obsoleto | La rama de trabajo de este clon (`feat/motor-ingreso-multiempresa-20261119`) se usa como bitácora de coordinación; su `COORDINACION.md` no coincide con el de `2dfb400` | `git log` |
| Deuda | Arnés de pruebas: los subprocesos ven el Drive real; hay pruebas que hacen `pip install` real; 8 pruebas están desactualizadas | Diagnóstico de los 26 fallos |
| Deuda | Custodia: una ida y vuelta Cloud por evento de escritura; el diario 9145 está abierto de forma permanente | Diagnóstico del contador (G2) |
| Deuda | Catálogos: ~670 relecturas completas por ingreso | Diagnóstico del contador (G1) |
| Deuda | Reconciliación «FOCAL» con `guias_objetivo` vacío ejecuta la batería completa (157–293 s) | `reconciliacion_tiempos.jsonl` |
| Deuda | `LongPathsEnabled = 0`; la copia del lote B1 queda cerca del límite de 260 caracteres | Diagnóstico de los 26 fallos, clase B |

## 6. Riesgos operativos

| # | Riesgo | Severidad | Evidencia |
|---|---|---|---|
| R1 | Ingreso manual de 325 s para 2 guías; 60 % es custodia Cloud y depende de la latencia del enlace | Alta | `ingreso_tiempos.jsonl` |
| R2 | Una contradicción de origen desde Mobile puede no generar tarjeta en Revisión (desde el 05/10) | Alta (sin casos reales confirmados) | Bisección `d0f8bf2` |
| R3 | La consolidación Cloud no está desplegada: el login Mobile no tiene límite de intentos (S6), las funciones administrativas Mobile responden 503 aunque Desktop ya muestre la interfaz, y Motor y Worker quedan desalineados en compresión | Media-alta | `CONSOLIDACION_CLOUD_20261207.md` §1 y §3 |
| R4 | El diario de custodia 9145 está abierto de forma permanente; el cierre de diarios superados (`db791c8`) no está integrado | Media | `COORDINACION.md`, `db791c8` |
| R5 | Las pruebas con subprocesos fallan en los equipos productivos desde el 07/12 y pueden ocultar regresiones reales | Media | Diagnóstico de los 26 fallos, clase A |
| R6 | OFICINA no tiene ejecución verificada del mantenimiento de almacenamiento | Media | Tarea nunca ejecutada |
| R7 | Distribución manual por kits; el actualizador oficial no está integrado | Media | §3.6 |
| R8 | La edición de ficha B1 falla con un perfil de usuario de ruta larga | Baja (latente) | Clase B |
| R9 | `ESCRITOR_LOCAL_OCUPADO` en el PULL durante los ingresos Desktop retrasa la recepción Mobile ~5 min por ciclo perdido | Baja | Logs de `pull_ciclos` |

## 7. Prioridades propuestas

| Prioridad | Acción propuesta (no ejecutada) | Motivo |
|---|---|---|
| P0 | Reducir el costo de custodia por evento en el ingreso: agrupar las anotaciones del diario por lote o fase, y no renovar el lease en cada escritura sin cambios | R1; 150 s medidos |
| P0/P1 | Corregir la pérdida de la tarjeta `ORIGEN_NO_CONFIRMADO` y volver focal la reconciliación post-publicación en Mobile (`d0f8bf2`) | R2 y G4 |
| P1 | Caché de objetos de catálogo por huella dentro de un proceso, o por generación | G1; ~26 s y ~670 relecturas |
| P1 | Aislar los subprocesos del arnés de pruebas respecto de la raíz real | R5; 6 fallos en la regresión y 124 en la suite completa |
| P1 | Decidir y planificar el despliegue de la consolidación Cloud (0013–0017 + Worker), con su procedimiento ya documentado | R3 |
| P1 | Integrar el cierre administrativo de diarios superados (decisión sobre el 9145) | R4 |
| P2 | Comprobar la primera ejecución del mantenimiento en OFICINA el 17/12 | R6 |
| P2 | Idempotencia y mensaje no técnico al repetir un destino vigente con ruta pendiente; fixture de plantas | Clase D |
| P2 | Rutas cortas en `cache\lotes_b1` o habilitar rutas largas | R8 |
| P3 | Actualizar las pruebas desactualizadas; limpiar worktrees y ramas superadas tras confirmar su integración | Deuda |
| P3 | Decidir el destino de las publicadas no integradas: comunas P1.6, folio con cabecera deformada, materiales omitidos, fichas de vehículos, perfiles documentales, actualizador | §4 |

## 8. Contraste con el Diario de pendientes y la documentación histórica

- **Diario de pendientes de Atlas: no localizado como archivo (ver la adenda §9: ya incorporado).** No se encontró un documento con ese nombre:
  - en el repositorio ni en sus ramas (`git grep`);
  - en Drive, con búsquedas del conector por título y por texto, ni en `G:\Mi unidad` hasta 4 niveles;
  - en los artefactos de claude.ai.
  
  El contraste se hizo contra las fuentes vivas equivalentes: `operacion/actual/pendientes_tecnicos.json` (28 pendientes técnicos), `decisiones_pendientes.json` (14), `COORDINACION.md` (reservas y cierres hasta el 16/12) y el índice de memoria de Claude Code. Ver [NO_COMPROBADO.md](NO_COMPROBADO.md).

- Coincidencias con la documentación histórica:
  - `P0_RENDIMIENTO_INGRESO_MANUAL_20261214.md` §6 ya proponía G1 (catálogos) y G3 (bandeja), que siguen pendientes;
  - `CONSOLIDACION_CLOUD_20261207.md` declara «No desplegada», y sin evidencia posterior de despliegue sigue igual;
  - `P0_REPROCESO_EVIDENCIA_FOTOGRAFICA_20261216.md` declara «No instalado», y se confirma.

- Discrepancias:
  - `COORDINACION.md` atribuye los 26 fallos a «preexistentes» sin clasificar. Esta auditoría encuentra que **1 es un defecto funcional probable** (clase E) y **2 los introdujo `2dfb400`** (clase D).
  - La memoria «Caché catálogos (A)» se presenta como cerrada, pero la caché sólo cubre la validación: la relectura sigue (G1).

## 9. Adenda del 16/12/2026: contraste con el Diario de pendientes

- El «Diario de pendientes de Atlas» se llevaba en conversaciones con Javier. Ya está escrito, con identificadores permanentes P-001 a P-024 contrastados con esta auditoría, en [`../DIARIO_PENDIENTES_ATLAS.md`](../DIARIO_PENDIENTES_ATLAS.md). Esto completa el contraste que §8 dejaba pendiente.
- **Corrección C-1.** La consolidación Cloud ya responde en producción en lo administrativo: `/api/admin/sesion` devuelve 401 y no 404 ni 503. Con eso:
  - la fila de §3.5 «Consolidación Cloud del 07/12» pasa de «no desplegada» a «desplegada al menos en identidad administrativa y cuentas Mobile; versión exacta sin trazar»;
  - la fila «Cuenta Mobile del chofer gestionada desde su ficha» queda **validada en el alta** (V-001, reporte de Javier del 16/12);
  - el riesgo R3 se reduce a «versión del Worker y migraciones 0013–0017 sin trazar».

  Detalle en el diario.
- **P-007.** La contraseña y el inicio de sesión de MBT están cerrados, por confirmación de Javier del 16/12.
