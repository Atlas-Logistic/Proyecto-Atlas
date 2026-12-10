'use strict';
// node comprobar_reversion_identidad.js <repo Desktop> <mundo> <motor>...
// Con el MISMO código de Desktop (identidad_desktop.js de bc804ce) intenta abrir
// y cerrar una sesión Motor en MBT y en Norte (mundo sintético ya validado por
// validar_motor_desktop.js) contra cada carpeta de Motor dada. Sirve para elegir
// un destino de reversión compatible con `exigir_identidad: true`.
// Python: variable PYTHON_PRUEBA o el Python 3.12 de usuario.
const path = require('node:path');
const [desk, mundo, ...motores] = process.argv.slice(2).map((p) => path.resolve(p));
const idn = require(path.join(desk, 'src', 'identidad_desktop'));
const datos = path.join(mundo, 'datos');
const mbt = path.join(datos, 'Unidad', 'Atlas');
const python = process.env.PYTHON_PRUEBA || path.join(process.env.LOCALAPPDATA, 'Programs', 'Python', 'Python312', 'python.exe');
const base = {};
for (const [k, v] of Object.entries(process.env)) if (!/TOKEN|SECRET|PASSWORD|^ATLAS_/i.test(k)) base[k] = v;
Object.assign(base, { LOCALAPPDATA: path.join(datos, 'local'), ATLAS_PYTHON: python });
const CUENTAS = [['mbt', 'ana.prueba', 'Prueba-Ana-Nueva-2026'], ['transportes-norte', 'ana.prueba', 'Prueba-Ana-Norte-2026']];
(async () => {
  const salida = {};
  for (const m of motores) {
    const r = {};
    for (const [emp, usuario, contrasena] of CUENTAS) {
      const env = idn.entornoEmpresa(base, { raizMbt: mbt, empresa: emp, carpetaMotor: m });
      try {
        const s = await idn.iniciarSesionMotor({ carpetaMotor: m, env, usuario, contrasena });
        const q = await idn.quienSoy({ carpetaMotor: m, env, sesion: s.sesion });
        await idn.cerrarSesionMotor({ carpetaMotor: m, env, sesion: s.sesion });
        r[emp] = `OK ${q.empresa_id}/${q.rol}`;
      } catch (e) { r[emp] = `RECHAZO ${e.codigo || e.message}`; }
    }
    salida[path.basename(m)] = r;
  }
  console.log(JSON.stringify(salida, null, 1));
})();
