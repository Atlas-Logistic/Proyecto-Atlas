# Avance: actualizaci?n obligatoria

El actualizador informa el nivel local y el m?nimo verificado, distingue actualizaci?n obligatoria de opcional y acepta `--reintentar` para superar el l?mite de fallos. El lanzador no inicia Desktop si el resultado verificado mantiene una incompatibilidad y ofrece reintento. Si no hay descriptor verificable, no se puede clasificar la actualizaci?n: el control de escritura existente bajo custodia rechaza el estado no verificado.

La compuerta existente se ejecuta al alinear la custodia al adquirir el turno; solo protege las rutas y versiones que realmente la ejecutan. Una instalaci?n anterior a esa compuerta no queda protegida por este cambio y no se puede imponer el m?nimo a clientes antiguos sin una compuerta en el servidor o actualizar dichos clientes. No se activ? protocolo 3.

Falta validar el arranque directo con Desktop empaquetado, mensajes y reintento desde esa v?a, y demostrar que todas las escrituras operacionales usan la compuerta. Este avance no es apto para instalar ni garantiza el objetivo integral. Las pruebas automatizadas usan Git y Cloud simulados, no dos ejecutables Desktop reales.
