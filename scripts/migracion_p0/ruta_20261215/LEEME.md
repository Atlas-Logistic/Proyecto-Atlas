# Recalcular ruta en CASA · 15 de diciembre de 2026

Este kit deriva de 5716240 y 845ff29. Usa el instalador conjunto de CASA y el respaldo de datos y reportes por SHA-256. Solo admite CASA. La base de reversión es Motor 2aa84d7 y Desktop 08f5c92 (ASAR C4E48B9B).

| Componente | Integración verificada |
| --- | --- |
| Motor | integracion/p0-ruta-20261215 · 2dfb400c1322c0965b1ea2960d266814051e0843 |
| Desktop | integracion/p0-ruta-20261215 · 95d47b748b43c536e1294a7344f815f501dee263 |
| ASAR | a9a0342e340fdd5873f30b619022017412d7fdf77bbe1a92d132ef28c3695922 |
| ZIP | e9cb52a7f44795d09b6b310b301f22700c21026e9cf7014141d81ebd2fedb042 |

## Uso

En Revisión, pulsa **Recalcular ruta**. En B1 escribe «Recalcular ruta guía 473425». Una dirección ya confirmada sigue vigente. Si hay un único punto confirmado, la propuesta puede incluir otras guías pendientes con la misma dirección numerada y comuna. Revisa los folios antes de confirmar. Para limitar el alcance escribe «Recalcular ruta 473425 solo».

Si aparecen ubicaciones distintas, revisa las tablas de destinos duplicados. La consulta no fusiona ni elige puntos. Solo un operador con evidencia puede proponer una elección en B1. Si falta planta, completa primero el origen. Si falla el servicio, consulta la causa y vuelve a intentarlo cuando se resuelva. El intento manual vuelve a comprobar los datos y no depende del plazo de reintento automático.

## Instalación y retorno

Esta entrega deriva directamente del kit CASA `39f284caa74bddc876db1f8db7e7fbd4144063fe`. Usar una copia separada de `entrega/p0-20261216/kit-casa-respaldo` completa, con el auxiliar y manifiesto de oficina_acumulada. Las evidencias de instalación anteriores corresponden al kit original.

Desde esta carpeta, con Desktop cerrado normalmente, sin operaciones y tras un ciclo PULL correcto, elegir una carpeta privada existente con espacio suficiente en un disco local o extraíble, preferiblemente independiente. Usar una ruta completa, fuera de las raíces de datos, Motor, Desktop y el kit, sin enlaces ni sincronización con servicios externos. Indicar los dos ZIP certificados por su ruta local.

~~~powershell
$p = @{
  Equipo = 'CASA'
  Paquete = Read-Host 'Ruta de desktop-95d47b7-a9a0342e.zip'
  PaqueteRecuperacion = Read-Host 'Ruta de desktop-08f5c92-c4e48b9b.zip'
  RaizRespaldoReportes = Read-Host 'Carpeta de respaldo de reportes'
}
.\actualizar.ps1 @p
if (-not $?) { throw 'Revisar la simulación antes de continuar' }
.\actualizar.ps1 @p -Aplicar -Confirmo ACTUALIZAR-P0-RUTA
~~~

La simulación no copia datos. Al aplicar, el instalador comprueba el fin del PULL, el escritor, custodia sin diferencias, identidad y la excepción permanente exacta del diario 9145. Con las tareas pausadas ejecuta obligatoriamente respaldar.ps1 antes de cambiar Motor o Desktop. Si el origen reportes/vigentes no es accesible, el destino es inválido o falla una copia o su verificación, detenerse y revisar el error. Un intento nuevo crea un respaldo separado.

Conservar en %LOCALAPPDATA%\Atlas el estado actualizacion_ruta_20261215.json y los directorios respaldo-datos-ruta-* y respaldo-p0-ruta-*. Conservar también la rama respaldo/antes-p0-ruta-* y la carpeta *-reportes-vigentes creada en el disco elegido. El campo respaldo_datos del estado identifica verificacion.json y su SHA-256. Comprobar esa huella antes de usarlo. Verificar destinos_maestros.json con catalogo_sha256 y ambos MANIFIESTO_SHA256.txt con operacion_sha256 y reportes.sha256. Cada línea indica la huella y la ruta relativa a la carpeta del manifiesto. Recuperar en una carpeta separada y comparar antes de decidir qué datos conservar.

Para volver a la versión anterior, cerrar Desktop, esperar el fin de operaciones y ejecutar la simulación y el retorno del código. No restaurar el dataset sobre cambios legítimos posteriores.

~~~powershell
.\actualizar.ps1 -Equipo CASA -Operacion Revertir
.\actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-P0-RUTA
~~~

Si la recuperación previa quedó interrumpida, usar la misma orden con -Operacion Recuperar. Comprobar los procesos programados, la custodia, el diario 9145 y los viajes después de cualquier cambio.
