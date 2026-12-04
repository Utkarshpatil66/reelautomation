const desktop = window.reelAutomationDesktop;
const servicesElement = document.querySelector("#services");
const errorsElement = document.querySelector("#errors");
const progressElement = document.querySelector("#progress");
const openButton = document.querySelector("#open");
const serviceLabels = {
  ollama: "Ollama service",
  model: "Configured AI model",
  backend: "FastAPI backend",
  frontend: "Next.js dashboard",
  publishingWorker: "Publishing worker",
};

function render(state) {
  if (!state) return;
  servicesElement.replaceChildren();
  for (const [key, label] of Object.entries(serviceLabels)) {
    const service = state.services[key] || { state: "stopped", message: "Not started" };
    const row = document.createElement("div");
    row.className = "service";
    row.dataset.state = service.state;
    const dot = document.createElement("span"); dot.className = "dot";
    const text = document.createElement("span");
    const title = document.createElement("strong"); title.textContent = label;
    const description = document.createElement("small"); description.textContent = service.message;
    text.append(title, description);
    const badge = document.createElement("span"); badge.className = "badge"; badge.textContent = service.state.replaceAll("_", " ");
    row.append(dot, text, badge); servicesElement.append(row);
  }
  const values = Object.values(state.services);
  const readyCount = values.filter((service) => service.state === "ready").length;
  progressElement.classList.toggle("working", state.phase === "starting");
  progressElement.style.width = `${Math.max(8, Math.round(readyCount / values.length * 100))}%`;
  const errors = values.filter((service) => service.state === "error").map((service) => service.message);
  errorsElement.hidden = !errors.length;
  errorsElement.textContent = errors.join("\n");
  openButton.disabled = !(state.services.backend?.state === "ready" && state.services.frontend?.state === "ready");
  document.querySelector("#heading").textContent = state.phase === "ready" ? "ReelAutomation is ready" : state.phase === "degraded" ? "Workspace started with a service issue" : state.phase === "stopped" ? "Services stopped" : "Starting ReelAutomation";
}

async function invoke(method, button) {
  button.disabled = true;
  try { render(await desktop[method]()); }
  catch (error) { errorsElement.hidden = false; errorsElement.textContent = error instanceof Error ? error.message : "The desktop service action failed."; }
  finally { button.disabled = false; }
}

document.querySelector("#start").addEventListener("click", (event) => void invoke("startAll", event.currentTarget));
document.querySelector("#restart").addEventListener("click", (event) => void invoke("restartAll", event.currentTarget));
document.querySelector("#stop").addEventListener("click", (event) => void invoke("stopAll", event.currentTarget));
openButton.addEventListener("click", (event) => void invoke("openDashboard", event.currentTarget));
document.querySelector("#minimize").addEventListener("click", () => void desktop.minimize());
desktop.onStatus(render);
desktop.getStatus().then(render).catch(() => undefined);
