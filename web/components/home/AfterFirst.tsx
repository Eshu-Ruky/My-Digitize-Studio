import Link from "next/link";
import { FORMATS } from "@/lib/config";

/**
 * Where the price list used to stand. The first design is free, so the home page
 * says what arrives with it.
 */
export function AfterFirst() {
  return (
    <section id="included" className="section border-t border-rule">
      <div className="container grid gap-x-[var(--gap-columns)] gap-y-10 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <h2>What your free design includes.</h2>
          <p className="lead mt-4 text-ink-2">One design for each customer, at any size up to 12 inches, flat or 3D puff.</p>
          <p className="mt-8">
            <Link href="/#upload" className="btn-primary min-h-13">Start your free design</Link>
          </p>
        </div>
        <dl className="rule-ink lg:col-span-6 lg:col-start-7">
          {FORMATS.map((f) => (
            <div key={f.id} className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-baseline gap-x-4 border-b border-rule py-3">
              <dt className="num text-lg">{f.label}</dt>
              <dd className="text-ink-2">{f.note}</dd>
            </div>
          ))}
          <div className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-baseline gap-x-4 py-3">
            <dt className="text-sm font-medium text-muted">Also</dt>
            <dd className="text-ink-2">A thread list in sewing order, all in one zip, ready as soon as you sign in</dd>
          </div>
        </dl>
      </div>
    </section>
  );
}
