# Ingreso manual | CASA | 15 de diciembre de 2026

Este kit deriva de 707babd. Solo avanza Motor de 2df493c a 2aa84d7. Conserva Desktop C4E48B9B y consulta_python 36B58BD4. La versión de retorno incluye la recuperación de transportes nuevos Mobile.

Ejecutar en PowerShell desde esta carpeta de una copia separada de la rama kit/p0-ingreso-manual-20261215. Verificar que nadie esté usando Atlas, cerrar normalmente y esperar al fin del ciclo PULL. No interrumpir operaciones. Simular primero.

~~~powershell
.\actualizar.ps1 -Equipo CASA
.\actualizar.ps1 -Equipo CASA -Aplicar -Confirmo ACTUALIZAR-INGRESO-MANUAL
~~~

El kit valida ambas ramas remotas, identidad, custodia y diario 9145. Conserva el catálogo y archivos operacionales bajo %LOCALAPPDATA%\Atlas\respaldo-ingreso-manual-*, una rama de respaldo y los reportes verificados en D:\Atlas-archivo\CASA. Preservar el archivo de estado %LOCALAPPDATA%\Atlas\actualizacion_ingreso_manual_20261215.json y los respaldos.

Con Desktop cerrado y sin operaciones, para volver a 2df493c usar

~~~powershell
.\actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-INGRESO-MANUAL
~~~

Si la recuperación automática falla, mantener las tareas pausadas, revisar el registro y corregir la causa. Reintentar con la misma orden cambiando Revertir por Recuperar. La reversión cambia la versión del Motor y conserva los datos actuales.

Al terminar comprobar Desktop, PULL, custodia, diario y guía 493585. El siguiente ingreso manual registra tiempos por etapa en %LOCALAPPDATA%\Atlas\diagnostico\ingreso_tiempos.jsonl salvo ruta configurada mediante ATLAS_DIAGNOSTICO_DIR. El archivo se crea al registrar un ingreso.

Para reproducir la prueba aislada usar una carpeta nueva bajo C:\Atlas\pruebas y el Python del Motor.

~~~powershell
.\validar.ps1 -Equipo CASA -Base C:\Atlas\pruebas\ensayo-ingreso-manual -Repo C:\Atlas\Proyecto-Atlas -Python C:\Atlas\Proyecto-Atlas\.venv\Scripts\python.exe
~~~
