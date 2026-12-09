# Alta de chofer desde Desktop: vehículos y empresa de la raíz

Fecha: 09/12/2026. Rama: `feat/alta-chofer-desktop-20261209`, sobre c23d52c. Desktop: rama homónima sobre a2e7daf. No está instalado.

Atlas Desktop (Catálogos › Choferes › «Nuevo chofer») reutiliza el procedimiento oficial `alta_chofer_mobile.py --solo-chofer`. Este procedimiento registra el chofer y su ficha documental bajo el escritor oficial. Para el alta desde Desktop se agregan tres cosas.

## 1. `--tracto` / `--rampla`

Asignan vehículos **existentes** al chofer nuevo, en el mismo turno del alta, con la acción oficial `CHOFER_ASIGNAR_VEHICULO` de `CapaAccionesOperacionales`:

- **Flujo**: `previsualizar` → `ejecutar`. La capa envuelve al escritor ya tomado y no abre uno nuevo. Se registra la evidencia CONFIRMACION_HUMANA en `vehiculos.json` y el asiento en `operacion/actual/acciones_operacionales.json`.
- **Validación previa** (antes de escribir y de nuevo bajo el turno):
  - el vehículo debe estar CONFIRMADO y ACTIVO;
  - el tracto debe ser de tipo TRACTO y la rampla de tipo CARRO.
  - Códigos de rechazo: `PATENTE_INVALIDA`, `VEHICULO_NO_DISPONIBLE`, `TIPO_VEHICULO_INCORRECTO`, `VEHICULOS_NO_DISPONIBLES` (catálogo ilegible).
  - Si algo no cumple, no se escribe nada.
- **Falla posterior**: `ASIGNACION_PENDIENTE` indica que el chofer y su ficha quedaron registrados y falta la asignación.
- **Incompatibilidad**: no se combinan con `--chofer-existente`.

## 2. `--actor`

Es la etiqueta declarada (por defecto `ALTA_CHOFER`; Desktop envía `JAVIER_DESKTOP`). Con la identidad exigida, el actor registrado en la ficha, las evidencias y la auditoría es la persona de la sesión (`identidad.actor_operacion` → `<empresa>:<usuario>`).

## 3. Empresa de la raíz

Si no se pasa `--empresa`, el Motor la toma de la raíz:

- en MBT, `CLOUD_MBT`;
- en otra empresa, el `cloud_id` de la marca de la empresa del proceso.

Las comprobaciones son las mismas que antes: el proceso pertenece a esa empresa y la raíz es la suya. Un `--empresa` explícito y distinto se sigue rechazando con `EMPRESA_NO_SOPORTADA`. El comportamiento de `alta_empresa.py`, que sí pasa `--empresa`, no cambia.

## Permisos

`alta_chofer_mobile.py` sigue exigiendo GESTIONAR en la puerta de identidad, así que solo el administrador de la empresa puede ejecutarlo. Desktop lo lanza como proceso propio con `ATLAS_SESION`.

## Validación

- **Pruebas unitarias**: `tests/test_alta_chofer_vehiculos.py`, 13 pruebas. Junto con las de alta, lote, alta de empresa e identidad suman 136/136.
- **Arnés integral**: `scripts/validacion_multiempresa/validar_alta_chofer_desktop.py <mundo> <Cloud> <Desktop> <carpeta del exe>`.
  - Usa MBT y Andes ficticias, el Worker real en proceso y el Desktop empaquetado por CDP.
  - Resultado: **44/44**. El detalle está en `docs/ALTA_CHOFER_DESKTOP_20261209.md` del Desktop.
  - El arnés nunca toca G:, el LOCALAPPDATA real ni Cloudflare. Pasa tokens sintéticos al Desktop, cierra la red con proxy salvo 127.0.0.1 y comprueba que los archivos reales no cambien.

## Instalación (no hecha)

Se instala junto con el asar candidato del Desktop. Es compatible hacia atrás: el Desktop instalado no usa estas opciones, y sin ellas el alta funciona como antes.
