'use strict';

// Vista previa del Informe MBT PDF (proceso principal). Recibe los bytes YA
// generados por printToPDF y los muestra en una ventana modal de sólo
// lectura; "Descargar PDF" escribe exactamente esos mismos bytes. Nada se
// regenera entre la vista previa y el archivo guardado.

const path = require('path');

const CANALES = Object.freeze({
  obtener: 'atlas:vista-previa-mbt-pdf:obtener',
  descargar: 'atlas:vista-previa-mbt-pdf:descargar',
  cerrar: 'atlas:vista-previa-mbt-pdf:cerrar',
});

function crearVistaPreviaMBTPDF({ BrowserWindow, ipcMain, dialog, fs, rutaHtml, rutaPreload }) {
  let activa = null;

  // Sólo la ventana de vista previa vigente puede pedir sus bytes o guardar.
  function sesionDe(evento) {
    if (!activa || activa.ventana.isDestroyed() || evento.sender !== activa.ventana.webContents) {
      throw new Error('Solicitud ajena a la vista previa del informe MBT.');
    }
    return activa;
  }

  ipcMain.handle(CANALES.obtener, (evento) => {
    const sesion = sesionDe(evento);
    return { bytes: sesion.bytes, nombreArchivo: sesion.nombreArchivo, tipo: sesion.tipo };
  });

  ipcMain.handle(CANALES.descargar, async (evento) => {
    const sesion = sesionDe(evento);
    const eleccion = await dialog.showSaveDialog(sesion.ventana, {
      title: sesion.tipo === 'b1' ? 'Exportar listado PDF' : 'Exportar informe MBT PDF', defaultPath: sesion.nombreArchivo,
      filters: [{ name: 'PDF', extensions: ['pdf'] }],
    });
    // Cancelar el diálogo vuelve a la vista previa, sin escribir nada.
    if (eleccion.canceled || !eleccion.filePath) return { guardado: false };
    fs.writeFileSync(eleccion.filePath, sesion.bytes);
    sesion.resultado = { ok: true, archivo: path.basename(eleccion.filePath) };
    sesion.ventana.close();
    return { guardado: true };
  });

  ipcMain.handle(CANALES.cerrar, (evento) => {
    sesionDe(evento).ventana.close();
  });

  function mostrar({ bytes, nombreArchivo, ventanaPadre, tipo = 'mbt' }) {
    if (activa && !activa.ventana.isDestroyed()) {
      activa.ventana.focus();
      return Promise.resolve({ ok: false, error: 'Ya hay una vista previa del informe MBT abierta.' });
    }
    return new Promise((resolve) => {
      const ventana = new BrowserWindow({
        parent: ventanaPadre || undefined, modal: Boolean(ventanaPadre),
        width: 1200, height: 860, minWidth: 700, minHeight: 500,
        title: tipo === 'b1' ? 'Listado de viajes' : 'Vista previa — Informe MBT PDF', backgroundColor: '#f6f4ef', autoHideMenuBar: true,
        webPreferences: { preload: rutaPreload, contextIsolation: true, sandbox: true, nodeIntegration: false },
      });
      const sesion = { ventana, tipo, bytes: Buffer.from(bytes), nombreArchivo, resultado: { ok: false, cancelado: true } };
      activa = sesion;
      ventana.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
      ventana.webContents.on('will-navigate', (evento) => evento.preventDefault());
      ventana.on('closed', () => {
        if (activa === sesion) activa = null;
        resolve(sesion.resultado);
      });
      ventana.loadFile(rutaHtml);
    });
  }

  return { mostrar };
}

module.exports = { CANALES, crearVistaPreviaMBTPDF };
