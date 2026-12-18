# Exposición pública de Proyecto-Atlas · 18/12/2026

## Dictamen

La lectura anónima permitió clonar el historial, incluidas ramas de trabajo. La exposición más clara es la trazabilidad que resulta de combinar documentación, metadatos Git y evidencia de operación. No se confirmó una clave activa. La ausencia de detección no acredita ausencia de secretos. No se validaron credenciales ni se intentó abrir enlaces a documentos privados.

## Alcance y método

Espejo local sin autenticación de las referencias anunciadas antes de publicar esta rama. HEAD de main bce3e98, corte de integración 011d98e y actualización de referencias hasta 12da63c. Se contaron 667 ramas y una etiqueta. Git fsck completo terminó sin errores. Se leyeron 1.321 commits, una etiqueta anotada y 5.294 blobs únicos con rev-list --objects --all y cat-file --batch. Se examinaron mensajes, texto UTF-8 y UTF-16, extensiones, formatos de claves privadas y de proveedores, cabeceras de autorización, URL con credenciales, asignaciones, direcciones, números con dígito verificador, rutas, coordenadas, referencias documentales y servicios remotos. Se revisó el contexto de coincidencias sin imprimir sus valores en este informe.

Las cifras por categoría se solapan. Una versión de un archivo cuenta una vez por objeto, aunque se use en muchas ramas. Las rutas de un objeto compartido se atribuyen al primer nombre devuelto por Git. No son cifras de afectados. Se excluyen objetos inaccesibles desde las referencias anunciadas, forks, cachés, adjuntos externos, acciones de GitHub, artefactos de CI y copias fuera del repositorio.

| Área | Evidencia y valoración |
|---|---|
| Credenciales | 16 blobs con prefijos de proveedor y dos con cabeceras de autorización. Los indicios revisados corresponden a marcadores de prueba o simulaciones. Las contraseñas literales candidatas del corte se concentran en pruebas y validaciones. No se detectaron bloques de clave privada ni URL con usuario y contraseña bajo los patrones analizados. Verificar por separado que las credenciales de ensayo nunca se reutilizaron. |
| Operación | En 011d98e, 467 blobs contienen patrones de folio, guía o transporte y 59 coinciden con pares de coordenadas, incluidas pruebas y código. Hay casos reales descritos en documentación y mensajes de commit. Limitar la publicación de diagnósticos y correlaciones entre personas, recorridos y documentos. |
| Información personal | Seis direcciones distintas en autoría histórica, con valores técnicos y de ejemplo incluidos. Hay rutas de usuario y cadenas compatibles con identificadores nacionales. En la primera captura de 659 ramas, los 27 valores distintos con dígito verificador válido detectados en documentación también aparecen en pruebas. Esa coincidencia no prueba que sean ficticios ni identifica personas. |
| Documentos | Referencias a documentos, recursos Cloud y enlaces de Drive. Cinco blobs del corte contienen enlaces de Drive. No se localizaron PDF, fotos, planillas, bases SQLite ni ZIP por las extensiones revisadas en el espejo. Los enlaces no prueban acceso al contenido. No se consultaron sus permisos ni se descargaron archivos. |
| Dependencia del acceso público | El actualizador consulta origin. El verificador remoto de distribución, la preparación de retornos F1 y ensayos usan GitHub. Las sesiones locales podrían resolver la lectura mediante el gestor Git, pero el acceso anónimo puede ocultar equipos sin identidad. No se comprobó acceso autenticado del otro computador. |

## Acciones propuestas, sin ejecutar

1. Revisar privadamente los casos reales y retirar de los próximos respaldos públicos capturas, listados identificables y salidas sin filtrar. Publicar evidencia sintética y totales. Conservar evidencia detallada solo en un destino autorizado.
2. Antes de cambiar visibilidad, probar lectura no interactiva con identidades separadas en CASA, OFICINA, verificador y publicador. Revisar origin, recuperación desde equipo vacío, clones, subprocesos y enlaces de documentación. Mantener disponible un retorno verificado sin red.
3. Someter a decisión del titular la visibilidad y el tratamiento de la historia. Restringir el repositorio no elimina copias anteriores. Ante una credencial real confirmada, priorizar su revocación coordinada y revisar uso. Cualquier rotación, cambio de permisos o reescritura del historial requiere autorización aparte.

No se cambiaron permisos, visibilidad, credenciales ni historia de ramas existentes. El informe omite valores, nombres de personas e identificadores de operaciones.
