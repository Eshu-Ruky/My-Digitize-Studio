import { money, type Quote } from "@/lib/pricing";

export function PriceSummary({ quote, title = "Your price" }: { quote: Quote | null; title?: string }) {
  if (!quote) return null;
  return (
    <div className="card p-4" aria-live="polite">
      <h3 className="mb-2 text-lg font-bold">{title}</h3>
      <dl className="space-y-1 text-base">
        <div className="flex justify-between gap-4">
          <dt>Digitizing, {quote.tierLabel.toLowerCase()}</dt>
          <dd>{money(quote.baseCents)}</dd>
        </div>
        {quote.puffCents > 0 && (
          <div className="flex justify-between gap-4">
            <dt>3D puff</dt>
            <dd>{money(quote.puffCents)}</dd>
          </div>
        )}
        {quote.vectorizeCents > 0 && (
          <div className="flex justify-between gap-4">
            <dt>Vectorize Artwork Upgrade</dt>
            <dd>{money(quote.vectorizeCents)}</dd>
          </div>
        )}
        <div className="flex justify-between gap-4 border-t border-line pt-2 text-lg font-bold">
          <dt>Total</dt>
          <dd>{money(quote.totalCents)}</dd>
        </div>
      </dl>
      <p className="mt-2 text-sm text-muted">You only pay after you&apos;ve seen the stitch preview. No account needed.</p>
    </div>
  );
}
