'use strict';
// Empresa activa de Desktop. Debe cargarse ANTES que cualquier otro módulo:
// operacion_desktop lee su configuración al cargarse e instalacion_consulta
// parchea `fs`.
//
// Cada arranque queda ligado a UNA empresa. Cambiar de empresa guarda la
// selección y relanza la aplicación: userData, almacenes y procesos del Motor
// nacen ya separados, sin estado residual de la empresa anterior.
//
// Sin selección (o con MBT) no se altera nada: mismas rutas, mismo entorno.
const fs = require('node:fs');
const path = require('node:path');
const { resolverRaizAtlas } = require('./atlas_data_dir');

const o = {
  read: fs.readFileSync.bind(fs), write: fs.writeFileSync.bind(fs), rename: fs.renameSync.bind(fs),
  mkdir: fs.mkdirSync.bind(fs), exists: fs.existsSync.bind(fs), readdir: fs.readdirSync.bind(fs),
  real: (fs.realpathSync.native || fs.realpathSync).bind(fs),
};
const MBT = 'mbt';
const CARPETA_EMPRESAS = 'Atlas_empresas';
const RUTA_MARCA = ['catalogos_privados', 'empresa_identidad.json'];
const PATRON_ID = /^[a-z][a-z0-9-]{1,38}[a-z0-9]$/;
const CREDENCIAL = /TOKEN|SECRET|API_KEY|CREDENTIAL/i;

class ErrorEmpresa extends Error {}

function esDirectorio(ruta) {
  try { return Boolean(ruta) && o.readdir(ruta) !== undefined; } catch (_) { return false; }
}

/** Identidad verificada. Lanza si la carpeta no es realmente de esa empresa. */
function identidad(raizMbt, id) {
  if (!PATRON_ID.test(id) || id === MBT) throw new ErrorEmpresa(`identificador inválido: ${id}`);
  const base = path.join(path.dirname(raizMbt), CARPETA_EMPRESAS);
  const raiz = path.join(base, id);
  if (!esDirectorio(raiz)) throw new ErrorEmpresa('la carpeta de la empresa no existe');
  if (o.real(raiz).toLowerCase() !== path.join(o.real(base), id).toLowerCase()) throw new ErrorEmpresa('la carpeta es un enlace a otra ubicación');
  let marca;
  try { marca = JSON.parse(o.read(path.join(raiz, ...RUTA_MARCA), 'utf8')); }
  catch (_) { throw new ErrorEmpresa('marca de empresa ausente o ilegible'); }
  if (!marca || marca.version !== 1 || marca.empresa_id !== id) throw new ErrorEmpresa('la marca pertenece a otra empresa');
  return { id, nombre: String(marca.nombre || id), raiz };
}

function listarEmpresas(raizMbt) {
  const lista = [{ id: MBT, nombre: 'MBT' }];
  const base = path.join(path.dirname(raizMbt), CARPETA_EMPRESAS);
  if (!esDirectorio(base)) return lista;
  for (const nombre of o.readdir(base).sort()) {
    try { const { id, nombre: visible } = identidad(raizMbt, nombre); lista.push({ id, nombre: visible }); }
    catch (_) { /* una carpeta inválida no se ofrece */ }
  }
  return lista;
}

function crear(env = process.env) {
  let estado = { empresa: MBT, nombre: 'MBT' };
  let original = null;
  // Sesión con usuario (acceso_desktop.js). Con sesión, la empresa llega
  // explícita para ESTE proceso y nunca se toca la selección compartida.
  let sesion = null;

  const local = () => path.join(env.LOCALAPPDATA || '', 'Atlas');
  const rutaSeleccion = () => path.join(local(), 'desktop_empresa_activa.json');

  function leerSeleccion() {
    let texto;
    try { texto = o.read(rutaSeleccion(), 'utf8'); }
    catch (e) { if (e.code === 'ENOENT') return { empresa: MBT }; throw new ErrorEmpresa('selección de empresa ilegible'); }
    let valor;
    try { valor = JSON.parse(texto); } catch (_) { throw new ErrorEmpresa('selección de empresa ilegible'); }
    if (!valor || typeof valor.empresa !== 'string') throw new ErrorEmpresa('selección de empresa inválida');
    return valor;
  }

  function fijarEntorno(empresa, raizMbt) {
    original = { ...env };
    const localEmpresa = path.join(local(), 'empresas', empresa.id);
    const desktop = path.join(localEmpresa, 'desktop');
    const sufijo = `__${empresa.id.toUpperCase().replace(/-/g, '_')}`;
    // Sólo las credenciales propias de la empresa; el Motor las toma por su sufijo.
    for (const clave of Object.keys(env)) if (CREDENCIAL.test(clave) && !clave.endsWith(sufijo)) delete env[clave];
    // Las consultas corren con os.putenv prohibido: el Motor debe recibirlo listo.
    const tokenPropio = env[`ATLAS_CLOUD_MOTOR_TOKEN${sufijo}`];
    if (tokenPropio) env.ATLAS_CLOUD_MOTOR_TOKEN = tokenPropio;
    Object.assign(env, {
      ATLAS_EMPRESA_ID: empresa.id, ATLAS_RAIZ_MBT: raizMbt, ATLAS_DATA_DIR: empresa.raiz,
      ATLAS_CATALOGOS_DIR: path.join(empresa.raiz, ...RUTA_MARCA.slice(0, 1)),
      ATLAS_CACHE_DIR: path.join(localEmpresa, 'cache'),
      ATLAS_DIAGNOSTICO_DIR: path.join(localEmpresa, 'diagnostico'),
      ATLAS_PULL_LOG_DIR: path.join(localEmpresa, 'logs', 'pull_ciclos'),
      ATLAS_OPERACION_CONFIG: path.join(localEmpresa, 'desktop_operacion.json'),
      ATLAS_PULL_AUTORIZACION: path.join(localEmpresa, 'pull_autorizacion.json'),
      ATLAS_USER_DATA_PATH: desktop, ATLAS_CONFIG_PATH: path.join(desktop, 'config.json'),
    });
    return desktop;
  }

  /**
   * Aplica la selección guardada o, con sesión de acceso, la selección
   * explícita de este proceso. Nunca cae a MBT en silencio si falla.
   */
  function aplicar(seleccionExplicita = null, sesionActiva = null) {
    sesion = sesionActiva || null;
    let seleccion;
    try { seleccion = seleccionExplicita || leerSeleccion(); }
    catch (e) { estado = { empresa: '?', nombre: '?', bloqueo: e.message }; return estado; }
    if (seleccion.empresa === MBT) {
      // Una identidad heredada del entorno contradiría a esta sesión MBT.
      delete env.ATLAS_EMPRESA_ID; delete env.ATLAS_RAIZ_MBT;
      estado = { empresa: MBT, nombre: 'MBT' };
      return estado;
    }
    try {
      const raizMbt = esDirectorio(seleccion.raiz_mbt) ? path.resolve(seleccion.raiz_mbt)
        : resolverRaizAtlas({ env: { ...env, ATLAS_DATA_DIR: '' } });
      if (!raizMbt) throw new ErrorEmpresa('no se encontró la carpeta de Atlas');
      const empresa = identidad(raizMbt, seleccion.empresa);
      const desktop = fijarEntorno(empresa, raizMbt);
      o.mkdir(desktop, { recursive: true });
      // Lo único compartido es el Motor: un solo código para todas las empresas.
      const config = path.join(desktop, 'config.json');
      if (seleccion.carpeta_motor && !o.exists(config)) o.write(config, JSON.stringify({ carpetaProyectoPython: seleccion.carpeta_motor }), 'utf8');
      estado = { empresa: empresa.id, nombre: empresa.nombre, raiz: empresa.raiz, raizMbt };
    } catch (e) {
      estado = { empresa: seleccion.empresa, nombre: seleccion.empresa, bloqueo: e.message };
    }
    return estado;
  }

  function guardarSeleccion(valor) {
    o.mkdir(local(), { recursive: true });
    const temporal = `${rutaSeleccion()}.${process.pid}.tmp`;
    o.write(temporal, JSON.stringify(valor), 'utf8');
    o.rename(temporal, rutaSeleccion());
  }

  /** El relanzamiento hereda el entorno: se devuelve el original. */
  function restaurarEntorno() {
    if (!original) return;
    for (const clave of Object.keys(env)) if (!(clave in original)) delete env[clave];
    Object.assign(env, original);
    original = null;
  }

  function cambiar({ empresa, raizMbt, motor, app }) {
    guardarSeleccion(empresa === MBT ? { empresa: MBT } : { empresa, raiz_mbt: raizMbt, carpeta_motor: motor || '' });
    restaurarEntorno();
    app.relaunch();
    app.quit();
  }

  function titulo(base) {
    if (sesion) return `[${estado.nombre} · ${sesion.nombre}] ${base}`;
    return estado.empresa === MBT ? base : `[${estado.nombre}] ${base}`;
  }

  /** Entorno previo a fijar la empresa: el que debe heredar otra instancia de Atlas. */
  function entornoOriginal() { return { ...(original || env) }; }

  // Con sesión, cambiar de empresa = otra ventana/proceso con su propio acceso.
  function menuSesion({ Menu, dialog, app, ventana }) {
    const acceso = require('./acceso_desktop');
    const argsApp = process.argv.slice(1);
    const abrirAcceso = () => acceso.lanzarAtlas({ env: entornoOriginal(), argsApp });
    return Menu.buildFromTemplate([{
      label: 'Sesión',
      submenu: [
        { label: `${sesion.nombre} (${sesion.usuario}) · ${estado.nombre}`, enabled: false },
        { label: `Permiso: ${acceso.ETIQUETA_ROL[sesion.rol] || 'solo consulta'}`, enabled: false },
        { type: 'separator' },
        { label: 'Abrir otra empresa…', click: () => abrirAcceso() },
        {
          label: 'Cerrar sesión',
          click: () => {
            const respuesta = dialog.showMessageBoxSync(ventana, {
              type: 'question', buttons: ['Cerrar sesión', 'Cancelar'], defaultId: 1, cancelId: 1,
              title: 'Cerrar sesión', message: `¿Cerrar la sesión de ${sesion.nombre} en ${estado.nombre}?`,
              detail: 'Solo se cierra esta ventana. Las sesiones de otras empresas siguen abiertas.',
            });
            if (respuesta !== 0) return;
            abrirAcceso();
            app.quit();
          },
        },
      ],
    }]);
  }

  /** Con una sola empresa no hay menú: MBT se ve igual que siempre. */
  function menu({ Menu, dialog, app, ventana, raiz, motor }) {
    if (sesion) return menuSesion({ Menu, dialog, app, ventana });
    const raizMbt = estado.raizMbt || raiz;
    if (!raizMbt) return null;
    let lista;
    try { lista = listarEmpresas(raizMbt); } catch (_) { return null; }
    if (lista.length < 2) return null;
    const construir = () => Menu.buildFromTemplate([{
      label: 'Empresa',
      submenu: lista.map(({ id, nombre }) => ({
        label: nombre, type: 'radio', checked: id === estado.empresa,
        click: () => {
          if (id === estado.empresa) return;
          const respuesta = dialog.showMessageBoxSync(ventana, {
            type: 'question', buttons: ['Cambiar', 'Cancelar'], defaultId: 1, cancelId: 1,
            title: 'Cambiar de empresa', message: `¿Cambiar a ${nombre}?`,
            detail: 'Atlas se cerrará y se abrirá con los datos de esa empresa.',
          });
          if (respuesta === 0) cambiar({ empresa: id, raizMbt, motor, app });
          else Menu.setApplicationMenu(construir());
        },
      })),
    }]);
    return construir();
  }

  /** ``true`` si no debe abrirse la ventana: la empresa elegida no es utilizable. */
  function resolverBloqueo({ dialog, app }) {
    if (!estado.bloqueo) return false;
    if (sesion) {
      dialog.showMessageBoxSync({
        type: 'error', buttons: ['Volver al acceso'], title: 'No se puede abrir la empresa',
        message: `No se puede abrir la empresa ${estado.empresa}.`, detail: estado.bloqueo,
      });
      require('./acceso_desktop').lanzarAtlas({ env: entornoOriginal(), argsApp: process.argv.slice(1) });
      app.quit();
      return true;
    }
    const respuesta = dialog.showMessageBoxSync({
      type: 'error', buttons: ['Abrir MBT', 'Cerrar'], defaultId: 1, cancelId: 1,
      title: 'No se puede abrir la empresa', message: `No se puede abrir la empresa ${estado.empresa}.`, detail: estado.bloqueo,
    });
    if (respuesta === 0) cambiar({ empresa: MBT, app });
    else app.quit();
    return true;
  }

  return { aplicar, titulo, menu, resolverBloqueo, restaurarEntorno, cambiar, entornoOriginal, sesionActual: () => sesion, estadoActual: () => estado, rutaSeleccion };
}

module.exports = { ...crear(), crear, identidad, listarEmpresas, MBT };
