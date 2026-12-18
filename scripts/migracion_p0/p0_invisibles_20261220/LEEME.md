# Distribución P0-20261220-A106831 · ninguna guía ingresada queda invisible (P-036)

**Autorizada solo para CASA** (Javier, 18/12/2026). OFICINA y Cloud no están autorizados.

## Qué corrige

El 18/12/2026, Javier ingresó en Desktop dos guías de Andrés Torres:

- **494024** apareció en Viajes.
- **494023** se procesó y se guardó, pero **no apareció en ninguna pantalla**.

**Causa.** El OCR leyó el transporte con un dígito menos (`000037729`). La regla P-028 descartó correctamente esa lectura, pero la guía quedó sin transporte. Desktop ya no tenía la pestaña «Sin número de transporte» y ninguna tarjeta de Revisión cubría ese caso.

La misma causa dejó invisibles otras cuatro guías históricas: 472126, 482187 (leída como 82187), 482813 y 492111.

## Qué incorpora

| Cambio | Efecto |
|---|---|
| Tarjeta `TRANSPORTE_INVALIDO` | Toda guía con transporte ausente, incompleto o inválido genera una tarjeta en Revisión. La tarjeta muestra la lectura OCR original descartada, el texto leído junto a las etiquetas y si la guía es histórica. |
| Sugerencias de asociación | La tarjeta sugiere viajes candidatos con sus señales (correlativa, chofer, patente, cliente, destino, fecha) y sus conflictos. **Nunca asocia sola.** |
| Tarjeta `LECTURA_INCONSISTENTE` | Avisa cuando dos guías correlativas tienen transportes que difieren en un dígito, o fechas contradictorias. La persona responde «es correcto» (queda registrado, sin cambiar el dato) o corrige con B1. |
| Fase PULL «visibilidad_documentos» | Cada ciclo del PULL publica las tarjetas de las guías invisibles que ya existen, sin esperar un ingreso. Usa el mismo lease y la misma cesión al operador. Escribe la bandeja solo si cambia, y una falla no corta el ciclo. |
| Ingreso Desktop | Resumen por imagen: **Correcta**, **Requiere revisión**, **Duplicada** o **Error**. Una fila con error ya no aborta el lote. Se retiró el mensaje que nombraba la pestaña inexistente «Sin número de transporte». |
| Correcciones con B1 desde la tarjeta | Se corrigen transporte, fecha, chofer y cliente con vista previa, y «sí» para confirmar. Los atajos de la tarjeta solo rellenan el texto de B1: nunca envían nada. |

**Guías históricas.** El corte del 28/10 no impide localizarlas. Reciben su tarjeta con el aviso de que son históricas. **No se incorporan solas a informes actuales ni a períodos cerrados.**

**Se conserva todo lo anterior:** F1, el actualizador protegido, P-026, P-028, el caso 377119, el lanzador corregido, la guardia de kits y el sello del par. Ninguna protección se debilita.

| Componente | Base = retorno | Destino |
|---|---|---|
| Motor | `entrega/lanzador-20261219/motor` · `ad3d28a63b83f3722749e13804634a4fcc75c8a8` | `entrega/p0-invisibles-20261220/motor` · `a1068315d24f4695139b123cb2d733262152ebe4` |
| Desktop | `16b3bf0` (ASAR `d6bfafe0…`, puente `36b58bd4…`) | `2b72f68` (ASAR `e9f14749…`, mismo puente `36b58bd4…`) |
| ZIP | `desktop-16b3bf0-d6bfafe0.zip` · `0673aed4…`, Drive `2026-12-18/` | `desktop-2b72f68-e9f14749.zip` · `f412646f…`, Drive `2026-12-20/` |

La carpeta de Drive de esta distribución es `2026-12-20`, porque `2026-12-18` y `2026-12-19` ya contienen los manifiestos de D0DEC55 y AD3D28A. La fecha de la carpeta solo identifica la distribución.

## Antes de la ventana

1. Recuperar el kit en una copia separada (rama `kit/p0-invisibles-20261220`) y comprobar que el commit coincide con el del manifiesto.
2. Bajar de Drive y cotejar los SHA-256 con `SHA256SUMS.txt`:
   - `2026-12-20/manifiesto.json`;
   - `2026-12-20/desktop-2b72f68-e9f14749.zip`;
   - `2026-12-18/desktop-16b3bf0-d6bfafe0.zip` (recuperación).
3. Comprobar la base del equipo: Motor en `ad3d28a`, `app.asar` en `D6BFAFE0` y el kit `actualizacion_lanzador_20261219.json` en INSTALADA. **Si no coincide, no seguir.**
4. Desktop cerrado, sin operaciones en curso y con el último PULL terminado con FIN 0.

## Instalación (solo CASA, con autorización)

```powershell
$p = @{
  Equipo = 'CASA'
  Paquete = '<carpeta>\desktop-2b72f68-e9f14749.zip'
  PaqueteRecuperacion = '<carpeta>\desktop-16b3bf0-d6bfafe0.zip'
  ManifiestoDistribucion = '<carpeta>\manifiesto.json'
  RaizRespaldoReportes = 'D:\Atlas-archivo\CASA'
}
.\actualizar.ps1 @p                                                # simulación: no cambia nada
.\actualizar.ps1 @p -Aplicar -Confirmo ACTUALIZAR-P0-INVISIBLES    # instalación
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
2. Instala el Motor y pasa la compuerta del Motor nuevo: identidad y las marcas de todas las correcciones, incluidas las de P-036.
3. Instala Desktop E9F14749 y sella el par.
4. **Abre Desktop por el acceso directo oficial** y comprueba lo que efectivamente se ejecutó:
   - en el registro de inicio, la línea `Actualización:` con el Motor `a106831` y el estado `SIN_VERSION_PUBLICADA`;
   - el proceso de Desktop con su ventana abierta;
   - el `app.asar` E9F14749 sin cambios durante el arranque.
5. Restituye las tareas del PULL. **Desktop queda abierto** en la pantalla de acceso.

**Si algo falla,** incluida la prueba de arranque, cierra Desktop y vuelve a la base exacta `ad3d28a + D6BFAFE0`, con el sello previo. Si la recuperación también falla, queda `RECUPERACION_FALLIDA`: el PULL sigue pausado y el acceso directo no abre Desktop.

## Revertir

```powershell
.\actualizar.ps1 -Equipo CASA -Operacion Revertir                                              # simulación
.\actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-P0-INVISIBLES
```

- La recuperación interrumpida se retoma con la misma orden y `-Operacion Recuperar`.
- Conservar:
  - `%LOCALAPPDATA%\Atlas\actualizacion_p0_invisibles_20261220.json`;
  - las carpetas `respaldo-p0-invisibles-*` y `respaldo-datos-p0-invisibles-*`;
  - la rama `respaldo/antes-p0-invisibles-*`.
- Revertir restituye el sello de AD3D28A y vuelve a la base `ad3d28a + D6BFAFE0`.
- **Revertir no toca la bandeja de Revisión ni los datos.** No se ensayó qué hace el Motor de la base con las tarjetas nuevas en su próxima reconciliación.
- **Las correcciones confirmadas con B1** quedan en el libro de correcciones: revertir el programa no las deshace.

## Después de instalar

1. **Abrir Desktop desde el acceso directo «Atlas Viajes»**. El kit ya lo hizo una vez: cerrar y volver a abrir.
2. Comprobar en `%LOCALAPPDATA%\Atlas\logs\actualizacion_inicio.log` la línea `Actualización:` con el Motor `a106831` y sin «no ejecutada».
3. Esperar un PULL con FIN 0. Su fase `visibilidad_documentos` publica las tarjetas de 494023 y de las guías históricas.
4. En Revisión, abrir la tarjeta de 494023 y comprobar:
   - la lectura OCR descartada;
   - las sugerencias;
   - la tarjeta de lectura distinta respecto de 494024.

   La decisión sobre el transporte corresponde a Javier, con el papel a la vista: la tarjeta abre el original. **El kit no corrige ningún dato.**
5. Comprobar que el caso 377119 sigue como estaba.

## Límites conocidos

- **Apertura directa.** Abrir `Atlas Viajes.exe` directamente no pasa por el lanzador ni por sus protecciones (P-035, pendiente).
- **Identidad del equipo.** La identidad real del equipo (GUID, escritor) no se puede probar en el mundo sintético.
- **B1 sin señal de proceso.** B1 todavía no informa mientras procesa una instrucción (P-037, registrado en el Diario y sin resolver en esta distribución).

## Validación aislada del kit

```powershell
.\validar.ps1 -Equipo CASA -Base C:\Atlas\pruebas\<carpeta nueva> -Repo <clon Motor con a106831 y ad3d28a> `
  -Paquete <zip nuevo> -PaqueteRecuperacion <zip base> -Python C:\Atlas\Proyecto-Atlas\.venv\Scripts\python.exe
```

Requiere Desktop real cerrado.

**Resultado del 18/12/2026:** 75/75 comprobaciones en CASA y 75/75 en OFICINA (`evidencia/validar_casa.json`, `evidencia/validar_oficina.json`), con el exe compilado y el `.lnk` abiertos por `explorer.exe`.

Es la misma validación del kit lanzador, con dos cambios propios de este salto, porque ahora el destino trae otro Desktop:

- **Manifiesto sintético.** Declara el tamaño real del ASAR nuevo, leído del paquete. El sello compara tamaño y SHA-256.
- **Ensayo de retroceso.** El retroceso de Desktop vuelve al ASAR de la base (D6BFAFE0) y luego restituye el ASAR instalado por el kit.
