"use client";

import { useMemo, useState, type FormEvent } from "react";
import { AlertCircle, CheckCircle2, Link2, LoaderCircle, Plus, ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { detectVideoUrl } from "@/lib/submissions";
import { useSubmissions } from "@/components/submission-provider";
import { SourceIcon } from "@/components/dashboard-shell";

function formatDate(value: string) {
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

export function AddReelForm() {
  const { submissions, addSubmission, loading, error: backendError } = useSubmissions();
  const [input, setInput] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [permissionConfirmed, setPermissionConfirmed] = useState(false);
  const parsed = useMemo(() => input.trim() ? detectVideoUrl(input) : null, [input]);
  const duplicate = parsed && "platform" in parsed && submissions.some((item) => item.originalUrl.replace(/\/$/, "") === parsed.url.replace(/\/$/, ""));

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSuccess("");
    const result = detectVideoUrl(input);
    if ("error" in result) { setError(result.error); return; }
    if (submissions.some((item) => item.originalUrl.replace(/\/$/, "") === result.url.replace(/\/$/, ""))) {
      setError("This video is already in your workspace.");
      return;
    }
    setSubmitting(true);
    try {
      await addSubmission(result.platform, result.url, permissionConfirmed);
      setInput("");
      setSuccess("Your reel was added to the processing queue.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not submit this reel.");
    } finally {
      setSubmitting(false);
    }
  }

  return <div className="mx-auto max-w-4xl">
    <div className="mb-7"><div className="mb-2 text-xs text-[#9299A8]">Workspace <span className="px-1">/</span> Add Reel</div><h2 className="text-2xl font-semibold tracking-tight sm:text-[28px]">Add New Reel</h2><p className="mt-2 text-sm text-[#9299A8]">Submit a video and let ReelAutomation handle the creative workflow.</p></div>

    <section className="rounded-xl border border-[#252B36] bg-[#151922] p-5 sm:p-7">
      <div className="mb-5"><h3 className="text-sm font-semibold">Video source</h3><p className="mt-1 text-xs text-[#9299A8]">Paste a public Instagram Reel or YouTube video link to get started.</p></div>
      {backendError && <p role="alert" className="mb-4 flex items-center gap-2 rounded-lg border border-red-400/20 bg-red-400/[.06] px-3 py-2.5 text-xs text-red-300"><AlertCircle size={14} />{backendError}</p>}
      <form onSubmit={submit} noValidate>
        <label htmlFor="video-url" className="mb-2 block text-xs font-medium text-[#C6CBD5]">Video URL</label>
        <div className={`flex min-h-12 items-center gap-3 rounded-lg border bg-[#10131A] px-3.5 transition focus-within:border-[#477BFF] ${error ? "border-red-400/60" : "border-[#303744]"}`}>
          <Link2 size={17} className="shrink-0 text-[#747D8D]" />
          <input id="video-url" type="url" inputMode="url" autoComplete="url" value={input} onChange={(event) => { setInput(event.target.value); setError(""); setSuccess(""); }} placeholder="Paste Instagram Reel or YouTube Shorts URL..." className="min-w-0 flex-1 bg-transparent py-3 text-sm text-white outline-none placeholder:text-[#626C7B]" />
          {parsed && "platform" in parsed && <span className="hidden items-center gap-1.5 rounded-md border border-[#303744] bg-[#151922] px-2 py-1 text-[10px] text-[#C5CAD4] sm:inline-flex"><SourceIcon source={parsed.platform} />{parsed.platform}</span>}
        </div>
        {duplicate && <p className="mt-2 flex items-center gap-1.5 text-xs text-amber-300"><AlertCircle size={14} />This video is already in your workspace.</p>}
        {error && <p role="alert" className="mt-2 flex items-center gap-1.5 text-xs text-red-300"><AlertCircle size={14} />{error}</p>}
        {success && <p role="status" className="mt-3 flex items-center gap-2 rounded-lg border border-green-500/20 bg-green-500/[.07] px-3 py-2.5 text-xs text-green-300"><CheckCircle2 size={15} />{success}<Link href="/queue" className="ml-auto inline-flex items-center gap-1 font-semibold hover:text-white">View queue <ArrowUpRight size={13} /></Link></p>}
        <label className="mt-4 flex cursor-pointer items-start gap-2.5 text-[11px] leading-5 text-[#9299A8]"><input type="checkbox" checked={permissionConfirmed} onChange={(event) => setPermissionConfirmed(event.target.checked)} className="mt-1 accent-[#477BFF]" />I own this video or have permission to download and use it.</label>
        <div className="mt-5 flex flex-col-reverse gap-3 border-t border-[#252B36] pt-5 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-[11px] leading-5 text-[#747D8D]">Only submit videos you own or have permission to download and use.</p>
          <button type="submit" disabled={loading || submitting || Boolean(duplicate) || !permissionConfirmed} className="inline-flex h-10 shrink-0 items-center justify-center gap-2 rounded-lg bg-[#477BFF] px-4 text-xs font-semibold text-white transition hover:bg-[#5B89FF] disabled:cursor-not-allowed disabled:opacity-50">{loading || submitting ? <LoaderCircle size={15} className="animate-spin" /> : <Plus size={16} />}Add to Processing Queue</button>
        </div>
      </form>
    </section>

    <section className="mt-7 overflow-hidden rounded-xl border border-[#252B36] bg-[#151922]">
      <div className="flex items-center justify-between border-b border-[#252B36] px-5 py-4"><div><h3 className="text-sm font-semibold">Submission history</h3><p className="mt-1 text-[11px] text-[#9299A8]">Your most recently submitted videos.</p></div><span className="rounded-md border border-[#303744] px-2 py-1 text-[10px] text-[#9299A8]">{submissions.length} total</span></div>
      {loading ? <div className="p-8 text-center text-xs text-[#747D8D]">Loading submissions…</div> : submissions.length === 0 ? <div className="p-8 text-center"><div className="mx-auto mb-3 grid size-10 place-items-center rounded-xl bg-[#477BFF]/10 text-[#8DABFF]"><Link2 size={18} /></div><p className="text-xs font-medium">No submissions yet</p><p className="mt-1 text-[11px] text-[#747D8D]">Your submitted links will appear here.</p></div> : <div className="divide-y divide-[#252B36]/70">{submissions.slice(0, 6).map((item) => <div key={item.id} className="flex flex-col gap-2 px-5 py-3.5 sm:flex-row sm:items-center"><div className="flex min-w-0 flex-1 items-center gap-3"><span className="grid size-8 shrink-0 place-items-center rounded-lg bg-[#10131A] text-[#AAB1BE]"><SourceIcon source={item.platform} /></span><div className="min-w-0"><p className="truncate text-xs text-[#E8EAF0]">{item.originalUrl}</p><p className="mt-1 text-[10px] text-[#747D8D]">{formatDate(item.submittedAt)}</p>{item.errorMessage && <p className="mt-1 text-[10px] text-red-300">{item.errorMessage}</p>}</div></div><span className="ml-11 w-fit rounded-full border border-blue-400/20 bg-blue-400/[.08] px-2.5 py-1 text-[10px] font-medium text-blue-300 sm:ml-0">{item.acquisitionStatus}</span></div>)}</div>}
    </section>
  </div>;
}
