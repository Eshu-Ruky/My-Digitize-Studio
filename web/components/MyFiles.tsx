"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type Job } from "@/lib/api";
import { formatSize } from "@/lib/units";
import { useAuth } from "./AuthProvider";
import { DownloadButton } from "./DownloadButton";
import { SignInPrompt } from "./SignInPrompt";
import { StatusBadge } from "./StatusBadge";

/** The signed-in customer's designs, from GET /api/me/jobs. */
export function MyFiles() {
  const { user, ready } = useAuth();
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!ready || !user) return;
    let live = true;
    api
      .myJobs()
      .then((r) => live && (setJobs(r.jobs), setError(false)))
      .catch(() => live && setError(true));
    return () => {
      live = false;
    };
  }, [ready, user]);

  if (!ready) return <p className="text-muted">Loading your files…</p>;
  if (!user) return <SignInPrompt />;
  if (error) return <p role="alert" className="text-thread">We couldn&apos;t load your files. Please refresh the page.</p>;
  if (jobs === null) return <p className="text-muted">Loading your files…</p>;
  if (jobs.length === 0) {
    return (
      <div className="card p-8 text-center">
        <p className="text-lg">You don&apos;t have any designs yet.</p>
        <Link href="/" className="btn-primary mt-4">Upload Artwork</Link>
      </div>
    );
  }
  return (
    <ul className="divide-y divide-line rounded-lg border border-line bg-white">
      {jobs.map((j) => (
        <li key={j.id} className="flex flex-wrap items-center gap-4 p-4">
          <div className="h-20 w-28 shrink-0 overflow-hidden rounded border border-line bg-paper">
            {j.watermarked_preview_url && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={j.watermarked_preview_url} alt="" className="h-full w-full object-contain" />
            )}
          </div>
          <div className="min-w-48 flex-1">
            <p className="font-semibold">{j.artwork_filename ?? `"${j.text_params?.text ?? "Text"}"`}</p>
            <p className="text-sm text-muted">
              {j.mode === "3d_puff" ? "3D Puff" : "Standard Flat"} · .{j.output_format.toUpperCase()} ·{" "}
              {formatSize(Number(j.target_width_mm))} wide · {new Date(j.created_at).toLocaleDateString("en-US")}
            </p>
            <div className="mt-1"><StatusBadge status={j.status} paid={j.is_paid} /></div>
          </div>
          <div className="flex gap-3">
            {j.is_paid ? (
              <DownloadButton jobId={j.id} format={j.output_format} />
            ) : j.status === "preview_ready" ? (
              <Link href={`/preview/${j.id}`} className="btn-secondary">View Preview &amp; Buy</Link>
            ) : (
              <Link href={`/preview/${j.id}`} className="btn-secondary">View</Link>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}
