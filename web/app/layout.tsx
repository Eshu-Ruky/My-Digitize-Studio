import type { Metadata } from "next";
import { AuthProvider } from "@/components/AuthProvider";
import { Footer } from "@/components/Footer";
import { Navbar } from "@/components/Navbar";
import { BRAND_NAME } from "@/lib/config";
import "./globals.css";

export const metadata: Metadata = {
  title: `${BRAND_NAME}: Embroidery Digitizing`,
  description: "Upload your logo or artwork and download machine-ready embroidery files (DST, PES, EXP, JEF). Standard flat and 3D puff.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col">
        <AuthProvider>
          <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:bg-white focus:p-2">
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
