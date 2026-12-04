const path = require("node:path");
const { app, BrowserWindow, ipcMain, Menu, shell } = require("electron");
const { ServiceManager } = require("./service-manager.cjs");

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  const dashboardUrl = "http://localhost:3000/";
  const root = app.getAppPath();
  const userData = app.getPath("userData");
  const manager = new ServiceManager({ root, resourcesPath: process.resourcesPath, userDataDirectory: userData, isPackaged: app.isPackaged, logsDirectory: path.join(userData, "logs") });
  let mainWindow;
  let isQuitting = false;
  let dashboardLoaded = false;

  function coreReady(state) {
    return state.services.backend?.state === "ready" && state.services.frontend?.state === "ready";
  }

  function isAllowedSender(event) {
    const url = event.senderFrame?.url || "";
    if (url.startsWith("file:")) return url.includes("/electron/startup.html");
    try { return new URL(url).origin === "http://localhost:3000"; } catch { return false; }
  }

  function registerHandler(channel, handler) {
    ipcMain.handle(channel, (event, ...args) => {
      if (!isAllowedSender(event)) throw new Error("Desktop control request was rejected.");
      return handler(...args);
    });
  }

  async function loadDashboard() {
    const state = manager.snapshot();
    if (state.services.backend?.state !== "ready" || state.services.frontend?.state !== "ready") return false;
    if (dashboardLoaded) return true;
    if (mainWindow && !mainWindow.isDestroyed()) {
      await mainWindow.loadURL(dashboardUrl);
      dashboardLoaded = true;
    }
    return true;
  }

  function installMenu() {
    const menu = Menu.buildFromTemplate([
      {
        label: "ReelAutomation",
        submenu: [
          { label: "Open Dashboard", accelerator: "CmdOrCtrl+1", click: () => void loadDashboard() },
          { label: "Minimize", accelerator: "CmdOrCtrl+M", click: () => mainWindow?.minimize() },
          { type: "separator" },
          { label: "Quit", accelerator: "CmdOrCtrl+Q", click: () => app.quit() },
        ],
      },
      {
        label: "Services",
        submenu: [
          { label: "Start All", click: () => void manager.startAll().then((state) => coreReady(state) && loadDashboard()) },
          { label: "Restart All", click: () => void manager.restartAll().then((state) => coreReady(state) && loadDashboard()) },
          { label: "Stop All", click: () => void manager.stopAll() },
        ],
      },
    ]);
    Menu.setApplicationMenu(menu);
  }

  app.on("second-instance", () => {
    if (!mainWindow) return;
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.focus();
  });

  app.whenReady().then(() => {
    app.setAppUserModelId("com.reelautomation.desktop");
    registerHandler("desktop:get-status", () => manager.snapshot());
    registerHandler("desktop:start-all", async () => {
      const state = await manager.startAll();
      if (coreReady(state)) await loadDashboard();
      return manager.snapshot();
    });
    registerHandler("desktop:restart-all", async () => {
      const state = await manager.restartAll();
      if (coreReady(state)) await loadDashboard();
      return manager.snapshot();
    });
    registerHandler("desktop:stop-all", () => manager.stopAll());
    registerHandler("desktop:minimize", () => mainWindow?.minimize());
    registerHandler("desktop:get-instagram-connect-url", () => manager.getInstagramConnectUrl());
    registerHandler("desktop:open-dashboard", async () => {
      if (!await loadDashboard()) throw new Error("FastAPI and the dashboard must be healthy before opening the workspace.");
      return manager.snapshot();
    });

    mainWindow = new BrowserWindow({
      width: 1320,
      height: 900,
      minWidth: 360,
      minHeight: 650,
      backgroundColor: "#0b0d12",
      title: "ReelAutomation",
      show: false,
      webPreferences: {
        preload: path.join(__dirname, "preload.cjs"),
        contextIsolation: true,
        nodeIntegration: false,
        sandbox: true,
        webSecurity: true,
      },
    });
    mainWindow.once("ready-to-show", () => mainWindow.show());
    mainWindow.webContents.setWindowOpenHandler(({ url }) => {
      if (url.startsWith("https://") || url.startsWith("http://")) void shell.openExternal(url);
      return { action: "deny" };
    });
    mainWindow.webContents.on("will-navigate", (event, url) => {
      if (url.startsWith("file:") || url.startsWith("http://localhost:3000/") || url.startsWith("http://127.0.0.1:3000/")) return;
      event.preventDefault();
      if (url.startsWith("https://") || url.startsWith("http://")) void shell.openExternal(url);
    });
    manager.on("status", (state) => {
      if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send("desktop:status", state);
      if (coreReady(state)) void loadDashboard();
    });
    installMenu();
    mainWindow.loadFile(path.join(__dirname, "startup.html"));

    void manager.startAll().then(async (state) => {
      if (coreReady(state)) await loadDashboard();
    });
  });

  app.on("before-quit", (event) => {
    if (isQuitting) return;
    event.preventDefault();
    isQuitting = true;
    void manager.stopAll().finally(() => app.quit());
  });

  app.on("window-all-closed", () => app.quit());
}
