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

## Ciclo completo de autenticación empaquetado (14/12/2026)

Validado con Motor `7b3a45e`, Desktop `7a546d0` y el app.asar conservado `C4E48B9B0113CBCE735503A838EF83FBB656DE8A3450EDAEFB21560B12C932FA`. Se reutilizó la empresa y cuenta sintéticas `mbt.admin`; se inició un Worker local con D1/R2 en memoria y se sembró su custodia desde la raíz sintética existente. Con una sesión administrativa sintética, `usuarios_atlas.py restablecer-contrasena` confirmó `CONTRASENA_RESTABLECIDA` usando el escritor y Worker locales. No se creó otra cuenta.

El Desktop empaquetado inició con la contraseña sintética configurada, abrió la empresa y creó una sesión del Motor. Se cerró la ventana de Desktop: el proceso terminó y eliminó esa sesión. Al reiniciar el ejecutable se inició nuevamente con la misma contraseña, se abrió la empresa y se observó una sesión nueva; al cerrar la ventana también se eliminó. El cierre probado es el de la ventana/aplicación, no el comando del menú nativo. Salida del arnés: `OK ingreso 1`, `OK cierre 1`, `OK ingreso 2`, `OK cierre 2`, `OK reinicio e ingreso con la contraseña configurada`.

El Worker solo escuchó en localhost; el perfil, cuentas y contraseña fueron sintéticos. No se consultó producción, ni se usó una cuenta real, instaló o cambió código del producto. La validación no cubre B1, Revisión ni informes. La prueba de configuración y la del Desktop se hicieron consecutivamente; el Worker fue cerrado después de confirmar la contraseña y antes de iniciar Desktop, cuyo inicio local no lo necesita.

## Aislamiento operacional: avance parcial (14/12/2026)

Motor `4de678f` y Desktop `a12fad6`, paquete con SHA-256 `C4E48B9B0113CBCE735503A838EF83FBB656DE8A3450EDAEFB21560B12C932FA`. En dos raíces sintéticas se generaron datasets, reportes y decisiones con marcas ALFAMARCA/910011 y BETAMARCA/920022; en Andes se agregó una segunda decisión sintética para diferenciar también el conteo B1. Las cuentas de acceso son copias de cuentas sintéticas del ensayo anterior.

Con el Desktop empaquetado, dos ejecuciones **independientes**, cerrando cada ventana al terminar: MBT devolvió B1 `VIAJES_CON_REVISION` con 1 revisión y Andes con 2; `cargarDecisionesPendientes` y `cargarLocalRapido` incluyeron sus respectivos marcadores y excluyeron los de la otra empresa. Las lecturas B1 fueron `DIRECTA / SIN_CUSTODIA`. Estos controles no validan la interacción completa con la interfaz de Revisión ni la exportación de informes.

**INCOMPLETO:** no se ejecutó el cambio de empresa mediante el menú nativo «Cerrar sesión» ni se verificaron residuos de resultados/cachés después de ese cambio. El arnés existente usa teclas en la ventana en primer plano; no se ejecutó mientras Code trabajaba. La exploración sin foco de la ventana no encontró un menú Win32 accesible con `GetMenu`. No se demostró un defecto de producto. No instalar ni declarar validación integral.

No se consultó ni modificó producción, no se activaron cuentas reales ni se instaló software. El mundo sintético contiene material de prueba y no es evidencia de los datos reales.

## Cambio de empresa mediante el menú nativo (14/12/2026)

Estado: **validado para el escenario sintético descrito**. Code había liberado su reserva, y la persona confirmó que la sesión operativa abierta estaba sin uso. Se reservó la interfaz; se usó exclusivamente el ejecutable sintético y no se cerró ni modificó la sesión operativa.

Desktop empaquetado `9daa0eb`, Motor `2a48d34`, `app.asar` SHA-256 `C4E48B9B0113CBCE735503A838EF83FBB656DE8A3450EDAEFB21560B12C932FA`; dos empresas con ALFAMARCA/910011 y BETAMARCA/920022. Se ejecutó el arnés publicado `scripts/validacion_aislamiento_operacional/cambio_menu.js` con el entorno sintético existente. Salió con código 0; salida en `docs/evidencia_aislamiento_empresarial/salida_menu_20261214.txt`.

La sesión MBT obtuvo de B1 1 revisión y leyó por los canales Desktop la tarjeta y el informe con ALFAMARCA y sin BETAMARCA. Se utilizó el menú nativo **Sesión → Cerrar sesión**, se confirmó el diálogo y se comprobó la desaparición de la sesión local del Motor. La pantalla de acceso abrió Andes: B1 devolvió 2 revisiones; tarjeta e informe contenían BETAMARCA y no ALFAMARCA. La segunda ventana se examinó además en su texto visible, `localStorage` y `sessionStorage`, sin encontrar ALFAMARCA. El arnés terminó cerrando su ventana sintética.

Como comprobación adicional posterior, se leyeron los 47 archivos del perfil Desktop sintético de Andes: ninguno contenía ALFAMARCA, 910011 ni 0000910011 en UTF-8 o UTF-16LE; no hubo archivos ilegibles. Esta búsqueda cubre esos marcadores concretos y ese perfil, no demuestra ausencia de cualquier otro dato ni inspecciona otras ubicaciones o formatos de caché. La prueba de informes verifica el contenido entregado por `cargarLocalRapido`; no acredita la exportación PDF o Excel. La lectura B1 fue directa y sin custodia Cloud.

No se consultó ni modificó producción, ni se activaron cuentas reales, instaló software o cambió código de producto. El alcance no incluye otras empresas, perfiles o navegadores.
