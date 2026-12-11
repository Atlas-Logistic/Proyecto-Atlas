# Plan de mantenimiento de almacenamiento — CASA — 2026-12-11T12:26:16

SIMULACIÓN. Huella `227d4e7babae`. No se eliminó ni trasladó nada.

Disco de archivo: conectado en D:\ (HDDRespaldo, serie 2C9D5761).

**Recuperable:** 0,33 GB (sin disco de archivo: 0,33 GB).

| Acción | Elementos | Tamaño |
|---|---:|---:|
| ELIMINAR | 539 | 0,33 GB |
| ARCHIVAR_Y_RETIRAR | 2 | 0,00 GB |
| CONSERVAR | 2517 | 23,29 GB |
| INFORMATIVO | 2 | 52,48 GB |

## Por clase

| Clase | Acción | Elementos | Tamaño |
|---|---|---:|---:|
| ARCHIVO_INSTANTANEAS | INFORMATIVO | 1 | 51,35 GB |
| ENTORNO_PRUEBA | CONSERVAR | 148 | 14,34 GB |
| EVIDENCIA_PRUEBA | CONSERVAR | 242 | 2,99 GB |
| TEMPORAL | CONSERVAR | 1622 | 2,09 GB |
| RESPALDO_OPERACIONAL | CONSERVAR | 355 | 1,36 GB |
| DRIVE_REPORTES | INFORMATIVO | 1 | 1,12 GB |
| CACHE | CONSERVAR | 1 | 0,80 GB |
| ARCHIVOS_SUELTOS | CONSERVAR | 110 | 0,56 GB |
| WORKTREE | CONSERVAR | 31 | 0,38 GB |
| CLON_GIT | CONSERVAR | 2 | 0,33 GB |
| RESPALDO_KIT | CONSERVAR | 3 | 0,33 GB |
| COPIA_PRIVADA_PRUEBA | ELIMINAR | 4 | 0,33 GB |
| RESPALDO_INSTALACION | CONSERVAR | 3 | 0,11 GB |
| TEMPORAL | ELIMINAR | 535 | 0,00 GB |
| EVIDENCIA_PRUEBA | ARCHIVAR_Y_RETIRAR | 2 | 0,00 GB |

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

## ELIMINAR (539)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 0,26 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\consolidacion-destinos-vista-clara-20261118\foto` | copia de datos privados en pruebas, inactiva 23 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-destino-final-20261028\copia-rama` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,03 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-destino-final-20261028\copia-base` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,01 GB | COPIA_PRIVADA_PRUEBA | `C:\Atlas\pruebas\b1-destino-final-20261028\copia` | copia de datos privados en pruebas, inactiva 44 días [LIBERADA]; no se archiva (privacidad): el original vive en la raíz operacional |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\tmp.ho1bCE0UDA` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\T\ac1864123451` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\tmp.G3rA4Ju2K1` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\T\ac1828477640` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\T\ac2033529115` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\T\ac2020736456` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\T\ac1286123118` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-5ZAoHg` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-BMOlQ6` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-g38iTu` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-HD6DQp` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-ZuVEmw` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-pXpP7I` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-7dzTji` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-9WwMPr` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-fieG0f` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-Bopzsu` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-FIHYs9` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-NXtBQC` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-grsZXE` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-nCwDQL` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-oZCgwY` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-qonDKu` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-smFWYh` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-z3lFHo` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-81pNkX` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-Lqulez` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-p2q3qO` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-NNYraT` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-eCDogN` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-mNUAur` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-oWjyHp` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-qnZcON` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-vaCTYh` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-1L1laO` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-3HEOVC` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-61KC1X` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-KKclLi` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-KeaLhz` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-MaOr47` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-SgOYWR` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-U6UApT` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-U7DYdK` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-YKfQpJ` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-ZEbPH0` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-afFy6s` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-iCeJ6K` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-jsdO51` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-lIwd0H` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-ov1tev` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-xItOk3` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vehiculos-xdpT3o` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-8gFfLS` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-IGeUtj` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-eSk8KY` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-3zajkP` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-P6kF54` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-kcgVWh` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-Um7sRT` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-iwaOil` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-wDiZLx` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-2ePMUq` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-gLyoSf` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-qlTWJb` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-1VquSr` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-QvpHlS` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-ztQ6rO` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-Ei6zcm` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-n6Ce3i` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-yjmgTZ` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-BjhOIG` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-HP32Zb` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-NyTHOh` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-dfzssV` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-fxT4wv` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-u7KAjy` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-ABsuzW` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-AX6cVO` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-NiUSpu` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-UJHmY5` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-Z5w4Dd` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-bxGJ4c` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-kXbvKI` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-pshjNw` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-rBwIdV` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-EDCmaJ` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-hD8RyO` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-uXNIxf` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-AXy5KS` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-EbQn6C` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-L1XV7A` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-RL2oKL` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-XPvhHG` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-Yk8Jft` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-eoou82` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-pNRJUr` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-x006Nc` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-PUrs84` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-m8sE7e` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-qpoPYw` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-sOk13z` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-tFwujm` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-uQ49pA` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-Uzc5vW` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-lsOMjP` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-s4Ilgm` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-M8yPpq` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-OefM2i` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-yIigkh` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-bVQMGv` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-hbNLpM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-uQwicg` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-2Froo4` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-pqKJH3` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-zhrDp9` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-7F4Rar` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-XGSEtk` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-YTvUWl` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-KJxdP2` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-MCODv9` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-hppLct` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-EG3jqj` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-TvK2jb` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-p4V8uT` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-9TUhKL` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-E88DSI` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-hrooo4` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-CRrbsc` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-TbjobK` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-Vy6pew` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-cKi1Bd` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-cvLmTb` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-iuAbym` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-oqtPWW` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-vdNgNr` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-zs71gK` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-4hGCmg` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-PbdrDi` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-anverso-uKcbEK` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-GEfzxj` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-T5G2KM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-Zpsptp` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-evid-adic-0sfCPR` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-evid-adic-Xc0RDM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-evid-adic-k1zrUo` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-Bk5uz0` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-El0TbG` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-Vph0Oy` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-KXPGPg` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-KbNBpM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-MWtU0q` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-OBNebt` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-Rzo3nf` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-ZqmHo8` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-1ZS40A` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-IF8ABw` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-hpDxTc` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-ifou69` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-rrPNGK` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-xSUlIT` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-AvEv2p` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-OQfMEx` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-Q6lxcO` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-SMffuv` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-lBnQld` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-licencia-mobile-moDqH5` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-H77GIV` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-ch5nGq` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-gqNBTE` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-5bLCOc` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-KFIFrf` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-emEBCD` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-QdhgDS` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-gPFpOo` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-s2hklS` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-2iEQ1e` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-6BlahK` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-F3eUrP` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-GHXf2A` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-JeETR0` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-KndRCo` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-NhUmra` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-UEsyZz` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-acwM26` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-gkK2ON` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-jL4yDG` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-lQm4ne` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-mbu7Wy` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-moE9iq` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-tvLVwT` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-9LXN5n` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-XT9c3A` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-mTpIVE` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-9GJbsv` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-UfBHR6` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-pdf-duF3zz` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-3sADZe` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-SPzJwp` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-src5Da` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-0JwDfx` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-JTyVUJ` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-guia-mobile-pdf-Vtfgmr` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-hTaMrM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-lqlQ3d` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-pTwJox` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-WkZVWf` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-dCObCk` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-vBTXek` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-catalogos-bHOLTC` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-catalogos-pX0p0r` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-catalogos-tnbp86` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-3MX33j` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-cWexar` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-venc-auto-j0KkzU` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-WUlL0Q` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-gyKj6i` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-j15ojv` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-G3cz8C` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-OcCQgW` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-WmjF0A` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-3pMlSa` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-EjyyDb` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-clasificacion-xnYDjZ` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-incidencias-3oQxb0` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-incidencias-6DLK5M` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-incidencias-kEXK4a` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-NjMthX` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-hfhOtA` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-w7YWqq` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-6bhGYo` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-C1HEmh` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-EI0vww` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-OxT2u7` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-RDsfJW` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-oFDBba` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-AY3LX8` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-WmyasN` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-xgkv1R` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-3pZoS8` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-LVMYUR` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-ljxlNM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\T\ac269603688` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obras-1Ox2Sj` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obras-Ku7qb9` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obras-ND0o5T` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obras-uUIfb4` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-DJKNyn` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-oV1FCj` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-rpsl3b` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-CKqKu4` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-PTg5Sj` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-awF2yo` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-4wJx3s` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-9IxVoA` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-hiB1dC` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-GjCbLC` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-Lx0BsN` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-uTnt8J` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-2ly3Wm` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-u4hrz8` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-wThbas` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-13oZHq` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-PqasOP` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-ySlnHX` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-cVq5Ve` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-rm5Yd7` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-stPRlf` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\T\ac876916827` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-1XCwEO` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-XDHDKQ` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-sLVEhP` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-Npf2RB` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-OP9i6J` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-PuyaIG` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-gQRwTL` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-nGUYh8` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-tnJLbU` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-6chZA2` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-GZasX8` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-tWJSPi` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-catalogos-resumen-1G13DI` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-catalogos-resumen-7nkYld` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-catalogos-resumen-JJqtX6` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-catalogos-resumen-MQRghU` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-catalogos-resumen-jFBn6t` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-catalogos-resumen-qbJK0b` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-7WPyyW` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-bW3CkE` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-cTYari` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-afBMiN` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-nouV8N` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-rnils6` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-1Fov4C` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-Jrn5qS` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-fichas-SUGZnm` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-eventos-canon-6eZGjo` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-eventos-canon-DHKeTv` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-eventos-canon-YLc6br` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-8WuakY` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-Fs2HMp` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-HfrcQ2` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-Pvkqmh` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-SIpimr` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-UZvgE0` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-YftrpG` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-ZKlFNP` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-aYJtuc` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-ca2UfM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-feQRZj` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-gSvZtG` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-lQ5SNT` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-qbHC8w` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-obs-prevalece-z18FcG` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-nota-manual-aEEYO3` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-nota-manual-g5Ql2e` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-nota-manual-nMYtGS` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-8pO43L` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-EV63BH` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-F19Lom` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-FFhEJh` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-FiRMTF` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-GAlWjM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-IM9V5E` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-KzJK9F` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-PWT7Cs` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-SIfYeF` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-aoyUsw` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-jreLCj` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-lqCqqM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-oFo711` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-ogAhJt` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-RVCgHs` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-Yruvh9` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-qH0bgA` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-config-legado-2qkNoQ` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-config-legado-Tj15Yv` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-config-legado-arJ0CY` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-catalogos-resumen-5Luw5a` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-catalogos-resumen-IP4Iwj` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-catalogos-resumen-YxNJfu` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-0FHs8d` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-RJHTlM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-uxDoRE` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-DXSvkb` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-ILB2ta` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-oCae9k` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-5C1xDo` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-8HijiY` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-i3fHPB` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-7AvsRN` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-ok9IHE` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-orient-pmCNKH` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-empresa-activa-1cwKcF` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-empresa-activa-b6UwKT` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-empresa-activa-nKL9BM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-3tUn6e` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-CxusMN` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-F22vGk` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-JROHBM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-NVXx4c` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-RdedHS` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-Zs2OQ9` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-d2nTzq` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-firma-vWg1RS` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-relectura-59JXzD` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-relectura-IaTlj7` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-relectura-MCGscF` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-RPH7uh` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-VRM5Lh` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-fjmRme` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-relectura-4QIz0H` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-relectura-G3hWQW` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-relectura-hJkEKg` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-QcIWmL` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-j9oVvg` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-utNtHM` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-00TwTe` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-4j2BH6` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-97wbI5` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-CsuIkY` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-Dhl05H` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-HjZb02` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-N6UvJk` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-NJAEtc` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-WVFex7` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-Y73eFz` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-cDMjHo` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-hM7TYu` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-knww1r` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-pNArhs` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\empresa-desktop-y8dARu` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-Sh4785` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-WjJq3w` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-estado-zpXr2a` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vistos-SUpCvN` | temporal inactivo 2 días |
| 0,00 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\atlas-vistos-gJB8di` | temporal inactivo 2 días |
| | | … 139 más en el JSON | |

## ARCHIVAR_Y_RETIRAR (2)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\p0-informe-20261203\base` | evidencia/scripts inactivos 9999 días [LIBERADA] |
| 0,00 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\p0-redundancia-correcciones-20261203\base` | evidencia/scripts inactivos 9999 días [LIBERADA] |

## INFORMATIVO (2)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 51,35 GB | ARCHIVO_INSTANTANEAS | `D:\` | 36 instantáneas completas Atlas-respaldo-*: retención (7 diarias, 8 semanales, mensuales) requiere decisión humana |
| 1,12 GB | DRIVE_REPORTES | `G:\Mi unidad\Atlas\reportes\vigentes` | 134 publicaciones en G: ya podadas en la raíz de trabajo; las retira el Motor bajo turno (estado_confirmado no propaga borrados de reportes/respaldos) |

## CONSERVAR (2517)

| Tamaño | Clase | Ruta | Motivo |
|---:|---|---|---|
| 1,91 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\rutas-reales-confirmadas-20261211` | actividad hace 0.1 días (< 7): retención mínima |
| 1,62 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\despliegue-diario-casa-20261106` | reserva ACTIVA en COORDINACION.md |
| 1,20 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\aza-colina-488392-20261117` | reserva ACTIVA en COORDINACION.md |
| 0,85 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-casa-consolidada-20261210` | actividad hace 0.9 días (< 7): retención mínima |
| 0,80 GB | CACHE | `C:\Users\corte\AppData\Local\npm-cache\_cacache` | caché bajo el umbral |
| 0,71 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-au5_vmw6` | modificado hace 1.9 días (< 2) |
| 0,68 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-7wielr92` | modificado hace 1.9 días (< 2) |
| 0,62 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\guia-483526-20261028` | reserva ACTIVA en COORDINACION.md |
| 0,50 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\alta-chofer-desktop-20261209` | actividad hace 1.9 días (< 7): retención mínima |
| 0,47 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\alta-vehiculo-desktop-20261209` | actividad hace 1.9 días (< 7): retención mínima |
| 0,41 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-lote-cache-20261210` | actividad hace 0.8 días (< 7): retención mínima |
| 0,40 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-desasignacion-casa-20261209` | actividad hace 0.9 días (< 7): retención mínima |
| 0,40 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\desasignacion-20261209` | actividad hace 1.7 días (< 7): retención mínima |
| 0,40 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-8kmb4p9s` | modificado hace 1.9 días (< 2) |
| 0,39 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\reextraccion-5-guias-20261027` | reserva ACTIVA en COORDINACION.md |
| 0,39 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\instalacion-alta-vehiculo-casa-20261209` | actividad hace 1.9 días (< 7): retención mínima |
| 0,38 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\mbt-identidad-20261204` | actividad hace 6.8 días (< 7): retención mínima |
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
| 0,16 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-_mnk0iep` | modificado hace 1.9 días (< 2) |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-licencia-clases-20261113\instalacion` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-pendientes-chofer-20261113\instalacion` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-aceptacion-20261113\instalacion` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-seguros-ficha-20261113\instalacion` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,15 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\instalacion-requisitos-20261113\instalacion` | evidencia reciente (28 < 30 días) [LIBERADA] |
| 0,14 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\destino-numeracion-pegada-20261116\previa` | evidencia reciente (25 < 30 días) [LIBERADA] |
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
| 0,05 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-rr1wu5js` | modificado hace 1.9 días (< 2) |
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
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\limpieza-casa-20261211` | reserva ACTIVA en COORDINACION.md |
| 0,02 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\suspender-incidencias-20261210` | actividad hace 0.7 días (< 7): retención mínima |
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
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\consolidacion-material-tarjetas-20261211` | actividad hace 0.1 días (< 7): retención mínima |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\patentes-ocr-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\vehiculos-motor-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\confirmar-licencia-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\ocr-licencia-real-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\ocr-licencias-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\region-comuna-viajes-20261102` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\b1-consultas-revisiones-cierre-20261029` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-g23wyr19` | modificado hace 1.9 días (< 2) |
| 0,01 GB | ARCHIVOS_SUELTOS | `C:\Atlas\pruebas\custodia-casa-20261126` | 8 archivos en la raíz de la carpeta [LIBERADA] |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\licencia-confirmar-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\revision-mobile-desktop-d8f635b-20261112` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\auditoria-almacenamiento-20261211` | actividad hace 0.1 días (< 7): retención mínima |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\lote-correcciones-preview-base-20261120\atlas_core` | evidencia reciente (21 < 30 días) [sin reserva registrada] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-comunas-p1-6-1-20261201\base_reporte` | evidencia reciente (10 < 30 días) [LIBERADA] |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\b1-comunas-p1-6-1-20261201\diagnostico_reporte` | evidencia reciente (10 < 30 días) [LIBERADA] |
| 0,01 GB | ENTORNO_PRUEBA | `C:\Atlas\pruebas\pendientes-chofer-20261113` | reserva ACTIVA en COORDINACION.md |
| 0,01 GB | EVIDENCIA_PRUEBA | `C:\Atlas\pruebas\lote-correcciones-preview-base-20261120\tests` | evidencia reciente (21 < 30 días) [sin reserva registrada] |
| 0,01 GB | TEMPORAL | `C:\Users\corte\AppData\Local\Temp\pip-unpack-_onu9mu5` | modificado hace 1.9 días (< 2) |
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
| | | … 2117 más en el JSON | |
