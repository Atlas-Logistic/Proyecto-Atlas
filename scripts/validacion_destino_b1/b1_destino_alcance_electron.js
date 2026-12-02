'use strict';
// Electron (asar instalado 04AB6DD7) + Motor candidato: corrección de destino por
// guías y por viaje desde Consultas/B1, accionada por DOM sobre una COPIA.
const { app, dialog, shell, BrowserWindow } = require('electron');
const fs = require('node:fs');
const path = require('node:path');

for (const s of ['disable-renderer-backgrounding', 'disable-backgrounding-occluded-windows', 'disable-background-timer-throttling']) {
  app.commandLine.appendSwitch(s);
}
const informe = process.env.ATLAS_H_INFORME;
const capturas = process.env.ATLAS_H_CAPTURAS;
dialog.showOpenDialog = async () => { throw new Error('no se esperaba el selector'); };
shell.openPath = async () => '';
require('../main.js');

const esperar = (ms) => new Promise((r) => setTimeout(r, ms));
const FUNCIONES = `
window.__h = {
  esperar: (ms) => new Promise((r) => setTimeout(r, ms)),
  async hasta(fn, ms, nombre) {
    const fin = Date.now() + ms;
    while (Date.now() < fin) { const v = fn(); if (v) return v; await this.esperar(150); }
    throw new Error('timeout ' + nombre + ': ' + (document.getElementById('b1-respuesta').innerText || '').slice(0, 600));
  },
  listo() {
    return document.getElementById('b1-respuesta').style.display === 'block'
      && !document.getElementById('consultas-boton').disabled
      && document.getElementById('consultas-cargando').style.display !== 'block'
      && (document.getElementById('b1-estado').textContent || '').length > 0;
  },
  async consultar(texto) {
    document.querySelector('#tab-consultas-atlas').click();
    document.getElementById('b1-respuesta').style.display = 'none';
    document.getElementById('b1-estado').textContent = '';
    document.getElementById('consultas-pregunta').value = texto;
    document.getElementById('consultas-form').requestSubmit();
    await this.hasta(() => this.listo(), 300000, texto);
    return this.pantalla();
  },
  async boton(id) {
    document.getElementById('b1-estado').textContent = '';
    document.getElementById(id).click();
    await this.hasta(() => this.listo(), 900000, id);
    return this.pantalla();
  },
  pantalla() {
    const r = document.getElementById('b1-respuesta');
    return {
      estado: document.getElementById('b1-estado').textContent,
      mensaje: document.getElementById('b1-mensaje').textContent,
      acciones: document.getElementById('b1-acciones').style.display,
      tablas: [...r.querySelectorAll('table')].map((t) => [...t.querySelectorAll('tr')].map((tr) => [...tr.cells].map((c) => c.textContent.trim()))),
      texto: r.innerText.slice(0, 6000),
    };
  },
};`;

async function capturar(v, nombre) {
  if (!capturas) return;
  await v.webContents.executeJavaScript(`document.getElementById('b1-respuesta').scrollIntoView();0`);
  await esperar(250);
  const alto = await v.webContents.executeJavaScript(`Math.ceil(document.getElementById('b1-respuesta').getBoundingClientRect().height + 40)`);
  v.setContentSize(1366, Math.max(768, Math.min(alto + 80, 4000)));
  await esperar(400);
  const rect = await v.webContents.executeJavaScript(`(() => { const r = document.getElementById('b1-respuesta').getBoundingClientRect(); return { x: Math.max(0, Math.floor(r.x) - 8), y: Math.max(0, Math.floor(r.y) - 8), width: Math.ceil(r.width) + 16, height: Math.ceil(r.height) + 16 }; })()`);
  fs.writeFileSync(path.join(capturas, `${nombre}.png`), (await v.webContents.capturePage(rect)).toPNG());
  v.setContentSize(1366, 768);
}

app.whenReady().then(async () => {
  const r = {};
  try {
    let v;
    for (let i = 0; i < 200 && !(v = BrowserWindow.getAllWindows()[0]); i++) await esperar(100);
    if (v.webContents.isLoading()) await new Promise((x) => v.webContents.once('did-finish-load', x));
    v.setContentSize(1366, 768);
    await esperar(2500);
    const js = (c) => v.webContents.executeJavaScript(c);
    await js(`window.alert = (m) => console.error('[alert] ' + m); window.confirm = () => false;0`);
    await js(`${FUNCIONES};0`);
    const paso = (m) => console.error('[h] ' + m);
    const F1 = 'el destino de la guia 488742, 488744, 488745 es ALBERTO PEPPER 1610, RENCA';
    const F2 = 'el destino del viaje 0000373648 es ALBERTO PEPPER 1610, RENCA';
    paso('frase guías');
    r.guiasPreview = await js(`__h.consultar(${JSON.stringify(F1)})`);
    await capturar(v, '1-guias-preview');
    paso('confirmar');
    r.guiasConfirmado = await js(`__h.boton('b1-confirmar')`);
    await capturar(v, '2-guias-confirmado');
    paso('frase viaje');
    r.viajePreview = await js(`__h.consultar(${JSON.stringify(F2)})`);
    await capturar(v, '3-viaje-preview');
    paso('cancelar');
    r.viajeCancelado = await js(`__h.boton('b1-cancelar')`).catch((e) => ({ error: String(e) }));
    paso('ficha viaje');
    r.ficha = await js(`__h.consultar('Datos del viaje 0000373648')`);
    await capturar(v, '4-ficha-viaje');
  } catch (e) {
    r.error = String((e && e.stack) || e);
  }
  fs.writeFileSync(informe, JSON.stringify(r, null, 1));
  app.exit(0);
});
