/**
 * Sample designs, threads and fabrics for the sample studio on the home page.
 * Geometry is in millimetres at each design's base width.
 */

export type StitchType = "tatami" | "satin" | "run" | "puff";

export const STITCH_TYPES: { id: StitchType; label: string }[] = [
  { id: "tatami", label: "Tatami fill" },
  { id: "satin", label: "Satin column" },
  { id: "run", label: "Running stitch" },
  { id: "puff", label: "3D puff foam" },
];

export type ThreadId = "navy" | "red" | "gold" | "ecru" | "forest" | "sky" | "black";

/** Each thread names its colour token and the utility that paints its swatch. */
export const THREADS: { id: ThreadId; label: string; token: string; swatch: string }[] = [
  { id: "navy", label: "Navy", token: "--color-thread-navy", swatch: "bg-thread-navy" },
  { id: "red", label: "Red", token: "--color-thread-red", swatch: "bg-thread-red" },
  { id: "gold", label: "Gold", token: "--color-thread-gold", swatch: "bg-thread-gold" },
  { id: "ecru", label: "Ecru", token: "--color-thread-ecru", swatch: "bg-thread-ecru" },
  { id: "forest", label: "Forest", token: "--color-thread-forest", swatch: "bg-thread-forest" },
  { id: "sky", label: "Sky", token: "--color-thread-sky", swatch: "bg-thread-sky" },
  { id: "black", label: "Black", token: "--color-thread-black", swatch: "bg-thread-black" },
];

export type FabricId = "twill" | "fleece" | "pique" | "canvas";

export const FABRICS: { id: FabricId; label: string; token: string }[] = [
  { id: "twill", label: "Structured cap twill", token: "--color-fabric-twill" },
  { id: "fleece", label: "Fleece", token: "--color-fabric-fleece" },
  { id: "pique", label: "Piqué polo", token: "--color-fabric-pique" },
  { id: "canvas", label: "Canvas", token: "--color-fabric-canvas" },
];

export type ObjectSettings = {
  stitch: StitchType;
  /** Row spacing in mm. */
  densityMm: number;
  angleDeg: number;
  thread: ThreadId;
  underlay: boolean;
  pullCompMm: number;
  endCaps: boolean;
};

export type StudioObject = {
  id: string;
  name: string;
  settings: ObjectSettings;
} & (
  | { kind: "shape"; d: string; fillRule: CanvasFillRule }
  | { kind: "text"; fontId: string; capHeightMm: number; baselineY: number; centerX: number }
);

export type Preset = {
  id: string;
  label: string;
  placement: string;
  baseWidthMm: number;
  baseHeightMm: number;
  fabric: FabricId;
  text: string | null;
  objects: StudioObject[];
};

export const DEFAULT_DENSITY: Record<StitchType, number> = { tatami: 0.4, satin: 0.4, run: 2.5, puff: 0.2 };

const circle = (cx: number, cy: number, r: number) =>
  `M ${cx - r} ${cy} A ${r} ${r} 0 1 0 ${cx + r} ${cy} A ${r} ${r} 0 1 0 ${cx - r} ${cy} Z`;

function star(cx: number, cy: number, outer: number, inner: number): string {
  const pts: string[] = [];
  for (let i = 0; i < 10; i++) {
    const r = i % 2 === 0 ? outer : inner;
    const a = -Math.PI / 2 + (i * Math.PI) / 5;
    pts.push(`${(cx + r * Math.cos(a)).toFixed(2)} ${(cy + r * Math.sin(a)).toFixed(2)}`);
  }
  return `M ${pts.join(" L ")} Z`;
}

const base = (stitch: StitchType, thread: ThreadId, angleDeg = 0): ObjectSettings => ({
  stitch,
  densityMm: DEFAULT_DENSITY[stitch],
  angleDeg,
  thread,
  underlay: stitch !== "run",
  pullCompMm: stitch === "puff" ? 0.4 : 0.2,
  endCaps: stitch === "puff",
});

export const PRESETS: Preset[] = [
  {
    id: "cap",
    label: "Cap front",
    placement: "Raised lettering for a structured cap",
    baseWidthMm: 90,
    baseHeightMm: 30,
    fabric: "twill",
    text: "COAST",
    objects: [
      { id: "letters", name: "Lettering", kind: "text", fontId: "archivo-black", capHeightMm: 19, baselineY: 24.5, centerX: 45, settings: base("puff", "ecru") },
    ],
  },
  {
    id: "crest",
    label: "Left chest crest",
    placement: "A three-color badge for a polo",
    baseWidthMm: 76,
    baseHeightMm: 76,
    fabric: "pique",
    text: null,
    objects: [
      { id: "disc", name: "Disc", kind: "shape", d: circle(38, 38, 33), fillRule: "nonzero", settings: base("tatami", "navy", 30) },
      { id: "ring", name: "Border", kind: "shape", d: `${circle(38, 38, 37)} ${circle(38, 38, 33)}`, fillRule: "evenodd", settings: base("satin", "gold", 90) },
      { id: "star", name: "Star", kind: "shape", d: star(38, 39, 21, 8.4), fillRule: "nonzero", settings: base("tatami", "ecru", 120) },
    ],
  },
  {
    id: "name",
    label: "Name in script",
    placement: "A flat satin name for a fleece jacket",
    baseWidthMm: 96,
    baseHeightMm: 40,
    fabric: "fleece",
    text: "Juniper",
    objects: [
      { id: "letters", name: "Lettering", kind: "text", fontId: "lobster", capHeightMm: 21, baselineY: 29, centerX: 48, settings: base("satin", "red") },
    ],
  },
];

export const MAX_TEXT_LENGTH = 10;
export const WIDTH_RANGE_MM = { min: 50, max: 140, step: 1 };
