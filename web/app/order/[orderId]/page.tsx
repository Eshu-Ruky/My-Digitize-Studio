"use client";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { needsFineThread, StitchDetails } from "@/components/StitchDetails";
import { api, type ExtraFile, type Order } from "@/lib/api";
import { money } from "@/lib/pricing";

const POLL_MS = 2000;
const MAX_POLLS = 60; // Stripe's webhook normally lands within seconds

export default function OrderPage() {
  const { orderId } = useParams<{ orderId: string }>();
  const sessionId = useSearchParams().get("session_id");
  const { user, ready, openAuth } = useAuth();
  const [order, setOrder] = useState<Order | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState<"file" | "bundle" | ExtraFile | null>(null);

  useEffect(() => {
    if (!ready) return;
    let timer: ReturnType<typeof setTimeout>;
    let polls = 0;
    let stopped = false;
    async function poll() {
      try {
        const o = await api.getOrder(orderId, sessionId);
        if (stopped) return;
        setOrder(o);
        if (o.status === "pending" && ++polls < MAX_POLLS) timer = setTimeout(poll, POLL_MS);
      } catch (e) {
        if (!stopped) setError(e instanceof Error ? e.message : "We can't find this order.");
      }
    }
    void poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [orderId, sessionId, ready, user?.id]);

  async function download(kind: "file" | "bundle" | ExtraFile) {
    if (!order?.job) return;
    setDownloading(kind);
    setError(null);
    try {
      const { url } = await api.download(order.job.id, {
        bundle: kind === "bundle",
        extra: kind === "worksheet" || kind === "regular_thread" ? kind : undefined,
        orderToken: order.download_token,
      });
      window.location.assign(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Download failed. Please try again.");
    } finally {
      setDownloading(null);
    }
  }

  // While the zip is still being made these are on their way too (the API says so if pressed early).
  const meta = order?.job?.stitch_metadata;
  const has = (kind: ExtraFile) => Boolean(meta?.thread && (meta.bundle_pending || meta.extra_files?.includes(kind)));

  return (
    <div className="container !max-w-[64rem] py-10 sm:py-14">
      {!order && !error && <p role="status">Loading your order…</p>}
      {error && !order && <p role="alert" className="text-lg">{error}</p>}

      {order?.status === "pending" && (
        <div className="card p-8 text-center" role="status" aria-live="polite">
          <h1 className="text-2xl font-bold">Confirming your payment…</h1>
          <p className="mt-2 text-muted">This takes a few seconds. Your download will appear here.</p>
        </div>
      )}

      {order && (order.status === "expired" || order.status === "refunded") && (
        <div className="card p-8">
          <h1 className="text-2xl font-bold">{order.status === "expired" ? "This checkout expired" : "This order was refunded"}</h1>
          {order.job && <Link href={`/preview/${order.job.id}`} className="btn-primary mt-6">Back to the Preview</Link>}
        </div>
      )}

      {order?.status === "paid" && order.job && (
        <>
          <h1 className="text-3xl font-bold">Thank you. Your files are ready.</h1>
          {order.free ? (
            <p className="mt-2 text-muted">{order.free_testing ? "Everything is free while we test the site. Nothing was charged." : "This was your free first design. Nothing was charged."}</p>
          ) : (
            order.buyer_email && <p className="mt-2 text-muted">A receipt is on its way to {order.buyer_email}.</p>
          )}

          <div className="mt-6 grid gap-6 md:grid-cols-2">
            <div className="card p-5">
              <h2 className="text-xl font-bold">Download</h2>
              <button className="btn-primary mt-4 w-full text-lg" onClick={() => download("file")} disabled={downloading !== null}>
                {downloading === "file" ? "Preparing…" : `Download .${order.job.output_format.toUpperCase()} File`}
              </button>
              <button className="btn-secondary mt-3 w-full" onClick={() => download("bundle")} disabled={downloading !== null}>
                {downloading === "bundle" ? "Preparing…" : "Download All Formats (.zip)"}
              </button>
              {has("worksheet") && (
                <button className="btn-secondary mt-3 w-full" onClick={() => download("worksheet")} disabled={downloading !== null}>
                  {downloading === "worksheet" ? "Preparing…" : "Download Worksheet (.pdf)"}
                </button>
              )}
              {needsFineThread(order.job) && has("regular_thread") && (
                <div className="mt-4 border-t border-line pt-4">
                  <h3 className="font-bold">Only have regular 40 wt thread?</h3>
                  <p className="mt-1 text-sm text-muted">
                    The files above use thinner 60 wt thread for the small details. This version is spaced for 40 wt in
                    every color, with a 75/11 needle.
                  </p>
                  <button className="btn-secondary mt-3 w-full" onClick={() => download("regular_thread")} disabled={downloading !== null}>
                    {downloading === "regular_thread" ? "Preparing…" : `Download 40 wt .${order.job.output_format.toUpperCase()} File`}
                  </button>
                </div>
              )}
              {error && <p role="alert" className="mt-2 text-sm font-semibold text-thread">{error}</p>}
              <p className="mt-3 text-sm text-muted">The zip has DST, PES, EXP and JEF files plus a thread color list
                {has("worksheet") ? " and the worksheet, which shows the thread weight and needle size to use" : ""}.
                {needsFineThread(order.job) && has("regular_thread") ? " The 40 wt version is in its own folder." : ""}
              </p>
            </div>
            <div className="card p-5">
              <StitchDetails job={order.job} />
            </div>
          </div>

          {!user && (
            <div className="mt-6 rounded-md border-2 border-navy bg-white p-5">
              <h2 className="text-lg font-bold">Keep these files in your library (optional)</h2>
              <p className="mt-1">
                Sign in or create a free account and this order is saved to My Files, so you can download it again
                any time from any computer.
              </p>
              <button className="btn-secondary mt-3 whitespace-nowrap" onClick={() => openAuth("Save this order to your library.")}>
                Sign In or Create Account
              </button>
            </div>
          )}
          {user && (
            <p className="mt-6">
              Saved to your library. <Link href="/dashboard" className="font-semibold text-navy underline">Go to My Files</Link>
            </p>
          )}

          {!order.free && <div className="card mt-6 p-5">
            <h2 className="text-lg font-bold">Receipt</h2>
            <dl className="mt-2 space-y-1">
              {order.line_items.map((li) => (
                <div key={li.name} className="flex justify-between"><dt>{li.name}</dt><dd>{money(li.amount_cents, order.currency)}</dd></div>
              ))}
              <div className="flex justify-between border-t border-line pt-2 font-bold">
                <dt>Total paid</dt><dd>{money(order.amount_total_cents, order.currency)}</dd>
              </div>
            </dl>
          </div>}
        </>
      )}
    </div>
  );
}
