"use client";
import type opentype from "opentype.js";
import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { LETTERING_HANDOFF_EVENT, type LetteringHandoff } from "@/hooks/useUploadProcessor";
import { BUILTIN_FONTS, fontUrl, puffHeightRangeMm } from "@/lib/fonts";
import { quote, shownPrice } from "@/lib/pricing";
import { runTimeSeconds, stitchObject } from "@/lib/studio/engine";
import { buildGeometry, scaleOutline } from "@/lib/studio/geometry";
import { MAX_TEXT_LENGTH, PRESETS, THREADS, WIDTH_RANGE_MM } from "@/lib/studio/presets";
import type { RenderObject } from "@/lib/studio/render";
import { loadFontFromUrl } from "@/lib/text-to-path";
import { StudioCanvas } from "./StudioCanvas";
import { Slider, StudioControls } from "./StudioControls";
import { StudioReadout, type Telemetry } from "./StudioReadout";
import { useStudio } from "./useStudio";

const subscribeNever = () => () => undefined;

/**
 * The sample studio: type a name (or pick a sample), and it is stitched across a band of
 * fabric as wide as the page. The stitch count, run time and flat price follow every change.
 * Everything runs in the browser; the lettering can be sent on to the order form.
 */
export function Studio() {
  const studio = useStudio();
  const { state, preset } = studio;
  const [selected, setSelected] = useState(preset.objects[0].id);
  const [xray, setXray] = useState(false);
  const [font, setFont] = useState<{ id: string; font: opentype.Font } | null>(null);
  const object = preset.objects.find((o) => o.id === selected) ?? preset.objects[0];
  const settings = state.settings[object.id];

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
      const s = state.settings[g.id];
      return {
        settings: s,
        path: g.path,
        fillRule: g.fillRule,
        stitched: stitchObject(g.path, g.fillRule, scaleOutline(g.outline, scale), s, scale, center, radius),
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
  const lettering = textObject && textObject.kind === "text" ? textObject : null;
  const letteringPuff = lettering ? state.settings[lettering.id].stitch === "puff" : false;
  const capHeightMm = design && lettering ? lettering.capHeightMm * design.scale : 0;
  let puffNote: string | null = null;
  if (design && lettering && fontEntry && letteringPuff) {
    const [min, max] = puffHeightRangeMm(fontEntry);
    if (!fontEntry.puff_compatible) puffNote = `${fontEntry.family} has strokes too thin for foam. Pick a bold block font for 3D puff.`;
    else if (capHeightMm < min) puffNote = `At this size the strokes are under 3 mm wide. Foam needs letters at least ${min.toFixed(0)} mm tall in ${fontEntry.family}.`;
    else if (capHeightMm > max) puffNote = `At this size the strokes are over 7 mm wide. Keep letters under ${max.toFixed(0)} mm tall in ${fontEntry.family} for foam.`;
  }

  const label = design
    ? `${preset.label} sample, ${design.telemetry.stitches.toLocaleString("en-US")} stitches, ${design.bounds.w.toFixed(0)} by ${design.bounds.h.toFixed(0)} millimetres, shown ${xray ? "as a stitch path with underlay" : "as thread on fabric"}`
    : `${preset.label} sample`;

  const canOrder = Boolean(lettering && state.fontId && state.text.trim());
  const order = () => {
    if (!lettering || !state.fontId) return;
    // Foam only takes letters whose strokes are 3 to 7 mm wide, so a puff order starts inside that range.
    const puff = letteringPuff && Boolean(fontEntry?.puff_compatible);
    const [min, max] = puff && fontEntry ? puffHeightRangeMm(fontEntry) : [0, Infinity];
    const heightMm = Math.min(Math.floor(max * 10) / 10, Math.max(Math.ceil(min * 10) / 10, capHeightMm));
    const detail: LetteringHandoff = { text: state.text.trim(), fontId: state.fontId, heightMm, puff };
    window.dispatchEvent(new CustomEvent<LetteringHandoff>(LETTERING_HANDOFF_EVENT, { detail }));
    document.getElementById("upload")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div
      onKeyDown={(e) => {
        if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== "z") return;
        if (e.target instanceof HTMLInputElement && e.target.type === "text") return;
        e.preventDefault();
        if (e.shiftKey) studio.redo();
        else studio.undo();
      }}
    >
      <div className="container flex flex-wrap items-end justify-between gap-3">
        <fieldset>
          <legend className="label">Sample</legend>
          <div className="flex flex-wrap gap-2">
            {PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                className="seg"
                aria-pressed={p.id === preset.id}
                onClick={() => {
                  studio.loadPreset(p.id);
                  setSelected(p.objects[0].id);
                }}
              >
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

      {/* The band of fabric: edge to edge, stays in view on a phone while the settings scroll. */}
      <div className="studio-band mt-4 max-lg:sticky max-lg:top-[var(--nav-height)] max-lg:z-[var(--z-raised)]">
        <figure className="m-0">
          <StudioCanvas input={input} label={label} className="h-[clamp(13rem,36vw,29rem)]" />
        </figure>
        <p className="num flex justify-between bg-ink px-4 py-2 text-sm text-paper lg:hidden" aria-hidden="true">
          <span>{design ? design.telemetry.stitches.toLocaleString("en-US") : 0} stitches</span>
          <span>{price ? shownPrice(price.totalCents) : ""}</span>
        </p>
      </div>

      <div className="container">
        <p className="mt-3 min-h-[1lh] text-sm text-muted" role="status">
          {puffNote ?? (xray ? "Indigo lines are underlay and end caps. Dark lines and points are the top stitches." : `${preset.placement}. Move the pointer over the fabric for a closer look.`)}
        </p>

        <div className="mt-6 grid gap-x-[var(--gap-columns)] gap-y-8 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-6">
            {preset.objects.length > 1 && (
              <fieldset>
                <legend className="label">Part of the design</legend>
                <div className="flex flex-wrap gap-2">
                  {preset.objects.map((o) => (
                    <button key={o.id} type="button" className="seg" aria-pressed={o.id === object.id} onClick={() => setSelected(o.id)}>
                      {o.name}
                    </button>
                  ))}
                </div>
              </fieldset>
            )}

            {lettering && (
              <div className="grid gap-4 sm:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
                <div>
                  <label htmlFor="studio-text" className="label">Your lettering <span className="font-normal text-muted">(up to {MAX_TEXT_LENGTH} letters)</span></label>
                  <input
                    id="studio-text"
                    className="field studio-text"
                    value={state.text}
                    maxLength={MAX_TEXT_LENGTH}
                    autoComplete="off"
                    spellCheck={false}
                    onChange={(e) => studio.set("text", e.target.value)}
                  />
                </div>
                <div>
                  <label htmlFor="studio-font" className="label">Font</label>
                  <select id="studio-font" className="field min-h-14" value={state.fontId ?? ""} onChange={(e) => studio.set("fontId", e.target.value)}>
                    {BUILTIN_FONTS.map((f) => (
                      <option key={f.id} value={f.id}>{f.family}</option>
                    ))}
                  </select>
                </div>
              </div>
            )}

            <div className="flex flex-wrap gap-x-8 gap-y-6">
              {lettering && object.id === lettering.id && (
                <fieldset>
                  <legend className="label">Style</legend>
                  <div className="flex gap-2">
                    <button type="button" className="seg" aria-pressed={settings.stitch === "satin"} onClick={() => studio.setStitch(object.id, "satin")}>Flat</button>
                    <button type="button" className="seg" aria-pressed={settings.stitch === "puff"} onClick={() => studio.setStitch(object.id, "puff")}>3D puff</button>
                  </div>
                </fieldset>
              )}
              <fieldset>
                <legend className="label">Thread color</legend>
                <div className="flex flex-wrap gap-2">
                  {THREADS.map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      className={`swatch ${t.swatch}`}
                      aria-label={t.label}
                      title={t.label}
                      aria-pressed={settings.thread === t.id}
                      onClick={() => studio.setObject(object.id, { thread: t.id })}
                    />
                  ))}
                </div>
              </fieldset>
            </div>

            <Slider id="studio-width" label="Design width" unit=" mm" value={state.widthMm} min={WIDTH_RANGE_MM.min} max={WIDTH_RANGE_MM.max} step={WIDTH_RANGE_MM.step} onChange={(v) => studio.set("widthMm", v)} />
          </div>

          <div className="lg:col-span-5 lg:col-start-8">
            <StudioReadout telemetry={design?.telemetry ?? null} quote={price} />
            <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-3">
              {lettering ? (
                <button type="button" className="btn-primary min-h-13" disabled={!canOrder} onClick={order}>Order this lettering</button>
              ) : (
                <a href="#upload" className="btn-primary min-h-13">Order your own design</a>
              )}
              <p className="max-w-[26ch] text-sm text-muted">Samples sew in your browser. Your order runs through the stitch engine, and you see that preview before you pay.</p>
            </div>
          </div>
        </div>

        <details className="studio-more mt-8">
          <summary>Stitch type, density, angle, underlay and fabric</summary>
          <div className="pt-6 pb-2">
            <StudioControls studio={studio} selectedId={object.id} />
          </div>
        </details>
      </div>
    </div>
  );
}
