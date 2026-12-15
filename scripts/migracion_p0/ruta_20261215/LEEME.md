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

En una copia separada de kit/p0-ruta-20261215, desde esta carpeta, con Desktop cerrado normalmente, sin operaciones y tras un ciclo PULL correcto, ejecutar en PowerShell.

~~~powershell
$p = @{
  Equipo = 'CASA'
  Paquete = 'C:\Atlas\distribucion-20261215\desktop-95d47b7-a9a0342e.zip'
  PaqueteRecuperacion = 'C:\Atlas\distribucion-20261211\desktop-08f5c92-c4e48b9b.zip'
}
.\actualizar.ps1 @p
.\respaldar.ps1 -Equipo CASA
.\actualizar.ps1 @p -Aplicar -Confirmo ACTUALIZAR-P0-RUTA
~~~

Detenerse ante cualquier error. Conservar el estado actualizacion_ruta_20261215.json, los directorios respaldo-datos-ruta-* y respaldo-p0-ruta-* en %LOCALAPPDATA%\Atlas, la rama respaldo/antes-p0-ruta-* y los reportes de D:\Atlas-archivo\CASA. El instalador comprueba el fin del PULL, el escritor, custodia sin diferencias, identidad y la excepción permanente exacta del diario 9145.

Para volver a la versión anterior, cerrar Desktop, esperar el fin de operaciones y ejecutar la simulación y el retorno del código. No restaurar el dataset sobre cambios legítimos posteriores.

~~~powershell
.\actualizar.ps1 -Equipo CASA -Operacion Revertir
.\actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-P0-RUTA
~~~

Si la recuperación previa quedó interrumpida, usar la misma orden con -Operacion Recuperar. Comprobar los procesos programados, la custodia, el diario 9145 y los viajes después de cualquier cambio.
