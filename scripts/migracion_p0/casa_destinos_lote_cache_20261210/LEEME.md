# CASA: destinos equivalentes + lote B1 con caché de geocodificación (solo Motor)

Motor 5e5bef1 -> 98aaf4c (rama remota `integracion/casa-destinos-lote-cache-20261210`) = 5e5bef1 + 8453717 (una sola tarjeta por guía para revisiones de destino equivalentes) + a0e5967 (los lotes B1 ya no se rechazan por `cache/geocodificacion/geocodificacion_cache.json`). Desktop 2A74D1FB (bc804ce) se exige antes y después y nunca se copia.

Mecanismo del kit `p0_raices_casa`: lock, estado `%LOCALAPPDATA%\Atlas\actualizacion_destinos_lote_cache_20261210.json`, custodia verificada (0 distintos) antes y después de mover el Motor, Desktop cerrado, tareas PULL pausadas y reanudadas, huellas de datos/configuración/cuentas/Desktop/diarios en revisión (9145) iguales, imports del Motor probados, rama de respaldo `respaldo/antes-destinos-lote-cache-*`, notas locales de COORDINACION.md reaplicadas. Ante cualquier falla tras mover el Motor vuelve solo a 5e5bef1.

```
# simular (no cambia nada)
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA
# instalar
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Aplicar -Confirmo ACTUALIZAR-DESTINOS-LOTE-CACHE
# revertir a 5e5bef1
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo REVERTIR-DESTINOS-LOTE-CACHE
```

Para volver además a f638430 + 2E7E35FB: primero revertir esto (5e5bef1) y después el kit `casa_consolidada_20261210`.

Validación previa (evidencia/): arnés integral Electron 25/25 sobre 98aaf4c (lote 2 materiales + 2 destinos durante el PULL, 493307, conflicto real bloqueado, caché fusionada); 493365/493368 de 4 a 2 tarjetas contadas como Desktop bc804ce; regresión 272 archivos con las mismas 51 fallas preexistentes de 5e5bef1. Ensayo sintético del kit 10/10 (en ensayo sin Cloud la custodia se omite y se anota; en el equipo real es obligatoria).

## Instalación real CASA 10/12/2026

- Intento 1 (16:58): se detuvo antes de cambiar nada. El ExitCode de PS 5.1 quedaba vacío en la custodia.
- Intento 2 (16:59): Motor movido y devuelto automáticamente a 5e5bef1, con huellas iguales y PULL reanudado. La causa fue que la prueba de imports con `python -c` queda vetada por la identidad MBT (ENTRADA_NO_CLASIFICADA). Se reemplazó por la compuerta con la CLI clasificada `usuarios_atlas.py quien-soy` (77 / SIN_SESION) más marcadores de código.
- Intento 3 (17:01:21): INSTALADA 98aaf4c.
  - Custodia v3222, 1709 archivos, 0 distintos antes y después; único abierto 9145 exacto (8874c525…) y permanente.
  - Asar 2A74D1FB intacto; rama `respaldo/antes-destinos-lote-cache-20261210-165922` (base 5e5bef1).
  - Primer PULL 17:02:15 con código 0.
  - La bandeja real sigue en 4 tarjetas hasta su próxima regeneración natural (PULL con trabajo o corrección). No se forzó.
- Desktop quedó cerrado; Javier lo reabre.
