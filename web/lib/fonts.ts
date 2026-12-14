import catalog from "./generated/fonts.json";
import type { Mode } from "./config";

export type BuiltinFont = {
  id: string;
  family: string;
  file: string;
  style: string;
  stem_ratio: number;
  puff_compatible: boolean;
  merge_joins: boolean;
};

export type FontChoice =
  | { source: "builtin"; font: BuiltinFont }
  | { source: "custom"; name: string; data: ArrayBuffer; file: File };

export const BUILTIN_FONTS: BuiltinFont[] = catalog.fonts;
const PUFF_MIN = catalog.puff_column_min_mm;
const PUFF_MAX = catalog.puff_column_max_mm;

/**
 * Letter heights at which the font's strokes are 3-7 mm wide, the column
 * width 3D puff needs (cli-anything-inkstitch skills/3d-puff/SKILL.md).
 */
export function puffHeightRangeMm(font: BuiltinFont): [number, number] {
  return [PUFF_MIN / font.stem_ratio, PUFF_MAX / font.stem_ratio];
}

/** 3D Puff shows only puff fonts; Standard Flat shows every font. */
export function fontsForMode(mode: Mode): BuiltinFont[] {
  return mode === "3d_puff" ? BUILTIN_FONTS.filter((f) => f.puff_compatible) : BUILTIN_FONTS;
}

export function fontUrl(font: BuiltinFont): string {
  return `/fonts/${encodeURIComponent(font.file)}`;
}
