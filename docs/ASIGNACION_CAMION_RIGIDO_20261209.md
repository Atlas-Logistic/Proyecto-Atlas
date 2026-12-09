# Asignación de camiones rígidos a choferes (Motor) — 09/12/2026

Parte de Motor 5e30e57 y Desktop ea51d8e. Sólo corrige la limitación que impedía asignar un camión
rígido a un chofer. No agrega otros tipos de vehículo.

## Revisión previa

- El modelo ya admitía camiones rígidos aguas abajo:
  - la regla de asignación vigente lo usa en el campo del tracto y nunca inventa una rampla;
  - las fichas muestran «Camión rígido vigente»;
  - el procesamiento de guías no exige rampla.
- La limitación estaba en tres lugares:
  - la acción CHOFER_ASIGNAR_VEHICULO sólo mapeaba TRACTO y CARRO;
  - `alta_chofer_mobile.py` sólo aceptaba `--tracto` y `--rampla`;
  - la ficha del chofer en Desktop sólo mostraba asignaciones, sin forma de asignar.
- Caso real (lectura): Toledo no tiene asignación. BKYK63 figura como **TRACTO** con procedencia
  CATALOGO_LEGACY, sin confirmación humana. Los únicos tractos en esa situación son BDFG50 y BKYK63.
  - Decisión de Javier («corrección acotada»): al asignarlo como camión rígido, un tracto heredado
    que ninguna persona confirmó queda confirmado como CAMION_RIGIDO.
  - La regla nunca se aplica a un vehículo ya confirmado por una persona (TIPO_CONFIRMADO_POR_PERSONA).
  - El tipo importa porque `recuperacion_incremental` sigue buscando la rampla de un TRACTO, no la de
    un CAMION_RIGIDO.

## Piezas

- `atlas_core/asignacion_vehiculos.py`: revisión pura (nunca escribe). Devuelve
  `{patente, rol, tipo, tipo_registrado, reclasificar, sin_cambios, rut_anterior}` o rechaza con:
  - VEHICULO_NO_DISPONIBLE;
  - TIPO_VEHICULO_INCORRECTO;
  - TIPO_CONFIRMADO_POR_PERSONA;
  - COMBINACION_INCOMPATIBLE: el camión rígido va solo, sin tracto, rampla ni otro rígido vigente
    del chofer; un tracto o una rampla no se suman a un rígido vigente.
- `atlas_core/catalogo_vehiculos.py`:
  - `es_tracto_heredado_sin_confirmar` exige TRACTO, CONFIRMADO, ACTIVO, CATALOGO_LEGACY, sin
    confirmado_por ni fecha, y sin evidencia CONFIRMACION_HUMANA;
  - `confirmar_tipo_camion_rigido_heredado` corre bajo el bloqueo de sesión, agrega una evidencia
    CONFIRMACION_HUMANA (`tipo`, `tipo_anterior`) y conserva el id, los alias, la procedencia y las
    evidencias previas.
- `CHOFER_ASIGNAR_VEHICULO`:
  - nuevo parámetro `rol` (TRACTO, RAMPLA o CAMION_RIGIDO);
  - la revisión anterior muestra la confirmación del tipo y el chofer anterior;
  - la reclasificación exige `usuarios.gestionar` y se revierte si la asociación falla.
- `alta_chofer_mobile.py --camion-rigido`: se rechaza junto con `--tracto` o `--rampla`.
- `asignar_vehiculo_chofer.py` (nuevo): ficha de un chofer existente. Lo usa Desktop.
  - `--solo-validar` revisa sin escritor ni registro de previews.
  - Sin esa opción: escritor oficial, nueva revisión bajo el turno, acción oficial y verificación
    posterior.
  - La raíz debe ser de la empresa del proceso (o su raíz de trabajo P0).
  - La puerta de identidad (grupo GESTIONAR) lo admite sólo para el administrador.
- `alta_vehiculo.py`: el camión rígido registrado ahora es asignable.

## Cambios de comportamiento a tener en cuenta

- `sin_cambios` de CHOFER_ASIGNAR_VEHICULO se calcula sobre la asignación **vigente**, ya no sobre
  cualquier evidencia histórica. Antes, volver a asignar un vehículo a un chofer que lo tuvo alguna vez
  quedaba como «sin cambios» aunque hoy lo tuviera otro.
- La publicación Mobile/Cloud (`cloud_asignaciones_vehiculo`) sigue enviando sólo los roles tracto y
  rampla: Mobile no muestra el camión rígido del chofer. No se cambió porque el encargo excluye Cloud.
  Queda pendiente.

## Validación

Ver la sección final (resultados de esta rama).

## Instalación (no hecha)

Va junto con el Desktop: este Motor sobre 5e30e57 y el asar candidato sobre 271C40F9.
- Un Desktop nuevo con el Motor viejo falla cerrado: la puerta no clasifica `asignar_vehiculo_chofer.py`
  y el Motor viejo no conoce `--camion-rigido`.
- Un Motor nuevo con el Desktop viejo no cambia nada visible.

Tras instalar, Javier puede asignar BKYK63 a Toledo desde su ficha, como camión rígido. BDFG50 es el
otro tracto heredado sin confirmar: sólo se reclasifica si alguien lo asigna como camión rígido.
