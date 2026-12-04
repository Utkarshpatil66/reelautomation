import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { ArrowLeft, ArrowUpRight, Clapperboard } from "lucide-react";
import { sectionDetails } from "@/lib/dashboard-data";
import { AISettings } from "@/components/ai-settings";
import { ApprovalCentre } from "@/components/approval-centre";
import { ApprovedReels, RejectedReels } from "@/components/reel-collections";
import { PublishingHistoryPage } from "@/components/publishing";

export default function SectionPage({ params }: PageProps<"/[section]">) {
  return <Suspense fallback={null}><SectionContent params={params} /></Suspense>;
}

async function SectionContent({ params }: { params: PageProps<"/[section]">["params"] }) {
  const { section } = await params;
  const details = sectionDetails[section];
  if (!details) notFound();
  if (section === "settings") return <AISettings />;
  if (section === "approvals") return <ApprovalCentre />;
  if (section === "approved") return <ApprovedReels />;
  if (section === "rejected") return <RejectedReels />;
  if (section === "publishing") return <PublishingHistoryPage />;
  return <div className="mx-auto flex min-h-[calc(100vh-128px)] max-w-3xl flex-col items-center justify-center py-12 text-center">
    <div className="mb-5 grid size-14 place-items-center rounded-2xl border border-[#477BFF]/20 bg-[#477BFF]/10 text-[#8DABFF]"><Clapperboard size={24} /></div>
    <div className="mb-3 rounded-full border border-[#252B36] bg-[#151922] px-3 py-1 text-[10px] font-medium uppercase tracking-wider text-[#9299A8]">Workspace section</div>
    <h2 className="text-3xl font-semibold tracking-tight">{details.title}</h2>
    <p className="mt-3 max-w-md text-sm leading-6 text-[#9299A8]">{details.description}</p>
    <div className="mt-8 rounded-xl border border-[#252B36] bg-[#151922] px-5 py-4 text-left sm:px-6"><p className="text-sm font-medium">This space is ready for what&apos;s next.</p><p className="mt-1 text-xs leading-5 text-[#9299A8]">This section is a frontend placeholder for the next build phase.</p></div>
    <Link href="/" className="mt-7 inline-flex items-center gap-2 text-xs font-medium text-[#8DABFF] hover:text-white"><ArrowLeft size={14} /> Back to overview</Link>
    <Link href="/add-reel" className="mt-4 inline-flex items-center gap-2 rounded-lg bg-[#477BFF] px-4 py-2.5 text-xs font-semibold hover:bg-[#5B89FF]">Explore Add Reel <ArrowUpRight size={14} /></Link>
  </div>;
}
