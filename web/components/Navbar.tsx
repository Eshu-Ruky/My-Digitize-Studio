"use client";
import Link from "next/link";
import { useAuth } from "./AuthProvider";
import { BrandLogo } from "./BrandLogo";

export function Navbar() {
  const { user, openAuth, signOut } = useAuth();
  return (
    <header className="border-b border-line bg-white">
      <nav className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-3" aria-label="Main">
        <Link href="/" className="text-ink no-underline">
          <BrandLogo />
        </Link>
        <ul className="flex flex-wrap items-center gap-x-6 gap-y-2 text-base font-semibold">
          <li><Link href="/#pricing" className="hover:underline">Pricing</Link></li>
          <li><Link href="/#how-it-works" className="hover:underline">How It Works</Link></li>
          <li><Link href="/#formats" className="hover:underline">Machine Formats</Link></li>
          {user ? (
            <>
              <li><Link href="/dashboard" className="hover:underline">My Files</Link></li>
              <li>
                <button onClick={() => signOut()} className="text-muted hover:underline">Sign Out</button>
              </li>
            </>
          ) : (
            <li>
              <button onClick={() => openAuth()} className="btn-secondary px-4 py-2">Sign In</button>
            </li>
          )}
        </ul>
      </nav>
    </header>
  );
}
