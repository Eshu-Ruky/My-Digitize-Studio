const QUESTIONS: { q: string; a: string }[] = [
  {
    q: "Is my first design really free?",
    a: "Yes. One design for each customer, at any size up to 12 inches, flat or 3D puff, with all four machine files and the thread list. No card is asked for.",
  },
  {
    q: "Do I need an account?",
    a: "Not to see your stitch preview. To download your free design you sign in with Google, or with an email address and a password, so each customer gets one.",
  },
  {
    q: "What do designs cost after the first?",
    a: "You see the price of each later design beside its stitch preview, before you pay. Nothing is charged without your say-so.",
  },
  { q: "How long does the preview take?", a: "Usually one to two minutes. You can leave the page open while the stitch engine works." },
  {
    q: "What artwork suits 3D puff?",
    a: `Bold shapes and lettering whose strokes are 3 to 7 mm wide, from clean vector artwork. For a JPG or PNG you can add the Vectorize Artwork Upgrade.`,
  },
  { q: "Can I use my own lettering font?", a: "Yes. Upload a .ttf or .otf file for flat lettering. 3D puff uses the built-in bold fonts, whose strokes are wide enough for foam." },
  {
    q: "Is the sample studio my real order?",
    a: "No. The samples run in your browser to show how each setting changes the stitches. Your own artwork is digitized by the stitch engine, and you see its preview before you download.",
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
