# Distribución P0-20261219-AD3D28A · corrección del arranque por el acceso directo

**Autorizada solo para CASA** (Javier, 18/12/2026). OFICINA y Cloud no están autorizados.

## Qué corrige

El 18/12/2026, `P0-20261218-D0DEC55` quedó instalada en CASA, pero el acceso directo «Atlas Viajes» no abría Desktop:

- **Causa.** El acceso directo invoca el lanzador con `-Command "& 'iniciar_atlas.ps1'"`. En esa forma, la línea `$LASTEXITCODE = -1` del lanzador creaba una variable local que ocultaba el código real de Python. El lanzador bloqueaba siempre la apertura con «Recuperación pendiente o actualizador no disponible».
- **Corrección.** El lanzador lee `$global:LASTEXITCODE`.

## Qué incorpora

| Cambio | Efecto |
|---|---|
| Lanzador corregido (`scripts/iniciar_atlas.ps1`) | El acceso directo vuelve a abrir Desktop cuando corresponde. |
| Guardia de kits | El acceso directo **no abre** Desktop si un kit de instalación quedó a medias o con recuperación fallida. Lo detecta en `%LOCALAPPDATA%\Atlas\actualizacion_*.json`: estados PREPARADA, EN_CURSO, MOTOR_VERIFICADO o RECUPERACION_FALLIDA, o un archivo ilegible. |
| Sello del par instalado | El kit registra Motor + Desktop en `%LOCALAPPDATA%\Atlas\actualizacion\version_instalada.json`. Si después cambia el Motor o el `app.asar` (un retroceso local), el acceso directo **no abre** y pide recuperación. |
| Motivo del bloqueo | El registro de inicio muestra el motivo del bloqueo, no solo el tipo de error. |
| Prueba de arranque obligatoria | La instalación termina abriendo Desktop por el **acceso directo oficial**, con el Shell de Windows, como un doble clic. Si no abre, el kit recupera la base. |
| Regla de certificación | No se certifica ningún kit nuevo sin esta prueba de arranque. |

No cambia Desktop ni los datos. Todas las correcciones de `P0-20261218-D0DEC55` se conservan:

- F1;
- el actualizador protegido;
- P-026, P-028 y el caso 377119.

Ninguna protección del actualizador se debilita.

| Componente | Base = retorno | Destino |
|---|---|---|
| Motor | `entrega/unificada-20261218/motor` · `d0dec552940de56372c19286faa3b925ea2f1075` | `entrega/lanzador-20261219/motor` · `ad3d28a63b83f3722749e13804634a4fcc75c8a8` |
| Desktop | `16b3bf074fe8baa6570927ed272e5ee13f513fcd` (ASAR `d6bfafe0…`, puente `36b58bd4…`) | sin cambios |
| ZIP | `desktop-16b3bf0-d6bfafe0.zip` · `0673aed40a280f97fbbd25f9571ae89d71f3f7c0fc6d14d42281bb3220b22f02`, Drive `2026-12-18/` | el mismo |

La carpeta de Drive de esta distribución es `2026-12-19`, porque `2026-12-18` ya contiene el `manifiesto.json` de D0DEC55. La fecha de la carpeta solo identifica la distribución. El ZIP se reutiliza desde `2026-12-18` mediante `fecha_paquete`.

## Antes de la ventana

1. Recuperar el kit en una copia separada (rama `kit/lanzador-20261219`) y comprobar que el commit coincide con el del manifiesto.
2. Bajar de Drive:
   - `2026-12-19/manifiesto.json`;
   - `2026-12-18/desktop-16b3bf0-d6bfafe0.zip`.

   Cotejar los SHA-256 con `SHA256SUMS.txt`.
3. Comprobar la base del equipo: Motor en `d0dec55`, `app.asar` en `D6BFAFE0` y el kit `actualizacion_unificada_20261218.json` en INSTALADA. **Si no coincide, no seguir.**
4. Desktop cerrado, sin operaciones en curso y con el último PULL terminado con FIN 0.

## Instalación (solo CASA, con autorización)

```powershell
$p = @{
  Equipo = 'CASA'
  Paquete = '<carpeta>\desktop-16b3bf0-d6bfafe0.zip'
  PaqueteRecuperacion = '<carpeta>\desktop-16b3bf0-d6bfafe0.zip'   # la base usa el mismo Desktop
  ManifiestoDistribucion = '<carpeta>\manifiesto.json'
  RaizRespaldoReportes = 'D:\Atlas-archivo\CASA'
}
.\actualizar.ps1 @p                                            # simulación: no cambia nada
.\actualizar.ps1 @p -Aplicar -Confirmo ACTUALIZAR-LANZADOR     # instalación
```

**La simulación comprueba, sin cambiar nada:**

- la base exacta;
- los ZIP y el manifiesto;
- las ramas remotas;
- que no haya otro kit sin cerrar;
- que el acceso directo oficial invoque el lanzador del Motor instalado;
- la custodia y el diario 9145.

**La instalación hace, en orden:**

1. Pausa las tareas del PULL y hace un respaldo verificado.
2. Instala el Motor y pasa la compuerta del Motor nuevo: identidad y las marcas de todas las correcciones, incluidas las del lanzador y del sello.
3. Instala Desktop con el mismo paquete y sella el par.
4. **Abre Desktop por el acceso directo oficial** y comprueba lo que efectivamente se ejecutó:
   - en el registro de inicio, la línea `Actualización:` con el commit del Motor que corrió (`ad3d28a`) y el estado `SIN_VERSION_PUBLICADA`;
   - el proceso de Desktop con su ventana abierta;
   - el `app.asar` D6BFAFE0 sin cambios durante el arranque.
5. Restituye las tareas del PULL. **Desktop queda abierto** en la pantalla de acceso.

**Si algo falla,** incluida la prueba de arranque, cierra Desktop y vuelve a la base exacta `d0dec55 + D6BFAFE0`, sin el sello del par nuevo. Si la recuperación también falla, queda `RECUPERACION_FALLIDA`: el PULL sigue pausado y el acceso directo no abre Desktop.

## Revertir

```powershell
.\actualizar.ps1 -Equipo CASA -Operacion Revertir                                        # simulación
.\actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-LANZADOR
```

- La recuperación interrumpida se retoma con la misma orden y `-Operacion Recuperar`.
- Conservar:
  - `%LOCALAPPDATA%\Atlas\actualizacion_lanzador_20261219.json`;
  - las carpetas `respaldo-lanzador-*` y `respaldo-datos-lanzador-*`;
  - la rama `respaldo/antes-lanzador-*`.
- Revertir retira el sello del par nuevo y vuelve a la base `d0dec55`, que **tiene el defecto del acceso directo**. Mientras tanto, Desktop solo abre ejecutando `Atlas Viajes.exe` directamente.

## Después de instalar

1. **Abrir Desktop desde el acceso directo «Atlas Viajes»**. El kit ya lo hizo una vez: cerrar y volver a abrir.
2. Comprobar en `%LOCALAPPDATA%\Atlas\logs\actualizacion_inicio.log` la línea `Actualización:` con el Motor `ad3d28a` y sin «no ejecutada».
3. Iniciar sesión y revisar Revisión (tarjetas de P-028), la corrección del caso 377119 y las funciones habituales **sin confirmar nada que no corresponda**.
4. Confirmar un PULL con FIN 0.

## Límites conocidos

- **Apertura directa.** Abrir `Atlas Viajes.exe` directamente no pasa por el lanzador ni por sus protecciones. Está registrado como pendiente de seguridad en el Diario y no se resuelve en esta distribución.
- **Identidad del equipo.** La identidad real del equipo (GUID, escritor) no se puede probar en el mundo sintético.

## Validación aislada del kit

```powershell
.\validar.ps1 -Equipo CASA -Base C:\Atlas\pruebas\<carpeta nueva> -Repo <clon Motor con ad3d28a y d0dec55> `
  -Paquete <zip> -PaqueteRecuperacion <zip> -Python C:\Atlas\Proyecto-Atlas\.venv\Scripts\python.exe
```

Requiere Desktop real cerrado.

**Resultado del 18/12/2026:** 75/75 comprobaciones en CASA y 75/75 en OFICINA (`evidencia/validar_casa.json`, `evidencia/validar_oficina.json`).

**El mundo sintético** tiene:

- un acceso directo con el mismo formato que el oficial, que invoca el lanzador con `-Command`;
- un `Atlas Viajes.exe` compilado que deja constancia de cada arranque;
- un Cloud HTTPS falso en 127.0.0.1.

**Los arranques** se hacen con `explorer.exe`.

**Además de los casos del kit anterior** (paquetes, custodia, respaldo, PULL con y sin avance, compuerta, reversión y fallas inyectadas con recuperación), comprueba:

- que el kit abre Desktop por el acceso directo y registra el Motor ejecutado;
- que una prueba de arranque fallida recupera la base;
- que la base recuperada queda sin sello del par nuevo.

**El acceso directo abre** con el par instalado, con Cloud sin descriptor y con un descriptor certificado anterior. En este último caso el estado es `NO_APLICADA`: rechaza el retroceso y abre el par vigente.

**El acceso directo no abre** con:

- un kit en EN_CURSO, PREPARADA, RECUPERACION_FALLIDA o ilegible;
- un diario del actualizador ilegible;
- un ASAR anterior;
- un Motor anterior;
- un actualizador no disponible;
- una recuperación fallida del propio kit.
