"use client";

type Props = {
  colorMap: Record<string, string>; // original -> chosen, every colour in the file
  onChange: (map: Record<string, string>) => void;
};

/** One swatch per colour found in the SVG; changes show in the preview straight away. */
export function ColorCustomizer({ colorMap, onChange }: Props) {
  const entries = Object.entries(colorMap);
  if (!entries.length) return null;
  const changed = entries.some(([a, b]) => a !== b);

  return (
    <fieldset className="card p-4">
      <legend className="px-1 text-base font-bold">Customize Colors</legend>
      <p className="mb-3 text-sm text-muted">
        We found {entries.length} {entries.length === 1 ? "color" : "colors"} in your artwork. Click a color to change it.
        Each color is sewn as one thread.
      </p>
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {entries.map(([from, to], i) => (
          <li key={from} className="flex items-center gap-2">
            <span aria-hidden className="h-6 w-6 shrink-0 rounded border border-line" style={{ background: from }} title={`Original ${from}`} />
            <span aria-hidden className="text-muted">→</span>
            <input
              type="color"
              value={to}
              aria-label={`Thread color ${i + 1}, originally ${from}`}
              onChange={(e) => onChange({ ...colorMap, [from]: e.target.value })}
              className="h-9 w-12 cursor-pointer rounded border border-line bg-white p-0.5"
            />
            <code className="text-sm">{to}</code>
          </li>
        ))}
      </ul>
      {changed && (
        <button
          type="button"
          className="mt-3 text-sm font-semibold text-navy underline"
          onClick={() => onChange(Object.fromEntries(entries.map(([a]) => [a, a])))}
        >
          Reset to original colors
        </button>
      )}
    </fieldset>
  );
}
