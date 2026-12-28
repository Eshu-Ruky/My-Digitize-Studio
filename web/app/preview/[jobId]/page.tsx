"use client";
import { useParams, useSearchParams } from "next/navigation";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { DigitizeProgress, useProgressView } from "@/components/DigitizeProgress";
import { StitchDetails } from "@/components/StitchDetails";
import { useRouter } from "next/navigation";
import { clockOffset } from "@/hooks/useJob";
import { useOffer } from "@/hooks/useOffer";
import { api, ApiError, type Job } from "@/lib/api";
import { refreshSignIn, resendConfirmation } from "@/lib/firebase-account";
import { rememberUpload, retryForm } from "@/lib/last-upload";
import { EVERYTHING_FREE, money, quote, shownPrice } from "@/lib/pricing";
import { formatSize } from "@/lib/units";

const POLL_MS = 2000;

export default function PreviewPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const canceled = useSearchParams().get("canceled");
  const { user, ready, openAuth } = useAuth();
  const [job, setJob] = useState<Job | null>(null);
  const [offset, setOffset] = useState(0);
  const view = useProgressView(job, offset);
  const [error, setError] = useState<string | null>(null);
  const [buying, setBuying] = useState(false);
  const router = useRouter();
  const { offer, free: offerFree, refresh: refreshOffer } = useOffer();
  const [claiming, setClaiming] = useState(false);
  const [resent, setResent] = useState(false);
  // "Sign In & Download Free" pressed while signed out: claim as soon as they are in.
  const claimAfterSignIn = useRef(false);

  const claimFree = useCallback(async () => {
    setClaiming(true);
    setError(null);
    try {
      // a just-confirmed email only shows in a fresh sign-in proof
      await refreshSignIn().catch(() => undefined);
      const { order_id } = await api.claimFree(jobId);
      router.push(`/order/${order_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "That didn't work. Please try again.");
      setClaiming(false);
      void refreshOffer();
    }
  }, [jobId, router, refreshOffer]);

  useEffect(() => {
    if (!user || !claimAfterSignIn.current) return;
    claimAfterSignIn.current = false;
    const t = setTimeout(() => void claimFree(), 0);
    return () => clearTimeout(t);
  }, [user, claimFree]);

  useEffect(() => {
    if (!ready) return;
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    async function poll() {
      try {
        const j = await api.getJob(jobId);
        if (stopped) return;
        setJob(j);
        setOffset(clockOffset(j));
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
  if (job?.artwork_kind === "studio" && (job.status === "queued" || job.status === "processing")) {
    return (
      <Shell>
        <div className="card mx-auto max-w-2xl p-6 sm:p-8">
          <h2 className="text-xl font-bold">We&apos;re making your machine file</h2>
          <p className="mt-2 text-muted" role="status">
            Our stitch engine is sewing your design. This usually takes under a minute, and a few for a big one.
            You can leave this page open.
          </p>
          {job.watermarked_preview_url && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={job.watermarked_preview_url} alt="Your design (watermarked)" className="mt-5 w-full" />
          )}
          {error && <p role="alert" className="mt-3 text-sm font-semibold text-thread">{error}</p>}
        </div>
      </Shell>
    );
  }
  if (!job || job.status === "queued" || job.status === "processing") {
    return (
      <Shell>
        <div className="card mx-auto max-w-2xl p-6 sm:p-8">
          <h2 className="text-xl font-bold">We&apos;re digitizing your design</h2>
          <p className="mt-2 mb-5 text-muted">This usually takes a few minutes. You can leave this page open.</p>
          <DigitizeProgress view={view} mode={job?.mode} />
          {error && <p role="alert" className="mt-3 text-sm font-semibold text-thread">{error}</p>}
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
          <RetryChoices job={job} />
        </div>
      </Shell>
    );
  }

  const warnings = job.stitch_metadata?.warnings ?? [];
  // The server decides at the claim; this only chooses which button to show.
  const free = !job.is_paid && offerFree;
  const confirmEmail = Boolean(user) && offer?.free_design === "confirm_email";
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
            {free ? (
              <div className="flex items-baseline justify-between text-xl font-bold">
                <p>{EVERYTHING_FREE ? "This design" : "Your first design"}</p><p className="text-ok">Free</p>
              </div>
            ) : (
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
            )}
            {free ? (
              <>
                {confirmEmail && (
                  <p className="mt-3 rounded-md border border-warn-line bg-warn-bg p-3 text-sm" role="note">
                    One step left: we sent a confirmation link to <strong>{offer?.email}</strong>. Click it, then press the button below.{" "}
                    <button
                      type="button"
                      className="font-semibold underline"
                      disabled={resent}
                      onClick={() => resendConfirmation().then(() => setResent(true), () => setError("We couldn't send the link just now. Please try again in a minute."))}
                    >
                      {resent ? "Link sent again" : "Send the link again"}
                    </button>
                  </p>
                )}
                <button
                  className="btn-primary mt-4 w-full text-lg"
                  disabled={claiming || offer === null}
                  onClick={() => {
                    if (user) return void claimFree();
                    claimAfterSignIn.current = true;
                    openAuth(EVERYTHING_FREE ? "Sign in to download your design. It's free while we test." : "Sign in to download your free design.");
                  }}
                >
                  {claiming ? "Getting your files ready…" : confirmEmail ? "I've Confirmed: Download Free" : user ? "Download My Free Design" : "Sign In & Download Free"}
                </button>
                <p className="mt-2 text-sm text-muted">
                  No card needed. Sign in with Google, or with your email and a password.{" "}
                  {EVERYTHING_FREE ? "Every design is free while we test the site." : "One free design for each customer."}
                </p>
              </>
            ) : job.is_paid ? (
              <Link href="/dashboard" className="btn-primary mt-4 w-full">Already Purchased: Go to My Files</Link>
            ) : (
              <>
                <button className="btn-primary mt-4 w-full text-lg" onClick={buy} disabled={buying}>
                  {buying ? "Opening secure checkout…" : "Buy & Download Stitch Files"}
                </button>
                <p className="mt-2 text-sm text-muted">
                  {offer?.free_design === "used" ? "Your free design has been used. " : ""}
                  Secure card payment by Stripe. No account needed{user ? "" : ": you can check out as a guest"}.
                </p>
              </>
            )}
            {error && <p role="alert" className="mt-2 text-sm font-semibold text-thread">{error}</p>}
          </div>
          {job.artwork_kind === "studio" ? (
            // Made in the Design Studio (a separate app at /studio, so a plain link). The design stays saved there.
            <a href="/studio" className="inline-block font-semibold text-navy underline">Back to the Design Studio</a>
          ) : (
            <Link href="/" className="inline-block font-semibold text-navy underline">Start over with different artwork</Link>
          )}
        </div>
      </div>
    </Shell>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="container py-10 sm:py-14">
      <h1 className="mb-6 text-3xl font-bold">Your stitch preview</h1>
      {children}
    </div>
  );
}

/** The other sizes or modes a failed design can be tried at, one tap each. */
function RetryChoices({ job }: { job: Job }) {
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const retry = job.stitch_metadata?.retry;
  const choices: { key: string; label: string; detail: string; changes: Record<string, string | null> }[] = [];
  if (retry?.puff) {
    const { width_mm: w, height_mm: h } = retry.puff;
    const q = quote(w, h, "3d_puff", job.vectorize_upgrade);
    choices.push({
      key: "puff",
      label: `Try 3D Puff at ${inches(w)} × ${inches(h)} in`,
      detail: `${formatSize(w)} × ${formatSize(h)}${q ? `, ${shownPrice(q.totalCents)}` : ""}`,
      changes: { target_width_mm: w.toFixed(2), target_height_mm: h.toFixed(2) },
    });
  }
  if (retry?.flat && job.mode === "3d_puff") {
    const q = quote(job.target_width_mm, job.target_height_mm, "standard", false);
    choices.push({
      key: "flat",
      label: "Sew It Flat at This Size",
      detail: `Standard Flat, ${formatSize(job.target_width_mm)} × ${formatSize(job.target_height_mm)}${q ? `, ${shownPrice(q.totalCents)}` : ""}`,
      changes: { mode: "standard", vectorize_upgrade: null },
    });
  }

  async function tryAgain(key: string, changes: Record<string, string | null>) {
    const form = retryForm(job.id, changes);
    if (!form) return;
    setBusy(key);
    setError(null);
    try {
      const { job_id } = await api.createJob(form);
      rememberUpload(job_id, form);
      router.push(`/preview/${job_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed. Please try again.");
      setBusy(null);
    }
  }

  // Without the file in memory (page reloaded, other device) we can only say what to pick.
  const canRetry = choices.length > 0 && retryForm(job.id, {}) !== null;
  return (
    <div className="mt-6">
      {choices.length > 0 && (
        <ul className="mb-6 space-y-3">
          {choices.map((c) => (
            <li key={c.key}>
              {canRetry ? (
                <button
                  type="button"
                  className="btn-primary"
                  disabled={busy !== null}
                  onClick={() => tryAgain(c.key, c.changes)}
                >
                  {busy === c.key ? "Uploading…" : c.label}
                </button>
              ) : (
                <p className="font-semibold">{c.label}</p>
              )}
              <p className="mt-1 text-sm text-muted tabular-nums">{c.detail}</p>
            </li>
          ))}
        </ul>
      )}
      {choices.length > 0 && !canRetry && (
        <p className="mb-4 text-sm">Upload your artwork again and choose one of the options above.</p>
      )}
      {error && <p role="alert" className="mb-4 text-sm font-semibold text-thread">{error}</p>}
      <Link href="/" className={canRetry ? "btn-secondary" : "btn-primary"}>Upload Artwork Again</Link>
    </div>
  );
}

const inches = (mm: number) => (mm / 25.4).toFixed(1);
