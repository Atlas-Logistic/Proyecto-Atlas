# Consolidación Motor + Desktop — 10/12/2026

Rama `integracion/consolidacion-motor-desktop-20261210`, sobre Motor `f638430`.
Es el insumo para el kit acumulativo de CASA y OFICINA. **No se instaló nada.**

## Versiones y huellas

| Pieza | Referencia | Huella |
|---|---|---|
| Motor base | `f638430` (desasignación 50/50, contiene CASA consolidada, identidad MBT, alta chofer/vehículo, rígidos, P0 raíces) | — |
| Motor integrado (código) | `5e5bef1` = `f638430` + `1443c55` (cherry-pick de `311f562`) + `5e5bef1` (cherry-pick de `949cbe4`) | árbol `8e2a07be33bcb998ebb544a761ea190638322a9d` |
| Único archivo de código cambiado | `atlas_core/estado_confirmado.py` | blob SHA-256 `000FE054503B6C41121D99ECC9741A3CD220BAC98C5B3DB093FBF96B6C233669` (en `f638430`: `3097CE4D…F629`) |
| Desktop candidato | `bc804ce` (código), documentación `b010c69`, rama `feat/credenciales-recordadas-20261210` | asar `2A74D1FB555D9648DDADE442DD701ACD6FA76F9ADF6C956806690268AFF4852E` |
| ZIP Desktop | `G:\Mi unidad\Atlas_plataforma\distribucion\desktop\2026-12-10\desktop-bc804ce-2a74d1fb.zip`, Drive id `1KlvV72SnQM_s7DEgxVmDLaAtbzaPUIis`, PRIVATE | 8 872 959 bytes, SHA-256 `3634BF48D56968B503DB5684704071AA8F3AFB5ED21DD8260B89359AFB56829F` |
| `consulta_python.py` del ZIP | sin cambio | `36B58BD4A5BFF4B2EE9C19C4C0DDB4CAE65F502B0648382CF782FC409CD90A75` |

Además del código: `tests/test_descarga_objetos_p0.py`, `docs/P0_DESCARGA_OBJETOS_CUSTODIADOS_20261210.md` (de la rama P0) y los arneses de `scripts/validacion_consolidacion_20261210/`.

El conflicto del cherry-pick fue sólo de imports: `import gzip` de `f638430` y `import http.client` de `311f562`. Se conservaron ambos. Las descargas GET siguen usando la ruta `objetos` sin compresión; la subida gzip de `f638430` no cambia. El protocolo sigue en `PROTOCOLO = 3` y el Worker no cambia.

`bc804ce` contiene `ec50547`, el Desktop emparejado con `f638430` en CASA (asar `2E7E35FB`). Frente a él sólo cambian el exportador PDF (`73e1d1a`) y la pantalla de acceso. No cambia ningún contrato con el Motor. Los 17 scripts del Motor que invoca Desktop existen en el árbol integrado.

### No incluido (fuera de alcance, no estaba en `f638430`)

- `fix/p0-version-obligatoria-20261207` y `fix/p0-actualizador-accesos-20261207`: actualizador y accesos.
- `db791c8`: cierre administrativo de diarios superados.
- `f9a840f`: arnés de alta de choferes.
- Las ramas `kit/*` de Codex.

## Resultados (sólo los puntos de integración pendientes)

### 1. Descargas lentas, cortes y progreso sobre el Motor consolidado

- `tests/test_descarga_objetos_p0.py`: **41 aprobadas**. Incluye las 15 nuevas: plazo total, goteo, truncado, `IncompleteRead` y servidor HTTP real con goteo, pausa del enlace (inactividad de 60 s) y corte a mitad. Incluye también el avance en `alineacion_progreso.json`, que se escribe y termina, o queda `EN_CURSO` sin escribir si la descarga falla. Las demás son el relevo de estado confirmado heredado.
- Regresiones directamente afectadas (custodia, escritor, PULL, aislamiento, compresión, atomicidad B1, actualización), **25 archivos uno por uno**, contra un worktree limpio de `f638430`:
  - Resultados idénticos.
  - Las mismas 6 fallas y 2 errores en las dos bases: `test_aislamiento_empresas` (4), `test_coexistencia_desktop_pull::test_solicitud_visible…`, `test_registro_ciclo_pull::test_terminacion_externa…` y `test_aislamiento_perfil_atlas` (2 errores, `SystemExit 77` de la puerta de identidad).
  - Son preexistentes y propias del entorno de prueba (`ATLAS_DATA_DIR` sintético).
  - `test_compresion_transferencia_p0.py`, el más cercano al conflicto, da 3/3.

### 2. Inicio de sesión con credenciales recordadas mediante el Motor real

Arnés `scripts/validacion_consolidacion_20261210/validar_motor_desktop.js`: **13/13**. Evidencia en `resumen_validacion.json` de la misma carpeta.

- Ejecutable: `win-unpacked` de `bc804ce` con el asar y `consulta_python.py` tomados **del ZIP descargado de Drive** (asar `2A74D1FB`).
- Motor: `git archive` del árbol integrado.
- Mundo: el de `preparar_prueba_humana_multiempresa.js`, con `exigir_identidad: true` en MBT y en Norte.
- Aislamiento: LOCALAPPDATA propio, sin credenciales reales.
- Es el camino que la validación 14/14 de Desktop no cubrió.

Resultados:

- **B1/B2**: ana@MBT entra primero con la contraseña escrita y después con la **recordada**, pulsando sólo «Iniciar sesión». Cada ingreso abre una sesión `usuarios_atlas.py iniciar-sesion` en la carpeta de MBT. Al cerrar la ventana, Desktop cierra la sesión del Motor y no queda ningún archivo de sesión.
- **D1**: un proceso nuevo con **otro ejecutable en otra carpeta** entra con las cuentas recordadas de las dos empresas mediante el Motor.
- **D2**: tras un cambio de contraseña, la recordada se rechaza y se borra, y la nueva abre sesión en el Motor.
- **D3**: con la cuenta revocada, ni Desktop ni el Motor abren sesión.
- **C3**: con el rol antiguo `administrador`, Desktop acepta la cuenta pero el Motor la rechaza (`CREDENCIALES_INVALIDAS`). No se abre sesión y la cuenta no queda recordada.

### 3. Separación de cuentas de distintas empresas

- **A**: llamadas directas al Motor con el mismo entorno que arma Desktop (`entornoEmpresa`):
  - Las sesiones de MBT quedan en `%LOCALAPPDATA%\Atlas\identidad\sesiones` y las de Norte en `…\Atlas\empresas\transportes-norte\identidad\sesiones`.
  - Una sesión de MBT no vale en Norte, ni al revés (`SESION_INVALIDA`).
  - La contraseña de ana@MBT no abre sesión en Norte.
- **C1/C2**: el mismo usuario en dos empresas forma dos cuentas, con ids `sha256(empresa+usuario)` distintos. Cada una abre sesión sólo en la carpeta de su empresa; Norte entra en SOLO CONSULTA.
- **C4**: se copió el cifrado de ana@MBT en la entrada ana@Norte. El resultado fue «Esta cuenta no tiene una contraseña recordada…», sin sesión, y el cifrado ajeno se borró. La cuenta de origen quedó intacta.
- **E1**: ninguna contraseña aparece en claro (UTF-8, UTF-16 ni base64) en ningún archivo del mundo, incluidos las sesiones y los fallos del Motor.
- **E2**: lo real quedó intacto: el asar instalado `04AB6DD7`, el LOCALAPPDATA real (sin `acceso`, sin `desktop_acceso.json`, sesiones del Motor sin cambio) y ningún proceso de prueba abierto.

### 4. Descarga independiente del ZIP privado

- Se descargó el archivo completo desde el servidor de Drive mediante la API (conector Drive, `download_file_content`), sin usar la carpeta sincronizada.
- El resultado tiene 8 872 959 bytes y SHA-256 completo `3634BF48D56968B503DB5684704071AA8F3AFB5ED21DD8260B89359AFB56829F`, idéntico al de la copia de `G:`.
- `testzip` no encontró errores. Contiene exactamente 2 entradas: `resources/app.asar` (`2A74D1FB…852E`) y `consulta_python.py` (`36B58BD4…0A75`).
- Metadatos: `visibility: PRIVATE`, propietario único.

### 5. Compatibilidad conjunta

- El Motor integrado y `bc804ce` funcionan juntos (puntos 2 y 3).
- `bc804ce` funciona también con `f638430`: las mismas sesiones `OK` (ver más abajo).
- El cambio del Motor no toca la identidad, los CLI ni el protocolo. Es compatible con el Worker actual y con CASA y OFICINA durante la coexistencia: sólo cambia cómo el cliente lee los cuerpos GET.

## Para Codex: kit acumulativo CASA y OFICINA

**Destino común:** Motor `5e5bef1` (o el commit de documentación de esta rama) + Desktop asar `2A74D1FB`, que reemplaza a `EE0B2720`, `2E7E35FB` y `04AB6DD7` porque los contiene.

| Equipo | Estado actual conocido | Hacia el destino |
|---|---|---|
| CASA | Motor `f638430` + asar `2E7E35FB` (kit `desasignacion_casa`). Comprobar en el equipo. | El Motor cambia en 1 archivo. Desktop: `2E7E35FB` → `2A74D1FB`. |
| OFICINA (JAVO) | Motor `230b6af` en `Proyecto-Atlas-Estable` (rama local `deploy/estable-oficina-20261125`) + asar `04AB6DD7` (sin pantalla de acceso). `.venv` presente. `config_usuario.json` → `carpetaProyectoPython` = `…\Proyecto-Atlas-Estable`. Sin `desktop_acceso.json`. | Salto grande de Motor: `230b6af` → `5e5bef1`. Incluye la puerta de identidad, la raíz de trabajo (9816a43) y todo lo integrado en CASA. Desktop: `04AB6DD7` → `2A74D1FB`. |

Condiciones que el kit debe respetar:

1. **Identidad activa.** El registro publicado `catalogos_privados/desktop_usuarios.json` (SHA `5174FC29…5A80`) tiene `exigir_identidad: true` y 1 usuario con rol `administrador_empresa`, que el Motor acepta. Con `2A74D1FB`, OFICINA mostrará la pantalla de acceso **aunque no tenga `desktop_acceso.json`**: lo exige la empresa. Cada ingreso lanza `usuarios_atlas.py` en la carpeta de `config_usuario.json`, con su `.venv`.
2. **Instalar Motor y Desktop juntos, en este orden:** primero el Motor, después Desktop. Desktop `2A74D1FB` (y `2E7E35FB`/`EE0B2720`) con Motor `230b6af` = **nadie puede ingresar**: `230b6af` no tiene `usuarios_atlas.py` y devuelve `SIN_MOTOR`. Está verificado (ver reversión). El kit debe abortar si el Motor de destino no quedó en su lugar antes de reemplazar el asar.
3. El kit debe aceptar como asar anterior el hash que tenga cada equipo: OFICINA `04AB6DD7…`, CASA `2E7E35FB…`, o `EE0B2720…` si se instaló la corrección PDF.
4. Las cuentas recordadas viven en `%LOCALAPPDATA%\Atlas\acceso\` (`cuentas_recordadas.json` y el perfil `ventana`). Están fuera de la instalación, el kit no debe tocarlas y un Desktop anterior las ignora.
5. OFICINA mantiene la excepción del diario 9145 (ruta + SHA `8874c525…d756`). No forma parte de este cambio.
6. Al terminar, aplicar la comprobación del acceso directo `Atlas` de `docs/ACTUALIZACION_MOTOR_OFICINA_DESKTOP_1_4_5_20261119.md`.

### Reversión compatible con identidad activa

Matriz verificada con `comprobar_reversion_identidad.js`, usando el código de acceso de `bc804ce` contra cada Motor. Evidencia en `reversion_identidad.json`.

| Motor | MBT | Norte |
|---|---|---|
| `230b6af` (OFICINA actual) | RECHAZO `SIN_MOTOR` | RECHAZO `SIN_MOTOR` |
| `f638430` | OK `operacion` | OK `consulta` |
| integrado `5e5bef1` | OK `operacion` | OK `consulta` |

Reglas:

- **Revertir sólo Desktop** (por ejemplo, ante un problema con las cuentas recordadas): volver a `EE0B2720` (PDF) o `2E7E35FB`, **conservando el Motor integrado**. Siguen pidiendo acceso y funcionan con el Motor integrado.
- **Revertir sólo el Motor** (por ejemplo, ante un problema de descargas): volver a `f638430`, **conservando Desktop `2A74D1FB`**. El acceso con identidad sigue funcionando. En CASA, este es el estado actual.
- **Destino de reversión con identidad para OFICINA:** Motor `f638430` + asar `2E7E35FB`, el par validado en CASA. **No** usar Motor `230b6af` con ningún Desktop que tenga pantalla de acceso: el resultado es `SIN_MOTOR` y nadie ingresa.
- **Reversión total al estado previo de OFICINA** (`230b6af` + `04AB6DD7`): funciona, pero **apaga la identidad en OFICINA**. Ese Desktop no tiene pantalla de acceso y ese Motor no tiene puerta. Es el estado de hoy, compatible con la custodia (coexiste con CASA en `f638430`, v3113 con 0 distintos). Usarla sólo como emergencia y revertir los dos juntos, nunca uno solo.
- Después de cualquier reversión, exigir `--verificar` con 0 distintos y un ciclo PULL con FIN 0, como en cada kit.

## Repetir

```
# Motor de prueba = árbol integrado
git archive <commit> | tar -x -C C:\Atlas\pruebas\...\motor-copia
# Mundo sintético (Desktop bc804ce)
node scripts/preparar_prueba_humana_multiempresa.js --destino C:\Atlas\pruebas\...\mundo --app <win-unpacked con asar del ZIP> --motor <motor-copia> --python <python 3.12>
node scripts/validacion_consolidacion_20261210/validar_motor_desktop.js <mundo> <otra copia win-unpacked> <evidencia> <repo Desktop bc804ce>
node scripts/validacion_consolidacion_20261210/comprobar_reversion_identidad.js <repo Desktop> <mundo> <motor-230b6af> <motor-f638430> <motor-copia>
# Regresiones: cada archivo por separado con ATLAS_DATA_DIR y LOCALAPPDATA temporales
```

Trabajo en `C:\Atlas\pruebas\consolidacion-20261210`: `motor` (worktree), `base-f638430`, `reg_integrada`/`reg_base`, `zip-descarga-drive`, `app-zip*`, `mundo-motor`, `evidencia-motor-desktop`.

No se modificaron el kit de Codex, las instalaciones operativas, Cloud, Mobile, los datos reales, el protocolo mínimo ni el diario 9145.
