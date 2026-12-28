import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Plus_Jakarta_Sans } from "next/font/google";
import { AuthProvider } from "@/components/AuthProvider";
import { DigitizeTracker } from "@/components/DigitizeTracker";
import { Footer } from "@/components/Footer";
import { Navbar } from "@/components/hero/Navbar";
import { BRAND_NAME } from "@/lib/config";
import { money, PRICING } from "@/lib/pricing";
import "./globals.css";

const sans = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
/* Display face: Plus Jakarta Sans, round and friendly, in its heavy cuts. */
const display = Plus_Jakarta_Sans({ subsets: ["latin"], variable: "--font-jakarta", display: "swap", weight: ["600", "700", "800"] });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains", display: "swap" });

export const metadata: Metadata = {
  title: `${BRAND_NAME}: Embroidery Digitizing With a Stitch Preview Before You Pay`,
  description: `Upload a logo or type a name, see the stitch preview, then pay once and download DST, PES, EXP and JEF files. Flat and 3D puff digitizing from ${money(PRICING.size_tiers[0].price_cents)} a design.`,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${display.variable} ${mono.variable}`}>
      <body className="flex min-h-screen flex-col">
        <AuthProvider>
          <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-[var(--z-toast)] focus:rounded-xl focus:bg-accent focus:px-4 focus:py-2 focus:text-accent-ink">
            Skip to content
          </a>
          <DigitizeTracker>
            <Navbar />
            <main id="main" className="flex-1">{children}</main>
            <Footer />
          </DigitizeTracker>
        </AuthProvider>
      </body>
    </html>
  );
}
