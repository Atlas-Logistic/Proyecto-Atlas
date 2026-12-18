# Distribución P0-20261219-AD3D28A · corrección del lanzador

Corrige el defecto de `P0-20261218-D0DEC55` en CASA: el acceso directo oficial `Atlas Viajes.lnk` no abría Desktop.

**Causa.** El acceso directo ejecuta el lanzador con `powershell -Command "& '…\iniciar_atlas.ps1'"`. Con `-Command`, la asignación `$LASTEXITCODE = -1` crea una variable local del script. El código de salida de `actualizar_atlas.py` quedaba en la variable global, y el lanzador leía siempre `-1`, por lo que bloqueaba el arranque. Con `-File`, que era lo que usaban las pruebas, el defecto no aparece.

**Solución.** El lanzador lee y escribe `$global:LASTEXITCODE`. Ninguna protección del actualizador cambia; solo se agregan protecciones:

- el arranque se bloquea si algún kit de `%LOCALAPPDATA%\Atlas\actualizacion_*.json` está sin cerrar o es ilegible;
- el kit sella el par instalado en `version_instalada.json` (`--sellar-instalacion`). Así queda armada la protección local contra retrocesos, que hasta ahora los kits no armaban.

Conserva íntegra `D0DEC55`: la unificada completa, con P-028, el caso 377119, B1 y el actualizador `e98d630`. El Desktop es el mismo, sin cambios.

## Versión

| Campo | Valor |
|---|---|
| Versión | `P0-20261219-AD3D28A` |
| Motor | `ad3d28a63b83f3722749e13804634a4fcc75c8a8`, rama `entrega/lanzador-20261219/motor` (`d0dec55` + Diario `9f552f9` + `d77b92f` lanzador + `2bcbd3c` kits/sello + `ad3d28a` certificación) |
| Desktop | Sin cambios: `16b3bf0`, ZIP `desktop-16b3bf0-d6bfafe0.zip` (`0673aed4…`, Drive `2026-12-18`), ASAR `D6BFAFE0` |
| Bundle | `motor-d0dec55-ad3d28a.bundle`, 16.028 bytes, `af0af8a5…` (requiere `d0dec55`) |
| Kit | `kit/lanzador-20261219` = `8b10c09c2fe26f208c9131a089a766cdf38dcf0d`; ZIP `kit-lanzador-20261219-8b10c09.zip` `63f4c05e…` |
| Retorno | `P0-20261218-D0DEC55`: Motor `d0dec55` + el mismo ZIP |
| Drive | `Atlas_plataforma/distribucion/desktop/2026-12-19`. El manifiesto se sube al final |

## Por qué las 50 + 50 comprobaciones del kit no lo detectaron

- El `Atlas Viajes.exe` del mundo sintético era un archivo de texto, de modo que nada podía abrirse.
- El kit no ejecutaba el lanzador y terminaba con «Desktop permanece cerrado».
- Las pruebas del Motor invocaban el lanzador con `-File` y no con `-Command`, que es lo que hace el acceso directo.

## Regla nueva de certificación

Desde esta versión, `distribucion.procedimientos` rechaza un kit sin la función `probar-accesodirecto` y un LEEME que no mencione el acceso directo. Solo quedan exentas las tres versiones anteriores (`SIN_PRUEBA_DE_ARRANQUE`).

La referencia literal `scripts\iniciar_atlas.ps1` no cuenta como auxiliar del kit: es el lanzador del Motor que la prueba debe verificar. Cualquier otro `.ps1` no declarado sigue rechazándose.

La prueba del kit es real: abre el `.lnk` oficial con `explorer.exe`, que es el mismo mecanismo que un doble clic. Después exige:

- la línea de arranque del registro con el Motor nuevo;
- un estado del actualizador que abra Desktop;
- el ASAR sin cambios.

Si la prueba falla, el kit recupera la versión anterior.

## Certificación

**Regresión completa del Motor** `ad3d28a` (arnés P-023):

- 9.505 aprobadas, 54 fallidas, 1 error y 13 omitidas.
- `comparar` frente a `linea_base_2dfb400` muestra un solo nuevo: `test_infra_actualizacion::test_terminacion_real_del_proceso[CASA-registro]`. Es un artefacto del arnés: el proceso hijo leyó un `aislamiento.json` vencido y terminó con rc 70. Ejecutada aislada, aprueba 3 de 3 veces.
- No hay cambios de categoría.

**Suites específicas:**

- lanzador como acceso directo;
- kits y sello (15);
- distribución y certificados.

Todas en verde.

**Kit.** Resultó 75/75 en CASA y 75/75 en OFICINA, en mundos sintéticos con un ejecutable de prueba real (C#) y accesos directos `.lnk` reales abiertos por `explorer.exe`. Escenarios cubiertos:

- apertura normal;
- bloqueo con un kit `EN_CURSO`, `PREPARADA`, `RECUPERACION_FALLIDA` o ilegible;
- bloqueo con el diario del actualizador ilegible;
- bloqueo con retroceso local de ASAR o de Motor;
- bloqueo con el actualizador ausente;
- bloqueo tras una recuperación fallida;
- Cloud falso sin descriptor, que da `SIN_VERSION_PUBLICADA` y abre;
- descriptor anterior, que da `NO_APLICADA` y abre el par actual sin cambios;
- fallas inyectadas, incluida una después del sello, con recuperación a `D0DEC55`.

**Validador oficial.** `validar_candidato` devuelve VALIDADA contra GitHub real. Drive se sustituyó por copias locales con huella exigida y después se verificó por descarga independiente.

## Pendiente de seguridad P-035

Abrir directamente `Atlas Viajes.exe` elude el lanzador y, con él, todas sus protecciones. Queda registrado en el Diario y **fuera del alcance de esta distribución**, a la espera de una evaluación previa.
