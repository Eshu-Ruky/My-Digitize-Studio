import type { Job } from "@/lib/api";
import { FORMATS } from "@/lib/config";
import { formatSize } from "@/lib/units";

export function StitchDetails({ job }: { job: Job }) {
  const m = job.stitch_metadata;
  if (!m) return null;
  const format = FORMATS.find((f) => f.id === job.output_format)?.label ?? job.output_format.toUpperCase();
  const minutes = m.estimated_time_seconds ? Math.max(1, Math.round(m.estimated_time_seconds / 60)) : null;
  return (
    <div>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-base">
        <div>
          <dt className="text-sm text-muted">Stitch count</dt>
          <dd className="text-lg font-bold">{m.stitch_count?.toLocaleString("en-US") ?? "–"}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted">Style</dt>
          <dd className="text-lg font-bold">{job.mode === "3d_puff" ? "3D Puff" : "Standard Flat"}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted">Width</dt>
          <dd className="font-semibold">{formatSize(Number(m.width_mm))}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted">Height</dt>
          <dd className="font-semibold">{formatSize(Number(m.height_mm))}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted">File format</dt>
          <dd className="font-semibold">{format}</dd>
        </div>
        {minutes && (
          <div>
            <dt className="text-sm text-muted">Sewing time (approx.)</dt>
            <dd className="font-semibold">{minutes} min</dd>
          </div>
        )}
        {m.thread && (
          <>
            <div>
              <dt className="text-sm text-muted">Thread weight</dt>
              <dd className="font-semibold">{m.thread.weights.map((w) => `${w} wt`).join(" and ")}</dd>
            </div>
            <div>
              <dt className="text-sm text-muted">Needle size</dt>
              <dd className="font-semibold">{m.thread.needle}</dd>
            </div>
          </>
        )}
      </dl>
      {m.color_stops?.length > 0 && (
        <div className="mt-4">
          <h3 className="text-sm text-muted">Thread colors, in sewing order</h3>
          <ol className="mt-2 space-y-1">
            {m.color_stops.map((c, i) => (
              <li key={i} className="flex items-center gap-3">
                <span aria-hidden className="h-5 w-5 rounded border border-line" style={{ background: c.color }} />
                <span className="font-semibold">{i + 1}.</span>
                <code>{c.color}</code>
                {c.weight && <span className="whitespace-nowrap text-sm font-semibold">{c.weight} wt</span>}
                <span className="text-sm text-muted">{c.stitches?.toLocaleString("en-US")} stitches</span>
              </li>
            ))}
          </ol>
          {job.mode === "3d_puff" && (
            <p className="mt-2 text-sm text-muted">The machine stops before the puff parts so you can lay the foam.</p>
          )}
        </div>
      )}
      {needsFineThread(job) && (
        <p className="mt-4 rounded-md border border-line bg-paper p-3 text-sm">
          <strong>60 wt is a thinner thread that keeps small details crisp.</strong> Don&apos;t have any? You also get
          a version for regular 40 wt thread. Small details will look a little bolder in it.
        </p>
      )}
    </div>
  );
}

/** True when a color is spaced for thread finer than the regular 40 weight. */
export const needsFineThread = (job: Job) => job.stitch_metadata?.thread?.weights.some((w) => w > 40) ?? false;
