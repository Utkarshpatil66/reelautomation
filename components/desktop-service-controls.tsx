"use client";

import { useEffect, useState } from "react";
import { CircleAlert, CircleCheck, LoaderCircle, Play, RotateCw, Square } from "lucide-react";
import type { DesktopStartupState } from "@/lib/desktop";

const labels: Record<string, string> = {
  ollama: "Ollama",
  model: "AI model",
  backend: "FastAPI",
  frontend: "Dashboard",
  publishingWorker: "Publishing worker",
};

export function DesktopServiceControls() {
  const [desktop, setDesktop] = useState(false);
  const [status, setStatus] = useState<DesktopStartupState | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const bridge = window.reelAutomationDesktop;
    if (!bridge) return;
    let active = true;
    const unsubscribe = bridge.onStatus((latest) => {
      if (active) { setDesktop(true); setStatus(latest); }
    });
    void bridge.getStatus().then((latest) => {
      if (active) { setDesktop(true); setStatus(latest); }
    }).catch(() => undefined);
    return () => { active = false; unsubscribe(); };
  }, []);

  async function run(action: "startAll" | "restartAll" | "stopAll") {
    const bridge = window.reelAutomationDesktop;
    if (!bridge || busy) return;
    setBusy(action); setError("");
    try { setStatus(await bridge[action]()); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Could not control local services."); }
    finally { setBusy(null); }
  }

  if (!desktop) return null;

  return <section className="mb-5 rounded-xl border border-[#252B36] bg-[#151922] p-5 sm:p-7">
    <div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="text-sm font-semibold">Desktop services</h3><p className="mt-1 text-xs leading-5 text-[#9299A8]">Startup is automatic. Use these controls if a local service needs recovery.</p></div><span className={`rounded-full border px-2.5 py-1 text-[9px] font-medium uppercase tracking-wide ${status?.phase === "ready" ? "border-green-400/20 bg-green-400/[.06] text-green-300" : status?.phase === "degraded" ? "border-amber-300/20 bg-amber-300/[.06] text-amber-200" : "border-[#303744] text-[#9299A8]"}`}>{status?.phase ?? "checking"}</span></div>
    <div className="mt-4 grid gap-2 sm:grid-cols-2">{Object.entries(labels).map(([key, label]) => {
      const service = status?.services[key];
      return <div key={key} className="flex items-start gap-2.5 rounded-lg border border-[#252B36] bg-[#10131A] p-3"><span className="mt-0.5">{service?.state === "ready" ? <CircleCheck size={14} className="text-green-400" /> : service?.state === "error" ? <CircleAlert size={14} className="text-amber-300" /> : service?.state === "starting" ? <LoaderCircle size={14} className="animate-spin text-[#8DABFF]" /> : <span className="block size-3.5 rounded-full border border-[#555E6D]" />}</span><div className="min-w-0"><p className="text-[10px] font-semibold">{label}</p><p className="mt-0.5 text-[10px] leading-4 text-[#9299A8]">{service?.message ?? "Waiting for startup status…"}</p></div></div>;
    })}</div>
    {error && <p role="alert" className="mt-3 rounded-lg border border-red-400/20 bg-red-400/[.05] p-3 text-xs text-red-300">{error}</p>}
    <div className="mt-4 flex flex-wrap gap-2"><button disabled={busy !== null} onClick={() => void run("startAll")} className="inline-flex h-9 items-center gap-1.5 rounded-md bg-[#477BFF] px-3 text-[11px] font-semibold text-white hover:bg-[#5B89FF] disabled:opacity-50">{busy === "startAll" ? <LoaderCircle size={13} className="animate-spin" /> : <Play size={13} />}Start All</button><button disabled={busy !== null} onClick={() => void run("restartAll")} className="inline-flex h-9 items-center gap-1.5 rounded-md border border-[#303744] px-3 text-[11px] font-semibold text-[#D8DCE5] hover:border-[#477BFF] disabled:opacity-50">{busy === "restartAll" ? <LoaderCircle size={13} className="animate-spin" /> : <RotateCw size={13} />}Restart All</button><button disabled={busy !== null} onClick={() => void run("stopAll")} className="inline-flex h-9 items-center gap-1.5 rounded-md border border-red-400/20 px-3 text-[11px] font-semibold text-red-300 hover:bg-red-400/[.06] disabled:opacity-50">{busy === "stopAll" ? <LoaderCircle size={13} className="animate-spin" /> : <Square size={12} />}Stop All</button></div>
  </section>;
}
