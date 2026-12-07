# P0 B1: vistas previas desde Desktop mientras PULL tiene el escritor (07/12/2026)

Estado: IMPLEMENTADO Y VALIDADO EN AISLAMIENTO. **No instalado.** Continúa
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
