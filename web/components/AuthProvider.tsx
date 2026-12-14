"use client";
import type { User } from "@supabase/supabase-js";
import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { claimGuestSession } from "@/lib/claim";
import { supabaseBrowser } from "@/lib/supabase/client";
import { AuthModal } from "./AuthModal";

export const supabaseConfigured = Boolean(
  process.env.NEXT_PUBLIC_SUPABASE_URL && process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY,
);

type AuthContextValue = {
  user: User | null;
  ready: boolean;
  /** Open the sign-in modal; `reason` is shown at the top. */
  openAuth: (reason?: string) => void;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue>({
  user: null,
  ready: false,
  openAuth: () => {},
  signOut: async () => {},
});

export function useAuth() {
  return useContext(AuthContext);
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(!supabaseConfigured);
  const [modal, setModal] = useState<{ open: boolean; reason?: string }>({ open: false });
  const router = useRouter();

  useEffect(() => {
    if (!supabaseConfigured) return;
    const supabase = supabaseBrowser();
    supabase.auth.getUser().then(({ data }) => {
      setUser(data.user);
      setReady(true);
      if (data.user) void claimGuestSession();
    });
    const { data: sub } = supabase.auth.onAuthStateChange((event, session) => {
      setUser(session?.user ?? null);
      // Guest designs and orders follow the customer into their account,
      // then server-rendered pages (My Files) re-render for the new user.
      if (event === "SIGNED_IN" && session) void claimGuestSession().then(() => router.refresh());
      if (event === "SIGNED_OUT") router.refresh();
    });
    return () => sub.subscription.unsubscribe();
  }, [router]);

  const openAuth = useCallback((reason?: string) => setModal({ open: true, reason }), []);
  const signOut = useCallback(async () => {
    if (supabaseConfigured) await supabaseBrowser().auth.signOut();
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, ready, openAuth, signOut }), [user, ready, openAuth, signOut]);
  return (
    <AuthContext.Provider value={value}>
      {children}
      {modal.open && <AuthModal reason={modal.reason} onClose={() => setModal({ open: false })} />}
    </AuthContext.Provider>
  );
}
