"use client";
import { useCallback, useEffect, useRef } from "react";
import { useSplitSlider } from "@/hooks/useSplitSlider";
import { F, FW, sewnShare } from "@/lib/hero/cad";
import { SAMPLE_RUN } from "@/lib/hero/sample-run";
import { money, quote } from "@/lib/pricing";
import { fromMm } from "@/lib/units";
import { SewOutViewport } from "./SewOutViewport";

/** Where the needle bar rests: most of the design sewn, a slice of artwork still showing. */
const REST = 62;
const RUN_MS = 2600;

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.round(seconds) % 60).padStart(2, "0")}`;
const PRICE = quote(SAMPLE_RUN.widthMm, SAMPLE_RUN.heightMm, "standard", false);

/**
 * The hero's picture and its read-out. The photo is a 2000 x 1125 "stage" and the viewport is
 * placed in % of it, so the sample stays on the hoop however the photo is cropped. When the
 * page opens the needle bar sews across once; the read-out below counts along with it.
 */
export function HeroStage({ children }: { children: React.ReactNode }) {
  const slider = useSplitSlider(REST);
  const { setValue } = slider;
  const frame = useRef(0);
  const stop = useCallback(() => cancelAnimationFrame(frame.current), []);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const start = performance.now() + 300;
    const tick = (now: number) => {
      const k = Math.min(1, Math.max(0, (now - start) / RUN_MS));
      setValue(REST * (1 - Math.pow(1 - k, 3)));
      if (k < 1) frame.current = requestAnimationFrame(tick);
    };
    frame.current = requestAnimationFrame(tick);
    return stop;
  }, [setValue, stop]);

  const share = sewnShare(F.x0 + (FW * slider.value) / 100);
  const stitches = Math.round(SAMPLE_RUN.stitches * share);

  return (
    <>
      <div className="hero-main">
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
            <SewOutViewport slider={slider} stitches={stitches} onGrab={stop} />
          </div>
          <div className="hero-scrim" aria-hidden="true" />
        </div>
        {children}
      </div>

      <dl className="run-strip" aria-label="The sample's figures, from one run of the stitch engine">
        <div>
          <dt>Stitches sewn</dt>
          <dd className="num run-strip-big">{stitches.toLocaleString("en-US")}</dd>
          <dd className="num">of {SAMPLE_RUN.stitches.toLocaleString("en-US")}</dd>
        </div>
        <div>
          <dt>Sew time</dt>
          <dd className="num run-strip-big">{clock(SAMPLE_RUN.sewSeconds * share)}</dd>
          <dd className="num">of about {Math.round(SAMPLE_RUN.sewSeconds / 60)} min</dd>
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
        {PRICE && (
          <div className="run-strip-price">
            <dt>This design costs</dt>
            <dd className="num run-strip-big">{money(PRICE.totalCents)}</dd>
            <dd>{PRICE.tierLabel}, flat</dd>
          </div>
        )}
      </dl>
    </>
  );
}
