import { money, type Quote } from "@/lib/pricing";
import { fromMm } from "@/lib/units";

export type Telemetry = {
  stitches: number;
  widthMm: number;
  heightMm: number;
  colours: number;
  runSeconds: number;
};

function clock(seconds: number): string {
  const m = Math.floor(seconds / 60);
  return `${m}:${String(seconds % 60).padStart(2, "0")}`;
}

/** The live figures under the canvas: stitch count, size, run time and the flat price. */
export function StudioReadout({ telemetry, quote }: { telemetry: Telemetry | null; quote: Quote | null }) {
  const t = telemetry;
  const cells: { label: string; value: string; note: string }[] = [
    { label: "Stitches", value: t ? t.stitches.toLocaleString("en-US") : "0", note: t ? `${t.colours} thread ${t.colours === 1 ? "color" : "colors"}` : "" },
    {
      label: "Size",
      value: t ? `${t.widthMm.toFixed(0)} × ${t.heightMm.toFixed(0)} mm` : "",
      note: t ? `${fromMm(t.widthMm, "in").toFixed(2)} × ${fromMm(t.heightMm, "in").toFixed(2)} in` : "",
    },
    { label: "Run time", value: t ? clock(t.runSeconds) : "0:00", note: "at 750 stitches a minute" },
    {
      label: "Flat price",
      value: quote ? money(quote.totalCents) : "",
      note: quote ? (quote.puffCents > 0 ? `${money(quote.baseCents)} plus ${money(quote.puffCents)} for puff` : quote.tierLabel) : "Over the largest size we sell",
    },
  ];
  return (
    <dl className="rule-ink grid grid-cols-2">
      {cells.map((c) => (
        <div key={c.label} className="border-b border-rule py-4 pr-4">
          <dt className="text-sm font-medium text-muted">{c.label}</dt>
          <dd className={`num mt-1 text-xl font-medium whitespace-nowrap sm:text-2xl ${c.label === "Flat price" ? "text-accent" : ""}`}>{c.value}</dd>
          <dd className="text-sm text-muted tabular-nums">{c.note}</dd>
        </div>
      ))}
    </dl>
  );
}
