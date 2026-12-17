"use client";
import { useEffect, useRef, useState } from "react";
import { paint, type RenderInput } from "@/lib/studio/render";

const LOUPE_PX = 168;
const LOUPE_ZOOM = 3;
const MAX_PX_PER_MM = 11;

/**
 * The stitched design on its fabric. Moving a pointer over it opens a loupe
 * that magnifies the stitches under the cursor.
 */
export function StudioCanvas({ input, label, className = "aspect-[4/3] max-lg:aspect-[16/10]" }: { input: Omit<RenderInput, "pxPerMm"> | null; label: string; className?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const loupe = useRef<HTMLCanvasElement>(null);
  const [width, setWidth] = useState(0);
  const [loupeAt, setLoupeAt] = useState<{ x: number; y: number } | null>(null);

  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    const el = canvas.current;
    if (!el || !input || !width) return;
    // Fit the design with a margin, so a size change shows as denser or sparser stitches.
    // Capped, because past this zoom single stitches read as blocks instead of thread.
    const pxPerMm = Math.min((el.clientWidth * 0.84) / input.bounds.w, (el.clientHeight * 0.78) / input.bounds.h, MAX_PX_PER_MM);
    const frame = requestAnimationFrame(() => paint(el, { ...input, pxPerMm }));
    return () => cancelAnimationFrame(frame);
  }, [input, width]);

  useEffect(() => {
    const src = canvas.current;
    const dst = loupe.current;
    if (!src || !dst || !loupeAt) return;
    const ratio = src.width / src.clientWidth;
    dst.width = LOUPE_PX * ratio;
    dst.height = LOUPE_PX * ratio;
    const ctx = dst.getContext("2d")!;
    const side = (LOUPE_PX / LOUPE_ZOOM) * ratio;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(src, loupeAt.x * ratio - side / 2, loupeAt.y * ratio - side / 2, side, side, 0, 0, dst.width, dst.height);
  }, [loupeAt, input]);

  return (
    <div
      className={`relative w-full touch-pan-y bg-paper-2 ${className}`}
      onPointerMove={(e) => {
        if (e.pointerType === "touch") return;
        const box = e.currentTarget.getBoundingClientRect();
        setLoupeAt({ x: e.clientX - box.left, y: e.clientY - box.top });
      }}
      onPointerLeave={() => setLoupeAt(null)}
    >
      <canvas ref={canvas} role="img" aria-label={label} className="absolute inset-0 size-full">
        {label}
      </canvas>
      <noscript>
        <p className="absolute inset-0 flex items-center justify-center p-6 text-center text-ink-2">
          The sample studio draws its stitches with JavaScript. The upload form below works the same way and shows a full stitch preview.
        </p>
      </noscript>
      {loupeAt && (
        <canvas
          ref={loupe}
          aria-hidden="true"
          className="pointer-events-none absolute top-0 left-0 z-10 border-2 border-ink bg-paper"
          style={{
            width: LOUPE_PX,
            height: LOUPE_PX,
            transform: `translate(${loupeAt.x - LOUPE_PX / 2}px, ${loupeAt.y - LOUPE_PX - 16 < 0 ? loupeAt.y + 24 : loupeAt.y - LOUPE_PX - 16}px)`,
          }}
        />
      )}
    </div>
  );
}
