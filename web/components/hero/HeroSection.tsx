import { CALLOUTS } from "@/lib/hero/cad";
import { CadViewport } from "./CadViewport";
import { TelemetryHud } from "./TelemetryHud";
import { UploadCommandPanel } from "./UploadCommandPanel";

/*
 * Stage: the backdrop photo's own 2000 x 1125 frame. Everything over the hoop is placed
 * in % of it, so it stays on the hoop however the photo is cropped. On wide screens the
 * stage covers the hero (like object-cover, anchored 72% across); below that it sits in a
 * card, cropped to the hoop. Positions live in app/hero.css.
 */
export function HeroSection() {
  return (
    <section className="hero relative isolate overflow-hidden" aria-label="Upload your logo">
      <div className="hero-stage-wrap">
        <div className="hero-stage">
          {/* eslint-disable-next-line @next/next/no-img-element -- a fixed-ratio plate under % overlays; next/image adds nothing here */}
          <img
            src="/images/hero-machine-backdrop.jpg"
            alt=""
            fetchPriority="high"
            decoding="async"
            className="absolute inset-0 h-full w-full max-w-none object-cover"
          />
          <svg viewBox="0 0 2000 1125" className="pointer-events-none absolute inset-0 h-full w-full" aria-hidden="true">
            <path d="M1452 372 1470 520M1556 372 1508 498" stroke="rgba(226,232,240,0.45)" strokeWidth="1.6" fill="none" />
          </svg>
          <CadViewport className="absolute" />
          <TelemetryHud variant="overlay" />
        </div>
        <div className="hero-scrim" aria-hidden="true" />
      </div>

      <div className="hero-content container">
        <div className="hero-panel">
          <UploadCommandPanel />
        </div>
      </div>

      <div className="hero-below container xl:hidden">
        <ol className="cad-legend">
          {CALLOUTS.map((c, i) => (
            <li key={c.title}>
              <span className="cad-callout-num">{i + 1}</span>
              {c.title} {c.detail}
            </li>
          ))}
        </ol>
        <TelemetryHud variant="grid" />
      </div>
    </section>
  );
}
