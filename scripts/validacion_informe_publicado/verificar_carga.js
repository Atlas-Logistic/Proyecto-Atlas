'use strict';
// Desktop INSTALADO (datos reales) por CDP local, sólo lectura: ¿cargó solo el
// informe vigente al abrir? Uso: node verificar_carga.js <puerto> <salida.json>
const fs = require('node:fs');
const [puerto, salida] = process.argv.slice(2);
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

async function conectar() {
  let pagina;
  for (let i = 0; i < 240 && !pagina; i++) {
    try { pagina = (await (await fetch(`http://127.0.0.1:${puerto}/json`)).json()).find((o) => o.type === 'page' && /atlas_viajes\.html/.test(o.url)); } catch (_) { /* aún abriendo */ }
    if (!pagina) await esperar(500);
  }
  if (!pagina) throw new Error('sin página atlas_viajes.html');
  const ws = new WebSocket(pagina.webSocketDebuggerUrl);
  await new Promise((r, x) => { ws.onopen = r; ws.onerror = x; });
  let id = 0; const pend = new Map();
  ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pend.has(d.id)) { pend.get(d.id)(d); pend.delete(d.id); } };
  const js = async (e) => {
    const n = ++id;
    ws.send(JSON.stringify({ id: n, method: 'Runtime.evaluate', params: { expression: e, awaitPromise: true, returnByValue: true } }));
    const d = await new Promise((r) => pend.set(n, r));
    if (d.result && d.result.exceptionDetails) throw new Error(JSON.stringify(d.result.exceptionDetails).slice(0, 600));
    return d.result && d.result.result ? d.result.result.value : undefined;
  };
  return { js, cerrar: () => ws.close() };
}

const ESTADO = `(() => {
  const visible = (el) => !!el && el.offsetParent !== null;
  const zona = [...document.querySelectorAll('h2')].find((h) => /Carga tu archivo de viajes/.test(h.textContent));
  return {
    viajes: typeof VIAJES !== 'undefined' ? VIAJES.length : null,
    ruta: typeof RUTA_VIAJES_ACTUAL !== 'undefined' ? RUTA_VIAJES_ACTUAL : null,
    cargaManualVisible: visible(zona),
    textoAviso: (document.body.innerText.match(/Operación activa disponible[^\\n]*/) || [''])[0],
  };
})()`;

(async () => {
  const p = await conectar();
  const inicio = Date.now();
  let e;
  for (;;) {
    e = await p.js(ESTADO).catch(() => null);
    if (e && e.viajes > 0) break;
    if (Date.now() - inicio > 180000) break;
    await esperar(500);
  }
  e.segundos = Math.round((Date.now() - inicio) / 100) / 10;
  p.cerrar();
  fs.writeFileSync(salida, JSON.stringify(e, null, 2));
  console.log(JSON.stringify(e));
  process.exit(e.viajes > 0 && !e.cargaManualVisible ? 0 : 1);
})().catch((err) => { console.error(err); process.exit(2); });
