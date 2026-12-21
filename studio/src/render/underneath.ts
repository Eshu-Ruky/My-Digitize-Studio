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
/** Fine grid (0.1 mm) for stitches lying parallel under later rows. */
const FINE = 1;
/** How far to each side (0.1 mm) later parallel rows may lie and still cover a stitch. */
const SIDE = 4;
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
  // Parallel cover: a stitch lying along later rows of its own thread is covered only when
  // those rows run on BOTH sides of it (a travel run under a fill). Each row of the top layer has later rows on
  // one side only (the rows sewn after it), so the top layer stays.
  const fw = Math.ceil((b.maxX - b.minX) / FINE) + 2 * CELL + 3;
  const fh = Math.ceil((b.maxY - b.minY) / FINE) + 2 * CELL + 3;
  const fine = new Uint16Array(fw * fh);
  const fineAt = (x: number, y: number) => {
    const cx = Math.round((x - x0) / FINE);
    const cy = Math.round((y - y0) / FINE);
    return cx < 0 || cy < 0 || cx >= fw || cy >= fh ? -1 : cy * fw + cx;
  };
  const sideCovered = (px: number, py: number, nx: number, ny: number, near: number) => {
    let plus = false;
    let minus = false;
    for (let d = 2; d <= SIDE && !(plus && minus); d++) {
      if (!plus) {
        const c = fineAt(px + nx * d, py + ny * d);
        plus = c >= 0 && (fine[c] & near) !== 0;
      }
      if (!minus) {
        const c = fineAt(px - nx * d, py - ny * d);
        minus = c >= 0 && (fine[c] & near) !== 0;
      }
    }
    return plus && minus;
  };
  const cellAt = (x: number, y: number) => {
    const cx = Math.floor((x - x0) / CELL);
    const cy = Math.floor((y - y0) / CELL);
    return cx < 0 || cy < 0 || cx >= w || cy >= h ? -1 : cy * w + cx;
  };
  // Travel runs: 5+ running stitches in a row, each 0.8-3 mm, never turning back. Rows of a
  // fill or satin turn back at every row and use longer stitches, so they never qualify.
  const run = new Uint8Array(n);
  {
    let start = -1;
    const flush = (end: number) => {
      if (start >= 0 && end - start >= 5) run.fill(1, start, end);
      start = -1;
    };
    for (let i = 1; i < n; i++) {
      const ok = cmds[i] === CMD.STITCH && (() => {
        const L = Math.hypot(xs[i] - xs[i - 1], ys[i] - ys[i - 1]);
        return L >= 8 && L <= 30;
      })();
      if (!ok) {
        flush(i);
        continue;
      }
      if (start >= 0) {
        const turn = (xs[i] - xs[i - 1]) * (xs[i - 1] - xs[i - 2]) + (ys[i] - ys[i - 1]) * (ys[i - 1] - ys[i - 2]);
        if (turn <= 0) {
          flush(i);
        }
      }
      if (start < 0) start = i;
    }
    flush(n);
  }
  const cells: number[] = [];
  for (let i = n - 1; i >= 1; i--) {
    // Parallel cover only counts within one thread: another colour beside a row is its edge,
    // not a cover over it.
    if (cmds[i] === CMD.COLOR_CHANGE) fine.fill(0);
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
    const nx = -dy / len;
    const ny = dx / len;
    const near = ((1 << bin) | (1 << ((bin + 1) % BINS)) | (1 << ((bin + BINS - 1) % BINS))) & 0xffff;
    cells.length = 0;
    let crossed = 0;
    let samples = 0;
    let last = -2;
    for (let k = 0; k <= steps; k++) {
      const px = ax + (dx * k) / steps;
      const py = ay + (dy * k) / steps;
      const c = cellAt(px, py);
      if (c < 0) continue;
      if (c !== last) {
        last = c;
        cells.push(c);
      }
      samples++;
      if (grid[c] & crossMasks[bin] || (run[i] && sideCovered(px, py, nx, ny, near))) crossed++;
    }
    if (len >= MIN_LEN && samples && crossed / samples >= COVERED) out[i] = 1;
    const bit = 1 << bin;
    for (const c of cells) grid[c] |= bit;
    const fsteps = Math.ceil(len / (FINE / 2));
    for (let k = 0; k <= fsteps; k++) {
      const c = fineAt(ax + (dx * k) / fsteps, ay + (dy * k) / fsteps);
      if (c >= 0) fine[c] |= bit;
    }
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
