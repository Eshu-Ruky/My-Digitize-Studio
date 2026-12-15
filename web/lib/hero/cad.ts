/** Geometry of the hero CAD viewport, shared by the server-rendered hero and the client viewport. */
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
export const HANDLE_Y = 295;

const at = (x: number, y: number) => [T.x + x * S, T.y + y * S] as const;

/** The four CAD callouts: label row (local y) and the artwork point each one names. */
export const CALLOUTS = [
  { y: 82, node: at(112, 22), title: "Bézier Node:", detail: "Apex Corner" },
  { y: 238, node: at(62, 170), title: "Satin Column", detail: `Path: ${SAMPLE_RUN.satinBorderMm}mm` },
  { y: 352, node: at(112, 198), title: "Fill Underlay", detail: "Layer" },
  { y: 468, node: at(160, 350), title: "Tatami Fill", detail: "Vector" },
] as const;
