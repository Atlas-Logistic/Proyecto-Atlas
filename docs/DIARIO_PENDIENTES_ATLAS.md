# Diario de pendientes de Atlas

Registro acumulativo y permanente de los pendientes de Atlas.

- Hasta el 16/12/2026, los pendientes P-001 a P-024 se llevaban sólo en conversaciones con Javier y no existían como archivo permanente.
- Su primera versión escrita se contrastó con la [auditoría integral del 16/12/2026](auditoria_integral_20261216/README.md) (rama `docs/auditoria-integral-20261216`, base Motor `2dfb400`).

## Reglas del diario

1. **Identificadores permanentes.** Cada pendiente conserva su número `P-NNN` para siempre. Si se cierra, se divide o se descarta, se anota en su historial; el número nunca se reutiliza. Los nuevos pendientes toman el número siguiente.
2. **Acumulativo.** Nada se borra. Cada cambio de estado se agrega con su fecha, su evidencia y quién lo comprobó.
3. **Estado separado por etapa.** Cada pendiente se evalúa en cinco etapas: desarrollo, publicación, instalación en CASA, instalación en OFICINA y validación operativa. Una funcionalidad sólo es «Validada» con uso real comprobado (acciones auditadas, datos vigentes, registros de ciclo o un caso real confirmado por Javier). Que exista su código no basta.
4. **Evidencia verificable.** Commit, archivo, registro o caso real. Lo que no se pudo comprobar se dice expresamente.

## Leyenda

- **Etapas** (columnas D · P · C · O · V de la tabla resumen):
  - **D**: desarrollado;
  - **P**: publicado en origin;
  - **C**: instalado en CASA;
  - **O**: instalado en OFICINA;
  - **V**: validado operativamente.
- **Valores de cada etapa:**
  - ✓ = sí;
  - ✗ = no;
  - ◐ = en parte;
  - ? = sin evidencia suficiente;
  - — = no aplica todavía.
- **Estado global:**
  - ABIERTO;
  - EN CURSO;
  - PARCIAL;
  - DEFECTO;
  - DIFERIDO;
  - RESUELTO (pendiente de confirmar);
  - CERRADO.
- **Prioridad propuesta:** de P0 (bloquea u obstaculiza la operación diaria) a P3 (mejora o limpieza). Es una propuesta de la auditoría; la decisión es de Javier.

## Línea base al 16/12/2026

- **CASA y OFICINA:** Motor `2dfb400`, Desktop `95d47b7` (ASAR `A9A0342E`).
- **Cloud:**
  - PWA 0.17.23, fuente `8f10a61`. Leído hoy en el `/version.json` público.
  - Worker con identidad administrativa activa. Ver la corrección C-1 al final.
- **Datos MBT:**
  - 979 documentos;
  - 815 viajes (726 confirmados, 18 en revisión, 71 pendientes por causa técnica);
  - 14 decisiones pendientes;
  - 28 pendientes técnicos;
  - 516 envíos Mobile;
  - 546 acciones auditadas.

## Resumen

| ID | Pendiente | D | P | C | O | V | Estado | Prioridad |
|---|---|---|---|---|---|---|---|---|
| P-001 | Sincronización y actualización automática CASA–OFICINA | ◐ | ◐ | ◐ | ◐ | ◐ | PARCIAL | P1 |
| P-002 | Mejorar tarjetas de Revisión | ◐ | ◐ | ◐ | ◐ | ◐ | EN CURSO | P2 |
| P-003 | Resolver causas de datos ausentes desde su origen | ◐ | ◐ | ◐ | ◐ | ◐ | PARCIAL | P1 |
| P-004 | B1 debe aceptar cualquier monto de adicional | ◐ | ◐ | ✓ | ✓ | ? | PARCIAL | P2 |
| P-005 | Consultas y correcciones operativas mediante B1 | ✓ | ✓ | ✓ | ✓ | ◐ | PARCIAL (correcciones validadas) | P2 |
| P-006 | Fichas digitales de choferes y vehículos | ◐ | ◐ | ✓ | ✓ | ◐ | PARCIAL | P1 |
| P-007 | Contraseña e inicio de sesión de la cuenta MBT | ✓ | ✓ | ✓ | ✓ | ✓ | CERRADO (confirmado por Javier, 16/12) | — |
| P-008 | Arquitectura multiempresa | ◐ | ✓ | ◐ | ◐ | ✗ | PARCIAL | P2 |
| P-009 | Identificación de planta por documento o fotografía en Mobile | ◐ | ◐ | ✗ | ✗ | ✗ | ABIERTO | P2 |
| P-010 | Agrupación de viajes físicos multiplanta | ✗ | — | — | — | — | DIFERIDO | P3 |
| P-011 | Persistencia de sesiones de choferes Mobile | ✓ | ✓ | ✓ | ✓ | ? | RESUELTO (pendiente de confirmar) | P2 |
| P-012 | Optimización OCR y hardware futuro | ◐ | ◐ | ◐ | ◐ | — | DIFERIDO | P3 |
| P-013 | Procesamiento incremental | ◐ | ◐ | ✗ | ✗ | ✗ | ABIERTO | P1 |
| P-014 | Contador de ~670 lecturas repetidas en el ingreso | ✗ | — | — | — | — | ABIERTO (diagnosticado) | P1 |
| P-015 | Verificación recurrente de documentos de vehículos | ? | — | — | — | — | ABIERTO (causa sin confirmar) | P1 |
| P-016 | Validación real del reprocesamiento fotográfico (493749) | ✓ | ✓ | ✗ | ✗ | ✗ | ABIERTO | P1 |
| P-017 | Clasificación y resolución de fallos históricos de pruebas | ◐ | ✓ | — | — | — | EN CURSO (clasificado) | P1 |
| P-018 | Protocolo de custodia remota de desarrollos inconclusos | ◐ | ✓ | — | — | ◐ | ABIERTO | P2 |
| P-019 | Optimización de llamadas a Cloud durante el ingreso | ✗ | — | — | — | — | ABIERTO (diagnosticado) | P0 |
| P-020 | Defecto de decisión de origen Mobile M2 | ✗ | — | — | — | — | DEFECTO | P1 |
| P-021 | Defecto de doble confirmación de destino | ✗ | — | — | — | — | DEFECTO | P2 |
| P-022 | Defecto de contradicción entre ruta y comuna | ✗ | — | — | — | — | DEFECTO | P2 |
| P-023 | Aislamiento y estabilización del entorno de pruebas | ✗ | — | — | — | — | ABIERTO | P1 |
| P-024 | Consolidación segura de ramas y worktrees históricos | ✗ | — | — | — | — | ABIERTO | P3 |

En P-014 y P-019 a P-024 las columnas describen la **corrección**: no hay ninguna desarrollada todavía.

## Registros

### P-001 · Sincronización y actualización automática CASA–OFICINA

- **Alta:** conversación con Javier (fecha original no registrada). Incorporado el 16/12/2026.
- **Estado real:**
  - **Los datos ya se sincronizan y está validado.** La custodia remota (diario Cloud, lease y alineación) mantiene la misma operación en ambos equipos. Verificación de OFICINA del 16/12: v4040, 1.804 archivos, 0 distintos.
  - **El código no se actualiza solo.** El actualizador oficial y la versión obligatoria (`2bf6960`, `8957eeb`, `1de28c9`) están publicados pero no integrados en `2dfb400`. Hoy la distribución es manual: kits `kit/*` con retorno verificado.
  - **Riesgo asociado:** el diario de custodia 9145 está abierto de forma permanente, y el cierre de diarios superados (`db791c8`) no está integrado.
- **Evidencia:** inventario §1, §3.5, §3.6 y riesgos R4 y R7.
- **Prioridad propuesta:** P1 (actualizador integrado y cierre del diario 9145).

### P-002 · Mejorar tarjetas de Revisión

- **Alta:** conversación con Javier. Incorporado el 16/12/2026.
- **Estado real:** la bandeja «Revisión de Atlas» está operativa en ambos equipos: 14 tarjetas, todas `DESTINO_NO_RESUELTO`, más los casos Mobile. Ya se instalaron varias mejoras:
  - el contador se actualiza en cada repintado (`1af8dd0`);
  - recalcular ruta desde Revisión (`2dfb400`, 1 uso real: guía 493294, 15/12);
  - tarjeta de ruta pendiente para destino confirmado.
- **Sin especificar:** el diario no detalla qué mejoras concretas faltan.
- **Defectos que afectan a las tarjetas:** P-020 (falta la tarjeta `ORIGEN_NO_CONFIRMADO`) y P-021 (mensaje técnico al repetir una confirmación).
- **Evidencia:** inventario §3.2.
- **Prioridad propuesta:** P2. Conviene que Javier enumere qué mejoras espera.

### P-003 · Resolver causas de datos ausentes desde su origen

- **Alta:** conversación con Javier. Incorporado el 16/12/2026.
- **Estado real:** parcial.
  - **Instalado:** folio ausente con tarjetas, ancla RapidOCR `DEDESPACHO`, recuperación de material y número de guía (13 + 4 acciones auditadas).
  - **Publicado pero no integrado:**
    - folio con cabecera OCR deformada (`058d982`);
    - detección de filas de material omitidas (`061e997`);
    - comunas por entrega en B1 (P1.6, `7893f18`…`1a43bf9`).
  - **Origen de datos que siguen faltando:**
    - 28 pendientes técnicos de geocodificación y ruta;
    - 589 viajes sin estado de telemetría;
    - 69 rutas que requieren revisión.
- **Evidencia:** inventario §3.1, §3.3 y §4.
- **Prioridad propuesta:** P1 (decidir la integración de `058d982`, `061e997` y P1.6).

### P-004 · B1 debe aceptar cualquier monto de adicional

- **Alta:** conversación con Javier. Incorporado el 16/12/2026.
- **Estado real:** parcial. B1 registra adicionales con montos sin tope superior: acepta cualquier entero positivo, por ejemplo `$5`, `$1.250.000` o `30 MIL`.
- **Formatos que B1 rechaza hoy** (prueba de solo lectura del analizador `consulta_adicionales._monto`, usado por `b1_operador._adicional_guias`, en `2dfb400`). Ante estos formatos B1 pide aclaración:
  - decimales (`$15.000,50`);
  - montos compuestos (`15 MIL 500`);
  - montos en palabras (`UN MILLON`, `1,5 MILLONES`);
  - sufijos (`15K`, `CLP`, `$15000.-`);
  - puntos de miles mal colocados (`$12.5000`).
- **Sin caso real registrado:** no hay en el registro un caso de un monto rechazado. Los adicionales se guardan como observación de viaje (`VIAJE_AGREGAR_OBSERVACION`, 10 acciones auditadas, la última el 26/11).
- **Evidencia:** `atlas_core/consulta_adicionales.py:63-73` y `atlas_core/b1_operador.py:985-1055` en `2dfb400`.
- **Prioridad propuesta:** P2. Falta el caso concreto que motivó el pendiente para saber qué formato hay que admitir.

### P-005 · Consultas y correcciones operativas mediante B1

- **Alta:** conversación con Javier. Incorporado el 16/12/2026.
- **Estado real:**
  - **Correcciones: validadas.** Hay uso real sostenido, con fechas de la última acción:
    - 230 `DOCUMENTO_CORREGIR_CAMPO` (15/12);
    - 150 `DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL` (15/12);
    - 38 `DOCUMENTO_ASIGNAR_OBRA`;
    - 16 correcciones de chofer;
    - 16 de número de guía;
    - 10 observaciones.
  - **Consultas: instaladas, sin evidencia de validación operativa.** En la suite fallan 4 pruebas de extremo a extremo de consultas y 4 del caso B por fecha («ingresado hoy»), sin causa individual comprobada.
  - **Riesgo latente:** la edición de ficha B1 falla con rutas de más de 260 caracteres (`LongPathsEnabled=0`). No afecta a la ruta productiva actual, de unos 190 caracteres.
- **Evidencia:** `operacion/actual/acciones_operacionales.json` (546 acciones auditadas) y la suite completa.
- **Prioridad propuesta:** P2.

### P-006 · Fichas digitales de choferes y vehículos

Incluye los originales PDF, su apertura y descarga, la vigencia y los vencimientos.

- **Alta:** conversación con Javier. Incorporado el 16/12/2026.
- **Estado real:** parcial; instalado en ambos equipos.
  - **Datos reales:** `fichas_digitales/MBT` tiene 62 archivos (55 JPG, 1 JPEG, 5 PDF). El expediente tiene 18 documentos de vehículo, todos de vehículo:
    - permiso de circulación;
    - revisión técnica;
    - certificado de gases;
    - seguro de carga;
    - SOAP;
    - 1 pendiente de clasificar.
  - **Vigencia:** 16 documentos tienen fecha de vencimiento, y el archivo `fichas_documentales.json` define `plazos_alerta_dias`.
  - **Apertura del original:** existe en Desktop, mediante una copia que se abre con `shell.openPath` (`src/copia_original.js`).
  - **Extracción de vencimientos:** el PULL la ejecuta en cada ciclo (bloque `vencimientos_vehiculo`, 0 pendientes hoy).
  - **Sin evidencia suficiente:**
    - descarga explícita del original PDF desde la ficha;
    - avisos de vencimiento vistos por un usuario;
    - expediente de licencias de choferes con originales.
  - **Publicado pero no integrado:** las asociaciones verificadas de vehículos en fichas (`f2dc561`).
- **Evidencia:** inventario §3.4, `fichas_digitales/MBT/*.json` y los registros de `pull_ciclos` del 16/12.
- **Prioridad propuesta:** P1, junto con P-015.

### P-007 · Configurar contraseña y activar inicio de sesión de la cuenta MBT

- **Alta:** conversación con Javier. Incorporado el 16/12/2026.
- **Estado: CERRADO.** Javier confirmó el 16/12/2026 que la contraseña y el inicio de sesión de MBT ya están configurados y activados. **No es un pendiente de implementación.** Se registra para conservar el historial del diario.
- **Contraste con la evidencia de la auditoría** (`catalogos_privados/desktop_usuarios.json`, leído sin valores sensibles):
  - `admin.mbt` fue creado el 07/12/2026 a las 12:17 UTC por `plataforma:propietario.atlas`, con rol `administrador_empresa`, contraseña configurada (hash presente) y activo. Es el único usuario del registro.
  - `exigir_identidad = True` desde el 07/12/2026 a las 21:38 UTC, por acción de `mbt:admin.mbt`: el inicio de sesión es obligatorio en ambos equipos.
  - `habilitar_acceso_cloud` para `admin.mbt` el 09/12/2026 a las 14:50 UTC, con verificador Cloud presente. Concuerda con la corrección C-1: la identidad administrativa de Cloud responde en producción.
- **Versiones instaladas que lo sostienen:**

  | Componente | Versión | Comprobación |
  |---|---|---|
  | Motor | `2dfb400` en CASA (desde el 15/12) y en OFICINA (desde el 16/12 07:31) | La compuerta de identidad (`atlas_core/identidad.py`, `exigir_identidad`) está activa. Lo demostraron los propios fallos de código 77 de las pruebas en OFICINA. |
  | Desktop | `95d47b7`, ASAR `A9A0342E`, en ambos equipos | Incluye, como ancestros, el administrador único de MBT (`75d2398`) y las cuentas recordadas (`bc804ce`) |
  | Identidad por empresa | `e1fa560` | Integrada en `2dfb400` por reintegración, no como ancestro (inventario §4) |
  | Cloud | Worker con identidad administrativa configurada | La versión exacta no se pudo trazar (C-1) |

- **Validación operativa:** sí. Hay acceso exigido y en uso desde el 07/12, y está la confirmación de Javier. Las acciones auditadas del 15/12 se hicieron con identidad activa.

### P-008 · Arquitectura multiempresa

- **Alta:** conversación con Javier. Incorporado el 16/12/2026.
- **Estado real:** parcial.
  - **Instalado:** aislamiento de raíces por empresa e identidad por empresa (`e1fa560`).
  - **Publicado pero no integrado:**
    - perfiles documentales (`2ae8738`);
    - ingreso multiempresa (`f4b7775`);
    - plantas configurables (Motor `4b6ba30`, Cloud `fcc2051` con D1 0013, Mobile `94099ef`);
    - integración conjunta (`f33a470`, 6 dependencias pendientes).
  - **En producción sólo opera MBT.** No hay validación con una segunda empresa real.
- **Evidencia:** inventario §3.1, §3.5 y §3.6.
- **Prioridad propuesta:** P2, salvo que haya una fecha comprometida con otra empresa.

### P-009 · Identificación de planta por documento o fotografía en Mobile

- **Alta:** conversación con Javier. Incorporado el 16/12/2026.
- **Estado real:**
  - **Mobile en producción (0.17.23):** el chofer elige la planta a mano entre dos opciones fijas, Colina y Renca.
  - **Mobile 0.17.24 (`94099ef`):** plantas configurables por empresa. Publicado, no desplegado.
  - **Identificación automática:** no hay desarrollo en Mobile que reconozca la planta a partir del documento o la fotografía. Sí existe en el Motor: la planta de origen se determina desde el OCR de la guía (1 corrección `DOCUMENTO_CORREGIR_PLANTA_ORIGEN`).
  - **Riesgo:** cuando la planta elegida en Mobile contradice la del documento, hoy no se genera la tarjeta de revisión (P-020).
- **Evidencia:** `src/app.js` de `8f10a61` y `94099ef` (Atlas-Conductores-Mobile), e inventario §3.2 y §3.5.
- **Prioridad propuesta:** P2, después de P-020.

### P-010 · Agrupación de viajes físicos multiplanta (diferido)

- **Alta:** conversación con Javier, registrado como diferido. Incorporado el 16/12/2026.
- **Estado real:** diferido. No hay desarrollo específico. Existe `VIAJE_AGRUPAR_GUIAS`, una agrupación manual con 4 usos, que no resuelve el caso multiplanta.
- **Prioridad propuesta:** P3, mientras siga diferido.

### P-011 · Persistencia de sesiones de choferes Mobile

- **Alta:** conversación con Javier. Incorporado el 16/12/2026.
- **Estado real:** desarrollado y en producción en el servicio común.
  - El token de sesión dura 30 días y se renueva solo mientras se usa (`POST /api/mobile/sesion/renovar`; migración D1 0005 aplicada).
  - La PWA guarda la sesión en IndexedDB (`src/auth.js` de `8f10a61`).
  - **Sin evidencia de validación operativa:** no se comprobó si algún chofer sigue teniendo que volver a iniciar sesión.
  - **Causa residual posible (no comprobada):** que el navegador borre el almacenamiento de la PWA, por ejemplo si no está instalada en la pantalla de inicio o si se limpian los datos del navegador.
- **Evidencia:** `src/worker.js` de Atlas-Mobile-Cloud (líneas 5-20 y 131-153) y `src/auth.js` de la PWA.
- **Prioridad propuesta:** P2. Se cierra si los choferes confirman que no se les pide iniciar sesión otra vez.

### P-012 · Optimización OCR y aprovechamiento de hardware futuro (diferido)

- **Alta:** conversación con Javier, registrado como diferido. Incorporado el 16/12/2026.
- **Estado real:** diferido.
  - **Hoy:** RapidOCR por defecto en el ingreso manual, con Paddle y EasyOCR de respaldo (OCR de 21 s en el ingreso del 16/12).
  - **Antecedente:** Paddle en la CPU de OFICINA supera los 180 s; las guías rápidas de antes venían del PC de CASA con GPU.
  - **Sin fecha:** no hay un plan de hardware con fecha.
- **Prioridad propuesta:** P3.

### P-013 · Procesamiento incremental

- **Alta:** conversación con Javier. Incorporado el 16/12/2026.
- **Estado real:** abierto. Sólo hay piezas parciales:
  - **Instalado:** reconciliación focal en algunos caminos.
  - **Publicado pero no integrado:** cesión incremental del PULL antes de publicar un lote (`5efb54f`).
  - **Procesamiento global que sigue ocurriendo:**
    - la reconciliación «FOCAL» con `guias_objetivo` vacío ejecuta la batería completa (157–293 s);
    - la pasada global por cada envío Mobile (`d0f8bf2`);
    - las ~670 relecturas de catálogo (P-014).
- **Evidencia:** [diagnóstico del contador](auditoria_integral_20261216/DIAGNOSTICO_CONTADOR_670_INGRESO_DESKTOP.md) (G1–G5) e inventario §5.
- **Prioridad propuesta:** P1.

### P-014 · Contador de aproximadamente 670 lecturas repetidas durante el ingreso

- **Alta:** conversación con Javier. Diagnosticado el 16/12/2026.
- **Estado real:** diagnosticado, sin corregir.
  - Los ~670 no son revisiones de guías. Son lecturas completas de los catálogos de destinos y de obras-destinos (`_leer`), repetidas dentro de un mismo ingreso.
  - La caché `a520d47` evita volver a *validar* el catálogo, pero no evita volver a *leerlo*.
  - Desktop `95d47b7` no muestra ese número. La cifra está documentada en `P0_RENDIMIENTO_INGRESO_MANUAL_20261214.md`.
- **Evidencia:** [diagnóstico del contador](auditoria_integral_20261216/DIAGNOSTICO_CONTADOR_670_INGRESO_DESKTOP.md).
- **Prioridad propuesta:** P1: caché de objetos de catálogo por huella dentro del proceso; ahorro estimado de unos 26 s por ingreso.

### P-015 · Verificación recurrente de documentos de vehículos

- **Alta:** reportado por Javier el 16/12/2026 en OFICINA.
- **Estado real:** abierto; causa sin confirmar. La auditoría no pudo reproducirlo sin saber en qué pantalla aparece. Hipótesis:
  - **H1 (descartada para el 16/12):** documentos de ficha que vienen de Mobile y no se vinculan, por lo que se reintentan en cada ciclo PULL. Los 29 ciclos registrados hoy tienen `licencias_mobile.encontrados = 0`, `sin_vincular` vacío y `vencimientos_vehiculo.pendientes = 0`.
  - **H2 (posible):** en cada ciclo PULL, unos 5 minutos, se vuelven a publicar las asignaciones de vehículo (`asignaciones_vehiculo`: 10 publicadas, 9 ramplas, **0 cambios**, en los 29 ciclos). Es trabajo repetido sin cambios. No se comprobó si Desktop lo muestra como una verificación.
  - **H3 (posible):** la lista «Por verificar» de Catálogos › Vehículos depende de `clasificacion_visual`, que el Motor recalcula. Un vehículo podría volver a esa lista si su clasificación no queda fijada.
  - Hay 1 documento `DOCUMENTO_VEHICULO_PENDIENTE` activo en el expediente.
- **Dato necesario para confirmar la causa:** en qué pantalla y con qué texto lo ve Javier, cada cuánto y con qué patentes.
- **Evidencia:** `%LOCALAPPDATA%\Atlas\logs\pull_ciclos\pull_20261216_*.log`, `src/catalogos_fichas_ui.js:217-252` de Desktop `95d47b7` y `atlas_core/cloud_fichas_documentos.py`.
- **Prioridad propuesta:** P1, por ser un reporte operativo reciente.

### P-016 · Validación real del reprocesamiento fotográfico con la guía 493749

- **Alta:** 16/12/2026.
- **Estado real:**
  - Desarrollado y publicado: Motor `ac70767`, rama `feat/p0-reproceso-evidencia-fotografica-20261216`.
  - No instalado en CASA ni en OFICINA: espera la compuerta de distribución de Codex.
  - Sin validación real: la guía 493749 todavía no tiene su segunda fotografía.
- **Evidencia:** inventario §3.1 y `P0_REPROCESO_EVIDENCIA_FOTOGRAFICA_20261216.md`.
- **Prioridad propuesta:** P1.

### P-017 · Clasificación y resolución de fallos históricos de pruebas

- **Alta:** conversación con Javier. Clasificado el 16/12/2026.
- **Estado real:** clasificado, sin resolver.
  - **Regresión de 85 archivos:** 26 fallos en seis clases: A 6, B 9, C 7, D 2, E 1, F 1. Tres son defectos reales: P-020, P-021 y P-022.
  - **Suite completa de `2dfb400`:** 244 fallidas y 8882 aprobadas. Unas 141 se deben al entorno; unas 100 no tienen causa individual comprobada.
- **Evidencia:**
  - [diagnóstico de los 26](auditoria_integral_20261216/DIAGNOSTICO_26_FALLOS_REGRESION.md);
  - [suite completa](auditoria_integral_20261216/evidencia/suite_completa_2dfb400.md).
- **Prioridad propuesta:** P1. Depende de P-023.

### P-018 · Formalización del protocolo de custodia remota de desarrollos inconclusos

- **Alta:** conversación con Javier. Incorporado el 16/12/2026.
- **Estado real:** se aplicó una vez, sin protocolo escrito. El 16/12 el WIP de Codex quedó custodiado:
  - rama `wip/p0-integracion-publicacion-20261216-NO-VALIDADO-NO-INSTALABLE` (`af81619`);
  - recuperación desde un clon limpio verificada;
  - documento `docs/CUSTODIA_WIP_P0_INTEGRACION_PUBLICACION_20261216.md`.
- **Falta** formalizarlo como regla general, con:
  - nombres de rama;
  - marcas de no instalable;
  - verificación de la recuperación;
  - interacción con las reservas de `COORDINACION.md`.
- **Prioridad propuesta:** P2.

### P-019 · Optimización de llamadas a Cloud durante el ingreso

- **Alta:** 16/12/2026, a partir del diagnóstico de la auditoría.
- **Estado real:** diagnosticado, sin corregir.
  - Ingreso real del 16/12 a las 10:26, con 2 guías (493775 y 493776): 325 s en total.
  - De ese tiempo, 150 s fueron de custodia Cloud: 968 llamadas, una ida y vuelta por cada evento de escritura, más la renovación del lease.
  - Mientras dura el ingreso, el PULL pierde ciclos con `ESCRITOR_LOCAL_OCUPADO` (10:26 y 10:30).
- **Evidencia:** `%LOCALAPPDATA%\Atlas\diagnostico\ingreso_tiempos.jsonl` y diagnóstico del contador (G2).
- **Prioridad propuesta:** **P0**: agrupar las anotaciones del diario por lote o fase.

### P-020 · Defecto de decisión de origen Mobile M2

- **Alta:** 16/12/2026 (auditoría).
- **Estado real:** defecto probable desde `d0f8bf2` (05/10/2026), localizado por bisección. Cuando la planta declarada en Mobile contradice la del documento, no se crea la decisión `ORIGEN_NO_CONFIRMADO` y el envío queda en `REQUIERE_REVISION` sin tarjeta.
- **Sin caso real confirmado** en los datos vigentes.
- **Evidencia:** diagnóstico de los 26, clase E.
- **Prioridad propuesta:** P1, junto con volver focal la reconciliación posterior a la publicación Mobile.

### P-021 · Defecto de doble confirmación de destino

- **Alta:** 16/12/2026 (auditoría).
- **Estado real:** cambio introducido en `2dfb400`; la prueba pasa en `2aa84d7`.
  - Al repetir la confirmación de un destino vigente que tiene ruta pendiente, la acción se rechaza con `PRECONDICION_FALLIDA` y el mensaje técnico «versión de formato no compatible».
  - Falta definir si debe ser idempotente.
- **Evidencia:** diagnóstico de los 26, clase D, y la sonda de reproducción.
- **Prioridad propuesta:** P2.

### P-022 · Defecto de contradicción entre ruta y comuna

- **Alta:** 16/12/2026 (auditoría).
- **Estado real:** cambio introducido en `2dfb400`; la prueba pasa en `2aa84d7`.
  - El mensaje proviene de `catalogo_plantas.py:440`.
  - Probablemente lo provoca el dato de planta que usa la prueba, no la regla.
  - Está sin confirmar en un caso real.
- **Evidencia:** diagnóstico de los 26, clase D.
- **Prioridad propuesta:** P2.

### P-023 · Aislamiento y estabilización del entorno de pruebas

- **Alta:** 16/12/2026 (auditoría).
- **Estado real:** abierto.
  - **Subprocesos:** `conftest` retira `ATLAS_DATA_DIR`, de modo que los subprocesos de las pruebas detectan `G:\Mi unidad\Atlas` y la compuerta de identidad los detiene con código 77. Son 124 fallos en la suite.
  - **Rutas largas:** `LongPathsEnabled=0` (11 fallos más unos 28 de lotes B1 que probablemente tienen la misma causa).
  - **Instalaciones reales:** algunas pruebas lanzan `pip install paddlepaddle` de verdad.
- **Evidencia:** inventario R5 y la suite completa.
- **Prioridad propuesta:** P1, porque sin esto la suite no sirve como compuerta.

### P-024 · Consolidación segura de ramas y worktrees históricos

- **Alta:** 16/12/2026 (auditoría).
- **Estado real:** abierto.
  - **Worktrees:** 64 en OFICINA antes de la auditoría, 66 con los dos que ella creó.
  - **Ramas en origin con commits fuera de `2dfb400`:** 194, de las cuales 157 cambian código o scripts.
  - **Desktop:** 36 ramas no equivalentes.
  - **Ramas antiguas:** 25 ramas de agosto nunca integradas.
  - **Duplicadas:** varias ramas de plantas, las 4 ramas de comunas y respaldos idénticos.
  - **No se eliminó nada.**
- **Evidencia:** [ramas no integradas](auditoria_integral_20261216/evidencia/ramas_motor_no_integradas.md) e inventario §5.
- **Prioridad propuesta:** P3, siempre después de confirmar qué está integrado (lista de §4 del inventario).

## Validaciones positivas registradas

| ID | Fecha | Hecho | Fuente | Alcance comprobado | Pendiente de confirmar |
|---|---|---|---|---|---|
| V-001 | 16/12/2026 | Alta exitosa y sencilla de una cuenta Mobile para un chofer desde Desktop (ficha del chofer › Cuenta Mobile), sin intervención técnica | Reporte de Javier | Coincide con la corrección C-1: el Worker de producción responde en las rutas administrativas (`/api/admin/sesion` → 401 `SESION_INVALIDA` sin credenciales, en lugar de 404 o 503 `IDENTIDAD_ADMIN_NO_CONFIGURADA`), y Desktop `95d47b7` incluye la gestión de cuentas (`src/cuentas_mobile_desktop`) | El primer inicio de sesión del chofer en Mobile y su primer envío |

## Correcciones a la auditoría integral

**C-1 (16/12/2026). La consolidación Cloud ya está en producción, al menos en lo administrativo.**

- **Qué decía la auditoría.** El inventario (§3.5, R3) daba la consolidación Cloud del 07/12 por «publicada, no desplegada», con lo administrativo respondiendo 503. Se apoyaba en `CONSOLIDACION_CLOUD_20261207.md`, que tiene esa fecha.
- **Qué se comprobó el 16/12.** Con un GET sin credenciales al Worker de producción:
  - `/api/admin/sesion` responde 401 `SESION_INVALIDA`;
  - una ruta inexistente responde 404 `NO_ENCONTRADO`.

  En `33f90c4`, la ruta sólo responde 401 si el secreto administrativo está configurado: sin él respondería 503, y el Worker anterior, `dd8b61e`, no tiene esa ruta.
- **Conclusión.** La identidad administrativa y las cuentas Mobile administradas se desplegaron entre el 07/12 y el 16/12, lo que confirma V-001.
- **Lo que sigue sin comprobar:**
  - la versión exacta del Worker, porque no expone un endpoint de versión;
  - la fecha del despliegue;
  - si se aplicaron las migraciones 0013–0017;
  - si el límite de intentos de inicio de sesión Mobile (S6) está activo.

  No se encontró el registro del despliegue en los repositorios.
- **Efecto.** La fila «Cuenta Mobile del chofer gestionada desde su ficha» pasa de PAR a **validada en el alta** (V-001). El riesgo R3 baja a «versión del Worker sin trazar».
- **La PWA sigue en 0.17.23** (`/version.json` → `{"version":"0.17.23","fuente":"8f10a61"}`).

## Historial del diario

| Fecha | Cambio | Autor |
|---|---|---|
| 16/12/2026 | Creación del diario con P-001 a P-024, V-001 y C-1, contrastado con la auditoría integral (`ad9c075`) | Claude Code (OFICINA), a pedido de Javier |
| 16/12/2026 | P-007 corregido a CERRADO por confirmación de Javier: contraseña e inicio de sesión de MBT configurados y activados; se agregan las versiones que lo sostienen | Claude Code (OFICINA), a pedido de Javier |
