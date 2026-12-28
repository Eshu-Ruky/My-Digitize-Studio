/**
 * The hero headline. Plain black letters; "thread." stands on a line of orange running
 * stitch that is sewn across once when the page opens (app/hero.css). The finished line is
 * what shows without scripts or with motion turned off.
 */
export function HeroHeadline() {
  return (
    <h1 className="hero-h1">
      <span>No strings.</span>{" "}
      <span>
        Just <span className="hero-h1-thread">thread.</span>
      </span>
    </h1>
  );
}
