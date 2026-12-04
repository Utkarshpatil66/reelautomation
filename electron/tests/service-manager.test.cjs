const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { PassThrough } = require("node:stream");
const test = require("node:test");
const { ServiceManager, modelNameFromEnv, normalizeOllamaBaseUrl, connectUrlFromRedirectUri } = require("../service-manager.cjs");

function setup({ modelInstalled = true, ollamaInstalled = true } = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "reelautomation-desktop-"));
  const backendDir = path.join(root, "backend");
  const python = path.join(backendDir, ".venv", "Scripts", "python.exe");
  const nextCli = path.join(root, "node_modules", "next", "dist", "bin", "next");
  fs.mkdirSync(path.dirname(python), { recursive: true });
  fs.mkdirSync(path.dirname(nextCli), { recursive: true });
  fs.writeFileSync(python, "test executable");
  fs.writeFileSync(nextCli, "test executable");
  fs.writeFileSync(path.join(backendDir, ".env"), "OLLAMA_VISION_MODEL=test-vision\nOLLAMA_BASE_URL=http://localhost:11434\nMETA_REDIRECT_URI=https://example.invalid/api/instagram/callback\n");

  const active = { ollama: false, backend: false, frontend: false };
  const children = [];
  let installed = modelInstalled;
  const fetchImpl = async (url, options = {}) => {
    const textUrl = String(url);
    if (options.signal?.aborted) throw new Error("aborted");
    if (textUrl.endsWith("/api/tags")) {
      if (!active.ollama) throw new Error("offline");
      return { ok: true, status: 200, json: async () => ({ models: installed ? [{ name: "test-vision:latest" }] : [] }) };
    }
    if (textUrl.endsWith("/api/generate")) {
      if (!active.ollama) throw new Error("offline");
      return { ok: true, status: 200, json: async () => ({ response: "READY" }) };
    }
    if (textUrl.endsWith("/api/health")) {
      if (!active.backend) throw new Error("offline");
      return { ok: true, status: 200, json: async () => ({ status: "ok" }) };
    }
    if (textUrl.endsWith("/openapi.json")) {
      if (!active.backend) throw new Error("offline");
      return { ok: true, status: 200, json: async () => ({ info: { title: "ReelAutomation API" } }) };
    }
    if (textUrl.endsWith(":3000/")) {
      if (!active.frontend) throw new Error("offline");
      return { ok: true, status: 200, text: async () => "<title>ReelAutomation</title>" };
    }
    throw new Error(`Unexpected URL: ${textUrl}`);
  };
  const spawnImpl = (command, args, options) => {
    const child = new EventEmitter();
    child.pid = 20_000 + children.length;
    child.exitCode = null;
    child.stdout = new PassThrough();
    child.stderr = new PassThrough();
    child.kill = () => {
      if (String(command).includes("ollama")) active.ollama = false;
      else if (String(command).includes("python.exe")) active.backend = false;
      else active.frontend = false;
      child.exitCode = 0;
      child.emit("exit", 0, null);
      child.stdout.end();
      child.stderr.end();
      return true;
    };
    if (String(command).includes("ollama")) active.ollama = true;
    else if (String(command).includes("python.exe")) active.backend = true;
    else active.frontend = true;
    children.push({ command, args, options, child });
    return child;
  };
  const manager = new ServiceManager({
    root,
    logsDirectory: path.join(root, "logs"),
    fetchImpl,
    spawnImpl,
    execFileSyncImpl: () => "",
    locateOllama: () => ollamaInstalled ? "ollama.exe" : null,
    isOllamaRunning: () => false,
    platform: "win32",
    startupTimeoutMs: 500,
    modelTimeoutMs: 500,
    pollIntervalMs: 1,
  });
  return { manager, active, children, setInstalled: (value) => { installed = value; }, cleanup: () => fs.rmSync(root, { recursive: true, force: true }) };
}

test("fresh Windows startup starts Ollama, FastAPI and Next, warms the model, and restart/stop clean child trees", async () => {
  const fixture = setup();
  try {
    const first = await fixture.manager.startAll();
    assert.equal(first.phase, "ready");
    assert.deepEqual(Object.values(first.services).map((item) => item.state), ["ready", "ready", "ready", "ready", "ready"]);
    assert.equal(fixture.children.length, 3);
    const ollamaStart = fixture.children.find((item) => item.args[0] === "serve");
    assert.ok(ollamaStart);
    assert.match(ollamaStart.command, /ollama\.exe$/i);
    assert.ok(fixture.children.some((item) => item.args.includes("uvicorn")));
    assert.ok(fixture.children.some((item) => item.args.some((arg) => String(arg).endsWith("next"))));
    const nextProcess = fixture.children.find((item) => item.args.some((arg) => String(arg).endsWith("next")));
    assert.equal(nextProcess.options.env.NEXT_PUBLIC_API_BASE_URL, "http://127.0.0.1:8000/api");
    assert.equal(nextProcess.options.env.NEXT_PUBLIC_INSTAGRAM_CONNECT_URL, "https://example.invalid/api/instagram/connect");

    const restarted = await fixture.manager.restartAll();
    assert.equal(restarted.phase, "ready");
    assert.equal(fixture.children.length, 6);
    assert.ok(fixture.children.slice(0, 3).every((item) => item.child.exitCode === 0));

    const stopped = await fixture.manager.stopAll();
    assert.equal(stopped.phase, "stopped");
    assert.ok(Object.values(stopped.services).every((item) => item.state === "stopped"));
    assert.ok(fixture.children.slice(3).every((item) => item.child.exitCode === 0));
  } finally { fixture.cleanup(); }
});

test("waits for an already-running Ollama API without launching a duplicate process", async () => {
  const fixture = setup();
  try {
    let tagRequests = 0;
    const fetch = fixture.manager.fetch;
    fixture.manager.isOllamaRunning = () => true;
    fixture.manager.fetch = async (url, options) => {
      if (String(url).endsWith("/api/tags") && ++tagRequests < 3) throw new Error("API is still starting");
      if (String(url).endsWith("/api/tags")) fixture.active.ollama = true;
      return fetch(url, options);
    };
    const state = await fixture.manager.startAll();
    assert.equal(state.services.ollama.state, "ready");
    assert.ok(tagRequests >= 3);
    assert.equal(fixture.children.some((item) => String(item.command).includes("ollama")), false);
  } finally { await fixture.manager.stopAll(); fixture.cleanup(); }
});

test("launches the installed Ollama executable when stopped and warms the model after API health", async () => {
  const fixture = setup();
  try {
    let apiHealthy = false;
    const fetch = fixture.manager.fetch;
    fixture.manager.fetch = async (url, options) => {
      if (String(url).endsWith("/api/tags")) apiHealthy = true;
      if (String(url).endsWith("/api/generate")) assert.equal(apiHealthy, true, "model warmup must follow Ollama API health");
      return fetch(url, options);
    };
    const state = await fixture.manager.startAll();
    assert.equal(state.services.ollama.state, "ready");
    assert.equal(state.services.model.state, "ready");
    assert.ok(fixture.children.some((item) => item.command === "ollama.exe" && item.args[0] === "serve"));
  } finally { await fixture.manager.stopAll(); fixture.cleanup(); }
});

test("reports installation guidance when Ollama is missing", async () => {
  const fixture = setup({ ollamaInstalled: false });
  try {
    const state = await fixture.manager.startAll();
    assert.equal(state.services.ollama.state, "error");
    assert.match(state.services.ollama.message, /ollama\.com\/download\/windows/);
    assert.equal(fixture.children.some((item) => String(item.command).includes("ollama")), false);
  } finally { await fixture.manager.stopAll(); fixture.cleanup(); }
});

test("reuses an already-healthy Ollama API instead of starting another process", async () => {
  const fixture = setup();
  try {
    fixture.active.ollama = true;
    const state = await fixture.manager.startAll();
    assert.equal(state.services.ollama.state, "ready");
    assert.equal(fixture.children.some((item) => String(item.command).includes("ollama")), false);
  } finally { await fixture.manager.stopAll(); fixture.cleanup(); }
});

test("healthy existing project Next process is replaced once with desktop-local API configuration", async () => {
  const fixture = setup();
  try {
    fixture.active.frontend = true;
    fixture.manager._identifyWindowsListener = async (service) => service === "frontend" ? 12345 : null;
    const killTree = fixture.manager._killTree.bind(fixture.manager);
    fixture.manager._killTree = async (pid) => {
      if (pid === 12345) fixture.active.frontend = false;
      else await killTree(pid);
    };
    const state = await fixture.manager.startAll();
    assert.equal(state.services.frontend.state, "ready");
    const frontendStarts = fixture.children.filter((item) => item.args.some((arg) => String(arg).endsWith("next")));
    assert.equal(frontendStarts.length, 1);
    assert.equal(frontendStarts[0].options.env.NEXT_PUBLIC_API_BASE_URL, "http://127.0.0.1:8000/api");
    assert.equal(frontendStarts[0].options.env.NEXT_PUBLIC_INSTAGRAM_CONNECT_URL, "https://example.invalid/api/instagram/connect");
  } finally { await fixture.manager.stopAll(); fixture.cleanup(); }
});

test("dashboard waits for FastAPI health and uses its IPv4 API address", async () => {
  const fixture = setup();
  try {
    const originalBackendHealthy = fixture.manager._backendHealthy.bind(fixture.manager);
    const originalFrontendHealthy = fixture.manager._frontendHealthy.bind(fixture.manager);
    let backendVerified = false;
    fixture.manager._backendHealthy = async () => {
      const healthy = await originalBackendHealthy();
      if (healthy) backendVerified = true;
      return healthy;
    };
    fixture.manager._frontendHealthy = async () => {
      assert.equal(backendVerified, true, "frontend connectivity must wait for FastAPI health");
      return originalFrontendHealthy();
    };

    const state = await fixture.manager.startAll();
    assert.equal(state.services.backend.state, "ready");
    assert.equal(state.services.frontend.state, "ready");
    const frontend = fixture.children.find((item) => item.args.some((arg) => String(arg).endsWith("next")));
    assert.equal(frontend.options.env.NEXT_PUBLIC_API_BASE_URL, "http://127.0.0.1:8000/api");
  } finally { await fixture.manager.stopAll(); fixture.cleanup(); }
});

test("missing model is explained and retry becomes ready after installation", async () => {
  const fixture = setup({ modelInstalled: false });
  try {
    const partial = await fixture.manager.startAll();
    assert.equal(partial.phase, "degraded");
    assert.equal(partial.services.model.state, "error");
    assert.match(partial.services.model.message, /ollama pull test-vision/);
    fixture.setInstalled(true);
    const recovered = await fixture.manager.startAll();
    assert.equal(recovered.phase, "ready");
    assert.equal(recovered.services.model.state, "ready");
  } finally { await fixture.manager.stopAll(); fixture.cleanup(); }
});

test("model names from configuration are restricted to safe display values", () => {
  assert.equal(modelNameFromEnv("llava:latest"), "llava:latest");
  assert.equal(modelNameFromEnv("bad name; command"), "llava");
});

test("Ollama URL defaults to IPv4 and maps localhost to its IPv4 listener", () => {
  assert.equal(normalizeOllamaBaseUrl(undefined), "http://127.0.0.1:11434");
  assert.equal(normalizeOllamaBaseUrl("http://localhost:11434/"), "http://127.0.0.1:11434");
  assert.equal(normalizeOllamaBaseUrl("http://ollama-server:11434/"), "http://ollama-server:11434");
  const fixture = setup();
  try { assert.equal(fixture.manager.ollamaBaseUrl, "http://127.0.0.1:11434"); }
  finally { fixture.cleanup(); }
});

test("OAuth connect URL is derived only from the configured callback origin", () => {
  assert.equal(connectUrlFromRedirectUri("https://example.test/api/instagram/callback"), "https://example.test/api/instagram/connect");
  assert.equal(connectUrlFromRedirectUri("https://example.test/other/path"), null);
});

test("packaged mode launches standalone Next and isolates writable data from installed resources", async () => {
  const fixture = setup();
  try {
    const resourcesPath = path.join(fixture.manager.root, "resources");
    const userDataDirectory = path.join(fixture.manager.root, "profile");
    const frontendDir = path.join(resourcesPath, "frontend");
    const backendDir = path.join(resourcesPath, "backend");
    const pythonDir = path.join(resourcesPath, "python");
    fs.mkdirSync(frontendDir, { recursive: true });
    fs.mkdirSync(backendDir, { recursive: true });
    fs.mkdirSync(pythonDir, { recursive: true });
    fs.writeFileSync(path.join(frontendDir, "server.js"), "test");
    fs.writeFileSync(path.join(pythonDir, "python.exe"), "test");
    const active = fixture.active;
    fixture.manager.isPackaged = true;
    fixture.manager.resourcesPath = resourcesPath;
    fixture.manager.userDataDirectory = userDataDirectory;
    fixture.manager.backendDir = backendDir;
    fixture.manager.dataDirectory = path.join(userDataDirectory, "backend", "data");
    fixture.manager.envFile = path.join(userDataDirectory, "backend", ".env");
    fixture.manager.python = path.join(pythonDir, "python.exe");
    fixture.manager.fetch = async (url) => {
      const value = String(url);
      if (value.endsWith(":8000/api/health")) { if (!active.backend) throw new Error("offline"); return { ok: true, json: async () => ({ status: "ok" }) }; }
      if (value.endsWith("/openapi.json")) { if (!active.backend) throw new Error("offline"); return { ok: true, json: async () => ({ info: { title: "ReelAutomation API" } }) }; }
      if (value.endsWith(":3000/")) { if (!active.frontend) throw new Error("offline"); return { ok: true, text: async () => "ReelAutomation" }; }
      if (value.endsWith("/api/tags")) return { ok: true, json: async () => ({ models: [{ name: "test-vision:latest" }] }) };
      if (value.endsWith("/api/generate")) return { ok: true, json: async () => ({ response: "READY" }) };
      throw new Error(`Unexpected URL: ${value}`);
    };
    const spawn = fixture.manager.spawn;
    fixture.manager.spawn = (command, args, options) => {
      if (args.includes("uvicorn")) active.backend = true;
      if (args.some((arg) => String(arg).endsWith("server.js"))) active.frontend = true;
      return spawn(command, args, options);
    };
    const state = await fixture.manager.startAll();
    assert.equal(state.services.backend.state, "ready");
    assert.equal(state.services.frontend.state, "ready");
    const backend = fixture.children.find((item) => item.args.includes("uvicorn"));
    assert.equal(backend.options.env.REELAUTOMATION_DATA_DIR, path.join(userDataDirectory, "backend", "data"));
    const frontend = fixture.children.find((item) => item.args.some((arg) => String(arg).endsWith("server.js")));
    assert.equal(frontend.options.env.ELECTRON_RUN_AS_NODE, "1");
    assert.equal(frontend.options.env.NODE_ENV, "production");
    await fixture.manager.stopAll();
  } finally { fixture.cleanup(); }
});

test("first packaged launch preserves legacy data without overwriting an existing profile", () => {
  const fixture = setup();
  try {
    const resourcesPath = path.join(fixture.manager.root, "resources");
    const userDataDirectory = path.join(fixture.manager.root, "user-data");
    fs.mkdirSync(resourcesPath, { recursive: true });
    fs.writeFileSync(path.join(resourcesPath, "desktop-config.json"), JSON.stringify({ legacyRoot: fixture.manager.root }));
    const legacyData = path.join(fixture.manager.backendDir, "data");
    fs.mkdirSync(legacyData, { recursive: true });
    fs.writeFileSync(path.join(legacyData, "reelautomation.db"), "existing database");
    fixture.manager.resourcesPath = resourcesPath;
    fixture.manager.userDataDirectory = userDataDirectory;
    fixture.manager.dataDirectory = path.join(userDataDirectory, "backend", "data");
    fixture.manager.envFile = path.join(userDataDirectory, "backend", ".env");
    fixture.manager._preserveLegacyData();
    assert.equal(fs.readFileSync(path.join(fixture.manager.dataDirectory, "reelautomation.db"), "utf8"), "existing database");
    assert.equal(fixture.manager.getInstagramConnectUrl(), "https://example.invalid/api/instagram/connect");
    fs.writeFileSync(path.join(legacyData, "reelautomation.db"), "updated source database");
    fixture.manager._preserveLegacyData();
    assert.equal(fs.readFileSync(path.join(fixture.manager.dataDirectory, "reelautomation.db"), "utf8"), "existing database");
  } finally { fixture.cleanup(); }
});
