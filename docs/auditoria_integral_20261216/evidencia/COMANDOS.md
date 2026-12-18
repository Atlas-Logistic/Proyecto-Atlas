# Comandos y fuentes usados (sólo lectura)

## Repositorios y ramas

- `git fetch --all --prune` en Motor, Desktop, Mobile y Cloud.
- Ramas no integradas: `git log --cherry-pick --right-only --no-merges 2dfb400...<rama> -- atlas_core '*.py' '*.ps1' scripts`.
- Presencia real de cada función:
  - `git merge-base --is-ancestor`;
  - comparación por asunto y `git patch-id --stable` contra `git log -p 2dfb400 --since=2026-10-01`;
  - existencia en `2dfb400` de los archivos que añade cada commit (`git diff-tree --diff-filter=A` + `git cat-file -e 2dfb400:<archivo>`);
  - muestreo de 8 líneas añadidas buscadas en el archivo de `2dfb400`.
- Ascendencia Desktop contra `95d47b7` y Mobile contra `8f10a61`.

## Pruebas

- Worktree `C:/Atlas/pruebas/auditoria-integral-20261216/motor` en `2dfb400`. `ATLAS_DATA_DIR` apunta a una carpeta vacía del scratchpad (sin él, la recolección muere con `SystemExit 77` por la puerta de identidad). Se usa el Python del venv de Estable (3.12.10, pytest 9.1.1).
- Suite completa: `python -m pytest tests -q -p no:cacheprovider -rf --junitxml=…`.
- Detalle de 7 fallos: `pytest <ids> --tb=long --basetemp=<scratchpad>`.
- Comparación en `2aa84d7`: worktree `base-2aa84d7`, mismos 6 identificadores.
- Bisección: `git bisect start 2aa84d7 7dda138` y `git bisect run` sobre `test_ambiguedad_real_de_origen_desde_mobile_genera_decision_visible`. Resultado: `d0f8bf2`.
- Sondas fuera del repositorio (scratchpad) que importan las fixtures de las pruebas y registran trazas, sin modificar código. Por ejemplo, envolver `edicion_ficha_b1._ejecutar_items` reveló `WinError 3` en `_respaldar`.
- Regresión de 85 archivos del P0: recuperada del scratchpad de esa sesión (`sel2.txt` → `seleccion_85_archivos.txt`, `sel_base.txt` → `regresion_85_base_2dfb400.txt`).

## Datos operativos (sólo lectura)

Lectura con `py -3 -I`, sólo conteos y campos no sensibles:

- `G:/Mi unidad/Atlas/operacion/actual/`: `estado_operacion.json`, `decisiones_pendientes.json`, `pendientes_tecnicos.json`, `decisiones_aplicadas.json`, `acciones_operacionales.json`, `eventos_operacionales.json` y `analisis_completo_guias.csv`;
- `reportes/vigentes/<v26>/resumen_viajes.md`;
- `operacion/mobile/**/envio.json` (estado);
- `catalogos_privados/desktop_usuarios.json`: sólo `exigir_identidad` y las fechas y acciones de su auditoría, sin usuarios ni hashes.

## Equipo OFICINA

- `%LOCALAPPDATA%\Atlas\diagnostico\ingreso_tiempos.jsonl` y `reconciliacion_tiempos.jsonl`.
- `%LOCALAPPDATA%\Atlas\logs\pull_ciclos\*.log`.
- `Get-ScheduledTask` / `Get-ScheduledTaskInfo`.
- `Get-FileHash` del `app.asar` instalado.
- `git -C Proyecto-Atlas-Estable log` y `git status`.
- `LastWriteTime` de `C:\AtlasTrabajo\Atlas` entre 10:20:30 y 10:31:30.
- `reg query HKLM\SYSTEM\CurrentControlSet\Control\FileSystem /v LongPathsEnabled`.

## Documentación

- `COORDINACION.md` (rama de coordinación).
- `origin/perf/p0-ingreso-manual-20261214:docs/P0_RENDIMIENTO_INGRESO_MANUAL_20261214.md`.
- `Atlas-Mobile-Cloud:origin/integracion/cloud-consolidada-20261207:docs/CONSOLIDACION_CLOUD_20261207.md`.
- `origin/kit/p0-ruta-20261215:scripts/migracion_p0/ruta_20261215/evidencia/CASA.md`.
- `C:/Atlas/kit-oficina-p0-integral-20261215/PUBLICACION_PENDIENTE_JAVO.md`.
- `ac70767:docs/P0_REPROCESO_EVIDENCIA_FOTOGRAFICA_20261216.md`.
