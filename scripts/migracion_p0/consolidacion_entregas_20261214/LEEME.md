# Kit consolidación de entregas — 14/12/2026 (sólo CASA, sólo Motor)

Este kit lleva CASA de **Motor `ca8df09`** a **Motor `218e3ca`**. El Desktop no cambia: el asar
`C4E48B9B` y `consulta_python.py` `36B58BD4` se verifican.

| Equipo | Base exacta = recuperación | Rama remota de recuperación |
|---|---|---|
| CASA | Motor `ca8df09` + asar `C4E48B9B` | `integracion/normalizacion-direcciones-20261214` = `ca8df09` |

## Contenido

`218e3ca` cambia la regla de misma entrega cuando hay una identidad de catálogo confirmada por
Javier. El caso real es el viaje 0000370628, guías 484834 y 484835.

- **Agrupación para la ruta del viaje:** compara la obra por su nombre canónico confirmado. El
  destino sigue sin usar la identidad de catálogo.
- **Ruta del viaje:** se consolida sobre todas las guías reunidas por catálogo, así que un fallo
  propio de una guía hermana sigue visible.
- **Identidad de catálogo frente a destino humano:** se compara con la regla documental.

Nunca se agrupa por kilómetros.

El detalle está en `docs/P0_CONSOLIDACION_ENTREGAS_370628_20261214.md`.

**Instalar no cambia ningún dato.** El viaje se recupera cuando se regenera naturalmente el reporte
vigente, después de una recepción Mobile o una acción B1.

## Comandos

```powershell
$k='<worktree del kit>\scripts\migracion_p0\consolidacion_entregas_20261214'
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Aplicar -Confirmo ACTUALIZAR-CONSOLIDACION-ENTREGAS
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-CONSOLIDACION-ENTREGAS
```

## Validación

En `evidencia/`:

- **`validar_kit.json`:** mundo sintético, 43/43 comprobaciones.
- **`regresion_*.txt`:** regresión amplia con 266 archivos. Da los mismos 41 fallos previos en la
  base y en la corrección.
- **`viajes_real_base_vs_218e3ca.txt`:** comparación sobre copias `cp -p` del estado real de CASA.
  - El arnés reproduce el reporte vigente con 0 diferencias.
  - De 803 viajes cambia uno solo, 0000370628: pasa de 2 entregas sin km a 1 entrega con
    7,4191 km.
- **Scripts:** `generar_viajes.py`, `comparar_viajes.py` y `depurar_370628.py`.
