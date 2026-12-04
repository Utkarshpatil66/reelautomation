const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const root = path.resolve(__dirname, "..");
const stage = path.join(root, "release-resources");
const resources = path.join(stage, "resources");
const backendOut = path.join(resources, "backend");
const pythonOut = path.join(resources, "python");
const frontendOut = path.join(resources, "frontend");

function copy(source, target, filter) {
  fs.cpSync(source, target, { recursive: true, filter: filter || (() => true) });
}
function run(command, args, env = process.env) {
  const result = spawnSync(command, args, { cwd: root, env, stdio: "inherit", windowsHide: true });
  if (result.status !== 0) throw new Error(`${command} exited with ${result.status ?? result.error?.message}`);
}

fs.rmSync(stage, { recursive: true, force: true });
fs.mkdirSync(resources, { recursive: true });

const pythonExe = path.join(root, "backend", ".venv", "Scripts", "python.exe");
const pyvenv = fs.readFileSync(path.join(root, "backend", ".venv", "pyvenv.cfg"), "utf8");
const home = pyvenv.match(/^home\s*=\s*(.+)$/im)?.[1]?.trim();
if (!fs.existsSync(pythonExe) || !home) throw new Error("The backend virtual environment or its base Python installation is missing.");
const pythonHome = path.resolve(home);
const pythonVersion = fs.readdirSync(pythonHome).find((name) => /^python\d+\.dll$/i.test(name))?.match(/python(\d+)\.dll/i)?.[1];
if (!pythonVersion) throw new Error("Could not locate the project's base Python runtime.");

const buildEnv = { ...process.env, NEXT_PUBLIC_API_BASE_URL: "http://127.0.0.1:8000/api" };
run(process.execPath, [path.join(root, "node_modules", "next", "dist", "bin", "next"), "build", "--webpack"], buildEnv);

const standalone = path.join(root, ".next", "standalone");
if (!fs.existsSync(path.join(standalone, "server.js"))) throw new Error("Next.js standalone output is missing.");
copy(standalone, frontendOut);
if (fs.existsSync(path.join(root, ".next", "static"))) copy(path.join(root, ".next", "static"), path.join(frontendOut, ".next", "static"));
if (fs.existsSync(path.join(root, "public"))) copy(path.join(root, "public"), path.join(frontendOut, "public"));

copy(path.join(root, "backend", "app"), path.join(backendOut, "app"));
copy(path.join(root, "backend", "requirements.txt"), path.join(backendOut, "requirements.txt"));
const runtimeExclude = new Set(["site-packages", "ensurepip", "test", "tests", "idlelib", "tkinter", "turtledemo", "__pycache__", "Doc", "include", "libs", "share", "tcl", "Tools", "Scripts"]);
copy(pythonHome, pythonOut, (source) => {
  const relative = path.relative(pythonHome, source);
  if (!relative) return true;
  const segments = relative.split(path.sep);
  return !segments.some((segment) => runtimeExclude.has(segment) || segment.endsWith(".pyc"));
});
copy(path.join(root, "backend", ".venv", "Lib", "site-packages"), path.join(pythonOut, "Lib", "site-packages"));
copy(path.join(pythonHome, "python.exe"), path.join(pythonOut, "python.exe"));

fs.writeFileSync(path.join(resources, "desktop-config.json"), JSON.stringify({ legacyRoot: root }, null, 2));
