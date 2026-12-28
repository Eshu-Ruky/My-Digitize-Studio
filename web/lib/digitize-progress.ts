import type { Job } from "./api";

/**
 * The customer's view of a job in progress. The first step is the wait for a worker; the
 * other six are the stages the worker reports (STAGES in api/app/services/digitizer.py).
 * `expect` is a usual length in seconds: it only sets the pace of the bar inside a step and
 * each step's share of it. Which step is running, and how long the finished ones took,
 * always come from the worker. The lengths are from one job timed on the live site
 * (the wolf sample at 4 in, 2026-12-28, 3:35 in all); time more jobs before trusting them far.
 */
export const STEPS = [
  { key: "start", label: "Starting the stitch engine", note: "A worker picks your design up", expect: 10 },
  { key: "read", label: "Reading your artwork", note: "Shapes and colors are taken from your file and sized", expect: 5 },
  { key: "stitches", label: "Choosing stitch types", note: "Satin for narrow shapes, fill for wide ones", expect: 28 },
  { key: "order", label: "Planning the sewing order and trims", note: "Fewer jumps means fewer threads to cut", expect: 8 },
  { key: "check", label: "Checking for loose threads between parts", note: "The stitch file is read back and checked", expect: 84 },
  { key: "preview", label: "Sewing the preview", note: "The picture you are about to see", expect: 80 },
  { key: "files", label: "Writing your machine file", note: "Almost there", expect: 2 },
] as const;

export type StepView = { key: string; label: string; note: string; state: "done" | "now" | "todo"; seconds: number | null };
export type ProgressView = {
  steps: StepView[];
  /** 0 to 100 */
  percent: number;
  /** seconds since the upload */
  elapsed: number;
  /** a rough number of seconds still to go, or null when there is nothing to base one on */
  left: number | null;
  finished: boolean;
};

const TOTAL = STEPS.reduce((sum, s) => sum + s.expect, 0);
const seconds = (fromIso: string, toMs: number) => Math.max(0, (toMs - Date.parse(fromIso)) / 1000);

/**
 * `now` is the API's clock in milliseconds (this device's clock plus the offset measured
 * when the job was last fetched), so a device with a wrong clock still counts right.
 */
export function progressView(job: Job | null, now: number): ProgressView {
  const p = job?.progress ?? null;
  const finished = job?.status === "preview_ready";
  const took = new Map<string, number>((p?.done ?? []).map((d) => [d.stage, d.seconds]));
  if (job && p) took.set("start", seconds(job.created_at, Date.parse(p.started_at)));

  // The step that is running, and for how long.
  let current: string | null = null;
  let running = 0;
  if (!finished) {
    if (!job || job.status === "queued") {
      current = "start";
      running = job ? seconds(job.created_at, now) : 0;
    } else if (p?.stage) {
      current = p.stage;
      running = seconds(p.stage_started_at, now);
    }
  }
  const at = STEPS.findIndex((s) => s.key === current);

  let done = 0; // expected seconds behind us
  const steps: StepView[] = STEPS.map((s, i) => {
    const isDone = finished || took.has(s.key) || (at >= 0 && i < at);
    if (isDone) done += s.expect;
    return { key: s.key, label: s.label, note: s.note, seconds: took.get(s.key) ?? null, state: isDone ? "done" : s.key === current ? "now" : "todo" };
  });

  // Inside the running step the bar moves evenly to nine tenths of the step over its usual
  // length, then creeps on without reaching the end until the worker says the step is done.
  const step = at >= 0 ? STEPS[at] : null;
  const x = step ? running / step.expect : 0;
  const inside = step ? step.expect * (x <= 1 ? 0.9 * x : 0.9 + 0.09 * (1 - Math.exp(1 - x))) : 0;
  const percent = finished ? 100 : Math.min(99, Math.round(((done + inside) / TOTAL) * 100));

  // Time left: what is usual for the rest, stretched by how this job's finished steps compared.
  let left: number | null = null;
  if (!finished && step) {
    const usual = [...took.keys()].reduce((sum, k) => sum + (STEPS.find((s) => s.key === k)?.expect ?? 0), 0);
    const real = [...took.values()].reduce((sum, v) => sum + v, 0);
    const pace = usual > 0 ? Math.min(6, Math.max(0.5, real / usual)) : 1;
    left = (TOTAL - done - inside) * pace;
  }

  const end = finished && p?.finished_at ? Date.parse(p.finished_at) : now;
  return { steps, percent, left, finished, elapsed: job ? seconds(job.created_at, end) : 0 };
}

/** "0:41" */
export const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s) % 60).padStart(2, "0")}`;

/** "about 35 s left", in steps a person would say. */
export function leftLabel(left: number | null): string {
  if (left === null) return "";
  if (left < 8) return "almost done";
  if (left < 90) return `about ${Math.max(10, Math.round(left / 5) * 5)} s left`;
  return `about ${Math.round(left / 60)} min left`;
}
