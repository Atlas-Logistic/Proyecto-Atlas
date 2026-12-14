# Guía 493609.jpeg en «Lectura en curso» — diagnóstico de solo lectura (14/12/2026)

Sin reiniciar, cancelar ni modificar nada. Horas locales (UTC-3).

## Resultado
El ingreso NO estaba detenido: terminó solo a las 16:57:35 (Desktop `drop_imagenes_post_guardado`:
procesar_imagenes 278,3 s + refresco local 7,4 s). Reporte v26 publicado (`reporte_desktop_reconciliado_v26_20261214_195438_238534`,
estado_operacion 16:57:02). 278 s está dentro del rango histórico de una imagen (173–401 s en los últimos 15 ingresos;
13:57 de hoy: 229 s).

## Etapas (por mtime de los artefactos del Motor)
| Hora | Etapa | Duración aprox. |
|---|---|---|
| 16:52:57–16:53:07 | lote `20261214_165257_89f37192`, copia imagen, snapshot, manifiesto | 10 s |
| 16:53:07–16:53:29 | evidencia orientada (orientación) | 22 s |
| 16:53:29–16:53:45 | OCR principal (traza inicial) | 16 s |
| 16:53:45–16:54:16 | extracción/reconciliación; observabilidad B1 | 31 s |
| 16:54:16–16:55:45 | generación del reporte (inicio 16:54:38), segunda pasada de traza 16:55:01 y focal de material 16:55:19–23, dataset 16:55:45 | 89 s |
| 16:55:45–16:57:02 | decisiones/pendientes (16:56:28–30), carpeta del reporte (16:56:53), estado_operacion | 77 s |
| 16:57:02–16:57:10 | publicación: retención de reportes (`bajas_reportes.json`) | 8 s |
| 16:57:10–16:57:35 | fin del Motor y refresco local de Desktop | 25 s |

## Procesos y duplicados
- Un solo `desktop_operacion_cli.py` (lanzador venv 17412 → python base 21428), ya terminado a las 16:57:40.
- PULL cedió correctamente: 16:50, 16:52, 16:54 y 16:56 terminaron con `ESCRITOR_LOCAL_OCUPADO` (código 1); el de 16:58 ya corre.
  Sin escritores duplicados.
- Desktop (pid 13700) abierto desde 14:59:54.

## Concurrencia con el mantenimiento de almacenamiento
Solo lecturas de metadatos de C: (huellas 16:47–16:50, verificación de custodia 16:50–16:51, simulaciones
16:51:39–16:52:18 y 16:56:19–16:56:58, `git ls-remote` ~16:57). La segunda simulación coincidió unos 40 s con la etapa
de decisiones/reporte y pudo restar algo de E/S, pero no explica la duración (dentro del rango normal). El retiro real empezó
a las 16:57:26, después de que el Motor terminó de escribir (16:57:10), y no toca rutas operacionales.
