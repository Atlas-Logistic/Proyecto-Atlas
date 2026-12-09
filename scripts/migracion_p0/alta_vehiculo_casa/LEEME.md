# Alta autonoma de vehiculos en CASA (Motor + Desktop)

Motor 9816a43 -> 5e30e57 (rama remota `integracion/alta-vehiculo-20261209`) y Desktop asar C13B9D68 -> 271C40F9
(`consulta_python.py` 36B58BD4 sin cambio). Paquete `desktop-ea51d8e-271c40f9.zip`
SHA-256 1F72A7C806DFBA92FB42059678C5CA9A423D0DE2BC2934FB678E6B01B2956210.

Mecanismo del kit `alta_chofer_casa`:
- lock y estado `%LOCALAPPDATA%\Atlas\actualizacion_alta_vehiculo_20261209.json`;
- Desktop cerrado y tareas PULL pausadas y reanudadas;
- huellas iguales de datos, configuracion, cuentas, vehiculos, PULL y diarios en revision;
- rama de respaldo `respaldo/antes-alta-vehiculo-*` y respaldo `%LOCALAPPDATA%\Atlas\respaldo-alta-vehiculo-*`.

Ante cualquier falla vuelve juntos a 9816a43 + C13B9D68. Se detiene si existe `Atlas_empresas` junto a la raiz publicada.

```
# simular (no cambia nada)
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Paquete <zip>
# instalar
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Paquete <zip> -Aplicar -Confirmo ACTUALIZAR-ALTA-VEHICULO
# revertir a 9816a43 + C13B9D68
powershell -ExecutionPolicy Bypass -File actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-ALTA-VEHICULO
```

Ensayo sintetico (SOLO_DATOS_SINTETICOS, -SinTareas): 10/10 segun lo esperado. Escenarios:
- simular;
- ZIP de otra version;
- confirmacion incorrecta;
- falla tras Motor y falla tras Desktop, con vuelta a la base;
- estado previo;
- Atlas_empresas presente;
- instalar;
- simular y aplicar la reversion.
