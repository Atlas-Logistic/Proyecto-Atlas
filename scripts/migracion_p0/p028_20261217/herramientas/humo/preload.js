// atlasAPI simulado (contextIsolation desactivado SOLO en esta prueba de humo): toda llamada
// devuelve una promesa vacía. Sin datos, sin red, sin IPC real.
window.atlasAPI = new Proxy({}, { get: () => () => Promise.resolve(null) });
