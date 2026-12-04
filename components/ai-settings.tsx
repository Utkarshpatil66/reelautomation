"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, CircleAlert, LoaderCircle, Sparkles } from "lucide-react";
import { getAIProviderStatus, type AIProviderStatus } from "@/lib/api-client";
import { TemplateEditor } from "@/components/template-editor";
import { InstagramConnection } from "@/components/instagram-connection";
import { DesktopServiceControls } from "@/components/desktop-service-controls";
import { StorageManager } from "@/components/storage-manager";

export function AISettings() {
  const [status, setStatus] = useState<AIProviderStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try { const result = await getAIProviderStatus(); if (active) { setStatus(result); setError(null); } }
      catch (reason) { if (active) setError(reason instanceof Error ? reason.message : "Could not check Ollama status."); }
    };
    void refresh();
    const timer = window.setInterval(() => void refresh(), 15000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  const connected = status?.connected && status.model_available;
  return <div className="mx-auto max-w-3xl">
    <div className="mb-7"><div className="mb-2 text-xs text-[#9299A8]">Workspace / Settings</div><h2 className="text-2xl font-semibold tracking-tight sm:text-[28px]">AI configuration</h2><p className="mt-2 text-sm text-[#9299A8]">Local video analysis runs through Ollama. No cloud provider is used.</p></div>
    <DesktopServiceControls />
    <StorageManager />
    <section className="rounded-xl border border-[#252B36] bg-[#151922] p-5 sm:p-7">
      <div className="flex items-start gap-3"><span className="grid size-10 shrink-0 place-items-center rounded-xl bg-[#477BFF]/15 text-[#8DABFF]"><Sparkles size={19} /></span><div><h3 className="text-sm font-semibold">Vision model</h3><p className="mt-1 text-xs leading-5 text-[#9299A8]">The selected local vision-language model reviews representative video frames and proposes headlines grounded in what it sees.</p></div></div>
      <div className="mt-6 grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-[#252B36] bg-[#10131A] p-4"><div className="text-[10px] uppercase tracking-wider text-[#747D8D]">AI provider</div><div className="mt-1.5 text-sm font-medium">Ollama</div></div>
        <div className="rounded-lg border border-[#252B36] bg-[#10131A] p-4"><div className="text-[10px] uppercase tracking-wider text-[#747D8D]">Configured model</div><div className="mt-1.5 text-sm font-medium">{status?.model ?? "Checking…"}</div></div>
      </div>
      <div className="mt-3 rounded-lg border border-[#252B36] bg-[#10131A] p-4">
        <div className="text-[10px] uppercase tracking-wider text-[#747D8D]">Connection and model availability</div>
        <div className="mt-2 flex items-center gap-2 text-xs">
          {!status && !error ? <><LoaderCircle size={14} className="animate-spin text-[#8DABFF]" />Checking local Ollama…</> : connected ? <><CheckCircle2 size={14} className="text-green-400" />Connected · model available</> : <><CircleAlert size={14} className="text-amber-400" />{status?.error ?? error}</>}
        </div>
        {status && <div className="mt-2 text-[10px] text-[#747D8D]">Ollama installed: {status.installed ? "Yes" : "Not detected on PATH"} · Service: {status.connected ? "Running" : "Unavailable"} · Model: {status.model_available ? "Available" : "Missing"}</div>}
        {error && <p role="alert" className="mt-2 text-[11px] text-red-300">{error}</p>}
      </div>
    </section>
    <section className="mt-5 rounded-xl border border-[#252B36] bg-[#151922] p-5 sm:p-7">
      <h3 className="text-sm font-semibold">Install Ollama and a vision model</h3>
      <ol className="mt-4 space-y-3 text-xs leading-5 text-[#9299A8]">
        <li><span className="mr-2 font-semibold text-white">1.</span>Install Ollama for Windows from <a className="text-[#9AB4FF] underline underline-offset-2" href="https://ollama.com/download/windows" target="_blank" rel="noreferrer">ollama.com/download/windows</a>, then open a new terminal.</li>
        <li><span className="mr-2 font-semibold text-white">2.</span>Download the configured vision model. In PowerShell, run:</li>
      </ol>
      <pre className="mt-2 overflow-x-auto rounded-lg border border-[#252B36] bg-[#0B0D12] p-3 text-[11px] text-[#D9E0EC]">ollama pull {status?.model ?? "llava"}</pre>
      <ol start={3} className="mt-3 space-y-3 text-xs leading-5 text-[#9299A8]"><li><span className="mr-2 font-semibold text-white">3.</span>Make sure Ollama is running, then restart FastAPI. The default service address is <code className="text-[#D9E0EC]">http://localhost:11434</code>.</li><li><span className="mr-2 font-semibold text-white">4.</span>Optional backend settings in <code className="text-[#D9E0EC]">backend/.env</code>: <code className="text-[#D9E0EC]">OLLAMA_BASE_URL</code>, <code className="text-[#D9E0EC]">OLLAMA_VISION_MODEL</code>, and <code className="text-[#D9E0EC]">OLLAMA_TIMEOUT_SECONDS</code>.</li></ol>
    </section>
    <InstagramConnection />
    <TemplateEditor />
  </div>;
}
