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
/** Formats the stitch engine does not write yet. Move one into FORMATS once the API exports it. */
export const PLANNED_FORMATS = [".VP3", ".XXX", ".HUS"] as const;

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
