"use client";
import { useEffect, useState } from "react";
import type { Job } from "@/lib/api";
import { clock, leftLabel, progressView, type ProgressView } from "@/lib/digitize-progress";

/** The view of a job at this moment, refreshed twice a second so the bar and the clock keep moving. */
export function useProgressView(job: Job | null, offset: number): ProgressView {
  const [now, setNow] = useState(() => Date.now());
  const live = !job || job.status === "queued" || job.status === "processing";
  useEffect(() => {
    if (!live) return;
    const t = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(t);
  }, [live]);
  return progressView(job, now + offset);
}

function Tick() {
  return (
    <svg viewBox="0 0 12 12" className="size-3" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="m2.5 6.5 2.4 2.4 4.6-5.4" />
    </svg>
  );
}

/**
 * The bar and the list of steps for a job that is being digitized. The step that is
 * running and the time each finished step took come from the worker; nothing here is on a timer
 * of its own except the creep of the bar inside a step.
 */
export function DigitizeProgress({ view, mode }: { view: ProgressView; mode?: Job["mode"] }) {
  const current = view.steps.find((s) => s.state === "now");
  return (
    <div className="progress">
      <div className="progress-bar" role="progressbar" aria-label="Digitizing your design" aria-valuemin={0} aria-valuemax={100} aria-valuenow={view.percent}>
        <i style={{ width: `${view.percent}%` }} />
      </div>
      <p className="progress-meta num">
        <b>{view.percent}%</b>
        <span>
          {clock(view.elapsed)} so far{view.left !== null && ` · ${leftLabel(view.left)}`}
        </span>
      </p>
      {/* read out once per step, not on every tick of the clock */}
      <p className="visually-hidden" role="status" aria-live="polite">{current ? `${current.label}…` : ""}</p>
      <ol className="progress-steps">
        {view.steps.map((s) => (
          <li key={s.key} data-state={s.state}>
            <span className="progress-dot" aria-hidden="true">{s.state === "done" && <Tick />}</span>
            <span>
              <span className="progress-label">{s.label}</span>
              {s.state === "now" && <span className="progress-note">{s.note}</span>}
              <span className="visually-hidden">{s.state === "done" ? " (done)" : s.state === "now" ? " (in progress)" : " (not started)"}</span>
            </span>
            <span className="progress-time num">{s.state === "done" && s.seconds !== null ? clock(s.seconds) : ""}</span>
          </li>
        ))}
      </ol>
      <p className="progress-tip">
        <b>Tip:</b>{" "}
        {mode === "3d_puff"
          ? "the machine stops before the puff parts so you can lay the foam."
          : "a preview cannot show how your fabric pulls. Sew a test on scrap fabric before a production run."}
      </p>
    </div>
  );
}
