"use client";
import { FORMATS, type FormatId } from "@/lib/config";

export function FormatSelect({ value, onChange }: { value: FormatId; onChange: (f: FormatId) => void }) {
  return (
    <div>
      <label htmlFor="format" className="label">Machine file format</label>
      <select id="format" className="field" value={value} onChange={(e) => onChange(e.target.value as FormatId)}>
        {FORMATS.map((f) => (
          <option key={f.id} value={f.id}>
            {f.label}: {f.note}
          </option>
        ))}
      </select>
      <p className="mt-1 text-sm text-muted">After you buy, you can also download all four formats in one zip with a thread list.</p>
    </div>
  );
}
