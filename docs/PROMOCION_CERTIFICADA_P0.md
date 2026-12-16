# Publicador P0 con promoción certificada

CASA, 16/12/2026. Rama feat/p0-promocion-motor-20261216 basada en
[6085fd0](https://github.com/Atlas-Logistic/Proyecto-Atlas/commit/6085fd07e80cd0e4a526fc3d4e97196332997742).
Reserva a2fa0f2. Implementación probada en aislamiento. Activación pendiente.

## Contrato y separación de responsabilidades

Se aplica el [contrato Cloud ef58139](https://github.com/Atlas-Logistic/Atlas-Mobile-Cloud/blob/ef581393162bd353dd5e5214bbb12b9961f93270/docs/P0_DESCRIPTOR.md)
del [Worker cb2c916](https://github.com/Atlas-Logistic/Atlas-Mobile-Cloud/commit/cb2c916534eb0db5db12630355951311e7ea731d).
El comando de [distribución](DISTRIBUCION.md) conserva sus argumentos.
Solo cambia la publicación. La validación de lectura, el cierre independiente,
el arranque y PULL no requieren credenciales de promoción.

1. El publicador comprueba la versión registrada, GitHub, Drive, los
   bytes del manifiesto certificado, los ZIP, los kits y los retornos.
   El CLI exige la configuración independiente antes de pedir el turno.
   Se mantiene la compatibilidad con un lease ya adquirido por el llamador.
2. Con la custodia alineada se fija la marca base, se rechazan repeticiones
   de la versión vigente y reducciones de nivel. El descriptor se serializa
   una vez con un máximo de 16 KiB. Se renueva el turno y se suben y
   releen el paquete y el descriptor. Una denegación posterior puede dejar
   objetos sin referencia.
3. La autoridad externa valida y firma los bytes solicitados. La credencial
   de solicitud debe estar disponible únicamente en el entorno controlado
   del publicador aprobado. Una versión de cliente declarada por el propio
   solicitante no prueba su identidad.
4. Tras recibir la respuesta, el publicador renueva y comprueba el turno,
   época, custodia, marca remota y caducidad. Envía una sola petición a
   `POST /api/motor/estado/promover` con el Bearer ordinario del Motor
   y exactamente `lease_token`, `version_base`, `descriptor_sha256`,
   `expira` y `firma`. Nunca reenvía por la confirmación general.
5. El Worker verifica ECDSA contra su clave pública, vuelve a comprobar
   descriptor, autor, paquete, nivel y turno y consume la marca de forma
   atómica. Un avance de PULL invalida el permiso. Se esperan HTTP 200,
   CONFIRMADO, versión base más uno y misma época antes de registrar la
   marca local. El cierre y la instalación siguen pendientes.

## Interfaz propuesta para la autoridad externa

Cloud define el mensaje firmado. El servicio de emisión no está incluido
en el Worker ni en esta rama. El adaptador [promocion_version.py](../atlas_core/promocion_version.py)
requiere las siguientes variables inyectadas en el proceso de publicación.

| Variable | Alcance |
|---|---|
| ATLAS_PROMOCION_URL | URL HTTPS completa de emisión, host distinto de Cloud, sin usuario, parámetros ni fragmento |
| ATLAS_PROMOCION_EMPRESA_ID | ID exacto de empresa que Cloud resuelve con la identidad Motor. No inferirlo del nombre del PC |
| ATLAS_PROMOCION_TOKEN | Bearer de solicitud de corta duración, exclusivo de la autoridad. Se rechaza si coincide con el de Motor o Drive |

Aislar el proceso y sus subprocesos de cuentas ordinarias. No configurar
estas variables globalmente, en PULL ni en publicadores antiguos.
La autoridad debe autenticar la carga de trabajo autorizada y comprobar
empresa, política de publicación, certificado registrado y material de
la entrega de forma independiente antes de conceder cada firma. No debe
ofrecer firma libre de hashes. Mantener la privada P-256 fuera del Motor
y de los clientes, bajo custodia del firmante. El Worker recibe únicamente
la pública SEC1 sin comprimir en CLOUD_PROMOCION_P256. Evitar trazas HTTP
con cuerpos o cabeceras, volcados de entorno y registro de autorizaciones.
Usar claves diferentes para pruebas y producción.

El adaptador envía POST JSON a la URL de emisión con su Bearer propio,
sin redirecciones. El cuerpo contiene dos campos.

- `descriptor_base64` contiene los bytes exactos en base64 estándar con
  relleno. Su SHA-256 cubre versión, Motor, Desktop, certificado, nivel,
  autor y fecha, además de cualquier otro byte del descriptor.
- `mensaje` es una cadena JSON compacta. Firmar su valor en UTF-8,
  sin comillas exteriores adicionales, BOM, espacios ni salto final.
  Es el resultado de serializar este arreglo con enteros y hashes hex
  en minúsculas. La autoridad solo recibe la huella del token de turno.

```text
["ATLAS_PROMOCION_V1",empresa_id,version_base,epoca,sha256_utf8_lease_token,descriptor_sha256,expira]
```

El publicador propone una expiración de 120 segundos Unix desde la
solicitud. Cloud admite hasta 300 segundos restantes. Sincronizar relojes.
La autoridad debe responder HTTP 200 y exclusivamente
`{"firma":"<base64url sin relleno>"}`. ECDSA P-256 con SHA-256, 64 bytes
IEEE P1363 r || s, no DER. El cliente comprueba el formato canónico de
86 caracteres y deja la verificación criptográfica al Worker. La firma
no se escribe en el manifiesto, objetos, evidencia ni salida del CLI.

## Errores y operación segura

- Worker anterior 33f90c4 devuelve 404 al nuevo endpoint. Se bloquea
  sin publicar y sin degradación a /confirmar. El anterior continúa
  admitiendo clientes antiguos por la ruta general. Para cerrar esa vía,
  todo el tráfico debe estar protegido por el Worker nuevo. Las tareas
  ordinarias conservan su endpoint y sus propias credenciales.
- Una denegación de la autoridad, pérdida del turno o cambio de la marca
  antes del envío detiene la promoción. Un rechazo 4xx definitivo no se
  reintenta. Revalidar las condiciones antes de solicitar otra firma.
- Ante corte, 408, 5xx o respuesta ambigua, se consulta el manifiesto
  sin repetir el POST. Solo se acredita la operación con marca base + 1,
  entrada única del descriptor de esa misma revisión, SHA esperado y
  descarga idéntica. Si falta evidencia, el CLI devuelve código 1 y
  PROMOCION_INCIERTA. Revisar el historial y la marca antes de decidir,
  incluso si la marca todavía parece igual. Un avance adicional requiere
  conciliación independiente. Nunca reutilizar la autorización.

## Evidencia reproducible y condiciones pendientes

Pruebas en raíz y LOCALAPPDATA temporales, SOLO_DATOS_SINTETICOS=1,
sin credenciales reales. Node 24.22.0, Python 3.12, SQLite en memoria y
R2 simulado. ATLAS_TEST_CLOUD_REPO apunta a un repositorio local con
cb2c916 y 33f90c4. Sin esa variable se omiten los diez casos entre repositorios.
El [arnés](../tests/test_promocion_worker.py) extrae ambos commits por
SHA completo con git archive. Usa un [puente local](../tests/worker_promocion.mjs)
por memoria y tuberías en lugar de conectar a la red. El firmante sintético
genera una clave efímera por proceso. Se prueba la serialización HTTP
del cliente y la verificación Web Crypto real del Worker. No se prueba
TLS en vivo ni la política de una autoridad desplegada.

```powershell
python -m pytest -q tests/test_promocion_worker.py tests/test_promocion_version.py tests/test_distribucion.py tests/test_actualizacion_atlas.py tests/test_estado_confirmado.py tests/test_escritor_operativo.py tests/test_escritor_global_cierre.py
```

**144 pruebas y 5 subpruebas aprobadas**, incluidos los diez escenarios
de integración. El Worker nuevo confirmó una sola petición concurrente,
rechazó reutilización, firma ajena, otra empresa y sustitución del descriptor.
Se comprobó la pérdida de respuesta tras confirmar y la incertidumbre
si no llegó la petición, así como denegación de firma, avance de marca
y rechazo del Worker anterior. Se mantuvieron los bloqueos de certificación.

Antes de activar quedan la verificación del despliegue efectivo, el
servicio de autorización y su clave pública, el acceso oficial de Drive
con manifiesto certificado y el ensayo operativo por equipo indicado
en el [diagnóstico](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/d095b10/docs/CERTIFICACION_OPERATIVA_P0_CASA_20261216.md).
No se modificaron el candidato ni los equipos. Sin despliegue, instalación,
cambio de permisos ni promoción de producto.
