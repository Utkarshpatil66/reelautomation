"use client";

import Link from "next/link";
import { ArrowRight, ArrowUpRight, Check, Clock3, Plus, Video, X, LoaderCircle } from "lucide-react";
import { useSubmissions } from "@/components/submission-provider";
import { SourceIcon } from "@/components/dashboard-shell";

const visual = [
  { label: "Total Processed", icon: Video, color: "#83A2FF", bg: "rgba(71,123,255,.14)" },
  { label: "Awaiting Approval", icon: Clock3, color: "#F5B94C", bg: "rgba(245,185,76,.12)" },
  { label: "Approved", icon: Check, color: "#45D483", bg: "rgba(34,197,94,.12)" },
  { label: "Rejected", icon: X, color: "#FF7777", bg: "rgba(239,68,68,.12)" },
  { label: "Published", icon: ArrowUpRight, color: "#BB91FF", bg: "rgba(168,108,255,.13)" },
];

function statusStyle(status: string) {
  if (status === "Completed" || status === "Ready for AI Analysis") return "border-green-400/20 bg-green-400/[.08] text-green-300";
  if (status === "Failed") return "border-red-400/20 bg-red-400/[.08] text-red-300";
  if (status === "Pending") return "border-slate-400/20 bg-slate-400/[.08] text-slate-300";
  if (status === "Manual Upload Required") return "border-amber-400/20 bg-amber-400/[.08] text-amber-300";
  return "border-blue-400/20 bg-blue-400/[.08] text-blue-300";
}

export default function OverviewPage() {
  const { submissions, loading, error } = useSubmissions();
  const renderable = submissions.filter((item) => item.editingStatus === "Rendering Completed" && item.editedVideoUrl);
  const values = [submissions.length, renderable.filter((item) => item.approvalStatus === "pending").length, renderable.filter((item) => item.approvalStatus === "approved").length, renderable.filter((item) => item.approvalStatus === "rejected").length, 0];
  return <>
    <div className="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div><div className="mb-2 text-xs text-[#9299A8]">Workspace overview</div><h2 className="text-2xl font-semibold tracking-tight sm:text-[28px]">Good to see you <span aria-hidden="true">✦</span></h2><p className="mt-1.5 text-sm text-[#9299A8]">Here&apos;s what&apos;s happening with your reels today.</p></div>
      <Link href="/add-reel" className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-[#477BFF] px-4 text-sm font-semibold shadow-lg shadow-blue-950/30 transition hover:bg-[#5B89FF]"><Plus size={17} /> Add New Reel</Link>
    </div>

    {error && <div role="alert" className="mb-4 rounded-lg border border-red-400/20 bg-red-400/[.05] px-4 py-3 text-xs text-red-300">{error}</div>}
    <section aria-label="Reel statistics" className="grid grid-cols-1 gap-3 min-[420px]:grid-cols-2 xl:grid-cols-5">
      {visual.map(({ label, icon: Icon, color, bg }, index) => <article key={label} className="rounded-xl border border-[#252B36] bg-[#151922] p-4 sm:p-5">
        <div className="flex items-center justify-between"><span className="text-xs font-medium text-[#9299A8]">{label}</span><span className="grid size-8 place-items-center rounded-lg" style={{ backgroundColor: bg, color }}><Icon size={16} /></span></div>
        <div className="mt-4"><strong className="text-[27px] font-semibold tracking-tight">{loading ? "—" : values[index]}</strong></div>
        <div className="mt-1 text-[10px] text-[#697384]">{index === 0 ? "database submissions" : index === 1 ? "rendered reels to review" : index === 2 ? "approved locally" : index === 3 ? "rejected locally" : "publishing not connected"}</div>
      </article>)}
    </section>

    <section className="mt-7 overflow-hidden rounded-xl border border-[#252B36] bg-[#151922]">
      <div className="flex flex-col justify-between gap-3 border-b border-[#252B36] px-4 py-4 sm:flex-row sm:items-center sm:px-5">
        <div><h3 className="text-sm font-semibold">Recent activity</h3><p className="mt-1 text-[11px] text-[#9299A8]">Latest submissions from your workspace.</p></div>
        <Link href="/queue" className="inline-flex items-center gap-1 text-xs font-medium text-[#8DABFF] hover:text-white">View all activity <ArrowRight size={14} /></Link>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[700px] text-left">
          <thead><tr className="border-b border-[#252B36] text-[10px] font-medium uppercase tracking-[.1em] text-[#747D8D]"><th className="px-5 py-3">Video</th><th className="px-4 py-3">Source</th><th className="px-4 py-3">Date submitted</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">ID</th></tr></thead>
          <tbody>{loading ? <tr><td colSpan={5} className="px-5 py-10 text-center text-xs text-[#9299A8]"><LoaderCircle size={15} className="mr-2 inline animate-spin" />Loading dashboard data…</td></tr> : submissions.length === 0 ? <tr><td colSpan={5} className="px-5 py-10 text-center text-xs text-[#9299A8]">No reel submissions yet. Add one to get started.</td></tr> : submissions.slice(0, 5).map((reel) => <tr key={reel.id} className="border-b border-[#252B36]/70 last:border-0 hover:bg-white/[.015]"><td className="px-5 py-3"><div className="flex items-center gap-3"><span className="grid size-[46px] w-16 shrink-0 place-items-center rounded-md border border-[#252B36] bg-[#10131A] text-[#AAB1BE]"><SourceIcon source={reel.platform} /></span><span className="max-w-[250px] truncate text-xs font-medium text-[#E8EAF0]">{reel.title}</span></div></td><td className="px-4 py-3"><span className="inline-flex items-center gap-2 text-xs text-[#AAB1BE]"><SourceIcon source={reel.platform} />{reel.platform}</span></td><td className="px-4 py-3 text-xs text-[#9299A8]">{new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(reel.submittedAt))}</td><td className="px-4 py-3"><span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-medium ${statusStyle(reel.acquisitionStatus)}`}><span className="size-1.5 rounded-full bg-current" />{reel.acquisitionStatus}</span></td><td className="px-4 py-3 font-mono text-[10px] text-[#697384]">{reel.id}</td></tr>)}</tbody>
        </table>
      </div>
      <div className="flex items-center justify-between border-t border-[#252B36] px-5 py-3 text-[10px] text-[#747D8D]"><span>Showing {Math.min(5, submissions.length)} of {submissions.length} submissions</span><Link href="/queue" className="hover:text-white">Browse queue <ArrowRight size={12} className="ml-1 inline" /></Link></div>
    </section>
  </>;
}
