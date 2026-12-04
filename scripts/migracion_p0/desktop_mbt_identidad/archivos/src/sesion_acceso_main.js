'use strict';
// Proceso de sesión de una empresa (acceso con usuario activo): protege toda
// lectura y escritura que pasa por IPC con el vigilante de identidad, revoca
// el acceso en cuanto el registro cambia o el Motor rechaza la sesión, y
// cierra la sesión del Motor al salir. Sin sesión de acceso no se instala.
const fs = require('node:fs');
const acceso = require('./acceso_desktop');
const identidad = require('./identidad_desktop');

function instalar({ app, ipcMain, BrowserWindow, arranque, entornoOriginal, intervaloMs = 15000, env = process.env }) {
  const { sesion, config } = arranque;
  const { raiz } = acceso.raizEmpresa(config.raizMbt, sesion.empresa);
  const vigilante = identidad.crearVigilante({
    sesion, leerRegistro: () => acceso.leerRegistro(raiz, sesion.empresa),
    // La misma ruta que lee el vigilante (la de trabajo de MBT con P0.3.1), resuelta en cada firma.
    firmaRegistro: () => { const ruta = acceso.rutaRegistro(raiz, sesion.empresa); const st = fs.statSync(ruta); return `${ruta}:${st.mtimeMs}:${st.size}`; },
  });
  const contexto = () => ({ carpetaMotor: config.carpetaMotor, env, sesion: env[identidad.VARIABLE_SESION] });
  let terminando = false;
  let motorCerrado = !sesion.motor;

  const cerrarMotor = async () => {
    if (motorCerrado) return;
    motorCerrado = true;
    await identidad.cerrarSesionMotor(contexto());
  };

  // Revocación: ninguna ventana sigue mostrando datos; vuelve la pantalla de
  // acceso con el motivo y este proceso termina.
  function terminar() {
    if (terminando) return;
    terminando = true;
    const estado = vigilante.estado() || { mensaje: 'Acceso revocado.' };
    // Ocultar, no destruir: destruir dispararía window-all-closed -> quit y el
    // proceso saldría antes de cerrar la sesión del Motor. Los IPC ya se niegan.
    for (const ventana of BrowserWindow.getAllWindows()) { try { ventana.hide(); } catch (_) { /* ya cerrada */ } }
    try { acceso.lanzarAtlas({ env: entornoOriginal(), aviso: estado.mensaje, argsApp: process.argv.slice(1) }); } catch (_) { /* el usuario reabre Atlas */ }
    cerrarMotor().finally(() => app.exit(0));
  }

  const denegado = () => {
    setImmediate(terminar);
    const estado = vigilante.estado();
    return new Error(`ACCESO_REVOCADO: ${estado ? estado.mensaje : 'acceso revocado'}`);
  };

  // Toda lectura directa de datos de Desktop (reportes, catálogos, fichas,
  // PDF…) y toda acción pasan por un handler IPC: se comprueba el acceso antes.
  for (const metodo of ['handle', 'handleOnce']) {
    const original = ipcMain[metodo].bind(ipcMain);
    ipcMain[metodo] = (canal, manejador) => original(canal, (...args) => {
      if (!vigilante.vigente()) throw denegado();
      return manejador(...args);
    });
  }
  for (const metodo of ['on', 'once']) {
    const original = ipcMain[metodo].bind(ipcMain);
    ipcMain[metodo] = (canal, oyente) => original(canal, (evento, ...args) => {
      if (!vigilante.vigente()) {
        denegado();
        if (evento && typeof evento === 'object') evento.returnValue = null;
        return undefined;
      }
      return oyente(evento, ...args);
    });
  }

  const reloj = setInterval(() => { if (!vigilante.vigente()) terminar(); }, intervaloMs);
  if (reloj.unref) reloj.unref();

  app.on('before-quit', (evento) => {
    if (motorCerrado) return;
    evento.preventDefault();
    if (!terminando) cerrarMotor().finally(() => app.quit()); // revocación: terminar() sale al cerrar el Motor
  });

  /** Un proceso del Motor terminó con error: si rechazó la SESIÓN, se revoca aquí también. */
  function revisarError(error) {
    const codigo = identidad.denegacionMotor(error && error.message);
    if (codigo && identidad.CODIGOS_REVOCACION.has(codigo)) {
      vigilante.revocar(codigo);
      setImmediate(terminar);
    }
  }

  /** Con sesión Motor: el Motor debe reconocerla para este mismo usuario, rol y empresa. */
  async function confirmarMotor() {
    if (!sesion.motor) return true;
    try {
      const yo = await identidad.quienSoy(contexto());
      const esperado = sesion.empresa === 'mbt' ? [null, 'mbt'] : [sesion.empresa];
      if (yo.usuario === sesion.usuario && yo.rol === sesion.rol && (esperado.includes(yo.empresa_id) || sesion.empresa === 'mbt')) return true;
      vigilante.revocar('SESION_MOTOR_DISTINTA', 'La sesión del Motor no corresponde a este usuario.');
    } catch (e) {
      vigilante.revocar(e.codigo || 'SESION_INVALIDA');
    }
    terminar();
    return false;
  }

  return { vigilante, revisarError, confirmarMotor, terminar, sesion };
}

module.exports = { instalar };
