/**
 * Stitches that end up underneath: underlay and travel runs that later stitching sews across.
 * On fabric they are covered, so the realistic view leaves them out unless asked to show them.
 *
 * Works on any stitches (ours or a stitch file's): walking the plan from the last stitch back,
 * a stitch counts as underneath when most of its length lies in cells that later stitches
 * cross at a clearly different angle. Later rows lying parallel beside it (the next rows of
 * the same fill or satin) don't count, so the top layer always stays.
 */
import { CMD, type StitchPlan } from '../model/types';

/** Cell size (0.1 mm): about one thread and a row gap. */
const CELL = 5;
/** Angle bins over 180°. */
const BINS = 12;
/** Bins apart (×15°) that count as crossing. */
const CROSS = 2;
/** Shorter stitches (0.1 mm) always show: row turns and edge stitches of the top layer. */
const MIN_LEN = 12;
/** Share of a stitch's length that must be crossed. */
const COVERED = 0.7;

const crossMasks = Array.from({ length: BINS }, (_, b) => {
  let m = 0;
  for (let k = 0; k < BINS; k++) {
    const d = Math.abs(k - b);
    if (Math.min(d, BINS - d) >= CROSS) m |= 1 << k;
  }
  return m;
});

const cache = new WeakMap<StitchPlan, Uint8Array>();

/** 1 for each command index whose stitch lies underneath later stitching. */
export function underneathStitches(plan: StitchPlan): Uint8Array {
  const hit = cache.get(plan);
  if (hit) return hit;
  const { xs, ys, cmds } = plan;
  const n = cmds.length;
  const out = new Uint8Array(n);
  const b = plan.bounds;
  if (!b || n < 2) {
    cache.set(plan, out);
    return out;
  }
  const x0 = b.minX - CELL;
  const y0 = b.minY - CELL;
  const w = Math.ceil((b.maxX - b.minX) / CELL) + 3;
  const h = Math.ceil((b.maxY - b.minY) / CELL) + 3;
  const grid = new Uint16Array(w * h);
  const cellAt = (x: number, y: number) => {
    const cx = Math.floor((x - x0) / CELL);
    const cy = Math.floor((y - y0) / CELL);
    return cx < 0 || cy < 0 || cx >= w || cy >= h ? -1 : cy * w + cx;
  };
  const cells: number[] = [];
  for (let i = n - 1; i >= 1; i--) {
    if (cmds[i] !== CMD.STITCH) continue;
    const ax = xs[i - 1];
    const ay = ys[i - 1];
    const dx = xs[i] - ax;
    const dy = ys[i] - ay;
    const len = Math.hypot(dx, dy);
    if (len < 1) continue;
    let a = Math.atan2(dy, dx);
    if (a < 0) a += Math.PI;
    const bin = Math.min(BINS - 1, Math.floor((a / Math.PI) * BINS));
    const steps = Math.max(2, Math.ceil(len / (CELL / 2)));
    cells.length = 0;
    let crossed = 0;
    let last = -2;
    for (let k = 0; k <= steps; k++) {
      const c = cellAt(ax + (dx * k) / steps, ay + (dy * k) / steps);
      if (c < 0 || c === last) continue;
      last = c;
      cells.push(c);
      if (grid[c] & crossMasks[bin]) crossed++;
    }
    if (len >= MIN_LEN && cells.length && crossed / cells.length >= COVERED) out[i] = 1;
    const bit = 1 << bin;
    for (const c of cells) grid[c] |= bit;
  }
  // Short stitches (row ends, turns) go with the stitches around them: hidden when the
  // nearest longer stitches on both sides are hidden (underlay), shown otherwise (top layer).
  const long = (i: number) => cmds[i] === CMD.STITCH && Math.hypot(xs[i] - xs[i - 1], ys[i] - ys[i - 1]) >= MIN_LEN;
  let prevHidden = 0;
  for (let i = 1; i < n; i++) {
    if (cmds[i] !== CMD.STITCH) {
      prevHidden = 0;
      continue;
    }
    if (long(i)) {
      prevHidden = out[i];
      continue;
    }
    if (!prevHidden) continue;
    let j = i + 1;
    while (j < n && cmds[j] === CMD.STITCH && !long(j)) j++;
    const nextHidden = j < n && cmds[j] === CMD.STITCH && out[j] === 1;
    if (nextHidden) for (let k = i; k < j; k++) out[k] = 1;
    i = j - 1;
  }
  cache.set(plan, out);
  return out;
}
