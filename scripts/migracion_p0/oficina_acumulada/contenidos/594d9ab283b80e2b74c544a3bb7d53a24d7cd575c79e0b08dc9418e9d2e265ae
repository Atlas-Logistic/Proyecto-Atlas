'use strict';
(async () => {
  const $ = (id) => document.getElementById(id);
  const mensaje = (texto, ok = false) => { $('mensaje').textContent = texto || ''; $('mensaje').className = ok ? 'ok' : ''; };
  const { empresas, error } = await window.atlasAcceso.estado();
  for (const { id, nombre } of empresas) $('empresa').add(new Option(nombre, id));
  if (error) mensaje(error);
  if (!empresas.length) { $('ingresar').disabled = true; return; }
  $('usuario').focus();
  $('formulario').addEventListener('submit', async (evento) => {
    evento.preventDefault();
    $('ingresar').disabled = true;
    mensaje('Verificando…', true);
    const r = await window.atlasAcceso.ingresar($('empresa').value, $('usuario').value, $('contrasena').value);
    $('contrasena').value = '';
    if (r.ok) { mensaje(`Abriendo ${r.empresa}…`, true); return; }
    mensaje(r.error);
    $('ingresar').disabled = false;
    $('contrasena').focus();
  });
})();
