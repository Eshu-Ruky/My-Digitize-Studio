"use client";
import { useSplitSlider } from "@/hooks/useSplitSlider";
import { WolfMascotSvg } from "./WolfMascotSvg";

import { CALLOUTS, F, FH, FW, HANDLE_Y, MM, S, T, VB } from "@/lib/hero/cad";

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

function Crosshair({ x, y }: { x: number; y: number }) {
  return (
    <g stroke="var(--color-periwinkle)" strokeWidth="1.4" fill="none" opacity="0.85">
      <circle cx={x} cy={y} r="8" />
      <path d={`M${x - 13} ${y}h26M${x} ${y - 13}v26`} />
    </g>
  );
}

/** CAD workspace over the hoop: rulers, crosshairs and the vector/stitch split lens. */
export function CadViewport({ className = "" }: { className?: string }) {
  const { value, dragging, trackProps, handleProps } = useSplitSlider(50);
  const splitX = F.x0 + (FW * value) / 100;

  return (
    <div className={`cad-viewport select-none ${className}`}>
      <svg viewBox={`0 0 ${VB.w} ${VB.h}`} className="absolute inset-0 h-full w-full overflow-visible" aria-hidden="true">
        <defs>
          <pattern id="hero-cad-grid" width={2 / MM} height={2 / MM} patternUnits="userSpaceOnUse" x={F.x0} y={F.y0}>
            <path d={`M${2 / MM} 0H0V${2 / MM}`} fill="none" stroke="rgba(142,155,255,0.07)" strokeWidth="1" />
          </pattern>
          <pattern id="hero-cad-grid-major" width={10 / MM} height={10 / MM} patternUnits="userSpaceOnUse" x={F.x0} y={F.y0}>
            <path d={`M${10 / MM} 0H0V${10 / MM}`} fill="none" stroke="rgba(142,155,255,0.13)" strokeWidth="1" />
          </pattern>
          <clipPath id="hero-clip-vector">
            <rect x={F.x0} y={F.y0} width={splitX - F.x0} height={FH} />
          </clipPath>
          <clipPath id="hero-clip-stitch">
            <rect x={splitX} y={F.y0} width={F.x1 - splitX} height={FH} />
          </clipPath>
          <filter id="hero-stitch-shadow" x="-10%" y="-10%" width="120%" height="120%">
            <feDropShadow dx="0" dy="2.5" stdDeviation="2.2" floodColor="#000" floodOpacity="0.65" />
          </filter>
        </defs>

        <Rulers />

        {/* Vector input */}
        <g clipPath="url(#hero-clip-vector)">
          <rect x={F.x0} y={F.y0} width={FW} height={FH} fill="rgba(8,11,16,0.38)" />
          <rect x={F.x0} y={F.y0} width={FW} height={FH} fill="url(#hero-cad-grid)" />
          <rect x={F.x0} y={F.y0} width={FW} height={FH} fill="url(#hero-cad-grid-major)" />
          <g transform={`translate(${T.x} ${T.y}) scale(${S})`}>
            <WolfMascotSvg mode="vector" nodeScale={S} />
          </g>
          <g stroke="rgba(226,232,240,0.7)" strokeWidth="1.1" fill="none">
            {CALLOUTS.map((c) => (
              <g key={c.title}>
                <path d={`M196 ${c.y}H${c.y < 100 ? 222 : 210}L${c.node[0]} ${c.node[1]}`} />
                <rect x={c.node[0] - 4.5} y={c.node[1] - 4.5} width="9" height="9" fill="#F8FAFC" stroke="#0A0D12" />
              </g>
            ))}
            {/* Bézier handle on the apex node */}
            <path d={`M${CALLOUTS[0].node[0] - 52} 66H${CALLOUTS[0].node[0] + 52}`} stroke="rgba(226,232,240,0.6)" />
            <circle cx={CALLOUTS[0].node[0] - 52} cy="66" r="4" fill="rgba(226,232,240,0.8)" stroke="none" />
            <circle cx={CALLOUTS[0].node[0] + 52} cy="66" r="4" fill="rgba(226,232,240,0.8)" stroke="none" />
          </g>
        </g>

        {/* Stitch output: the engine's render */}
        <g clipPath="url(#hero-clip-stitch)">
          <g transform={`translate(${T.x} ${T.y}) scale(${S})`}>
            <WolfMascotSvg mode="stitched" />
          </g>
        </g>

        <Crosshair x={145} y={HANDLE_Y} />
        <Crosshair x={688} y={HANDLE_Y} />
        <path d={`M${F.x0} ${HANDLE_Y}H${F.x0 + 60}M${F.x1 - 60} ${HANDLE_Y}H${F.x1}`} stroke="rgba(142,155,255,0.5)" strokeWidth="1" />

        {/* Split line */}
        <line x1={splitX} x2={splitX} y1={F.y0 - 14} y2={F.y1 + 14} stroke="var(--color-periwinkle)" strokeWidth="2.5" className="hero-pulse-line" />
      </svg>

      {/* Coordinate read-outs */}
      <span className="cad-label absolute top-0 -translate-x-1/2" style={{ left: pct(splitX, VB.w) }}>X: +{(((splitX - F.x0) * MM)).toFixed(1)}mm</span>
      <span className="cad-label absolute bottom-0 -translate-x-1/2" style={{ left: pct(splitX, VB.w) }}>X: +{(((splitX - F.x0) * MM)).toFixed(1)}mm</span>
      <span className="cad-label absolute left-0 -translate-x-1/2 -rotate-90" style={{ top: pct(HANDLE_Y + 40, VB.h) }}>Y: +{((HANDLE_Y - F.y0) * MM).toFixed(1)}mm</span>

      {/* Callouts: text on wide screens, numbers below that */}
      {CALLOUTS.map((c, i) => (
        <span
          key={c.title}
          className="cad-callout absolute -translate-y-1/2 text-right"
          style={{ right: pct(VB.w - 192, VB.w), top: pct(c.y, VB.h), opacity: c.node[0] < splitX ? 1 : 0.25 }}
        >
          <span className="max-xl:hidden">{c.title}<br />{c.detail}</span>
          <span className="cad-callout-num xl:hidden">{i + 1}</span>
        </span>
      ))}

      <div className="cad-caption absolute text-left" style={{ left: pct(54, VB.w), bottom: pct(VB.h - F.y1 + 10, VB.h) }}>
        <b>Vector input</b>
        <span className="max-sm:hidden">Original 2D vector logo (.SVG)</span>
      </div>
      <div className="cad-caption absolute text-right" style={{ right: pct(VB.w - F.x1 + 14, VB.w), bottom: pct(VB.h - F.y1 + 10, VB.h) }}>
        <b>Stitch output</b>
        <span className="max-sm:hidden">Real engine preview</span>
      </div>

      {/* Drag surface and handle */}
      <div
        {...trackProps}
        className={`absolute touch-pan-y ${dragging ? "cursor-grabbing" : "cursor-ew-resize"}`}
        style={{ left: pct(F.x0, VB.w), top: pct(F.y0, VB.h), width: pct(FW, VB.w), height: pct(FH, VB.h) }}
      >
        <span
          {...handleProps}
          aria-label="Compare the vector artwork with the stitched result"
          className="hero-split-handle absolute grid -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-periwinkle text-gold-ink"
          style={{ left: `${value}%`, top: pct(HANDLE_Y - F.y0, FH) }}
        >
          <svg viewBox="0 0 24 24" className="size-[55%]" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
            <path d="m9 6-6 6 6 6M15 6l6 6-6 6" />
          </svg>
        </span>
      </div>
    </div>
  );
}
