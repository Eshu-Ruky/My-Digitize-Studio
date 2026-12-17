import { money, PRICING } from "@/lib/pricing";

const QUESTIONS: { q: string; a: string }[] = [
  { q: "Do I need an account?", a: "No. You can pay once as a guest, or sign in to keep your files in one place." },
  { q: "When do I pay?", a: "Only after you have seen the stitch preview, with its stitch count, size, thread colors and price." },
  { q: "How long does the preview take?", a: "Usually one to two minutes. You can leave the page open while the stitch engine works." },
  {
    q: "What artwork suits 3D puff?",
    a: `Bold shapes and lettering whose strokes are 3 to 7 mm wide, from clean vector artwork. For a JPG or PNG you can add the Vectorize Artwork Upgrade for ${money(PRICING.vectorize_upgrade_cents)}.`,
  },
  { q: "Can I use my own lettering font?", a: "Yes. Upload a .ttf or .otf file for flat lettering. 3D puff uses the built-in bold fonts, whose strokes are wide enough for foam." },
  {
    q: "Is the sample studio my real order?",
    a: "No. The samples run in your browser to show how each setting changes the stitches. Your own artwork is digitized by the stitch engine, and you see its preview and price before you pay.",
  },
];

/** Questions as ruled rows beside their heading. */
export function Faq() {
  return (
    <section id="questions" className="section">
      <div className="container grid gap-x-[var(--gap-columns)] gap-y-10 lg:grid-cols-12">
        <div className="lg:col-span-4">
          <h2>Questions before you upload</h2>
        </div>
        <div className="faq rule-ink lg:col-span-7 lg:col-start-6">
          {QUESTIONS.map((item) => (
            <details key={item.q} className="border-b border-rule">
              <summary>
                <h3>{item.q}</h3>
              </summary>
              <p className="pb-6 text-ink-2">{item.a}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}
