/** Turns a sample design into canvas paths and sampled outlines, in mm at base size. */
import type opentype from "opentype.js";
import { textToOutline } from "@/lib/text-to-path";
import type { Outline } from "./engine";
import type { Preset, StudioObject } from "./presets";

export type ObjectGeometry = { id: string; path: Path2D; fillRule: CanvasFillRule; outline: Outline };
export type DesignGeometry = {
  objects: ObjectGeometry[];
  bounds: { x: number; y: number; w: number; h: number };
};

const SVG_NS = "http://www.w3.org/2000/svg";
const SAMPLE_MM = 0.5;

export function sampleOutline(d: string, dx: number, dy: number): Outline {
  const el = document.createElementNS(SVG_NS, "path");
  const rings: Outline = [];
  for (const sub of d.split(/(?=M)/).map((s) => s.trim()).filter(Boolean)) {
    el.setAttribute("d", sub);
    const total = el.getTotalLength();
    if (!(total > 0)) continue;
    const n = Math.max(4, Math.ceil(total / SAMPLE_MM));
    const ring: Outline[number] = [];
    for (let i = 0; i <= n; i++) {
      const p = el.getPointAtLength((total * i) / n);
      ring.push({ x: p.x + dx, y: p.y + dy });
    }
    rings.push(ring);
  }
  return rings;
}

function objectGeometry(obj: StudioObject, text: string, font: opentype.Font | null): ObjectGeometry | null {
  if (obj.kind === "shape") {
    return { id: obj.id, path: new Path2D(obj.d), fillRule: obj.fillRule, outline: sampleOutline(obj.d, 0, 0) };
  }
  if (!font || !text.trim()) return null;
  const { d, widthMm } = textToOutline(font, text, obj.capHeightMm);
  if (!d || !(widthMm > 0)) return null;
  const el = document.createElementNS(SVG_NS, "path");
  el.setAttribute("d", d);
  // Centre the line on the design; the outline's own left edge can sit off zero.
  const probe = sampleOutline(d, 0, 0).flat();
  const minX = Math.min(...probe.map((p) => p.x));
  const dx = obj.centerX - (minX + widthMm / 2);
  const dy = obj.baselineY;
  const path = new Path2D();
  path.addPath(new Path2D(d), new DOMMatrix().translate(dx, dy));
  return { id: obj.id, path, fillRule: "nonzero", outline: sampleOutline(d, dx, dy) };
}

export function buildGeometry(preset: Preset, text: string, font: opentype.Font | null): DesignGeometry | null {
  const objects = preset.objects.map((o) => objectGeometry(o, text, font)).filter((g): g is ObjectGeometry => g !== null);
  if (!objects.length) return null;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const o of objects) {
    for (const ring of o.outline) {
      for (const p of ring) {
        if (p.x < x0) x0 = p.x;
        if (p.y < y0) y0 = p.y;
        if (p.x > x1) x1 = p.x;
        if (p.y > y1) y1 = p.y;
      }
    }
  }
  return { objects, bounds: { x: x0, y: y0, w: x1 - x0, h: y1 - y0 } };
}

export function scaleOutline(outline: Outline, s: number): Outline {
  return outline.map((ring) => ring.map((p) => ({ x: p.x * s, y: p.y * s })));
}
