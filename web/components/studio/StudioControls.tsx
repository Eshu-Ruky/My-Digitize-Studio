"use client";
import { BUILTIN_FONTS } from "@/lib/fonts";
import { FABRICS, MAX_TEXT_LENGTH, STITCH_TYPES, THREADS, WIDTH_RANGE_MM, type FabricId } from "@/lib/studio/presets";
import type { Studio } from "./useStudio";

function Slider({
  id, label, value, unit, min, max, step, disabled, onChange,
}: {
  id: string; label: string; value: number; unit: string; min: number; max: number; step: number; disabled?: boolean; onChange: (v: number) => void;
}) {
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="text-sm font-medium">{label}</label>
        <output htmlFor={id} className={`num text-sm ${disabled ? "text-muted" : ""}`}>{value.toFixed(step < 1 ? (step < 0.1 ? 2 : 1) : 0)}{unit}</output>
      </div>
      <input
        id={id}
        type="range"
        className="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </div>
  );
}

/** Edit controls for the selected object and for the whole design. */
export function StudioControls({ studio, selectedId, onSelect }: { studio: Studio; selectedId: string; onSelect: (id: string) => void }) {
  const { state, preset } = studio;
  const object = preset.objects.find((o) => o.id === selectedId) ?? preset.objects[0];
  const s = state.settings[object.id];
  const isRun = s.stitch === "run";
  const isSatin = s.stitch === "satin" || s.stitch === "puff";
  const hasText = preset.objects.some((o) => o.kind === "text");

  return (
    <div className="space-y-6">
      {preset.objects.length > 1 && (
        <fieldset>
          <legend className="label">Object layers</legend>
          <div className="flex flex-wrap gap-2">
            {preset.objects.map((o) => (
              <button key={o.id} type="button" className="seg" aria-pressed={o.id === object.id} onClick={() => onSelect(o.id)}>
                {o.name}
              </button>
            ))}
          </div>
        </fieldset>
      )}

      {hasText && (
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label htmlFor="studio-text" className="label">Lettering</label>
            <input
              id="studio-text"
              className="field"
              value={state.text}
              maxLength={MAX_TEXT_LENGTH}
              autoComplete="off"
              spellCheck={false}
              onChange={(e) => studio.set("text", e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="studio-font" className="label">Font</label>
            <select id="studio-font" className="field" value={state.fontId ?? ""} onChange={(e) => studio.set("fontId", e.target.value)}>
              {BUILTIN_FONTS.map((f) => (
                <option key={f.id} value={f.id}>{f.family}</option>
              ))}
            </select>
          </div>
        </div>
      )}

      <div>
        <label htmlFor="studio-stitch" className="label">Stitch type</label>
        <select
          id="studio-stitch"
          className="field"
          value={s.stitch}
          onChange={(e) => studio.setStitch(object.id, e.target.value as typeof s.stitch)}
        >
          {STITCH_TYPES.map((t) => (
            <option key={t.id} value={t.id}>{t.label}</option>
          ))}
        </select>
      </div>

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
              aria-pressed={s.thread === t.id}
              onClick={() => studio.setObject(object.id, { thread: t.id })}
            />
          ))}
        </div>
      </fieldset>

      <div className="grid gap-x-4 gap-y-2 sm:max-lg:grid-cols-2">
        <Slider
          id="studio-density"
          label={isRun ? "Stitch length" : "Density"}
          unit=" mm"
          value={s.densityMm}
          min={isRun ? 1.5 : s.stitch === "puff" ? 0.16 : 0.3}
          max={isRun ? 4 : s.stitch === "puff" ? 0.3 : 0.8}
          step={isRun ? 0.1 : 0.02}
          onChange={(v) => studio.setObject(object.id, { densityMm: v })}
        />
        <Slider id="studio-angle" label="Stitch angle" unit="°" value={s.angleDeg} min={0} max={175} step={5} disabled={isRun} onChange={(v) => studio.setObject(object.id, { angleDeg: v })} />
        <Slider id="studio-pull" label="Pull compensation" unit=" mm" value={s.pullCompMm} min={0} max={0.8} step={0.1} disabled={isRun} onChange={(v) => studio.setObject(object.id, { pullCompMm: v })} />
        <Slider id="studio-width" label="Design width" unit=" mm" value={state.widthMm} min={WIDTH_RANGE_MM.min} max={WIDTH_RANGE_MM.max} step={WIDTH_RANGE_MM.step} onChange={(v) => studio.set("widthMm", v)} />
      </div>

      <div className="flex flex-wrap gap-x-6 gap-y-2">
        <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm font-medium">
          <input type="checkbox" className="size-5 accent-accent" checked={s.underlay} disabled={isRun} onChange={(e) => studio.setObject(object.id, { underlay: e.target.checked })} />
          Underlay
        </label>
        <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm font-medium">
          <input type="checkbox" className="size-5 accent-accent" checked={s.endCaps} disabled={s.stitch !== "puff"} onChange={(e) => studio.setObject(object.id, { endCaps: e.target.checked })} />
          End-cap sealing
        </label>
      </div>
      {isSatin || !isRun ? null : <p className="text-sm text-muted">A running stitch follows the outline, so angle, pull compensation and underlay do not apply.</p>}

      <div>
        <label htmlFor="studio-fabric" className="label">Fabric</label>
        <select id="studio-fabric" className="field" value={state.fabric} onChange={(e) => studio.set("fabric", e.target.value as FabricId)}>
          {FABRICS.map((f) => (
            <option key={f.id} value={f.id}>{f.label}</option>
          ))}
        </select>
      </div>
    </div>
  );
}
