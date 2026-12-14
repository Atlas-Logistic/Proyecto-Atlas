# Kit P0 transporte nuevo Mobile — 14/12/2026 (sólo CASA, sólo Motor)

Este kit lleva CASA de **Motor `cee17d7`** a **Motor `2df493c`** (rama `fix/p0-transporte-nuevo-mobile-20261214`).
El Desktop no cambia: el asar `C4E48B9B` y `consulta_python.py` `36B58BD4` se verifican antes y después.

| Equipo | Base exacta = recuperación | Rama remota de recuperación |
|---|---|---|
| CASA | Motor `cee17d7` + asar `C4E48B9B` | `integracion/retencion-reportes-20261214` = `cee17d7` |

## Contenido

`2df493c` es `cee17d7` más la corrección de `resolver_envio_mobile.py`. El detalle está en
`docs/P0_TRANSPORTE_NUEVO_MOBILE_20261214.md`.

- «Confirmar viaje» en Revisión acepta un transporte **nuevo** de 10 dígitos cuando el envío tiene documento: la
  corrección oficial `DOCUMENTO_CORREGIR_CAMPO` crea el viaje.
- Rechaza sin escribir: guía ya registrada en otro documento con transporte, transporte existente de otro chofer o de
  otra fecha, formato no confiable y transporte nuevo sin documento.
- Ya no informa un error falso cuando la reconciliación de la propia corrección deja el envío ASOCIADO.

## Instalación

Igual que el kit de retención de reportes: pausa y espera el PULL, respalda y verifica `G:/reportes/vigentes` en D:,
respalda con SHA-256 los archivos operacionales que tocará la recuperación (dataset, ledger, bandeja, acciones, estado
y los envíos 493585 y 492111), mueve el Motor, pasa la compuerta (identidad `SIN_SESION`, marcas de código, custodia
con 0 distintos) y, ante cualquier falla, vuelve sola a `cee17d7`. **Instalar no cambia datos operacionales.**

Atlas Viajes debe estar cerrado.

```powershell
$k='<worktree del kit>\scripts\migracion_p0\transporte_nuevo_mobile_20261214'
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Aplicar -Confirmo ACTUALIZAR-TRANSPORTE-NUEVO-MOBILE
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-TRANSPORTE-NUEVO-MOBILE
```

## Recuperación de 493585

Después de instalar, por el botón oficial «Confirmar viaje» de la tarjeta del envío `f43c4caf` en Revisión, con
`0000376322` (verificado en el original). Ver `evidencia/`.

## OFICINA

No autorizada en este kit. Con el Motor anterior, OFICINA sigue rechazando transportes nuevos (comportamiento previo);
no hay incompatibilidad de datos.
