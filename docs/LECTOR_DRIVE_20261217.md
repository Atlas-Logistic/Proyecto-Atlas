# Lector independiente de Drive · 17/12/2026

Rama feat/p0-lector-compartido-20261217 sobre c1b4ea6. Implementación
aislada sin identidad real habilitada. No se modificó ningún certificado.

## Contrato y límites

El verificador existente conserva el modo propietario y su cadena completa
hasta root. ATLAS_DRIVE_MODO=compartido selecciona una ruta separada.
No existe retorno automático al propietario. Se exige ATLAS_DRIVE_LECTOR_TOKEN
independiente, sin ATLAS_DRIVE_TOKEN. El código excluye los tokens de
Drive, Motor y promoción de los subprocesos Git del verificador. El
supervisor debe aislar el proceso entero y sus demás hijos.

LECTOR queda en None hasta revisar y fijar en código el correo de la
cuenta de servicio, su permissionId y el permissionId del propietario
legítimo. No son parámetros del solicitante. La URL de lectura está fija
en Google Drive v3. Solo GET sin redirecciones. Se comprueba la identidad
con [about.get](https://developers.google.com/workspace/drive/api/reference/rest/v3/about/get).
No se aceptan unidades compartidas ni accesos directos. El anclaje es
el ID verificado de desktop en Mi unidad. Un padre superior invisible
es admisible solo para esa carpeta. Si se informa, debe coincidir con
el ID autorizado de distribucion. Un traslado sin padre visible no se
puede detectar desde el lector. El propietario debe vigilar ese anclaje
y suspender el acceso ante cambios de ubicación o propiedad.

Se exigen propietario, tipo, nombre, padre inmediato, versión, ausencia
de papelera, [capacidades efectivas](https://developers.google.com/workspace/drive/api/reference/rest/v3/files)
de lectura y denegación explícita de edición, comentario, borrado y
administración de contenido. Se exige unicidad visible de fecha y nombre
mediante [files.list](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/list)
paginado, sin aceptar búsquedas incompletas. Los objetos ocultos al lector
requieren control del propietario. Se cotejan los metadatos antes y después,
tamaño y SHA-256 de la API con los bytes y finalmente con la ficha Git.
El manifiesto se compara por su huella anclada. Un error o dato obligatorio
ausente detiene la validación. No hay transacción entre lecturas.

## Intervención necesaria para una habilitación posterior

1. Javier o su administrador deberá elegir el proyecto Google Cloud y el
   entorno de ejecución aislado. Autorizar después la API Drive y una
   cuenta de servicio exclusiva, sin delegación de dominio ni clave
   descargable. Aprobar el emisor, audiencia y sujeto del entorno que
   podrá asumir esa identidad mediante [federación](https://docs.cloud.google.com/iam/docs/workload-identity-federation).
2. El propietario deberá confirmar la carpeta desktop
   1a6Rh1fELcHlm5Z0Db0YKNz6JMKxAnze9 y aprobar compartir solo esa carpeta
   con rol reader, listado y descarga, sin permisos adicionales. Revisar
   herencias y restricciones del dominio. Si compartirla exige ampliar
   el acceso a datos operativos, detenerse.
3. Obtener los identificadores no secretos por una vía administrativa
   contrastada, revisar la política y fijar LECTOR. El supervisor debe
   emitir tokens cortos con el único [alcance drive.readonly](https://developers.google.com/workspace/drive/api/guides/api-specific-auth),
   validar vigencia y alcance e inyectar el token solo en el proceso de
   lectura. No enviarlo por chat ni registrarlo. Las capacidades de Drive
   no demuestran por sí solas el alcance OAuth ni la ausencia de permisos
   latentes. Auditar las ACL de forma independiente.
4. Autorizar una comprobación de solo lectura sobre el manifiesto anterior
   con ID 13uDa86y0iBTJPK482Rvptj9k-5m0Zx7Y. Verificar los tipos MIME
   y campos devueltos realmente por Google. Si faltan, mantener el bloqueo.
   Ensayar renovación y revocación. F1 aún no tiene un ID de manifiesto.
   La autoridad d40e77f sigue fijada a 9ea97b3 y no incluye este módulo.
   Su eventual migración requiere revisión aparte.

## Evidencia

43 pruebas focalizadas aprobadas en perfil temporal sin red con respuestas
sintéticas. Incluyen el manifiesto y tres ZIP, identidad ajena, cambios
durante lectura, permisos excesivos o incompletos, duplicado en segunda
página, atajo, errores de contenido, certificado independiente y regresión
del propietario. Ninguna autorización ni escritura real.

```powershell
python -m pytest -q tests/test_lector_drive.py tests/test_distribucion.py::test_drive_rechaza_ruta_local_y_canal_ajeno tests/test_distribucion.py::test_git_exige_sha_exacto
```
