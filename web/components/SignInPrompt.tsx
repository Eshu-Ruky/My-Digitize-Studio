"use client";
import { useAuth } from "./AuthProvider";

export function SignInPrompt() {
  const { openAuth } = useAuth();
  return (
    <div className="card p-8 text-center">
      <p className="text-lg">Sign in to see the designs you&apos;ve uploaded and bought.</p>
      <p className="mt-1 text-muted">Designs you made as a guest on this computer are added to your account when you sign in.</p>
      <button className="btn-primary mt-4" onClick={() => openAuth("Sign in to see your files.")}>Sign In</button>
    </div>
  );
}
