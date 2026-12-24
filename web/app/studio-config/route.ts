import { API_URL } from "@/lib/config";
import { EVERYTHING_FREE } from "@/lib/pricing";

// The Design Studio (web/public/studio) is built once, outside this site's build,
// so it asks the site where the API is instead of having it baked in.
export const dynamic = "force-dynamic";

export function GET() {
  return Response.json({ apiUrl: API_URL, everythingFree: EVERYTHING_FREE }, { headers: { "Cache-Control": "no-store" } });
}
