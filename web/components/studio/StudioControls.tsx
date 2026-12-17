"use client";
import { FABRICS, STITCH_TYPES, type FabricId } from "@/lib/studio/presets";
import type { Studio } from "./useStudio";

export function Slider({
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

/**
 * The finer stitch settings for the selected object: stitch type, density, angle, pull
 * compensation, underlay and fabric. Lettering, font, thread and width sit beside the canvas.
 */
export function StudioControls({ studio, selectedId }: { studio: Studio; selectedId: string }) {
  const { state, preset } = studio;
  const object = preset.objects.find((o) => o.id === selectedId) ?? preset.objects[0];
  const s = state.settings[object.id];
  const isRun = s.stitch === "run";
  const isSatin = s.stitch === "satin" || s.stitch === "puff";

  return (
    <div className="grid gap-x-8 gap-y-6 md:grid-cols-2">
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

      <div className="grid gap-x-4 gap-y-2 md:row-span-3">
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
