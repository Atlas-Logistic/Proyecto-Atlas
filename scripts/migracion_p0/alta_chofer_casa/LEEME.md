# Kit CASA: alta autónoma de choferes (09/12/2026)

Usa el mecanismo del kit comercial 0761970 (`comercial_acumulada/actualizar.ps1` y `oficina_acumulada/comun_oficina.ps1`). Solo cambian las huellas, los nombres de estado y la confirmación. Es exclusivo de CASA y no toca Cloud, OFICINA, el protocolo mínimo ni el diario 9145.

## Versiones

| | Motor | Desktop `app.asar` (SHA-256) | `consulta_python.py` |
|---|---|---|---|
| Base y recuperación | `c23d52c4a77c9567bc96ddeff2e69841404a81e5` | `B10BEC00227643E8FB4190FCCE614DC6E4413EDB5ECAD44AFFD8D451FEF81571` | `36B58BD4…0A75` |
| Destino | `b6f22207bd9eff024c258fe6cf918d488ae73ec5` (`origin/integracion/alta-chofer-20261209`) | `C13B9D68317747F7EB78CEDA9898E93DBC822B94A9587C23E3390DBE1E720828` (Desktop 6e662ae) | sin cambio |

- **ZIP privado**: `G:\Mi unidad\Atlas_plataforma\distribucion\desktop\2026-12-09\desktop-6e662ae-c13b9d68.zip`, SHA-256 `2C047D2DA153E76994AC4103602BF087BEE734ABAF6852BCABBFF0636BDA2C81`. Contiene `resources/app.asar` y `resources/app.asar.unpacked/src/consulta_python.py`, igual que el ZIP comercial.
- **Validación previa**:
  - integral: 44/44;
  - redirección P0 (raíz publicada → trabajo) del alta y la asignación de vehículos: 35/35.
  - Ver `docs/ALTA_CHOFER_DESKTOP_20261209.md` en el Motor y en el Desktop.

## Comandos (PowerShell, Atlas cerrado, sin operadores)

```powershell
$k = 'C:\Atlas\kit-comercial-20261209\scripts\migracion_p0\alta_chofer_casa'
$zip = 'C:\Atlas\distribucion-20261209\desktop-6e662ae-c13b9d68.zip'
(Get-FileHash $zip -Algorithm SHA256).Hash -eq '2C047D2DA153E76994AC4103602BF087BEE734ABAF6852BCABBFF0636BDA2C81'
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Paquete "$zip"
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Paquete "$zip" -Aplicar -Confirmo ACTUALIZAR-ALTA-CHOFER
# Reversión conjunta a c23d52c + B10BEC00 (simular, aplicar) y recuperación tras falla:
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-ALTA-CHOFER
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Recuperar -Aplicar -Confirmo RECUPERAR-ALTA-CHOFER
```

- **Estado y respaldos**: `%LOCALAPPDATA%\Atlas\actualizacion_alta_chofer_20261209.json` y `respaldo-alta-chofer-*`. El estado del kit comercial (`actualizacion_comercial_20261209.json`) no se toca.
- **Durante la actualización**: el Motor avanza con `reset --keep` dentro de su rama local actual, igual que en el kit comercial. Antes deja una rama local `respaldo/antes-alta-chofer-*` en c23d52c.
- **Al terminar**: Desktop queda cerrado y las tareas PULL que estaban activas se reactivan.
