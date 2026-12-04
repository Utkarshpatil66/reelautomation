export type ReelStatus = "Ready for review" | "Processing" | "Published" | "Rejected";

export type ReelActivity = {
  id: string;
  title: string;
  source: "Instagram" | "YouTube";
  submittedAt: string;
  status: ReelStatus;
  thumbnail: string;
  duration: string;
};

export const reelActivity: ReelActivity[] = [
  { id: "RL-2048", title: "A slower morning routine", source: "Instagram", submittedAt: "Today, 10:42 AM", status: "Ready for review", thumbnail: "from-orange-400 via-rose-400 to-fuchsia-700", duration: "0:34" },
  { id: "RL-2047", title: "3 ways to find your focus", source: "YouTube", submittedAt: "Today, 9:18 AM", status: "Processing", thumbnail: "from-cyan-400 via-blue-500 to-indigo-800", duration: "0:52" },
  { id: "RL-2046", title: "Behind the scenes: studio day", source: "Instagram", submittedAt: "Yesterday, 4:06 PM", status: "Published", thumbnail: "from-amber-300 via-orange-500 to-red-800", duration: "0:47" },
  { id: "RL-2045", title: "The little details matter", source: "YouTube", submittedAt: "Yesterday, 1:31 PM", status: "Rejected", thumbnail: "from-emerald-300 via-teal-600 to-slate-900", duration: "0:29" },
  { id: "RL-2044", title: "Weekend reset in 30 seconds", source: "Instagram", submittedAt: "Nov 11, 11:20 AM", status: "Ready for review", thumbnail: "from-violet-400 via-purple-600 to-indigo-950", duration: "0:30" },
];

export const sectionDetails: Record<string, { title: string; description: string }> = {
  "add-reel": { title: "Add Reel", description: "Bring a new video into your ReelAutomation workspace." },
  queue: { title: "Processing Queue", description: "Follow reels as they move through your workflow." },
  approvals: { title: "Approval Centre", description: "Review and approve reels before they are published." },
  publishing: { title: "Publishing History", description: "Track publishing jobs sent to Meta Scheduler." },
  approved: { title: "Approved Reels", description: "Locally stored reels approved by you." },
  rejected: { title: "Rejected Reels", description: "Reels that need another look or a fresh edit." },
  published: { title: "Published Reels", description: "A home for reels that are ready out in the world." },
  settings: { title: "Settings", description: "Manage your workspace preferences." },
};
