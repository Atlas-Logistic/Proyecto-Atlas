# P-028 · Revisión accionable desde la tarjeta (17/12/2026)

Estado: **desarrollado y certificado en entorno aislado. No instalado ni activado.**
No se escribió ningún dato operativo. No se aplicó ninguna decisión por Javier.

## Qué estaba mal (general, no solo las 13 tarjetas)

1. Una tarjeta de ruta de un destino ya confirmado solo ofrecía «Recalcular ruta».
   Si la causa no era transitoria, recalcular repetía el mismo fallo y la tarjeta
   volvía (bucle).
2. La tarjeta rechazaba datos del mismo documento que B1 sí sabe corregir
   (planta de origen, transporte, material, elección de ubicación, coordenada):
   «No entendí la corrección de el destino».
3. No había forma de dar el punto verificado de un destino confirmado. La frase
   de coordenada exigía el nombre exacto de un registro del catálogo.
4. Los motivos mostrados eran engañosos. SANTA ISABEL 585 mostraba
   «SIN_CONEXION» o «SIN_CREDENCIAL», aunque la causa real eran dos ubicaciones
   registradas a 535 m.
5. La identidad del catálogo no reconocía registros con la comuna escrita al
   final de la dirección ni con numeración OCR mixta («INTERIOR NUEVA O1148 SAN
   BERNARDO»). Por eso no reutilizaba un punto ya confirmado.

## Qué cambia

### Motor (rama `feat/p026-ocr-revision-recuperable-20261217`)

- **`DOCUMENTO_UBICAR_DESTINO`** (nueva acción, `acciones_operacionales.py` y
  `ubicacion_destino_humano.py`). Recibe el punto que la persona verificó, como
  enlace de Google Maps o coordenada, para el destino YA confirmado de la guía.
  - Nunca cambia la dirección ni la comuna.
  - Rechaza:
    - un punto fuera de Chile;
    - un punto fuera de la comuna según la base INE;
    - una coordenada de menos de 4 decimales;
    - un enlace corto `maps.app.goo.gl`, explicando cómo obtener el largo;
    - un destino que ya tiene varias ubicaciones registradas (ahí se elige, no se agrega);
    - el mismo punto ya registrado.
  - La vista previa:
    - lista las guías con ese mismo destino a las que se les calculará la ruta;
    - lista las que ya tienen ruta y no cambian;
    - si el punto reemplaza uno registrado, lo indica con la distancia entre ambos.
  - Al confirmar:
    - registra una entrada de ledger por guía, con `confirmado_por`;
    - deja la coordenada canónica confirmada en el catálogo (con historial), y los
      documentos futuros la reutilizan sin preguntar.
- **B1 desde la tarjeta de ruta** (`b1_operador.py`):
  - un enlace de Google Maps o una coordenada lleva a `DOCUMENTO_UBICAR_DESTINO`;
  - «es la N», «la ubicación correcta es la N» o «ubicación N» lleva a la elección
    de ubicación (`destinos_duplicados_b1`), usando el destino vigente de la guía;
  - una planta de origen escrita en cualquier tarjeta del mismo documento lleva a
    la acción focal de origen, sin aplicar esa otra tarjeta;
  - también se admiten transporte, material, fecha, peso, tracto, rampla, cliente
    y chofer, nombrados en cualquier tarjeta del documento. Pasan por vista
    previa y confirmación, y la tarjeta sólo se cierra si su propio problema
    queda resuelto. Antes, `test_b1_revision_tarjetas` exigía rechazar «el
    cliente es …» y «la rampla es …» en la tarjeta de peso; esas pruebas se
    actualizaron a la regla nueva (requisito 1) y se agregó una que comprueba
    la vista previa y que nada se escribe al cancelar;
  - «carro», «rampla» y «semirremolque» (y «patente del carro/semirremolque»)
    identifican la rampla, en la tarjeta («el carro es JK1234») y en el chat con
    la forma imperativa («corrige el carro de la guía N a JK1234»). La forma
    declarativa «la patente de la rampla de la guía N es X» **sigue sin
    interpretarse**: es ambigua con el error documental AZA (patente impresa
    frente a equipo operacional) y dos pruebas existentes lo protegen;
  - en una tarjeta de ubicación, si el catálogo tiene un destino CONFIRMADO de
    la **misma calle y comuna** con otro número, y su punto cae dentro de la
    comuna según INE, se propone («Usar esta dirección», con enlace a Google
    Maps). Máximo 3 números; si la calle tiene más, no se propone nada. La
    abreviatura «PDETE» se normaliza a PRESIDENTE.
- **Bloqueo real de cada tarjeta de ruta** (`contexto.bloqueo_ruta`, calculado
  en `decisiones_pendientes._revisiones_ruta_destino_confirmado`):

  | Bloqueo | Qué ve la persona | Acción desde la tarjeta |
  |---|---|---|
  | UBICACIONES_CONTRADICTORIAS | Mapa con candidatos, distancia entre ellos, «Abrir en Google Maps» por punto y «Ver ambas» | «Es la N» (B1 muestra antes las guías que cambian y las que no) |
  | ORIGEN | Planta desconocida o sin punto; falta transporte; destino = la misma planta de origen (señal, no corrección) | «El transporte es …», «la planta de origen es …» |
  | UBICACION | «Buscar el destino en Google Maps» | Pegar enlace o coordenada verificada, o corregir la dirección |
  | TECNICO | Nota «Atlas reintenta automáticamente (x de 5)» | Ninguna mientras reintenta (no cuenta como pendiente); al agotar los reintentos vuelve con «Recalcular ruta» |

  «Recalcular ruta» solo se ofrece cuando hay algo nuevo que calcular.
- **Elección de ubicación sin límite operativo** (`destinos_duplicados_b1.py`):
  - se eliminó el rechazo «máximo 60 rutas por confirmación»;
  - la vista previa muestra el impacto completo y pide una sola confirmación;
  - internamente, las consultas reales de ruta se espacian en tramos de hasta
    60 por minuto (ventana deslizante), dentro de la misma transacción
    atómica de lote (copia aislada, un único punto de publicación,
    recuperación y conciliación de `edicion_ficha_b1`). Si falla una parte, no
    se publica nada.
  - Las protecciones existentes se conservan: la vista previa obligatoria, la
    revalidación al confirmar, la validación territorial y el límite de 200
    cambios del lote de ficha, que no aplica a esta acción.
- **Identidad de destino** (`identidad_destino.py`): reconoce la comuna escrita al
  final de la dirección del catálogo y la numeración OCR mixta. Con eso, el
  reintento automático usa el punto confirmado (caso 493294).
- **Reintento** (`reintento_rutas_pendientes.VERSION` 2 → 3): cada intento fallido
  se repite una vez con la identidad corregida.

### Desktop (rama `feat/p028-revision-accionable-20261217`, cfe13ec)

- `src/revision_ruta_ui.js` (nuevo): bloque de la tarjeta, enlaces validados y
  puntos del mapa.
- `src/atlas_viajes.html`:
  - mapa Leaflet en la tarjeta con los mismos tiles por IPC de la pestaña GPS
    (el renderer sigue sin red);
  - botones «Es la N»;
  - nota de rutas en reintento automático, fuera del contador de Revisión.
- `src/decisiones_pendientes_ui.js`: el texto de la tarjeta usa la explicación
  del bloqueo real.
- `src/network_policy.js`: solo `https://www.google.com/maps/…` se abre en el
  navegador del sistema. Se rechazan otro host, http, usuario/clave y otro puerto.
- No se tocó ninguno de los 5 archivos reservados de instalación.
- Con un Motor anterior (sin `bloqueo_ruta`) la tarjeta se ve exactamente igual
  que hoy.

## Las 13 tarjetas en la copia aislada (sin aplicar nada)

| Guía | Bloqueo detectado | Qué puede hacer Javier desde la tarjeta | Comprobado en copia |
|---|---|---|---|
| 473425, 485208, 485242, 493364, 493365 | UBICACIONES_CONTRADICTORIAS (SANTA ISABEL 585, 2 puntos) | Comparar en el mapa y «Es la 1» o «Es la 2» | «es la 1»: vista previa de 6 guías (incluye 482458); 91 ya llegan a ese punto y no cambian. «es la 2»: vista previa con las 97 guías y una sola confirmación. En una copia desechable se confirmó: «98 de 98 cambios aplicados y verificados, publicados juntos» en 75,7 s, 97 entradas de ledger y ninguna tarjeta SANTA ISABEL restante. En producción **no se aplicó** |
| 488503 | ORIGEN (destino PANAMERICANA NORTE 18500 = planta AZA COLINA) | «la planta de origen es …» | Vista previa AZA RENCA: viaje de 2 guías (488503, 488504) |
| 484649 | ORIGEN (transporte «No encontrado») | «el transporte es 0000…» | Vista previa de corrección de transporte |
| 493294 | UBICACION con punto registrado (INTERIOR NUEVA O1148) | Ninguna: se resuelve solo con el reintento (VERSION 3) | Simulación offline: llega al cálculo de ruta con el punto del catálogo (solo falta la conexión) |
| 464699, 464746, 472541, 473638, 485038 | UBICACION sin punto | «Buscar en Google Maps», verificar, pegar enlace o coordenada | 473638 con punto en SAN BERNARDO: vista previa de 1 guía; con punto fuera de la comuna: rechazo explícito |

**464653 (PDETE RIESCO 2903, LAS CONDES).** Sobre una copia fresca de la
operación real (`raiz_vivo`), la tarjeta queda como UBICACION con la propuesta
«PDTE. RIESCO 5903» (destino confirmado del catálogo, dentro de LAS CONDES) y
el botón «la dirección es PDTE. RIESCO 5903, LAS CONDES». Al pulsarlo, B1
muestra la vista previa; con «sí» la acción queda EJECUTADA, la ruta se calcula
(proveedor simulado) y la tarjeta se resuelve. En producción sigue pendiente
de Javier: la propuesta es una sugerencia, no se aplica sola.

## Otras categorías de tarjeta (requisito 10)

Hoy la bandeja real solo tiene tarjetas de ruta. Se revisó por código y con una
matriz sintética:
- **Tipos:** las 15 categorías de tarjeta.
- **Frases probadas:** peso, fecha, patente, chofer, obra, planta, transporte,
  dirección, material y cliente.

Resultado: toda tarjeta admite las correcciones del mismo documento que B1 ya
sabe aplicar. Toda tarjeta ofrece «Ver guía original»: las que no tienen folio
usan el archivo del documento. Lo comprueba una prueba Desktop que dibuja las
15 categorías y verifica el botón y la zona B1 en cada una
(`test/p028_tarjetas_original_y_b1.test.js`, 15/15). Una observación:
- «la patente es X», sin decir tracto o rampla, solo se acepta en la tarjeta de
  vehículo, porque en las demás es ambigua.

## Certificación

- **Motor:**
  - pruebas propias: P-026 (`test_p026_documentos_sin_lectura`, `test_p026_fecha_ilegible`) y P-028 (`test_p028_ubicar_destino`, 43; `test_destinos_duplicados_b1`, 25);
  - suite completa: ver [regresion.md](regresion.md). No hay fallos nuevos frente a la base anterior a P-026 (`1aa1401`).
- **Desktop:** suite completa de 1740 pruebas, con los mismos 9 fallos previos que `95d47b7` limpio. Las «19» informadas antes incluían 10 que fallaban sólo porque al worktree le faltaba `node_modules`.
- **Fallos preexistentes:** clasificados en [fallos_preexistentes.md](fallos_preexistentes.md) y registrados como pendiente independiente P-031.
- **Copias aisladas** en `C:/Atlas/pruebas/tarjetas13-20261217/`:
  - `raiz`, `raiz_lote97` (desechable) y `raiz_vivo` (copia fresca de G:);
  - las tres sin `desktop_usuarios.json`;
  - con escritor sintético, red bloqueada por proxy y `ATLAS_CLOUD_MOTOR_TOKEN` fuera del entorno.

## Pendientes

1. **Instalación en CASA y OFICINA.** No autorizada todavía. La distribución remota está en `distribucion.md`.
2. **Sincronización CASA/OFICINA de las decisiones.** Viajan por el ledger y el catálogo custodiados (`estado_confirmado.SEMILLA_CARPETAS` incluye `operacion/actual` y `catalogos_privados`); no hay archivos nuevos fuera de la custodia. Se comprobará en el primer uso real.
3. **P-029** (fecha 2020 en la guía 473425), **P-030** (nombre de los archivos del informe) y **P-031** (fallos preexistentes, clase E) quedan registrados aparte en el Diario.
