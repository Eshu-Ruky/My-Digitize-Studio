"use client";
import type opentype from "opentype.js";
import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { BUILTIN_FONTS, fontUrl, puffHeightRangeMm } from "@/lib/fonts";
import { money, quote } from "@/lib/pricing";
import { runTimeSeconds, stitchObject } from "@/lib/studio/engine";
import { buildGeometry, scaleOutline } from "@/lib/studio/geometry";
import { PRESETS } from "@/lib/studio/presets";
import type { RenderObject } from "@/lib/studio/render";
import { loadFontFromUrl } from "@/lib/text-to-path";
import { StudioCanvas } from "./StudioCanvas";
import { StudioControls } from "./StudioControls";
import { StudioReadout, type Telemetry } from "./StudioReadout";
import { useStudio } from "./useStudio";

const subscribeNever = () => () => undefined;

/**
 * The sample studio: pick a sample design, change its stitches, and watch the
 * stitch count, run time and flat price follow. Everything runs in the browser.
 */
export function Studio() {
  const studio = useStudio();
  const { state, preset } = studio;
  const [selected, setSelected] = useState(preset.objects[0].id);
  const [xray, setXray] = useState(false);
  const [font, setFont] = useState<{ id: string; font: opentype.Font } | null>(null);
  const selectedId = preset.objects.some((o) => o.id === selected) ? selected : preset.objects[0].id;

  useEffect(() => {
    const entry = BUILTIN_FONTS.find((f) => f.id === state.fontId);
    if (!entry) return;
    let live = true;
    loadFontFromUrl(fontUrl(entry)).then(
      (loaded) => live && setFont({ id: entry.id, font: loaded }),
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [state.fontId]);

  const activeFont = font && font.id === state.fontId ? font.font : null;
  // Paths need the DOM, so the design is first built after the page mounts.
  const mounted = useSyncExternalStore(subscribeNever, () => true, () => false);

  const geometry = useMemo(
    () => (mounted ? buildGeometry(preset, state.text, activeFont) : null),
    [mounted, preset, state.text, activeFont],
  );

  const design = useMemo(() => {
    if (!geometry) return null;
    const scale = state.widthMm / geometry.bounds.w;
    const b = geometry.bounds;
    const center = { x: b.x + b.w / 2, y: b.y + b.h / 2 };
    const radius = Math.hypot(b.w, b.h) / 2 + 2;
    const objects: RenderObject[] = geometry.objects.map((g) => {
      const settings = state.settings[g.id];
      return {
        settings,
        path: g.path,
        fillRule: g.fillRule,
        stitched: stitchObject(g.path, g.fillRule, scaleOutline(g.outline, scale), settings, scale, center, radius),
      };
    });
    const bounds = { x: b.x * scale, y: b.y * scale, w: b.w * scale, h: b.h * scale };
    const colours = new Set(objects.map((o) => o.settings.thread)).size;
    const foamStops = objects.some((o) => o.settings.stitch === "puff") ? 1 : 0;
    const stitches = objects.reduce((n, o) => n + o.stitched.count, 0);
    const telemetry: Telemetry = {
      stitches,
      widthMm: bounds.w,
      heightMm: bounds.h,
      colours,
      runSeconds: runTimeSeconds(stitches, colours - 1, foamStops),
    };
    return { objects, bounds, scale, telemetry, puff: foamStops > 0 };
  }, [geometry, state.settings, state.widthMm]);

  const price = design ? quote(design.bounds.w, design.bounds.h, design.puff ? "3d_puff" : "standard", false) : null;
  const input = useMemo(
    () => (design ? { objects: design.objects, bounds: design.bounds, scale: design.scale, fabric: state.fabric, xray } : null),
    [design, state.fabric, xray],
  );

  // The engine's own rule: foam needs satin columns 3 to 7 mm wide.
  const textObject = preset.objects.find((o) => o.kind === "text");
  const fontEntry = BUILTIN_FONTS.find((f) => f.id === state.fontId);
  let puffNote: string | null = null;
  if (design && textObject && textObject.kind === "text" && fontEntry && state.settings[textObject.id].stitch === "puff") {
    const capHeight = textObject.capHeightMm * design.scale;
    const [min, max] = puffHeightRangeMm(fontEntry);
    if (!fontEntry.puff_compatible) puffNote = `${fontEntry.family} has strokes too thin for foam. Pick a bold block font for 3D puff.`;
    else if (capHeight < min) puffNote = `At this size the strokes are under 3 mm wide. Foam needs letters at least ${min.toFixed(0)} mm tall in ${fontEntry.family}.`;
    else if (capHeight > max) puffNote = `At this size the strokes are over 7 mm wide. Keep letters under ${max.toFixed(0)} mm tall in ${fontEntry.family} for foam.`;
  }

  const label = design
    ? `${preset.label} sample, ${design.telemetry.stitches.toLocaleString("en-US")} stitches, ${design.bounds.w.toFixed(0)} by ${design.bounds.h.toFixed(0)} millimetres, shown ${xray ? "as a stitch path with underlay" : "as thread on fabric"}`
    : `${preset.label} sample`;

  return (
    <div
      className="grid grid-cols-1 gap-x-[var(--gap-columns)] gap-y-4 lg:grid-cols-12"
      onKeyDown={(e) => {
        if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== "z") return;
        if (e.target instanceof HTMLInputElement && e.target.type === "text") return;
        e.preventDefault();
        if (e.shiftKey) studio.redo();
        else studio.undo();
      }}
    >
      <div className="min-w-0 max-lg:contents lg:col-span-8">
        <div className="flex flex-wrap items-end justify-between gap-3 lg:mb-3">
          <fieldset>
            <legend className="label">Sample design</legend>
            <div className="flex flex-wrap gap-2">
              {PRESETS.map((p) => (
                <button key={p.id} type="button" className="seg" aria-pressed={p.id === preset.id} onClick={() => studio.loadPreset(p.id)}>
                  {p.label}
                </button>
              ))}
            </div>
          </fieldset>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="seg" aria-pressed={xray} onClick={() => setXray((v) => !v)}>X-ray</button>
            <button type="button" className="seg" disabled={!studio.canUndo} onClick={studio.undo}>Undo</button>
            <button type="button" className="seg" disabled={!studio.canRedo} onClick={studio.redo}>Redo</button>
          </div>
        </div>
        <div className="max-lg:sticky max-lg:top-[var(--nav-height)] max-lg:z-[var(--z-raised)]">
          <figure className="m-0" data-slot="studio" data-kind="product">
            <StudioCanvas input={input} label={label} />
          </figure>
          <p className="num flex justify-between bg-ink px-3 py-2 text-sm text-paper lg:hidden" aria-hidden="true">
            <span>{design ? design.telemetry.stitches.toLocaleString("en-US") : 0} stitches</span>
            <span>{price ? money(price.totalCents) : ""}</span>
          </p>
        </div>
        <p className="min-h-[1lh] text-sm text-muted lg:mt-3" role="status">
          {puffNote ?? (xray ? "Indigo lines are underlay and end caps. Dark lines and points are the top stitches." : `${preset.placement}. Move the pointer over the fabric for a closer look.`)}
        </p>
        <div className="lg:mt-4">
          <StudioReadout telemetry={design?.telemetry ?? null} quote={price} />
        </div>
      </div>
      <div className="min-w-0 max-lg:mt-4 lg:col-span-4">
        <StudioControls studio={studio} selectedId={selectedId} onSelect={setSelected} />
      </div>
    </div>
  );
}
