import Image from "next/image";
import { money, PRICING } from "@/lib/pricing";

const SIDES = [
  {
    title: "Standard Flat",
    image: { src: "/showcase/cut/flat-fill.png", width: 297, height: 356, alt: "Stitch preview of a navy letter F in flat tatami fill" },
    body: "Regular flat embroidery. Logos, names and badges on shirts, bags and towels.",
    rows: [
      ["Stitch", "Tatami fill and flat satin"],
      ["Artwork", "SVG, PDF, EPS, PNG or JPG"],
      ["Price", "Included"],
    ],
  },
  {
    title: "3D Puff",
    image: { src: "/showcase/cut/puff-satin.png", width: 366, height: 446, alt: "Stitch preview of a red letter U in raised satin over foam, casting a shadow" },
    body: "Raised satin over 3 mm foam, sewn last after a stop so you can lay the foam.",
    rows: [
      ["Stitch", "Satin columns 3 to 7 mm wide"],
      ["Artwork", "Bold shapes from clean vector files"],
      ["Price", `Plus ${money(PRICING.puff_surcharge_cents)}`],
    ],
  },
];

/** Flat beside raised: two engine previews, parted by one ink rule, rows aligned. */
export function FlatPuffShowcase() {
  return (
    <section id="flat-and-puff" className="section border-t border-rule">
      <div className="container">
        <h2>Flat, or raised over foam</h2>
        <div className="mt-14 grid lg:grid-cols-2">
          {SIDES.map((side, i) => (
            <div key={side.title} className={i === 0 ? "pb-12 lg:pr-12 lg:pb-0" : "border-rule-ink max-lg:border-t-2 max-lg:pt-12 lg:border-l-2 lg:pl-12"}>
              <figure className="m-0">
                <div data-slot={`showcase-${i}`} data-kind="product" className={`flex h-[24rem] items-center justify-center bg-none ${i === 0 ? "bg-fabric-canvas" : "bg-fabric-twill"}`}>
                  <Image src={side.image.src} alt={side.image.alt} width={side.image.width} height={side.image.height} className="!static !h-[22rem] !w-auto !object-contain" />
                </div>
              </figure>
              <h3 className="mt-8">{side.title}</h3>
              <p className="mt-3 text-ink-2">{side.body}</p>
              <dl className="mt-6 rule-ink">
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
