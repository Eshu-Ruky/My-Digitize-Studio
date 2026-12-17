import Link from "next/link";
import { FORMATS, MAX_UPLOAD_MB } from "@/lib/config";
import { money, PRICING } from "@/lib/pricing";
import { MM_PER_IN } from "@/lib/units";

const FROM = money(PRICING.size_tiers[0].price_cents);

const STEPS = [
  {
    title: "Send your artwork",
    body: "Upload a logo, or type a name and pick a font. Pictures are traced into stitch shapes at no extra charge.",
    meta: "SVG PDF EPS PNG JPG",
    note: `Up to ${MAX_UPLOAD_MB} MB a file`,
    cost: "Free",
  },
  {
    title: "Set size and style",
    body: "Choose the finished size, flat or 3D puff, and the file your machine reads. The price shows as you choose.",
    meta: `Up to ${(PRICING.max_side_mm / MM_PER_IN).toFixed(0)} in`,
    note: `${PRICING.max_side_mm.toFixed(0)} mm, on the longest side`,
    cost: "Free",
  },
  {
    title: "Check every stitch",
    body: "The stitch engine digitizes your design and shows you the preview, with its stitch count, size and thread colors.",
    meta: "1 to 2 min",
    note: "Usual wait for the preview",
    cost: "Free",
  },
  {
    title: "Pay once, download",
    body: "Happy with the preview? Pay as a guest or with an account. Your zip downloads straight away.",
    meta: FORMATS.map((f) => f.label.slice(1)).join(" "),
    note: "All four files and a thread list",
    cost: `From ${FROM}`,
  },
];

/**
 * The order from start to finish as one line of running stitch with four knots.
 * The first two steps are artwork (outline numerals), the last two are stitches (gold),
 * and the cost column shows that nothing is charged before the last one.
 */
export function RunSheet() {
  return (
    <section id="how-it-works" className="section border-t border-rule">
      <div className="container">
        <div className="grid items-end gap-x-[var(--gap-columns)] gap-y-4 lg:grid-cols-12">
          <h2 className="lg:col-span-7">Nothing to pay until you&apos;ve seen the stitches.</h2>
          <p className="lead text-ink-2 lg:col-span-5">Four steps in one browser tab, with nothing to install.</p>
        </div>
        <ol className="steps">
          {STEPS.map((s, i) => (
            <li key={s.title} className="step" data-phase={i < 2 ? "art" : "stitch"}>
              <p className="step-num" aria-hidden="true">{i + 1}</p>
              <h3 className="step-title">{s.title}</h3>
              <p className="mt-2 text-ink-2">{s.body}</p>
              <p className="num mt-5 text-lg">{s.meta}</p>
              <p className="text-sm text-muted">{s.note}</p>
              <p className="step-cost num">{s.cost}</p>
            </li>
          ))}
        </ol>
        <p className="mt-10">
          <Link href="/#upload" className="btn-primary min-h-13">Upload your artwork</Link>
        </p>
      </div>
    </section>
  );
}
