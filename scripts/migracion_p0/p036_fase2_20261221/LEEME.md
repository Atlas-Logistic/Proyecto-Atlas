# Distribución P0-20261221-8D378D7 · P-036 fase 2: Revisión y B1 sin suposiciones

**Autorizada solo para CASA** (Javier, 18/12/2026), y solo con su ventana y su confirmación. OFICINA y Cloud no están autorizados.

## Qué corrige

Durante la validación de `P0-20261220-A106831`, Javier encontró que en la discrepancia de fecha entre 482263 y 482264 el botón «Corregir fecha de emisión» dirigía B1 a 482263, cuya fecha era la correcta; la errónea era la de 482264. Pidió una solución general para Revisión y B1 (requisitos 1 a 10), no parches por tarjeta.

## Qué incorpora

| Requisito | Cambio |
|---|---|
| 1. Discrepancias | **Una tarjeta por discrepancia**, con todas sus guías. Cada guía tiene su valor, su «Ver guía original», «Es correcta», «Corregir …» y «Corregir N° de guía». El encabezado dice «Guías 482263 · 482264». Atlas no asume cuál tiene el error: un dato escrito sin nombrar la guía recibe la pregunta «¿cuál?» y no cambia nada. |
| 2. Cierre conjunto | Corregir cualquiera de las guías cierra la tarjeta común, porque la regeneración abarca todas las guías de la tarjeta. «Ambas son correctas (diferencia legítima)» deja una confirmación por guía en el ledger, sin cambiar datos. |
| 3. Guías históricas | «Excluir de la operación porque …» exige un motivo de al menos 10 caracteres y usa el registro de investigación existente, con la clase `EXCLUIDA_DE_OPERACION`. Es auditable, se consulta con «muestra las guías excluidas», se revierte con «reincorpora la guía N» y **no borra nada**. Una guía que está en un viaje no se excluye. |
| 4. Folio mal leído | «el folio es 482187» se corrige desde la tarjeta (82187→482187), que se traslada al folio nuevo. |
| 5. Sin transporte impreso | «Sin transporte impreso: esperar información externa» registra la espera y la incidencia `TRANSPORTE_AUSENTE_DOCUMENTAL`, y se retira con «ya no espera información externa». Una lectura OCR parcial se rechaza, porque eso es un error de lectura. |
| 6. Sugerencias | Cada sugerencia tiene un nivel (probable, posible o dudosa) y el detalle «A favor» / «En contra», incluida la contradicción con la lectura OCR. Las dudosas dicen «Usar igualmente en B1». **Nada se asocia solo.** |
| 7. Navegación | «← Caso anterior / Caso siguiente →» entre casos, y «← Decisión anterior / Decisión siguiente →» dentro de un caso, con «Decisión X de N de este caso». |
| 8. Contadores | «X casos · N decisiones pendientes», «Pendientes: X casos · N decisiones» y cuántas guías están en espera de información externa. |
| 9. B1 en la tarjeta | Muestra el tiempo transcurrido («aplicando el cambio…» o «preparando la vista previa…», «no vuelvas a enviar») y no admite un segundo envío. El resultado queda en un aviso arriba de Revisión, aunque la tarjeta se cierre (P-037). |
| 10. Varios datos | Varios datos de una guía, separados por «;», dan **una** vista previa y **una** confirmación, todo o nada. Usan el lote de la ficha B1 existente. |

**Se conserva todo lo anterior:** F1, el actualizador protegido, P-026, P-028, el caso 377119, el lanzador corregido, la guardia de kits, el sello del par y las guías invisibles de P-036. Ningún archivo de infraestructura cambia, y los 5 archivos reservados de Desktop tampoco.

| Componente | Base = retorno | Destino |
|---|---|---|
| Motor | `entrega/p0-invisibles-20261220/motor` · `a1068315d24f4695139b123cb2d733262152ebe4` | `entrega/p036-fase2-20261221/motor` · `8d378d7` |
| Desktop | `2b72f68` (ASAR `e9f14749…`, puente `36b58bd4…`) | `c104a0e` (ASAR `a57709f4…`, mismo puente `36b58bd4…`) |
| ZIP | `desktop-2b72f68-e9f14749.zip` · `f412646f…`, Drive `2026-12-20/` | `desktop-c104a0e-a57709f4.zip` · `19d53e9e…`, Drive `2026-12-21/` |

## Antes de la ventana

1. Recuperar el kit en una copia separada (rama `kit/p036-fase2-20261221`) y comprobar que el commit coincide con el del manifiesto.
2. Bajar de Drive y cotejar los SHA-256 con `SHA256SUMS.txt`:
   - `2026-12-21/manifiesto.json`;
   - `2026-12-21/desktop-c104a0e-a57709f4.zip`;
   - `2026-12-20/desktop-2b72f68-e9f14749.zip` (recuperación).
3. Comprobar la base del equipo: Motor en `a106831`, `app.asar` en `E9F14749` y el kit `actualizacion_p0_invisibles_20261220.json` en INSTALADA. **Si no coincide, no seguir.**
4. Desktop cerrado, sin operaciones en curso y con el último PULL terminado con FIN 0.

## Instalación (solo CASA, con autorización)

```powershell
$p = @{
  Equipo = 'CASA'
  Paquete = '<carpeta>\desktop-c104a0e-a57709f4.zip'
  PaqueteRecuperacion = '<carpeta>\desktop-2b72f68-e9f14749.zip'
  ManifiestoDistribucion = '<carpeta>\manifiesto.json'
  RaizRespaldoReportes = 'D:\Atlas-archivo\CASA'
}
.\actualizar.ps1 @p                                              # simulación: no cambia nada
.\actualizar.ps1 @p -Aplicar -Confirmo ACTUALIZAR-P036-FASE2     # instalación
```

La simulación y la instalación siguen el procedimiento del kit anterior:

1. Respaldo verificado con el PULL en pausa.
2. Instalación del Motor y paso por la compuerta del Motor nuevo, que ahora incluye las marcas de P-036 fase 2.
3. Instalación de Desktop A57709F4 y sello del par.
4. **Apertura de Desktop por el acceso directo oficial**, con su comprobación.
5. Restitución de las tareas.

**Si algo falla,** vuelve a la base exacta `a106831 + E9F14749`, con el sello previo.

## Revertir

```powershell
.\actualizar.ps1 -Equipo CASA -Operacion Revertir                                           # simulación
.\actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-P036-FASE2
```

- La recuperación interrumpida se retoma con `-Operacion Recuperar`.
- Conservar:
  - `%LOCALAPPDATA%\Atlas\actualizacion_p036_fase2_20261221.json`;
  - las carpetas `respaldo-p036-fase2-*` y `respaldo-datos-p036-fase2-*`;
  - la rama `respaldo/antes-p036-fase2-*`.
- **Revertir no toca la bandeja ni los datos.**
- **Las decisiones confirmadas con B1** (correcciones, confirmaciones, exclusiones y esperas) quedan en el ledger y en el registro de investigación. El Motor de la base no conoce la clase `EXCLUIDA_DE_OPERACION`, pero respeta el registro como retención (`archivos_en_investigacion`).

## Después de instalar

1. Cerrar Desktop y volver a abrirlo desde el acceso directo «Atlas Viajes».
2. Esperar un PULL con FIN 0. Su fase `visibilidad_documentos` publica las tarjetas en el formato nuevo:
   - las discrepancias quedan en una tarjeta con todas sus guías;
   - **el número de decisiones baja**, porque cada par de tarjetas de una discrepancia pasa a ser una sola (en la copia del 18/12, 22 → 21).
3. En Revisión, comprobar:
   - la tarjeta 475723/475724: una por guía con sus originales;
   - la navegación entre casos y entre decisiones;
   - los contadores de casos y decisiones.

**El kit no corrige ni confirma ningún dato:** cada decisión es de Javier.

## Límites conocidos

- **Apertura directa.** Abrir `Atlas Viajes.exe` directamente no pasa por el lanzador (P-035, pendiente).
- **Identidad del equipo.** La identidad real del equipo no se puede probar en el mundo sintético.
- **Huella del original excluido.** El registro de exclusión guarda la huella SHA-256 del original solo si el documento está en la raíz de trabajo. En las copias de certificación no estaba, y la huella quedó vacía.

## Validación aislada del kit

```powershell
.\validar.ps1 -Equipo CASA -Base C:\Atlas\pruebas\<carpeta nueva> -Repo <clon Motor con 8d378d7 y a106831> `
  -Paquete <zip nuevo> -PaqueteRecuperacion <zip base> -Python C:\Atlas\Proyecto-Atlas\.venv\Scripts\python.exe
```

Requiere el Desktop real cerrado. Es la misma validación del kit anterior, derivada con `herramientas/derivar_kit_p036_fase2.py`. El retroceso de Desktop vuelve al ASAR de la base (E9F14749).

**Resultado (18/12/2026, con el Desktop real cerrado):**
- CASA: 76/76 → `evidencia/validar_casa.json`.
- OFICINA: 76/76 → `evidencia/validar_oficina.json`.
- La instalación real quedó intacta en ambas corridas: ASAR, `consulta_python`, acceso directo oficial y su registro de inicio.

**Ensayo del Cloud con el descriptor anterior (cambio respecto del kit anterior).** El certificado de `P0-20261220-A106831` no está en la historia de 8d378d7; está en el commit de certificación posterior. Por eso el ensayo tiene ahora dos pasos:
1. Sin aprobación local, el Motor rechaza el descriptor en la compuerta de certificado («falta aprobación local de certificados»).
2. Con ese certificado anclado en `refs/atlas/certificados` del mundo de prueba (`herramientas/manifiesto_P0-20261220-A106831.json`, huella verificada), lo rechaza el control de retroceso (merge-base).

En los dos casos el Motor no aplica nada y abre el par vigente sin cambios.

**Corridas que fallaron antes de las definitivas.** Su evidencia está en `C:\Atlas\pruebas\p0-invisibles-20261218\evidencia3`.
- Primera corrida de CASA: falló el ensayo del descriptor anterior por la causa descrita arriba.
- Segunda corrida de CASA: explorer no lanzó el acceso directo en 60 s y el lanzador no llegó a ejecutarse. El registro de inicio no tiene ninguna línea nueva. Es una falla del entorno, que no se repitió.
