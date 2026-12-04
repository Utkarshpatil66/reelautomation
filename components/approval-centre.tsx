"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { AlertCircle, ArrowDownToLine, ArrowLeft, ArrowRight, Check, CheckCircle2, Clock3, Inbox, LoaderCircle, RotateCcw, ShieldCheck, X } from "lucide-react";
import { useSubmissions } from "@/components/submission-provider";
import { PublishingScheduler } from "@/components/publishing";
import { editedVideoDownloadUrl, listBrandTemplates } from "@/lib/api-client";
import type { BrandTemplate } from "@/lib/branding";

function formatDate(value: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function durationLabel(seconds: number) {
  if (!Number.isFinite(seconds) || seconds <= 0) return "—";
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

function isTypingTarget(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || Boolean(target.closest("input, textarea, select, [contenteditable='true']"));
}

type Decision = { id: string; title: string; kind: "approved" | "rejected" };

export function ApprovalCentre() {
  const { submissions, loading, error: backendError, approveForReview, rejectForReview, restoreForReview } = useSubmissions();
  const pending = useMemo(() => submissions.filter((item) => item.approvalStatus === "pending" && item.editingStatus === "Rendering Completed" && item.editedVideoUrl), [submissions]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [templates, setTemplates] = useState<BrandTemplate[]>([]);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [lastDecision, setLastDecision] = useState<Decision | null>(null);
  const [rejectOpen, setRejectOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [mediaInfo, setMediaInfo] = useState<Record<string, { duration: number; width: number; height: number }>>({});
  const player = useRef<HTMLVideoElement>(null);
  const foundIndex = pending.findIndex((item) => item.id === selectedId);
  const currentIndex = foundIndex >= 0 ? foundIndex : pending.length ? 0 : -1;
  const current = currentIndex >= 0 ? pending[currentIndex] : null;

  useEffect(() => {
    let active = true;
    void listBrandTemplates().then((items) => { if (active) setTemplates(items); }).catch(() => undefined);
    return () => { active = false; };
  }, []);

  const moveToNext = useCallback((id: string) => {
    const index = pending.findIndex((item) => item.id === id);
    setSelectedId(pending[index + 1]?.id ?? pending.find((item) => item.id !== id)?.id ?? null);
  }, [pending]);

  const approve = useCallback(async () => {
    if (!current || actionBusy) return;
    setError(""); setNotice(""); setActionBusy(true);
    try {
      await approveForReview(current.id);
      setLastDecision({ id: current.id, title: current.title, kind: "approved" });
      setNotice(`${current.title} approved and saved locally.`);
      moveToNext(current.id);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not approve this reel."); }
    finally { setActionBusy(false); }
  }, [current, actionBusy, approveForReview, moveToNext]);

  const reject = useCallback(async () => {
    if (!current || actionBusy) return;
    setError(""); setNotice(""); setActionBusy(true);
    try {
      await rejectForReview(current.id, reason);
      setLastDecision({ id: current.id, title: current.title, kind: "rejected" });
      setNotice(`${current.title} rejected.`);
      setRejectOpen(false); setReason("");
      moveToNext(current.id);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not reject this reel."); }
    finally { setActionBusy(false); }
  }, [current, actionBusy, reason, rejectForReview, moveToNext]);

  async function undo() {
    if (!lastDecision || actionBusy) return;
    setError(""); setNotice(""); setActionBusy(true);
    try {
      await restoreForReview(lastDecision.id);
      setSelectedId(lastDecision.id);
      setNotice(`Decision undone. ${lastDecision.title} is back in pending review.`);
      setLastDecision(null);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not undo the last decision."); }
    finally { setActionBusy(false); }
  }

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (isTypingTarget(event.target) || rejectOpen || actionBusy || !current) return;
      if (event.key === "ArrowRight") { event.preventDefault(); void approve(); }
      else if (event.key === "ArrowLeft") { event.preventDefault(); setRejectOpen(true); }
      else if (event.code === "Space") {
        if (event.target instanceof HTMLElement && event.target.closest("button, a, [role='button']")) return;
        event.preventDefault();
        const video = player.current;
        if (!video) return;
        if (video.paused) void video.play().catch(() => undefined); else video.pause();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [approve, actionBusy, current, rejectOpen]);

  const templateName = current?.selectedTemplateId ? templates.find((template) => template.id === current.selectedTemplateId)?.name ?? current.selectedTemplateId : "—";
  const dimensions = current ? mediaInfo[current.id] : undefined;

  return <div>
    <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div><div className="mb-2 text-xs text-[#9299A8]">Workspace / Approval Centre</div><h2 className="text-2xl font-semibold tracking-tight sm:text-[28px]">Approval Centre</h2><p className="mt-2 text-sm text-[#9299A8]">Review each finished branded reel before it leaves your workspace.</p></div>
      <div className="flex items-center gap-2"><span className="inline-flex items-center gap-2 rounded-lg border border-[#252B36] bg-[#151922] px-3 py-2 text-xs text-[#9299A8]"><Clock3 size={14} className="text-amber-300" /><strong className="text-white">{loading ? "—" : pending.length}</strong> pending</span><span className="rounded-lg border border-[#252B36] bg-[#151922] px-3 py-2 text-xs text-[#9299A8]"><strong className="text-white">{submissions.filter((item) => item.approvalStatus === "approved").length}</strong> approved</span></div>
    </div>

    {(backendError || error) && <p role="alert" className="mb-4 flex items-start gap-2 rounded-lg border border-red-400/20 bg-red-400/[.05] px-4 py-3 text-xs text-red-300"><AlertCircle size={14} className="mt-0.5 shrink-0" />{error || backendError}</p>}
    {notice && <div role="status" className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-green-400/20 bg-green-400/[.06] px-4 py-3 text-xs text-green-300"><span className="flex items-center gap-2"><CheckCircle2 size={14} />{notice}</span>{lastDecision && <button disabled={actionBusy} onClick={() => void undo()} className="inline-flex items-center gap-1.5 rounded-md border border-green-400/20 px-2.5 py-1.5 font-semibold hover:bg-green-400/10 disabled:opacity-50"><RotateCcw size={12} />Undo</button>}</div>}

    {loading ? <div className="rounded-xl border border-[#252B36] bg-[#151922] p-14 text-center text-sm text-[#9299A8]"><LoaderCircle size={18} className="mr-2 inline animate-spin" />Loading rendered reels…</div> : !current ? <div className="rounded-xl border border-[#252B36] bg-[#151922] p-12 text-center"><span className="mx-auto grid size-12 place-items-center rounded-xl border border-[#252B36] bg-[#10131A] text-[#778091]"><Inbox size={20} /></span><h3 className="mt-4 text-sm font-semibold">No rendered reels are waiting for review</h3><p className="mx-auto mt-2 max-w-md text-xs leading-5 text-[#9299A8]">Reels appear here after a successful render. Your approval decisions stay local; nothing is published automatically.</p><Link href="/queue" className="mt-5 inline-flex items-center gap-2 rounded-md bg-[#477BFF] px-3 py-2 text-xs font-semibold hover:bg-[#5B89FF]">Open Processing Queue<ArrowRight size={13} /></Link></div> : <>
      <div className="mb-3 flex items-center justify-between gap-3 text-[10px] text-[#818A9A]"><span className="truncate font-mono">{current.id}</span><span>{currentIndex + 1} of {pending.length}</span></div>
      <article className="overflow-hidden rounded-xl border border-[#252B36] bg-[#151922]">
        <div className="grid lg:grid-cols-[minmax(0,1fr)_330px]">
          <div className="flex min-h-[360px] items-center justify-center bg-black p-3 sm:p-5"><video ref={player} key={current.id} className="max-h-[72vh] w-full rounded-lg bg-black object-contain" controls playsInline preload="metadata" src={current.editedVideoUrl ?? undefined} onLoadedMetadata={(event) => { const video = event.currentTarget; setMediaInfo((items) => ({ ...items, [current.id]: { duration: video.duration, width: video.videoWidth, height: video.videoHeight } })); }}><track kind="captions" /></video></div>
          <aside className="border-t border-[#252B36] p-4 sm:p-5 lg:border-l lg:border-t-0">
            <div className="flex items-start justify-between gap-3"><div className="min-w-0"><p className="text-[10px] uppercase tracking-[.14em] text-[#858E9F]">Reviewing</p><h3 className="mt-1 break-words text-base font-semibold leading-6">{current.title}</h3></div><span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-amber-300/20 bg-amber-300/[.08] px-2 py-1 text-[9px] font-medium text-amber-200"><Clock3 size={11} />Pending</span></div>
            <div className="mt-4 rounded-lg border border-[#252B36] bg-[#10131A] p-3"><p className="text-[9px] font-semibold uppercase tracking-wider text-[#8DABFF]">Selected headline</p><p className="mt-1.5 text-sm leading-5 text-[#F0F2F7]">{current.selectedHeadline || "No headline saved"}</p></div>
            <dl className="mt-4 space-y-3 text-[11px]"><div className="flex justify-between gap-3"><dt className="text-[#80899A]">Source</dt><dd className="text-right text-[#D5D9E1]">{current.platform}</dd></div><div className="flex justify-between gap-3"><dt className="text-[#80899A]">Duration</dt><dd className="text-right text-[#D5D9E1]">{durationLabel(dimensions?.duration ?? 0)}</dd></div><div className="flex justify-between gap-3"><dt className="text-[#80899A]">Resolution</dt><dd className="text-right text-[#D5D9E1]">{dimensions ? `${dimensions.width} × ${dimensions.height}` : "Loading metadata…"}</dd></div><div className="flex justify-between gap-3"><dt className="text-[#80899A]">Rendered</dt><dd className="text-right text-[#D5D9E1]">{formatDate(current.editedAt)}</dd></div><div className="flex justify-between gap-3"><dt className="text-[#80899A]">Brand template</dt><dd className="max-w-[190px] truncate text-right text-[#D5D9E1]" title={templateName}>{templateName}</dd></div><div className="pt-1"><dt className="text-[#80899A]">Original URL</dt><dd className="mt-1 break-all text-[#9AB4FF]"><a href={current.originalUrl} target="_blank" rel="noreferrer">{current.originalUrl}</a></dd></div></dl>
            <a href={editedVideoDownloadUrl(current.id)} className="mt-4 inline-flex items-center gap-2 rounded-md border border-[#303744] px-3 py-2 text-[10px] font-semibold text-[#D8DCE5] hover:border-[#477BFF]"><ArrowDownToLine size={13} />Download rendered preview</a>
          </aside>
        </div>
        <div className="flex flex-col gap-3 border-t border-[#252B36] bg-[#11141B] p-4 sm:flex-row sm:items-center sm:justify-between sm:px-5"><p className="flex items-center gap-2 text-[10px] text-[#838C9B]"><ShieldCheck size={14} className="text-[#8DABFF]" />This action only records your review. It does not publish the reel.</p><div className="grid grid-cols-2 gap-2 sm:flex"><button disabled={actionBusy} onClick={() => void approve()} className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg bg-green-600 px-4 text-xs font-semibold text-white transition hover:bg-green-500 disabled:opacity-50"><Check size={15} />Approve <kbd className="ml-1 rounded border border-white/20 px-1 text-[9px]">→</kbd></button><button disabled={actionBusy} onClick={() => { setReason(""); setRejectOpen(true); }} className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg bg-red-600/90 px-4 text-xs font-semibold text-white transition hover:bg-red-500 disabled:opacity-50"><X size={15} />Reject <kbd className="ml-1 rounded border border-white/20 px-1 text-[9px]">←</kbd></button></div></div>
      </article>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[10px] text-[#747D8D]"><span>Keyboard: ← reject · → approve · Space play/pause</span><div className="flex gap-2"><button disabled={currentIndex <= 0} onClick={() => setSelectedId(pending[currentIndex - 1]?.id ?? null)} className="inline-flex items-center gap-1 rounded-md border border-[#252B36] px-2.5 py-1.5 hover:text-white disabled:opacity-40"><ArrowLeft size={12} />Previous</button><button disabled={currentIndex >= pending.length - 1} onClick={() => setSelectedId(pending[currentIndex + 1]?.id ?? null)} className="inline-flex items-center gap-1 rounded-md border border-[#252B36] px-2.5 py-1.5 hover:text-white disabled:opacity-40">Next<ArrowRight size={12} /></button></div></div>
      </>}

    <PublishingScheduler submissions={submissions} />

    {rejectOpen && current && <div className="fixed inset-0 z-[80] grid place-items-center bg-black/70 p-4" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setRejectOpen(false); }}><section role="dialog" aria-modal="true" aria-labelledby="reject-title" className="w-full max-w-md rounded-xl border border-[#343B49] bg-[#151922] p-5 shadow-2xl"><div className="flex items-start justify-between"><div><h3 id="reject-title" className="text-sm font-semibold">Reject this reel?</h3><p className="mt-1 text-xs leading-5 text-[#9299A8]">It will move to Rejected Reels. You can restore it later.</p></div><button aria-label="Close rejection dialog" onClick={() => setRejectOpen(false)} className="rounded-md p-1 text-[#9299A8] hover:bg-white/5"><X size={16} /></button></div><label className="mt-4 block text-[10px] font-medium text-[#AAB1BE]">Reason (optional)<textarea value={reason} onChange={(event) => setReason(event.target.value)} maxLength={1000} rows={3} className="mt-1.5 w-full resize-y rounded-md border border-[#303744] bg-[#10131A] px-3 py-2 text-xs text-white outline-none focus:border-red-400" placeholder="Add a note for why this reel was rejected…" /></label><div className="mt-4 flex justify-end gap-2"><button onClick={() => setRejectOpen(false)} className="rounded-md border border-[#303744] px-3 py-2 text-xs text-[#C6CBD5] hover:bg-white/5">Cancel</button><button disabled={actionBusy} onClick={() => void reject()} className="inline-flex items-center gap-1.5 rounded-md bg-red-600 px-3 py-2 text-xs font-semibold text-white hover:bg-red-500 disabled:opacity-50">{actionBusy && <LoaderCircle size={13} className="animate-spin" />}Confirm reject</button></div></section></div>}
  </div>;
}
