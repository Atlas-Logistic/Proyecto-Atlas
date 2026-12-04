'use strict';
// Lanzador: pantalla de acceso sin empresa ligada. No carga ningún módulo de
// datos de Atlas; solo verifica credenciales y lanza el proceso de sesión.
const path = require('node:path');
const { fileURLToPath } = require('node:url');
const acceso = require('./acceso_desktop');
const identidad = require('./identidad_desktop');

function iniciar({ config, error }) {
  const { app, BrowserWindow, ipcMain, dialog, Menu } = require('electron');
  // Perfil Chromium propio: no comparte userData con ninguna empresa.
  app.setPath('userData', path.join(process.env.LOCALAPPDATA || app.getPath('appData'), 'Atlas', 'acceso', 'ventana'));
  if (!app.requestSingleInstanceLock()) { app.quit(); return; }

  let ventana = null;
  app.on('second-instance', () => { if (ventana) { if (ventana.isMinimized()) ventana.restore(); ventana.focus(); } });
  app.on('window-all-closed', () => app.quit());

  const pagina = path.join(__dirname, 'acceso.html');
  const deEstaPagina = (evento) => {
    try { return path.resolve(fileURLToPath(evento.senderFrame.url)).toLowerCase() === pagina.toLowerCase(); }
    catch (_) { return false; }
  };
  const autenticador = config ? acceso.crearAutenticador({ raizMbt: config.raizMbt }) : null;
  const argsApp = process.argv.slice(1);

  ipcMain.handle('acceso:estado', (evento) => {
    if (!deEstaPagina(evento)) throw new Error('Origen no permitido.');
    if (!config) return { empresas: [], error: error || 'Acceso no configurado.' };
    let empresas = [];
    try { empresas = acceso.empresasConAcceso(config.raizMbt); } catch (_) { /* lista vacía */ }
    return { empresas, error: error || (empresas.length ? '' : 'No hay empresas con usuarios de Desktop.') };
  });

  ipcMain.handle('acceso:ingresar', async (evento, datos) => {
    if (!deEstaPagina(evento)) throw new Error('Origen no permitido.');
    if (!autenticador) return { ok: false, error: error || 'Acceso no configurado.' };
    let sesion;
    try { sesion = autenticador.verificar(datos || {}); }
    catch (e) { return { ok: false, error: e instanceof acceso.ErrorAcceso ? e.message : 'No se pudo verificar el acceso.' }; }
    // Empresa con identidad exigida: el Motor abre su propia sesión con la
    // misma contraseña. Su secreto viaja sólo en el entorno del proceso de
    // sesión; el ticket guarda únicamente su huella.
    let sesionMotor = null;
    const { exigir, ...datosSesion } = sesion;
    if (exigir) {
      try {
        const env = identidad.entornoEmpresa(process.env, { raizMbt: config.raizMbt, empresa: sesion.empresa, carpetaMotor: config.carpetaMotor, MBT: 'mbt' });
        const r = await identidad.iniciarSesionMotor({ carpetaMotor: config.carpetaMotor, env, usuario: sesion.usuario, contrasena: String((datos || {}).contrasena || '') });
        if (r.rol !== sesion.rol || String(r.usuario) !== sesion.usuario) throw new identidad.ErrorIdentidadDesktop('SESION_MOTOR_DISTINTA', 'El Motor y Desktop no coinciden en este usuario.');
        sesionMotor = r.sesion;
      } catch (e) {
        return { ok: false, error: e instanceof identidad.ErrorIdentidadDesktop || e instanceof acceso.ErrorAcceso ? e.message : `No se pudo abrir la sesión del Motor: ${e.message}` };
      }
    }
    try {
      acceso.limpiarTickets();
      const secreto = acceso.emitirTicket({ sesion: sesionMotor ? { ...datosSesion, motor_huella: identidad.huella(sesionMotor) } : datosSesion });
      acceso.lanzarAtlas({ env: process.env, secreto, sesionMotor, argsApp });
    } catch (e) {
      return { ok: false, error: `No se pudo abrir Atlas: ${e.message}` };
    }
    setTimeout(() => app.quit(), 400);
    return { ok: true, empresa: sesion.nombre_empresa };
  });

  app.whenReady().then(() => {
    Menu.setApplicationMenu(null);
    ventana = new BrowserWindow({
      width: 440, height: 560, resizable: false, maximizable: false, title: 'Atlas — Acceso',
      icon: path.join(__dirname, '..', 'build', 'icon.ico'), backgroundColor: '#f6f4ef',
      webPreferences: { preload: path.join(__dirname, 'acceso_preload.js'), nodeIntegration: false, contextIsolation: true, sandbox: true },
    });
    const contenido = ventana.webContents;
    contenido.on('will-navigate', (e) => e.preventDefault());
    contenido.setWindowOpenHandler(() => ({ action: 'deny' }));
    contenido.session.setPermissionRequestHandler((_wc, _permiso, responder) => responder(false));
    contenido.session.webRequest.onBeforeRequest((detalle, responder) => responder({ cancel: !detalle.url.startsWith('file:') && !detalle.url.startsWith('devtools:') }));
    ventana.loadFile(pagina);
    ventana.on('closed', () => { ventana = null; });
  }).catch((e) => { dialog.showErrorBox('Atlas — Acceso', e.message); app.quit(); });
}

module.exports = { iniciar };
