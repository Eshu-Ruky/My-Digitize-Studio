import Image from "next/image";
import Link from "next/link";
import { MAX_UPLOAD_MB } from "@/lib/config";

const EDITS = [
  ["Stitch types", "Tatami fill, satin column, running stitch, 3D puff foam"],
  ["Coverage", "Density, pull compensation, underlay"],
  ["Direction", "Stitch angle and end-cap sealing"],
  ["Finish", "Thread colors, lettering, finished size"],
];

/** Upload, edit, preview, download: a heading held in place while the four moments pass beside it. */
export function LoopSection() {
  return (
    <section id="how-it-works" className="section--wide">
      <div className="container grid gap-x-[var(--gap-columns)] gap-y-10 lg:grid-cols-12">
        <div className="lg:col-span-4">
          <div className="lg:sticky lg:top-[calc(var(--nav-height)+var(--space-xl))]">
            <h2>From artwork to machine file</h2>
            <p className="lead mt-5 text-ink-2">Four steps in one browser tab, with nothing to install.</p>
            <p className="mt-8">
              <Link href="/#upload" className="link">Upload your artwork</Link>
            </p>
          </div>
        </div>
        <ol className="m-0 list-none p-0 lg:col-span-7 lg:col-start-6">
          <li className="rule-ink py-10">
            <h3>Upload artwork</h3>
            <p className="mt-3 text-ink-2">
              Drop in your logo or type a name. Pictures are traced into stitch shapes at no extra charge.
            </p>
            <p className="num mt-6 text-xl">SVG PDF EPS PNG JPG</p>
            <p className="text-sm text-muted">Up to {MAX_UPLOAD_MB} MB a file</p>
          </li>
          <li className="rule-ink py-10">
            <h3>Edit the stitch pattern</h3>
            <dl className="mt-5">
              {EDITS.map(([term, detail]) => (
                <div key={term} className="grid gap-x-6 border-b border-rule py-3 sm:grid-cols-[9rem_minmax(0,1fr)]">
                  <dt className="text-sm font-medium text-muted">{term}</dt>
                  <dd>{detail}</dd>
                </div>
              ))}
            </dl>
          </li>
          <li className="rule-ink py-10">
            <h3>See stitch preview</h3>
            <p className="mt-3 text-ink-2">We digitize the design and show you the stitches, the count, the size and the thread colors, with the price.</p>
            <figure className="m-0 mt-6">
              <div data-slot="engine-preview" data-kind="product" className="bg-paper-2 bg-none">
                <Image
                  src="/showcase/puff-lettering.png"
                  alt="Stitch preview of raised navy block letters with a soft shadow beneath them"
                  width={580}
                  height={225}
                  className="!static mx-auto !h-auto !w-full max-w-[580px] mix-blend-multiply !object-contain"
                />
              </div>
              <figcaption className="mt-3 text-sm text-muted">A 3D puff preview from the stitch engine.</figcaption>
            </figure>
          </li>
          <li className="rule-ink py-10">
            <h3>Buy &amp; download files</h3>
            <p className="mt-3 text-ink-2">Pay once as a guest or with an account. Your machine file downloads straight away.</p>
          </li>
        </ol>
      </div>
    </section>
  );
}
