# Desasignacion de vehiculos en CASA (Motor + Desktop)

Motor 459ffd3 -> f638430 (rama remota `integracion/desasignacion-20261209`) y Desktop asar 2A22180B -> 2E7E35FB
(Desktop f197df9 -> ec50547; `consulta_python.py` 36B58BD4 sin cambio). Paquete `desktop-ec50547-2e7e35fb.zip`
SHA-256 AFE4EDD364B35B76C36B81CF72AE6BD7A0046E44FDB0AC883331C07C170F9808.

IMPORTANTE: NO confirmar desasignaciones reales hasta actualizar OFICINA. Un Motor anterior (OFICINA en su
version actual) ignora la evidencia de retiro y seguiria viendo el vehiculo asignado. Con CASA instalada se
puede abrir la revision de un retiro ("Retirar" y luego "Cancelar"), que no escribe nada.

Mecanismo del kit `asignacion_rigido_casa` (8c328de):
- lock y estado `%LOCALAPPDATA%\Atlasctualizacion_desasignacion_vehiculo_20261209.json`;
- Desktop cerrado y tareas PULL pausadas y reanudadas;
- huellas iguales de datos, configuracion, cuentas, choferes, vehiculos (asignaciones e historial), PULL y diarios en revision;
- rama de respaldo `respaldo/antes-desasignacion-vehiculo-*` y respaldo `%LOCALAPPDATA%\Atlas\respaldo-desasignacion-vehiculo-*`.

Ante cualquier falla vuelve juntos a 459ffd3 + 2A22180B. Se detiene si existe `Atlas_empresas` junto a la raiz publicada.

```
# simular (no cambia nada)
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Paquete <zip>
# instalar
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Paquete <zip> -Aplicar -Confirmo ACTUALIZAR-DESASIGNACION-VEHICULO
# revertir a 459ffd3 + 2A22180B
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-DESASIGNACION-VEHICULO
```

Ensayo sintetico (SOLO_DATOS_SINTETICOS, -SinTareas): 10/10 segun lo esperado (simular; ZIP de otra version; confirmacion incorrecta; falla tras Motor y tras Desktop con vuelta a la base; estado previo; Atlas_empresas presente; instalar; simular y aplicar la reversion).
