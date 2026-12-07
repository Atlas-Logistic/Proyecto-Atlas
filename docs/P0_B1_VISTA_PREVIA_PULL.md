# P0 B1: vistas previas desde Desktop mientras PULL tiene el escritor (07/12/2026)

Estado: IMPLEMENTADO Y VALIDADO EN AISLAMIENTO. **No instalado.** Cierre funcional
(ficha, obsoletas, tiempos) al final de este documento. Continúa
Motor 7891de0 (consultas B1 sobre estado confirmado, `docs/P0_B1_CONSULTA_PULL.md`)
y Desktop a9005a4. Las consultas no se rediseñan; Mobile e identidad no se tocan.

## Qué cambia

- **Motor `atlas_core/vista_previa_b1.py`** + `b1_operador_cli.py --vista-previa-confirmada --sesion S`.
  - La vista previa la calcula el mismo `OperadorB1`, pero sobre una **mesa
    desechable**: copia privada de la lectura confirmada ya validada
    (`instantanea_b1.preparar_lectura_confirmada`), en la caché local de la
    empresa. Nunca la raíz viva.
  - **Sin escritor:** sin lease ni credencial del árbitro en el proceso
    (`ATLAS_CLOUD_MOTOR_*` retiradas mientras corre), `ATLAS_DATA_DIR` /
    `ATLAS_CATALOGOS_DIR` apuntan a la mesa, `capa.ejecutar` bloqueado.
  - **Falla hacia el turno, nunca hacia un resultado dudoso:** responde
    `REQUIERE_TURNO` (y Desktop sigue por el canal con turno, como antes) si
    el texto es una confirmación, si la vista previa intentaría ejecutar,
    escribir en la mesa algo distinto de la conversación y el registro de
    previews, leer una raíz viva o un archivo confirmado que la copia no trae
    (gancho de auditoría), o si no hay estado confirmado verificable.
  - **Propuesta persistida fuera del turno operacional**, aislada por empresa,
    usuario y sesión:
    `<LOCALAPPDATA>/Atlas[/empresas/<id>]/cache/vistas_previas_b1/<sha256(usuario)[:24]>/<sesion>/<conversacion>.json`
    con la entrada de la conversación y los previews (token, `huella_base`,
    expiración) que la capa canónica registró. Se valida empresa, usuario,
    sesión y conversación al leerla; se purga a las 24 h.
  - **Cancelar** («no») con propuesta propia la descarta sin turno.
  - **Confirmar** («sí») va siempre con turno (`b1_operador_cli --sesion S`
    por el canal Desktop de siempre). Bajo el turno y **antes de escribir
    nada**, cada preview de la propuesta de *ese* usuario y sesión se vuelve a
    planificar sobre los datos vigentes (sólo lectura) y se compara su
    `huella_base` (valores originales) y su vencimiento. Si cambiaron:
    **`PREVIEW_OBSOLETO`** — «No se aplicó nada: los datos cambiaron desde la
    vista previa. Solicita una nueva vista previa.» —, la propuesta se
    descarta y la raíz queda byte a byte igual (nada que publicar). Si siguen
    vigentes, se importa a la raíz de trabajo y decide la confirmación
    canónica de siempre (que vuelve a comparar la huella; si aun así
    renovara, también se responde `PREVIEW_OBSOLETO`).
  - Una instrucción nueva que necesita turno reemplaza la propuesta, como
    reemplazaba el pendiente.
  - **Permisos vigentes:** el proceso con turno pasa por la puerta de
    identidad de siempre (`desktop_operacion_cli`, `b1_operador_cli`, permiso
    CORREGIR); el usuario de la sesión vigente es el que busca la propuesta, y
    la de otro usuario o sesión no existe para él.
- **Motor `atlas_core/desktop_operacion.py`:** acción `vista_previa` sin
  `sesion()` (sin lease ni turno), sólo para `b1_operador_cli.py` con
  `--vista-previa-confirmada --sesion`; el gancho de auditoría limita las
  escrituras a la caché local de la empresa y los temporales.
- **Desktop `main.js` (`atlas:b1-atender`):** si la consulta responde
  `REQUIERE_OPERADOR`, el canal autorizado y el Motor lo admite (lo detecta en
  su CLI), pide primero la vista previa sin turno con una sesión aleatoria por
  ejecución de Desktop; si el Motor responde `REQUIERE_TURNO` o el canal falla,
  sigue con turno como antes, con la misma sesión. Perfil sintético y Motor
  anterior: sin cambios.

## Validación (datos sintéticos, sin producción)

Arnés `scripts/validacion_vista_previa_b1_pull/validar.py` (montaje de
`validacion_consulta_b1_pull`): equipo aislado con Motor clonado en 277f8c3,
Desktop empaquetado real por CDP (`atlasAPI.b1Atender`), PULL real
(`pull_pc_nuevo.ps1`, OCR RapidOCR real, ráfaga de 6 envíos Mobile, ~900 guías
previas) y Worker 2dbec1e local sobre D1/R2 en memoria. Mismo Motor y
escenario; cambia sólo Desktop. Tiempo = desde la solicitud en la ventana
hasta que la vista previa llega a ella.

| | antes (asar 91A42A7E = Desktop a9005a4) | después (candidato F95CD9C3) |
|---|---|---|
| Checks | 12/20 | **21/21** |
| Reposo: individual / múltiple | 2,62 / 1,91 s | 2,38 / 1,59 s |
| Cancelar | 1,53–1,72 s | 1,27–1,30 s |
| **PULL con turno**: vistas previas | 1 (individual), **13,62 s**, esperó el turno | 8 (4 individuales + 4 múltiples), mediana 4,03 / 2,36 s, máx 4,23 s, sin esperar |
| PULL durante las vistas previas | **cedió** tras 1 de 6 envíos | procesó y confirmó 6/6, sin ceder |
| Generar y cancelar no modifica D, L, local ni Cloud | no: publica conversación y registro de previews (v1→v13) | sí, byte a byte, versión igual |
| Confirmar individual / múltiple | EJECUTADA (múltiple no medida: PULL cedió antes) | EJECUTADA / EJECUTADA, en Cloud |
| Propuesta obsoleta (otra corrección del mismo peso antes) | `PREVIEW_RENOVADO` (ofrece otra propuesta) y publica | **`PREVIEW_OBSOLETO`**, pide nueva vista previa; nada publicado (v122→v122) |
| Propuesta de otra sesión (Desktop relanzado) | se ejecuta | no se confirma (`SIN_PREVIEW_PENDIENTE`) |

Cada vista previa durante PULL declara la versión confirmada leída (19 → 64
mientras PULL confirmaba lote a lote). Única diferencia admitida en el
rechazo: `escritor_operativo_relevo.json` de la carpeta local (registro del
lease que exige tomar el turno; no es dato operacional). Una corrida previa
con 2945c2b dio 20/21 sólo por ese archivo; la primera versión (d83c1c4)
importaba antes de revalidar y publicaba la conversación (v122→v129, D
igual): de ahí la revalidación sin escritura.

El candidato F95CD9C3 es 91A42A7E extraído con `main.js` reemplazado por
Desktop ab1cf77 (el `main.js` del asar era idéntico a a9005a4 sin CR);
3771 archivos, misma lista, `app.asar.unpacked` idéntico.

Pruebas:
- Motor `tests/test_vista_previa_b1_sin_turno.py` 14/14: individual, múltiple
  y lote de ficha sin tocar la raíz; aislamiento por usuario, sesión y
  empresa; cancelar sin turno; confirmar con turno; obsoleta y expirada sin
  escribir; instrucción nueva reemplaza; otra sesión/usuario no confirma;
  lectura de raíz viva → turno; sin estado confirmado → turno; canal Desktop
  `vista_previa` sin lease y acotado. Regresión focal (66 archivos B1,
  identidad, aislamiento, `test_desktop_operacion`): base 7891de0 1264 ok + 1
  falla preexistente (`test_b1_choferes_estado_lote::test_bandeja_se_reconcilia_una_sola_vez`);
  candidato 1278 ok + la misma.
- Desktop `b1_canal_operacional.test.js` (+3) y `b1_lectura_confirmada.test.js`
  (+1). Suite completa: base a9005a4 1615 ok / 10 fallas preexistentes;
  candidato 1619 ok / las mismas 10.

Nota: con nombres de prueba largos el lote de ficha falla por MAX_PATH bajo
`%TEMP%` (ya conocido); la prueba usa un nombre corto.

Evidencia: `C:/Atlas/pruebas/p0-b1-vista-previa-pull-20261207/evidencia`.

## Pendiente / límites

- Sin instalar. Desktop y Motor pueden instalarse en cualquier orden.
- La vista previa necesita la marca local de custodia (cualquier PULL o
  corrección la deja); sin ella, todo sigue con turno como antes.
- La ventana muestra `PREVIEW_OBSOLETO` como respuesta informativa con el
  mensaje del Motor (sin etiqueta propia: `src/atlas_viajes.html` fuera de
  esta reserva).
- La sesión vive lo que dura Desktop: al relanzarlo, una propuesta sin
  confirmar se pide de nuevo (queda en la caché y se purga a las 24 h).
- El lote de ficha (`@ficha-lote:`) también se previsualiza sin turno (prueba
  unitaria; el arnés Desktop cubre lenguaje natural individual y múltiple).
  Lo que la mesa no puede representar fielmente sigue con turno
  (`REQUIERE_TURNO`), como antes.
- La primera confirmación tras PULL sigue esperando el turno como siempre
  (ese es el punto de escritura).

## Cierre funcional (07/12/2026): ficha, obsoletas y tiempos de confirmación

Motor 9a22fda + arnés 4de0d1e (sobre 4a2eeec); Desktop 2d9b1ad (sobre
ab1cf77). **No instalado.** Candidato asar **6FC0BF0A** en
`C:/t/b1f/desktop-cierre` = F95CD9C3 con `main.js`, `src/atlas_viajes.html` y
`src/b1_ficha_consulta.js` de 2d9b1ad (los tres del asar eran idénticos a
ab1cf77 sin CR); 3771 archivos, misma lista, `app.asar.unpacked` idéntico.

### Qué cambia

- **Obsoleta visible (Desktop).** `PREVIEW_OBSOLETO` tiene estado propio,
  «Vista previa obsoleta · no se aplicó nada» (alerta), en el panel B1, la
  ficha, las tarjetas de Revisión y el panel de faltantes; nunca ofrece
  «Sí, aplicar». «Solicitar nueva vista previa» repite la MISMA instrucción
  (panel y tarjetas); en la ficha conserva los valores escritos, relee la
  ficha (datos vigentes) y vuelve a pedir la vista previa del lote (descarta
  los valores que ya quedaron vigentes). El indicador de progreso termina con
  el mismo texto. Antes se mostraba como «Respuesta de Atlas» informativa, sin
  acción.
- **Tiempos de confirmación (sólo medir).** `atlas_core/medicion_etapas.py`:
  una operación Desktop con turno (acción `script`) devuelve `tiempos` con
  tiempo **exclusivo** por etapa, que suma el total: `espera_turno`
  (`_adquirir_con_espera`), `aplicacion` (el script), `reporte`
  (`_regenerar_reporte`), `custodia_cloud` (`alinear`, `diario` =
  `anotar`/`custodiar_conjunto`, `confirmar` = cierre de custodia y
  publicación), `liberacion_turno` y `otros`. Fuera de una medición los
  envoltorios no hacen nada; no escriben estado. Desktop (`atlas:b1-atender`)
  añade `tiempos_operacion` = tramos propios (consulta, intento sin turno,
  proceso con turno, total) + `motor`.

### Validación (arnés `validar.py ... 6 cierre` → `validar_cierre.py`)

Mismo montaje (Desktop empaquetado real por CDP, PULL real con OCR y ráfaga
de 6 envíos, Worker 2dbec1e local, datos sintéticos) con dos viajes de dos
guías. Se reutiliza el arnés; de las 21 comprobaciones anteriores sólo se
repiten el montaje, PULL y Drive coherente. **19/19** con el candidato
6FC0BF0A (dos corridas previas: 19/19 con 7957E64F y 18/19 por un criterio
del arnés que buscaba el valor anterior en el mensaje y no en el detalle).

- Mientras PULL retiene el escritor, desde la ventana (clics y campos
  reales): la ficha del viaje 0000800500 (2 guías, editable) abre en 1,1 s;
  «Editar ficha» + 3 cambios en 2 guías («3 cambios pendientes»); «Revisar
  cambios» muestra la revisión en 4,9 s, `SIN_TURNO`, con PULL aún dueño.
  «Confirmar cambios» durante PULL espera el turno (PULL cede tras el envío
  en curso, código 0), aplica los 3 valores en L y Cloud y relee la ficha
  («Ficha · actualizada», «Cambios confirmados»).
- Panel B1: propuesta obsoleta → etiqueta y mensaje de obsoleta, sin «Sí,
  aplicar», D/L/local/Cloud y versión sin cambios; «Solicitar nueva vista
  previa» muestra la vigente (anterior 11.111) y se aplica (22.222).
- Ficha: obsoleta → «Ficha · vista previa obsoleta», valores escritos
  conservados (2 pendientes), nada publicado; nueva vista previa con el
  valor vigente (21.000) y se aplica (19.000 / 20.000).

Tiempos de confirmación (corrida final, segundos):

| Confirmación | ventana | IPC | consulta | intento sin turno | proceso con turno | Motor | espera turno | aplicación | informe | custodia Cloud | liberación | otros |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Ficha (3 cambios, 2 guías) durante PULL | 14,17 | 12,75 | 1,31 | 0,62 | 10,82 | 10,59 | **5,09** | 1,81 | 3,23 | 0,39 | 0,00 | 0,07 |
| Individual (peso) en reposo | 6,64 | 6,53 | 0,63 | 0,59 | 5,31 | 5,08 | 0,05 | 1,28 | **3,20** | 0,49 | 0,00 | 0,06 |
| Múltiple (adicional 2 guías) en reposo | 3,08 | 2,99 | 0,63 | 0,59 | 1,77 | 1,54 | 0,05 | 1,01 | 0,00 | 0,43 | 0,01 | 0,05 |
| Ficha (2 cambios) en reposo | 8,09 | 6,81 | 0,63 | 0,59 | 5,59 | 5,36 | 0,04 | 1,62 | **3,31** | 0,35 | 0,01 | 0,05 |

«ventana» incluye la relectura de la ficha tras aplicar; «proceso con turno −
Motor» (~0,23 s) es el arranque de Python. Custodia Cloud se reparte en
alinear ~0,03, diario 0,24–0,41 y confirmar 0,05–0,07 (Worker local: sin
latencia de red real). Lectura: en reposo la etapa dominante es el informe
(~3,2–3,3 s, 60 % del Motor); durante PULL se suma la espera del turno
(~5 s = terminar el envío en curso); la confirmación además paga ~1,2 s de
consulta + intento sin turno antes de tomar el turno. La adición múltiple no
regenera informe. Primera corrida, mismos órdenes (ficha durante PULL 15,4 s,
espera 5,0, informe 3,8). **No se optimizó ninguna etapa.**

Pruebas: Motor `tests/test_medicion_etapas.py` 5/5; regresión focal (la de
arriba + acciones, custodia, diario, lease, exclusión, edición de ficha,
coexistencia) base 4a2eeec 1454 ok + 1 falla preexistente, candidato 1459 ok
+ la misma. Desktop `test/b1_vista_previa_obsoleta.test.js` (4) y
`b1_canal_operacional.test.js` (+3); suite completa 1622 ok / las mismas 10
fallas preexistentes. Evidencia `.../evidencia/cierre`.

Límites: aprobaciones (P1.4) siguen mostrando la obsoleta como respuesta
informativa; en el panel de faltantes la nueva vista previa es «Ver
propuesta» (el valor queda escrito). Sin corrida «antes» del modo cierre: el
Desktop anterior no tenía estado ni botón para la obsoleta (código) ni el
Motor anterior declaraba tiempos.
