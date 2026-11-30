// Dibuja, sólo como imagen, las páginas del PDF real que se va a guardar.
// No hay capa de texto ni de anotaciones: la vista previa no se puede editar.
import * as pdfjs from './vendor/pdfjs/pdf.min.mjs';

pdfjs.GlobalWorkerOptions.workerSrc = new URL('./vendor/pdfjs/pdf.worker.min.mjs', import.meta.url).href;

const api = window.atlasVistaPreviaPDF;
const detalle = document.getElementById('detalle');
const contenedor = document.getElementById('paginas');
const btnVolver = document.getElementById('btn-volver');
const btnDescargar = document.getElementById('btn-descargar');

async function huella(bytes) {
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  return Array.from(digest, (b) => b.toString(16).padStart(2, '0')).join('');
}

async function dibujarPagina(documento, numero) {
  const pagina = await documento.getPage(numero);
  const base = pagina.getViewport({ scale: 1 });
  const anchoCss = Math.min(contenedor.clientWidth - 32, 1400);
  const escala = anchoCss / base.width;
  const densidad = window.devicePixelRatio || 1;
  const vista = pagina.getViewport({ scale: escala * densidad });
  const lienzo = document.createElement('canvas');
  lienzo.width = Math.floor(vista.width);
  lienzo.height = Math.floor(vista.height);
  lienzo.style.width = `${Math.floor(vista.width / densidad)}px`;
  lienzo.style.height = `${Math.floor(vista.height / densidad)}px`;
  contenedor.appendChild(lienzo);
  await pagina.render({ canvasContext: lienzo.getContext('2d'), viewport: vista, annotationMode: pdfjs.AnnotationMode.DISABLE }).promise;
}

async function iniciar() {
  const { bytes, nombreArchivo, tipo } = await api.obtener();
  if (tipo === 'b1') {
    // Listado de viajes de B1 (no el Informe MBT, que comparte esta ventana).
    document.querySelector('.titulo').textContent = 'Listado de viajes';
    document.title = 'Listado de viajes';
  }
  const datos = new Uint8Array(bytes);
  // Huella de los bytes recibidos, antes de entregarlos a pdf.js.
  document.body.dataset.sha256 = await huella(datos);
  const documento = await pdfjs.getDocument({ data: datos, isEvalSupported: false, enableXfa: false }).promise;
  for (let numero = 1; numero <= documento.numPages; numero += 1) await dibujarPagina(documento, numero);
  const paginas = documento.numPages;
  detalle.textContent = `${nombreArchivo} · ${paginas} ${paginas === 1 ? 'página' : 'páginas'} · sólo lectura`;
  document.body.dataset.paginas = String(paginas);
  document.body.dataset.listo = '1';
  btnDescargar.disabled = false;
}

btnVolver.addEventListener('click', () => api.cerrar());
document.addEventListener('keydown', (evento) => { if (evento.key === 'Escape') api.cerrar(); });
btnDescargar.addEventListener('click', async () => {
  btnDescargar.disabled = true;
  try {
    const resultado = await api.descargar();
    if (!resultado || !resultado.guardado) btnDescargar.disabled = false;
  } catch (error) {
    btnDescargar.disabled = false;
    detalle.textContent = `No se pudo guardar el PDF: ${error.message}`;
  }
});

iniciar().catch((error) => {
  document.body.dataset.error = '1';
  contenedor.innerHTML = '';
  const aviso = document.createElement('div');
  aviso.className = 'error';
  aviso.textContent = `No se pudo mostrar la vista previa: ${error.message}`;
  contenedor.appendChild(aviso);
  detalle.textContent = '';
});
