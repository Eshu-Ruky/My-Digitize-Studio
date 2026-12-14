import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import { supabaseConfigured } from "@/lib/supabase/env";
import { updateSession } from "@/lib/supabase/proxy";

// Next.js 16 "proxy" (formerly middleware): keeps the Supabase session fresh.
export async function proxy(request: NextRequest) {
  if (!supabaseConfigured) return NextResponse.next();
  return updateSession(request);
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|fonts/|.*\\.(?:svg|png|jpg|jpeg|ttf|otf)$).*)"],
};
