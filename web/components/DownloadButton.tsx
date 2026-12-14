"use client";
import { useState } from "react";
import { api } from "@/lib/api";

export function DownloadButton({ jobId, format }: { jobId: string; format: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function go(bundle: boolean) {
    setBusy(true);
    setError(null);
    try {
      const { url } = await api.download(jobId, { bundle });
      window.location.assign(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Download failed.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-col items-end gap-1">
      <div className="flex gap-2">
        <button className="btn-primary px-4 py-2" disabled={busy} onClick={() => go(false)}>Download .{format.toUpperCase()}</button>
        <button className="btn-secondary px-4 py-2" disabled={busy} onClick={() => go(true)}>All Formats</button>
      </div>
      {error && <p role="alert" className="text-sm text-thread">{error}</p>}
    </div>
  );
}
