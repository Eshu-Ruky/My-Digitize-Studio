import { BRAND_NAME } from "@/lib/config";

/**
 * Placeholder logo: a plain dashed box and the BRAND_NAME text.
 * Replace this component's contents once the brand is chosen.
 */
export function BrandLogo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex max-w-full items-center gap-2 ${className}`} aria-label={BRAND_NAME}>
      <span aria-hidden className="inline-flex size-9 shrink-0 items-center justify-center rounded-lg border border-dashed border-current text-xs font-medium">
        Logo
      </span>
      <span className="truncate font-display text-lg font-bold sm:text-2xl">{BRAND_NAME}</span>
    </span>
  );
}
