# OFICINA: actualización acumulada hasta la identidad MBT (Motor bf8012c + Desktop A47EE184)

Procedimiento único para llevar OFICINA desde su última versión verificada hasta lo
que CASA tiene instalado desde el 04/12/2026 14:09. La autenticación obligatoria
queda **desactivada**: Atlas abre igual que hoy, sin pedir usuario.

## De dónde parte OFICINA

OFICINA ya está migrada al P0. La migración se hizo el 02/12/2026 a las 20:38
(commit `62176ef`, rama `fix/kit-oficina-excepcion-9145-20261202`), con la
excepción controlada del diario 9145:

- Motor `230b6af` en `Proyecto-Atlas-Estable`, que es el repositorio indicado en
  `desktop_operacion.json`;
- raíz de trabajo `C:\AtlasTrabajo\Atlas`, con G: como raíz publicada;
- `app.asar` 04AB6DD7;
- escritor `pc-13570755-a42a-4f32-9e7e-de9ede1f3a7b`.

Este kit **no repite la migración**. Si el equipo no está migrado (no existe
`raiz_publicada.json`), se detiene sin hacer nada.

> El informe de instalación de CASA del 04/12 decía que OFICINA debía migrarse
> primero y que seguía bloqueada por el diario 9145. Eso no era cierto: la
> migración del 02/12 consta en la rama citada, pero no en la coordinación
> compartida. Además, el kit `kit/oficina-mbt-identidad-20261204` (`2ca2035`)
> **no sirve para OFICINA**:
>
> - sólo admite los `app.asar` BECDFEC4 y A6CE4580, y OFICINA tiene 04AB6DD7;
> - supone el Python de `C:\Atlas\Proyecto-Atlas`.
>
> Se reemplaza por este.

## Qué incluye (todo lo instalado en CASA entre el 03 y el 04/12)

| Paso en CASA | Motor | Desktop (`app.asar`) |
|---|---|---|
| OFICINA hoy | `230b6af`: atomicidad B1 sobre `a14b094` | 04AB6DD7 (`df842c9` + MBT `4d57770`) |
| Consolidada 03/12 | `2207cb5`: RUT de chofer y cliente desde la ficha (`bf6551e`), menos procesamiento redundante en correcciones (`827fb91`), informe más rápido (`37460d6`) | A6CE4580 (`7294c3a`): RUT en la ficha, exportación MBT restituida, **sin electron-updater** |
| RUT confirmado 04/12 | `dcb6dbd`: la corrección de identidad del chofer se ve en el viaje | — |
| P1 ficha y materiales 04/12 | `1aacffa`: ficha y materiales extensos | BECDFEC4 (`1c3c613`) |
| Identidad MBT 04/12 | `bf8012c`: identidad empresarial, **inactiva**, más el asistente `activacion_identidad_mbt` | **A47EE184** (`73ecef4`): pantalla de acceso, que sólo aparece si Javier activa la identidad |

- **Motor:** avance rápido `230b6af` → `bf8012c` (rama `integracion/casa-mbt-identidad-20261204`).
  - Sin dependencias nuevas.
  - Sin cambios en el lanzador ni en las tareas.
- **Desktop:** el `app.asar` resultante es **byte a byte el de CASA** (SHA-256 `A47EE184…`).
  - No se puede armar con un parche, porque desde 04AB6DD7 desaparecen 245 archivos (electron-updater y sus dependencias).
  - El kit lleva el plano exacto de A47EE184 y los 30 contenidos que OFICINA no tiene.
  - `reconstruir_asar.py` toma cada archivo por su SHA-256, del `app.asar` instalado o del kit, y comprueba el resultado completo.
  - Admite 04AB6DD7, A6CE4580 o BECDFEC4; cualquier otro, lo rechaza sin tocar nada.
- **El aviso «Hay una actualización disponible · Reiniciar ahora» desaparece**: el Desktop nuevo no trae electron-updater. Hasta actualizar, sigue sin pulsarse.

## Antes de empezar (en OFICINA)

- Nadie está operando Atlas en OFICINA. El script cierra Atlas Viajes si está abierto.
- No ejecutar en CASA: el script lo detecta y se niega.
- Conexión a GitHub, para leer el kit y verificar la rama del Motor.

## Procedimiento

Todo en PowerShell, en OFICINA. Primero se crea un worktree del kit desde el
repositorio del Motor de este equipo:

```powershell
$repo = (Get-Content "$env:LOCALAPPDATA\Atlas\desktop_operacion.json" -Raw | ConvertFrom-Json).proyecto
git -C $repo fetch origin kit/oficina-acumulada-mbt-identidad-20261204 integracion/casa-mbt-identidad-20261204
git -C $repo worktree add --detach C:\Atlas\actualizacion-oficina origin/kit/oficina-acumulada-mbt-identidad-20261204
$k = 'C:\Atlas\actualizacion-oficina\scripts\migracion_p0\oficina_acumulada'
```

1. **Estado actual** (sólo lectura).

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "$k\verificar_oficina.ps1"
   ```

   Debe decir `Motor … = base 230b6af` y `app.asar 04AB6DD7`. Si muestra otra cosa, detenerse y pedir revisión.

2. **Simulación** (no cambia nada).

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar_oficina.ps1" -EscritorEsperado pc-13570755-a42a-4f32-9e7e-de9ede1f3a7b
   ```

   Hace las comprobaciones previas y además arma y comprueba el `app.asar` candidato. Debe terminar con:

   - `Candidato reconstruido y verificado: A47EE184`;
   - `SIMULACION terminada`.

3. **Aplicar**.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar_oficina.ps1" -EscritorEsperado pc-13570755-a42a-4f32-9e7e-de9ede1f3a7b -Aplicar -Confirmo ACTUALIZAR-OFICINA-MBT-IDENTIDAD
   ```

   Hace lo siguiente, en orden:

   1. Guarda el estado en `%LOCALAPPDATA%\Atlas\actualizacion_oficina_mbt_identidad.json` y crea la rama local `respaldo/antes-oficina-mbt-identidad-<fecha>`. `230b6af` también está en el remoto.
   2. Cierra Atlas Viajes.
   3. Espera a que termine el PULL en curso y pausa las tareas de Atlas.
   4. Espera a que no quede ningún proceso del Motor.
   5. Toma las huellas de los datos de la raíz de trabajo y de los registros de usuarios.
   6. Avanza el Motor a `bf8012c`. Las notas locales sin commit de `COORDINACION.md` se conservan al final.
   7. Prueba los imports.
   8. Respalda `resources\app.asar` en `app.asar.antes-mbt-identidad-<fecha>` e instala A47EE184.
   9. Comprueba que los datos no cambiaron.
   10. Reactiva las tareas.

   **Ante cualquier falla en esos pasos, deja el Motor y `app.asar` anteriores y reactiva las tareas.**

   Después verifica, sólo en lectura:

   - abre Atlas con depuración local (127.0.0.1:9555) y comprueba que no pide usuario, que hay viajes y que está en modo operación;
   - consulta B1, Revisión, el Excel en memoria y la vista previa del PDF (abre y cierra, sin descargar);
   - cierra esa sesión y reabre Atlas normal;
   - estado del asistente: `exigir_identidad: false` y `desktop_instalado_admite_acceso: true`;
   - custodia de G: y de la raíz de trabajo;
   - primer ciclo PULL.

   Código 0: todo bien. Código 2: quedó instalado pero alguna verificación pide revisión; ver el log que indica.

4. **Comprobar** (sólo lectura). Repetir el paso 1: debe decir `OFICINA en Motor bf8012c + app.asar A47EE184`.

5. Conservar `C:\Atlas\actualizacion-oficina` hasta estar conforme, porque la reversión usa el kit. Después:

   ```powershell
   git -C $repo worktree remove C:\Atlas\actualizacion-oficina
   ```

## Revertir

Con el mismo worktree:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\revertir_oficina.ps1"                                                  # simulación
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\revertir_oficina.ps1" -Confirmo REVERTIR-OFICINA-MBT-IDENTIDAD          # Motor y Desktop
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\revertir_oficina.ps1" -Confirmo REVERTIR-OFICINA-MBT-IDENTIDAD -SoloDesktop
```

- Vuelve a `230b6af` y a 04AB6DD7, que sale del respaldo `app.asar.antes-mbt-identidad-<fecha>`.
- Pausa y reactiva el PULL.
- Comprueba que los datos no cambian.
- Conserva las notas locales de `COORDINACION.md`.
- **Se niega si la identidad ya está activa**: el Motor anterior no la conoce y dejaría entrar sin usuario. En ese caso, primero hay que desactivarla con el asistente.

## Lo que este kit NO hace

- No migra al P0 ni vuelve a copiar la raíz de trabajo.
- No crea usuarios ni contraseñas, no activa la identidad y no pide contraseñas.
- No toca el diario 9145: sigue abierto en revisión permanente, como aviso, y no bloquea. Tampoco toca la guía 485469.
- No activa el protocolo 3 ni publica versiones.
- No modifica datos operacionales, cuentas Mobile ni el Worker.

## Después: activar la identidad (Javier, desde CASA)

Sólo cuando ambas PCs estén en `bf8012c` + A47EE184:

1. Javier abre en **CASA** el acceso «Atlas - Identidad MBT (contrasenas)», que ejecuta `activacion_identidad_mbt.cmd`.
2. Sigue el orden `2) preparar` → verificar en OFICINA → `activar` (ver `docs/ACTIVACION_IDENTIDAD_MBT.md`).

Ese acceso directo llega a OFICINA por OneDrive, pero apunta a `C:\Atlas\Proyecto-Atlas`, que es la ruta de CASA: en OFICINA no se usa.

## Validación previa (CASA, aislada)

El arnés `pruebas/validar_aislado.ps1` simula una OFICINA completa:

- clon del Motor en `230b6af`, con notas locales en `COORDINACION.md` y un «origin» local;
- copia del Desktop instalado con 04AB6DD7;
- copias de los datos marcadas `SOLO_DATOS_SINTETICOS`, con raíz publicada y raíz de trabajo;
- una tarea ficticia en `\AtlasPruebaOficina\`;
- sin token ni red.

Recorre:

- reconstrucción desde las tres entradas;
- rechazos: entrada no admitida y kit alterado;
- simulación y frase de confirmación;
- guardas: CASA, identidad activa, escritor y cambios sin commit;
- tres fallas con restauración automática;
- actualización completa con verificación de Desktop por CDP y primer ciclo de la tarea;
- repetición, `verificar_oficina.ps1` y reversión (sólo Desktop y completa);
- reaplicación;
- comprobación de que producción queda intacta.

El resultado está en COORDINACION.md.
