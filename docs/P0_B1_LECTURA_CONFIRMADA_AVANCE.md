# P0 B1: avance experimental de lectura confirmada

Estado: INCOMPLETO. No instalar ni integrar como solucion. Base 6a45880,
con atomicidad de reversion, compresion e identidad empresarial de bf8012c.
No se modifico recuperacion_incremental.py, reservada por Code; el trabajo
anterior 5efb54f es evidencia experimental de cesion y no constituye solucion
para consultas o vistas previas (ver docs/P0_CESION_INCREMENTAL_PENDIENTE.md
en esa rama).

Se implemento un prototipo aislado, no conectado a Desktop, que construye
una copia desde un manifiesto Cloud y valida SHA-256 de cada archivo. Rechaza
rutas inseguras, un destino dentro de la raiz y cambios de marca durante la
lectura; los archivos locales son cache solo si coinciden con la huella.
Pruebas sinteticas: 9 aprobadas. Un fallo deja una copia incompleta que no se
puede utilizar. El prototipo no resuelve las rutas de reportes no custodiados,
la frontera multiempresa, ni establece un area de persistencia de sesion.

Pendiente antes de cumplir el objetivo:
- Definir una instantanea completa y consistente para todos los datos leidos
  por B1, incluidos reportes y rutas no custodiadas, y su frontera empresarial.
- Conectar consultas y vistas B1, mover conversacion y tokens a almacenamiento
  separado por empresa y sesion, sin relajar la autorizacion de identidad.
- Transferir previews a la confirmacion bajo turno, con revalidacion del estado,
  evitar duplicaciones y conservar atomicidad de lotes y VERSION_POSTERIOR.
- Reutilizar la evidencia 5efb54f sin intervenir los archivos reservados;
  ensayar contencion real PULL/Desktop y medir tiempos antes y despues, ademas
  de pruebas de aislamiento, vencimiento, caidas y actualizacion concurrente.

No se realizo la medicion solicitada ni se ha acreditado la independencia de
PULL. Sin cambios ni lecturas de produccion, instalacion ni despliegue.
