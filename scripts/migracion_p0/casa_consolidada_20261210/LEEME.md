# Kit CASA consolidada — 10/12/2026

Lleva CASA de **Motor `f638430` + Desktop asar `2E7E35FB`** a **Motor `5e5bef1` + Desktop `bc804ce`** (asar `2A74D1FB`). Son las mismas versiones instaladas en OFICINA ese día. `consulta_python.py` queda igual (`36B58BD4…`).

La recuperación, automática y manual, vuelve a la base: **Motor `f638430` + asar `2E7E35FB`**, compatible con la identidad activa.

## De dónde sale

Es el actualizador del kit OFICINA consolidada (`26eb583`, `oficina_consolidada_20261210`), con el mismo mecanismo:
- `comun_oficina.ps1`;
- espera del PULL con detección de avance;
- Motor primero y compuerta del Motor antes de tocar Desktop;
- huellas, rama y carpeta de respaldo, estado y lock propios.

No es otro actualizador. Sólo cambian las precondiciones propias de CASA:

| Aspecto | OFICINA (26eb583) | CASA (este kit) |
|---|---|---|
| Equipo | escritor `pc-13570755…`, no CASA | CASA (`machine_guid` / escritor `pc-b7804417…`) |
| Base exacta | `230b6af` + `04AB6DD7` + `CDD4F0F8` | `f638430` + `2E7E35FB` + `36B58BD4` (= recuperación) |
| Custodia + 9145 | `verificar_preflight_p0.py` (62176ef) con el Motor `230b6af`, que no tiene puerta | Ese script está vetado por la identidad de `f638430`: `ENTRADA_NO_CLASIFICADA`, código 77. En su lugar se usa la CLI oficial `-m atlas_core.estado_confirmado --verificar` (0 distintos y único diario abierto = 9145). La huella `8874c525…d756` y la marca `permanente` se leen de `diarios_en_revision.json`, que reescribe el PULL. |
| PULL | quieto con avance | igual, y además el último ciclo debe terminar con `### FIN` código 0 |
| Estado / lock | `actualizacion_oficina_consolidada_20261210.*` | `actualizacion_casa_consolidada_20261210.*` |
| Respaldo | `respaldo-oficina-consolidada-*` | `respaldo-casa-consolidada-*`, más la rama `respaldo/antes-casa-consolidada-*` |
| Confirmación | `ACTUALIZAR-` / `RECUPERAR-OFICINA-CONSOLIDADA` | `ACTUALIZAR-` / `RECUPERAR-CASA-CONSOLIDADA` |

## Insumos

| Insumo | Referencia | SHA-256 |
|---|---|---|
| Motor destino | `5e5bef1`, en `origin/integracion/consolidacion-motor-desktop-20261210` (cabeza `6ab267e`, que sólo agrega documentación) | — |
| Motor de recuperación | `f638430` = `origin/integracion/desasignacion-20261209` | — |
| Paquete destino | `Atlas_plataforma\distribucion\desktop\2026-12-10\desktop-bc804ce-2a74d1fb.zip` | `3634BF48…829F` |
| Paquete de recuperación | `Atlas_plataforma\distribucion\desktop\2026-12-09\desktop-ec50547-2e7e35fb.zip` | `AFE4EDD3…9808` |

Antes de usar los paquetes, copiarlos a `C:\Atlas\distribucion-20261210`.

## Comandos

```powershell
$k='C:\Atlas\pruebas\instalacion-casa-consolidada-20261210\kit\scripts\migracion_p0\casa_consolidada_20261210'
$z='C:\Atlas\distribucion-20261210\desktop-bc804ce-2a74d1fb.zip'; $r='C:\Atlas\distribucion-20261210\desktop-ec50547-2e7e35fb.zip'
# simular (no cambia nada; consulta Cloud en solo lectura)
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Paquete $z -PaqueteRecuperacion $r
# instalar
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Paquete $z -PaqueteRecuperacion $r -Aplicar -Confirmo ACTUALIZAR-CASA-CONSOLIDADA
# revertir a f638430 + 2E7E35FB (simular, aplicar) y reintentar una recuperación fallida
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Operacion Revertir
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Operacion Revertir -Aplicar -Confirmo RECUPERAR-CASA-CONSOLIDADA
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Operacion Recuperar -Aplicar -Confirmo RECUPERAR-CASA-CONSOLIDADA
```

Lanzar el kit desde una consola cuya línea de comandos no contenga la ruta del Motor. Si la contiene, `Procesos-Motor` la cuenta como proceso del Motor en curso.

## Validación

`validar.ps1` es el validador del kit OFICINA, con la base CASA: el mismo mundo `SOLO_DATOS_SINTETICOS` y los mismos casos. Usa la instalación CASA real sólo como insumo de lectura. Resultado y evidencia: `evidencia/`.

La custodia, el 9145 y el último ciclo PULL quedan fuera del mundo sintético (`-SinCloud`). Se comprueban en la simulación real de CASA, cuyo registro también está en `evidencia/`.
