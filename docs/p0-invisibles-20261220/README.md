# Certificación P0-20261220-A106831 · guías invisibles (P-036)

**Autorizada para CASA** (Javier, 18/12/2026). OFICINA y Cloud no están autorizados.

| | Base = retorno (P0-20261219-AD3D28A) | Destino |
|---|---|---|
| Motor | `ad3d28a63b83f3722749e13804634a4fcc75c8a8` · `entrega/lanzador-20261219/motor` | `a1068315d24f4695139b123cb2d733262152ebe4` · `entrega/p0-invisibles-20261220/motor` |
| Desktop | `16b3bf0` · ASAR `d6bfafe0…` · puente `36b58bd4…` | `2b72f68389727f911485164260be74902cfe3c2a` · ASAR `e9f14749…` · mismo puente |
| ZIP | `desktop-16b3bf0-d6bfafe0.zip` · `0673aed4…` (Drive `2026-12-18/`) | `desktop-2b72f68-e9f14749.zip` · `f412646f…` · 8.900.805 bytes (Drive `2026-12-20/`, id `1lmRQCIkjmkYjsEvCAOsCIkLimgJ_gKjH`) |
| Kit | `kit/lanzador-20261219` · `8b10c09` | `kit/p0-invisibles-20261220` · `b747a79691fb9172e46a8a00e3e0c3adad35bc03` |

Manifiesto: `manifiesto.json` (SHA-256 `28ee8f855b6dd98cd40c960954b7eb7f0d9fe9a75237b06909f072365310f500`), registrado en `atlas_core/distribucion.CERTIFICADOS`.

## 1. Ninguna guía procesada queda invisible (casos reales)

**Copias aisladas.** Se trabajó sobre una copia completa de `C:\AtlasTrabajo\Atlas` del 18/12: dataset, catálogos, trazas OCR, lote `20261218_144731_9a55c581`, reporte vigente y envíos de 377119. El dataset de la copia es idéntico al de G: (`2973ac82…`).

**Mismos programas que usa Desktop.**
- El canal `desktop_operacion_cli.py`, con la misma petición `ingresar` que envía Desktop.
- `b1_consulta_cli` a través de `src/consulta_python.py`.
- El operador B1 de la tarjeta, con `@revision:<id>`.
- La fase PULL nueva.
- RapidOCR real.

**Sin conexiones externas.** Sin token Cloud, sin red (proxy cerrado) y con `ATLAS_DATA_DIR` en una carpeta vacía.

Script: `certificacion/cert_p0_invisibles.py` + `cert_extra.py`. Se ejecutó sobre `eae166a…` y se repitió sobre el destino `a106831`, con resultados idénticos (680 campos comparados; solo cambia un identificador aleatorio de acción).

| Escenario | Resultado |
|---|---|
| S0 estado real | 5 guías sin representación: 472126, 82187 (folio de 482187), 482813, 492111, 494023. |
| S1 fase PULL `visibilidad_documentos` | 0,8 s. **0 guías sin representación.** 15 tarjetas: `TRANSPORTE_INVALIDO` para las 5 anteriores, más 480728 (incompleto) y 484649 (sin etiqueta), y `LECTURA_INCONSISTENTE` de fecha para 475723/475724, 482263/482264 y 494023/494024. Dataset, ledger, eventos, estado, catálogos y reportes idénticos: solo cambia la bandeja. Las históricas no entran en ningún viaje. Un segundo ciclo da «sin cambios». |
| S2 B1 en la tarjeta de 494023 | «el transporte es 0000377298» → vista previa → «sí» → EJECUTADA: la guía entra en el viaje 0000377298 y la tarjeta se retira. El ciclo siguiente abre `TRANSPORTE_DIFIERE_UN_DIGITO` para 494024 (0000379298). La fecha 18-12-2026 se corrige igual. |
| S2b ficha B1 (texto libre) | Chofer ANDRES TORRES (RUT del catálogo) y cliente ARMACERO MATCO SA: EJECUTADA. |
| S3 «es correcto» | Sobre la fecha de 494024: vista previa «no se cambia el dato» → EJECUTADA `DOCUMENTO_CONFIRMAR_LECTURA` en el ledger. Dataset sin cambios. El PULL no la reabre. |
| S4 reingreso 493991/494023/494024 | 3 × DUPLICADO. |
| S5 ingreso de 494023 con OCR real | Sobre una copia sin su fila (48 s): categoría REVISION, tarjetas `TRANSPORTE_INVALIDO` + `LECTURA_INCONSISTENTE` (el mismo id de decisión que por el PULL), `errores` vacío, 0 guías sin representación. Con el OCR bloqueado, el camino de error da ERROR con tarjeta `DOCUMENTO_SIN_LECTURA`, también sin guías invisibles. |
| 377119 | Filas 0000377119, evento ACTIVO con [493928, 493929, 493927], idéntico a la copia maestra en todos los escenarios. Siguen 996 filas. |

**Invariante automatizado.** `tests/test_p0_guias_invisibles_20261218.py` (47 pruebas) exige que ninguna guía `REQUIERE_REVISION` ni sin transporte canónico quede sin tarjeta accionable (`documentos_sin_representacion`). La fase PULL, su cesión y su tolerancia a fallos tienen pruebas propias.

**Desktop visual.** Se probó en Electron sobre el ASAR candidato:
- la tarjeta muestra la lectura descartada, las sugerencias y sus conflictos, el aviso de guía histórica y las correlativas;
- los atajos solo rellenan B1, con `enviados: []`;
- el ingreso muestra «Resultado: 1 requiere revisión», con el detalle por guía, y «3 duplicadas».

## 2. Protecciones de infraestructura y correcciones anteriores

**El diff `ad3d28a..a106831` no toca:**
- `scripts/`, `actualizar_atlas.py` ni `usuarios_atlas.py`;
- en `atlas_core/`: `control_actualizacion.py`, `actualizacion_atlas.py`, `aislamiento_empresas.py`, `estado_confirmado.py`, `lector_drive.py`, `numero_transporte.py`, `integridad_viaje.py`, `registro_eventos_operacionales.py` ni `transaccion_lote.py`.

**En `distribucion.py`** el diff solo trae el certificado de AD3D28A (`a2659f8`), ya integrado antes.

**Desktop.** Se reemplazan 4 archivos de `src/`:
- `ingreso_guias_estado.js`;
- `atlas_viajes.html`;
- `decisiones_pendientes_ui.js`;
- `b1_ficha_consulta.js`.

El conjunto de entradas del ASAR es idéntico al de D6BFAFE0. El puente `consulta_python.py` no cambia. No se toca ninguno de los 5 archivos reservados de instalación.

**El kit conserva lo que trae el kit lanzador:**
- el sello del par;
- la guardia de kits sin cerrar;
- la prueba de arranque por el acceso directo oficial;
- el preflight de custodia y del diario 9145;
- el respaldo verificado;
- la recuperación a la base exacta con el sello previo.

**Compuerta del Motor.** Exige las marcas de F1, P-026, P-028, 377119, el lanzador y el sello, y agrega las de P-036.

**Ejecuciones.**

| Validación | Resultado |
|---|---|
| Regresión completa del Motor (P-023) | 9.554 aprobadas, 55 fallos y 1 error. Contra la línea base `linea_base_2dfb400.json`: **1 nuevo**, 0 cambios de categoría (ver §3). |
| Desktop (`node --test`) | Los mismos 9 fallos que la base `16b3bf0`, comparados archivo por archivo. |
| `validar.ps1` (mundo sintético, exe compilado, `.lnk` abierto por `explorer.exe`) | **75/75 CASA y 75/75 OFICINA**, con la instalación real intacta (`evidencia/validar_*.json` del kit). |

Lo que comprobó `validar.ps1`:
- el acceso directo abre Desktop con el Motor `a106831`;
- **no abre** con un kit a medias, con una recuperación fallida, con un diario ilegible, con el ASAR de la base (retroceso), con el Motor anterior o sin actualizador;
- un descriptor Cloud de AD3D28A da `NO_APLICADA` (retroceso rechazado);
- cada falla inyectada (tras Motor, en la compuerta, tras Desktop, tras sellar, en el arranque) recupera `ad3d28a + D6BFAFE0`.

## 3. Fallo intermitente `test_alta_empresa_proceso::test_alta_no_abre_datos_de_otra_empresa`

**Hecho.** En la regresión completa del 18/12 (16:00–16:22) la prueba falló así:

```
FileNotFoundError: …\drive\Atlas_empresas\uno\catalogos_privados\choferes.json
```

El fallo está en la línea 57: escribir en la carpeta de la empresa «uno», que el paso anterior `alta(...)` debía crear.

**Por qué esto describe un síntoma y no un defecto del alta.**
- `alta()` ejecuta `inicializar_empresa` en un **proceso hijo** (`subprocess.run`, límite de 120 s), y la prueba **no comprueba su código de salida**.
- Si el hijo termina mal, la carpeta no existe y el error aparece después, en la escritura.
- La salida del hijo no se conserva, así que la causa exacta de esa terminación no es recuperable desde la evidencia.

**Por qué no impide la certificación.**
1. **Sin relación con el cambio.** Ni `tests/test_alta_empresa_proceso.py` ni `atlas_core/aislamiento_empresas.py` ni nada del alta multiempresa aparecen en el diff `ad3d28a..a106831`. El código de P-036 no se importa en ese hijo: el hijo solo importa `atlas_core.aislamiento_empresas`.
2. **Determinista en aislamiento.** Sobre el destino `a106831` pasa sola (1/1) y pasa el archivo completo tres veces seguidas (3 × 4/4).
3. **Contexto de carga.** Durante esa regresión corrían a la vez la suite de Desktop y la certificación sobre copias (OCR real). En ese mismo intervalo el arnés P-023 terminó con código 70 a procesos Python hijos de la suite de Desktop. Fue por un puntero de sesión vencido (`20261217-153922-22456`) adoptado por reutilización de PID, y esas pruebas pasaron al repetirlas con el intérprete instalado. Un hijo terminado así produce exactamente este síntoma.
4. **La línea base no cambia en nada más:** 0 resueltos y 0 cambios de categoría.

**Pendiente (fuera de esta distribución).** Hacer que la prueba exija `returncode == 0` y muestre el `stderr` del hijo, y que el arnés P-023 descarte punteros de sesión de PID reutilizados. Queda anotado en el Diario.

## 4. Pendiente tras instalar (CASA)

- Abrir Desktop por el acceso directo oficial.
- Esperar un PULL con FIN 0, cuya fase publica las tarjetas de 494023 y de las históricas.
- Verificación de Javier en su sesión.

**Datos que decide Javier en Atlas (no se corrigen automáticamente):**
- 494024 tiene el transporte 0000379298, aunque Javier ya corrigió por B1 su cliente, RUT y obra.
- 493991 tiene 0000377299, con otra patente.
- El papel de 494023 dice 0000377298.
- El folio de 482187 se leyó como 82187.
