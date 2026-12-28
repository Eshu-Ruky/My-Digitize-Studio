import { SAMPLE_RUN } from "@/lib/hero/sample-run";
import { fromMm } from "@/lib/units";
import { HeroFilm } from "./HeroFilm";
import { HeroHeadline } from "./HeroHeadline";
import { HeroUpload } from "./HeroUpload";

/**
 * The hero: the offer and the upload button on the left, the machine sewing the wolf
 * sample on the right, and under both a strip of that sample's figures. Layout lives in
 * app/hero.css.
 */
export function HeroSection() {
  return (
    <section className="hero" aria-label="Embroidery digitizing">
      <div className="hero-main">
        <div className="hero-copy">
          <p className="hero-pill">
            <svg viewBox="0 0 20 20" className="size-4 shrink-0" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
              <circle cx="5" cy="5.5" r="2.3" /><circle cx="5" cy="14.5" r="2.3" /><path d="m7 7 10 7.5M7 13l10-7.5" />
            </svg>
            Your first design is free when you sign in
          </p>
          <HeroHeadline />
          <p className="hero-sub">
            Upload a logo or type a name. In a minute or two you see every stitch, the count and the size.
            Like it? Sign in with Google or your email and download the file your machine reads.
          </p>
          <HeroUpload />
          <ul className="hero-facts">
            <li>Stitch preview is free</li>
            <li>No account needed to preview</li>
            <li>No card needed</li>
          </ul>
        </div>
        <HeroFilm />
      </div>

      <dl className="run-strip" aria-label="The figures of the wolf sample in the film, read from its stitch file">
        <div>
          <dt>Stitches</dt>
          <dd className="num run-strip-big">{SAMPLE_RUN.stitches.toLocaleString("en-US")}</dd>
          <dd>in the wolf on the hoop</dd>
        </div>
        <div>
          <dt>Size</dt>
          <dd className="num run-strip-big">{SAMPLE_RUN.widthMm} × {SAMPLE_RUN.heightMm} mm</dd>
          <dd className="num">{fromMm(SAMPLE_RUN.widthMm, "in").toFixed(2)} × {fromMm(SAMPLE_RUN.heightMm, "in").toFixed(2)} in</dd>
        </div>
        <div>
          <dt>Thread</dt>
          <dd className="run-strip-big flex items-center gap-1.5">
            {SAMPLE_RUN.threads.map((t) => (
              <span key={t.name} className="run-strip-swatch" style={{ background: t.hex }} />
            ))}
            <span className="num">{SAMPLE_RUN.threads.length} colors</span>
          </dd>
          <dd>{SAMPLE_RUN.threads.map((t) => t.name).join(", ")}</dd>
        </div>
        <div>
          <dt>Machine file</dt>
          <dd className="num run-strip-big">{SAMPLE_RUN.format}</dd>
          <dd className="num">.PES .EXP .JEF in the zip</dd>
        </div>
        <div className="run-strip-price">
          <dt>Your first design</dt>
          <dd className="run-strip-big">Free</dd>
          <dd>when you sign in</dd>
        </div>
      </dl>
    </section>
  );
}
