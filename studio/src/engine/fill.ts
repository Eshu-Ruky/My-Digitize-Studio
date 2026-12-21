import type { FillTexture } from '../model/types';
import { dist, lerp, pointInArea, rotate, type Area, type P } from './geom';

export interface FillOptions {
  /** Row direction in degrees, counter-clockwise as seen on screen. */
  angleDeg: number;
  /** Row spacing, 0.1 mm. */
  spacing: number;
  /** Max stitch length along a row, 0.1 mm. */
  stitchLen: number;
  /** Pull compensation added across each row (total, 0.1 mm). */
  pullComp?: number;
  /** 'tatami' = rows split into staggered stitches; 'satin' = zigzag across rows. */
  mode?: 'tatami' | 'satin';
  /** Satin mode: split stitches wider than this. */
  splitAbove?: number;
  startNear?: P | null;
  /** Random (but repeatable) stitch offsets per row instead of the regular brick pattern. */
  randomShift?: boolean;
  /** Needle points line up into a pattern instead of the brick (ideas from heatstitch's textures). */
  texture?: FillTexture;
  /** Texture size, 0.1 mm. */
  textureSize?: number;
  /** Fade: row spacing grows from `spacing` to this across the rows (0.1 mm; 0 or less = off). */
  fadeTo?: number;
}

interface Seg {
  row: number;
  y: number;
  x0: number;
  x1: number;
  used: boolean;
}

/** Scanline row segments of the (rotated) areas. With fadeTo, rows spread out from `spacing` to `fadeTo` across the area. */
export function rowSegments(areas: Area[], spacing: number, pullComp = 0, minRow = 1, fadeTo = 0): Seg[][] {
  let ymin = Infinity;
  let ymax = -Infinity;
  const edges: [P, P][] = [];
  for (const a of areas) {
    for (const ring of [a.outer, ...a.holes]) {
      for (let i = 0; i < ring.length; i++) {
        const p = ring[i];
        const q = ring[(i + 1) % ring.length];
        edges.push([p, q]);
        ymin = Math.min(ymin, p[1]);
        ymax = Math.max(ymax, p[1]);
      }
    }
  }
  const rows: Seg[][] = [];
  if (!isFinite(ymin) || spacing <= 0) return rows;
  const ys: number[] = [];
  if (fadeTo > spacing) {
    // Spacing grows linearly with the distance across the area.
    const span = ymax - ymin;
    for (let y = ymin + spacing / 2; y < ymax; y += spacing + ((fadeTo - spacing) * (y - ymin)) / span) ys.push(y);
  } else {
    const k0 = Math.ceil(ymin / spacing - 0.5);
    const k1 = Math.floor(ymax / spacing - 0.5);
    for (let k = k0; k <= k1; k++) ys.push((k + 0.5) * spacing);
  }
  for (let k = 0; k < ys.length; k++) {
    const y = ys[k];
    const xs: number[] = [];
    for (const [p, q] of edges) {
      if ((p[1] <= y && q[1] > y) || (q[1] <= y && p[1] > y)) {
        xs.push(p[0] + ((y - p[1]) / (q[1] - p[1])) * (q[0] - p[0]));
      }
    }
    xs.sort((a, b) => a - b);
    const row: Seg[] = [];
    for (let i = 0; i + 1 < xs.length; i += 2) {
      const x0 = xs[i] - pullComp / 2;
      const x1 = xs[i + 1] + pullComp / 2;
      if (x1 - x0 >= minRow) row.push({ row: k, y, x0, x1, used: false });
    }
    rows.push(row);
  }
  return rows;
}

/**
 * Fill closed areas with rows. Returns groups of points; each group is sewn continuously,
 * and the caller inserts jumps (and trims) between groups.
 */
export function fillAreas(areas: Area[], opts: FillOptions): P[][] {
  if (areas.length === 0) return [];
  const theta = (opts.angleDeg * Math.PI) / 180;
  const mode = opts.mode ?? 'tatami';
  const L = Math.max(5, opts.stitchLen);
  // Rotate so that rows are horizontal.
  const rot: Area[] = areas.map((a) => ({
    outer: a.outer.map((p) => rotate(p, theta)),
    holes: a.holes.map((h) => h.map((p) => rotate(p, theta))),
  }));
  // Rows shorter than ~1 mm (sharp tips, glyph serifs) would only add tiny stitches.
  const rows = rowSegments(rot, opts.spacing, opts.pullComp ?? 0, 10, mode === 'tatami' ? opts.fadeTo ?? 0 : 0);
  const all: Seg[] = rows.flat();
  if (all.length === 0) return [];

  let cur: P = opts.startNear ? rotate(opts.startNear, theta) : [all[0].x0, all[0].y];
  const groups: P[][] = [];
  let group: P[] = [];
  let remaining = all.length;

  const nearestUnused = (): Seg => {
    let best = all[0];
    let bd = Infinity;
    for (const s of all) {
      if (s.used) continue;
      const d = Math.min(dist(cur, [s.x0, s.y]), dist(cur, [s.x1, s.y]));
      if (d < bd) {
        bd = d;
        best = s;
      }
    }
    return best;
  };

  const overlapping = (s: Seg, rowIdx: number): Seg | null => {
    const row = rows[rowIdx];
    if (!row) return null;
    let best: Seg | null = null;
    let bd = Infinity;
    for (const c of row) {
      if (c.used || c.x1 < s.x0 || c.x0 > s.x1) continue;
      const d = Math.min(Math.abs(c.x0 - cur[0]), Math.abs(c.x1 - cur[0]));
      if (d < bd) {
        bd = d;
        best = c;
      }
    }
    return best;
  };

  while (remaining > 0) {
    let seg = nearestUnused();
    // Travel to the new chain: stitch along the way if the path stays inside, else jump.
    const start: P = dist(cur, [seg.x0, seg.y]) <= dist(cur, [seg.x1, seg.y]) ? [seg.x0, seg.y] : [seg.x1, seg.y];
    if (group.length > 0) {
      if (travelInside(cur, start, rot)) {
        group.push(...travelPoints(cur, start, Math.min(L, 30)));
      } else {
        groups.push(group);
        group = [];
      }
    }
    const dir = overlapping(seg, seg.row + 1) ? 1 : -1;
    const chain: { seg: Seg; from: number; to: number }[] = [];
    let atX = start[0];
    for (;;) {
      seg.used = true;
      remaining--;
      const fromLeft = Math.abs(atX - seg.x0) <= Math.abs(atX - seg.x1);
      const from = fromLeft ? seg.x0 : seg.x1;
      const to = fromLeft ? seg.x1 : seg.x0;
      chain.push({ seg, from, to });
      cur = [to, seg.y];
      atX = to;
      const next = overlapping(seg, seg.row + dir);
      if (!next) break;
      seg = next;
    }
    if (mode === 'satin') {
      const pts: P[] = chain.map((c) => [c.from, c.seg.y] as P);
      const last = chain[chain.length - 1];
      pts.push([last.to, last.seg.y]);
      const split = opts.splitAbove ?? Infinity;
      for (let i = 0; i < pts.length; i++) {
        if (i > 0) group.push(...splitStitch(pts[i - 1], pts[i], split, i));
        else if (group.length === 0 || dist(group[group.length - 1], pts[0]) > 0.5) group.push(pts[0]);
      }
    } else {
      const tex = opts.texture && opts.texture !== 'none' ? { kind: opts.texture, size: Math.max(20, opts.textureSize ?? 120) } : undefined;
      for (const c of chain) group.push(...rowStitches(c.from, c.to, c.seg.y, c.seg.row, L, opts.randomShift, tex));
    }
  }
  if (group.length) groups.push(group);
  return groups.map((g) => g.map((p) => rotate(p, -theta)));
}

/**
 * How far a texture shifts the needle points of the row at y (0.1 mm, before wrapping to one stitch length).
 * Neighbouring rows shift a little each, so their needle points line up into the texture's lines.
 * Herringbone flips direction every column, so it also depends on which column x falls in.
 */
export function textureShift(kind: Exclude<FillTexture, 'none'>, size: number, y: number, x: number, L: number): number {
  const u = y / size;
  switch (kind) {
    case 'zigzag':
      return size * Math.abs(u - Math.floor(u + 0.5)); // triangle wave, 45° lines that turn every half size
    case 'swell':
      return (size / 4) * (1 + Math.sin(2 * Math.PI * u));
    case 'steps':
      return Math.floor(u * 4) * (L / 3);
    case 'herringbone':
      return Math.floor(x / size) % 2 === 0 ? y : -y;
  }
}

/** Stitch points across one tatami row with a brick offset between rows (or a texture's shift). */
export function rowStitches(
  from: number,
  to: number,
  y: number,
  row: number,
  L: number,
  random = false,
  texture?: { kind: Exclude<FillTexture, 'none'>; size: number },
): P[] {
  const out: P[] = [[from, y]];
  const lo = Math.min(from, to);
  const hi = Math.max(from, to);
  const minGap = L * 0.3;
  const xs: number[] = [];
  const wrap = (v: number) => ((v % L) + L) % L;
  if (texture) {
    // Herringbone needs a fresh offset in each column; the others use one offset for the whole row.
    const col = texture.kind === 'herringbone' ? texture.size : Infinity;
    let a = lo;
    while (a < hi) {
      const b = Math.min(hi, Number.isFinite(col) ? (Math.floor(a / col) + 1) * col : hi);
      const off = wrap(textureShift(texture.kind, texture.size, y, a, L));
      let k = Math.ceil((a - off) / L);
      for (let x = k * L + off; x < b; k++, x = k * L + off) if (x >= lo + minGap && x < hi - minGap) xs.push(x);
      a = b;
    }
    // Column edges can leave two needle points very close, or far apart: drop the first, split the second.
    const tidy: number[] = [];
    let prev = lo;
    for (const x of xs) {
      if (x - prev < minGap) continue;
      if (x - prev > L * 1.5) for (let n = Math.ceil((x - prev) / L), j = 1; j < n; j++) tidy.push(prev + ((x - prev) * j) / n);
      tidy.push(x);
      prev = x;
    }
    if (hi - prev > L * 1.5) for (let n = Math.ceil((hi - prev) / L), j = 1; j < n; j++) tidy.push(prev + ((hi - prev) * j) / n);
    xs.splice(0, xs.length, ...tidy.filter((x) => x < hi - minGap));
  } else {
    const off = random ? rowNoise(row) * L : (((row % 2) + 2) % 2) * (L / 2);
    let k = Math.ceil((lo + minGap - off) / L);
    for (let x = k * L + off; x < hi - minGap; k++, x = k * L + off) xs.push(x);
  }
  if (from > to) xs.reverse();
  for (const x of xs) out.push([x, y]);
  out.push([to, y]);
  return out;
}

/** Repeatable pseudo-random 0–1 per row. */
function rowNoise(row: number): number {
  const x = Math.sin(row * 12.9898 + 78.233) * 43758.5453;
  return x - Math.floor(x);
}

/** Split a long stitch into equal parts; odd stitches get a staggered split point. */
export function splitStitch(a: P, b: P, maxLen: number, index: number): P[] {
  const d = dist(a, b);
  if (!(d > maxLen)) return [b];
  const n = Math.ceil(d / maxLen);
  const out: P[] = [];
  if (index % 2 === 1) for (let j = 1; j <= n; j++) out.push(lerp(a, b, (j - 0.5) / n));
  else for (let j = 1; j < n; j++) out.push(lerp(a, b, j / n));
  out.push(b);
  return out;
}

function travelInside(a: P, b: P, areas: Area[]): boolean {
  const d = dist(a, b);
  if (d < 15) return true;
  const n = Math.ceil(d / 5);
  for (let i = 1; i < n; i++) {
    const p = lerp(a, b, i / n);
    if (!areas.some((ar) => pointInArea(p, ar))) return false;
  }
  return true;
}

function travelPoints(a: P, b: P, maxLen: number): P[] {
  const d = dist(a, b);
  const n = Math.max(1, Math.ceil(d / maxLen));
  const out: P[] = [];
  for (let i = 1; i <= n; i++) out.push(lerp(a, b, i / n));
  return out;
}
