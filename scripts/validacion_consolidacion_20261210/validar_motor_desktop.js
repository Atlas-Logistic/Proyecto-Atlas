'use strict';
// node validar_motor_desktop.js <mundo> <win-unpacked "actualizada"> <evidencia> <repo Desktop bc804ce>
//
// Consolidación 10/12/2026: valida el Desktop candidato bc804ce (asar
// 2A74D1FB, tomado del ZIP privado descargado de Drive) CONTRA EL MOTOR
// INTEGRADO REAL (f638430 + 311f562 + 949cbe4), con `exigir_identidad: true`
// en las dos empresas ficticias. Es el camino que la validación 14/14 de
// Desktop no cubrió (se hizo sin Motor). Comprueba:
//   A. Motor directo con el MISMO entorno que arma Desktop (entornoEmpresa):
//      sesiones por empresa, una sesión de MBT no vale en Norte ni al revés.
//   B. Pantalla de acceso real (CDP): ingreso escrito y con contraseña
//      recordada pasando por `usuarios_atlas.py iniciar-sesion`; cada ingreso
//      deja una sesión Motor en la carpeta de SU empresa.
//   C. Separación de cuentas: mismo usuario en dos empresas, cifrado
//      trasplantado entre cuentas rechazado, rol que sólo el Motor rechaza.
//   D. Reinicio con otro ejecutable, cambio de contraseña y revocación.
//   E. Ninguna contraseña en claro; lo real (asar, LOCALAPPDATA) intacto.
// El mundo lo prepara scripts/preparar_prueba_humana_multiempresa.js de
// Desktop con --motor <copia git archive del Motor integrado>.
const assert = require('node:assert/strict');
const { execFileSync, spawnSync } = require('node:child_process');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

const [carpeta, appActualizada, evidenciaDir, repoDesktop] = process.argv.slice(2).map((p) => path.resolve(p || ''));
for (const p of [carpeta, appActualizada, evidenciaDir]) if (!p.toLowerCase().startsWith('c:\\atlas\\pruebas\\')) { console.error('Uso: <mundo> <win-unpacked actualizada> <evidencia> <repo Desktop> (todo bajo C:\\Atlas\\pruebas)'); process.exit(2); }
const acceso = require(path.join(repoDesktop, 'src', 'acceso_desktop'));
const identidad = require(path.join(repoDesktop, 'src', 'identidad_desktop'));
const { idCuenta } = require(path.join(repoDesktop, 'src', 'cuentas_recordadas'));

const datos = path.join(carpeta, 'datos');
const local = path.join(datos, 'local');
const mbt = path.join(datos, 'Unidad', 'Atlas');
const NORTE = 'transportes-norte';
const norte = path.join(datos, 'Unidad', 'Atlas_empresas', NORTE);
const vbs = path.join(carpeta, 'Abrir Atlas PRUEBA.vbs');
const vbsActualizada = path.join(carpeta, 'Abrir Atlas PRUEBA (actualizada).vbs');
const archivoCuentas = path.join(local, 'Atlas', 'acceso', 'cuentas_recordadas.json');
const configAcceso = JSON.parse(fs.readFileSync(path.join(local, 'Atlas', 'desktop_acceso.json'), 'utf8'));
const carpetaMotor = configAcceso.carpeta_motor;
const SESIONES = { mbt: path.join(local, 'Atlas', 'identidad', 'sesiones'), norte: path.join(local, 'Atlas', 'empresas', NORTE, 'identidad', 'sesiones') };
const UD = {
  acceso: path.join(local, 'Atlas', 'acceso', 'ventana'),
  mbt: path.join(datos, 'mbt_userdata'),
  norte: path.join(local, 'Atlas', 'empresas', NORTE, 'desktop'),
};
const LOCAL_REAL = process.env.LOCALAPPDATA;
const real = {
  asar: path.join(LOCAL_REAL, 'Programs', 'Atlas Viajes', 'resources', 'app.asar'),
  acceso: path.join(LOCAL_REAL, 'Atlas', 'acceso'),
  configuracion: path.join(LOCAL_REAL, 'Atlas', 'desktop_acceso.json'),
  sesiones: path.join(LOCAL_REAL, 'Atlas', 'identidad', 'sesiones'),
};
const CLAVES = {
  ana: 'Prueba-Ana-2026', anaNorte: 'Prueba-Ana-Norte-2026', bruno: 'Prueba-Bruno-2026', carla: 'Prueba-Carla-2026',
  anaNueva: 'Prueba-Ana-Nueva-2026', admin: 'Prueba-Admin-MBT-2026',
};
const ID = {
  anaMbt: idCuenta('mbt', 'ana.prueba'), anaNorte: idCuenta(NORTE, 'ana.prueba'), bruno: idCuenta(NORTE, 'bruno.prueba'),
  carla: idCuenta(NORTE, 'carla.prueba'), admin: idCuenta('mbt', 'admin.prueba'),
};
const MSJ_RECORDADA_INVALIDA = 'La contraseña recordada ya no es válida y se quitó de este equipo. Escriba la contraseña actual.';
const MSJ_SIN_RECORDADA = 'Esta cuenta no tiene una contraseña recordada en este equipo. Escríbala.';
const MSJ_INCORRECTOS = 'Usuario o contraseña incorrectos.';

const evidencia = [];
const anotar = (paso, detalle = {}) => { evidencia.push({ paso, ...detalle }); console.log(`OK ${paso}`); };
const sha = (ruta) => crypto.createHash('sha256').update(fs.readFileSync(ruta)).digest('hex').toUpperCase();
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));
const contar = (d) => { try { return fs.readdirSync(d).filter((n) => n.endsWith('.json')).length; } catch (_) { return 0; } };
const sesionesMotor = () => ({ mbt: contar(SESIONES.mbt), norte: contar(SESIONES.norte) });
async function hasta(pred, ms, que) {
  const limite = Date.now() + ms;
  for (;;) { const r = await pred(); if (r) return r; if (Date.now() > limite) throw new Error(`Tiempo agotado: ${que}`); await esperar(300); }
}
function procesos() {
  const salida = execFileSync('powershell.exe', ['-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name='Atlas Viajes.exe'\" | Select-Object ProcessId,ExecutablePath,CommandLine | ConvertTo-Json -Compress"], { encoding: 'utf8' }).trim();
  return (salida ? [].concat(JSON.parse(salida)) : []).filter((p) => !String(p.CommandLine).includes('--type='));
}
const base = path.dirname(carpeta).toLowerCase();
const principales = () => procesos().filter((p) => String(p.ExecutablePath).toLowerCase().startsWith(base)).map((p) => p.ProcessId);
const tituloVentana = (pid) => { try { return execFileSync('powershell.exe', ['-NoProfile', '-Command', `[Console]::OutputEncoding = [Text.Encoding]::UTF8; (Get-Process -Id ${pid}).MainWindowTitle`], { encoding: 'utf8' }).trim(); } catch (_) { return ''; } };
const limpiarPuertos = () => { for (const d of Object.values(UD)) fs.rmSync(path.join(d, 'DevToolsActivePort'), { force: true }); };
const leerCuentas = () => JSON.parse(fs.readFileSync(archivoCuentas, 'utf8'));
const resumenCuentas = () => { const d = leerCuentas(); return { ultima: d.ultima, cuentas: d.cuentas.map((c) => ({ id: c.id, empresa: c.empresa, usuario: c.usuario, con_contrasena: Boolean(c.contrasena_protegida) })) }; };
const cuenta = (id) => resumenCuentas().cuentas.find((c) => c.id === id);

// ---- CDP (igual que el arnés de Desktop) ------------------------------------
function cdp(p, comandos) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(p.webSocketDebuggerUrl);
    const resultados = [];
    let i = 0;
    const t = setTimeout(() => { ws.close(); reject(new Error('CDP sin respuesta')); }, 60000);
    const siguiente = () => {
      if (i >= comandos.length) { clearTimeout(t); ws.close(); resolve(resultados); return; }
      const [method, params] = comandos[i];
      ws.send(JSON.stringify({ id: i + 1, method, params }));
    };
    ws.onopen = siguiente;
    ws.onmessage = (m) => {
      const r = JSON.parse(m.data);
      if (r.id !== i + 1) return;
      if (r.error || (r.result && r.result.exceptionDetails)) { clearTimeout(t); ws.close(); reject(new Error(JSON.stringify(r.error || r.result.exceptionDetails).slice(0, 400))); return; }
      resultados.push(r.result && r.result.result ? r.result.result.value : r.result);
      i += 1; siguiente();
    };
    ws.onerror = (e) => { clearTimeout(t); reject(new Error(String(e.message || e))); };
  });
}
const evaluar = async (p, expresion) => (await cdp(p, [['Runtime.evaluate', { expression: expresion, awaitPromise: true, returnByValue: true }]]))[0];
async function pagina(userData, que) {
  const archivo = path.join(userData, 'DevToolsActivePort');
  const puerto = await hasta(() => fs.existsSync(archivo) && fs.readFileSync(archivo, 'utf8').split(/\r?\n/)[0], 90000, `DevTools ${que}`);
  return hasta(async () => {
    try {
      const lista = await (await fetch(`http://127.0.0.1:${puerto}/json/list`)).json();
      const p = lista.find((t) => t.type === 'page' && t.url.startsWith('file:'));
      if (!p) return null;
      return (await evaluar(p, "location.protocol + '|' + document.readyState")) === 'file:|complete' ? p : null;
    } catch (_) { return null; }
  }, 60000, `página ${que}`);
}
async function abrirLanzador(que, lanzador = vbs) {
  assert.deepEqual(principales(), [], `sin procesos de prueba antes de ${que}`);
  limpiarPuertos();
  spawnSync('wscript.exe', [lanzador, '--depuracion'], { stdio: 'ignore' });
  const p = await pagina(UD.acceso, que);
  await hasta(() => evaluar(p, "document.getElementById('empresa').options.length > 0").catch(() => false), 20000, `empresas ${que}`);
  await esperar(300);
  return p;
}
const estadoUI = (p) => evaluar(p, `(() => {
  const $ = (id) => document.getElementById(id);
  return { opciones: Array.from($('cuenta').options).slice(1).map((o) => [o.value, o.textContent]), cuenta: $('cuenta').value, empresa: $('empresa').value,
    usuario: $('usuario').value, contrasena: $('contrasena').value, recordarContrasena: $('recordar-contrasena').checked,
    foco: document.activeElement && document.activeElement.id, mensaje: $('mensaje').textContent };
})()`);
const elegirCuenta = (p, id) => evaluar(p, `(() => { const s = document.getElementById('cuenta'); s.value = ${JSON.stringify(id)}; s.dispatchEvent(new Event('change')); return s.value; })()`);
const marcar = (p, id, valor) => evaluar(p, `(() => { const c = document.getElementById(${JSON.stringify(id)}); if (c.checked !== ${valor}) c.click(); return c.checked; })()`);
async function escribir(p, id, texto) {
  await evaluar(p, `(() => { const e = document.getElementById(${JSON.stringify(id)}); e.focus(); e.value = ''; e.dispatchEvent(new Event('input')); return true; })()`);
  await cdp(p, [['Input.insertText', { text: texto }]]);
}
const elegirEmpresa = (p, empresa) => evaluar(p, `(() => { const s = document.getElementById('empresa'); s.value = ${JSON.stringify(empresa)}; s.dispatchEvent(new Event('change')); return s.value; })()`);
// Con Motor la verificación lanza Python: hasta 60 s de espera del mensaje final.
const enviar = (p) => evaluar(p, `(async () => {
  const $ = (id) => document.getElementById(id);
  const fin = new Promise((resolve) => {
    const listo = () => { const m = $('mensaje').textContent; if (m && m !== 'Verificando…') { obs.disconnect(); resolve(m); } };
    const obs = new MutationObserver(listo);
    obs.observe($('mensaje'), { childList: true, characterData: true, subtree: true });
    setTimeout(() => { obs.disconnect(); resolve($('mensaje').textContent); }, 60000);
  });
  $('ingresar').click();
  return fin;
})()`);
async function ingresoManual(p, empresa, usuario, clave, { recordarUsuario = true, recordarContrasena = false } = {}) {
  await elegirCuenta(p, '');
  await elegirEmpresa(p, empresa);
  await escribir(p, 'usuario', usuario);
  await escribir(p, 'contrasena', clave);
  await marcar(p, 'recordar-usuario', recordarUsuario);
  await marcar(p, 'recordar-contrasena', recordarContrasena);
  return enviar(p);
}
async function sesionYCerrar(userData, prefijo, que) {
  const p = await pagina(userData, que);
  const pid = await hasta(() => { const l = principales(); return l.length === 1 ? l[0] : null; }, 30000, `solo la sesión (${que})`);
  const titulo = await hasta(() => { const t = tituloVentana(pid); return t.startsWith('[') ? t : null; }, 30000, `título ${que}`);
  assert.ok(titulo.startsWith(prefijo), `${que}: ${titulo}`);
  // Sesión Motor viva mientras la ventana está abierta; Desktop la cierra al salir.
  const durante = sesionesMotor();
  await evaluar(p, 'window.close(), true').catch(() => true);
  await hasta(() => principales().length === 0, 30000, `cierre de ${que}`);
  const despues = await hasta(() => { const x = sesionesMotor(); return x.mbt + x.norte === 0 ? x : null; }, 30000, `cierre de la sesión Motor (${que})`);
  ultimaSesion = { titulo, durante, despues };
  return titulo;
}
let ultimaSesion = null;
async function cerrarLanzador(p) {
  await evaluar(p, 'window.close(), true').catch(() => true);
  await hasta(() => principales().length === 0, 15000, 'cierre del lanzador');
}
function registro(raiz) { return path.join(raiz, ...acceso.RUTA_REGISTRO); }
function modificarRegistro(raiz, cambio) { const r = JSON.parse(fs.readFileSync(registro(raiz), 'utf8')); cambio(r); fs.writeFileSync(registro(raiz), JSON.stringify(r, null, 2)); }
function modificarUsuario(raiz, usuario, cambio) {
  modificarRegistro(raiz, (r) => { const u = r.usuarios.find((x) => x.usuario === usuario); if (u) Object.assign(u, cambio); else r.usuarios.push({ usuario, ...cambio }); });
}
function buscarClavesEnClaro() {
  const agujas = [];
  for (const c of Object.values(CLAVES)) agujas.push(Buffer.from(c, 'utf8'), Buffer.from(c, 'utf16le'), Buffer.from(Buffer.from(c).toString('base64')));
  const hallazgos = [];
  let n = 0;
  const recorrer = (d) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const ruta = path.join(d, e.name);
      if (e.isDirectory()) { recorrer(ruta); continue; }
      let b; try { b = fs.readFileSync(ruta); } catch (_) { continue; }
      n += 1;
      if (agujas.some((a) => b.includes(a))) hallazgos.push(path.relative(datos, ruta));
    }
  };
  recorrer(datos);
  return { archivos: n, hallazgos };
}

// Entorno base del lanzador de prueba (el .vbs retira ATLAS_* y credenciales).
function entornoBase() {
  const env = {};
  for (const [k, v] of Object.entries(process.env)) if (!/TOKEN|SECRET|API_KEY|CREDENTIAL|PASSWORD|^ATLAS_|^ELECTRON_|^NODE_OPTIONS$/i.test(k)) env[k] = v;
  const vbsTexto = fs.readFileSync(vbs).subarray(2).toString('utf16le');
  Object.assign(env, { LOCALAPPDATA: local, TEMP: path.join(datos, 'temp'), TMP: path.join(datos, 'temp'), ATLAS_PYTHON: /env\("ATLAS_PYTHON"\) = "([^"]+)"/.exec(vbsTexto)[1] });
  return env;
}
async function codigoMotor(promesa) { try { await promesa; return 'SIN_ERROR'; } catch (e) { return e.codigo || e.message; } }

(async () => {
  fs.mkdirSync(evidenciaDir, { recursive: true });
  assert.ok(fs.existsSync(path.join(datos, 'SOLO_DATOS_SINTETICOS')) && fs.existsSync(vbs), 'mundo sintético preparado');
  assert.ok(fs.existsSync(path.join(carpetaMotor, 'usuarios_atlas.py')), 'Motor integrado en la configuración de acceso');
  assert.deepEqual(principales(), [], 'no debe haber una prueba abierta');
  const antes = { asar: sha(real.asar), accesoReal: fs.existsSync(real.acceso), configuracionReal: fs.existsSync(real.configuracion), sesionesReales: contar(real.sesiones) };
  // Identidad EXIGIDA en las dos empresas: todo ingreso pasa por el Motor.
  modificarRegistro(mbt, (r) => { r.exigir_identidad = true; });
  modificarRegistro(norte, (r) => { r.exigir_identidad = true; });
  modificarUsuario(norte, 'ana.prueba', { nombre: 'Ana Prueba', rol: 'consulta', activo: true, password_hash: acceso.hashContrasena(CLAVES.anaNorte) });
  const textoVbs = fs.readFileSync(vbs).subarray(2).toString('utf16le');
  const exeOriginal = /app = "([^"]+)"/.exec(textoVbs)[1];
  fs.writeFileSync(vbsActualizada, Buffer.concat([Buffer.from([0xff, 0xfe]), Buffer.from(textoVbs.replace(exeOriginal, path.join(appActualizada, 'Atlas Viajes.exe')), 'utf16le')]));
  const asarPrueba = sha(path.join(path.dirname(exeOriginal), 'resources', 'app.asar'));
  anotar('preparación: exigir_identidad=true en MBT y Norte; Motor integrado', { carpetaMotor, asarPrueba, asarReal: antes.asar, exeOriginal });

  // ---- A. Motor directo con el entorno que arma Desktop ----------------------
  const envBase = entornoBase();
  const envMbt = identidad.entornoEmpresa(envBase, { raizMbt: mbt, empresa: 'mbt', carpetaMotor });
  const envNorte = identidad.entornoEmpresa(envBase, { raizMbt: mbt, empresa: NORTE, carpetaMotor });
  const sMbt = await identidad.iniciarSesionMotor({ carpetaMotor, env: envMbt, usuario: 'ana.prueba', contrasena: CLAVES.ana });
  assert.deepEqual([sMbt.empresa_id, sMbt.usuario, sMbt.rol], ['mbt', 'ana.prueba', 'operacion']);
  const sNorte = await identidad.iniciarSesionMotor({ carpetaMotor, env: envNorte, usuario: 'ana.prueba', contrasena: CLAVES.anaNorte });
  assert.deepEqual([sNorte.empresa_id, sNorte.usuario, sNorte.rol], [NORTE, 'ana.prueba', 'consulta']);
  assert.deepEqual(sesionesMotor(), { mbt: 1, norte: 1 }, 'cada sesión en la carpeta de su empresa');
  const yoMbt = await identidad.quienSoy({ carpetaMotor, env: envMbt, sesion: sMbt.sesion });
  assert.equal(yoMbt.empresa_id, 'mbt');
  const cruce1 = await codigoMotor(identidad.quienSoy({ carpetaMotor, env: envNorte, sesion: sMbt.sesion }));
  const cruce2 = await codigoMotor(identidad.quienSoy({ carpetaMotor, env: envMbt, sesion: sNorte.sesion }));
  assert.ok(['SESION_INVALIDA', 'SESION_DE_OTRA_EMPRESA'].includes(cruce1), cruce1);
  assert.ok(['SESION_INVALIDA', 'SESION_DE_OTRA_EMPRESA'].includes(cruce2), cruce2);
  const ajena = await codigoMotor(identidad.iniciarSesionMotor({ carpetaMotor, env: envNorte, usuario: 'ana.prueba', contrasena: CLAVES.ana }));
  assert.equal(ajena, 'CREDENCIALES_INVALIDAS', 'la contraseña de ana@MBT no abre sesión Motor en Norte');
  assert.equal(await identidad.cerrarSesionMotor({ carpetaMotor, env: envMbt, sesion: sMbt.sesion }), true);
  assert.equal(await identidad.cerrarSesionMotor({ carpetaMotor, env: envNorte, sesion: sNorte.sesion }), true);
  assert.deepEqual(sesionesMotor(), { mbt: 0, norte: 0 });
  anotar('A. Motor real: sesiones por empresa; una sesión no vale en la otra; contraseña ajena rechazada', { cruceMbtEnNorte: cruce1, cruceNorteEnMbt: cruce2 });

  // ---- B. Pantalla de acceso con el Motor real -------------------------------
  let p = await abrirLanzador('acceso 1');
  assert.equal(await ingresoManual(p, 'mbt', 'ana.prueba', CLAVES.ana, { recordarContrasena: true }), 'Abriendo MBT…');
  let t = await sesionYCerrar(UD.mbt, '[MBT · Ana Prueba]', 'MBT Ana');
  let s = ultimaSesion.durante;
  assert.deepEqual(s, { mbt: 1, norte: 0 }, 'sesión Motor sólo en la carpeta de MBT');
  assert.equal(cuenta(ID.anaMbt).con_contrasena, true);
  anotar('B1. ana@MBT escrita: sesión Motor en la carpeta de MBT mientras está abierta y cerrada al salir; contraseña recordada', { titulo: t, ...ultimaSesion });

  p = await abrirLanzador('acceso 2');
  let ui = await estadoUI(p);
  assert.deepEqual([ui.cuenta, ui.recordarContrasena, ui.foco], [ID.anaMbt, true, 'ingresar']);
  assert.equal(await enviar(p), 'Abriendo MBT…');
  t = await sesionYCerrar(UD.mbt, '[MBT · Ana Prueba]', 'MBT Ana recordada');
  assert.deepEqual(ultimaSesion.durante, { mbt: 1, norte: 0 }, 'sesión Motor abierta con la contraseña recordada');
  anotar('B2. ana@MBT con contraseña RECORDADA abre sesión mediante el Motor real', { ...ultimaSesion });

  // ---- C. Separación de cuentas de distintas empresas -----------------------
  p = await abrirLanzador('acceso 3');
  await elegirEmpresa(p, NORTE);
  ui = await estadoUI(p);
  assert.deepEqual([ui.cuenta, ui.contrasena], ['', ''], 'otra empresa: sin contraseña heredada');
  await escribir(p, 'usuario', 'ana.prueba');
  await escribir(p, 'contrasena', CLAVES.ana);
  assert.equal(await enviar(p), MSJ_INCORRECTOS, 'la contraseña de ana@MBT no vale en Norte');
  await escribir(p, 'contrasena', CLAVES.anaNorte);
  await marcar(p, 'recordar-contrasena', true);
  assert.equal(await enviar(p), 'Abriendo Norte (ficticia)…');
  t = await sesionYCerrar(UD.norte, '[Norte (ficticia) · Ana Prueba]', 'Norte Ana');
  assert.ok(t.includes('SOLO CONSULTA'), t);
  assert.deepEqual(ultimaSesion.durante, { mbt: 0, norte: 1 }, 'sesión Motor sólo en la carpeta de Norte');
  anotar('C1. mismo usuario en dos empresas: dos cuentas y sesiones Motor en carpetas separadas (Norte en SOLO CONSULTA)', { ...ultimaSesion });

  p = await abrirLanzador('acceso 4');
  assert.equal(await ingresoManual(p, NORTE, 'bruno.prueba', CLAVES.bruno, { recordarContrasena: true }), 'Abriendo Norte (ficticia)…');
  await sesionYCerrar(UD.norte, '[Norte (ficticia) · Bruno Prueba]', 'Norte Bruno');
  p = await abrirLanzador('acceso 5');
  assert.equal(await ingresoManual(p, NORTE, 'carla.prueba', CLAVES.carla), 'Abriendo Norte (ficticia)…');
  await sesionYCerrar(UD.norte, '[Norte (ficticia) · Carla Prueba]', 'Norte Carla');
  let r = resumenCuentas();
  assert.deepEqual(new Set(r.cuentas.map((c) => c.id)).size, 4);
  anotar('C2. cuatro cuentas de dos empresas, ids distintos sha256(empresa+usuario)', { cuentas: r.cuentas });

  // Rol que Desktop acepta pero el Motor no (administrador antiguo): no abre ni se recuerda.
  p = await abrirLanzador('acceso rol antiguo');
  const msjRol = await ingresoManual(p, 'mbt', 'admin.prueba', CLAVES.admin, { recordarContrasena: true });
  assert.equal(msjRol, identidad.ErrorIdentidadDesktop && new identidad.ErrorIdentidadDesktop('CREDENCIALES_INVALIDAS').message);
  await esperar(1500);
  assert.equal(principales().length, 1, 'rechazo del Motor: no se abrió sesión');
  assert.equal(cuenta(ID.admin), undefined, 'una cuenta rechazada por el Motor no se recuerda');
  await cerrarLanzador(p);
  anotar('C3. rol «administrador» antiguo: el Motor lo rechaza, no hay sesión ni cuenta recordada', { mensaje: msjRol });

  // Cifrado trasplantado: el de ana@MBT copiado en la entrada ana@Norte.
  const crudo = leerCuentas();
  const origen = crudo.cuentas.find((c) => c.id === ID.anaMbt);
  const destino = crudo.cuentas.find((c) => c.id === ID.anaNorte);
  const cifradoNorte = destino.contrasena_protegida;
  destino.contrasena_protegida = origen.contrasena_protegida;
  fs.writeFileSync(archivoCuentas, JSON.stringify(crudo, null, 2));
  p = await abrirLanzador('acceso trasplante');
  await elegirCuenta(p, ID.anaNorte);
  assert.equal(await enviar(p), MSJ_SIN_RECORDADA);
  await esperar(1000);
  assert.equal(principales().length, 1, 'cifrado ajeno: no se abrió sesión');
  assert.equal(cuenta(ID.anaNorte).con_contrasena, false, 'el cifrado ajeno se borra');
  assert.equal(cuenta(ID.anaMbt).con_contrasena, true, 'la cuenta de origen sigue intacta');
  assert.notEqual(cifradoNorte, origen.contrasena_protegida);
  await escribir(p, 'contrasena', CLAVES.anaNorte);
  await marcar(p, 'recordar-contrasena', true);
  assert.equal(await enviar(p), 'Abriendo Norte (ficticia)…');
  await sesionYCerrar(UD.norte, '[Norte (ficticia) · Ana Prueba]', 'Norte Ana re-recordada');
  anotar('C4. cifrado de ana@MBT trasplantado a ana@Norte: rechazado y borrado, sin sesión; origen intacto', {});

  // ---- D. Reinicio con otro ejecutable, cambio de contraseña, revocación -----
  p = await abrirLanzador('acceso actualizado', vbsActualizada);
  const exeActual = procesos().find((x) => x.ProcessId === principales()[0]).ExecutablePath;
  assert.equal(path.resolve(exeActual).toLowerCase(), path.join(appActualizada, 'Atlas Viajes.exe').toLowerCase());
  await elegirCuenta(p, ID.bruno);
  assert.equal(await enviar(p), 'Abriendo Norte (ficticia)…');
  const tBruno = await sesionYCerrar(UD.norte, '[Norte (ficticia) · Bruno Prueba]', 'Norte Bruno (actualizada)');
  assert.deepEqual(ultimaSesion.durante, { mbt: 0, norte: 1 });
  p = await abrirLanzador('acceso actualizado 2', vbsActualizada);
  await elegirCuenta(p, ID.anaMbt);
  assert.equal(await enviar(p), 'Abriendo MBT…');
  const tAna = await sesionYCerrar(UD.mbt, '[MBT · Ana Prueba]', 'MBT Ana (actualizada)');
  assert.deepEqual(ultimaSesion.durante, { mbt: 1, norte: 0 });
  anotar('D1. otro ejecutable en otra carpeta: cuentas recordadas de ambas empresas entran vía Motor', { exeActual, tBruno, tAna });

  modificarUsuario(mbt, 'ana.prueba', { password_hash: acceso.hashContrasena(CLAVES.anaNueva) });
  p = await abrirLanzador('acceso cambio');
  await elegirCuenta(p, ID.anaMbt);
  assert.equal(await enviar(p), MSJ_RECORDADA_INVALIDA);
  assert.equal(cuenta(ID.anaMbt).con_contrasena, false);
  assert.equal(cuenta(ID.anaNorte).con_contrasena, true, 'la otra cuenta de ana no se toca');
  await escribir(p, 'contrasena', CLAVES.anaNueva);
  assert.equal(await enviar(p), 'Abriendo MBT…');
  await sesionYCerrar(UD.mbt, '[MBT · Ana Prueba]', 'MBT Ana nueva');
  anotar('D2. cambio de contraseña: recordada rechazada y borrada; la nueva abre sesión Motor', {});

  modificarUsuario(norte, 'bruno.prueba', { activo: false });
  p = await abrirLanzador('acceso revocado');
  await elegirCuenta(p, ID.bruno);
  assert.equal(await enviar(p), MSJ_RECORDADA_INVALIDA);
  await escribir(p, 'contrasena', CLAVES.bruno);
  assert.equal(await enviar(p), MSJ_INCORRECTOS);
  await esperar(1000);
  assert.equal(principales().length, 1, 'revocado: sin sesión');
  await cerrarLanzador(p);
  const revocado = await codigoMotor(identidad.iniciarSesionMotor({ carpetaMotor, env: envNorte, usuario: 'bruno.prueba', contrasena: CLAVES.bruno }));
  assert.equal(revocado, 'CREDENCIALES_INVALIDAS', 'el Motor tampoco abre sesión a la cuenta revocada');
  anotar('D3. revocación: ni Desktop ni Motor abren sesión; la recordada se borra', { motor: revocado });

  // ---- E. Sin contraseñas en claro; lo real intacto --------------------------
  const busqueda = buscarClavesEnClaro();
  assert.deepEqual(busqueda.hallazgos, []);
  anotar('E1. ninguna contraseña en claro en el mundo (cuentas, perfil Chromium, sesiones y fallos del Motor)', { archivosRevisados: busqueda.archivos, sesiones: sesionesMotor() });
  assert.deepEqual(principales(), []);
  assert.equal(sha(real.asar), antes.asar);
  assert.equal(fs.existsSync(real.acceso), antes.accesoReal);
  assert.equal(fs.existsSync(real.configuracion), antes.configuracionReal);
  assert.equal(contar(real.sesiones), antes.sesionesReales);
  anotar('E2. lo real intacto: asar instalado, LOCALAPPDATA\\Atlas (acceso, configuración, sesiones Motor), sin procesos de prueba', { asar: antes.asar });

  const final = leerCuentas();
  fs.writeFileSync(path.join(evidenciaDir, 'resumen_validacion.json'), JSON.stringify({
    fecha: new Date().toISOString(), mundo: carpeta, carpetaMotor, asarPrueba, exe: exeOriginal, exeActualizado: path.join(appActualizada, 'Atlas Viajes.exe'),
    pasos: evidencia, cuentasFinal: { ...final, cuentas: final.cuentas.map((c) => ({ ...c, contrasena_protegida: c.contrasena_protegida ? '<cifrado>' : null })) },
  }, null, 2));
  console.log(`TODO OK: ${evidencia.length} comprobaciones. Evidencia: ${path.join(evidenciaDir, 'resumen_validacion.json')}`);
})().catch((e) => {
  console.error('FALLA:', e && e.stack || e);
  try { fs.mkdirSync(evidenciaDir, { recursive: true }); fs.writeFileSync(path.join(evidenciaDir, 'falla.json'), JSON.stringify({ error: String(e && e.stack || e), pasos: evidencia }, null, 2)); } catch (_) { /* */ }
  process.exitCode = 1;
});
