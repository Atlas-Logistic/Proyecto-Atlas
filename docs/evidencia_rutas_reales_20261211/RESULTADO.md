# Validacion real aislada de rutas confirmadas - 11/12/2026

Motor 1ffd69c51ba3a3fa283deb98448c9aeedd88f1e1 y Desktop 1f71761c8c65a852abde3d0f3bae98fde3ddd595. No se instalo.

Se copio C:/AtlasTrabajo/Atlas con el dataset y ledger completos, incluidos los asientos originales de las guias 493364 y 493358. Sus hashes fueron iguales antes y despues de copiar, coinciden con la copia y el origen seguia igual al finalizar. No se reconstruyeron los registros humanos. Se uso Worker local con credencial de prueba, custodia y Motor sobre una raiz independiente; no se activo PULL. La geocodificacion y el ruteo fueron de proveedores reales.

Desktop fue una copia empaquetada del candidato integrado de suspension y tarjetas. El ASAR d7bd202b4ef43f9b1540a4fa96c1a0a7ab643f991cb0b35d65c23f5f5995c687 contiene 3780 entradas con el mismo listado y las mismas marcas unpacked que la base; su unico contenido cambiado es src/decisiones_pendientes_ui.js, verificado byte a byte contra Desktop 1f71761. El ejecutable y sus recursos externos se usaron en copia.

Resultado final 18/18: aparece exactamente una tarjeta por guia con su motivo real, ambas visibles en Electron; los asientos originales quedan identicos al regenerar y despues de corregir con B1. Para cada guia se preparo y confirmo una correccion desde su tarjeta: el proveedor devolvio RUTA_CALCULADA, distancia positiva y comuna igual al destino confirmado; solo entonces desaparecio la tarjeta. El ledger conserva tanto el asiento original como la nueva confirmacion de prueba. La variante de 493358 solo agrego el prefijo Avenida a la direccion ya confirmada; fue una correccion de ensayo, no una instruccion para cambiar datos reales.

En el primer ensayo, 493358 recibio la misma direccion que ya tenia confirmada: B1 respondio SIN_CAMBIOS y la revision continuo presente; 493364 ya habia terminado con ruta calculada. Un ensayo previo de preparacion fue rechazado por la guardia de escritor al generar directamente en la raiz protegida de prueba. La ejecucion final genero la bandeja en una etapa aislada anterior a la custodia, sin desactivar la guardia.

Evidencia: resultado.json contiene los 18 checks sin datos privados de las respuestas; huellas.json contiene los hashes de origen. No se incluyen los archivos operacionales. Pruebas anteriores reutilizadas para recalcado posterior, ruta aun pendiente e idempotencia: docs/P0_RUTAS_DESTINOS_CONFIRMADOS_20261211.md. Este ensayo no modifica datos reales ni instalaciones y no autoriza instalacion.
