import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE } from "@/lib/session-token";
import { supabaseServer } from "@/lib/supabase/server";

/**
 * OAuth (Google, Apple, Facebook) and email-confirmation return here with a
 * `code`. Exchange it for a session, attach this browser's guest designs and
 * orders to the account, and go back to the page the customer came from.
 */
export async function GET(request: NextRequest) {
  const url = new URL(request.url);
  const code = url.searchParams.get("code");
  const nextParam = url.searchParams.get("next") || "/";
  // only same-site paths, never an open redirect
  const next = nextParam.startsWith("/") && !nextParam.startsWith("//") ? nextParam : "/";

  if (code) {
    const supabase = await supabaseServer();
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) {
      const token = request.cookies.get(SESSION_COOKIE)?.value;
      if (token) await supabase.rpc("claim_guest_session", { p_session_token: token });
      return NextResponse.redirect(new URL(next, url.origin));
    }
  }
  return NextResponse.redirect(new URL("/?auth_error=1", url.origin));
}
