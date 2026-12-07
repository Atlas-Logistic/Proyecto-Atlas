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
Los fallos combinados de escritura y descarga durante rollback se comprobaron
el 07/12 con Worker Cloudflare remoto aislado, como se detalla abajo.
No instalado ni desplegado en produccion.

Arnes existente validar.py con Worker candidato local 2dbec1e: 23/23;
relevo, idempotencia y VERSION_POSTERIOR. Evidencia C:/t/pi07-worker/validacion.json.

## Comprobacion remota y cierre (07/12/2026)

Worker candidato 2dbec1e, D1 y R2 exclusivos y datos sinteticos. Dos
variantes: IncompleteRead y cuerpo corto durante la descarga del respaldo,
combinados con fallo de escritura del segundo archivo. Los fallos se
inyectaron en el cliente: no se afirma que la red Cloudflare los haya causado.
En ambas, la confirmacion parcial se bloqueo, el manifiesto remoto conservo
las dos huellas anteriores y el diario original; el pendiente local conservo
las dos rutas. Un tercer equipo recupero ambos contenidos y el reintento
respondio YA_CERRADO. La expiracion/prioridad se simulo mediante SQL limitado
a la empresa sintetica en la D1 exclusiva. Arnes: C:/t/ac712/validar_remoto.py.

Se vaciaron 20 objetos R2 y una segunda pasada encontro cero; Worker y bucket
temporales eliminados, D1 0893faaa-9599-4ab6-bed3-e5a3bf1b2357 eliminada.
Inventarios R2/D1 confirmaron ausencia y endpoint Worker devolvio 404.
Wrangler logout desde XDG_CONFIG_HOME=C:/t/ac712/config confirmo cierre y
elimino la credencial local; no se verifico independientemente el estado
remoto del token. Token Motor sintetico eliminado. Sin cambios productivos.
