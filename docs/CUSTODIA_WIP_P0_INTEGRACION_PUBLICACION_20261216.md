# Custodia del WIP de Codex: integración P0 de publicación (16/12/2026)

> **NO VALIDADO · NO INSTALABLE · NO PUBLICAR · NO FUSIONAR.**
> Respaldo de trabajo inconcluso. Codex se quedó sin cupo a mitad de la integración. Claude Code solo lo custodió: no continuó, no corrigió y no probó la integración.

## Origen (OFICINA)

| Campo | Valor |
|---|---|
| Worktree | `C:/Atlas/pruebas/p0-integracion-publicacion-20261216/motor` |
| Rama local | `integracion/p0-compuerta-publicacion-20261216` (nunca se publicó en origin) |
| HEAD | `8ce47233e484a7d00515324e9d9ba5bf60273b46`: «Reservar integración de publicación P0 sobre 2dfb400» |
| Base | `2dfb400c1322c0965b1ea2960d266814051e0843` |
| Reserva Codex | Línea en `COORDINACION.md` del commit 8ce4723: integrar la compuerta de distribución desde `101a029` sobre `2dfb400` sin activar la publicación. **Sigue activa y no se modificó.** |

Estado sin confirmar al momento del respaldo:

- **Preparado (índice):** `actualizar_atlas.py`, `atlas_core/actualizacion_atlas.py`, `scripts/migracion_p0/PLAN_MIGRACION_P0.md` y `tests/test_actualizacion_atlas.py` (modificados). Además, estos archivos nuevos: `atlas_core/distribucion.py`, `tests/test_distribucion.py`, `docs/DISTRIBUCION.md` y `docs/p0-20261216/{.gitattributes,README.md,manifiesto.json}`. Los cuatro documentos son idénticos byte a byte a los de `101a029`.
- **Sin preparar (árbol):** cambios adicionales en `actualizar_atlas.py`, `atlas_core/actualizacion_atlas.py`, `atlas_core/distribucion.py`, `tests/test_actualizacion_atlas.py` y `tests/test_distribucion.py`. Incluyen `--validar-distribucion`, la tabla `CERTIFICADOS` y la verificación de objetos Cloud antes de confirmar.
- **No hay archivos sin seguimiento** fuera de lo ignorado (`__pycache__` y `.pytest_cache`), que no se respaldaron.

## Referencia remota

Rama: `wip/p0-integracion-publicacion-20261216-NO-VALIDADO-NO-INSTALABLE`, en `Atlas-Logistic/Proyecto-Atlas`.

| Commit | Contenido | Árbol |
|---|---|---|
| `8ce47233e484a7d00515324e9d9ba5bf60273b46` | Reserva de Codex (HEAD local) | — |
| `256cbe478b137c7a629ea33e53e74f07057b6793` | = índice exacto | `20faf4de0e2d9d57a8a2f513e2b1256c20ced329` |
| `af81619d3c49e58af5e0744ba30d5ff06f06e61c` | = árbol de trabajo exacto (punta) | `7bfe69f269e3d57c91746ff782dcfdfb33a40e9f` |

Huellas de control (SHA-256):

- `git diff --cached --binary` = `cdfc2cf08da45f780cd0712cbfead835ef0ff56043ab27a0336063dda5d5bc6f`
- `git diff --binary` = `aac83528118a56215cc8fd24032410a976b610d8ab2ed2cdd9793988fd2b15f3`

Revisión de contenido: no contiene credenciales. Solo nombra las variables `ATLAS_CLOUD_MOTOR_TOKEN` y `ATLAS_DRIVE_TOKEN`, sin valores. Tampoco contiene datos operativos: los ID de Drive y las huellas del manifiesto ya estaban publicados en `101a029`.

## Recuperación desde CASA (sin OFICINA)

```powershell
git clone https://github.com/Atlas-Logistic/Proyecto-Atlas.git C:\Atlas\pruebas\p0-integracion-publicacion-20261216\motor
cd C:\Atlas\pruebas\p0-integracion-publicacion-20261216\motor
git fetch origin wip/p0-integracion-publicacion-20261216-NO-VALIDADO-NO-INSTALABLE
git switch -c integracion/p0-compuerta-publicacion-20261216 af81619d3c49e58af5e0744ba30d5ff06f06e61c
git reset --soft 8ce47233e484a7d00515324e9d9ba5bf60273b46   # HEAD = reserva; índice y árbol = WIP completo
git read-tree 256cbe478b137c7a629ea33e53e74f07057b6793       # índice = estado preparado; el árbol conserva lo no preparado
```

En un repositorio existente, se puede crear un worktree en lugar de clonar: `git worktree add <ruta> af81619…`, y luego seguir con los mismos `switch`, `reset` y `read-tree`.

Verificación: `git rev-parse HEAD` debe dar `8ce4723…`. `git status` debe mostrar las mismas 10 entradas (`MM`, `AM`, `A ` y `M `). Las dos huellas de diff deben coincidir con las de arriba: `git diff --cached --binary | sha256sum` y `git diff --binary | sha256sum`.

Comprobado el 16/12/2026 en dos clones nuevos desde GitHub (`--no-local --filter=blob:none`, sin objetos de OFICINA). HEAD, las 10 entradas, ambas huellas y los 10 archivos coinciden byte a byte con el worktree de OFICINA.

## Lo que no se hizo

No se tocó el worktree ni el índice de OFICINA: el respaldo se generó con un índice temporal y la huella del índice quedó igual. Tampoco se cambió la rama local ni la reserva de Codex, ni ninguna instalación, PULL, Cloud o Drive. No hubo publicación ni PR. Cuando Codex termine o descarte la integración, puede borrar la rama WIP.
