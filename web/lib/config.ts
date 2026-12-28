/** Brand name: My Digitize Studio (Ruky's company, 2026-12-17). NEXT_PUBLIC_BRAND_NAME overrides it. */
export const BRAND_NAME = process.env.NEXT_PUBLIC_BRAND_NAME || "My Digitize Studio";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
export const MACHINE_BRANDS = ["Tajima", "Barudan", "Brother", "Melco", "Janome"] as const;

export const FORMATS = [
  { id: "dst", label: ".DST", note: "Tajima, Barudan, most commercial machines" },
  { id: "pes", label: ".PES", note: "Brother, Babylock, Bernina" },
  { id: "exp", label: ".EXP", note: "Melco, Bernina" },
  { id: "jef", label: ".JEF", note: "Janome, Elna" },
] as const;
/** Formats only the Design Studio's export makes (api/app/routers/studio.py); the order form's engine does not write them yet. */
export const STUDIO_FORMATS = [".VP3", ".XXX", ".HUS"] as const;

export type FormatId = (typeof FORMATS)[number]["id"];

export type Mode = "standard" | "3d_puff";

export const VECTOR_EXTS = [".svg", ".pdf", ".eps"];
export const RASTER_EXTS = [".png", ".jpg", ".jpeg"];
export const ACCEPT_ARTWORK = [...VECTOR_EXTS, ...RASTER_EXTS].join(",");
export const MAX_UPLOAD_MB = 25;

/** Stitch files the converter opens: each reader was tested against real files (api/tests/test_stitch_convert.py). */
export const STITCH_READ_EXTS = [".pes", ".dst", ".jef", ".exp", ".vp3", ".xxx", ".pec"];
export const ACCEPT_STITCH = STITCH_READ_EXTS.join(",");
export const TOOL_MAX_UPLOAD_MB = 10;
export const TOOL_KEEP_HOURS = 24;

/**
 * The resizer's limits, in percent of the original size (api/app/services/stitch_resize.py).
 * A file the engine rebuilds is re-stitched anywhere in the wide range; one it cannot rebuild
 * has its own stitches scaled, within the narrow range only.
 */
export const RESIZE_MIN_PCT = 50;
export const RESIZE_MAX_PCT = 200;
export const RESIZE_PLAIN_MIN_PCT = 90;
export const RESIZE_PLAIN_MAX_PCT = 110;
export const RESIZE_MIN_SIDE_MM = 8;
export const RESIZE_MAX_SIDE_MM = 400;
/** Common hoop sizes, smallest first, to say which one a resized design fits. */
export const HOOPS = [
  { w: 100, h: 100, label: "4 × 4 in (100 × 100 mm)" },
  { w: 130, h: 180, label: "5 × 7 in (130 × 180 mm)" },
  { w: 160, h: 260, label: "6 × 10 in (160 × 260 mm)" },
  { w: 200, h: 300, label: "8 × 12 in (200 × 300 mm)" },
] as const;
