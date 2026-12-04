"use client";

import { useEffect, useState } from "react";
import { AlertCircle, ArrowDownToLine, Check, LoaderCircle, RotateCcw, Trash2, Video } from "lucide-react";
import { useSubmissions } from "@/components/submission-provider";
import { editedVideoDownloadUrl, listApprovedReels, listRejectedReels } from "@/lib/api-client";
import type { Submission } from "@/lib/submissions";

function dateLabel(value: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function ReelCard({ item, kind }: { item: Submission; kind: "approved" | "rejected" }) {
  const { restoreForReview, saveRejectionReason, deleteRejected } = useSubmissions();
  const [reason, setReason] = useState(item.rejectionReason ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function perform(action: () => Promise<void>) {
    setBusy(true); setError("");
    try { await action(); } catch (cause) { setError(cause instanceof Error ? cause.message : "The action failed."); }
    finally { setBusy(false); }
  }
  const decisionDate = kind === "approved" ? item.approvedAt : item.rejectedAt;
  return <article className="overflow-hidden rounded-xl border border-[#252B36] bg-[#151922]">
    <div className="flex aspect-[9/16] max-h-[520px] items-center justify-center bg-black">
      {item.editedVideoUrl ? <video className="h-full w-full object-contain" controls playsInline preload="metadata" src={item.editedVideoUrl}><track kind="captions" /></video> : <div className="px-6 text-center text-xs text-[#9299A8]"><Video size={25} className="mx-auto mb-2" />Edited video file is unavailable.</div>}
    </div>
    <div className="space-y-3 p-4">
      <div className="flex items-start justify-between gap-3"><h3 className="text-sm font-semibold leading-5">{item.selectedHeadline || item.title}</h3><span className={`shrink-0 rounded-full border px-2 py-1 text-[9px] font-semibold ${kind === "approved" ? "border-green-400/20 bg-green-400/[.07] text-green-300" : "border-red-400/20 bg-red-400/[.07] text-red-300"}`}>{kind === "approved" ? "Approved" : "Rejected"}</span></div>
      <p className="text-[10px] text-[#9299A8]">{kind === "approved" ? "Approved" : "Rejected"} {dateLabel(decisionDate)}</p>
      <a className="block truncate text-[10px] text-[#9AB4FF] hover:underline" href={item.originalUrl} target="_blank" rel="noreferrer" title={item.originalUrl}>{item.originalUrl}</a>
      {kind === "rejected" && <label className="block text-[10px] text-[#9299A8]">Reason (optional)<textarea maxLength={1000} rows={2} value={reason} onChange={(event) => setReason(event.target.value)} className="mt-1.5 w-full rounded-md border border-[#303744] bg-[#10131A] px-3 py-2 text-xs text-white outline-none focus:border-[#477BFF]" placeholder="Add or edit a reason…" /><button disabled={busy} onClick={() => void perform(() => saveRejectionReason(item.id, reason))} className="mt-1.5 rounded-md border border-[#303744] px-2.5 py-1.5 text-[10px] font-semibold text-[#D8DCE5] hover:bg-white/5 disabled:opacity-50">Save reason</button></label>}
      {error && <p role="alert" className="flex items-center gap-1.5 text-[10px] text-red-300"><AlertCircle size={12} />{error}</p>}
      <div className="flex flex-wrap gap-2 border-t border-[#252B36] pt-3">
        {item.editedVideoUrl && <a href={editedVideoDownloadUrl(item.id)} className="inline-flex items-center gap-1.5 rounded-md border border-[#303744] px-2.5 py-2 text-[10px] font-semibold text-[#D8DCE5] hover:border-[#477BFF]"><ArrowDownToLine size={13} />Download</a>}
        {kind === "rejected" && <><button disabled={busy} onClick={() => void perform(() => restoreForReview(item.id))} className="inline-flex items-center gap-1.5 rounded-md border border-[#303744] px-2.5 py-2 text-[10px] font-semibold text-[#D8DCE5] hover:border-[#477BFF] disabled:opacity-50">{busy ? <LoaderCircle size={12} className="animate-spin" /> : <RotateCcw size={12} />}Restore to review</button><button disabled={busy} onClick={() => { if (window.confirm("Permanently delete this rejected reel and its files if they are not used elsewhere? This cannot be undone.")) void perform(() => deleteRejected(item.id)); }} className="inline-flex items-center gap-1.5 rounded-md border border-red-400/20 px-2.5 py-2 text-[10px] font-semibold text-red-300 hover:bg-red-400/[.07] disabled:opacity-50"><Trash2 size={12} />Delete permanently</button></>}
        {kind === "approved" && <span className="inline-flex items-center gap-1.5 px-2 py-2 text-[10px] text-green-300"><Check size={13} />Saved locally</span>}
      </div>
    </div>
  </article>;
}

function Collection({ kind }: { kind: "approved" | "rejected" }) {
  const [items, setItems] = useState<Submission[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    let refreshing = false;
    const refresh = async () => {
      if (refreshing) return;
      refreshing = true;
      try {
        const latest = kind === "approved" ? await listApprovedReels() : await listRejectedReels();
        if (active) {
          setItems(latest.filter((item) => item.editingStatus === "Rendering Completed"));
          setError(null);
        }
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : `Could not load ${kind} reels.`);
      } finally {
        refreshing = false;
        if (active) setLoading(false);
      }
    };
    void refresh();
    const timer = window.setInterval(() => void refresh(), 2500);
    return () => { active = false; window.clearInterval(timer); };
  }, [kind]);
  const heading = kind === "approved" ? "Approved Reels" : "Rejected Reels";
  return <div>
    <div className="mb-6"><div className="mb-2 text-xs text-[#9299A8]">Workspace / {heading}</div><h2 className="text-2xl font-semibold tracking-tight sm:text-[28px]">{heading}</h2><p className="mt-2 text-sm text-[#9299A8]">{kind === "approved" ? "Your approved reels are stored locally and ready for your next step." : "Review rejected reels, update their notes, or return them to pending review."}</p></div>
    {error && <p role="alert" className="mb-4 flex items-center gap-2 rounded-lg border border-red-400/20 bg-red-400/[.05] px-4 py-3 text-xs text-red-300"><AlertCircle size={14} />{error}</p>}
    {loading ? <div className="rounded-xl border border-[#252B36] bg-[#151922] p-12 text-center text-sm text-[#9299A8]"><LoaderCircle size={17} className="mr-2 inline animate-spin" />Loading reels…</div> : !items.length ? <div className="rounded-xl border border-[#252B36] bg-[#151922] p-12 text-center"><Video size={24} className="mx-auto text-[#778091]" /><h3 className="mt-3 text-sm font-semibold">No {kind} reels yet</h3><p className="mt-1 text-xs text-[#9299A8]">Completed rendered reels will appear here after you review them.</p></div> : <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{items.map((item) => <ReelCard key={item.id} item={item} kind={kind} />)}</div>}
  </div>;
}

export function ApprovedReels() { return <Collection kind="approved" />; }
export function RejectedReels() { return <Collection kind="rejected" />; }
