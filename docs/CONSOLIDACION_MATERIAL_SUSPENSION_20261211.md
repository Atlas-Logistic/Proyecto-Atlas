# Consolidación 11/12/2026: materiales + tarjetas + suspensión documental

**Sin instalar.** Kit reversible en la rama `kit/consolidada-material-suspension-20261211`.

## Composición

| Repo | Rama | Contenido |
|---|---|---|
| Motor | `integracion/consolidada-material-suspension-20261211` | `a0b4d93` (Codex: 98aaf4c + 9e55071 tarjetas + dd656c2 suspensión) + `bb32a61` (materiales) + ajuste de una prueba y arnés de materiales |
| Desktop | `integracion/consolidada-material-suspension-20261211` | `e9632bc` (Codex: bc804ce + 1af8dd0 tarjetas + 7af51ab suspensión) + esta documentación |

Paquete Desktop: `desktop-e9632bc-504a0387.zip`, SHA-256 `CCD6CBDFFCFC6A9D4B41DCDC8FDB9486CB9D278E6CBDEA2386CD26C6D045BBD3`.
- `app.asar` `504A0387…1FEB` = candidato de Codex.
- `consulta_python.py` `36B58BD4…` sin cambio.

Respecto del instalado 2A74D1FB sólo cambian tres archivos de `src/`: `atlas_viajes.html`, `b1_ficha_consulta.js` y `decisiones_pendientes_ui.js`. Su contenido es el de `e9632bc` salvo los finales de línea. `package.json` y `app.asar.unpacked` son los instalados.

## Ascendencia comprobada

- **Motor.** 98aaf4c, 5e5bef1, 8453717, a0e5967 y 9e55071 son ancestros.
  - dd656c2 entra como cherry-pick `8f711b5`: `git cherry` lo da por equivalente y el diff de código es vacío.
  - El WIP `07c984e` (atribución de incidencias) **no** está incluido.
- **Desktop.** bc804ce y 1af8dd0 son ancestros; 7af51ab entra como `ff90212`, equivalente.
- **El merge de bb32a61** sobre a0b4d93 es limpio y sólo toca `procesamiento_masivo.py`, `revalidacion_documental.py` y sus pruebas y documentación.

## Ajuste de convivencia

`tests/test_b1_destino_operacional.py::test_ruta_que_contradice_la_comuna_queda_pendiente` buscaba la palabra «pendiente». Desde 9e55071 la respuesta da la causa concreta: «la ruta no se pudo calcular… RENCA… sin km».
- El comportamiento es el esperado: destino guardado y ruta sin km.
- La prueba ahora exige la causa y el «sin km». Las comprobaciones del ledger y de la proyección no cambian.
- Fallaba ya en `a0b4d93`.

## Validación del conjunto final (Motor db281bc+ y Desktop 504A0387 empaquetado)

| Arnés (Electron real por CDP, Worker local, mundo aislado) | Resultado |
|---|---|
| `validar_material_mobile.py`: 493386 y 493406 reales enviadas por Mobile, PULL con RapidOCR real, ficha B1 | **13/13**; control 98aaf4c 11/13 (reproduce 493386) |
| `validar_suspension_tarjetas.py` de Codex (copia temporal con commit y rutas del conjunto final) | **11/11** |
| `validar_lote_cache.py`: lote B1 durante el PULL con envíos Mobile, conflicto bloqueado, caché, Drive = custodia | **25/25** |
| `validar_resolucion_tarjetas.py` modo tarjeta (fixture real 10/12 17:45) sobre 98aaf4c+bb32a61+9e55071 y asar 02A2B1CA | **19/19** (sin suspensión; la convivencia con suspensión la cubre el arnés de Codex) |

**Regresión Motor** (232 archivos: material, focal, OCR, Mobile, revalidación, recuperación, B1, revisión, ficha, decisiones, consultas e incidencias):

| Árbol | Aprobadas | Fallas |
|---|---|---|
| Conjunto final | 3477 | 45 tras el ajuste |
| Control 98aaf4c | 3348 en 226 archivos | 38 + 7 en los archivos de consulta |

Las 45 son preexistentes e idénticas en 98aaf4c. No hay fallas nuevas.

**Desktop focal** (tarjetas, suspensión, ficha B1, decisiones): 149 pruebas, 147 aprobadas, 0 fallas. La suite completa (1589 / 24 iguales a bc804ce) y los 7/7 de Codex se reutilizan.

## Compatibilidad CASA / OFICINA

| | CASA | OFICINA |
|---|---|---|
| Base exacta | Motor `98aaf4c` + asar `2A74D1FB` | Motor `5e5bef1` + asar `2A74D1FB` |
| Destino | Motor `integracion/consolidada-material-suspension-20261211` + asar `504A0387` | igual |
| Recuperación | `98aaf4c` + `2A74D1FB` (`desktop-bc804ce-2a74d1fb.zip`, `3634BF48…`) | `5e5bef1` + `2A74D1FB` (mismo zip) |
| Avance | rápido desde ambas bases | rápido desde ambas bases |

- **Datos:** sin migración ni cambio de formato; protocolo Cloud igual.
- **Instalación conjunta:** Desktop 504A0387 necesita el Motor nuevo, porque muestra `revision_tarjeta` y `ruta_pendiente`, y la suspensión es coordinada. Por eso el kit instala el Motor, lo verifica y recién entonces copia Desktop.
- **Guías reales con material incorrecto** (493386, 484945, 483576, 482506): no se modifican; requieren corrección de material por B1. Ver `P0_MATERIAL_MOBILE_20261211.md`.
