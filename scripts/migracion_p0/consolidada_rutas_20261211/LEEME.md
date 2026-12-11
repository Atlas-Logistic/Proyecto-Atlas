# Kit consolidada P0 rutas pendientes — 11/12/2026 (sólo CASA)

Lleva CASA de **Motor `ce969ed` + asar `504A0387`** a **Motor `c1a5959` + asar `C4E48B9B`** (Desktop `08f5c92`).
- `consulta_python.py` no cambia (`36B58BD4…`).
- **OFICINA no está autorizada.** El kit sólo acepta `-Equipo CASA` y rechaza cualquier otro equipo por escritor y `machine_guid`.

| Equipo | Base exacta = recuperación | Rama remota de recuperación |
|---|---|---|
| CASA (`pc-b7804417…`) | Motor `ce969ed` + asar `504A0387` | `integracion/consolidada-material-suspension-20261211` = `ce969ed` |

## Composición

Detalle en `docs/CONSOLIDACION_RUTAS_20261211.md` de la rama destino.

- **Motor `c1a5959`**, en `origin/integracion/consolidada-rutas-20261211`:
  - `ce969ed`, lo instalado hoy;
  - `c4a13e3`, reintento automático de rutas en el PULL y base INE dentro de los lotes B1;
  - `1ffd69c` de Codex, tarjetas de ruta para destinos confirmados;
  - `b7a2fd2`:
    - postergación máxima de 2 h con actividad Mobile;
    - cesión al operador sin consumir el intervalo;
    - republicación de pasadas interrumpidas.
- **Desktop `08f5c92`**, en `origin/integracion/consolidada-rutas-20261211`: `38ea807` + `1f71761` de Codex.
- **asar `C4E48B9B`** = el instalado `504A0387` con sólo `src/decisiones_pendientes_ui.js` de `08f5c92`:
  - mismas 3 780 entradas;
  - `app.asar.unpacked` idéntico.

## Insumos

| Insumo | Ubicación | SHA-256 |
|---|---|---|
| Paquete destino | `Atlas_plataforma\distribucion\desktop\2026-12-11\desktop-08f5c92-c4e48b9b.zip` (8 890 283 bytes) | `81F4D1CA82ACD94BC18E1FC312E9208A87D5013BF50E509DEB5889BE229C4E84` |
| Paquete de recuperación | `Atlas_plataforma\distribucion\desktop\2026-12-11\desktop-e9632bc-504a0387.zip` | `CCD6CBDFFCFC6A9D4B41DCDC8FDB9486CB9D278E6CBDEA2386CD26C6D045BBD3` |

Antes de usarlos, copiar ambos a `C:\Atlas\distribucion-20261211`.

## Respaldo remoto verificable

El kit no avanza si falla cualquiera de estas comprobaciones:
- `git ls-remote` + `fetch` de la rama destino (`c1a5959`) y de la de recuperación (`ce969ed`);
- avance rápido desde la base;
- SHA-256 de los dos paquetes.

Antes de tocar el Motor deja:
- la rama local `respaldo/antes-consolidada-rutas-*`;
- la carpeta `%LOCALAPPDATA%\Atlas\respaldo-consolidada-rutas-*`.

## Obtener el kit

```powershell
git -C C:\Atlas\Proyecto-Atlas fetch origin kit/consolidada-rutas-20261211
git -C C:\Atlas\Proyecto-Atlas worktree add C:\Atlas\pruebas\kit-consolidada-rutas-20261211 FETCH_HEAD
```

## Comandos

```powershell
$k='C:\Atlas\pruebas\kit-consolidada-rutas-20261211\scripts\migracion_p0\consolidada_rutas_20261211'
$z='C:\Atlas\distribucion-20261211\desktop-08f5c92-c4e48b9b.zip'; $r='C:\Atlas\distribucion-20261211\desktop-e9632bc-504a0387.zip'
# simular (no cambia nada; consulta la custodia Cloud sólo en lectura)
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Paquete $z -PaqueteRecuperacion $r
# instalar
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Paquete $z -PaqueteRecuperacion $r -Aplicar -Confirmo ACTUALIZAR-CONSOLIDADA-RUTAS
# revertir a ce969ed + 504A0387 (simular, aplicar) y reintentar una recuperación fallida
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-CONSOLIDADA-RUTAS
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Recuperar -Aplicar -Confirmo RECUPERAR-CONSOLIDADA-RUTAS
```

El mecanismo es el del kit `dfe766a`, sin cambios.
- **Atlas Viajes.** Debe estar cerrado.
- **Consola.** La línea de comandos de la consola no debe contener la ruta del Motor.
- **Custodia.** Se verifica con `-m atlas_core.estado_confirmado --verificar`, con la excepción exacta del 9145.
- **Compuerta del Motor nuevo**, antes de tocar Desktop:
  1. `quien-soy` → `SIN_SESION`.
  2. Marcas de código:
     - materiales;
     - tarjetas;
     - suspensión;
     - `class ReintentoCedido`;
     - `def raiz_real_de_copia`;
     - `def _revisiones_ruta_destino_confirmado`;
     - la fase `reintento_rutas_pendientes` del PULL.
  3. Custodia con 0 distintos.

`verificar_instalado.js` agrega a la verificación por CDP, en sólo lectura, la pestaña Revisión. Comprueba que:
- las tarjetas de ruta de destino confirmado se muestran con su causa;
- cada una indica «Corrija la dirección y comuna en «Corregir con B1»»;
- no tienen botones propios.
