"use client";
import { api } from "./api";
import { getSessionToken } from "./session-token";

/**
 * Attach this browser's guest jobs and orders to the signed-in account.
 * Safe to call more than once: only rows with no owner are claimed.
 */
export async function claimGuestSession(): Promise<{ jobs: number; orders: number }> {
  if (!getSessionToken()) return { jobs: 0, orders: 0 };
  try {
    const r = await api.claim();
    return { jobs: r.claimed_jobs, orders: r.claimed_orders };
  } catch (e) {
    console.warn("claiming guest designs failed", e);
    return { jobs: 0, orders: 0 };
  }
}
