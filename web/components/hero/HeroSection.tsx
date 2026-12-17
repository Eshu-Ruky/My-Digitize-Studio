import { money, PRICING } from "@/lib/pricing";
import { HeroStage } from "./HeroStage";
import { HeroUpload } from "./HeroUpload";

const FROM = money(PRICING.size_tiers[0].price_cents);

/**
 * The sew-out. Artwork is drawn in outline (periwinkle, the colour of every artwork line on
 * the site) and stitches in gold thread; the headline, the sample on the hoop and the read-out
 * under it all keep to that. Layout lives in app/hero.css.
 */
export function HeroSection() {
  return (
    <section className="hero" aria-label="Embroidery digitizing">
      <HeroStage>
        <div className="hero-copy">
          <p className="hero-kicker">Embroidery digitizing for shops and home embroiderers</p>
          <h1 className="hero-h1">
            <span className="hero-h1-art">Art in.</span> <span className="hero-h1-out">Stitches</span> <span className="hero-h1-out">out.</span>
          </h1>
          <p className="hero-sub">
            Upload a logo or type a name. In a minute or two you see every stitch, the count, the size and the price.
            Pay only when it looks right, then download the file your machine reads.
          </p>
          <HeroUpload />
          <ul className="hero-facts">
            <li><span>From <span className="num">{FROM}</span> a design</span></li>
            <li>Stitch preview is free</li>
            <li>No account needed</li>
          </ul>
        </div>
      </HeroStage>
    </section>
  );
}
