# Rutas pendientes: lista agrupada y decisiones — 11/12/2026

Situación de CASA después de la recuperación automática del 11/12: **79 guías sin ruta**. Corresponden a 67 viajes.

Este análisis no modificó ningún dato. La evidencia proviene de:
- las confirmaciones históricas;
- el catálogo de destinos;
- la base territorial INE;
- las rutas que ya están calculadas.

## Resumen

| Grupo | Guías | Quién resuelve | Cómo |
|---|---|---|---|
| A. Ubicaciones contradictorias | 14 | Javier elige el punto | 1 o 2 confirmaciones en B1 por destino |
| B. Dirección exacta conocida, mal escrita o ausente en la guía | 15 | Javier confirma la propuesta | 1 frase en B1 por grupo |
| C. Dirección sin número, o número que no existe | 27 | Javier indica el punto o el número | 1 confirmación en B1 por destino |
| D. Fuera de la Región Metropolitana o sin número | 12 | Javier indica coordenada o dirección precisa | 1 por guía |
| E. Defecto técnico conocido | 1 | Codex (corrección pendiente) | Automática después del parche |
| F. Documento ilegible, sin DESPACHAR A o con folio duplicado | 10 | Revisión del documento | Antes de cualquier ruta |
| **Total** | **79** | | |

Hoy no queda ninguna recuperación automática segura sin una decisión. Las 79 están en uno de estos casos:
- abstención por contradicción;
- esperando evidencia nueva;
- documento ilegible.

Cuando Javier confirma un punto o una dirección, la recuperación automática del PULL recalcula sola, en menos de 30 minutos, las guías con destino ya confirmado por una persona.

## A. Ubicaciones contradictorias (14 guías): decide Javier

### A1. SANTA ISABEL 585, Lampa — ARMACERO MATCO: 6 guías

Guías: 473425, 485208, 485242, 493364, 493365 y 482661.

Hay dos puntos confirmados, separados por 535 m y ambos sobre la calle Santa Isabel de Lampa:

| Punto | Coordenada | Origen | Uso actual |
|---|---|---|---|
| A | -33.310665, -70.737609 | Confirmación de destinos del 11/08 con evidencia múltiple. El geocodificador lo propone. | 7 guías ya calculadas desde AZA Colina: 5,06 km y 6,50 km. |
| B | -33.307635, -70.733135 | Decisión humana posterior. Está a 77 m de SANTA ISABEL 497. | Ninguna ruta lo usa hoy. |

- La base INE no registra el número 585 en Lampa, así que no permite elegir.
- La diferencia entre 5,06 y 6,50 km no se debe al destino: ambas usan el punto A y cambia el punto de salida de la planta.
- **Error publicado:** la guía 482458 tiene 24,78 km porque se geocodificó «SANTA ISABEL 585» en Providencia. Debería quedar en el orden de 5 a 6,5 km.

**Decisión de Javier:** ¿cuál es el punto de entrega, A o B?
- **Si es B:** basta una frase en B1: «la coordenada del destino SANTA ISABEL 585, LAMPA, CHILE es -33.307635, -70.733135».
- **Si es A:** B1 no puede hacerlo hoy. La entrada que se llama solo «SANTA ISABEL 585» siempre resulta ambigua en B1, y no se puede consolidar el duplicado desde B1 ni desde Desktop. Hace falta exponer la consolidación de duplicados, que ya existe en el Motor.
- **En ambos casos:** hay que corregir aparte la guía 482458: «el destino de la guía 482458 es SANTA ISABEL 585, LAMPA».

### A2. GALVARINO 8501, Quilicura — EBEMA: 3 guías

Guías: 484396, 485469 y 492926. Además, B8 suma 2 guías sin DESPACHAR A de la misma obra.

| Punto | Coordenada | Origen | Rutas que lo usan |
|---|---|---|---|
| P | -33.370934, -70.716168 | Entrada pendiente («sin evidencia de despacho»). Según INE está frente a **GALVARINO 441**, a unos 3 km. | 483576, 484096 y 484902: **13,18 km** |
| H | -33.342163, -70.700970 | Decisión humana. Está a 133 m del punto INE exacto de **GALVARINO 8501** (-33.343356, -70.700882). | 493144, 493145 y 93146: **9,67 km** |

- La evidencia apunta claramente a H: la dirección exacta según INE coincide con la confirmación humana. Aun así, la decisión la toma Javier.
- **Diferencia de km de la guía 484902:** sus 13,18 km se calcularon hacia el punto P, que corresponde a otro número de la calle. Con el punto H serían unos 9,67 km, igual que las otras tres guías. Lo mismo vale para 483576 y 484096.

**Decisión de Javier:** confirmar H.
- En B1, una frase deja las dos entradas en el mismo punto: «la coordenada del destino GALVARINO 8501, QUILICURA, CHILE es -33.342163, -70.70097».
- Después, una sola frase para las guías con 13,18 km: «el destino de las guías 483576, 484096, 484902 es GALVARINO 8501, QUILICURA».

### A3. HELSINKI 5810, La Reina — YOLITO BALART (Casa Helsinski) y AUSIN HNOS (Constructora IK2): 5 guías

Guías: 472096, 472339, 475603, 483277 y 83277. La 83277 es la misma guía que la 483277 (foto Mobile con el folio truncado).

Los dos puntos confirmados están mal:

| Punto | Dónde cae según INE |
|---|---|
| Entrada «HELSINSKI 5810» | Conchalí, en HELSINKI 1446 |
| Entrada «HELSINSKI 5810 LA REINA SANTIAGO» | Peñalolén |

- La calle real es **HELSINKI**, sin S, en La Reina. INE registra los números 5808 y 5811 en -33.45650, -70.57004.
- El geocodificador Nominatim propone casi el mismo punto.

**Decisión de Javier:** confirmar el punto de HELSINKI 5810, La Reina. Son 2 frases en B1, una por entrada:
- «la coordenada del destino HELSINSKI 5810 es -33.4565, -70.5700»;
- «la coordenada del destino HELSINSKI 5810 LA REINA SANTIAGO es -33.4565, -70.5700».

## B. Dirección exacta conocida (15 guías): Javier solo confirma la propuesta

| Grupo | Guías | Evidencia | Frase sugerida en B1 |
|---|---|---|---|
| B1. CERRO SAN LUIS 9890, Quilicura — TORRES OCARANZA | 4: 484834, 484835, 492295, 492296 | INE exacto en -33.330986, -70.725284. La «B» de «9890 B» y el OCR «989O» impedían el cálculo. | «la coordenada del destino CERRO SAN LUIS 9890 B SANTIAGO es -33.330986, -70.725284» |
| B2. AV. CENTRAL 8260, Lo Espejo — SALOMON SACK | 2: 463990, 474172 | INE exacto como «CENTRAL CARDENAL RAÚL SILVA HENRÍQUEZ 8260» (-33.522351, -70.697333) | «la coordenada del destino AV, CENTRAL 8260 es -33.522351, -70.697333» |
| B3. TENIENTE BERGMANN 4933, Quinta Normal — COM Y END DE ALAMBRES | 2, del mismo viaje: 475208, 475209 | INE exacto. La guía escribe «BERGMAN». | «el destino de las guías 475208, 475209 es TENIENTE BERGMANN 4933, QUINTA NORMAL» |
| B4. VISTA CLARA 2351, Cerrillos — TORRES OCARANZA | 2: 484649 (OCR «235I CERAILLOS») y 483298 (sin DESPACHAR A; su obra tiene solo este destino) | INE exacto. Ya hay rutas confirmadas de 30,73 km. | «el destino de las guías 484649, 483298 es VISTA CLARA 2351, CERRILLOS» |
| B5. JOSÉ JOAQUÍN PRIETO 6568, La Cisterna — ZAVA | 1: 482263 (OCR «PRIEIO») | INE exacto | «el destino de la guía 482263 es JOSE JOAQUIN PRIETO 6568, LA CISTERNA» |
| B6. CAMINO LO RUIZ 2901, Renca — ACEROS COX | 1: 473424 (sin DESPACHAR A) | La obra tiene un único destino confirmado con coordenada. La guía también muestra un conflicto de origen GPS: revisar la planta. | «el destino de la guía 473424 es CAMINO LO RUIZ 2901, RENCA» |
| B7. CARLOS VALDOVINOS 1553, San Miguel — PRODALAM San Miguel | 1: 482264 (sin DESPACHAR A) | La obra tiene un único destino confirmado. INE exacto. | «el destino de la guía 482264 es CARLOS VALDOVINOS 1553, SAN MIGUEL» |
| B8. GALVARINO 8501, Quilicura — EBEMA SA | 2: 483251, 482553 (sin DESPACHAR A) | La obra EBEMA SA solo tiene GALVARINO 8501 | Después de decidir A2: «el destino de las guías 483251, 482553 es GALVARINO 8501, QUILICURA» |

## C. Sin número, o con un número que no existe (27 guías): Javier indica el punto o el número

En cada caso, una sola confirmación de coordenada en B1 recalcula a la vez todas las guías del grupo que tienen el mismo DESPACHAR A. Las variantes de escritura se corrigen con una frase de destino.

| Grupo | Guías | Qué falta y qué hay como evidencia |
|---|---|---|
| C1. CAMINO EL NOVICIADO, Lampa — EASY / Constructora M | 6: 464746, 473149, 473324, 474064, 475691, 482511 | La guía no trae número. INE registra Camino El Noviciado en **Pudahuel**, no en Lampa. Javier debe dar el punto de la obra. Una coordenada sobre «CAM. EL NOVICIADO LAMPA LAMPA» cubre las 6. |
| C2. AV. CAMINO LOS TRAPENSES, Lo Barnechea — EASY / Constructora B | 5: 474798, 474993, 475723, 475724, 483931 | La guía no trae número y la calle tiene 286 direcciones INE. Una coordenada sobre «AV. CAM. LOS TRAPENSES» cubre 4. La 483931 necesita además una frase de destino. |
| C3. SAN LUIS 1201, Quilicura — SODIMAC / Transportes y Excavaciones | 3: 482492, 482493, 482461 | INE no tiene el 1201. Los números cercanos, 1171 y 1221, están en -33.3643, -70.7520. Los geocodificadores dan puntos distintos. |
| C4. FRANCISCO DE AGUIRRE 4355, Vitacura — SODIMAC | 2: 484175, 484237 | INE tiene el 4343 y el 4361 en -33.3932, -70.5930. Es la propuesta, pero Javier debe confirmarla. |
| C5. RUTA G-30 / CAMINO LONQUÉN 15388, San Bernardo — EBCO | 2: 483907, 473638 | Es el mismo camino con dos nombres. La única ruta existente (474008, 27,54 km) estaba entre las publicadas fuera de su comuna, así que no es confiable. Hace falta el punto. |
| C6. CALLE COQUIMBO S/N, Colina — EBCO | 2: 483315, 483675 | La guía no trae número. La calle tiene 222 direcciones en Colina. |
| C7. PEDRO AGUIRRE CERDA 7060, Cerrillos — INDURA | 2, del mismo viaje: 484015, 484016 | En Cerrillos, INE llega solo hasta el 6111. Confirmar el punto de INDURA. |
| C8. PRESIDENTE RIESCO, Las Condes — AGF / Constructora Ignacio H. | 1: 464653 | La guía lee «6903», la confirmación humana dice «2903» (ese número no existe en INE) y la obra está catalogada en **5903**, que coincide con INE y tiene una ruta de 27,72 km. Javier decide el número. |
| C9. DR. LUCAS SIERRA 3710, Quinta Normal — PRODALAM / DEMO | 1: 485038 | La confirmación humana contradice el catálogo y está marcada «conservar». INE no tiene el número. |
| C10. PANAMERICANA NORTE 18500, Colina — ACEROS AZA | 1: 488503 | El destino es la propia planta AZA Colina, y la guía también tiene como origen AZA Colina. Las otras guías a este destino salen de AZA Renca, con 13,82 km. Javier confirma el origen real. Si es Renca, la ruta sale sola. |
| C11. AV. CORDILLERA, Quilicura — DSI UNDERGROUND | 1: 481131 | La guía no trae número. El cliente tiene catalogada AV CORDILLERA 482, Quilicura, con coordenada: confirmar si es ese número. |
| C12. AV. VICUÑA MACKENNA 1354, Melipilla — PRODALAM | 1: 473880 | INE tiene el 1363, a 9 números, en -33.6792, -71.2229. Confirmar. |

## D. Fuera de la Región Metropolitana o sin número (12 guías): coordenada o dirección precisa

La base INE solo cubre la Región Metropolitana. Para estas guías el geocodificador no es concluyente. Javier puede dar la coordenada con la frase de coordenada del destino, o una dirección con número.

| Guía | Destino |
|---|---|
| 464170 | AV. ALMIRANTE LATORRE 843, Mejillones |
| 464699 | CATEDRAL 758, Cauquenes |
| 472541 | ÁREA 5 de la servidumbre minera 10, Antofagasta |
| 472647 | AGUAS VERDES 344, La Chimba, Antofagasta |
| 472648 | MANZANA K sin número, Calama (Torres Ocaranza Calama) |
| 473187 | CAMINO LO AGUIRRE SUR (Katemu) |
| 473545 | CRUCERO PERALILLO (Katemu) |
| 474382 | PROVIDENCIA 495, Salamanca |
| 475413 | AV. MONSEÑOR ADOLFO RODRÍGUEZ 12571, sin comuna |
| 475523 | MANUEL JESÚS RIVERA 80, Coquimbo |
| 482133 | CALLE LA RODA 70, Hualpén |
| 473444 | VARGAS BUSTOS 899, San Miguel (INE no tiene la calle) |

## E. Defecto técnico conocido (1 guía)

- **484099**, SAN MARTÍN 262, Concepción. El destino está confirmado y tiene coordenada.
- La ruta no se calcula porque la revalidación documental no traspasa la comuna confirmada. El parche está pendiente de Codex desde el 25/11.
- Simulado con el parche: 520,48 km.
- No requiere decisión de Javier.

## F. Revisión del documento antes de calcular la ruta (10 guías)

**Folio duplicado: 83407.**
- Es la misma guía que la 483407: mismo transporte y misma fecha. Mobile leyó el folio sin el 4 inicial.
- La 483407 ya tiene ruta. La 83407 debe tratarse como el duplicado que es, no como un viaje sin ruta.
- La 83277 (grupo A3) y la 93146 (Galvarino, con ruta) tienen el mismo problema de folio.

**Documento ilegible o sin destino escrito: 9 guías.**

| Guía | Situación |
|---|---|
| 82187 | El archivo es 482187; la guía es ilegible. |
| 482580 | Ilegible |
| 482634 | Ilegible |
| 482722 | Ilegible |
| 482726 | Ilegible |
| 482179 | Ilegible |
| 472453 | La obra MARIA JOSEFINA SABATE está observada y no tiene destino. |
| 482813 | DESPACHAR A ilegible («LAESTERA 222 RETRA…») |
| 482850 | CAMI DOS PINOS 3396, San Bernardo, sin obra |

## ¿Puede B1 resolver un destino común con una sola propuesta?

**Sí**, para casi todos los grupos, de dos maneras:
- **Corregir el destino de varias guías con una frase:** «el destino de las guías … es …», hasta 60 guías.
  - Muestra una sola vista previa y pide una sola confirmación.
  - Solo cambian las guías nombradas.
  - Si se usa por viaje o transporte y alguna guía tiene otra calle o número, B1 no prepara nada y pide nombrarlas. Así no se unen entregas distintas.
- **Confirmar la coordenada de un destino:** «la coordenada del destino X es lat, lon».
  - Recalcula de inmediato todas las guías con ese DESPACHAR A exacto.
  - Las guías con destino confirmado por una persona las recupera el PULL en menos de 30 minutos.

**Límites encontrados:**
1. **Duplicados con nombres que se solapan.** Las entradas «SANTA ISABEL 585», «GALVARINO 8501» y «PDTE. RIESCO 5903» siempre resultan ambiguas en B1. Además, al pedir que Javier elija, B1 muestra dos rótulos casi iguales y no muestra la coordenada de cada uno.
   - GALVARINO se resuelve igual, porque basta mover la otra entrada al punto correcto.
   - SANTA ISABEL solo se resuelve si Javier elige el punto B.
   - Elegir el punto A requiere la consolidación de duplicados, que existe en el Motor pero no en B1 ni en Desktop.
2. **Corregir el destino no recalcula las rutas ya publicadas** de otras guías del mismo lugar. Por eso las guías con km erróneos (482458 en SANTA ISABEL; 483576, 484096 y 484902 en GALVARINO) necesitan su propia frase.
3. **Fallo de credencial sin reintento.** La guía 482661 quedó con «geocodificación sin credencial», un fallo de credencial del proveedor, y nunca entró a la cola de reintentos. Se recuperará con la decisión A1.

## Orden sugerido (máximo efecto con pocas decisiones)

1. **A2 GALVARINO + B8:** 1 coordenada + 2 frases. Recupera 5 guías y corrige 3 kilometrajes.
2. **B1 a B7:** 7 frases. Recuperan 13 guías.
3. **A3 HELSINKI:** 2 coordenadas. Recupera 5 guías.
4. **C1 NOVICIADO y C2 LOS TRAPENSES:** 2 puntos que debe indicar Javier, más 1 frase para 483931. Recuperan 11 guías.
5. **A1 SANTA ISABEL:** decisión A/B + 1 frase para 482458. Recupera 6 guías.
6. El resto de C y D, guía a guía, a medida que haya información.

Con los pasos 1 a 4 se recuperarían **34 de las 79 guías** con 15 confirmaciones. Con el paso 5 serían **40**.
