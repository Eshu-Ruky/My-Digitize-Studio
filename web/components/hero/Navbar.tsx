"use client";
import Link from "next/link";
import { useAuth } from "@/components/AuthProvider";
import { BrandLogo } from "@/components/BrandLogo";
import { EVERYTHING_FREE } from "@/lib/pricing";

const LINKS = [
  ["Studio", "/studio"],
  ["Try a name", "/#studio"],
  ["How it works", "/#how-it-works"],
  ["Free tools", "/tools/convert"],
  ["Questions", "/#questions"],
] as const;

/** A black offer strip that scrolls away, then the sticky white bar on every page. */
export function Navbar() {
  const { user, openAuth, signOut } = useAuth();
  return (
    <>
    {EVERYTHING_FREE && (
      <p className="max-w-none bg-ink px-4 py-2 text-center text-sm text-paper">
        Free while we test: <strong className="font-bold text-orange-light">every design is free</strong> when you sign in
      </p>
    )}
    <header className="sticky top-0 z-50 border-b border-rule bg-paper/92 backdrop-blur-md">
      <nav className="container flex h-16 items-center justify-between gap-4" aria-label="Main">
        <Link href="/" className="min-w-0 no-underline">
          <BrandLogo />
        </Link>
        <ul className="m-0 hidden list-none items-center gap-x-8 p-0 lg:flex">
          {LINKS.map(([label, href]) => (
            <li key={label}>
              {/* The studio is a separate app served from web/public/studio, so it gets a full page load. */}
              {href === "/studio" ? (
                <a href={href} className="text-sm font-medium whitespace-nowrap text-ink-2 no-underline transition-colors hover:text-ink">
                  {label}
                </a>
              ) : (
                <Link href={href} className="text-sm font-medium whitespace-nowrap text-ink-2 no-underline transition-colors hover:text-ink">
                  {label}
                </Link>
              )}
            </li>
          ))}
        </ul>
        <div className="flex items-center gap-1 sm:gap-2">
          {user ? (
            <>
              <Link href="/dashboard" className="min-h-11 content-center px-3 text-sm font-medium whitespace-nowrap text-ink-2 no-underline hover:text-ink">My Files</Link>
              <button onClick={() => signOut()} className="min-h-11 cursor-pointer px-3 text-sm font-medium whitespace-nowrap text-muted hover:text-ink">Sign Out</button>
            </>
          ) : (
            <button onClick={() => openAuth()} className="min-h-11 cursor-pointer px-3 text-sm font-medium whitespace-nowrap text-ink-2 transition-colors hover:text-ink sm:px-4">
              Sign In
            </button>
          )}
          <Link
            href="/#upload"
            className="inline-flex min-h-11 items-center rounded-xl bg-accent px-4 text-sm font-bold whitespace-nowrap text-accent-ink no-underline transition-colors hover:bg-accent-2"
          >
            Upload<span className="max-sm:hidden">&nbsp;artwork</span>
          </Link>
        </div>
      </nav>
    </header>
    </>
  );
}
