# P-026 fase 2 + P-028 · CASA y OFICINA · 17 de diciembre de 2026

**No instalar sin la autorización expresa de Javier para cada equipo.** Este kit fue validado sólo en mundos sintéticos (50/50 comprobaciones en CASA y 50/50 en OFICINA). Nunca se ejecutó con `-Aplicar` sobre una instalación real.

## Qué instala

| Componente | Base actual = retorno | Destino |
|---|---|---|
| Motor | `integracion/p0-ruta-20261215` · `2dfb400c1322c0965b1ea2960d266814051e0843` | `entrega/p028-20261217/motor` · `5f884870bf8b083cd459bacf161f81469f7c7ba7` |
| Desktop | `95d47b748b43c536e1294a7344f815f501dee263` | `entrega/p028-20261217/desktop` · `da177e7b16502f8fa343064077749936bcc94e17` |
| `resources/app.asar` | `a9a0342e340fdd5873f30b619022017412d7fdf77bbe1a92d132ef28c3695922` | `9522512fef99286f56ca957551b21927e28ef60cbdd7581d923c515580051b8f` |
| `consulta_python.py` | `36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75` | sin cambios |
| ZIP | `desktop-95d47b7-a9a0342e.zip` · `e9cb52a7f44795d09b6b310b301f22700c21026e9cf7014141d81ebd2fedb042` | `desktop-da177e7-9522512f.zip` · `5e5f862682edaebdf602a3bf06694ddc718be92fedb8b059d53db84331c47f8e` |

- **Una base para los dos equipos.** CASA (desde el 15/12) y OFICINA JAVO (desde el 16/12) tienen la misma pareja, así que el mismo kit sirve para ambos y `-Equipo` elige el control de identidad.
- **CASA** se identifica por el GUID y el escritor `pc-b7804417…`.
- **OFICINA** sólo en el equipo `JAVO`, con el escritor `pc-13570755…`.
- **El Motor avanza en línea recta:** 2dfb400 → 5f88487, sin dependencias Python nuevas.

## Dónde está cada cosa (nada exclusivo de un equipo)

- **Kit.** GitHub `Atlas-Logistic/Proyecto-Atlas`, rama `kit/p028-20261217` (ver el commit en el manifiesto). Dependencias del mismo commit:
  - `scripts/migracion_p0/oficina_acumulada/comun_oficina.ps1`;
  - `scripts/migracion_p0/oficina_acumulada/manifiesto.json`;
  - `scripts/migracion_p0/p028_20261217/respaldar.ps1`.
- **Paquetes.** Drive, `Mi unidad/Atlas_plataforma/distribucion/desktop/2026-12-17/`: el ZIP de destino, `manifiesto.json` y `SHA256SUMS.txt`. El ZIP de retorno sigue en su carpeta original, `2026-12-15/`, sin cambios. Copia de respaldo de todos en el release `p028-20261217` de `Atlas-Logistic/Atlas-Viajes-Desktop`.
- **Motor.** Se obtiene con `git fetch` desde GitHub (rama `entrega/p028-20261217/motor`). Como respaldo, `motor-2dfb400-5f88487.bundle` en las mismas carpetas (`git bundle verify` exige tener 2dfb400, que ambos equipos tienen).
- **Respaldo de reportes** (`-RaizRespaldoReportes`): cualquier carpeta en un disco local, fuera de las raíces de Atlas. En CASA, la habitual `D:\Atlas-archivo\CASA`. En OFICINA, por ejemplo `C:\Atlas-archivo\OFICINA`, creada antes. No hace falta un disco externo.

## Antes de la ventana

1. Recuperar el kit en una copia separada:

   ```powershell
   git clone --branch kit/p028-20261217 https://github.com/Atlas-Logistic/Proyecto-Atlas.git C:\Atlas\kit-p028-20261217
   ```

   Comprobar que el commit coincide con el del manifiesto.
2. Bajar de Drive `desktop-da177e7-9522512f.zip` (carpeta `2026-12-17`) y `desktop-95d47b7-a9a0342e.zip` (carpeta `2026-12-15`). Cotejar los SHA-256 con `SHA256SUMS.txt` y con esta tabla:

   ```powershell
   Get-FileHash .\desktop-da177e7-9522512f.zip, .\desktop-95d47b7-a9a0342e.zip
   ```

3. Comprobar la base del equipo: Motor en 2dfb400 y `app.asar` en A9A0342E. Si no coincide, **no seguir**: el kit no admite otra base.

## Instalación (sólo con autorización)

Desde `C:\Atlas\kit-p028-20261217\scripts\migracion_p0\p028_20261217`, con Desktop cerrado normalmente, sin operaciones en curso y tras un ciclo PULL con FIN 0:

```powershell
$p = @{
  Equipo = 'CASA'   # u 'OFICINA' en JAVO
  Paquete = 'C:\Atlas\distribucion-20261217\desktop-da177e7-9522512f.zip'
  PaqueteRecuperacion = 'C:\Atlas\distribucion-20261215\desktop-95d47b7-a9a0342e.zip'
  RaizRespaldoReportes = 'D:\Atlas-archivo\CASA'   # en OFICINA: carpeta local propia
}
.\actualizar.ps1 @p                                        # simulación: no cambia nada
.\actualizar.ps1 @p -Aplicar -Confirmo ACTUALIZAR-P028     # instalación
```

**Qué comprueba y hace el kit, en orden:**

1. Base exacta, huellas de los dos ZIP y ramas remotas.
2. Último PULL con FIN 0, sin `pendiente.json` y custodia oficial con 0 distintos.
3. **Único diario abierto: el 9145, exacto y permanente.** Si apareciera otro diario abierto, el kit se detiene sin cambiar nada.
4. Pausa las tareas del PULL y espera a que se detengan. Una espera con avance no se cuenta como bloqueo.
5. Respaldo verificado de los datos y los reportes.
6. Motor → compuerta del Motor nuevo:
   - identidad `quien-soy` → SIN_SESION;
   - marcas de P-026 y P-028 presentes;
   - custodia con 0 distintos.
7. Recién entonces Desktop. Después restituye las tareas y deja Desktop cerrado.

**Si algo falla:** vuelve solo a 2dfb400 + A9A0342E. Si también fallara esa recuperación, queda `RECUPERACION_FALLIDA` con el PULL pausado y Desktop cerrado.

## Reversión manual

```powershell
.\actualizar.ps1 -Equipo CASA -Operacion Revertir                                   # simulación
.\actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-P028
```

- **Si la recuperación quedó interrumpida,** usar la misma orden con `-Operacion Recuperar`.
- **Qué conservar:** `%LOCALAPPDATA%\Atlas\actualizacion_p028_20261217.json`, las carpetas `respaldo-p028-*` y `respaldo-datos-p028-*`, y la rama local `respaldo/antes-p028-*`.
- **No restaurar el dataset** sobre cambios legítimos posteriores. La reversión devuelve el código, no los datos.

## Después de instalar (por equipo, por separado)

1. Abrir Desktop y comprobar el acceso.
2. En Revisión, ver una tarjeta de ruta con su bloqueo, el mapa y «Ver guía original», **sin confirmar nada**.
3. Confirmar un PULL con FIN 0 y custodia con 0 distintos.
4. Registrar el equipo, la hora, las huellas instaladas y el resultado.

**No dar por validado un equipo a partir del otro.**

## Validación aislada del kit

`validar.ps1` arma un mundo sintético en `C:\Atlas\pruebas\…`. Usa tareas programadas de prueba en `\AtlasPruebaP028\` y lee la instalación real sólo como insumo.

```powershell
.\validar.ps1 -Equipo CASA -Base C:\Atlas\pruebas\validar-kit-p028-casa -Repo C:\Atlas\Proyecto-Atlas `
  -Paquete <zip destino> -PaqueteRecuperacion <zip retorno> -Python C:\Atlas\Proyecto-Atlas\.venv\Scripts\python.exe
```

**Resultado del 17/12:** 50/50 en CASA y 50/50 en OFICINA. Cubre:

- simulación sin cambios;
- paquete ausente o equivocado;
- custodia pendiente;
- confirmación incorrecta;
- respaldo bloqueado o solapado;
- PULL con avance y PULL sin avance;
- compuerta del Motor antes de Desktop;
- reversión;
- cuatro fallas inyectadas con su recuperación;
- instalación real intacta.

**Límite.** El control de identidad real del equipo (GUID, escritor y `JAVO`) no se puede probar en un mundo sintético. Respecto del kit de origen se corrigió un defecto latente: `$EscritorOficina` se asignaba después de compararlo, lo que habría detenido toda instalación en OFICINA.

## Construcción reproducible

En `herramientas/`:

- **`construir_asar.py`.** Parte del `app.asar` A9A0342E certificado y sustituye sólo los 4 archivos que cambian entre 95d47b7 y da177e7 (`src/atlas_viajes.html`, `src/decisiones_pendientes_ui.js`, `src/network_policy.js` y el nuevo `src/revision_ruta_ui.js`), tomados de `git show da177e7:<ruta>` con fin de línea CRLF, como en la base.
  - Sin cambios reproduce A9A0342E byte a byte.
  - Previamente se comprobó que A9A0342E es exactamente 95d47b7: 92 archivos iguales. La única diferencia es `package.json`, que electron-builder reescribe.
- **`derivar_kit.py`.** Genera este kit desde `ruta_20261215` (d768dcb) con sustituciones explícitas y rechaza cualquier identificador viejo que quede.
- **`humo/`.** Prueba de humo aislada en Electron 31.7.7. Carga `atlas_viajes.html` desde dentro del asar candidato con un `atlasAPI` simulado, sin datos ni red. El candidato da los mismos mensajes de consola que la base, carga el módulo P-028 y muestra la tarjeta con la propuesta de dirección. La política de enlaces de `network_policy.js` (desde el asar) sólo admite `https://www.google.com/maps/`.
