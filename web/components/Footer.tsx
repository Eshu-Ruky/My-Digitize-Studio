import Link from "next/link";
import { BRAND_NAME, MACHINE_BRANDS } from "@/lib/config";
import { BrandLogo } from "./BrandLogo";

export function Footer() {
  return (
    <footer className="border-t border-rule bg-paper">
      <div className="container grid gap-x-[var(--gap-columns)] gap-y-8 py-16 lg:grid-cols-12">
        <div className="lg:col-span-7">
          <BrandLogo />
          <p className="mt-4 text-base text-ink-2">
            Embroidery digitizing for shops and home embroiderers. Upload your artwork, check the stitch preview, and
            download files for your machine. Works with {MACHINE_BRANDS.join(", ")} and most other machines
            that read DST, PES, EXP or JEF files.
          </p>
        </div>
        <ul className="m-0 flex list-none flex-col gap-3 p-0 text-base lg:col-span-3 lg:col-start-10">
          <li><Link href="/#upload" className="link">Upload artwork</Link></li>
          <li><Link href="/dashboard" className="link">My Files</Link></li>
          <li><Link href="/tools/convert" className="link">Convert a stitch file</Link></li>
          <li><Link href="/tools/resize" className="link">Resize a stitch file</Link></li>
        </ul>
      </div>
      <p className="container border-t border-rule py-5 text-sm text-ink-2">
        © {new Date().getFullYear()} {BRAND_NAME}
      </p>
    </footer>
  );
}
