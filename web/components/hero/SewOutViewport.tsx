"use client";
import type { useSplitSlider } from "@/hooks/useSplitSlider";
import { F, FH, FW, HANDLE_Y, MM, S, T, VB } from "@/lib/hero/cad";
import { WolfMascotSvg } from "./WolfMascotSvg";

const pct = (v: number, of: number) => `${(v / of) * 100}%`;

function Rulers() {
  const ticks: React.ReactNode[] = [];
  const step = 2 / MM; // every 2 mm, longer every 10 mm
  for (let i = 0, x = F.x0; x <= F.x1 + 0.1; i++, x += step) {
    const len = i % 5 === 0 ? 11 : 5;
    ticks.push(<line key={`t${i}`} x1={x} x2={x} y1={F.y0} y2={F.y0 - len} />, <line key={`b${i}`} x1={x} x2={x} y1={F.y1} y2={F.y1 + len} />);
  }
  for (let i = 0, y = F.y0; y <= F.y1 + 0.1; i++, y += step) {
    const len = i % 5 === 0 ? 11 : 5;
    ticks.push(<line key={`l${i}`} x1={F.x0} x2={F.x0 - len} y1={y} y2={y} />);
  }
  return (
    <g stroke="rgba(148,163,184,0.55)" strokeWidth="1" shapeRendering="crispEdges">
      <path d={`M${F.x0} ${F.y0}H${F.x1}M${F.x0} ${F.y1}H${F.x1}M${F.x0} ${F.y0}V${F.y1}`} stroke="rgba(148,163,184,0.7)" />
      <path d={`M${F.x1} ${F.y0}v10M${F.x1} ${F.y1}v-10`} stroke="rgba(148,163,184,0.7)" />
      {ticks}
    </g>
  );
}

/**
 * The sample on the hoop, with true millimetre rulers. Left of the gold needle bar is the
 * stitch engine's render; right of it is the artwork that went in. The bar drags.
 */
export function SewOutViewport({
  slider,
  stitches,
  onGrab,
}: {
  slider: ReturnType<typeof useSplitSlider>;
  /** Stitches sewn up to the bar. */
  stitches: number;
  /** The visitor took hold of the bar: stop the opening run. */
  onGrab: () => void;
}) {
  const { value, dragging, trackProps, handleProps } = slider;
  const splitX = F.x0 + (FW * value) / 100;

  return (
    <div className="sewout select-none">
      <svg viewBox={`0 0 ${VB.w} ${VB.h}`} className="absolute inset-0 h-full w-full overflow-visible" aria-hidden="true">
        <defs>
          <pattern id="sewout-grid" width={2 / MM} height={2 / MM} patternUnits="userSpaceOnUse" x={F.x0} y={F.y0}>
            <path d={`M${2 / MM} 0H0V${2 / MM}`} fill="none" stroke="rgba(142,155,255,0.07)" strokeWidth="1" />
          </pattern>
          <pattern id="sewout-grid-major" width={10 / MM} height={10 / MM} patternUnits="userSpaceOnUse" x={F.x0} y={F.y0}>
            <path d={`M${10 / MM} 0H0V${10 / MM}`} fill="none" stroke="rgba(142,155,255,0.14)" strokeWidth="1" />
          </pattern>
          <clipPath id="sewout-clip-stitch">
            <rect x={F.x0} y={F.y0} width={splitX - F.x0} height={FH} />
          </clipPath>
          <clipPath id="sewout-clip-art">
            <rect x={splitX} y={F.y0} width={F.x1 - splitX} height={FH} />
          </clipPath>
          <filter id="hero-stitch-shadow" x="-10%" y="-10%" width="120%" height="120%">
            <feDropShadow dx="0" dy="2.5" stdDeviation="2.2" floodColor="#000" floodOpacity="0.65" />
          </filter>
        </defs>

        <Rulers />

        {/* The artwork that went in */}
        <g clipPath="url(#sewout-clip-art)">
          <rect x={F.x0} y={F.y0} width={FW} height={FH} fill="rgba(8,11,16,0.42)" />
          <rect x={F.x0} y={F.y0} width={FW} height={FH} fill="url(#sewout-grid)" />
          <rect x={F.x0} y={F.y0} width={FW} height={FH} fill="url(#sewout-grid-major)" />
          <g transform={`translate(${T.x} ${T.y}) scale(${S})`}>
            <WolfMascotSvg mode="vector" nodeScale={S} />
          </g>
        </g>

        {/* What came out: the engine's render */}
        <g clipPath="url(#sewout-clip-stitch)">
          <g transform={`translate(${T.x} ${T.y}) scale(${S})`}>
            <WolfMascotSvg mode="stitched" />
          </g>
        </g>

        {/* Needle bar */}
        <line x1={splitX} x2={splitX} y1={F.y0 - 14} y2={F.y1 + 14} stroke="var(--color-gold)" strokeWidth="2.5" />
      </svg>

      <div className="sewout-caption absolute text-left" style={{ left: pct(F.x0 + 14, VB.w), bottom: pct(VB.h - F.y1 + 10, VB.h) }}>
        <b>Stitches out</b>
        <span>The stitch engine&apos;s preview</span>
      </div>
      <div className="sewout-caption absolute text-right" style={{ right: pct(VB.w - F.x1 + 14, VB.w), bottom: pct(VB.h - F.y1 + 10, VB.h) }}>
        <b>Art in</b>
        <span>A flat logo file (SVG)</span>
      </div>

      {/* Drag surface and handle */}
      <div
        {...trackProps}
        onPointerDown={(e) => {
          onGrab();
          trackProps.onPointerDown(e);
        }}
        className={`absolute touch-pan-y ${dragging ? "cursor-grabbing" : "cursor-ew-resize"}`}
        style={{ left: pct(F.x0, VB.w), top: pct(F.y0, VB.h), width: pct(FW, VB.w), height: pct(FH, VB.h) }}
      >
        <span
          {...handleProps}
          onKeyDown={(e) => {
            onGrab();
            handleProps.onKeyDown(e);
          }}
          aria-label="Move the needle bar to compare the stitches with the artwork"
          aria-valuetext={`${Math.round(value)}% stitched, ${stitches.toLocaleString("en-US")} stitches`}
          className="sewout-handle absolute grid -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-gold text-gold-ink"
          style={{ left: `${value}%`, top: pct(HANDLE_Y - F.y0, FH) }}
        >
          <span className="sewout-count num" aria-hidden="true">{stitches.toLocaleString("en-US")} st</span>
          <svg viewBox="0 0 24 24" className="size-[55%]" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
            <path d="m9 6-6 6 6 6M15 6l6 6-6 6" />
          </svg>
        </span>
      </div>
    </div>
  );
}
