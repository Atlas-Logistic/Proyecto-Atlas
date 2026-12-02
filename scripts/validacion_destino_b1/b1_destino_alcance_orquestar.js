'use strict';
// node test/b1_destino_alcance_orquestar.js <motor> <python> <raíz copia> <carpeta trabajo> [capturas]
// Asar instalado + Motor candidato sobre una COPIA aislada (sin red, sin token Cloud).
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

const [motor, python, origen, trabajo, capturas] = process.argv.slice(2);
const electron = require('C:/Atlas/Atlas-Viajes-Desktop/node_modules/electron');
assert.ok(/pruebas/i.test(origen) && /pruebas/i.test(trabajo), 'origen y trabajo deben estar bajo C:\\Atlas\\pruebas');
const raiz = path.join(trabajo, `E${Date.now()}`, 'Atlas');

function huellas(carpeta) {
  const salida = {};
  const recorrer = (d) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const ruta = path.join(d, e.name);
      if (e.isDirectory()) recorrer(ruta);
      else salida[path.relative(carpeta, ruta)] = crypto.createHash('sha256').update(fs.readFileSync(ruta)).digest('hex');
    }
  };
  if (fs.existsSync(carpeta)) recorrer(carpeta);
  return salida;
}

(async () => {
  fs.cpSync(origen, raiz, { recursive: true });
  fs.writeFileSync(path.join(raiz, 'SOLO_DATOS_SINTETICOS'), 'Copia aislada bajo C:\\Atlas\\pruebas (P0 destino B1).');
  const origenAntes = huellas(origen);
  const originalesAntes = huellas(path.join(raiz, 'operacion', 'mobile'));
  const informe = path.join(raiz, 'temp', 'informe.json');
  const capturasRaiz = path.join(raiz, 'temp', 'capturas');
  const local = path.join(raiz, 'local');
  fs.mkdirSync(local, { recursive: true });
  fs.mkdirSync(capturasRaiz, { recursive: true });
  const config = path.join(raiz, 'temp', 'config.json');
  fs.writeFileSync(config, JSON.stringify({ carpetaProyectoPython: motor }));
  const operacion = path.join(local, 'desktop_operacion.json');
  fs.writeFileSync(operacion, JSON.stringify({ habilitada: true, autorizada: true, raiz, proyecto: motor, ocr_provider: 'easyocr' }));
  const sinRed = 'http://127.0.0.1:9';
  const env = { ...process.env, LOCALAPPDATA: local, ATLAS_DATA_DIR: raiz, ATLAS_PRUEBA_ROOT: raiz,
    ATLAS_USER_DATA_PATH: path.join(raiz, 'temp', 'ud'), ATLAS_CONFIG_PATH: config, ATLAS_PYTHON: python,
    ATLAS_OPERACION_CONFIG: operacion, ATLAS_H_INFORME: informe, ATLAS_H_CAPTURAS: capturas ? capturasRaiz : '',
    HTTP_PROXY: sinRed, HTTPS_PROXY: sinRed, http_proxy: sinRed, https_proxy: sinRed, NO_PROXY: '', no_proxy: '' };
  for (const k of ['ELECTRON_RUN_AS_NODE', 'ANTHROPIC_API_KEY', 'OPENROUTESERVICE_API_KEY', 'ATLAS_CLOUD_MOTOR_TOKEN', 'ATLAS_CLOUD_MOTOR_URL']) delete env[k];
  const p = spawn(electron, [path.join(__dirname, 'b1_destino_alcance_electron.js')], { env, stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true });
  let registro = '';
  p.stdout.on('data', (d) => { registro += d; });
  p.stderr.on('data', (d) => { registro += d; if (process.env.ATLAS_H_VERBOSO) process.stderr.write(d); });
  let salio = false;
  p.on('exit', () => { salio = true; });
  const limite = Date.now() + 2400000;
  while (Date.now() < limite && !salio && !fs.existsSync(informe)) await new Promise((r) => setTimeout(r, 300));
  await new Promise((r) => {
    if (salio) { r(); return; }
    const t = setTimeout(() => { p.kill(); r(); }, 8000);
    p.on('exit', () => { clearTimeout(t); r(); });
  });
  fs.writeFileSync(path.join(trabajo, 'registro_electron.txt'), registro);
  assert.ok(fs.existsSync(informe), `sin informe\n${registro.slice(-2500)}`);
  const r = JSON.parse(fs.readFileSync(informe, 'utf8'));
  if (capturas) fs.cpSync(capturasRaiz, capturas, { recursive: true });
  const checks = [];
  const check = (n, ok) => { checks.push([n, !!ok]); console.log((ok ? 'OK    ' : 'FALLA ') + n); };
  const filas = (x) => ((x && x.tablas && x.tablas[0]) || []).slice(1).map((f) => f[0]);
  const msg = (x) => (x && x.mensaje) || '';
  check('sin error del arnés', !r.error);
  check('frase guías: preview confirmable', r.guiasPreview && r.guiasPreview.acciones === 'flex');
  check('frase guías: tabla exacta 488742/488744/488745',
    JSON.stringify(filas(r.guiasPreview)) === JSON.stringify(['488742', '488744', '488745']));
  check('frase guías: 488743 no cambia', /No cambian[^.]*488743/.test(msg(r.guiasPreview)));
  check('confirmación: 3 de 3 aplicados', /3 de 3 cambios aplicados/.test((r.guiasConfirmado && r.guiasConfirmado.texto) || ''));
  check('frase viaje: no es búsqueda de chofer', !/chofer/i.test(msg(r.viajePreview)));
  check('frase viaje: sólo propone 488743', JSON.stringify(filas(r.viajePreview)) === JSON.stringify(['488743']));
  check('frase viaje: ya tienen ese destino', /Ya tienen ese destino: 488742, 488744, 488745/.test(msg(r.viajePreview)));
  check('«No» no aplica', r.viajeCancelado && !r.viajeCancelado.error && !/aplicad/i.test(r.viajeCancelado.texto || ''));
  check('ficha del viaje muestra ALBERTO PEPPER 1610', /ALBERTO PEPPER 1610/.test((r.ficha && r.ficha.texto) || ''));
  const audit = JSON.parse(fs.readFileSync(path.join(raiz, 'operacion', 'actual', 'acciones_operacionales.json'), 'utf8')).auditoria || [];
  const nuevas = audit.filter((a) => a.accion === 'DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL' && a.confirmado_por === 'JAVIER_DESKTOP'
    && /^el destino de la guia 488742, 488744, 488745 es/.test(a.referencia || ''));
  check('auditoría: 3 correcciones de destino JAVIER_DESKTOP (488742/488744/488745)', nuevas.length === 3
    && JSON.stringify(nuevas.map((a) => a.entidad.numero_guia).sort()) === JSON.stringify(['488742', '488744', '488745']));
  check('originales Mobile intactos', JSON.stringify(huellas(path.join(raiz, 'operacion', 'mobile'))) === JSON.stringify(originalesAntes));
  check('origen de la copia intacto', JSON.stringify(huellas(origen)) === JSON.stringify(origenAntes));
  fs.writeFileSync(path.join(trabajo, 'resultado_destino_electron.json'), JSON.stringify({ checks, r }, null, 1));
  const ok = checks.filter((c) => c[1]).length;
  console.log(`${ok}/${checks.length}`);
  process.exitCode = ok === checks.length ? 0 : 1;
})().catch((e) => { console.error(e); process.exitCode = 2; });
