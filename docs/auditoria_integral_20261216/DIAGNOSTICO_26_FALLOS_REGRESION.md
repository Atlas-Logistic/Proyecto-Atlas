# Diagnóstico: los 26 fallos preexistentes de la regresión dirigida

Fecha: 16/12/2026. Modo: sólo lectura. No se corrigió ninguna prueba ni código.

## Origen de la cifra

El P0 de reprocesamiento con nuevas fotografías (Motor `ac70767`) corrió una regresión dirigida de 85 archivos (369 identificadores de prueba). El resultado fue **26 fallos / 1544 aprobados**, tanto en la rama como en un worktree limpio de `2dfb400`. Sobre la rama se registró en `COORDINACION.md` como «mismos fallos preexistentes».

- La lista exacta de los 26 fallos de `2dfb400` y la selección de archivos se recuperaron del scratchpad de esa sesión. Se copiaron en [`evidencia/regresion_85_base_2dfb400.txt`](evidencia/regresion_85_base_2dfb400.txt) y [`evidencia/seleccion_85_archivos.txt`](evidencia/seleccion_85_archivos.txt).
- Entorno de aquella corrida: `ATLAS_DATA_DIR` y `LOCALAPPDATA` vacíos en el scratchpad y Python 3.12 del sistema.
- Reproducción en esta auditoría:
  - worktree `C:/Atlas/pruebas/auditoria-integral-20261216/motor` en `2dfb400`, con `ATLAS_DATA_DIR` vacío;
  - comparación contra `2aa84d7`, el commit anterior a `2dfb400`;
  - bisección propia para el caso Mobile;
  - sondas de diagnóstico fuera del repositorio, que llaman a las mismas funciones y fixtures sin modificar el código.

## Resumen

| Clase | Cant. | Naturaleza | ¿Defecto del producto? | Prioridad propuesta |
|---|---|---|---|---|
| A. Puerta de identidad en subprocesos de prueba (salida 77) | 6 | Aislamiento incompleto del arnés: los procesos hijo ven el Drive real | No: defecto del arnés | P1 (oculta regresiones reales) |
| B. Rutas de más de 260 caracteres en la copia del lote B1 (`WinError 3`) | 9 | Entorno Windows (`LongPathsEnabled=0`) con el perfil temporal de pytest | No en las rutas actuales; riesgo latente | P2 |
| C. Pruebas desactualizadas por cambios deliberados del contrato | 7 | Expectativas anteriores a la geometría OCR, la ingesta PDF y la tarjeta de ruta pendiente | No | P3 (actualizar) |
| D. Cambios introducidos por `2dfb400` (recalcular ruta desde B1) | 2 | Uno es texto; el otro, cambio de idempotencia frente a una fixture con catálogo de plantas antiguo | Menor (mensaje técnico) | P2 |
| E. Tarjeta de origen Mobile ausente (regresión desde `d0f8bf2`, 05/10/2026) | 1 | Funcional: una contradicción de origen desde Mobile no llega a Revisión | **Sí, probable** | **P0/P1** |
| F. E2E Mobile HTTP real dependiente de la instalación de PaddleOCR por red | 1 | Entorno y tiempo | No | P3 |
| **Total** | **26** | | | |

## Detalle por clase

### A. Puerta de identidad en subprocesos (6)

| Prueba | Síntoma |
|---|---|
| `test_b1_chofer_operacional.py::test_persistencia_tras_reinicio` | `python -c …` sale con 77 (`ENTRADA_NO_CLASIFICADA`: la entrada `-c` no tiene capacidad) |
| `test_b1_cierre_casos_p0.py::test_cli_de_reporte_se_abstiene_durante_publicacion` | `generar_reporte_viajes.py` sale con 77 y `{"error": "SIN_SESION"}` |
| `test_resumen_procesamiento_desktop_csv_amplio.py::test_snapshot_en_proceso_nuevo_como_lo_invoca_desktop` | Salida 77 |
| `test_vehiculo_documental_canonico.py::test_cli_usar_patente_existente_de_punta_a_punta` | `aplicar_decision_pendiente.py` sale con 77 |
| `test_vehiculo_documental_canonico.py::test_cli_seleccionar_otra_patente_y_no_registrar_con_motivo_de_punta_a_punta` | Ídem |
| `test_vehiculo_documental_canonico.py::test_cli_no_registrar_con_motivo_rechazo_de_punta_a_punta` | Ídem |

**Causa (comprobada).**

- `tests/conftest.py` borra `ATLAS_DATA_DIR` en cada prueba. También reemplaza `autodetectar_raiz_drive`, pero **sólo dentro del proceso pytest**.
- Un proceso hijo sin `ATLAS_DATA_DIR` resuelve la raíz con `almacenamiento_portable.resolver_raiz_atlas` → `autodetectar_raiz_drive()`, que encuentra `G:\Mi unidad\Atlas`.
- Al importar `atlas_core`, `identidad.entrar_proceso` lee `catalogos_privados/desktop_usuarios.json`. En el registro real ese archivo tiene `exigir_identidad = True`, activado el **07/12/2026 a las 21:38 UTC** según su auditoría. El hijo no tiene sesión, así que el proceso termina con salida 77 (`identidad.py:745-773`).
- Por eso estas pruebas fallan **sólo en equipos con el Drive de Atlas montado** (CASA y OFICINA) y sólo desde el 07/12.
- En esta auditoría, la misma puerta impidió además correr `pytest` sin `ATLAS_DATA_DIR`: falla en la recolección con `SystemExit 77`.

**Riesgo.** El arnés deja que un proceso hijo de prueba lea el registro de identidad real, y por la misma vía podría leer la raíz real. El diseño de `conftest.py` («ningún test puede escribir accidentalmente en el Drive real») no se cumple para los hijos. Estos subprocesos ejecutan sólo lecturas o escrituras dirigidas a la `--raiz-atlas` temporal; aun así, `entrar_proceso` llega a leer la raíz real.

### B. Ruta de más de 260 caracteres en el lote B1 (9)

`test_b1_materiales_p122.py::test_ocho_descripciones_completas_en_preview_y_confirmacion` (los 3 parámetros), `test_edicion_ficha_b1.py::test_varios_campos_y_guias_preview_confirmacion_y_auditoria`, `::test_folio_general_al_final_del_lote`, `test_ficha_rut_p124.py::test_rut_contradictorio_advertido_pero_corregible_sin_catalogo` (2 parámetros), `::test_cambio_chofer_y_rut_catalogado_accion_oficial` y `test_p0_rut_confirmado_20261204.py::test_rut_confirmado_desde_la_ficha_queda_visible_en_el_viaje`.

**Síntoma común.** `FICHA_EDITAR` termina en `FALLIDA` con «No apliqué ningún cambio: FileNotFoundError: [WinError 3] El sistema no puede encontrar la ruta especificada».

**Causa (comprobada con traza en `test_folio_general_al_final_del_lote`; los otros 8 tienen la misma firma).**

- `edicion_ficha_b1.confirmar_lote` → `CapaAccionesOperacionales._respaldar` → `shutil.copy2` hacia `%LOCALAPPDATA%\Atlas\cache\lotes_b1\<hash>\<marca>\raiz\respaldos\acciones_operacionales\<fecha>_<token>\analisis_completo_guias.csv`.
- Con el perfil temporal de la prueba, esa ruta mide 258–273 caracteres, y `LongPathsEnabled = 0` en el registro de Windows de OFICINA.
- En producción (`C:\Users\corte\AppData\Local\…`) mide ~190, así que no falla.

**Riesgo operativo latente.** Un equipo cuyo perfil de usuario tenga una ruta larga fallaría en **todas** las ediciones de ficha B1. El lote es todo o nada, así que no corrompe datos, pero no aplica nada.

**Evidencia de uso real.** `acciones_operacionales.json` registra 230 `DOCUMENTO_CORREGIR_CAMPO`, el último el 15/12/2026. La edición de ficha funciona en producción.

### C. Pruebas desactualizadas por cambios deliberados (7)

| Prueba | Expectativa antigua | Comportamiento vigente | ¿Falla también en `2aa84d7`? |
|---|---|---|---|
| `test_procesamiento_masivo.py::test_procesar_archivo_no_reemplaza_valores_lineales_correctos` | No leer bloques OCR si los valores lineales son correctos | `procesar_archivo` siempre lee bloques para las validaciones geométricas (obra destino, fecha, material por ítem). El log lo muestra: «Validación geométrica de obra destino omitida: TypeError: 'Mock' object is not iterable». | Sí |
| `::test_procesar_archivo_preserva_chofer_lineal_limpio` | Ídem | Ídem | Sí |
| `::test_procesar_archivo_fecha_global_valida_no_dispara_focal` | Ídem | Ídem | Sí (no contrastada una a una) |
| `::test_procesar_archivo_fecha_no_corrige_si_bloques_no_se_cargaron_por_otro_campo` | Ídem | Ídem | Ídem |
| `::test_procesar_archivo_sin_proveedor_usa_easyocr_directo_como_antes` | Ídem | Ídem | Ídem |
| `::test_descubre_extensiones_permitidas_en_subcarpetas_y_ordena` | Los `.pdf` se ignoran | La ingesta PDF los admite (`paginas_pdf`, `archivo.pdf::pN`) | Sí |
| `test_b1_cierre_casos_p0.py::test_cierre_de_tarjeta_sobrevive_a_reconciliacion` | Tras corregir el folio, no queda ninguna `DESTINO_NO_RESUELTO` | Reaparece con motivo `RUTA_PENDIENTE` y contexto `revision_ruta_destino_confirmado: true`, `falta: UBICACION_RUTEABLE`. Es la tarjeta de ruta pendiente de un destino confirmado (11/12); sin geocodificación de red, la prueba no puede rutear. | Sí |

Nota de rendimiento: en el camino EasyOCR directo, sin proveedor, la lectura de bloques es una lectura OCR adicional. En producción se usa el proveedor (RapidOCR o Paddle), que reutiliza la lectura, así que el impacto es bajo. No se midió.

### D. Introducidos por `2dfb400` (2)

Las dos pruebas **pasan en `2aa84d7`** y fallan en `2dfb400`, el commit «Recalcular rutas pendientes desde B1 con destino humano vigente y control de duplicados».

| Prueba | Observado | Lectura |
|---|---|---|
| `test_b1_destino_operacional.py::test_ruta_que_contradice_la_comuna_queda_pendiente` | El mensaje ya no dice «sin km». Ahora dice: «…la ruta no se pudo calcular: la dirección se ubicó en RENCA y no en Q… Usa Recalcular ruta para volver a intentarlo con este destino». | Cambio de texto deliberado: la prueba quedó desactualizada. El comportamiento (queda pendiente) se conserva. |
| `test_b1_destino_operacional.py::test_doble_confirmacion_y_reorden_no_duplican` | Repetir la misma orden de destino ya aplicada devolvía `SIN_CAMBIOS`. Ahora devuelve `RECHAZADA`, acción `DOCUMENTO_RECALCULAR_RUTA`, código `PRECONDICION_FALLIDA`, mensaje «versión de formato no compatible». | **Cambio de comportamiento, con un mensaje técnico.** Con `2dfb400`, repetir un destino vigente cuya ruta está pendiente se interpreta como «recalcular ruta». El recálculo lee el catálogo de plantas, y el texto exacto proviene de `catalogo_plantas.py:440` (`CatalogoCorruptoError`): la fixture compartida tiene un catálogo de plantas de formato antiguo. En producción el recálculo funcionó una vez (ver abajo). Pendiente: decidir si la repetición debe seguir siendo idempotente y actualizar la fixture. El defecto real es menor: ante un catálogo de plantas ilegible, el operador recibe un mensaje técnico. |

Evidencia operativa del recálculo: `acciones_operacionales.json` registra **un** `DOCUMENTO_RECALCULAR_RUTA` aplicado (guía 493294, 15/12/2026 20:42 UTC, origen B1).

### E. Contradicción de origen desde Mobile sin tarjeta en Revisión (1): defecto probable

`test_m2_origen_mobile_b1_decisiones.py::test_ambiguedad_real_de_origen_desde_mobile_genera_decision_visible` (caso real de referencia 472624).

- **Observado (sonda).** Mobile procesa un envío con `CONTRADICCION_OPERACIONAL_ORIGEN[MOBILE=AZA_COLINA:INCOMPATIBLE]`. El envío queda `REQUIERE_REVISION`, pero `decisiones_pendientes.json` queda **sin ninguna decisión**: falta la `ORIGEN_NO_CONFIRMADO` esperada.
- **Bisección** (`git bisect run`, de `7dda138` buena a `2aa84d7` mala). Primer commit malo: **`d0f8bf2` (05/10/2026) «fix(mobile): reconciliar patentes tras publicar decisiones»**. Tras publicar la tarjeta, `mobile.py` invoca `reconciliar_bandeja_decisiones(raiz_atlas=Path(dataset).parent.parent.parent)` **sin `guias_objetivo`**. Esa pasada elimina la tarjeta de origen recién publicada.
- **Impacto.** Desde el 05/10, una contradicción de planta de origen informada desde Mobile puede no aparecer como caso en «Revisión de Atlas»: el envío queda en revisión sin una tarjeta accionable. Además, cada envío Mobile que publica tarjeta dispara una reconciliación de bandeja sin alcance focal (procesamiento global; ver G4 en el diagnóstico del contador).
- **Sin comprobar.** Que haya casos reales afectados. Hoy la bandeja real tiene 14 tarjetas, todas `DESTINO_NO_RESUELTO`, y no se encontraron `ORIGEN_NO_CONFIRMADO` pendientes. Las 9 aplicadas históricas pueden ser anteriores al 05/10.

### F. E2E Mobile con HTTP real (1)

`test_mobile_guias_v1.py::test_e2e_http_real_con_procesamiento_automatico_y_reintento_sin_duplicar`

- En el perfil aislado, el procesamiento intenta crear el runtime de PaddleOCR con un `pip install` real. Falla y cae a EasyOCR. En los 30 s de espera, el envío sigue `RECIBIDO`.
- Depende de la red, de la instalación local y del tiempo. En la suite completa de esta auditoría, otra prueba lanzó `pip install paddlepaddle==3.3.1` real; se detuvo (ver la suite completa abajo).

## Suite completa sobre `2dfb400`

Ver [`evidencia/suite_completa_2dfb400.md`](evidencia/suite_completa_2dfb400.md).

## Recomendaciones (no ejecutadas)

1. **P1 · Arnés.** Propagar a los procesos hijo de prueba un `ATLAS_DATA_DIR` temporal propio (o un marcador equivalente), para que nunca resuelvan `G:\Mi unidad\Atlas`. Así se cierran los 6 de la clase A sin tocar la puerta de identidad.
2. **P0/P1 · Producto.** Revisar `d0f8bf2`. La reconciliación posterior a publicar en Mobile debe ser focal y no debe perder tarjetas `ORIGEN_NO_CONFIRMADO`. Validar con un caso real de origen contradictorio.
3. **P2 · Producto y pruebas.** Decidir si repetir un destino vigente debe recalcular la ruta o responder `SIN_CAMBIOS`. Actualizar la fixture de plantas y dar un mensaje no técnico cuando el catálogo de plantas sea ilegible.
4. **P2.** Acortar la ruta del lote B1 (por ejemplo, un identificador corto bajo `cache\lotes_b1`) o habilitar rutas largas. Documentar el requisito para equipos nuevos.
5. **P3.** Actualizar las 8 pruebas desactualizadas (clase C y el texto de la clase D) y aislar las pruebas que disparan `pip` real.
