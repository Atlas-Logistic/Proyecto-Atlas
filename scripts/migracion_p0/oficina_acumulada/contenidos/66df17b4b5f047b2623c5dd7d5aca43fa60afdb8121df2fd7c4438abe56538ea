'use strict';
// Acceso a Desktop con usuario y contraseña, una sesión por empresa.
//
// INACTIVO salvo que exista %LOCALAPPDATA%\Atlas\desktop_acceso.json con
// `habilitado: true`. Sin ese archivo Desktop arranca exactamente como hoy
// (selección clásica de empresa_desktop.js, sin pantalla de acceso).
//
// Por qué un proceso por sesión: la empresa de Desktop vive en el entorno
// del proceso (ATLAS_EMPRESA_ID, ATLAS_DATA_DIR, …) y varios módulos la
// leen al cargarse; el Motor además aplica su guarda por proceso. Dos
// empresas dentro de un mismo proceso compartirían identidad y estado. Por
// eso el acceso funciona así:
//
//   1. Lanzador (sin empresa ligada): muestra la pantalla de acceso,
//      verifica la contraseña y emite un ticket de un solo uso.
//   2. Proceso de sesión: consume el ticket ANTES de cargar cualquier
//      módulo de datos, fija la empresa (sin el archivo de selección
//      compartido) y abre la ventana de Atlas. Una sola ventana por empresa.
//
// Contraseñas: solo se guarda el hash, en el mismo formato que el Motor
// (atlas_core.mobile.hash_password): pbkdf2_sha256$<iter>$<sal>$<digest>.
// Límite: el registro y los tickets viven en archivos de la cuenta de
// Windows; esto controla el uso de la app, no protege frente a quien
// administra el equipo.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
// Capturado antes de que instalacion_consulta bloquee los subprocesos: solo
// se usa para volver a lanzar el propio ejecutable de Atlas.
const spawnOriginal = require('node:child_process').spawn.bind(require('node:child_process'));
const { identidad, listarEmpresas, MBT } = require('./empresa_desktop');
const identidadDesktop = require('./identidad_desktop');
const { resolverRaizAtlas } = require('./atlas_data_dir');

const RUTA_REGISTRO = ['catalogos_privados', 'desktop_usuarios.json'];
const ITERACIONES = 200_000; // las mismas que atlas_core.mobile.hash_password
const ITERACIONES_MIN = 100_000, ITERACIONES_MAX = 1_000_000;
const TICKET_VIGENCIA_MS = 2 * 60 * 1000;
// administrador: permisos completos de usuario (escribe como operación). Nunca
// pasa por encima de la autorización del EQUIPO (desktop_operacion.json, lease
// Cloud): esa sigue decidiendo qué equipo escribe.
// Roles del Motor (identidad e1fa560): administrador_empresa (gestiona
// usuarios y opera) y supervisor (consulta y corrige). `administrador` es el
// rol previo de Desktop: sólo vale mientras la empresa no exija identidad,
// porque el Motor no lo reconoce.
const ROLES = new Set(['consulta', 'operacion', 'administrador', 'administrador_empresa', 'supervisor']);
const ROLES_ESCRITURA = new Set(['operacion', 'administrador', 'administrador_empresa', 'supervisor']);
const ETIQUETA_ROL = {
  consulta: 'solo consulta', operacion: 'operación', administrador: 'administrador (completo)',
  administrador_empresa: 'administrador de la empresa', supervisor: 'supervisor (consulta y corrige)',
};
const PATRON_USUARIO = /^[a-z0-9][a-z0-9._-]{1,38}[a-z0-9]$/;
const VARIABLES_SESION = ['ATLAS_ACCESO_TICKET', 'ATLAS_ACCESO_ROL', 'ATLAS_ACCESO_USUARIO', 'ATLAS_ACCESO_EMPRESA'];
const MENSAJE_CREDENCIALES = 'Usuario o contraseña incorrectos.';
const INTENTOS_ANTES_DE_ESPERA = 5, ESPERA_MS = 30 * 1000;

class ErrorAcceso extends Error {}

const b64 = (buffer) => buffer.toString('base64url');
// Igual que base64.urlsafe_b64encode de Python (con relleno '='): el Motor lo exige al verificar.
const b64Motor = (buffer) => buffer.toString('base64').replace(/\+/g, '-').replace(/\//g, '_');
// Un BOM (p. ej. al guardar desde el Bloc de notas o PowerShell) no debe dejar fuera a nadie.
const sinBom = (texto) => String(texto).replace(/^﻿/, '');
const desdeB64 = (texto) => Buffer.from(String(texto).replace(/-/g, '+').replace(/_/g, '/'), 'base64');

function hashContrasena(contrasena, { sal = crypto.randomBytes(16), iteraciones = ITERACIONES } = {}) {
  if (typeof contrasena !== 'string' || contrasena.length < 8) throw new ErrorAcceso('La contraseña debe tener al menos 8 caracteres.');
  const digest = crypto.pbkdf2Sync(contrasena, sal, iteraciones, 32, 'sha256');
  return `pbkdf2_sha256$${iteraciones}$${b64Motor(sal)}$${b64Motor(digest)}`;
}

function verificarHash(contrasena, codificado) {
  try {
    const [algoritmo, iter, sal, digest, ...resto] = String(codificado).split('$');
    const iteraciones = Number(iter);
    if (algoritmo !== 'pbkdf2_sha256' || resto.length || !Number.isInteger(iteraciones)
      || iteraciones < ITERACIONES_MIN || iteraciones > ITERACIONES_MAX) return false;
    const esperado = desdeB64(digest);
    if (esperado.length !== 32) return false;
    const actual = crypto.pbkdf2Sync(String(contrasena), desdeB64(sal), iteraciones, 32, 'sha256');
    return crypto.timingSafeEqual(actual, esperado);
  } catch (_) { return false; }
}
// Para un usuario inexistente se calcula igual un hash: mismo tiempo de respuesta.
const HASH_SEÑUELO = `pbkdf2_sha256$${ITERACIONES}$${b64Motor(Buffer.alloc(16))}$${b64Motor(Buffer.alloc(32))}`;

const dirLocal = (env) => path.join(env.LOCALAPPDATA || '', 'Atlas');
const rutaConfiguracion = (env) => path.join(dirLocal(env), 'desktop_acceso.json');
const dirTickets = (env) => path.join(dirLocal(env), 'acceso', 'tickets');

/**
 * Registro de usuarios de una empresa: el mismo criterio que la puerta del
 * Motor (atlas_core/identidad.py). Se lee en la raíz PUBLICADA (Drive), que
 * recibe sólo lo confirmado en Cloud y es la misma en CASA y en OFICINA. Sólo
 * si aún no tiene registro y MBT opera con raíz de trabajo aislada (P0.3.1,
 * `raiz_publicada.json` en %LOCALAPPDATA%\Atlas), la de trabajo.
 */
function rutaRegistro(raiz, empresa, env = process.env) {
  const publicada = path.join(raiz, ...RUTA_REGISTRO);
  if (empresa !== MBT || fs.existsSync(publicada)) return publicada;
  let c;
  try { c = JSON.parse(sinBom(fs.readFileSync(path.join(dirLocal(env), 'raiz_publicada.json'), 'utf8'))); } catch (_) { return publicada; }
  if (!c || typeof c.raiz_trabajo !== 'string' || typeof c.raiz_publicada !== 'string' || !c.raiz_trabajo || !c.raiz_publicada) return publicada;
  const normal = (r) => path.resolve(r).replace(/[\\/]+$/, '').toLowerCase();
  if (normal(c.raiz_publicada) !== normal(raiz)) return publicada;
  const trabajo = path.join(c.raiz_trabajo, ...RUTA_REGISTRO);
  return !fs.existsSync(publicada) && fs.existsSync(trabajo) ? trabajo : publicada;
}

/**
 * Dónde trabaja este Desktop sin configuración de acceso: la misma raíz MBT y
 * el mismo Motor que el arranque clásico (preferencias de userData,
 * ATLAS_DATA_DIR o la unidad de Drive detectada). No crea nada.
 */
function ubicacionClasica(env = process.env, { userData = null } = {}) {
  let dir = userData || (env.ATLAS_USER_DATA_PATH ? path.resolve(env.ATLAS_USER_DATA_PATH) : '');
  if (!dir) { try { dir = require('electron').app.getPath('userData'); } catch (_) { dir = ''; } }
  const leer = (nombre) => {
    if (!dir) return {};
    try { return JSON.parse(sinBom(fs.readFileSync(path.join(dir, nombre), 'utf8'))) || {}; } catch (_) { return {}; }
  };
  const raizMbt = resolverRaizAtlas({ env, configurada: String(leer('raiz_atlas.json').ruta || '') });
  const carpetaMotor = String(leer('config_usuario.json').carpetaProyectoPython || '');
  return { raizMbt, carpetaMotor };
}

/**
 * Acceso exigido por la EMPRESA, no por el equipo: si el registro compartido
 * de MBT tiene `exigir_identidad: true`, todo Desktop (CASA, OFICINA) pide
 * usuario aunque no tenga desktop_acceso.json; sin sesión, los procesos del
 * Motor se negarían igual (77). Un registro ilegible bloquea, como en el Motor.
 */
function configuracionExigidaPorEmpresa(env = process.env, opciones = {}) {
  const { raizMbt, carpetaMotor } = ubicacionClasica(env, opciones);
  if (!raizMbt) return null;
  let texto;
  try { texto = fs.readFileSync(rutaRegistro(raizMbt, MBT, env), 'utf8'); }
  catch (e) { if (e.code === 'ENOENT') return null; throw new ErrorAcceso('Registro de usuarios ilegible.'); }
  let r;
  try { r = JSON.parse(sinBom(texto)); } catch (_) { throw new ErrorAcceso('Registro de usuarios ilegible.'); }
  if (!r || r.exigir_identidad !== true) return null;
  if (r.version !== 1 || r.empresa_id !== MBT || !Array.isArray(r.usuarios)) throw new ErrorAcceso('El registro de usuarios no pertenece a esta empresa.');
  return { raizMbt: path.resolve(raizMbt), carpetaMotor, origen: 'empresa' };
}

/**
 * `null` = acceso inactivo. Un archivo presente pero inválido bloquea: nunca
 * abre sin acceso. Sin archivo (o deshabilitado), decide la empresa: ver
 * `configuracionExigidaPorEmpresa`. Un equipo no puede apagar la exigencia.
 */
function leerConfiguracion(env = process.env, opciones = {}) {
  let texto;
  try { texto = fs.readFileSync(rutaConfiguracion(env), 'utf8'); }
  catch (e) { if (e.code === 'ENOENT') return configuracionExigidaPorEmpresa(env, opciones); throw new ErrorAcceso('Configuración de acceso ilegible.'); }
  let c;
  try { c = JSON.parse(sinBom(texto)); } catch (_) { throw new ErrorAcceso('Configuración de acceso ilegible.'); }
  if (!c || c.version !== 1) throw new ErrorAcceso('Configuración de acceso inválida.');
  if (c.habilitado !== true) return configuracionExigidaPorEmpresa(env, opciones);
  if (typeof c.raiz_mbt !== 'string' || !path.isAbsolute(c.raiz_mbt)) throw new ErrorAcceso('La configuración de acceso no indica la carpeta de Atlas.');
  let esDir = false;
  try { esDir = fs.statSync(c.raiz_mbt).isDirectory(); } catch (_) { /* abajo */ }
  if (!esDir) throw new ErrorAcceso('No se encontró la carpeta de Atlas indicada en la configuración de acceso.');
  return { raizMbt: path.resolve(c.raiz_mbt), carpetaMotor: typeof c.carpeta_motor === 'string' ? c.carpeta_motor : '' };
}

function raizEmpresa(raizMbt, empresa) {
  if (empresa === MBT) return { id: MBT, nombre: 'MBT', raiz: raizMbt };
  try { return identidad(raizMbt, empresa); }
  catch (e) { throw new ErrorAcceso(`Empresa no disponible: ${e.message}`); }
}

function normalizarUsuario(usuario) { return String(usuario || '').trim().toLowerCase(); }

/** Registro de usuarios de UNA empresa, guardado en su propia carpeta. */
function leerRegistro(raiz, empresa, env = process.env) {
  let r;
  try { r = JSON.parse(sinBom(fs.readFileSync(rutaRegistro(raiz, empresa, env), 'utf8'))); }
  catch (e) { throw new ErrorAcceso(e.code === 'ENOENT' ? 'La empresa no tiene usuarios de Desktop.' : 'Registro de usuarios ilegible.'); }
  // Un registro copiado desde otra empresa no vale aquí.
  if (!r || r.version !== 1 || r.empresa_id !== empresa || !Array.isArray(r.usuarios)) throw new ErrorAcceso('El registro de usuarios no pertenece a esta empresa.');
  return r;
}

function empresasConAcceso(raizMbt) {
  return listarEmpresas(raizMbt).filter(({ id }) => {
    try { return leerRegistro(raizEmpresa(raizMbt, id).raiz, id).usuarios.some((u) => u && u.activo === true); }
    catch (_) { return false; }
  });
}

function crearAutenticador({ raizMbt, reloj = Date.now }) {
  const fallos = new Map();
  function verificar({ empresa, usuario, contrasena } = {}) {
    const id = String(empresa || '');
    const nombreUsuario = normalizarUsuario(usuario);
    const clave = `${id}\u0000${nombreUsuario}`;
    const previo = fallos.get(clave);
    if (previo && previo.hasta > reloj()) throw new ErrorAcceso('Demasiados intentos. Espere 30 segundos.');
    const { raiz, nombre: nombreEmpresa } = raizEmpresa(raizMbt, id);
    const registro = leerRegistro(raiz, id);
    const cuenta = registro.usuarios.find((u) => u && normalizarUsuario(u.usuario) === nombreUsuario && u.activo === true);
    const valida = verificarHash(String(contrasena || ''), cuenta ? cuenta.password_hash : HASH_SEÑUELO) && Boolean(cuenta);
    if (!valida || !ROLES.has(cuenta.rol)) {
      const n = (previo ? previo.n : 0) + 1;
      fallos.set(clave, { n, hasta: n >= INTENTOS_ANTES_DE_ESPERA ? reloj() + ESPERA_MS : 0 });
      throw new ErrorAcceso(MENSAJE_CREDENCIALES);
    }
    fallos.delete(clave);
    return {
      empresa: id, nombre_empresa: nombreEmpresa, usuario: nombreUsuario, nombre: String(cuenta.nombre || nombreUsuario), rol: cuenta.rol,
      credencial: cuenta.credencial_version || 1, exigir: registro.exigir_identidad === true,
    };
  }
  return { verificar };
}

const nombreTicket = (secreto) => `${crypto.createHash('sha256').update(secreto).digest('hex')}.json`;

/** Devuelve el secreto: viaja SOLO en el entorno del proceso de sesión, nunca en disco ni en argv. */
function emitirTicket({ env = process.env, sesion, reloj = Date.now }) {
  const secreto = b64(crypto.randomBytes(32));
  const dir = dirTickets(env);
  fs.mkdirSync(dir, { recursive: true });
  const ahora = reloj();
  const destino = path.join(dir, nombreTicket(secreto));
  const temporal = `${destino}.${process.pid}.tmp`;
  fs.writeFileSync(temporal, JSON.stringify({ version: 1, ...sesion, emitido: ahora, expira: ahora + TICKET_VIGENCIA_MS }), { encoding: 'utf8', flag: 'wx' });
  fs.renameSync(temporal, destino);
  return secreto;
}

function consumirTicket({ env = process.env, secreto, reloj = Date.now }) {
  if (typeof secreto !== 'string' || secreto.length < 40) throw new ErrorAcceso('Sesión inválida.');
  const ruta = path.join(dirTickets(env), nombreTicket(secreto));
  const reclamado = `${ruta}.${process.pid}.${b64(crypto.randomBytes(6))}.consumido`;
  // El rename es atómico: si dos procesos presentan el mismo ticket, solo uno gana.
  try { fs.renameSync(ruta, reclamado); } catch (_) { throw new ErrorAcceso('La sesión ya fue usada o no existe. Vuelva a ingresar.'); }
  let t;
  try { t = JSON.parse(fs.readFileSync(reclamado, 'utf8')); } catch (_) { t = null; }
  finally { try { fs.unlinkSync(reclamado); } catch (_) { /* se limpia en la próxima emisión */ } }
  const ahora = reloj();
  if (!t || t.version !== 1 || !(t.emitido <= ahora) || !(ahora < t.expira)) throw new ErrorAcceso('La sesión expiró. Vuelva a ingresar.');
  return t;
}

/** Tickets abandonados (proceso de sesión que nunca arrancó). */
function limpiarTickets({ env = process.env, reloj = Date.now } = {}) {
  const dir = dirTickets(env);
  let nombres = [];
  try { nombres = fs.readdirSync(dir); } catch (_) { return; }
  for (const nombre of nombres) {
    const ruta = path.join(dir, nombre);
    try { if (reloj() - fs.statSync(ruta).mtimeMs > TICKET_VIGENCIA_MS) fs.unlinkSync(ruta); } catch (_) { /* siguiente */ }
  }
}

/**
 * Decide el arranque de ESTE proceso. Debe llamarse antes que empresa_desktop.aplicar().
 *   clasico  → acceso inactivo: todo igual que hoy.
 *   pantalla → mostrar la pantalla de acceso (lanzador).
 *   sesion   → ticket válido: abrir Atlas ligado a `seleccion` con `sesion`.
 */
function resolverArranque({ env = process.env, reloj = Date.now } = {}) {
  const secreto = env.ATLAS_ACCESO_TICKET;
  const sesionMotor = env[identidadDesktop.VARIABLE_SESION];
  const aviso = env.ATLAS_ACCESO_AVISO;
  // Nunca se confía en una identidad de sesión heredada del entorno.
  for (const clave of VARIABLES_SESION) delete env[clave];
  delete env.ATLAS_ACCESO_AVISO;
  let config;
  try { config = leerConfiguracion(env); }
  catch (e) { delete env[identidadDesktop.VARIABLE_SESION]; return { modo: 'pantalla', config: null, error: e.message }; }
  if (!config) return { modo: 'clasico' };
  // Con acceso activo, la sesión Motor sólo vale si la emitió el lanzador
  // para ESTE ticket (huella guardada en él); se vuelve a fijar más abajo.
  delete env[identidadDesktop.VARIABLE_SESION];
  if (!secreto) return { modo: 'pantalla', config, error: typeof aviso === 'string' ? aviso.slice(0, 300) : undefined };
  let t;
  try {
    t = consumirTicket({ env, secreto, reloj });
    // El usuario sigue activo y con el mismo rol en el registro de SU empresa.
    const registro = leerRegistro(raizEmpresa(config.raizMbt, t.empresa).raiz, t.empresa);
    const cuenta = registro.usuarios.find((u) => u && normalizarUsuario(u.usuario) === t.usuario && u.activo === true);
    if (!cuenta || cuenta.rol !== t.rol || !ROLES.has(t.rol) || (cuenta.credencial_version || 1) !== (t.credencial || 1)) {
      throw new ErrorAcceso('El usuario ya no está habilitado.');
    }
    if (t.motor_huella) {
      if (!sesionMotor || identidadDesktop.huella(sesionMotor) !== t.motor_huella) throw new ErrorAcceso('La sesión del Motor no corresponde a este ingreso.');
    } else if (registro.exigir_identidad === true) {
      throw new ErrorAcceso('La empresa exige identidad en el Motor. Vuelva a ingresar.');
    }
  } catch (e) { return { modo: 'pantalla', config, error: e.message }; }
  const sesion = {
    empresa: t.empresa, nombre_empresa: t.nombre_empresa, usuario: t.usuario, nombre: t.nombre, rol: t.rol, inicio: reloj(),
    credencial: t.credencial || 1, motor: Boolean(t.motor_huella),
  };
  Object.assign(env, { ATLAS_ACCESO_EMPRESA: sesion.empresa, ATLAS_ACCESO_USUARIO: sesion.usuario, ATLAS_ACCESO_ROL: sesion.rol });
  // Todo proceso del Motor que lance esta sesión la hereda (ejecutarPython, canal de operación).
  if (sesion.motor) env[identidadDesktop.VARIABLE_SESION] = sesionMotor;
  const seleccion = sesion.empresa === MBT ? { empresa: MBT }
    : { empresa: sesion.empresa, raiz_mbt: config.raizMbt, carpeta_motor: config.carpetaMotor };
  return { modo: 'sesion', config, sesion, seleccion };
}

/** Lanza otra instancia de Atlas (lanzador o sesión) con un entorno explícito. */
function lanzarAtlas({ env, secreto = null, sesionMotor = null, aviso = null, execPath = process.execPath, argsApp = [] }) {
  const entorno = { ...env };
  for (const clave of VARIABLES_SESION) delete entorno[clave];
  for (const clave of [identidadDesktop.VARIABLE_SESION, 'ATLAS_ACCESO_AVISO', 'ELECTRON_RUN_AS_NODE']) delete entorno[clave];
  if (secreto) entorno.ATLAS_ACCESO_TICKET = secreto;
  if (secreto && sesionMotor) entorno[identidadDesktop.VARIABLE_SESION] = sesionMotor;
  if (!secreto && aviso) entorno.ATLAS_ACCESO_AVISO = String(aviso).slice(0, 300);
  const hijo = spawnOriginal(execPath, argsApp, { env: entorno, detached: true, stdio: 'ignore', windowsHide: false });
  hijo.unref();
  return hijo;
}

module.exports = {
  ErrorAcceso, RUTA_REGISTRO, ROLES, ROLES_ESCRITURA, ETIQUETA_ROL, PATRON_USUARIO, ITERACIONES, TICKET_VIGENCIA_MS, VARIABLES_SESION,
  hashContrasena, verificarHash, leerConfiguracion, rutaConfiguracion, leerRegistro, rutaRegistro, raizEmpresa, normalizarUsuario,
  ubicacionClasica, configuracionExigidaPorEmpresa,
  empresasConAcceso, crearAutenticador, emitirTicket, consumirTicket, limpiarTickets, resolverArranque, lanzarAtlas, dirTickets,
};
