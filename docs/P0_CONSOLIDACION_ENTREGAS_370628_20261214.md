# P0 — Consolidación de la ruta del viaje 0000370628 (14/12/2026)

## Caso

El transporte AZA 0000370628 del 16/11 lleva dos guías, 484834 y 484835: chofer LUIS REYES, tracto
KN5439, cliente TORRES OCARANZA LTDA (RUT 50.234.350-5). Cada guía tiene su propia ruta calculada
de 7,4191 km, pero el viaje quedaba sin km y el reporte mostraba dos entregas.

## Evidencia de que es una sola entrega

Los kilómetros no se usan como evidencia. La evidencia es esta:

| | 484834 | 484835 |
|---|---|---|
| DESPACHAR A impreso | CERRO SAN LUIS 9890 B SANTIAGO QUILICURA | CERRO SAN LUIS 9890 B SANTIAGO |
| Cliente | RUT 50.234.350-5, cód. destinatario 0002001291 | igual |
| Obra impresa | TORRES OCARANZA LTDA QUILICURA | TORRES OCARANZA LTDA QUILICU (campo cortado) |
| Decisión humana | 546 (Javier, 16/11): destino «CERRO SAN LUIS 9890 B SANTIAGO», QUILICURA; 746 (B1, 14/12): «CERRO SAN LUIS 9890», punto -33.330986, -70.725284 | 547 (Javier, 16/11): confirma la relación obra/destino del catálogo: obra canónica «TORRES OCARANZA LTDA QUILICURA» con alias documental «…QUILICU», destino confirmado 47abd2a9 «CERRO SAN LUIS 9890 B SANTIAGO» (-33.330986, -70.725284) |

## Causa

En el viaje conviven dos agrupaciones. Las dos separaban estas guías por motivos distintos.

1. **Agrupación para la ruta del viaje (`Viaje._entregas_para_ruta`).**
   - Por diseño (868a416, 17/11) descarta la identidad de catálogo confirmada, para que esa
     identidad no cambie rutas.
   - Al descartarla completa, también se perdía la obra canónica confirmada por Javier, y el
     alias cortado «…QUILICU» contradecía a la obra «…QUILICURA» de la hermana.
   - El destino no era el problema: el texto de 484835 ya es compatible con el destino humano de
     484834 por la regla documental vigente (`_documento_compatible_con_destino_confirmado`).
   - Con dos entregas, `_calcular_bloque_routing` vacía los km del viaje.
2. **Presentación de entregas (`entregas._destino_compatible`).**
   - Una guía con identidad de catálogo frente a otra con destino humano solo coincidían con
     igualdad textual exacta: «CERRO SAN LUIS 9890 B SANTIAGO» frente a «CERRO SAN LUIS 9890».
   - Así, tener la identidad volvía la comparación más estricta que la regla documental que se
     aplica sin ella.

Que el campo de obra cortado no se acepte como tolerancia genérica es deliberado. Medido en el
dataset real:

- 82 obras tienen más de 28 caracteres, así que no hay un ancho fijo del campo;
- solo este par es prefijo uno del otro.

La equivalencia la acredita la confirmación humana del catálogo, no el truncamiento.

## Corrección (regla general, sin excepciones por guía ni transporte)

- **`gestor_viajes.Viaje._entregas_para_ruta`:**
  - la obra de una guía con identidad de entrega confirmada se compara por su nombre canónico
    confirmado;
  - el destino sigue comparándose solo con la regla documental y el destino humano, como en 868a416.
- **`gestor_viajes.Viaje._calcular_bloque_routing`:** si alguna guía se reunió por la identidad de
  catálogo, la ruta del viaje se consolida sobre todas sus guías, con el mismo criterio que
  `entregas._entrega_a_dict`. Un fallo de ruta propio de la hermana sigue visible y nunca queda
  oculto tras la ruta del destino humano.
- **`entregas._destino_compatible`:**
  - identidad de catálogo frente a destino humano con textos distintos: la guía con identidad se
    evalúa como documental frente al destino humano, la misma regla que decide su ruta;
  - dos identidades distintas, o dos destinos humanos distintos, siguen sin coincidir.

No hizo falta cambiar ningún dato ni ninguna decisión.

## Validación

- **Pruebas nuevas, `tests/test_consolidacion_entregas_370628.py`.**
  - En la base fallan 3/7, las que reproducen el defecto. Con la corrección pasan 7/7.
  - Casos que cubren:
    - el caso real (una entrega, 7,4191 km);
    - el mismo texto que la identidad;
    - la ruta fallida de la hermana, que no se oculta;
    - la obra cortada sin confirmación, que sigue separada;
    - un destino humano incompatible, que sigue separado;
    - los mismos km con destinos distintos, que no se consolidan;
    - un viaje con entregas reales en dos comunas, que conserva su estructura.
  - Las pruebas del 17/11 (`test_entrega_confirmada_484834.py`) siguen pasando.
- **Regresión amplia:** misma selección de 266 archivos; base `ca8df09` y corrección dan los mismos
  41 fallos previos (3962 pasan en ambas).
- **Datos reales aislados** (copias `cp -p` de CASA, `viajes.csv` regenerado con cada código):
  - de 802 viajes cambia uno solo, 0000370628: 2 → 1 entrega, sin km → 7,4191 km, RUTA_CALCULADA;
  - los 21 viajes con varias entregas reales no cambian;
  - el arnés reproduce el reporte vigente real con 0 diferencias.
