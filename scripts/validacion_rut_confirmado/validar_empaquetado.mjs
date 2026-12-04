// Validación en Atlas Viajes EMPAQUETADO (asar A6CE4580, el instalado en
// CASA) del caso real 0000373363: corrección de chofer/RUT de la 492408
// desde la ficha B1 con «Aplicar a todas las guías», manejada por DOM vía CDP.
//
//   node validar_empaquetado.mjs <app win-unpacked> <motor> <python> <fixture Atlas> <trabajo> <etiqueta>
//
// Copia el fixture (estado real previo a la corrección) a <trabajo>/<etiqueta>.
// Aislado: LOCALAPPDATA y userData propios, sin variables ATLAS_* heredadas
// (sin token Cloud), ATLAS_PRUEBA_ROOT y proxy inválido.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import path from 'node:path';

const [app, motor, python, fixture, trabajo, etiqueta] = process.argv.slice(2);
if (!/pruebas/i.test(fixture) || !/pruebas/i.test(trabajo)) throw new Error('fixture y trabajo deben estar bajo C:\\Atlas\\pruebas');
const base = path.join(trabajo, etiqueta);
if (fs.existsSync(base)) throw new Error(`${base} ya existe`);
const raiz = path.join(base, 'Atlas');
fs.cpSync(fixture, raiz, { recursive: true });
fs.writeFileSync(path.join(raiz, 'SOLO_DATOS_SINTETICOS'), 'Copia aislada del estado previo a la corrección real 0000373363.');
const local = path.join(base, 'local');
fs.mkdirSync(path.join(local, 'Atlas'), { recursive: true });
// En modo de prueba main.js exige userData y config DENTRO de ATLAS_PRUEBA_ROOT.
fs.mkdirSync(path.join(raiz, 'temp'), { recursive: true });
const config = path.join(raiz, 'temp', 'config_desktop.json');
fs.writeFileSync(config, JSON.stringify({ carpetaProyectoPython: motor }));
const operacion = path.join(local, 'Atlas', 'desktop_operacion.json');
fs.writeFileSync(operacion, JSON.stringify({ habilitada: true, autorizada: true, raiz, proyecto: motor, python, ocr_provider: 'easyocr' }));

const puerto = await new Promise((ok) => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => ok(p)); }); });
const sinRed = 'http://127.0.0.1:9';
const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !/^ATLAS_/i.test(k)));
Object.assign(env, { LOCALAPPDATA: local, ATLAS_DATA_DIR: raiz, ATLAS_PRUEBA_ROOT: raiz,
  ATLAS_USER_DATA_PATH: path.join(raiz, 'temp', 'ud'), ATLAS_CONFIG_PATH: config, ATLAS_PYTHON: python,
  ATLAS_OPERACION_CONFIG: operacion, HTTP_PROXY: sinRed, HTTPS_PROXY: sinRed, http_proxy: sinRed, https_proxy: sinRed,
  NO_PROXY: '', no_proxy: '' });
for (const k of ['ELECTRON_RUN_AS_NODE', 'PYTHONPATH', 'ANTHROPIC_API_KEY', 'OPENROUTESERVICE_API_KEY', 'GROQ_API_KEY']) delete env[k];
const registro = fs.createWriteStream(path.join(base, 'desktop.log'));
const exe = path.join(app, 'Atlas Viajes.exe');
const proceso = spawn(exe, [`--remote-debugging-port=${puerto}`, '--enable-logging=stderr'], { env, stdio: ['ignore', 'pipe', 'pipe'], windowsHide: false });
proceso.stdout.pipe(registro); proceso.stderr.on('data', (d) => registro.write(d));
let salida = null; proceso.on('exit', (c) => { salida = c; });

const esperar = (ms) => new Promise((r) => setTimeout(r, ms));
let ws; let id = 0; let ultimaLista = []; const pendientes = new Map();
async function conectar() {
  const limite = Date.now() + 120000;
  while (Date.now() < limite) {
    try {
      const lista = await (await fetch(`http://127.0.0.1:${puerto}/json/list`)).json();
      ultimaLista = lista.map((t) => `${t.type} ${t.url}`);
      const pagina = lista.find((t) => t.type === 'page' && t.url.includes('atlas_viajes.html'));
      if (pagina) {
        ws = new WebSocket(pagina.webSocketDebuggerUrl);
        await new Promise((ok, mal) => { ws.onopen = ok; ws.onerror = () => mal(new Error('websocket')); });
        ws.onmessage = (e) => { const d = JSON.parse(e.data); const p = pendientes.get(d.id); if (p) { pendientes.delete(d.id); p(d); } };
        return;
      }
    } catch (_) { /* aún arrancando */ }
    if (salida !== null) throw new Error(`Desktop terminó con código ${salida}`);
    await esperar(500);
  }
  throw new Error('sin ventana principal: ' + JSON.stringify(ultimaLista));
}
async function js(expresion) {
  const n = ++id;
  const respuesta = await new Promise((ok) => { pendientes.set(n, ok); ws.send(JSON.stringify({ id: n, method: 'Runtime.evaluate', params: { expression: expresion, awaitPromise: true, returnByValue: true } })); });
  const r = respuesta.result || {};
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result?.value;
}

const FUNCIONES = `
window.__h = {
  esperar: (ms) => new Promise((r) => setTimeout(r, ms)),
  async hasta(fn, ms = 240000, nombre = '') {
    const fin = Date.now() + ms;
    while (Date.now() < fin) { const v = fn(); if (v) return v; await this.esperar(150); }
    throw new Error('timeout ' + nombre + ': ' + (document.getElementById('b1-detalle').innerText || '').slice(0, 600));
  },
  d: () => document.getElementById('b1-detalle'),
  async consultar(texto) {
    document.querySelector('#tab-consultas-atlas').click();
    document.getElementById('b1-respuesta').style.display = 'none';
    document.getElementById('consultas-pregunta').value = texto;
    document.getElementById('consultas-form').requestSubmit();
    await this.hasta(() => document.getElementById('b1-respuesta').style.display === 'block'
      && !document.getElementById('consultas-boton').disabled && this.d().querySelector('.b1-ficha'), 240000, 'ficha');
    return this.pantalla();
  },
  click(sel) { const el = this.d().querySelector(sel); if (!el) throw new Error('no existe ' + sel); el.click(); },
  async irAGuia(numero) {
    for (let i = 0; i < 10; i++) {
      if ((this.d().querySelector('.b1-ficha-guia h4') || {}).textContent.includes(numero)) return true;
      const sig = this.d().querySelector('[data-b1-ficha-nav="1"]');
      if (!sig || sig.disabled) break;
      sig.click(); await this.esperar(200);
    }
    throw new Error('guía ' + numero + ' no está en la ficha');
  },
  escribir(campo, valor, cambio) {
    const el = this.d().querySelector('[data-ficha-input][data-campo="' + campo + '"]');
    if (!el) throw new Error('sin campo editable ' + campo);
    el.value = valor; el.dispatchEvent(new Event('input', { bubbles: true }));
    if (cambio) el.dispatchEvent(new Event('change', { bubbles: true }));
  },
  comun(campo) {
    const c = this.d().querySelector('[data-ficha-comun="' + campo + '"]');
    if (!c) throw new Error('sin «Aplicar a todas las guías» para ' + campo);
    if (!c.checked) { c.checked = true; c.dispatchEvent(new Event('change', { bubbles: true })); }
  },
  valor(campo) { const el = this.d().querySelector('[data-ficha-input][data-campo="' + campo + '"]'); return el ? el.value : null; },
  async revisar() {
    this.click('[data-b1-ficha-revisar]');
    await this.hasta(() => this.d().querySelector('.b1-ficha-revision') || this.d().querySelector('.b1-ficha-aviso-alerta'), 240000, 'revision');
    return this.pantalla();
  },
  async confirmar() {
    const t = performance.now();
    this.click('[data-b1-ficha-confirmar]');
    await this.hasta(() => this.d().querySelector('.b1-ficha-aviso-ok') || this.d().querySelector('.b1-ficha-aviso-alerta'), 600000, 'confirmar');
    return { ...this.pantalla(), segundos: Math.round(performance.now() - t) / 1000 };
  },
  pantalla() {
    const d = this.d();
    const tabla = (sel) => [...d.querySelectorAll(sel + ' table tbody tr')].map((tr) => [...tr.cells].map((c) => c.textContent));
    return {
      guia: (d.querySelector('.b1-ficha-guia h4') || {}).textContent || '',
      revision: tabla('.b1-ficha-revision'),
      aviso: (d.querySelector('.b1-ficha-aviso-edicion') || {}).innerText || '',
      avisoTipo: ((d.querySelector('.b1-ficha-aviso-edicion') || {}).className || ''),
      campos: [...d.querySelectorAll('.b1-ficha-campo')].map((c) => ({ campo: c.dataset.campo, nivel: c.dataset.nivel, estado: c.dataset.estado, texto: c.innerText })),
    };
  },
};0`;

const r = { etiqueta, motor };
try {
  await conectar();
  await js(`new Promise((ok) => { const f = () => document.readyState === 'complete' && document.querySelector('#tab-consultas-atlas') ? ok(true) : setTimeout(f, 300); f(); })`);
  await esperar(4000);
  await js(`window.alert = (m) => console.error('[alert] ' + m); window.confirm = () => false;0`);
  await js(FUNCIONES);
  const q = JSON.stringify;
  const viajeDesktop = async () => {
    const datos = JSON.parse(await js(`window.atlasAPI.cargarLocalRapido().then((x) => JSON.stringify(x))`) || '{}');
    const hallados = [];
    const recorrer = (x, ruta) => {
      if (Array.isArray(x)) { x.forEach((y, k) => recorrer(y, ruta + '[' + k + ']')); return; }
      if (x && typeof x === 'object') {
        if (String(x.numero_transporte || '').includes('373363') && ('ruts_chofer' in x || 'motivos_revision' in x)) hallados.push({ ruta, v: x });
        for (const [k, y] of Object.entries(x)) recorrer(y, ruta + '.' + k);
      } else if (typeof x === 'string' && x.includes('373363') && x.includes('ruts_chofer') && x.length < 5e7) {
        hallados.push({ ruta, csv: true });
      }
    };
    recorrer(datos, '$');
    let v = (hallados.find((h) => h.v) || {}).v;
    const csv = (datos.viajes || {}).contenido;
    if (!v && typeof csv === 'string') {
      // Columnas hasta ruts_chofer: sin comillas en viajes.csv; basta la línea del viaje.
      const lineas = csv.replace(/^﻿/, '').split(/\r?\n/);
      const cab = lineas[0].split(';');
      const linea = lineas.find((l) => l.split(';')[1] === '0000373363');
      if (linea) { const x = linea.split(';'); v = Object.fromEntries(cab.slice(0, 15).map((k, i) => [k, x[i]])); }
    }
    return v ? { estado: v.estado, motivos_revision: v.motivos_revision, ruts_chofer: v.ruts_chofer, choferes: v.choferes, numeros_guia: v.numeros_guia, ruta: hallados.map((h) => h.ruta) }
      : { claves: Object.keys(datos), hallados: hallados.map((h) => h.ruta), tipo: typeof csv,
        inicio: typeof csv === 'string' ? csv.slice(0, 200) : JSON.stringify(datos.viajes).slice(0, 300),
        linea: typeof csv === 'string' ? (csv.split(/\r?\n/).find((l) => l.includes('373363')) || '').slice(0, 600) : '' };
  };
  r.viajeAntes = await viajeDesktop();
  r.inicio = await js(`__h.consultar(${q('ficha del transporte 0000373363')})`);
  await js(`__h.irAGuia('492408')`);
  await js(`__h.click('[data-b1-ficha-editar]');0`);
  r.antes492408 = await js(`({ chofer: __h.valor('chofer'), rut: __h.valor('rut_chofer') })`);
  await js(`__h.escribir('chofer', ${q('RODRIGO NAHUELÑIR')}, true);0`);
  await js(`__h.hasta(() => __h.valor('rut_chofer') && __h.valor('rut_chofer') !== ${q(r.antes492408.rut)}, 10000, 'autocompletar RUT')`);
  await js(`__h.comun('chofer');0`);
  await js(`__h.comun('rut_chofer');0`);
  r.editado = await js(`({ chofer: __h.valor('chofer'), rut: __h.valor('rut_chofer') })`);
  r.revision = await js(`__h.revisar()`);
  r.resultado = await js(`__h.confirmar()`);
  r.fichaTrasAplicar = r.resultado.campos.filter((c) => /chofer/.test(c.campo));
  await esperar(1500);
  r.viajeDespues = await viajeDesktop();
  r.reconsulta = await js(`__h.consultar(${q('ficha del transporte 0000373363')})`);
  const rutGuias = [];
  for (const g of ['492407', '492408']) {
    await js(`__h.irAGuiaDesde0 = async (n) => { while (!__h.d().querySelector('[data-b1-ficha-nav="-1"]').disabled) { __h.d().querySelector('[data-b1-ficha-nav="-1"]').click(); await __h.esperar(150); } return __h.irAGuia(n); };0`);
    await js(`__h.irAGuiaDesde0(${q(g)})`);
    const p = await js(`__h.pantalla()`);
    rutGuias.push({ guia: g, campos: p.campos.filter((c) => c.nivel === 'GUIA' && /chofer/.test(c.campo)).map((c) => [c.campo, c.estado, c.texto.replace(/\s+/g, ' ')]) });
  }
  r.fichaReleida = rutGuias;
  r.viajeEnFicha = r.reconsulta.campos.filter((c) => c.nivel !== 'GUIA' && /chofer|motivo|estado/.test(c.campo)).map((c) => [c.campo, c.estado, c.texto.replace(/\s+/g, ' ')]);
} catch (error) {
  r.error = String(error?.stack || error);
}
fs.writeFileSync(path.join(base, 'resultado.json'), JSON.stringify(r, null, 2));
spawn('taskkill', ['/T', '/F', '/PID', String(proceso.pid)]);
console.log(JSON.stringify({ error: r.error, confirmar_s: r.resultado?.segundos, aviso: r.resultado?.aviso, revision: r.revision?.revision,
  viajeAntes: r.viajeAntes, viajeDespues: r.viajeDespues, fichaReleida: r.fichaReleida }, null, 1));
await esperar(1500);
process.exit(0);
