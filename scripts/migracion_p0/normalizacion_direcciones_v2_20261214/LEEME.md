# Kit normalización de direcciones v2 — 14/12/2026 (sólo CASA, sólo Motor)

Este kit lleva CASA de **Motor `9502bab`** (instalado con el kit v1 a las 11:19) a **Motor
`ca8df09`**. El Desktop no cambia: el asar `C4E48B9B` y `consulta_python.py` `36B58BD4` se
verifican.

| Equipo | Base exacta = recuperación | Rama remota de recuperación |
|---|---|---|
| CASA | Motor `9502bab` + asar `C4E48B9B` | `integracion/normalizacion-direcciones-v1-20261214` = `9502bab` |

## Por qué hay un v2

`ca8df09` sube `VERSION` del reintento de rutas a 2.

Con `9502bab`, los 7 intentos fallidos de la pasada de las 10:38, entre ellos 463990, tenían la
misma huella del entorno, y la huella no incluye el código. Por eso se clasificaban como
`SIN_EVIDENCIA_NUEVA`, y la pasada natural de las 11:42 no los evaluó (ver la evidencia del kit
v1).

Con `VERSION = 2`, cada uno de esos intentos se repite una vez. El efecto se limita a eso:

- tope de 20 guías por pasada;
- no hay reevaluación global.

Hay más detalle en `docs/P0_NORMALIZACION_DIRECCIONES_REINTENTO_20261214.md`.

## Comandos

```powershell
$k='C:\Atlas\pruebas\kit-normalizacion-direcciones-20261214\scripts\migracion_p0\normalizacion_direcciones_v2_20261214'
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Aplicar -Confirmo ACTUALIZAR-NORMALIZACION-DIRECCIONES-V2
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-NORMALIZACION-DIRECCIONES-V2
```

El mecanismo es el mismo del kit v1: precondiciones, respaldos, compuerta y recuperación.

## Validación

- `evidencia/validar_kit.json`: mundo sintético, 43/43 comprobaciones.
- `evidencia/validacion_real_*_cp-p.json`: copias de CASA hechas con `cp -p` (mtimes conservados),
  con proveedor real.
  - `9502bab` no recalcula nada, igual que la pasada real.
  - `ca8df09` recupera solo 463990, a 29,7775 km.
