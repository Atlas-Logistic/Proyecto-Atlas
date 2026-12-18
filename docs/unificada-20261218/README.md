# Distribución unificada P0-20261218-D0DEC55 · certificada, sin instalar

Un solo salto para CASA y OFICINA desde la base instalada en ambos equipos: Motor `2dfb400` + ASAR `A9A0342E`. Integra los trabajos cerrados de Codex y de Claude Code:

- F1;
- el lector;
- el actualizador protegido `e98d630`;
- P-023, P-026 fase 2 y P-028 (Revisión accionable, transportes con y sin ceros, integridad);
- el caso 377119 (`01ac407`).

**No reemplaza a ninguna instalación.** `P028-20261217-9522512F` queda retirado sin instalar. **No hay descriptor Cloud publicado** (no está autorizado). Instalar requiere la autorización de Javier por equipo y el [kit](../../scripts/migracion_p0/unificada_20261218/LEEME.md) de la rama `kit/unificada-20261218`.

## Versión

| Campo | Valor |
|---|---|
| Versión | `P0-20261218-D0DEC55` |
| Motor | `d0dec552940de56372c19286faa3b925ea2f1075`, ramas `entrega/unificada-20261218/motor` e `integracion/unificada-20261218` (`e98d630` + merge `01ac407` + Diario `5e02f34`) |
| Desktop | `16b3bf074fe8baa6570927ed272e5ee13f513fcd`, rama `entrega/unificada-20261218/desktop`. 7 archivos de `src/` frente a `95d47b7`; ninguno de instalación |
| ZIP | `desktop-16b3bf0-d6bfafe0.zip`, 8.896.894 bytes, `0673aed4…` |
| ASAR | `d6bfafe0…`, 39.679.358 bytes. `consulta_python.py` `36b58bd4…`, sin cambios |
| Bundle | `motor-2dfb400-d0dec55.bundle`, 468.917 bytes, `25d2a298…` |
| Kit | `kit/unificada-20261218` = `c61584fa2fc757e0ba39e2ac622c026d455f7f9c`; ZIP `03fed00b…` |
| Retorno | El mismo de F1: Motor `2dfb400` + ZIP `e9cb52a7…` (Drive `2026-12-15`), archivos privados `retorno-CASA.zip` y `retorno-OFICINA.zip` de F1 |
| Drive | `Atlas_plataforma/distribucion/desktop/2026-12-18`. El manifiesto se sube al final |

El commit de certificado (este documento, el manifiesto y la entrada de `CERTIFICADOS`) desciende del Motor certificado. Igual que en F1, el equipo instala `d0dec55`.

## Certificación

**Regresión completa del Motor**, con el arnés P-023 en el venv aislado:

- 9.482 aprobadas, 54 fallidas y 1 error de recolección.
- `linea_base.py comparar` frente a `linea_base_2dfb400` da **0 nuevos y 0 cambios de categoría**.
- El único fallo fuera de la certificación `3a0433d` es `test_trazabilidad_ocr::test_traza_no_cambia_campos_finales_extraidos`. Es INTERMITENTE en la línea base de 2dfb400 (P-031) y falla igual en `01ac407`.
- Las suites ya acreditadas por Codex (actualizador, canal, lector, F1 y descriptor: 268 pruebas) quedan incluidas y no se repitieron aparte.

**Caso real 377119** sobre copias del dataset real, ejecutando los mismos programas que Desktop:

- Los caminos Revisión R1, Revisión R2 y B1 dan un solo viaje, el evento conservado, sin pérdidas y pesos MBT correctos.
- Las 6 protecciones siguen rechazando.
- El control de acción ajena es idéntico con `01ac407`.

**Retorno:** el Motor `2dfb400` lee los datos escritos por la versión nueva sin pérdida: 208/208 eventos, el evento 377119 ACTIVO, 824 viajes y 130 aprobaciones. No cambia ninguna versión de esquema.

**Desktop:**

- El ASAR determinista sobre `A9A0342E` reproduce la base byte a byte.
- Humo en Electron 31.7.7, base frente a candidato: carga el módulo de Revisión y muestra la tarjeta de propuesta. `network_policy` admite solo `https://www.google.com/maps/`.
- La suite de `16b3bf0` (9 fallos = base) no se repite: no hay cambios de código.

**Kit:** 50/50 en CASA y 50/50 en OFICINA en mundos sintéticos, con cuatro fallas inyectadas y recuperación a la base.

**Actualizador:**

- `actualizar_atlas.py` sin token devuelve `SIN_VERIFICAR` y código 0.
- El registro de arranque de CASA muestra `SIN_VERSION_PUBLICADA` hasta el 17/12: el lanzador protegido abrirá con lo instalado.

**Validador oficial:** `distribucion.validar_candidato` devuelve VALIDADA contra GitHub real (ramas, kit por fetch, procedimientos por sede). Drive se sustituyó por copias locales con huella exigida. El manifiesto y los paquetes de Drive se verificaron después por descarga independiente.

## Pendiente

- Instalación por equipo, con autorización: CASA primero, OFICINA después.
- Alta de anclajes locales y descriptor Cloud: no autorizados.
- P-026, P-028 y P-031 siguen abiertos en el Diario.
