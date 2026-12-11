'use strict';
// Ingreso de guías por empresa: adaptador del contrato del Motor
// (`atlas_core/desktop_operacion.py` + `ingreso_multiempresa.py`, f4b7775).
//
// Contrato del Motor:
//   capacidades: {accion:'capacidades', raiz, empresa_id}
//     → {ok, empresa_id, perfil_documental: <id>|null, perfiles_documentales: [...]}
//     Solo anuncia perfiles con implementador ejecutable (hoy: MBT → 'aza').
//   ingresar:    {accion:'ingresar', raiz, archivos, empresa_id, perfil_documental, usuario}
//     El Motor valida empresa y perfil contra la raíz y el proceso ANTES de
//     copiar originales; sin ellos rechaza (EMPRESA_NO_AUTORIZADA).
//
// MBT: no consulta al Motor (un Motor anterior no conoce `capacidades`) y
// envía la solicitud de siempre más empresa_id='mbt' y perfil 'aza'; el Motor
// anterior ignora esos campos y el nuevo los exige y los verifica.
//
// Otra empresa: sus guías nunca caen en AZA implícito. Solo con un perfil
// declarado por el Motor para ESTA empresa se envía el ingreso; si no, se
// bloquea sin copiar ni procesar ninguna guía.

const MBT = 'mbt';
const PERFIL_MBT = 'aza';

class IngresoEmpresaBloqueado extends Error {}

function empresaDelProceso(env = process.env) {
  const id = String(env.ATLAS_EMPRESA_ID || '').trim().toLowerCase();
  return id || MBT;
}

function bloqueo(nombre, motivo) {
  return new IngresoEmpresaBloqueado(
    `${nombre}: ${motivo} No se copió ni procesó ninguna guía; los originales siguen donde estaban.`
  );
}

/**
 * Solicitud de ingreso para el canal operacional del Motor.
 * `operacion` es operacion_desktop (estado/ejecutar), inyectable en pruebas.
 */
async function prepararSolicitud({ env = process.env, operacion, raiz, archivos, carpetaProyecto, nombreEmpresa = '' }) {
  const empresa = empresaDelProceso(env);
  // Usuario de la sesión de acceso; el Motor lo audita como declarado, no verificado.
  const usuario = env.ATLAS_ACCESO_USUARIO || null;
  if (empresa === MBT) {
    return { accion: 'ingresar', raiz, archivos, empresa_id: MBT, perfil_documental: PERFIL_MBT, usuario };
  }
  const nombre = nombreEmpresa || empresa;
  if (!operacion.estado().preparada) {
    throw bloqueo(nombre, 'el ingreso de otra empresa solo funciona por el canal operacional del Motor, que no está preparado en este equipo.');
  }
  let capacidades;
  try {
    capacidades = await operacion.ejecutar({ accion: 'capacidades', raiz, empresa_id: empresa }, carpetaProyecto, { alProgreso: () => {} });
  } catch (error) {
    throw bloqueo(nombre, `el Motor no declaró procesamiento propio para esta empresa (${error.message}).`);
  }
  const perfil = capacidades && capacidades.empresa_id === empresa && typeof capacidades.perfil_documental === 'string'
    ? capacidades.perfil_documental.trim() : '';
  if (!perfil) {
    throw bloqueo(nombre, 'el Motor no tiene un perfil documental procesable para esta empresa.');
  }
  return { accion: 'ingresar', raiz, archivos, empresa_id: empresa, perfil_documental: perfil, usuario };
}

module.exports = { prepararSolicitud, empresaDelProceso, IngresoEmpresaBloqueado, MBT, PERFIL_MBT };
