"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useState } from "react";
import { useSubmissions } from "@/components/submission-provider";
import { Bell, CheckCheck, ChevronDown, CircleHelp, Clapperboard, Clock3, Film, Gauge, Menu, Plus, Search, Settings2, ShieldCheck, Sparkles, X, Camera, Play, Ban, CalendarClock, type LucideIcon } from "lucide-react";

const navigation: { label: string; href: string; icon: LucideIcon }[] = [
  { label: "Overview", href: "/", icon: Gauge },
  { label: "Add Reel", href: "/add-reel", icon: Plus },
  { label: "Processing Queue", href: "/queue", icon: Clock3 },
  { label: "Approval Centre", href: "/approvals", icon: ShieldCheck },
  { label: "Publishing History", href: "/publishing", icon: CalendarClock },
  { label: "Approved Reels", href: "/approved", icon: CheckCheck },
  { label: "Rejected Reels", href: "/rejected", icon: Ban },
  { label: "Published Reels", href: "/published", icon: CheckCheck },
  { label: "Settings", href: "/settings", icon: Settings2 },
];

function DashboardShellContent({ children }: { children: React.ReactNode }) {
  const { submissions } = useSubmissions();
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const [search, setSearch] = useState("");
  const current = navigation.find((item) => item.href === pathname);
  return (
    <div className="min-h-screen bg-[#0B0D12] text-white">
      {menuOpen && <button aria-label="Close navigation" onClick={() => setMenuOpen(false)} className="fixed inset-0 z-40 bg-black/65 lg:hidden" />}
      <aside className={`fixed inset-y-0 left-0 z-50 flex w-[260px] flex-col border-r border-[#252B36] bg-[#10131A] px-4 py-5 transition-transform lg:translate-x-0 ${menuOpen ? "translate-x-0" : "-translate-x-full"}`}>
        <div className="flex items-center justify-between px-2 pb-8">
          <Link href="/" className="flex items-center gap-3" onClick={() => setMenuOpen(false)}>
            <span className="grid size-10 place-items-center rounded-xl bg-[#477BFF] shadow-lg shadow-blue-900/30"><Clapperboard size={20} /></span>
            <span className="text-[15px] font-semibold tracking-tight">Reel<span className="text-[#829DF9]">Automation</span></span>
          </Link>
          <button onClick={() => setMenuOpen(false)} className="rounded-lg p-2 text-[#9299A8] hover:bg-white/5 lg:hidden" aria-label="Close menu"><X size={18} /></button>
        </div>
        <div className="px-3 pb-3 text-[10px] font-semibold uppercase tracking-[.16em] text-[#646C7C]">Workspace</div>
        <nav className="space-y-1" aria-label="Main navigation">
          {navigation.map(({ label, href, icon: Icon }) => {
            const active = pathname === href;
            const approvalCount = submissions.filter((reel) => reel.approvalStatus === "pending" && reel.editingStatus === "Rendering Completed" && reel.editedVideoUrl).length;
            return <Link key={href} href={href} onClick={() => setMenuOpen(false)} className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-[13px] font-medium transition ${active ? "bg-[#477BFF]/15 text-[#8DABFF]" : "text-[#9299A8] hover:bg-white/[.04] hover:text-white"}`}><Icon size={17} strokeWidth={1.8} /><span className="flex-1">{label}</span>{label === "Approval Centre" && approvalCount > 0 && <span className="rounded-md bg-[#477BFF]/20 px-1.5 py-0.5 text-[10px] text-[#9AB4FF]">{approvalCount}</span>}</Link>;
          })}
        </nav>
        <div className="mt-auto rounded-xl border border-[#252B36] bg-[#151922] p-4">
          <div className="mb-2 flex items-center gap-2 text-xs font-semibold"><Sparkles size={14} className="text-[#7EA0FF]" />Your workspace</div>
          <p className="text-[11px] leading-5 text-[#9299A8]">Your creative workflow, all in one place.</p>
          <div className="mt-3 h-1 rounded-full bg-[#252B36]"><div className="h-1 w-[38%] rounded-full bg-[#477BFF]" /></div>
          <div className="mt-2 flex justify-between text-[10px] text-[#747D8D]"><span>8 of 20 reels</span><span>38%</span></div>
        </div>
        <Link href="/settings" className="mt-4 flex items-center gap-2 px-3 py-2 text-xs text-[#747D8D] hover:text-white"><CircleHelp size={15} /> Help & support</Link>
      </aside>

      <div className="min-h-screen lg:pl-[260px]">
        <header className="sticky top-0 z-30 flex h-[72px] items-center gap-4 border-b border-[#252B36] bg-[#0B0D12]/90 px-4 backdrop-blur-xl sm:px-7 lg:px-9">
          <button onClick={() => setMenuOpen(true)} aria-label="Open navigation" className="rounded-lg border border-[#252B36] p-2 text-[#B6BDCA] hover:bg-white/5 lg:hidden"><Menu size={18} /></button>
          <div className="min-w-0 flex-1"><div className="text-[10px] font-medium uppercase tracking-[.14em] text-[#656E7D]">Workspace <span className="px-1.5">/</span></div><h1 className="truncate text-sm font-semibold">{current?.label ?? "Overview"}</h1></div>
          <label className="hidden h-9 w-56 items-center gap-2 rounded-lg border border-[#252B36] bg-[#10131A] px-3 text-[#778091] md:flex"><Search size={15} /><input aria-label="Search reels" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search anything..." className="w-full bg-transparent text-xs text-white outline-none placeholder:text-[#707888]" /><kbd className="rounded border border-[#303744] px-1 text-[9px]">⌘ K</kbd></label>
          <button aria-label="Notifications" className="relative rounded-lg border border-[#252B36] p-2 text-[#A4ADBA] hover:bg-white/5"><Bell size={17} /><span className="absolute right-1.5 top-1.5 size-1.5 rounded-full bg-[#477BFF]" /></button>
          <div className="hidden h-8 w-px bg-[#252B36] sm:block" />
          <button className="flex items-center gap-2.5 rounded-lg p-1.5 hover:bg-white/5"><span className="grid size-8 place-items-center rounded-full bg-gradient-to-br from-[#527FFF] to-[#8258D8] text-[11px] font-semibold">JD</span><span className="hidden text-left sm:block"><span className="block text-xs font-medium">Jamie Davis</span><span className="block text-[10px] text-[#818A9A]">Creator account</span></span><ChevronDown size={14} className="hidden text-[#818A9A] sm:block" /></button>
        </header>
        <main className="mx-auto w-full max-w-[1440px] px-4 py-7 sm:px-7 lg:px-9">{children}</main>
      </div>
    </div>
  );
}

export function DashboardShell({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={<div className="min-h-screen bg-[#0B0D12]" aria-busy="true"><aside className="fixed inset-y-0 left-0 hidden w-[260px] border-r border-[#252B36] bg-[#10131A] lg:block" /><header className="h-[72px] border-b border-[#252B36] bg-[#0B0D12]" /><main className="mx-auto max-w-[1440px] p-7" /></div>}>
    <DashboardShellContent>{children}</DashboardShellContent>
  </Suspense>;
}

export function SourceIcon({ source }: { source: "Instagram" | "YouTube" }) {
  return source === "Instagram" ? <Camera size={14} /> : <Play size={14} />;
}

export function ReelPreview({ tone, duration }: { tone: string; duration: string }) {
  return <div className={`relative grid h-[46px] w-[64px] shrink-0 place-items-center overflow-hidden rounded-md bg-gradient-to-br ${tone}`}><Film size={17} className="text-white/85" /><span className="absolute bottom-1 right-1 rounded bg-black/65 px-1 text-[8px] font-medium text-white">{duration}</span></div>;
}
