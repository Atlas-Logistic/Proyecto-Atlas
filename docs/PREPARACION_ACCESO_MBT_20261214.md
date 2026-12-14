# Preparación del acceso empresarial MBT — 14/12/2026

Base Motor `e05dd60`. La identidad multiempresa ya dispone del registro único de MBT (`desktop_usuarios.json`), de la cuenta administrativa `admin.mbt`, de sesiones vinculadas a la empresa y del mecanismo oficial `usuarios_atlas.py`. Esta entrega no crea otra cuenta ni modifica autenticación de producto.

Para configurar una contraseña después de una autorización operativa, un administrador de MBT con sesión vigente puede usar `usuarios_atlas.py restablecer-contrasena --usuario admin.mbt`: la nueva contraseña se recibe por stdin, no por argumentos. El mecanismo existente utiliza el escritor oficial, actualiza la credencial y el verificador Cloud, audita el cambio y revoca las sesiones anteriores. No ejecutar ahora en producción. Si no existe una sesión administrativa vigente, seguir el procedimiento oficial de recuperación documentado en `ACTIVACION_IDENTIDAD_MBT.md`; no volver a preparar ni crear una cuenta duplicada. La recuperación del propietario tiene restricciones propias y no equivale a restablecer directamente la contraseña del administrador.

## Verificación aislada

- `tests/test_acceso_empresarial_mbt_p0.py`: ingreso, consulta de identidad y cierre por el CLI real con una cuenta MBT ficticia preexistente; rechazo de sesión y credenciales en otra empresa; contraseña sintética restablecida sobre una cuenta existente, revocación de la sesión anterior y conservación del rol administrador. El escritor del restablecimiento es simulado.
- `tests/test_p0_multiempresa_raices.py`: acceso a las raíces propias y rechazo de lectura/escritura y sondas en raíces ajenas, con procesos aislados y configuración P0 sintética.
- `tests/test_identidad_cloud.py` y `tests/test_identidad.py`: verificador Cloud, permisos y puerta de proceso. Ninguna prueba contacta Cloud productiva.

Las pruebas son del Motor; no verifican una sesión completa desde Desktop ni el estado actual de las cuentas de producción. No se configuraron contraseñas reales, activaron cuentas ni instalaron cambios.
