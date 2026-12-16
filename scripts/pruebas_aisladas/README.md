# Pruebas aisladas del Motor (P-023)

Entorno para correr la suite del Motor en un equipo **operativo** (CASA u
OFICINA) sin tocar datos reales, y para separar fallos de entorno de defectos
reales. Sólo arnés: no cambia código de producto.

## Qué garantiza

`tests/conftest.py` y `tests/aislamiento_entorno.py`, en el proceso pytest y en
**todos** los procesos Python hijo (también `python -I`):

| Garantía | Cómo |
|---|---|
| Sin acceso a Drive (`<letra>:\Mi unidad`, `My Drive`), `AtlasTrabajo` ni perfiles reales (`%LOCALAPPDATA%\Atlas`, `%APPDATA%\atlas-viajes-desktop`) | Gancho de auditoría: lectura, escritura, listado, copia y borrado se rechazan con `PermissionError("P-023 [ARCHIVO] …")` antes de llegar al sistema |
| Sin escritura en código instalado | `--sin-escritura <carpeta>` (Motor de producción) y el Desktop instalado |
| Sin red | Sólo bucle local (127.0.0.0/8, ::1, localhost); lo demás: `P-023 [RED]` |
| Sin instalaciones | `pip install/download`, `ensurepip`, `-m venv`, `uv`, `conda`…: `P-023 [INSTALACION]`; además `PIP_NO_INDEX=1` y un índice inexistente |
| Sin credenciales | Se retiran las variables con forma de credencial (`*TOKEN*`, `*SECRET*`, `ATLAS_CLOUD_*`, `CLOUDFLARE_*`…); la cabecera lista sus **nombres** |
| Puerta de identidad | La recolección usa una raíz de sesión vacía; los hijos no autodetectan Drive (`autodetectar_raiz_drive` → `None`, igual que dentro de pytest) |
| Rutas largas | Con `LongPathsEnabled=0`, `basetemp` corto en `C:\t\apt\<corrida>\bt` (se conservan las 3 últimas corridas) |

Cada bloqueo hace **fallar** la prueba (no la omite) y queda en
`<corrida>\bloqueos.jsonl` con el id de la prueba. Al final, pytest imprime
`P-023 accesos bloqueados por el arnés: …`.

Límite: CPython no audita `os.stat`, así que comprobar si una ruta *existe*
no se intercepta (no lee contenido).

## Uso

1. Crear el venv de pruebas (una vez; no instala ni descarga nada):

   ```
   py -3.12 scripts\pruebas_aisladas\preparar_entorno.py --destino <carpeta>\venv-pruebas --venv-origen C:\Atlas\Proyecto-Atlas\.venv
   ```

   Es un venv `--without-pip` cuyo `sitecustomize` reutiliza en sólo lectura
   las dependencias del venv de origen y aplica la guardia a cada hijo.
   **Sólo para pruebas.**

2. Correr la suite (prioridad baja, JUnit y registro de bloqueos):

   ```
   <venv-pruebas>\Scripts\python.exe scripts\pruebas_aisladas\linea_base.py ejecutar --venv <venv-pruebas> --salida <evidencia> --nombre suite --sin-escritura C:\Atlas\Proyecto-Atlas
   ```

3. Clasificar, repetir los fallos y comparar con la línea base:

   ```
   ... linea_base.py clasificar --junit <evidencia>\suite.xml --bloqueos <evidencia>\suite_bloqueos.jsonl --salida <evidencia>\suite
   ... linea_base.py repetir --clasificacion <evidencia>\suite.json --venv <venv-pruebas>
   ... linea_base.py comparar --base docs\p023_entorno_pruebas_20261216\linea_base_2dfb400.json --nueva <evidencia>\suite.json
   ```

   `comparar` sale con 1 si aparece un fallo que no está en la línea base.

Se pueden correr varias sesiones a la vez en el mismo venv: la poda nunca
borra la carpeta de una sesión viva, y un hijo lanzado con un entorno propio
(sin heredar la variable) sólo adopta el puntero `<venv>\p023_sesiones\<pid>.json`
de un proceso **ancestro** suyo.

Correr `pytest` con otro intérprete sigue funcionando: el proceso pytest queda
protegido, pero la cabecera avisa `procesos hijo SIN aislar` y las pruebas de
hijos de `tests/test_p023_aislamiento_entorno.py` fallan a propósito.

## Categorías de la clasificación

`BLOQUEO_P023_*` (el arnés impidió un acceso real), `ENTORNO_IDENTIDAD`,
`ENTORNO_RUTA_LARGA`, `ENTORNO_DEPENDENCIA`, `ENTORNO_PERMISO` y
`NO_AMBIENTAL` (defecto real o prueba desactualizada). Las firmas son
textuales; `clasificacion_conocida.json` agrega la causa comprobada por la
auditoría del 16/12 sin cambiar la categoría.
