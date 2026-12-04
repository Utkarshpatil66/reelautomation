import type { Submission, SubmissionStatus, Platform, HeadlineOption } from "@/lib/submissions";
import type { BrandTemplate, FontOption, TemplateSettings } from "@/lib/branding";
import { normalizeDownloadProgress } from "@/lib/download-progress.mjs";

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000/api").replace(/\/$/, "");

export type InstagramConnectionStatus = { connected: boolean; username: string | null; instagram_account_id: string | null; connected_at: string | null; token_expires_at: string | null; needs_reconnect: boolean; error: string | null };
export const instagramConnectUrl = `${API_BASE}/instagram/connect`;
export async function getInstagramConnectUrl() {
  if (typeof window !== "undefined" && window.reelAutomationDesktop?.getInstagramConnectUrl) {
    return window.reelAutomationDesktop.getInstagramConnectUrl();
  }
  return process.env.NEXT_PUBLIC_INSTAGRAM_CONNECT_URL ?? instagramConnectUrl;
}
export function getInstagramConnectionStatus() { return request<InstagramConnectionStatus>("/instagram/status"); }
export function disconnectInstagram() { return request<{ connected: false }>("/instagram/disconnect", { method: "POST", body: JSON.stringify({}) }); }

export type ApiReel = {
  id: string;
  original_url: string;
  platform: Platform;
  title: string | null;
  status: SubmissionStatus;
  acquisition_status: Submission["acquisitionStatus"];
  download_progress: number | null;
  video_size_bytes: number | null;
  download_authorized: boolean;
  video_url: string | null;
  error_message: string | null;
  analysis_status: Submission["analysisStatus"];
  video_summary: string | null;
  main_subject: string | null;
  main_activity: string | null;
  visual_setting: string | null;
  mood: string | null;
  key_observations: string[];
  uncertainties: string[];
  headline_options: HeadlineOption[];
  recommended_headline: string | null;
  selected_headline: string | null;
  highlighted_phrase: string | null;
  recommendation_reason: string | null;
  analysis_error: string | null;
  analyzed_at: string | null;
  editing_status: Submission["editingStatus"];
  editing_progress: number;
  editing_error: string | null;
  edited_video_size: number | null;
  edited_video_url: string | null;
  edited_at: string | null;
  selected_template_id: string | null;
  approval_status: Submission["approvalStatus"];
  approved_at: string | null;
  rejected_at: string | null;
  rejection_reason: string | null;
  created_at: string;
  updated_at: string;
};

export class ApiError extends Error {
  constructor(message: string, readonly status?: number) { super(message); this.name = "ApiError"; }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
      cache: "no-store",
    });
  } catch {
    throw new ApiError("Can’t reach the ReelAutomation backend. Make sure FastAPI is running on the configured API address.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null;
    const validationMessages = Array.isArray(body?.detail)
      ? body.detail.flatMap((item) => item && typeof item === "object" && "msg" in item && typeof item.msg === "string" ? [item.msg] : [])
      : [];
    const detail = typeof body?.detail === "string" ? body.detail : validationMessages.length ? validationMessages.join(" ") : `Backend request failed (${response.status}).`;
    throw new ApiError(detail, response.status);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function fromApiReel(record: ApiReel): Submission {
  const origin = API_BASE.replace(/\/api$/, "");
  return { id: record.id, originalUrl: record.original_url, platform: record.platform, title: record.title ?? record.original_url, status: record.status, acquisitionStatus: record.acquisition_status, downloadProgress: normalizeDownloadProgress(record.download_progress), downloadAuthorized: record.download_authorized, videoUrl: record.video_url ? `${origin}${record.video_url}` : null, errorMessage: record.error_message, analysisStatus: record.analysis_status, videoSummary: record.video_summary, mainSubject: record.main_subject, mainActivity: record.main_activity, visualSetting: record.visual_setting, mood: record.mood, keyObservations: record.key_observations ?? [], uncertainties: record.uncertainties ?? [], headlineOptions: record.headline_options ?? [], recommendedHeadline: record.recommended_headline, selectedHeadline: record.selected_headline, highlightedPhrase: record.highlighted_phrase ?? null, recommendationReason: record.recommendation_reason, analysisError: record.analysis_error, analyzedAt: record.analyzed_at, editingStatus: record.editing_status ?? "Ready for Editing", editingProgress: record.editing_progress ?? 0, editingError: record.editing_error ?? null, editedVideoUrl: record.edited_video_url ? `${origin}${record.edited_video_url}` : null, editedVideoSize: record.edited_video_size ?? null, editedAt: record.edited_at ?? null, selectedTemplateId: record.selected_template_id ?? null, approvalStatus: record.approval_status ?? "pending", approvedAt: record.approved_at ?? null, rejectedAt: record.rejected_at ?? null, rejectionReason: record.rejection_reason ?? null, submittedAt: record.created_at };
}

export async function listReels(): Promise<Submission[]> {
  const records = await request<ApiReel[]>("/reels");
  return records.map(fromApiReel);
}

export function createReel(payload: { id?: string; original_url: string; platform: Platform; title?: string | null; status?: SubmissionStatus; created_at?: string; permission_confirmed?: boolean }) {
  return request<ApiReel>("/reels", { method: "POST", body: JSON.stringify(payload) });
}

export function updateReel(id: string, payload: { status?: SubmissionStatus; title?: string | null; error_message?: string | null }) {
  return request<ApiReel>(`/reels/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(payload) });
}

export function retryReelDownload(id: string) {
  return request<ApiReel>(`/reels/${encodeURIComponent(id)}/retry-download`, { method: "POST", body: JSON.stringify({ permission_confirmed: true }) });
}

export function getReelCaptionDraft(id: string) {
  return request<{ caption: string; source: "analysis" | "headline_fallback" }>(`/reels/${encodeURIComponent(id)}/caption`);
}

export function analyzeReel(id: string, reanalyze = false) {
  return request<ApiReel>(`/reels/${encodeURIComponent(id)}/${reanalyze ? "reanalyze" : "analyze"}`, { method: "POST", body: JSON.stringify({}) });
}

export function saveReelHeadline(id: string, selectedHeadline: string, templateId?: string, highlightedPhrase?: string) {
  return request<ApiReel>(`/reels/${encodeURIComponent(id)}/headline`, { method: "PATCH", body: JSON.stringify({ selected_headline: selectedHeadline, template_id: templateId, highlighted_phrase: highlightedPhrase || null }) });
}

export function renderReel(id: string, templateId?: string) {
  return request<ApiReel>(`/reels/${encodeURIComponent(id)}/render`, { method: "POST", body: JSON.stringify({ template_id: templateId }) });
}

export function sendReelToApproval(id: string) {
  return request<ApiReel>(`/reels/${encodeURIComponent(id)}/approval`, { method: "POST", body: JSON.stringify({}) });
}

export function listPendingApproval() { return request<ApiReel[]>("/approval/pending").then((records) => records.map(fromApiReel)); }
export function listApprovedReels() { return request<ApiReel[]>("/approval/approved").then((records) => records.map(fromApiReel)); }
export function listRejectedReels() { return request<ApiReel[]>("/approval/rejected").then((records) => records.map(fromApiReel)); }
export function approveReel(id: string) { return request<ApiReel>(`/reels/${encodeURIComponent(id)}/approve`, { method: "POST", body: JSON.stringify({}) }); }
export function rejectReel(id: string, reason?: string) { return request<ApiReel>(`/reels/${encodeURIComponent(id)}/reject`, { method: "POST", body: JSON.stringify({ reason: reason?.trim() || null }) }); }
export function restoreReel(id: string) { return request<ApiReel>(`/reels/${encodeURIComponent(id)}/restore`, { method: "POST", body: JSON.stringify({}) }); }
export function updateRejectionReason(id: string, reason: string) { return request<ApiReel>(`/reels/${encodeURIComponent(id)}/rejection-reason`, { method: "PATCH", body: JSON.stringify({ reason: reason.trim() || null }) }); }
export function permanentlyDeleteRejectedReel(id: string) { return request<void>(`/reels/${encodeURIComponent(id)}/permanent`, { method: "DELETE" }); }

export function editedVideoDownloadUrl(id: string) {
  return `${API_BASE}/reels/${encodeURIComponent(id)}/edited-video?download=true`;
}

export async function listBrandTemplates() { return request<BrandTemplate[]>("/templates"); }
export async function createBrandTemplate(payload: Partial<BrandTemplate> & { name: string }) {
  return request<BrandTemplate>("/templates", { method: "POST", body: JSON.stringify(payload) });
}
export async function patchBrandTemplate(id: string, payload: Partial<BrandTemplate>) {
  return request<BrandTemplate>(`/templates/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(payload) });
}
export async function deleteBrandTemplate(id: string) {
  return request<void>(`/templates/${encodeURIComponent(id)}`, { method: "DELETE" });
}
export async function listAvailableFonts() { return request<FontOption[]>("/templates/fonts"); }

async function uploadBrandAsset(templateId: string, file: File, target?: "headline" | "username") {
  const form = new FormData();
  form.set("file", file);
  if (target) form.set("target", target);
  const suffix = target ? `/font` : `/logo`;
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/templates/${encodeURIComponent(templateId)}${suffix}`, { method: "POST", body: form, cache: "no-store" });
  } catch {
    throw new ApiError("Can’t reach the ReelAutomation backend. Make sure FastAPI is running on the configured API address.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new ApiError(typeof body?.detail === "string" ? body.detail : `Brand asset upload failed (${response.status}).`, response.status);
  }
  return response.json() as Promise<BrandTemplate>;
}

export function uploadTemplateLogo(templateId: string, file: File) { return uploadBrandAsset(templateId, file); }
export function uploadTemplateFont(templateId: string, file: File, target: "headline" | "username") { return uploadBrandAsset(templateId, file, target); }

export async function uploadTemplateBadge(templateId: string, file: File) {
  const form = new FormData(); form.set("file", file);
  const response = await fetch(`${API_BASE}/templates/${encodeURIComponent(templateId)}/verified-badge`, { method: "POST", body: form, cache: "no-store" });
  if (!response.ok) { const body = await response.json().catch(() => null) as { detail?: unknown } | null; throw new ApiError(typeof body?.detail === "string" ? body.detail : `Badge upload failed (${response.status}).`, response.status); }
  return response.json() as Promise<BrandTemplate>;
}

export async function previewReelTemplate(id: string, templateId: string, headline: string, settings: TemplateSettings, highlightedPhrase?: string): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/reels/${encodeURIComponent(id)}/preview`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...settings, template_id: templateId, headline, highlighted_phrase: highlightedPhrase ?? null }),
      cache: "no-store",
    });
  } catch {
    throw new ApiError("Can’t reach the ReelAutomation backend. Make sure FastAPI is running on the configured API address.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new ApiError(typeof body?.detail === "string" ? body.detail : `Template preview failed (${response.status}).`, response.status);
  }
  return response.blob();
}

export type AIProviderStatus = { provider: "Ollama"; installed: boolean; base_url: string; model: string; connected: boolean; model_available: boolean; error: string | null };

export type PublishingStatus = "queued" | "running" | "scheduled" | "needs_verification" | "failed" | "dry_run_completed" | "cancelled";
export type PublishingJob = {
  id: string;
  reel_id: string;
  scheduled_at: string;
  caption: string;
  platforms: ("Instagram" | "Facebook")[];
  status: PublishingStatus;
  dry_run: boolean;
  attempts: number;
  errors: { at?: string; message?: string }[];
  last_error: string | null;
  log_output: string | null;
  created_at: string;
  updated_at: string;
};

export function createPublishingJob(payload: { reel_id: string; scheduled_at: string; caption: string; platforms: ("Instagram" | "Facebook")[] }) {
  return request<PublishingJob>("/publishing/jobs", { method: "POST", body: JSON.stringify({ ...payload, dry_run: false }) });
}
export function listPublishingJobs() { return request<PublishingJob[]>("/publishing/jobs"); }
export function retryPublishingJob(jobId: string) {
  return request<PublishingJob>(`/publishing/jobs/${encodeURIComponent(jobId)}/retry`, { method: "POST", body: JSON.stringify({}) });
}

export function getAIProviderStatus() {
  return request<AIProviderStatus>("/ai/status");
}

export type StorageOverview = {
  auto_cleanup: boolean;
  last_cleanup_at: string | null;
  original_retention_days: number;
  edited_retention_days_after_scheduling: number;
  usage: Record<string, { bytes: number }>;
};
export type StorageCleanupResult = {
  deleted: Record<string, number>;
  freed_bytes: Record<string, number>;
  skipped: Record<string, number>;
  disabled?: boolean;
  usage?: Record<string, { bytes: number }>;
};
export function getStorageOverview() { return request<StorageOverview>("/storage"); }
export function updateStorageAutoCleanup(auto_cleanup: boolean) {
  return request<Omit<StorageOverview, "usage">>("/storage/settings", { method: "PATCH", body: JSON.stringify({ auto_cleanup }) });
}
export function cleanupStorage() { return request<StorageCleanupResult>("/storage/cleanup", { method: "POST", body: JSON.stringify({}) }); }

export async function uploadReelVideo(id: string, file: File): Promise<ApiReel> {
  const form = new FormData();
  form.set("file", file);
  form.set("permission_confirmed", "true");
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/reels/${encodeURIComponent(id)}/upload`, { method: "POST", body: form, cache: "no-store" });
  } catch {
    throw new ApiError("Can’t reach the ReelAutomation backend. Make sure FastAPI is running on the configured API address.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new ApiError(typeof body?.detail === "string" ? body.detail : `Video upload failed (${response.status}).`, response.status);
  }
  return response.json() as Promise<ApiReel>;
}
