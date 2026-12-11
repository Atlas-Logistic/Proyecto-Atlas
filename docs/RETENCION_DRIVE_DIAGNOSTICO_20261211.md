# Retención de reportes en Drive — diagnóstico parcial, 11/12/2026

Estado: INCOMPLETO. No instalar ni ejecutar limpieza. Base Motor ce969ed.

- `podar_vigentes` conserva las publicaciones recientes y el reporte vigente; solo elimina carpetas con marcador y evidencia capturada o preservada, con protecciones adicionales para capturas aún no confirmadas.
- `CustodiaEstado.anotar` excluye los borrados de publicables no custodiados; `_publicar_no_custodiados` solo copia archivos existentes. No existe propagación confirmada de esas bajas.
- `_traer_publicados` copia carpetas ausentes desde la raíz publicada; no concilia eliminaciones. La sincronización entre equipos y Drive necesita un protocolo de bajas persistente y verificable; la ausencia de un archivo no demuestra autorización para borrarlo.
- `_publicar` conserva pendientes y publica el reporte antes de su manifiesto. La prueba existente `test_p0_informe_publicado.py` contempla un fallo de escritura por falta de espacio y conserva el manifiesto anterior, pero no demuestra que una capacidad física agotada permita siempre recibir guías o publicar un reporte nuevo.
- `_turno_publicada` es exclusión local para la raíz publicada; la autorización global depende además del lease de Cloud y su vigencia. La poda necesita cercado efectivo y protección del reporte vigente publicado y confirmado, recuperación y empresa; un borrado por comparación de carpetas es insuficiente.

Pendiente: diseñar y probar protocolo durable e idempotente de bajas y recuperación, incluyendo versiones anteriores de ambos equipos, sincronización Drive diferida, concurrencia, interrupciones, diarios abiertos, aislamiento multiempresa y falta de espacio. No se han implementado cambios ni se ha demostrado la corrección.

Prueba de base intentada: `pytest -q tests/test_p0_informe_publicado.py tests/test_publicacion_reportes_p0.py` no recolectó pruebas: puerta de identidad respondió ENTRADA_NO_CLASIFICADA para pytest. Hace falta preparar un perfil sintético de proceso antes de repetir.
