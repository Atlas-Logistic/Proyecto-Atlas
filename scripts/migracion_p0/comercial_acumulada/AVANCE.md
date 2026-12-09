# Preparación comercial CASA y OFICINA — avance incompleto

**No instalar.** Esta rama todavía no contiene un instalador ni una reversión comercial validados. El kit anterior `6f745f1` permanece intacto como referencia, pero no debe ejecutarse para esta entrega: exige identidad inactiva, restaura OFICINA a un Motor sin identidad y sustituye sólo el asar.

## Insumos fijados

- Motor destino `c23d52c4a77c9567bc96ddeff2e69841404a81e5` (rama `integracion/motor-comercial-20261207`, punta remota comprobada).
- Desktop fuente `a2e7daf184203175514ec70171ed9c0b8f8defde` (rama `integracion/desktop-comercial-20261209`, punta remota comprobada).
- CASA base Motor `bf8012c490d2dafe0c54e251935b7bf6c2529a72`, asar `a47ee184cfad6296cf13fc759e2c0824797f2d0be6b2b34fa88e7b57434b0ef1`.
- OFICINA base Motor `230b6af181cb13ea113140e4f3d70078763c0c5c`, asar `04ab6dd77645d2d853d9e3546d51bef39c767e57d8a66d95e380f081aabccf61`.
- Candidato asar `b10bec00227643e8fb4190fcce614dc6e4413edb5ecad44affd8d451fef81571` y `app.asar.unpacked/src/consulta_python.py` `36b58bd4a5bff4b2ee9c19c4c0ddb4cae65f502b0648382cf782fc409cd90a75`. Este desempaquetado difiere del instalado en CASA (`43f37c7353287aece508fe2597fe9591ef4414eaef20ab73fe44b3677de1f83b`) y debe actualizarse y respaldarse junto con el asar.

El paquete local `C:/Atlas/pruebas/kit-comercial-20261209/desktop-a2e7daf-b10bec00.zip` contiene exclusivamente ambos archivos, comprobados al leer el ZIP; SHA-256 del ZIP `2e5efdd33472ca7189dac56e244702a158fa4db0a45c82ae50ebb636ede7d55a`. No se ha subido a almacenamiento privado ni verificado allí. El repositorio `Atlas-Logistic/Proyecto-Atlas` es público y no es destino privado.

## Trabajo y validaciones realizadas

`verificar_insumos.ps1` es una comprobación de sólo lectura de la base Motor, asar de entrada y las dos huellas del candidato. Probada contra worktrees y copias aisladas de ambas bases: CASA y OFICINA aceptadas, Motor de CASA presentado como OFICINA rechazado. No verifica todavía la identidad, datos, proceso PULL, custodia ni versiones remotas y no instala.

Ambas bases son antecesoras de c23d52c. `230b6af` no tiene `atlas_core/identidad.py` ni el asistente de identidad: reabrir OFICINA con esa base después de una reversión completa puede omitir la autenticación activa. El código de reversión del kit antiguo exige desactivar identidad; esa operación contradice el encargo vigente. El nuevo procedimiento necesita una resolución explícita que impida cualquier apertura insegura, así como pruebas aisladas de fallo, restauración de ambas piezas Desktop, preservación de datos/configuración/estado de tareas y recuperación ante interrupciones. Conservar mínimo de protocolo 2 y la excepción ya existente del diario 9145 sin modificarlos.

Pendiente: definir destino privado accesible desde OFICINA, respaldar y verificar allí el ZIP, implementar mecanismos de actualización y reversión y probarlos de extremo a extremo en aislamiento para ambos equipos. El avance no acredita ningún cambio de configuración productiva, instalación ni despliegue.
