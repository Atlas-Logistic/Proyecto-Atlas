# Kit comercial CASA y OFICINA — preparación 09/12/2026

**Preparado; no ejecutado en ninguno de los equipos.** Sólo para una futura ventana autorizada, con ambos equipos coordinados y nadie operando Atlas. El kit no despliega Cloud, no cambia el mínimo de protocolo 2, no publica versiones y no opera el diario 9145 ni modifica su excepción existente.

## Versiones y respaldo privado

- Motor destino: `c23d52c4a77c9567bc96ddeff2e69841404a81e5`, rama `integracion/motor-comercial-20261207`.
- Desktop: `a2e7daf184203175514ec70171ed9c0b8f8defde`; `app.asar` SHA-256 `B10BEC00227643E8FB4190FCCE614DC6E4413EDB5ECAD44AFFD8D451FEF81571`, `app.asar.unpacked/src/consulta_python.py` SHA-256 `36B58BD4A5BFF4B2EE9C19C4C0DDB4CAE65F502B0648382CF782FC409CD90A75`.
- ZIP privado: `G:\Mi unidad\Atlas_plataforma\distribucion\desktop\2026-12-09\desktop-a2e7daf-b10bec00.zip`, SHA-256 `2E5EFDD33472CA7189DAC56E244702A158FA4DB0A45C82AE50EBB636EDE7D55A`. [Archivo en Drive](https://drive.google.com/file/d/1L1AgwPDtL-4gGbBVdXpiSmAXqCpDEloI/view). El 09/12/2026 Drive informó `not_shared` en Atlas_plataforma, distribucion, desktop, 2026-12-09 y el archivo. Se descargó nuevamente mediante Drive y se comprobó el SHA-256 indicado. Sin enlace público ni binario en GitHub.
- CASA base exacta: Motor `bf8012c490d2dafe0c54e251935b7bf6c2529a72`, asar `A47EE184CFAD6296CF13FC759E2C0824797F2D0BE6B2B34FA88E7B57434B0EF1`.
- OFICINA base exacta: Motor `230b6af181cb13ea113140e4f3d70078763c0c5c`, asar `04AB6DD77645D2D853D9E3546D51BEF39C767E57D8A66D95E380F081AABCCF61`.

Para recuperar el ZIP desde OFICINA, iniciar sesión en Drive con la cuenta autorizada que puede ver esa carpeta y copiarlo desde la ruta G: indicada o descargarlo desde el enlace a una carpeta local. Comprobar `Get-FileHash <ruta-del-zip> -Algorithm SHA256` contra el valor completo antes de usarlo. La disponibilidad y la cuenta en OFICINA deben verificarse en ese equipo; no se han comprobado desde CASA.

## Procedimiento futuro por equipo

1. Obtener la rama del kit en un worktree independiente del Motor y conservarlo para la recuperación. Comprobar que las tareas y los procesos existentes se encuentran en la situación esperada. No usar mientras otro operador o reserva mantenga PULL pausado. Asegurar respaldo privado disponible y espacio local para el ZIP, extracción y copias del asar.
2. Ejecutar una simulación con el equipo correcto y el ZIP descargado. El script comprueba la base exacta, ambas piezas del paquete, la identidad activa e idéntica en ambas raíces, el escritor conocido, el ejecutable y la rama remota Motor. También hace un `git fetch` y escribe log y archivo de bloqueo locales; no modifica Motor, Desktop ni datos.
3. Sólo en una ventana autorizada, ejecutar con `-Aplicar -Confirmo ACTUALIZAR-COMERCIAL`. Conserva el asar original, reconstruye de ser necesario el A47EE184 usando `oficina_acumulada` de `6f745f1`, conserva la pieza desempaquetada anterior, registra el estado y una rama Git local de respaldo, cierra Desktop, pausa tareas activas, espera procesos, avanza el Motor y sustituye las dos piezas verificando sus huellas. Compara huellas operacionales, usuarios y configuración antes y después. Si tiene éxito, restituye las tareas previamente activas; **Desktop queda cerrado** para la comprobación operacional posterior.
4. Revisión posterior: comprobar HEAD, huellas instaladas, estado de identidad y tarea PULL, custodia y que no se alteró la excepción 9145, sin crear operaciones de prueba. El kit no consulta Cloud ni certifica estas comprobaciones productivas; deben realizarse en la ventana autorizada.

Ejemplos, con `$k` apuntando al directorio `scripts\migracion_p0\comercial_acumulada` del worktree del kit y `$zip` al archivo descargado y verificado:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Paquete "$zip"
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Paquete "$zip" -Aplicar -Confirmo ACTUALIZAR-COMERCIAL
```

En OFICINA sustituir `CASA` por `OFICINA`. La simulación no prepara todavía el asar de recuperación: su reconstrucción y verificación ocurren antes de cerrar Desktop o modificar el Motor durante la ejecución.

## Reversión y recuperación

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo OFICINA -Operacion Revertir
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo OFICINA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-COMERCIAL
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo OFICINA -Operacion Recuperar -Aplicar -Confirmo RECUPERAR-COMERCIAL
```

Cambiar `OFICINA` por `CASA` según el equipo. Tanto reversión como recuperación usan **Motor bf8012c + Desktop A47EE184**, compatibles con identidad activa; para OFICINA no se reabre ni restaura operativamente `230b6af`. Si ocurre una falla después de comenzar, se intenta recuperar esa pareja. Si la restauración falla dentro de su fase transaccional, se registra `RECUPERACION_FALLIDA`; un fallo previo puede conservar el estado anterior. Se deja Desktop cerrado y se intenta mantener deshabilitadas las tareas que estaban activas; corregir la causa y ejecutar `Recuperar`. No abrir Atlas hasta verificar la recuperación. Si Windows deniega cerrar Desktop o deshabilitar una tarea, la intervención se detiene y el operador debe resolverlo: el script no puede imponer permisos del sistema ni impedir lanzamientos externos manuales o automáticos.

Los respaldos y estado se guardan en `%LOCALAPPDATA%\Atlas\respaldo-comercial-*` y `actualizacion_comercial_20261209.json`. No borrar estos elementos antes de terminar la revisión; el estado existente bloquea una segunda actualización. El ZIP de distribución no lleva credenciales ni datos de empresas.

## Validación aislada del mecanismo

`validar.ps1` crea dos repositorios y raíces sintéticos, una tarea PULL sintética activa y otra deshabilitada en `\AtlasPruebaComercial\`, usa el mismo ZIP, y elimina esas tareas al terminar. Resultado final: **42/42** comprobaciones aprobadas. Comprueba actualización y reversión en CASA y OFICINA, fallas tras Motor y tras Desktop, falla de recuperación, tarea activa pausada durante la falla, reintento de recuperación, huellas, identidad sintética y restauración de los estados de tareas. No se ejecutan pruebas funcionales B1 o Mobile ni se conecta a Cloud. El resultado y el registro completos se conservan en `C:/Atlas/pruebas/kit-comercial-20261209/`.

## Cierre técnico (09/12/2026, Claude Code tras traspaso de Codex)

- Las 42/42 comprobaciones corresponden al código final: la corrida que produjo `evidencia/resultado_aislado.json` (registro `C:/Atlas/pruebas/kit-comercial-20261209/ensayo-cierre.log`, 09:29:54–09:30:55) comenzó después de la última modificación de `actualizar.ps1` (09:29:42) y `validar.ps1` (09:29:46); después sólo cambió este `LEEME.md`. No se repitieron pruebas. Tras la validación no quedan tareas `\AtlasPruebaComercial\` ni estado comercial en el perfil real.
- Respaldo privado reverificado: Drive informa visibilidad `PRIVATE`, único permiso del propietario, 8 867 873 bytes; SHA-256 del archivo en `G:` idéntico al indicado.
- Precondiciones vigentes al cierre: `integracion/motor-comercial-20261207` remoto = `c23d52c`, `integracion/desktop-comercial-20261209` remoto = `a2e7daf`; CASA instalada en Motor `bf8012c` + asar `A47EE184` (OFICINA no comprobada desde CASA).

### Comandos exactos por equipo

El kit debe ejecutarse desde un clon propio, fuera del Motor (el script mueve el Motor). Usar PowerShell, con Atlas cerrado y sin operadores:

```powershell
# 1. Kit (ambos equipos)
git clone --branch kit/actualizacion-comercial-20261209 --single-branch https://github.com/Atlas-Logistic/Proyecto-Atlas.git C:\Atlas\kit-comercial-20261209
git -C C:\Atlas\kit-comercial-20261209 log -1 --format=%H   # debe ser el commit de cierre de esta rama
$k = 'C:\Atlas\kit-comercial-20261209\scripts\migracion_p0\comercial_acumulada'

# 2. Paquete (ambos equipos): copiar desde Drive y verificar la huella completa
New-Item -ItemType Directory -Force C:\Atlas\distribucion-20261209 | Out-Null
Copy-Item 'G:\Mi unidad\Atlas_plataforma\distribucion\desktop\2026-12-09\desktop-a2e7daf-b10bec00.zip' C:\Atlas\distribucion-20261209\
$zip = 'C:\Atlas\distribucion-20261209\desktop-a2e7daf-b10bec00.zip'
(Get-FileHash $zip -Algorithm SHA256).Hash -eq '2E5EFDD33472CA7189DAC56E244702A158FA4DB0A45C82AE50EBB636EDE7D55A'   # debe decir True
```

CASA (base Motor `bf8012c` + asar `A47EE184`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Paquete "$zip"
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Paquete "$zip" -Aplicar -Confirmo ACTUALIZAR-COMERCIAL
# Reversión (simular, luego aplicar) y recuperación tras falla:
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-COMERCIAL
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Recuperar -Aplicar -Confirmo RECUPERAR-COMERCIAL
```

OFICINA (base Motor `230b6af` + asar `04AB6DD7`; reversión a `bf8012c` + `A47EE184`, nunca a `230b6af`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo OFICINA -Paquete "$zip"
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo OFICINA -Paquete "$zip" -Aplicar -Confirmo ACTUALIZAR-COMERCIAL
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo OFICINA -Operacion Revertir
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo OFICINA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-COMERCIAL
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo OFICINA -Operacion Recuperar -Aplicar -Confirmo RECUPERAR-COMERCIAL
```

Revertir y Recuperar exigen el estado `%LOCALAPPDATA%\Atlas\actualizacion_comercial_20261209.json` creado por la actualización en ese mismo equipo. La simulación exige el registro de identidad MBT activo e idéntico en ambas raíces del equipo; si se detiene por esto u otra precondición, no continuar. Atlas queda cerrado después de cada operación hasta la revisión posterior del punto 4.
