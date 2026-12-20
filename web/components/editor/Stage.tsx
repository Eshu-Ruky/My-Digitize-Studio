"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import type { StitchedObject } from "@/lib/studio/engine";
import type { LessonGuide } from "@/lib/editor/lesson";
import { hoopOf, MIN_SIZE_MM, shapePath, strokeOf, type Design, type EdObject, type Geometry, type Kind, type ShapeKind } from "@/lib/editor/model";
import { paintScene, renderObject, type View } from "@/lib/editor/paint";

export type Tool = "select" | ShapeKind | "polygon" | "line";
type Pt = { x: number; y: number };
type Box = { x: number; y: number; w: number; h: number };
type Corner = "nw" | "ne" | "sw" | "se";

type Drag =
  | { mode: "create"; kind: ShapeKind; x0: number; y0: number }
  | { mode: "move"; id: string; start: Pt; orig: Pt; moved: boolean }
  | { mode: "resize"; id: string; kind: Kind; anchor: Pt; center: Pt; reach: number; h0: number; moved: boolean };

const PAD = 28;
const HANDLE = 12;
const DEFAULT_SIDE = 40;
/** Circles and stars are drawn with equal sides; the other shapes follow the drag. */
const EVEN: Kind[] = ["ellipse", "star"];

let probe: CanvasRenderingContext2D | null = null;
function hitContext() {
  if (!probe) probe = document.createElement("canvas").getContext("2d");
  return probe!;
}

function boxFrom(a: Pt, b: Pt, even: boolean): Box {
  let w = b.x - a.x;
  let h = b.y - a.y;
  if (even) {
    const side = Math.max(Math.abs(w), Math.abs(h));
    w = Math.sign(w || 1) * side;
    h = Math.sign(h || 1) * side;
  }
  return { x: Math.min(a.x, a.x + w), y: Math.min(a.y, a.y + h), w: Math.abs(w), h: Math.abs(h) };
}

/**
 * The hoop: the stitched design on a canvas, with the drawing, selecting and
 * resizing handled on an SVG layer above it. All positions are millimetres on the hoop.
 */
export function Stage({
  design, geoms, stitched, view, grid, tool, toolEpoch, selectedId, limits, needle, guide, label, children,
  onCreate, onSelect, onDraft, onCommitDraft, onDelete, onNudge, onCancelTool,
}: {
  design: Design;
  geoms: Map<string, Geometry>;
  stitched: Map<string, StitchedObject>;
  view: View;
  grid: boolean;
  tool: Tool;
  /** Changes each time a tool is picked, which drops a half-drawn shape. */
  toolEpoch: number;
  selectedId: string | null;
  /** While a sew-out plays: how many stitches of each object are sewn so far. */
  limits: Map<string, number> | null;
  needle: Pt | null;
  guide: LessonGuide | null;
  label: string;
  children?: React.ReactNode;
  onCreate: (kind: Kind, box: Box, pts?: [number, number][]) => void;
  onSelect: (id: string | null) => void;
  onDraft: (id: string, patch: Partial<EdObject>) => void;
  onCommitDraft: () => void;
  onDelete: () => void;
  onNudge: (dx: number, dy: number) => void;
  onCancelTool: () => void;
}) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const drag = useRef<Drag | null>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [preview, setPreview] = useState<{ kind: ShapeKind; box: Box } | null>(null);
  const [drawn, setDrawn] = useState<{ epoch: number; pts: Pt[] }>({ epoch: toolEpoch, pts: [] });
  const poly = drawn.epoch === toolEpoch ? drawn.pts : [];
  const setPoly = (pts: Pt[]) => setDrawn({ epoch: toolEpoch, pts });
  const [cursor, setCursor] = useState<Pt | null>(null);

  const hoop = hoopOf(design);
  const ppm = size.w ? Math.max(0.5, Math.min((size.w - 2 * PAD) / hoop.w, (size.h - 2 * PAD - 16) / hoop.h)) : 0;
  const ox = (size.w - hoop.w * ppm) / 2;
  const oy = (size.h - hoop.h * ppm) / 2 + 8;
  const drawing = tool === "polygon" || tool === "line";
  const points = drawing ? poly : [];
  const minPoints = tool === "polygon" ? 3 : 2;

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const items = useMemo(
    () =>
      design.objects.flatMap((o) => {
        const g = geoms.get(o.id);
        const s = stitched.get(o.id);
        return g && s ? [renderObject(o, g, s, limits ? (limits.get(o.id) ?? 0) : undefined)] : [];
      }),
    [design.objects, geoms, stitched, limits],
  );

  useEffect(() => {
    const el = canvas.current;
    if (!el || !ppm) return;
    const frame = requestAnimationFrame(() => paintScene(el, { items, hoop, fabric: design.fabric, view, pxPerMm: ppm, ox, oy }));
    return () => cancelAnimationFrame(frame);
  }, [items, hoop, design.fabric, view, ppm, ox, oy]);

  const toMm = (e: { clientX: number; clientY: number }): Pt => {
    const r = wrap.current!.getBoundingClientRect();
    return { x: (e.clientX - r.left - ox) / ppm, y: (e.clientY - r.top - oy) / ppm };
  };

  const selected = design.objects.find((o) => o.id === selectedId) ?? null;
  const selGeom = selected ? geoms.get(selected.id) : undefined;
  const selBox = useMemo(() => {
    if (!selected || !selGeom) return null;
    const pad = strokeOf(selected) / 2 + 1;
    return { x: selGeom.box.x - pad, y: selGeom.box.y - pad, w: selGeom.box.w + 2 * pad, h: selGeom.box.h + 2 * pad };
  }, [selected, selGeom]);

  function hit(p: Pt): EdObject | null {
    const ctx = hitContext();
    for (let i = design.objects.length - 1; i >= 0; i--) {
      const o = design.objects[i];
      const g = geoms.get(o.id);
      if (!g) continue;
      if (o.kind === "text") {
        if (p.x >= g.box.x - 1 && p.x <= g.box.x + g.box.w + 1 && p.y >= g.box.y - 1 && p.y <= g.box.y + g.box.h + 1) return o;
      } else if (o.stitch === "border" || o.stitch === "run" || o.kind === "line") {
        ctx.lineWidth = Math.max(strokeOf(o), 10 / ppm);
        if (ctx.isPointInStroke(g.path, p.x, p.y)) return o;
      } else if (ctx.isPointInPath(g.path, p.x, p.y, g.fillRule)) return o;
    }
    return null;
  }

  function finishDrawing() {
    if (!drawing || poly.length < minPoints) return;
    const xs = poly.map((p) => p.x);
    const ys = poly.map((p) => p.y);
    const x = Math.min(...xs);
    const y = Math.min(...ys);
    const w = Math.max(0.1, Math.max(...xs) - x);
    const h = Math.max(0.1, Math.max(...ys) - y);
    onCreate(tool, { x, y, w, h }, poly.map((p) => [(p.x - x) / w, (p.y - y) / h]));
    setPoly([]);
    setCursor(null);
  }

  function onPointerDown(e: React.PointerEvent<HTMLDivElement>) {
    if (e.button !== 0 || !ppm || limits) return;
    if ((e.target as HTMLElement).closest("[data-stage-ui]")) return;
    wrap.current?.focus({ preventScroll: true });
    const p = toMm(e);
    if (drawing) {
      const last = poly[poly.length - 1];
      const near = (a: Pt) => Math.hypot(a.x - p.x, a.y - p.y) * ppm < 9;
      if (poly.length >= minPoints && ((tool === "polygon" && near(poly[0])) || (last && near(last)))) finishDrawing();
      else setPoly([...poly, p]);
      return;
    }
    e.currentTarget.setPointerCapture(e.pointerId);
    if (tool !== "select") {
      drag.current = { mode: "create", kind: tool, x0: p.x, y0: p.y };
      setPreview({ kind: tool, box: { x: p.x, y: p.y, w: 0, h: 0 } });
      return;
    }
    if (selected && selBox) {
      const corners: [Corner, Pt][] = [
        ["nw", { x: selBox.x, y: selBox.y }],
        ["ne", { x: selBox.x + selBox.w, y: selBox.y }],
        ["sw", { x: selBox.x, y: selBox.y + selBox.h }],
        ["se", { x: selBox.x + selBox.w, y: selBox.y + selBox.h }],
      ];
      const grabbed = corners.find(([, c]) => Math.hypot(c.x - p.x, c.y - p.y) * ppm <= HANDLE + 4);
      if (grabbed && selGeom) {
        const b = selGeom.box;
        const anchor = { x: grabbed[0].includes("w") ? b.x + b.w : b.x, y: grabbed[0].includes("n") ? b.y + b.h : b.y };
        const center = { x: b.x + b.w / 2, y: b.y + b.h / 2 };
        drag.current = { mode: "resize", id: selected.id, kind: selected.kind, anchor, center, reach: Math.max(1, Math.hypot(p.x - center.x, p.y - center.y)), h0: selected.h, moved: false };
        return;
      }
    }
    const o = hit(p);
    onSelect(o ? o.id : null);
    if (o) drag.current = { mode: "move", id: o.id, start: p, orig: { x: o.x, y: o.y }, moved: false };
  }

  function onPointerMove(e: React.PointerEvent<HTMLDivElement>) {
    if (!ppm) return;
    const p = toMm(e);
    if (drawing) {
      if (poly.length) setCursor(p);
      return;
    }
    const d = drag.current;
    if (!d) return;
    if (d.mode === "create") {
      setPreview({ kind: d.kind, box: boxFrom({ x: d.x0, y: d.y0 }, p, EVEN.includes(d.kind)) });
    } else if (d.mode === "move") {
      const dx = p.x - d.start.x;
      const dy = p.y - d.start.y;
      if (!d.moved && Math.hypot(dx, dy) * ppm < 3) return;
      d.moved = true;
      onDraft(d.id, { x: Math.round((d.orig.x + dx) * 10) / 10, y: Math.round((d.orig.y + dy) * 10) / 10 });
    } else {
      d.moved = true;
      if (d.kind === "text") {
        // Lettering keeps its middle and grows or shrinks around it.
        const ratio = Math.max(0.1, Math.hypot(p.x - d.center.x, p.y - d.center.y) / d.reach);
        const h = Math.min(60, Math.max(MIN_SIZE_MM, Math.round(d.h0 * ratio * 10) / 10));
        onDraft(d.id, { h, y: Math.round((d.center.y - h / 2) * 10) / 10 });
      } else {
        const b = boxFrom(d.anchor, p, false);
        onDraft(d.id, { x: b.x, y: b.y, w: Math.max(MIN_SIZE_MM, b.w), h: Math.max(MIN_SIZE_MM, b.h) });
      }
    }
  }

  function onPointerUp(e: React.PointerEvent<HTMLDivElement>) {
    const d = drag.current;
    drag.current = null;
    if (!d) return;
    if (d.mode === "create") {
      const p = toMm(e);
      let box = boxFrom({ x: d.x0, y: d.y0 }, p, EVEN.includes(d.kind));
      if (box.w < MIN_SIZE_MM || box.h < MIN_SIZE_MM) {
        // A tap without a drag still makes a shape, centred on the tap and kept on the hoop.
        const side = Math.min(DEFAULT_SIDE, hoop.w - 10, hoop.h - 10);
        box = {
          x: Math.min(hoop.w - side - 5, Math.max(5, d.x0 - side / 2)),
          y: Math.min(hoop.h - side - 5, Math.max(5, d.y0 - side / 2)),
          w: side,
          h: side,
        };
      }
      setPreview(null);
      onCreate(d.kind, { x: Math.round(box.x * 10) / 10, y: Math.round(box.y * 10) / 10, w: Math.round(box.w * 10) / 10, h: Math.round(box.h * 10) / 10 });
    } else if (d.moved) onCommitDraft();
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLDivElement>) {
    if (e.target !== e.currentTarget) return;
    if (e.key === "Enter" && drawing) finishDrawing();
    else if (e.key === "Escape") {
      if (drawing || tool !== "select") {
        setPoly([]);
        setCursor(null);
        onCancelTool();
      } else onSelect(null);
    } else if ((e.key === "Delete" || e.key === "Backspace") && selected) onDelete();
    else if (e.key.startsWith("Arrow") && selected) {
      const step = e.shiftKey ? 5 : 1;
      onNudge(e.key === "ArrowLeft" ? -step : e.key === "ArrowRight" ? step : 0, e.key === "ArrowUp" ? -step : e.key === "ArrowDown" ? step : 0);
    } else return;
    e.preventDefault();
  }

  const px = (p: Pt) => ({ x: ox + p.x * ppm, y: oy + p.y * ppm });
  const mm = `translate(${ox} ${oy}) scale(${ppm})`;
  const gridLines: number[][] = [];
  if (grid && ppm) {
    for (let x = 10; x < hoop.w; x += 10) gridLines.push([x, 0, x, hoop.h]);
    for (let y = 10; y < hoop.h; y += 10) gridLines.push([0, y, hoop.w, y]);
  }
  const lineColor = view === "xray" || isDark(design.fabric) ? "rgba(255,255,255,0.14)" : "rgba(8,11,16,0.12)";
  const trail = cursor && points.length ? [...points, cursor] : points;

  return (
    <div
      ref={wrap}
      tabIndex={0}
      role="application"
      aria-label={`${label}. Arrow keys move the selected object, Delete removes it.`}
      className={`studio-stage ${tool === "select" ? "" : "cursor-crosshair"}`}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={() => {
        drag.current = null;
        setPreview(null);
      }}
      onKeyDown={onKeyDown}
    >
      <canvas ref={canvas} className="absolute inset-0 size-full" aria-hidden="true" />
      {ppm > 0 && (
        <svg className="pointer-events-none absolute inset-0 size-full" aria-hidden="true">
          <g transform={mm}>
            {gridLines.map(([x1, y1, x2, y2], i) => (
              <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke={lineColor} strokeWidth={x1 === hoop.w / 2 || y1 === hoop.h / 2 ? 1.6 : 1} vectorEffect="non-scaling-stroke" />
            ))}
            <rect x={0} y={0} width={hoop.w} height={hoop.h} rx={3} fill="none" stroke="var(--color-periwinkle)" strokeWidth={1.5} strokeDasharray="7 5" vectorEffect="non-scaling-stroke" />
            {guide && (
              <>
                <path d={shapePath(guide.kind, guide.box)} fill="rgba(243,211,138,0.16)" stroke="rgba(8,11,16,0.75)" strokeWidth={5} vectorEffect="non-scaling-stroke" />
                <path d={shapePath(guide.kind, guide.box)} fill="none" stroke="var(--color-gold)" strokeWidth={2.5} strokeDasharray="7 6" vectorEffect="non-scaling-stroke" />
              </>
            )}
            {preview && preview.box.w > 0 && (
              <path d={shapePath(preview.kind, preview.box)} fill="rgba(142,155,255,0.18)" stroke="var(--color-periwinkle)" strokeWidth={2} vectorEffect="non-scaling-stroke" />
            )}
            {trail.length > 0 && (
              <polyline points={trail.map((p) => `${p.x},${p.y}`).join(" ")} fill={tool === "polygon" ? "rgba(142,155,255,0.18)" : "none"} stroke="var(--color-periwinkle)" strokeWidth={2} vectorEffect="non-scaling-stroke" />
            )}
          </g>
          <text x={ox} y={oy - 10} className="num" fontSize={13} fill="var(--color-muted)">
            {hoop.label} hoop · {hoop.w} × {hoop.h} mm
          </text>
          {points.map((p, i) => {
            const c = px(p);
            return <circle key={i} cx={c.x} cy={c.y} r={i === 0 ? 6 : 4} fill={i === 0 ? "var(--color-gold)" : "var(--color-periwinkle)"} stroke="#080B10" strokeWidth={1.5} />;
          })}
          {guide &&
            [
              { n: "1", at: px({ x: guide.box.x, y: guide.box.y }) },
              { n: "2", at: px({ x: guide.box.x + guide.box.w, y: guide.box.y + guide.box.h }) },
            ].map((m) => (
              <g key={m.n}>
                <circle cx={m.at.x} cy={m.at.y} r={14} fill="var(--color-gold)" stroke="#080B10" strokeWidth={2} />
                <text x={m.at.x} y={m.at.y + 5} textAnchor="middle" fontSize={15} fontWeight={700} fill="#0A0D12" className="num">{m.n}</text>
              </g>
            ))}
          {selBox && !limits && (
            <g>
              <rect x={ox + selBox.x * ppm} y={oy + selBox.y * ppm} width={selBox.w * ppm} height={selBox.h * ppm} fill="none" stroke="var(--color-periwinkle)" strokeWidth={1.5} strokeDasharray="5 4" />
              {[
                [selBox.x, selBox.y],
                [selBox.x + selBox.w, selBox.y],
                [selBox.x, selBox.y + selBox.h],
                [selBox.x + selBox.w, selBox.y + selBox.h],
              ].map(([x, y], i) => (
                <rect key={i} x={ox + x * ppm - HANDLE / 2} y={oy + y * ppm - HANDLE / 2} width={HANDLE} height={HANDLE} rx={2} fill="#F8FAFC" stroke="var(--color-periwinkle)" strokeWidth={2} />
              ))}
            </g>
          )}
          {needle && (
            <g transform={`translate(${ox + needle.x * ppm} ${oy + needle.y * ppm})`} stroke="var(--color-gold)" strokeWidth={2}>
              <circle r={7} fill="none" />
              <line x1={-13} y1={0} x2={13} y2={0} />
              <line x1={0} y1={-13} x2={0} y2={13} />
            </g>
          )}
        </svg>
      )}
      {drawing && (
        <div data-stage-ui className="absolute inset-x-0 bottom-3 flex flex-wrap items-center justify-center gap-3 px-3">
          <p className="m-0 rounded-lg bg-obsidian/90 px-3 py-2 text-sm text-ink-2">
            {points.length < minPoints ? "Click on the hoop to place each corner." : tool === "polygon" ? "Click the gold dot or press Finish to close the shape." : "Press Finish when the line is done."}
          </p>
          <button type="button" className="btn-primary min-h-11 px-4 text-sm" disabled={points.length < minPoints} onClick={finishDrawing}>
            Finish
          </button>
        </div>
      )}
      {children}
    </div>
  );
}

function isDark(hex: string): boolean {
  const v = parseInt(hex.slice(1), 16);
  const r = (v >> 16) & 255;
  const g = (v >> 8) & 255;
  const b = v & 255;
  return 0.299 * r + 0.587 * g + 0.114 * b < 110;
}
