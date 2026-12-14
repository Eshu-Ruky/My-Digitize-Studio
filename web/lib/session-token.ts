/**
 * Anonymous guest token, created on first upload and kept in localStorage and
 * a cookie (the cookie lets the OAuth callback route claim guest jobs on the
 * server). Signing in attaches every job and order with this token to the
 * account (supabase function claim_guest_session).
 */
const KEY = "dm_session_token";
export const SESSION_COOKIE = KEY;

export function getSessionToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(KEY);
}

export function ensureSessionToken(): string {
  let token = getSessionToken();
  if (!token) {
    token = `guest-${crypto.randomUUID()}`;
    window.localStorage.setItem(KEY, token);
  }
  // one year, readable by our server routes only on this site
  document.cookie = `${KEY}=${token}; Path=/; Max-Age=31536000; SameSite=Lax${location.protocol === "https:" ? "; Secure" : ""}`;
  return token;
}
