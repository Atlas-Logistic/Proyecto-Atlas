# Publicación y cierre de distribución de ATLAS

Esta compuerta se aplica a partir de la integración en el Motor publicador y en las copias del mantenimiento. No instalar durante la actualización de OFICINA. El caso 95d47b7 motivó la regla. Un ASAR instalado en CASA no demuestra que otro equipo pueda obtenerlo.

| Etapa | Evidencia mínima |
|---|---|
| Desarrollo | Rama aislada y pruebas. Se puede liberar la reserva de desarrollo. |
| Publicación | SHA completos en GitHub, material en Drive comprobado y descriptor confirmado por Cloud bajo lease. |
| Distribución | El comando de cierre vuelve a descargar desde Drive, GitHub y Cloud. Guardar su JSON en la evidencia del kit. |
| Instalación por equipo | Registrar equipo, hora, versión anterior y nueva, huellas instaladas, respaldo y resultado. |
| Validación por equipo | Registrar por separado arranque, custodia, PULL, verificación funcional y ensayo de retorno de cada equipo. |

## Preparar la publicación

Usar ramas de entrega que permanezcan fijas. Publicar en GitHub los commits de Motor, Desktop y los kits completos de ambos equipos. Subir los ZIP certificados del formato de oficina_integral_20261216 al canal privado de Drive en Mi unidad/Atlas_plataforma/distribucion/desktop/AAAA-MM-DD. Conservar las entregas anteriores en sus fechas originales. Subir al final manifiesto.json en la fecha de destino y registrar su SHA-256 calculado sobre los bytes exactos.

Ampliar el manifiesto existente sin cambiar sus fichas de ZIP ni de contenido.

- La ficha de destino ocupa la raíz. Incluye fecha, desktop (versión semántica), rama_motor, commit_motor, rama_desktop, commit_desktop, drive_id del ZIP, zip y contenido. Usar ramas sin refs/heads/ y SHA Git completos en minúsculas. Tanto zip como cada entrada de contenido llevan archivo, bytes y sha256. Los dos miembros son resources/app.asar y resources/app.asar.unpacked/src/consulta_python.py.
- Añadir version (identificador único de entrega), nivel_custodia_minimo y equipos. Las claves CASA y OFICINA son obligatorias. Cada una contiene rama y commit del kit en Proyecto-Atlas, actualizar e instrucciones con rutas Git completas y dependencias como lista de rutas Git de auxiliares, además de retorno con la ficha completa de la pareja anterior de ese equipo.
- Por ejemplo, para el kit de OFICINA del 16 de diciembre se usan scripts/migracion_p0/oficina_integral_20261216/actualizar.ps1 y LEEME.md en esa misma carpeta, con scripts/migracion_p0/oficina_acumulada/comun_oficina.ps1 entre las dependencias. Usar el kit propio de CASA en CASA. El manifiesto histórico de 95d47b7 por sí solo queda incompleto con la nueva regla.
- Los kits deben incluir operaciones Actualizar y Revertir, PaqueteRecuperacion y huellas de cada pareja. Declarar todos los auxiliares. La comprobación estática detecta referencias absolutas y auxiliares PowerShell literales. Ensayar también validar.ps1 en aislamiento sin el origen para descubrir dependencias dinámicas. La compuerta no ejecuta código descargado.

## Operación tras integrar

Usar acceso GitHub de lectura, ATLAS_DRIVE_TOKEN OAuth de lectura de la cuenta propietaria del canal y ATLAS_CLOUD_MOTOR_TOKEN. Mantener secretos fuera de archivos y registros. No usar G: como prueba de recuperación. El cliente de Drive consulta la API en cada verificación. Una denegación, ausencia o divergencia bloquea el paso. Corregir la causa y repetir.

```powershell
python actualizar_atlas.py --publicar --version $version --rama $rama --commit $shaMotor --nivel-minimo $nivel --raiz-atlas $raiz --desktop-recursos $recursosCertificados --manifiesto-drive $idManifiesto --fecha $fecha --sha256 $shaManifiesto
```

Usar la carpeta resources del candidato. Si se indica una copia local debe coincidir con el paquete reconstruido desde Drive. La publicación cambia el descriptor de actualización automática. Ejecutarla solo en la ventana autorizada. Usar el sha256 del descriptor devuelto en el siguiente paso desde un equipo independiente.

```powershell
python actualizar_atlas.py --cerrar-distribucion --version $version --sha256 $shaDescriptor
```

Exigir salida cero y distribucion VERIFICADA para cerrar. Si falla, mantener distribución pendiente aunque Cloud ya tenga la versión. No autorizar una instalación manual ni retirar material. La reserva técnica y cerrar-trabajo cubren solo el entorno de trabajo. La limpieza automática conserva los contenedores de artefactos incluso después de certificar. El comando no controla borrados manuales ni copias antiguas de la herramienta.

## Actualizar y revertir

En CASA y OFICINA recuperar por separado el commit del kit correspondiente, el ZIP de destino y el ZIP de retorno. Cotejar sus SHA-256, la base instalada y la identidad antes de continuar. Usar el LEEME del commit certificado para la simulación con -Operacion Actualizar, -Paquete y -PaqueteRecuperacion. En CASA incluir -Equipo CASA cuando lo exige el kit. En OFICINA usar únicamente el kit de OFICINA. Conservar el estado y los respaldos que genera el instalador. Aplicar solo con la autorización específica del equipo y los parámetros de confirmación de ese kit.

Si falla la validación, suspender el avance al otro equipo. Seguir la recuperación del kit y ensayar -Operacion Revertir antes de aplicar la reversión autorizada. Verificar de nuevo la pareja anterior, el puente, la custodia y el PULL. Registrar resultados independientes. No inferir éxito en OFICINA desde una validación de CASA ni viceversa.

## Evidencia del desarrollo aislado del 16 de diciembre

Base de mantenimiento 2322d839a0c06584fa60f307810b4ca704049bc1. Integrar conjuntamente el publicador, atlas_core y la herramienta de mantenimiento después de la actualización de OFICINA. Revisar las copias de mantenimiento instaladas fuera del Motor antes de activar la nueva regla.

- Pruebas de actualización, mantenimiento y distribución bajo SOLO_DATOS_SINTETICOS=1. Tras adaptar la lectura de manifiestos de prueba a las rutas largas de Windows pasaron 50 pruebas y 5 subpruebas. Al reforzar la comprobación de MotorNuevo/Viejo, AsarNuevo/Viejo y PyNuevo/Viejo se repitieron distribución y CompuertaDeVersion con dos casos adicionales, 17 aprobadas en ese subconjunto.
- Recuperación de lectura desde GitHub en repositorios vacíos de CASA 39f284c y OFICINA f15f7cd con actualizar.ps1, LEEME.md y comun_oficina.ps1. Destino 2dfb400 y A9A0342E. Retornos respectivos 2aa84d7 y C4E48B9B, 5e5bef1 y 2A74D1FB.
- Drive y Cloud se simularon para la certificación. Sin publicación Cloud, cambios de canal, instalación ni validación productiva. Ninguna distribución real queda cerrada con estas pruebas.
