import type { Metadata } from "next";
import { DM_Mono, Hanken_Grotesk, Libre_Caslon_Display } from "next/font/google";
import { AuthProvider } from "@/components/AuthProvider";
import { Footer } from "@/components/Footer";
import { Navbar } from "@/components/Navbar";
import { BRAND_NAME } from "@/lib/config";
import "./globals.css";

const display = Libre_Caslon_Display({ weight: "400", subsets: ["latin"], variable: "--font-caslon", display: "swap" });
const body = Hanken_Grotesk({ weight: ["400", "500", "600"], subsets: ["latin"], variable: "--font-hanken", display: "swap" });
const mono = DM_Mono({ weight: ["400", "500"], subsets: ["latin"], variable: "--font-dm-mono", display: "swap" });

export const metadata: Metadata = {
  title: `${BRAND_NAME}: Online Embroidery Digitizing and Stitch Editing`,
  description:
    "Upload your art, preview the stitches, download your embroidery file today. Flat and 3D puff digitizing with machine-ready DST, PES, EXP and JEF files at a flat price.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${display.variable} ${body.variable} ${mono.variable}`}>
      <body className="flex min-h-screen flex-col">
        <AuthProvider>
          <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-[var(--z-toast)] focus:bg-ink focus:p-2 focus:text-paper">
            Skip to content
          </a>
          <Navbar />
          <main id="main" className="flex-1">{children}</main>
          <Footer />
        </AuthProvider>
      </body>
    </html>
  );
}
