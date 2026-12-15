/**
 * Figures from one real engine run of the wolf sample (public/hero/wolf-vector.svg),
 * standard mode, 98.2 x 104.8 mm, DST. Re-run api/scripts/smoke_real_engine.py with the
 * wolf before changing the artwork, and copy the new figures here: the hero shows no
 * number that didn't come out of the engine.
 */
export const SAMPLE_RUN = {
  stitches: 21431,
  widthMm: 98.2,
  heightMm: 104.8,
  colorStops: 5,
  trims: 9,
  /** Engine estimate, seconds. */
  sewSeconds: 1607,
  /** Width of the gold satin border: 12 artwork units at 0.276 mm per unit. */
  satinBorderMm: 3.3,
  format: ".DST",
  threads: [
    { hex: "#D4A852", name: "Gold", stitches: 10624 },
    { hex: "#1B294A", name: "Navy", stitches: 7244 },
    { hex: "#C9D8E8", name: "Pale blue", stitches: 3563 },
  ],
  /** Stitches per cm² in 24 columns, left to right, read from the DST. */
  density: [218, 160, 263, 363, 327, 291, 366, 356, 436, 380, 384, 403, 408, 365, 392, 363, 353, 376, 293, 385, 335, 265, 144, 215],
} as const;
