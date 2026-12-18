# Auditoría integral de Atlas: 16/12/2026

Inventario maestro permanente y fechado. Auditoría de sólo lectura realizada por Claude Code en OFICINA. Base auditada: Motor `2dfb400` y Desktop `95d47b7`, instalados en CASA y OFICINA. Para Cloud, la base es lo verificado el 07/12 (Worker `818dd464`, PWA 0.17.23, D1 0001–0012).

| Documento | Contenido |
|---|---|
| [INVENTARIO_MAESTRO_ATLAS.md](INVENTARIO_MAESTRO_ATLAS.md) | Línea base, estado de cada funcionalidad (desarrollada, publicada, CASA, OFICINA, validada), publicadas no integradas, duplicidades, deuda, riesgos y prioridades |
| [DIAGNOSTICO_26_FALLOS_REGRESION.md](DIAGNOSTICO_26_FALLOS_REGRESION.md) | Clasificación y causa de los 26 fallos de la regresión dirigida |
| [DIAGNOSTICO_CONTADOR_670_INGRESO_DESKTOP.md](DIAGNOSTICO_CONTADOR_670_INGRESO_DESKTOP.md) | Qué son las ~670 «revisiones» y qué procesamiento global innecesario existe en el ingreso |
| [NO_COMPROBADO.md](NO_COMPROBADO.md) | Lo que no se pudo verificar, y los efectos de la auditoría sobre el equipo |
| [evidencia/](evidencia/) | Selección y resultado de la regresión de 85 archivos, la suite completa, las ramas no integradas y los comandos |

Hallazgos principales:

1. Las **~670** son relecturas completas de los catálogos de obras y destinos en cada ingreso. El costo global mayor, medido hoy, son **968 anotaciones de custodia Cloud (150 s)** en un ingreso de 2 guías que tardó 325 s.
2. De los **26 fallos**:
   - 16 son de entorno: 6 por la puerta de identidad en subprocesos, 9 por rutas largas y 1 por la red y PaddleOCR;
   - 7 son pruebas desactualizadas;
   - 2 los introdujo `2dfb400`;
   - **1 es un defecto funcional probable**: Mobile pierde la tarjeta de origen desde `d0f8bf2`, el 05/10.
3. Hay funciones **publicadas y no integradas**, entre ellas el reproceso con nuevas fotos, plantas por empresa, comunas B1, el cierre de diarios superados, el actualizador oficial y los perfiles documentales. La **consolidación Cloud del 07/12 no está desplegada**, y la cuenta Mobile gestionada desde Desktop queda instalada sin backend.
4. El «Diario de pendientes de Atlas» no existía como archivo. Se incorporó el 16/12 en [`../DIARIO_PENDIENTES_ATLAS.md`](../DIARIO_PENDIENTES_ATLAS.md), con la corrección C-1 (Cloud administrativo en producción). Ver N1.
