"use client";
import { useState } from "react";
import { PRICING } from "@/lib/pricing";
import { fromMm, round, toMm, type Unit } from "@/lib/units";

type Props = {
  widthMm: number;
  heightMm: number;
  aspect: number | null; // width / height of the artwork, when known
  onChange: (widthMm: number, heightMm: number) => void;
};

/** Width and height in inches or millimetres, with the other unit shown underneath. */
export function SizeInputs({ widthMm, heightMm, aspect, onChange }: Props) {
  const [unit, setUnit] = useState<Unit>("in");
  const [lock, setLock] = useState(true);
  // What the customer is typing in one field; other fields show the stored size.
  const [editing, setEditing] = useState<{ k: "w" | "h"; raw: string } | null>(null);
  const shown = (k: "w" | "h") =>
    editing?.k === k ? editing.raw : String(round(fromMm(k === "w" ? widthMm : heightMm, unit), unit));

  function update(which: "w" | "h", raw: string) {
    setEditing({ k: which, raw });
    const v = Number(raw);
    if (!(v > 0)) return;
    const mm = toMm(v, unit);
    if (which === "w") onChange(mm, lock && aspect ? mm / aspect : heightMm);
    else onChange(lock && aspect ? mm * aspect : widthMm, mm);
  }

  const max = PRICING.max_side_mm;
  const tooBig = Math.max(widthMm, heightMm) > max + 1e-6;
  const other: Unit = unit === "in" ? "mm" : "in";

  return (
    <fieldset>
      <legend className="label">Finished size</legend>
      <div className="mb-2 inline-flex rounded-md border-2 border-line bg-white p-0.5" role="group" aria-label="Units">
        {(["in", "mm"] as Unit[]).map((u) => (
          <button
            key={u}
            type="button"
            aria-pressed={unit === u}
            onClick={() => setUnit(u)}
            className={`rounded px-3 py-1 text-sm font-semibold ${unit === u ? "bg-navy text-white" : "text-ink"}`}
          >
            {u === "in" ? "Inches" : "Millimetres"}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-3">
        {(["w", "h"] as const).map((k) => (
          <div key={k}>
            <label htmlFor={`size-${k}`} className="label">{k === "w" ? "Width" : "Height"} ({unit})</label>
            <input
              id={`size-${k}`}
              type="number"
              inputMode="decimal"
              min={unit === "in" ? 0.25 : 5}
              step={unit === "in" ? 0.05 : 1}
              className="field"
              value={shown(k)}
              onChange={(e) => update(k, e.target.value)}
              onBlur={() => setEditing(null)}
            />
            <p className="mt-1 text-sm text-muted">
              = {round(fromMm(k === "w" ? widthMm : heightMm, other), other)} {other}
            </p>
          </div>
        ))}
      </div>
      {aspect && (
        <label className="mt-2 flex items-center gap-2 text-sm">
          <input type="checkbox" checked={lock} onChange={(e) => setLock(e.target.checked)} className="h-4 w-4" />
          Keep my artwork&apos;s proportions
        </label>
      )}
      {tooBig && (
        <p role="alert" className="mt-2 text-sm font-semibold text-thread">
          The largest size we digitize is {round(fromMm(max, "in"), "in")} in ({Math.round(max)} mm) on the longest side.
        </p>
      )}
    </fieldset>
  );
}
