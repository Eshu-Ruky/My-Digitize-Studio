import { SAMPLE_RUN } from "@/lib/hero/sample-run";

const fmt = (n: number) => n.toLocaleString("en-US");
const minutes = Math.round(SAMPLE_RUN.sewSeconds / 60);
const dMin = Math.min(...SAMPLE_RUN.density);
const dMax = Math.max(...SAMPLE_RUN.density);

/** Blue (light) -> emerald -> red (dense), for the density strip. */
function heat(v: number) {
  const t = (v - dMin) / (dMax - dMin);
  const stops = [
    [0, [59, 91, 219]],
    [0.5, [52, 211, 153]],
    [0.8, [250, 204, 21]],
    [1, [239, 68, 68]],
  ] as const;
  for (let i = 1; i < stops.length; i++) {
    const [t1, c1] = stops[i];
    const [t0, c0] = stops[i - 1];
    if (t <= t1) {
      const k = (t - t0) / (t1 - t0);
      return `rgb(${c0.map((c, j) => Math.round(c + (c1[j] - c) * k)).join(",")})`;
    }
  }
  return "rgb(239,68,68)";
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="hud-card">
      <h3 className="hud-title">{title}</h3>
      <div className="hud-body">{children}</div>
    </section>
  );
}

/**
 * Four read-outs from the real engine run of the wolf sample. `overlay` floats over the
 * hoop on wide screens; `grid` is the 2 x 2 block under the viewport on smaller ones.
 */
export function TelemetryHud({ variant, className = "" }: { variant: "overlay" | "grid"; className?: string }) {
  return (
    <div className={`hud hud--${variant} ${className}`} aria-label="Sample run read-outs">
      <Card title="Stitch telemetry">
        <p className="num">{fmt(SAMPLE_RUN.stitches)} stitches</p>
        <p>{SAMPLE_RUN.threads.length} Colors</p>
        <p className="num">{SAMPLE_RUN.widthMm} × {SAMPLE_RUN.heightMm} mm</p>
        <p className="num">≈{minutes} min sew time</p>
      </Card>
      <Card title="Target machine">
        <p>Tajima <span className="num">{SAMPLE_RUN.format}</span> | Flat hooping</p>
        <p className="hud-dim">.PES .EXP .JEF in the zip</p>
      </Card>
      <Card title="Thread specs">
        <ul className="m-0 list-none p-0">
          {SAMPLE_RUN.threads.map((t) => (
            <li key={t.hex} className="flex items-center gap-2">
              <span className="hud-swatch" style={{ background: t.hex }} />
              <span>{t.name}</span>
              <span className="num hud-dim ml-auto">{t.hex}</span>
            </li>
          ))}
        </ul>
      </Card>
      <Card title="Density analysis">
        <div className="hud-heat" role="img" aria-label={`Stitch density across the design, ${dMin} to ${dMax} stitches per square centimetre`}>
          {SAMPLE_RUN.density.map((v, i) => (
            <i key={i} style={{ background: heat(v) }} />
          ))}
        </div>
        <div className="hud-ticks" aria-hidden="true">
          {Array.from({ length: 7 }, (_, i) => <i key={i} />)}
        </div>
        <p className="num hud-dim flex justify-between"><span>{dMin}</span><span>st/cm²</span><span>{dMax}</span></p>
      </Card>
    </div>
  );
}
