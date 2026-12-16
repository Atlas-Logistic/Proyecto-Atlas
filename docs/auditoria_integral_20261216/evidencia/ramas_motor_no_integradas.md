# Ramas de origin con código no integrado en producción (16/12/2026)

Generado en sólo lectura desde OFICINA tras `git fetch`.

- **Motor**, contra `2dfb400`. Cuenta commits con `git log --cherry-pick --right-only --no-merges 2dfb400...<rama> -- atlas_core '*.py' '*.ps1' scripts`.
- **Desktop**, contra `95d47b7`, con el mismo criterio sobre `main.js preload.js src scripts *.js` (excluye `test`).

**Advertencia.** Un commit contado aquí puede estar integrado con otro patch: un cherry-pick con conflictos o una reintegración. Las funciones confirmadas como ausentes o presentes están en el inventario, §3–4.

Columnas: fecha · commits no equivalentes · archivos de código en el diff · rama · punta · asunto.

## Motor (157 ramas)

```
2026-12-16|9|10|origin/docs/verificacion-drive-20261216|35aca37|Liberar reserva de verificación remota
2026-12-16|3|5|origin/feat/motor-ingreso-multiempresa-20261119|ae520b1|docs: reservar auditoría integral de Atlas (sólo lectura)
2026-12-16|2|1|origin/kit/oficina-p0-integral-20261215|f15f7cd|Documentar instalación, recuperación, PULL y limpieza de JAVO
2026-12-16|1|9|origin/feat/p0-reproceso-evidencia-fotografica-20261216|ac70767|feat(motor): P0 reprocesar guías existentes con nuevas fotografías
2026-12-16|10|10|origin/feat/p0-compuerta-distribucion-20261216|767f879|Liberar reserva de referencias del retorno de OFICINA
2026-12-15|22|14|origin/kit/p0-ruta-20261215|39f284c|Verificar instalación CASA, huellas, retorno, Electron, PULL y diario 9145
2026-12-15|20|14|origin/kit/p0-ingreso-manual-20261215|845ff29|Documentar PULL, custodia, diario y guía 493585 tras instalar en CASA
2026-12-14|8|7|origin/feat/mantenimiento-almacenamiento-automatico-20261214|2322d83|Almacenamiento: activación en CASA (instalación fuera del Motor, primer mantenimiento, tarea diaria)
2026-12-14|3|2|origin/test/acceso-integral-desktop-20261214|0bb9407|docs: acreditar cambio de empresa por menú nativo
2026-12-14|1|0|origin/fix/ruta-tecnica-revalidacion-20261214|4f43f1a|test(rutas): verificar recuperación de destino confirmado
2026-12-14|1|0|origin/fix/acceso-empresarial-mbt-20261214|3cfb084|test(identidad): verificar acceso empresarial MBT
2026-12-14|18|14|origin/kit/transporte-nuevo-mobile-20261214|707babd|Kit transporte nuevo Mobile: instalacion real CASA 18:56 y 493585 confirmada en el reporte
2026-12-14|15|12|origin/kit/retencion-reportes-20261214|882b910|Kit retencion de reportes: instalacion real CASA 13:58 y dos primeros ciclos verificados
2026-12-14|13|12|origin/kit/consolidacion-entregas-20261214|902ecc1|Kit consolidacion de entregas: instalacion real CASA 12:59 y viaje 0000370628 recuperado
2026-12-14|11|9|origin/kit/normalizacion-direcciones-20261214|3d5aa3d|Kit normalizacion v2: instalacion real CASA 11:57 y recuperacion de 463990 verificada
2026-12-11|8|7|origin/kit/destinos-duplicados-20261211|bf809d1|Kit destinos duplicados: instalacion real CASA 11/12 20:21 verificada
2026-12-11|5|5|origin/kit/consolidada-rutas-20261211|5716240|Kit consolidada rutas: instalación real CASA 11/12 verificada
2026-12-11|4|3|origin/feat/mantenimiento-almacenamiento-20261211|fb5fc14|Evidencia: limpieza real CASA 11/12 (80,6 GB liberados, sin diferencias)
2026-12-11|3|2|origin/kit/consolidada-material-suspension-20261211|dfe766a|Kit consolidada MS: instalación real CASA 11/12 verificada
2026-12-11|1|1|origin/test/rutas-reales-confirmadas-20261211|c6cec63|Validar rutas confirmadas con estado real aislado
2026-12-10|2|1|origin/fix/p0-descarga-objetos-20261210|949cbe4|fix(custodia): inactividad de 60 s en descargas GET de objetos (P0 10/12)
2026-12-10|1|3|origin/wip/atribucion-incidencias-incompleta-20261210|07c984e|WIP: preservar atribucion documental incompleta
2026-12-10|1|0|origin/integracion/consolidacion-motor-desktop-20261210|6ab267e|docs(consolidacion): Motor f638430 + descargas P0 con Desktop bc804ce (10/12)
2026-12-10|17|3|origin/kit/casa-destinos-lote-cache-20261210|1e14de0|Kit CASA destinos+lote: instalación real 10/12 17:01 (98aaf4c), evidencia y primer PULL
2026-12-10|13|3|origin/kit/casa-consolidada-20261210|99a438c|Kit CASA consolidada: cierre verificado (acceso, credenciales, PDF, PULL y custodia)
2026-12-10|10|3|origin/kit/oficina-consolidada-20261210|26eb583|Kit OFICINA consolidada: 230b6af+04AB6DD7 -> 5e5bef1+2A74D1FB (recuperacion f638430+2E7E35FB)
2026-12-09|9|2|origin/kit/desasignacion-casa-20261209|5503a71|Kit CASA desasignacion de vehiculos: 459ffd3+2A22180B -> f638430+2E7E35FB (mecanismo asignacion_rigido_casa)
2026-12-09|8|2|origin/kit/asignacion-rigido-casa-20261209|8c328de|Kit CASA asignacion de camiones rigidos: 5e30e57+271C40F9 -> 459ffd3+2A22180B (mecanismo alta_vehiculo_casa)
2026-12-09|7|2|origin/kit/alta-vehiculo-casa-20261209|f488dba|Kit CASA alta autonoma de vehiculos: 9816a43+C13B9D68 -> 5e30e57+271C40F9 (mecanismo alta_chofer_casa)
2026-12-09|6|2|origin/kit/p0-raices-casa-20261209|a973aa5|Kit CASA solo Motor: correccion P0 multiempresa b6f2220 -> 9816a43 (mecanismo alta_chofer_casa)
2026-12-09|5|2|origin/kit/alta-chofer-casa-20261209|5416818|Kit CASA alta autonoma de choferes: c23d52c+B10BEC00 -> b6f2220+C13B9D68 (mecanismo 0761970)
2026-12-09|4|2|origin/kit/actualizacion-comercial-20261209|0761970|Documentar cierre técnico del kit comercial
2026-12-09|1|1|origin/feat/alta-chofer-desktop-20261209|f9a840f|Arnes P0 del alta de choferes desde Desktop (raiz publicada -> trabajo): 35/35
2026-12-07|6|3|origin/fix/p0-version-obligatoria-20261207|2bf6960|Corregir texto de actualizacion
2026-12-07|2|0|origin/fix/p0-actualizador-accesos-20261207|8957eeb|Vincular accesos alternativos al actualizador oficial
2026-12-04|2|5|origin/validacion/p0-compresion-incompleteread-20261204|fa4ea26|test(custodia): caracterizar descarga incompleta y relevo
2026-12-04|2|1|origin/kit/oficina-mbt-identidad-20261204|d9a4d07|docs(kit-oficina): reemplazado por la actualización acumulada (OFICINA ya migrada: 230b6af + 04AB6DD7)
2026-12-04|1|5|origin/validacion/p0-compresion-realista-20261204|3130c23|docs(custodia): registrar estado de limpieza local
2026-12-04|1|2|origin/kit/oficina-acumulada-mbt-identidad-20261204|6f745f1|Kit OFICINA: actualizacion acumulada hasta identidad MBT (bf8012c + A47EE184)
2026-12-04|1|2|origin/fix/p0-cierre-diarios-superados-20261204|db791c8|Permitir cierre administrativo de diarios superados
2026-12-04|1|0|origin/fix/p0-preparar-actualizador-20261204|1de28c9|Preparar conversion de accesos para actualizador
2026-12-03|1|5|origin/perf/p0-redundancia-correcciones-20261203|827fb91|perf(correcciones): derivados del lote una vez y vista previa sin OCR
2026-12-03|1|3|origin/perf/p0-cesion-incremental-20261203|5efb54f|perf(pull): ceder recuperacion antes de publicar lote
2026-12-03|1|12|origin/perf/p0-informe-20261203|37460d6|perf(informe): reutilizar ledger, catálogo e índices dentro de una generación
2026-12-02|9|1|origin/docs/kit-destino-b1-20261202|edac1e6|docs: kit OFICINA con Motor cccd8ad (4ab6d44 + destino B1 por alcance)
2026-12-02|8|1|origin/docs/kit-renovar-lease-20261202|a9ad4d5|docs: kit OFICINA con Motor 4ab6d44 (renovación del lease ante 503) instalado en CASA
2026-12-02|7|1|origin/docs/kit-diario-503-20261202|8703f79|docs: kit OFICINA con estado CASA 923f85b y Worker dd8b61e observable
2026-12-02|5|8|origin/feat/b1-comunas-p1-6-4-20261202|1a43bf9|Documentar fuente oficial de limites comunales
2026-12-02|5|8|origin/feat/b1-comunas-p1-6-3-20261202|52af1d9|Recuperar comunas por entrega con evidencia
2026-12-02|4|8|origin/feat/b1-comunas-p1-6-2-20261202|ddf71c2|Seleccionar comunas pendientes por entrega
2026-12-02|4|1|origin/docs/kit-cierre-publicacion-20261202|1cc598c|docs: kit OFICINA con cierre de publicaciones interrumpidas (Motor 156afda)
2026-12-02|3|4|origin/respaldo/p0-503-custodia-39d6ac1-20261202|39d6ac1|test(p0): arnés 503 verifica la ficha sobre la respuesta completa
2026-12-02|3|1|origin/docs/kit-coexistencia-20261202|51842e1|docs: kit OFICINA con coexistencia Desktop-PULL (Motor a23d3bc)
2026-12-02|1|0|origin/fix/p0-informe-publicado-20261202|4f3d774|Arnes y evidencia: Desktop instalado carga el informe vigente tras a14b094
2026-12-02|13|3|origin/fix/kit-oficina-excepcion-9145-20261202|62176ef|docs: OFICINA migrada a 230b6af + Desktop 04AB6DD7 con excepción controlada 9145; liberar reserva
2026-12-02|10|1|origin/docs/kit-atomicidad-20261202|f94462b|docs: kit OFICINA con Motor 230b6af (atomicidad B1 sobre a14b094) instalado en CASA
2026-12-02|10|1|origin/coordinacion/oficina-20261202|0ff74c1|docs: OFICINA no migrada; preflight bloqueado por diario 9145 de CASA
2026-12-01|2|7|origin/fix/b1-comunas-p1-6-1-20261201|7893f18|Recuperar comunas sustentadas en listado B1
2026-12-01|2|1|origin/docs/kit-pull-reintentos-20261201|c933548|docs: actualizar kit oficina para reintentos pull
2026-12-01|1|5|origin/feat/b1-rut-p1-2-4-20261201|654efcc|Habilitar correccion de RUT en ficha B1
2026-12-01|1|1|origin/fix/p0-diario-9145-20261201|cade4de|docs: actualizar kit de oficina para custodia P0.1
2026-11-30|6|1|origin/feat/comunas-direcciones-20261130|257501e|Kit OFICINA: corrige redacción de OFICINA_PENDIENTE.md
2026-11-30|4|1|origin/feat/observaciones-listados-20261130|323964f|Kit OFICINA: Motor 07952a6 y Desktop P1.1-P1.5 junto al P0
2026-11-30|3|1|origin/feat/aprobaciones-b1-20261130|744c5f8|Kit OFICINA: Motor d71eab3 y Desktop P1.1-P1.4 junto al P0
2026-11-30|2|1|origin/feat/adicionales-b1-20261127|112bb1c|Kit OFICINA: Motor d8ab32b y Desktop P1.1+P1.2+P1.3 junto al P0
2026-11-27|1|1|origin/feat/edicion-ficha-b1-20261127|4fcfc90|Kit OFICINA: Motor 9d31740 y Desktop P1.1+P1.2 junto al P0
2026-11-27|1|0|origin/fix/p0-integral-20261127|a56a2da|Apuntar OFICINA a d805990 y registrar la reconciliación de notas
2026-11-26|8|23|origin/integracion/multiempresa-20261126|f33a470|docs(multiempresa): evidencia de la integración conjunta (24/24) y dependencias pendientes
2026-11-26|4|16|origin/feat/plantas-configurables-20261126|4b6ba30|feat(motor): publicar plantas de la empresa a Cloud y conservar origen tras una baja
2026-11-26|1|0|origin/p0/custodia-transaccional-20261126|e5c96dd|Documentar limite de expiracion del lease de custodia
2026-11-25|1|8|origin/feat/plantas-empresas-20261126|dc29287|Reconocer identificador de planta en origen Mobile
2026-11-25|1|8|origin/feat/plantas-configurables-20261125|dc29287|Reconocer identificador de planta en origen Mobile
2026-11-25|1|11|origin/feat/multiempresa-identidad-20261125|e1fa560|feat(identidad): usuarios administrativos por empresa con permisos en el backend
2026-11-20|8|3|origin/docs/validacion-contrato-cloud-v2-20261120|8660bfb|docs(custodia): validación cruzada del contrato Motor–Cloud v2
2026-11-20|7|3|origin/docs/continuidad-casa-oficina-20261120|d7e66e9|docs(custodia): continuidad operacional CASA / OFICINA
2026-11-20|6|3|origin/docs/auditoria-escritores-turno-20261120|2c524c9|docs(custodia): auditoría de escritores fuera del turno oficial
2026-11-20|5|3|origin/docs/diseno-coherencia-generaciones-20261120|ed84c94|docs(custodia): diseño de coherencia operacional entre escritores
2026-11-20|4|3|origin/feat/descriptor-generacion-v2-20261120|a9b5649|feat(custodia): descriptor de generación v2 con fuentes reales
2026-11-20|3|3|origin/docs/fuentes-generacion-20261120|c90053b|docs(custodia): contrato de fuentes reales para generaciones
2026-11-20|2|2|origin/feat/descriptor-custodia-compat-20261120|57e5173|feat(custodia): conciliar descriptor Motor con generaciones Cloud v1
2026-11-20|2|1|origin/investigacion/custodia-generaciones-20261120|625ab15|test: verificar límites de custodia por generaciones
2026-11-20|2|1|origin/feat/lote-fecha-protecciones-20261120|f1aa2bd|feat(lote): protecciones de fecha en el preview de LOTE_CORRECCIONES
2026-11-20|1|1|origin/feat/lote-correcciones-preview-20261120|3163c01|feat: contrato y vista previa pura de correcciones en lote
2026-11-20|1|1|origin/feat/lote-correcciones-instantanea-20261120|4e2a337|docs: precisar límites de instantánea operacional de lotes
2026-11-20|1|1|origin/feat/lote-coherencia-lectura-20261120|51167a7|docs: definir frontera de coherencia para lectura de lotes
2026-11-20|1|1|origin/feat/descriptor-generacion-20261120|9b99abb|feat(custodia): descriptor preparado de generación operacional (contrato v1)
2026-11-18|1|3|origin/test/m1-arnes-sintetico-20261118|5004c7a|test: add synthetic recovery integrity harness
2026-11-18|1|2|origin/feat/perfiles-documentales-20261118|2ae8738|feat: aislar procesamiento por perfil documental
2026-11-18|1|1|origin/fix/cabecera-guia-ocr-20261118|058d982|fix: recuperar folio con cabecera OCR deformada
2026-11-17|1|1|origin/fix/instalador-motor-seguro-20261117|f05226b|test(instalacion): modelar pausa y recuperacion verificable
2026-11-16|1|1|origin/fix/motivo-escritor-cloud-20261116|03b802f|fix(escritor): motivo explícito cuando el escritor Cloud no se adquiere
2026-11-05|2|2|origin/fix/pull-custodia-progreso|7875e9f|Diagnosticar reintentos de custodia pendiente
2026-11-02|1|1|origin/feat/revalidacion-destinos-residuo-20261102|318e80c|feat(revalidacion): ensayo de corrección sin OCR de destinos con etiqueta compuesta
2026-10-27|1|1|origin/fix/fichas-vehiculos-confiables-20261027|f2dc561|fix(fichas): separar asociaciones de vehiculos verificadas
2026-10-27|1|0|origin/fix/lanzador-silencioso-20261027|247ae51|fix(pull): lanzar oculto preservando argumentos y resultado
2026-10-22|6|24|origin/deploy/estable-oficina-publicar-asignaciones-20261022|1be2940|feat(cloud): preparar publicacion segura de asignaciones
2026-10-22|5|23|origin/deploy/estable-oficina-documento-campos-20261022|80cfd5d|feat(documento): ampliar correccion controlada de campos
2026-10-22|4|22|origin/deploy/estable-oficina-ocr-manual-20261022|5fd2a56|fix(desktop): usar RapidOCR solo en ingreso manual
2026-10-22|3|19|origin/deploy/estable-oficina-20261022|7768936|Acotar generacion y publicacion de tarjetas al alcance focal
2026-10-22|2|5|origin/docs/referencia-ingreso-aza-20261022|2282e03|docs(evaluacion): auditoría de respaldo de A y revisión por lotes de propuestas del agente
2026-10-22|1|1|origin/docs/diagnostico-fecha-emision-compacta-20261022|005c97e|docs(diagnostico): fecha de emisión con etiqueta compacta (482851), sin implementar
2026-10-21|3|15|origin/deploy/estable-oficina-20261021|e5c727f|fix: close new PC migration validation and preserve production gates
2026-10-20|2|7|origin/feat/patentes-asignacion-chofer|04e27c1|feat(patentes): reubicar o completar tracto/carro por asignación confirmada
2026-10-20|2|5|origin/fix/mobile-estado-tras-correccion|94e910e|fix(mobile): converger el estado del envío al cerrar una acción operacional
2026-10-19|2|3|origin/feat/material-filas-omitidas|061e997|feat(materiales): detectar filas de material omitidas (sólo métricas)
2026-10-19|1|3|origin/fix/decision-ajena-no-ocr-material|27da19a|fix: recuperar destinos AZA en trazas reales
2026-10-19|1|1|origin/fix/revalidacion-focal-ruta-482461|ffb4fc9|fix: revalidar ruta focal con destino confirmado
2026-10-19|1|1|origin/fix/ancla-guia-dedespacho|23066ba|fix(extractor): reconocer el ancla "GUIA DEDESPACHO" pegada por RapidOCR
2026-10-14|1|2|origin/fix/ocr-fallback-por-documento|94dfe4e|fix: aislar fallback OCR por documento
2026-10-14|1|2|origin/fix/consolidar-obras-duplicadas|800a046|fix: consolidar obras duplicadas con resguardo
2026-10-14|1|1|origin/investigacion/ocr-cpu-precision|f655adb|test: preparar banco OCR CPU aislado
2026-08-06|55|53|origin/feature-cobertura-origen-fase1|5d6aea2|fix: separar identificacion y corroboracion en el resolver de cliente
2026-08-04|45|53|origin/feature-calidad-datos-operacionales-1|3e951c5|docs: cerrar atlas benchmark 2.0
2026-08-04|42|53|origin/feature-logistics-ux-1|5205ca0|docs: cerrar hotfix de drag and drop
2026-08-04|42|53|origin/feature-despliegue-controlado-desktop|a19a13c|docs: cerrar despliegue controlado Desktop
2026-08-04|42|53|origin/feature-desktop-reprocesamiento-inteligente|e9e4295|feat: integrar reemplazo atomico para reprocesamiento Desktop
2026-08-04|42|53|origin/feature-consolidacion-viajes-1|ce21073|docs: cerrar UX operacional Atlas fase 1
2026-08-04|41|53|origin/feature-atlas-desktop-kilometros-1|2853c58|feat: integrar rutas OpenRouteService con Desktop
2026-08-04|40|52|origin/hotfix-regresion-chofer-464089|d1187c4|fix: restaurar recuperacion geometrica de chofer
2026-08-04|39|52|origin/feature-ocr-focal-rut-cliente-fase1|5710494|docs: cerrar Atlas Desktop UX 1.0
2026-08-03|38|52|origin/feature-activacion-controlada-materiales-fase1|2f1ae20|feat: activar materiales en modo controlado
2026-08-03|38|52|origin/analysis-casos-revisar-fase1|ad45f35|docs: analizar casos restantes en revision
2026-08-03|37|52|origin/feature-validacion-variantes-ocr-materiales-fase1|54d2ae0|data: validar variantes OCR de materiales
2026-08-03|37|52|origin/feature-ground-truth-materiales-fase1|0130cff|data: construir ground truth canonico de materiales
2026-08-03|37|52|origin/feature-cobertura-calidad-catalogos-multicampo-fase1|9fe8058|data: ampliar cobertura de catalogos multicampo
2026-08-03|37|52|origin/feature-catalogo-canonico-materiales-fase1|35a7ceb|data: construir catalogo canonico de materiales
2026-08-03|37|52|origin/feature-calidad-documental-destinos-fase1|d03c234|data: completar calidad documental de destinos
2026-08-03|37|52|origin/feature-aliases-controlados-materiales-fase1|bf6a84b|data: incorporar aliases controlados de materiales
2026-08-03|37|52|origin/feature-activacion-controlada-destinos-fase1|b1ef73a|feat: activar destinos de forma controlada
2026-08-03|36|52|origin/feature-politica-activacion-fase1|846b170|feat: implementar politica de activacion multicampo
2026-08-03|35|51|origin/audit-sistema-multicampo-integral|c3cdae6|test: cerrar auditoria integral multicampo
2026-08-03|34|51|origin/feature-resolucion-inteligente-materiales-fase1|f6a628f|feat: integrar materiales con orquestador en sombra
2026-08-03|33|51|origin/feature-resolucion-inteligente-destinos-fase1|b97f0e7|feat: integrar destinos con orquestador en sombra
2026-08-03|33|51|origin/feature-orquestador-multicampo-fase1|15a0313|Merge branch 'feature-orquestador-multicampo-fase1' of https://github.com/Atlas-Logistic/Proyecto-Atlas into feature-orquestador-multicampo-fase1
2026-08-01|29|50|origin|bce3e98|refactor: extraer helper de integración multicampo
2026-08-01|29|50|origin/main|bce3e98|refactor: extraer helper de integración multicampo
2026-07-31|25|49|origin/fix-motor-multicampo-1c1-1d1|e39127e|fix: asegurar coherencia vehiculo patente 1C.1
2026-07-30|23|49|origin/feature-motor-multicampo-material-tipo-carga|7f9abd2|feat: implementar motor multicampo material y tipo
2026-07-30|22|46|origin/feature-motor-multicampo-guia-transporte-fecha|72880d7|feat: implementar motor multicampo guia transporte fecha
2026-07-30|21|44|origin/feature-motor-multicampo-rutas-kilometros|c9d98e7|feat: implementar motor multicampo rutas y kilometros
2026-07-30|20|41|origin/feature-motor-multicampo-destino-ubicacion|b2ea220|feat: implementar motor multicampo destino ubicacion
2026-07-30|19|38|origin/feature-motor-multicampo-vehiculo-patente|abe4103|feat: implementar motor multicampo vehiculo patente
2026-07-30|18|35|origin/feature-motor-multicampo-cliente-rut|59dc07f|fix: cerrar correcciones cliente y RUT parcial
2026-07-29|16|32|origin/feature-motor-multicampo-chofer-rut|fe15542|fix: endurecer contrato multicampo antes de integracion
2026-07-29|14|27|origin/fix-propagacion-revision-viajes|cb6dad4|fix: propagar revision desde documentos a viajes
2026-07-29|13|27|origin/integracion-fuente-unica-catalogos-privados|ca0a7b8|fix: definir y validar conteos de alias de choferes
2026-07-28|9|18|origin/piloto-real-controlado-destinos|d1f61f0|test: ejecutar piloto real controlado de destinos
2026-07-28|8|17|origin/validacion-ciega-motor-inteligente-destinos|7beb9c6|test: validar de forma ciega el motor inteligente de destinos
2026-07-28|7|16|origin/integracion-verificacion-externa-destinos|a2672c4|feat: integrar verificación externa de destinos
2026-07-28|6|15|origin/prototipo-motor-inteligente-atlas|f5fde60|feat: crear prototipo de motor inteligente de Atlas
2026-07-28|5|7|origin/integracion-convergencia-runtime-atlas|abf5be3|test: validar convergencia del runtime Atlas
2026-07-28|3|4|origin/integracion-runtime-desktop-reportes|36fc0cb|fix: endurecer integración de viajes y reportes
2026-07-28|1|3|origin/integracion-rutas-openroute-oficial|22b1acf|feat: integrar módulo aislado de rutas con OpenRouteService
2026-07-28|11|21|origin/release-candidate-runtime-atlas-2026-07-28|b295fbc|feat: integrar destinos con motor inteligente en modo revision
2026-07-28|11|21|origin/integracion-motor-destinos-modo-revision|b295fbc|feat: integrar destinos con motor inteligente en modo revision
2026-07-28|10|19|origin/mejora-normalizacion-geografica-destinos|1a46fca|fix: mejorar normalización geográfica de destinos
2026-07-21|5|1|origin/catalogo-transportistas-etapa1|ff9a0ad|feat: agregar persistencia atómica de transportistas
```

## Desktop (36 ramas)

```
2026-12-14|6|origin/test/acceso-integral-desktop-20261214|0374b17|test: documentar exportaciones empresariales sintéticas
2026-12-11|1|origin/fix/p0-refresco-mobile-20261211|437855a|Documentar prueba aislada de refresco Mobile por PULL
2026-12-10|1|origin/wip/atribucion-incidencias-incompleta-20261210|eb000d8|WIP: preservar interfaz documental incompleta
2026-12-10|1|origin/feat/credenciales-recordadas-20261210|b010c69|docs: verificación del ZIP privado en Drive y liberar reserva de cuentas recordadas
2026-12-07|1|origin/fix/p0-version-obligatoria-20261207|d0f188b|Documentar limite de turno anterior al protocolo minimo
2026-12-02|4|origin/feat/b1-comunas-p1-6-2-20261202|65eaab9|Mostrar entregas pendientes de comuna en B1
2026-12-01|3|origin/feat/b1-rut-p1-2-4-20261201|902fa41|Habilitar edicion de RUT en ficha B1
2026-12-01|2|origin/feat/b1-interfaz-p1-2-1-20261201|0b1b21b|Ampliar campo de materiales en ficha B1
2026-11-26|1|origin/feat/multiempresa-identidad-desktop-20261126|3a181d4|feat(acceso): identidad del Motor por usuario en Desktop multiempresa
2026-11-05|5|origin/fix/mbt-pdf-fecha-informe-unica-20261105|dadab9d|fix(mbt-pdf): Fecha del informe en una celda combinada por página
2026-11-04|4|origin/respaldo/antes-mbt-pdf-fecha-informe-unica-20261105|4d57770|fix: separar fechas de informe y emision MBT
2026-11-04|4|origin/fix/mbt-fechas-informe-emision-20261104|4d57770|fix: separar fechas de informe y emision MBT
2026-11-04|3|origin/respaldo/antes-mbt-fechas-20261104|093306e|fix: simplificar documentos de vehiculos del chofer
2026-11-04|3|origin/integracion/documentos-vehiculos-casa-20261104|093306e|fix: simplificar documentos de vehiculos del chofer
2026-11-04|2|origin/respaldo/antes-ajuste-documentos-casa-20261104|1540a62|fix(mbt-pdf): celda Fecha combinada por viaje real en el Informe MBT
2026-11-04|2|origin/fix/mbt-pdf-fecha-viaje-20261104|1540a62|fix(mbt-pdf): celda Fecha combinada por viaje real en el Informe MBT
2026-11-04|2|origin/fix/documentos-vehiculos-visual-20261104|282a0d5|fix: simplificar documentos de vehiculos del chofer
2026-11-04|1|origin/respaldo/antes-mbt-pdf-fecha-viaje-20261104|598f76f|fix: invalidar cache de fichas por contenido
2026-11-04|1|origin/respaldo/antes-documentos-vehiculos-visual-20261104|598f76f|fix: invalidar cache de fichas por contenido
2026-11-04|1|origin/fix/cache-fichas-contenido-20261104|598f76f|fix: invalidar cache de fichas por contenido
2026-11-02|1|origin/fix/b1-inline-faltantes-20261030|b75a40c|Registrar despliegue y verificación B1 inline
2026-10-29|2|origin/chore/canal-actualizaciones-cloudflare|7f29708|fix(release): exigir hotfix superior para recuperación
2026-10-29|1|origin/fix/ficha-chofer-desktop-20261029|864d508|fix(fichas): mostrar empresa del almacen
2026-10-27|1|origin/fix/fichas-vehiculos-confiables-20261027|02ca0da|fix(fichas): mostrar historial de vehiculos corroborado
2026-10-22|1|origin/fix/aviso-modo-operativo-oficina|3af234a|fix(aviso): la franja de operación refleja el modo escritor real del equipo
2026-10-20|1|origin/feat/revision-corregir-destino|fd99e8b|feat(revision): corregir el destino documental de una guía desde su tarjeta
2026-08-06|14|origin/feature-recuperacion-gps-mapa-desktop|8dd0599|feat: recuperar pestana GPS (mapa Leaflet) en la linea actual de Desktop
2026-08-04|9|origin/feature-despliegue-controlado-desktop|3bbd3b2|fix: iniciar Electron con entorno controlado
2026-08-04|7|origin/feature-desktop-reprocesamiento-inteligente|93197d2|feat: permitir reprocesamiento explicito en Desktop
2026-08-04|6|origin/feature-atlas-desktop-kilometros-1|9a4b776|feat: mostrar kilometros OpenRouteService en Desktop
2026-08-04|5|origin/feature-atlas-desktop-ux-1|8670817|fix: no inferir origen ausente en Desktop
2026-08-04|13|origin/feature-consolidacion-viajes-1|dbc7568|test: cubrir matriz operacional Desktop
2026-08-04|11|origin/hotfix-drag-drop-electron43|2eb0ad8|test: validar archivos reales en instalación Desktop
2026-08-04|10|origin/feature-logistics-ux-1|9b67abb|feat: completar experiencia logística Desktop
2026-07-29|3|origin/feature-desktop-visualizar-catalogos-seguro|6d0d133|fix: incluir aliases en busqueda de catalogos
2026-07-29|1|origin/feature-desktop-visualizar-catalogos|f293e8c|feat: mostrar catalogos completos en Atlas Viajes
```
