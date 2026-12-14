# Kit normalización de direcciones en el reintento de rutas — 14/12/2026 (sólo CASA, sólo Motor)

Este kit lleva CASA de **Motor `e05dd60`** a **Motor `9502bab`**.

El Desktop no cambia. El asar `C4E48B9B` y `consulta_python.py` `36B58BD4` se verifican antes,
durante y después de la instalación.

**OFICINA no está autorizada.** El kit sólo acepta `-Equipo CASA` y rechaza cualquier otro equipo
por escritor y `machine_guid`.

| Equipo | Base exacta = recuperación | Rama remota de recuperación |
|---|---|---|
| CASA (`pc-b7804417…`) | Motor `e05dd60` + asar `C4E48B9B` | `integracion/destinos-duplicados-20261211` = `e05dd60` |

## Composición

`origin/integracion/normalizacion-direcciones-20261214` = `9502bab`, que es un avance rápido desde
`e05dd60`.

- `calle_de_direccion_catalogo()`, en `catalogo_destinos`, es la única regla para obtener la calle
  de una dirección del catálogo.
  - Una coma dentro del nombre ya no corta la dirección: «AV, CENTRAL 8260» da «AV CENTRAL 8260».
  - Un prefijo que solo es una comuna se descarta, usando la regla oficial `comunas_en_sufijo`.
  - La usan el índice de identidad, la clave física y los 13 sitios que antes hacían
    `split(",", 1)[0]`.
- El reintento de rutas busca en el catálogo con la dirección vigente completa. Solo usa el texto
  recortado (sin SANTIAGO ni comuna) como alternativa, y ese mismo texto es el que va al
  geocodificador.
- La abstención se aplica si cualquiera de los dos textos es ambiguo.

El detalle está en `docs/P0_NORMALIZACION_DIRECCIONES_REINTENTO_20261214.md`.

**Instalar no cambia ningún dato.** La recuperación de 463990 la hace la siguiente pasada natural de
`reintento_rutas_pendientes` del PULL, que corre cada 30 minutos.

## Mecanismo

Es el del kit `bf809d1`, destinos duplicados:

- **Precondiciones en la ventana:**
  - Atlas Viajes cerrado.
  - PULL quieto y con progreso; el último ciclo terminó con `FIN 0`.
  - Ningún pendiente de custodia.
  - Custodia con 0 distintos, y el diario 9145 exacto, permanente y único abierto.
- **Respaldos:**
  - la rama `respaldo/antes-normalizacion-direcciones-*`;
  - una copia de `destinos_maestros.json` en `%LOCALAPPDATA%\Atlas\respaldo-normalizacion-direcciones-*`.
- **Compuerta del Motor nuevo:**
  - `quien-soy` → `SIN_SESION`;
  - marcas de código de la base y de esta entrega;
  - custodia con 0 distintos;
  - asar y `consulta_python` sin cambios;
  - huellas de datos idénticas.
- **Recuperación ante cualquier falla:** se vuelve a `e05dd60`, con el Desktop intacto.

## Comandos

```powershell
git -C C:\Atlas\Proyecto-Atlas fetch origin kit/normalizacion-direcciones-20261214
git -C C:\Atlas\Proyecto-Atlas worktree add C:\Atlas\pruebas\kit-normalizacion-direcciones-20261214 FETCH_HEAD
$k='C:\Atlas\pruebas\kit-normalizacion-direcciones-20261214\scripts\migracion_p0\normalizacion_direcciones_20261214'
# simular (no cambia nada; consulta la custodia Cloud sólo en lectura)
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA
# instalar
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Aplicar -Confirmo ACTUALIZAR-NORMALIZACION-DIRECCIONES
# revertir a e05dd60 (simular, aplicar) y reintentar una recuperación fallida
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Revertir -Aplicar -Confirmo RECUPERAR-NORMALIZACION-DIRECCIONES
powershell -NoProfile -ExecutionPolicy Bypass -File "$k\actualizar.ps1" -Equipo CASA -Operacion Recuperar -Aplicar -Confirmo RECUPERAR-NORMALIZACION-DIRECCIONES
```

Revertir el Motor no deshace una ruta ya recuperada por el reintento: esa ruta queda en el reporte
como una ruta calculada normal. Con `e05dd60`, la guía conserva esa ruta, porque el reintento solo
actúa sobre guías sin km.

## Validación

Ver `evidencia/`:

- `regresion_*.txt`: regresión amplia, base frente a la corrección.
- `validacion_real_*.json`: datos reales aislados con el proveedor real.
- `validar_kit.json`: el kit en un mundo sintético.
- Registros de la instalación real.
