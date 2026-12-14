"use client";
import type { Provider } from "@supabase/supabase-js";
import { useEffect, useRef, useState } from "react";
import { SITE_URL } from "@/lib/config";
import { supabaseBrowser } from "@/lib/supabase/client";
import { supabaseConfigured } from "./AuthProvider";

/**
 * Sign in / create account. Exactly four ways in: Google, Apple, Facebook,
 * and email + password. No magic links.
 */
const PROVIDERS: { id: Provider; label: string }[] = [
  { id: "google", label: "Continue with Google" },
  { id: "apple", label: "Continue with Apple" },
  { id: "facebook", label: "Continue with Facebook" },
];

export function AuthModal({ reason, onClose }: { reason?: string; onClose: () => void }) {
  const [tab, setTab] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  const notConfigured = !supabaseConfigured;
  const next = typeof window !== "undefined" ? window.location.pathname + window.location.search : "/";

  async function oauth(provider: Provider) {
    setError(null);
    setBusy(true);
    const { error } = await supabaseBrowser().auth.signInWithOAuth({
      provider,
      options: { redirectTo: `${SITE_URL}/auth/callback?next=${encodeURIComponent(next)}` },
    });
    if (error) {
      setError(error.message);
      setBusy(false);
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    const supabase = supabaseBrowser();
    if (tab === "signin") {
      const { error } = await supabase.auth.signInWithPassword({ email, password });
      if (error) setError(error.message === "Invalid login credentials" ? "That email and password don't match." : error.message);
      else onClose();
    } else {
      const { data, error } = await supabase.auth.signUp({
        email,
        password,
        options: { emailRedirectTo: `${SITE_URL}/auth/callback?next=${encodeURIComponent(next)}` },
      });
      if (error) setError(error.message);
      else if (data.session) onClose();
      else setNotice("Account created. Check your email for a link to confirm your address, then sign in.");
    }
    setBusy(false);
  }

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      aria-labelledby="auth-title"
      className="m-auto w-full max-w-md rounded-lg border border-line bg-white p-0 text-ink backdrop:bg-black/50"
    >
      <div className="p-6">
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 id="auth-title" className="text-2xl font-bold">
            {tab === "signin" ? "Sign in" : "Create your account"}
          </h2>
          <button onClick={() => dialog.current?.close()} className="text-muted hover:text-ink" aria-label="Close">
            <span aria-hidden className="text-2xl leading-none">×</span>
          </button>
        </div>
        {reason && <p className="mb-4 text-muted">{reason}</p>}
        {notConfigured && (
          <p className="mb-4 rounded border border-warn-line bg-warn-bg p-3 text-sm">
            Sign-in isn&apos;t set up yet (the Supabase project URL or publishable key is missing).
          </p>
        )}

        <div className="space-y-3">
          {PROVIDERS.map((p) => (
            <button key={p.id} type="button" className="btn-secondary w-full" disabled={busy || notConfigured} onClick={() => oauth(p.id)}>
              {p.label}
            </button>
          ))}
        </div>

        <div className="my-5 flex items-center gap-3 text-sm text-muted">
          <span className="h-px flex-1 bg-line" /> or use your email <span className="h-px flex-1 bg-line" />
        </div>

        <form onSubmit={submit} className="space-y-4">
          <div>
            <label htmlFor="auth-email" className="label">Email address</label>
            <input id="auth-email" type="email" autoComplete="email" required className="field" value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <div>
            <label htmlFor="auth-password" className="label">Password</label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={8}
              autoComplete={tab === "signin" ? "current-password" : "new-password"}
              className="field"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            {tab === "signup" && <p className="mt-1 text-sm text-muted">At least 8 characters.</p>}
          </div>
          {error && <p role="alert" className="text-sm font-semibold text-thread">{error}</p>}
          {notice && <p role="status" className="text-sm font-semibold text-ok">{notice}</p>}
          <button type="submit" className="btn-primary w-full" disabled={busy || notConfigured}>
            {tab === "signin" ? "Sign In" : "Create Account"}
          </button>
        </form>

        <p className="mt-5 text-center text-sm">
          {tab === "signin" ? "New here? " : "Already have an account? "}
          <button type="button" className="font-semibold text-navy underline" onClick={() => setTab(tab === "signin" ? "signup" : "signin")}>
            {tab === "signin" ? "Create an account" : "Sign in instead"}
          </button>
        </p>
      </div>
    </dialog>
  );
}
