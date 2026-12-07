# Consultas B1 independientes de PULL: integracion pendiente

Estado: INCOMPLETO, no instalar. Base 2b8b361. No se modifico el prototipo
ni se implementaron vistas previas, confirmaciones o cesion incremental.

La ruta real de Desktop (`atlas:b1-atender`) ejecuta primero
`b1_consulta_cli.py` a traves de `src/consulta_python.py`. Ya evita el turno
operacional, pero lee la raiz accesible directamente, sin verificar la marca
Cloud. Su guarda deniega `socket.connect` y toda escritura; por ello el
prototipo que descarga contenido y construye una carpeta temporal no puede
invocarse dentro de esa guarda. No basta con apuntar B1 a la copia operativa.
Las consultas de fichas y revisiones tambien usan el reporte vigente, que no
esta entre los archivos custodiados: requiere garantizar su correspondencia
con la marca antes de devolver resultados.

Validacion de frontera existente: 39 pruebas aprobadas de B1 bajo la guarda,
prototipo e identidad (`test_b1_solo_consulta_desktop.py`,
`test_instantanea_b1_experimental.py`, `test_identidad.py`). No acreditan
conexion ni rendimiento ni consulta bajo PULL.

Pendiente: disenar un canal Desktop acotado para adquirir y construir una
copia confirmada sin debilitar SOLO CONSULTA, con acceso restringido a Cloud
y temporales privados por empresa, validar identidad y permisos antes de
exponer datos y verificar el reporte contra el estado confirmado. Conectarlo
al lector real y ejecutar Desktop empaquetado y PULL aislados midiendo ambos
casos. Mantener falla cerrada si no puede comprobarse consistencia. No se
modifico el codigo productivo ni se midieron tiempos antes/despues.
