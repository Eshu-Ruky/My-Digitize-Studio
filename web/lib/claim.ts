"use client";
import { supabaseBrowser } from "./supabase/client";
import { getSessionToken } from "./session-token";

/**
 * Attach this browser's guest jobs and orders to the signed-in account.
 * Safe to call more than once: only rows with no owner are claimed.
 */
export async function claimGuestSession(): Promise<{ jobs: number; orders: number }> {
  const token = getSessionToken();
  if (!token) return { jobs: 0, orders: 0 };
  const { data, error } = await supabaseBrowser().rpc("claim_guest_session", { p_session_token: token });
  if (error) {
    console.warn("claim_guest_session failed", error.message);
    return { jobs: 0, orders: 0 };
  }
  const row = Array.isArray(data) ? data[0] : data;
  return { jobs: row?.claimed_jobs ?? 0, orders: row?.claimed_orders ?? 0 };
}
