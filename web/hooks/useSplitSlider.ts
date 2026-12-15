"use client";
import { useCallback, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

const clamp = (v: number) => Math.min(100, Math.max(0, v));

/**
 * A before/after split, 0-100 (% from the left). Drag anywhere on the track with
 * mouse, pen or touch; the handle takes ArrowLeft/ArrowRight (2%), Home and End.
 */
export function useSplitSlider(initial = 50, step = 2) {
  const [value, setValue] = useState(initial);
  const [dragging, setDragging] = useState(false);
  const trackRef = useRef<HTMLDivElement>(null);

  const fromClientX = useCallback((clientX: number) => {
    const el = trackRef.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    if (r.width > 0) setValue(clamp(((clientX - r.left) / r.width) * 100));
  }, []);

  const trackProps = {
    ref: trackRef,
    onPointerDown(e: PointerEvent<HTMLDivElement>) {
      if (e.button !== 0) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      setDragging(true);
      fromClientX(e.clientX);
    },
    onPointerMove(e: PointerEvent<HTMLDivElement>) {
      if (dragging) fromClientX(e.clientX);
    },
    onPointerUp(e: PointerEvent<HTMLDivElement>) {
      e.currentTarget.releasePointerCapture(e.pointerId);
      setDragging(false);
    },
    onPointerCancel() {
      setDragging(false);
    },
  };

  const handleProps = {
    role: "slider" as const,
    tabIndex: 0,
    "aria-valuenow": Math.round(value),
    "aria-valuemin": 0,
    "aria-valuemax": 100,
    "aria-valuetext": `${Math.round(value)}% artwork, ${100 - Math.round(value)}% stitched`,
    "aria-orientation": "horizontal" as const,
    onKeyDown(e: KeyboardEvent<HTMLElement>) {
      const next =
        e.key === "ArrowLeft" || e.key === "ArrowDown" ? value - step
        : e.key === "ArrowRight" || e.key === "ArrowUp" ? value + step
        : e.key === "Home" ? 0
        : e.key === "End" ? 100
        : null;
      if (next === null) return;
      e.preventDefault();
      setValue(clamp(next));
    },
  };

  return { value, setValue, dragging, trackProps, handleProps };
}
