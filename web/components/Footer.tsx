import Link from "next/link";
import { BRAND_NAME, MACHINE_BRANDS } from "@/lib/config";
import { BrandLogo } from "./BrandLogo";

export function Footer() {
  return (
    <footer className="mt-16 border-t border-line bg-white">
      <div className="mx-auto grid max-w-6xl gap-8 px-4 py-10 sm:grid-cols-3">
        <div>
          <BrandLogo />
          <p className="mt-3 text-sm text-muted">
            Embroidery digitizing for shops and home embroiderers. Upload your artwork, check the stitch preview, pay
            once, and download files for your machine.
          </p>
        </div>
        <div>
          <h2 className="text-base font-bold">Works with</h2>
          <p className="mt-2 text-sm text-muted">{MACHINE_BRANDS.join(", ")} and most other machines that read DST, PES, EXP or JEF files.</p>
        </div>
        <div>
          <h2 className="text-base font-bold">Your files</h2>
          <ul className="mt-2 space-y-1 text-sm">
            <li><Link href="/dashboard" className="underline">My Files</Link></li>
            <li><Link href="/#pricing" className="underline">Pricing</Link></li>
          </ul>
        </div>
      </div>
      <p className="border-t border-line py-4 text-center text-sm text-muted">
        © {new Date().getFullYear()} {BRAND_NAME}
      </p>
    </footer>
  );
}
