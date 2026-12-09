# Asignacion de camiones rigidos en CASA (Motor + Desktop)

Motor 5e30e57 -> 459ffd3 (rama remota `integracion/asignacion-rigido-20261209`) y Desktop asar 271C40F9 -> 2A22180B
(Desktop ea51d8e -> f197df9; `consulta_python.py` 36B58BD4 sin cambio). Paquete `desktop-f197df9-2a22180b.zip`
SHA-256 22CC5B1C16A19A2DF072BDFF693FD22D0682A7ED5BFBFEA6C3FA1A21AF1FCF3C.

Mecanismo del kit `alta_vehiculo_casa` (f488dba):
- lock y estado `%LOCALAPPDATA%\Atlas\actualizacion_asignacion_rigido_20261209.json`;
- Desktop cerrado y tareas PULL pausadas y reanudadas;
- huellas iguales de datos, configuracion, cuentas, choferes, vehiculos (asignaciones), PULL y diarios en revision;
- rama de respaldo `respaldo/antes-asignacion-rigido-*` y respaldo `%LOCALAPPDATA%\Atlas\respaldo-asignacion-rigido-*`.

Ante cualquier falla vuelve juntos a 5e30e57 + 271C40F9. Se detiene si existe `Atlas_empresas` junto a la raiz publicada.

```
# simular (no cambia nada)
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Paquete <zip>
# instalar
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Paquete <zip> -Aplicar -Confirmo ACTUALIZAR-ASIGNACION-RIGIDO
# revertir a 5e30e57 + 271C40F9
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-ASIGNACION-RIGIDO
```

Ensayo sintetico (SOLO_DATOS_SINTETICOS, -SinTareas): 10/10 segun lo esperado (simular; ZIP de otra version; confirmacion incorrecta; falla tras Motor y tras Desktop con vuelta a la base; estado previo; Atlas_empresas presente; instalar; simular y aplicar la reversion).
