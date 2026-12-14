# Kit retención automática de reportes — 14/12/2026 (sólo CASA, sólo Motor)

Este kit lleva CASA de **Motor `218e3ca`** a **Motor `cee17d7`**. El Desktop no cambia: el asar `C4E48B9B` y `consulta_python.py` `36B58BD4` se verifican antes y después.

| Equipo | Base exacta = recuperación | Rama remota de recuperación |
|---|---|---|
| CASA | Motor `218e3ca` + asar `C4E48B9B` | `integracion/consolidacion-entregas-20261214` = `218e3ca` |

## Contenido

`cee17d7` es `218e3ca` más la retención segura de las publicaciones rotativas de la raíz publicada (G:). El detalle está en `docs/P1_RETENCION_REPORTES_DRIVE_20261214.md`.

- Las bajas se registran en `operacion/retencion/bajas_reportes.json`, una ruta custodiada, ANTES de borrar.
- Drive sólo se borra cuando ese registro está confirmado en Cloud, bajo el turno de G: y con lease vigente.
- Se evalúan como máximo 5 candidatas de Drive por turno.
- Protecciones:
  - el reporte vigente y los 3 recientes;
  - las carpetas de menos de 24 h;
  - las que no tienen marcador o cuya evidencia no está en el registro de relaciones;
  - nada mientras una recuperación esté en curso;
  - sólo se toca `reportes/vigentes/<carpeta>`.
- Publicar y traer reportes omiten lo dado de baja.

**OFICINA con el Motor anterior es compatible.** Se probó con Drive como espejo:

- no republica ni recupera lo dado de baja;
- tampoco lo hace estando desconectada más de 7 días, aun con el registro ya compactado.

## Instalación

Antes de mover el Motor, con el PULL pausado y quieto, el kit copia `G:/reportes/vigentes` completo a `D:\Atlas-archivo\CASA\<fecha>-reportes-vigentes`.

- Verifica cada archivo con SHA-256 y deja `MANIFIESTO_SHA256.txt`.
- Si el respaldo falla, aborta sin cambios.

**Instalar no borra nada.** Las bajas ocurren después y de forma automática, en los turnos del PULL que publican reportes o alinean.

## Comandos

```powershell
$k='<worktree del kit>\scripts\migracion_p0\retencion_reportes_20261214'
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Aplicar -Confirmo ACTUALIZAR-RETENCION-REPORTES
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-RETENCION-REPORTES
```

Revertir deja el Motor en `218e3ca`. El registro de bajas queda como un archivo custodiado inerte. Si hiciera falta, las carpetas borradas se restauran desde el respaldo en D:.

## Validación

En `evidencia/`:

- **`validar_kit.json`:** mundo sintético, 45/45 comprobaciones, incluido el respaldo verificado de reportes.
- **`regresion_cee17d7.txt`:** 266 archivos. Da los mismos 41 fallos que la base `218e3ca` y 3986 correctas (+24 nuevas).
- **`simulacion_real_casa_previa.json`:** lectura de G:. De 165 carpetas, 140 son candidatas: 840 archivos y 1203,9 MB.

## Instalación real en CASA (14/12/2026 13:58:41)

Ver `evidencia/instalacion_real_casa.log` y `evidencia/primer_ciclo_real_casa.txt`.

- El respaldo quedó en D:, verificado: 984 archivos y 1,49 GB.
- Primeros dos ciclos de retención (15:03 y 15:16):
  - 12 bajas: 10 sólo en Drive y 2 de la poda local, que liberaron 111,5 MB;
  - G: pasó de 165 a 155 carpetas;
  - el vigente quedó publicado;
  - la custodia quedó en 0 distintos, con el 9145 intacto;
  - los 42 ciclos del PULL terminaron con código 0.
