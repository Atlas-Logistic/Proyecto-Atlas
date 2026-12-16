# Certificación operativa P0 · CASA · 16 de diciembre de 2026

**Activación bloqueada.** La compuerta de [6085fd0](../atlas_core/distribucion.py)
valida el candidato que apunta al Motor 2dfb400. Ese Motor aún contiene el
publicador anterior. La entrega por sí sola no instala la compuerta.
Faltan el manifiesto certificado en Drive y una garantía del servidor que
impida aceptar descriptores desde publicadores sin certificar.

Reserva documental f1cf85a. Alcance de solo lectura. No se ejecutaron el
actualizador, la publicación, el cierre, los kits ni el mantenimiento.
No se tomó turno, interrumpió PULL, cambió el canal, escribió en Cloud,
instaló, migró ni incorporó ac70767. Se omiten secretos, rutas de datos,
identidades y contenido del inventario operativo.

## 1. Drive · acceso parcial

Se recorrieron los padres hasta Mi unidad/Atlas_plataforma/distribucion/desktop
y se descargaron los cuatro originales mediante el conector autenticado de
Drive. Los tamaños devueltos por la descarga y los SHA-256 de la API se
cotejaron con el [certificado en Git](p0-20261216/manifiesto.json) y la
[evidencia histórica](p0-20261216/README.md). Los enlaces requieren acceso.

| Fecha y objeto | Bytes | SHA-256 informado por Drive |
|---|---:|---|
| [15/12 destino](https://drive.google.com/file/d/1FnYpYd8_7r_dxXuHPhxIKdnftMvYPBZ_/view?usp=drivesdk) | 8890842 | `e9cb52a7f44795d09b6b310b301f22700c21026e9cf7014141d81ebd2fedb042` |
| [11/12 retorno CASA](https://drive.google.com/file/d/1oXdUYfhLVeJzLJL21ntvXMPghlQGJbG2/view?usp=drivesdk) | 8890283 | `81f4d1ca82acd94bc18e1fc312e9208a87d5013bf50e509deb5889be229c4e84` |
| [10/12 retorno OFICINA](https://drive.google.com/file/d/1KlvV72SnQM_s7DEgxVmDLaAtbzaPUIis/view?usp=drivesdk) | 8872959 | `3634bf48d56968b503db5684704071aa8f3afb5ed21dd8260b89359afb56829f` |
| [15/12 histórico](https://drive.google.com/file/d/1ZCsimE9FARde6XmVsXx6JkzL0RN_FIO2/view?usp=drivesdk) | 1039 | `03578f4849fe9008d3281317a3d0f3b02aac90c43e1d3cdc6bb3fba6cffa4dfe` |

**Bloqueo reproducible.** La carpeta `1A2BJQmheVF0s26-6FrGR9TRYYV0X8i5h`
contiene el ZIP y `manifiesto-95d47b7-a9a0342e.json`. La búsqueda por ese
padre, nombre exacto `manifiesto.json` y `trashed = false` devolvió cero
resultados. Se requieren 4126 bytes y SHA-256
`eec8915371570d12a750fae54f5f3b6cf8eb82e863c6c7e452084a386c63f281`.
Renombrar el histórico no sirve. El conector no acredita la identidad OAuth
del proceso publicador. En CASA faltaba ATLAS_DRIVE_TOKEN en el entorno.
Queda repetir con esa identidad la descarga, el cálculo local de hashes y
la inspección de miembros. La validación del candidato por sí sola no
comprueba el manifiesto remoto.

## 2. GitHub · aprobado

Se exigió coincidencia de la punta completa con `git ls-remote --exit-code`
en las ramas del certificado. Se recuperaron ambos kits en repositorios
temporales y se comprobaron instrucciones, dependencias y valores de
destino y retorno mediante `procedimientos`, sin ejecutar PowerShell descargado.

| Referencia | Motor o kit en Proyecto-Atlas | Desktop en Atlas-Viajes-Desktop |
|---|---|---|
| Destino | [2dfb400](https://github.com/Atlas-Logistic/Proyecto-Atlas/commit/2dfb400c1322c0965b1ea2960d266814051e0843) | [95d47b7](https://github.com/Atlas-Logistic/Atlas-Viajes-Desktop/commit/95d47b748b43c536e1294a7344f815f501dee263) |
| Retorno CASA | [2aa84d7](https://github.com/Atlas-Logistic/Proyecto-Atlas/commit/2aa84d7e5b298b2a65069157af157d8f965db73f) | [08f5c92](https://github.com/Atlas-Logistic/Atlas-Viajes-Desktop/commit/08f5c92d82df6fcc597128a8f586913efb9d2630) |
| Retorno OFICINA | [5e5bef1](https://github.com/Atlas-Logistic/Proyecto-Atlas/commit/5e5bef1f659bbf931422c3aff906a0d27568a2db) | [bc804ce](https://github.com/Atlas-Logistic/Atlas-Viajes-Desktop/commit/bc804ce1653f2cef27f4ac6b4eb3b5dc1a3bd49c) |
| Kit CASA | [d768dcb](https://github.com/Atlas-Logistic/Proyecto-Atlas/commit/d768dcb8747c4965f1138b17b7b2daa6b0594416) | — |
| Kit OFICINA | [f15f7cd](https://github.com/Atlas-Logistic/Proyecto-Atlas/commit/f15f7cd62010f82205ab568b0a8c2a51d9d320e4) | — |

Las ocho puntas pueden cambiar. Repetir antes de cualquier operación.

## 3 y 4. Cloud y custodia · lectura aprobada

Dos pares de GET autenticados con el cliente HTTP configurado como el Motor
de CASA. Horas UTC de las respuestas 200 del 16/12. Una primera consulta
con el agente HTTP genérico había devuelto 403.

| GET bajo /api/motor/ | Primera lectura | Segunda lectura |
|---|---|---|
| escritor/estado | 18:19:08, vigente falso, época 12755 | 18:20:35, vigente falso, época 12756 |
| estado/manifiesto | 18:19:09, marca 4122, mínimo 2, 2110 entradas | 18:20:36, mismos valores |

En ambas faltó la ruta exacta `.atlas_custodia/version/vigente.json`.
En la segunda tampoco hubo otras entradas bajo ese prefijo de versión.
No hay descriptor vigente para la empresa consultada, SHA que descargar
ni nivel mínimo impuesto por descriptor. Esto no prueba ausencia histórica.
La época cambió entre lecturas. No se deduce disponibilidad continua.

El [Motor instalado](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/2dfb400/atlas_core/actualizacion_atlas.py)
implementa nivel de custodia 1, igual al candidato. Su protocolo 3 satisface
el mínimo Cloud 2. Son controles independientes. Se requieren además
turno local, escritor admitido y vigente, custodia alineada y marca base
actual. El código revisado contempla prioridad del último escritor por
10 minutos. [El publicador integrado](../atlas_core/actualizacion_atlas.py)
impide bajar el nivel o repetir la versión vigente, renueva el turno y
relee ambos objetos antes de confirmar. Nada de esto acredita hoy una
escritura exitosa. No se solicitó ni se ensayó.

## 5 y 7. Copias y compatibilidad por equipo

**CASA, lectura directa.** Motor `C:\Atlas\Proyecto-Atlas` en 2dfb400.
CLI, módulo publicador y estado confirmado sin diferencias frente a HEAD.
En `%LOCALAPPDATA%\Programs\Atlas Viajes\resources` coincidieron las
huellas completas del certificado para app.asar (A9A0342E) y
app.asar.unpacked/src/consulta_python.py (36B58BD4). El destino ya está
instalado. No existe `%LOCALAPPDATA%\Atlas\actualizacion\version_instalada.json`.
Con recursos predeterminados, [_al_dia](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/2dfb400/atlas_core/actualizacion_atlas.py#L281-L290)
también exige la huella del paquete registrada. El primer descriptor podría
reaplicar Desktop aunque los archivos coincidan. No fabricar ese registro.

La tarea de almacenamiento estaba Ready y apunta mediante lanzar_periodico.vbs
a `%LOCALAPPDATA%\Atlas\herramientas\almacenamiento\mantenimiento_almacenamiento.py`
en modo aplicar. Instalación 0b33c67804ee08f7357becf031b0934d9a610e10,
SHA-256 real `52643ea05b5447f7655c5d144f507573bac78c834286fd932d98748570cdd31d`,
igual al registro. La tarea técnica independiente estaba deshabilitada.
La consulta de argumentos de tareas no encontró invocación directa de
`actualizar_atlas` ni `--publicar`. No descarta envoltorios indirectos.

**OFICINA, evidencia remota.** [Comprobación del 16/12](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/89065d1/COORDINACION.md)
y [evidencia de JAVO](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/f15f7cd/scripts/migracion_p0/oficina_integral_20261216/evidencia/JAVO.md).
Motor Proyecto-Atlas-Estable bajo Desktop\MBT\Proyecto en 2dfb400,
publicador anterior, Desktop 95d47b7, ASAR A9A0342E y puente 36B58BD4.
Mantenimiento adaptado desde 0b33c67 en
`C:\Atlas\mantenimiento-oficina-0b33c67`, programado a las 03:40 con
inicio diferido. [Auditoría](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/2b0785a/docs/auditoria_integral_20261216/INVENTARIO_MAESTRO_ATLAS.md)
pendiente de primera ejecución programada. No se accedió a ese PC.
Faltan inventario vivo, hashes completos actuales, acciones de tareas,
registro local del actualizador y estado de recuperación de OFICINA.

Las dos parejas concuerdan con el destino según la evidencia disponible.
Las bases antiguas de los kits son específicas de cada equipo. No se
debe ejecutar Actualizar sobre el destino ya presente. Para revertir
hacen falta estado y respaldos válidos de cada equipo, además del ZIP.
Ni la coincidencia ni la recuperación de los kits demuestran reversión.

**Conservación.** El mantenimiento de 0b33c67 carece de la protección de
artefactos de [101a029](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/101a029/scripts/almacenamiento/mantenimiento_almacenamiento.py)
(blob 094aa1fdf8f8240f26ba897ee9e3e998b43a3349). Esa herramienta está
fuera del árbol de 6085fd0. No publica descriptores, pero una limpieza
antigua puede retirar material de retorno. Liberar la reserva no lo autoriza.

## 6. Rutas que eluden la comprobación

- Los dos publicadores instalados y las copias del anexo permiten llegar
  al publicador anterior por CLI o API Python. Los arneses históricos
  de scripts/validacion_diario_remoto también invocan publicaciones
  ficticias. No ejecutarlos con acceso operativo. Clones, respaldos y
  reversiones pueden reintroducir código anterior. La mera presencia de
  archivos no prueba uso ni permisos.
- En [dd8b61e](https://github.com/Atlas-Logistic/Atlas-Mobile-Cloud/blob/dd8b61e/src/worker.js#L995-L1025)
  y [52c3a77](https://github.com/Atlas-Logistic/Atlas-Mobile-Cloud/blob/52c3a77/src/worker.js#L995-L1025)
  la confirmación general de estado acepta rutas válidas, incluso bajas,
  bajo escritor y versión base vigentes. Comprueba presencia de objetos
  sin exigir certificado para la ruta del descriptor. Un cliente con
  esos permisos puede evitar la validación local. La última
  [traza histórica](https://github.com/Atlas-Logistic/Atlas-Mobile-Cloud/blob/33f90c4/docs/CONSOLIDACION_CLOUD_20261207.md)
  no identifica con certeza el Worker activo hoy. No se hizo una prueba
  de escritura ni se afirma que se haya explotado esta vía.
- El arranque de scripts/iniciar_atlas.ps1 consume el descriptor. Los
  kits manuales pueden cambiar archivos fuera del canal automático.
  Son superficies de instalación distintas. Controlar también los
  permisos administrativos de despliegue, D1 y R2. No se auditó su
  asignación efectiva.

## Decisión y secuencia mínima para otra ventana autorizada

1. **Cerrar primero la vía general en Cloud.** Identificar el Worker
   activo y cotejar su código y permisos. Reservar en servidor la ruta del
   descriptor, incluidas sustitución y baja, frente a todo escritor
   ordinario, incluso en lotes mixtos. Mantener disponibles las demás
   escrituras de PULL. Usar una sola vía de promoción con autoridad
   separada, inaccesible a credenciales ordinarias. Verificar en servidor
   una autorización vinculada a empresa, versión, certificado, Motor,
   paquete, nivel y marca previa, con protección contra reutilización.
   Conservar lease, comprobación de objetos y actualización atómica.
   El cliente 6085fd0 usa la vía general y requiere adaptar la promoción
   a ese contrato. Probar antes en aislamiento el rechazo de ambos
   publicadores antiguos, del cliente genérico y de bajas, y comprobar
   que PULL sigue funcionando. Subir solo el número de protocolo o
   actualizar los ejecutables locales no basta.
2. **Separar publicador y destino.** Mantener una sola copia controlada
   del publicador validado fuera del Motor que se actualiza o revierte.
   Retirar permisos y accesos de publicación de copias anteriores,
   incluidos automatismos y recuperación. Actualizar o aislar ambas
   herramientas de almacenamiento antes de confiarles artefactos.
   Revalidar configuración propia, tarea, simulación y protección en
   cada PC. No borrar worktrees ni respaldos de terceros.
3. **Completar el canal.** Con autorización, depositar el certificado
   exacto como manifiesto.json en la fecha de destino sin sobrescribir
   el histórico. Registrar ID y verificar sus bytes con la identidad
   oficial. Repetir las ocho puntas, los tres paquetes, los kits y
   `--validar-distribucion`. Releer descriptor, protocolo y nivel.
   Ensayar en copias aisladas el primer arranque sin registro y los
   retornos. Si solo se pretende activar la protección, detenerse aquí.
4. **Solo con autorización de publicación aparte**, revalidar ambos
   equipos, respaldos, diarios, custodia y ventana de escritura.
   Confirmar únicamente tras la validación completa del manifiesto remoto
   y objetos. Ante respuesta incierta, releer la marca antes de reintentar.
   Ejecutar el cierre desde otro entorno y acreditar por separado
   cualquier instalación, arranque, PULL y retorno. Si falla un control,
   mantener la promoción bloqueada sin reabrir la vía antigua.

## Anexo. Inventario reproducible de CASA

Se buscaron archivos regulares con los nombres del CLI, módulo y
mantenimiento en C:\Atlas, C:\AtlasTrabajo, %LOCALAPPDATA%\Atlas,
%LOCALAPPDATA%\Programs\Atlas Viajes, Downloads y Documents del perfil,
incluidos ocultos e ignorados, excluyendo .git. Sin abrir archivos
comprimidos ni seguir enlaces. Las versiones son prefijos de blob Git
normalizado a LF. Se encontraron 51 pares antiguos y dos integrados
(este diagnóstico y p0-integracion-publicacion-20261216, ambos bajo
C:\Atlas\pruebas, blobs 12f1e4fbad25 y 87a27536adee). Ningún módulo
huérfano. El único mantenimiento hallado fue el instalado.

Cada raíz contiene actualizar_atlas.py y atlas_core/actualizacion_atlas.py.

50 pares con blobs b588234efbf9 y 8b09698bb94f

~~~text
C:\Atlas\kit-comercial-20261209
C:\Atlas\Proyecto-Atlas
C:\Atlas\pruebas\alta-chofer-desktop-20261209\motor
C:\Atlas\pruebas\alta-vehiculo-desktop-20261209\motor
C:\Atlas\pruebas\asignacion-rigido-20261209\motor
C:\Atlas\pruebas\atribucion-incidencias-20261210\motor
C:\Atlas\pruebas\b1-lote-cache-20261210\motor
C:\Atlas\pruebas\b1-materiales-p1-2-2-20261201\motor
C:\Atlas\pruebas\b1-rut-p1-2-4-20261201\motor
C:\Atlas\pruebas\consolidacion-casa-20261210\motor
C:\Atlas\pruebas\consolidacion-motor-operacional-20261207\motor
C:\Atlas\pruebas\desasignacion-20261209\motor
C:\Atlas\pruebas\identidad-admin-cloud-20261207\motor
C:\Atlas\pruebas\instalacion-alta-vehiculo-casa-20261209\ensayo\motor
C:\Atlas\pruebas\instalacion-casa-consolidada-20261210\kit
C:\Atlas\pruebas\instalacion-casa-consolidada-20261210\validacion-2\CASA\motor
C:\Atlas\pruebas\instalacion-casa-destinos-lote-20261210\ensayo\motor
C:\Atlas\pruebas\instalacion-casa-destinos-lote-20261210\kit
C:\Atlas\pruebas\instalacion-desasignacion-casa-20261209\ensayo\motor
C:\Atlas\pruebas\instalacion-desasignacion-casa-20261209\kit
C:\Atlas\pruebas\instalacion-p0-raices-casa-20261209\ensayo\motor
C:\Atlas\pruebas\integracion-suspension-20261211\motor
C:\Atlas\pruebas\kit-comercial-20261209\motor
C:\Atlas\pruebas\p0-503-20261201\kit
C:\Atlas\pruebas\p0-503-20261201\motor
C:\Atlas\pruebas\p0-actualizador-accesos-20261207\motor
C:\Atlas\pruebas\p0-b1-consulta-20261207\motor
C:\Atlas\pruebas\p0-b1-lectura-confirmada-20261207\motor
C:\Atlas\pruebas\p0-b1-seguro-20261207\motor
C:\Atlas\pruebas\p0-compresion-20261204\base
C:\Atlas\pruebas\p0-compresion-20261204\motor
C:\Atlas\pruebas\p0-compresion-incompleteread-20261204\base
C:\Atlas\pruebas\p0-compresion-incompleteread-20261204\motor
C:\Atlas\pruebas\p0-compresion-realista-20261204\motor
C:\Atlas\pruebas\p0-diario-503-20261202\base
C:\Atlas\pruebas\p0-diario-503-20261202\kit
C:\Atlas\pruebas\p0-diario-503-20261202\motor
C:\Atlas\pruebas\p0-integracion-compresion-20261207\motor
C:\Atlas\pruebas\p0-multiempresa-raices-20261209\motor
C:\Atlas\pruebas\p0-preparar-actualizador-20261204\motor
C:\Atlas\pruebas\p0-reversion-recuperacion-20261204\base
C:\Atlas\pruebas\p0-reversion-recuperacion-20261204\compresion
C:\Atlas\pruebas\p0-reversion-recuperacion-20261204\motor
C:\Atlas\pruebas\resolucion-tarjetas-20261210\motor
C:\Atlas\pruebas\revisiones-duplicadas-destino-20261210\control
C:\Atlas\pruebas\revisiones-duplicadas-destino-20261210\motor
C:\Atlas\pruebas\rutas-reales-confirmadas-20261211\ejecucion\mundo\pc-real\motor
C:\Atlas\pruebas\rutas-reales-confirmadas-20261211\ejecucion-2\mundo\pc-real\motor
C:\Atlas\pruebas\rutas-reales-confirmadas-20261211\ejecucion-3\mundo\pc-real\motor
C:\Atlas\pruebas\suspender-incidencias-20261210\motor
~~~

1 par con blobs 6311dfa34bea y e27208f71b90

~~~text
C:\Atlas\pruebas\p0-version-obligatoria-20261207\motor
~~~
