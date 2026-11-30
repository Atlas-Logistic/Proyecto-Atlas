'use strict';

// Bloque EVENTOS OPERACIONALES CANÓNICOS V1 (Desktop) -- lectura de la
// fuente canónica que ahora escribe el Motor:
//
//   <raizAtlas>/operacion/actual/eventos_operacionales.json
//
// Desktop NUNCA escribe ese archivo (eso lo hace el Motor vía
// `eventos_operacionales_cli.py`). Aquí sólo se LEE, para que la vista de
// "Observaciones" muestre el estado canónico también después de reiniciar
// la app -- `observaciones.json` (electron-store) queda como respaldo/
// cache/compatibilidad transitoria.

const fs = require('node:fs');
const path = require('node:path');

// tipo_evento canónico  <->  clave de tag que usa el renderer (checkboxes
// de src/atlas_viajes.html: ETIQUETAS_OBSERVACION).
const TAG_POR_TIPO_EVENTO = {
  TIENE_ESTADIA: 'estadia',
  DEVOLUCION_PARCIAL: 'devolucion_parcial',
  DEVOLUCION_TOTAL: 'devolucion_total',
  DOBLE_VUELTA: 'doble_vuelta',
};

// Observación libre del viaje que registra el Motor (acción B1
// VIAJE_AGREGAR_OBSERVACION): no es un checkbox, se anexa a la nota.
const TIPO_EVENTO_OBSERVACION = 'OBSERVACION_OPERACIONAL';

const TIPO_EVENTO_POR_TAG = Object.fromEntries(
  Object.entries(TAG_POR_TIPO_EVENTO).map(([tipo, tag]) => [tag, tipo]),
);

function rutaEventosOperacionales(raizAtlas) {
  return path.join(raizAtlas, 'operacion', 'actual', 'eventos_operacionales.json');
}

// Lee el documento canónico. Ausente o corrupto => documento vacío
// (mismo criterio tolerante que el Motor para "todavía no hay eventos").
// Nunca lanza.
function leerEventosOperacionalesCanonicos(raizAtlas) {
  if (!raizAtlas) return { ok: false, codigo: 'RAIZ_NO_CONFIGURADA', documento: { eventos: [] } };
  const ruta = rutaEventosOperacionales(raizAtlas);
  if (!fs.existsSync(ruta)) {
    return { ok: true, codigo: 'SIN_EVENTOS', ruta, documento: { schema_version: 1, revision: 0, eventos: [] } };
  }
  let datos;
  try {
    datos = JSON.parse(fs.readFileSync(ruta, 'utf8'));
  } catch {
    return { ok: false, codigo: 'ARCHIVO_INVALIDO', ruta, documento: { eventos: [] } };
  }
  if (!datos || typeof datos !== 'object' || !Array.isArray(datos.eventos)) {
    return { ok: false, codigo: 'ARCHIVO_INVALIDO', ruta, documento: { eventos: [] } };
  }
  return { ok: true, codigo: 'OK', ruta, documento: datos };
}

function esObservacionMobile(evento) {
  const procedencias = Array.isArray(evento && evento.procedencias) ? evento.procedencias : [];
  const primera = procedencias[0] && typeof procedencias[0] === 'object' ? procedencias[0] : {};
  return String(primera.origen || '').toUpperCase().startsWith('MOBILE');
}

function estadoEstadiaVigente(evento) {
  if (!evento || evento.tipo_evento !== 'TIENE_ESTADIA' || evento.estado !== 'ACTIVO') return null;
  if (evento.estado_incidencia === 'ESPERA_ESTADIA' || evento.estado_incidencia === 'ESTADIA_APROBADA'
    || evento.estado_incidencia === 'ESTADIA_RECHAZADA') {
    return evento.estado_incidencia;
  }
  // Decisión del mandante registrada (P1.4): prevalece sobre el texto de la nota.
  if (evento.estado_gestion === 'RECHAZADA') return 'ESTADIA_RECHAZADA';
  // Compatibilidad read-only de eventos antiguos: sólo texto operacional
  // inequívoco. Un TIENE_ESTADIA genérico no se promociona automáticamente.
  const nota = String(evento.nota || '').toUpperCase();
  if (/ESPERA/.test(nota) && /AUTORIZ/.test(nota) && /ESTAD/.test(nota)) return 'ESPERA_ESTADIA';
  if (/ESTE VIAJE TIENE ESTADIA/.test(nota) && /GUIA FIRMADA AL CORREO/.test(nota)) return 'ESTADIA_APROBADA';
  if (evento.estado_gestion === 'APROBADA') return 'ESTADIA_APROBADA';
  return null;
}

// Proyecta el documento canónico a la MISMA forma que ya consume el
// renderer para `observaciones.json`:  { [numero_transporte]: { tags:[], nota:'' } }.
// Sólo eventos ACTIVOS. Si un transporte tiene varios eventos activos con
// nota distinta, gana la de `actualizado_en` más reciente (y a igualdad,
// la primera no vacía) -- la nota libre de la UI es por transporte.
function proyectarComoObservaciones(documento, { contextoEmpresarial = null } = {}) {
  const salida = {};
  const eventos = (documento && Array.isArray(documento.eventos)) ? documento.eventos : [];
  for (const evento of eventos) {
    if (!evento || evento.estado !== 'ACTIVO') continue;
    if (contextoEmpresarial != null && String(evento.contexto_empresarial) !== String(contextoEmpresarial)) continue;
    const nt = String(evento.numero_transporte || '').trim();
    if (!nt) continue;
    if (evento.tipo_evento === TIPO_EVENTO_OBSERVACION) {
      const lineas = String(evento.nota || '').split('\n').map((l) => l.trim()).filter(Boolean);
      if (!lineas.length) continue;
      if (!salida[nt]) salida[nt] = { tags: [], nota: '', _notaActualizadaEn: '' };
      salida[nt].anexos = [...(salida[nt].anexos || []), ...lineas];
      // Observación del chofer: texto original enviado desde Mobile (misma
      // regla de procedencia que B1). Se presenta aparte de la nota
      // operacional y siempre visible, aunque Javier ya la haya revisado.
      if (esObservacionMobile(evento)) {
        salida[nt].observacionesChofer = [...(salida[nt].observacionesChofer || []), ...lineas];
      }
      continue;
    }
    const tag = TAG_POR_TIPO_EVENTO[evento.tipo_evento];
    if (!tag) continue;
    if (!salida[nt]) salida[nt] = { tags: [], nota: '', _notaActualizadaEn: '' };
    if (!salida[nt].tags.includes(tag)) salida[nt].tags.push(tag);
    const estadoEstadia = estadoEstadiaVigente(evento);
    if (estadoEstadia) salida[nt].estadiaEstado = estadoEstadia;
    const nota = String(evento.nota || '');
    const cuando = String(evento.actualizado_en || evento.creado_en || '');
    const mejor = (nota && !salida[nt].nota) || (nota && cuando > salida[nt]._notaActualizadaEn);
    if (mejor) {
      salida[nt].nota = nota;
      salida[nt]._notaActualizadaEn = cuando;
    }
  }
  for (const nt of Object.keys(salida)) delete salida[nt]._notaActualizadaEn;
  return salida;
}

module.exports = {
  TAG_POR_TIPO_EVENTO,
  TIPO_EVENTO_POR_TAG,
  TIPO_EVENTO_OBSERVACION,
  rutaEventosOperacionales,
  leerEventosOperacionalesCanonicos,
  estadoEstadiaVigente,
  esObservacionMobile,
  proyectarComoObservaciones,
};
