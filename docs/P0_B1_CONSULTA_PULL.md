# P0 B1: consultas desde Desktop mientras PULL tiene el escritor (07/12/2026)

Estado: IMPLEMENTADO Y VALIDADO EN AISLAMIENTO. **No instalado.** Solo consultas:
vistas previas y confirmaciones siguen por `b1_operador_cli.py` con turno.

Continúa los avances de Codex 2b8b361 (prototipo de copia desde la marca),
faaa7bf (frontera: guarda sin red ni escritura, reporte no custodiado),
4fd5b9f (pertenencia de la custodia) y la evidencia de 5efb54f.

## Qué cambia

- **Motor `b1_consulta_cli.py --lectura-confirmada`.** La consulta ya no lee la
  raíz viva. `atlas_core.instantanea_b1.preparar_lectura_confirmada` arma, una
  vez por versión confirmada, una copia privada por empresa en
  `<LOCALAPPDATA>/Atlas[/empresas/<id>]/cache/instantanea_b1/<empresa>/v<N>` con
  lo que una consulta lee (archivos directos de `operacion/actual` y
  `catalogos_privados`, medido con gancho de auditoría) y el reporte vigente.
  - **Confirmado:** la autoridad es la marca que la custodia escribe en
    `cache/estado_confirmado/manifiesto.json` al confirmar en Cloud (versión y
    SHA-256 por archivo). Sin red: la guarda SOLO CONSULTA la prohíbe.
  - **Verificado:** cada byte copiado y, en cada consulta, cada byte de la copia
    se compara con esa huella.
  - **Fuentes:** sólo la raíz publicada (recibe exclusivamente contenido
    confirmado) y la instantánea anterior. **Nunca la raíz de trabajo** que PULL
    escribe con el turno (tampoco se la abre: en Windows un lector puede
    impedir un `os.replace` del escritor).
  - **Coherencia del reporte** (no custodiado): `estado_operacion.json`
    confirmado nombra la carpeta y `dataset_sha256` debe ser la huella confirmada
    del dataset; `manifest_reporte_viajes.json` debe tener `origen.sha256`
    igual y `viajes.csv` exactamente `totales.viajes` filas. Si el estado no
    trae la huella, el reporte no entra (las consultas que lo usan responden que
    no pudieron leerlo). Comprobado en solo lectura sobre G: real: v2642, 778/778.
  - **Versión a medio publicar:** si la publicada aún no tiene toda la versión
    vigente, se usa la instantánea completa anterior (`lectura.vigente=false`):
    también es un estado confirmado y coherente.
  - **Falla cerrada:** sin ningún estado verificable, marca local en raíz con
    publicación aislada ausente, marca de otra empresa, o una lectura de la
    consulta hacia una raíz viva (vigilancia por gancho de auditoría):
    `RECHAZADA ESTADO_NO_VERIFICADO`, sin datos.
  - Equipo sin custodia ni publicación aislada: lectura directa como antes
    (`lectura.origen=DIRECTA`).
  - Cada respuesta lleva `lectura` (origen, versión leída, versión confirmada,
    vigente, reutilizada, reporte, segundos de preparación).
- **Desktop** (`feat/p0-b1-consulta-pull-20261207`): `atlas:b1-atender` pasa
  `--lectura-confirmada` sólo si el Motor instalado lo admite (lo detecta en su
  CLI) y nunca en el perfil sintético. La guarda `consulta_python.py` permite
  escribir sólo dentro de `cache/instantanea_b1` de la carpeta local, sólo a
  `b1_consulta_cli.py` y sólo cuando el lanzador lo marca
  (`ATLAS_CONSULTA_INSTANTANEA`); red, procesos, entorno y toda otra escritura
  siguen denegados. Si la respuesta es `REQUIERE_OPERADOR`, el operador sigue
  con turno sobre la raíz real, como antes.

## Identidad, empresa y custodia

- La copia queda bajo la carpeta local de la empresa dueña de la raíz y en una
  posición que conserva `empresa_de_raiz`; la marca confirmada debe pertenecer a
  esa empresa (`verificar_manifiesto_empresa`, sin red).
- No se toca la custodia, el lease, PULL ni la puerta de identidad: la consulta
  corre con el mismo entorno y sesión que antes.

## Validación (datos sintéticos, sin producción)

Arnés `scripts/validacion_consulta_b1_pull/validar.py`: equipo aislado con
Motor clonado en 2ed1b32, Desktop empaquetado real por CDP
(`atlasAPI.b1Atender`), PULL real (`pull_pc_nuevo.ps1`, OCR RapidOCR real,
ráfaga de 6 envíos Mobile, ~900 guías previas) y Worker 2dbec1e local sobre
D1/R2 en memoria. Mismo Motor y escenario; cambia sólo Desktop:

| | antes (asar instalado A47EE184) | después (candidato 91A42A7E) |
|---|---|---|
| Checks | 13/14 | **15/15** |
| Reposo, mediana / máx | 0,91 / 1,08 s | 1,00 / 1,23 s |
| PULL con turno, 15 consultas, mediana / máx | 1,41 / 2,75 s | 1,48 / 3,50 s |
| Versión leída declarada | no | sí (19 → 71 durante PULL; 93 al terminar) |
| Lectura = estado confirmado en Cloud | no demostrable | 15/15, archivo por archivo contra `estado_operativo_archivos` |
| Consultas no modifican D, L, carpeta local ni Cloud | sí | sí |

**Hallazgo honesto:** en este escenario el Desktop instalado *ya respondía*
mientras PULL retenía el turno (el canal de consulta no toma turno desde antes;
ver faaa7bf). La mejora no es de latencia (+0,1 s de mediana por verificar la
copia; los máximos de 3,5 s son reconstrucciones al cambiar de versión, que
PULL confirma lote a lote), sino que cada respuesta proviene de un estado
confirmado, coherente y verificado, y lo declara. Sin esta corrección la
consulta lee la raíz publicada mientras se publica (mezcla posible de dos
versiones, reporte de otro dataset); el arnés no forzó esa carrera en «antes».

El candidato 91A42A7E es el asar instalado A47EE184 extraído (main.js,
instalacion_consulta.js y consulta_python.py iguales a 73ecef4 sin CR) con
esos tres archivos reemplazados por Desktop a9005a4; 3771 archivos, misma lista.

Pruebas:
- Motor `tests/test_instantanea_b1_lectura.py` 20/20 (copia y reutilización,
  no confirmado invisible, versión a medio publicar, reporte de otro dataset o
  truncado, alteración, empresa ajena, sin marca, sólo escribe su carpeta,
  respuesta idéntica a la directa sobre el estado confirmado, vigilancia).
  Regresión focal 65 archivos B1/identidad/aislamiento: base 4fd5b9f 1233 ok +
  1 falla preexistente (`test_b1_choferes_estado_lote::test_bandeja_se_reconcilia_una_sola_vez`);
  candidato 1253 ok + la misma.
- Desktop `test/b1_lectura_confirmada.test.js` 5/5 con la guarda Python real;
  `b1_canal_operacional.test.js` adaptado (sandbox + bandera sólo en la consulta).
  Suite completa: base 73ecef4 10 fallas preexistentes, candidato las mismas 10.

Evidencia: `C:/Atlas/pruebas/p0-b1-consulta-pull-20261207/evidencia`.

## Pendiente / límites

- Sin instalar. Desktop y Motor pueden instalarse en cualquier orden (Desktop
  detecta el soporte en el CLI del Motor). Requiere que el equipo ya tenga
  marca local (cualquier PULL o corrección la deja).
- `viajes.csv` no tiene huella propia en el Motor: se liga por la huella del
  dataset y el conteo de viajes, no byte a byte.
- Consultas `NO_INTERPRETADA` siguen al camino Consultas Atlas
  (`consultar_atlas.py` sobre el reporte cargado), fuera de este alcance.
- Vistas previas y confirmaciones no se abordan (siguen con turno).
