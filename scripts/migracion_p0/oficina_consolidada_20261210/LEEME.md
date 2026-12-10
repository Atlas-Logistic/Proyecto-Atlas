# Kit OFICINA consolidada — 10/12/2026

Lleva OFICINA (JAVO) de **Motor `230b6af` + Desktop asar `04AB6DD7`** (`consulta_python.py` `CDD4F0F8…`) a **Motor `5e5bef1` + Desktop `bc804ce`** (asar `2A74D1FB`, `consulta_python.py` `36B58BD4…`). La recuperación, automática y manual, es **Motor `f638430` + asar `2E7E35FB`**, compatible con la identidad activa. **Nunca vuelve a `230b6af`.**

Usa el mecanismo de `comercial_acumulada` / `desasignacion_casa`:
- `oficina_acumulada\comun_oficina.ps1`;
- lock y estado `%LOCALAPPDATA%\Atlas\actualizacion_oficina_consolidada_20261210.json`;
- huellas de datos, identidad, choferes, vehículos, cuentas Mobile y configuración;
- rama `respaldo/antes-oficina-consolidada-*` y carpeta `%LOCALAPPDATA%\Atlas\respaldo-oficina-consolidada-*`.

No es otro sistema de actualización.

## Insumos verificados

| Insumo | Referencia | SHA-256 |
|---|---|---|
| Motor destino | `5e5bef1` en `origin/integracion/consolidacion-motor-desktop-20261210` (cabeza `6ab267e`, que sólo agrega documentación) | — |
| Motor de recuperación | `f638430` = `origin/integracion/desasignacion-20261209` | — |
| Paquete destino | `G:\Mi unidad\Atlas_plataforma\distribucion\desktop\2026-12-10\desktop-bc804ce-2a74d1fb.zip` | `3634BF48D56968B503DB5684704071AA8F3AFB5ED21DD8260B89359AFB56829F` |
| Paquete de recuperación | `G:\Mi unidad\Atlas_plataforma\distribucion\desktop\2026-12-09\desktop-ec50547-2e7e35fb.zip` | `AFE4EDD364B35B76C36B81CF72AE6BD7A0046E44FDB0AC883331C07C170F9808` |

Ambos paquetes son privados. Antes de usarlos, copiarlos a `C:\Atlas\distribucion-20261210`.

## Qué comprueba y en qué orden

1. **Sin cambios, también en la simulación.** Comprueba:
   - escritor OFICINA, identidad MBT activa e idéntica en las dos raíces y Desktop cerrado;
   - base exacta: HEAD, asar y `consulta_python.py`;
   - ambos ZIP y Electron 31.7.7;
   - remoto `6ab267e`/`f638430`, avance rápido y que `6ab267e` sólo cambie documentación;
   - que no haya archivos sin seguimiento que el destino sobrescribiría, ni `pendiente.json` o `publicacion_pendiente.json`;
   - **custodia con 0 distintos y la excepción exacta del 9145**: ruta + SHA `8874c525…d756`, no vigente y con bloqueos permanentes. Lo hace con `verificar_preflight_p0.py` de `62176ef`, en sólo lectura, con el código del Motor instalado. El Motor de destino veta ese script con identidad activa (`ENTRADA_NO_CLASIFICADA`).
2. **En la ventana:**
   - Pausa las tareas PULL activas y espera al PULL y a los procesos del Motor.
   - **Una espera larga no es un bloqueo mientras haya avance.** Las señales son el log del ciclo, `alineacion_progreso.json`, `reintentos_cloud.jsonl` y los envíos restaurados.
   - Aborta sólo tras 15 min sin ninguna señal, o tras 90 min. En ese caso queda `ABORTADA_SIN_CAMBIOS`, se restituyen las tareas y nunca se terminan procesos.
   - Después repite las precondiciones y la custodia + 9145.
3. **Motor primero:** `git reset --keep 5e5bef1` en la rama `deploy/estable-oficina-20261125`.
4. **Compuerta del Motor, antes de tocar Desktop:**
   - `usuarios_atlas.py quien-soy` responde `SIN_SESION`, lo que prueba la puerta y la identidad;
   - el código instalado contiene la corrección de descargas;
   - `-m atlas_core.estado_confirmado --verificar` con el Motor nuevo da 0 distintos (dos intentos);
   - las huellas de datos no cambiaron.
5. **Desktop:** `consulta_python.py` y `app.asar` con copia verificada. Después, la identidad y las huellas.
6. Estado `INSTALADA` y tareas restituidas. **Desktop queda cerrado.**

Cualquier falla posterior al paso 3 recupera **`f638430` + `2E7E35FB`**. Si la recuperación falla, queda `RECUPERACION_FALLIDA` con el PULL pausado, y se repite con `Recuperar`.

## Comandos

```powershell
$k='C:\Atlas\kit-oficina-consolidada-20261210\scripts\migracion_p0\oficina_consolidada_20261210'
$z='C:\Atlas\distribucion-20261210\desktop-bc804ce-2a74d1fb.zip'; $r='C:\Atlas\distribucion-20261210\desktop-ec50547-2e7e35fb.zip'
# simular (no cambia nada; consulta Cloud en sólo lectura)
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Paquete $z -PaqueteRecuperacion $r
# instalar
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Paquete $z -PaqueteRecuperacion $r -Aplicar -Confirmo ACTUALIZAR-OFICINA-CONSOLIDADA
# revertir a f638430 + 2E7E35FB (simular, aplicar) y reintentar una recuperación fallida
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Operacion Revertir
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Operacion Revertir -Aplicar -Confirmo RECUPERAR-OFICINA-CONSOLIDADA
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Operacion Recuperar -Aplicar -Confirmo RECUPERAR-OFICINA-CONSOLIDADA
```

**Volver a `230b6af` + `04AB6DD7` no está automatizado.** Apaga la identidad en OFICINA y sólo procede como emergencia autorizada, y siempre los dos juntos. Un Desktop con acceso junto al Motor `230b6af` da `SIN_MOTOR`: nadie ingresa. Los originales quedan en la carpeta de respaldo (`original-04ab6dd7.asar`, `original-consulta_python-cdd4f0f8.py`) y en la rama `respaldo/antes-oficina-consolidada-*`.

## Después de instalar (manual, con Javier)

- Primer ciclo PULL con FIN 0 y `--verificar` con 0 distintos.
- Inicio de sesión real: la pantalla de acceso aparece porque la empresa exige identidad.
- B1, catálogos (sólo consulta), exportación PDF y credenciales recordadas.
- No crear, retirar ni modificar choferes, vehículos o cuentas.
- Comprobar el acceso directo `Atlas` (ver `docs/ACTUALIZACION_MOTOR_OFICINA_DESKTOP_1_4_5_20261119.md`).

## Validación

`validar.ps1`: **45/45** en un mundo `SOLO_DATOS_SINTETICOS`. Usa un clon del repositorio, el asar y `consulta_python.py` reales copiados en sólo lectura, los mismos ZIP y tareas `\AtlasPruebaOficinaConsolidada\` que se eliminan al final. La custodia queda fuera (`-SinCloud`). Casos:
- simulación sin cambios;
- paquete ausente o equivocado;
- `pendiente.json`;
- confirmación incorrecta;
- **PULL que sigue avanzando más de 1 min: espera e instala**;
- **PULL sin avance: aborta sin cambios** y restituye las tareas;
- destino exacto, con respaldos y rama;
- **compuerta del Motor registrada antes del reemplazo de Desktop** (identidad real del Motor nuevo);
- segunda instalación bloqueada;
- reversión simulada y aplicada a `f638430` + `2E7E35FB`;
- fallas inyectadas tras el Motor, en la compuerta (Desktop nunca se instala), tras Desktop, y falla de la propia recuperación con reintento;
- la instalación real queda intacta.

Evidencia: `evidencia/resultado_aislado.json`.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\validar.ps1" -Base C:\Atlas\pruebas\kit-oficina-consolidada-20261210\<nuevo> -Repo <repo Motor con 230b6af..6ab267e> -Paquete $z -PaqueteRecuperacion $r -Python <python 3.12>
```

La simulación real del 10/12/2026 a las 12:17 confirmó todas las precondiciones de OFICINA: Cloud v3113, 1684 archivos, 0 distintos y el 9145 exacto.
