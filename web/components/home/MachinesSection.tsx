import { FORMATS, PLANNED_FORMATS } from "@/lib/config";

const DELIVERABLES = [
  ["Machine files", "DST, PES, EXP and JEF, each sized for your design"],
  ["Thread list", "Every thread color in sewing order"],
  ["One download", "A single zip, ready straight after you buy"],
];

/** Which machines read which file, and what arrives in the zip. */
export function MachinesSection() {
  return (
    <section id="formats" className="section border-t border-rule">
      <div className="container">
        <h2>Files your machine reads</h2>
        <ul className="rule-ink m-0 mt-14 grid list-none p-0 sm:grid-cols-2 lg:grid-cols-4">
          {FORMATS.map((f) => (
            <li key={f.id} className="border-b border-rule py-8 pr-6 lg:border-b-0">
              <p className="num text-3xl">{f.label}</p>
              <p className="mt-3 text-ink-2">{f.note}</p>
            </li>
          ))}
        </ul>
        <div className="rule-ink grid gap-x-[var(--gap-columns)] gap-y-6 pt-8 lg:grid-cols-12">
          <h3 className="lg:col-span-4">In every zip</h3>
          <dl className="lg:col-span-8">
            {DELIVERABLES.map(([term, detail]) => (
              <div key={term} className="grid gap-x-6 border-b border-rule py-3 sm:grid-cols-[9rem_minmax(0,1fr)]">
                <dt className="text-sm font-medium text-muted">{term}</dt>
                <dd>{detail}</dd>
              </div>
            ))}
            <div className="grid gap-x-6 py-3 sm:grid-cols-[9rem_minmax(0,1fr)]">
              <dt className="text-sm font-medium text-muted">In the works</dt>
              <dd className="num text-muted">{PLANNED_FORMATS.join(" ")}</dd>
            </div>
          </dl>
        </div>
      </div>
    </section>
  );
}
