/**
 * The studio's design model: objects on a hoop, in millimetres from the hoop's top-left corner.
 * The list order is the sewing order: the first object sews first and ends up underneath.
 */
import type opentype from "opentype.js";
import type { Outline } from "@/lib/studio/engine";
import { sampleOutline } from "@/lib/studio/geometry";
import { textToOutline } from "@/lib/text-to-path";

export type ShapeKind = "ellipse" | "rect" | "rounded" | "shield" | "star" | "heart";
export type Kind = ShapeKind | "polygon" | "line" | "text";
export type Stitch = "fill" | "satin" | "border" | "run";

export type EdObject = {
  id: string;
  name: string;
  kind: Kind;
  /** Bounding box. For lettering, x is the middle of the line, h the capital height, and the width follows the text. */
  x: number;
  y: number;
  w: number;
  h: number;
  /** Drawn shapes and lines: points as fractions of the box. */
  pts?: [number, number][];
  text?: string;
  fontId?: string;
  stitch: Stitch;
  /** Thread colour, hex. */
  color: string;
  angleDeg: number;
  /** Row spacing for fill and satin, stitch length for a running line. */
  densityMm: number;
  underlay: boolean;
  /** Width of a satin border or satin line. */
  widthMm: number;
};

export type Design = { name: string; hoopId: string; fabric: string; objects: EdObject[] };

export const HOOPS = [
  { id: "4x4", label: "4 × 4 in", w: 100, h: 100 },
  { id: "5x7", label: "5 × 7 in", w: 130, h: 180 },
  { id: "6x10", label: "6 × 10 in", w: 160, h: 260 },
  { id: "8x8", label: "8 × 8 in", w: 200, h: 200 },
] as const;

export const hoopOf = (d: Design) => HOOPS.find((h) => h.id === d.hoopId) ?? HOOPS[0];

export const THREAD_COLORS = [
  { name: "Navy", hex: "#1F2F56" },
  { name: "Royal blue", hex: "#2456B8" },
  { name: "Sky", hex: "#7FB2E0" },
  { name: "Teal", hex: "#1F7A78" },
  { name: "Forest", hex: "#24573D" },
  { name: "Leaf green", hex: "#5FA043" },
  { name: "Gold", hex: "#E0A82E" },
  { name: "Orange", hex: "#E2702B" },
  { name: "Red", hex: "#B3262B" },
  { name: "Burgundy", hex: "#6E1F2B" },
  { name: "Pink", hex: "#E58AA6" },
  { name: "Purple", hex: "#5B3A8C" },
  { name: "Brown", hex: "#5A3A26" },
  { name: "Tan", hex: "#C9A87A" },
  { name: "White", hex: "#F4F1E8" },
  { name: "Gray", hex: "#8A9099" },
  { name: "Black", hex: "#1B1B1F" },
] as const;

export const colorName = (hex: string) => THREAD_COLORS.find((c) => c.hex.toLowerCase() === hex.toLowerCase())?.name ?? hex.toUpperCase();

export const FABRIC_COLORS = [
  { name: "Natural", hex: "#E9E2D0" },
  { name: "White", hex: "#F5F5F2" },
  { name: "Gray", hex: "#9AA1AB" },
  { name: "Navy", hex: "#1D2A44" },
  { name: "Black", hex: "#17181C" },
  { name: "Red", hex: "#8F1D24" },
] as const;

export const SHAPES: { kind: ShapeKind; label: string }[] = [
  { kind: "ellipse", label: "Circle" },
  { kind: "rect", label: "Rectangle" },
  { kind: "rounded", label: "Rounded badge" },
  { kind: "shield", label: "Shield" },
  { kind: "star", label: "Star" },
  { kind: "heart", label: "Heart" },
];

export const STITCH_LABEL: Record<Stitch, string> = { fill: "Fill", satin: "Satin", border: "Satin border", run: "Running line" };

/** The stitch types that make sense for each kind of object. */
export function stitchChoices(kind: Kind): Stitch[] {
  if (kind === "line") return ["run", "border"];
  if (kind === "text") return ["satin", "fill"];
  return ["fill", "satin", "border", "run"];
}

export const DEFAULT_DENSITY: Record<Stitch, number> = { fill: 0.4, satin: 0.4, border: 0.4, run: 2.5 };
export const DENSITY_RANGE: Record<Stitch, { min: number; max: number; step: number }> = {
  fill: { min: 0.3, max: 0.8, step: 0.02 },
  satin: { min: 0.3, max: 0.8, step: 0.02 },
  border: { min: 0.3, max: 0.8, step: 0.02 },
  run: { min: 1.5, max: 4, step: 0.1 },
};
export const BORDER_WIDTH_RANGE = { min: 1.5, max: 6, step: 0.5 };
export const DEFAULT_TEXT = "NAME";
export const MAX_TEXT_LENGTH = 24;
export const MIN_SIZE_MM = 4;

let counter = 0;
export const newId = () => `o${Date.now().toString(36)}${(counter++).toString(36)}`;

const KIND_NAME: Record<Kind, string> = {
  ellipse: "Circle", rect: "Rectangle", rounded: "Badge", shield: "Shield", star: "Star", heart: "Heart", polygon: "Shape", line: "Line", text: "Lettering",
};

/** "Circle", then "Circle 2", and so on. */
export function nameFor(kind: Kind, objects: EdObject[], base = KIND_NAME[kind]): string {
  const taken = new Set(objects.map((o) => o.name));
  if (!taken.has(base)) return base;
  for (let i = 2; ; i++) if (!taken.has(`${base} ${i}`)) return `${base} ${i}`;
}

export function makeObject(kind: Kind, box: { x: number; y: number; w: number; h: number }, color: string, objects: EdObject[], extra: Partial<EdObject> = {}): EdObject {
  const stitch: Stitch = kind === "line" ? "run" : kind === "text" ? "satin" : "fill";
  return {
    id: newId(),
    name: nameFor(kind, objects),
    kind,
    ...box,
    stitch,
    color,
    angleDeg: kind === "text" ? 0 : 45,
    densityMm: DEFAULT_DENSITY[stitch],
    underlay: stitch !== "run",
    widthMm: 3,
    ...(kind === "text" ? { text: DEFAULT_TEXT, fontId: "archivo-black" } : {}),
    ...extra,
  };
}

/** A satin border that follows another shape's outline, sewn right after it. */
export function borderOf(o: EdObject, color: string, objects: EdObject[]): EdObject {
  return { ...o, id: newId(), name: nameFor(o.kind, objects, `${o.name} border`), stitch: "border", color, densityMm: DEFAULT_DENSITY.border, angleDeg: 0, underlay: true, widthMm: 3 };
}

const n = (v: number) => (Math.round(v * 100) / 100).toString();

/** The outline of a preset shape inside its box, as SVG path data in mm. */
export function shapePath(kind: ShapeKind | "polygon" | "line", o: { x: number; y: number; w: number; h: number; pts?: [number, number][] }): string {
  const { x, y, w, h } = o;
  const X = (u: number) => n(x + u * w);
  const Y = (v: number) => n(y + v * h);
  switch (kind) {
    case "rect":
      return `M ${X(0)} ${Y(0)} L ${X(1)} ${Y(0)} L ${X(1)} ${Y(1)} L ${X(0)} ${Y(1)} Z`;
    case "rounded": {
      const r = Math.min(w, h) * 0.22;
      const rx = r / w;
      const ry = r / h;
      return (
        `M ${X(rx)} ${Y(0)} L ${X(1 - rx)} ${Y(0)} Q ${X(1)} ${Y(0)} ${X(1)} ${Y(ry)} L ${X(1)} ${Y(1 - ry)} Q ${X(1)} ${Y(1)} ${X(1 - rx)} ${Y(1)} ` +
        `L ${X(rx)} ${Y(1)} Q ${X(0)} ${Y(1)} ${X(0)} ${Y(1 - ry)} L ${X(0)} ${Y(ry)} Q ${X(0)} ${Y(0)} ${X(rx)} ${Y(0)} Z`
      );
    }
    case "ellipse":
      return `M ${X(0)} ${Y(0.5)} A ${n(w / 2)} ${n(h / 2)} 0 1 0 ${X(1)} ${Y(0.5)} A ${n(w / 2)} ${n(h / 2)} 0 1 0 ${X(0)} ${Y(0.5)} Z`;
    case "shield":
      return `M ${X(0)} ${Y(0)} L ${X(1)} ${Y(0)} L ${X(1)} ${Y(0.5)} C ${X(1)} ${Y(0.78)} ${X(0.74)} ${Y(0.93)} ${X(0.5)} ${Y(1)} C ${X(0.26)} ${Y(0.93)} ${X(0)} ${Y(0.78)} ${X(0)} ${Y(0.5)} Z`;
    case "star": {
      const pts: string[] = [];
      for (let i = 0; i < 10; i++) {
        const r = i % 2 === 0 ? 0.5 : 0.2;
        const a = -Math.PI / 2 + (i * Math.PI) / 5;
        // The five points do not reach the box's sides evenly, so stretch them to fill it.
        const u = 0.5 + (r * Math.cos(a)) / 0.951;
        const v = (0.5 + r * Math.sin(a) - 0) / 0.9045;
        pts.push(`${X(u)} ${Y(v)}`);
      }
      return `M ${pts.join(" L ")} Z`;
    }
    case "heart":
      return (
        `M ${X(0.5)} ${Y(1)} C ${X(0.18)} ${Y(0.76)} ${X(0)} ${Y(0.56)} ${X(0)} ${Y(0.3)} C ${X(0)} ${Y(0.1)} ${X(0.14)} ${Y(0)} ${X(0.28)} ${Y(0)} ` +
        `C ${X(0.38)} ${Y(0)} ${X(0.46)} ${Y(0.06)} ${X(0.5)} ${Y(0.17)} C ${X(0.54)} ${Y(0.06)} ${X(0.62)} ${Y(0)} ${X(0.72)} ${Y(0)} ` +
        `C ${X(0.86)} ${Y(0)} ${X(1)} ${Y(0.1)} ${X(1)} ${Y(0.3)} C ${X(1)} ${Y(0.56)} ${X(0.82)} ${Y(0.76)} ${X(0.5)} ${Y(1)} Z`
      );
    case "polygon":
    case "line": {
      const pts = (o.pts ?? []).map(([u, v]) => `${X(u)} ${Y(v)}`);
      return pts.length ? `M ${pts.join(" L ")}${kind === "polygon" ? " Z" : ""}` : "";
    }
  }
}

export type Geometry = {
  /** Path data in mm; lettering is shifted by dx, dy. */
  d: string;
  dx: number;
  dy: number;
  path: Path2D;
  outline: Outline;
  fillRule: CanvasFillRule;
  /** The box the object really covers (lettering's width follows its text). */
  box: { x: number; y: number; w: number; h: number };
};

export type FontBook = Record<string, opentype.Font>;

/** Everything about an object that changes its outline. */
export const geometryKey = (o: EdObject, fontReady: boolean) =>
  [o.kind, o.x, o.y, o.w, o.h, o.text ?? "", o.fontId ?? "", fontReady ? 1 : 0, o.pts ? o.pts.join(";") : ""].join("|");

export function buildGeometry(o: EdObject, fonts: FontBook): Geometry | null {
  if (o.kind === "text") {
    const font = o.fontId ? fonts[o.fontId] : undefined;
    const text = (o.text ?? "").trim();
    if (!font || !text) return null;
    const t = textToOutline(font, text, o.h);
    if (!t.d || !(t.widthMm > 0)) return null;
    const probe = sampleOutline(t.d, 0, 0);
    let minX = Infinity;
    for (const ring of probe) for (const p of ring) if (p.x < minX) minX = p.x;
    const dx = o.x - (minX + t.widthMm / 2);
    const dy = o.y + o.h;
    const path = new Path2D();
    path.addPath(new Path2D(t.d), new DOMMatrix().translate(dx, dy));
    const outline = probe.map((ring) => ring.map((p) => ({ x: p.x + dx, y: p.y + dy })));
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const ring of outline) {
      for (const p of ring) {
        if (p.x < x0) x0 = p.x;
        if (p.y < y0) y0 = p.y;
        if (p.x > x1) x1 = p.x;
        if (p.y > y1) y1 = p.y;
      }
    }
    return { d: t.d, dx, dy, path, outline, fillRule: "nonzero", box: { x: x0, y: y0, w: x1 - x0, h: y1 - y0 } };
  }
  const d = shapePath(o.kind, o);
  if (!d) return null;
  return { d, dx: 0, dy: 0, path: new Path2D(d), outline: sampleOutline(d, 0, 0), fillRule: "nonzero", box: { x: o.x, y: o.y, w: o.w, h: o.h } };
}

/** The stroke width that stands for the object when it is a border or a line. */
export const strokeOf = (o: EdObject) => (o.stitch === "border" ? o.widthMm : 0);

export function designBounds(objects: EdObject[], geoms: Map<string, Geometry>): { x: number; y: number; w: number; h: number } | null {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const o of objects) {
    const g = geoms.get(o.id);
    if (!g) continue;
    const pad = strokeOf(o) / 2;
    x0 = Math.min(x0, g.box.x - pad);
    y0 = Math.min(y0, g.box.y - pad);
    x1 = Math.max(x1, g.box.x + g.box.w + pad);
    y1 = Math.max(y1, g.box.y + g.box.h + pad);
  }
  return x1 > x0 && y1 > y0 ? { x: x0, y: y0, w: x1 - x0, h: y1 - y0 } : null;
}

/** The design as an SVG file in real millimetres, in sewing order, for the stitch engine. */
export function designToSvg(objects: EdObject[], geoms: Map<string, Geometry>): { svg: string; widthMm: number; heightMm: number } | null {
  const b = designBounds(objects, geoms);
  if (!b) return null;
  const parts: string[] = [];
  for (const o of objects) {
    const g = geoms.get(o.id);
    if (!g) continue;
    const move = g.dx || g.dy ? ` transform="translate(${n(g.dx)} ${n(g.dy)})"` : "";
    if (o.stitch === "border") parts.push(`<path d="${g.d}"${move} fill="none" stroke="${o.color}" stroke-width="${n(o.widthMm)}" stroke-linejoin="round"/>`);
    else if (o.stitch === "run") parts.push(`<path d="${g.d}"${move} fill="none" stroke="${o.color}" stroke-width="0.4" stroke-linejoin="round"/>`);
    else parts.push(`<path d="${g.d}"${move} fill="${o.color}"/>`);
  }
  if (!parts.length) return null;
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="${n(b.w)}mm" height="${n(b.h)}mm" viewBox="${n(b.x)} ${n(b.y)} ${n(b.w)} ${n(b.h)}">\n` +
    parts.join("\n") +
    "\n</svg>\n";
  return { svg, widthMm: b.w, heightMm: b.h };
}

export const EMPTY_DESIGN: Design = { name: "My design", hoopId: "4x4", fabric: FABRIC_COLORS[0].hex, objects: [] };

const STORE_KEY = "studio.design.v1";

export function loadDesign(): Design | null {
  try {
    const raw = window.localStorage.getItem(STORE_KEY);
    if (!raw) return null;
    const d = JSON.parse(raw) as Design;
    if (!d || !Array.isArray(d.objects) || typeof d.hoopId !== "string") return null;
    return { ...EMPTY_DESIGN, ...d };
  } catch {
    return null;
  }
}

export function saveDesign(d: Design) {
  try {
    window.localStorage.setItem(STORE_KEY, JSON.stringify(d));
  } catch {
    // Storage is full or switched off: the design still lives for this visit.
  }
}
