/** Geometry of the hero's sew-out viewport, shared by the server-rendered hero and the client viewport. */
import { SAMPLE_RUN } from "./sample-run";

/* Local drawing space: 800 x 620. The measuring frame runs 40..790 by 40..580. */
export const VB = { w: 800, h: 620 };
export const F = { x0: 40, x1: 790, y0: 40, y1: 580 };
export const FW = F.x1 - F.x0;
export const FH = F.y1 - F.y0;
/* The wolf's shape bounds (356 artwork units) fill 450 local units. */
export const S = 450 / 356;
export const T = { x: 190 - 22 * S, y: 70 - 22 * S };
export const MM = SAMPLE_RUN.widthMm / 450; // mm per local unit, so the rulers are true to the sample
export const HANDLE_Y = 310;
/** Left and right edge of the design, in local units. */
export const DESIGN = { x0: 190, x1: 640 };

const COLUMNS = SAMPLE_RUN.density;
const DENSITY_SUM = COLUMNS.reduce((a, b) => a + b, 0);

/**
 * Share of the sample's stitches that lie left of the needle bar (local x), read from the
 * engine's density columns. Only the full count is the engine's own figure; the running
 * count between the edges follows the columns.
 */
export function sewnShare(localX: number): number {
  const f = Math.min(1, Math.max(0, (localX - DESIGN.x0) / (DESIGN.x1 - DESIGN.x0)));
  const at = f * COLUMNS.length;
  const whole = Math.floor(at);
  let sum = 0;
  for (let i = 0; i < whole; i++) sum += COLUMNS[i];
  if (whole < COLUMNS.length) sum += COLUMNS[whole] * (at - whole);
  return sum / DENSITY_SUM;
}
