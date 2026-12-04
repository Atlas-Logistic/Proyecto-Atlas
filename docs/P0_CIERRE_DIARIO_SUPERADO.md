# Cierre administrativo de un diario superado

Este mecanismo conserva el diario y el contenido custodiado de todas sus rutas, y cierra el puntero del diario en una sola confirmación Cloud junto a la auditoría. No aplica ningún contenido del diario a los datos vigentes. Por ello el cierre descarta la recuperación automática de todas sus rutas, incluso las clasificadas `APLICAR`: la persona debe revisar la vista previa completa.

La primera ejecución es solo lectura:

```powershell
python -m atlas_core.cierre_diario_superado --raiz-atlas <raiz> --diario <ruta-diario>
```

Para autorizar explícitamente una vista previa concreta, conservar su `huella_previa` y ejecutar:

```powershell
python -m atlas_core.cierre_diario_superado --raiz-atlas <raiz> --diario <ruta-diario> --huella-previa <huella> --autorizado-por <identidad-humana> --confirmacion 'AUTORIZO CIERRE ADMINISTRATIVO'
```

El segundo paso adquiere turno local y lease Cloud, comprueba compatibilidad y vuelve a calcular la previa. Cualquier cambio de versión o del diario invalida la autorización. El Worker confirma en un lote la baja del puntero abierto, el puntero al diario original, las referencias a los contenidos y el objeto de auditoría. No se ejecuta la alineación local habitual, que podría modificar la raíz operacional. El archivo y las evidencias se verifican por SHA-256 antes del cierre.

Se rechazan diarios sin contenido completo, con recuperaciones dependientes, de otra empresa, sin conflicto `VERSION_POSTERIOR`, o que excedan el límite del lote atómico. Si no se puede verificar la custodia o adquirir el turno, no se cierra. Una respuesta incierta requiere consultar la marca y la auditoría antes de reintentar.

Validación aislada: `tests/test_cierre_diario_superado.py` y `scripts/validacion_diario_remoto/validar_cierre_superado.py` con Worker local, Motor y preflight reales y diario sintético superado semejante al caso 9145. No se usó ni cerró el diario 9145 real.
