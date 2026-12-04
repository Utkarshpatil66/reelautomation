const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("reelAutomationDesktop", {
  isDesktop: true,
  getStatus: () => ipcRenderer.invoke("desktop:get-status"),
  startAll: () => ipcRenderer.invoke("desktop:start-all"),
  restartAll: () => ipcRenderer.invoke("desktop:restart-all"),
  stopAll: () => ipcRenderer.invoke("desktop:stop-all"),
  minimize: () => ipcRenderer.invoke("desktop:minimize"),
  getInstagramConnectUrl: () => ipcRenderer.invoke("desktop:get-instagram-connect-url"),
  openDashboard: () => ipcRenderer.invoke("desktop:open-dashboard"),
  onStatus: (callback) => {
    const listener = (_event, state) => callback(state);
    ipcRenderer.on("desktop:status", listener);
    return () => ipcRenderer.removeListener("desktop:status", listener);
  },
});
