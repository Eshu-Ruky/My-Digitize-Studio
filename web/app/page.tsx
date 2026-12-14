import { UploadForm } from "@/components/UploadForm";
import { FORMATS, MACHINE_BRANDS } from "@/lib/config";
import { money, PRICING } from "@/lib/pricing";

const STEPS = [
  { title: "Upload Artwork", body: "Drop in your logo (SVG, PDF, EPS, PNG or JPG) or type a name. Choose flat or 3D puff, the size and your machine format." },
  { title: "Customize Colors & Text", body: "Change thread colors on vector logos and pick a lettering font. You see each change before anything is stitched." },
  { title: "See Stitch Preview", body: "We digitize the design and show you the stitch preview, stitch count, size and thread colors, with the price." },
  { title: "Buy & Download Files", body: "Pay once as a guest or with an account. Your machine file downloads straight away." },
];

export default function Home() {
  return (
    <>
      <section className="border-b border-line bg-white">
        <div className="mx-auto max-w-6xl px-4 py-10">
          <h1 className="text-3xl font-bold sm:text-4xl">Turn your artwork into embroidery files</h1>
          <p className="mt-3 max-w-3xl text-lg text-muted">
            Upload a logo or type a name, check the stitch preview, and download a file ready for your machine. Prices are
            shown before you pay, and you don&apos;t need an account.
          </p>
          <p className="mt-2 text-base font-semibold">Files for {MACHINE_BRANDS.join(" · ")}</p>
          <div className="mt-8">
            <UploadForm />
          </div>
        </div>
      </section>

      <section id="how-it-works" className="mx-auto max-w-6xl px-4 py-12">
        <h2 className="text-2xl font-bold">How it works</h2>
        <ol className="mt-6 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((s, i) => (
            <li key={s.title} className="card p-5">
              <span className="font-serif text-3xl font-bold text-navy">{i + 1}</span>
              <h3 className="mt-2 text-lg font-bold">{s.title}</h3>
              <p className="mt-1 text-base text-muted">{s.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section id="pricing" className="border-y border-line bg-white">
        <div className="mx-auto max-w-6xl px-4 py-12">
          <h2 className="text-2xl font-bold">Pricing</h2>
          <p className="mt-2 text-muted">One price per design, by the longest side. Every purchase includes all four file formats.</p>
          <table className="mt-6 w-full max-w-2xl border-collapse text-left text-base">
            <thead>
              <tr className="border-b-2 border-ink">
                <th className="py-2 pr-4">Design size</th>
                <th className="py-2">Price</th>
              </tr>
            </thead>
            <tbody>
              {PRICING.size_tiers.map((t) => (
                <tr key={t.id} className="border-b border-line">
                  <td className="py-2 pr-4">{t.label}</td>
                  <td className="py-2 font-semibold">{money(t.price_cents)}</td>
                </tr>
              ))}
              <tr className="border-b border-line">
                <td className="py-2 pr-4">3D puff (added to the size price)</td>
                <td className="py-2 font-semibold">+{money(PRICING.puff_surcharge_cents)}</td>
              </tr>
              <tr className="border-b border-line">
                <td className="py-2 pr-4">Vectorize Artwork Upgrade (optional, for JPG/PNG in 3D puff)</td>
                <td className="py-2 font-semibold">+{money(PRICING.vectorize_upgrade_cents)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section id="formats" className="mx-auto max-w-6xl px-4 py-12">
        <h2 className="text-2xl font-bold">Machine formats</h2>
        <ul className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {FORMATS.map((f) => (
            <li key={f.id} className="card p-5">
              <p className="font-serif text-2xl font-bold">{f.label}</p>
              <p className="mt-1 text-base text-muted">{f.note}</p>
            </li>
          ))}
        </ul>
        <div className="mt-8 grid gap-6 sm:grid-cols-2">
          <div>
            <h3 className="text-lg font-bold">Standard Flat</h3>
            <p className="mt-1 text-muted">
              Vector files (SVG, PDF, EPS) and pictures (PNG, JPG) are both fine. Pictures are traced into stitch shapes at no
              extra charge.
            </p>
          </div>
          <div>
            <h3 className="text-lg font-bold">3D Puff</h3>
            <p className="mt-1 text-muted">
              Raised satin over 3 mm foam, sewn last after a stop so you can lay the foam. Works best with bold shapes and
              lettering whose strokes are 3-7 mm wide, from clean vector artwork.
            </p>
          </div>
        </div>
      </section>
    </>
  );
}
