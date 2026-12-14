# Plan de mantenimiento de almacenamiento — CASA — 2026-12-14T16:42:04

SIMULACIÓN. Huella `b658f3494484`. No se eliminó ni trasladó nada.

Disco de archivo: conectado en D:\ (HDDRespaldo, serie 2C9D5761).

**Recuperable:** 4,43 GB (sin disco de archivo: 2,67 GB).

| Acción | Elementos | Tamaño |
|---|---:|---:|
| ELIMINAR | 1638 | 2,46 GB |
| RETIRAR_WORKTREE | 12 | 0,22 GB |
| ARCHIVAR_Y_RETIRAR | 74 | 1,76 GB |
| CONSERVAR | 919 | 19,56 GB |
| INFORMATIVO | 2 | 52,62 GB |

## Por clase

| Clase | Acción | Elementos | Tamaño |
|---|---|---:|---:|
| ARCHIVO_INSTANTANEAS | INFORMATIVO | 1 | 51,35 GB |
| ENTORNO_PRUEBA | CONSERVAR | 146 | 14,23 GB |
| TEMPORAL | ELIMINAR | 1626 | 2,09 GB |
| EVIDENCIA_PRUEBA | CONSERVAR | 202 | 1,61 GB |
| RESPALDO_OPERACIONAL | CONSERVAR | 433 | 1,45 GB |
| EVIDENCIA_PRUEBA | ARCHIVAR_Y_RETIRAR | 49 | 1,45 GB |
| DRIVE_REPORTES | INFORMATIVO | 1 | 1,26 GB |
| CACHE | CONSERVAR | 1 | 0,80 GB |
| ARCHIVOS_SUELTOS | CONSERVAR | 92 | 0,54 GB |
| WORKTREE | CONSERVAR | 33 | 0,38 GB |
| CLON_GIT | CONSERVAR | 2 | 0,33 GB |
| RESPALDO_KIT | ELIMINAR | 3 | 0,33 GB |
| PAQUETE_UNICO | ARCHIVAR_Y_RETIRAR | 1 | 0,29 GB |
| WORKTREE | RETIRAR_WORKTREE | 12 | 0,22 GB |
| RESPALDO_INSTALACION | CONSERVAR | 3 | 0,11 GB |
| RESPALDO_KIT | CONSERVAR | 4 | 0,11 GB |
| COPIA_PRIVADA_PRUEBA | ELIMINAR | 7 | 0,03 GB |
| ARCHIVOS_SUELTOS | ARCHIVAR_Y_RETIRAR | 22 | 0,02 GB |
| ENTORNO_SINTETICO | ELIMINAR | 1 | 0,00 GB |
| RESPALDO_KIT | ARCHIVAR_Y_RETIRAR | 2 | 0,00 GB |
| TEMPORAL | CONSERVAR | 3 | 0,00 GB |
| CARPETA_VACIA | ELIMINAR | 1 | 0,00 GB |

## Protecciones fijas

- `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar`: instalación Desktop vigente
- `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.unpacked`: instalación Desktop vigente
- `C:\Users\corte\AppData\Local\Atlas\respaldo-consolidada-rutas-20261211-154641\original-504a0387.asar`: recuperación del kit actualizacion_consolidada_rutas_20261211.json (INSTALADA)
- `C:\Users\corte\AppData\Local\Atlas\respaldo-consolidada-rutas-20261211-154641\original-consulta_python-36b58bd4.py`: recuperación del kit actualizacion_consolidada_rutas_20261211.json (INSTALADA)
- `C:\Users\corte\AppData\Local\Atlas\respaldo-consolidada-rutas-20261211-154641\recuperacion-e9632bc\resources\app.asar`: recuperación del kit actualizacion_consolidada_rutas_20261211.json (INSTALADA)
- `C:\Users\corte\AppData\Local\Atlas\respaldo-consolidada-rutas-20261211-154641\recuperacion-e9632bc\resources\app.asar.unpacked\src\consulta_python.py`: recuperación del kit actualizacion_consolidada_rutas_20261211.json (INSTALADA)
- `C:\Users\corte\AppData\Local\Atlas\respaldo-retencion-reportes-20261214-135146`: recuperación del kit actualizacion_retencion_reportes_20261214.json (INSTALADA)
- `C:\AtlasTrabajo\Atlas`: raíz de trabajo operacional (salvo respaldos de acciones archivados)
- `G:\Mi unidad\Atlas`: raíz publicada (Drive): sólo la modifica el Motor bajo turno
- `C:\Users\corte\AppData\Local\Atlas\cache`: custodia local y diarios pendientes (incluido 9145)
- `C:\Users\corte\AppData\Local\Atlas\acceso`: credenciales y cuentas recordadas
- `C:\Users\corte\AppData\Local\Atlas\runtime`: runtimes OCR (PaddleOCR es el proveedor por defecto)
- `C:\Atlas\Proyecto-Atlas`: Motor instalado

## ELIMINAR (1638)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 0,71 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-au5_vmw6` | temporal inactivo 5 días |
| 0,68 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-7wielr92` | temporal inactivo 5 días |
| 0,40 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-8kmb4p9s` | temporal inactivo 5 días |
| 0,16 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-_mnk0iep` | temporal inactivo 5 días |
| 0,11 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-consolidada-material-suspension-20261211-104528` | respaldo de kit superado; su asar existe en desktop-bc804ce-2a74d1fb.zip, desktop-e9632bc-504a0387.zip |
| 0,11 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-casa-consolidada-20261210-143836` | respaldo de kit superado; su asar existe en desktop-bc804ce-2a74d1fb.zip, desktop-ec50547-2e7e35fb.zip |
| 0,11 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-desasignacion-vehiculo-20261209-193035` | respaldo de kit superado; su asar existe en desktop-ec50547-2e7e35fb.zip, desktop-f197df9-2a22180b.zip |
| 0,05 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-rr1wu5js` | temporal inactivo 5 días |
| 0,04 GB | TEMPORAL | `C:\T\rt_asar` | temporal inactivo 4 días |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\mbt-identidad-20261204\p0` | copia de datos privados en pruebas, inactiva 10 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,02 GB | TEMPORAL | `C:\T\aeg` | temporal inactivo 4 días |
| 0,01 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-g23wyr19` | temporal inactivo 5 días |
| 0,01 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-_onu9mu5` | temporal inactivo 5 días |
| 0,00 GB | ENTORNO_SINTETICO | `C:\Atlas\pruebas\b1-comunas-p1-6-2-20261202\electron-sintetico` | entorno sintético autocontenido (marca SOLO_DATOS_SINTETICOS) [LIBERADA]; regenerable por su arnés |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-mm5s2nea` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-tgh17kq2` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-znmitlcp` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-za10b_u_` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\T\da` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\tmp.7IMUPCfQtR` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\tmp.h9FnZPZUua` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\tmp.6uYZwJGVfY` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\tmp.mLrGDMjYU9` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-zvxx7c2_` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-o30il8vl` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-y6zy33va` | temporal inactivo 5 días |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\alta-chofer-mobile-20261207\mundo-alta` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\alta-chofer-mobile-20261207\mundo` | copia de datos privados en pruebas, inactiva 7 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-compresion-20261204\worker-anterior` | copia de datos privados en pruebas, inactiva 10 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-compresion-20261204\ensayo3` | copia de datos privados en pruebas, inactiva 10 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-compresion-20261204\ensayo2` | copia de datos privados en pruebas, inactiva 10 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\p0-compresion-20261204\ensayo` | copia de datos privados en pruebas, inactiva 10 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\tmp.GcZ2516Dlu` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\tmp.BOvT4FCaIh` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\tmp.cJk88YDcxL` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\tmp.nfCQyhF9mi` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\tmp.FTJA3qiQeH` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-1x1s7F` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-6cuV4N` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-7rrJHM` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-BSddTM` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-KleNGP` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-MeavMu` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-Zn08sQ` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-oxTqfl` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-pxXE84` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-r4x4jm` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-uD4SRw` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-2KR51g` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-3HvNEN` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-Ho3lFJ` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-LTtTJh` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-NS0BLU` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-R6dnLa` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-RSDobp` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-VseZwH` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-heA4C5` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-qtwcnw` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-sK1Qgs` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-3Nq36d` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-QWC3fF` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-YG8jPZ` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-ggK9M4` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-jxwqf5` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-sLxAeD` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-0kRfav` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-1VklwJ` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-1XG6fE` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-3aN8zg` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-6DqtPQ` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-74koIY` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-8Oyaxu` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-9AI57C` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-AIEGR8` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-C9YyRL` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-Dnsn63` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-MqBe0z` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-PaJesh` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-PkdEUb` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-QIF5B9` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-QvJWow` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-TAD3cI` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-Tol8eu` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-VxvNLM` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-XG9gVv` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-XmclJV` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-Y96ASn` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-YCGbGj` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-bZW3dA` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-gr9Hvf` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-hUnH1g` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-hq2ivo` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-iX9Msr` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-ntU3CI` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-pTmE4l` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-u0ppus` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-ua6fvt` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-xHyjoc` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-8oItRo` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-Iyde8q` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-VcNvxC` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-Yeu6S8` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-aA0pAW` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-aNL9OC` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-aqyyUr` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-b6Zn5N` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-hzeaAR` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-iU1xHo` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-l7Ikot` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-72UyPV` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-8v3rFt` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-9kv0x6` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-Bb7B7f` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-BhFgA6` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-G2Adit` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-Kb9ntq` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-L50bgt` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-MEF2nn` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-UkQUOi` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-X4TQgu` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-diPJ04` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-eia6gV` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-elDjJl` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-j7j8cA` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-jrF94n` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-kFlKCa` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-ltowAD` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-oujaat` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-s31wxM` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-vHJKe6` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-wns9hS` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-0Be4IV` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-2wzGvh` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-36UOuK` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-4Dm8ui` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-4Ipvuu` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-92e8uf` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-9VhoWc` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-AngAs6` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-AsrNWH` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-B2yZFc` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-BFfln9` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-BSk2UM` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-BveWp3` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-Cklfrl` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-DRy1qD` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-FrTmxK` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-GIZQ2j` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-HHFWEx` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-ICpTWe` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-J1qso4` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-Krx6ys` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-L39mkB` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-LQQ8TP` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-M07AYJ` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-MRoIE3` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-N55uXG` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-NXi31m` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-OusmVb` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-P8dXwD` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-Pe536P` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-PnW9K5` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-Q8m85z` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-QMGDMc` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-R00dRW` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-T5YYcr` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-W8ElHE` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-ZfEYMy` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-ZjowTM` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-aAQX5t` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-aO1XdH` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-bMDQy4` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-bN2I3s` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-ctn3M8` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-dXwBPE` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-f5i2fB` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-fp00k3` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-gwJTTD` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-hktuAx` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-kt1fJ2` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-lhVgCe` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-oLXqTB` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-oRCPyA` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-p0CCEI` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-qck40A` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-qxKWrl` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-qyx5zB` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-rGH8Pp` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-s3uSfJ` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-sb1zVo` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-tItnhn` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-ts9F6u` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-ui96YG` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-vxJwmv` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-w5xSc0` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-xzAg8p` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-yJtM1b` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-4e1iQ4` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-5xL9ZX` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-AtdVof` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-NkVPkj` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-ToEt1p` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-bHF8aA` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-hI3mqu` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-lxppFB` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-oeHRcs` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-oqIIZt` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-pokzWb` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-Ewrd8n` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-JKdo6W` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-RdSFJO` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-XBzBUK` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-dRK7qh` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-qbfONy` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-1R3qck` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-516yHY` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-EUIMir` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-HYWRee` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-LCS16j` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-SsaaYF` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-VP7SVX` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-WRdCYE` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-eZyjp6` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-esYXRG` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-itotTs` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-0qB2RJ` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-23OcFm` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-AkZLJS` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-EhTtw3` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-HmHL9I` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-JNEG2B` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-SoYHr5` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-erTGih` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-o8JrCs` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-s7b1yv` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-uH8EV6` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-8XQKxv` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-AMMRt8` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-AwIU7c` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-IjY7eL` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-In9ipc` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-ToEwRO` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-VGIfj4` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-WKz5va` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-gfyZvc` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-ukpPmT` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-xAP9ko` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-B0UGYl` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-EvbVXv` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-FUZUFY` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-QjsMYC` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-XgI8dq` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-b7Zvig` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-gOtInV` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-mBYYdu` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-uBaBK0` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-vXv2Hz` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-zMcHZq` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-2oagKJ` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-5uBuHm` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-7FanfK` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-9dnMYx` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-AI86jy` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-ALV8dS` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-FSrqNs` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-IN2lRt` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-JXzfda` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-MYPp7M` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-Rb82G6` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-UxtXjv` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-esQHlt` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-hFCDjo` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-hNT6eK` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-iD1Ewq` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-ijrPoT` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-knGRbA` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-rthSTs` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-sCbnz4` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-vK1i7T` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-yBjqsd` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-0PeAYe` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-2PrUjW` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-9T1Q6z` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-AqPvAv` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-G4PbiU` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-Hqfwp9` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-IWCcOc` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-IseTlv` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-K4iffa` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-KXfTMV` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-KtunAe` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-L6NYuV` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-MmUcKB` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-MpLJQA` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-OnBXnF` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-S8z1yK` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-TpP8yc` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-TzHdnl` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-Wnk1yb` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-WtkMyJ` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-cmYJGJ` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-emLsB8` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-f9NhJ5` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-kAcO2K` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-oDAjZl` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-qEUOJO` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-qs1kQR` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-rkJcmN` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-uvCrnW` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-wCjkHs` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-woaChF` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-y1MkQK` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-yQYuKV` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-3EPfBg` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-FuNfYN` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-IEKG8G` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-JcdqtN` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-L6ckGR` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-OdG38M` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-OumVLd` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-UQlBIJ` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-rygIlE` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-wpunx1` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-xbNVtw` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-3ErHKa` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-5zmwnV` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-A953TM` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-I3izNr` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-I6LNWo` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-MNUwj6` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-PC19m7` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-T2TYY3` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-TdqZkX` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-To085N` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-cI6Q7W` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-iyzAdo` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-jfuXUY` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-jyRKUh` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-nIeeRw` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-ofLX5I` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-rZXIcZ` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-uMK9n3` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-1c8e8f` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-39544a` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-3bc5j8` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-60uPNC` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-N7fneO` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-NXjX2W` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-WAuojT` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-X0KRgl` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-X8fJLW` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-cdzfNt` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-lK9hEW` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-yAEPJw` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-7rFuR1` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-C4vLdY` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-FjcMJl` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-LSswLG` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-QvytqZ` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-SS1vAW` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-UYkCKX` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-X3tM50` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-eDZMIt` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-iYEpCk` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-zV7Ysy` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-G5kekN` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-GlWKDx` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-VG1X9Q` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-ZgkTzo` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-aGCPmZ` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-eWaRQo` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-gn3yIt` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-kQpp2N` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-mo0SHD` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-nC1MyS` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-r3Nlt4` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-H06olC` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-JbG0yQ` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-V0NShU` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-X6abEH` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-Y7MPnA` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-ZvMDWS` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-aHLuu5` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-m6mci1` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-qpRZ4t` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-uBCwK0` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-z60sxj` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-3kDLup` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-5ri3Ux` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-Cv24dt` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-GqcYvS` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-OtSQts` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-S0MCrK` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-mt9Nhi` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-nTnA7f` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-oqvQeP` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-rXDMct` | temporal inactivo 4 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-sLEsRj` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-0OhLJU` | temporal inactivo 5 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-368rti` | temporal inactivo 5 días |
| | | … 1238 más en el JSON | |

## RETIRAR_WORKTREE (12)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 0,04 GB | WORKTREE | `C:\Atlas\pruebas\mbt-identidad-20261204\motor` | limpio; HEAD bf8012c en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-b1-vista-previa-pull-20261207\motor` | limpio; HEAD fbd12df en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-b1-consulta-pull-20261207\motor` | limpio; HEAD 7891de0 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-compresion-20261204\motor` | limpio; HEAD d910d97 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\alta-empresa-guiada-20261207\motor` | limpio; HEAD 079517d en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\p0-compresion-20261204\base` | limpio; HEAD dcb6dbd en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\oficina-acumulada-20261204\motor` | limpio; HEAD 6f745f1 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\mbt-identidad-20261204\kit-oficina` | limpio; HEAD d9a4d07 en rama remota [LIBERADA] |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\consolidacion-motor-operacional-20261207\motor` | limpio; HEAD 63fee6e en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\p0-b1-vista-previa-pull-20261207\desktop` | limpio; HEAD 2d9b1ad en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\p0-b1-consulta-pull-20261207\desktop` | limpio; HEAD a9005a4 en rama remota [LIBERADA] |
| 0,01 GB | WORKTREE | `C:\Atlas\pruebas\mbt-identidad-20261204\desktop` | limpio; HEAD 73ecef4 en rama remota [LIBERADA] |

## ARCHIVAR_Y_RETIRAR (74)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 0,29 GB | PAQUETE_UNICO | `C:\Atlas\pruebas\mbt-identidad-20261204\paquete` | paquete sin copia conocida [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-licencia-clases-20261113\instalacion` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-pendientes-chofer-20261113\instalacion` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-aceptacion-20261113\instalacion` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-seguros-ficha-20261113\instalacion` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-requisitos-20261113\instalacion` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\ver-original-copia-20261113\instalacion` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\fichas-fechas-20261112\instalacion` | evidencia/scripts inactivos 32 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-revision-licencia-20261112\instalacion` | evidencia/scripts inactivos 32 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\licencia-extraccion-20261112\instalacion` | evidencia/scripts inactivos 32 días [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\licencia-formulario-20261112\instalacion` | evidencia/scripts inactivos 32 días [LIBERADA] |
| 0,10 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\revision-mobile-motor-fcb5820-20261112\venv` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,02 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\validacion-final-revision-20261112` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\validacion-final-revision-20261112\desktop` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\lr\base-f41a13a` | evidencia/scripts inactivos 32 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\requisitos-desktop-20261112` | 19 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\licencia-formulario-20261112\respaldo-codex` | evidencia/scripts inactivos 32 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\aceptacion-desktop-20261113` | 5 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\ver-original-copia-20261113` | 6 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\fichas-fechas-20261112` | 10 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\licencia-formulario-20261112` | 6 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\material-traza-mobile-20261111` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\b1-folio-marcador-20261111` | 6 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\aceptacion-desktop-20261113\capturas` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,00 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-normalizacion-direcciones-20261214-111915` | respaldo de kit superado con contenido sin otra copia |
| 0,00 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-destinos-duplicados-20261211-202137` | respaldo de kit superado con contenido sin otra copia |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\integracion-tarjetas-huerfanas-20261112` | 3 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-p0-20261111\evidencia` | evidencia/scripts inactivos 33 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\integracion-b1-cliente-material-20261112` | 2 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\integracion-material-20261111` | 6 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\aceptacion-desktop-20261113\electron` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\requisitos-vehiculo-cierre-20261112` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-tarjetas-huerfanas-20261112\instalacion` | evidencia/scripts inactivos 32 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-b1-cliente-material-20261112\instalacion` | evidencia/scripts inactivos 32 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-folio-marcador-20261111\instalacion` | evidencia/scripts inactivos 33 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-material-20261111\instalacion` | evidencia/scripts inactivos 33 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-p0-20261111\instalacion` | evidencia/scripts inactivos 33 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-2YH4tW\respaldos` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-KPASS1\respaldos` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-qrVRev\respaldos` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-zauqMf\respaldos` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-owV18c\respaldos` | evidencia/scripts inactivos 31 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-2YH4tW\fichas_digitales` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-KPASS1\fichas_digitales` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-qrVRev\fichas_digitales` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-zauqMf\fichas_digitales` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-owV18c\fichas_digitales` | evidencia/scripts inactivos 31 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-2YH4tW\catalogos_privados` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-GvB9zw\catalogos_privados` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-KPASS1\catalogos_privados` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-owV18c\catalogos_privados` | evidencia/scripts inactivos 31 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-qrVRev\catalogos_privados` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-zauqMf\catalogos_privados` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-licencia-clases-20261113` | 1 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-aceptacion-20261113` | 1 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-GvB9zw\respaldos` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\licencia-extraccion-20261112` | 1 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\recuperar-material-8484553-20261111` | 4 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-seguros-ficha-20261113` | 1 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-requisitos-20261113` | 1 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-GvB9zw\fichas_digitales` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-revision-licencia-20261112` | 1 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\integracion-p0-20261111` | 1 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-pendientes-chofer-20261113` | 1 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\validacion-final-revision-20261112\guardia` | evidencia/scripts inactivos 31 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-p0-20261111\.pytest_cache` | evidencia/scripts inactivos 33 días [LIBERADA] |
| 0,00 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\alta-chofer-mobile-20261111` | 2 archivos en la raíz de la carpeta [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-2YH4tW\operacion` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-GvB9zw\operacion` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-KPASS1\operacion` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-owV18c\operacion` | evidencia/scripts inactivos 31 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-qrVRev\operacion` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\rv-zauqMf\operacion` | evidencia/scripts inactivos 32 días [sin reserva registrada] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\validacion-final-revision-20261112\perfil` | evidencia/scripts inactivos 31 días [LIBERADA] |

## INFORMATIVO (2)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 51,35 GB | ARCHIVO_INSTANTANEAS | `D:\` | 36 instantáneas completas Atlas-respaldo-*: retención (7 diarias, 8 semanales, mensuales) requiere decisión humana |
| 1,26 GB | DRIVE_REPORTES | `G:\Mi unidad\Atlas\reportes\vigentes` | 150 publicaciones en G: ya podadas en la raíz de trabajo; las retira el Motor bajo turno (estado_confirmado no propaga borrados de reportes/respaldos) |

## CONSERVAR (919)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 1,89 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\rutas-reales-confirmadas-20261211` | actividad hace 3.2 días (< 7): retención mínima |
| 1,62 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\despliegue-diario-casa-20261106` | reserva ACTIVA en COORDINACION.md |
| 1,20 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\aza-colina-488392-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,85 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-casa-consolidada-20261210` | actividad hace 4.1 días (< 7): retención mínima |
| 0,80 GB | CACHE | `C:\Users\corte\AppData\Local\npm-cache\_cacache` | caché bajo el umbral |
| 0,62 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\guia-483526-20261028` | reserva ACTIVA en COORDINACION.md |
| 0,50 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\alta-chofer-desktop-20261209` | actividad hace 5.1 días (< 7): retención mínima |
| 0,47 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\alta-vehiculo-desktop-20261209` | actividad hace 5.1 días (< 7): retención mínima |
| 0,41 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-lote-cache-20261210` | actividad hace 4.0 días (< 7): retención mínima |
| 0,40 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-desasignacion-casa-20261209` | actividad hace 4.1 días (< 7): retención mínima |
| 0,40 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\desasignacion-20261209` | actividad hace 4.9 días (< 7): retención mínima |
| 0,39 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\reextraccion-5-guias-20261027` | reserva ACTIVA en COORDINACION.md |
| 0,39 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-alta-vehiculo-casa-20261209` | actividad hace 5.1 días (< 7): retención mínima |
| 0,35 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\acceso-integral-desktop-20261214` | actividad hace 0.2 días (< 7): retención mínima |
| 0,33 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-diario-503-20261202` | reserva ACTIVA en COORDINACION.md |
| 0,32 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-comunas-p1-6-4-20261202\fuente` | evidencia reciente (12 < 30 días) [LIBERADA] |
| 0,32 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\integracion-suspension-20261211` | actividad hace 3.3 días (< 7): retención mínima |
| 0,29 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\consolidacion-desktop-comercial-20261209` | actividad hace 5.3 días (< 7): retención mínima |
| 0,24 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\observaciones-mobile-20261125` | reserva ACTIVA en COORDINACION.md |
| 0,20 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\multiempresa-20261109` | reserva ACTIVA en COORDINACION.md |
| 0,19 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\compatibilidad-revision-20261116` | reserva ACTIVA en COORDINACION.md |
| 0,17 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\referencia-ingreso-aza-20261022` | reserva ACTIVA en COORDINACION.md |
| 0,17 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\resolucion-tarjetas-rutas-20261214` | actividad hace 0.3 días (< 7): retención mínima |
| 0,17 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\mobile-sin-campos-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,17 GB | CLON_GIT | `C:\Atlas\pruebas\mobile-seguro-carga-20261104\paquete\Atlas-Mobile-Cloud` | HEAD b39e3bd sin respaldo en ninguna rama remota [LIBERADA] |
| 0,17 GB | CLON_GIT | `C:\Atlas\pruebas\seguro-sin-asignacion-20261104\paquete\Atlas-Mobile-Cloud` | HEAD b39e3bd sin respaldo en ninguna rama remota [LIBERADA] |
| 0,17 GB | WORKTREE | `C:\Atlas\pruebas\relevo-automatico-20261029\cloud` | HEAD e9b1e8b sin respaldo en ninguna rama remota [LIBERADA] |
| 0,16 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\polizas-coberturas-20261124` | reserva ACTIVA en COORDINACION.md |
| 0,14 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\destino-numeracion-pegada-20261116\previa` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,13 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\cierre-conjunto-20261125` | reserva ACTIVA en COORDINACION.md |
| 0,12 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-p1-casa-20261127` | 13 archivos en la raíz de la carpeta [LIBERADA] |
| 0,12 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\patentes-asignacion-claude-20261117\desktop-instalacion` | evidencia reciente (27 < 30 días) [LIBERADA] |
| 0,11 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\p0-integral-20261127\ext` | evidencia reciente (17 < 30 días) [LIBERADA] |
| 0,11 GB | RESPALDO_KIT | `C:\Users\corte\AppData\Local\Atlas\respaldo-consolidada-rutas-20261211-154641` | respaldo de recuperación de la instalación vigente o en curso |
| 0,11 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\revisiones-duplicadas-destino-20261210` | actividad hace 4.1 días (< 7): retención mínima |
| 0,10 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\validacion-suspension-20261210` | actividad hace 3.9 días (< 7): retención mínima |
| 0,08 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\documentacion-vehiculos-20261110` | reserva ACTIVA en COORDINACION.md |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-p14-casa-20261130` | 11 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-p15-casa-20261130` | 11 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-p13-casa-20261130` | 11 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\instalacion-descarte-20261116` | 12 archivos en la raíz de la carpeta [LIBERADA] |
| 0,08 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\tarjetas-revision-20261023` | reserva ACTIVA en COORDINACION.md |
| 0,08 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\casa-consolidada-20261203\instalacion` | evidencia reciente (11 < 30 días) [LIBERADA] |
| 0,08 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\asignacion-rigido-20261209` | actividad hace 5.0 días (< 7): retención mínima |
| 0,07 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\casa-mbt-identidad-20261204\instalacion` | evidencia reciente (10 < 30 días) [LIBERADA] |
| 0,07 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\casa-p1-ficha-materiales-20261204\instalacion` | evidencia reciente (10 < 30 días) [LIBERADA] |
| 0,07 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-casa-destinos-lote-20261210` | actividad hace 4.0 días (< 7): retención mínima |
| 0,07 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\expedientes-digitales-20261109` | reserva ACTIVA en COORDINACION.md |
| 0,06 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-reversion-recuperacion-20261204` | reserva ACTIVA en COORDINACION.md |
| 0,05 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\entregas-duplicadas-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,05 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-p0-raices-casa-20261209` | actividad hace 5.1 días (< 7): retención mínima |
| 0,05 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\material-pegado-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\recuperacion-incremental-20261116\previa` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,04 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\b1-pdf-20261125` | 28 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-version-obligatoria-20261207` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\b1-simplificacion-visual-20261125` | 10 archivos en la raíz de la carpeta [sin reserva registrada] |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-casa-consolidada-20261203` | uno de los 3 asar previos más recientes |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-fechas-20261125\instalacion` | evidencia reciente (19 < 30 días) [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-pdf-20261125\kit` | evidencia reciente (19 < 30 días) [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-simplificacion-visual-20261125\kit_oficina` | evidencia reciente (19 < 30 días) [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\cierre-fechas-20261125\kit_oficina` | evidencia reciente (19 < 30 días) [LIBERADA] |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\destinos-conocidos-20261124` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\p0-destino-b1-20261202\desktop-instalado` | evidencia reciente (12 < 30 días) [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\casa-consolidada-20261203\asar-instalado` | evidencia reciente (11 < 30 días) [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-pdf-20261125\paquete` | evidencia reciente (19 < 30 días) [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-simplificacion-visual-20261125\paquete` | evidencia reciente (19 < 30 días) [sin reserva registrada] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\entregas-variantes-ocr-20261124\asar_instalado` | evidencia reciente (20 < 30 días) [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-descarte-20261116\paquete` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-origen-destino-confirmado-20261124` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-mbt-identidad-20261204` | uno de los 3 asar previos más recientes |
| 0,04 GB | RESPALDO_INSTALACION | `C:\Users\corte\AppData\Local\Programs\Atlas Viajes\resources\app.asar.antes-p1-ficha-materiales-20261204` | uno de los 3 asar previos más recientes |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\auditoria-catalogo-destinos-20261118\foto` | evidencia reciente (26 < 30 días) [LIBERADA] |
| 0,04 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\casa-consolidada-20261203\asar-candidato` | evidencia reciente (11 < 30 días) [LIBERADA] |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-compresion-incompleteread-20261204` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\tarjetas-huerfanas-reenvio-20261111` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\licencia-clases-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,04 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\identidad-admin-cloud-20261207` | actividad hace 5.3 días (< 7): retención mínima |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\consolidacion-casa-20261210` | actividad hace 4.0 días (< 7): retención mínima |
| 0,03 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\entregas-variantes-ocr-20261124\salidas` | evidencia reciente (20 < 30 días) [LIBERADA] |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\entregas-mismo-destino-20261106` | reserva ACTIVA en COORDINACION.md |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\ramplas-20261116` | reserva ACTIVA en COORDINACION.md |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\guias-fijas-20261104` | reserva ACTIVA en COORDINACION.md |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-503-20261201` | reserva ACTIVA en COORDINACION.md |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-multiempresa-raices-20261209` | actividad hace 5.1 días (< 7): retención mínima |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\resolucion-tarjetas-20261210` | actividad hace 3.3 días (< 7): retención mínima |
| 0,03 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\diagnostico-melipilla-10800-20261118\foto` | evidencia reciente (26 < 30 días) [LIBERADA] |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\kit-comercial-20261209` | actividad hace 5.2 días (< 7): retención mínima |
| 0,03 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-rut-p1-2-4-20261201` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\atribucion-incidencias-20261210` | actividad hace 3.9 días (< 7): retención mínima |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\suspender-incidencias-20261210` | actividad hace 3.9 días (< 7): retención mínima |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-patentes-documentales-20261123` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-integracion-compresion-20261207` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\material-contaminado-20261103` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\integracion-tres-correcciones-20261120\post` | evidencia reciente (24 < 30 días) [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-compresion-realista-20261204` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-materiales-p1-2-2-20261201` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\material-desde-traza-20261103` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-cliente-guia-20261112` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\rdd_motor` | actividad hace 4.1 días (< 7): retención mínima |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-material-coma-20261112` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\rdd_control` | actividad hace 4.1 días (< 7): retención mínima |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\recuperacion-comunas-20261125` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\destinos-confirmados-coordenadas-20261125` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-adicionales-multiples-20261125\multiempresa` | HEAD 2cef4c7 sin respaldo en ninguna rama remota [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\vencimientos-automaticos-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\vencimientos-vehiculos-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\activacion-almacenamiento-20261214` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\anverso-licencia-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\material-medida-pegada-20261103` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\descarte-desktop-20261116` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\diagnostico-direcciones-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\expediente-duplicados-20261124\motor` | cambios sin commit (4) [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\patentes-asignacion-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\b1-planta-origen-20261124\motor` | cambios sin commit (3) [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\revision-guias-20261118` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\coherencia-comuna-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\revision-sin-folio-20261109\motor` | cambios sin commit (2) [LIBERADA] |
| 0,02 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\p0-rut-confirmado-20261204\informes` | evidencia reciente (10 < 30 días) [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-b1-consulta-20261207` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-b1-seguro-20261207` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\seguros-tipo-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\custodia-deteccion-20261109` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\alta-chofer-mobile-20261111\motor` | cambios sin commit (1) [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalador-seguro-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | WORKTREE | `C:\Atlas\pruebas\observaciones-mobile-20261106\motor` | cambios sin commit (3) [LIBERADA] |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-b1-lectura-confirmada-20261207` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\p0-actualizador-accesos-20261207` | reserva ACTIVA en COORDINACION.md |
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
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\consolidacion-material-tarjetas-20261211` | actividad hace 3.2 días (< 7): retención mínima |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\patentes-ocr-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\vehiculos-motor-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\confirmar-licencia-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\ocr-licencia-real-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\ocr-licencias-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\region-comuna-viajes-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-consultas-revisiones-cierre-20261029` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\custodia-casa-20261126` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\licencia-confirmar-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\revision-mobile-desktop-d8f635b-20261112` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\auditoria-almacenamiento-20261211` | actividad hace 3.2 días (< 7): retención mínima |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\lote-correcciones-preview-base-20261120\atlas_core` | evidencia reciente (24 < 30 días) [sin reserva registrada] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-comunas-p1-6-1-20261201\base_reporte` | evidencia reciente (13 < 30 días) [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-comunas-p1-6-1-20261201\diagnostico_reporte` | evidencia reciente (13 < 30 días) [LIBERADA] |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\pendientes-chofer-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\lote-correcciones-preview-base-20261120\tests` | evidencia reciente (24 < 30 días) [sin reserva registrada] |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-interfaz-p1-2-1-20261201` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261214_140750_f215d892ec95` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261214_140751_c117b452f5f8` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261214_140746_112722ff26c7` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261214_140748_f7017cde412a` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261214_140747_57315f018826` | referenciado por el registro operacional vigente |
| 0,01 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261214_140749_08476df3612a` | referenciado por el registro operacional vigente |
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
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\recuperacion-acelerada-20261117\previa` | evidencia reciente (27 < 30 días) [sin reserva registrada] |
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
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\recuperacion-acelerada-20261117\respaldo-antes` | evidencia reciente (27 < 30 días) [sin reserva registrada] |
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
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\recuperacion-acelerada-20261117\post` | evidencia reciente (27 < 30 días) [sin reserva registrada] |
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
| 0,00 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\limpieza-casa-20261211` | actividad hace 3.2 días (< 7): retención mínima |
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
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_171818_2c7bd10b2219` | referenciado por el registro operacional vigente |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\m0-release-desktop-20261118\copia-pruebas-componentes` | evidencia reciente (26 < 30 días) [LIBERADA] |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_164931_4119bdf0c906` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161634_00d8a1cb779d` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161559_96c02102c152` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161617_5e4849d3c68c` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161543_2f3eb73176c1` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161528_11d4db0a8f78` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161513_1699ce1087dd` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161457_010b817250ff` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161404_4117b7dec319` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161437_710088c7259a` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161348_28dedbe4fbca` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161420_a2aa1003189e` | referenciado por el registro operacional vigente |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\m0-release-desktop-20261118\copia-base-c048716` | evidencia reciente (26 < 30 días) [LIBERADA] |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161313_6c47a98a30b7` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161255_f712916bfabb` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161238_933f107bd93c` | referenciado por el registro operacional vigente |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161222_c6f4445c325b` | referenciado por el registro operacional vigente |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\m0-release-desktop-20261118\copia-variante-componentes` | evidencia reciente (26 < 30 días) [LIBERADA] |
| 0,00 GB | RESPALDO_OPERACIONAL | `C:\AtlasTrabajo\Atlas\respaldos\acciones_operacionales\20261023_161203_50fdff9d3fd1` | referenciado por el registro operacional vigente |
| | | … 519 más en el JSON | |
