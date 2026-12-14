// Supabase settings for the browser and server clients.
//
// The publishable key (sb_publishable_...) is meant to be public: it ships to
// the browser, and Row Level Security decides what it can read. The secret key
// (sb_secret_...) is for the API server only and never goes in a NEXT_PUBLIC_
// variable. NEXT_PUBLIC_SUPABASE_ANON_KEY is the older name for the public key
// and still works.
//
// Each variable is read by its full literal name so Next.js can inline it into
// the browser bundle at build time.
export const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "";
export const SUPABASE_PUBLISHABLE_KEY =
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY || process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "";
export const supabaseConfigured = Boolean(SUPABASE_URL && SUPABASE_PUBLISHABLE_KEY);
