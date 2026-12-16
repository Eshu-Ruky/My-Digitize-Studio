"use client";
import { onAuthStateChanged, signOut as firebaseSignOut } from "firebase/auth";
import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { claimGuestSession } from "@/lib/claim";
import { firebaseAuth, firebaseConfigured } from "@/lib/firebase";
import { AuthModal } from "./AuthModal";

export { firebaseConfigured } from "@/lib/firebase";

/** The signed-in customer, as the pages need it. */
export type AuthUser = { id: string; email: string | null };

type AuthContextValue = {
  user: AuthUser | null;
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
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ready, setReady] = useState(!firebaseConfigured);
  const [modal, setModal] = useState<{ open: boolean; reason?: string }>({ open: false });
  const router = useRouter();
  const lastUid = useRef<string | null>(null);

  useEffect(() => {
    if (!firebaseConfigured) return;
    return onAuthStateChanged(firebaseAuth(), async (fbUser) => {
      const uid = fbUser?.uid ?? null;
      const changed = uid !== lastUid.current;
      lastUid.current = uid;
      // Guest designs and orders follow the customer into their account
      // before the pages that list them load.
      if (uid && changed) await claimGuestSession();
      setUser(fbUser ? { id: fbUser.uid, email: fbUser.email } : null);
      setReady(true);
      if (changed) router.refresh();
    });
  }, [router]);

  const openAuth = useCallback((reason?: string) => setModal({ open: true, reason }), []);
  const signOut = useCallback(async () => {
    if (firebaseConfigured) await firebaseSignOut(firebaseAuth());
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
