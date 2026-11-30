const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('unitflow', {
  setLanguage: language => ipcRenderer.send('ui-language', language),
  request: (method, route, body) => ipcRenderer.invoke('api', method, route, body),
  chooseDirectory: () => ipcRenderer.invoke('choose-directory'),
  openFolder: directory => ipcRenderer.invoke('open-folder', directory),
  openFile: (relativePath, reveal = false) => ipcRenderer.invoke('open-file', relativePath, reveal),
  openExternal: address => ipcRenderer.invoke('open-external', address),
  mailBrowser: (action, options) => ipcRenderer.invoke('mail-browser', action, options),
  schoolPage: (action, bounds) => ipcRenderer.invoke('school-page', action, bounds),
  savedPasswordDisplay: (action, account, bounds) => ipcRenderer.invoke('saved-password-display', action, account, bounds),
  onSavedPasswordHidden: listener => {
    const handle = () => listener();
    ipcRenderer.on('saved-password-hidden', handle);
    return () => { ipcRenderer.removeListener('saved-password-hidden', handle); };
  },
});
