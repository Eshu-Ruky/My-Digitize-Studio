"use client";
import { useParams, useSearchParams } from "next/navigation";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { StitchDetails } from "@/components/StitchDetails";
import { api, ApiError, type Job } from "@/lib/api";
import { money } from "@/lib/pricing";

const POLL_MS = 2000;

export default function PreviewPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const canceled = useSearchParams().get("canceled");
  const { user, ready } = useAuth();
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [buying, setBuying] = useState(false);

  useEffect(() => {
    if (!ready) return;
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    async function poll() {
      try {
        const j = await api.getJob(jobId);
        if (stopped) return;
        setJob(j);
        setError(null);
        if (j.status === "queued" || j.status === "processing") timer = setTimeout(poll, POLL_MS);
      } catch (e) {
        if (stopped) return;
        if (e instanceof ApiError && e.status === 404) {
          setError("We can't find this design. If you uploaded it on another device or browser, sign in to see it.");
        } else {
          setError("We lost the connection. Retrying…");
          timer = setTimeout(poll, POLL_MS * 2);
        }
      }
    }
    void poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [jobId, ready, user?.id]);

  async function buy() {
    setBuying(true);
    try {
      const { checkout_url } = await api.checkout(jobId);
      window.location.assign(checkout_url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Checkout failed. Please try again.");
      setBuying(false);
    }
  }

  if (error && !job) {
    return <Shell><p role="alert" className="text-lg">{error}</p></Shell>;
  }
  if (!job || job.status === "queued" || job.status === "processing") {
    return (
      <Shell>
        <div className="card p-8 text-center" role="status" aria-live="polite">
          <p className="text-xl font-semibold">We&apos;re digitizing your design…</p>
          <p className="mt-2 text-muted">This usually takes under a minute. You can leave this page open.</p>
          <div className="mx-auto mt-6 h-2 w-64 overflow-hidden rounded bg-line">
            <div className="h-full w-1/3 motion-safe:animate-pulse bg-navy" />
          </div>
        </div>
      </Shell>
    );
  }
  if (job.status === "failed") {
    return (
      <Shell>
        <div className="card p-8">
          <h2 className="text-xl font-bold">We couldn&apos;t digitize this design</h2>
          <p className="mt-2">{job.error_message}</p>
          <Link href="/" className="btn-primary mt-6">Upload Artwork Again</Link>
        </div>
      </Shell>
    );
  }

  const warnings = job.stitch_metadata?.warnings ?? [];
  return (
    <Shell>
      {canceled && <p className="mb-4 rounded border border-line bg-white p-3">Checkout was canceled. Your preview is still here.</p>}
      <div className="grid gap-8 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <div className="card overflow-hidden">
            {job.watermarked_preview_url && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={job.watermarked_preview_url} alt="Stitch preview of your design (watermarked)" className="w-full" />
            )}
          </div>
          <p className="mt-2 text-sm text-muted">The watermark is only on this preview. Your purchased files have none.</p>
          {job.mode === "3d_puff" && (
            <div className="mt-4 rounded-md border border-line bg-white p-4">
              <p className="font-semibold">How to read this 3D puff preview</p>
              <p className="mt-1">
                {job.stitch_metadata?.puff_shaded
                  ? "Parts with a shadow along their lower edge are the raised 3D puff. Parts without one sew flat."
                  : "The raised 3D puff parts are sewn last, after the flat stitching."}
                {" "}Your machine stops before the puff parts so you can lay the foam on top.
              </p>
              {(job.stitch_metadata?.puff_flat_parts ?? 0) > 0 && (
                <p className="mt-2">
                  <strong>Not every part is raised.</strong> Shapes that are too wide or too thin for foam at this
                  size sew flat so they stitch cleanly. If you want more of the design raised, try a different
                  size or a bolder font.
                </p>
              )}
              {job.vectorize_upgrade && (
                <p className="mt-2 text-sm text-muted">Vectorize Artwork Upgrade applied: your image was redrawn as clean shapes before digitizing.</p>
              )}
            </div>
          )}
          {warnings.length > 0 && (
            <ul className="mt-4 space-y-2 rounded-md border-2 border-warn-line bg-warn-bg p-4">
              {warnings.map((w) => <li key={w}>{w}</li>)}
            </ul>
          )}
        </div>
        <div className="space-y-6 lg:col-span-2">
          <div className="card p-5">
            <StitchDetails job={job} />
          </div>
          <div className="card p-5">
            <dl className="space-y-1">
              <div className="flex justify-between"><dt>Digitizing</dt><dd>{money(job.price_base_cents ?? 0, job.currency)}</dd></div>
              {job.price_puff_cents > 0 && <div className="flex justify-between"><dt>3D puff</dt><dd>{money(job.price_puff_cents, job.currency)}</dd></div>}
              {job.price_vectorize_cents > 0 && (
                <div className="flex justify-between"><dt>Vectorize Artwork Upgrade</dt><dd>{money(job.price_vectorize_cents, job.currency)}</dd></div>
              )}
              <div className="flex justify-between border-t border-line pt-2 text-xl font-bold">
                <dt>Total</dt><dd>{money(job.price_total_cents ?? 0, job.currency)}</dd>
              </div>
            </dl>
            {job.is_paid ? (
              <Link href="/dashboard" className="btn-primary mt-4 w-full">Already Purchased: Go to My Files</Link>
            ) : (
              <>
                <button className="btn-primary mt-4 w-full text-lg" onClick={buy} disabled={buying}>
                  {buying ? "Opening secure checkout…" : "Buy & Download Stitch Files"}
                </button>
                <p className="mt-2 text-sm text-muted">
                  Secure card payment by Stripe. No account needed{user ? "" : ": you can check out as a guest"}.
                </p>
              </>
            )}
            {error && <p role="alert" className="mt-2 text-sm font-semibold text-thread">{error}</p>}
          </div>
          <Link href="/" className="inline-block font-semibold text-navy underline">Start over with different artwork</Link>
        </div>
      </div>
    </Shell>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-6xl px-4 py-10">
      <h1 className="mb-6 text-3xl font-bold">Your stitch preview</h1>
      {children}
    </div>
  );
}
