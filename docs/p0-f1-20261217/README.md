# Fase 1 · P0-20261217-B813E0F

17/12/2026 · **Candidato validado en aislamiento.** Sin publicación
consumible ni instalación. La nueva ficha está en GitHub. No se depositó
en Drive ni se modificaron objetos, credenciales o permisos. No hay
promoción ni cierre operativo. El certificado del 16 se conserva íntegro.

## Qué instalaría una entrega futura

| Papel | Referencia fija en Proyecto-Atlas |
|---|---|
| Motor destino | [b813e0f](https://github.com/Atlas-Logistic/Proyecto-Atlas/commit/b813e0fc8e78bf3a78acd40ffc830c957705f783) · entrega/p0-f1-20261217/motor |
| Preparación por equipo | [6a6178e](https://github.com/Atlas-Logistic/Proyecto-Atlas/tree/6a6178e0ca4da548bc283bfaebad65be06d9adaa/scripts/migracion_p0/f1_20261217) · entrega/p0-f1-20261217/kit-casa y kit-oficina |
| Verificador F1 y registro | [873cccd](https://github.com/Atlas-Logistic/Proyecto-Atlas/commit/873cccd46d58fa400358408fdd8a518d2fb1f9b7) · integracion/p0-f1-20261217 |
| Retorno de ambos equipos | 2dfb400 · integracion/p0-ruta-20261215 |
| Desktop en ambos sentidos | [95d47b7](https://github.com/Atlas-Logistic/Atlas-Viajes-Desktop/commit/95d47b748b43c536e1294a7344f815f501dee263) · 1.4.4 · integracion/p0-ruta-20261215 |

La rama del Motor conserva la línea de 2dfb400. Incluye la compuerta
de distribución 6085fd0, la promoción externa de un solo uso y conciliación
9ea97b3, el primer arranque sin registro dd125e3 y la verificación remota
y del puente e699354. 8ce4723 y 9b34fa7 eran de coordinación y cierre.
Se igualó COORDINACION.md a la base únicamente en el clon de integración.
No se incorporaron P-026, ramas de reproceso, el Diario ni cambios de
otros equipos. Los kits y el registro posterior no forman parte del destino.
Esto evita una referencia circular del certificado a su propio commit.

## Huellas y procedencia

- [Manifiesto nuevo](manifiesto.json) de 4245 bytes. SHA-256
  `ec439985fbccc393f0628b57393121c262d65f3589ef6ff5d0bab19d9663d4ba`.
  Fecha reservada en el documento para un depósito eventual 2026-12-17.
  Sin ID de manifiesto en Drive. El drive_id de la ficha identifica el ZIP.
- [Certificado anterior](../p0-20261216/manifiesto.json) de 4126 bytes,
  `eec8915371570d12a750fae54f5f3b6cf8eb82e863c6c7e452084a386c63f281`.
- El [ZIP original](https://drive.google.com/file/d/1FnYpYd8_7r_dxXuHPhxIKdnftMvYPBZ_/view)
  se reutiliza desde 2026-12-15 por fecha_paquete. Se usó la descarga
  ya verificada en [el cierre del canal](../P0_CANAL_20261217.md).
  8890842 bytes, SHA-256
  `e9cb52a7f44795d09b6b310b301f22700c21026e9cf7014141d81ebd2fedb042`.
  El paquete normalizado por el actualizador tiene 8890670 bytes,
  `4b0a00fc7e946a5059d96d8998ee9bf35a714903ce776918140f36fef21c221e`.
- Se verificaron las puntas remotas de las dos parejas y los dos kits,
  los auxiliares por Git, la versión de Desktop, los dos miembros del ZIP
  y sus huellas completas. Las referencias compartidas se conservan sin
  crear duplicados de Desktop. La fecha distinta se admite solo desde
  la ficha registrada en Git. En la ficha anterior se mantiene la fecha
  única. El verificador F1 no es un publicador habilitado.

## Recuperación reproducible

El retorno inmediato de F1 es la pareja del 15 instalada en ambos PC.
Los retornos históricos del 10 y 11 pertenecen a la entrega anterior.
No usar esos kits sobre F1. Las dos ramas de preparación apuntan al mismo
commit con entradas diferenciadas y un solo auxiliar común.
Los ZIP privados se generaron en retornos-f1 junto al clon y se pueden
volver a generar solo con el kit remoto, acceso GitHub de lectura y el
ZIP del 15. No se subieron binarios a GitHub o Drive.

| Paquete | Bytes | SHA-256 |
|---|---:|---|
| [retorno-CASA.zip](../../scripts/migracion_p0/f1_20261217/CASA/LEEME.md) | 26843181 | 86b6cceff70936beadf3c422886243044754b8e73ed26598e55ddd627589dbe6 |
| [retorno-OFICINA.zip](../../scripts/migracion_p0/f1_20261217/OFICINA/LEEME.md) | 26843184 | a21378034e84e4007ab9901c46320175605f27a8eaec9a4edac7630dd948a3a0 |

Cada ZIP contiene la ficha específica, el ZIP intacto de Desktop y 1123
archivos del árbol Git del Motor. El ensayo cotejó cada blob con el
árbol recuperado de GitHub. Son archivos privados de recuperación de
código, sin .git ni copia de los datos, diarios o configuración del PC.
Los comandos Actualizar y Revertir preparan material sin instalarlo.
La operación sobre equipos debe usar el actualizador oficial y sus
respaldos verificados. PowerShell local bloqueó la primera invocación.
Se usó RemoteSigned solo en procesos de prueba para los scripts creados
localmente, sin cambio persistente de política.

## Pruebas y alcance de compatibilidad

Seis pruebas dirigidas aprobadas. Cubren el anclaje anterior y nuevo,
las fechas independientes, la separación de la validación local y
remota, y fechas posteriores, nulas o con rutas. No se repitió la suite
general. El [ensayo](ensayo.py) se justifica por el cambio real de Motor
con Desktop idéntico y el primer consumo desde el actualizador de 2dfb400.

```powershell
python -I -B docs/p0-f1-20261217/ensayo.py <zip-original> <directorio-de-retornos>
```

Usar Python 3.12 con las dependencias de Atlas y Git de lectura. Ensayo
en clon temporal con origen local, perfil aislado, custodia simulada,
ZIP original e importaciones reales del Motor. Primer intento revertido
automáticamente a 2dfb400 por WinError 10106 al faltar SYSTEMROOT en
el entorno de prueba. Se corrigió solo la lista de variables del arnés.

| Paso final | Resultado |
|---|---|
| Candidato con verificador oficial | VALIDADA · manifiesto remoto SIN_COMPROBAR |
| 2dfb400 a b813e0f | ACTUALIZADA · salud nivel 1 · ASAR 3278 entradas |
| Segundo inicio del actualizador | AL_DIA |
| Retorno simulado a 2dfb400 | ACTUALIZADA · salud nivel 1 · ASAR 3278 entradas |
| Siguiente inicio | AL_DIA |

Tras cada paso se comprobaron HEAD, paquete, testigo sintético y ausencia
de diario inconcluso. El retorno se simuló con descriptor de laboratorio.
No existe un descriptor de retorno real ni se validó Electron interactivo.

De la base al destino solo cambiaron cuatro archivos de producto,
actualizar_atlas.py, actualizacion_atlas.py, distribucion.py y
promocion_version.py. Se mantienen requisitos, formatos de datos,
identidad, rutas, sincronización, escritor, custodia, entrada Desktop,
arranque y nivel. Se contrastó la base instalada en CASA y sus dos
recursos por SHA-256. No se encontró diferencia en módulos operativos
rastreados frente a 2dfb400. Compatibilidad estructural sin migración.
No se procesaron registros reales ni se acreditó salud operativa en vivo.
OFICINA sigue sustentada en la evidencia del 16. CASA tiene cambios en
COORDINACION.md que bloquean el precontrol de árbol limpio. Preservarlos
y resolver el estado antes de cualquier instalación autorizada.

## Pendientes para fase 2

1. Completar la [identidad de lectura](IDENTIDAD_DRIVE.md), su control de
   carpeta compartida y la validación autónoma con el certificado anterior.
   El depósito y la lectura de F1 con su propio ID quedan pendientes.
2. Identificar por lectura la versión activa y el bundle del Worker,
   permisos efectivos, configuración PWA, D1 y R2. Verificar respaldo,
   ruta de reversión protegida y ventana acordada con otros agentes.
3. Preparar preproducción con cb2c916 y promoción deshabilitada. Probar
   que la vía general rechaza el descriptor, su baja y lotes mixtos,
   manteniendo escrituras normales. Parar ante cualquier regresión.
   No volver a una versión que reabra la vía de publicación general.
4. Solicitar autorización antes del despliegue. La protección del Worker
   no habilita la firma. Para una promoción posterior se requiere revisar
   el verificador F1 y actualizar de forma explícita los anclajes de la
   autoridad d40e77f y el emisor, hoy fijados a 9ea97b3. No se cambiaron.
   Exigir además respaldo y comprobación actual de ambos PC, control de
   arranques automáticos, autorización de publicación, cierre independiente
   y autorización de instalación separada.
