# Lo que esta auditoría no pudo comprobar (16/12/2026)

Se registra por separado para que nadie lo lea como verificado.

| # | Asunto | Por qué no se comprobó | Cómo cerrarlo |
|---|---|---|---|
| N1 | **Diario de pendientes de Atlas** — RESUELTO el 16/12: se llevaba en conversaciones con Javier y ahora está en `docs/DIARIO_PENDIENTES_ATLAS.md` | Antes: no se localizó un documento con ese nombre en el repositorio (todas las ramas, `git grep`), en Drive (conector: título y texto; `G:\Mi unidad`, 4 niveles) ni en los artefactos de claude.ai. Puede ser un Google Doc no indexado por el conector o un archivo con otro nombre. | Entregar el enlace o la ruta. El contraste se hizo con `pendientes_tecnicos.json`, `decisiones_pendientes.json`, `COORDINACION.md` y la memoria de Claude Code. |
| N2 | Estado de Cloud **después del 07/12** (Worker, PWA, D1) | Hace falta wrangler con autorización; no se consultó Cloud | `wrangler deployments status` y `d1 migrations list`, en sólo lectura y con autorización |
| N3 | Estado actual de CASA | Sin acceso a CASA. Sólo hay evidencia de kits hasta el 15/12 14:50 | Comprobación posterior en CASA |
| N4 | Si la cifra «~670» vista en pantalla es la de las lecturas de catálogo | El Desktop instalado no tiene código que la muestre | Captura de pantalla o texto exacto |
| N5 | Número actual de lecturas de catálogo por ingreso | La medición previa es sobre `cee17d7`, en una copia de CASA. Repetirla exige copiar la raíz de trabajo. | Medición aislada con el arnés `scripts/validacion_ingreso_manual/` de `perf/p0-ingreso-manual-20261214` |
| N6 | Reparto de las 968 anotaciones de custodia (publicación de diario o renovación de lease) | `medicion_etapas` no las distingue | Instrumentar en una copia aislada |
| N7 | Casos reales afectados por la pérdida de la tarjeta de origen Mobile (`d0f8bf2`) | La bandeja actual no tiene `ORIGEN_NO_CONFIRMADO`. No se cruzaron los envíos históricos con contradicción de origen. | Cruzar los envíos Mobile con `motivo_ruta` `CONTRADICCION_OPERACIONAL_ORIGEN` desde el 05/10 contra las decisiones aplicadas |
| N8 | Quién invoca las reconciliaciones «FOCAL» con `guias_objetivo` vacío (157–293 s) | `reconciliacion_tiempos.jsonl` no guarda el llamador | Agregar el llamador al registro, o correlacionar con los logs del PULL |
| N9 | Quién ocupó el escritor local a las 11:20:58 (ciclo PULL con código 1) | Sin registro del titular del turno. Las pruebas de esta auditoría usan raíces y perfiles temporales; el candado se indexa por el SHA-256 de la raíz. | Registro del titular del turno local |
| N10 | Validación operativa de: ingesta PDF, informe PDF MBT por bloque, cuentas recordadas, adicionales por viaje, retención de reportes en OFICINA y base geográfica local | No hay rastro de uso en los registros consultados. Que exista el código no basta. | Uso real observado o registros específicos |
| N11 | `DOCUMENTOS_FICHAS_HABILITADO` en producción | Variable del Worker; no consultada | Lectura de la configuración del Worker con autorización |
| N12 | Interior de la compuerta de distribución P0 de Codex y del WIP custodiado | Reserva activa de Codex; no se audita por dentro para no interferir | Al liberar la reserva de Codex |
| N13 | Causa raíz individual de los ~100 fallos «Z» de la suite completa de `2dfb400` (244 fallidas / 8882 aprobadas) | Se clasificaron por firma automática, no caso por caso; ~141 son de entorno (identidad 77, ruta larga, pip). Se detuvo un `pip install paddlepaddle` lanzado por una prueba | Ver `evidencia/suite_completa_2dfb400.md` |

## Efectos de la auditoría sobre el equipo

- Worktrees nuevos y propios de la auditoría:
  - `C:/Atlas/pruebas/auditoria-integral-20261216/motor` (rama `docs/auditoria-integral-20261216`);
  - `C:/Atlas/pruebas/auditoria-integral-20261216/base-2aa84d7` (detached; se usó para comparar y bisecar; quedó de nuevo en `2aa84d7`).
- Una sonda de pruebas creó por error la carpeta temporal `C:\bt_aud` (21 archivos sintéticos, 22 KB). La herramienta no permitió borrarla porque bloquea esa ruta. Se puede eliminar a mano; no contiene datos reales.
- Una prueba de la suite completa lanzó `pip install paddlepaddle==3.3.1` real dentro de un perfil temporal de pytest. Se detuvo el proceso (PID 6616, hijo de la propia suite).
- No se tocaron: datos de `G:\Mi unidad\Atlas` ni de `C:\AtlasTrabajo` (sólo lectura y `stat`), la instalación de Desktop, Estable, las tareas programadas, Cloud ni CASA.
