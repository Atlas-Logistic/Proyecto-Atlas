# Alta autónoma de vehículos desde Desktop (Motor) — 09/12/2026

Base: Motor 9816a43 (instalado en CASA). Pareja Desktop: rama `feat/alta-vehiculo-desktop-20261209`
(asar candidato 271C40F9 sobre C13B9D68). **Sin instalar.**

## Revisión previa

El catálogo V1 ya tenía `confirmar_vehiculo` (alta CONFIRMADO/ACTIVO con evidencia de confirmación
humana), pero sólo lo llamaban la bandeja de revisión y la migración. No había alta autónoma: ni
acción oficial, ni CLI, ni botón. El alta reutiliza `confirmar_vehiculo`; no se duplica.

## Piezas

- `atlas_core/alta_vehiculos.py`: normaliza la patente (quita espacios, puntos y guiones; formatos
  AA9999 y AAAA99) y el tipo (`tracto`, `rampla`→CARRO, `camión rígido`→CAMION_RIGIDO, con o sin tilde).
  `validar_alta` rechaza sobre el catálogo de **la raíz de la empresa**. Coincidencia por patente
  canónica o alias:
  - INACTIVO → PATENTE_INACTIVA;
  - CONFIRMADO → PATENTE_DUPLICADA;
  - RECHAZADO → PATENTE_RECHAZADA;
  - otro estado → PATENTE_EN_REVISION, que se resuelve en la bandeja.

  Avisa (no bloquea) de patentes activas parecidas por confusión OCR.
- Acción oficial `VEHICULO_REGISTRAR` (`acciones_operacionales.py`, riesgo OPERACIONAL_REVERSIBLE):
  - la vista previa (token) no escribe;
  - `ejecutar` vuelve a planificar bajo el turno, compara la huella base y aplica `confirmar_vehiculo`
    con `actor` = actor real y `fuente_decision = ACCION_OPERACIONAL:<token>`;
  - deja auditoría y reconcilia la bandeja.
- Nuevo campo `DefinicionAccion.permiso`. VEHICULO_REGISTRAR exige `usuarios.gestionar`, que sólo
  tiene el administrador de empresa. Así un supervisor no puede registrar vehículos por ningún canal
  CORREGIR (CLI de acciones, B1).

  Si no hay sesión y la exigencia de identidad está activa, también se niega. Ese caso lo cubre
  `identidad.exigencia_activa()`, que falla cerrado si el registro no se puede leer.
- `alta_vehiculo.py` (CLI del Desktop, grupo GESTIONAR de la puerta de identidad):
  - `--raiz-atlas --patente --tipo [--solo-validar] [--actor]`;
  - antes de leer nada, aplica `exigir_raiz_de_proceso` (veta las raíces de otra empresa);
  - `--solo-validar` no toma escritor ni deja registro;
  - el alta toma el escritor oficial (lease Cloud o equipo único + turno + custodia, el mismo del alta
    de choferes), revalida bajo el turno, registra por la capa oficial y verifica tres cosas: el
    vehículo registrado, la confirmación humana y que el resto del catálogo quedó intacto.

  Imprime una línea JSON; código 0 = aplicada o válida, 2 = datos, 4 = sin escritor/acceso.

## Disponibilidad para asignar

Un TRACTO o CARRO confirmado queda asignable de inmediato: CHOFER_ASIGNAR_VEHICULO y el alta de
choferes leen el catálogo confirmado. El CAMION_RIGIDO se registra pero no se ofrece para asignar,
porque la asignación de chofer sólo admite tracto y rampla («cuando corresponda»).

## Validación

- `tests/test_alta_vehiculo.py`: 50/50.
- Regresión focal: acciones operacionales, identidad, p0_redundancia, reevaluación f7, alta_chofer*,
  catálogo de vehículos. 237 pruebas pasan; 1 falla
  (`test_modulos_de_la_vista_previa_no_cargan_el_ocr`, ENTRADA_NO_CLASIFICADA) que ya fallaba en 9816a43.
- `scripts/validacion_multiempresa/validar_alta_vehiculo_p0.py`: **44/44**.
  - Mundo sintético: MBT en P0 y Andes con Atlas_empresas presente.
  - Worker en proceso; Desktop empaquetado candidato.
  - Rechazos de formato, de tipo, de duplicada (también con otro tipo), de inactiva y de en revisión.
  - Altas en MBT: tracto BCDF12 y camión rígido GHJK56. BCDF12 se ofrece de inmediato en «Nuevo chofer».
  - El supervisor recibe PERMISO_DENEGADO.
  - Andes registra la rampla ANDE77 en su propio catálogo.
  - Publicación idéntica a la raíz de trabajo; custodia con 0 diferencias y versión nueva; PULL con código 0.
  - Acceso cruzado rechazado en ambos sentidos (raíz publicada y de trabajo, revisión y alta) sin cambios.
  - Registros reales intactos.
  - Evidencia en `C:\Atlas\pruebas\alta-vehiculo-desktop-20261209\evidencia`.

  Para repetirlo:

  ```
  python scripts/validacion_multiempresa/validar_alta_vehiculo_p0.py <mundo> <cloud> <desktop> <carpeta exe>
  ```

## Instalación (no hecha)

Va junto con el Desktop: Motor de esta rama sobre 9816a43 + asar 271C40F9 sobre C13B9D68. Un Desktop
nuevo con el Motor viejo falla cerrado (la puerta de identidad no clasifica `alta_vehiculo.py`). Un
Motor nuevo con el Desktop viejo no cambia nada visible.
