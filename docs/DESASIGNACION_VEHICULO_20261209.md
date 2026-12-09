# Desasignación de vehículos (Motor) — 09/12/2026

Parte de Motor 459ffd3 y Desktop f197df9. El administrador retira, desde la sección «Asignar
vehículo» de la ficha del chofer, la asignación vigente de un tracto, una rampla o un camión rígido.
No toca Cloud, Mobile, OFICINA ni asignaciones reales. Sin instalar.

## Modelo

- Las asignaciones siguen siendo evidencias `CONFIRMACION_HUMANA` append-only en el vehículo
  (`vehiculos.json`). Un retiro es una evidencia más, nunca un borrado:
  - `campos_observados.operacion = "DESASIGNACION_CHOFER"`;
  - `campos_observados.rut_chofer_liberado` = RUT normalizado del chofer que lo tenía;
  - sin `rut_chofer_asociado`. Los lectores antiguos la ignoran (ver «Compatibilidad»).
- `asignacion_vehiculos.historial_asignacion(evidencias)` es la regla única:
  - la asignación vigente sigue siendo la explícita más reciente, máximo por `(fecha, rut)`, como
    siempre (sin retiros el resultado es idéntico al de antes);
  - un retiro cierra la asignación más reciente anterior a él (por fecha y orden de registro): el
    vehículo queda sin chofer vigente;
  - las asignaciones cerradas por un retiro se devuelven como periodos `(rut, desde, hasta)`;
  - un traspaso (asignación a otro chofer sin retiro) sigue siendo sólo historial, como antes.
- La usan `decisiones_pendientes._asignaciones_vigentes` y
  `equipo_operacional.asignaciones_vigentes_con_fecha`; por ellas, todo lo que ya dependía de la
  asignación vigente ve el retiro sin cambios propios:
  - fichas de chofer y vehículo (`fichas_choferes.asignaciones_de_chofer`);
  - publicación a Cloud (`cloud_asignaciones_vehiculo`): lo que no se publica, Cloud lo revoca, así
    que Mobile deja de vincular documentos al vehículo retirado sin tocar Cloud;
  - convergencia de identidad conocida, tarjetas VEHICULO_DESCONOCIDO, expediente, revisión.
- El vehículo liberado sigue CONFIRMADO y ACTIVO, con su id, alias, procedencia y evidencias; queda
  disponible para otra asignación (la revisión ya no informa un chofer anterior que traspasar).
- El chofer puede quedar sin vehículo.

## Viajes históricos

El informe de viajes aplica la regla general de equipo por asignación vigente en cada regeneración
(`ResolutorEquipoOperacional`). Sin cambios, retirar un vehículo habría quitado su patente operacional
a las guías antiguas del chofer. Por eso:

- `equipo_operacional.asignaciones_liberadas_con_fecha` entrega los periodos cerrados por un retiro;
- `equipo_por_asignacion_vigente` los usa sólo para guías fechadas dentro del periodo (desde la
  asignación hasta el día del retiro, inclusive);
- si el mismo día valen el periodo cerrado y una asignación nueva del mismo rol, hay dos candidatas y
  la regla se abstiene, como ante cualquier ambigüedad: nunca elige.

Sin retiros, el comportamiento es idéntico al anterior. Los traspasos no ganan periodos (fuera de
alcance).

## Acción oficial `CHOFER_DESASIGNAR_VEHICULO`

- Parámetros: `chofer`, `patente`, `referencia`. Riesgo OPERACIONAL_REVERSIBLE.
- `permiso="usuarios.gestionar"`: sólo el administrador de la empresa, por cualquier canal (Desktop,
  CLI de acciones, B1). Con identidad exigida y sin sesión, se niega.
- Plan: revisión pura `asignacion_vehiculos.revisar_desasignacion`:
  - VEHICULO_NO_DISPONIBLE (no existe o no está CONFIRMADO y ACTIVO);
  - SIN_ASIGNACION_VIGENTE (no está asignado a ese chofer hoy);
  - consecuencias: vehículo activo y disponible, historial, guías del periodo intactas y, si
    corresponde, «El chofer queda sin vehículo asignado».
- Aplicación: `catalogo_vehiculos.desasignar_chofer_de_vehiculo`, bajo el bloqueo de sesión del
  catálogo. Revalida que la asignación vigente sea la de ese chofer y agrega la evidencia.
- Preview, ejecución confirmada, respaldo y auditoría: los de la capa de acciones oficiales.
  Revalidación: RECONCILIAR_BANDEJA.

## Canal desde Desktop

`asignar_vehiculo_chofer.py --desasignar` (sin `--rol`), el mismo script de la asignación:

- mismo escritor oficial (turno local, lease Cloud, custodia) y misma puerta de identidad
  (`asignar_vehiculo_chofer` ya está en GESTIONAR);
- `--solo-validar`: revisión sin escritor ni escritura; devuelve `quedan` y `queda_sin_vehiculo`;
- revisión de nuevo bajo el turno; verificación posterior:
  - sin asignación vigente;
  - vehículo activo del mismo tipo;
  - historial conservado (evidencias previas como prefijo);
  - evidencia del retiro con la persona real;
  - otros vehículos intactos;
- resultado `DESASIGNACION_APLICADA`; `--rol` y `--desasignar` juntos (o ninguno) son error de uso.

## Compatibilidad

- Un Motor anterior (p. ej. OFICINA sin actualizar) ignora la evidencia de retiro: seguiría viendo el
  vehículo asignado. Antes de retirar asignaciones reales deben instalarse CASA y OFICINA con esta
  versión.
- `operaciones_conversacionales` sigue tratando como «ya asociada» una patente que alguna vez estuvo
  asociada a ese RUT. El canal oficial (`CHOFER_ASIGNAR_VEHICULO`) decide sobre la asignación
  vigente y permite reasignarla.

## Validación

Ver `docs/evidencia` del Desktop y la sección del mismo nombre en
`Atlas-Viajes-Desktop/docs/DESASIGNACION_VEHICULO_20261209.md`.

- `tests/test_desasignacion_vehiculo.py`: 22 pruebas.
- Regresiones directamente relacionadas: 65 archivos de prueba (asignación vigente, equipo
  operacional, catálogo de vehículos, acciones oficiales, fichas, publicación Cloud, convergencia,
  B1 de patentes, informe). En la rama: 1107 OK, 12 fallos. En la base 459ffd3: 1085 OK y los mismos
  12 fallos (previos, idénticos). Las 22 de diferencia son las nuevas.
- Integral P0 con Desktop empaquetado: `scripts/validacion_multiempresa/validar_desasignacion_p0.py`
  (+ `informe_desasignacion.py`).
- Resultado integral: 50/50 (MBT P0 + Andes, identidad exigida, Worker Cloud 33f90c4 local, Desktop
  empaquetado con asar candidato 2E7E35FB = instalado 2A22180B + 3 archivos de Desktop ec50547):
  - retiro de tracto, rampla y camión rígido con revisión sin escribir;
  - chofer sin vehículo;
  - tracto + rampla → rígido → tracto + rampla;
  - TRAC11 liberado asignado a otro chofer sin traspaso;
  - retiros de lo ajeno rechazados sin escribir;
  - supervisor sin sección y negado en Desktop y en el Motor;
  - Andes retira lo suyo y no alcanza MBT;
  - acceso cruzado rechazado en ambos sentidos;
  - evidencias append-only, auditoría con la persona real, publicada = trabajo;
  - publicación a Mobile sin los retirados;
  - custodia distintos 0 con versión nueva, PULL 0;
  - guía del 05/12 con el mismo equipo en el informe antes y después de los retiros;
  - reales intactos.
  Evidencia: `Atlas-Viajes-Desktop/docs/evidencia/validacion_desasignacion_p0*_20261209.json`.
