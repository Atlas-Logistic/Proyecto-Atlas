# Plan de mantenimiento de almacenamiento — CASA — 2026-12-11T11:47:38

SIMULACIÓN. Huella `e9ce94d849ad`. No se eliminó ni trasladó nada.

Disco de archivo: conectado en D:\ (HDDRespaldo, serie 2C9D5761).

**Recuperable:** 81,99 GB (sin disco de archivo: 72,23 GB).

| Acción | Elementos | Tamaño |
|---|---:|---:|
| ELIMINAR | 3880 | 67,49 GB |
| RETIRAR_WORKTREE | 271 | 4,73 GB |
| ARCHIVAR_Y_RETIRAR | 794 | 9,77 GB |
| CONSERVAR | 3075 | 23,30 GB |
| INFORMATIVO | 2 | 52,48 GB |

## Por clase

| Clase | Acción | Elementos | Tamaño |
|---|---|---:|---:|
| ARCHIVO_INSTANTANEAS | INFORMATIVO | 1 | 51,35 GB |
| COPIA_PRIVADA_PRUEBA | ELIMINAR | 379 | 44,23 GB |
| TEMPORAL | ELIMINAR | 3475 | 17,86 GB |
| ENTORNO_PRUEBA | CONSERVAR | 148 | 14,34 GB |
| EVIDENCIA_PRUEBA | ARCHIVAR_Y_RETIRAR | 526 | 4,89 GB |
| WORKTREE | RETIRAR_WORKTREE | 271 | 4,73 GB |
| EVIDENCIA_PRUEBA | CONSERVAR | 253 | 2,99 GB |
| CACHE | ELIMINAR | 1 | 2,88 GB |
| TEMPORAL | CONSERVAR | 2157 | 2,10 GB |
| PAQUETE_DUPLICADO | ELIMINAR | 13 | 2,06 GB |
| RESPALDO_INSTALACION | ARCHIVAR_Y_RETIRAR | 52 | 2,01 GB |
| PAQUETE_UNICO | ARCHIVAR_Y_RETIRAR | 7 | 1,56 GB |
| RESPALDO_OPERACIONAL | CONSERVAR | 355 | 1,36 GB |
| DRIVE_REPORTES | INFORMATIVO | 1 | 1,12 GB |
| ARCHIVOS_SUELTOS | ARCHIVAR_Y_RETIRAR | 200 | 1,11 GB |
| CACHE | CONSERVAR | 1 | 0,80 GB |
| ARCHIVOS_SUELTOS | CONSERVAR | 122 | 0,56 GB |
| WORKTREE | CONSERVAR | 31 | 0,38 GB |
| CLON_GIT | CONSERVAR | 2 | 0,33 GB |
| RESPALDO_KIT | CONSERVAR | 3 | 0,33 GB |
| RESPALDO_KIT | ELIMINAR | 3 | 0,33 GB |
| RESPALDO_INSTALACION | CONSERVAR | 3 | 0,11 GB |
| RESPALDO_KIT | ARCHIVAR_Y_RETIRAR | 3 | 0,11 GB |
| CLON_GIT | ELIMINAR | 8 | 0,09 GB |
| WORKTREE | ARCHIVAR_Y_RETIRAR | 6 | 0,08 GB |
| RESPALDO_INSTALACION | ELIMINAR | 1 | 0,04 GB |

## Protecciones fijas

- `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar`: instalación Desktop vigente
- `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.unpacked`: instalación Desktop vigente
- `C:\Users\corte\AppData\Local\Atlas\respaldo-consolidada-material-suspension-20261211-104528\original-2a74d1fb.asar`: recuperación del kit actualizacion_consolidada_material_suspension_20261211.json (INSTALADA)
- `C:\Users\corte\AppData\Local\Atlas\respaldo-consolidada-material-suspension-20261211-104528\original-consulta_python-36b58bd4.py`: recuperación del kit actualizacion_consolidada_material_suspension_20261211.json (INSTALADA)
- `C:\Users\corte\AppData\Local\Atlas\respaldo-consolidada-material-suspension-20261211-104528\recuperacion-bc804ce\resources\app.asar`: recuperación del kit actualizacion_consolidada_material_suspension_20261211.json (INSTALADA)
- `C:\Users\corte\AppData\Local\Atlas\respaldo-consolidada-material-suspension-20261211-104528\recuperacion-bc804ce\resources\app.asar.unpacked\src\consulta_python.py`: recuperación del kit actualizacion_consolidada_material_suspension_20261211.json (INSTALADA)
- `C:\AtlasTrabajo\Atlas`: raíz de trabajo operacional (salvo respaldos de acciones archivados)
- `G:\Mi unidad\Atlas`: raíz publicada (Drive): sólo la modifica el Motor bajo turno
- `C:\Users\corte\AppData\Local\Atlas\cache`: custodia local y diarios pendientes (incluido 9145)
- `C:\Users\corte\AppData\Local\Atlas\acceso`: credenciales y cuentas recordadas
- `C:\Users\corte\AppData\Local\Atlas\runtime`: runtimes OCR (PaddleOCR es el proveedor por defecto)
- `C:\Atlas\Proyecto-Atlas`: Motor instalado

## ELIMINAR (3880)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 7,05 GB | TEMPORAL | `C:\Atlas\pruebas\integracion-p0-20261111\pt` | temporal de pruebas [LIBERADA] |
| 6,87 GB | TEMPORAL | `C:\tma\pytest-of-corte` | temporal inactivo 16 días |
| 2,96 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\casa-consolidada-20261203\mbt` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 2,88 GB | CACHE | `C:\Users\corte\AppData\Local\pip\cache` | caché regenerable sobre el umbral |
| 2,46 GB | TEMPORAL | `C:\Atlas\pruebas\reutilizar-destino-equivalente-20261118\pt_motor` | temporal de pruebas [LIBERADA] |
| 1,80 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\recalculo-rutas-planta-20261117\sim` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 1,64 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\rde\rec_control` | copia de datos privados en pruebas, inactiva 23 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 1,64 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\rde\rec_rama` | copia de datos privados en pruebas, inactiva 23 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 1,62 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\rde\foto` | copia de datos privados en pruebas, inactiva 23 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 1,43 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\recuperacion-acelerada-20261117\copia` | copia de datos privados en pruebas, inactiva 24 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 1,16 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\comunas-direcciones-20261130\sim_ciclo` | copia de datos privados en pruebas, inactiva 11 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 1,15 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-redundancia-correcciones-20261203\evidencia` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 1,14 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\recuperacion-incremental-20261116\copia` | copia de datos privados en pruebas, inactiva 25 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 1,08 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\rutas-aza-colina-20261117\sim` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,81 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-cierre-publicacion-20261202\evidencia` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,80 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-7-1-ingreso-20261202\mbt-confirmado-base-1` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,80 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-7-1-ingreso-20261202\mbt-confirmado-base-3` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,80 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-7-1-ingreso-20261202\mbt-ligero-1` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,80 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-7-1-ingreso-20261202\mbt-confirmado-base-2` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,78 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-informe-20261203\evidencia` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,78 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-7-1-ingreso-20261202\mbt-confirmado-candidato-3` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,78 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-7-1-ingreso-20261202\mbt-confirmado-candidato-2` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,78 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-7-1-ingreso-20261202\mbt-confirmado-candidato-1` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,76 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-7-1-ingreso-20261202\mbt-base-1` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,76 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-coexistencia-20261202\evidencia-fix` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,74 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-coexistencia-20261202\evidencia-base` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,74 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\patentes-asignacion-claude-20261117\sim` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,74 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\coherencia-comuna-casa-20261117\sim` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,60 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-destinos-vista-clara-20261118\foto` | copia de datos privados en pruebas, inactiva 23 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,58 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-rut-confirmado-20261204\electron` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,57 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-7-1-ingreso-20261202\ensayo-base-2` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,57 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-7-1-ingreso-20261202\ensayo-base` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,57 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-7-1-ingreso-20261202\ensayo-base-3` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,45 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reensayo-c1-c2-c3-20261027\copia` | copia de datos privados en pruebas, inactiva 45 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,45 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\patentes-asignacion-claude-20261117\foto` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,39 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reparacion-12-documentos-20261023\lab` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,39 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-integral-20261127\evidencia-lanzador\mundo\pc-y` | copia de datos privados en pruebas, inactiva 14 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,39 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-integral-20261127\evidencia\mundo\pc-y` | copia de datos privados en pruebas, inactiva 14 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,38 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reparacion-12-documentos-20261023\lab2` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,38 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\convergencia-origen-20261027\copia` | copia de datos privados en pruebas, inactiva 45 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,37 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-destino-final-20261028\copia-rama` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,37 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\comunas-direcciones-20261130\datos` | copia de datos privados en pruebas, inactiva 11 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,37 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-destino-final-20261028\copia-base` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,36 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\coherencia-comuna-casa-20261117\foto` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,36 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\coherencia-comuna-casa-20261117\sim_analisis` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,35 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-destino-final-20261028\copia` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,35 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\recalculo-rutas-planta-20261117\foto` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,35 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\rutas-aza-colina-20261117\foto` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,31 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\integracion-b1-fecha-20261120\sim` | copia de datos privados en pruebas, inactiva 21 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,29 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\p0-integral-20261127\desktop-base` | paquete cuyo app.asar existe en app.asar.antes-p0-20261127-133053 [LIBERADA] |
| 0,29 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\p0-coexistencia-20261202\desktop-base` | paquete cuyo app.asar existe en app.asar.antes-casa-consolidada-20261203 [LIBERADA] |
| 0,29 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\casa-consolidada-20261203\desktop-instalado` | paquete cuyo app.asar existe en app.asar.antes-casa-consolidada-20261203 [LIBERADA] |
| 0,29 GB | TEMPORAL | `C:\T\b1c` | temporal inactivo 4 días |
| 0,29 GB | TEMPORAL | `C:\T\b1v` | temporal inactivo 4 días |
| 0,29 GB | TEMPORAL | `C:\T\b1f` | temporal inactivo 4 días |
| 0,29 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\p1-ficha-materiales-20261204\paquete` | paquete cuyo app.asar existe en app.asar.antes-mbt-identidad-20261204 [LIBERADA] |
| 0,29 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\casa-consolidada-20261203\paquete` | paquete cuyo app.asar existe en app.asar.antes-p1-ficha-materiales-20261204 [LIBERADA] |
| 0,26 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\cierre-documental-20261125\perfil` | copia de datos privados en pruebas, inactiva 16 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,26 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ocr-documental-20261125\sintetico` | copia de datos privados en pruebas, inactiva 16 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,26 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\expediente-duplicados-20261124\sintetico` | copia de datos privados en pruebas, inactiva 17 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,26 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\recuperacion-pull-casa-20261105\datos-confirmados` | copia de datos privados en pruebas, inactiva 36 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,25 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-rut-confirmado-20261204\mediciones` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,20 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p1-ficha-materiales-20261204\electron` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,20 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\copia-pers` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,19 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\det-rama` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,19 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\copia` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,18 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\integracion-p0-20261110\ensayo-datos` | copia de datos privados en pruebas, inactiva 31 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,15 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-atomicidad-lote-b1-20261202\traza` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,14 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\integracion-tres-correcciones-20261120\sim` | copia de datos privados en pruebas, inactiva 21 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,13 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\destino-numeracion-pegada-20261116\copia` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,12 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\resolucion-5-tarjetas-20261023\lab` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,11 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\vencimientos-vehiculos-20261102-evidencia\paquete` | paquete cuyo app.asar existe en app.asar.antes-integracion-fichas-20261102, app.asar.antes-vencimientos-vehiculos-20261102 [LIBERADA] |
| 0,11 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\vencimientos-automaticos-20261102-evidencia\paquete` | paquete cuyo app.asar existe en app.asar.antes-mbt-orden-exportacion-20261103, app.asar.antes-vencimientos-automaticos-20261102 [LIBERADA] |
| 0,11 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\resolucion-5-tarjetas-20261023\lab2` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,11 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-asignacion-rigido-20261209-160207` | respaldo de kit superado; su asar existe en desktop-ea51d8e-271c40f9.zip, desktop-f197df9-2a22180b.zip |
| 0,11 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-alta-vehiculo-20261209-145449` | respaldo de kit superado; su asar existe en desktop-6e662ae-c13b9d68.zip, desktop-ea51d8e-271c40f9.zip |
| 0,11 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-alta-chofer-20261209-125615` | respaldo de kit superado; su asar existe en desktop-6e662ae-c13b9d68.zip, desktop-a2e7daf-b10bec00.zip |
| 0,11 GB | TEMPORAL | `C:\Atlas\pruebas\reutilizar-destino-equivalente-20261118\pt_base` | temporal de pruebas [LIBERADA] |
| 0,10 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-redundancia-correcciones-20261203\fixtures` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,10 GB | TEMPORAL | `C:\Atlas\pruebas\integracion-p0-20261110\pytest-motor` | temporal de pruebas [LIBERADA] |
| 0,10 GB | TEMPORAL | `C:\tma\pip-unpack-uh41rygc` | temporal inactivo 16 días |
| 0,09 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-integral-20261127\evidencia-migracion2\mundo\casa` | copia de datos privados en pruebas, inactiva 14 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,09 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-integral-20261127\evidencia-migracion3\mundo\casa` | copia de datos privados en pruebas, inactiva 14 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,09 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-integral-20261127\evidencia-migracion\mundo\casa` | copia de datos privados en pruebas, inactiva 14 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,09 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\tracto-rampla-20261023\lab` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,09 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliar-484907-20261117\sim2` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,09 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\integracion-p0-20261111\ensayo` | copia de datos privados en pruebas, inactiva 30 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,09 GB | TEMPORAL | `C:\Atlas\pruebas\integracion-p0-20261110\pytest-base` | temporal de pruebas [LIBERADA] |
| 0,09 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliar-484907-20261117\sim` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,08 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\comunas-direcciones-20261130\sim_agr2` | copia de datos privados en pruebas, inactiva 11 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,08 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\comunas-direcciones-20261130\sim_agr` | copia de datos privados en pruebas, inactiva 11 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,08 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\anverso-licencia-20261102-evidencia\paquete` | paquete cuyo app.asar existe en app.asar.antes-anverso-licencia-20261102, app.asar.antes-vencimientos-vehiculos-20261102 [LIBERADA] |
| 0,08 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\b1-faltantes-agrupados-20261102-evidencia\paquete` | paquete cuyo app.asar existe en app.asar.antes-anverso-licencia-20261102, app.asar.antes-b1-faltantes-agrupados-20261102 [LIBERADA] |
| 0,08 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\b1-campo-ancho-20261102-evidencia\paquete` | paquete cuyo app.asar existe en app.asar.antes-b1-campo-ancho-20261102, app.asar.antes-b1-faltantes-agrupados-20261102 [LIBERADA] |
| 0,08 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-destino-b1-20261202\electron` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,08 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\cierre-fechas-20261125\paquete` | paquete cuyo app.asar existe en app.asar.antes-observaciones-mobile-20261125 [LIBERADA] |
| 0,07 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-destino-b1-20261202\t1` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,07 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-destino-b1-20261202\antes` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,07 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\la\A1794499433879` | copia de datos privados en pruebas, inactiva 29 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,07 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\la\A1794503588780` | copia de datos privados en pruebas, inactiva 29 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,07 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\la\A1794499497481` | copia de datos privados en pruebas, inactiva 29 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,07 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\lr\L1794493961927` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,07 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\lr\L1794494042579` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,07 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\lr\L1794494010859` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,06 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\fv\F1794345373987` | copia de datos privados en pruebas, inactiva 31 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,06 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\fv\F1794345402437` | copia de datos privados en pruebas, inactiva 31 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,06 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\fv\F1794345344554` | copia de datos privados en pruebas, inactiva 31 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,06 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\fv\F1794345632677` | copia de datos privados en pruebas, inactiva 31 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,06 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\destinos-confirmados-20261026\ensayo` | copia de datos privados en pruebas, inactiva 46 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,06 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\fv\F1794345019686` | copia de datos privados en pruebas, inactiva 31 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,06 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-material-20261029\copia` | copia de datos privados en pruebas, inactiva 43 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,06 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\integracion-p0-20261110\validacion-electron` | copia de datos privados en pruebas, inactiva 31 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,06 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\edicion-ficha-b1-20261127\datos` | copia de datos privados en pruebas, inactiva 14 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\rde\control` | copia de datos privados en pruebas, inactiva 23 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\rde\rama` | copia de datos privados en pruebas, inactiva 23 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ficha-consulta-b1-20261127\datos` | copia de datos privados en pruebas, inactiva 14 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\recuperar-nahuelnir-20261105\ensayo` | copia de datos privados en pruebas, inactiva 36 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\patentes-asignacion-claude-20261117\despues` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\coherencia-comuna-casa-20261117\despues` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\coherencia-comuna-casa-20261117\respaldo-antes` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\patentes-asignacion-claude-20261117\respaldo-antes` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-rut-confirmado-20261204\fixtures` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-485469-horas-20261204\sim` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\aceptacion-desktop-20261113\ev` | copia de datos privados en pruebas, inactiva 25 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-destino-b1-20261202\actual` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,05 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-cierre-publicacion-20261202\copia-real` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-tarjetas-20261023\lab` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\folio-patrick-483315-20261028\copia` | copia de datos privados en pruebas, inactiva 44 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\destinos-confirmados-20261026\copia` | copia de datos privados en pruebas, inactiva 46 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\homologacion-patente-20261023\lab_territorial` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\casa-rut-confirmado-20261204\previa` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\observaciones-listados-20261130\datos` | copia de datos privados en pruebas, inactiva 11 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\adicionales-b1-20261127\datos` | copia de datos privados en pruebas, inactiva 11 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\aprobaciones-b1-20261130\datos` | copia de datos privados en pruebas, inactiva 11 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\p0-destino-b1-20261202\asar` | paquete cuyo app.asar existe en app.asar.antes-casa-consolidada-20261203 [LIBERADA] |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-p1-ficha-20261127` | asar previo; idéntico a app.asar.antes-p0-20261127-133053 |
| 0,04 GB | PAQUETE_DUPLICADO | `C:\Atlas\pruebas\ver-original-copia-20261113\candidato-app` | paquete cuyo app.asar existe en app.asar.antes-descarte-20261116 [LIBERADA] |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-chofer-operacional-20261028\copia-ensayo` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reutilizar-destino-equivalente-20261118\foto` | copia de datos privados en pruebas, inactiva 23 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\resolucion-jf9575-20261023\lab` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\recalculo-rutas-planta-20261117\despues` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\recalculo-rutas-planta-20261117\respaldo-antes` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-operativa-20261023\lab` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\folio-patrick-483315-20261028\copia2` | copia de datos privados en pruebas, inactiva 44 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,04 GB | TEMPORAL | `C:\T\cm-asar` | temporal inactivo 4 días |
| 0,04 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\entregas-variantes-ocr-20261124\foto` | copia de datos privados en pruebas, inactiva 17 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\det-base` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\asignacion-rene-20261023\lab` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-482995-20261023\lab` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\mobile-observaciones-20261023\despliegue` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\homologacion-patente-20261023\lab_territorial3` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\homologacion-patente-20261023\lab_con_env` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\resolucion-jf9575-20261023\lab2` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\despliegue-mbt-fechas-20261104\copia-lectura` | copia de datos privados en pruebas, inactiva 37 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-485469-horas-20261204\fixture` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\recuperacion-95c26053-20261119\respaldo-antes` | copia de datos privados en pruebas, inactiva 22 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\aplicacion-american-screw-20261118\despues` | copia de datos privados en pruebas, inactiva 23 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\aplicacion-american-screw-20261118\respaldo-antes` | copia de datos privados en pruebas, inactiva 23 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-destinos-vista-clara-20261118\despues` | copia de datos privados en pruebas, inactiva 23 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-destinos-vista-clara-20261118\respaldo-antes` | copia de datos privados en pruebas, inactiva 23 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\coherencia-comuna-casa-20261117\respaldo-antes-intento1-sin-escritura` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliar-484907-20261117\respaldo-antes` | copia de datos privados en pruebas, inactiva 24 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\instalacion-licencia-clases-20261113\ev` | copia de datos privados en pruebas, inactiva 28 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\cierre-fechas-20261125\foto` | copia de datos privados en pruebas, inactiva 16 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\validacion-fechas-20261125\foto` | copia de datos privados en pruebas, inactiva 16 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\entregas-variantes-ocr-20261124\foto2` | copia de datos privados en pruebas, inactiva 17 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-adicionales-multiples-20261125\verificacion-instalado` | copia de datos privados en pruebas, inactiva 16 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\asignaciones-6-choferes-20261023\lab` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\copia-base-ciclo` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\copia-base` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\respaldo-produccion-previo` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\copia-cmp1` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\copia-cmp2` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\copia-inicial` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-chofer-operacional-20261028\copia-base-cmp` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-chofer-operacional-20261028\copia-rama-cmp` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\auditoria-b1-20261027\copia` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-chofer-operacional-20261028\copia-produccion` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\aplicacion-focal-482740-483208-20261027\respaldo_previo` | copia de datos privados en pruebas, inactiva 45 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\asignaciones-6-choferes-20261023\estado_final` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\tracto-rampla-20261023\respaldo_produccion` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\asignacion-rene-20261023\estado_final` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\asignaciones-6-choferes-20261023\respaldo_produccion` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\asignacion-rene-20261023\respaldo_produccion` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\asignacion-vigente-20261023\lab_actual` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\asignacion-vigente-20261023\lab_corregido` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-482995-20261023\respaldo_produccion` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-tarjetas-20261023\lab_base` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\integracion-mobile-20261119\entorno-focal-base` | copia de datos privados en pruebas, inactiva 22 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\homologacion-patente-20261023\lab_territorial2` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\asignaciones-vehiculares-20261125\foto` | copia de datos privados en pruebas, inactiva 16 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-482995-20261023\estado_final` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-operativa-20261023\respaldo_inmediato` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reparacion-12-documentos-20261023\estado_final` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\resolucion-5-tarjetas-20261023\estado_final` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\resolucion-5-tarjetas-20261023\respaldo_inmediato` | copia de datos privados en pruebas, inactiva 49 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-operativa-20261023\lab_focal` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-operativa-20261023\lab_global` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\homologacion-patente-20261023\estado_guia_ilegible` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-operativa-20261023\estado_final` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\reparacion-12-documentos-20261023\respaldo_inmediato` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\integracion-mobile-20261119\entorno-focal-integracion` | copia de datos privados en pruebas, inactiva 22 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-adicionales-multiples-20261125\foto` | copia de datos privados en pruebas, inactiva 16 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-adicional-motivo-20261028\copia` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-adicionales-cierre-20261028\copia` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-registrar-adicionales-20261028\copia` | copia de datos privados en pruebas, inactiva 44 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\entrega-duplicada-483490-20261028\copia` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\resolucion-475542-20261023\aplicacion` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\fecha-emision-integracion-evidencia-20261023\lab_instalado` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\fecha-emision-compacta-20261023\lab_corregido` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\fecha-emision-compacta-20261023\lab_base` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\despliegue-mbt-fechas-20261104\flujo-real` | copia de datos privados en pruebas, inactiva 37 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\integracion-p2-20261109\e2e` | copia de datos privados en pruebas, inactiva 32 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\rapidocr-3guias-20261021\raiz` | copia de datos privados en pruebas, inactiva 51 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\canal-corregido-instalado` | copia de datos privados en pruebas, inactiva 51 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\canal-corregido-candidato-v2` | copia de datos privados en pruebas, inactiva 51 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\canal-corregido-candidato` | copia de datos privados en pruebas, inactiva 51 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\canal-easyocr` | copia de datos privados en pruebas, inactiva 51 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\canal-instalado-rapidocr` | copia de datos privados en pruebas, inactiva 51 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\canal-rapidocr` | copia de datos privados en pruebas, inactiva 51 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | TEMPORAL | `C:\T\boe` | temporal inactivo 17 días |
| 0,02 GB | TEMPORAL | `C:\Atlas\pruebas\reutilizar-destino-equivalente-20261118\tmp_replay` | temporal de pruebas [LIBERADA] |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\auditoria-publicacion-parcial-20261106\motor` | copia de datos privados en pruebas, inactiva 35 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\mbt-pdf-combinacion-visual-20261104\flujo-real` | copia de datos privados en pruebas, inactiva 37 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-comunas-p1-6-1-20261201\copia` | copia de datos privados en pruebas, inactiva 10 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-comunas-p1-6-2-20261202\copia` | copia de datos privados en pruebas, inactiva 9 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | CLON_GIT | `C:\Atlas\pruebas\p0-integral-20261127\evidencia-lanzador\mundo\taller` | clon independiente limpio; todas sus ramas en remoto [LIBERADA] |
| 0,01 GB | CLON_GIT | `C:\Atlas\pruebas\p0-integral-20261127\evidencia\mundo\taller` | clon independiente limpio; todas sus ramas en remoto [LIBERADA] |
| 0,01 GB | CLON_GIT | `C:\Atlas\pruebas\diario-remoto-20261127\evidencia-p05\mundo\taller` | clon independiente limpio; todas sus ramas en remoto [LIBERADA] |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\diario-remoto-20261127\evidencia-p05\mundo\equipo-y` | copia de datos privados en pruebas, inactiva 14 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\diario-remoto-20261127\evidencia-p05\mundo\equipo-x` | copia de datos privados en pruebas, inactiva 14 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | CLON_GIT | `C:\Atlas\pruebas\p0-integral-20261127\evidencia-migracion2\mundo\oficina-motor` | clon independiente limpio; todas sus ramas en remoto [LIBERADA] |
| 0,01 GB | CLON_GIT | `C:\Atlas\pruebas\p0-integral-20261127\evidencia-migracion3\mundo\oficina-motor` | clon independiente limpio; todas sus ramas en remoto [LIBERADA] |
| 0,01 GB | CLON_GIT | `C:\Atlas\pruebas\p0-integral-20261127\evidencia-migracion\mundo\oficina-motor` | clon independiente limpio; todas sus ramas en remoto [LIBERADA] |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\recuperacion-95c26053-20261119\motor-b04b897` | copia de datos privados en pruebas, inactiva 22 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\multiempresa-acceso-desktop-20261118\motor` | copia de datos privados en pruebas, inactiva 23 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\multiempresa-prueba-humana-20261118\motor` | copia de datos privados en pruebas, inactiva 10 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\validacion-final-revision-20261112\motor` | copia de datos privados en pruebas, inactiva 28 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-cierre-20261109\e2e` | copia de datos privados en pruebas, inactiva 31 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\fecha-emision-compacta-20261023\base` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | TEMPORAL | `C:\T\pip-unpack-git27jb6` | temporal inactivo 15 días |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-adicional-motivo-20261028\base` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\expediente-2a-20261028\motor-198c5c9` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\entrega-duplicada-483490-20261028\base` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | TEMPORAL | `C:\Atlas\pruebas\mobile-recepcion-foto-integra-20261119\tmp4` | temporal de pruebas [sin reserva registrada] |
| 0,01 GB | TEMPORAL | `C:\T\boesim` | temporal inactivo 17 días |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\diagnostico-actual-482851-20261022\motor` | copia de datos privados en pruebas, inactiva 50 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\diagnostico-foto-b15-20261022\motor` | copia de datos privados en pruebas, inactiva 50 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\rapidocr-3guias-20261021\motor` | copia de datos privados en pruebas, inactiva 51 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\recuperacion-pull-casa-20261105\custodia` | copia de datos privados en pruebas, inactiva 36 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\diagnostico-foto-b15-20261022\motor_20261013` | copia de datos privados en pruebas, inactiva 50 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ver-original-copia-20261113\e2e` | copia de datos privados en pruebas, inactiva 28 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\custodia-casa-20261126\respaldo-local` | copia de datos privados en pruebas, inactiva 15 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\exp-cierre-e2e\U1794242591788` | copia de datos privados en pruebas, inactiva 32 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\exp-cierre-e2e\U1794242386137` | copia de datos privados en pruebas, inactiva 32 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\exp-cierre-e2e\U1794243135176` | copia de datos privados en pruebas, inactiva 32 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ip0e\U1794340531795` | copia de datos privados en pruebas, inactiva 31 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ip0e\U1794345425457` | copia de datos privados en pruebas, inactiva 31 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\exp-cierre-e2e\U1794242574544` | copia de datos privados en pruebas, inactiva 32 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\exp-cierre-e2e\U1794242353655` | copia de datos privados en pruebas, inactiva 32 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | TEMPORAL | `C:\T\rn` | temporal inactivo 21 días |
| 0,01 GB | TEMPORAL | `C:\T\lbb` | temporal inactivo 21 días |
| 0,01 GB | TEMPORAL | `C:\T\ln` | temporal inactivo 21 días |
| 0,01 GB | TEMPORAL | `C:\T\rb` | temporal inactivo 21 días |
| 0,01 GB | TEMPORAL | `C:\T\tmpd` | temporal inactivo 16 días |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\multiempresa-prueba-humana-20261118\verificacion` | copia de datos privados en pruebas, inactiva 10 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\multiempresa-prueba-humana-20261118\verificacion-final` | copia de datos privados en pruebas, inactiva 10 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | TEMPORAL | `C:\T\pf8415` | temporal inactivo 4 días |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\observaciones-mobile-20261106\ensayo-real` | copia de datos privados en pruebas, inactiva 35 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | TEMPORAL | `C:\T\pf5764` | temporal inactivo 4 días |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\multiempresa-prueba-humana-20261118\PRUEBA` | copia de datos privados en pruebas, inactiva 10 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\multiempresa-acceso-desktop-20261118\e2e-1795036017285` | copia de datos privados en pruebas, inactiva 23 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\mobile-observaciones-20261023\lab` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | TEMPORAL | `C:\T\pip-unpack-qv0d4r2l` | temporal inactivo 15 días |
| 0,01 GB | TEMPORAL | `C:\Atlas\pruebas\ficha-consulta-b1-20261127\tmp` | temporal de pruebas [LIBERADA] |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\custodia-casa-20261126\respaldo-cloud` | copia de datos privados en pruebas, inactiva 15 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | TEMPORAL | `C:\T\br` | temporal inactivo 21 días |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\requisitos-desktop-20261112\electron-expediente_digital` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\exp-cierre-e2e\Unidad-1794242397104` | copia de datos privados en pruebas, inactiva 32 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\requisitos-desktop-20261112\electron-fechas_documentales` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\requisitos-desktop-20261112\electron-revision_documento` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\requisitos-desktop-20261112\electron-expedientes_cierre` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\exp-cierre-e2e\U1794242327620` | copia de datos privados en pruebas, inactiva 32 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\exp-cierre-e2e\U1794242569063` | copia de datos privados en pruebas, inactiva 32 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\fichas-base-20261026\copia` | copia de datos privados en pruebas, inactiva 46 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\p4` | copia de datos privados en pruebas, inactiva 29 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\p3` | copia de datos privados en pruebas, inactiva 29 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\p` | copia de datos privados en pruebas, inactiva 29 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\pytest-regresion-final` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\requisitos-desktop-20261112\electron` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\T\pf` | temporal inactivo 4 días |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\instalacion-descarte-20261116\validacion` | copia de datos privados en pruebas, inactiva 25 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\pytest-regresion` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\revision-mobile-unificada-20261110\pytest-adicional-base` | temporal de pruebas [LIBERADA] |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-funcional-20261203\ejecucion` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-funcional-20261203\ejecucion4` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-funcional-20261203\ejecucion5` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\casa-consolidada-20261203\rut-base` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\casa-consolidada-20261203\rut` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\casa-consolidada-20261203\rut-motor` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ip0e\Unidad-1794340722010` | copia de datos privados en pruebas, inactiva 31 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ip0e\Unidad-1794340688593` | copia de datos privados en pruebas, inactiva 31 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ip0e\Unidad-1794340755427` | copia de datos privados en pruebas, inactiva 31 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\requisitos-desktop-20261112\electron-base-mf924e98-expediente_digital` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\requisitos-desktop-20261112\electron-base-m6403668-expediente_digital` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\cierre-fechas-20261125\e2e` | copia de datos privados en pruebas, inactiva 16 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-funcional-20261203\ejecucion2` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\validacion-final-revision-20261112\R1794503394272` | copia de datos privados en pruebas, inactiva 28 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\validacion-final-revision-20261112\R1794503321969` | copia de datos privados en pruebas, inactiva 28 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\validacion-final-revision-20261112\R1794503346345` | copia de datos privados en pruebas, inactiva 28 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\validacion-final-revision-20261112\A1794503273695` | copia de datos privados en pruebas, inactiva 28 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-funcional-20261203\cdp` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ff\F1794505680155` | copia de datos privados en pruebas, inactiva 29 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ff\F1794505666187` | copia de datos privados en pruebas, inactiva 29 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ff\F1794505647004` | copia de datos privados en pruebas, inactiva 29 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-funcional-20261203\revision-exito` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-funcional-20261203\revision-respuesta-perdida` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\validacion-final-revision-20261112\R1794503372457` | copia de datos privados en pruebas, inactiva 28 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ip0e\R1794345643421` | copia de datos privados en pruebas, inactiva 31 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ip0e\R1794345418604` | copia de datos privados en pruebas, inactiva 31 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\validacion-final-revision-20261112\R1794503360051` | copia de datos privados en pruebas, inactiva 28 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\requisitos-desktop-20261112\electron-base-mf924e98-revision_documento` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\requisitos-desktop-20261112\electron-base-m6403668-revision_documento` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\validacion-final-revision-20261112\R1794503257978` | copia de datos privados en pruebas, inactiva 28 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\validacion-final-revision-20261112\R1794503240147` | copia de datos privados en pruebas, inactiva 28 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-funcional-20261203\revision-incierto` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-funcional-20261203\cdperror` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\exp-cierre-e2e\U1794242523166` | copia de datos privados en pruebas, inactiva 32 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-funcional-20261203\ejecucion3` | copia de datos privados en pruebas, inactiva 8 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\requisitos-desktop-20261112\electron-base-m6403668-expedientes_cierre` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\requisitos-desktop-20261112\electron-base-mf924e98-expedientes_cierre` | copia de datos privados en pruebas, inactiva 29 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\ricardo-sx4253-20261124\sintetico` | copia de datos privados en pruebas, inactiva 17 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\mobile-recepcion-foto-integra-20261119\tmp3` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | TEMPORAL | `C:\T\pip-unpack-nh43w6ue` | temporal inactivo 15 días |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\b1-estado-revision-20261027\pytest-of-corte` | temporal de pruebas [LIBERADA] |
| 0,00 GB | TEMPORAL | `C:\T\cierre` | temporal inactivo 9 días |
| 0,00 GB | CLON_GIT | `C:\Atlas\pruebas\mobile-seguro-carga-20261104\paquete\Atlas-Conductores-Mobile` | clon independiente limpio; todas sus ramas en remoto [LIBERADA] |
| 0,00 GB | CLON_GIT | `C:\Atlas\pruebas\seguro-sin-asignacion-20261104\paquete\Atlas-Conductores-Mobile` | clon independiente limpio; todas sus ramas en remoto [LIBERADA] |
| 0,00 GB | TEMPORAL | `C:\T\cm07` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\revision-mobile-unificada-20261110\pytest-ensayo2` | temporal de pruebas [LIBERADA] |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\revision-mobile-unificada-20261110\pytest-ensayo` | temporal de pruebas [LIBERADA] |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\pytest-focal` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\revision-mobile-unificada-20261110\pytest-base` | temporal de pruebas [LIBERADA] |
| 0,00 GB | TEMPORAL | `C:\T\pip-unpack-5u0j3htp` | temporal inactivo 15 días |
| 0,00 GB | TEMPORAL | `C:\T\pi07` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\T\air412` | temporal inactivo 7 días |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\rcm_rama` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\vtr` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\p2` | copia de datos privados en pruebas, inactiva 29 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\vtm_rama` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\vtm_ctl` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\rcm_ctl` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\vt_r` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\rck` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\vts` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\vt_i` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\vt_p` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\vtp` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\vtd` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\pytest-seguridad` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\tarjeta-destino-comuna-confirmada-20261119\tmp-regresion` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\cfa` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\cfe` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\vtk` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\cf` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\vt` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\rcs_ctl` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\rcs_rama` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\rc` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\advertencia-material-ausente-20261106\pytest` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\b1-buscar-transporte-20261106\pytest2` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\integracion-mobile-20261119\entorno-diag` | copia de datos privados en pruebas, inactiva 22 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\T\coex` | temporal inactivo 9 días |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\b1-buscar-transporte-20261106\pytest3` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | TEMPORAL | `C:\T\pip-unpack-pr0ozhaf` | temporal inactivo 15 días |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\p5` | copia de datos privados en pruebas, inactiva 29 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\T\b1q` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\T\pip-unpack-0_r39tg8` | temporal inactivo 15 días |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-integral-20261127\exp-salida` | copia de datos privados en pruebas, inactiva 14 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\T\dc33-bundle` | temporal inactivo 2 días |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-observaciones-20261023\lab-cinco` | copia de datos privados en pruebas, inactiva 49 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\b1-conteo-adicional-confirmado-20261119\tmp-regresion` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | TEMPORAL | `C:\T\bf` | temporal inactivo 21 días |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-integral-20261127\evidencia-costo` | copia de datos privados en pruebas, inactiva 14 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-integral-20261127\exp-ocioso` | copia de datos privados en pruebas, inactiva 14 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\cierre-focal-casa-20261021\fixture` | copia de datos privados en pruebas, inactiva 51 días [sin reserva registrada]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\T\ac712` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\asignacion-canonica-admin-20261027\pytest-of-corte` | temporal de pruebas [LIBERADA] |
| 0,00 GB | TEMPORAL | `C:\T\tp` | temporal inactivo 17 días |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\mobile-recepcion-foto-integra-20261119\tmp5` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\b1-conteo-adicional-confirmado-20261119\tmp-final` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\pytest-bloqueos` | temporal de pruebas [sin reserva registrada] |
| 0,00 GB | TEMPORAL | `C:\tma\pip-metadata-zkrh56mt` | temporal inactivo 16 días |
| 0,00 GB | TEMPORAL | `C:\tma\pip-unpack-vl6a0a34` | temporal inactivo 16 días |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\dcs` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\folio-extraccion-20261027\pytest-of-corte` | temporal de pruebas [LIBERADA] |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\_evidencia_T_20261210\dck` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\T\odc_reg.log` | temporal inactivo 17 días |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\despliegue-mbt-fechas-20261104\temp` | temporal de pruebas [LIBERADA] |
| 0,00 GB | TEMPORAL | `C:\Atlas\pruebas\mobile-recepcion-foto-integra-20261119\tmp-final` | temporal de pruebas [sin reserva registrada] |
| | | … 3480 más en el JSON | |

## RETIRAR_WORKTREE (271)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 0,76 GB | WORKTREE | `C:\Atlas\pruebas\m0-release-desktop-20261118\desktop` | limpio; HEAD a322e99 en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\casa-consolidada-20261203\motor` | limpio; HEAD 2207cb5 en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\p1-ficha-materiales-20261204\motor` | limpio; HEAD 1aacffa en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\p0-rut-confirmado-20261204\motor` | limpio; HEAD dcb6dbd en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\p0-atomicidad-integracion-20261202\motor` | limpio; HEAD 230b6af en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\p0-redundancia-correcciones-20261203\motor` | limpio; HEAD 827fb91 en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\casa-consolidada-20261203\base` | limpio; HEAD bf6551e en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\p0-atomicidad-lote-b1-20261202\motor` | limpio; HEAD eccdfa1 en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\p0-destino-b1-20261202\motor` | limpio; HEAD cccd8ad en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\p0-informe-publicado-20261202\motor` | limpio; HEAD 4f3d774 en rama remota [sin reserva registrada] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\p0-destino-b1-20261202\base` | limpio; HEAD 923f85b en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\edicion-ficha-b1-20261127\motor` | limpio; HEAD 4fcfc90 en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\diario-remoto-20261127\motor` | limpio; HEAD a56a2da en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\b1-separar-guias-20261124\motor` | limpio; HEAD 11e3eb6 en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\entregas-casa-20261117\motor` | limpio; HEAD 58f15e7 en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\reconciliacion-aislada-20261117\motor` | limpio; HEAD e4f86ba en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\direcciones-casa-20261117\motor` | limpio; HEAD 31ca678 en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\destino-numeracion-pegada-20261116\motor` | limpio; HEAD 662063a en rama remota [LIBERADA] |
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\recuperacion-incremental-20261116\motor` | limpio; HEAD 1fa51fd en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\integracion-b1-cliente-material-20261112\motor` | limpio; HEAD fcb5820 en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\integracion-tarjetas-huerfanas-20261112\motor` | limpio; HEAD 8cc6017 en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\exclusion-local-20261106\motor` | limpio; HEAD 4204163 en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\cierre-diario-20261106\motor` | limpio; HEAD f41e47a en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\diario-registro-relaciones-20261106\motor` | limpio; HEAD 4ee7a93 en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\b1-planta-origen-code-20261124\motor` | limpio; HEAD 1d49eb0 en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\errores-aza-temuco-20261028\motor` | limpio; HEAD 93b684b en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\b1-chofer-operacional-20261028\motor` | limpio; HEAD a9e5d3c en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\b1-chofer-operacional-20261028\base` | limpio; HEAD b878aba en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\motivo-escritor-20261116\motor` | limpio; HEAD 03b802f en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\material-publicacion-20261123\motor` | limpio; HEAD c3fda7f en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\b1-fecha-emision-20261120\motor` | limpio; HEAD c08bc38 en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\integracion-b1-material-20261123\motor` | limpio; HEAD 437fbaf en rama remota [LIBERADA] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\p0-renovar-lease-503-20261202\motor` | limpio; HEAD 4ab6d44 en rama remota [sin reserva registrada] |
| 0,03 GB | WORKTREE | `C:\Atlas\pruebas\p0-503-custodia-20261202\motor` | limpio; HEAD 39d6ac1 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-informe-20261203\motor` | limpio; HEAD 37460d6 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\aprobaciones-b1-20261130\motor` | limpio; HEAD 744c5f8 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\recalculo-rutas-planta-20261117\motor` | limpio; HEAD 370855e en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\adicionales-b1-20261127\motor` | limpio; HEAD 112bb1c en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\lote-fecha-protecciones-20261120\motor` | limpio; HEAD f1aa2bd en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\lote-fecha-protecciones-20261120\base` | limpio; HEAD 3163c01 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\integracion-tres-correcciones-20261120\motor` | limpio; HEAD 7c02dfa en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\ficha-consulta-b1-20261127\motor` | limpio; HEAD 5b1c1d1 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-cierre-publicacion-20261202\motor` | limpio; HEAD 156afda en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-material-20261120\motor` | limpio; HEAD 437fbaf en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-obra-existente-20261124\motor` | limpio; HEAD 35b4895 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\observaciones-listados-20261130\motor` | limpio; HEAD 323964f en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-coexistencia-20261202\motor` | limpio; HEAD a23d3bc en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-consultas-adicionales-20261125\motor` | limpio; HEAD 7e861b6 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\comunas-direcciones-20261130\motor` | limpio; HEAD 257501e en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-comunas-p1-6-1-20261201\motor` | limpio; HEAD 7893f18 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\comunas-direcciones-20261130\base` | limpio; HEAD 07952a6 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-destino-final-20261028\motor` | limpio; HEAD 92e27ee en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\multiempresa-identidad-20261125\motor` | limpio; HEAD e1fa560 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\entregas-destino-20261028\motor` | limpio; HEAD b5f3931 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\licencia-extraccion-20261112\motor` | limpio; HEAD 3f3ed5a en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\validacion-territorial-20261125\motor` | limpio; HEAD 8c142fc en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-adicionales-multiples-20261125\motor` | limpio; HEAD b0b42e4 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\cierre-fechas-20261125\motor` | limpio; HEAD fb1a0bb en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-7-1-ingreso-20261202\motor` | limpio; HEAD 8c57a9e en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\entregas-variantes-ocr-20261124\motor` | limpio; HEAD 40bb0ec en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\proyeccion-material-humano-20261123\motor` | limpio; HEAD d7c4463 en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\lote-correcciones-preview-20261120` | limpio; HEAD 3163c01 en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-diario-9145-20261201\motor` | limpio; HEAD cade4de en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\ficha-chofer-selectiva-20261124\motor` | limpio; HEAD 36383d7 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\instalacion-material-20261123\motor` | limpio; HEAD d7c4463 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-cierre-diarios-20261204\motor` | limpio; HEAD db791c8 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-operaciones-viaje-20261123\motor` | limpio; HEAD f9074bc en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\multiempresa-alta-20261125\motor` | limpio; HEAD 59c3f33 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-comunas-p1-6-2-20261202\motor` | limpio; HEAD ddf71c2 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-obra-20261123\motor` | limpio; HEAD 71bddbf en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\mobile-recepcion-foto-integra-20261119\motor` | limpio; HEAD e138c49 en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\confirmacion-aza-20261123\motor` | limpio; HEAD 96c9351 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-folio-marcador-20261111\motor` | limpio; HEAD 03c7b13 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\multiempresa-validacion-20261125\motor` | limpio; HEAD a94d820 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-faltantes-generales-20261030\motor` | limpio; HEAD 07800a2 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\recuperacion-mobile-custodia-v2-20261119\motor` | limpio; HEAD b04b897 en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-solo-consulta-20261029\motor` | limpio; HEAD 774fc41 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-material-20261029\motor` | limpio; HEAD 91313c8 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\material-traza-mobile-20261111\motor` | limpio; HEAD 2c5181c en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-campos-20261123\motor` | limpio; HEAD 86aa785 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\integracion-p0-20261111\motor` | limpio; HEAD 3cd2ebb en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-comunas-p1-6-3-20261202\motor` | limpio; HEAD 52af1d9 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-correcciones-generales-20261109\motor` | limpio; HEAD deecf6a en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\cierre-documental-20261125\motor` | limpio; HEAD a1c7a8d en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\asignaciones-vehiculares-20261125\motor` | limpio; HEAD ea653cf en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\ocr-documental-20261125\motor` | limpio; HEAD 9448f74 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-adicional-motivo-20261028\motor` | limpio; HEAD 79129f4 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-obra-transporte-20261110\motor` | limpio; HEAD a0e007c en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-custodia-desmontaje-20261110\motor` | limpio; HEAD 08b0dab en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\patentes-asignacion-claude-20261117\motor` | limpio; HEAD 9d057d1 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-buscar-transporte-20261106\motor` | limpio; HEAD b3b6f18 en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\coherencia-comuna-casa-20261117\motor` | limpio; HEAD 8c97a5d en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\motor` | limpio; HEAD 7dbfe10 en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-comunas-p1-6-4-20261202\motor` | limpio; HEAD 1a43bf9 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\advertencia-material-ausente-20261106\motor` | limpio; HEAD df8b467 en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\agrupacion-comuna-ocr-20261120` | limpio; HEAD 274a12c en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\continuidad-casa-oficina-20261120\motor` | limpio; HEAD d7e66e9 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\auditoria-escritores-turno-20261120\motor` | limpio; HEAD 2c524c9 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-folio-transporte-20261106\motor` | limpio; HEAD b3b6f18 en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\custodia-registro-20261105\motor` | limpio; HEAD f90a922 en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\licencia-mobile-20261029\motor` | limpio; HEAD 970b68a en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\fichas-fechas-20261112\motor` | limpio; HEAD f924e98 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\recuperar-nahuelnir-20261105\motor` | limpio; HEAD 9afad2c en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\tarjeta-destino-comuna-confirmada-20261119\motor` | limpio; HEAD bad361a en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\entrega-duplicada-483490-20261028\motor` | limpio; HEAD 198c5c9 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\recuperacion-b1-campo-20261106\motor` | limpio; HEAD f41e47a en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-flexibles-integracion-20261029\motor` | limpio; HEAD 3846a89 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-atomicidad-integracion-20261202\kit` | limpio; HEAD f94462b en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-destino-b1-20261202\kit` | limpio; HEAD edac1e6 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-renovar-lease-503-20261202\kit` | limpio; HEAD a9ad4d5 en rama remota [sin reserva registrada] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-cierre-publicacion-20261202\kit` | limpio; HEAD 1cc598c en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-coexistencia-20261202\kit` | limpio; HEAD 51842e1 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-preview-confirmado-20261203\motor` | limpio; HEAD 2207cb5 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-cesion-incremental-20261203\motor` | limpio; HEAD 5efb54f en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\tracto-rampla-20261023\motor` | limpio; HEAD 3a45c10 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\consolidacion-funcional-20261203\motor` | limpio; HEAD bf6551e en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\validacion-cloud-v2-20261120\motor` | limpio; HEAD 8660bfb en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\integracion-material-20261111\motor` | limpio; HEAD 621c334 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\integracion-camion-rigido-20261104\motor` | limpio; HEAD 8069ea6 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\revalidacion-destinos-20261102\motor` | limpio; HEAD 318e80c en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\camion-rigido-fichas-20261104\motor` | limpio; HEAD 0ec47ea en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\relevo-automatico-20261029\motor` | limpio; HEAD 218aaa0 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\folio-patrick-483315-20261028\motor` | limpio; HEAD cf95c24 en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\plantas-configurables-20261125\motor` | limpio; HEAD dc29287 en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\consumo-mensual-20261125\motor` | limpio; HEAD 28697d3 en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\asociacion-manual-mobile-20261126\motor` | limpio; HEAD 48d6096 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\custodia-transaccional-20261126\motor` | limpio; HEAD e5c96dd en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-simplificacion-visual-20261125\motor` | limpio; HEAD a9a6c82 en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\mobile-observaciones-20261023\motor` | limpio; HEAD 74cdaec en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-revision-lectura-20261023\motor` | limpio; HEAD 8c5dde3 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\diseno-coherencia-20261120\motor` | limpio; HEAD ed84c94 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\motor-documento-campos-casa-20261022` | limpio; HEAD d495011 en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\compat-descriptor-custodia-20261120\motor` | limpio; HEAD 57e5173 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-registrar-adicionales-20261028\motor` | limpio; HEAD d0dd82e en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\fuentes-generacion-20261120\motor` | limpio; HEAD c90053b en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-adicionales-cierre-20261028\motor` | limpio; HEAD cf73f92 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-consultas-revisiones-20261029\motor` | limpio; HEAD 42ef151 en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\descriptor-generacion-20261120\motor` | limpio; HEAD 9b99abb en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\requisitos-vehiculo-cierre-20261112\motor` | limpio; HEAD 6403668 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-guia-485242-20261120\motor` | limpio; HEAD c08bc38 en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\material-confirmado-20261123\motor` | limpio; HEAD c08bc38 en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\requisitos-vehiculo-cierre-20261112\base` | limpio; HEAD f924e98 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-conteo-adicional-confirmado-20261119\motor` | limpio; HEAD fadcf1b en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\integracion-mobile-20261119\motor` | limpio; HEAD f74c8b5 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\integracion-tres-correcciones-20261120\base` | limpio; HEAD f74c8b5 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\m1-arnes-sintetico-20261118\motor` | limpio; HEAD 5004c7a en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\tarjeta-destino-comuna-confirmada-20261119\base` | limpio; HEAD 42005eb en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\integracion-mobile-20261119\base` | limpio; HEAD 42005eb en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\reutilizar-destino-equivalente-20261118\motor` | limpio; HEAD 42005eb en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\consolidacion-ciudad-comuna-20261118\motor` | limpio; HEAD 95f14d6 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\consolidacion-destinos-vista-clara-20261118\motor` | limpio; HEAD 678bdd1 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\destinos-confirmados-20261026\motor` | limpio; HEAD 41f9d1b en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\instalacion-revision-licencia-20261112\motor` | limpio; HEAD 5ee359a en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\homologacion-patente-20261023\motor` | limpio; HEAD 6394367 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\homologacion-patente-20261023\base` | limpio; HEAD 74cdaec en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\reconciliacion-tarjetas-20261023\motor` | limpio; HEAD 9abdd5d en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\reparador-rapidocr-20261023\motor` | limpio; HEAD 54ad2cc en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\reparador-rapidocr-20261023\base` | limpio; HEAD 0bfd9c2 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\integracion-descarte-20261116\motor` | limpio; HEAD 4ce82b4 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\cierre-reserva-documental-849-851-20261116\motor` | limpio; HEAD 4b0f4b4 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\expediente-2a-20261028\motor` | limpio; HEAD be6eeae en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\numero-guia-20261026\motor` | limpio; HEAD 5d879e1 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\asignacion-vigente-20261023\motor` | limpio; HEAD 14f3c22 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\revalidar-transporte-focal-20261026\motor` | limpio; HEAD f1a111d en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\motor-tarjetas-focal-20261021` | limpio; HEAD c9c5e7f en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\ficha-vehiculos-20261110\motor` | limpio; HEAD 918d629 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\integracion-p0-20261110\motor` | limpio; HEAD 918d629 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\identidad-guias-villagra-20261109\motor` | limpio; HEAD 4204163 en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\integracion-p0-20261110\base-motor` | limpio; HEAD 08b0dab en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-folio-transporte-20261110\motor` | limpio; HEAD 09de725 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-direccion-transporte-20261110\motor` | limpio; HEAD f749057 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-cierre-20261109\motor` | limpio; HEAD a051922 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-rango-20261023\motor` | limpio; HEAD 13c1af6 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\integracion-p2-20261109\motor` | limpio; HEAD f7fefe3 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\integracion-p2-20261109\base-motor-e3e5701` | limpio; HEAD e3e5701 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\fichas-licencias-20261026\motor` | limpio; HEAD a8a1612 en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\integracion-p2-20261109\base-motor` | limpio; HEAD 4204163 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\fichas-base-20261026\motor` | limpio; HEAD 8b72afa en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\descarte-revision-mobile-20261105\motor` | limpio; HEAD df8b467 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\ocr-material-mobile-20261106\motor` | limpio; HEAD df8b467 en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-faltantes-guia-20261030\motor` | limpio; HEAD 1f4f9f2 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-filtros-20261030\motor` | limpio; HEAD df6e304 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\informe-chofer-asignacion-20261102\motor` | limpio; HEAD b7c4db4 en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\licencia-sesion-desktop-20261102\motor` | limpio; HEAD 6accb8f en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-consulta-adicionales-20261028\motor` | limpio; HEAD b8e728f en rama remota [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\licencia-dos-caras-20261030\motor` | limpio; HEAD 7f10a29 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\mobile-solo-envio-20261030\motor` | limpio; HEAD 3859093 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-orden-20261023\motor` | limpio; HEAD 340bc63 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\direcciones-20261026\motor` | limpio; HEAD 6413a15 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\recuperar-material-20261026\motor` | limpio; HEAD 19c1dcf en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\materiales-mobile-20261026\motor` | limpio; HEAD b04300c en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-exclusividad-20261026\motor` | limpio; HEAD 16d2e45 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-observaciones-20261023\motor` | limpio; HEAD 8fec003 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\decisiones-base-20261021` | limpio; HEAD f05b154 en rama remota [sin reserva registrada] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\p1-ficha-materiales-20261204\desktop` | limpio; HEAD 1c3c613 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\casa-consolidada-20261203\desktop` | limpio; HEAD 7294c3a en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\casa-consolidada-20261203\desktop-base` | limpio; HEAD 2bb75cf en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\consolidacion-funcional-20261203\desktop` | limpio; HEAD 2bb75cf en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\b1-comunas-p1-6-2-20261202\desktop` | limpio; HEAD 65eaab9 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\ficha-chofer-selectiva-20261124\desktop` | limpio; HEAD 82df434 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\cierre-p0-casa-20261203\desktop` | limpio; HEAD 2d00317 en rama remota [sin reserva registrada] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\observaciones-listados-20261130\desktop` | limpio; HEAD df842c9 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\multiempresa-identidad-desktop-20261126\desktop` | limpio; HEAD 3a181d4 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\aprobaciones-b1-20261130\desktop` | limpio; HEAD 0e06c63 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\adicionales-b1-20261127\desktop` | limpio; HEAD afc65f6 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\edicion-ficha-b1-20261127\desktop` | limpio; HEAD 3f23a1a en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\multiempresa-acceso-desktop-20261118\desktop` | limpio; HEAD c258b92 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\ficha-consulta-b1-20261127\desktop` | limpio; HEAD bb8e730 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\multiempresa-validacion-20261125\desktop` | limpio; HEAD 3edd372 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\b1-pdf-20261125\desktop` | limpio; HEAD 2914483 en rama remota [sin reserva registrada] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\b1-simplificacion-visual-20261125\desktop` | limpio; HEAD ab8a92e en rama remota [sin reserva registrada] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\cierre-fechas-20261125\desktop` | limpio; HEAD 6e1baa4 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\patentes-asignacion-claude-20261117\desktop` | limpio; HEAD c048716 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\revision-documental-simple-20261116\desktop` | limpio; HEAD 7468223 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\integracion-descarte-20261116\desktop` | limpio; HEAD 5449de3 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\ver-original-copia-20261113\desktop` | limpio; HEAD 4594db2 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\ver-original-copia-20261113\base` | limpio; HEAD 397e245 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\aceptacion-desktop-20261113\desktop` | limpio; HEAD 9d1e76e en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\instalacion-requisitos-20261113\desktop` | limpio; HEAD d0ee629 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\requisitos-desktop-20261112\desktop` | limpio; HEAD d0ee629 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\requisitos-desktop-20261112\base` | limpio; HEAD 6f6b523 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\fichas-fechas-20261112\desktop` | limpio; HEAD 6f6b523 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\instalacion-revision-licencia-20261112\desktop` | limpio; HEAD 82d6313 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\licencia-extraccion-20261112\desktop` | limpio; HEAD d8f635b en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\licencia-formulario-20261112\desktop` | limpio; HEAD 60c7d20 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\ficha-vehiculos-20261110\desktop` | limpio; HEAD f41a13a en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\integracion-p0-20261110\desktop` | limpio; HEAD 7e8dca8 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\integracion-p0-20261110\base-desktop` | limpio; HEAD 9a95f94 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\b1-cierre-20261109\desktop` | limpio; HEAD 9a95f94 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\integracion-p2-20261109\desktop` | limpio; HEAD 27062e5 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\mbt-fechas-informe-emision-20261104\desktop` | limpio; HEAD 4d57770 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\integracion-p2-20261109\base-desktop` | limpio; HEAD 222cf78 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\revision-obra-destino-20261109\desktop` | limpio; HEAD 222cf78 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\advertencia-material-ausente-20261106\desktop` | limpio; HEAD 222cf78 en rama remota [sin reserva registrada] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\despliegue-documentos-vehiculos-20261104\desktop` | limpio; HEAD 093306e en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\mbt-pdf-fecha-viaje-20261104\desktop` | limpio; HEAD 1540a62 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\advertencia-material-ausente-20261106\base` | limpio; HEAD e90e914 en rama remota [sin reserva registrada] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\descarte-revision-mobile-20261105\desktop` | limpio; HEAD e90e914 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\documentos-vehiculos-visual-20261104\desktop` | limpio; HEAD 282a0d5 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\fix-cache-fichas-20261104\desktop` | limpio; HEAD 598f76f en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\integracion-camion-rigido-20261104\desktop` | limpio; HEAD 88ee522 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\descarte-revision-mobile-20261105\base` | limpio; HEAD 88ee522 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\camion-rigido-fichas-20261104\desktop` | limpio; HEAD 88ee522 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\licencia-dos-caras-20261030\desktop` | limpio; HEAD a0cc101 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\b1-desktop-integracion-20261030\integracion` | limpio; HEAD 09b85f8 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\licencia-mobile-20261029\desktop` | limpio; HEAD de3c067 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\ficha-chofer-20261029\desktop` | limpio; HEAD 864d508 en rama remota [sin reserva registrada] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\expediente-2a-20261028\desktop` | limpio; HEAD c345d4c en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\b1-destino-final-20261028\desktop` | limpio; HEAD 2dde691 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\b1-tarjeta-procesando-20261028\desktop` | limpio; HEAD b1ccdbb en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\b1-destino-cierre-20261028\desktop` | limpio; HEAD fbaea73 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\errores-aza-temuco-20261028\desktop` | limpio; HEAD fbaea73 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\b1-destino-20261028\desktop` | limpio; HEAD 84abefb en rama remota [sin reserva registrada] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\b1-chofer-operacional-20261028\desktop` | limpio; HEAD 84abefb en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\material-guias-20261106\desktop` | limpio; HEAD 59abac1 en rama remota [sin reserva registrada] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\b1-chofer-operacional-20261028\desktop-base` | limpio; HEAD 61fe0ea en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\fichas-licencias-20261026\desktop` | limpio; HEAD 79ed40e en rama remota [sin reserva registrada] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\fichas-base-20261026\desktop` | limpio; HEAD 00a0094 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\b1-observaciones-20261023\desktop` | limpio; HEAD 31bf8c7 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\mobile-02172-20261124\mobile` | limpio; HEAD 8f10a61 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\plantas-configurables-20261125\mobile` | limpio; HEAD 8f10a61 en rama remota [sin reserva registrada] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\mobile-captura-20261124\mobile` | limpio; HEAD 7b9e5e2 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\mobile-02171-20261116\mobile` | limpio; HEAD 8c86c9d en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\integracion-p0-20261110\mobile` | limpio; HEAD a6313c9 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\worker-ramplas-20261116\mobile` | limpio; HEAD a6313c9 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\mobile-seguro-carga-20261104\mobile` | limpio; HEAD 8f507ee en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\licencia-dos-caras-20261030\mobile` | limpio; HEAD 0e6a1c4 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\mobile-licencia-20261029\mobile` | limpio; HEAD 0ec0ba6 en rama remota [sin reserva registrada] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\mobile-solo-envio-20261030\mobile` | limpio; HEAD ad45ff2 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\licencia-mobile-20261029\mobile` | limpio; HEAD cfc5235 en rama remota [LIBERADA] |
| 0,00 GB | WORKTREE | `C:\Atlas\pruebas\mobile-p0-cloud-20261028` | limpio; HEAD 74c46d6 en rama remota [sin reserva registrada] |

## ARCHIVAR_Y_RETIRAR (794)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 0,29 GB | PAQUETE_UNICO | `C:\Atlas\pruebas\multiempresa-prueba-humana-20261118\build` | paquete sin copia conocida [LIBERADA] |
| 0,29 GB | PAQUETE_UNICO | `C:\Atlas\pruebas\consolidacion-funcional-20261203\paquete` | paquete sin copia conocida [LIBERADA] |
| 0,29 GB | PAQUETE_UNICO | `C:\Atlas\pruebas\consolidacion-funcional-20261203\paquete-revision` | paquete sin copia conocida [LIBERADA] |
| 0,29 GB | PAQUETE_UNICO | `C:\Atlas\pruebas\consolidacion-funcional-20261203\paquete3` | paquete sin copia conocida [LIBERADA] |
| 0,29 GB | PAQUETE_UNICO | `C:\Atlas\pruebas\consolidacion-funcional-20261203\paquete2` | paquete sin copia conocida [LIBERADA] |
| 0,27 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-mbt-fechas-20261104\claude` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,19 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-chofer-operacional-20261028\despliegue` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,19 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\despliegue` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,16 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-observaciones-20261023\despliegue` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,12 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\revision-licencia-desktop-20261102` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ficha-vehiculos-20261110\instalacion` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-p0-20261110\instalacion` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-cierre-20261109\instalacion` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\expediente-2a-20261028\despliegue` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\licencia-mobile-20261029\despliegue` | evidencia/scripts inactivos 43 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-destino-final-20261028\despliegue` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-tarjeta-procesando-20261028\despliegue` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\despliegue` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\correccion-despliegue` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,11 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-comercial-20261209-112507` | respaldo de kit superado con contenido sin otra copia |
| 0,09 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v4\modelos` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,09 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v5\modelos` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,09 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v6\modelos` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,09 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\desktop-operativo-20261021\modelos` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,09 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\modelos-easyocr\model` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,09 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\operacion-local\modelos` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,08 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-tarjetas-20261026\despliegue` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,08 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-peso-20261026\despliegue` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,08 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-final-rigido-20261104\aislado` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,08 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-mbt-pdf-fecha-20261104\aislado` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,08 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\observacion-desktop-20261026\despliegue` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,08 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\envios-mobile-20261026\despliegue` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,08 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-documentos-vehiculos-20261104\aislado` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\b1-desktop-integracion-20261030` | 7 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\fichas-licencias-20261026\despliegue` | evidencia/scripts inactivos 46 días [sin reserva registrada] |
| 0,08 GB | PAQUETE_UNICO | `C:\Atlas\pruebas\p0-integral-20261127\paquetes` | paquete sin copia conocida [LIBERADA] |
| 0,08 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\fichas-base-20261026\despliegue` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\despliegue-documentos-vehiculos-20261104` | 17 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\despliegue-final-rigido-20261104` | 25 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\despliegue-mbt-pdf-fecha-20261104` | 17 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\despliegue-camion-rigido-20261104` | 15 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\observaciones-mayusculas-20261023\despliegue` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\expediente-plegado-20261102` | 2 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\documentos-vehiculares-desktop-20261102` | 2 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\licencia-sesion-desktop-20261102` | 2 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\b1-inline-integracion-20261102` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,05 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\auditoria-b1-20261027\respaldos` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-b1-chofer-operacional-20261028` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-b1-tarjetas-20261026` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-b1-peso-20261026` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-observacion-desktop-20261026` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-envios-mobile-20261026` | asar previo sin otra copia conocida |
| 0,04 GB | PAQUETE_UNICO | `C:\Atlas\pruebas\mbt-orden-exportacion-20261103-evidencia\paquete` | paquete sin copia conocida [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-final-rigido-20261104\paquete` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-p15-listados-20261130` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-p14-aprobaciones-20261130` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-p13-adicionales-20261130` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-p0-20261127-133053` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-b1-pdf-20261125` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-b1-visual-20261125` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-observacion-chofer-20261125` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-observaciones-mobile-20261125` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-fechas-territorial-20261125` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-polizas-coberturas-20261124` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-patentes-asignacion-20261117` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-revision-simple-20261116` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-descarte-20261116` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-ver-original-20261113` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-pendientes-chofer-20261113` | asar previo sin otra copia conocida |
| 0,04 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\despliegue-mbt-fechas-20261104` | 20 archivos en la raíz de la carpeta [LIBERADA] |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-licencia-clases-20261113` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-aceptacion-20261113` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-seguros-ficha-20261113` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-requisitos-20261113` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-fichas-fechas-20261112` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-revision-licencia-20261112` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-licencia-extraccion-20261112` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-licencia-formulario-20261112` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-ficha-vehiculos-20261110` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-p2-casa-20261110` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-b1-casa-20261109` | asar previo sin otra copia conocida |
| 0,04 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\descarte-revision-mobile-20261105` | 1 archivos en la raíz de la carpeta [LIBERADA] |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-diario-casa-20261106` | asar previo sin otra copia conocida |
| 0,04 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\integracion-fichas-20261102` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\descarte-revision-mobile-20261105\respaldo` | evidencia/scripts inactivos 36 días [LIBERADA] |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-mbt-fechas-20261104` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-documentos-vehiculos-20261104` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-mbt-orden-exportacion-20261103` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-mbt-pdf-fecha-20261104` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-vencimientos-automaticos-20261102` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-integracion-fichas-20261102` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-observaciones-mayusculas-20261023` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-vencimientos-vehiculos-20261102` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-anverso-licencia-20261102` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-b1-faltantes-agrupados-20261102` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-b1-campo-ancho-20261102` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-expediente-plegado-20261102` | asar previo sin otra copia conocida |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\licencia-dos-caras-20261030\despliegue` | evidencia/scripts inactivos 42 días [LIBERADA] |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-licencia-dos-caras-20261030` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-b1-faltantes-desktop-20261030` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-licencia-mobile-20261029` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-tarjetas-campos-ausentes-20261028` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-expediente-2a-20261028` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-b1-destino-operacional-20261028` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-b1-tarjeta-procesando-20261028` | asar previo sin otra copia conocida |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-errores-documentales-aza-20261028` | asar previo sin otra copia conocida |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ficha-vehiculos-20261110\validacion-candidato` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\revision-licencia-desktop-20261102\instalado` | evidencia/scripts inactivos 39 días [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\descarte-revision-mobile-20261105\paquete` | evidencia/scripts inactivos 36 días [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\documentos-vehiculares-desktop-20261102\paquete` | evidencia/scripts inactivos 39 días [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-mbt-fechas-20261104\paquete` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-documentos-vehiculos-20261104\paquete` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-mbt-pdf-fecha-20261104\instalado-despues` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-mbt-pdf-fecha-20261104\paquete` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-camion-rigido-20261104\paquete` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-mbt-pdf-fecha-20261104\instalado-antes` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-fichas-20261102\paquete` | evidencia/scripts inactivos 39 días [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ficha-desplegables-20261102\instalado` | evidencia/scripts inactivos 39 días [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\expediente-plegado-20261102\paquete` | evidencia/scripts inactivos 39 días [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\licencia-sesion-desktop-20261102\desktop-extraido` | evidencia/scripts inactivos 39 días [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\revision-licencia-desktop-20261102\paquete` | evidencia/scripts inactivos 39 días [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-inline-integracion-20261102\instalado` | evidencia/scripts inactivos 39 días [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-desktop-integracion-20261030\app` | evidencia/scripts inactivos 42 días [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\expediente-2a-20261028\instalado` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,03 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\auditoria-rapidocr-20261104-evidencia\copias` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,03 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ocr-material-mobile-20261106\evidencia` | evidencia/scripts inactivos 35 días [sin reserva registrada] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\revision-13-decisiones-20261027\evidencia` | evidencia/scripts inactivos 45 días [LIBERADA] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\tracto-rampla-20261023\catalogos_inicial` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\asignaciones-6-choferes-20261023\catalogos_inicial` | evidencia/scripts inactivos 49 días [sin reserva registrada] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\asignacion-rene-20261023\catalogos_inicial` | evidencia/scripts inactivos 49 días [sin reserva registrada] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-482995-20261023\catalogos_inicial` | evidencia/scripts inactivos 49 días [sin reserva registrada] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\resolucion-5-tarjetas-20261023\catalogos_inicial` | evidencia/scripts inactivos 49 días [sin reserva registrada] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\resolucion-jf9575-20261023\catalogos_inicial` | evidencia/scripts inactivos 49 días [sin reserva registrada] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-actual-482851-20261022\catalogos_privados` | evidencia/scripts inactivos 50 días [LIBERADA] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-foto-b15-20261022\catalogos_privados` | evidencia/scripts inactivos 50 días [LIBERADA] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rapidocr-3guias-20261021\catalogos_privados` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\regresion-dataset-555-v2\catalogos_privados` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\regresion-dataset-555\catalogos_privados` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\revision-482553\catalogos_privados` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\catalogos_privados` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\validacion-fechas-20261125\motor` | limpio y en remoto, pero con 2 entradas sin seguimiento (se archivan) [LIBERADA] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\etiquetas-sin-espacios-20261027\corpus` | evidencia/scripts inactivos 45 días [LIBERADA] |
| 0,02 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\ocr-manual-20261021` | 53 archivos en la raíz de la carpeta [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p03-atomicidad-b1-20261201\motor` | limpio y en remoto, pero con 1 entradas sin seguimiento (se archivan) [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\recuperar-nahuelnir-20261105\respaldo-20261105-174427` | evidencia/scripts inactivos 36 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\recuperar-nahuelnir-20261105\respaldo-20261105-174511` | evidencia/scripts inactivos 36 días [LIBERADA] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\identidad-483277-20261027` | 17 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\asignacion-canonica-admin-20261027\motor` | limpio y en remoto, pero con 1 entradas sin seguimiento (se archivan) [LIBERADA] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\regenerar-reporte-368327-20261103-evidencia` | 7 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\auditoria-publicacion-parcial-20261106` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\recuperar-material-20261026` | 10 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-destino-cierre-20261028\motor` | limpio y en remoto, pero con 3 entradas sin seguimiento (se archivan) [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\regresion-dataset-555\reportes` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\regresion-dataset-555-v2\reportes` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-destino-20261028\motor` | limpio y en remoto, pero con 2 entradas sin seguimiento (se archivan) [sin reserva registrada] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\destino-prefijo-20261104-evidencia` | 17 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-observaciones-20261023\base` | limpio y en remoto, pero con 1 entradas sin seguimiento (se archivan) [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\numero-guia-20261026\despliegue` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\auditoria-b1-20261027\fotos` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\observaciones-mayusculas-20261023\respaldo_produccion` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\reensayo-c1-c2-c3-20261027\antes_actual` | evidencia/scripts inactivos 45 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\convergencia-origen-20261027\actual_antes` | evidencia/scripts inactivos 45 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\tracto-rampla-20261023\actual_inicial` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\asignaciones-6-choferes-20261023\actual_inicial` | evidencia/scripts inactivos 49 días [sin reserva registrada] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\asignacion-rene-20261023\actual_inicial` | evidencia/scripts inactivos 49 días [sin reserva registrada] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\asignacion-vigente-20261023\actual_inicial` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-482995-20261023\actual_inicial` | evidencia/scripts inactivos 49 días [sin reserva registrada] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\observaciones-mayusculas-20261023\lab` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\observaciones-mayusculas-20261023\actual_inicial` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-operativa-20261023\actual_inicial` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\homologacion-patente-20261023\actual_previo` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\resolucion-jf9575-20261023\actual_inicial` | evidencia/scripts inactivos 49 días [sin reserva registrada] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\homologacion-patente-20261023\lab_sin_env` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\resolucion-5-tarjetas-20261023\actual_inicial` | evidencia/scripts inactivos 49 días [sin reserva registrada] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-operativa-20261023\estado_focal` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-operativa-20261023\respaldo_focal` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\reparacion-12-documentos-20261023\respaldo_previo` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\regenerar-reporte-368327-20261103-evidencia\reporte_vigente_antes` | evidencia/scripts inactivos 38 días [LIBERADA] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\rectificacion-483893-20261103-evidencia` | 9 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\regenerar-reporte-368092-20261103-evidencia\reporte_mobile_20261103_171640_181495` | evidencia/scripts inactivos 38 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\regenerar-reporte-368092-20261103-evidencia\reporte_revalidacion_20261103_165200_219192` | evidencia/scripts inactivos 38 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\envio-0f59c9c7-20261026\evidencia` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\folio-extraccion-20261027` | 27 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\entrega-duplicada-483490-20261028\rep-base` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\entrega-duplicada-483490-20261028\rep-rama` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-chofer-operacional-20261028\cmp-base` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-chofer-operacional-20261028\cmp-rama` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\cmp-a` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\cmp-b` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\fichas-licencias-20261026\respaldo_despliegue` | evidencia/scripts inactivos 46 días [sin reserva registrada] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\ors-20261026` | 11 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\fichas-base-20261026\respaldo_despliegue` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\b1-guias-no-encontradas-20261023` | 4 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\revalidar-transporte-focal-20261026` | 6 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\exclusion-local-20261106\evidencia` | evidencia/scripts inactivos 32 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\revision-13-decisiones-20261027\snapshot` | evidencia/scripts inactivos 45 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\guias-fijas-20261104-evidencia\despues` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\auditoria-ocr-independiente-20261027` | 10 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\recuperar-material-20261026\respaldo_produccion` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\revalidar-transporte-focal-20261026\respaldo_produccion_482908` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\tracto-rampla-20261023\despliegue` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\auditoria-tarjetas-actual-20261027` | 12 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\pendientes-20261026\respaldo_produccion` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\guias-fijas-20261104-evidencia` | 10 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\direcciones-20261026\despliegue` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\fecha-emision-integracion-evidencia-20261023\respaldo` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\homologacion-patente-20261023\despliegue` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\tarjetas-focal-casa-20261021\respaldo` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-exclusion-local-20261109\respaldo` | evidencia/scripts inactivos 32 días [LIBERADA] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\etiquetas-sin-espacios-20261027` | 22 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ors-20261026\respaldo_produccion` | evidencia/scripts inactivos 46 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\numero-guia-20261026\respaldo_produccion` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\documento-campos-casa-despliegue-20261022\respaldo` | evidencia/scripts inactivos 50 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\materiales-mobile-20261026\despliegue` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-revision-lectura-20261023\respaldo` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\distancias-20261027` | 6 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-rango-20261023\respaldo` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\asignacion-vigente-20261023\despliegue` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\revalidar-transporte-focal-20261026\despliegue` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\auditoria-fichas-patentes-20261027` | 7 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-orden-20261023\respaldo` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\recuperar-material-20261026\despliegue` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-stack\extraido` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\convergencia-c3-20261027` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\convergencia-c2-20261027` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-tarjetas-20261023\despliegue` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\despliegue-motor-ff2115e-casa-20261029` | 3 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\reparador-rapidocr-20261023\salida` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\recuperar-nahuelnir-20261105` | 4 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-exclusividad-20261026\despliegue` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\reparador-rapidocr-20261023\despliegue` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\destinos-confirmados-20261026` | 3 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\regresion-dataset-555-v2\operacion` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\regresion-dataset-555\operacion` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\destinos-confirmados-20261026\respaldo_produccion` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\fichas-base-20261026\respaldo_produccion` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\auditoria-asignaciones-20261023\copia` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\regresion-dataset-555\respaldos` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\regresion-dataset-555-v2\respaldos` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\homologacion-patente-20261023` | 17 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-actual-482851-20261022\entrada` | evidencia/scripts inactivos 50 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\tracto-rampla-20261023\evidencia` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\limpieza-historicos-20261109` | 27 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-desktop-integracion-20261030\perfil` | evidencia/scripts inactivos 42 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-p2-20261109\evidencia` | evidencia/scripts inactivos 32 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\tracto-rampla-20261023` | 7 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-foto-b15-20261022\entrada` | evidencia/scripts inactivos 50 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\auditoria-rapidocr-20261104-evidencia\recortes` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\progreso-manual-20261021\userData` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-mbt-fechas-20261104\perfil` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020\userData` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\operacion-local\userData` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v6\userData` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v2\userData` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v3\userData` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v4\userData` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\desktop-operativo-20261021\userData` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-arranque-rigido-20261104\userData` | evidencia/scripts inactivos 37 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\reconciliacion-operativa-20261023` | 6 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\convergencia-origen-20261027` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diario-registro-relaciones-20261106\evidencia` | evidencia/scripts inactivos 35 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-p0-20261110\evidencia` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-cierre-20261109\evidencia` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\diagnostico-stack` | 1 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v5\userData` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\arranque-handle-rigido-20261104\userData` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\fichas-base-20261026\perfil-preview` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-foto-b15-20261022\recortes` | evidencia/scripts inactivos 50 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\desktop-operativo-userData-20261021\GPUCache` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-actual-482851-20261022\recortes` | evidencia/scripts inactivos 50 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-diario-20261106\evidencia` | evidencia/scripts inactivos 35 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\reparador-rapidocr-20261023\imagenes` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\cloud-seguro-despliegue-20261104` | 3 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rapidocr-3guias-20261021\entrada` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\errores-aza-temuco-20261028\incidente-dataset` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\despliegue-mbt-pdf-fecha-20261104\pdf` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\entregas-espacios-ocr-20261103-evidencia` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\resolucion-5-tarjetas-20261023` | 8 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\envio-0f59c9c7-20261026\respaldo_produccion` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-exclusividad-20261026\respaldo_produccion_adicionales` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\seguro-d1-poblado\state` | evidencia/scripts inactivos 39 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\convergencia-c2-20261027\catalogos` | evidencia/scripts inactivos 45 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\convergencia-c3-20261027\catalogos` | evidencia/scripts inactivos 45 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\distancias-20261027\catalogos_prod` | evidencia/scripts inactivos 45 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cloud-seguro-d1-control\v3` | evidencia/scripts inactivos 39 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\desktop-operativo-userData-20261021\DawnGraphiteCache` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\desktop-operativo-userData-20261021\DawnWebGPUCache` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\b1-estado-revision-20261027` | 5 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\entregas-368327-20261103-evidencia` | 10 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\desktop-operativo-20261021\operacion` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\vehiculares-cloud-20261102-evidencia\respaldo` | evidencia/scripts inactivos 39 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\licencia-dos-caras-20261030\respaldo` | evidencia/scripts inactivos 42 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\reparacion-12-documentos-20261023` | 11 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\ventana-persistente-20261027` | 6 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\licencia-mobile-20261029\respaldo` | evidencia/scripts inactivos 43 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\imagenes` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\materiales-mobile-20261026\trazas` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\entrega-duplicada-483490-20261028\evidencia` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\fichas-base-20261026` | 7 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\direcciones-20261026` | 10 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\relevo-automatico-20261029\respaldo` | evidencia/scripts inactivos 43 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\mbt-orden-exportacion-20261103-evidencia` | 5 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\observacion-desktop-20261026\datos` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\reconciliacion-tarjetas-20261023\salida` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\progreso-manual-20261021\operacion` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\mbt-pdf-combinacion-visual-20261104\instalado-A5F89456` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\mbt-fechas-informe-emision-20261104\render-candidato` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\expediente-2a-20261028` | 5 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\relevo-automatico-20261029` | 5 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\mbt-pdf-fecha-viaje-20261104\evidencia` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\operacion-local\operacion` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\seguro-sin-asignacion-20261104` | 12 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\b1-observaciones-20261023` | 15 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\easyocr` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\consulta-seguro-20261104\dry-run` | evidencia/scripts inactivos 37 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cloud-seguro-despliegue-20261104\dry-run` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\numero-guia-20261026\trazas` | evidencia/scripts inactivos 46 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\ficha-vehiculos-20261110` | 4 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\captura-ventana-acotada-20261027\sesion-111354` | evidencia/scripts inactivos 45 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\desktop-operativo-20261021\reportes` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\mobile-seguro-carga-20261104` | 11 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\mbt-pdf-combinacion-visual-20261104` | 7 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\rapidocr-manual` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\auditoria-rapidocr-20261104-evidencia\replay` | evidencia/scripts inactivos 37 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ocr-manual-20261021\rapidocr` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\revision-482553\operacion` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v3\operacion` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\identidad-indura-20261104` | 26 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020\operacion` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v2\operacion` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-observaciones-20261023\instalado` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\errores-aza-temuco-20261028` | 14 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-observaciones-20261023\instalado-final` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-observaciones-20261023\desktop-base` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\desktop-operativo-20261021-evidencia` | 2 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\progreso-manual-20261021\evidencia` | evidencia/scripts inactivos 51 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-faltantes-agrupados-20261102-evidencia\capturas` | evidencia/scripts inactivos 39 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\tracto-rampla-20261023\trazas` | evidencia/scripts inactivos 49 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\numero-guia-20261026` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-campo-ancho-20261102-evidencia\capturas` | evidencia/scripts inactivos 39 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-actual-482851-20261022\salida` | evidencia/scripts inactivos 50 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\desktop-operativo-20261021` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v4\operacion` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v5\operacion` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v6\operacion` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\verificacion_cloud_post_pull_20261030` | 1 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\mbt-fechas-informe-emision-20261104` | 15 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\verificacion_cloud_20261030` | 1 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\verificacion_cloud_reinicio_operacion_20261030` | 1 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\cierre-20261020-v6` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\operacion-local` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\envio-0f59c9c7-20261026` | 9 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\fecha-emision-integracion-evidencia-20261023` | 10 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\desktop-operativo-20261021\entrada` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\asignacion-vigente-20261023` | 7 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\cierre-20261020-v4` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\cierre-20261020-v3` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\fecha-emision-compacta-20261023` | 5 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v4\entrada` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v5\entrada` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-20261020-v6\entrada` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\operacion-local\entrada` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\b1-rango-20261023` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-actual-482851-20261022\trazas` | evidencia/scripts inactivos 50 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\asignaciones-6-choferes-20261023` | 5 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\cierre-20261020-v2` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\cierre-20261020` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-foto-b15-20261022\trazas` | evidencia/scripts inactivos 50 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\licencia-sesion-desktop-20261102\motor-antes` | evidencia/scripts inactivos 39 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\auditoria-b1-lenguaje-20261027` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\aislar-cache-20261104` | 9 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\reensayo-c1-c2-c3-20261027` | 7 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\desktop-operativo-userData-20261021\Shared Dictionary` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\materiales-mobile-20261026` | 14 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\desktop-operativo-20261021\respaldos` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\documento-campos-casa-despliegue-20261022` | 5 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\fix-cache-fichas-20261104` | 6 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-p0-20261110\respaldo-codex-unificada` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\camion-rigido-fichas-20261104` | 3 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\desktop-operativo-userData-20261021\Network` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\cierre-focal-casa-20261021` | 22 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\ensayo-chofer-asignacion-20261102-evidencia` | 5 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\operacion-local\reportes` | evidencia/scripts inactivos 52 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\advertencia-material-ausente-20261106` | 3 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\mobile-observaciones-20261023` | 7 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-foto-b15-20261022\salida` | evidencia/scripts inactivos 50 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\aplicacion-focal-482740-483208-20261027` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\contaminacion-material-20261103-evidencia` | 9 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\b1-exclusividad-20261026` | 12 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\auditoria-rapidocr-20261104-evidencia` | 2 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\resolucion-475542-20261023` | 4 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\integracion-camion-rigido-20261104` | 7 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\exclusion-local-20261106\reevaluacion` | evidencia/scripts inactivos 32 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\revalidacion-destinos-20261102-evidencia` | 6 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\revision-482553\reportes` | evidencia/scripts inactivos 51 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-adicional-motivo-20261028\despliegue` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-adicionales-cierre-20261028\despliegue` | evidencia/scripts inactivos 44 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-consulta-adicionales-20261028\despliegue` | evidencia/scripts inactivos 44 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\resolucion-jf9575-20261023` | 4 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\folio-patrick-483315-20261028\despliegue` | evidencia/scripts inactivos 44 días [sin reserva registrada] |
| | | … 394 más en el JSON | |

## INFORMATIVO (2)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 51,35 GB | ARCHIVO_INSTANTANEAS | `D:\` | 36 instantáneas completas Atlas-respaldo-*: retención (7 diarias, 8 semanales, mensuales) requiere decisión humana |
| 1,12 GB | DRIVE_REPORTES | `G:\Mi unidad\Atlas\reportes\vigentes` | 134 publicaciones en G: ya podadas en la raíz de trabajo; las retira el Motor bajo turno (estado_confirmado no propaga borrados de reportes/respaldos) |

## CONSERVAR (3075)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 1,91 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\rutas-reales-confirmadas-20261211` | actividad hace 0.0 días (< 7): retención mínima |
| 1,62 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\despliegue-diario-casa-20261106` | reserva ACTIVA en COORDINACION.md |
| 1,20 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\aza-colina-488392-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,85 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-casa-consolidada-20261210` | actividad hace 0.9 días (< 7): retención mínima |
| 0,80 GB | CACHE | `C:\Users\corte\AppData\Local\npm-cache\_cacache` | caché bajo el umbral |
| 0,71 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-au5_vmw6` | modificado hace 1.8 días (< 2) |
| 0,68 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-7wielr92` | modificado hace 1.8 días (< 2) |
| 0,62 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\guia-483526-20261028` | reserva ACTIVA en COORDINACION.md |
| 0,50 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\alta-chofer-desktop-20261209` | actividad hace 1.9 días (< 7): retención mínima |
| 0,47 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\alta-vehiculo-desktop-20261209` | actividad hace 1.9 días (< 7): retención mínima |
| 0,41 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-lote-cache-20261210` | actividad hace 0.8 días (< 7): retención mínima |
| 0,40 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-desasignacion-casa-20261209` | actividad hace 0.9 días (< 7): retención mínima |
| 0,40 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\desasignacion-20261209` | actividad hace 1.7 días (< 7): retención mínima |
| 0,40 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-8kmb4p9s` | modificado hace 1.8 días (< 2) |
| 0,39 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\reextraccion-5-guias-20261027` | reserva ACTIVA en COORDINACION.md |
| 0,39 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-alta-vehiculo-casa-20261209` | actividad hace 1.9 días (< 7): retención mínima |
| 0,38 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\mbt-identidad-20261204` | actividad hace 6.7 días (< 7): retención mínima |
| 0,33 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-diario-503-20261202` | reserva ACTIVA en COORDINACION.md |
| 0,32 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-comunas-p1-6-4-20261202\fuente` | evidencia reciente (9 < 30 días) [LIBERADA] |
| 0,32 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\integracion-suspension-20261211` | actividad hace 0.1 días (< 7): retención mínima |
| 0,29 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\consolidacion-desktop-comercial-20261209` | actividad hace 2.1 días (< 7): retención mínima |
| 0,24 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\observaciones-mobile-20261125` | reserva ACTIVA en COORDINACION.md |
| 0,20 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\multiempresa-20261109` | reserva ACTIVA en COORDINACION.md |
| 0,19 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\compatibilidad-revision-20261116` | reserva ACTIVA en COORDINACION.md |
| 0,17 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\referencia-ingreso-aza-20261022` | reserva ACTIVA en COORDINACION.md |
| 0,17 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\mobile-sin-campos-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,17 GB | CLON_GIT | `C:\Atlas\pruebas\mobile-seguro-carga-20261104\paquete\Atlas-Mobile-Cloud` | HEAD b39e3bd sin respaldo en ninguna rama remota [LIBERADA] |
| 0,17 GB | CLON_GIT | `C:\Atlas\pruebas\seguro-sin-asignacion-20261104\paquete\Atlas-Mobile-Cloud` | HEAD b39e3bd sin respaldo en ninguna rama remota [LIBERADA] |
| 0,17 GB | WORKTREE | `C:\Atlas\pruebas\relevo-automatico-20261029\cloud` | HEAD e9b1e8b sin respaldo en ninguna rama remota [LIBERADA] |
| 0,16 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\polizas-coberturas-20261124` | reserva ACTIVA en COORDINACION.md |
| 0,16 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-_mnk0iep` | modificado hace 1.8 días (< 2) |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-licencia-clases-20261113\instalacion` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-pendientes-chofer-20261113\instalacion` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-aceptacion-20261113\instalacion` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-seguros-ficha-20261113\instalacion` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-requisitos-20261113\instalacion` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,14 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\destino-numeracion-pegada-20261116\previa` | evidencia reciente (24 < 30 días) [LIBERADA] |
| 0,13 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\cierre-conjunto-20261125` | reserva ACTIVA en COORDINACION.md |
| 0,12 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-p1-casa-20261127` | 13 archivos en la raíz de la carpeta [LIBERADA] |
| 0,12 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\patentes-asignacion-claude-20261117\desktop-instalacion` | evidencia reciente (24 < 30 días) [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ver-original-copia-20261113\instalacion` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\fichas-fechas-20261112\instalacion` | evidencia reciente (29 < 30 días) [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-revision-licencia-20261112\instalacion` | evidencia reciente (29 < 30 días) [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\licencia-extraccion-20261112\instalacion` | evidencia reciente (29 < 30 días) [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\licencia-formulario-20261112\instalacion` | evidencia reciente (29 < 30 días) [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\p0-integral-20261127\ext` | evidencia reciente (14 < 30 días) [LIBERADA] |
| 0,11 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-consolidada-material-suspension-20261211-104528` | respaldo de recuperación de la instalación vigente o en curso |
| 0,11 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-casa-consolidada-20261210-143836` | uno de los 3 respaldos de kit más recientes |
| 0,11 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-desasignacion-vehiculo-20261209-193035` | uno de los 3 respaldos de kit más recientes |
| 0,11 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\revisiones-duplicadas-destino-20261210` | actividad hace 0.9 días (< 7): retención mínima |
| 0,10 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\venv` | evidencia reciente (29 < 30 días) [sin reserva registrada] |
| 0,10 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\validacion-suspension-20261210` | actividad hace 0.7 días (< 7): retención mínima |
| 0,08 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\documentacion-vehiculos-20261110` | reserva ACTIVA en COORDINACION.md |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-p14-casa-20261130` | 11 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-p15-casa-20261130` | 11 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-p13-casa-20261130` | 11 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-descarte-20261116` | 12 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\tarjetas-revision-20261023` | reserva ACTIVA en COORDINACION.md |
| 0,08 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\casa-consolidada-20261203\instalacion` | evidencia reciente (8 < 30 días) [LIBERADA] |
| 0,08 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\asignacion-rigido-20261209` | actividad hace 1.8 días (< 7): retención mínima |
| 0,07 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\casa-mbt-identidad-20261204` | actividad hace 6.9 días (< 7): retención mínima |
| 0,07 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\casa-p1-ficha-materiales-20261204\instalacion` | evidencia reciente (7 < 30 días) [LIBERADA] |
| 0,07 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-casa-destinos-lote-20261210` | actividad hace 0.8 días (< 7): retención mínima |
| 0,07 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\expedientes-digitales-20261109` | reserva ACTIVA en COORDINACION.md |
| 0,06 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-reversion-recuperacion-20261204` | reserva ACTIVA en COORDINACION.md |
| 0,05 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\entregas-duplicadas-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,05 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-rr1wu5js` | modificado hace 1.8 días (< 2) |
| 0,05 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-p0-raices-casa-20261209` | actividad hace 1.9 días (< 7): retención mínima |
| 0,05 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\material-pegado-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\recuperacion-incremental-20261116\previa` | evidencia reciente (25 < 30 días) [LIBERADA] |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-compresion-20261204` | actividad hace 6.9 días (< 7): retención mínima |
| 0,04 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\b1-pdf-20261125` | 28 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-version-obligatoria-20261207` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\b1-simplificacion-visual-20261125` | 10 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-casa-consolidada-20261203` | uno de los 3 asar previos más recientes |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-fechas-20261125\instalacion` | evidencia reciente (16 < 30 días) [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-pdf-20261125\kit` | evidencia reciente (16 < 30 días) [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-simplificacion-visual-20261125\kit_oficina` | evidencia reciente (16 < 30 días) [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-fechas-20261125\kit_oficina` | evidencia reciente (16 < 30 días) [LIBERADA] |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\destinos-conocidos-20261124` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\p0-destino-b1-20261202\desktop-instalado` | evidencia reciente (9 < 30 días) [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\casa-consolidada-20261203\asar-instalado` | evidencia reciente (8 < 30 días) [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-pdf-20261125\paquete` | evidencia reciente (16 < 30 días) [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-simplificacion-visual-20261125\paquete` | evidencia reciente (16 < 30 días) [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\entregas-variantes-ocr-20261124\asar_instalado` | evidencia reciente (17 < 30 días) [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-descarte-20261116\paquete` | evidencia reciente (25 < 30 días) [LIBERADA] |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-origen-destino-confirmado-20261124` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | TEMPORAL | `C:\T\rt_asar` | modificado hace 0.7 días (< 2) |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-mbt-identidad-20261204` | uno de los 3 asar previos más recientes |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-p1-ficha-materiales-20261204` | uno de los 3 asar previos más recientes |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\auditoria-catalogo-destinos-20261118\foto` | evidencia reciente (23 < 30 días) [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\casa-consolidada-20261203\asar-candidato` | evidencia reciente (8 < 30 días) [LIBERADA] |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-compresion-incompleteread-20261204` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\tarjetas-huerfanas-reenvio-20261111` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\licencia-clases-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\identidad-admin-cloud-20261207` | actividad hace 2.1 días (< 7): retención mínima |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\consolidacion-casa-20261210` | actividad hace 0.8 días (< 7): retención mínima |
| 0,03 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\entregas-variantes-ocr-20261124\salidas` | evidencia reciente (17 < 30 días) [LIBERADA] |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\entregas-mismo-destino-20261106` | reserva ACTIVA en COORDINACION.md |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\ramplas-20261116` | reserva ACTIVA en COORDINACION.md |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\guias-fijas-20261104` | reserva ACTIVA en COORDINACION.md |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-b1-vista-previa-pull-20261207` | actividad hace 4.0 días (< 7): retención mínima |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-503-20261201` | reserva ACTIVA en COORDINACION.md |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-multiempresa-raices-20261209` | actividad hace 1.9 días (< 7): retención mínima |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-b1-consulta-pull-20261207` | actividad hace 4.0 días (< 7): retención mínima |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\resolucion-tarjetas-20261210` | actividad hace 0.1 días (< 7): retención mínima |
| 0,03 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-melipilla-10800-20261118\foto` | evidencia reciente (23 < 30 días) [LIBERADA] |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\kit-comercial-20261209` | actividad hace 2.0 días (< 7): retención mínima |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-rut-p1-2-4-20261201` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\atribucion-incidencias-20261210` | actividad hace 0.7 días (< 7): retención mínima |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\suspender-incidencias-20261210` | actividad hace 0.7 días (< 7): retención mínima |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\limpieza-casa-20261211` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-patentes-documentales-20261123` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-integracion-compresion-20261207` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\alta-empresa-guiada-20261207` | actividad hace 4.1 días (< 7): retención mínima |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\material-contaminado-20261103` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-tres-correcciones-20261120\post` | evidencia reciente (21 < 30 días) [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-compresion-realista-20261204` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-materiales-p1-2-2-20261201` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\material-desde-traza-20261103` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | TEMPORAL | `C:\T\aeg` | modificado hace 0.8 días (< 2) |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-cliente-guia-20261112` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\rdd_motor` | actividad hace 0.9 días (< 7): retención mínima |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-material-coma-20261112` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\rdd_control` | actividad hace 0.9 días (< 7): retención mínima |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\recuperacion-comunas-20261125` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\destinos-confirmados-coordenadas-20261125` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-adicionales-multiples-20261125\multiempresa` | HEAD 2cef4c7 sin respaldo en ninguna rama remota [LIBERADA] |
| 0,02 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\validacion-final-revision-20261112` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\vencimientos-automaticos-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\vencimientos-vehiculos-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\anverso-licencia-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\material-medida-pegada-20261103` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\descarte-desktop-20261116` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\diagnostico-direcciones-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\expediente-duplicados-20261124\motor` | cambios sin commit (4) [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\patentes-asignacion-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-planta-origen-20261124\motor` | cambios sin commit (3) [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\revision-guias-20261118` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\oficina-acumulada-20261204` | actividad hace 6.7 días (< 7): retención mínima |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\coherencia-comuna-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\revision-sin-folio-20261109\motor` | cambios sin commit (2) [LIBERADA] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\p0-rut-confirmado-20261204\informes` | evidencia reciente (7 < 30 días) [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-b1-consulta-20261207` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-b1-seguro-20261207` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\seguros-tipo-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\custodia-deteccion-20261109` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\alta-chofer-mobile-20261111\motor` | cambios sin commit (1) [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalador-seguro-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\observaciones-mobile-20261106\motor` | cambios sin commit (3) [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-b1-lectura-confirmada-20261207` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-actualizador-accesos-20261207` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\consolidacion-motor-operacional-20261207` | actividad hace 3.9 días (< 7): retención mínima |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-preparar-actualizador-20261204` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\destino-prefijo-20261104` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\integracion-registro-rotativo-20261105` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\folio-extraccion-20261027\motor` | cambios sin commit (3) [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\custodia-eventos-20261106\motor` | cambios sin commit (1) [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\relevo-pull-casa-20261105\motor` | HEAD 09beabf sin respaldo en ninguna rama remota [LIBERADA] |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\lote-correcciones-preview-base-20261120` | 68 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\lease-relevo-20261028` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-estado-revision-20261027\motor` | cambios sin commit (1) [LIBERADA] |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\descriptor-v2-20261120` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-consultas-flexibles-20261029` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\aceptacion-motor-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\requisitos-vehiculo-20261112` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\destino-ocr-corrupto-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\perfiles-documentales-20261118` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\integracion-revision-licencia-20261112` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\b1-filtros-20261027\motor` | cambios sin commit (2) [LIBERADA] |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\material-glosa-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\descarte-documental-motor-20261116` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\alta-mobile-cinco-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\expediente-digital-20261028` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\revision-mobile-unificada-20261110\motor` | cambios sin commit (3) [LIBERADA] |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\destino-residuo-etiqueta-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\entregas-368327-20261103` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\entregas-espacios-ocr-20261103` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\reportes-bajo-demanda-20261105` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\registro-relaciones-incremental-20261105` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\fecha-emision-integracion-20261023` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\consolidacion-material-tarjetas-20261211` | actividad hace 0.0 días (< 7): retención mínima |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\patentes-ocr-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\vehiculos-motor-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\confirmar-licencia-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\ocr-licencia-real-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\ocr-licencias-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\region-comuna-viajes-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-consultas-revisiones-cierre-20261029` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-g23wyr19` | modificado hace 1.8 días (< 2) |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\custodia-casa-20261126` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\licencia-confirmar-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\revision-mobile-desktop-d8f635b-20261112` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\auditoria-almacenamiento-20261211` | actividad hace 0.0 días (< 7): retención mínima |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\lote-correcciones-preview-base-20261120\atlas_core` | evidencia reciente (21 < 30 días) [sin reserva registrada] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-comunas-p1-6-1-20261201\base_reporte` | evidencia reciente (10 < 30 días) [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-comunas-p1-6-1-20261201\diagnostico_reporte` | evidencia reciente (10 < 30 días) [LIBERADA] |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\pendientes-chofer-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\lote-correcciones-preview-base-20261120\tests` | evidencia reciente (21 < 30 días) [sin reserva registrada] |
| 0,01 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-_onu9mu5` | modificado hace 1.8 días (< 2) |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-interfaz-p1-2-1-20261201` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261210_204541_ed4c180b1d49` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261210_204918_ccafd9763928` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261210_204540_8d44db04a591` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261209_181640_4427991acf85` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261207_195923_575e2a8f58d0` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261207_195923_578748d1e0e5` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261207_195319_c1725d1b46d1` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261207_195654_454fa77aef07` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261207_183714_090f8c268cb1` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261207_165337_772498fa7d72` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261207_173429_386e60c154fd` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261207_124841_d18634208a35` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261207_124841_7067a7d7d57f` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261204_171758_a2d4494cf88d` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261204_121708_3b9c2595c0e7` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261204_121707_c8520d7c0653` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261204_111505_88673cfc46c4` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261204_110932_f9711d018d84` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261203_202630_88a1537e5c60` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261203_185925_61e34e58951e` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261202_182101_efd172bc6b0b` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261202_175953_2816a07bd0a4` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261202_131511_06c5c060da70` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261201_160356_d236fae00c30` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261201_131450_4d72f43a258a` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261201_131202_d387008cf3ea` | referenciado por el registro operacional vigente |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\recuperacion-acelerada-20261117\previa` | evidencia reciente (24 < 30 días) [sin reserva registrada] |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261201_125721_18aab1373290` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261201_120328_ce947f59d306` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261201_120151_7d897171449a` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261201_115959_932e6bb2af18` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261201_114859_4f21e339c3f1` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261201_113945_6574fb0aaf0b` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261127_163431_bdef4a1bc524` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261127_102948_ccb09a1f08bb` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261127_102338_585902aafea5` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261127_100135_52cf1ca0e551` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261127_095329_2fabd652b147` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_213300_f458cc3a8858` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_222009_23a46d328263` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_214001_d52fdb4ca260` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_214256_7c4479efaebc` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_221734_b8d7819811bc` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_214818_704d2a3d5961` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_152656_c089b7654abb` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_152119_db566f7f2ad7` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_151631_1f77cea88622` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_144820_5bdcb9404a0c` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_140425_ee0b5a59cbef` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_134731_42f7dd6b3137` | referenciado por el registro operacional vigente |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\recuperacion-acelerada-20261117\respaldo-antes` | evidencia reciente (24 < 30 días) [sin reserva registrada] |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_130947_728e021f915b` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261126_131821_5bc264e6f6a9` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261125_163702_497e612a41b2` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261125_153125_a3ade887343c` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261125_131150_c64d349cc103` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261124_162714_3ac4a39821b3` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261124_160254_e2f6aa3853f8` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261124_160657_ee638c63bef0` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261124_154613_068f8828028c` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261124_151208_ad5a9b7873e8` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261123_192557_6529421ad29e` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261123_191845_98d4dd8da957` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261123_164041_e62db0b64c8d` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261123_163240_f26f34374c86` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261120_135147_b3a4b01afac2` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261120_134845_ed88ca225aef` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261120_122544_5401f16eb813` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261120_120131_b72324d1b1f0` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261120_115755_d02d8ec3511f` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261119_212922_633359b8b3a3` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261119_211658_6d5b0e7d53e9` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261119_211219_40206f42ce2e` | referenciado por el registro operacional vigente |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-refresco-mobile-20261211` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261118_194643_7636e8e00a4d` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261117_193007_4ead20ae7d25` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261117_194304_c0a1c1a47dbf` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261117_144919_3478c7bb951d` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261117_145210_d1c38a1c76a1` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261117_125732_71b57be69027` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261027_212810_6964a617cd54` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261027_211205_41c2d2f7bcb7` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261027_210214_ce4e6511f04b` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261027_205350_0f0b9a685942` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261027_204218_23a328cfe74b` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261027_200318_79d653dd3490` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_194720_c90005449785` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_194107_5cc3761013c8` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_193537_730e9aa79082` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_191930_0befa066262b` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_135544_1c7177ba9351` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_135220_f1c4523fa8c4` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_133251_ced3bbd1efa5` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_132637_a63cece37deb` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_132241_b95e52782341` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_125346_8a96b9fea567` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_131633_b28688ac8676` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_130838_f96d4c439e92` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_122839_c3583722e3bc` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_122244_a426e5ebeb00` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_120845_4225b3c77683` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261112_120332_fb607a481db6` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261111_190436_b4bc9f0742f0` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261111_140233_58dfa089755e` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261111_140729_87670bd7c04e` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_193332_0028410c00e3` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_162724_28387339590b` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_162400_8dc22f6fd48a` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_160353_f3622d089c70` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_160049_b55b9171d67c` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_155524_18fb05188ff1` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_155012_bc14a86d9fe4` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_153836_cda07340554a` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_153443_ec9c41bf8ebd` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_150523_3205360ff8e4` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_151100_fc910195d9bd` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_145438_b23f27eac85d` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_145001_8a09d0bd9522` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_144144_4198fa0ddcfd` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_143404_9d3960c93fc8` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_143912_8dbe001692a3` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_143639_9b3dc68bc87a` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_134039_c1de50370562` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261110_124351_6c3e89a6a9b6` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261109_190110_8f57ebf3157c` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261106_210656_04611e72c816` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261106_210346_966016bd0f52` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261106_205601_740429b9fe85` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261106_141049_4cde89fff976` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261106_132819_c46a1211e78c` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261106_125853_70125ecb2bae` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261105_210556_4afce8c26469` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_195906_7bac00d0fc36` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_195525_e1669d3bb554` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_194950_00764c9dabff` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_193902_408b5918cba0` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_193642_6c7c7096ff8e` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_192650_c4e015251e14` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_191422_3328662c51b5` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_190826_39f69a77ac96` | referenciado por el registro operacional vigente |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\fichas-chofer-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_145426_d78e3b0c022c` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_143602_d7633d306071` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_135847_ab09d6c69373` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_132357_b61e3d472696` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261104_124315_747119753adc` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261103_193858_79ac1bb20136` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261103_194341_d015f6251782` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261103_131415_dadaa032bb50` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261103_134203_87235ac56bb6` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261103_131159_c9e532660fb0` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261103_130900_0e7fe7e1c454` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261103_130600_95592cc98e44` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261103_123202_c4408cc64add` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261103_122800_b074e2aaf6bc` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261102_211819_249868fb2a6b` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261102_211539_e216f152e5ad` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261102_211400_40ba4b01b5cb` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261102_174856_985ea7a7d12a` | referenciado por el registro operacional vigente |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\recuperacion-acelerada-20261117\post` | evidencia reciente (24 < 30 días) [sin reserva registrada] |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261102_121039_8bd0cdf74e85` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261102_120653_a2ef2d4a772a` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_132740_e059012ee94f` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_132650_d0237ff8f2ce` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_131827_51924aa17aee` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261030_154729_9818cdf9f793` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_211228_338b6e98a141` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_211338_5b4f1a04a9ef` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_190220_b53c664c99ae` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_131803_8f6dc630515b` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_131712_4a49ca0e93a7` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_131600_0313d53573ba` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_131529_78fe9e5fc163` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_143123_7054c6388bea` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_131746_503436df86b6` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_131729_9e8a82933714` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_131655_062ea3099d7a` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_131636_1622041f79e5` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_131616_876e0ba699c3` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_131544_c72a85d3215c` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_131513_3a47810afa8a` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261027_213120_0399a60c8914` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261028_120958_33410e6ec1af` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261027_195925_29f649ee619f` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261027_165555_7fd8c02f1136` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261111_204556_35827540d4a9` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_225526_eff891b00d67` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_225504_3ac2cbe0d302` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_225449_5f1677b0fc89` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_225433_f4805e5ce8e5` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_225410_a3df25560afa` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_225348_2140c8b84cea` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_171711_6a1d966c24dd` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_171656_e8dd78c6b3fb` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_171625_d269821d57b3` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_171640_05b031a3577e` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_171726_15a9245bcda6` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_171756_4fd20701bd92` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_171741_a659db86f5ec` | referenciado por el registro operacional vigente |
| | | … 2675 más en el JSON | |
