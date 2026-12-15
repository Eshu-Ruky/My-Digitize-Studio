import { money, PRICING } from "@/lib/pricing";

/** The whole price list as one table, figures in tabular mono. */
export function PricingSection() {
  const rows: [string, string][] = [
    ...PRICING.size_tiers.map((t): [string, string] => [t.label, money(t.price_cents)]),
    ["3D puff (added to the size price)", `+${money(PRICING.puff_surcharge_cents)}`],
    ["Vectorize Artwork Upgrade (optional, for JPG/PNG in 3D puff)", `+${money(PRICING.vectorize_upgrade_cents)}`],
  ];
  return (
    <section id="pricing" className="section--wide">
      <div className="container">
        <div className="mb-12 grid items-end gap-x-[var(--gap-columns)] gap-y-4 lg:grid-cols-12">
          <h2 className="lg:col-span-7">One price per design</h2>
          <p className="lead text-ink-2 lg:col-span-5">Priced by the longest side, and shown before you pay.</p>
        </div>
        <div>
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b-2 border-rule-ink">
                <th scope="col" className="py-3 pr-4 text-sm font-medium text-muted">Design size</th>
                <th scope="col" className="py-3 text-right text-sm font-medium text-muted">Price</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([label, price]) => (
                <tr key={label} className="border-b border-rule">
                  <th scope="row" className="py-5 pr-4 font-medium">{label}</th>
                  <td className="num py-5 text-right text-xl">{price}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-5 text-ink-2">Every purchase includes all four file formats.</p>
        </div>
      </div>
    </section>
  );
}
