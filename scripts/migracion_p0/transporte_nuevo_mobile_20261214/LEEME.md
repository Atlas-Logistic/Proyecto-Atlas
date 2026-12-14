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

## Instalación real en CASA (14/12/2026 18:56:27)

Ver `evidencia/instalacion_real_casa.log`, `evidencia/confirmacion_real_493585.log`, `evidencia/verificacion_real_493585.json`
y `evidencia/verificacion_493585_tras_pull.json`.

- Atlas cerrado normalmente sin operaciones en curso (Motor libre, PULL en reposo, sin turnos pendientes).
- Kit: custodia v3734 con 0 distintos y 9145 exacto antes de instalar; respaldo de `G:/reportes/vigentes` en
  `D:\Atlas-archivo\CASA\20261214-185433-reportes-vigentes` (750 archivos, 1,13 GB, SHA-256); respaldo operacional en
  `%LOCALAPPDATA%\Atlas\respaldo-transporte-nuevo-mobile-20261214-185404`; rama de respaldo
  `respaldo/antes-transporte-nuevo-mobile-20261214-185405`; compuerta del Motor 2df493c superada.
- 18:58:26, botón «Confirmar viaje» de la tarjeta del envío `f43c4caf` con 0000376322 (PULL pausado con guardia,
  respaldo antes/después): «Asociación confirmada.».
- Reporte `accion_operacional_20261214_215742_021999`, idéntico en CASA y en G:: viaje 0000376322 · 14-12-2026 ·
  CONFIRMADO · RODRIGO NAHUELÑIR (15454297-3) · SB6486/JF4288 · ARMACERO MATCO SA · 5,0564 km. Viajes 804 → 805; ningún
  otro viaje cambia (salvo `fecha_creacion`); ninguna guía ni transporte repetido entre viajes; 493585 fuera de
  `documentos_sin_transporte.csv`. Los 5 números de guía repetidos del dataset (464390, 472238, 472247, 472640,
  480997) son históricos y ya estaban antes.
- PULL 19:00 FIN 0; custodia v3745, 1759 archivos, 0 distintos; 9145 exacto (8874c525…), permanente, único abierto.
- Atlas reabierto en la pantalla de acceso.

**Pendiente:** guía 492111 (envío `7cf1228c`): transporte ilegible «0000372 53?». Sigue en Revisión hasta que una
persona confirme el número en el original.
