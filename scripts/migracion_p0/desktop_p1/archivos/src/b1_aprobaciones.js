// Aprobaciones de incidencias desde B1 (P1.4). El Motor arma el listado
// (`estado: "APROBACIONES"`) sobre las incidencias EXISTENTES de cada viaje y
// con las reglas de la empresa; aquí sólo se presenta:
//
// - pestañas Pendientes / Aprobados / Rechazados con su conteo;
// - filtros por fecha, chofer y tipo de incidencia (se piden al Motor con el
//   marcador interno `@aprobaciones:` + JSON en base64);
// - por incidencia: observaciones originales, estado vigente con responsable
//   y fecha, historial, y botones «Aprobado» / «Rechazado» con observación de
//   resolución opcional (doble vuelta: «compensada mediante la estadía»);
// - el botón envía `@aprobacion-decision:` por el MISMO canal B1: el Motor
//   devuelve una vista previa y sólo «Sí, registrar» la aplica;
// - «Exportar PDF» del listado visible.
//
// Este módulo no escribe nada. Aprobado no significa pagado ni facturado.
(function (global) {
  'use strict';

  const esc = (s) => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');

  const MARCADOR_LISTADO = '@aprobaciones:';
  const MARCADOR_DECISION = '@aprobacion-decision:';
  const ESTADOS = [['PENDIENTE', 'Pendientes'], ['APROBADO', 'Aprobados'], ['RECHAZADO', 'Rechazados']];
  const ORIGENES = {
    B1: 'Decisión del mandante registrada en B1',
    REGISTRO_PREVIO: 'Estado registrado antes de B1',
    REGLA: 'Aprobada por regla de la empresa',
    SIN_DECISION: 'Sin decisión registrada',
  };

  function base64Utf8(texto) {
    if (typeof Buffer !== 'undefined') return Buffer.from(texto, 'utf8').toString('base64');
    return global.btoa(unescape(encodeURIComponent(texto)));
  }

  function fechaLegible(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''));
    return m ? `${m[3]}-${m[2]}-${m[1]}` : '';
  }

  function momentoLegible(iso) {
    const fecha = new Date(String(iso || ''));
    if (Number.isNaN(fecha.getTime())) return '';
    const dos = (n) => String(n).padStart(2, '0');
    return `${dos(fecha.getDate())}-${dos(fecha.getMonth() + 1)}-${fecha.getFullYear()} ${dos(fecha.getHours())}:${dos(fecha.getMinutes())}`;
  }

  function esAprobaciones(respuesta) {
    return !!respuesta && respuesta.ok !== false && respuesta.estado === 'APROBACIONES'
      && !!respuesta.aprobaciones && Array.isArray(respuesta.aprobaciones.items);
  }

  function crearEstado(respuesta) {
    if (!esAprobaciones(respuesta)) return null;
    const a = respuesta.aprobaciones;
    return {
      filtros: { estado: 'PENDIENTE', categoria: null, desde: null, hasta: null, chofer: null, ...(a.filtros || {}) },
      items: a.items, conteos: a.conteos || {}, categorias: a.categorias || [], choferes: a.choferes || [],
      mensaje: respuesta.mensaje || '', aviso: null, revision: null, borradores: {},
    };
  }

  function turnoListado(filtros) {
    const limpios = {};
    for (const clave of ['estado', 'categoria', 'desde', 'hasta', 'chofer']) {
      const valor = String((filtros || {})[clave] || '').trim();
      if (valor) limpios[clave] = valor;
    }
    return MARCADOR_LISTADO + base64Utf8(JSON.stringify(limpios));
  }

  function turnoDecision(item, decision, observacion, compensar) {
    return MARCADOR_DECISION + base64Utf8(JSON.stringify({
      numero_transporte: item.numero_transporte, categoria: item.categoria, decision,
      observacion: String(observacion || '').replace(/\s+/g, ' ').trim().slice(0, 300),
      compensar_con_estadia: !!compensar,
    }));
  }

  function textoEstado(item) {
    const partes = [item.etiqueta_estado || item.estado];
    const r = item.resolucion || {};
    if (r.compensacion) partes.push(`compensada mediante la estadía del transporte ${r.compensacion.numero_transporte} (sin cobro aparte)`);
    if (r.compensa) partes.push(`compensa la doble vuelta del transporte ${r.compensa.numero_transporte}`);
    return partes.join(' · ');
  }

  function detalleEstado(item) {
    const r = item.resolucion;
    const lineas = [ORIGENES[item.origen_estado] || ''];
    if (r) {
      lineas.push(`${r.resuelto_por || ''}${r.resuelto_en ? ` · ${momentoLegible(r.resuelto_en)}` : ''}`);
      if (r.observacion) lineas.push(`Observación: ${r.observacion}`);
    } else if (item.registrado_por) {
      lineas.push(`Registrado por ${item.registrado_por}`);
    }
    if (item.antecedente) lineas.push(item.antecedente);
    return lineas.filter(Boolean);
  }

  function filaHistorial(item) {
    const historial = item.historial || [];
    if (!historial.length) return '';
    const filas = historial.map((h) => `<li>${esc(h.estado)} · ${esc(h.resuelto_por || '')} · ${esc(momentoLegible(h.resuelto_en))}`
      + `${h.observacion ? ` · ${esc(h.observacion)}` : ''}</li>`).join('');
    return `<details class="b1-aprob-historial"><summary>Historial (${historial.length})</summary><ul>${filas}</ul></details>`;
  }

  function htmlAcciones(item, borrador) {
    if (!item.decidible) return '<span class="b1-aprob-regla">No requiere decisión</span>';
    const b = borrador || {};
    const compensar = item.compensable_con
      ? `<label class="b1-aprob-compensar"><input type="checkbox" data-aprob-compensar="${esc(item.id)}"${b.compensar ? ' checked' : ''}> Compensada mediante la estadía del viaje</label>`
      : '';
    const cambiar = item.estado === 'PENDIENTE' ? '' : '<div class="b1-aprob-cambiar">Cambiar decisión:</div>';
    return `${cambiar}<input type="text" maxlength="300" class="b1-aprob-observacion" data-aprob-observacion="${esc(item.id)}"
      placeholder="Observación de resolución (opcional)" value="${esc(b.observacion || '')}">${compensar}
      <div class="b1-aprob-botones">
        <button type="button" class="btn" data-aprob-decidir="APROBADO" data-aprob-id="${esc(item.id)}"${item.estado === 'APROBADO' && !b.observacion ? ' disabled' : ''}>Aprobado</button>
        <button type="button" class="btn btn-ghost" data-aprob-decidir="RECHAZADO" data-aprob-id="${esc(item.id)}"${item.estado === 'RECHAZADO' && !b.observacion ? ' disabled' : ''}>Rechazado</button>
      </div>`;
  }

  function visibles(estado) {
    return (estado && estado.items) || [];
  }

  function htmlTabla(estado, { conAcciones = true } = {}) {
    const items = visibles(estado);
    const columnas = ['Fecha', 'Viaje (transporte)', 'Guías', 'Chofer', 'Incidencia', 'Observaciones originales', 'Estado'];
    if (conAcciones) columnas.push('Decisión del mandante');
    if (!items.length) {
      return `<table class="b1-aprob-tabla"><thead><tr>${columnas.map((c) => `<th>${esc(c)}</th>`).join('')}</tr></thead>`
        + `<tbody><tr><td colspan="${columnas.length}">No hay incidencias con estos filtros.</td></tr></tbody></table>`;
    }
    const filas = items.map((item) => {
      const observaciones = (item.observaciones || []).map((o) => `<div>${esc(o)}</div>`).join('') || '—';
      const viaje = item.viaje && item.viaje !== item.numero_transporte
        ? `${esc(item.numero_transporte)}<div class="b1-aprob-sub">viaje ${esc(item.viaje)}</div>` : esc(item.numero_transporte);
      const estadoHtml = `<strong>${esc(textoEstado(item))}</strong>`
        + detalleEstado(item).map((l) => `<div class="b1-aprob-sub">${esc(l)}</div>`).join('')
        + (conAcciones ? filaHistorial(item) : '');
      const acciones = conAcciones ? `<td>${htmlAcciones(item, estado.borradores[item.id])}</td>` : '';
      return `<tr data-aprob-fila="${esc(item.id)}"><td>${esc(fechaLegible(item.fecha))}</td><td>${viaje}</td>`
        + `<td>${esc((item.guias || []).join(', '))}</td><td>${esc(item.chofer)}</td><td>${esc(item.etiqueta)}</td>`
        + `<td>${observaciones}</td><td>${estadoHtml}</td>${acciones}</tr>`;
    }).join('');
    return `<table class="b1-aprob-tabla"><thead><tr>${columnas.map((c) => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${filas}</tbody></table>`;
  }

  function htmlFiltros(estado) {
    const f = estado.filtros;
    const opcionesTipo = ['<option value="">Todos los tipos</option>', ...estado.categorias.map((c) =>
      `<option value="${esc(c.id)}"${f.categoria === c.id ? ' selected' : ''}>${esc(c.etiqueta)}</option>`)].join('');
    const opcionesChofer = ['<option value="">Todos los choferes</option>', ...estado.choferes.map((c) =>
      `<option value="${esc(c)}"${f.chofer === c ? ' selected' : ''}>${esc(c)}</option>`)].join('');
    return `<form class="b1-aprob-filtros" data-aprob-filtros>
      <label>Desde <input type="date" name="desde" value="${esc(f.desde || '')}"></label>
      <label>Hasta <input type="date" name="hasta" value="${esc(f.hasta || '')}"></label>
      <label>Chofer <select name="chofer">${opcionesChofer}</select></label>
      <label>Tipo <select name="categoria">${opcionesTipo}</select></label>
      <button type="submit" class="btn btn-ghost">Filtrar</button>
      <button type="button" class="btn" data-aprob-pdf>Exportar PDF</button>
    </form>`;
  }

  function htmlRevision(revision) {
    if (!revision) return '';
    const tablas = (revision.tablas || []).map((t) => `<table class="b1-aprob-tabla"><thead><tr>${(t.columnas || []).map((c) => `<th>${esc(c)}</th>`).join('')}</tr></thead>`
      + `<tbody>${(t.filas || []).map((f) => `<tr>${f.map((c) => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>`).join('');
    return `<div class="b1-aprob-revision" data-aprob-revision>
      <p>${esc(revision.mensaje || '')}</p>${tablas}
      <div class="b1-aprob-botones">
        <button type="button" class="btn btn-primario" data-aprob-confirmar="sí">Sí, registrar</button>
        <button type="button" class="btn btn-ghost" data-aprob-confirmar="no">No</button>
      </div></div>`;
  }

  function html(estado) {
    if (!estado) return '';
    const pestanas = ESTADOS.map(([clave, etiqueta]) => `<button type="button" class="b1-aprob-pestana${estado.filtros.estado === clave ? ' activa' : ''}"
      data-aprob-pestana="${clave}">${esc(etiqueta)} (${Number(estado.conteos[clave] || 0)})</button>`).join('');
    const aviso = estado.aviso
      ? `<div class="b1-aprob-aviso b1-aprob-aviso-${esc(estado.aviso.tipo)}">${esc(estado.aviso.texto)}</div>` : '';
    return `<div class="b1-aprobaciones" data-aprobaciones>
      <div class="b1-aprob-pestanas">${pestanas}</div>
      ${htmlFiltros(estado)}${aviso}${htmlRevision(estado.revision)}
      <div class="b1-aprob-nota">Las devoluciones y las cargas en Versalles o Portezuelo quedan aprobadas por regla y no figuran entre los pendientes. Aprobado no significa pagado ni facturado.</div>
      ${htmlTabla(estado)}</div>`;
  }

  function filtrosDelFormulario(estado, formulario) {
    const valor = (nombre) => {
      const el = formulario && formulario.querySelector(`[name="${nombre}"]`);
      return el ? String(el.value || '').trim() || null : null;
    };
    return { ...estado.filtros, desde: valor('desde'), hasta: valor('hasta'), chofer: valor('chofer'), categoria: valor('categoria') };
  }

  function item(estado, id) {
    return visibles(estado).find((i) => i.id === id) || null;
  }

  function fijarBorrador(estado, id, cambios) {
    return { ...estado, borradores: { ...estado.borradores, [id]: { ...(estado.borradores[id] || {}), ...cambios } } };
  }

  function conRevision(estado, respuesta) {
    return { ...estado, revision: { mensaje: respuesta.mensaje || '', tablas: respuesta.tablas || [] }, aviso: null };
  }

  function conAviso(estado, texto, tipo) {
    return { ...estado, revision: null, aviso: { texto: String(texto || ''), tipo: tipo || 'ok' } };
  }

  // Relee conservando lo que la persona escribió en otras filas.
  function recargar(anterior, respuesta) {
    const nuevo = crearEstado(respuesta);
    if (!nuevo) return null;
    const ids = new Set(nuevo.items.map((i) => i.id));
    const borradores = Object.fromEntries(Object.entries((anterior && anterior.borradores) || {}).filter(([id]) => ids.has(id)));
    return { ...nuevo, borradores, aviso: anterior ? anterior.aviso : null };
  }

  function sinBorrador(estado, id) {
    const borradores = { ...estado.borradores };
    delete borradores[id];
    return { ...estado, borradores };
  }

  function tituloListado(estado) {
    const f = estado.filtros;
    const etiqueta = (ESTADOS.find(([c]) => c === f.estado) || [null, 'Todas'])[1];
    const tipo = (estado.categorias.find((c) => c.id === f.categoria) || {}).etiqueta;
    const partes = [`Aprobaciones · ${etiqueta}`];
    if (tipo) partes.push(tipo);
    if (f.chofer) partes.push(`Chofer ${f.chofer}`);
    if (f.desde || f.hasta) partes.push(`Del ${fechaLegible(f.desde) || '…'} al ${fechaLegible(f.hasta) || '…'}`);
    return partes.join(' · ');
  }

  // Documento del PDF: exactamente el listado visible (sin botones).
  function htmlPdf(estado, { empresa = '', fecha = '' } = {}) {
    return `<!doctype html><html lang="es"><head><meta charset="utf-8"><style>
      @page { size: A4 landscape; margin: 12mm; }
      body { font-family: Arial, sans-serif; font-size: 10.5px; color: #222; }
      h1 { font-size: 18px; margin: 0 0 5px; } h2 { font-size: 13px; margin: 2px 0 7px; } .fecha { margin-bottom: 10px; }
      .nota { margin-bottom: 10px; color: #555; }
      table { width: 100%; border-collapse: collapse; } thead { display: table-header-group; } tr { break-inside: avoid; }
      th, td { text-align: left; vertical-align: top; border-bottom: 1px solid #ccc; padding: 4px; overflow-wrap: break-word; }
      th { background: #eee; } .b1-aprob-sub { color: #555; font-size: 9.5px; }
      td:first-child, td:nth-child(2) { white-space: nowrap; }
    </style></head><body><h1>${esc(empresa)}</h1><h2>${esc(tituloListado(estado))}</h2><div class="fecha">${esc(fecha)}</div>
    <div class="nota">Aprobado no significa pagado ni facturado. ${visibles(estado).length} incidencia(s).</div>
    ${htmlTabla(estado, { conAcciones: false })}</body></html>`;
  }

  const api = {
    esAprobaciones, crearEstado, html, htmlTabla, htmlPdf, turnoListado, turnoDecision, filtrosDelFormulario, item,
    fijarBorrador, sinBorrador, conRevision, conAviso, recargar, tituloListado, textoEstado,
    MARCADOR_LISTADO, MARCADOR_DECISION,
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  global.AtlasB1Aprobaciones = api;
})(typeof window !== 'undefined' ? window : globalThis);
