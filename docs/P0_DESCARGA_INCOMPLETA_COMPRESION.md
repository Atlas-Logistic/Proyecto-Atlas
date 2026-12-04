# P0: caracterizacion de IncompleteRead de custodia

Base del analisis: informe 3130c230, candidato Motor d910d97 y Worker 2dbec1e;
comparacion con Motor dcb6dbd y Worker dd8b61e. No se modifica el codigo de
producto ni se instala o despliega. Se reutilizan las cinco parejas de medicion,
la lectura historica de tres archivos y el relevo Cloud de la validacion previa.

## Origen y limites

El incidente previo ocurrio durante un GET de verificacion tras una subida y
confirmacion: Python informo IncompleteRead con 3.735.552 de 5.897.852 bytes.
El archivo reportado era el dataset de prueba y el lector requeria el objeto
original; el cuerpo no era gzip. El Worker candidato descomprime la subida,
verifica SHA-256 y guarda el original; el handler GET y respuesta del Worker
son iguales a la base. El Motor candidato conserva el mismo `response.read()` y
usa la misma ruta de GET que la base; gzip se usa en PUT solamente. La lectura
posterior de los tres objetos por el Motor historico fue byte por byte correcta.

En el servidor HTTP local aislado se cierra la conexion antes del Content-Length
anunciado. El mismo IncompleteRead se reproduce en base y candidato (7/7 pruebas
de caracterizacion en cada uno). El error no es reconocido como transitorio,
y el cliente no lo reintenta automaticamente; un reintento explicito con una
respuesta completa funciona. El resultado muestra que un corte de transporte
puede producir el fallo sin compresion. No se conservaron trazas suficientes
para identificar el punto o la causa exacta del incidente real, por lo que no
se puede probar retrospectivamente que el incidente concreto fuera una falla
de red ni atribuirlo de forma concluyente a un componente.

## Integridad y recuperacion

En la restauracion normal de un archivo, una respuesta truncada con longitud
produce IncompleteRead antes de escribir; una respuesta corta sin longitud se
rechaza por SHA-256. El destino original permanece intacto en ambas pruebas.
En el relevo de dos archivos, tras descargar correctamente el primero se
trunca el segundo: en ambas modalidades los archivos y el manifiesto
operacional quedan intactos y el diario original sigue abierto; al quitar el
corte, la recuperacion aplica ambos y un reintento responde YA_CERRADO.

Se encontro, en base y candidato, una excepcion relevante a la garantia general
de atomicidad en un escenario combinado de fallos sinteticos:

1. La recuperacion ya escribio el primer archivo; la escritura del segundo
   falla y comienza una reversion.
2. La descarga del contenido anterior del primero falla con IncompleteRead.
   La reversion se interrumpe y el cierre del lease confirma el primer archivo
   nuevo, mientras el segundo conserva el anterior. El diario original sigue
   abierto. La previa posterior indica RECUPERABLE.
3. Variante de corte silencioso: si la descarga anterior devuelve un cuerpo
   corto sin longitud anunciada, la reversion no verifica su SHA antes de
   escribirlo. El cierre del lease confirma esos bytes cortos como otro objeto;
   el diario original queda abierto y la previa posterior indica
   VERSION_POSTERIOR. Esto no fue observado en el incidente real: es una
   reproduccion aislada de un segundo modo de truncamiento.

Los cortes se inyectaron en un servidor HTTP local y la semantica de lease,
objetos y manifiesto usa CloudFalsa existente; no se hizo una prueba de esta
falla combinada en Cloudflare. El ensayo anterior con Worker Cloudflare real
cubre relevo normal, no esta combinacion. En este entorno no se puede afirmar
que la recuperacion sea atomica ante toda descarga incompleta. Las pruebas de
caracterizacion comprueban tambien los estados defectuosos para hacerlos
reproducibles: que pasen no significa que esos estados sean aceptables.

## Conclusion de aptitud

El fallo simple no requiere gzip y los cambios del candidato no alteran el
camino de descarga; la causa concreta del incidente historico sigue sin
identificarse. La mejora de transferencia medida sigue siendo relevante, pero
NO se recomienda integrar para produccion hasta corregir y validar el manejo
de reversión interrumpida y la verificacion de huella antes de restaurar, con
una prueba que impida confirmar un conjunto parcial y demuestre recuperacion
posterior. El reintento de IncompleteRead es una mejora de disponibilidad, no
un sustituto de esas garantias. Esta rama caracteriza y documenta; no aplica
una correccion de producto.

Validacion adicional: 7 pruebas focales en base y candidato; bateria focal de
50 pruebas en candidato incluyendo las dos caracterizaciones del defecto. No
se repitieron mediciones ni se crearon recursos Cloudflare. Sin identidad MBT,
diario 9145, protocolo 3, instalacion ni despliegue.
