# Recuperación remota de Desktop para CASA y OFICINA

16 de diciembre de 2026, 10:30 de Santiago · Verificación independiente de solo lectura

**Resultado favorable para las cuatro combinaciones de equipo y operación.** Tres ZIP físicos cubren el destino compartido y dos retornos diferentes. Los tres se descargaron completos y sus SHA-256 coinciden con Drive y con los valores de los instaladores publicados. Esta comprobación acredita la recuperación con la cuenta consultada. Quedan pendientes la compatibilidad con la compuerta y la validación por equipo.

## Archivos recuperados

Canal privado de Drive en Mi unidad/Atlas_plataforma/distribucion/desktop. La fecha de la distribución de OFICINA es el 16. El destino está en la carpeta del día 15.

| Uso | Carpeta | Archivo en Drive | Bytes | SHA-256 calculado |
|---|---|---|---:|---|
| Destino común | 2026-12-15 | [desktop-95d47b7-a9a0342e.zip](https://drive.google.com/file/d/1FnYpYd8_7r_dxXuHPhxIKdnftMvYPBZ_/view) | 8890842 | `e9cb52a7f44795d09b6b310b301f22700c21026e9cf7014141d81ebd2fedb042` |
| Retorno CASA | 2026-12-11 | [desktop-08f5c92-c4e48b9b.zip](https://drive.google.com/file/d/1oXdUYfhLVeJzLJL21ntvXMPghlQGJbG2/view) | 8890283 | `81f4d1ca82acd94bc18e1fc312e9208a87d5013bf50e509deb5889be229c4e84` |
| Retorno OFICINA | 2026-12-10 | [desktop-bc804ce-2a74d1fb.zip](https://drive.google.com/file/d/1KlvV72SnQM_s7DEgxVmDLaAtbzaPUIis/view) | 8872959 | `3634bf48d56968b503db5684704071aa8f3afb5ed21dd8260b89359afb56829f` |

| Uso | Motor del kit | Bytes de app.asar | SHA-256 de app.asar |
|---|---|---:|---|
| Destino común | 2dfb400c1322c0965b1ea2960d266814051e0843 | 39660907 | `a9a0342e340fdd5873f30b619022017412d7fdf77bbe1a92d132ef28c3695922` |
| Retorno CASA | 2aa84d7e5b298b2a65069157af157d8f965db73f | 39657531 | `c4e48b9b0113cbce735503a838ef83fbb656de8a3450edaefb21560b12c932fa` |
| Retorno OFICINA | 5e5bef1f659bbf931422c3aff906a0d27568a2db | 39650538 | `2a74d1fb555d9648ddade442dd701acd6fa76f9adf6c956806690268aff4852e` |

Los tres contienen el mismo puente `resources/app.asar.unpacked/src/consulta_python.py` de 3.932 bytes, SHA-256 `36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75`.

El [manifiesto de destino](https://drive.google.com/file/d/1ZCsimE9FARde6XmVsXx6JkzL0RN_FIO2/view) de 1.039 bytes tiene SHA-256 `03578f4849fe9008d3281317a3d0f3b02aac90c43e1d3cdc6bb3fba6cffa4dfe`, idéntico al archivo del kit de OFICINA en GitHub. Identifica Desktop 1.4.4, commit `95d47b748b43c536e1294a7344f815f501dee263`, el Motor de destino, el ID de Drive del ZIP y el commit del kit de CASA. Los tamaños y huellas del contenido coinciden.

## Procedencia y comparación

1. Se enumeraron las carpetas remotas y se consultaron los metadatos por ID. Se recuperaron los bytes originales con el conector de Drive y se calcularon en memoria las huellas del ZIP, del ASAR y del puente descomprimidos y del manifiesto. No se usaron copias preexistentes, instalaciones ni G: como evidencia.
2. En un repositorio Git vacío se recuperaron directamente desde GitHub las dos ramas de kit con fetch de profundidad uno, sin checkout ni ejecución. Se cotejaron las variables ZipHash y ZipRecHash, MotorNuevo y MotorViejo, AsarNuevo y AsarViejo, PyNuevo y PyViejo. En las cuatro combinaciones coinciden ZIP, ASAR y puente. Los SHA de Motor son referencias de los kits, no descargas de binarios de Motor.
3. [CASA](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/39f284caa74bddc876db1f8db7e7fbd4144063fe/scripts/migracion_p0/ruta_20261215/actualizar.ps1) en `kit/p0-ruta-20261215`, commit `39f284caa74bddc876db1f8db7e7fbd4144063fe`. [OFICINA](https://github.com/Atlas-Logistic/Proyecto-Atlas/blob/f15f7cd62010f82205ab568b0a8c2a51d9d320e4/scripts/migracion_p0/oficina_integral_20261216/actualizar.ps1) en `kit/oficina-p0-integral-20261215`, commit `f15f7cd62010f82205ab568b0a8c2a51d9d320e4`.

## Carencias antes de integrar

- La carpeta del 15 contiene el ZIP y `manifiesto-95d47b7-a9a0342e.json`. Falta el `manifiesto.json` ampliado que exige la compuerta propuesta en bd99381. El histórico carece de ramas, versión de entrega, nivel mínimo de custodia y fichas de ambos equipos con kits y retornos. En las carpetas del 10 y 11 se observaron solo ZIP. Las huellas de retorno se obtuvieron de los kits.
- El directorio central del ZIP de destino usa separadores Windows y contiene la entrada vacía `resources\app.asar.unpacked\`. Los retornos usan barras normales. Para comparar se normalizaron únicamente los nombres en memoria y se omitió esa entrada de directorio. No se alteró ningún byte del ZIP. El lector propuesto en bd99381 compara rutas literales con barra normal y solo descarta directorios terminados en esa barra. Rechazaría el destino certificado incluso con el manifiesto ampliado. Antes de integrar, probar la normalización segura de ambas variantes y rechazar duplicados, rutas absolutas o recorridos de directorios.
- La prueba usa el acceso del conector de Drive. No acredita permisos individuales, credenciales del publicador, ejecución del instalador, reversión efectiva ni estado productivo. Sin integración, publicación Cloud, instalación ni cambios en Drive. No se declara cierre definitivo de distribución.
