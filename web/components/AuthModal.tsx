"use client";
import {
  createUserWithEmailAndPassword,
  GoogleAuthProvider,
  sendEmailVerification,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
  signInWithRedirect,
} from "firebase/auth";
import { useEffect, useRef, useState } from "react";
import { firebaseAuth } from "@/lib/firebase";
import { firebaseConfigured } from "./AuthProvider";

/**
 * Sign in / create account. Exactly two ways in: Google, and email +
 * password. No magic links.
 */

/** Firebase error codes in plain English. */
function message(e: unknown): string {
  const code = (e as { code?: string })?.code ?? "";
  switch (code) {
    case "auth/invalid-credential":
    case "auth/wrong-password":
    case "auth/user-not-found":
    case "auth/invalid-login-credentials":
      return "That email and password don't match.";
    case "auth/email-already-in-use":
      return "There's already an account with that email. Sign in instead.";
    case "auth/weak-password":
      return "Please choose a password of at least 8 characters.";
    case "auth/invalid-email":
      return "Please check the email address.";
    case "auth/too-many-requests":
      return "Too many tries. Please wait a minute and try again.";
    case "auth/network-request-failed":
      return "We couldn't reach the sign-in service. Check your connection and try again.";
    case "auth/popup-closed-by-user":
    case "auth/cancelled-popup-request":
      return "";
    default:
      return "Sign-in didn't work. Please try again.";
  }
}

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

  const notConfigured = !firebaseConfigured;

  async function signInWithGoogle() {
    setError(null);
    setBusy(true);
    const auth = firebaseAuth();
    const provider = new GoogleAuthProvider();
    try {
      await signInWithPopup(auth, provider);
      onClose();
    } catch (e) {
      // Some phone browsers block pop-ups: go to Google and come back instead.
      if ((e as { code?: string })?.code === "auth/popup-blocked") {
        await signInWithRedirect(auth, provider);
        return;
      }
      setError(message(e) || null);
    }
    setBusy(false);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    const auth = firebaseAuth();
    try {
      if (tab === "signin") {
        await signInWithEmailAndPassword(auth, email, password);
      } else {
        const cred = await createUserWithEmailAndPassword(auth, email, password);
        // A confirmation email; the account works straight away.
        sendEmailVerification(cred.user).catch(() => {});
      }
      onClose();
    } catch (err) {
      setError(message(err) || null);
    }
    setBusy(false);
  }

  async function resetPassword() {
    setError(null);
    setNotice(null);
    if (!email) {
      setError("Type your email address above first.");
      return;
    }
    setBusy(true);
    try {
      await sendPasswordResetEmail(firebaseAuth(), email);
      setNotice("If there's an account for that email, a link to choose a new password is on its way.");
    } catch (err) {
      const code = (err as { code?: string })?.code;
      if (code === "auth/invalid-email") setError(message(err));
      else setNotice("If there's an account for that email, a link to choose a new password is on its way.");
    }
    setBusy(false);
  }

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      aria-labelledby="auth-title"
      className="m-auto w-full max-w-md rounded-[var(--radius-card)] border border-line bg-white p-0 text-ink shadow-2xl backdrop:bg-black/60 backdrop:backdrop-blur-sm"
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
            Sign-in isn&apos;t set up yet (the Firebase settings are missing).
          </p>
        )}

        <button type="button" className="btn-secondary w-full" disabled={busy || notConfigured} onClick={signInWithGoogle}>
          Continue with Google
        </button>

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
            {tab === "signin" && (
              <button type="button" className="mt-1 text-sm font-semibold text-navy underline" disabled={busy || notConfigured} onClick={resetPassword}>
                Forgot your password?
              </button>
            )}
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
