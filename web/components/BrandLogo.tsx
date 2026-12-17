import { BRAND_NAME } from "@/lib/config";

/** Isometric thread box in gold line, then the name. */
export function BoxMark({ className = "size-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true" fill="none" stroke="var(--color-gold)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round">
      <path d="M16 3 28 9.5v13L16 29 4 22.5v-13Z" />
      <path d="M4 9.5 16 16l12-6.5M16 16v13" />
      <path d="m10 6.2 12 6.5v5.2" />
    </svg>
  );
}

export function BrandLogo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex max-w-full items-center gap-2.5 ${className}`}>
      <BoxMark />
      <span className="font-serif text-[0.9rem] font-extrabold leading-[1.1] tracking-[-0.02em] text-ink [font-stretch:112%] [text-wrap:balance] sm:whitespace-nowrap sm:text-xl">{BRAND_NAME}</span>
    </span>
  );
}
