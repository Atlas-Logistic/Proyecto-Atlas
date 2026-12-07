# Consolidación final del Motor comercial (07/12/2026)

Rama `integracion/motor-comercial-20261207`. No está instalada en CASA ni en OFICINA.

## 1. Composición

| Línea | Qué aporta |
|---|---|
| `63fee6e` (Codex, `integracion/motor-operacional-20261207`) | Línea operacional sobre `bf8012c`, la identidad MBT instalada en CASA. Incluye la recuperación atómica (`6a98af`), la compresión (`d910d97` / `5446dbe`), las consultas y vistas previas B1 sin turno sobre el estado confirmado, y la medición por etapas. |
| `c04a37d` (`feat/identidad-admin-cloud-20261207`) | Sobre `bf8012c`, en este orden: `a2a6a9b`, `b0d6f7a` (alta integral), `079517d` (asistente guiado de alta empresarial), `6596a8e` (sesión administrativa verificable en Cloud) y `c04a37d` (cuentas Mobile desde la sesión administrativa). |

- **Merge `fe58bbf`.** Las dos líneas parten de `bf8012c` y ningún archivo cambia en ambas, así que el merge no tuvo conflictos. El asistente de alta (`alta_empresa.py`, `alta_empresa.cmd`, `alta_empresa.ps1`, `atlas_core/alta_empresa.py`) queda idéntico a `079517d`.
- **Commit de esta consolidación:**
  - `alta_chofer_mobile.py --solo-chofer`. El chofer entra al catálogo de su empresa con su ficha documental, bajo el escritor oficial, sin usuario ni contraseña y sin credencial local. Su cuenta Mobile la crea el administrador desde Atlas Desktop, en Cloud.
    - Antes, el único camino para dar de alta un chofer en una empresa creada con el asistente era el procedimiento heredado. Ese procedimiento deja una credencial local y publica la cuenta en D1 con `migrar_usuario_mobile_cloud.py`, es decir, una cuenta fuera de la autoridad del administrador.
  - `scripts/validacion_multiempresa/servidor_secreto.mjs`: agrega `POST /__prueba/d1`, el sustituto local de `wrangler d1 execute` que usan los mecanismos heredados, y más tablas legibles.
  - `scripts/validacion_multiempresa/validar_incorporacion_empresa.py`, el arnés de punta a punta (sección 3).

## 2. Compatibilidad con Cloud consolidado

Cloud `integracion/cloud-consolidada-20261207` = `acc364c`, que es `73145e4` más la autoridad sobre INSERT de esta consolidación.

- **Contratos del Motor contra el Worker consolidado:**
  - escritor y lease con protocolo 2;
  - custodia comprimida;
  - diario remoto y recuperación;
  - sesión administrativa (`/api/admin/sesion`);
  - cuentas Mobile (`/api/admin/empresas/:e/usuarios-mobile*`);
  - PULL (`/api/motor/envios/*`).
- **Hallazgo y corrección en Cloud:** D1 no tenía índice UNIQUE por chofer. Un UPSERT heredado con OTRO nombre de usuario creaba una cuenta paralela y activa para un chofer cuya cuenta había deshabilitado el administrador. La migración `0016`, todavía sin aplicar en ninguna parte, agrega un trigger BEFORE INSERT: cualquier cuenta nueva para el mismo chofer de la misma empresa se rechaza con `CUENTA_ADMINISTRADA_EN_CLOUD`, también si el RUT viene escrito con puntos o guion. El Worker no se ve afectado, porque nunca inserta en ese caso: responde `CHOFER_CON_CUENTA`.

## 3. Validación aislada

Todo con datos sintéticos, Worker real en proceso, D1/R2 en memoria y TLS local. Sin G:, sin Cloudflare y sin MBT real.

| Arnés | Resultado |
|---|---|
| `validar_incorporacion_empresa.py`: segunda empresa ficticia de punta a punta | 35/35 |
| `validar_alta_guiada.py`: asistente guiado | 24/24 |
| `validar_identidad_cloud.py`: identidad administrativa y Motor anterior `079517d` | 57/57 |
| `validar_cuentas_mobile_desktop.py`: Desktop empaquetado, candidato `C2B98523`, sin cambios en Desktop | 40/40 |
| `validacion_diario_remoto/validar.py`: diario remoto y recuperación atómica | 23/23 |
| `validacion_diario_remoto/medir_compresion.py` | dataset de 5,9 MB transferido como 1,36 MB, mismo sha256 |
| pytest focal: 34 archivos (cambiados por cualquiera de las dos líneas, más identidad, alta, aislamiento, escritor, custodia, B1, recuperación, compresión) | 561/561 |
| `tests/test_alta_chofer_mobile.py`, con los casos `--solo-chofer` | 48/48 |

Recorrido de `validar_incorporacion_empresa.py`:

1. El propietario crea «Transportes Sur Ficticia» con el asistente guiado: registro, credencial Motor, registro en Cloud, custodia y administrador inicial. MBT ficticia queda idéntica byte a byte.
2. El administrador entra a su empresa por el camino de Desktop. También inicia sesión administrativa en Cloud sin habilitarla aparte, porque es una cuenta nueva con verificador. No obtiene sesión en MBT.
3. El chofer entra al catálogo con `--solo-chofer`. El espejo `usuarios_mobile.json` no se escribe.
4. El administrador crea la cuenta Mobile con `mobile-crear`, el mismo camino que la ficha del chofer en Desktop. Queda con `gestion_admin = 1` y la acción queda auditada en D1.
5. El chofer inicia sesión en Mobile y envía una guía. El chofer heredado de MBT envía otra con el mismo `envio_id`.
6. La autorización PULL de la empresa se concede aparte, como decisión humana: el asistente la deja OMITIDA. Se concede repitiendo el alta con el plan guardado y `--autorizar-pull-horas`, sin instalar ninguna tarea programada.
7. El PULL de la empresa recibe su guía en su raíz y no la de MBT. La de MBT sigue pendiente para MBT.
8. El administrador deshabilita la cuenta. Los siguientes mecanismos heredados son rechazados sin cambiar `activo`, `gestion_version` ni el corte de tokens:
   - `migrar_usuario_mobile_cloud.py` con UPSERT de la contraseña del espejo local;
   - `migrar_usuario_mobile_cloud.py --reactivar`;
   - el UPSERT de una cuenta paralela para el mismo chofer;
   - `usuarios_atlas.py reactivar-chofer`, con y sin el espejo local poblado (D1_NO_APLICADO / CUENTA_ADMINISTRADA);
   - el DELETE directo.

   Ninguna contraseña heredada entra.
9. El administrador vuelve a habilitar la cuenta: entra la contraseña de la cuenta y la heredada no. La auditoría registra CREAR, DESHABILITAR y HABILITAR.
10. La cuenta heredada de MBT sigue igual: `gestion_admin = 0` y sigue entrando. MBT ficticia queda idéntica byte a byte y su exigencia de identidad sigue desactivada. Ninguna marca de una empresa aparece en la otra. No hay contraseñas en disco. Las huellas de los registros reales (G:) y del asar instalado son las mismas antes y después.

## 4. Qué NO se hizo

- No se instaló nada en CASA ni en OFICINA.
- No se desplegó el Worker ni se aplicaron migraciones productivas.
- No se activó la identidad de MBT.
- No se elevó el protocolo mínimo.
- No se intervino el diario 9145.
- No se tocaron datos ni cuentas reales.
- Desktop no se modificó.

Para instalar, el orden es: Cloud consolidado (migraciones 0013-0016 y secreto `CLOUD_ADMIN_AUTH_SECRET`), después este Motor, y después el Desktop con la ficha de cuentas Mobile (`80d46e2`).
