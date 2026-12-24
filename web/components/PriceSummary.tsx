import { EVERYTHING_FREE, money, type Quote } from "@/lib/pricing";

export function PriceSummary({ quote, title = "Your price", free = false }: { quote: Quote | null; title?: string; free?: boolean }) {
  if (!quote) return null;
  if (free) {
    return (
      <div className="card p-4" aria-live="polite">
        <h3 className="mb-2 text-lg font-bold">{EVERYTHING_FREE ? "Free while we test" : "Your first design"}</h3>
        <p className="num text-3xl font-bold text-accent">Free</p>
        <p className="mt-2 text-base">{quote.tierLabel}{quote.puffCents > 0 ? ", 3D puff" : ", flat"}, all four machine files.</p>
        <p className="mt-2 text-sm text-muted">See the stitch preview first. Then sign in with Google or your email to download. No card needed.</p>
      </div>
    );
  }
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
