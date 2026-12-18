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

## Validación previa obligatoria

El publicador integrado sobre `2dfb400` solo acepta versiones incluidas en
`atlas_core.distribucion.CERTIFICADOS`. Cada alta requiere revisar en Git el
manifiesto y fijar su SHA-256 en esa tabla. Cambiar el archivo junto con el
SHA suministrado por consola no autoriza una versión. La versión
[P0-20261216-A9A0342E](p0-20261216/README.md) conserva su fecha de carpeta
2026-12-15. La rama de certificación F1 registra también
[P0-20261217-B813E0F](p0-f1-20261217/README.md), solo como candidato.
En F1, fecha identifica la carpeta prevista del manifiesto y fecha_paquete
la del ZIP original reutilizado. Si falta fecha_paquete se usa fecha.
El certificado no concede permiso operativo.

Con GitHub y Drive de lectura, comprobar el candidato sin tomar turno,
acceder a Cloud, instalar ni subir el manifiesto. Se puede añadir
`--desktop-recursos` para cotejar una copia local.

```powershell
python actualizar_atlas.py --validar-distribucion --version P0-20261216-A9A0342E
```

Exigir código cero y estado `VALIDADA`. La salida no es un permiso reutilizable.
Al publicar, el CLI vuelve a comprobar el candidato completo y exige además
la copia idéntica del manifiesto en Drive antes de adquirir el turno.
La API `publicar_version` aplica la misma verificación incluso si el llamador
ya tiene un turno. No existe una opción para omitir Desktop. Los descriptores
históricos siguen siendo legibles. Los antiguos arneses de diario remoto
que intentan publicar versiones ficticias sin certificado quedan bloqueados.

## Operación tras integrar

La publicación requiere la [autoridad externa y el Worker con promoción
certificada](PROMOCION_CERTIFICADA_P0.md). La validación de lectura y el
cierre siguen independientes. El publicador carece de una vía alternativa
por la confirmación general de estado.

Usar acceso GitHub de lectura, ATLAS_DRIVE_TOKEN OAuth de lectura de la cuenta propietaria del canal y ATLAS_CLOUD_MOTOR_TOKEN. Mantener secretos fuera de archivos y registros. No usar G: como prueba de recuperación. El cliente de Drive consulta la API en cada verificación. Una denegación, ausencia o divergencia bloquea el paso. Corregir la causa y repetir.

```powershell
python actualizar_atlas.py --publicar --version $version --rama $rama --commit $shaMotor --nivel-minimo $nivel --raiz-atlas $raiz --desktop-recursos $recursosCertificados --manifiesto-drive $idManifiesto --fecha $fecha --sha256 $shaManifiesto
```

El publicador renueva el turno, sube los objetos faltantes, descarga y compara
paquete y descriptor, solicita la firma y vuelve a renovar antes de
promover. Una falla previa a la promoción puede dejar objetos sin
referenciar. Ante PROMOCION_INCIERTA, conciliar la marca y el descriptor
sin reenviar la autorización.
Solo `PUBLICADA` con código cero permite pasar al cierre independiente.

Usar la carpeta resources del candidato. Si se indica una copia local debe coincidir con el paquete reconstruido desde Drive. La publicación cambia el descriptor de actualización automática. Ejecutarla solo en la ventana autorizada. Usar el sha256 del descriptor devuelto en el siguiente paso desde un equipo independiente.

```powershell
python actualizar_atlas.py --cerrar-distribucion --version $version --sha256 $shaDescriptor
```

Exigir salida cero y distribucion VERIFICADA para cerrar. Si falla, mantener distribución pendiente aunque Cloud ya tenga la versión. No autorizar una instalación manual ni retirar material. La reserva técnica y cerrar-trabajo cubren solo el entorno de trabajo. La limpieza automática conserva los contenedores de artefactos incluso después de certificar. El comando no controla borrados manuales ni copias antiguas de la herramienta.

## Actualizar y revertir

En CASA y OFICINA recuperar por separado el commit del kit correspondiente, el ZIP de destino y el ZIP de retorno. Cotejar sus SHA-256, la base instalada y la identidad antes de continuar. Usar el LEEME del commit certificado para la simulación con -Operacion Actualizar, -Paquete y -PaqueteRecuperacion. En CASA incluir -Equipo CASA cuando lo exige el kit. En OFICINA usar únicamente el kit de OFICINA. Conservar el estado y los respaldos que genera el instalador. Aplicar solo con la autorización específica del equipo y los parámetros de confirmación de ese kit.

Si falla la validación, suspender el avance al otro equipo. Seguir la recuperación del kit y ensayar -Operacion Revertir antes de aplicar la reversión autorizada. Verificar de nuevo la pareja anterior, el puente, la custodia y el PULL. Registrar resultados independientes. No inferir éxito en OFICINA desde una validación de CASA ni viceversa.

## Prueba obligatoria de arranque por el acceso directo oficial

Regla vigente desde el 18/12/2026. Ese día, `P0-20261218-D0DEC55` quedó instalada en CASA, pero el acceso directo «Atlas Viajes» no abría Desktop. El acceso directo invoca el lanzador con `-Command "& 'iniciar_atlas.ps1'"`. En ese ámbito, `$LASTEXITCODE = -1` creaba una variable local que ocultaba el código real de Python.

Las 50 + 50 comprobaciones del kit no lo detectaron. En ellas, `Atlas Viajes.exe` era un archivo de texto, el lanzador nunca se ejecutaba y el kit terminaba con «Desktop permanece cerrado». Las pruebas del lanzador lo invocaban con `-File`, una forma en la que el defecto no aparece.

Desde entonces:

- **Código de salida.** `distribucion.procedimientos` rechaza un kit sin `Probar-AccesoDirecto` en `actualizar.ps1` o sin el acceso directo en su LEEME. Solo quedan exentas las tres versiones certificadas antes: `SIN_PRUEBA_DE_ARRANQUE`.
- **Prueba de arranque del kit.** Al terminar, el kit abre el acceso directo oficial (`.lnk`) con el Shell de Windows (`explorer.exe`), igual que un doble clic. Comprueba en el registro de inicio que corrió el Motor instalado y que la ventana de Desktop se abrió. Si no, recupera la base.
- **Validación sintética.** `validar.ps1` repite la misma prueba con un `.lnk` del mismo formato y un ejecutable de prueba compilado. Comprueba que abre cuando corresponde. También comprueba que bloquea ante un kit a medias o con recuperación fallida, un diario ilegible del actualizador y un retroceso local de Motor o Desktop. Un descriptor Cloud anterior debe dar `NO_APLICADA` y abrir el par vigente.
- **Pruebas del Motor.** `tests/test_infra_lanzador.py` incluye la invocación por `-Command`.
- **Instalación por equipo.** No se da por cerrada hasta abrir Desktop desde el acceso directo oficial. Hay que registrar las versiones en ejecución: la línea `Actualización:` con el commit del Motor que corrió y el proceso de Desktop con su ejecutable. No basta con las huellas en disco.

Otra vía conocida sigue abierta: ejecutar `Atlas Viajes.exe` directamente no pasa por el lanzador ni por sus protecciones. Está registrada como pendiente de seguridad y requiere evaluación previa.

## Evidencia del desarrollo aislado del 16 de diciembre

Base de mantenimiento 2322d839a0c06584fa60f307810b4ca704049bc1. Integrar conjuntamente el publicador, atlas_core y la herramienta de mantenimiento después de la actualización de OFICINA. Revisar las copias de mantenimiento instaladas fuera del Motor antes de activar la nueva regla.

- Pruebas de actualización, mantenimiento y distribución bajo SOLO_DATOS_SINTETICOS=1. Tras adaptar la lectura de manifiestos de prueba a las rutas largas de Windows pasaron 50 pruebas y 5 subpruebas. Al reforzar la comprobación de MotorNuevo/Viejo, AsarNuevo/Viejo y PyNuevo/Viejo se repitieron distribución y CompuertaDeVersion con dos casos adicionales, 17 aprobadas en ese subconjunto.
- Recuperación de lectura desde GitHub en repositorios vacíos de CASA 39f284c y OFICINA f15f7cd con actualizar.ps1, LEEME.md y comun_oficina.ps1. Destino 2dfb400 y A9A0342E. Retornos respectivos 2aa84d7 y C4E48B9B, 5e5bef1 y 2A74D1FB.
- Drive y Cloud se simularon para la certificación. Sin publicación Cloud, cambios de canal, instalación ni validación productiva. Ninguna distribución real queda cerrada con estas pruebas.

## Integración del publicador en CASA, 16/12/2026

Se recuperó la reserva `8ce4723` sobre `2dfb400`, con el índice de
`256cbe4` y el árbol de `af81619`. Antes de editar se comprobaron las diez
entradas, ambos árboles y las huellas de los diffs binarios indicadas en
[la custodia](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/742a1b7/docs/CUSTODIA_WIP_P0_INTEGRACION_PUBLICACION_20261216.md).

- Índice SHA-256 `cdfc2cf08da45f780cd0712cbfead835ef0ff56043ab27a0336063dda5d5bc6f`.
- Cambios adicionales SHA-256 `aac83528118a56215cc8fd24032410a976b610d8ab2ed2cdd9793988fd2b15f3`.

En un entorno aislado con raíz y configuración temporales, sin tokens
Cloud o Drive y con `SOLO_DATOS_SINTETICOS=1`, pasaron 108 pruebas y
5 subpruebas. Se usaron Git local de prueba y dobles para Cloud y Drive.

```powershell
python -m pytest -q tests/test_distribucion.py tests/test_actualizacion_atlas.py tests/test_estado_confirmado.py tests/test_escritor_operativo.py tests/test_escritor_global_cierre.py
```

Se comprobó además la salida 1 del CLI para una versión desconocida.
En un ensayo independiente de lectura se ejecutó `validar_candidato`
contra GitHub, incluidos ambos kits en repositorios temporales. Se sustituyó
solo el transporte de Drive por los tres ZIP locales de distribución del
15, 11 y 10 de diciembre, seleccionados por ID, fecha y nombre. Las huellas
de los ZIP y miembros coincidieron. El paquete reconstruido dio SHA-256
`4b0a00fc7e946a5059d96d8998ee9bf35a714903ce776918140f36fef21c221e`.

Este ensayo no acredita disponibilidad actual en Drive ni estado de Cloud.
Sin instalación, publicación, cierre operativo ni cambios a PULL. La regla
rige para este publicador. Las copias antiguas no se actualizaron.
