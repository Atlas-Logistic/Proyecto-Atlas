# Distribución unificada · CASA y OFICINA · 18 de diciembre de 2026

**No instalar sin la autorización expresa de Javier para cada equipo.** Validado en mundos sintéticos: 50/50 comprobaciones en CASA y 50/50 en OFICINA.

Es **un solo salto** para ambos equipos. Reúne:

- F1 y el canal P0;
- el actualizador protegido de Codex (`e98d630`);
- P-026 fase 2 y P-028: Revisión accionable, transportes con y sin ceros, e integridad de chofer y fecha;
- el caso 377119: unir guías a un viaje con evento activo.

No hay instalaciones intermedias. No sustituye a ningún paquete anterior: `P028-20261217-9522512F` queda **retirado sin instalar**.

## Qué instala

| Componente | Base actual = retorno | Destino |
|---|---|---|
| Motor | `integracion/p0-ruta-20261215` · `2dfb400c1322c0965b1ea2960d266814051e0843` | `entrega/unificada-20261218/motor` · `d0dec552940de56372c19286faa3b925ea2f1075` |
| Desktop | `95d47b748b43c536e1294a7344f815f501dee263` | `entrega/unificada-20261218/desktop` · `16b3bf074fe8baa6570927ed272e5ee13f513fcd` |
| `resources/app.asar` | `a9a0342e340fdd5873f30b619022017412d7fdf77bbe1a92d132ef28c3695922` | `d6bfafe0e210e29414735c2b271a3221215d880913160c56918856847c7eac45` |
| `consulta_python.py` | `36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75` | sin cambios |
| ZIP | `desktop-95d47b7-a9a0342e.zip` · `e9cb52a7f44795d09b6b310b301f22700c21026e9cf7014141d81ebd2fedb042` | `desktop-16b3bf0-d6bfafe0.zip` · `0673aed40a280f97fbbd25f9571ae89d71f3f7c0fc6d14d42281bb3220b22f02` |

- **Una base para los dos equipos.** CASA y OFICINA (JAVO) están en la misma pareja. `-Equipo` elige el control de identidad: CASA por GUID y escritor `pc-b7804417…`; OFICINA solo en `JAVO`, con escritor `pc-13570755…`.
- **El Motor avanza sin dependencias Python nuevas.** 2dfb400 es ancestro de d0dec55.
- **Desktop no cambia ningún archivo de instalación.** Solo cambian 7 archivos de `src/`. `main.js`, `package.json` y `config.json` no se tocan. Electron sigue en 31.7.7.

## El actualizador protegido y el lanzador

El acceso directo «Atlas Viajes» ejecuta `scripts\iniciar_atlas.ps1` del Motor instalado. Desde esta versión:

- **Bloquea la apertura si el actualizador falla.** Pasa, por ejemplo, con una recuperación pendiente, un diario ilegible o una instalación divergente de su sello.
- **Un descriptor Cloud anterior al instalado** da `NO_APLICADA` y conserva el par. Ya no retrocede Motor y Desktop.
- **Sin descriptor publicado** da `SIN_VERSION_PUBLICADA`, y sin token `SIN_VERIFICAR`. En ambos casos arranca con lo instalado.

**Antes de instalar, verificar en el registro de inicio** (`%LOCALAPPDATA%\Atlas\logs\actualizacion_inicio.log`) que el último arranque dio `SIN_VERSION_PUBLICADA`. Este paquete **no publica descriptor Cloud**: no está autorizado. Si apareciera un descriptor, detenerse y conciliar antes de instalar.

**Otras vías de apertura.** El lanzador protege solo el acceso directo oficial. El PULL, las tareas y la apertura directa de `Atlas Viajes.exe` no pasan por esa barrera. El kit pausa y restituye las tareas del PULL. No abrir Desktop por otra vía durante la ventana.

## Dónde está cada cosa (nada exclusivo de un equipo)

- **Kit.** GitHub `Atlas-Logistic/Proyecto-Atlas`, rama `kit/unificada-20261218` (ver el commit en el manifiesto). Dependencias del mismo commit:
  - `scripts/migracion_p0/oficina_acumulada/comun_oficina.ps1`;
  - `scripts/migracion_p0/oficina_acumulada/manifiesto.json`;
  - `scripts/migracion_p0/unificada_20261218/respaldar.ps1`.
- **Paquetes.** Drive `Mi unidad/Atlas_plataforma/distribucion/desktop/2026-12-18/` contiene el ZIP de destino, el bundle, el kit, `manifiesto.json` y `SHA256SUMS.txt`. El ZIP de retorno sigue en `2026-12-15/`, sin cambios.
- **Motor.** `git fetch` desde GitHub, rama `entrega/unificada-20261218/motor`. Respaldo: `motor-2dfb400-d0dec55.bundle`, que requiere 2dfb400.
- **Respaldo de reportes** (`-RaizRespaldoReportes`). Una carpeta local fuera de las raíces de Atlas. En CASA, `D:\Atlas-archivo\CASA`. En OFICINA, una carpeta local propia creada antes.

## Antes de la ventana

1. Recuperar el kit en una copia separada y comprobar que el commit coincide con el del manifiesto:

   ```powershell
   git clone --branch kit/unificada-20261218 https://github.com/Atlas-Logistic/Proyecto-Atlas.git C:\Atlas\kit-unificada-20261218
   ```

2. Bajar de Drive los dos ZIP y cotejar los SHA-256 con `SHA256SUMS.txt` y con esta tabla:
   - `desktop-16b3bf0-d6bfafe0.zip`, carpeta `2026-12-18`;
   - `desktop-95d47b7-a9a0342e.zip`, carpeta `2026-12-15`.
3. Comprobar la base del equipo: Motor en 2dfb400 y `app.asar` en A9A0342E. **Si no coincide, no seguir.**
4. En CASA, el árbol del Motor debe estar limpio. Preservar fuera del árbol las líneas sin commit de `COORDINACION.md` y los `*.log` sin seguimiento, sin reset ni limpieza automática.

## Instalación (solo con autorización)

**Orden:** CASA primero; OFICINA después, en una ventana coordinada y sin dos escritores. Si CASA falla, no seguir con OFICINA.

Desde `scripts\migracion_p0\unificada_20261218`, con Desktop cerrado normalmente, sin operaciones en curso y tras un ciclo PULL con FIN 0:

```powershell
$p = @{
  Equipo = 'CASA'   # u 'OFICINA' en JAVO
  Paquete = '<carpeta>\desktop-16b3bf0-d6bfafe0.zip'
  PaqueteRecuperacion = '<carpeta>\desktop-95d47b7-a9a0342e.zip'
  RaizRespaldoReportes = 'D:\Atlas-archivo\CASA'
}
.\actualizar.ps1 @p                                             # simulación: no cambia nada
.\actualizar.ps1 @p -Aplicar -Confirmo ACTUALIZAR-UNIFICADA     # instalación
```

**El kit hace, en orden:**

1. Comprueba la base exacta, las huellas de los dos ZIP y las ramas remotas.
2. Exige el último PULL con FIN 0, ningún `pendiente.json` y custodia con 0 distintos. **El único diario abierto debe ser el 9145, exacto y permanente;** si no, se detiene sin cambiar nada.
3. Pausa las tareas del PULL y hace un respaldo verificado de los datos y los reportes.
4. Instala el Motor y pasa la compuerta del Motor nuevo:
   - `quien-soy` devuelve SIN_SESION;
   - están las marcas de F1, del actualizador, de P-026, P-028 y 377119;
   - custodia con 0 distintos.
5. Solo entonces instala Desktop. Restituye las tareas y deja Desktop cerrado.

**Si algo falla,** vuelve solo a 2dfb400 + A9A0342E. Si la recuperación también fallara, queda `RECUPERACION_FALLIDA` con el PULL pausado y Desktop cerrado.

## Revertir

```powershell
.\actualizar.ps1 -Equipo CASA -Operacion Revertir                                         # simulación
.\actualizar.ps1 -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-UNIFICADA
```

- **Recuperación interrumpida:** la misma orden con `-Operacion Recuperar`.
- **Qué conservar:**
  - `%LOCALAPPDATA%\Atlas\actualizacion_unificada_20261218.json`;
  - las carpetas `respaldo-unificada-*` y `respaldo-datos-unificada-*`;
  - la rama local `respaldo/antes-unificada-*`.
- **La reversión devuelve el código, no los datos.** No restaurar el dataset sobre cambios legítimos posteriores. Tras correcciones reales con la versión nueva (eventos con vínculo ampliado, transportes canónicos), comprobar que el Motor 2dfb400 los lee antes de revertir. Si no, detenerse y escalar.
- **Retorno del actualizador.** 2dfb400 no tiene el módulo de control: es un destino solo de este kit, nunca automático.

## Después de instalar (por equipo, por separado)

1. Abrir Desktop **desde el acceso directo**. El registro de inicio debe decir `SIN_VERSION_PUBLICADA` y Desktop debe abrir.
2. Cerrar y volver a abrir (segundo arranque).
3. Revisión: ver una tarjeta de ruta con bloqueo, mapa y «Ver guía original», **sin confirmar nada**.
4. Confirmar un PULL con FIN 0 y custodia con 0 distintos.
5. Registrar equipo, hora, huellas instaladas y resultado.

## Validación aislada del kit

```powershell
.\validar.ps1 -Equipo CASA -Base C:\Atlas\pruebas\<carpeta nueva> -Repo <clon Motor con d0dec55> `
  -Paquete <zip destino> -PaqueteRecuperacion <zip retorno> -Python C:\Atlas\Proyecto-Atlas\.venv\Scripts\python.exe
```

**Resultado del 18/12:** 50/50 en CASA y 50/50 en OFICINA. Cubre:

- simulación sin cambios;
- paquetes ausentes o equivocados;
- custodia pendiente y confirmación incorrecta;
- respaldo solapado;
- PULL con avance y PULL sin avance;
- compuerta del Motor antes de Desktop;
- reversión;
- cuatro fallas inyectadas con su recuperación;
- instalación real intacta.

**Límite:** la identidad real del equipo (GUID, escritor, `JAVO`) no se puede probar en un mundo sintético.
