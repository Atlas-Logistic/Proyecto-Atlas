# OFICINA: identidad empresarial MBT (Motor bf8012c + Desktop A47EE184)

> **REEMPLAZADO, NO USAR EN OFICINA (04/12/2026).** Este kit supone que OFICINA
> no está migrada y sólo admite los `app.asar` BECDFEC4 o A6CE4580. En
> realidad, OFICINA está migrada al P0 desde el 02/12 (Motor `230b6af`,
> `app.asar` 04AB6DD7, commit `62176ef`).
>
> Usar la actualización acumulada de la rama
> `kit/oficina-acumulada-mbt-identidad-20261204`
> (`scripts/migracion_p0/oficina_acumulada/LEEME_OFICINA.md`).

Esto es lo instalado en CASA el 04/12/2026. Va con la autenticación
obligatoria **desactivada**: el inicio de sesión sólo se exige cuando Javier lo
activa con `activacion_identidad_mbt.cmd` (ver `docs/ACTIVACION_IDENTIDAD_MBT.md`).
**No se debe activar mientras OFICINA no tenga esta versión.**

## Requisito previo

OFICINA debe estar migrada al P0 (`scripts/migracion_p0/OFICINA_PENDIENTE.md`).
Sin migrar, OFICINA no escribe y no se instala nada de esto.

## Motor

- Commit exacto: `bf8012c490d2dafe0c54e251935b7bf6c2529a72`.
- Rama remota: `integracion/casa-mbt-identidad-20261204`.
- Contenido: el Motor instalado en CASA (`1aacffa`, P1 ficha y materiales) más
  la identidad (`e1fa560`, `42474a1`) y el asistente de activación.
- Es un avance rápido desde `1aacffa`.

## Desktop

Desde esta carpeta, con el kit de la rama `kit/oficina-mbt-identidad-20261204`:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File instalar_desktop.ps1            # simulación
powershell -NoProfile -ExecutionPolicy Bypass -File instalar_desktop.ps1 -Aplicar   # instala
```

1. Arma `app.asar` desde el instalado. Se admiten dos entradas:
   - `BECDFEC4`: Desktop `1c3c613`, el de CASA antes de esta instalación;
   - `A6CE4580`: `7294c3a`, la consolidada del 03/12.
2. Exige el SHA-256 `A47EE184…`, idéntico byte a byte al de CASA.
3. Respalda el asar anterior en `resources\app.asar.antes-mbt-identidad-<fecha>`.
4. Si cualquier paso falla, lo restaura.

Con otro asar de entrada se detiene y pide revisión. El contenido equivale al
paquete validado (`56FFA2E3`): los mismos 3771 archivos, byte a byte.
`app.asar.unpacked` no cambia.

## Comprobar después

Con el Motor y el Desktop nuevos:

- Atlas abre **sin pedir usuario**, porque la exigencia sigue inactiva.
- `activacion_identidad_mbt.cmd` → **1) estado** debe mostrar:
  - `exigir_identidad: false`;
  - `desktop_instalado_admite_acceso: true`.

Avisar a Javier de que OFICINA ya está al día: sólo entonces puede activar
desde CASA.
