# Kit destinos duplicados B1 — 11/12/2026 (sólo CASA, sólo Motor)

Lleva CASA de **Motor `c1a5959`** a **Motor `e05dd60`**. El Desktop no cambia: asar `C4E48B9B`
y `consulta_python.py` `36B58BD4` se verifican antes, durante y después.

**OFICINA no está autorizada.** El kit sólo acepta `-Equipo CASA` y rechaza cualquier otro
equipo por escritor y `machine_guid`.

| Equipo | Base exacta = recuperación | Rama remota de recuperación |
|---|---|---|
| CASA (`pc-b7804417…`) | Motor `c1a5959` + asar `C4E48B9B` | `integracion/consolidada-rutas-20261211` = `c1a5959` |

## Composición

`origin/integracion/destinos-duplicados-20261211` = `e05dd60`, avance rápido desde `c1a5959`:

- `85d7a6f`: resolución de destinos duplicados en B1 con acciones oficiales.
  - Consulta → elección de Javier → propuesta agrupada → «sí» en un lote atómico.
  - `DESTINO_CONSOLIDAR_DUPLICADO` admite `ubicacion_elegida`.
  - `DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL` admite `recalcular_ruta`.
  - `confirmar_coordenada_canonica` conserva el historial.
- `161235f`: diagnóstico `docs/RECUPERACION_AGRUPADA_RUTAS_20261211.md`, solo documentación.
- `e05dd60`: huella de ruta y recorrido único por lote.
  - Una ruta calculada desde el documento con los mismos km, desde la misma planta, que una ruta con punto guardado se atribuye a esa ubicación.
  - Ejemplo: las 53 guías GALVARINO con 13,1788 km corresponden al punto equivocado.
  - Un lote pide cada recorrido una sola vez al proveedor real.

Detalle en `docs/DESTINOS_DUPLICADOS_B1_20261211.md` de la rama destino.

**Instalar no cambia ningún dato.** Las fusiones solo ocurren cuando Javier, desde B1, elige
la ubicación y confirma con «sí».

## Mecanismo

Es el del kit `5716240`, sin el paso de Desktop:
- **Precondiciones en la ventana:**
  - Atlas Viajes cerrado;
  - PULL quieto con progreso y último ciclo con `FIN 0`;
  - sin pendientes de custodia;
  - custodia con 0 distintos y el 9145 exacto, permanente y único abierto.
- **Respaldos:** rama `respaldo/antes-destinos-duplicados-*` y copia de `destinos_maestros.json`
  en `%LOCALAPPDATA%\Atlas\respaldo-destinos-duplicados-*`.
- **Compuerta del Motor nuevo:**
  1. `quien-soy` → `SIN_SESION`.
  2. Marcas de código de la base y de esta entrega.
  3. Custodia con 0 distintos.
  4. Asar y `consulta_python` sin cambios.
  5. Huellas de datos idénticas.
- **Recuperación ante cualquier falla:** `c1a5959`, con el Desktop intacto.

## Comandos

```powershell
git -C C:\Atlas\Proyecto-Atlas fetch origin kit/destinos-duplicados-20261211
git -C C:\Atlas\Proyecto-Atlas worktree add C:\Atlas\pruebas\kit-destinos-duplicados-20261211 FETCH_HEAD
$k='C:\Atlas\pruebas\kit-destinos-duplicados-20261211\scripts\migracion_p0\destinos_duplicados_20261211'
# simular (no cambia nada; consulta la custodia Cloud sólo en lectura)
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA
# instalar
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Aplicar -Confirmo ACTUALIZAR-DESTINOS-DUPLICADOS
# revertir a c1a5959 (simular, aplicar) y reintentar una recuperación fallida
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-DESTINOS-DUPLICADOS
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Recuperar -Aplicar -Confirmo RECUPERAR-DESTINOS-DUPLICADOS
```

La reversión del Motor no deshace fusiones que Javier ya haya confirmado:
- quedan en el catálogo como registros `INACTIVO`, con su nota;
- `c1a5959` ya respeta los consolidados (`_sucesor_consolidado`);
- las rutas recalculadas quedan como decisiones del ledger.

No existe una acción oficial para deshacer una consolidación. El registro retirado conserva
intactos su coordenada, fuente, calidad y observación previa; reactivarlo requiere un cambio
dirigido sobre el catálogo. El catálogo previo a la instalación queda en el respaldo.

## Validación

- **Kit, mundo sintético** (`validar.ps1 -Equipo CASA`): 43/43 OK. Cubre:
  - simulación;
  - asar alterado;
  - pendiente de custodia;
  - confirmación incorrecta;
  - PULL con avance y sin avance;
  - segunda instalación bloqueada;
  - reversión;
  - fallas `despues_motor`, `compuerta_motor`, `antes_de_cerrar` y `fallar_recuperacion` más reintento;
  - Desktop real intacto.

  Evidencia en `evidencia/validar_casa.{json,log}`.
- **Regresión:** 218 archivos (b1/destino/ruta/catálogo/revisión/decisión/obra/ficha/convergencia/pendiente/duplicados).
  - 3294 OK.
  - 29 fallas, idénticas en `c1a5959`.

  Evidencia en `evidencia/regresion_amplia*.txt`.
- **Copia aislada real con OpenRouteService real:**
  - sin token Cloud y con escritor simulado;
  - evidencia en `evidencia/validacion_real_*.json`;
  - script en `evidencia/validar_real2.py`.

  | Caso → ubicación | Consultas ORS | Rutas cambiadas | Ledger | Revisión |
  |---|---|---|---|---|
  | SANTA ISABEL 585 → 1 | 1 | 6 → 5,0564 km (482458 desde 24,7765) | +6, previas intactas | 23 → 18 |
  | GALVARINO 8501 → 1 | 1 | 56 → 9,6654 km (53 desde 13,1788 = punto equivocado) | +56, previas intactas | 18 → 15 |
  | PDTE. RIESCO 5903 → 1 | 0 | 0 (mismo punto) | sin cambio | sin cambio |

  - Ninguna ruta cambió fuera de la propuesta.
  - El catálogo solo cambió en el registro retirado.
  - Cancelación («no»): datos byte a byte iguales.
  - Atomicidad: con una falla inyectada en la guía 20 de 57, B1 respondió `FALLIDA` y todos los datos quedaron byte a byte iguales.
  - Planta 22429e82 → punto pendiente = 13,1788 km y → punto confirmado = 9,6654 km (`evidencia/rutas_reales.py`).
