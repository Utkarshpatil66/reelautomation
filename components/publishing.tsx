"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, CalendarClock, CheckCircle2, Clock3, LoaderCircle, RotateCw, Send } from "lucide-react";
import { ApiError, createPublishingJob, getReelCaptionDraft, listPublishingJobs, retryPublishingJob, type PublishingJob } from "@/lib/api-client";
import type { Submission } from "@/lib/submissions";
import { useSubmissions } from "@/components/submission-provider";

type SocialPlatform = "Instagram" | "Facebook";
const statusStyle: Record<string, string> = {
  queued: "border-amber-300/20 bg-amber-300/[.08] text-amber-200",
  running: "border-blue-300/20 bg-blue-300/[.08] text-blue-200",
  scheduled: "border-green-300/20 bg-green-300/[.08] text-green-200",
  needs_verification: "border-amber-300/20 bg-amber-300/[.08] text-amber-200",
  dry_run_completed: "border-violet-300/20 bg-violet-300/[.08] text-violet-200",
  failed: "border-red-300/20 bg-red-300/[.08] text-red-200",
  cancelled: "border-[#303744] bg-[#10131A] text-[#9299A8]",
};

function dateTimeInKolkata(date: Date, includeTime: boolean) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit",
    ...(includeTime ? { hour: "2-digit", minute: "2-digit", hourCycle: "h23" as const } : {}),
  }).formatToParts(date);
  const value = (key: string) => parts.find((part) => part.type === key)?.value ?? "00";
  const day = `${value("year")}-${value("month")}-${value("day")}`;
  return includeTime ? `${day}T${value("hour")}:${value("minute")}` : day;
}

function showDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" }).format(date);
}

function approvedRenders(items: Submission[]) {
  return items.filter((item) => item.approvalStatus === "approved" && item.editingStatus === "Rendering Completed" && item.editedVideoUrl);
}

export function PublishingScheduler({ submissions }: { submissions: Submission[] }) {
  const approved = useMemo(() => approvedRenders(submissions), [submissions]);
  const [selectedReelId, setSelectedReelId] = useState("");
  const [scheduledDate, setScheduledDate] = useState("");
  const [scheduledTime, setScheduledTime] = useState("");
  const [captionOverride, setCaptionOverride] = useState<string | null>(null);
  const [captionDrafts, setCaptionDrafts] = useState<Record<string, { caption: string; source: "analysis" | "headline_fallback" }>>({});
  const [captionDraftErrors, setCaptionDraftErrors] = useState<Record<string, string>>({});
  const [platforms, setPlatforms] = useState<SocialPlatform[]>(["Instagram"]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [now, setNow] = useState<number | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      const defaultAt = new Date(Date.now() + 60 * 60 * 1000);
      setScheduledDate(dateTimeInKolkata(defaultAt, false));
      setScheduledTime(dateTimeInKolkata(defaultAt, true).slice(11));
      setNow(Date.now());
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  const reelId = approved.some((item) => item.id === selectedReelId) ? selectedReelId : approved[0]?.id ?? "";
  const selectedReel = approved.find((item) => item.id === reelId);
  const headlineFallback = selectedReel?.selectedHeadline || selectedReel?.recommendedHeadline || "";
  const caption = captionOverride ?? captionDrafts[reelId]?.caption ?? headlineFallback;
  const captionLoading = Boolean(reelId && !captionDrafts[reelId] && !captionDraftErrors[reelId]);
  useEffect(() => {
    if (!reelId || captionDrafts[reelId] || captionDraftErrors[reelId]) return;
    let active = true;
    void getReelCaptionDraft(reelId).then((draft) => {
      if (active) setCaptionDrafts((current) => ({ ...current, [reelId]: draft }));
    }).catch((cause: unknown) => {
      if (active) setCaptionDraftErrors((current) => ({ ...current, [reelId]: cause instanceof Error ? cause.message : "Could not generate a caption draft." }));
    });
    return () => { active = false; };
  }, [reelId, captionDrafts, captionDraftErrors]);
  const minAt = now === null ? null : new Date(now + 20 * 60 * 1000);
  const maxAt = now === null ? null : new Date(now + 29 * 24 * 60 * 60 * 1000);
  const minLocal = minAt ? dateTimeInKolkata(minAt, true) : "";
  const maxLocal = maxAt ? dateTimeInKolkata(maxAt, true) : "";
  const minDate = minLocal.slice(0, 10);
  const maxDate = maxLocal.slice(0, 10);

  function selectReel(id: string) {
    setSelectedReelId(id);
    setCaptionOverride(null);
  }

  function togglePlatform(platform: SocialPlatform) {
    setPlatforms((selected) => selected.includes(platform) ? selected.filter((item) => item !== platform) : [...selected, platform]);
  }

  async function schedule(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(""); setNotice("");
    if (!reelId) { setError("Choose an approved rendered reel first."); return; }
    if (!platforms.length) { setError("Select Instagram, Facebook, or both."); return; }
    const localDateTime = new Date(`${scheduledDate}T${scheduledTime}:00+05:30`);
    if (Number.isNaN(localDateTime.getTime())) { setError("Enter a valid date and time in Asia/Kolkata."); return; }
    const scheduledMillis = localDateTime.getTime();
    if (scheduledMillis < Date.now() + 20 * 60 * 1000 || scheduledMillis > Date.now() + 29 * 24 * 60 * 60 * 1000) {
      setError("Choose a time at least 20 minutes from now and no more than 29 days ahead (Asia/Kolkata)."); return;
    }
    setBusy(true);
    try {
      const job = await createPublishingJob({ reel_id: reelId, scheduled_at: localDateTime.toISOString(), caption: caption.trim(), platforms });
      setNotice(`Schedule request created (${job.id}). Current status: ${job.status}.`);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : cause instanceof Error ? cause.message : "Could not create the publishing job.");
    } finally { setBusy(false); }
  }

  return <section className="mt-7 rounded-xl border border-[#252B36] bg-[#151922] p-4 sm:p-5">
    <div className="mb-4 flex items-start gap-3"><span className="grid size-9 shrink-0 place-items-center rounded-lg bg-[#477BFF]/15 text-[#91ABFF]"><CalendarClock size={17} /></span><div><h3 className="text-sm font-semibold">Schedule an approved reel</h3><p className="mt-1 text-[11px] leading-5 text-[#9299A8]">Choose a rendered, approved reel and send a schedule request through your connected Meta Scheduler account.</p></div></div>
    {!approved.length ? <p className="rounded-lg border border-[#252B36] bg-[#10131A] p-4 text-xs leading-5 text-[#9299A8]">No approved rendered reels are available yet. Approve a reel and it will appear here.</p> : <form onSubmit={(event) => void schedule(event)} className="grid gap-4 lg:grid-cols-2">
      <label className="block text-[10px] font-medium text-[#AAB1BE] lg:col-span-2">Approved reel<select value={reelId} onChange={(event) => selectReel(event.target.value)} className="mt-1.5 h-10 w-full rounded-md border border-[#303744] bg-[#10131A] px-3 text-xs text-white outline-none focus:border-[#477BFF]">{approved.map((item) => <option key={item.id} value={item.id}>{item.title} · {item.id}</option>)}</select></label>
      <label className="block text-[10px] font-medium text-[#AAB1BE]">Date<input required type="date" min={now === null ? undefined : minDate} max={now === null ? undefined : maxDate} value={scheduledDate} onChange={(event) => setScheduledDate(event.target.value)} className="mt-1.5 h-10 w-full rounded-md border border-[#303744] bg-[#10131A] px-3 text-xs text-white outline-none focus:border-[#477BFF]" /></label>
      <label className="block text-[10px] font-medium text-[#AAB1BE]">Time (Asia/Kolkata)<input required type="time" value={scheduledTime} onChange={(event) => setScheduledTime(event.target.value)} className="mt-1.5 h-10 w-full rounded-md border border-[#303744] bg-[#10131A] px-3 text-xs text-white outline-none focus:border-[#477BFF]" /></label>
      <fieldset className="lg:col-span-2"><legend className="mb-2 text-[10px] font-medium text-[#AAB1BE]">Destinations</legend><div className="flex flex-wrap gap-2">{(["Instagram", "Facebook"] as const).map((platform) => <label key={platform} className={`inline-flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-xs ${platforms.includes(platform) ? "border-[#477BFF]/50 bg-[#477BFF]/10 text-[#C8D5FF]" : "border-[#303744] text-[#9299A8]"}`}><input type="checkbox" checked={platforms.includes(platform)} onChange={() => togglePlatform(platform)} className="accent-[#477BFF]" />{platform}</label>)}</div></fieldset>
      <label className="block text-[10px] font-medium text-[#AAB1BE] lg:col-span-2">Caption{captionLoading && <span className="ml-2 text-[#8DABFF]">Generating draft…</span>}<textarea required maxLength={2200} rows={4} value={caption} onChange={(event) => setCaptionOverride(event.target.value)} className="mt-1.5 w-full resize-y rounded-md border border-[#303744] bg-[#10131A] px-3 py-2 text-xs leading-5 text-white outline-none focus:border-[#477BFF]" /></label>
      {captionDrafts[reelId] && <p className="-mt-2 text-[10px] text-[#7E8797] lg:col-span-2">{captionDrafts[reelId].source === "analysis" ? "Draft uses this reel’s saved AI analysis and headline." : "AI analysis is unavailable; this draft uses the headline."} Edit the caption above before scheduling.</p>}
      {captionDraftErrors[reelId] && <p role="status" className="-mt-2 text-[10px] text-amber-200 lg:col-span-2">Caption draft could not be loaded. The headline is available as a starting point; you can write the caption manually.</p>}
      <p className="text-[10px] leading-4 text-[#7E8797] lg:col-span-2">Meta scheduling window: 20 minutes to 29 days ahead. Times are interpreted as Asia/Kolkata (UTC+05:30).</p>
      {error && <p role="alert" className="flex items-start gap-2 rounded-lg border border-red-400/20 bg-red-400/[.05] p-3 text-xs text-red-300 lg:col-span-2"><AlertCircle size={14} className="mt-0.5 shrink-0" />{error}</p>}
      {notice && <p role="status" className="flex items-start gap-2 rounded-lg border border-green-400/20 bg-green-400/[.05] p-3 text-xs text-green-300 lg:col-span-2"><CheckCircle2 size={14} className="mt-0.5 shrink-0" />{notice}</p>}
      <div className="flex justify-end lg:col-span-2"><button disabled={busy || captionLoading || !caption.trim()} className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-[#477BFF] px-4 text-xs font-semibold text-white hover:bg-[#5B89FF] disabled:opacity-50">{busy || captionLoading ? <LoaderCircle size={14} className="animate-spin" /> : <Send size={14} />}Schedule reel</button></div>
    </form>}
  </section>;
}

export function PublishingHistory({ submissions }: { submissions: Submission[] }) {
  const [jobs, setJobs] = useState<PublishingJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retrying, setRetrying] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const titleById = useMemo(() => new Map(submissions.map((item) => [item.id, item.title])), [submissions]);

  const refresh = useCallback(async () => {
    try { setJobs(await listPublishingJobs()); setError(""); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Could not load publishing history."); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => {
    let active = true;
    let busy = false;
    const poll = async () => {
      if (busy) return;
      busy = true;
      try { const latest = await listPublishingJobs(); if (active) { setJobs(latest); setError(""); } }
      catch (cause) { if (active) setError(cause instanceof Error ? cause.message : "Could not load publishing history."); }
      finally { busy = false; if (active) setLoading(false); }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 3000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  async function retry(jobId: string) {
    setRetrying(jobId); setError(""); setNotice("");
    try {
      const job = await retryPublishingJob(jobId);
      setJobs((current) => current.map((item) => item.id === job.id ? job : item));
      setNotice(`Retry queued for ${job.id}.`);
      await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not retry this job."); }
    finally { setRetrying(null); }
  }

  return <div>
    <div className="mb-6"><div className="mb-2 text-xs text-[#9299A8]">Workspace / Publishing History</div><h2 className="text-2xl font-semibold tracking-tight sm:text-[28px]">Publishing History</h2><p className="mt-2 text-sm text-[#9299A8]">Track queued, running, scheduled and failed jobs sent to Meta Scheduler.</p></div>
    {error && <p role="alert" className="mb-4 flex items-start gap-2 rounded-lg border border-red-400/20 bg-red-400/[.05] px-4 py-3 text-xs text-red-300"><AlertCircle size={14} className="mt-0.5 shrink-0" />{error}</p>}
    {notice && <p role="status" className="mb-4 rounded-lg border border-green-400/20 bg-green-400/[.05] px-4 py-3 text-xs text-green-300">{notice}</p>}
    {loading ? <div className="rounded-xl border border-[#252B36] bg-[#151922] p-12 text-center text-sm text-[#9299A8]"><LoaderCircle size={17} className="mr-2 inline animate-spin" />Loading publishing jobs…</div> : !jobs.length ? <div className="rounded-xl border border-[#252B36] bg-[#151922] p-12 text-center"><Clock3 size={22} className="mx-auto text-[#778091]" /><h3 className="mt-3 text-sm font-semibold">No publishing jobs yet</h3><p className="mt-2 text-xs text-[#9299A8]">Schedule an approved reel from the Approval Centre to see it here.</p></div> : <div className="space-y-3">{jobs.map((job) => <article key={job.id} className="rounded-xl border border-[#252B36] bg-[#151922] p-4 sm:p-5"><div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start"><div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><span className="font-mono text-[10px] text-[#9299A8]">{job.id}</span><span className={`rounded-full border px-2 py-1 text-[9px] font-medium ${statusStyle[job.status] ?? statusStyle.cancelled}`}>{job.status.replaceAll("_", " ")}</span>{job.dry_run && <span className="rounded-full border border-violet-300/20 bg-violet-300/[.06] px-2 py-1 text-[9px] text-violet-200">Dry run</span>}</div><h3 className="mt-2 truncate text-sm font-semibold">{titleById.get(job.reel_id) ?? job.reel_id}</h3><p className="mt-1 text-[10px] text-[#9299A8]">{job.platforms.join(" + ")} · {showDate(job.scheduled_at)} · {job.attempts} attempt{job.attempts === 1 ? "" : "s"}</p><p className="mt-2 line-clamp-2 break-words text-xs leading-5 text-[#BBC1CC]">{job.caption}</p>{job.last_error && <p className={`mt-2 text-xs leading-5 ${job.status === "needs_verification" ? "text-amber-200" : "text-red-300"}`}>{job.last_error}</p>}</div>{job.status === "failed" && <button disabled={retrying === job.id} onClick={() => void retry(job.id)} className="inline-flex min-h-9 shrink-0 items-center justify-center gap-2 rounded-md border border-[#303744] px-3 text-xs font-semibold text-[#D8DCE5] hover:border-[#477BFF] disabled:opacity-50">{retrying === job.id ? <LoaderCircle size={13} className="animate-spin" /> : <RotateCw size={13} />}Retry</button>}</div></article>)}</div>}
  </div>;
}

export function PublishingHistoryPage() {
  const { submissions } = useSubmissions();
  return <PublishingHistory submissions={submissions} />;
}
