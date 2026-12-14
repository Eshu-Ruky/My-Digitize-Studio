/**
 * Typed text to vector outlines in the browser (opentype.js), sized in mm.
 *
 * This is the customer's preview and the outline record sent with the job.
 * The API stitches the text with `tools text-to-satin` from the same font file,
 * so what they see here is what gets digitized.
 */
import opentype from "opentype.js";

const cache = new Map<string, Promise<opentype.Font>>();

export function loadFontFromUrl(url: string): Promise<opentype.Font> {
  if (!cache.has(url)) {
    cache.set(
      url,
      fetch(url)
        .then((r) => {
          if (!r.ok) throw new Error(`font ${url}: ${r.status}`);
          return r.arrayBuffer();
        })
        .then((buf) => opentype.parse(buf)),
    );
  }
  return cache.get(url)!;
}

export function parseFont(data: ArrayBuffer): opentype.Font {
  return opentype.parse(data);
}

/** Cap height in font units: OS/2 sCapHeight, else the height of "H". */
function capHeightUnits(font: opentype.Font): number {
  const os2 = font.tables.os2 as { sCapHeight?: number } | undefined;
  if (os2?.sCapHeight) return os2.sCapHeight;
  const bb = font.charToGlyph("H").getBoundingBox();
  return bb.y2 - bb.y1 || font.unitsPerEm * 0.7;
}

export type TextOutline = {
  d: string;
  widthMm: number;
  heightMm: number;
  svg: string;
  missing: string[];
};

/**
 * Lay out one line so capitals are `capHeightMm` tall, with extra tracking of
 * `letterSpacingPct` percent of the font size. Coordinates are in mm.
 */
export function textToOutline(font: opentype.Font, text: string, capHeightMm: number, letterSpacingPct = 0): TextOutline {
  const fontSize = (capHeightMm * font.unitsPerEm) / capHeightUnits(font);
  const scale = fontSize / font.unitsPerEm;
  const glyphs = font.stringToGlyphs(text);
  const path = new opentype.Path();
  const missing: string[] = [];
  let x = 0;
  glyphs.forEach((g, i) => {
    if (g.index === 0 && text[i] !== " ") missing.push(text[i]);
    path.extend(g.getPath(x, 0, fontSize));
    x += (g.advanceWidth ?? 0) * scale + (fontSize * letterSpacingPct) / 100;
    if (i < glyphs.length - 1) x += font.getKerningValue(g, glyphs[i + 1]) * scale;
  });
  const bb = path.getBoundingBox();
  const w = Math.max(0, bb.x2 - bb.x1);
  const h = Math.max(0, bb.y2 - bb.y1);
  const d = path.toPathData(3);
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="${w.toFixed(2)}mm" height="${h.toFixed(2)}mm" ` +
    `viewBox="${bb.x1.toFixed(3)} ${bb.y1.toFixed(3)} ${w.toFixed(3)} ${h.toFixed(3)}"><path d="${d}"/></svg>`;
  return { d, widthMm: w, heightMm: h, svg, missing };
}
