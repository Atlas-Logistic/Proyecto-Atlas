# Integracion P0: atomicidad de recuperacion y compresion

Base operativa bf8012c490d2dafe0c54e251935b7bf6c2529a72; integra
6a98af370ad494a123f41f07fa13d60be3165618 y d910d974408d5b05dc93dac420804eb22f235944
por cherry-pick. La base conserva identidad empresarial y mejoras instaladas.
El diff solo afecta custodia, pruebas y documentacion; no cambia Desktop.

Se reutilizan las evidencias de P0_REVERSION_RECUPERACION.md y de la rama
validacion/p0-compresion-realista-20261204 (3130c230 y fa4ea268). La medicion
realista ya realizada no se repite. El Worker candidato de compresion es
2dbec1e69da879381c8530a15f0633ead2eb67f4: sin esa ruta, el Motor usa el
formato historico cuando recibe 404; no se ha desplegado el Worker candidato.

Comprobacion de integracion: 49 pruebas aprobadas (reversion, compresion,
estado confirmado, bloques Drive y atomicidad B1), con TEMP corto aislado.
Los fallos combinados de escritura y descarga durante rollback siguen
pendientes de comprobacion con Worker Cloudflare remoto aislado: las pruebas
existentes los reproducen con CloudFalsa, y el relevo Cloud remoto previo no
inyecto esa combinacion. La sesion Wrangler vencida impide crear recursos de
prueba; no se atribuye esta limitacion al codigo. No instalado ni desplegado.

Arnes existente validar.py con Worker candidato local 2dbec1e: 23/23;
relevo, idempotencia y VERSION_POSTERIOR. Evidencia C:/t/pi07-worker/validacion.json.
