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
| P-023 | Aislamiento y estabilización del entorno de pruebas | ✓ | ✓ | — | — | ◐ | PARCIAL (arnés publicado; quedan pruebas que dependen de datos reales, ver P-017) | P1 |
| P-024 | Consolidación segura de ramas y worktrees históricos | ✗ | — | — | — | — | ABIERTO | P3 |
| P-025 | Sincronización incompleta de `reportes/vigentes` entre equipos | ✗ | — | — | — | — | ABIERTO (diagnosticado) | P1 |
| P-026 | Una fecha de emisión dudosa detiene todo el ingreso manual (guía 493836) | ✓ | ✓ | — | — | — | DESARROLLADO Y CERTIFICADO EN AISLAMIENTO (fase 1 `b2e90ac`, fase 2 en la rama P-026/P-028; sin instalar) | P0 |
| P-027 | Renombrar la cuenta Mobile `chofer-prueba-javier` a «Javier Admin» / `javier-admin` | ✓ | ✓ | — | — | ◐ | ABIERTO (aplicado en D1 el 17/12; inicio de sesión validado por Javier; falta validar el próximo envío real) | P2 |
| P-028 | Tarjetas de Revisión sin acción útil: toda tarjeta debe explicarse, decidirse y ejecutarse desde la propia tarjeta | ✓ | ✓ | — | — | — | **INSTALADO EN CASA 18/12, versión `P0-20261219-AD3D28A` (12:54)**, que conserva íntegra la unificada `P0-20261218-D0DEC55` (10:34) y corrige el lanzador (Motor `ad3d28a`, Desktop `16b3bf0`, asar `D6BFAFE0`; incluye transportes 493929 y caso 377119). El acceso directo oficial abre Desktop. Instalación **no cerrada**: falta la verificación en la interfaz con sesión de Javier. OFICINA sin instalar. Antecedente: la versión `P028-20261217-9522512F` (Motor `5f88487`, Desktop `da177e7`) quedó retirada. **No cerrado:** falta garantizar la integridad de todas las categorías de Revisión (P-031) y la equivalencia de transportes (493929). **Transportes (493929):** certificada en aislamiento, sin instalar (Motor `3c10547`, Desktop `16b3bf0`, rama `feat/p028-transporte-equivalente-20261217`); requiere un paquete nuevo. **Caso 377119 (18/12):** unión de guías a un viaje con evento activo certificada en aislamiento, sin instalar (Motor `3a0433d`, misma rama; Desktop sin cambios) | P0 |
| P-029 | Fecha de emisión anómala (año 2020) en la guía 473425 | ✗ | — | — | — | — | ABIERTO (registrado; sin diagnosticar) | P2 |
| P-030 | Archivos del informe con nombre `Informe_<empresa activa>_<fecha del informe>.pdf/.xlsx` | ✗ | — | — | — | — | ABIERTO (registrado; sin desarrollar) | P2 |
| P-031 | Fallos de pruebas preexistentes: 53 en Motor y 9 en Desktop | ◐ | — | — | — | — | ABIERTO. 1 P0 latente (`CHOFER_DESCONOCIDO` con catálogo vacío, desde `280d325`); resto P1/P2. Se suma una prueba intermitente por reloj (`test_trazabilidad_ocr`) | P0 (sólo ese defecto) / P1 |
| P-032 | Guía 480715: el número de colada se leyó como transporte (`2617521105`) | ✗ | — | — | — | — | ABIERTO (registrado; sin diagnosticar) | P2 |
| P-033 | Diario de custodia `9145` (02/12, guía 488781) permanente en `diarios_en_revision` | ◐ | — | — | — | — | ABIERTO (diagnosticado: sin efecto; falta decidir su retiro) | P3 |
| P-034 | Importes mal interpretados en observaciones de choferes («30.OOO» registrado como adicional confirmado de $30) | ◐ | — | — | — | — | ABIERTO (diagnosticado; sin desarrollar por decisión de Javier) | P1 |
| P-035 | Abrir `Atlas Viajes.exe` directamente elude las protecciones del lanzador (actualizador, guardia de kits, sello del par) | ✗ | — | — | — | — | ABIERTO (pendiente de seguridad; requiere evaluación previa; fuera del alcance de la distribución del lanzador) | P1 |
| P-036 | Guías ingresadas invisibles: procesadas y guardadas, pero sin viaje ni tarjeta (494023 y 4 históricas) | ◐ | ◐ | — | — | — | EN CURSO (`P0-20261220-A106831` instalada en CASA 18/12 16:53; fase 2 por el defecto 482263/482264 certificada como `P0-20261221-8D378D7` y publicada en Drive `2026-12-21/` (kit validado CASA 76/76 y OFICINA 76/76), **sin instalar**; pendiente de instalación y validación operativa de Javier; no se cierra hasta entonces) | P0 |
| P-037 | B1 no informa que está procesando una instrucción ni confirma con claridad su resultado | ◐ | ◐ | — | — | — | EN CURSO (corregido en las tarjetas de Revisión por P-036 fase 2, requisito 9, en `P0-20261221-8D378D7`, publicada en Drive; pendiente de instalación y validación operativa) | P1 |

En P-014 y P-019 a P-026 las columnas describen la **corrección**. Al 16/12 sólo P-023 tiene una corrección desarrollada y publicada (ver su registro).

## Registros

### P-001 · Sincronización y actualización automática CASA–OFICINA

- **Alta:** conversación con Javier (fecha original no registrada). Incorporado el 16/12/2026.
- **Estado real:**
  - **Los datos ya se sincronizan y está validado.** La custodia remota (diario Cloud, lease y alineación) mantiene la misma operación en ambos equipos. Verificación de OFICINA del 16/12: v4040, 1.804 archivos, 0 distintos.
  - **El código no se actualiza solo.** El actualizador oficial y la versión obligatoria (`2bf6960`, `8957eeb`, `1de28c9`) están publicados pero no integrados en `2dfb400`. Hoy la distribución es manual: kits `kit/*` con retorno verificado.
  - **Riesgo asociado:** el diario de custodia 9145 está abierto de forma permanente, y el cierre de diarios superados (`db791c8`) no está integrado.
  - **16/12:** la transición OFICINA → CASA quedó validada (V-002), con un hueco: los informes publicados en un equipo no llegan a la raíz de trabajo del otro (P-025).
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
- **Línea base aislada (16/12, P-023):** 54 fallidas y 1 error de recolección, todos reproducidos salvo uno intermitente; 50 no ambientales y 5 por datos reales bloqueados. De los 244 de la auditoría ya no fallan 193 sólo con aislar el entorno (clases A 123, Z 54, B 11, F 5; no comprobados uno por uno). Una segunda corrida completa independiente da el mismo conjunto exacto. Lista caso por caso en [`linea_base_2dfb400.md`](p023_entorno_pruebas_20261216/linea_base_2dfb400.md).
- **Prioridad propuesta:** P1. Ya no depende de P-023: puede empezar sobre esa línea base.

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
- **Problema de partida:**
  - **Subprocesos:** `conftest` retira `ATLAS_DATA_DIR`, de modo que los subprocesos de las pruebas detectan `G:\Mi unidad\Atlas` y la compuerta de identidad los detiene con código 77. Son 124 fallos en la suite.
  - **Rutas largas:** `LongPathsEnabled=0` (11 fallos más unos 28 de lotes B1 que probablemente tienen la misma causa).
  - **Instalaciones reales:** algunas pruebas lanzan `pip install paddlepaddle` de verdad.
- **Estado real (16/12, Claude Code en CASA):** arnés desarrollado y publicado en la rama `test/p023-aislamiento-entorno-pruebas-20261216` (sobre `2dfb400` + documentos de la auditoría). Sólo toca pruebas y scripts de pruebas: no cambia código de producto, no se instala.
  - **Qué hace:** guardia por ganchos de auditoría de Python en pytest y en cada proceso hijo (también con `python -I`, mediante un venv de pruebas `--without-pip`). Bloquea, haciendo fallar la operación y registrándola: lectura, escritura, listado o copia en Drive, `AtlasTrabajo`, perfiles reales de Atlas y Desktop; red salvo bucle local; `pip`/`venv`/`ensurepip`. Retira credenciales, fuerza `basetemp` corto y una raíz de sesión vacía para la puerta de identidad. Un hijo sin guardia termina con código 70.
  - **Resultado, suite completa:** **54 fallidas y 1 error de recolección frente a 9.079 aprobadas, en 20 min** (antes: 244 fallidas en 43 min). Una segunda corrida completa independiente da el mismo conjunto exacto de 55. Además se repitieron uno por uno: 54 se reproducen y 1 es intermitente (`test_trazabilidad_ocr::test_traza_no_cambia_campos_finales_extraidos`). Ningún fallo queda clasificado como de identidad, ruta larga, dependencia ni permiso.
  - **Regresión de 85 archivos:** de 26 fallos a los 10 no ambientales ya diagnosticados (C 7, D 2, E 1).
  - **Lo que P-023 deja visible (no lo oculta):** 5 casos `BLOQUEO_P023_ARCHIVO`, pruebas que leen o copian datos operativos reales de G: por diseño (`test_consultas_atlas_e2e` al recolectar, y cuatro «regresión real» de origen y R2). Su decisión es de P-017.
  - **Hallazgos:**
    - la suite consultaba el geocodificador público `nominatim.openstreetmap.org` (249 intentos por corrida) y `github.com`;
    - en Windows, `shutil.copy2` copia sin emitir `open`: en dos corridas, antes de corregir la guardia, dos pruebas copiaron en sólo lectura el `analisis_completo_guias.csv` real a su temporal (borrado después). Sin escritura en G:;
    - el `conftest` anterior restauraba el entorno real al cerrar, y un finalizador leía el perfil real de Desktop;
    - dos sesiones pytest concurrentes se interferían (poda de la carpeta de la otra y puntero compartido): corregido antes de la línea base final.
- **Pendiente:** P-017 (decidir las pruebas de datos reales y resolver los 50 no ambientales); fusionar la rama; usar el venv de pruebas como compuerta habitual.
- **Evidencia:** [`p023_entorno_pruebas_20261216/README.md`](p023_entorno_pruebas_20261216/README.md), con la línea base clasificada, el resumen de bloqueos y la regresión de 85.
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

### P-025 · Sincronización incompleta de `reportes/vigentes` entre equipos

- **Alta:** 16/12/2026, verificación de CASA en sólo lectura tras la jornada en OFICINA (Claude Code, 15:00–15:15, a pedido de Javier).
- **Estado real:** diagnosticado; sin corregir.
- **Síntoma.**
  - OFICINA publicó hoy tres informes: `reporte_desktop_reconciliado_v26_20261216_102655_678440`, `…_132842_568651` y `…_150047_567898`.
  - Los tres están en `G:\Mi unidad\Atlas\reportes\vigentes`, pero **ninguno** está en `C:\AtlasTrabajo\Atlas\reportes\vigentes` de CASA.
  - Aun así, el `operacion/actual/estado_operacion.json` de CASA nombra como vigente a `…_150047_567898`. Ese archivo está custodiado y es idéntico en ambas raíces (SHA-256 `3F24F936…`).
- **Causa (código de `2dfb400`, sin ejecutarlo).**
  - `EstadoConfirmado._traer_publicados` (`atlas_core/estado_confirmado.py:1105`) sólo recorre el **primer nivel** de `PUBLICABLES_NO_CUSTODIADOS = ("reportes", "respaldos", "backups")` y salta las entradas que ya existen.
  - Como `reportes/vigentes` ya existe en la raíz de trabajo, nunca baja las carpetas nuevas que contiene.
  - Los respaldos sí llegan porque son entradas de primer nivel: los tres `respaldos/reconciliacion_estado_derivado_v26_20261216_*` están en CASA.
  - No es nuevo: los informes de OFICINA del 27/11 y del 30/11 tampoco están en la raíz de trabajo de CASA.
- **Alcance.**
  - **Desktop: sin efecto.** Lee la raíz publicada (G:) y abrió con el informe de hoy (carga automática a las 15:10).
  - **Motor en CASA**, cuyos procesos se redirigen a la raíz de trabajo:
    - la ficha B1 avisa «No pude leer el reporte vigente: solo se muestran datos de la extracción» (`ficha_consulta_b1.py:461-474`);
    - las consultas de viajes de una revisión responden «No se pudo leer la bandeja de revisiones o el reporte de viajes.» (`consulta_revisiones_b1.py:52-57`); el conteo de revisiones sí funciona;
    - `aprobaciones_incidencias._viajes_vigentes` no encuentra viajes (`:226-227`);
    - `mobile._viajes_del_reporte_vigente` devuelve `[]` y reintenta en la pasada siguiente (`:2903-2918`);
    - `publicacion_reportes.snapshot_explicito` rechaza la copia (`:289`).
  - **Sin pérdida de datos.** El dataset y la custodia están íntegros (v4122, 1.824 archivos, 0 distintos en ambas raíces) y el informe se deriva del dataset.
  - **Se normaliza sola** con la primera acción en CASA que regenere el informe: corrección B1, ingreso manual o envío Mobile con cambios. El envío `900cd604` (14:51, foto de la guía 493827 ya ingresada) no lo regeneró porque no cambió datos (`reconciliacion_reporte.reporte_regenerado = false`).
- **Sin comprobar.** Si el caso simétrico ocurre en OFICINA con los informes publicados por CASA.
- **Corrección propuesta (no implementada).** Que la alineación traiga el informe vigente nombrado por `estado_operacion.json`, o que `_traer_publicados` descienda en `reportes/vigentes` respetando el registro de bajas de la retención. Se debe probar con dos raíces simuladas. Es una corrección de Motor y requiere reserva.
- **Evidencia (16/12, sólo lectura).**
  - `Test-Path` de la carpeta vigente en ambas raíces: `False` en `C:\AtlasTrabajo\Atlas` y `True` en G:.
  - Listado de `reportes/vigentes` de ambas raíces.
  - `Get-FileHash` de los dos `estado_operacion.json`.
  - Lectura del código citado.
  - Verificación de custodia con `python -m atlas_core.estado_confirmado --verificar`.
- **Relación.** Lo detectó la validación V-002. Es distinto del caso del 02/12 corregido en `a14b094`, en el que G: apuntaba a un informe ausente: hoy G: está sano y lo que falta es la raíz de trabajo.
- **Prioridad propuesta:** P1. No bloquea Desktop, pero degrada B1 tras cada cambio de equipo hasta la primera regeneración local.

### P-026 · Una fecha de emisión dudosa detiene todo el ingreso manual (guía 493836)

- **Alta:** 16/12/2026, diagnóstico en sólo lectura en CASA (Claude Code, a pedido de Javier). No se reprocesó nada ni se tocaron datos.
- **Estado real:** corregido en desarrollo (fase 1 `b2e90ac`, fase 2 al final de este registro); **sin instalar**. La guía 493836 está recuperada operativamente por Mobile y su fila ERROR sigue intacta por decisión de Javier.
- **Síntoma.** Javier ingresó en Desktop la foto `493836.jpeg` a las 16:19 (lote `20261216_161953_ad010b64`). Desktop respondió: «Guía guardada para revisión técnica, sin éxito de procesamiento: RuntimeError: OCR: ValueError: Fecha de emisión truncada sin consenso focal; requiere una captura más legible. (tras 7.4s)».
- **Estado comprobado.**
  - **Foto original conservada.** Está en `operacion/entradas/20261216_161953_ad010b64/493836.jpeg`, en la raíz de trabajo y en G:. Las dos copias tienen el mismo SHA-256 que el manifiesto de ingesta (`db85db01…2d524`). Mide 720 × 1280 y pesa 79 KB: es una imagen comprimida, probablemente reenviada por mensajería. Una persona lee la fecha de emisión 16-12-2026, y la fecha de salida del documento también es 16-12-2026. No hay traza OCR de esta guía, así que la evidencia de las lecturas focales (`evidencia_manual`) se perdió.
  - **Dataset.** Hay una fila `archivo=493836.jpeg` con `estado_procesamiento=ERROR`, sin número de guía, sin transporte y sin ningún campo documental. Es la única fila con ERROR y la única sin número de guía de las 983 filas. El dataset es idéntico en la raíz de trabajo y en G: (`69e03511…`) y coincide con el que declara `estado_operacion.json`. Su `indicador_revision` y su `estado_documental` quedaron en `OK`, aunque `procesar_carpeta` escribe `REVISAR`: algún recálculo posterior los deriva de los motivos de revisión, y la fila no tiene ninguno. Ese recálculo no se identificó con certeza; `chofer_operacional.py:130` es un candidato. `estado_operacional` sigue en `REQUIERE_REVISION`.
  - **Informe.** La guía sólo aparece en `documentos_sin_transporte.csv` de los informes posteriores, incluido el vigente `reporte_mobile_20261216_195743_162997`. Su transporte, que en la foto parece `0000376585` y no se confirmó, no está en el dataset, así que el viaje falta en el informe.
  - **Sin tarjeta de Revisión.** La guía no figura en `decisiones_pendientes.json`, `pendientes_tecnicos.json`, `documentos_en_investigacion.json`, `catalogos_privados/incidencias_documentales.json`, eventos ni acciones operacionales. Desktop `95d47b7` lee `documentos_sin_transporte.csv` en `main.js`, pero no se encontró ninguna vista que lo muestre. Javier no tiene una tarjeta donde confirmar la fecha.
  - **Recuperación automática sin efecto.** El ciclo PULL de las 16:26 intentó recuperar campos de esta fila (lote `20261216T192616-21810899`: 1 intentada, 0 recuperadas). Leyó una copia con el proveedor del PULL, que no aplica la guardia de fecha, y no obtuvo chofer, tracto, carro ni material (`SIN_MEJORA`). Ese mecanismo no completa el número de guía, el transporte ni la fecha, ni cambia una fila de ERROR a OK.
- **Causa exacta (código de `2dfb400`, sin ejecutarlo).**
  1. El ingreso manual de Desktop activa `ATLAS_OCR_MANUAL=1`, y `crear_proveedor_ocr` usa entonces `RapidOCRManualProvider` (`ocr_provider.py:771-774`).
  2. La guardia de fecha está dentro de `RapidOCRManualProvider._bloques_adaptados` (`ocr_manual.py:84-92`), es decir, en la obtención de los bloques OCR de toda la página. Cuando la fecha a la derecha de «FECHA DE EMISIÓN» está truncada, se relee esa línea y `consensuar_fecha` exige un único valor completo leído con confianza ≥ 0,70 en al menos dos variantes. Si no lo hay, lanza `ValueError`. Viene de `f05b154` (21/10/2026), que la introdujo para no inventar fechas.
  3. Como la excepción ocurre antes de devolver los bloques, `procesar_archivo` no llega a extraer ningún campo. La envuelve como `RuntimeError("OCR: …")` (`procesamiento_masivo.py:2537-2549`).
  4. `procesar_carpeta` trata cada documento como unidad independiente y escribe una fila vacía con `estado_procesamiento=ERROR` (`procesamiento_masivo.py:6977-7001`). Así no conserva lo que sí se leyó.
  5. `desktop_operacion.ingresar` ve la fila ERROR y lanza «Guía guardada para revisión técnica…» (`desktop_operacion.py:370-371`).

  La guardia es correcta en lo que protege, porque no publica una fecha adivinada. El defecto está en dónde actúa: invalida la lectura de toda la guía en vez de dejar la fecha como campo en duda con su motivo de revisión y su tarjeta.
- **Relación con el diario 9145: ninguna causal.**
  - El diario de custodia 9145 (`8874c525…`) está en revisión permanente desde el 15/12, con `CONTENIDO_NO_CUSTODIADO` en `catalogos_privados/registro_relaciones_diario` y `operacion/actual`. Aparece igual en todos los ciclos PULL del día, antes y después del ingreso.
  - El ingreso tuvo el turno: el PULL cedió a Desktop a las 16:19:39. El ciclo de las 16:20 terminó con código 1 `ESCRITOR_LOCAL_OCUPADO`, que es lo esperado con Desktop operando. Los ciclos de las 16:22 en adelante terminaron con código 0.
  - El fallo ocurre en el OCR, antes de cualquier escritura custodiada. Depende sólo del contenido de la imagen. La fila ERROR y el manifiesto se publicaron sin diferencias entre raíces.
- **¿Puede Javier recuperarla hoy?** Por lectura de código; ningún camino se ejecutó.
  - **B1: no.** B1 localiza las guías por `numero_guia` (`revalidacion_documental.py:5450-5455`, `b1_operador.py:3433-3437`), y esta fila no tiene número. B1 respondería «No encontré la guía 493836». Tampoco hay un camino B1 para dar identidad a una fila ERROR.
  - **Desktop: sí, con condiciones.** Debe ingresar una foto **nueva y más nítida**, tomada directamente con la cámara y no reenviada por mensajería, con **exactamente el mismo nombre** `493836.jpeg`.
    - Desktop no la detiene como existente, porque compara por número de guía y la fila no lo tiene.
    - `procesar_carpeta` la trata como relectura del mismo `archivo` con otro contenido. Si la lectura nueva termina OK con guía y transporte, `_evaluar_relectura` la promueve y reemplaza la fila ERROR en su lugar, sin duplicar.
  - **Lo que no sirve:**
    - **La misma foto:** se omite por tener el mismo SHA-256, y Desktop repite el error leyendo la fila antigua. No duplica nada, pero deja otra carpeta de entrada.
    - **Una foto o un PDF con otro nombre** (por ejemplo, `493836.jpg`): se ingresa como documento nuevo y la fila ERROR queda huérfana en el dataset.
    - **Una foto nueva marcada `DOCUMENTO_DEGRADADO`:** se rechaza como `EVIDENCIA_PEOR`, porque la fila ERROR no tiene ese motivo.
    - **Una foto nueva con la fecha igual de ilegible:** vuelve a fallar por la misma guardia.
- **Corrección propuesta (no implementada; es del Motor y requiere reserva).**
  - Que la guardia no aborte la lectura. Debe dejar `fecha` vacía con un motivo de revisión propio y crear una tarjeta de Revisión para confirmar la fecha, con la lectura focal como evidencia. Puede proponer como candidato la fecha de salida del mismo documento, pero sin aplicarla sola.
  - Persistir la traza OCR y `evidencia_manual` también cuando el documento falla.
  - Que una fila ERROR no derive `indicador_revision=OK` ni `estado_documental=OK`, y que Desktop la muestre con una acción de reingreso.
  - Probar con la foto de 493836 en una réplica aislada.
- **Evidencia (16/12, sólo lectura).**
  - `operacion/actual/manifiestos_ingesta/20261216_161953_ad010b64.json` y `sha256sum` de la foto en ambas raíces y del dataset.
  - Fila de `analisis_completo_guias.csv` leída con `csv`.
  - `grep` de 493836, del SHA-256 y del lote en `operacion/`, `catalogos_privados/` y `reportes/vigentes/`.
  - Registros `%LOCALAPPDATA%\Atlas\logs\pull_ciclos\pull_20261216_1614…1632*.log`, con la cesión, `ESCRITOR_LOCAL_OCUPADO`, la recuperación de las 16:26 y el diario 9145.
  - Lectura del código citado de `2dfb400` y de Desktop `95d47b7`.
- **Relación.** Agrava P-002 (las tarjetas de Revisión no cubren este caso) y P-003 (datos ausentes desde el origen). Es distinto de P-016, que trata de la validación del reprocesamiento fotográfico.
- **Prioridad propuesta:** P1. Hoy afecta a una guía y existe un camino de recuperación, la foto nueva con el mismo nombre. Pero cualquier fecha truncada deja la guía fuera del informe, sin tarjeta y sin vía B1. Pasaría a P0 si se repite o si la foto nueva no la recupera.
- **Actualización 16/12/2026, tarde (Claude Code, CASA, a pedido de Javier).** Prioridad elevada a **P0 por decisión de Javier**. El pendiente sigue abierto: la guía se recuperó, pero el defecto de Atlas no está corregido.
  - **Encargo.** Recuperar 493836 sólo con la foto ya almacenada (Javier confirmó la fecha: 16/12/2026), con vista previa antes de tocar datos. **No se ejecutó ninguna escritura operacional.**
  - **Impedimentos comprobados para recuperar la fila ERROR con la foto almacenada** (réplica aislada en `C:/Atlas/pruebas/r493836-20261216`, con escritor simulado, sin red y sin credenciales):
    1. **El OCR no puede leer la fecha de esa foto.** Las cuatro relecturas focales leen `1-12-2026` con confianza de 0,91 a 0,93: se pierde el «6». La guardia hace bien en no aceptarla.
    2. **Con la fecha confirmada por una persona, el OCR sigue sin servir.** Se probó inyectando la fecha sólo en la réplica. RapidOCR normal, que es el del PULL, tampoco lee bien la imagen de 720 × 1280: no obtiene transporte, chofer, patentes ni horas, lee el cliente `CONETRIAATA` y marca `DOCUMENTO_DEGRADADO`.
    3. **La edición integral de ficha B1 rechaza los 15 cambios por «numero_guia: vacío»**, incluido el propio folio. Una fila sin folio no se puede editar por B1.
    4. **`DOCUMENTO_RECUPERAR_NUMERO_GUIA` está fuera de alcance**, aunque es la única acción que da folio a una fila sin número a partir del archivo:
       - Ni B1 ni Desktop la invocan. Sólo se llega a ella por `acciones_operacionales_cli`, que exige una sesión de identidad (`CORREGIR`).
       - En el canal `script` de `desktop_operacion`, RapidOCR queda bloqueado y el OCR es EasyOCR. Pero `C:\Atlas\pruebas\modelos-easyocr`, que es el `EASYOCR_MODULE_PATH` configurado, **está vacío desde el 11/12 a las 12:23**. El mantenimiento de almacenamiento no registra esa limpieza, así que la causa no está identificada. En `~/.EasyOCR/model` sólo hay un `temp.zip` parcial del 11/12 a las 09:26.
       - En la réplica, con RapidOCR, la acción leyó `493836` correctamente. Ver el punto siguiente.
    5. **No existe ninguna acción gobernada para retirar o marcar como superada una fila de documento**: `EVIDENCIA_ELIMINAR` está prohibida. Tampoco hay una que cambie `estado_procesamiento` de ERROR a OK.
    6. **Reingresar la misma foto no sirve.** A las 18:07 se reingresó por Desktop la misma foto (lote `20261216_180701_293454da`, mismo SHA-256 `db85db01…`). Se omitió sin duplicar y el dataset no cambió, pero dejó una segunda copia idéntica en `operacion/entradas`. La evidencia sigue resolviendo al lote original `20261216_161953_ad010b64`.
  - **Recuperación operativa efectiva (no la hizo Claude Code).**
    - A las 18:16 entró el envío Mobile `5008894b-48e8-4b51-834f-5871c2dc95dd`, desde la cuenta `chofer-prueba-javier`, con **otra captura** del mismo documento: 2160 × 3840, 694 KB, SHA-256 `44f31eab…`.
    - El envío trae el mismo encuadre que la foto de Desktop, con la misma hoja encima, pero en resolución completa.
    - Mobile lo procesó OK: guía 493836, **transporte 0000376565** (la lectura humana preliminar «0000376585» era errónea), 16-12-2026, CARLOS SIMON 15489424-1, VP8521/JD8659, CONSTRUMART SA CONCEPCION, B HORMIGON 22MM 12M A630-420HS (N), 28.315 kg, 07:39–10:52 y AZA COLINA.
    - Destino `AV. O'HIGGINS 361`, Talcahuano. Ruta calculada: 521,47 km.
  - **Verificación (solo lectura, 18:22–18:30).**
    - Viaje `0000376565` **CONFIRMADO** y una única vez en `viajes.csv` del informe vigente `reporte_mobile_20261216_211737_125671`.
    - Dataset (`a6f8bf71…`) y estado vigente idénticos en `C:\AtlasTrabajo\Atlas` y en G:.
    - PULL de las 18:22 con código 0.
    - Custodia **v4220, 1.842 archivos, 0 distintos**. El único diario abierto sigue siendo el 9145.
    - La exportación MBT de Desktop `95d47b7` no usa `documentos_sin_transporte.csv` ni `estado_procesamiento`.
    - OFICINA no se pudo verificar desde CASA: se alinea desde la custodia al abrir.
  - **Residuo pendiente.** La fila `493836.jpeg` (ERROR, sin identidad) sigue en el dataset y en `documentos_sin_transporte.csv`. No es un viaje duplicado, pero describe el mismo documento físico que la fila Mobile. Hoy no hay una vía gobernada para retirarla; la corrección de P-026 debe incluirla.
  - **Alcance que se suma a la corrección.**
    - Exponer una recuperación gobernada de filas ERROR desde su original conservado, con valores confirmados por una persona y ledger, sin depender de una foto nueva.
    - Una acción para marcar como superada una fila de documento cuando otra fila del mismo documento ya está vigente.
    - Restituir o vigilar los modelos EasyOCR del canal `script`.
  - **Sin comprobar.** Quién tomó y envió la captura Mobile con la cuenta de prueba. Se le preguntó a Javier.
- **Cierre del 16/12/2026 (Javier y Claude Code, CASA).**
  - **Origen del envío Mobile, confirmado por Javier.** Él mismo envió la guía desde la cuenta `chofer-prueba-javier`, porque la imagen se veía mejor en el teléfono que en la computadora. Con esto queda resuelto el punto «Sin comprobar» anterior.
  - **Decisión de Javier.** La fila ERROR `493836.jpeg` queda **intacta** hasta que se corrija el defecto. La guía está recuperada operativamente, pero **P-026 sigue abierto como P0**.
  - **Diferencia de resolución entre las dos imágenes** (es parte del diagnóstico).

    | Imagen | Resolución | Tamaño | SHA-256 | Resultado del OCR |
    |---|---|---|---|---|
    | Desktop: `operacion/entradas/20261216_161953_ad010b64/493836.jpeg` | 720 × 1280 | 79.584 bytes | `db85db01…2d524` | Fecha leída como `1-12-2026`; documento degradado |
    | Mobile: `operacion/mobile/envios/5008894b…/original.jpg` | 2160 × 3840 | 694.022 bytes | `44f31eab…4786` | Procesada OK, con todos los campos |

    - La Mobile tiene **3 veces más píxeles por lado (9 veces en total)** y es unas 8,7 veces más pesada.
    - Muestran el mismo documento con el mismo fondo, pero el encuadre no es idéntico. No se comprobó si la imagen de Desktop deriva de la misma captura, por ejemplo reducida al pasar por una aplicación de mensajería o al descargarla en el PC.
  - **Lo que ya se sabe de la recepción en Desktop** (código, sin ejecutar):
    - El Motor copia los bytes del archivo elegido sin transformarlos (`desktop_operacion.py:337`, `shutil.copyfileobj`). El SHA-256 del manifiesto coincide con el de la copia en ambas raíces.
    - En Desktop `95d47b7`, `src/imagenes_drag_drop.js` no contiene redimensionado ni recompresión. Es uno de los archivos locales reservados y pendientes de validación.
    - **No se revisó el ASAR instalado**, que puede llevar cambios fuera de git, ni el archivo de origen que Javier eligió en el PC.
  - **Tarea para cuando se aborde P-026.** Verificar si alguna parte de la recepción de imágenes en Desktop degrada la foto: el selector de archivos, el arrastre, el ASAR instalado o el origen del archivo en el PC. Para eso hay que comparar la resolución y el SHA-256 del archivo de origen con los de la copia en `operacion/entradas`. Si la degradación ocurre antes de Desktop, conviene que Desktop avise cuando reciba una imagen de baja resolución.
  - **Respaldo.** Los scripts de la réplica están en `docs/p026_ingreso_493836_20261216/`. Las fotos, el dataset y los resultados se quedan en `C:\Atlas\pruebas\r493836-20261216`. Hoy no se iniciaron desarrollos ni instalaciones.

- **Fase 2 (17/12/2026, desarrollo aislado, sin instalar).**
  - **Toda guía sin lectura aparece en Revisión.** El tipo `DOCUMENTO_SIN_LECTURA` (`documentos_sin_lectura.py`) cubre filas ERROR, sin folio o con marcadores de ausencia. La revalidación normaliza su estado y la regeneración publica la tarjeta.
  - **Se recupera desde la tarjeta.** B1 ejecuta `DOCUMENTO_IDENTIFICAR_SIN_LECTURA`, conservando el original y su traza.
  - **Las filas reemplazadas no se duplican.** `gestor_viajes` omite las filas SUPERADO y el reparador retira `DOCUMENTO_NO_PROCESADO`.
  - **Clasificación IA.** `FECHA_EMISION_ILEGIBLE` queda en `MOTIVOS_DOCUMENTALES_TECNICOS_NO_ELEGIBLES` (corrige un fallo de la fase 1 en `test_b1_universal_r7`).
  - **Pruebas.** `test_p026_documentos_sin_lectura` y `test_p026_fecha_ilegible`. Regresión completa sin fallos nuevos ([regresion.md](p028_revision_accionable_20261217/regresion.md)).
  - **Publicación.** Los commits están en la rama `feat/p026-ocr-revision-recuperable-20261217` (ver el historial).
  - **Pendientes de la fase 2.** La fila ERROR `493836.jpeg` sigue intacta en producción, por decisión de Javier. La verificación de una posible degradación de la imagen en la recepción de Desktop sigue sin hacerse.
- **Guía 493836: comportamiento previsto tras instalar y resolución (18/12/2026, verificado sobre una copia del dataset real con la foto original; sin datos operativos).** Detalle en `docs/p028_caso_377119_20261218.md` de la rama `feat/p028-transporte-equivalente-20261217`.
  - **Previsto.** En la primera regeneración con P-026 fase 2 (desde `5f88487`), la fila `493836.jpeg` (ERROR, sin folio) pasa de OK a REQUIERE_REVISION. Se comprobó igual con `3c10547` y con `3a0433d`.
  - **Resolución efectiva desde la tarjeta.**
    - Con «es la guía 493836» y «sí», B1 ejecuta `DOCUMENTO_IDENTIFICAR_SIN_LECTURA` en modo SUPERAR.
    - La fila queda SUPERADA por la guía vigente `mobile/5008894b…` (transporte 0000376565) y conserva su error original. La tarjeta se retira.
    - La fila Mobile y su viaje no cambian. No hay duplicados y el dataset sigue con 992 filas.
  - **Limitación (defecto de P-026, sin corregir).** La tarjeta `DOCUMENTO_SIN_LECTURA` sólo se publica con una reconciliación **sin alcance por guías**.
    - La publican las acciones de catálogo y la reconciliación completa.
    - No la publican las reconciliaciones focales: correcciones de campo, ingreso, reintento de rutas y recuperación incremental.
    - Desktop ya no ejecuta la reconciliación completa al abrir.
    - Tras instalar, la fila puede quedar en revisión sin tarjeta hasta la primera acción sin alcance. Medido: tras la unión de 493929, la fila queda REVISAR y no hay tarjeta; tras una reconciliación completa, la tarjeta aparece.
    - **Pendiente:** que la reconciliación focal también publique y retire estas tarjetas (lo que ya hace `documentos_sin_lectura.reconciliar_decisiones`), con nueva certificación. No se desarrolla sin autorización.

### P-027 · Renombrar la cuenta Mobile `chofer-prueba-javier`

- **Alta:** 17/12/2026, después del cierre de la jornada del 16/12, a pedido de Javier. Queda **programado para el 18/12/2026; no se ejecuta el 17/12**. Al registrarlo **no se ejecutó nada**: sólo se leyó código y datos.
- **Pedido de Javier.**
  - Nombre visible: «Javier Admin».
  - Usuario de inicio de sesión: `javier-admin`.
  - Se conservan la identidad interna, la contraseña, los permisos actuales y todo el historial de envíos.
  - No se crea una cuenta nueva ni se elimina la existente.
  - Lo que envíe desde esta cuenta debe seguir asociado al chofer real de cada guía, no a Javier.
- **Cómo está guardada la cuenta** (Worker en producción `33f90c4`, sólo lectura).
  - Las cuentas Mobile viven en D1, en la tabla `mobile_usuarios_cloud`, no en el Motor. El `catalogos_privados/usuarios_mobile.json` de CASA tiene 18 cuentas (`chofer_id` y hash) y **no incluye ésta**.
  - Columnas: `usuario_id` (clave primaria), `empresa_id`, `chofer_id`, `nombre_usuario` (único; es el que se escribe al iniciar sesión), `nombre_chofer` (el nombre visible), `password_hash`, `activo`, `tokens_validos_desde`, `gestion_admin` y `gestion_version`.
  - `chofer-prueba-javier` es el **`chofer_id`**: la identidad interna que llevan los envíos. **No se comprobaron los valores actuales de `usuario_id`, `nombre_usuario`, `nombre_chofer`, `empresa_id` ni `gestion_admin` de la fila**, porque no se consultó D1.
- **Qué cambiar y qué no.**
  - Sólo `nombre_usuario` pasa a `javier-admin` y `nombre_chofer` a «Javier Admin».
  - Quedan intactos `usuario_id`, `chofer_id`, `empresa_id`, `password_hash`, `activo` y `tokens_validos_desde`.
  - **No se debe cambiar el `chofer_id`**: es la clave con la que están guardados los envíos anteriores (en `envio.json`, en la procedencia `MOBILE:chofer-prueba-javier` de `eventos_operacionales.json` y en las tablas Cloud por `chofer_id`). Cambiarlo rompería la trazabilidad.
- **Efecto esperado** (por lectura de código; no probado).
  - **Sesión.** El inicio de sesión busca por `nombre_usuario` (`worker.js:323`), pero el token se emite por `usuario_id`/`chofer_id` (`crearSesion`). La contraseña sigue valiendo, y la sesión abierta debería seguir funcionando, aunque eso hay que confirmarlo. El próximo inicio de sesión se hace con `javier-admin`.
  - **Envíos anteriores, comprobado el 17/12.** La cuenta tiene 5 envíos de los 520 que hay en CASA. Ninguno quedó atribuido a Javier como chofer: el chofer de cada fila sale de la lectura de la guía.

    | Envío | Recibido | Guía | Chofer en el dataset |
    |---|---|---|---|
    | `5008894b` | 16/12 | 493836 | CARLOS SIMON |
    | `582cfc39` | 16/10 | 482402 | RENÉ GARCÍA |
    | `dc81c9a4` | 06/10 | 475416 | LUIS VARAS |
    | `5dd077a0` | 11/11 | 484396 | sin fila propia (evidencia o reenvío de una guía ya existente) |
    | `e79c617e` | 07/10 | 475498 | sin fila propia (evidencia o reenvío de una guía ya existente) |
- **Impedimentos y riesgos que hay que resolver antes de ejecutar.**
  1. **No hay una vía administrativa para renombrar.** Las rutas `/api/admin/empresas/:e/usuarios-mobile` de `33f90c4` sólo permiten crear, `deshabilitar`, `habilitar` y `contrasena`. Quedan dos caminos:
     - una ruta nueva del Worker, que es un desarrollo y requiere un despliegue;
     - una actualización SQL puntual en D1, revisada y auditada.

     El trigger `mobile_usuarios_cloud_autoridad_actualizar` (0016) aborta un cambio de `nombre_usuario` en una cuenta con `gestion_admin = 1` si `gestion_version` no sube. Si se hace por SQL, debe subir `gestion_version` y dejar un registro en `admin_auditoria_mobile`. Decide Javier.
  2. **`nombre_usuario` es único.** Hay que comprobar antes que `javier-admin` esté libre.
  3. **Nombre visible y chofer.** «Javier Admin» quedaría en `nombre_chofer`. Hay que comprobar dónde se muestra ese campo:
     - en la PWA;
     - en la vista «Envíos Mobile» de Desktop (`src/chofer_identidad_mobile.js`, `src/estados_mobile.js`);
     - en cualquier cruce que asocie el envío con un chofer del catálogo.

     El objetivo es que Atlas nunca tome a «Javier Admin» por chofer de una guía. Hoy el `chofer_id` de esta cuenta no existe en el catálogo de choferes, así que el chofer de cada guía sale del documento.
  4. **Wrangler.** La credencial del perfil estaba vencida en registros anteriores. Hay que comprobarla antes de cualquier consulta o cambio en D1.
- **Procedimiento propuesto para el 18/12/2026** (con vista previa y aprobación de Javier antes de cualquier escritura).
  1. Consultar D1 en sólo lectura: la fila completa de la cuenta (sin el hash), `javier-admin` libre, `gestion_admin` y `gestion_version`.
  2. Elegir la vía (ruta del Worker o SQL auditado) y mostrar a Javier el antes y el después de la fila.
  3. Aplicar sólo `nombre_usuario` y `nombre_chofer`.
  4. Verificar:
     - inicio de sesión con `javier-admin` y la contraseña actual;
     - que el usuario anterior ya no entra;
     - que la sesión abierta sigue funcionando;
     - un envío de prueba asociado al chofer de la guía;
     - los 5 envíos anteriores intactos en Cloud, en CASA y en G:;
     - un PULL con código 0 y la custodia sin diferencias.
- **Ejecución, 17/12/2026** (adelantada por decisión de Javier; vía elegida: SQL puntual y auditado en D1, sin desarrollo ni despliegue). Evidencia y scripts en `docs/p027_cuenta_mobile_20261217/`.
  - **Corrección del diagnóstico.** El usuario de inicio de sesión **no era** `chofer-prueba-javier`, sino `javier-cloud-prueba`, con el nombre visible «Javier prueba Cloud». `usuario_id` `d34b0716-0210-482e-8d26-9a3f2c645c1c`, `gestion_admin = 0` y `gestion_version = 0`: el trigger 0016 no aplica y no hubo que subir `gestion_version`.
  - **Comprobaciones previas en sólo lectura.**
    - `javier-admin` estaba libre en D1, en el registro administrativo (único usuario `admin.mbt`) y en `mobile_intentos`.
    - Era la única cuenta con este `chofer_id`.
    - Wrangler estaba sin credencial: Javier autorizó un nuevo `wrangler login`.
    - Antes del cambio se guardó la fila sin el hash, la huella del hash y el marcador de Time Travel.
  - **Cambio.** `UPDATE` de `nombre_usuario` → `javier-admin` y `nombre_chofer` → «Javier Admin», aplicado el 17/12 a las 09:14:35 (-03). Exigía los valores exactos de la lectura previa. Resultado: `changes = 1`.
  - **Verificación posterior.** Sólo cambiaron esos dos campos. Quedaron idénticos:
    - la huella de la contraseña;
    - `usuario_id`, `chofer_id`, `empresa_id`, `activo`, `gestion_*` y `tokens_validos_desde`;
    - los **10** envíos Cloud de la cuenta (los 5 reales y 5 sintéticos del 23/09);
    - las 9 sesiones, 5 de ellas vigentes;
    - el esquema, los triggers, las 17 migraciones y `admin_auditoria_mobile`;
    - los 5 envíos reales en CASA y en G:, con el chofer real de cada guía en el dataset (985 filas).

    Los PULL de las 09:16 y 09:18 terminaron con código 0.
  - **Auditoría.** `admin_auditoria_mobile` sólo admite CREAR, DESHABILITAR, HABILITAR y RESTABLECER. No se insertó una fila con otra acción ni se cambió el esquema. La auditoría está en la carpeta de evidencia, en este Diario y en COORDINACION.md.
  - **Reversión.** Sólo con `reversion.sql`, que devuelve los dos nombres. Por decisión de Javier no se restaura la base completa.
  - **Dependencia registrada, sin modificar por decisión de Javier.** Estos scripts manuales de Atlas-Mobile-Cloud tienen escrito `javier-cloud-prueba`:
    - `scripts/e2e_cloud_motor_segura.ps1`;
    - `scripts/provisionar_usuario_prueba.ps1`;
    - `scripts/rotar_y_probar_usuario_cloud.ps1`;
    - `scripts/verificar_contrato_v2_publico.ps1`.

    Si se vuelven a usar, hay que poner `javier-admin`. `provisionar_usuario_prueba.ps1` crearía otra cuenta con el nombre antiguo.
  - **Inicio de sesión validado (17/12, 09:23).** Javier confirma que entra a Mobile con `javier-admin` y ve «Javier Admin». En D1, sólo lectura (`evidencia/07_d1_tras_login.txt`):
    - hay 2 sesiones nuevas de la cuenta (de 9 a 11; vigentes de 5 a 7; la última a las 12:23:41Z);
    - la cuenta, la huella de la contraseña y los 10 envíos están idénticos a los de después del cambio.

    Sesión de Wrangler cerrada y reserva liberada.
  - **Pendiente para cerrar: sólo el próximo envío real.** No hay una guía disponible el 17/12. Con el próximo envío de `javier-admin` hay que comprobar:
    - que el envío lleva el `chofer_id` `chofer-prueba-javier`;
    - que el dataset queda con el chofer real de la guía;
    - que los 10 envíos anteriores siguen intactos;
    - que el PULL termina con código 0 y la custodia sin diferencias.
  - **Pendiente original (referencia).**
    - Iniciar sesión en Mobile con `javier-admin`.
    - Comprobar que `javier-cloud-prueba` ya no entra.
    - Hacer un envío de prueba asociado al chofer real de la guía.
    - Comprobar que el PULL termina con código 0 y la custodia sin diferencias.

    **P-027 no se cierra hasta que Javier lo confirme.**
- **Relación.** Cuenta usada en P-026 para recuperar la guía 493836 (envío `5008894b`). Relacionado con P-011 (sesiones Mobile) y P-008 (multiempresa).
- **Prioridad propuesta:** P2. Es un cambio de nombre y no afecta la operación.

### P-028 · Tarjetas de Revisión sin acción útil

- **Alta:** 17/12/2026, a pedido de Javier: «aparecen 13 tarjetas en Revisión sobre las que no puedo realizar ninguna acción útil». Diagnóstico en sólo lectura y en una copia aislada (`C:/Atlas/pruebas/tarjetas13-20261217`, escritor simulado, sin token Cloud). **No se modificó ningún dato operativo.**
- **¿Estaba registrado?** En parte.
  - P-002 y el inventario de la auditoría contaban las 14 tarjetas como «bandeja operativa».
  - `docs/RECUPERACION_AGRUPADA_RUTAS_20261211.md` y la resolución del 14/12 dejaron estas guías pendientes de decisiones de Javier.
  - En ningún registro figuraba que las tarjetas no permiten actuar.
- **Las tarjetas reales.**
  - Son 14 decisiones, todas `DESTINO_NO_RESUELTO` con `revision_ruta_destino_confirmado`: el destino está confirmado por una persona y la ruta no se calcula.
  - Desktop muestra 13 porque agrupa 493364 y 493365.
  - Las reconstruye `_revisiones_ruta_destino_confirmado` (`decisiones_pendientes.py`) en cada regeneración, a partir del destino vigente del ledger, y sólo las retira cuando la ruta proyectada está calculada.
- **Defectos generales comprobados en la copia.**
  1. **«Recalcular ruta» + «sí» repite el mismo fallo.** En 8 tarjetas `EJECUTADA` dejó el mismo motivo y la tarjeta abierta: es un bucle sin evidencia nueva.
  2. **La tarjeta sólo acepta una dirección nueva.**
     - No acepta coordenada, planta de origen, número de transporte ni elección entre ubicaciones duplicadas. Todas responden «No entendí la corrección de el destino».
     - Esas acciones existen en B1, pero sólo en el chat general.
  3. **La coordenada del chat exige el nombre exacto del catálogo.**
     - Falla si el destino no está catalogado (464699, 473638).
     - No alcanza a la guía si su texto difiere del catálogo: en 464746 dice «CAMINO» y el catálogo «CAM.».
  4. **Motivos técnicos presentados como tarea de Javier.**
     - `SIN_CONEXION` («Falló la conexión») y `SIN_CREDENCIAL` («Avise al administrador») aparecen en las tarjetas de SANTA ISABEL, cuyo bloqueo real es la elección entre dos puntos.
     - Esas guías nunca entraron al reintento (`intento` vacío).
  5. **Problemas de origen presentados como destino.** 488503 (destino = planta AZA Colina = origen) y 484649 (sin transporte no se puede fijar el origen).
  6. **Una decisión confirmada no se reutiliza por una diferencia de escritura.** El catálogo `05b006b6` «INTERIOR NUEVA O1148» (con letra O) tiene la coordenada que confirmó una persona. El destino vigente de 493294 dice «01148» y no se vincula. Incluso con «O1148», el geocodificador lleva la dirección a Angol.
- **Tarjeta por tarjeta (17/12).**

  | Guía(s) | Bloqueo real | Acción que existe hoy | Quién resuelve |
  |---|---|---|---|
  | 464653 | El destino humano dice RIESCO 2903, que no existe. El catálogo y INE tienen el 5903 | En la tarjeta: «la dirección es PDTE. RIESCO 5903, LAS CONDES» (en la copia: 27,72 km, tarjeta resuelta). La tarjeta no la propone | Javier, con la propuesta a la vista |
  | 473425, 485208, 485242, 493364/493365 | SANTA ISABEL 585 con 2 puntos confirmados a 535 m | Sólo en el chat: «la ubicación correcta de SANTA ISABEL 585 es la N» (recalcula 6 guías, también la 482458) | Javier, viendo los puntos |
  | 488503 | El origen AZA Colina es también el destino | Sólo en el chat: «la planta de origen de la guía 488503 es …» (cambia 488503 y 488504) | Javier |
  | 484649 | Transporte «No encontrado»: no se puede fijar el origen | Sólo en el chat: primero el transporte (leyendo el original), después el origen | Javier, con el original |
  | 493294 | Coordenada humana ya catalogada con O/0 distinto | Ninguna útil | Técnico: Atlas |
  | 464746 | Camino El Noviciado sin número | La coordenada del chat no alcanza esta guía | Javier da el punto, más una corrección técnica |
  | 464699 | CATEDRAL 758, Cauquenes, no encontrada. El catálogo «CATEDRAL 759» tiene un punto a unos 50 km | Ninguna | Javier da el punto |
  | 472541 | Servidumbre minera, Antofagasta | Sólo en el chat, con el nombre exacto | Javier da el punto |
  | 473638 | CAMINO LONQUÉN 15388: el punto cae en Cerrillos | Ninguna | Javier da el punto |
  | 485038 | DR. LUCAS SIERRA 3710: no está en INE ni en los proveedores | Reescribir la dirección (es probable que vuelva a fallar) | Javier da el punto o el número |

- **Requisitos obligatorios de Javier (17/12).**
  1. Toda acción de resolución de B1 está disponible desde la tarjeta correspondiente.
  2. Los problemas técnicos se gestionan solos, con reintentos controlados y registro técnico, sin contarse como decisiones pendientes.
  3. Las ubicaciones posibles se ven en un mapa y se abren en Google Maps, sin interpretar coordenadas.
  4. Desde la tarjeta se puede consultar el documento original.
  5. Las decisiones confirmadas se reutilizan solas cuando la coincidencia es inequívoca y territorialmente válida.
  6. Las normalizaciones son generales, nunca excepciones por número de guía.
  7. Antes de confirmar se muestran las guías afectadas.
  8. Las decisiones persisten y se sincronizan entre CASA y OFICINA.
  9. Ninguna tarjeta se cierra artificialmente, desaparece sin justificación ni genera un bucle.
  10. Se revisan las demás categorías de tarjetas.
- **Decisión de Javier.** No confirmará direcciones, coordenadas ni plantas sin verificarlas. Las resolverá desde Atlas cuando las herramientas estén disponibles: **no se aplica ninguna decisión operativa en su nombre.**
- **Coordinación.** Se desarrolla junto con P-026 (misma rama y worktree), porque comparten la ruta de tarjetas en B1 (`b1_operador.py`) y la presentación en Desktop (`decisiones_pendientes_ui.js`). Reserva en COORDINACION.md (17/12).
- **Prioridad:** P0, por decisión de Javier al autorizar el desarrollo.
- **Cierre del desarrollo (17/12/2026, aislado, sin instalar).** Detalle en [README](p028_revision_accionable_20261217/README.md).
  - **Acción nueva `DOCUMENTO_UBICAR_DESTINO`.** Recibe un punto verificado (enlace de Google Maps o coordenada), con validación de Chile, de la comuna según INE, de la precisión, de los puntos contradictorios y de los puntos repetidos.
  - **Bloqueo real por tarjeta.** UBICACIONES_CONTRADICTORIAS, ORIGEN, UBICACION o TECNICO, con mapa y Google Maps en Desktop. Los técnicos se reintentan solos y no cuentan como pendientes.
  - **Todas las acciones B1 desde la tarjeta.** Elección «es la N», planta, transporte y otros datos nombrados de la misma guía. «Carro», «rampla» y «semirremolque» identifican la rampla.
  - **Propuesta de la misma calle.** 464653 propone «PDTE. RIESCO 5903» y se confirma desde la tarjeta (comprobado en una copia fresca).
  - **Sin límite de 60 rutas.** La elección de ubicación muestra todas las guías y pide una sola confirmación. Las consultas reales se espacian en tramos de 60 por minuto dentro del lote atómico (SANTA ISABEL «es la 2»: 97 guías, 98/98 cambios en la copia).
  - **«Ver guía original»** en las 15 categorías de tarjeta.
  - **Certificación.** Regresión Motor sin fallos nuevos ([regresion.md](p028_revision_accionable_20261217/regresion.md)). Desktop: 1740 pruebas con los mismos 9 fallos previos.
  - **Fallos previos.** Clasificados como P-031. La clase E no queda cubierta por esta certificación.
  - **No se aplicó ninguna decisión operativa en producción.** Las 14 tarjetas reales siguen pendientes de Javier.
- **Decisión de Javier (17/12): otros campos de la misma guía desde la tarjeta.** Acepta que la tarjeta permita corregir otros campos de la guía (planta, transporte, folio, rampla…), siempre con vista previa y confirmación, y **sin cerrar la incidencia original hasta resolverla**. Es la regla que prueba `test_otro_dato_desde_la_tarjeta_pasa_por_vista_previa_y_no_cierra_en_falso`.
- **Paquetes publicados (17/12/2026, sin instalar).** Autorizado por Javier sólo para construir, publicar, registrar y verificar. Detalle y huellas en [p028_distribucion_20261217.md](p028_distribucion_20261217.md).
  - **Versión `P028-20261217-9522512F`.**
    - Motor `5f88487` (bundle sobre `2dfb400`).
    - Desktop `da177e7`: ASAR `9522512F`, ZIP `5E5F8626`.
    - Kit `kit/p028-20261217` = `a316fc6`, para CASA y OFICINA.
    - Retorno: `2dfb400` + `A9A0342E` (carpeta `2026-12-15`, intacta).
  - **Ubicaciones.** Drive `distribucion/desktop/2026-12-17` (`1poDASUOIzJze0CXeuIKCvaW8jV7yBS4s`) y la rama huérfana `distribucion/p028-20261217` de Atlas-Viajes-Desktop.
  - **Verificación.** Descarga independiente desde la API de Drive y desde GitHub, con SHA-256 iguales. Kit sintético 50/50 en CASA y en OFICINA. Humo Electron sin errores.
  - **Precondiciones para instalar.**
    - `COORDINACION.md` de `C:\Atlas\Proyecto-Atlas` está modificado sin commit (Codex); el kit exige un árbol limpio.
    - Desktop cerrado.
    - El único diario de custodia abierto debe ser el `9145`.
    - Simulación real en OFICINA.
  - **No incluidos:** el alta en `CERTIFICADOS` (Codex) y el descriptor Cloud.
- **Guía 493929 y transportes de 6 y 10 dígitos (17/12, rama `feat/p028-transporte-equivalente-20261217`). Certificada en aislamiento y publicada en GitHub: Motor `3c10547`, Desktop `16b3bf0`. Sin instalar ni activar.**
  - **Causa.** `resolver_envio_mobile.validar_transporte_destino` comparaba el texto literal: «377119» ≠ «0000377119». El viaje existe (guía 493928, ANDRES TORRES, CAMINO LO RUIZ 2901, RENCA). Al no encontrarlo, el envío se trató como transporte nuevo y se exigieron 10 dígitos. La misma regla literal está en B1 (exactamente 10 dígitos), en la asociación Mobile, en las consultas B1 y en `gestor_viajes`.
  - **Mientras tanto.** El sistema instalado ya acepta «0000377119»: Javier puede escribirlo así.
  - **Arreglo en desarrollo.** Una sola regla, `atlas_core/numero_transporte.py`: hasta 10 dígitos, al menos 6 significativos, y sólo ceros a la izquierda. Se aplica en el resolutor, B1, acciones, Mobile, consultas, aprobaciones y `gestor_viajes`, sin tocar el OCR. Tiene 90 pruebas focales en verde. Desktop deja de mostrar texto técnico en la tarjeta.
  - **«Estado confirmado».** Era el prefijo de un `log.warning` de `estado_confirmado.py` que salía por stderr, porque `desktop_operacion_cli` no tenía logging configurado. Desktop mostraba todo el stderr en la tarjeta. El arreglo lo manda a `logs/desktop_operacion.log`.
  - **Otros afectados.**
    - Envíos con transporte «No encontrado»: 493929, 493927 (mismo chofer, probablemente 0000377119) y 492111 (ilegible).
    - Tarjetas por falta de transporte: DESTINO de 484649, 493929 y 493927; CHOFER_DESCONOCIDO y ORIGEN de 493927.
    - 480728 tiene un transporte de 9 dígitos (`000036042`, falta un dígito real; no se completa).
  - **Fecha del viaje de 493928:** en el dataset vigente es 17-12-2026; la nota anterior (17-11-2024) quedó obsoleta.
  - **Certificación de la corrección (17/12, autorizada por Javier).** Detalle en `docs/p028_transporte_equivalente_20261217.md` de la rama.
    - **Equivalencia sólo humana.** «377119» y «0000377119» son el mismo transporte únicamente cuando una persona lo escribe o confirma. La forma guardada es siempre la de 10 dígitos. Una lectura OCR que no es un transporte válido no se completa: queda «No encontrado» y la lectura se conserva aparte.
    - **Integridad central** (`atlas_core/integridad_viaje.py`). Un chofer o una fecha distintos **bloquean**. Si falta el chofer o la fecha, la persona ve un aviso claro con el original y debe confirmar expresamente (en Mobile, una segunda confirmación queda registrada como decisión suya). Los caminos automáticos nunca unen sin chofer y fecha completos.
    - **Siete caminos con la misma regla:** confirmación Mobile sin documento leído, asociación Mobile por folio, asociación Mobile por transporte, rescate del reparador, `_reparar_campos_documento`, ingreso OCR inicial y relleno MISMO_VIAJE. Cada uno tiene pruebas negativas.
    - **480728** (`000036042`): deja de verse OK. Publica una tarjeta TRANSPORTE_INVALIDO («Escriba el transporte correcto en «Corregir con B1»»), la única en todo el dataset. La búsqueda «36042» lo encuentra sin darlo por válido. **La tarjeta aparecerá sólo después de instalar.**
    - **Presentación.** Desktop muestra el transporte sin ceros a la izquierda (detalle, incidencias, ficha B1, Excel y PDF MBT); se guarda la forma de 10 dígitos.
    - **Casos reales** sobre una copia del dataset (G: sin cambios, SHA-256 igual antes y después):
      - 493929 «377119» → se une a 0000377119 con chofer y fecha completos;
      - 493927 → falta corroborar chofer y fecha: **Javier debe revisar el original** y confirmar dos veces si corresponde;
      - 492111 «37253» → rechazado como incompleto; no se asocia solo;
      - 480728 → ver arriba; 480715 → válido como número, pero es una colada (P-032).
    - **Regresión completa Motor:** 54 fallos, 9.204 aprobadas, 3 omitidas, 1 error de colección. Frente a la línea base, se corrige `test_b1_universal_r7` y aparece `test_trazabilidad_ocr::test_traza_no_cambia_campos_finales_extraidos`, intermitente y preexistente: compara la hora de ingesta y falló 5 de 10 veces en la base `5f88487` (P-031). **Desktop:** 1.749 pruebas, 9 fallos, iguales a la base.
    - **Verificación independiente** de otra sesión de Claude Code en sólo lectura: conforme. Sus dos observaciones (prueba negativa del rescate y registro del error) se aplicaron.
    - **Distribución.** El paquete `P028-20261217-9522512F` no incluye esta corrección y queda intacto. Instalarla requiere un paquete nuevo con la certificación de `3c10547` y autorización de Javier.
- **Caso real 377119 (18/12/2026): 493927, 493928 y 493929, un solo viaje de ANDRES TORRES. Certificado en aislamiento y publicado en GitHub (Motor `3a0433d`, certificación en `01ac407`, rama `feat/p028-transporte-equivalente-20261217`; Desktop sin cambios desde `16b3bf0`). Sin instalar ni activar.** Detalle en `docs/p028_caso_377119_20261218.md` de la rama.
  - **Rectificación del 17/12.** Eran falsas dos afirmaciones: «el sistema instalado ya acepta 0000377119» y «escribir 0000377119 ya une 493929». La certificación del 17/12 probó la función de pertenencia, no el camino completo de la capa. Con «0000377119», el Motor instalado (`2dfb400`) y el certificado (`3c10547`) rechazan: «el transporte 0000377119 tiene 1 evento(s) operacional(es) activo(s)».
  - **Causa.** `_precondiciones_cambio_transporte` (desde `c91a260`, 30/09) bloqueaba cualquier evento activo, en el viaje de origen y en el de destino. El evento es la observación del chofer «ADICIONAL DE 30.OOO POR CARGA EN VERSALLES» (`c79599c9…`), ligada sólo a 493928. Revisión, B1 y Envíos Mobile pasan por esa precondición.
  - **Corrección.**
    - Agregar una guía a un viaje con eventos coherentes se permite: el evento se conserva íntegro y sólo amplía sus guías, con historial `VINCULO_AMPLIADO` y control de versión entre la vista previa y la confirmación.
    - Sacar una guía de un viaje con eventos sigue bloqueado. También bloquean un vínculo inconsistente, una agrupación y las contradicciones de chofer o fecha.
    - El MBT publica el chofer corregido por una persona.
    - La reevaluación Mobile usa la fila vigente: `3c10547` degradaba el envío de 493928 por su fecha OCR de 2024.
  - **Acreditado sobre copias del dataset real** (idénticas a G:, que no cambió):
    - las tres guías quedan en un viaje, con el mismo `viaje_id`;
    - se asocia con 377119 y con 0000377119, desde la tarjeta y desde B1;
    - el evento queda íntegro;
    - no se pierden observaciones, incidencias, adicionales, documentos ni datos confirmados;
    - el viaje suma 27.591 kg y el MBT muestra cada guía una vez, como DIRECTO;
    - siguen rechazándose otro chofer, sacar una guía del viaje y un transporte incompleto;
    - la regla es general: hay una prueba sintética con una estadía aprobada con montos.
  - **Regresión completa del Motor sobre `3a0433d`:** 53 fallos, 9.218 aprobadas, 3 omitidas y 1 error de colección. Sin fallos nuevos frente a `3c10547`. Sólo deja de fallar `test_trazabilidad_ocr::test_traza_no_cambia_campos_finales_extraidos`, intermitente y preexistente (P-031). La certificación y la prueba de interrupción entre escrituras están en `01ac407` (misma rama, sin cambios en `atlas_core`). Desktop sin cambios (`16b3bf0`).
  - **Adicional «30.OOO» = $30.** Registrado como **P-034** (sin desarrollar). Ya era así antes y esta corrección no lo modifica.
  - **Fecha del evento: de 2024-11-17 a 2026-12-17.**
    - El evento se creó a las 14:35 (Chile) tomando la fecha y el tracto del viaje publicado en ese momento: la lectura OCR de 493928 (17-11-2024, AL1679).
    - Javier corrigió la guía en la ficha B1 a las 14:44, pero los eventos no se vuelven a enriquecer.
    - 17/12/2026 es la fecha de todas las guías legibles del viaje (493928 y 493929). 493927 no tiene fecha legible y no se usa.
    - El historial original (CREADO, ENRIQUECIDO) queda intacto, y cada ampliación agrega `VINCULO_AMPLIADO` con la fecha y las guías de antes y después.
  - **Una sola entrega: requiere corregir el cliente en B1.**
    - Con sólo el transporte, el viaje queda con 3 entregas al mismo destino, porque 493927 y 493929 tienen el cliente leído por OCR.
    - Con el cliente de ambas corregido en B1, queda 1 entrega y el MBT muestra ACEROS COX COMERCIAL SA en las tres filas.
    - El RUT del cliente no cambia la consolidación.
  - **Fila 493836.jpeg.** Pasa a REQUIERE_REVISION en la primera regeneración tras instalar cualquier versión con P-026. Se comprobó igual con `3c10547`: no es efecto de esta corrección. Su tarjeta resuelve de forma efectiva, pero puede tardar en publicarse (ver P-026).
  - **Pendientes de Javier tras instalar**, desde los originales:
    - asociar 493929 y 493927 en Revisión (493927 pide una segunda confirmación);
    - corregir en B1 el cliente de ambas (necesario para una sola entrega; el RUT es recomendable);
    - corregir en B1 la fecha de 493927;
    - revisar el monto del adicional (P-034);
    - resolver la tarjeta de `493836.jpeg` con «es la guía 493836».
  - **Distribución.** No incluida en ningún paquete. El paquete `P028-20261217-9522512F` queda intacto.
- **Diario de recuperación abierto en Cloud (captura anterior).** Es el mismo `9145` (`.atlas_custodia/diarios/pc-b7804417-…/9145.json`) del 02/12, guía 488781. Está permanente en `diarios_en_revision` (`CONTENIDO_NO_CUSTODIADO`), el PULL lo omite y el último PULL terminó con código 0. **No es nuevo y no tiene efecto.** Se registra como P-033.
- **Estado de P-028: no se cierra.** Por decisión de Javier, sigue abierto mientras haya categorías de Revisión cuya integridad no esté garantizada. Ver el P0 de P-031 (`CHOFER_DESCONOCIDO` con catálogo vacío) y la clase E restante. También falta instalar la equivalencia de transportes (certificada en `3c10547` / `16b3bf0`).

### P-029 · Fecha de emisión anómala en la guía 473425

- **Alta:** 17/12/2026, a pedido de Javier, como pendiente independiente detectado durante el diagnóstico de P-028.
- **Hecho comprobado (sólo lectura).** En `analisis_completo_guias.csv`, la fila `473425.jpeg` (transporte `0000157329`, ARMACERO MATCO SA) tiene `fecha = 07-09-2020`, cuando las guías de su serie son de septiembre de 2026. La fila también tiene el transporte con un formato atípico (`0000157329`) y el DESPACHAR A vacío, y publica 24,7765 km, el kilometraje erróneo de SANTA ISABEL 585 geocodificada en Providencia (ver P-028).
- **Sin diagnosticar:**
  - si el año viene del OCR o de una corrección;
  - si el informe publica esa fecha;
  - por qué no hay una tarjeta `FECHA_SOSPECHOSA`.
- **Prioridad propuesta:** P2.

### P-030 · Nombre de los archivos del informe MBT

- **Alta:** 17/12/2026, a pedido de Javier, **sólo como registro: sin desarrollar.** Javier lo pidió como «P-029». Ese identificador ya era de la guía 473425 y los identificadores del Diario son permanentes, así que se registra como P-030.
- **Pedido.** El PDF y el Excel del informe deben llamarse `Informe_MBT_<fecha del informe>.pdf` y `.xlsx`. Por ejemplo, `Informe_MBT_2026-12-16.pdf` y `Informe_MBT_2026-12-16.xlsx`.
- **Condiciones:**
  - la fecha es la del informe, no la de exportación ni un valor fijo;
  - «MBT» sale del nombre de la empresa activa (multiempresa, P-008), nunca escrito en el código;
  - el contenido y el diseño actuales no cambian.
- **Sin diagnosticar:**
  - qué nombre usa hoy la exportación de Desktop;
  - qué fecha toma un informe de varios días (rango o vista «Todo»);
  - qué nombre corto de empresa es apto para un archivo.
- **Prioridad propuesta:** P2.

### P-031 · Fallos de pruebas preexistentes en Motor (53) y Desktop (9)

- **Alta:** 17/12/2026, a pedido de Javier, al cerrar P-026 y P-028: «No las des por aceptadas únicamente porque sean anteriores».
- **Relación con P-017.** P-017 clasificó la línea base del 16/12. P-031 es la clasificación comprobada, prueba por prueba, del conjunto que falla igual antes y después de P-026/P-028. Se lleva aparte para no mezclarla con la certificación de esas entregas.
- **Hechos comprobados:**
  - **Motor:** fallan las mismas 53 pruebas en `1aa1401` (anterior a P-026) y en la rama P-026 + P-028.
  - Una 54.ª, `test_b1_universal_r7`, venía de P-026 fase 1 y se corrigió.
  - **Desktop:** fallan las mismas 9 pruebas en `95d47b7` y en la rama P-028. Las «19» informadas antes incluían 10 que fallaban sólo porque al worktree le faltaba `node_modules`.
- **Clasificación.** Detalle en [fallos_preexistentes.md](p028_revision_accionable_20261217/fallos_preexistentes.md).
  - **Motor:**
    - A, entorno: 5;
    - B, fixture o arnés obsoleto: 18;
    - C, cambio deliberado no reflejado en la prueba: 4. `DESTINO_SIN_CONFIRMAR` sin DESPACHAR A desaparece desde `a5f0d21`, por bisección;
    - D, defectos ya registrados (P-020, P-021, P-022): 4;
    - **E, posible defecto funcional en Revisión o B1: 10**. Entre ellos, `CHOFER_DESCONOCIDO` no se publica con catálogo vacío (ver «Reclasificación P0»); una `DESTINO_NO_RESUELTO` hermana no se retira sola; y una tarjeta cerrada vuelve a publicarse tras la reconciliación;
    - F, consultas B1 sin resultados: 9. En `consultas_atlas_p0_caso_b` está comprobado que el fixture fija «hoy» en el 21/09/2026; las demás están sin comprobar;
    - G, custodia en modo rotativo: 3. Producción no usa ese modo, pero estos fallos impiden activarlo.
  - **Desktop:** las 9 son de arnés o de ruta.
    - Con el arnés corregido en una copia, pasan las de orden de exportación MBT (6/6) y la del contador «en curso».
    - Los 3 CLI existen en `Proyecto-Atlas`.
- **Efecto sobre la certificación.**
  - P-026/P-028 no agregan ni quitan fallos.
  - La garantía de P-028 «ninguna tarjeta desaparece ni se cierra en falso» **no cubre** los caminos de la clase E.
- **Reclasificación P0 (17/12, pedido de Javier).** Criterio: pérdida silenciosa de tarjetas, omisión de incidencias o cierres incorrectos. Detalle prueba por prueba en [fallos_preexistentes.md](p028_revision_accionable_20261217/fallos_preexistentes.md).
  - **P0, latente: `CHOFER_DESCONOCIDO` con catálogo de choferes vacío.**
    - **Causa:** `280d325` (24/09, «Fix P0 (Codex): destino no confirmado…») agregó `if choferes and …` en `detectar_decisiones_documento`. Con el catálogo vacío no se publica la tarjeta y la fila queda con `CHOFER_SIN_CORROBORAR` sin salida.
    - **La restauración del 23/09 (`d040bea`) no es la causa.** En ese commit la tarjeta sí se publica, y la prueba fallaba por otro motivo (`KeyError: fecha_ingesta` en el informe).
    - **Sin efecto en MBT hoy:** 34 choferes en el catálogo de G: y 0 filas `CHOFER_SIN_CORROBORAR` en el dataset vigente.
    - **Afecta a toda empresa nueva** (P-008): corregir antes de otra alta.
    - **Arreglo propuesto, sin desarrollar:** con el catálogo vacío pero legible, publicar la tarjeta; con el catálogo ilegible, registrar el motivo.
  - **P1:**
    - una tarjeta cerrada que reaparece tras la reconciliación (pregunta repetida, no pérdida);
    - hermanas `DESTINO_NO_RESUELTO` no retiradas (tarjeta de más);
    - dirección registrada que queda vacía en el dataset mientras no hay ruta. La tarjeta sigue abierta y el catálogo la conserva. **Decisión pendiente de Javier:** si la dirección debe verse aunque no haya ruta;
    - 4 pruebas sin investigar.
  - **P2:** la clase F, relojes de fixture envejecidos.
- **Prioridad:** P0 sólo para el defecto de chofer desconocido; el resto, P1.

### P-032 · Colada leída como transporte en la guía 480715

- **Alta:** 17/12/2026, a pedido de Javier, separado de la corrección de transportes de P-028.
- **Hecho comprobado (sólo lectura, copia del dataset).** La fila 480715 tiene el transporte `2617521105`. Es un número válido de 10 dígitos, por eso la nueva regla no lo marca, pero corresponde al número de colada de la guía, no al transporte.
- **Sin diagnosticar:** qué campo del OCR lo tomó, cuál es el transporte real y si hay otras guías con el mismo error.
- **Prioridad:** P2.

### P-033 · Diario de custodia `9145` permanente (02/12, guía 488781)

- **Alta:** 17/12/2026, a pedido de Javier, separado de P-028.
- **Diagnóstico confirmado (sólo lectura).** `.atlas_custodia/diarios/pc-b7804417-…/9145.json`, del 02/12 (guía 488781), sigue en `diarios_en_revision` con `CONTENIDO_NO_CUSTODIADO`. El PULL lo omite y termina con código 0. Es el mismo diario de las capturas del 16/12 y del 17/12. No bloquea ni altera datos.
- **Pendiente:** decidir con Javier si se retira y cómo, sin tocar la custodia hasta entonces. La instalación del paquete P-028 exige que siga siendo el único diario abierto.
- **Prioridad:** P3.

### P-034 · Importes mal interpretados en observaciones de choferes

- **Alta:** 18/12/2026, a pedido de Javier: «Registra como pendiente independiente la interpretación incorrecta de importes en observaciones de choferes… No desarrolles esa corrección ahora».
- **Caso real.** Viaje 0000377119 (493927/493928/493929, ANDRES TORRES, 17/12/2026). Los tres envíos Mobile traen la observación «ADICIONAL DE 30.OOO POR CARGA EN VERSALLES», escrita por el chofer con la letra O en lugar de ceros. Atlas registra un adicional **CONFIRMADO de $30**, con origen Mobile. Lo que el chofer quiso declarar es, presumiblemente, $30.000; Javier debe confirmarlo con el chofer o con el original.
- **Causa (diagnóstico en sólo lectura, `atlas_core/consulta_adicionales.clasificar_observacion`).**
  - El patrón `ADICIONAL (DE|POR|ES DE) <monto>` acepta como monto `\d{1,3}(\.\d{3})+` o `\d+`.
  - Como «30.OOO» no son dígitos, el primero no aplica y el segundo toma sólo «30».
  - El resto de la nota («.OOO POR CARGA EN VERSALLES») no tiene cifras, así que se cumple la condición para **confirmar sin revisión humana**.
  - El error no es sólo de lectura: un importe ambiguo pasa a «confirmado» en lugar de quedar PENDIENTE.
- **Alcance.** Afecta a toda observación de chofer con letras parecidas a dígitos (O/0, l/1, S/5) o con un separador mal escrito pegado al importe. Se ve en la consulta de adicionales, en las aprobaciones y en todo lo que use `clasificar_observacion`. El MBT no muestra adicionales.
- **No se tocó.** La corrección de 377119 (`3a0433d`) no cambia la clasificación: es $30 antes y después. Ningún dato se modificó.
- **Pendiente.** Diseñar la regla (al menos, que un importe seguido de letras parecidas a dígitos no se confirme solo y quede PENDIENTE con el texto original) y validarla con Javier antes de desarrollarla.

### P-035 · La apertura directa de `Atlas Viajes.exe` elude las protecciones del lanzador

- **Alta:** 18/12/2026, a pedido de Javier: «Registra también como pendiente de seguridad la posibilidad de eludir las protecciones al ejecutar directamente Atlas Viajes.exe. No amplíes el alcance de esta distribución para resolverlo sin una evaluación previa».
- **Qué pasa.** Las protecciones de arranque viven en el lanzador (`scripts/iniciar_atlas.ps1` → `actualizar_atlas.py`), que sólo recorre el acceso directo oficial «Atlas Viajes»:
  - actualización, recuperación y bloqueo ante un diario pendiente;
  - guardia de kits sin cerrar;
  - sello del par instalado y rechazo de descriptores anteriores.

  Abrir `%LOCALAPPDATA%\Programs\Atlas Viajes\Atlas Viajes.exe` directamente (explorador, otro acceso directo, la barra de tareas o una tarea) abre Desktop sin ninguna de esas comprobaciones, aunque el lanzador la hubiera bloqueado.
- **Evidencia.** El 18/12 en CASA, con el defecto del lanzador de `P0-20261218-D0DEC55`, Desktop se abrió ejecutando el `.exe` directamente como salida provisional. Esa misma vía es la que elude las protecciones.
- **No se tocó.** La distribución que corrige el lanzador no cambia Desktop ni el acceso directo.
- **Pendiente.** Evaluar antes de desarrollar. Opciones posibles:
  - que Desktop exija, al iniciar, un resultado reciente y válido del lanzador (Desktop es la parte reservada: requiere autorización);
  - que el propio Desktop invoque la comprobación;
  - aceptar el riesgo de forma documentada.

  Medir el efecto sobre la recuperación manual, que hoy usa justamente esa vía.

### P-036 · Guías ingresadas que no aparecen en ninguna pantalla (494023)

- **Alta:** 18/12/2026, P0 por decisión de Javier. Detectado durante la validación operativa de `P0-20261219-AD3D28A` en CASA: de dos fotos de Andrés Torres del 18/12 ingresadas desde Desktop, 494024 se reconoció y 494023 no. Javier: «una guía procesada y almacenada que no aparece en ninguna pantalla representa un riesgo operativo y económico para MBT».
- **Diagnóstico (solo lectura).**
  - Desktop recibió y procesó las dos imágenes en el lote `20261218_144731_9a55c581`. 494023 está en el dataset con folio y en `REQUIERE_REVISION`. No hay error de deduplicación, persistencia ni sincronización: el dataset es idéntico en `C:\AtlasTrabajo` y en G:.
  - El OCR leyó el transporte como `000037729`: 9 dígitos, perdió el último. En el papel dice `0000377298`.
  - La regla P-028 lo descartó, y está bien: nunca se completa una lectura. La fila quedó «No encontrado» y el valor leído quedó solo en las métricas.
  - Sin transporte, la guía cae en `documentos_sin_transporte.csv`, y esa lista no la muestra ninguna pantalla:
    - Desktop eliminó la pestaña «Sin número de transporte» en `92f3204` (21/08). La justificación fue que la cubrían Revisión e Incidencias, pero eso nunca se cumplió para este motivo.
    - No existía tarjeta para `TRANSPORTE_AUSENTE`.
    - `TRANSPORTE_INVALIDO` sólo miraba el valor guardado.
    - Incidencias sólo cubre el transporte no impreso.
    - El mensaje de ingreso remitía a la pestaña inexistente.
  - 494024 llegó con un OCR igual de pobre, pero con 10 dígitos (`0000379298`, probablemente `0000377298` en el papel): formó un viaje. Javier corrigió por B1 su cliente, RUT y obra; el transporte sigue en `0000379298` (lo decide Javier, la tarjeta `LECTURA_INCONSISTENTE` lo señala).
  - Hay 4 guías históricas en la misma situación: 472126, 482187 (folio leído 82187), 482813 y 492111.
  - **Relación con 377119:** sólo de código. El descarte de lecturas incompletas entró en el mismo paquete P-028 (`3c10547`); los datos son independientes.
- **Corrección general (desarrollada, sin instalar).** Motor `fix/p0-guias-invisibles-20261218`, módulos `atlas_core/visibilidad_documentos.py` y `atlas_core/sugerencias_transporte.py`:
  - Toda guía vigente sin transporte canónico tiene una tarjeta `TRANSPORTE_INVALIDO`, sin corte de fecha, en cualquiera de estos casos:
    - ausente;
    - incompleto;
    - con la lectura descartada;
    - no impreso.
  - La tarjeta muestra la lectura OCR original y el texto OCR junto a las etiquetas, y avisa si la guía es de un período anterior.
  - Sugiere viajes candidatos explicados, sin asociarlos nunca.
  - `LECTURA_INCONSISTENTE` avisa cuando dos guías correlativas del mismo tracto tienen transportes que difieren en un dígito o fechas contradictorias. Se cierra corrigiendo con B1 o con «es correcto» (`DOCUMENTO_CONFIRMAR_LECTURA`, en el ledger).
  - Una red de seguridad sin alcance cierra cada ingreso.
  - El invariante `documentos_sin_representacion` es comprobable.
  - El ingreso desde Desktop da un resultado por imagen: correcto, revisión, duplicado o error. Una imagen ilegible ya no invalida el lote.
- **Certificación (18/12).** `P0-20261220-A106831` (Motor `a106831` + Desktop `2b72f68`/ASAR E9F14749, kit `b747a79`), detalle en `docs/p0-invisibles-20261220/README.md`:
  - En copias aisladas, con los mismos programas que Desktop, las 5 guías invisibles reales reciben tarjeta y quedan 0 sin representación. 494023 se corrige desde su tarjeta, se reingresa como DUPLICADO y entra por OCR real como REVISION. 377119 queda idéntico.
  - `validar.ps1` 75/75 en CASA y en OFICINA, con el acceso directo oficial.
  - Regresión: 1 fallo nuevo intermitente, ajeno al cambio (§3 del README).
- **Pendiente.** Instalación en CASA (autorizada), PULL con FIN 0 y verificación de Javier en Desktop. Las guías históricas no se incorporan a informes ni períodos sin la corrección confirmada por una persona.
- **Deuda de pruebas detectada.** `test_alta_empresa_proceso` no comprueba el código de salida del proceso hijo del alta. El arnés P-023 adopta punteros de sesión vencidos si se reutiliza su PID (código 70 en hijos de la suite Desktop).
- **Instalación (18/12).** `P0-20261220-A106831` se instaló en CASA a las 16:53. El PULL de las 16:54 terminó con FIN 0, con 15 tarjetas y 0 guías sin representación en los datos reales. Falta la verificación de Javier.
- **Diagnóstico del aumento de tarjetas (18/12, solo lectura).** Revisión pasó de 15 a 21 tarjetas. No hubo duplicados ni reaparecieron tarjetas resueltas: eran problemas que antes no se veían, y cada discrepancia entre dos guías se publicaba como dos decisiones.
- **Fase 2 (18/12, autorizada por Javier).**
  - **Origen.** En la discrepancia de fecha 482263/482264, la fecha errónea era la de 482264, pero «Corregir fecha de emisión» dirigía B1 a 482263. Javier pidió una solución general (requisitos 1 a 10), sin parches por tarjeta ni sistemas paralelos.
  - **Corrección.** Motor `8d378d7` (`fix/p036-fase2-20261218`) y Desktop `c104a0e`. Detalle en `docs/p036-fase2-20261221/README.md`.
    - **Discrepancias.** Una tarjeta por discrepancia, con todas sus guías. Cada guía tiene su original, «Es correcta», «Corregir …» y «Corregir N° de guía». Un dato escrito sin nombrar la guía recibe la pregunta «¿cuál?». Corregir cualquiera de las guías cierra la tarjeta común, y «ambas son correctas» confirma todas en el ledger.
    - **Exclusión de la operación.** Explícita, con motivo, auditada en el ledger y en el registro de investigación (`EXCLUIDA_DE_OPERACION`). Se revierte con «reincorpora la guía N» y no borra nada.
    - **Otras correcciones.** El folio es corregible desde la tarjeta (82187→482187). La espera de información externa para un transporte no impreso registra la incidencia `TRANSPORTE_AUSENTE_DOCUMENTAL` y no acepta lecturas OCR parciales.
    - **Sugerencias.** Tienen un nivel y el detalle a favor / en contra, incluida la contradicción con la lectura OCR.
    - **Navegación y contadores.** La navegación distingue casos de decisiones, y los contadores muestran casos y decisiones.
    - **B1 en la tarjeta (P-037).** Muestra el tiempo, no admite un segundo envío y deja el resultado visible en Revisión.
    - **Varios datos.** Varios datos de una guía en una instrucción dan una vista previa y una confirmación, mediante el lote de la ficha.
  - **Certificación.** Sobre copias aisladas del estado real, de las 16:51 y de las 18:34, con los programas de Desktop y el usuario `CERTIFICACION_COPIA`:
    - casos 482263/482264, 475723/475724, 82187, 484649, 472126 y 480728;
    - 0 guías sin representación;
    - 377119 idéntico.

    La certificación encontró dos defectos, corregidos en `8d378d7`: un dato sin guía se aplicaba a la titular, y el «;» desviaba la espera con motivo. La validación visual encontró el encabezado anclado en la titular, corregido en `c104a0e`.
  - **Distribución (18/12, sin instalar).**
    - Kit `kit/p036-fase2-20261221` @ `a0d5505`. `validar.ps1` con el Desktop real cerrado: **CASA 76/76 y OFICINA 76/76**. La instalación real quedó intacta.
    - Manifiesto `docs/p036-fase2-20261221/manifiesto.json`, sha256 `8406394a…`, registrado en `CERTIFICADOS`. `validar_candidato`: VALIDADA (paquete sellado `1accd880…`).
    - Drive `Atlas_plataforma/distribucion/desktop/2026-12-21/`: `desktop-c104a0e-a57709f4.zip`, `manifiesto.json`, `kit-p036-fase2-20261221-a0d5505.zip`, `motor-a106831-8d378d7.bundle` y `SHA256SUMS.txt`, verificados por descarga. Manifiesto en Drive: id `1tfwrvOJA70J5h1efJfPA7_or_poL3Z6t`; `validar_candidato` lo da por VERIFICADO.
    - El ensayo del Cloud con el descriptor anterior se dividió en dos: sin aprobación local y con aprobación local. El certificado A106831 no está en la historia de `8d378d7`. Detalle en el LEEME del kit.
  - **Pendiente.** Instalación en CASA y validación operativa de Javier en Desktop. **P-036 no se cierra hasta entonces.**
  - **PUNTO EXACTO PARA RETOMAR (lunes 21/12/2026).** Nada está instalado. CASA sigue en `P0-20261220-A106831` (Motor `a106831` + ASAR `E9F14749`).
    1. Javier autoriza la ventana con Desktop cerrado, y el último PULL termina con FIN 0.
    2. Comprobar la base: Motor `a106831`, `app.asar` `E9F14749` y `actualizacion_p0_invisibles_20261220.json` en INSTALADA. Si no coincide, no seguir.
    3. Bajar de Drive `2026-12-21/` el ZIP nuevo, el manifiesto y el kit, y de `2026-12-20/` el ZIP de recuperación. Cotejar con `SHA256SUMS.txt`. El kit debe estar en el commit `a0d5505`.
    4. Desde `scripts/migracion_p0/p036_fase2_20261221`, correr `.\actualizar.ps1 @p`, que es la simulación, y luego `.\actualizar.ps1 @p -Aplicar -Confirmo ACTUALIZAR-P036-FASE2`. Los parámetros están en el LEEME del kit.
    5. Desktop se abre por el acceso directo oficial. Esperar un PULL con FIN 0, que reformatea las tarjetas (en la copia, 22 → 21 decisiones).
    6. Javier valida en Revisión los requisitos 1 a 10 y P-037. Las decisiones sobre las tarjetas son suyas: 475723/475724, las históricas y 480728/484649.
    7. Si algo falla, el kit vuelve solo a la base. La reversión manual es `-Operacion Revertir -Aplicar -Confirmo RECUPERAR-P036-FASE2`.

### P-037 · B1 no informa que está procesando ni confirma con claridad el resultado

- **Alta:** 18/12/2026, a pedido de Javier, por el uso real del 18/12: B1 «no informa cuando está procesando una instrucción ni confirma claramente su resultado».
- **Observación inicial (sin diagnóstico).**
  - La zona «Corregir con B1» de las tarjetas ya muestra «B1 está procesando…» mientras espera.
  - Falta identificar con Javier en qué lugar ocurrió: el panel de conversación, la ficha o la tarjeta.
  - Falta medir cuánto tarda una confirmación, que espera el turno de escritor, la aplicación, el informe y la custodia.
  - Falta ver qué mensaje final recibe cuando la acción termina, falla o queda en vista previa.
- **Pendiente.** Reproducirlo con Javier y definir un estado visible y uniforme en los tres lugares: enviado, procesando con tiempo transcurrido, aplicado (qué cambió), rechazado (por qué) y vista previa pendiente.
- **Corrección en las tarjetas de Revisión (P-036 fase 2, requisito 9, 18/12).** Desktop `c104a0e`:
  - mientras B1 trabaja, la tarjeta dice «B1 está aplicando el cambio y actualizando Revisión… N s (no vuelvas a enviar)» o «…preparando la vista previa…»;
  - un segundo clic o Enter no reenvía;
  - al terminar una confirmación o un error, el resultado («✓ B1 aplicó el cambio (hora)» o «✗ B1 no aplicó el cambio») queda en un aviso arriba de Revisión, aunque la tarjeta se cierre al refrescar.
- **Pendiente.** El panel de conversación de B1 y la ficha no cambian en esta distribución. La corrección se instala con `P0-20261221-8D378D7` (ver «Punto exacto para retomar» en P-036). Después falta la validación operativa de Javier.

## Validaciones positivas registradas

| ID | Fecha | Hecho | Fuente | Alcance comprobado | Pendiente de confirmar |
|---|---|---|---|---|---|
| V-001 | 16/12/2026 | Alta exitosa y sencilla de una cuenta Mobile para un chofer desde Desktop (ficha del chofer › Cuenta Mobile), sin intervención técnica | Reporte de Javier | Coincide con la corrección C-1: el Worker de producción responde en las rutas administrativas (`/api/admin/sesion` → 401 `SESION_INVALIDA` sin credenciales, en lugar de 404 o 503 `IDENTIDAD_ADMIN_NO_CONFIGURADA`), y Desktop `95d47b7` incluye la gestión de cuentas (`src/cuentas_mobile_desktop`) | El primer inicio de sesión del chofer en Mobile y su primer envío |
| V-002 | 16/12/2026 | Transición OFICINA → CASA sin intervención técnica: tras la jornada en OFICINA, CASA alineó sola los datos y Javier abrió Desktop y trabajó con normalidad | Verificación en sólo lectura de Claude Code en CASA (15:00–15:15), a pedido de Javier | Motor `2dfb400` y Desktop `95d47b7` (ASAR `A9A0342E`) instalados. Escritor `pc-b7804417` (época 12750), sin prioridad de otro equipo. Custodia v4122, 1.824 archivos y 0 distintos en `C:\AtlasTrabajo\Atlas` y en G:; único diario abierto el 9145 (permanente, `8874c525…`). Todos los ciclos PULL del día con código 0 (hasta las 06:58 y desde las 14:50; 15:10 y 15:12 con Desktop abierto, sin ceder). El trabajo de OFICINA está en el dataset y en el informe vigente de G:: ingreso manual de 493775 y 493776 (07:26) y 493827 (08:58), y envíos Mobile `030f10f2`, `4085d64b` y `29179d42`. El envío `900cd604` (14:51, foto de 493827) se asoció solo a 0000376880. Sesión MBT `admin.mbt` (administrador de empresa) a las 15:09:55 y carga automática de Desktop a las 15:10. Tareas programadas con resultado 0 | **Anomalía P-025:** el informe vigente falta en la raíz de trabajo de CASA, y B1 queda degradado hasta la primera regeneración local. La lectura de guías Mobile al abrir tardó unos 13 s (3 s el 15/12); no se investigó |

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
| 16/12/2026 | P-023 desarrollado y publicado (arnés de pruebas aislado, línea base reproducible); P-017 actualizado con esa línea base; P-025 (sincronización incompleta de `reportes/vigentes`) y V-002 (transición OFICINA → CASA) agregados con el diagnóstico de CASA | Claude Code (CASA), a pedido de Javier |
| 16/12/2026 | P-026 agregado: fallo de ingreso Desktop de la guía 493836 por la guardia de fecha de emisión del OCR manual, diagnosticado en sólo lectura (foto conservada, fila ERROR sin tarjeta, sin vía B1, sin relación con el diario 9145) | Claude Code (CASA), a pedido de Javier |
| 16/12/2026 | P-026 elevado a P0 por decisión de Javier y mantenido abierto. Se agregan los impedimentos para recuperar la fila ERROR con la foto almacenada (réplica aislada), la recuperación efectiva por el envío Mobile `5008894b` (viaje 0000376565 confirmado, custodia v4220 con 0 distintos) y la fila ERROR residual | Claude Code (CASA), a pedido de Javier |
| 16/12/2026 | Cierre del día en P-026: Javier confirma que envió la captura desde `chofer-prueba-javier`; la fila ERROR queda intacta por su decisión; se agregan la diferencia de resolución (720 × 1280 frente a 2160 × 3840) y la verificación pendiente de una posible degradación en la recepción de Desktop; respaldo de los scripts de la réplica. P-026 sigue abierto en P0 | Claude Code (CASA), a pedido de Javier |
| 17/12/2026 | P-027 agregado: renombrar la cuenta Mobile `chofer-prueba-javier` a «Javier Admin» / `javier-admin`, conservando `usuario_id`, `chofer_id`, contraseña e historial. Incluye el diagnóstico de sólo lectura (esquema D1, sin ruta administrativa para renombrar, 5 envíos asociados al chofer real) y el procedimiento para el 18/12. No se ejecutó | Claude Code (CASA), a pedido de Javier |
| 17/12/2026 | P-027 ejecutado en D1 a pedido de Javier (adelantado al 17/12): `javier-cloud-prueba` → `javier-admin` y «Javier prueba Cloud» → «Javier Admin»; 1 fila; identidad, contraseña, sesiones, 10 envíos Cloud y 5 envíos CASA/G: intactos; PULL con código 0. Se registran los 4 scripts manuales que dependen del nombre antiguo. Queda abierto hasta la validación operativa | Claude Code (CASA), a pedido de Javier |
| 17/12/2026 | P-027: inicio de sesión con `javier-admin` validado por Javier (2 sesiones nuevas en D1, la cuenta y los 10 envíos intactos). Sigue abierto, pendiente sólo del próximo envío real. Wrangler cerrado y reserva liberada | Claude Code (CASA), a pedido de Javier |
| 17/12/2026 | P-028 agregado (tarjetas de Revisión sin acción útil: diagnóstico de las 14 decisiones de ruta, 6 defectos generales y los 10 requisitos de Javier; desarrollo autorizado junto con P-026, en P0). P-029 agregado (fecha 2020 en la guía 473425). P-026 en curso: fase 1 publicada en `b2e90ac` | Claude Code (CASA), a pedido de Javier |
| 17/12/2026 | P-026 fase 2 y P-028 desarrollados y certificados en aislamiento. Motor en la rama `feat/p026-ocr-revision-recuperable-20261217` (`5f88487`), Desktop `da177e7`. Sin instalar ni activar. P-030 agregado (nombre de los archivos del informe; Javier lo pidió como «P-029», ya ocupado). P-031 agregado (53 + 9 fallos de pruebas preexistentes, clasificados) | Claude Code (CASA), a pedido de Javier |
| 17/12/2026 | Distribución P-026 + P-028 publicada sin instalar: versión `P028-20261217-9522512F` en Drive `2026-12-17` y en GitHub, verificada por descarga independiente ([p028_distribucion_20261217.md](p028_distribucion_20261217.md)). P-028 sigue abierto por decisión de Javier: regla de otros campos aceptada, 493929 y transportes 6/10 en desarrollo aparte, diario `9145` sin novedad. P-031 reclasificado: un P0 latente (`CHOFER_DESCONOCIDO` con catálogo vacío, `280d325`). P-030 sigue sin iniciar | Claude Code (CASA), a pedido de Javier |
| 17/12/2026 | P-028, transportes (493929): corrección certificada en aislamiento y publicada en GitHub (Motor `3c10547`, Desktop `16b3bf0`), sin instalar. Equivalencia sólo humana, integridad central en 7 caminos (contradicción bloquea; falta de chofer o fecha exige confirmación humana), tarjeta TRANSPORTE_INVALIDO para 480728, búsqueda de transportes heredados y presentación sin ceros. Regresión igual a la base salvo una prueba intermitente preexistente (P-031). P-032 (colada 480715) y P-033 (diario `9145`) agregados. 493927 queda para Javier con el original. P-028 sigue abierto | Claude Code (CASA), a pedido de Javier |
| 18/12/2026 | P-026 y P-028 siguen abiertos. Integración preliminar de F1 y actualizador con Motor hasta 3c10547 y Desktop 16b3bf0. Desarrollo parcial y respaldo en GitHub en 149fa37 y 8846067, sin distribución certificada, sin instalación en CASA ni OFICINA y sin validación operativa. [Evidencias, retornos y bloqueos](respaldo_unificada_20261218/README.md) de 565 pruebas previas y 51 controles sintéticos adicionales. Un descriptor anterior puede provocar retroceso o versiones cruzadas. Pendientes la corrección operacional y certificación exclusiva de Claude Code para 377119, cotejo Cloud, kit unificado y recuperación por sede. | Codex |
| 18/12/2026 | P-028, caso real 377119 (493927/493928/493929): el evento activo del viaje bloqueaba la unión en todos los caminos. Se rectifica el 17/12. Corrección certificada sobre copias del dataset real y publicada en GitHub (Motor `3a0433d`), sin instalar. El adicional «30.OOO» = $30 pasa a P-034. P-028 sigue abierto | Claude Code (CASA), a pedido de Javier |
| 18/12/2026 | P-034 agregado: importes mal interpretados en observaciones de choferes («30.OOO» confirmado como $30), diagnosticado y sin desarrollar. P-026: comportamiento previsto de `493836.jpeg`, resolución efectiva verificada y limitación de publicación de su tarjeta en reconciliaciones focales | Claude Code (CASA), a pedido de Javier |
| 18/12/2026 | Versión unificada `P0-20261218-D0DEC55` (P-026, P-028, 493929, 377119 y actualizador seguro de Codex `e98d630`) instalada en CASA a las 10:34 con kit `c61584f`; simulación previa correcta, respaldo de COORDINACION.md en `D:\Atlas-archivo\CASA\coordinacion-antes-unificada-20261218`. Verificado: Motor `d0dec55`, asar `D6BFAFE0`, puente `36B58BD4`, PULL 10:36 y 10:38 sin errores, 13 tarjetas DESTINO_NO_RESUELTO con bloqueo de ruta y acción propia, 377119 corregible desde Revisión (493927/493929 REQUIERE_REVISION, evento activo en 493928), fichas y consultas operativas sobre copia. **Incidencia P0:** el acceso directo «Atlas Viajes» no abre Desktop (el lanzador leía `$LASTEXITCODE` local con `-Command`); se abrió el ejecutable directamente. Corrección `99809cc` (rama `fix/lanzador-acceso-directo-20261218`) sin instalar. Pendientes: verificación en interfaz con sesión de Javier, instalar la corrección del lanzador, OFICINA y Cloud no autorizados | Claude Code (CASA), a pedido de Javier |
| 18/12/2026 | Distribución `P0-20261219-AD3D28A` (corrección del lanzador sobre `D0DEC55`) instalada en CASA a las 12:54 con kit `8b10c09`, autorizada por Javier. Certificado `a2659f8`, Drive `2026-12-19` verificado por descarga, simulación previa correcta (PULL FIN 0, custodia v4561 con 0 distintos, 9145 exacto, Desktop cerrado). El kit selló el par (`version_instalada.json`) y abrió Desktop por el acceso directo oficial con `explorer.exe`: registro `motor_antes ad3d28a`, `SIN_VERSION_PUBLICADA`, ventana «Atlas — Acceso», asar `D6BFAFE0`. Reapertura independiente por el acceso directo: el mismo resultado. PULL 12:56 FIN 0. Funciones: el código funcional es idéntico a `d0dec55`; la reconciliación sobre una copia de las 13:00 da 18 tarjetas idénticas con `d0dec55` y con `ad3d28a` (13 de destino, 12 con diagnóstico de ruta); 377119 con evento ACTIVO y 493928 ASOCIADO; fichas, B1, consultas e incidencias operativos sobre la copia. Kit 75/75 en CASA y OFICINA. Regla nueva: ningún kit se certifica sin la prueba de arranque por el acceso directo (`docs/DISTRIBUCION.md`). Pendiente de seguridad P-035. **No cerrada** hasta la verificación de Javier en su sesión de Desktop. OFICINA y Cloud sin cambios. |
| 18/12/2026 | Infraestructura. [Cierre del actualizador y auditoría pública](infra_20261218/README.md) de Codex. Corte e98d630 sobre 011d98e, 268 pruebas y cinco subpruebas más cuatro del lanzador con -File. El ensayo inicial omitió -Command. Conservar las correcciones posteriores d77b92f, 2bcbd3c y ad3d28a, ya incorporadas según 12da63c. P-035 abierto. Sin cambios en el estado de CASA, OFICINA, Cloud o validación operativa por este cierre. Pendientes la custodia de anclajes independientes y la revisión de exposición del historial. | Codex |
| 18/12/2026 | P-036 (P0, guías ingresadas invisibles, caso 494023) diagnosticado y con corrección general desarrollada en `fix/p0-guias-invisibles-20261218` (sin instalar). P-037 (B1 sin estado de procesamiento ni confirmación clara) registrado. | Claude Code (CASA), a pedido de Javier |
| 18/12/2026 | P-036: `P0-20261220-A106831` instalada en CASA a las 16:53, pendiente de la verificación de Javier. Diagnóstico solo lectura del aumento de 15 a 21 tarjetas: problemas antes invisibles, sin duplicados. Fase 2 por el defecto 482263/482264 (requisitos 1 a 10 de Javier) desarrollada (Motor `8d378d7`, Desktop `c104a0e`), certificada sobre copias con casos reales como `P0-20261221-8D378D7` y sin instalar. P-037 corregido en las tarjetas de Revisión dentro de esa fase. P-036 no se cierra hasta la validación de Javier | Claude Code (CASA), a pedido de Javier |
| 18/12/2026 | P-036 fase 2 cerrada en distribución, sin instalar. Kit `a0d5505` validado en mundos aislados: CASA 76/76 y OFICINA 76/76. Manifiesto `8406394a…` certificado y `validar_candidato` VALIDADA. Drive `2026-12-21/` completo y verificado. P-036 y P-037 quedan pendientes de instalación y validación operativa. El punto para retomar el lunes está en la sección P-036 | Claude Code (CASA), a pedido de Javier |
