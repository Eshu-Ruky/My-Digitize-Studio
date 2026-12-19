import { HeroStage } from "./HeroStage";
import { HeroUpload } from "./HeroUpload";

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
          <h1 className="hero-h1 hero-h1-offer">
            <span className="hero-h1-art">Your first</span> <span className="hero-h1-art">design</span> <span className="hero-h1-out">is free.</span>
          </h1>
          <p className="hero-sub">
            Upload a logo or type a name. In a minute or two you see every stitch, the count and the size.
            Like it? Sign in with Google or your email and download the file your machine reads.
          </p>
          <HeroUpload />
          <ul className="hero-facts">
            <li>Stitch preview is free</li>
            <li>No account needed to preview</li>
            <li>No card needed</li>
          </ul>
        </div>
      </HeroStage>
    </section>
  );
}
