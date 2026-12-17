# Identidad de lectura del publicador · propuesta sin activar

Al 17/12 no se ubicó un proveedor de ATLAS_DRIVE_TOKEN. Se buscaron
nombres de configuración sin imprimir valores en el entorno de proceso,
usuario y máquina, configuración y lanzadores de Atlas, herramientas
locales, tareas programadas, documentación de distribución y ramas de
verificación de Drive y del actualizador. El módulo distribucion.py consume
el token. promocion_version.py exige que sea distinto del de promoción.
No se encontró un lanzador que lo inyecte en estos equipos y ramas.
No se comprobaron almacenes secretos externos ni se utilizaron credenciales
personales, de PULL o de promoción. Sin cambios de permisos.

## Diseño propuesto

1. Crear, con aprobación independiente, una cuenta de servicio exclusiva
   de verificación de entregas. Sin delegación de dominio, sin claves JSON
   descargadas y sin acceso a datos de operación. Dar a esa identidad
   únicamente [rol reader](https://developers.google.com/workspace/drive/api/guides/ref-roles)
   sobre la carpeta desktop de distribución, con descarga permitida.
   Revisar herencia y acceso efectivo antes de concederlo. No compartir
   la raíz de Atlas. El depósito de nuevas entregas seguirá separado.
2. Ejecutar en un entorno aislado y acreditar la carga de trabajo con
   [federación de identidad](https://docs.cloud.google.com/iam/docs/workload-identity-federation).
   Restringir emisor, audiencia, sujeto y revisión aprobada. Solicitar
   un token temporal para la cuenta de servicio con el único
   [alcance de Drive](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)
   https://www.googleapis.com/auth/drive.readonly. Alcance y ACL se
   complementan. Validar con el administrador las restricciones del dominio.
3. El supervisor debe verificar identidad, vigencia y alcance antes del
   proceso. Entregar ATLAS_DRIVE_TOKEN solo a la comprobación aislada,
   nunca por argumentos, configuración global, Git, consola ni registros.
   Antes de producción, impedir herencia del token en procesos Git,
   auxiliares y volcados. Preferir un proveedor en memoria separado
   para el lector. No mezclar el entorno del lector con el de PULL.
4. **Dependencia de código.** descargar compara todos los padres hasta
   root del propietario. Una carpeta compartida con otra identidad puede
   carecer de esos padres visibles. No eliminar el control. En una revisión
   independiente, fijar el ID de la carpeta desktop ya contrastada
   (1a6Rh1fELcHlm5Z0Db0YKNz6JMKxAnze9) y la identidad permitida en
   política revisada. Verificar ID y tipo de carpeta, nombre, padre
   inmediato único, fecha, ID del objeto, ausencia de papelera y atajos,
   tamaño y SHA-256. Rechazar ambigüedad, copias homónimas y ACL de
   escritura. Conservar la verificación de raíz del modo anterior.
5. Ensayar primero sobre el certificado anterior ya depositado. Confirmar
   por metadatos que no hay facultades de edición, alta, traslado ni baja,
   sin intentar escribir. Verificar en dos ejecuciones con tokens diferentes
   y probar expiración y denegación en simulación. Exigir error cerrado
   y ninguna petición de turno, promoción o instalación. Tras autorizar el
   depósito nuevo, repetir con el ID nuevo y la comprobación independiente.
6. Revocar confianza federada y acceso compartido al retirar la identidad.
   Detener el supervisor y comprobar denegación después de la caducidad.
   Conservar solo revisión, huellas, tiempos, resultado e identidad
   técnica no sensible en la evidencia.

La prueba autónoma queda pendiente. La copia verificada del ZIP sirve
para la certificación aislada, sin acreditar acceso OAuth del publicador.
