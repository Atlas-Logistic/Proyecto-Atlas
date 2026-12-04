// Atlas — Registro de viajes (aplicación de escritorio)
// Este archivo crea la ventana de la app, carga la interfaz, y además
// lee automáticamente el reporte más reciente desde la carpeta fija
// configurada por el usuario (ver configuracion_usuario.js — vive en
// electron-store, no en config.json, para sobrevivir reinstalaciones) —
// así no hay que "Elegir archivo" cada vez que se abre la app.

// Primero de todo: acceso con usuario (inactivo sin desktop_acceso.json; ver
// acceso_desktop.js). Sin sesión válida este proceso es solo el lanzador de
// la pantalla de acceso y no carga ningún módulo de datos.
const accesoDesktop = require('./src/acceso_desktop');
const arranqueAcceso = accesoDesktop.resolverArranque();
if (arranqueAcceso.modo === 'pantalla') {
  require('./src/acceso_ventana').iniciar(arranqueAcceso);
  return;
}
// Luego fija la empresa de este arranque (ver empresa_desktop.js). Con
// sesión, la empresa es la del usuario y no la selección compartida.
const empresaDesktop = require('./src/empresa_desktop');
empresaDesktop.aplicar(arranqueAcceso.seleccion, arranqueAcceso.sesion);
const operacionDesktop = require('./src/operacion_desktop');
const ingresoEmpresa = require('./src/ingreso_empresa');
const modoConsulta = require('./src/instalacion_consulta');
if (modoConsulta.sintetica) {
  const p = require('path');
  for (const clave of ['ATLAS_DATA_DIR', 'ATLAS_USER_DATA_PATH', 'ATLAS_CONFIG_PATH']) {
    const valor = process.env[clave];
    if (!valor || !p.resolve(valor).toLowerCase().startsWith(modoConsulta.sintetica.toLowerCase() + p.sep)) {
      if (!(clave === 'ATLAS_DATA_DIR' && valor === modoConsulta.sintetica)) throw new Error('Perfil sintético: ruta inválida ' + clave);
    }
  }
}
const { app, BrowserWindow, Menu, ipcMain, dialog } = require('electron');
// Identidad (sesión con usuario): ANTES de registrar cualquier handler IPC,
// para que ninguna lectura ni escritura se sirva sin acceso vigente.
let sesionAcceso = null;
if (arranqueAcceso.modo === 'sesion') {
  try {
    sesionAcceso = require('./src/sesion_acceso_main').instalar({
      app, ipcMain, BrowserWindow, arranque: arranqueAcceso, entornoOriginal: empresaDesktop.entornoOriginal,
    });
  } catch (_) { /* empresa no utilizable: resolverBloqueo no abre ventana */ }
}
if (modoConsulta.sintetica) app.setPath('temp', require('path').join(modoConsulta.sintetica, 'temp'));
const path = require('path');
const fs = require('fs');
const crypto = require('crypto');
const os = require('os');
const Store = require('electron-store');
const { estadoCatalogos, cargarCatalogosResumen } = require('./src/catalog_status');
const { registrarIpcCatalogos } = require('./src/catalogos_ipc');
const { crearCacheFichasCatalogos } = require('./src/fichas_catalogos_cache');
const { registrarIpcFichasDocumentales } = require('./src/fichas_documentales_almacen');
const { registrarIpcObservacionesManuales } = require('./src/observaciones_manual_ipc');
const { instalarPoliticaRed } = require('./src/network_policy');
const { crearVistaPreviaMBTPDF } = require('./src/vista_previa_mbt_pdf_main');
const { descargarGuiaMobilePDF } = require('./src/guia_mobile_pdf');
const { obtenerUltimasPosicionesGps } = require('./src/gps_logic');
const { obtenerTile } = require('./src/mapa_tiles_logic');
const { leerConfiguracionDesdeAlmacen, escribirConfiguracionEnAlmacen, migrarHaciaRaizPortableSiCorresponde } = require('./src/configuracion_usuario');
const { resolverRaizAtlas } = require('./src/atlas_data_dir');
const { leerEstadoOperacion } = require('./src/estado_operacion');
const { leerFirmaOperacion } = require('./src/firma_operacion');
const { rutaRegistroVistos, leerRegistroVistos, marcarVistos } = require('./src/mobile_vistos');
const { leerChoferesConfirmados, anotarNombresConfirmados } = require('./src/chofer_identidad_mobile');
const { leerIncidenciasDocumentales } = require('./src/incidencias_documentales');
const { leerTerritorioChile } = require('./src/territorio_chile');
const {
  resolverEvidenciaComoDataUrl, leerEvidenciasAdicionales, archivoParaGuardar, preferirVersionOrientada,
} = require('./src/evidencia_documental');
const { construirAlmacenSeguro } = require('./src/almacen_seguro');
const { resolverEntorno, validarRutasPreactivacion } = require('./src/preactivacion_config');
const {
  TIPO_EVENTO_POR_TAG,
  leerEventosOperacionalesCanonicos,
  proyectarComoObservaciones,
} = require('./src/eventos_operacionales_canonicos');

const entornoAtlas = resolverEntorno();
if (entornoAtlas.userData) {
  app.setPath('userData', entornoAtlas.userData);
}
// Con sesión de acceso: una sola ventana por empresa (el bloqueo de Electron
// se basa en userData, que ya es propio de cada empresa). Otra empresa abre
// su propio proceso y no se ve afectada.
const instanciaPropia = arranqueAcceso.modo !== 'sesion' || app.requestSingleInstanceLock();
if (!instanciaPropia) app.quit();
if (entornoAtlas.preactivacion) {
  const raizTemporal = process.env.ATLAS_PREACTIVACION_ROOT || '';
  validarRutasPreactivacion(entornoAtlas, raizTemporal);
  console.log(`[Atlas preactivación] userData=${entornoAtlas.userData}`);
  console.log(`[Atlas preactivación] config=${entornoAtlas.config}`);
}

let ventanaPrincipal = null;

function enviarAVentana(canal, datos) {
  if (ventanaPrincipal && !ventanaPrincipal.isDestroyed()) {
    ventanaPrincipal.webContents.send(canal, datos);
  }
}

// Bloque BUG QUE INTERRUMPE (config local corrupta) -- ver src/almacen_
// seguro.js para la causa raíz completa y el mecanismo de resguardo. Una
// preferencia local dañada (JSON inválido) ya no debe poder impedir
// abrir Atlas -- cualquier OTRO error (permisos, disco lleno, etc.)
// sigue siendo fatal tal cual, nunca se oculta.
function crearAlmacenSeguro(opciones) {
  return construirAlmacenSeguro({
    nombre: opciones.name || 'config',
    rutaUserData: app.getPath('userData'),
    construir: () => new Store(opciones),
  });
}

// Las notas manuales son datos propios de Desktop, separados de los eventos
// operacionales del Motor. electron-store las persiste por transporte en
// userData, fuera de la instalación y durable tras reinstalaciones/updates.
const almacenObservaciones = crearAlmacenSeguro({ name: 'observaciones' });
const almacenGps = crearAlmacenSeguro({ name: 'gps_config' });
// carpetaProyectoPython/carpetaReportes/carpetaCatalogos vivian en
// config.json, junto al ejecutable. El instalador incluye ese archivo
// como extraResources y lo reescribe con la plantilla vacia en CADA
// instalacion o actualizacion (no solo instalaciones nuevas) -- eso
// causo perder la configuracion dos veces. Ahora viven aca, en
// electron-store/userData, igual que gps_config, que ya sobrevive
// actualizaciones sin problema.
const almacenConfiguracionUsuario = crearAlmacenSeguro({ name: 'config_usuario' });
const almacenRaizAtlas = crearAlmacenSeguro({ name: 'raiz_atlas' });
modoConsulta.configurarRaices(() => {
  let config = {};
  try { config = JSON.parse(fs.readFileSync(rutaConfigActual(), 'utf8')); } catch (error) {
    if (error.code !== 'ENOENT' && !(error instanceof SyntaxError)) throw error;
  }
  const campos = ['carpetaProyectoPython', 'carpetaReportes', 'carpetaCatalogos'];
  // Store.get puede ejecutar mkdirSync incluso al leer. Dentro del guard
  // se leen los JSON ya persistidos directamente para evitar reentrancia.
  const leerPreferencias = ruta => {
    try { return JSON.parse(fs.readFileSync(ruta, 'utf8')); }
    catch (e) { if (e.code === 'ENOENT' || e instanceof SyntaxError) return {}; throw e; }
  };
  const preferencias = leerPreferencias(almacenConfiguracionUsuario.path);
  const raizGuardada = leerPreferencias(almacenRaizAtlas.path);
  const guardadas = campos.map(campo => preferencias[campo] || '');
  return [...guardadas, resolverRaizAtlas({ configurada: raizGuardada.ruta || '' }),
    config.carpetaProyectoPython, config.carpetaReportes, config.carpetaCatalogos, process.env.ATLAS_DATA_DIR];
});
const decisionesObraEnCurso = new Set();
// Bloque CORRECCIÓN HUMANA DE DESTINO -- "Corregir destino" (Logística):
// mismo criterio de reentrancia que `decisionesObraEnCurso`, por guía en
// vez de por decisión (todavía no existe ningún `decisionId` cuando se
// pide esto -- ver `atlas:forzar-correccion-destino`).
const correccionesDestinoEnCurso = new Set();

// Bloque INCIDENCIAS OPERACIONALES V1.2 -- WIRING DESKTOP: token en
// memoria (NUNCA un archivo nuevo -- el proceso principal ya vive
// mientras dura la sesión) que ata cada propuesta ya previsualizada a
// las acciones EXACTAS que Desktop mostró. "Confirmar cambios" nunca
// envía de vuelta el lote (evita que la ventana pueda mandar algo
// distinto de lo que el humano vio) -- sólo el token; el proceso
// principal reenvía las acciones guardadas al CLI de confirmación.
// Motor (`confirmar_lote_incidencias`/`aplicar_lote`) igual re-valida
// cada guía contra el reporte vigente antes de escribir, así que esto
// es una capa adicional, no la única defensa.
const propuestasIncidenciasPendientes = new Map(); // token -> { acciones, creadoEn }
const TTL_PROPUESTA_INCIDENCIAS_MS = 30 * 60 * 1000; // 30 minutos

// B1 operador: el preview pendiente vive en el Motor, por conversación
// (`atlas_core.b1_operador`). Desktop sólo reenvía texto + conversación.
const PATRON_CONVERSACION_B1 = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/;

function limpiarPropuestasIncidenciasVencidas() {
  const ahora = Date.now();
  for (const [token, entrada] of propuestasIncidenciasPendientes) {
    if (ahora - entrada.creadoEn > TTL_PROPUESTA_INCIDENCIAS_MS) propuestasIncidenciasPendientes.delete(token);
  }
}

function respuestaErrorSegura(error) {
  return { ok: false, error: error && error.message ? error.message : 'Error desconocido.' };
}

function hashSha256(contenido) {
  return crypto.createHash('sha256').update(contenido).digest('hex');
}

if (entornoAtlas.preactivacion) {
  ipcMain.handle('atlas:preactivacion-guardar-excel', (_event, bytes) => {
    const destino = path.join(
      process.env.ATLAS_PREACTIVACION_ROOT,
      'exportaciones',
      'atlas_viajes_preactivacion.xlsx'
    );
    fs.writeFileSync(destino, Buffer.from(bytes));
    return { ok: true, archivo: path.basename(destino), hash: hashSha256(Buffer.from(bytes)) };
  });
  ipcMain.handle('atlas:preactivacion-finalizar', async (_event, resultado) => {
    const ruta = process.env.ATLAS_PREACTIVACION_RESULTADO;
    if (!ruta) throw new Error('Falta ATLAS_PREACTIVACION_RESULTADO.');
    if (ventanaPrincipal && !ventanaPrincipal.isDestroyed()) {
      const captura = await ventanaPrincipal.webContents.capturePage();
      fs.writeFileSync(
        path.join(process.env.ATLAS_PREACTIVACION_ROOT, 'logs', 'main_real_1366x768.png'),
        captura.toPNG()
      );
    }
    fs.writeFileSync(ruta, JSON.stringify(resultado, null, 2) + '\n', 'utf8');
    setTimeout(() => app.quit(), 100);
    return { ok: true };
  });
}

function rutaConfigActual() {
  if (entornoAtlas.config) return entornoAtlas.config;
  // En modo prueba (npm start), config.json vive junto a este archivo.
  // Ya instalada, vive un nivel arriba de la carpeta "resources", junto
  // al .exe, para que se pueda editar sin tocar el instalador.
  if (app.isPackaged) {
    return path.join(process.resourcesPath, '..', 'config.json');
  }
  return path.join(__dirname, 'config.json');
}

function leerConfiguracion() {
  // Modo preactivacion (pruebas E2E controladas): sigue usando el archivo
  // explicito que la propia prueba prepara y verifica, sin tocar el
  // almacen persistente real.
  if (entornoAtlas.preactivacion) {
    const rutaConfig = rutaConfigActual();
    try {
      const contenido = fs.readFileSync(rutaConfig, 'utf-8');
      return JSON.parse(contenido);
    } catch (error) {
      console.error('No se pudo leer config.json:', error.message);
      return { carpetaReportes: '' };
    }
  }
  const configuracion = leerConfiguracionDesdeAlmacen(almacenConfiguracionUsuario, rutaConfigActual());
  return migrarHaciaRaizPortableSiCorresponde(almacenConfiguracionUsuario, configuracion, resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') }));
}

function escribirConfiguracion(configuracion) {
  if (entornoAtlas.preactivacion) {
    const rutaConfig = rutaConfigActual();
    fs.writeFileSync(rutaConfig, JSON.stringify(configuracion, null, 2) + '\n', 'utf-8');
    return;
  }
  escribirConfiguracionEnAlmacen(almacenConfiguracionUsuario, configuracion);
}

function leerArchivoSiExiste(rutaCompleta) {
  try {
    if (!fs.existsSync(rutaCompleta)) {
      return { existe: false, contenido: null };
    }
    const contenido = fs.readFileSync(rutaCompleta, 'utf-8');
    return { existe: true, contenido };
  } catch (error) {
    return { existe: false, contenido: null, error: error.message };
  }
}

// Bloque P2 ARRANQUE -- lectura local compartida por la carga automática
// completa y por el "fast-path" de apertura (ver `atlas:cargar-local-
// rapido` más abajo): arma la MISMA respuesta a partir de lo que ya está
// en disco, sin decidir todavía si corresponde reconciliar. `reconciliacion`
// se agrega aparte por cada llamador (uno la corre de verdad, el otro la
// deja en `null` a propósito).
function leerEstadoLocalParaCarga(raizAtlas) {
  // Bloque REFRESCO AUTOMÁTICO DESKTOP -- firma leída ANTES que los
  // archivos: si el runner Mobile publica algo mientras se leen, la firma
  // registrada queda vieja y el vigilante vuelve a refrescar (nunca al
  // revés: nunca se registra una firma más nueva que los datos cargados).
  const firma = leerFirmaOperacion(raizAtlas);
  const estadoOperacion = leerEstadoOperacion(raizAtlas);
  const csvDemoDesarrollo = !app.isPackaged
    ? String(process.env.ATLAS_DESARROLLO_CSV_DEMO || '').trim()
    : '';
  const carpeta = csvDemoDesarrollo
    ? path.dirname(csvDemoDesarrollo)
    : (estadoOperacion.ok ? estadoOperacion.reporteVigente : '');

  const rutaViajes = csvDemoDesarrollo || path.join(carpeta, 'viajes.csv');
  const rutaSinTransporte = path.join(carpeta, 'documentos_sin_transporte.csv');

  const viajes = leerArchivoSiExiste(rutaViajes);
  const sinTransporte = leerArchivoSiExiste(rutaSinTransporte);
  const rutaDecisiones = estadoOperacion.ok ? estadoOperacion.decisionesPendientes : null;
  const decisionesPendientes = rutaDecisiones ? leerArchivoSiExiste(rutaDecisiones) : { existe: false, contenido: null };

  // Bloque MENSAJE DESKTOP VERAZ -- `pendientes_tecnicos.json` (contador
  // de reintentos por guia). Ruta fija dentro de la raiz operacional; no
  // figura en `estado_operacion.json` pero siempre vive junto al dataset.
  const rutaPendientesTecnicos = raizAtlas
    ? path.join(raizAtlas, 'operacion', 'actual', 'pendientes_tecnicos.json')
    : null;
  const pendientesTecnicos = rutaPendientesTecnicos
    ? leerArchivoSiExiste(rutaPendientesTecnicos)
    : { existe: false, contenido: null };

  return {
    carpetaConfigurada: carpeta,
    demoDesarrollo: Boolean(csvDemoDesarrollo),
    raizAtlas,
    estadoOperacion,
    viajes: { ...viajes, ruta: rutaViajes },
    sinTransporte: { ...sinTransporte, ruta: rutaSinTransporte },
    decisionesPendientes: { ...decisionesPendientes, ruta: rutaDecisiones },
    pendientesTecnicos: { ...pendientesTecnicos, ruta: rutaPendientesTecnicos },
    firma,
  };
}

// Cuando la ventana pida "cargar automático", buscamos los 2 archivos
// en la carpeta configurada y se los entregamos ya leídos -- reconciliando
// primero de verdad (lo usan la reconciliación en segundo plano tras
// aplicar una decisión y la asociación de un envío Mobile; "Refrescar
// datos" usa `atlas:cargar-local-rapido`, como el vigilante).
ipcMain.handle('atlas:modo-operacion', () => ({ soloConsulta: !modoConsulta.sintetica && !operacionDesktop.estado().autorizada, preparada: operacionDesktop.estado().preparada, sintetica: Boolean(modoConsulta.sintetica) }));
ipcMain.handle('atlas:cargar-automatico', async () => {
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  const reconciliacion = null;
  return { ...leerEstadoLocalParaCarga(raizAtlas), reconciliacion };
});

// Bloque P2 ARRANQUE -- FAST-PATH: causa raíz medida (perfil P2, dataset
// real): abrir Atlas bloqueaba ~90 s porque `atlas:cargar-automatico`
// SIEMPRE esperaba `reconciliar_estado_derivado.py` completo (spawn +
// import + batería) ANTES de mostrarle a Javier el reporte que Atlas ya
// tenía. Esa reconciliación es necesaria (hay operaciones reales con algo
// siempre pendiente en algún viaje), pero Javier no necesita ESPERARLA
// para ver el estado ya reconciliado de la última vez -- exactamente el
// mismo principio ya probado en "aplicar decisión" (Fase 1 liviana +
// Fase 2 en segundo plano, ver `atlas:cargar-decisiones-pendientes`).
// Esta lectura es puramente local (mismos archivos que `atlas:cargar-
// automatico`, ningún subproceso) -- si el reporte no existe o está
// vacío, el renderer ya sabe mostrar "sin reporte" (mismo camino de
// siempre); si existe pero está desactualizado, la reconciliación real
// que el renderer dispara justo después (en segundo plano, sin bloquear)
// lo pone al día -- nunca se sustituye el comportamiento completo, sólo
// se deja de esperarlo para el primer render.
ipcMain.handle('atlas:cargar-local-rapido', () => {
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  return { ...leerEstadoLocalParaCarga(raizAtlas), reconciliacion: null };
});

// Bloque DESACOPLAR BANDEJA DE DECISIONES DE RECONCILIACIÓN GLOBAL --
// causa raíz medida (diagnóstico previo): `aplicar_decision_obra` (Motor)
// ya deja `decisiones_pendientes.json` correcto y completo ANTES de que
// `aplicar_decision_pendiente.py` termine -- pero Desktop sólo volvía a
// leerlo dentro de `atlas:cargar-automatico`, que primero corre
// `reconciliar_estado_derivado.py` (segunda batería completa de
// revalidadores + reporte nuevo, ~22s en copia / mucho más contra G:
// real) -- la tarjeta esperaba esa reconciliación entera para
// desaparecer, aunque el archivo que la determina ya estaba al día.
// Este handler es una lectura PURAMENTE local (misma resolución de ruta
// que `atlas:cargar-automatico`, vía `leerEstadoOperacion` -- síncrono,
// sin subproceso) -- nunca ejecuta Motor, nunca escribe nada.
ipcMain.handle('atlas:cargar-decisiones-pendientes', () => {
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  const estadoOperacion = leerEstadoOperacion(raizAtlas);
  const rutaDecisiones = estadoOperacion.ok ? estadoOperacion.decisionesPendientes : null;
  const decisionesPendientes = rutaDecisiones ? leerArchivoSiExiste(rutaDecisiones) : { existe: false, contenido: null };
  return { decisionesPendientes: { ...decisionesPendientes, ruta: rutaDecisiones } };
});

registrarIpcCatalogos({
  ipcMain, leerConfiguracion, estadoCatalogos, cargarCatalogosResumen,
});

// Bloque REFRESCO AUTOMÁTICO DESKTOP -- firma barata de la operación
// vigente para el vigilante del renderer. Sólo lectura: nunca ejecuta
// Motor, nunca escribe (ver src/firma_operacion.js).
ipcMain.handle('atlas:firma-operacion', () => {
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  return leerFirmaOperacion(raizAtlas);
});

// Bloque GUÍAS MÓVILES -- registro local "nuevo/visto". Vive SIEMPRE en
// la carpeta de datos de la app (userData, local a este equipo), nunca en
// la raíz operacional (G:) -- `rutaRegistroVistos` lo rechaza.
function rutaMobileVistos() {
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  return rutaRegistroVistos(app.getPath('userData'), raizAtlas);
}

ipcMain.handle('atlas:mobile-vistos-leer', () => {
  try {
    return { ok: true, registro: leerRegistroVistos(rutaMobileVistos()) };
  } catch (error) {
    return { ok: false, error: error.message };
  }
});

ipcMain.handle('atlas:mobile-vistos-marcar', (event, ids) => {
  try {
    const lista = Array.isArray(ids) ? ids.map((id) => String(id || '')).filter(Boolean).slice(0, 5000) : [];
    return { ok: true, registro: marcarVistos(rutaMobileVistos(), lista) };
  } catch (error) {
    return { ok: false, error: error.message };
  }
});

ipcMain.handle('atlas:estado-operacion-vigente', () => {
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  return leerEstadoOperacion(raizAtlas);
});

// MOTOR DE EVIDENCIA FASE 4: pestaña Incidencias Documentales -- solo
// lectura, el único escritor es Motor (CONFIRMAR_ALIAS / auto-resolución).
ipcMain.handle('atlas:cargar-incidencias-documentales', () => {
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  return leerIncidenciasDocumentales(raizAtlas);
});

const { descarteActivo } = require('./src/revision_mobile');
ipcMain.handle('atlas:cargar-envios-mobile-pendientes', async () => {
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  const carpeta = path.join(raizAtlas, 'operacion', 'mobile', 'envios');
  if (!fs.existsSync(carpeta)) return { ok: true, pendientes: [] };
  const pendientes = [];
  const descartados = [];
  for (const nombre of await fs.promises.readdir(carpeta)) {
    try {
      const directorio = path.join(carpeta, nombre);
      const registro = JSON.parse(await fs.promises.readFile(path.join(directorio, 'envio.json'), 'utf8'));
      if (descarteActivo(raizAtlas, registro)) { descartados.push(registro); continue; }
      if (registro.estado !== 'REQUIERE_REVISION') continue;
      const foto = path.join(directorio, path.basename(String(registro.foto_original || '')));
      if (!foto.startsWith(directorio + path.sep) || !fs.existsSync(foto)) continue;
      // Drive puede descargar el original bajo demanda: esperar sin bloquear la ventana.
      await fs.promises.readFile(foto);
      // Orientación normalizada por el Motor, si existe (si no, la original).
      const mostrada = preferirVersionOrientada(raizAtlas, { ruta: foto, mime: registro.imagen_mime });
      const bytes = await fs.promises.readFile(mostrada.ruta);
      pendientes.push({ ...registro, foto_data_url: `data:${mostrada.mime};base64,${bytes.toString('base64')}` });
    } catch (error) {
      console.error('Envío Mobile inválido omitido:', nombre, error.message);
    }
  }
  return { ok: true, pendientes, descartados };
});

// Bloque R5 E/F: pestaña "Envíos Mobile" -- historial COMPLETO (todos los
// estados), a diferencia de 'atlas:cargar-envios-mobile-pendientes' (sólo
// REQUIERE_REVISION, usado dentro de Revisión de Atlas). Mismo contrato
// M1 Mobile, misma carpeta -- nunca un segundo flujo de ingesta.
ipcMain.handle('atlas:cargar-envios-mobile-historial', () => {
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  const carpeta = path.join(raizAtlas, 'operacion', 'mobile', 'envios');
  if (!fs.existsSync(carpeta)) return { ok: true, envios: [] };
  const envios = [];
  for (const nombre of fs.readdirSync(carpeta)) {
    try {
      const directorio = path.join(carpeta, nombre);
      const registro = JSON.parse(fs.readFileSync(path.join(directorio, 'envio.json'), 'utf8'));
      // Bloque DESKTOP-1: NO se incrusta la foto en base64 acá -- con
      // cientos/miles de guías, cargar todos los JPEG en un array vuelve
      // impracticable la pestaña. La foto se pide bajo demanda al
      // expandir un grupo (`atlas:cargar-foto-mobile`). Sólo se informa
      // si existe, para que el renderer decida si ofrecer "Ver foto".
      const foto = path.join(directorio, path.basename(String(registro.foto_original || '')));
      const fotoDisponible = foto.startsWith(directorio + path.sep) && fs.existsSync(foto);
      envios.push({ ...registro, foto_disponible: fotoDisponible });
    } catch (error) {
      console.error('Envío Mobile inválido omitido del historial:', nombre, error.message);
    }
  }
  envios.sort((a, b) => String(b.capturado_en || b.recibido_en || '').localeCompare(String(a.capturado_en || a.recibido_en || '')));
  // Nombre confirmado del chofer que envió (catálogo privado, por su
  // `chofer_id` autenticado); el renderer nunca recibe los RUT del catálogo.
  const choferesConfirmados = leerChoferesConfirmados(leerConfiguracion().carpetaCatalogos || '');
  return { ok: true, envios: anotarNombresConfirmados(envios, choferesConfirmados) };
});

// Bloque DESKTOP-1: foto original de UN envío Mobile, bajo demanda
// (`atlas:cargar-envios-mobile-historial` ya no la incrusta). Mismo
// resguardo de ruta que los otros lectores de esta carpeta: el id sólo
// puede ser un nombre de directorio directo bajo `operacion/mobile/envios`
// (nunca `..`, nunca separadores), y la foto tiene que quedar dentro de
// ese directorio.
ipcMain.handle('atlas:cargar-foto-mobile', (_event, envioId) => {
  try {
    const idCrudo = String(envioId || '');
    const id = path.basename(idCrudo);
    if (!id || id === '.' || id === '..' || id !== idCrudo) {
      return { ok: false, error: 'Identificador de envío inválido.' };
    }
    const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
    const carpetaBase = path.join(raizAtlas, 'operacion', 'mobile', 'envios');
    const directorio = path.join(carpetaBase, id);
    if (!directorio.startsWith(carpetaBase + path.sep) || !fs.existsSync(path.join(directorio, 'envio.json'))) {
      return { ok: false, error: 'Envío no encontrado.' };
    }
    const registro = JSON.parse(fs.readFileSync(path.join(directorio, 'envio.json'), 'utf8'));
    const foto = path.join(directorio, path.basename(String(registro.foto_original || '')));
    if (!foto.startsWith(directorio + path.sep) || !fs.existsSync(foto)) {
      return { ok: false, error: 'Foto no disponible.' };
    }
    const mostrada = preferirVersionOrientada(raizAtlas, { ruta: foto, mime: registro.imagen_mime });
    return { ok: true, dataUrl: `data:${mostrada.mime};base64,${fs.readFileSync(mostrada.ruta).toString('base64')}` };
  } catch (error) {
    return { ok: false, error: error && error.message ? error.message : 'No se pudo cargar la foto.' };
  }
});

// Bloque R1 -- EVIDENCIA VISUAL EN REVISIONES: dado el mismo `archivo`
// que ya trae `decision.documento.archivo`, resuelve y devuelve la
// imagen original (Desktop o Mobile, activa o ya movida a evidencia
// resuelta) como data URL -- mismo patrón que los envíos Mobile de
// arriba. Nunca lanza por un archivo ausente/purgado: `ubicacion`
// distingue el motivo (ver evidencia_documental.js).
// Evidencia ADICIONAL asociada a documentos existentes (p. ej. PDF firmado
// de una guía ya ingresada) -- sólo lectura del registro del Motor; cada
// una se abre con el mismo 'atlas:resolver-evidencia-documental'.
ipcMain.handle('atlas:cargar-evidencias-adicionales', () => {
  try {
    const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
    return { ok: true, asociaciones: leerEvidenciasAdicionales(raizAtlas) };
  } catch (error) {
    return { ok: false, asociaciones: [], error: error && error.message ? error.message : 'No se pudo leer.' };
  }
});

// Bloque MOBILE CONTRATO V2 -- "Guardar…" de una guía original o de una
// evidencia adicional con el diálogo normal del sistema (copia; el archivo
// de Atlas nunca se mueve ni se modifica).
ipcMain.handle('atlas:guardar-evidencia', async (_event, archivo) => {
  try {
    const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
    const origen = archivoParaGuardar(raizAtlas, archivo);
    if (!origen) return { ok: false, error: 'La evidencia no está disponible en este equipo.' };
    const { dialog } = require('electron');
    const eleccion = await dialog.showSaveDialog(ventanaPrincipal, { title: 'Guardar evidencia', defaultPath: origen.nombreSugerido });
    if (eleccion.canceled || !eleccion.filePath) return { ok: true, cancelado: true };
    modoConsulta.guardarExportacion(eleccion.filePath, fs.readFileSync(origen.ruta));
    return { ok: true, guardado: eleccion.filePath };
  } catch (error) {
    return respuestaErrorSegura(error);
  }
});

// "Descargar PDF" de una guía enviada desde Atlas Mobile: PDF con el
// documento original recibido (nunca reconstruido desde OCR). El renderer
// sólo indica el `archivo` de ESA guía; el original nunca se modifica.
ipcMain.handle('atlas:descargar-guia-mobile-pdf', (_event, solicitud) => {
  let raizAtlas;
  try {
    raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  } catch (_) {
    return { ok: false, error: 'No se pudo generar el PDF de la guía.' };
  }
  return descargarGuiaMobilePDF({
    raizAtlas, archivo: solicitud && solicitud.archivo, numeroGuia: solicitud && solicitud.numeroGuia,
    dialog, fs: { ...fs, writeFileSync: modoConsulta.guardarExportacion }, ventana: ventanaPrincipal,
  });
});

// El renderer entrega sólo la representación imprimible de la MISMA hoja
// MBT ya armada para Excel. El proceso principal la convierte con Chromium
// para respetar @page, encabezados repetidos y saltos de página del navegador.
// Antes de guardar se muestra ese mismo PDF en una vista previa de sólo
// lectura; "Descargar PDF" escribe exactamente los bytes mostrados.
const vistaPreviaMBTPDF = crearVistaPreviaMBTPDF({
  BrowserWindow, ipcMain, dialog, fs: { ...fs, writeFileSync: modoConsulta.guardarExportacion },
  rutaHtml: path.join(__dirname, 'src', 'vista_previa_mbt_pdf.html'),
  rutaPreload: path.join(__dirname, 'src', 'vista_previa_mbt_pdf_preload.js'),
});

ipcMain.handle('atlas:empresa-activa', () => ({ nombre: empresaDesktop.estadoActual().nombre }));

ipcMain.handle('atlas:exportar-informe-mbt-pdf', async (_event, solicitud) => {
  const html = String(solicitud && solicitud.html || '');
  const nombreArchivo = path.basename(String(solicitud && solicitud.nombreArchivo || 'atlas_viajes.pdf'));
  if (!html.includes('<table')) return { ok: false, error: 'El informe PDF no contiene una tabla MBT válida.' };
  const ventanaPdf = new BrowserWindow({ show: false, webPreferences: { sandbox: true, contextIsolation: true } });
  let carpetaTemporalPdf = null;
  let bytes;
  try {
    carpetaTemporalPdf = fs.mkdtempSync(path.join(app.getPath('temp'), 'atlas-mbt-pdf-'));
    const archivoHtml = path.join(carpetaTemporalPdf, 'informe-mbt.html');
    fs.writeFileSync(archivoHtml, html, 'utf8');
    const cargarDocumento = ventanaPdf.loadFile.bind(ventanaPdf);
    await cargarDocumento(archivoHtml);
    bytes = await ventanaPdf.webContents.printToPDF({
      pageSize: 'A4', landscape: true, printBackground: true,
      margins: { marginType: 'custom', top: 0, bottom: 0, left: 0, right: 0 },
    });
  } catch (error) {
    return respuestaErrorSegura(error);
  } finally {
    if (!ventanaPdf.isDestroyed()) ventanaPdf.destroy();
    if (carpetaTemporalPdf) fs.rmSync(carpetaTemporalPdf, { recursive: true, force: true });
  }
  try {
    return await vistaPreviaMBTPDF.mostrar({ bytes, nombreArchivo, ventanaPadre: ventanaPrincipal, tipo: solicitud && solicitud.tipo === 'b1' ? 'b1' : 'mbt' });
  } catch (error) {
    return respuestaErrorSegura(error);
  }
});

// Guía firmada enviada desde Mobile y pendiente de asociación: la asocia
// una PERSONA a una guía concreta (el Motor exige que sea exactamente un
// documento), o se reintenta la asociación automática inequívoca.
ipcMain.handle('atlas:asociar-evidencia-mobile', async (_event, envioId, numeroGuia) => {
  try {
    if (!/^[A-Za-z0-9][A-Za-z0-9._-]{7,127}$/.test(String(envioId || '')) || !/^[0-9]{3,12}$/.test(String(numeroGuia || ''))) {
      throw new Error('Envío o número de guía inválido.');
    }
    const configuracion = leerConfiguracion();
    const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
    const carpetaProyecto = configuracion.carpetaProyectoPython || '';
    const salida = await ejecutarPython([
      path.join(carpetaProyecto, 'asociar_evidencia_mobile.py'), '--raiz-atlas', raizAtlas,
      '--envio-id', envioId, '--numero-guia', numeroGuia, '--actor', 'DESKTOP',
    ], carpetaProyecto, null);
    return JSON.parse(salida.trim());
  } catch (error) {
    return respuestaErrorSegura(error);
  }
});

ipcMain.handle('atlas:reintentar-evidencias-mobile', async () => {
  try {
    const configuracion = leerConfiguracion();
    const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
    const carpetaProyecto = configuracion.carpetaProyectoPython || '';
    const salida = await ejecutarPython([
      path.join(carpetaProyecto, 'asociar_evidencia_mobile.py'), '--raiz-atlas', raizAtlas, '--reintentar',
    ], carpetaProyecto, null);
    return JSON.parse(salida.trim());
  } catch (error) {
    return respuestaErrorSegura(error);
  }
});

ipcMain.handle('atlas:resolver-evidencia-documental', (_event, archivo) => {
  try {
    const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
    return resolverEvidenciaComoDataUrl(raizAtlas, archivo);
  } catch (error) {
    return { ok: false, error: error && error.message ? error.message : 'No se pudo resolver la evidencia.' };
  }
});

ipcMain.handle('atlas:revision-mobile', async (_event, envioId, sha, accion, supervisor) => {
  try {
    if (!operacionDesktop.estado().preparada) throw new Error('La operacion Desktop no esta disponible.');
    if (!/^[A-Za-z0-9_-]{1,100}$/.test(String(envioId || '')) || !/^[0-9a-f]{64}$/.test(String(sha || '')) || !['DESCARTAR', 'REVERTIR'].includes(accion) || typeof supervisor !== 'string' || !supervisor.trim() || supervisor.length > 100) throw new Error('Datos de revision invalidos.');
    const raiz = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
    const proyecto = leerConfiguracion().carpetaProyectoPython || '';
    const salida = await ejecutarPython([path.join(proyecto, 'revision_mobile_cli.py'), '--raiz-atlas', raiz, '--envio-id', envioId, '--sha256', sha, '--accion', accion, '--supervisor', supervisor.trim()], proyecto, null);
    return JSON.parse(salida.trim());
  } catch (error) { return respuestaErrorSegura(error); }
});

ipcMain.handle('atlas:asociar-envio-mobile', async (_event, envioId, numeroTransporte) => {
  try {
    if (!/^[A-Za-z0-9][A-Za-z0-9._-]{7,127}$/.test(String(envioId || '')) ||
        !/^[0-9A-Za-z_-]{3,40}$/.test(String(numeroTransporte || ''))) {
      throw new Error('Envío o transporte inválido.');
    }
    const configuracion = leerConfiguracion();
    const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
    const carpetaProyecto = configuracion.carpetaProyectoPython || '';
    const salida = await ejecutarPython([
      path.join(carpetaProyecto, 'resolver_envio_mobile.py'), '--raiz-atlas', raizAtlas,
      '--envio-id', envioId, '--numero-transporte', numeroTransporte,
    ], carpetaProyecto, null);
    return JSON.parse(salida.trim());
  } catch (error) {
    return respuestaErrorSegura(error);
  }
});

// Bloque ORIGEN D1: las 3 acciones de ORIGEN_NO_CONFIRMADO se suman a la
// whitelist ya existente -- ninguna acción previa cambia de significado.
// Bloque MOTOR DE EVIDENCIA DE VEHÍCULOS: mismo patrón para las 2 acciones
// de patente sugerida (USAR_PATENTE_EXISTENTE/SELECCIONAR_OTRA_PATENTE) --
// ya existían en Motor (`aplicar_decision_pendiente.py`) desde el bloque
// VEHÍCULO D1, pero nunca estuvieron en esta whitelist de Desktop.
const ACCIONES_DECISION_OBRA = [
  'REGISTRAR', 'NO_REGISTRAR', 'CONFIRMAR', 'NO_CONFIRMAR', 'POSPONER',
  'CONFIRMAR_PLANTA', 'SELECCIONAR_OTRA_PLANTA', 'NO_PUEDO_DETERMINAR',
  'USAR_PATENTE_EXISTENTE', 'SELECCIONAR_OTRA_PATENTE',
  // Bloque R6 A/B/E: única acción nueva de DESTINO_NO_RESUELTO.
  'REGISTRAR_DIRECCION',
  // Bloque R9: única acción nueva de CLIENTE_AUSENTE.
  'REGISTRAR_CLIENTE_MANUAL',
  // PESO_VIAJE_IMPLAUSIBLE: peso real escrito por Javier.
  'CORREGIR_PESO',
];
const PATRON_UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
// Validación superficial únicamente -- la autoridad real (¿existe, está
// CONFIRMADO/ACTIVO?) la tiene `aplicar_decision_obra` en Motor; esto sólo
// evita mandar una cadena vacía o con caracteres extraños al CLI.
const PATRON_PATENTE = /^[A-Z0-9]{4,8}$/;
// Bloque R6 A/B/E: dirección escrita por un humano -- texto libre, así
// que sólo se valida longitud/caracteres imprimibles razonables (nunca
// se interpreta ni se recorta su contenido; la validación real de si
// geocodifica de forma confiable vive en Motor).
const PATRON_DIRECCION_MANUAL = /^[\s\S]{3,200}$/;
// Bloque REGISTRO_DIRECCION CONTEXTO -- comuna/localidad escrita por un
// humano SÓLO cuando Atlas no pudo resolverla sola (campo separado,
// nunca incrustada en la dirección) -- siempre opcional, mismo criterio
// de texto libre que la dirección manual, pero permite cadena vacía
// (campo sin completar) porque nunca es obligatorio.
const PATRON_COMUNA_MANUAL = /^[\s\S]{0,120}$/;
// Bloque R9: razón social escrita por un humano -- mismo criterio que
// dirección manual (texto libre, sólo se valida longitud razonable).
const PATRON_RAZON_SOCIAL_MANUAL = /^[\s\S]{2,200}$/;
const PATRON_NOMBRE_OBRA_MANUAL = /^[\s\S]{2,200}$/;
// Bloque CORRECCIÓN HUMANA TRANSVERSAL -- mismo criterio de texto libre
// que razón social manual: nombre de un cliente YA EXISTENTE que Javier
// escribe para reemplazar al candidato sugerido en CLIENTE_CANDIDATO.
// Siempre opcional (vacío == confirmar el candidato sugerido tal cual).
const PATRON_CLIENTE_CORRECCION_MANUAL = /^[\s\S]{0,200}$/;
const PATRON_RUT_CHOFER_ELEGIDO = /^[0-9Kk.\-]{7,15}$/;
const PATRON_PESO_CORREGIDO = /^\d{1,6}$/;

ipcMain.handle('atlas:aplicar-decision-obra', async (_event, solicitud) => {
  const decisionId = String(solicitud?.decisionId || '').trim();
  const accion = String(solicitud?.accion || '').trim().toUpperCase();
  const tipoVehiculo = String(solicitud?.tipoVehiculo || '').trim().toUpperCase();
  const plantaIdElegida = String(solicitud?.plantaIdElegida || '').trim();
  const patenteElegida = String(solicitud?.patenteElegida || '').trim().toUpperCase();
  const direccionManual = String(solicitud?.direccionManual || '').trim();
  const comunaManual = String(solicitud?.comunaManual || '').trim();
  const razonSocialManual = String(solicitud?.razonSocialManual || '').trim();
  const nombreObraManual = String(solicitud?.nombreObraManual || '').trim();
  const clienteCorreccionManual = String(solicitud?.clienteCorreccionManual || '').trim();
  const rutChoferElegido = String(solicitud?.rutChoferElegido || '').trim();
  const pesoCorregido = String(solicitud?.pesoCorregido || '').trim();
  // Registro completo de obra nueva: sólo REGISTRAR, y sólo con la huella
  // (sha256) de la vista previa que Javier revisó -- Motor la vuelve a
  // calcular y rechaza si los datos cambiaron.
  const huellaVistaPrevia = String(solicitud?.registroConjunto?.huellaVistaPrevia || '').trim();
  const registroConjunto = !!solicitud?.registroConjunto;
  if (!/^[a-f0-9]{64}$/i.test(decisionId) || !ACCIONES_DECISION_OBRA.includes(accion)) {
    return respuestaErrorSegura(new Error('La decisión seleccionada no es válida.'));
  }
  if (registroConjunto && (accion !== 'REGISTRAR' || !/^[a-f0-9]{64}$/i.test(huellaVistaPrevia))) {
    return respuestaErrorSegura(new Error('Revise la vista previa de obra y destino antes de confirmar.'));
  }
  if (accion === 'CORREGIR_PESO' && !PATRON_PESO_CORREGIDO.test(pesoCorregido)) {
    return respuestaErrorSegura(new Error('Escriba el peso en kilos, sólo con números.'));
  }
  if (accion === 'SELECCIONAR_OTRA_PLANTA' && !PATRON_UUID.test(plantaIdElegida)) {
    return respuestaErrorSegura(new Error('Seleccione una planta válida antes de aplicar.'));
  }
  if (accion === 'SELECCIONAR_OTRA_PATENTE' && !PATRON_PATENTE.test(patenteElegida)) {
    return respuestaErrorSegura(new Error('Seleccione una patente válida antes de aplicar.'));
  }
  // Bloque CONFIRMACIÓN/CORRECCIÓN DE DESTINO -- al confirmar un
  // DESTINO_SIN_CONFIRMAR, Desktop envía el destino EDITADO (mín. el
  // texto leído) y, opcional, su comuna aparte; mismo criterio de texto
  // libre que REGISTRAR_DIRECCION. La autoridad real (obra/cliente/
  // relación) sigue en `aplicar_decision_obra`.
  const llevaDireccionManual = accion === 'REGISTRAR_DIRECCION' || (accion === 'CONFIRMAR' && !!direccionManual);
  if (llevaDireccionManual && !PATRON_DIRECCION_MANUAL.test(direccionManual)) {
    return respuestaErrorSegura(new Error('Escriba una dirección válida antes de aplicar.'));
  }
  if ((accion === 'REGISTRAR_DIRECCION' || accion === 'CONFIRMAR') && !PATRON_COMUNA_MANUAL.test(comunaManual)) {
    return respuestaErrorSegura(new Error('Escriba una comuna/localidad válida antes de aplicar.'));
  }
  if (accion === 'REGISTRAR_CLIENTE_MANUAL' && !PATRON_RAZON_SOCIAL_MANUAL.test(razonSocialManual)) {
    return respuestaErrorSegura(new Error('Escriba una razón social válida antes de aplicar.'));
  }
  // Bloque OBRA AUSENTE (Codex 472477) -- REGISTRAR_DIRECCION se suma a
  // REGISTRAR (OBRA_DESCONOCIDA) como camino válido para `nombreObraManual`:
  // Motor decide si corresponde (`contexto.obra_ausente`) -- aquí sólo se
  // valida forma, nunca se relaja para otra acción.
  if ((accion === 'REGISTRAR' || accion === 'REGISTRAR_DIRECCION') && nombreObraManual && !PATRON_NOMBRE_OBRA_MANUAL.test(nombreObraManual)) {
    return respuestaErrorSegura(new Error('Escriba un nombre de obra válido antes de aplicar.'));
  }
  // Bloque CORRECCIÓN HUMANA TRANSVERSAL -- sólo tiene sentido junto a
  // CONFIRMAR (CLIENTE_CANDIDATO); Motor decide si el nombre corresponde a
  // un cliente existente -- aquí sólo se valida forma.
  if (accion === 'CONFIRMAR' && clienteCorreccionManual && !PATRON_CLIENTE_CORRECCION_MANUAL.test(clienteCorreccionManual)) {
    return respuestaErrorSegura(new Error('Escriba un nombre de cliente válido antes de aplicar.'));
  }
  if (rutChoferElegido && !PATRON_RUT_CHOFER_ELEGIDO.test(rutChoferElegido)) {
    return respuestaErrorSegura(new Error('Seleccione un RUT de chofer válido antes de aplicar.'));
  }
  if (decisionesObraEnCurso.has(decisionId)) {
    return respuestaErrorSegura(new Error('Esta decisión ya se está aplicando.'));
  }
  const configuracion = leerConfiguracion();
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  const carpetaProyecto = configuracion.carpetaProyectoPython || '';
  if (!raizAtlas || !carpetaProyecto || !fs.existsSync(carpetaProyecto)) {
    return respuestaErrorSegura(new Error('Atlas no encuentra el Motor o la raíz operacional configurada.'));
  }
  decisionesObraEnCurso.add(decisionId);
  try {
    const script = path.join(carpetaProyecto, 'aplicar_decision_pendiente.py');
    if (!fs.existsSync(script)) throw new Error('El Motor instalado todavía no permite aplicar decisiones de obra.');
    const salida = await ejecutarPython([
      script, '--raiz-atlas', raizAtlas, '--decision-id', decisionId, '--accion', accion,
      ...(tipoVehiculo ? ['--tipo-vehiculo', tipoVehiculo] : []),
      ...(accion === 'SELECCIONAR_OTRA_PLANTA' ? ['--planta-id-elegida', plantaIdElegida] : []),
      ...(accion === 'SELECCIONAR_OTRA_PATENTE' ? ['--patente-elegida', patenteElegida] : []),
      ...(llevaDireccionManual ? ['--direccion-manual', direccionManual] : []),
      ...((accion === 'REGISTRAR_DIRECCION' || accion === 'CONFIRMAR') && comunaManual ? ['--comuna-manual', comunaManual] : []),
      ...(accion === 'REGISTRAR_CLIENTE_MANUAL' ? ['--razon-social-manual', razonSocialManual] : []),
      // Bloque OBRA AUSENTE (Codex 472477) -- ver validación arriba;
      // Motor (`aplicar_decision_obra`) es quien exige `contexto.
      // obra_ausente` para REGISTRAR_DIRECCION -- aquí sólo se reenvía.
      ...((accion === 'REGISTRAR' || accion === 'REGISTRAR_DIRECCION') && nombreObraManual ? ['--nombre-obra-manual', nombreObraManual] : []),
      ...(accion === 'CONFIRMAR' && clienteCorreccionManual ? ['--cliente-correccion-manual', clienteCorreccionManual] : []),
      ...(accion === 'CONFIRMAR' && rutChoferElegido ? ['--rut-chofer-elegido', rutChoferElegido] : []),
      ...(accion === 'CORREGIR_PESO' ? ['--peso-corregido', pesoCorregido] : []),
      ...(registroConjunto ? ['--confirmar-destino-conjunto', '--huella-vista-previa', huellaVistaPrevia] : []),
    ], carpetaProyecto, null);
    return JSON.parse(salida.trim());
  } catch (error) {
    return respuestaErrorSegura(error);
  } finally {
    decisionesObraEnCurso.delete(decisionId);
  }
});

// Registro completo de obra nueva (caso real 475629) -- vista previa de
// sólo lectura: obra, cliente, dirección, comuna, región y ubicación
// propuesta, y si el destino también necesita confirmación. Nunca escribe
// nada. Un Motor que todavía no trae `previsualizar_registro_obra.py`
// responde `noDisponible` y la tarjeta registra sólo la obra, como antes.
ipcMain.handle('atlas:previsualizar-registro-obra', async (_event, solicitud) => {
  const decisionId = String(solicitud?.decisionId || '').trim();
  const nombreObraManual = String(solicitud?.nombreObraManual || '').trim();
  if (!/^[a-f0-9]{64}$/i.test(decisionId)) {
    return respuestaErrorSegura(new Error('La decisión seleccionada no es válida.'));
  }
  if (nombreObraManual && !PATRON_NOMBRE_OBRA_MANUAL.test(nombreObraManual)) {
    return respuestaErrorSegura(new Error('Escriba un nombre de obra válido antes de aplicar.'));
  }
  const configuracion = leerConfiguracion();
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  const carpetaProyecto = configuracion.carpetaProyectoPython || '';
  if (!raizAtlas || !carpetaProyecto || !fs.existsSync(carpetaProyecto)) {
    return respuestaErrorSegura(new Error('Atlas no encuentra el Motor o la raíz operacional configurada.'));
  }
  const script = path.join(carpetaProyecto, 'previsualizar_registro_obra.py');
  if (!fs.existsSync(script)) return { ok: false, noDisponible: true };
  try {
    const salida = await ejecutarPython([
      script, '--raiz-atlas', raizAtlas, '--decision-id', decisionId,
      ...(nombreObraManual ? ['--nombre-obra-manual', nombreObraManual] : []),
    ], carpetaProyecto, null);
    return JSON.parse(salida.trim());
  } catch (error) {
    return respuestaErrorSegura(error);
  }
});

// Bloque P0 REVISIÓN RÁPIDA / APLICACIÓN MÚLTIPLE -- caso real: Javier
// aplicando histórico MBT en lotes de 15, "Aplicar decisión" de a una
// tarda ~2 min por tarjeta (ver `atlas_core.aplicacion_multiple`, mismo
// diagnóstico ya documentado ahí). Este handler valida cada solicitud
// del lote con el MISMO criterio que `atlas:aplicar-decision-obra`
// (duplicado a propósito -- tocar la validación de ese handler ya
// probado para compartirla no vale el riesgo en este bloque), pero NUNCA
// reimplementa reglas de decisión: reenvía el lote completo a Motor
// (`aplicar_decisiones_multiples.py`), que aplica cada una con la MISMA
// `aplicar_decision_obra` de siempre y reconcilia el estado derivado UNA
// sola vez al final, nunca una vez por tarjeta.
function validarSolicitudDecisionMultiple(solicitud) {
  const decisionId = String(solicitud?.decisionId || '').trim();
  const accion = String(solicitud?.accion || '').trim().toUpperCase();
  const tipoVehiculo = String(solicitud?.tipoVehiculo || '').trim().toUpperCase();
  const plantaIdElegida = String(solicitud?.plantaIdElegida || '').trim();
  const patenteElegida = String(solicitud?.patenteElegida || '').trim().toUpperCase();
  const direccionManual = String(solicitud?.direccionManual || '').trim();
  const comunaManual = String(solicitud?.comunaManual || '').trim();
  const razonSocialManual = String(solicitud?.razonSocialManual || '').trim();
  const nombreObraManual = String(solicitud?.nombreObraManual || '').trim();
  const clienteCorreccionManual = String(solicitud?.clienteCorreccionManual || '').trim();
  const rutChoferElegido = String(solicitud?.rutChoferElegido || '').trim();
  const pesoCorregido = String(solicitud?.pesoCorregido || '').trim();
  if (!/^[a-f0-9]{64}$/i.test(decisionId) || !ACCIONES_DECISION_OBRA.includes(accion)) {
    return { ok: false, error: 'La decisión seleccionada no es válida.' };
  }
  if (accion === 'CORREGIR_PESO' && !PATRON_PESO_CORREGIDO.test(pesoCorregido)) {
    return { ok: false, error: 'Escriba el peso en kilos, sólo con números.' };
  }
  if (accion === 'SELECCIONAR_OTRA_PLANTA' && !PATRON_UUID.test(plantaIdElegida)) {
    return { ok: false, error: 'Seleccione una planta válida antes de aplicar.' };
  }
  if (accion === 'SELECCIONAR_OTRA_PATENTE' && !PATRON_PATENTE.test(patenteElegida)) {
    return { ok: false, error: 'Seleccione una patente válida antes de aplicar.' };
  }
  const llevaDireccionManual = accion === 'REGISTRAR_DIRECCION' || (accion === 'CONFIRMAR' && !!direccionManual);
  if (llevaDireccionManual && !PATRON_DIRECCION_MANUAL.test(direccionManual)) {
    return { ok: false, error: 'Escriba una dirección válida antes de aplicar.' };
  }
  if ((accion === 'REGISTRAR_DIRECCION' || accion === 'CONFIRMAR') && !PATRON_COMUNA_MANUAL.test(comunaManual)) {
    return { ok: false, error: 'Escriba una comuna/localidad válida antes de aplicar.' };
  }
  if (accion === 'REGISTRAR_CLIENTE_MANUAL' && !PATRON_RAZON_SOCIAL_MANUAL.test(razonSocialManual)) {
    return { ok: false, error: 'Escriba una razón social válida antes de aplicar.' };
  }
  if ((accion === 'REGISTRAR' || accion === 'REGISTRAR_DIRECCION') && nombreObraManual && !PATRON_NOMBRE_OBRA_MANUAL.test(nombreObraManual)) {
    return { ok: false, error: 'Escriba un nombre de obra válido antes de aplicar.' };
  }
  if (accion === 'CONFIRMAR' && clienteCorreccionManual && !PATRON_CLIENTE_CORRECCION_MANUAL.test(clienteCorreccionManual)) {
    return { ok: false, error: 'Escriba un nombre de cliente válido antes de aplicar.' };
  }
  if (rutChoferElegido && !PATRON_RUT_CHOFER_ELEGIDO.test(rutChoferElegido)) {
    return { ok: false, error: 'Seleccione un RUT de chofer válido antes de aplicar.' };
  }
  return {
    ok: true,
    solicitud: {
      decision_id: decisionId, accion,
      tipo_vehiculo: tipoVehiculo || null,
      planta_id_elegida: accion === 'SELECCIONAR_OTRA_PLANTA' ? plantaIdElegida : null,
      patente_elegida: accion === 'SELECCIONAR_OTRA_PATENTE' ? patenteElegida : null,
      direccion_manual: llevaDireccionManual ? direccionManual : null,
      comuna_manual: (accion === 'REGISTRAR_DIRECCION' || accion === 'CONFIRMAR') && comunaManual ? comunaManual : null,
      razon_social_manual: accion === 'REGISTRAR_CLIENTE_MANUAL' ? razonSocialManual : null,
      nombre_obra_manual: (accion === 'REGISTRAR' || accion === 'REGISTRAR_DIRECCION') && nombreObraManual ? nombreObraManual : null,
      cliente_correccion_manual: accion === 'CONFIRMAR' && clienteCorreccionManual ? clienteCorreccionManual : null,
      rut_chofer_elegido: accion === 'CONFIRMAR' && rutChoferElegido ? rutChoferElegido : null,
      peso_corregido: accion === 'CORREGIR_PESO' ? pesoCorregido : null,
    },
  };
}

let aplicacionMultipleEnCurso = false;

ipcMain.handle('atlas:aplicar-decisiones-multiples', async (_event, solicitudes) => {
  if (!Array.isArray(solicitudes) || solicitudes.length === 0) {
    return respuestaErrorSegura(new Error('No se recibieron decisiones para aplicar.'));
  }
  if (aplicacionMultipleEnCurso) {
    return respuestaErrorSegura(new Error('Ya hay una aplicación múltiple en curso.'));
  }
  const normalizadas = [];
  for (const solicitud of solicitudes) {
    const validada = validarSolicitudDecisionMultiple(solicitud);
    if (!validada.ok) return respuestaErrorSegura(new Error(validada.error));
    normalizadas.push(validada.solicitud);
  }
  const configuracion = leerConfiguracion();
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  const carpetaProyecto = configuracion.carpetaProyectoPython || '';
  if (!raizAtlas || !carpetaProyecto || !fs.existsSync(carpetaProyecto)) {
    return respuestaErrorSegura(new Error('Atlas no encuentra el Motor o la raíz operacional configurada.'));
  }
  aplicacionMultipleEnCurso = true;
  try {
    const script = path.join(carpetaProyecto, 'aplicar_decisiones_multiples.py');
    if (!fs.existsSync(script)) throw new Error('El Motor instalado todavía no permite aplicar decisiones en lote.');
    const salida = await ejecutarPython(
      [script, '--raiz-atlas', raizAtlas], carpetaProyecto, null, JSON.stringify(normalizadas),
    );
    return { ok: true, ...JSON.parse(salida.trim()) };
  } catch (error) {
    return respuestaErrorSegura(error);
  } finally {
    aplicacionMultipleEnCurso = false;
  }
});

// Bloque CORRECCIÓN HUMANA DE DESTINO -- "Corregir destino" (sección
// Logística del viaje): a diferencia de `atlas:aplicar-decision-obra`
// (que exige un `decisionId` ya publicado por Revisión de Atlas), esta
// acción parte SÓLO del número de guía -- Javier puede descubrir un
// destino erróneo en un viaje que Atlas nunca marcó como técnico (ruta
// ya calculada). Sólo PUBLICA (o reutiliza, si ya existe) la decisión
// `DESTINO_NO_RESUELTO`; la corrección real se aplica después con
// `atlas:aplicar-decision-obra` / REGISTRAR_DIRECCION, el mismo backend
// ya usado por cualquier otra corrección de destino -- ningún camino de
// aplicación nuevo.
const PATRON_NUMERO_GUIA = /^[0-9A-Za-z_-]{1,40}$/;

ipcMain.handle('atlas:forzar-correccion-destino', async (_event, numeroGuia) => {
  const guia = String(numeroGuia || '').trim();
  if (!PATRON_NUMERO_GUIA.test(guia)) {
    return respuestaErrorSegura(new Error('Número de guía inválido.'));
  }
  if (correccionesDestinoEnCurso.has(guia)) {
    return respuestaErrorSegura(new Error('Ya se está preparando la corrección de destino para esta guía.'));
  }
  const configuracion = leerConfiguracion();
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  const carpetaProyecto = configuracion.carpetaProyectoPython || '';
  if (!raizAtlas || !carpetaProyecto || !fs.existsSync(carpetaProyecto)) {
    return respuestaErrorSegura(new Error('Atlas no encuentra el Motor o la raíz operacional configurada.'));
  }
  correccionesDestinoEnCurso.add(guia);
  try {
    const script = path.join(carpetaProyecto, 'forzar_correccion_destino.py');
    if (!fs.existsSync(script)) throw new Error('El Motor instalado todavía no permite corregir el destino desde Logística.');
    const salida = await ejecutarPython([
      script, '--raiz-atlas', raizAtlas, '--numero-guia', guia,
    ], carpetaProyecto, null);
    return JSON.parse(salida.trim());
  } catch (error) {
    return respuestaErrorSegura(error);
  } finally {
    correccionesDestinoEnCurso.delete(guia);
  }
});

ipcMain.handle('atlas:configurar-raiz-atlas', (_event, ruta) => {
  const raizAtlas = resolverRaizAtlas({ override: ruta, env: {} });
  if (!raizAtlas) return respuestaErrorSegura(new Error('La carpeta seleccionada no es una raíz Atlas válida.'));
  almacenRaizAtlas.set('ruta', raizAtlas);
  return { ok: true, raizAtlas };
});

// --- Mapa GPS: toda la red vive aca (proceso principal), nunca en el
// renderer, que sigue bloqueado por completo por network_policy.js. La
// URL y la API key del endpoint de solo lectura NUNCA se guardan en
// config.json (archivo de texto plano junto al instalador); viven en
// electron-store, en userData, igual que Observaciones y Decisiones de
// destinos.
ipcMain.handle('atlas:gps-estado-configuracion', () => {
  const url = almacenGps.get('url', '');
  const apiKey = almacenGps.get('apiKey', '');
  return { configurado: Boolean(url && apiKey), url };
});

ipcMain.handle('atlas:gps-configurar', (_event, solicitud) => {
  try {
    if (!solicitud || typeof solicitud !== 'object') {
      throw new Error('La configuración recibida es inválida.');
    }
    const url = String(solicitud.url || '').trim();
    const apiKey = String(solicitud.apiKey || '').trim();
    if (!url || !apiKey) {
      throw new Error('Hacen falta la URL y la API key del endpoint GPS.');
    }
    almacenGps.set('url', url);
    almacenGps.set('apiKey', apiKey);
    return { ok: true };
  } catch (error) {
    return respuestaErrorSegura(error);
  }
});

ipcMain.handle('atlas:gps-obtener-posiciones', async () => {
  try {
    const url = almacenGps.get('url', '');
    const apiKey = almacenGps.get('apiKey', '');
    const vehiculos = await obtenerUltimasPosicionesGps({ url, apiKey });
    return { ok: true, vehiculos };
  } catch (error) {
    return respuestaErrorSegura(error);
  }
});

// Tiles del mapa: el renderer nunca los pide por HTTP (network_policy.js lo
// bloquearia igual); recibe los bytes ya resueltos por el proceso principal,
// en base64, para pintarlos como <img src="data:image/png;base64,...">. El
// cache en disco evita volver a descargar el mismo tile.
const carpetaCacheTiles = path.join(app.getPath('userData'), 'gps_tiles_cache');

ipcMain.handle('atlas:mapa-obtener-tile', async (_event, { z, x, y }) => {
  try {
    const bytes = await obtenerTile({ z, x, y, carpetaCache: carpetaCacheTiles });
    return { ok: true, base64: bytes.toString('base64') };
  } catch (error) {
    return respuestaErrorSegura(error);
  }
});

// Notas manuales: leer/guardar el mapa propio de Desktop
// { numero_transporte: { tags, nota, nota_manual } }. Los eventos
// operacionales canónicos se manejan por sus handlers separados más abajo.
registrarIpcObservacionesManuales(ipcMain, almacenObservaciones);

// --- EVENTOS OPERACIONALES CANÓNICOS -------------------------------------
// Reentrada por (transporte + tag): mismo criterio que
// `decisionesObraEnCurso` / `correccionesDestinoEnCurso`.
const eventosOperacionalesEnCurso = new Set();

async function ejecutarEventosOperacionalesCli(subcomando, args) {
  const configuracion = leerConfiguracion();
  const carpetaProyecto = configuracion.carpetaProyectoPython || '';
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  if (!raizAtlas || !carpetaProyecto || !fs.existsSync(carpetaProyecto)) {
    throw new Error('Atlas no encuentra el Motor o la raíz operacional configurada.');
  }
  const script = path.join(carpetaProyecto, 'eventos_operacionales_cli.py');
  if (!fs.existsSync(script)) {
    throw new Error('El Motor instalado todavía no permite registrar eventos operacionales canónicos.');
  }
  const salida = await ejecutarPython(
    [script, subcomando, '--raiz-atlas', raizAtlas, ...args], carpetaProyecto, null,
  );
  return JSON.parse(salida.trim());
}

function tipoEventoDeTag(tag) {
  const tipo = TIPO_EVENTO_POR_TAG[String(tag || '').trim()];
  if (!tipo) throw new Error('Observación no reconocida: ' + tag);
  return tipo;
}

function transporteValidoObservacion(numeroTransporte) {
  const nt = String(numeroTransporte || '').trim();
  if (!/^[0-9A-Za-z_-]{1,40}$/.test(nt)) throw new Error('Número de transporte inválido.');
  return nt;
}

// Marca (o reactiva, idempotente) un evento canónico. Desktop sólo debe
// confirmar su UI tras recibir { ok: true } aquí.
ipcMain.handle('atlas:evento-operacional-marcar', async (_event, solicitud) => {
  const { numeroTransporte, tag, nota } = solicitud || {};
  let nt;
  let tipoEvento;
  try {
    nt = transporteValidoObservacion(numeroTransporte);
    tipoEvento = tipoEventoDeTag(tag);
  } catch (error) {
    return respuestaErrorSegura(error);
  }
  const clave = nt + '' + tipoEvento;
  if (eventosOperacionalesEnCurso.has(clave)) {
    return respuestaErrorSegura(new Error('Esa observación ya se está guardando.'));
  }
  eventosOperacionalesEnCurso.add(clave);
  try {
    return await ejecutarEventosOperacionalesCli('registrar', [
      '--numero-transporte', nt, '--tipo-evento', tipoEvento,
      '--origen', 'DESKTOP_OBSERVACIONES', '--referencia', nt,
      '--nota', String(nota == null ? '' : nota),
    ]);
  } catch (error) {
    return respuestaErrorSegura(error);
  } finally {
    eventosOperacionalesEnCurso.delete(clave);
  }
});

// Una estadía conserva el mismo evento TIENE_ESTADIA: esta acción sólo
// cambia su ciclo vigente (espera -> aprobada) y queda auditada por Motor.
ipcMain.handle('atlas:estado-estadia-actualizar', async (_event, solicitud) => {
  const { numeroTransporte, estadoIncidencia, nota } = solicitud || {};
  let nt;
  try {
    nt = transporteValidoObservacion(numeroTransporte);
    if (!['ESPERA_ESTADIA', 'ESTADIA_APROBADA'].includes(estadoIncidencia)) {
      throw new Error('Estado de estadía no reconocido.');
    }
  } catch (error) {
    return respuestaErrorSegura(error);
  }
  const clave = nt + '\u001fTIENE_ESTADIA';
  if (eventosOperacionalesEnCurso.has(clave)) {
    return respuestaErrorSegura(new Error('La estadía ya se está guardando.'));
  }
  eventosOperacionalesEnCurso.add(clave);
  try {
    return await ejecutarEventosOperacionalesCli('actualizar-estadia', [
      '--numero-transporte', nt, '--estado-incidencia', estadoIncidencia,
      '--origen', 'DESKTOP_OBSERVACIONES', '--referencia', nt,
      '--nota', String(nota == null ? '' : nota),
    ]);
  } catch (error) {
    return respuestaErrorSegura(error);
  } finally {
    eventosOperacionalesEnCurso.delete(clave);
  }
});

ipcMain.handle('atlas:evento-operacional-desmarcar', async (_event, solicitud) => {
  const { numeroTransporte, tag, motivo } = solicitud || {};
  let nt;
  let tipoEvento;
  try {
    nt = transporteValidoObservacion(numeroTransporte);
    tipoEvento = tipoEventoDeTag(tag);
  } catch (error) {
    return respuestaErrorSegura(error);
  }
  const clave = nt + '' + tipoEvento;
  if (eventosOperacionalesEnCurso.has(clave)) {
    return respuestaErrorSegura(new Error('Esa observación ya se está guardando.'));
  }
  eventosOperacionalesEnCurso.add(clave);
  try {
    return await ejecutarEventosOperacionalesCli('anular', [
      '--numero-transporte', nt, '--tipo-evento', tipoEvento,
      '--origen', 'DESKTOP_OBSERVACIONES', '--referencia', nt,
      '--motivo', String(motivo == null ? 'DESKTOP_DESMARCA' : motivo),
    ]);
  } catch (error) {
    return respuestaErrorSegura(error);
  } finally {
    eventosOperacionalesEnCurso.delete(clave);
  }
});

// Nota libre (por transporte): se propaga a cada evento canónico ACTIVO
// de ese transporte (registrar es idempotente; sólo actualiza la nota).
ipcMain.handle('atlas:evento-operacional-nota', async (_event, solicitud) => {
  const { numeroTransporte, tags, nota } = solicitud || {};
  let nt;
  try {
    nt = transporteValidoObservacion(numeroTransporte);
  } catch (error) {
    return respuestaErrorSegura(error);
  }
  const tagsActivos = Array.isArray(tags) ? tags : [];
  if (!tagsActivos.length) {
    // Sin ningún tag activo la nota no tiene evento canónico al que
    // pertenecer todavía -- queda sólo en el respaldo electron-store.
    return { ok: true, sinEventos: true };
  }
  try {
    const resultados = [];
    for (const tag of tagsActivos) {
      const tipoEvento = tipoEventoDeTag(tag);
      resultados.push(await ejecutarEventosOperacionalesCli('registrar', [
        '--numero-transporte', nt, '--tipo-evento', tipoEvento,
        '--origen', 'DESKTOP_OBSERVACIONES', '--referencia', nt,
        '--nota', String(nota == null ? '' : nota),
      ]));
    }
    const fallo = resultados.find((r) => !r || r.ok !== true);
    return fallo ? fallo : { ok: true, resultados };
  } catch (error) {
    return respuestaErrorSegura(error);
  }
});

// Estado canónico para la vista de Observaciones (también tras reiniciar
// la app). Lee el JSON directamente -- sin spawn de Python -- igual que
// `leerEstadoOperacion` / `leerIncidenciasDocumentales`.
// Catálogo territorial oficial (CUT) del Motor, sólo lectura: la
// exportación MBT lo usa para resolver comuna -> región.
ipcMain.handle('atlas:cargar-territorio-chile', () => leerTerritorioChile(leerConfiguracion().carpetaProyectoPython || ''));

ipcMain.handle('atlas:cargar-eventos-operacionales', () => {
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  const lectura = leerEventosOperacionalesCanonicos(raizAtlas);
  return {
    ok: lectura.ok,
    codigo: lectura.codigo,
    revision: (lectura.documento && lectura.documento.revision) || 0,
    // Exportación MBT: conserva el evento completo para distinguir ESPERA
    // de APROBADA. Es una lectura local, sin operación mutable.
    eventos: (lectura.documento && Array.isArray(lectura.documento.eventos))
      ? lectura.documento.eventos : [],
    porTransporte: proyectarComoObservaciones(lectura.documento),
  };
});

// --- Procesar guías arrastradas (reusa el motor Python tal cual) ---
// El pipeline real tiene 2 pasos separados, ninguno se modifica aquí:
//   1) analizar_guias_masivo.py <carpeta> --salida <csv_masivo> agrega filas
//      nuevas al CSV masivo oficial (salta solas las que ya estaban).
//   2) generar_reporte_viajes.py <csv_masivo> <dir_nuevo> --catalogos ...
//      nunca sobrescribe un directorio existente (proteccion propia del
//      script), por eso cada corrida genera un directorio de reporte nuevo
//      y recien despues se actualiza config.json para apuntar ahi.
const REGEX_PROGRESO_PYTHON = /^\[(\d+)\/(\d+)\]\s*(.*)$/;

function marcaDeTiempo() {
  const ahora = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  return `${ahora.getFullYear()}${pad(ahora.getMonth() + 1)}${pad(ahora.getDate())}_` +
    `${pad(ahora.getHours())}${pad(ahora.getMinutes())}${pad(ahora.getSeconds())}`;
}

// Ejecuta un script Python (-u = salida sin buffer, para recibir el progreso
// linea por linea en vivo y no todo junto al final). alRecibirLinea es
// opcional; se llama por cada linea completa que imprime el proceso.
// Resuelve con toda la salida estandar acumulada (ademas de llamar
// alRecibirLinea por cada linea completa, para el progreso en vivo) --
// asi el mismo helper sirve tanto para el progreso como para leer un JSON
// que un script haya impreso al final (ver resumen_procesamiento_desktop.py).
// Bloque P0 APLICACIÓN MÚLTIPLE -- `entradaStdin` es un 4º parámetro
// OPCIONAL (por defecto `null`, comportamiento idéntico al de siempre
// para cualquier llamador existente -- ninguno de ellos escribe ni
// cierra stdin). Sólo `atlas:aplicar-decisiones-multiples` lo usa, para
// mandarle el lote de solicitudes como JSON sin depender de argv (una
// línea de comando no es práctica para N decisiones con varios campos
// cada una).
// Un proceso del Motor que rechaza la SESIÓN (código 77) revoca el acceso de Desktop.
function ejecutarPython(...args) {
  return ejecutarPythonProceso(...args).catch((error) => {
    if (sesionAcceso) sesionAcceso.revisarError(error);
    throw error;
  });
}

function ejecutarPythonProceso(argumentos, carpetaTrabajo, alRecibirLinea, entradaStdin = null, { prioridadBaja = false } = {}) {
  const lectores = new Set(['consultar_atlas.py','consultar_incidencias_operacionales.py','construir_fichas_catalogos.py','b1_consulta_cli.py']);
  if (path.basename(argumentos[0]) === 'retomar_entradas_desktop.py' && argumentos.includes('--listar') && !argumentos.includes('--lote')) lectores.add('retomar_entradas_desktop.py');
  if (operacionDesktop.estado().preparada && !lectores.has(path.basename(argumentos[0]))) {
    const raiz = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
    return operacionDesktop.ejecutar({ accion: 'script', raiz, argumentos, entrada: entradaStdin }, carpetaTrabajo).then(r => r.salida);
  }
  return new Promise((resolve, reject) => {
    const proceso = modoConsulta.ejecutarConsulta(argumentos, carpetaTrabajo);
    if (prioridadBaja && proceso.pid) {
      try { os.setPriority(proceso.pid, os.constants.priority.PRIORITY_BELOW_NORMAL); } catch (_) { /* best-effort */ }
    }
    if (entradaStdin != null) {
      proceso.stdin.write(entradaStdin);
      proceso.stdin.end();
    }
    let restante = '';
    let salidaCompleta = '';
    let salidaError = '';
    let progresoError = '';

    proceso.stdout.on('data', (chunk) => {
      const texto = chunk.toString();
      salidaCompleta += texto;
      restante += texto;
      const lineas = restante.split(/\r?\n/);
      restante = lineas.pop();
      if (alRecibirLinea) {
        for (const linea of lineas) alRecibirLinea(linea);
      }
    });
    proceso.stderr.on('data', (chunk) => {
      const texto = chunk.toString(); salidaError += texto; progresoError += texto;
      const lineas = progresoError.split(/\r?\n/); progresoError = lineas.pop();
      for (const linea of lineas) {
        if (!linea.startsWith('ATLAS_PROGRESO ')) continue;
        try { enviarAVentana('atlas:correccion-progreso', JSON.parse(linea.slice('ATLAS_PROGRESO '.length))); } catch (_) { /* telemetría inválida no altera la operación */ }
      }
    });
    proceso.on('error', (error) => reject(error));
    proceso.on('close', (codigo) => {
      if (codigo === 0) {
        resolve(salidaCompleta);
      } else {
        reject(new Error(salidaError.trim() || `El proceso Python termino con codigo ${codigo}`));
      }
    });
  });
}

// Configuración común de toda ingesta Desktop (drop y entrada retomada).
function contextoIngestaDesktop() {
  const configuracion = leerConfiguracion();
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  const carpetaProyecto = configuracion.carpetaProyectoPython || '';
  if (!carpetaProyecto || !fs.existsSync(carpetaProyecto)) {
    throw new Error(
      'config.json no tiene una carpetaProyectoPython valida: ' + (carpetaProyecto || '(vacía)')
    );
  }
  const rutaCatalogos = raizAtlas ? path.join(raizAtlas, 'catalogos_privados') : (configuracion.carpetaCatalogos || '');
  const estadoFuente = estadoCatalogos(rutaCatalogos);
  if (estadoFuente.estado !== 'VALIDO') {
    throw new Error(
      `config.json no tiene una fuente de catalogos valida: ${estadoFuente.estado}`
    );
  }
  const rutaCsvMasivo = raizAtlas ? path.join(raizAtlas, 'operacion', 'actual', 'analisis_completo_guias.csv') : path.join(carpetaProyecto, 'output', 'analisis_completo_guias.csv');
  return { configuracion, raizAtlas, carpetaProyecto, rutaCatalogos, rutaCsvMasivo };
}

function reenviarProgresoPython(linea) {
  const coincide = linea.match(REGEX_PROGRESO_PYTHON);
  if (coincide) {
    enviarAVentana('atlas:procesamiento-progreso', {
      actual: Number(coincide[1]),
      total: Number(coincide[2]),
      archivo: coincide[3],
    });
  }
}

// Bloque RECUPERACIÓN DE ENTRADAS DESKTOP -- una sola ingesta a la vez en
// este proceso: un drop y una entrada retomada nunca corren dos
// analizadores en paralelo sobre el mismo dataset.
let colaIngestaDesktop = Promise.resolve();
function encolarIngestaDesktop(tarea) {
  const resultado = colaIngestaDesktop.then(tarea, tarea);
  colaIngestaDesktop = resultado.catch(() => {});
  return resultado;
}

// Tramo final común (reporte + resumen + carpeta visible) tras el
// analizador -- el mismo para un drop y para una entrada retomada.
async function completarIngestaDesktop(contexto, { marca, carpetaTemporal, nombresArchivo }) {
  const { configuracion, raizAtlas, carpetaProyecto, rutaCatalogos, rutaCsvMasivo } = contexto;
  const carpetaReporteNueva = raizAtlas ? path.join(raizAtlas, 'reportes', `reporte_desktop_${marca}`) : path.join(carpetaProyecto, 'output', `reporte_desktop_${marca}`);
  const rutaSnapshot = path.join(carpetaTemporal, '_snapshot_antes.json');
  const scriptResumen = path.join(carpetaProyecto, 'resumen_procesamiento_desktop.py');

  await ejecutarPython(
    ['generar_reporte_viajes.py', rutaCsvMasivo, carpetaReporteNueva, '--catalogos', rutaCatalogos],
    carpetaProyecto,
    null
  );

  // El analizador ya ejecutó la reconciliación focal de las guías nuevas.
  // No se ejecuta una segunda reconciliación global desde Desktop: sólo se
  // lee el reporte que esa operación focal dejó vigente.
  let carpetaReporteVisible = carpetaReporteNueva;
  if (raizAtlas) {
    try {
      const estadoTrasReconciliar = leerEstadoOperacion(raizAtlas);
      if (estadoTrasReconciliar.ok && estadoTrasReconciliar.reporteVigente) {
        carpetaReporteVisible = estadoTrasReconciliar.reporteVigente;
      }
    } catch (error) {
      // Si no hay estado focal publicado, se muestra el reporte crudo.
      console.error('No se pudo leer el estado focal tras el drop (no critico):', error.message);
    }
  }

  // El resumen detallado es informativo, no critico: si falla, el
  // procesamiento igual se considera exitoso (los datos ya se guardaron).
  let resumen = [];
  try {
    const argumentosResumen = [
      scriptResumen, 'resumen',
      '--csv-masivo', rutaCsvMasivo,
      '--reporte', carpetaReporteVisible,
      '--snapshot', rutaSnapshot,
    ];
    for (const nombre of nombresArchivo) argumentosResumen.push('--archivo', nombre);
    const salidaResumen = await ejecutarPython(argumentosResumen, carpetaProyecto, null);
    resumen = JSON.parse(salidaResumen.trim());
  } catch (error) {
    console.error('No se pudo generar el resumen detallado (no crítico):', error.message);
  }

  escribirConfiguracion({ ...configuracion, carpetaReportes: carpetaReporteVisible });

  return { ok: true, carpetaReportes: carpetaReporteVisible, cantidad: nombresArchivo.length, resumen };
}

ipcMain.handle('atlas:procesar-imagenes', async (event, rutasOrigen) => {
  if (!Array.isArray(rutasOrigen) || rutasOrigen.length === 0) {
    throw new Error('No se recibieron imágenes para procesar.');
  }
  return encolarIngestaDesktop(() => procesarImagenesDesktop(rutasOrigen));
});
ipcMain.handle('atlas:seleccionar-guias', async () => {
  const resultado = await dialog.showOpenDialog(ventanaPrincipal, { title: 'Seleccionar guías ' + empresaDesktop.estadoActual().nombre, properties: ['openFile','multiSelections'], filters: [{ name: 'Guías de despacho', extensions: ['pdf','jpg','jpeg','png'] }] });
  return resultado.canceled ? [] : resultado.filePaths;
});

async function procesarImagenesDesktop(rutasOrigen) {
  const contexto = contextoIngestaDesktop();
  const { raizAtlas, carpetaProyecto, rutaCatalogos, rutaCsvMasivo } = contexto;
  // MBT: solicitud idéntica a la de siempre. Otra empresa: exige perfil
  // documental declarado por el Motor y nunca usa el camino clásico de abajo.
  const solicitud = await ingresoEmpresa.prepararSolicitud({
    operacion: operacionDesktop, raiz: raizAtlas, archivos: rutasOrigen, carpetaProyecto,
    nombreEmpresa: empresaDesktop.estadoActual().nombre,
  });
  if (operacionDesktop.estado().preparada) {
    return operacionDesktop.ejecutar(solicitud, carpetaProyecto).catch((error) => { if (sesionAcceso) sesionAcceso.revisarError(error); throw error; });
  }

  const marca = marcaDeTiempo();
  const carpetaTemporal = raizAtlas ? path.join(raizAtlas, 'operacion', 'entradas', marca) : path.join(carpetaProyecto, 'output', '_entrantes_desktop', marca);
  fs.mkdirSync(carpetaTemporal, { recursive: true });
  const nombresArchivo = rutasOrigen.map((origen) => path.basename(origen));
  for (const origen of rutasOrigen) {
    fs.copyFileSync(origen, path.join(carpetaTemporal, path.basename(origen)));
  }

  const rutaSnapshot = path.join(carpetaTemporal, '_snapshot_antes.json');
  const scriptResumen = path.join(carpetaProyecto, 'resumen_procesamiento_desktop.py');

  // Antes de tocar nada: guarda que numero_transporte ya existian, para poder
  // avisar despues si cada imagen creo un viaje nuevo o se fusiono con uno
  // que ya estaba (sin esto, un drop que se fusiona con un viaje existente
  // no muestra ningun cambio visible y parece que "no hizo nada").
  await ejecutarPython(
    [scriptResumen, 'snapshot', '--csv-masivo', rutaCsvMasivo, '--salida', rutaSnapshot],
    carpetaProyecto,
    null
  );

  await ejecutarPython(
    ['analizar_guias_masivo.py', carpetaTemporal, '--salida', rutaCsvMasivo,
      '--catalogos', rutaCatalogos, '--reconciliar-focal'],
    carpetaProyecto,
    reenviarProgresoPython
  );

  return completarIngestaDesktop(contexto, { marca, carpetaTemporal, nombresArchivo });
}

// Bloque RECUPERACIÓN DE ENTRADAS DESKTOP -- caso real 475193 (lote
// 20261002_125747): imagen copiada + snapshot, Desktop cerrado antes del
// analizador. Al arrancar, el renderer pide la lista (sólo lectura; Motor
// decide qué es "nunca iniciada") y retoma cada lote con el MISMO
// analizador y el mismo tramo final que un drop: misma carpeta, mismo
// snapshot, nunca otra copia ni otro lote. El Motor reclasifica el lote
// bajo un lock propio antes de procesarlo (dos arranques no compiten).
ipcMain.handle('atlas:entradas-desktop-pendientes', async () => {
  try {
    const { raizAtlas, carpetaProyecto } = contextoIngestaDesktop();
    if (!raizAtlas) return { ok: true, pendientes: [] };
    const salida = await ejecutarPython(
      ['retomar_entradas_desktop.py', '--raiz-atlas', raizAtlas, '--listar'], carpetaProyecto, null,
    );
    return { ok: true, pendientes: ultimaLineaJson(salida).pendientes || [] };
  } catch (error) {
    return { ok: false, error: error.message, pendientes: [] };
  }
});

ipcMain.handle('atlas:retomar-entrada-desktop', (event, lote) => encolarIngestaDesktop(async () => {
  const contexto = contextoIngestaDesktop();
  const { raizAtlas, carpetaProyecto, rutaCatalogos, rutaCsvMasivo } = contexto;
  const nombreLote = String(lote || '');
  if (!raizAtlas || !nombreLote || path.basename(nombreLote) !== nombreLote) {
    return { ok: false, retomada: false, estado: 'LOTE_INVALIDO' };
  }
  const salida = await ejecutarPython(
    ['retomar_entradas_desktop.py', '--raiz-atlas', raizAtlas, '--lote', nombreLote,
      '--salida', rutaCsvMasivo, '--catalogos', rutaCatalogos],
    carpetaProyecto,
    reenviarProgresoPython
  );
  const resultado = ultimaLineaJson(salida);
  if (!resultado.retomada) return { ok: true, retomada: false, lote: nombreLote, estado: resultado.estado };
  const carpetaTemporal = path.join(raizAtlas, 'operacion', 'entradas', nombreLote);
  const final = await completarIngestaDesktop(contexto, {
    marca: `${nombreLote}_retomada`, carpetaTemporal, nombresArchivo: resultado.archivos || [],
  });
  return { ...final, retomada: true, lote: nombreLote, estado: resultado.estado };
}));

function ultimaLineaJson(salida) {
  const lineas = String(salida || '').trim().split(/\r?\n/).filter(Boolean);
  return JSON.parse(lineas[lineas.length - 1] || '{}');
}

// Bloque P0 INGESTA FOCAL -- INSTRUMENTAR FLUJO POST-GUARDADO -- causa
// raíz real (guía 474197, perfilado previo): tras `atlas:procesar-
// imagenes` (que ya deja la reconciliación focal publicada) el renderer
// tardaba ~75s adicionales sin que ningún archivo bajo `raizAtlas`
// (G:\) cambiara -- evidencia de que el costo es del lado Desktop
// (lectura/parseo/render), no de Motor. Este handler sólo APPENDEA
// marcas de tiempo que el renderer ya midió con `performance.now()` a un
// archivo LOCAL bajo `userData` (nunca bajo `raizAtlas`/G:\, nunca toca
// datos operacionales) -- puramente diagnóstico, para que la PRÓXIMA
// ingesta real revele en qué etapa se va ese tiempo.
const rutaDiagnosticoTiempos = path.join(app.getPath('userData'), 'diagnostico_tiempos_post_guardado.jsonl');
ipcMain.handle('atlas:registrar-diagnostico-tiempo', (event, datos) => {
  try {
    const linea = JSON.stringify({ ...datos, registrado_en: new Date().toISOString() });
    fs.appendFileSync(rutaDiagnosticoTiempos, linea + '\n', 'utf8');
    return { ok: true };
  } catch (error) {
    return { ok: false, error: error.message };
  }
});

// --- Bloque CONSULTAS ATLAS V1/UNIVERSAL V1 -- "Pregúntale a Atlas" --
// Read-only: consultar_atlas.py nunca escribe nada (ni dataset, ni
// catálogos, ni decisiones) -- sólo lee `viajes.csv`, (dominio
// INCIDENCIAS_DOCUMENTALES) el mismo archivo de incidencias que ya lee
// `atlas:cargar-incidencias-documentales`, y (dominio EVENTOS) los
// mismos envíos Mobile que ya lee `atlas:cargar-envios-mobile-
// historial` -- devuelve un único JSON ya calculado por el Motor
// determinístico.
ipcMain.handle('atlas:consultar-atlas', async (event, { pregunta, rutaViajes }) => {
  const preguntaLimpia = String(pregunta || '').trim();
  if (!preguntaLimpia) {
    throw new Error('Escribe una pregunta para consultar a Atlas.');
  }
  if (!rutaViajes || !fs.existsSync(rutaViajes)) {
    throw new Error('No hay un reporte de viajes cargado para consultar.');
  }
  const configuracion = leerConfiguracion();
  const carpetaProyecto = configuracion.carpetaProyectoPython || '';
  if (!carpetaProyecto || !fs.existsSync(carpetaProyecto)) {
    throw new Error(
      'config.json no tiene una carpetaProyectoPython válida: ' + (carpetaProyecto || '(vacía)')
    );
  }
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  const argumentos = ['consultar_atlas.py', preguntaLimpia, '--viajes', rutaViajes];
  if (raizAtlas) {
    argumentos.push('--incidencias', path.join(raizAtlas, 'catalogos_privados', 'incidencias_documentales.json'));
    argumentos.push('--raiz-atlas', raizAtlas);
  }
  const salida = await ejecutarPython(argumentos, carpetaProyecto, null);
  return JSON.parse(salida.trim());
});

// --- Bloque INCIDENCIAS OPERACIONALES V1.2 -- WIRING DESKTOP -------------
// Última milla sobre atlas_core.gestion_incidencias_conversacional (V1.1,
// ya aprobado, sin cambios): 3 llamadas separadas, cada una un único
// spawn de Python que imprime un único JSON -- mismo patrón que Consultas
// Atlas V1 arriba. "Proponer" NUNCA escribe (sólo interpreta + preview);
// "confirmar" es la ÚNICA puerta de escritura y sólo acepta un `token` ya
// emitido por una propuesta reciente -- nunca reinterpreta texto ni
// confía en un lote que la ventana intente mandar de vuelta.
function _configuracionMotorORaizIncidencias() {
  const configuracion = leerConfiguracion();
  const carpetaProyecto = configuracion.carpetaProyectoPython || '';
  if (!carpetaProyecto || !fs.existsSync(carpetaProyecto)) {
    return { error: 'config.json no tiene una carpetaProyectoPython válida: ' + (carpetaProyecto || '(vacía)') };
  }
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  if (!raizAtlas) {
    return { error: 'No hay una raíz de Atlas configurada.' };
  }
  return { carpetaProyecto, raizAtlas };
}

ipcMain.handle('atlas:incidencias-proponer', async (_event, solicitud) => {
  const texto = String(solicitud?.texto || '').trim();
  const rutaViajes = String(solicitud?.rutaViajes || '').trim();
  if (!texto) return respuestaErrorSegura(new Error('Escriba una instrucción antes de proponer cambios.'));
  if (!rutaViajes || !fs.existsSync(rutaViajes)) {
    return respuestaErrorSegura(new Error('No hay un reporte de viajes cargado para proponer cambios.'));
  }
  const entorno = _configuracionMotorORaizIncidencias();
  if (entorno.error) return respuestaErrorSegura(new Error(entorno.error));
  try {
    const script = path.join(entorno.carpetaProyecto, 'proponer_incidencias_operacionales.py');
    if (!fs.existsSync(script)) throw new Error('El Motor instalado todavía no permite proponer incidencias operacionales.');
    const salida = await ejecutarPython(
      [script, texto, '--raiz-atlas', entorno.raizAtlas, '--viajes', rutaViajes], entorno.carpetaProyecto, null,
    );
    const datos = JSON.parse(salida.trim());
    if (!datos.ok) return respuestaErrorSegura(new Error(datos.error || 'No se pudo interpretar la instrucción.'));
    // El token sólo se emite cuando SÍ se interpretó algo -- nada que
    // confirmar después si `interpretado` es falso (texto no reconocido).
    let token = null;
    if (datos.interpretado) {
      limpiarPropuestasIncidenciasVencidas();
      token = crypto.randomUUID();
      propuestasIncidenciasPendientes.set(token, { acciones: datos.acciones || [], creadoEn: Date.now() });
    }
    return { ok: true, token, ...datos };
  } catch (error) {
    return respuestaErrorSegura(error);
  }
});

ipcMain.handle('atlas:incidencias-confirmar', async (_event, solicitud) => {
  const token = String(solicitud?.token || '').trim();
  const rutaViajes = String(solicitud?.rutaViajes || '').trim();
  const entrada = propuestasIncidenciasPendientes.get(token);
  if (!entrada) {
    // Nunca "no hace nada" en silencio: el humano ve por qué no pudo
    // confirmar (propuesta vencida, ya cancelada, o un token ajeno).
    return respuestaErrorSegura(new Error('Esta propuesta ya no está disponible (expiró o no existe) -- vuelva a escribir la instrucción.'));
  }
  if (!rutaViajes || !fs.existsSync(rutaViajes)) {
    return respuestaErrorSegura(new Error('No hay un reporte de viajes cargado para confirmar cambios.'));
  }
  const entorno = _configuracionMotorORaizIncidencias();
  if (entorno.error) return respuestaErrorSegura(new Error(entorno.error));
  try {
    const script = path.join(entorno.carpetaProyecto, 'confirmar_incidencias_operacionales.py');
    if (!fs.existsSync(script)) throw new Error('El Motor instalado todavía no permite confirmar incidencias operacionales.');
    const argumentos = [
      script, '--raiz-atlas', entorno.raizAtlas, '--viajes', rutaViajes,
      '--acciones', JSON.stringify(entrada.acciones), '--actor', 'JAVIER_DESKTOP', '--confirmado',
    ];
    const salida = await ejecutarPython(argumentos, entorno.carpetaProyecto, null);
    const datos = JSON.parse(salida.trim());
    if (!datos.ok) return respuestaErrorSegura(new Error(datos.error || 'No se pudo aplicar el lote.'));
    // Idempotencia deliberada: el token NO se borra aquí -- confirmar de
    // nuevo (doble clic, reintento de red) vuelve a llamar al mismo Motor
    // idempotente y reporta "ya_registrados" en vez de duplicar o fallar.
    // Sí se limpia solo (TTL) o al cancelar explícitamente.
    return { ok: true, ...datos };
  } catch (error) {
    return respuestaErrorSegura(error);
  }
});

ipcMain.handle('atlas:incidencias-cancelar', async (_event, solicitud) => {
  const token = String(solicitud?.token || '').trim();
  propuestasIncidenciasPendientes.delete(token);
  return { ok: true };
});

// B1 · Atlas (operador): un turno de conversación. Desktop NO interpreta
// ni escribe nada: envía el texto a `b1_operador_cli.py` con la misma
// conversación y representa la respuesta. Preview, confirmación ("sí") y
// ejecución pertenecen a la capa canónica de acciones del Motor.
ipcMain.handle('atlas:b1-atender', async (_event, solicitud) => {
  const texto = String(solicitud?.texto || '').trim();
  const conversacionId = String(solicitud?.conversacionId || '').trim();
  const entorno = _configuracionMotorORaizIncidencias();
  if (entorno.error) return respuestaErrorSegura(new Error(entorno.error));
  if (!texto) return respuestaErrorSegura(new Error('Escriba una instrucción.'));
  if (!PATRON_CONVERSACION_B1.test(conversacionId)) return respuestaErrorSegura(new Error('Conversación B1 inválida.'));
  try {
    const autorizada = operacionDesktop.estado().autorizada;
    const salida = await ejecutarPython([
      path.join(entorno.carpetaProyecto, 'b1_consulta_cli.py'), '--raiz-atlas', entorno.raizAtlas,
      '--texto', texto, ...(autorizada ? ['--derivar-operacionales'] : []),
    ], entorno.carpetaProyecto, null);
    const respuesta = JSON.parse(salida.trim());
    if (respuesta.estado !== 'REQUIERE_OPERADOR') return { ok: true, ...respuesta };
    const turno = await ejecutarPython([
      path.join(entorno.carpetaProyecto, 'b1_operador_cli.py'), '--raiz-atlas', entorno.raizAtlas,
      '--conversacion', conversacionId, '--texto', texto, '--usuario', 'JAVIER_DESKTOP',
    ], entorno.carpetaProyecto, null);
    return { ok: true, ...JSON.parse(turno.trim()) };
  } catch (error) { return respuestaErrorSegura(error); }
});

ipcMain.handle('atlas:incidencias-consultar', async (_event, solicitud) => {
  const texto = String(solicitud?.texto || '').trim();
  const rutaViajes = String(solicitud?.rutaViajes || '').trim();
  if (!texto) throw new Error('Escribe una pregunta para consultar incidencias.');
  if (!rutaViajes || !fs.existsSync(rutaViajes)) {
    throw new Error('No hay un reporte de viajes cargado para consultar.');
  }
  const entorno = _configuracionMotorORaizIncidencias();
  if (entorno.error) throw new Error(entorno.error);
  const script = path.join(entorno.carpetaProyecto, 'consultar_incidencias_operacionales.py');
  const salida = await ejecutarPython(
    [script, texto, '--raiz-atlas', entorno.raizAtlas, '--viajes', rutaViajes], entorno.carpetaProyecto, null,
  );
  return JSON.parse(salida.trim());
});

// --- Bloque CATALOGOS V2 -- fichas completas de entidades (read-only) ---
// Mismo patrón que Consultas Atlas V1: un solo spawn de Python, un solo
// JSON de salida. Se pide UNA vez por apertura/refresco de la pestaña
// Catálogos (nunca por cada clic -- ver Sección 13 del bloque); Desktop
// cachea el snapshot completo en el renderer y filtra/arma fichas en
// memoria.
// Bloque CATÁLOGOS DISPONIBLES AL ENTRAR -- el snapshot pasa por una caché
// local por firma de contenido (ver src/fichas_catalogos_cache.js): Python
// sólo corre, en segundo plano y con prioridad baja, cuando las entradas
// cambiaron.
async function construirFichasCatalogos(raizAtlas) {
  const configuracion = leerConfiguracion();
  const carpetaProyecto = configuracion.carpetaProyectoPython || '';
  if (!carpetaProyecto || !fs.existsSync(carpetaProyecto)) {
    throw new Error(
      'config.json no tiene una carpetaProyectoPython válida: ' + (carpetaProyecto || '(vacía)')
    );
  }
  const salida = await ejecutarPython(
    ['construir_fichas_catalogos.py', '--raiz-atlas', raizAtlas], carpetaProyecto, null, null, { prioridadBaja: true }
  );
  return JSON.parse(salida.trim());
}

const cacheFichasCatalogos = crearCacheFichasCatalogos({
  rutaCache: path.join(app.getPath('userData'), 'fichas_catalogos_cache.json'),
  construir: construirFichasCatalogos,
  notificar: (meta) => enviarAVentana('atlas:fichas-catalogos-actualizadas', meta),
});

function raizAtlasParaFichas() {
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  if (!raizAtlas) {
    throw new Error('No hay una raíz de Atlas configurada.');
  }
  return raizAtlas;
}

ipcMain.handle('atlas:cargar-fichas-catalogos', () => cacheFichasCatalogos.obtener(raizAtlasParaFichas()));
registrarIpcFichasDocumentales({ ipcMain, resolverRaiz: raizAtlasParaFichas, shell: require('electron').shell });

ipcMain.handle('atlas:adjuntar-licencia-chofer', async (_evento, solicitud) => {
  const fichaId = String(solicitud && solicitud.fichaId || '');
  const referenciaCatalogo = String(solicitud && solicitud.referenciaCatalogo || '');
  const vencimiento = String(solicitud && solicitud.vencimiento || '');
  const clase = String(solicitud && solicitud.clase || '').trim().toUpperCase();
  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(fichaId)
      || !referenciaCatalogo || !/^\d{4}-\d{2}-\d{2}$/.test(vencimiento) || !/^[A-Z][0-9]{0,2}$/.test(clase)) {
    throw new Error('Los datos de licencia no son válidos.');
  }
  const seleccionado = await dialog.showOpenDialog(ventanaPrincipal, {
    title: 'Seleccionar licencia de conducir', properties: ['openFile'],
    filters: [{ name: 'Licencias PDF o imagen', extensions: ['pdf', 'jpg', 'jpeg', 'png'] }],
  });
  if (seleccionado.canceled || !seleccionado.filePaths[0]) return { ok: false, cancelado: true };
  const configuracion = leerConfiguracion();
  const carpetaProyecto = configuracion.carpetaProyectoPython || '';
  if (!carpetaProyecto || !fs.existsSync(carpetaProyecto)) throw new Error('No se encuentra el Motor configurado.');
  const salida = await ejecutarPython([
    path.join(carpetaProyecto, 'registrar_licencia_chofer.py'), '--raiz-atlas', raizAtlasParaFichas(),
    '--ficha-id', fichaId, '--referencia-catalogo', referenciaCatalogo,
    '--vencimiento', vencimiento, '--clase', clase, '--archivo', seleccionado.filePaths[0],
  ], carpetaProyecto, null);
  return JSON.parse(salida.trim());
});

// Una persona registra que la imagen única de la licencia es el anverso.
ipcMain.handle('atlas:clasificar-anverso-licencia', async (_evento, solicitud) => {
  const s = solicitud || {};
  const fichaId = String(s.fichaId || '');
  const referencia = String(s.referenciaCatalogo || '');
  const documentoId = String(s.documentoId || '');
  const sha256 = String(s.sha256 || '');
  const autor = String(s.autor || '').trim();
  if (s.confirmacionHumana !== true || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(fichaId)
      || !referencia || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(documentoId)
      || !/^[0-9a-f]{64}$/i.test(sha256) || autor.length < 2 || autor.length > 80) {
    throw new Error('Revise la imagen y confirme que corresponde al anverso.');
  }
  const carpetaProyecto = leerConfiguracion().carpetaProyectoPython || '';
  if (!carpetaProyecto || !fs.existsSync(carpetaProyecto)) throw new Error('No se encuentra el Motor configurado.');
  const salida = await ejecutarPython([
    path.join(carpetaProyecto, 'clasificar_anverso_licencia.py'), '--raiz-atlas', raizAtlasParaFichas(),
    '--ficha-id', fichaId, '--referencia-catalogo', referencia, '--documento-id', documentoId, '--sha256', sha256,
    '--autor', autor, '--confirmo-revision-humana',
  ], carpetaProyecto, null);
  return JSON.parse(salida.trim());
});

ipcMain.handle('atlas:confirmar-licencia-chofer', async (_evento, solicitud) => {
  const s = solicitud || {};
  const fichaId = String(s.fichaId || '');
  const referencia = String(s.referenciaCatalogo || '');
  const documentoId = String(s.documentoId || '');
  const sha256 = String(s.sha256 || '');
  const rut = String(s.rut || '').trim();
  const nombre = String(s.nombre || '').trim();
  const clase = String(s.clase || '').trim().toUpperCase();
  const vencimiento = String(s.vencimiento || '');
  const autor = String(s.autor || '').trim();
  if (s.confirmacionHumana !== true || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(fichaId)
      || !referencia || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(documentoId)
      || !/^[0-9a-f]{64}$/i.test(sha256) || !rut || rut.length > 20 || !nombre || nombre.length > 150
      || !/^[A-Z][0-9]{0,2}$/.test(clase) || !/^\d{4}-\d{2}-\d{2}$/.test(vencimiento) || autor.length < 2 || autor.length > 80) {
    throw new Error('Revise los datos y confirme que revisó la licencia.');
  }
  const carpetaProyecto = leerConfiguracion().carpetaProyectoPython || '';
  if (!carpetaProyecto || !fs.existsSync(carpetaProyecto)) throw new Error('No se encuentra el Motor configurado.');
  const salida = await ejecutarPython([
    path.join(carpetaProyecto, 'confirmar_licencia_chofer.py'), '--raiz-atlas', raizAtlasParaFichas(),
    '--ficha-id', fichaId, '--referencia-catalogo', referencia, '--documento-id', documentoId, '--sha256', sha256,
    '--rut', rut, '--nombre', nombre, '--clase', clase, '--vencimiento', vencimiento,
    '--autor', autor, '--confirmo-revision-humana',
  ], carpetaProyecto, null);
  return JSON.parse(salida.trim());
});

ipcMain.handle('atlas:precargar-fichas-catalogos', () => {
  const raizAtlas = resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') });
  return cacheFichasCatalogos.precargar(raizAtlas);
});

function crearVentana() {
  const tituloBase = modoConsulta.sintetica ? 'Atlas — PRUEBA LOCAL — DATOS SINTÉTICOS' : operacionDesktop.estado().autorizada ? 'Atlas — Registro de viajes' : app.isPackaged
    ? 'Atlas — Registro de viajes — SOLO CONSULTA'
    : 'Atlas Viajes — DESARROLLO';
  const tituloVentana = empresaDesktop.titulo(tituloBase);
  ventanaPrincipal = new BrowserWindow({
    width: entornoAtlas.preactivacion ? 1366 : 1320,
    height: entornoAtlas.preactivacion ? 768 : 880,
    minWidth: 900,
    minHeight: 600,
    title: tituloVentana,
    icon: path.join(__dirname, 'build', 'icon.ico'),
    backgroundColor: '#f6f4ef',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: true,
    },
  });

  // El <title> del HTML no debe ocultar la identidad del entorno.
  ventanaPrincipal.on('page-title-updated', (evento) => {
    evento.preventDefault();
    ventanaPrincipal.setTitle(tituloVentana);
  });

  Menu.setApplicationMenu(empresaDesktop.menu({
    Menu, dialog, app, ventana: ventanaPrincipal,
    raiz: resolverRaizAtlas({ configurada: almacenRaizAtlas.get('ruta', '') }),
    motor: leerConfiguracion().carpetaProyectoPython,
  }));
  const politicaRed = instalarPoliticaRed({
    session: ventanaPrincipal.webContents.session,
    shell: require('electron').shell,
  });
  politicaRed.configurarVentana(ventanaPrincipal);
  if (!entornoAtlas.preactivacion) {
    ventanaPrincipal.webContents.session.on('will-download', (evento, item) => {
      const eleccion = dialog.showSaveDialogSync(ventanaPrincipal, { title: 'Guardar exportación', defaultPath: item.getFilename() });
      if (!eleccion) { item.cancel(); return; }
      try { modoConsulta.comprobarExportacion(eleccion); item.setSavePath(eleccion); }
      catch (error) { item.cancel(); dialog.showErrorBox('Exportación bloqueada', error.message); }
    });
  }
  if (entornoAtlas.preactivacion) {
    ventanaPrincipal.webContents.on('console-message', (_evento, nivel, mensaje) => {
      console.log(`[Atlas renderer nivel ${nivel}] ${mensaje}`);
    });
    ventanaPrincipal.webContents.session.on('will-download', (_evento, item) => {
      const raiz = process.env.ATLAS_PREACTIVACION_ROOT;
      const destino = path.join(raiz, 'exportaciones', path.basename(item.getFilename()));
      item.setSavePath(destino);
      console.log(`[Atlas preactivación] descarga temporal=${destino}`);
    });
  }

  ventanaPrincipal.loadFile(path.join(__dirname, 'src', 'atlas_viajes.html'));

  ventanaPrincipal.on('closed', () => {
    ventanaPrincipal = null;
  });
}

if ((modoConsulta.sintetica || (operacionDesktop.estado().autorizada && process.env.ATLAS_E2E_ROOT)) && process.argv.includes('--atlas-prueba-ingreso')) require('./scripts/probar_ingreso_aislado');
if (operacionDesktop.estado().autorizada && !modoConsulta.sintetica && process.argv.includes('--atlas-validacion-482553')) require('./scripts/validar_guia_real');
app.on('second-instance', () => {
  if (!ventanaPrincipal) return;
  if (ventanaPrincipal.isMinimized()) ventanaPrincipal.restore();
  ventanaPrincipal.focus();
});
app.whenReady().then(async () => {
  if (!instanciaPropia) return;
  if (empresaDesktop.resolverBloqueo({ dialog, app })) return;
  // Con sesión Motor, el Motor debe reconocerla antes de mostrar ningún dato.
  if (sesionAcceso && !(await sesionAcceso.confirmarMotor())) return;
  crearVentana();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      crearVentana();
    }
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});
