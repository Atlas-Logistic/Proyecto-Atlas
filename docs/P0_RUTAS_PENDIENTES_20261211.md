# P0 — Pendientes técnicos de cálculo de rutas (11/12/2026)

Base: CASA, Motor `ce969ed` + Desktop `e9632bc` (asar `504A0387`). Rama `fix/rutas-pendientes-20261211` desde `ce969ed`. **Sin instalar.** Datos reales solo leídos; toda escritura, en copias aisladas.

## 1. Estado medido en CASA (solo lectura, 11/12 ~13:00)

| Medida | Valor |
|---|---|
| Viajes en el reporte vigente (v26 12:08) | 798 |
| Viajes sin ruta calculada | 93, pero 13 son viajes con varias entregas, todas con ruta: el viaje publica `estado_ruta` vacío por diseño, no es pendiente |
| Viajes `INCOMPLETO_TECNICO` | 103; 78 de ellos sin ruta |
| Guías (dataset 960) sin ruta efectiva (proyección del destino humano incluida) | **94** |
| Cola técnica `pendientes_tecnicos.json` | 64 (57 `ESPERANDO_EVIDENCIA_NUEVA`, 7 `ESPERANDO_COOLDOWN`) |
| Tarjetas pendientes (`decisiones_pendientes.json`) | 0 |

### Clasificación de las 94 guías

| Grupo | Guías | Causa |
|---|---|---|
| Destino documental (OCR) en la cola técnica | 45 | dirección o geocodificación, ver tabla de motivos |
| Destino confirmado por humano, en la cola | 19 | ruta del ledger PENDIENTE; la cola re-geocodifica el texto OCR, que la decisión reemplaza (reintento inútil) |
| Destino confirmado por humano, **fuera de toda cola** | 7 (+4 con «conservar estado») | dataset con ruta OCR; la proyección la descarta y publica la del ledger, PENDIENTE para siempre |
| Sin DESPACHAR A u origen, fuera de la cola | 6 OK + 13 REVISAR | error documental: falta la dirección o la planta; no es cálculo de rutas |

Motivos en la cola técnica: GEOCODIFICACION_DEMASIADO_GENERICA 14, FUERA_DE_COMUNA_CONOCIDA 11, COORDENADA_NO_CONFIRMADA 10, MULTIPLES_UBICACIONES_DISPERSAS 5, NUMERO_INCOMPATIBLE 5, DESTINO_CONTRADICE_CATALOGO_CONFIRMADO 5, DIRECCION_NO_ENCONTRADA 4, CONFIANZA_INSUFICIENTE 2, proveedor (SIN_CONEXION, PROVEEDOR_NO_DISPONIBLE, SIN_CREDENCIAL) 3, FUERA_DE_CHILE 1, SIN_EVIDENCIA_GPS 1, sin motivo 3.

## 2. Causas raíz (defectos internos)

1. **Reintento por tiempo muerto (regresión desde el 19/10/2026).** La política de la cola técnica (transitorio: cooldown 30 min, máx. 5; agotable: 30 min, máx. 3; determinista: un primer intento) solo se aplica en una reconciliación GLOBAL (`guias_objetivo=None`). Desktop dejó de reconciliar al abrir (`d36b04d`, 19/10) y el PULL reconcilia solo en foco (con alcance vacío o las guías que tocó). El registro de diagnóstico de CASA no tiene ninguna reconciliación global de la raíz real. Efecto: 7 guías con `proxima_oportunidad` vencida desde el 17/11, 19/11, 20/11 y 10/12 (incluidas SIN_CONEXION y PROVEEDOR_NO_DISPONIBLE) y 17 deterministas sin su primer intento (`intentos=0`).
2. **Ruta del destino humano congelada.** `CORREGIR_DESTINO_OPERACIONAL` calcula la ruta una vez y la guarda en el ledger. Si falló, nada la recalcula: la cola técnica re-geocodifica el texto OCR y el recálculo explícito (`recalculo_ruta_planta`) solo admite plantas o destinos del catálogo. Casos: 473425 (SIN_CONEXION el 30/10), 483668 (29/10, antes de la regla «Santiago» del 25/11).
3. **Lote B1 sin base territorial (reproducido).** `TransaccionLote` copia `operacion/actual` y `catalogos_privados`, pero no `datos_privados/geografia` (base INE). Dentro del lote, `calcular_ruta_operacional` carga la base desde la copia, recibe `None` y se queda sin rescate territorial. Con la misma dirección y la misma caché, 493358, 493359 y 493368 (CAMINO A MELIPILLA 10800, MAIPU) dan `MULTIPLES_UBICACIONES_DISPERSAS(2)` sin la base y 34,36 km con ella.
4. **Dirección confirmada con la etiqueta de ciudad.** B1 guardó «PANAMERICANA NORTE 22650 SANTIAGO» (LAMPA) y «CERRO SAN LUIS 9890 B SANTIAGO» (QUILICURA). Como la comuna va aparte, el texto solo menciona «Santiago»; `_texto_geocodificable_sin_etiqueta_ciudad_santiago` no lo quita y el proveedor no lo ubica. 492485, con la misma dirección sin «SANTIAGO», se calcula (8,52 km).

Revisado y **descartado** como causa:
- Caché: no guarda los estados transitorios. Las entradas de CAMINO A MELIPILLA no cambiaron entre el fallo y el éxito.
- Persistencia y publicación: la proyección publica correctamente lo que hay en ledger y métricas.
- `huella_conocimiento`: se guarda, pero no explica ninguna recuperación. 482461 se recupera sin que cambie; las 5 que cambian ya eran primer intento.

## 3. Corrección (rama `fix/rutas-pendientes-20261211`)

- `atlas_core/transaccion_lote.py`: mientras el lote está `aislada()`, registra en el proceso el par copia → raíz real (`raiz_real_de_copia`). Ninguna escritura lo usa.
- `atlas_core/geografia/base_local.py`: si la raíz pedida no tiene la base y es la copia de un lote activo, se lee la base de la raíz real (solo lectura). Si el proceso no usa lotes, no importa el módulo.
- `atlas_core/reintento_rutas_pendientes.py` (nuevo):
  - `guias_tecnicas_vencidas` aplica la misma política de la reconciliación y excluye las guías con destino humano.
  - `reintentar_rutas_destino_humano` hace el mismo cálculo de la confirmación (`calcular_ruta_operacional`) con `direccion_geocodificable`, que quita «SANTIAGO» y la comuna repetida al final. Guarda la ruta en `metricas_procesamiento_json` ligada a la decisión (`ruta_operacional_recalculada` + auditoría), que la proyección ya publica. No toca el ledger y no crea tarjetas.
    - Un fallo queda registrado en `reintento_ruta_destino_humano`. Si es transitorio, se reintenta tras 30 min, hasta 5 veces. Si es determinista, solo cuando cambia el entorno: destinos, plantas, capacidades GEOGRAFIA/DESTINO/ROUTING o base INE.
    - Se abstiene si el catálogo tiene más de un punto confirmado para la dirección (`DESTINO_CATALOGO_AMBIGUO`), o un confirmado y un pendiente a más de 150 m (`DESTINO_CATALOGO_CONTRADICTORIO`).
  - `reintentar_rutas_pendientes` ejecuta una pasada y después UNA reconciliación focal sobre esas guías.
  - `ejecutar_en_ciclo_pull` corre como máximo una vez cada 30 min por equipo, con marca local.
- `sincronizar_mobile_cloud.py`: nueva fase `reintento_rutas_pendientes`. Corre solo en ciclos sin envíos nuevos, bajo el mismo lease y la misma guardia; un error nunca corta el PULL.

No toca `decisiones_pendientes.py`, `destino_operacional.py` ni Desktop. Es compatible con `1ffd69c`/`1f71761` de Codex: la tarjeta de revisión de ruta se retira sola cuando la ruta efectiva queda válida. Integrar ambas ramas.

## 4. Validación

- **Pruebas nuevas:** `tests/test_reintento_rutas_pendientes_p0.py`, 18/18. Cubren:
  - lote: la base INE se lee de la raíz real solo mientras el lote está aislado;
  - limpieza de la dirección;
  - política de la cola vencida;
  - destino del catálogo recalculado y publicado por la proyección, sin tocar el ledger;
  - abstención ante catálogo ambiguo o contradictorio;
  - transitorio con cooldown y máximo;
  - determinista solo con entorno nuevo;
  - simulación sin escritura;
  - reconciliación focal;
  - intervalo del PULL.
- **Regresión focal** (45 suites: lote, PULL, geografía 2B/2C5, recálculo, destino confirmado, reconciliación, cola técnica, recuperación incremental): 531 aprobadas y 11 fallas. Las 11 fallan igual en el control `ce969ed` (preexistentes).
- **Datos reales aislados:** copia de CASA (dataset, ledger, cola, catálogos, caché, base INE), proveedores reales, sin token Cloud. Huellas de la raíz real verificadas iguales antes y después.

| | Antes | Pasada 1 (83 s) | Pasada 2 (38 s) |
|---|---|---|---|
| Guías sin ruta efectiva | 94 | 82 | **80** |
| Viajes sin ruta (excluye multi-entrega completas) | 79 | 69 | **68** |
| `INCOMPLETO_TECNICO` | 103 | 94 | **93** |
| Cola técnica | 64 | 52 | — |

- **Pasada 1:**
  - Destino humano recalculado: 483668, 483407, 492263, 492251, 492252, 492300, 492485 y 493368. Otras 2 quedaron fuera por el límite de 20 por pasada y entraron en la pasada 2: 493358 y 493359.
  - Cola técnica recuperada: 484902, 492420, 475542 y 482583.
  - De los 14 deterministas que recibieron su primer intento, 12 siguen sin ruta, con su motivo.
- **Ninguna guía nueva sin ruta.** Ningún km publicado cambió: los 10 viajes pasan de vacío a una distancia.
- 2 viajes (483407|83407 y 473638) pasan de `INCOMPLETO_TECNICO` a `REQUIERE_REVISION`: el pendiente técnico agotado obtiene su vía humana visible. No se oculta nada.
- **Advertencia:** 484902 (GALVARINO 8501, vía documental, sin destino humano) publica 13,18 km. Es el valor del geocodificador que Javier tenía en duda frente al punto del catálogo `3cc01911` (9,67 km). El destino humano de la misma dirección se abstiene (`DESTINO_CATALOGO_CONTRADICTORIO`); la vía documental usa la regla existente.

## 5. Recuperación automática y lo que queda

- **Automático sin intervención humana:** 14 guías / 11 viajes.
- **Abstención deliberada, decide una persona:**
  - SANTA ISABEL 585, LAMPA: 473425, 485208, 485242, 493364 y 493365. Dos puntos confirmados a 535 m.
  - GALVARINO 8501, QUILICURA: 484396, 485469 y 492926. Un punto confirmado y otro pendiente a unos 3,5 km.
  - Al consolidar el catálogo, el reintento las resuelve solo, porque cambia la huella del entorno.
- **Errores de dirección que requieren corrección humana (con B1):**
  - «989O» con letra O: 492295 y 492296.
  - «PDETE RIESCO 2903» frente a 6903: 464653.
  - Direcciones sin número o genéricas: CAM. EL NOVICIADO ×6, MANZANA K, CALLE COQUIMBO S/N, AV. CAM. LOS TRAPENSES, etc.
  - Número incompatible: 464170, 473880, 474172 y 484834.
  - 19 guías sin DESPACHAR A u origen (documental).
- **Geocodificación / territorio:**
  - FUERA_DE_COMUNA: HELSINSKI 5810 ×5 y VICUÑA MACKENNA 3451 (las restantes).
  - MULTIPLES_UBICACIONES y COORDENADA_NO_CONFIRMADA en Antofagasta, Rancagua, etc.
  - El reintento ya no los repite sin evidencia nueva.
- **Residual sin vía automática:** 482461 (SAN LUIS 1201) hoy se calcula, pero es determinista con un intento y su conocimiento no cambió. Volverá con el próximo avance de capacidad GEOGRAFIA/DESTINO o con B1.

## 6. Instalación (pendiente, no autorizada aún)

- Instalar junto con `1ffd69c`/`1f71761`. No hay conflicto de archivos; `sincronizar_mobile_cloud.py` y `transaccion_lote.py` no los toca Codex.
- Tras instalar, el primer ciclo PULL sin envíos ejecuta la pasada; en dos ciclos (≤1 h) se alcanza el resultado medido.
- Reversión: volver a `ce969ed`. Las rutas ya recalculadas siguen publicándose porque la proyección de `ce969ed` ya lee `ruta_operacional_recalculada`; el registro `reintento_ruta_destino_humano` queda inerte. No hace falta limpiar datos.
