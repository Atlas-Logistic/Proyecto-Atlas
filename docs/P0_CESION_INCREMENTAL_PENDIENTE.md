# Avance experimental: cesion de recuperacion incremental (2026-12-03)

Estado: INCOMPLETO. No integrar ni instalar como solucion final del bloqueo B1.
Base: Motor bf6551e. No se toco el generador de informes reservado a Code.

Se consulta la solicitud del operador durante la planificacion, entre lecturas y antes de publicar el lote. Si hay solicitud, se descartan las propuestas que todavia estan en memoria, sin escribir dataset ni ledger; el indicador local de intervalo vuelve a su valor previo para que un ciclo posterior pueda reintentar. PULL registra la fase cedida y su contexto de escritor se cierra normalmente. La lectura OCR en curso no se interrumpe, y la espera por cerrar el proveedor o por una publicacion ya iniciada no queda acotada por este cambio.

Validacion sintetica: 60 pruebas focales aprobadas, incluyendo recuperacion incremental, coexistencia Desktop/PULL, exclusion local y bloques de publicacion. Una prueba verifica que ceder tras una lectura no altera dataset/ledger y que una pasada posterior aplica las recuperaciones; otra verifica que no se retrasa la siguiente pasada. Microensayo `python -m scripts.validacion_cesion_incremental.medir`, sin procesos PULL/Desktop ni Cloud, dos lecturas simuladas de 0,2 s: sin cesion 0,453 s y dos lecturas; con cesion 0,203 s y una lectura, dataset intacto. No es una medicion de latencia real ni reproduce los cuatro minutos de la guia 492926.

Falta para completar el encargo:
- Reproducir la contencion real con PULL y Desktop, Motor y custodia/Worker aislados, y medir la espera antes/despues sobre el caso 492926 sin datos operacionales.
- Disenar consultas y vistas previas sobre una instantanea comprobada del ultimo estado confirmado. La vista previa actual escribe tokens en acciones_operacionales.json y el estado de conversacion en la raiz operacional; no se puede simplemente omitir el turno o leer archivos publicados mientras se actualizan. Al confirmar, volver a tomar el escritor, alinear y verificar vigencia sin perder el token ni aceptar un preview obsoleto.
- Demostrar ausencia de inanicion bajo flujo sostenido de solicitudes, reanudacion de PULL y Mobile, exclusividad, caidas, sincronizacion y recuperacion entre equipos; acotar o declarar la espera de un OCR en curso.

No se ejecuto PULL productivo, no se usaron credenciales reales ni se instalo nada. Esta rama es un avance revisable, no acredita que el problema del usuario este resuelto.
