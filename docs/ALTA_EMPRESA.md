# Alta integral de una empresa

Este procedimiento incorpora una empresa nueva a Atlas, junto a MBT y a las que ya existan. Es un comando único, `alta_empresa.py`, y se puede repetir sin riesgo. Cada paso usa el mecanismo que ya tiene Atlas, y ninguno toca MBT ni otra empresa.

## 0. Asistente para el propietario de Atlas (sin archivos ni comandos)

El propietario de Atlas crea una empresa y su administrador inicial con doble clic en
`C:\Atlas\Proyecto-Atlas\alta_empresa.cmd`. El asistente:

1. Pregunta el **nombre** de la empresa. Propone el identificador (`transportes-andes`),
   el usuario del administrador (`admin.transportes-andes`) y su nombre. Enter acepta.
2. Muestra un resumen y pide escribir **CREAR**. Sin esa palabra no se escribe nada.
3. Ejecuta el procedimiento de las secciones 3 y 4 con estos agregados:
   - **Registro en Atlas Cloud.** Si el Worker no conoce la credencial de la empresa,
     el asistente la agrega al secreto `CLOUD_MOTOR_TOKENS_JSON` (sección 4, ya no a mano).
     Si la sesión de Cloudflare del equipo venció, ofrece abrir el navegador para iniciarla.
   - **Administrador inicial.** Pide la contraseña del propietario de Atlas y la nueva del
     administrador, dos veces y distinta. Lo crea el propietario con la identidad existente
     (`identidad.crear_usuario` con sesión de plataforma, bajo el escritor oficial de la
     empresa). Comprueba que el administrador puede ingresar.
4. Termina con **LISTO** (código 0). Si falta algo, lo explica en lenguaje simple y basta con
   volver a abrir el asistente con el mismo nombre: retoma el plan guardado en
   `%LOCALAPPDATA%\Atlas\empresas\<id>\alta\plan.json`, sin volver a preguntar ni pedir
   contraseñas ya usadas.

Lo que **no** hace:

- No activa el inicio de sesión obligatorio. La empresa queda con `exigir_identidad: false`.
- No crea choferes Mobile: el chofer entra al catálogo con `alta_chofer_mobile.py --solo-chofer` y su cuenta la crea el administrador desde Desktop. Ver la sección 6.
- No autoriza ni instala el PULL de la empresa.

Requisito: el propietario de Atlas debe existir. Se crea con
`activacion_identidad_mbt.cmd`, paso «preparar».

Separación de cuentas:

- El propietario vive sólo en `<Drive>/Atlas_plataforma` y no opera ninguna empresa.
- El administrador vive sólo en `catalogos_privados/desktop_usuarios.json` de su empresa
  y no entra a MBT. Por la misma razón, `admin.mbt` no entra a la empresa nueva.

### Registro en Cloud sin perder otras empresas

El secreto del Worker no se puede leer, así que cada registro lo reescribe completo. Para
no borrar a otra empresa, el asistente lo reconstruye desde un mapa de huellas que no
contiene secretos: `<Drive>/Atlas_plataforma/cloud_motor_tokens.json`, con la forma
`{"tokens": {"<sha256 del token>": "<cloud_id>"}}`.

- **Orden de escritura.** Primero el mapa y después el secreto (`wrangler secret put`).
  Una huella de más es inofensiva; una de menos desconectaría a una empresa.
- **Guarda.** Si el secreto ya existe en Cloudflare y el mapa no, el asistente **no lo
  toca**. Queda PENDIENTE con `SECRETO_SIN_RESPALDO` y pide asistencia técnica.
- **Efecto en Cloudflare.** `wrangler secret put` crea una versión nueva del Worker con el
  mismo código. Por eso MBT sigue con su secreto propio (`CLOUD_MOTOR_AUTH_SECRET`).

## 1. Preparar el plan

El plan es un archivo JSON. No lleva secretos.

```json
{
  "version": 1,
  "empresa_id": "transportes-andes",
  "nombre": "Transportes Andes",
  "cloud_id": "cloud-transportes-andes",
  "catalogos_iniciales": "C:\\Atlas\\altas\\andes\\catalogos",
  "choferes_mobile": [
    {"usuario": "luis.reyes", "rut": "12.345.678-5", "nombre": "LUIS REYES"}
  ]
}
```

- **`empresa_id`**: el identificador permanente. Va en minúsculas, con números y guiones. No puede ser `mbt`.
- **`nombre`**: el nombre que Desktop muestra en el menú «Empresa».
- **`cloud_id`**: el identificador de la empresa en Cloud (D1/R2). Es único. El de MBT no se puede usar.
- **`catalogos_iniciales`** (opcional): una carpeta con `choferes.json`, `vehiculos.json`, `clientes.json`, `destinos_maestros.json`, `obras_destinos.json`, `empresas.json`, `plantas.json` o `rutas.json`. Cada archivo debe tener el mismo formato que el del Motor. Solo se usa para los catálogos que aún no existan. `usuarios_mobile.json` no se admite: las cuentas se crean con `choferes_mobile`.
- **`choferes_mobile`**: un chofer nuevo se agrega al catálogo y recibe su cuenta. Si el chofer ya está en el catálogo, solo se crea su cuenta.

## 2. Revisar sin escribir

```
cd C:\Atlas\Proyecto-Atlas
.venv\Scripts\python.exe alta_empresa.py --plan C:\Atlas\altas\andes.json --raiz-mbt "G:\Mi unidad\Atlas" --revisar
```

## 3. Ejecutar

```
.venv\Scripts\python.exe alta_empresa.py --plan C:\Atlas\altas\andes.json --raiz-mbt "G:\Mi unidad\Atlas" [--autorizar-pull-horas 8] [--instalar-tarea-pull]
```

El comando pide en consola la contraseña inicial de cada chofer que la necesite, y la pide dos veces. La contraseña nunca va en argumentos ni en archivos.

| Paso | Qué hace (mecanismo existente) | Dónde escribe |
|---|---|---|
| `registro` | Marca de la empresa (`aislamiento_empresas.inicializar_empresa`), desde un proceso de alta de esa empresa | `G:\Mi unidad\Atlas_empresas\<id>\catalogos_privados\empresa_identidad.json` |
| `estructura` | Crea las carpetas y los catálogos base o iniciales que falten, con el turno local | raíz de la empresa |
| `credencial` | Token Motor propio, aleatorio, que no se muestra | perfil Windows `ATLAS_CLOUD_MOTOR_TOKEN__<ID>` |
| `pull-config` | Política `lease_cloud` de la empresa | `%LOCALAPPDATA%\Atlas\empresas\<id>\desktop_operacion.json` |
| `pull-autorizacion` | Solo con `--autorizar-pull-horas N`: autorización temporal de Javier | `...\empresas\<id>\pull_autorizacion.json` |
| `pull-tarea` | Plan de la tarea `Atlas PULL <id>`; con `--instalar-tarea-pull`, se registra deshabilitada | Programador de tareas |
| `cloud` | Comprueba que el Worker reconoce el token. Solo lectura | — |
| `custodia` | Línea base Cloud (`estado_confirmado --sembrar`) bajo el lease de la empresa | D1/R2 de la empresa |
| `mobile:<usuario>` | Ver detalle abajo | catálogos de la empresa y D1 |
| `registro-desktop`, `verificar` | Comprobación final: marca visible para Desktop, catálogos completos, custodia sin diferencias | — |

El paso `mobile:<usuario>` hace lo siguiente:

1. Comprueba en D1 que el nombre de usuario no pertenezca a otra empresa.
2. Ejecuta `alta_chofer_mobile.py` con el escritor oficial.
3. Publica la cuenta en D1 con `migrar_usuario_mobile_cloud.py`.
4. Prueba el ingreso.

Códigos de salida:

- **0**: alta completa.
- **3**: falta un paso humano.
- **2**: error. Lo ya hecho se conserva. Hay que corregir la causa y repetir.

Cada ejecución deja un registro sin secretos en `%LOCALAPPDATA%\Atlas\empresas\<id>\alta\`.

## 4. Paso humano en Cloud (código 3)

La primera vez, el paso `cloud` queda PENDIENTE porque el Worker todavía no conoce el token. El comando imprime una línea como esta, que también queda en `alta\cloud_motor_token.json`:

```
{"<sha256 del token>": "cloud-transportes-andes"}
```

1. Agregue esa entrada al secreto `CLOUD_MOTOR_TOKENS_JSON` del Worker, **conservando las entradas existentes**, con `wrangler secret put CLOUD_MOTOR_TOKENS_JSON`.
2. Repita el mismo comando del paso 3. Esta vez se completan `custodia`, `mobile` y `verificar`.

Atlas nunca escribe ese secreto por su cuenta.

## 5. Garantías

- **Idempotencia.** Repetir el comando completa lo que falte y no cambia lo hecho. Nada se reemplaza: una configuración PULL distinta, un `cloud_id` distinto para la misma empresa o un usuario de otro chofer dan error, y no se escribe nada.
- **Aislamiento.**
  - Cada paso corre en un proceso con el entorno de la empresa, con su guarda activa.
  - El orquestador no importa `atlas_core` y no pasa a la empresa ninguna variable `ATLAS_*` de MBT.
  - El proceso de alta (`ATLAS_EMPRESA_ALTA=<id>`) solo puede listar `Atlas_empresas` y leer las marcas de las demás empresas, para no repetir un `cloud_id`. No puede leer sus datos ni escribir en ellas.
  - Los procesos normales siguen sin ver ninguna otra empresa.
- **Usuarios Mobile.** D1 es una sola tabla para todas las empresas. El UPSERT nunca modifica la fila de un usuario de otra empresa, y después se vuelve a leer la fila para comprobarlo.
- **Escrituras protegidas.** En una raíz compartida (Drive), todas las escrituras pasan por el turno local y, una vez sembrada la custodia, por el escritor oficial.

## 6. Pendientes fuera de este procedimiento

- Cargar la geografía y los catálogos operativos reales. `catalogos_iniciales` solo copia archivos ya preparados.
- Configurar la empresa en OFICINA. Allí la empresa aparece por su marca, pero el token se registra en cada PC.
- Las plantas AZA están fijas en la PWA y en el Worker.
- El rótulo de exportación.
- Los usuarios de acceso a Desktop: el asistente crea el administrador inicial (sección 0) con la identidad instalada (Motor bf8012c y Desktop A47EE184). Los demás usuarios los crea ese administrador. El inicio de sesión obligatorio se activa aparte y no forma parte del alta.
- Los choferes Mobile de una empresa nueva se dan de alta después del asistente. Requieren Cloud consolidado (`integracion/cloud-consolidada-20261207`), que aún no está desplegado; producción sigue en el Worker `dd8b61e`. Son dos pasos:
  1. El chofer entra al catálogo de la empresa con `alta_chofer_mobile.py --raiz-atlas <raíz de la empresa> --rut <RUT> --nombre "<NOMBRE>" --empresa <cloud_id> --solo-chofer`, ejecutado bajo el escritor y con el entorno de la empresa. No lleva usuario ni contraseña, y no deja una credencial local.
  2. El administrador de la empresa crea la cuenta Mobile desde la ficha del chofer en Atlas Desktop (`usuarios_atlas.py mobile-crear` es el mismo camino). D1 es la autoridad de esa cuenta: los mecanismos heredados (`migrar_usuario_mobile_cloud.py`, `reactivar-chofer`, SQL directo) no pueden sobrescribirla, reactivarla, borrarla ni crearle una cuenta paralela (`CUENTA_ADMINISTRADA_EN_CLOUD`).

  `choferes_mobile` del plan sigue usando el canal heredado: el UPSERT acotado por empresa de Cloud `2031e50` y `wrangler d1`. El asistente no lo ofrece.
- La raíz de trabajo local (P0.3.1) es sólo de MBT. Una empresa nueva escribe en su raíz de Drive bajo su escritor oficial (lease Cloud + custodia), como en la validación de noviembre.

## 7. Validación

Asistente guiado (07/12/2026), con el Worker de producción `dd8b61e` en proceso y el sustituto de `wrangler secret` (`secreto_prueba.py`), sin Cloudflare, G: ni MBT real:

```
.venv\Scripts\python.exe -B scripts\validacion_multiempresa\validar_alta_guiada.py <mundo> <checkout Cloud dd8b61e> <checkout Desktop 73ecef4>
```

Cubre 24 verificaciones, con la transcripción de cada sesión del asistente en `evidencia/asistente_NN.txt`:

- cancelar sin escribir y rechazo de `mbt`;
- Cloudflare sin sesión (PENDIENTE), inicio de sesión ofrecido y registro automático;
- contraseña errónea del propietario (se detiene sin crear nada);
- alta completa con su administrador, ingreso por el camino de Desktop y rechazos cruzados (propietario, `admin.mbt`, empresa nueva);
- Desktop instalado lista la empresa;
- repetición idempotente sin pedir contraseñas;
- otra empresa sin perder la anterior en el secreto y alta repetida desde otro equipo rechazada;
- guarda `SECRETO_SIN_RESPALDO`;
- barrido sin contraseñas ni tokens en disco y MBT byte a byte idéntica.

Incorporación completa de una segunda empresa (consolidación del Motor comercial, 07/12/2026). Corre con el Worker de Cloud consolidado en proceso, que incluye la identidad administrativa y la autoridad D1:

```
.venv\Scripts\python.exe -B scripts\validacion_multiempresa\validar_incorporacion_empresa.py <mundo> <checkout Cloud consolidado> <checkout Desktop>
```

Cubre 35 verificaciones:

- el asistente crea la empresa;
- el administrador entra a su empresa y a Cloud;
- el chofer entra al catálogo con `--solo-chofer`;
- el administrador crea su cuenta Mobile, y queda auditada;
- el chofer inicia sesión y envía una guía, y la recibe el PULL de la empresa en su raíz, con la autorización PULL como decisión aparte y sin tarea programada (MBT envía el mismo `envio_id` y no se cruzan);
- los mecanismos heredados son rechazados sin cambios en D1: UPSERT, `--reactivar`, cuenta paralela, `reactivar-chofer` con o sin el espejo local, y DELETE directo;
- el administrador vuelve a habilitar la cuenta;
- la cuenta heredada de MBT queda intacta y la MBT ficticia es idéntica byte a byte;
- el barrido no encuentra contraseñas en disco.

Procedimiento por plan (noviembre):

Prueba de punta a punta en un entorno sintético con el Worker real en proceso, sin G:, sin Cloudflare y sin MBT real:

```
.venv\Scripts\python.exe -B scripts\validacion_multiempresa\validar_alta.py <mundo> <checkout Atlas-Mobile-Cloud> <checkout Desktop>
```

Cubre 37 verificaciones:

- revisión sin escritura;
- alta con el token aún desconocido para Cloud (PENDIENTE);
- paso humano y repetición que completa el alta;
- tercera repetición idempotente;
- login, envío y PULL reales de la empresa;
- rechazos: usuario homónimo de otra empresa, `cloud_id` repetido, `mbt`, escritura sin turno;
- alta de una tercera empresa;
- MBT byte a byte idéntica y barrido de marcadores.
