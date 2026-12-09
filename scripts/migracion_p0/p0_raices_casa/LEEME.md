# Correccion P0 multiempresa en CASA (solo Motor)

Motor b6f2220 -> 9816a43 (rama remota `integracion/p0-multiempresa-raices-20261209`). Desktop C13B9D68 se exige antes y despues y nunca se copia. Mecanismo del kit `alta_chofer_casa`: lock, estado `%LOCALAPPDATA%\Atlas\actualizacion_p0_raices_20261209.json`, Desktop cerrado, tareas PULL pausadas y reanudadas, huellas de datos/configuracion/cuentas/Desktop iguales, rama de respaldo `respaldo/antes-p0-raices-*`, notas locales de COORDINACION.md reaplicadas. Ante cualquier falla tras mover el Motor, vuelve solo a b6f2220. Se detiene si existe `Atlas_empresas` junto a la raiz publicada.

```
# simular (no cambia nada)
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA
# instalar
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Aplicar -Confirmo ACTUALIZAR-P0-RAICES
# revertir a b6f2220
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo REVERTIR-P0-RAICES
```

Para volver ademas a c23d52c + B10BEC00: primero revertir esta correccion (b6f2220) y despues el kit `alta_chofer_casa` (su recuperacion exige Motor b6f2220 o c23d52c).

Ensayo sintetico (SOLO_DATOS_SINTETICOS, -SinTareas): simular, falla tras Motor con vuelta a b6f2220, estado previo, confirmacion incorrecta, instalar, simular/aplicar reversion, Atlas_empresas presente y Desktop distinto: 9/9 segun lo esperado.
