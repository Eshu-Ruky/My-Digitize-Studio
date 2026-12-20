/** Stitches the studio's objects with the sample engine and paints them on the hoop. */
import { stitchObject, type StitchedObject } from "@/lib/studio/engine";
import type { ObjectSettings } from "@/lib/studio/presets";
import { paintThread, paintXray, type RenderObject } from "@/lib/studio/render";
import { strokeOf, type EdObject, type Geometry } from "./model";

export type View = "thread" | "xray";

function settingsOf(o: EdObject): ObjectSettings {
  return {
    stitch: o.stitch === "fill" ? "tatami" : o.stitch === "run" ? "run" : "satin",
    densityMm: o.densityMm,
    angleDeg: o.stitch === "fill" ? o.angleDeg : 0,
    thread: "navy", // unused: the studio paints with the object's own colour
    underlay: o.underlay && o.stitch !== "run",
    pullCompMm: 0.2,
    endCaps: false,
  };
}

/** Everything about an object that changes its stitches, beyond its outline. */
export const stitchKey = (o: EdObject) => [o.stitch, o.angleDeg, o.densityMm, o.underlay ? 1 : 0, o.widthMm].join("|");

export function stitch(o: EdObject, g: Geometry): StitchedObject {
  const stroke = strokeOf(o);
  const center = { x: g.box.x + g.box.w / 2, y: g.box.y + g.box.h / 2 };
  const radius = Math.hypot(g.box.w, g.box.h) / 2 + stroke / 2 + 2;
  return stitchObject(g.path, g.fillRule, g.outline, settingsOf(o), 1, center, radius, stroke);
}

export function renderObject(o: EdObject, g: Geometry, stitched: StitchedObject, limit?: number): RenderObject {
  return { stitched, settings: settingsOf(o), path: g.path, fillRule: g.fillRule, color: o.color, strokeMm: strokeOf(o) || undefined, limit };
}

export type Scene = {
  items: RenderObject[];
  hoop: { w: number; h: number };
  fabric: string;
  view: View;
  pxPerMm: number;
  /** The hoop's top-left corner on the canvas, in CSS pixels. */
  ox: number;
  oy: number;
};

export function paintScene(canvas: HTMLCanvasElement, s: Scene) {
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const cssW = canvas.clientWidth;
  const cssH = canvas.clientHeight;
  if (!cssW || !cssH) return;
  if (canvas.width !== Math.round(cssW * dpr) || canvas.height !== Math.round(cssH * dpr)) {
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
  }
  const ctx = canvas.getContext("2d")!;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const k = s.pxPerMm * dpr;
  ctx.setTransform(k, 0, 0, k, s.ox * dpr, s.oy * dpr);

  ctx.save();
  ctx.beginPath();
  ctx.roundRect(0, 0, s.hoop.w, s.hoop.h, 3);
  ctx.clip();
  if (s.view === "xray") {
    ctx.fillStyle = "#111621";
    ctx.fillRect(0, 0, s.hoop.w, s.hoop.h);
  } else {
    ctx.fillStyle = s.fabric;
    ctx.fillRect(0, 0, s.hoop.w, s.hoop.h);
    // A plain weave, light enough to read on any fabric colour.
    ctx.lineWidth = 0.12;
    for (const [shade, shift] of [["rgba(255,255,255,0.10)", 0], ["rgba(0,0,0,0.10)", 0.5]] as const) {
      ctx.strokeStyle = shade;
      ctx.beginPath();
      for (let y = shift; y < s.hoop.h; y += 1) {
        ctx.moveTo(0, y);
        ctx.lineTo(s.hoop.w, y);
      }
      for (let x = shift; x < s.hoop.w; x += 1) {
        ctx.moveTo(x, 0);
        ctx.lineTo(x, s.hoop.h);
      }
      ctx.stroke();
    }
  }
  ctx.restore();

  for (const item of s.items) {
    ctx.save();
    if (s.view === "xray") paintXray(ctx, item, 1);
    else paintThread(ctx, item, 1, s.pxPerMm, dpr);
    ctx.restore();
  }
  ctx.setTransform(1, 0, 0, 1, 0, 0);
}
