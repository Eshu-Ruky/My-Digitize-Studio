import { BRAND_NAME } from "@/lib/config";

/** A hoop in orange on a black tile, then the name. */
export function HoopMark({ className = "size-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="var(--color-ink)" />
      <circle cx="16" cy="16" r="6" fill="none" stroke="var(--color-orange)" strokeWidth="3.2" />
    </svg>
  );
}

export function BrandLogo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex max-w-full items-center gap-2.5 ${className}`}>
      <HoopMark className="size-8 shrink-0" />
      <span className="min-w-0">
        <span className="block font-serif text-[0.95rem] font-extrabold leading-[1.1] tracking-[-0.02em] text-ink sm:whitespace-nowrap sm:text-[1.05rem]">{BRAND_NAME}</span>
        <span className="num mt-0.5 hidden text-[0.56rem] font-semibold leading-none tracking-[0.14em] text-muted uppercase sm:block">Embroidery digitizing</span>
      </span>
    </span>
  );
}
