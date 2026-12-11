# Consolidación P0 rutas pendientes — 11/12/2026 (CASA)

Integración sobre lo instalado en CASA (Motor `ce969ed` + asar `504A0387`, Desktop `e9632bc`/`38ea807`).

## Composición

| Pieza | Commit | Contenido |
|---|---|---|
| Motor | `c4a13e3` (Claude) | Reintento automático de rutas en el ciclo PULL (cola técnica vencida + destinos humanos sin ruta) y base territorial INE dentro de los lotes B1 (`TransaccionLote` → raíz real). Ver `docs/P0_RUTAS_PENDIENTES_20261211.md`. |
| Motor | `1ffd69c` (Codex), merge `dcfce59` sin conflictos | Tarjeta de revisión de ruta para destinos confirmados sin ruta (`_revisiones_ruta_destino_confirmado`), separada de la confirmación humana. Ver `docs/P0_RUTAS_DESTINOS_CONFIRMADOS_20261211.md`. |
| Motor | `b7a2fd2` (integración) | Postergación máxima con actividad Mobile, cesión al operador sin consumir el intervalo y republicación de una pasada interrumpida. |
| Desktop | `1f71761` (Codex), merge `08f5c92` | `src/decisiones_pendientes_ui.js`: causa legible de la tarjeta y «Corrija la dirección y comuna en Corregir con B1» (sin botones propios). |
| asar | `C4E48B9B` | El instalado `504A0387` con sólo `src/decisiones_pendientes_ui.js` de `08f5c92`. Mismas 3 780 entradas; `app.asar.unpacked` idéntico (`consulta_python` `36B58BD4`). |

## Ajustes de la integración (`b7a2fd2`)

1. **La actividad Mobile no posterga indefinidamente.**
   - Antes: la pasada sólo corría en ciclos sin envíos nuevos. Con envíos en cada ciclo no corría nunca.
   - Ahora:
     - sigue cediendo a los ciclos tranquilos, pero como máximo 2 h desde la última pasada;
     - pasado ese plazo corre igual, al final del ciclo, después de recibir y procesar los envíos;
     - corre con presupuesto reducido: 8 guías técnicas y 6 humanas, en vez de 25 y 20;
     - el resultado lo indica con `forzada_por_postergacion`.
2. **No perjudica la recepción de guías.**
   - La fase va después de envíos, licencias, patentes, vencimientos, asignaciones, recuperación incremental y campos ausentes.
   - Corre bajo el mismo lease y la misma guardia.
   - Antes de cada escritura comprueba el lease (`comprobar`).
   - Un fallo de la fase nunca corta el PULL.
3. **Un operador Desktop que pide el turno detiene la pasada antes de escribir.**
   - `ReintentoCedido` deja la fase registrada como cedida, igual que las demás fases.
   - No es error.
   - Devuelve la marca de 30 min a su valor previo, así que la pasada se retoma en el ciclo siguiente.
4. **Pasada interrumpida.** Si el dataset difiere del publicado (`estado_operacion.dataset_sha256`), la siguiente pasada reconcilia y publica aunque no queden guías objetivo.
5. **Marca local por empresa.** Está en `_base_local()`: `%LOCALAPPDATA%\Atlas` para MBT y la carpeta local propia para otra empresa. Una empresa no consume ni bloquea el intervalo de otra.

## Validación

- **Pruebas focales.**
  - `test_reintento_rutas_pendientes_p0.py` y `test_rutas_destinos_confirmados_p0.py`: 26 OK, 1 omitida (fixture local de Codex).
  - Coexistencia PULL/escritor/registro de ciclo: 2 fallas, ambas preexistentes en `ce969ed`.
  - Pruebas nuevas:
    - postergación ≤ 2 h con envíos continuos;
    - cesión real en `ejecutar_pull_con_escritor`;
    - pasada cedida que no consume el intervalo;
    - tarjeta de Codex retirada tras el reintento, mientras las abstenciones siguen visibles;
    - republicación.
- **Regresión focal ampliada** (143 archivos: reconciliación, rutas, PULL, lote, destinos, geografía, decisiones): ver `evidencia/regresion_focal.txt` del kit.
- **Desktop.** Pruebas de decisiones, revisión, destinos y rutas: 311 OK, 0 fallas, 3 omitidas.
- **Copia real aislada de CASA** (`convivencia.py` + `validar_real.py`, proveedores reales, sin token Cloud, raíz real verificada intacta por hash):
  - **B1 lote con base INE.** Con la copia de lote real (`TransaccionLote.preparar` + `aislada`), 493359, 493358 y 493368 (CAMINO A MELIPILLA 10800, MAIPU) dan `RUTA_CALCULADA` 34,3572 km. Fuera del lote, sin la base, dan `MULTIPLES_UBICACIONES_DISPERSAS(2)`.
  - **Guías sin ruta efectiva.** 94 → 81 tras la 1.ª pasada → 79 tras la 2.ª. Se recuperaron 15:
    475542, 482583, 483407, 483547, 483668, 484902, 492251, 492252, 492263, 492300, 492420, 492485, 493358, 493359, 493368.
  - **Viajes.**
    - Sin ruta: 79 → 67.
    - `INCOMPLETO_TECNICO`: 103 → 75.
    - `REQUIERE_REVISION`: 6 → 25. Es el efecto buscado por Codex: los destinos humanos sin ruta tienen ahora una tarjeta visible.
  - **Tarjetas de ruta de destino confirmado.**
    - Antes de la pasada: 30.
    - Retiradas: 10. Todas corresponden a guías recuperadas.
    - Quedan 20. Todas corresponden a guías aún sin ruta.
    - Ninguna tarjeta nueva.
    - Las 8 abstenciones (SANTA ISABEL 585 ambiguo; GALVARINO 8501 contradictorio) siguen con tarjeta: no se ocultan ni se elige coordenada.
  - **Preservación.**
    - 0 guías nuevas sin ruta.
    - 11 viajes pasan de sin km a km. Ningún km válido se modificó.
    - Ledger de decisiones humanas idéntico (hash).
- **Aviso.** 484902 (GALVARINO, vía documental) publica 13,18 km, un valor que Javier tenía en duda. Queda con evidencia para su revisión.

## Instalación

Kit `kit/consolidada-rutas-20261211`, `scripts/migracion_p0/consolidada_rutas_20261211`. Sólo CASA; OFICINA no está autorizada.
