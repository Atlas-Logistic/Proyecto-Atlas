# Consolidacion operacional del Motor — 07/12/2026

Base instalada: `bf8012c490d2dafe0c54e251935b7bf6c2529a72`. La rama avanza por fast-forward a `fbd12df`, que ya contiene `6a458808` y sus integraciones por cherry-pick de la reversion `6a98af37` y compresion `d910d974`; despues incorpora consultas, vistas previas y medicion B1. No se aplican dos veces esos cambios. El diff conserva el arbol base y no modifica requisitos, identidad administrativa Cloud, alta empresarial, actualizador ni el kit de OFICINA.

Validacion conjunta aislada: 98 pruebas existentes aprobadas en una misma ejecucion: instantaneas B1 experimentales y de lectura, vista previa sin turno, medicion, compresion, reversion, estado confirmado, bloques Drive y atomicidad del lote B1. TEMP, TMP y LOCALAPPDATA aislados y variables ATLAS retiradas. `git diff --check` aprobado. Las evidencias anteriores de los mismos commits incluyen Desktop real y PULL sintetico con Worker local y comprobacion remota aislada; no se repitieron.

Dependencias y limites: la compresion requiere la ruta del Worker candidato para comprimir; ante 404 usa formato historico. No se integra ni despliega ese Worker. Las mejoras visibles de interfaz necesitan el Desktop compatible referido en `P0_B1_CONSULTA_PULL.md` y `P0_B1_VISTA_PREVIA_PULL.md`; esta entrega es solo Motor. La lectura confirmada requiere marca local. `viajes.csv` se liga mediante huella del dataset y conteo, no por huella propia. Las pruebas focales no demuestran todas las funciones de la instalacion: estas se preservan por descendencia de la base y la revision del diff.

No instalado ni desplegado; sin datos reales, diario 9145, kit de OFICINA ni archivos reservados por Code.
