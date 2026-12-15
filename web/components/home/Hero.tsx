import Link from "next/link";

/** Banner hero: the head, the one line and the action, with the studio starting above the fold. */
export function Hero() {
  return (
    <section className="border-b border-rule">
      <div className="container grid items-end gap-x-[var(--gap-columns)] gap-y-8 py-16 lg:grid-cols-12 lg:py-20">
        <h1 className="lg:col-span-7">Embroidery digitizing and stitch editing, online</h1>
        <div className="lg:col-span-5">
          <p className="lead text-ink-2">Upload your art, preview the stitches, download your embroidery file today.</p>
          <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-4">
            <Link href="/#upload" className="btn-primary">Upload artwork</Link>
            <Link href="/#studio" className="link">Try a sample design</Link>
          </div>
        </div>
      </div>
    </section>
  );
}
