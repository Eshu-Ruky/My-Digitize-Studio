"use client";
import { useEffect, useRef } from "react";

const LINE_1 = "No strings.";
const LINE_2 = "Just thread.";

/** Where the light sits when nobody is pointing: up and to the left, like the rest of the page. */
const REST = { rx: 0, ry: 0, lx: 0.62, ly: 0.78 };

/**
 * The hero headline. "No strings." stays an artwork outline; "Just thread." is sewn across in
 * gold and then rises like 3D puff. The whole intro is CSS (app/hero.css), so it starts with the
 * first paint and the finished headline is what shows without scripts or with motion turned off.
 * This component only adds the pointer: the words lean toward it and the light follows it.
 */
export function HeroHeadline() {
  const ref = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    const h1 = ref.current;
    const hero = h1?.closest<HTMLElement>(".hero");
    const face = h1?.querySelector<HTMLElement>(".puff-ln-2");
    if (!h1 || !hero || !face) return;
    // A mouse only: nothing to follow on a touch screen, and nothing moves if motion is off.
    if (!window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const clamp = (x: number, a: number, b: number) => Math.min(b, Math.max(a, x));
    const now = { ...REST, sx: 0, sy: 0 };
    let target = { ...now };
    let pointing = false;
    let frame = 0;

    const rest = () => {
      const r = face.getBoundingClientRect();
      return { ...REST, sx: r.width * 0.3, sy: r.height * 0.3 };
    };

    const draw = () => {
      frame = 0;
      let moving = false;
      for (const key of Object.keys(now) as (keyof typeof now)[]) {
        const gap = target[key] - now[key];
        if (Math.abs(gap) > 0.002) moving = true;
        now[key] += gap * 0.16;
      }
      const s = h1.style;
      s.setProperty("--puff-rx", now.rx.toFixed(2));
      s.setProperty("--puff-ry", now.ry.toFixed(2));
      s.setProperty("--puff-lx", now.lx.toFixed(3));
      s.setProperty("--puff-ly", now.ly.toFixed(3));
      s.setProperty("--puff-sx", `${now.sx.toFixed(0)}px`);
      s.setProperty("--puff-sy", `${now.sy.toFixed(0)}px`);
      if (moving) {
        frame = requestAnimationFrame(draw);
      } else if (!pointing) {
        // back at rest: hand the values back to the stylesheet, so a resize can't leave them stale
        for (const name of ["rx", "ry", "lx", "ly", "sx", "sy"]) s.removeProperty(`--puff-${name}`);
      }
    };
    const run = () => {
      if (!frame) frame = requestAnimationFrame(draw);
    };

    const onMove = (e: PointerEvent) => {
      if (e.pointerType !== "mouse") return;
      const r = h1.getBoundingClientRect();
      const f = face.getBoundingClientRect();
      if (!pointing) {
        pointing = true;
        Object.assign(now, rest());
      }
      const cx = r.left + r.width * 0.4;
      const cy = r.top + r.height / 2;
      const nx = clamp((e.clientX - cx) / 520, -1, 1);
      const ny = clamp((e.clientY - cy) / 320, -1, 1);
      // shadows fall away from the pointer; keep some depth when it is right over the words
      const far = Math.hypot(cx - e.clientX, cy - e.clientY) || 1;
      const mix = clamp(far / 160, 0, 1);
      target = {
        rx: -ny * 7,
        ry: nx * 9,
        lx: REST.lx + ((cx - e.clientX) / far - REST.lx) * mix,
        ly: REST.ly + ((cy - e.clientY) / far - REST.ly) * mix,
        sx: e.clientX - f.left,
        sy: e.clientY - f.top,
      };
      run();
    };
    const onLeave = () => {
      if (!pointing) return;
      pointing = false;
      target = rest();
      run();
    };

    hero.addEventListener("pointermove", onMove);
    hero.addEventListener("pointerleave", onLeave);
    return () => {
      hero.removeEventListener("pointermove", onMove);
      hero.removeEventListener("pointerleave", onLeave);
      cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <>
      <h1 ref={ref} className="hero-h1 hero-puff">
        <span className="puff-wrap">
          <span className="puff-ln puff-ln-1">
            <span className="puff-lay puff-art">{LINE_1}</span>
          </span>{" "}
          {/* The two gold layers (side and top of the raised letters) are drawn by the stylesheet from data-text, so the words are on the page once. */}
          <span className="puff-ln puff-ln-2" data-text={LINE_2}>
            <span className="puff-lay puff-art">{LINE_2}</span>
            <span className="puff-bar" aria-hidden="true" />
          </span>
        </span>
      </h1>
      <p className="hero-offer">
        Your first design is <em>free</em> when you sign in.
      </p>
    </>
  );
}
