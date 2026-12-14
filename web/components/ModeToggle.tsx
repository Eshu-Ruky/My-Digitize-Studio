"use client";
import type { Mode } from "@/lib/config";

const OPTIONS: { id: Mode; title: string; body: string }[] = [
  { id: "standard", title: "Standard Flat", body: "Regular flat embroidery. Logos, names and badges on shirts, bags and towels." },
  { id: "3d_puff", title: "3D Puff", body: "Raised lettering and shapes sewn over foam. Best for caps and bold designs." },
];

export function ModeToggle({ value, onChange }: { value: Mode; onChange: (m: Mode) => void }) {
  return (
    <fieldset>
      <legend className="label">Embroidery style</legend>
      <div className="grid gap-3 sm:grid-cols-2" role="radiogroup">
        {OPTIONS.map((o) => {
          const checked = value === o.id;
          return (
            <label
              key={o.id}
              className={`cursor-pointer rounded-md border-2 p-3 ${checked ? "border-navy bg-navy/5" : "border-line bg-white hover:border-muted"}`}
            >
              <input type="radio" name="mode" value={o.id} checked={checked} onChange={() => onChange(o.id)} className="sr-only" />
              <span className="flex items-center gap-2 font-bold">
                <span aria-hidden className={`inline-block h-4 w-4 rounded-full border-2 ${checked ? "border-navy bg-navy" : "border-muted"}`} />
                {o.title}
              </span>
              <span className="mt-1 block text-sm text-muted">{o.body}</span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
