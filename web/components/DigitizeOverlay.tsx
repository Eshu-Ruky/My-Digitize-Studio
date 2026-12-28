"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useJob } from "@/hooks/useJob";
import { clock } from "@/lib/digitize-progress";
import { fromMm } from "@/lib/units";
import { DigitizeProgress, useProgressView } from "./DigitizeProgress";

export type Tracked = {
  jobId: string;
  /** the file's name, or the lettering */
  name: string;
  /** "4.00 in wide · Flat · DST" */
  summary: string;
  /** the customer's own picture, when the browser can show it (SVG, PNG, JPG) */
  artworkUrl: string | null;
};

/**
 * The upload's progress, in a window over the page the customer was on. "Keep browsing"
 * folds it into a small button in the corner; the work carries on either way. When the
 * preview is ready the window shows it with its figures and the way on to the download.
 */
export function DigitizeOverlay({ tracked, onClose }: { tracked: Tracked; onClose: () => void }) {
  const { job, offset, error } = useJob(tracked.jobId);
  const view = useProgressView(job, offset);
  const [folded, setFolded] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const failed = job?.status === "failed";
  const ended = view.finished || failed;

  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (!folded && !d.open) d.showModal();
    if (folded && d.open) d.close();
  }, [folded]);

  const m = job?.stitch_metadata;
  const minutes = m?.estimated_time_seconds ? Math.max(1, Math.round(m.estimated_time_seconds / 60)) : null;
  const preview = `/preview/${tracked.jobId}`;

  return (
    <>
      {folded && (
        <button type="button" className="progress-chip" onClick={() => setFolded(false)}>
          {ended ? <span className="progress-chip-dot" aria-hidden="true" /> : <span className="progress-chip-spin" aria-hidden="true" />}
          <span>
            {failed ? "Your design needs a look" : view.finished ? "Your preview is ready" : <>Digitizing… <span className="num">{view.percent}%</span></>}
          </span>
        </button>
      )}
      <dialog
        ref={dialog}
        className="progress-dialog"
        aria-labelledby="progress-title"
        // Esc and a click outside fold the window away; they never cancel the work.
        onCancel={(e) => {
          e.preventDefault();
          setFolded(true);
        }}
        onClick={(e) => {
          if (e.target === dialog.current) setFolded(true);
        }}
      >
        <header className="progress-head">
          <div className="min-w-0">
            <p className="progress-file">{tracked.name}</p>
            <p className="progress-summary">{view.finished ? `Finished in ${clock(view.elapsed)}` : tracked.summary}</p>
          </div>
          <div className="flex shrink-0 gap-2">
            {ended ? (
              <button type="button" className="btn-secondary" onClick={onClose}>Start another</button>
            ) : (
              <button type="button" className="btn-secondary" onClick={() => setFolded(true)}>Keep browsing</button>
            )}
          </div>
        </header>

        <div className="progress-body">
          <div className="progress-canvas">
            {view.finished && job?.watermarked_preview_url ? (
              <>
                {/* eslint-disable-next-line @next/next/no-img-element -- the engine's picture, any size */}
                <img className="progress-preview" src={job.watermarked_preview_url} alt="Stitch preview of your design (watermarked)" />
                <p className="progress-caption">The stitch engine&apos;s preview of your design.</p>
              </>
            ) : (
              <>
                <div className="progress-hoop" style={{ "--sewn": `${view.percent}%` } as React.CSSProperties}>
                  {tracked.artworkUrl ? (
                    // eslint-disable-next-line @next/next/no-img-element -- the customer's own file, from memory
                    <img src={tracked.artworkUrl} alt="Your artwork" />
                  ) : (
                    <span className="progress-hoop-name">{tracked.name}</span>
                  )}
                  {!ended && <span className="progress-needle" aria-hidden="true" />}
                </div>
                <p className="progress-caption">
                  {tracked.artworkUrl ? "Your artwork on the hoop." : "Your design is on the hoop."} The stitch preview takes its place when it is ready.
                </p>
              </>
            )}
          </div>

          <div className="progress-side">
            {failed ? (
              <>
                <h2 id="progress-title" className="progress-title">We couldn&apos;t digitize this design</h2>
                <p className="mt-3 text-ink-2">{job?.error_message}</p>
                <Link href={preview} onClick={onClose} className="btn-primary mt-6 min-h-13 w-full">See what you can try</Link>
              </>
            ) : view.finished ? (
              <>
                <p className="progress-badge"><i aria-hidden="true" />Preview ready</p>
                <h2 id="progress-title" className="progress-title mt-3">Your design is digitized</h2>
                <dl className="progress-figures">
                  <div>
                    <dt>Stitches</dt>
                    <dd className="num">{m?.stitch_count?.toLocaleString("en-US") ?? "–"}</dd>
                  </div>
                  {minutes && (
                    <div>
                      <dt>Sew time</dt>
                      <dd className="num">about {minutes} min</dd>
                    </div>
                  )}
                  {m && (
                    <div>
                      <dt>Size</dt>
                      <dd className="num">{fromMm(Number(m.width_mm), "in").toFixed(2)} × {fromMm(Number(m.height_mm), "in").toFixed(2)} in</dd>
                    </div>
                  )}
                  {m?.color_stops && m.color_stops.length > 0 && (
                    <div>
                      <dt>Thread</dt>
                      <dd className="flex items-center gap-1.5">
                        {[...new Set(m.color_stops.map((c) => c.color))].slice(0, 6).map((c) => (
                          <span key={c} className="run-strip-swatch" style={{ background: c }} />
                        ))}
                        <span className="num">{new Set(m.color_stops.map((c) => c.color)).size} colors</span>
                      </dd>
                    </div>
                  )}
                </dl>
                <Link href={preview} onClick={onClose} className="btn-primary mt-5 min-h-13 w-full text-lg">See your preview and download</Link>
                <p className="mt-3 text-center text-sm text-muted">DST, PES, EXP and JEF in one zip.</p>
              </>
            ) : (
              <>
                <h2 id="progress-title" className="progress-title">Digitizing your design</h2>
                <DigitizeProgress view={view} mode={job?.mode} />
                {error && <p role="alert" className="mt-3 text-sm font-semibold text-thread">{error}</p>}
              </>
            )}
          </div>
        </div>
      </dialog>
    </>
  );
}
