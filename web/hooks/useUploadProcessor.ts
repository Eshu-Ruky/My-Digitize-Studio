"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { fileExt } from "@/components/Dropzone";
import { MAX_UPLOAD_MB, RASTER_EXTS, VECTOR_EXTS } from "@/lib/config";

export type UploadState = "IDLE" | "DRAGGING" | "UPLOADING" | "PROCESSING" | "SUCCESS" | "ERROR";

export type ArtworkSummary = {
  name: string;
  sizeLabel: string;
  /** SVG only: shapes and path nodes found in the file. */
  shapes?: number;
  nodes?: number;
};

/** The hero hands a checked file to the order form (UploadForm listens for this). */
export const ARTWORK_HANDOFF_EVENT = "artwork-handoff";

/** The sample studio hands its lettering to the order form the same way. */
export const LETTERING_HANDOFF_EVENT = "lettering-handoff";
export type LetteringHandoff = { text: string; fontId: string; heightMm: number; puff: boolean };

const MIN_STEP_MS = 650; // long enough to read each step; the real work is usually quicker

const sizeLabel = (b: number) => (b < 1024 * 1024 ? `${Math.max(1, Math.round(b / 1024))} KB` : `${(b / 1024 / 1024).toFixed(1)} MB`);
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Count the shapes and path nodes in an SVG, in the browser. Nothing is uploaded here. */
function analyzeSvg(text: string): { shapes: number; nodes: number } | null {
  const doc = new DOMParser().parseFromString(text, "image/svg+xml");
  if (doc.querySelector("parsererror") || doc.documentElement.nodeName.toLowerCase() !== "svg") return null;
  let shapes = 0;
  let nodes = 0;
  doc.querySelectorAll("path").forEach((p) => {
    shapes++;
    nodes += (p.getAttribute("d")?.match(/[mlhvcsqta]/gi) ?? []).length;
  });
  doc.querySelectorAll("polygon,polyline").forEach((p) => {
    shapes++;
    nodes += Math.floor((p.getAttribute("points")?.trim().split(/[\s,]+/).length ?? 0) / 2);
  });
  doc.querySelectorAll("rect,circle,ellipse,line").forEach(() => {
    shapes++;
    nodes += 4;
  });
  return { shapes, nodes };
}

/**
 * IDLE -> DRAGGING -> UPLOADING (reading the file, with progress) -> PROCESSING
 * (checking it; SVG paths are counted) -> SUCCESS or ERROR. The file stays in the
 * browser until the customer continues to the order form.
 */
export function useUploadProcessor() {
  const [state, setState] = useState<UploadState>("IDLE");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<ArtworkSummary | null>(null);
  const fileRef = useRef<File | null>(null);
  const run = useRef(0);
  const depth = useRef(0);

  useEffect(() => () => void run.current++, []);

  const fail = (msg: string) => {
    setError(msg);
    setState("ERROR");
  };

  const ingest = useCallback(async (f: File | undefined) => {
    depth.current = 0;
    if (!f) return;
    const id = ++run.current;
    const live = () => run.current === id;
    setError(null);
    setSummary(null);
    fileRef.current = null;
    const ext = fileExt(f.name);
    if (![...VECTOR_EXTS, ...RASTER_EXTS].includes(ext)) {
      fail("That file type isn't supported. Please use SVG, PDF or EPS (PNG and JPG work too).");
      return;
    }
    if (f.size > MAX_UPLOAD_MB * 1024 * 1024) {
      fail(`That file is over ${MAX_UPLOAD_MB} MB. Please use a smaller file.`);
      return;
    }

    setState("UPLOADING");
    setProgress(0);
    const started = performance.now();
    let text: string | null = null;
    try {
      const buf = await new Promise<ArrayBuffer>((resolve, reject) => {
        const r = new FileReader();
        r.onprogress = (e) => live() && e.lengthComputable && setProgress(Math.round((e.loaded / e.total) * 100));
        r.onload = () => resolve(r.result as ArrayBuffer);
        r.onerror = () => reject(r.error);
        r.readAsArrayBuffer(f);
      });
      if (ext === ".svg") text = new TextDecoder().decode(buf);
    } catch {
      if (live()) fail("We couldn't read that file. Please try again.");
      return;
    }
    await wait(Math.max(0, MIN_STEP_MS - (performance.now() - started)));
    if (!live()) return;
    setProgress(100);

    setState("PROCESSING");
    await wait(MIN_STEP_MS);
    if (!live()) return;
    const result: ArtworkSummary = { name: f.name, sizeLabel: sizeLabel(f.size) };
    if (text !== null) {
      const a = analyzeSvg(text);
      if (!a) return fail("That SVG couldn't be opened. Please export it again and retry.");
      if (a.shapes === 0) return fail("That SVG has no shapes to stitch. Text may need converting to outlines.");
      Object.assign(result, a);
    }
    fileRef.current = f;
    setSummary(result);
    setState("SUCCESS");
  }, []);

  const dragProps = {
    onDragEnter(e: React.DragEvent) {
      e.preventDefault();
      depth.current++;
      setState((s) => (s === "UPLOADING" || s === "PROCESSING" ? s : "DRAGGING"));
    },
    onDragOver(e: React.DragEvent) {
      e.preventDefault();
    },
    onDragLeave() {
      depth.current = Math.max(0, depth.current - 1);
      if (depth.current === 0) setState((s) => (s === "DRAGGING" ? (fileRef.current ? "SUCCESS" : "IDLE") : s));
    },
    onDrop(e: React.DragEvent) {
      e.preventDefault();
      void ingest(e.dataTransfer.files[0]);
    },
  };

  /** Send the checked file on to the order form for size, format and price. */
  const handOff = useCallback(() => {
    const f = fileRef.current;
    if (!f) return;
    window.dispatchEvent(new CustomEvent<File>(ARTWORK_HANDOFF_EVENT, { detail: f }));
    document.getElementById("upload")?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, []);

  const reset = useCallback(() => {
    run.current++;
    fileRef.current = null;
    setSummary(null);
    setError(null);
    setProgress(0);
    setState("IDLE");
  }, []);

  return { state, progress, error, summary, ingest, dragProps, handOff, reset };
}
