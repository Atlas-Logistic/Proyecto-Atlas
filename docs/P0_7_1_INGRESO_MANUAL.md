# P0.7.1: ingreso manual

Base 156afda; medición del candidato c4a31f7. Electron y Worker locales,
sin credenciales productivas. Se restauró en cada ensayo una copia aislada
del estado MBT de una validación anterior y se completó su siembra en el
Worker de prueba. La imagen sintética 990401.jpg fue idéntica en los seis
ensayos (SHA-256 45c5013e3d786d5a581dda94146f2d0f5261352f229065ddac4d2b48de1ba009).
La tercera ejecución del candidato ocurrió varias horas después de las demás;
no se controló toda la carga externa del equipo.

| Ejecución | IPC de ingreso, s | Informe focal, s | Informe adicional, s |
|---|---:|---:|---:|
| Base 1 | 125,91 | 31,42 | 35,47 |
| Base 2 | 111,24 | 27,16 | 24,94 |
| Base 3 | 116,58 | 28,56 | 28,39 |
| Candidato 1 | 104,06 | 28,14 | — |
| Candidato 2 | 84,34 | 27,94 | — |
| Candidato 3 | 87,09 | 27,63 | — |

La media bajó de 117,91 a 91,83 s: 26,08 s, 22,1 %. El IPC no incluye
el refresco posterior. La sonda usa envolturas en el clon de prueba y reloj
monotónico; la métrica de OCR y ruta es la que produce el propio Motor.
La instrumentación es del arnés, no telemetría persistente instalada.

Los seis informes contienen 768 viajes; el dataset, 926 filas. El ledger
es igual; decisiones y pendientes técnicos coinciden tras excluir marcas
temporales y huella del dataset, que se recalcula por ensayo. La huella
del dataset coincide con estado y manifiesto dentro de cada ensayo. Los
datos de las otras 925 filas coinciden. La fila sintética difiere en
métricas, fecha de ingesta y orden de cuatro incidencias en la traza B1.
Las evidencias anidadas del informe reflejan esas variaciones. En las seis
pasadas `fecha_creacion` de los viajes coincide con la fecha de generación
del informe correspondiente. Cada transporte sintético aparece una vez y
la raíz publicada coincide con la marca confirmada del Worker local.
No se afirma igualdad byte a byte entre ensayos ni igualdad de las huellas
de datasets con marcas temporales distintas.

La optimización reutiliza únicamente un informe nuevo de reconciliación
focal con huella del dataset coincidente, archivos obligatorios presentes y
conteo de viajes verificable. La verificación no es una prueba criptográfica
del contenido de cada archivo de salida: el manifiesto existente no registra
sus huellas. Si la comprobación falla se conserva el generador alternativo.
Se sigue comprobando la publicación documental completa. No se modificaron
los protocolos de custodia, PULL ni atomicidad B1.

Pruebas focales: 42 aprobadas, incluidas las tres nuevas de reutilización y
rechazo de informe incompleto o dataset cambiado. Evidencia local en
`C:/Atlas/pruebas/p0-7-1-ingreso-20261202/mbt-confirmado-{base,candidato}-{1,2,3}/resultado.json`.
