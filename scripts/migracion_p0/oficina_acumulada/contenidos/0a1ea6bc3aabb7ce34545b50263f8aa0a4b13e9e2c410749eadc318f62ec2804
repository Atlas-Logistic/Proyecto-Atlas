'use strict';
// Canal estrecho: fs y procesos generales de Desktop siguen protegidos.
const fs = require('node:fs');
const path = require('node:path');
const spawn = require('node:child_process').spawn.bind(require('node:child_process'));
const rutaConfig = process.env.ATLAS_OPERACION_CONFIG || path.join(process.env.LOCALAPPDATA || '', 'Atlas', 'desktop_operacion.json');
function configuracion() {
  try { return JSON.parse(fs.readFileSync(rutaConfig, 'utf8')); }
  catch (e) { if (e.code === 'ENOENT') return {}; throw e; }
}
// Con sesión de acceso (acceso_desktop.js), el rol del usuario se suma a la
// autorización del equipo: un usuario de consulta nunca escribe. Sin sesión
// (variable ausente) todo queda como hoy.
function rolPermiteEscribir() {
  const rol = process.env.ATLAS_ACCESO_ROL;
  // Mismos roles de escritura que acceso_desktop.ROLES_ESCRITURA (roles del Motor incluidos).
  return rol === undefined || ['operacion', 'administrador', 'administrador_empresa', 'supervisor'].includes(rol);
}
function estado() {
  const c = configuracion();
  return { preparada: c.habilitada === true, autorizada: c.habilitada === true && c.autorizada === true && rolPermiteEscribir(), raiz: c.raiz || '' };
}
// Progreso por documento: Motor imprime `[i/N] identificador` al iniciar
// cada guía. Se acepta en stderr (o en stdout antes del JSON final) y se
// reenvía por el canal de progreso que la ventana ya escucha.
const REGEX_PROGRESO = /^\[(\d+)\/(\d+)\]\s*(.*)$/;
function difundirProgreso(datos) {
  try {
    const { BrowserWindow } = require('electron');
    for (const ventana of BrowserWindow.getAllWindows()) {
      if (!ventana.isDestroyed()) ventana.webContents.send('atlas:procesamiento-progreso', datos);
    }
  } catch (_) { /* sin Electron (pruebas): el progreso es informativo */ }
}
function difundirCorreccion(datos) {
  try {
    const { BrowserWindow } = require('electron');
    for (const ventana of BrowserWindow.getAllWindows()) {
      if (!ventana.isDestroyed()) ventana.webContents.send('atlas:correccion-progreso', datos);
    }
  } catch (_) { /* telemetr?a informativa */ }
}
function lectorLineas(alLinea) {
  let resto = '';
  return x => {
    resto += x.toString('utf8');
    const lineas = resto.split(/\r?\n/);
    resto = lineas.pop();
    lineas.forEach(alLinea);
  };
}
function ejecutar(solicitud, carpetaProyecto, { alProgreso = difundirProgreso, alProgresoCorreccion = difundirCorreccion } = {}) {
  const c = configuracion();
  if (c.habilitada && c.autorizada && !rolPermiteEscribir()) return Promise.reject(new Error('Su usuario es de solo consulta: no puede escribir datos operacionales.'));
  if (!c.habilitada || !c.autorizada) return Promise.reject(new Error('Ingreso preparado, pendiente de autorización de Javier para escribir datos operacionales.'));
  if (!c.raiz || path.resolve(solicitud.raiz).toLowerCase() !== path.resolve(c.raiz).toLowerCase()) return Promise.reject(new Error('La raíz operacional no coincide con la configuración aprobada.'));
  if (path.resolve(carpetaProyecto).toLowerCase() !== path.resolve(c.proyecto || '').toLowerCase()) return Promise.reject(new Error('Motor distinto del aprobado.'));
  const python = path.join(carpetaProyecto, '.venv', 'Scripts', 'python.exe');
  // Configuración exclusiva del canal manual; PULL no hereda esta selección.
  const proveedor = String(c.ocr_provider || process.env.ATLAS_DESKTOP_OCR_PROVIDER || 'rapidocr').trim().toLowerCase();
  if (!['rapidocr', 'easyocr'].includes(proveedor)) return Promise.reject(new Error('Proveedor OCR manual no admitido: ' + proveedor));
  const env = { ...process.env, ATLAS_DATA_DIR: c.raiz, ATLAS_CATALOGOS_DIR: path.join(c.raiz, 'catalogos_privados'), ATLAS_OCR_PROVIDER: proveedor, PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' };
  if (proveedor === 'rapidocr') env.ATLAS_RAPIDOCR_PYTHON = c.rapidocr_python || process.env.ATLAS_RAPIDOCR_PYTHON || path.join(process.env.LOCALAPPDATA || '', 'Atlas', 'runtime', 'rapidocr', 'Scripts', 'python.exe');
  env.ATLAS_OPERACION_CONFIG = rutaConfig;
  if (c.modelos) env.EASYOCR_MODULE_PATH = c.modelos;
  const aislada = process.env.ATLAS_PRUEBA_ROOT || process.env.ATLAS_E2E_ROOT;
  if (aislada) {
    const root = path.resolve(aislada);
    if (path.resolve(c.raiz).toLowerCase() !== root.toLowerCase()) return Promise.reject(new Error('La prueba sólo puede escribir su raíz aislada.'));
    for (const nombre of Object.keys(env)) if (/TOKEN|SECRET|API_KEY|CREDENTIAL/i.test(nombre)) delete env[nombre];
    env.TEMP = env.TMP = path.join(root, 'temp');
    env.ATLAS_IA_B1_OPERACIONAL = '0';
  }
  return new Promise((resolve, reject) => {
    const p = spawn(python, ['-I', '-X', 'utf8', '-B', '-u', path.join(carpetaProyecto, 'desktop_operacion_cli.py')], { cwd: carpetaProyecto, env, windowsHide: true });
    const salida = [], error = [];
    const progreso = linea => {
      if (linea.startsWith('ATLAS_PROGRESO ')) {
        try { alProgresoCorreccion(JSON.parse(linea.slice('ATLAS_PROGRESO '.length))); } catch (_) { /* telemetr?a inv?lida */ }
        return true;
      }
      const m = linea.match(REGEX_PROGRESO);
      if (!m) return false;
      try { alProgreso({ actual: Number(m[1]), total: Number(m[2]), archivo: m[3].trim() }); } catch (_) { /* no interrumpe a Motor */ }
      return true;
    };
    const leerSalida = lectorLineas(l => { if (!progreso(l)) salida.push(l); });
    const leerError = lectorLineas(l => { if (!progreso(l)) error.push(l); });
    p.stdout.on('data', leerSalida);
    p.stderr.on('data', leerError);
    p.on('error', reject);
    p.on('close', codigo => {
      leerSalida('\n'); leerError('\n');
      const texto = error.join('\n').trim();
      if (codigo !== 0) return reject(new Error(texto || 'Motor no completó la operación manual.'));
      const lineas = salida.map(l => l.trim()).filter(Boolean);
      try { resolve(JSON.parse(lineas.join('\n'))); } catch (e) {
        try { resolve(JSON.parse(lineas[lineas.length - 1] || '')); } catch (_) { reject(new Error('Respuesta operacional inválida: ' + e.message)); }
      }
    });
    p.stdin.on('error', () => {});
    p.stdin.end(JSON.stringify(solicitud));
  });
}
module.exports = { estado, ejecutar };
