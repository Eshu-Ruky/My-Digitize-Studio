import table from "./generated/pricing.json";
import type { Mode } from "./config";

export const PRICING = table;

/**
 * The testing switch in shared/pricing.json: every design is free for anyone signed in,
 * and the site shows "Free" where a price would be. Turn it off there to charge again.
 */
export const EVERYTHING_FREE = Boolean((table as { everything_free?: boolean }).everything_free);

/** A price as the customer sees it: "Free" while everything is free. */
export function shownPrice(cents: number, currency = table.currency): string {
  return EVERYTHING_FREE ? "Free" : money(cents, currency);
}

export type Quote = {
  tierLabel: string;
  baseCents: number;
  puffCents: number;
  vectorizeCents: number;
  totalCents: number;
};

/** Same rule as api/app/pricing.py: priced by the longest side. */
export function quote(widthMm: number, heightMm: number, mode: Mode, vectorize: boolean): Quote | null {
  const side = Math.max(widthMm, heightMm);
  const tier = table.size_tiers.find((t) => side <= t.max_side_mm + 1e-6);
  if (!tier || !(side > 0)) return null;
  const puffCents = mode === "3d_puff" ? table.puff_surcharge_cents : 0;
  const vectorizeCents = vectorize ? table.vectorize_upgrade_cents : 0;
  return {
    tierLabel: tier.label,
    baseCents: tier.price_cents,
    puffCents,
    vectorizeCents,
    totalCents: tier.price_cents + puffCents + vectorizeCents,
  };
}

export function money(cents: number, currency = table.currency): string {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: currency.toUpperCase() }).format(cents / 100);
}

/** Smallest side we digitize: 0.25 in. The API refuses anything under 6.3 mm. */
export const MIN_SIDE_MM = 6.35;
