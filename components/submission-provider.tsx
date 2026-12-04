"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useSyncExternalStore } from "react";
import { ApiError, analyzeReel, approveReel, createReel, fromApiReel, listReels, permanentlyDeleteRejectedReel, rejectReel, renderReel, restoreReel, retryReelDownload, saveReelHeadline, sendReelToApproval, updateRejectionReason, uploadReelVideo } from "@/lib/api-client";
import { submissionStatuses, type Submission, type Platform } from "@/lib/submissions";

const LEGACY_KEY = "reelautomation.submissions.v1";
const MIGRATED_KEY = "reelautomation.submissions.migrated.v1";
type Store = { submissions: Submission[]; loading: boolean; error: string | null };
const SERVER_STORE: Store = { submissions: [], loading: true, error: null };
let store: Store = SERVER_STORE;
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
function getSnapshot() { return store; }
function notify(next: Store) {
  store = next;
  listeners.forEach((listener) => listener());
}
function normalizeUrl(value: string) { return value.trim().replace(/\/$/, ""); }

function readLegacyFallback(): Submission[] {
  try {
    const records: unknown = JSON.parse(localStorage.getItem(LEGACY_KEY) ?? "[]");
    if (!Array.isArray(records)) return [];
    return records.flatMap((candidate): Submission[] => {
      if (!candidate || typeof candidate !== "object") return [];
      const item = candidate as Partial<Submission>;
      if (typeof item.id !== "string" || typeof item.originalUrl !== "string" || (item.platform !== "Instagram" && item.platform !== "YouTube")) return [];
      return [{ id: item.id, platform: item.platform, originalUrl: item.originalUrl, title: typeof item.title === "string" ? item.title : item.originalUrl, submittedAt: typeof item.submittedAt === "string" ? item.submittedAt : new Date().toISOString(), status: submissionStatuses.includes(item.status as (typeof submissionStatuses)[number]) ? item.status as Submission["status"] : "Submitted", acquisitionStatus: "Manual Upload Required", downloadProgress: 0, downloadAuthorized: false, videoUrl: null, errorMessage: "Confirm you have permission to acquire this saved video, or upload it manually.", analysisStatus: "Not Started", videoSummary: null, mainSubject: null, mainActivity: null, visualSetting: null, mood: null, keyObservations: [], uncertainties: [], headlineOptions: [], recommendedHeadline: null, selectedHeadline: null, highlightedPhrase: null, recommendationReason: null, analysisError: null, analyzedAt: null, editingStatus: "Ready for Editing", editingProgress: 0, editingError: null, editedVideoUrl: null, editedVideoSize: null, editedAt: null, selectedTemplateId: null, approvalStatus: "pending", approvedAt: null, rejectedAt: null, rejectionReason: null }];
    });
  } catch { return []; }
}

async function migrateLegacySubmissions(existing: Submission[]): Promise<Submission[]> {
  let legacy: unknown;
  try { legacy = JSON.parse(localStorage.getItem(LEGACY_KEY) ?? "[]"); }
  catch { throw new ApiError("The saved local submissions could not be read. They were left untouched."); }
  if (!Array.isArray(legacy) || legacy.length === 0) return existing;

  let migrated: string[];
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(MIGRATED_KEY) ?? "[]");
    migrated = Array.isArray(parsed) ? parsed.filter((id): id is string => typeof id === "string") : [];
  } catch { migrated = []; }

  let remote = existing;
  for (const candidate of legacy) {
    if (!candidate || typeof candidate !== "object") continue;
    const item = candidate as Partial<Submission>;
    if (typeof item.id !== "string" || migrated.includes(item.id)) continue;
    if (typeof item.originalUrl !== "string" || (item.platform !== "Instagram" && item.platform !== "YouTube")) continue;
    const match = (records: Submission[]) => records.some((record) => record.id === item.id || normalizeUrl(record.originalUrl) === normalizeUrl(item.originalUrl!));
    if (match(remote)) {
      migrated.push(item.id);
      localStorage.setItem(MIGRATED_KEY, JSON.stringify(migrated));
      continue;
    }
    try {
      await createReel({
        id: item.id,
        original_url: item.originalUrl,
        platform: item.platform as Platform,
        title: typeof item.title === "string" ? item.title : item.originalUrl,
        status: item.status,
        created_at: item.submittedAt,
      });
      migrated.push(item.id);
      localStorage.setItem(MIGRATED_KEY, JSON.stringify(migrated));
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        remote = await listReels();
        if (match(remote)) {
          migrated.push(item.id);
          localStorage.setItem(MIGRATED_KEY, JSON.stringify(migrated));
          continue;
        }
      }
      // Leave the old submission in place and retry migration next visit.
      throw new ApiError(`Could not migrate saved submission ${item.id}. Existing local data has been preserved.`);
    }
  }
  return listReels();
}

export function SubmissionProvider({ children }: { children: React.ReactNode }) {
  const snapshot = useSyncExternalStore(subscribe, getSnapshot, () => SERVER_STORE);
  useEffect(() => {
    let active = true;
    let refreshing = false;
    notify({ ...store, loading: true });
    const refresh = async () => {
      if (refreshing) return;
      refreshing = true;
      try { const latest = await listReels(); if (active) notify({ submissions: latest, loading: false, error: null }); }
      catch (error) { if (active) notify({ ...store, loading: false, error: error instanceof Error ? error.message : "Unable to refresh reels." }); }
      finally { refreshing = false; }
    };
    const timer = window.setInterval(() => { void refresh(); }, 2500);
    void (async () => {
      let available: Submission[] = [];
      try {
        available = await listReels();
        if (active) notify({ submissions: available, loading: true, error: null });
        const submissions = await migrateLegacySubmissions(available);
        if (active) notify({ submissions, loading: false, error: null });
      } catch (error) {
        if (active) notify({ submissions: available.length ? available : readLegacyFallback(), loading: false, error: error instanceof Error ? error.message : "Unable to load reels." });
      }
    })();
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  const addSubmission = useCallback(async (platform: Platform, originalUrl: string, permissionConfirmed: boolean) => {
    const record = fromApiReel(await createReel({ platform, original_url: originalUrl, permission_confirmed: permissionConfirmed }));
    notify({ ...store, submissions: [record, ...store.submissions], error: null });
    return record;
  }, []);
  const retrySubmission = useCallback(async (id: string) => {
    const record = fromApiReel(await retryReelDownload(id));
    notify({ ...store, submissions: store.submissions.map((item) => item.id === id ? record : item), error: null });
  }, []);
  const uploadSubmission = useCallback(async (id: string, file: File) => {
    const record = fromApiReel(await uploadReelVideo(id, file));
    notify({ ...store, submissions: store.submissions.map((item) => item.id === id ? record : item), error: null });
  }, []);
  const analyzeSubmission = useCallback(async (id: string, reanalyze = false) => {
    const record = fromApiReel(await analyzeReel(id, reanalyze));
    notify({ ...store, submissions: store.submissions.map((item) => item.id === id ? record : item), error: null });
  }, []);
  const selectHeadline = useCallback(async (id: string, headline: string, templateId?: string, highlightedPhrase?: string) => {
    const record = fromApiReel(await saveReelHeadline(id, headline, templateId, highlightedPhrase));
    notify({ ...store, submissions: store.submissions.map((item) => item.id === id ? record : item), error: null });
  }, []);
  const renderSubmission = useCallback(async (id: string, templateId?: string) => {
    const record = fromApiReel(await renderReel(id, templateId));
    notify({ ...store, submissions: store.submissions.map((item) => item.id === id ? record : item), error: null });
  }, []);
  const approveSubmission = useCallback(async (id: string) => {
    const record = fromApiReel(await sendReelToApproval(id));
    notify({ ...store, submissions: store.submissions.map((item) => item.id === id ? record : item), error: null });
  }, []);
  const approveForReview = useCallback(async (id: string) => {
    const record = fromApiReel(await approveReel(id));
    notify({ ...store, submissions: store.submissions.map((item) => item.id === id ? record : item), error: null });
  }, []);
  const rejectForReview = useCallback(async (id: string, reason?: string) => {
    const record = fromApiReel(await rejectReel(id, reason));
    notify({ ...store, submissions: store.submissions.map((item) => item.id === id ? record : item), error: null });
  }, []);
  const restoreForReview = useCallback(async (id: string) => {
    const record = fromApiReel(await restoreReel(id));
    notify({ ...store, submissions: store.submissions.map((item) => item.id === id ? record : item), error: null });
  }, []);
  const saveRejectionReason = useCallback(async (id: string, reason: string) => {
    const record = fromApiReel(await updateRejectionReason(id, reason));
    notify({ ...store, submissions: store.submissions.map((item) => item.id === id ? record : item), error: null });
  }, []);
  const deleteRejected = useCallback(async (id: string) => {
    await permanentlyDeleteRejectedReel(id);
    notify({ ...store, submissions: store.submissions.filter((item) => item.id !== id), error: null });
  }, []);
  const value = useMemo(() => ({ ...snapshot, addSubmission, retrySubmission, uploadSubmission, analyzeSubmission, selectHeadline, renderSubmission, approveSubmission, approveForReview, rejectForReview, restoreForReview, saveRejectionReason, deleteRejected }), [snapshot, addSubmission, retrySubmission, uploadSubmission, analyzeSubmission, selectHeadline, renderSubmission, approveSubmission, approveForReview, rejectForReview, restoreForReview, saveRejectionReason, deleteRejected]);
  return <SubmissionContext.Provider value={value}>{children}</SubmissionContext.Provider>;
}

type SubmissionContextValue = Store & {
  addSubmission: (platform: Platform, originalUrl: string, permissionConfirmed: boolean) => Promise<Submission>;
  retrySubmission: (id: string) => Promise<void>;
  uploadSubmission: (id: string, file: File) => Promise<void>;
  analyzeSubmission: (id: string, reanalyze?: boolean) => Promise<void>;
  selectHeadline: (id: string, headline: string, templateId?: string, highlightedPhrase?: string) => Promise<void>;
  renderSubmission: (id: string, templateId?: string) => Promise<void>;
  approveSubmission: (id: string) => Promise<void>;
  approveForReview: (id: string) => Promise<void>;
  rejectForReview: (id: string, reason?: string) => Promise<void>;
  restoreForReview: (id: string) => Promise<void>;
  saveRejectionReason: (id: string, reason: string) => Promise<void>;
  deleteRejected: (id: string) => Promise<void>;
};
const SubmissionContext = createContext<SubmissionContextValue | null>(null);

export function useSubmissions() {
  const value = useContext(SubmissionContext);
  if (!value) throw new Error("useSubmissions must be used within SubmissionProvider");
  return value;
}
