# P0 multiempresa: raíces autorizadas con raíz de trabajo (09/12/2026)

Base: Motor b6f2220. Solo cambia el Motor (`atlas_core/aislamiento_empresas.py`). Desktop y Cloud no cambian.

## Síntoma

Se dan cuatro condiciones a la vez:

- identidad activa;
- MBT en P0 (su `raiz_publicada.json` redirige la raíz publicada de Drive a `C:\AtlasTrabajo\Atlas`);
- una segunda empresa dada de alta;
- la carpeta `Atlas_empresas` junto a la raíz publicada.

En esa situación todo proceso del Motor de MBT falla con `RAIZ_DE_OTRA_EMPRESA`: alta de chofer, custodia y PULL. Se detectó al validar el alta autónoma de choferes (Motor b6f2220). CASA no lo sufre hoy porque `G:\Mi unidad\Atlas_empresas` no existe. Para aquella validación el arnés apartaba la carpeta.

## Causa

`atlas_core/__init__.py` arranca en este orden:

1. guardia de turno;
2. `aislamiento_empresas.entrar_proceso`;
3. `raiz_publicada.redirigir_proceso`;
4. `identidad.entrar_proceso`.

La guarda de aislamiento se activa antes de la redirección P0. Por eso solo autorizaba la raíz publicada (`propias[0]`), y `exigir_raiz_de_proceso(<raíz de trabajo>)` la rechazaba.

Había además un hueco de aislamiento: ninguna guarda vetaba la raíz de trabajo de otra empresa. Una empresa no MBT podía leer y escribir `C:\AtlasTrabajo\Atlas` de MBT; el test `test_sur_no_ve_raices_de_trabajo_ajenas` lo demuestra sobre la base.

Invertir el orden de arranque no es viable por dos motivos. MBT quedaría sin guarda. Y la empresa secundaria compara su raíz contra el registro, que nombra la raíz publicada.

## Corrección

Cambios en `activar_guarda`:

- **Raíz de trabajo propia.** Se lee en `base_local(empresa)/raiz_publicada.json` con el mismo lector que la redirección (`raiz_publicada.configuracion`). Se acepta solo si su `raiz_publicada` es exactamente la raíz del contexto. En ese caso se suma a `propias` y a la nueva lista `raices`: el proceso puede operar en ella y `exigir_raiz_de_proceso` la reconoce. Si la configuración nombra otra raíz publicada, no autoriza nada.
- **Raíces de trabajo ajenas.** Se leen las de MBT y las de cada id válido en `base_local(MBT)/empresas` distinto del propio, y se vetan siempre. Esto cierra el hueco.
- **Configuración inválida.** Si la raíz de trabajo propia coincide con, contiene o está dentro de la publicada propia o de cualquier raíz vetada (otras empresas, `Atlas_empresas`, base local), la guarda falla cerrada con `RAIZ_TRABAJO_INVALIDA`. Nunca autoriza nada de otra empresa.

Se mantiene todo lo anterior: activación (MBT sola sigue sin guarda), vetos, sondas, registro, identidad y la redirección P0.

## Validación (sin suites completas)

- `tests/test_p0_multiempresa_raices.py`: 10 pruebas, todas en verde. Sobre la base fallan 6: reproducción y hueco. Cubren:
  - MBT P0 opera en su raíz de trabajo;
  - Norte P0 opera en la suya y no ve la de MBT;
  - Sur no ve raíces de trabajo ajenas;
  - configuraciones inválidas (parametrizado) fallan con `RAIZ_TRABAJO_INVALIDA`;
  - una configuración de otra publicada no autoriza nada;
  - MBT sola en P0 sigue sin guarda.
- Regresiones directas: archivos de prueba de aislamiento, raíz publicada, identidad, coexistencia y alta. Resultado: 228 pasan y 5 fallan. Las mismas 5 fallan sobre b6f2220 por `ENTRADA_NO_CLASIFICADA`, porque subprocesos de esas pruebas tocan la puerta de identidad real del equipo. Son preexistentes y ajenas a este cambio.
- Arnés integrado `scripts/validacion_multiempresa/validar_p0_multiempresa.py`: 37/37. Usa un mundo sintético con MBT en P0 y Andes coexistiendo, `Atlas_empresas` presente, Worker real en proceso por TLS y Desktop empaquetado 6e662ae. Comprueba:
  - inicio de sesión;
  - custodia de ambas empresas;
  - alta de chofer con TRAC11/RAMP22 en la raíz de trabajo y su publicación;
  - PULL de MBT y de Andes con código 0;
  - custodia con versión nueva y `distintos` 0;
  - acceso cruzado (custodia y PULL, en ambos sentidos, raíz publicada y de trabajo) rechazado sin cambios;
  - registros reales de G: y asar instalado idénticos (solo lectura).
- El mismo arnés sobre la base b6f2220 reproduce el fallo (6 FALLA): la custodia de MBT, el alta desde Desktop (la ficha nunca aparece), la escritura en la raíz de trabajo, la publicación, el PULL de MBT y la publicación tras el PULL fallan todos con `RAIZ_DE_OTRA_EMPRESA: mbt: <mundo>\trabajo\Atlas`.

Uso:

```
python -B scripts/validacion_multiempresa/validar_p0_multiempresa.py <mundo> <cloud> <desktop> <exe>
```

Nota del arnés: el arnés JS de Desktop reescribe la configuración de equipo de Andes sin `modo_escritor`. El arnés Python la restituye después del paso Desktop para que el PULL de Andes use su autorización real. La autorización no se debilita.

## Estado

Sin instalar. No se crearon empresas en producción ni se tocaron Desktop, Cloud ni OFICINA. Instalar en CASA solo cambia algo si llega a existir `G:\Mi unidad\Atlas_empresas`. Hasta entonces la guarda de MBT no se activa y el comportamiento es idéntico.
