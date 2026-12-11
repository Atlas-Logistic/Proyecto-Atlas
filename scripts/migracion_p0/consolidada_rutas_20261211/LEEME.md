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

## Validación

- **Kit, mundo sintético** (`validar.ps1 -Equipo CASA`): 45/45 OK. Evidencia en `evidencia/validar_casa.{json,log}`.
- **Regresión focal**, 143 archivos:
  - integrada: 2036 OK;
  - control `ce969ed`: 2008 OK;
  - las mismas 18 fallas preexistentes en ambas, ninguna nueva.

  Evidencia en `evidencia/regresion_focal.txt`.
- **Convivencia en una copia real aislada de CASA.** Evidencia en `evidencia/convivencia_integrada.json` y `validacion_integrada.json`.
  - Tarjetas 1ffd69c: de 30 se retiran 10, todas recuperadas; quedan 20, todas sin ruta.
  - Lote B1 con base INE: 34,3572 km. Sin la base: `MULTIPLES_UBICACIONES_DISPERSAS`.

## Instalación real CASA — 11/12/2026 15:46 (INSTALADO)

- **Cierre de Atlas.** Atlas Viajes, abierto desde las 12:29, se cerró con cierre normal de ventana; no había procesos del Motor en curso.
- **Simulación 15:46:14.** Custodia v3373, 0 distintos; 9145 exacto, permanente y único abierto. Evidencia en `evidencia/simulacion_real_casa.log`.
- **Instalación 15:46:36–15:46:55**, sin recuperación. Evidencia en `evidencia/instalacion_real_casa.log`.
  - Motor `c1a5959`. Compuerta: `SIN_SESION`, marcas de código presentes, custodia 0.
  - Asar `C4E48B9B`.
  - Notas locales de COORDINACION.md reaplicadas.
- **Recuperación automática oficial.** Medida con `evidencia/medir_oficial.py`, en sólo lectura, con la misma proyección que la copia. Ninguna dirección se editó a mano; no se eligieron coordenadas.

  | Medición | Guías sin ruta | Viajes sin ruta | INCOMPLETO_TECNICO | REQUIERE_REVISION | Cola técnica | Tarjetas de ruta |
  |---|---|---|---|---|---|---|
  | Antes (15:46) | 94 | 79 | 103 | 6 | 64 | 0 |
  | 1.ª pasada (PULL 15:48, 3 min 18 s) | 81 | 68 | 75 | 26 | 37 | 22 |
  | 2.ª pasada (PULL 16:18, 30 min después) | **79** | **67** | **75** | 25 | 37 | **20** |

  - Recuperadas 15: 475542, 482583, 483407, 483547, 483668, 484902, 492251, 492252, 492263, 492300, 492420, 492485, 493358, 493359, 493368. Es idéntico a la copia.
  - 0 guías nuevas sin ruta.
  - 13 viajes pasan de sin km a km.
  - Ningún km válido cambió.
  - El ledger humano no cambió.
- **PULL.** Hubo 14 ciclos entre las 15:48 y las 16:18, todos con FIN 0 y ninguno cedido.
  - El de las 16:02 recibió y procesó un envío Mobile normalmente; el reintento no corrió por estar dentro de su intervalo.
  - Evidencia en `evidencia/primer_pull_c1a5959.log` y `segundo_reintento_pull.log`.
- **Después de la instalación.**
  - `quien-soy` → `SIN_SESION` (77).
  - Custodia v3414 con 0 distintos; único abierto, 9145.
- **Desktop instalado, verificado por CDP** en sólo lectura. Evidencia en `evidencia/verificacion_instalado.json`.
  - 798 viajes; modo operación.
  - B1 OK.
  - Revisión: 25 decisiones en 21 casos. Las 22 tarjetas de ruta aparecen como 18 casos, cada uno con su causa y la indicación de corregir con B1, sin botones propios.
  - Excel y vista previa del PDF OK.
  - Suspensión vigente.
- **Atlas Viajes reabierto** normalmente, sin puerto de depuración, en la pantalla de acceso.

## Pendiente humano (no lo hace el kit)

Las 20 tarjetas de ruta de destino confirmado requieren a una persona. Entre ellas:
- SANTA ISABEL 585 (ambiguo): 473425, 485208, 485242, 493364, 493365;
- GALVARINO 8501 (contradictorio): 484396, 485469, 492926.

Además, 484902 (GALVARINO, vía documental) publica 13,18 km, un valor que Javier tenía en duda.

## Reversión

`-Operacion Revertir -Aplicar -Confirmo RECUPERAR-CONSOLIDADA-RUTAS` → `ce969ed` + `504A0387`.

Las rutas ya recalculadas quedan en el dataset. Se guardan bajo `ruta_operacional_recalculada` y quedan ligadas a la decisión humana, que el Motor anterior ya proyecta.
