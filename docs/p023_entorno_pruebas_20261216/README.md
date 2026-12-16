# P-023 · Aislamiento y estabilización del entorno de pruebas del Motor

- **Fecha:** 16/12/2026.
- **Autor:** Claude Code en CASA, a pedido de Javier.
- **Rama:** `test/p023-aislamiento-entorno-pruebas-20261216`, sobre Motor `2dfb400` más los documentos de la auditoría integral (`2b0785a`).
- **Alcance:** sólo el arnés de pruebas. No cambia código de producto, no corrige funcionalidades ni se instala.

## 1. Problema de partida (auditoría del 16/12)

La suite completa de `2dfb400` daba **244 fallidas y 8.882 aprobadas en 43 min 35 s** (en OFICINA). Unas 141 fallas eran de entorno y ocultaban los defectos reales (riesgo R5):

- **Identidad (124).** Los procesos hijo de las pruebas resolvían `G:\Mi unidad\Atlas`, leían el registro de identidad real (`exigir_identidad`) y salían con código 77.
- **Rutas largas (11, más ~28 lotes B1).** El temporal de pytest más el perfil aislado superaban los 260 caracteres con `LongPathsEnabled=0`.
- **Paddle/pip (6).** Algunas pruebas lanzaban un `pip install paddlepaddle` real. Una corrida quedaba colgada esperando la red.

## 2. Qué se cambió

| Archivo | Cambio |
|---|---|
| `tests/aislamiento_entorno.py` (nuevo) | Guardia por ganchos de auditoría, compartida por pytest y por los hijos |
| `tests/conftest.py` | Sesión aislada: credenciales retiradas, pip sin índice, raíz de sesión vacía para la recolección, `basetemp` corto, guardia, configuración para los hijos. El entorno real ya no se restaura al terminar |
| `scripts/pruebas_aisladas/preparar_entorno.py` (nuevo) | Crea el venv de pruebas (`--without-pip`) con un `sitecustomize` que aísla a cada hijo, también con `python -I` |
| `scripts/pruebas_aisladas/linea_base.py` (nuevo) | `ejecutar` · `clasificar` · `repetir` · `comparar` |
| `scripts/pruebas_aisladas/clasificacion_conocida.json` (nuevo) | Causas ya comprobadas por la auditoría (clases C, D, E, F) |
| `tests/test_p023_aislamiento_entorno.py` (nuevo) | Pruebas del arnés en proceso y en hijos |
| `tests/test_aislamiento_perfil_atlas.py` | Ver §5 |

Guía de uso: [`scripts/pruebas_aisladas/README.md`](../../scripts/pruebas_aisladas/README.md).

### Garantías

1. **Sin acceso** (lectura, escritura, listado, copia ni borrado) a:
   - las carpetas de Drive (`<letra>:\Mi unidad`, `My Drive`);
   - las raíces `<letra>:\AtlasTrabajo`;
   - `%LOCALAPPDATA%\Atlas` y `%APPDATA%\atlas-viajes-desktop` reales;
   - cualquier `ATLAS_DATA_DIR`, `ATLAS_CATALOGOS_DIR` o `ATLAS_RAIZ_MBT` heredado del shell.
2. **Sin escritura** en el Motor instalado (`--sin-escritura`) ni en el Desktop instalado.
3. **Sin red** salvo la de bucle local.
4. **Sin instalaciones:** `pip install/download`, `ensurepip`, `-m venv`, `uv`, `conda`, etc. Además, `PIP_NO_INDEX=1`.
5. **Sin credenciales:** se retiran `*TOKEN*`, `*SECRET*`, `*PASSWORD*`, `*CLAVE*`, `*API_KEY*`, `ATLAS_CLOUD_*`, `CLOUDFLARE_*`, etc. Sólo se registran sus nombres.
6. **Puerta de identidad:**
   - `atlas_core` se importa al configurar la sesión, con una raíz vacía;
   - en los hijos, `autodetectar_raiz_drive` devuelve `None`, igual que lo que `conftest` ya hacía dentro de pytest.
7. **Rutas largas:** con `LongPathsEnabled=0`, `basetemp` en `C:\t\apt\<corrida>\bt`.
8. **Falla cerrado:** un hijo con la configuración ilegible termina con código 70 y no corre sin guardia.

Cada bloqueo **hace fallar** la prueba con `PermissionError("P-023 [TIPO] …")` y queda en un registro JSONL con el id de la prueba. Nada se omite.

## 3. Resultados

### 3.1 Regresión dirigida de 85 archivos (la de los 26 fallos)

| | Auditoría (`2dfb400`) | P-023 |
|---|---:|---:|
| Fallidas | 26 | **10** |
| Duración | 12 min 38 s | 3 min 12 s |

- Los 10 restantes son exactamente los no ambientales de la auditoría: clase C (7), clase D (2, P-021 y P-022) y clase E (1, P-020).
- Se resolvieron los 6 de identidad, los 9 de ruta larga y el e2e Mobile de Paddle (clase F).
- La corrida incluyó también las pruebas del arnés. Una de ellas, `test_aislamiento_perfil_atlas`, falló en esa corrida por un defecto del propio arnés, que se corrigió después (§5).

### 3.2 Suite completa

| | Auditoría (`2dfb400`, OFICINA) | P-023 *suite3* (línea base) | P-023 *suite4* (repetición independiente) |
|---|---:|---:|---:|
| Fallidas | 244 | **54** | **54** |
| Errores de recolección | 0 | 1 | 1 |
| Aprobadas | 8.882 | 9.079 | 9.082 (+3 pruebas nuevas del arnés, §5.7–5.8) |
| Omitidas | — | 3 | 3 |
| Duración | 43 min 35 s | 20 min 20 s | 19 min 54 s |

- **Clasificación de los 55 casos** ([`linea_base_2dfb400.md`](linea_base_2dfb400.md)):
  - **50 `NO_AMBIENTAL`:** defectos reales o pruebas desactualizadas. 10 tienen causa comprobada por la auditoría (clases C, D y E: P-017, P-020, P-021, P-022); el resto queda para P-017.
  - **5 `BLOQUEO_P023_ARCHIVO`:** pruebas que leen o copian datos operativos reales de G: (§4).
  - **0** de identidad, ruta larga, dependencia o permiso.
- **Reproducibilidad.**
  - Cada uno de los 55 se repitió aislado: 54 se reproducen; 1 es intermitente, `test_trazabilidad_ocr::test_traza_no_cambia_campos_finales_extraidos` (ya intermitente antes de P-023, en la base y en ramas: depende del tic del reloj).
  - La *suite4*, corrida completa independiente con el arnés final, da **exactamente el mismo conjunto de 55 casos con las mismas categorías** (`linea_base.py comparar`: 0 nuevos, 0 resueltos, 0 cambios de categoría) y los mismos bloqueos (RED 257, ARCHIVO 15, INSTALACION 5).
- **Frente a la auditoría:** de los 244 ya no fallan 193 (según las clases de la auditoría: A 123, Z 54 sin causa individual comprobada, B 11, F 5); su desaparición con sólo aislar el entorno indica causa ambiental, pero no se comprobó una por una. Los 51 restantes siguen fallando. Los 4 casos que no estaban en la auditoría son: el error de recolección del e2e y las dos pruebas de «regresión real» que copiaban el dataset de G: (ahora bloqueadas, visibles a propósito), más la intermitente de trazabilidad OCR. Ninguno es un defecto nuevo del producto.

### 3.3 Qué intentaban hacer las pruebas (accesos bloqueados)

En la corrida definitiva (*suite3*), sobre 9.137 pruebas (detalle en [`resumen_bloqueos.md`](resumen_bloqueos.md)):

- **RED: 257 intentos.**
  - 249 a `nominatim.openstreetmap.org`, el geocodificador público de OpenStreetMap, desde 51 pruebas de origen, destino y ruta. **Antes de P-023 la suite hacía geocodificación real por Internet.** Esas pruebas pasan igual con la red bloqueada porque caen a su respaldo.
  - 3 a `github.com`, desde el e2e Mobile (descarga de modelos).
  - 1 a `cloud.test` (`test_lease_multiequipo`, que falla por otra razón: §5.6).
  - 4 de las pruebas del arnés (destinos `.invalid` y `192.0.2.1`).
- **INSTALACION: 5.** La creación del runtime Paddle (`-m venv …\runtime\paddleocr`) en `test_mobile_guias_v1::test_e2e_http_real…` y en `test_expediente_digital_desktop::test_escritor_custodia_el_original` (las dos pasan con EasyOCR), más las del arnés.
- **ARCHIVO: 15.**
  - 1 fuera de toda prueba: la recolección de `test_consultas_atlas_e2e.py` lee `estado_operacion.json` de G:. **Ninguna lectura al cerrar el proceso** (la de §5.2 ya no ocurre).
  - 4 de las pruebas de «regresión real» (§4): 2 `open` y 2 `_winapi.CopyFile2` sobre `analisis_completo_guias.csv`.
  - 1 de `test_perfil.py::test_rutas_absolutas_no_pueden_tocar_configuracion_heredada`, dentro de la pytest anidada de `test_aislamiento_perfil_atlas` sobre un perfil «real» **simulado** en el temporal: es el comportamiento que esa prueba exige.
  - 9 de las pruebas del arnés.

## 4. Pruebas que dependen de datos operativos reales

Por diseño, estas pruebas leen `G:\Mi unidad\Atlas`. Con P-023 ya no pueden hacerlo. No se modificaron: su decisión (fixture sintética, o validación operativa explícita fuera de la suite) queda para P-017.

| Prueba | Qué lee | Resultado con P-023 |
|---|---|---|
| `test_consultas_atlas_e2e.py` (6 pruebas) | `estado_operacion.json` y `viajes.csv` reales, **al recolectar** | ERROR de recolección (`BLOQUEO_P023_ARCHIVO`) |
| `test_r2_coherencia_revision_accionable.py::test_regresion_real_lote_post_limpieza…` y `::test_regresion_real_viaje_170_493…` | `analisis_completo_guias.csv` real | Fallan (`BLOQUEO_P023_ARCHIVO`) |
| `test_origen_v3_categoria_sin_candidato.py::test_regresion_real_lote_2…` | Copia el dataset real con `shutil.copy2` y lee los catálogos reales | Fallan (`BLOQUEO_P023_ARCHIVO`, `_winapi.CopyFile2`). En *suite1* pasaban porque la copia no se vigilaba (§5.1) |
| `test_r2_3_origen_eliminacion_categoria.py::test_regresion_real_464479…` | Ídem | Ídem |

## 5. Hallazgos y correcciones durante el trabajo (sin ocultar)

1. **Filtración por `shutil.copy2` en Windows: corregida y acotada.**
   - **Qué pasó.** En Python 3.12 para Windows, `shutil.copy2` copia con `_winapi.CopyFile2`, que no emite `open` ni `shutil.copyfile`. La guardia inicial no vigilaba ese evento.
   - **Consecuencia.** En la corrida *suite1* (y quizá en la *suite2*, que se interrumpió), las dos pruebas de la tabla anterior **copiaron en sólo lectura el `analisis_completo_guias.csv` real** de G: a su carpeta temporal en `C:\t\apt`. No hubo escritura en G:.
   - **Estado de las copias.** Esas carpetas temporales ya no existen: las eliminó la poda del propio arnés. Se verificó que no queda ningún CSV en `C:\t\apt`.
   - **Corrección.** La guardia vigila `_winapi.CopyFile2`, `_winapi.CreateFile` y `_winapi.CreateJunction`. La prueba `test_copia_desde_ruta_protegida_bloqueada_tambien_con_copyfile2`, en el proceso y en un hijo, lo demuestra.
   - **La suite2 se detuvo** (sólo su propio árbol de procesos) en cuanto se detectó la filtración. La línea base definitiva es la *suite3*.
2. **Lectura del perfil real al cerrar el proceso: preexistente, corregida.**
   - **Qué pasó.** `pytest_unconfigure` restauraba el entorno real, incluidos `LOCALAPPDATA` y el token Cloud. Después de la última prueba, un finalizador leyó `%LOCALAPPDATA%\Atlas\desktop_operacion.json` real.
   - **Por qué no se veía.** El arnés anterior sólo vigilaba escrituras.
   - **Corrección.** El entorno aislado ya no se restaura, y los valores de las credenciales no se conservan en memoria.
3. **Primer `import atlas_core` dentro de una prueba.** Si el primer import ocurre sin `ATLAS_DATA_DIR`, la autodetección real apunta a G:. Ahora se importa al configurar la sesión, con la raíz vacía. La función real de autodetección queda intacta para la prueba que la ejercita.
4. **`test_aislamiento_perfil_atlas.py` (modificada, contrato más estricto).**
   - La pytest anidada leía el perfil «real» simulado para confirmar que no había cambiado.
   - Con P-023, leer el perfil real también se prohíbe, así que ahora la prueba **exige** que esa lectura se rechace con P-023.
   - Que el contenido no cambió lo sigue verificando la prueba exterior, con SHA-256 y mtime.
   - Es más exigente, no menos.
5. **Errores de recolección.** `linea_base.py` corre con `--continue-on-collection-errors`. Un módulo que lee datos reales al importarse queda como ERROR visible, sin interrumpir el resto de la suite.
6. **Atribución prudente.** La categoría de un fallo sale sólo del texto del fallo. Un bloqueo registrado durante una prueba que falla por otra razón se informa aparte (`bloqueos_en_prueba`). Ejemplo: `test_lease_multiequipo::test_manual_y_pull_nunca_escriben_a_la_vez` intenta `cloud.test`, pero falla porque la respuesta del PULL tiene más claves que las esperadas: es una prueba desactualizada.

7. **Sesiones pytest concurrentes: corregido.**
   - **Qué pasó.** Mientras corría una suite completa (*suite4*, primer intento), unas pruebas focales lanzadas en paralelo **podaron la carpeta de corrida de la suite en curso** (raíz de sesión, perfil, configuración) y, como el puntero de sesión era único por venv, el proceso pytest nuevo adoptó la configuración de la otra sesión.
   - **Seguridad.** No hubo fuga: la guardia ya instalada en la suite siguió activa en memoria y sus hijos, sin configuración legible, terminaron con código 70 (falla cerrado). Pero los resultados de esa corrida no valían: se detuvo (sólo su árbol) y su evidencia se apartó como `suite4_invalidada`.
   - **Corrección.** La poda nunca borra la carpeta de una sesión cuyo proceso sigue vivo. El puntero pasa a ser uno por sesión (`<venv>\p023_sesiones\<pid>.json`) y un proceso sólo adopta el de un **ancestro** vivo. Pruebas: `test_poda_no_borra_la_carpeta_de_una_sesion_viva` y `test_hijo_no_adopta_el_puntero_de_una_sesion_que_no_es_su_ancestro`. Se comprobó con 4 corridas focales simultáneas a la *suite4* definitiva.
8. **El clasificador no contaba los bloqueos fuera de prueba: corregido.** `linea_base.py` descartaba los bloqueos sin id de prueba (recolección, arranque o cierre), justo los que más se esconden: daba ARCHIVO 14 en vez de 15. Ahora los cuenta y los informa aparte (`bloqueos_fuera_de_prueba`). La clasificación de *suite3* se rehízo conservando su repetición. Prueba: `test_clasificador_cuenta_bloqueos_fuera_de_prueba_y_no_atribuye_por_registro`.

## 6. Límites (no comprobado o no cubierto)

- CPython no audita `os.stat`, `Path.exists` ni `is_dir`: una **comprobación de existencia** de una ruta real no se puede interceptar. No lee contenido. La usan `test_almacenamiento_portable::test_autodetectar_raiz_drive_real…` y los `skipif` de las pruebas de «regresión real».
- No se interceptan accesos hechos por programas que no son Python (PowerShell, robocopy…) ni llamadas por `ctypes`. No se encontraron en la suite.
- Un hijo lanzado con otro intérprete (no el venv de pruebas) no lleva guardia. Los que lanza el producto con su propio runtime (Paddle) quedan cubiertos porque el bloqueo ocurre en el proceso que los lanza.
- Correr `pytest` con otro intérprete protege el proceso pytest, pero no a sus hijos. La cabecera lo avisa y las pruebas de hijos de `test_p023_aislamiento_entorno.py` fallan a propósito.
- La auditoría corrió en OFICINA y esta línea base en CASA. Las dos con Python 3.12.10 y pytest 9.1.1, y las dos con `LongPathsEnabled=0`.
- El riesgo de producto de las rutas largas (un perfil de usuario con ruta larga haría fallar todas las ediciones de ficha B1) **sigue abierto** como hallazgo de la auditoría (P2). P-023 sólo evita que ensucie las pruebas.

## 7. Evidencia

- [`linea_base_2dfb400.md`](linea_base_2dfb400.md) y [`linea_base_2dfb400.json`](linea_base_2dfb400.json): línea base clasificada (*suite3*), con la repetición de cada fallo. Es la referencia para `linea_base.py comparar`.
- [`resumen_bloqueos.md`](resumen_bloqueos.md): accesos bloqueados por tipo y por prueba.
- [`regresion85.md`](regresion85.md): regresión dirigida de 85 archivos.
- Los registros completos (JUnit, logs y JSONL) están en `C:\Atlas\pruebas\p023-entorno-pruebas-20261216\evidencia`, fuera del repositorio.
