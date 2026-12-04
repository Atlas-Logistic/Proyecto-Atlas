# Activación de MBT como primer cliente de Atlas

Estado al 04/12/2026: **preparado, sin instalar y sin activar.** Hasta que Javier
lo autorice, CASA y OFICINA siguen funcionando igual que hoy, sin pedir usuario.

Este documento explica tres cosas:

- cómo Javier define su contraseña y activa el inicio de sesión;
- cómo se recupera el acceso si algo falla;
- qué riesgos quedan.

Reutiliza la identidad multiempresa ya existente: `atlas_core/identidad.py`,
`usuarios_atlas.py` (ver `docs/IDENTIDAD_PERMISOS.md`) y el acceso de Desktop.
No hay una implementación nueva.

## 1. Quién es quién

| Cuenta | Rol | Qué puede hacer |
|---|---|---|
| `propietario.atlas` | `superadministrador_atlas` (dueño de la plataforma) | Crear o reponer el administrador de MBT, y nada más: no ve datos ni opera. Se guarda en `<Drive>/Atlas_plataforma/usuarios_plataforma.json`, fuera de la carpeta de MBT. |
| `admin.mbt` | `administrador_empresa` | Operar MBT (consultar, corregir, configurar) y administrar los usuarios de MBT. |
| supervisores (opcional) | `supervisor` | Consultar y corregir. No administran usuarios. |
| choferes Mobile | `chofer` | **Sin cambios.** Siguen entrando a Mobile como hoy. La activación no toca sus cuentas. |

El propietario y el administrador deben tener **contraseñas distintas**: el
asistente rechaza la misma contraseña para ambos. Así, perder una no deja sin
salida: el propietario puede reponer al administrador.

## 2. Qué cambia al activar

- El registro de MBT queda en `catalogos_privados/desktop_usuarios.json` con
  `exigir_identidad: true`. Viaja por Drive y la custodia como el resto de
  los catálogos, así que **CASA y OFICINA leen el mismo registro**. Ningún
  equipo tiene una configuración propia que pueda desactivarlo.
- **Desktop** abre la pantalla «Atlas — Acceso». Sin usuario no se abre nada.
  - El menú **Sesión → Cerrar sesión** cierra la ventana y la sesión.
  - Si se desactiva un usuario o se le cambia el rol o la contraseña, su
    ventana se cierra en menos de 15 segundos.
- **Motor**: todo programa operativo exige una sesión válida y lo niega con el
  código 77 si no la hay.
  - Funcionan sin sesión, como procesos del sistema: el PULL, la custodia, el
    arranque (`iniciar_atlas.ps1`, `actualizar_atlas`), los workers OCR y Mobile.
  - Las correcciones B1 quedan registradas a nombre de la persona (por
    ejemplo `mbt:admin.mbt`), no de `JAVIER_DESKTOP`.
- Las sesiones duran 8 horas. Después de 5 contraseñas erróneas hay que
  esperar 30 segundos. En disco sólo queda la huella (sha256) de cada sesión,
  en `%LOCALAPPDATA%\Atlas\identidad\sesiones`, y el hash pbkdf2 de cada
  contraseña.

## 3. Pasos (en orden)

### 3.1 Instalar el código, que queda inactivo (requiere autorización)

El código nuevo no cambia nada mientras el registro no diga
`exigir_identidad: true`.

- **CASA:** kit en `C:\Atlas\pruebas\casa-mbt-identidad-20261204\instalacion`.
  - `instalar.ps1` sin parámetros sólo simula.
  - `instalar.ps1 -Aplicar -Confirmo INSTALAR-CASA-MBT-IDENTIDAD` instala:
    Motor `1aacffa` → rama `feat/mbt-identidad-20261204` (avance rápido) y
    `app.asar` BECDFEC4 → candidato con acceso por empresa.
  - `verificar.ps1` comprueba sin escribir datos.
  - `revertir.ps1 -Confirmo REVERTIR-CASA-MBT-IDENTIDAD` vuelve al código anterior.
- **OFICINA:** el mismo Motor y el mismo `app.asar`, desde la rama remota
  `integracion/casa-mbt-identidad-20261204`, que publica el instalador de CASA.
  **Sin esto no se debe activar** (ver 3.4).

### 3.2 Preparar: Javier define las contraseñas (no activa)

En CASA, doble clic en `C:\Atlas\Proyecto-Atlas\activacion_identidad_mbt.cmd`,
opción **2) preparar**:

1. Contraseña nueva del propietario de Atlas: escribirla dos veces.
2. Contraseña nueva de `admin.mbt`: escribirla dos veces, distinta de la anterior.

Reglas de las contraseñas:

- Mínimo 12 caracteres.
- No se muestran al escribirlas.
- No pasan por argumentos, archivos ni registros: sólo queda su hash.

El asistente hace cuatro cosas:

1. Crea al propietario.
2. Crea a `admin.mbt`.
3. Comprueba que `admin.mbt` puede iniciar sesión.
4. Deja la exigencia **desactivada**.

Opción **3) verificar**: comprueba una contraseña sin cambiar nada.
Opción **1) estado**: sólo lee.

### 3.3 Comprobar en OFICINA

Con OFICINA ya actualizada (3.1), abrir el mismo asistente allí, opción
**3) verificar**. Debe reconocer a `admin.mbt`: las credenciales llegaron por
Drive. Si dice que no existe, esperar a que Drive sincronice; no crear otro
usuario.

### 3.4 Activar

En CASA, el mismo asistente, opción **4) activar**. Pide dos cosas:

- la frase `ACTIVAR-IDENTIDAD-MBT`;
- confirmar que OFICINA ya tiene la versión nueva (`--oficina-actualizada`).

Antes de cambiar nada, el asistente comprueba que se cumplen todas estas
condiciones; si falta alguna, sale con el código 3 y no cambia nada:

- existe un `admin.mbt` activo y existe el propietario;
- el Desktop instalado en este equipo ya sabe pedir usuario por empresa;
- la contraseña de `admin.mbt` es correcta.

Después activa y **se prueba a sí mismo**. Un programa del Motor sin sesión
debe ser negado (77) y, con la sesión de `admin.mbt`, debe funcionar (0). Si
cualquiera de las dos pruebas falla, **desactiva de inmediato** y lo informa.

### 3.5 Uso diario

- Abrir Atlas como siempre y entrar con usuario y contraseña.
- Para cambiar de persona: **Sesión → Cerrar sesión**.

Para crear supervisores (opcional), con una sesión de `admin.mbt`:
`usuarios_atlas.py crear --usuario <u> --nombre "<n>" --rol supervisor`
(la contraseña se lee por stdin).

## 4. Recuperación: nunca quedarse sin acceso

| Situación | Salida |
|---|---|
| Olvidó la contraseña de `admin.mbt` | Asistente, opción **6) reponer-administrador**, con la contraseña del propietario. Desactiva al administrador anterior y crea uno nuevo. Si la creación falla después de desactivar, repetir **sin** `--desactivar-anterior`. |
| Quiere volver a operar sin usuario | Opción **5) desactivar**: frase `DESACTIVAR-IDENTIDAD-MBT` más la contraseña de `admin.mbt`. |
| Olvidó ambas contraseñas, o algo impide entrar | `revertir.ps1 -Confirmo REVERTIR-CASA-MBT-IDENTIDAD` (y lo mismo en OFICINA). Devuelve el código anterior, que **no conoce la exigencia**: Atlas vuelve a abrir sin usuario y no se pierde ningún dato. Luego, quien administre Windows puede respaldar y retirar `usuarios_plataforma.json` y volver a **preparar**. |
| El registro de usuarios se corrompe | Motor y Desktop **bloquean**: no abren sin control. Se restaura desde la custodia o el respaldo, o se aplica la fila anterior. |

Ninguna recuperación toca los datos operacionales: dataset, ledger, reportes
y catálogos de choferes, clientes y obras.

## 5. Riesgos residuales (conocidos y aceptados)

- **Retraso de Drive.** Una revocación hecha en un equipo llega al otro cuando
  Drive sincroniza el registro publicado, normalmente en minutos. Hasta
  entonces, una sesión abierta en el otro equipo sigue viva.
- **Prioridad de 10 minutos entre equipos.** Si un equipo acaba de escribir, el
  otro no puede escribir el registro durante 10 minutos. El asistente lo dice
  con «PRIORIDAD_OTRO_EQUIPO». Conviene administrar usuarios desde un solo
  equipo.
- **Límite del control.** Controla el uso de Atlas, no el acceso a los
  archivos: quien administra la cuenta de Windows puede leer los archivos.
- **Scripts de verificación posteriores.** Con la exigencia activa, los
  scripts de `scripts/` y los `python -c` del Motor necesitan una sesión
  (`ATLAS_SESION`) o se niegan con 77. Las verificaciones de los agentes deben
  correr con una sesión de `admin.mbt` que abra Javier, o en una copia.
- **Comandos que no se deben usar.** `usuarios_atlas.py desactivar-chofer`
  existe, pero **no se usa**: las cuentas Mobile de los choferes no se tocan
  en esta activación.
- **Sesiones de 8 horas.** Una jornada más larga pide volver a entrar.

## 6. Validación realizada (04/12/2026)

- **Motor.** Las pruebas de `tests/test_identidad*.py` pasan (27 de 27).
  - Incluye que los procesos desatendidos lanzados como archivo no pidan sesión.
  - La suite completa no tiene fallos nuevos frente a la base `1aacffa`
    (ver el informe de la rama).
- **P0 en dos equipos** (`scripts/validacion_identidad_mbt/validar_p0.py`):
  44 de 44.
  - CASA y OFICINA con raíz publicada y raíz de trabajo, lease simulado y Drive
    simulado.
  - OFICINA reconoce a `admin.mbt` sin tener el turno.
  - La revocación se propaga entre equipos.
  - La prioridad del otro equipo se informa.
  - No quedan secretos en disco.
- **Desktop empaquetado** sobre una **copia aislada** de los datos reales de MBT
  (`copia_mbt.py` y, en Desktop,
  `scripts/validacion_identidad_mbt/validar_empaquetado.js`): 13 de 13.
  - El acceso se exige sin configuración del equipo.
  - Se rechazan:
    - una contraseña errónea;
    - un usuario de otra empresa;
    - el propietario de Atlas, que no tiene acceso operativo.
  - `admin.mbt` puede:
    - consultar con B1 (771 viajes);
    - abrir Revisión;
    - generar el Excel y la vista previa del PDF;
    - aplicar una corrección B1 en la copia, registrada a nombre de
      `mbt:admin.mbt`.
  - Una empresa ficticia abre en paralelo, sólo con sus datos y en modo de
    consulta.
  - **Cerrar sesión** por el menú nativo funciona: la sesión del Motor se borra.
  - El supervisor corrige a su nombre (`mbt:sup.mbt`).
  - Desactivar al supervisor cierra su ventana y le impide volver a entrar.
  - No hay contraseñas en disco.
  - Producción quedó intacta: asar instalado, G:, `C:\AtlasTrabajo`,
    LOCALAPPDATA y APPDATA reales.
