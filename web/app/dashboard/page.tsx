import Link from "next/link";
import { DownloadButton } from "@/components/DownloadButton";
import { SignInPrompt } from "@/components/SignInPrompt";
import { StatusBadge } from "@/components/StatusBadge";
import { supabaseConfigured } from "@/lib/supabase/env";
import { supabaseServer } from "@/lib/supabase/server";
import { formatSize } from "@/lib/units";

export const dynamic = "force-dynamic";

// Only the columns the migration grants to signed-in users (no storage keys).
const COLUMNS =
  "id, created_at, status, mode, output_format, target_width_mm, target_height_mm, artwork_filename, text_params, stitch_metadata, preview_path, is_paid";

type Row = {
  id: string;
  created_at: string;
  status: string;
  mode: string;
  output_format: string;
  target_width_mm: number;
  target_height_mm: number;
  artwork_filename: string | null;
  text_params: { text?: string } | null;
  stitch_metadata: { stitch_count?: number } | null;
  preview_path: string | null;
  is_paid: boolean;
};

export default async function Dashboard() {
  if (!supabaseConfigured) {
    return <Page><SignInPrompt /></Page>;
  }
  const supabase = await supabaseServer();
  const { data: auth } = await supabase.auth.getUser();
  if (!auth.user) return <Page><SignInPrompt /></Page>;

  // RLS returns only this user's rows.
  const { data, error } = await supabase.from("digitize_jobs").select(COLUMNS).order("created_at", { ascending: false }).limit(100);
  const jobs = (data ?? []) as Row[];
  const previewUrl = (path: string) => supabase.storage.from("previews").getPublicUrl(path).data.publicUrl;

  return (
    <Page>
      {error && <p role="alert" className="text-thread">We couldn&apos;t load your files. Please refresh the page.</p>}
      {!error && jobs.length === 0 && (
        <div className="card p-8 text-center">
          <p className="text-lg">You don&apos;t have any designs yet.</p>
          <Link href="/" className="btn-primary mt-4">Upload Artwork</Link>
        </div>
      )}
      {jobs.length > 0 && (
        <ul className="divide-y divide-line rounded-lg border border-line bg-white">
          {jobs.map((j) => (
            <li key={j.id} className="flex flex-wrap items-center gap-4 p-4">
              <div className="h-20 w-28 shrink-0 overflow-hidden rounded border border-line bg-paper">
                {j.preview_path && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={previewUrl(j.preview_path)} alt="" className="h-full w-full object-contain" />
                )}
              </div>
              <div className="min-w-48 flex-1">
                <p className="font-semibold">{j.artwork_filename ?? `"${j.text_params?.text ?? "Text"}"`}</p>
                <p className="text-sm text-muted">
                  {j.mode === "3d_puff" ? "3D Puff" : "Standard Flat"} · .{j.output_format.toUpperCase()} ·{" "}
                  {formatSize(Number(j.target_width_mm))} wide · {new Date(j.created_at).toLocaleDateString("en-US")}
                </p>
                <div className="mt-1"><StatusBadge status={j.status} paid={j.is_paid} /></div>
              </div>
              <div className="flex gap-3">
                {j.is_paid ? (
                  <DownloadButton jobId={j.id} format={j.output_format} />
                ) : j.status === "preview_ready" ? (
                  <Link href={`/preview/${j.id}`} className="btn-secondary">View Preview &amp; Buy</Link>
                ) : (
                  <Link href={`/preview/${j.id}`} className="btn-secondary">View</Link>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Page>
  );
}

function Page({ children }: { children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-5xl px-4 py-10">
      <h1 className="mb-6 text-3xl font-bold">My Files</h1>
      {children}
    </div>
  );
}
