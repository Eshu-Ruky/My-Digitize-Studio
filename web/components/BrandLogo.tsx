import { BRAND_NAME } from "@/lib/config";

/**
 * Placeholder logo: a plain needle-and-thread mark and the BRAND_NAME text.
 * Replace this component's contents once the brand is chosen.
 */
export function BrandLogo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 ${className}`} aria-label={BRAND_NAME}>
      <span
        aria-hidden
        className="inline-flex h-9 w-9 items-center justify-center rounded border-2 border-dashed border-current text-xs font-bold"
      >
        LOGO
      </span>
      <span className="font-serif text-xl font-bold tracking-tight">{BRAND_NAME}</span>
    </span>
  );
}
