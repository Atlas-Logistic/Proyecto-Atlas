'use strict';
// Puente mínimo de la pantalla de acceso: no expone datos de ninguna empresa.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('atlasAcceso', {
  estado: () => ipcRenderer.invoke('acceso:estado'),
  ingresar: (empresa, usuario, contrasena) => ipcRenderer.invoke('acceso:ingresar', { empresa, usuario, contrasena }),
});
