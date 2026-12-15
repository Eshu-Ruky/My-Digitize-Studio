"use client";
import Image from "next/image";
import Link from "next/link";
import { useState } from "react";
import { SHOWCASE } from "@/lib/showcase";

const FABRIC: Record<(typeof SHOWCASE)[number]["fabric"], string> = {
  twill: "bg-fabric-twill",
  canvas: "bg-fabric-canvas",
  heather: "bg-fabric-fleece",
};

/** Before/after showcase: the customer's artwork on the left, the stitched preview on the right, split by a drag handle. */
export function Showcase() {
  const [index, setIndex] = useState(0);
  const [split, setSplit] = useState(50);
  const design = SHOWCASE[index];

  return (
    <div>
      <div className="grid gap-3 rounded-[28px] border border-rule bg-paper-2 p-3 shadow-[0_30px_60px_-30px_rgba(0,0,0,0.7)] lg:grid-cols-[minmax(0,1fr)_20rem]">
        <figure className="relative m-0 h-[17rem] overflow-hidden rounded-[18px] sm:h-[22rem]">
          {/* After: stitched, full width underneath */}
          <div className={`absolute inset-0 grid place-items-center ${FABRIC[design.fabric]}`}>
            <div className="h-[74%] max-w-[86%]" style={{ aspectRatio: `${design.stitched.width} / ${design.stitched.height}` }}>
            <Image
              key={`s-${design.id}`}
              src={design.stitched.src}
              alt={design.stitched.alt}
              width={design.stitched.width}
              height={design.stitched.height}
              className="h-full w-full object-contain"
              priority
            />
            </div>
          </div>
          {/* Before: artwork, clipped to the left of the handle */}
          <div
            className="absolute inset-0 grid place-items-center bg-[#FFFDF8]"
            style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }}
          >
            <div className="h-[74%] max-w-[86%]" style={{ aspectRatio: `${design.stitched.width} / ${design.stitched.height}` }}>
            <Image
              key={`a-${design.id}`}
              src={design.art.src}
              alt={design.art.alt}
              width={design.stitched.width}
              height={design.stitched.height}
              unoptimized
              className="h-full w-full object-contain"
            />
            </div>
          </div>
          <span className="absolute top-3 left-3 rounded-full bg-paper px-3 py-1 text-sm font-semibold text-ink">
            Your artwork
          </span>
          <span className="absolute top-3 right-3 rounded-full bg-accent px-3 py-1 text-sm font-semibold text-accent-ink">
            Stitched
          </span>
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 w-[3px] -translate-x-1/2 bg-floss-pink"
            style={{ left: `${split}%` }}
          >
            <span className="absolute top-1/2 left-1/2 grid size-11 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-floss-pink text-accent-ink shadow-lg">
              <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                <path d="M9 6l-6 6 6 6M15 6l6 6-6 6" />
              </svg>
            </span>
          </div>
          <label className="absolute inset-0 cursor-ew-resize">
            <span className="visually-hidden">Show more artwork or more stitching</span>
            <input
              type="range"
              min={0}
              max={100}
              value={split}
              onChange={(e) => setSplit(Number(e.target.value))}
              aria-valuetext={`${split}% artwork`}
              className="showcase-range h-full w-full cursor-ew-resize opacity-0"
            />
          </label>
          <figcaption className="visually-hidden">
            {design.title}: artwork on the left, stitch preview on the right.
          </figcaption>
        </figure>

        <div className="flex flex-col p-3 lg:p-4">
          <p className="text-sm text-muted">Showcase</p>
          <h3 className="mt-1 font-display text-2xl font-bold [font-variation-settings:'SOFT'_100,'WONK'_1]">
            {design.title}
          </h3>
          <dl className="mt-4">
            {design.specs.map(([term, detail]) => (
              <div key={term} className="flex justify-between gap-4 border-b border-rule py-2.5">
                <dt className="text-sm text-muted">{term}</dt>
                <dd className="text-right text-sm font-medium">{detail}</dd>
              </div>
            ))}
            <div className="flex items-center justify-between gap-4 py-2.5">
              <dt className="text-sm text-muted">Thread</dt>
              <dd className="flex items-center gap-2 text-sm font-medium">
                {design.threads.map((t) => (
                  <span key={t.name} className="inline-flex items-center gap-2">
                    <span aria-hidden className="inline-block size-4 rounded-full border border-rule-ink" style={{ background: t.hex }} />
                    {t.name}
                  </span>
                ))}
              </dd>
            </div>
          </dl>
          <Link href="/#upload" className="btn-primary mt-6 lg:mt-auto">Try it with your artwork</Link>
        </div>
      </div>

      <div className="mt-5 flex flex-wrap justify-center gap-3" role="group" aria-label="Showcase designs">
        {SHOWCASE.map((d, i) => (
          <button
            key={d.id}
            type="button"
            aria-pressed={i === index}
            onClick={() => {
              setIndex(i);
              setSplit(50);
            }}
            className={`grid h-16 w-24 cursor-pointer place-items-center rounded-xl border-2 p-2 transition-[opacity,border-color] duration-200 ${FABRIC[d.fabric]} ${
              i === index ? "border-floss-pink opacity-100" : "border-transparent opacity-70 hover:opacity-100"
            }`}
          >
            <Image src={d.stitched.src} alt="" width={d.stitched.width} height={d.stitched.height} className="h-auto max-h-11 w-auto max-w-[72px] object-contain" />
            <span className="visually-hidden">{d.short}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
