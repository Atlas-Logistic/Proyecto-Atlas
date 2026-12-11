# Kit consolidada material + tarjetas + suspensión — 11/12/2026

Un mismo actualizador para los dos equipos (`-Equipo CASA|OFICINA`). Los lleva a **Motor `ce969ed` + Desktop `e9632bc`** (asar `504A0387`). `consulta_python.py` no cambia (`36B58BD4…`).

| Equipo | Base exacta = recuperación | Rama remota de recuperación |
|---|---|---|
| CASA (`pc-b7804417…`) | Motor `98aaf4c` + asar `2A74D1FB` | `integracion/casa-destinos-lote-cache-20261210` = `98aaf4c` |
| OFICINA (`pc-13570755…`) | Motor `5e5bef1` + asar `2A74D1FB` | `integracion/consolidacion-motor-desktop-20261210` = `6ab267e` (contiene `5e5bef1`; sólo agrega documentación) |

En los dos equipos la recuperación, automática o manual, devuelve **su** base. Esa base es compatible con la identidad activa.

## Composición

- **Motor `ce969ed`**, en `origin/integracion/consolidada-material-suspension-20261211`. Contiene:
  - `a0b4d93`, publicado por Codex: tarjetas + suspensión documental. Contiene a su vez `98aaf4c`, `5e5bef1`, `9e55071`, `8453717` y `a0e5967`.
  - Merge de `bb32a61`, la corrección de materiales Mobile.
  - Ajuste de `test_ruta_que_contradice_la_comuna_queda_pendiente`, el nuevo arnés `validar_material_mobile.py` y la documentación.
  - Detalle en `docs/CONSOLIDACION_MATERIAL_SUSPENSION_20261211.md`.
- **Desktop `e9632bc`**, en `origin/integracion/consolidada-material-suspension-20261211`, cabeza `38ea807`, que sólo agrega documentación. Contiene `bc804ce` y `1af8dd0`.
- **Asar `504A0387`**: es el instalado `2A74D1FB` con tres archivos de `src/` de `e9632bc`:
  - `atlas_viajes.html`;
  - `b1_ficha_consulta.js`;
  - `decisiones_pendientes_ui.js`.

  `package.json` y `app.asar.unpacked` son los instalados.

## Insumos

| Insumo | Ubicación | SHA-256 |
|---|---|---|
| Paquete destino | `C:\Atlas\distribucion-20261211\desktop-e9632bc-504a0387.zip` en CASA. **Pendiente** de copiar a `Atlas_plataforma\distribucion\desktop\2026-12-11\` (Drive: el agente no escribe ahí) | `CCD6CBDFFCFC6A9D4B41DCDC8FDB9486CB9D278E6CBDEA2386CD26C6D045BBD3` |
| Paquete de recuperación | `Atlas_plataforma\distribucion\desktop\2026-12-10\desktop-bc804ce-2a74d1fb.zip` | `3634BF48D56968B5…` (el mismo de los kits del 10/12) |

Antes de usar los paquetes, copiarlos a `C:\Atlas\distribucion-20261211`.

## Respaldo remoto verificable

El kit no avanza si algo de lo siguiente no coincide:
- Comprueba con `git ls-remote` y con `fetch` que la rama destino esté en `ce969ed` y que la de recuperación esté en `98aaf4c` (CASA) o `6ab267e` (OFICINA).
- Comprueba que ambos sean avance rápido desde la base.
- Exige el SHA-256 de los dos paquetes. El paquete destino sólo queda respaldado fuera de CASA una vez copiado a la distribución privada. Verificar allí su SHA-256 antes de llevarlo a OFICINA.

Además, antes de tocar el Motor deja una rama local `respaldo/antes-consolidada-material-suspension-*` y una carpeta de respaldo.

## Obtener el kit

```powershell
git -C C:\Atlas\Proyecto-Atlas fetch origin kit/consolidada-material-suspension-20261211
git -C C:\Atlas\Proyecto-Atlas worktree add C:\Atlas\pruebas\kit-consolidada-ms-20261211 FETCH_HEAD
```

## Comandos

En CASA usar `-Equipo CASA`; en OFICINA, `-Equipo OFICINA`. El kit rechaza el equipo equivocado mediante el escritor y el `machine_guid`.

```powershell
$k='C:\Atlas\pruebas\kit-consolidada-ms-20261211\scripts\migracion_p0\consolidada_material_suspension_20261211'
$z='C:\Atlas\distribucion-20261211\desktop-e9632bc-504a0387.zip'; $r='C:\Atlas\distribucion-20261211\desktop-bc804ce-2a74d1fb.zip'
$e='CASA'   # u 'OFICINA'
# simular (no cambia nada; consulta la custodia Cloud sólo en lectura)
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo $e -Paquete $z -PaqueteRecuperacion $r
# instalar
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo $e -Paquete $z -PaqueteRecuperacion $r -Aplicar -Confirmo ACTUALIZAR-CONSOLIDADA-MATERIAL-SUSPENSION
# revertir a la base del equipo (simular, aplicar) y reintentar una recuperación fallida
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo $e -Operacion Revertir
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo $e -Operacion Revertir -Aplicar -Confirmo RECUPERAR-CONSOLIDADA-MATERIAL-SUSPENSION
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo $e -Operacion Recuperar -Aplicar -Confirmo RECUPERAR-CONSOLIDADA-MATERIAL-SUSPENSION
```

- **Atlas Viajes cerrado.** Debe estar cerrado y sin operaciones en curso. Si no lo está, la simulación se detiene en esa comprobación.
- **Consola.** Lanzar el kit desde una consola cuya línea de comandos no contenga la ruta del Motor. Si la contiene, `Procesos-Motor` la cuenta como proceso del Motor en curso.
- **Custodia y 9145.** Se comprueban con `-m atlas_core.estado_confirmado --verificar`, una CLI de sólo lectura, con la excepción exacta del 9145. Si en OFICINA el 9145 ya no estuviera abierto y permanente, la simulación lo indicará antes de cambiar nada.
- **Compuerta del Motor nuevo**, antes de tocar Desktop. Comprueba tres cosas:
  1. `quien-soy` → `SIN_SESION`;
  2. las marcas de materiales (`_lectura_focal_fragmentada`), tarjetas (`separar_contexto_revision`) y suspensión (`respuesta_incidencias_suspendida`);
  3. la custodia con 0 distintos.

## Validación

`validar.ps1` monta un mundo `SOLO_DATOS_SINTETICOS` para cada equipo. Usa la instalación real sólo como insumo de lectura. Recorre estos casos:
- instalación;
- reversión;
- falla después del Motor;
- falla en la compuerta;
- falla después del asar;
- falla en la recuperación y su reintento.

| Equipo | Resultado | Evidencia |
|---|---|---|
| CASA | 45/45 OK | `evidencia/validar_casa.json`, `.log` |
| OFICINA | 45/45 OK | `evidencia/validar_oficina.json`, `.log` |

La instalación real quedó intacta: asar `2A74D1FB`, `consulta_python` `36B58BD4`.

La custodia, el 9145 y el último ciclo PULL quedan fuera del mundo sintético (`-SinCloud`). Se comprueban en la simulación real de cada equipo. En CASA esa simulación se intentó el 11/12, pero se detuvo en la primera comprobación porque Atlas Viajes estaba abierto. No se cerró. Ejecutarla al comenzar la ventana de instalación (`evidencia/simulacion_casa_real.log`).

## Guías reales pendientes de recuperación de material

Este kit no las modifica. Se corrigen después de instalar, vía B1 (corrección de material):

| Guía | Material actual | Material correcto |
|---|---|---|
| 493386 | `ALAMBRON` | `ALAMBRON 5,5MM AZA 1006 (N)` |
| 484945 | `HORMIGON` | `B HORMIGON 8MM 6M A630-420H (N)` |
| 483576 | `B HORMIGON 25MM` | `B HORMIGON 25MM 9M A630-420H (N) \| B HORMIGON 22MM 9M A630-420H (N)` |
| 482506 | `ALAMBRON` | residual: el OCR completo parte la fila; la corrección no lo cubre |
