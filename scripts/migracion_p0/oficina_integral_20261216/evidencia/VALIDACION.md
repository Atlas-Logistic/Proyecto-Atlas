# Validación previa en JAVO

El 16 de diciembre de 2026 se cotejaron los SHA-256 del ZIP, manifiesto, ASAR y puente Python con Drive. CRC correcto. El HTML, decisiones_pendientes_ui.js, soporte_consultas_ui.js, main.js y preload.js coinciden con 95d47b7 al normalizar finales de línea. El ZIP de retorno coincide con la copia remota.

El ensayo de instalación y retorno completó las 45 comprobaciones de resultado_aislado.json. Incluye avance prolongado, bloqueo, fallas inducidas y recuperación fallida seguida de reintento. Las tareas de ensayo admiten alimentación por batería. La simulación real de las 07:10 confirmó PULL 0, custodia v3982, 1795 archivos y 0 diferencias, con 9145 único y permanente.

Desktop completó 76 pruebas con el Motor de destino, incluidas las de renderer y CLI sobre datos sintéticos. De 118 pruebas de Motor y mantenimiento pasaron 112 inicialmente. Los seis casos de archivo y reanudación excedían MAX_PATH en la carpeta temporal predeterminada y pasaron al repetirlos en C:/Atlas/pruebas/p016. Se observó la escritura de ingreso_tiempos.jsonl con lectura OCR y reconciliación focal en un ingreso simulado.

En la serie adicional de rutas, OCR y Revisión hubo 69 aprobadas, una omitida y una incompatibilidad histórica. test_ruta_que_sigue_sin_calcularse_explica_lo_que_falta espera la frase «sin km» y ninguna tarjeta pendiente. El destino certificado sustituye esa frase por la indicación de reintento. Una comprobación separada en la misma situación verificó que no se asignan kilómetros, se conserva el destino confirmado y queda una tarjeta de ruta reintentable. Se preservaron los tests originales y el código certificado.
