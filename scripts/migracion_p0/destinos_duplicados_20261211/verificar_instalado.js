'use strict';
// Verificacion SOLO LECTURA del Desktop con Motor e05dd60 (destinos duplicados B1), abierto con CDP local (127.0.0.1):
//   set ELECTRON_RUN_AS_NODE=1 & "Atlas Viajes.exe" verificar_desktop.js <puerto> <salida.json>
// Arranque sin pedir usuario, modo operacion, consulta B1, Revision, Excel en memoria y vista previa del PDF
// (abierta y cerrada sin descargar). No confirma nada ni escribe datos operacionales.
// Corre con el propio exe de Atlas (Electron 31 = Node 20: tiene fetch pero NO WebSocket global), por eso
// incluye un cliente WebSocket minimo (texto, sin extensiones) para el protocolo de depuracion.
const fs = require('node:fs');
const http = require('node:http');
const crypto = require('node:crypto');

class WebSocketMinimo {
  constructor(url) {
    const u = new URL(url);
    const clave = crypto.randomBytes(16).toString('base64');
    this.buffer = Buffer.alloc(0); this.partes = [];
    const req = http.request({ host: u.hostname, port: u.port, path: u.pathname + u.search,
      headers: { Connection: 'Upgrade', Upgrade: 'websocket', 'Sec-WebSocket-Version': '13', 'Sec-WebSocket-Key': clave } });
    req.on('upgrade', (res, socket, head) => {
      this.socket = socket;
      socket.on('data', (d) => this._leer(d));
      socket.on('error', (e) => this.onerror && this.onerror(e));
      if (head && head.length) this._leer(head);
      this.onopen && this.onopen();
    });
    req.on('response', (res) => this.onerror && this.onerror(new Error(`sin upgrade: HTTP ${res.statusCode}`)));
    req.on('error', (e) => this.onerror && this.onerror(e));
    req.end();
  }
  _leer(d) {
    this.buffer = Buffer.concat([this.buffer, d]);
    for (;;) {
      if (this.buffer.length < 2) return;
      const fin = (this.buffer[0] & 0x80) !== 0; const op = this.buffer[0] & 0x0f;
      let largo = this.buffer[1] & 0x7f; let pos = 2;
      if (largo === 126) { if (this.buffer.length < 4) return; largo = this.buffer.readUInt16BE(2); pos = 4; }
      else if (largo === 127) { if (this.buffer.length < 10) return; largo = Number(this.buffer.readBigUInt64BE(2)); pos = 10; }
      if (this.buffer.length < pos + largo) return;
      const datos = this.buffer.subarray(pos, pos + largo); this.buffer = this.buffer.subarray(pos + largo);
      if (op === 8) { this.close(); return; }
      if (op === 9) { this._enviar(10, datos); continue; }
      if (op === 1 || op === 0) {
        this.partes.push(datos);
        if (fin) { const texto = Buffer.concat(this.partes).toString('utf8'); this.partes = []; this.onmessage && this.onmessage({ data: texto }); }
      }
    }
  }
  _enviar(op, datos) {
    const mascara = crypto.randomBytes(4); const n = datos.length;
    const cab = n < 126 ? Buffer.from([0x80 | op, 0x80 | n])
      : n < 65536 ? Buffer.concat([Buffer.from([0x80 | op, 0x80 | 126]), Buffer.from([n >> 8, n & 0xff])])
        : (() => { const b = Buffer.alloc(10); b[0] = 0x80 | op; b[1] = 0x80 | 127; b.writeBigUInt64BE(BigInt(n), 2); return b; })();
    const cuerpo = Buffer.from(datos); for (let i = 0; i < n; i++) cuerpo[i] ^= mascara[i % 4];
    this.socket.write(Buffer.concat([cab, mascara, cuerpo]));
  }
  send(texto) { this._enviar(1, Buffer.from(texto, 'utf8')); }
  close() { try { this.socket && this.socket.end(); this.socket && this.socket.destroy(); } catch (_) { /* cerrado */ } }
}
const WS = typeof WebSocket === 'function' ? WebSocket : WebSocketMinimo;

const [puerto, salida] = [process.argv[2] || '9555', process.argv[3]];
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));
async function paginas() { return (await (await fetch(`http://127.0.0.1:${puerto}/json/list`)).json()).filter((t) => t.type === 'page'); }
function evaluar(p, expresion, ms = 240000) {
  return new Promise((resolve, reject) => {
    const ws = new WS(p.webSocketDebuggerUrl);
    const t = setTimeout(() => { ws.close(); reject(new Error('CDP sin respuesta')); }, ms);
    ws.onopen = () => ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expresion, awaitPromise: true, returnByValue: true } }));
    ws.onmessage = (m) => { const r = JSON.parse(m.data); if (r.id !== 1) return; clearTimeout(t); ws.close(); if (r.result.exceptionDetails) reject(new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 500))); else resolve(r.result.result.value); };
    ws.onerror = (e) => { clearTimeout(t); reject(new Error(String((e && e.message) || e))); };
  });
}
(async () => {
  const r = {};
  let principal;
  for (let i = 0; i < 240 && !principal; i++) { try { principal = (await paginas()).find((t) => /atlas_viajes\.html/.test(t.url)); } catch (_) { /* aun arrancando */ } if (!principal) await esperar(500); }
  if (!principal) throw new Error('sin ventana principal (¿pantalla de acceso?)');
  r.url = principal.url.replace(/^.*\//, '');
  Object.assign(r, await evaluar(principal, `(async () => {
    for (let i = 0; i < 480 && !(window.atlasAPI && typeof VIAJES !== 'undefined' && VIAJES && VIAJES.length); i++) await new Promise((x) => setTimeout(x, 250));
    const modo = await window.atlasAPI.modoOperacion();
    const empresa = await window.atlasAPI.empresaActiva();
    const t0 = Date.now(); const b1 = await window.atlasAPI.b1Atender('verificacion-casa-' + Date.now(), 'Cuántos viajes tienen revisión'); const b1ms = Date.now() - t0;
    const d = await window.atlasAPI.cargarDecisionesPendientes();
    const listaDecisiones = (d) => { try { const x = d && d.decisionesPendientes; const j = x && x.contenido ? JSON.parse(x.contenido) : (x || d || {}); return Array.isArray(j) ? j : (j.decisiones || j.pendientes || []); } catch (_) { return []; } };
    const t1 = Date.now(); const blob = await generarExcel(false); const excelMs = Date.now() - t1;
    return { titulo: document.title, viajes: VIAJES.length, soloConsulta: modo.soloConsulta, empresa: empresa && (empresa.nombre || empresa.empresa || empresa),
      b1: { ok: b1.ok, mensaje: String(b1.mensaje || '').slice(0, 160), ms: b1ms },
      revision: { ok: d && d.ok !== false, decisiones: listaDecisiones(d).length },
      excel: { bytes: blob ? blob.size : 0, filas: ULTIMO_FILTRADO.length, ms: excelMs },
      accesoVisible: !!document.getElementById('formulario') };
  })()`));
  // Suspension documental (mismas comprobaciones que validar_suspension_tarjetas de Codex), solo lectura.
  r.suspension = await evaluar(principal, `(async () => {
    const t = document.getElementById('tab-incidencias');
    const pestanaOculta = !!t && t.hidden && getComputedStyle(t).display === 'none';
    const q = await window.atlasAPI.consultarAtlas('Cuantas incidencias documentales hay', RUTA_VIAJES_ACTUAL);
    const qb = await window.atlasAPI.b1Atender('verificacion-casa-' + Date.now(), 'Cuantas incidencias documentales hay');
    await ejecutarConsulta('Cuantas incidencias documentales hay');
    const pantalla = document.getElementById('consultas-respuesta-principal').innerText + ' ' + document.getElementById('consultas-error').innerText;
    return { pantalla: pantalla.slice(0, 200), pestanaOculta, existePestana: !!t, estado: q && q.estado, texto: String((q && q.texto_respuesta) || '').slice(0, 200),
      b1: String((qb && qb.mensaje) || '').slice(0, 200) };
  })()`);
  // Rutas pendientes (11/12): tarjetas de ruta de destinos confirmados (1ffd69c/1f71761) visibles en Revision,
  // con la causa y la indicacion de corregir con B1, sin botones propios. Solo lectura: abre y lee la pestana.
  r.rutas = await evaluar(principal, `(async () => {
    const d = await window.atlasAPI.cargarDecisionesPendientes();
    const listaDecisiones = (d) => { try { const x = d && d.decisionesPendientes; const j = x && x.contenido ? JSON.parse(x.contenido) : (x || d || {}); return Array.isArray(j) ? j : (j.decisiones || j.pendientes || []); } catch (_) { return []; } };
    const lista = listaDecisiones(d);
    const rutas = lista.filter((x) => x && x.contexto && x.contexto.revision_ruta_destino_confirmado);
    document.getElementById('tab-revision-atlas').click();
    let texto = '';
    // Revision muestra un caso a la vez: recorrerlos con «Siguiente» (solo navegacion).
    await new Promise((x) => setTimeout(x, 3000));
    for (let i = 0; i < 200; i++) {
      const ant = [...document.querySelectorAll('#revision-atlas button')].find((b) => /Anterior/.test(b.innerText));
      const m0 = ((document.getElementById('revision-atlas') || {}).innerText || '').match(/CASO (\\d+) DE/);
      if (!ant || ant.disabled || !m0 || m0[1] === '1') break; ant.click(); await new Promise((x) => setTimeout(x, 300));
    }
    let instrucciones = 0; let conBotones = 0; let casos = 0;
    for (let i = 0; i < 200; i++) {
      texto = (document.getElementById('revision-atlas') || {}).innerText || '';
      const m = texto.match(/CASO (\\d+) DE (\\d+)/); casos++;
      if (/Corrija la direcci\u00f3n y comuna en/.test(texto)) {
        instrucciones++;
        if ([...document.querySelectorAll('#revision-atlas .revision-acciones button')].some((b) => b.innerText.trim())) conBotones++;
      }
      if (!m || m[1] === m[2]) break;
      const sig = [...document.querySelectorAll('#revision-atlas button')].find((b) => /Siguiente/.test(b.innerText));
      if (!sig || sig.disabled) break; sig.click(); await new Promise((x) => setTimeout(x, 700));
    }
    document.getElementById('tab-viajes') && document.getElementById('tab-viajes').click();
    return { tarjetasRuta: rutas.length, guias: rutas.map((x) => x.documento && x.documento.numero_guia).sort(),
      instruccionesVisibles: instrucciones, conBotones, casos, causaVisible: instrucciones > 0, badge: (document.getElementById('badge-revision-atlas') || {}).innerText || '' };
  })()`);
  // Destinos duplicados B1 (e05dd60): SOLO consultas de lectura; nunca se elige ubicacion ni se confirma.
  r.duplicados = await evaluar(principal, `(async () => {
    const conv = 'verificacion-duplicados-' + Date.now();
    const t0 = Date.now(); const lista = await window.atlasAPI.b1Atender(conv, 'destinos duplicados'); const ms = Date.now() - t0;
    const g = await window.atlasAPI.b1Atender(conv, 'destinos duplicados de GALVARINO 8501');
    const s = await window.atlasAPI.b1Atender(conv, 'destinos duplicados de SANTA ISABEL 585');
    const q = await window.atlasAPI.b1Atender(conv, 'destinos duplicados de PDTE. RIESCO 5903');
    const tablas = (x) => (x && x.tablas || []).map((t) => ({ tipo: t.tipo, filas: (t.filas || []).map((f) => f.join(' | ').slice(0, 160)) }));
    return { ms, listado: { estado: lista.estado, mensaje: String(lista.mensaje || '').slice(0, 200), tablas: tablas(lista) },
      galvarino: { estado: g.estado, mensaje: String(g.mensaje || '').slice(0, 300), tablas: tablas(g) },
      santaIsabel: { estado: s.estado, mensaje: String(s.mensaje || '').slice(0, 300), tablas: tablas(s) },
      riesco: { estado: q.estado, mensaje: String(q.mensaje || '').slice(0, 300) } };
  })()`);
  const antes = (await paginas()).map((t) => t.id);
  evaluar(principal, 'exportarPDF().then(() => true)', 600000).catch(() => {});
  let vista;
  for (let i = 0; i < 240 && !vista; i++) { vista = (await paginas()).find((t) => !antes.includes(t.id) && /vista_previa_mbt_pdf/.test(t.url)); if (!vista) await esperar(500); }
  if (!vista) throw new Error('no se abrio la vista previa del PDF');
  for (let i = 0; i < 120; i++) { try { r.pdf = await evaluar(vista, "document.readyState === 'complete' && document.body && document.body.innerText.length ? document.title : ''", 10000); } catch (_) { r.pdf = ''; } if (r.pdf) break; await esperar(500); }
  await evaluar(vista, 'window.close(), true').catch(() => true);
  for (let i = 0; i < 40 && (await paginas()).some((t) => t.id === vista.id); i++) await esperar(500);
  r.pdfCerrada = !(await paginas()).some((t) => t.id === vista.id);
  console.log(JSON.stringify(r));
  if (salida) fs.writeFileSync(salida, JSON.stringify({ fecha: new Date().toISOString(), ...r }, null, 2));
  r.suspensionOk = r.suspension.pestanaOculta && r.suspension.estado === 'FUENTE_NO_DISPONIBLE' && /suspendid/i.test(r.suspension.texto) && /suspendid/i.test(r.suspension.pantalla);
  r.rutasOk = r.rutas.tarjetasRuta === 0 ? r.rutas.instruccionesVisibles === 0 : (r.rutas.instruccionesVisibles > 0 && r.rutas.conBotones === 0);
  const d = r.duplicados;
  const filasG = (d.galvarino.tablas.find((t) => t.tipo === 'destino_duplicado_sin_ubicacion') || { filas: [] }).filas;
  r.duplicadosOk = d.listado.estado === 'RESULTADO_LECTURA' && d.galvarino.estado === 'RESULTADO_LECTURA'
    && d.santaIsabel.estado === 'RESULTADO_LECTURA' && d.riesco.estado === 'RESULTADO_LECTURA'
    && /2 ubicaciones/.test(d.galvarino.mensaje) && filasG.some((f) => /13,18 km \| 50 \| ubicación 2/.test(f));
  const ok = r.duplicadosOk && r.suspensionOk && r.rutasOk && r.viajes > 0 && r.soloConsulta === false && r.b1.ok && r.revision.ok && r.excel.bytes > 5000 && r.pdf && r.pdfCerrada && !r.accesoVisible;
  if (!ok) { console.error('VERIFICACION CON FALLAS'); process.exit(1); }
  console.log('TODO OK');
  process.exit(0);
})().catch((e) => { console.error(String((e && e.stack) || e)); process.exit(1); });
