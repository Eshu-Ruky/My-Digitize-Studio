"use client";
import { createBrowserClient } from "@supabase/ssr";
import { SUPABASE_PUBLISHABLE_KEY, SUPABASE_URL } from "./env";

function create() {
  return createBrowserClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY);
}

let client: ReturnType<typeof create> | null = null;

export function supabaseBrowser() {
  if (!client) client = create();
  return client;
}
