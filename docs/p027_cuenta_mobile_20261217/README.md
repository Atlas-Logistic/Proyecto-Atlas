# P-027 · Cambio de nombre de la cuenta Mobile `chofer-prueba-javier` (17/12/2026)

Cambio puntual y auditado en la base D1 de producción `atlas-mobile-recepcion-prueba`, autorizado por Javier el 17/12/2026. El cambio se adelantó del 18/12 al 17/12. No hubo desarrollo, despliegue ni cambios de esquema. Tampoco se modificaron el Motor, Desktop ni la PWA.

## Resultado

| Campo | Antes | Después |
|---|---|---|
| `nombre_usuario` (inicio de sesión) | `javier-cloud-prueba` | `javier-admin` |
| `nombre_chofer` (nombre visible) | Javier prueba Cloud | Javier Admin |
| `usuario_id` | `d34b0716-0210-482e-8d26-9a3f2c645c1c` | sin cambio |
| `chofer_id` (identidad interna) | `chofer-prueba-javier` | sin cambio |
| `empresa_id` | `empresa-prueba-javier` | sin cambio |
| Contraseña (huella SHA-256[:16] del hash) | `543294ae22dd89ca` | sin cambio |
| `activo` / `gestion_admin` / `gestion_version` / `tokens_validos_desde` | 1 / 0 / 0 / NULL | sin cambio |

- El usuario anterior era **`javier-cloud-prueba`**, no `chofer-prueba-javier`. `chofer-prueba-javier` es el `chofer_id`.
- `UPDATE` aplicado a las 09:14:35 (-03): `changes = 1`, `rows_written = 2` (la fila y su índice único de `nombre_usuario`).

## Comprobaciones previas (solo lectura)

- `javier-admin` estaba libre:
  - no figuraba en `mobile_usuarios_cloud`, ni con otra combinación de mayúsculas y minúsculas;
  - no figuraba en el registro administrativo `catalogos_privados/desktop_usuarios.json`, cuyo único usuario es `admin.mbt`;
  - no tenía filas en `mobile_intentos`.
- Era la única cuenta con `chofer_id = chofer-prueba-javier`.
- `chofer-prueba-javier` no existe en el catálogo de choferes.
- La cuenta no está administrada desde Cloud (`gestion_admin = 0`):
  - el trigger `mobile_usuarios_cloud_autoridad_actualizar` (0016) no aplica;
  - no hace falta subir `gestion_version`;
  - los triggers `un_chofer_*` (0017) solo se activan con cambios de `chofer_id` o `empresa_id`.
- **Worker `33f90c4`:**
  - el inicio de sesión busca por `nombre_usuario` con coincidencia exacta;
  - las sesiones, los tokens y los envíos se resuelven por `usuario_id` y `chofer_id`;
  - el hash PBKDF2 usa una sal aleatoria y no depende del nombre;
  - `nombre_chofer` solo se devuelve al iniciar o renovar la sesión y en el listado administrativo. Los envíos no lo llevan, de modo que el Motor sigue tomando el chofer de la guía.

## Integridad después del cambio

- **D1.** Solo cambiaron `nombre_usuario` y `nombre_chofer`. Quedaron idénticos a la línea base:
  - la huella de la contraseña;
  - las 19 cuentas, de las cuales 1 es administrada;
  - los 10 envíos de la cuenta (5 reales y 5 sintéticos del 23/09) con sus documentos, SHA-256 y bytes;
  - las 9 sesiones, 5 de ellas vigentes;
  - `admin_auditoria_mobile` (1 fila);
  - el esquema y los triggers;
  - las 17 migraciones.
- **CASA (`C:\AtlasTrabajo\Atlas`) y G:.** Los 5 envíos reales están idénticos. Se compararon:
  - el SHA-256 de `envio.json` y de `original.jpg`;
  - el `chofer_id`;
  - el estado;
  - el chofer de la guía en el dataset: 493836 CARLOS SIMON, 482402 RENÉ GARCÍA y 475416 LUIS VARAS; 484396 y 475498 sin fila propia.

  El dataset tiene 985 filas en ambas raíces.
- **Sincronización.** Los ciclos PULL de las 09:16 y 09:18 terminaron con código 0, sin envíos fallidos. El aviso del diario 9145 ya existía antes del cambio.

## Auditoría

`admin_auditoria_mobile.accion` solo admite CREAR, DESHABILITAR, HABILITAR y RESTABLECER. No se insertó ninguna fila con otra acción, para no falsear el registro, ni se cambió el esquema. La auditoría de este cambio está formada por:
- esta carpeta;
- el marcador de Time Travel anterior al cambio (`evidencia/03_time_travel_antes.txt`);
- el Diario de pendientes;
- COORDINACION.md.

## Reversión

Usar solo `reversion.sql`, que devuelve únicamente los dos nombres. La reversión se ejecuta con:
```
wrangler d1 execute atlas-mobile-recepcion-prueba --remote --command "<contenido de reversion.sql>"
```
Por decisión de Javier, **no se debe restaurar la base completa** con Time Travel: desharía los envíos recibidos después del cambio. El marcador queda solo como evidencia.

## Dependencia registrada (sin modificar)

Estos scripts manuales de Atlas-Mobile-Cloud tienen escrito `javier-cloud-prueba` y no se modificaron por decisión de Javier:
- `scripts/e2e_cloud_motor_segura.ps1`
- `scripts/provisionar_usuario_prueba.ps1`
- `scripts/rotar_y_probar_usuario_cloud.ps1`
- `scripts/verificar_contrato_v2_publico.ps1`

Si se vuelven a usar, hay que cambiar el usuario por `javier-admin`. `provisionar_usuario_prueba.ps1` crearía una cuenta nueva con el nombre antiguo.

## Archivos

- `estado.sql` y `consultar.sh`: consulta de solo lectura. El hash nunca se imprime; solo se guarda `sha256[:16]`.
- `linea_base_envios.py`: huellas de los 5 envíos en CASA y G:.
- `cambio.sql` y `reversion.sql`: el `UPDATE` aplicado y su reversión puntual.
- `wrangler.toml`: configuración mínima. No tiene `main`, así que no puede desplegar.
- `evidencia/`: 01 a 06 y `fila_antes_sin_hash.txt`.

## Pendiente: validación operativa (Javier)

- Iniciar sesión en Mobile con `javier-admin` y la contraseña actual.
- Comprobar que `javier-cloud-prueba` ya no entra.
- Hacer un envío de prueba y comprobar que queda asociado al chofer real de la guía.
- Comprobar que el PULL termina con código 0 y la custodia sin diferencias.
