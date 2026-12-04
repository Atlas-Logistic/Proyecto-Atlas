# P0: compresion de transferencia de custodia

Candidato aislado, no instalado. Worker base dd8b61e y Motor base dcb6dbd.
El Motor comprime con gzip cuando reduce el cuerpo; envia a una ruta nueva.
El Worker exige lease, descomprime con limite de 95 MiB, verifica SHA-256 del
original y almacena el original bajo la clave historica. Lectores anteriores
siguen descargando bytes originales. Si el Worker anterior responde 404 a la
ruta nueva, el Motor envia el original; otros errores no se ocultan. El diario,
las confirmaciones y los manifiestos siguen identificando el original.

## Validacion

- Worker: pruebas de estado y compresion 10/10; lease invalido, gzip invalido,
  hash incorrecto, lectura historica e idempotencia.
- Motor: 43 pruebas focales de compresion, estado, bloques, diario y reintentos.
- `validar.py` con Worker candidato local: 23/23, incluyendo muerte del
  escritor, recuperacion desde otro equipo y rechazo de version posterior.
- Atomicidad aislada: 12 aprobadas y 12 fallidas tanto en base dcb6dbd como en
  candidato en este entorno; no acredita por si sola la atomicidad del lote.
- La simulacion usa el Worker local D1/R2 en memoria y no demuestra el
  comportamiento del runtime Cloudflare desplegado.

## Medicion

`medir_compresion.py` usa Worker local HTTPS, D1/R2 en memoria, tres rondas y
los mismos bytes sinteticos en ambas variantes con almacenes separados.
Los tamanos corresponden a metadatos observados el 04/12/2026: dataset
5.897.851, acciones 1.321.805 y ledger 752.403 bytes. El contenido sintetico
se genera con filas estructuradas variables; no reproduce la distribucion real
ni los formatos JSON de acciones y ledger. Medias (bytes PUT; milisegundos
hasta respuesta, incluye compresion y verificacion):

| Archivo | Original bytes / ms | gzip bytes / ms |
| --- | ---: | ---: |
| Dataset | 5.897.851 / 75,8 | 1.357.995 / 246,9 |
| Acciones | 1.321.805 / 23,6 | 304.718 / 65,7 |
| Ledger | 752.403 / 17,0 | 173.694 / 41,9 |

En loopback gzip es mas lento por el coste de CPU. No demuestra una reduccion
real del tiempo en Cloud; falta medir con una red representativa y datos con
compresibilidad representativa antes de considerar despliegue. Los bytes son
tamanos de cuerpo, sin cabeceras. Evidencia local `medicion4/medicion.json`.
El servidor de prueba es `test/servidor_reloj.mjs` y `test/servidor_local.js`
del arnes aislado existente, copiados a la carpeta del Worker para ejecutar.
