/**
 * Will this SVG puff at this size? An estimate from the shapes' measured
 * thickness (POST /api/measure-svg), checked again by the engine.
 * 3D puff needs columns about 3-7 mm wide; suggestions aim inside that range.
 */
import { MIN_SIDE_MM, PRICING } from "./pricing";

export type SvgMeasure = { box_mm: [number, number]; widths_mm: number[] };
export type PuffFit =
  | { ok: true }
  | { ok: false; reason: "thin" | "wide"; suggest: { w: number; h: number } | null };

const PUFF_MIN = 3;
const PUFF_MAX = 7;
const AIM_THIN = 4; // a thin design is scaled until its thickest part is about this
const AIM_WIDE = 6; // a wide one until its thinnest part is about this

export function puffFit(m: SvgMeasure, wMm: number, hMm: number): PuffFit {
  const [bw, bh] = m.box_mm;
  if (!(bw > 0 && bh > 0) || m.widths_mm.length === 0) return { ok: true };
  const scale = Math.min(wMm / bw, hMm / bh); // the engine fits the artwork inside the box
  const widths = m.widths_mm.map((x) => x * scale);
  if (widths.some((x) => x >= PUFF_MIN && x <= PUFF_MAX)) return { ok: true };

  const thin = widths.filter((x) => x < PUFF_MIN);
  const reason = thin.length ? "thin" : "wide";
  const k = thin.length ? AIM_THIN / Math.max(...thin) : AIM_WIDE / Math.min(...widths);
  const w = wMm * k;
  const h = hMm * k;
  const fits = Math.max(w, h) <= PRICING.max_side_mm && Math.min(w, h) >= MIN_SIDE_MM;
  return { ok: false, reason, suggest: fits ? { w, h } : null };
}
