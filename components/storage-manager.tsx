"use client";

import { useEffect, useState } from "react";
import { HardDrive, LoaderCircle, RefreshCw, ShieldCheck } from "lucide-react";
import { cleanupStorage, getStorageOverview, updateStorageAutoCleanup, type StorageCleanupResult, type StorageOverview } from "@/lib/api-client";

const categoryLabels: Record<string, string> = {
  original_videos: "Original videos",
  edited_videos: "Edited videos",
  temporary_files: "Temporary files",
  brand_assets: "Brand assets",
  previews: "Previews",
  publishing_staging: "Publishing staging",
  database: "SQLite database",
  other_data: "Other workspace files",
};

function formatBytes(bytes: number) {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / 1024 ** index).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

export function StorageManager() {
  const [overview, setOverview] = useState<StorageOverview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function refresh() {
    setError("");
    setOverview(await getStorageOverview());
  }

  useEffect(() => {
    let active = true;
    getStorageOverview()
      .then((value) => { if (active) setOverview(value); })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load storage usage."); });
    return () => { active = false; };
  }, []);

  async function toggle(enabled: boolean) {
    setBusy(true); setError(""); setNotice("");
    try {
      await updateStorageAutoCleanup(enabled);
      await refresh();
      setNotice(enabled ? "Automatic cleanup enabled." : "Automatic cleanup paused.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not update the cleanup setting."); }
    finally { setBusy(false); }
  }

  async function cleanNow() {
    if (!window.confirm("Remove only expired files that are not used by active, failed, or uncertain jobs?")) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result: StorageCleanupResult = await cleanupStorage();
      await refresh();
      const total = Object.values(result.freed_bytes).reduce((sum, value) => sum + value, 0);
      setNotice(`Cleanup complete. Freed ${formatBytes(total)} of eligible files.`);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Storage cleanup failed."); }
    finally { setBusy(false); }
  }

  const usage = overview?.usage ?? {};
  return <section className="mt-5 rounded-xl border border-[#252B36] bg-[#151922] p-5 sm:p-7">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="flex items-start gap-3"><span className="grid size-10 shrink-0 place-items-center rounded-xl bg-[#477BFF]/15 text-[#8DABFF]"><HardDrive size={18} /></span><div><h3 className="text-sm font-semibold">Storage Manager</h3><p className="mt-1 text-xs leading-5 text-[#9299A8]">Review local video and workspace storage. Cleanup protects media tied to active or uncertain publishing jobs.</p></div></div>
      <div className="flex gap-2"><button type="button" onClick={() => void refresh().catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Could not refresh storage."))} disabled={busy} aria-label="Refresh storage usage" className="grid size-9 place-items-center rounded-md border border-[#303744] text-[#B6BECA] hover:border-[#477BFF] disabled:opacity-50"><RefreshCw size={14} /></button><button type="button" onClick={() => void cleanNow()} disabled={busy || !overview} className="inline-flex h-9 items-center gap-2 rounded-md bg-[#477BFF] px-3 text-[11px] font-semibold text-white hover:bg-[#5B89FF] disabled:opacity-50">{busy ? <LoaderCircle size={13} className="animate-spin" /> : <HardDrive size={13} />}Cleanup now</button></div>
    </div>
    <div className="mt-5 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
      {Object.entries(categoryLabels).map(([key, label]) => <div key={key} className="rounded-lg border border-[#252B36] bg-[#10131A] p-3"><p className="text-[10px] text-[#9299A8]">{label}</p><p className="mt-1 text-sm font-semibold">{formatBytes(usage[key]?.bytes ?? 0)}</p></div>)}
      <div className="rounded-lg border border-[#477BFF]/30 bg-[#477BFF]/[.06] p-3"><p className="text-[10px] text-[#AAB1BE]">Total local storage</p><p className="mt-1 text-sm font-semibold">{formatBytes(usage.total?.bytes ?? 0)}</p></div>
    </div>
    <div className="mt-4 flex flex-col justify-between gap-3 rounded-lg border border-[#252B36] bg-[#10131A] p-4 sm:flex-row sm:items-center">
      <div><p className="text-xs font-medium">Automatic cleanup</p><p className="mt-1 text-[10px] leading-4 text-[#9299A8]">Originals after 7 days; edited files 7 days after confirmed scheduling. Failed, pending, dry-run, and uncertain jobs keep their media.</p>{overview?.last_cleanup_at && <p className="mt-1 text-[10px] text-[#707A8A]">Last cleanup: {new Date(overview.last_cleanup_at).toLocaleString()}</p>}</div>
      <button type="button" role="switch" aria-checked={overview?.auto_cleanup ?? false} disabled={busy || !overview} onClick={() => void toggle(!overview?.auto_cleanup)} className={`inline-flex h-9 min-w-28 items-center justify-center gap-2 rounded-md border px-3 text-[11px] font-semibold disabled:opacity-50 ${overview?.auto_cleanup ? "border-green-400/20 bg-green-400/[.06] text-green-300" : "border-[#303744] text-[#B6BECA]"}`}><ShieldCheck size={14} />{overview?.auto_cleanup ? "Enabled" : "Paused"}</button>
    </div>
    {error && <p role="alert" className="mt-3 rounded-lg border border-red-400/20 bg-red-400/[.05] p-3 text-xs text-red-300">{error}</p>}
    {notice && <p role="status" className="mt-3 rounded-lg border border-green-400/20 bg-green-400/[.05] p-3 text-xs text-green-300">{notice}</p>}
    {!overview && !error && <p className="mt-3 flex items-center gap-2 text-xs text-[#9299A8]"><LoaderCircle size={13} className="animate-spin" />Loading storage usage…</p>}
  </section>;
}
