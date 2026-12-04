const { spawn: nodeSpawn, execFileSync } = require("node:child_process");
const { EventEmitter } = require("node:events");
const fs = require("node:fs");
const path = require("node:path");

const DEFAULT_PORTS = { backend: 8000, frontend: 3000 };
const SERVICE_KEYS = ["ollama", "model", "backend", "frontend", "publishingWorker"];

function freshState() {
  return {
    phase: "starting",
    updatedAt: new Date().toISOString(),
    services: Object.fromEntries(SERVICE_KEYS.map((key) => [key, { state: "stopped", message: "Not started" }])),
  };
}

function parseEnv(file) {
  if (!fs.existsSync(file)) return {};
  const values = {};
  for (const line of fs.readFileSync(file, "utf8").split(/\r?\n/)) {
    const match = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$/);
    if (!match || match[1].startsWith("#")) continue;
    values[match[1]] = match[2].replace(/^(['"])(.*)\1$/, "$2").trim();
  }
  return values;
}

function modelNameFromEnv(value) {
  const model = (value || "llava").trim();
  return /^[A-Za-z0-9._:-]{1,120}$/.test(model) ? model : "llava";
}

function normalizeOllamaBaseUrl(value) {
  const baseUrl = (value || "http://127.0.0.1:11434").trim().replace(/\/$/, "");
  try {
    const parsed = new URL(baseUrl);
    if (parsed.hostname === "localhost" && parsed.port === "11434" && !parsed.username && !parsed.password) {
      parsed.hostname = "127.0.0.1";
      return parsed.toString().replace(/\/$/, "");
    }
  } catch { /* Keep the configured value so the health check reports the error. */ }
  return baseUrl;
}

function connectUrlFromRedirectUri(value) {
  try {
    const redirect = new URL(value || "");
    if (!["http:", "https:"].includes(redirect.protocol) || !redirect.pathname.endsWith("/api/instagram/callback")) return null;
    return `${redirect.origin}${redirect.pathname.slice(0, -"callback".length)}connect`;
  } catch { return null; }
}

class ServiceManager extends EventEmitter {
  constructor({
    root,
    resourcesPath,
    userDataDirectory,
    isPackaged = false,
    logsDirectory,
    fetchImpl = globalThis.fetch,
    spawnImpl = nodeSpawn,
    execFileSyncImpl = execFileSync,
    existsSync = fs.existsSync,
    platform = process.platform,
    locateOllama,
    isOllamaRunning,
    ports = DEFAULT_PORTS,
    startupTimeoutMs = 120_000,
    modelTimeoutMs,
    pollIntervalMs = 750,
  }) {
    super();
    this.root = path.resolve(root);
    this.isPackaged = isPackaged;
    this.resourcesPath = resourcesPath || process.resourcesPath;
    this.userDataDirectory = userDataDirectory || path.join(this.root, "user-data");
    this.backendDir = isPackaged ? path.join(this.resourcesPath, "backend") : path.join(this.root, "backend");
    this.dataDirectory = isPackaged ? path.join(this.userDataDirectory, "backend", "data") : path.join(this.backendDir, "data");
    this.envFile = isPackaged ? path.join(this.userDataDirectory, "backend", ".env") : path.join(this.backendDir, ".env");
    this.python = isPackaged ? path.join(this.resourcesPath, "python", "python.exe") : path.join(this.backendDir, ".venv", "Scripts", "python.exe");
    this.nextCli = path.join(this.root, "node_modules", "next", "dist", "bin", "next");
    this.logsDirectory = logsDirectory || path.join(this.root, "backend", "data", "desktop-logs");
    this.fetch = fetchImpl;
    this.spawn = spawnImpl;
    this.execFileSync = execFileSyncImpl;
    this.existsSync = existsSync;
    this.platform = platform;
    this.pollIntervalMs = pollIntervalMs;
    this.locateOllama = locateOllama || (() => this._findOllama());
    this.isOllamaRunning = isOllamaRunning || ((executable) => this._isOllamaProcessRunning(executable));
    this.ports = ports;
    this.startupTimeoutMs = startupTimeoutMs;
    this.env = parseEnv(this.envFile);
    const env = this.env;
    this.instagramConnectUrl = connectUrlFromRedirectUri(env.META_REDIRECT_URI);
    this.ollamaBaseUrl = normalizeOllamaBaseUrl(env.OLLAMA_BASE_URL);
    try {
      const ollamaUrl = new URL(this.ollamaBaseUrl);
      this.ollamaLocal = ["localhost", "127.0.0.1", "::1", "[::1]"].includes(ollamaUrl.hostname);
      this.ollamaPort = Number(ollamaUrl.port || (ollamaUrl.protocol === "https:" ? 443 : 80));
    } catch {
      this.ollamaLocal = false;
      this.ollamaPort = 11434;
    }
    this.model = modelNameFromEnv(env.OLLAMA_VISION_MODEL);
    this.modelTimeoutMs = modelTimeoutMs || Math.max(60_000, Number(env.OLLAMA_TIMEOUT_SECONDS || 1200) * 1000);
    this.state = freshState();
    this.children = new Map();
    this.verifiedExistingPids = new Map();
    this.startPromise = null;
    this.stopping = false;
    this.logStreams = new Map();
    this.abortControllers = new Set();
  }

  snapshot() {
    return JSON.parse(JSON.stringify(this.state));
  }

  getInstagramConnectUrl() {
    return connectUrlFromRedirectUri(parseEnv(this.envFile).META_REDIRECT_URI) || `http://localhost:${this.ports.backend}/api/instagram/connect`;
  }

  _setService(key, state, message) {
    this.state.services[key] = { state, message };
    const coreReady = ["backend", "frontend"].every((name) => this.state.services[name].state === "ready");
    const allReady = SERVICE_KEYS.every((name) => this.state.services[name].state === "ready");
    const hasError = SERVICE_KEYS.some((name) => this.state.services[name].state === "error");
    this.state.phase = allReady ? "ready" : hasError && coreReady ? "degraded" : this.stopping ? "stopped" : "starting";
    this.state.updatedAt = new Date().toISOString();
    this.emit("status", this.snapshot());
  }

  _findOllama() {
    const candidates = [
      path.join(process.env.LOCALAPPDATA || "", "Programs", "Ollama", "ollama.exe"),
      "C:\\Program Files\\Ollama\\ollama.exe",
    ];
    for (const candidate of candidates) if (candidate && this.existsSync(candidate)) return candidate;
    if (this.platform === "win32") {
      try {
        const found = this.execFileSync("where.exe", ["ollama"], { encoding: "utf8", windowsHide: true }).split(/\r?\n/).find(Boolean);
        if (found) return found.trim();
      } catch { /* Ollama may be installed outside PATH. */ }
    }
    return null;
  }

  _isOllamaProcessRunning(executable) {
    if (this.platform !== "win32" || !executable) return false;
    const expectedPath = path.resolve(executable).replaceAll("'", "''");
    const script = `$expected='${expectedPath}'; $p=Get-CimInstance Win32_Process -Filter "Name='ollama.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.ExecutablePath -and [System.IO.Path]::GetFullPath($_.ExecutablePath) -ieq $expected } | Select-Object -First 1; if($p){exit 0}else{exit 1}`;
    try {
      this.execFileSync("powershell.exe", ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script], { stdio: "ignore", windowsHide: true, timeout: 8000 });
      return true;
    } catch { return false; }
  }

  async _request(url, options = {}, timeoutMs = 5000) {
    const controller = new AbortController();
    this.abortControllers.add(controller);
    const timeout = setTimeout(() => controller.abort(), timeoutMs);
    try {
      return await this.fetch(url, { ...options, signal: controller.signal });
    } finally {
      clearTimeout(timeout);
      this.abortControllers.delete(controller);
    }
  }

  async _backendHealthy() {
    try {
      const response = await this._request(`http://127.0.0.1:${this.ports.backend}/api/health`);
      if (!response.ok || (await response.json()).status !== "ok") return false;
      const docs = await this._request(`http://127.0.0.1:${this.ports.backend}/openapi.json`);
      return docs.ok && (await docs.json()).info?.title === "ReelAutomation API";
    } catch { return false; }
  }

  async _frontendHealthy() {
    try {
      const response = await this._request(`http://127.0.0.1:${this.ports.frontend}/`);
      if (!response.ok) return false;
      return (await response.text()).includes("ReelAutomation");
    } catch { return false; }
  }

  async _ollamaTags() {
    const response = await this._request(`${this.ollamaBaseUrl}/api/tags`);
    if (!response.ok) throw new Error(`Ollama returned HTTP ${response.status}.`);
    return response.json();
  }

  _modelAvailable(payload) {
    const models = Array.isArray(payload?.models) ? payload.models : [];
    return models.some((model) => typeof model?.name === "string" && (model.name === this.model || model.name.startsWith(`${this.model}:`)));
  }

  _writeProcessLog(key, stream) {
    fs.mkdirSync(this.logsDirectory, { recursive: true });
    const output = fs.createWriteStream(path.join(this.logsDirectory, `${key}.log`), { flags: "a" });
    output.on("error", () => { /* A shutdown race should not crash the desktop host. */ });
    stream.pipe(output);
    this.logStreams.set(key, output);
  }

  _spawnService(key, command, args, cwd, extraEnv = {}) {
    const child = this.spawn(command, args, {
      cwd,
      windowsHide: true,
      stdio: ["ignore", "pipe", "pipe"],
      env: { ...process.env, PYTHONUNBUFFERED: "1", ...extraEnv },
    });
    this.children.set(key, child);
    if (child.stdout) this._writeProcessLog(key, child.stdout);
    if (child.stderr) this._writeProcessLog(key, child.stderr);
    child.on("error", () => {
      if (!this.stopping) this._setService(key, "error", `${key} could not start. Check its installation and the local desktop logs.`);
    });
    child.on("exit", (code) => {
      if (!this.stopping && this.children.get(key) === child) {
        this._setService(key, "error", `${key} stopped unexpectedly (exit ${code ?? "unknown"}). Check the local desktop logs, then retry.`);
      }
    });
    return child;
  }

  async _waitUntil(check, key) {
    const started = Date.now();
    while (Date.now() - started < this.startupTimeoutMs) {
      if (this.stopping) return false;
      if (await check()) return true;
      const child = this.children.get(key);
      if (child && child.exitCode !== null && child.exitCode !== undefined) return false;
      await new Promise((resolve) => setTimeout(resolve, this.pollIntervalMs));
    }
    return false;
  }

  async _startOllama() {
    this._setService("ollama", "starting", "Checking the configured local Ollama service…");
    let tags;
    try { tags = await this._ollamaTags(); }
    catch {
      if (this.stopping) return;
      if (!this.ollamaLocal) {
        this._setService("ollama", "error", "The configured Ollama endpoint is unavailable. Restore that configured service, then choose Retry All.");
        this._setService("model", "error", `The configured model (${this.model}) cannot load until Ollama is reachable.`);
        return;
      }
      const executable = this.locateOllama();
      if (!executable) {
        this._setService("ollama", "error", "Ollama is not installed or was not found. Install it from ollama.com/download/windows, then choose Retry All.");
        this._setService("model", "error", `The configured model (${this.model}) cannot start until Ollama is running.`);
        return;
      }
      const alreadyRunning = this.isOllamaRunning(executable);
      if (alreadyRunning) {
        this._setService("ollama", "starting", "Ollama is already running. Waiting for its local API to respond…");
      } else {
        this._setService("ollama", "starting", "Starting the installed Ollama service…");
        this._spawnService("ollama", executable, ["serve"], this.root);
      }
      const started = await this._waitUntil(async () => {
        try { tags = await this._ollamaTags(); return true; } catch { return false; }
      }, "ollama");
      if (!started) {
        if (this.stopping) return;
        this._setService("ollama", "error", alreadyRunning
          ? "Ollama is running but its local API did not become healthy. Check the Ollama app, then choose Retry All."
          : "Ollama did not become healthy after launch. Check its local log and retry.");
        this._setService("model", "error", `The configured model (${this.model}) cannot start until Ollama is healthy.`);
        return;
      }
    }

    this._setService("ollama", "ready", "Ollama API is responding.");
    if (this.stopping) return;
    if (!this._modelAvailable(tags)) {
      this._setService("model", "error", `Model “${this.model}” is not installed. Run “ollama pull ${this.model}” in PowerShell, then choose Retry All.`);
      return;
    }

    this._setService("model", "starting", `Loading the configured model “${this.model}”…`);
    try {
      const response = await this._request(`${this.ollamaBaseUrl}/api/generate`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ model: this.model, prompt: "Reply READY only.", stream: false, keep_alive: "10m", options: { num_predict: 4 } }),
      }, this.modelTimeoutMs);
      if (!response.ok) throw new Error(`Ollama returned HTTP ${response.status}.`);
      await response.json();
      this._setService("model", "ready", `Model “${this.model}” is available and loaded in Ollama.`);
    } catch {
      this._setService("model", "error", `Ollama could not load “${this.model}”. Check available memory and the Ollama log, then choose Retry All.`);
    }
  }

  async _identifyWindowsListener(service) {
    if (this.platform !== "win32") return null;
    const port = service === "backend" ? this.ports.backend : service === "frontend" ? this.ports.frontend : this.ollamaPort;
    const script = `$l=Get-NetTCPConnection -State Listen -LocalPort ${Number(port)} -ErrorAction SilentlyContinue | Select-Object -First 1; if($l){$id=$l.OwningProcess;$a=@();for($i=0;$i -lt 6 -and $id;$i++){$p=Get-CimInstance Win32_Process -Filter \"ProcessId = $id\" -ErrorAction SilentlyContinue;if(!$p){break};$a+=@{pid=$p.ProcessId;parent=$p.ParentProcessId;path=$p.ExecutablePath;cmd=$p.CommandLine};$id=$p.ParentProcessId};ConvertTo-Json -InputObject $a -Compress}`;
    try {
      const output = this.execFileSync("powershell.exe", ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script], { encoding: "utf8", windowsHide: true, timeout: 8000 }).trim();
      if (!output) return null;
      const chain = JSON.parse(output);
      const processes = Array.isArray(chain) ? chain : [chain];
      const norm = (value) => String(value || "").toLowerCase().replaceAll("/", "\\");
      const appRoot = norm(this.root);
      const projectPython = norm(this.python);
      let owner;
      if (service === "backend") owner = processes.find((item) => norm(item.cmd).includes("uvicorn app.main") && norm(item.path) === projectPython);
      else if (service === "frontend") owner = processes.find((item) => norm(item.cmd).includes(appRoot) && /node_modules.*next/i.test(String(item.cmd)));
      else owner = processes.find((item) => norm(item.path).endsWith("\\ollama.exe"));
      return owner ? Number(owner.pid) : null;
    } catch { return null; }
  }

  async _ensureBackend() {
    this._setService("backend", "starting", "Checking FastAPI health…");
    let alreadyHealthy = await this._backendHealthy();
    if (!alreadyHealthy && this.isPackaged) {
      this._preserveLegacyData();
      alreadyHealthy = await this._backendHealthy();
    }
    if (alreadyHealthy) {
      const pid = await this._identifyWindowsListener("backend");
      if (pid) this.verifiedExistingPids.set("backend", pid);
      this._setService("backend", "ready", pid ? "Reusing this project’s existing FastAPI process." : "FastAPI is healthy; reusing the existing local service.");
      this._setService("publishingWorker", "ready", "Publishing worker is available inside the FastAPI service.");
      return;
    }
    if (this.stopping) return;
    if (!this.existsSync(this.python)) {
      this._setService("backend", "error", "The project virtual environment is missing. Create backend/.venv and install backend/requirements.txt, then retry.");
      this._setService("publishingWorker", "error", "Publishing worker is unavailable until FastAPI starts.");
      return;
    }
    const backendEnv = this.isPackaged ? {
      REELAUTOMATION_DATA_DIR: this.dataDirectory,
      REELAUTOMATION_ENV_FILE: this.envFile,
      DATABASE_URL: `sqlite:///${this.dataDirectory.replaceAll("\\", "/")}/reelautomation.db`,
      PYTHONHOME: path.dirname(this.python),
      PYTHONPATH: path.join(this.resourcesPath, "python", "Lib", "site-packages"),
    } : {};
    this._spawnService("backend", this.python, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(this.ports.backend)], this.backendDir, backendEnv);
    const started = await this._waitUntil(() => this._backendHealthy(), "backend");
    if (started) {
      this._setService("backend", "ready", "FastAPI health and ReelAutomation API checks passed.");
      this._setService("publishingWorker", "ready", "Publishing worker is available inside the FastAPI service.");
    } else {
      this._setService("backend", "error", `FastAPI did not become healthy on port ${this.ports.backend}. Check the FastAPI log and retry.`);
      this._setService("publishingWorker", "error", "Publishing worker is unavailable until FastAPI starts.");
    }
  }

  async _ensureFrontend() {
    this._setService("frontend", "starting", "Starting the ReelAutomation dashboard…");
    if (await this._frontendHealthy()) {
      const managed = this.children.get("frontend");
      if (managed && managed.exitCode === null) {
        this._setService("frontend", "ready", "This desktop session’s Next.js process is healthy and uses the local FastAPI address.");
        return;
      }
      const pid = await this._identifyWindowsListener("frontend");
      if (!pid) {
        this._setService("frontend", "error", `Port ${this.ports.frontend} serves a dashboard but its process cannot be verified as this project. Close that process manually, then choose Retry All.`);
        return;
      }
      // Next.js inlines NEXT_PUBLIC_* values at startup. Restart only the verified
      // project process so the desktop shell always talks to its local FastAPI.
      await this._killTree(pid);
      this.verifiedExistingPids.delete("frontend");
      if (this.stopping) return;
    }
    if (this.stopping) return;
    if (this.isPackaged) {
      const frontendDir = path.join(this.resourcesPath, "frontend");
      const server = path.join(frontendDir, "server.js");
      if (!this.existsSync(server)) {
        this._setService("frontend", "error", "The packaged dashboard files are missing. Reinstall ReelAutomation, then retry.");
        return;
      }
      this._spawnService("frontend", process.execPath, [server], frontendDir, {
        ELECTRON_RUN_AS_NODE: "1", NODE_ENV: "production", PORT: String(this.ports.frontend), HOSTNAME: "127.0.0.1",
        NEXT_PUBLIC_API_BASE_URL: `http://127.0.0.1:${this.ports.backend}/api`,
      });
      const started = await this._waitUntil(() => this._frontendHealthy(), "frontend");
      this._setService("frontend", started ? "ready" : "error", started ? "Packaged dashboard is responding." : `Packaged dashboard did not become healthy on port ${this.ports.frontend}. Check the Next.js log and retry.`);
      return;
    }
    if (!this.existsSync(this.nextCli)) {
      this._setService("frontend", "error", "Next.js is not installed in this project. Run npm install, then retry.");
      return;
    }
    const frontendEnv = {
      NEXT_PUBLIC_API_BASE_URL: `http://127.0.0.1:${this.ports.backend}/api`,
    };
    if (this.instagramConnectUrl) frontendEnv.NEXT_PUBLIC_INSTAGRAM_CONNECT_URL = this.instagramConnectUrl;
    this._spawnService("frontend", process.execPath, [this.nextCli, "dev", "--webpack", "--hostname", "127.0.0.1", "--port", String(this.ports.frontend)], this.root, frontendEnv);
    const started = await this._waitUntil(() => this._frontendHealthy(), "frontend");
    this._setService("frontend", started ? "ready" : "error", started ? "Next.js dashboard is responding." : `Next.js did not become healthy on port ${this.ports.frontend}. Check the Next.js log and retry.`);
  }

  _preserveLegacyData() {
    const configPath = path.join(this.resourcesPath, "desktop-config.json");
    let legacyRoot;
    try { legacyRoot = JSON.parse(fs.readFileSync(configPath, "utf8")).legacyRoot; } catch { return; }
    if (!legacyRoot || !path.isAbsolute(legacyRoot)) return;
    const legacyBackend = path.join(legacyRoot, "backend");
    const destination = path.join(this.userDataDirectory, "backend");
    fs.mkdirSync(destination, { recursive: true });
    const copyIfMissing = (source, target) => {
      if (!fs.existsSync(source) || fs.existsSync(target)) return;
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.cpSync(source, target, { recursive: true, errorOnExist: true, force: false });
    };
    copyIfMissing(path.join(legacyBackend, ".env"), path.join(destination, ".env"));
    copyIfMissing(path.join(legacyBackend, "data"), this.dataDirectory);
    this.env = parseEnv(this.envFile);
    this.instagramConnectUrl = connectUrlFromRedirectUri(this.env.META_REDIRECT_URI);
  }

  startAll() {
    if (this.startPromise) return this.startPromise;
    this.stopping = false;
    this.state = freshState();
    // Ollama may take minutes to load a model; start it alongside FastAPI.
    // The dashboard must not probe or start until FastAPI passes its health checks.
    const ollamaPromise = this._startOllama();
    this.startPromise = this._ensureBackend()
      .then(async () => {
        if (this.stopping) return this.snapshot();
        if (this.state.services.backend.state === "ready") {
          await this._ensureFrontend();
        } else {
          this._setService("frontend", "error", "The dashboard is waiting for FastAPI. Resolve the backend startup error, then choose Retry All.");
        }
        await ollamaPromise;
        return this.snapshot();
      })
      .finally(() => { this.startPromise = null; });
    return this.startPromise;
  }

  async restartAll() {
    await this.stopAll();
    return this.startAll();
  }

  async _killTree(pid, child) {
    if (!pid && child?.pid) pid = child.pid;
    if (!pid) return;
    if (child && child.exitCode === null) {
      try { child.kill("SIGTERM"); } catch { /* A later tree kill is the fallback. */ }
      if (child.exitCode === null) {
        await Promise.race([
          new Promise((resolve) => child.once("exit", resolve)),
          new Promise((resolve) => setTimeout(resolve, 1200)),
        ]);
      }
    }
    if (this.platform === "win32") {
      try { this.execFileSync("taskkill.exe", ["/PID", String(pid), "/T", "/F"], { stdio: "ignore", windowsHide: true, timeout: 8000 }); } catch { /* The child may already have exited. */ }
    } else if (child && child.exitCode === null) {
      try { child.kill("SIGKILL"); } catch { /* Already stopped. */ }
    }
  }

  async stopAll() {
    this.stopping = true;
    for (const controller of this.abortControllers) controller.abort();
    const startup = this.startPromise;
    if (startup) await Promise.race([startup, new Promise((resolve) => setTimeout(resolve, 3000))]);
    const tasks = [];
    for (const [key, child] of this.children) tasks.push(this._killTree(child.pid, child).then(() => this.children.delete(key)));
    for (const [key, pid] of this.verifiedExistingPids) tasks.push(this._killTree(pid).then(() => this.verifiedExistingPids.delete(key)));
    await Promise.all(tasks);
    const streams = [...this.logStreams.values()];
    for (const stream of streams) stream.end();
    this.logStreams.clear();
    await Promise.all(streams.map((stream) => stream.closed ? Promise.resolve() : new Promise((resolve) => {
      stream.once("close", resolve);
      stream.once("error", resolve);
    })));
    for (const key of SERVICE_KEYS) this._setService(key, "stopped", "Stopped by ReelAutomation desktop controls.");
    this.state.phase = "stopped";
    this.state.updatedAt = new Date().toISOString();
    this.emit("status", this.snapshot());
    return this.snapshot();
  }
}

module.exports = { ServiceManager, parseEnv, modelNameFromEnv, normalizeOllamaBaseUrl, connectUrlFromRedirectUri };
