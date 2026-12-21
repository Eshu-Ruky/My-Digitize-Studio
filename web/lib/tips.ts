/**
 * Short design tips for customers, taken from the digitizing rulebook
 * (project file stitch-settings/digitizing-rulebook.md). The rulebook entry
 * behind each tip is named beside it, so the two can be checked against each other.
 *
 * House rule: a tip is short and sweet, two sentences at most.
 * Each tip's words live here once; the pages only decide when to show it.
 */
import { BUILTIN_FONTS } from "@/lib/fonts";

export type Tip = { id: string; title: string; text: string };

const MM_PER_IN = 25.4;
const inches = (mm: number) => `${(mm / MM_PER_IN).toFixed(1)} in`;

const tip = (id: string, title: string, text: string): Tip => ({ id, title, text });

/** The tips whose words never change. */
export const TIPS = {
  // L1: smallest satin letter is 5 to 6.35 mm with normal thread.
  smallLetters: tip("small-letters", "Small letters", "Letters under ¼ in (6 mm) tall can fill in and blur. Make them a little taller if you can."),
  // L3: lowercase is about 70 % of the capital height, so small text is set in capitals.
  lowercase: tip("lowercase", "Try capitals", "Lowercase letters are only about 70% as tall as capitals. At this size, ALL CAPITALS sew crisper."),
  // L3: script, serif and fancy fonts need about 12 to 12.7 mm.
  fancyFont: tip("fancy-font", "Script and serif fonts", "Script and serif fonts need about ½ in (12 mm) of height to sew cleanly. For smaller text, pick a bold block font."),
  // L26 and D1: no satin column under 1.5 mm lies flat.
  thinStrokes: tip("thin-strokes", "Thin strokes", "At this height the thinnest parts of the letters are under 1.5 mm wide and may not lie flat. Go a little taller or pick a bolder font."),
  // L22: outlines from ordinary computer fonts sew worse than fonts made for embroidery.
  customFont: tip("custom-font", "Your own font", "Fonts made for screens aren't drawn for thread, so very thin parts may not sew well. Check the letters closely in your stitch preview."),
  // A1, A2: photos, gradients, soft shading do not translate into thread.
  rasterArt: tip("raster-art", "Best artwork", "Photos, gradients and soft shadows don't turn into thread well. Flat colours with clean edges give the sharpest stitching."),
  // A4: a raster picture needs a transparent background or the background is sewn.
  background: tip("background", "Background", "A JPG background gets stitched along with your design. Use a PNG with a see-through background if you only want the design."),
  // A3, O1: six colours per design is a common limit; every change is a stop.
  manyColors: tip("many-colors", "Thread colours", "Every thread colour is a stop to change thread. Six colours or fewer sew faster and look cleaner."),
  // D3, D5: lines under 1.27 mm become a run stitch or are dropped.
  tinyDesign: tip("tiny-design", "Small design", "At this size, lines thinner than about 1.3 mm (1/20 in) blur or drop out. Bold, simple artwork works best this small."),
  // P11: block capitals and chunky shapes puff; thin scripts and fine detail fail.
  puffShapes: tip("puff-shapes", "3D puff", "3D puff loves bold block letters and chunky shapes. Thin lines and fine detail sew flat."),
  // A5, C3: usual sizes by placement.
  placement: tip("placement", "Common sizes", "Left chest is about 3.5 in wide, a cap front up to 4 × 2 in, a sleeve 3 × 1.5 in, and a jacket back about 11 in wide."),
  // X7, Q2: too many stitches in an area makes a stiff, board-like design.
  dense: tip("dense", "Lots of stitches", "This design packs in a lot of stitches, so it can feel stiff on a soft T-shirt. It sews best on sturdy fabric like twill, denim or a cap."),
  // P17: foam in the thread's colour; steam shrinks stray foam.
  puffFoam: tip("puff-foam", "Sewing 3D puff", "Use foam the same colour as the thread. After sewing, a few seconds of steam shrinks any foam peeking out."),
  // X8: satin longer than 6 to 7 mm snags and loops.
  satinWide: tip("satin-wide", "Too wide for satin", "Satin stitches longer than about 7 mm can snag and loop. Use Fill for a shape this wide."),
  // D6: fills are avoided on narrow shapes.
  fillNarrow: tip("fill-narrow", "Narrow shape", "Fill looks best on wider areas. A shape this narrow sews smoother as Satin."),
  // A13: letters made as fills look machine-made.
  textFill: tip("text-fill", "Lettering", "Letters look sharper and shinier in Satin. Fill suits only very large letters."),
  // A7: a patch border is satin at least 3 mm wide.
  borderNarrow: tip("border-narrow", "Patch edge", "If this will be cut out as a patch, make the border at least 3 mm wide. A narrower edge can let the cut fabric peek through."),
  // X1, X7, I12: rows tighter than about 0.35 mm pucker and stiffen.
  rowsTight: tip("rows-tight", "Rows very close", "Rows this close make stiff stitching that can pucker the fabric. About 0.4 mm covers well with normal thread."),
  // F17, F33: light thread on dark fabric needs more coverage, added in the underlay.
  lightOnDark: tip("light-on-dark", "Light on dark", "Light thread on dark fabric needs extra cover. Keep the underlay on and the rows at 0.4 mm or closer."),
  // L6, I7: underlay under anything bigger than tiny lettering.
  underlayOff: tip("underlay-off", "Underlay", "Underlay holds the fabric flat and lifts the top stitches. Leave it on for anything bigger than tiny lettering."),
  // L6: no underlay under letters below 5 mm.
  underlayTinyText: tip("underlay-tiny-text", "Tiny lettering", "Letters under 5 mm sew cleaner without underlay. Untick it for this lettering."),
  // X14: a fill at 0 degrees opens up beside a satin border; 45 degrees closes it.
  fillFlatBorder: tip("fill-flat-border", "Fill angle", "A fill sewn at 0° can pull open beside a border. An angle like 45° keeps the edge closed."),
  // A7 and the plan: the border sews after the shape it frames.
  borderFirst: tip("border-first", "Sewing order", "A border should sew after the shape it frames, or the shape will cover its inner edge. Move the border below that shape in the sewing order."),
  // L23: lettering over a fill: turn the fill away from the letters' stitch direction.
  textOverFill: tip("text-over-fill", "Letters on a fill", "Letters can sink into fill rows that run the same way as their stitches. Turn the fill underneath to about 45°."),
} as const;

/* ------------------------------------------------------------------ lettering */

export type LetteringFacts = {
  text: string;
  /** Capital height. */
  heightMm: number;
  /** A built-in font id, or null for the customer's own font. */
  fontId: string | null;
  /** Sewn as satin (the default) or as fill. */
  stitch?: "satin" | "fill";
};

const FANCY = /script|classic serif/i;

/** The single most useful lettering tip, or none. */
export function letteringTip(t: LetteringFacts): Tip | null {
  const text = t.text.trim();
  if (!text) return null;
  if (t.fontId === null) return TIPS.customFont;
  const font = BUILTIN_FONTS.find((f) => f.id === t.fontId);
  if (t.heightMm < 6.3) return TIPS.smallLetters;
  if (font && FANCY.test(font.style) && t.heightMm < 12) return TIPS.fancyFont;
  if (font && font.stem_ratio * t.heightMm < 1.5) return TIPS.thinStrokes;
  if (/[a-z]/.test(text) && t.heightMm < 9) return TIPS.lowercase;
  if (t.stitch === "fill" && t.heightMm < 15) return TIPS.textFill;
  return null;
}

/* ------------------------------------------------------------------ order form */

export type OrderFacts = {
  mode: "standard" | "3d_puff";
  /** Lower-case extension with the dot, or "" without a file. */
  fileExt: string;
  colorCount: number;
  widthMm: number;
  heightMm: number;
  lettering: LetteringFacts | null;
};

export function orderTips(f: OrderFacts): Tip[] {
  const out: (Tip | null)[] = [];
  const raster = [".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"].includes(f.fileExt);
  if (f.lettering) out.push(letteringTip(f.lettering));
  if (f.mode === "3d_puff") out.push(TIPS.puffShapes);
  if (raster) out.push(TIPS.rasterArt);
  if (f.fileExt === ".jpg" || f.fileExt === ".jpeg") out.push(TIPS.background);
  if (f.colorCount > 6) out.push(TIPS.manyColors);
  if (f.fileExt && Math.min(f.widthMm, f.heightMm) < 38) out.push(TIPS.tinyDesign);
  if (f.fileExt || f.lettering) out.push(TIPS.placement);
  return out.filter((t): t is Tip => t !== null);
}

/* ------------------------------------------------------------------ preview */

export type PreviewFacts = {
  mode: "standard" | "3d_puff";
  stitchCount: number;
  widthMm: number;
  heightMm: number;
  colorCount: number;
  lettering: LetteringFacts | null;
};

/**
 * Stitches per square centimetre of the design's box. A solid fill is about 110 to 160
 * (rulebook Q2), and the box includes bare fabric, so above 170 means stacked layers.
 */
export const stitchesPerCm2 = (f: Pick<PreviewFacts, "stitchCount" | "widthMm" | "heightMm">) =>
  f.stitchCount / Math.max(0.01, (f.widthMm / 10) * (f.heightMm / 10));

export function previewTips(f: PreviewFacts): Tip[] {
  const out: (Tip | null)[] = [];
  if (f.mode === "3d_puff") out.push(TIPS.puffFoam);
  if (f.lettering) out.push(letteringTip(f.lettering));
  if (f.stitchCount > 0 && stitchesPerCm2(f) > 170) out.push(TIPS.dense);
  if (f.colorCount > 6) out.push(TIPS.manyColors);
  return out.filter((t): t is Tip => t !== null);
}

/* ------------------------------------------------------------------ fabric (preview page) */

export const FABRICS = [
  // F18, F20, F30
  { id: "tshirt", label: "T-shirt", tip: tip("fabric-tshirt", "Backing and needle", "Use cut-away backing (two light layers on thin jersey) and a 75/11 ballpoint needle. Tear-away lets a T-shirt stretch and pucker.") },
  // F18, F8, F20
  { id: "polo", label: "Polo", tip: tip("fabric-polo", "Backing and needle", "Use medium cut-away backing and a ballpoint needle. A sheet of water-soluble topping stops stitches sinking into the pique.") },
  // F18, F8
  { id: "fleece", label: "Hoodie or fleece", tip: tip("fabric-fleece", "Backing and needle", "Use one or two layers of light no-show cut-away backing. Lay water-soluble topping on top so stitches don't sink into the pile.") },
  // C8
  { id: "cap", label: "Cap", tip: tip("fabric-cap", "Backing and needle", "Use 2.5 to 3 oz cap tear-away backing and a sharp 75/11 needle. Slow the machine to 500 to 700 stitches a minute.") },
  // F18, L2
  { id: "towel", label: "Towel", tip: tip("fabric-towel", "Backing and needle", "Use soft tear-away backing with water-soluble topping on top. Keep letters at least 0.3 in (7.6 mm) tall so the loops don't swallow them.") },
  // F18, F20
  { id: "denim", label: "Denim or canvas", tip: tip("fabric-denim", "Backing and needle", "Tear-away backing works on denim, twill and canvas. Use a sharp 75/11 or 80/12 needle.") },
  // F26, F19
  { id: "performance", label: "Sports top", tip: tip("fabric-performance", "Backing and needle", "Use one layer of no-show mesh plus a light cut-away, laid in opposite directions. Designs over 10,000 stitches tend to pucker on this fabric.") },
] as const;

export type FabricId = (typeof FABRICS)[number]["id"];

/** C3: most cap fronts take a design under about 2 to 2.25 in tall. */
export function capTooTall(heightMm: number): Tip | null {
  if (heightMm <= 57.2) return null;
  return tip("cap-too-tall", "Too tall for a cap", `This design is ${inches(heightMm)} tall, and most cap fronts fit about 2 in. Order it smaller for a cap.`);
}

/* ------------------------------------------------------------------ studio */

export type StudioObject = {
  id: string;
  kind: string;
  stitch: "fill" | "satin" | "border" | "run";
  color: string;
  angleDeg: number;
  densityMm: number;
  underlay: boolean;
  widthMm: number;
  text?: string;
  fontId?: string;
  /** The box the object really covers, in mm. */
  box: { x: number; y: number; w: number; h: number };
};

/** Relative brightness 0..1 of a #rrggbb colour. */
function lightness(hex: string): number {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!m) return 0.5;
  const v = parseInt(m[1], 16);
  return (0.2126 * ((v >> 16) & 255) + 0.7152 * ((v >> 8) & 255) + 0.0722 * (v & 255)) / 255;
}

const inside = (a: StudioObject["box"], b: StudioObject["box"]) =>
  a.x >= b.x - 0.5 && a.y >= b.y - 0.5 && a.x + a.w <= b.x + b.w + 0.5 && a.y + a.h <= b.y + b.h + 0.5;

/** Near 0° or 180°, the angle the rulebook warns about beside a border. */
const flatAngle = (deg: number) => {
  const a = ((deg % 180) + 180) % 180;
  return a < 8 || a > 172;
};
/** Rows parallel to the level or upright satin stitches of lettering. */
const squareAngle = (deg: number) => {
  const a = ((deg % 90) + 90) % 90;
  return a < 12 || a > 78;
};

/** Tips for the selected object, most useful first. */
export function studioObjectTips(o: StudioObject, all: StudioObject[], fabric: string): Tip[] {
  const out: (Tip | null)[] = [];
  const index = all.findIndex((x) => x.id === o.id);
  const short = Math.min(o.box.w, o.box.h);

  if (o.kind === "text") {
    out.push(letteringTip({ text: o.text ?? "", heightMm: o.box.h, fontId: o.fontId ?? null, stitch: o.stitch === "fill" ? "fill" : "satin" }));
    if (o.underlay && o.box.h < 5) out.push(TIPS.underlayTinyText);
    // L23: letters sewn over a fill whose rows run level or upright.
    const under = all.slice(0, index).find((x) => x.stitch === "fill" && x.kind !== "text" && inside(o.box, x.box) && squareAngle(x.angleDeg));
    if (under) out.push(TIPS.textOverFill);
  } else {
    if (o.stitch === "satin" && short > 8) out.push(TIPS.satinWide);
    if (o.stitch === "fill" && short < 6) out.push(TIPS.fillNarrow);
    if (o.stitch === "border" && o.kind !== "line" && o.widthMm < 3) out.push(TIPS.borderNarrow);
    if (o.stitch === "border" && all.slice(index + 1).some((x) => x.stitch !== "border" && x.stitch !== "run" && x.kind !== "text" && inside(x.box, o.box) && inside(o.box, x.box))) {
      out.push(TIPS.borderFirst);
    }
    if (o.stitch === "fill" && flatAngle(o.angleDeg) && all.some((x) => x.stitch === "border" && x.kind !== "line")) out.push(TIPS.fillFlatBorder);
  }

  if (o.stitch !== "run") {
    if (o.densityMm < 0.36) out.push(TIPS.rowsTight);
    if (lightness(o.color) > 0.7 && lightness(fabric) < 0.3 && (!o.underlay || o.densityMm > 0.42)) out.push(TIPS.lightOnDark);
    else if (!o.underlay && (o.kind === "text" ? o.box.h >= 6 : short >= 5)) out.push(TIPS.underlayOff);
  }
  return out.filter((t): t is Tip => t !== null);
}

/** Tips about the design as a whole. */
export function studioDesignTips(all: StudioObject[]): Tip[] {
  const colours = new Set(all.map((o) => o.color.toLowerCase())).size;
  return colours > 6 ? [TIPS.manyColors] : [];
}
