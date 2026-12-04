export const submissionStatuses = ["Submitted", "Retrieving Video", "AI Analysis", "Headline Generation", "Video Editing", "Ready for Approval", "Failed", "Pending", "Downloading", "Completed", "Manual Upload Required", "Ready for AI Analysis", "Approved", "Rejected"] as const;
export type SubmissionStatus = (typeof submissionStatuses)[number];
export type AcquisitionStatus = "Pending" | "Downloading" | "Completed" | "Failed" | "Manual Upload Required";
export type Platform = "Instagram" | "YouTube";
export type AnalysisStatus = "Not Started" | "Analysis Queued" | "Analyzing" | "Analysis Completed" | "Analysis Failed";
export type EditingStatus = "Ready for Editing" | "Rendering Queued" | "Rendering" | "Rendering Completed" | "Rendering Failed";
export type ApprovalStatus = "pending" | "approved" | "rejected";
export type HeadlineOption = { text: string; style: "curiosity" | "informational" | "bold" | "educational" | "emotional"; reason: string };

// Kept persistence-friendly for a future SQLite repository.
export type Submission = {
  id: string;
  platform: Platform;
  originalUrl: string;
  submittedAt: string;
  status: SubmissionStatus;
  acquisitionStatus: AcquisitionStatus;
  downloadProgress: number | null;
  downloadAuthorized: boolean;
  videoUrl: string | null;
  errorMessage: string | null;
  analysisStatus: AnalysisStatus;
  videoSummary: string | null;
  mainSubject: string | null;
  mainActivity: string | null;
  visualSetting: string | null;
  mood: string | null;
  keyObservations: string[];
  uncertainties: string[];
  headlineOptions: HeadlineOption[];
  recommendedHeadline: string | null;
  selectedHeadline: string | null;
  highlightedPhrase: string | null;
  recommendationReason: string | null;
  analysisError: string | null;
  analyzedAt: string | null;
  editingStatus: EditingStatus;
  editingProgress: number;
  editingError: string | null;
  editedVideoUrl: string | null;
  editedVideoSize: number | null;
  editedAt: string | null;
  selectedTemplateId: string | null;
  approvalStatus: ApprovalStatus;
  approvedAt: string | null;
  rejectedAt: string | null;
  rejectionReason: string | null;
  title: string;
};

export function detectVideoUrl(value: string): { platform: Platform; url: string } | { error: string } {
  let url: URL;
  try { url = new URL(value.trim()); } catch { return { error: "Enter a complete, valid video URL." }; }
  if (url.protocol !== "https:" && url.protocol !== "http:") return { error: "Use a valid http or https video URL." };
  const host = url.hostname.toLowerCase().replace(/^www\./, "");
  if (host === "instagram.com" || host === "m.instagram.com") {
    if (/^\/(reel|reels|p|tv)\/[^/]+/i.test(url.pathname)) return { platform: "Instagram", url: url.toString() };
    return { error: "Use an Instagram Reel link, such as instagram.com/reel/…" };
  }
  if (["youtube.com", "m.youtube.com", "youtu.be", "youtube.com"].includes(host) || host.endsWith(".youtube.com")) {
    const isVideo = (host === "youtu.be" && url.pathname.length > 1) || (/^\/(shorts|live)\/[^/]+/i.test(url.pathname)) || (url.pathname === "/watch" && Boolean(url.searchParams.get("v")));
    if (isVideo) return { platform: "YouTube", url: url.toString() };
    return { error: "Use a YouTube video or Shorts link." };
  }
  return { error: "Only Instagram Reel and YouTube video links are supported." };
}
