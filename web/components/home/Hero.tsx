import Link from "next/link";
import { HeroGlow } from "./HeroGlow";
import { HeroThread } from "./HeroThread";
import { Showcase } from "./Showcase";

/** Centred hero: one pink thread loops round the headline from its spool to the needle, then the before/after showcase. */
export function Hero() {
  return (
    <section className="relative pt-10 pb-[var(--section-gap-s)] sm:pt-14">
      <HeroGlow />
      <div className="container relative">
        <HeroThread />
        <div className="relative z-[2] mx-auto max-w-[60rem] text-center">
          <h1 className="mx-auto max-w-[19ch] text-[clamp(2.4rem,3vw+1.1rem,3.6rem)]">
            Embroidery digitizing and stitch editing,{" "}
            <span className="relative inline-block whitespace-nowrap">
              online
              <svg
                aria-hidden="true"
                className="absolute -bottom-2 left-0 h-3 w-full"
                viewBox="0 0 300 16"
                preserveAspectRatio="none"
              >
                <path
                  d="M4 9 Q 75 2 150 8 T 296 7"
                  fill="none"
                  stroke="var(--color-floss-pink)"
                  strokeWidth="4"
                  strokeDasharray="14 9"
                  strokeLinecap="round"
                  vectorEffect="non-scaling-stroke"
                />
              </svg>
            </span>
          </h1>
          <p className="lead mx-auto mt-7 text-ink-2">
            Upload your art, preview the stitches, download your embroidery file today.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-4">
            <Link href="/#upload" className="btn-primary">Upload artwork</Link>
            <Link href="/#pricing" className="btn-secondary">See pricing</Link>
          </div>
        </div>
        <div className="relative z-[3] mt-10 sm:mt-20">
          <Showcase />
        </div>
      </div>
    </section>
  );
}
