"use client";

import { useCallback, useEffect, useState } from "react";
import { Camera, CheckCircle2, CircleAlert, LoaderCircle, Unplug } from "lucide-react";
import { disconnectInstagram, getInstagramConnectionStatus, getInstagramConnectUrl, instagramConnectUrl, type InstagramConnectionStatus } from "@/lib/api-client";

export function InstagramConnection() {
  const [status, setStatus] = useState<InstagramConnectionStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [working, setWorking] = useState(false);
  const refresh = useCallback(async () => {
    try { setStatus(await getInstagramConnectionStatus()); setError(null); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not check Instagram connection."); }
  }, []);

  useEffect(() => {
    let active = true;
    const query = new URLSearchParams(window.location.search);
    const result = query.get("instagram");
    const notice = result === "error" ? query.get("reason") || "Instagram authorization failed. Please retry." : result === "cancelled" ? "Instagram authorization was cancelled." : null;
    if (result) {
      query.delete("instagram"); query.delete("reason");
      const cleaned = `${window.location.pathname}${query.size ? `?${query}` : ""}${window.location.hash}`;
      window.history.replaceState({}, "", cleaned);
    }
    void getInstagramConnectionStatus().then((connection) => { if (active) { setStatus(connection); if (result === "connected") setError(null); else if (notice) setError(notice); } }).catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not check Instagram connection."); });
    return () => { active = false; };
  }, []);

  const disconnect = async () => {
    setWorking(true); setError(null);
    try { await disconnectInstagram(); await refresh(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not disconnect Instagram."); }
    finally { setWorking(false); }
  };

  const connect = async (event: React.MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    if (working) return;
    setWorking(true);
    setError(null);
    try {
      // Confirm the configured backend is reachable before leaving Settings.
      const current = await getInstagramConnectionStatus();
      if (current.connected && !current.needs_reconnect) {
        setStatus(current);
        setWorking(false);
        return;
      }
      window.location.assign(await getInstagramConnectUrl());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not reach the Instagram connection service. Check the backend API address and try again.");
      setWorking(false);
    }
  };

  return <section className="mt-5 rounded-xl border border-[#252B36] bg-[#151922] p-5 sm:p-7">
    <div className="flex items-start gap-3"><span className="grid size-10 shrink-0 place-items-center rounded-xl bg-[#477BFF]/15 text-[#8DABFF]"><Camera size={19} /></span><div><h3 className="text-sm font-semibold">Instagram connection</h3><p className="mt-1 text-xs leading-5 text-[#9299A8]">Connect your Instagram professional account through Meta’s official Unified Login. Access tokens stay encrypted in the backend.</p></div></div>
    <div className="mt-5 rounded-lg border border-[#252B36] bg-[#10131A] p-4">
      <div className="flex flex-wrap items-center justify-between gap-3"><div className="flex items-center gap-2 text-xs">{!status && !error ? <><LoaderCircle size={14} className="animate-spin text-[#8DABFF]" />Checking connection…</> : status?.connected ? <><CheckCircle2 size={15} className="text-green-400" />Connected</> : status?.needs_reconnect ? <><CircleAlert size={15} className="text-amber-400" />Reconnect required</> : <><CircleAlert size={15} className="text-[#9299A8]" />Disconnected</>}</div>
        <div className="flex gap-2">{!status?.connected || status.needs_reconnect ? <a href={instagramConnectUrl} aria-disabled={working} onClick={(event) => void connect(event)} className="inline-flex items-center gap-2 rounded-lg bg-[#477BFF] px-3 py-2 text-xs font-medium text-white transition hover:bg-[#3969E5] aria-disabled:pointer-events-none aria-disabled:opacity-60">{working ? <LoaderCircle size={14} className="animate-spin" /> : <Camera size={14} />}{working ? "Checking connection…" : status?.needs_reconnect ? "Reconnect Instagram" : "Connect Instagram"}</a> : <button type="button" disabled={working} onClick={() => void disconnect()} className="inline-flex items-center gap-2 rounded-lg border border-[#303746] px-3 py-2 text-xs text-[#D9E0EC] hover:bg-white/5 disabled:opacity-50">{working ? <LoaderCircle size={14} className="animate-spin" /> : <Unplug size={14} />}Disconnect</button>}</div></div>
      {status?.connected && <dl className="mt-4 grid gap-3 border-t border-[#252B36] pt-4 sm:grid-cols-2"><div><dt className="text-[10px] uppercase tracking-wider text-[#747D8D]">Instagram username</dt><dd className="mt-1 text-xs">@{status.username}</dd></div><div><dt className="text-[10px] uppercase tracking-wider text-[#747D8D]">Instagram account ID</dt><dd className="mt-1 break-all text-xs">{status.instagram_account_id}</dd></div></dl>}
      {status?.error && <p className="mt-3 text-xs text-amber-300">{status.error}</p>}{error && <p role="alert" className="mt-3 text-xs text-red-300">{error}</p>}
      <p className="mt-3 text-[10px] leading-4 text-[#747D8D]">This only establishes account connection. ReelAutomation does not publish or schedule posts.</p>
    </div>
  </section>;
}
