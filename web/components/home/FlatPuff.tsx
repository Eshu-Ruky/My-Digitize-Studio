import Image from "next/image";
import { EVERYTHING_FREE, money, PRICING } from "@/lib/pricing";

const SIDES = [
  {
    title: "Standard flat",
    image: { src: "/showcase/cut/flat-fill.png", width: 297, height: 356, alt: "Stitch preview of a navy letter F in flat tatami fill" },
    fabric: "bg-fabric-canvas",
    body: "Regular flat embroidery. Logos, names and badges on shirts, bags and towels.",
    rows: [
      ["Stitch", "Tatami fill and flat satin"],
      ["Artwork", "SVG, PDF, EPS, PNG or JPG"],
    ],
    price: "Included",
  },
  {
    title: "3D puff",
    image: { src: "/showcase/cut/puff-satin.png", width: 366, height: 446, alt: "Stitch preview of a red letter U in raised satin over foam, casting a shadow" },
    fabric: "bg-fabric-twill",
    body: "Raised satin over 3 mm foam, sewn last after a stop so you can lay the foam.",
    rows: [
      ["Stitch", "Satin columns 3 to 7 mm wide"],
      ["Artwork", "Bold shapes from clean vector files"],
    ],
    price: EVERYTHING_FREE ? "Included" : `+${money(PRICING.puff_surcharge_cents)}`,
  },
];

/** Flat beside raised: two previews from the stitch engine, the raised one given the bigger tile. */
export function FlatPuff() {
  return (
    <section id="flat-and-puff" className="section">
      <div className="container">
        <div className="grid items-end gap-x-[var(--gap-columns)] gap-y-4 lg:grid-cols-12">
          <h2 className="lg:col-span-7">Flat, or raised over foam.</h2>
          <p className="lead text-ink-2 lg:col-span-5">Both pictures are previews from the stitch engine, the same kind you see for your own design before you pay.</p>
        </div>
        <div className="mt-12 grid gap-x-[var(--gap-columns)] gap-y-12 lg:grid-cols-12">
          {SIDES.map((side, i) => (
            <div key={side.title} className={i === 0 ? "lg:col-span-5 lg:mt-24" : "lg:col-span-7"}>
              <figure className="m-0">
                <div data-slot={`style-${i}`} data-kind="product" className={`flex items-center justify-center bg-none ${side.fabric} ${i === 0 ? "h-[20rem] lg:h-[24rem]" : "h-[22rem] lg:h-[30rem]"}`}>
                  <Image src={side.image.src} alt={side.image.alt} width={side.image.width} height={side.image.height} className={`!static !w-auto !object-contain ${i === 0 ? "!h-[17rem] lg:!h-[20rem]" : "!h-[19rem] lg:!h-[26rem]"}`} />
                </div>
              </figure>
              <div className="mt-6 flex items-baseline justify-between gap-4">
                <h3 className="font-serif text-xl font-extrabold sm:text-2xl [font-stretch:112%]">{side.title}</h3>
                <p className={`num text-xl whitespace-nowrap ${i === 1 ? "text-accent" : "text-ink-2"}`}>{side.price}</p>
              </div>
              <p className="mt-2 text-ink-2">{side.body}</p>
              <dl className="mt-5 rule-ink">
                {side.rows.map(([term, detail]) => (
                  <div key={term} className="grid grid-cols-[6rem_minmax(0,1fr)] gap-x-6 border-b border-rule py-3">
                    <dt className="text-sm font-medium text-muted">{term}</dt>
                    <dd className="tabular-nums">{detail}</dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
