"use client";
import { createContext, useContext } from "react";
import { Slider } from "@/components/studio/StudioControls";
import { TipCard } from "@/components/TipCard";
import type { Tip } from "@/lib/tips";
import { BUILTIN_FONTS } from "@/lib/fonts";
import type { StitchedObject } from "@/lib/studio/engine";
import {
  BORDER_WIDTH_RANGE, colorName, DENSITY_RANGE, FABRIC_COLORS, MAX_TEXT_LENGTH, STITCH_LABEL, stitchChoices, THREAD_COLORS,
  type Design, type EdObject, type Geometry, type Stitch,
} from "@/lib/editor/model";
import { StitchPicture, ToolIcon } from "./icons";

/** The control the lesson is asking for right now; it gets a gold ring. */
export const LessonTarget = createContext<string | null>(null);
export const usePulse = (id: string) => (useContext(LessonTarget) === id ? " lesson-pulse" : "");

function Swatches({ value, onPick, colors, prefix }: { value: string | null; onPick: (hex: string) => void; colors: readonly { name: string; hex: string }[]; prefix: string }) {
  const target = useContext(LessonTarget);
  return (
    <div className="flex flex-wrap gap-2">
      {colors.map((c) => (
        <button
          key={c.hex}
          type="button"
          className={`swatch studio-swatch${target === `${prefix}-${c.hex}` ? " lesson-pulse" : ""}`}
          style={{ backgroundColor: c.hex }}
          aria-label={c.name}
          title={c.name}
          aria-pressed={value?.toLowerCase() === c.hex.toLowerCase()}
          onClick={() => onPick(c.hex)}
        />
      ))}
    </div>
  );
}

/** Settings for the selected object, or for the hoop when nothing is selected. */
export function Inspector({
  design, object, geom, tips, color, onChange, onStitch, onColor, onFabric, onAddBorder, onDuplicate, onDelete,
}: {
  design: Design;
  object: EdObject | null;
  geom: Geometry | undefined;
  tips: Tip[];
  color: string;
  onChange: (patch: Partial<EdObject>, key: string) => void;
  onStitch: (s: Stitch) => void;
  onColor: (hex: string) => void;
  onFabric: (hex: string) => void;
  onAddBorder: () => void;
  onDuplicate: () => void;
  onDelete: () => void;
}) {
  const pulseBorder = usePulse("add-border");
  const pulseText = usePulse("text-input");

  if (!object) {
    return (
      <section aria-labelledby="insp-title" className="studio-panel">
        <h2 id="insp-title" className="studio-h">Nothing selected</h2>
        <p className="mt-1 text-sm text-muted">Pick a tool on the left and draw on the hoop, or click a shape to change it.</p>
        <TipCard tips={tips} max={1} className="mt-3" />
        <fieldset className="mt-5">
          <legend className="label">Thread colour for the next shape: <span className="font-normal text-ink-2">{colorName(color)}</span></legend>
          <Swatches value={color} onPick={onColor} colors={THREAD_COLORS} prefix="color" />
        </fieldset>
        <fieldset className="mt-5">
          <legend className="label">Fabric colour <span className="font-normal text-muted">(shown only, never sewn)</span></legend>
          <Swatches value={design.fabric} onPick={onFabric} colors={FABRIC_COLORS} prefix="fabric" />
        </fieldset>
      </section>
    );
  }

  const choices = stitchChoices(object.kind);
  const range = DENSITY_RANGE[object.stitch];
  const closed = object.kind !== "line" && object.kind !== "text";
  const size = geom ? `${geom.box.w.toFixed(1)} × ${geom.box.h.toFixed(1)} mm` : "";

  return (
    <section aria-labelledby="insp-title" className="studio-panel">
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="insp-title" className="studio-h truncate">{object.name}</h2>
        <span className="num shrink-0 text-sm text-muted">{size}</span>
      </div>
      <TipCard tips={tips} max={1} className="mt-3" />

      {object.kind === "text" && (
        <div className="mt-4 grid gap-4">
          <div>
            <label htmlFor="ed-text" className="label">Lettering</label>
            <input
              id="ed-text"
              className={`field${pulseText}`}
              value={object.text ?? ""}
              maxLength={MAX_TEXT_LENGTH}
              autoComplete="off"
              spellCheck={false}
              onChange={(e) => onChange({ text: e.target.value }, "text")}
            />
          </div>
          <div>
            <label htmlFor="ed-font" className="label">Font</label>
            <select id="ed-font" className="field" value={object.fontId} onChange={(e) => onChange({ fontId: e.target.value }, "font")}>
              {BUILTIN_FONTS.map((f) => (
                <option key={f.id} value={f.id}>{f.family}</option>
              ))}
            </select>
          </div>
          <Slider id="ed-height" label="Letter height" unit=" mm" value={object.h} min={4} max={40} step={0.5} onChange={(v) => onChange({ h: v }, "height")} />
        </div>
      )}

      <fieldset className="mt-5">
        <legend className="label">Stitch type</legend>
        <div className="grid grid-cols-2 gap-2">
          {choices.map((s) => (
            <button key={s} type="button" className="studio-tile" aria-pressed={object.stitch === s} onClick={() => onStitch(s)}>
              <StitchPicture stitch={s} />
              <span>{object.kind === "line" && s === "border" ? "Satin line" : STITCH_LABEL[s]}</span>
            </button>
          ))}
        </div>
      </fieldset>

      <fieldset className="mt-5">
        <legend className="label">Thread colour: <span className="font-normal text-ink-2">{colorName(object.color)}</span></legend>
        <Swatches value={object.color} onPick={onColor} colors={THREAD_COLORS} prefix="color" />
      </fieldset>

      <div className="mt-5 grid gap-2">
        {object.stitch === "border" && (
          <Slider id="ed-width" label={object.kind === "line" ? "Line width" : "Border width"} unit=" mm" value={object.widthMm} {...BORDER_WIDTH_RANGE} onChange={(v) => onChange({ widthMm: v }, "width")} />
        )}
        {object.stitch === "fill" && (
          <Slider id="ed-angle" label="Stitch angle" unit="°" value={object.angleDeg} min={0} max={175} step={5} onChange={(v) => onChange({ angleDeg: v }, "angle")} />
        )}
        <Slider
          id="ed-density"
          label={object.stitch === "run" ? "Stitch length" : "Row spacing"}
          unit=" mm"
          value={object.densityMm}
          {...range}
          onChange={(v) => onChange({ densityMm: v }, "density")}
        />
        {object.stitch !== "run" && (
          <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm font-medium">
            <input type="checkbox" className="size-5 accent-accent" checked={object.underlay} onChange={(e) => onChange({ underlay: e.target.checked }, "underlay")} />
            Underlay <span className="font-normal text-muted">(support stitches sewn first)</span>
          </label>
        )}
      </div>

      <div className="mt-5 flex flex-wrap gap-2">
        {closed && object.stitch !== "border" && (
          <button type="button" className={`btn-secondary min-h-11 px-4 text-sm${pulseBorder}`} onClick={onAddBorder}>Add a border</button>
        )}
        <button type="button" className="btn-secondary min-h-11 px-4 text-sm" onClick={onDuplicate}>Duplicate</button>
        <button type="button" className="btn-secondary min-h-11 px-4 text-sm" onClick={onDelete}>Delete</button>
      </div>
    </section>
  );
}

/** The sewing order: the top row sews first and ends up underneath. */
export function OrderList({
  design, stitched, selectedId, onSelect, onMove,
}: {
  design: Design;
  stitched: Map<string, StitchedObject>;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onMove: (id: string, by: -1 | 1) => void;
}) {
  const target = useContext(LessonTarget);
  return (
    <section aria-labelledby="order-title" className="studio-panel">
      <h2 id="order-title" className="studio-h">Sewing order</h2>
      {design.objects.length === 0 ? (
        <p className="mt-1 text-sm text-muted">Shapes appear here as you draw them. The top row sews first.</p>
      ) : (
        <>
          <p className="mt-1 text-sm text-muted">The top row sews first and ends up underneath.</p>
          <ol className="m-0 mt-3 grid list-none gap-2 p-0">
            {design.objects.map((o, i) => (
              <li key={o.id} className="studio-row" data-selected={o.id === selectedId}>
                <button type="button" className="flex min-h-12 min-w-0 flex-1 cursor-pointer items-center gap-3 px-3 text-left" aria-pressed={o.id === selectedId} onClick={() => onSelect(o.id)}>
                  <span className="num w-5 shrink-0 text-sm text-muted">{i + 1}</span>
                  <span className="size-5 shrink-0 rounded-full border border-white/25" style={{ backgroundColor: o.color }} />
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium">{o.kind === "text" && o.text?.trim() ? `“${o.text.trim()}”` : o.name}</span>
                    <span className="num block text-xs text-muted">
                      {STITCH_LABEL[o.stitch]} · {(stitched.get(o.id)?.count ?? 0).toLocaleString("en-US")} st
                    </span>
                  </span>
                </button>
                <button type="button" className="studio-icon-btn" aria-label={`Sew ${o.name} earlier`} title="Sew earlier" disabled={i === 0} onClick={() => onMove(o.id, -1)}>
                  <ToolIcon name="up" />
                </button>
                <button
                  type="button"
                  className={`studio-icon-btn${target === `down-${o.id}` ? " lesson-pulse" : ""}`}
                  aria-label={`Sew ${o.name} later`}
                  title="Sew later"
                  disabled={i === design.objects.length - 1}
                  onClick={() => onMove(o.id, 1)}
                >
                  <ToolIcon name="down" />
                </button>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}
