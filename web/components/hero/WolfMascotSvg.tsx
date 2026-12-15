import { WOLF_BOUNDS, WOLF_SHAPES } from "@/lib/hero/wolf";

const pts = (p: [number, number][]) => p.map(([x, y]) => `${x},${y}`).join(" ");

/** Node squares sit on the outline and the main shapes; the rest stay clean. */
const NODE_SHAPES = new Set(["outline", "mask", "muzzle", "cheek-l"]);

/**
 * The wolf mascot in the artwork's own coordinates (viewBox 0 0 400 420).
 * `vector`: flat fills in CAD wireframe mode, with Bézier anchor squares on the vertices.
 * `stitched`: the real engine render of the same artwork, laid over the shapes' bounds.
 */
export function WolfMascotSvg({ mode, nodeScale = 1 }: { mode: "vector" | "stitched"; nodeScale?: number }) {
  if (mode === "stitched") {
    return (
      <g>
        <image
          href="/hero/wolf-stitched.png"
          x={WOLF_BOUNDS.x}
          y={WOLF_BOUNDS.y}
          width={WOLF_BOUNDS.w}
          height={WOLF_BOUNDS.h}
          preserveAspectRatio="none"
          filter="url(#hero-stitch-shadow)"
        />
      </g>
    );
  }
  const n = 7 / nodeScale;
  return (
    <g>
      {WOLF_SHAPES.map((s) => (
        <polygon key={s.id} points={pts(s.points)} fill={s.fill} fillOpacity={0.94} />
      ))}
      {WOLF_SHAPES.filter((s) => NODE_SHAPES.has(s.id)).map((s) => (
        <polygon key={`w-${s.id}`} points={pts(s.points)} fill="none" stroke="var(--color-periwinkle)" strokeWidth={1.2 / nodeScale} strokeOpacity={0.9} />
      ))}
      {WOLF_SHAPES.filter((s) => NODE_SHAPES.has(s.id)).flatMap((s) =>
        s.points.map(([x, y], i) => (
          <rect
            key={`${s.id}-${i}`}
            x={x - n / 2}
            y={y - n / 2}
            width={n}
            height={n}
            fill={i % 3 === 0 ? "var(--color-periwinkle)" : "#F8FAFC"}
            stroke="#0A0D12"
            strokeWidth={0.8 / nodeScale}
          />
        )),
      )}
    </g>
  );
}
