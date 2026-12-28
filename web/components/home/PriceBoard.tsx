import { FORMATS, STUDIO_FORMATS } from "@/lib/config";
import { money, PRICING } from "@/lib/pricing";
import { MM_PER_IN } from "@/lib/units";

/* The size chart's drawing space: 620 square, origin at the bottom-left corner of the squares. */
const VB = 620;
const ORIGIN = { x: 20, y: 600 };
const MAX_IN = PRICING.max_side_mm / MM_PER_IN;
const PX_PER_IN = 552 / MAX_IN;
const pct = (v: number) => `${(v / VB) * 100}%`;

const TIERS = PRICING.size_tiers.map((t) => {
  const inches = t.max_side_mm / MM_PER_IN;
  return { ...t, inches, side: inches * PX_PER_IN };
});

/**
 * The price list drawn to scale: three nested squares, one per size, on an inch ruler.
 * Beside it, the two add-ons and what arrives in the zip.
 */
export function PriceBoard() {
  const inchTicks = Array.from({ length: Math.round(MAX_IN) + 1 }, (_, i) => i);
  return (
    <section id="pricing" className="section border-t border-rule">
      <div className="container">
        <div className="grid items-end gap-x-[var(--gap-columns)] gap-y-4 lg:grid-cols-12">
          <h2 className="lg:col-span-7">Priced by size. Nothing else.</h2>
          <p className="lead text-ink-2 lg:col-span-5">Measure the longest side of your design. That is the price, however many stitches or colors it takes.</p>
        </div>

        <div className="mt-12 grid gap-x-[var(--gap-columns)] gap-y-12 lg:grid-cols-12">
          <figure className="m-0 lg:col-span-6">
            <div className="sizes">
              <svg viewBox={`0 0 ${VB} ${VB}`} className="absolute inset-0 h-full w-full" aria-hidden="true">
                {[...TIERS].reverse().map((t, i) => (
                  <rect key={t.id} x={ORIGIN.x} y={ORIGIN.y - t.side} width={t.side} height={t.side} rx="16" className="sizes-square" data-tier={TIERS.length - 1 - i} />
                ))}
                <g stroke="rgba(148,163,184,0.6)" strokeWidth="1.5">
                  {inchTicks.map((i) => (
                    <line key={i} x1={ORIGIN.x + i * PX_PER_IN} x2={ORIGIN.x + i * PX_PER_IN} y1={ORIGIN.y + 4} y2={ORIGIN.y + (i % 4 === 0 ? 16 : 9)} />
                  ))}
                </g>
              </svg>
              {TIERS.map((t) => (
                <p key={t.id} className="sizes-label" style={{ right: pct(VB - ORIGIN.x - t.side), top: pct(ORIGIN.y - t.side) }}>
                  <span className="num sizes-price">{money(t.price_cents)}</span>
                  <span className="sizes-size">Up to {t.inches.toFixed(0)} in</span>
                  <span className="num sizes-mm">{t.max_side_mm.toFixed(0)} mm</span>
                </p>
              ))}
            </div>
            <figcaption className="mt-3 text-sm text-muted">The three sizes drawn to scale, on an inch ruler. A design fits a size when its longest side does.</figcaption>
          </figure>

          <div className="lg:col-span-5 lg:col-start-8">
            <h3>Add only if you need it</h3>
            <dl className="rule-ink mt-4">
              <div className="flex items-baseline justify-between gap-4 border-b border-rule py-4">
                <dt>
                  <span className="font-medium">3D puff</span>
                  <span className="block text-sm text-muted">Raised satin over foam, on top of the size price</span>
                </dt>
                <dd className="num text-xl whitespace-nowrap">+{money(PRICING.puff_surcharge_cents)}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-4 border-b border-rule py-4">
                <dt>
                  <span className="font-medium">Vectorize Artwork Upgrade</span>
                  <span className="block text-sm text-muted">Optional, for a JPG or PNG going into 3D puff</span>
                </dt>
                <dd className="num text-xl whitespace-nowrap">+{money(PRICING.vectorize_upgrade_cents)}</dd>
              </div>
            </dl>

            <h3 id="formats" className="mt-12">In every order</h3>
            <dl className="rule-ink mt-4">
              {FORMATS.map((f) => (
                <div key={f.id} className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-baseline gap-x-4 border-b border-rule py-3">
                  <dt className="num text-lg">{f.label}</dt>
                  <dd className="text-ink-2">{f.note}</dd>
                </div>
              ))}
              <div className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-baseline gap-x-4 border-b border-rule py-3">
                <dt className="text-sm font-medium text-muted">Also</dt>
                <dd className="text-ink-2">A thread list in sewing order, all in one zip, ready straight after you buy</dd>
              </div>
              <div className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-baseline gap-x-4 py-3">
                <dt className="text-sm font-medium text-muted">Studio</dt>
                <dd className="text-ink-2">
                  <span className="num">{STUDIO_FORMATS.join(" ")}</span> too, when you save from the Design Studio
                </dd>
              </div>
            </dl>
          </div>
        </div>
      </div>
    </section>
  );
}
