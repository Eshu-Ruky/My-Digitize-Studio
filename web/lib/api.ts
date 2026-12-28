"use client";
import { API_URL } from "./config";
import { getSessionToken } from "./session-token";
import { firebaseAuth, firebaseConfigured } from "./firebase";

export type ColorStop = { index: number; color: string; stitches: number; /** thread weight, 40 or 60 */ weight?: number };
export type StitchMetadata = {
  stitch_count: number;
  width_mm: number;
  height_mm: number;
  color_stops: ColorStop[];
  color_changes?: number;
  trims?: number;
  estimated_time_seconds?: number;
  warnings?: string[];
  puff_shaded?: boolean;
  puff_flat_parts?: number;
  /** The thread weights the design is spaced for, and one needle for all of it. Absent on older designs. */
  thread?: { needle: string; weights: number[] };
  /** Downloads this design has besides the file and the zip. */
  extra_files?: ExtraFile[];
  /** The zip and the extra files are still being made. */
  bundle_pending?: boolean;
  /** Only on a failed job: what the customer can try instead. */
  retry?: RetryOptions;
};
/** "regular_thread": the design spaced for 40 weight thread only. */
export type ExtraFile = "worksheet" | "regular_thread";
export type RetryOptions = {
  flat?: boolean;
  puff?: { width_mm: number; height_mm: number };
};
export type Job = {
  id: string;
  created_at: string;
  status: "queued" | "processing" | "preview_ready" | "failed";
  error_message: string | null;
  mode: "standard" | "3d_puff";
  output_format: string;
  target_width_mm: number;
  target_height_mm: number;
  artwork_filename: string | null;
  /** "vector" or "raster" for uploads; "studio" for a design saved from the Design Studio. */
  artwork_kind?: string | null;
  text_params: { text: string; font_id: string | null; font_source: string; height_mm: number } | null;
  vectorize_upgrade: boolean;
  stitch_metadata: StitchMetadata | null;
  price_base_cents: number | null;
  price_puff_cents: number;
  price_vectorize_cents: number;
  price_total_cents: number | null;
  currency: string;
  is_paid: boolean;
  watermarked_preview_url: string | null;
  /** Which stage the worker is on, written as it goes. Absent until a worker picks the job up. */
  progress?: JobProgress | null;
  /** The API's clock when it answered: created_at and the progress times were read from it. */
  server_time?: string;
};
export type JobProgress = {
  started_at: string;
  /** null once every stage is finished */
  stage: string | null;
  stage_started_at: string;
  done: { stage: string; seconds: number }[];
  finished_at?: string;
};
/** The free first design for this visitor (GET /api/me/offer). */
export type Offer = { free_design: "available" | "confirm_email" | "used" | "off"; email?: string; everything_free?: boolean };
export type Order = {
  id: string;
  status: "pending" | "paid" | "refunded" | "expired";
  amount_total_cents: number;
  currency: string;
  line_items: { name: string; amount_cents: number }[];
  buyer_email: string | null;
  claimed: boolean;
  /** The free first design: nothing was charged. */
  free?: boolean;
  /** Free because the "everything free" testing switch was on. */
  free_testing?: boolean;
  download_token: string | null;
  job: Job | null;
};

/** One side of a conversion, as measured from the file itself. */
export type StitchFileSummary = {
  format: string;
  stitches: number;
  width_mm: number;
  height_mm: number;
  color_stops: number;
  trims: number;
  /** One per color stop, or null when the format stores no colors (DST, EXP). */
  colors: string[] | null;
};
export type ConvertResult = {
  id: string;
  filename: string;
  sheet_filename: string;
  expires_in_hours: number;
  source: StitchFileSummary & { filename: string };
  result: StitchFileSummary;
  /** The converted file read back and compared with the upload. */
  check: { ok: boolean; same_stitches: boolean; same_positions: boolean; same_size: boolean; same_color_stops: boolean; cuts_kept: boolean; cuts_added: number; max_move_mm: number | null };
  notes: string[];
  preview_colors: string[];
  /** PNG data URL: a flat drawing of the converted file's thread. */
  preview: string;
};

/** A stitch file as the resizer shows it the moment it is chosen. */
export type InspectResult = {
  source: StitchFileSummary & { filename: string; thread_m: number };
  has_colors: boolean;
  preview_colors: string[];
  /** PNG data URL: a flat drawing of the file's thread. */
  preview: string;
};
/** What the engine recognised in one color of the file. */
export type ResizeFound = { block: number; color: string | null; satin: number; fill: number; running: number; manual: number };
export type ResizeSpacing = { fill_row_mm: number | null; satin_mm: number | null };
export type ResizeJob = {
  id: string;
  /** "limited": this file can only be resized between min_scale and max_scale. */
  status: "queued" | "working" | "ready" | "limited" | "failed";
  source: StitchFileSummary & { filename: string; thread_m?: number };
  target: string;
  scale: number;
  expires_in_hours: number;
  message?: string;
  min_scale?: number;
  max_scale?: number;
  // when ready
  /** "restitched": rebuilt and sewn again at the same density. "scaled": its own stitches, scaled. */
  method?: "restitched" | "scaled";
  filename?: string;
  sheet_filename?: string;
  result?: StitchFileSummary & { thread_m: number };
  /** The resized file read back and its outline compared with the original at the new size. */
  check?: { ok: boolean; outline_within: number };
  found?: ResizeFound[];
  /** Density settings before and after; empty for "scaled". */
  spacing?: { before?: ResizeSpacing; after?: ResizeSpacing };
  notes?: string[];
  preview_colors?: string[];
  /** PNG data URLs, drawn to the same scale. */
  before?: string;
  after?: string;
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** Headers that prove who we are: the Firebase ID token if signed in, and the guest token. */
async function authHeaders(): Promise<Record<string, string>> {
  const headers: Record<string, string> = {};
  const token = getSessionToken();
  if (token) headers["X-Session-Token"] = token;
  if (firebaseConfigured) {
    try {
      const auth = firebaseAuth();
      await auth.authStateReady();
      // refreshed by the SDK when it is about to expire
      const idToken = await auth.currentUser?.getIdToken();
      if (idToken) headers["Authorization"] = `Bearer ${idToken}`;
    } catch {
      // not signed in: guest only
    }
  }
  return headers;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { ...(await authHeaders()), ...(init.headers || {}) },
    });
  } catch {
    // The browser's own "Failed to fetch": no connection, or the server failed hard.
    throw new ApiError(0, "We couldn't reach our server. Please check your connection and try again.");
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof body.detail === "string" ? body.detail : "Something went wrong. Please try again.";
    throw new ApiError(res.status, detail);
  }
  return body as T;
}

export const api = {
  measureSvg: (file: File) => {
    const form = new FormData();
    form.set("artwork", file);
    return request<import("./puff-fit").SvgMeasure>("/api/measure-svg", { method: "POST", body: form });
  },
  /** Start a stitch worker while the customer fills in the order form (a head start, so the
   *  preview comes back sooner). Fire and forget: any failure is ignored. */
  warm: () => {
    void fetch(`${API_URL}/api/warm`, { method: "POST", keepalive: true }).catch(() => {});
  },
  createJob: (form: FormData) =>
    request<{ job_id: string; status: string }>("/api/digitize", { method: "POST", body: form }),
  getJob: (jobId: string) => request<Job>(`/api/jobs/${jobId}`),
  checkout: (jobId: string) =>
    request<{ checkout_url: string; order_id: string }>("/api/checkout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_id: jobId }),
    }),
  offer: () => request<Offer>("/api/me/offer"),
  /** Claim the free first design for a finished preview. Needs sign-in; no payment page. */
  claimFree: (jobId: string) =>
    request<{ order_id: string }>("/api/free-order", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_id: jobId }),
    }),
  getOrder: (orderId: string, sessionId?: string | null) =>
    request<Order>(`/api/orders/${orderId}${sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ""}`),
  download: (jobId: string, opts: { bundle?: boolean; extra?: ExtraFile; orderToken?: string | null } = {}) => {
    const q = new URLSearchParams();
    if (opts.bundle) q.set("bundle", "true");
    if (opts.extra) q.set("extra", opts.extra);
    const headers: Record<string, string> = opts.orderToken ? { "X-Order-Token": opts.orderToken } : {};
    return request<{ url: string; filename: string }>(`/api/jobs/${jobId}/download?${q}`, { headers });
  },
  /** Convert a stitch file. Free and open to guests; the download needs sign-in. */
  convertStitchFile: (file: File, target: string) => {
    const form = new FormData();
    form.set("file", file);
    form.set("target", target);
    return request<ConvertResult>("/api/tools/convert", { method: "POST", body: form });
  },
  /** A stitch file's size, stitch count and drawing. Nothing is stored. */
  inspectStitchFile: (file: File) => {
    const form = new FormData();
    form.set("file", file);
    return request<InspectResult>("/api/tools/inspect", { method: "POST", body: form });
  },
  /** Queue a resize. `scale` is new size over original (1.5 = 150 %). Ask resizeStatus for the outcome. */
  resizeStitchFile: (file: File, target: string, scale: number) => {
    const form = new FormData();
    form.set("file", file);
    form.set("target", target);
    form.set("scale", scale.toFixed(5));
    return request<ResizeJob>("/api/tools/resize", { method: "POST", body: form });
  },
  resizeStatus: (id: string) => request<ResizeJob>(`/api/tools/resize/${id}`),
  downloadToolFile: (id: string, sheet = false) =>
    request<{ url: string; filename: string }>(`/api/tools/files/${id}/download${sheet ? "?sheet=true" : ""}`),
  /** The signed-in customer's designs, newest first. */
  myJobs: () => request<{ jobs: Job[] }>("/api/me/jobs"),
  /** Attach this browser's guest designs and orders to the signed-in account. */
  claim: () => request<{ claimed_jobs: number; claimed_orders: number }>("/api/claim", { method: "POST" }),
};
