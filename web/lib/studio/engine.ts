/**
 * A small stitch generator for the sample studio. It lays real stitch points
 * over each object (rows of tatami, satin spans, a running outline, underlay),
 * so the stitch count and run time on screen are counted, not guessed.
 * Orders are digitized by the API's stitch engine, not by this file.
 */
import type { ObjectSettings } from "./presets";

/** x0, y0, x1, y1 per stitch, in mm. */
export type Segments = number[];

export type StitchedObject = {
  top: Segments;
  /** Row index per top stitch, for shading. */
  rows: number[];
  under: Segments;
  caps: Segments;
  count: number;
};

export type Outline = { x: number; y: number }[][];

const MASK_RES = 6; // px per mm
const TATAMI_LEN = 3.5;
const SATIN_MAX = 7;
const PUFF_MAX = 12;
const UNDERLAY_SPACING = 2.2;
const UNDERLAY_LEN = 2.5;

type Span = { v: number; u0: number; u1: number; row: number; vertical?: boolean };
type Mask = { size: number; inside: Uint8Array; back: (u: number, v: number) => [number, number] };

/** Rasterise the object, rotated so its stitch rows run along the mask's x axis. */
function rasterise(
  path: Path2D,
  fillRule: CanvasFillRule,
  scale: number,
  center: { x: number; y: number },
  radiusMm: number,
  angleDeg: number,
  strokeMm = 0,
): Mask {
  const size = Math.ceil(radiusMm * 2 * scale * MASK_RES) + 6;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  const theta = (angleDeg * Math.PI) / 180;
  ctx.translate(size / 2, size / 2);
  ctx.rotate(-theta);
  ctx.scale(MASK_RES * scale, MASK_RES * scale);
  ctx.translate(-center.x, -center.y);
  if (strokeMm > 0) {
    // A border or a satin line: the stitched area is the path's own stroke.
    ctx.lineWidth = strokeMm;
    ctx.lineJoin = "round";
    ctx.stroke(path);
  } else {
    ctx.fill(path, fillRule);
  }
  const data = ctx.getImageData(0, 0, size, size).data;
  const inside = new Uint8Array(size * size);
  for (let i = 0; i < inside.length; i++) inside[i] = data[i * 4 + 3] > 127 ? 1 : 0;
  const cos = Math.cos(theta);
  const sin = Math.sin(theta);
  const cx = center.x * scale;
  const cy = center.y * scale;
  return { size, inside, back: (u, v) => [cx + u * cos - v * sin, cy + u * sin + v * cos] };
}

const toMm = (px: number, size: number) => (px - size / 2) / MASK_RES;

/** Straight rows across the whole shape, as a fill sews. */
function fillRows(mask: Mask, spacingMm: number): Span[] {
  const { size, inside } = mask;
  const spans: Span[] = [];
  const stepPx = Math.max(0.5, spacingMm * MASK_RES);
  let row = 0;
  for (let y = stepPx / 2; y < size; y += stepPx, row++) {
    const yi = Math.floor(y);
    let start = -1;
    for (let x = 0; x <= size; x++) {
      const on = x < size && inside[yi * size + x] === 1;
      if (on && start < 0) start = x;
      else if (!on && start >= 0) {
        if (x - start >= 2) spans.push({ v: toMm(y, size), u0: toMm(start, size), u1: toMm(x, size), row });
        start = -1;
      }
    }
  }
  return spans;
}

/**
 * Satin sews across a column, whichever way the column runs. Each point takes
 * the shorter of its two crossings, so stems get level stitches and bars get
 * upright ones, meeting in a mitre at the corners.
 */
function columnRows(mask: Mask, spacingMm: number): Span[] {
  const { size, inside } = mask;
  const across = new Uint16Array(size * size);
  const down = new Uint16Array(size * size);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; ) {
      if (!inside[y * size + x]) { x++; continue; }
      let end = x;
      while (end < size && inside[y * size + end]) end++;
      for (let i = x; i < end; i++) across[y * size + i] = end - x;
      x = end;
    }
  }
  for (let x = 0; x < size; x++) {
    for (let y = 0; y < size; ) {
      if (!inside[y * size + x]) { y++; continue; }
      let end = y;
      while (end < size && inside[end * size + x]) end++;
      for (let i = y; i < end; i++) down[i * size + x] = end - y;
      y = end;
    }
  }
  const spans: Span[] = [];
  const stepPx = Math.max(0.5, spacingMm * MASK_RES);
  let row = 0;
  for (let y = stepPx / 2; y < size; y += stepPx, row++) {
    const yi = Math.floor(y);
    let start = -1;
    for (let x = 0; x <= size; x++) {
      const i = yi * size + x;
      const on = x < size && inside[i] === 1 && across[i] <= down[i];
      if (on && start < 0) start = x;
      else if (!on && start >= 0) {
        if (x - start >= 2) spans.push({ v: toMm(y, size), u0: toMm(start, size), u1: toMm(x, size), row });
        start = -1;
      }
    }
  }
  row = 0;
  for (let x = stepPx / 2; x < size; x += stepPx, row++) {
    const xi = Math.floor(x);
    let start = -1;
    for (let y = 0; y <= size; y++) {
      const i = y * size + xi;
      const on = y < size && inside[i] === 1 && down[i] < across[i];
      if (on && start < 0) start = y;
      else if (!on && start >= 0) {
        if (y - start >= 2) spans.push({ v: toMm(x, size), u0: toMm(start, size), u1: toMm(y, size), row, vertical: true });
        start = -1;
      }
    }
  }
  return spans;
}

function runAlong(outline: Outline, stitchLen: number, out: Segments): number {
  let n = 0;
  for (const ring of outline) {
    let prev = ring[0];
    let acc = 0;
    for (let i = 1; i < ring.length; i++) {
      const p = ring[i];
      acc += Math.hypot(p.x - ring[i - 1].x, p.y - ring[i - 1].y);
      if (acc >= stitchLen || i === ring.length - 1) {
        out.push(prev.x, prev.y, p.x, p.y);
        prev = p;
        acc = 0;
        n++;
      }
    }
  }
  return n;
}

export function stitchObject(
  path: Path2D,
  fillRule: CanvasFillRule,
  outline: Outline,
  settings: ObjectSettings,
  scale: number,
  center: { x: number; y: number },
  radiusMm: number,
  /** Over zero, the object is the path's stroke of this width (a satin border or line) instead of its inside. */
  strokeMm = 0,
): StitchedObject {
  const top: Segments = [];
  const rows: number[] = [];
  const under: Segments = [];
  const caps: Segments = [];
  let count = 0;
  const { stitch, densityMm, angleDeg, pullCompMm } = settings;

  if (stitch === "run") {
    count += runAlong(outline, Math.max(1, densityMm), top);
    for (let i = 0; i < top.length / 4; i++) rows.push(i);
    return { top, rows, under, caps, count };
  }

  const mask = rasterise(path, fillRule, scale, center, radiusMm, angleDeg, strokeMm);
  const spans = stitch === "tatami" ? fillRows(mask, densityMm) : columnRows(mask, densityMm);
  const back = (u: number, v: number, vertical?: boolean) => (vertical ? mask.back(v, u) : mask.back(u, v));
  const pc = pullCompMm / 2;

  if (stitch === "tatami") {
    for (const s of spans) {
      const offset = ((s.row % 3) / 3) * TATAMI_LEN;
      const stops = [s.u0 - pc];
      const first = Math.ceil((s.u0 - offset) / TATAMI_LEN) * TATAMI_LEN + offset;
      for (let u = first; u < s.u1 + pc - 0.6; u += TATAMI_LEN) if (u > s.u0 - pc + 0.6) stops.push(u);
      stops.push(s.u1 + pc);
      for (let i = 1; i < stops.length; i++) {
        const [x0, y0] = back(stops[i - 1], s.v);
        const [x1, y1] = back(stops[i], s.v);
        top.push(x0, y0, x1, y1);
        rows.push(s.row);
      }
      count += stops.length;
    }
  } else {
    const maxLen = stitch === "puff" ? PUFF_MAX : SATIN_MAX;
    for (const s of spans) {
      const u0 = s.u0 - pc;
      const u1 = s.u1 + pc;
      const parts = Math.max(1, Math.ceil((u1 - u0) / maxLen));
      for (let i = 0; i < parts; i++) {
        const [x0, y0] = back(u0 + ((u1 - u0) * i) / parts, s.v, s.vertical);
        const [x1, y1] = back(u0 + ((u1 - u0) * (i + 1)) / parts, s.v, s.vertical);
        top.push(x0, y0, x1, y1);
        rows.push(s.row);
      }
      count += parts;
    }
  }

  if (settings.underlay) {
    count += runAlong(outline, UNDERLAY_LEN, under);
    const cross = stitch === "tatami" ? rasterise(path, fillRule, scale, center, radiusMm, angleDeg + 90, strokeMm) : mask;
    const crossBack = (u: number, v: number, vertical?: boolean) => (vertical ? cross.back(v, u) : cross.back(u, v));
    for (const s of stitch === "tatami" ? fillRows(cross, UNDERLAY_SPACING) : columnRows(cross, UNDERLAY_SPACING)) {
      if (s.u1 - s.u0 < 1.2) continue;
      const inset = Math.min(0.5, (s.u1 - s.u0) / 4);
      const [x0, y0] = crossBack(s.u0 + inset, s.v, s.vertical);
      const [x1, y1] = crossBack(s.u1 - inset, s.v + UNDERLAY_SPACING / 2, s.vertical);
      under.push(x0, y0, x1, y1);
      count += Math.max(1, Math.round((s.u1 - s.u0) / UNDERLAY_LEN));
    }
  }

  if (stitch === "puff" && settings.endCaps) {
    count += runAlong(outline, 1, caps);
  }

  return { top, rows, under, caps, count };
}

/** Machine time: sewing at the given speed plus a stop for each colour change and foam placement. */
export function runTimeSeconds(stitches: number, colourChanges: number, foamStops: number, stitchesPerMinute = 750): number {
  return Math.round((stitches / stitchesPerMinute) * 60 + colourChanges * 20 + foamStops * 45);
}
