# Integración: suspensión documental y resolución de tarjetas

Sin instalar. La rama integra exclusivamente dd656c2 sobre 9e55071; no incluye el prototipo WIP de atribución ni modifica materiales. Desktop acompaña la integración desde 1af8dd0 con 7af51ab.

Validación aislada con Desktop empaquetado real, Motor integrado 8f711b5, Worker local y datos sintéticos: 11/11 comprobaciones. Pestaña oculta y navegación bloqueada; consulta documental del canal y B1 en pantalla informan suspensión; historial sintético idéntico byte por byte; tarjeta de destino visible, vista previa por B1, confirmación ejecutada y tarjeta cerrada. La ruta queda pendiente por planta no confirmada y se informa; el ensayo no acredita cálculo de ruta. Resultado completo en resultado.json. El primer intento tenía un manifiesto de fixture sin referencia a la bandeja; se corrigió y se repitió la prueba completa.

Pruebas focales Motor: 53 aprobadas, 2 fallidas en test_responder_consulta_atlas por consultas relativas a fechas; ambas fallan igual en 9e55071. Desktop: 7/7 en suspensión y resolución de tarjetas.

Paquete de prueba: candidato de tarjetas 02A2B1CACD37FCC67E3428010E7421F3B26CE3474AAC281B0A0D27EB35613ACA (1af8dd0) con solo src/atlas_viajes.html integrado sustituido; asar resultante 504A0387E913E002A9C5676250A7D8CBD2622A253CB19E1FD0593EFB7C091FEB. Lista de entradas idéntica, único contenido diferente ese HTML; consulta_python.py unpacked SHA256 36B58BD4A5BFF4B2EE9C19C4C0DDB4CAE65F502B0648382CF782FC409CD90A75.

Arnés: scripts/validacion_diario_remoto/validar_suspension_tarjetas.py; usa los arneses existentes, copia empaquetada candidata y entorno local de prueba. No ejecutar apuntando a datos reales. La prueba no incluye producción ni instalación.
