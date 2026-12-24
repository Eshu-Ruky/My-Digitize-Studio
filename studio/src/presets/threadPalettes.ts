/**
 * Ready-made thread colors to pick from: Brother's 63-color set and Janome's 78-color set
 * from the machine file palettes (pyembroidery, MIT), 140 different colors together. A design
 * on the Brother or Janome chart gets that brand's thread numbers; for other charts, where we
 * have no color list, the colors come without numbers.
 */
import { JEF_PALETTE } from '../formats/jefPalette';
import { PEC_PALETTE } from '../formats/pecPalette';
import type { ThreadChart } from '../model/types';

export interface Swatch {
  name: string;
  hex: string;
  /** Thread number in the chart it came from, when the design uses that chart. */
  code: string | null;
}

/** Hue, saturation and lightness (0–1) of a #RRGGBB color. */
function hsl(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  const r = ((n >> 16) & 255) / 255;
  const g = ((n >> 8) & 255) / 255;
  const b = (n & 255) / 255;
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const l = (max + min) / 2;
  const d = max - min;
  if (d === 0) return [0, 0, l];
  const s = d / (1 - Math.abs(2 * l - 1));
  let h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  h /= 6;
  if (h < 0) h += 1;
  return [h, s, l];
}

/** Like a printed color card: whites to blacks first, then the rainbow, light to dark per hue. */
export function sortSwatches(list: Swatch[]): Swatch[] {
  const key = (sw: Swatch) => {
    const [h, s, l] = hsl(sw.hex);
    if (s < 0.12 || l > 0.96 || l < 0.06) return [0, 0, 1 - l];
    return [1, Math.floor(h * 12), 1 - l];
  };
  return list
    .map((sw) => ({ sw, k: key(sw) }))
    .sort((a, b) => a.k[0] - b.k[0] || a.k[1] - b.k[1] || a.k[2] - b.k[2])
    .map((x) => x.sw);
}

const BROTHER: Swatch[] = PEC_PALETTE.slice(1)
  .filter((t) => t.name !== 'Applique')
  .map((t) => ({ name: t.name, hex: t.hex.toUpperCase(), code: t.code }));
const JANOME: Swatch[] = JEF_PALETTE.slice(1).map((t) => ({ name: t.name, hex: t.hex.toUpperCase(), code: t.code }));

function unique(list: Swatch[]): Swatch[] {
  const seen = new Set<string>();
  return list.filter((sw) => (seen.has(sw.hex) ? false : (seen.add(sw.hex), true)));
}

const ALL = sortSwatches(unique([...BROTHER, ...JANOME]).map((sw) => ({ ...sw, code: null })));
const BY_CHART: Partial<Record<ThreadChart, Swatch[]>> = {
  // The brand's own colors keep their numbers; the other brand's fill in the gaps, unnumbered.
  brother: sortSwatches(unique([...BROTHER, ...JANOME.map((sw) => ({ ...sw, code: null }))])),
  janome: sortSwatches(unique([...JANOME, ...BROTHER.map((sw) => ({ ...sw, code: null }))])),
};

/** The colors to offer for a design that uses `chart` (140, numbered where we know the number). */
export function swatchesFor(chart: ThreadChart): Swatch[] {
  return BY_CHART[chart] ?? ALL;
}
