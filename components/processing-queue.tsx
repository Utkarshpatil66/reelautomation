"use client";

import { useEffect, useMemo, useState } from "react";
import { AlertCircle, ArrowDownToLine, CheckCircle2, Clock3, Eye, Film, Inbox, LoaderCircle, RotateCw, Search, UploadCloud, Sparkles, Save, Send } from "lucide-react";
import type { AcquisitionStatus } from "@/lib/submissions";
import type { BrandTemplate } from "@/lib/branding";
import { editedVideoDownloadUrl, listBrandTemplates, previewReelTemplate } from "@/lib/api-client";
import { useSubmissions } from "@/components/submission-provider";
import { SourceIcon } from "@/components/dashboard-shell";

const statusClasses: Record<AcquisitionStatus, string> = {
  Pending: "border-slate-400/20 bg-slate-400/[.08] text-slate-300",
  Downloading: "border-blue-400/20 bg-blue-400/[.08] text-blue-300",
  Completed: "border-green-400/20 bg-green-400/[.08] text-green-300",
  Failed: "border-red-400/20 bg-red-400/[.08] text-red-300",
  "Manual Upload Required": "border-amber-400/20 bg-amber-400/[.08] text-amber-300",
};

function formatDate(value: string) {
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

export function ProcessingQueue() {
  const { submissions, loading, error: backendError, retrySubmission, uploadSubmission, analyzeSubmission, selectHeadline, renderSubmission, approveSubmission } = useSubmissions();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("All statuses");
  const [actionError, setActionError] = useState("");
  const [actionBusy, setActionBusy] = useState<string | null>(null);
  const [consentedIds, setConsentedIds] = useState<Set<string>>(() => new Set());
  const [headlineDrafts, setHeadlineDrafts] = useState<Record<string, string>>({});
  const [highlightDrafts, setHighlightDrafts] = useState<Record<string, string>>({});
  const [templates, setTemplates] = useState<BrandTemplate[]>([]);
  const [templateChoices, setTemplateChoices] = useState<Record<string, string>>({});
  const [previewUrls, setPreviewUrls] = useState<Record<string, string>>({});
  useEffect(() => { void listBrandTemplates().then(setTemplates).catch((error: unknown) => setActionError(error instanceof Error ? error.message : "Could not load branding templates.")); }, []);
  const filtered = useMemo(() => submissions.filter((item) => {
    const queryMatch = `${item.title} ${item.originalUrl} ${item.id} ${item.platform}`.toLowerCase().includes(search.toLowerCase());
    return queryMatch && (status === "All statuses" || item.acquisitionStatus === status);
  }), [submissions, search, status]);

  async function retry(id: string) {
    setActionError("");
    setActionBusy(id);
    try { await retrySubmission(id); }
    catch (error) { setActionError(error instanceof Error ? error.message : "Could not retry this reel."); }
    finally { setActionBusy(null); }
  }

  async function upload(id: string, file?: File) {
    if (!file) return;
    setActionError("");
    setActionBusy(id);
    try { await uploadSubmission(id, file); }
    catch (error) { setActionError(error instanceof Error ? error.message : "Could not upload this video."); }
    finally { setActionBusy(null); }
  }

  async function analyze(id: string, reanalyze = false) {
    setActionError("");
    if (reanalyze) setHeadlineDrafts((drafts) => { const next = { ...drafts }; delete next[id]; return next; });
    setActionBusy(id);
    try { await analyzeSubmission(id, reanalyze); }
    catch (error) { setActionError(error instanceof Error ? error.message : "Could not queue video analysis."); }
    finally { setActionBusy(null); }
  }

  async function saveHeadline(id: string, fallback: string, fallbackHighlight: string) {
    setActionError("");
    setActionBusy(id);
    try { await selectHeadline(id, headlineDrafts[id] ?? fallback, templateChoices[id] ?? templates.find((template) => template.is_default)?.id, highlightDrafts[id] ?? fallbackHighlight); }
    catch (error) { setActionError(error instanceof Error ? error.message : "Could not save this headline or queue its render."); }
    finally { setActionBusy(null); }
  }

  async function render(id: string) {
    setActionError(""); setActionBusy(id);
    try { await renderSubmission(id, templateChoices[id] ?? templates.find((template) => template.is_default)?.id); }
    catch (error) { setActionError(error instanceof Error ? error.message : "Could not queue the edited video render."); }
    finally { setActionBusy(null); }
  }

  async function approve(id: string) {
    setActionError(""); setActionBusy(id);
    try { await approveSubmission(id); }
    catch (error) { setActionError(error instanceof Error ? error.message : "Could not send this video for approval."); }
    finally { setActionBusy(null); }
  }

  async function preview(itemId: string, headline: string, template?: BrandTemplate, highlightedPhrase?: string) {
    if (!template) { setActionError("Choose a saved branding template first."); return; }
    setActionError(""); setActionBusy(itemId);
    try {
      const blob = await previewReelTemplate(itemId, template.id, headline, template, highlightedPhrase);
      const url = URL.createObjectURL(blob);
      setPreviewUrls((current) => { if (current[itemId]) URL.revokeObjectURL(current[itemId]); return { ...current, [itemId]: url }; });
    } catch (error) { setActionError(error instanceof Error ? error.message : "Could not preview this template."); }
    finally { setActionBusy(null); }
  }

  return <div>
    <div className="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><div className="mb-2 text-xs text-[#9299A8]">Workspace <span className="px-1">/</span> Processing Queue</div><h2 className="text-2xl font-semibold tracking-tight sm:text-[28px]">Processing Queue</h2><p className="mt-2 text-sm text-[#9299A8]">Track each submission as it moves through video acquisition.</p></div><div className="rounded-lg border border-[#252B36] bg-[#151922] px-3 py-2 text-xs text-[#9299A8]"><span className="font-semibold text-white">{submissions.length}</span> submissions</div></div>
    <section className="overflow-hidden rounded-xl border border-[#252B36] bg-[#151922]">
      {(backendError || actionError) && <p role="alert" className="border-b border-red-400/20 bg-red-400/[.05] px-5 py-3 text-xs text-red-300">{actionError || backendError}</p>}
      <div className="flex flex-col gap-3 border-b border-[#252B36] p-4 sm:flex-row sm:items-center sm:justify-between sm:px-5"><div><h3 className="text-sm font-semibold">All submissions</h3><p className="mt-1 text-[11px] text-[#9299A8]">Download states and byte progress refresh automatically.</p></div><div className="flex flex-col gap-2 min-[480px]:flex-row"><label className="flex h-9 items-center gap-2 rounded-lg border border-[#303744] bg-[#10131A] px-3 text-[#778091]"><Search size={14} /><input aria-label="Search queue" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search queue..." className="min-w-0 bg-transparent text-xs text-white outline-none placeholder:text-[#707888]" /></label><select aria-label="Filter by status" value={status} onChange={(event) => setStatus(event.target.value)} className="h-9 rounded-lg border border-[#303744] bg-[#10131A] px-3 text-xs text-[#C6CBD5] outline-none focus:border-[#477BFF]"><option>All statuses</option>{["Pending", "Downloading", "Completed", "Failed", "Manual Upload Required"].map((item) => <option key={item}>{item}</option>)}</select></div></div>
      {loading ? <div className="p-12 text-center text-xs text-[#9299A8]">Loading queue…</div> : filtered.length === 0 ? <div className="p-12 text-center"><div className="mx-auto mb-3 grid size-11 place-items-center rounded-xl border border-[#252B36] bg-[#10131A] text-[#778091]"><Inbox size={19} /></div><h4 className="text-sm font-medium">{submissions.length === 0 ? "Your queue is clear" : "No matching submissions"}</h4><p className="mx-auto mt-1 max-w-sm text-xs leading-5 text-[#9299A8]">{submissions.length === 0 ? "Add a supported video URL to start acquisition." : "Try another search or choose a different status filter."}</p></div> : <div className="divide-y divide-[#252B36]">{filtered.map((item) => {
        const failed = item.acquisitionStatus === "Failed";
        const manual = item.acquisitionStatus === "Manual Upload Required";
        const completed = item.acquisitionStatus === "Completed";
        const busy = actionBusy === item.id;
        const consentRequired = !item.downloadAuthorized;
        const canProcess = !consentRequired || consentedIds.has(item.id);
        const StatusIcon = failed || manual ? AlertCircle : completed ? CheckCircle2 : item.acquisitionStatus === "Pending" ? Clock3 : LoaderCircle;
        const progressKnown = typeof item.downloadProgress === "number" && Number.isFinite(item.downloadProgress) && item.downloadProgress >= 0;
        const progress = progressKnown ? Math.min(100, Math.round(item.downloadProgress!)) : null;
        const analysisBusy = item.analysisStatus === "Analysis Queued" || item.analysisStatus === "Analyzing";
        const analysisDone = item.analysisStatus === "Analysis Completed";
        const headlineDraft = headlineDrafts[item.id] ?? item.selectedHeadline ?? item.recommendedHeadline ?? "";
        const highlightDraft = highlightDrafts[item.id] ?? item.highlightedPhrase ?? "";
        const chosenTemplate = templates.find((template) => template.id === (templateChoices[item.id] ?? item.selectedTemplateId)) ?? templates.find((template) => template.is_default);
        const isRendering = item.editingStatus === "Rendering" || item.editingStatus === "Rendering Queued";
        const renderComplete = item.editingStatus === "Rendering Completed" && Boolean(item.editedVideoUrl);
        return <article key={item.id} className="px-4 py-4 sm:px-5"><div className="flex flex-col gap-3 sm:flex-row sm:items-start"><span className="grid size-9 shrink-0 place-items-center rounded-lg border border-[#252B36] bg-[#10131A] text-[#AAB1BE]"><SourceIcon source={item.platform} /></span><div className="min-w-0 flex-1"><p className="break-all text-xs font-medium leading-5 text-[#E8EAF0] sm:truncate">{item.title}</p><div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-[#747D8D]"><span className="inline-flex items-center gap-1"><SourceIcon source={item.platform} />{item.platform}</span><span>{formatDate(item.submittedAt)}</span><span className="font-mono">{item.id}</span></div></div><div className="flex flex-wrap items-center justify-between gap-2 sm:justify-end"><span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-medium ${statusClasses[item.acquisitionStatus]}`}><StatusIcon size={12} className={item.acquisitionStatus === "Downloading" ? "animate-spin" : ""} />{item.acquisitionStatus}</span>{(failed || manual) && <button disabled={busy || !canProcess} onClick={() => void retry(item.id)} className="inline-flex items-center gap-1.5 rounded-md border border-[#303744] px-2.5 py-1.5 text-[10px] font-medium text-[#C6CBD5] hover:border-[#477BFF] hover:text-white disabled:opacity-50"><RotateCw size={12} />Retry</button>}{(failed || manual) && <label className={`inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-[#303744] px-2.5 py-1.5 text-[10px] font-medium text-[#C6CBD5] hover:border-[#477BFF] hover:text-white ${busy || !canProcess ? "pointer-events-none opacity-50" : ""}`}><UploadCloud size={12} />Upload video<input type="file" accept="video/mp4,video/quicktime,video/webm,video/x-matroska,video/x-msvideo,.m4v" className="sr-only" disabled={busy || !canProcess} onChange={(event) => { void upload(item.id, event.target.files?.[0]); event.target.value = ""; }} /></label>}</div></div>
          {consentRequired && (failed || manual) && <label className="ml-0 mt-2 flex cursor-pointer items-start gap-2 text-[10px] leading-4 text-[#9299A8] sm:ml-12"><input type="checkbox" checked={consentedIds.has(item.id)} onChange={(event) => setConsentedIds((current) => { const next = new Set(current); if (event.target.checked) next.add(item.id); else next.delete(item.id); return next; })} className="mt-0.5 accent-[#477BFF]" />I own this video or have permission to download and use it.</label>}
          {item.errorMessage && <p className="ml-0 mt-2 text-[11px] text-red-300 sm:ml-12">{item.errorMessage}</p>}
          {completed && item.videoUrl && <div className="ml-0 mt-3 flex items-center gap-3 sm:ml-12"><Film size={16} className="text-green-300" /><video className="max-h-72 w-full rounded-lg border border-[#252B36] bg-black sm:max-w-sm" controls preload="metadata" src={item.videoUrl}><track kind="captions" /></video></div>}
          <div className="ml-0 mt-3 sm:ml-12"><div className="mb-1.5 flex items-center justify-between text-[9px] text-[#747D8D]"><span>{item.acquisitionStatus === "Pending" ? "Waiting to start" : completed ? "Ready for AI Analysis" : failed ? "Acquisition failed" : manual ? "Upload a video file to continue" : "Downloading video"}</span><span>{failed || manual ? "—" : progressKnown ? `${progress}%` : "Progress unavailable"}</span></div><div className="relative h-1.5 overflow-hidden rounded-full bg-[#252B36]">{!failed && !manual && (progressKnown ? <div className={`h-full rounded-full transition-[width] duration-300 ${completed ? "bg-green-500" : "bg-[#477BFF]"}`} style={{ width: `${completed ? 100 : progress}%` }} /> : <div className="absolute inset-y-0 w-1/3 animate-[queue-indeterminate_1.5s_ease-in-out_infinite] rounded-full bg-[#477BFF]" />)}</div></div>
          {completed && <section className="ml-0 mt-5 rounded-lg border border-[#252B36] bg-[#10131A] p-4 sm:ml-12 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-3"><div><div className="flex items-center gap-2 text-xs font-semibold"><Sparkles size={14} className="text-[#8DABFF]" />AI video analysis</div><p className="mt-1 text-[10px] text-[#9299A8]">{item.analysisStatus}</p></div><div className="flex gap-2">{item.analysisStatus === "Not Started" && <button disabled={busy} onClick={() => void analyze(item.id)} className="rounded-md bg-[#477BFF] px-3 py-2 text-[10px] font-semibold text-white disabled:opacity-50">Analyze video</button>}{item.analysisStatus === "Analysis Failed" && <button disabled={busy} onClick={() => void analyze(item.id)} className="inline-flex items-center gap-1.5 rounded-md border border-[#303744] px-3 py-2 text-[10px] font-semibold text-[#D8DCE5] disabled:opacity-50"><RotateCw size={12} />Retry analysis</button>}{analysisDone && <button disabled={busy} onClick={() => void analyze(item.id, true)} className="inline-flex items-center gap-1.5 rounded-md border border-[#303744] px-3 py-2 text-[10px] font-semibold text-[#D8DCE5] disabled:opacity-50"><RotateCw size={12} />New suggestions</button>}</div></div>
            {analysisBusy && <p className="mt-4 flex items-center gap-2 text-xs text-[#9AB4FF]"><LoaderCircle size={14} className="animate-spin" />Analyzing representative frames…</p>}
            {item.analysisError && <p role="alert" className="mt-3 text-xs text-red-300">{item.analysisError}</p>}
            {analysisDone && <div className="mt-4 space-y-4">
              <p className="text-xs leading-5 text-[#C6CBD5]">{item.videoSummary}</p>
              <dl className="grid gap-3 text-xs sm:grid-cols-2"><div><dt className="text-[10px] uppercase tracking-wider text-[#747D8D]">Main subject</dt><dd className="mt-1 text-[#E6E9F0]">{item.mainSubject}</dd></div><div><dt className="text-[10px] uppercase tracking-wider text-[#747D8D]">Main activity</dt><dd className="mt-1 text-[#E6E9F0]">{item.mainActivity}</dd></div><div><dt className="text-[10px] uppercase tracking-wider text-[#747D8D]">Setting · Mood</dt><dd className="mt-1 text-[#E6E9F0]">{item.visualSetting} · {item.mood}</dd></div><div><dt className="text-[10px] uppercase tracking-wider text-[#747D8D]">Observations</dt><dd className="mt-1 text-[#E6E9F0]">{item.keyObservations.join(" · ")}</dd></div></dl>
              {item.uncertainties.length > 0 && <p className="text-[10px] text-[#9299A8]">Unclear from frames: {item.uncertainties.join(" · ")}</p>}
              <div><h4 className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[#9299A8]">Headline options</h4><div className="space-y-2">{item.headlineOptions.map((option) => <label key={option.style} className={`flex cursor-pointer items-start gap-2.5 rounded-md border px-3 py-2.5 ${headlineDraft === option.text ? "border-[#477BFF]/50 bg-[#477BFF]/[.07]" : "border-[#252B36] bg-[#151922]"}`}><input type="radio" name={`headline-${item.id}`} checked={headlineDraft === option.text} onChange={() => setHeadlineDrafts((drafts) => ({ ...drafts, [item.id]: option.text }))} className="mt-0.5 accent-[#477BFF]" /><span className="min-w-0 flex-1"><span className="block text-xs font-medium text-[#E8EAF0]">{option.text}{option.text === item.recommendedHeadline && <span className="ml-2 rounded bg-green-400/10 px-1.5 py-0.5 text-[9px] text-green-300">Recommended</span>}</span><span className="mt-1 block text-[10px] capitalize text-[#8DABFF]">{option.style}</span><span className="mt-1 block text-[10px] leading-4 text-[#9299A8]">{option.reason}</span></span></label>)}</div></div>
              <div className="rounded-md border border-[#252B36] bg-[#10131A] p-3"><div className="flex flex-col gap-2 sm:flex-row sm:items-end"><label className="flex-1 text-[10px] font-medium text-[#9299A8]">Branding template<select className="mt-1 h-9 w-full rounded-md border border-[#303744] bg-[#151922] px-2.5 text-xs text-white outline-none focus:border-[#477BFF]" value={chosenTemplate?.id ?? ""} onChange={(event) => setTemplateChoices((current) => ({ ...current, [item.id]: event.target.value }))}><option value="">Choose template</option>{templates.map((template) => <option key={template.id} value={template.id}>{template.name}{template.is_default ? " · Default" : ""}</option>)}</select></label><button disabled={busy || !headlineDraft.trim() || !chosenTemplate} onClick={() => void preview(item.id, headlineDraft, chosenTemplate, highlightDraft)} className="inline-flex h-9 items-center justify-center gap-1.5 rounded-md border border-[#303744] px-3 text-[10px] font-semibold text-[#D8DCE5] hover:border-[#477BFF] disabled:opacity-50"><Eye size={12} />Preview Template</button></div>{previewUrls[item.id] && <img src={previewUrls[item.id]} alt="Headline, logo, and username preview on a frame from this video" className="mx-auto mt-3 max-h-80 rounded-md border border-[#303744] object-contain" />}</div>
              <div><label htmlFor={`headline-edit-${item.id}`} className="mb-1.5 block text-[10px] font-medium text-[#9299A8]">Edit selected headline</label><div className="flex flex-col gap-2 sm:flex-row"><input id={`headline-edit-${item.id}`} value={headlineDraft} onChange={(event) => setHeadlineDrafts((drafts) => ({ ...drafts, [item.id]: event.target.value }))} maxLength={300} className="min-w-0 flex-1 rounded-md border border-[#303744] bg-[#151922] px-3 py-2 text-xs text-white outline-none focus:border-[#477BFF]" /><button disabled={busy || !headlineDraft.trim() || !chosenTemplate} onClick={() => void saveHeadline(item.id, headlineDraft, highlightDraft)} className="inline-flex items-center justify-center gap-1.5 rounded-md bg-[#477BFF] px-3 py-2 text-[10px] font-semibold text-white disabled:opacity-50"><Save size={12} />{busy ? "Saving…" : "Save & render"}</button></div><label className="mt-3 block text-[10px] font-medium text-[#9299A8]">Cyan bold phrase (must appear in headline)<input value={highlightDraft} onChange={(event) => setHighlightDrafts((drafts) => ({ ...drafts, [item.id]: event.target.value }))} maxLength={100} className="mt-1 h-9 w-full rounded-md border border-[#303744] bg-[#151922] px-3 text-xs text-white outline-none focus:border-[#477BFF]" /></label>{item.selectedHeadline && <p className="mt-2 text-[10px] text-green-300">Saved: {item.selectedHeadline}</p>}<p className="mt-2 text-[10px] text-[#747D8D]">Recommendation: {item.recommendedHeadline} — {item.recommendationReason}</p></div>
              <div className="rounded-md border border-[#252B36] bg-[#10131A] p-3"><div className="flex flex-wrap items-center justify-between gap-3"><div><h4 className="text-xs font-semibold">Video editing</h4><p className="mt-1 text-[10px] text-[#9299A8]">{item.editingStatus}{item.editingStatus === "Rendering Completed" && item.editedAt ? ` · ${formatDate(item.editedAt)}` : ""}</p></div><div className="flex flex-wrap gap-2">{!isRendering && <button disabled={busy || !item.selectedHeadline || !chosenTemplate} onClick={() => void render(item.id)} className="inline-flex items-center gap-1.5 rounded-md border border-[#303744] px-3 py-2 text-[10px] font-semibold text-[#D8DCE5] hover:border-[#477BFF] disabled:opacity-50"><RotateCw size={12} />{renderComplete ? "Regenerate edited video" : item.editingStatus === "Rendering Failed" ? "Retry render" : "Generate edited video"}</button>}{renderComplete && item.status !== "Ready for Approval" && <button disabled={busy} onClick={() => void approve(item.id)} className="inline-flex items-center gap-1.5 rounded-md bg-green-600 px-3 py-2 text-[10px] font-semibold text-white hover:bg-green-500 disabled:opacity-50"><Send size={12} />Send to Approval Centre</button>}</div></div>
                {isRendering && <div className="mt-3"><p className="mb-1.5 flex items-center gap-2 text-[10px] text-[#9AB4FF]"><LoaderCircle size={12} className="animate-spin" />Rendering branded MP4… {Math.round(item.editingProgress)}%</p><div className="h-1.5 overflow-hidden rounded-full bg-[#252B36]"><div className="h-full rounded-full bg-[#477BFF] transition-[width]" style={{ width: `${Math.min(100, Math.max(2, item.editingProgress))}%` }} /></div></div>}
                {item.editingError && <p role="alert" className="mt-3 text-[10px] text-red-300">{item.editingError}</p>}
                {renderComplete && <div className="mt-4 grid gap-3 lg:grid-cols-2"><div><p className="mb-1.5 text-[10px] text-[#9299A8]">Original video</p><video className="max-h-80 w-full rounded-md border border-[#252B36] bg-black" controls preload="metadata" src={item.videoUrl ?? undefined}><track kind="captions" /></video></div><div><p className="mb-1.5 text-[10px] text-[#8DABFF]">Branded render</p><video className="max-h-80 w-full rounded-md border border-[#477BFF]/30 bg-black" controls preload="metadata" src={item.editedVideoUrl ?? undefined}><track kind="captions" /></video><a href={editedVideoDownloadUrl(item.id)} className="mt-2 inline-flex items-center gap-1.5 rounded-md border border-[#303744] px-2.5 py-1.5 text-[10px] text-[#D8DCE5] hover:border-[#477BFF]"><ArrowDownToLine size={12} />Download edited video</a>{item.status === "Ready for Approval" && <p className="mt-2 inline-flex items-center gap-1.5 text-[10px] text-green-300"><CheckCircle2 size={12} />Sent to Approval Centre</p>}</div></div>}
              </div>
            </div>}
            {item.analysisStatus === "Analysis Failed" && <div className="mt-4 rounded-lg border border-amber-300/20 bg-amber-300/[.04] p-4">
              <div className="flex items-start gap-2"><AlertCircle size={14} className="mt-0.5 shrink-0 text-amber-300" /><div><h4 className="text-xs font-semibold text-amber-100">Manual headline fallback</h4><p className="mt-1 text-[10px] leading-4 text-[#B6BDCA]">AI analysis did not complete. Review any recovered suggestion or enter your own headline to continue.</p></div></div>
              {item.headlineOptions.length > 0 && <div className="mt-3 space-y-2"><p className="text-[10px] font-medium text-[#9299A8]">Recovered from the AI response</p>{item.headlineOptions.map((option, index) => <label key={`${item.id}-${option.style}-${index}`} className={`flex cursor-pointer items-start gap-2.5 rounded-md border px-3 py-2.5 ${headlineDraft === option.text ? "border-[#477BFF]/50 bg-[#477BFF]/[.07]" : "border-[#252B36] bg-[#151922]"}`}><input type="radio" name={`recovered-headline-${item.id}`} checked={headlineDraft === option.text} onChange={() => setHeadlineDrafts((drafts) => ({ ...drafts, [item.id]: option.text }))} className="mt-0.5 accent-[#477BFF]" /><span className="min-w-0 flex-1"><span className="block text-xs font-medium text-[#E8EAF0]">{option.text}</span><span className="mt-1 block text-[10px] capitalize text-[#8DABFF]">{option.style}</span></span></label>)}</div>}
              <label className="mt-3 block text-[10px] font-medium text-[#9299A8]">Your headline<input value={headlineDraft} onChange={(event) => setHeadlineDrafts((drafts) => ({ ...drafts, [item.id]: event.target.value }))} maxLength={180} placeholder="Write a headline based on the video…" className="mt-1.5 h-10 w-full rounded-md border border-[#303744] bg-[#151922] px-3 text-xs text-white outline-none focus:border-[#477BFF]" /></label>
              <label className="mt-3 block text-[10px] font-medium text-[#9299A8]">Branding template<select className="mt-1.5 h-10 w-full rounded-md border border-[#303744] bg-[#151922] px-3 text-xs text-white outline-none focus:border-[#477BFF]" value={chosenTemplate?.id ?? ""} onChange={(event) => setTemplateChoices((current) => ({ ...current, [item.id]: event.target.value }))}><option value="">Choose template</option>{templates.map((template) => <option key={template.id} value={template.id}>{template.name}{template.is_default ? " · Default" : ""}</option>)}</select></label>
              <button disabled={busy || !headlineDraft.trim() || !chosenTemplate} onClick={() => void saveHeadline(item.id, headlineDraft, highlightDraft)} className="mt-3 inline-flex min-h-9 items-center justify-center gap-1.5 rounded-md bg-[#477BFF] px-3 py-2 text-[10px] font-semibold text-white disabled:opacity-50"><Save size={12} />{busy ? "Saving…" : "Save headline & render"}</button>
              {item.editingStatus === "Rendering Queued" || item.editingStatus === "Rendering" ? <p className="mt-3 flex items-center gap-2 text-[10px] text-[#9AB4FF]"><LoaderCircle size={12} className="animate-spin" />Rendering with your headline…</p> : null}
              {renderComplete && item.editedVideoUrl && <div className="mt-3"><p className="mb-2 text-[10px] text-green-300">Render complete · available in Approval Centre</p><video className="max-h-80 w-full rounded-md border border-[#477BFF]/30 bg-black" controls preload="metadata" src={item.editedVideoUrl}><track kind="captions" /></video></div>}
            </div>}
          </section>}
        </article>;
      })}</div>}
      {filtered.length > 0 && <div className="border-t border-[#252B36] px-5 py-3 text-[10px] text-[#747D8D]">Showing {filtered.length} of {submissions.length} submissions</div>}
    </section>
  </div>;
}
