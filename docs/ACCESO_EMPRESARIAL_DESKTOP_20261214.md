# Acceso empresarial Desktop: validación parcial (14/12/2026)

Estado: **INCOMPLETO**. No declarar validado el flujo integral ni instalar a partir de esta evidencia.

Se usaron Motor e05dd60 con las pruebas de 3cfb084, Desktop 08f5c92 (app.asar SHA-256 C4E48B9B0113CBCE735503A838EF83FBB656DE8A3450EDAEFB21560B12C932FA) en una copia del ejecutable, MBT y Andes sintéticas, y Worker 33f90c4 local con credenciales ficticias. El arnés de alta de vehículos se adaptó a un texto actualizado de esta versión del Desktop. El primer intento falló por la expectativa anterior; el segundo informó 44/44. Una de esas comprobaciones, rotulada preservación real, fue sustituida por una función vacía para no consultar producción: **no es evidencia**. Las demás verificaciones del segundo intento aprobaron.

El recorrido empaquetado ejerció el ingreso de administradores y supervisor, permisos administrativos, datos y operaciones de catálogos de ambas empresas y rechazo cruzado en las raíces publicadas y de trabajo. Los datos y credenciales fueron ficticios; el Worker y PULL se ejecutaron solo localmente en el mundo sintético. El ensayo no acredita inicio y cierre completo desde Desktop, reinicio, ni aislamiento de B1, Revisión e informes; tampoco prueba el restablecimiento de contraseña desde Desktop. No se hizo una prueba integral de esos escenarios.

## Procedimiento preparado para admin.mbt (no ejecutado)

Con una sesión administrativa MBT vigente, el mecanismo oficial `usuarios_atlas.py restablecer-contrasena --usuario admin.mbt` recibe la contraseña nueva por stdin, emplea el escritor y custodia oficiales, actualiza el verificador y revoca las sesiones previas. Luego se requiere iniciar una sesión nueva. No poner contraseñas en argumentos, archivos o registros. Si no hay una sesión administrativa vigente, aplicar el procedimiento de recuperación autorizado descrito en `docs/ACTIVACION_IDENTIDAD_MBT.md`; el propietario no puede restablecer directamente la contraseña del administrador. No ejecutar en la cuenta real como parte de esta validación.

No se activaron cuentas reales, se instaló software ni se modificaron datos operacionales. No se inspeccionaron ni compararon los registros reales de producción durante este ensayo.

## Continuación: comprobación de integridad (14/12/2026)

Se retomaron Motor `1970ada` y Desktop `7a546d0`. Las dos copias del `app.asar` conservado coinciden con la huella `C4E48B9B0113CBCE735503A838EF83FBB656DE8A3450EDAEFB21560B12C932FA`. El mundo sintético conservado contiene las raíces y catálogos del ensayo anterior, pero no contiene los datasets ni informes diferenciados necesarios para probar B1, Revisión e informes. El Worker anterior guardaba D1/R2 en memoria y su estado no se conservó al terminar el proceso.

La continuación **no completó ninguna de las validaciones pendientes**. No se reutilizó el arnés que sustituía la comparación de producción por una función vacía; esa comparación sigue sin ser evidencia. Falta preparar datos sintéticos diferenciados y una custodia local verificable, y ejecutar la configuración oficial de contraseña, cierre/reinicio e ingreso y las comprobaciones cruzadas desde el Desktop empaquetado. No se consultó producción, no se activaron cuentas reales y no se instaló nada.
