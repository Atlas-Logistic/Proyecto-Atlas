// Prueba de humo AISLADA de un app.asar candidato: carga atlas_viajes.html desde DENTRO
// del asar (lector asar de Electron), con atlasAPI simulado. No ejecuta el main.js de Atlas.
const { app, BrowserWindow, session } = require('electron');
const path = require('node:path'); const fs = require('node:fs');
const [asar, salida] = process.argv.slice(-2);
app.commandLine.appendSwitch('disable-gpu');
app.setPath('userData', path.join(path.dirname(salida), 'perfil-humo'));
app.whenReady().then(async () => {
  session.defaultSession.webRequest.onBeforeRequest((d, cb) => cb({ cancel: !/^(file|devtools|data|blob):/.test(d.url) }));
  const r = { asar, errores: [], consola: [], bloqueadas: 0 };
  const w = new BrowserWindow({ show: false, webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: false, sandbox: false } });
  w.webContents.on('console-message', (_e, nivel, msg, linea, fuente) => { if (nivel >= 2) r.consola.push(`${nivel} ${msg} @${path.basename(fuente || '')}:${linea}`); });
  w.webContents.on('render-process-gone', (_e, d) => r.errores.push('render-process-gone ' + d.reason));
  try {
    await w.loadFile(path.join(asar, 'src', 'atlas_viajes.html'));
    await new Promise((x) => setTimeout(x, 4000));
    r.estado = await w.webContents.executeJavaScript(`(() => {
      const R = window.AtlasRevisionRuta;
      const d = { tipo: 'DESTINO_NO_RESUELTO', contexto: { bloqueo_ruta: { bloqueo: 'UBICACION', explicacion: 'x',
        propuestas: [{ direccion: 'PDTE. RIESCO 5903', comuna: 'LAS CONDES', frase: 'la dirección es PDTE. RIESCO 5903, LAS CONDES', latitud: -33.404134, longitud: -70.572061, enlace: 'https://www.google.com/maps/search/?api=1&query=-33.404134,-70.572061' }] } } };
      let html = null; try { html = R && R.htmlBloqueo ? R.htmlBloqueo(d) : null; } catch (e) { html = 'ERROR ' + e.message; }
      return { titulo: document.title, modulo: typeof R, funciones: R ? Object.keys(R).sort() : [],
               tarjeta_propuesta: typeof html === 'string' && html.includes('Usar esta dirección') && html.includes('PDTE. RIESCO 5903'),
               maps_seguro: R ? [R.enlaceMapsSeguro('https://www.google.com/maps/@-33.4,-70.5,17z'), R.enlaceMapsSeguro('https://user:pw@www.google.com/maps/')] : null,
               leaflet: typeof window.L, decisionesUI: typeof window.AtlasDecisionesPendientesUI };
    })()`);
  } catch (e) { r.errores.push(String(e && e.stack || e)); }
  fs.writeFileSync(salida, JSON.stringify(r, null, 1)); app.exit(0);
});
