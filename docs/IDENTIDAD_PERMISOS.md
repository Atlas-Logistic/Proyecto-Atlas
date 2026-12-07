# Identidad y permisos por empresa

Usuarios administrativos independientes por empresa. Los permisos se aplican en el backend: en el Motor y en Cloud. Código: `atlas_core/identidad.py` y `usuarios_atlas.py`.

## Roles

| Rol | Dónde vive la cuenta | Puede |
|---|---|---|
| `superadministrador_atlas` | `<unidad>\Atlas_plataforma\usuarios_plataforma.json`, fuera de toda empresa | Crear el primer administrador de una empresa, o reponerlo si la empresa no tiene ninguno activo. Desactivar un administrador. Listar solo los administradores |
| `administrador_empresa` | `catalogos_privados\desktop_usuarios.json` de su empresa | Gestionar usuarios de su empresa: crear, desactivar, reactivar, cambiar rol y restablecer contraseña. Gestionar las cuentas Mobile de sus choferes. Activar la exigencia de identidad. Consultar, corregir y configurar la operación |
| `supervisor` | el mismo registro | Consultar y corregir la operación |
| `chofer` | su cuenta Mobile existente (`usuarios_mobile.json` y D1) | Enviar sus guías. Esto lo aplica el Worker a su sesión Mobile. En el Motor no tiene ningún permiso |

Hay tres reglas que impiden el acceso indiscriminado y el escalamiento de privilegios:

- **Límites del superadministrador.** No tiene ningún permiso operacional. No puede crear un segundo administrador mientras la empresa tenga uno activo. Tampoco puede restablecer la contraseña de un administrador, así que no puede suplantarlo.
- **Límites del administrador.** Solo asigna los roles `administrador_empresa` y `supervisor`. No puede desactivarse a sí mismo ni cambiar su propio rol, de modo que la empresa nunca queda sin administrador.
- **Auditoría.** Cada cambio queda en `auditoria` dentro del registro, con su actor: `plataforma:<u>` o `<empresa>:<u>`.

Los roles `operacion` y `consulta` de la rama de acceso de Desktop se siguen respetando. Equivalen a supervisor y a solo consulta, respectivamente.

## Cómo se aplica

1. **La puerta del proceso.** `atlas_core/__init__.py` ejecuta `identidad.entrar_proceso` después de la guarda de aislamiento. Si el registro de la empresa tiene `exigir_identidad: true`, cada proceso del Motor identifica su punto de entrada en `CAPACIDADES` y exige el permiso que le corresponde:
   - `operacion.consultar`: B1 consultas y Consultas Atlas.
   - `operacion.corregir`: B1 operador, acciones, decisiones y reportes.
   - `operacion.configurar`: migraciones y reconciliación.
   - `usuarios.gestionar`: altas Mobile.

   Los procesos de sistema no necesitan sesión: PULL, mantenimiento, custodia y alta. Un punto de entrada no clasificado se niega; una prueba exige que todo CLI del Motor esté clasificado. Una denegación termina con código **77** y una línea JSON en stderr, por ejemplo `{"error": "PERMISO_DENEGADO", ...}`.
2. **Sesiones.**
   - `usuarios_atlas.py iniciar-sesion` verifica la contraseña (mismo hash pbkdf2 que el Motor) y entrega un secreto de un solo uso. En disco solo queda su huella sha256, en la carpeta local de **esa** empresa: `%LOCALAPPDATA%\Atlas\empresas\<id>\identidad\sesiones`. Las sesiones de plataforma van en `%LOCALAPPDATA%\Atlas_plataforma\sesiones`.
   - El secreto viaja en la variable `ATLAS_SESION`.
   - Una sesión de otra empresa no existe en la carpeta local de esta, y además la guarda de aislamiento impide leer la ajena.
   - En cada uso la sesión se vuelve a comprobar contra el registro. Desactivar, cambiar el rol o restablecer la contraseña la revocan al instante.
   - Tras 5 intentos fallidos hay una espera de 30 segundos.
   - La sesión dura 8 horas; la de plataforma, 1 hora.
3. **Escrituras.** El registro se escribe con el escritor oficial (turno local, lease Cloud y custodia), igual que `alta_chofer_mobile`. Así llega a la custodia y a los demás equipos.
4. **Cloud.** `usuarios_atlas.py desactivar-chofer` pone primero `activo=0` en D1, mediante `migrar_usuario_mobile_cloud.py --desactivar`, que solo actúa si el usuario es de esa empresa. Como el Worker valida `activo` en cada petición, también se rechazan las sesiones Mobile ya abiertas. Después marca la cuenta local. La sesión Mobile de un chofer nunca accede a la API del Motor.

## Uso

Todas las órdenes se ejecutan con el entorno de la empresa, como lo hacen Desktop y `alta_empresa.py`. La contraseña se escribe en la primera línea de stdin.

```
usuarios_atlas.py plataforma-inicializar --usuario propietario --nombre "Propietario Atlas"   (una sola vez)
usuarios_atlas.py iniciar-sesion --usuario propietario --plataforma
ATLAS_SESION=<sesión del superadministrador>
  usuarios_atlas.py crear --usuario ana.admin --nombre "Ana" --rol administrador_empresa
ATLAS_SESION=<sesión de ana.admin>
  usuarios_atlas.py exigir-identidad --activar
  usuarios_atlas.py crear --usuario luis.sup --nombre "Luis" --rol supervisor
  usuarios_atlas.py desactivar --usuario luis.sup
  usuarios_atlas.py desactivar-chofer --usuario pedro.chofer
```

Las demás órdenes son `listar`, `reactivar`, `cambiar-rol`, `restablecer-contrasena`, `reactivar-chofer`, `quien-soy` y `cerrar-sesion`.

Mientras una empresa no active la exigencia, nada cambia. Es el caso de MBT hoy. Para activarla hace falta al menos un administrador activo. Una vez activa:

- dar de alta choferes (`alta_chofer_mobile.py`, o `alta_empresa.py` repetido) exige la sesión de un administrador en `ATLAS_SESION`;
- un registro ilegible o copiado de otra empresa bloquea todos los procesos.

## Integración pendiente con Desktop

No se hizo en esta fase porque Codex trabaja en Desktop. La rama `feat/multiempresa-acceso-desktop-20261118` ya lee este mismo registro. Para integrarla falta:

1. Aceptar los roles nuevos en `ROLES`. Hoy acepta solo `consulta` y `operacion`, y con cualquier otro rol cierra.
2. Al ingresar, llamar a `usuarios_atlas.py iniciar-sesion` y pasar `ATLAS_SESION` a los procesos del Motor que lance.
3. Ocultar en la interfaz las funciones que el rol no tiene. Esto es solo comodidad: el Motor igual las niega.

## Límite declarado

Esto protege la frontera de la aplicación: los procesos del Motor y la API de Cloud. Quien administra la cuenta de Windows o el equipo puede leer y editar archivos directamente, y eso lo cubren el sistema operativo y la custodia. Desktop también lee algunos archivos de datos sin pasar por el Motor; esa lectura la controla la sesión de Desktop (integración pendiente) y no el Motor.

No incluye el panel administrativo, la facturación ni las suscripciones.

## Validación

```
.venv\Scripts\python.exe -B scripts\validacion_multiempresa\validar_identidad.py <mundo> <checkout Cloud> <checkout Desktop>
```

Son 62 verificaciones en un entorno sintético, con MBT y Andes ficticias y el Worker real en proceso. Cubren:

- plataforma y arranque;
- límites del superadministrador;
- gestión por el administrador;
- permisos del supervisor y del chofer;
- intentos de escalamiento;
- puerta sin sesión, con sesión inventada y con un punto de entrada no clasificado;
- accesos cruzados entre MBT y Andes;
- revocación: desactivar, reactivar, restablecer la contraseña, bajar de rol y desactivar un chofer en D1 y en Mobile;
- auditoría, custodia sin diferencias, secretos fuera del disco y MBT intacta.

## Sesión administrativa verificable en Cloud (07/12/2026)

Antes, las sesiones administrativas eran archivos locales del equipo: el Worker no podía verificarlas ni ver su revocación, y el token Motor sólo acredita a la empresa, no a la persona. Ahora el Worker emite y verifica una sesión administrativa propia. La autoridad sigue siendo una sola: este registro (`catalogos_privados/desktop_usuarios.json`), en la última versión que la custodia de la empresa confirmó en Cloud. No hay cuentas en Cloud y el token Motor nunca se acepta como identidad de una persona.

**Contraseña.** Cloudflare no admite PBKDF2 por encima de 100.000 iteraciones, y el registro usa 200.000. Por eso cada cuenta habilitada guarda `cloud_verificador`: la misma contraseña con 100.000 iteraciones, ligada a su `credencial_version` y a la huella de su `password_hash`. Es un dato de la misma cuenta, no una cuenta paralela. El hash local no cambia.

- `crear_usuario` y `restablecer` escriben el verificador.
- `desactivar`, `reactivar` y `cambiar_rol` lo trasladan a la nueva `credencial_version`.
- Si un Motor anterior cambia la contraseña o la versión, el verificador deja de valer. La persona debe habilitarlo de nuevo.

**Cuentas existentes** (por ejemplo, las de MBT creadas por bf8012c) no tienen verificador. La propia persona lo agrega con su contraseña: `usuarios_atlas.py habilitar-cloud --usuario U` (stdin). Usa las mismas reglas y la misma espera que el inicio de sesión. Escribe bajo el escritor oficial y la custodia lo confirma al cerrar el turno. No cambia contraseña, rol ni `credencial_version`, y queda auditado (`habilitar_acceso_cloud`). Hasta entonces, `iniciar-sesion-cloud` responde `ACCESO_CLOUD_NO_HABILITADO`.

**Qué verifica el Worker en cada petición:**

- firma HMAC con `CLOUD_ADMIN_AUTH_SECRET`. Este secreto es propio: con menos de 32 caracteres, o si es igual al secreto Mobile o al Motor, la función queda apagada (503);
- tipo `atlas_admin` y vencimiento a las 8 h;
- sesión registrada en D1 (`admin_sesiones`, migración 0013) y no cerrada;
- en el registro confirmado de ESA empresa: la cuenta está activa, tiene el mismo rol y la misma `credencial_version`, y el rol es de empresa (`administrador_empresa`, `supervisor`, `operacion`, `consulta`). El superadministrador de plataforma y el chofer no tienen sesión administrativa en Cloud.

**Revocación.** Desactivar, cambiar el rol o restablecer la contraseña revoca las sesiones Cloud abiertas en cuanto la custodia confirma el cambio. Con el escritor oficial, eso ocurre al terminar el comando. La sesión queda marcada `CUENTA_MODIFICADA` y no revive al reactivar la cuenta. `cerrar-sesion-cloud` cierra sólo esa sesión (`CERRADA`). Si el registro custodiado no se puede leer o no calza con su huella, se falla cerrado (503 `IDENTIDAD_NO_VERIFICABLE`) sin revocar nada. Tras 5 fallos de contraseña por empresa y usuario hay que esperar 30 s.

**Autorización por empresa.** `exigirAdmin(request, env, empresa, permiso)` en el Worker es el punto único para cualquier operación administrativa futura. Exige que la sesión sea de esa empresa (si no, 403 `EMPRESA_AJENA`) y que tenga el permiso (si no, 403 `PERMISO_DENEGADO`). Protege la lista y la gestión de las cuentas Mobile de la empresa (sección siguiente).

**Rutas:**

- `POST /api/admin/sesion` `{empresa_id, usuario, password}`
- `GET /api/admin/sesion`
- `POST /api/admin/sesion/cerrar`
- `GET /api/admin/empresas/<cloud_id>/usuarios-mobile`

**Uso desde el Motor:**

- `usuarios_atlas.py iniciar-sesion-cloud --usuario U` (stdin) devuelve `sesion_cloud` una sola vez. No se guarda en disco.
- `quien-soy-cloud`, `cerrar-sesion-cloud` y `usuarios-mobile-cloud` leen la sesión de `ATLAS_SESION_CLOUD`.
- El cliente está en `atlas_core/identidad_cloud.py`. Exige HTTPS y usa la empresa Cloud de la marca; para MBT, `empresa-prueba-javier`.

**Validación:**

```
.venv\Scripts\python.exe -B scripts\validacion_multiempresa\validar_identidad_cloud.py <mundo> <checkout Cloud> <checkout Desktop> <Motor anterior 079517d>
```

Son 57 verificaciones con MBT y Andes ficticias, Motor real y Worker real en proceso. Cubren:

- sesión válida;
- permisos insuficientes;
- acceso cruzado y homónimos;
- tokens Motor y Mobile rechazados;
- habilitación de una cuenta creada por el Motor anterior;
- expiración;
- revocación por cierre, desactivación, restablecimiento, cambio de rol y restablecimiento hecho por un Motor anterior;
- auditoría;
- registros reales y asistente 079517d intactos.

**Para producción (no hecho):**

1. Aplicar la migración 0013.
2. Crear `CLOUD_ADMIN_AUTH_SECRET` (secreto nuevo).
3. Integrar el Worker con la línea desplegada: esta rama parte de 6e4b9b4/117899d, no de dd8b61e/2dbec1e.
4. Instalar este Motor.
5. Habilitar las cuentas reales con `habilitar-cloud`.

## Cuentas Mobile de choferes gestionadas por el administrador (07/12/2026)

El administrador de la empresa da de alta, deshabilita, habilita y restablece la contraseña de las cuentas Mobile de SUS choferes. Usa su sesión administrativa Cloud, y cada operación pasa por `exigirAdmin(empresa, "usuarios.gestionar")`. No necesita Wrangler, comandos técnicos ni al propietario de Atlas. El contrato del Worker está en `docs/CUENTAS_MOBILE_ADMIN.md` del repositorio Cloud.

- **Desktop:** el administrador lo usa desde la sección «Cuenta Mobile» de la ficha del chofer (Catálogos › Choferes). Ingresa ahí con su usuario de Atlas. Si la cuenta aún no tiene verificador Cloud, Desktop la habilita automáticamente con la misma contraseña.
- **Motor:** el cliente es `atlas_core/identidad_cloud.py`, con la sesión en `ATLAS_SESION_CLOUD` y la contraseña por stdin:
  - `usuarios_atlas.py mobile-crear --usuario U --chofer RUT`
  - `mobile-deshabilitar --usuario-id ID`
  - `mobile-habilitar --usuario-id ID`
  - `mobile-restablecer --usuario-id ID`
- **Reglas:** el chofer debe estar activo en `choferes.json` tal como quedó confirmado en la custodia. Cada chofer tiene una sola cuenta, y el nombre de usuario debe estar libre en todo Cloud. Deshabilitar o restablecer cierra al instante las sesiones Mobile abiertas. Cada acción queda auditada en D1 (`admin_auditoria_mobile`).
- **Autoridad:** D1 es la autoridad de estas credenciales. `catalogos_privados/usuarios_mobile.json` es un espejo heredado y este canal no lo escribe.

**Validación con el Desktop empaquetado:**

```
.venv\Scripts\python.exe -B scripts\validacion_multiempresa\validar_cuentas_mobile_desktop.py <mundo> <checkout Cloud> <checkout Desktop> <carpeta del exe candidato>
```

Reutiliza el mundo de `validar_identidad.py` y lanza `scripts/validacion_cuentas_mobile/validar_empaquetado.js` del Desktop por CDP. Cubre:

- crear, deshabilitar, habilitar y restablecer desde la ficha, con ingreso Mobile comprobado en cada paso;
- mismo RUT en MBT y Andes;
- cuenta de otra empresa por id;
- supervisor sin permiso;
- auditoría;
- ninguna contraseña en disco;
- registros reales, asar instalado y asistente 079517d intactos.
