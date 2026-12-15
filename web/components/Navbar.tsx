"use client";
import Link from "next/link";
import { useAuth } from "./AuthProvider";
import { BrandLogo } from "./BrandLogo";

export function Navbar() {
  const { user, openAuth, signOut } = useAuth();
  return (
    <header className="sticky top-0 z-[var(--z-sticky-nav)] border-b border-rule bg-paper/90 backdrop-blur-md">
      <nav className="container flex min-h-[var(--nav-height)] items-center justify-between gap-3 sm:gap-6" aria-label="Main">
        <Link href="/" className="min-w-0 text-accent no-underline">
          <BrandLogo />
        </Link>
        <ul className="m-0 flex list-none items-center gap-x-4 p-0 sm:gap-x-7 text-sm font-medium">
          <li className="max-lg:hidden"><Link href="/#studio" className="whitespace-nowrap no-underline hover:underline">Studio</Link></li>
          <li className="max-lg:hidden"><Link href="/#how-it-works" className="whitespace-nowrap no-underline hover:underline">How it works</Link></li>
          <li className="max-lg:hidden"><Link href="/#pricing" className="whitespace-nowrap no-underline hover:underline">Pricing</Link></li>
          <li className="max-lg:hidden"><Link href="/#formats" className="whitespace-nowrap no-underline hover:underline">Machine formats</Link></li>
          <li><Link href="/#upload" className="link">Upload</Link></li>
          {user ? (
            <>
              <li><Link href="/dashboard" className="whitespace-nowrap no-underline hover:underline">My Files</Link></li>
              <li>
                <button onClick={() => signOut()} className="min-h-11 cursor-pointer whitespace-nowrap text-muted hover:underline">Sign Out</button>
              </li>
            </>
          ) : (
            <li>
              <button onClick={() => openAuth()} className="btn-secondary">Sign In</button>
            </li>
          )}
        </ul>
      </nav>
    </header>
  );
}
