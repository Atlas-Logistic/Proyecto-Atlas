'use strict';
// Identidad y permisos multiempresa en Desktop (Motor e1fa560,
// docs/IDENTIDAD_PERMISOS.md del Motor).
//
// - Sesión Motor: cuando el registro de la empresa exige identidad
//   (`exigir_identidad: true`), el lanzador obtiene una sesión con
//   `usuarios_atlas.py iniciar-sesion` y su secreto viaja SOLO en el entorno
//   del proceso de sesión (ATLAS_SESION); todo proceso del Motor que Desktop
//   lanza lo hereda. En disco sólo queda la huella que guarda el Motor.
// - Vigilante: el proceso de sesión vuelve a leer el registro de SU empresa
//   antes de cada lectura o escritura (IPC) y periódicamente. Usuario
//   desactivado, rol cambiado, contraseña restablecida o sesión vencida
//   revocan el acceso al instante: no se sirve ningún dato más.
//
// Límite: igual que el resto del acceso, controla el uso de la aplicación;
// quien administra la cuenta de Windows puede leer los archivos.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
// Capturado antes de que instalacion_consulta bloquee los subprocesos: sólo
// se usa para la CLI de identidad del Motor (código propio, confiable).
const spawnOriginal = require('node:child_process').spawn.bind(require('node:child_process'));

const VARIABLE_SESION = 'ATLAS_SESION';
const SALIDA_DENEGADO = 77;
// Códigos del Motor que significan "esta sesión ya no vale" (no un permiso puntual).
const CODIGOS_REVOCACION = new Set(['SIN_SESION', 'SESION_INVALIDA', 'SESION_EXPIRADA', 'SESION_REVOCADA', 'SESION_DE_OTRA_EMPRESA']);
const VIGENCIA_EMPRESA_MS = 8 * 3600 * 1000; // la misma que el Motor
const MENSAJES = {
  CREDENCIALES_INVALIDAS: 'El Motor no reconoce a este usuario. Un rol «administrador» antiguo debe pasar a «administrador_empresa».',
  DEMASIADOS_INTENTOS: 'Demasiados intentos. Espere 30 segundos.',
  SESION_REVOCADA: 'Su acceso fue modificado o desactivado. Vuelva a ingresar.',
  SESION_EXPIRADA: 'La sesión venció. Vuelva a ingresar.',
};

class ErrorIdentidadDesktop extends Error {
  constructor(codigo, mensaje) { super(mensaje || MENSAJES[codigo] || codigo); this.codigo = codigo; }
}

const huella = (secreto) => crypto.createHash('sha256').update(String(secreto)).digest('hex');

/** Entorno de una empresa para un proceso del Motor, sin tocar `base`. */
function entornoEmpresa(base, { raizMbt, empresa, carpetaMotor, MBT = 'mbt' }) {
  const env = { ...base };
  for (const clave of ['ATLAS_SESION', 'ATLAS_ACCESO_TICKET']) delete env[clave];
  if (empresa === MBT) {
    delete env.ATLAS_EMPRESA_ID; delete env.ATLAS_RAIZ_MBT;
    env.ATLAS_DATA_DIR = raizMbt;
    env.ATLAS_CATALOGOS_DIR = path.join(raizMbt, 'catalogos_privados');
    return env;
  }
  const estado = require('./empresa_desktop').crear(env).aplicar({ empresa, raiz_mbt: raizMbt, carpeta_motor: carpetaMotor || '' });
  if (estado.bloqueo) throw new ErrorIdentidadDesktop('EMPRESA_NO_DISPONIBLE', `Empresa no disponible: ${estado.bloqueo}`);
  return env;
}

/** Ejecuta `usuarios_atlas.py <argumentos>`; resuelve `{ codigo, datos }` con la línea JSON final. */
function usuariosAtlas({ carpetaMotor, env, argumentos, entrada = null, spawn = spawnOriginal, timeoutMs = 60000 }) {
  return new Promise((resolve, reject) => {
    if (!carpetaMotor) { reject(new ErrorIdentidadDesktop('SIN_MOTOR', 'La configuración de acceso no indica la carpeta del Motor.')); return; }
    const python = env.ATLAS_PYTHON || path.join(carpetaMotor, '.venv', 'Scripts', 'python.exe');
    const script = path.join(carpetaMotor, 'usuarios_atlas.py');
    if (!fs.existsSync(python) || !fs.existsSync(script)) { reject(new ErrorIdentidadDesktop('SIN_MOTOR', 'No se encontró el Motor de Atlas con identidad.')); return; }
    let hijo;
    try {
      hijo = spawn(python, ['-X', 'utf8', '-B', script, ...argumentos], {
        cwd: carpetaMotor, windowsHide: true,
        env: { ...env, PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' },
      });
    } catch (e) { reject(e); return; }
    let salida = '', errores = '';
    const reloj = setTimeout(() => { try { hijo.kill(); } catch (_) { /* ya terminó */ } }, timeoutMs);
    hijo.stdout.on('data', (d) => { salida += d; });
    hijo.stderr.on('data', (d) => { errores += d; });
    hijo.on('error', (e) => { clearTimeout(reloj); reject(e); });
    hijo.on('close', (codigo) => {
      clearTimeout(reloj);
      const lineas = `${salida}\n${errores}`.split(/\r?\n/).map((l) => l.trim()).filter((l) => l.startsWith('{'));
      let datos = null;
      for (const linea of lineas.reverse()) { try { datos = JSON.parse(linea); break; } catch (_) { /* siguiente */ } }
      resolve({ codigo, datos: datos || {}, errores: errores.slice(-600) });
    });
    if (entrada != null) hijo.stdin.end(`${entrada}\n`); else hijo.stdin.end();
  });
}

// usuarios_atlas.py informa `codigo`; la puerta de los demás procesos, `error`.
const codigoDe = (datos) => (datos && (datos.codigo || datos.error)) || null;

async function iniciarSesionMotor({ carpetaMotor, env, usuario, contrasena, ...resto }) {
  const r = await usuariosAtlas({ carpetaMotor, env, argumentos: ['iniciar-sesion', '--usuario', usuario], entrada: contrasena, ...resto });
  if (r.codigo === 0 && typeof r.datos.sesion === 'string' && r.datos.sesion.length >= 30) return r.datos;
  const codigo = codigoDe(r.datos);
  throw new ErrorIdentidadDesktop(codigo || 'SESION_MOTOR_FALLIDA', MENSAJES[codigo] || `El Motor no abrió la sesión (${codigo || r.codigo}).`);
}

async function quienSoy({ carpetaMotor, env, sesion, ...resto }) {
  const r = await usuariosAtlas({ carpetaMotor, env: { ...env, [VARIABLE_SESION]: sesion }, argumentos: ['quien-soy'], ...resto });
  if (r.codigo === 0) return r.datos;
  throw new ErrorIdentidadDesktop(codigoDe(r.datos) || 'SESION_INVALIDA');
}

async function cerrarSesionMotor({ carpetaMotor, env, sesion, ...resto }) {
  if (!sesion) return false;
  try {
    const r = await usuariosAtlas({ carpetaMotor, env: { ...env, [VARIABLE_SESION]: sesion }, argumentos: ['cerrar-sesion'], timeoutMs: 15000, ...resto });
    return r.codigo === 0 && r.datos.cerrada === true;
  } catch (_) { return false; }
}

/** Código del Motor dentro del texto de error de un proceso (línea JSON en stderr). */
function denegacionMotor(texto) {
  const m = /\{[^{}]*"(?:error|codigo)"\s*:\s*"([A-Z_]+)"[^{}]*\}/.exec(String(texto || ''));
  return m ? m[1] : null;
}

/**
 * Vigilante de la sesión de Desktop. `leerRegistro()` devuelve el registro
 * vigente de la empresa (o lanza). La cuenta debe seguir activa, con el mismo
 * rol y la misma versión de credencial que al ingresar; con sesión Motor, además
 * dentro de su vigencia. Una revocación es definitiva para este proceso.
 */
function crearVigilante({ sesion, leerRegistro, firmaRegistro = null, normalizar = (u) => String(u || '').trim().toLowerCase(), reloj = Date.now, cacheMs = 1500 }) {
  let revocado = null;
  let ultimo = 0;
  let ultimaFirma;
  const limite = sesion.motor ? sesion.inicio + VIGENCIA_EMPRESA_MS : Infinity;
  function comprobar() {
    if (revocado) return revocado;
    if (reloj() >= limite) { revocado = { motivo: 'SESION_EXPIRADA', mensaje: MENSAJES.SESION_EXPIRADA }; return revocado; }
    let registro;
    try { registro = leerRegistro(); }
    catch (e) { revocado = { motivo: 'REGISTRO_ILEGIBLE', mensaje: `No se pudo comprobar su acceso: ${e.message}` }; return revocado; }
    const cuenta = (registro.usuarios || []).find((u) => u && normalizar(u.usuario) === sesion.usuario);
    const vigente = cuenta && cuenta.activo === true && cuenta.rol === sesion.rol
      && (cuenta.credencial_version || 1) === (sesion.credencial || 1);
    if (!vigente) revocado = { motivo: 'SESION_REVOCADA', mensaje: MENSAJES.SESION_REVOCADA };
    return revocado;
  }
  return {
    /**
     * `true` si sigue habilitado. Con `firmaRegistro` (mtime+tamaño, un stat)
     * relee en cuanto el registro cambia: ningún dato se sirve tras una
     * revocación ya escrita. Sin firma, relee como mucho cada `cacheMs`.
     */
    vigente() {
      if (revocado) return false;
      if (firmaRegistro) {
        let firma;
        try { firma = firmaRegistro(); } catch (_) { firma = 'ILEGIBLE'; }
        if (firma !== ultimaFirma || reloj() >= limite) { ultimaFirma = firma; ultimo = reloj(); comprobar(); }
      } else if (reloj() - ultimo >= cacheMs) { ultimo = reloj(); comprobar(); }
      return !revocado;
    },
    forzar() { ultimo = reloj(); comprobar(); return !revocado; },
    revocar(motivo, mensaje) { if (!revocado) revocado = { motivo, mensaje: mensaje || MENSAJES[motivo] || 'Acceso revocado.' }; return revocado; },
    estado: () => revocado,
  };
}

module.exports = {
  VARIABLE_SESION, SALIDA_DENEGADO, CODIGOS_REVOCACION, VIGENCIA_EMPRESA_MS, ErrorIdentidadDesktop,
  huella, entornoEmpresa, usuariosAtlas, iniciarSesionMotor, quienSoy, cerrarSesionMotor, denegacionMotor, crearVigilante,
};
