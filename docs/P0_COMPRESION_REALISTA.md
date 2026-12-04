# Validacion realista P0 de compresion Cloud

Candidato Motor d910d974408d5b05dc93dac420804eb22f235944 y Worker
2dbec1e69da879381c8530a15f0633ead2eb67f4. Base Motor dcb6dbd y Worker
dd8b61e. No instalado en produccion.

Se tomaron copias privadas estables del dataset (5.897.851 bytes), registro
(1.321.805) y ledger (752.403), verificando lecturas repetidas y ausencia de
cambio durante la copia. El contenido no forma parte del repositorio. Las
copias, credenciales y registros del arnes se aislaron en C:/t/ac412 con ACL para el
usuario y SYSTEM. Se crearon Workers, buckets R2 y D1 de prueba independientes
con nombres exclusivos, autenticacion, sin preview URLs ni logs persistentes;
no se usaron bindings productivos. El minimo de protocolo de prueba quedo en 1.

Cinco parejas consecutivas (rondas 3 a 7): los dos Motores y Workers reales
realizaron `custodiar_conjunto` y `confirmar`, con los mismos bytes en cada
pareja. Para forzar una subida nueva por ronda, se anadieron 3 a 7 saltos de
linea identicos a ambas variantes. El tiempo de transferencia suma el tiempo
de cada PUT, incluida respuesta y verificacion del Worker; bytes son cuerpos
PUT, incluido el diario, no cabeceras. La custodia incluye compresion, subidas
y publicacion del diario; confirmacion es posterior y separada. El arnes verifica
el manifiesto tras cada lote y usa almacenes separados para evitar deduplicacion
entre variantes. Las diez observaciones estan en P0_COMPRESION_REALISTA_METRICAS.json.

| Media por lote | Base | Candidato |
| --- | ---: | ---: |
| Bytes de PUT | 7.973.328 | 844.740 |
| Compresion | 0 s | 0,120 s |
| Transferencia PUT | 13,797 s | 11,616 s |
| Custodia | 15,992 s | 13,840 s |
| Confirmacion | 2,176 s | 2,144 s |
| Custodia + confirmacion | 18,168 s | 15,984 s |

Reduccion media de bytes 89,4 %, custodia 13,5 % y custodia mas confirmacion
12,0 % (2,18 s). Las pruebas son una muestra de cinco parejas sobre una sola
conexion y region, sin garantizar mejoras identicas bajo otras cargas/redes.
La ronda 2 se excluyo porque una prueba pytest corrio simultaneamente durante
la base; se ejecuto la ronda 7 en su lugar. La primera candidata confirmo el
lote despues de un 503 y reintento, pero la descarga de verificacion termino
con IncompleteRead; no se produjo una medicion completa de esa ronda. El cliente
actual no reintenta especificamente IncompleteRead. Una lectura posterior del
Motor historico sobre el Worker nuevo devolvio los tres archivos byte a byte,
pero el fallo transitorio sigue siendo una limitacion de recuperacion por red,
no prueba de regresion causada por gzip.

Atomicidad: las 12 fallas previamente observadas se debieron al limite Windows
de rutas largas (WinError 206 en respaldos de preparacion). Con TEMP aislado y
corto, test_atomicidad_lote_b1.py aprobo 24/24 en base y 24/24 en candidato.
En Cloudflare de prueba se simulo la muerte del primer equipo con dos archivos
nuevos custodiados; se adelanto la caducidad/prioridad mediante SQL limitado a
la empresa de prueba, y el segundo equipo obtuvo RECUPERABLE, RECUPERADO,
ambos bytes integrados y YA_CERRADO al reintentar. La prueba de relevo usa
contenidos sinteticos pequenos; no reproduce la interrupcion de un dataset grande.
Los tres archivos grandes se descargaron separadamente con Motor historico y se
compararon byte a byte. Se conserva el resultado IncompleteRead como incidencia.

Conclusion: la reduccion observada justifica integrar el candidato en una rama
para revision; no demuestra un rendimiento universal y la descarga incompleta
merece caracterizacion antes de decidir una instalacion productiva. No se
intervino diario 9145 ni se activo protocolo 3.

## Cierre de recursos de prueba

El 04/12/2026 se verificaron los nombres y bindings exclusivos de prueba y se
vaciaron los dos prefijos R2: 35 objetos del candidato y 28 de la base; una
segunda pasada encontro cero objetos en ambos. Se eliminaron ambos Workers,
ambos buckets y la D1 de prueba. Los endpoints de prueba respondieron 404 y el
inventario posterior solo mostro el bucket y la D1 productivos previamente
existentes. La version desplegada del Worker productivo fue
818dd464-663a-4c14-94e3-bc9f22a3048d antes y despues. Esta comprobacion es de
recursos y despliegue; no inspecciona ni modifica el contenido productivo.

La sesion OAuth del perfil aislado se cerro mediante `wrangler logout`, que
solicito la revocacion del refresh token y elimino el archivo de credenciales.
No se verifico independientemente el estado remoto del token de acceso despues
del cierre. La eliminacion recursiva local de `C:/t/ac412` fue bloqueada por
la politica automatica: esa carpeta con copias y registros privados conserva
su ACL restringida y requiere eliminacion manual. Los secretos de aplicacion
quedaron sin Workers activos al eliminar estos recursos de prueba.
