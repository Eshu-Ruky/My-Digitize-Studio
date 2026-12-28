/**
 * The wolf sample (public/hero/wolf-vector.svg) as the hero's film sews it. Every figure
 * is read from that stitch file, api/tests/stitch_files/wolf.dst, which the stitch engine
 * made: stitch commands, the design's extent, and the stitches in each colour block
 * (gold, navy, gold, white, navy). Make the film again from the new file before changing
 * these: the hero shows no number that didn't come out of the engine.
 */
export const SAMPLE_RUN = {
  stitches: 16487,
  widthMm: 84.2,
  heightMm: 89.8,
  colorStops: 5,
  format: ".DST",
  threads: [
    { hex: "#F0B03A", name: "Gold", stitches: 8107 },
    { hex: "#1E3052", name: "Navy", stitches: 5571 },
    { hex: "#F8FAFC", name: "White", stitches: 2809 },
  ],
} as const;
