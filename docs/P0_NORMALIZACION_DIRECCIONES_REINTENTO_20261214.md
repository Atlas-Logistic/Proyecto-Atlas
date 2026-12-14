# P0 — Normalización de direcciones en el reintento de rutas (14/12/2026)

## Defectos

1. **Coma dentro del nombre de la calle (guía 463990).** El destino confirmado del catálogo
   `a0ea1553` se llama «AV, CENTRAL 8260» (Lo Espejo). Hay 13 sitios del Motor que tomaban la
   calle con `direccion.split(",", 1)[0]`, y el más importante es `IndiceIdentidadDestinos._calle`.
   Con ese corte la calle quedaba en «AV», sin número, y el registro salía del índice de identidad.
   El reintento no encontraba el punto confirmado. Por eso geocodificaba, y el resultado caía en el
   número 6762, a unos 830 m del real. Como quedaba disperso, la guía no se recuperaba.
2. **Sufijo SANTIAGO.** El reintento pasaba `direccion_geocodificable()`, que quita «SANTIAGO» y la
   comuna, tanto a la búsqueda en el catálogo como al geocodificador. Un destino humano como «CERRO
   SAN LUIS 9890 B SANTIAGO» no encontraba entonces su registro en el catálogo.

## Corrección (causa general, sin excepciones por guía)

- `catalogo_destinos.calle_de_direccion_catalogo()` es la única regla para sacar la calle de una
  dirección del catálogo:
  - Si el primer segmento ya tiene número, se devuelve tal cual, como antes.
  - Si no tiene número, se unen los segmentos hasta el primero que sí lo tenga: «AV, CENTRAL 8260»
    da «AV CENTRAL 8260».
  - Si lo que va antes del número es solo una comuna (comprobado con `comunas_en_sufijo` oficial),
    se toma únicamente el segmento con número.
  - `_clave_fisica_destino` y todos los sitios que cortaban en la coma usan ahora esta regla.
  - No se tocaron: las etiquetas del proveedor (destino_entrega, nominatim) ni la comparación de
    textos documentales en revalidacion.
- `calcular_ruta_operacional(..., texto_geocodificable=...)`:
  - Busca primero en el catálogo con la dirección vigente completa.
  - Solo si no la encuentra, prueba con el texto recortado.
  - El geocodificador sigue recibiendo el texto recortado.
- `_candidato` del reintento se abstiene si cualquiera de los dos textos es ambiguo. Así, los
  destinos pendientes de decisión humana, como SANTA ISABEL 585, quedan intactos.

## Impacto sobre el catálogo real (solo lectura)

De 165 destinos, solo 2 cambian de calle: «AV, CENTRAL 8260» (Lo Espejo) y «AV. FORESTAL, MANZANA 1
1014, CORONEL». Ninguna de las 2 plantas cambia.

## Validación

- Pruebas nuevas en `tests/test_normalizacion_direccion_catalogo.py`:
  - casos de la regla y equivalencia de clave física;
  - índice con comuna y otro número;
  - ambigüedad por punto lejano;
  - catálogo antes que geocodificador;
  - reintento de 463990 y 484834 con el ledger intacto.
- Pruebas de `tests/test_reintento_rutas_pendientes_p0.py` (ajustadas).
- Regresión amplia base e05dd60 contra la corrección: mismo conjunto de fallos previos.
- Datos reales aislados: dos copias idénticas de CASA, proveedor real, sin token Cloud y
  `ATLAS_DATA_DIR` vacío. Se ejecutó una pasada oficial `reintentar_rutas_pendientes` sobre cada
  copia:

| | base e05dd60 | corrección |
|---|---|---|
| Guías cambiadas | 0 | 1 (463990 → 29,7775 km, punto -33.522351, -70.697333 del catálogo) |
| Guías sin km | 62 | 61 |
| Viajes cambiados | 0 | 1 (REQUIERE_REVISION → CONFIRMADO, 29,7775 km) |
| Tarjetas pendientes | 18 | 17 (sale 463990 DESTINO_NO_RESUELTO) |
| Ledger humano | 753 → 753 | 753 → 753 |
| Catálogo | intacto | intacto |
| Raíz real | intacta (hash) | intacta (hash) |

  En ambas copias siguen fallando las mismas guías, todas pendientes de decisión humana o de
  dirección: 464699, 464746, 464653, 472541, 485038 y 488503. SANTA ISABEL 585 se sigue absteniendo.
  El resultado de 463990 coincide con 474172 (29,78 km), que va al mismo punto INE.
