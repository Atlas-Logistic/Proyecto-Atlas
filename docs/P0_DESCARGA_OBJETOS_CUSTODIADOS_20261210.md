# P0 OFICINA — descarga de objetos custodiados (2026-12-10)

Rama `fix/p0-descarga-objetos-20261210` desde `230b6af` (Motor instalado en OFICINA). Sin despliegue.

## Diagnóstico

Síntoma reportado: 43 diferencias de custodia (envíos Mobile), manifiesto 200 en 8,6 s y "la descarga de contenido custodiado no entrega cabeceras dentro de 10 s".

Mediciones acotadas, sólo lectura y sin lease (curl, 11:00, en concurrencia con el PULL vivo):

| Solicitud | TLS | Primer byte | Total | Resultado |
|---|---|---|---|---|
| `GET objetos/000…0` (ausente) | 0,4 s | 0,8 s | 0,8 s | 404 |
| `GET objetos/<envio.json>` 6,9 KB | 1,8 s | 2,4 s | 2,8 s | 200 |
| `GET objetos/<original.jpg>` 2,6 MB, corte 15 s | 0,6 s | **0,99 s** | 15 s (1,43 MB) | 200, ~95 KB/s, sin `content-encoding`, con `content-length` |
| `speed.cloudflare.com/__down` 2 MB (referencia) | — | 0,96 s | 14,3 s | ~140 KB/s |

- **El Worker no bloquea ni retiene cabeceras**: el primer byte llega en menos de 1 s, el 404 en menos de 1 s y el código de `33f90c4` (`descargarObjetoEstado`: auth D1 → `R2.get` → stream) no tiene ningún paso previo a las cabeceras que dependa del tamaño. El caudal del Worker es igual al del propio Cloudflare: el límite es el **enlace de OFICINA** (IP 172.20.10.x, hotspot, ~1 Mbit/s).
- **Compresión**: no interviene. Las descargas no usan gzip en ningún Motor; `f638430` sólo comprime **subidas** (`objetos-gzip`, con retorno a `objetos` ante 404). Los JPEG no se comprimen.
- **Compatibilidad 230b6af ↔ 33f90c4**: sin incompatibilidad. Misma ruta, sin cabeceras nuevas; la descarga trae `Content-Length` correcto.
- **La lectura "sin cabeceras en 10 s" fue una mala atribución**: `Invoke-WebRequest -TimeoutSec 10` cubre la respuesta completa (3,2 MB a ~95 KB/s ≈ 35 s). El sondeo Python de 4 hilos tampoco terminó dentro de los 30 s de espera de la herramienta, por lo que no entregó ningún resultado.
- **La alineación avanzaba**: los archivos restaurados en `C:\AtlasTrabajo\Atlas\operacion\mobile\envios` tienen fechas entre 10:25 y 11:01 en orden de ruta, a 25–90 s por JPEG. Los árboles terminados a las 10:3x y 10:4x estaban avanzando; el ciclo 10:51 completó las 43 rutas a las 11:01 y pasó a procesar envíos Mobile nuevos (RapidOCR) sin intervención.

**Causa raíz:** lentitud del enlace, no bloqueo del servidor ni incompatibilidad. El defecto real está en el **cliente Motor**, que hacía indistinguibles "lento" y "colgado":

1. `urlopen(timeout=max(timeout,120))` es por operación de socket: un cuerpo que gotea nunca vence, sin plazo total por objeto (× 4 intentos).
2. `alinear` no registraba nada mientras restauraba decenas de MB: el log del ciclo quedaba detenido en el aviso del diario 9145 y se interpretó como bloqueo, lo que llevó a terminar procesos que estaban avanzando.
3. Pausas reales del enlace: el PULL vivo registró en `reintentos_cloud.jsonl` cuatro reintentos de `descargar_objeto` entre 10:56 y 11:06 (3 `TimeoutError` y 1 `RemoteDisconnected`), todos recuperados en el segundo intento. Cada pausa esperaba 120 s sin datos antes de reintentar, lo que explica los huecos de 3–4 min entre archivos.
4. Un cuerpo truncado (`IncompleteRead` o menos bytes que `Content-Length`) no se reintentaba: terminaba como huella distinta (`EstadoNoVerificado`) o como excepción no clasificada.

## Corrección (sólo cliente Motor, `atlas_core/estado_confirmado.py`)

- `ClienteEstado._crudo` en `GET`: lectura por bloques con `read1`, plazo total finito `60 s + bytes/8 KB/s` (tope 30 min, también sin `Content-Length`), tamaño exacto contra `Content-Length` y máximo de 95 MB del Worker. Plazo vencido (`DescargaExcedida`) y truncado (`DescargaTruncada`, `IncompleteRead`) son **transitorios**: se usan los reintentos acotados ya existentes (0,5/1,5/4 s), y si se agotan se aplica el cierre seguro existente (`EstadoNoVerificado`, sin escritura y con el lease liberado). Con 95 KB/s, un JPEG de 3,5 MB tiene un plazo de unos 490 s y tarda unos 37 s.
- Inactividad de socket de las descargas `GET`: 60 s en vez de 120 s, lo que reduce a la mitad el costo de cada pausa del enlace. Las subidas `PUT` conservan 120 s.
- `PUT` sin otros cambios. No cambia el protocolo, las rutas, las cabeceras ni el Worker: es compatible con `33f90c4` y con Workers anteriores, y aplica igual en CASA y OFICINA.
- `alinear`: aviso al empezar (`alineando N archivo(s) con la marca Cloud vX`) y al terminar (duración, restaurados y borrados) en el log del ciclo. Además, `%LOCALAPPDATA%\Atlas\cache\estado_confirmado\alineacion_progreso.json` (versión, total, hechos, ruta actual, bytes recibidos/esperados, pid, `EN_CURSO`/`TERMINADA`) se reescribe por archivo y cada 10 s durante una descarga. **Diagnóstico sin terminar procesos**: si `actualizado` avanza, el ciclo está trabajando. El orden de restauración y la lógica de cuarentena, borrado y verificación final no cambian.

## Validación (sintética, aislada)

- `tests/test_descarga_objetos_p0.py`: plazo finito y creciente; descarga lenta dentro del plazo con avisos monótonos; goteo que excede el plazo → transitorio con 4 intentos acotados; truncado → reintento y éxito; `IncompleteRead` transitorio; sin `Content-Length`; un aviso que falla no interrumpe; `PUT` intacto (inactividad de 120 s); `GET` con 60 s. Con **servidor HTTP real** (`http.client`): descarga exacta, conexión cortada a mitad (transitoria) pausa tras las cabeceras que vence por inactividad (transitoria) y goteo real que vence en menos de 3 s por plazo total (el socket de 120 s nunca habría vencido). `alinear` deja `TERMINADA` con `hechos == total` y los dos avisos; la falla de descarga mantiene `ESTADO_NO_VERIFICADO` sin escribir.
- Las 10 pruebas nuevas **fallan con `230b6af`** y aprueban con la corrección.
- Regresiones, archivo por archivo (23 archivos: custodia, escritor, PULL, aislamiento, actualización, atomicidad B1, registro de ciclo, revalidación): todas aprobadas salvo `test_escritor_operativo.py::test_heartbeat_renueva_mientras_el_pull_sigue_activo`, que falla igual en `230b6af`; es una prueba de temporización preexistente.
- Base CASA `f638430`: el cherry-pick aplica con un único conflicto trivial de imports (`gzip` + `http.client`). Las pruebas nuevas y las de reintentos y dataset aprueban (60) con `ATLAS_DATA_DIR` sintético. Sin esa variable, la puerta de identidad de `f638430` lee el registro MBT real y rechaza `pytest` (`ENTRADA_NO_CLASIFICADA`).

## No hecho / fuera de alcance

Sin despliegue de Cloud ni Motor, sin modificar datos, instalaciones, PULL ni el diario 9145. La instalación en OFICINA o CASA requiere autorización y el kit habitual. Mejoras opcionales no necesarias para este P0: descarga paralela (no ayuda en un enlace saturado) y `Range`/reanudación en el Worker.
