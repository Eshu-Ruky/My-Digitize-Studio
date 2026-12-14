"use client";
import { createBrowserClient } from "@supabase/ssr";

function create() {
  return createBrowserClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!);
}

let client: ReturnType<typeof create> | null = null;

export function supabaseBrowser() {
  if (!client) client = create();
  return client;
}
