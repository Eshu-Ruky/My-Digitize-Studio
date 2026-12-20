/** Paints the sample studio's canvas: the fabric, then each object's stitches. */
import type { StitchedObject } from "./engine";
import { FABRICS, THREADS, type FabricId, type ObjectSettings } from "./presets";

export type RenderObject = {
  stitched: StitchedObject;
  settings: ObjectSettings;
  path: Path2D;
  fillRule: CanvasFillRule;
  /** A CSS colour for the thread, in place of the named thread in the settings. */
  color?: string;
  /** Over zero, the object is the path's stroke of this width in mm. */
  strokeMm?: number;
  /** Paint only this many top stitches, for a sew-out in progress. */
  limit?: number;
};
export type RenderInput = {
  objects: RenderObject[];
  /** Design bounds in mm at the chosen size. */
  bounds: { x: number; y: number; w: number; h: number };
  /** Geometry scale from base size to the chosen size. */
  scale: number;
  /** Screen pixels per mm. */
  pxPerMm: number;
  fabric: FabricId;
  xray: boolean;
};

const resolved = new Map<string, string>();
let probe: HTMLSpanElement | null = null;

/** Resolve a CSS colour expression built from the page's tokens into a string the canvas accepts. */
function css(expr: string): string {
  const hit = resolved.get(expr);
  if (hit) return hit;
  if (!probe) {
    probe = document.createElement("span");
    probe.hidden = true;
    document.body.appendChild(probe);
  }
  probe.style.color = expr;
  const value = getComputedStyle(probe).color;
  resolved.set(expr, value);
  return value;
}

const token = (name: string) => `var(${name})`;
/** A token name (--color-…) or any CSS colour. */
const colour = (c: string) => (c.startsWith("--") ? token(c) : c);
const darker = (name: string, keep: number) => css(`color-mix(in oklab, ${colour(name)} ${keep}%, var(--color-shade))`);
const lighter = (name: string, keep: number) => css(`color-mix(in oklab, ${colour(name)} ${keep}%, var(--color-light))`);

function seeded(seed: number) {
  let s = seed;
  return () => {
    s = (s * 1664525 + 1013904223) % 4294967296;
    return s / 4294967296;
  };
}

function paintFabric(ctx: CanvasRenderingContext2D, fabric: FabricId, wMm: number, hMm: number) {
  const name = FABRICS.find((f) => f.id === fabric)!.token;
  ctx.fillStyle = css(token(name));
  ctx.fillRect(0, 0, wMm, hMm);
  ctx.lineCap = "butt";
  if (fabric === "twill") {
    ctx.strokeStyle = lighter(name, 86);
    ctx.lineWidth = 0.42;
    ctx.beginPath();
    for (let x = -hMm; x < wMm; x += 1.3) {
      ctx.moveTo(x, 0);
      ctx.lineTo(x + hMm, hMm);
    }
    ctx.stroke();
  } else if (fabric === "canvas") {
    ctx.strokeStyle = darker(name, 84);
    ctx.lineWidth = 0.22;
    ctx.beginPath();
    for (let y = 0.5; y < hMm; y += 1) {
      ctx.moveTo(0, y);
      ctx.lineTo(wMm, y);
    }
    for (let x = 0.5; x < wMm; x += 1) {
      ctx.moveTo(x, 0);
      ctx.lineTo(x, hMm);
    }
    ctx.stroke();
  } else if (fabric === "pique") {
    ctx.fillStyle = darker(name, 88);
    let odd = false;
    for (let y = 0; y < hMm; y += 0.9, odd = !odd) {
      for (let x = odd ? 0.9 : 0; x < wMm; x += 1.8) {
        ctx.beginPath();
        ctx.moveTo(x, y - 0.42);
        ctx.lineTo(x + 0.5, y);
        ctx.lineTo(x, y + 0.42);
        ctx.lineTo(x - 0.5, y);
        ctx.fill();
      }
    }
  } else {
    const rand = seeded(7);
    ctx.lineWidth = 0.3;
    ctx.lineCap = "round";
    for (const shade of [darker(name, 88), lighter(name, 84)]) {
      ctx.strokeStyle = shade;
      ctx.beginPath();
      for (let i = 0; i < wMm * hMm * 0.6; i++) {
        const x = rand() * wMm;
        const y = rand() * hMm;
        const a = rand() * Math.PI;
        ctx.moveTo(x, y);
        ctx.lineTo(x + Math.cos(a) * 0.9, y + Math.sin(a) * 0.9);
      }
      ctx.stroke();
    }
  }
}

/** Stroke the part of every segment between fractions a and b of its length. */
function strokeParts(ctx: CanvasRenderingContext2D, segs: number[], a: number, b: number, pick?: (i: number) => boolean) {
  ctx.beginPath();
  for (let i = 0; i < segs.length; i += 4) {
    if (pick && !pick(i / 4)) continue;
    const dx = segs[i + 2] - segs[i];
    const dy = segs[i + 3] - segs[i + 1];
    ctx.moveTo(segs[i] + dx * a, segs[i + 1] + dy * a);
    ctx.lineTo(segs[i] + dx * b, segs[i + 1] + dy * b);
  }
  ctx.stroke();
}

export function paintThread(ctx: CanvasRenderingContext2D, o: RenderObject, scale: number, pxPerMm: number, dpr: number) {
  const { stitched, settings } = o;
  const name = o.color ?? THREADS.find((t) => t.id === settings.thread)!.token;
  const scaled = new Path2D();
  scaled.addPath(o.path, new DOMMatrix().scale(scale));
  const puff = settings.stitch === "puff";
  const total = stitched.top.length / 4;
  const limit = o.limit === undefined ? total : Math.min(total, o.limit);
  if (limit <= 0) return;
  const sewn = (i: number) => i < limit;

  if (settings.stitch !== "run" && limit >= total) {
    ctx.save();
    if (puff) {
      ctx.shadowColor = css("color-mix(in oklab, var(--color-shade) 55%, transparent)");
      ctx.shadowBlur = 1.4 * pxPerMm * dpr;
      ctx.shadowOffsetX = 0.9 * pxPerMm * dpr;
      ctx.shadowOffsetY = 1.1 * pxPerMm * dpr;
    }
    if (o.strokeMm) {
      ctx.strokeStyle = darker(name, 62);
      ctx.lineWidth = o.strokeMm * scale;
      ctx.lineJoin = "round";
      ctx.stroke(scaled);
    } else {
      ctx.fillStyle = darker(name, 62);
      ctx.fill(scaled, o.fillRule);
    }
    ctx.restore();
  }

  const shades = [css(colour(name)), lighter(name, 88), darker(name, 88)];
  if (settings.stitch === "tatami") {
    ctx.lineCap = "butt";
    ctx.lineWidth = Math.max(0.3, settings.densityMm * 0.95);
    shades.forEach((shade, k) => {
      ctx.strokeStyle = shade;
      strokeParts(ctx, stitched.top, 0.04, 0.96, (i) => sewn(i) && stitched.rows[i] % 3 === k);
    });
  } else if (settings.stitch === "run") {
    ctx.lineCap = "round";
    ctx.lineWidth = 0.42;
    ctx.strokeStyle = darker(name, 70);
    strokeParts(ctx, stitched.top, 0, 1, sewn);
    ctx.lineWidth = 0.3;
    ctx.strokeStyle = shades[0];
    strokeParts(ctx, stitched.top, 0.08, 0.92, sewn);
  } else {
    ctx.lineCap = "butt";
    ctx.lineWidth = Math.max(0.28, settings.densityMm * 1.3);
    shades.forEach((shade, k) => {
      ctx.strokeStyle = shade;
      strokeParts(ctx, stitched.top, 0, 1, (i) => sewn(i) && stitched.rows[i] % 3 === k);
    });
    // Thread sheen: the middle of each stitch catches the light; over foam the ends roll away from it.
    ctx.globalAlpha = puff ? 0.5 : 0.32;
    ctx.strokeStyle = lighter(name, 62);
    strokeParts(ctx, stitched.top, puff ? 0.16 : 0.3, puff ? 0.46 : 0.6, sewn);
    if (puff) {
      ctx.globalAlpha = 0.3;
      ctx.strokeStyle = darker(name, 55);
      strokeParts(ctx, stitched.top, 0, 0.1);
      strokeParts(ctx, stitched.top, 0.86, 1);
      ctx.globalAlpha = 0.6;
      ctx.lineWidth = 0.35;
      strokeParts(ctx, stitched.caps, 0, 1);
    }
    ctx.globalAlpha = 1;
  }
}

export function paintXray(ctx: CanvasRenderingContext2D, o: RenderObject, scale: number) {
  const { stitched, settings } = o;
  const name = o.color ?? THREADS.find((t) => t.id === settings.thread)!.token;
  const scaled = new Path2D();
  scaled.addPath(o.path, new DOMMatrix().scale(scale));
  ctx.globalAlpha = 0.16;
  if (o.strokeMm) {
    ctx.strokeStyle = css(colour(name));
    ctx.lineWidth = o.strokeMm * scale;
    ctx.lineJoin = "round";
    ctx.stroke(scaled);
  } else if (settings.stitch !== "run") {
    ctx.fillStyle = css(colour(name));
    ctx.fill(scaled, o.fillRule);
  }
  ctx.globalAlpha = 1;
  ctx.lineCap = "round";
  ctx.strokeStyle = css(token("--color-accent-2"));
  ctx.lineWidth = 0.28;
  strokeParts(ctx, stitched.under, 0, 1);
  strokeParts(ctx, stitched.caps, 0, 1);
  ctx.strokeStyle = css(token("--color-ink"));
  ctx.globalAlpha = 0.6;
  ctx.lineWidth = 0.1;
  strokeParts(ctx, stitched.top, 0, 1);
  ctx.globalAlpha = 0.85;
  ctx.fillStyle = css(token("--color-ink"));
  const top = stitched.top;
  for (let i = 0; i < top.length; i += 4) ctx.fillRect(top[i] - 0.11, top[i + 1] - 0.11, 0.22, 0.22);
  ctx.globalAlpha = 1;
}

export function paint(canvas: HTMLCanvasElement, input: RenderInput) {
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const cssW = canvas.clientWidth;
  const cssH = canvas.clientHeight;
  if (!cssW || !cssH) return;
  if (canvas.width !== Math.round(cssW * dpr) || canvas.height !== Math.round(cssH * dpr)) {
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
  }
  const ctx = canvas.getContext("2d")!;
  const k = input.pxPerMm * dpr;
  ctx.setTransform(k, 0, 0, k, 0, 0);
  const wMm = cssW / input.pxPerMm;
  const hMm = cssH / input.pxPerMm;
  if (input.xray) {
    ctx.fillStyle = css(token("--color-paper-2"));
    ctx.fillRect(0, 0, wMm, hMm);
  } else {
    paintFabric(ctx, input.fabric, wMm, hMm);
  }
  // Centre the design on the canvas.
  ctx.translate(wMm / 2 - (input.bounds.x + input.bounds.w / 2), hMm / 2 - (input.bounds.y + input.bounds.h / 2));
  for (const o of input.objects) {
    if (input.xray) paintXray(ctx, o, input.scale);
    else paintThread(ctx, o, input.scale, input.pxPerMm, dpr);
  }
  ctx.setTransform(1, 0, 0, 1, 0, 0);
}
