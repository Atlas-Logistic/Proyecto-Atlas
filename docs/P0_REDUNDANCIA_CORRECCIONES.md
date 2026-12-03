# P0 — Procesamiento redundante en correcciones

Base: Motor `5f66652` (conserva la atomicidad de lote de `230b6af`).
Rama: `perf/p0-redundancia-correcciones-20261203`. **Sin instalar.**

## Diagnóstico

### 485469 (lote de ficha, cinco acciones)

Un lote de ficha (`@ficha-lote:`) se aplica en la copia aislada de
`transaccion_lote` y se publica entero o no se publica. Dentro de esa copia,
cada acción del lote ejecutaba por su cuenta todos sus pasos derivados:
reconciliación de la bandeja, revalidación de guías, convergencia Mobile,
**regeneración completa del reporte de viajes** y cierre de tarjetas de destino.
En cinco acciones sobre la misma guía, eso daba cinco reportes completos (~25 s
cada uno), cinco reconciliaciones y cinco revalidaciones. Ningún estado
intermedio era visible: solo el último reporte sobrevivía a la publicación.

En la vista previa del lote, cada acción registraba su preview en una escritura
propia del registro de acciones (cinco escrituras; en la raíz de trabajo, cada
una es una publicación custodiada). Además, para planificar un campo documental
se importaba `reprocesamiento_reparador`, que cargaba EasyOCR y torch (~4 s por
proceso) aunque la vista previa nunca lee OCR.

**Permanencia:** al corregir una hora, la fila de la guía conservaba su
`permanencia_minutos` antigua, mientras que el viaje la recalculaba a partir de
las horas. Caso real: la guía quedó con 327 y el viaje con 240.

### 492926 (destino desde Revisión y material)

Son dos acciones individuales, no un lote. No hay redundancia interna: cada
confirmación necesita su propio reporte. En la copia aislada, la vista previa
de material tardaba 4,6 s, casi todo por la importación de torch. Los más de
cinco minutos medidos en producción no vienen del Motor, sino de la sesión de
escritura Desktop: la vista previa esperó el turno mientras el PULL corría la
recuperación incremental (15:54:10–15:58:00, `cedido:false`, ~3 min 50 s),
más el alineamiento con Cloud y la publicación custodiada. Ver «Fuera de
alcance».

## Cambios

1. **Derivados diferidos del lote**
   (`CapaAccionesOperacionales.derivados_diferidos` y
   `completar_derivados_diferidos`, usados por `edicion_ficha_b1.confirmar_lote`):
   - cada acción se planifica, se aplica, se respalda y se audita como antes;
   - la reconciliación (focal sobre la unión de guías, o global si alguna acción
     la pedía global), la segunda pasada de la red de seguridad, la revalidación,
     la convergencia Mobile, el reporte y el cierre de tarjetas de destino corren
     **una vez**, sobre el estado final conjunto, dentro de la misma transacción;
   - si el reporte conjunto falla o se lanza una excepción, el lote completo se
     revierte (misma garantía que `230b6af`);
   - cada asiento de auditoría conserva su token, su antes y su después, y
     declara `derivados_lote` (tokens y resultados del paso conjunto);
   - `DOCUMENTO_CORREGIR_PLANTA_ORIGEN` y las confirmaciones recuperables siguen
     completando sus derivados en el acto, porque su resultado depende de ellos.
2. **Vista previa de lote sin escrituras redundantes**
   (`previews_agrupados`): los previews se registran en una sola escritura al
   final. Si el lote se rechaza, no se escribe nada.
3. **Vista previa sin OCR:** `reprocesamiento_reparador` difiere la importación
   del proveedor OCR hasta que realmente se necesita.
4. **Permanencia coherente:** `reparar_documento_focal_con_valores_conocidos`
   recalcula `permanencia_minutos` con la misma regla que el viaje
   (`_calcular_permanencia_minutos`; «No determinada» si la salida es anterior a
   la entrada) cuando cambia una hora, salvo que una persona haya decidido la
   permanencia de ese documento.

## Medición en copias aisladas

Estado previo real copiado; sin token ni URL Cloud, con escritor simulado y
proxy inválido. Arnés: `scripts/validacion_redundancia_correcciones/medir.py`;
comparación de estado final: `comparar.py`.

### 485469 — lote obra + peso + tracto + rampla + hora (5 acciones)

| Etapa | Base 5f66652 | Candidato |
|---|---|---|
| Vista previa del lote (total) | 5,98 s | 1,45 s |
| · planificación (5×) | 5,04 s | 0,86 s |
| · escrituras del registro | 5 | 1 |
| Confirmación del lote (total) | **170,86 s** | **39,78 s** |
| · regenerar reporte | 5× · 127,5 s | 1× · 25,3 s |
| · reconciliar bandeja | 5× · 25,5 s | 1× · 5,1 s |
| · revalidar guías | 5× · 10,7 s | 1× · 2,7 s |
| · transacción (preparar + validar + publicar) | 2,2 s | 1,8 s |
| Carpetas de reporte generadas | 5 | 1 |

Tres corridas (s):

| Corrida | Base: vista previa / confirmación | Candidato: vista previa / confirmación |
|---|---|---|
| 1 | 5,98 / 170,86 | 1,45 / 39,78 |
| 2 | 5,94 / 172,14 | 1,28 / 39,36 |
| 3 | 5,70 / 170,70 | 1,28 / 39,61 |

La confirmación baja ×4,3 (−131 s); la vista previa, ×4,5.

Estado final (tres corridas) comparado con la base: dataset, ledger, bandeja, pendientes
técnicos, auditoría y viajes del reporte son idénticos, con una única
diferencia intencional: `permanencia_minutos` de la guía pasa de 327 a 240 y
ahora coincide con el viaje (240).

### 492926 — destino desde Revisión, luego material

| Paso | Base 5f66652 | Candidato |
|---|---|---|
| Vista previa de destino | 0,32 s | 0,27 s |
| Confirmación de destino (reporte 27,4 / 25,6 s) | 35,87 s | 33,89 s |
| Vista previa de material | **4,59 s** | **0,29 s** |
| Confirmación de material (reporte 25,8 / 25,5 s) | 33,19 s | 32,71 s |

Tres corridas (s; vista previa de material / confirmaciones de destino y material):

| Corrida | Base | Candidato |
|---|---|---|
| 1 | 4,59 / 35,87 / 33,19 | 0,29 / 33,89 / 32,71 |
| 2 | 4,46 / 33,57 / 33,64 | 0,27 / 33,65 / 32,55 |
| 3 | 4,27 / 32,78 / 31,54 | 0,25 / 31,58 / 30,44 |

Las confirmaciones individuales no cambian (el reporte, ~25 s, es necesario en cada una; ver seguimientos).

Estado final: 0 diferencias en las tres corridas.

## Pruebas

- Nuevas: `tests/test_p0_redundancia_correcciones.py` (10). Cubren:
  - los derivados corren una sola vez y cada asiento declara `derivados_lote`;
  - el lote deja el mismo estado que aplicar las acciones una por una;
  - planta de origen y confirmaciones recuperables no se difieren;
  - la vista previa escribe una sola vez, o ninguna si se rechaza;
  - los módulos de la vista previa no cargan EasyOCR, torch ni RapidOCR;
  - permanencia recalculada, «No determinada» y decisión humana respetada.
- `tests/test_atomicidad_lote_b1.py`:
  - la prueba de excepción ahora falla en el respaldo de la 2.ª acción, porque
    ya no existe una 2.ª regeneración del reporte;
  - nueva prueba: una excepción en el reporte conjunto revierte el lote completo.
- Regresión completa: base 5f66652 47 fallos; candidato 46, todos preexistentes (el fallo adicional de la base, `test_trazabilidad_ocr::test_traza_no_cambia_campos_finales_extraidos`, es intermitente). Sin fallos nuevos; 8458 aprobadas. Excluidas como siempre las pruebas que lanzan pip real (paddle).

## Fuera de alcance (seguimientos propuestos)

- **Costo del reporte (~25 s por corrección):** el generador repite trabajo por
  viaje. `convergencia_vehiculo` se llama 1424 veces y relee
  `decisiones_aplicadas.json` en cada llamada; `_transportes_por_patente_de_chofer`
  se recalcula por llamada; `derivar_entregas` y `_entregas_para_ruta` se llaman
  unas 14 000 veces. Cachear estos valores por generación, con equivalencia de
  salida, es el próximo paso para 492926 y para toda corrección individual.
- **Sesión Desktop:** la vista previa toma el turno completo (lease,
  alineamiento con Cloud), y el PULL no cede durante
  `recuperacion_campos_ausentes`. Eso explica la espera de minutos en
  producción y requiere un cambio en Desktop o PULL coordinado con Codex.
- **Datos reales:** la guía 485469 real sigue con `permanencia_minutos` = 327 y
  la entrada en 05:39 (la hora se aplicó a la salida; ver la verificación del
  03/12). Corregirla requiere una decisión humana por el canal oficial; este
  cambio no hace backfill.
